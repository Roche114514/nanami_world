"""Keyboard targets, old saves and real town actions in isolated worlds."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from test_nanami_tycoon_development import DevelopmentScenario
from plugins.nanami_world.tycoon import camp, interiors, profiles, roaming, voice
from plugins.nanami_world.tycoon.state import Rejected, validate


class RoamingTests(DevelopmentScenario, TestCase):
    def start(self, seed=42):
        self.create(living=True, story=True, companion="local", seed=seed)
        self.home = self.rid+"_home"
        self.run_op("speed", speed=0)

    @property
    def player(self):
        return self.e._world["actors"][self.pid]

    @property
    def camp(self):
        return self.s["village"]["camp"]

    def scene(self, sid):
        return roaming.scene(self.e._world,self.s,self.rid,sid)

    def stand_by(self, use):
        sid = self.home if use in ("sleep","private") else self.rid
        scene = self.scene(sid)
        target = next(v for v in [*scene["items"].values(),*scene["spots"]] if v["use"]==use)
        tid = target["target_id"]
        item = self.e._world["entities"].get(tid,target)
        sp = self.e._world["spaces"][sid]
        for tx,ty in roaming.footprint(item):
            for dx,dy,face in ((0,1,"up"),(0,-1,"down"),(1,0,"left"),(-1,0,"right")):
                if not self.e._is_floor_walkable_locked(sp,tx+dx,ty+dy,ignore_actor_id=self.pid):
                    continue
                self.e.place_actor(self.pid,sid,tx+dx,ty+dy)
                result = self.e.player_interact_front(self.pid,facing=face,space_id=sid,
                                                       target_id=tid,target_kind=target["kind"])
                self.assertEqual(result["kind"],"town_touch",use)
                self.assertEqual(result["target"],target)
                if target.get("hard",True):
                    self.assertFalse(self.e.step_player_move(self.pid,-dx,-dy,space_id=sid)["moved"],use)
                return dict(room=sid,target=tid)
        self.fail("No access to "+use)

    def test_threshold_and_furniture_both_mirrored_layouts(self):
        for seed in (42,43):
            self.start(seed)
            home = self.e._world["spaces"][self.rid]["buildings"][0]
            self.e.place_actor(self.pid,self.rid,home["door_x"],home["door_y"]+1)
            self.assertEqual(self.e.player_interact_front(self.pid,facing="up")["space_id"],self.home)
            blocks = set(map(tuple,self.scene(self.home)["blocks"]))
            self.assertEqual(len(blocks),11)
            self.assertNotIn((2,3),blocks)
            self.assertNotIn((2,4),blocks)
            for x,y in blocks:
                self.assertFalse(self.e._is_floor_walkable_locked(
                    self.e._world["spaces"][self.home],x,y,ignore_actor_id=self.pid))
            target = self.stand_by("sleep")
            self.assertEqual(self.e.player_interact_front(self.pid)["target"]["target_id"],target["target"])
            other = self.stand_by("private")
            with self.assertRaises(Rejected):
                self.run_op("rest_here",**other,duration="hour")
            self.e.place_actor(self.pid,self.home,2,3)
            self.assertEqual(self.e.player_interact_front(self.pid,facing="down")["space_id"],self.rid)
            with self.assertRaises(Rejected):
                self.run_op("rest_here",**target,duration="dawn")

    def test_sleep_advances_exactly_once_and_releases_bed(self):
        self.start()
        target = self.stand_by("sleep")
        with self.assertRaises(Rejected):
            self.run_op("rest_here",**target,duration="quarter")
        args = dict(operation="rest_here",command_id="to-dawn",expected_revision=self.s["revision"],
                    realm_id=self.rid,duration="dawn",**target)
        before = self.s["clock"]["minute"]
        receipt = self.e.tycoon_command(args)
        self.assertEqual(self.e.tycoon_command(args),receipt)
        self.assertEqual(receipt["minute"],before+(360-before)%1440)
        self.assertEqual(self.s["clock"]["speed"],0)
        self.assertFalse(self.e._world["entities"][target["target"]]["traits"]["restable"]["occupied_by"])
        self.assertFalse(self.player.get("resting_on_id"))
        self.assertEqual(self.player["posture"],"standing")
        self.run_op("rest_here",**target,duration="hour")
        self.reload()
        self.assertEqual(self.s["clock"]["minute"],receipt["minute"]+60)
        self.assertEqual(self.player["space_id"],self.home)
        bench = self.stand_by("bench")
        with self.assertRaises(Rejected):
            self.run_op("rest_here",**bench,duration="dawn")
        self.run_op("rest_here",**bench,duration="quarter")
        self.assertEqual(self.s["clock"]["minute"],receipt["minute"]+75)

    def test_recover_inside_bed_and_do_not_abandon_work(self):
        self.start()
        target = self.stand_by("sleep")
        bed = self.e._world["entities"][target["target"]]
        # Older versions allowed walking and saving in the middle of a bed.
        self.player.update(x=bed["x"],y=bed["y"])
        with self.e._lock:
            self.e._save_world_locked()
        self.reload()
        self.assertEqual(self.player["space_id"],self.home)
        self.assertNotIn((self.player["x"],self.player["y"]),set(map(tuple,self.scene(self.home)["blocks"])))
        self.stand_by("sleep")
        self.run_op("camp",choice="sow",self_work=True,manual=True)
        prior = deepcopy(self.camp["task"])
        minute = self.s["clock"]["minute"]
        with self.assertRaises(Rejected):
            self.run_op("rest_here",**target,duration="dawn")
        self.assertEqual(self.s["clock"]["minute"],minute)
        self.assertEqual(self.camp["task"],prior)

    def test_reachable_landmarks_wood_water_and_cooking(self):
        for seed in (42,43):
            self.start(seed)
            cells = set()
            for row in self.scene(self.rid)["spots"]:
                if not row["hard"]:
                    continue
                tiles = set(roaming.footprint(row))
                self.assertFalse(tiles & cells,row["use"])
                cells.update(tiles)
            for e in self.e._world["entities"].values():
                if e["space_id"]==self.rid and e["z"]==0 and "tree" in e.get("tags",[]):
                    self.assertFalse(set(roaming.footprint(e)) & cells,(e["x"],e["y"]))
            for k in ("well","fire","cart","wood","stone","post","lumber","boxes","bench","planter","lantern","rail"):
                self.stand_by(k)
            wood = self.d["stock"]["wood"]
            pile = self.stand_by("lumber")
            self.run_op("use_spot",verb="bundle",**pile)
            with self.assertRaises(Rejected):
                self.run_op("use_spot",verb="bundle",**pile)
            self.assertEqual(wood+1,self.d["stock"]["wood"])
            well = self.stand_by("well")
            with self.assertRaises(Rejected):
                self.run_op("use_spot",verb="bundle",**pile)
            self.run_op("use_spot",verb="bucket",**well)
            self.run_op("use_spot",verb="flowers",**self.stand_by("planter"))
            self.assertFalse(self.camp["bucket"])
            self.run_op("use_spot",verb="bucket",**self.stand_by("well"))
            self.run_op("camp",choice="sow")
            self.run_op("next_day")
            self.assertEqual(camp.next_chore(self.e._simulation_locked(self.rid)),"water")
            self.run_op("tend",chore="water",resident=self.s["village"]["friend"])
            self.advance(180)
            self.assertFalse(self.camp["bucket"])
            self.run_op("tend",chore="harvest",resident=self.s["village"]["friend"])
            self.advance(45)
            grain,meals = (self.d["stock"][k] for k in ("grain","meal"))
            self.run_op("use_spot",verb="porridge",**self.stand_by("fire"))
            self.assertEqual(self.d["stock"]["grain"],grain-1)
            self.assertEqual(self.d["stock"]["meal"],meals+1)
            lamp = self.stand_by("lantern")
            self.run_op("use_spot",verb="lantern",**lamp)
            self.assertIn(lamp["target"],self.camp["lights"])
            self.run_op("use_spot",verb="lantern",**lamp)
            self.assertFalse(self.camp["lights"])

    def test_all_starter_fixtures_can_be_used_from_reachable_floor(self):
        self.create("grown",seed=42,living=True)
        self.run_op("speed",speed=0)
        with self.e._lock:
            for sid,room in self.s["rooms"].items():
                floor = interiors.check_access(self.e,sid,set(map(tuple,room["reserve"])))
                blocks = set(self.scene(sid)["blocks"])
                self.assertFalse(floor & blocks)
                for eid in room["fixtures"]:
                    if eid in room["stored"]:
                        continue
                    obj = self.e._world["entities"][eid]
                    tiles = set(self.e._entity_cells(obj))
                    self.assertTrue(tiles<=blocks)
                    approaches = {(x+i,y+j) for x,y in tiles for i,j in ((0,1),(1,0),(0,-1),(-1,0))} & floor
                    self.assertTrue(approaches,obj["name"])
                    for x,y in approaches:
                        probe = dict(self.player,space_id=sid,x=x,y=y)
                        prompts = self.e._player_near_prompts_locked(probe)
                        use = next((a for a in prompts if a["target_id"]==eid),None)
                        self.assertTrue(use and (use.get("use") or use.get("action") not in (None,"look")),
                                        (room["kind"],obj["name"],x,y))

    def test_town_benches_including_generated_seats_and_the_central_park(self):
        self.create("settlement",seed=42,living=True)
        self.run_op("speed",speed=0)
        self.run_op("park",side="north",local=False)
        rows = self.scene(self.rid)
        blockers = set(rows["blocks"])
        park = set(self.s["village"]["park"]["seats"])
        others = set()
        for eid,seat in self.e._world["entities"].items():
            if seat["space_id"]!=self.rid or "restable" not in seat["traits"]:
                continue
            self.assertEqual(rows["items"][eid]["use"],"sit")
            self.assertTrue(set(roaming.footprint(seat))<=blockers)
            if eid not in park:
                others.add(eid)
        self.assertTrue(others)
        for item in rows["spots"]:
            self.assertFalse(set(roaming.footprint(item)) & {
                p for eid in others|park for p in roaming.footprint(self.e._world["entities"][eid])})
        board = next(ent for ent in self.e._world["entities"].values()
                     if ent["space_id"]==self.rid and ent["name"]=="小镇布告栏")
        self.assertIn((board["x"],board["y"]),blockers)
        self.assertIn("按 E",board["traits"]["inscribable"]["entries"][0]["text"])
        start = self.s["clock"]["minute"]
        self.run_op("rest_here",duration="quarter",**self.stand_by("sit"))
        self.run_op("rest_here",duration="hour",**self.stand_by("bench"))
        self.assertEqual(self.s["clock"]["minute"],start+75)

    def test_travel_book_can_be_stored_and_retrieved_without_duplication(self):
        self.start()
        luggage = self.stand_by("boxes")
        self.run_op("use_spot",verb="book",**luggage)
        with self.assertRaises(Rejected):
            self.run_op("use_spot",verb="book",**luggage)
        note, = self.e.inventory_state(self.pid)["items"]
        self.assertEqual(note["name"],"河畔小记")
        self.e.place_actor(self.pid,self.home,1,3)
        result = self.e.player_interact_front(self.pid,facing="left")
        self.assertEqual(result["kind"],"container")
        ids = dict(entity_id=note["entity_id"],chest_id=result["entity_id"])
        self.e.inventory_action(self.pid,"deposit",**ids)
        self.reload()
        self.assertFalse(self.e.inventory_state(self.pid)["items"])
        self.e.inventory_action(self.pid,"withdraw",**ids)
        self.assertEqual(len(self.e.inventory_state(self.pid)["items"]),1)
        self.assertTrue(self.camp["notebook"])
        validate(self.e._world)


class VoiceTests(DevelopmentScenario, TestCase):
    def make_pair(self):
        # Include contradictory background and a cue after the public card
        # preview ends. The raw example must never be copied to a town save.
        path = self.root/"data"/"config"/"characters.yaml"
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text("- name: 雨树\n  character_setting: 昔日开朗。"+"很久以前。"*390+
                        "说话风格：简短、理性，自称在下，称呼镇长为阁下。样例仅供本地测试。\n"
                        "- name: 橙子\n  character_setting: 说话语气调皮，句尾加喵，自称咱，称呼你为搭档。\n",
                        encoding="utf-8")
        worlds = []
        for name in ("雨树","橙子"):
            original = self.e.import_actor(name=name,host_character=name,space_id="room_default")["actor_id"]
            self.create(living=True,story=True,seed=42,companion="actor-"+original)
            worlds.append((self.rid,self.s["village"]["friend"],original))
        return worlds

    def test_same_place_and_same_question_use_different_cards(self):
        pair = self.make_pair()
        with patch.object(self.e,"list_host_characters",side_effect=AssertionError("reread on tick")):
            for (rid,aid,_), tone, first, title in zip(pair,("冷静","俏皮"),("在下","咱"),("阁下","搭档")):
                s = self.e.tycoon_status(rid)
                r = s["residents"][aid]
                self.assertEqual(r["speech"]["tone"],tone)
                self.assertIn(title,r["lines"]["story"])
                self.assertIn(title,profiles.reply(s,aid,"早上好"))
                self.assertIn(first,profiles.reply(s,aid,"你是谁"))
                self.assertIn(str(r["wallet"])+" G",profiles.reply(s,aid,"你的钱包有多少钱"))
                self.assertNotIn("仅供本地测试",str(s))
                self.assertNotIn("仅供本地测试",str(self.e._world["tycoon_by_realm"][rid]))
                self.assertNotIn("lines",self.e._world["tycoon_by_realm"][rid]["residents"][aid])
                self.rid = rid
                self.run_op("camp",choice="sow")
                self.advance(105)
            a,b = [self.e.tycoon_status(rid) for rid,_,_ in pair]
            self.assertNotEqual(a["village"]["camp"]["sunset"]["text"],b["village"]["camp"]["sunset"]["text"])
            for k in ("call","story","sow","soup","ask","greet","meet","fire"):
                self.assertNotEqual(a["residents"][pair[0][1]]["lines"][k],b["residents"][pair[1][1]]["lines"][k])
            for msg in ("你好","你是谁","最近怎么样","过去的事还记得吗","再见","谢谢你","说点什么"):
                lines = [profiles.reply(s,entry[1],msg) for s,entry in zip((a,b),pair)]
                self.assertNotEqual(*lines,msg)
                if "记得" in msg:
                    self.assertTrue(all("留种" in line for line in lines))
        self.reload()
        info = self.e.tycoon_status(pair[0][0])
        self.assertEqual(info["residents"][pair[0][1]]["speech"]["address"],"阁下")
        validate(self.e._world)

    def test_local_correction_round_trips_only_in_current_town(self):
        pair = self.make_pair()
        rid,aid,original = pair[1]
        brief = self.e._world["actors"][original]["persona_brief"]
        def edit(speech):
            self.run_op("profile",resident=aid,profile=dict(hobby="种花"),speech=speech)
        for invalid in (None,{"tone":"不存在"},{"tail":"长句"},{"first":2},{"address":"<tag>"},{"raw":"x"}):
            with self.assertRaises(Rejected):
                edit(invalid)
        edit(dict(tone="礼貌",first="本人",address="前辈",tail="无"))
        self.reload()
        info = self.e.tycoon_status(rid)
        self.assertIn("前辈",profiles.reply(info,aid,"你好"))
        self.assertIn("本人",profiles.reply(info,aid,"你是谁"))
        self.assertEqual(info["residents"][aid]["speech"]["tail"],"")
        self.assertEqual(self.e._world["actors"][original]["persona_brief"],brief)
        edit(dict(tone="俏皮",first="本名"))
        intro = profiles.reply(self.e.tycoon_status(rid),aid,"你叫什么")
        self.assertEqual(intro.count("橙子"),1)
        edit({})
        restored = self.e.tycoon_status(rid)["residents"][aid]
        self.assertEqual(restored["speech"]["tone"],"俏皮")
        self.assertEqual(restored["speech"]["tail"],"喵")
        self.assertEqual(restored["speech"]["first"],"咱")
        self.assertEqual(restored["profile"]["hobby"],"种花")

    def test_tone_markers_are_bounded_and_not_quoted(self):
        self.assertEqual(voice.infer("","Personality: gentle. Speaking style: reserved, short sentences.")["tone"],"含蓄")
        self.assertEqual(voice.infer("","说话不用敬语，喜欢调侃别人。")["tone"],"俏皮")
        self.assertFalse(voice.infer("","从不自称本小姐。不要称呼玩家为主人。")["first"])
        self.assertFalse(voice.infer("","从不自称本小姐。不要称呼玩家为主人。")["address"])
        self.assertFalse(voice.infer("","喜欢猫。喵。")["tail"])
        self.assertFalse(voice.infer("","从不用自己的名字自称。")["first"])
        self.assertEqual(voice.infer("","用名字自称。称呼玩家为学姐。")["address"],"学姐")
        self.assertEqual(voice.infer("","对话示例：咱来啦！咱来喂猫，咱们一起。咱先走了。")["first"],"咱")
        self.assertEqual(set(voice.CUES),set(voice.CHAT))
        self.assertEqual(set(voice.CUES),set(voice.TALK))
        self.assertEqual(set(voice.CUES),set(voice.CAMP))
        self.assertEqual(set(voice.CUES),set(voice.DAILY))

    def test_opt_in_sample_uses_this_cards_speech_section_only(self):
        self.make_pair()
        public = {row["name"]:row for row in self.e.list_host_characters()}
        self.assertNotIn("说话风格",public["雨树"]["setting"])
        opt = {row["name"]:row for row in self.e.list_host_characters(speech_for="雨树")}
        self.assertLessEqual(len(opt["雨树"]["setting"]),420)
        self.assertIn("说话风格",opt["雨树"]["setting"])
        self.assertNotIn("搭档",opt["雨树"]["setting"])
        self.assertEqual(public["橙子"],opt["橙子"])
        self.assertEqual(public,{row["name"]:row for row in self.e.list_host_characters()})
