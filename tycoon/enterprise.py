"""Resident-financed workshops. Every payment crosses an actual local account."""
from . import council
from .development import PLANS
from .economy import account_day, transfer
from .state import Rejected, integer


# Residents propose a retail workshop once the supply chain has a physical source.
SHOPS = {"bakery": ("mill", "bread", 6), "furniture": ("sawmill", "chair", 28)}
TAX = 10
SUPPLY = 25


def offers(town):
    v, d = town.s.get("village"), town.dev
    if not v or d.d["project"]:
        return {}
    result = {}
    for key, (source, item, price) in SHOPS.items():
        if key in d.built or source not in d.built or key in v["firms"]:
            continue
        cost = PLANS[key]["build"]
        bids = []
        for aid, resident in town.people.items():
            if any(f["owner"] == aid for f in v["firms"].values()):
                continue
            money = town.s["accounts"]["actor/"+aid]
            if money - 5 < cost//4:
                continue
            job = resident.get("profile", {}).get("job")
            fit = job in (key, source, "kitchen" if key == "bakery" else "build")
            capital = min(cost, money - 5)
            bids.append((fit, v["bonds"].get(aid, 0), capital, aid))
        if bids:
            _, _, capital, aid = max(bids, key=lambda bid: bid[:3])
            result[key] = dict(key=key, owner=aid, capital=capital, grant=cost-capital, price=price,
                               tax_rate=TAX, supply_rate=SUPPLY, product=item)
    return result


def invest(town, key, args):
    bid = offers(town).get(key)
    if (not bid or args.get("owner") != bid["owner"] or integer(args.get("grant")) != bid["grant"]):
        raise Rejected("这份合伙提议有变，请重新查看出资和补助。")
    v, aid = town.s["village"], bid["owner"]
    if bid["grant"] > town.s["accounts"]["treasury"]:
        raise Rejected("镇库还不够支付这笔建店补助。")
    if bid["grant"]:
        transfer(town.s, "treasury", "actor/"+aid, bid["grant"], "grant", aid, business_id=key)
    cost = PLANS[key]["build"]
    transfer(town.s, "actor/"+aid, "external/construct", cost, "construct", aid, business_id=key)
    town.s["town_opening"] -= cost
    v["firms"][key] = dict(bid, sales=0, tax=0, owner_income=0)
    council.record(town.s, "venture", town.actors[aid]["name"]+"出资 "+str(bid["capital"])+" G 开办"+PLANS[key]["name"],
                   actor=aid, key=key, milestone="venture:"+key)


def distribute(town, item, amount):
    """Sales land in the town till. The workshop reimburses supplies and pays tax.

    The town runs the shared depot, transport and payroll for the entire chain.
    Payouts happen on sale, never on a pickup or cancelled delivery.
    """
    for key, f in town.s.get("village", {}).get("firms", {}).items():
        if f["product"] != item:
            continue
        tax = max(1, amount*TAX//100)
        supplies = amount*SUPPLY//100
        gross = amount-supplies
        aid = f["owner"]
        transfer(town.s, "treasury", "actor/"+aid, gross, "proceeds", aid, business_id=key)
        transfer(town.s, "actor/"+aid, "treasury", tax, "tax", aid, business_id=key)
        f["sales"] += amount
        f["tax"] += tax
        f["owner_income"] += gross-tax
        return tax + supplies
    return amount


def shop(town, aid, r):
    day = account_day(town.s)
    d, v = town.dev, town.s["village"]
    if not 360 <= town.minute % 1440 < 1210 or r["task"].get("kind") not in (None,"home","social","break"):
        return False
    balance = town.s["accounts"]["actor/"+aid]
    choices = []
    if r.get("hunger",0) >= 38 and r.get("bread_day") != day:
        choices.append("bakery")
    if town.minute % 1440 >= 825 and r["bed"] not in v["homes"] and balance >= 40:
        choices.append("furniture")
    for key in choices:
        _, item, price = SHOPS[key]
        if key not in d.built or not d.stock[item] or balance < price:
            continue
        if d.walk(aid, key, "买刚烤好的面包" if key == "bakery" else "去挑一把椅子"):
            d.stock[item] -= 1
            transfer(town.s, "actor/"+aid, "treasury", price, "retail", aid, business_id=key, quantity=1)
            net = distribute(town, item, price)
            if key == "bakery":
                r.update(hunger=0, bread_day=day, activity="在门廊吃面包")
                d.d["meals"] += 1
                story = "买了刚出炉的面包"
            else:
                v["homes"][r["bed"]] = dict(buyer=aid, day=day)
                r["activity"] = "挑好了新椅子"
                story = "给家里添了一把木椅"
            council.record(town.s, "retail", town.actors[aid]["name"]+story, key=key, actor=aid,
                           milestone="retail:"+key, amount=net)
            r["task"] = {}
        return True
    return False


def report(rows):
    return {kind: sum(r["amount"] for r in rows if r["kind"] == kind)
            for kind in ("retail", "tax", "proceeds", "grant")}


def validate(state):
    v = state["village"]
    day = account_day(state)
    for key, b in v["firms"].items():
        d = state["development"]
        if (key not in SHOPS or b["owner"] not in state["residents"] or b["key"] != key
                or b["product"] != SHOPS[key][1] or key not in d["built"] and d["project"].get("key") != key
                or integer(b["capital"], 1)+integer(b["grant"]) != PLANS[key]["build"]
                or integer(b["sales"]) < integer(b["tax"])+integer(b["owner_income"])):
            raise ValueError("居民店铺账目异常")
    for bed, entry in v["homes"].items():
        if bed not in state["beds"] or entry["buyer"] not in state["residents"]:
            raise ValueError("家具住址异常")
        integer(entry["day"], 1, day)
