"""Produce the six loops locally. The game reads only the rendered MP3 files.

Development dependencies: mido, numpy, scipy, pyloudnorm and soundfile>=0.13.
Use --scores DIR for editable type-1 MIDI and arrangement notes.
"""
import argparse
from io import BytesIO
import json
from pathlib import Path

import mido
import numpy as np
from scipy import signal
import pyloudnorm as pyln
import soundfile as sf

from town_score import CUES, HARMONY, MUSIC, STEPS, TONIC, spec

OUT = Path(__file__).resolve().parents[1] / "web" / "assets" / "town"
RATE = 32000
PPQ = 960
LEVEL = dict(solo=92,comp=71,bass=86,answer=63,brush=65)
THROB = dict(I=.75,A=.91,B=1.,D=.78,A2=1.,O=.85)


def sequence(scene, score):
    """Phrase-aware playing. All scheduling lives here, including pushes, rests and turnarounds."""
    _,_,key,tempo,meter,swing,_,_,_,_,fills,_,seed=CUES[scene]
    rng = np.random.default_rng(seed)
    root = TONIC[key]
    low_key = root-(12 if root>65 else 0)
    base = low_key-12 if low_key>61 else low_key
    tick = tempo/60000
    seq = {part:[] for part in LEVEL}
    width = meter*2
    for clause, (symbols, tune) in zip(score["form"], MUSIC[scene]):
        part=clause["id"]
        for index, (symbol, melody) in enumerate(zip(symbols.split(), tune.split(),strict=True)):
            bar=clause["start_bar"]+index
            start=(bar-1)*meter
            offset,_,steps=HARMONY[symbol]
            bass=low_key-24+offset
            if bass>46:
                bass-=12
            notes=[base+i for i in steps]
            count = len(melody)
            if count != width:
                raise ValueError(f"Time signature mismatch in {scene}, bar {bar}")

            def add(track, cell, pitch, length, power, delay=0):
                if cell>=count:
                    return
                shift = (swing if cell%2==1 else 0) + tick*(delay+rng.uniform(-4,4))
                end = (cell+length)*.5 + (swing if (cell+length)%2==1 else 0)
                pos = start+cell*.5+shift
                velocity=round(power*THROB[part]+rng.normal(0,2))
                seq[track].append((max(0,round(pos*PPQ)),max(35,round((start+end-pos)*PPQ)),
                                   pitch,min(122,max(17,velocity))))

            for j, val in enumerate(melody):
                if val in "._":
                    continue
                hold=1
                while j+hold<count and melody[j+hold]=="_":
                    hold+=1
                end = .92 if hold>1 else .75
                power = 68+6*(j%2==0)+7*(hold>1)-4*(j==count-1)
                add("solo",j,root+STEPS[val],hold*end,power,14)
            if scene in ("night","dusk","morning") or part in ("I","D","O"):
                # Alternate which finger leads a broken chord and let the other hand leave gaps.
                rolling = [(0,0),(1,2),(3,1),(4,3)] if meter==3 else [(0,0),(2,2),(3,1),(5,3),(7,2)]
                if index%3==1:
                    rolling = [(0,1),(1,3),(3,2),(5,0)] if meter==3 else [(0,1),(1,3),(3,2),(4,0),(6,1)]
                for j,n in rolling:
                    if j>2 and (part=="O" or part=="D" and index%2 or scene=="night" and j==7):
                        continue
                    add("comp",j,notes[n],min(count-j,4.6 if scene=="night" else 2.8),
                        (59 if j==0 else 51)+4*(index%2),3+n*5)
                if part in ("I","D","O"):
                    add("comp",0,bass+12,4.8,52,-2)
            else:
                hits = ([(0,2.7),(3,1.8),(6,1.15)],[(1,2.2),(4,2.9)],[(0,2.8),(5,1.7)])[index%3]
                for j, length in hits:
                    if scene=="afternoon" and j==6 or bar in fills and j>=5:
                        continue
                    for n,x in enumerate(notes):
                        if j and n==1:
                            continue
                        add("comp",j,x,length*(.8 if scene=="festival" else 1),59-3*n+6*(j==0),-8+n*8)
            if part!="I":
                slow=part in ("D","O") or scene=="night"
                add("bass",0,bass,3.8 if slow else 2.8,76,-6)
                if (not slow or part=="D" and index%2==0) and index<clause["bars"]-1:
                    note = bass+(7 if bass<40 else -5)
                    add("bass",count-3 if meter==3 or bar%3==1 else 4,note,1.8,58,-3)
                if part in ("A","B","A2") and not slow and bar%3==2:
                    add("bass",count-1,bass+12,.71,49,-7)
            if part in ("B","A2","D") and (index%2==1 or index in (2,6)):
                # The right-hand instrument answers in unused spaces in the melody.
                reg=12 if scene=="night" else 0
                hole=next((i for i in range(count//2,count) if melody[i]=="."),None)
                if hole is not None:
                    add("answer",hole,notes[3]+reg,min(1.5,count-hole),57,18)
                    if hole+1<count:
                        add("answer",hole+1,notes[2]+reg,1.25,48,11)
                elif part=="B":
                    add("answer",0,notes[1]+reg,3.6,47,12)
            if part in ("I","O","D"):
                continue
            if scene=="night":
                if part=="B" or index%3==0:
                    add("brush",4,38,2,23,22)
                continue
            # GM 36 soft kick, 37 rim, 38 swish, 42 shaker, 50 wood, 39 clap.
            if scene in ("festival","day","afternoon") or part=="B":
                add("brush",0,36,1,70 if scene=="festival" else 54)
            if scene=="festival" and index%3!=2:
                add("brush",4,36,1,57)
                add("brush",6,39,1,55,9)
            for j in range(1,count,2):
                if scene not in ("morning","dusk") or j!=1:
                    add("brush",j,42,.7,33+6*(j%4==3),8)
            if index%2 or part=="B":
                add("brush",2,37 if scene in ("day","festival","morning") else 38,1,47,16)
            if meter==4 and index%3!=2:
                add("brush",6,38,1,53,13)
            if bar in fills:
                add("brush",count-2,50,.64,49,7)
                add("brush",count-1,37,.5,59,3)
    return seq


def midi_document(scene, score, seq):
    """Export and read back the same attacks that will drive the synthesizer."""
    song=mido.MidiFile(type=1,ticks_per_beat=PPQ)
    _,_,key,tempo,meter,*_=CUES[scene]
    length=PPQ*meter*sum(section["bars"] for section in score["form"])
    conductor=song.add_track("Conductor")
    conductor.append(mido.MetaMessage("set_tempo",tempo=mido.bpm2tempo(tempo)))
    conductor.append(mido.MetaMessage("time_signature",numerator=meter,denominator=4))
    conductor.append(mido.MetaMessage("key_signature",key=key))
    last=0
    for section in score["form"]:
        pos=PPQ*meter*(section["start_bar"]-1)
        conductor.append(mido.MetaMessage("marker",text=section["id"],time=pos-last))
        last=pos
        for letter in section["harmony_letters"].strip("|").split("|"):
            conductor.append(mido.MetaMessage("text",text=letter,time=pos-last))
            last=pos
            pos+=meter*PPQ
    conductor.append(mido.MetaMessage("end_of_track",time=length-last))
    for part in score["arrangement"]["roster"]:
        ident=part["id"]
        ch=part["midi"]["channel"]-1
        def msg(kind,**kw):
            return mido.Message(kind,channel=ch,**kw)
        track=song.add_track(ident)
        track.append(msg("program_change",program=part["midi"]["program"]))
        track.append(msg("control_change",control=7,value=LEVEL[ident]))
        track.append(msg("control_change",control=10,value=64+round(part["pan"]*.63)))
        queue=[]
        for section in score["form"]:
            pos=PPQ*meter*(section["start_bar"]-1)
            queue.append((pos,0,msg("control_change",control=11,value=77+section["energy"]*6)))
        next_attack={}
        for pos,dur,pitch,velocity in sorted(seq[ident],reverse=True):
            end=min(next_attack.get(pitch,length+1)-1,pos+dur,length)
            next_attack[pitch]=pos
            queue.append((pos,2,msg("note_on",note=pitch,velocity=velocity)))
            queue.append((end,1,msg("note_off",note=pitch,velocity=0)))
        last=0
        for pos,_,message in sorted(queue,key=lambda q:q[:2]):
            track.append(message.copy(time=pos-last))
            last=pos
        track.append(mido.MetaMessage("end_of_track",time=length-last))
    data=BytesIO()
    song.save(file=data)
    data.seek(0)
    parsed=mido.MidiFile(file=data)
    assert len(parsed.tracks)==len(seq)+1 and abs(parsed.length-60*length/PPQ/tempo)<.001
    assert all(sum(m.time for m in track)==length for track in parsed.tracks)
    assert [m.key for m in parsed.tracks[0] if m.type=="key_signature"]==[key]
    assert [m.numerator for m in parsed.tracks[0] if m.type=="time_signature"]==[meter]
    assert [m.tempo for m in parsed.tracks[0] if m.type=="set_tempo"]==[mido.bpm2tempo(tempo)]
    names = dict(C=0,D=2,E=4,F=5,G=7,A=9,B=11)
    roots=[m.text for m in parsed.tracks[0] if m.type=="text"]
    for letter,symbol in zip(roots,[s for symbols,_ in MUSIC[scene] for s in symbols.split()],strict=True):
        offset,suffix,_=HARMONY[symbol]
        name=letter.removesuffix(suffix)
        assert (names[name[0]]+name.count("#")-name.count("b")-TONIC[key])%12 == offset
    return parsed, data.getvalue()


def instrument(params, pitch, gate, velocity, rng):
    """A fresh attack per note, at the written pitch. No recordings or external patches."""
    v = params["voice"]
    att, rel = params["attack_ms"]/1000, params["release_ms"]/1000
    if v=="brush":
        gate={36:.35,37:.12,38:.32,39:.18,42:.13,50:.18}[pitch]
    n = int((gate+rel*4.8)*RATE)
    t = np.arange(n)/RATE
    tau = 2*np.pi
    freq = 440*2**((pitch-69+rng.normal(0,.013))/12)
    t0=t+.00018*rng.uniform(-1,1)
    p = tau*freq*t0
    def air(lo, hi):
        # Band-pass for the sound of fingertips and breath, avoiding low noise in the bass.
        sos=signal.butter(2,[lo,hi],fs=RATE,btype="bandpass",output="sos")
        return signal.sosfilt(sos, rng.normal(0,1,len(t)))
    def fall(time):
        return np.exp(-t/time)
    def tone(harmonics, decay):
        y=np.zeros(n)
        for ratio,level in harmonics:
            if ratio*freq<RATE*.45:
                y+=level*np.sin(ratio*p)*fall(decay/(.72+ratio*.28))
        return y
    if v=="brush":
        if pitch==36:
            out=np.sin(tau*(61*t+1.95*(1-fall(.020))))*fall(.092)+.18*air(240,1500)*fall(.007)
        elif pitch==37:
            out=(np.sin(tau*412*t)+.62*np.sin(tau*900*t)+.34*np.sin(tau*1685*t))*fall(.019)
            out+=.8*air(1400,7200)*fall(.012)
        elif pitch==50:
            out=(np.sin(tau*306*t)+.45*np.sin(tau*565*t)+.24*np.sin(tau*1132*t))*fall(.048)
        elif pitch==39:
            out=air(800,6700)*fall(.063)*(.6+.35*np.sin(tau*82*t)*fall(.04))
        elif pitch==42:
            out=air(5300,11800)*fall(.035)*.64
        else:
            out=air(800,8200)*(.63*fall(.078)+.31*fall(.018))+.14*np.sin(tau*193*t)*fall(.067)
    elif v=="bass":
        p+=.19*(1-fall(.022))
        out=tone([(1,1.),(2,.52),(3,.32),(4,.16),(5,.105),(6,.09),(8,.04)],.65)
        out+=.21*air(360,1780)*fall(.012)
    elif v=="nylon":
        decay=.64*max(.65,(240/freq)**.4)
        out=tone([(1,.86),(2.001,.48),(3.002,.25),(4.005,.073),(5.012,.17),(6.018,.065),(8.036,.047)],decay)
        out+=.36*air(1000,5600)*fall(.009)+.11*air(130,410)*fall(.08)
    elif v=="felt":
        out=tone([(1,.63),(1.002,.34),(2.0006,.35),(3.002,.25),(4.004,.12),(5.011,.08),(7.02,.035)],1.47)
        out+=.19*air(300,2340)*fall(.027)
    elif v=="tines":
        depth=.26+velocity*.85
        out=np.sin(p+depth*np.sin(p*2.005)*fall(.165))*fall(1.02)
        out+=.26*np.sin(2*p)*fall(.36)+.1*np.sin(6.88*p)*fall(.046)
        out*=.94+.06*np.cos(tau*4.4*t)
        out+=.09*air(800,3700)*fall(.014)
    elif v in ("glass","marimba","vibes"):
        decay,par,amp={"glass":(.83,2.715,.25),"vibes":(1.25,4,.20),"marimba":(.39,4.01,.17)}[v]
        out=tone([(1,1),(par,amp),(par*2.51,.045)],decay)
        out+=.14*np.sin(2*p)*fall(.082)+.22*air(380,2500)*fall(.012)
        if v=="vibes":
            out*=.94+.06*np.cos(tau*5.1*t)
    elif v=="flute":
        p+=.39*freq/440*np.sin(5.25*tau*t)*np.clip((t-.08)/.22,0,1)
        out=(np.sin(p)+.19*np.sin(2*p)+.085*np.sin(3*p))*(.75+.24*fall(.28))
        out+=air(850,4800)*(.032+.26*fall(.052))
        out+=.18*air(270,720)*fall(.033)
    elif v=="reed":
        out=np.zeros(n)
        for r,f in [(1,.57),(1.004,.43)]:
            out+=f*sum(vv*np.sin(p*r*h) for h,vv in ((1,.88),(2,.42),(3,.19),(4,.09),(5,.12),(7,.044),(8,.02)))
        out*=.8+.17*fall(.3)+.03*np.sin(tau*4.65*t)
        out+=.12*air(460,3300)*fall(.035)
    else:
        raise ValueError(v)
    env=(1-np.exp(-t/(att*.44)))*np.exp(-np.maximum(t-gate,0)/rel)
    env[-180:]*=np.linspace(1,0,180)
    return (out*env*velocity).astype(np.float32)


def space(src, rng, seconds):
    # Short early reflections and a decorrelated late field. Fold the tail across the loop.
    t = np.arange(round(RATE*seconds))/RATE
    h=rng.normal(0,1,len(t))*np.exp(-6.3*t/seconds)*np.minimum(1,t*21)
    h[:int(RATE*.022)]=0
    h=signal.sosfilt(signal.butter(2,[230,5700],fs=RATE,btype="bandpass",output="sos"),h)
    h*=.154/np.linalg.norm(h)
    for ms,amp in [(27,.11),(44,.095),(61,.067),(86,.051),(131,.045)]:
        h[int(RATE*(ms+rng.random()*4)/1000)]+=amp
    wet=signal.oaconvolve(src,h.astype(np.float32))
    wet[:len(wet)-len(src)]+=wet[len(src):]
    return wet[:len(src)]


def render(scene, score, midi):
    tempo=score["meta"]["tempo"]
    meter=CUES[scene][4]
    beat=60/tempo
    length=round(meter*sum(v["bars"] for v in score["form"])*beat*RATE)
    buf=np.zeros((length,2),np.float32)
    rng=np.random.default_rng(score["render"]["midi"]["seed"])
    scale=dict(solo=.75,comp=.59,answer=.60,bass=.67,brush=.62)
    if scene in ("dusk","festival"):
        scale["solo"]=.62
    if scene=="night":
        scale.update(comp=.48,answer=.44)
    for team,track in zip(score["arrangement"]["roster"], midi.tracks[1:],strict=True):
        pos=0
        playing={}
        for m in track:
            pos+=m.time
            if m.type=="control_change" and m.control==11:
                expression=m.value/100
            if m.type=="control_change" and m.control==7:
                level=m.value/96
            if m.type=="note_on":
                playing[m.note]=(pos,m.velocity,expression)
            if m.type!="note_off":
                continue
            start,vel,exp=playing.pop(m.note)
            start_s=start/PPQ*beat
            gate=(pos-start)/PPQ*beat
            cut=int(round(start_s*RATE))
            section=next(s for s in reversed(score["form"]) if start>=((s["start_bar"]-1)*meter*PPQ))
            pan=team["pan"]*.01
            if team["id"]=="brush":
                pan={36:0,37:-.23,38:.14,42:.39,50:.21,39:-.11}[m.note]
            pan*=score["mix_intent"]["width_map"][section["id"]]
            gain=scale[team["id"]]*level*exp
            note=instrument(team["synth_params"],m.note,gate,(vel/92)**1.36,rng)
            for c in range(2):
                spread=(np.cos if c==0 else np.sin)((1+pan)*np.pi/4)
                a=note*(spread*gain)
                use=min(len(a),length-cut)
                buf[cut:cut+use,c]+=a[:use]
                if use<len(a):
                    buf[:len(a)-use,c]+=a[use:]
        assert not playing
    mid=buf.mean(axis=1)
    for c in (0,1):
        buf[:,c]+=space(mid,rng,1.72 if scene in ("night","dusk") else 1.22)
    # Remove sub-bass rumble with circular pre-roll.
    sos=signal.butter(2,34,btype="highpass",fs=RATE,output="sos")
    for c in (0,1):
        buf[:,c]=signal.sosfilt(sos,np.r_[buf[-RATE:,c],buf[:,c]])[RATE:]
    meter_lu=pyln.Meter(RATE)
    goal=score["mix_intent"]["loudness_target"]
    buf*=10**((goal-meter_lu.integrated_loudness(buf))/20)
    buf=np.tanh(buf*.88)/.88
    buf*=min(.828/np.max(np.abs(buf)),10**((goal-meter_lu.integrated_loudness(buf))/20))
    return buf


def audit(scene, score, path):
    data,rate=sf.read(str(path),dtype="float32",always_2d=True)
    meter=pyln.Meter(rate)
    b=CUES[scene][4]*60/CUES[scene][3]
    def rms(x):
        return 20*np.log10(max(1e-9,np.mean(x*x)**.5))
    def unpack(s):
        k=round((s["start_bar"]-1)*b*rate)
        return data[k:k+round(s["bars"]*b*rate)]
    db=[round(float(rms(unpack(s))),1) for s in score["form"]]
    peak=np.max(np.abs(signal.resample_poly(data,2,1,axis=0)))
    seam=np.max(np.abs(data[-1]-data[0]))
    assert abs(len(data)/rate-b*sum(s["bars"] for s in score["form"]))<.001
    assert peak<1 and seam<.08 and min(db)<max(db)-2
    print(f"{scene:10} {len(data)/rate:.3f}s  {path.stat().st_size//1024}KiB  "
          f"{meter.integrated_loudness(data):.1f} LUFS  {20*np.log10(peak):.1f} dBTP  "
          f"seam {seam:.5f}  section RMS {db}",flush=True)


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out",type=Path,default=OUT)
    args.add_argument("--scores",type=Path)
    args.add_argument("--scene",choices=CUES)
    args.add_argument("--check",action="store_true",help="Measure existing MP3s only")
    opt=args.parse_args()
    for scene in ([opt.scene] if opt.scene else CUES):
        details=spec(scene)
        midi,raw=midi_document(scene,details,sequence(scene,details))
        if opt.scores:
            opt.scores.mkdir(exist_ok=True,parents=True)
            (opt.scores/(scene+".mid")).write_bytes(raw)
            (opt.scores/(scene+".json")).write_text(json.dumps(details,indent=2,ensure_ascii=False),encoding="utf-8")
        path=opt.out/(scene+".mp3")
        if not opt.check:
            opt.out.mkdir(exist_ok=True,parents=True)
            data=render(scene,details,midi)
            sf.write(str(path),data,RATE,compression_level=.44,bitrate_mode="VARIABLE")
        audit(scene,details,path)


if __name__=="__main__":
    main()
