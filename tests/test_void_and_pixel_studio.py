"""Tests for void tile digging/guardrails and multi-color Pixel Studio schema/engine."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

WORLD_DIR = Path(__file__).resolve().parents[1]
PLUGINS_PARENT = WORLD_DIR.parent
if str(PLUGINS_PARENT) not in sys.path:
    sys.path.insert(0, str(PLUGINS_PARENT))

from nanami_world import projector, text_compiler
from nanami_world.engine import WorldEngine
from nanami_world.schema import TILE_CATALOG, normalize_custom_frames, normalize_space_tiles, normalize_sprite


class VoidAndPixelStudioTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_root = Path(self._tmp.name) / "data"
        self.engine = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        self.space_id = self.engine.snapshot_for_ui()["active_space_id"]
        self.actor = self.engine.import_actor(name="七海千秋", space_id=self.space_id, x=5, y=5)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_void_tile_catalog_and_persistence(self) -> None:
        self.assertIn("void", TILE_CATALOG)
        self.assertFalse(TILE_CATALOG["void"]["walkable"])
        self.assertFalse(TILE_CATALOG["void"]["is_wall"])
        normalized = normalize_space_tiles({"2,2": "void", "99,99": "void"}, 12, 9)
        self.assertEqual(normalized, {"2,2": "void"})

    def test_paint_void_removes_entities_clears_relief_and_blocks_placement_and_walk(self) -> None:
        # Place an entity (even non-solid / placement=any) on (2, 3)
        bp = self.engine.save_blueprint({
            "name": "测试摆件",
            "brief": "小摆件",
            "detail": "测试用。",
            "footprint": [1, 1],
            "placement": "any",
            "solid": False,
            "sprite": {
                "mode": "pixel_grid",
                "w": 16,
                "h": 16,
                "frames": {"default": ["." * 16 for _ in range(15)] + ["..1111.........."]},
            },
        })
        ent = self.engine.place_from_blueprint(bp["blueprint_id"], self.space_id, 2, 3)

        # Add elevation & stair at (2, 3) to verify void clears relief
        with self.engine._lock:
            sp = self.engine._world["spaces"][self.space_id]
            sp.setdefault("elevations", {})["2,3"] = 1
            sp.setdefault("stairs", {})["2,3"] = "ns"

        # Dig (2, 3) into void; also test edge (0, 2) with auto_expand=True does NOT expand
        res = self.engine.paint_tiles(
            self.space_id,
            [{"x": 2, "y": 3, "tile_id": "void"}, {"x": 0, "y": 2, "tile_id": "void"}],
            auto_expand=True,
        )
        self.assertEqual(res["expanded"], [])
        self.assertIn(ent["entity_id"], res["removed"])
        self.assertEqual(res["painted"], 2)

        snap = self.engine.snapshot_for_ui(self.space_id)
        space = snap["space"]
        self.assertEqual(space["tiles"].get("2,3"), "void")
        self.assertEqual(space["tiles"].get("0,2"), "void")
        self.assertNotIn("2,3", space.get("elevations") or {})
        self.assertNotIn("2,3", space.get("stairs") or {})
        self.assertEqual(self.engine.get_cell_tile(space, 2, 3)["tile_id"], "void")

        # Pickaxe demolish must NOT resurrect void back to wood_floor
        demo = self.engine.paint_tiles(
            self.space_id,
            [{"x": 2, "y": 3, "tile_id": ""}],
            demolish=True,
        )
        self.assertEqual(demo["painted"], 0)
        self.assertEqual(self.engine.snapshot_for_ui(self.space_id)["space"]["tiles"].get("2,3"), "void")

        # Cannot place any entity (even non-solid) on void
        with self.assertRaises(ValueError):
            self.engine.place_from_blueprint(bp["blueprint_id"], self.space_id, 2, 3)

        # Cannot walk on void, and BFS routes around it
        with self.engine._lock:
            sp = self.engine._world["spaces"][self.space_id]
            self.assertFalse(self.engine._is_floor_walkable_locked(sp, 2, 3))
            path = self.engine._bfs_locked(self.space_id, (1, 3), {(3, 3)})
            self.assertIsNotNone(path)
            self.assertNotIn((2, 3), path)

        # Projector must not list void terrain
        rendered = projector.project_terminal_data(self.engine, next(iter(self.engine._world["actors"])))
        self.assertNotIn("虚空", rendered["text"])

        # Painting normal floor back restores walkability and placement
        self.engine.paint_tiles(self.space_id, [{"x": 2, "y": 3, "tile_id": "wood_floor"}])
        with self.engine._lock:
            sp = self.engine._world["spaces"][self.space_id]
            self.assertTrue(self.engine._is_floor_walkable_locked(sp, 2, 3))
        ent2 = self.engine.place_from_blueprint(bp["blueprint_id"], self.space_id, 2, 3)
        self.assertEqual((ent2["x"], ent2["y"]), (2, 3))

    def test_paint_void_skips_actor_cell(self) -> None:
        actors = list(self.engine._world["actors"].values())
        self.assertTrue(actors)
        act = actors[0]
        ax, ay = int(act["x"]), int(act["y"])
        res = self.engine.paint_tiles(
            self.space_id,
            [{"x": ax, "y": ay, "tile_id": "void"}],
            auto_expand=False,
        )
        self.assertEqual(res["skipped_actor_cells"], [[ax, ay]])
        self.assertNotEqual(self.engine.snapshot_for_ui(self.space_id)["space"]["tiles"].get(f"{ax},{ay}"), "void")

    def test_multicolor_sprite_and_legacy_compatibility(self) -> None:
        palette = {
            "0": "#181425",
            "A": "#ff2a85",
            "Z": "#00f0ff",
            "9": "#ffe600",
        }
        top_row = "0AZ9" + "." * 12
        rows = [top_row] + ["." * 16 for _ in range(15)]
        bp = self.engine.save_blueprint({
            "name": "多色像素画",
            "brief": "一幅自绘多色像素画",
            "detail": "保存后应保持原始坐标与调色盘。",
            "footprint": [1, 1],
            "placement": "any",
            "sprite": {
                "mode": "pixel_grid",
                "w": 16,
                "h": 16,
                "frames": {"default": rows},
                "palette": palette,
                "preserve_layout": True,
            },
        })
        reloaded = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        loaded_bp = reloaded.all_blueprints()[bp["blueprint_id"]]
        sp = loaded_bp["sprite"]
        self.assertEqual(sp["palette"], palette)
        self.assertTrue(sp["preserve_layout"])
        # Exact top row preserved (not shifted to bottom by align_bottom)
        self.assertEqual(sp["frames"]["default"][0], top_row)

        # Legacy 6-slot sprite without palette still bottom-aligns and sanitizes
        legacy = normalize_sprite({
            "mode": "pixel_grid",
            "w": 16,
            "h": 16,
            "frames": {"default": ["..11.." + "." * 10] + ["." * 16 for _ in range(15)]},
        })
        self.assertEqual(legacy["palette"], {})
        self.assertFalse(legacy["preserve_layout"])
        self.assertEqual(legacy["frames"]["default"][-1].count("1"), 2)

    def test_saving_new_blueprints_keeps_previous_creations(self) -> None:
        first = self.engine.save_blueprint({"name": "手绘像素物件", "brief": "第一张"})
        second = self.engine.save_blueprint({"name": "手绘像素物件", "brief": "第二张"})
        third = self.engine.save_blueprint({"name": "另一件像素物品"})
        edited = self.engine.save_blueprint({**first, "brief": "第一张修改版"})

        reloaded = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        blueprints = reloaded.all_blueprints()
        self.assertEqual(len({first["blueprint_id"], second["blueprint_id"], third["blueprint_id"]}), 3)
        self.assertEqual(edited["blueprint_id"], first["blueprint_id"])
        self.assertEqual(blueprints[first["blueprint_id"]]["brief"], "第一张修改版")
        self.assertEqual(blueprints[second["blueprint_id"]]["brief"], "第二张")
        self.assertEqual(blueprints[third["blueprint_id"]]["name"], "另一件像素物品")

    def test_saving_new_floor_palettes_with_the_same_name_keeps_both(self) -> None:
        first = self.engine.save_palette({"name": "暖木地板", "room": {"floor_a": "#112233"}})
        second = self.engine.save_palette({"name": "暖木地板", "room": {"floor_a": "#aabbcc"}})
        self.engine.set_space_palette(self.space_id, second["palette_id"])

        reloaded = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        snap = reloaded.snapshot_for_ui(self.space_id)
        self.assertNotEqual(first["palette_id"], second["palette_id"])
        self.assertEqual(reloaded.all_palettes()[first["palette_id"]]["room"]["floor_a"], "#112233")
        self.assertEqual(snap["palette"]["palette_id"], second["palette_id"])
        self.assertEqual(snap["palette"]["room"]["floor_a"], "#aabbcc")

    def test_custom_floor_survives_undo_stamps_and_reload(self) -> None:
        rows = ["X" + "." * 15] + ["." * 16] * 15
        floor = self.engine.save_floor_tile({
            "name": "菱格瓷砖",
            "sprite": {"frames": {"default": rows}, "palette": {"X": "#2468ac"}},
        })
        tid = floor["tile_id"]
        self.assertNotIn(tid, TILE_CATALOG)
        self.engine.paint_tiles(self.space_id, rect={"x0": 4, "y0": 5, "x1": 5, "y1": 5, "tile_id": tid})
        self.assertEqual(self.engine.snapshot_for_ui(self.space_id)["space"]["tiles"]["5,5"], tid)
        self.engine.undo_build(self.space_id)
        self.assertNotIn("5,5", self.engine.snapshot_for_ui(self.space_id)["space"]["tiles"])
        self.engine.redo_build(self.space_id)
        stamp = self.engine.save_build_stamp({"tiles": {"0,0": tid}})
        self.engine.save_floor_tile({**floor, "name": "蓝色瓷砖"})

        reloaded = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        reloaded.paste_build_stamp(self.space_id, 2, 3, stamp["stamp_id"])
        snap = reloaded.snapshot_for_ui(self.space_id)
        saved = reloaded.get_cell_tile(snap["space"], 2, 3)
        self.assertEqual(saved["tile_id"], tid)
        self.assertEqual(saved["name"], "蓝色瓷砖")
        self.assertEqual(saved["sprite"]["frames"]["default"], rows)
        self.assertTrue(saved["walkable"])
        self.assertFalse(saved["is_wall"])
        self.assertEqual(snap["space"]["tiles"]["5,5"], tid)
        self.assertIn("蓝色瓷砖", projector.project_terminal_data(reloaded, self.actor["actor_id"])["text"])

    def test_ai_floor_compiler_uses_large_checkerboard_squares_by_default(self) -> None:
        rows = ["AB" * 8, "BA" * 8] * 8
        parsed = {"name": "棋盘地板", "palette": {"A": "#ffffff", "B": "#123456"}, "rows": rows}
        with patch.object(text_compiler, "_ask_llm_json", return_value=parsed):
            floor = text_compiler.compile_floor_tile_from_text("蓝白棋盘瓷砖")
            fine = text_compiler.compile_floor_tile_from_text("每格 1 像素的蓝白棋盘瓷砖")
        coarse_rows = ["A" * 8 + "B" * 8] * 8 + ["B" * 8 + "A" * 8] * 8
        self.assertEqual(floor["sprite"]["frames"]["default"], coarse_rows)
        self.assertEqual(fine["sprite"]["frames"]["default"], rows)
        self.assertEqual(floor["sprite"]["palette"], parsed["palette"])

        parsed["rows"] = ["Z" * 16] + rows[1:]
        with patch.object(text_compiler, "_ask_llm_json", return_value=parsed):
            with self.assertRaisesRegex(ValueError, "颜色"):
                text_compiler.compile_floor_tile_from_text("蓝白棋盘瓷砖")

    def test_copying_builtin_ground_preserves_original_and_source_properties(self) -> None:
        sprite = {"frames": {"default": ["A" * 16] * 16}, "palette": {"A": "#113355"}}
        copy = self.engine.save_floor_tile({"name": "深蓝池水", "source_tile_id": "water", "sprite": sprite})
        tid = copy["tile_id"]
        self.assertNotEqual(tid, "water")
        with self.assertRaisesRegex(ValueError, "自定义地板不存在"):
            self.engine.save_floor_tile({**copy, "tile_id": "water"})
        self.engine.save_floor_tile({"tile_id": tid, "name": "夜色池水", "sprite": sprite})
        self.engine.paint_tiles(self.space_id, [
            {"x": 2, "y": 3, "tile_id": "water"}, {"x": 3, "y": 3, "tile_id": tid},
        ])

        reloaded = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        space = reloaded.snapshot_for_ui(self.space_id)["space"]
        original = reloaded.get_cell_tile(space, 2, 3)
        self.assertEqual(original, TILE_CATALOG["water"])
        custom = reloaded.get_cell_tile(space, 3, 3)
        self.assertEqual((custom["tile_id"], custom["name"], custom["source_tile_id"]), (tid, "夜色池水", "water"))
        self.assertFalse(custom["walkable"])
        self.assertEqual(custom["texture"], "water")

    def test_ai_item_description_rewrites_only_description_fields(self) -> None:
        with patch.object(text_compiler, "_ask_llm_json", return_value={"name": "替换名称", "brief": "铜色" * 20}):
            result = text_compiler.rewrite_item_description(
                name="旧时钟", brief="木框时钟", detail="玻璃表面留着细痕。", instruction="白描突出铜色。",
            )
        self.assertEqual(result, {"brief": ("铜色" * 20)[:25], "detail": "玻璃表面留着细痕。"})

    def test_custom_wall_blocks_movement_and_sight_and_supports_wall_objects(self) -> None:
        sprite = {"frames": {"default": ["A" * 16] * 16}, "palette": {"A": "#926d60"}}
        floor = self.engine.save_floor_tile({"name": "练习地板", "sprite": sprite})
        wall = self.engine.save_terrain_tile({
            "name": "灰砖墙", "sprite": sprite, "source_tile_id": "brick_wall",
        }, kind="wall")
        tid = wall["tile_id"]
        actor_id = self.actor["actor_id"]
        peer = self.engine.import_actor(name="邻居", space_id=self.space_id, x=5, y=3)["actor_id"]
        self.assertIn(peer, self.engine.visible_peer_ids(actor_id, spatial_filter=True))
        self.engine.paint_tiles(self.space_id, [{"x": 5, "y": 4, "tile_id": tid}])
        self.assertNotIn(peer, self.engine.visible_peer_ids(actor_id, spatial_filter=True))
        snap = self.engine.snapshot_for_ui(self.space_id)
        self.assertFalse(self.engine._is_floor_walkable_locked(snap["space"], 5, 4))

        self.engine.undo_build(self.space_id)
        self.assertIn(peer, self.engine.visible_peer_ids(actor_id, spatial_filter=True))
        self.engine.redo_build(self.space_id)
        clock = self.engine.place_from_blueprint("default_wall_clock", self.space_id, 5, 4)
        with self.assertRaisesRegex(ValueError, "自定义地板不存在"):
            self.engine.save_floor_tile(wall)

        self.engine.save_terrain_tile({**wall, "name": "苔砖墙"}, kind="wall")
        self.engine.save_floor_tile({**floor, "name": "蓝灰地板"})
        reloaded = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        snap = reloaded.snapshot_for_ui(self.space_id)
        tile = reloaded.get_cell_tile(snap["space"], 5, 4)
        self.assertEqual((tile["tile_id"], tile["name"]), (tid, "苔砖墙"))
        self.assertTrue(tile["is_wall"])
        self.assertEqual(tile["source_tile_id"], "brick_wall")
        self.assertEqual(tile["texture"], "brick")
        self.assertEqual(tile["sprite"]["frames"]["default"], sprite["frames"]["default"])
        self.assertIn(clock["entity_id"], {entity["entity_id"] for entity in snap["entities"]})
        self.assertIn("蓝灰地板", {tile["name"] for tile in snap["tile_catalog"]})

    def test_custom_skin_roundtrip_16x24_and_23x32(self) -> None:
        actor_id = next(iter(self.engine._world["actors"]))
        pal = {"0": "#1d1722", "1": "#fde8d8", "A": "#ff8fab", "B": "#5e86c4"}
        down_16 = ["....00000000...." if y < 6 else "....11AABB11...." for y in range(24)]
        cf = normalize_custom_frames({
            "w": 16,
            "h": 24,
            "down": down_16,
            "up": down_16,
            "right": down_16,
            "palette": pal,
        })
        self.assertEqual((cf["w"], cf["h"]), (16, 24))
        updated = self.engine.set_actor_appearance(actor_id, appearance={"custom_frames": cf})
        self.assertEqual(updated["appearance"]["custom_frames"]["palette"], pal)
        self.assertEqual(len(updated["appearance"]["custom_frames"]["up"]), 24)

        down_23 = [".....0000000000000....." for _ in range(32)]
        cf2 = normalize_custom_frames({
            "w": 23,
            "h": 32,
            "down": down_23,
            "palette": {"0": "#201721"},
        })
        self.assertEqual((cf2["w"], cf2["h"]), (23, 32))


if __name__ == "__main__":
    unittest.main()
