"""Town starts and on-map work orders, using an isolated engine and real save files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from _shinsekai import WORLD_CODE
from plugins.nanami_world.engine import WorldEngine
from plugins.nanami_world.tycoon.interiors import check_access
from plugins.nanami_world.tycoon.state import Rejected, validate
from plugins.nanami_world.tycoon.development import PLANS


class DevelopmentScenario:
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sequence = 0
        self.reload()

    def reload(self):
        self.e = WorldEngine(code_dir=WORLD_CODE, data_root=self.root, project_root=self.root)
        self.addCleanup(self.e.stop_tycoon)
        self.assertFalse(self.e._read_only_error)

    def create(self, start="wilderness", **extra):
        self.rid = self.e.create_tycoon("开拓", mode="town", start=start, **extra)["realm_id"]
        self.pid = self.e.player_actor_id(self.rid)

    @property
    def s(self):
        return self.e._world["tycoon_by_realm"][self.rid]

    @property
    def d(self):
        return self.s["development"]

    def run_op(self, op, key="", /, **args):
        self.sequence += 1
        self.e.tycoon_command(dict(operation=op, facility=key, command_id=str(self.sequence),
                                    realm_id=self.rid, expected_revision=self.s["revision"], **args))
        validate(self.e._world)

    def advance(self, minutes):
        with self.e._lock:
            self.e._advance_tycoon_locked(self.rid, minutes)
        validate(self.e._world)


class DevelopmentTests(DevelopmentScenario, TestCase):
    def test_solo_camp_physical_work_then_export_and_reload(self):
        self.create()
        self.assertFalse(self.s["residents"])
        self.assertEqual(len(self.s["beds"]), 1)
        self.run_op("mayor","wood",manual=True)
        self.advance(45)
        self.assertEqual(self.d["stock"]["wood"],6)
        self.run_op("mayor","wood")
        self.advance(36)
        self.assertEqual(self.d["stock"]["wood"],10)
        self.run_op("construct","hut")
        self.assertEqual(self.s["accounts"]["treasury"],4160)
        self.assertFalse(self.d["huts"])
        self.advance(15)
        self.assertEqual(self.d["project"]["progress"],0)
        with self.assertRaises(Rejected):
            self.run_op("construct","cafe")
        self.run_op("mayor","build")
        self.advance(1)
        self.assertEqual(self.d["tasks"][self.pid]["quantity"],4)
        self.assertEqual(self.d["project"]["delivered"]["wood"],0)
        self.reload()
        self.advance(90)
        self.assertEqual(len(self.s["beds"]),3)
        self.assertEqual(self.d["stock"]["wood"],4)
        self.run_op("mayor","trade")
        self.advance(24)
        self.assertEqual(self.s["accounts"]["treasury"],4260)
        self.assertEqual(self.d["stock"]["wood"],0)
        self.run_op("mayor","wood")
        self.advance(35)
        self.run_op("mayor","trade")
        self.advance(25)
        self.assertEqual(self.d["orders"],1)
        self.assertEqual(self.d["stock"]["wood"],4)
        self.run_op("next_day")
        self.assertEqual(self.s["daily_reports"]["1"]["exports"],100)
        self.assertEqual(self.s["accounts"]["treasury"],4260)
        self.advance(20)
        self.assertEqual(self.s["accounts"]["treasury"],4360)

    def test_managed_companion_moves_into_new_cabin(self):
        actor = self.e.import_actor(name="晨星",host_character="晨星",space_id="room_default")["actor_id"]
        self.create(companion="actor-"+actor,seed=43)
        aid = next(iter(self.s["residents"]))
        self.assertEqual(self.s["residents"][aid]["source_actor_id"],actor)
        self.assertTrue(self.e._world["actors"][aid]["is_native_npc"])
        self.assertEqual(self.e._world["actors"][actor]["space_id"],"room_default")
        roster = self.e.tycoon_roster(self.rid)
        self.assertFalse(roster["beds"])
        self.assertNotIn("actor-"+actor, roster["candidates"])
        self.run_op("duties","build",resident=aid)
        self.run_op("wage",resident=aid,amount=5)
        self.run_op("construct","hut")
        self.advance(170)
        self.assertTrue(self.d["huts"])
        self.assertTrue(self.d["attendance"][aid])
        with self.assertRaises(Rejected):
            self.run_op("wage",resident=aid,amount=6)
        free = self.e.tycoon_roster(self.rid)["beds"]
        self.run_op("relocate",resident=aid,bed=next(iter(free)))
        self.reload()
        self.assertEqual(self.e._world["actors"][aid]["home_spaces"][self.rid],self.rid+"_hut1")
        self.run_op("next_day")
        self.assertGreater(self.s["accounts"]["actor/"+aid],0)
        self.assertEqual(sum(self.s["accounts"].values()),4160)

    def test_resident_crew_never_overdelivers_and_no_auto_construction(self):
        self.create("settlement")
        for aid in self.s["residents"]:
            self.run_op("duties","build",resident=aid)
        self.advance(100)
        self.assertFalse(self.d["project"])
        self.assertFalse(self.d["built"])
        self.run_op("construct","farm")
        self.advance(110)
        self.assertIn("farm",self.d["built"])
        self.assertEqual(self.d["stock"]["wood"],16)
        self.assertEqual(self.d["stock"]["stone"],14)
        self.assertFalse(self.d["project"])
        for aid in self.s["residents"]:
            self.run_op("duties","farm",resident=aid)
        self.run_op("production",item="grain",goal=10)
        self.advance(100)
        self.assertGreater(self.d["crop"],0)
        self.assertEqual(self.d["stock"]["grain"],6)
        self.advance(100)
        self.assertEqual(self.d["stock"]["grain"],10)
        self.assertEqual(self.d["crop"],0)
        self.assertFalse(self.s["businesses"])

    def test_mature_layout_service_diets_and_closed_accounts(self):
        self.create("grown",seed=17)
        for b in self.e._world["spaces"][self.rid]["buildings"]:
            check_access(self.e, b["interior_space_id"])
        for shop in ("cafe","arcade"):
            self.run_op("expand",shop)
            check_access(self.e,self.rid+"_"+shop)
        total = sum(self.s["accounts"].values())
        self.run_op("next_day")
        report = self.s["daily_reports"]["1"]
        self.assertGreater(report["meals"],0)
        self.assertEqual(report["meals"],self.d["meals"]*4)
        self.assertEqual(report["exports"],0)
        self.assertEqual(sum(self.s["accounts"].values()),total)
        for row in report["facilities"].values():
            self.assertEqual(row["served"],row["buyers"])
            self.assertLessEqual(row["served"],3)
        self.assertTrue(any("小麦" in h["text"] for h in self.d["history"]))
        self.reload()
        validate(self.e._world)

    def test_missing_materials_and_mid_trip_reassignment(self):
        self.create()
        self.run_op("construct","market")
        self.run_op("mayor","build")
        self.advance(40)
        self.assertEqual(self.d["project"]["progress"],0)
        self.assertEqual(self.d["project"]["delivered"],{"wood":6,"stone":2})
        for k in ("wood","stone"):
            self.run_op("mayor",k)
            self.advance(40)
        self.run_op("mayor","build")
        self.advance(1)
        self.run_op("mayor","")
        self.assertEqual(self.d["tasks"][self.pid]["phase"],"return")
        self.advance(12)
        self.assertEqual(self.d["stock"]["wood"],4)
        self.run_op("mayor","build")
        self.advance(90)
        self.assertIn("market",self.d["built"])
        self.assertEqual(self.d["stock"]["wood"],2)
        self.assertEqual(self.d["stock"]["stone"],2)

    def test_failed_interior_rolls_back_completion(self):
        self.create()
        self.run_op("construct","farm")
        self.run_op("mayor","build")
        with patch("plugins.nanami_world.tycoon.interiors.check_access",side_effect=Rejected("门厅受阻")):
            with self.assertRaises(Rejected):
                self.advance(90)
        self.assertNotIn(self.rid+"_farm",self.e._world["spaces"])
        self.assertEqual(self.d["stock"]["wood"],6)
        self.assertEqual(self.s["accounts"]["treasury"],4400-PLANS["farm"]["build"])
        self.advance(90)
        self.assertIn("farm",self.d["built"])

    def test_reserved_return_space_and_observer_cannot_teleport_cargo(self):
        self.create("settlement")
        aid = next(iter(self.s["residents"]))
        self.run_op("duties", "wood", resident=aid)
        self.run_op("mayor", "wood")
        self.advance(50)
        self.assertEqual(self.d["stock"]["wood"],24)
        self.run_op("mayor", "trade", manual=True)
        self.advance(60)
        self.assertEqual(self.d["stock"]["wood"],20)
        self.assertEqual(self.d["tasks"][self.pid]["phase"],"ship")
        self.assertEqual(self.e.ensure_player_avatar(space_id=self.rid+"_home")["space_id"], self.rid)
        self.run_op("mayor","")
        self.advance(15)
        self.assertEqual(self.d["stock"]["wood"],24)
        self.assertEqual(self.d["orders"],0)

    def test_solo_from_empty_valley_to_food_export(self):
        self.create()
        with self.assertRaises(Rejected):
            self.run_op("production",item="meal")
        for key in ("farm","warehouse","kitchen","market"):
            for item in ("wood","stone"):
                deficit = max(0, PLANS[key][item] - self.d["stock"][item])
                for _ in range((deficit+3)//4):
                    self.run_op("mayor",item)
                    self.advance(45)
            self.run_op("construct",key)
            self.run_op("mayor","build")
            self.advance(148)
            self.assertIn(key,self.d["built"])
        self.run_op("mayor","farm")
        self.advance(210)
        self.assertEqual(self.d["stock"]["grain"],8)
        for _ in range(2):
            self.run_op("mayor","kitchen")
            self.advance(60)
        self.assertEqual(self.d["stock"]["grain"],4)
        self.assertEqual(self.d["stock"]["meal"],8)
        self.run_op("next_day")
        self.run_op("production",item="meal")
        self.run_op("mayor","trade")
        self.advance(60)
        self.assertEqual(self.d["stock"]["meal"],2)
        self.assertEqual(self.s["accounts"],{"treasury":3250})
        self.assertEqual(self.s["ledger"][-1]["amount"],400)
        self.assertEqual(self.s["ledger"][-1]["kind"],"export")

    def test_export_timeout_returns_to_storage_without_payment(self):
        self.create()
        self.advance(898)
        self.run_op("mayor","trade")
        self.advance(35)
        self.assertFalse(self.d["orders"])
        self.assertEqual(self.d["stock"]["wood"],6)
        self.assertEqual(self.s["accounts"]["treasury"],4400)
