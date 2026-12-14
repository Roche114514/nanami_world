"""One load / process / return cycle for kitchens and craft workshops."""
from . import cargo
from .state import Rejected


def recipe(job):
    from .development import RECIPES
    return ("grain",2,"meal",4,15) if job=="kitchen" else RECIPES[job]


def step(town, aid, job, task, manual=False):
    from .development import GOODS, WORK, PLANS
    d = town.dev
    src,amount,product,count,minutes = recipe(job)
    name = PLANS[job]["name"]
    label = WORK[job]
    stove = job=="kitchen"
    if task.get("phase") in ("make","cook"):
        return dict(kind="work",target="stove" if stove else job,text="在"+name+label,label=label,
                    duration=12 if stove and d.specialist(aid,job) else minutes,
                    spent=task.get("spent",0),quantity=count,item=product)
    pending = d.stock[product]+d.reserved_space(product)
    if pending+count>d.capacity:
        return dict(kind="wait",text=f"{GOODS[product]}还缺 {pending+count-d.capacity} 个库位")
    if pending>=d.d["goal"][product] and not manual:
        return dict(kind="wait",text=GOODS[product]+"已达到库存目标")
    running = next((a for a,t in d.jobs.items() if a!=aid and t["job"]==job and t["phase"] in ("make","cook")),None)
    if running:
        who = town.actors[running]["name"]
        return dict(kind="wait",text=who+"正在"+label)
    if d.stock[src]<amount:
        return dict(kind="wait",text=f'还缺{GOODS[src]} ×{amount-d.stock[src]}',short=src,need=amount-d.stock[src])
    return dict(kind="load",target="depot",text="去"+("仓库" if "warehouse" in d.built else "堆场")+
                "取"+GOODS[src]+" ×"+str(amount),label=label,item=product,quantity=count)


def start_from_bag(town, job):
    """At the machine the mayor may use their own undelivered materials."""
    d = town.dev
    src,amount,product,count,_ = recipe(job)
    bag = town.s["outdoors"]["pack"]
    if bag.get(src,0)<amount:
        return False
    status = step(town,d.player,job,{},manual=True)
    if status["kind"]=="wait" and not status.get("short"):
        raise Rejected(status["text"]+"。")
    # Cancelling before completion restores the same personal materials.
    cargo.remove(bag,src,amount)
    d.jobs[d.player] = dict(job=job,phase="cook" if job=="kitchen" else "make",
                            item=src,quantity=amount,spent=0,from_bag=True)
    return True


def work(town, aid, job, task):
    d = town.dev
    current = step(town,aid,job,task,manual=aid==d.player and d.d["manual"])
    if current["kind"]=="wait":
        if d.helping(aid) or aid==d.player and d.d["manual"]:
            d.complete(aid,current["text"])
        else:
            d.set_activity(aid,current["text"])
        return False
    if not d.walk(aid,current["target"],current["text"]):
        return True
    src,amount,product,count,_ = recipe(job)
    if current["kind"]=="load":
        d.stock[src] -= amount
        task.update(phase="cook" if job=="kitchen" else "make",item=src,quantity=amount)
    else:
        task["spent"] += 2 if job!="kitchen" and d.specialist(aid,job) else 1
        if task["spent"]>=current["duration"]:
            task.update(phase="return",item=product,quantity=count)
    return True
