"""Deterministic profiles. Only short, structured preferences enter the public town state."""
from .council import record
from .economy import account_day
from .state import Rejected, integer

# Display label, speciality, fallback hobby, dream and matching hints.
JOBS = {
    "kitchen": ("厨师", "家常菜专精", "料理", "给邻居做一桌热饭", ("厨师", "料理", "烹饪", "厨房", "做饭", "做菜", "美食", "烘焙", "甜点师", "烤面包", "chef", "cooking")),
    "arcade": ("机台管理员", "调试专精", "电子游戏", "给第一位客人调好街机", ("游戏", "街机", "电竞", "主机", "手柄", "机台", "gamer", "gaming", "arcade")),
    "farm": ("农夫", "耕作专精", "园艺", "把第一批小麦送进仓库", ("农场", "种植", "农夫", "花匠", "种田", "农活", "园艺", "farmer", "gardening")),
    "build": ("建造师", "木工专精", "手工", "亲手参与一项小镇工程", ("建筑", "施工", "木匠", "木工", "建造", "工匠", "architect", "carpenter")),
    "trade": ("送货员", "运输专精", "旅行", "替小镇送出一笔订单", ("经商", "商人", "贸易", "物流", "快递", "送货", "旅行", "merchant", "courier")),
    "stage": ("演出者", "舞台专精", "音乐", "在邻居面前完成一次演出", ("乐队", "舞台", "歌手", "演奏", "钢琴", "吉他", "音乐", "唱歌", "偶像", "作曲", "直播", "singer", "music")),
    "cafe": ("咖啡师", "手冲专精", "手冲咖啡", "亲手为一位客人冲杯咖啡", ("咖啡", "手冲", "饮品", "奶茶", "茶艺", "书店", "阅读", "读书", "coffee", "barista")),
    "mill": ("磨坊主", "磨粉专精", "田园", "磨出第一袋面粉", ("磨坊","磨粉","miller")),
    "bakery": ("面包师", "烘焙专精", "烤面包", "把刚出炉的面包分给大家", ("面包师","面包店","烘焙师","baker")),
    "sawmill": ("制材工", "制板专精", "林木", "把原木锯成整齐的木板", ("制材","锯木","伐木工","lumberjack")),
    "furniture": ("家具师", "细木工专精", "木雕", "让新邻居用上亲手打的家具", ("家具","木雕","细木工","cabinetmaker")),
}
HOBBIES = ("阅读", "读书", "绘画", "画画", "旅行", "音乐", "电子游戏", "游戏", "街机", "园艺", "烹饪", "料理",
           "摄影", "唱歌", "写作", "运动", "舞蹈", "手工", "散步", "咖啡", "猫", "甜品")
TRAITS = ("随和", "内向", "外向", "安静", "开朗", "温柔", "认真", "活泼", "慢热", "冷静", "直率", "细心", "好奇")
ROUTINES = ("规律", "早起", "夜猫子")
FIELDS = {"job", "hobby", "trait", "routine", "dream"}


def infer(brief="", setting="", *, fallback="cafe"):
    text = (brief+"。"+setting).lower()
    # A disliked activity does not become a speciality. Stop negation at a
    # clause boundary and still consider later positive mentions of a skill.
    boundaries = "，。！？!?,.;；、\n但却"
    negatives = ("讨厌", "不喜欢", "不擅长", "不爱", "从不", "害怕", "不会", "不想", "不是", "不愿", "厌恶",
                 "不懂", "不太喜欢", "不太擅长", "不怎么喜欢", "不善")

    def mentions(word):
        pos = text.find(word)
        while pos >= 0:
            start = max(0, pos-8)
            clause = max(text.rfind(ch, start, pos) for ch in boundaries)
            left = text[max(start, clause+1):pos]
            if not left.endswith("不") and not any(n in left for n in negatives):
                yield pos, left
            pos = text.find(word, pos+len(word))

    def score(key):
        # Stronger explicit occupations and positive skills outweigh passing references.
        best = 0
        for word in JOBS[key][4]:
            for start, left in mentions(word):
                weight = 5 if any(k in left for k in ("职业", "擅长", "拿手", "精通", "专长")) else 2
                if start < len(brief):
                    weight += 2
                if word in JOBS[key][:2]:
                    weight += 1
                best = max(best, weight)
        return best
    scores = {k: score(k) for k in JOBS}
    job = max(scores, key=scores.get)
    if not scores[job]:
        job = fallback
        if any(w in text for w in JOBS[job][4]):
            job = next((k for k in ("build","farm","trade","kitchen","cafe","arcade","stage")
                        if not any(w in text for w in JOBS[k][4])), fallback)
    night = any(any(mentions(w)) for w in ("晚睡", "熬夜", "夜猫", "夜行"))
    routine = "夜猫子" if night else "早起" if any(mentions("早起")) else "规律"
    trait = next((v for v in TRAITS if any(mentions(v))), "随和")
    hobby = next((v for v in HOBBIES if any(mentions(v))), JOBS[job][2])
    return dict(job=job, trait=trait, routine=routine, hobby=hobby, dream=JOBS[job][3],
                origin="角色设定" if scores[job] or hobby in text or trait in text or routine!="规律" else "本地建议",
                fulfilled=0)


def display(profile):
    return dict(**profile, title=JOBS[profile["job"]][0], speciality=JOBS[profile["job"]][1])


def personal(r):
    if "profile" in r:
        return r["profile"]
    return infer(fallback=r["wish"])


def founder(index, wish):
    p = infer(fallback=wish)
    p.update(origin="本地居民")
    p.update(zip(("trait","routine","hobby"), (
        ("温柔","早起","手冲咖啡"), ("认真","夜猫子","街机"), ("随和","规律","阅读"), ("开朗","夜猫子","街机比赛")
    )[index]))
    return p


def validate(profile, day):
    if not isinstance(profile, dict) or set(profile) != FIELDS | {"origin", "fulfilled"}:
        raise Rejected("居民档案字段有误。")
    if (not isinstance(profile["job"], str) or profile["job"] not in JOBS or profile["routine"] not in ROUTINES
            or profile["origin"] not in ("手动设置", "本地居民", "本地建议", "角色设定")):
        raise Rejected("请选择有效的职业和作息。")
    for field, size in (("hobby", 20), ("trait", 12), ("dream", 60)):
        value = profile[field]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= size or not value.isprintable():
            raise Rejected(f"请填写不超过 {size} 个字的单行文字。")
    integer(profile["fulfilled"], 0, day)


def pack_skills(job):
    return {key: 5 if key == job else 4 for key in ("cafe", "arcade")}


def speaks_for_shop(r):
    return not r.get("profile") or r["profile"]["job"] in ("cafe", "arcade")


def edit(town, args):
    aid, patch = args.get("resident"), args.get("profile")
    if not isinstance(aid, str) or aid not in town.people or not isinstance(patch, dict) or not patch or set(patch)-FIELDS:
        raise Rejected("请选择本镇居民，仅可调整其生活偏好。")
    r = town.people[aid]
    prior = personal(r)
    p = {**prior, **patch, "origin":"手动设置"}
    validate(p, account_day(town.s))
    job = p["job"]
    if job != prior["job"]:
        if "dream" not in patch or patch["dream"] == prior["dream"]:
            p["dream"] = JOBS[job][3]
        p["fulfilled"] = 0
    elif p["dream"] != prior["dream"]:
        p["fulfilled"] = 0
    if "speech" in args:
        from . import voice
        voice.validate(args["speech"])
        if r["source"]!="pack":
            raise Rejected("请选择来自角色包的居民。")
        if args["speech"]:
            r["voice_override"] = dict(args["speech"])
        else:
            r.pop("voice_override",None)
    r["profile"] = p
    if r["source"] == "pack":
        r.update(talent=JOBS[job][1], skills=pack_skills(job))
    if job != prior["job"] or p["dream"] != prior["dream"]:
        town.petitions[r["wish"]]["voices"].pop(aid, None)
        if job in ("cafe","arcade"):
            r["wish"] = job
            r["quote"] = "我想"+p["dream"]+"。"
            town.petitions[job]["voices"][aid] = r["quote"]
    record(town.s, "profile", town.actors[aid]["name"]+"更新了个人档案", actor=aid)


def accomplished(town, aid, job):
    """A completed action, never assignment or opening a menu, fulfils an ambition."""
    person = town.people.get(aid)
    p = person and person.get("profile")
    if not p or p["job"] != job or p["fulfilled"]:
        return
    p["fulfilled"] = account_day(town.s)
    record(town.s, "dream", town.actors[aid]["name"]+"实现了心愿「"+p["dream"]+"」", actor=aid, key=job)


def reply(info, aid, message):
    """Local responses use a single, consistent snapshot. No simulated side effects."""
    r, d = info["residents"][aid], info.get("development")
    p = r["profile"]
    staff = next((v for v in info["plans"].values() if v.get("worker")==aid), None)
    work = staff["job"] if staff else d and d["jobs"].get(d["roles"].get(aid)) or "自由接活"
    line = _facts(info, aid, message, r, d, p, staff, work)
    if r.get("speech"):
        from . import voice
        return voice.reply(info, aid, message, line, work)
    return line


def _facts(info, aid, message, r, d, p, staff, work):
    stories = (d or {}).get("council",{}).get("stories",[])
    def mentions(*words):
        return any(w in message for w in words)
    v = info.get("village")
    if v:
        mem = v["memories"].get(aid,[])
        if mentions("串门","做客","拜访","朋友","好友") and r.get("last_visit_story"):
            return r["last_visit_story"].replace(r["name"],"我",1)+"下次镇长也来吧。"
        if mentions("记得","那天","上次","以前","回忆","一起做"):
            line = next((m for m in reversed(mem) if not m["text"].startswith("镇长来找")),mem[-1] if mem else None)
            return ("记得呀。第 "+str(line["day"])+" 天，"+line["text"] if line else
                    "我们才刚认识呢。等忙完了，去桥边走走吧。")
        if mentions("需要","能帮","建议","想要","缺什么") and aid in v["requests"]:
            return v["requests"][aid]["text"]
        if mentions("面包","木板","磨坊","锯木","麦子","家具","面粉","小麦"):
            names = [k for k,name in d["goods"].items() if name in message]
            item = names[0] if names else "grain" if mentions("麦子","磨坊") else "wood"
            return f"库房里有 {d['stock'][item]} 份{d['goods'][item]}。"+(
                "小麦要先磨成粉，才能送进面包房。" if item in ("grain","bread","flour") else
                "原木先送锯木坊，家具铺用两块板就能做两件家具。")
        if mentions("收入","卖了","生意","订单","分账"):
            firm = next((f for f in v["firms"].values() if f["owner"]==aid),None)
            if firm:
                return f"开张以来卖了 {firm['sales']} G，交了 {firm['tax']} G 的税，分到我手里有 {firm['owner_income']} G。"
            return f"今天镇里外销了 {info['today']['exports']} G。"+("眼下我在"+r["activity"]+"。")
    if mentions("几点睡","起床","作息","早起","熬夜","晚睡"):
        routine = {"夜猫子":"喜欢晚点起床，早上七点以后再出门", "早起":"爱早起，空闲时晚上八点就想回家",
                   "规律":"作息比较规律，晚上会去广场找大家"}[p["routine"]]
        return "我"+routine+"。要是排了班，还是先去上班。"
    if info.get("arts") and mentions("演出","直播","乐队","排练","徽章","周边","剧场","演唱会"):
        arts = info["arts"]
        plan = arts["programme"]
        if plan:
            who = "我要参加" if aid in plan["members"] else "镇上安排了"
            return f"第 {plan['day']} 天{who}{arts['kinds'][plan['kind']]}《{plan['title']}》，现在{plan['status']}。"
        if arts["history"]:
            last = arts["history"][-1]
            return f"上次的《{last['title']}》{last['result']}。现在还有 {arts['demand']} 枚徽章等着交货。"
        if p["job"]=="stage":
            return "我想和邻居组支乐队。先在创作工坊排练，有了星光剧场就能开演了。"
        return "现在没有排期。创作工坊可以直播，也能找两个人排练。"
    if info.get("outings") and mentions("游客","活动","邻镇","节日","周末"):
        outings = info["outings"]
        plan = outings["plan"]
        result = info["today"]["tourism"]
        agenda = (f"第 {plan['day']} 天有{outings['choices'][plan['event']]['name']}。"
                  if plan else "周末邻镇会有人来逛街。")
        return agenda+f"今天来了 {result['arrived']} 位游客，已经有 {result['served']} 位消费了。"
    if mentions("建了", "建好", "竣工", "建成", "盖好", "盖了", "落成", "完工"):
        today = [row["text"] for row in info["today"].get("news",[]) if row["kind"] == "built"]
        yesterday = [row["text"] for row in (info.get("last") or {}).get("news",[]) if row["kind"]=="built"]
        if mentions("昨天","昨日"):
            return "昨天"+"，还有".join(yesterday)+"！" if yesterday else "昨天没有记下竣工消息。"
        if today:
            return "今天"+ "，还有".join(today)+"！"
        if d and d["project"]:
            return d["plans"][d["project"]["key"]]["name"]+"还在施工，等完工咱们一起去看看。"
        return "今天暂时没有新建筑落成。"+("昨天"+"，还有".join(yesterday)+"。" if yesterday else "")
    if mentions("拿手菜","拿手的菜","做饭","做菜","吃什么","烹饪","热饭","下厨"):
        if p["job"]=="kitchen":
            if d and d["built"].get("kitchen"):
                return "我拿手的是小麦做的家常热饭。食堂还有 "+str(d["stock"]["meal"])+" 份，做一锅要两份小麦。"
            return "我最拿手的是家常热饭。等镇上有了食堂，让我给大家做一锅吧。"
        if d and d["built"].get("kitchen"):
            return f"食堂还剩 {d['stock']['meal']} 份热饭。"+("我正有点饿呢。" if r.get("hunger",0)>=45 else "一份 4 G。")
        return "镇里还缺一间食堂，我想和邻居们吃顿热饭。"
    if mentions("心愿", "梦想", "想做", "理想", "想要", "擅长", "专长", "拿手"):
        shop = info["plans"].get(p["job"])
        if not p["fulfilled"] and shop and shop["petition"]["status"]=="deferred":
            return "我还想"+p["dream"]+"。镇里暂缓了"+shop["name"]+"的提案，等条件合适再商量吧。"
        return ("我已经做到了，" if p["fulfilled"] else "我希望能")+p["dream"]+"。我喜欢的工作是"+p["title"]+"。"
    if mentions("没买到","没排上","缺什么","问题","不满","抱怨","建议"):
        for shop in info["plans"].values():
            for issue in shop["petition"]["issues"].values():
                if aid in issue["voices"]:
                    return shop["name"]+"那边，"+issue["voices"][aid]["quote"]
        return "我还没有新的反馈。"+("肚子有点饿，想吃热饭。" if r.get("hunger",0)>=45 else "谢谢镇长惦记。")
    if mentions("兴趣","爱好","喜欢","性格","介绍","你是谁"):
        return f"我叫{r['name']}，性格{p['trait']}，闲下来喜欢{p['hobby']}。我想{p['dream']}。"
    if mentions("钱","工资","薪水","余额","时薪"):
        return f"我的钱包里有 {r['wallet']} G，时薪 {r['wage']} G。每天晚上十点发工资。"
    if mentions("住","家在哪","卧室","房间"):
        mate = info["residents"].get(r.get("mate"))
        return "我住在"+r["address"]+"。"+("室友是"+mate["name"]+"。" if mate else "目前我一个人住。")
    if mentions("朋友","关系","邻居","好友"):
        friends = [info["residents"][k]["name"] for k,v in r["friends"].items() if v>=4]
        return "我的好朋友有"+"、".join(friends[:4])+"。" if friends else "还没有特别熟的人。我会去广场和大家聊聊。"
    if mentions("营业","收入","接待","卖了","生意","排队","订单"):
        if staff:
            return f"我负责{staff['name']}，现在{staff['status']}，今天接待了 {staff['served']} 人次，排队 {len(staff['queue'])} 人。"
        return f"今天两家店一共成交了 {sum(v.get('served',0) for v in info['plans'].values())} 单。我的工作是{work}。"
    if mentions("工作","在干","在做","忙","职业","上班"):
        return f"我现在{r['activity']}。我在镇里的安排是{work}，最想做{p['title']}。"
    if mentions("你好","早上好","晚上好","嗨","早安"):
        return ("嗯，镇长好。" if p["trait"] in ("内向","安静","慢热") else "镇长好呀！")+f"我刚在忙{r['activity']}，一会儿想聊聊{p['hobby']}。"
    recent = next((v for v in reversed(stories) if v["actor"]==aid and v["day"]==info["today"]["day"]), None)
    if recent:
        return recent["text"]+"。"+("这可是我的小目标！" if recent["first"] else "今天还挺充实的。")
    return "我现在"+r["activity"]+"。"+("最近我在忙"+p["hobby"]+"。" if p["fulfilled"] else "我还想"+p["dream"]+"。")
