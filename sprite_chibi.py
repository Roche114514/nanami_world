"""Draw full, indexed turnarounds from a shared set of silhouette measurements."""
from __future__ import annotations

from PIL import Image, ImageColor, ImageDraw

from .sprite_design import EXTRA_COLORS
from .sprite_layers import mix, palette


def _palette(plan):
    a = plan["colors"]
    p = palette(a)
    hair, cloth, skin = a["hair_color"], a["outfit_color"], a["skin"]
    hr, hg, hb = ImageColor.getrgb(hair)
    cr, cg, cb = ImageColor.getrgb(cloth)
    # Hue-shifted closed 1px dark colored outline (deep warm charcoal-plum, never muddy black).
    anchor = hair if (hr + hg + hb) <= (cr + cg + cb) else cloth
    ink = mix("#1d162c", anchor, .20)
    if max(cr, cg, cb) < 85:
        ink = mix("#110e22", anchor, .18)
    p.update(
        d=ink,
        b=mix(skin, "#c26c78", .48),
        S=mix(skin, "#fffdf5", .34),
        T=mix(skin, "#6d3b4d", .50),
        e=a["eye_color"],
        o=mix(a["eye_color"], "#171026", .45),
        E=mix(a["eye_color"], "#ffffff", .64),
        z=mix(a["legs_color"], "#130f28", .44),
        Z=mix(a["legs_color"], "#0e0a20", .64),
        q=mix(cloth, "#fff4e2", .28),
        v=mix(cloth, "#181130", .20 if min(cr, cg, cb) > 180 else .28),
        Q=mix(cloth, "#16112d", .30 if min(cr, cg, cb) > 180 else .44),
        k=mix(cloth, "#0d0920", .46 if min(cr, cg, cb) > 180 else .60),
        F=mix(a["shoes_color"], "#dde0f0", .30),
        W=mix(a["shoes_color"], "#120d24", .52),
        X=mix(a["outfit_accent"], "#1f1330", .44),
        M="#221e38",
        K="#73708b",
    )
    if max(cr, cg, cb) < 85:
        p.update(
            q=mix(cloth, "#c0c3f2", .30),
            v=mix(cloth, "#7b7eb3", .20),
            Q=mix(cloth, "#090717", .45),
        )
    if hr > 200 and hr > hg > hb and hr - hb > 42 and 21 <= plan["nape"] <= 27:
        p.update(H=mix(hair, "#b35431", .40), D=mix(hair, "#782e2c", .60),
                 L=mix(hair, "#fff6e2", .54), P="#fff9e9")
    elif min(hr, hg, hb) > 185:
        p.update(L=mix(hair, "#c7cffc", .38), H=mix(hair, "#687097", .42),
                 D=mix(hair, "#413a62", .63), P="#ffffff")
    if plan.get("skirt_color"):
        sc = plan["skirt_color"]
        p.update(p=sc, V=mix(sc, "#181130", .34), Y=mix(sc, "#fff4e2", .26))
    if plan.get("cape_color"):
        cc = plan["cape_color"]
        p.update(c=cc, g=mix(cc, "#140e28", .38))
    if plan.get("headband_color"):
        hc = plan["headband_color"]
        p.update(m=hc, n=mix(hc, "#201630", .35))
    if plan.get("scarf_color"):
        sc = plan["scarf_color"]
        p.update(x=sc)
    if plan.get("apron_color"):
        ac = plan["apron_color"]
        p.update(i=ac, I=mix(ac, "#201830", .24))
    for key, path in zip(EXTRA_COLORS, plan["shapes"]):
        if path["color"].startswith("#"):
            p[key] = path["color"]
    return p


class _View:
    """Facing right in local coordinates. Flip after projecting the near-side details."""
    def __init__(self, plan, direction, variant):
        self.p = plan
        self.side = direction in ("right", "left")
        self.left = direction == "left"
        self.back = direction == "up"
        self.direction = dict(down="front", up="back").get(direction, direction)
        self.variant = variant
        self.im = Image.new("L", (40, 48))
        self.pen = ImageDraw.Draw(self.im)

    def poly(self, c, *pts, edge=None):
        self.pen.polygon([(20+x,y) for x,y in pts], ord(c), ord(edge) if edge else None)

    def line(self, c, *pts, width=1):
        self.pen.line([(20+x,y) for x,y in pts], ord(c), width)

    def box(self, c, x1, y1, x2, y2):
        self.pen.rectangle((20+min(x1,x2), min(y1,y2), 20+max(x1,x2), max(y1,y2)), ord(c))

    def oval(self, c, x1, y1, x2, y2):
        self.pen.ellipse((20+min(x1,x2), min(y1,y2), 20+max(x1,x2), max(y1,y2)), ord(c))

    def decorations(self, behind):
        for slot, shape in zip(EXTRA_COLORS, self.p["shapes"]):
            if shape["behind"] != behind:
                continue
            view, color, pts = shape["view"], shape["color"], shape["points"]
            if color.startswith("#"):
                color = slot
            if view == "pin":
                # A pin on the viewer's right is hidden in the right-facing
                # profile, reappears on the left, and swaps sides from behind.
                x = round(sum(u for u,v in pts)/len(pts))
                if self.side:
                    if (x > 0) != self.left:
                        continue
                    center = -9 if behind else 1
                    pts = [(center + (x-u if self.left else u-x), v) for u,v in pts]
                elif self.back:
                    pts = [(-u,v) for u,v in pts]
            elif view not in ("all", self.direction) and not (view == "sides" and self.side):
                continue
            elif self.left and view == "left":
                pts = [(-u,v) for u,v in pts]
            if shape["kind"] == "oval":
                self.oval(color, *pts[0], *pts[1])
            elif shape["kind"] == "line":
                self.line(color, *pts)
            else:
                self.poly(color, *pts)

    def legs(self):
        p = self.p
        width = p["trouser"]
        y = 45 - p["boot"]
        for sign in (-1, 1):
            far = self.side and sign < 0
            x = (sign * 2 - (1 if far else 0)) if self.side else sign * (3 if width <= 2 else 4)
            w = 2 if width < 4 else 3
            leg_base = "z" if far else "l"
            leg_shade = "Z" if far else "z"
            shoe_base = "W" if far else "f"
            shoe_hi = "f" if far else "F"
            shoe_sole = "Z" if far else "W"
            self.poly(leg_base, (x-width,32), (x+width,32), (x+w,37), (x+1,43),
                      (x-2,43), (x-w,37))
            self.line(leg_shade, (x+w,35), (x+w,37), (x+1,42))
            if self.side and sign > 0:
                self.line("d", (x-3,36), (x-3,45))
            if not self.side:
                self.line(leg_shade, (x-2*sign,35), (x-sign,38))
            toe = 1 if self.side else sign
            self.box(shoe_base, x-2, y, x+2, 45)
            self.box(shoe_base, x, 44, x+3*toe, 45)
            self.line(shoe_hi, (x-2,y), (x+1,y))
            if not far:
                self.line("W", (x-2,y+1), (x+2,y+1))
            self.line(shoe_hi, (x+toe,44), (x+2*toe,44))
            self.line(shoe_sole, (x-2*toe,46), (x+3*toe,46))
            if self.side and sign > 0:
                self.line("d", (x-3,y), (x-3,44), (x-2,46))

    def far_sleeve(self):
        """Subtle depth-shaded far-side sleeve peeking at chest edge in profile view."""
        p = self.p
        y = min(33, p["cuff"])
        self.box("T", 4, y, 5, y+1)
        self.poly("Q", (3, 25), (5, 26), (6, y-1), (5, y), (3, y), (2, y-2), edge="d")
        if p.get("trim", 1) >= 1:
            self.line("X", (3, y-1), (5, y-1))

    def sleeve(self, sign):
        p = self.p
        a = 0 if self.side else sign*(p["shoulder"]+1)
        w = p["sleeve"]
        spread = (1 if w <= 3 else 2) + (1 if self.variant == 1 else 0)
        x = -1 if self.side else a + sign*spread
        y = p["cuff"]
        self.box("t", x-1,y, x+1,y+2)
        self.box("s", x-1,y, x,y+1)
        self.poly("j", (a-2,25), (a+2,25), (x+w, y-2), (x+w-1,y),
                  (x-w+1,y), (x-w,y-2), edge="d")
        self.line("v", (a+1,26), (x+w-1,y-1))
        self.line("q", (a-1,26), (x-w+1,y-2))
        if y >= 31:
            self.line("k", (x+w-1,y-4), (x,y-3))
        if p.get("trim", 1) >= 1:
            self.line("J", (x-w+1,y-1), (x+w-1,y-1))
            if p.get("trim", 1) >= 2 and y >= 30:
                self.line("y", (x-w+1,y-2), (x+w-2,y-2))
        else:
            self.line("v", (x-w+1,y-1), (x+w-1,y-1))
        if w > 3:
            self.line("d", (x-2,y), (x+2,y))

    def body(self):
        p = self.p
        a = 5 if self.side else p["shoulder"]
        waist = a-1
        hem = p["hem"]
        trim = p.get("trim", 1)
        belt = p.get("belt", 0)
        neckwear = p.get("neckwear", 0)
        width = a + (round(p["flare"]*.65) if self.side else p["flare"])
        if self.side:
            self.far_sleeve()
        for sign in (-1,1):
            if not self.side and p["sleeve"] <= 3:
                self.sleeve(sign)
        self.poly("j", (-3,22), (3,22), (a,25), (waist,30), (width,hem-1),
                  (width-1,hem), (1-width,hem), (-width,hem-1), (-waist,30), (-a,25))
        # Consistent top-left key light: bright upper-left edge, layered right-side shadow.
        self.poly("v", (a-2,25), (a,25), (waist,30), (width,hem-1), (width-2,hem-1), (waist-2,30))
        self.line("Q", (a-1,26), (waist,30), (width-1,hem-2))
        self.line("q", (-a+1,26), (-waist+1,30), (-width+1,hem-2))
        if not self.side:
            self.line("q", (-a+2,25), (-1,25))
        if p["flare"] > 1:
            for sign in (-1,1):
                self.poly("v", (sign*2,31), (sign*(width-4),hem-1), (sign*(width-6),hem-1))
                self.line("q", (sign*(width-5),hem-2), (sign*3,32))
        if p.get("skirt_color") and hem >= 34:
            # Separate 3-tone pleated/flared skirt below the waist (e.g. top + skirt).
            sw = waist + (1 if self.side else 0)
            self.poly("p", (-sw, 31), (sw, 31), (width, hem-1), (width-1, hem), (1-width, hem), (-width, hem-1))
            self.poly("V", (sw-2, 31), (sw, 31), (width, hem-1), (width-2, hem-1))
            self.line("Y", (-sw+1, 32), (-width+1, hem-2))
            for sign in (-1, 1):
                self.line("V", (sign*2, 32), (sign*max(3, width-4), hem-1))
                self.line("Y", (sign*max(2, width-5), hem-2), (sign*3, 33))
        self.line("k", (1-width,hem), (width-1,hem))
        if trim >= 1 and not p.get("skirt_color"):
            self.line("J", (1-width,hem-1), (width-1,hem-1))
            if trim >= 2 and hem >= 34:
                self.line("X", (2-width,hem-2), (width-2,hem-2))
                self.line("y", (2-width,hem-3), (width-2,hem-3))
        if belt >= 1 and hem >= 33:
            bw = waist + (1 if self.side else 0)
            self.line("J" if belt == 1 else "k", (-bw, 31), (bw, 31))
            if belt >= 2 and not self.back:
                bx = bw - 1 if self.side else 0
                self.box("y", bx, 31, bx, 31)
        if not self.back:
            x = a-1 if self.side else 0
            g = min(p["opening"], 1 if self.side else a-2)
            top_end = 30 if p.get("skirt_color") else hem - 1
            if g:
                self.poly("i", (x-2,24), (x+2,24), (x+g,top_end), (x-g,top_end))
                for sign in (-1,1):
                    self.line("J" if trim >= 1 else "k", (x+sign*2,24), (x+sign*g,top_end))
                self.line("I", (x-g+1,max(26, top_end-2)), (x+g-1,max(26, top_end-2)))
            else:
                self.line("v", (x,25), (x,max(26, top_end-1)))
                self.line("q", (x-1,26), (x-1,max(26, top_end-2)))
            if not self.side and self.variant != 2 and neckwear == 0 and not p.get("skirt_color"):
                for y in range(27, min(hem-1,34), 3):
                    self.box("y", x+1, y, x+1, y)
            if neckwear == 1:
                # Neat tie / cravat.
                self.box("X", x, 25, x, 26)
                self.line("J", (x, 26), (x, min(top_end-1, 31)))
                if not self.side:
                    self.box("y", x, 26, x, 26)
                    self.box("X", x, min(top_end-1, 31), x, min(top_end-1, 31))
            elif neckwear == 2:
                # Neat collar ribbon bow.
                if self.side:
                    self.box("J", x-1, 25, x+1, 26)
                    self.box("y", x, 25, x, 25)
                    self.line("X", (x, 27), (x+1, 28))
                else:
                    self.poly("J", (-3,25), (-1,26), (-3,27))
                    self.poly("J", (3,25), (1,26), (3,27))
                    self.box("y", -1, 25, 1, 26)
                    self.line("X", (-1, 27), (-2, 29))
                    self.line("X", (1, 27), (2, 29))
        if p.get("apron_color") and not self.back:
            # Classic front maid apron (bib + flared skirt panel + waist sash).
            if self.side:
                self.poly("i", (2, 26), (a, 26), (width, hem-2), (width-2, hem-1), (1, hem-1), (1, 30))
                self.line("I", (1, 31), (a, 31))
            else:
                aw = max(3, width - 3)
                self.poly("i", (-3, 26), (3, 26), (3, 31), (aw, hem-2), (aw-1, hem-1), (1-aw, hem-1), (-aw, hem-2), (-3, 31))
                self.line("I", (-waist, 31), (waist, 31))
                self.line("I", (1-aw, hem-1), (aw-1, hem-1))
        if p.get("cape_color"):
            # Layered shoulder capelet / bolero over the upper chest and shoulders.
            cw = a + (1 if self.side else 2)
            self.poly("c", (-3, 23), (3, 23), (cw, 26), (cw, 29), (2, 28), (-2, 28), (-cw, 29), (-cw, 26), edge="d")
            self.line("g", (-cw+1, 29), (-2, 28), (2, 28), (cw-1, 29))
            self.line("g", (cw-1, 26), (cw-1, 28))
            if not self.back and not self.side:
                self.poly("j", (-2, 26), (2, 26), (2, 29), (-2, 29))
                self.box("J", -1, 25, 1, 26)
        if p.get("scarf_color"):
            # Wrapped neck scarf + front drape.
            sw = 5 if self.side else 6
            self.poly("x", (-sw, 23), (sw, 23), (sw, 26), (-sw, 26), edge="d")
            if not self.back:
                sx = 2 if self.side else 1
                self.poly("x", (sx-1, 26), (sx+2, 26), (sx+2, 31), (sx-1, 30), edge="d")
        # Neck & under-chin cast shadow for clean head-to-torso separation.
        if not self.back:
            nx = 2 if self.side else 0
            self.box("t", nx-1, 22, nx+1, 24)
            self.line("T", (nx-1, 23), (nx+1, 23))
        if self.side:
            self.sleeve(1)
        elif p["sleeve"] > 3:
            for sign in (-1,1):
                self.sleeve(sign)

    def collar(self):
        height = self.p["collar"]
        if not height:
            return
        top = 25-height
        w = 4+height//2
        if self.side:
            top = max(22, top)
            self.poly("j", (-3,top+1), (w+1,top), (w,25), (0,26), (-3,25), edge="d")
            self.line("J", (1,top+2), (w,top+1))
        else:
            for s in (-1,1):
                self.poly("j", (0,24), (s*w,top), (s*(w-1),25), (0,26), edge="d")
                self.line("J", (s*(w-1),top+1), (s,24))

    def hair_base(self):
        n = self.p["nape"]
        mid = -2 if self.side else 0
        w = 10 if self.side else 11
        extra = min(3, (n-18)//5)
        self.oval("H", mid-w,5, mid+w,22)
        if 21 <= n <= 27:
            self.layered_cut(n)
            return
        if n > 20:
            l, r = mid-w-extra, (-5 if self.side else mid+w+extra)
            self.poly("D", (l+extra,12), (r,14), (r,n-2), (r-2,n),
                      (r-3,n-2), ((l+r)//2,n-1), (l+3,n-3), (l+1,n), (l,n-5))
            self.poly("H", (l+extra+1,13), (r-1,15), (r-1,n-4), (r-3,n-2),
                      ((l+r)//2,n-2), (l+2,n-2), (l+1,n-6))
            for x in range(l+2, r-1, 4):
                self.poly("h", (x,15), (x+2,16), (x+1,n-4), (x,n-3))
                self.line("L", (x,16), (x, min(n-5, 22)))
        if self.back:
            self.oval("h", -10,6,10,18)
            for x in range(-9,10,4):
                self.poly("h", (x-1,12), (x+2,13), (x, min(n-1, 25+(x%3))))
                self.line("H", (x,16), (x-1,min(n-2,24)))

    def layered_cut(self, n):
        """Jaw to shoulder length. Draw the underlayer before the cheeks and neck."""
        if self.side:
            left, right = -12, -2
        else:
            left, right = -11, 11
        self.poly("D", (left,11), (right,11), (right,n-4), (right-2,n-1),
                  (right-4,n-1), ((left+right)//2,n), (left+2,n-1), (left,n-4))
        for x in range(left+1, right-1, 3):
            end = n - (x-left)%2 - (1 if x == left+1 else 0)
            self.poly("H", (x-1,13), (x+2,13), (x+1,end-2), (x,end))
        if self.back:
            self.oval("h", -11,6,11,n-5)
            for x in range(-9,10,4):
                self.poly("h", (x-2,12), (x+2,13), (x+round(x/6), n-2-abs(x)%3))
                self.line("H", (x+1,15), (x+round(x/6),n-4))
        for sign in ((-1,) if self.side else (-1,1)):
            index = int(self.left) if self.side else int((sign > 0) != self.back)
            flick = self.p.get("flick", (0, 0))[index]
            outer = 11 + flick
            end = n - 1
            self.poly("H", (sign*8,10), (sign*12,11), (sign*outer,14),
                      (sign*11,17), (sign*(outer-1),end-4), (sign*11,end-3),
                      (sign*10,end), (sign*7,end-2))
            self.poly("h", (sign*7,10), (sign*11,9), (sign*outer,14),
                      (sign*11,15), (sign*(outer-2),end-5), (sign*8,15))
            if flick > 1:
                self.poly("h", (sign*7,6), (sign*outer,9), (sign*11,12))
                self.line("L", (sign*8,7), (sign*(outer-2),9))
                self.line("D", (sign*10,17), (sign*(outer-2),end-3))
                self.line("L", (sign*9,11), (sign*(outer-1),14))

    def side_lock(self, sign, n):
        """Keep a separate face-framing lock in front of the shadowed nape."""
        x = 0 if self.side else sign*10
        self.poly("D", (x-2*sign,13), (x+2*sign,13), (x+sign,n-2),
                  (x-sign,n), (x-2*sign,n-3))
        self.poly("H", (x-2*sign,12), (x+2*sign,11), (x+2*sign,n-3),
                  (x,n-1), (x-2*sign,n-2))
        self.poly("h", (x-2*sign,11), (x+2*sign,10), (x+sign,n-4),
                  (x,n-5), (x-sign,n-1), (x-2*sign,17))
        self.line("L", (x,13), (x-sign,min(n-4,17)))

    def face(self):
        if self.side:
            self.poly("t", (-5,12), (10,12), (10,20), (7,23), (1,23), (-4,20))
            self.poly("s", (2,13), (10,14), (10,20), (7,22), (2,22), (0,18))
            self.line("S", (3,14), (8,14))
            self.line("T", (2,23), (6,23))
            self.oval("s", -3,17,0,20)
            self.line("r", (-2,18), (-1,19))
        else:
            self.oval("t", -10,11,10,23)
            self.oval("s", -9,12,9,22)
            self.box("s", -5,18,5,22)
            # Top-left cheek glow & subtle forehead cast shadow beneath bangs.
            self.line("S", (-6,14), (-3,14))
            self.line("S", (-7,19), (-5,20))
            self.line("t", (-8,12), (8,12))
            self.line("t", (-7,13), (7,13))
            self.line("T", (-3,23), (3,23))
        blush = self.p.get("blush", 1)
        for x in ((6,) if self.side else (-5, 5)):
            eye = self.p["eye"]
            y = 20 - eye
            outer = 1 if x > 0 else -1
            # Studio jewel eyes: dark curved upper lash + deep upper iris + rich mid + glowing lower + 1px catchlight.
            self.line("d", (x-1,y), (x+1,y))
            self.line("d", (x+2*outer,y), (x+2*outer,y+1))
            if eye >= 4:
                self.box("o", x-1, y+1, x+1, y+1)
                self.box("e", x-1, y+2, x+1, 19)
                self.box("E", x, 19, x+1, 19)
                self.box("u", x-outer, 18, x-outer, 19)
                self.box("w", x-1, y+1, x-1, y+1)
            elif eye == 3:
                self.box("o", x-1, y+1, x+1, y+1)
                self.box("e", x-1, y+2, x+1, 19)
                self.box("E", x, 19, x+1, 19)
                self.box("u", x-outer, 19, x-outer, 19)
                self.box("w", x-1, y+1, x-1, y+1)
            else:
                self.box("o", x-1, y+1, x+1, 19)
                self.box("E", x, 19, x+1, 19)
                self.box("w", x-1, y+1, x-1, y+1)
            if blush:
                self.line("r", (x-1,20), (x,20))
            if self.p["lenses"]:
                if self.p["lenses"] == 2:
                    self.oval("M", x-3,15, x+3,20)
                self.pen.ellipse((20+x-3,15,20+x+3,20), outline=ord("d"))
                self.line("K", (x-2,17), (x-1,16))
        if self.p["lenses"]:
            self.line("d", (0 if self.side else -2,17), (3 if self.side else 2,17))
        if self.side:
            self.line("b", (8,21), (8,21))
        else:
            self.line("b", (-1,21), (1 if self.variant == 1 else 0,21))

    def hair_top(self):
        p = self.p
        mid = -1 if self.side else 0
        w = 12+(self.variant == 1)
        peaks = [(mid+round((i-5)*w/5),y) for i,y in enumerate(p["crown"])]
        if self.back:
            peaks = [(-x,y) for x,y in peaks[::-1]]
        self.poly("h", *peaks, (mid+w,11), (mid+w-1,13), (mid-w+1,13), (mid-w,11))
        # Soft outer-right rim shadow + curved top-left angel-ring highlight for spherical volume.
        self.line("H", (mid+w-1, peaks[-2][1]+1), (mid+w, 11), (mid+w-1, 13))
        self.line("H", (mid+w-2, peaks[-2][1]+2), (mid+w-1, 11))
        for i,(x,y) in enumerate(peaks[1:-1]):
            if y < 8 and i % 2 == 0:
                self.line("L", (x,y+1), (x-2, min(11,y+4)))
        self.line("L", (mid-9,10), (mid-6,8), (mid-1,7), (mid+2,8))
        self.line("L", (mid-8,9), (mid-3,7))
        self.line("P", (mid-6,8), (mid-4,8))
        self.line("P", (mid-2,7), (mid-1,7))
        self.line("L", (mid+4,8), (mid+7,9))
        if p.get("headband_color"):
            if self.side:
                self.line("m", (mid-1, 4), (mid+3, 7), (mid+4, 10))
                self.line("n", (mid-2, 4), (mid+2, 7), (mid+3, 10))
            else:
                self.line("m", (mid-9, 9), (mid-5, 6), (mid, 5), (mid+5, 6), (mid+9, 9))
                self.line("n", (mid-9, 10), (mid-5, 7), (mid, 6), (mid+5, 7), (mid+9, 10))
        if self.back:
            self.line("H", (-w,13), (-10,17), (-9,18))
            self.line("H", (w,12), (10,17), (9,19))
            self.line("L", (-6,9), (-2,8), (3,9))
            self.line("P", (-4,8), (-2,8))
            return
        if self.side:
            self.poly("H", (-12,11), (-6,10), (3,12), (0,17), (-3,18), (-7,22), (-11,20))
            self.poly("h", (-12,10), (3,10), (-2,15), (-8,19), (-7,16), (-11,18))
            self.line("H", (-4,13), (-7,15))
            self.line("D", (-3,15), (-6,19))
        bangs = p["bangs"]
        layered = 21 <= p["nape"] <= 27
        if layered:
            # Comb contiguous, overlapping clumps towards the face.
            self.line("L", (mid-8,9), (mid-4,6), (mid,5))
            self.line("P", (mid-6,8), (mid-4,7))
            if not self.side:
                self.line("L", (2,6), (5,8), (7,11))
        if self.side:
            bangs = bangs[:5] if self.left else bangs[4:][::-1]
        for i,y in enumerate(bangs):
            x = 2+i*2 if self.side else -8+i*2
            if abs(abs(x)-5) <= 1 or self.side:
                y = min(y, 18-p["eye"])
            if layered:
                tip = x - (2 if self.side or i < 5 else 1)
                if (self.side and x > 4) or (not self.side and 3 <= abs(tip) <= 7):
                    y = min(y, 18-p["eye"])
                edge = min(x+2, mid+w)
                self.poly("H", (x-2,11), (edge,11), (tip,y+1))
                self.poly("h", (x-2,9), (edge,9), (tip,y))
                if i % 2 == 0:
                    self.line("L", (x,10), (tip,y-1))
                continue
            tip = x + (-2 if self.side else (2 if i < 5 else -1))
            self.poly("H", (x-2,11), (x+2,11), (tip,y+1))
            self.poly("h", (x-2,10), (x+2,10), (tip,y))
        for sign in ((1,) if self.side else (-1,1)):
            index = int(self.left) if self.side else int(sign > 0)
            n = p["temples"][index]
            if 21 <= n <= 27:
                self.side_lock(sign, n)
                continue
            x = 0 if self.side else sign*10
            self.poly("H", (x-2,12), (x+2,11), (x+2,17), (x+sign,n), (x-2,n-2))
            self.poly("h", (x-2,10), (x+2,10), (x+sign,n-2), (x-1,16))
            self.line("D", (x-2*sign,16), (x-sign,n-1))
        if not self.side and max(p["crown"])-min(p["crown"]) > 5:
            self.poly("H", (-9,7), (-6,7), (-12,11))
            self.poly("h", (-8,6), (-6,6), (-11,10))
            self.poly("H", (4,6), (8,7), (11,11))
            self.poly("h", (4,5), (8,6), (10,10))

    def rows(self):
        self.decorations(True)
        if not self.back:
            self.hair_base()
        self.legs()
        self.body()
        if self.back:
            self.collar()
            self.hair_base()
        else:
            self.face()
            self.collar()
        self.hair_top()
        self.decorations(False)
        # Prune isolated 1px orphan specks before drawing the closed 1px outer ink line.
        pixels = self.im.load()
        orphans = [
            (x, y) for y in range(48) for x in range(40)
            if pixels[x, y] and not any(
                pixels[u, v] for u, v in ((x-1,y),(x+1,y),(x,y-1),(x,y+1))
                if 0 <= u < 40 and 0 <= v < 48
            )
        ]
        for x, y in orphans:
            pixels[x, y] = 0
        # One connected outer ink line. Interior seams are placed by each layer.
        out = []
        for y in range(48):
            row = []
            for x in range(40):
                c = pixels[x,y]
                if c:
                    row.append(chr(c))
                elif any(pixels[u,v] for u,v in ((x-1,y),(x+1,y),(x,y-1),(x,y+1))
                         if 0 <= u < 40 and 0 <= v < 48):
                    row.append("d")
                else:
                    row.append(".")
            out.append("".join(row[::-1] if self.left else row))
        return out


def render(plan, variant):
    p = dict(plan)
    if variant == 1:
        p.update(sleeve=min(6, p["sleeve"]+1), flare=min(7, p["flare"]+1),
                 crown=[max(1, y-1) for y in p["crown"]])
    elif variant == 2:
        p.update(eye=max(2,p["eye"]-1), shoulder=max(5,p["shoulder"]-1),
                 bangs=[max(11,y-1) for y in p["bangs"]])
    return dict(w=40, h=48, palette=_palette(p), outlined=True, walk_rows=5,
                **{d:_View(p, d, variant).rows() for d in ("down", "right", "up", "left")})
