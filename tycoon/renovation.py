"""Transactional first-floor renovations. A submitted plan is a complete draft.

Only IDs of existing furnishings, product keys and coordinates come from the
page. The town owns the entities, floor dimensions, footprint, bill and every
functional binding. Storing a furnishing keeps its original ID and state.
"""
from . import interiors
from .state import Rejected, integer

# Product, blueprint, appearance, title, cost in G, unrotated footprint.
PRODUCTS = {
    "plant": ("plant", "plant", "阔叶盆栽", 12, 1, 1),
    "lamp": ("lamp", "lamp", "琥珀台灯", 16, 1, 1),
    "chair": ("cat_cushion", "chair", "软垫椅", 18, 1, 1),
    "crate": ("box", "crate", "木箱", 20, 1, 1),
    "writing": ("desk", "writing", "写字台", 36, 2, 1),
    "dining": ("desk", "dining", "餐桌", 36, 2, 1),
    "bookshelf": ("bookshelf", "bookshelf", "书柜", 42, 2, 1),
    "bench": ("sofa", "bench", "双人沙发", 60, 2, 2),
}
# Ornaments live on a separate half-cell grid and never affect walking.
ACCENTS = {"rug": ("织花毯", 4, 2), "flowers": ("花束", 1, 1),
           "clock": ("小座钟", 1, 1), "seedling": ("多肉", 1, 1)}
FLOORS = {"wood_floor": "橡木", "dark_wood": "胡桃木", "tatami": "榻榻米",
          "stone_tile": "石砖", "carpet_pink": "赤陶地毯", "carpet_blue": "靛蓝地毯"}
WALLS = {"canvas": "帆布", "cedar": "杉木", "cream": "奶油", "slate": "岩灰",
         "teal": "青绿", "indigo": "靛紫"}


def catalog():
    return dict(products={k: dict(name=n, price=p, design=d, footprint=[w,h])
                          for k,(_,d,n,p,w,h) in PRODUCTS.items()},
                accents={k: dict(name=n, w=w, h=h) for k,(n,w,h) in ACCENTS.items()},
                floors=dict(FLOORS), walls=dict(WALLS))


def cells(x, y, w, h):
    return {(i,j) for i in range(x,x+w) for j in range(y,y+h)}


def edit_locks(world, state):
    """Share reasons with the editor. Recheck on save, even while time is paused."""
    locks = {e["parent_id"][7:]: "存有物品" for e in world["entities"].values()
             if e["parent_id"].startswith("entity:")}
    for actor in world["actors"].values():
        if actor.get("resting_on_id") and actor.get("actor_status") != "missing":
            locks[actor["resting_on_id"]] = "正在使用"
    for shop in state.get("businesses", {}).values():
        if shop.get("queue"):
            room = state.get("rooms", {}).get(shop["space_id"])
            if room:
                for eid in room["slots"].values():
                    locks[eid] = "有顾客等候"
    p = state.get("activities",{}).get("programme",{})
    if p.get("started"):
        key = "hall" if p["kind"]=="concert" else "studio"
        for plan in state.get("rooms",{}).values():
            if plan["kind"]==key:
                for eid in plan["slots"].values():
                    locks[eid]="正在举办活动"
    return locks


def checked_tiles(room, tiles):
    if not isinstance(tiles, dict) or tiles.keys() != room["tiles"].keys():
        raise Rejected("装修草图没有覆盖整个房间。")
    walls = []
    for point,tile in tiles.items():
        if tile == "wood_wall":
            walls.append(list(map(int, point.split(","))))
        elif not isinstance(tile, str) or tile not in FLOORS:
            raise Rejected("请选择可用的地板或隔墙。")
    return sorted(walls)


def checked_accents(room, rows, door):
    if not isinstance(rows, list) or len(rows) > 64:
        raise Rejected("每间房最多摆放 64 件小装饰。")
    result, used = [], set()
    for row in rows:
        key = row.get("design") if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in ACCENTS:
            raise Rejected("未知的小装饰。")
        turns = integer(row.get("turns"), 0, 3)
        _, w, h = ACCENTS[key]
        if turns % 2:
            w,h = h,w
        u = integer(row.get("u"), 0, room["width"]*2-w)
        v = integer(row.get("v"), 0, room["height"]*2-h)
        pixels = cells(u,v,w,h)
        if pixels & used or any((x//2, y//2) == door or room["tiles"][f"{x//2},{y//2}"] == "wood_wall"
                                for x,y in pixels):
            raise Rejected("小装饰请避开门、隔墙和其他装饰。")
        used.update(pixels)
        result.append(dict(design=key, turns=turns, u=u, v=v, w=w, h=h))
    return result


def check_geometry(world, sid, plan):
    """Static invariants shared by editing and loading saved towns."""
    room = world["spaces"][sid]
    if (plan["wall"] not in WALLS or sorted(plan["partitions"]) != checked_tiles(room,room["tiles"])
            or len(room["tiles"]) != room["width"]*room["height"]):
        raise Rejected("装修记录与实际房间不一致。")
    stored = plan.get("stored", {})
    items = world["entities"]
    if any(eid in items or e["space_id"] != sid or e["entity_id"] != eid or e["z"] != 0
           for eid,e in stored.items()) or not set(stored) <= plan["fixtures"].keys():
        raise Rejected("房间收纳记录异常。")
    active = set(plan["fixtures"])-set(stored)
    if not set(plan["slots"].values()) <= active:
        raise Rejected("经营设备必须留在营业空间。")
    for eid,spec in plan["fixtures"].items():
        ent = stored.get(eid) or items[eid]
        integer(spec["turns"],0,3)
        if ent["space_id"] != sid or ent["z"] != 0 or ent["parent_id"] != "space:"+sid:
            raise Rejected("室内家具不在原建筑中。")
        if spec["design"] == "bed" and eid in stored:
            raise Rejected("请保留住房的床位。")
    blocked = {tuple(p) for p in plan["partitions"]}
    door = None
    for ent in items.values():
        if ent["space_id"] != sid or ent["z"] != 0:
            continue
        area = cells(ent["x"], ent["y"], *ent["footprint"])
        if any(x<0 or y<0 or x>=room["width"] or y>=room["height"] for x,y in area) or area & blocked:
            raise Rejected("「"+ent["name"]+"」超出房间或与其他物件重叠。")
        blocked.update(area)
        if "portal" in ent["traits"]:
            door = (ent["x"], ent["y"])
    if door is None or any(tuple(p) in blocked for p in plan["reserve"]):
        raise Rejected("请保留门口和设备升级位置。")
    if plan["decor"] != checked_accents(room, plan["decor"], door):
        raise Rejected("装饰占地与实际规格不符。")


def default_layout(plan):
    from .rooms import STYLES
    return dict(wall=STYLES[plan["kind"]][1], tiles=plan["original_tiles"],
                decor=plan.get("original_decor", []),
                furniture=[dict(id=eid, x=f["origin"][0], y=f["origin"][1], turns=f["origin"][2])
                           for eid,f in plan["fixtures"].items() if f["origin"] is not None])


def coordinates(row, room, w, h):
    return (integer(row.get("x"), 0, room["width"]-w), integer(row.get("y"), 0, room["height"]-h))


def renovate(town, args):
    state, engine = town.s, town.engine
    sid = args.get("room_id")
    if not isinstance(sid, str) or sid not in state.get("rooms", {}):
        raise Rejected("请选择本镇按地基建造的房间。")
    plan = state["rooms"][sid]
    if integer(args.get("room_revision")) != plan["revision"]:
        raise Rejected("房间已在别处更新，请重新打开装修。", "stale_revision")
    draft = default_layout(plan) if args.get("reset") is True else args.get("layout")
    if not isinstance(draft,dict):
        raise Rejected("缺少装修草图。")
    world = engine._world
    room = world["spaces"][sid]
    wall = draft.get("wall")
    if not isinstance(wall,str) or wall not in WALLS:
        raise Rejected("请选择可用的墙面。")
    partitions = checked_tiles(room,draft.get("tiles"))
    tiles = dict(draft["tiles"])
    entries = draft.get("furniture")
    if not isinstance(entries, list) or len(entries) > room["width"]*room["height"]:
        raise Rejected("家具清单无效。")
    existing, purchases, price = {}, [], 0
    specs = plan["fixtures"]
    for row in entries:
        if not isinstance(row,dict):
            raise Rejected("家具位置无效。")
        turns = integer(row.get("turns"),0,3)
        if "id" in row:
            eid = row["id"]
            if not isinstance(eid,str) or eid not in specs or eid in existing or "product" in row:
                raise Rejected("家具不属于本房间或已重复摆放。")
            existing[eid] = row
        else:
            key = row.get("product")
            if not isinstance(key,str) or key not in PRODUCTS:
                raise Rejected("请选择目录中的家具。")
            bp,design,title,cost,w,h = PRODUCTS[key]
            if turns%2:
                w,h = h,w
            x,y = coordinates(row,room,w,h)
            purchases.append((bp,design,title,x,y,w,h,turns))
            price += cost
    if len(specs) + len(purchases) > room["width"]*room["height"]*2:
        raise Rejected("收纳空间已满，请先取用已有家具。")
    if price > state["accounts"]["treasury"]:
        raise Rejected("镇库余额不足，无法购置家具。", "insufficient_funds")
    entities = world["entities"]
    stored = plan.setdefault("stored", {})
    residents = [a for a in world["actors"].values() if a["space_id"] == sid and a.get("actor_status") != "missing"]
    people = {(a["x"],a["y"]) for a in residents}
    locks = edit_locks(world, state)
    required = set(plan["slots"].values()) | {eid for eid,f in specs.items() if f["design"]=="bed"}
    if not required <= existing.keys():
        raise Rejected("请保留床位、柜台和经营设备。")
    if people & {tuple(point) for point in partitions}:
        raise Rejected("隔墙位置有人，请稍后再试。")
    for eid, spec in specs.items():
        ent = stored.get(eid) or entities[eid]
        row = existing.get(eid)
        if row is None and eid in stored:
            continue
        if row is not None:
            turns = row["turns"]
            w,h = ent["footprint"]
            if (spec["turns"]-turns)%2:
                w,h = h,w
            x,y = coordinates(row,room,w,h)
            if eid not in stored and (x,y,turns) == (ent["x"],ent["y"],spec["turns"]):
                continue
            if cells(x,y,w,h) & people:
                raise Rejected("家具位置有人，请稍后再试。")
            if spec["design"] == "bed":
                zone = state["beds"].get(eid,{}).get("zone")
                bedroom = next(z for z in room["zones"] if z["zone_id"] == zone or
                               (not zone and z.get("zone_usage") == "dorm"))
                if not cells(x,y,w,h) <= cells(*(bedroom[k] for k in ("x","y","w","h"))):
                    raise Rejected("床位需要留在原来的卧室。")
        if eid in locks:
            raise Rejected(f"「{ent['name']}」{locks[eid]}，暂时无法移动或收纳。")
        if row is None:
            stored[eid] = entities.pop(eid)
        else:
            if eid in stored:
                entities[eid] = stored.pop(eid)
            ent.update(x=x,y=y,footprint=[w,h],turns=turns)
            spec["turns"] = turns
    room["tiles"] = tiles
    plan.update(wall=wall, partitions=partitions)
    door = next((e["x"],e["y"]) for e in entities.values() if e["space_id"]==sid and "portal" in e["traits"])
    plan["decor"] = checked_accents(room,draft.get("decor"),door)
    for bp,design,title,x,y,w,h,turns in purchases:
        if cells(x,y,w,h) & people:
            raise Rejected("家具位置有人，请稍后再试。")
        try:
            item = engine.place_from_blueprint("default_"+bp,sid,x,y,quarter_turns=turns)
        except ValueError as error:
            raise Rejected(str(error)) from error
        eid = item["entity_id"]
        ent = entities[eid]
        ent["traits"].pop("portable",None)
        ent.update(name=title,brief=title)
        specs[eid] = dict(design=design,turns=turns,origin=None)
    check_geometry(world,sid,plan)
    interiors.check_access(engine,sid,{tuple(p) for p in plan["reserve"]})
    if price:
        town.pay("town","renovate",price)
    plan["revision"] += 1
    engine._push_diff_locked(sid,"「"+room["name"]+"」已重新布置。")
