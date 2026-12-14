"""Shared resource nodes, strikes and recovery for the mayor and workers."""
from . import cargo, landscape
from .landscape import RESOURCES, HEAVY
from .state import Rejected, integer

LABEL = dict(wood="木材",stone="石料")
ACTION = dict(wood="伐木",stone="采石")


def dawn(minute, days=1):
    return (minute-360)//1440*1440 + 360 + days*1440


def renew(town):
    out, world = town.s["outdoors"], town.engine._world
    tiles = world["spaces"][town.rid]["tiles"]
    occupied = {(a["x"],a["y"]) for a in town.actors.values() if a["space_id"]==town.rid}
    occupied.update(landscape.reserved(out))
    for key,e in world["entities"].items():
        if e["space_id"]==town.rid and e["z"]==0 and key not in out["nodes"]:
            occupied.update(town.engine._entity_cells(e))
    for key,r in list(out["nodes"].items()):
        if not r["due"] or r["due"]>town.minute or not occupied.isdisjoint(landscape.area(r)):
            continue
        pos = f'{r["x"]},{r["y"]}'
        if not r.get("native") and tiles.get(pos) not in landscape.SOIL:
            # An edited street or new paving takes precedence over regrowth.
            del out["nodes"][key]
            town.dev.d["changes"] += 1
            continue
        r.update(cut=0,due=0)
        if town.engine._town_walk_index is not None:
            town.engine._town_walk_index.pop("outdoors",None)
        if r.get("native"):
            world["entities"][key]["solid"] = True
        if r.get("edge"):
            tiles[pos] = "wildwood"
        town.dev.d["changes"] += 1


def clear(town, key, row):
    kind = row["kind"]
    row.update(cut=0,due=dawn(town.minute,RESOURCES[kind][3]))
    if town.engine._town_walk_index is not None:
        town.engine._town_walk_index.pop("outdoors",None)
    if row.get("native"):
        town.dev.entities[key]["solid"] = False
    if row.get("edge"):
        town.engine._world["spaces"][town.rid]["tiles"][f'{row["x"]},{row["y"]}'] = "grass"


def improved(town, job, node):
    yard = town.s["outdoors"]["yards"].get(job)
    if not yard or yard["level"]==1:
        return False
    x,y = town.dev.nodes[job]
    return max(abs(node["x"]-x),abs(node["y"]-y))<=12


def resolve(town, key):
    """Materialise a dense forest cell on its first strike or assignment."""
    out = town.s["outdoors"]
    if key in out["nodes"]:
        return out["nodes"][key]
    if key.startswith("edge/") and len(key)<=20:
        parts = key.split("/")
        if len(parts)==3 and all(v.isdecimal() for v in parts[1:]):
            sp = town.engine._world["spaces"][town.rid]
            x = integer(int(parts[1]),0,sp["width"]-1)
            y = integer(int(parts[2]),0,sp["height"]-1)
            if key==f"edge/{x}/{y}" and sp["tiles"].get(f"{x},{y}")=="wildwood":
                landscape.plant(out,key,x,y,"pine",edge=True)
                return out["nodes"][key]


def strike(town, key, args):
    out = town.s["outdoors"]
    r = resolve(town,key)
    if not r or not cargo.nearby(town,dict(r,footprint=[r.get("w",1),r.get("h",1)])):
        raise Rejected("请走到树干或岩石旁。")
    if cargo.claim(town,"resource",key):
        raise Rejected("有人在这里作业，请换一处。")
    kind = r["kind"]
    item, qty, hits, _ = RESOURCES[kind]
    if args.get("verb")=="replant":
        if item!="wood" or not r["due"] or kind=="branch" or r["due"]<=dawn(town.minute):
            raise Rejected("这处不需要再补种。")
        r["due"] = dawn(town.minute)
        town.dev.note("已补种树苗，明早长成。")
        return
    if r["due"] or integer(args.get("cut"),0,hits-1)!=r["cut"]:
        raise Rejected("采集点有变化，请重新靠近。")
    r["cut"] += 2 if out["tools"]>1 or improved(town,item,r) else 1
    if r["cut"]<hits:
        return
    clear(town,key,r)
    heavy = kind in HEAVY
    rest = cargo.receive(out,item,qty,heavy)
    if rest:
        cargo.put(town,r["x"],r["y"],item,rest,heavy=heavy)
    title = "原木" if kind=="timber" else "巨石" if kind=="boulder" else LABEL[item]
    message = (title+" ×"+str(qty-rest)+(" · 双手搬运" if out["heavy"] else " 已收进背包")) if qty>rest else ""
    if rest:
        message += ("　" if message else "")+f"{LABEL[item]} ×{rest} 留在地面，可按 F 安排搬运"
    town.dev.note(message)


def choose(town, aid, job, task):
    out = town.s["outdoors"]
    selected = out["focus"].get(aid)
    preferred = task.get("resource") or (selected if selected in out["nodes"] and
        RESOURCES[out["nodes"][selected]["kind"]][0]==job else "")
    nodes = out["nodes"]
    u,v = town.dev.nodes[job]
    def score(entry):
        key,r = entry
        return (r["kind"] in HEAVY, abs(r["x"]-u)+abs(r["y"]-v),r["y"],r["x"])
    taken = {t.get("resource") for a,t in town.dev.jobs.items() if aid!=a and t["phase"]=="start"}
    taken.update(k for a,k in out["focus"].items() if a!=aid)
    if preferred:
        r = nodes.get(preferred)
        if (r and not r["due"] and preferred not in taken and RESOURCES[r["kind"]][0]==job
                and r.get("retry",0)<=town.minute):
            return preferred,r
        return "",{}
    return min(((k,n) for k,n in nodes.items() if not n["due"] and not n["cut"]
                and k not in taken and RESOURCES[n["kind"]][0]==job and RESOURCES[n["kind"]][1]>1
                and n.get("retry",0)<=town.minute),key=score,default=("",{}))


def step(town, aid, job, task):
    d = town.dev
    room = d.capacity-d.stock[job]-d.reserved_space(job)
    if room<=0:
        return dict(kind="wait",text=LABEL[job]+"已满仓")
    key,r = choose(town,aid,job,task)
    if not key:
        return dict(kind="wait",text="附近没有可采的资源，等清晨再来")
    label = ACTION[job]
    minutes = 8 if improved(town,job,r) else 12
    hits = RESOURCES[r["kind"]][2]
    minutes = 1 if hits==1 else max(1,(minutes*(hits-r["cut"])+hits-1)//hits)
    qty = min(4,room,RESOURCES[r["kind"]][1])
    return dict(kind="work",target=job,resource=key,spot=dict(space_id=town.rid,x=r["x"],y=r["y"],
                footprint=[r.get("w",1),r.get("h",1)]),label=label,item=job,quantity=qty,
                duration=minutes,spent=task.get("spent",0),text="去"+("树旁伐木" if job=="wood" else "岩石旁采石"))


def work(town, aid, job, task):
    d = town.dev
    step0 = step(town,aid,job,task)
    if step0["kind"]=="wait":
        d.complete(aid,step0["text"])
        return False
    key = step0["resource"]
    if task.get("resource") not in (None,key):
        task["spent"] = 0
    task["resource"] = key
    node = town.s["outdoors"]["nodes"][key]
    if not d.walk(aid,step0["spot"],step0["label"]):
        if aid!=d.player or not d.d["manual"]:
            activity = d.d["activity"] if aid==d.player else town.people[aid]["activity"]
            if "受阻" in activity:
                node["retry"] = town.minute+30
                task.pop("resource",None)
        return True
    task["spent"] += 1
    if task["spent"]>=step0["duration"]:
        clear(town,key,node)
        qty = step0["quantity"]
        extra = RESOURCES[node["kind"]][1]-qty
        if extra:
            cargo.put(town,node["x"],node["y"],job,extra,collect=True)
        task.update(item=job,quantity=qty,phase="return")
        if aid!=d.player and improved(town,job,node):
            task["via"] = job
    return True
