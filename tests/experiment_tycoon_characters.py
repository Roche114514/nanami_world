"""Explicit, read-only host-pack playback. No real-world saves, logs of dialogue, or network."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import json
import os
import shutil
import sqlite3
import sys
import time
from unittest.mock import patch

from _shinsekai import PROJECT, WORLD_CODE
from plugins.nanami_world.engine import _load_host_characters_from_sqlite
from plugins.nanami_world.plugin import NanamiWorldPlugin
from plugins.nanami_world.tycoon.state import validate
from sdk.register import PluginCapabilityRegistry


@contextmanager
def runtime(data):
    plugin, registry = NanamiWorldPlugin(), PluginCapabilityRegistry()
    registry.set_settings_ui_plugin_context(plugin.plugin_id, plugin.plugin_version)
    plugin.initialize(registry, WORLD_CODE, SimpleNamespace(project_data_dir=data))
    try:
        actions = {a.id: a.run for p in registry.frontend_config_contributions
                   if p.page_id == "world_canvas" for a in p.actions}

        def invoke(action, /, *, allow_stale=False, **values):
            res = actions[action](values)
            assert res.get("ok") or allow_stale and res.get("code")=="stale_revision", (
                action, values.get("operation"), res.get("error"), res.get("code"))
            return res

        yield plugin, invoke
    finally:
        plugin.shutdown()


@contextmanager
def directory():
    cwd = Path.cwd()
    with TemporaryDirectory(prefix="town_roles_") as folder:
        os.chdir(folder)
        try:
            data = Path(folder) / "data"
            data.mkdir()
            yield data
        finally:
            os.chdir(cwd)


def sample(installation):
    if installation:
        return _load_host_characters_from_sqlite(PROJECT / "data" / "shinsekai.db")[:4]
    return [dict(name="清筝", brief="擅长料理，常给邻居做热饭。", setting="慢热，喜欢和人一起做饭。",
                 pack_sprites=[dict(path=str(WORLD_CODE / "logo.png"))], emotion_tags="立绘 1：微笑"),
            dict(name="初南", brief="喜欢游戏，是位街机爱好者。", setting="开朗，爱熬夜。",
                 pack_sprites=[dict(path=str(WORLD_CODE / "logo.png"))], emotion_tags="")]


def fixture(data, rows, installation):
    # Restrict copies to local sprite assets and public character fields.
    db = sqlite3.connect(str(data / "shinsekai.db"))
    try:
        db.execute("CREATE TABLE characters(id TEXT PRIMARY KEY, name TEXT, sprite_prefix TEXT,"
                   "is_builtin INTEGER, pinned INTEGER, sort_order INTEGER, payload_json TEXT, updated_at REAL)")
        for i, row in enumerate(rows):
            prefix = "Demo"+str(i)
            sprites = []
            for s in row["pack_sprites"]:
                path = Path(s["path"].replace(chr(92), "/"))
                for base in (PROJECT, PROJECT / "data"):
                    p = (base/path).resolve()
                    if installation and not p.is_relative_to((PROJECT/"data").resolve()):
                        continue
                    if p.is_file() and p.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg"):
                        dest = data / "sprite" / prefix / (str(len(sprites))+p.suffix)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(p, dest)
                        sprites.append(dict(path=str(dest.relative_to(data.parent))))
                        break
                if len(sprites) >= 2:
                    break
            assert sprites, i
            role = dict(name=row["name"], character_brief=row["brief"], character_setting=row["setting"],
                        emotion_tags=row["emotion_tags"], sprites=sprites)
            db.execute("INSERT INTO characters VALUES (?,?,?,0,0,1,?,1.0)",
                       (str(i), row["name"], prefix, json.dumps(role, ensure_ascii=False)))
        db.commit()
    finally:
        db.close()


def run(installation=False):
    rows = sample(installation)
    assert rows, "No usable host character pack"
    with directory() as data:
        fixture(data, rows, installation)
        with runtime(data) as (plugin, call):
            source = []
            for row in rows:
                actor = call("import_actor", name=row["name"], host_character=row["name"],
                             space_id="room_default", use_llm=False, use_web=False,
                             map_style="portrait", sprite_mode="host_pack")["actor"]
                source.append(actor["actor_id"])
                assert actor["sprite"]["mode"] == "host_pack"
            first = call("tycoon_create", mode="town", start="wilderness", living=True, seed=43,
                         companion="actor-"+source[0])["tycoon"]
            friend = first["village"]["friend"]
            assert first["residents"][friend]["source_actor_id"] == source[0]
            assert call("get_actor_expressions",actor_id=friend)["gallery"]
            rid = first["realm_id"]
            snap = call("get_world_snapshot", space_id=rid)["snapshot"]
            actor = next(a for a in snap["actors"] if a["actor_id"] == friend)
            assert actor["active_sprite"]["data_url"] and actor["art_rev"]
            hint = dict(realm_id=rid, layout=snap["street_view"]["layout"], street_only=True,
                        street=True, actor_art={friend: actor["art_rev"]})
            frame = call("get_world_snapshot", space_id=rid, town_cache=hint)["town_frame"]
            ref = next(a for a in frame["actors"] if a["actor_id"] == friend)
            assert ref["art_ref"] == actor["art_rev"] and "active_sprite" not in ref
            hint["actor_art"][friend] = "stale"
            frame = call("get_world_snapshot", space_id=rid, town_cache=hint)["town_frame"]
            full = next(a for a in frame["actors"] if a["actor_id"] == friend)
            assert full["active_sprite"] == actor["active_sprite"]
            call("tycoon_town",operation="camp",realm_id=first["realm_id"], choice="sow",
                 expected_revision=first["revision"],command_id="first-camp")
            result=call("tycoon_dialogue", realm_id=first["realm_id"],resident=friend,text="还记得那天吗？")
            assert not result["used_llm"] and "留种" in result["reply"]
            if not installation:
                call("tycoon_town",operation="policy",realm_id=rid,rule="dialogue_model",enabled=True,
                     expected_revision=plugin._engine.tycoon_status(rid)["revision"],command_id="dialogue-on")
                with patch("plugins.nanami_world.text_compiler._ask_llm_json",return_value=dict(reply="当然记得。")) as model:
                    answer=call("tycoon_dialogue",realm_id=rid,resident=friend,model=True,text="一起做饭吗？")
                    for _ in range(100):
                        if "ticket" not in answer:
                            break
                        time.sleep(.02)
                        answer=call("tycoon_dialogue",realm_id=rid,resident=friend,ticket=answer["ticket"])
                    assert answer.get("used_llm")
                    body=json.loads(model.call_args.args[1])
                    assert "慢热" in body["character"] and "喜欢游戏" not in body["character"]
                    assert body["memories"] and body["question"]=="一起做饭吗？"
            info = call("tycoon_create", mode="town", start="settlement", seed=42)["tycoon"]
            rid = info["realm_id"]
            recruited = []

            def send(op, key="", **kw):
                nonlocal info
                rev = info["revision"]
                info = call("tycoon_town", facility=key, operation=op, realm_id=rid,
                            expected_revision=rev, command_id="roles-"+str(rev), **kw)["tycoon"]

            send("construct", "kitchen")
            for i, original in enumerate(source):
                roster = call("tycoon_roster", realm_id=rid)
                candidate = "actor-"+original
                skill = roster["candidates"][candidate]["profile"]
                if not installation:
                    assert skill["job"] == ("kitchen", "arcade")[i]
                send("recruit", "build", candidate=candidate, bed=next(iter(roster["beds"])))
                recruited.append(next(k for k, r in info["residents"].items() if r.get("source_actor_id")==original))
            send("advance")
            assert "kitchen" in info["development"]["built"]
            send("duties", "kitchen", resident=recruited[0])
            send("next_day")
            validate(plugin._engine._world)
        with runtime(data) as (plugin, call):
            e = plugin._engine
            living = call("tycoon_status",realm_id=first["realm_id"])["tycoon"]
            assert living["village"]["memories"][friend] and living["village"]["camp"]["choice"] == "sow"
            info = call("tycoon_status", realm_id=rid)["tycoon"]
            roster = call("tycoon_roster", realm_id=rid)
            for i, aid in enumerate(recruited):
                ent, original = e._world["actors"][aid], e._world["actors"][source[i]]
                r = info["residents"][aid]
                assert r["wallet"] > 0 and r["address"] and r["profile"]["dream"]
                assert ent["host_character"] == rows[i]["name"] and ent["map_style"] == "portrait"
                assert ent["sprite"]["mode"] == "host_pack" and ent["sprite"]["pack_sprites"]
                assert ent["persona_brief"] == original["persona_brief"]
                assert original["space_id"] == "room_default" and "actor-"+source[i] not in roster["candidates"]
                assert call("get_actor_expressions", actor_id=aid)["gallery"]
                results = [call("chat_in_world", actor_id=aid, space_id=ent["space_id"], text=q)["chat_result"]
                           for q in ("你最拿手的菜是什么？","昨天建好了什么？","你有什么心愿？")]
                assert len({a["reply"] for a in results}) == 3 and all(not a["used_llm"] for a in results)
                assert "食堂" in results[1]["reply"]
            validate(e._world)
    print("真实角色库选样" if installation else "合成角色库", len(rows), "个角色通过导入、立绘、入住、施工、工资、重载、对话和隔离检查")


if __name__ == "__main__":
    run("--installed" in sys.argv)
