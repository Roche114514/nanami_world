"""Persistent outdoor workplaces. A patch has one location in every view of a town."""
from random import Random

from ..town_builder import _town_reachable_cells
from . import district

SOIL = ("grass", "flower_grass")
# item, yield, strikes, dawns before recovery. An intact trunk or boulder
# needs both hands until a cart has been made.
RESOURCES = {
    "tree": ("wood", 4, 3, 3), "pine": ("wood", 4, 3, 3), "timber": ("wood", 6, 4, 4),
    "rock": ("stone", 4, 3, 3), "boulder": ("stone", 6, 4, 4),
    "branch": ("wood", 1, 1, 1), "pebble": ("stone", 1, 1, 1)
}
HEAVY = ("timber", "boulder")


def area(row):
    return ((row["x"]+dx, row["y"]+dy)
            for dy in range(row.get("h", 1)) for dx in range(row.get("w", 1)))


def reserved(out):
    cells = {p for row in (*out["beds"].values(), *out["yards"].values()) for p in area(row)}
    cells.update((pile["x"], pile["y"]) for pile in out["piles"].values())
    return cells


def centres(out):
    return {key: (y["x"]+y["w"]//2, y["y"]+y["h"]-1) for key, y in out["yards"].items()}


def yard_blocks(out):
    # Keep the last row open on both sides of the loading sign.
    cells = set(centres(out).values())
    for yard in out["yards"].values():
        cells.update(area(dict(yard,h=yard["h"]-1)))
    return cells


def solid(node):
    return not node["due"] and node["kind"] not in ("pebble","branch")


def work_blocks(out):
    cells = yard_blocks(out)
    cells.update((r["x"],r["y"]) for r in out["nodes"].values() if not r.get("native") and solid(r))
    return cells


def planning_cells(s):
    """Tiles unavailable to buildings and roads, and obstacles for the walking preview."""
    out = s["outdoors"]
    obstacles = work_blocks(out)
    keep = reserved(out)
    assigned = set(out["focus"].values())
    assigned.update(t["resource"] for t in s["development"]["tasks"].values()
                    if t["phase"]=="start" and "resource" in t)
    for key in assigned:
        if key in out["nodes"]:
            keep.update(area(out["nodes"][key]))
    trees = {key for key,row in out["nodes"].items() if row["kind"] in ("tree","pine","timber")
             and not row["due"] and not row.get("native") and not row.get("edge")
             and (row["x"],row["y"]) not in keep}
    return keep | obstacles, obstacles, trees


def blanket(world, rid, s):
    """Keep existing and suggested doorways, road access and building plots clear."""
    from . import roaming
    sp = world["spaces"][rid]
    taken, solids = set(), set()
    for e in world["entities"].values():
        if e["space_id"] == rid and e["z"] == 0:
            taken.update(roaming.footprint(e))
            if e["solid"]:
                solids.update(roaming.footprint(e))
    for b in sp["buildings"]:
        taken.update(area(b))
        taken.add(district.front(b))
    for point in roaming.spots(world, s, rid):
        taken.update(roaming.footprint(point))
    project = s["development"]["project"]
    if project:
        taken.add(district.front(project["lot"]))
    for lot in s.get("sites", {}).values():
        taken.update(district.footprint(lot))
        taken.add(district.front(lot))
    taken.update((a["x"], a["y"]) for a in world["actors"].values() if a["space_id"] == rid)
    out = s.get("outdoors")
    if out:
        taken.update(reserved(out))
        taken.update((v["x"], v["y"]) for v in out["nodes"].values())
    reached = _town_reachable_cells(sp, district.CENTRE, solids)
    return {p for p in reached-taken if sp["tiles"].get(f"{p[0]},{p[1]}") in SOIL}


def find_patch(sp, free, goal, w, h):
    """Search by distance, with stable tie breaks across saves and Python versions."""
    gx, gy = goal
    for x,y in sorted(free, key=lambda p: (abs(p[0]+w//2-gx)+abs(p[1]+h//2-gy), p)):
        row = dict(x=x,y=y,w=w,h=h)
        if all(p in free for p in area(row)) and len({
                sp["elevations"].get(f"{u},{v}", 0) for u,v in area(row)}) == 1:
            free.difference_update(area(row))
            return row


def find_yard(sp, free, goal):
    # Reserve the foreground during generation. A tree immediately south of
    # the sign can obscure the entire loading area with its crown.
    for width,height,approach in ((6,4,3),(6,4,1),(4,3,2),(4,3,0)):
        patch = find_patch(sp,free,goal,width,height+approach)
        if patch:
            return dict(patch,h=height,level=1)


def make_bed(row, soil="grass", ripe=0):
    return dict(row, cells=[dict(stage=soil, ripe=ripe) for _ in area(row)])


def add_farm(world, rid, s):
    out = s["outdoors"]
    if "farm" in out["beds"] or "farm" not in s["development"]["built"]:
        return
    sp = world["spaces"][rid]
    b = next(b for b in sp["buildings"] if b["interior_space_id"] == s["development"]["built"]["farm"]["space_id"])
    free = blanket(world, rid, s)
    goal = (b["x"]+b["w"]//2, b["y"]+b["h"]//2)
    # Two separately assignable rows of eight. An existing crop belongs to
    # the first row only. Never mint a second harvest when upgrading a save.
    patch = find_patch(sp, free, goal, 4, 4)
    if patch:
        top, bottom = dict(patch, h=2), dict(patch, h=2, y=patch["y"]+2)
    else:
        top, bottom = (find_patch(sp, free, goal, 4, 2) for _ in range(2))
    if top:
        ready = s["development"]["crop"]
        out["beds"]["farm"] = make_bed(top, "wet" if ready else "tilled", ready)
        if bottom:
            out["beds"]["south"] = make_bed(bottom, "tilled")


def plant(out, key, x, y, kind, **kw):
    out["nodes"][key] = dict(x=x,y=y,kind=kind, cut=0, due=0, **kw)


def bank_steps(world, rid, s):
    """Connect the two ridges on the far side of the river to the bridge.

    The street generator puts steps along roads. No road crosses these two
    contours west of the river (east on a mirrored map). Pick a short open
    run at each crossing without touching trees, existing steps or buildings.
    """
    sp = world["spaces"][rid]
    out = s["outdoors"]
    avoid = reserved(out)
    for row in out["nodes"].values():
        avoid.update(area(row))
    for e in world["entities"].values():
        if e["space_id"]==rid and e["z"]==0:
            avoid.update(area(dict(e,w=e["footprint"][0],h=e["footprint"][1])))
    for b in sp["buildings"]:
        avoid.update(area(b))
    project = s["development"]["project"]
    if project:
        avoid.update(district.footprint(project["lot"]))
    tiles,stairs,heights = sp["tiles"],sp["stairs"],sp["elevations"]
    natural = (*SOIL,"sand","wildwood")
    crossings = {}
    for y in range(2,sp["height"]-2):
        for u in range(1,sp["width"]//4):
            x = sp["width"]-1-u if s["seed"]%2 else u
            first,second = f"{x},{y}",f"{x},{y+1}"
            pair = (tiles.get(first),tiles.get(second))
            if "water" in pair:
                break
            level = heights.get(first,0)
            if (level!=heights.get(second,0)+1 or (x,y) in avoid or (x,y+1) in avoid
                    or any(t not in natural for t in pair)):
                continue
            if first in stairs or second in stairs:
                crossings[level] = ((),())
                continue
            close = sum(tiles.get(f"{x},{j}")=="wildwood" or (x,j) in avoid for j in (y-1,y+2))
            score = (pair.count("wildwood"),close,abs(u-11),x,y)
            if level not in crossings or score<crossings[level][0]:
                crossings[level] = score,(first,second)
    for _,steps in crossings.values():
        for key in steps:
            if tiles[key]=="wildwood":
                tiles[key] = "grass"
            stairs[key] = "ns"


def install(world, rid, s):
    if not s.get("village") or "outdoors" in s:
        return
    camp = s["village"]["camp"]
    out = s["outdoors"] = dict(version=1, beds={}, nodes={}, yards={}, piles={}, serial=0,
                               pack={}, heavy={}, cart=False, water=16 if camp.get("bucket") else 0,
                               seeds=9 if camp.get("seed") else 0, focus={}, tools=1)
    if camp:
        x,y = camp["points"]["garden"]
        stage = dict(empty="grass", sown="sown", watered="wet", harvested="cut")[camp["plot"]]
        bed = make_bed(dict(x=x-1,y=y-1,w=3,h=3),stage,camp["ripe"] if stage=="wet" else 0)
        out["beds"]["garden"] = bed
        if stage in ("sown","wet"):
            first_wheat(bed, stage, camp["ripe"])
    sp = world["spaces"][rid]
    add_farm(world, rid, s)
    free = blanket(world, rid, s)
    mirror = s["seed"] % 2
    pos = lambda x: district.WIDTH-1-x if mirror else x
    rng = Random(s["seed"] + 72631)
    for job, centre in (("wood",(pos(46),32)), ("stone",(pos(73),27))):
        yard = find_yard(sp,free,centre)
        if yard:
            out["yards"][job] = yard
    # A planted ornamental avenue frames the square. Rural trees keep
    # their world entity and trunk footprint, even in their stump phase.
    for ent in world["entities"].values():
        x,y = ent["x"],ent["y"]
        if (ent["space_id"] != rid or ent["z"] != 0 or not {"tree","outdoor"} <= set(ent["tags"])
                or ent["traits"] or ent.get("business_asset") or 53 <= x <= 74 and 35 <= y <= 57):
            continue
        kind = "pine" if "松" in ent["name"] else "timber" if (13*x+7*y)%7 == 1 else "tree"
        plant(out,ent["entity_id"],x,y,kind,w=ent["footprint"][0],h=ent["footprint"][1],native=True)
    # Replace former painted stones with actual harvestable ground finds.
    def put(x,y,kind):
        if (x,y) in free:
            free.remove((x,y))
            plant(out,f"n{x}_{y}",x,y,kind)
            return True
        return False
    for x,y,kind in ((35,53,"rock"),(46,43,"branch"),(47,51,"pebble"),(39,38,"rock"),
                     (50,40,"rock"),(32,45,"branch"),(46,55,"boulder"),(49,53,"pebble"),
                     (47,43,"pebble"),(52,39,"branch"),(32,38,"pebble")):
        put(pos(x),y,kind)
    for job, (u,v) in centres(out).items():
        nearby = [(x,y) for x,y in free if 2<=max(abs(x-u),abs(y-v))<=10]
        nearby.sort()
        rng.shuffle(nearby)
        nearby.sort(key=lambda p: abs(p[0]-u)+abs(p[1]-v))
        group = []
        for x,y in nearby:
            if any(max(abs(x-a),abs(y-b)) < (3 if job=="wood" else 2) for a,b in group):
                continue
            n = len(group)
            kind = (("tree","pine","timber") if job=="wood" else ("rock","rock","boulder"))[n%3]
            if put(x,y,kind):
                group.append((x,y))
            if len(group) == 12:
                break
    wild = sorted((x,y) for x,y in free if not (36<=x<=92 and 33<=y<=60))
    rng.shuffle(wild)
    for i, (x,y) in enumerate(wild[:74]):
        put(x,y,("branch","pebble","rock","boulder","rock","pine")[i%6])
    bank_steps(world,rid,s)


def first_wheat(bed, stage, ready=0):
    """The original story's bag is worth four ears, including on migration."""
    for i,cell in enumerate(bed["cells"]):
        crop = i in (0,2,6,8)
        cell.update(stage=stage if crop else "tilled", ripe=ready if crop and stage=="wet" else 0)


def clear_ground(s, cells, removed=()):
    out = s.get("outdoors")
    if not out:
        return
    for key, node in list(out["nodes"].items()):
        if key in removed or not node.get("native") and (node["x"],node["y"]) in cells:
            del out["nodes"][key]
