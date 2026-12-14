"""Read visual cues from character packs before matching them to portrait pixels."""
from __future__ import annotations

from collections import Counter
import re

from PIL import ImageColor


# Fold only vocabulary used by the appearance reader. The pack itself is untouched.
_FOLD = str.maketrans(
    "發髮長頭雙馬辮捲鬆紅藍綠黃銀淺烏櫻圓鏡護飾帶緞絲夾側邊紋線裝禮領連寬褲燈籠郵紡車輪觀徵貓獸縫單風飛後髒條緊襯內鈕繩鮮頂翹",
    "发发长头双马辫卷松红蓝绿黄银浅乌樱圆镜护饰带缎丝夹侧边纹线装礼领连宽裤灯笼邮纺车轮观征猫兽缝单风飞后脏条紧衬内钮绳鲜顶翘")


def appearance_text(description):
    text = str(description or "").translate(_FOLD)
    # A common pack format is "(角色外表: ... ) (性格: ... )". Dialogue and
    # references to other characters in the biography are not outfit descriptions.
    section = re.search(r"[(（]\s*(?:角色|人物)?(?:外表|外观|外貌|形象|相貌|容貌)\s*[:：]", text)
    if section:
        start = section.end()
        depth = 1
        for index in range(start, len(text)):
            if text[index] in "(（":
                depth += 1
            elif text[index] in ")）":
                depth -= 1
                if depth == 0:
                    return text[start:index]
        return text[start:]
    # Keep dialogue and personality notes out of labelled, line-oriented cards.
    section = re.search(r"(?:^|[。\n])\s*(?:\d+[.、．)]\s*)?(?:appearance|physical description|外表|外貌|外观)\s*[:：]\s*([^\n]+)",
                        text, re.IGNORECASE)
    return section[1] if section else text


def style_hints(text):
    """Match the named garment independently from the width of its sleeves."""
    hints = {}
    for key, options in (
        ("hair_style", (("twin", r"双马尾|pigtails|twin[- ]?tails"),
                        ("ponytail", r"马尾|ponytail"), ("bob", r"齐肩|齐颊|波波头|\bbob\b"),
                        ("long", r"长发|长直|及腰|waist[- ]length|long (?:\w+ ){0,3}hair"),
                        ("spiky", r"刺猬头|炸毛|乱翘|spiky (?:\w+ ){0,3}hair"),
                        ("fluffy", r"(?:蓬松|松散|凌乱)(?:的)?(?:短发|头发)|(?:短发|头发)[^，。]{0,4}蓬松|(?:fluffy|tousled|messy) (?:\w+ ){0,3}hair"),
                        ("short", r"短发|short (?:\w+ ){0,3}hair"))),
        ("outfit_style", (("hoodie", r"卫衣|连帽|hoodie|hooded"),
                          ("dress", r"连衣裙|礼服|长裙|\bdress\b|\bgown\b"),
                          ("uniform", r"制服|西装|uniform|blazer"),
                          ("jacket", r"夹克|外套|jacket|coat"))),
        ("ornament", (("star", r"星.{0,4}发(?:饰|夹)|star[- ]hair[- ]?clips?"),
                      ("clip", r"发夹|hair[- ]?clips?"), ("glasses", r"眼镜|\bglasses\b"),
                      ("bow", r"hair bow|头.{0,5}蝴蝶结"), ("ribbon", r"丝带发饰|发饰|hair ribbon"))),
    ):
        for value, pattern in options:
            if re.search(pattern, text, re.I):
                hints[key] = value
                break
    if re.search(r"双丸子|双发髻|双团子|twin (?:half[- ]?)?buns|space buns", text, re.I):
        hints["hair_style"] = "buns"
    if re.search(r"呆毛|ahoge|cowlick", text, re.I):
        hints["tuft"] = True
    if re.search(r"高挑|身(?:材|形)[^，。]{0,6}(?:修长|高大)|\btall\b|long[- ]legged", text, re.I):
        hints["stature"] = "tall"
    elif re.search(r"娇小|矮小|(?:petite|short) (?:build|stature)", text, re.I):
        hints["stature"] = "regular"
    return hints


# Extra layers are independent of the single hair ornament in the saved schema.
# The final indexed sprite stores their pixels and colours.
LAYERS = {
    "hat": ("rabbit",),
    "goggles": ("round", "cross"),
    "bag": ("satchel",),
    "pants": ("puff",),
    "prop": ("wheel",),
}


def layers(text):
    result = {}
    if re.search(r"兔(?:子)?耳|长耳帽", text):
        result["hat"] = "rabbit"
    if re.search(r"护目镜|风镜|飞行镜", text):
        result["goggles"] = "cross" if re.search(r"[Xx×✕]」?字|交叉缝线", text) else "round"
    if re.search(r"邮差包|挎包|斜挎[^，。；]{0,15}包|单肩包|信使包", text):
        result["bag"] = "satchel"
    if re.search(r"灯笼裤|泡泡裤|南瓜裤", text):
        result["pants"] = "puff"
    if re.search(r"纺车|纺纱轮", text):
        result["prop"] = "wheel"
    return result


def selected_layers(info, overrides):
    result = {}
    for key, choices in LAYERS.items():
        choice = overrides.get(key)
        if choice not in (*choices, "none"):
            choice = info.get(key)
        if choice in choices:
            result[key] = choice
    return result


# Colour hints are search targets, not a second fixed palette. Constrain each
# noun to the same short phrase so a brown bag cannot colour a pink hoodie.
_COLORS = {
    "粉橙": "#f6c6b2", "粉红": "#f59bb8", "粉": "#f8b6ca", "桃": "#fab5b2",
    "金": "#ecc473", "黄": "#f3cd4c", "橙": "#f19444", "红": "#d33243",
    "白": "#f5efea", "银": "#dddded", "黑": "#28202e", "灰": "#898592",
    "棕": "#855039", "褐": "#784331", "栗": "#8c4736", "茶": "#9f653a",
    "蓝": "#4166c7", "绿": "#489862", "紫": "#9563be",
}
_COLOR_RE = re.compile(r"(深|浅|淡|亮|鲜)?(" + "|".join(_COLORS) + r")色?")
_REGIONS = {
    "hair_color": (r"(?:短|长|卷|直|头|双马尾|马尾)?发(?!型|饰|夹|带|绳|出)|双马尾", .12, .64),
    "eye_color": (r"双眼|双眸|眼眸|眼睛|瞳(?:孔|色)?", .17, .52),
    "outfit_color": (r"外套|卫衣|帽衫|上衣|夹克|礼服|连衣裙|制服|长袍|大衣", .32, .78),
    "outfit_inner": (r"内搭|内衬|泳衣|连身衣|衬衫|背心|打底衫", .33, .74),
    "outfit_accent": (r"滚边|镶边|条纹|袖边|袖口", .32, .75),
    "accessory_color": (r"发饰|发夹|发箍|头带", .02, .37),
    "legs_color": (r"裤|丝袜|长袜|短袜", .68, .96),
    "shoes_color": (r"鞋|靴", .88, 1.01),
    "hat_color": (r"帽子|兔耳帽|礼帽", 0, .36),
    "goggle_color": (r"护目镜|风镜|飞行镜", .08, .46),
    "bag_color": (r"邮差包|挎包|信使包|单肩包", .43, .86),
}


def _color_hints(text):
    hints = {}
    for phrase in re.split(r"[，。,;；\n：:、]", text):
        for key, (noun, _, _) in _REGIONS.items():
            if key in hints:
                continue
            match = re.search(noun, phrase)
            if not match:
                continue
            colors = list(_COLOR_RE.finditer(phrase[max(0, match.start()-10):match.start()]))
            if not colors:
                continue
            modifier, label = colors[-1].groups()
            target = ImageColor.getrgb(_COLORS[label])
            if key == "eye_color" and label.startswith("粉"):
                target = (218, 52, 103)
            elif modifier == "深":
                target = tuple(round(c*.63) for c in target)
            elif modifier in ("浅", "淡"):
                target = tuple((c+255)//2 for c in target)
            hints[key] = target
    # Stop at commas and other nouns so a hair colour cannot leak onto a dress.
    labels = {"black":"黑", "white":"白", "brown":"棕", "blonde":"金", "blond":"金",
              "golden":"金", "gold":"金", "silver":"银", "grey":"灰", "gray":"灰",
              "pink":"粉红", "red":"红", "orange":"橙", "green":"绿", "blue":"蓝",
              "purple":"紫", "violet":"紫", "yellow":"黄"}
    for phrase in re.split(r"[,.;\n]", text.lower()):
        words = re.findall(r"[a-z]+", phrase)
        last = None
        for i, word in enumerate(words):
            if word in labels:
                last = i
                if i == 1 and words[0] in _EN_ITEMS:
                    hints.setdefault(_EN_ITEMS[words[0]], ImageColor.getrgb(_COLORS[labels[word]]))
                    last = None
            elif last is not None and i-last <= 3:
                key = _EN_ITEMS.get(word)
                if key:
                    hints.setdefault(key, ImageColor.getrgb(_COLORS[labels[words[last]]]))
                    last = None
    return hints


_EN_ITEMS = {noun: key for key, nouns in {
    "hair_color": "hair locks braids", "eye_color": "eye eyes irises",
    "outfit_color": "jacket coat dress uniform hoodie gown", "outfit_inner": "shirt vest",
    "outfit_accent": "trim stripes cuffs", "accessory_color": "hairclips hairclip headband",
    "legs_color": "leggings pants trousers stockings", "shoes_color": "boots shoes",
    "bag_color": "bag satchel", "hat_color": "hat cap", "goggle_color": "goggles",
}.items() for noun in nouns.split()}


def guided_colors(image, text, observed):
    """Recheck conflicting colours around the lower-body axis, away from large props."""
    hints = _color_hints(text)
    if not hints:
        return {}
    im = image.copy()
    im.thumbnail((180, 208))
    bounds = im.getbbox()
    if not bounds:
        return {}
    im = im.crop(bounds)
    w, h = im.size
    px = im.load()
    feet = sorted(x for y in range(int(.79*h), int(.94*h)) for x in range(w) if px[x, y][3] > 180)
    center = feet[len(feet)//2] if feet else w/2
    colors = {}
    for key, target in hints.items():
        if key in observed:
            current = ImageColor.getrgb(observed[key])
            close = max(abs(a-b) for a, b in zip(current, target)) <= 66
            if key == "accessory_color" and observed.get("side"):
                continue
            if close and not (target[2] > target[1]+14 and current[2] < current[1]):
                continue
        _, low, high = _REGIONS[key]
        radius = h*(.12 if key in ("eye_color", "goggle_color") else
                    .50 if key in ("outfit_accent", "accessory_color") else .25)
        hits = Counter()
        for y in range(int(h*low), min(h, int(h*high)+1)):
            for x in range(max(0, int(center-radius)), min(w, int(center+radius)+1)):
                r, g, b, alpha = px[x, y]
                if alpha >= 180:
                    hits[(r//16, g//16, b//16)] += 1
        # Let small, saturated details such as an iris survive a mostly pale face.
        minimum = 2 if key == "eye_color" else 4
        candidates = [(tuple(c*16+8 for c in bucket), n) for bucket, n in hits.items() if n >= minimum]
        def score(item):
            rgb, n = item
            return sum((a-b)**2 for a, b in zip(rgb, target)) + (24000 if key == "outfit_color" else 3000)/n
        if candidates:
            nearest = min(candidates, key=score)
            if score(nearest) < 5200:
                rgb = nearest[0]
            elif key in ("eye_color", "accessory_color", "shoes_color", "legs_color"):
                rgb = target
            else:
                # A different pose or outfit may contradict the pack's default description.
                continue
            colors[key] = "#%02x%02x%02x" % rgb
    return colors
