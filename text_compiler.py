"""「以文生像素」造物编译器：仅靠纯文本 LLM 一次产出智能物件规范与受限色槽像素矩阵。

零 VLM、零生图模型、零本地显存消耗；任何阶段异常均 fail-open 退回规则启发式造物。
"""

from __future__ import annotations

import base64
import html
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

from . import plugin_logger
from . import danganronpa_catalog, sprite_pack, venue_semantics, weather
from .schema import (
    DEFAULT_ACTOR_PIXELS_16X24,
    DEFAULT_ACTOR_SLOT_COLORS,
    DEFAULT_SLOT_COLORS,
    MAX_BRIEF_CHARS,
    MAX_DETAIL_CHARS,
    MAX_NAME_CHARS,
    MAX_SPACE_HEIGHT,
    MAX_SPACE_WIDTH,
    MIN_SPACE_HEIGHT,
    MIN_SPACE_WIDTH,
    TERRAIN_TILE_NAMES,
    TILE_CATALOG,
    clamp_int,
    clip_text,
    default_appearance,
    normalize_appearance,
    normalize_blueprint,
    normalize_pixel_grid,
    normalize_slot_colors,
    normalize_terrain_tile,
)

logger = plugin_logger(__name__)

_THINK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)

_ITEM_SYSTEM_PROMPT = """你是像素风文字世界的造物编译器。用户输入一句物品描述，你必须只输出一个合法 JSON 对象（不要 markdown 围栏、不要解释），同时完成：
1. 规范化物品属性（客观白描 + 正交能力组件 traits + 需求效应 effects）；
2. 用受限 7 色槽画一张清晰的 16x16（或指定尺寸）透明底像素图（必须给出 1-2 个状态帧）。

受限色槽字符规范（每行长度必须严格等于宽度，只能用下面 7 个字符）：
- `.` 透明背景
- `o` 深色外描边
- `1` 物品固有主色
- `2` 受光高光
- `3` 暗部阴影
- `a` 主点缀色（如热饮液体、灯光、屏幕、果酱、锁孔）
- `b` 次点缀色（如热气、纸面字迹、按钮、高反光）

可用组件 traits（按需只选 1-3 个，没用到的组件不要写进 traits）：
- portable: {"weight": "light"|"heavy"}
- surface: {"capacity": 4}  （桌/架/柜顶等承载面）
- container: {"capacity": 6, "key_tag": "", "is_open": false, "is_locked": false}
- consumable: {"max_uses": 2, "uses_left": 2, "consume_verb": "喝"|"吃"|"用", "on_empty": "keep_empty"|"vanish", "empty_name": "空容器名", "empty_brief": "空了的白描"}
- thermal: {"cool_minutes": 45, "temp": "hot"|"warm"|"cold"}
- switchable: {"provides_light": true|false, "is_on": false, "on_brief": "开启时白描", "off_brief": "关闭时白描"}
- restable: {"energy_regen_per_min": 0.015, "comfort": 0.8, "occupied_by": null}
- activity: {"domain": "game"|"reading"|"music"|"hobby", "progress_unit": "关"|"页"|"首"|"次", "progress": 0, "battery": null|100, "battery_cost": 10}
- inscribable: {"writable_by_ai": true|false, "max_entries": 12, "entries": []}
- portal: {"target_space_id": "", "target_x": 5, "target_y": 2, "is_open": true}

参考范例 1（热抹茶杯，16x16）：
{"name":"热抹茶杯","brief":"一只粗陶小杯，装着热抹茶","detail":"绿釉粗陶杯温热着，杯面还浮着一层细腻茶沫。","tags":["drink","cozy"],"footprint":[1,1],"placement":"any","solid":false,"traits":{"portable":{"weight":"light"},"consumable":{"max_uses":2,"uses_left":2,"consume_verb":"喝","on_empty":"keep_empty","empty_brief":"喝空的绿釉粗陶杯"},"thermal":{"cool_minutes":45,"temp":"hot"}},"effects":{"energy_delta":0.06,"sleep_pressure_delta":-0.02,"mood_v_delta":0.07,"satisfies":["warmth","comfort"],"domain":null},"sprite":{"w":16,"h":16,"slot_colors":{"o":"#21181b","1":"#7a9c6d","2":"#b4d4a5","3":"#4d6643","a":"#5ec46a","b":"#e6f2ff"},"frames":{"default":[".....b....b.....","....b....b......","................","...ooooooooo....","..o2aaaaaaa1o...","..o1ooooooo1oo..","..o111111111o1o.","..o111221111o.o.","..o111111111oo..","..o311111133o...","...o3333333o....","....ooooooo.....","................","................","................","................"],"empty":["................","................","................","...ooooooooo....","..o233333331o...","..o1ooooooo1oo..","..o111111111o1o.","..o111221111o.o.","..o111111111oo..","..o311111133o...","...o3333333o....","....ooooooo.....","................","................","................","................"]}}}

参考范例 2（香薰小夜灯，16x16）：
{"name":"玻璃小夜灯","brief":"一盏琥珀色玻璃小夜灯","detail":"圆圆的磨砂玻璃罩，底座是深色木头。","tags":["light","cozy"],"footprint":[1,1],"placement":"any","solid":false,"traits":{"portable":{"weight":"light"},"switchable":{"provides_light":true,"is_on":false,"on_brief":"透着柔光的玻璃小夜灯","off_brief":"灭着的玻璃小夜灯"}},"effects":{"energy_delta":0.0,"sleep_pressure_delta":0.0,"mood_v_delta":0.05,"satisfies":["safety","cozy"],"domain":null},"sprite":{"w":16,"h":16,"slot_colors":{"o":"#21181b","1":"#d9a773","2":"#ffe2ba","3":"#8f6239","a":"#ffda6b","b":"#6b4b33"},"frames":{"off":["................","......oooo......","....oo2211oo....","...o22111133o...","...o21111113o...","...o11111113o...","....o333333o....","....obbbbbbo....","...oobbbbbboo...","...oooooooooo...","................","................","................","................","................","................"],"on":["................","......oooo......","....ooaaaaoo....","...o2aaaaaaaao..","...o2aaaaaaaao..","...oaaaaaaaaao..","....oaaaaaaao...","....obbbbbbo....","...oobbbbbboo...","...oooooooooo...","................","................","................","................","................","................"]}}}

注意：
- brief 严格不超过 25 个字，客观白描，不要写成诗或系统提示；
- detail 严格不超过 60 个字；
- frames 至少包含 "default"（或对应状态名）一帧，每帧行数严格等于 h、每行字符数严格等于 w。"""

_ACTOR_SYSTEM_PROMPT = """你是像素画师。请根据角色名称和外貌描述，只输出一个合法 JSON 对象，画一张 16x24 透明底静态像素小人（头身比 Q 版正面立绘）。
只能使用 7 个字符：`.` 透明、`o` 深色描边、`1` 主发色或衣服主色、`2` 高光、`3` 暗部鞋袜/阴影、`a` 点缀色（发卡/领结/装饰）、`b` 肤色。
输出格式：
{"accent_color":"#e8a2b8","slot_colors":{"o":"#201721","1":"#c9a8b8","2":"#ecd5e0","3":"#4f5666","a":"#84b89a","b":"#ffe2cf"},"pixels":["...16字符共24行..."]}"""

_MAP_SYSTEM_PROMPT = """你是像素风文字世界的空间建筑师。请根据用户的场景描述与指定尺寸，只输出一个合法 JSON 对象（不要 markdown 围栏、不要多余解释），构造出可直接游玩和搭建的二维离散格网地图。

可用地形/墙体方块 tile_id：
- 室内地板：wood_floor（暖木地板）、dark_wood（胡桃木板）、tatami（日式榻榻米）、carpet_pink（樱粉软毯）、carpet_blue（星夜地毯）、stone_tile（复古石砖）
- 户外地形：cobble（鹅卵石道）、grass（青翠草地）、flower_grass（繁花草坪）、sand（暖金沙地）、water（池水，不可行走）、hedge（灌木篱笆，不可行走）
- 墙体隔断（is_wall=true，可挂墙物）：brick_wall（红砖墙）、wood_wall（木质墙）、white_wall（奶油白墙）、glass_wall（玻璃隔断）

可用调色板 palette_id：warm_stardew, cream_pastel, cyber_game, zen_moss, late_night_neon

JSON 结构规范：
{
  "name": "空间名称(<=12字)",
  "width": 16,
  "height": 12,
  "palette_id": "warm_stardew",
  "ambient_phrase": "一句话环境白描(<=55字)",
  "base_tile": "wood_floor",
  "tile_regions": [
    {"tile_id": "wood_wall", "x": 0, "y": 0, "w": 16, "h": 1, "hollow": false},
    {"tile_id": "tatami", "x": 1, "y": 2, "w": 6, "h": 5, "hollow": false},
    {"tile_id": "brick_wall", "x": 8, "y": 2, "w": 6, "h": 6, "hollow": true}
  ],
  "placements": [
    {"blueprint_id": "default_desk", "x": 3, "y": 3},
    {"blueprint_id": "default_hot_drink", "x": 3, "y": 3}
  ],
  "custom_blueprints": []
}

设计规则：
1. 若用 hollow=true 围出隔断墙，务必给房间留出门洞，不要把角色或中心封闭死；
2. 只能使用用户提示里列出的可用 blueprint_id（如缺特别关键物件，最多在 custom_blueprints 中新造 1-2 个 16x16 蓝图）；
3. placement="wall" 的挂钟/房门/海报要放在墙体格（如 y=0 或内墙格）；2x1 桌子（如 default_desk）放后，小物可放在同坐标叠上桌面（z=1）；
4. 预留足够的落脚通路（建议放置 7-14 件错落有致的物件）。"""


def _default_adapter() -> Any:
    try:
        from application.runtime.context import try_get_app_runtime

        runtime = try_get_app_runtime()
        manager = getattr(runtime, "llm_manager", None) if runtime is not None else None
        adapter = getattr(manager, "llm_adapter", None)
        if adapter is not None:
            return adapter
    except Exception:
        pass

    try:
        from ai.llm.adapter_factory import LLMAdapterFactory
        from config.config_manager import ConfigManager

        manager = ConfigManager()
        provider, model, base_url, api_key = manager.get_llm_api_config()
        if not provider:
            return None
        return LLMAdapterFactory.create_adapter(
            **manager.merged_llm_factory_kwargs(
                provider,
                {"llm_provider": provider, "api_key": api_key, "base_url": base_url, "model": model},
            )
        )
    except Exception:
        return None


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = _THINK_RE.sub("", str(raw_text or "")).strip()
    text = _FENCE_RE.sub("", text).strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass

    start = text.find("{")
    while start >= 0:
        depth = 0
        for idx in range(start, len(text)):
            ch = text[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        parsed = json.loads(text[start : idx + 1])
                        if isinstance(parsed, dict):
                            return parsed
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None


def _load_vision_image_block(image_path: str | Path | None) -> dict[str, Any] | None:
    if not image_path:
        return None
    try:
        p = Path(image_path)
        if not p.is_file() or p.stat().st_size > 4 * 1024 * 1024:
            return None
        ext = p.suffix.lower()
        mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
        mime = mime_map.get(ext)
        if not mime:
            return None
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}
    except Exception:
        return None


def _ask_llm_json(
    system_prompt: str,
    user_prompt: str,
    *,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 12.0,
    max_tokens: int = 900,
    image_path: str | Path | None = None,
    require_image: bool = False,
    meta_out: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    adapter = (adapter_provider or _default_adapter)()
    if adapter is None:
        return None
    box: dict[str, Any] = {}
    done = threading.Event()

    supports_vision = False
    try:
        fn = getattr(adapter, "supports_native_vision", None)
        supports_vision = bool(fn() if callable(fn) else fn)
    except Exception:
        supports_vision = False

    img_block = _load_vision_image_block(image_path) if supports_vision else None
    if require_image and not img_block:
        return None

    def _call(content: Any) -> dict[str, Any] | None:
        resp = adapter.chat(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            stream=False,
            temperature=0.35,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        raw_content = str(getattr(adapter.decode_response(resp), "content", "") or "")
        return _extract_json_object(raw_content)

    def _work() -> None:
        try:
            if img_block is not None:
                try:
                    parsed = _call([{"type": "text", "text": user_prompt}, img_block])
                    if parsed is not None:
                        box["parsed"] = parsed
                        box["used_vision"] = True
                        return
                except Exception as exc:
                    logger.debug("nanami_world: 附带参考图调用失败，回退纯文本模式: %s", exc)
            if require_image:
                return
            box["parsed"] = _call(user_prompt)
            box["used_vision"] = False
        except Exception as exc:
            box["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            done.set()

    thread = threading.Thread(target=_work, name="nanami-world-compiler", daemon=True)
    thread.start()
    if not done.wait(timeout_sec):
        logger.info("nanami_world: 文字造物 LLM 超时（%.1fs），切换规则兜底", timeout_sec)
        return None
    if box.get("error"):
        logger.info("nanami_world: 文字造物 LLM 调用失败（%s），切换规则兜底", box["error"])
        return None
    if meta_out is not None:
        meta_out["used_vision"] = bool(box.get("used_vision"))
    parsed = box.get("parsed")
    return parsed if isinstance(parsed, dict) else None


def _generic_pixel_box(w: int, h: int, shape: str = "box") -> list[str]:
    silhouettes = {
        "filament": ("....33", "...331", "..33.1", "..3.1.", ".33.1.", ".3.1..", ".3.1..", "3a1...", "aa...."),
        "fragment": ("..22.1..", ".o22.o1.", ".o12o...","..oo..2.", ".....2o.", ".1o..o.."),
        "tool": ("oo.oo.....", "o2.2o.....", ".o2o......", "..o2o.....", "...o22o...", "....o22o..", ".....o2o..", "......oo.."),
        "receipt": ("..o.o.oo", ".o22222o", ".o2o2o2o", ".o2222o.", ".o2o2o..", ".o222o..", ".oo.o..."),
        "clock": ("...oooo...", "..o2222o..", ".o222222o.", ".o222o22o.", ".o22oo22o.", ".o2o2222o.", ".o222222o.", "..o2222o..", "...oooo..."),
        "key": ("..oooo....", ".o2222o...", ".o2..2o...", ".o2222o...", "..oo2o....", "....o2o...", ".....o2o..", "......o2o.", "......o22o", ".......oo."),
    }
    if shape in silhouettes:
        motif = silhouettes[shape]
        left = "." * ((w - len(motif[0])) // 2)
        top = [("." * w)] * ((h - len(motif)) // 2)
        return normalize_pixel_grid(top + [(left + row).ljust(w, ".") for row in motif], w, h, auto_outline=False)
    if shape == "cup":
        rows = [
            "................",
            "................",
            "................",
            "...oooooooooo...",
            "..o2aaaaaaaa1o..",
            "..o1oooooooo1oo.",
            "..o111122111o1o.",
            "..o111111111o1o.",
            "..o111111111oo..",
            "..o311111133o...",
            "...o3333333o....",
            "....ooooooo.....",
            "................",
            "................",
            "................",
            "................",
        ]
        return normalize_pixel_grid(rows, w, h, align_bottom=True)
    if shape == "lamp":
        rows = [
            "................",
            ".....oooooo.....",
            "....o22aa11o....",
            "...o22aaaa33o...",
            "..o22aaaaaa33o..",
            "..oooooooooooo..",
            "......o33o......",
            "......o33o......",
            "......o33o......",
            ".....oo33oo.....",
            "....oooooooo....",
            "................",
            "................",
            "................",
            "................",
            "................",
        ]
        return normalize_pixel_grid(rows, w, h, align_bottom=True)
    if shape == "book":
        rows = [
            "................",
            "...oooooooooo...",
            "..o3o22222222o..",
            "..o3o111aa111o..",
            "..o3o11bbbb11o..",
            "..o3o11111111o..",
            "..o3o11bbbb11o..",
            "..o3o11111111o..",
            "..o3o11111111o..",
            "..o3o33333333o..",
            "...oooooooooo...",
            "................",
            "................",
            "................",
            "................",
            "................",
        ]
        return normalize_pixel_grid(rows, w, h, align_bottom=True)
    # 默认小方块物件图标
    grid = []
    for y in range(h):
        line = []
        for x in range(w):
            if 3 <= x < w - 3 and 4 <= y < h - 2:
                if x in (3, w - 4) or y in (4, h - 3):
                    line.append("o")
                elif y == 5:
                    line.append("2")
                elif y >= h - 5:
                    line.append("3")
                elif x in (w // 2 - 1, w // 2) and y in (h // 2, h // 2 + 1):
                    line.append("a")
                else:
                    line.append("1")
            else:
                line.append(".")
        grid.append("".join(line))
    return grid


def _fallback_item_from_text(prompt_text: str, preferred_size: tuple[int, int]) -> dict[str, Any]:
    text = str(prompt_text or "").strip() or "神秘小物件"
    name = clip_text(re.split(r"[，,。！？\s]+", text)[-1], 8, "") or clip_text(text, 8, "自定义物件")
    if len(name) > 8:
        name = name[-8:]
    w, h = preferred_size
    traits: dict[str, Any] = {}
    tags: list[str] = ["custom"]
    footprint = [1, 1]
    placement = "any"
    solid = False
    shape = "box"
    slot_colors = dict(DEFAULT_SLOT_COLORS)

    if any(k in text for k in ("桌", "台", "柜台", "架")):
        traits["surface"] = {"capacity": 4}
        footprint = [2, 1] if w >= 24 else [1, 1]
        placement = "floor"
        solid = True
        tags.append("furniture")
    elif any(k in text for k in ("沙发", "床", "榻", "毯", "椅")):
        traits["restable"] = {"energy_regen_per_min": 0.015, "comfort": 0.8, "occupied_by": None}
        footprint = [2, 2] if w >= 24 else [1, 1]
        placement = "floor"
        solid = False
        tags.append("rest")
    elif any(k in text for k in ("门", "闸", "通道")):
        traits["portal"] = {"target_space_id": "", "target_x": 5, "target_y": 2, "is_open": False}
        placement = "any"
        solid = True
        tags.append("door")
    elif any(k in text for k in ("箱", "盒", "抽屉", "柜")):
        traits["portable"] = {"weight": "light"}
        traits["container"] = {"capacity": 6, "key_tag": "brass_key" if "锁" in text else "", "is_open": False, "is_locked": "锁" in text}
        solid = True
        tags.append("storage")
    else:
        traits["portable"] = {"weight": "light"}

    if any(k in text for k in ("灯", "蜡烛", "夜灯", "台灯")):
        traits["switchable"] = {"provides_light": True, "is_on": False, "on_brief": f"亮着的{name}", "off_brief": f"灭着的{name}"}
        shape = "lamp"
        tags.append("light")
    elif any(k in text for k in ("杯", "茶", "咖啡", "可可", "水", "奶", "汤")):
        traits["consumable"] = {"max_uses": 2, "uses_left": 2, "consume_verb": "喝", "on_empty": "keep_empty", "empty_brief": f"喝空的{name}"}
        if any(k in text for k in ("热", "温", "烫")):
            traits["thermal"] = {"cool_minutes": 45, "temp": "hot"}
        shape = "cup"
        tags.append("drink")
    elif any(k in text for k in ("蛋糕", "饼", "糖", "点心", "果", "面包", "饭")):
        traits["consumable"] = {"max_uses": 2, "uses_left": 2, "consume_verb": "吃", "on_empty": "vanish", "empty_brief": "吃光了"}
        tags.append("food")
    elif any(k in text for k in ("本", "日记", "纸", "便签", "便利贴", "信")):
        traits["inscribable"] = {"writable_by_ai": True, "max_entries": 12, "entries": []}
        shape = "book"
        tags.append("paper")
    elif any(k in text for k in ("掌机", "游戏", "书", "琴", "音乐", "画")):
        domain = "game" if any(k in text for k in ("游戏", "掌机")) else ("music" if any(k in text for k in ("琴", "音乐")) else "reading")
        traits["activity"] = {"domain": domain, "progress_unit": "关" if domain == "game" else "次", "progress": 0, "battery": 80 if "电" in text or "机" in text else None, "battery_cost": 10}
        shape = "book" if domain == "reading" else "box"
        tags.append(domain)

    for keywords, silhouette in (
        (("发丝", "纤维", "细发"), "filament"),
        (("碎片", "碎屑", "碎渣", "金属屑"), "fragment"),
        (("扳手", "剪刀", "刀片", "螺丝刀"), "tool"),
        (("票根", "凭证", "收据", "纸片", "撕裂"), "receipt"),
        (("钟表", "时钟", "表盘", "计时器", "挂钟"), "clock"),
        (("钥匙",), "key"),
    ):
        if any(keyword in text for keyword in keywords):
            shape = silhouette
            break

    if any(k in text for k in ("蓝", "海", "青")):
        slot_colors.update({"1": "#5c88b8", "2": "#8eb8e5", "3": "#39597d"})
    elif any(k in text for k in ("粉", "樱", "红")):
        slot_colors.update({"1": "#cf6f87", "2": "#f2a2b6", "3": "#8c4254"})
    elif any(k in text for k in ("绿", "茶", "草")):
        slot_colors.update({"1": "#6a9e67", "2": "#9cd198", "3": "#40663e"})

    grid = _generic_pixel_box(w, h, shape=shape)
    return normalize_blueprint({
        "name": name,
        "brief": clip_text(text, 25, name),
        "detail": clip_text(text, 60, f"一件{name}。"),
        "tags": tags,
        "footprint": footprint,
        "placement": placement,
        "solid": solid,
        "traits": traits,
        "effects": {"energy_delta": 0.03 if "consumable" in traits else 0.0, "mood_v_delta": 0.05, "satisfies": tags[:2]},
        "sprite": {
            "mode": "pixel_grid",
            "w": w,
            "h": h,
            "slot_colors": slot_colors,
            "frames": {"default": grid},
        },
    })


def compile_item_from_text(
    prompt_text: str,
    *,
    preferred_size: tuple[int, int] = (16, 16),
    use_llm: bool = True,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 12.0,
) -> dict[str, Any]:
    """把用户一句自然语言编译为规范化的物品蓝图 + 受限色槽像素贴图。"""
    clean_prompt = clip_text(prompt_text, 200, "")
    if not clean_prompt:
        raise ValueError("请输入一段物品描述。")

    pw = max(16, min(32, int(preferred_size[0])))
    ph = max(16, min(32, int(preferred_size[1])))

    if use_llm:
        user_msg = f"物品描述：{clean_prompt}\n目标像素尺寸：w={pw}, h={ph}。\n请严格只输出一个 JSON 对象。"
        parsed = _ask_llm_json(
            _ITEM_SYSTEM_PROMPT,
            user_msg,
            adapter_provider=adapter_provider,
            timeout_sec=timeout_sec,
            max_tokens=1100,
        )
        if isinstance(parsed, dict) and parsed.get("name"):
            sp_raw = parsed.get("sprite") if isinstance(parsed.get("sprite"), dict) else {}
            w = int(sp_raw.get("w") or pw)
            h = int(sp_raw.get("h") or ph)
            raw_frames = sp_raw.get("frames") if isinstance(sp_raw.get("frames"), dict) else {}
            clean_frames: dict[str, list[str]] = {}
            for fname, rows in raw_frames.items():
                if isinstance(rows, list) and rows:
                    clean_frames[str(fname)] = normalize_pixel_grid(rows, w, h, align_bottom=True, auto_outline=False)
            if not clean_frames and isinstance(sp_raw.get("pixels"), list):
                clean_frames["default"] = normalize_pixel_grid(sp_raw["pixels"], w, h, align_bottom=True, auto_outline=False)
            if not clean_frames:
                clean_frames["default"] = _generic_pixel_box(w, h)
            parsed["sprite"] = {
                "mode": "pixel_grid",
                "w": w,
                "h": h,
                "slot_colors": normalize_slot_colors(sp_raw.get("slot_colors")),
                "frames": clean_frames,
            }
            bp = normalize_blueprint(parsed, builtin=False)
            return {
                "blueprint": bp,
                "used_llm": True,
                "note": "已由纯文本大模型编译出规范属性与像素贴图。",
            }

    bp = _fallback_item_from_text(clean_prompt, (pw, ph))
    return {
        "blueprint": bp,
        "used_llm": False,
        "note": "未调用大模型（已离线/未配置或超时），已按描述关键词生成规范蓝图与基础像素框，可直接在弹层微调。",
    }


def compile_floor_tile_from_text(prompt_text: str, *, use_llm: bool = True) -> dict[str, Any]:
    return compile_terrain_tile_from_text(prompt_text, kind="floor", use_llm=use_llm)


def rewrite_item_description(
    *, name: str, brief: str, detail: str, instruction: str, use_llm: bool = True,
) -> dict[str, str]:
    instruction = clip_text(instruction, 300)
    if not instruction:
        raise ValueError("请输入希望 AI 怎样修改描述。")
    if not use_llm:
        raise ValueError("当前设置关闭了 AI 造物，无法改写描述。")

    fields = {"brief": MAX_BRIEF_CHARS, "detail": MAX_DETAIL_CHARS}
    draft = {"brief": clip_text(brief, MAX_BRIEF_CHARS), "detail": clip_text(detail, MAX_DETAIL_CHARS)}
    parsed = _ask_llm_json(
        f"按照用户要求修改游戏物品的客观描述。只返回 JSON 对象，brief 是远看白描，最多 {MAX_BRIEF_CHARS} 字。"
        f"detail 是凑近观察的细节，最多 {MAX_DETAIL_CHARS} 字。保留用户未要求更改的事实。"
        "如果只要求修改一个字段，另一个字段原样返回。",
        json.dumps({"name": clip_text(name, MAX_NAME_CHARS), **draft, "instruction": instruction}, ensure_ascii=False),
        max_tokens=350,
    )
    result = {
        key: clip_text(parsed[key], limit)
        for key, limit in fields.items()
        if parsed and isinstance(parsed.get(key), str) and parsed[key].strip()
    }
    if not result:
        raise ValueError("AI 暂时未返回描述，请检查模型配置或重试。")
    return {**draft, **result}


def compile_terrain_tile_from_text(prompt_text: str, *, kind: str, use_llm: bool = True) -> dict[str, Any]:
    label = TERRAIN_TILE_NAMES[kind]
    prompt = clip_text(prompt_text, 180, "")
    if not prompt:
        raise ValueError(f"请输入一段{label}图案描述。")
    if not use_llm:
        raise ValueError(f"当前设置关闭了 AI 像素生成，可以手绘或上传{label}贴图。")

    subject = "俯视像素地板" if kind == "floor" else "正视角像素墙体，画出墙面材质或纹样"
    floor_scale = (
        "整张 16×16 贴图占地图中的一格。普通棋盘格默认排成 2×2 块，每个色块占 8×8 像素。"
        "如用户明确指定花纹大小，按用户的尺寸生成。" if kind == "floor" else ""
    )
    parsed = _ask_llm_json(
        f'绘制游戏中的{subject}。只输出一个 JSON 对象，字段为 name、palette、rows。'
        f'name 是不超过 12 字的{label}名称。palette 从 A–Z 中选用至少 2 个单字符，值为 #RRGGBB。'
        'rows 必须恰好 16 行，每行恰好 16 个来自 palette 的字符。填满整张贴图，'
        '让上下左右重复铺设时纹样自然衔接。不要添加物件、透视、投影或透明像素。' + floor_scale,
        prompt, max_tokens=900,
    )
    if not parsed:
        raise ValueError(f"AI 暂时未生成{label}，请检查模型配置或重试。")
    rows = parsed.get("rows")
    if not isinstance(rows, list) or len(rows) != 16 or any(not isinstance(row, str) or len(row) != 16 for row in rows):
        raise ValueError(f"AI 返回的{label}尺寸有误，请重新生成。")
    if kind == "floor" and not re.search(
        r"逐像素|像素级|细密|密集|微型|小格|[\d一二三四五六七八九十两]+\s*(?:像素|px|格|块|[x×*]\s*\d)",
        prompt, re.IGNORECASE,
    ):
        first, second = rows[0][:2]
        if first != second and all(row == (first + second if y % 2 == 0 else second + first) * 8 for y, row in enumerate(rows)):
            rows = [first * 8 + second * 8] * 8 + [second * 8 + first * 8] * 8
    try:
        tile = normalize_terrain_tile({
            "name": parsed.get("name"),
            "sprite": {"palette": parsed.get("palette"), "frames": {"default": rows}},
        }, kind=kind)
    except ValueError as exc:
        raise ValueError(f"AI 返回的{label}颜色不完整，请重新生成。") from exc
    palette = tile["sprite"]["palette"]
    if any(ch not in palette for row in rows for ch in row):
        raise ValueError(f"AI 返回的{label}颜色不完整，请重新生成。")
    return tile


_APPEARANCE_SYSTEM_PROMPT = """你是弹丸论破风格 8-bit 像素 Q 版小人的顶级像素画师。请结合角色设定、网络资料与（若有）官方原作立绘附图，还原角色最具辨识度的发型、头饰、服装与配色，只输出一个合法 JSON 对象（不要 markdown 围栏）：

{
  "hair_style": "spiky|long|bob|twin|ponytail|short 之一",
  "hair_color": "#rrggbb",
  "hair_shade": "#rrggbb",
  "skin": "#rrggbb",
  "eye_color": "#rrggbb",
  "outfit_style": "jacket|hoodie|dress|uniform 之一",
  "outfit_color": "#rrggbb",
  "outfit_accent": "#rrggbb",
  "outfit_inner": "#rrggbb",
  "legs_color": "#rrggbb",
  "shoes_color": "#rrggbb",
  "accessory": "none|bow|glasses|ears|headband 之一",
  "accessory_color": "#rrggbb",
  "custom_frames": {
    "palette": {"h":"#主发色","H":"#发尾阴影","s":"#肤色","e":"#瞳色","m":"#嘴色","j":"#外套主色","J":"#点缀色/领结/发饰","i":"#内衬/白衣","l":"#下装/袜","f":"#鞋","a":"#头饰/帽子/包主色","b":"#帽子/道具副色"},
    "down": ["16字符共24行（正面站立）"],
    "right": ["16字符共24行（可选，朝右站立）"]
  }
}

16×24 弹丸论破 8-bit 像素比例规范（`.` 为透明，不需要画外描边，渲染器会自动加 1px 深黑描边；只用 palette 中的单字符）：
- y=0..2：头顶发冠 / 呆毛 / 大帽子 / 发饰（底部第 23 行留空给描边）
- y=2..12：2 头身大头！y=7..8 刘海与鬓角，y=9..10 双眼（正面左眼 x=5..6、右眼 x=9..10），y=11 小嘴（x=7..8）
- y=13..18：上衣/连帽衫/水手裙/领结/背带/外套开襟
- y=19..21：双腿或长袜（左右分离，如 x=5..6 与 x=9..10，方便渲染器自动切走路步态）
- y=22：鞋子

七海千秋 16×24 正面 `down` 范例（可参考这种清晰比例来画任意角色）：
[
  "................",
  ".....hhhhhh.....",
  "....hhhhhhhh....",
  "...hhhhhhhhhh...",
  "...hhhhhJJhhh...",
  "...hhhhhhhhhh...",
  "...hhhhhhHHHH...",
  "...hssssssssH...",
  "...hsHHssHHsH...",
  "...hseesssees...",
  "...hssssssssH...",
  "....sssmmsss....",
  "....jjJiiJjj....",
  "...sjjjJJjjjs...",
  "...sjjiiiiJjs...",
  "...sjjjjjjjjs...",
  "....jjjjjjjj....",
  "....llllllll....",
  ".....ll..ll.....",
  ".....ss..ss.....",
  ".....ss..ss.....",
  ".....ff..ff.....",
  "................",
  "................"
]"""


_BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def _http_get_text(url: str, *, timeout_sec: float = 6.0) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": _BROWSER_UA,
            "Accept": "application/json,text/html,*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        raw = resp.read(300_000)
        return raw.decode("utf-8", errors="ignore")


def _query_mediawiki_extract(api_base: str, name: str, *, timeout_sec: float = 2.8) -> str:
    q = urllib.parse.urlencode({
        "action": "query",
        "prop": "extracts",
        "exintro": "1",
        "explaintext": "1",
        "redirects": "1",
        "titles": name,
        "format": "json",
        "utf8": "1",
    })
    data = json.loads(_http_get_text(f"{api_base}?{q}", timeout_sec=timeout_sec))
    pages = ((data.get("query") or {}).get("pages") or {})
    for page in pages.values():
        ext = str(page.get("extract") or "").strip()
        if len(ext) >= 30:
            return re.sub(r"\s+", " ", ext)[:500]
    return ""


def search_character_reference(name: str, *, timeout_sec: float = 3.0) -> dict[str, Any]:
    """零依赖联网检索角色外貌与服装资料（萌娘百科 / 维基百科 / DuckDuckGo 摘要），失败自动降级。"""
    clean = clip_text(name, 30, "")
    if not clean:
        return {"summary": "", "sources": [], "used_web": False}

    snippets: list[str] = []
    sources: list[str] = []

    for label, api_base in (
        ("萌娘百科", "https://zh.moegirl.org.cn/api.php"),
        ("维基百科", "https://zh.wikipedia.org/w/api.php"),
    ):
        try:
            ext = _query_mediawiki_extract(api_base, clean, timeout_sec=timeout_sec)
            if ext:
                snippets.append(f"[{label}] {ext}")
                sources.append(label)
                break
        except Exception:
            continue

    if not snippets:
        try:
            q = urllib.parse.urlencode({"q": f"{clean} 外貌 服装 发型 立绘"})
            page = _http_get_text(f"https://html.duckduckgo.com/html/?{q}", timeout_sec=timeout_sec)
            found = re.findall(r'class="result__snippet"[^>]*>([\s\S]*?)</a>', page, flags=re.IGNORECASE)
            cleaned = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip() for s in found[:3]]
            cleaned = [c for c in cleaned if len(c) >= 15]
            if cleaned:
                snippets.append("[网络检索] " + "；".join(cleaned)[:500])
                sources.append("DuckDuckGo")
        except Exception:
            pass

    summary = "\n".join(snippets)[:800]
    return {"summary": summary, "sources": sources, "used_web": bool(summary)}

_HAIR_COLOR_WORDS: tuple[tuple[tuple[str, ...], tuple[str, str]], ...] = (
    (("白发", "银发", "灰白", "雪白", "白色短发", "白色长发", "银色短发", "银色长发", "白毛"), ("#f2f0f0", "#d9dce6")),
    (("金发", "金色", "黄发", "淡金", "金色短发", "金色长发", "金毛"), ("#e8c864", "#f6e2a0")),
    (("粉发", "粉色头发", "粉色短发", "粉色长发", "粉红色", "粉红", "樱色", "粉毛"), ("#f0a0b8", "#f8cad6")),
    (("红发", "赤发", "红色头发", "红色短发", "红色长发", "红毛"), ("#c43a36", "#e8786a")),
    (("橙发", "橘发", "橙色", "橘色", "橙色短发", "橘色短发"), ("#e08a3c", "#f2b878")),
    (("蓝发", "蓝色头发", "蓝色短发", "蓝色长发", "水蓝", "青发"), ("#5e86c4", "#9bbcea")),
    (("绿发", "绿色头发", "绿色短发", "绿色长发"), ("#5aa070", "#98d0a8")),
    (("紫发", "紫色头发", "紫色短发", "紫色长发", "淡紫"), ("#8a62b8", "#bca0dc")),
    (("棕发", "栗色", "茶色", "褐发", "棕色短发", "棕色长发", "咖啡色"), ("#7a5238", "#a67c5a")),
    (("黑发", "黑色头发", "黑色短发", "黑色长发", "黑长直", "乌黑", "深色头发"), ("#2f2a2e", "#4b4348")),
)

_OUTFIT_COLOR_WORDS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("黑衣", "黑色", "黑西装"), "#2f2f38"),
    (("白衣", "白色", "白大褂"), "#eceaf2"),
    (("红色", "红衣", "红裙"), "#c8403c"),
    (("粉色", "粉衣", "粉裙"), "#f0a8bc"),
    (("蓝色", "蓝衣", "蓝裙", "藏青", "海军"), "#3c5c8c"),
    (("绿色", "绿衣", "军绿", "墨绿"), "#4f6b3c"),
    (("黄色", "黄衣"), "#e0c050"),
    (("紫色", "紫衣"), "#7a58a8"),
    (("灰色", "灰衣"), "#8a8d98"),
)


def _fallback_appearance_from_text(name: str, text: str, *, portrait=False) -> dict[str, Any]:
    preset = danganronpa_catalog.preset_appearance_for(name)
    base = preset or default_appearance(name)
    t = str(text or "")
    raw = dict(base)
    if portrait and not preset:
        # Unrecognised portrait features should not change when a character is renamed.
        raw.update(hair_style="bob", outfit_style="jacket", skin="#f6d9c4")
    # Keep colour words attached to their noun. A gold ribbon on pink hair
    # and a black-haired character in red should not swap their palettes.
    colour = r"[黑白银灰金黄粉红赤橙橘蓝绿紫棕茶褐栗深浅淡樱水乌雪色的]+"
    without_acc = re.sub(colour + r"(?:发[夹饰带箍绳]|眼|瞳|蝴蝶结)", "", t)
    hair_text = re.sub(colour + r"(?:外套|卫衣|制服|裙|衬衫|夹克|上衣|裤)", "", without_acc)
    cloth_text = re.sub(colour + r"(?:长|短|卷|直|头)?(?:发|毛|双马尾|马尾)", "", without_acc)
    for words, (main, shade) in _HAIR_COLOR_WORDS:
        if any(w in hair_text for w in words):
            raw["hair_color"], raw["hair_shade"] = main, shade
            break
    for words, color in _OUTFIT_COLOR_WORDS:
        if any(w in cloth_text for w in words):
            raw["outfit_color"] = color
            break
    if any(k in t for k in ("双马尾", "两条辫", "双辫")):
        raw["hair_style"] = "twin"
    elif any(k in t for k in ("马尾", "辫子", "侧马尾")):
        raw["hair_style"] = "ponytail"
    elif any(k in t for k in ("长发", "及腰", "披肩", "黑长直")):
        raw["hair_style"] = "long"
    elif any(k in t for k in ("短发", "寸头", "利落")):
        raw["hair_style"] = "short"
    elif any(k in t for k in ("波波", "齐肩", "bob", "蘑菇头")):
        raw["hair_style"] = "bob"
    elif any(k in t for k in ("乱发", "翘发", "乱翘", "翘起", "炸毛", "刺猬", "蓬松", "卷毛", "天然卷", "凌乱")):
        raw["hair_style"] = "spiky"
    if any(k in t for k in ("裙", "水手服", "连衣", "女仆")):
        raw["outfit_style"] = "dress"
    elif any(k in t for k in ("西装", "制服", "校服", "西服")):
        raw["outfit_style"] = "uniform"
    elif any(k in t for k in ("卫衣", "连帽", "帽衫")):
        raw["outfit_style"] = "hoodie"
    elif any(k in t for k in ("外套", "夹克", "风衣")):
        raw["outfit_style"] = "jacket"
    elif "少女" in t or "女生" in t:
        raw["outfit_style"] = "dress"
    if any(k in t for k in ("眼镜",)):
        raw["accessory"] = "glasses"
    elif any(k in t for k in ("蝴蝶结", "发饰", "发夹", "缎带", "丝带")):
        raw["accessory"] = "bow"
    elif any(k in t for k in ("猫耳", "兽耳", "耳朵")):
        raw["accessory"] = "ears"
    elif any(k in t for k in ("发带", "头带", "发箍")):
        raw["accessory"] = "headband"
    return normalize_appearance(raw, seed=name)


def compile_actor_appearance(
    name: str,
    description: str = "",
    *,
    use_llm: bool = True,
    use_web: bool = False,
    reference_image_path: str | Path | None = None,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 20.0,
) -> dict[str, Any]:
    """由角色名、设定、联网参考资料与原作立绘（若支持多模态）编译 Q 版像素小人外观。"""
    clean_name = clip_text(name, 20, "角色")
    clean_desc = clip_text(description, 450, "")
    web_info = search_character_reference(clean_name) if (use_llm and use_web) else {"summary": "", "sources": [], "used_web": False}
    web_txt = str(web_info.get("summary") or "").strip()

    if use_llm and (clean_desc or web_txt or reference_image_path):
        parts = [f"角色名：{clean_name}"]
        if clean_desc:
            parts.append(f"【角色设定】\n{clean_desc}")
        if web_txt:
            parts.append(f"【网络参考资料】\n{web_txt}")
        if reference_image_path:
            parts.append("【原作立绘参考】见附图，请严格对照附图与资料还原标志性发色、头饰、帽子/发卡与服装轮廓。")
        parts.append("请输出 JSON（务必给出 custom_frames.palette 与 custom_frames.down 16x24 像素矩阵，同时填写基础字段）。")

        meta: dict[str, Any] = {}
        parsed = _ask_llm_json(
            _APPEARANCE_SYSTEM_PROMPT,
            "\n\n".join(parts),
            adapter_provider=adapter_provider,
            timeout_sec=timeout_sec,
            max_tokens=1600,
            image_path=reference_image_path,
            meta_out=meta,
        )
        if isinstance(parsed, dict) and (parsed.get("hair_style") or parsed.get("custom_frames")):
            norm = normalize_appearance(parsed, seed=clean_name)
            return {
                "appearance": norm,
                "used_llm": True,
                "used_web": bool(web_info.get("used_web")),
                "web_sources": list(web_info.get("sources") or []),
                "used_vision": bool(meta.get("used_vision")),
                "has_custom_frames": bool(norm.get("custom_frames")),
            }

    fallback = _fallback_appearance_from_text(clean_name, f"{clean_desc}\n{web_txt}".strip())
    return {
        "appearance": fallback,
        "used_llm": False,
        "used_web": bool(web_info.get("used_web")),
        "web_sources": list(web_info.get("sources") or []),
        "used_vision": False,
        "has_custom_frames": False,
    }


def resolve_character_search_info(
    name: str,
    description: str = "",
    *,
    use_llm: bool = True,
    use_web: bool = True,
    adapter_provider: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """用联网资料 + LLM 提取角色英文搜索名与全身服装英文关键词，用于检索全身照与驱动生图。"""
    clean_name = clip_text(name, 20, "character")
    clean_desc = clip_text(description, 450, "")
    web_info = search_character_reference(clean_name) if use_web else {"summary": "", "sources": [], "used_web": False}
    web_txt = str(web_info.get("summary") or "").strip()

    english_name = ""
    outfit_prompt = ""
    used_llm = False
    if use_llm:
        sys_p = (
            "你是动漫游戏角色资料整理助手。根据角色名、本地设定和网络资料，只输出一个合法 JSON 对象：\n"
            '{"english_name":"官方英文名/罗马音，如 Chiaki Nanami 或 Habetrot（用于 Wiki 搜全身立绘）",'
            '"outfit_prompt":"简明英文全身服装外观描述（<=35词，必须准确写出偏暗/偏浅的真实色调，如 dark charcoal-teal jacket、dusty mauve-pink bob hair，勿写成鲜亮荧光色；包含发型、头饰、上衣、下装裙/裤、袜子与鞋子）"}'
        )
        usr_p = f"角色名：{clean_name}\n设定：{clean_desc or '无'}\n网络资料：{web_txt or '无'}"
        parsed = _ask_llm_json(sys_p, usr_p, adapter_provider=adapter_provider, timeout_sec=10.0, max_tokens=220)
        if isinstance(parsed, dict):
            english_name = clip_text(parsed.get("english_name"), 60, "")
            outfit_prompt = clip_text(parsed.get("outfit_prompt"), 240, "")
            used_llm = bool(english_name or outfit_prompt)

    if not english_name:
        known_en = {"哈贝特洛特": "Habetrot"}
        english_name = danganronpa_catalog.resolve_english_name(clean_name) or known_en.get(clean_name, clean_name)

    return {
        "english_name": english_name,
        "outfit_prompt": outfit_prompt,
        "used_llm": used_llm,
        "used_web": bool(web_info.get("used_web")),
        "web_sources": list(web_info.get("sources") or []),
    }


_PIXEL_BAD_WORDS = (
    "execution", "wallpaper", "banner", "sheet", "fullbody", "halfbody",
    "bust", "gallery", "nameplate", "name plate", "head pixel", "pixel head",
    "equipment", "death road", "nwp model", "collab", "map menu", "sidebar",
    "fte guide", "non-related", "back", "rear", "behind", "lying", "dead",
    "crying", "sleeping",
)
_PIXEL_FRAME_RE = re.compile(r"(?:[\s_\-(])0*(\d{1,2})\s*\)?\s*\.(?:png|gif|webp)$")


def _score_pixel_candidate(title: str, w: int, h: int, target_tokens: set[str]) -> float | None:
    if not (12 <= w <= 360 and 12 <= h <= 360):
        return None
    ratio = w / max(1, h)
    if not (0.35 <= ratio <= 1.65):
        return None
    tl = title.lower()
    if not any(k in tl for k in ("pixel", "8-bit", "8bit", "像素", "点阵", "mini", "icon", "sprite")):
        return None
    if any(bad in tl for bad in _PIXEL_BAD_WORDS) or re.search(r"\bcg\b", tl):
        return None

    # 仅接收正面站立帧 (00 / 01 / 1) 或无帧号静态正面图，严禁接收 02+ 背面/侧面/动作帧
    frame_m = _PIXEL_FRAME_RE.search(tl)
    frame_bonus = 4.5
    if frame_m is not None:
        frame_idx = int(frame_m.group(1))
        if frame_idx >= 2:
            return None
        frame_bonus = 8.0

    hits = sum(1 for tok in target_tokens if tok in tl) if target_tokens else 1
    if target_tokens and hits == 0:
        return None

    score = 1.0 + frame_bonus + 1.5 * hits
    if any(k in tl for k in ("pixel", "8-bit", "8bit", "像素", "点阵")):
        score += 2.5
    if w <= 160 and h <= 160:
        score += 1.5

    # 游戏本篇经典服装优先于 Danganronpa 3 动画褐色校服
    is_dr3 = any(k in tl for k in ("danganronpa 3", " dr3", "(dr3)", "side despair", "side future"))
    if is_dr3:
        score -= 4.5
    else:
        if any(k in tl for k in ("island mode", "school mode", "bonus mode")):
            score += 5.5
        elif any(k in tl for k in ("danganronpa 1", "danganronpa 2", "danganronpa v3", "drs -")):
            score += 3.5

    if tl.endswith(".png"):
        score += 2.0
    elif tl.endswith(".gif"):
        score += 0.5
    return score


def _collect_candidates_from_pages(
    pages_iter: Any,
    target_tokens: set[str],
) -> list[tuple[float, str, int, int, str]]:
    cands: list[tuple[float, str, int, int, str]] = []
    if not isinstance(pages_iter, list):
        pages_iter = list(pages_iter or [])
    for page in sorted(pages_iter, key=lambda p: str((p or {}).get("title") or "")):
        if not isinstance(page, dict) or "missing" in page:
            continue
        title = str(page.get("title") or "")
        ii = (page.get("imageinfo") or [{}])[0]
        if not isinstance(ii, dict):
            continue
        w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
        img_url = str(ii.get("url") or "").strip()
        if not img_url:
            continue
        sc = _score_pixel_candidate(title, w, h, target_tokens)
        if sc is not None:
            cands.append((sc, title, w, h, img_url))
    cands.sort(key=lambda item: item[0], reverse=True)
    return cands


def _fetch_mediawiki_imageinfo(
    api_base: str,
    file_titles: list[str],
    *,
    timeout_sec: float,
) -> list[dict[str, Any]]:
    if not file_titles:
        return []
    pages_out: list[dict[str, Any]] = []
    for offset in range(0, len(file_titles), 25):
        chunk = file_titles[offset:offset + 25]
        q = urllib.parse.urlencode({
            "action": "query",
            "titles": "|".join(chunk),
            "prop": "imageinfo",
            "iiprop": "url|size",
            "format": "json",
        })
        data = json.loads(_http_get_text(f"{api_base}?{q}", timeout_sec=timeout_sec))
        pages_out.extend(((data.get("query") or {}).get("pages") or {}).values())
    return pages_out


def _download_pixel_candidate(
    img_url: str,
    title: str,
    w: int,
    h: int,
    q_name: str,
    save_name: str,
    *,
    data_root: Path | None,
    timeout_sec: float,
) -> dict[str, Any] | None:
    req = urllib.request.Request(
        img_url,
        headers={
            "User-Agent": _BROWSER_UA,
            "Referer": "https://danganronpa.fandom.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as r:
        raw = r.read(500_000)
    if len(raw) < 8:
        return None
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        mime = "image/gif"
    elif len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        mime = "image/webp"
    elif raw[:8] == b"\x89PNG\r\n\x1a\n":
        mime = "image/png"
    else:
        return None

    if data_root is not None:
        saved = sprite_pack.save_cached_sprite(
            data_root,
            save_name,
            raw,
            mime=mime,
            title=title,
            width=w,
            height=h,
            english_name=q_name,
            source="wiki",
        )
        return {
            "image_data_url": saved["image_data_url"],
            "title": title,
            "width": w or saved["width"],
            "height": h or saved["height"],
            "english_name": q_name,
            "cached": True,
            "source": "wiki",
        }
    return {
        "image_data_url": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}",
        "title": title,
        "width": w,
        "height": h,
        "english_name": q_name,
        "cached": False,
        "source": "wiki",
    }


def search_official_pixel_sprite(
    name: str,
    english_name: str = "",
    *,
    data_root: Path | None = None,
    force_refresh: bool = False,
    timeout_sec: float = 20.0,
    reason_out: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """检索弹丸论破 Wiki 原版 8-bit 正面像素小人图（优先本地缓存与游戏本篇立绘，严禁缓存背面帧），返回原生 data URL。"""
    if data_root is not None and not force_refresh:
        cached = sprite_pack.get_cached_sprite(data_root, name, english_name)
        if cached is not None:
            return cached

    cat_entry = danganronpa_catalog.lookup_character(name) or (
        danganronpa_catalog.lookup_character(english_name) if english_name else None
    )
    q_name = str(english_name or (cat_entry["en"] if cat_entry else "")).strip()
    if not q_name:
        return None
    zh_name = str(cat_entry["zh"] if cat_entry else name).strip()
    save_name = zh_name or q_name
    target_tokens = {
        tok for tok in re.split(r"[\s_\-]+", f"{q_name} {zh_name}".lower())
        if len(tok) >= 2
    }
    errors: list[str] = []

    def _try_cands(cands: list[tuple[float, str, int, int, str]]) -> dict[str, Any] | None:
        for _sc, title, w, h, img_url in cands[:5]:
            try:
                res = _download_pixel_candidate(
                    img_url, title, w, h, q_name, save_name,
                    data_root=data_root, timeout_sec=timeout_sec,
                )
                if res is not None:
                    return res
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")
                continue
        return None

    api_en = "https://danganronpa.fandom.com/api.php"

    # 策略 1：精确本篇正面标题批量直查（优先 Island / School / Bonus Mode 正面 1 号帧）
    direct_titles = [
        f"File:Danganronpa 2 Island Mode {q_name} Pixel Icon (1).png",
        f"File:{q_name} Bonus Mode Pixel Icon (1).png",
        f"File:{q_name} School Mode Pixel Icon (1).png",
        f"File:Danganronpa 1 School Mode {q_name} Pixel Sprite 01.png",
        f"File:Danganronpa 1 {q_name} School Mode Pixel Sprite 01.png",
        f"File:Danganronpa V3 Bonus Mode {q_name} Pixel Icon (1).png",
        f"File:Danganronpa V3 Bonus Mode {q_name} DR1 Pixel Sprite 01.png",
        f"File:Danganronpa V3 Bonus Mode {q_name} DR1 Pixel Sprite 01.gif",
        f"File:Danganronpa V3 {q_name} Bonus Mode Pixel Icon (1).png",
        f"File:Danganronpa V3 {q_name} Pixel Sprites (01).gif",
        f"File:Danganronpa 2 {q_name} Pixel Sprites (00).gif",
        f"File:Danganronpa 2 {q_name} Pixel Sprites (01).gif",
        f"File:DRS - {q_name} Pixel (1).gif",
        f"File:DRS - {q_name} Pixel (1).png",
        f"File:Danganronpa 1 {q_name} Pixel Sprites (01).gif",
    ]
    try:
        pages = _fetch_mediawiki_imageinfo(api_en, direct_titles, timeout_sec=timeout_sec)
        res = _try_cands(_collect_candidates_from_pages(pages, target_tokens))
        if res is not None:
            return res
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{type(exc).__name__}: {exc}")

    # 策略 2：Fandom EN 加引号文件搜索（gsrlimit=25，确保包含 01 正面帧供打分筛选）
    for term in (f'"{q_name}" Pixel', f"{q_name} Pixel Icon", f"{q_name} Pixel Sprites"):
        try:
            q = urllib.parse.urlencode({
                "action": "query",
                "generator": "search",
                "gsrsearch": term,
                "gsrnamespace": "6",
                "gsrlimit": "25",
                "prop": "imageinfo",
                "iiprop": "url|size",
                "format": "json",
            })
            data = json.loads(_http_get_text(f"{api_en}?{q}", timeout_sec=timeout_sec))
            pages = list(((data.get("query") or {}).get("pages") or {}).values())
            res = _try_cands(_collect_candidates_from_pages(pages, target_tokens))
            if res is not None:
                return res
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{type(exc).__name__}: {exc}")
            continue

    # 策略 3：Fandom EN 角色 Sprite_Gallery / 角色页全量列举像素图片
    try:
        q = urllib.parse.urlencode({
            "action": "query",
            "titles": f"{q_name}/Sprite_Gallery|{q_name}",
            "prop": "images",
            "imlimit": "500",
            "redirects": "1",
            "format": "json",
        })
        data = json.loads(_http_get_text(f"{api_en}?{q}", timeout_sec=timeout_sec))
        img_titles: list[str] = []
        for page in ((data.get("query") or {}).get("pages") or {}).values():
            for im in page.get("images") or []:
                t = str((im or {}).get("title") or "")
                tl = t.lower()
                if not any(k in tl for k in ("pixel", "8-bit", "8bit", "mini")):
                    continue
                if any(bad in tl for bad in _PIXEL_BAD_WORDS):
                    continue
                fm = _PIXEL_FRAME_RE.search(tl)
                if fm is not None and int(fm.group(1)) >= 2:
                    continue
                img_titles.append(t)
        if img_titles:
            pages = _fetch_mediawiki_imageinfo(api_en, img_titles[:50], timeout_sec=timeout_sec)
            res = _try_cands(_collect_candidates_from_pages(pages, target_tokens))
            if res is not None:
                return res
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{type(exc).__name__}: {exc}")

    # 策略 4：Fandom 中文站 & 萌娘百科降级
    if zh_name:
        api_zh = "https://danganronpa.fandom.com/zh/api.php"
        for term in (f"{zh_name} 像素", f"{zh_name} Pixel"):
            try:
                q = urllib.parse.urlencode({
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": term,
                    "gsrnamespace": "6",
                    "gsrlimit": "8",
                    "prop": "imageinfo",
                    "iiprop": "url|size",
                    "format": "json",
                })
                data = json.loads(_http_get_text(f"{api_zh}?{q}", timeout_sec=timeout_sec))
                pages = list(((data.get("query") or {}).get("pages") or {}).values())
                res = _try_cands(_collect_candidates_from_pages(pages, target_tokens))
                if res is not None:
                    return res
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")
                continue

        try:
            api_mg = "https://zh.moegirl.org.cn/api.php"
            q = urllib.parse.urlencode({
                "action": "query",
                "titles": zh_name,
                "prop": "images",
                "imlimit": "60",
                "redirects": "1",
                "format": "json",
            })
            data = json.loads(_http_get_text(f"{api_mg}?{q}", timeout_sec=timeout_sec))
            img_titles = []
            for page in ((data.get("query") or {}).get("pages") or {}).values():
                for im in page.get("images") or []:
                    t = str((im or {}).get("title") or "")
                    if any(k in t.lower() for k in ("pixel", "8-bit", "8bit", "像素", "点阵")):
                        img_titles.append(t)
            if img_titles:
                pages = _fetch_mediawiki_imageinfo(api_mg, img_titles, timeout_sec=timeout_sec)
                res = _try_cands(_collect_candidates_from_pages(pages, target_tokens))
                if res is not None:
                    return res
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{type(exc).__name__}: {exc}")

    if reason_out is not None:
        reason_out["errors"] = errors[-2:]
        reason_out["network_error"] = bool(errors)
    return None


def generate_pixellab_4dir_sprites(
    name: str,
    description: str = "",
    *,
    api_key: str,
    use_web: bool = True,
    use_llm: bool = True,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 90.0,
) -> dict[str, Any]:
    """调用 PixelLab v2 生成原生低像素透明底四向 Q 版角色精灵（不经缩放）。"""
    tok = str(api_key or "").strip()
    if not tok:
        raise ValueError("尚未配置 PixelLab API Key。")

    info = resolve_character_search_info(
        name,
        description,
        use_llm=use_llm,
        use_web=use_web,
        adapter_provider=adapter_provider,
    )
    en_name = info["english_name"]
    outfit = info["outfit_prompt"]
    desc_text = f"{en_name}" + (f", {outfit}" if outfit else "") + ", cute 8-bit anime chibi character"

    headers = {
        "Authorization": f"Bearer {tok}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
    }
    body = {
        "description": desc_text[:480],
        "image_size": {"width": 32, "height": 32},
        "proportions": {"type": "preset", "name": "chibi"},
        "outline": "single color black outline",
        "shading": "basic shading",
        "detail": "medium detail",
        "view": "low top-down",
        "async_mode": True,
    }
    req = urllib.request.Request(
        "https://api.pixellab.ai/v2/create-character-with-4-directions",
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        sub = json.loads(resp.read().decode("utf-8"))

    jid = str(sub.get("background_job_id") or "")
    cid = str(sub.get("character_id") or "")
    if not jid:
        raise RuntimeError(f"PixelLab 提交失败：{sub}")

    deadline = time.time() + timeout_sec
    last_job: dict[str, Any] = {}
    while time.time() < deadline:
        time.sleep(2.5)
        jreq = urllib.request.Request(
            f"https://api.pixellab.ai/v2/background-jobs/{jid}",
            headers={"Authorization": f"Bearer {tok}", "User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(jreq, timeout=15) as jr:
            last_job = json.loads(jr.read().decode("utf-8"))
        st = str(last_job.get("status") or "")
        if st == "completed":
            break
        if st == "failed":
            raise RuntimeError(f"PixelLab 生成失败：{last_job.get('error') or last_job}")
    else:
        raise RuntimeError("PixelLab 生成超时，请稍后重试。")

    raw_imgs = ((last_job.get("last_response") or {}).get("images") or {})
    dir_map = {"south": "down", "east": "right", "north": "up", "west": "left"}
    images: dict[str, str] = {}
    for pl_dir, our_dir in dir_map.items():
        item = raw_imgs.get(pl_dir)
        if isinstance(item, dict) and item.get("base64"):
            b64 = str(item["base64"])
            images[our_dir] = b64 if b64.startswith("data:") else f"data:image/png;base64,{b64}"

    if len(images) < 4 and cid:
        creq = urllib.request.Request(
            f"https://api.pixellab.ai/v2/characters/{cid}",
            headers={"Authorization": f"Bearer {tok}", "User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(creq, timeout=15) as cr:
            cinfo = json.loads(cr.read().decode("utf-8"))
        rurls = cinfo.get("rotation_urls") or {}
        for pl_dir, our_dir in dir_map.items():
            if our_dir not in images and rurls.get(pl_dir):
                raw_png = urllib.request.urlopen(urllib.request.Request(rurls[pl_dir], headers={"User-Agent": "Mozilla/5.0"}), timeout=10).read()
                images[our_dir] = f"data:image/png;base64,{base64.b64encode(raw_png).decode('ascii')}"

    if "down" not in images:
        raise RuntimeError("PixelLab 未返回正面像素图。")

    return {
        "used_pixellab": True,
        "images": images,
        "used_llm": info["used_llm"],
        "used_web": info["used_web"],
        "web_sources": info["web_sources"],
        "english_name": en_name,
    }


def compile_actor_sprite_from_text(
    name: str,
    prompt_text: str = "",
    *,
    use_llm: bool = True,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 12.0,
) -> dict[str, Any]:
    """根据角色名与外貌描述编译单帧 16x24 静态像素立牌。"""
    clean_name = clip_text(name, 20, "角色")
    clean_desc = clip_text(prompt_text, 160, f"{clean_name}，日常便服")

    if use_llm:
        parsed = _ask_llm_json(
            _ACTOR_SYSTEM_PROMPT,
            f"角色名：{clean_name}\n外貌：{clean_desc}\n请只输出 JSON。",
            adapter_provider=adapter_provider,
            timeout_sec=timeout_sec,
            max_tokens=900,
        )
        if isinstance(parsed, dict) and isinstance(parsed.get("pixels"), list) and parsed["pixels"]:
            pixels = normalize_pixel_grid(parsed["pixels"], 16, 24, align_bottom=True)
            accent = str(parsed.get("accent_color") or "#e8a2b8").strip()
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", accent):
                accent = "#e8a2b8"
            return {
                "mode": "pixel_grid",
                "w": 16,
                "h": 24,
                "pixels": pixels,
                "slot_colors": normalize_slot_colors(parsed.get("slot_colors"), fallback=DEFAULT_ACTOR_SLOT_COLORS),
                "accent_color": accent,
                "used_llm": True,
            }

    slot_colors = dict(DEFAULT_ACTOR_SLOT_COLORS)
    accent = "#e8a2b8"
    if any(k in clean_desc for k in ("黑发", "黑衣", "深色")):
        slot_colors.update({"1": "#3b3d4a", "2": "#66697d", "3": "#262833"})
        accent = "#7d8ba8"
    elif any(k in clean_desc for k in ("金发", "黄", "橙")):
        slot_colors.update({"1": "#d9b45f", "2": "#fae093", "3": "#997736"})
        accent = "#f0be5b"
    elif any(k in clean_desc for k in ("蓝", "青", "水")):
        slot_colors.update({"1": "#6a8ec2", "2": "#9ec0f0", "3": "#415b85"})
        accent = "#7eb8f0"
    elif any(k in clean_desc for k in ("白发", "银发", "白")):
        slot_colors.update({"1": "#d5dae3", "2": "#f2f5fa", "3": "#959eab"})
        accent = "#b8cce6"
    return {
        "mode": "pixel_grid",
        "w": 16,
        "h": 24,
        "pixels": list(DEFAULT_ACTOR_PIXELS_16X24),
        "slot_colors": slot_colors,
        "accent_color": accent,
        "used_llm": False,
    }


def _fallback_map_from_text(prompt_text: str, width: int, height: int) -> dict[str, Any]:
    text = str(prompt_text or "").strip()
    w = clamp_int(width, MIN_SPACE_WIDTH, MAX_SPACE_WIDTH, 16)
    h = clamp_int(height, MIN_SPACE_HEIGHT, MAX_SPACE_HEIGHT, 12)
    name = clip_text(re.split(r"[，,。！？\s]+", text)[0], 12, "") or "灵感新空间"

    # 主题 1：庭院 / 露营 / 花园 / 池塘
    if any(k in text for k in ("庭院", "花园", "露营", "草地", "池塘", "户外", "公园", "森林", "樱花", "营地")):
        cottage_w = max(5, min(7, w // 2))
        cottage_h = max(4, min(6, h // 2))
        regions = [
            {"tile_id": "hedge", "x": 0, "y": 0, "w": w, "h": h, "hollow": True},
            {"tile_id": "flower_grass", "x": 1, "y": 1, "w": w - 2, "h": h - 2, "hollow": False},
            {"tile_id": "cobble", "x": cottage_w, "y": h // 2, "w": max(2, w - cottage_w - 1), "h": 2, "hollow": False},
            {"tile_id": "wood_wall", "x": 0, "y": 0, "w": cottage_w, "h": cottage_h, "hollow": True},
            {"tile_id": "tatami", "x": 1, "y": 1, "w": max(2, cottage_w - 2), "h": max(2, cottage_h - 2), "hollow": False},
            {"tile_id": "wood_floor", "x": cottage_w // 2, "y": cottage_h - 1, "w": 1, "h": 1, "hollow": False},
        ]
        if w >= 12 and h >= 9:
            px, py = max(cottage_w + 1, w - 5), 2
            regions.append({"tile_id": "sand", "x": px - 1, "y": py, "w": 4, "h": 4, "hollow": False})
            regions.append({"tile_id": "water", "x": px, "y": py + 1, "w": 2, "h": 2, "hollow": False})
        placements = [
            {"blueprint_id": "default_wall_clock", "x": 1, "y": 0},
            {"blueprint_id": "default_desk", "x": 1, "y": 2},
            {"blueprint_id": "default_hot_drink", "x": 1, "y": 2},
            {"blueprint_id": "default_cat_cushion", "x": 2, "y": max(1, cottage_h - 2)},
            {"blueprint_id": "default_campfire", "x": min(w - 3, cottage_w + 2), "y": max(2, h - 3)},
            {"blueprint_id": "default_street_lamp", "x": min(w - 2, cottage_w + 1), "y": max(1, h // 2 - 1)},
            {"blueprint_id": "default_plant", "x": 1, "y": h - 2},
            {"blueprint_id": "default_wooden_chest", "x": min(w - 2, cottage_w + 4), "y": max(1, h - 3)},
            {"blueprint_id": "default_brass_key", "x": 2, "y": 2},
            {"blueprint_id": "default_snack", "x": min(w - 3, cottage_w + 3), "y": max(2, h - 3)},
        ]
        return {
            "name": name if len(name) >= 2 else "微风庭院",
            "width": w,
            "height": h,
            "wall_rows": 0,
            "palette_id": "zen_moss",
            "ambient_phrase": clip_text(text, 55, "花草环绕的小木屋庭院，池水旁立着街灯与篝火。"),
            "base_tile": "grass",
            "tile_regions": regions,
            "placements": placements,
            "custom_blueprints": [],
        }

    # 主题 2：游戏房 / 街机室 / 赛博房间
    if any(k in text for k in ("游戏", "街机", "赛博", "霓虹", "电竞", "电脑", "电玩", "玩家")):
        regions = [
            {"tile_id": "brick_wall", "x": 0, "y": 0, "w": w, "h": 1, "hollow": False},
            {"tile_id": "carpet_blue", "x": 2, "y": 2, "w": max(4, w - 4), "h": max(3, h - 4), "hollow": False},
        ]
        if w >= 14 and h >= 10:
            regions.append({"tile_id": "glass_wall", "x": w // 2, "y": 1, "w": 1, "h": max(2, h // 2 - 1), "hollow": False})
        placements = [
            {"blueprint_id": "default_window_poster", "x": 2, "y": 0},
            {"blueprint_id": "default_wall_clock", "x": max(3, w - 3), "y": 0},
            {"blueprint_id": "default_door", "x": w // 2, "y": 0},
            {"blueprint_id": "default_arcade", "x": 1, "y": 2},
            {"blueprint_id": "default_arcade", "x": 1, "y": 4},
            {"blueprint_id": "default_desk", "x": 3, "y": 2},
            {"blueprint_id": "default_pc", "x": 3, "y": 2},
            {"blueprint_id": "default_handheld", "x": 4, "y": 2},
            {"blueprint_id": "default_sofa", "x": max(3, w - 4), "y": max(3, h - 4)},
            {"blueprint_id": "default_fridge", "x": max(2, w - 2), "y": 1},
            {"blueprint_id": "default_ramen", "x": 2, "y": max(3, h - 3)},
            {"blueprint_id": "default_lamp", "x": max(2, w - 4), "y": 2},
        ]
        return {
            "name": name if len(name) >= 2 else "电玩秘密基地",
            "width": w,
            "height": h,
            "wall_rows": 1,
            "palette_id": "cyber_game",
            "ambient_phrase": clip_text(text, 55, "深木地板配星夜地毯的电玩房，街机和双屏电脑亮着微光。"),
            "base_tile": "dark_wood",
            "tile_regions": regions,
            "placements": placements,
            "custom_blueprints": [],
        }

    # 主题 3：咖啡馆 / 甜点屋 / 画室音乐厅
    if any(k in text for k in ("咖啡", "甜点", "蛋糕", "茶", "餐厅", "厨房", "画室", "音乐", "阳台")):
        regions = [
            {"tile_id": "white_wall", "x": 0, "y": 0, "w": w, "h": 1, "hollow": False},
            {"tile_id": "carpet_pink", "x": 1, "y": 2, "w": max(4, w // 2), "h": max(3, h - 4), "hollow": False},
            {"tile_id": "cobble", "x": max(2, w - 4), "y": 1, "w": 3, "h": h - 2, "hollow": False},
        ]
        placements = [
            {"blueprint_id": "default_wall_clock", "x": 2, "y": 0},
            {"blueprint_id": "default_door", "x": w - 3, "y": 0},
            {"blueprint_id": "default_desk", "x": 2, "y": 3},
            {"blueprint_id": "default_coffee_maker", "x": 2, "y": 3},
            {"blueprint_id": "default_cake", "x": 3, "y": 3},
            {"blueprint_id": "default_fridge", "x": 1, "y": 1},
            {"blueprint_id": "default_gramophone", "x": max(3, w // 2 + 1), "y": 2},
            {"blueprint_id": "default_easel", "x": max(3, w // 2 + 1), "y": max(3, h - 3)},
            {"blueprint_id": "default_sofa", "x": 2, "y": max(4, h - 3)},
            {"blueprint_id": "default_plant", "x": max(2, w - 2), "y": 2},
            {"blueprint_id": "default_street_lamp", "x": max(2, w - 2), "y": max(3, h - 3)},
        ]
        return {
            "name": name if len(name) >= 2 else "午后咖啡角",
            "width": w,
            "height": h,
            "wall_rows": 1,
            "palette_id": "cream_pastel",
            "ambient_phrase": clip_text(text, 55, "石砖配樱粉地毯的咖啡音乐角落，飘着甜点与黑胶唱片的暖意。"),
            "base_tile": "stone_tile",
            "tile_regions": regions,
            "placements": placements,
            "custom_blueprints": [],
        }

    # 主题 4：默认温馨卧室书房套间
    mid_x = max(5, w // 2)
    regions = [
        {"tile_id": "wood_wall", "x": 0, "y": 0, "w": w, "h": 1, "hollow": False},
        {"tile_id": "tatami", "x": 1, "y": 2, "w": max(3, mid_x - 2), "h": max(3, h - 4), "hollow": False},
        {"tile_id": "carpet_pink", "x": mid_x + 1, "y": 2, "w": max(3, w - mid_x - 2), "h": max(3, h - 4), "hollow": False},
        {"tile_id": "wood_wall", "x": mid_x, "y": 1, "w": 1, "h": max(2, h // 2 - 1), "hollow": False},
    ]
    placements = [
        {"blueprint_id": "default_wall_clock", "x": 2, "y": 0},
        {"blueprint_id": "default_window_poster", "x": min(w - 2, mid_x + 2), "y": 0},
        {"blueprint_id": "default_door", "x": mid_x, "y": 0},
        {"blueprint_id": "default_bed", "x": min(w - 3, mid_x + 2), "y": max(2, h - 3)},
        {"blueprint_id": "default_bookshelf", "x": 1, "y": 1},
        {"blueprint_id": "default_desk", "x": 2, "y": 3},
        {"blueprint_id": "default_lamp", "x": 2, "y": 3},
        {"blueprint_id": "default_notebook", "x": 3, "y": 3},
        {"blueprint_id": "default_cat_cushion", "x": 2, "y": max(4, h - 2)},
        {"blueprint_id": "default_plant", "x": min(w - 2, w - 2), "y": 2},
        {"blueprint_id": "default_hot_drink", "x": 1, "y": 1},
    ]
    return {
        "name": name if len(name) >= 2 else "温馨起居套间",
        "width": w,
        "height": h,
        "wall_rows": 1,
        "palette_id": "warm_stardew",
        "ambient_phrase": clip_text(text, 55, "划分出榻榻米阅读区与睡眠区的温暖套间，光线柔和安静。"),
        "base_tile": "wood_floor",
        "tile_regions": regions,
        "placements": placements,
        "custom_blueprints": [],
    }


def compile_map_from_text(
    prompt_text: str,
    *,
    width: int = 16,
    height: int = 12,
    use_llm: bool = True,
    available_blueprints: Mapping[str, Any] | None = None,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 18.0,
) -> dict[str, Any]:
    """根据用户一句描述，由 LLM（或主题兜底）生成带地形区划与物件布局的地图方案。"""
    clean_prompt = clip_text(prompt_text, 240, "一间温馨舒适的小屋")
    w = clamp_int(width, MIN_SPACE_WIDTH, MAX_SPACE_WIDTH, 16)
    h = clamp_int(height, MIN_SPACE_HEIGHT, MAX_SPACE_HEIGHT, 12)

    if use_llm:
        bp_lines: list[str] = []
        for bid, bp in list((available_blueprints or {}).items())[:36]:
            if isinstance(bp, Mapping):
                bp_lines.append(f"- {bid}: {bp.get('name', bid)}（{bp.get('placement', 'any')}, 占地{bp.get('footprint', [1, 1])}）")
        bp_hint = "\n".join(bp_lines) if bp_lines else "- default_desk, default_lamp, default_sofa, default_bed, default_plant, default_hot_drink, default_handheld"
        user_msg = (
            f"场景需求：{clean_prompt}\n"
            f"目标地图尺寸：width={w}, height={h}\n"
            f"可用内置蓝图：\n{bp_hint}\n"
            "请严格只输出一个 JSON 对象。"
        )
        parsed = _ask_llm_json(
            _MAP_SYSTEM_PROMPT,
            user_msg,
            adapter_provider=adapter_provider,
            timeout_sec=timeout_sec,
            max_tokens=1600,
        )
        if isinstance(parsed, dict) and (parsed.get("tile_regions") or parsed.get("placements")):
            custom_bps: list[dict[str, Any]] = []
            for raw_bp in (parsed.get("custom_blueprints") or [])[:2]:
                if isinstance(raw_bp, Mapping) and raw_bp.get("name"):
                    custom_bps.append(normalize_blueprint(raw_bp, builtin=False))

            regions: list[dict[str, Any]] = []
            for reg in (parsed.get("tile_regions") or [])[:48]:
                if not isinstance(reg, Mapping):
                    continue
                tid = str(reg.get("tile_id") or "").strip()
                if tid not in TILE_CATALOG:
                    continue
                regions.append({
                    "tile_id": tid,
                    "x": clamp_int(reg.get("x"), 0, w - 1, 0),
                    "y": clamp_int(reg.get("y"), 0, h - 1, 0),
                    "w": clamp_int(reg.get("w"), 1, w, 1),
                    "h": clamp_int(reg.get("h"), 1, h, 1),
                    "hollow": bool(reg.get("hollow", False)),
                })

            placements: list[dict[str, Any]] = []
            for pl in (parsed.get("placements") or [])[:32]:
                if not isinstance(pl, Mapping):
                    continue
                bid = str(pl.get("blueprint_id") or "").strip()
                if not bid:
                    continue
                entry: dict[str, Any] = {
                    "blueprint_id": bid,
                    "x": clamp_int(pl.get("x"), 0, w - 1, w // 2),
                    "y": clamp_int(pl.get("y"), 0, h - 1, max(1, h // 2)),
                }
                if pl.get("note_text"):
                    entry["note_text"] = clip_text(pl.get("note_text"), 80, "")
                placements.append(entry)

            base_tile = str(parsed.get("base_tile") or "wood_floor").strip()
            if base_tile not in TILE_CATALOG:
                base_tile = "wood_floor"

            map_spec = {
                "name": clip_text(parsed.get("name"), 16, "灵感地图"),
                "width": w,
                "height": h,
                "wall_rows": clamp_int(parsed.get("wall_rows"), 0, 2, 0),
                "palette_id": str(parsed.get("palette_id") or "warm_stardew").strip(),
                "ambient_phrase": clip_text(parsed.get("ambient_phrase"), 60, clean_prompt),
                "base_tile": base_tile,
                "tile_regions": regions,
                "placements": placements,
                "custom_blueprints": custom_bps,
            }
            return {
                "map_spec": map_spec,
                "used_llm": True,
                "note": "已由大模型设计地图分区、地形材质与家具布局。",
            }

    map_spec = _fallback_map_from_text(clean_prompt, w, h)
    return {
        "map_spec": map_spec,
        "used_llm": False,
        "note": "未调用大模型，已按场景关键词生成配套地形与物件布局。",
    }


_TOWN_PALETTES: tuple[str, ...] = (
    "warm_stardew",
    "midnight_handheld",
    "cyber_pastel",
    "gameboy_pocket",
    "ink_terminal",
)
_QUADRANT_SLOTS: tuple[str, ...] = ("nw", "ne", "sw", "se")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
VALID_TOWN_LAYOUTS: tuple[str, ...] = (
    "crossroads",
    "ring_plaza",
    "river_bridges",
    "coastal_pier",
    "winding_avenue",
    "courtyard_manor",
)

_TOWN_SYSTEM_PROMPT = """你是像素风文字世界的城镇总设计师。用户输入一句城镇设定描述，你必须只输出一个合法 JSON 对象（不要 markdown 围栏、不要任何坐标数字），由程序按确定性算法完成道路连通与建筑布局。

可用 role 枚举（严格六选一）：
- home（住宅/宿舍/旅馆/民宿）
- cafe（咖啡馆/茶屋/餐馆/烘焙店）
- shop（杂货铺/便利店/工坊/市集）
- library（图书馆/书屋/书店/画室/学院教室）
- arcade（电玩厅/游戏中心/社团娱乐室）
- public（公共会馆/邮局/沙龙/休息厅）

可用 zone_slot 枚举：nw（西北区）、ne（东北区）、sw（西南区）、se（东南区）；center 仅用于 zones。
可用 layout_style（按城镇地形格局选择，严禁做成十字路口）：ring_plaza（环岛喷泉广场）、river_bridges（双岸跨河桥梁）、coastal_pier（南岸海滨栈桥）、winding_avenue（曲折林荫大道）、courtyard_manor（对称庭院大道）。
可用地表 tile_id（均可行走）：grass, flower_grass, sand, cobble, stone_tile, wood_floor, dark_wood, tatami, carpet_pink, carpet_blue
可用边界/墙体 tile_id：hedge, water, brick_wall, wood_wall, white_wall, glass_wall
可用 palette_id：warm_stardew, midnight_handheld, cyber_pastel, gameboy_pocket, ink_terminal
可用 weather：clear, cloudy, rain, sakura, snow

JSON 输出结构：
{
  "name": "城镇名称(<=12字)",
  "theme": "seaside|snow_onsen|neon_market|forest_academy|sakura",
  "layout_style": "ring_plaza|river_bridges|coastal_pier|winding_avenue|courtyard_manor",
  "ambient_phrase": "一句话城镇白描(<=55字)",
  "palette_id": "warm_stardew",
  "allowed_weathers": ["clear", "cloudy", "rain"],
  "initial_weather": "clear",
  "ground_tile": "grass",
  "road_tile": "cobble",
  "plaza_tile": "stone_tile",
  "border_tile": "hedge",
  "accent_tile": "flower_grass",
  "has_water_feature": true,
  "zones": [
    {"slot": "nw", "name": "区名(<=10字)", "description": "一句话(<=30字)"},
    {"slot": "ne", "name": "...", "description": "..."},
    {"slot": "center", "name": "...", "description": "..."},
    {"slot": "sw", "name": "...", "description": "..."},
    {"slot": "se", "name": "...", "description": "..."}
  ],
  "buildings": [
    {
      "name": "建筑名(<=12字)",
      "role": "home|cafe|shop|library|arcade|public",
      "zone_slot": "nw|ne|sw|se",
      "ext_w": 7,
      "ext_h": 5,
      "roof_color": "#c9647a",
      "wall_tile": "brick_wall",
      "interior_floor_tile": "wood_floor",
      "interior_wall_tile": "wood_wall",
      "interior_palette": "warm_stardew",
      "interior_ambient": "室内白描(<=55字)",
      "icon": "🏠",
      "note_text": "可选屋内留言(<=60字)"
    }
  ]
}
注意：至少包含 1 栋 home（住处）和 1 栋 cafe 或 shop（饮食补给场所），各区建筑尽量均衡分布，可通过 ext_w(4..10) 与 ext_h(4..6) 拉开大小体量差异。"""


def _valid_hex(val: Any, fallback: str) -> str:
    txt = str(val or "").strip()
    return txt if _HEX_COLOR_RE.fullmatch(txt) else fallback


def _pick_walkable_tile(val: Any, fallback: str) -> str:
    tid = str(val or "").strip()
    if tid in TILE_CATALOG and TILE_CATALOG[tid].get("walkable", False):
        return tid
    return fallback


def _pick_wall_tile(val: Any, fallback: str) -> str:
    tid = str(val or "").strip()
    if tid in TILE_CATALOG and TILE_CATALOG[tid].get("is_wall", False):
        return tid
    return fallback


def _pick_border_tile(val: Any, fallback: str) -> str:
    tid = str(val or "").strip()
    if tid in TILE_CATALOG and not TILE_CATALOG[tid].get("walkable", True):
        return tid
    return fallback


def _town_theme_preset(theme_key: str) -> dict[str, Any]:
    presets: dict[str, dict[str, Any]] = {
        "seaside": {
            "name": "汐风海港镇",
            "theme": "seaside",
            "ambient_phrase": "海浪拍岸、铺满金沙与石板长堤的汐风海港小镇，飘着咖啡与海盐香气。",
            "palette_id": "warm_stardew",
            "allowed_weathers": ["clear", "cloudy", "rain"],
            "initial_weather": "clear",
            "ground_tile": "sand",
            "road_tile": "cobble",
            "plaza_tile": "stone_tile",
            "border_tile": "water",
            "accent_tile": "flower_grass",
            "has_water_feature": True,
            "zones": {
                "nw": ("西岸民宿区", "迎着海风的木屋民宿与港湾小舍。"),
                "ne": ("东岸商店街", "海景咖啡馆与补给渔货小店林立。"),
                "center": ("灯塔中央广场", "石砖广场中心立着指引全镇去向的布告栏。"),
                "sw": ("南滩观潮湾", "金沙海湾、篝火草坪与海风旧书屋所在。"),
                "se": ("港区文娱角", "入夜依旧热闹的海港游艺厅与会馆。"),
            },
            "buildings": [
                {"name": "潮汐民宿", "role": "home", "zone_slot": "nw", "roof_color": "#5b89a6", "wall_tile": "white_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "white_wall", "interior_ambient": "推窗能听见海浪声的木质民宿小屋。"},
                {"name": "贝壳宿舍", "role": "home", "zone_slot": "nw", "roof_color": "#72998e", "wall_tile": "wood_wall", "interior_floor_tile": "tatami", "interior_wall_tile": "wood_wall", "interior_ambient": "铺着清爽榻榻米的港湾伙伴宿舍。"},
                {"name": "海风咖啡屋", "role": "cafe", "zone_slot": "ne", "roof_color": "#c9885b", "wall_tile": "white_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "white_wall", "interior_ambient": "飘着现磨咖啡与海盐焦糖香气的观海咖啡屋。"},
                {"name": "渔港杂货铺", "role": "shop", "zone_slot": "ne", "roof_color": "#5e7ea6", "wall_tile": "wood_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "brick_wall", "interior_ambient": "摆满旅人点心、热饮与小道具的海港杂货铺。"},
                {"name": "海风二手书屋", "role": "library", "zone_slot": "sw", "roof_color": "#5a827e", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "靠海而建的静谧木质书屋，窗外是金沙碧海。"},
                {"name": "港湾游艺厅", "role": "arcade", "zone_slot": "se", "roof_color": "#8b63a8", "wall_tile": "brick_wall", "interior_floor_tile": "carpet_blue", "interior_wall_tile": "wood_wall", "interior_ambient": "闪着暖色霓虹与街机屏幕微光的海港游艺厅。", "interior_palette": "midnight_handheld"},
                {"name": "灯塔海滨会馆", "role": "public", "zone_slot": "se", "roof_color": "#6f8699", "wall_tile": "white_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "white_wall", "interior_ambient": "镇民聚集交流与作画休憩的海滨会馆。"},
                {"name": "码头烘焙屋", "role": "cafe", "zone_slot": "sw", "roof_color": "#c27a57", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "white_wall", "interior_ambient": "刚出炉面包与热可可飘香的码头小店。"},
            ],
        },
        "snow_onsen": {
            "name": "雪见温泉街",
            "theme": "snow_onsen",
            "ambient_phrase": "细雪轻落石街的冬日温泉小镇，暖灯木廊间冒着热茶与温泉水汽。",
            "palette_id": "ink_terminal",
            "allowed_weathers": ["snow", "cloudy", "clear"],
            "initial_weather": "snow",
            "ground_tile": "stone_tile",
            "road_tile": "cobble",
            "plaza_tile": "stone_tile",
            "border_tile": "hedge",
            "accent_tile": "grass",
            "has_water_feature": True,
            "zones": {
                "nw": ("西麓汤宿区", "安静暖和的日式温泉旅馆与旅人木屋。"),
                "ne": ("东街茶食街", "热气腾腾的茶屋、甜品铺与冬日补给铺。"),
                "center": ("温泉石泉广场", "中心广场的石砖旁竖着街道布告栏与铸铁灯。"),
                "sw": ("南溪冰雪庭院", "露天汤池、暖火草坪与松风静读斋。"),
                "se": ("竹影游憩区", "避寒休息厅与室内休闲游艺屋所在。"),
            },
            "buildings": [
                {"name": "汤宿温泉旅馆", "role": "home", "zone_slot": "nw", "roof_color": "#8f5446", "wall_tile": "wood_wall", "interior_floor_tile": "tatami", "interior_wall_tile": "wood_wall", "interior_ambient": "暖木香气与柔软榻榻米相伴的温泉旅馆。", "interior_palette": "warm_stardew"},
                {"name": "雪松小屋", "role": "home", "zone_slot": "nw", "roof_color": "#6c7f68", "wall_tile": "wood_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "窗台透着鹅黄灯光的温暖雪松木屋。", "interior_palette": "warm_stardew"},
                {"name": "雪见茶屋", "role": "cafe", "zone_slot": "ne", "roof_color": "#a86d4c", "wall_tile": "white_wall", "interior_floor_tile": "tatami", "interior_wall_tile": "wood_wall", "interior_ambient": "能喝到现煮热茶、拉面与暖点心的雪见茶屋。", "interior_palette": "warm_stardew"},
                {"name": "温泉小卖部", "role": "shop", "zone_slot": "ne", "roof_color": "#5e7488", "wall_tile": "wood_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "wood_wall", "interior_ambient": "摆满热饮、小点心和钥匙小物的街角店铺。"},
                {"name": "松风书斋", "role": "library", "zone_slot": "sw", "roof_color": "#556b68", "wall_tile": "wood_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "安静烤着暖意、伴雪看书的木质书斋。"},
                {"name": "竹影休息馆", "role": "arcade", "zone_slot": "se", "roof_color": "#6f5d80", "wall_tile": "brick_wall", "interior_floor_tile": "carpet_blue", "interior_wall_tile": "wood_wall", "interior_ambient": "放着桌游、掌机和软沙发的室内游艺休息馆。", "interior_palette": "warm_stardew"},
                {"name": "冬夜美术沙龙", "role": "public", "zone_slot": "se", "roof_color": "#7b6c63", "wall_tile": "white_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "white_wall", "interior_ambient": "摆着画架与留声机的温暖沙龙角落。"},
                {"name": "暖炉拉面亭", "role": "cafe", "zone_slot": "sw", "roof_color": "#b06554", "wall_tile": "brick_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "wood_wall", "interior_ambient": "热汤拉面香气四溢的小镇夜间食亭。", "interior_palette": "warm_stardew"},
            ],
        },
        "neon_market": {
            "name": "星海霓虹商业街",
            "theme": "neon_market",
            "ambient_phrase": "闪烁着霓虹招牌、石砖步道与通宵咖啡香的都市夜色商业镇。",
            "palette_id": "midnight_handheld",
            "allowed_weathers": ["rain", "cloudy", "clear"],
            "initial_weather": "cloudy",
            "ground_tile": "stone_tile",
            "road_tile": "cobble",
            "plaza_tile": "carpet_blue",
            "border_tile": "glass_wall",
            "accent_tile": "carpet_pink",
            "has_water_feature": False,
            "zones": {
                "nw": ("西区公寓楼", "整洁安静的都市公寓与程序员宿舍。"),
                "ne": ("霓虹夜市街", "24 小时亮着暖光的夜光咖啡与便利店。"),
                "center": ("星海中央广场", "星夜地毯铺就的十字中枢与数字布告栏。"),
                "sw": ("南西数据公园", "城市绿地、街灯长椅与数字阅览资料馆。"),
                "se": ("南东电玩中心", "赛博游戏机厅与像素艺术沙龙核心区。"),
            },
            "buildings": [
                {"name": "星海公寓", "role": "home", "zone_slot": "nw", "roof_color": "#556ea6", "wall_tile": "glass_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "white_wall", "interior_ambient": "干净安静的夜间公寓，摆着掌机与暖灯。"},
                {"name": "阁楼宿舍", "role": "home", "zone_slot": "nw", "roof_color": "#6a5f94", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "可随时补觉休息的小镇伙伴宿舍。"},
                {"name": "夜光咖啡bar", "role": "cafe", "zone_slot": "ne", "roof_color": "#c96f89", "wall_tile": "glass_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "glass_wall", "interior_ambient": "黑胶唱片缓缓转动、咖啡机亮着橙灯的夜店咖啡吧。"},
                {"name": "深夜便利店", "role": "shop", "zone_slot": "ne", "roof_color": "#4f8aa3", "wall_tile": "glass_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "white_wall", "interior_ambient": "全天候备好点心与热可可的明亮便利店。"},
                {"name": "数据档案馆", "role": "library", "zone_slot": "sw", "roof_color": "#4b6982", "wall_tile": "glass_wall", "interior_floor_tile": "carpet_blue", "interior_wall_tile": "white_wall", "interior_ambient": "静谧的玻璃幕墙阅览与资料查阅馆。"},
                {"name": "霓虹街机中心", "role": "arcade", "zone_slot": "se", "roof_color": "#a85ec9", "wall_tile": "brick_wall", "interior_floor_tile": "carpet_blue", "interior_wall_tile": "dark_wood", "interior_ambient": "摆满复古街机、游戏电脑与霓虹海报的游戏中心。", "interior_palette": "cyber_pastel"},
                {"name": "像素创客沙龙", "role": "public", "zone_slot": "se", "roof_color": "#6b809e", "wall_tile": "glass_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "white_wall", "interior_ambient": "交流创意与绘制草图的公共创客沙龙。"},
                {"name": "糖果甜品站", "role": "cafe", "zone_slot": "sw", "roof_color": "#cc7ca6", "wall_tile": "white_wall", "interior_floor_tile": "carpet_pink", "interior_wall_tile": "white_wall", "interior_ambient": "充满草莓奶油香气的小巧甜品店。", "interior_palette": "cyber_pastel"},
            ],
        },
        "forest_academy": {
            "name": "林间学院镇",
            "theme": "forest_academy",
            "ambient_phrase": "绿树与花径环绕的学院小镇，红砖图书馆、社团教室与茶香彼此呼应。",
            "palette_id": "warm_stardew",
            "allowed_weathers": ["clear", "cloudy", "rain", "sakura"],
            "initial_weather": "clear",
            "ground_tile": "grass",
            "road_tile": "cobble",
            "plaza_tile": "stone_tile",
            "border_tile": "hedge",
            "accent_tile": "flower_grass",
            "has_water_feature": True,
            "zones": {
                "nw": ("西苑宿舍区", "红砖绿篱掩映的学生与教职员宿舍。"),
                "ne": ("东廊食坊街", "飘着松饼与热茶香的校庭咖啡与小卖部。"),
                "center": ("学园钟楼广场", "石砖交汇的中央广场与校内布告栏。"),
                "sw": ("南林湖畔园区", "池畔草地、篝火与大藏书图书馆所在。"),
                "se": ("南东社团楼", "下课后聚集打游戏与画画的社团活动楼。"),
            },
            "buildings": [
                {"name": "红砖宿舍楼", "role": "home", "zone_slot": "nw", "roof_color": "#b55d66", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "温暖干净的学院宿舍，阳光能照到书桌和床铺。"},
                {"name": "导师木屋", "role": "home", "zone_slot": "nw", "roof_color": "#739468", "wall_tile": "wood_wall", "interior_floor_tile": "tatami", "interior_wall_tile": "wood_wall", "interior_ambient": "书架与绿植并立的林间安静住处。"},
                {"name": "校庭咖啡馆", "role": "cafe", "zone_slot": "ne", "roof_color": "#c78556", "wall_tile": "brick_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "white_wall", "interior_ambient": "飘着现磨咖啡与草莓奶油蛋糕香气的学院咖啡馆。"},
                {"name": "学园小卖部", "role": "shop", "zone_slot": "ne", "roof_color": "#5d7fa3", "wall_tile": "wood_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "white_wall", "interior_ambient": "贩售小点心、热饮与实用文具的学院小卖部。"},
                {"name": "林间大图书馆", "role": "library", "zone_slot": "sw", "roof_color": "#527d78", "wall_tile": "brick_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "wood_wall", "interior_ambient": "藏书丰富、木梯与阅读桌排列齐整的林间图书馆。"},
                {"name": "游戏社活动室", "role": "arcade", "zone_slot": "se", "roof_color": "#875fa3", "wall_tile": "brick_wall", "interior_floor_tile": "carpet_blue", "interior_wall_tile": "wood_wall", "interior_ambient": "放满电脑、掌机与街机的放学后社团活动室。", "interior_palette": "midnight_handheld"},
                {"name": "林间美术教室", "role": "public", "zone_slot": "se", "roof_color": "#94795d", "wall_tile": "white_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "white_wall", "interior_ambient": "立着木质画架与留声机的明亮美术活动室。"},
                {"name": "温室茶亭", "role": "cafe", "zone_slot": "sw", "roof_color": "#6b9c75", "wall_tile": "glass_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "white_wall", "interior_ambient": "玻璃花房里摆着热茶与点心的温室茶亭。"},
            ],
        },
        "sakura": {
            "name": "春樱和风镇",
            "theme": "sakura",
            "ambient_phrase": "春风拂过樱林与鹅卵石街的恬静小镇，各处建筑都推门即入。",
            "palette_id": "warm_stardew",
            "allowed_weathers": ["clear", "cloudy", "rain", "sakura"],
            "initial_weather": "sakura",
            "ground_tile": "grass",
            "road_tile": "cobble",
            "plaza_tile": "stone_tile",
            "border_tile": "hedge",
            "accent_tile": "flower_grass",
            "has_water_feature": True,
            "zones": {
                "nw": ("北西居住区", "清静舒适的住宅木屋与旅人宿舍街区。"),
                "ne": ("北东商店街", "茶点铺与日常杂货铺相映成趣的商业街区。"),
                "center": ("樱花中央广场", "石板主干道交汇的中央广场与小镇布告栏。"),
                "sw": ("南西水畔林园", "湖畔公园、暖火草坪与静谧书屋所在。"),
                "se": ("南东游憩坊", "怀旧电玩屋与邻里公共会馆聚集的休闲区。"),
            },
            "buildings": [
                {"name": "和风木屋", "role": "home", "zone_slot": "nw", "roof_color": "#c9647a", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "温暖舒适的和风木屋，摆着软床与热茶。"},
                {"name": "旅人宿舍", "role": "home", "zone_slot": "nw", "roof_color": "#729968", "wall_tile": "wood_wall", "interior_floor_tile": "tatami", "interior_wall_tile": "wood_wall", "interior_ambient": "铺着清新榻榻米的整洁旅人宿舍。"},
                {"name": "樱花茶点铺", "role": "cafe", "zone_slot": "ne", "roof_color": "#c9885b", "wall_tile": "white_wall", "interior_floor_tile": "dark_wood", "interior_wall_tile": "white_wall", "interior_ambient": "充满咖啡香、甜品与黑胶旋律的街角茶点铺。"},
                {"name": "街角杂货铺", "role": "shop", "zone_slot": "ne", "roof_color": "#5e7ea6", "wall_tile": "wood_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "brick_wall", "interior_ambient": "整齐放着点心、热饮与各式小道具的街角杂货铺。"},
                {"name": "静谧书屋", "role": "library", "zone_slot": "sw", "roof_color": "#5a827e", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "墨香与林间微风流淌的安静书屋。"},
                {"name": "怀旧电玩屋", "role": "arcade", "zone_slot": "se", "roof_color": "#8a5ea6", "wall_tile": "brick_wall", "interior_floor_tile": "carpet_blue", "interior_wall_tile": "wood_wall", "interior_ambient": "放着老式街机与游戏主机的街角电玩屋。", "interior_palette": "midnight_handheld"},
                {"name": "邻里会馆", "role": "public", "zone_slot": "se", "roof_color": "#807a6e", "wall_tile": "white_wall", "interior_floor_tile": "stone_tile", "interior_wall_tile": "white_wall", "interior_ambient": "可供镇民自由聊天、看画休息的明亮会馆。"},
                {"name": "湖畔小食堂", "role": "cafe", "zone_slot": "sw", "roof_color": "#b86b5e", "wall_tile": "brick_wall", "interior_floor_tile": "wood_floor", "interior_wall_tile": "wood_wall", "interior_ambient": "供应热腾腾拉面与红茶的暖心小食堂。"},
            ],
        },
    }
    return dict(presets.get(theme_key) or presets["sakura"])


def _detect_town_theme(prompt_text: str) -> str:
    low = str(prompt_text or "").casefold()
    if any(k in low for k in ("海", "港", "岛", "沙滩", "渔", "潮", "湾", "海滨", "sea", "beach", "harbor")):
        return "seaside"
    if any(k in low for k in ("雪", "冬", "温泉", "冰", "汤", "snow", "onsen", "winter")):
        return "snow_onsen"
    if any(k in low for k in ("赛博", "霓虹", "未来", "都市", "夜市", "电玩", "cyber", "neon")):
        return "neon_market"
    if any(k in low for k in ("学院", "校园", "森林", "林间", "魔法", "书院", "academy", "forest", "school")):
        return "forest_academy"
    return "sakura"


def _infer_town_layout_style(theme: str, prompt_text: str) -> str:
    low = f"{theme} {prompt_text}".lower()
    if any(k in low for k in ("海", "港", "码头", "滩", "湾", "汐", "sea", "seaside", "harbor", "pier", "port", "coast", "beach")):
        return "coastal_pier"
    if any(k in low for k in ("河", "桥", "运河", "水乡", "溪", "river", "bridge", "canal")):
        return "river_bridges"
    if any(k in low for k in ("环", "喷泉", "钟楼", "祭典", "广场", "霓虹", "集市", "ring", "fountain", "plaza", "neon_market")):
        return "ring_plaza"
    if any(k in low for k in ("林荫", "山", "小径", "森林", "林间", "林", "温泉", "snow_onsen", "forest", "winding", "hill")):
        return "winding_avenue"
    if any(k in low for k in ("庄园", "公馆", "院", "学园", "学院", "古堡", "courtyard", "manor", "academy")):
        return "courtyard_manor"
    non_cross = ("ring_plaza", "river_bridges", "coastal_pier", "winding_avenue", "courtyard_manor")
    acc = sum((idx + 1) * ord(ch) for idx, ch in enumerate(low))
    return non_cross[acc % len(non_cross)]


def _sanitize_town_spec(
    raw: Mapping[str, Any] | None,
    *,
    width: int,
    height: int,
    building_count: int,
    prompt_text: str,
) -> dict[str, Any]:
    src = raw if isinstance(raw, Mapping) else {}
    theme = str(src.get("theme") or _detect_town_theme(prompt_text)).strip().lower()
    if theme not in ("seaside", "snow_onsen", "neon_market", "forest_academy", "sakura"):
        theme = _detect_town_theme(prompt_text)
    preset = _town_theme_preset(theme)
    raw_layout = str(src.get("layout_style") or "").strip().lower()
    explicit_cross = "十字" in prompt_text or "crossroads" in prompt_text.lower()
    if raw_layout in VALID_TOWN_LAYOUTS and (raw_layout != "crossroads" or explicit_cross):
        layout_style = raw_layout
    else:
        layout_style = _infer_town_layout_style(theme, prompt_text)

    palette_id = str(src.get("palette_id") or preset["palette_id"]).strip()
    if palette_id not in _TOWN_PALETTES:
        palette_id = str(preset["palette_id"])

    raw_weathers = src.get("allowed_weathers")
    allowed_weathers: list[str] = []
    if isinstance(raw_weathers, (list, tuple)):
        for w in raw_weathers:
            wc = str(w or "").strip().lower()
            if wc in weather.VALID_WEATHERS and wc not in allowed_weathers:
                allowed_weathers.append(wc)
    if not allowed_weathers:
        allowed_weathers = list(preset["allowed_weathers"])

    init_w = str(src.get("initial_weather") or preset["initial_weather"]).strip().lower()
    if init_w not in allowed_weathers:
        init_w = allowed_weathers[0]

    ground_tile = _pick_walkable_tile(src.get("ground_tile"), str(preset["ground_tile"]))
    road_tile = _pick_walkable_tile(src.get("road_tile"), str(preset["road_tile"]))
    if road_tile == ground_tile:
        road_tile = "cobble" if ground_tile != "cobble" else "wood_floor"
    plaza_tile = _pick_walkable_tile(src.get("plaza_tile"), str(preset["plaza_tile"]))
    if plaza_tile == ground_tile:
        if (theme == "neon_market" or palette_id == "midnight_handheld") and ground_tile != "carpet_blue":
            plaza_tile = "carpet_blue"
        elif ground_tile == "stone_tile":
            plaza_tile = "wood_floor"
        else:
            plaza_tile = "stone_tile"
    accent_tile = _pick_walkable_tile(src.get("accent_tile"), str(preset["accent_tile"]))
    border_tile = _pick_border_tile(src.get("border_tile"), str(preset["border_tile"]))
    has_water = bool(src.get("has_water_feature", preset["has_water_feature"]))

    zones_by_slot: dict[str, dict[str, str]] = {
        slot: {"slot": slot, "name": zn, "description": zd}
        for slot, (zn, zd) in preset["zones"].items()
    }
    if isinstance(src.get("zones"), list):
        for z in src["zones"]:
            if not isinstance(z, Mapping):
                continue
            slot = str(z.get("slot") or "").strip().lower()
            if slot in zones_by_slot:
                zones_by_slot[slot] = {
                    "slot": slot,
                    "name": clip_text(z.get("name"), 12, zones_by_slot[slot]["name"]),
                    "description": clip_text(z.get("description"), 42, zones_by_slot[slot]["description"]),
                }

    raw_bldgs = [b for b in (src.get("buildings") or []) if isinstance(b, Mapping)]
    target_n = max(3, min(8, int(building_count)))
    quad_counts: dict[str, int] = {q: 0 for q in _QUADRANT_SLOTS}
    sanitized_bldgs: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    def _pick_slot(preferred: str) -> str:
        p = str(preferred or "").strip().lower()
        if p in quad_counts and quad_counts[p] < 2:
            return p
        return min(_QUADRANT_SLOTS, key=lambda q: quad_counts[q])

    def _add_clean_bldg(item: Mapping[str, Any], idx_hint: int) -> None:
        raw_name = clip_text(item.get("name"), 16, f"建筑{idx_hint + 1}")
        name = raw_name
        suffix = 2
        while name in seen_names:
            name = clip_text(f"{raw_name[:10]}{suffix}", 16, f"建筑{idx_hint + suffix}")
            suffix += 1
        seen_names.add(name)

        role = venue_semantics.normalize_venue_role(
            item.get("role"), category=item.get("category"), name=name,
        )
        slot = _pick_slot(str(item.get("zone_slot") or _QUADRANT_SLOTS[idx_hint % 4]))
        quad_counts[slot] += 1
        int_pal = str(item.get("interior_palette") or palette_id).strip()
        if int_pal not in _TOWN_PALETTES:
            int_pal = palette_id
        default_wall = "brick_wall" if role in ("home", "library", "arcade") else "wood_wall"
        default_floor = "tatami" if (role == "home" and idx_hint % 2 == 1) else ("dark_wood" if role == "cafe" else "wood_floor")
        b_item: dict[str, Any] = {
            "name": name,
            "role": role,
            "category": venue_semantics.default_category_for_role(role),
            "restock_profile": venue_semantics.restock_profile_for_building({"role": role, "name": name}),
            "affordances": venue_semantics.building_affordance_hints({"role": role, "name": name}),
            "zone_slot": slot,
            "roof_color": _valid_hex(item.get("roof_color"), "#c9647a"),
            "wall_tile": _pick_wall_tile(item.get("wall_tile"), default_wall),
            "interior_floor_tile": _pick_walkable_tile(item.get("interior_floor_tile") or item.get("floor_tile"), default_floor),
            "interior_wall_tile": _pick_wall_tile(item.get("interior_wall_tile"), "wood_wall"),
            "interior_palette": int_pal,
            "interior_ambient": clip_text(item.get("interior_ambient"), 60, f"「{name}」的室内空间，推门可回到街道。"),
            "icon": clip_text(item.get("icon"), 4, venue_semantics.default_icon_for_role(role)),
            "note_text": clip_text(item.get("note_text"), 80, ""),
        }
        for passthrough in ("location_id", "bed_count", "rug_tile", "partition_style", "furniture_clusters", "scene_items", "rug_style", "room_shape"):
            if item.get(passthrough) is not None:
                b_item[passthrough] = item[passthrough]
        if item.get("interior_width") is not None:
            b_item["interior_width"] = clamp_int(item["interior_width"], 8, 36, 16)
        if item.get("interior_height") is not None:
            b_item["interior_height"] = clamp_int(item["interior_height"], 6, 28, 11)
        if item.get("ext_w") is not None:
            b_item["ext_w"] = clamp_int(item.get("ext_w"), 4, 10, 6)
        if item.get("ext_h") is not None:
            b_item["ext_h"] = clamp_int(item.get("ext_h"), 4, 6, 5)
        sanitized_bldgs.append(b_item)

    for idx, rb in enumerate(raw_bldgs[:target_n]):
        _add_clean_bldg(rb, idx)

    for idx, fb in enumerate(preset["buildings"]):
        if len(sanitized_bldgs) >= target_n:
            break
        if fb["name"] in seen_names:
            continue
        _add_clean_bldg(fb, len(sanitized_bldgs) + idx)

    if not any(b["role"] == "home" for b in sanitized_bldgs):
        candidate = next((b for b in reversed(sanitized_bldgs) if not venue_semantics.is_food_building(b)), sanitized_bldgs[0])
        candidate["role"] = "home"
        candidate["category"] = "home"
        candidate["restock_profile"] = ""
        candidate["affordances"] = ["rest"]
        candidate["icon"] = venue_semantics.default_icon_for_role("home")

    if not any(venue_semantics.is_food_building(b) for b in sanitized_bldgs):
        candidate = next((b for b in reversed(sanitized_bldgs) if b["role"] != "home"), sanitized_bldgs[-1])
        candidate["role"] = "cafe"
        candidate["category"] = "cafe"
        candidate["restock_profile"] = "cafe"
        candidate["affordances"] = ["social", "food"]
        candidate["icon"] = venue_semantics.default_icon_for_role("cafe")

    return {
        "name": clip_text(src.get("name"), 16, str(preset["name"])),
        **({"seed": src["seed"]} if type(src.get("seed")) is int else {}),
        "theme": theme,
        "layout_style": layout_style,
        "world_prompt": clip_text(prompt_text, 240, ""),
        "width": clamp_int(width, 28, 72, 48),
        "height": clamp_int(height, 22, 52, 36),
        "ambient_phrase": clip_text(src.get("ambient_phrase"), 60, str(preset["ambient_phrase"])),
        "palette_id": palette_id,
        "allowed_weathers": allowed_weathers,
        "initial_weather": init_w,
        "ground_tile": ground_tile,
        "road_tile": road_tile,
        "plaza_tile": plaza_tile,
        "border_tile": border_tile,
        "accent_tile": accent_tile,
        "has_water_feature": has_water,
        "zones": [zones_by_slot[s] for s in ("nw", "ne", "center", "sw", "se")],
        "buildings": sanitized_bldgs,
    }


def _fallback_town_spec_from_text(prompt_text: str, width: int, height: int, building_count: int) -> dict[str, Any]:
    theme = _detect_town_theme(prompt_text)
    preset = _town_theme_preset(theme)
    return _sanitize_town_spec(
        preset,
        width=width,
        height=height,
        building_count=building_count,
        prompt_text=prompt_text,
    )


def compile_town_spec_from_text(
    prompt_text: str,
    *,
    width: int | None = None,
    height: int | None = None,
    building_count: int = 6,
    use_llm: bool = True,
    adapter_provider: Callable[[], Any] | None = None,
    timeout_sec: float = 18.0,
) -> dict[str, Any]:
    """根据一句自然语言描述编译分层城镇设计蓝本（语义归 LLM，几何与连通性交由算法确定性布局）。"""
    clean_prompt = clip_text(prompt_text, 240, "一座温馨宁静的像素风格小镇")
    tw = clamp_int(width if width is not None else 48, 28, 72, 48)
    th = clamp_int(height if height is not None else 36, 22, 52, 36)
    b_cnt = clamp_int(building_count, 3, 8, 6)

    if use_llm:
        user_msg = (
            f"城镇设计需求：{clean_prompt}\n"
            f"城镇规模参考：{tw}×{th}，建筑数量建议 {b_cnt} 栋（严禁输出任何 x/y 坐标）。\n"
            "请严格只输出一个合法 JSON 对象。"
        )
        parsed = _ask_llm_json(
            _TOWN_SYSTEM_PROMPT,
            user_msg,
            adapter_provider=adapter_provider,
            timeout_sec=timeout_sec,
            max_tokens=1600,
        )
        if isinstance(parsed, dict) and parsed.get("buildings"):
            spec = _sanitize_town_spec(
                parsed,
                width=tw,
                height=th,
                building_count=b_cnt,
                prompt_text=clean_prompt,
            )
            return {
                "town_spec": spec,
                "used_llm": True,
                "note": f"已由大模型设计「{spec['name']}」的街区主题与 {len(spec['buildings'])} 栋建筑，程序已完成确定性路网与连通性生成。",
            }

    spec = _fallback_town_spec_from_text(clean_prompt, tw, th, b_cnt)
    return {
        "town_spec": spec,
        "used_llm": False,
        "note": f"未调用大模型，已按「{spec['name']}」主题模板确定性生成街区路网与 {len(spec['buildings'])} 栋可进入建筑。",
    }
