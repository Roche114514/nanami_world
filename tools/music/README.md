# 《柳湾》 · Nanami Pixel — Willow Bend

[游戏中的循环版](../../web/assets/town/willow.mp3) · [分轨 MIDI](Willow.mid) · [编曲说明](Willow.ARR-SPEC.yaml) · [播放器](../../web/js/tycoon/audio.js)

v0.8.1 经营小镇使用这首本地乐曲。主菜单保留原有的《Afterglow v4》。新曲沿用明亮的合成主音、短尾钢琴和三拍乐句在七拍中错开的写法。调性为 C 大调，速度 88 BPM，拍号 7/4，全长 36 小节，单轮约 171.818 秒。

- 第 3 小节先听 E、G、C、B、A。前四音为八分音符，最后一个音停一拍。之后的句子改变起拍位置、跳进方向和收尾。
- 钢琴保持轻巧的脉动。第 19–21 小节减薄织体，让长笛接过旋律。主音、长笛和钢片琴轮流出现，给文字与脚步声留出空间。
- 游戏里的时钟只控制音量和音色。进出房间、天气变化、节庆和快进都沿用当前曲位。主菜单与小镇共用音乐播放权。

## 修改与检查

乐谱为标准 MIDI 1 型，96 PPQ，含节拍轨和九个声部。导入工作站时保留音符长度、力度和音符之间的空隙。MIDI 只含演奏数据，音源与混响由工作站提供。游戏无需工作站或额外 Python 音频库。

FL Studio 21 渲染时先播放末尾四小节建立混响，再截取完整的 36 小节。以 44.1 kHz 双声道导出，处理首尾衔接并编码为 192 kbps MP3。查看循环接缝时需解码后检查。当前成品约 −20.1 LUFS，真峰值约 −3.8 dBTP。替换文件时同步调整播放器里的静态资源版本，并在浏览器检查实际播放。

以下命令在插件根目录运行。检查脚本需要 mido、numpy、PyYAML 和支持 MP3 的 soundfile。

```powershell
python -B tools/music/check_willow.py
python -B tests/experiment_tycoon_council_ui.py --all
```

第一项核对曲式、主题音高、声部进入与退出、同音重叠、旋律交接、时长、动态和首尾采样。第二项通过 Edge 检查游戏的声音输出及窗口切换。旧版的 `tools/town_score.py` 和 `tools/render_town_music.py` 对应此前的六首分时曲，不参与《柳湾》的生成。
