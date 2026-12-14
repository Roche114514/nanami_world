"""The mayor's material bag, two-hand loads and town collection points.

Personal materials, ground piles and in-transit goods are never counted
as public warehouse stock. Only a physical hand-off credits that stock.
"""
from . import council, landscape, profiles
from .state import Rejected

MATERIALS = ("wood","stone","grain","board","flour","bread","meal","chair")
LIGHT = ("grain","flour","bread","meal")
LIMIT = 16
CART_COST = {"wood":4,"stone":2}
UPGRADE_COST = {"wood":6,"stone":4}
TOOL_COST = {"wood":2,"stone":2}


def weight(out):
    return sum(n for k,n in out["pack"].items() if k not in LIGHT)


def spare(out, item):
    if item in LIGHT:
        return 10**9
    return LIMIT*(2 if out["cart"] else 1)-weight(out)


def receive(out, item, qty, heavy=False):
    if heavy and not out["cart"]:
        if out["heavy"]:
            return qty
        out["heavy"] = dict(item=item,quantity=qty)
        return 0
    amount = min(spare(out,item),qty)
    if amount:
        out["pack"][item] = out["pack"].get(item,0)+amount
    return qty-amount


def remove(pack, item, amount):
    pack[item] -= amount
    if pack[item] == 0:
        del pack[item]


def put(town, x, y, item, qty, *, heavy=False, yard="", collect=False):
    out = town.s["outdoors"]
    if not qty:
        return
    for key,row in out["piles"].items():
        if (row["x"],row["y"],row["item"],row["yard"],row["heavy"]) == (x,y,item,yard,False) and not heavy:
            row["quantity"] += qty
            row["collect"] |= collect
            return key
    out["serial"] += 1
    key = "load"+str(out["serial"])
    out["piles"][key] = dict(x=x,y=y,item=item,quantity=qty,heavy=heavy,yard=yard,collect=collect)
    return key


def claim(town, field, value, aid=None):
    # Selected beds, trees and piles have disjoint IDs. A named worker can
    # be off shift until morning, so reserve their destination on assignment.
    for a,target in town.s["outdoors"]["focus"].items():
        if a!=aid and target==value:
            return a
    return next((a for a,t in town.dev.jobs.items() if a!=aid and t["phase"]=="start"
                 and t.get(field)==value), "")


def nearby(town, row, sid=None):
    return town.engine.chebyshev_distance(town.actors[town.dev.player],
        dict(row,space_id=sid or town.rid)) <= 1


def at_depot(town):
    point = town.dev.point("depot")
    if nearby(town,point,point["space_id"]):
        return True
    actor = town.actors[town.dev.player]
    plan = town.s["rooms"].get(actor["space_id"],{})
    return plan.get("kind")=="warehouse" and any(
        p["design"] in ("rack","stock","goods") and nearby(town,town.dev.entities[k],actor["space_id"])
        for k,p in plan["fixtures"].items())


def at_yard(town, key):
    yard = town.s["outdoors"]["yards"].get(key)
    return bool(yard and nearby(town,dict(yard,footprint=[yard["w"],yard["h"]])))


def drop(town, yard=""):
    out, dev = town.s["outdoors"], town.dev
    actor = town.actors[dev.player]
    if actor["space_id"] != town.rid:
        raise Rejected("请在户外放下物资。")
    x,y = actor["x"],actor["y"]
    if yard:
        if not at_yard(town,yard):
            raise Rejected("请靠近中转场。")
        x,y = dev.nodes[yard]
    heavy, bag = out["heavy"],out["pack"]
    if heavy and (not yard or heavy["item"]==yard):
        put(town,x,y,heavy["item"],heavy["quantity"],heavy=True,yard=yard,collect=bool(yard))
        out["heavy"] = {}
    elif yard and bag.get(yard):
        put(town,x,y,yard,bag.pop(yard),yard=yard,collect=True)
    elif not yard and bag:
        for k,n in bag.items():
            put(town,x,y,k,n)
        bag.clear()
    else:
        raise Rejected("没有对应的物资可以放下。")
    dev.note("物资已放在中转场，等镇民运回。" if yard else "已放在脚边。可按 E 拾取，按 F 安排搬运。")


def credit(town, item, qty, aid):
    from .development import GOODS
    town.dev.stock[item] += qty
    council.record(town.s,"gather",f"{GOODS[item]} ×{qty} 入库",key=item,actor=aid,milestone="gather:"+item)
    if item in ("wood","stone","grain"):
        profiles.accomplished(town,aid,"farm" if item=="grain" else item)


def deposit(town):
    from .development import GOODS
    if not at_depot(town):
        raise Rejected("请走到堆场或仓库货架旁。")
    out, dev = town.s["outdoors"],town.dev
    bag, heavy = out["pack"],out["heavy"]
    done = []
    for item,amt in ([(heavy["item"],heavy["quantity"])] if heavy else []) + list(bag.items()):
        room = dev.capacity-dev.stock[item]-dev.reserved_space(item)
        amount = min(amt,room)
        if amount<=0:
            continue
        if heavy and heavy["item"]==item:
            heavy["quantity"] -= amount
            if not heavy["quantity"]:
                heavy.clear()
        else:
            remove(bag,item,amount)
        credit(town,item,amount,dev.player)
        done.append(GOODS[item]+" +"+str(amount))
    if not done:
        raise Rejected("库位已满，物资还在身上。" if bag or heavy else "身上没有待交的物资。")
    dev.note("已入库　"+"　".join(done)+(" · 剩余仍随身携带" if bag or heavy else ""))


def pickup(town, key):
    from .development import GOODS
    out = town.s["outdoors"]
    pile = out["piles"].get(key)
    if not pile or not nearby(town,pile):
        raise Rejected("请靠近地上的物资。")
    if claim(town,"pile",key):
        raise Rejected("镇民正在来取这批物资。")
    old = pile["quantity"]
    rest = receive(out,pile["item"],old,pile["heavy"])
    if rest == old:
        raise Rejected("负重已满。按 G 放下，或按 F 安排镇民搬运。")
    if rest:
        pile["quantity"] = rest
    else:
        del out["piles"][key]
    town.dev.note("拾起"+GOODS[pile["item"]]+" ×"+str(old-rest)+(" · 双手搬运" if out["heavy"] else ""))


def craft(town, kind):
    from .development import GOODS
    out, dev = town.s["outdoors"],town.dev
    if kind in ("wood","stone"):
        if not at_yard(town,kind):
            raise Rejected("请到作业场旁扩建。")
        if out["yards"][kind]["level"]>=2:
            raise Rejected("作业场已经扩建。")
        cost = UPGRADE_COST
    elif kind in ("cart","tools"):
        if not (at_depot(town) or any(at_yard(town,k) for k in out["yards"])):
            raise Rejected("请在堆场、仓库或作业场旁制作。")
        if kind=="cart" and out["cart"] or kind=="tools" and out["tools"]>=2:
            raise Rejected("已经制作过了。")
        cost = CART_COST if kind=="cart" else TOOL_COST
    else:
        raise Rejected("没有这样的制作项目。")
    # Workshop projects consume delivered town goods, never a second copy
    # of something still in the mayor's pack or on its way to the depot.
    lack = [f"{GOODS[k]} ×{n-dev.stock[k]}" for k,n in cost.items() if dev.stock[k]<n]
    if lack:
        raise Rejected("仓库还缺"+"、".join(lack)+"。")
    for k,n in cost.items():
        dev.stock[k] -= n
    if kind=="cart":
        out["cart"] = True
        dev.note("手推车做好了。负重增加到 32，能装下整根原木和巨石。")
    elif kind=="tools":
        out["tools"] = 2
        dev.note("工具已改良。采集更快，田里一次可以照料同排三格。")
    else:
        out["yards"][kind]["level"] = 2
        dev.note("作业场已扩建。附近采集更快，工人可在场内卸货，由镇民接运。")


def choose(town, aid, key="", *, requested=False):
    out,dev = town.s["outdoors"],town.dev
    actor = town.actors[aid]
    def rank(k):
        p = out["piles"][k]
        return (not p["collect"],abs(p["x"]-actor["x"])+abs(p["y"]-actor["y"]),k)
    choices = [key] if key else sorted(out["piles"],key=rank)
    for k in choices:
        p = out["piles"].get(k)
        if not p or requested and not p["collect"] or claim(town,"pile",k,aid):
            continue
        item = p["item"]
        room = dev.capacity-dev.stock[item]-dev.reserved_space(item)
        if room>0:
            count = min(p["quantity"],room,12 if out["cart"] else 6)
            return k,p,count
    return "",{},0


def haul_step(town, aid, task):
    from .development import GOODS
    out = town.s["outdoors"]
    selected = out["focus"].get(aid,"")
    target = task.get("pile") or (selected if selected.startswith("load") else "")
    key,p,count = choose(town,aid,target)
    if not key:
        return dict(kind="wait",text="没有待搬物资，或仓库已满")
    return dict(kind="load",target="haul",spot=dict(x=p["x"],y=p["y"],space_id=town.rid),
                pile=key,item=p["item"],quantity=count,label="搬运",text=f'拾取{GOODS[p["item"]]} ×{count}')


def haul(town, aid, task):
    d = town.dev
    step = haul_step(town,aid,task)
    if step["kind"]=="wait":
        d.complete(aid,step["text"])
        return False
    task.update(pile=step["pile"])
    if d.walk(aid,step["spot"],step["text"]):
        piles = town.s["outdoors"]["piles"]
        p = piles[step["pile"]]
        p["quantity"] -= step["quantity"]
        if not p["quantity"]:
            del piles[step["pile"]]
        task.update(phase="return",item=step["item"],quantity=step["quantity"])
    return True
