"""Verify the editable score and in-game loop. Requires mido, numpy, PyYAML and soundfile."""
from pathlib import Path

import mido
import numpy as np
import soundfile as sf
import yaml


HERE = Path(__file__).resolve().parent
LOOP = HERE.parents[1] / "web/assets/town/willow.mp3"


def notes(track):
    tick = 0
    held = {}
    for msg in track:
        tick += msg.time
        if msg.type == "note_on" and msg.velocity:
            assert msg.note not in held, ("same key held", track.name, msg.note, tick)
            held[msg.note] = tick
        elif msg.type in ("note_off", "note_on"):
            start = held.pop(msg.note)
            assert start < tick
            yield start, tick, msg.note
    assert not held


def check():
    spec = yaml.safe_load((HERE/"Willow.ARR-SPEC.yaml").read_text(encoding="utf-8"))
    score = mido.MidiFile(HERE/"Willow.mid", charset="utf8")
    assert score.type == 1 and score.ticks_per_beat == 96
    bpm = spec["meta"]["tempo"]
    beats, unit = map(int, spec["meta"]["meter"].split("/"))
    assert (bpm, beats, unit) == (88, 7, 4)
    assert [(e.numerator, e.denominator) for e in score.tracks[0] if e.type == "time_signature"] == [(beats, unit)]
    assert [e.tempo for e in score.tracks[0] if e.type == "set_tempo"] == [mido.bpm2tempo(bpm)]
    bar = score.ticks_per_beat * beats
    length = sum(row["bars"] for row in spec["form"])
    assert all(sum(m.time for m in tr) == bar*length for tr in score.tracks)
    lanes = {tr.name: sorted(notes(tr)) for tr in score.tracks[1:]}
    assert len(lanes) == len(spec["arrangement"]["roster"]) == 9
    for row in spec["arrangement"]["roster"]:
        lane = lanes[row["id"]]
        assert (1+lane[0][0]//bar, 1+lane[-1][0]//bar) == (row["entry"], row["exit"])
    melody = sorted(event for name in ("Pixel", "Flute", "Celesta") for event in lanes[name])
    assert all(a[1] <= b[0] for a, b in zip(melody, melody[1:]))
    assert [p for start, _, p in lanes["Pixel"] if 2*bar <= start < 2*bar+3*score.ticks_per_beat] == [64,67,72,71,69]

    pcm, rate = sf.read(LOOP, dtype="float32", always_2d=True)
    period = beats*60/bpm
    assert rate == 44100 and pcm.shape[1] == 2
    assert abs(len(pcm)-round(rate*length*period)) <= 1
    seam = np.max(np.abs(pcm[0]-pcm[-1]))
    assert seam < 0.001 and np.max(np.abs(pcm)) < 0.90
    levels = np.array([20*np.log10(np.sqrt(np.mean(section**2))) for section in np.array_split(pcm,length)])
    assert np.all(np.isfinite(levels)) and levels[18:21].mean()+5 < levels[26:30].mean()
    print(f"{length} bars, {len(lanes)} parts, {sum(map(len,lanes.values()))} notes, {len(melody)} lead notes")
    print(f"{len(pcm)/rate:.6f} s, seam {seam:.7f}, RMS span {np.ptp(levels):.1f} dB")


if __name__ == "__main__":
    check()
