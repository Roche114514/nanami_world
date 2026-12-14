"""The first campsite. Its small garden supplements, never replaces, the farm."""
from . import council, district
from .economy import account_day
from .state import Rejected, integer

# node, minutes at the site, activity
CHORES = {"sow": ("garden", 14, "在溪边播种"), "soup": ("fire", 10, "熬麦粥"),
          "draw": ("well", 5, "提井水"), "water": ("garden", 8, "给麦苗浇水"),
          "harvest": ("garden", 12, "收割第一畦麦子")}
CHOICES = {"sow": "留种，花 8 G 买晚饭", "soup": "把麦子煮成粥",
           "home": "先给大家安个家", "trade": "先跟货车做生意", "skip": "自己探索"}


def start(town, tell_story):
    v = town.s["village"]
    if town.dev.d["start"] != "wilderness":
        return
    points = district.camp_points(town.s["seed"])
    v["camp"] = dict(points=points, choice="" if tell_story else "skip", seed=True, plot="empty",
                     planted=0, ripe=0, task={}, log=[])
    pid = town.dev.player
    town.engine.place_actor(pid, town.rid, *points["mayor"])
    if town.people:
        friend = next(iter(town.people))
        v["friend"] = friend
        town.engine.place_actor(friend, town.rid, *points["friend"])
        town.dev.assign(friend, "")
        town.people[friend].update(activity="在营火边等镇长", hunger=38)
    log(town, "在桥边搭起帐篷，行囊里还有一袋麦种。")


def log(town, text):
    c = town.s["village"]["camp"]
    c["log"].append(dict(minute=town.minute, text=text))
    del c["log"][:-12]
    council.record(town.s, "camp", text, key="camp", actor=town.s["village"]["friend"])


def begin(town, key, aid, manual=False):
    c = town.s["village"]["camp"]
    if (aid not in town.people and aid != town.dev.player) or c["task"]:
        raise Rejected("先让手上的活告一段落。")
    if aid in town.dev.jobs:
        if aid == town.dev.player:
            raise Rejected("镇长还有货物需要交接。")
        # A resident with goods in hand finishes delivery before this errand.
        # An unstarted trip can safely yield at once.
        if not town.dev.jobs[aid].get("item"):
            town.dev.jobs.pop(aid)
    if aid == town.dev.player and town.dev.d["mayor"]:
        raise Rejected("镇长还有别的工作。")
    if aid == town.dev.player and town.s.get("outdoors",{}).get("heavy"):
        raise Rejected("请先按 G 放下手里的重物。")
    c["task"] = dict(key=key, actor=aid, spent=0, manual=manual is True and aid == town.dev.player)


def choose(town, args):
    v = town.s["village"]
    c, key = v["camp"], args.get("choice")
    if not c or c["choice"] or not isinstance(key, str) or key not in CHOICES:
        raise Rejected("这段往事已经记在手帐里了。")
    aid = v["friend"] if v["friend"] and args.get("self_work") is not True else town.dev.player
    if key == "sow":
        town.pay("camp", "supper", 8)
        begin(town, "sow", aid, args.get("manual"))
        for r in town.people.values():
            r["hunger"] = 0
    elif key == "soup":
        begin(town, "soup", aid, args.get("manual"))
    elif key == "home":
        v["focus"] = "home"
    elif key == "trade":
        v["focus"] = "trade"
        if not town.people:
            town.dev.dispatch("wood")
    c["choice"] = key
    if key != "skip":
        log(town, CHOICES[key]+"。")
        if v["friend"]:
            from .community import remember
            remember(town, v["friend"], "那天在桥边，我们商量好"+CHOICES[key]+"。")


def next_chore(town):
    c = town.s["village"]["camp"]
    if not c or not c["choice"] or c["task"] or town.s.get("outdoors",{}).get("beds",{}).get("garden",{}).get("hands"):
        return ""
    if c["plot"] == "empty":
        return "sow"
    if c["plot"] == "sown" and c["planted"] < account_day(town.s) and 360 <= town.minute%1440 < 1260:
        return "water" if c.get("bucket") else "draw"
    if c["plot"] == "watered" and c["ripe"] <= town.minute:
        return "harvest"
    return ""


def evening(town):
    """Keep the first sunset in the journal, even if the player slept through it."""
    v = town.s["village"]
    c, aid = v["camp"], v["friend"]
    if (not c or c.get("sunset") or c["choice"] in ("", "skip") or c["task"]
            or not 1080 <= town.minute < 1320):
        return
    if c["plot"] == "sown":
        line = "刚才那块地还光秃秃的。明早提水去看，说不定能见到第一点绿。"
    elif not c["seed"]:
        line = "风一吹，连外套上都是麦粥的香味。下回多煮一碗，留给过桥的人吧。"
    elif c["choice"] == "home":
        line = ("木屋的灯一亮，站在桥那边也看得见了。" if town.dev.d["huts"] else
                "我想给小屋安一扇朝河的窗。早上推开窗，就能看见桥上的人。")
    else:
        line = ("今天送走的货，明天就能摆上邻镇的货架了。" if town.dev.d["sold"] else
                "车铃响的时候，我在想，有一天我们的东西也能摆上邻镇的货架。")
    job = town.people[aid]["profile"]["job"] if aid else ""
    focus = {"stage":"arts", "build":"home", "furniture":"home", "sawmill":"home",
             "trade":"trade", "kitchen":"food", "farm":"food", "bakery":"food"}.get(job, v["focus"])
    idea = {"arts":"要是桥头能响起咱们自己的歌就好了。","home":"多几扇亮着灯的窗，夜路也会暖些。",
            "food":"真想每天都吃到自己种的粮食。","trade":"希望能攒下第一笔钱，给镇里添点东西。"}[focus]
    if not aid:
        line = line.replace("我想", "想").replace("吧。", "。")
    elif town.people[aid]["source"]=="pack":
        from . import voice
        line = voice.sunset(voice.for_actor(town,aid),c,focus,town.dev.d["huts"],town.dev.d["sold"])
        idea = ""
    c["sunset"] = dict(text=line+idea, focus=focus, answer="")
    council.record(town.s, "camp", (town.actors[aid]["name"] if aid else "我")+"留下了一页营火手记。"+line,
                   key="camp", actor=aid)


def reply(town, args):
    from .community import FOCUS, remember
    v = town.s["village"]
    entry, aid = v["camp"].get("sunset"), v["friend"]
    if not entry or entry["answer"] or account_day(town.s)>2 or type(args.get("yes")) != bool:
        raise Rejected("这页营火手记已经收好了。")
    if args["yes"]:
        key = entry["focus"]
        v["focus"] = key
        entry["answer"] = ("那晚我们约好，" if aid else "那晚我决定，")+FOCUS[key]+"。"
    else:
        entry["answer"] = "那晚没有急着做决定。河水从桥下流过，偶尔能听见柴火噼啪响。"
    if aid:
        remember(town, aid, entry["answer"], 2)
    log(town, entry["answer"])


def tend(town, args):
    c = town.s["village"]["camp"]
    key = next_chore(town)
    if not key or args.get("chore") != key:
        raise Rejected("先看看麦田现在需要什么。")
    if key == "sow" and not c["seed"]:
        if not args.get("buy_seed") is True:
            raise Rejected("麦种用完了，补一袋需要 4 G。")
        town.pay("camp","seed",4)
        c["seed"] = True
    aid = args.get("resident") or town.dev.player
    if not isinstance(aid, str):
        raise Rejected("请选择负责的人。")
    begin(town, key, aid, args.get("manual"))
    if key=="water":
        c["bucket"] = False
        if "outdoors" in town.s:
            town.s["outdoors"]["water"] = 0


def hand_over(town, args):
    """Keep the material and earned progress when a neighbour takes over."""
    c = town.s["village"]["camp"]
    task = c.get("task")
    if not task or task["key"] != args.get("chore"):
        raise Rejected("这件活已经告一段落了。")
    aid = args.get("resident") or town.dev.player
    if not isinstance(aid, str):
        raise Rejected("请选择接手的人。")
    c["task"] = {}
    begin(town, task["key"], aid, args.get("manual"))
    c["task"]["spent"] = task["spent"]
    if task["actor"] == town.dev.player and task["actor"] != aid:
        town.dev.set_activity(task["actor"], "自由行动")


def help_with(town):
    c = town.s["village"]["camp"]
    task = c.get("task")
    if not task:
        raise Rejected("营地的活已经做完了。")
    actor = town.actors[town.dev.player]
    node = CHORES[task["key"]][0]
    target = town.dev.point(node)
    if actor["space_id"] != town.rid or town.engine.chebyshev_distance(actor, target) > 1:
        raise Rejected("走近"+{"garden":"麦田", "well":"水井", "fire":"营火"}[node]+"再来帮忙。")
    if task.get("helped") == town.minute:
        raise Rejected("等一会儿再搭把手吧。")
    task.update(helped=town.minute, spent=min(CHORES[task["key"]][1], task["spent"]+5))
    finish(town)


def finish(town):
    v, d = town.s["village"], town.dev
    c = v["camp"]
    task = c["task"]
    k, aid = task["key"], task["actor"]
    if task["spent"] < CHORES[k][1]:
        return
    who = "我" if aid == d.player else town.actors[aid]["name"]
    if k == "draw":
        task.update(key="water", spent=0)
        return
    if k == "sow":
        c.update(seed=False, plot="sown", planted=account_day(town.s))
        log(town, who+"把麦种撒进了第一畦田。明早记得提水。")
    elif k == "soup":
        c["seed"] = False
        for r in town.people.values():
            r.update(hunger=0, energy=min(100,r["energy"]+12))
        log(town, "锅里最后一勺粥也分完了。明天可以去桥头补麦种。")
    elif k == "water":
        c.update(plot="watered", ripe=town.minute+120)
        log(town, who+"浇透了小田。两小时后就能收割。")
    elif k == "harvest":
        if d.stock["grain"]+d.reserved_space("grain")+4 > d.capacity:
            d.set_activity(aid, "等仓库腾出 4 份空位")
            return
        c.update(plot="harvested")
        d.stock["grain"] += 4
        from .profiles import accomplished
        accomplished(town, aid, "farm")
        log(town, who+"把第一畦的 4 份小麦装进粮仓。想年年丰收，可以建麦田农舍。")
    from . import fields
    fields.story(town,k)
    d.set_activity(aid, CHORES[k][2]+" · 完成")
    # Let a player see the last gesture before the companion takes another job
    # (at 8x, a single browser refresh can cover more than eight town minutes).
    if aid in town.people:
        c.update(finished_by=aid, linger_until=town.minute+16)
    c["task"] = {}
    d.note(c["log"][-1]["text"])


def work(town, aid):
    c = town.s["village"]["camp"]
    if not c:
        return False
    if not c["choice"] and aid == town.s["village"]["friend"]:
        if town.minute < 1110:
            return True
        c["choice"] = "skip"
        log(town, "在营火边看了落日。麦种还在行囊里。")
    task = c["task"]
    if not task and town.dev.helping(aid):
        return False
    if (not task and aid == town.s["village"]["friend"] and c["choice"] not in ("", "skip")
            and not c.get("sunset", {}).get("answer") and 1055 <= town.minute < 1140
            and aid not in town.dev.jobs and aid not in town.s["village"]["fixed"]
            and not town.dev.d["project"] and not any(aid == shop["worker"] for shop in town.facilities.values())
            and town.people[aid]["energy"] > 20 and town.people[aid].get("hunger",0) < 60):
        route = town.life.routes[aid]
        status = route.travel(town.actors[aid], town.dev.point("fire"), stride=2)
        town.dev.set_activity(aid, "在营火旁听河水" if status=="到达" else "走去营火旁")
        return True
    if (not task and c.get("finished_by") == aid and town.minute < c["linger_until"]
            and aid not in town.s["village"]["fixed"] and not town.dev.d["project"]):
        return True
    if task.get("actor") != aid or town.dev.jobs.get(aid,{}).get("item"):
        return False
    node, minutes, label = CHORES[task["key"]]
    target = town.dev.point(node)
    route = town.dev.route if aid == town.dev.player else town.life.routes[aid]
    if aid == town.dev.player and task.get("manual"):
        actor = town.actors[aid]
        near = actor["space_id"] == town.rid and town.engine.chebyshev_distance(actor, target) <= 1
        status = "到达" if near else "请靠近目标"
    else:
        status = route.travel(town.actors[aid], target, stride=2)
    town.dev.set_activity(aid, label if status == "到达" else label+" · "+status)
    if status == "到达":
        task["spent"] = min(minutes, task["spent"]+1)
        finish(town)
    return True


def validate(state):
    c = state["village"]["camp"]
    if not c:
        return
    if "sunset" in c:
        entry = c["sunset"]
        if (entry["focus"] not in ("food","trade","arts","home")
                or any(not isinstance(entry[k],str) or len(entry[k])>140 for k in ("answer","text"))):
            raise ValueError("营火手记异常")
    if any(type(c.get(key,False)) is not bool for key in ("bucket","notebook")):
        raise ValueError("营地物品记录异常")
    day = account_day(state)
    if "firewood_day" in c:
        integer(c["firewood_day"],1,day)
    for key, prefix in (("lights","lantern/"), ("flowers","planter/")):
        values = c.get(key,{})
        if not isinstance(values,dict) or any(not isinstance(k,str) or not k.startswith(prefix) for k in values):
            raise ValueError("营地设施记录异常")
        for value in values.values():
            if key=="flowers":
                integer(value,1,day)
            elif type(value) is not bool:
                raise ValueError("营地灯光记录异常")
    expected = district.camp_points(state["seed"])
    if (c["choice"] not in ("", *CHOICES) or c["plot"] not in ("empty","sown","watered","harvested")
            or any(tuple(c["points"][key]) != p for key, p in expected.items()) or len(c["log"]) > 12):
        raise ValueError("营地记录异常")
    task = c["task"]
    if task:
        if task["key"] not in CHORES or type(task.get("manual",False)) is not bool:
            raise ValueError("营地工作异常")
        integer(task["spent"], 0, CHORES[task["key"]][1]+5)
