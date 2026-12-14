"""Bundled, allowlisted sprite skills. The local path does not require a model."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
from pathlib import Path
import re

from PIL import ImageColor

from . import sprite_traits


PALETTE = "sprite-palette"
COSTUME = "sprite-costume"
TURN = "sprite-turnaround"
CATALOG = {
    PALETTE: ("分区取色", "分别取发色、瞳色、衣料、滚边和发饰颜色"),
    COSTUME: ("服饰还原", "结合立绘轮廓和外表描述，判断发型、身形、领口及配饰"),
    TURN: ("四向一致", "固定单侧发饰的位置，让转身后的配色跟随正面"),
}


def enabled(requested=None):
    if requested is None:
        return tuple(CATALOG)
    if not isinstance(requested, (list, tuple)) or any(k not in tuple(CATALOG) for k in requested):
        raise ValueError("未知的像素技能，请刷新页面后重试。")
    return tuple(k for k in CATALOG if k in requested)


@lru_cache(maxsize=len(CATALOG))
def _instructions(key):
    # Only plugin resources are accepted. A character description is never a file name.
    if key not in CATALOG:
        raise ValueError("未知的像素技能。")
    source = Path(__file__).parent / "skills" / key / "SKILL.md"
    return source.read_text(encoding="utf-8").split("\n---\n", 1)[1].strip()


def guidance(skills, turn=False):
    return "\n".join(_instructions(key) for key in enabled(skills) if (key == TURN) == turn)


def _tone(colors):
    """Pick an observed colour cluster before averaging, to avoid grey mixes."""
    bins = Counter((r//40, g//40, b//40) for r, g, b in colors)
    if not bins:
        return None
    bucket = bins.most_common(1)[0][0]
    hits = [c for c in colors if tuple(x//40 for x in c) == bucket]
    return tuple(sum(ch)//len(ch) for ch in zip(*hits))


def _hex(rgb):
    return "#%02x%02x%02x" % rgb


def _distance(first, second):
    return max(abs(x-y) for x, y in zip(first, second))


def _colourful(rgb, against):
    strength = max(rgb)
    if strength < 99 or strength-min(rgb) < 54:
        return False
    return sum(abs(x/strength-y/max(1, max(against))) for x, y in zip(rgb, against)) > .48


def _luma(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def _same_hair_family(c, hair, shade):
    """Match base hair or hue-shifted anime hair shadow (e.g. orange->warm brown/plum)."""
    if min(_distance(c, hair), _distance(c, shade)) < 42:
        return True
    # Darker shadow sharing the same warm/cool direction as hair.
    if _luma(c) <= _luma(hair) + 12 and _luma(c) >= _luma(hair) * 0.35:
        if (hair[0] - hair[2]) * (c[0] - c[2]) >= 0 and sum(abs(a - b) for a, b in zip(c, hair)) < 145:
            return True
    return False


def _detect_headband(face, hair, shade, skin_rgb, upper_tone=None):
    """Detect a symmetric contrasting headband arc across the upper crown (e.g. yellow/white band)."""
    band = [
        (x, y, c) for x, y, c in face
        if 0.06 < y < 0.40 and abs(x) <= 0.46
        and _distance(c, hair) > 54
        and not _same_hair_family(c, hair, shade)
        and (not skin_rgb or _distance(c, skin_rgb) > 28 or _luma(hair) < 95)
        and (not upper_tone or _distance(c, upper_tone) > 48)
    ]
    if len(band) < max(8, len(face) * 0.008):
        return None
    col = _tone([c for _, _, c in band])
    if not col or _distance(col, hair) <= 58:
        return None
    # Real headbands stand out as a bright/distinct band, not dark hair shading/lineart.
    if _luma(col) < _luma(hair) - 10 and (hair[0] - hair[2]) * (col[0] - col[2]) >= -200:
        return None
    matched = [(x, y, c) for x, y, c in band if _distance(c, col) < 46]
    left = [c for x, _, c in matched if x < -0.04]
    right = [c for x, _, c in matched if x > 0.04]
    if len(left) < 4 or len(right) < 4:
        return None
    # Headbands are thin vertically (<= 0.18 of head height) and span both sides cleanly.
    ys = sorted(y for _, y, _ in matched)
    if ys[-1 - len(ys)//10] - ys[len(ys)//10] > 0.20:
        return None
    return _hex(_tone(left + right))


def _detect_glasses(pts, cx, top, span, head, skin_rgb):
    """Detect dark-rimmed clear eyeglasses (dual horizontal frame spans + bright sclera/skin inside)."""
    if not skin_rgb or span < 16:
        return False
    rims = Counter()
    inside_bright = 0
    for x, y, color in pts:
        u, v = (x - cx) / span, (y - top) / head
        if 0.49 < v < 0.90 and 0.01 < abs(u) < 0.34:
            if max(color) < 68:
                rims[y, u > 0] += 1
            elif min(color) > 175 or _distance(color, skin_rgb) < 35:
                inside_bright += 1
    y0, y1 = round(top + 0.49 * head), round(top + 0.90 * head)
    has_frame = any(
        min(rims[y, False], rims[y, True]) >= 0.14 * span
        and min(rims[y + 1, False], rims[y + 1, True]) >= 0.11 * span
        for y in range(y0, y1)
    )
    # Require bright skin/sclera inside the eye band so solid black sunglasses stay separate.
    return has_frame and inside_bright >= max(10, int(span * 0.45))


def _full_body_anatomy(pts, top, bottom, span, cx, head, hair, shade, skin_rgb):
    """Head-unit anatomical analyzer for full-body standing anime portraits (4.7+ heads tall)."""
    out = {}
    neck = top + head
    ratio = (bottom - top + 1) / max(1.0, head)
    # Normalized in REAL head units: u = (x - cx)/span, dy = (y - neck)/head
    hu = [((x - cx) / span, (y - neck) / head, c) for x, y, c in pts]

    def _non_skin(c):
        return not (skin_rgb and _distance(c, skin_rgb) <= 26 and _is_anime_skin(c, strict=True))

    # 1. Check twin-peaked cat/animal ears FIRST (compact ears above crown, NOT a tall witch hat reaching dy < -1.40!).
    hat_top_dy = min((dy for u, dy, _ in hu if abs(u) < 1.6), default=-1.0)
    ear_l = [(u, dy, c) for u, dy, c in hu if -0.82 < u < -0.20 and -1.35 < dy < -0.78]
    ear_r = [(u, dy, c) for u, dy, c in hu if 0.20 < u < 0.82 and -1.35 < dy < -0.78]
    ctr_top = min((dy for u, dy, _ in hu if abs(u) < 0.14 and dy > -1.45), default=-1.0)
    is_twin_peak = False
    if hat_top_dy >= -1.35 and len(ear_l) >= 8 and len(ear_r) >= 8:
        l_min = min(dy for _, dy, _ in ear_l)
        r_min = min(dy for _, dy, _ in ear_r)
        if ctr_top - max(l_min, r_min) >= 0.05:
            is_twin_peak = True
            ear_cols = [c for _, _, c in ear_l + ear_r if _distance(c, hair) > 42 and _non_skin(c)]
            if len(ear_cols) >= 6:
                et = _tone(ear_cols)
                if et and min(l_min, r_min) <= -0.94:
                    out["cat_ears"] = True
                    out["ear_color"] = _hex(et)

    # 2. Tall pointed witch hat / big headgear sitting strictly above `top` (dy < -0.92) with solid CENTER mass.
    above_hat = [(u, dy, c) for u, dy, c in hu if dy < -0.92 and abs(u) < 2.2]
    above_ctr = [c for u, dy, c in above_hat if abs(u) < 0.45 and max(c) > 22]
    if not is_twin_peak and len(above_hat) >= max(24, int(span * 0.9)) and len(above_ctr) >= max(14, int(span * 0.45)):
        ht = _tone(above_ctr)
        # Verify the hat either rises way above the head (witch hat dy < -1.36) or strongly contrasts with hair.
        if ht and (hat_top_dy < -1.36 or _distance(ht, hair) > 58):
            top_us = [u for u, dy, _ in above_hat if dy < -1.30]
            brim_us = [u for u, dy, c in hu if -1.15 <= dy <= -0.65 and abs(u) < 2.3 and _distance(c, ht) < 55]
            brim_w = (max(brim_us) - min(brim_us)) if len(brim_us) >= 6 else 0.0
            tip_w = (max(top_us) - min(top_us)) if len(top_us) >= 4 else brim_w
            out["hat_color"] = _hex(ht)
            out["cap_hat"] = True
            if brim_w >= 1.80 and len(top_us) >= 4 and tip_w < brim_w * 0.72:
                out["hat_style"] = "witch"
            band_c = [c for u, dy, c in above_hat if -1.45 < dy < -0.95 and abs(u) < 0.90
                      and _distance(c, ht) > 42 and _colourful(c, ht)]
            if len(band_c) >= 5:
                bt = _tone(band_c)
                if bt:
                    out["hat_band_color"] = _hex(bt)

    # Re-sample true hair framing the temples/shoulders below a tall witch hat brim!
    if out.get("hat_color"):
        ht_rgb = ImageColor.getrgb(out["hat_color"])
        if _distance(hair, ht_rgb) < 58:
            temple_h = [
                c for u, dy, c in hu
                if -0.45 < dy < 0.95 and 0.32 < abs(u) < 1.35
                and _distance(c, ht_rgb) > 55
                and _non_skin(c)
                and max(c) > 55
            ]
            if len(temple_h) >= 16:
                th = _tone(temple_h)
                if th and _distance(th, ht_rgb) > 55:
                    hair = th
                    shade = tuple(round(.65*c + .35*ink) for c, ink in zip(hair, (50, 31, 53)))
                    out["hair_color"] = _hex(hair)

    def _non_skin_hair(c):
        if not _non_skin(c):
            return False
        if _distance(c, hair) < 24:
            return False
        return True

    # 3. Upper torso (dy 0.30..1.55): separate outer sleeves/coat, inner shirt/apron, and wide sleeves.
    torso_all = [(u, dy, c) for u, dy, c in hu if 0.30 < dy < 1.55 and abs(u) < 1.55 and _non_skin_hair(c)]
    torso_ctr = [c for u, dy, c in torso_all if abs(u) < 0.34]
    torso_l = [c for u, dy, c in torso_all if -1.35 < u < -0.38]
    torso_r = [c for u, dy, c in torso_all if 0.38 < u < 1.35]
    outer_t = _tone(torso_l + torso_r) if len(torso_l) >= 12 and len(torso_r) >= 12 else None
    inner_t = _tone(torso_ctr) if len(torso_ctr) >= 12 else None
    main = _tone([c for u, dy, c in torso_all if abs(u) < 1.10])
    if outer_t and inner_t and _distance(outer_t, inner_t) >= 56:
        lt, rt = _tone(torso_l), _tone(torso_r)
        if lt and rt and _distance(lt, rt) <= 48:
            main = outer_t
            out["outfit_color"] = _hex(outer_t)
            out["outfit_inner"] = _hex(inner_t)
            out["open_jacket"] = True
    if not out.get("outfit_color") and main:
        out["outfit_color"] = _hex(main)
    if not main:
        return out

    # 4. Hair shape in REAL head units: twin-tails, twin-buns, long, bob, spiky/short.
    dark_on_dark = _luma(hair) < 75 and _luma(main) < 110

    def _is_hair_px(c):
        if not _non_skin(c):
            return False
        if out.get("hat_color") and _distance(c, ImageColor.getrgb(out["hat_color"])) < 42:
            return False
        if _distance(c, main) < (48 if dark_on_dark else 38):
            return False
        if dark_on_dark and c[2] > c[0] + 2 and main[2] > main[0] + 2:
            return False
        if inner_t and _distance(c, inner_t) < 30 and _distance(hair, inner_t) > 36:
            return False
        return _same_hair_family(c, hair, shade)

    # Check whether hair actually continues past the neck (0.05..0.50); if not, lower dark pixels are coat/clothing!
    neck_hair = sum(1 for u, dy, c in hu if 0.32 < abs(u) < 1.45 and 0.05 < dy < 0.50 and _is_hair_px(c))
    bun_l = sum(1 for u, dy, c in hu if -1.45 < u < -0.42 and -1.05 < dy < -0.20 and _is_hair_px(c))
    bun_r = sum(1 for u, dy, c in hu if 0.42 < u < 1.45 and -1.05 < dy < -0.20 and _is_hair_px(c))
    tail_l = [(u, dy) for u, dy, c in hu if -2.35 < u < -0.72 and 0.20 < dy < 2.40 and _is_hair_px(c)]
    tail_r = [(u, dy) for u, dy, c in hu if 0.72 < u < 2.35 and 0.20 < dy < 2.40 and _is_hair_px(c)]
    deep_hair = [dy for u, dy, c in hu if abs(u) < 1.45 and 0.90 < dy < 2.50 and _is_hair_px(c)]

    if (neck_hair >= max(10, int(span * 0.32)) and min(len(tail_l), len(tail_r)) >= max(18, int(span * 0.60))
            and not out.get("cap_hat")):
        outer_l = sum(1 for u, dy in tail_l if u < -1.02 and dy > 0.50)
        outer_r = sum(1 for u, dy in tail_r if u > 1.02 and dy > 0.50)
        if min(outer_l, outer_r) >= max(14, int(span * 0.45)):
            out["hair_style"] = "twin"
        else:
            out["hair_style"] = "long"
    elif min(bun_l, bun_r) >= max(12, int(span * 0.35)) and len(deep_hair) < max(12, int(span * 0.38)):
        out["hair_style"] = "buns"
    elif neck_hair >= max(10, int(span * 0.32)) and len(deep_hair) >= max(16, int(span * 0.52)):
        out["hair_style"] = "long"
    else:
        near_jaw = sum(1 for u, dy, c in hu if 0.35 < abs(u) < 0.95 and -0.18 < dy < 0.35 and _is_hair_px(c))
        if near_jaw >= max(14, int(span * 0.48)) and ratio < 7.2:
            out["hair_style"] = "bob"
        else:
            out["hair_style"] = "short"

    # Wide kimono/mage sleeves check (matching torso outer color extending far beyond ±1.20*span).
    wide_l = sum(1 for u, dy, c in hu if -2.1 < u < -1.18 and 0.55 < dy < 2.00 and _distance(c, main) < 55)
    wide_r = sum(1 for u, dy, c in hu if 1.18 < u < 2.1 and 0.55 < dy < 2.00 and _distance(c, main) < 55)
    if min(wide_l, wide_r) >= max(14, int(span * 0.45)):
        out["wide"] = True

    # 5. Neckwear / scarf / tie / collar bow (dy 0.05..1.10).
    neck_pts = [c for u, dy, c in hu if 0.05 < dy < 0.60 and abs(u) < 0.45
                and _non_skin_hair(c) and _distance(c, main) > 64]
    if len(neck_pts) >= max(10, int(span * 0.35)):
        nt = _tone(neck_pts)
        if nt and _distance(nt, main) > 68:
            if inner_t and _distance(nt, inner_t) < 42:
                tie_pts = [c for u, dy, c in hu if 0.15 < dy < 1.25 and abs(u) < 0.25
                           and _colourful(c, inner_t) and _distance(c, main) > 40]
                if len(tie_pts) >= 6:
                    tt = _tone(tie_pts)
                    if tt:
                        out["outfit_accent"] = _hex(tt)
                        out["neckwear"] = 1
            elif _colourful(nt, main) and max(nt) - min(nt) > 48:
                out["outfit_accent"] = _hex(nt)
                out["neckwear"] = 2
            elif not out.get("open_jacket") and _luma(nt) > _luma(main) + 38:
                out["scarf_color"] = _hex(nt)

    # 6. Waist belt (dy 1.25..1.95 for normal, 1.55..2.35 for tall 7.5H+ characters).
    b_lo, b_hi = (1.55, 2.35) if ratio >= 7.2 else (1.20, 1.85)
    belt_pts = [(u, dy, c) for u, dy, c in hu if b_lo < dy < b_hi and abs(u) < 0.85
                and _non_skin_hair(c) and _distance(c, main) > 44
                and (not inner_t or _distance(c, inner_t) > 44)]
    if len(belt_pts) >= 10:
        bys = sorted(dy for _, dy, _ in belt_pts)
        bxs = sorted(u for u, _, _ in belt_pts)
        if (bys[-1 - len(bys)//10] - bys[len(bys)//10]) <= 0.38 and (bxs[-1 - len(bxs)//10] - bxs[len(bxs)//10]) >= 0.48:
            bt = _tone([c for _, _, c in belt_pts])
            if bt and _distance(bt, main) > 44:
                out["belt_color"] = _hex(bt)

    # 7. Lower garment (skirt / dress / shorts / trench coat / trousers) — calibrated to real full-body dy!
    # Skirt/shorts band sits right below waist: dy 1.50..2.65 (NOT 2.8..3.8 which is bare thighs & white socks!).
    if ratio >= 7.2 and out.get("hair_style") in ("short", "fluffy"):
        # Tall slender coat / trouser silhouette (e.g. swordsman trench coat).
        coat_mid = sum(1 for u, dy, c in hu if 2.40 < dy < 4.50 and 0.20 < abs(u) < 1.35 and _non_skin(c) and _distance(c, main) < 46)
        if coat_mid >= max(28, int(span * 1.1)):
            out["trench_coat"] = True
            tr_pts = [c for u, dy, c in hu if 2.80 < dy < 5.50 and abs(u) < 0.65 and _non_skin(c) and _distance(c, main) > 22]
            if len(tr_pts) >= 14:
                tr = _tone(tr_pts)
                if tr:
                    out["legs_color"] = _hex(tr)
    else:
        hip_u = [u for u, dy, c in hu if 1.25 < dy < 1.65 and abs(u) < 1.35 and _non_skin(c)]
        sk_band = [(u, dy, c) for u, dy, c in hu if 1.55 < dy < 2.60 and abs(u) < 1.85 and _non_skin(c)]
        sk_hem = [(u, dy, c) for u, dy, c in hu if 1.95 < dy < 2.60 and abs(u) < 1.85 and _non_skin(c)]
        if len(hip_u) >= 10 and len(sk_band) >= 20:
            hip_w = max(0.4, sorted(hip_u)[-1 - len(hip_u)//15] - sorted(hip_u)[len(hip_u)//15])
            hem_us = sorted(u for u, _, _ in (sk_hem if len(sk_hem) >= 14 else sk_band))
            hem_w = hem_us[-1 - len(hem_us)//15] - hem_us[len(hem_us)//15]
            ctr_low = sum(1 for u, dy, _ in sk_band if abs(u) < 0.20 and 1.75 < dy < 2.45)
            side_low = sum(1 for u, dy, _ in sk_band if 0.22 < abs(u) < 0.75 and 1.75 < dy < 2.45)
            solid_lower = ctr_low >= max(10, side_low * 0.32)
            # Sample skirt color (allow matching red skirt even with red twin-tails: don't strip hair here!).
            outer_sk = [c for u, dy, c in sk_band if 0.30 < abs(u) < 1.15 and 1.70 < dy < 2.45]
            ctr_sk = [c for u, dy, c in sk_band if abs(u) < 0.30 and 1.70 < dy < 2.45]
            sk_tone = _tone(outer_sk if len(outer_sk) >= 16 else [c for _, _, c in sk_band])
            ctr_tone = _tone(ctr_sk) if len(ctr_sk) >= 14 else None
            if sk_tone:
                # Check knee/shin zone (2.85..3.85, excluding shaded skin legs & distant sneakers!).
                deep_same = sum(
                    1 for u, dy, c in hu
                    if 2.85 < dy < 3.85 and abs(u) < 1.35
                    and _non_skin(c) and not (skin_rgb and _distance(c, skin_rgb) <= 44 and _is_anime_skin(c, strict=False))
                    and _distance(c, sk_tone) < 42
                )
                long_hem = deep_same >= max(24, int(span * 0.9))
                flares = hem_w >= hip_w * 1.07
                if solid_lower and (flares or long_hem):
                    out["is_skirt"] = True
                    if long_hem:
                        out["long_hem"] = True
                    # Detect maid apron: outer skirt matches dark outer bodice, center is bright white apron!
                    if (ctr_tone and _distance(ctr_tone, sk_tone) > 85 and min(ctr_tone) > 190
                            and _distance(sk_tone, main) < 55):
                        out["outfit_style"] = "dress"
                        out["apron_color"] = _hex(ctr_tone)
                        out.pop("open_jacket", None)
                    elif _distance(sk_tone, main) < 52:
                        out["outfit_style"] = "dress"
                        out.pop("open_jacket", None)
                    else:
                        out["skirt_color"] = _hex(sk_tone)
                    # Stockings / legs below skirt hem (dy 3.2..4.6).
                    leg_pts = [c for u, dy, c in hu if 3.10 < dy < 4.65 and abs(u) < 0.75
                               and _distance(c, sk_tone) > 40]
                    if len(leg_pts) >= 14:
                        lt = _tone(leg_pts)
                        if lt:
                            out["legs_color"] = _hex(lt)
                else:
                    # Non-skirt bottoms (e.g. charcoal shorts right below a hoodie hem: dy 1.9..2.55).
                    shorts_pts = [c for u, dy, c in hu if 1.85 < dy < 2.65 and abs(u) < 0.85
                                  and _non_skin(c) and _distance(c, main) > 40]
                    if len(shorts_pts) >= 10:
                        st = _tone(shorts_pts)
                        if st:
                            out["legs_color"] = _hex(st)

    # 8. Shoes color from very bottom 9% of standing figure (excluding pure white socks).
    shoe_pts = [c for x, y, c in pts if y >= bottom - max(8, head * 0.55) and abs(x - cx) < span * 1.15
                and not (min(c) > 215)]
    if len(shoe_pts) >= 10:
        sh = _tone(shoe_pts)
        if sh:
            out["shoes_color"] = _hex(sh)

    # 9. Vivid trim/accent inside torso if not already found.
    if "outfit_accent" not in out:
        tr_c = [c for u, dy, c in torso_all if _colourful(c, main) and abs(u) < 1.0]
        if len(tr_c) >= 8:
            tt = _tone(tr_c)
            if tt:
                out["outfit_accent"] = _hex(tt)
    return out


def _measure_body_garment(body, hair, shade, main, skin_rgb):
    """Measure lower skirt/dress silhouette, separate skirt color, waist belt, and shoulder capelet."""
    out = {}
    # 1. Measure lower body (0.62..0.96). Keep center skirt color intact (don't strip warm brown skirts as hair!).
    lower_all = [
        (x, y, c) for x, y, c in body
        if 0.58 < y < 0.96 and abs(x) < 1.9
        and (not skin_rgb or _distance(c, skin_rgb) > 30)
    ]
    hip_pts = [(x, y) for x, y, _ in lower_all if 0.58 < y < 0.72 and abs(x) < 1.4]
    hem_pts = [(x, y) for x, y, _ in lower_all if 0.76 < y < 0.95 and abs(x) < 1.9]
    if len(hip_pts) >= 16 and len(hem_pts) >= 16:
        hpx = sorted(x for x, _ in hip_pts)
        hmx = sorted(x for x, _ in hem_pts)
        hip_span = max(0.3, hpx[-1 - len(hpx)//15] - hpx[len(hpx)//15])
        hem_span = hmx[-1 - len(hmx)//15] - hmx[len(hmx)//15]
        # Solid fabric across lower center (no split gap between trouser legs).
        lower_center = sum(1 for x, y, _ in lower_all if abs(x) < 0.20 and 0.68 < y < 0.92)
        lower_side = sum(1 for x, y, _ in lower_all if 0.20 <= abs(x) < 0.60 and 0.68 < y < 0.92)
        solid_skirt = lower_center >= max(14, lower_side * 0.38)
        # Sample core lower garment color strictly near center (0.66..0.94, |x|<0.65) to avoid side sashes/hair.
        core_low = [c for x, y, c in lower_all if 0.66 < y < 0.94 and abs(x) < 0.65]
        low_tone = _tone(core_low) if len(core_low) >= 16 else None
        if low_tone:
            out["legs_color"] = _hex(low_tone)
            # True skirt/dress: solid center AND flares wider from hip to hem (straight pants stay ~1.0).
            flares = hem_span >= hip_span * 1.05
            same_as_top = _distance(low_tone, main) < 52
            if solid_skirt and flares:
                out["is_skirt"] = True
                out["flare_ratio"] = min(1.8, hem_span / hip_span)
                if same_as_top:
                    out["outfit_style"] = "dress"
                else:
                    out["skirt_color"] = _hex(low_tone)

    # 2. Check upper shoulder capelet / bolero (must span BOTH left & right shoulders symmetrically
    #    and contrast strongly with both main torso AND hair/hair-shadow).
    def _cape_side(lo, hi):
        pts_s = [c for x, y, c in body if 0.02 < y < 0.26 and lo < x < hi
                 and (not skin_rgb or _distance(c, skin_rgb) > 32)
                 and not _same_hair_family(c, hair, shade)]
        hits = [c for c in pts_s if _distance(c, main) > 84 and max(c) > 32]
        return pts_s, hits

    l_all, l_hits = _cape_side(-1.15, -0.20)
    r_all, r_hits = _cape_side(0.20, 1.15)
    if (len(l_all) >= 12 and len(r_all) >= 12
            and len(l_hits) >= max(10, len(l_all) * 0.42)
            and len(r_hits) >= max(10, len(r_all) * 0.42)):
        lt, rt = _tone(l_hits), _tone(r_hits)
        if lt and rt and _distance(lt, rt) <= 52:
            cap_tone = _tone(l_hits + r_hits)
            if cap_tone and _distance(cap_tone, main) > 84 and not _same_hair_family(cap_tone, hair, shade):
                out["cape_color"] = _hex(cap_tone)

    # 3. Check horizontal waist belt / sash band (y in 0.34..0.60 contrasting with main).
    waist_band = [
        (x, y, c) for x, y, c in body
        if 0.34 < y < 0.60 and abs(x) < 0.85
        and (not skin_rgb or _distance(c, skin_rgb) > 32)
        and _distance(c, main) > 54
        and _colourful(c, main)
    ]
    if len(waist_band) >= 12:
        wby = sorted(y for _, y, _ in waist_band)
        wbx = sorted(x for x, _, _ in waist_band)
        if (wby[-1 - len(wby)//10] - wby[len(wby)//10]) <= 0.16 and (wbx[-1 - len(wbx)//10] - wbx[len(wbx)//10]) >= 0.45:
            bt = _tone([c for _, _, c in waist_band])
            if bt:
                out["belt_color"] = _hex(bt)
    return out


def _hair_shape(body, hair, main, span, height, head, body_height, cloth_size, skin_rgb=None):
    # Check both shoulders before treating a broad crown as a pair of tails.
    # A single lock, cape or raised arm is not enough evidence.
    if _distance(hair, main) <= 32:
        return None
    shade = tuple(round(.65*c + .35*ink) for c, ink in zip(hair, (50, 31, 53)))
    locks = [(x, y) for x, y, c in body if .32 < abs(x) < 1.75 and .02 < y < .68
             and _distance(c, main) > 36
             and (not skin_rgb or _distance(c, skin_rgb) > 26)
             and _same_hair_family(c, hair, shade)]
    # Large heads in chibi art include the tails in the initial width estimate.
    # With longer proportions look for two locks beyond the width of the face.
    limit = .38 if span > .56*height else .8
    shoulder_area = span*body_height*.22
    tails = [sum(sign*x > limit and y < .26 for x, y in locks) for sign in (-1, 1)]
    if min(tails) > max(5, .08*shoulder_area, .5*max(tails)):
        return "twin"
    # Detect long hair flowing down past the shoulders/chest on either or both sides.
    deep_locks = [y for x, y in locks if abs(x) < 1.55 and y >= .16]
    if len(deep_locks) >= max(18, int(span * 0.55)):
        ys = sorted(deep_locks)
        if ys[-1 - len(ys)//10] >= .26:
            return "long"
    if head < .43*height and sum(abs(x) < .85 and y > .34 for x, y in locks) < .04*cloth_size:
        return "bob"
    return None


def _silhouette(pts, cx, top, span, head, height, hair, cloth):
    """Measure the crown, eye line and neck in head units, independent of arm pose."""
    if head > .38*height or span < 16:
        return {}
    outline, widths, front, lenses = {}, Counter(), Counter(), Counter()
    for x, y, color in pts:
        u, v = (x-cx)/span, (y-top)/head
        if 0 <= v < .46 and abs(u) < .47:
            outline.setdefault(x, y)
        if .48 < v < .96 and .01 < abs(u) < .31 and max(color) < 65:
            lenses[y, u > 0] += 1
        if .9 < v < 1.65 and abs(u) < .70:
            widths[y] += 1
            if abs(u) < .3 and _distance(color, cloth) < 46:
                front[y] += 1
    def band(low, high):
        return range(round(top+low*head), round(top+high*head))

    result = {}
    # A narrow neck separates cropped cuts from locks falling to either side.
    neck = band(.98, 1.23)
    cropped = sum(widths[y] < .85*span for y in neck) >= len(neck)*.55
    if cropped and head <= .23*height:
        result["stature"] = "tall"
    if cropped:
        # Measure the vertical excursions beyond a single smooth arc.
        arc = [outline[x] for x in sorted(outline)]
        if len(arc) > .8*span:
            excess = sum(abs(a-b) for a, b in zip(arc, arc[1:])) - (arc[0]+arc[-1]-2*min(arc))
            result["hair_style"] = "fluffy" if excess > .23*span else "short"
    # A solid, raised collar starts between the jaw and shoulder line. Require
    # a colour break under the face so skin or long hair cannot fill the band.
    collar = band(1.23, 1.52)
    solid_neck = sum(front[y] >= .40*span and widths[y] <= 1.17*span for y in collar)
    high_front = sum(front[y] >= .50*span for y in band(1.26, 1.40))
    if ((cropped or _distance(hair, cloth) > 36) and sum(front[y] for y in band(.96, 1.13)) < .025*head*span
            and (solid_neck >= .24*len(collar) or high_front >= .08*head)):
        result["collar"] = True
    # Descriptions can mention glasses even in poses where they are removed.
    if any(min(lenses[y, False], lenses[y, True]) >= .14*span and
           min(lenses[y+1, False], lenses[y+1, True]) >= .11*span for y in band(.49, .95)):
        result["dark_lenses"] = True
    return result


def _panels(body, hair, *, cropped=False):
    """Separate the centre panel from two matching sleeves, even without pack notes."""
    torso, left, right = [], [], []
    low, high = (.62, 1.18) if cropped else (.77, 1.92)
    for x, y, color in body:
        if not cropped and (not .10 < y < .64 or _distance(color, hair) < 30):
            continue
        r, g, b = color
        if r > 184 and r > g > b > 105 and r-b > 26:
            continue
        if abs(x) < .35:
            torso.append(color)
        elif low < abs(x) < high:
            (left if x < 0 else right).append(color)
    if len(torso) < 32 or min(len(left), len(right)) < max(14, .17*len(torso)):
        return {}
    inner, first, second = _tone(torso), _tone(left), _tone(right)
    if _distance(first, second) > 48 or min(_distance(first, inner), _distance(second, inner)) < 54:
        return {}
    outer = _tone(left+right)
    # Long strands running beside both shoulders can look like separate sleeves.
    shade = tuple(round(.65*c + .35*ink) for c, ink in zip(hair, (50, 31, 53)))
    if not cropped and min(_distance(outer, hair), _distance(outer, shade)) < 36:
        return {}
    result = dict(outfit_inner=_hex(inner), sleeve_color=_hex(outer))
    edges = [c for c in left+right if min(c) > 186 and min(c)-max(outer) > 90]
    if len(edges) > .025*(len(left)+len(right)):
        result["edge_color"] = _hex(_tone(edges))
    return result


def _is_anime_skin(c, *, strict=True):
    r, g, b = c
    if strict:
        # Fair ivory to warm peach anime skin; rejects dark brown wood and neutral white cloth.
        if r < 180 or g < 138 or b < 105 or not (r >= g >= b):
            return False
        return 12 <= (r - b) <= 88 and (r - g) <= 56 and (g - b) <= (r - g) + 24
    return r > 135 and r > g + 7 and g >= b and (r - b) > 14


def _is_pale_skin(c):
    """Stricter face-skin detector separating ivory/peach skin from white cloth and golden hair."""
    r, g, b = c
    if r < 195 or g < 155 or b < 125 or not (r >= g >= b):
        return False
    return 14 <= (r - b) <= 72 and (r - g) <= 44 and (g - b) <= (r - g) + 18


def _body_axis(pts, iw, top, bottom):
    """Find the torso/legs vertical axis so off-axis weapons/staves cannot hijack the head."""
    height = bottom - top + 1
    y0, y1 = top + 0.38 * height, top + 0.92 * height
    cols = Counter(x for x, y, _ in pts if y0 <= y <= y1)
    if not cols:
        return iw / 2.0
    win = max(6, round(0.16 * height))
    xs = range(min(cols), max(cols) + 1)
    return float(max(xs, key=lambda cx: sum(cols[x] for x in range(cx - win, cx + win + 1))))


def _locate_face_box(pts, w, h, top, bottom, body_cx):
    """Locate the actual anime face skin cluster in the upper half of the portrait."""
    height = bottom - top + 1
    y_lim = min(h - 1, top + int(0.52 * height))
    skin_grid = [[False] * w for _ in range(h)]
    occ_grid = [[False] * w for _ in range(h)]
    for x, y, c in pts:
        occ_grid[y][x] = True
        if top <= y <= y_lim and _is_pale_skin(c):
            skin_grid[y][x] = True

    seen = [[False] * w for _ in range(h)]
    best = None
    best_score = -1e9
    for y in range(top, y_lim + 1):
        for x in range(w):
            if not skin_grid[y][x] or seen[y][x]:
                continue
            q = [(x, y)]
            seen[y][x] = True
            qi = 0
            while qi < len(q):
                cx0, cy0 = q[qi]
                qi += 1
                for nx, ny in ((cx0+1, cy0), (cx0-1, cy0), (cx0, cy0+1), (cx0, cy0-1)):
                    if 0 <= nx < w and top <= ny <= y_lim and skin_grid[ny][nx] and not seen[ny][nx]:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            area = len(q)
            if area < 18:
                continue
            xs = [p[0] for p in q]
            ys = [p[1] for p in q]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            if bw < 6 or bh < 5 or bw > 0.46 * height or bh > 0.42 * height:
                continue
            fcx, fcy = sum(xs) / area, sum(ys) / area
            fill = area / max(1, bw * bh)
            if fill < 0.35:
                continue
            dx_pen = abs(fcx - body_cx) / max(1, height)
            if dx_pen > 0.28:
                continue
            above = sum(
                1 for yy in range(max(top, y0 - max(6, bh)), y0)
                for xx in range(max(0, x0), min(w, x1 + 1))
                if occ_grid[yy][xx]
            )
            below = sum(
                1 for yy in range(y1 + 1, min(bottom + 1, y1 + max(15, bh * 3)))
                for xx in range(max(0, int(fcx - bw)), min(w, int(fcx + bw)))
                if occ_grid[yy][xx]
            )
            if above < bw * 2 or below < bw * 4:
                continue
            rel_y = (fcy - top) / height
            score = area * fill * (1.4 - rel_y * 1.8) * (1.2 - dx_pen * 2.5)
            if score > best_score:
                best_score = score
                # Trim exposed neck skin below the jaw so chin sits cleanly at the lower face.
                chin = min(y1, y0 + round(bw * 1.05))
                best = (fcx, x0, x1, y0, chin, bw, max(5, chin - y0 + 1))
    return best


def portrait_points(image):
    """Use the same head axis to measure colours and the sides of the haircut."""
    im = image.copy()
    im.thumbnail((216, 240))
    w, h = im.size
    pixels = im.load()
    pts = [(x, y, pixels[x, y][:3]) for y in range(h) for x in range(w) if pixels[x, y][3] >= 155]
    if len(pts) < 80:
        return None
    occupancy = Counter(y for _, y, _ in pts)
    dense = [y for y, count in occupancy.items() if count >= max(3, w*.04)]
    if not dense:
        return None
    top, bottom = min(dense), max(dense)
    height = bottom-top+1
    crown = sorted(x for x, y, _ in pts if top <= y < top+.19*height)
    if len(crown) < 12:
        return None
    lo, hi = crown[len(crown)//25], crown[-1-len(crown)//25]
    span = max(4, hi-lo+1)
    cx = (lo+hi)/2
    head = min(.51*height, max(.17*height, span*1.04))

    body_cx = _body_axis(pts, w, top, bottom)
    fb = _locate_face_box(pts, w, h, top, bottom, body_cx)
    if fb:
        fcx, fx0, fx1, fy0, chin, fw, fh = fb
        # Scan upward directly over the face to find the true crown/hat top (ignoring off-axis staves).
        head_ys = [y for x, y, _ in pts if abs(x - fcx) <= max(6, fw * 0.72) and y <= fy0]
        real_top = min(head_ys) if head_ys else top
        # If a tall witch hat or headgear rises far above the forehead, keep head_top near the real crown.
        tall_hat = (fy0 - real_top) > fw * 1.15
        head_top = max(real_top, fy0 - round(fw * 0.72)) if tall_hat else real_top
        rem_h = bottom - head_top + 1
        real_head = min(0.51 * rem_h, max(0.11 * rem_h, (chin - head_top + 1) * 1.06))
        # Use face-anchored head width on non-chibi portraits (>= 3.2 heads tall) so wide witch hats,
        # twintails or buns never inflate span/head, while leaving tiny chibi sprites untouched.
        off_axis = abs(cx - body_cx) > 0.18 * height
        inflated = span > fw * 1.95 or head > real_head * 1.32
        if (off_axis or inflated or tall_hat) and rem_h / max(1.0, real_head) >= 3.2:
            local_crown = sorted(
                x for x, y, _ in pts
                if head_top <= y < chin and abs(x - fcx) <= max(8, fw * 1.05)
            )
            if len(local_crown) >= 12:
                llo, lhi = local_crown[len(local_crown)//20], local_crown[-1 - len(local_crown)//20]
                span = max(8, min(lhi - llo + 1, round(fw * 1.65)))
            else:
                span = max(8, round(fw * 1.40))
            top, cx, head = head_top, fcx, real_head
    elif abs(cx - body_cx) > 0.18 * height:
        band_half = max(10, round(0.24 * height))
        col_occ = Counter(y for x, y, _ in pts if abs(x - body_cx) <= band_half)
        col_dense = [y for y, c in col_occ.items() if c >= max(4, round(0.08 * height))]
        if col_dense:
            head_top = min(col_dense)
            rem_h = bottom - head_top + 1
            if rem_h >= 24:
                local_crown = sorted(
                    x for x, y, _ in pts
                    if head_top <= y < head_top + 0.19 * rem_h and abs(x - body_cx) <= band_half
                )
                if len(local_crown) >= 12:
                    llo, lhi = local_crown[len(local_crown)//25], local_crown[-1 - len(local_crown)//25]
                    top = head_top
                    span = max(4, lhi - llo + 1)
                    cx = (llo + lhi) / 2
                    head = min(0.51 * rem_h, max(0.17 * rem_h, span * 1.04))
    return pts, top, bottom, span, cx, head


def study(image):
    """Estimate the head before sampling. The whole art box can include arms and fabric."""
    region = portrait_points(image)
    if not region:
        return {}
    pts, top, bottom, span, cx, head = region
    height = bottom-top+1
    neck = top+head
    # Use relative portrait coordinates without stretching the original image.
    face = [((x-cx)/span, (y-top)/head, c) for x, y, c in pts if top <= y < neck]
    hair = _tone([c for x, y, c in face if .06 < y < .46 and abs(x) < .37])
    if not hair:
        return {}
    result = {"hair_color": _hex(hair)}
    cheeks = [c for x, y, c in face if abs(x) < .29 and .56 < y < .96 and _is_anime_skin(c, strict=True)]
    if len(cheeks) < max(6, len(face)*.015):
        cheeks = [c for x, y, c in face if abs(x) < .27 and .63 < y < .96 and _is_anime_skin(c, strict=False)]
    skin_rgb = None
    if len(cheeks) >= max(6, len(face)*.015):
        skin_rgb = _tone(cheeks)
        result["skin"] = _hex(skin_rgb)

    # Detect a contrasting cap/beret occupying the upper crown above visible hair at the bangs/temples.
    upper_crown = [c for x, y, c in face if .04 < y < .36 and abs(x) < .40]
    upper_tone = _tone(upper_crown)
    if upper_tone and skin_rgb:
        # Look for bangs/side-locks framing the face right below the cap band (excluding collar below .74).
        temple_candidates = [
            c for x, y, c in face
            if .32 < y < .74 and (.20 < abs(x) < 1.25 or (.32 < y < .58 and abs(x) < .45))
            and _distance(c, upper_tone) > 64
            and _distance(c, skin_rgb) > 20
            and max(c) > 65
        ]
        temple_hair = _tone(temple_candidates) if len(temple_candidates) >= max(10, len(face) * .04) else None
        if temple_hair and _distance(temple_hair, upper_tone) > 68:
            # Guard against two-tone cel-shaded hair (bright warm crown over darker warm shadow):
            # a real hat either crosses the warm/cool axis or is distinctly darker than the bangs below,
            # AND does not continue onto the forehead bangs directly above the eyes!
            cross_hue = (upper_tone[0] - upper_tone[2]) * (temple_hair[0] - temple_hair[2]) < -350
            darker_hat = (_luma(upper_tone) + 32 < _luma(temple_hair)
                          and _luma(temple_hair) > 145
                          and _distance(temple_hair, skin_rgb) > 48)
            mid_same = sum(1 for x, y, c in face if .42 < y < .74 and abs(x) < .65 and _distance(c, upper_tone) < 42)
            bangs_same = sum(1 for x, y, c in face if .36 < y < .56 and abs(x) < .30 and _distance(c, upper_tone) < 42)
            bangs_hair = sum(1 for x, y, c in face if .36 < y < .56 and abs(x) < .30 and _distance(c, temple_hair) < 52)
            upper_same = sum(1 for c in upper_crown if _distance(c, upper_tone) < 42)
            if ((cross_hue or darker_hat) and upper_same >= 12
                    and mid_same < upper_same * 0.25 and bangs_same <= bangs_hair):
                result["hat_color"] = _hex(upper_tone)
                result["cap_hat"] = True
                hair = temple_hair
                result["hair_color"] = _hex(hair)

    shade = tuple(round(.65*c + .35*ink) for c, ink in zip(hair, (50, 31, 53)))
    headband = None if result.get("cap_hat") else _detect_headband(face, hair, shade, skin_rgb)
    if headband:
        result["headband_color"] = headband
    if _detect_glasses(pts, cx, top, span, head, skin_rgb):
        result["eyeglasses"] = True

    sides = [(x, c) for x, y, c in face if .30 <= abs(x) <= .74 and y < .60 and _colourful(c, hair)
             and not _same_hair_family(c, hair, shade)
             and not (_luma(c) < 102 and _luma(hair) > 135 and (hair[0] - hair[2]) * (c[0] - c[2]) >= 0)
             and not (c[0] > 205 and c[0] > c[1] > c[2] > 115)
             and (not result.get("cap_hat") or _distance(c, upper_tone) > 48)
             and (not headband or _distance(c, ImageColor.getrgb(headband)) > 48)]
    # On light hair an orange shadow on one side can compete with a blue
    # ribbon on the other. Prefer the cluster that crosses the warm/cool axis.
    opposite = [(x, c) for x, c in sides if (c[0]-c[2])*(hair[0]-hair[2]) < -600]
    if len(opposite) >= max(4, len(face)*.005):
        sides = opposite
    right = sum(x > 0 for x, _ in sides)
    if len(sides) >= max(4, len(face)*.005) and max(right, len(sides)-right) >= .8*len(sides):
        result.update(accessory_color=_hex(_tone([c for _, c in sides])),
                      side="right" if right*2 > len(sides) else "left")
    irises = [c for x, y, c in face if .45 <= y <= .76 and abs(x) < .34
              and _distance(c, hair) > 38 and not _same_hair_family(c, hair, shade)
              and max(c) > 48 and max(c)-min(c) > 28 and min(c) < max(c)*.72
              and (not skin_rgb or _distance(c, skin_rgb) > 45)]
    if 2 <= len(irises) < len(face)*.09:
        result["eye_color"] = _hex(_tone(irises))

    # For full-body standing anime portraits (4.7+ heads tall with multi-tone illustration shading),
    # use head-unit anatomy so torso, waist, skirt/shorts, twin-tails/buns, witch hats and shoes align accurately.
    if height / max(1.0, head) >= 4.7 and skin_rgb and len({c for _, _, c in pts[::7]}) > 24:
        fb = _full_body_anatomy(pts, top, bottom, span, cx, head, hair, shade, skin_rgb)
        if fb.get("outfit_color"):
            result.update(fb)
            if fb.get("cap_hat"):
                result.pop("headband_color", None)
            if fb.get("hair_style") in ("short", "bob", None) and not fb.get("cat_ears"):
                sil = _silhouette(pts, cx, top, span, head, height, hair, ImageColor.getrgb(fb["outfit_color"]))
                if sil.get("hair_style") == "fluffy" and fb.get("hair_style") == "short":
                    result["hair_style"] = "fluffy"
                if sil.get("collar") and fb.get("outfit_style") != "dress" and not fb.get("apron_color"):
                    result["collar"] = True
                if sil.get("stature") and fb.get("outfit_style") != "dress":
                    result["stature"] = sil["stature"]
            if height / max(1.0, head) >= 7.6 and result.get("hair_style") in ("short", "fluffy"):
                result["stature"] = "tall"
            return result

    body = [((x-cx)/span, (y-neck)/max(1, bottom-neck), c)
            for x, y, c in pts if neck <= y <= bottom]
    cloth = [c for x, y, c in body if .1 < y < .63 and abs(x) < .94
             and _distance(c, hair) > 24
             and not (skin_rgb and _distance(c, skin_rgb) <= 28 and _is_anime_skin(c, strict=True))]
    fabric = [c for c in cloth if max(c) > 70]
    if len(fabric) > .55*len(cloth):
        cloth = fabric
    # A dark jacket and dark hair can leave only a few accent pixels after
    # colour exclusion. Fall back to the centre of the chest in that case.
    if len(cloth) < .07*span*(bottom-neck):
        cloth = [c for x, y, c in body if .14 < y < .57 and abs(x) < .35
                 and not (skin_rgb and _distance(c, skin_rgb) <= 24 and _is_anime_skin(c, strict=True))]
    if not cloth:
        cloth = [c for x, y, c in body if .14 < y < .57 and abs(x) < .35]
    main = _tone(cloth)
    if not main:
        return result
    result["outfit_color"] = _hex(main)
    panels = _panels(body, hair)
    if not panels:
        # Also detect slender open cardigans/blazers where outer coat sits at 0.36..1.10 of head width.
        inner_c = [c for x, y, c in body if 0.08 < y < 0.48 and abs(x) < 0.24
                   and (not skin_rgb or _distance(c, skin_rgb) > 28) and _distance(c, hair) > 28]
        outer_l = [c for x, y, c in body if 0.12 < y < 0.56 and -1.05 < x < -0.36
                   and (not skin_rgb or _distance(c, skin_rgb) > 28) and _distance(c, hair) > 28]
        outer_r = [c for x, y, c in body if 0.12 < y < 0.56 and 0.36 < x < 1.05
                   and (not skin_rgb or _distance(c, skin_rgb) > 28) and _distance(c, hair) > 28]
        if len(inner_c) >= 16 and len(outer_l) >= 14 and len(outer_r) >= 14:
            it, ol, or_ = _tone(inner_c), _tone(outer_l), _tone(outer_r)
            if it and ol and or_ and _distance(ol, or_) <= 44 and _distance(it, ol) >= 48 and _distance(it, or_) >= 48:
                ot = _tone(outer_l + outer_r)
                if ot and _distance(ot, main) <= 50:
                    panels = {"outfit_inner": _hex(it), "open_jacket": True}
    result.update(panels)
    garment = _measure_body_garment(body, hair, shade, main, skin_rgb)
    if garment.get("outfit_style") == "dress" and result.get("open_jacket"):
        result.pop("open_jacket", None)
        result.pop("outfit_inner", None)
    for k, v in garment.items():
        if k not in result:
            result[k] = v
    trim = [c for x, y, c in body if y < .74 and abs(x) < .85 and (_distance(c, hair) > 48 or abs(x) < .22)
            and _colourful(c, main) and not (c[0] > 205 and c[0] > c[1] > c[2] > 105)]
    if len(trim) >= max(5, len(cloth)*.022):
        vivid = [c for c in trim if min(c) < max(c)*.42]
        result["outfit_accent"] = _hex(_tone(vivid if len(vivid) > .22*len(trim) else trim))
    elif garment.get("belt_color"):
        result["outfit_accent"] = garment["belt_color"]
    # Normal shoulders and straight arms can already span two head widths.
    # Require matching fabric well outside *both* shoulders for wide sleeves.
    sleeves = [x for x, y, c in body if .08 < y < .72 and 1.28 < abs(x) < 2.3 and _distance(c, main) < 55]
    if min(sum(x*sign > 0 for x in sleeves) for sign in (-1, 1)) > max(7, .035*len(cloth)):
        result["wide"] = True
    shape = _hair_shape(body, hair, main, span, height, head, bottom-neck, len(cloth), skin_rgb=skin_rgb)
    if not shape and result.get("cap_hat"):
        # Check for long flowing hair extending outward/downward below a hat/beret.
        long_strands = sum(
            1 for x, y, c in body
            if .35 < abs(x) < 1.9 and -.05 <= y < .45
            and _distance(c, main) > 34
            and _same_hair_family(c, hair, shade)
        )
        if long_strands >= max(14, int(span * 0.45)):
            shape = "long"
    if shape:
        result["hair_style"] = shape
    if shape not in ("twin", "long"):
        result.update(_silhouette(pts, cx, top, span, head, height, hair, main))
    if (result.get("hair_style") in ("short", "fluffy") and "sleeve_color" not in result
            and ("skin" not in result or _distance(main, ImageColor.getrgb(result["skin"])) > 35)):
        # An exposed neck rules out long locks here. A coat can be the same
        # colour as the hair, especially when worn over a contrasting shirt.
        shoulders = [(x, y, c) for x, y, c in body if .78*head < y*(bottom-neck) < 1.9*head]
        panels = _panels(shoulders, hair, cropped=True)
        if panels:
            result.update(panels, open_jacket=True)
    return result


def apply_local(base, observations, description, active):
    details = {}
    hints = sprite_traits.style_hints(description) if COSTUME in active else {}
    separated = "sleeve_color" in observations or ("outfit_inner" in observations and
                 hints.get("outfit_style") in ("jacket", "hoodie"))
    if PALETTE in active:
        # Unseen pieces used to inherit saturated colours from the name-based
        # avatar preset. Keep missing colours in the same family as the fabric.
        outer = observations.get("sleeve_color", observations.get("outfit_color", base["outfit_color"]))
        fabric = ImageColor.getrgb(outer)
        neutral = _hex(tuple((c+3*ink)//4 for c, ink in zip(fabric, (35, 32, 46))))
        edge = _hex(tuple((c*3+v)//4 for c, v in zip(fabric, (50, 45, 62) if sum(fabric)>415 else (225,226,234))))
        base.update(outfit_accent=observations.get("edge_color", edge), legs_color=neutral,
                    shoes_color=neutral, outfit_inner=outer, accessory_color=edge)
        for key in ("hair_color", "skin", "eye_color", "outfit_color", "outfit_accent", "accessory_color",
                    "outfit_inner", "legs_color", "shoes_color"):
            if key in observations:
                base[key] = observations[key]
        base["outfit_color"] = outer
        if "outfit_inner" in observations and "edge_color" in observations:
            base["outfit_accent"] = observations["edge_color"]
        details["gear_colors"] = {
            key: observations[key]
            for key in (
                "hat_color", "hat_band_color", "goggle_color", "bag_color",
                "cape_color", "skirt_color", "belt_color", "headband_color",
                "scarf_color", "apron_color", "ear_color",
            )
            if key in observations
        }
        for flag in ("hat_style", "long_hem", "trench_coat", "neckwear", "cat_ears"):
            if observations.get(flag):
                details["gear_colors"][flag] = observations[flag]
        if observations.get("cap_hat"):
            details["cap_hat"] = True
    if COSTUME in active:
        details.update(sprite_traits.layers(description))
        for key in ("hair_style", "stature"):
            if key in observations:
                details[key] = observations[key]
        if observations.get("outfit_style") == "dress" and "outfit_style" not in hints:
            details["outfit_style"] = "dress"
        if observations.get("cat_ears") and not details.get("ornament") and base["accessory"] == "none":
            details["ornament"] = "ears"
        if observations.get("headband_color") and base["accessory"] == "none" and not observations.get("side") and not details.get("ornament"):
            details["ornament"] = "headband"
            base["accessory_color"] = observations["headband_color"]
        if observations.get("eyeglasses"):
            if not details.get("ornament") and base["accessory"] == "none":
                details["ornament"] = "glasses"
            else:
                details.setdefault("gear_colors", {})["glasses_frame"] = "#383244"
        if observations.get("side") and base["accessory"] == "none" and "发夹" not in description:
            details["ornament"] = "ribbon"
        if re.search("侧绸带|发带结|缎带发饰|丝带发饰|发饰", description) and "发夹" not in description:
            details["ornament"] = "ribbon"
        details.update(hints)
        if observations.get("dark_lenses") and re.search(r"墨镜|太阳镜|sunglasses|dark glasses", description, re.I):
            details["ornament"] = "shades"
            if details.get("gear_colors"):
                details["gear_colors"].pop("glasses_frame", None)
        wide_note = re.search(r"宽(?:大)?长?袖|广袖|喇叭袖|振袖|wide sleeves|bell sleeves", description, re.I)
        wide = wide_note or observations.get("wide")
        collar = observations.get("collar") or re.search(r"高领|立领|高襟|high[- ]collar|turtleneck", description, re.I)
        if re.search("披肩(?!发|长发|短发)|披风|斗篷", description):
            details["costume"] = "cape"
        elif (observations.get("open_jacket") and not wide and "outfit_style" not in hints
              and observations.get("outfit_style") != "dress" and not observations.get("is_skirt")):
            details["outfit_style"] = "jacket"
        elif (collar and not wide_note and not separated and
              hints.get("outfit_style") not in ("hoodie", "dress")):
            details["costume"] = "highcollar"
        elif (wide and (separated or hints.get("outfit_style") in ("hoodie", "jacket"))) or (
                separated and "sleeve_color" in observations and hints.get("outfit_style") != "dress"):
            details["costume"] = "layered"
        elif wide and (wide_note or hints.get("outfit_style") == "dress" or details.get("stature") != "tall"):
            details["costume"] = "wide"
        elif hints.get("outfit_style") == "dress" and re.search(r"长裙|连衣裙|\bdress\b|gown", description, re.I):
            details["costume"] = "gown"
    if (COSTUME in active or TURN in active) and observations.get("side"):
        details["side"] = observations["side"]
    return details


def lock_palette(frame, palette):
    """Snap small colour drift to the chosen front. Keep genuinely new rear details."""
    rgb = [ImageColor.getrgb(c) for c in palette.values()]
    table = {}
    for _, color in frame.getcolors(maxcolors=frame.width*frame.height):
        if not color[3]:
            continue
        closest = min(rgb, key=lambda swatch: _distance(swatch, color))
        if _distance(closest, color) <= 26:
            table[color] = (*closest, color[3])
    pixels = frame.load()
    for y in range(frame.height):
        for x in range(frame.width):
            color = pixels[x, y]
            pixels[x, y] = table.get(color, color)
