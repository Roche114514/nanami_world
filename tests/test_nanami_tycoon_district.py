"""Integrated street plans, portal geometry, interior use and edit transactions."""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from _shinsekai import WORLD_CODE
from plugins.nanami_world import engine as engine_module
from plugins.nanami_world.engine import WorldEngine
from plugins.nanami_world.world_page import _ok_with_snap
from plugins.nanami_world.tycoon import district, interiors, renovation, rooms
from plugins.nanami_world.tycoon.planning import Planner, SURFACES
from plugins.nanami_world.tycoon.state import Rejected, validate


class DistrictTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.reload()

    def reload(self):
        self.e = WorldEngine(code_dir=WORLD_CODE, data_root=self.root, project_root=self.root)
        self.addCleanup(self.e.stop_tycoon)
        self.assertFalse(self.e._read_only_error, self.e._read_only_error)

    def start(self, start="grown", seed=42):
        self.rid = self.e.create_tycoon("林湾", mode="town", start=start, seed=seed)["realm_id"]

    @property
    def s(self):
        return self.e._world["tycoon_by_realm"][self.rid]

    def command(self, operation, **params):
        revision = self.s["revision"]
        return dict(operation=operation, command_id="test-"+str(revision), realm_id=self.rid,
                    expected_revision=revision, **params)

    def run_op(self, operation, **params):
        result = self.e.tycoon_command(self.command(operation,**params))
        validate(self.e._world)
        return result

    def edit(self, sid, **params):
        return self.run_op("renovate", room_id=sid,room_revision=self.s["rooms"][sid]["revision"],**params)

    def draft(self, sid):
        return deepcopy(renovation.default_layout(self.s["rooms"][sid]))

    def test_mayor_and_residents_can_cross_and_still_talk(self):
        self.start()
        rid = self.rid
        pid = self.e.player_actor_id(rid)
        first, second = list(self.s["residents"])[:2]
        actors = self.e._world["actors"]
        player, neighbor = actors[pid], actors[first]
        px, py = player["x"], player["y"]
        nx, ny = neighbor["x"], neighbor["y"]
        self.assertEqual((px,py+1), (nx,ny))
        # The single-step test, the movement masks and the roster all agree.
        def path(aid, x,y):
            return self.e.plan_actor_route(aid,rid,x,y,reach=0,stride=2,avoid_actors=True)
        self.assertEqual(path(pid,nx,ny), [(px,py),(nx,ny)])
        self.assertEqual(path(first,px,py), [(nx,ny),(px,py)])
        self.assertFalse(path(second,nx,ny))
        self.assertTrue(self.e.step_player_move(pid,0,1,space_id=rid)["moved"])
        result = self.e.player_interact_front(pid,target_kind="actor",target_id=first)
        self.assertEqual((result["kind"],result["target_actor_id"]), ("talk_actor",first))
        self.assertTrue(self.e.step_player_move(pid,0,1,space_id=rid)["moved"])
        self.assertEqual((neighbor["x"],neighbor["y"]), (nx,ny))
        self.assertTrue(self.e.advance_live_route(first,rid,neighbor["move_seq"],(nx,ny+1),persist=False))
        self.assertEqual((player["x"],player["y"]), (neighbor["x"],neighbor["y"]))
        # Space transitions still require a portal, even with a resident nearby.
        door = next(e for e in self.e._world["entities"].values()
                    if e["space_id"]==rid and e["traits"].get("portal",{}).get("target_space_id")==rid+"_home")
        self.assertFalse(path(pid,door["x"],door["y"]))
        target = door["traits"]["portal"]
        neighbor.update(space_id=rid+"_home",x=target["target_x"],y=target["target_y"])
        self.e.enter_portal(door["entity_id"], actor_id=pid)
        self.assertEqual((player["space_id"],player["x"],player["y"]),
                         (rid+"_home",neighbor["x"],neighbor["y"]))

    def test_only_new_districts_allow_shared_cells(self):
        self.start(None)
        pid = self.e.player_actor_id(self.rid)
        npc = self.e._world["actors"][next(iter(self.s["residents"]))]
        sp = self.e._world["spaces"][self.rid]
        with self.e._lock:
            blocked,_ = self.e._build_walk_masks_locked(self.rid,ignore_actor_id=pid)
            self.assertIn((npc["x"],npc["y"]),blocked)
            self.assertFalse(self.e._is_floor_walkable_locked(sp,npc["x"],npc["y"],ignore_actor_id=pid))

    def test_town_frame_reuses_only_current_map_and_live_sight(self):
        self.start()
        rid = self.rid
        sid = rid+"_home"
        def get(key, hint):
            return _ok_with_snap(self.e,space_id=key,town_cache=hint)
        full = get(rid,None)
        cache = dict(realm_id=rid,layout=full["snapshot"]["street_view"]["layout"],street=True)
        with patch.object(self.e,"snapshot_for_ui",wraps=self.e.snapshot_for_ui) as snapshots:
            same = get(rid,cache)
            self.assertEqual(snapshots.call_count,1)
        self.assertEqual(same["terminal"],full["terminal"])
        self.assertNotIn("snapshot",same)
        frame = same["town_frame"]
        self.assertFalse({"space","tile_catalog","palettes","blueprints","stamps","host_characters"} & frame.keys())
        self.assertTrue(all("tiles" not in p and p["realm_space_id"]==rid for p in frame["spaces"]))
        self.assertTrue(all(a["space_id"]==rid or a["space_id"].startswith(rid+"_") for a in frame["actors"]))
        refs = [e for e in frame["entities"] if e.get("street_ref")]
        self.assertTrue(refs)
        self.assertTrue(all("sprite" not in e for e in refs))
        # A page initially opened indoors has never seen full outdoor entities.
        no_refs = get(rid,dict(cache,street=False))["town_frame"]
        self.assertFalse(any(e.get("street_ref") for e in no_refs["entities"]))
        inside = get(sid,cache)["town_frame"]
        self.assertTrue(inside["street_view"]["outdoors"])
        for row in inside["street_view"]["outdoors"]:
            self.assertLessEqual(row.keys(),{"entity_id","x","y","z","traits"})
            self.assertLessEqual(row["traits"].keys(),{"switchable"})
        self.assertTrue(all("sprite" in e for e in inside["entities"]))
        for stale in (None, {},dict(cache,layout=False),dict(cache,realm_id=sid),dict(cache,layout="old")):
            self.assertIn("tiles",get(rid,stale)["snapshot"]["space"])
        self.assertIn("snapshot",get("room_default",cache))
        self.run_op("mayor",facility="wood")
        changed = get(rid,cache)["town_frame"]
        self.assertGreater(changed["tycoon"]["revision"],frame["tycoon"]["revision"])
        self.assertEqual(changed["tycoon"]["development"]["mayor"],"wood")
        draft = self.draft(rid+"_cafe")
        draft["tiles"]["4,4"] = "tatami"
        self.edit(rid+"_cafe",layout=draft)
        rebuilt = get(rid,cache)["snapshot"]
        self.assertNotEqual(rebuilt["street_view"]["layout"],cache["layout"])
        self.assertEqual(next(p for p in rebuilt["spaces"] if p["space_id"]==rid+"_cafe")["tiles"]["4,4"],"tatami")

    def test_standard_json_world_save_can_be_reopened(self):
        with patch.object(engine_module,"orjson",None):
            self.start("settlement")
            self.run_op("mayor",facility="stone")
        self.reload()
        self.assertEqual(self.s["development"]["mayor"],"stone")
        self.assertEqual(self.e._world["spaces"][self.rid]["name"],"林湾")
        validate(self.e._world)

    def test_streets_reserve_the_whole_lot_and_landing(self):
        for seed in (0,1,2,3,4,5,11,17,42,99,155,200):
            for solo in (True,False):
                with self.subTest(seed=seed,solo=solo):
                    lots = district.starter_sites(seed,solo)
                    grid,heights,stairs,reserved = district.generate(seed,solo)
                    self.assertEqual(len(grid),128*96)
                    if seed==0:
                        self.assertEqual((grid,heights,stairs,reserved),district.generate(seed,solo))
                    busy = set(district.LAMPS) | set(district.NODES.values())
                    for site in lots.values():
                        area = district.footprint(site)
                        landing = district.front(site)
                        self.assertFalse(area & busy)
                        self.assertTrue(area | {landing} <= reserved)
                        self.assertTrue(all(grid[p]=="grass" for p in area))
                        self.assertIn(grid[landing],SURFACES)
                        self.assertEqual(len({heights.get(f"{x},{y}",0) for x,y in area | {landing}}),1)
                        busy.update(area)
                    self.assertTrue(stairs)
                    self.assertIn("wood_floor",grid.values())

    def test_suggested_sites_and_backwards_compatibility(self):
        self.start("settlement",43)
        planner = Planner(self.e._simulation_locked(self.rid))
        self.assertEqual((planner.width,planner.height,len(planner.owned)), (128,96,48))
        for kind,lot in self.s["sites"].items():
            if kind != "home":
                self.assertEqual(lot,planner.building(dict(x=lot["ext_x"],y=lot["ext_y"],
                                                           side=lot["entrance_side"]),kind))
        site = planner.building(dict(x=43,y=37,side="south"),"cafe")
        self.assertNotIn(planner.tile(*district.front(site)), SURFACES)
        self.run_op("construct", facility="cafe", lot=dict(x=43, y=37, side="south"))
        self.assertEqual(self.s["sites"]["cafe"], site)
        new = self.rid
        self.start(None)
        old = self.rid
        self.reload()
        plain = self.e.snapshot_for_ui(old)
        self.assertNotIn("street_view",plain)
        self.assertEqual((plain["space"]["width"],plain["space"]["height"]), (64,48))
        self.assertNotIn("footprints",plain["tycoon"]["land"])
        self.assertEqual(len(self.e.snapshot_for_ui(new)["street_view"]["rooms"]),1)
        self.assertEqual(self.e.tycoon_status(new)["development"]["project"]["lot"], site)
        with self.assertRaises(Rejected):
            self.run_op("renovate",room_id=new+"_home",room_revision=0,reset=True)

    @contextmanager
    def trial(self):
        # Use the engine's rollback path to isolate each orientation.
        class EndTrial(Exception):
            pass
        with self.assertRaises(EndTrial):
            with self.e._lock, self.e._tycoon_commit_locked():
                yield
                raise EndTrial

    def test_walk_index_matches_ground_and_room_doors_and_expires_on_rollback(self):
        self.start()
        engine = self.e
        sid = self.rid + "_market"
        rid = self.rid
        def survey():
            result = {}
            for key in (rid,sid):
                space = engine._world["spaces"][key]
                xs = range(55,71) if key == rid else range(space["width"])
                ys = range(40,55) if key == rid else range(space["height"])
                result[key] = (engine._build_walk_masks_locked(key,pass_interior_doors=True),
                               [(x,y,engine._is_floor_walkable_locked(space,x,y)) for y in ys for x in xs])
            return result
        with engine._lock:
            initial = survey()
            with self.trial():
                sim = engine._simulation_locked(rid)
                with engine._town_routes_locked(sim):
                    self.assertEqual(initial,survey())
                    self.assertTrue(all(e["space_id"] == rid for e in engine._walk_entities_locked(rid)))
                    self.assertTrue(all("portal" in e["traits"] for e in engine._walk_entities_locked(sid,doors=True)))
                    # Construction inserts rooms and an outside portal in the same batch.
                    before = len(engine._walk_entities_locked(rid, doors=True))
                    sim.dev.finish("hut",sim.s["sites"]["hut"])
                    self.assertEqual(len(engine._walk_entities_locked(rid, doors=True)),before+1)
                    during = survey()
                self.assertIsNone(engine._town_walk_index)
                self.assertEqual(during,survey())
            self.assertIsNone(engine._town_walk_index)
            self.assertEqual(initial,survey())

    def test_all_plans_and_directed_portals(self):
        rid,sid = "avenue","suite"
        compass = ["down","left","up","right"]
        for kind,size in district.SIZES.items():
            for angle,(side,(dx,dy)) in enumerate(district.DELTAS.items()):
                for seed in range(4):
                    with self.subTest(kind=kind,side=side,seed=seed),self.trial():
                        state = dict(seed=seed,rooms={},beds={},district_version=1)
                        self.e.create_space(name=rid,fixed_space_id=rid,width=24,height=24,wall_rows=0,space_kind="town")
                        lot = district.lot(4,4,side,size)
                        slots = rooms.build(self.e,rid,state,kind,sid,kind,lot,int(kind=="hut"))
                        world = self.e._world
                        plan = state["rooms"][sid]
                        self.assertEqual(plan["ground"], ["grass"] * (size[0]*size[1]))
                        rooms.validate(world,rid,state)
                        x,y = lot["door_x"]-4,lot["door_y"]-4
                        room = world["spaces"][sid]
                        self.assertEqual((room["width"],room["height"]),size[::-1] if dx else size)
                        self.assertEqual(room["building_group_id"],sid)
                        door,back = (next(e for e in world["entities"].values() if e["space_id"]==space
                                          and "portal" in e["traits"]) for space in (rid,sid))
                        step,foyer = interiors.entry_cells(room,back)
                        self.assertEqual(step,(x-dx,y-dy))
                        self.assertEqual(len(foyer),6)
                        self.assertTrue(foyer <= rooms.check(self.e,sid,plan))
                        if seed==0:
                            pid = self.e.ensure_player_avatar(space_id=rid)["actor_id"]
                            player = world["actors"][pid]
                            fx,fy = district.front(lot)
                            player.update(x=fx,y=fy)
                            self.e.enter_portal(door["entity_id"],actor_id=pid)
                            self.assertEqual((player["space_id"],player["x"],player["y"],player["facing"]),
                                             (sid,x-dx,y-dy,compass[(angle+2)%4]))
                            self.e.enter_portal(back["entity_id"],actor_id=pid)
                            self.assertEqual((player["space_id"],player["x"],player["y"],player["facing"]),
                                             (rid,fx,fy,compass[angle]))
                        if kind in ("cafe","arcade"):
                            rooms.expand(self.e,sid,plan,"coffee_maker" if kind=="cafe" else kind,rid)
                            self.assertEqual(plan["reserve"],[])
                            self.assertIn(slots["extra"],plan["fixtures"])
                            rooms.validate(world,rid,state)

    def test_rotated_construction_keeps_footprint_after_reload(self):
        self.start("wilderness")
        p = Planner(self.e._simulation_locked(self.rid))
        point = dict(x=42,y=38,side="west")
        lot = p.building(point,"hut")
        self.assertEqual((lot["ext_w"],lot["ext_h"]),(6,7))
        self.run_op("construct",facility="hut",lot=point)
        self.run_op("mayor",facility="build")
        with self.e._lock:
            self.e._advance_tycoon_locked(self.rid,150)
        self.reload()
        sid = self.rid+"_hut1"
        room = self.e._world["spaces"][sid]
        self.assertEqual((room["width"],room["height"]),(6,7))
        plan = self.s["rooms"][sid]
        self.assertEqual(plan["side"],"west")
        desk = next(k for k,v in plan["fixtures"].items() if v["design"]=="writing")
        self.assertEqual(self.e._world["entities"][desk]["footprint"],[1,2])
        rooms.check(self.e,sid,plan)
        validate(self.e._world)

    def test_catalog_footprints_prices_and_all_rotations(self):
        self.start()
        sid = self.rid+"_cafe"
        plan = self.s["rooms"][sid]
        initial = self.s["accounts"]["treasury"]
        for product, spec in renovation.catalog()["products"].items():
            for turns in range(4):
                with self.subTest(product=product, turns=turns), self.trial():
                    draft = self.draft(sid)
                    draft["furniture"] = [f for f in draft["furniture"] if f["id"] in plan["slots"].values()]
                    draft["furniture"].append(dict(product=product, x=3, y=0, turns=turns))
                    renovation.renovate(self.e._simulation_locked(self.rid),
                                        dict(room_id=sid, room_revision=0, layout=draft))
                    self.assertEqual(self.s["accounts"]["treasury"], initial-spec["price"])
                    new_id, = self.s["rooms"][sid]["fixtures"].keys() - plan["fixtures"].keys()
                    entity = self.e._world["entities"][new_id]
                    size = spec["footprint"]
                    self.assertEqual(entity["footprint"], size[::-1] if turns%2 else size)
                    self.assertNotIn("portable", entity["traits"])
                    validate(self.e._world)

    def test_paid_furniture_replay_restore_and_storage(self):
        self.start()
        sid = self.rid+"_cafe"
        cash = self.s["accounts"]["treasury"]
        draft = self.draft(sid)
        draft["wall"] = "teal"
        draft["tiles"]["4,4"] = "tatami"
        draft["furniture"].append(dict(product="plant",x=4,y=1,turns=0,price=0))
        draft["decor"].append(dict(design="flowers",u=9,v=9,turns=0,w=30))
        args = self.command("renovate",room_id=sid,room_revision=0,layout=draft)
        receipt = self.e.tycoon_command(args)
        self.assertEqual(receipt,self.e.tycoon_command(args))
        self.assertEqual(self.s["accounts"]["treasury"],cash-12)
        self.assertEqual(self.e.tycoon_status(self.rid)["today"]["renovation"],12)
        plan = self.s["rooms"][sid]
        self.assertEqual(plan["decor"][-1]["w"],1)
        self.assertEqual(self.e._world["spaces"][sid]["tiles"]["4,4"],"tatami")
        with self.assertRaisesRegex(Rejected,"更新"):
            self.run_op("renovate",room_id=sid,room_revision=0,layout=draft)
        eid = next(k for k,f in plan["fixtures"].items() if not f["origin"])
        self.edit(sid,reset=True)
        self.assertNotIn(eid,self.e._world["entities"])
        self.reload()
        self.assertIn(eid,self.s["rooms"][sid]["stored"])
        draft["furniture"][-1] = dict(id=eid,x=4,y=1,turns=1)
        self.edit(sid,layout=draft)
        self.assertEqual(self.s["accounts"]["treasury"],cash-12)
        self.assertIn(eid,self.e._world["entities"])
        self.assertFalse(self.s["rooms"][sid]["stored"])

    def test_failed_edits_are_atomic_and_protect_workstations(self):
        self.start()
        sid = self.rid+"_cafe"
        shop = self.s["businesses"]["cafe"]
        draft = self.draft(sid)
        before = deepcopy(self.e._world)
        x,y = self.s["rooms"][sid]["reserve"][0]
        invalid = [
            dict(furniture=[]),
            dict(furniture=draft["furniture"]+[dict(product="plant",x=4,y=4,turns=0)]),
            dict(furniture=draft["furniture"]+[dict(product="lamp",x=x,y=y,turns=0)]),
            dict(furniture=draft["furniture"]+[dict(product="plant",x=9,y=1,turns=0)]),
            dict(furniture=draft["furniture"]+[dict(product="chair",x=4,y=1,turns=True)]),
            dict(furniture=draft["furniture"]+[dict(id=shop["counter"],x=4,y=1,turns=0)]),
            dict(furniture=draft["furniture"]+[dict(id=self.s["businesses"]["arcade"]["station"],x=4,y=1,turns=0)]),
            dict(tiles={**draft["tiles"],"4,6":"wood_wall"}),
            dict(tiles={**draft["tiles"],**{str(x)+",3":"wood_wall" for x in range(9)}}),
            dict(tiles={**draft["tiles"],"0,0":"water"}),
            dict(decor=[dict(design="rug",u=8,v=11,turns=1)]),
            dict(decor=[dict(design="clock",u=8,v=12,turns=0)]),
            dict(wall="invalid"),
        ]
        for i,updates in enumerate(invalid):
            with self.subTest(i=i):
                with self.assertRaises(Rejected):
                    self.edit(sid,layout={**draft,**updates})
                self.assertEqual(self.e._world,before)
        self.run_op("expand",facility="cafe")
        self.edit(sid,reset=True)
        self.assertIn("extra",self.s["rooms"][sid]["slots"])

    def test_public_scene_has_no_container_or_trade_contents(self):
        self.start()
        sid = self.rid+"_cafe"
        plan = self.s["rooms"][sid]
        table_id = next(i for i,f in plan["fixtures"].items() if f["design"]=="dining")
        table = self.e._world["entities"][table_id]
        with self.e._lock, self.e._tycoon_commit_locked():
            note = self.e.place_from_blueprint("default_notebook", sid, table["x"], table["y"],
                                               note_text="此处为桌面笔记正文")
        self.assertEqual(note["parent_id"], "entity:"+table_id)
        root = self.e.snapshot_for_ui(self.rid)
        visible = root["street_view"]["rooms"][sid]["fixtures"]
        self.assertEqual(next(f for f in visible if f["entity_id"]==table_id)["edit_lock"],"存有物品")
        self.assertNotIn("此处为桌面笔记正文", str(root["street_view"]))
        draft = self.draft(sid)
        draft["furniture"] = [f for f in draft["furniture"] if f["id"]!=table_id]
        with self.assertRaisesRegex(Rejected,"存有物品"):
            self.edit(sid,layout=draft)
        inside = self.e.snapshot_for_ui(self.rid+"_market")
        self.assertEqual(len(root["street_view"]["rooms"]),7)
        self.assertTrue(inside["space"]["town_floor"])
        self.assertFalse(root["street_view"]["outdoors"])
        self.assertTrue(inside["street_view"]["outdoors"])
        for view in (root,inside):
            for room in view["street_view"]["rooms"].values():
                for row in room["fixtures"]+room["stored"]:
                    self.assertFalse({"business_asset","detail","traces","parent_id","sprite"} & row.keys())
                    self.assertLessEqual(set(row.get("traits",{})),{"switchable"})
            for row in view["street_view"]["outdoors"]:
                self.assertLessEqual(set(row.get("traits",{})),{"switchable"})

    def test_busy_bed_reload_and_next_shift(self):
        self.start()
        sid = self.rid+"_home"
        with self.e._lock:
            self.e._advance_tycoon_locked(self.rid,1030)
        self.reload()
        residents = self.s["residents"]
        home = self.e.snapshot_for_ui(self.rid)["street_view"]["rooms"][sid]
        locked = {f["entity_id"] for f in home["fixtures"] if f.get("edit_lock") == "正在使用"}
        self.assertEqual(locked, {r["bed"] for r in residents.values()})
        for aid,r in residents.items():
            self.assertEqual(self.e._world["actors"][aid]["resting_on_id"],r["bed"])
        tenant = next(iter(residents.values()))
        draft = self.draft(sid)
        bed = next(f for f in draft["furniture"] if f["id"]==tenant["bed"])
        bed["turns"] = (bed["turns"]+1)%4
        with self.assertRaises(Rejected):
            self.edit(sid,layout=draft)
        with self.e._lock:
            self.e._advance_tycoon_locked(self.rid,660)
        # At 10:10 the first coffee can still be brewing. Check attendance
        # here and count deliveries after the complete morning service.
        barista = self.s["businesses"]["cafe"]["worker"]
        self.assertIsNone(self.e._world["actors"][barista]["resting_on_id"])
        self.assertEqual(self.e._world["actors"][barista]["space_id"],self.rid+"_cafe")
        with self.e._lock:
            self.e._advance_tycoon_locked(self.rid,110)
        self.assertEqual(self.e.tycoon_status(self.rid)["today"]["facilities"]["cafe"]["served"],3)
        validate(self.e._world)

    def test_maps_do_not_alias_snapshot_or_failed_transaction(self):
        self.start()
        root = self.e.snapshot_for_ui(self.rid)
        view = next(s for s in root["spaces"] if s["space_id"]==self.rid)
        root["space"]["tiles"]["63,48"] = "water"
        self.assertEqual(view["tiles"]["63,48"],"stone_tile")
        view["elevations"].clear()
        raw = self.e._world["spaces"][self.rid]
        self.assertEqual(raw["elevations"]["63,48"],1)
        self.assertEqual(raw["tiles"]["63,48"],"stone_tile")
        with self.trial():
            street = self.e._world["spaces"][self.rid]
            street["tiles"].clear()
            street["buildings"][0]["door_x"] = 0
        self.assertEqual(self.e._world["spaces"][self.rid],raw)
        self.assertEqual(len(raw["tiles"]),128*96)
        self.assertGreater(raw["buildings"][0]["door_x"],0)

    def test_service_uses_moved_counter_seats_and_assigned_beds(self):
        self.start()
        sid = self.rid+"_cafe"
        counter = self.s["businesses"]["cafe"]["counter"]
        draft = self.draft(sid)
        next(f for f in draft["furniture"] if f["id"]==counter).update(x=4,y=2,turns=1)
        self.edit(sid,layout=draft)
        self.assertEqual(self.e._world["entities"][counter]["footprint"],[1,2])
        seen = set()
        queue_checked = False
        with self.e._lock, self.e._tycoon_commit_locked():
            sim = self.e._simulation_locked(self.rid)
            for _ in range(1440):
                sim.step()
                if not queue_checked and self.s["businesses"]["cafe"]["queue"]:
                    locks = renovation.edit_locks(self.e._world,self.s)
                    for eid in self.s["rooms"][sid]["slots"].values():
                        self.assertEqual(locks[eid], "有顾客等候")
                    queue_checked = True
                for aid,person in sim.people.items():
                    if not person.get("using_id"):
                        continue
                    actor = sim.actors[aid]
                    item = self.e._world["entities"][person["using_id"]]
                    self.assertEqual(actor["resting_on_id"],item["entity_id"])
                    self.assertEqual(item["traits"]["restable"]["occupied_by"],aid)
                    self.assertEqual((actor["x"],actor["y"]),(item["x"],item["y"]))
                    seen.add(actor["space_id"])
                    if actor["posture"]=="resting":
                        self.assertEqual(person["using_id"],person["bed"])
            validate(self.e._world)
        self.assertTrue(queue_checked)
        self.assertEqual(seen,{sid,self.rid+"_home",self.rid+"_kitchen"})
        self.assertGreater(self.s["daily_reports"]["1"]["facilities"]["cafe"]["served"],0)
        self.reload()
        validate(self.e._world)
