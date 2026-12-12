"""A public garden reuses the paved edge of the square, outside the through route."""
from uuid import uuid4

from ..outdoor_designer import synthesize_outdoor_blueprint
from ..schema import normalize_blueprint
from . import council
from .economy import account_day
from .state import Rejected, integer


SIDES = {"north": 45, "south": 50}
BASE = 180
FURNITURE = 2
PRICE = 28


def options():
    return dict(base=BASE, turnkey=BASE+FURNITURE*PRICE, chairs=FURNITURE)


def open_garden(town, args):
    state, stock = town.s, town.dev.stock
    village = state["village"]
    side, local = args.get("side"), args.get("local")
    if village.get("park"):
        raise Rejected("广场已有一座公园。")
    if not isinstance(side, str) or side not in SIDES or type(local) is not bool:
        raise Rejected("请先选广场的一侧和木椅的来源。")
    if local and stock["chair"] < FURNITURE:
        raise Rejected("仓库里的家具不足两件，可以等下一批或另行采购。")
    cost = BASE if local else BASE+FURNITURE*PRICE
    town.pay("park", "construct", cost)
    if local:
        stock["chair"] -= FURNITURE
    # Use the existing outdoor bench and rest system. No collision wall and no
    # new building footprint. The town transaction also owns this blueprint.
    bid = "ephemeral_"+uuid4().hex
    spec = synthesize_outdoor_blueprint("park_bench", name="花荫长椅")
    bp = normalize_blueprint(dict(spec, blueprint_id=bid, ephemeral_realm_id=town.rid))
    town.engine._world["ephemeral_blueprints"][bid] = bp
    seats = []
    for x in (60, 66):
        seat = town.engine.place_from_blueprint(bid, town.rid, x, SIDES[side])
        seats.append(seat["entity_id"])
    village["park"] = dict(seats=seats, side=side, local=local, opened=account_day(state), rests=0)
    where = "北" if side == "north" else "南"
    text = "广场"+where+"侧的街角公园开放了。"+("椅子用的是镇里的木作。" if local else "来花荫下坐坐吧。")
    council.record(state, "garden", text, milestone="garden", amount=cost)


def visit(life, aid, task):
    """Return True for a park visit. Keep normal social tasks and home visits intact."""
    park = life.state.get("village", {}).get("park")
    seat = task["target"]
    if not park or seat not in park["seats"]:
        return False
    if life.walk(aid, seat, "去公园散步") == "到达":
        resident = life.people[aid]
        if life.rest(aid, seat, "sitting"):
            resident["activity"] = "在花荫下歇脚"
            if resident.get("garden_day") != life.day:
                resident["garden_day"] = life.day
                park["rests"] += 1
                resident["energy"] = min(100, resident["energy"] + 12)
        else:
            resident["activity"] = "在长椅旁赏花"
    return True


def validate(world, rid, state):
    park = state["village"].get("park")
    if park is None:
        return
    if park["side"] not in SIDES or type(park["local"]) is not bool or len(park["seats"]) != 2:
        raise ValueError("公园登记异常")
    integer(park["opened"], 1, account_day(state))
    integer(park["rests"])
    for x, eid in zip((60, 66), park["seats"]):
        seat = world["entities"].get(eid)
        if not seat or seat["space_id"] != rid or "restable" not in seat["traits"] or seat["solid"] or (
                seat["x"], seat["y"]) != (x, SIDES[park["side"]]):
            raise ValueError("街角公园长椅异常")
