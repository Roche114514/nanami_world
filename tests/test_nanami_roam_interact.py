"""Roam candidates and the reader through a real initialized plugin."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from _shinsekai import WORLD_CODE

from plugins.nanami_world.engine import WorldEngine
from plugins.nanami_world.plugin import NanamiWorldPlugin
from plugins.nanami_world.settings import SETTINGS_FILENAME, SettingsStore
from plugins.nanami_world.world_page import CANVAS_PAGE_ID


class RoamInteractionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        plugin = NanamiWorldPlugin()
        self.data_root = self.root / "plugins" / plugin.plugin_id
        SettingsStore(self.data_root / SETTINGS_FILENAME).update({"heartbeat_enabled": False})
        register = Mock()
        plugin.initialize(register, WORLD_CODE, SimpleNamespace(project_data_dir=self.root))
        self.addCleanup(plugin.shutdown)
        self.engine = plugin._engine
        self.init_chat = register.register_init_chat_hook.call_args.args[0]
        config = next(call.args[0] for call in register.register_frontend_config_page.call_args_list
                      if call.args[0].page_id == CANVAS_PAGE_ID)
        self.actions = {action.id: action.run for action in config.actions}
        self.room = self.engine.create_space(name="Roam test", width=12, height=10, wall_rows=0)["space_id"]
        self.player = self.engine.ensure_player_avatar(space_id=self.room, name="旅行者")["actor_id"]
        self.engine.place_actor(self.player, self.room, 4, 4)

    def place(self, blueprint, x, y, **kwargs):
        return self.engine.place_from_blueprint(blueprint, self.room, x, y, **kwargs)["entity_id"]

    def invoke(self, method, **values):
        return self.actions[method]({"space_id": self.room, "player_id": self.player, **values})

    def interact(self, entity_id, action="", kind="entity"):
        return self.invoke("player_interact", target_kind=kind, target_id=entity_id, action=action, facing="right")

    def edit_note(self, entity_id, op, **values):
        return self.invoke("player_note", entity_id=entity_id, op=op, **values)

    def position(self):
        frame = self.engine.live_actor_frame(self.player)
        return frame["x"], frame["y"]

    def test_ranking_filters_decorative_objects_and_accepts_secondary_actions(self):
        def decor(x, y):
            return self.engine.place_ephemeral_entity(
                self.room, {"name": "景物", "solid": False, "placement": "floor"}, x=x, y=y,
            )["entity_id"]

        scenery = decor(5, 4)
        book = self.place("default_notebook", 4, 3)
        snack = self.place("default_snack", 4, 5)
        npc = self.engine.import_actor(name="邻居", space_id=self.room, x=3, y=4)["actor_id"]
        with self.engine._lock:
            player = self.engine._world["actors"][self.player]
            player["facing"] = "right"
            prompts = self.engine._player_near_prompts_locked(player)
            self.assertEqual([(p["target_id"], p.get("action")) for p in prompts],
                             [(book, "read"), (snack, "consume"), (npc, None)])
            self.assertEqual(self.engine._player_near_prompt_locked(player), prompts[0])
        self.assertEqual(self.interact(scenery)["interaction"]["kind"], "none")
        self.assertEqual(self.interact(snack, "read")["interaction"]["kind"], "action")
        taken = self.interact(snack, "take")
        self.assertEqual(taken["interaction"]["action"], "take")
        self.assertEqual(taken["changes"]["removed_entity_ids"], [snack])
        self.assertEqual(taken["inventory"]["items"][0]["entity_id"], snack)
        self.assertEqual(self.interact(npc, kind="actor")["interaction"]["kind"], "talk_actor")

        self.engine.place_actor(self.player, self.room, 7, 5)
        nearer = decor(7, 5)
        decor(8, 5)
        with self.engine._lock:
            prompts = self.engine._player_near_prompts_locked(self.engine._world["actors"][self.player])
        self.assertEqual([(p["target_id"], p.get("action")) for p in prompts], [(nearer, "look")])

    def test_story_letter_read_and_edit_on_map_and_in_inventory(self):
        self.room = self.engine.create_space(name="Story", width=12, height=10, wall_rows=0,
                                             isolated_persona=True)["space_id"]
        self.player = self.engine.ensure_player_avatar(space_id=self.room, name="旅行者")["actor_id"]
        self.engine.place_actor(self.player, self.room, 4, 4)
        self.init_chat(SimpleNamespace(character_names=["旅店老板"]))
        self.place("default_snack", 5, 4)
        letter = self.engine.place_ephemeral_entity(self.room, {
            "name": "来信", "brief": "一封折起的信", "detail": "明天在图书馆见。",
            "traits": {"portable": {"weight": "light"}, "inscribable": {
                "writable_by_ai": False, "entries": [{"by": "寄信人", "text": "请留个回信。", "ts": 100}],
            }},
        }, x=4, y=3)["entity_id"]
        before = next(e for e in self.engine.snapshot_for_ui(self.room)["entities"] if e["entity_id"] == letter)
        self.assertEqual(before["traits"]["inscribable"]["entries"], [])
        self.assertEqual(before["detail"], "")

        read = self.interact(letter, "read")
        note = read["interaction"]["note_entity"]
        self.assertEqual(note["detail"], "明天在图书馆见。")
        self.assertEqual(note["traits"]["inscribable"]["entries"][0]["by"], "寄信人")
        self.assertEqual(read["changes"]["entities"][0], note)
        self.assertIn(self.player, self.engine._world["entities"][letter]["examined_by"])
        self.assertFalse(self.edit_note(letter, "delete", entry_index=0)["ok"])
        self.assertFalse(self.edit_note(letter, "append", text="（点头）")["ok"])
        added = self.edit_note(letter, "append", text="（想了想）" + "字" * 130)
        entry = added["note_entity"]["traits"]["inscribable"]["entries"][1]
        self.assertEqual((entry["by"], entry["actor_id"], entry["text"]), ("旅行者", self.player, "字" * 120))
        edited = self.edit_note(letter, "edit", entry_index=1, expected_entry=entry, text="收到 (微笑)")
        self.assertEqual(edited["changes"]["entities"][0]["traits"]["inscribable"]["entries"][1]["text"], "收到")
        self.assertFalse(self.edit_note(letter, "delete", entry_index=1, expected_entry=entry)["ok"])
        self.assertTrue(self.edit_note(letter, "delete", entry_index=1)["ok"])
        self.assertEqual(self.position(), (4, 4))

        self.engine.place_actor(self.player, self.room, 10, 7)
        self.assertEqual(self.interact(letter, "read")["interaction"]["kind"], "none")
        self.assertFalse(self.edit_note(letter, "append", text="隔空留言")["ok"])
        self.assertEqual(self.position(), (10, 7))

        self.engine.place_actor(self.player, self.room, 4, 4)
        self.assertTrue(self.invoke("player_inventory", operation="pickup", entity_id=letter)["ok"])
        self.engine.place_actor(self.player, self.room, 10, 7)
        carried = self.invoke("player_inventory", operation="use", entity_id=letter, verb="read")
        self.assertEqual(carried["note_entity"]["detail"], note["detail"])
        self.assertEqual(carried["note_entity"]["traits"]["inscribable"]["entries"], note["traits"]["inscribable"]["entries"])
        packed = self.edit_note(letter, "append", text="随身笔记")
        self.assertEqual(packed["inventory"]["items"][0]["traits"]["inscribable"]["entries"][1]["text"], "随身笔记")
        packed = self.edit_note(letter, "edit", entry_index=1, text="随身信件")
        restored = WorldEngine(code_dir=WORLD_CODE, data_root=self.data_root, project_root=self.root)
        stored = restored.inventory_state(self.player)["items"][0]["traits"]["inscribable"]["entries"][1]
        self.assertEqual(stored, packed["note_entity"]["traits"]["inscribable"]["entries"][1])
        packed = self.edit_note(letter, "delete", entry_index=1)
        self.assertEqual(packed["inventory"]["items"][0]["traits"]["inscribable"]["entries"], note["traits"]["inscribable"]["entries"])
        self.assertEqual(self.position(), (10, 7))

        events = self.engine.poll_events(kinds=["entity_read", "entity_inscribed"])
        self.assertEqual([event["payload"].get("op", "read") for event in events],
                         ["read", "append", "edit", "delete", "read", "append", "edit", "delete"])
        self.assertTrue(all(event["actor_id"] == self.player for event in events))

    def test_reading_activity_and_player_write_protections(self):
        shelf = self.place("default_bookshelf", 5, 4)
        read = self.interact(shelf)["interaction"]
        self.assertEqual(read["action"], "interact")
        self.assertTrue(read["note_entity"]["detail"])
        self.assertNotIn("inscribable", read["note_entity"]["traits"])
        self.assertEqual(read["note_entity"]["traits"]["activity"]["progress"], 1)
        book = self.place("default_notebook", 4, 3)
        npc = self.engine.import_actor(name="邻居", space_id=self.room, x=3, y=4)["actor_id"]
        self.assertFalse(self.edit_note(book, "append", text="NPC", player_id=npc)["ok"])
        self.engine.set_external_overlay(self.room, {"view_only": True})
        self.assertFalse(self.edit_note(book, "append", text="只读")["ok"])
        self.assertEqual(self.interact(book, "read")["interaction"]["action"], "read")
        self.assertEqual(self.position(), (4, 4))

    def test_portal_open_close_and_entry_are_distinct(self):
        destination = self.engine.create_space(name="Next", width=12, height=10, wall_rows=0)["space_id"]
        door = self.place("default_door", 5, 4, portal_target_space_id=destination)
        opened = self.interact(door, "open", kind="portal")
        self.assertTrue(opened["changes"]["entities"][0]["traits"]["portal"]["is_open"])
        self.assertEqual(self.position(), (4, 4))
        self.assertFalse(self.engine.step_player_move(self.player, 1, 0, space_id=self.room)["moved"])
        closed = self.interact(door, "close", kind="portal")
        self.assertFalse(closed["changes"]["entities"][0]["traits"]["portal"]["is_open"])
        self.assertEqual(self.interact(door, "enter", kind="portal")["interaction"]["kind"], "entered_space")

        # Same-space interior doors become walkable when open and refuse closing while occupied.
        self.engine.place_actor(self.player, self.room, 4, 4)
        inner = self.place("default_door", 4, 3)
        self.assertTrue(self.interact(inner, "open")["changes"]["entities"][0]["traits"]["portal"]["is_open"])
        npc = self.engine.import_actor(name="邻居", space_id=self.room, x=4, y=3)["actor_id"]
        self.assertEqual(self.interact(inner, "close")["interaction"]["kind"], "none")
        self.assertIn("门框里", self.engine.execute_act(self.player, inner, "close"))
        self.assertTrue(self.engine._world["entities"][inner]["traits"]["portal"]["is_open"])
        self.engine.place_actor(npc, self.room, 7, 4)
        self.assertFalse(self.interact(inner, "close")["changes"]["entities"][0]["traits"]["portal"]["is_open"])
