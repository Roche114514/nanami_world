"""Each field cell owns its seed, moisture and ripening minute.

The original camp story can still be played and handed over mid-task.
Touching a plot directly moves it to regular cultivation without resetting it.
"""
from . import cargo, landscape
from .state import Rejected, integer

WATER = 16
GROW = 120
VERBS = {"grass":"till","tilled":"sow","cut":"sow","sown":"water"}
LABEL = dict(till="翻土",sow="播种",water="浇水",harvest="收麦",draw="装水",buy="补麦种")


def garden_busy(town):
    return bool(town.s["village"]["camp"].get("task"))


def set_water(s, amount):
    s["outdoors"]["water"] = amount
    c = s["village"]["camp"]
    if c:
        c["bucket"] = bool(amount)


def story(town, key):
    out = town.s.get("outdoors")
    if not out:
        return
    c = town.s["village"]["camp"]
    bed = out["beds"]["garden"]
    if key in ("sow","soup"):
        out["seeds"] = 0
    if key in ("sow","water","harvest"):
        landscape.first_wheat(bed,c["plot"] if key=="sow" else "wet" if key=="water" else "cut",c["ripe"])
    if key=="water":
        set_water(town.s,0)


def action(cell, minute):
    if cell["stage"]=="wet":
        return "harvest" if cell["ripe"]<=minute else ""
    return VERBS[cell["stage"]]


def plot_point(town, bed, index):
    return dict(space_id=town.rid,x=bed["x"]+index%bed["w"],y=bed["y"]+index//bed["w"])


def begin(town, key):
    if key=="garden":
        c = town.s["village"]["camp"]
        if not c["choice"]:
            c["choice"] = "skip"
        town.s["outdoors"]["beds"][key]["hands"] = True


def sync(town):
    out = town.s["outdoors"]
    garden = out["beds"].get("garden")
    if garden and garden.get("hands"):
        c = town.s["village"]["camp"]
        c["seed"] = bool(out["seeds"])
        cells = garden["cells"]
        ripe = [r["ripe"] for r in cells if r["stage"]=="wet"]
        c["ripe"] = min(ripe,default=0)
        c["plot"] = ("watered" if ripe else "sown" if any(r["stage"]=="sown" for r in cells) else
                     "harvested" if any(r["stage"]=="cut" for r in cells) else "empty")
    if "farm" in out["beds"]:
        town.dev.d["crop"] = min((cell["ripe"] for k,bed in out["beds"].items() if k!="garden"
                                  for cell in bed["cells"] if cell["ripe"]),default=0)


def rain(town):
    if town.s["weather"]["current"]!="rain":
        return
    changed = False
    for key,bed in town.s["outdoors"]["beds"].items():
        # The first story crop has an overnight rest. Once taken over by
        # hand, or after the first watering, it follows the same rules.
        if key=="garden" and (garden_busy(town) or not bed.get("hands")):
            continue
        for cell in bed["cells"]:
            if cell["stage"]=="sown":
                cell.update(stage="wet",ripe=town.minute+GROW)
                changed = True
    if changed:
        sync(town)
        town.dev.d["changes"] += 1


def apply(town, key, cell, verb, *, hand):
    out = town.s["outdoors"]
    if verb=="till":
        cell.update(stage="tilled",ripe=0)
    elif verb=="sow":
        if key=="garden":
            out["seeds"] -= 1
        cell.update(stage="sown",ripe=0)
        if town.s["weather"]["current"]=="rain":
            cell.update(stage="wet",ripe=town.minute+GROW)
    elif verb=="water":
        if hand:
            set_water(town.s,out["water"]-1)
        cell.update(stage="wet",ripe=town.minute+GROW)
    elif verb=="harvest":
        cell.update(stage="cut",ripe=0)
        if hand:
            cargo.receive(out,"grain",1)


def tend(town, key, args):
    out = town.s["outdoors"]
    bed = out["beds"].get(key)
    if not bed or key=="garden" and garden_busy(town):
        raise Rejected("这畦田正在忙，请先完成或交接手上的活。")
    index = integer(args.get("index"),0,len(bed["cells"])-1)
    if not cargo.nearby(town,plot_point(town,bed,index)):
        raise Rejected("请靠近要照料的那格田。")
    if cargo.claim(town,"bed",key):
        raise Rejected("镇民正在照料这畦田。按 F 可查看或取消委派。")
    verb = args.get("verb")
    if verb=="buy":
        if key!="garden" or out["seeds"] or action(bed["cells"][index],town.minute)!="sow":
            raise Rejected("这里暂时不用补种。")
        town.pay("camp","seed",4)
        out["seeds"] = 9
        begin(town,key)
        sync(town)
        town.dev.note("已用 4 G 购入 9 粒麦种。按 E 播种。")
        return
    if not verb or action(bed["cells"][index],town.minute)!=verb:
        raise Rejected("这格田的状态已改变。")
    indices = [index]
    if out["tools"]>1:
        indices.extend(i for i in (index-1,index+1) if i//bed["w"]==index//bed["w"])
    count = 0
    for i in indices:
        cell = bed["cells"][i]
        if action(cell,town.minute)!=verb:
            continue
        if verb=="sow" and key=="garden" and not out["seeds"] or verb=="water" and not out["water"]:
            break
        begin(town,key)
        apply(town,key,cell,verb,hand=True)
        count += 1
    if not count:
        raise Rejected("请到水井、河边或农舍补水。" if verb=="water" else "麦种不足，4 G 可补 9 粒。")
    sync(town)
    town.dev.note(("小麦 +"+str(count)+" 已放入背包" if verb=="harvest" else LABEL[verb]+f" ×{count}")+
                  (" · 两小时后成熟" if verb=="water" else ""))


def fill(town):
    out = town.s["outdoors"]
    actor = town.actors[town.dev.player]
    sid = actor["space_id"]
    allowed = False
    if sid==town.rid:
        well = town.dev.nodes.get("well")
        allowed = bool(well and cargo.nearby(town,dict(x=well[0],y=well[1])))
        if not allowed:
            allowed = any(e["space_id"]==sid and e["z"]==0 and "well" in e["tags"] and cargo.nearby(town,e)
                          for e in town.dev.entities.values())
        sp = town.engine._world["spaces"][sid]
        allowed |= any(sp["tiles"].get(f'{actor["x"]+dx},{actor["y"]+dy}')=="water"
                       for dx in (-1,0,1) for dy in (-1,0,1))
        for key,b in out["beds"].items():
            if key!="garden" and cargo.nearby(town,dict(b,footprint=[b["w"],b["h"]])):
                allowed = True   # The farm has an irrigation channel.
    elif "farm" in town.dev.built:
        allowed = cargo.nearby(town,town.dev.point("farm"),town.dev.built["farm"]["space_id"])
    if not allowed or out["water"]==WATER:
        raise Rejected("水壶已满。" if allowed else "请走到水井、河边或农舍水渠旁。")
    set_water(town.s,WATER)
    town.dev.note("水壶已装满 · 可浇 16 格")


def step(town, aid, job, task):
    d,out = town.dev,town.s["outdoors"]
    key = task.get("bed") or out["focus"].get(aid)
    if not key and job=="farm" and "south" in out["beds"]:
        # Pick ripe wheat before starting a new batch. Leave an untouched
        # second row available to the player or a separately named worker.
        key = next((k for k in ("farm","south") if not cargo.claim(town,"bed",k,aid)
                    and any(action(c,town.minute)=="harvest" for c in out["beds"][k]["cells"])),None)
    key = key or job
    if key not in out["beds"] or (job=="garden")!=(key=="garden"):
        key = job
    if (job=="garden" and garden_busy(town)) or cargo.claim(town,"bed",key,aid):
        return dict(kind="wait",text="这畦田已有镇民照料")
    bed = out["beds"][key]
    cells = bed["cells"]
    now = town.minute
    actions = [action(cell,now) for cell in cells]
    wet = [r["ripe"] for r in cells if r["ripe"]]
    room = d.capacity-d.stock["grain"]-d.reserved_space("grain")
    assigned = d.helping(aid) or out["focus"].get(aid)==key
    if room<=0 or aid!=d.player and not assigned and d.stock["grain"]>=d.d["goal"]["grain"]:
        return dict(kind="wait",text="小麦库存已满" if room<=0 else "小麦已达到库存目标")
    if "harvest" in actions:
        verb = "harvest"
    elif "water" in actions and (wet or "sow" not in actions and "till" not in actions):
        verb = "water"
    elif "till" in actions:
        verb = "till"
    elif "sow" in actions:
        verb = "sow"
    elif wet:
        return dict(kind="wait",text=f"麦子还有 {min(wet)-now} 分钟成熟")
    else:
        verb = "water"
    if job=="garden" and verb=="sow" and not out["seeds"]:
        verb = "water" if "water" in actions else "buy"
        if verb=="buy":
            if wet:
                return dict(kind="wait",text=f"麦子还有 {min(wet)-now} 分钟成熟")
            return dict(kind="wait",text="请先到田边花 4 G 补麦种")
    if verb=="water" and not task.get("water") and job=="garden":
        return dict(kind="work",target="well",label="打水",text="去井边打水",bed=key,verb="draw",
                    duration=3,spent=task.get("spent",0),quantity=0)
    indices = [i for i,a in enumerate(actions) if a==verb]
    grouped = aid==d.player and d.d["manual"]
    if grouped:
        # The guided one-batch action works from the centre of the row.
        # A direct E on a cell always uses tend() above.
        i = bed["w"]//2-1+bed["w"]*(bed["h"]//2)
    elif verb=="harvest":
        i = indices[min(len(indices)-1,task.get("spent",0)*len(indices)//12)]
    else:
        i = indices[0]
    duration = 12 if verb=="harvest" else (6 if grouped else 1)
    return dict(kind="work",target=job,spot=plot_point(town,bed,i),item="grain",bed=key,verb=verb,
                label=LABEL[verb],text="去田里"+LABEL[verb],quantity=min(len(indices),room) if verb=="harvest" else 0,
                duration=duration,spent=task.get("spent",0))


def work(town,aid,job,task):
    d,out = town.dev,town.s["outdoors"]
    current = step(town,aid,job,task)
    if current["kind"]=="wait":
        if aid==d.player and not d.d["manual"] and "分钟成熟" in current["text"]:
            d.set_activity(aid,current["text"])
            return False
        d.complete(aid,current["text"])
        return False
    key,verb = current["bed"],current["verb"]
    begin(town,key)
    task.update(bed=key)
    if task.get("verb") not in (None,verb):
        task["spent"] = 0
    task["verb"] = verb
    if not d.walk(aid,current.get("spot") or current["target"],current["label"]):
        return True
    task["spent"] += 1
    task["last_work"] = town.minute
    if task["spent"]<current["duration"]:
        return True
    task["spent"] = 0
    if verb=="draw":
        task["water"] = True
        return True
    bed = out["beds"][key]
    count = 0
    for cell in bed["cells"]:
        if action(cell,town.minute)!=verb:
            continue
        if verb=="sow" and key=="garden" and not out["seeds"]:
            break
        apply(town,key,cell,verb,hand=False)
        count += 1
        if verb=="harvest" and count>=current["quantity"] or verb!="harvest" and current["duration"]==1:
            break
    sync(town)
    if verb=="harvest":
        task.update(item="grain",quantity=count,phase="return")
    elif all(c["stage"]=="wet" for c in bed["cells"]):
        d.note("浇灌完成，两小时后可以收麦")
        if d.helping(aid) or aid==d.player and d.d["manual"]:
            d.complete(aid,"播种浇灌完成，两小时后可以收麦")
    return True
