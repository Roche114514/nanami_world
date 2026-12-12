"""Original score for the valley. Authoring only, never imported by the plugin.

Every token is one bar. Melody cells are eighth notes, '_' sustains, '.' rests,
1..7 are scale degrees, 0/v/u are the lower 7/6/5, a..e are the upper 1..5,
x is b6, y is #1, s is #4, z is #5. The same score feeds MIDI and the offline renderer.
"""

# title, single intent, key, quarter bpm, beats/bar, eighth-note displacement,
# solo, harmony, answer, section energies, fills, short-term mood, seed.
CUES = {
    "morning": ("露水邮差", "让第一批出门的脚步轻一些", "G", 96, 3, .018,
                "marimba","nylon","flute", [2,4,5,2,5,2], [12,24,29], "first light on wet grass", 218),
    "day": ("门外的风铃", "给来回穿梭的镇民一个轻快步子", "C", 103, 4, .075,
            "vibes","tines","nylon", [3,5,6,3,6,3], [10,17,28], "a bustling sunlit lane", 761),
    "afternoon": ("柠檬冰与旧书", "让午后翻账本的时间变慢", "F", 85, 4, .012,
                  "nylon","tines","marimba", [3,4,5,2,5,2], [7,15,26], "cool shade after lunch", 142),
    "dusk": ("小河对岸的灯", "让打烊前的街道暖起来", "D", 89, 3, .052,
             "flute","nylon","tines", [2,4,6,3,5,2], [9,19,27], "amber windows across the river", 304),
    "night": ("小镇睡着以后", "给夜间整理房间留出安静的空间", "Bb", 68, 4, .022,
              "felt","tines","glass", [1,3,4,1,3,1], [11,22], "small pools of moonlight", 822),
    "festival": ("挂满彩旗的街", "让玩家一听就知道今天有活动", "A", 119, 4, .041,
                 "reed","nylon","vibes", [4,6,8,3,8,4], [8,15,25,35], "lanterns and dancing feet", 406)
}

REFERENCE = [
    dict(track="舒曼《异国和异国的人民》", borrow="高音讲一句，内声部在句尾回答"),
    dict(track="德彪西《亚麻色头发的少女》", borrow="保留和弦余韵之间的空隙")
]
MATERIAL = dict(motif="一小节内三度上扬，向下跳四度，再下行一步。短短长，尾音拉开。",
                character="在街头互相招呼，从提问落向安心。", stated_in=["A"], development_mode="加工处理")

# Each scene has its own chord path, arpeggiation, rhythm and response. A2 is written out.
# Section pairs are (one harmonic region per bar, notated head).
MUSIC = {
  "morning": [
    ("I69 V7", "...... ...235"),
    ("I69 IIIm7 IVmaj7 V7 IIIm7 VI7 IIm7 V7",
     "35.2_1 0_12.3 6_53_4 2__... .35.75 3_2.35 6_4321 2__..5"),
    ("IVmaj7 IVm6 IIIm7 VIm7 IIm7 V7",
     "a_.65. x_54_2 35.7_5 6_.31. 24.6a6 5__.32"),
    ("VIm7 III7 IVmaj7 V7",
     "1__..v 0__..3 4_.321 2___.5"),
    ("I69 III7 VIm7 I7 IVmaj7 IIIm7 IIm7 V7",
     "35.2_1 0_23.7 a_7653 5__..3 46a.65 3_.201 2_4312 5__..2"),
    ("I69 V7", "1___.. ......")
  ],
  "day": [
    ("Imaj7 VI7 IIm7 V7","........ ...3..y. 2_..4_6. 5__...23"),
    ("I69 VI7 IIm7 V7 IIIm7 VIm7 IIm7 V7",
     ".35.2_1_ .32.1..y 2__4.61. 2___...2 35.7__a7 6__3.21. .2465_42 5___...."),
    ("IVmaj7 IVm6 IIIm7 VI7 IIm7 II7 IIm7 V7",
     "a_65.46. x__5.42. 35.7.a75 3___..32 4__6a_.6 5.s.23s5 6_.4.21. 2__...05"),
    ("VIm7 III7 VIm7 I7 IVmaj7 IVm6",
     "3_..1_.v 0__...30 1__...v. 15_...3. 46_5..4. x___..52"),
    ("I69 VI7 IIm7 V7 IIIm7 VIm7 IIm7 V7",
     ".35.2_1_ .32.y.35 6_.a6_54 2__..235 7_5.a_75 6_.31_3. .24.6_42 5_..32_0"),
    ("I69 V7", "1____... .....0..")
  ],
  "afternoon": [
    ("IVmaj7 V7","..6_..5. 2___...."),
    ("Imaj7 III7 VIm7 Vm7 IVmaj7 IIIm7 IIm7 V7",
     "35.2__1. 0_..3_z7 a__..653 5___..24 6_.5.4_1 .35..2_0 2__1..v1 2___...."),
    ("IVmaj7 I7 IVmaj7 IVm6 I69 VI7 IIm7 V7",
     "6..5a_65 3__..15. .46a..65 x_5..42. 3___5.21 3__..32y 2.4.6_1. 0__...vu"),
    ("IIIm7 VIm7 IIm7 V7 IIm7 V7",
     "0__..23. 1___.... v__.1.24 2_..5_.. 4_.62_.. .02.5..."),
    ("Imaj7 III7 VIm7 I7 IVmaj7 IVm6 IIIm7 VI7 IIm7 V7",
     "35.2__1. 0.2.3_z7 a__b.a65 3___..15 6_..4_65 4__..2.1 3_..57_5 3_..2_y. 2__4..21 2___..30"),
    ("I69 I69","1____... ........")
  ],
  "dusk": [
    ("IVmaj7 Imaj7 IIm7 V7", "...... ..3.21 v_..12 5__..."),
    ("Imaj7 IIIm7 IVmaj7 I7 IVmaj7 IVm6 IIIm7 V7",
     "35.2_1 0___23 4__65. 3_1... .46a_6 x_54_2 3___02 5___.."),
    ("VIm7 III7 VIm7 II7 IIm7 V7 IIIm7 VIm7",
     "a__7_6 7_.z3. 6_32.1 2__s.. 4_6a_6 5_42.5 3_.20. 1___.."),
    ("IVmaj7 IIIm7 IIm7 V7", "6___54 3__..0 v__..1 2__..."),
    ("Imaj7 IIIm7 IVmaj7 Vm7 IVmaj7 IVm6 IIIm7 VI7 IIm7 V7",
     "35.2_1 0_.235 6_5a_6 5___4. .46a65 x__5_4 3___20 1_..3. 4_2.1v 0___.."),
    ("I69 I7", "1____. ....3.")
  ],
  "night": [
    ("Imaj7 I69", "........ .....0.."),
    ("Imaj7 VIm7 IVmaj7 V7 IIIm7 VIm7 IIm7 V7",
     "3_5.2__1 v____... .1_4.6_5 2____... 0_..3.5. 6___5.31 2__..1_v 0___...."),
    ("IVmaj7 IVm6 IIIm7 VI7 IIm7 V7",
     "6__..54. x___...2 3_57__5. 3___.... 4__2.1_v u____..."),
    ("VIm7 IIIm7 IVmaj7 V7", "1____... 0_...3_. 4____... 2___...."),
    ("I69 VIm7 IVmaj7 IVm6 IIIm7 VIm7 IIm7 V7",
     "3_5.2__1 v_..1_35 6____5.4 2___.... 3_..5__2 1__..v.1 2___1_v. 0_____.."),
    ("I69 Imaj7", "1_____.. ........")
  ],
  "festival": [
    ("I69 IVmaj7 IIm7 V7", ".3.5..35 6_..a.65 42.46.21 2__..235"),
    ("I69 VI7 IIm7 V7 IIIm7 VI7 IIm7 V7",
     "35.2_1.3 5.3.2y.3 6.6a.654 5___..25 7.75.a75 3.3.21.y 2.42.4a6 5_..5_.."),
    ("IVmaj7 V7 IIIm7 VIm7 II7 V7 I69 I7",
     ".46a.6a. b_7.a_75 35.7.a75 6__..623 s_.25s6. 5.2.507. a__76.53 5___..35"),
    ("IVmaj7 IVm6 IIIm7 VI7 IIm7 V7",
     "6_.4.1v1 2_4.x_54 3__..0.3 1..y23.2 4_2..v.1 2___..25"),
    ("I69 III7 VIm7 I7 IVmaj7 IVm6 IIIm7 VI7 IIm7 V7",
     "35.2_1.3 z.7.z7a7 a_75.6a. 5_.35.31 46a.b.a6 x_5.4_2. 35.7.a75 3.2.y_35 6_4.a654 5_2..0.2"),
    ("I69 V7", "1_.3.5.. 2__..0..")
  ],
}

# Scale root offsets, chord class and voicing relative to C. Low root goes to the bass.
HARMONY = {
    "I69":(0,"69",(4,7,9,14)), "Imaj7":(0,"maj7",(4,7,11,14)), "I7":(0,"7",(4,7,10,14)),
    "IIm7":(2,"m7",(5,9,12,16)), "II7":(2,"7",(6,9,12,16)),
    "IIIm7":(4,"m7",(7,11,14,16)), "III7":(4,"7",(8,11,14,16)),
    "IVmaj7":(5,"maj7",(5,9,12,16)), "IVm6":(5,"m6",(5,8,12,14)),
    "V7":(7,"7",(5,9,11,14)), "Vm7":(7,"m7",(5,10,14,17)),
    "VIm7":(9,"m7",(4,7,12,16)), "VI7":(9,"7",(4,7,13,16))
}
TONIC = {"G":67,"C":60,"F":65,"D":62,"Bb":58,"A":69}
STEPS = dict(zip("uv01234567abcdexysz",(-5,-3,-1,0,2,4,5,7,9,11,12,14,16,17,19,8,1,6,8),strict=True))
SECTIONS = ("I","A","B","D","A2","O")

# GM programs are zero based. All voices are synthesized from their own partials and envelopes.
# Name, register, attack ms, release ms, brightness. Percussion is unpitched.
SOUNDS = {
    "nylon": (24,"尼龙弦拨奏","G2-D5",3,182,"暖，拨弦瞬态明亮"),
    "tines": (4,"簧片电钢","C3-G5",6,285,"柔和，起音带金属泛音"),
    "felt": (0,"弱音毡钢琴","E3-D5",7,435,"暗，轻微弦拍"),
    "marimba": (12,"轻槌木琴","C4-G5",2,200,"圆润，短木击"),
    "vibes": (11,"颤音琴","C4-G5",4,320,"短促非谐波，余音柔和"),
    "flute": (73,"气声木笛","C4-A5",42,91,"温和，延音带浅颤音"),
    "reed": (21,"小手风琴","D4-B5",28,95,"中亮，双簧轻拍"),
    "glass": (10,"玻璃音乐盒","C5-G6",5,440,"清亮、收束快"),
    "bass": (32,"拨弦低音提琴","D1-B2",7,124,"木质，保留二三次泛音"),
    "brush": (0,"鼓刷、木边、沙锤和底鼓","75Hz-9kHz",2,45,"柔软瞬态，抑制刺耳高频")
}


def chord_name(key, roman):
    offset, suffix, _ = HARMONY[roman]
    names = ("C","Db","D","Eb","E","F","Gb","G","Ab","A","Bb","B") if key in ("F","Bb") else (
        "C","C#","D","D#","E","F","F#","G","G#","A","A#","B")
    return names[(TONIC[key]+offset)%12]+suffix


def spec(scene):
    title, mission, key, tempo, beats, swing, solo, comp, answer, energy, fills, mood, seed = CUES[scene]
    intent = dict(one_thing=mission, reference_pair=REFERENCE,listener_situation="经营小镇时低音量反复聆听，注意力在地图",
                  emotional_arc=[dict(section=s,mood=m,value=v) for s,m,v in zip(
                      SECTIONS,("探头","问候","喜悦","留白","重逢","回望"),energy)])
    meta = dict(title=title,key=key+" major",mode="",meter=f"{beats}/4",tempo=tempo,
                style_layer="mc-style-jazz", style_layers=[],fusion_note="",deliverable=["full_mix","midi"],
                upstream=dict(brief="经营小镇的分时段循环配乐"))
    form = []
    start = 1
    for i,(chords,melody) in enumerate(MUSIC[scene]):
        size=len(chords.split())
        phrase=dict(id=SECTIONS[i],name=("Intro","Verse","Instrumental","Bridge","Chorus","Outro")[i],
                    bars=size,start_bar=start,harmony="|"+"|".join(chords.split())+"|",
                    harmony_letters="|"+"|".join(chord_name(key,x) for x in chords.split())+"|",
                    melody_register=("中","中","中高","中低","中高","中")[i],
                    development=("fragment","repeat","vary","contract","recap+vary","fragment")[i],
                    energy=energy[i],events=[[],["bass_in"],["answer_in"],["brush_out"],["brush_in"],["brush_out"]][i],
                    note=("引出短句","三五二一问候","扩张到上方主音","舍去鼓组，收短尾句","动力再现，换尾","留出接回开头的空拍")[i])
        form.append(phrase)
        start+=size
    seconds=round((start-1)*beats*60/tempo)
    meta["target_duration"]="%d:%02d"%divmod(seconds,60)
    tracks=[]
    for ident,voice,ch,role,entry,exit_,pan in (
        ("solo",solo,1,"旋律","A" if scene=="morning" else "I","end",3),("comp",comp,2,"和声铺底","I","end",-28),
        ("answer",answer,3,"色彩","B","O",36),("bass","bass",4,"低频","A","end",0),
        ("brush","brush",10,"律动","A","O",9)):
        program,name,band,att,rel,bright=SOUNDS[voice]
        tracks.append(dict(id=ident,instrument=name,role=role,band=band,entry=entry,exit=exit_,
                           midi=dict(program=program,bank=0,channel=ch),
                           synth_params=dict(voice=voice,attack_ms=att,release_ms=rel,colour=bright),pan=pan))
    depth=dict(solo="前景",comp="中景",answer="中景",bass="中景",brush="背景")
    curve=dict(zip(SECTIONS,energy))
    arrangement=dict(roster=tracks,energy_curve=curve,depth_map=depth,
      bass_kick_relation=dict(mode="交织式",detail="低音落在强拍，轻鼓只强调换句"),
      spectrum_budget=[dict(band="中高",owner="solo",competitors=["answer"],resolution="句尾留空时回答")],
      hooks=dict(arrangement_hook=dict(what="三五二一的问候与异侧短答",first_at="A",recurs_at=["A2"])),
      subtraction_events=[dict(at=dict(section="D",bar_offset=0),what="撤去鼓刷和底鼓",why="空出桥段的弱拍")],
      groove=dict(feel="straight" if swing<.04 else "shuffle",quantize_policy=0.5+swing,
                  push_pull=[dict(part="bass",offset_ms=-6,note="轻推正拍"),dict(part="solo",offset_ms=14,note="收后一点")],
                  fill_policy=dict(bars=fills,rationale="长音间隙短答，避开每四小节一次的惯性")))
    mix=dict(mood=mood,sound_stage=[dict(id=t["id"],pan=t["pan"],depth=depth[t["id"]]) for t in tracks],
             dynamics=dict(target_DR_dB=12,notes=["桥段的空间收窄，末句留尾音"]),
             width_map=dict(zip(SECTIONS,[.64,.8,1.0,.56,1,.65])),
             loudness_target=(-20 if scene=="night" else -17 if scene=="festival" else -18))
    render=dict(midi=dict(seed=seed,instrument_map={t["id"]:t["synth_params"]["voice"] for t in tracks}),
                suno=dict(style_prompt=f"{mood}, {solo} over {comp}, quiet acoustic bass, open cadences",exclude=["vocals","fade out"]))
    checks=dict(self_audit=["1-5 场景单一，两个参照分别处理声部与留白。逐段相接，桥段收束。",
        "6-12 鼓组提前退出，副属与借用小和弦改变色彩，问答和律动位置明确，宽度随段落变化。",
        "13-17 长度按拍号与速度推算。单风格器乐，未使用人声生成。",
        "18-20 原句、变体与动力再现逐段展开，和弦双记为 ASCII。"],
        exemptions=["15、16 为无人声器乐。17 为小编制轻爵士配乐，不混用其他风格。"])
    return dict(spec_version="1.0",meta=meta,intent=intent,material=MATERIAL,form=form,arrangement=arrangement,
                vocal={},mix_intent=mix,render=render,checks=checks,messages=[])
