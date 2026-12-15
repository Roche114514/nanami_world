"""Tests for item rotation/mirroring, building renaming (sandbox + tycoon), and sandbox building moving."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

WORLD_DIR = Path(__file__).resolve().parents[1]
PLUGINS_PARENT = WORLD_DIR.parent
if str(PLUGINS_PARENT) not in sys.path:
    sys.path.insert(0, str(PLUGINS_PARENT))

from nanami_world import building_architect, town_builder
from nanami_world.engine import WorldEngine
from nanami_world.tycoon.state import validate as validate_tycoon


class BuildingEditAndRotationTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_root = Path(tmp.name) / "data"
        self.engine = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        self.sid = self.engine.snapshot_for_ui()["active_space_id"]

    def _reload(self) -> WorldEngine:
        self.engine = WorldEngine(code_dir=WORLD_DIR, data_root=self.data_root)
        return self.engine

    def test_place_rotate_mirror_surface_children_undo_and_stamp(self) -> None:
        # 1. Place with initial rotation + flip_x and verify persistence across reload
        placed_desk = self.engine.place_from_blueprint(
            "default_desk", self.sid, 2, 2, quarter_turns=1, flip_x=True,
        )
        self.assertEqual(placed_desk["footprint"], [1, 2])
        self.assertEqual(placed_desk["turns"], 1)
        self.assertTrue(placed_desk["flip_x"])
        self._reload()
        loaded = self.engine._world["entities"][placed_desk["entity_id"]]
        self.assertEqual(loaded["footprint"], [1, 2])
        self.assertEqual(loaded["turns"], 1)
        self.assertTrue(loaded["flip_x"])

        # 2. Desk (2x1 surface) with a z=1 item on right half: rotate 90° and verify child remap + undo/redo
        desk = self.engine.place_from_blueprint("default_desk", self.sid, 5, 3)
        self.assertEqual(desk["footprint"], [2, 1])
        drink = self.engine.place_from_blueprint("default_hot_drink", self.sid, 6, 3)
        self.assertEqual(drink["parent_id"], f"entity:{desk['entity_id']}")
        self.assertEqual((drink["x"], drink["y"], drink["z"]), (6, 3, 1))

        rotated = self.engine.rotate_entity(desk["entity_id"], delta_turns=1)
        self.assertEqual(rotated["footprint"], [1, 2])
        self.assertEqual(rotated["turns"], 1)
        drink_after = self.engine._world["entities"][drink["entity_id"]]
        # Relative (1, 0) on 2x1 -> clockwise 90° -> relative (0, 1) on 1x2
        self.assertEqual((drink_after["x"], drink_after["y"]), (rotated["x"], rotated["y"] + 1))
        self.assertEqual(drink_after["turns"], 1)

        # Mirror desk horizontally while keeping footprint
        mirrored = self.engine.rotate_entity(desk["entity_id"], flip_x=True)
        self.assertTrue(mirrored["flip_x"])
        self.assertEqual(mirrored["footprint"], [1, 2])

        # Undo mirror and undo rotation
        self.engine.undo_build(self.sid)
        self.assertFalse(self.engine._world["entities"][desk["entity_id"]]["flip_x"])
        self.engine.undo_build(self.sid)
        desk_undone = self.engine._world["entities"][desk["entity_id"]]
        drink_undone = self.engine._world["entities"][drink["entity_id"]]
        self.assertEqual(desk_undone["footprint"], [2, 1])
        self.assertEqual(desk_undone["turns"], 0)
        self.assertEqual((drink_undone["x"], drink_undone["y"]), (6, 3))

        # Redo rotation
        self.engine.redo_build(self.sid)
        self.assertEqual(self.engine._world["entities"][desk["entity_id"]]["turns"], 1)
        self.assertEqual(self.engine._world["entities"][desk["entity_id"]]["footprint"], [1, 2])

        # 3. Wall-adjacent smart snap when rotating 2x1 -> 1x2 near bottom border
        sp = self.engine._world["spaces"][self.sid]
        bottom_y = sp["height"] - 1
        edge_desk = self.engine.place_from_blueprint("default_desk", self.sid, 8, bottom_y)
        self.assertEqual(edge_desk["footprint"], [2, 1])
        snapped = self.engine.rotate_entity(edge_desk["entity_id"], delta_turns=1)
        self.assertEqual(snapped["footprint"], [1, 2])
        self.assertEqual(snapped["y"], bottom_y - 1)

        # 4. Build stamp preserves turns & flip_x
        stamp = self.engine.save_build_stamp({
            "name": "旋转组合",
            "width": 2,
            "height": 2,
            "entities": [
                {"blueprint_id": "default_desk", "x": 0, "y": 0, "footprint": [1, 2], "z": 0, "turns": 3, "flip_x": True},
            ],
        })
        pasted = self.engine.paste_build_stamp(self.sid, 0, 5, stamp["stamp_id"])
        self.assertEqual(pasted["pasted_entities"], 1)
        desk_copy = next(
            e for e in self.engine._world["entities"].values()
            if e["space_id"] == self.sid and (e["x"], e["y"]) == (0, 5) and e["blueprint_id"] == "default_desk"
        )
        self.assertEqual(desk_copy["footprint"], [1, 2])
        self.assertEqual(desk_copy["turns"], 3)
        self.assertTrue(desk_copy["flip_x"])

    def test_sandbox_rename_building_multifloor_and_undo(self) -> None:
        town_res = self.engine.create_default_town()
        town_sid = town_res["town_space_id"]
        home_b = next(b for b in self.engine._world["spaces"][town_sid]["buildings"] if b["building_id"] == "bldg_home")
        home_sid = home_b["interior_space_id"]

        # Add a 2F floor to bldg_home via building_architect to verify multi-floor rename sync
        building_architect.build_multifloor_building_interiors(
            self.engine,
            town_space_id=town_sid,
            space_1f_id=home_sid,
            building_meta=home_b,
            floor_plan=[1, 2],
            role="home",
            building_name=home_b["name"],
            floor_tile="wood_floor",
            wall_tile="wood_wall",
            bed_count=2,
            door_coords_1f=[(7, 9)],
        )
        f2_sid = next(
            sid for sid, sp in self.engine._world["spaces"].items()
            if sp.get("building_group_id") == home_sid and int(sp.get("floor_index", 1)) == 2
        )

        res = self.engine.rename_building(town_sid, "bldg_home", "千秋秘密基地")
        self.assertEqual(res["name"], "千秋秘密基地")
        self.assertEqual(res["building_id"], "bldg_home")
        self.assertEqual(res["interior_space_id"], home_sid)

        tsp = self.engine._world["spaces"][town_sid]
        updated_b = next(b for b in tsp["buildings"] if b["building_id"] == "bldg_home")
        self.assertEqual(updated_b["name"], "千秋秘密基地")
        self.assertEqual(updated_b["role"], "home")
        self.assertEqual(self.engine._world["spaces"][home_sid]["name"], "千秋秘密基地")
        self.assertIn("千秋秘密基地", self.engine._world["spaces"][f2_sid]["name"])

        ext_door = next(
            e for e in self.engine._world["entities"].values()
            if e["space_id"] == town_sid and (e.get("traits") or {}).get("portal", {}).get("target_space_id") == home_sid
        )
        self.assertEqual(ext_door["name"], "千秋秘密基地正门")
        self.assertIn("千秋秘密基地", ext_door["brief"])

        # Undo restores 1F, 2F, building metadata, and street door
        self.engine.undo_build(town_sid)
        self.assertEqual(self.engine._world["spaces"][home_sid]["name"], "七海的小屋")
        self.assertIn("七海的小屋", self.engine._world["spaces"][f2_sid]["name"])
        self.assertEqual(
            next(b for b in self.engine._world["spaces"][town_sid]["buildings"] if b["building_id"] == "bldg_home")["name"],
            "七海的小屋",
        )
        self.engine.redo_build(town_sid)
        self.assertEqual(self.engine._world["spaces"][home_sid]["name"], "千秋秘密基地")

    def test_sandbox_move_building_overlap_rotation_road_validation_and_undo(self) -> None:
        town_res = self.engine.create_default_town()
        town_sid = town_res["town_space_id"]

        # Create a clean flat lawn area in the south-east / empty strip via custom town for deterministic placement
        custom_town = self.engine.create_space(
            name="测试自由镇", width=28, height=22, wall_rows=0, space_kind="town", switch_active=True,
        )["space_id"]
        grass_cells = [{"x": x, "y": y, "tile_id": "grass"} for y in range(22) for x in range(28)]
        # Central road cross
        for x in range(2, 26):
            grass_cells.append({"x": x, "y": 11, "tile_id": "cobble"})
        for y in range(2, 20):
            grass_cells.append({"x": 14, "y": y, "tile_id": "cobble"})
        self.engine.paint_tiles(custom_town, grass_cells)

        b1 = town_builder.build_building_subworld(
            self.engine,
            custom_town,
            building_id="bldg_tea",
            name="青茶屋",
            ext_x=3, ext_y=4, ext_w=6, ext_h=5,
            door_x=6, door_y=8,
            entrance_side="south",
            wall_tile="white_wall",
            walkway=[{"x": 6, "y": y, "tile_id": "cobble"} for y in range(9, 11)],
        )
        b2 = town_builder.build_building_subworld(
            self.engine,
            custom_town,
            building_id="bldg_book",
            name="旧书屋",
            ext_x=18, ext_y=4, ext_w=6, ext_h=5,
            door_x=21, door_y=8,
            entrance_side="south",
            wall_tile="brick_wall",
            walkway=[{"x": 21, "y": y, "tile_id": "cobble"} for y in range(9, 11)],
        )

        # Reject overlap with bldg_book
        with self.assertRaises(ValueError):
            self.engine.move_building(custom_town, "bldg_tea", 16, 4)

        # 1. Partial overlap nudge (+2 east) preserves underlay of overlapping cells
        nudge = self.engine.move_building(custom_town, "bldg_tea", 5, 4, entrance_side="south")
        self.assertEqual((nudge["x"], nudge["y"]), (5, 4))
        self.assertEqual(self.engine._world["spaces"][custom_town]["tiles"]["3,4"], "grass")
        self.assertEqual(self.engine._world["spaces"][custom_town]["tiles"]["4,4"], "grass")

        # 2. Move across road to south side, rotate entrance to north, auto connect road
        moved = self.engine.move_building(
            custom_town, "bldg_tea", 4, 14, entrance_side="north", auto_connect_road=True,
        )
        self.assertEqual((moved["x"], moved["y"], moved["entrance_side"]), (4, 14, "north"))
        self.assertEqual((moved["door_x"], moved["door_y"]), (7, 14))
        self.assertGreater(moved["walkway_cells"], 0)
        # Previous location (including previously overlapped cells 5..8, 4..8) restored cleanly to grass
        for cx in range(5, 11):
            for cy in range(4, 9):
                self.assertEqual(self.engine._world["spaces"][custom_town]["tiles"][f"{cx},{cy}"], "grass")

        # Verify street door moved & interior return portal points to new landing (7, 13)
        ext_door = self.engine._world["entities"][b1["exterior_door_id"]]
        int_door = self.engine._world["entities"][b1["interior_door_id"]]
        self.assertEqual((ext_door["x"], ext_door["y"]), (7, 14))
        self.assertEqual(
            (int_door["traits"]["portal"]["target_x"], int_door["traits"]["portal"]["target_y"]),
            (7, 13),
        )
        self.assertTrue(self.engine.validate_town(custom_town)["ok"])

        # Undo restores previous position & tiles cleanly
        self.engine.undo_build(custom_town)
        b_after_undo = next(
            b for b in self.engine._world["spaces"][custom_town]["buildings"] if b["building_id"] == "bldg_tea"
        )
        self.assertEqual((b_after_undo["x"], b_after_undo["y"], b_after_undo["entrance_side"]), (5, 4, "south"))
        self.assertEqual((self.engine._world["entities"][b1["exterior_door_id"]]["x"],
                          self.engine._world["entities"][b1["exterior_door_id"]]["y"]), (8, 8))

        # Keep b2 untouched
        self.assertEqual(b2["building_id"], "bldg_book")

    def test_tycoon_rename_building_camp_and_persist(self) -> None:
        info = self.engine.create_tycoon("晴川营地", "standard", mode="town", start="wilderness", living=True)
        rid = info["realm_id"]
        camp_sid = rid + "_home"

        self.engine.tycoon_command({
            "realm_id": rid,
            "command_id": "cmd-rename-camp-1",
            "expected_revision": info["revision"],
            "operation": "rename_building",
            "building": camp_sid,
            "name": "星光河畔营地",
        })
        validate_tycoon(self.engine._world)

        tsp = self.engine._world["spaces"][rid]
        camp_b = next(b for b in tsp["buildings"] if b["interior_space_id"] == camp_sid)
        self.assertEqual(camp_b["name"], "星光河畔营地")
        self.assertEqual(self.engine._world["spaces"][camp_sid]["name"], "星光河畔营地")
        ext_door = next(
            e for e in self.engine._world["entities"].values()
            if e["space_id"] == rid and (e.get("traits") or {}).get("portal", {}).get("target_space_id") == camp_sid
        )
        self.assertEqual(ext_door["name"], "星光河畔营地正门")

        # Reload from disk and verify still valid
        self._reload()
        validate_tycoon(self.engine._world)
        self.assertEqual(self.engine._world["spaces"][camp_sid]["name"], "星光河畔营地")


if __name__ == "__main__":
    unittest.main()
