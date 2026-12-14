"""Sample a portrait on the map grid without reconstructing it from named parts."""
from __future__ import annotations

from PIL import Image


def _clear_specks(mask):
    """Discard tiny detached pieces before fitting the full silhouette to 32 columns."""
    w, h = mask.size
    pixels = mask.load()
    seen = bytearray(w*h)
    groups = []
    for y in range(h):
        for x in range(w):
            if not pixels[x, y] or seen[y*w+x]:
                continue
            seen[y*w+x] = 1
            group = [(x, y)]
            for u, v in group:
                for a, b in ((u+1,v), (u-1,v), (u,v-1), (u,v+1)):
                    if 0 <= a < w and 0 <= b < h and pixels[a, b] and not seen[b*w+a]:
                        seen[b*w+a] = 1
                        group.append((a, b))
            groups.append(group)
    cutoff = .028*max(map(len, groups), default=0)
    for group in groups:
        if len(group) < cutoff:
            for point in group:
                pixels[point] = 0


def _cutout(image):
    image = image.copy()
    image.thumbnail((384, 480), Image.Resampling.LANCZOS)
    alpha = image.getchannel("A")
    mask = alpha.point(lambda a: 255 if a >= 128 else 0)
    _clear_specks(mask)
    box = mask.getbbox()
    if not box or min(box[2]-box[0], box[3]-box[1]) < 8:
        raise ValueError("没有找到清晰的人物，请换一张透明背景的立绘。")
    mask = mask.crop(box)
    if mask.histogram()[0] < .015*mask.width*mask.height:
        raise ValueError("无法分离人物和背景。请使用透明背景立绘，或切换到高还原生成。")
    art = image.crop(box)
    art.putalpha(mask)
    return art, mask


def _head(mask):
    """Find a narrow neck below the upper mass. Wide props lower confidence."""
    w, h = mask.size
    spans = []
    for y in range(round(h*.55)):
        box = mask.crop((0, y, w, y+1)).getbbox()
        spans.append((box[0], box[2]) if box else (0, 0))
    crown = [(r-l, l, r) for l, r in spans[round(h*.06):round(h*.19)] if r > l]
    if not crown:
        return w/2, .33*h, False
    span, left, right = sorted(crown)[len(crown)//2]
    center = (left+right)/2
    if not .10*h < span < .43*h:
        return w/2, .33*h, False
    start = round(max(.15*h, span*.88))
    end = min(len(spans), round(1.5*span)+1)
    if start >= end:
        return w/2, .33*h, False
    neck = min(range(start, end), key=lambda y: spans[y][1]-spans[y][0]+abs(y-span*1.12)*.5)
    return center, neck, True


def _project(image, mask, amount):
    """Scale rows around the crown's axis, tapering smoothly into the body."""
    w, h = image.size
    cx, neck, found = _head(mask)
    boost = amount*min(1.1, max(0, h*.46/neck-1)) if found else 0
    rows, left, right, bottom = [], 0, 0, 0
    for y in range(h):
        t = min(1., max(0., (y-neck*.75)/max(1., neck*.65)))
        z = 1+boost*(1-t*t*(3-2*t))
        box = mask.crop((0, y, w, y+1)).getbbox()
        if box:
            left = min(left, (box[0]-cx)*z)
            right = max(right, (box[2]-cx)*z)
        bottom += z
        rows.append((bottom, z))
    scale = min(30/(right-left), 46/bottom)
    # Draw at 4x the final grid before area sampling. Alpha is filtered with
    # the colours, so transparent borders cannot bleed black into light hair.
    width, height = 128, min(184, round(4*bottom*scale))
    mid = width/2-(left+right)*2*scale
    mesh = []
    src = 0
    for y in range(height):
        target = (y+.5)/(4*scale)
        while src < h-1 and rows[src][0] < target:
            src += 1
        edge, z = rows[src]
        sy = src+1-(edge-target)/z
        step = 1/(4*scale*z)
        x0, x1 = cx-mid*step, cx+(width-mid)*step
        y0, y1 = sy-step/2, sy+step/2
        mesh.append(((0, y, width, y+1), (x0,y0, x0,y1, x1,y1, x1,y0)))
    board = Image.new("RGBA", (128, 192))
    piece = image.transform((width, height), Image.Transform.MESH, mesh, Image.Resampling.BILINEAR)
    board.paste(piece, (0, 188-height))
    return board


def _best_phase(fine, bw, bh):
    """Find sub-cell phase offset minimizing intra-cell color variance (prevents mixels)."""
    best_score = 1e18
    best = (0, 0)
    for oy in (-1, 0, 1):
        for ox in (-1, 0, 1):
            total = 0
            count = 0
            for y in range(48):
                y1 = min(bh - 1, max(0, 4*y + 1 + oy))
                y2 = min(bh - 1, max(0, 4*y + 2 + oy))
                for x in range(32):
                    x1 = min(bw - 1, max(0, 4*x + 1 + ox))
                    x2 = min(bw - 1, max(0, 4*x + 2 + ox))
                    a, b = fine[x1, y1], fine[x2, y2]
                    c, d = fine[x2, y1], fine[x1, y2]
                    if a[3] >= 128 and b[3] >= 128 and c[3] >= 128 and d[3] >= 128:
                        total += (abs(a[0]-b[0]) + abs(a[1]-b[1]) + abs(a[2]-b[2])
                                  + abs(c[0]-d[0]) + abs(c[1]-d[1]) + abs(c[2]-d[2]))
                        count += 1
            if count:
                score = total / count
                if score < best_score:
                    best_score = score
                    best = (ox, oy)
    return best


def _median_rgb(samples):
    n = len(samples)
    mid = n // 2
    rs = sorted(c[0] for c in samples)
    gs = sorted(c[1] for c in samples)
    bs = sorted(c[2] for c in samples)
    return (rs[mid], gs[mid], bs[mid])


def _outline_color(grid):
    """Derive a harmonious dark colored 1px closed outline from the sprite's tones."""
    fg = [c for row in grid for c in row if c is not None]
    if not fg:
        return (34, 26, 46, 255)
    mr = sum(c[0] for c in fg) // len(fg)
    mg = sum(c[1] for c in fg) // len(fg)
    mb = sum(c[2] for c in fg) // len(fg)
    return (
        max(16, min(48, round(28 * 0.80 + mr * 0.20))),
        max(14, min(42, round(22 * 0.80 + mg * 0.20))),
        max(24, min(58, round(42 * 0.80 + mb * 0.20))),
        255,
    )


def _pixel_edges(board, strength, *, compact=False):
    bw, bh = board.size
    fine = board.load()
    ox, oy = _best_phase(fine, bw, bh)

    # Inner-core median sampling per 4x4 cell: avoids LANCZOS edge blur and mixels.
    raw = [[None] * 32 for _ in range(48)]
    for y in range(48):
        for x in range(32):
            core = []
            all_fg = []
            for dv in range(4):
                sy = min(bh - 1, max(0, 4*y + dv + oy))
                for du in range(4):
                    sx = min(bw - 1, max(0, 4*x + du + ox))
                    px = fine[sx, sy]
                    if px[3] >= 128:
                        rgb = px[:3]
                        all_fg.append(rgb)
                        if du in (1, 2) and dv in (1, 2):
                            core.append(rgb)
            if len(all_fg) < 6 and len(core) < 2:
                continue
            color = list(_median_rgb(core if len(core) >= 2 else all_fg))
            # Preserve narrow dark lines and vivid iris/accessory details without washing out.
            if len(all_fg) >= 5:
                by_luma = sorted(all_fg, key=sum)
                dark = by_luma[len(by_luma) // 8]
                if sum(color) - sum(dark) > (128 if compact else 144):
                    w_dark = 0.72 if compact else 0.65
                    color = [round((1 - w_dark) * c + w_dark * d) for c, d in zip(color, dark)]
                vivid = [c for c in all_fg if max(c) - min(c) > 86]
                if len(vivid) >= 2 and max(color) - min(color) < 68:
                    v_med = _median_rgb(vivid)
                    color = [round(0.24 * c + 0.76 * d) for c, d in zip(color, v_med)]
            if compact:
                # Gently snap into cleaner flat pixel-art color blocks.
                color = [min(255, max(0, (c // 12) * 12 + 6)) for c in color]
            raw[y][x] = tuple(color)

    # Prune isolated 1px orphan specks before building the closed 1px outline.
    for y in range(48):
        for x in range(32):
            if raw[y][x] is not None and not any(
                raw[v][u] is not None
                for u, v in ((x-1, y), (x+1, y), (x, y-1), (x, y+1))
                if 0 <= u < 32 and 0 <= v < 48
            ):
                raw[y][x] = None

    ink = _outline_color(raw)
    frame = Image.new("RGBA", (32, 48))
    dst = frame.load()
    for y in range(48):
        for x in range(32):
            color = raw[y][x]
            around = [raw[v][u] for u, v in ((x-1, y), (x, y-1), (x+1, y), (x, y+1))
                      if 0 <= u < 32 and 0 <= v < 48 and raw[v][u] is not None]
            if color is None:
                if around:
                    dst[x, y] = ink
                continue
            if around and strength > 0:
                avg = [sum(p[i] for p in around) / len(around) for i in range(3)]
                color = tuple(max(0, min(255, round(c + (c - m) * strength))) for c, m in zip(color, avg))
            dst[x, y] = (*color, 255)
    return frame


def candidates(image):
    art, mask = _cutout(image)
    for amount, strength, compact in ((0, .18, False), (.58, .44, False), (.96, .58, True)):
        yield _pixel_edges(_project(art, mask, amount), strength, compact=compact)
