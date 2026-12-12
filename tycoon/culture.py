"""Evening programmes. Work happens at a real workstation, tickets clear after the show."""
from . import profiles, visitors
from .council import record
from .economy import account_day, transfer
from .state import Rejected, integer

KINDS = {"stream":"合作直播", "practice":"乐队排练", "concert":"售票演出", "merch":"周边制作"}
TITLES = ("晴天放映室","街角练习曲","晚风邮局","屋顶的小星星")
TICKET = 24
SEATS = 4
PRICE = 32
START = 1020
STOP = 1230


def archive(s):
    return s["careers"].get("arts") or dict(serial=0, fans=0, demand=0, sold=0, shows=0, streams=0,
                                           band={}, history=[], earnings=0, cargo={})


def current(s):
    return s["activities"].get("programme", {})


def earliest(town):
    day = account_day(town.s)
    return day + int(START <= town.minute%1440 < 1320 or archive(town.s).get("last")==day)


def occupied(s, aid):
    return aid in current(s).get("members", [])


def free(town, aid):
    return (aid in town.people and town.actors[aid]["actor_status"]=="active"
            and town.facilities.get("arcade",{}).get("worker") != aid)


def summary(town):
    return dict(**archive(town.s), programme=current(town.s), earliest=earliest(town), kinds=KINDS,
                price=PRICE, ticket=TICKET, seats=SEATS, available=[a for a in town.people if free(town,a)])


def validate(world, rid, s):
    a, p = archive(s), current(s)
    for key in ("serial","fans","sold","shows","streams","earnings"):
        integer(a[key])
    integer(a["demand"],0,12)
    band = a["band"]
    if band:
        if (len(band["members"])!=2 or len(set(band["members"]))!=2
                or not set(band["members"]) <= s["residents"].keys()):
            raise ValueError("乐队成员无效")
        integer(band["practice"],1,8)
    if len(a["history"]) > 16:
        raise ValueError("文娱记录过多")
    if a["cargo"]:
        cargo = a["cargo"]
        if cargo["owner"] not in s["residents"] or cargo["stage"] not in ("craft","deliver"):
            raise ValueError("周边配送异常")
        integer(cargo["qty"],1,min(4,a["demand"]))
        integer(cargo["left"], int(cargo["stage"]=="craft"), cargo["qty"]*8 if cargo["stage"]=="craft" else 0)
    if not p:
        return
    day = account_day(s)
    integer(p["day"],day,day+1)
    integer(p["minutes"],0,90)
    members = p["members"]
    kind = p["kind"]
    if (kind not in KINDS or not 1<=len(members)<=2 or len(members)!=len(set(members))
            or not set(members)<=s["residents"].keys()
            or s["businesses"].get("arcade",{}).get("worker") in members
            or "studio" not in s["development"]["built"]):
        raise ValueError("文娱排期异常")
    if kind=="concert" and ("hall" not in s["development"]["built"] or members!=band.get("members")):
        raise ValueError("演出缺少场地或排练")
    if (len(p["tickets"]) > SEATS or bool(p["tickets"]) != (kind=="concert")
            or kind=="practice" and len(members)!=2 or kind=="merch" and len(members)!=1):
        raise ValueError("售票数与场地不符")
    for index,ticket in enumerate(p["tickets"]):
        aid = ticket["guest"]
        if (ticket["id"]!=p["id"]+"/"+str(index) or ticket["amount"]!=TICKET or
                ticket["status"] not in ("预售","验票","入场") or not aid and ticket["status"]!="预售" or
                aid and s["visitors"][aid]["ticket"]!=ticket["id"]):
            raise ValueError("票据异常")


def book(town, args):
    s, kind = town.s, args.get("event")
    if kind=="cancel":
        if not current(s):
            raise Rejected("当前没有排期。")
        finish(town, False, "镇长取消")
        return
    if current(s):
        raise Rejected("请先完成或取消已有排期。")
    if not isinstance(kind,str) or kind not in KINDS or "studio" not in town.dev.built:
        raise Rejected("请先建造创作工坊。")
    a = archive(s)
    members = args.get("members")
    title = args.get("title") or TITLES[a["serial"]%len(TITLES)]
    if not isinstance(title,str) or not title.strip() or len(title)>18 or not title.isprintable():
        raise Rejected("作品名请用不超过 18 个字的单行文字。")
    if kind=="concert":
        if "hall" not in town.dev.built or not a["band"]:
            raise Rejected("先组队排练，并建好星光剧场。")
        members, title = a["band"]["members"], a["band"]["title"]
    if (not isinstance(members,list) or not 1<=len(members)<=2
            or not all(isinstance(k,str) and free(town,k) for k in members) or len(set(members))!=len(members)):
        raise Rejected("请选择一到两位不值游戏厅晚班的居民。")
    if kind=="practice" and len(members)!=2:
        raise Rejected("乐队需要两位不同的成员。")
    if kind=="merch":
        if len(members)!=1 or not a["demand"]:
            raise Rejected("先通过直播或演出获得周边订单，再安排一人制作。")
        if a["cargo"] and members[0]!=a["cargo"]["owner"]:
            raise Rejected("请让携带这批货的居民继续履约。")
        if not a["cargo"] and not town.dev.stock["wood"]:
            raise Rejected("每枚木徽章需要 1 份木材。")
        title = "手作纪念徽章"
    if kind=="concert":
        hall = town.dev.built["hall"]["space_id"]
        if not any(e["space_id"]==town.rid and e["traits"].get("portal",{}).get("target_space_id")==hall
                   and not e["traits"]["portal"].get("is_locked") for e in town.engine._world["entities"].values()):
            raise Rejected("请先恢复剧场入口。")
    day = earliest(town)
    a["serial"] += 1
    s["careers"]["arts"] = a
    code = "arts/"+str(a["serial"])
    p = dict(id=code, day=day, members=list(members), kind=kind, title=title.strip(),
             tickets=[], minutes=0, viewers=0, status="准备中", started=False)
    s["activities"]["programme"] = p
    if kind=="concert":
        # A third-party ticket office holds each deposit. No spendable local cash until fulfilment.
        count = min(SEATS, 1+a["band"]["practice"]+a["fans"]//12)
        for index in range(count):
            tid = code+"/"+str(index)
            receipt = transfer(s,"external/fan/"+tid,"external/box/"+tid,TICKET,
                               "presale",tid,business_id="hall")
            p["tickets"].append(dict(id=tid,amount=TICKET,guest="",receipt=receipt,status="预售"))
    record(s,"programme",f"第 {day} 天 · "+KINDS[kind]+"《"+p["title"]+"》",key=kind)


def active(s, minute):
    p = current(s)
    return bool(p and p["day"]==account_day(s) and START<=minute%1440<=STOP)


def begin(life):
    s = life.state
    if not active(s,life.now):
        return
    p = current(s)
    if not p["started"]:
        p.update(started=True, status="前往场地")
        record(s,"assemble",KINDS[p["kind"]]+"开始集合", key=p["kind"])
    for i,t in enumerate(p["tickets"]):
        if not t["guest"] and life.t>=1065+5*i:
            t["guest"] = visitors.spawn(life,"hall",i,ticket=t["id"])


def admit(life, aid, guest):
    p = current(life.state)
    hall = life.town.dev.built["hall"]
    ticket = next((t for t in p.get("tickets",[]) if t["guest"]==aid),None)
    if not ticket:
        guest["task"]={}
        return
    if ticket["status"]=="预售":
        if life.walk(aid,hall["door"],"排队验票")=="到达":
            ticket["status"]="验票"
        return
    seat = hall["seat"+str(p["tickets"].index(ticket))]
    if life.walk(aid,seat,"寻找座位")=="到达":
        ticket["status"]="入场"
        guest["activity"]="观看演出" if p["minutes"] else "等候开场"


def attend(life, aid, r):
    """Return true once a scheduled performer takes over this minute's movement."""
    s = life.state
    if not active(s,life.now) or not occupied(s,aid):
        return False
    dev = life.town.dev
    if dev.jobs.get(aid,{}).get("item"):
        return False  # honour in-transit work first
    p = current(s)
    if r["task"]:
        life.cancel(aid,"离开队伍")
    if r["energy"]<8:
        r["activity"]="太累了，休息一下"
        return True
    kind = p["kind"]
    if kind=="merch":
        merchandise(life, aid, p)
    else:
        room = dev.built["hall" if kind=="concert" else "studio"]
        eid = room["station" if p["members"][0]==aid else "partner"]
        if life.walk(aid, eid, "准备"+KINDS[kind])=="到达":
            r["activity"]=KINDS[kind] if p["minutes"] else "等候开始"
            p.setdefault("present",{})[aid]=life.now
    minutes = dev.d["attendance"]
    minutes[aid]=minutes.get(aid,0)+1
    return True


def merchandise(life, aid, p):
    dev, a = life.town.dev, archive(life.state)
    lot = a["cargo"]
    if not lot:
        p["status"]="领取木材"
        if dev.walk(aid,"depot","为徽章领取木材"):
            qty = min(dev.stock["wood"],a["demand"],4)
            if qty:
                dev.stock["wood"]-=qty
                lot.update(owner=aid,qty=qty,stage="craft",left=qty*8,source=p["id"])
            else:
                p["status"]="等待木材"
    elif lot["stage"]=="craft":
        p["status"]="制作徽章"
        if life.walk(aid,dev.built["studio"]["bench"],"制作徽章")=="到达":
            p["minutes"]+=1
            lot["left"]-=1
            if not lot["left"]:
                lot["stage"]="deliver"
    else:
        p["status"]="运送徽章"
        if dev.walk(aid,"trade","向邻镇交付徽章"):
            p["delivered"]=lot["qty"]


def step(life):
    s = life.state
    if not active(s,life.now):
        return
    p = current(s)
    kind = p["kind"]
    if kind=="merch":
        if p.get("delivered"):
            return finish(life.town,True)
    elif life.t >= (1140 if kind=="concert" else 1050):
        if all(p.get("present",{}).get(a)==life.now for a in p["members"]):
            p["minutes"]+=1
            p["status"]=KINDS[kind]+"中"
            if kind=="stream":
                p["viewers"]=audience(life.town,p)
            if p["minutes"] >= (60 if kind=="stream" else 45):
                return finish(life.town,True)
        else:
            p["status"]="等待成员到场"
    if life.t>=STOP:
        finish(life.town,False,"超时，成员或物资未到位")


def audience(town,p):
    a = archive(town.s)
    mood = 0
    for aid in p["members"]:
        r = town.people[aid]
        mood += r["skills"]["arcade"]+2*(profiles.personal(r)["job"] in ("arcade","stage"))
        mood += (r["energy"]>=30) - 2*(r.get("hunger",0)>70)
    fresh = not any(row["kind"]=="stream" and row["title"]==p["title"] for row in a["history"][-3:])
    return max(1, 4 + mood + int(fresh)*4 + p["minutes"]//5 + min(a["fans"]//3,80))


def clear_tickets(town,p,completed):
    paid = 0
    for i,t in enumerate(p["tickets"]):
        sid, tid, aid = "hall", t["id"], t["guest"]
        who = town.s["visitors"].get(aid)
        payer = "external/box/"+tid
        seat = town.dev.built["hall"]["seat"+str(i)]
        if (completed and who and t["status"]=="入场" and town.life.near(aid,seat)
                and who["budget"]>=t["amount"]):
            t["receipt_final"] = visitors.income(town.life, aid, t["amount"], "ticket", tid,
                                                 payer=payer,business_id=sid,quantity=1)
            paid += t["amount"]
            t["status"]="已履约"
        else:
            t["receipt_final"] = transfer(town.s,payer,"external/fan/"+tid,t["amount"],"refund",tid,business_id=sid)
            t["status"]="已退款"
        if who:
            if (t["status"]=="已履约" and "kitchen" in town.dev.built and who["budget"]>=12
                    and town.dev.stock["meal"]):
                who.update(key="kitchen",task=dict(kind="visit",key="kitchen",until=town.minute+50))
            elif (t["status"]=="已履约" and "bakery" in town.dev.built
                  and town.dev.stock["bread"] and who["budget"]>=6):
                who.update(key="bakery",task=dict(kind="visit",key="bakery",until=town.minute+50))
            else:
                who["task"]={}
    return paid


def finish(town, completed, reason=""):
    s = town.s
    a, p = archive(s), current(s)
    kind = p["kind"]
    day = account_day(s)
    amount = fans = orders = 0
    receipt = 0
    if p["started"]:
        a["last"] = day
    if kind=="concert":
        amount = clear_tickets(town,p,completed)
        if completed:
            a["shows"]+=1
            fans = amount//TICKET*2
            orders = fans//2
            for aid in p["members"]:
                profiles.accomplished(town,aid,"stage")
    elif kind=="stream" and p["minutes"]>=15:
        fans = max(1,p["viewers"]*p["minutes"]//180)
        orders = min(4,1+fans//4)
        amount = p["viewers"]*p["minutes"]//30
        a["streams"]+=1
        receipt = transfer(s,"external/platform","treasury",amount,"stream",p["id"],business_id="studio")
        s["town_opening"]+=amount
    elif kind=="practice" and completed:
        b = a["band"]
        practice = b.get("practice",0) if b.get("members")==p["members"] else 0
        a["band"] = dict(members=p["members"],title=p["title"],practice=min(8,practice+1))
        left,right = p["members"]
        for aid,other in ((left,right),(right,left)):
            f=town.people[aid]["friends"]
            f[other]=min(10,f.get(other,0)+1)
    elif kind=="merch" and completed:
        lot = a["cargo"]
        amount = PRICE*lot["qty"]
        receipt = transfer(s,"external/collectors","treasury",amount,"merch",lot["source"],
                           business_id="studio",operator=lot["owner"],quantity=lot["qty"])
        s["town_opening"]+=amount
        a["sold"]+=lot["qty"]
        a["demand"]-=lot["qty"]
        profiles.accomplished(town,lot["owner"],"trade")
        lot.clear()
    a["earnings"]+=amount
    a["fans"]+=fans
    orders = min(orders,12-a["demand"])
    a["demand"]+=orders
    row = dict(day=day, kind=kind, title=p["title"], members=p["members"], minutes=p["minutes"],
               viewers=p["viewers"],fans=fans, amount=amount, orders=orders, tickets=p["tickets"],
               receipt=receipt, result="完成" if completed else reason)
    a["history"] = (a["history"]+[row])[-16:]
    for aid in p["members"]:
        r=town.people[aid]
        if p["minutes"]:
            r["energy"]=max(0,r["energy"]-p["minutes"]//5)
            r["hunger"]=min(100,r.get("hunger",0)+p["minutes"]//4)
        if p["started"]:
            r["activity"]="收工休息"
    del s["activities"]["programme"]
    msg=KINDS[kind]+"《"+p["title"]+"》"+row["result"]
    if amount:
        msg+=f" · 收入 {amount} G"
    record(s,kind if completed else "stopped",msg,key="hall" if kind=="concert" else "studio",
           amount=amount,milestone=kind if completed else "")


def report(s, rows):
    totals = {k:sum(r["amount"] for r in rows if r["kind"]==k)
              for k in ("ticket","merch","stream","presale","refund")}
    totals["snacks"] = sum(r["amount"] for r in rows if r.get("after_show"))
    return totals
