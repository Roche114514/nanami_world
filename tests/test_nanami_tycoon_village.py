"""Living district progression, with real transactions and a fresh data root."""
from copy import deepcopy
import threading
import time
from unittest import TestCase
from unittest.mock import patch
from test_nanami_tycoon_development import DevelopmentScenario
from plugins.nanami_world.tycoon import district
from plugins.nanami_world.tycoon.clock import Clock
from plugins.nanami_world.tycoon.dialogue import TownDialogue
from plugins.nanami_world.world_chat import WorldChatService
from plugins.nanami_world.tycoon.planning import Planner, SURFACES
from plugins.nanami_world.tycoon.state import Rejected, validate


class VillageTests(DevelopmentScenario, TestCase):
    @property
    def v(self):
        return self.s["village"]

    @property
    def status(self):
        return self.e.tycoon_status(self.rid)

    def test_town_dialogue_offline_consent_and_nonblocking_fallback(self):
        self.create(living=True,companion="local")
        chat = WorldChatService(self.e, project_root=self.root,settings_provider=lambda: None,
                                adapter_provider=lambda: None)
        speak = TownDialogue(self.e,chat)
        aid = self.v["friend"]
        params = dict(realm_id=self.rid,resident=aid,text="你还记得那天吗？")
        self.run_op("camp",choice="sow")
        blocker = threading.Event()
        def poll(ticket):
            for _ in range(100):
                answer = speak(dict(params,ticket=ticket))
                if "reply" in answer:
                    return answer
                time.sleep(.01)
            self.fail("reply did not finish")
        with patch("plugins.nanami_world.text_compiler._ask_llm_json") as model:
            self.assertFalse(self.status["village"]["dialogue_model"])
            self.assertIn("留种",speak(dict(params,model=True))["reply"])
            self.run_op("policy",rule="dialogue_model",enabled=True)
            model.assert_not_called()
            model.side_effect = lambda *a,**k: blocker.wait(2) and dict(reply="记得，咱们把麦子种下去了。")
            ticket = speak(dict(params,model=True))["ticket"]
            self.assertEqual(speak(dict(params,ticket=ticket))["ticket"],ticket)
            self.advance(5)
            blocker.set()
            self.assertTrue(poll(ticket)["used_llm"])
            model.side_effect = None
            model.return_value = dict(reply="已花光钱。",world_actions=[dict(action="purchase")])
            answer = poll(speak(dict(params,model=True))["ticket"])
            self.assertFalse(answer["used_llm"])
            self.assertIn("留种",answer["reply"])
            self.assertEqual(self.s["accounts"]["treasury"],4392)
            self.assertEqual(len(chat.get_history(aid,space_id=self.rid)),6)
            self.assertEqual(chat.get_history(aid,space_id="room_default"),[])
            self.assertTrue(self.status["village"]["dialogue_model"])
            self.assertFalse(speak(params)["used_llm"])
            self.run_op("policy",rule="dialogue_model",enabled=False)
            self.assertFalse(speak(dict(params,model=True))["used_llm"])
            self.assertEqual(model.call_count,2)

    def test_dialogue_switch_is_town_local_and_survives_reload(self):
        self.create(living=True,companion="local")
        old = self.rid
        self.assertNotIn("dialogue_model",self.v)
        self.assertFalse(self.status["village"]["dialogue_model"])
        self.assertNotIn("dialogue_model",self.v)
        self.run_op("policy",rule="dialogue_model",enabled=True)
        self.create(living=True,companion="local")
        self.reload()
        self.assertFalse(self.status["village"]["dialogue_model"])
        self.rid = old
        self.assertTrue(self.status["village"]["dialogue_model"])
        self.run_op("policy",rule="dialogue_model",enabled=False)
        self.reload()
        self.assertFalse(self.status["village"]["dialogue_model"])

    def test_new_neighbours_can_choose_their_first_work_or_accept_a_fixed_post(self):
        self.create("settlement", living=True)
        for job in ("auto", "wood"):
            roster = self.e.tycoon_roster(self.rid)
            existing = set(self.s["residents"])
            self.run_op("recruit", job, candidate=next(iter(roster["candidates"])), bed=next(iter(roster["beds"])))
            who, = set(self.s["residents"]) - existing
            self.assertEqual(self.s["accounts"]["actor/"+who], 100)
            self.assertEqual(who in self.v["fixed"], job=="wood")
            self.assertEqual(self.d["roles"].get(who), "wood" if job=="wood" else None)
        self.run_op("release",resident=who)
        self.assertNotIn(who,self.v["fixed"])
        self.advance(120)
        self.reload()
        self.assertEqual(len(self.s["residents"]),6)

    def test_first_evening_remembers_the_meal_and_only_changes_policy_after_a_reply(self):
        self.create(living=True, companion="local")
        friend = self.v["friend"]
        self.run_op("policy", focus="arts")
        self.run_op("camp", choice="soup")
        self.advance(120)
        c = self.v["camp"]
        self.assertIn("麦粥", c["sunset"]["text"])
        self.assertEqual(self.v["focus"], "arts")
        self.assertEqual(self.s["residents"][friend]["activity"], "在营火旁听河水")
        self.run_op("next_day")
        self.reload()
        self.assertEqual(self.v["camp"]["sunset"], c["sunset"])
        self.run_op("fireside", yes=True)
        self.assertEqual(self.v["focus"], "food")
        self.assertEqual(self.v["camp"]["sunset"]["answer"], self.v["memories"][friend][-1]["text"])
        with self.assertRaises(Rejected):
            self.run_op("fireside", yes=False)

    def test_first_wheat_side_by_side_and_reopen(self):
        self.create(living=True, companion="local")
        friend = self.v["friend"]
        self.assertEqual(self.status["residents"][friend]["name"],"阿禾")
        self.assertEqual(self.s["clock"]["minute"],1000)
        arrivals = {row["kind"]:row for row in self.status["today"]["news"]}
        self.assertEqual((arrivals["welcome"]["minute"], arrivals["camp"]["minute"]), (1000,1000))
        self.assertIn("帐篷", arrivals["welcome"]["text"])
        self.run_op("camp",choice="sow")
        self.assertEqual(self.s["accounts"]["treasury"],4392)
        with self.assertRaises(Rejected):
            self.run_op("camp",choice="soup")
        self.advance(25)
        self.reload()
        self.assertEqual(self.v["camp"]["plot"],"sown")
        self.run_op("next_day")
        self.run_op("tend",chore="draw",resident=friend)
        self.advance(175)
        self.assertEqual(self.status["village"]["next_chore"],"harvest")
        self.run_op("tend",chore="harvest",resident=friend)
        self.advance(55)
        self.assertEqual(self.d["stock"]["grain"],4)
        self.assertEqual(self.v["camp"]["plot"],"harvested")
        self.assertTrue(self.s["residents"][friend]["profile"]["fulfilled"])
        self.assertTrue(self.v["memories"][friend])
        self.run_op("talk",resident=friend)
        before = deepcopy(self.v["bonds"])
        self.run_op("talk",resident=friend)
        self.assertEqual(self.v["bonds"],before)

    def test_solo_soup_manual_help_and_skip(self):
        self.create(living=True,seed=43)
        self.run_op("camp",choice="soup",self_work=True)
        with self.assertRaises(Rejected):
            self.run_op("assist")
        self.advance(4)
        self.run_op("assist")
        with self.assertRaises(Rejected):
            self.run_op("assist")
        self.advance(9)
        self.assertFalse(self.v["camp"]["seed"])
        with self.assertRaises(Rejected):
            self.run_op("tend",chore="sow")
        self.run_op("tend",chore="sow",buy_seed=True)
        self.advance(29)
        self.assertEqual(self.v["camp"]["plot"],"sown")
        self.assertEqual(self.s["accounts"]["treasury"],4396)
        self.create(living=True,story=False,companion="local")
        self.assertEqual(self.s["clock"]["minute"],360)
        self.assertEqual(self.v["camp"]["choice"],"skip")
        self.assertEqual({row["minute"] for row in self.status["today"]["news"]},{360})

    def test_legacy_upgrade_preserves_orders_jobs_and_costs(self):
        self.create("settlement")
        aid = next(iter(self.s["residents"]))
        self.run_op("duties","wood",resident=aid)
        self.run_op("construct","farm")
        p = deepcopy(self.d["project"])
        stock = self.d["stock"].copy()
        cash = self.s["accounts"].copy()
        self.run_op("village")
        self.reload()
        self.assertEqual(cash,self.s["accounts"])
        self.assertEqual(p,self.d["project"])
        self.assertEqual(stock,{k:self.d["stock"][k] for k in stock})
        self.assertIn(aid,self.v["fixed"])
        self.run_op("release",resident=aid)
        self.assertNotIn(aid,self.v["fixed"])
        self.run_op("rest",resident=aid)
        self.advance(170)
        self.assertNotIn(aid,self.d["attendance"])
        self.assertIn("farm",self.d["built"])
        with self.assertRaises(Rejected):
            self.run_op("village")

    def test_autonomous_food_and_timber_chains_private_income_and_export(self):
        self.create("settlement",living=True)
        original = set(self.s["residents"])
        for key in ("farm","mill","bakery","sawmill","furniture","market"):
            if key in ("bakery","furniture"):
                offer = self.status["village"]["offers"][key]
                owner = offer["owner"]
                cash = self.s["accounts"].copy()
                with self.assertRaises(Rejected):
                    self.run_op("construct",key,owner=owner,grant=offer["grant"]-1)
                self.assertEqual(cash,self.s["accounts"])
                self.run_op("construct",key,owner=owner,grant=offer["grant"])
                self.assertEqual(self.s["accounts"]["actor/"+owner],cash["actor/"+owner]-offer["capital"])
                self.assertEqual(self.s["accounts"]["treasury"],cash["treasury"]-offer["grant"])
            else:
                self.run_op("construct",key)
            self.run_op("next_day")
            self.assertIn(key,self.d["built"])
        self.reload()
        self.assertEqual(set(self.s["residents"]),original)
        self.assertFalse(self.s["businesses"])
        self.assertTrue(self.v["homes"])
        for firm in self.v["firms"].values():
            self.assertGreater(firm["tax"],0)
            self.assertGreater(firm["owner_income"],0)
            self.assertLess(firm["owner_income"]+firm["tax"],firm["sales"])
        for k in ("flour","bread","board","chair"):
            self.assertIn("gather:"+k,self.d["council"]["first"])
        self.assertTrue(any(e["source"] in ("bread","chair") and e["kind"]=="export" for e in self.s["ledger"]))
        self.assertEqual(self.s["town_opening"],sum(self.s["accounts"].values()))
        validate(self.e._world)

    def test_open_day_sells_real_bread_and_pays_the_baker_only_after_arrival(self):
        self.create("settlement", living=True)
        for key in ("farm", "mill", "bakery"):
            offer = self.status["village"]["offers"].get(key)
            extra = dict(owner=offer["owner"],grant=offer["grant"]) if offer else {}
            self.run_op("construct",key,**extra)
            self.run_op("next_day")
        self.assertFalse(self.s["businesses"])
        cash = self.s["accounts"].copy()
        self.run_op("outing",event="fair",day=5)
        self.assertEqual(cash,self.s["accounts"])
        self.run_op("next_day")
        self.assertEqual(self.status["outings"]["forecast"]["bakery"],3)
        self.advance(253)
        guest, = self.s["visitors"]
        self.assertNotEqual(self.e._world["actors"][guest]["space_id"], self.rid+"_bakery")
        self.assertEqual(self.status["today"]["tourism"]["income"],0)
        prior = self.v["firms"]["bakery"]["tax"]
        self.advance(195)
        gifts = [r for r in self.s["ledger"] if r["kind"]=="souvenir"]
        self.assertEqual(len(gifts),3)
        self.assertTrue(all(r["amount"]==6 and r["business_id"]=="bakery" for r in gifts))
        self.assertGreaterEqual(self.v["firms"]["bakery"]["tax"],prior+3)
        self.assertEqual(self.status["today"]["tourism"]["income"],18)
        self.assertEqual(self.s["town_opening"],sum(self.s["accounts"].values()))
        self.reload()
        self.assertEqual(self.status["today"]["tourism"]["served"],3)

    def test_square_garden_needs_budget_and_seats_and_only_actual_rest_counts(self):
        self.create("settlement",living=True)
        self.run_op("policy", rule="autonomy", enabled=False)
        initial = self.s["accounts"]["treasury"]
        for params in (dict(side="south", local=True), dict(side="west", local=False), dict(side="north", local=0)):
            with self.assertRaises(Rejected):
                self.run_op("park", **params)
        self.assertEqual(self.s["accounts"]["treasury"],initial)
        self.run_op("park", side="north", local=False)
        self.assertEqual(self.v["park"]["rests"],0)
        self.assertEqual(self.s["accounts"]["treasury"],initial-236)
        self.assertEqual(self.status["today"]["construction"],236)
        with self.assertRaises(Rejected):
            self.run_op("park", side="south", local=False)
        self.advance(360)
        self.assertGreater(self.v["park"]["rests"],0)
        self.assertLessEqual(self.v["park"]["rests"],len(self.s["residents"]))
        self.assertEqual(self.v["park"]["rests"],sum(bool(r.get("garden_day")) for r in self.s["residents"].values()))
        self.advance(40)
        self.assertLessEqual(self.v["park"]["rests"],len(self.s["residents"]))

    def test_furniture_can_be_installed_in_the_southern_garden(self):
        self.create("grown",living=True)
        self.d["stock"]["chair"] = 3
        self.run_op("park", side="south", local=True)
        self.assertEqual(self.d["stock"]["chair"],1)
        self.assertEqual(self.status["today"]["construction"],180)
        self.assertTrue(self.v["park"]["local"])
        self.assertTrue(all(self.e._world["entities"][eid]["y"]==50 for eid in self.v["park"]["seats"]))

    def test_empty_furniture_workshop_gets_no_money_for_visitors(self):
        self.create("settlement",living=True)
        self.run_op("construct","furniture")
        with self.assertRaises(Rejected):
            self.run_op("outing",event="fair",day=2)
        self.advance(470)
        self.run_op("outing",event="fair",day=2)
        self.run_op("next_day")
        self.advance(730)
        self.assertEqual(self.status["today"]["tourism"]["arrived"],3)
        self.assertEqual(self.status["today"]["tourism"]["income"],0)
        self.assertEqual(self.status["today"]["tourism"]["served"],0)

    def test_autonomous_performance_and_intervention(self):
        self.create("settlement",living=True)
        self.run_op("construct","studio")
        self.run_op("next_day")
        self.assertEqual(self.status["arts"]["band"]["practice"],1)
        self.run_op("construct","hall")
        self.run_op("next_day")
        self.assertEqual(self.status["arts"]["shows"],1)
        self.assertGreater(self.status["arts"]["earnings"],0)
        self.run_op("policy",rule="music",enabled=False)
        self.run_op("next_day")
        self.assertEqual(len(self.status["arts"]["history"]),2)
        self.run_op("policy",rule="autonomy",enabled=False)
        self.advance(100)
        self.assertFalse(self.d["roles"])
        self.assertFalse(self.d["tasks"])

    def test_temporary_reading_lease_and_previous_speed(self):
        timer = Clock(100, {"reader":105, "watcher":109}, reading={"reader"})
        self.assertEqual(timer.due(102,8),0)
        self.assertEqual(timer.due(107,8),16)
        self.assertFalse(timer.reading)
        self.create("settlement",living=True)
        self.run_op("speed",speed=8)
        with patch("plugins.nanami_world.tycoon_engine.threading.Thread"), patch(
                "plugins.nanami_world.tycoon_engine.time.monotonic",return_value=100) as now:
            self.e.tycoon_session(self.rid,"1")
            now.return_value = 101
            self.assertTrue(self.e.tycoon_session(self.rid,"1",reading=True)["clock"]["reading"])
            self.assertEqual(self.s["clock"]["minute"],368)
            now.return_value = 103
            self.e.tycoon_session(self.rid,"2")
            now.return_value = 105
            self.e.tycoon_session(self.rid,"1",reading=False)
            self.assertEqual(self.s["clock"]["minute"],368)
            now.return_value = 106
            self.e.tycoon_session(self.rid,"2",leave=True)
            self.assertEqual(self.s["clock"]["minute"],376)
            self.e.tycoon_session(self.rid,"1",leave=True)
        self.assertNotIn("reading",self.s["clock"])
        self.assertEqual(self.s["clock"]["speed"],8)

    def test_town_greenery_leaves_recommended_sites_squares_and_doors_free(self):
        for seed in range(48):
            footprints = set(district.LAMPS) | set(district.NODES.values())
            for lot in district.starter_sites(seed, False, True).values():
                footprints |= district.footprint(lot) | {district.front(lot)}
            tiles, _, _, reserved = district.generate(seed, False, True)
            for x, y, _ in district.avenue(seed):
                for cell in ((x,y),(x+1,y),(x,y+1),(x+1,y+1)):
                    self.assertIn(cell, reserved)
                    self.assertNotIn(cell, footprints)
                    self.assertIn(tiles[cell], ("grass", "flower_grass"))
                    footprints.add(cell)

    def test_north_door_off_road_spur_and_rollback(self):
        self.create("settlement",living=True)
        loc=dict(x=47,y=50,side="north")
        planner = Planner(self.e._simulation_locked(self.rid))
        site = planner.building(loc,"hut")
        x,y=district.front(site)
        self.assertNotIn(planner.tile(x,y),SURFACES)
        self.assertIn(planner.tile(x,y-1),SURFACES)
        cash=self.s["accounts"]["treasury"]
        with self.assertRaises(Rejected):
            self.run_op("construct","hut",lot=loc,spur=[dict(x=x-1,y=y)])
        self.assertEqual(self.s["accounts"]["treasury"],cash)
        self.run_op("construct","hut",lot=loc,spur=[dict(x=x,y=y)])
        self.assertEqual(self.s["accounts"]["treasury"],cash-243)
        self.assertEqual(self.e._world["spaces"][self.rid]["tiles"][f"{x},{y}"],"cobble")
        self.advance(160)
        self.assertTrue(self.d["huts"])
        with self.assertRaises(Rejected):
            self.run_op("construct","hut",lot=loc)

    def test_cabin_move_preserves_people_furniture_and_portals_and_releases_land(self):
        self.create("settlement", living=True)
        old = dict(x=47, y=50, side="north")
        dst = deepcopy(self.s["sites"]["hut"])
        lot = dict(x=dst["ext_x"], y=dst["ext_y"], side="north")
        origin = district.lot(47, 50, "north", district.SIZES["hut"])
        patch = lambda: {p: self.e._world["spaces"][self.rid]["tiles"]["%d,%d" % p]
                         for p in district.footprint(origin)}
        before = patch()
        self.run_op("construct", "hut", lot=old)
        self.advance(160)
        sid = self.d["huts"][0]
        cash, beds = self.s["accounts"]["treasury"], deepcopy(self.s["beds"])
        fixtures = deepcopy(self.s["rooms"][sid]["fixtures"])

        def cross(a, b):
            door = next(e for e in self.e._world["entities"].values()
                        if e["space_id"] == a and e["traits"].get("portal",{}).get("target_space_id") == b)
            self.e.enter_portal(door["entity_id"], actor_id=self.pid)
            self.assertEqual(self.e._world["actors"][self.pid]["space_id"], b)

        self.e.place_actor(self.pid, self.rid, *district.front(origin))
        cross(self.rid, sid)
        for bad in (dict(lot=lot, building=self.rid+"_home"), dict(lot=old, building=sid),
                    dict(lot=dict(lot, side="east"), building=sid), dict(lot=lot, building=[])):
            with self.assertRaises(Rejected):
                self.run_op("move_lot", **bad)
        self.run_op("move_lot", building=sid, lot=lot)
        self.reload()
        validate(self.e._world)
        self.assertEqual(cash, self.s["accounts"]["treasury"])
        self.assertEqual(beds, self.s["beds"])
        self.assertEqual(fixtures, self.s["rooms"][sid]["fixtures"])
        self.assertEqual(patch(), before)
        self.assertEqual(self.s["sites"]["hut"], dst)
        cross(sid, self.rid)
        player = self.e._world["actors"][self.pid]
        self.assertEqual((player["x"],player["y"]), district.front(dst))
        cross(self.rid, sid)
        self.run_op("construct", "hut", lot=old)
        with self.assertRaises(Rejected):
            self.run_op("move_lot", building=sid, lot=old)

    def test_manual_camp_job_and_hand_over_keep_a_single_seed_and_progress(self):
        self.create(living=True, companion="local")
        friend=self.v["friend"]
        self.run_op("camp", choice="sow", self_work=True, manual=True)
        self.advance(5)
        self.assertEqual(self.v["camp"]["task"]["spent"],0)
        with self.assertRaises(Rejected):
            self.run_op("assist")
        x,y=self.v["camp"]["points"]["garden"]
        self.e.place_actor(self.pid,self.rid,x,y)
        self.advance(1)
        self.run_op("assist")
        task=deepcopy(self.v["camp"]["task"])
        self.assertEqual(task["spent"],6)
        with self.assertRaises(Rejected):
            self.run_op("handover",chore="sow",resident="unknown")
        self.assertEqual(task,self.v["camp"]["task"])
        self.run_op("handover",chore="sow",resident=friend)
        self.reload()
        self.assertFalse(self.v["camp"]["task"]["manual"])
        self.assertEqual(self.v["camp"]["task"]["spent"],6)
        self.advance(25)
        self.assertEqual(self.v["camp"]["plot"],"sown")
        self.assertFalse(self.v["camp"]["seed"])
        self.assertEqual([e["amount"] for e in self.s["ledger"] if e["kind"]=="supper"],[8])

    def test_rotated_lot_requires_explicit_tree_list_and_rolls_back_partial_spur(self):
        self.create(living=True, seed=42, companion="local", story=False)
        planner=Planner(self.e._simulation_locked(self.rid))
        loc=dict(x=42, y=36, side="east")
        outline=district.lot(42,36,"east",district.SIZES["hut"])
        self.assertEqual((outline["ext_w"],outline["ext_h"]),(6,7))
        cells=district.footprint(outline)|{district.front(outline)}
        clear=[eid for eid,area in planner.trees.items() if area & cells]
        self.assertTrue(clear)
        self.assertEqual(planner.building(loc,"hut",clear=clear),outline)
        original=set(self.e._world["entities"])
        for quote in ({}, {"clear":clear+["unrelated"]}, {"clear":clear,"spur":[dict(x=0,y=0)]}):
            with self.assertRaises(Rejected):
                self.run_op("construct","hut",lot=loc,**quote)
            self.assertEqual(original,set(self.e._world["entities"]))
            self.assertEqual(self.s["accounts"]["treasury"],4400)
        self.run_op("construct","hut",lot=loc,clear=clear)
        self.reload()
        self.assertEqual(original-set(self.e._world["entities"]),set(clear))
        self.assertEqual(self.d["project"]["lot"]["entrance_side"],"east")
        self.advance(240)
        self.assertTrue(self.d["huts"])

    def test_export_target_preserves_manual_control_and_deliveries(self):
        self.create("settlement",living=True)
        self.assertEqual(self.status["village"]["delivery_goal"],1)
        self.run_op("production",item="stone")
        self.advance(170)
        self.assertEqual(self.d["sold"],["stone"])
        self.run_op("shipment","wood")
        self.advance(130)
        self.assertEqual(self.d["sold"],["stone","wood"])
        self.run_op("policy",focus="trade")
        self.assertEqual(self.status["village"]["delivery_goal"],3)
        self.run_op("policy",rule="exports",enabled=False)
        self.run_op("next_day")
        self.advance(380)
        self.assertFalse(self.d["sold"])


    def test_house_visit_needs_two_people_at_the_door_and_is_remembered(self):
        self.create("settlement", living=True)
        a,b,*others=self.s["residents"]
        # Only this pair knows each other well enough during their first evening.
        for x,y in ((a,b),(b,a)):
            self.s["residents"][x]["friends"][y]=4
        self.advance(780)
        targets=[p["task"].get("target") for k,p in self.s["residents"].items() if k in (a,b)]
        self.assertEqual(len(set(targets)),1)
        self.assertIn(targets[0],self.s["beds"])
        self.assertFalse(self.s["residents"][a].get("last_visit_story"))
        self.advance(54)
        event=self.s["residents"][a]["last_visit_story"]
        self.assertEqual(event,self.s["residents"][b]["last_visit_story"])
        self.assertIn("聊起了",event)
        self.reload()
        self.assertEqual(event,self.status["residents"][a]["last_visit_story"])
        self.assertEqual(set(self.s["residents"]),{a,b,*others})

    def test_roommates_can_agree_on_quiet_time_without_moving_anyone(self):
        self.create("settlement",living=True)
        early,_,_,night=self.s["residents"]
        people=self.s["residents"]
        beds=self.s["beds"]
        first=beds[people[early]["bed"]]["zone"]
        other=next(e for e in self.e.tycoon_roster(self.rid)["moves"][night] if beds[e]["zone"]==first)
        self.run_op("relocate",resident=night,bed=other)
        self.run_op("next_day")
        self.advance(2)
        self.assertEqual(self.v["requests"][early]["kind"],"quiet")
        self.run_op("answer",resident=early,key="",yes=True)
        self.assertEqual(self.s["residents"][night]["quiet_until"],4)
        self.assertEqual(self.s["residents"][night]["bed"],other)
        self.assertEqual(len(self.s["residents"]),4)
