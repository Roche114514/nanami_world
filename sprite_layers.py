"""Small, deterministic costume layers shared by the offline and image-guided paths."""
from __future__ import annotations

from PIL import ImageColor


def mix(a, b, amount):
    pairs = zip(ImageColor.getrgb(a), ImageColor.getrgb(b))
    return "#" + "".join(f"{round(x + (y-x)*amount):02x}" for x, y in pairs)


def palette(a):
    hair, coat, skin = a["hair_color"], a["outfit_color"], a["skin"]
    ink = "#321f35"
    return dict(d=ink, b="#623447", t=mix(skin, "#c56149", .44), s=skin,
                r=mix(skin, "#fb5469", .50), u="#fffdfa", w="#fff9ca",
                h=hair, H=mix(hair, ink, .35), D=mix(hair, ink, .65),
                L=mix(hair, "#ffe2c6", .34), P=mix(hair, "#fff4e2", .68),
                e=mix(a["eye_color"], ink, .30), E=mix(a["eye_color"], "#ffffff", .33),
                j=coat, k=mix(coat, ink, .48), q=mix(coat, "#ffecd5", .33),
                i=a["outfit_inner"], I=mix(a["outfit_inner"], ink, .24),
                J=a["outfit_accent"], y=mix(a["outfit_accent"], "#fff6bd", .55),
                l=a["legs_color"], f=a["shoes_color"], F=mix(a["shoes_color"], "#ffbc90", .36),
                a=a["accessory_color"], A=mix(a["accessory_color"], ink, .38))


def _mantle(stamp, center, side, back, costume, style):
    """Wide cuffs and a short cloak share the same high collar and edging."""
    wide = costume == "wide"
    if side:
        center(25, "dllllldd", "dlllllld", "dkdllddd", "dldllldd", "dfdfffd.", "dfdffFFd", "dddddddd")
        center(16, "dddddddd", "dJJJJJJJd.", "djjjjjJJkd", "djjjjjqJjd", "djvjjjqJjd",
               "dvjvjjjJjd", "dvjjvjjJvd", "dkvjjvjJvd", "dkvjjvjJvd")
        if wide:
            center(24, "dkvjjvjjjJvd", "dvjjvjjjvJjd", "dJJJJJJJJJJd", "dddddddddddd")
            stamp(7 if style != 1 else 6, 18, "..JJJ", ".djqjd", ".djjjd", "dvjjjvd", "dvjjjjd",
                  "dJJJJJd", ".ddddld", "....dd")
        else:
            center(24, "dkjvkkvjkd", "dJJJJJJJJd", "dddddddddd")
            stamp(8, 20, "djjjvd", "dvjjvd", "dJJJJd", ".dvjd", ".dJkd", ".dstd", "..dd")
        return
    center(25, "dlllllllllld", "dlllkddkllld", "dllld..dllld", "dllld..dllld", "dfffd..dfffd",
           "dFFffd..dffFFd", "dddddd..dddddd")
    if wide:
        center(19, "dqjjjJjvvd", "djjvjJjvvd", "dvjJjjJvkd", "dkvJjjJvkd")
        if style == 1:
            center(23, "dvjjJjjJjjvd", "dvjqjJjjjjJjqjvd", "dvjjvJjjjjjjJvjjvd", "dJJJJJJJJJJJJJJJJd", "dddddddddddddddd")
        elif style == 2:
            center(23, "dvjjjJJjjjvd", "dvjjjjJJjjjjvd", "dJJJJJJJJJJJJd", "dddddddddddddd")
        else:
            center(23, "dvjjJjjJjjvd", "dvjjJjjjjJjjvd", "dkvjJjjjjjjJjvkd", "dJJJJJJJJJJJJJJd", "dddddddddddddd")
        if back:
            center(19, "djjjjjjvvd", "dvjjjjjvvd", "dvvjjjvvkd", "dkjjvvjjkd", "vjvjvjjvjvjv")
        if style == 1:
            stamp(0, 18, "....dJJJ", "..ddqqjd", ".dJjqjvd", "dlJjjjvd", "ddJjvvd",
                  ".dJvvd", "..dJd", "...d", mirror=True)
        elif style == 2:
            stamp(3, 18, "..dJJ", ".djjd", ".djjd", "djjvd", "djjvd", "dJJJd", ".dld", "..d", mirror=True)
        else:
            stamp(1, 18, "....dJJ", "...dqjd", "..dqjjd", ".dqjjvd", "dqjjjvd", "dvjjvkd",
                  "dJJJJd", ".dldd", "..d", mirror=True)
    else:
        center(20, "dkjqjJjvkd", "dkjqjJjvkd", "dkvjjJjvkd", "dvjjjJjjvkkd",
               "dvjjjjJjjvkd", "dJJJJJJJJJJd", "dddddddddddd")
        stamp(4, 20, "djjd", "dvjd", "dvjd", "dvjd", "dJkd", "dstd", ".dd", mirror=True)
        center(18, "dqjjjjjjjjjvvd", "dqjjjjvvjjjjvvkd", "dvjjvvjjjjvvjjvd", "dJJJJJJJJJJJJJJd")
        if style == 1:
            center(21, "dvjjjjvvjjvvjjjjvd", "dJJJJJJJJJJJJJJJJd")
        if style == 2:
            center(20, "dJJJJJJJJJJJJJJd", "dddddddddddddddd")
    center(16, "dddddddddd", "dJJJJJJJJJJd", "dqqjjJJjjvvd")
    if back:
        center(18, "qjjjjjjjjv", "vjjjjjjjjv", "JJJJJJJJJJ")
    else:
        center(17, "JJJssttJJJ", "JJJwwJJJ", "jjJyyJjj", "jjJjjJjj")


def _open_coat(stamp, center, side, back, style):
    """Keep the inner panel visible between the two sleeves. J is the edging."""
    if side:
        center(25, "dllllldd", "dllssssd", "dlstsssd", "dldllldd", "dfdfffd.", "dfdffFFd", "dddddddd")
        center(16, "dddddddddd", "dqqjjjkiid", "djjjvkjJiid.", "dkvvkJjJiiId", "dkjjiIiiiuId",
               "dvvjiIiiiuId", "dkjjiIiiiuId", "dkkjIIiiiuId", "dIIIiiiiiiId", "dddddddddddd")
        stamp(7, 18, "..ddd", ".dqJjd", ".djJjjd", "dqjJjjd", "djjJjvkd", "dvjJjvkd",
              "dkvJvvkd", ".dkkkkd", "..dddsd")
        return
    center(25, "dssssddssssd", "dtttd..dtttd", "dsssd..dsssd", "dsssd..dsssd",
           "dfffd..dfffd", "dFFfd..dfFFd", "ddddd..ddddd")
    center(16, "dddddddddddd", "dqqjkttkjqqd", "dqjJjssjJjqd", "djJjIiiIjJjd",
           "dvJiiiuiiJvd", "dkJiiiiiIJkd", "dJIIiiuiIIJd", "dJIiiiiiiIJd",
           "dJIiiiuiiiiIJd", "ddIIIIIIIIIIdd", "dddddddddddd")
    if back:
        center(17, "jjjvvvvjjj", "jjjjjjjjjj", "jvjjjjjjvj", "kjvvvvvvjk", "vkjjjjjjkv",
               "vjjjjjjjjv", "kkkkkkkkkk", "IIIIIIIIII")
    if style == 1:
        stamp(0, 18, ".....dqj", "....dqJjd", "..ddqJjjd", ".dstJjjv", "dttdJjjv",
              ".ddvJjvk", "..dkJvkd", "...dddd", mirror=True)
    elif style == 2:
        stamp(3, 18, "..dqj", ".djJjd", ".djJjd", "djJjvd", "djJjkd", "dvJjkd",
              "dkkkkd", ".dssd", "..dd", mirror=True)
    else:
        stamp(1, 18, "....dqq", "...dqJjd", "..dqJjjd", ".dqJjjvd", "dqJjjvvd",
              "djJjvvkd", "dvJvvkd", ".dkkkd", "..dsd", "...d", mirror=True)
    if not back:
        center(17, "jJkddkJj", "JissssiJ", "JiiwiiiJ")
        stamp(8, 19, "J", "J", "J", "J", "J", mirror=True)
        stamp(10, 20, "iuii", "iiIi", "iIiu", "iiIi", "iIiu")


def _long_dress(stamp, center, side, back, style):
    if side:
        center(18, "dqjjjvvd", "dqjjjjvd", "djvvjjkd", "djjjjjvd", "dqjjjjvd", "dqjjjvvd",
               "dvjjjjjvvd", "dvjjjjjvvd", "dvjjvjjjvvd.", "dvjjvjjjvvd.", "dvvjvjjjvvvd",
               "dddddddddddd", "dffdfFFd", "dddddddd")
        stamp(10, 18, ".dd", "dssd", "dssd", "dtsd", "dtsd", ".dtd", "..d")
        return
    center(17, "dqjttjvd", "dqqjjvvd", "dqjjjjvd", "dqjjjjvd", "dvvvvvvd", "dqjvvjvd",
           "dqjjvvjjvd", "dqqjjvvjjvvd", "dqjjjjvvjjvd", "dqjjvjjjvjvjjd", "dqjjvjjjvjvjvd",
           "dvjjjvjjjjvjjvvd", "dddddddddddddddd", "dFFfd..dfFFd", "ddddd..ddddd")
    if style == 1:
        center(26, "dqjjvjvjjjvjvjvd", "dqjjvjjvjjvjvjvjvd", "dvjjvjjvjjvjvjvvvd", "dddddddddddddddddd")
    if not back:
        center(18, "vjjvvjjv", "jjvjjvjj", "jvjvvjvj")
    stamp(5, 18, "..dd", ".dsd", ".dsd", "dssd", "dstd", "dstd", ".dd", mirror=True)


def _high_collar(stamp, center, side, back, style):
    """Closed jacket with a raised collar, fitted sleeves and full trousers."""
    if side:
        center(25, "dlllllld", "dlllllld", "dklklld.", "dklklld.", "dkkfffd.", "dfdfFFfd", "dddddddd")
        center(16, "dkkkkkkd", "djjjjvJd", "dJjjjjjjd.", "djjjjjjjvd", "djjjjjjjvd",
               "dvjjjjjjvd", "dkjjjjjjvd", "dvjjjjjjvd", "djjjjjjjjd", "dkkkkkkkkd", "dddddddddd")
        stamp(9, 18, ".ddd", "dJjjd", "djjvd", "djjvd", "dvjvd", "djjvd", "dkkkd", "dstd", ".dd")
        return
    center(25, "dlllllllllld", "dllllkklllld", "dlllkkkkllld", "dllkd..dklld",
           "dkkfd..dfkkd", "dfFffd..dffFfd", "dddddd..dddddd")
    center(16, "dddddddddd", "dJjjjjjjvd", "ddjjvvvvjjdd", "dJjjjjjjjjvd",
           "djjjjjjjjjvd", "djjjjjjjjjvd", "dvjjjjjjjvvd", "dkjjjjjjjvkd",
           "dvjjjjjjjjvd", "dkkkkkkkkkkd", "dddddddddddd")
    if not back:
        stamp(10, 17, "jjJv", "vvkj", ".kJ", ".kv", ".kv", ".kv", ".kv", ".kv")
        if style == 1:
            stamp(13, 18, "jjy", "Jk")
        elif style != 2:
            stamp(8, 21, "v", ".v", "j", "v", mirror=True)
    stamp(4, 18, "..dd", ".dJj", "djjv", "djjv", "dvjv", "djjv", "dkkk", "dsst", ".dd", mirror=True)
    if style == 1:
        stamp(3, 19, "..dJ", ".djj", "djvv", "djvk", ".djj", "..dk", mirror=True)


def _clothing(stamp, center, gear, side, back, near, suit, style):
    if gear.get("pants"):
        if side:
            center(26, "dZlllllld.", "dZlllllZd.", "dZZlllZZd.", "dZZZddZZd.")
        else:
            center(26, "dZlllllZZlllllZd", "dZlllllZZlllllZd", "dZlllZddZlllZd",
                   "dZZZZd..dZZZZd")
    if suit == "hoodie" and gear.get("pants"):
        if side:
            stamp(7, 17, ".dqqjd", "dqjjjv", "dvvvkd", "..dqqjd", "..djvvd", "..dnnnd", "..dnNnd",
                  "..dJJJd", "...dvd")
        else:
            center(17, "dqqjjkttkjjqqd", "djjqjjkkjjqjjd", "djvjvjjjjvjvjd")
            center(20, "jvqjjJqjvj", "vqjjjJjjqv", "qjjjjJjjjv", "qjjjjJjjjv", "vjjjjJjjjv",
                   "vjjvjJvjvjvv", "djjvdvvdkjjd")
            stamp(3, 18, "..ddq", ".dqjj", "dqjjv", "dvjvk", "dnnnN", "dnnN", ".dJJd", "..dd", mirror=True)
            if style == 1:
                stamp(2, 19, "..dqj", ".dqjj", "dqjvk", "dnnnN", "dnnN", ".dJJd", "..dd", mirror=True)
    if gear.get("bag"):
        if side:
            if near:
                stamp(12, 18, "n", "Nn", ".Nn", "..Nn")
                stamp(13, 22, "dddddd", "dBBnnd", "dnnnnd", "dNNyNd", "dnnJnd", ".dddd")
            else:
                stamp(16, 22, "ddd", "dnd", "dnd", "dNd", "dnd", ".d")
        elif back:
            stamp(7, 18, "nN", ".nN", "..nN", "...nN", "....nN", ".....nN", "......nN", ".......nN")
            stamp(17, 23, "nd", "nd", "Nd", "nd", "dd")
        else:
            stamp(12, 17, "....Nn", "...Nn", "..Nn", ".Nn", "Nn")
            stamp(5, 21, ".dddddddddd", "dBBnnnnnnnNd", "dnnnnnnnnnNd", "dNNyyNNNNNNd",
                  "dnnJJnnnnnNd", ".dddddddddd")


def _headgear(stamp, center, gear, side, back, style):
    if gear.get("hat"):
        # Negative rows extend into the extra headroom, without moving the eyes.
        center(0, "dddddddd", "ddccccccccdd", "dVVVccccccccCd", "dVVccccccccccCCd",
               "dVcccccccccccCCd", "dJccccccccccccCJd.", "dJyJJccccccJJJyJd.")
        if side:
            stamp(3, -8, "..dd", "..dVd", "..dVcd", "..dVccd", "...dVccd", "...dVccCd",
                  "....dVccCd", "....dVcccCd", ".....dVcccCd", ".....dVccccCd", "......dVccccC")
            stamp(11, -6, "dd", "dcd", "dccd", "dCccd", "dCccd", "dCccCd", ".dcccCd", ".dcccCd", ".dcccC")
        elif style == 0:
            stamp(4, -8, ".....dd", "....dVd", "...dVVd", "..dVVcd", ".dVVccd", "dVVcccCd",
                  "dVccccCd", "dJccccCd", "dJcccccC", "dJcccccC", ".dJcccc", "..Jcccc")
            stamp(11, -6, "........ddd", ".....dddVcd", "...ddVVccJd", ".ddVccccJd",
                  "dVcccccJd", "dccccJJd", "cccJJJd", "cJJccc", "Jcccc")
        elif style == 1:
            stamp(0, -7, ".dd", ".dVdd", ".dVVcdd", "..dVcccd", "..dVccccd", "...dVcccCd",
                  "...dJVcccCd", "....dJVccCd", "....dJVcccC", ".....dJccc", "......dJcc", mirror=True)
        else:
            stamp(3, -8, "...dd", "..dVcd", "..dVcd", ".dVccd", ".dVccCd", ".dVccCd",
                  ".dVccCd", ".dJcccCd", "..dJcccC", "..dJcccc", "...dJccc", "....Jcc", mirror=True)
    goggles = gear.get("goggles")
    if goggles:
        center(4, "dddddddddddddddddd", "dNNNNNNNNNNNNNNNNd", "dddddddddddddddddd")
        if not back:
            lens = ("..ddd", ".dRRgd", "dgwgwGd", "dgguggd", "dGwgwgd", ".dGGGd", "..ddd") if goggles == "cross" else (
                "..ddd", ".dRRgd", "dguuggd", "dguggGd", "dgggGGd", ".dGGGd", "..ddd")
            stamp(14 if side else 4, 1, *lens, mirror=not side)


def _wheel(stamp, side):
    # A compact wheel and draped cloth, behind the character and clear of the face.
    x = 17 if side else -8
    stamp(x, -5, "....ddddd", "..ddxXXxxdd", ".dxXd.d.dxXd", ".dxdx.d.xdxd", "dXd.xx.xx.dxd",
          "dxd..xxx..dxd", "dxdxxXyXxxdxd", "dxd..xxx..dxd", "dxd.xx.xx.dxd", ".dxdx.d.xdxd",
          ".dxxd.d.dxxd", "..ddxxxxxdd", "....ddddd")
    if side:
        stamp(19, 2, *(["...dxd"]*12), "..dxd", "..dxd", ".dxd", ".dxd",
              "dxd", "dxd", "dJd", "dxd", "dxd", "dxd", ".d")
        stamp(20, 0, "....duud", "...duuud", "..duuZud", ".duuZud", "duZZud", "dZZud", "ddd")
    else:
        for row in range(25):
            stamp(-3+min(5, row//2), 2+row, "dJd" if row in (18, 24) else "dxd")
        stamp(3, 27, "d")
        stamp(-3, 1, "duud", "duuud", ".duuud", ".dZuuud", "..dZuuud", "...dZZZud", "....dddd")


def _windswept(stamp, center, back, fringe, style):
    """Overlapping tufts with short, exposed temples and a tapered nape."""
    stamp(1, 0,
          ".........dd....d",
          ".....dd.dLhd.ddhd",
          "......dhdLhhhhhHdddd",
          "...dddhLhLLhhhhhhHd",
          "..dLhhLLhhhhhhLhhhHd",
          "....dLhLhhLLhhhLhhhdd",
          "..ddLhLhLPhhhhLhhhHd",
          ".dhLhhLhhhhLhhhhhhHhd",
          "..dhhHhhLhhhhHhhhhHddd",
          ".dhhHhhHhhhhHhhhHHhd",
          "..dHHhHHHHHHHHhHHDhd",
          "...dHDHHHHHHHHHHHdd",
          "..dHHHDHHHHHHHHDHhd")
    if style == 1:
        stamp(0, 4, ".ddd", "..dLh", "..dLhL", ".dLhh", "dLhhH", ".ddH")
        stamp(18, 2, "..dd", ".dhd", "hhHd", "hhHhd", "hHddd")
    if back:
        center(10, "dhhhHhhhhHHhhhHhhd", "dhHhhHhhHHhhHhHHDd", "dHHhHHhHhHHHhHDd",
               "dHHDHHHHDHHDHDHd", "dHDDHDDHDDHDdd", "ddDdDDddDd", "dd.dd.dd")
        return
    center(9, "dhHttttttttttttHHd", "dHHtsssssssssstHDd", "dHtsssssssssstHd",
           "dtssssssssssssd", "ddtsssssssssstdd", "dtsssssssssd", "dtsssssssd", "ddttttdd")
    if fringe == "straight":
        stamp(6, 7, "hhhLhhhLhhhhh", "hHHhHhhHhhHhH", "HDtHHDhHtHHD", "....tHD")
    elif fringe == "parted":
        stamp(5, 7, "hhLhhhhLhhhhhH", "hHhhhHHhhhHhhH", "HhhHDt.DhHDhHD", "hHt.....HD.HD", "H")
    else:
        stamp(5, 7, "hLhhhhhLhhhLhH", "hhHhhhHhhHhhHh", "hHhhHHhhHtHhhH", "H.HD.DhH..DH.H", ".....HD")


def _profile(stamp, hair, fringe, eye, ornament, style, tuft, tall):
    """Right-facing head. Anchor the eye and chin to the front view's rows."""
    # Offset the crown toward the nape. The fringe projects past the cheek,
    # which stays flush from the forehead to the start of the jaw.
    stamp(3, 1,
          ".....ddddddd",
          "...ddLLhhhhHdd",
          "..dLLLhhhhhhhHd",
          ".dLLhhhLhhhhhHhd",
          ".dLhhLLLhhLhhhHhd",
          ".dhhLLPPPLhLLhhHd",
          "dLhLLhhhhhhhhhhHd",
          "dhhhhHhhhhhHhhHHd",
          "dhhhHhhHhhhDtttHd",
          "dhhHhhHhhHttssssd",
          "dhHhhHhhHDssssssd",
          "dHhhHHhHHDssssssd",
          ".dhHHhHHHstrrsssd",
          ".dHhHDdHDtsssbsd",
          "..dHddDdtsssssd",
          "...dd.ddttdddd")
    if fringe == "straight":
        stamp(11, 8, "hhhHHhhHd", "hHDttttHd", "HDt")
    elif fringe == "parted":
        stamp(11, 8, "hhHhhHhhHd", "hHDtttDHd", "HDt")
    else:
        stamp(11, 7, "hhhhhHhhHd", "hhHHhhHHDd", "hHDttttHd", "HDt")

    # Different cuts end at different heights behind the ear and at the temple.
    if hair in ("long", "bob"):
        stamp(3, 11, "dhhhHhhHhH", "dhhHhhhHhH", "dhhHhhHHhD", "dhHhhHHDHd",
              "dhHhHHHDd", "dHHhHDDd")
        if hair == "bob":
            stamp(3, 16, "dHHHHDdd", ".dHHdd", "..dd")
    else:
        stamp(8, 10, "HhhHh", "HHHhH", "DtsHH", "DstHD", "HDdHd")
        if hair in ("short", "fluffy"):
            stamp(3, 9, "dhhhHhh", "dhhHhhH", "dHhhHH", "dhhhHD", "dhHHHD",
                  "dHHdHD", ".ddHDd", "...ddd")
    if hair == "fluffy":
        stamp(1, 0, "........dd...d", ".....dd.dLdddhd", "......dhhLhLhhHdd", "...ddhhLhLh",
              "..dLhLhhhL", "...dLLhLhh", "..dhhLhL", ".dLhLhh", "..dhhhH",
              ".dhhhH", "dhhHH", ".dHHh", "..dHh")
        stamp(15, 3, "hdd", "hHhdd", "hLhd", "hhhHdd", "hhHHd", "hHhHhd", "HttHd")
        if style == 1:
            stamp(0, 5, ".dd", "..dLh", ".dLh", "dLhh", ".ddh")
    elif hair == "spiky":
        stamp(1, 0, "........dd", ".....dddLhddd", "......dLhLLhhh", "..ddddLhLLh",
              "...dLhhhhhh", ".ddhhLLL", "..dhLLP", ".dhhhH", "dHhhH", ".ddH")
    elif style == 1 and hair in ("short", "bob", "long"):
        stamp(2, 6, ".dLLh", "dLhhh", "dhhHH", "dHhhh", "dHhhH", ".dHh")
        if hair == "short":
            stamp(2, 12, ".dHhh", "dHhhH", ".dHHd", "..dd")
    if tuft:
        stamp(13, 0, "...d", "dddhd", "hhdH", "hhH")

    stamp(14, 10, *{"soft": ("ddd", "due", "deE"), "round": ("ddd", "due", "dEe"),
                    "calm": ("ddd", "due", "eeE")}[eye])
    if tall or hair == "fluffy":
        stamp(13, 13, "sss")
    if ornament == "glasses":
        stamp(10, 9, "...aaaaaa", "...a....a", "aaaa....a", "...a....a", "....aaaa")


def _figure(a, direction, fringe, eye, ornament, *, costume, style, ornament_side, gear, near,
            buns, tuft, fluffy, tall):
    pad = 8 if gear.get("prop") else 0
    top = 8 if gear.get("hat") or pad else 0
    grid = [["."] * (24+2*pad) for _ in range(32+top)]
    side, back = direction == "right", direction == "up"
    hair, suit = "fluffy" if fluffy else a["hair_style"], a["outfit_style"]

    def stamp(x, y, *rows, mirror=False):
        for dy, row in enumerate(rows):
            for dx, key in enumerate(row):
                if key != ".":
                    grid[top+y+dy][pad+x+dx] = key
                    if mirror:
                        grid[top+y+dy][pad+23-x-dx] = key

    def center(y, *rows):
        for n, row in enumerate(rows):
            stamp((24-len(row))//2, y+n, row)

    if gear.get("prop"):
        _wheel(stamp, side)
        if back:
            for row in grid:
                row.reverse()
    if hair == "twin":
        stamp(0, 4, "..ddd", ".dLhhd", "dhLhhHd", "dPPHhHd", "dLLhhHd", "dLhhHHd",
              "dhhhHDd", "dhhHHDd", ".dhHDd", ".dhHDd", ".dhHDd", "dLhHDd", "dLhhHd",
              "dhhhHDd", ".dhhhHd", ".dHhhHd", "..dhHDd", "..dHHDd", ".dHDdd", ".ddd", mirror=not side)
    if side and hair == "long":
        stamp(3, 12, "dhhhHhhHHDd", "dhhhHhhHHDd", "dhhhHHhHHDd", "dhhhHHhHHDd",
              "dhhHHhhHDd", "dhhHHhhHDd", "dhhHHhHDd", "dhhHHhHDd", "dhhHHhHDd",
              "dhhHHhHDd", "dhHHHHDDd", "dHHHDHDd", ".dHDdDd", ".ddd.d")
    elif not side and hair in ("long", "bob"):
        height = 16 if hair == "long" else (6 if style is not None else 9)
        stamp(3, 9, *(["dhhHHHHHHHHHHHHhhd"]*height), ".dHDDDDDDDDDDDDHd", "..dddddddddddddd")
    if hair == "long" and gear:
        stamp(0, 15, "...dLh", "..dLhH", "..dLhh", ".dLhHH", ".dLhHH", "dPLhHH", "dLhhHD",
              "dhhHDd", "dHHDd", ".ddd", mirror=not side)
    if hair == "ponytail" and not back:
        stamp(0, 4, "..ddddd", ".dLLhhhd", "dLhhHaaa", "dhhHDddd", "dhhHDd",
              "dLhHDd", "dhhHd", "dhhHd", "dHhHd", ".dhHDd", ".dhhHd", "..dHHd", "..dHDd", ".dDDd", ".ddd")

    # All costumes use the same floor line and hip and shoulder anchors.
    if side:
        stamp(10, 16, "dtttd", "dtttd")
    if costume == "highcollar":
        _high_collar(stamp, center, side, back, style)
    elif costume == "layered":
        _open_coat(stamp, center, side, back, style)
    elif costume == "gown":
        _long_dress(stamp, center, side, back, style)
    elif costume:
        _mantle(stamp, center, side, back, costume, style)
    elif side:
        center(25, "dllllldd", "dlllllld", "dkdllddd", "dldllldd", "dfdfffd.", "dfdffFFd", "dddddddd")
        center(16, "dddddddd", "dqjjjjkd", "dqjjjjjkd.", "djjjjjjikd", "djjjjjjikd",
               "dkjjjjjikd", "dkjjjjjjkd", "dkjjjjjjkd", "dkjjjkkjkd", "dkkkkkkkkd", "dddddddddd")
        if suit == "dress":
            center(23, "dkqjjkjjqjkd", "dkjjqkjqjjkd", "dIiiiiiiiiId", "dddddddddddd")
        elif suit == "hoodie":
            stamp(5, 17, "dqqqjk", "dkjjkd", ".dkdd")
        stamp(9, 19, ".ddd", "dqjjd", "dqjjd", "djjkd", "djjkd", "dkikd", "dstd", ".dd")
    else:
        center(25, "dlllllllllld", "dlllkddkllld", "dlild..dlild", "dllld..dllld", "dfffd..dfffd",
               "dFFffd..dffFFd", "dddddd..dddddd")
        if suit == "dress":
            center(16, "dddddddd", "dqiIIiqd", "dqiiJJiijd", "dqjJyyJjkd", "djkyJJyjkd",
                   "dkkqkkqkkd", "dkqjkjjkjqkd", "djqjkqjqkjqjkd", "dIiiIiiIiiIiId", "dddddddddddd",
                   "dttsd..dsttd", "dsisd..dsisd")
            stamp(4, 18, "..dd", ".dqj", ".dij", "dijk", "dqkd", "diid", "dstd", ".dd", mirror=True)
        elif suit == "hoodie":
            center(16, "dddddddddddd", "dqqjjkIIkjqqkd", "dqjkkqiiqkkjkd", "dqqjjkqqkjjjkd",
                   "djjkqiqjiqjjkd", "dkjdjijjijkkkd", "dkkdjJjjJjdkkd", "dkkdjqkkqjdkkd",
                   "dkkjjjjjjkkd", "dkjkkkkkkjkd", "dddddddddddd")
            stamp(4, 19, ".dd", ".dqj", "dqjj", "dqjk", "djjk", "djjk", "dkkd", "dstd", ".dd", mirror=True)
        else:
            center(16, "dddddddd", "dqittijd", "dqjiIIiijd", "djqiiJJiijkd", "djjqiJJiqjkd", "djjjkiikjjkd",
                   "djjkjyykjjkd", "djkqjkkjqjkd", "dqjyjkkjyjkd", "dkkkllllkkkd", "dddddddddddd")
            if suit == "jacket":
                stamp(9, 18, "qiiiik", "qiiiik", "qiiiik", "qiiiik", "qiiiik", "qiiiik", "JIIIIk", "kllllk")
            stamp(5, 19, ".dd", "dqj", "dqj", "djk", "djk", "dJk", "dstd", ".dd", mirror=True)
        if back:
            center(17, "qjjjjjjk", "qjjjjjjk", "qjjjjjjk", "qjjjjjjk", "qjjjjjjk")
            if suit != "dress":
                center(22, "qjjjjjjk", "qjjjjjjk", "kjjjjjjk", "kkkkkkkk")
            if suit == "hoodie":
                center(17, "qkkkkkkq", "qjjjjjjk", "kqjjjjkk", ".kkkkkk.")

    if not costume and style is not None:
        if style == 1:
            if side:
                stamp(6, 18, ".dqq", "dqjj", "dkjj", "dkjj", ".dkj")
            else:
                stamp(3, 18, "..ddq", ".dqjj", "dqjjk", "djjjk", "dvjjk", "dJjJd",
                      ".dstd", "..dd", mirror=True)
                if suit == "dress":
                    center(24, "dqjjvjjvvjjvjjqd", "dJJJJJJJJJJJJJJd", "dddddddddddddddd")
        elif style == 2:
            if side:
                stamp(9, 20, "djjjd", "djjvd", "djjvd", "dJJJd")
            else:
                center(18, "qjjjjjjv", "qjjjjjjv", "vjjjjjjv", "vjjjjjjv", "vjjjjjjv")
                if not back:
                    center(18, "qiiJiiq.", "jiJJij", "jjJJjj")
                center(24, "JJJJJJJJJJ")
        elif not side and not back and suit in ("dress", "uniform"):
            center(18, "qiJJiq", "iJyyJi", "ijJJji")

    _clothing(stamp, center, gear, side, back, near, suit, style)
    if side and gear.get("prop"):
        stamp(15, 18, "....dd", "..ddssd", ".dqjstd", "djvddd", ".dd")
    if not side and hair != "fluffy":
        center(1, "dddddd", "ddLLLhhhdd", "dLLLLLhhhhhd", "dLLLLhhhhhHhhd", "dhhLLhhhhhhhhHhd",
               "dPPLPhhLhhLLhhHd", "dLLLhhLhhLhhhhhhHd", "dLhhhhhhhhhhhhhHHd")
    if not side and hair == "spiky":
        stamp(1, 0, ".............dd", "......dd...ddLd", "......dLdddhLhdddd",
              "...dddLhLLhhhLhhHd", "....dLhhLhhhhhhhHd", "..ddhLLLhhLhhhHhhHd",
              ".dLhPPPLhhLhLhhhhhHd", "..dLhhLhhhhhhHhhHHddd", "..dhhhhHHhhhHHhhHHhd")
    if not side and hair == "fluffy":
        _windswept(stamp, center, back, fringe, style)
    elif back:
        center(9, "dhhhhhhHhhhhhhhhHd", "dhhhHhhhhhhhHhhhHd", "dhhHhhhhHhhhhHhhHd",
               "dhhHhhhHhhhhhhHHHd", "dHHHhhHhhhHhhHHHHd", "dHHHHhhHhhhHHHHd",
               "ddHHHHHHHHHHdd", "dddddddddd")
        if hair == "long":
            center(13, *(["dhHhhHhhHhhHHhHHHd"]*10), "dHHhHHhHHHHhHHHHHd", ".dHHdHHHddHHDdHHd.", "..dd.ddd..ddd.dd..")
        if hair == "ponytail":
            center(6, "dddddd", "daaaad", "dhLLhhd.", "dLhhhHhd", "dhhhHhHd",
                   *(["dhhHHHHd"]*6), "dHHHHd", "dHHd", "dd")
    elif side:
        _profile(stamp, hair, fringe, eye, ornament, None if gear.get("hat") else style, tuft, tall)
    else:
        if tall and hair == "short":
            center(9, "dhhHttttttttttHhHd", "dhHtssssssssssthHd", "dHtsssssssssstHd",
                   "dtssssssssssssd", "ddtsssssssssstdd", "dtsssssssssd", "dtsssssssd", "ddttttdd")
        else:
            center(9, "dhhHttttttttttHhHd", "dhHtssssssssssthHd", "dhHsssssssssssshHd",
                   "dhHsssssssssssshHd", "dLHtsssssssssstHhd", "dhHdssssssssdHHd", "dHhdssssssdHhd", "dddbttttbddd")
        if fringe == "straight":
            center(8, "dLhhhHHhhHhhHHhhHd", "dhhHHDDHHDHHDHHHHd")
        elif fringe == "swept":
            center(8, "dhhhhHHhhhHHhhHHhd", "dhhhHDtHhhHDtDHhHd")
            stamp(10, 10, "HHd", "Dt")
        else:
            center(8, "dLhhhHDhhHhhDhhHHd", "dhhHDttDHhDttDHhHd")
            stamp(11, 10, "Dd", ".t")
    if not side and not back:
        if tall or fluffy:
            stamp(7, 10, *{"soft": ("ddd", "due", "deE"), "calm": ("ddd", "due", "eeE"),
                           "round": ("ddd", "ued", "Eed")}[eye], mirror=True)
            stamp(6, 13, "tss", mirror=True)
            stamp(11, 14, "bb" if eye != "soft" else "sb")
        else:
            if style is None:
                stamp(7, 10, *{"soft": ("ddd", "due", "deE"), "calm": ("...", "ddd", "dee", ".E."),
                              "round": ("ddd", "ued", "Eed")}[eye], mirror=True)
                stamp(6, 13, "rr", mirror=True)
            elif gear.get("hat"):
                stamp(7, 10, *{"soft": ("ddd", "due", "deE", "rr"), "calm": ("ddd", "due", "dEe", "rt"),
                              "round": ("ddd", "ued", "Eed", "rr")}[eye], mirror=True)
            else:
                stamp(7, 10, *{"soft": ("ddd", "due", "deE"), "calm": ("ddd", "due", "eeE"),
                              "round": ("ddd", "due", "dEe")}[eye], mirror=True)
                stamp(6, 13, "tr", mirror=True)
            stamp(11, 14, "br" if style == 0 and not gear.get("hat") else ".b" if eye == "calm" else "bb")
            if style == 0 and gear.get("hat"):
                stamp(11, 15, "rr")
        if ornament == "glasses":
            stamp(5, 9, ".aaaaa", "aa...aa", ".a...a", ".a...a", "..aaa", mirror=True)
    if not side and style is not None and not gear.get("hat"):
        if hair in ("short", "bob", "long"):
            # Highlights follow the hair in clusters, with a clear gap above each eye.
            center(4, "dLhhLhhhhhhhHd", "dLLLLhhhhhhhHHHd", "dPLPPhhhLLhhhHHd",
                   "dLhhLhhhhhhhhhhHHd")
            if style == 1:
                stamp(2, 7, "dLh", "dLh", "dhH", "dhH", "dHh", ".dH", mirror=True)
            if hair in ("short", "bob") and not back and not (hair == "short" and tall):
                stamp(3, 10, "dhHt", "dhHs", "dhHs", "dHHt", "dHHd", ".dHd", "..d", mirror=True)
                if hair == "bob":
                    stamp(3, 14, "dhHHD", "dhHDd", "dHDd", ".dd", mirror=True)
                elif style != 2:
                    stamp(3, 14, "dHdt", "dDds", ".dd", mirror=True)
            if tuft:
                stamp(13, 0, "...d", "dddhd", "hhdH", "hhH")
    if costume == "highcollar":
        if side:
            stamp(13, 15, "....dd", "..dJJd", "dJvvd", "kvjd")
        elif not back:
            stamp(6, 15, "dd", "dJjd", ".djvJk", "..dkvv", mirror=True)
    if buns:
        stamp(0, 1, "..ddd", ".dLLhd", "dPLhhHd", "dLhhhHd", "dhhhHHd", ".dHHDd", "..ddd",
              mirror=not side)
        stamp(0, 12, "..dhH", "..dLh", ".dHhD", ".dLhd", "dhHd", "dHLd", "dhHd", "dHLd",
              "dhHd", "dHLd", ".dHd", ".dAd", ".dhd", "..d", mirror=not side)
    _headgear(stamp, center, gear, side, back, style)
    if hair == "twin":
        stamp(1, 4, ".dd", "dyAd", "dwya", ".dyd", "..d", mirror=not side)

    def pin(x, y, *rows):
        if not side and ornament_side == "left":
            for dy, row in enumerate(rows):
                stamp(24-x-len(row), y+dy, row[::-1])
        else:
            stamp(x, y, *rows)

    if ornament == "bow":
        pin(1 if back else (8 if side else 14), 1, ".ddd..ddd", "daAad.daad", "daaadAdaAd", "daaayyaaAd", "daaAyyaaAd", "dAAdJJdAAd", ".dd.d..dd")
    elif ornament == "ribbon":
        pin(2 if back else (8 if side else 15), 2, "..AA", ".AuaA.A", ".AaAJAaA", "..JwaAJ", ".AaJJA",
            "AaA.AaA", ".A..JaA", "....AJ", ".....A")
    elif ornament == "headband":
        if side:
            stamp(10, 1, "..ddd", "..Aaa", "..AaA", "..AaA", ".AaA", ".AaA", "AaA", "AaA", "AA", "A")
        else:
            center(5, "daaaaaaaaaaaaaad", "dAAAAAAAAAAAAAAd")
    elif ornament == "ears":
        if side:
            stamp(7, 0, "dd...dd", "dhd..dHd", "dhrd.dHHd", "dhrrdHHHd", "dhhhhd")
        else:
            stamp(3, 0, ".dd", ".dhd", "dhrhd", "dhrrhd", "dhhhhd", mirror=True)
    elif ornament in ("star", "clip"):
        pin(3 if back else (11 if side else 15), 5, *(
            ("..A..", ".AaA.", "AawaA", ".aaa.", ".A.A.") if ornament == "star" else ("..aa", ".aa.", "aa..")))
    elif ornament == "shades" and not back:
        if side:
            stamp(10, 10, "....ddddd", "dddddKMMd", "....dMMMd", ".....ddd")
        else:
            stamp(5, 10, ".ddddd", "ddKMMdd", ".dMMMd", "..ddd", mirror=True)
    if tall:
        # Extend fabric and trouser rows below the shoulders. Every direction
        # keeps the same eye, hand and foot anchors, including carried items.
        for y in (28, 27, 23, 21):
            grid.insert(top+y, grid[top+y])
    return ["".join(row) for row in grid]


def build(a, fringe="", eye="", ornament="", variant=0, *, costume="", side="right",
          silhouette=False, consistent=False, gear=None, gear_colors=None, buns=False, tuft=False,
          fluffy=False, tall=False):
    gear = gear or {}
    gear_colors = gear_colors or {}
    hair = a["hair_style"]
    fringes, eyes = ["parted", "straight", "swept"], ["soft", "round", "calm"]
    default = 2 if hair in ("spiky", "short") else (1 if hair in ("bob", "long") else 0)
    def choose(options, value):
        return options[((options.index(value) if value in options else default) + variant) % len(options)]
    colors = palette(a)
    if silhouette and not gear.get("hat"):
        colors.update(L=mix(a["hair_color"], "#ecf2ff", .16), P=mix(a["hair_color"], "#fff8ee", .36),
                      e=a["eye_color"], E=mix(a["eye_color"], "#fffafa", .35),
                      r=mix(a["skin"], "#ed6876", .38))
    if silhouette or costume or gear:
        colors["v"] = mix(a["outfit_color"], "#44375d", .20)
    if gear:
        hat = gear_colors.get("hat_color", a["outfit_color"])
        goggles = gear_colors.get("goggle_color", "#97402c")
        bag = gear_colors.get("bag_color", "#754733")
        ink = colors["d"]
        colors.update(c=hat, C=mix(hat, ink, .26), V=mix(hat, "#fff6e1", .38),
                      g=goggles, G=mix(goggles, ink, .45), R=mix(goggles, "#ff884c", .36),
                      n=mix(bag, "#cc775a", .18), N=mix(bag, ink, .47), B=mix(bag, "#ffba78", .32),
                      Z=mix(a["legs_color"], ink, .22), x="#926340", X="#d29b59")
    if ornament == "shades":
        colors.update(K="#65738e", M="#171528")
    if costume == "highcollar" and max(ImageColor.getrgb(a["outfit_color"])) < 95:
        colors.update(k=mix(a["outfit_color"], "#070616", .68), d="#120e23",
                      v=mix(a["outfit_color"], "#9396ca", .17), F=mix(a["shoes_color"], "#a6b6cf", .28))
    if fluffy and min(ImageColor.getrgb(a["hair_color"])) > 186:
        colors.update(L=mix(a["hair_color"], "#c2ccf0", .4),
                      H=mix(a["hair_color"], "#535e8a", .36), D=mix(a["hair_color"], "#38345a", .6))
    ornament = ornament or a["accessory"]
    asymmetric = consistent and (ornament in ("clip", "star", "bow", "ribbon") or "bag" in gear or "prop" in gear)

    def view(direction):
        hidden = consistent and ornament in ("clip", "star", "bow", "ribbon") and direction == side
        rows = _figure(a, "right" if direction == "left" else direction,
                       choose(fringes, fringe), choose(eyes, eye), "none" if hidden else ornament,
                       costume=costume, style=variant if silhouette else None, ornament_side=side,
                       gear=gear, near=direction == "right", buns=buns, tuft=tuft, fluffy=fluffy, tall=tall)
        return [row[::-1] for row in rows] if direction == "left" else rows

    height = 40 if gear.get("hat") or gear.get("prop") else 32
    out = {"w": 40 if gear.get("prop") else 24, "h": height + (4 if tall else 0),
           "palette": colors, "outlined": True,
           **{key: view(key) for key in ("down", "right", "up")}}
    if asymmetric:
        out["left"] = view("left")
    if gear:
        # Hats increase canvas height without moving the ankle or the bag.
        out["walk_rows"] = 4
    return out
