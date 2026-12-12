"""Isolated regression for the first café. No host save, network, or persona needed."""
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import patch, Mock

from _shinsekai import WORLD_CODE
from plugins.nanami_world.engine import WorldEngine
from plugins.nanami_world.heartbeat import WorldHeartbeat
from plugins.nanami_world.settings import WorldSettings
from plugins.nanami_world.plugin import NanamiWorldPlugin
from plugins.nanami_world.tycoon.state import Rejected
from sdk.register import PluginCapabilityRegistry


class CafeTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.reload()
        self.sandbox = self.e.snapshot_for_ui()["active_space_id"]
        data = self.e.create_tycoon("测试镇")
        self.rid, self.shop = data["realm_id"], data["shop"]
        self.aid = self.shop["candidate"]
        self.seq = 0

    def reload(self):
        self.e = WorldEngine(code_dir=WORLD_CODE, data_root=self.root, project_root=self.root)
        self.addCleanup(self.e.stop_tycoon)

    def status(self):
        return self.e.tycoon_status(self.rid)

    def advance(self, minutes):
        with self.e._lock:
            while minutes:
                minutes -= self.e._advance_tycoon_locked(self.rid, minutes)

    def request(self, op, **kwargs):
        self.seq += 1
        return dict(realm_id=self.rid, command_id=str(self.seq), expected_revision=self.status()["revision"],
                    operation=op, **kwargs)

    def do(self, op, **kwargs):
        return self.e.tycoon_command(self.request(op, **kwargs))

    def supply(self, n=10):
        for item in ("coffee_beans", "milk"):
            self.do("purchase", quantity=n, item_id=item)

    def test_old_world_sandbox_and_unknown_schema(self):
        path = self.root / "world.json"
        self.assertIsNone(self.e.snapshot_for_ui(self.sandbox)["tycoon"])
        self.assertEqual(self.e.get_lighting(self.rid)["clock"], "06:00")
        self.assertEqual(self.e.snapshot_for_ui(self.shop["dorm"])["tycoon"], self.status())
        with self.assertRaises(ValueError):
            self.e.delete_space(self.shop["space_id"])
        self.e.delete_space(self.rid)
        saved = json.loads(path.read_text(encoding="utf8"))
        self.assertFalse(saved.pop("tycoon_by_realm"))
        self.assertFalse(saved["actors"])
        path.write_text(json.dumps(saved), encoding="utf8")
        self.reload()
        self.assertFalse(self.e._world["tycoon_by_realm"])
        rid = self.e.create_tycoon("新镇")["realm_id"]
        saved = json.loads(path.read_text(encoding="utf8"))
        saved["tycoon_by_realm"][rid]["schema_version"] = 99
        path.write_text(json.dumps(saved), encoding="utf8")
        original = path.read_bytes()
        self.reload()
        self.assertIn("只读", self.e.snapshot_for_ui()["read_only_error"])
        with self.assertRaises(ValueError):
            self.e.tick_physics(advance_minutes=10)
        self.assertEqual(path.read_bytes(), original)

    def test_preview_job_migration_backed_up_once(self):
        self.supply(1)
        self.do("brew")
        self.advance(1)
        path = self.root / "world.json"
        old = json.loads(path.read_text(encoding="utf8"))
        state = old["tycoon_by_realm"][self.rid]
        state["schema_version"] = 1
        storage = state["businesses"]["cafe_01"].pop("storage")
        old["entities"][storage].pop("business_asset")
        job = state["jobs"]["player"]
        job.pop("stage")
        job.pop("slot")
        path.write_text(json.dumps(old), encoding="utf8")
        prior = path.read_bytes()
        self.reload()
        self.advance(3)
        self.reload()
        self.assertEqual(self.status()["stock"]["latte"], 1)
        self.assertEqual(self.status()["today"]["purchases"], 10)
        backups = list(self.root.glob("world.pre-0.8.1-*.json"))
        self.assertEqual([p.read_bytes() for p in backups], [prior])

    def test_clock_leases_pause_freeze_and_reload(self):
        with patch("plugins.nanami_world.tycoon_engine.time.monotonic", return_value=100) as now, \
                patch("plugins.nanami_world.tycoon_engine.threading.Thread"):
            def ping(client, leave=False):
                return self.e.tycoon_session(self.rid, client, leave)["clock"]["minute"]
            self.assertEqual(ping("a"), 360)
            now.return_value += 0.5
            ping("b")
            self.do("speed", speed=3)
            now.return_value += 1.5
            self.assertEqual(ping("b"), 365)
            self.assertEqual(ping("a", True), 365)
            self.do("speed", speed=8)
            now.return_value += 1
            self.assertEqual(ping("b"), 373)
            self.do("speed", speed=0)
            now.return_value += 2
            self.assertEqual(ping("b"), 373)
            self.do("speed", speed=1)
            ping("b", True)
            now.return_value += 5000
            self.assertEqual(ping("b"), 373)
            ping("b", True)
        self.reload()
        self.assertEqual(self.status()["clock"]["minute"], 373)

    def test_same_minute_same_orders_weather_and_payroll(self):
        self.supply(15)
        self.do("hire")
        self.do("open")
        start = deepcopy(self.e._world)
        snapshots = []
        for speed in (1, 3, 8):
            self.e._world = deepcopy(start)
            self.do("speed", speed=speed)
            for _ in range(0, 960, 120):
                self.advance(120)
            s = self.e._world["tycoon_by_realm"][self.rid]
            snapshots.append([s[key] for key in ("accounts", "weather", "orders", "ledger", "daily_reports")])
        self.assertEqual(snapshots[0], snapshots[1])
        self.assertEqual(snapshots[1], snapshots[2])

    def test_quoted_price_blocked_operator_and_invalid_purchases(self):
        self.supply(2)
        self.do("brew")
        sid = self.shop["space_id"]
        pid = self.e.player_actor_id(sid)
        self.e.place_actor(pid, sid, 8, 6)
        self.advance(4)
        self.assertEqual(self.status()["jobs"]["player"]["remaining"], 4)
        self.e.place_actor(pid, sid, 5, 4)
        self.do("open")
        self.advance(146)
        self.do("price", price=999)
        self.do("sell", order_id="v510")
        self.advance(8)
        info = self.status()
        self.assertEqual(info["today"]["sales"], 25)
        self.assertEqual(info["today"]["lost"], {"定价过高":1})
        for bad in (-1, True, 101, 0.1, "10"):
            with self.assertRaises(Rejected):
                self.do("purchase", item_id="milk", quantity=bad)
        self.assertEqual(self.status(), info)
        rows = self.e.tycoon_report(self.rid, 1)["entries"]
        self.assertEqual(rows[-1]["batch"], rows[-2]["source"])
        self.assertEqual(rows[-2]["inputs"], [rows[0]["source"],rows[1]["source"]])

    def test_t03_exact_cost_cash_and_settlement(self):
        s = self.e._world["tycoon_by_realm"][self.rid]
        s["accounts"]["treasury"] = s["opening"] = 1000
        self.supply()
        for _ in range(10):
            self.do("brew")
            self.advance(4)
        self.do("open")
        self.advance(110)
        for index in range(8):
            if index:
                self.advance(8)
            self.do("sell", order_id=self.status()["queue"][0]["id"])
        self.do("close")
        self.do("hire")
        self.advance(1320 - 566)
        snap = self.status()
        self.assertEqual(snap["accounts"], {"treasury":1055, "actor/" + self.aid:40})
        self.assertEqual(snap["stock"]["latte"], 2)
        self.assertEqual([snap["last"][k] for k in ("sold","costs","profit","change","external")],
                         [8,80,75,55,95])
        self.reload()
        self.assertEqual(self.status(), snap)
        self.advance(90)
        skip = self.request("skip_night")
        result = self.e.tycoon_command(skip)
        self.reload()
        self.assertEqual(self.e.tycoon_command(skip), result)
        self.assertEqual(self.status()["clock"]["minute"], 1800)
        self.assertEqual(self.status()["accounts"], snap["accounts"])
        self.do("open")

    def test_atomic_retry_race_and_save_failure(self):
        before = deepcopy(self.e._world)
        buy = self.request("purchase", item_id="milk", quantity=1)
        with patch("plugins.nanami_world.engine._atomic_write_json", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.e.tycoon_command(buy)
        self.assertEqual(self.e._world, before)
        self.reload()
        receipt = self.e.tycoon_command(buy)
        self.assertEqual(self.e.tycoon_command(buy), receipt)
        with self.assertRaises(Rejected):
            self.e.tycoon_command({**buy, "quantity":2})
        self.do("purchase", item_id="coffee_beans", quantity=1)
        self.do("brew")
        self.do("open")
        self.advance(150)
        req = self.request("sell", order_id="v510")
        def submit(cmd):
            try:
                return self.e.tycoon_command(cmd)["operation"]
            except Rejected as error:
                return error.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(submit, [req, dict(req, command_id="other")]), ["sell","stale_revision"])
        self.reload()
        self.assertEqual(self.status()["stock"]["latte"], 0)
        self.assertEqual(self.status()["today"]["sold"], 1)
        self.assertEqual(self.status()["accounts"]["treasury"], 20015)

    def test_protected_entities_no_free_actions(self):
        self.supply()
        self.do("brew")
        sid = self.shop["space_id"]
        eid = self.shop["machine"]
        for fn, args in ((self.e.remove_entity,(eid,)), (self.e.apply_starter_pack,(sid,)),
                         (self.e.undo_build,(sid,)), (self.e.redo_build,(sid,)),
                         (self.e.place_from_blueprint,("default_coffee_maker",sid,1,4)),
                         (self.e.place_actor,(self.aid,self.sandbox,2,2))):
            with self.assertRaises(ValueError):
                fn(*args)
        self.assertIn("经营", self.e.execute_act(self.aid, eid, "drink"))
        self.assertIn("咖啡馆", self.e.execute_combine(self.aid, eid, self.shop["counter"]))
        self.assertNotIn("consumable", self.e._world["entities"][eid]["traits"])
        before = self.status()
        self.e.tick_physics(advance_minutes=1440)
        self.assertIsNone(self.e.try_skip_night(sid))
        self.assertEqual(self.status(), before)
        self.assertTrue(self.e.place_from_blueprint("default_coffee_maker",self.sandbox,2,2))
        self.assertNotEqual(self.e.player_actor_id(sid), self.e.player_actor_id(self.sandbox))

    def test_hire_eligibility_short_contract_and_parallel_work(self):
        self.supply()
        self.do("upgrade")
        self.e.set_actor_home_space(self.aid, "", realm_space_id=self.rid)
        with self.assertRaises(Rejected):
            self.do("hire")
        self.do("temp")
        self.do("open")
        self.advance(150)
        self.do("brew")
        self.assertEqual(len(self.status()["jobs"]), 2)
        self.advance(2)
        self.reload()
        self.advance(2)
        self.assertEqual(self.status()["stock"]["latte"], 1)
        self.assertEqual(self.status()["today"]["sold"], 1)
        self.assertEqual(self.e.tycoon_report(self.rid,1)["entries"][-1]["operator"], self.aid)
        self.advance(806)
        self.assertFalse(self.status()["employees"])
        self.assertEqual(self.status()["last"]["rent"], 0)

    def test_reserved_inputs_cancel_timeout_and_processing_reload(self):
        self.supply(1)
        self.do("brew")
        self.reload()
        info = self.status()
        self.assertEqual(info["stock"]["milk"], 0)
        milk = info["reservations"]["player"]["inputs"][1]
        self.assertEqual(self.e._world["entities"][milk]["business_asset"]["quantity"], 1)
        self.do("cancel_brew", job_id=info["jobs"]["player"]["id"])
        self.assertEqual(self.status()["stock"]["milk"], 1)
        self.do("brew")
        sid = self.shop["space_id"]
        pid = self.e.player_actor_id(sid)
        self.e.place_actor(pid, sid, 9, 6)
        self.advance(15)
        self.assertFalse(self.status()["reservations"])
        self.assertEqual(self.status()["stock"]["milk"], 1)
        self.e.place_actor(pid, sid, 5, 4)
        self.do("brew")
        self.advance(1)
        self.reload()
        self.assertNotIn(milk, self.e._world["entities"])
        with self.assertRaises(Rejected):
            self.do("cancel_brew", job_id=self.status()["jobs"]["player"]["id"])
        self.advance(3)
        self.assertEqual(self.status()["stock"], {"latte":1, "milk":0, "coffee_beans":0})

    def test_two_workers_one_last_pair_and_second_shift(self):
        self.do("upgrade")
        self.do("hire")
        self.do("helper")
        self.do("open")
        self.advance(158)
        self.assertEqual(len(self.status()["queue"]), 2)
        self.assertEqual([c["attendance"] for c in self.status()["employees"].values()], [9, 9])
        self.supply(1)
        self.advance(1)
        snap = self.status()
        self.assertEqual(len(snap["employees"]), 2)
        self.assertEqual(len(snap["reservations"]), 1)
        self.assertEqual(snap["stock"]["coffee_beans"], 0)
        self.assertIn("缺少原料", [worker["status"] for worker in snap["employees"].values()])
        self.reload()
        self.advance(4)
        self.assertEqual(self.status()["today"]["sold"], 1)
        self.assertEqual(self.status()["stock"]["latte"], 0)
        self.advance(887)
        self.assertEqual(self.status()["last"]["wages"], 120)
        self.assertEqual(len(self.status()["employees"]), 1)
        self.reload()
        self.do("skip_night")
        self.do("helper")
        self.assertEqual(len(self.status()["employees"]), 2)

    def test_upgrade_refund_replay_and_irreversible_after_use(self):
        self.do("upgrade")
        undo = self.request("undo_machine")
        receipt = self.e.tycoon_command(undo)
        self.reload()
        self.assertEqual(self.e.tycoon_command(undo), receipt)
        self.assertEqual(self.status()["accounts"]["treasury"], 20000)
        self.assertEqual(self.status()["today"]["machines"], 0)
        with self.assertRaises(Rejected):
            self.do("undo_machine")
        self.do("redo_machine")
        self.assertEqual(self.status()["slots"], 2)
        self.supply(1)
        self.do("brew")
        with self.assertRaises(Rejected):
            self.do("undo_machine")
        self.advance(4)
        self.reload()
        with self.assertRaises(Rejected):
            self.do("undo_machine")
        self.assertEqual(self.status()["accounts"]["treasury"], 19540)

    def test_haul_blocked_then_reload_with_cargo(self):
        self.do("hire")
        self.do("purchase", item_id="milk", quantity=7, destination="storage")
        self.assertEqual(self.status()["stock"]["milk"], 0)
        self.advance(150)
        self.do("haul")
        batch = self.status()["shop"]["haul"]["batch"]
        with self.assertRaises(Rejected):
            self.do("haul")
        with patch.object(self.e, "plan_actor_route", return_value=[]):
            self.advance(5)
        self.assertEqual(self.status()["shop"]["haul"]["status"], "通路受阻")
        self.assertEqual(self.status()["storage"]["milk"], 7)
        for _ in range(20):
            self.advance(1)
            if self.status()["shop"]["haul"]["stage"] == "carrying":
                break
        self.assertEqual(self.e._world["entities"][batch]["parent_id"], "inventory:" + self.aid)
        self.assertEqual(self.status()["stock"]["milk"], 0)
        self.reload()
        with self.assertRaises(ValueError):
            self.e.inventory_action(self.aid, "place", entity_id=batch)
        self.advance(15)
        self.assertNotIn("haul", self.status()["shop"])
        self.assertEqual(self.status()["stock"]["milk"], 7)
        self.assertEqual(self.status()["storage"]["milk"], 0)
        self.assertEqual(self.e._world["entities"][batch]["parent_id"], "entity:" + self.shop["counter"])
        self.reload()
        self.assertEqual(self.status()["today"]["purchases"], 42)
        self.assertEqual([r["kind"] for r in self.e.tycoon_report(self.rid,1)["entries"]], ["purchase","haul"])

    def test_full_display_stops_new_reservations(self):
        self.supply(13)
        for _ in range(12):
            self.do("brew")
            self.advance(4)
        with self.assertRaisesRegex(Rejected, "陈列柜已满"):
            self.do("brew")
        self.assertEqual(self.status()["stock"]["milk"], 1)
        self.do("open")
        self.advance(102)
        self.do("sell", order_id="v510")
        self.do("brew")
        self.advance(4)
        self.assertEqual(self.status()["stock"]["latte"], 12)

    def test_model_free_month_with_legacy_heartbeat(self):
        adapter = Mock()
        adapter.chat.side_effect = AssertionError("unexpected adapter call")
        cfg = WorldSettings(heartbeat_use_llm=True, allow_ai_diary=True)
        hb = WorldHeartbeat(self.e, lambda: cfg, project_root=self.root, adapter_provider=lambda:adapter)
        self.addCleanup(hb.stop)
        with patch("plugins.nanami_world.text_compiler._ask_llm_json", side_effect=AssertionError) as ask:
            self.do("hire")
            for day in range(1, 31):
                self.supply(5)
                self.do("open")
                if day <= 7:
                    hb.step(advance_minutes=1200, force_autonomy=True, use_llm=True)
                    hb._maybe_write_diary(self.aid, "小满", "营业", [{"traits":{"inscribable":{}}}], cfg)
                self.advance(1440)
                self.assertEqual(self.status()["last"]["day"], day)
                self.assertEqual(self.status()["last"]["sold"], 5)
            ask.assert_not_called()
            adapter.chat.assert_not_called()
        self.reload()
        self.assertEqual(self.status()["clock"]["last_closed_day"], 30)


class PluginTests(TestCase):
    def test_registered_actions_two_days_with_and_without_chat(self):
        for level, character in (("standard", ""), ("hardcore","测试员")):
            with self.subTest(level=level), TemporaryDirectory() as temp:
                plugin = NanamiWorldPlugin()
                registry = PluginCapabilityRegistry()
                registry.set_settings_ui_plugin_context(plugin.plugin_id,plugin.plugin_version)
                plugin.initialize(registry, WORLD_CODE, SimpleNamespace(project_data_dir=Path(temp)))
                try:
                    actions = {a.id:a.run for p in registry.frontend_config_contributions
                               if p.page_id=="world_canvas" for a in p.actions}
                    actions["save_plugin_settings"]({"settings":{"heartbeat_use_llm":True}})
                    self.assertTrue(actions["get_plugin_settings"]({})["settings"]["heartbeat_use_llm"])
                    snap = actions["tycoon_create"]({"difficulty":level})["snapshot"]
                    if character:
                        plugin._on_init_chat(SimpleNamespace(character_names=[character]))
                    chat = actions["chat_in_world"]({"actor_id":snap["tycoon"]["shop"]["candidate"],
                                                     "space_id":snap["active_space_id"],"text":"今天卖得如何？"})
                    self.assertFalse(chat["chat_result"]["used_llm"])
                    rid, sid = snap["realm_space_id"], snap["active_space_id"]
                    def send(route, op, **kw):
                        info = actions["tycoon_status"]({"realm_id":rid})["tycoon"]
                        cmd = dict(realm_id=rid, command_id=str(info["revision"]),
                                   expected_revision=info["revision"], operation=op, **kw)
                        res = actions["tycoon_"+route](cmd)
                        self.assertTrue(res["ok"], res)
                    def advance(n):
                        e = plugin._engine
                        with e._lock:
                            while n:
                                n -= e._advance_tycoon_locked(rid, n)
                    if level=="hardcore":
                        send("build","buy_machine")
                    for item in ("coffee_beans","milk"):
                        send("business","purchase",item_id=item,quantity=10)
                    send("job","brew")
                    send("business","open")
                    advance(150)
                    send("business","sell", order_id="v510")
                    send("employment","hire")
                    advance(900)
                    send("clock","skip_night")
                    send("business","open")
                    advance(960)
                    result = actions["get_world_snapshot"]({"space_id":sid})["snapshot"]["tycoon"]
                    self.assertEqual(result["last"]["day"], 2)
                    entries = actions["tycoon_report"]({"realm_id":rid,"day":1})["entries"]
                    self.assertEqual({r["operator"] for r in entries if r["kind"]=="sale"},
                                     {"player",snap["tycoon"]["shop"]["candidate"]})
                finally:
                    plugin.shutdown()
