"""Village furniture, outdoor interactions and local rest.

The street view and the movement code share coverage in *local* coordinates.
Loose camp props are projections, never inventory or permanent building lots.
"""
from . import district, landscape
from .state import Rejected


# Art, label, action. Distant scenery, rugs, flowers and crops stay walkable.
SPOTS = {
    "fire": ("营火", "靠近营火"),
    "well": ("水井", "打井水"),
    "garden": ("河边的小田", "看看麦田"),
    "cart": ("行商的货车", "和行商交易"),
    "wood": ("林场", "去伐木"),
    "stone": ("采石场", "去采石"),
    "depot": ("堆场", "查看库存"),
    "trade": ("收货处", "查看订单"),
    "bench": ("河畔长椅", "坐下歇脚"),
    "post": ("告示板", "读镇里告示"),
    "lumber": ("柴堆", "整理木材"),
    "boxes": ("行李", "清点行囊"),
    "rail": ("木栅栏", "查看围栏"),
    "planter": ("花箱", "看看花箱"),
    "lantern": ("营地路灯", "看看路灯"),
    "scaffold": ("工地", "查看施工"),
}
PROPS = (("post",32,45), ("post",50,46), ("lumber",33,46), ("boxes",39,50),
         ("bench",49,52), ("planter",35,49), ("planter",47,46), ("planter",54,46),
         ("lantern",32,49), ("lantern",42,41), ("lantern",50,49), ("lantern",42,53))


COMMONS = (("post",59,45), ("planter",57,45), ("planter",70,44), ("lumber",56,42),
           ("bench",63,44), ("bench",53,51), ("bench",80,52))
CAMP_RAILS = ((43,41,10),(33,52,4),(45,54,7))
TOWN_RAILS = ((45,52,5),(53,56,5),(60,39,7),(73,40,6),(73,55,5),(62,55,4),(79,52,4))


def _streetscape(world, state, rid):
    """A moved or newly built house replaces loose decorations, not access."""
    street = world["spaces"][rid]
    # The town generator also creates benches away from the central park.
    # Preserve their native owner/occupancy and leave the notice board writable.
    fixed, reserved = {}, set()
    for eid, ent in world["entities"].items():
        if ent["space_id"]!=rid or ent["z"]!=0:
            continue
        reserved.update(footprint(ent))
        if ("restable" in ent["traits"] or state.get("outdoors") and "well" in ent["tags"] or
                (ent["blueprint_id"]=="default_notebook" and ent["name"]=="小镇布告栏")):
            fixed[eid] = ent
    out = []
    dev = state["development"]
    def add(key, x, y, w=1, h=1):
        name, label = SPOTS[key]
        out.append(dict(target_id=f"{key}/{x}/{y}", kind="landmark", use=key, label=label, name=name,
                        x=x, y=y, footprint=[w,h], hard=key!="garden"))
    outland = state.get("outdoors")
    sites = dict(district.NODES, **landscape.centres(outland)) if outland else district.NODES
    for key, (x,y) in sites.items():
        if {"depot":"warehouse","trade":"market"}.get(key) not in dev["built"]:
            yard = outland and outland["yards"].get(key)
            if yard:
                add(key,yard["x"],yard["y"],yard["w"],yard["h"])
                out[-1].update(hard=False)
            else:
                add(key,x,y)
    lot = dev["project"].get("lot")
    if lot:
        add("scaffold",lot["ext_x"],lot["ext_y"],lot["ext_w"],lot["ext_h"])
    camp = state["village"]["camp"]
    if camp:
        points = camp["points"]
        for key in ("well","fire","cart"):
            add(key,*points[key])
        gx,gy = points["garden"]
        if not outland:
            add("garden",gx-1,gy-1,3,3)
    if outland:
        reserved.update(landscape.reserved(outland))
        for key, bed in outland["beds"].items():
            for i,(x,y) in enumerate(landscape.area(bed)):
                add("garden",x,y)
                out[-1].update(bed=key,index=i,label="照料麦田",name="营地小田" if key=="garden" else "农舍麦田")
        for key, node in outland["nodes"].items():
            if node.get("native") or node["due"] and landscape.RESOURCES[node["kind"]][0] != "wood":
                continue
            kind = node["kind"]
            hard = landscape.solid(node)
            if node["due"] and kind=="branch":
                continue
            out.append(dict(target_id=key,kind="landmark",use="resource",label="采集",name="野外资源",
                            x=node["x"],y=node["y"],footprint=[1,1],hard=hard))
        for key, pile in outland["piles"].items():
            out.append(dict(target_id=key,kind="landmark",use="pile",label="拾起",name="地上的物资",
                            x=pile["x"],y=pile["y"],footprint=[1,1],hard=False))
    reserved.update(tile for row in out for tile in footprint(row))
    reserved.update(district.front(b) for b in street["buildings"])
    if lot:
        reserved.add(district.front(lot))
    flip = state["seed"] % 2
    def prop(key, cx, y, width=1):
        x = street["width"]-cx-width if flip else cx
        for u in range(x,x+width):
            tile = street["tiles"].get(f"{u},{y}", "grass")
            if (u,y) in reserved or tile not in ("grass","flower_grass","sand"):
                return
            if any(b["x"]<=u<b["x"]+b["w"] and b["y"]<=y<b["y"]+b["h"] for b in street["buildings"]):
                return
        add(key,x,y,width)
        reserved.update(footprint(out[-1]))
        if not camp and key=="bench":
            out[-1]["name"] = "街角长椅"
        if not camp and key=="lumber":
            out[-1]["label"] = "查看林场"
    for key,x,y in (PROPS if camp else COMMONS):
        prop(key,x,y,2 if key=="bench" else 1)
    for x in (59,68):
        prop("planter",x,44)
    for a,y,n in (CAMP_RAILS if camp else TOWN_RAILS):
        for x in range(a,a+n):
            prop("rail",x,y)
    return out, fixed


def spots(world, state, rid):
    return _streetscape(world,state,rid)[0]


def footprint(row):
    w,h = row.get("footprint", (1,1))
    return ((row["x"]+i,row["y"]+j) for i in range(w) for j in range(h))


def blocks(world, state, rid, sid, scenery=None):
    """Extra player collision cells beyond the normal terrain and solid props."""
    if sid == rid:
        rows, fixed = scenery if scenery is not None else _streetscape(world,state,rid)
        cells = {p for row in rows if row["hard"] for p in footprint(row)}
        cells.update(p for ent in fixed.values() for p in footprint(ent))
        if state.get("outdoors"):
            cells.update(landscape.yard_blocks(state["outdoors"]))
        return cells
    cells = set()
    for eid in state["rooms"].get(sid,{}).get("fixtures",{}):
        ent = world["entities"].get(eid)
        if ent and ent["space_id"]==sid and ent["z"]==0:
            cells.update(footprint(ent))
    return cells


def furniture(state, sid, ent):
    """The same prompt goes to the local HUD and to the E-key resolver."""
    eid = ent["entity_id"]
    plan = state["rooms"].get(sid,{})
    spec = plan.get("fixtures",{}).get(eid)
    traits = ent["traits"]
    seat = traits.get("restable") or {}
    design = spec and spec["design"]
    def offer(use, label):
        return dict(kind="entity", target_id=eid, name=ent["name"], label=label, use=use)
    if eid in state.get("outdoors",{}).get("nodes",{}):
        return offer("resource","伐木")
    if state.get("outdoors") and "well" in ent["tags"]:
        return offer("well","装满水壶")
    if design=="bed":
        tenant = next((r for r in state["residents"].values() if r.get("bed")==eid),None)
        if tenant or seat.get("occupied_by") or seat.get("owner_actor_id"):
            return offer("private","查看床位")
        return offer("sleep","睡觉 · "+ent["name"])
    if design in ("bench","chair") or seat.get("rest_mode")=="sit":
        return offer("occupied","已有人就座") if seat.get("occupied_by") else offer("sit","坐下 · "+ent["name"])
    if not spec:
        return None
    key = plan["kind"]
    if design=="writing":
        return offer("book","写字台 · 翻开手帐")
    if design in ("rack","goods","stock"):
        return offer("depot","清点"+ent["name"])
    if design=="ledger":
        return offer("trade" if key=="market" else "money","查看"+("订单" if key=="market" else "账目"))
    if design in ("dining","lunch"):
        return offer("meal","看看今天的餐点")
    if eid in plan["slots"].values() or design in ("tools","prizes","cups","games"):
        return offer("station", "使用"+ent["name"])
    return None


def scene(world, state, rid, sid):
    rows, fixed = _streetscape(world,state,rid)
    items = {}
    ids = state["rooms"][sid]["fixtures"] if sid!=rid else list(fixed)+[
        key for key,n in state.get("outdoors",{}).get("nodes",{}).items() if n.get("native")]
    for eid in ids:
        ent = world["entities"].get(eid)
        if ent and ent["space_id"]==sid and ent["z"]==0 and (item:=furniture(state,sid,ent)):
            items[eid] = item
    return dict(spots=rows, items=items, blocks=sorted(blocks(world,state,rid,sid,(rows,fixed))))


def pause(town, args):
    """A timed rest reserves the selected furnishing for the simulated minutes.

    The mayor wakes where they stood. This also works with rotated or moved
    furniture, even when the pillow is in a corner without any free neighbour.
    """
    player = town.dev.player
    actor = town.actors[player]
    sid = actor["space_id"]
    target = args.get("target")
    duration = args.get("duration")
    if not isinstance(target,str) or duration not in ("dawn","hour","quarter") or sid!=args.get("room"):
        raise Rejected("请重新选择身边的休息处。")
    state,world = town.s,town.engine._world
    ent = world["entities"].get(target)
    if ent and ent["space_id"]==sid and ent["z"]==0:
        item = furniture(state,sid,ent)
        pos = ent
    elif sid==town.rid:
        ent = None
        item = next((a for a in spots(world,state,sid) if a["target_id"]==target),None)
        pos = dict(item,space_id=sid) if item else None
    else:
        item = None
    if not item or item["use"] not in ("sleep","bench","sit") or town.engine.chebyshev_distance(actor,pos)>1:
        raise Rejected("请走近空着的床或座椅。已入住的床要留给住户。")
    sleep = item["use"]=="sleep"
    if (duration=="dawn" and not sleep) or (duration=="quarter" and sleep):
        raise Rejected("请重新选择休息时间。")
    if (town.dev.d["mayor"] or player in town.dev.jobs or
            state["village"]["camp"].get("task",{}).get("actor")==player):
        raise Rejected("请先完成手头的工作，或在手帐里交接。")
    if actor.get("holding_id") or actor.get("resting_on_id") or state.get("outdoors",{}).get("heavy"):
        raise Rejected("请先放下手里的物品或起身。")
    minutes = ((360-town.minute)%1440 or 1440) if duration=="dawn" else (60 if duration=="hour" else 15)
    if ent:
        seat = ent["traits"].get("restable")
        if seat is None or seat.get("occupied_by"):
            raise Rejected("这处座位现在不能休息。")
        seat["occupied_by"] = player
        actor["resting_on_id"] = target
    actor["posture"] = "resting" if sleep else "sitting"
    try:
        for _ in range(minutes):
            town.step()
    finally:
        town.engine._clear_actor_rest_locked(actor)
    text = ("睡到早上六点" if duration=="dawn" else "小睡了一小时" if sleep else
            "坐了一刻钟" if minutes==15 else "休息了一小时")
    from . import council
    council.record(state,"rest","在"+item["name"]+text+"。",actor=player,key="bed" if sleep else "bench")


def interact(town, args):
    """Resolve a small outdoor action once, inside the idempotent town commit."""
    from .economy import account_day
    from . import camp
    c = town.s["village"]["camp"]
    aid = town.dev.player
    actor = town.actors[aid]
    if not c or actor["space_id"]!=town.rid or args.get("room")!=town.rid:
        raise Rejected("请先回到河畔营地。")
    target, verb = args.get("target"), args.get("verb")
    rows = spots(town.engine._world,town.s,town.rid)
    pos = next((it for it in rows if it["target_id"]==target),None)
    if (not pos or town.engine.chebyshev_distance(actor,dict(pos,space_id=town.rid))>1 or
            (pos["use"],verb) not in (("well","bucket"),("lumber","bundle"),("fire","porridge"),("boxes","book"),
                                      ("planter","flowers"),("lantern","lantern"))):
        raise Rejected("请走到要使用的物品旁。")
    d = town.dev
    day = account_day(town.s)
    if verb=="lantern":
        lights = c.setdefault("lights",{})
        auto = not 365 <= town.minute%1440 < 1060
        lights[target] = not lights.get(target,auto)
        if lights[target]==auto:
            del lights[target]
        return
    if c["task"].get("actor")==aid or aid in d.jobs or actor.get("holding_id") or town.s.get("outdoors",{}).get("heavy"):
        raise Rejected("先把手头的活做完吧。")
    if verb=="book":
        if c.get("notebook"):
            raise Rejected("行李里的那本小记已经取走了。")
        engine = town.engine
        try:
            slot = engine._free_pack_slot_locked(actor)
        except ValueError as exc:
            raise Rejected("请先给小记腾出一个背包格。") from exc
        note = engine._instantiate_blueprint_locked(
            engine._builtin_blueprints["default_notebook"], town.rid, "inventory:"+aid,
            actor["x"], actor["y"], -1,
            note_text="给住在河边的人　睡前把井水打好，天亮就能直接浇麦苗。帐篷旁晒干的柴，每天能收一捆。其余的空白，留给你写。")
        note.update(name="河畔小记", brief="封皮上压着一片柳叶。", inventory_slot=slot)
        note["traits"]["inscribable"]["writable_by_ai"] = False
        note["traits"]["inscribable"]["entries"][0]["by"] = "河畔营地"
        engine._world["entities"][note["entity_id"]] = note
        c["notebook"] = True
        text = "从行李里翻出一本《河畔小记》。"
    elif verb=="bucket":
        if c.get("bucket") or c["task"].get("key") in ("draw","water"):
            raise Rejected("已经有一桶水了。")
        c["bucket"] = True
        if "outdoors" in town.s:
            town.s["outdoors"]["water"] = 16
        text = "从井里打了一桶水。"
    elif verb=="flowers":
        if not c.get("bucket"):
            raise Rejected("去井边打一桶水吧。")
        c["bucket"] = False
        if "outdoors" in town.s:
            town.s["outdoors"]["water"] = 0
        c.setdefault("flowers",{})[target] = day
        text = "给路边的花浇了水。"
    elif verb=="bundle":
        if c.get("firewood_day")==day:
            raise Rejected("今天的干柴已经收好了。")
        if d.stock["wood"]+d.reserved_space("wood")>=d.capacity:
            raise Rejected("仓库里暂时放不下木材。")
        d.stock["wood"] += 1
        c["firewood_day"] = day
        text = "在帐篷旁收了一捆干柴，木材 +1。"
    else:
        if c["task"].get("key")=="soup" or not c["choice"]:
            raise Rejected("先把第一袋麦子安排好。")
        if d.stock["grain"]<1 or d.stock["meal"]+d.reserved_space("meal")>=d.capacity:
            raise Rejected("需要一份小麦和一份热饭的空位。")
        d.stock["grain"] -= 1
        d.stock["meal"] += 1
        text = "在营火上用一份小麦煮好了粥，热饭 +1。"
    camp.log(town,text)
    d.note(text)
