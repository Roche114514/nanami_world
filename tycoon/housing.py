"""Town housing, local friendships and recruitment from managed characters."""
from hashlib import sha256
from uuid import uuid4

from . import district, profiles, rooms
from .interiors import furnish
from .state import Rejected, integer

START_WALLET = 100
LOCAL = ("白露", "青叶", "柚子", "春川")
SETTLERS = ("小葵", "南星", "冬青", "阿远", "和叶", "六月", "静海", "明里")


def resident(lamp, wish, quote, skills, *, source="local", talent=""):
    return dict(plaza=lamp, wish=wish, quote=quote, skills=skills, source=source,
                talent=talent, wage=4 if talent else 3, energy=85, activity="准备出门",
                friends={}, task={}, needs={"cafe": 50, "arcade": 50}, last_visit={})


def occupied(engine, rid, lot):
    x, y = lot["ext_x"], lot["ext_y"]
    return any(a["space_id"] == rid and x <= a["x"] < x+lot.get("ext_w", 5)
               and y <= a["y"] < y+lot.get("ext_h", 4) for a in engine._world["actors"].values())


def install(engine, rid, state):
    """One shared entrance and four two-bed dorm zones with a public central aisle."""
    sid = rid + "_home"
    lot = state.get("sites", {}).get("home", dict(ext_x=9, ext_y=2))
    if occupied(engine, rid, lot):
        raise Rejected("公寓地块上有人，请先离开施工区域。")
    if state.get("development", {}).get("start") == "wilderness":
        state["beds"] = {}
        cabin(engine, rid, state, lot, 0)
        return
    if state.get("district_version"):
        state["beds"] = {}
        rooms.build(engine, rid, state, "home", sid, "晨光公寓", lot)
        assign_founders(engine, rid, state)
        return
    engine._town_build_parent = rid
    try:
        engine.create_building_subworld(rid, name="晨光公寓", role="home", **lot,
                                        interior_space_id=sid, building_id=sid, roof_color="#558571",
                                        interior_width=15, interior_height=12)
    finally:
        engine._town_build_parent = None
    beds = state["beds"] = {}
    for index, (x, y) in enumerate(((1, 1), (9, 1), (1, 6), (9, 6)), 1):
        zone = f"room{index}"
        engine.upsert_space_zone(sid, dict(zone_id=zone, name=f"10{index} 室", x=x, y=y,
                                           w=5, h=4, zone_usage="dorm"))
        for i, dx in enumerate((0, 3)):
            bed = engine.place_from_blueprint("default_bed", sid, x+dx, y+1)
            beds[bed["entity_id"]] = dict(zone=zone, name=f"10{index} 室 · {'AB'[i]}床")
    if "development" in state:
        furnish(engine, sid, "home")
    assign_founders(engine, rid, state)


def assign_founders(engine, rid, state):
    beds = state["beds"]
    if len(state["residents"]) > len(beds):
        raise Rejected("公寓床位不足。")
    # All founding residents have a private room until the mayor chooses to share.
    for aid, eid in zip(state["residents"], list(beds)[::2] + list(beds)[1::2]):
        move_in(engine, rid, state, aid, eid)
    state["awaiting_homes"] = False


def cabin(engine, rid, state, lot, number):
    sid = rid + ("_hut" + str(number) if number else "_home")
    name = f"林间木屋 {number}" if number else "拓荒营地"
    zone = "hut" + str(number)
    if state.get("district_version"):
        rooms.build(engine, rid, state, "hut" if number else "camp", sid, name, lot, number)
        state["awaiting_homes"] = False
        return sid
    engine._town_build_parent = rid
    try:
        engine.create_building_subworld(rid, name=name, role="home", **lot, building_id=sid,
                                        interior_space_id=sid, bed_count=2, interior_floor_tile="tatami")
    finally:
        engine._town_build_parent = None
    engine.upsert_space_zone(sid, dict(zone_id=zone, name=name, x=1, y=1, w=10, h=4, zone_usage="dorm"))
    for i,x in enumerate((2,8)):
        bed = engine.place_from_blueprint("default_bed", sid, x, 2)
        if number or i:
            state["beds"][bed["entity_id"]] = dict(space=sid, zone=zone, name=f"{name} · {'AB'[i]}床")
    furnish(engine, sid, "hut" if number else "camp")
    state["awaiting_homes"] = False
    return sid


def move_in(engine, rid, state, aid, eid):
    if not isinstance(eid, str) or eid not in state["beds"]:
        raise Rejected("请选择本镇住房的床位。")
    if not isinstance(aid, str) or aid not in state["residents"]:
        raise Rejected("请选择本镇居民。")
    if any(r.get("bed") == eid for r in state["residents"].values()):
        raise Rejected("床位已经有人入住。", "reserved")
    bed = state["beds"][eid]
    actor = engine._world["actors"][aid]
    engine._set_actor_home_locked(actor, rid, bed.get("space", rid+"_home"), bed["zone"], eid)
    state["residents"][aid]["bed"] = eid


def room(state, aid, eid):
    r = state["residents"].get(aid, {})
    zone = state["beds"][eid]["zone"]
    mate = next((a for a, other in state["residents"].items() if a != aid and
                 state["beds"][other["bed"]]["zone"] == zone), "")
    score = r.get("friends", {}).get(mate, 0)
    label, quality = (("独住", 80) if not mate else ("好友", 95) if score >= 4 else
                      ("相识", 80) if score >= 1 else ("陌生", 60))
    furnished = eid in state.get("village", {}).get("homes", {})
    return dict(mate=mate, relation=label, quality=min(100, quality + 12*int(furnished)), furnished=furnished)


def available_beds(state, aid=""):
    used = {r["bed"] for r in state["residents"].values()}
    current = state["beds"][state["residents"][aid]["bed"]]["zone"] if aid else ""
    return {eid: dict(**bed, **room(state, aid, eid)) for eid, bed in state["beds"].items()
            if eid not in used and bed["zone"] != current}


def candidates(engine, state):
    actors = engine._world["actors"]
    used = {actors[a]["host_character"] for a in state["residents"]}
    linked = {r.get("source_actor_id") for r in state["residents"].values()}
    rows = {}
    managed = [(a["name"], a["actor_id"]) for a in actors.values()
               if not (a["is_player"] or a["is_native_npc"] or a.get("ephemeral_realm_id"))
               and a["actor_status"] == "active" and a["actor_id"] not in linked
               and a["host_character"] not in used]
    names = used | {name for name, _ in managed}
    packs = {row["name"]: row for row in engine.list_host_characters()} if managed else {}
    pool = LOCAL + SETTLERS if "development" in state else LOCAL
    if state.get("village"):
        pool = ("阿禾",) + pool
        names.update(actors[a]["name"] for a in state["residents"])
    for name, source_id in managed + [(n, "") for n in pool if n not in names][:4]:
        host = bool(source_id)
        digest = sha256(name.encode("utf-8")).hexdigest()
        if host:
            original = actors[source_id]
            pack = packs.get(original.get("host_character") or name, {})
            brief = original.get("persona_brief") or pack.get("brief", "")
            fallback = ("farm","build","kitchen","stage","trade")[int(digest[:4],16)%5] if state.get("village") else "cafe"
            profile = profiles.infer(brief, pack.get("setting", ""), fallback=fallback)
            best = profile["job"] if profile["job"] in ("cafe","arcade") else "cafe"
            talent = profiles.JOBS[profile["job"]][1]
            skills = profiles.pack_skills(profile["job"])
        else:
            best = "cafe" if int(digest[0], 16) % 2 else "arcade"
            talent = ""
            skills = {key: 3 if key == best else 2 for key in ("cafe", "arcade")}
            job = ("farm","build","kitchen","stage","trade",best)[int(digest[1],16)%6] if "development" in state else best
            profile = profiles.infer(fallback=job)
            profile.update(origin="本地居民",trait=profiles.TRAITS[int(digest[2],16)%len(profiles.TRAITS)])
            if name == "阿禾":
                profile = dict(profiles.infer(fallback="farm"), origin="本地居民", routine="早起",
                               hobby="园艺", trait="开朗", dream="亲手收一茬金灿灿的麦子")
        cid = "actor-" + source_id if host else "npc-" + digest[:20]
        rows[cid] = dict(name=name, source_actor_id=source_id, source="pack" if host else "local", talent=talent,
                         skills=skills, wage=4 if host else 3, wish=best, profile=profile)
    return rows


def recruit(town, args, key):
    from .council import record
    state, engine = town.s, town.engine
    cid = args.get("candidate")
    row = candidates(engine, state).get(cid) if isinstance(cid, str) else None
    if not row:
        raise Rejected("候选人已入镇或角色管理名单已变更，请刷新招募中心。")
    independent = key == "auto" and bool(state.get("village"))
    if not independent and not (town.dev and town.dev.job_allowed(key)) and (key not in town.facilities or town.facilities[key]["worker"]):
        raise Rejected("请先提供一个空缺岗位。")
    if state["accounts"]["treasury"] < row["wage"] * 6:
        raise Rejected("镇库不足以承担一个班次的工资。", "insufficient_funds")
    eid = args.get("bed")
    if not isinstance(eid, str) or eid not in available_beds(state):
        raise Rejected("招募前必须分配一个空床位。", "reserved")
    aid = town.rid + "_" + uuid4().hex[:10]
    name = row["name"]
    # Keep the managed profile in its original world. The local body has its own
    # room, wallet and schedule, and never becomes another managed character.
    profile = engine._world["actors"].get(row["source_actor_id"], {})
    sp = engine._world["spaces"][town.rid]
    engine.import_actor(actor_id=aid, name=name, host_character=profile.get("host_character", ""),
                        persona_brief=profile.get("persona_brief", ""), sprite=profile.get("sprite"),
                        appearance=profile.get("appearance"), map_style=profile.get("map_style", ""),
                        space_id=town.rid, x=sp["width"]//2, y=sp["height"]//2,
                        is_native_npc=True, native_realm_id=town.rid)
    wish = row["wish"]
    quote = "我想"+row["profile"]["dream"]+"。"
    if town.dev:
        lamp_sites = district.LAMPS if state.get("district_version") else ((25,26),(38,26))
        lamps = sorted((e["x"],e["entity_id"]) for e in engine._world["entities"].values()
                       if e["space_id"] == town.rid and (e["x"],e["y"]) in lamp_sites
                       and e["blueprint_id"] == "default_street_lamp")
        lamp = lamps[len(town.people)%len(lamps)][1] if lamps else state["development"]["lamp"]
    else:
        lamp = next(iter(town.people.values()))["plaza"]
    town.people[aid] = resident(lamp, wish, quote, row["skills"], source=row["source"], talent=row["talent"])
    town.people[aid]["profile"] = row["profile"]
    if profile:
        town.people[aid]["source_actor_id"] = profile["actor_id"]
    state["accounts"]["actor/" + aid] = 0
    if state.get("village"):
        from .economy import transfer
        transfer(state, "external/savings", "actor/"+aid, START_WALLET, "savings", aid, business_id="home")
        state["town_opening"] += START_WALLET
    move_in(engine, town.rid, state, aid, eid)
    bed = state["beds"][eid]
    camp = state.get("rooms", {}).get(bed.get("space"), {}).get("kind") == "camp"
    welcome = name+"把行李放进了帐篷。" if camp else name+"搬进了"+bed["name"]
    record(state, "welcome", welcome, key=key, actor=aid, milestone="welcome")
    if profiles.speaks_for_shop(town.people[aid]):
        town.petitions[wish]["voices"][aid] = quote
    if independent:
        town.people[aid]["activity"] = "刚搬进新家"
    elif key in town.facilities:
        town.post(key, aid)
    else:
        town.dev.assign(aid, key)
        if state.get("village"):
            from .community import pin
            pin(town, aid)


def validate_housing(world, rid, state):
    if state["awaiting_homes"]:
        if state["clock"]["speed"] or state["beds"]:
            raise ValueError("待安置小镇状态无效")
        return
    beds = state["beds"]
    for eid, bed in beds.items():
        sid = bed.get("space", rid+"_home")
        if world["spaces"][sid]["parent_space_id"] != rid:
            raise ValueError("住所不在本镇")
        zones = {z["zone_id"] for z in world["spaces"][sid]["zones"]}
        entity = world["entities"][eid]
        if (entity["space_id"] != sid or "restable" not in entity["traits"]
                or bed["zone"] not in zones or not isinstance(bed["name"], str)):
            raise ValueError("公寓床位无效")
    used = set()
    for aid, r in state["residents"].items():
        actor = world["actors"][aid]
        eid = r["bed"]
        if (eid in used or actor["home_beds"].get(rid) != eid or actor["home_spaces"].get(rid) != beds[eid].get("space", rid+"_home")
                or actor["home_zones"].get(rid) != beds[eid]["zone"]):
            raise ValueError("入住信息与床位不符")
        used.add(eid)
        integer(r["energy"], 0, 100)
        integer(r["wage"], 1, 10)
        if "profile" in r:
            profiles.validate(r["profile"], state["clock"]["last_closed_day"]+1)
        if "voice_override" in r:
            from . import voice
            voice.validate(r["voice_override"])
        for other, score in r["friends"].items():
            if other == aid or state["residents"][other]["friends"].get(aid) != integer(score, 0, 10):
                raise ValueError("邻里关系无效")
        for key in ("cafe", "arcade"):
            integer(r["needs"][key], 0, 100)
