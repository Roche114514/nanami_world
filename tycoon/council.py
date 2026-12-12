"""Mayor priorities and a bounded, save-local record of things that really happened."""
from .economy import account_day
from .state import Rejected, integer


PRIORITIES = {"cafe": "街角咖啡", "arcade": "街机之夜", "kitchen": "热饭上桌",
              "hut": "安家计划", "trade": "第一笔外贸"}
SIDE_JOBS = ("cafe", "arcade", "kitchen", "hut")


def new():
    return dict(priority="", shipment="", serial=0, stories=[], first={}, milestones=[])


def council(state):
    d = state["development"]
    if "council" not in d:
        d["council"] = new()
    return d["council"]


def validate(state):
    c = state["development"].get("council")
    if c is None:  # v0.8.6–8 towns are upgraded lazily on the first actual event.
        return
    if c["priority"] not in ("", *PRIORITIES) or c["shipment"] not in ("", *SIDE_JOBS):
        raise ValueError("未知镇民议案")
    serial = integer(c["serial"])
    for rows in (c["stories"], c["milestones"]):
        if not isinstance(rows, list) or len(rows) > 80:
            raise ValueError("小镇记事簿异常")
        previous = 0
        for row in rows:
            previous = integer(row["id"], previous+1, serial)
            integer(row["minute"], 360, state["clock"]["minute"])
            integer(row["day"], 1, account_day(state))
            if not isinstance(row["text"], str) or len(row["text"]) > 200:
                raise ValueError("小镇记事文字异常")
    for day in c["first"].values():
        integer(day, 1, account_day(state))


def record(s, kind, text, *, key="", actor="", milestone="", amount=0):
    """No awards or balances here. Only observe completed work, transfers and interactions."""
    if "development" not in s:
        return
    c = council(s)
    c["serial"] += 1
    day = account_day(s)
    first = bool(milestone and milestone not in c["first"])
    row = dict(id=c["serial"], day=day, minute=s["clock"]["minute"], kind=kind,
               text=text[:200], key=key, actor=actor, amount=amount, first=first)
    c["stories"].append(row)
    del c["stories"][:-48]
    if first:
        c["first"][milestone] = day
    if first or kind in ("welcome", "friend", "festival", "upgrade", "dream", "concert"):
        c["milestones"].append(row)
        del c["milestones"][:-80]


def overview(town):
    """Reads, including a second window's poll, must never change the save."""
    d = town.dev.d
    c = d.get("council") or new()
    priority = c["priority"]
    if not priority:
        if d["start"] == "grown":
            priority = "cafe"
        else:
            # Existing towns may have begun without a formal meeting.
            priority = next(iter(town.facilities), "")
            if not priority and d["start"] == "settlement":
                priority = "kitchen" if "kitchen" in d["built"] else "hut" if d["huts"] else "trade" if d["orders"] else ""
    return dict(priority=priority, shipment=c["shipment"], serial=c["serial"],
                first=c["first"], stories=c["stories"][-12:], milestones=c["milestones"][-32:])


def decide(town, args):
    key = args.get("priority")
    if not isinstance(key, str) or key not in PRIORITIES:
        raise Rejected("请选择一项镇民议案。")
    d = town.dev.d
    ship = args.get("shipment", False)
    if type(ship) is not bool or ship and (key not in SIDE_JOBS or key in d["built"] or key in town.facilities):
        raise Rejected("只有尚未建成的项目能预约送货。")
    if d["project"] and d["project"]["key"] != key and ship:
        raise Rejected("请先完成当前工程，再预约送货。")
    c = council(town.s)
    c.update(priority=key, shipment=key if ship else "")
    record(town.s, "meeting", "镇民会议决定先办「"+PRIORITIES[key]+"」", key=key)


def auto_focus(town, key):
    """Follow direct building choices too, without rewriting an explicit development plan."""
    d = town.dev.d
    c = council(town.s)
    if not c["priority"] and key in PRIORITIES and (d["start"] == "settlement" or key in ("arcade", "kitchen")):
        c["priority"] = key


def live_report(town):
    d = town.dev.d
    day = account_day(town.s)
    c = d.get("council") or new()
    stories = [r for r in c["stories"] if r["day"] == day]
    # Keep a few distinct voices even when a shop makes a lot of sales.
    seen, news = set(), []
    for row in stories:
        signature = (row["kind"], row["key"])
        if row["kind"] in ("sale", "meal", "gather", "supplies") and signature in seen:
            continue
        seen.add(signature)
        news.append(row)
    tips = []
    for key, shop in town.facilities.items():
        name = town.life.plans[key]["name"]
        if not shop["worker"]:
            tips.append(name+"还缺负责人，开门前记得任命。")
        elif shop["losses"]:
            reason = max(shop["losses"], key=shop["losses"].get)
            tips.append(f"{name}有 {shop['losses'][reason]} 人因{reason}未成交，查看居民反馈。")
    if d["project"]:
        tips.append("工程还未完工，可以派镇长或居民参与施工。")
    if town.people and "kitchen" not in d["built"]:
        tips.append("建食堂可以缓解饥饿，2 份小麦能做 4 份热饭。")
    elif "kitchen" in d["built"] and d["stock"]["grain"] < 2 and not d["crop"]:
        tips.append("食堂快断粮了，安排农舍播种补充小麦。")
    if not d["orders"]:
        tips.append("路边货车收购木材和石料，外贸能给全镇带来新资金。")
    if town.s.get("district_version"):
        plan = town.s["activities"].get("outings", {})
        if plan.get("day")==day+1:
            if plan["event"]=="supper":
                tips.insert(0, "明天有尝鲜会，多留几份热饭给远道而来的客人。")
            else:
                tips.insert(0, "明天有活动，留出备料费，安排空闲的居民帮忙。")
        elif (day-1)%7 in (4,5):
            tips.insert(0, "明天是周末，邻镇的朋友会来逛街。升级设备可加快接待。")
    return dict(news=news[-10:], advice=tips[:4], population=len(town.people))


def advance(town):
    """Run the normal clock until an observable outcome. Stop *before* a new decision."""
    s, d = town.s, town.dev.d
    if d.get("manual") and (d["mayor"] or town.dev.player in d["tasks"]):
        raise Rejected("镇长正在漫游工作，请先切回观察，或亲自完成工作。")
    def marker():
        p=s["activities"].get("programme",{})
        return (account_day(s), d["project"].get("key"), d["orders"], d["meals"],
                d["mayor"], p.get("started"), len(town.people),
                tuple((b["served"], b["missed"]) for b in town.facilities.values()))
    before = marker()
    serial = (d.get("council") or {}).get("serial", 0)
    # The night always stops at 06:00. A blocked daytime task stops at closing.
    for _ in range(1440):
        town.step()
        if marker() != before or town.minute % 1440 == 360:
            break
        latest = d.get("council", {}).get("stories", [])
        if latest and latest[-1]["id"] > serial and latest[-1]["kind"] in ("festival", "concert", "dream", "arrival"):
            break
    town.clock["speed"] = 0
