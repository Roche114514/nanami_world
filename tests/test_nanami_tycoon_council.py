"""Save-level regressions for the mayor's first week, workshops and day visitors."""
from copy import deepcopy
from unittest import TestCase

from test_nanami_tycoon_development import DevelopmentScenario
from plugins.nanami_world.tycoon import council, profiles, visitors
from plugins.nanami_world.tycoon.state import Rejected, validate
from plugins.nanami_world.tycoon.town import Town


class MayorTests(DevelopmentScenario, TestCase):
    @property
    def info(self):
        return self.e.tycoon_status(self.rid)

    @property
    def residents(self):
        return list(self.s["residents"])

    def test_first_day_arcade_wood_and_no_double_payment(self):
        self.create("settlement", seed=42)
        self.run_op("priority", priority="arcade", shipment=True)
        self.run_op("construct", "arcade")
        self.run_op("mayor", "build")
        self.run_op("advance")
        self.assertIn("arcade", self.s["businesses"])
        self.assertEqual(self.d["mayor"], "trade")
        self.assertEqual(self.info["today"]["exports"], 0)
        self.assertEqual(self.s["clock"]["speed"], 0)
        self.run_op("assign", "arcade", resident=self.residents[1])
        self.reload()
        self.run_op("advance")
        self.assertEqual(self.info["today"]["exports"], 100)
        self.assertFalse(self.d["council"]["shipment"])
        with self.assertRaises(Rejected):
            self.run_op("shipment", "wood")
        self.run_op("advance")
        self.assertEqual(self.info["plans"]["arcade"]["served"], 1)
        self.assertEqual(self.d["council"]["first"]["sale:arcade"], 1)
        self.run_op("next_day")
        last = self.info["last"]
        self.assertEqual(last["change"], last["flow"]["received"]-last["flow"]["spent"])
        self.assertEqual(last["flow"]["inflow"], 100)
        self.assertEqual(last["flow"]["outflow"], 1500)
        self.assertTrue(any(row["kind"] == "built" for row in last["news"]))
        self.assertIn("游戏厅", profiles.reply(self.info, self.residents[1], "昨天建了什么？"))

    def test_crew_finishes_while_mayor_waits_for_work(self):
        self.create("settlement", seed=42)
        worker = self.residents[2]
        self.run_op("priority", priority="kitchen", shipment=True)
        self.run_op("construct", "kitchen")
        self.run_op("duties", "build", resident=worker)
        self.run_op("profile", resident=worker, profile={"job": "build"})
        self.advance(60)
        # Observe real transport and stop the minute before the worker finishes.
        with self.e._lock, self.e._tycoon_commit_locked():
            t = Town(self.s, self.e, self.rid)
            while self.d["project"]["progress"] < 38 and t.minute < 700:
                t.step()
            self.assertEqual(self.d["project"]["progress"], 38)
        self.run_op("mayor", "build")
        self.advance(1)
        self.assertEqual(self.d["mayor"], "trade")
        self.assertEqual(self.d["tasks"][self.pid]["order"], "wood")
        self.assertEqual(self.info["residents"][worker]["profile"]["fulfilled"], 1)
        self.run_op("advance")
        self.assertEqual(self.info["today"]["exports"], 100)
        self.assertEqual(self.d["stock"]["wood"], 10)

    def test_side_jobs_honor_manual_mode_and_never_override_the_contract(self):
        self.create("settlement", seed=42)
        self.run_op("production", item="stone")
        with self.assertRaises(Rejected):
            self.run_op("priority", priority="trade", shipment=True)
        self.run_op("priority", priority="trade")
        self.run_op("mayor", "wood", manual=True)
        with self.assertRaises(Rejected):
            self.run_op("advance")
        with self.assertRaises(Rejected):
            self.run_op("shipment", "wood")
        self.run_op("mayor")
        self.run_op("shipment", "wood")
        self.run_op("advance")
        self.assertEqual(self.d["export"], "stone")
        self.assertEqual(self.info["today"]["exports"], 100)
        self.assertEqual(self.d["stock"]["wood"], 16)

    def test_profiles_are_local_and_behaviour_follows_real_work(self):
        self.create("grown", seed=42)
        cook = self.residents[3]
        before = deepcopy(self.e._world["actors"][cook])
        prior = self.s["accounts"].copy()
        self.run_op("profile", resident=cook, profile=dict(
            job="kitchen", trait="安静", routine="夜猫子", hobby="阅读", dream="给朋友们做一顿饭"))
        for invalid in [{"job":"none"}, {"fulfilled":10}, {"trait":"\n"}, {"hobby":"."*21}, {"routine":False}]:
            with self.assertRaises(Rejected):
                self.run_op("profile", resident=cook, profile=invalid)
        self.assertEqual(self.e._world["actors"][cook], before)
        self.assertEqual(self.s["accounts"], prior)
        self.assertFalse(self.info["residents"][cook]["profile"]["fulfilled"])
        self.assertIn("小麦", profiles.reply(self.info, cook, "你最拿手的菜是什么？"))
        self.assertIn("七点", profiles.reply(self.info, cook, "你的作息如何？"))
        self.advance(1)
        self.assertEqual(self.s["residents"][cook]["task"]["kind"], "break")
        self.advance(200)
        self.reload()
        self.assertEqual(self.info["residents"][cook]["profile"]["fulfilled"], 1)
        self.assertIn("做到了", profiles.reply(self.info, cook, "你的心愿？"))
        self.run_op("profile", resident=cook, profile=dict(job="stage"))
        self.assertFalse(self.info["residents"][cook]["profile"]["fulfilled"])
        self.assertIn("乐队", profiles.reply(self.info, cook, "演出安排？"))

    def test_negation_and_changed_dream_are_reflected_in_the_meeting(self):
        hints = profiles.infer("不擅长料理，但喜欢街机。", "慢热，不熬夜，习惯早起。")
        self.assertEqual((hints["job"], hints["trait"], hints["routine"]), ("arcade", "慢热", "早起"))
        self.assertNotEqual(profiles.infer("讨厌咖啡")["job"], "cafe")
        self.assertEqual(profiles.infer("从不玩游戏，擅长料理", "喜欢游戏")["job"], "kitchen")
        self.create("settlement", seed=42)
        aid = self.residents[0]
        self.run_op("profile", resident=aid, profile=dict(dream="请邻居喝一杯拿铁"))
        self.assertIn("拿铁", self.info["plans"]["cafe"]["petition"]["voices"][aid])
        self.run_op("defer", "cafe")
        self.assertIn("暂缓", profiles.reply(self.info, aid, "你的心愿？"))
        self.run_op("profile", resident=aid, profile=dict(job="trade"))
        self.assertNotIn(aid, self.info["plans"]["cafe"]["supporters"])

    def test_old_save_poll_is_read_only_and_history_is_bounded(self):
        self.create("settlement", seed=42)
        self.d.pop("council")
        self.s["sites"].pop("studio")
        self.s["sites"].pop("hall")
        for r in self.s["residents"].values():
            r.pop("profile")
        snapshot = deepcopy(self.s)
        self.assertIn("hall", self.info["sites"])
        self.assertFalse(self.info["development"]["council"]["priority"])
        self.assertTrue(all(r["profile"]["dream"] for r in self.info["residents"].values()))
        self.assertEqual(snapshot, self.s)
        self.run_op("construct", "hut")
        self.run_op("mayor", "build")
        self.run_op("advance")
        self.assertEqual(self.d["council"]["priority"], "hut")
        self.reload()
        for n in range(100):
            council.record(self.s, "friend", "相识"+str(n))
        validate(self.e._world)
        self.assertEqual(len(self.d["council"]["stories"]), 48)
        self.assertEqual(len(self.d["council"]["milestones"]), 80)
        self.assertEqual(len(self.info["development"]["council"]["stories"]), 12)
        self.assertIn("built:hut", self.d["council"]["first"])

    def test_seasonal_forecasts_and_invites_do_not_pay(self):
        self.create("grown", seed=42)
        opening = dict(self.s["accounts"])
        self.assertEqual([visitors.season(n)["season"] for n in (1,8,15,22,29)], list("春夏秋冬春"))
        for target in [1,9,True]:
            with self.assertRaises(Rejected):
                self.run_op("outing", event="fair", day=target)
        self.run_op("outing", event="supper", day=8)
        self.assertEqual(self.info["outings"]["plan"]["day"], self.info["outings"]["days"][-1]["day"])
        self.run_op("outing", event="")
        self.run_op("outing", event="games", day=2)
        self.assertEqual(self.s["accounts"], opening)
        self.run_op("next_day")
        with self.assertRaises(Rejected):
            self.run_op("outing", event="")
        self.assertEqual(self.info["outings"]["forecast"]["arcade"], 4)
        self.advance(662)
        self.assertEqual(len(self.s["visitors"]), 1)
        self.assertFalse(self.info["today"]["tourism"]["income"])
        self.reload()
        self.run_op("next_day")
        result = self.info["last"]["tourism"]
        self.assertEqual((result["arrived"], result["served"], result["income"]), (4,4,80))
        orders = [o for o in self.e.tycoon_report(self.rid, 2)["orders"] if o.get("guest")]
        self.assertEqual(len({o["receipt"] for o in orders}), 4)
        for order in orders:
            self.assertTrue(order["buyer_name"])
            self.assertNotIn(order["buyer"], self.e._world["actors"])
        self.assertEqual(self.info["outings"]["earliest"], 9)
        with self.assertRaises(Rejected):
            self.run_op("outing", event="games", day=8)
        self.run_op("outing", event="fair", day=9)

    def test_missing_worker_after_invitation_leaves_no_guest_revenue(self):
        self.create("grown", seed=42)
        self.run_op("outing", event="games", day=2)
        self.run_op("assign", "arcade", resident="")
        self.run_op("next_day")
        self.run_op("next_day")
        tourism = self.info["last"]["tourism"]
        self.assertEqual(tourism["arrived"], 4)
        self.assertEqual(tourism["income"], 0)
        self.assertFalse(self.s["visitors"])

    def test_two_real_machines_then_guest_premium(self):
        self.create("grown", seed=42)
        self.run_op("expand", "cafe")
        self.run_op("outing", event="fair", day=2)
        self.run_op("next_day")
        # A real queue is created by visitors and residents. Speed up neither
        # their walk to the shop nor the employee's walk between machines.
        with self.e._lock, self.e._tycoon_commit_locked():
            shop = self.s["businesses"]["cafe"]
            t = Town(self.s, self.e, self.rid)
            simultaneous = set()
            while t.minute % 1440 < 900:
                t.step()
                orders = [self.s["orders"][oid] for oid in shop["queue"]]
                busy = [o for o in orders if o.get("loaded")]
                if len(busy) == 2:
                    simultaneous = {o["station"] for o in busy}
                    break
        self.assertEqual(simultaneous, {shop["station"], self.s["rooms"][shop["space_id"]]["slots"]["extra"]})
        self.reload()
        self.run_op("expand", "cafe")
        self.run_op("expand", "cafe")
        with self.assertRaises(Rejected):
            self.run_op("expand", "cafe")
        self.assertEqual(self.info["plans"]["cafe"]["guest_price"], self.info["plans"]["cafe"]["price"]+10)
        self.run_op("next_day")
        self.assertEqual(self.info["outings"]["forecast"]["cafe"], 1)

    def found_band(self):
        self.create("grown", seed=42)
        for key in ("studio", "hall"):
            self.run_op("construct", key)
            self.run_op("mayor", "build")
            self.advance(265)
            self.assertIn(key, self.d["built"])
        return [self.residents[0], self.residents[2]]

    def test_presales_cancellation_closed_door_and_reloaded_seats(self):
        team = self.found_band()
        self.run_op("profile", resident=team[1], profile=dict(job="stage"))
        with self.assertRaises(Rejected):
            self.run_op("programme", event="concert")
        with self.assertRaises(Rejected):
            self.run_op("programme", event="practice", members=[team[0], team[0]])
        with self.assertRaises(Rejected):
            self.run_op("programme", event="stream", members=[self.residents[1]])
        self.run_op("programme", event="practice", members=team, title="风的方向")
        self.run_op("next_day")
        cash = self.s["accounts"]["treasury"]
        self.assertEqual(self.info["arts"]["band"]["practice"], 1)
        self.run_op("programme", event="concert")
        self.assertEqual(self.info["today"]["arts"]["presale"], 48)
        self.assertEqual(self.s["accounts"]["treasury"], cash)
        self.run_op("programme", event="cancel")
        self.assertEqual(self.info["today"]["arts"]["refund"], 48)
        self.assertEqual(self.s["accounts"]["treasury"], cash)
        with self.assertRaises(Rejected):
            self.run_op("programme", event="cancel")
        self.run_op("programme", event="concert")
        door = next(e["entity_id"] for e in self.e._world["entities"].values() if
                    e["traits"].get("portal", {}).get("target_space_id") == self.rid+"_hall")
        self.e._world["entities"][door]["traits"]["portal"]["is_locked"] = True
        self.run_op("next_day")
        for k, amount in (("presale",96), ("refund",96), ("ticket",0), ("snacks",0)):
            self.assertEqual(self.info["last"]["arts"][k], amount)
        self.assertFalse(self.info["arts"]["shows"])
        self.assertFalse(self.s["visitors"])
        with self.assertRaises(Rejected):
            self.run_op("programme", event="concert")
        self.e._world["entities"][door]["traits"]["portal"]["is_locked"] = False
        self.run_op("programme", event="concert")
        self.advance(764)
        self.assertEqual([t["status"] for t in self.info["arts"]["programme"]["tickets"]], ["入场", "入场"])
        self.assertFalse(self.info["today"]["arts"]["ticket"])
        self.reload()
        self.run_op("next_day")
        self.assertEqual(self.info["arts"]["shows"], 1)
        self.assertEqual(self.info["last"]["arts"]["ticket"], 48)
        self.assertEqual(self.info["residents"][team[1]]["profile"]["fulfilled"], 3)
        tickets = self.info["arts"]["history"][-1]["tickets"]
        self.assertEqual(len({t["receipt_final"] for t in tickets}), 2)
        self.assertTrue(all(t["status"]=="已履约" for t in tickets))
        self.assertFalse(self.s["visitors"])

    def test_partial_stream_and_carried_merchandise_are_never_credited_twice(self):
        team = self.found_band()
        self.run_op("programme", event="stream", members=team)
        self.advance(180)
        live = self.info["arts"]["programme"]
        self.assertTrue(15 <= live["minutes"] < 60)
        self.run_op("programme", event="cancel")
        self.assertEqual(self.info["today"]["arts"]["stream"], live["viewers"]*live["minutes"]//30)
        stock = self.d["stock"]["wood"]
        self.run_op("programme", event="merch", members=team[:1])
        self.assertEqual(self.info["arts"]["programme"]["day"], 2)
        self.run_op("next_day")
        self.advance(670)
        cargo = self.info["arts"]["cargo"]
        self.assertEqual(cargo["owner"], team[0])
        self.run_op("programme", event="cancel")
        self.assertEqual(self.info["arts"]["cargo"], cargo)
        self.assertFalse(self.info["today"]["arts"]["merch"])
        self.reload()
        with self.assertRaises(Rejected):
            self.run_op("programme", event="merch", members=team[1:])
        self.run_op("programme", event="merch", members=team[:1])
        self.run_op("next_day")
        self.run_op("next_day")
        self.assertEqual(self.d["stock"]["wood"], stock-cargo["qty"])
        self.assertEqual(self.info["arts"]["sold"], cargo["qty"])
        self.assertEqual(self.info["last"]["arts"]["merch"], cargo["qty"]*32)
        self.assertFalse(self.info["arts"]["cargo"])
        self.assertEqual(len([r for r in self.s["ledger"] if r["kind"]=="merch"]), 1)
