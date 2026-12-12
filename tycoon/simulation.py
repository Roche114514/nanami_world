"""Single-café rules. Invocation order depends on simulated minutes only."""
from hashlib import sha256
from copy import deepcopy

from .. import weather
from . import logistics
from .state import ITEMS, RULES, Rejected, integer
from .economy import account_day, report, close_day, transfer


class Cafe:
    def __init__(self, state, site):
        self.s = state
        self.site = site
        self.shop = state["businesses"]["cafe_01"]
        self.clock = state["clock"]
        self.batches = site.batches()
        self.storage = site.batches("storage")

    @property
    def minute(self):
        return self.clock["minute"]

    @property
    def slots(self):
        return self.site.slots()

    def inventory(self):
        return logistics.quantities(self.batches, logistics.held_units(self.s["reservations"]))

    def has_output_room(self):
        return self.inventory()["latte"] + len(self.s["jobs"]) < RULES["display_capacity"]

    def summary(self):
        current = report(self.s)
        return deepcopy(dict(realm_id=self.site.realm, revision=self.s["revision"], clock=self.clock,
                             difficulty=self.s["difficulty"], shop=self.shop, slots=self.slots,
                             stock=self.inventory(), jobs=self.s["jobs"], queue=self.queue(),
                             reservations=self.s["reservations"], storage=logistics.quantities(self.storage, {}),
                             employees=self.s["contracts"], accounts=self.s["accounts"], today=current,
                             last=self.s["daily_reports"].get(str(current["day"] - 1)),
                             warning=self.s["warning"], rules=RULES, weather=self.s["weather"]["current"]))

    def add(self, item, quantity, cost, source):
        eid, batch = self.site.make_batch(item, quantity, cost, self.minute, source)
        self.batches[eid] = batch
        return eid

    def take(self, item, batch_id=None):
        for eid, batch in self.batches.items():
            if batch["item"] == item and (batch_id is None or eid == batch_id):
                cost = batch["cost"] // batch["quantity"]
                batch["quantity"] -= 1
                batch["cost"] -= cost
                if not batch["quantity"]:
                    self.site.remove_batch(eid)
                    del self.batches[eid]
                return eid, cost
        raise Rejected(f"{ITEMS[item]}库存不足。", "out_of_stock")

    def purchase(self, item, qty, location):
        if location not in ("counter", "storage"):
            raise Rejected("收货地点无效。")
        if item not in RULES["prices"]:
            raise Rejected("供应商只出售咖啡豆和牛奶。")
        amount = integer(qty, 1, 100) * RULES["prices"][item]
        task = self.shop.get("haul") or {}
        carrying = task.get("quantity", 0) if task.get("stage") == "carrying" and task["item"] == item else 0
        bins = logistics.quantities(self.storage, {})
        if self.inventory()[item] + bins[item] + carrying + len(self.s["reservations"]) + qty > 500:
            raise Rejected("每种原料最多存放 500 份。", "reserved")
        eid = self.add(item, qty, amount, "supplier")
        if location == "storage":
            self.site.put_batch(eid, "storage")
            self.storage[eid] = self.batches.pop(eid)
        transfer(self.s, "treasury", "external/supplier", amount, "purchase", eid,
                 item=item, quantity=qty, destination=location)
        if self.can_brew() and not self.s["debts"]:
            self.s["warning"] = ""

    def can_brew(self):
        stock = self.inventory()
        return stock["coffee_beans"] > 0 and stock["milk"] > 0

    def brew(self, operator):
        if not 360 <= self.minute % 1440 <= 1320 - RULES["duration"]:
            raise Rejected("请在 06:00 至 21:56 之间开工。")
        logistics.reserve(self.s, self.batches, operator, self.slots)
        if not self.can_brew() and not self.s["warning"]:
            self.s["warning"] = "原料已用完，请补货。"
            self.clock["speed"] = min(1, self.clock["speed"])

    def queue(self):
        return [self.s["orders"][oid] for oid in self.s["visitors"]]

    def lose(self, oid, reason):
        self.s["visitors"].pop(oid)
        self.s["orders"][oid].update(status=reason, finished=self.minute)
        lost = self.s["lost"]
        lost[reason] = lost.get(reason, 0) + 1

    def arrive(self):
        oid = f"v{self.minute}"
        roll = sha256(f"{self.s['seed']}:{self.minute}:cafe".encode()).digest()
        price = self.shop["price"]
        budget = 25 + roll[0] % 16
        self.s["visitors"][oid] = {"budget": budget}
        self.s["orders"][oid] = dict(id=oid, day=account_day(self.s), price=price, status="排队",
                                     start=self.minute, expires=self.minute + 30)
        if price > min(budget, 26 + roll[1] % 10):
            self.lose(oid, "定价过高")
        elif len(self.s["visitors"]) > 5:
            self.lose(oid, "队伍过长")

    def sell(self, oid, operator):
        if not self.shop["open"] or not self.s["visitors"] or oid != next(iter(self.s["visitors"])):
            raise Rejected("请先开店并选择队首待付款订单。")
        order = self.s["orders"][oid]
        buyer = self.s["visitors"][oid]
        if order["status"] != "排队" or order["expires"] <= self.minute or order["price"] > buyer["budget"]:
            raise Rejected("订单已失效或顾客预算不足。")
        eid, cost = self.take("latte")
        transfer(self.s, "external/" + oid, "treasury", order["price"], "sale", oid,
                 cost=cost, batch=eid, operator=operator)
        buyer["budget"] -= order["price"]
        order.update(status="已付款取货", operator=operator, batch=eid, finished=self.minute)
        del self.s["visitors"][oid]

    def close(self):
        self.shop["open"] = False
        for oid in list(self.s["visitors"]):
            self.lose(oid, "打烊")

    def command(self, args):
        op = args.get("operation")
        if args.get("business_id", "cafe_01") != "cafe_01":
            raise Rejected("店铺不存在。")
        if op == "speed":
            speed = integer(args.get("speed"), 0, 8)
            if speed not in (0, 1, 3, 8):
                raise Rejected("速度只支持 0、1、3、8 倍。")
            self.clock["speed"] = speed
        elif op == "skip_night":
            t = self.minute % 1440
            if 360 <= t < 1410 or self.s["jobs"] or self.shop.get("haul") or self.s["activities"] or not self.site.can_sleep():
                raise Rejected("23:30 后全员休息且无待办时才能跳夜。")
            for _ in range((360 - t) % 1440):
                self.step()
        elif op in ("undo_machine", "redo_machine", "buy_machine", "upgrade"):
            self.equipment(op)
        elif op == "cancel_brew":
            logistics.release(self.s, "player", integer(args.get("job_id"), 1))
        elif op == "purchase":
            self.purchase(args.get("item_id"), args.get("quantity"), args.get("destination", "counter"))
        elif op == "haul":
            self.dispatch()
        elif op == "price":
            self.shop["price"] = integer(args.get("price"), 1, 999)
        elif op == "open":
            if not 360 <= self.minute % 1440 < 1320:
                raise Rejected("06:00 后可以开门，08:30 开始接待游客。")
            self.shop["open"] = True
        elif op == "close":
            self.close()
        elif op in ("brew", "sell"):
            if not self.slots:
                raise Rejected("请先购置咖啡机。")
            if not self.site.player_ready():
                raise Rejected("请先到咖啡馆柜台旁（咖啡机前）再操作。", "unreachable")
            if op == "brew":
                self.brew("player")
            else:
                self.sell(args.get("order_id"), "player")
        elif op in ("hire", "temp", "helper"):
            self.hire(op)
        else:
            raise Rejected("不支持的经营操作。")

    def equipment(self, op):
        if self.s["jobs"]:
            raise Rejected("请先等待加工完成或解除预留。", "reserved")
        previous = self.shop.get("equipment_change")
        if op in ("undo_machine", "redo_machine"):
            if not previous or previous["undone"] != (op == "redo_machine"):
                raise Rejected("设备已经投产、结算或变更，原操作无法撤销或重做。")
            if op == "undo_machine":
                if self.shop.get("helper") in self.s["contracts"]:
                    raise Rejected("第二工位已有短工合约。", "reserved")
                self.site.reverse_install()
                transfer(self.s, "external/equipment", "treasury", previous["cost"], "refund",
                         previous["operation"], reversal_of=previous["entry"])
                previous["undone"] = True
                return
            op = previous["operation"]
        if self.slots != (0 if op == "buy_machine" else 1):
            raise Rejected("当前设备等级不符。")
        cost = RULES["machine" if not self.slots else "upgrade"]
        entry = transfer(self.s, "treasury", "external/equipment", cost, "machine", op)
        self.site.install()
        self.shop["equipment_change"] = dict(operation=op, entry=entry, cost=cost, undone=False)

    def hire(self, op):
        temporary = op != "hire"
        helper = op == "helper"
        if helper and (self.slots != 2 or self.shop["candidate"] not in self.s["contracts"]):
            raise Rejected("请先雇佣小满并升级双槽机。")
        if self.shop.get("helper" if helper else "candidate") in self.s["contracts"]:
            raise Rejected("此岗位已有店员。", "reserved")
        if not 360 <= self.minute % 1440 < 1080:
            raise Rejected("请在 06:00 到 18:00 之间雇佣店员。")
        aid = self.site.hire_helper() if helper else self.shop["candidate"]
        worker = self.site.for_worker(aid)
        worker.check_worker(temporary)
        self.s["contracts"][aid] = dict(name=worker.name(), wage=RULES["wage"], temporary=temporary,
                                       rent=0 if temporary else RULES["rent"], attendance=0,
                                       status="等待上班", start=510, end=1080)
        self.s["accounts"].setdefault("actor/" + aid, 0)

    def dispatch(self):
        aid = self.shop["candidate"]
        contract = self.s["contracts"].get(aid)
        if not contract or contract["temporary"]:
            raise Rejected("请先正式雇佣小满。")
        if self.shop.get("haul") or aid in self.s["jobs"]:
            raise Rejected("小满正在处理其他工单。", "reserved")
        if not contract["start"] <= self.minute % 1440 < contract["end"] - 20:
            raise Rejected("请在 08:30 至 17:40 之间派发搬货工单。")
        if not self.storage:
            raise Rejected("储物柜没有待搬原料。", "out_of_stock")
        eid = next(iter(self.storage))
        item = self.storage[eid]
        self.shop["haul"] = dict(batch=eid, item=item["item"], quantity=item["quantity"],
                                 stage="pickup", started=self.minute, worker=aid, status="待取货")

    def deliver(self, contract, task):
        status = self.site.carry(task)
        task["status"] = contract["status"] = status
        if status in ("等待店员返岗", "通路受阻", "门未连通或已锁", "店员背包已满"):
            return
        contract["attendance"] += 1
        if task["stage"] == "done":
            eid = task["batch"]
            self.batches[eid] = self.site.batches()[eid]
            self.storage.pop(eid, None)
            transfer(self.s, "treasury", "treasury", 0, "haul", eid,
                     operator=task["worker"], quantity=task["quantity"], item=task["item"],
                     started=task["started"])
            del self.shop["haul"]
            if self.can_brew() and not self.s["debts"]:
                self.s["warning"] = ""
        elif task["stage"] == "carrying":
            self.storage.pop(task["batch"], None)

    def staff(self, t):
        for aid, c in sorted(self.s["contracts"].items()):
            working = c["start"] <= t < c["end"]
            task = self.shop.get("haul")
            if working and task and task["worker"] == aid:
                self.deliver(c, task)
                continue
            if aid == self.shop.get("helper") and t >= c["end"] and c["status"] == "已下班":
                continue
            status = self.site.for_worker(aid).staff_status(working, t)
            c["status"] = status
            if status != "在岗":
                continue
            c["attendance"] += 1
            if aid in self.s["jobs"] or not self.shop["open"] or not self.s["visitors"]:
                continue
            if self.inventory()["latte"]:
                self.sell(next(iter(self.s["visitors"])), aid)
            elif len(self.s["visitors"]) <= len(self.s["jobs"]):
                c["status"] = "等待出杯"
            elif (self.can_brew() and self.has_output_room() and len(self.s["jobs"]) < self.slots
                  and t + RULES["duration"] < c["end"]):
                self.brew(aid)
                c["status"] = "制作拿铁"
            else:
                c["status"] = "缺少原料" if not self.can_brew() else "等待工位"

    def step(self):
        self.clock["minute"] += 1
        t = self.minute % 1440
        self.s["weather"], _ = weather.advance_weather(
            self.s["weather"], self.minute, realm_seed=str(self.s["seed"]))
        for operator, job in sorted(self.s["jobs"].items()):
            ticket = self.s["reservations"].get(operator)
            if ticket and self.minute >= ticket["expires"]:
                logistics.release(self.s, operator, job["id"])
                if not self.s["debts"]:
                    self.s["warning"] = "工位空置 15 分钟，预留已解除。"
                continue
            if not (self.site.player_ready() if operator == "player" else self.site.for_worker(operator).worker_ready()):
                job["blocked"] = "请回咖啡机旁" if operator == "player" else "等待店员返岗"
                continue
            job.pop("blocked", None)
            if ticket:
                logistics.start(self.s, operator, self.take)
            if job["remaining"] == 1 and self.inventory()["latte"] >= RULES["display_capacity"]:
                job["blocked"] = "陈列柜已满"
                continue
            job["remaining"] -= 1
            if not job["remaining"]:
                product = self.add("latte", 1, job["cost"], job["id"])
                transfer(self.s, "treasury", "treasury", 0, "production", product, job_id=job["id"],
                         inputs=job["inputs"], cost=job["cost"], operator=operator, started=job["started"])
                del self.s["jobs"][operator]
        for oid in list(self.s["visitors"]):
            if self.s["orders"][oid]["expires"] <= self.minute:
                self.lose(oid, "排队超时" if self.inventory()["latte"] else "断货")
        if self.shop["open"] and 510 <= t <= 1314:
            interval = 8 if 510 <= t < 600 or 720 <= t < 810 or 1080 <= t < 1170 else 20
            if (t - 510) % interval == 0:
                self.arrive()
        self.staff(t)
        if not self.s["contracts"] and (t >= 1320 or t <= 480):
            self.site.staff_status(False, t)
        if t == 1320 and self.clock["last_closed_day"] < self.minute // 1440 + 1:
            self.close()
            close_day(self.s, self.slots)
            self.shop.pop("equipment_change", None)
            self.s["contracts"] = {a: c for a, c in self.s["contracts"].items() if not c["temporary"]}
        if t == 360 and not self.s["debts"]:
            self.s["warning"] = ""
