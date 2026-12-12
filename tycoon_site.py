"""Translate café operations to the existing grid, actors, keys and entities under the world lock."""
from uuid import uuid4

from .tycoon.state import ITEMS, RULES, Rejected, create


def build_site(engine, name, difficulty, seed):
    rid = "cafe_" + uuid4().hex[:12]
    engine.create_space(name=name or "晨光小镇", width=22, height=14, wall_rows=0,
                        fixed_space_id=rid, space_kind="town")
    sid, dorm = rid + "_shop", rid + "_home"
    engine.paint_tiles(rid, [{"x": x, "y": y, "tile_id": "cobble" if y in (7, 8) else "grass"}
                             for x in range(22) for y in range(14)])
    for target, label, role, x, roof in ((sid, "晨光咖啡馆", "cafe", 3, "#bf6150"),
                                         (dorm, "店员宿舍", "home", 13, "#648689")):
        engine.create_building_subworld(rid, name=label, role=role, ext_x=x, ext_y=3,
                                        interior_space_id=target, roof_color=roof, building_id=target)
    def place(bp, x, y, room=sid):
        return engine.place_from_blueprint("default_" + bp, room, x, y)["entity_id"]

    for bp, x, y in (("plant", 1, 1), ("plant", 10, 6), ("bookshelf", 8, 1),
                     ("desk", 1, 5), ("sofa", 1, 6), ("wall_clock", 6, 0)):
        place(bp, x, y)
    counter = place("desk", 6, 3)
    storage = place("fridge", 10, 1)
    engine.upsert_space_zone(dorm, dict(zone_id="staff", name="店员卧室", x=1, y=1,
                                        w=5, h=5, zone_usage="dorm"))
    bed = place("bed", 2, 2, dorm)
    place("bookshelf", 8, 1, dorm)
    aid = engine.import_actor(name="小满", actor_id=rid + "_staff", space_id=sid, x=4, y=2,
                              is_native_npc=True, native_realm_id=rid)["actor_id"]
    engine.set_actor_home_space(aid, dorm, home_zone_id="staff", home_bed_id=bed)
    shop = dict(space_id=sid, dorm=dorm, candidate=aid, counter=counter, storage=storage, bed=bed,
                machine="", price=25, open=False)
    state = create(difficulty, seed, shop)
    world = engine._world
    world["tycoon_by_realm"][rid] = state
    world["entities"][counter].update(name="咖啡柜台", traits={}, business_asset=dict(realm=rid, kind="counter"))
    world["entities"][storage].update(name="原料储物柜", traits={}, solid=True, brief="接收供应商送货的储物柜。",
                                       detail="在经营面板派小满将原料送往柜台。",
                                       business_asset=dict(realm=rid, kind="storage"))
    if RULES[difficulty]["starter_machine"]:
        Site(engine, rid).install()
    world["active_space_id"] = sid
    engine.ensure_player_avatar(space_id=sid)
    return rid


class Commute:
    def __init__(self, engine, realm, actor):
        self.engine = engine
        self.realm = realm
        self.world = engine._world
        self.entities = self.world["entities"]
        self.aid = actor

    def travel(self, actor, target, *, stride=1):
        sid = actor["space_id"]
        door = None
        if sid != target["space_id"]:
            dest = target["space_id"] if sid == self.realm else self.realm
            door = next((e for e in self.engine._walk_entities_locked(sid, doors=True) if e["space_id"] == sid
                         and e["traits"].get("portal", {}).get("target_space_id") == dest), None)
            if not door or door["traits"]["portal"].get("is_locked"):
                return "门未连通或已锁"
            target = door
        if self.engine.chebyshev_distance(actor, target) > 1:
            footprint = tuple(target.get("footprint", (1,1))) if self.world["spaces"][sid].get("town_floor") else (1,1)
            street = self.world["spaces"][sid]
            if (stride > 1 and sid == self.realm and street.get("valley_seed") is not None
                    and street["tiles"].get(f"{actor['x']},{actor['y']}") in ("grass", "flower_grass", "sand")):
                # Paved routes keep the full stride. A field or an unpaved
                # doorstep is still usable for commuting and carrying stock.
                stride -= 1
            route = self.engine.plan_actor_route(self.aid, sid, target["x"], target["y"],
                                                  reach=1, stride=stride, avoid_actors=True, footprint=footprint)
            if len(route) < 2:
                return "通路受阻"
            # One sequence number per committed cell. Keep a bounded trail for
            # clients that poll less frequently than the simulation advances.
            for cell in route[1:]:
                previous = actor["last_path"]
                if not self.engine.advance_live_route(self.aid, sid, actor["move_seq"], cell,
                                                       persist=False, include_frame=False):
                    return "通路受阻"
                path = actor["last_path"]
                if stride > 1 and previous and previous[-1] == path[0]:
                    actor["last_path"] = previous[-48:] + path[1:]
        elif door:
            previous = self.world["active_space_id"]
            self.engine._perform_portal_enter_locked(actor, door, blocked_approach=True)
            self.world["active_space_id"] = previous
        else:
            return "到达"
        return "通勤中"


class Site(Commute):
    def __init__(self, engine, realm, actor=None):
        super().__init__(engine, realm, actor)
        self.shop = self.world["tycoon_by_realm"][realm]["businesses"]["cafe_01"]
        self.sid = self.shop["space_id"]
        self.aid = actor or self.shop["candidate"]

    def for_worker(self, aid):
        return self if aid == self.aid else Site(self.engine, self.realm, aid)

    def hire_helper(self):
        aid = self.realm + "_helper"
        if aid in self.world["actors"]:
            if self.world["actors"][aid].get("native_realm_id") != self.realm:
                raise Rejected("应聘者身份冲突。")
            self.engine.set_actor_status(aid, "active")
        else:
            self.engine.import_actor(name="小禾", actor_id=aid, space_id=self.sid, x=3, y=4,
                                     is_native_npc=True, native_realm_id=self.realm)
        self.shop["helper"] = aid
        return aid

    def reverse_install(self):
        machine = self.entities[self.shop["machine"]]
        if self.slots() == 2:
            machine["name"] = "单槽咖啡机"
            machine["business_asset"]["slots"] = 1
        else:
            del self.entities[self.shop["machine"]]
            self.shop["machine"] = ""

    def slots(self):
        eid = self.shop["machine"]
        return self.entities[eid]["business_asset"]["slots"] if eid else 0

    def install(self):
        if not self.slots():
            if not self.engine._is_floor_walkable_locked(self.world["spaces"][self.sid], 4, 3):
                raise Rejected("咖啡机位置 (4, 3) 被占用。", "reserved")
            bp = self.engine._builtin_blueprints["default_coffee_maker"]
            machine = self.engine._instantiate_blueprint_locked(bp, self.sid, "space:" + self.sid, 4, 3, 0)
            machine.update(traits={}, solid=True, name="单槽咖啡机", brief="在经营面板制作拿铁。",
                           detail="每杯需要一份豆、一份奶，耗时 4 分钟。",
                           business_asset=dict(realm=self.realm, kind="processor", slots=1))
            self.shop["machine"] = machine["entity_id"]
            self.entities[machine["entity_id"]] = machine
        else:
            machine = self.entities[self.shop["machine"]]
            machine["name"] = "双槽咖啡机"
            machine["business_asset"]["slots"] = 2

    def batches(self, location="counter"):
        return {eid: e["business_asset"] for eid, e in self.entities.items()
                if e["parent_id"] == "entity:" + self.shop[location] and e.get("business_asset")}

    def put_batch(self, eid, location):
        dest = self.entities[self.shop[location]]
        item = self.entities[eid]
        item.update(parent_id="entity:" + dest["entity_id"], space_id=self.sid,
                    x=dest["x"], y=dest["y"], z=-1)
        item.pop("inventory_slot", None)

    def carry(self, task):
        worker = self.world["actors"][self.aid]
        if worker["actor_status"] != "active" or worker["posture"] != "standing":
            return "等待店员返岗"
        picking = task["stage"] == "pickup"
        target = self.entities[self.shop["storage" if picking else "counter"]]
        status = self.travel(worker, target)
        batch = self.entities[task["batch"]]
        if not picking:
            batch.update(x=worker["x"], y=worker["y"])
        if status != "到达":
            return ("前往储物柜" if picking else "搬往柜台") if status == "通勤中" else status
        if picking:
            try:
                slot = self.engine._free_pack_slot_locked(worker)
            except ValueError:
                return "店员背包已满"
            self.engine._store_in_pack_locked(worker, batch, slot)
            task["stage"] = "carrying"
            return "已取货"
        self.put_batch(task["batch"], "counter")
        task["stage"] = "done"
        return "交货完成"

    def make_batch(self, item, quantity, cost, minute, source):
        parent = "entity:" + self.shop["counter"]
        bp = self.engine._builtin_blueprints["default_hot_drink" if item == "latte" else "default_snack"]
        ent = self.engine._instantiate_blueprint_locked(bp, self.sid, parent, 6, 3, -1)
        asset = dict(realm=self.realm, kind="commodity", item=item, quantity=quantity,
                     cost=cost, quality=1, minute=minute, source=source)
        ent.update(name=ITEMS[item], traits={}, business_asset=asset, traces=[], brief="柜台库存", detail=ITEMS[item])
        self.entities[ent["entity_id"]] = ent
        return ent["entity_id"], asset

    def remove_batch(self, eid):
        del self.entities[eid]

    def name(self):
        return self.world["actors"][self.aid]["name"]

    def check_worker(self, temporary):
        a = self.world["actors"].get(self.aid)
        if not a or a.get("actor_status") != "active" or self.engine._realm_space_id_locked(a["space_id"]) != self.realm:
            raise Rejected("应聘者不在本镇。")
        if temporary:
            return
        home = self.engine._resolve_actor_home_assignment_locked(a, self.realm)
        bed = self.entities.get(home["bed_id"])
        key = any(e.get("room_key_owner_id") == self.aid and e.get("room_key_space_id") == home["space_id"]
                  and e.get("room_key_zone_id") == home["zone_id"] for e in self.entities.values())
        shared = any(other["actor_id"] != self.aid and other.get("home_beds", {}).get(self.realm) == home["bed_id"]
                     for other in self.world["actors"].values())
        if (not key or shared or not home["zone_id"] or home["bed_id"] != self.shop["bed"]
                or not self.engine._bed_in_home_locked(a, bed, home["space_id"], home["zone_id"])):
            raise Rejected("正式雇佣需要本镇宿舍的独立床位和房间钥匙，可先雇短工。")

    def ready(self, aid):
        a = self.world["actors"].get(aid)
        machine = self.entities.get(self.shop["machine"])
        return bool(a and machine and a["space_id"] == self.sid and a["posture"] == "standing"
                    and a.get("actor_status") == "active" and self.engine.chebyshev_distance(a, machine) <= 1)

    def player_ready(self):
        return self.ready(self.engine.player_actor_id(self.realm))

    def worker_ready(self):
        return self.ready(self.aid)

    def can_sleep(self):
        return all(a.get("is_player") or a["posture"] == "resting" or a.get("actor_status") == "missing"
                   or self.engine._realm_space_id_locked(a["space_id"]) != self.realm
                   for a in self.world["actors"].values())

    def staff_status(self, working, t):
        a = self.world["actors"].get(self.aid)
        if not a or a.get("actor_status") != "active" or self.engine._realm_space_id_locked(a["space_id"]) != self.realm:
            return "缺勤"
        if self.aid == self.shop.get("helper") and not 480 <= t < 1080:
            if t >= 1080:
                self.engine.set_actor_status(self.aid, "missing", status_note="短工已下班")
                return "已下班"
            return "等待上班"
        if 480 <= t < 1080:
            if a["posture"] == "resting":
                self.engine._clear_actor_rest_locked(a)
            if not self.slots():
                return "缺少咖啡机"
            if not self.worker_ready():
                return self.travel(a, self.entities[self.shop["machine"]])
            return "在岗" if working else "待上班"
        if a["posture"] == "resting":
            return "休息中"
        bed = self.entities.get(self.shop["bed"])
        if not bed:
            return "缺少床位"
        status = self.travel(a, bed)
        if status == "到达":
            if 360 <= t < 480:
                return "待上班"
            if bed["traits"]["restable"].get("occupied_by") not in ("", None, self.aid):
                return "床位被占用"
            a.update(posture="resting", resting_on_id=self.shop["bed"])
            bed["traits"]["restable"]["occupied_by"] = self.aid
            return "休息中"
        return status
