"""Door sprite migration and roam interactions through the initialized plugin."""

import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from _shinsekai import WORLD_CODE

from plugins.nanami_world.engine import DOOR_OUT_OF_REACH, WorldEngine
from plugins.nanami_world.interior_designer import FURNITURE_MOTIFS, synthesize_furniture_blueprint
from plugins.nanami_world.plugin import NanamiWorldPlugin
from plugins.nanami_world.settings import SETTINGS_FILENAME, SettingsStore
from plugins.nanami_world.world_page import CANVAS_PAGE_ID


LEGACY_DEFAULT_DOOR = {
    "closed": [
        "................", "...oooooooooo...", "..o2222222222o..", "..o2oooooooo2o..",
        "..o2o333333o2o..", "..o2o333333o2o..", "..o2o333333o2o..", "..o2o3333a3o2o..",
        "..o2o333333o2o..", "..o2o333333o2o..", "..o2o333333o2o..", "..o2o333333o2o..",
        "..o2o333333o2o..", "..o3o333333o3o..", "..oooooooooooo..", "................",
    ],
    "open": [
        "................", "...oooooooooo...", "..o2222222222o..", "..o2oooooooo2o..",
        "..o2o111111o2o..", "..o2o133331o2o..", "..o2o111111o2o..", "..o2o1111a1o2o..",
        "..o2o111111o2o..", "..o2o133331o2o..", "..o2o133331o2o..", "..o2o111111o2o..",
        "..o2o111111o2o..", "..o3o111111o3o..", "..oooooooooooo..", "................",
    ],
}
LEGACY_INTERIOR_DOOR = {
    "closed": [
        "..oooooooooooo..", ".o222222222222o.", ".o2obbbbbbbbo2o.", ".o2oooooooooo2o.",
        ".o2o11111111o2o.", ".o2o12222221o2o.", ".o2o12333321o2o.", ".o2o111111a1o2o.",
        ".o2o111111a1o2o.", ".o2o12222221o2o.", ".o2o12333321o2o.", ".o2o12333321o2o.",
        ".o2o11111111o2o.", ".o3o33333333o3o.", ".oooooooooooooo.", "................",
    ],
    "open": [
        "..oooooooooooo..", ".o222222222222o.", ".o2oooooooooo2o.", ".o2o3333333o12o.",
        ".o2o3333333o12o.", ".o2o3333333o12o.", ".o2o3333333oa2o.", ".o2o3333333o12o.",
        ".o2o3333333o12o.", ".o2o3333333o12o.", ".o2o3333333o32o.", ".o2o3333333o32o.",
        ".o2o2222222o32o.", ".o3o2222222o33o.", ".oooooooooooooo.", "................",
    ],
}


class DoorRoamTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plugin = NanamiWorldPlugin()
        self.data_root = self.root / "plugins" / self.plugin.plugin_id
        SettingsStore(self.data_root / SETTINGS_FILENAME).update({
            "heartbeat_enabled": False,
            "heartbeat_use_llm": False,
        })
        register = Mock()
        self.plugin.initialize(register, WORLD_CODE, SimpleNamespace(project_data_dir=self.root))
        self.addCleanup(self.plugin.shutdown)
        self.engine = self.plugin._engine
        self.room = self.engine.create_space(name="Door test", width=10, height=10, wall_rows=0)["space_id"]
        config = next(call.args[0] for call in register.register_frontend_config_page.call_args_list
                      if call.args[0].page_id == CANVAS_PAGE_ID)
        self.actions = {action.id: action.run for action in config.actions}
        self.init_chat = register.register_init_chat_hook.call_args.args[0]

    def reopen(self):
        return WorldEngine(code_dir=WORLD_CODE, data_root=self.data_root, project_root=self.root)

    def assert_full_tile(self, rows):
        self.assertEqual(len(rows), 16)
        for row in rows:
            self.assertEqual(len(row), 16)
            self.assertNotIn(".", row)
        self.assertEqual(rows[1], "o22222222222222o")
        self.assertEqual(rows[7][1], "2")
        self.assertEqual(rows[7][14], "2")

    def test_builtin_and_previously_saved_doors_fill_the_tile(self):
        ext = self.engine.place_from_blueprint("default_door", self.room, 4, 4)
        interior = self.engine.place_ephemeral_entity(
            self.room, synthesize_furniture_blueprint({"motif": "interior_door"}), x=5, y=4,
        )
        for door in (ext, interior):
            for frame in door["sprite"]["frames"].values():
                self.assert_full_tile(frame)
        self.assert_full_tile(FURNITURE_MOTIFS["interior_door"]["rows"])

        custom = self.engine.place_from_blueprint("default_door", self.room, 6, 4)
        frames = copy.deepcopy(LEGACY_DEFAULT_DOOR)
        frames["open"][7] = frames["open"][7].replace("a", "b")
        legacy_interior = {**LEGACY_INTERIOR_DOOR, "default": LEGACY_INTERIOR_DOOR["closed"]}
        with self.engine._lock:
            saved = self.engine._world["entities"]
            saved[ext["entity_id"]]["sprite"]["frames"] = LEGACY_DEFAULT_DOOR
            saved[interior["entity_id"]]["sprite"].update(frames=legacy_interior, preserve_layout=True)
            saved[interior["entity_id"]]["sprite"]["slot_colors"]["a"] = "#123456"
            saved[custom["entity_id"]]["sprite"].update(frames=frames, preserve_layout=True)
            bp = self.engine._world["ephemeral_blueprints"][interior["blueprint_id"]]
            bp["sprite"]["frames"] = legacy_interior
            self.engine._save_world_locked()

        restored = self.reopen()
        entities = {e["entity_id"]: e for e in restored.snapshot_for_ui(self.room)["entities"]}
        for door in (ext, interior):
            migrated = entities[door["entity_id"]]
            self.assertEqual(migrated["sprite"]["frames"], door["sprite"]["frames"])
            self.assertEqual(migrated["traits"]["portal"], door["traits"]["portal"])
        self.assertEqual(restored._world["ephemeral_blueprints"][interior["blueprint_id"]]["sprite"]["frames"],
                         interior["sprite"]["frames"])
        self.assertEqual(entities[interior["entity_id"]]["sprite"]["slot_colors"]["a"], "#123456")
        self.assertEqual(entities[custom["entity_id"]]["sprite"]["frames"], frames)

    def test_player_move_releases_sofa_and_bed_in_delta_and_saved_world(self):
        player = self.engine.ensure_player_avatar(space_id=self.room)["actor_id"]
        for i, (blueprint, posture) in enumerate((("default_sofa", "sitting"), ("default_bed", "resting"))):
            with self.subTest(blueprint=blueprint):
                y = 3 + 4 * i
                ent = self.engine.place_from_blueprint(blueprint, self.room, 4, y)
                self.engine.place_actor(player, self.room, 3, y)
                self.engine.execute_act(player, ent["entity_id"], "rest")
                self.assertEqual(self.engine.live_actor_frame(player)["posture"], posture)
                self.assertEqual(self.engine._world["entities"][ent["entity_id"]]["traits"]["restable"]["occupied_by"],
                                 player)

                result = self.actions["player_move"]({"player_id": player, "space_id": self.room, "dx": -1, "dy": 0})
                self.assertTrue(result["moved"])
                self.assertEqual(result["posture"], "standing")
                self.assertIsNone(result["resting_on_id"])
                furniture, = result["changes"]["entities"]
                self.assertEqual(furniture["entity_id"], ent["entity_id"])
                self.assertIsNone(furniture["traits"]["restable"]["occupied_by"])
                restored = self.reopen()
                self.assertIsNone(restored._world["entities"][ent["entity_id"]]["traits"]["restable"]["occupied_by"])
                self.assertEqual(restored.live_actor_frame(player)["posture"], "standing")

    def test_door_actions_enforce_reach_for_ui_and_engine_even_during_chat(self):
        player = self.engine.ensure_player_avatar(space_id=self.room)["actor_id"]
        npc = self.engine.import_actor(name="Door NPC", space_id=self.room, x=7, y=7)["actor_id"]
        exterior = self.engine.place_from_blueprint("default_door", self.room, 4, 7)
        interior = self.engine.place_ephemeral_entity(
            self.room, synthesize_furniture_blueprint({"motif": "interior_door"}), x=5, y=4,
        )

        for chat_active, door in ((False, exterior), (True, interior)):
            with self.subTest(chat_active=chat_active):
                if chat_active:
                    self.init_chat(SimpleNamespace(character_names=["Door NPC"]))
                self.engine.place_actor(npc, self.room, 7, 7)
                eid = door["entity_id"]
                near = (door["x"] - 1, door["y"] - 1)
                far = (door["x"] - 2, door["y"] - 1)
                ui = {"entity_id": eid, "actor_id": player, "space_id": self.room}

                def check_actor_position(actor_id, expected):
                    actor = self.engine.live_actor_frame(actor_id)
                    self.assertEqual((actor["x"], actor["y"]), expected)

                self.engine.place_actor(player, self.room, *far)
                self.assertEqual(self.actions["entity_ui_interact"]({**ui, "action": "open"})["feedback"],
                                 DOOR_OUT_OF_REACH)
                self.assertEqual(self.engine.execute_act(npc, eid, "open"), DOOR_OUT_OF_REACH)
                check_actor_position(player, far)
                check_actor_position(npc, (7, 7))

                self.engine.place_actor(player, self.room, *near)
                if chat_active:
                    interaction = self.actions["player_interact"]({
                        "player_id": player, "space_id": self.room, "facing": "right",
                        "target_kind": "entity", "target_id": eid,
                    })["interaction"]
                    self.assertEqual((interaction.get("kind"), interaction.get("action")),
                                     ("entity_acted", "open"), interaction)
                else:
                    self.assertIn("打开了", self.actions["entity_ui_interact"]({**ui, "action": "open"})["feedback"])
                check_actor_position(player, near)

                self.engine.place_actor(player, self.room, *far)
                self.assertEqual(self.actions["entity_ui_interact"]({**ui, "action": "close"})["feedback"],
                                 DOOR_OUT_OF_REACH)
                self.assertTrue(self.engine._world["entities"][eid]["traits"]["portal"]["is_open"])
                check_actor_position(player, far)
                self.engine.place_actor(player, self.room, *near)
                self.assertIn("关上了", self.actions["entity_ui_interact"]({**ui, "action": "close"})["feedback"])
                self.assertFalse(self.engine._world["entities"][eid]["traits"]["portal"]["is_open"])
                check_actor_position(player, near)
