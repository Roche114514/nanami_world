"""Residence, room access, and sleep policy integration tests."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from _shinsekai import WORLD_CODE

from plugins.nanami_world import building_architect, projector, world_page
from plugins.nanami_world.engine import WorldEngine
from plugins.nanami_world.heartbeat import WorldHeartbeat
from plugins.nanami_world.settings import WorldSettings


class ResidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        clock = patch("time.time", return_value=datetime(2026, 7, 1, 23, 45).timestamp())
        clock.start()
        self.addCleanup(clock.stop)
        self.world = self.open_world()
        self.town = self.world.create_default_town()["town_space_id"]
        self.room = f"{self.town}__guest"
        self.world.clear_space(self.room)
        self.settings = WorldSettings()
        self.heartbeat = WorldHeartbeat(self.world, lambda: self.settings, project_root=self.root)
        self.addCleanup(self.heartbeat.stop)

    def open_world(self):
        return WorldEngine(code_dir=WORLD_CODE, data_root=self.root / "world", project_root=self.root)

    def actor(self, name, x=5, y=5, *, player=False):
        if player:
            person = self.world.ensure_player_avatar(space_id=self.room)
            self.world.place_actor(person["actor_id"], self.room, x, y)
        else:
            person = self.world.import_actor(name=name, space_id=self.room, x=x, y=y)
        return person["actor_id"]

    def zone(self, zid, name, x, y, w, h, usage=""):
        return self.world.upsert_space_zone(self.room, {
            "zone_id": zid, "name": name, "x": x, "y": y, "w": w, "h": h, "zone_usage": usage,
        })["zone"]

    def door(self, x, y):
        return self.world.place_ephemeral_entity(self.room, {
            "name": "房门", "tags": ["interior_door"], "traits": {"portal": {}},
        }, x=x, y=y)["entity_id"]

    def furnishing(self, blueprint, x, y):
        return self.world.place_from_blueprint(blueprint, self.room, x, y)["entity_id"]

    def portal(self, door):
        return self.world._world["entities"][door]["traits"]["portal"]

    def home(self, actor, zone, bed=""):
        self.world.set_actor_home_space(actor, self.room, home_zone_id=zone, home_bed_id=bed)

    def sleepiness(self, *actors):
        for actor in actors:
            self.world.set_actor_vitals(actor, {"energy": 0.28, "sleep_pressure": 0.91})

    def step(self, actor, *, use_llm=False):
        scene = self.world.cognitive_scene(actor, include_rooms=True)
        return self.heartbeat._cognitive.step(scene, self.settings, use_llm=use_llm, talk=lambda *args: [])

    def sleep(self, actor, bed):
        for _ in range(8):
            self.step(actor)
            if self.world.live_actor_frame(actor)["resting_on_id"] == bed:
                break
        frame = self.world.live_actor_frame(actor)
        self.assertEqual(frame["resting_on_id"], bed, frame)
        self.assertEqual(frame["posture"], "resting")

    def partition(self):
        self.world.paint_tiles(self.room, [
            {"x": 6, "y": y, "tile_id": "brick_wall"}
            for y in range(self.world.snapshot_for_ui(self.room)["space"]["height"]) if y != 5
        ])
        door = self.door(6, 5)
        self.zone("east", "东寝室", 7, 2, 4, 8, "private")
        return door

    def test_named_dorm_rooms_through_wall_and_public_seats(self):
        door = self.partition()
        self.zone("east", "日向创寝室", 7, 2, 4, 8, "private")
        self.zone("west", "苗木诚寝室", 1, 2, 4, 4, "private")
        self.zone("girls", "赤松枫寝室", 1, 7, 4, 4, "dorm")
        self.zone("lounge", "公共休息室", 5, 6, 1, 5, "public")
        hinata_bed = self.furnishing("default_bed", 8, 3)
        naegi_bed = self.furnishing("default_bed", 2, 3)
        akamatsu_bed = self.furnishing("default_bed", 2, 7)
        self.furnishing("default_sofa", 3, 5)
        self.furnishing("default_cat_cushion", 5, 7)
        hinata = self.actor("日向创")
        naegi = self.actor("苗木诚", 5, 4)
        akamatsu = self.actor("赤松枫", 5, 8)
        self.sleepiness(hinata, naegi, akamatsu)
        self.assertNotIn(hinata_bed, {e["entity_id"] for e in self.world.cognitive_scene(hinata)["visible"]})
        for actor, bed, zone in ((hinata, hinata_bed, "east"), (naegi, naegi_bed, "west"), (akamatsu, akamatsu_bed, "girls")):
            self.sleep(actor, bed)
            home = self.world.get_actor_home_assignment(actor)
            self.assertEqual((home["zone_id"], home["bed_id"]), (zone, bed))
        self.assertFalse(self.portal(door)["is_open"])

    def test_shared_dorm_claims_free_bed_and_respects_explicit_owner(self):
        self.partition()
        self.zone("east", "合住", 7, 2, 4, 8, "dorm")
        first = self.actor("甲", 7, 5)
        second = self.actor("乙", 7, 8)
        owned = self.furnishing("default_bed", 8, 3)
        public = self.furnishing("default_bed", 8, 7)
        self.home(first, "east")
        self.home(second, "east")
        traits = self.world._world["entities"][owned]["traits"]
        self.world.update_entity_spec(owned, traits={**traits, "restable": {**traits["restable"], "owner_actor_id": first}})
        self.sleepiness(first, second)
        self.sleep(second, public)
        self.assertEqual(self.world.get_actor_home_assignment(second)["bed_id"], public)
        self.world.execute_act(second, public, "leave_rest")
        self.assertNotIn(public, [bed["entity_id"] for bed in self.world.sleep_options(first)["beds"]])
        self.sleep(first, owned)
        restored = self.open_world()
        self.assertEqual(restored.get_actor_home_assignment(second)["bed_id"], public)

    def test_keyring_lending_capacity_cleanup_and_one_way_access(self):
        door = self.partition()
        resident = self.actor("住户", 5, 4)
        visitor = self.actor("访客", 5, 5)
        self.home(resident, "east")
        tag = self.portal(door)["key_tag"]
        pack = self.world.npc_pack(resident)
        key = pack["room_keys"][0]["entity_id"]
        self.assertNotIn(key, [item["entity_id"] for item in pack["items"]])
        self.assertFalse(self.world.can_stow(key))
        for _ in range(pack["capacity"] - len(pack["items"])):
            item = self.furnishing("default_snack", 4, 4)
            self.world.inventory_action(resident, "pickup", entity_id=item)
        self.assertEqual(len(self.world.npc_pack(resident)["items"]), pack["capacity"])
        self.assertIn("不能", self.world.execute_act(resident, key, "place"))
        with self.assertRaises(ValueError):
            self.world.inventory_action(resident, "stow", entity_id=key)
        self.assertFalse(self.world.can_pass_interior_door(visitor, door))
        self.assertEqual(self.world.move_actor_toward(visitor, self.room, 7, 5, reach=0, stride=3), [])
        self.assertIn("锁着", self.world.execute_act(visitor, door, "open"))
        loan = self.world.lend_key(resident, visitor, key)
        self.assertTrue(self.world.has_key(visitor, tag))
        self.assertFalse(self.world.has_key(resident, tag))
        self.assertTrue(self.world.move_actor_toward(visitor, self.room, 7, 5, reach=0, stride=3))
        self.assertFalse(self.portal(door)["is_open"])
        self.world.place_actor(resident, self.room, 8, 5)
        self.assertEqual(self.world.return_key(visitor, loan["id"])["outcome"], "returned")
        self.assertTrue(self.world.move_actor_toward(visitor, self.room, 5, 5, reach=0, stride=3))
        self.assertFalse(self.portal(door)["is_open"])
        self.world.place_actor(resident, self.room, 5, 4)
        loan = self.world.lend_key(resident, visitor, key)
        self.home(resident, "")
        self.assertFalse(self.world.has_key(visitor, tag))
        self.assertEqual(self.world.key_loans_for(visitor)[-1]["status"], "cancelled")
        self.assertNotIn(key, self.world._world["entities"])
        self.assertFalse(self.open_world().has_key(visitor, tag))

    def test_player_knock_and_hospitality_with_empty_sleeping_and_unwilling_residents(self):
        door = self.partition()
        player = self.actor("主控", player=True)
        resident = self.actor("住户", 4, 5)
        self.home(resident, "east")
        self.assertFalse(self.world.step_player_move(player, 1, 0)["moved"])
        outcome = self.world.player_interact_front(player, facing="right")
        self.assertEqual(outcome["action"], "knock")
        self.assertIn("好像没人", outcome["message"])
        bed = self.furnishing("default_bed", 8, 3)
        self.world.place_actor(resident, self.room, 8, 4)
        self.world.execute_act(resident, bed, "rest")
        self.assertIn("似乎已经睡着了", self.world.execute_act(player, door, "敲门"))
        self.assertEqual(self.world.live_actor_frame(resident)["posture"], "resting")
        self.world.execute_act(resident, bed, "leave_rest")
        self.world.set_actor_vitals(resident, {"disengaged": True})
        self.assertIn("现在不太方便", self.world.execute_act(player, door, "knock"))
        self.world.set_actor_vitals(resident, {"disengaged": False})
        with patch("plugins.nanami_world.persona_bridge.read_actor_relations",
                   return_value={"user": {"attitude_stance": "guarded", "cool_off_turns": 2}}):
            self.assertIn("现在不太方便", self.world.execute_act(player, door, "knock"))
        self.assertIn("请进", self.world.execute_act(player, door, "knock"))
        self.assertTrue(self.world.step_player_move(player, 1, 0)["moved"])
        self.assertTrue(self.world.step_player_move(player, 1, 0)["moved"])
        self.assertTrue(self.portal(door)["is_open"])
        self.world.tick_physics(advance_minutes=5)
        self.assertFalse(self.portal(door)["is_open"])
        self.assertTrue(self.world.step_player_move(player, -1, 0)["moved"])
        self.assertTrue(self.world.step_player_move(player, -1, 0)["moved"])
        self.assertFalse(self.portal(door)["is_open"])

    def occupied_fixture(self):
        self.partition()
        self.zone("east", "东寝室", 7, 2, 4, 8, "public")
        bed = self.furnishing("default_bed", 8, 3)
        occupant = self.actor("客人", 8, 4)
        self.home(occupant, "east")
        self.world.execute_act(occupant, bed, "rest")
        self.home(occupant, "")
        self.zone("east", "东寝室", 7, 2, 4, 8, "private")
        actor = self.actor("住户", 8, 5)
        self.home(actor, "east", bed)
        self.sleepiness(actor, occupant)
        return actor, occupant, bed

    def test_occupied_bed_wakes_once_and_blocks_return_to_the_bed(self):
        actor, occupant, bed = self.occupied_fixture()
        with patch("plugins.nanami_world.text_compiler._ask_llm_json", return_value={"choice": "wake", "line": "请起来一下。"}) as ask:
            self.step(actor, use_llm=True)
            self.step(actor, use_llm=True)
            ask.assert_called_once()
        self.assertEqual(self.world.live_actor_frame(actor)["resting_on_id"], bed)
        self.assertEqual(self.world.live_actor_frame(occupant)["posture"], "standing")
        self.assertIn(bed, self.world.cognitive_scene(occupant)["actor"]["autonomy"]["cognition"]["woken_beds"])
        self.assertNotIn(bed, [target["entity_id"] for target in self.world.sleep_options(occupant)["beds"]])

    def test_occupied_bed_yield_uses_sofa_and_caches_decision(self):
        actor, occupant, bed = self.occupied_fixture()
        sofa = self.furnishing("default_sofa", 2, 7)
        self.furnishing("default_cat_cushion", 4, 5)
        with patch("plugins.nanami_world.text_compiler._ask_llm_json", return_value={"choice": "yield", "line": "让她再睡会儿。"}) as ask:
            for _ in range(6):
                self.step(actor, use_llm=True)
            ask.assert_called_once()
        self.assertEqual(self.world.live_actor_frame(occupant)["resting_on_id"], bed)
        self.assertEqual(self.world.live_actor_frame(actor)["resting_on_id"], sofa)
        self.assertEqual(self.world.live_actor_frame(actor)["posture"], "resting")

    def test_zero_token_conflict_rule_and_bedless_chain(self):
        door = self.partition()
        actor = self.actor("住户")
        self.home(actor, "east")
        sofa = self.furnishing("default_sofa", 2, 7)
        cushion = self.furnishing("default_cat_cushion", 4, 5)
        self.assertIn("坐了下来", self.world.execute_act(actor, sofa, "rest"))
        self.assertIn("不能", self.world.execute_act(actor, cushion, "rest_fallback"))
        self.assertEqual(self.world.live_actor_frame(actor)["posture"], "sitting")
        self.sleepiness(actor)
        self.sleep(actor, sofa)
        self.assertFalse(self.portal(door)["is_open"])
        self.assertEqual(self.open_world().live_actor_frame(actor)["posture"], "resting")
        self.world.remove_entity(sofa)
        for _ in range(5):
            self.step(actor)
            if self.world.cognitive_scene(actor)["actor"]["autonomy"]["awake_rest"]:
                break
        self.assertTrue(self.world.cognitive_scene(actor)["actor"]["autonomy"]["awake_rest"])
        self.assertNotEqual(self.world.live_actor_frame(actor)["posture"], "resting")
        rule = self.heartbeat._cognitive.bed_conflict_rule
        self.assertEqual(rule({"effortful_control": 1, "safety_need": 0, "social_avoidance": 0}, {"warmth": 0}, 0.9), "wake")
        self.assertEqual(rule({"relatedness_need": 1, "safety_need": 1, "social_avoidance": 1}, {"warmth": 1}, 0.9), "yield")

    def test_multifloor_home_candidates_and_prompt(self):
        actor = self.actor("住户")
        result = building_architect.build_multifloor_building_interiors(
            self.world, town_space_id=self.town, space_1f_id=self.room,
            building_meta={"category": "house", "role": "home"}, role="home",
            building_name="青叶合宿", floor_plan=[-1, 1, 2, 3], bed_count=6, seed=991,
        )
        floors = set(result["floor_space_ids"])
        upper = next(floor for floor in result["floors"] if floor["floor_index"] == 3)
        sid = upper["space_id"]
        zone = self.world.snapshot_for_ui(sid)["space"]["zones"][0]
        self.world.set_actor_home_space(actor, sid, home_zone_id=zone["zone_id"])
        snap = world_page._ok_with_snap(self.world, space_id=self.room)["snapshot"]
        options = {candidate["space_id"]: candidate for candidate in snap["active_schedule"]["home_candidates"]}
        self.assertTrue(floors <= options.keys())
        self.assertTrue(all(options[floor]["zones"] for floor in floors))
        home_zone = next(z for z in options[sid]["zones"] if z["zone_id"] == zone["zone_id"])
        self.assertIn(actor, [r["actor_id"] for r in home_zone["residents"]])
        self.assertIn(f"住处：「{options[sid]['name']} · {zone['name']}」", projector.project_view(self.world, actor))

    def test_npc_knocks_once_then_cools_down(self):
        door = self.partition()
        resident = self.actor("住户", 8, 5)
        visitor = self.actor("访客", 5, 5)
        self.home(resident, "east")
        self.home(visitor, "")
        self.world.set_actor_vitals(resident, {"disengaged": True})
        scene = self.world.cognitive_scene(visitor)
        state = {"step": 1, "blocked": {}}
        talk = self.heartbeat._cognitive._talk_to_peer
        status, lines = talk(resident, "问候", state, scene, lambda *args: [])
        self.assertEqual(status, "blocked")
        self.assertIn("现在不太方便", lines[0])
        self.assertEqual(talk(resident, "问候", state, scene, lambda *args: []), ("blocked", []))
        self.assertIn(f"knock:{door}", state["blocked"])
        self.assertEqual(sum(event["kind"] == "door_knocked" for event in self.world.read_recent_events(100)), 1)

    def test_legacy_saved_seats_and_blocking_fallback_when_bed_is_free(self):
        sofa = self.furnishing("default_sofa", 2, 5)
        cushion = self.furnishing("default_cat_cushion", 5, 5)
        bed = self.furnishing("default_bed", 8, 3)
        actor = self.actor("住户", 4, 5)
        self.home(actor, "")
        self.assertIn("不能", self.world.execute_act(actor, sofa, "rest_fallback"))
        self.world.execute_act(actor, cushion, "rest")
        for eid in (sofa, cushion):
            self.world._world["entities"][eid]["traits"]["restable"]["rest_mode"] = "sleep"
        self.world._world["actors"][actor]["posture"] = "resting"
        self.world._save_world_locked()
        migrated = self.open_world()
        self.assertEqual(migrated.live_actor_frame(actor)["posture"], "sitting")
        self.assertTrue(migrated._world["entities"][sofa]["traits"]["restable"]["fallback_sleep"])
        self.assertFalse(migrated._world["entities"][cushion]["traits"]["restable"]["fallback_sleep"])
        self.assertEqual([target["entity_id"] for target in migrated.sleep_options(actor)["beds"]], [bed])

    def test_zone_editor_assignment_undo_and_manual_lock_binding(self):
        door = self.door(6, 5)
        actor = self.world.import_actor(name="住户", space_id=self.town)["actor_id"]
        zone = {"zone_id": "east", "name": "寝室", "x": 7, "y": 2, "w": 4, "h": 6, "enclosed": True}
        self.world.upsert_space_zone(self.room, zone, resident_ids=[actor])
        key = self.world.npc_pack(actor)["room_keys"][0]["entity_id"]
        self.assertTrue(self.portal(door)["is_locked"])
        self.world.undo_build(self.room)
        self.assertFalse(self.world.get_actor_home_assignment(actor)["zone_id"])
        self.assertNotIn(key, self.world._world["entities"])
        self.assertFalse(self.portal(door).get("is_locked", False))
        self.world.redo_build(self.room)
        self.assertEqual(self.world.get_actor_home_assignment(actor)["zone_id"], "east")
        self.assertEqual(self.world.npc_pack(actor)["room_keys"][0]["entity_id"], key)
        self.world.update_entity_spec(door, traits={"portal": {"is_locked": False, "room_zone_id": "east",
                                                               "key_tag": self.portal(door)["key_tag"]}})
        self.assertFalse(self.portal(door)["is_locked"])
        self.world.update_entity_spec(door, traits={"portal": {"is_locked": True}})
        self.assertEqual(self.portal(door)["room_zone_id"], "east")
        self.assertTrue(self.portal(door)["is_locked"])

        borrower = self.world.import_actor(name="访客", space_id=self.town)["actor_id"]
        loan = self.world.lend_key(actor, borrower, key)
        new_home = f"{self.town}__home"
        self.world.upsert_space_zone(new_home, zone, resident_ids=[actor])
        self.assertEqual(self.world.key_loans_for(borrower)[0]["status"], "cancelled")
        self.assertNotIn(key, self.world._world["entities"])
        self.world.undo_build(new_home)
        self.assertEqual(self.world.key_loans_for(borrower)[0]["id"], loan["id"])
        self.assertEqual(self.world.key_loans_for(borrower)[0]["status"], "open")
        self.assertEqual(self.world.npc_pack(borrower)["room_keys"][0]["entity_id"], key)

    def test_bedless_room_prefers_accessible_public_bed_over_sofa(self):
        self.partition()
        actor = self.actor("住户")
        self.home(actor, "east")
        self.zone("public", "客厅", 1, 3, 4, 4, "public")
        bed = self.furnishing("default_bed", 2, 3)
        sofa = self.furnishing("default_sofa", 2, 7)
        self.sleepiness(actor)
        self.sleep(actor, bed)
        self.assertFalse(self.world._world["entities"][sofa]["traits"]["restable"]["occupied_by"])

    def test_live_conflict_worker_wakes_once_without_blocking_the_motor(self):
        import time

        actor, occupant, bed = self.occupied_fixture()
        settings = WorldSettings(heartbeat_use_llm=True)
        heartbeat = WorldHeartbeat(self.world, lambda: settings, project_root=self.root)
        self.addCleanup(heartbeat.stop)
        self.world.update_actor_autonomy(occupant, {"enabled": False})

        def model(system, user, **kwargs):
            if '"choice":"wake|yield"' in system:
                return {"choice": "wake", "line": "可以起来一下吗？"}
            return {}

        with patch("plugins.nanami_world.text_compiler._ask_llm_json", side_effect=model) as ask:
            heartbeat.live.control(actor, "residence-test", "start", 4)
            deadline = time.monotonic() + 5
            while self.world.live_actor_frame(actor)["resting_on_id"] != bed and time.monotonic() < deadline:
                time.sleep(0.02)
            heartbeat.live.control(actor, "residence-test", "pause", 4)
            self.assertEqual(sum('"choice":"wake|yield"' in call.args[0] for call in ask.call_args_list), 1)
        self.assertEqual(self.world.live_actor_frame(actor)["resting_on_id"], bed)
        self.assertEqual(self.world.live_actor_frame(occupant)["posture"], "standing")

    def test_external_actor_upsert_keeps_optional_room_fields(self):
        from plugins.nanami_world.external_bridge import WorldBridge

        self.partition()
        bed = self.furnishing("default_bed", 8, 3)
        bridge = WorldBridge(self.world, world_chat=None, heartbeat=self.heartbeat)
        actor = {"name": "住户", "space_id": self.room, "home_space_id": self.room}
        with self.assertRaises(ValueError):
            bridge.dispatch("upsert_actor", {**actor, "home_zone_id": "invalid", "home_bed_id": bed})
        self.assertFalse(self.world.list_actors())
        result = bridge.dispatch("upsert_actor", {**actor, "home_zone_id": "east", "home_bed_id": bed})
        aid = result["actor_id"]
        bridge.dispatch("upsert_actor", {**actor, "actor_id": aid})
        home = self.world.get_actor_home_assignment(aid)
        self.assertEqual((home["zone_id"], home["bed_id"]), ("east", bed))

    def test_keyless_exit_does_not_grant_reentry_through_a_second_door(self):
        self.partition()
        space = self.world.snapshot_for_ui(self.room)["space"]
        self.world.paint_tiles(self.room, [
            {"x": 6, "y": 7, "tile_id": "wood_floor"},
            *({"x": x, "y": 6, "tile_id": "brick_wall"} for x in range(6, space["width"])),
        ])
        door = self.door(6, 7)
        self.world.update_entity_spec(door, traits={"portal": {"is_locked": True, "room_zone_id": "east"}})
        guest = self.actor("客人", 7, 5)
        self.home(guest, "")
        self.assertEqual(self.world.plan_actor_route(guest, self.room, 7, 7, reach=0, stride=12), [])
        self.assertTrue(self.world.move_actor_toward(guest, self.room, 5, 5, reach=0, stride=3))
        self.assertFalse(self.world.can_pass_interior_door(guest, door))
