"""Physical supply, construction and town contracts for the three valley starts."""
from ..tycoon_site import Commute
from . import council, district, planning, interiors, housing, rooms, profiles, landscape, fields, harvest, cargo, production
from .economy import account_day, transfer
from .state import Rejected, integer

RAW = dict(wood="木材", stone="石料", grain="小麦", meal="热饭")
GOODS = dict(**RAW, flour="面粉", bread="面包", board="木板", chair="家具")
# Source, units, output, units, minutes at the workstation.
RECIPES = dict(mill=("grain", 4, "flour", 4, 13), bakery=("flour", 2, "bread", 6, 18),
               sawmill=("wood", 4, "board", 4, 15), furniture=("board", 2, "chair", 2, 24))
WORK = dict(build="施工", wood="伐木", stone="采石", farm="种麦", kitchen="做饭", trade="送货", garden="照料小田", haul="搬运",
            mill="磨粉", bakery="烤面包", sawmill="锯板", furniture="打家具")
FIELD_JOBS = ("wood", "stone", "farm", "kitchen")
SITE_JOBS = (*FIELD_JOBS, *RECIPES, "garden", "haul")
SITES = dict(hut=("林间木屋", 240, 6, 2, 30), farm=("麦田农舍", 300, 4, 2, 24),
             warehouse=("物资仓库", 350, 6, 4, 35), kitchen=("小镇食堂", 420, 6, 4, 40),
             market=("贸易站", 480, 8, 4, 40), cafe=("咖啡馆", 1200, 6, 4, 40),
             arcade=("游戏厅", 1500, 8, 6, 45), studio=("创作工坊", 720, 6, 4, 45),
             hall=("星光剧场", 980, 8, 6, 55), mill=("风车磨坊", 280, 4, 2, 26),
             bakery=("麦香面包房", 360, 5, 3, 32), sawmill=("林场锯木坊", 260, 4, 2, 24),
             furniture=("榉木家具铺", 380, 6, 2, 35))
PLANS = {k: dict(name=n, build=g, wood=w, stone=s, work=t) for k,(n,g,w,s,t) in SITES.items()}
# The roadside buyer always accepts one raw-material order. High-value food needs a trade post.
CONTRACTS = dict(wood=(4, 100), stone=(4, 120), grain=(6, 250), meal=(6, 400),
                 flour=(4, 210), bread=(6, 280), board=(4, 140), chair=(2, 245))
NODES = dict(wood=(26,28), stone=(37,28), trade=(27,25), depot=(30,21))


def initialize(state, start, lamp):
    if start not in ("wilderness", "settlement", "grown"):
        raise Rejected("请选择开局方式。")
    solo = start == "wilderness"
    state["development"] = dict(start=start, lamp=lamp, changes=0, built={}, huts=[], project={},
                                stock=dict(wood=6 if solo else 20, stone=2 if solo else 16,
                                           grain=0 if solo else 6, meal=4 if start == "grown" else 0),
                                roles={}, tasks={}, attendance={}, crop=0, sold=[], history=[], council=council.new(),
                                mayor="", manual=False, activity="自由行动", goal=dict(grain=18, meal=12),
                                export="wood", orders=0, meals=0)


def validate_development(world, rid, state):
    d = state["development"]
    council.validate(state)
    people = state["residents"]
    goods = GOODS if state.get("village") else RAW
    if d["start"] not in ("wilderness", "settlement", "grown") or set(d["stock"]) != set(goods):
        raise ValueError("开局或库存异常")
    for n in d["stock"].values():
        integer(n, 0, 80 if "warehouse" in d["built"] else 24)
    for n in ("crop", "orders", "meals", "changes"):
        integer(d[n])
    if set(d["goal"]) != (set(goods) - {"stone", "wood"}):
        raise ValueError("库存目标异常")
    for item in d["goal"]:
        integer(d["goal"][item], 0, 60)
    for a,minutes in d["attendance"].items():
        if a not in people:
            raise ValueError("生产出勤记录无效")
        integer(minutes)
    if set(d["sold"]) - set(goods) or len(set(d["sold"])) != len(d["sold"]) or d["export"] not in goods:
        raise ValueError("外贸订单无效")
    for k,b in d["built"].items():
        if (k not in ("farm", "warehouse", "market", "kitchen", "studio", "hall", *RECIPES)
                or k in RECIPES and not state.get("village") or b["space_id"] != rid+"_"+k
                or world["spaces"][b["space_id"]]["parent_space_id"] != rid
                or world["entities"][b["station"]]["space_id"] != b["space_id"]):
            raise ValueError("生产建筑异常")
    for i,sid in enumerate(d["huts"], 1):
        if sid != rid+"_hut"+str(i) or world["spaces"][sid]["parent_space_id"] != rid:
            raise ValueError("木屋关联异常")
    employed = {b["worker"] for b in state["businesses"].values()}
    if any(a not in people or a in employed or job not in WORK for a,job in d["roles"].items()):
        raise ValueError("生产岗位异常")
    p = d["project"]
    for aid, job in d.get("errands", {}).items():
        if (not state.get("village") or aid not in people or aid in employed or job not in SITE_JOBS
                or job in ("farm", "kitchen", *RECIPES) and job not in d["built"] or aid in p.get("helpers", ())):
            raise ValueError("临时生产委派异常")
    if p:
        spec = PLANS[p["key"]]
        if p["key"] in d["built"] or p["key"] in state["businesses"]:
            raise ValueError("施工记录重复")
        helpers = p.get("helpers", [])
        if (not isinstance(helpers, list) or len(set(helpers)) != len(helpers)
                or any(a not in people or a in employed for a in helpers)):
            raise ValueError("临时施工委派异常")
        integer(p["progress"], 0, spec["work"])
        for item in ("wood", "stone"):
            integer(p["delivered"][item], 0, spec[item])
    for a,task in d["tasks"].items():
        if (a not in people and not world["actors"][a]["is_player"]) or task["job"] not in WORK:
            raise ValueError("运输工单异常")
        phase = task["phase"]
        if (phase not in ("start","carry","return","cook","ship","make")
                or phase == "carry" and (not p or task["job"] != "build" or task["item"] not in ("wood","stone"))
                or phase == "cook" and (task["job"] != "kitchen" or task["item"] != "grain" or task["quantity"] != 2)
                or phase == "make" and (task["job"] not in RECIPES or task["job"] not in d["built"]
                                         or RECIPES[task["job"]][:2] != (task["item"], task["quantity"]))
                or phase == "ship" and (task["job"] != "trade" or CONTRACTS[task["item"]][0] != task["quantity"])
                or (phase == "start") != ("item" not in task)):
            raise ValueError("在途货物与工作不符")
        if task.get("item"):
            if task["item"] not in goods:
                raise ValueError("在途货物无效")
            integer(task["quantity"], 1, 12)


class Development:
    def __init__(self, town, shops):
        self.t, self.s, self.d = town, town.s, town.s["development"]
        self.stock, self.jobs = self.d["stock"], self.d["tasks"]
        self.nodes = district.NODES if self.s.get("district_version") else NODES
        if "outdoors" in self.s:
            self.nodes = dict(self.nodes, **landscape.centres(self.s["outdoors"]))
        camp = self.s.get("village",{}).get("camp")
        if camp:
            self.nodes = dict(self.nodes, **{k:tuple(camp["points"][k]) for k in ("garden","well","fire","cart")})
        self.built = self.d["built"]
        self.player = town.engine.player_actor_id(town.rid)
        self.route = Commute(town.engine, town.rid, self.player)
        self.entities = town.engine._world["entities"]
        self.shops = shops

    def found(self, companion):
        if companion:
            if companion == "local" and self.s.get("village"):
                companion = next((cid for cid, r in housing.candidates(self.t.engine,self.s).items()
                                  if r["source"] == "local"), "")
            row = housing.candidates(self.t.engine, self.s).get(companion) if isinstance(companion, str) else None
            if self.d["start"] != "wilderness" or not row or not (row["source_actor_id"] or self.s.get("village")):
                raise Rejected("请从角色管理中选择一位同行者。")
            housing.recruit(self.t, dict(candidate=companion, bed=next(iter(self.s["beds"]))),
                            "auto" if self.s.get("village") else "wood")
        if self.d["start"] == "grown":
            for key in ("warehouse", "farm", "kitchen", "market", "cafe", "arcade"):
                self.finish(key, self.s["sites"][key])
            for aid,key in zip(self.t.people, ("cafe","arcade","farm","kitchen")):
                if key in self.shops:
                    self.t.post(key, aid)
                else:
                    self.assign(aid, key)
            self.d["export"] = "grain"

    def note(self, message):
        self.d["changes"] += 1
        self.d["history"] = (self.d["history"] + [dict(minute=self.t.minute, text=message)])[-10:]

    def job_allowed(self, key):
        if key in ("garden","haul"):
            return "outdoors" in self.s and (key=="haul" or "garden" in self.s["outdoors"]["beds"])
        return key in WORK and (key not in ("kitchen", "farm", *RECIPES) or key in self.built)

    def helping(self, aid):
        return bool(self.assignment(aid))

    def assignment(self, aid):
        if aid in self.d["project"].get("helpers", ()):
            return "build"
        return self.d.get("errands", {}).get(aid, "")

    def clear_assignment(self, aid):
        if aid in self.d["project"].get("helpers", ()):
            self.d["project"]["helpers"].remove(aid)
        self.d.get("errands", {}).pop(aid, None)
        self.s.get("outdoors",{}).get("focus",{}).pop(aid,None)

    def site_block(self, aid):
        if any(b["worker"] == aid for b in self.t.facilities.values()):
            return "请先为营业岗位换班"
        if self.s["village"]["camp"].get("task", {}).get("actor") == aid:
            return "请先完成营地工作"
        if self.t.actors[aid]["actor_status"] != "active":
            return "暂时无法行动"
        return ""

    def site_duty(self, aid, key, enabled):
        p = self.d["project"]
        if not p or key != p["key"]:
            raise Rejected("请重新选择在建工程。")
        self.work_duty(aid, "build", enabled)

    def work_duty(self, aid, job, enabled):
        if type(enabled) is not bool or job not in (*SITE_JOBS, "build") or not self.job_allowed(job):
            raise Rejected("请选择已开放的工作地点。")
        current = self.assignment(aid)
        if not enabled:
            if current != job:
                raise Rejected("这次委派已经结束。")
            self.clear_assignment(aid)
            self.abandon(aid)
            return
        if current == job:
            return
        if current:
            raise Rejected("请先取消这位镇民手上的委派。")
        reason = self.site_block(aid)
        if reason:
            raise Rejected(reason+"。")
        task = self.jobs.get(aid, {})
        if job in SITE_JOBS:
            step = self.production_step(aid, job, task if task.get("job") == job else {})
            if step["kind"] == "wait":
                raise Rejected(step["text"]+"。")
        # Joining a trip in progress preserves its cargo. Other jobs must
        # return any goods before they can start the new assignment.
        if task.get("job") != job:
            self.abandon(aid)
        if aid not in self.s["village"]["fixed"]:
            self.d["roles"].pop(aid, None)
        if job == "build":
            self.d["project"].setdefault("helpers", []).append(aid)
        else:
            self.d.setdefault("errands", {})[aid] = job
            if "outdoors" in self.s:
                if job=="garden":
                    fields.begin(self.t,job)
                    fields.sync(self.t)
                for field in ("bed","resource","pile"):
                    if step.get(field):
                        self.s["outdoors"]["focus"][aid] = step[field]
                        break

    def site_worker(self, aid):
        from . import initiative
        r = self.t.people[aid]
        task = self.jobs.get(aid, {})
        block = self.site_block(aid)
        status = block or initiative.shift_pause(self.t, aid)
        job = self.assignment(aid)
        if task.get("phase") == "return":
            status = self.return_step(task)["text"]
        elif task.get("phase") in ("cook","make"):
            status = r["activity"]
        elif task.get("phase") == "carry":
            status = "正在运送"+GOODS[task["item"]]
        elif not status and r["task"].get("kind") in ("queue","enjoy","visit","supply","cleanup"):
            status = r["activity"]
        if not status and job:
            step = self.build_step(task) if job=="build" else self.production_step(aid,job,task)
            status = step["text"] if step["kind"] == "wait" or not task else r["activity"]
        return dict(block=block, status=status or "可以接手", job=job)

    def assign(self, aid, key):
        if aid not in self.t.people or any(b["worker"] == aid for b in self.t.facilities.values()):
            raise Rejected("请先解除营业岗位。")
        if key and not self.job_allowed(key):
            raise Rejected("尚无对应的生产设施。")
        self.clear_assignment(aid)
        if key:
            self.d["roles"][aid] = key
        else:
            self.d["roles"].pop(aid, None)
        self.abandon(aid)

    def abandon(self, aid):
        task = self.jobs.get(aid)
        if task and task.get("from_bag") and task["phase"] in ("make","cook"):
            # The unprocessed input was taken from the player's bag at the
            # machine. The bag cannot gain weight during an active shift.
            if cargo.receive(self.s["outdoors"],task["item"],task["quantity"]):
                raise Rejected("请先腾出背包空间。")
            self.jobs.pop(aid)
            return
        if task and task.get("item"):
            # Reassignment never refunds cargo remotely. The carrier must walk it back.
            task["phase"] = "return"
        else:
            self.jobs.pop(aid, None)

    def command(self, op, key, args):
        if op in ("production", "wage"):
            key = ""
        if not isinstance(key, str):
            raise Rejected("请选择设施或工作。")
        aid = args.get("resident")
        if op == "recruit":
            housing.recruit(self.t, args, key)
        elif op == "construct":
            self.blueprint(key, args)
        elif op == "shipment":
            self.dispatch(key)
        elif op == "mayor":
            if key and self.s.get("outdoors",{}).get("heavy"):
                raise Rejected("请先交货或按 G 放下手里的重物。")
            if key and (not self.job_allowed(key) or key == "build" and not self.d["project"]):
                raise Rejected("请先选址开工或建成对应设施。")
            if self.d["mayor"] != key:
                self.s.get("outdoors",{}).get("focus",{}).pop(self.player,None)
                self.abandon(self.player)
            self.d.pop("target", None)
            self.d.update(mayor=key, manual=args.get("manual") is True,
                          activity="准备"+WORK[key] if key else "自由行动")
            if key and args.get("focus") and self.s.get("outdoors"):
                from . import outdoors
                outdoors.focus(self.t,self.player,key,args)
        elif op == "production":
            item = args.get("item")
            if not isinstance(item, str) or item not in self.stock:
                raise Rejected("请选择物资。")
            if "goal" in args:
                if item not in self.d["goal"]:
                    raise Rejected("请选择有生产目标的物资。")
                self.d["goal"][item] = integer(args["goal"], 0, 60)
            else:
                if item not in ("wood","stone") and "market" not in self.built:
                    raise Rejected("请先建设贸易站。")
                self.d["export"] = item
                if self.s.get("village"):
                    self.s["village"]["priority_order"] = item
        elif not isinstance(aid, str) or aid not in self.t.people:
            raise Rejected("请选择居民。")
        elif op == "duties":
            self.assign(aid, key)
        elif op == "wage":
            r = self.t.people[aid]
            wage = integer(args.get("amount"), 4 if r["source"] == "pack" else 3, 10)
            if any(aid in b["attendance"] for b in self.t.facilities.values()) or aid in self.d["attendance"]:
                raise Rejected("本日已经出勤，请在日结后、上班前调整时薪。")
            r["wage"] = wage

    def blueprint(self, key, args):
        if self.d["project"]:
            raise Rejected("请先完成当前工程。")
        if key not in self.plans() or key in self.t.facilities or key in self.built:
            raise Rejected("请选择未建成的设施。")
        if key in self.shops and self.t.petitions[key]["status"] == "deferred":
            raise Rejected("请先恢复提案。")
        default = self.sites()[key]
        point = args.get("lot", dict(x=default["ext_x"], y=default["ext_y"], side=default["entrance_side"]))
        lot = planning.Planner(self.t).prepare(point, key, args)
        if args.get("owner"):
            from .enterprise import invest
            invest(self.t, key, args)
        else:
            self.t.pay(key, "construct", PLANS[key]["build"])
        self.s["sites"][key] = lot
        self.d["project"] = dict(key=key, lot=lot, progress=0, delivered=dict(wood=0,stone=0))
        if self.s.get("village"):
            v = self.s["village"]
            if v.get("consider")==key:
                v.pop("consider")
            for aid,req in list(v["requests"].items()):
                if req["key"]==key and req["kind"] not in ("job","rest","quiet"):
                    del v["requests"][aid]
                    v["replies"][aid] = account_day(self.s)
                    from .community import remember
                    remember(self.t,aid,"镇长为"+PLANS[key]["name"]+"选好了地，开工了。",2)
        council.auto_focus(self.t, key)
        cost = PLANS[key]["build"] if not args.get("owner") else self.s["village"]["firms"][key]["grant"]
        council.record(self.s, "site", PLANS[key]["name"]+"已选址", key=key, amount=-cost)
        self.note(PLANS[key]["name"]+"已放线，等待送达建材")

    def finish(self, key, lot):
        if key in self.shops:
            self.t.finish_shop(key, lot)
        elif key == "hut":
            huts = self.d["huts"]
            huts.append(housing.cabin(self.t.engine, self.t.rid, self.s, lot, len(huts)+1))
        elif self.s.get("district_version"):
            sid = self.t.rid+"_"+key
            slots = rooms.build(self.t.engine, self.t.rid, self.s, key, sid, PLANS[key]["name"], lot)
            self.built[key] = dict(space_id=sid, **slots)
            if key == "farm" and self.s.get("outdoors"):
                landscape.add_farm(self.t.engine._world,self.t.rid,self.s)
        else:
            sid = self.t.rid+"_"+key
            engine = self.t.engine
            engine._town_build_parent = self.t.rid
            try:
                engine.create_building_subworld(self.t.rid, name=PLANS[key]["name"], role="public",
                    **lot, interior_space_id=sid, building_id=sid,
                    interior_floor_tile="stone_tile" if key in ("warehouse","kitchen") else "wood_floor")
            finally:
                engine._town_build_parent = None
            self.built[key] = dict(space_id=sid, station=interiors.furnish(engine, sid, key))
        self.note(PLANS[key]["name"]+"竣工")
        if self.d["project"]:
            council.record(self.s, "built", PLANS[key]["name"]+"竣工", key=key, milestone="built:"+key)

    def point(self, kind):
        if kind == "stove":
            kitchen = self.built["kitchen"]
            return self.entities[kitchen.get("stove", kitchen["station"])]
        if kind == "depot" and "warehouse" in self.built:
            kind = "warehouse"
        if kind == "trade" and "market" in self.built:
            kind = "market"
        if kind in self.built:
            return self.entities[self.built[kind]["station"]]
        if kind == "site":
            lot = self.d["project"]["lot"]
            dx,dy = planning.DELTAS[lot["entrance_side"]]
            x,y = lot["door_x"]+dx, lot["door_y"]+dy
        else:
            x,y = self.nodes[kind]
        return dict(space_id=self.t.rid, x=x, y=y)

    def plans(self):
        if self.s.get("village"):
            return PLANS
        if self.s.get("district_version"):
            return {k:v for k,v in PLANS.items() if k not in RECIPES}
        return {k:v for k,v in PLANS.items() if k not in ("studio","hall",*RECIPES)}

    def sites(self):
        sites = self.s["sites"]
        if self.s.get("district_version") and not self.plans().keys() <= sites.keys():
            # Provide suggestions to old saves without changing terrain or existing lots.
            return {**district.starter_sites(self.s["seed"],self.d["start"]=="wilderness"), **sites}
        return sites

    def view(self):
        d = self.d
        active = {k: v for k, v in RECIPES.items() if k in self.built}
        result = dict({**d, "council":council.overview(self.t)}, plans=self.plans(), goods={k:GOODS[k] for k in self.stock},
                    recipes=RECIPES if self.s.get("village") else {}, jobs={k:v for k,v in WORK.items() if self.job_allowed(k)},
                    nodes=self.nodes, contracts={k:CONTRACTS[k] for k in self.stock}, capacity=self.capacity, player=self.player,
                    beds=len(self.s["beds"]), ready=max(0,d["crop"]-self.t.minute),
                    warnings=[GOODS[k]+"不足" for k,n in self.stock.items() if n < 2 and
                              (k in RAW or any(r[0]==k for r in active.values()))],
                    satisfaction={a: max(0, min(100, housing.room(self.s,a,r["bed"])["quality"]
                        + 5 - r.get("hunger",0)//3)) for a,r in self.t.people.items()})
        if self.s.get("village"):
            result["site_workers"] = {aid:self.site_worker(aid) for aid in self.t.people}
            result["workplaces"] = {k:self.production_step(self.player,k,{}) for k in SITE_JOBS if self.job_allowed(k)}
            result["handwork"] = {k:production.step(self.t,self.player,k,{},manual=True)
                                  for k in ("kitchen",*RECIPES) if self.job_allowed(k)}
            job = d["mayor"]
            if d["manual"] and (job in SITE_JOBS or job == "build" and d["project"]):
                task = self.jobs.get(self.player, {})
                if job == "build":
                    step = result["build_step"] = self.build_step(task)
                else:
                    step = self.production_step(self.player,job,task)
                result["manual_step"] = step
                # Project the next destination immediately after pickup/dropoff,
                # including the gap before the next simulation minute.
                target = step.get("spot") or (self.point(step["target"]) if step.get("target") else None)
                result["target"] = {k:target[k] for k in ("space_id","x","y","footprint") if k in target} if target else None
        return result

    @property
    def capacity(self):
        return 80 if "warehouse" in self.built else 24

    def walk(self, aid, kind, activity):
        actor = self.t.actors[aid]
        target = kind if isinstance(kind,dict) else self.point(kind)
        if aid == self.player and self.d["manual"]:
            status = ("到达" if actor["space_id"] == target["space_id"] and
                      self.t.engine.chebyshev_distance(actor, target) <= 1 else "请靠近目标")
        else:
            route = self.route if aid == self.player else self.t.life.routes[aid]
            status = route.travel(actor, target, stride=3)
        if aid == self.player:
            self.d["target"] = {k:target[k] for k in ("space_id","x","y")}
        self.set_activity(aid, activity if status == "到达" else activity+" · "+status)
        return status == "到达"

    def set_activity(self, aid, text):
        (self.d if aid == self.player else self.t.people[aid])["activity"] = text

    def complete(self, aid, text):
        task = self.jobs.pop(aid, {})
        job = task.get("job")
        # Returning unused wheat from a cancelled pot does not finish a new
        # cooking request made while the carrier was walking back.
        if (job == "kitchen" and task.get("item") == "grain" or
                job in RECIPES and task.get("item")==RECIPES[job][0]):
            job = None
        if job and self.d.get("errands", {}).get(aid) == job:
            self.clear_assignment(aid)
        if aid == self.player and job == self.d["mayor"] and (job != "build" or not self.d["project"]):
            self.d.update(mayor="", manual=False)
            self.d.pop("target", None)
            self.s.get("outdoors",{}).get("focus",{}).pop(aid,None)
        self.set_activity(aid, text)

    def reserved_space(self, item):
        # Keep space for undelivered cargo until it has actually left the town.
        # Cancelled construction and expired orders can then always be returned.
        pending = sum(t["quantity"] for t in self.jobs.values() if t.get("item")==item
                      and not (t.get("from_bag") and t["phase"] in ("make","cook")))
        if item == "meal":
            pending += 4*sum(t["phase"] == "cook" for t in self.jobs.values())
        for task in self.jobs.values():
            if task["phase"] == "make":
                _, _, product, count, _ = RECIPES[task["job"]]
                if product == item:
                    pending += count
        return pending

    def return_step(self, task):
        target = "kitchen" if task["item"] == "meal" else "depot"
        place = "出餐台" if target=="kitchen" else ("仓库" if "warehouse" in self.built else "堆场")
        goods = f'{GOODS[task["item"]]} ×{task["quantity"]}'
        return dict(kind="return", target=target, text=f"送{goods} 到{place}", done=f"{goods} 已送到{place}")

    def production_step(self, aid, job, task):
        """Project the next physical action with the same limits as the work loop."""
        if task.get("phase") == "return":
            return self.return_step(task)
        if self.s.get("outdoors"):
            if job in ("wood","stone"):
                return harvest.step(self.t,aid,job,task)
            if job=="haul":
                return cargo.haul_step(self.t,aid,task)
            if job in ("garden","farm") and job in self.s["outdoors"]["beds"]:
                return fields.step(self.t,aid,job,task)
            if job in ("kitchen",*RECIPES):
                return production.step(self.t,aid,job,task,manual=aid==self.player and self.d["manual"] and self.d["mayor"]==job)
        spent = task.get("spent", 0)
        if job == "kitchen":
            if task.get("phase") == "cook":
                return dict(kind="work", target="stove", text="去食堂灶台做饭", label="做饭", spent=spent,
                            duration=12 if self.specialist(aid,job) else 15)
            queued = self.stock["meal"] + self.reserved_space("meal")
            if queued >= min(self.capacity-3, self.d["goal"]["meal"]):
                return dict(kind="wait", text="热饭已备足或库位不足")
            if self.stock["grain"] < 2:
                return dict(kind="wait", text=f'还缺小麦 ×{2-self.stock["grain"]}')
            place = "仓库" if "warehouse" in self.built else "堆场"
            return dict(kind="load", target="depot", text="去"+place+"取小麦 ×2")
        farm = job=="farm"
        item = "grain" if farm else job
        if farm and self.d["crop"] > self.t.minute:
            return dict(kind="wait", text=f'麦子还有 {self.d["crop"]-self.t.minute} 分钟成熟')
        limit = min(self.capacity, self.d["goal"].get(item, self.capacity))
        room = limit - self.stock[item] - self.reserved_space(item)
        if room <= 0:
            return dict(kind="wait", text=GOODS[item]+("已满仓" if limit==self.capacity else "已达到库存目标"))
        label = ("收麦" if self.d["crop"] else "播种") if farm else WORK[job]
        place = {"wood":"林场", "stone":"采石场", "farm":"农舍育苗台"}[job]
        return dict(kind="work", target=job, text="去"+place+label, label=label, spent=spent,
                    duration=9 if farm and self.specialist(aid,job) else 12, item=item,
                    quantity=min(room, 8 if farm else 4))

    def field_work(self, aid, job, task):
        step = self.production_step(aid, job, task)
        once = self.assignment(aid) == job or (aid == self.player and self.d["manual"] and bool(self.s.get("village")))
        if step["kind"] == "wait":
            if once:
                self.complete(aid, step["text"])
            else:
                self.set_activity(aid, step["text"])
            return False
        if step["kind"] == "load":
            if self.walk(aid, "depot", "领取两份小麦"):
                self.stock["grain"] -= 2
                task.update(phase="cook", item="grain", quantity=2)
            return True
        if not self.walk(aid, step["target"], "食堂烹饪" if job=="kitchen" else step["label"]):
            return True
        task["spent"] += 1
        if task["spent"] >= step["duration"]:
            if job=="kitchen":
                task.update(item="meal", quantity=4, phase="return")
            elif job=="farm" and not self.d["crop"]:
                self.d["crop"] = self.t.minute+120
                self.note("播种完成，两小时后成熟")
                task["spent"] = 0
                if once:
                    self.complete(aid, "播种完成，两小时后可以收麦")
            else:
                if job=="farm":
                    self.d["crop"] = 0
                task.update(item=step["item"], quantity=step["quantity"], phase="return")
        return True

    def work(self, aid, job):
        task = self.jobs.setdefault(aid, dict(job=job, phase="start", spent=0))
        phase = task["phase"]
        if phase == "return":
            if task.get("via"):
                yard = task["via"]
                if self.walk(aid,yard,"送到中转场"):
                    cargo.put(self.t,*self.nodes[yard],task["item"],task["quantity"],yard=yard,collect=True)
                    self.complete(aid,"已在中转场卸货")
                return True
            destination = "kitchen" if task["item"] == "meal" else "depot"
            if self.walk(aid, destination, "送到食堂餐台" if destination=="kitchen" else "运回物资"):
                item, qty = task["item"], task["quantity"]
                self.stock[item] += qty
                self.note(f"{GOODS[item]} +{qty} 入库")
                if (item == task["job"] or task["job"]=="haul"
                        or (item, task["job"]) in (("meal","kitchen"), ("grain","farm"), ("grain","garden"))
                        or task["job"] in RECIPES and RECIPES[task["job"]][2] == item):
                    council.record(self.s, "gather", f"{GOODS[item]} ×{qty} 入库", key=item, actor=aid, milestone="gather:"+item)
                    profiles.accomplished(self.t, aid, "farm" if task["job"]=="garden" else task["job"])
                self.complete(aid, "交接完毕")
            return True
        if self.s.get("outdoors"):
            if job in ("wood","stone"):
                return harvest.work(self.t,aid,job,task)
            if job=="haul":
                return cargo.haul(self.t,aid,task)
            if job in ("garden","farm") and job in self.s["outdoors"]["beds"]:
                return fields.work(self.t,aid,job,task)
            if job in ("kitchen",*RECIPES):
                return production.work(self.t,aid,job,task)
        if job in FIELD_JOBS:
            return self.field_work(aid, job, task)
        if job == "build":
            return self.build(aid, task)
        if job == "trade":
            return self.ship(aid, task)
        if job in RECIPES:
            source, qty, product, count, duration = RECIPES[job]
            if phase == "start":
                reserved = self.stock[product] + self.reserved_space(product)
                if reserved >= self.d["goal"][product] or reserved + count > self.capacity:
                    self.set_activity(aid, GOODS[product]+"备货充足")
                    return False
                if self.stock[source] < qty:
                    self.set_activity(aid, f"等{qty}份{GOODS[source]}")
                    return False
                if self.walk(aid, "depot", "领取"+GOODS[source]):
                    self.stock[source] -= qty
                    task.update(phase="make", item=source, quantity=qty)
            elif self.walk(aid, job, WORK[job]):
                task["spent"] += 2 if self.specialist(aid,job) else 1
                if task["spent"] >= duration:
                    task.update(phase="return", item=product, quantity=count)
            return True
        return False

    def specialist(self, aid, job):
        return self.t.people.get(aid, {}).get("profile", {}).get("job") == job

    def build_step(self, task):
        """One source for material reservations, the work loop and the map arrow."""
        p = self.d["project"]
        spec = PLANS[p["key"]]
        if task.get("phase") == "return":
            return self.return_step(task)
        if task.get("item"):
            return dict(kind="carry", target="site", text=f'送{GOODS[task["item"]]} ×{task["quantity"]} 到{spec["name"]}')
        missing = []
        for item, delivered in p["delivered"].items():
            pending = sum(t["quantity"] for t in self.jobs.values()
                          if t["phase"] == "carry" and t["item"] == item)
            left = spec[item] - delivered - pending
            qty = min(4, left, self.stock[item])
            if qty > 0:
                place = "仓库" if "warehouse" in self.built else "堆场"
                return dict(kind="load", target="depot", item=item, quantity=qty,
                            text=f'去{place}取{GOODS[item]} ×{qty}')
            if left > 0:
                missing.append(GOODS[item]+" ×"+str(left))
        if missing:
            return dict(kind="wait", text="还缺"+"、".join(missing))
        if any(p["delivered"][k] < spec[k] for k in p["delivered"]):
            return dict(kind="wait", target="site", text="建材在路上，去工地等候")
        return dict(kind="work", target="site", text="去"+spec["name"]+"门前施工")

    def build(self, aid, task):
        p = self.d["project"]
        if not p:
            self.complete(aid, "暂无工程")
            return False
        key,lot = p["key"],p["lot"]
        spec = PLANS[key]
        step = self.build_step(task)
        if step["kind"] == "carry":
            if self.walk(aid, "site", "运料至"+spec["name"]):
                item = task["item"]
                p["delivered"][item] += task["quantity"]
                self.note(GOODS[item]+"已送达工地")
                self.complete(aid, "卸货完成")
            return True
        if step["kind"] == "load":
            k, qty = step["item"], step["quantity"]
            if self.walk(aid, "depot", "领取"+GOODS[k]):
                self.stock[k] -= qty
                task.update(phase="carry", item=k, quantity=qty)
            return True
        if step["kind"] == "wait":
            self.set_activity(aid, step["text"])
            return False
        actor = self.t.actors[aid]
        if (actor["space_id"] == self.t.rid and lot["ext_x"] <= actor["x"] < lot["ext_x"]+lot["ext_w"]
                and lot["ext_y"] <= actor["y"] < lot["ext_y"]+lot["ext_h"]):
            if aid == self.player and self.d["manual"]:
                self.set_activity(aid, "请走到门前的空地上施工")
            else:
                self.walk(aid, "depot", "退出施工区域")
            return True
        if self.walk(aid, "site", "建造"+spec["name"]):
            p["progress"] = min(spec["work"], p["progress"]+(2 if self.specialist(aid,"build") else 1))
            if aid in self.t.people and aid not in p.setdefault("crew",[]):
                p["crew"].append(aid)
            if p["progress"] == spec["work"]:
                if housing.occupied(self.t.engine, self.t.rid, lot):
                    self.set_activity(aid, "请离开施工范围")
                    return False
                self.finish(key, lot)
                for worker in p.get("crew", ()):
                    profiles.accomplished(self.t, worker, "build")
                self.d["project"] = {}
                if self.d["mayor"] == "build":
                    self.d.update(mayor="", manual=False, activity="竣工")
                    self.d.pop("target", None)
                self.complete(aid, "竣工")
                # A colleague can place the last block. Retire all idle
                # construction jobs now, before dispatch checks the mayor.
                for worker, job in tuple(self.jobs.items()):
                    if job["job"] == "build" and job["phase"] == "start":
                        self.complete(worker, "竣工")
                c = council.council(self.s)
                if c["shipment"] == key:
                    c["shipment"] = ""
                    try:
                        self.dispatch("wood")
                    except Rejected as exc:
                        council.record(self.s, "notice", "预约送货未启动。"+str(exc))
        return True

    def dispatch(self, item):
        """One trip only. Never switch the production crew's standing export order."""
        if not isinstance(item, str) or item not in self.stock or (
                item not in ("wood","stone") and "market" not in self.built):
            raise Rejected("请选择当前能交付的外贸品。")
        if self.d["mayor"] or self.player in self.jobs or self.d["manual"] or self.d["project"]:
            raise Rejected("请在观察模式下等镇长完成手头工作。")
        if item in self.d["sold"] or any(t.get("item", t.get("order")) == item and
                t["job"] == "trade" for t in self.jobs.values()):
            raise Rejected("这批货今天已交付或正在运输。")
        if self.stock[item] < CONTRACTS[item][0] or not 360 <= self.t.minute%1440 < 1260:
            raise Rejected("请在 06:00–21:00 备齐库存再送货。")
        self.d.update(mayor="trade", manual=False, activity="准备送"+GOODS[item])
        self.jobs[self.player] = dict(job="trade", phase="start", spent=0, order=item)
        council.auto_focus(self.t, "trade")

    def ship(self, aid, task):
        if task["phase"] == "start":
            item = task.get("order", self.d["export"])
            qty,_ = CONTRACTS[item]
            if (item in self.d["sold"] or any(t["phase"] == "ship" and t["item"] == item for t in self.jobs.values())
                    or self.stock[item] < qty or not 360 <= self.t.minute%1440 < 1260):
                if "order" in task:
                    self.complete(aid, "本次送货已取消，库存或订单已变化")
                else:
                    self.set_activity(aid, "等待库存或明日订单")
                return False
            if self.walk(aid, "kitchen" if item=="meal" else "depot", "提取出口货物"):
                self.stock[item] -= qty
                task.update(phase="ship", item=item, quantity=qty, day=account_day(self.s))
        elif task["day"] != account_day(self.s) or self.t.minute%1440 >= 1260:
            task["phase"] = "return"
        elif self.walk(aid, "trade", "运往贸易站" if "market" in self.built else "运往路边货车"):
            item = task["item"]
            qty,price = CONTRACTS[item]
            if item in self.d["sold"]:
                task["phase"] = "return"
                return True
            transfer(self.s, "external/buyer", "treasury", price, "export", item,
                     business_id="market", operator=aid, quantity=qty)
            self.s["town_opening"] += price
            from .enterprise import distribute
            net = distribute(self.t, item, price)
            self.d["sold"].append(item)
            self.d["orders"] += 1
            self.note(f"交付{GOODS[item]} ×{qty}，镇库 +{net} G")
            profiles.accomplished(self.t, aid, "trade")
            council.record(self.s, "export", f"交付{GOODS[item]} ×{qty}，镇库 +{net} G",
                           key=item, actor=aid, amount=net, milestone="export")
            self.complete(aid, "交货完成")
        return True

    def step(self):
        if self.t.minute%1440 == 1320:
            self.d["sold"] = []
        job = self.d["mayor"]
        if (job or self.player in self.jobs) and self.t.life.active(self.player):
            current = self.jobs.get(self.player,{})
            before = current.get("phase"),current.get("verb")
            self.work(self.player, job)
            # A boost sent at the exact end of a batch needs a new snapshot
            # even if the finished goods have not reached storage yet.
            current = self.jobs.get(self.player,{})
            if self.d["manual"] and before!=(current.get("phase"),current.get("verb")):
                self.d["changes"] += 1

    def on_shift(self, aid):
        if self.s.get("village"):
            from . import initiative
            if self.t.people[aid].get("holiday") == account_day(self.s):
                return False
            if self.helping(aid):
                return initiative.on_shift(self.t, aid)
            if initiative.automatic(self.t,aid):
                return aid in self.d["roles"] and initiative.on_shift(self.t,aid)
        return aid in self.d["roles"] and 420 <= self.t.minute%1440 < 780

    def resident(self, aid, r):
        now = self.t.minute
        minute = now%1440
        if self.s.get("village") and r["task"].get("kind") not in ("queue","enjoy","visit","supply","cleanup"):
            from . import camp, initiative
            if camp.work(self.t,aid):
                r["task"] = {}
                return True
            initiative.prepare(self.t,aid)
        job = self.assignment(aid) or self.d["roles"].get(aid)
        if self.on_shift(aid) or self.jobs.get(aid, {}).get("phase") in ("return", "ship", "carry", "cook", "make"):
            if r["task"].get("kind") not in ("queue","enjoy","visit","supply","cleanup"):
                if self.work(aid, job):
                    r["task"] = {}
                    wages = self.d["attendance"]
                    wages[aid] = wages.get(aid,0)+1
                    return True
        if self.s.get("village"):
            from . import enterprise
            if enterprise.shop(self.t,aid,r):
                return True
        if ("kitchen" in self.built and r.get("hunger",0) >= 45 and self.stock["meal"]
                and 360 <= minute < 1260 and self.s["accounts"]["actor/"+aid] >= 4
                and r["task"].get("kind") in (None,"home","social","break")):
            if self.walk(aid, "kitchen", "去食堂吃饭"):
                self.stock["meal"] -= 1
                transfer(self.s,"actor/"+aid,"treasury",4,"meal",aid,business_id="kitchen")
                self.d["meals"] += 1
                council.record(self.s, "meal", self.t.actors[aid]["name"]+"吃上了热饭", key="kitchen",
                               actor=aid, amount=4, milestone="meal")
                meal = dict(kind="enjoy",key="kitchen",until=now+15) if self.s.get("district_version") else {}
                r.update(hunger=0, activity="吃热饭", task=meal)
            return True
        if (self.s.get("village") and r.get("hunger",0) >= 68 and 360<=minute<1260
                and r["task"].get("kind") in (None,"home","social","break")):
            if self.t.life.walk(aid,r["bed"],"回家吃些干粮") == "到达":
                r.update(hunger=28, activity="在家吃干粮", task=dict(kind="break", target=r["bed"],until=now+20))
            return True
        return False

    def settle(self):
        for aid,minutes in self.d["attendance"].items():
            key = "works/"+aid
            pay = (minutes*self.t.people[aid]["wage"]+59)//60
            self.s["debts"][key] = self.s["debts"].get(key,0)+pay
        self.d["attendance"] = {}
