"""Map commands run inside the town's revision-checked, rollback-safe commit."""
from . import cargo, fields, harvest, landscape, production
from .state import Rejected, integer

ACTIONS = ("field_action","gather_node","cargo","start_work","workshop")


def view(town):
    out = town.s["outdoors"]
    d = town.dev
    targets = {key:{k:v for k,v in d.point(key).items() if k in ("space_id","x","y","footprint")}
               for key in ("depot",*d.built)}
    beds = {key:fields.step(town,d.player,"garden" if key=="garden" else "farm",{"bed":key})
            for key in out["beds"]}
    keep, obstacles, trees = landscape.planning_cells(town.s)
    return dict(out, targets=targets,bed_work=beds,weight=cargo.weight(out),limit=cargo.LIMIT*(2 if out["cart"] else 1),
                no_build=sorted(keep),obstacles=sorted(obstacles),field_trees=sorted(trees),
                resources=landscape.RESOURCES,costs=dict(cart=cargo.CART_COST,tools=cargo.TOOL_COST,
                yard=cargo.UPGRADE_COST),available={k:d.capacity-d.stock[k]-d.reserved_space(k) for k in d.stock},
                water_limit=fields.WATER, grow=fields.GROW)


def focus(town, aid, job, args):
    """Bind a dispatch to a particular tree, plot or pile, if selected."""
    target = args.get("focus")
    out = town.s["outdoors"]
    if not target:
        return
    if not isinstance(target,str):
        raise Rejected("请重新选择作业点。")
    previous = out["focus"].get(aid)
    if previous and previous!=target:
        raise Rejected("请先结束原来的委派，再选择另一处。")
    if job in ("farm","garden"):
        if target not in out["beds"] or (job=="garden")!=(target=="garden"):
            raise Rejected("请选择一畦麦田。")
        if cargo.claim(town,"bed",target,aid):
            raise Rejected("已有镇民照料这一畦。")
    elif job in ("wood","stone"):
        node = harvest.resolve(town,target)
        if (not node or node["due"] or landscape.RESOURCES[node["kind"]][0]!=job
                or cargo.claim(town,"resource",target,aid)):
            raise Rejected("请重新选择采集点。")
    elif job=="haul":
        if target not in out["piles"] or cargo.claim(town,"pile",target,aid):
            raise Rejected("物资已被取走或有人接手。")
    else:
        raise Rejected("请重新选择工作。")
    current = town.dev.jobs.get(aid,{})
    if current.get("job")==job and current.get("phase")=="start" and target not in (
            current.get("bed"),current.get("pile"),current.get("resource")):
        town.dev.abandon(aid)
    out["focus"][aid] = target


def command(town, op, args):
    from .development import SITE_JOBS, RECIPES
    d, out = town.dev,town.s.get("outdoors")
    if not out:
        raise Rejected("请先开启小镇居民自治。")
    actor = town.actors[d.player]
    if not town.life.active(d.player) or args.get("room")!=actor["space_id"]:
        raise Rejected("请在当前场景重新选择。")
    key = args.get("target","")
    verb = args.get("verb","")
    if not isinstance(key,str) or not isinstance(verb,str):
        raise Rejected("请重新选择目标。")
    if (town.s["village"]["camp"].get("task",{}).get("actor")==d.player or
            d.d["mayor"] or d.player in d.jobs or actor.get("holding_id")):
        raise Rejected("请先放下手里的东西或结束当前工作。")
    if out["heavy"] and not (op=="cargo" and verb in ("drop","deposit","unload","collect")):
        raise Rejected("双手正在搬运。按 G 放下，或到堆场交货。")
    if op=="gather_node":
        if verb not in ("strike","replant"):
            raise Rejected("请重新选择采集方式。")
        harvest.strike(town,key,args)
    elif op=="field_action":
        if verb=="fill":
            fields.fill(town)
        else:
            fields.tend(town,key,args)
    elif op=="workshop":
        cargo.craft(town,key)
    elif op=="cargo":
        if verb=="deposit":
            cargo.deposit(town)
        elif verb=="drop":
            cargo.drop(town)
        elif verb=="unload" and key in ("wood","stone"):
            cargo.drop(town,key)
        elif verb=="pickup":
            cargo.pickup(town,key)
        elif verb=="collect" and key in out["piles"]:
            out["piles"][key]["collect"] = True
            d.note("已标记为待搬运。自由接活的镇民会来取货。")
        else:
            raise Rejected("请重新选择物资。")
    elif op=="start_work":
        if key not in (*SITE_JOBS,"build") or not d.job_allowed(key):
            raise Rejected("请重新选择已开放的设备。")
        if key=="build" and not d.d["project"]:
            raise Rejected("工程已结束。")
        if key in (*RECIPES,"kitchen"):
            station = d.point("stove" if key=="kitchen" else key)
            if not cargo.nearby(town,station,station["space_id"]):
                raise Rejected("请靠近生产设备。")
        d.command("mayor",key,dict(manual=True))
        focus(town,d.player,key,args)
        if key in (*RECIPES,"kitchen") and production.start_from_bag(town,key):
            return
        if key!="build":
            step = d.production_step(d.player,key,{})
            if step["kind"]=="wait":
                raise Rejected(step["text"]+"。")
            task = d.jobs[d.player] = dict(job=key,phase="start",spent=0)
            for field in ("resource","bed","pile"):
                if field in step:
                    task[field] = step[field]


def validate(world, rid, s):
    out = s["outdoors"]
    if out["version"]!=1 or type(out["cart"])!=bool:
        raise ValueError("户外作业记录版本异常")
    integer(out["serial"])
    integer(out["water"],0,fields.WATER)
    integer(out["seeds"],0,9)
    integer(out["tools"],1,2)
    sp = world["spaces"][rid]
    def check(row):
        w,h = integer(row.get("w",1),1,8),integer(row.get("h",1),1,8)
        integer(row["x"],0,sp["width"]-w)
        integer(row["y"],0,sp["height"]-h)
    for item,amount in out["pack"].items():
        if item not in cargo.MATERIALS:
            raise ValueError("未知随身物资")
        integer(amount,1)
    if cargo.weight(out)>cargo.LIMIT*(2 if out["cart"] else 1):
        raise ValueError("背包超重")
    if out["heavy"]:
        if out["heavy"]["item"] not in ("wood","stone"):
            raise ValueError("搬运物品无效")
        integer(out["heavy"]["quantity"],1,6)
    for p in out["piles"].values():
        check(p)
        if (p["item"] not in cargo.MATERIALS or p["yard"] not in ("","wood","stone")
                or type(p["heavy"])!=bool or type(p["collect"])!=bool):
            raise ValueError("地面物资异常")
        integer(p["quantity"],1)
    for key,n in out["nodes"].items():
        check(n)
        kind = n["kind"]
        if kind not in landscape.RESOURCES:
            raise ValueError("采集种类无效")
        integer(n["cut"],0,landscape.RESOURCES[kind][2]-1)
        integer(n["due"])
        if n.get("native"):
            e = world["entities"].get(key)
            if (not e or e["space_id"]!=rid or e["x"]!=n["x"] or e["y"]!=n["y"]
                    or "tree" not in e["tags"]):
                raise ValueError("林木位置不符")
    for k,row in out["yards"].items():
        check(row)
        if k not in ("wood","stone"):
            raise ValueError("作业场登记异常")
        integer(row["level"],1,2)
    for k,b in out["beds"].items():
        check(b)
        if k not in ("garden","farm","south") or len(b["cells"])!=b["w"]*b["h"]:
            raise ValueError("田畦面积异常")
        for c in b["cells"]:
            if c["stage"] not in (*fields.VERBS,"wet") or bool(integer(c["ripe"]))!=(c["stage"]=="wet"):
                raise ValueError("麦苗生长记录异常")
    tasks = s["development"]["tasks"]
    used = {}
    for aid,key in out["focus"].items():
        if (aid not in world["actors"] or not isinstance(key,str) or key in used or
                key not in out["beds"] and key not in out["nodes"] and key not in out["piles"]
                and not (tasks.get(aid,{}).get("phase")=="return" and tasks[aid].get("pile")==key)):
            raise ValueError("委派目标异常")
        used[key] = aid
    for field,table in (("resource","nodes"),("pile","piles"),("bed","beds")):
        for aid,task in tasks.items():
            if task["phase"]=="start" and field in task:
                value = task[field]
                if not isinstance(value,str) or value not in out[table] or used.get(value,aid)!=aid:
                    raise ValueError("作业目标冲突")
                used[value] = aid
