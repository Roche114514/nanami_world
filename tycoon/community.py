"""Save-local camp, resident relationships and municipal policy for large towns."""
from . import camp, council, culture, enterprise, housing, initiative, park, profiles
from .development import PLANS, WORK, RECIPES, SITE_JOBS
from .economy import account_day
from .state import Rejected, integer

FOCUS = {"food":"先吃上饭", "home":"先安家", "trade":"先有收入", "arts":"办场演出"}
POLICY = ("autonomy","exports","music","dialogue_model")
PATHS = {"food": ("farm","mill","bakery","kitchen"), "home": ("hut","sawmill","furniture"),
         "trade": ("market","warehouse"), "arts": ("studio","hall")}
ACTIONS = ("village", "camp", "fireside", "policy", "talk", "answer", "assist", "tend", "handover", "release", "rest", "move_lot", "park", "rest_here", "use_spot", "site_duty", "work_duty")


def enable(town, *, new=False):
    s, dev = town.s, town.dev
    if not dev or not s.get("district_version") or s.get("village"):
        raise Rejected("请在尚未开启自治的山谷小镇里使用。")
    # Old jobs and standing contracts remain under the mayor's control.
    s["village"] = dict(autonomy=True, exports=True, music=True, focus="food", camp={}, friend="",
                        fixed=[] if new else list(dev.d["roles"]), homes={}, firms={}, bonds={},
                        memories={}, requests={}, replies={}, assisted=-1, summaries=[])
    for _,_,item,_,_ in RECIPES.values():
        dev.stock[item] = 0
        dev.d["goal"][item] = dict(flour=8, bread=12, board=8, chair=6)[item]
    if not new:
        from . import landscape
        landscape.install(town.engine._world, town.rid, s)
        council.record(s,"meeting","邻居们开始自己接活。原有岗位由镇长安排。")


def remember(town, aid, text, gain=1):
    v = town.s["village"]
    history = v["memories"].setdefault(aid,[])
    history.append(dict(day=account_day(town.s), minute=town.minute, text=text[:140]))
    del history[:-12]
    v["bonds"][aid] = min(100,v["bonds"].get(aid,0)+gain)


def request(town, aid, bids):
    s, d, v = town.s, town.dev, town.s["village"]
    person, day = town.people[aid], account_day(s)
    p = profiles.personal(person)
    staff = any(f["worker"] == aid for f in town.facilities.values())
    for key, bid in bids.items():
        if bid["owner"] != aid or v.get("postponed",{}).get(key,0) >= day:
            continue
        return dict(key=key,kind="venture",text="我攒了点钱，想开一家"+PLANS[key]["name"]+"。能一起去看看地吗？")
    if not staff and person["energy"] < 35:
        return dict(key="", kind="rest", text="昨晚没怎么睡好，今天能让我歇歇吗？")
    # Different sleep routines can be awkward for new roommates. A quiet
    # evening helps both residents. No one is evicted or reassigned.
    mate = housing.room(s,aid,person["bed"])["mate"]
    if (mate and p["routine"]=="早起" and profiles.personal(town.people[mate])["routine"]=="夜猫子"
            and person["friends"].get(mate,0)<4 and day>1 and person.get("quiet_until",0)<day):
        return dict(key="", kind="quiet", mate=mate,
                    text=town.actors[mate]["name"]+"昨晚回来得晚，吵醒了我。能帮我们约个安静时间吗？")
    if (aid in v["fixed"] and not staff and d.d["roles"].get(aid) != p["job"]
            and d.job_allowed(p["job"]) and not p["fulfilled"]):
        msg = "我想试试"+WORK[p["job"]]+"，能换个班吗？"
        return dict(key=p["job"], kind="job", text=msg)
    if person.get("hunger",0) >= 46 and "kitchen" not in d.built and not d.stock["bread"]:
        return dict(key="kitchen" if "farm" in d.built else "farm", kind="food",
                    text="肚子有点饿。要是每天都能吃到热乎的就好了。")
    if not housing.available_beds(s) and not d.d["huts"]:
        return dict(key="hut", kind="home", text="咱们把木屋搭起来吧。下次有客人来，就能留宿了。")
    job = p["job"]
    key = {"stage":"studio", "trade":"market", "build":"hut"}.get(job,job)
    if key in PLANS and key not in d.built and key not in town.facilities and (key!="hut" or not d.d["huts"]):
        return dict(key=key,kind="dream",text="我想"+p["dream"]+"。能一起想想"+PLANS[key]["name"]+"的事吗？")
    if person["energy"] < 40 or (day%4==0 and not staff):
        return dict(key="",kind="rest",text="这阵子有点累，今天能给我留点自己的时间吗？")
    return {}


def letters(town):
    s, d, v = town.s, town.dev, town.s["village"]
    current = account_day(s)
    bids = enterprise.offers(town)
    for aid in town.people:
        prior = v["requests"].get(aid)
        if prior and prior["day"] < current:
            council.record(s, "letter", town.actors[aid]["name"]+"的便笺收进了手帐。"+prior["text"], actor=aid)
            del v["requests"][aid]
        if aid not in v["requests"] and v["replies"].get(aid,0)<current:
            req = request(town,aid,bids)
            if req:
                v["requests"][aid] = dict(req, day=current)


def talk(town, aid):
    r = town.people[aid]
    day = account_day(town.s)
    if r.get("greeted") == day:
        return
    r["greeted"] = day
    remember(town,aid,"镇长来找我聊了一会儿。那时我正在"+r["activity"]+"。",2)


def answer(town, aid, args):
    v = town.s["village"]
    req = v["requests"].get(aid)
    if not req or args.get("key") != req["key"] or type(args.get("yes")) != bool:
        raise Rejected("这张便笺已经变了。")
    key = req["key"]
    if args["yes"]:
        if req["kind"] == "quiet":
            mate = req["mate"]
            if housing.room(town.s,aid,town.people[aid]["bed"])["mate"] != mate:
                raise Rejected("房间安排已经变了。")
            for person in (aid,mate):
                town.people[person]["quiet_until"] = account_day(town.s)+2
            remember(town,mate,"和室友商量好了，这三天晚上早些回家。")
            text = "镇长帮我们商量好了，接下来三天晚上八点后安静休息。"
        elif req["kind"] == "job":
            town.dev.assign(aid,key)
            pin(town,aid)
            text = "镇长同意让我试试"+WORK[key]+"了。"
        elif req["kind"] == "rest":
            town.people[aid]["holiday"] = account_day(town.s)
            if initiative.automatic(town,aid):
                town.dev.assign(aid,"")
            text = "今天镇长让我歇一歇。"
        else:
            v["focus"] = next((k for k,keys in PATHS.items() if key in keys),v["focus"])
            v["consider"] = key
            text = "镇长愿意考虑建"+PLANS[key]["name"]+"，让我一起去看看地。"
    else:
        if req["kind"]=="venture":
            v.setdefault("postponed",{})[key] = account_day(town.s)+2
        text = "镇长听了我的想法，决定过些日子再说。"
    v["replies"][aid] = account_day(town.s)
    remember(town,aid,text,3 if args["yes"] else 0)
    council.record(town.s, "letter", town.actors[aid]["name"]+"记下了答复。"+text, actor=aid,key=key)
    del v["requests"][aid]


def arrange_visit(life):
    """One pair may meet at home in the evening. Benefits require both to arrive."""
    if not life.state["village"]["autonomy"]:
        return
    available = [a for a,r in life.people.items() if r["task"].get("kind") in (None,"social","break","home")
                 and not life.shift(a) and life.active(a) and a not in life.town.dev.jobs
                 and life.state["village"]["camp"].get("task",{}).get("actor")!=a
                 and not culture.occupied(life.state,a)]
    pairs = [(a,b) for i,a in enumerate(available) for b in available[i+1:]
             if life.people[a]["friends"].get(b,0)>=2]
    if not pairs:
        return
    a,b=pairs[(life.day//2)%len(pairs)]
    host,guest=(a,b) if life.day%2 else (b,a)
    for aid in (host,guest):
        life.people[aid]["task"] = dict(kind="social",target=life.people[host]["bed"],
                                        until=life.now+58,host=host,guest=guest)


def visit(life, task):
    host, guest = task["host"], task["guest"]
    a,b = life.people[host],life.people[guest]
    if a.get("visit_day")==life.day:
        return
    a["visit_day"]=b["visit_day"]=life.day
    hobby = profiles.personal(a)["hobby"]
    message = life.actors[guest]["name"]+"晚上去找"+life.actors[host]["name"]+"，两个人聊起了"+hobby+"。"
    for r in (a,b):
        r["energy"]=min(100,r["energy"]+4)
        r["last_visit_story"]=message
    council.record(life.state,"visit",message,actor=guest,milestone="first_social_visit")


def pin(town, aid):
    fixed = town.s["village"]["fixed"]
    if aid not in fixed:
        fixed.append(aid)


def command(town, op, args):
    s, v, d = town.s, town.s.get("village"), town.dev
    if op == "village":
        enable(town)
        return
    if not v:
        raise Rejected("请先在手帐开启居民自治。")
    aid = args.get("resident")
    if op == "move_lot":
        from .planning import Planner
        Planner(town).move(args)
    elif op == "park":
        park.open_garden(town,args)
    elif op == "rest_here":
        from . import roaming
        roaming.pause(town,args)
    elif op == "use_spot":
        from . import roaming
        roaming.interact(town,args)
    elif op == "camp":
        camp.choose(town,args)
    elif op == "fireside":
        camp.reply(town,args)
    elif op == "tend":
        camp.tend(town,args)
    elif op == "handover":
        camp.hand_over(town,args)
    elif op == "assist":
        if v["assisted"] == town.minute:
            raise Rejected("等片刻再搭把手吧。")
        facility = args.get("facility")
        if v["camp"].get("task") and not facility:
            camp.help_with(town)
        else:
            # A nearby mayor can work faster at a real station, never remotely.
            key = d.d["mayor"]
            if not d.d["manual"] or not key or not town.life.active(d.player):
                raise Rejected("先选好要做的活，再走到工作点。")
            task = d.jobs.get(d.player,{})
            if facility and facility != key:
                raise Rejected("手上的工作已改变。")
            if key == "build" and (not d.d["project"] or d.build_step(task)["kind"] != "work"):
                raise Rejected("请按地图提示运送建材。")
            if key in SITE_JOBS and d.production_step(d.player,key,task)["kind"] != "work":
                raise Rejected("请按地图提示完成交接。")
            if task.get("phase") not in ("start","make","cook") or key not in ("farm","garden","wood","stone","kitchen","build",*RECIPES):
                raise Rejected("先照着指引把货送到目的地。")
            before = task.get("spent",0), d.d["project"].get("progress",0)
            for _ in range(5):
                if d.player not in d.jobs or not d.work(d.player,key) or task.get("phase") in ("return","carry"):
                    break
            if before == (task.get("spent",0), d.d["project"].get("progress",0)) and d.player in d.jobs and task.get("phase")!="return":
                raise Rejected("再靠近工作点一些，或先备齐原料。")
        v["assisted"] = town.minute
    elif op == "policy":
        if isinstance(args.get("focus"), str) and args["focus"] in FOCUS:
            v["focus"] = args["focus"]
            v.pop("consider",None)
        elif args.get("rule") in POLICY and type(args.get("enabled")) == bool:
            rule = args["rule"]
            if rule=="autonomy" and not args["enabled"]:
                for a in town.people:
                    if initiative.automatic(town,a):
                        d.assign(a,"")
            v[rule] = args["enabled"]
        else:
            raise Rejected("请选择镇务方针。")
    elif not isinstance(aid,str) or aid not in town.people:
        raise Rejected("这位居民不在本镇。")
    elif op == "site_duty":
        d.site_duty(aid, args.get("facility"), args.get("enabled"))
    elif op == "work_duty":
        if args.get("facility") not in SITE_JOBS:
            raise Rejected("请选择生产地点。")
        if args.get("enabled") and args.get("focus"):
            from . import outdoors
            outdoors.focus(town,aid,args["facility"],args)
        d.work_duty(aid, args["facility"], args.get("enabled"))
    elif op == "release":
        if aid in v["fixed"]:
            v["fixed"].remove(aid)
        for key,b in town.facilities.items():
            if b["worker"]==aid:
                town.post(key,"")
        d.assign(aid,"")
        town.people[aid].pop("holiday",None)
    elif op == "rest":
        if town.people[aid].get("rested") == account_day(s):
            raise Rejected("今天已经放过假了。")
        if any(b["worker"] == aid for b in town.facilities.values()):
            raise Rejected("请先为营业岗位换班。")
        town.people[aid]["holiday"] = account_day(s)
        d.abandon(aid)
        remember(town,aid,"镇长给我放了半天假。")
        town.people[aid]["rested"] = account_day(s)
    elif op == "talk":
        talk(town,aid)
    elif op == "answer":
        answer(town,aid,args)


def step(town):
    v, d = town.s["village"], town.dev
    now = town.minute%1440
    c = v["camp"]
    if c and not c["choice"] and town.minute >= 1110:
        c["choice"] = "skip"
        camp.log(town,"天黑了，麦种还在行囊里。")
    if c and c["task"].get("actor") == d.player and town.life.active(d.player):
        camp.work(town,d.player)
    if c and 1080 <= town.minute < 1320:
        camp.evening(town)
    if now in (361,480,840,1080):
        letters(town)
    initiative.programme(town)
    if now == 1320:
        day = account_day(town.s)
        for aid, req in list(v["requests"].items()):
            council.record(town.s,"letter",town.actors[aid]["name"]+"的便笺。"+req["text"],actor=aid,key=req["key"])
        v["requests"].clear()


def suggestions(town):
    s, d, v = town.s, town.dev, town.s["village"]
    focus = v["focus"]
    built = set(d.built) | set(town.facilities)
    if d.d["huts"] and housing.available_beds(s):
        built.add("hut")
    proposals = []
    def add(key, why, who=""):
        if key in built or key == d.d["project"].get("key") or any(p["key"]==key for p in proposals):
            return
        proposals.append(dict(key=key, text=why, actor=who))
    if v.get("consider"):
        add(v["consider"],"你答应过要来看看这块地。")
    for key,bid in enterprise.offers(town).items():
        if v.get("postponed",{}).get(key,0) < account_day(s):
            add(key,"想出资 "+str(bid["capital"])+" G 开店。",bid["owner"])
    if not housing.available_beds(s) and town.people:
        add("hut","床位住满了，木屋可以再住两人。")
    if any(p.get("hunger",0)>=40 for p in town.people.values()) and not d.stock["bread"]:
        add("farm" if "farm" not in d.built else "kitchen", "邻居们想吃一顿热饭。")
    for aid,req in v["requests"].items():
        if req["key"] and req["kind"] not in ("rest","job"):
            add(req["key"],req["text"],aid)
    labels = {"farm":"种下小麦，收成可以做饭或磨面。","mill":"把小麦磨成面粉，给面包房供货。",
              "bakery":"邻居可以买面包，余下的可以卖给邻镇。","kitchen":"用两份小麦做四份热饭。",
              "hut":"添两张床，邀请新的邻居。","sawmill":"把林场的木材锯成木板。",
              "furniture":"做家具改善住处，余下的可装车外销。","market":"让邻镇也能买到面包和家具。",
              "warehouse":"每种货物能多存 56 份。","studio":"一个人可以直播，两个人就能组乐队。",
              "hall":"排练好，就请邻镇观众来看演出。"}
    for path in dict.fromkeys((focus,"food","home","trade","arts")):
        for k in PATHS[path]:
            if k not in built and k!=d.d["project"].get("key"):
                add(k, labels[k])
                break
    return proposals[:6]


def view(town):
    v = town.s["village"]
    return dict(v, dialogue_model=v.get("dialogue_model",False), garden=park.options(), focus_labels=FOCUS, paths=PATHS, proposals=suggestions(town),
                delivery_goal=initiative.delivery_goal(town),
                next_chore=camp.next_chore(town), chores=camp.CHORES, offers=enterprise.offers(town),
                work=WORK, shops=enterprise.SHOPS, jobs=list(profiles.JOBS))


def validate(state):
    v, people = state["village"], state["residents"]
    if v.get("priority_order") and v["priority_order"] not in state["development"]["stock"]:
        raise ValueError("优先交货品种异常")
    for key,day in v.get("postponed",{}).items():
        if key not in enterprise.SHOPS:
            raise ValueError("待议合伙人异常")
        integer(day,1)
    # Older saves have no dialogue preference. Keep them offline without writing on load.
    if (not state.get("district_version") or v["focus"] not in FOCUS or
            any(type(v.get(k,False if k=="dialogue_model" else None))!=bool for k in POLICY)
            or v["friend"] and v["friend"] not in people or len(v["fixed"])!=len(set(v["fixed"]))
            or any(set(v[key])-people.keys() for key in ("fixed","memories","bonds","requests","replies"))):
        raise ValueError("镇民自治记录异常")
    for n in v["bonds"].values():
        integer(n,0,100)
    for rows in v["memories"].values():
        if len(rows)>12 or any(not isinstance(r["text"],str) or len(r["text"])>140 for r in rows):
            raise ValueError("同行记忆异常")
    enterprise.validate(state)
    camp.validate(state)
