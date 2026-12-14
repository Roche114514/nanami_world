"""Engine-owned commits, session clock and query boundary for café realms."""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import threading
import time

from . import plugin_logger
from .tycoon import landscape, roaming
from .tycoon.clock import Clock
from .tycoon.town import Town, create_town
from .tycoon.economy import account_day
from .tycoon.simulation import Cafe
from .tycoon.state import Rejected, integer, validate
from .tycoon_site import Site, build_site

log = plugin_logger(__name__)


def copy_with_terrain(payload, spaces, *, memo=None):
    """Copy the normalized cell maps in bulk, retaining transaction isolation.

    These maps contain only string keys and immutable string/int values. On a
    large street a generic deepcopy visits tens of thousands of scalars per
    tick. All nested records (buildings, furniture, accounts, etc.) still go
    through the normal deep copy.
    """
    if memo is None:
        memo = {}
    for space in spaces:
        for key in ("tiles", "elevations", "stairs", "cliff_styles", "stair_styles"):
            grid = space.get(key)
            if grid:
                memo[id(grid)] = grid.copy()
    return deepcopy(payload, memo)


def copy_for_simulation(world, rid):
    """Copy writable town records under the world lock, not inactive realms.

    A simulation minute only advances local actors, buildings, accounts and
    inventory. Top-level maps are still separate: spawning visitors and adding
    rooms must roll back on failed saves. Edits and imports use a full commit.
    """
    active = {rid}
    for _ in range(8):
        children = {sid for sid, space in world["spaces"].items()
                    if sid not in active and space.get("parent_space_id") in active}
        if not children:
            break
        active.update(children)
    memo = {}
    for key in ("spaces", "tycoon_by_realm"):
        memo.update((id(row), row) for sid, row in world[key].items() if sid not in active)
    for key in ("entities", "actors"):
        for row in world[key].values():
            if row["space_id"] not in active:
                memo[id(row)] = row
            elif key == "entities" and row.get("sprite"):
                # Runtime simulation can change switches, stock and location,
                # but never edits a sprite definition in place.
                memo[id(row["sprite"])] = row["sprite"]
    pool = world["ephemeral_blueprints"]
    memo[id(pool)] = pool.copy()
    return copy_with_terrain(world, (world["spaces"][key] for key in active), memo=memo)


class TycoonEngine:
    def _init_tycoon(self):
        self._tycoon_clocks = {}
        self._town_voices = None
        self._town_build_parent = None
        self._town_walk_index = None
        self._tycoon_thread = None
        self._tycoon_stop = threading.Event()
        self._read_only_error = ""

    @contextmanager
    def _town_routes_locked(self, sim):
        """Index footprints only for the duration of a batch of simulated minutes.

        Town steps can open doors, move people and complete new construction,
        but never rearrange furniture. Keep live references, not passability
        results. Direct editing commands never share this index.
        """
        previous = self._town_walk_index
        self._town_walk_index = {} if isinstance(sim, Town) else None
        try:
            yield
        finally:
            self._town_walk_index = previous

    def _walk_entities_locked(self, sid, *, cell=None, doors=False):
        entities = self._world["entities"]
        cache = self._town_walk_index
        if cache is None:
            return entities.values()
        # Completing a building inserts its portals and furnishings mid-step.
        if cache.get("count") != len(entities):
            cache.clear()
            cache["count"] = len(entities)
            cache["spaces"] = {}
        spaces = cache["spaces"]
        if sid not in spaces:
            rows, portals, grid = [], [], {}
            for ent in entities.values():
                if ent["space_id"] != sid:
                    continue
                rows.append(ent)
                if ent["traits"].get("portal"):
                    portals.append(ent)
                if ent["z"] == 0:
                    for xy in self._entity_cells(ent):
                        grid.setdefault(xy, []).append(ent)
            spaces[sid] = rows, portals, grid
        rows, portals, grid = spaces[sid]
        if cell is not None:
            return grid.get(cell, ())
        return portals if doors else rows

    def _mayor_blocks_locked(self, sid, mover):
        if not mover:
            return ()
        if not self._world["actors"].get(mover,{}).get("is_player"):
            # Workers also have to walk around rocks, tree trunks and sheds.
            # Only a street can own these objects. Interior navigation keeps
            # its existing furniture/access rules.
            state = self._world.get("tycoon_by_realm",{}).get(sid)
            if not state or not state.get("outdoors"):
                return ()
            index = self._town_walk_index
            if index is None:
                return landscape.work_blocks(state["outdoors"])
            if "outdoors" not in index:
                index["outdoors"] = landscape.work_blocks(state["outdoors"])
            return index["outdoors"]
        state = self._tycoon_locked(sid)
        if not state or not state.get("village"):
            return ()
        rid = self._realm_space_id_locked(sid)
        return roaming.blocks(self._world,state,rid,sid)

    def _unstick_mayor_locked(self, aid):
        # v0.8.10 saves could have a standing mayor inside a mattress, lamp,
        # building site, etc. Recover the nearest free cell in the same room.
        actor = self._world["actors"].get(aid)
        if not actor or not actor.get("is_player"):
            return
        sid = actor["space_id"]
        if (actor["x"],actor["y"]) not in self._mayor_blocks_locked(sid,aid):
            return
        x,y = self._find_open_floor_cell_locked(self._world["spaces"][sid],
                    preferred_x=actor["x"],preferred_y=actor["y"],ignore_actor_id=aid)
        self._clear_actor_rest_locked(actor)
        actor.update(x=x,y=y)
        self._record_teleport_locked(actor)

    def _tycoon_locked(self, sid):
        states = self._world.get("tycoon_by_realm")
        return states.get(self._realm_space_id_locked(sid)) if states else None

    def _local_minutes_locked(self, sid):
        s = self._tycoon_locked(sid)
        return s["clock"]["minute"] if s else self._world["simulation_minutes"]

    def is_tycoon(self, sid):
        with self._lock:
            return bool(self._tycoon_locked(sid or self._world["active_space_id"]))

    def is_tycoon_actor(self, aid):
        with self._lock:
            actor = self._world["actors"].get(aid)
            return bool(actor and self._tycoon_locked(actor["space_id"]))

    def _simulation_locked(self, rid):
        s = self._world["tycoon_by_realm"].get(rid)
        if not s:
            raise Rejected("经营世界不存在。")
        return Town(s, self, rid) if s.get("mode") == "town" else Cafe(s, Site(self, rid))

    @contextmanager
    def _tycoon_commit_locked(self, *, ticking=""):
        if self._read_only_error:
            raise Rejected(self._read_only_error)
        if self._defer_save_depth or self._build_events is not None:
            raise Rejected("世界正在保存，请稍后重试。", "reserved")
        previous = self._world
        self._world = (copy_for_simulation(previous, ticking) if ticking
                       else copy_with_terrain(previous, previous["spaces"].values()))
        self._build_events = []
        self._defer_save_depth = 1
        try:
            yield
            self._defer_save_depth = 0
            self._save_world_locked()
        except BaseException:
            self._world = previous
            raise
        else:
            for event in self._build_events:
                self._write_event_locked(event)
        finally:
            self._build_events = None
            self._defer_save_depth = 0
            self._save_pending = False

    def create_tycoon(self, name, difficulty="standard", seed=42, mode="cafe", *, start=None, companion="",
                      living=False, story=True):
        with self._lock, self._tycoon_commit_locked():
            if mode not in ("town", "cafe"):
                raise Rejected("未知经营模式。")
            rid = (create_town(self, name, difficulty, seed, start, companion, living=living, story=story) if mode == "town"
                   else build_site(self, name, difficulty, seed))
            validate(self._world)
            return self._simulation_locked(rid).summary()

    def tycoon_status(self, rid):
        with self._lock:
            status = self._simulation_locked(rid).summary()
            timer = self._tycoon_clocks.get(rid)
            if timer and timer.reading:
                status["clock"]["reading"] = True
            return status

    def tycoon_roster(self, rid):
        from .tycoon.housing import available_beds, candidates
        with self._lock:
            sim = self._simulation_locked(rid)
            if not isinstance(sim, Town) or sim.s["awaiting_homes"] or (self.get_external_overlay(rid) or {}).get("view_only"):
                raise Rejected("当前无法管理居民。")
            return dict(candidates=candidates(self, sim.s), beds=available_beds(sim.s),
                        moves={aid: available_beds(sim.s, aid) for aid in sim.people})

    def tycoon_report(self, rid, day, offset=0):
        with self._lock:
            s = self._simulation_locked(rid).s
            integer(day, 1, account_day(s))
            integer(offset)
            rows = [row for row in s["ledger"] if row["day"] == day]
            orders = [o for o in s["orders"].values() if o["day"] == day] if s.get("mode") == "town" else []
            return deepcopy(dict(report=s["daily_reports"].get(str(day)), orders=orders, total=len(rows),
                                 entries=rows[offset:offset + 50]))

    def tycoon_command(self, args):
        rid = args.get("realm_id")
        if not isinstance(rid, str):
            raise Rejected("请选择经营世界。")
        cid = args.get("command_id")
        if not isinstance(cid, str) or not cid.strip() or len(cid) > 96:
            raise Rejected("缺少有效命令编号。")
        expected = integer(args.get("expected_revision"))
        digest = hashlib.sha256(json.dumps(args, sort_keys=True, allow_nan=False).encode()).hexdigest()
        with self._lock:
            s = self._simulation_locked(rid).s
            old = s["command_receipts"].get(cid)
            if old:
                if old["digest"] != digest:
                    raise Rejected("同一命令编号不能用于不同参数。")
                return deepcopy(old)
            if (self.get_external_overlay(rid) or {}).get("view_only"):
                raise Rejected("当前处于只读观察模式。")
            self._pump_tycoon_locked(rid, time.monotonic())
            if expected != self._world["tycoon_by_realm"][rid]["revision"]:
                raise Rejected("经营状态有变，已刷新，请确认后再操作。", "stale_revision")
            with self._tycoon_commit_locked():
                sim = self._simulation_locked(rid)
                if args["operation"] in ("advance", "next_day", "rest_here"):
                    with self._town_routes_locked(sim):
                        sim.command(args)
                else:
                    sim.command(args)
                s = sim.s
                if s.get("village") and args["operation"] in (
                        "village","construct","renovate","park","move_lot","pave","answer"):
                    self._unstick_mayor_locked(sim.dev.player)
                s["revision"] += 1
                receipt = dict(day=account_day(s), digest=digest, revision=s["revision"], minute=sim.minute,
                               operation=args["operation"], command_id=cid)
                s["command_receipts"][cid] = receipt
                self._append_event_locked("tycoon_command", space_id=rid, payload=receipt)
            return deepcopy(receipt)

    def _advance_tycoon_locked(self, rid, minutes):
        """Called with the engine lock. A simulation step never depends on real speed."""
        with self._tycoon_commit_locked(ticking=rid):
            sim = self._simulation_locked(rid)
            s = sim.s
            def business_state():
                # An unstaffed round can create a petition without a ledger entry.
                missed = sum(b["missed"] for b in s["businesses"].values()) if isinstance(sim, Town) else 0
                return s["sequence"], len(s["orders"]), len(s["visitors"]), len(s["jobs"]), account_day(s), missed, s.get("development", {}).get("changes")

            before = business_state()
            if minutes < 1:
                raise ValueError("经营推进分钟数必须为正数")
            with self._town_routes_locked(sim):
                for i in range(minutes):
                    old_speed = sim.clock["speed"]
                    sim.step()
                    if old_speed != sim.clock["speed"]:
                        break
            if before != business_state():
                s["revision"] += 1
            return i + 1

    def _pump_tycoon_locked(self, rid, now):
        timer = self._tycoon_clocks.get(rid)
        if not timer:
            return
        speed = self._world["tycoon_by_realm"][rid]["clock"]["speed"]
        steps = timer.due(now, speed)
        if steps:
            done = self._advance_tycoon_locked(rid, steps)
            timer.pending = max(0, timer.pending - done)
            if done < steps:
                timer.pending %= 1
        if not timer.clients and timer.pending < 1:
            del self._tycoon_clocks[rid]

    def tycoon_session(self, rid, client, leave=False, *, reading=False):
        if not isinstance(client, str) or not 1 <= len(client) <= 96:
            raise Rejected("缺少窗口编号。")
        with self._lock:
            self._simulation_locked(rid)
            now = time.monotonic()
            self._pump_tycoon_locked(rid, now)
            if leave:
                if rid in self._tycoon_clocks:
                    timer = self._tycoon_clocks[rid]
                    timer.clients.pop(client, None)
                    timer.reading.discard(client)
                    if not timer.clients and timer.pending < 1:
                        del self._tycoon_clocks[rid]
            else:
                clock = self._tycoon_clocks.setdefault(rid, Clock(now))
                clock.clients[client] = now + 5.0
                if reading is True and self._world["tycoon_by_realm"][rid].get("district_version"):
                    clock.reading.add(client)
                else:
                    clock.reading.discard(client)
                if not self._tycoon_thread or not self._tycoon_thread.is_alive():
                    self._tycoon_thread = threading.Thread(target=self._tycoon_loop, daemon=True, name="cafe-clock")
                    self._tycoon_thread.start()
            return self.tycoon_status(rid)

    def _tycoon_loop(self):
        while not self._tycoon_stop.wait(0.35):
            with self._lock:
                if not self._tycoon_clocks:
                    self._tycoon_thread = None
                    return
                for rid in list(self._tycoon_clocks):
                    try:
                        self._pump_tycoon_locked(rid, time.monotonic())
                    except Exception:
                        log.exception("经营时钟保存失败，保留待处理时间")

    def stop_tycoon(self):
        self._tycoon_stop.set()
        if self._tycoon_thread:
            self._tycoon_thread.join(timeout=3)
        with self._lock:
            for rid in list(self._tycoon_clocks):
                self._pump_tycoon_locked(rid, time.monotonic())
            self._tycoon_clocks.clear()
