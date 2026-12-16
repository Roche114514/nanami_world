"""Offline fixture images and real plugin actions. No external model calls."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import time
import unittest

from PIL import Image, ImageDraw, ImageOps

from experiment_tycoon_characters import directory, fixture, runtime, sample
from plugins.nanami_world import (reference_skin as skins, sprite_chibi, sprite_design,
                                 sprite_layers, sprite_skills, sprite_traits, text_compiler)
from plugins.nanami_world.schema import (APPEARANCE_HAIR_STYLES, APPEARANCE_OUTFITS,
                                         default_appearance, normalize_custom_frames)


def example(hair, suit, ornament, color):
    app = default_appearance("example")
    app.update(hair_style=hair, outfit_style=suit, hair_color=color, outfit_color="#436284",
               skin="#ffdfbd", outfit_inner="#fff4da", outfit_accent="#ff993d", eye_color="#365170",
               accessory_color="#c94868", legs_color="#433a58", shoes_color="#763448")
    return sprite_layers.build(app, ornament=ornament)


def portrait():
    """A synthetic, transparent portrait with pale hair, a clip and wide white sleeves."""
    art = Image.new("RGBA", (160, 220))
    draw = ImageDraw.Draw(art)
    draw.rectangle((55, 5, 104, 55), fill="#ffe2a7")
    draw.rectangle((59, 28, 100, 54), fill="#ffe2c9")
    draw.rectangle((62, 34, 67, 39), fill="#cd1934")
    draw.rectangle((94, 34, 99, 39), fill="#cd1934")
    draw.rectangle((98, 13, 108, 23), fill="#5899ef")
    draw.rectangle((46, 56, 113, 182), fill="#fafafc")
    draw.rectangle((5, 69, 155, 103), fill="#fafafc")
    draw.rectangle((47, 57, 112, 62), fill="#2645cf")
    draw.rectangle((71, 62, 79, 182), fill="#2645cf")
    draw.rectangle((50, 183, 108, 215), fill="#2f2234")
    return art


def fitted_portrait(hair, coat, *, lenses=False, spikes=True, collar=True):
    """A narrow neck with straight sleeves extending beyond a head width."""
    art = Image.new("RGBA", (144, 240))
    draw = ImageDraw.Draw(art)
    draw.rectangle((51, 11, 92, 31), fill=hair)
    if spikes:
        for x in (51, 61, 71, 81):
            draw.polygon([(x, 11), (x+5, 2), (x+11, 11)], fill=hair)
    else:
        draw.rectangle((51, 3, 92, 11), fill=hair)
    draw.rectangle((56, 26, 87, 47), fill="#ffdfbf")
    draw.rectangle((63, 47, 80, 69), fill="#ffdfbf")
    for x in (60, 74):
        draw.rectangle((x, 32, x+9, 37), fill="#161328" if lenses else "#328cca")
    if collar:
        draw.rectangle((55, 54, 88, 72), fill=coat)
    draw.rectangle((22, 70, 121, 187), fill=coat)
    draw.rectangle((43, 188, 100, 239), fill="#242739")
    return art


def prepare(data):
    rows = sample(False)
    rows[0]["setting"] = "双马尾，穿蓝色连衣裙。"
    rows[0]["pack_sprites"] = []
    for n, args in enumerate((("twin", "dress", "none", "#df94b6"), ("bob", "uniform", "bow", "#f2ae45"))):
        path = data / f"portrait{n}.png"
        skins.frame_image(example(*args)).resize((240, 320), Image.Resampling.NEAREST).save(path)
        rows[0]["pack_sprites"].append(dict(path=str(path)))
    rows[1]["pack_sprites"] = rows[0]["pack_sprites"][:1]
    fixture(data, rows, False)


class SheetAdapter:
    supports_reference_images = True

    def __init__(self):
        self.requests = []
        self.references = []

    def generate_image(self, *, prompt, file_path, reference_image_path, **options):
        with Image.open(reference_image_path) as board:
            self.references.append(board.copy())
            if "SELECTED" in prompt:
                assert board.size == (1152, 768)
                assert board.crop((0, 0, 720, 768)).getcolors(1) is None
                assert board.crop((720, 0, 1152, 768)).getcolors(1) is None
            else:
                assert board.mode == "RGBA"
        self.requests.append((prompt, reference_image_path))
        sheet = Image.new("RGB", (1152, 768), "white")
        for i in range(3):
            cf = example("twin", "dress", "none", "#df94b6")
            if "SELECTED" in prompt:
                cf["down"] = (cf["right"], cf["up"], [row[::-1] for row in cf["right"]])[i]
            else:
                cf["down"] = sprite_layers.build(
                    dict(default_appearance("example"), hair_style="twin", outfit_style="dress"),
                    variant=i)["down"]
            sprite = skins.frame_image(cf).resize((312, 416), Image.Resampling.NEAREST)
            sheet.paste(sprite, (384*i+36, 176), sprite)
        sheet.save(file_path)
        return file_path


def job(call, **payload):
    result = call("generate_reference_skin", **payload)
    end = time.monotonic()+10
    while result.get("pending"):
        assert time.monotonic() < end, result
        time.sleep(.025)
        result = call("get_regen_job", job_id=result["job_id"])
    return result


class ReferenceSkinTest(unittest.TestCase):
    def test_chibi_redraws_a_cropped_portrait_without_models(self):
        art = fitted_portrait("#faf7ff", "#191935").crop((0, 0, 144, 156))
        with patch.object(skins, "host_generator", side_effect=AssertionError), \
                patch.object(skins, "sample_portrait", side_effect=AssertionError), \
                patch.object(text_compiler, "_ask_llm_json", side_effect=AssertionError), \
                patch.object(sprite_layers, "build", side_effect=AssertionError):
            results, source = skins.chibi("甲", "蓬松短发，立领外套", art)
        self.assertEqual(source, "local")
        self.assertEqual(len({tuple(a["custom_frames"]["down"]) for a in results}), 3)
        for item in results:
            cf = item["custom_frames"]
            self.assertEqual((cf["w"], cf["h"]), (40,48))
            self.assertEqual(normalize_custom_frames(cf), cf)
            self.assertNotIn("e", "".join(cf["up"]))
            self.assertNotEqual(cf["up"], cf["down"])
            self.assertNotEqual(cf["right"], cf["left"])
            for key in ("down", "left", "up", "right"):
                self.assertIn("f", "".join(cf[key][-5:]))
                self.assertIn("d", cf[key][-1])
                self.assertFalse(set("".join(cf[key])) - set(cf["palette"]) - {"."})

    def test_chibi_short_hair_tracks_the_visible_locks_in_each_view(self):
        def design(art):
            return sprite_design.local_plan(art, *skins.features("甲", "短发", art))

        for hue in ("#f6d5a5", "#305da2", "#553659"):
            with self.subTest(hair=hue):
                art = fitted_portrait(hue, "#192538", spikes=False)
                draw = ImageDraw.Draw(art)
                for x in (51, 84):
                    draw.rectangle((x, 24, x+8, 31), fill=hue)
                # A matching patch on the shoulder must not count as hair.
                draw.rectangle((51, 48, 59, 56), fill=hue)
                short = design(art)
                self.assertLessEqual(max(short["temples"]), 20)
                self.assertEqual(short["flick"], [0, 0])

                draw.rectangle((51, 24, 59, 38), fill=hue)
                draw.polygon([(51, 10), (43, 16), (58, 38), (59, 30)], fill=hue)
                bob = design(art)
                self.assertIn(bob["temples"][0], (23, 24))
                self.assertLessEqual(bob["temples"][1], 20)
                self.assertGreater(bob["nape"], short["nape"])
                self.assertGreater(bob["flick"][0], bob["flick"][1])
                cf = sprite_chibi.render(bob, 0)
                # The lock on the viewer's left is visible when facing right.
                self.assertIn("h", cf["down"][23][:13])
                self.assertIn("h", cf["right"][23][18:23])
                self.assertNotIn("h", cf["left"][23][17:22])
                self.assertIn("H", cf["up"][22])

    def test_chibi_advice_is_bounded_and_directed(self):
        art = portrait()
        desc = "1.外表：左边有绿色缎带。\n2.故事：额外的背景故事。"
        advice = {"crown":[8,7,5,4,1,5,1,4,5,7,8], "hem":100, "boot":7, "collar":-4,
                  "flick":[500, -3],
                  "colors":{"hair_color":"#7744cc", "skin":"wrong"},
                  "shapes":[{"view":"pin","kind":"poly","color":"#10ec81",
                             "points":[[9,5],[15,8],[9,9]]},
                            {"view":"back","kind":"oval","color":"#05fcad","points":[[3,30],[-3,25]]},
                            {"kind":"invalid","points":[]}]}
        base, detail = skins.features("甲", desc, art)
        original = sprite_design.local_plan(art, base, detail)
        checked = sprite_design.refine(original, advice)
        self.assertEqual(checked["flick"], [4, 0])
        self.assertEqual((checked["hem"],checked["collar"],len(checked["shapes"])), (41,0,2))
        self.assertEqual(original["colors"]["skin"], checked["colors"]["skin"])
        self.assertIsNone(sprite_design.refine(original, {"nape":float("nan"),"colors":[],
                          "shapes":[None, {"view":"all","kind":"line","points":[[1,2],[0,{}]]}]}))
        cf = sprite_chibi.render(checked, 0)
        self.assertEqual(cf, normalize_custom_frames(cf))
        self.assertIn("0", "".join(cf["left"]))
        self.assertNotIn("0", "".join(cf["right"]))
        self.assertIn("1", "".join(cf["up"]))
        self.assertNotIn("1", "".join(cf["down"]))
        with patch.object(text_compiler, "_ask_llm_json", return_value=advice) as ask:
            results, used = skins.chibi("甲", desc, art, "text", "领口加红色丝带")
            self.assertEqual(used, "text")
            self.assertEqual(ask.call_count, 1)
            self.assertIsNone(ask.call_args.kwargs["image_path"])
            self.assertNotIn("背景故事", ask.call_args.args[1])
            self.assertIn("领口加红色丝带", ask.call_args.args[1])
            self.assertEqual(results[0]["custom_frames"], cf)
        with patch.object(text_compiler, "_ask_llm_json", return_value=None) as ask:
            results, used = skins.chibi("甲", desc, art, "vision")
            self.assertTrue(ask.call_args.kwargs["require_image"])
            self.assertFalse(ask.call_args.kwargs["image_path"].exists())
            self.assertEqual((used, len(results)), ("fallback", 3))

    def test_chibi_save_and_no_image_service(self):
        with directory() as data, patch.object(skins, "host_generator", side_effect=AssertionError):
            prepare(data)
            with runtime(data) as (_, call):
                aid = call("import_actor", host_character="清筝", use_llm=False, map_style="doll")["actor"]["actor_id"]
                row = call("skin_references", actor_id=aid)["items"][0]
                ref = dict(actor_id=aid, index=row["index"], revision=row["revision"])
                with patch.object(text_compiler, "_ask_llm_json", side_effect=AssertionError):
                    batch = job(call, **ref, mode="chibi", vision=True)
                self.assertEqual(batch["design_source"], "local")
                with self.assertRaisesRegex(AssertionError, "正面候选"):
                    call("generate_reference_skin", **ref, mode="views", parent_job=batch["job_id"], selection=0)
                app = batch["candidates"][2]
                call("set_actor_appearance", actor_id=aid, appearance=app, map_style="doll")
            with runtime(data) as (plugin, _):
                saved = next(a for a in plugin._engine.list_actors() if a["actor_id"] == aid)
                self.assertEqual(saved["appearance"]["custom_frames"], app["custom_frames"])

    def test_direct_pixels_follow_reference_shape(self):
        art = fitted_portrait("#faf7ff", "#191935")
        # A unique asymmetric attachment has no entry in the component library.
        ImageDraw.Draw(art).polygon([(94, 88), (143, 66), (132, 104), (95, 132)], fill="#2ec374")
        with patch.object(sprite_layers, "build", side_effect=AssertionError), \
                patch.object(skins, "host_generator", side_effect=AssertionError):
            results = skins.sample_portrait(art, {})
            mirrored = skins.sample_portrait(ImageOps.mirror(art), {})
        self.assertEqual(len(results), 3)
        self.assertEqual(len({tuple(r["custom_frames"]["down"]) for r in results}), 3)
        for batch, sign in [(results, 1), (mirrored, -1)]:
            for item in batch:
                cf = item["custom_frames"]
                self.assertEqual(normalize_custom_frames(cf), cf)
                self.assertEqual((cf["w"], cf["h"]), (32, 48))
                self.assertNotIn("up", cf)
                self.assertNotIn("right", cf)
                points = [i%32 for i, (r,g,b,a) in enumerate(skins._pixels(skins.frame_image(cf)))
                          if a and g-r > 72 and g-b > 38]
                self.assertTrue(points and all((x-15.5)*sign > 0 for x in points))
        with self.assertRaisesRegex(ValueError, "背景"):
            skins.sample_portrait(Image.new("RGBA", (100, 130), "white"), {})

    def test_redraw_optional_vision_has_no_catalogue(self):
        art = portrait()
        adapter = SheetAdapter()
        with patch.object(skins, "host_generator", return_value=nullcontext(adapter)), \
                patch.object(text_compiler, "_ask_llm_json", return_value={"design":"Cobalt scalloped cuffs"}) as ask:
            skins.generate(art, {}, vision=True)
        self.assertNotIn("hair_style", ask.call_args.args[0])
        self.assertIn("Cobalt scalloped cuffs", adapter.requests[0][0])
        self.assertEqual(art.tobytes(), adapter.references[0].tobytes())

    def test_single_view_direct_save_and_reload(self):
        with directory() as data:
            prepare(data)
            with runtime(data) as (_, call):
                actor = call("import_actor", host_character="清筝", use_llm=False, map_style="doll")["actor"]
                aid = actor["actor_id"]
                ref = call("skin_references", actor_id=aid)["items"][0]
                direct = job(call, actor_id=aid, mode="pixel", index=ref["index"], revision=ref["revision"])
                selected = direct["candidates"][1]
                call("set_actor_appearance", actor_id=aid, appearance=selected, map_style="doll")
            with runtime(data) as (plugin, _):
                saved = next(a for a in plugin._engine.list_actors() if a["actor_id"] == aid)
                self.assertEqual(saved["appearance"]["custom_frames"], selected["custom_frames"])
                self.assertNotIn("up", selected["custom_frames"])

    def test_silhouette_without_pack_notes(self):
        for hair, coat in (("#faf7ff", "#191935"), ("#a84d2c", "#365848"), ("#232133", "#232133")):
            art = fitted_portrait(hair, coat)
            app, detail = skins.features("合成", "", art)
            self.assertEqual((detail["fluffy"], detail["costume"], detail["tall"]), (True, "highcollar", True))
            self.assertEqual((app["hair_color"], app["outfit_color"]), (hair, coat))
            self.assertEqual((app["hair_style"], app["outfit_style"]), ("spiky", "jacket"))
            candidates = [skins.fast(app, detail, i)["custom_frames"] for i in range(3)]
            self.assertEqual(len({tuple(f["down"]) for f in candidates}), 3)
            for cf in candidates:
                self.assertEqual((cf["w"], cf["h"]), (24, 36))
                self.assertEqual(cf, normalize_custom_frames(cf))
                for key in ("down", "right", "up"):
                    self.assertIn("d", cf[key][-1])
                    self.assertFalse(set("".join(cf[key])) - set(cf["palette"]) - {"."})
                self.assertIn("e", cf["down"][11])
                self.assertNotIn("e", "".join(cf["up"]))
                self.assertEqual([len(row.rstrip(".")) for row in cf["right"][10:14]], [20]*4)
        plain = fitted_portrait("#d09c74", "#273043", spikes=False, collar=False)
        app, detail = skins.features("合成", "", plain)
        self.assertEqual((app["hair_style"], detail["costume"], app["outfit_style"]), ("short", "", "jacket"))

    def test_numbered_notes_pose_and_overrides(self):
        desc = "1.姓名：甲\n2.外表：身形高挑，银白色蓬松的头发，常戴墨镜。\n3.故事：朋友是双马尾，穿长裙。"
        for lenses in (False, True):
            art = fitted_portrait("#faf7ff", "#1a2233", lenses=lenses)
            app, detail = skins.features("角色", desc, art)
            self.assertTrue(detail["fluffy"] and detail["tall"])
            self.assertEqual(detail["ornament"], "shades" if lenses else "")
            cf = skins.fast(app, detail)["custom_frames"]
            self.assertEqual("M" in cf["down"][11], lenses)
            self.assertEqual("M" in cf["right"][11], lenses)
            self.assertNotIn("M", "".join(cf["up"]))
        app, detail = skins.features("角色", desc, art, overrides={
            "hair_style":"short", "outfit_style":"jacket", "ornament":"none", "stature":"regular"})
        self.assertEqual((app["hair_style"], detail["costume"], detail["ornament"]), ("short", "", "none"))
        self.assertFalse(detail["fluffy"] or detail["tall"])
        self.assertEqual(skins.fast(app, detail)["custom_frames"]["h"], 32)
        _, detail = skins.features("角色", desc, art, skills=[])
        self.assertFalse(detail["fluffy"] or detail["tall"] or detail["costume"])

    def test_contrasting_sleeves_are_not_a_single_color_dress(self):
        art = portrait()
        draw = ImageDraw.Draw(art)
        draw.rectangle((55, 5, 104, 27), fill="#29569a")
        draw.rectangle((44, 56, 115, 182), fill="#89868b")
        for x in (3, 116):
            draw.rectangle((x, 71, x+39, 133), fill="#302f32")
            draw.rectangle((x+5, 71, x+8, 133), fill="#eeeeef")
        desc = "深藍色短髮，藍色雙眸，頭頂有呆毛。銀灰色內搭，寬袖黑色連帽外套，袖側印有白色條紋。"
        for text in (desc, ""):
            app, detail = skins.features("角色甲", text, art)
            self.assertEqual(detail["costume"], "layered")
            self.assertEqual(app["outfit_style"], "hoodie")
            self.assertEqual(app["outfit_inner"], "#89868b")
            self.assertEqual(app["outfit_color"], "#302f32")
            self.assertEqual(app["outfit_accent"], "#eeeeef")
            frames = skins.fast(app, detail)["custom_frames"]
            self.assertTrue(set("jiJ").issubset("".join(frames["down"])))
            self.assertEqual(frames, skins.fast(*skins.features("另一名字", text, art))["custom_frames"])
        app, detail = skins.features("角色甲", desc, art, overrides={"outfit_style":"wide"})
        self.assertEqual(detail["costume"], "wide")
        self.assertTrue(detail["tuft"])
        self.assertEqual(app["hair_style"], "short")

    def test_english_appearance_and_color_fallback(self):
        text = "Appearance: Long pink hair in twin buns, gold star hairclips, white dress.\nStory: black coat"
        art = portrait().crop((45, 0, 115, 220))
        app, detail = skins.features("新角色", text, art)
        self.assertEqual((app["hair_style"], detail["buns"], detail["ornament"], detail["costume"]),
                         ("long", True, "star", "gown"))
        for variant in range(3):
            frames = skins.fast(app, detail, variant)["custom_frames"]
            self.assertEqual(frames, normalize_custom_frames(frames))
            for direction in ("down", "right", "left", "up"):
                self.assertFalse(set("".join(frames[direction])) - set(frames["palette"]) - {"."})
        plain, details = skins.features("新角色", text, portrait(), overrides={"hair_style":"short", "ornament":"none"})
        self.assertFalse(details["buns"])
        self.assertEqual(plain["hair_style"], "short")
        for name in ("甲", "乙", "丙"):
            base = default_appearance(name)
            sprite_skills.apply_local(base, {"outfit_color":"#363638"}, "", tuple(sprite_skills.CATALOG))
            for slot in ("outfit_accent", "legs_color", "shoes_color"):
                rgb = bytes.fromhex(base[slot][1:])
                self.assertLess(max(rgb)-min(rgb), 15)

    def test_layered_gear_with_traditional_pack_notes(self):
        desc = ("(角色外表：粉紅色長髮，深粉紅色雙眼，兔耳帽和棕色X字護目鏡，粉色連帽外套，"
                "白色燈籠褲，深灰色長靴，斜挎深棕色郵差包，身邊有紡車。)(故事：朋友是黑短发，戴眼镜。)")
        art = portrait()
        draw = ImageDraw.Draw(art)
        draw.rectangle((0, 0, 45, 85), fill="#7c4128")
        draw.rectangle((46, 64, 113, 160), fill="#f6b8c2")
        draw.rectangle((40, 90, 115, 157), fill="#5c362a")
        app, detail = skins.features("合成样例", desc, art)
        self.assertEqual((app["hair_style"], app["outfit_style"], app["accessory"]), ("long", "hoodie", "none"))
        self.assertEqual(detail["gear"], dict(hat="rabbit", goggles="cross", pants="puff",
                                              bag="satchel", prop="wheel"))
        self.assertGreater(bytes.fromhex(app["outfit_color"][1:])[1], 160)
        self.assertLess(bytes.fromhex(detail["gear_colors"]["bag_color"][1:])[1], 99)
        for variant in range(3):
            cf = skins.fast(app, detail, variant)["custom_frames"]
            self.assertEqual((cf["w"], cf["h"], cf["walk_rows"]), (40, 40, 4))
            self.assertEqual(normalize_custom_frames(cf), cf)
            self.assertNotIn("g", "".join(cf["up"]))
            self.assertNotEqual(cf["right"], [line[::-1] for line in cf["left"]])
            self.assertTrue(set("cgnlx").issubset("".join(cf["down"])))
            # Eight pixels of padding on both axes. Keep the shaft off the cheek.
            for rows in (cf["right"], [r[::-1] for r in cf["left"]]):
                for row in rows[18:22]:
                    self.assertEqual(row[27:31], "d..d")
            for key in ("down", "right", "up", "left"):
                self.assertFalse(set("".join(cf[key])) - set(cf["palette"]) - {"."})
                self.assertFalse(set("".join(cf[key][-4:])) & set("gnNxX"))
                self.assertIn("d", cf[key][-1])
        _, plain = skins.features("合成样例", desc, art, skills=[])
        self.assertEqual(plain["gear"], {})

    def test_gear_override_independence(self):
        desc = "短发，戴圆护目镜和兔耳帽，身旁有纺车，带邮差包。"
        art = portrait()
        app, detail = skins.features("示例", desc, art, overrides={"prop":"none", "bag":"none", "goggles":"cross"})
        self.assertEqual(detail["gear"], {"hat":"rabbit", "goggles":"cross"})
        cf = skins.fast(app, detail)["custom_frames"]
        self.assertEqual((cf["w"], cf["h"]), (24, 40))
        self.assertNotIn("x", "".join(cf["down"]))
        self.assertEqual(sprite_traits.selected_layers({}, {"prop":"invalid", "hat":[], "bag":"satchel"}),
                         {"bag":"satchel"})
        self.assertEqual(sprite_traits.layers("黑发少女，背着书包，戴眼镜。"), {})

    def test_skill_palette_and_silhouettes(self):
        app, details = skins.features("测试", "", portrait())
        self.assertEqual([app[k] for k in ("hair_color", "eye_color", "outfit_color",
                                          "outfit_accent", "accessory_color")],
                         ["#ffe2a7", "#cd1934", "#fafafc", "#2645cf", "#5899ef"])
        self.assertEqual((details["costume"], details["ornament"], details["side"]),
                         ("wide", "ribbon", "right"))
        self.assertEqual(app["hair_style"], "bob")
        shapes = set()
        for i in range(3):
            cf = skins.fast(app, details, i)["custom_frames"]
            shapes.add(tuple(row.count(".") for row in cf["down"][18:27]))
            self.assertEqual(cf, normalize_custom_frames(cf))
            for view in ("down", "right", "left", "up"):
                self.assertFalse(set("".join(cf[view])) - set(cf["palette"]) - {"."})
                self.assertIn("d", cf[view][-1])
        self.assertEqual(len(shapes), 3)

    def test_profile_cheek_chin_and_visible_eye(self):
        app = default_appearance("测试")
        cuts = set()
        for hair in APPEARANCE_HAIR_STYLES:
            app["hair_style"] = hair
            for ornament in ("none", "glasses", "bow", "clip", "ribbon", "star", "ears", "headband"):
                for variant in range(3):
                    with self.subTest(hair=hair, ornament=ornament, variant=variant):
                        cf = sprite_layers.build(app, ornament=ornament, variant=variant,
                                                 silhouette=True, consistent=True, side="left")
                        views = [cf["right"]]
                        if "left" in cf:
                            views.append([r[::-1] for r in cf["left"]])
                        for rows in views:
                            # A flush cheek, then a stepped chin. No single-pixel nose.
                            edge = [len(row.rstrip(".")) for row in rows[10:17]]
                            self.assertEqual(edge, [20, 20, 20, 20, 19, 18, 17])
                            self.assertEqual(rows[10][14:17], "ddd")
                            self.assertIn("e", rows[11][14:17])
                            self.assertFalse(set("".join(rows)) - set(cf["palette"]) - {"."})
                        if ornament == "none" and variant == 0:
                            cuts.add(tuple(cf["right"][:19]))
        self.assertEqual(len(cuts), len(APPEARANCE_HAIR_STYLES))

    def test_profile_meets_collar(self):
        app = dict(default_appearance("测试"), hair_style="short", accessory="none")
        for costume in ("", "layered", "gown", "cape", "wide"):
            rows = sprite_layers.build(app, costume=costume)["right"]
            for y in (16, 17):
                self.assertTrue(any(a != "." and b != "." for a, b in zip(rows[y], rows[y+1])), costume)

    def test_side_attachment_and_overrides(self):
        for img, far, near in ((portrait(), "right", "left"), (ImageOps.mirror(portrait()), "left", "right")):
            cf = skins.fast(*skins.features("测试", "", img))["custom_frames"]
            self.assertNotIn("a", "".join(cf[far]))
            self.assertIn("a", "".join(cf[near]))
            for direction, place in (("down", far), ("up", near)):
                points = [x for row in cf[direction] for x, ch in enumerate(row) if ch == "a"]
                self.assertTrue(points and all((x >= 12) == (place == "right") for x in points))
        for costume in ("wide", "cape", "uniform"):
            app, details = skins.features("测试", "", portrait(), overrides={
                "ornament":"none", "outfit_style":costume, "hair_style":"long"})
            self.assertEqual(details["costume"], costume if costume != "uniform" else "")
            self.assertEqual((details["ornament"], app["hair_style"]), ("none", "long"))
            for i in range(3):
                cf = skins.fast(app, details, i)["custom_frames"]
                self.assertEqual(cf, normalize_custom_frames(cf))
                self.assertNotIn("left", cf)

    def test_skill_selection_and_drift(self):
        art = portrait()
        app, details = skins.features("测试", "", art, skills=[])
        self.assertEqual(skins.fast(app, details)["custom_frames"], sprite_layers.build(app))
        _, details = skins.features("测试", "", art, skills=[sprite_skills.PALETTE])
        self.assertFalse(details["costume"] or details["ornament"] or details["consistent"])
        for invalid in ("sprite-costume", ["unknown"], ["../README.md"], [{}]):
            with self.assertRaises(ValueError):
                sprite_skills.enabled(invalid)
        self.assertEqual(sprite_skills.guidance([]), "")
        frame = Image.new("RGBA", (3, 1))
        frame.putdata([(42, 67, 212, 255), (220, 90, 0, 255), (0, 0, 0, 0)])
        sprite_skills.lock_palette(frame, {"J":"#2645cf"})
        self.assertEqual(list(skins._pixels(frame)), [(38, 69, 207, 255), (220, 90, 0, 255), (0, 0, 0, 0)])

    def test_tails_and_vision_preferences(self):
        for style in ("twin", "long", "short", "bob"):
            image = skins.frame_image(example(style, "dress", "none", "#df94b6"))
            art = image.resize((240, 320), Image.Resampling.NEAREST)
            self.assertEqual(sprite_skills.study(art).get("hair_style") == "twin", style == "twin")
        model = dict(hair_style="long", costume="cape", ornament="glasses", side="left")
        with patch.object(text_compiler, "_ask_llm_json", return_value=model) as ask:
            app, details = skins.features("测试", "", portrait(), True, {"ornament":"star"})
            self.assertEqual((app["hair_style"], details["costume"], details["ornament"], details["side"]),
                             ("long", "cape", "star", "left"))
            self.assertIn(sprite_skills.guidance(None), ask.call_args.args[0])
            self.assertEqual(ask.call_count, 1)

    def test_all_frames_and_text(self):
        for hair in APPEARANCE_HAIR_STYLES:
            for suit in APPEARANCE_OUTFITS:
                for accessory in ("none", "bow", "star", "clip", "headband", "glasses", "ears"):
                    cf = example(hair, suit, accessory, "#b08074")
                    self.assertEqual(cf, normalize_custom_frames(cf))
                    for d in ("down", "up", "right"):
                        self.assertFalse(set("".join(cf[d])) - set(cf["palette"]) - {"."})
                        self.assertIn("d", cf[d][-1])
        a = text_compiler._fallback_appearance_from_text("测试", "黑色长发的少女，穿红色卫衣，戴星形发夹")
        self.assertEqual((a["outfit_color"], a["outfit_style"]), ("#c8403c", "hoodie"))
        b = text_compiler._fallback_appearance_from_text("测试", "粉发双马尾，蓝色水手裙，金色发绳")
        self.assertEqual(b["hair_color"], "#f0a0b8")

    def test_vision_is_strict(self):
        img = skins.frame_image(example("twin", "dress", "none", "#dd7799"))
        with patch.object(text_compiler, "_default_adapter", return_value=None):
            with self.assertRaisesRegex(ValueError, "视觉模型"):
                skins.features("test", "", img, True)
        sent = []
        class Vision:
            supports_native_vision = True

            def chat(self, **kwargs):
                sent.append(kwargs["messages"][-1]["content"])
                return SimpleNamespace(content='{"hair_style":"long","ornament":"star","hair_color":"#dceeff"}')

            def decode_response(self, result):
                return result
        with patch.object(text_compiler, "_default_adapter", return_value=Vision()):
            app, details = skins.features("test", "", img, True)
        self.assertEqual(sent[0][1]["type"], "image_url")
        self.assertEqual((app["hair_style"], app["hair_color"], details["ornament"]), ("long", "#dceeff", "star"))
        with self.assertRaises(ValueError):
            skins._split_sheet(Image.new("RGB", (200, 200), "white").convert("RGBA"))

    def test_local_reference_colours_and_overrides(self):
        img = skins.frame_image(example("bob", "uniform", "bow", "#f2ae45"))
        app, details = skins.features("测试", "双马尾", img, overrides={
            "hair_style":"bob", "outfit_style":"uniform", "ornament":"bow"})
        self.assertEqual((app["hair_style"], app["outfit_style"], details["ornament"]), ("bob", "uniform", "bow"))
        r, g, b = bytes.fromhex(app["accessory_color"][1:])
        self.assertGreater(r, g)
        self.assertGreater(b, g)
        self.assertNotEqual(app["hair_color"], app["accessory_color"])

    def test_pick_generate_save_and_reload(self):
        fake = SheetAdapter()
        host = SimpleNamespace(t2i_manager=SimpleNamespace(t2i_adapter=fake))
        with directory() as data, patch("application.runtime.context.try_get_app_runtime", return_value=host):
            prepare(data)
            with runtime(data) as (plugin, call):
                actor = call("import_actor", host_character="清筝", use_llm=False, map_style="doll")["actor"]
                aid = actor["actor_id"]
                self.assertEqual(actor["appearance"]["custom_frames"]["w"], 24)
                gallery = call("skin_references", actor_id=aid)
                refs = gallery["items"]
                self.assertEqual([row["id"] for row in gallery["skills"]], list(sprite_skills.CATALOG))
                self.assertEqual(len(refs), 2)
                ref = dict(actor_id=aid, index=refs[1]["index"], revision=refs[1]["revision"])
                with self.assertRaisesRegex(AssertionError, "立绘已变化"):
                    call("generate_reference_skin", **dict(ref, mode="detail", index=8))
                local = job(call, **ref, mode="fast")
                self.assertEqual(len({str(a["custom_frames"]["down"]) for a in local["candidates"]}), 3)
                self.assertEqual(local["skills"], list(sprite_skills.CATALOG))
                plain = job(call, **ref, mode="fast", skills=[])
                self.assertFalse(plain["skills"])
                self.assertNotIn("left", plain["candidates"][0]["custom_frames"])
                self.assertFalse(fake.requests)
                requested = [sprite_skills.COSTUME, sprite_skills.TURN]
                with patch.object(skins, "features", side_effect=AssertionError), \
                        patch.object(skins, "fast", side_effect=AssertionError):
                    direct = job(call, **ref, mode="pixel", vision=True, overrides={"hair_style":"twin"})
                    self.assertFalse(direct["used_vision"] or direct["parts"] or direct["gear"] or fake.requests)
                    self.assertEqual(len(direct["candidates"]), 3)
                    detail = job(call, **ref, mode="detail", skills=requested)
                original = skins.read_image(data / "portrait1.png")
                self.assertEqual(fake.references[0].size, original.size)
                self.assertEqual(fake.references[0].tobytes(), original.tobytes())
                self.assertEqual(len(detail["candidates"]), 3)
                with self.assertRaisesRegex(AssertionError, "不属于"):
                    call("generate_reference_skin", **ref, mode="views", parent_job=detail["job_id"], selection=5)
                turn = job(call, **ref, mode="views", parent_job=detail["job_id"], selection=1, skills=[])
                self.assertEqual(turn["skills"], requested)
                self.assertIn(sprite_skills.guidance(requested), fake.requests[0][0])
                self.assertNotIn(sprite_skills.guidance([sprite_skills.PALETTE]), fake.requests[0][0])
                self.assertIn(sprite_skills.guidance(requested, turn=True), fake.requests[1][0])
                chosen = turn["candidates"][0]
                cf = chosen["custom_frames"]
                self.assertEqual((cf["w"], cf["h"]), (48, 64))
                self.assertEqual(normalize_custom_frames(cf), cf)
                self.assertNotEqual(cf["right"], cf["up"])
                self.assertNotEqual(cf["right"], cf["left"])
                self.assertEqual(skins.frame_image(cf).tobytes(),
                                 skins.frame_image(detail["candidates"][1]["custom_frames"]).tobytes())
                self.assertEqual(len(fake.requests), 2)
                direct_turn = job(call, **ref, mode="views", parent_job=direct["job_id"], selection=2)
                direct_front = direct["candidates"][2]["custom_frames"]
                direct_cf = direct_turn["candidates"][0]["custom_frames"]
                self.assertEqual((direct_cf["w"], direct_cf["h"]), (32, 48))
                self.assertEqual(skins.frame_image(direct_front).tobytes(), skins.frame_image(direct_cf).tobytes())
                self.assertEqual(normalize_custom_frames(direct_cf), direct_cf)
                self.assertTrue(all(d in direct_cf for d in ("up", "right", "left")))
                self.assertTrue(all(not Path(p).exists() for _, p in fake.requests))
                original = next(a for a in plugin._engine.list_actors() if a["actor_id"] == aid)
                self.assertEqual(original["appearance"], actor["appearance"])
                call("set_actor_appearance", actor_id=aid, appearance=chosen, map_style="doll")
            with runtime(data) as (plugin, call):
                reloaded = next(a for a in plugin._engine.list_actors() if a["actor_id"] == aid)
                self.assertEqual(reloaded["appearance"]["custom_frames"], cf)
                sibling = call("import_actor", host_character="清筝", actor_id="other", use_llm=False)["actor"]
                self.assertEqual(sibling["appearance"]["custom_frames"], cf)

    def test_chibi_studio_craft_details_and_profile_depth(self):
        art = portrait()
        cands, source = skins.chibi("礼奈", "金发齐肩，白色制服，蓝色领结和皮带金属扣，双层花边滚边", art)
        self.assertEqual(source, "local")
        cf = cands[0]["custom_frames"]
        self.assertEqual(normalize_custom_frames(cf), cf)
        # Studio jewel eyes on front/side, strict Back-View Zero-Eyes on up.
        self.assertTrue({"o", "e", "E", "w"}.issubset(set("".join(cf["down"]))))
        self.assertNotIn("e", "".join(cf["up"]))
        self.assertNotIn("o", "".join(cf["up"]))
        # Profile far-limb depth coding (darker far leg/sleeve) and neckwear/belt/trim cues.
        self.assertIn("Q", "".join(cf["right"]))
        self.assertIn("W", "".join(cf["right"]))
        self.assertIn("y", "".join(cf["down"]))
        # Bounded refine accepts new detail keys and clamps out-of-range values.
        base, detail = skins.features("礼奈", "", art)
        plan = sprite_design.local_plan(art, base, detail)
        refined = sprite_design.refine(plan, {"neckwear": 9, "belt": -2, "trim": 2, "blush": 0})
        self.assertEqual((refined["neckwear"], refined["belt"], refined["trim"], refined["blush"]), (2, 0, 2, 0))
        # Distinct fringe styles produce distinct bangs silhouettes offline.
        bangs_set = {
            tuple(sprite_design.local_plan(art, base, {**detail, "fringe": f})["bangs"])
            for f in ("straight", "parted", "swept")
        }
        self.assertEqual(len(bangs_set), 3)

    def test_unmatte_magenta_chroma_key_and_direct_pixel_core_sampling(self):
        art = fitted_portrait("#f2a6c4", "#283d63")
        # Carve an enclosed gap between the legs and place on #FF00FF chroma-key with a 1px pink fringe.
        draw = ImageDraw.Draw(art)
        draw.rectangle((68, 196, 75, 232), fill=(0, 0, 0, 0))
        mag = Image.new("RGBA", art.size, (255, 0, 255, 255))
        mag.paste(art, (0, 0), art)
        # Add a synthetic 1px magenta-blended fringe around the shoulders.
        mp = mag.load()
        mp[21, 90] = (195, 45, 190, 255)
        unmatted = skins._unmatte(mag)
        # Border, enclosed leg gap, and synthetic pink fringe must be transparent; pink hair survives.
        self.assertEqual(unmatted.getpixel((0, 0))[3], 0)
        self.assertEqual(unmatted.getpixel((71, 210))[3], 0)
        self.assertEqual(unmatted.getpixel((21, 90))[3], 0)
        self.assertEqual(unmatted.getpixel((70, 20))[3], 255)
        results = skins.sample_portrait(mag, {})
        self.assertEqual(len(results), 3)
        self.assertEqual(len({tuple(r["custom_frames"]["down"]) for r in results}), 3)
        for item in results:
            cf = item["custom_frames"]
            self.assertEqual((cf["w"], cf["h"]), (32, 48))
            self.assertEqual(normalize_custom_frames(cf), cf)
            # Zero leaked chroma-key magenta pixels in the extracted palette/pixels.
            for r, g, b, a in skins._pixels(skins.frame_image(cf)):
                if a:
                    self.assertFalse(r > 180 and b > 180 and g < 80)

    def test_off_axis_tall_prop_and_beret_do_not_hijack_head_or_skin(self):
        """A tall wooden staff on the left and a navy beret above blonde hair must stay separated."""
        art = Image.new("RGBA", (220, 220))
        draw = ImageDraw.Draw(art)
        # Tall brown wooden staff sticking high above the character on the far left (x=18..42, y=0..215)
        draw.rectangle((18, 0, 44, 48), fill="#7c6354")
        draw.rectangle((28, 48, 35, 215), fill="#6b5648")
        draw.rectangle((16, 60, 42, 130), fill="#a980d8")  # purple staff ribbon
        # Actual character centered at x=120: navy beret (y=42..60), blonde hair (y=58..105), fair face (y=64..86)
        draw.ellipse((98, 42, 142, 62), fill="#363c72")
        draw.rectangle((92, 58, 148, 102), fill="#efc692")
        draw.rectangle((106, 64, 134, 86), fill="#fcf3e3")
        draw.rectangle((111, 71, 116, 76), fill="#2d9e7a")
        draw.rectangle((124, 71, 129, 76), fill="#2d9e7a")
        # White coat torso & dark boots centered under head (x=96..144, y=90..210)
        draw.rectangle((94, 88, 146, 172), fill="#ece9e6")
        draw.rectangle((96, 160, 144, 172), fill="#7c2036")
        draw.rectangle((102, 173, 138, 215), fill="#2c293e")

        obs = sprite_skills.study(art)
        self.assertTrue(obs.get("cap_hat"))
        # Beret detected as hat_color (blue), hair as warm blonde (high R), skin as fair ivory (not staff brown).
        hr, hg, hb = bytes.fromhex(obs["hair_color"][1:])
        self.assertGreater(hr, 200)
        self.assertGreater(hr, hb + 35)
        sr, sg, sb = bytes.fromhex(obs["skin"][1:])
        self.assertGreater(sr, 230)
        br, bg, bb = bytes.fromhex(obs["hat_color"][1:])
        self.assertGreater(bb, br + 25)
        # Outfit is white coat, NOT purple staff ribbon.
        or_, og, ob = bytes.fromhex(obs["outfit_color"][1:])
        self.assertGreater(min(or_, og, ob), 190)

        cands, src = skins.chibi("术呆", "", art)
        self.assertEqual(src, "local")
        cf = cands[0]["custom_frames"]
        self.assertEqual(normalize_custom_frames(cf), cf)
        self.assertIn("0", "".join(cf["down"][:10]))  # beret rendered cleanly at top of crown

    def test_dress_skirt_headband_and_two_tone_hair_offline(self):
        """Flared dresses, two-piece skirts, headbands, and two-tone cel-shaded hair work offline."""
        # Two-piece top + flared brown skirt with orange/magenta cel-shaded long hair (must NOT trigger fake beret).
        art = Image.new("RGBA", (180, 260))
        draw = ImageDraw.Draw(art)
        # Orange crown + magenta underside hair flowing to waist
        draw.ellipse((62, 8, 118, 56), fill="#dc8943")
        draw.rectangle((56, 36, 72, 168), fill="#dc8943")
        draw.rectangle((108, 36, 124, 168), fill="#dc8943")
        draw.rectangle((60, 44, 68, 150), fill="#9a4262")
        draw.rectangle((112, 44, 120, 150), fill="#9a4262")
        # Fair face + blue eyes (no glasses)
        draw.rectangle((72, 34, 108, 62), fill="#feebe0")
        draw.rectangle((78, 42, 84, 48), fill="#4a58a8")
        draw.rectangle((96, 42, 102, 48), fill="#4a58a8")
        # Sky-blue top (y=64..150) + flared brown skirt (y=151..248)
        draw.rectangle((68, 64, 112, 150), fill="#6cb4e8")
        draw.polygon([(66, 151), (114, 151), (138, 248), (42, 248)], fill="#967460")
        obs = sprite_skills.study(art)
        self.assertFalse(obs.get("cap_hat"))
        self.assertFalse(obs.get("eyeglasses"))
        self.assertEqual(obs.get("hair_style"), "long")
        self.assertTrue(obs.get("skirt_color"))
        cands, _ = skins.chibi("西尔维", "", art)
        cf = cands[0]["custom_frames"]
        self.assertEqual(normalize_custom_frames(cf), cf)
        self.assertIn("p", "".join(cf["down"]))  # separate flared skirt rendered

    def test_bundled_skills_include_pixel_craft_rules(self):
        front_guide = sprite_skills.guidance([sprite_skills.PALETTE, sprite_skills.COSTUME], turn=False)
        turn_guide = sprite_skills.guidance([sprite_skills.TURN], turn=True)
        self.assertIn("face budget", front_guide.lower())
        self.assertIn("top-left key light", front_guide.lower())
        self.assertIn("zero-eyes", turn_guide.lower())
        self.assertIn("far-side", turn_guide.lower())

    def test_detail_chroma_key_adaptive_and_despill(self):
        # Pink/white character gets green chroma key; green character avoids green and switches to magenta.
        pink_art = portrait()
        self.assertEqual(skins._choose_chroma_key(pink_art)[0], "#00FF00")
        green_art = Image.new("RGBA", (120, 160), (0, 0, 0, 0))
        ImageDraw.Draw(green_art).rectangle((30, 10, 90, 150), fill="#18d830")
        self.assertEqual(skins._choose_chroma_key(green_art)[0], "#FF00FF")

        # Green chroma key removes border + interior hole + green fringe while preserving white clothes.
        art = fitted_portrait("#f2a6c4", "#f8f8fc")
        ImageDraw.Draw(art).rectangle((68, 196, 75, 232), fill=(0, 0, 0, 0))
        green_sheet = Image.new("RGBA", art.size, (0, 255, 0, 255))
        green_sheet.paste(art, (0, 0), art)
        gp = green_sheet.load()
        gp[21, 90] = (45, 210, 45, 255)  # 1px green fringe
        unmatted = skins._unmatte(green_sheet)
        self.assertEqual(unmatted.getpixel((0, 0))[3], 0)
        self.assertEqual(unmatted.getpixel((71, 210))[3], 0)
        self.assertEqual(unmatted.getpixel((21, 90))[3], 0)
        self.assertEqual(unmatted.getpixel((72, 120))[3], 255)  # white coat preserved!

    def test_detail_auto_fixes_swapped_turnaround_and_mirrored_front(self):
        # 1. Turnaround swap & duplicate auto-correction.
        cf = example("twin", "dress", "none", "#df94b6")
        front_img = skins.frame_image(cf).resize((48, 64), Image.Resampling.NEAREST)
        right_cf = {**cf, "down": cf["right"]}
        up_cf = {**cf, "down": cf["up"]}
        left_cf = {**cf, "down": [row[::-1] for row in cf["right"]]}
        right_img = skins.frame_image(right_cf).resize((48, 64), Image.Resampling.NEAREST)
        up_img = skins.frame_image(up_cf).resize((48, 64), Image.Resampling.NEAREST)
        left_img = skins.frame_image(left_cf).resize((48, 64), Image.Resampling.NEAREST)

        face = skins._front_face_info(front_img)
        self.assertGreater(skins._profile_facing_score(right_img, face), 0.15)
        self.assertLess(skins._profile_facing_score(left_img, face), -0.15)

        # Normal stays untouched.
        normal = skins._orient_turnaround_views([right_img, up_img, left_img], front_img)
        self.assertEqual(normal[0].tobytes(), right_img.tobytes())
        self.assertEqual(normal[2].tobytes(), left_img.tobytes())

        # Swapped [left, up, right] is automatically swapped back to [right, up, left].
        fixed = skins._orient_turnaround_views([left_img, up_img, right_img], front_img)
        self.assertEqual(fixed[0].tobytes(), right_img.tobytes())
        self.assertEqual(fixed[2].tobytes(), left_img.tobytes())

        # Duplicated [left, up, left] mirrors slot 0 so right faces right.
        dup = skins._orient_turnaround_views([left_img, up_img, left_img], front_img)
        self.assertGreater(skins._profile_facing_score(dup[0], face), 0.15)
        self.assertLess(skins._profile_facing_score(dup[2], face), -0.15)

        # 2. Mirrored front auto-correction on asymmetric portrait.
        asym = fitted_portrait("#faf7ff", "#191935")
        ImageDraw.Draw(asym).rectangle((0, 20, 42, 180), fill="#c97a28")  # large asymmetric prop on viewer's left
        cand_ok = Image.new("RGBA", (48, 64))
        resized = asym.resize((38, 64), Image.Resampling.BILINEAR)
        cand_ok.paste(resized, (5, 0), resized)
        cand_mir = skins._mirror_centered(cand_ok)
        fixed_front = skins._fix_front_orientation(asym, [cand_ok, cand_mir])
        self.assertEqual(fixed_front[0].tobytes(), cand_ok.tobytes())
        self.assertNotEqual(fixed_front[1].tobytes(), cand_mir.tobytes())


if __name__ == "__main__":
    unittest.main()
