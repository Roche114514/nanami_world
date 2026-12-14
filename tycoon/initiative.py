"""Short, interruptible work orders chosen at the end of a trip.

Housing and construction permits always stay with the mayor. The scheduler
only uses existing stocks and posts. A resident can finish a trip off shift.
"""
from . import culture, council
from .state import Rejected
from .development import CONTRACTS, PLANS, RECIPES, WORK
from .economy import account_day


def automatic(town, aid):
    v = town.s.get("village")
    return bool(v and v["autonomy"] and aid not in v["fixed"] and not town.dev.helping(aid) and not
                any(f["worker"] == aid for f in town.facilities.values()))


def on_shift(town, aid):
    return not shift_pause(town, aid)


def shift_pause(town, aid):
    """Explain the same availability rules used by the work scheduler."""
    d, v = town.dev, town.s["village"]
    r = town.people[aid]
    start = {"夜猫子": 480, "早起": 360}.get(r.get("profile", {}).get("routine"), 405)
    t = town.minute%1440
    hours = 4 if r["energy"] < 35 or r.get("hunger",0) >= 76 else 6
    if r.get("holiday") == account_day(town.s):
        return "今天放假"
    if d.d["attendance"].get(aid, 0) >= hours*60:
        return "今天已收工"
    if r["energy"] <= 14:
        return "体力不足，休息中"
    if not start <= t < 1140:
        return ("明早" if t >= 1140 else "") + f"{start//60:02d}:{start%60:02d} 上班"
    if 740 <= t < 790:
        return "午休到 13:10"
    if culture.occupied(town.s, aid) and t >= (870 if v["focus"]=="arts" else 955):
        return "有演出安排"
    if r.get("hunger",0) >= 48 and (d.stock["meal"] or d.stock["bread"]):
        return "先去吃饭"
    if v["camp"] and not v["camp"]["choice"]:
        return "等待营地安排"
    # Protect the last money for work already done. No infinite new wage debt.
    wages = sum((n*town.people[a]["wage"]+59)//60 for a,n in d.d["attendance"].items())
    if town.s["accounts"]["treasury"] < wages + sum(town.s["debts"].values()) + r["wage"]:
        return "镇库不足以支付时薪"
    return ""


def delivery_goal(town):
    """The community's daily target. A mayor can still take every remaining order."""
    built = town.dev.built
    return 1 + 2*("market" in built) + ("warehouse" in built) + 2*(town.s["village"]["focus"]=="trade")


def choose(town, aid):
    """Score useful actions only. Nothing to do is an ordinary afternoon off."""
    d, v = town.dev, town.s["village"]
    s, stock, project = d.d, d.stock, d.d["project"]
    trained = town.people[aid].get("profile",{}).get("job")
    focus = v["focus"]
    busy = [t["job"] for a,t in d.jobs.items() if a != aid]
    choices = []
    def add(rank, job, item=""):
        if not d.job_allowed(job):
            return
        # Split up at the depot. Help a friend on large builds, but never
        # send three people out for the same four blocks of wood.
        if job in busy and (job != "build" or busy.count(job) >= 2):
            return
        score = rank + (10 if trained == job else 0)
        if focus=="food" and job in ("farm","mill","bakery","kitchen"):
            score += 12
        if focus=="home" and job in ("sawmill","furniture"):
            score += 17
        if focus=="arts" and job=="kitchen" and "hall" in d.built:
            score += 17
        if v["firms"].get(job,{}).get("owner") == aid:
            score += 15
        choices.append((score,job,item))
    # Keep enough for a first cabin, unless the mayor prioritised immediate trade.
    reserve_cabin = not d.d["huts"] and v["focus"] != "trade"
    preserve = {"wood":6 if reserve_cabin else 0,"stone":2 if reserve_cabin else 0}
    if project:
        plan = PLANS[project["key"]]
        needs = {}
        for k,n in project["delivered"].items():
            sent = sum(task["quantity"] for task in d.jobs.values() if task.get("item")==k and task["phase"]=="carry")
            needs[k] = max(0,plan[k]-n-sent)
            preserve[k] = needs[k]
            if stock[k] < needs[k] and stock[k]+d.reserved_space(k) < d.capacity:
                add(112, k)
        if any(stock[k] and n for k,n in needs.items()) or all(project["delivered"][k] == plan[k] for k in needs):
            add(120,"build")
    def room(k, n=1):
        queued = stock[k]+d.reserved_space(k)
        return queued < s["goal"].get(k, d.capacity) and queued+n <= d.capacity
    if town.s.get("outdoors",{}).get("piles"):
        from . import cargo
        pile,_,_ = cargo.choose(town,aid,requested=True)
        if pile:
            add(116,"haul")
    food = len(town.people)
    if not s["crop"] or s["crop"] <= town.minute:
        if room("grain"):
            add(80 if stock["grain"]<4 else 42,"farm")
    if stock["grain"]>=2 and room("meal",4):
        add(89 if stock["meal"] < food else 48,"kitchen")
    for job,(src,qty,out,n,_) in RECIPES.items():
        if job not in d.built or not room(out,n):
            continue
        if stock[src] >= qty+preserve.get(src,0):
            add((87 if out=="bread" and stock[out]<food else 73 if out in ("bread","chair") else 62),job)
        elif src=="wood" and room("wood"):
            add(69,"wood")
    # Keep enough to feed and furnish the town before selling the surplus.
    if v["exports"] and len(s["sold"]) < delivery_goal(town):
        for item in ("bread","chair","meal","flour","board","grain","wood","stone"):
            if (item not in ("wood","stone") and "market" not in d.built or item in s["sold"]
                    or any(t["job"]=="trade" and (t.get("order") or t.get("item"))==item for t in d.jobs.values())):
                continue
            reserve = preserve.get(item, {"bread":food, "meal":food+2*(focus=="arts"), "grain":4,
                                          "flour":2, "board":2,
                                          "chair":int(any(p["bed"] not in v["homes"] for p in town.people.values()))}.get(item,0))
            need = CONTRACTS[item][0]+reserve
            if stock[item] >= need:
                rank = 97 if focus=="trade" else 75 if item not in ("wood","stone") else 46
                if item in ("bread","chair"):
                    rank += 7
                if item=={"home":"chair","food":"bread","arts":"meal"}.get(focus):
                    rank += 5
                if v.get("priority_order") == item:
                    rank = 113
                add(rank,"trade",item)
            elif item in ("wood","stone") and room(item):
                add(73 if v["focus"]=="trade" else 38,item)
    for item, floor in (("wood",12 if focus=="home" else 8),("stone",6 if focus=="home" else 4)):
        if stock[item] < floor and room(item):
            add(22,item)
    return max(choices,key=lambda b:b[0])[1:] if choices else ("","")


def prepare(town, aid):
    if not automatic(town,aid):
        return
    d, v = town.dev, town.s["village"]
    jobs, roles = d.jobs, d.d["roles"]
    old = jobs.get(aid,{})
    if old.get("phase") not in (None, "start"):
        return
    if not on_shift(town,aid):
        jobs.pop(aid,None)
        roles.pop(aid,None)
        return
    if old and (old.get("spent",0) or old.get("chosen",0)+12 > town.minute or
                old.get("bed") or old.get("pile") or old.get("resource")):
        return
    job, order = choose(town,aid)
    if not job:
        jobs.pop(aid,None)
        roles.pop(aid,None)
        return
    roles[aid] = job
    task = jobs[aid] = dict(job=job, phase="start", spent=0, chosen=town.minute)
    if order:
        task["order"] = order
    r = town.people[aid]
    if r.get("first_shift") != account_day(town.s):
        r["first_shift"] = account_day(town.s)
        council.record(town.s, "choice", town.actors[aid]["name"]+"主动接下了"+WORK[job]+"的活", actor=aid, key=job)


def programme(town):
    """Choose a leisure event only if the calendar is clear at noon."""
    v = town.s["village"]
    if (not v["autonomy"] or not v["music"] or "studio" not in town.dev.built
            or culture.current(town.s) or town.minute%1440 != 720 or v.get("rest_day")==account_day(town.s)):
        return
    members = [a for a in town.people if culture.free(town,a) and a not in v["fixed"]]
    members.sort(key=lambda a: town.people[a].get("profile",{}).get("job")!="stage")
    if not members:
        return
    arts = culture.archive(town.s)
    band = arts["band"]
    needs_rehearsal = not band or not set(band["members"]) <= set(members)
    if "hall" in town.dev.built and not needs_rehearsal and (arts["shows"] < band["practice"]):
        event = "concert"
    elif len(members)>1 and (needs_rehearsal or "hall" in town.dev.built):
        event = "practice"
    else:
        event = "stream"
    try:
        culture.book(town, dict(event=event, members=members[:2]))
    except Rejected as exc:
        council.record(town.s,"notice","今天的活动没有排成。"+str(exc))
