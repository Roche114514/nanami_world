"""The large valley. All ground floors use the same grid as the street.

Only new development towns opt in. Older towns and the sandbox still use
valley.py. Geometry here is also sent to the construction preview.
"""
import math
import random

WIDTH, HEIGHT = 128, 96
CENTRE = (63, 48)
PLAZA = (60, 45, 67, 50)
LAMPS = ((57, 46), (70, 46))
NODES = dict(wood=(57, 42), stone=(70, 42), depot=(59, 46), trade=(68, 46))
DELTAS = {"south": (0, 1), "west": (-1, 0), "north": (0, -1), "east": (1, 0)}
SIZES = dict(camp=(5, 5), hut=(7, 6), home=(13, 11), market=(9, 5),
             farm=(9, 7), warehouse=(11, 9), kitchen=(11, 9), cafe=(9, 7), arcade=(11, 7),
             studio=(9, 7), hall=(11, 9), mill=(7, 6), bakery=(7, 6),
             sawmill=(7, 6), furniture=(7, 6))


def lot(x, y, side, size):
    """Rotate the footprint, then anchor the door on its street-facing edge."""
    dx, dy = DELTAS[side]
    w, h = size[::-1] if dx else size
    return dict(ext_x=x, ext_y=y, ext_w=w, ext_h=h,
                door_x=x+(w-1 if dx > 0 else 0 if dx else w//2),
                door_y=y+(h-1 if dy > 0 else 0 if dy else h//2),
                entrance_side=side)


def footprint(site):
    return {(x, y) for x in range(site["ext_x"], site["ext_x"]+site["ext_w"])
            for y in range(site["ext_y"], site["ext_y"]+site["ext_h"])}


def front(site):
    dx, dy = DELTAS[site["entrance_side"]]
    return site["door_x"]+dx, site["door_y"]+dy


def starter_sites(seed, wilderness, riverside=False):
    # The same high street serves both housing starts. An empty lot is a
    # suggestion, never a reservation after the map has been generated.
    sites = {}

    def street(key, cx, road_y, side, kind=None):
        w, h = SIZES[kind or key]
        x = cx-w//2
        if seed % 2:
            x = WIDTH-x-w
        sites[key] = lot(x, road_y-h if side == "south" else road_y+1, side, (w, h))

    street("home", 36 if wilderness and riverside else 49+(seed//2)%2, 47, "south", "camp" if wilderness else "home")
    street("arcade", 63, 45, "south")
    street("cafe", 75+(seed//4)%3, 47, "south")
    street("warehouse", 52, 48, "north")
    street("kitchen", 75, 48, "north")
    street("market", 63, 50, "north")
    street("hut", 51+(seed//6)%4, 59, "north")
    street("farm", 74+(seed//8)%3, 59, "north")
    street("studio", 52, 34, "south")
    street("hall", 74, 34, "south")
    street("mill", 36, 34, "south")
    street("bakery", 84, 34, "south")
    street("sawmill", 36, 48, "north")
    street("furniture", 91, 59, "north")
    return sites


def camp_points(seed):
    def point(x, y):
        return (WIDTH-1-x if seed % 2 else x, y)
    return dict(mayor=point(41, 48), friend=point(39, 47), fire=point(37, 48),
                garden=point(44, 45), well=point(46, 52), cart=point(52, 46))


def grove(seed):
    """Each tree has a removable two-tile trunk footprint like other generated trees."""
    for x, y, species in (
        (30,43,"sakura"), (32,39,"shade"), (36,39,"pine"), (43,39,"shade"), (46,39,"sakura"),
        (49,39,"pine"), (51,42,"shade"), (53,40,"shade"), (54,44,"sakura"),
        (31,51,"shade"), (33,55,"sakura"), (36,56,"pine"), (43,55,"shade"), (48,55,"sakura"),
        (29,39,"shade"), (20,43,"sakura"), (19,51,"shade"), (21,54,"sakura")
    ):
        yield WIDTH-2-x if seed%2 else x, y, species+"_tree"


def avenue(seed):
    """Plant the strips between the recommended lots, keeping their doors free."""
    for x, y, species in (
        (57,36,"sakura"), (60,36,"shade"), (67,36,"pine"), (72,37,"shade"),
        (63,36,"sakura"), (69,39,"sakura"), (81,37,"shade"), (83,40,"pine"),
        (82,44,"sakura"), (83,51,"shade"), (81,55,"sakura"), (62,56,"pine"),
        (65,56,"sakura"), (60,56,"shade"), (43,54,"sakura"), (44,50,"shade")
    ):
        yield WIDTH-2-x if seed%2 else x, y, species+"_tree"


def generate(seed, wilderness, riverside=False):
    """Reserve the street grid before adding highlands, water and woodland."""
    rng = random.Random(seed)
    phase = rng.random()*math.tau
    lots = starter_sites(seed, wilderness, riverside)
    reserved = set().union(*(footprint(site) for site in lots.values()))
    reserved.update(NODES.values())
    reserved.update(LAMPS)
    for site in lots.values():
        x, y = front(site)
        reserved.update((x+i, y) for i in (-1, 0, 1))
    # Leave enough room for the alternate rotation and new houses west and
    # east of the starter blocks. A line of trees cannot sever the main roads.
    reserved.update((x, y) for x in range(43, 85) for y in range(36, 58))
    if wilderness and riverside:
        reserved.update((WIDTH-1-x if seed%2 else x, y) for x in range(32, 54) for y in range(41, 54))
        for x,y,_ in grove(seed):
            reserved.update((x+i,y+j) for i in (0,1) for j in (0,1))
    streets = set()
    for x0, x1, y in ((7, 119, 47), (12, 92, 34), (36, 95, 58)):
        streets.update((x, j) for x in range(x0, x1+1) for j in (y, y+1))
    for x, y0, y1 in ((40, 19, 70), (86, 34, 60), (63, 58, 84), (63, 14, 34)):
        streets.update((i, y) for i in (x, x+1) for y in range(y0, y1+1))
    streets.update((x, y) for x in (58, 59, 68, 69) for y in range(47, 60))
    plaza = {(x, y) for x in range(60, 68) for y in range(45, 51)}
    # Mirror both sides of the street as a unit. The central plaza and the
    # two service alleys are symmetric, including their reserved approaches.
    if seed % 2:
        streets = {(WIDTH-1-x, y) for x, y in streets}
    # The trade post occupies one of the two alley shoulders.
    streets.difference_update(footprint(lots["market"]))
    heights, tiles, stairs = {}, {}, {}
    river = [round(21 + math.sin(y*.12+phase)*4 + math.sin(y*.27+phase)*1.5) for y in range(HEIGHT)]
    if wilderness and riverside:
        # A gentle bend puts the real bridge and water west of the first tent.
        for y in range(24, 72):
            t = min(1., (24-abs(y-48))/12)
            river[y] = round((1-t)*river[y] + t*(26+1.4*math.sin((y-47)*.27)))
    for y in range(HEIGHT):
        for x in range(WIDTH):
            u = WIDTH-1-x if seed % 2 else x
            ridge = round(17+4*math.sin(u*.09+phase)+2*math.sin(u*.22))
            elev = 2 if y < ridge else 0 if y > 77+round(4*math.cos(u*.16+phase)) else 1
            if elev:
                heights[f"{x},{y}"] = elev
            coast = min(x, y, WIDTH-1-x, HEIGHT-1-y)
            bank = abs(u-river[y])
            lake = ((u-105)/11)**2+((y-26)/8)**2+.11*math.sin((u+y)*.6+phase)
            noise = math.sin(u*.28+phase)+math.cos(y*.25)+math.sin((u+y)*.17+phase)
            if (x, y) in plaza:
                tile = "stone_tile"
            elif (x, y) in streets:
                tile = "wood_floor" if bank <= 3 else "cobble"
            elif (x, y) in reserved:
                tile = "grass"
            elif bank <= 1 or bank == 2 and y % 12 < 7 or lake < 1:
                tile = "water"
            elif bank <= 3 or lake < 1.23:
                tile = "sand"
            elif coast < 3+1.3*math.cos(x*.3)+rng.random()*1.6 or (
                    not (32 <= x < 96 and 24 <= y < 72) and noise+rng.random()*.6 > 1.83):
                tile = "wildwood"
            else:
                tile = "flower_grass" if noise > 1.8 or rng.random() < .045 else "grass"
            tiles[x, y] = tile
    # A two-cell stair run at each contour crossing, including in mirrored maps.
    for x, y in streets:
        if (x, y-1) in streets and heights.get(f"{x},{y-1}") != heights.get(f"{x},{y}"):
            for j in (y-1, y):
                stairs[f"{x},{j}"] = "ns"
    reserved.update(streets | plaza)
    # Leave two opposing cabin plots by the southern end of the promenade.
    # Decorative benches can overhang more than one tile. Apply this after
    # generating terrain to keep a seed's coast and ground cover stable.
    for x in (34, 42):
        for cell in footprint(lot(x, 63, "east", SIZES["hut"])):
            u, y = cell
            reserved.add((WIDTH-1-u if seed % 2 else u, y))
    return tiles, heights, stairs, reserved
