"""Mayor-only land, paths and building lots. Coordinates are in outdoor tiles."""
from collections import deque

from ..town_builder import _can_step_space_elev, _town_reachable_cells
from ..valley import HEIGHT, WIDTH
from . import district, landscape
from .district import DELTAS
from .state import Rejected, integer

PLOT = 8
COLS, ROWS = WIDTH // PLOT, HEIGHT // PLOT
LAND_PRICE, PAVING = 160, 3
SURFACES = ("cobble", "stone_tile", "wood_floor")
GROUND = ("grass", "flower_grass", "sand")
CENTRE = (31, 24)


def initial_land(large=False):
    if large:
        return [j*(district.WIDTH//PLOT)+i for j in range(3, 9) for i in range(4, 12)]
    return [j*COLS+i for j in range(2, 5) for i in range(2, 6)]


def overview(state):
    if "land" in state:
        if state.get("district_version") == 1:
            return dict(owned=state["land"], size=PLOT, cols=district.WIDTH//PLOT, rows=district.HEIGHT//PLOT,
                        land_price=LAND_PRICE, paving=PAVING, centre=district.CENTRE, footprints=district.SIZES)
        return dict(owned=state["land"], size=PLOT, cols=COLS, rows=ROWS,
                    land_price=LAND_PRICE, paving=PAVING, centre=CENTRE)


def neighbours(x, y):
    for dx, dy in DELTAS.values():
        yield x+dx, y+dy


def validate(state, space):
    if "land" not in state:
        return
    owned = state["land"]
    land = overview(state)
    if (space.get("valley_seed") != state["seed"]
            or (space["width"], space["height"]) != (land["cols"]*PLOT, land["rows"]*PLOT)
            or not isinstance(owned, list) or len(owned) != len(set(owned))
            or not set(initial_land("footprints" in land)) <= set(owned)):
        raise ValueError("山谷土地记录异常")
    for i in owned:
        integer(i, 0, land["rows"]*land["cols"]-1)


def coordinate(point, width=WIDTH, height=HEIGHT):
    if not isinstance(point, dict):
        raise Rejected("请选择地图位置。")
    return integer(point.get("x"), 0, width-1), integer(point.get("y"), 0, height-1)


class Planner:
    def __init__(self, town):
        self.town = town
        if "land" not in town.s:
            raise Rejected("仅新建山谷小镇支持土地规划。")
        self.owned = town.s["land"]
        land = overview(town.s)
        self.cols, self.rows = land["cols"], land["rows"]
        self.width, self.height = self.cols*PLOT, self.rows*PLOT
        self.centre, self.sizes = land["centre"], land.get("footprints")
        world = town.engine._world
        self.space = world["spaces"][town.rid]
        self.props, self.blocked = set(), set()
        self.trees, self.field_trees = {}, set()
        self.fronts = {district.front(b) for b in self.space["buildings"]}
        for e in world["entities"].values():
            if e["space_id"] != town.rid or e["z"] < 0:
                continue
            cells = town.engine._entity_cells(e)
            if (e.get("ephemeral_realm_id") == town.rid and e["parent_id"] == "space:"+town.rid
                    and {"outdoor", "tree"} <= set(e["tags"]) and not e["traits"] and not e.get("business_asset")):
                self.trees[e["entity_id"]] = set(cells)
            self.props.update(cells)
            if town.engine._is_entity_blocking_locked(e) or e["traits"].get("portal"):
                self.blocked.update(cells)

        if town.dev:
            self.props.update(town.dev.nodes.values())
            if town.s.get("outdoors"):
                keep, obstacles, self.field_trees = landscape.planning_cells(town.s)
                self.props.update(keep)
                self.blocked.update(obstacles)
                # A tree-clearance quote cannot override an active work
                # order or remove wood waiting for pickup on the stump.
                self.trees = {key:cells for key,cells in self.trees.items() if keep.isdisjoint(cells)}
                for key in self.field_trees:
                    self.trees[key] = set(landscape.area(town.s["outdoors"]["nodes"][key]))
            project = town.dev.d["project"]
            if project:
                lot = project["lot"]
                self.props.update(district.footprint(lot))

    def tile(self, x, y):
        return self.space["tiles"].get(f"{x},{y}")

    def own(self, x, y):
        return (0 <= x < self.width and 0 <= y < self.height and (y//PLOT)*self.cols+x//PLOT in self.owned)

    def buy(self, args):
        i = integer(args.get("plot"), 0, self.rows*self.cols-1)
        if i in self.owned:
            raise Rejected("这块地已属于小镇。")
        x, y = i % self.cols, i // self.cols
        if not any(self.own(a*PLOT, b*PLOT) for a,b in neighbours(x,y)):
            raise Rejected("请先购买与现有土地接壤的地块。")
        if not any(self.tile(x*PLOT+a, y*PLOT+b) in GROUND for a in range(PLOT) for b in range(PLOT)):
            raise Rejected("地块没有可用土地。")
        self.town.pay("town", "buy_land", LAND_PRICE)
        self.owned.append(i)

    def network(self, added=()):
        # Only roads physically linked to the public plaza count, even across heights.
        reached = {self.centre}
        queue = deque(reached)
        while queue:
            p = queue.popleft()
            for q in neighbours(*p):
                if q in reached or q in self.blocked:
                    continue
                if (q in added or self.tile(*q) in SURFACES) and _can_step_space_elev(self.space, *p, *q):
                    reached.add(q)
                    queue.append(q)
        return reached

    def pave(self, args):
        cells = args.get("cells")
        if not isinstance(cells, list) or not 1 <= len(cells) <= 64:
            raise Rejected("每次可铺设 1 至 64 格道路。")
        path = [coordinate(c, self.width, self.height) for c in cells]
        if any(q not in neighbours(*p) for p,q in zip(path, path[1:])):
            raise Rejected("道路需要逐格相连。")
        added = set()
        for p in path:
            if not self.own(*p) or p in self.props:
                raise Rejected("道路超出已购土地或被物件占用。")
            if self.tile(*p) in SURFACES:
                continue
            if self.tile(*p) not in GROUND:
                raise Rejected("请避开河流、密林和建筑。")
            added.add(p)
        if not added or not added <= self.network(added):
            raise Rejected("请将新道路接入广场路网，并避开断崖。")
        self.town.pay("town", "pave", len(added)*PAVING)
        landscape.clear_ground(self.town.s,added)
        self.town.engine.paint_tiles(self.town.rid, [dict(x=x,y=y,tile_id="cobble") for x,y in sorted(added)])

    def building(self, point, key=None, *, clear=(), moving=False):
        x, y = coordinate(point, self.width, self.height)
        side = point.get("side", "south")
        if not isinstance(side, str) or side not in DELTAS:
            raise Rejected("请选择建筑正门朝向。")
        if self.sizes and key not in self.sizes:
            raise Rejected("请选择建筑类型。")
        if not moving and len(self.space["buildings"]) >= 24:
            raise Rejected("本镇可登记的建筑已满。")
        site = district.lot(x, y, side, self.sizes[key] if self.sizes else (5, 4))
        front, shell = district.front(site), district.footprint(site)
        if not all(self.own(*p) for p in shell):
            raise Rejected("整栋建筑必须位于已购土地内。")
        if self.fronts & shell:
            raise Rejected("请为已有建筑留出门前一格。")
        removable = {eid for eid, area in self.trees.items()
                     if area & (shell | {front}) and all(self.own(*p) for p in area)}
        if not isinstance(clear, (list, tuple)) or not all(isinstance(e, str) for e in clear) or set(clear) != removable:
            raise Rejected("这里有树木，请核对需要清理的树木后确认选址。")
        free = set().union(*(self.trees[eid] for eid in removable))
        if (self.props - free) & shell or any(self.tile(*p) not in GROUND for p in shell):
            raise Rejected("选址被建筑、物件、道路或自然地形占用。")
        if self.tile(*front) not in GROUND + SURFACES or front in self.props - free:
            raise Rejected("正门外需留一格可步行的空地，可按 R 转向。")
        if len({self.space["elevations"].get(f"{a},{b}", 0) for a,b in shell | {front}}) != 1:
            raise Rejected("请选择与门口同高的平地。")
        reached = _town_reachable_cells(self.space, self.centre, (self.blocked - free) | shell)
        if not self.fronts <= reached:
            raise Rejected("请保留其他建筑通往广场的步行路线。")
        if self.town.dev:
            out = self.town.s.get("outdoors",{})
            for job,q in self.town.dev.nodes.items():
                # The loading sign is solid. Its apron must stay reachable.
                if job in out.get("yards",{}):
                    if any(p in reached for p in neighbours(*q)):
                        continue
                if q not in reached:
                    raise Rejected("施工会挡住生产或交货通路，请换个位置。")
            if any(p not in reached for b in out.get("beds",{}).values() for p in landscape.area(b)):
                raise Rejected("请保留通往田畦的道路。")
        if front not in reached or any(a["space_id"] == self.town.rid and
                                       (a["x"], a["y"]) not in reached for a in self.town.actors.values()):
            raise Rejected("施工会挡住居民或通路，请换个位置。")
        return site

    def prepare(self, point, key, args, *, moving=False):
        """Commit only the trees and spur displayed in the confirmed quote."""
        clear = args.get("clear", [])
        lot = self.building(point, key, clear=clear, moving=moving)
        landscape.clear_ground(self.town.s,district.footprint(lot) | {district.front(lot)},clear)
        for eid in sorted(set(clear)):
            if eid not in self.field_trees:
                world = self.town.engine._world
                if any(e["parent_id"] == "entity:"+eid for e in world["entities"].values()):
                    raise Rejected("请先移走树上的物件。")
                self.town.engine.remove_entity(eid)
            self.props.difference_update(self.trees[eid])
            self.blocked.difference_update(self.trees[eid])
        if "spur" in args:
            path = args["spur"]
            if not isinstance(path, list) or not path or coordinate(path[0], self.width, self.height) != district.front(lot):
                raise Rejected("连接小路要从正门外开始。")
            self.props.update(district.footprint(lot))
            self.pave({"cells": path})
        return lot

    def move(self, args):
        """Move a completed building in the same transaction as its spur and doors.

        Keeping the original facing preserves every local tile, item and actor.
        Do the reachability check with the old shell in place. Removing it can
        only free more walkable cells. No two shells may overlap during a move.
        """
        t = self.town
        if not t.dev or not self.sizes or t.dev.d["project"]:
            raise Rejected("请先完成当前工程。")
        sid = args.get("building")
        b = next((b for b in self.space["buildings"] if b["interior_space_id"] == sid), None)
        plan = t.s["rooms"].get(sid) if b else None
        if not plan or plan["kind"] not in t.dev.plans():
            raise Rejected("请选择已建成的房屋，最初的住所不能搬迁。")
        key, side = plan["kind"], b["entrance_side"]
        point = args.get("lot")
        if not isinstance(point, dict) or point.get("side") != side:
            raise Rejected("搬迁时保留原来的门向与室内布局。")
        old = district.lot(b["x"], b["y"], side, self.sizes[key])
        new = self.prepare(point, key, args, moving=True)
        before, after = (sorted(district.footprint(site)) for site in (old, new))
        # Earlier saves did not store the underlay. Restore bare grass for them.
        ground = plan.get("ground", ["grass"] * len(before))
        if len(ground) != len(before) or any(tile not in GROUND for tile in ground):
            raise Rejected("原地基记录异常，未搬迁。")
        plan["ground"] = [self.tile(x, y) for x, y in after]
        changes = [dict(x=x, y=y, tile_id=tile) for (x,y),tile in zip(before, ground)]
        changes += [dict(x=x, y=y, tile_id=self.tile(u, v)) for (x,y),(u,v) in zip(after, before)]
        t.engine.paint_tiles(t.rid, changes)
        b.update(x=new["ext_x"], y=new["ext_y"], door_x=new["door_x"], door_y=new["door_y"])
        for e in t.engine._world["entities"].values():
            portal = e["traits"].get("portal")
            if not portal:
                continue
            pair = e["space_id"], portal.get("target_space_id")
            if pair == (t.rid, sid):
                e.update(x=b["door_x"], y=b["door_y"])
            elif pair == (sid, t.rid):
                portal["target_x"], portal["target_y"] = district.front(new)
        if t.s["sites"].get(key) == old:
            t.s["sites"][key] = new
        t.dev.note(b["name"]+"搬到了新址，原址已腾空")
