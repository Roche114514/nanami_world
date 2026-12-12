"""Physical day visitors. A forecast does not create an order, a receipt or cash."""
from ..schema import normalize_actor
from ..tycoon_site import Commute
from .council import record
from .economy import account_day, transfer
from .state import Rejected, integer

EVENTS = {
    "fair": ("广场开放日", "邀请邻镇的朋友逛商店，增加咖啡馆与游戏厅的客源。", ""),
    "games": ("街机挑战赛", "邀请四名挑战者，按实际到店、投币开机的局数结算。", "arcade"),
    "supper": ("丰收尝鲜会", "邀请四名食客，每人到店后花 12 G 买一份热饭，售完即止。", "kitchen"),
}
SEASONS = ("春","夏","秋","冬")
THEMES = ("春风市集", "夏夜挑战赛", "秋收美食节", "冬日温暖周")
GUESTS = ("小枫","知雨","琉花","阿柚","萤","文森","小栀","晴树","绫","麦冬","晴海","野澄")
WORKSHOPS = ("bakery", "furniture")


def season(day):
    index = ((day-1)//7)%4
    return dict(year=1+(day-1)//28, season=SEASONS[index], theme=THEMES[index], weekday=1+(day-1)%7)


def scheduled(s):
    return s["activities"].get("outings", {})


def available(town, key):
    if key == "games":
        return bool(town.facilities.get("arcade", {}).get("worker"))
    if key == "supper":
        return "kitchen" in town.dev.built
    if key == "fair" and town.s.get("village") and any(k in town.dev.built for k in WORKSHOPS):
        return True
    return any(b["worker"] for b in town.facilities.values())


def book(town, args):
    s = town.s
    day, minute = account_day(s), town.minute%1440
    key = args.get("event")
    if not isinstance(key,str) or key not in ("",*EVENTS):
        raise Rejected("请选择活动。")
    plan = scheduled(s)
    if not key:
        if not plan or plan["day"]<day or plan["day"]==day and 360<=minute<1320:
            raise Rejected("只能取消尚未到活动日的邀请。")
        del s["activities"]["outings"]
        record(s,"notice","已取消"+EVENTS[plan["event"]][0]+"的邀请。")
        return
    if plan:
        raise Rejected("已有一项活动，请先完成或取消。")
    if not available(town,key):
        raise Rejected("请先建好场地，商店还需要任命负责人。")
    target = integer(args.get("day"), day, day+7)
    if target==day and 360<=minute<1320:
        raise Rejected("至少提前一晚向邻镇发出邀请。")
    if target <= s["activities"].get("last_outing",0)+6 and s["activities"].get("last_outing"):
        raise Rejected("每隔七天可以再办一场镇民活动。")
    s["activities"]["outings"] = dict(day=target, event=key)
    record(s,"invite",f"第 {target} 天举办"+EVENTS[key][0],key=key)


def event_for(s):
    plan=scheduled(s)
    return plan.get("event","") if plan.get("day")==account_day(s) else ""


def price(base, level):
    return base + max(0, level-2)*5


def forecast(town, key):
    if not town.s.get("district_version"):
        return 0
    day=account_day(town.s)
    n=0
    season_index = ((day-1)//7)%4
    if key in WORKSHOPS:
        if not town.s.get("village") or key not in town.dev.built:
            return 0
        # Workshops have small batches. Customers come one at a time and
        # can leave empty-handed. Invitations never reserve/pay for goods.
        return int((day-1)%7>=5) + int(event_for(town.s)=="fair")*(2+int(season_index==0))
    if (day-1)%7>=5 and key in town.facilities:
        n=2 + min(2,town.facilities[key]["level"]-1)
        if town.s["activities"].get("morning",town.s["weather"]["current"]) in ("rain","snow"):
            n += 1 if key=="cafe" else -1
        if season_index==3 and key=="cafe":
            n+=1
    elif town.facilities.get(key,{}).get("level")==4:
        n=1
    event=event_for(town.s)
    if event=="fair" and key in town.facilities:
        n+=2+int(season_index==0)
    elif event=="games" and key=="arcade" or event=="supper" and key=="kitchen":
        n+=4+int((event,season_index) in (("games",1),("supper",2)))
    return min(n,6)


def summary(town):
    s=town.s
    day=account_day(s)
    plan=scheduled(s)
    last=s["activities"].get("last_outing",0)
    guests={k:dict(name=town.actors[k]["name"], activity=g["activity"], key=g["key"],
                   move_seq=town.actors[k]["move_seq"], remaining=g["budget"]) for k,g in s["visitors"].items()}
    events = dict(EVENTS)
    destinations = ("cafe","arcade","kitchen")
    if s.get("village"):
        events["fair"] = ("广场开放日","请邻镇客人来买面包、挑木椅，也可逛咖啡馆和游戏厅。备好现货再迎客。","")
        destinations += WORKSHOPS
    return dict(**season(day), plan=plan, current=event_for(s), visitors=guests,
                days=[dict(day=i, **season(i)) for i in range(day,day+8)],
                weather=s["weather"]["current"],
                earliest=max(day+int(360<=town.minute%1440<1320),last+7 if last else 1),
                forecast={k:forecast(town,k) for k in destinations},
                choices={k:dict(name=spec[0],text=spec[1],requires=spec[2],ready=available(town,k))
                         for k,spec in events.items()})


def validate(world, rid, s):
    plan=scheduled(s)
    day=account_day(s)
    if plan:
        integer(plan["day"],day,day+7)
        if plan["event"] not in EVENTS:
            raise ValueError("小镇活动无效")
    if "last_outing" in s["activities"]:
        integer(s["activities"]["last_outing"],1,day)
    if len(s["visitors"])>32:
        raise ValueError("游客数量异常")
    for aid,g in s["visitors"].items():
        actor=world["actors"][aid]
        sid=actor["space_id"]
        if (not aid.startswith(rid+"_guest_") or aid in s["residents"] or not actor["is_native_npc"] or
                actor["native_realm_id"]!=rid or (sid!=rid and world["spaces"][sid].get("parent_space_id")!=rid)
                or g["key"] not in ("arcade","cafe","kitchen","hall",*WORKSHOPS) or g["day"]!=day
                or g["key"] in WORKSHOPS and (not s.get("village") or g["key"] not in s["development"]["built"])):
            raise ValueError("游客不在本镇")
        initial = integer(g["initial"],35,55)
        integer(g["budget"],0,initial)
        if not isinstance(g["task"],dict):
            raise ValueError("游客行程无效")


def spawn(life,key,index, *, ticket=""):
    town,s = life.town,life.state
    aid=f"{town.rid}_guest_{life.day}_{key}_{index}"
    if aid in town.actors:
        return
    x,y= (41 if s["seed"]%2 else 86),47
    n=(s["seed"]+life.day*5+index*5+len(key))%len(GUESTS)
    on_map = {town.actors[k]["name"] for k in s["visitors"]}
    for _ in GUESTS:
        if "游客·"+GUESTS[n] not in on_map:
            break
        n = (n+1)%len(GUESTS)
    name="游客·"+GUESTS[n]
    town.actors[aid]=normalize_actor(dict(actor_id=aid,name=name,space_id=life.rid,
        is_native_npc=True,native_realm_id=life.rid,x=x,y=y,actor_status="active"))
    life.routes[aid]=Commute(town.engine,town.rid,aid)
    wallet=35+5*(n%5)
    s["visitors"][aid]=dict(day=life.day, key=key, budget=wallet,initial=wallet,activity="抵达小镇",
        task=dict(kind="visit", key=key, until=life.now+100),needs={key:100},ticket=ticket)
    stats=s["activities"].setdefault("visits",dict(arrived=0,served=0))
    stats["arrived"]+=1
    if stats["arrived"]==1:
        record(s,"arrival",name+"坐上了进镇的头班车",key=key,actor=aid,milestone="visitors")
    return aid


def income(life, aid, amount, kind, source, payer="", **detail):
    s = life.state
    visitor = s["visitors"][aid]
    integer(amount,1,visitor["budget"])
    receipt=transfer(s,payer or "external/"+aid,"treasury",amount,kind,source,
                     guest=aid,guest_name=life.actors[aid]["name"],**detail)
    visitor["budget"]-=amount
    s["town_opening"]+=amount
    if not visitor.get("paid"):
        visitor["paid"]=True
        s["activities"]["visits"]["served"]+=1
    return receipt


def depart(life, aid, guest):
    town = life.town
    guest["activity"]="返程"
    point=dict(space_id=life.rid,x=41 if life.state["seed"]%2 else 86,y=47)
    if life.t<1305 and life.routes[aid].travel(life.actors[aid],point,stride=3)!="到达":
        return
    # Visitors carry no user property or retained slots. Gate closures never pay a bill.
    if town.engine._world.get("active_actor_id")==aid:
        town.engine._world["active_actor_id"]=next(iter(town.people),town.dev.player)
    life.actors.pop(aid)
    life.state["visitors"].pop(aid)
    life.routes.pop(aid,None)


def visit(life, aid, guest):
    task=guest["task"]
    kind=task.get("kind")
    key=guest["key"]
    if not kind or kind=="enjoy" and life.now>=task["until"]:
        depart(life,aid,guest)
    elif kind=="enjoy":
        guest["activity"]={"cafe":"品尝咖啡","arcade":"玩街机","kitchen":"品尝热饭","hall":"观看演出",
                           "bakery":"吃刚出炉的面包","furniture":"请店家打包木椅"}[key]
    elif kind=="queue":
        guest["activity"]="排队等候"
        b=life.shops[key]
        from .resident_life import SHIFTS
        if not b["worker"] or life.now>=task["until"] or life.t>=SHIFTS[key]+360:
            life.cancel(aid,"空岗" if not b["worker"] else "等待超时")
    elif key=="hall":
        from .culture import admit
        admit(life,aid,guest)
    elif life.now>=task["until"]:
        guest["task"]={}
    elif key in WORKSHOPS:
        from .enterprise import SHOPS, distribute
        dev=life.town.dev
        name = "面包" if key=="bakery" else "木椅"
        if life.walk(aid,dev.built[key]["station"],"去买"+name)=="到达":
            _,item,price=SHOPS[key]
            if dev.stock[item] and guest["budget"]>=price:
                dev.stock[item]-=1
                income(life,aid,price,"souvenir",aid,business_id=key,quantity=1,after_show=bool(guest.get("ticket")))
                net=distribute(life.town,item,price)
                guest["task"]=dict(kind="enjoy",until=life.now+10,key=key)
                record(life.state,"retail",life.actors[aid]["name"]+"买走了一份"+name,
                       key=key,actor=aid,amount=net,milestone="souvenir:"+key)
            else:
                guest["task"]={}
                record(life.state,"lost",name+"没能卖成，客人空手而归",key=key)
    elif key=="kitchen":
        dev=life.town.dev
        if life.walk(aid,dev.built[key]["station"],"去食堂尝鲜")=="到达":
            if dev.stock["meal"] and guest["budget"]>=12:
                dev.stock["meal"]-=1
                dev.d["meals"]+=1
                income(life,aid,12,"meal",aid,business_id=key,quantity=1,after_show=bool(guest.get("ticket")))
                guest["task"]=dict(kind="enjoy",until=life.now+15,key=key)
                record(life.state,"meal",life.actors[aid]["name"]+"尝了小镇热饭",key=key,actor=aid,amount=12,milestone="meal")
            else:
                guest["task"]={}
                record(life.state,"lost","热饭已售完，游客空手而归",key=key)
    else:
        life.visit(aid,task)


def step(life):
    s=life.state
    if not s.get("district_version"):
        return
    if 360<=life.t<1320 and "morning" not in s["activities"]:
        s["activities"]["morning"]=s["weather"]["current"]
        if event_for(s):
            record(s,"festival",EVENTS[event_for(s)][0]+"到了，今天有客人来访！",
                   key=event_for(s),milestone="festival")
    # Spread arrivals after the residents' first rush. Orders are created only at a counter.
    for key, first in (("cafe",655),("arcade",1015),("kitchen",740),("bakery",613),("furniture",840)):
        delta=life.t-first
        if 0<=delta<6*33 and delta%33==0 and delta//33<forecast(life.town,key):
            spawn(life,key,delta//33)
    for aid,guest in list(s["visitors"].items()):
        visit(life,aid,guest)


def report(s, rows):
    stats=s["activities"].get("visits",{})
    return dict(arrived=stats.get("arrived",0),served=stats.get("served",0),
                income=sum(r["amount"] for r in rows if r.get("guest") and r["kind"] in ("income","meal","ticket","souvenir")),
                event=EVENTS[event_for(s)][0] if event_for(s) else "")


def settle(s):
    if event_for(s):
        s["activities"]["last_outing"]=account_day(s)
        s["activities"].pop("outings")
    s["activities"].pop("visits",None)
    s["activities"].pop("morning",None)
