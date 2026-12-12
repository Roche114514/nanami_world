"""Cash transfers and accruals for one store. All values are integral G."""
from .state import RULES, Rejected, integer


def account_day(s):
    return s["clock"]["last_closed_day"] + 1


def transfer(s, payer, recipient, amount, kind, source, *, business_id="cafe_01", **extra):
    integer(amount)
    accounts = s["accounts"]
    if not payer.startswith("external/"):
        if accounts[payer] < amount:
            raise Rejected("余额不足，无法完成这笔交易。", "insufficient_funds")
        accounts[payer] -= amount
    if not recipient.startswith("external/"):
        accounts[recipient] += amount
    s["sequence"] += 1
    row = dict(id=s["sequence"], minute=s["clock"]["minute"], day=account_day(s),
               business_id=business_id, amount=amount, kind=kind, source=source, to=recipient, **extra)
    row["from"] = payer
    s["ledger"].append(row)
    return row["id"]


def pay_due(s, key, payer, recipient, due, kind):
    total = s["debts"].get(key, 0) + due
    paid = min(total, s["accounts"][payer])
    if total:
        transfer(s, payer, recipient, paid, kind, key, accrued=due)
    if total > paid:
        s["debts"][key] = total - paid
    else:
        s["debts"].pop(key, None)


def report(s):
    day = account_day(s)
    rows = [r for r in s["ledger"] if r["day"] == day]
    def total(kind, field="amount"):
        return sum(r[field] for r in rows if r["kind"] == kind)
    sales = total("sale")
    rent = total("rent")
    wages = total("wage", "accrued")
    upkeep = total("maintenance", "accrued")
    costs = total("sale", "cost")
    cash = s["accounts"]["treasury"]
    external = sum(r["amount"] * (r["from"].startswith("external/") - r["to"].startswith("external/"))
                   for r in rows)
    return dict(day=day, opening=s["opening"], cash=cash, change=cash - s["opening"],
                sales=sales, sold=sum(r["kind"] == "sale" for r in rows), purchases=total("purchase"),
                machines=total("machine") - total("refund"), wages=wages, paid=total("wage"), rent=rent,
                maintenance=upkeep, debts=dict(s["debts"]), costs=costs, external=external,
                profit=sales + rent - wages - upkeep - costs, lost=dict(s["lost"]))


def close_day(s, slots):
    day = account_day(s)
    # A short contract can expire while wages are still owed.
    for key in sorted(s["debts"]):
        if key.startswith("wage/") and key[5:] not in s["contracts"]:
            pay_due(s, key, "treasury", "actor/" + key[5:], 0, "wage")
    for aid, c in sorted(s["contracts"].items()):
        wallet = "actor/" + aid
        pay_due(s, "wage/" + aid, "treasury", wallet, c["wage"] if c["attendance"] else 0, "wage")
        pay_due(s, "rent/" + aid, wallet, "treasury", c["rent"], "rent")
        c["attendance"] = 0
        c["status"] = "已下班"
    upkeep = RULES[s["difficulty"]]["maintenance"] * slots
    pay_due(s, "maintenance", "treasury", "external/service", upkeep, "maintenance")
    s["daily_reports"][str(day)] = report(s)
    s["clock"]["last_closed_day"] = day
    s["opening"] = s["accounts"]["treasury"]
    s["lost"] = {}
    if s["debts"]:
        s["warning"] = "有未付账款，已暂停。余额补足后下次日结自动补付。"
        s["clock"]["speed"] = 0
    if day >= 30:
        s["ledger"] = [r for r in s["ledger"] if r["day"] > day - 30]
        s["orders"] = {k: v for k, v in s["orders"].items() if v["day"] > day - 30}
        s["command_receipts"] = {k: v for k, v in s["command_receipts"].items() if v["day"] > day - 30}
