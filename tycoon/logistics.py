"""Single-store batch reservations. Raw units stay in their bins until processing starts."""
from collections import Counter

from .state import ITEMS, RULES, Rejected


def held_units(reservations):
    return Counter(eid for ticket in reservations.values() for eid in ticket["inputs"])


def quantities(batches, held):
    stock = dict.fromkeys(ITEMS, 0)
    for eid, batch in batches.items():
        stock[batch["item"]] += batch["quantity"] - held.get(eid, 0)
    return stock


def reserve(s, batches, operator, slots):
    jobs = s["jobs"]
    if not slots:
        raise Rejected("请先购置咖啡机。")
    if len(jobs) >= slots or operator in jobs:
        raise Rejected("工位或操作人正忙，请等本杯完成。", "reserved")
    held = held_units(s["reservations"])
    available = quantities(batches, held)
    if available["latte"] + len(jobs) >= RULES["display_capacity"]:
        raise Rejected("陈列柜已满，请先售出拿铁。", "reserved")
    inputs = []
    for item in ("coffee_beans", "milk"):
        eid = next((key for key, batch in batches.items()
                    if batch["item"] == item and batch["quantity"] > held[key]), None)
        if not eid:
            raise Rejected(f"{ITEMS[item]}可用库存不足。", "out_of_stock")
        inputs.append(eid)
    used = {job["slot"] for job in jobs.values()}
    slot = next(i for i in range(1, slots + 1) if i not in used)
    s["sequence"] += 1
    now = s["clock"]["minute"]
    jobs[operator] = dict(id=s["sequence"], inputs=inputs, cost=0, slot=slot,
                          remaining=RULES["duration"], started=now, stage="reserved")
    s["reservations"][operator] = dict(job_id=s["sequence"], inputs=inputs[:], expires=now + 15)


def release(s, operator, job_id):
    job = s["jobs"].get(operator)
    if not job or job["id"] != job_id or operator not in s["reservations"]:
        raise Rejected("该工单已开工或已结束，不能退还材料。")
    del s["reservations"][operator]
    del s["jobs"][operator]
    if not s["debts"]:
        s["warning"] = ""


def start(s, operator, take):
    ticket = s["reservations"].pop(operator)
    job = s["jobs"][operator]
    job["cost"] = sum(take(item, eid)[1] for item, eid in zip(("coffee_beans", "milk"), ticket["inputs"]))
    job["stage"] = "processing"
    s["businesses"]["cafe_01"].pop("equipment_change", None)


def validate_reservations(s, entities, slots):
    shop = s["businesses"]["cafe_01"]
    used = set()
    for operator, job in s["jobs"].items():
        slot = job["slot"]
        if not 1 <= slot <= slots or slot in used:
            raise ValueError("设备槽位预留冲突")
        used.add(slot)
        if job["stage"] == "reserved":
            ticket = s["reservations"][operator]
            if (ticket["job_id"] != job["id"] or ticket["inputs"] != job["inputs"]
                    or not isinstance(ticket["expires"], int) or job["cost"] != 0):
                raise ValueError("工单与库存预留不一致")
            for eid, item in zip(ticket["inputs"], ("coffee_beans", "milk")):
                ent = entities[eid]
                if ent["parent_id"] != "entity:" + shop["counter"] or ent["business_asset"]["item"] != item:
                    raise ValueError("工单原料批次无效")
        elif job["stage"] != "processing" or operator in s["reservations"]:
            raise ValueError("工单状态无效")
    if not s["reservations"].keys() <= s["jobs"].keys():
        raise ValueError("存在无工单的库存预留")
    for eid, count in held_units(s["reservations"]).items():
        if count > entities[eid]["business_asset"]["quantity"]:
            raise ValueError("预留超过库存")
