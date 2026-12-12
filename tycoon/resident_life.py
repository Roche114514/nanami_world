"""Local resident simulation. Only a completed face-to-face order can produce revenue."""
from ..tycoon_site import Commute
from .economy import account_day, transfer
from .housing import room
from .petitions import observe_visit
from .council import record
from .profiles import accomplished
from . import culture, visitors

SHIFTS = {"cafe": 540, "arcade": 900}
HOURS = 6


def duration(key, level, person):
    special = person["talent"] == {"cafe": "手冲专精", "arcade": "调试专精"}[key]
    return max(3, 21 - 2 * person["skills"][key] - 5 * (level - 1) - 3 * special)


def fit_store(world, rid, b):
    entities = world["entities"]
    counter = entities.get(b.get("counter")) or next(
        e for e in entities.values() if e["space_id"] == b["space_id"]
        and e["blueprint_id"] == "default_desk" and e["z"] == 0)
    counter.update(traits={}, business_asset=dict(realm=rid, kind="town_counter", kits=[]))
    entities[b["station"]].update(traits={}, business_asset=dict(realm=rid, kind="town_station"))
    b.update(counter=counter["entity_id"], queue=[], attendance={}, visits=0)


class ResidentLife:
    def __init__(self, town, plans):
        self.town, self.plans = town, plans
        self.state, self.rid = town.s, town.rid
        self.people, self.actors, self.shops = town.people, town.actors, town.facilities
        self.entities = town.engine._world["entities"]
        self.cash = self.state["accounts"]
        self.routes = {aid: Commute(town.engine, self.rid, aid)
                       for aid in (*self.people, *self.state["visitors"])}

    def customer(self, aid):
        return self.people.get(aid) or self.state["visitors"][aid]

    def wallet(self, aid):
        if aid in self.people:
            return self.cash["actor/"+aid]
        return self.state["visitors"][aid]["budget"]

    def walk(self, aid, eid, activity):
        r, a = self.customer(aid), self.actors[aid]
        target = self.entities[eid]
        result = self.routes[aid].travel(a, target, stride=3)
        r["activity"] = activity if result == "到达" else activity + " · " + result
        return result

    def near(self, aid, eid):
        a, e = self.actors[aid], self.entities[eid]
        return a["space_id"] == e["space_id"] and self.town.engine.chebyshev_distance(a, e) <= 1

    def rest(self, aid, eid, posture):
        """Claim a real furnishing only after walking to it. No shared seats."""
        actor, item = self.actors[aid], self.entities[eid]
        seat = item["traits"].get("restable")
        if not seat or seat.get("occupied_by") or not self.near(aid, eid):
            return False
        if any(other != aid and not a.get("is_player") and a["space_id"] == item["space_id"] and
               (a["x"],a["y"]) == (item["x"],item["y"]) for other,a in self.actors.items()):
            return False
        if (actor["x"],actor["y"]) != (item["x"],item["y"]):
            actor.update(x=item["x"], y=item["y"])
            self.town.engine._record_teleport_locked(actor)
        actor.update(resting_on_id=eid, posture=posture)
        self.people[aid]["using_id"] = eid
        seat["occupied_by"] = aid
        return True

    def enjoy(self, aid, task):
        key = task["key"]
        person = self.people[aid]
        activity = {"cafe":"享用咖啡", "kitchen":"吃热饭", "arcade":"玩街机"}[key]
        person["activity"] = activity
        if not self.state.get("district_version") or key == "arcade":
            return
        sid = self.rid+"_"+key
        plan = self.state["rooms"][sid]
        taken = {p["task"].get("seat") for other,p in self.people.items() if other != aid}
        seats = [eid for eid,f in plan["fixtures"].items() if f["design"] in ("chair","bench")
                 and eid in self.entities and eid not in taken and not
                 self.entities[eid]["traits"].get("restable",{}).get("occupied_by")]
        if not seats:
            task.pop("seat",None)
            return
        if task.get("seat") not in seats:
            task["seat"] = min(seats, key=lambda i: self.town.engine.chebyshev_distance(self.actors[aid],self.entities[i]))
        eid = task["seat"]
        if self.walk(aid,eid,"寻找空座") == "到达" and self.rest(aid,eid,"sitting"):
            person["activity"] = activity

    def kits(self, shop):
        return self.entities[shop["counter"]]["business_asset"]["kits"]

    def shift(self, aid):
        return next((k for k, b in self.shops.items() if b["worker"] == aid
                     and SHIFTS[k]-45 <= self.t < SHIFTS[k]+360), "")

    def choose(self, aid, r, index):
        """Filter closed, unaffordable and already attempted visits before comparing needs."""
        if self.t < 360 or self.t >= 1290 or (not self.town.dev and r["energy"] < 15):
            return dict(kind="home")
        # Preferences affect leisure, never a scheduled shift, delivery or meal.
        profile = r.get("profile", {})
        routine = profile.get("routine")
        trait = profile.get("trait")
        if routine == "夜猫子" and self.t < 420:
            return dict(kind="break", target=r["bed"], until=self.now + 420-self.t)
        if (routine == "早起" or r.get("quiet_until",0)>=self.day) and self.t >= 1200:
            return dict(kind="break", target=r["bed"], until=self.now + 1260-self.t)
        choices = []
        for key, b in sorted(self.shops.items()):
            elapsed = self.t - SHIFTS[key]
            earliest = 20 + index * 3
            if key == "cafe":
                earliest += {"早起": -15, "夜猫子": 45}.get(routine, 0)
            if (earliest <= elapsed < 290 and b["worker"] != aid
                    and r["last_visit"].get(key) != self.day and r["needs"][key] >= 60
                    and self.cash["actor/" + aid] >= self.plans[key]["price"]):
                choices.append((r["needs"][key] + 15 * (key == r["wish"]), key))
        if choices:
            key = max(choices)[1]
            r["last_visit"][key] = self.day
            return dict(kind="visit", key=key, until=self.now+85)
        if (self.shops and self.t < 1140 and self.cash["actor/"+aid] < 25
                and self.cash["treasury"] >= 25 and r.get("cleanup_day") != self.day):
            r["cleanup_day"] = self.day
            return dict(kind="cleanup", left=45, until=self.now+100)
        if self.t >= 1260:
            return dict(kind="home")
        # A shared meeting point in the evening, alternating otherwise.
        lamps = sorted({p["plaza"] for p in self.people.values()},
                       key=lambda eid: self.entities[eid]["x"])
        garden = self.state.get("village", {}).get("park")
        if garden:
            lamps = garden["seats"]
        if self.t >= 1200:
            seat = lamps[(index//2+self.day) % 2] if garden else lamps[0]
            return dict(kind="social", target=seat, until=self.now + 1260-self.t)
        slot = (self.t // 90 + index) % 3
        if (slot == 2 and trait not in ("开朗", "外向", "活泼")
                or slot == 1 and trait in ("内向", "慢热", "安静")):
            return dict(kind="break", target=r["bed"], until=self.now+48)
        return dict(kind="social", target=lamps[slot % len(lamps)], until=self.now+65)

    def prepare(self):
        """Count kits already in production. A second workstation permits parallel prep."""
        for key, b in sorted(self.shops.items()):
            if (not b["worker"] or not SHIFTS[key]-180 <= self.t < SHIFTS[key]-20
                    or self.cash["treasury"] < self.plans[key]["cost"]):
                continue
            count = sum(r["task"].get("kind") == "supply" and r["task"]["key"] == key
                        for r in self.people.values())
            target = len(self.people)-1 + visitors.forecast(self.town, key)
            if count >= min(2, b["level"]) or len(self.kits(b)) + count >= target:
                continue
            free = [a for a, r in self.people.items() if not self.shift(a)
                    and not (self.town.dev and self.town.dev.on_shift(a))
                    and r["task"].get("kind") in (None, "social", "break", "home")
                    and self.active(a) and r["energy"] >= 20 and r.get("retry", 0) <= self.now]
            if free:
                aid = min(free, key=lambda a: (self.cash["actor/"+a], a))
                self.people[aid]["task"] = dict(kind="supply", key=key, left=12, until=self.now+65)

    def supply(self, aid, task):
        key = task["key"]
        b = self.shops[key]
        if not b["worker"] or self.t >= SHIFTS[key] or self.now >= task["until"]:
            self.people[aid].update(task={}, retry=self.now+60)
            return
        if self.walk(aid, b["counter"], "备制原料" if key == "cafe" else "准备机台耗材") != "到达":
            return
        task["left"] -= 1
        if task["left"] > 0:
            return
        cost = self.plans[key]["cost"]
        if self.cash["treasury"] >= cost:
            batch = transfer(self.state, "treasury", "actor/"+aid, cost, "supplies", aid,
                             business_id=key, operator=aid, quantity=1)
            self.kits(b).append(dict(batch=batch, producer=aid, cost=cost))
        self.people[aid]["task"] = {}

    def visit(self, aid, task):
        key = task["key"]
        shop = self.shops[key]
        if self.now >= task["until"] or self.t >= SHIFTS[key]+360:
            self.cancel(aid, "等待超时")
            return
        if self.walk(aid, shop["counter"], "前往" + self.plans[key]["name"]) != "到达":
            return
        oid = f"{self.day}/{key}/{aid}"
        order = dict(day=self.day, id=oid, buyer=aid, key=key, arrived=self.now,
                     price=self.plans[key]["price"], status="排队")
        if aid in self.state["visitors"]:
            order.update(guest=True, buyer_name=self.actors[aid]["name"],
                         price=visitors.price(order["price"],shop["level"]))
        self.state["orders"][oid] = order
        shop["queue"].append(oid)
        shop["visits"] += 1
        task.update(kind="queue", order=oid, until=self.now+75)
        if not shop["worker"]:
            self.cancel(aid, "空岗")

    def cancel(self, aid, reason):
        r = self.customer(aid)
        task = r["task"]
        if task.get("kind") == "queue":
            order = self.state["orders"][task["order"]]
            shop = self.shops[order["key"]]
            shop["queue"].remove(order["id"])
            order.update(status="取消", reason=reason, ended=self.now)
            if order.get("kit"):
                order["waste"] = order["kit"]["cost"]
            if aid in self.people:
                observe_visit(self.state, order["key"], aid, reason)
            else:
                shop["missed"] += 1
                shop["losses"][reason] = shop["losses"].get(reason, 0) + 1
            record(self.state, "lost", self.actors[aid]["name"]+"未能消费 · "+reason,
                   key=order["key"], actor=aid)
        r.update(task={}, activity=reason)

    def station_order(self, key, b):
        """An employee has two hands, but two loaded machines can run simultaneously."""
        orders = [self.state["orders"][oid] for oid in b["queue"]]
        if b["level"] < 2 or not self.state.get("district_version"):
            return orders[0], b["station"]
        slots = self.state["rooms"][b["space_id"]]["slots"]
        stations = (b["station"], slots["extra"])
        occupied = {e for e in stations if key == "arcade" and self.now < b.get(
            "occupied_until" if e == b["station"] else "extra_until", 0)}
        for o in orders:
            if o["status"] != "排队":
                occupied.add(o.get("station", b["station"]))
            if o["status"]=="加工" and o.get("loaded"):
                o["left"] -= 1
                if not o["left"]:
                    o["status"] = "待交付"
        for o in orders:
            if o["status"]=="待交付" or o["status"]=="加工" and not o.get("loaded"):
                return o, o.get("station", b["station"])
        slot = next((e for e in stations if e not in occupied), "")
        if slot:
            for o in orders:
                if o["status"]=="排队":
                    return o, slot
        return None, b["station"]

    def serve(self, key, b, aid):
        """Walk to counter, take a kit, work at the station, return to hand over."""
        if not b["queue"]:
            return self.walk(aid, b["station"], "在岗待客")
        order, station = self.station_order(key,b)
        if not order:
            return self.walk(aid, station, "照看设备")
        buyer = order["buyer"]
        approaching = key == "arcade" and order["status"] == "待交付"
        if (self.actors[buyer]["space_id"] != b["space_id"]
                or not approaching and not self.near(buyer, b["counter"])):
            self.cancel(buyer, "离开队伍")
            return "到达"
        if order["status"] == "排队":
            status = self.walk(aid, b["counter"], "接单取料")
            if status != "到达":
                return status
            if self.wallet(buyer) < order["price"]:
                self.cancel(buyer, "余额不足")
            elif not self.kits(b):
                self.cancel(buyer, "缺料")
            else:
                order.update(status="加工", started=self.now, kit=self.kits(b).pop(0),
                             left=duration(key, b["level"], self.people[aid]), operator=aid, station=station)
            return status
        if order["status"] == "加工":
            status = self.walk(aid, station, "冲煮咖啡" if key == "cafe" else "调试机台")
            if status == "到达":
                order["loaded"] = True
                order["left"] -= 1
                if not order["left"]:
                    order["status"] = "待交付"
            return status
        target = b["counter"] if key == "cafe" else station
        status = self.walk(aid, target, "交付咖啡" if key == "cafe" else "协助开机")
        if status != "到达":
            return status
        if key == "arcade" and not self.near(buyer, target):
            self.walk(buyer, target, "前往机台")
            return status
        occupied = "occupied_until" if station == b["station"] else "extra_until"
        if key == "arcade" and self.now < b.get(occupied, 0):
            return status
        if self.wallet(buyer) < order["price"]:
            self.cancel(buyer, "余额不足")
            return status
        details = dict(business_id=key, operator=aid, quantity=1, batch=order["kit"]["batch"])
        if order.get("guest"):
            entry = visitors.income(self, buyer, order["price"], "income", order["id"], **details)
        else:
            entry = transfer(self.state, "actor/"+buyer, "treasury", order["price"], "income",
                             order["id"], **details)
        order.update(status="成交", ended=self.now, receipt=entry, delivered_by=aid)
        b["queue"].remove(order["id"])
        b["served"] += 1
        record(self.state, "sale", self.actors[buyer]["name"]+("买了一杯咖啡" if key=="cafe" else "玩了一局街机"),
               key=key, actor=buyer, amount=order["price"], milestone="sale:"+key)
        accomplished(self.town, aid, key)
        customer = self.customer(buyer)
        customer["needs"][key] = 0
        customer["task"] = dict(kind="enjoy", key=key, until=self.now+(12 if key == "cafe" else 25))
        if key == "arcade":
            b[occupied] = customer["task"]["until"]
        if buyer in self.people:
            observe_visit(self.state, key, buyer, "")
        return status

    def employee(self, key, b):
        aid = b["worker"]
        if not aid:
            b["status"] = "空缺"
            return
        if self.shift(aid) != key:
            b["status"] = "休息中"
            return
        if not self.active(aid):
            b["status"] = "缺勤"
            return
        if self.t < SHIFTS[key]:
            status = self.walk(aid, b["station"], "上班准备")
        else:
            status = self.serve(key, b, aid)
        b["status"] = "在岗" if status == "到达" else status
        if (self.t >= SHIFTS[key] and self.actors[aid]["space_id"] == b["space_id"]
                and status in ("到达", "通勤中") and (status == "到达" or b["attendance"].get(aid))):
            b["attendance"][aid] = b["attendance"].get(aid, 0) + 1

    def active(self, aid):
        a = self.actors[aid]
        return a["actor_status"] == "active" and a["posture"] == "standing"

    def step(self):
        self.now, self.day = self.town.minute, account_day(self.state)
        self.t = self.now % 1440
        # Re-evaluate scheduled rest at the minute boundary so a shift, meal
        # or reassignment can interrupt it. Never release player-initiated rest.
        for aid,r in self.people.items():
            prior = r.pop("using_id",None)
            if prior and self.actors[aid].get("resting_on_id") == prior:
                self.town.engine._clear_actor_rest_locked(self.actors[aid])
        culture.begin(self)
        self.prepare()
        if self.t == 1140 and self.state.get("village"):
            from .community import arrange_visit
            arrange_visit(self)
        for index, (aid, r) in enumerate(sorted(self.people.items())):
            if self.t % 60 == 0 and 360 <= self.t < 1260:
                hobby = r.get("profile", {}).get("hobby", "")
                for key in SHIFTS:
                    interests = ("游戏", "街机", "电竞") if key == "arcade" else ("阅读", "读书", "咖啡", "甜品")
                    bonus = 2 if any(word in hobby for word in interests) else 0
                    r["needs"][key] = min(100, r["needs"][key] + (9 if r["wish"] == key else 5) + bonus)
                r["energy"] = max(0, r["energy"]-4)
                if self.town.dev:
                    r["hunger"] = min(100, r.get("hunger", 0)+8)
            if self.shift(aid) or not self.active(aid):
                if r["task"]:
                    self.cancel(aid, "离开队伍")
                if not self.active(aid):
                    r["activity"] = "暂时无法行动"
                continue
            if culture.attend(self,aid,r):
                continue
            if self.town.dev and self.town.dev.resident(aid, r):
                continue
            task = r["task"]
            if (task.get("kind") in ("social", "break", "enjoy") and self.now >= task["until"]
                    or self.t == 1200 and task.get("kind") in ("social", "break")):
                task = r["task"] = {}
            if not task or task["kind"] == "home" and 360 <= self.t < 1260 and (self.town.dev or r["energy"] >= 30):
                task = r["task"] = self.choose(aid, r, index)
            kind = task["kind"]
            if kind == "visit":
                self.visit(aid, task)
            elif kind == "queue":
                b = self.shops[task["key"]]
                r["activity"] = "排队等候"
                if not b["worker"] or self.now >= task["until"] or self.t >= SHIFTS[task["key"]]+360:
                    cause = b["status"]
                    self.cancel(aid, {"空缺":"空岗", "缺勤":"缺勤", "门未连通或已锁":"通路受阻",
                                      "通路受阻":"通路受阻"}.get(cause, "等待超时"))
            elif kind == "supply":
                self.supply(aid, task)
            elif kind == "enjoy":
                self.enjoy(aid,task)
            elif kind == "cleanup":
                if self.now >= task["until"]:
                    r["task"] = {}
                elif self.walk(aid, r["plaza"], "清扫广场") == "到达":
                    task["left"] -= 1
                    if not task["left"]:
                        if self.cash["treasury"] >= 10:
                            transfer(self.state, "treasury", "actor/"+aid, 10, "cleanup", aid,
                                     business_id="plaza")
                        else:
                            self.state["debts"]["plaza/"+aid] = self.state["debts"].get("plaza/"+aid, 0)+10
                        r["task"] = {}
            elif kind == "social":
                if self.state.get("village", {}).get("park"):
                    from .park import visit
                    if visit(self, aid, task):
                        continue
                host = task.get("host")
                text = ("等朋友来串门" if aid==host else "去找"+self.actors[host]["name"]+"串门") if host else "在广场散步"
                self.walk(aid, task["target"], text)
            else:
                if self.walk(aid, r["bed"], "回家休息") == "到达":
                    if self.state.get("district_version") and self.rest(aid,r["bed"],"resting"):
                        r["activity"] = "小憩" if kind=="break" else "睡觉"
                    if self.t % 30 == 0:
                        quality = room(self.state, aid, r["bed"])["quality"]
                        r["energy"] = max(r["energy"], min(quality + 5, r["energy"] + quality//10))
        visitors.step(self)
        culture.step(self)
        for key, b in sorted(self.shops.items()):
            self.employee(key, b)
        if self.t % 15 == 0:
            self.socialize()

    def socialize(self):
        for aid, r in sorted(self.people.items()):
            if r["task"].get("kind") != "social" or not self.near(aid, r["task"]["target"]):
                continue
            for other, p in self.people.items():
                if (aid >= other or p["task"].get("target") != r["task"]["target"]
                        or not self.near(other, r["task"]["target"])):
                    continue
                r["activity"] = "与" + self.actors[other]["name"] + "聊天"
                p["activity"] = "与" + self.actors[aid]["name"] + "聊天"
                if "host" in r["task"] and r["task"].get("guest")==p["task"].get("guest"):
                    from .community import visit
                    visit(self,r["task"])
                met = r.setdefault("met", {})
                if met.get(other) != self.day:
                    met[other] = self.day
                    r["friends"][other] = p["friends"][aid] = min(10, r["friends"].get(other, 0)+1)
                    if r["friends"][other] == 4:
                        record(self.state, "friend", self.actors[aid]["name"]+"和"+self.actors[other]["name"]+"成了好友", actor=aid)

    def settle(self):
        if self.town.dev:
            self.town.dev.settle()
        for key, b in sorted(self.shops.items()):
            for aid, minutes in b["attendance"].items():
                debt = key + "/" + aid
                self.state["debts"][debt] = self.state["debts"].get(debt, 0) + (minutes*self.people[aid]["wage"]+59)//60
        for debt, owed in sorted(list(self.state["debts"].items())):
            key, aid = debt.split("/", 1)
            paid = min(owed, self.cash["treasury"])
            if paid:
                transfer(self.state, "treasury", "actor/"+aid, paid, "wage", aid, business_id=key,
                         paid_debt=debt)
            if paid == owed:
                del self.state["debts"][debt]
            else:
                self.state["debts"][debt] = owed-paid
