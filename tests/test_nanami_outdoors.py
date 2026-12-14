"""Isolated save, worksite, movement and stock checks for Willow Bend."""
import json
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from test_nanami_tycoon_development import DevelopmentScenario
from plugins.nanami_world.town_builder import _town_reachable_cells
from plugins.nanami_world.tycoon import cargo, district, fields, landscape, roaming
from plugins.nanami_world.tycoon.planning import Planner
from plugins.nanami_world.tycoon.state import Rejected, validate


class OutdoorTests(DevelopmentScenario, TestCase):
    def start(self, start="wilderness", **kw):
        self.create(start, living=True, story=False, **kw)
        self.run_op("policy",rule="autonomy",enabled=False)

    @property
    def out(self):
        return self.s["outdoors"]

    @property
    def status(self):
        return self.e.tycoon_status(self.rid)

    @property
    def cell(self):
        return self.out["beds"]["garden"]["cells"][0]

    @property
    def room(self):
        return self.e._world["actors"][self.pid]["space_id"]

    @property
    def street(self):
        return self.e._world["spaces"][self.rid]

    def place(self, x, y, room=None):
        self.e.place_actor(self.pid,room or self.rid,x,y)

    def local(self, op, target="", verb="", **kw):
        self.run_op(op,room=self.room,target=target,verb=verb,**kw)

    def tend(self, verb, i=0, key="garden"):
        self.local("field_action",key,verb,index=i)

    def by(self, key):
        x,y=self.status["development"]["nodes"][key]
        self.place(x-1,y) if key in ("wood","stone") else self.place(x,y+1)

    def mine(self, key):
        for _ in range(4):
            node=self.out["nodes"][key]
            self.local("gather_node",key,"strike",cut=node["cut"])
            if self.out["nodes"][key]["due"]:
                return
        self.fail(key)

    def workers(self):
        return [a for a,w in self.status["development"]["site_workers"].items() if not w["block"]]

    def test_field_checks_distance_actions_and_full_cultivation_cycle(self):
        self.start()
        with self.assertRaises(Rejected):
            self.tend("till")
        self.place(43,43)
        for verb in ("water","harvest","sow"):
            with self.assertRaises(Rejected):
                self.tend(verb)
        self.tend("till")
        self.tend("sow")
        self.assertEqual(self.out["seeds"],8)
        with self.assertRaises(Rejected):
            self.tend("water")
        self.by("well")
        self.local("field_action",verb="fill")
        self.place(43,43)
        self.tend("water")
        self.advance(fields.GROW-1)
        with self.assertRaises(Rejected):
            self.tend("harvest")
        self.reload()
        self.assertEqual(self.out["water"],15)
        self.advance(1)
        self.tend("harvest")
        self.assertEqual(self.out["pack"],{"grain":1})
        self.assertEqual(self.status["outdoors"]["weight"],0)
        self.assertEqual(self.d["stock"]["grain"],0)
        self.assertEqual(self.cell,{"stage":"cut","ripe":0})
        with self.assertRaises(Rejected):
            self.tend("harvest")
        self.tend("sow")
        self.assertEqual(self.out["seeds"],7)
        self.by("depot")
        self.local("cargo",verb="deposit")
        self.assertEqual(self.d["stock"]["grain"],1)
        self.assertFalse(self.out["pack"])

    def test_old_stone_well_and_channel_fill_the_same_can(self):
        self.start("grown")
        well=next(e for e in self.e._world["entities"].values() if e["space_id"]==self.rid and "well" in e["tags"])
        scene=roaming.scene(self.e._world,self.s,self.rid,self.rid)
        self.assertEqual(scene["items"][well["entity_id"]]["use"],"well")
        self.place(well["x"],well["y"]+well["footprint"][1])
        self.local("field_action",well["entity_id"],"fill")
        self.assertEqual(self.out["water"],16)
        bed=self.out["beds"]["farm"]
        self.place(bed["x"],bed["y"])
        self.tend("sow",key="farm")
        self.tend("water",key="farm")
        self.assertEqual(self.out["water"],15)
        self.local("field_action","farm","fill")
        self.assertEqual(self.out["water"],16)

    def test_rain_waters_only_seeded_soil_and_seed_purchase_is_explicit(self):
        self.start()
        self.place(43,43)
        self.tend("till")
        self.tend("sow")
        self.s["weather"].update(current="rain",intensity=.7)
        self.advance(1)
        self.assertEqual(self.cell["stage"],"wet")
        self.assertEqual(self.out["water"],0)
        self.tend("till",1)
        self.assertEqual(self.out["beds"]["garden"]["cells"][1]["stage"],"tilled")
        self.out["seeds"]=0
        before=self.s["accounts"]["treasury"]
        with self.assertRaises(Rejected):
            self.tend("sow",1)
        self.tend("buy",1)
        self.assertEqual(self.s["accounts"]["treasury"],before-4)
        with self.assertRaises(Rejected):
            self.tend("buy",1)
        self.tend("sow",1)
        self.assertEqual(self.out["beds"]["garden"]["cells"][1]["stage"],"wet")
        self.assertEqual(self.out["seeds"],8)
        self.assertEqual(self.s["accounts"]["treasury"],before-4)

    def test_one_bed_one_worker_mid_row_handover_and_second_harvest_trip(self):
        self.start(companion="local")
        friend=self.s["village"]["friend"]
        self.by("well")
        self.local("field_action",verb="fill")
        self.place(43,43)
        for action in ("till","sow","water"):
            self.tend(action)
        ripe=self.cell["ripe"]
        self.run_op("work_duty","garden",resident=friend,enabled=True,focus="garden")
        with self.assertRaises(Rejected):
            self.tend("till",1)
        self.reload()
        self.advance(115)
        self.assertEqual(self.cell["ripe"],ripe)
        self.assertTrue(all(c["stage"]=="wet" for c in self.out["beds"]["garden"]["cells"]))
        self.assertFalse(self.out["focus"])
        self.assertEqual(self.out["seeds"],0)
        self.assertEqual(self.out["water"],15)
        self.advance(125)
        self.run_op("work_duty","garden",resident=friend,enabled=True,focus="garden")
        self.advance(95)
        self.assertEqual(self.d["stock"]["grain"],9)
        self.assertFalse(self.out["focus"])
        self.assertTrue(all(c["stage"]=="cut" for c in self.out["beds"]["garden"]["cells"]))

    def test_south_and_north_have_independent_claims_and_clocks(self):
        self.start("grown")
        a,b=self.workers()[:2]
        self.run_op("work_duty","farm",resident=a,enabled=True,focus="south")
        with self.assertRaises(Rejected):
            self.run_op("work_duty","farm",resident=b,enabled=True,focus="south")
        self.assertEqual(self.status["outdoors"]["bed_work"]["south"]["kind"],"wait")
        self.assertEqual(self.status["outdoors"]["bed_work"]["farm"]["kind"],"work")
        self.run_op("work_duty","farm",resident=b,enabled=True,focus="farm")
        self.run_op("work_duty","farm",resident=b,enabled=False)
        self.advance(158)
        self.assertTrue(all(c["stage"]=="wet" for c in self.out["beds"]["south"]["cells"]))
        self.assertTrue(all(c["stage"]=="tilled" for c in self.out["beds"]["farm"]["cells"]))
        self.advance(120)
        self.assertEqual(self.status["development"]["workplaces"]["farm"]["bed"],"south")
        self.run_op("mayor","farm",manual=True,focus="south")
        self.assertEqual(self.status["development"]["manual_step"]["bed"],"south")
        self.run_op("mayor","")
        self.assertFalse(self.out["focus"])

    def test_tree_expected_hit_receipts_regrowth_and_mayor_collision(self):
        self.start()
        node=next(k for k,n in self.out["nodes"].items() if n.get("native") and (n["x"],n["y"])==(43,39))
        self.place(42,39)
        args=dict(operation="gather_node",command_id="one-hit",realm_id=self.rid,room=self.rid,
                  expected_revision=self.s["revision"],target=node,verb="strike",cut=0)
        receipt=self.e.tycoon_command(args)
        self.assertEqual(self.e.tycoon_command(args),receipt)
        self.assertEqual(self.out["nodes"][node]["cut"],1)
        with self.assertRaises(Rejected):
            self.local("gather_node",node,"strike",cut=0)
        self.reload()
        self.mine(node)
        self.assertEqual(self.out["pack"],{"wood":4})
        self.assertFalse(self.e._world["entities"][node]["solid"])
        self.local("gather_node",node,"replant")
        self.reload()
        self.assertFalse(self.e._world["entities"][node]["solid"])
        self.place(43,39)
        self.advance(1440)
        self.assertTrue(self.out["nodes"][node]["due"])
        self.place(42,39)
        self.advance(1440)
        self.assertEqual(self.out["nodes"][node]["due"],0)
        self.assertTrue(self.e._world["entities"][node]["solid"])
        with self.assertRaises(ValueError):
            self.place(43,39)

    def test_heavy_cargo_drop_rollback_collect_and_cart(self):
        self.start()
        self.place(46,56)
        self.mine("n46_55")
        self.assertEqual(self.out["heavy"],dict(item="stone",quantity=6))
        with self.assertRaises(Rejected):
            self.run_op("mayor","wood",manual=False)
        with self.assertRaises(Rejected):
            self.local("cargo",verb="deposit")
        before=deepcopy(self.out)
        with patch.object(self.e,"_save_world_locked",side_effect=OSError):
            with self.assertRaises(OSError):
                self.local("cargo",verb="drop")
        self.assertEqual(before,self.out)
        self.local("cargo",verb="drop")
        pile=next(iter(self.out["piles"]))
        self.reload()
        self.local("cargo",pile,"pickup")
        with self.assertRaises(Rejected):
            self.local("cargo",pile,"pickup")
        self.by("depot")
        self.local("cargo",verb="deposit")
        self.assertEqual(self.d["stock"]["stone"],8)
        self.local("workshop","cart")
        self.assertEqual(self.status["outdoors"]["limit"],32)
        self.assertEqual(self.d["stock"]["stone"],6)
        self.assertEqual(self.d["stock"]["wood"],2)
        self.place(48,57)
        tree=next(k for k,v in self.out["nodes"].items() if v["x"]==48 and v["y"]==55)
        self.mine(tree)
        self.assertFalse(self.out["heavy"])
        self.assertEqual(self.out["pack"]["wood"],6)

    def test_bag_overflow_partial_deposit_and_marked_haul(self):
        self.start(companion="local")
        self.out["pack"]["wood"]=15
        self.place(39,37)
        self.mine("n39_38")
        self.assertEqual(cargo.weight(self.out),16)
        pile=next(iter(self.out["piles"]))
        self.assertEqual(self.out["piles"][pile]["quantity"],3)
        self.local("cargo",pile,"collect")
        self.by("depot")
        self.d["stock"]["wood"]=22
        self.local("cargo",verb="deposit")
        self.assertEqual(self.d["stock"]["wood"],24)
        self.assertEqual(self.out["pack"],{"wood":13})
        self.assertEqual(self.d["stock"]["stone"],3)
        self.run_op("policy",rule="autonomy",enabled=True)
        self.advance(110)
        self.assertNotIn(pile,self.out["piles"])
        self.assertGreaterEqual(self.d["stock"]["stone"],6)

    def test_explicit_tree_and_named_transport_lock_before_first_shift(self):
        self.start("grown")
        a,b=self.workers()[:2]
        target=self.status["development"]["workplaces"]["wood"]["resource"]
        self.run_op("work_duty","wood",resident=a,enabled=True,focus=target)
        with self.assertRaises(Rejected):
            self.run_op("work_duty","wood",resident=b,enabled=True,focus=target)
        self.assertNotEqual(self.status["development"]["workplaces"]["wood"]["resource"],target)
        self.run_op("work_duty","wood",resident=a,enabled=False)
        self.assertFalse(self.out["focus"])
        self.out["pack"]["stone"]=6
        self.local("cargo",verb="drop")
        pile=next(iter(self.out["piles"]))
        self.run_op("work_duty","haul",resident=a,enabled=True,focus=pile)
        with self.assertRaises(Rejected):
            self.local("cargo",pile,"pickup")
        self.reload()
        self.advance(180)
        self.assertEqual(self.d["stock"]["stone"],22)
        self.assertFalse(self.out["piles"])
        self.assertFalse(self.out["focus"])

    def test_workbench_bag_material_cancel_and_finished_delivery(self):
        self.start("grown")
        self.out["pack"]["grain"]=2
        self.d["stock"]["grain"]=80
        with self.assertRaises(Rejected):
            self.local("start_work","kitchen")
        self.place(5,7,self.rid+"_kitchen")
        self.local("start_work","kitchen")
        self.assertFalse(self.out["pack"])
        self.advance(6)
        self.run_op("mayor","")
        self.assertEqual(self.out["pack"],{"grain":2})
        self.assertFalse(self.d["tasks"])
        self.local("start_work","kitchen")
        self.advance(15)
        self.assertEqual(self.d["stock"]["meal"],4)
        self.assertEqual(self.status["development"]["manual_step"]["kind"],"return")
        self.reload()
        self.place(5,6,self.rid+"_kitchen")
        self.advance(1)
        self.assertEqual(self.d["stock"]["meal"],8)
        self.assertEqual(self.d["stock"]["grain"],80)
        self.assertFalse(self.out["pack"])
        self.assertFalse(self.d["mayor"])

    def test_upgraded_yard_requires_two_real_trips_and_survives_a_reload(self):
        self.start("grown")
        logger,carrier=self.workers()[:2]
        with self.assertRaises(Rejected):
            self.local("workshop","wood")
        self.by("wood")
        self.local("workshop","wood")
        with self.assertRaises(Rejected):
            self.local("workshop","wood")
        self.assertEqual(self.status["development"]["workplaces"]["wood"]["duration"],8)
        self.run_op("work_duty","wood",resident=logger,enabled=True)
        self.advance(180)
        self.assertEqual(self.d["stock"]["wood"],14)
        self.assertEqual(self.d["stock"]["stone"],12)
        pile=next(iter(self.out["piles"]))
        row=self.out["piles"][pile]
        self.assertEqual((row["quantity"],row["yard"],row["collect"]),(4,"wood",True))
        self.reload()
        self.run_op("work_duty","haul",resident=carrier,enabled=True,focus=pile)
        for _ in range(50):
            self.advance(1)
            if pile not in self.out["piles"]:
                break
        self.assertEqual(self.d["tasks"][carrier]["phase"],"return")
        self.assertEqual(self.d["stock"]["wood"],14)
        self.reload()
        self.advance(100)
        self.assertFalse(self.out["piles"])
        self.assertEqual(self.d["stock"]["wood"],18)
        self.assertFalse(self.out["focus"])

    def test_better_tools_apply_one_verb_per_row_and_never_overdraw(self):
        self.start()
        self.by("depot")
        self.local("workshop","tools")
        self.place(44,43)
        self.tend("till",1)
        self.assertEqual([c["stage"] for c in self.out["beds"]["garden"]["cells"]],["tilled"]*3+["grass"]*6)
        self.tend("sow",0)
        self.assertEqual(self.out["seeds"],7)
        self.assertEqual(self.out["beds"]["garden"]["cells"][2]["stage"],"tilled")
        self.out["water"]=1
        self.tend("water",1)
        self.assertEqual(self.out["water"],0)
        self.assertEqual(self.out["beds"]["garden"]["cells"][1]["stage"],"wet")
        self.assertEqual(self.cell["stage"],"sown")
        self.place(39,37)
        self.local("gather_node","n39_38","strike",cut=0)
        self.assertEqual(self.out["nodes"]["n39_38"]["cut"],2)
        self.local("gather_node","n39_38","strike",cut=2)
        self.assertEqual(self.out["pack"]["stone"],4)

    def test_can_open_a_trail_to_the_outermost_tree_but_not_past_the_map(self):
        self.start()
        for x in range(4,-1,-1):
            self.place(x+1,47)
            key=f"edge/{x}/47"
            self.assertEqual(self.street["tiles"][f"{x},47"],"wildwood")
            self.local("gather_node",key,"strike",cut=0)
            self.mine(key)
            self.assertEqual(self.street["tiles"][f"{x},47"],"grass")
        self.place(0,47)
        with self.assertRaises(Rejected):
            self.local("gather_node","edge/-1/47","strike",cut=0)
        self.assertEqual(self.out["pack"]["wood"],16)
        self.assertEqual(sum(row["quantity"] for row in self.out["piles"].values()),4)

    def test_forest_edge_rollback_and_changed_terrain_take_priority(self):
        self.start()
        self.place(43,22)
        key="edge/42/22"
        self.assertEqual(self.street["tiles"]["42,22"],"wildwood")
        self.local("gather_node",key,"strike",cut=0)
        self.local("gather_node",key,"strike",cut=1)
        with patch.object(self.e,"_save_world_locked",side_effect=OSError):
            with self.assertRaises(OSError):
                self.local("gather_node",key,"strike",cut=2)
        self.assertEqual(self.street["tiles"]["42,22"],"wildwood")
        self.assertFalse(self.out["pack"])
        self.local("gather_node",key,"strike",cut=2)
        self.assertEqual(self.street["tiles"]["42,22"],"grass")
        self.local("gather_node",key,"replant")
        self.street["tiles"]["42,22"]="cobble"
        self.advance(1440)
        self.assertEqual(self.street["tiles"]["42,22"],"cobble")
        self.assertNotIn(key,self.out["nodes"])

    def test_pending_job_protects_tree_from_a_previous_clearance_quote(self):
        self.start(companion="local")
        friend=self.s["village"]["friend"]
        loc=dict(x=42,y=36,side="east")
        town=self.e._simulation_locked(self.rid)
        cells={(x,y) for x in range(42,48) for y in range(36,43)}
        clear=[eid for eid,area in Planner(town).trees.items() if area & cells]
        self.assertIn("n45_36",clear)
        self.run_op("work_duty","wood",resident=friend,focus="n45_36",enabled=True)
        with self.assertRaises(Rejected):
            self.run_op("construct","hut",lot=loc,clear=clear)
        self.assertEqual(self.out["focus"].get(friend),"n45_36")
        self.assertIn("n45_36",self.out["nodes"])
        self.run_op("work_duty","wood",resident=friend,enabled=False)
        self.run_op("construct","hut",lot=loc,clear=clear)
        self.reload()
        self.assertNotIn("n45_36",self.out["nodes"])

    def test_old_save_backup_preserves_only_actual_crop_and_is_idempotent(self):
        self.start("grown")
        path=self.e._world_path
        world=json.loads(path.read_text(encoding="utf-8"))
        state=world["tycoon_by_realm"][self.rid]
        del state["outdoors"]
        state["development"]["crop"]=560
        original=json.dumps(world,ensure_ascii=False).encode("utf-8")
        path.write_bytes(original)
        self.reload()
        backups=list(path.parent.glob("world.pre-0.9.0-*.json"))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_bytes(),original)
        self.assertEqual(sum(cell["ripe"]==560 for bed in self.out["beds"].values() for cell in bed["cells"]),8)
        current=deepcopy(self.out)
        self.reload()
        self.assertEqual(current,self.out)
        self.assertEqual(list(path.parent.glob("world.pre-0.9.0-*.json")),backups)

    def test_layout_preserves_town_trees_doorways_and_two_usable_yards(self):
        for seed in (42,43,612):
            self.start(seed=seed)
            self.assertEqual(set(self.out["yards"]),{"wood","stone"})
            blocks=roaming.blocks(self.e._world,self.s,self.rid,self.rid)
            self.assertTrue(landscape.work_blocks(self.out)<=blocks)
            self.assertTrue(landscape.reserved(self.out).isdisjoint(
                (row["x"],row["y"]) for row in self.out["nodes"].values()))
            for k,e in self.e._world["entities"].items():
                if e["space_id"]!=self.rid or "tree" not in e["tags"]:
                    continue
                if 53<=e["x"]<=74 and 35<=e["y"]<=57:
                    self.assertNotIn(k,self.out["nodes"])
            for b in self.street["buildings"]:
                self.assertNotIn((b["door_x"],b["door_y"]),blocks)
            # Even the trees beyond the river's two ridges must be reachable
            # after opening a trail. Never assume that cliffs are walkable.
            cleared=deepcopy(self.street)
            for pos,tile in cleared["tiles"].items():
                if tile=="wildwood":
                    cleared["tiles"][pos]="grass"
            for node in self.out["nodes"].values():
                blocks.difference_update(landscape.area(node))
            for k,e in self.e._world["entities"].items():
                if e["space_id"]==self.rid and e["z"]==0 and e["solid"] and k not in self.out["nodes"]:
                    blocks.update(roaming.footprint(e))
            reached=_town_reachable_cells(cleared,district.CENTRE,blocks)
            for key,node in self.out["nodes"].items():
                self.assertTrue(any((x+u,y+v) in reached for x,y in landscape.area(node)
                                    for u in (-1,0,1) for v in (-1,0,1)),(seed,key))
            validate(self.e._world)
