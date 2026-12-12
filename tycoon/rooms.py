"""Build a street-sized floor from an oriented plan, using real engine entities.

Plans are authored facing south. Rectangles, item footprints, entry mats,
workstations and reserved equipment all turn together. Entity IDs, not a
particular desk's coordinates or the iteration order, bind work and housing.
"""
from copy import deepcopy

from . import district, interiors, renovation


# Base, wall treatment and roof. A zone may override the base floor.
STYLES = {
    "camp": ("tatami", "canvas", "#c78236"),
    "home": ("wood_floor", "cedar", "#438174"),
    "hut": ("tatami", "cedar", "#ae6841"),
    "cafe": ("dark_wood", "cream", "#be5e41"),
    "arcade": ("carpet_blue", "indigo", "#6067a5"),
    "farm": ("wood_floor", "cedar", "#b55439"),
    "kitchen": ("wood_floor", "cream", "#dc9944"),
    "warehouse": ("stone_tile", "slate", "#466474"),
    "market": ("wood_floor", "teal", "#429f98"),
    "studio": ("wood_floor", "teal", "#477f9e"),
    "hall": ("dark_wood", "indigo", "#974867"),
    "mill": ("stone_tile", "cream", "#6e928e"),
    "bakery": ("wood_floor", "cream", "#c46346"),
    "sawmill": ("dark_wood", "cedar", "#578770"),
    "furniture": ("wood_floor", "teal", "#956244"),
}


def turn_rect(x, y, w, h, width, height, turns):
    for _ in range(turns):
        x, y, w, h = height-y-h, x, h, w
        width, height = height, width
    return x, y, w, h


class Plan:
    def __init__(self, engine, state, sid, key, lot, number):
        self.engine, self.state, self.sid = engine, state, sid
        self.width, self.height = district.SIZES[key]
        self.turns = tuple(district.DELTAS).index(lot["entrance_side"])
        # No realm UUIDs or process-randomized hashes in a seeded layout.
        variant = (state["seed"] + 3*number + sum(map(ord, key))) % 4
        self.mirror = bool(variant % 2)
        self.alternate = variant >= 2
        self.room = engine._world["spaces"][sid]
        floor, wall, _ = STYLES[key]
        self.plan = state["rooms"][sid] = dict(
            kind=key, side=lot["entrance_side"], variant=variant, floor=floor, wall=wall,
            fixtures={}, stored={}, slots={}, decor=[], reserve=[], partitions=[], revision=0)

    def rect(self, x, y, w=1, h=1):
        if self.mirror:
            x = self.width-x-w
        return turn_rect(x, y, w, h, self.width, self.height, self.turns)

    def zone(self, name, x, y, w, h, tile=None, dorm=""):
        x, y, w, h = self.rect(x, y, w, h)
        zid = dorm or "area"+str(len(self.room["zones"])+1)
        self.engine.upsert_space_zone(self.sid, dict(zone_id=zid, name=name, x=x, y=y, w=w, h=h,
                                                     zone_usage="dorm" if dorm else "public"))
        if tile:
            for i in range(x, x+w):
                for j in range(y, y+h):
                    self.room["tiles"][f"{i},{j}"] = tile

    def partition(self, x, y, w, h):
        x, y, w, h = self.rect(x, y, w, h)
        for i in range(x, x+w):
            for j in range(y, y+h):
                self.room["tiles"][f"{i},{j}"] = "wood_wall"
                self.plan["partitions"].append([i,j])

    def put(self, bp, x, y, design=None, *, slot="", title=""):
        key = "default_"+bp
        spec = self.engine._lookup_blueprint_locked(key, self.sid)
        px, py, _, _ = self.rect(x, y, *spec["footprint"])
        item = self.engine.place_from_blueprint(key, self.sid, px, py, quarter_turns=self.turns)
        eid = item["entity_id"]
        entity = self.engine._world["entities"][eid]
        entity["traits"].pop("portable", None)
        if bp == "lamp" and (self.plan["kind"] != "home" or (x,y) == (7,0)):
            entity["traits"]["switchable"]["is_on"] = True
        if title:
            entity.update(name=title, brief=title)
        self.plan["fixtures"][eid] = dict(design=design or bp, turns=self.turns, origin=[px,py,self.turns])
        if slot:
            self.plan["slots"][slot] = eid
        return eid

    def reserve(self, x, y):
        self.plan["reserve"].append(list(self.rect(x, y)[:2]))

    def accent(self, design, u, v):
        _, w, h = renovation.ACCENTS[design]
        if self.mirror:
            u = self.width*2-u-w
        u,v,w,h = turn_rect(u,v,w,h,self.width*2,self.height*2,self.turns)
        self.plan["decor"].append(dict(design=design,u=u,v=v,w=w,h=h,turns=self.turns))

    def bed(self, x, y, zone, label, assignable=True):
        eid = self.put("bed", x, y, "bed", title=label)
        if assignable:
            self.state["beds"][eid] = dict(space=self.sid, zone=zone, name=label)

    def apartment(self):
        # Two wings, with an open cross-hall and an uninterrupted front aisle.
        for i,(x,y) in enumerate(((0,0),(8,0),(0,6),(8,6)), 1):
            zone = "room"+str(i)
            self.zone(f"10{i} 室", x, y, 5, 4, "tatami" if i%2 else "wood_floor", zone)
            self.bed(x, y+1, zone, f"10{i} 室 · A床")
            self.bed(x+3, y+1, zone, f"10{i} 室 · B床")
            self.put("bookshelf", x+(3 if i%2 else 0), y)
            self.put("lamp" if i in (1,4) else "plant", x+(0 if i%2 else 4), y)
            self.accent("rug",x*2+3,y*2+6)
        self.zone("公共走廊",5,0,3,11,"carpet_blue" if self.alternate else "carpet_pink")
        for x in (0,8):
            self.partition(x,4,5,1)
        # Two short screens per wing. Openings face the shared hall and the
        # lower pair stops before the three-wide entrance.
        for x in (5,7):
            self.partition(x,1,1,2)
            self.partition(x,6,1,2)
        self.put("plant",5,0)
        self.put("lamp",7,0)
        self.put("plant",0,10)
        self.put("plant",12,10)

    def lodging(self, number):
        camp = not number
        zone = "hut"+str(number)
        self.zone("营帐" if camp else "卧室", 0,0,self.width,3, "tatami",zone)
        self.bed(0,0,zone,"镇长行军床" if camp else f"林间木屋 {number} · A床",not camp)
        self.bed(self.width-2,0,zone,"同行者床位" if camp else f"林间木屋 {number} · B床")
        if camp:
            self.put("lamp",0,3)
            self.put("box",4,3,"crate")
            self.put("plant",4,4)
        else:
            self.zone("起居间",0,3,7,3,"wood_floor")
            self.put("lamp",3,0)
            self.put("desk",0,4 if self.alternate else 5,"writing")
            self.put("sofa",5,3,"bench")
            self.put("plant",0,3)
            self.put("bookshelf",5,5)
            self.accent("flowers",1,9 if self.alternate else 11)

    def shop(self, key):
        cafe = key == "cafe"
        self.zone("冲煮间" if cafe else "机台区",0,0,self.width,3,
                  "stone_tile" if cafe else "carpet_blue")
        self.zone("窗边座" if cafe else "候玩区",0,3,3,4,"wood_floor" if cafe else "dark_wood")
        self.zone("点单区" if cafe else "服务台",3,3,self.width-6,4)
        self.put("desk",self.width//2-1,2,"bar" if cafe else "tickets",
                 slot="counter",title="点单吧台" if cafe else "代币柜台")
        self.put("coffee_maker" if cafe else "arcade",2,1 if self.alternate else 0,
                 "coffee" if cafe else "arcade",slot="station",title="咖啡机" if cafe else "街机")
        self.reserve(self.width-3,1 if self.alternate else 0)
        self.put("bookshelf",4,0,"cups" if cafe else "prizes")
        self.put("fridge" if cafe else "gramophone",0,0)
        self.put("plant" if cafe else "lamp",self.width-1,0)
        self.put("sofa",0,4,"bench")
        self.put("lamp",0,3)
        self.put("desk",self.width-2,3,"dining" if cafe else "games")
        self.put("cat_cushion",self.width-2,4,"chair", title="软垫椅")
        self.put("plant",self.width-1,6)
        self.accent("rug",0,7)
        self.accent("flowers" if cafe else "clock",self.width*2-2,6)
        if not cafe:
            self.put("sofa",7,3,"bench")

    def market(self):
        self.zone("收发柜台",2,0,5,2,"dark_wood")
        self.zone("待运货物",0,0,2,5)
        self.zone("交易大厅",2,2,7,3)
        self.put("desk",3,1,"ledger",slot="station",title="收发柜台")
        self.put("bookshelf",6,0,"goods")
        for x,y in ((0,0),(1,0),(0,2),(0,3)):
            self.put("box",x,y,"crate")
        self.put("lamp",5 if self.alternate else 2,1)
        self.put("sofa",7,2,"bench")
        self.put("plant",8,4)
        self.accent("clock",9,2)

    def warehouse(self):
        self.zone("分类货架",0,0,11,5,"stone_tile")
        self.zone("装卸区",0,5,11,4,"wood_floor")
        self.put("wooden_chest",5,3,"stock",slot="station",title="出入库货台")
        for x in (0,3,6,9):
            self.put("bookshelf",x,0,"goods")
        for x in (0,2,7,9):
            for y in (2,4):
                self.put("bookshelf",x,y,"rack" if y==2 else "goods")
        self.put("desk",8,7,"ledger")
        self.put("lamp",10,7)
        self.accent("rug",8,10)
        for x,y in ((0,6),(1,6),(0,7),(2,7 if self.alternate else 8)):
            self.put("box",x,y,"crate")

    def farm(self):
        self.zone("育苗区",0,0,5,3,"tatami")
        self.zone("种子库",5,0,4,4,"dark_wood")
        self.zone("农具间",0,4,3,3,"stone_tile")
        self.put("desk",3,2,"seeds",slot="station",title="育苗工作台")
        for x in (0,2,4):
            self.put("plant",x,0,"seedling")
        self.put("bookshelf",7,0,"goods")
        self.put("box",8,2,"crate")
        self.put("box",7,2,"crate")
        self.put("desk",0,4,"tools")
        self.put("lamp",0,6)
        self.put("sofa",7,4 if self.alternate else 5,"bench")
        self.accent("flowers",0,8)

    def workshop(self, key):
        title, item, display = {
            "mill": ("磨粉石台", "millstone", "面粉架"), "bakery": ("烤面包的窑炉", "oven", "面包橱窗"),
            "sawmill": ("锯木工作台", "saw", "晾板架"), "furniture": ("木匠的长案", "joinery", "样品架")
        }[key]
        self.zone("备料间", 0, 0, 2, 4, "dark_wood")
        self.zone(title, 2, 0, 5, 3, "stone_tile" if key in ("mill","bakery") else "wood_floor")
        self.zone("交货间", 2, 3, 5, 3)
        self.put("bookshelf", 0, 0, "goods", title=display)
        self.put("desk", 3, 1, item, slot="station", title=title)
        self.put("box", 0, 2, "crate")
        self.put("lamp", 5, 0)
        self.put("plant", 6, 4)
        if key in ("bakery", "furniture"):
            self.put("sofa", 0, 4, "bench")
            self.accent("rug", 1, 7)
        else:
            self.put("desk", 0, 4, "tools")
            self.put("box", 6, 2, "crate")

    def studio(self):
        self.zone("录制间",0,0,6,4,"carpet_blue")
        self.zone("制作区",6,0,3,4,"stone_tile")
        self.zone("试听区",0,4,9,3)
        self.put("desk",2,1,"monitor",slot="station",title="直播工作站")
        self.put("gramophone",0,1,slot="partner",title="录音设备")
        self.put("desk",7,2,"tools",slot="bench",title="徽章工作台")
        self.put("bookshelf",7,0,"goods")
        self.put("lamp",5,0)
        self.put("lamp",8,5)
        self.put("sofa",0,5,"bench")
        self.put("plant",0,4)
        self.accent("rug",11,9)

    def hall(self):
        self.zone("舞台",0,0,11,4,"carpet_pink")
        self.zone("观众席",0,4,11,3,"carpet_blue")
        self.zone("门厅",0,7,11,2)
        self.put("gramophone",3,1,slot="station",title="主唱麦克风")
        self.put("desk",6,1,"keyboard",slot="partner",title="舞台键盘")
        self.put("desk",8,7,"tickets",slot="door",title="验票口")
        for x in (0,10):
            self.put("lamp",x,0)
            self.put("lamp",x,3)
        self.put("plant",0,8)
        for i,x in enumerate((1,3,7,9)):
            self.put("cat_cushion",x,5,"chair",slot="seat"+str(i),title=f"观众席 {i+1}")

    def kitchen(self):
        self.zone("后厨",0,0,11,4,"stone_tile")
        self.zone("取餐通道",4,4,3,5)
        self.zone("西餐区",0,4,4,5,"dark_wood")
        self.zone("东餐区",7,4,4,5,"dark_wood")
        self.put("desk",4,3,"lunch",slot="station",title="出餐台")
        self.put("desk",4,0,"stove",slot="stove",title="灶台")
        self.put("fridge",1,0)
        self.put("bookshelf",8,0,"cups")
        for x in (0,8):
            self.partition(x,3,3,1)
        for x in (1,8):
            self.put("desk",x,5,"dining")
            for i in range(2):
                self.put("cat_cushion",x+i,6,"chair",title="餐椅")
        self.put("plant",0,8)
        self.put("lamp",10,8 if self.alternate else 4)
        for u in (2,16):
            self.accent("rug",u,14)


def build(engine, rid, state, key, sid, name, lot, number=0):
    """Must run in the town transaction. No partially furnished room is saved."""
    # The building shell replaces grass, flowers or sand. Keep the exact patch
    # hidden beneath it so a later move need not regenerate the landscape.
    tiles = engine._world["spaces"][rid]["tiles"]
    # Sparse town maps omit the default lawn, as in town_builder._cell_tile_id.
    ground = [tiles.get(f"{x},{y}") or "grass" for x, y in sorted(district.footprint(lot))]
    home = key in ("home","camp","hut")
    role = "home" if home else key if key in ("cafe","arcade") else "public"
    floor, _, roof = STYLES[key]
    previous = engine._town_build_parent
    engine._town_build_parent = rid
    try:
        engine.create_building_subworld(rid, name=name, role=role, **lot, building_id=sid, interior_space_id=sid,
                                        town_floor=True, interior_floor_tile=floor, roof_color=roof,
                                        bed_count=8 if key=="home" else 2 if home else 0)
    finally:
        engine._town_build_parent = previous
    builder = Plan(engine, state, sid, key, lot, number)
    if key == "home":
        builder.apartment()
    elif home:
        builder.lodging(number)
    elif key in ("cafe","arcade"):
        builder.shop(key)
    elif key in ("mill", "bakery", "sawmill", "furniture"):
        builder.workshop(key)
    else:
        {"warehouse": builder.warehouse, "farm": builder.farm,
         "studio": builder.studio, "hall": builder.hall,
         "kitchen": builder.kitchen, "market": builder.market}[key]()
    plan = builder.plan
    plan["ground"] = ground
    plan["original_tiles"] = dict(builder.room["tiles"])
    plan["original_decor"] = deepcopy(plan["decor"])
    check(engine, sid, plan)
    return plan["slots"]


def check(engine, sid, plan):
    return interiors.check_access(engine, sid, {tuple(p) for p in plan["reserve"]})


def scene(world, state, rid, sid, *, reuse_outdoors=False):
    """Render-only data for other floors. Actions still use the current space.

    Do not include inventories, note contents, containers or an NPC's memory.
    Maps and visible characters are already in the ordinary snapshot.
    """
    rooms = {}
    locks = renovation.edit_locks(world, state)
    tenants = {person["bed"]:(world["actors"][aid]["name"],person["wish"])
               for aid,person in state["residents"].items() if person.get("bed")}
    for floor_id, plan in state["rooms"].items():
        fixtures, stored = [], []
        for eid, spec in plan["fixtures"].items():
            packed = eid in plan["stored"]
            ent = plan["stored"][eid] if packed else world["entities"][eid]
            row = dict(entity_id=eid, blueprint_id=ent["blueprint_id"], name=ent["name"],
                       x=ent["x"], y=ent["y"], footprint=list(ent["footprint"]), z=0,
                       design=spec["design"], turns=spec["turns"])
            if "switchable" in ent["traits"]:
                row["traits"] = dict(switchable=deepcopy(ent["traits"]["switchable"]))
            if eid in locks:
                row["edit_lock"] = locks[eid]
            if eid in tenants:
                row["tenant"], row["preference"] = tenants[eid]
            (stored if packed else fixtures).append(row)
        rooms[floor_id] = dict(kind=plan["kind"], variant=plan["variant"], wall=plan["wall"],
                               level=state["businesses"].get(plan["kind"],{}).get("level",1),
                               floor=plan["floor"], fixtures=fixtures, stored=stored, revision=plan["revision"],
                               original=deepcopy(renovation.default_layout(plan)),
                               reserve=deepcopy(plan["reserve"]), slots=dict(plan["slots"]),
                               decor=deepcopy(plan["decor"]), partitions=deepcopy(plan["partitions"]))
    outdoors = []
    if sid != rid:
        for item in world["entities"].values():
            if item["space_id"] != rid or item["z"] < 0 or "portal" in item["traits"]:
                continue
            keys = ("entity_id","x","y","z") if reuse_outdoors else (
                "entity_id","space_id","name","blueprint_id","x","y","footprint","z","sprite","tags")
            outdoors.append({k: deepcopy(item[k]) for k in keys})
            outdoors[-1]["traits"] = {k: deepcopy(v) for k,v in item["traits"].items() if k == "switchable"}
    view = dict(rooms=rooms, outdoors=outdoors, catalog=renovation.catalog())
    if state.get("village"):
        from . import roaming
        view["roam"] = roaming.scene(world,state,rid,sid)
    return view


def expand(engine, sid, plan, equipment, rid):
    x,y = plan["reserve"].pop()
    extra = engine.place_from_blueprint("default_"+equipment, sid, x, y)
    eid = extra["entity_id"]
    engine._world["entities"][eid].update(traits={}, business_asset=dict(realm=rid, kind="town_station"))
    fixture = plan["fixtures"][plan["slots"]["station"]]
    plan["slots"]["extra"] = eid
    plan["fixtures"][eid] = dict(design=fixture["design"], turns=fixture["turns"],
                                 origin=[x,y,fixture["turns"]])
    plan["revision"] += 1
    check(engine, sid, plan)


def validate(world, rid, state):
    if state.get("district_version") != 1:
        raise ValueError("未知小镇地图版本")
    street = world["spaces"][rid]
    rooms = state["rooms"]
    if set(rooms) != {b["interior_space_id"] for b in street["buildings"]}:
        raise ValueError("街区房间登记不完整")
    doors = {(e["space_id"], e["traits"]["portal"].get("target_space_id")): e
             for e in world["entities"].values() if "portal" in e["traits"] and
             (e["space_id"] == rid or e["space_id"] in rooms)}
    for b in street["buildings"]:
        sid = b["interior_space_id"]
        room, plan = world["spaces"][sid], rooms[sid]
        side = b["entrance_side"]
        lot = district.lot(b["x"], b["y"], side, district.SIZES[plan["kind"]])
        if (room["parent_space_id"] != rid or not room.get("town_floor") or
                (room["width"],room["height"]) != (b["w"],b["h"]) or
                (b["w"],b["h"]) != (lot["ext_w"],lot["ext_h"]) or plan["side"] != side or
                (b["door_x"],b["door_y"]) != (lot["door_x"],lot["door_y"])):
            raise ValueError("室内外地基或入口方向不一致")
        dx,dy = district.DELTAS[side]
        x,y = b["door_x"]-b["x"], b["door_y"]-b["y"]
        for a, dest, origin, landing in ((rid,sid,(b["door_x"],b["door_y"]),(x-dx,y-dy)),
                                         (sid,rid,(x,y),district.front(lot))):
            ent = doors.get((a,dest))
            if not ent or (ent["x"],ent["y"]) != origin:
                raise ValueError("建筑出入口位置异常")
            portal = ent["traits"]["portal"]
            if (portal["target_x"],portal["target_y"]) != landing:
                raise ValueError("建筑出入口落脚点异常")
        renovation.check_geometry(world,sid,plan)
