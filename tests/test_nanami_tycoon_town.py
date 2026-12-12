"""End-to-end local town simulation, isolated from the host save."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from _shinsekai import WORLD_CODE
from plugins.nanami_world.engine import WorldEngine
from plugins.nanami_world.heartbeat import WorldHeartbeat
from plugins.nanami_world.settings import WorldSettings
from plugins.nanami_world.tycoon.planning import Planner
from plugins.nanami_world.tycoon.state import Rejected, validate


class TownTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.reload()
        self.rid = self.e.create_tycoon("心愿镇", mode="town")["realm_id"]
        self.people = list(self.status()["residents"])
        self.seq = 0

    def reload(self):
        self.e = WorldEngine(code_dir=WORLD_CODE, data_root=self.root, project_root=self.root)
        self.addCleanup(self.e.stop_tycoon)

    def status(self):
        return self.e.tycoon_status(self.rid)

    def request(self, op, key="cafe", resident=""):
        self.seq += 1
        return dict(operation=op, facility=key, resident=resident, realm_id=self.rid,
                    command_id=str(self.seq), expected_revision=self.status()["revision"])

    def do(self, *args):
        self.e.tycoon_command(self.request(*args))
        return self.status()

    @property
    def town(self):
        return self.e._world["tycoon_by_realm"][self.rid]

    def advance(self, minutes):
        with self.e._lock:
            self.e._advance_tycoon_locked(self.rid, minutes)

    def test_generated_lots_landscape_and_committed_trail(self):
        sp = self.e._world["spaces"][self.rid]
        self.assertTrue(sp["elevations"] and sp["zones"])
        self.assertEqual([b["role"] for b in sp["buildings"]], ["home"])
        sites = self.status()["sites"]
        self.assertEqual(set(sites), {"home", "cafe", "arcade"})
        self.do("construct", "arcade")
        self.reload()
        self.do("construct")
        self.assertEqual(sites, self.status()["sites"])
        for b in self.e._world["spaces"][self.rid]["buildings"]:
            self.assertEqual(b["door_x"], sites[b["role"]]["door_x"])
            self.assertEqual(b["door_y"], sites[b["role"]]["door_y"])
        self.advance(2)
        actors = [self.e._world["actors"][aid] for aid in self.people]
        self.assertTrue(any(len(a["last_path"]) > 3 for a in actors))
        for a in actors:
            path = a["last_path"]
            if path:
                self.assertEqual(path[-1], [a["x"], a["y"]])
                self.assertEqual(len(path), 1+a["move_seq"])
                for p, q in zip(path, path[1:]):
                    self.assertEqual(abs(p[0]-q[0])+abs(p[1]-q[1]), 1)
        second = self.e.create_tycoon("环镇", mode="town", seed=43)["realm_id"]
        self.assertNotEqual(sp["tiles"], self.e._world["spaces"][second]["tiles"])

    def test_buy_pave_rotate_and_reload(self):
        def send(op, **kwargs):
            self.e.tycoon_command(dict(self.request(op), **kwargs))
        road = [dict(x=32, y=y) for y in range(20,12,-1)]
        with self.assertRaises(Rejected):
            send("buy_land", plot=0)
        with self.assertRaises(Rejected):
            send("pave", cells=road)
        for i in (12, 11):
            send("buy_land", plot=i)
        with self.assertRaises(Rejected):
            send("buy_land", plot=11)
        with self.assertRaises(Rejected):
            send("pave", cells=road[3:])
        # A walkable doorstep works before paving. Quoting it costs nothing.
        planner = Planner(self.e._simulation_locked(self.rid))
        self.assertEqual(planner.building(dict(x=33,y=12,side="west"), "cafe")["door_x"], 33)
        send("pave", cells=road)
        with self.assertRaises(Rejected):
            send("pave", cells=road)
        self.assertEqual(self.status()["accounts"]["treasury"], 4400 - 2*160 - 8*3)
        for key,x,side in (("cafe",33,"west"), ("arcade",28,"east")):
            send("construct", facility=key, lot=dict(x=x, y=12, side=side))
            self.do("assign", key, self.people[int(x == 28)])
        self.reload()
        self.assertEqual(self.status()["today"]["planning"], 344)
        self.assertIn(12, self.status()["land"]["owned"])
        self.assertEqual(self.e._world["spaces"][self.rid]["valley_seed"], 42)
        for b in self.e._world["spaces"][self.rid]["buildings"]:
            if b["role"] == "home":
                continue
            self.assertEqual(b["entrance_side"], "west" if b["role"] == "cafe" else "east")
            door = next(e for e in self.e._world["entities"].values() if
                        e["space_id"] == b["interior_space_id"] and "portal" in e["traits"])
            p = door["traits"]["portal"]
            self.assertEqual((p["target_x"], p["target_y"]), (32, 14))
        for shop in self.do("next_day")["last"]["facilities"].values():
            self.assertEqual(shop["served"], 3)

    def test_north_door_and_occupied_lots(self):
        for point in (dict(x=21,y=19),dict(x=30,y=23),dict(x=64,y=0),
                      dict(x=20,y=25,side="bad")):
            with self.assertRaises(Rejected):
                self.e.tycoon_command(dict(self.request("construct"),lot=point))
        self.assertEqual(self.status()["accounts"]["treasury"], 4400)
        self.e.tycoon_command(dict(self.request("construct"),lot=dict(x=20,y=25,side="north")))
        self.assertEqual(self.status()["sites"]["cafe"]["door_y"], 25)
        with self.assertRaises(Rejected):
            self.e.tycoon_command(dict(self.request("construct", "arcade"),lot=dict(x=20,y=25,side="south")))

    def test_zero_visitors_no_revenue_but_wages(self):
        self.do("construct")
        self.do("assign", "cafe", self.people[0])
        for r in self.town["residents"].values():
            r["last_visit"]["cafe"] = 1
        result = self.do("next_day")["last"]["facilities"]["cafe"]
        self.assertEqual((result["served"], result["income"], result["visits"]), (0, 0, 0))
        self.assertEqual(result["wage"], 18)
        self.assertFalse(self.town["orders"])

    def test_both_openings_and_deferred_second_shop(self):
        for difficulty, budget in (("standard", 4400), ("hardcore", 3000)):
            for first, second in (("cafe", "arcade"), ("arcade", "cafe")):
                with self.subTest(difficulty=difficulty, first=first):
                    self.rid = self.e.create_tycoon("内部循环", difficulty=difficulty, mode="town")["realm_id"]
                    ids = list(self.status()["residents"])
                    self.do("defer", second)
                    with self.assertRaises(Rejected):
                        self.do("construct", second)
                    self.do("construct", first)
                    self.do("assign", first, ids[int(first == "arcade")])
                    self.do("next_day")
                    self.reload()
                    self.assertEqual(self.status()["plans"][second]["petition"]["status"], "deferred")
                    self.do("resume", second)
                    self.do("construct", second)
                    self.do("assign", second, ids[int(second == "arcade")])
                    report = self.do("next_day")["last"]
                    self.assertEqual(report["total_cash"], budget + 400 - 2700)
                    for f in report["facilities"].values():
                        self.assertGreater(f["buyers"], 0)
                        self.assertEqual(f["served"], f["buyers"])
                    if difficulty == "hardcore":
                        with self.assertRaises(Rejected) as err:
                            self.do("expand")
                        self.assertEqual(err.exception.code, "insufficient_funds")

    def test_single_buyer_single_payment_and_supply_batch(self):
        self.do("construct")
        self.do("assign", "cafe", self.people[0])
        for aid in self.people[1:3]:
            self.town["residents"][aid]["last_visit"]["cafe"] = 1
        self.advance(180)
        buyer = self.people[3]
        wallet = "actor/"+buyer
        before = self.town["accounts"][wallet]
        result = self.do("next_day")
        f = result["last"]["facilities"]["cafe"]
        self.assertEqual((f["served"], f["income"], f["buyers"], f["visits"]), (1, 25, 1, 1))
        self.assertEqual(result["accounts"][wallet], before-25)
        order, = self.town["orders"].values()
        ledger = {r["id"]: r for r in self.town["ledger"]}
        self.assertEqual(ledger[order["receipt"]]["from"], wallet)
        self.assertEqual(ledger[order["kit"]["batch"]]["kind"], "supplies")
        self.assertEqual(order["buyer"], buyer)
        self.assertLess(order["arrived"], order["ended"])
        self.assertEqual(sum(result["accounts"].values()), 3600)
        self.reload()
        self.assertEqual(self.status(), result)

    def test_build_staff_expand_real_processing_times(self):
        self.assertEqual(len(self.status()["plans"]["cafe"]["supporters"]), 2)
        self.do("construct")
        self.do("assign", "cafe", self.people[1])
        self.do("next_day")
        self.do("assign", "cafe", self.people[0])
        self.do("next_day")
        self.do("expand")
        self.do("next_day")
        times = [min(o["ended"]-o["started"] for o in self.town["orders"].values()
                     if o["day"] == d and o["status"] == "成交") for d in (1, 2, 3)]
        self.assertGreater(times[0], times[1])
        self.assertGreater(times[1], times[2])
        self.assertTrue(all(o["buyer"] != o["operator"] for o in self.town["orders"].values()))
        validate(self.e._world)

    def test_invalid_or_duplicate_spend(self):
        for args in [("assign", "arcade", self.people[0]), ("expand",), ("brew",), ("construct", "farm")]:
            with self.assertRaises(Rejected):
                self.do(*args)
        buy = self.request("construct")
        stale = self.request("construct", "arcade")
        receipt = self.e.tycoon_command(buy)
        self.assertEqual(self.e.tycoon_command(buy), receipt)
        with self.assertRaises(Rejected) as err:
            self.e.tycoon_command(stale)
        self.assertEqual(err.exception.code, "stale_revision")
        for args in [("construct",), ("assign", "cafe", "foreign")]:
            with self.assertRaises(Rejected):
                self.do(*args)
        self.assertEqual(self.status()["accounts"]["treasury"], 3200)
        self.assertEqual(self.e.tycoon_report(self.rid, 1)["total"], 1)
        self.assertNotIn(self.rid + "_arcade", self.e._world["spaces"])

    def test_failed_construction_rolls_back_world_and_money(self):
        before = self.status()
        with patch.object(self.e, "place_from_blueprint", side_effect=ValueError("occupied")):
            with self.assertRaises(ValueError):
                self.do("construct")
        self.assertEqual(self.status(), before)
        with self.assertRaises(ValueError):
            self.e.create_space(name="绕过审批", parent_space_id=self.rid)
        self.assertNotIn(self.rid + "_cafe", self.e._world["spaces"])
        self.reload()
        self.assertEqual(self.status(), before)

    def test_real_commute_reload_mid_order_and_return(self):
        self.do("construct")
        aid = self.people[0]
        self.do("assign", "cafe", aid)
        self.advance(200)
        for _ in range(110):
            if any(o["status"] == "加工" for o in self.town["orders"].values()):
                break
            self.advance(1)
        order = next(o for o in self.town["orders"].values() if o["status"] == "加工")
        for who in (aid, order["buyer"]):
            self.assertEqual(self.e._world["actors"][who]["space_id"], self.rid + "_cafe")
        self.reload()
        self.assertEqual(self.town["orders"][order["id"]], order)
        self.do("next_day")
        sales = [r for r in self.town["ledger"] if r["source"] == order["id"]]
        self.assertEqual(len(sales), 1)
        self.assertEqual(self.e._world["actors"][aid]["space_id"], self.rid+"_home")

    def test_legacy_coexistence_and_deletion(self):
        old = self.e.create_tycoon("原版")
        self.do("construct")
        self.reload()
        self.assertEqual(self.e.tycoon_status(old["realm_id"]), old)
        self.e.delete_space(self.rid)
        self.assertFalse(set(self.people) & set(self.e._world["actors"]))
        self.assertEqual(self.e.tycoon_status(old["realm_id"]), old)

    def test_housing_social_growth_move_and_reload(self):
        a, b = self.people[:2]
        self.assertEqual(self.status()["residents"][a]["quality"], 80)
        beds = self.e.tycoon_roster(self.rid)["moves"][a]
        bed = next(e for e, r in beds.items() if r["mate"] == b)
        self.e.tycoon_command(dict(self.request("relocate", resident=a), bed=bed))
        for who in (a, b):
            self.assertEqual(self.status()["residents"][who]["quality"], 60)
        with self.assertRaises(ValueError):
            self.e.set_actor_home_space(a, "")
        for _ in range(4):
            self.do("next_day")
        self.reload()
        for who in (a, b):
            r = self.status()["residents"][who]
            self.assertEqual((r["relation"], r["quality"]), ("好友", 95))
            self.assertGreater(r["move_seq"], 0)
            self.assertEqual(self.e.get_actor_home_assignment(who)["bed_id"], r["bed"])

    def test_recruit_managed_profile_and_bed_race(self):
        cfg = self.root / "data" / "config"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg/"characters.yaml").write_text("- name: 晨星\n  character_brief: 喜欢读书\n", encoding="utf8")
        self.do("construct")
        self.do("construct", "arcade")
        before = self.e.tycoon_roster(self.rid)["candidates"].values()
        self.assertFalse(any(c["source"] == "pack" for c in before))
        original = self.e.import_actor(name="晨星", host_character="晨星", space_id="room_default",
                                       persona_brief="喜欢读书", map_style="portrait")
        data = self.e.tycoon_roster(self.rid)
        cid = next(k for k, row in data["candidates"].items() if row["name"] == "晨星")
        bed = next(iter(data["beds"]))
        with self.assertRaises(Rejected):
            self.e.tycoon_command(dict(self.request("recruit"), candidate=cid))
        req = dict(self.request("recruit"), candidate=cid, bed=bed)
        other = dict(self.request("recruit", "arcade"), candidate=cid, bed=bed)
        receipt = self.e.tycoon_command(req)
        self.assertEqual(self.e.tycoon_command(req), receipt)
        with self.assertRaises(Rejected):
            self.e.tycoon_command(other)
        with self.assertRaises(Rejected):
            self.e.tycoon_command(dict(self.request("recruit", "arcade"), candidate=cid, bed=bed))
        self.assertNotIn(cid, self.e.tycoon_roster(self.rid)["candidates"])
        self.reload()
        plan = self.status()["plans"]["cafe"]
        aid = plan["worker"]
        person = self.status()["residents"][aid]
        self.assertEqual(person["source"], "pack")
        self.assertEqual(person["source_actor_id"], original["actor_id"])
        actors = self.e._world["actors"]
        self.assertEqual(actors[original["actor_id"]]["space_id"], "room_default")
        self.assertEqual(actors[aid]["persona_brief"], "喜欢读书")
        self.assertEqual(actors[aid]["map_style"], "portrait")
        self.e.set_actor_appearance(original["actor_id"], map_style="doll")
        self.assertEqual(actors[aid]["map_style"], "doll")
        self.assertEqual(person["bed"], bed)
        self.assertEqual(self.e._world["actors"][aid]["host_character"], "晨星")
        self.assertTrue(person["talent"])
        self.assertGreater(min(person["skills"].values()), 3)
        self.assertLess(plan["options"][aid], plan["options"][self.people[0]])
        self.do("next_day")
        self.assertGreater(self.status()["accounts"]["actor/"+aid], 0)
        self.do("assign")
        self.assertEqual(self.e.get_actor_home_assignment(aid)["bed_id"], bed)

    def test_vacancy_petitions_are_from_actual_visitors(self):
        self.do("defer", "arcade")
        self.do("construct")
        r = self.do("next_day")
        f = r["last"]["facilities"]["cafe"]
        self.assertEqual(f["income"], 0)
        self.assertEqual(f["losses"], {"空岗": f["visits"]})
        self.e.tycoon_command(dict(self.request("defer"), reason="空岗"))
        self.do("next_day")
        self.reload()
        q = self.status()["plans"]["cafe"]["petition"]["issues"]["空岗"]
        self.assertEqual(set(q["voices"]), {o["buyer"] for o in self.town["orders"].values()})
        self.assertEqual((q["status"], q["day"]), ("deferred", 1))
        self.assertEqual(self.status()["plans"]["arcade"]["petition"]["status"], "deferred")
        self.do("assign", "cafe", self.people[0])
        self.assertFalse(self.status()["plans"]["cafe"]["petition"]["issues"])

    def test_locked_door_blocks_workers_and_customers(self):
        self.do("construct")
        self.do("assign", "cafe", self.people[0])
        door = next(e["entity_id"] for e in self.e._world["entities"].values()
                    if e["traits"].get("portal", {}).get("target_space_id") == self.rid + "_cafe")
        self.e._world["entities"][door]["traits"]["portal"]["is_locked"] = True
        f = self.do("next_day")["last"]["facilities"]["cafe"]
        self.assertEqual((f["wage"], f["income"], f["visits"]), (0, 0, 0))
        self.e._world["entities"][door]["traits"]["portal"]["is_locked"] = False
        self.assertGreater(self.do("next_day")["last"]["profit"], 0)

    def test_no_duplicate_posts_and_swap_rollback(self):
        a, b = self.people[:2]
        self.do("construct")
        self.do("construct", "arcade")
        self.do("assign", "cafe", a)
        with self.assertRaises(Rejected):
            self.do("assign", "arcade", a)
        self.do("assign", "arcade", b)
        self.advance(340)
        before = self.status()
        swap = dict(self.request("transfer", "arcade", a), source="cafe")
        with patch.object(self.e, "_save_world_locked", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.e.tycoon_command(swap)
        self.assertEqual(self.status(), before)
        self.e.tycoon_command(swap)
        self.reload()
        self.assertEqual(self.status()["plans"]["cafe"]["worker"], b)
        self.do("next_day")
        self.assertEqual({a,b}, {r["source"] for r in self.town["ledger"]
                         if r["kind"]=="wage" and r["business_id"]=="cafe"})
        validate(self.e._world)

    def test_invalid_petition_is_read_only(self):
        self.do("construct")
        self.do("next_day")
        path = self.root / "world.json"
        saved = json.loads(path.read_text(encoding="utf8"))
        issue = saved["tycoon_by_realm"][self.rid]["petitions"]["cafe"]["issues"]["空岗"]
        issue["voices"]["foreign"] = dict(day=1, quote="其他镇")
        path.write_text(json.dumps(saved), encoding="utf8")
        original = path.read_bytes()
        self.reload()
        self.assertIn("只读", self.e.snapshot_for_ui()["read_only_error"])
        with self.assertRaises(ValueError):
            self.e.create_tycoon("新镇", mode="town")
        self.assertEqual(path.read_bytes(), original)

    def test_old_town_waits_for_mayor_before_housing(self):
        self.do("construct")
        self.do("expand")
        self.do("assign", "cafe", self.people[0])
        path = self.root / "world.json"
        raw = json.loads(path.read_text(encoding="utf8"))
        state = raw["tycoon_by_realm"][self.rid]
        sid = self.rid + "_home"
        del raw["spaces"][sid], state["beds"], state["awaiting_homes"], state["town_opening"]
        raw["entities"] = {eid:e for eid,e in raw["entities"].items() if e["space_id"] != sid
                           and e.get("room_key_space_id") != sid
                           and e["traits"].get("portal", {}).get("target_space_id") != sid}
        for entity in raw["entities"].values():
            entity.pop("business_asset", None)
        for aid, r in state["residents"].items():
            for field in ("home_beds", "home_spaces", "home_zones"):
                raw["actors"][aid].pop(field, None)
            state["residents"][aid] = {k:r[k] for k in ("wish", "quote", "skills", "plaza")}
        for field in ("counter", "queue", "attendance", "visits"):
            del state["businesses"]["cafe"][field]
        state["rules_version"] = 3
        path.write_text(json.dumps(raw), encoding="utf8")
        original = path.read_bytes()
        self.reload()
        self.assertTrue(self.status()["awaiting_homes"])
        with self.assertRaises(Rejected):
            self.do("next_day")
        result = self.do("settle")
        self.assertEqual(state["accounts"], result["accounts"])
        self.assertEqual((result["plans"]["cafe"]["level"], result["plans"]["cafe"]["worker"]),
                         (2, self.people[0]))
        self.reload()
        self.assertEqual([p.read_bytes() for p in self.root.glob("world.pre-town-residents-*.json")], [original])
        self.assertFalse(self.status()["awaiting_homes"])
        self.assertEqual(self.do("next_day")["last"]["facilities"]["cafe"]["served"], 3)

    def test_no_model_internal_wallet_conservation_after_ledger_rollover(self):
        adapter = Mock()
        adapter.chat.side_effect = AssertionError("unexpected town model call")
        cfg = WorldSettings(heartbeat_use_llm=True, allow_ai_diary=True)
        heartbeat = WorldHeartbeat(self.e, lambda: cfg, project_root=self.root, adapter_provider=lambda: adapter)
        self.addCleanup(heartbeat.stop)
        with patch("plugins.nanami_world.text_compiler._ask_llm_json", side_effect=AssertionError) as ask:
            self.do("construct", "arcade")
            self.do("assign", "arcade", self.people[1])
            self.do("construct")
            self.do("assign", "cafe", self.people[0])
            for day in range(1, 32):
                if day <= 7:
                    heartbeat.step(advance_minutes=1200, force_autonomy=True, use_llm=True)
                    heartbeat._maybe_write_diary(self.people[0], "小满", "营业", [{"traits":{"inscribable":{}}}], cfg)
                r = self.do("next_day")
                self.assertEqual(r["last"]["day"], day)
                self.assertEqual(sum(r["accounts"].values()), 2100)
                self.assertGreater(sum(f["served"] for f in r["last"]["facilities"].values()), 0)
            ask.assert_not_called()
            adapter.chat.assert_not_called()
        self.reload()
        self.assertEqual(r, self.status())
        self.assertEqual(self.e.tycoon_report(self.rid, 1)["total"], 0)
        self.assertFalse(any(o["day"]==1 for o in self.town["orders"].values()))
        self.assertFalse(any(row["from"].startswith("external/") for row in self.town["ledger"]))
