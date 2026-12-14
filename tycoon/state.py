"""Versioned realm records. Never repair a money or inventory mismatch silently."""
from copy import deepcopy
import json
from pathlib import Path

from .. import weather

RULES = json.loads((Path(__file__).parents[1] / "defaults/tycoon/cafe.json").read_text(encoding="utf-8"))
TABLES = ("businesses", "contracts", "careers", "residents", "visitors", "orders", "jobs",
          "reservations", "plots", "activities", "debts", "decision_events", "daily_reports",
          "command_receipts", "accounts")
ITEMS = {"coffee_beans": "咖啡豆", "milk": "牛奶", "latte": "拿铁"}


class Rejected(ValueError):
    def __init__(self, message, code="forbidden"):
        self.code = code
        super().__init__(message)


def integer(value, low=0, high=10**12):
    if type(value) is not int or not low <= value <= high:
        raise Rejected(f"请输入 {low} 到 {high} 之间的整数。")
    return value


for key in ("standard", "hardcore"):
    integer(RULES[key]["cash"], 1)
    integer(RULES[key]["maintenance"], 1)
    if type(RULES[key]["starter_machine"]) is not bool:
        raise ValueError("开局配置无效")
for key in ("machine", "upgrade", "duration", "wage", "rent", "display_capacity"):
    integer(RULES[key], 1)
for key in ("milk", "coffee_beans"):
    integer(RULES["prices"][key], 1)


def create(difficulty, seed, shop=None):
    if difficulty not in ("standard", "hardcore"):
        raise Rejected("请选择标准或硬核经营。")
    cash = RULES[difficulty]["cash"]
    state = {name: {} for name in TABLES}
    state.update(schema_version=2, rules_version=1, revision=0, seed=integer(seed),
                 difficulty=difficulty, accounts={"treasury": cash}, opening=cash,
                 clock={"minute": 360, "speed": 1, "last_closed_day": 0},
                 businesses={"cafe_01": shop} if shop else {}, ledger=[], sequence=0,
                 weather=weather.default_weather_state(360), lost={}, warning="")
    return state


def migrate_preview(raw):
    """Upgrade known preview records on a copy. A sandbox save never needs a rewrite."""
    def old_town(s):
        return s.get("mode") == "town" and s.get("schema_version") == 2 and s.get("rules_version") in (2, 3)

    if not any(s.get("schema_version") == 1 or old_town(s) or s.get("village") and "outdoors" not in s
               for s in raw.get("tycoon_by_realm", {}).values()):
        return raw
    result = deepcopy(raw)
    for rid, state in result["tycoon_by_realm"].items():
        if state.get("village") and "outdoors" not in state:
            from . import landscape
            landscape.install(result, rid, state)
        if old_town(state):
            from .petitions import init_petitions
            from .housing import resident
            if state["rules_version"] == 2:
                init_petitions(state)
            for aid, r in state["residents"].items():
                state["residents"][aid] = resident(r["plaza"], r["wish"], r["quote"], r["skills"])
            state.update(rules_version=4, beds={}, awaiting_homes=True,
                         town_opening=sum(state["accounts"].values()), legacy_day=state["clock"]["last_closed_day"]+1)
            state["clock"]["speed"] = 0
            continue
        if state["schema_version"] != 1:
            continue
        shop = state["businesses"]["cafe_01"]
        if "storage" not in shop:
            cabinets = [e for e in result["entities"].values() if e["space_id"] == shop["space_id"]
                        and e.get("blueprint_id") == "default_fridge" and e["z"] == 0]
            if len(cabinets) != 1:
                raise ValueError("旧咖啡馆无法确定储物柜")
            cabinet = cabinets[0]
            cabinet.update(name="原料储物柜", traits={}, business_asset=dict(realm=rid, kind="storage"))
            shop["storage"] = cabinet["entity_id"]
        for slot, (aid, job) in enumerate(sorted(state["jobs"].items()), 1):
            if "stage" not in job and aid not in state["reservations"]:
                # v0.8.0 already charged the full inputs when creating a job.
                job.update(stage="processing", slot=slot)
        state["schema_version"] = 2
    return result


def validate(world):
    from .logistics import validate_reservations

    for rid, state in world["tycoon_by_realm"].items():
        town = state.get("mode") == "town"
        if state["schema_version"] != 2 or state["rules_version"] != (4 if town else 1):
            raise ValueError("未知经营存档版本")
        if not all(isinstance(state[k], dict) for k in TABLES) or not isinstance(state["ledger"], list):
            raise ValueError("经营表损坏")
        if state["difficulty"] not in ("standard", "hardcore") or world["spaces"][rid].get("parent_space_id"):
            raise ValueError("经营根域无效")
        clock = state["clock"]
        minute = integer(clock["minute"], 360)
        if integer(clock["speed"]) not in (0, 1, 3, 8) or integer(clock["last_closed_day"]) != (minute + 120) // 1440:
            raise ValueError("经营时钟无效")
        for key in ("revision", "sequence", "opening", "seed"):
            integer(state[key])
        balance = integer(state["opening"])
        for entry in state["ledger"]:
            amount = integer(entry["amount"])
            if entry["day"] <= clock["last_closed_day"]:
                continue
            balance += amount * ((entry["to"] == "treasury") - (entry["from"] == "treasury"))
        if balance != integer(state["accounts"]["treasury"]):
            raise ValueError("经营流水与账户不符")
        for amount in state["accounts"].values():
            integer(amount)
        if town:
            from .town import validate_town
            validate_town(world, rid, state)
            continue
        shop = state["businesses"]["cafe_01"]
        for sid in (shop["space_id"], shop["dorm"]):
            if world["spaces"][sid]["parent_space_id"] != rid:
                raise ValueError("经营空间无效")
        integer(shop["price"], 1, 999)
        if not isinstance(shop["open"], bool) or not isinstance(state["warning"], str):
            raise ValueError("经营状态无效")
        storage = world["entities"][shop["storage"]]
        if storage["business_asset"] != {"realm": rid, "kind": "storage"}:
            raise ValueError("储物柜绑定失效")
        task = shop.get("haul")
        if task:
            ent = world["entities"][task["batch"]]
            parent = "entity:" + shop["storage"] if task["stage"] == "pickup" else "inventory:" + shop["candidate"]
            if (task["stage"] not in ("pickup", "carrying") or task["worker"] != shop["candidate"]
                    or task["worker"] not in state["contracts"] or ent["parent_id"] != parent
                    or task["item"] != ent["business_asset"]["item"]
                    or task["quantity"] != ent["business_asset"]["quantity"]):
                raise ValueError("搬货工单与批次不符")
        counter = world["entities"][shop["counter"]]
        if counter["business_asset"] != {"realm": rid, "kind": "counter"}:
            raise ValueError("柜台绑定失效")
        if world["actors"][shop["candidate"]].get("native_realm_id") != rid:
            raise ValueError("店员绑定失效")
        if world["entities"][shop["bed"]]["space_id"] != shop["dorm"]:
            raise ValueError("宿舍床位失效")
        if len(state["visitors"]) > 5:
            raise ValueError("排队人数异常")
        for oid, visitor in state["visitors"].items():
            order = state["orders"][oid]
            if (order["id"] != oid or order["status"] != "排队" or integer(order["expires"]) <= minute
                    or integer(order["price"], 1, 999) > integer(visitor["budget"])):
                raise ValueError("排队订单异常")
        for aid, contract in state["contracts"].items():
            if aid not in (shop["candidate"], shop.get("helper")) or "actor/" + aid not in state["accounts"]:
                raise ValueError("合同账户无效")
            for field in ("wage", "rent", "attendance", "start", "end"):
                integer(contract[field])
        slots = 0
        if shop["machine"]:
            machine = world["entities"][shop["machine"]]
            if machine["business_asset"]["realm"] != rid or machine["space_id"] != shop["space_id"]:
                raise ValueError("设备无效")
            slots = integer(machine["business_asset"]["slots"], 1, 2)
        if len(state["jobs"]) > slots:
            raise ValueError("设备工位数与在制品不符")
        change = shop.get("equipment_change")
        if change:
            purchase = next((r for r in state["ledger"] if r["id"] == change["entry"]), None)
            if (not purchase or purchase["kind"] != "machine" or change["cost"] != purchase["amount"]
                    or change["operation"] != purchase["source"] or type(change["undone"]) is not bool
                    or slots != int(change["operation"] == "upgrade") + int(not change["undone"])):
                raise ValueError("设备与购置凭证不符")
        for aid, job in state["jobs"].items():
            if aid not in ("player", shop["candidate"], shop.get("helper")) or len(job["inputs"]) != 2:
                raise ValueError("加工工单异常")
            integer(job["remaining"], 1, RULES["duration"])
            integer(job["cost"])
        validate_reservations(state, world["entities"], slots)
        if not isinstance(state["weather"], dict) or not isinstance(state["lost"], dict):
            raise ValueError("经营状态损坏")
    for e in world["entities"].values():
        if "business_asset" not in e:
            continue
        asset = e["business_asset"]
        if asset["kind"] in ("town_counter", "town_station"):
            town = world["tycoon_by_realm"][asset["realm"]]
            if (town.get("mode") != "town" or e["traits"]
                    or not any(b["space_id"] == e["space_id"] for b in town["businesses"].values())):
                raise ValueError("小镇设备越界")
            continue
        shop = world["tycoon_by_realm"][asset["realm"]]["businesses"]["cafe_01"]
        carried = ((shop.get("haul") or {}).get("batch") == e["entity_id"]
                   and e["parent_id"] == "inventory:" + shop["candidate"])
        if e["space_id"] != shop["space_id"] and not (carried and e["space_id"] == world["actors"][shop["candidate"]]["space_id"]):
            raise ValueError("经营实体越界")
        if e["traits"] or asset["kind"] not in ("processor", "counter", "storage", "commodity"):
            raise ValueError("经营实体组件无效")
        if asset["kind"] == "commodity":
            integer(asset["quantity"], 1)
            integer(asset["cost"])
            bins = ("entity:" + shop["counter"], "entity:" + shop["storage"])
            if asset["item"] not in ITEMS or (not carried and e["parent_id"] not in bins):
                raise ValueError("库存批次损坏")


def asset_fields(raw):
    return {"business_asset": deepcopy(raw["business_asset"])} if "business_asset" in raw else {}
