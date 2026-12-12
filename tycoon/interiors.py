"""Furnishing rules for new town interiors. Validate the finished walking mask."""
from .state import Rejected

# Keep the middle of the room open. Stations belong against the back wall,
# storage goes on the sides, and the public seating faces the counter.
LAYOUTS = {
    "home": [("bookshelf", 1, 1), ("plant", 5, 1), ("lamp", 9, 1), ("bookshelf", 12, 1),
             ("bookshelf", 1, 6), ("lamp", 5, 6), ("plant", 9, 6), ("bookshelf", 12, 6),
             ("wall_clock", 4, 0), ("plant", 1, 10), ("plant", 13, 10)],
    "hut": [("bookshelf", 1, 1), ("desk", 8, 1), ("lamp", 10, 1),
            ("sofa", 1, 5), ("plant", 10, 6), ("window_poster", 4, 0)],
    "camp": [("box", 1, 1), ("lamp", 4, 1), ("desk", 8, 1), ("plant", 10, 6)],
    "cafe": [("plant", 1, 1), ("bookshelf", 3, 1), ("fridge", 10, 1), ("sofa", 1, 5),
             ("sofa", 9, 5), ("lamp", 3, 6), ("plant", 8, 6), ("window_poster", 2, 0)],
    "arcade": [("gramophone", 1, 1), ("bookshelf", 8, 1), ("lamp", 10, 1),
               ("sofa", 1, 5), ("cat_cushion", 9, 6), ("window_poster", 9, 0)],
    "warehouse": [("wooden_chest", 3, 3), ("bookshelf", 1, 1), ("bookshelf", 4, 1),
                  ("box", 9, 2), ("box", 10, 2), ("box", 10, 3), ("desk", 8, 6), ("lamp", 10, 6)],
    "farm": [("desk", 3, 3), ("plant", 1, 1), ("plant", 3, 1), ("plant", 5, 1),
             ("bookshelf", 9, 1), ("box", 10, 3), ("plant", 1, 6), ("lamp", 9, 6)],
    "kitchen": [("desk", 5, 3), ("fridge", 2, 1), ("bookshelf", 4, 1), ("lamp", 8, 1),
                ("sofa", 1, 5), ("desk", 3, 5), ("sofa", 9, 5), ("desk", 7, 5), ("plant", 10, 1)],
    "market": [("desk", 5, 3), ("bookshelf", 2, 1), ("bookshelf", 8, 1), ("box", 1, 3),
               ("box", 10, 3), ("lamp", 3, 6), ("sofa", 1, 5), ("plant", 10, 6)],
}


def furnish(engine, sid, key):
    items = LAYOUTS[key]
    if key in ("cafe", "arcade"):
        items = [("desk", 6, 3), ("wall_clock", 9 if key == "cafe" else 2, 0)] + items
    placed = [engine.place_from_blueprint("default_"+bp, sid, x, y)["entity_id"] for bp,x,y in items]
    check_access(engine, sid, reserve={(8, 3)} if key in ("cafe", "arcade") else set())
    return placed[0]


def entry_cells(room, door):
    """Doorstep and six clear tiles, always measured inwards from the door."""
    x, y = door["x"], door["y"]
    dx, dy = (1 if x == 0 else -1 if x == room["width"]-1 else 0,
              1 if y == 0 else -1 if y == room["height"]-1 else 0)
    return (x+dx, y+dy), {(x+dx*j+dy*i, y+dy*j+dx*i) for i in (-1,0,1) for j in (1,2)}


def check_access(engine, sid, reserve=()):
    room = engine._world["spaces"][sid]
    furniture = [e for e in engine._world["entities"].values() if e["space_id"] == sid and e["z"] == 0]
    door = next(e for e in furniture if "portal" in e["traits"] and "stair" not in e["tags"])
    entry, foyer = entry_cells(room, door)
    clear = {(x, y) for x in range(room["width"]) for y in range(room["wall_rows"], room["height"])
             if engine.get_cell_tile(room, x, y).get("walkable", True)}
    # Treat even moveable furnishings as occupied. Never rely on picking them up.
    for item in furniture:
        clear.difference_update(engine._entity_cells(item))
    if not set(reserve) <= clear:
        raise Rejected("请保留设备升级位置。")
    clear.difference_update(reserve)
    if room["wall_rows"] and any(e["y"] == 0 and e["x"] in (room["width"]//2-1,room["width"]//2) for e in furniture):
        raise Rejected("请避开窗户摆放墙饰。")
    if not foyer <= clear:
        raise Rejected("室内门厅须留出三格宽、两格深的通道。")
    reached = {entry}
    queue = [entry]
    for x,y in queue:
        for p in ((x-1,y), (x+1,y), (x,y-1), (x,y+1)):
            if p in clear and p not in reached:
                reached.add(p)
                queue.append(p)
    for item in furniture:
        if item["y"] < room["wall_rows"]:
            continue
        if not any((x+dx,y+dy) in reached for x,y in engine._entity_cells(item)
                   for dx,dy in ((-1,0),(1,0),(0,-1),(0,1))):
            raise Rejected(f"请给「{item['name']}」留出可达的使用位置。")
    for x, y in reserve:
        if not any((x+dx, y+dy) in reached for dx, dy in ((-1,0),(1,0),(0,-1),(0,1))):
            raise Rejected("请给升级后的设备留出操作位置。")
    if room.get("town_floor") and reached != clear:
        raise Rejected("有地面被隔断，请留出连接门厅的通道。")
    return reached
