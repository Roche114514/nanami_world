"""Shared valley terrain. All geography is persisted as ordinary engine tiles."""
import math
import random

WIDTH, HEIGHT = 64, 48
PLAZA = (28, 21, 35, 26)


def starter_sites(seed, development=False):
    """Doorsteps face the public lanes. Shops are suggestions, never reservations."""
    def lot(x, y):
        if seed % 2:
            x = WIDTH - x - 5
        return dict(ext_x=x, ext_y=y, ext_w=5, ext_h=4, door_x=x+2, door_y=y+3, entrance_side="south")
    if not development:
        return dict(home=lot(21+seed % 3, 19), cafe=lot(37+(seed//3) % 3, 19),
                    arcade=lot(34+(seed//9) % 4, 29))
    def north(x, y):
        return dict(lot(x, y), entrance_side="north", door_y=y)
    return dict(hut=north(19, 25), farm=north(40, 25), warehouse=lot(21, 29),
                kitchen=lot(39, 29), market=north(30, 35), home=lot(21+seed % 3, 19), cafe=lot(37+(seed//3) % 3, 19),
                arcade=lot(33+(seed//9) % 2, 29))


def generate(seed, development=False):
    rng = random.Random(seed)
    phase = rng.random()*math.tau
    tiles, heights, stairs = {}, {}, {}
    river = {}
    for y in range(HEIGHT):
        river[y] = round(11 + 3*math.sin(y*.19+phase) + 1.4*math.sin(y*.33))
        for x in range(WIDTH):
            # Two uneven wooded ridges, a spring-fed lake and a winding western stream.
            edge = min(x, y, WIDTH-1-x, HEIGHT-1-y)
            coast = 2.4 + math.sin(x*.44 + phase) + math.sin(y*.57) + rng.random()*1.6
            ridge = round(8 + math.sin(x*.28+phase)*2)
            elev = 2 if y < ridge else 1
            if y > 39 + round(1.8*math.sin(x*.25)):
                elev = 0
            if elev:
                heights[f"{x},{y}"] = elev
            lake = ((x-54)/5.2)**2 + ((y-14)/6.2)**2 + .15*math.sin(x+y*.65+phase)
            bank = abs(x-river[y])
            if bank <= 1 or bank == 2 and y % 10 < 6 or lake < 1:
                tile = "water"
            elif edge <= coast:
                tile = "wildwood"
            elif lake < 1.28 or bank == 2 and rng.random() < .5:
                tile = "sand"
            else:
                grove = math.sin(x*.54+phase) + math.cos(y*.6) + math.sin((x+y)*.29)
                tile = ("wildwood" if grove > (2.52 if 17 <= x <= 46 and 15 <= y <= 36 else 1.85)
                        else "flower_grass" if grove > 1.48 or rng.random() < .04 else "grass")
            tiles[x, y] = tile

    # The streets follow the valley floor, narrowing on the way to each bridge.
    for y in (18, 33):
        for x in range(4, 21 if y == 18 else 45):
            for yy in (y, y+1):
                tiles[x, yy] = "wood_floor" if abs(x-river[yy]) <= 2 else "cobble"
    for x in range(19, 60):
        offset = max(0, min(5, (x-44)//3))
        for y in range(23-offset, 25-offset):
            tiles[x, y] = "cobble"
    for y in range(18, 25):
        tiles[19, y] = tiles[20, y] = "cobble"
    for y in range(25, 35):
        x = 31 - min(3, (y-25)//2)
        tiles[x, y] = tiles[x+1, y] = "cobble"
    for x in range(28, 36):
        for y in range(21, 27):
            if x in (28,35) and y in (21,26):
                tiles[x, y] = "flower_grass"
            else:
                tiles[x, y] = "stone_tile"
    # Continuous steps across the two ridges, with flat, clear landings.
    for x in (19, 20, 39, 40, 51, 52):
        for y in range(1, HEIGHT):
            if heights.get(f"{x},{y-1}",0) != heights.get(f"{x},{y}",0):
                for yy in (y-1, y):
                    if tiles[x, yy] != "water":
                        stairs[f"{x},{yy}"] = "ns"
                        tiles[x, yy] = "cobble"
    # The river can enter from either side of the valley. Keep the central plaza
    # and its east/west entrances in sync with the mirrored road layout.
    if seed % 2:
        def mirror(grid):
            return {f"{WIDTH-1-int(key.split(',')[0])},{key.split(',')[1]}": value
                    for key, value in grid.items()}
        tiles = {(WIDTH-1-x, y): value for (x,y), value in tiles.items()}
        heights, stairs = mirror(heights), mirror(stairs)
    reserved = set()
    for lot in starter_sites(seed, development).values():
        for x in range(lot["ext_x"], lot["ext_x"]+5):
            for y in range(lot["ext_y"], lot["ext_y"]+4):
                tiles[x, y] = "grass"
                heights[f"{x},{y}"] = 1
                reserved.add((x,y))
    # Retain approach cells at the woodlot, quarry and roadside collection point.
    for x,y in (((26,28), (37,28), (27,25), (30,21)) if development else ()):
        if (x,y) != (30,21):
            tiles[x,y] = "grass"
        reserved.add((x,y))
    for x, y in ((27,23), (36,24), (25,26), (38,26), (30,20), (33,20)):
        tiles[x, y] = "flower_grass" if y != 23 and y != 24 else "cobble"
    return tiles, heights, stairs, reserved
