"""Resident petitions, municipal spending and resident-driven service."""
from copy import deepcopy
from uuid import uuid4

from .. import weather
from ..town_builder import build_generated_town
from ..valley import starter_sites
from . import council, culture, district, housing, planning, interiors, rooms, renovation, profiles, visitors, voice
from . import camp, community, enterprise, park, landscape, outdoors, fields, harvest
from .development import Development, initialize, validate_development
from .resident_life import ResidentLife, fit_store, duration, SHIFTS
from .economy import account_day, transfer
from .petitions import feedback, init_petitions, set_deferred, validate_petitions
from .state import Rejected, create, integer

PLANS = {
    "cafe": dict(name="咖啡馆", job="咖啡师", build=1200, upgrade=650, x=3, roof="#bf6150",
                 equipment="coffee_maker", price=25, cost=16),
    "arcade": dict(name="游戏厅", job="机台管理员", build=1500, upgrade=800, x=15, roof="#6266ac",
                   equipment="arcade", price=20, cost=13),
}
# Each resident has a personal request and independent strengths for both jobs.
PEOPLE = (
    ("小满", "cafe", "要是早上能在镇上喝到现磨咖啡就好了。", 3, 1),
    ("小禾", "arcade", "下班后想约朋友打双人街机，镇里能开家游戏厅吗？", 1, 3),
    ("阿澄", "cafe", "想找个能和朋友边喝咖啡边聊天的地方。", 2, 2),
    ("夏树", "arcade", "想和大家在镇上办一场街机比赛！", 2, 1),
)
BUDGET = {"standard": 4400, "hardcore": 3000}
TIERS = {
    "cafe": ("街角咖啡", "双机吧台", "烘焙工房", "花园咖啡馆"),
    "arcade": ("街边机厅", "双人街机", "节奏俱乐部", "霓虹竞技馆")
}


def upgrade(key, level):
    return PLANS[key]["upgrade"] + 300*max(0, level-1)


def create_town(engine, name, difficulty, seed, start=None, companion="", *, living=False, story=True):
    s = create(difficulty, seed)
    rid = "town_" + uuid4().hex[:12]
    large = start is not None
    if living and not large:
        raise Rejected("请选择山谷开局。")
    if large:
        s.update(district_version=1, rooms={})
    lamps_at = district.LAMPS if large else ((25, 26), (38, 26))
    build_generated_town(engine, dict(name=name or "晨光小镇", seed=seed, layout_style="valley",
                                     theme="sakura", district_version=s.get("district_version"), wilderness=start == "wilderness",
                                     riverside=living, buildings=[]), town_id=rid, switch_active=False)
    lamps = sorted((e for e in engine._world["entities"].values()
                    if e["space_id"] == rid and e["blueprint_id"] == "default_street_lamp"
                    and (e["x"], e["y"]) in lamps_at), key=lambda e: e["x"])
    sites = district.starter_sites(seed, start == "wilderness", living) if large else starter_sites(seed)
    s.update(mode="town", opening=BUDGET[difficulty], land=planning.initial_land(large),
             sites=sites, layout_style="valley")
    s["accounts"]["treasury"] = s["opening"]
    if start is not None:
        initialize(s, start, lamps[0]["entity_id"])
    cx, cy = planning.overview(s)["centre"]
    for i, (label, wish, quote, cafe, arcade) in enumerate(() if start == "wilderness" else PEOPLE):
        # Leave a path through the square for the mayor. Each resident can be
        # selected individually before the first minute of the simulation.
        x, y = ((60, 47), (62, 49), (65, 46), (67, 49))[i] if living else (cx-1+i, cy)
        aid = engine.import_actor(name=label, actor_id=f"{rid}_r{i}", space_id=rid,
                                  x=x, y=y, is_native_npc=True, native_realm_id=rid)["actor_id"]
        s["residents"][aid] = housing.resident(lamps[i // 2]["entity_id"], wish, quote, dict(cafe=cafe, arcade=arcade))
        if large:
            s["residents"][aid]["profile"] = profiles.founder(i, wish)
        if living and start == "settlement":
            job = ("farm", "build", "bakery", "stage")[i]
            p = dict(profiles.infer(fallback=job), origin="本地居民",
                     trait=("温柔","细心","开朗","认真")[i], routine=("早起","规律","规律","夜猫子")[i])
            s["residents"][aid].update(profile=p, quote="我想"+p["dream"]+"。")
        s["accounts"]["actor/" + aid] = housing.START_WALLET
    init_petitions(s)
    s["rules_version"] = 4
    housing.install(engine, rid, s)
    s["town_opening"] = sum(s["accounts"].values())
    engine._world["tycoon_by_realm"][rid] = s
    engine._world["active_space_id"] = rid
    engine.ensure_player_avatar(space_id=rid, name="镇长")
    if start is not None:
        t = Town(s, engine, rid)
        if living:
            # The companion's move-in and savings are recorded by found().
            # Start the clock before either is entered into the journal.
            if start == "wilderness" and story:
                t.clock["minute"] = 16 * 60 + 40
            community.enable(t, new=True)
        t.dev.found(companion)
        if living:
            camp.start(t, story)
            landscape.install(engine._world, rid, s)
            if start != "wilderness":
                community.letters(t)
    return rid


def validate_town(world, rid, s):
    planning.validate(s, world["spaces"][rid])
    if "district_version" in s:
        rooms.validate(world, rid, s)
        visitors.validate(world, rid, s)
        culture.validate(world, rid, s)
    if "development" in s:
        validate_development(world, rid, s)
    if "village" in s:
        community.validate(s)
        if "outdoors" in s:
            outdoors.validate(world,rid,s)
        park.validate(world, rid, s)
        work = s["village"]["camp"].get("task")
        if work and work["actor"] not in s["residents"] and not world["actors"][work["actor"]]["is_player"]:
            raise ValueError("营地帮手无效")
    if (not s["residents"] and "development" not in s) or s["jobs"] or s["reservations"]:
        raise ValueError("小镇居民或工单异常")
    if "development" not in s and {r["wish"] for r in s["residents"].values()} != set(PLANS):
        raise ValueError("设施提案缺失")
    for aid, r in s["residents"].items():
        if (world["actors"][aid]["native_realm_id"] != rid or r["wish"] not in PLANS
                or world["entities"][r["plaza"]]["space_id"] != rid
                or not isinstance(r["quote"], str) or "actor/" + aid not in s["accounts"]):
            raise ValueError("居民资料无效")
        for key in PLANS:
            integer(r["skills"][key], 1, 5 if r["source"] == "pack" else 3)
    used = set()
    for key, b in s["businesses"].items():
        if (key not in PLANS or b["space_id"] != rid + "_" + key
                or world["spaces"][b["space_id"]]["parent_space_id"] != rid
                or world["entities"][b["station"]]["space_id"] != b["space_id"]):
            raise ValueError("设施关联无效")
        integer(b["level"], 1, 4 if s.get("district_version") else 2)
        if s.get("district_version") and b["level"] >= 2:
            extra = s["rooms"][b["space_id"]]["slots"]["extra"]
            if world["entities"][extra]["business_asset"] != dict(realm=rid, kind="town_station"):
                raise ValueError("第二台设备无效")
        aid = b["worker"]
        if aid and (aid not in s["residents"] or aid in used):
            raise ValueError("岗位分配异常")
        if aid:
            used.add(aid)
        for field in ("served", "missed", "last_served", "last_missed"):
            integer(b[field])
    validate_petitions(s)
    housing.validate_housing(world, rid, s)
    if not s["awaiting_homes"]:
        validate_service(world, rid, s)


def validate_service(world, rid, state):
    people = state["residents"]
    customers = {**people, **state["visitors"]}
    queued = set()
    if integer(state["town_opening"]) != sum(state["accounts"].values()):
        raise ValueError("全镇现金与建设支出不符")
    for key, b in state["businesses"].items():
        counter = world["entities"][b["counter"]]
        asset = counter["business_asset"]
        if (counter["space_id"] != b["space_id"] or asset["realm"] != rid or asset["kind"] != "town_counter"
                or world["entities"][b["station"]]["business_asset"] != dict(realm=rid, kind="town_station")):
            raise ValueError("营业设备关联无效")
        for kit in asset["kits"]:
            integer(kit["batch"], 1)
            integer(kit["cost"], 1)
            if kit["producer"] not in people:
                raise ValueError("原料来源缺失")
        stations = {b["station"]}
        if b["level"] >= 2 and state.get("district_version"):
            stations.add(state["rooms"][b["space_id"]]["slots"]["extra"])
        in_use = set()
        for oid in b["queue"]:
            order = state["orders"][oid]
            aid = order["buyer"]
            if (aid in queued or customers[aid]["task"].get("order") != oid or order["key"] != key
                    or order["status"] not in ("排队", "加工", "待交付")):
                raise ValueError("到店订单异常")
            if order["status"] != "排队":
                station = order.get("station", b["station"])
                if station not in stations or station in in_use:
                    raise ValueError("加工设备不属于本店或被重复占用")
                in_use.add(station)
            queued.add(aid)
    for aid, person in customers.items():
        if (person["task"].get("kind") == "queue") != (aid in queued):
            raise ValueError("居民与队列不符")
    for order in state["orders"].values():
        buyer = order["buyer"]
        if order.get("guest"):
            if (not buyer.startswith(rid+"_guest_") or not order["buyer_name"]
                    or buyer not in queued and order["status"] not in ("成交","取消")):
                raise ValueError("游客订单无效")
        elif buyer not in people:
            raise ValueError("未找到买家")
        if order["key"] not in state["businesses"]:
            raise ValueError("订单无效")
        integer(order["price"], 1)


class Town:
    def __init__(self, state, engine, rid):
        self.s, self.engine, self.rid = state, engine, rid
        self.clock = state["clock"]
        self.facilities = state["businesses"]
        self.people = state["residents"]
        self.petitions = state["petitions"]
        self.actors = engine._world["actors"]
        self.life = ResidentLife(self, PLANS)
        self.dev = Development(self, PLANS) if "development" in state else None

    @property
    def minute(self):
        return self.clock["minute"]

    def report(self):
        day = account_day(self.s)
        rows = [r for r in self.s["ledger"] if r["day"] == day]
        totals = {}
        for key, b in self.facilities.items():
            amounts = {kind: sum(r["amount"] for r in rows if r["business_id"] == key and r["kind"] == kind)
                       for kind in ("construct", "expand", "income", "supplies", "wage")}
            operators = {}
            for row in rows:
                if row["business_id"] == key and row["kind"] == "income":
                    name = self.actors[row["operator"]]["name"]
                    operators[name] = operators.get(name, 0) + row["quantity"]
            orders = [o for o in self.s["orders"].values() if o["key"] == key and o["day"] == day]
            sales = [o for o in orders if o["status"] == "成交"]
            costs = sum(o["kit"]["cost"] for o in sales) + sum(o.get("waste", 0) for o in orders)
            wages = sum((n*self.people[a]["wage"]+59)//60 for a,n in b.get("attendance", {}).items())
            if self.s.get("legacy_day") == day:
                costs += sum(row["amount"] for row in rows if row["kind"] == "supplies"
                             and row["business_id"] == key and row["to"].startswith("external/"))
                wages += sum(row["amount"] for row in rows if row["kind"] == "wage"
                             and row["business_id"] == key and "paid_debt" not in row)
            profit = amounts["income"] - costs - wages
            previous = self.s["daily_reports"].get(str(day - 1), {}).get("facilities", {}).get(key)
            delta = (dict(served=b["served"] - previous["served"], missed=b["missed"] - previous["missed"],
                          profit=profit - previous["profit"]) if previous else None)
            totals[key] = dict(**amounts, accrued=wages, costs=costs, buyers=len({o["buyer"] for o in sales}),
                               visits=b.get("visits", 0), served=b["served"], missed=b["missed"], profit=profit,
                               losses=dict(b["losses"]), operators=operators, level=b["level"], delta=delta)
        cash = self.s["accounts"]["treasury"]
        # Count the treasury side of the ledger exactly once. Ticket deposits
        # and refunds live entirely outside the town until the show is given.
        received = sum(r["amount"] for r in rows if r["to"] == "treasury")
        spent = sum(r["amount"] for r in rows if r["from"] == "treasury")
        inflow = sum(r["amount"] for r in rows if r["from"].startswith("external/") and
                     not r["to"].startswith("external/"))
        outflow = sum(r["amount"] for r in rows if r["to"].startswith("external/") and
                      not r["from"].startswith("external/"))
        return dict(day=day, opening=self.s["opening"], cash=cash, change=cash - self.s["opening"],
                    flow=dict(received=received, spent=spent, inflow=inflow, outflow=outflow),
                    total_cash=sum(self.s["accounts"].values()), debt=sum(self.s["debts"].values()),
                    legacy=self.s.get("legacy_day") == day,
                    exports=sum(r["amount"] for r in rows if r["kind"] == "export"),
                    meals=sum(r["amount"] for r in rows if r["kind"] == "meal"),
                    payroll=sum(r["amount"] for r in rows if r["kind"] == "wage"),
                    construction=sum(r["amount"] for r in rows if r["kind"] == "construct"),
                    planning=sum(r["amount"] for r in rows if r["kind"] in ("pave","buy_land")),
                    renovation=sum(r["amount"] for r in rows if r["kind"] == "renovate"),
                    cleanup=sum(r["amount"] for r in rows if r["business_id"] == "plaza"),
                    tourism=visitors.report(self.s, rows),
                    arts=culture.report(self.s, rows), enterprises=enterprise.report(rows),
                    facilities=totals, profit=sum(r["profit"] for r in totals.values()),
                    **(council.live_report(self) if self.dev else {}))

    def summary(self):
        day = account_day(self.s)
        people = {aid: dict(**r, name=self.actors[aid]["name"]) for aid, r in self.people.items()}
        beds = self.s["beds"]
        village = community.view(self) if "village" in self.s else None
        if village:
            village["requests"] = dict(village["requests"])
        if not self.s["awaiting_homes"]:
            for aid, r in people.items():
                r.update(housing.room(self.s, aid, r["bed"]), address=beds[r["bed"]]["name"],
                         room=beds[r["bed"]].get("space", self.rid+"_home"),
                         profile=profiles.display(profiles.personal(r)),
                         wallet=self.s["accounts"]["actor/"+aid], move_seq=self.actors[aid]["move_seq"])
                voice.project(self, aid, r, village)
        plans = {}
        for key, spec in PLANS.items():
            b = self.facilities.get(key, {})
            level = b.get("level", 0)
            petition = self.petitions[key]
            supporters = list(petition["voices"])
            options = {a: duration(key, max(1, level), r) for a, r in people.items()}
            plans[key] = dict(**spec, **b, supporters=supporters, options=options, petition=petition,
                              stock=len(self.life.kits(b)) if b.get("counter") else 0,
                              opens=SHIFTS[key]//60, message=feedback(petition, b, spec["job"]))
            if self.s.get("district_version"):
                plans[key].update(tiers=TIERS[key], upgrade=upgrade(key, level),
                                  guest_price=visitors.price(spec["price"],level))
        return deepcopy(dict(mode="town", realm_id=self.rid, clock=self.clock, revision=self.s["revision"],
                             accounts=self.s["accounts"], difficulty=self.s["difficulty"], residents=people,
                             development=self.dev.view() if self.dev else None,
                             outdoors=outdoors.view(self) if self.s.get("outdoors") else None,
                             village=village,
                             outings=visitors.summary(self) if self.s.get("district_version") else None,
                             arts=culture.summary(self) if self.s.get("district_version") else None,
                             plans=plans, sites=self.dev.sites() if self.dev else self.s.get("sites", {}),
                             land=planning.overview(self.s),
                             awaiting_homes=self.s["awaiting_homes"], today=self.report(),
                             last=self.s["daily_reports"].get(str(day-1))))

    def command(self, args):
        op = args.get("operation")
        if self.s["awaiting_homes"]:
            if op != "settle":
                raise Rejected("请先确认公寓安置，再继续经营。")
            housing.install(self.engine, self.rid, self.s)
            for key, b in self.facilities.items():
                fit_store(self.engine._world, self.rid, b)
                self.petitions[key]["issues"].clear()
            validate_town(self.engine._world, self.rid, self.s)
            return
        if op in outdoors.ACTIONS:
            outdoors.command(self,op,args)
            outdoors.validate(self.engine._world,self.rid,self.s)
            return
        if op == "renovate":
            renovation.renovate(self,args)
            validate_town(self.engine._world, self.rid, self.s)
            return
        if op == "rename_building":
            bid = str(args.get("building") or args.get("building_id") or "").strip()
            new_name = str(args.get("name") or "").strip()
            try:
                res = self.engine._rename_building_core_locked(self.rid, bid, new_name)
            except ValueError as exc:
                raise Rejected(str(exc)) from exc
            if self.dev and res.get("old_name") and res["name"] != res["old_name"]:
                self.dev.note(f"「{res['old_name']}」更名为「{res['name']}」")
            validate_town(self.engine._world, self.rid, self.s)
            return
        if op in community.ACTIONS:
            community.command(self,op,args)
            validate_town(self.engine._world,self.rid,self.s)
            return
        if op in ("buy_land", "pave"):
            planner = planning.Planner(self)
            if op == "buy_land":
                planner.buy(args)
            else:
                planner.pave(args)
            validate_town(self.engine._world, self.rid, self.s)
            return
        if op == "relocate":
            resident = args.get("resident")
            housing.move_in(self.engine, self.rid, self.s, resident, args.get("bed"))
            if self.s.get("village"):
                pending = self.s["village"]["requests"]
                for aid,req in list(pending.items()):
                    if req["kind"]=="quiet" and resident in (aid,req["mate"]):
                        del pending[aid]
            return
        if op == "speed":
            speed = integer(args.get("speed"), 0, 8)
            if speed not in (0, 1, 3, 8):
                raise Rejected("速度无效。")
            self.clock["speed"] = speed
            return
        if op == "next_day":
            for _ in range((360 - self.minute) % 1440 or 1440):
                self.step()
            return
        if self.s.get("district_version") and op in ("outing","programme"):
            if op=="outing":
                visitors.book(self, args)
            else:
                culture.book(self, args)
                if args.get("event") == "cancel" and self.s.get("village"):
                    self.s["village"]["rest_day"] = account_day(self.s)
            validate_town(self.engine._world, self.rid, self.s)
            return
        if self.dev and op in ("priority", "advance", "profile"):
            if op == "priority":
                council.decide(self, args)
            elif op == "profile":
                profiles.edit(self, args)
            else:
                council.advance(self)
            validate_town(self.engine._world, self.rid, self.s)
            return
        key = args.get("facility")
        if self.dev and op in ("construct", "mayor", "duties", "wage", "production", "recruit", "shipment"):
            if self.s.get("village"):
                task = self.s["village"]["camp"].get("task",{})
                if task and (op in ("mayor","shipment") and task["actor"]==self.dev.player
                             or op=="duties" and task["actor"]==args.get("resident")):
                    raise Rejected("请先完成营地的工作。")
            self.dev.command(op, key, args)
            if self.s.get("village") and op == "duties":
                if key:
                    community.pin(self,args["resident"])
                elif args["resident"] in self.s["village"]["fixed"]:
                    self.s["village"]["fixed"].remove(args["resident"])
            validate_town(self.engine._world, self.rid, self.s)
            return
        if not isinstance(key, str) or key not in PLANS:
            raise Rejected("请选择居民申请的设施。")
        spec = PLANS[key]
        b = self.facilities.get(key)
        petition = self.petitions[key]
        if op == "recruit":
            housing.recruit(self, args, key)
            validate_town(self.engine._world, self.rid, self.s)
            return
        if op in ("defer", "resume"):
            if self.dev and self.dev.d["project"].get("key") == key:
                raise Rejected("该设施已开工。")
            set_deferred(petition, args.get("reason", ""), op == "defer")
            return
        if op in ("assign", "transfer"):
            aid = args.get("resident")
            if not b:
                raise Rejected("请先建造设施。")
            if op == "transfer":
                source = args.get("source")
                other = self.facilities.get(source) if isinstance(source, str) else None
                if not other or other is b or not aid or other["worker"] != aid:
                    raise Rejected("请确认调任前的岗位和负责人。")
                if any(self.actors[a]["actor_status"] != "active" for a in (aid, b["worker"]) if a):
                    raise Rejected("有居民无法调任。")
                self.post(source, b["worker"])
                self.post(key, aid)
                return
            if aid != "":
                if not isinstance(aid, str) or aid not in self.people or self.actors[aid]["actor_status"] != "active":
                    raise Rejected("该居民无法上岗。")
                if self.dev and (aid in self.dev.d["roles"] or self.dev.helping(aid)):
                    raise Rejected("请先解除生产岗位。")
                if any(other["worker"] == aid for other in self.facilities.values()):
                    raise Rejected("居民已有岗位，请先解除原职。")
            self.post(key, aid)
            return
        if op == "construct" and not b:
            if petition["status"] == "deferred":
                raise Rejected("这份心愿已暂缓，请先恢复提案。")
            lot = self.s.get("sites", {}).get(key, dict(ext_x=spec["x"], ext_y=3))
            if "land" in self.s:
                point = args.get("lot", dict(x=lot["ext_x"], y=lot["ext_y"]))
                lot = planning.Planner(self).prepare(point, None, args)
                self.s["sites"][key] = lot
            elif "lot" in args:
                raise Rejected("旧地图仅支持原地块。")
            if housing.occupied(self.engine, self.rid, lot):
                raise Rejected("预定地块上有人，请先让开施工区域。")
            self.pay(key, "construct", spec["build"])
            self.finish_shop(key, lot)
        elif op == "expand" and b and b["level"] < (4 if self.s.get("district_version") else 2):
            price = upgrade(key, b["level"])
            self.pay(key, "expand", price)
            if self.s.get("district_version"):
                room = self.s["rooms"][b["space_id"]]
                if b["level"] == 1:
                    rooms.expand(self.engine, b["space_id"], room, spec["equipment"], self.rid)
                else:
                    # Keep customized layouts and active work intact when fitting new finishes.
                    room["revision"] += 1
            else:
                extra = self.engine.place_from_blueprint("default_" + spec["equipment"], b["space_id"], 8, 3)
                self.engine._world["entities"][extra["entity_id"]].update(
                    traits={}, business_asset=dict(realm=self.rid, kind="town_station"))
            b["level"] += 1
            tier = TIERS[key][b["level"]-1]
            council.record(self.s, "upgrade", spec["name"]+"升级为"+tier, key=key,
                           amount=-price, milestone="upgrade:"+key+str(b["level"]))
        else:
            raise Rejected("设施状态不允许该操作。")
        validate_town(self.engine._world, self.rid, self.s)

    def finish_shop(self, key, lot):
        spec = PLANS[key]
        petition = self.petitions[key]
        sid = self.rid + "_" + key
        if self.s.get("district_version"):
            slots = rooms.build(self.engine, self.rid, self.s, key, sid, spec["name"], lot)
        else:
            slots = self._legacy_shop(key, spec, sid, lot)
        self.facilities[key] = dict(space_id=sid, **slots, level=1, worker="",
                                    status="空缺", served=0, missed=0, last_served=0, last_missed=0, losses={})
        fit_store(self.engine._world, self.rid, self.facilities[key])
        petition["status"] = "built"

    def _legacy_shop(self, key, spec, sid, lot):
        self.engine._town_build_parent = self.rid
        try:
            self.engine.create_building_subworld(self.rid, name=spec["name"], role=key, **lot,
                                                  interior_floor_tile="dark_wood" if key == "cafe" else "carpet_blue",
                                                  interior_space_id=sid, building_id=sid, roof_color=spec["roof"])
        finally:
            self.engine._town_build_parent = None
        station = self.engine.place_from_blueprint("default_" + spec["equipment"], sid, 4, 3)
        return dict(station=station["entity_id"], counter=interiors.furnish(self.engine, sid, key))

    def pay(self, key, kind, amount):
        transfer(self.s, "treasury", "external/" + kind, amount, kind, key, business_id=key)
        self.s["town_opening"] -= amount

    def post(self, key, aid):
        if key=="arcade" and aid and culture.occupied(self.s,aid):
            raise Rejected("这位居民已参加晚间活动，请先调整排期。")
        self.facilities[key].update(worker=aid, status="待上班" if aid else "空缺")
        if aid:
            self.petitions[key]["issues"].pop("空岗", None)
            if self.dev and (self.clock["minute"] != 360 or self.dev.d["start"] != "grown"):
                council.record(self.s, "post", self.actors[aid]["name"]+"接手了"+PLANS[key]["name"], key=key, actor=aid)

    def step(self):
        if self.s["awaiting_homes"]:
            raise Rejected("请先确认公寓安置。")
        self.clock["minute"] += 1
        t = self.minute % 1440
        self.s["weather"], _ = weather.advance_weather(
            self.s["weather"], self.minute, realm_seed=str(self.s["seed"]))
        if self.s.get("village"):
            if self.s.get("outdoors"):
                if t==360:
                    harvest.renew(self)
                fields.rain(self)
            community.step(self)
        if self.dev:
            self.dev.step()
        self.life.step()
        if t == 1320:
            self.life.settle()
            day = account_day(self.s)
            self.s["daily_reports"][str(day)] = self.report()
            visitors.settle(self.s)
            self.clock["last_closed_day"] = day
            self.s["opening"] = self.s["accounts"]["treasury"]
            for b in self.facilities.values():
                b.update(last_served=b["served"], last_missed=b["missed"], served=0, missed=0,
                         losses={}, visits=0, attendance={})
            if day >= 30:
                self.s["orders"] = {k: o for k, o in self.s["orders"].items() if o["day"] > day - 30}
                self.s["ledger"] = [r for r in self.s["ledger"] if r["day"] > day - 30]
                self.s["command_receipts"] = {k: v for k, v in self.s["command_receipts"].items()
                                              if v["day"] > day - 30}
