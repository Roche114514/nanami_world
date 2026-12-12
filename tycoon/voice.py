"""Offline speech for town copies. Only bounded cues survive reading a host card."""
import re

from .state import Rejected

# Explicit speaking instructions outrank a biography. Do not use quotes from
# the card as lines, even when they look like sample conversation.
CUES = {
    "含蓄": "寡言|少言|话少|无口|不善言辞|内向|慢热|腼腆|害羞|怯生生|胆怯|小声|结巴|安静|沉默|shy|introvert|timid|reserved|quiet",
    "明快": "元气|欢快|充满活力|开朗|外向|直爽|活泼|热情|热血|兴奋|活力|话多|lively|cheerful|energetic|outgoing|bubbly",
    "冷静": "冷静|冷酷|简洁|简练|简短|理性|严谨|冷淡|清冷|平淡|平静|沉稳|认真|淡漠|高冷|冷漠|一板一眼|面无表情|逻辑|calm|stoic|serious|analytical|concise|aloof|deadpan",
    "俏皮": "俏皮|爱玩笑|开玩笑|调皮|调侃|戏谑|戏弄|古灵精怪|捉弄|恶作剧|幽默|爱逗|爱撒娇|playful|teasing|mischievous|witty",
    "礼貌": "敬语|礼貌|彬彬有礼|谦逊|客气|恭敬|谦恭|毕恭毕敬|礼仪|端庄|polite|courteous|formal|respectful",
    "温柔": "温柔|体贴|温和|轻柔|温暖|柔和|温婉|细心|温声|轻声细语|慈爱|善解人意|细腻|gentle|kindhearted|soft.spoken|tender|caring|soothing",
    "嘴硬": "傲娇|嘴硬|毒舌|挖苦|别扭|讽刺|不坦率|口是心非|tsundere|sarcastic|snarky",
    "文雅": "古风|古典|文言|典雅|文雅|雅致|诗意|优雅|书面语|引经据典|poetic|elegant|archaic",
    "直率": "直率|坦率|干脆|豪爽|粗犷|直接|直白|大大咧咧|爽朗|直来直去|率直|blunt|straightforward|frank",
    "随和": "随和|平和|朴实|自然随意|慵懒|懒散|悠闲|随性|easygoing|laid.back|casual|relaxed",
}
_WORD = re.compile("|".join("(?P<t%d>%s)" % (i, s) for i, s in enumerate(CUES.values())), re.I)
_TONES = tuple(CUES)
_EXAMPLES = re.compile(r"说话风格|台词示例|语音示例|对话示例|语言风格|example dialogue|speaking style", re.I)
_SAY = re.compile(r"说话|语[气调速尾]|言谈|言辞|说起话|口吻|措辞|口癖|谈吐|用词|台词|语言风格|说话方式|表达方式|speaking|talks?|speech|tone of voice|dialogue", re.I)
_NEG = re.compile(r"(?:并非|不会|不是|不要|不再|讨厌|拒绝|从不|没有|避免|禁止|不|毫无|no[t]? |never )(?:(?:会|用|是|再|很|那么|喜欢|使用|说话|显得|太|过于|特别|very )|[的地、 ]){0,4}$", re.I)
_JOIN = r"[\s:：为是用以叫作做「『【（(“‘\"'《]*(?:通常|一般|习惯|喜欢|有时|多|常|会|都|总是)?[\s:：为是用以叫作做「『【（(“‘\"'《]*"
_ME = re.compile(r"(?:自称|第一人称(?:代词)?|称自己)" + _JOIN +
                 r"(本小姐|本姑娘|本大爷|本公主|本王|本座|本宫|大小姐|吾辈|人家|自己(?:的名字|的姓名)?|名字|本名|本人|在下|小生|妾身|老朽|咱家|咱(?!们)|俺|吾|余|我)")
_YOU = re.compile(r"(?:(?:称呼|称|叫)(?:对方|玩家|镇长|用户|主控|你|您|\{\{user\}\}|user)|(?:对|给)(?:玩家|镇长|用户|主控|你|user)的称呼)" +
                  _JOIN + r"(镇长大人|镇长先生|镇长小姐|镇长|前辈|主人|老师|队长|店长|团长|社长|指挥官|旅行者|旅人|大人|先生|小姐|搭档|朋友|伙伴|老板娘|老板|阁下|您|哥哥|姐姐|师父|师傅|兄弟|学长|学姐|同学|君上|陛下)", re.I)
_TAIL = re.compile(r"(?:口癖|语尾|句尾|尾音|结尾|话尾)(?:经常|习惯|喜欢|总是|偶尔|使用|带上|带有|加上|常|会|加|带|是|为|用|语气词|助词|的|说)*" +
                   _JOIN + r"(喵呜|喵|汪|哟|哒|呀|哩|诶|啦|哦|呢|噢|嘛|啾|咯|♪|～)")
_HANDLE = re.compile(r"[\u3400-\u9fffぁ-ヿA-Za-z0-9·]{1,10}")
_ENDS = ("喵呜","喵","汪","哟","哒","呀","哩","诶","啦","哦","呢","噢","嘛","啾","咯","♪","～","无")


def _cue(pattern, text):
    return next((m[1] for m in pattern.finditer(text)
                 if not _NEG.search(text[max(0,m.start()-12):m.start()])), "")


def infer(brief, setting):
    """Keep just a register and explicitly named forms of address, never arbitrary prose."""
    text = str(brief or "")[:1200] + "\n" + str(setting or "")[:32000]
    score = {}
    for m in _WORD.finditer(text):
        i = m.start()
        ctx = text[max(0,i-65):i]
        if _NEG.search(ctx) or (ctx[-1:].isascii() and ctx[-1:].isalpha() and m[0].isascii()):
            continue
        tone = _TONES[int(m.lastgroup[1:])]
        local = re.split(r"[。！？!?；;\n]",ctx)[-1]
        if _SAY.search(local) or _SAY.search(text[m.end():m.end()+6]):
            weight = 10
        elif re.search(r"性格|个性|待人|character traits|personality", local, re.I):
            weight = 6
        else:
            weight = 3 if i < min(1200,len(brief or "")) else 1
        peak, count = score.get(tone, (0,0))
        score[tone] = (max(peak,weight),count+1)
    me = _cue(_ME,text)
    if me.startswith("自己") or me=="名字" or re.search(r"(?<!不)(?<!不要)(?:用|以)(?:自己的)?名字自称",text):
        me = "本名"
    tone = max(score,key=score.get) if score else ""
    # Some cards describe speech exclusively through examples. Count the
    # phrasing in the marked section, not in events, lore or biographies.
    examples = _EXAMPLES.search(text)
    if examples:
        part = text[examples.end():examples.end()+850]
        if not me:
            for pronoun in ("咱","人家","俺","吾","在下","本小姐"):
                hits = len(re.findall(pronoun+r"(?!们)",part))
                if hits>=3 and hits>part.count("我"):
                    me = pronoun
                    break
        marks = part.count("～")+part.count("~")
        bangs = part.count("！")+part.count("!")
        if score.get(tone,(0,))[0]<10 and marks>=3 and bangs>=5:
            tone = "俏皮" if part.count("哈")+part.count("啦")>=5 else "明快"
    return dict(tone=tone, first=me, address=_cue(_YOU,text), tail=_cue(_TAIL,text))


def excerpt(setting):
    """When dialogue is enabled, use part of the existing 420-character budget
    for actual speech even when a long history precedes that section.
    """
    cue = _EXAMPLES.search(setting) or _SAY.search(setting)
    if not cue or cue.start() < 124:
        return setting[:420]
    return setting[:116]+" … "+setting[cue.start():cue.start()+301]


def index_card(index, name, brief, setting):
    # A full world snapshot may read the same card repeatedly.
    key = hash((brief, setting))
    if name not in index or index[name][0] != key:
        index[name] = (key, infer(brief,setting))


def validate(patch):
    if not isinstance(patch,dict) or set(patch)-{"tone","first","address","tail"}:
        raise Rejected("请选择有效的对话风格。")
    for k,v in patch.items():
        if (not isinstance(v,str) or not v or
                (k=="tone" and v not in CUES) or (k=="tail" and v not in _ENDS)
                or (k in ("first","address") and not _HANDLE.fullmatch(v))):
            raise Rejected("请选择对话风格，称呼最多 10 个字。")


def for_actor(town, aid):
    actor, r = town.actors[aid], town.people[aid]
    if r.get("source")!="pack":
        return None
    link = actor.get("host_character") or actor["name"]
    engine = town.engine
    if engine._town_voices is None:
        # Old saves only carry a host link. Rebuild once, never on every tick.
        cards = engine.list_host_characters()
        if engine._town_voices is None:
            engine._town_voices = {}
            for card in cards:
                index_card(engine._town_voices,card["name"],card.get("brief",""),card.get("setting",""))
    match = engine._town_voices.get(link)
    auto = match[1] if match else infer(actor.get("persona_brief",""),"")
    override = r.get("voice_override",{})
    cue = dict(auto, **override)
    p = r.get("profile",{})
    tone = cue["tone"] or infer(p.get("trait",""),"")["tone"] or "随和"
    return dict(tone=tone, first=(actor["name"] if cue["first"]=="本名" else cue["first"] or "我"),
                address=cue["address"] or ("镇长大人" if tone=="礼貌" else "镇长"),
                tail="" if cue["tail"]=="无" else cue["tail"])


def _line(s, pattern, **kw):
    line = pattern.format(me=s["first"], you=s["address"], **kw)
    tail = s["tail"]
    if tail and line[-1:] in "。！？" and not line[:-1].endswith(tail):
        if tail in ("～","♪"):
            line = line[:-1]+tail
        elif tail in ("喵","喵呜","汪","啾") or line[-2:-1] not in "呢吧啊哟哦啦呀嘛哒":
            line = line[:-1]+tail+line[-1]
    return line


# The choice, cost and outcome are always supplied by the simulation. Each
# scene is written in the speaker's register before inserting names or facts.
CAMP = {
    # call, last bag, planted, served, at dusk
    "含蓄": ("那个……", "{you}……袋子里就剩这点麦子了。今晚煮了吃，还是……留种？",
           "种好了。明早……能一起去浇水吗？", "这碗给你……明天还得去桥头补麦种。", "这里……有空位。"),
    "明快": ("快看这儿！", "{you}，猜{me}翻到了什么！最后一袋麦子！今晚就熬粥？还是种下去，等着收一大片？",
           "最后一粒也种下去啦！明早来比比谁先到井边？", "趁热喝！明早的头一件事，去桥头找麦种！", "来烤烤火吧！"),
    "冷静": ("有件事。", "只剩一袋小麦。留种，晚饭就得另买。煮粥，明天要补种子。{you}，怎么选？",
           "播完了。浇水安排在明早。", "粥分完了。明天先去桥头补足麦种。", "谈谈明天。"),
    "俏皮": ("猜猜看！", "今晚让谁先吃饱，{you}？地里的小虫，还是{me}这个大馋虫？最后一袋麦子，留种、煮粥，只能选一个！",
           "种好啦！明早得给它们喝口井水。", "锅都快见底啦！明天去桥头找麦种，可别又馋了。", "来占个好位子～"),
    "礼貌": ("请留步", "{you}，行囊里还剩最后一袋麦子。请问是留作种子，还是请{me}先为大家备粥？",
           "已经播种完毕。明早还请记得浇水。", "请慢用。明天还需要去桥头补一袋麦种。", "请坐一会儿。"),
    "温柔": ("慢点走呀", "{you}，走了这么远，饿了吗？最后一袋麦子可以熬粥。要是舍不得，就留着种，好不好？",
           "土盖好了。等明早凉快些，一起提水去吧。", "吹一吹，小心烫。麦种的事，明天去桥头看看就好。", "火边暖和些。"),
    "嘴硬": ("喂，等等。", "别看{me}，这可是最后一袋麦子。留种还是煮粥？先说好，{me}可没喊饿。",
           "种都种了，明早可别忘记浇水。", "顺便盛了你的份。明天可别忘了去桥头补麦种。", "那边不冷吗？"),
    "文雅": ("且慢一步", "一袋余粮，入土可作新苗，入锅可暖今宵。{you}，这最后一袋麦子，留种还是熬粥？",
           "麦种已入土。待到明朝，再取井水来润一润。", "一碗清粥，正好暖胃。明日再到桥头寻些麦种吧。", "且听一阵水声。"),
    "直率": ("等会儿！", "{you}，就一袋麦子了。种还是煮？{me}听你的，定了就干！",
           "种好了。明早提水，别睡过头！", "吃饱了才有劲。明天上桥头补麦种！", "坐，聊两句！"),
    "随和": ("过来看看", "欸，{you}，{me}刚翻了翻包，还有最后一袋麦子。拿去种，还是今晚煮点粥喝？",
           "这就种完了。等明早再来浇水吧。", "粥熬好了。明天顺路去桥头看看麦种吧。", "坐这边吧。"),
}

CHAT = {
    # hello, introduce, listen, remember, see you
    "含蓄": ("嗯……{you}好。刚刚还在想，要聊点什么才好。", "{me}叫{name}……平时喜欢{hobby}。说起这个，话会多一点。",
           "嗯……{me}在听。", "……记得。{memory}", "嗯。下次……再聊。"),
    "明快": ("{you}！见到你真好！", "{me}是{name}！一聊到{hobby}，可就停不下来了！",
           "快说快说，{me}听着呢！", "怎么会忘！{memory}", "回头见！有新鲜事记得喊上{me}！"),
    "冷静": ("你好，{you}。有什么事？", "{name}。{me}喜欢{hobby}，空闲时会花不少时间在这上面。",
           "说吧。{me}有时间。", "记得。{memory}", "好，回见。"),
    "俏皮": ("哟，{you}！是专程来找{me}的吗？", "{me}叫{name}。要是提起{hobby}，眼睛就会亮起来，很好认吧？",
           "要听趣事，还是要跟{me}讲秘密？", "嘿，想考{me}？{memory}", "这么快就走啦？好吧，下回见！"),
    "礼貌": ("{you}，您好。很高兴见到您。", "{me}叫{name}，平日的爱好是{hobby}。还请多多关照。",
           "请讲，{me}在听。", "当然记得。{memory}", "您慢走，愿您今天一切顺利。"),
    "温柔": ("{you}，来啦。今天过得还好吗？", "{me}叫{name}。平时喜欢{hobby}，有机会也想听听你的爱好。",
           "别着急。想从哪里说起都好。", "记得呀。{memory}", "回去路上慢些，累了就歇一歇。"),
    "嘴硬": ("还知道来啊，{you}。……也没等多久。", "{name}。{me}是挺喜欢{hobby}的，有这么明显吗？",
           "说吧，反正这会儿也没别的事。", "这种事，想忘也难吧。{memory}", "走吧走吧。……路上小心。"),
    "文雅": ("{you}，幸会。今日可好？", "{me}名叫{name}，闲时最爱{hobby}。不知可算同好？",
           "此刻正好闲着，愿闻其详。", "那一幕还在眼前。{memory}", "就此别过，改日再叙。"),
    "直率": ("哟，{you}！找{me}有事？", "{me}叫{name}，最喜欢{hobby}。有共同爱好就好办！",
           "想聊啥？直说就行！", "那还能忘？{memory}", "行，回见！"),
    "随和": ("嗨，{you}。今天还顺利吗？", "{me}叫{name}，空闲下来就喜欢{hobby}。你呢？",
           "随便聊聊吧。", "记得啊。{memory}", "那就回头见。"),
}


# Routine proposals, news, a personal detail and a question left open for
# the player. Named fields are data, never interpreted as format strings.
TALK = {
    # suggestion, current activity, free conversation, goal
    "含蓄": ("{you}……{idea}，可以吗？", "{me}刚才{act}……没事的，你说。", "想聊聊{hobby}……你也感兴趣吗？", "有件事……{me}一直想{goal}。"),
    "明快": ("{you}！{idea}，好不好？", "{me}正{act}！你那边怎么样？", "一提起{hobby}，{me}就来精神了！你呢？", "说好了！{me}想{goal}！"),
    "冷静": ("{idea}。{you}，你怎么看？", "{me}眼下{act}。", "{me}对{hobby}更有兴趣。想从哪儿说起？", "目标很明确。{me}想{goal}。"),
    "俏皮": ("{you}，{me}想了个主意。{idea}，怎么样？", "嘿，来得正好！{me}刚才{act}。", "猜猜{me}闲下来最爱做什么？提示一下，跟{hobby}有关！", "偷偷告诉你，{me}想{goal}！"),
    "礼貌": ("打扰了，{you}。{idea}，您看可以吗？", "{me}这会儿{act}。谢谢您的关心。", "如果您也喜欢{hobby}，不妨和{me}聊聊？", "若有机会，{me}希望能{goal}。"),
    "温柔": ("{you}，{idea}。你觉得这样好不好？", "{me}这会儿{act}。你也别太累了。", "忙完以后，要不要聊聊{hobby}？也想听听你喜欢的事。", "能{goal}，{me}就很开心了。"),
    "嘴硬": ("先听完再说。{idea}。……你觉得呢？", "{me}在忙啊，刚才{act}。……你问这个干嘛？", "想问{hobby}就直说。{me}也没说不想聊。", "{me}倒是想{goal}。你可别笑。"),
    "文雅": ("{you}，{idea}。意下如何？", "{me}此刻{act}。", "近来对{hobby}颇有兴致。{you}也喜欢吗？", "若能{goal}，也算了却一桩心愿。"),
    "直率": ("{idea}。{you}，行不行？", "{me}正{act}。有话直说！", "说起{hobby}，{me}可有得聊。你也喜欢？", "{me}就想{goal}，实实在在干一回。"),
    "随和": ("{idea}。你看呢，{you}？", "还好，{me}正{act}。", "闲着也是闲着，聊聊{hobby}怎么样？", "{me}一直想{goal}。慢慢来吧。"),
}


# A second greeting in a day, a task just finished, and a short lead-in for
# questions that need an exact number or a date from the ledger.
DAILY = {
    "含蓄": ("啊……又见面了。", "嗯……{done}。", "嗯……{fact}"),
    "明快": ("{you}，又碰到啦！", "快看，{done}！", "{you}，这个{me}知道！{fact}"),
    "冷静": ("又见面了。还有事？", "{done}。", "{fact}"),
    "俏皮": ("今天第几回碰见{me}啦，{you}？", "猜猜看？{done}！", "嘿，这个可难不倒{me}。{fact}"),
    "礼貌": ("{you}，还有什么可以帮您的吗？", "{done}。请您放心。", "{you}，据{me}所知，{fact}"),
    "温柔": ("又见面了呀。刚才走得急，有没有好好歇一歇？", "{done}。辛苦了，歇会儿吧。", "你问这个呀。{fact}"),
    "嘴硬": ("怎么又来了？……{me}又没说不欢迎。", "{done}。可别说{me}偷懒。", "这还用问？{fact}"),
    "文雅": ("{you}，今日真是有缘。", "{done}。总算不负这一番工夫。", "{you}若问此事，{fact}"),
    "直率": ("又见面了，{you}！", "搞定！{done}！", "简单。{fact}"),
    "随和": ("欸，又碰上了。", "好啦，{done}。", "噢，{fact}"),
}


def doing(s, activity):
    # The activity field is written for the town ledger, in third person.
    if activity=="在营火边等镇长":
        activity = "在营火边等"+("您" if s["tone"]=="礼貌" else "你")
    elif activity=="自由行动":
        activity = "在附近随便走走"
    return _line(s,TALK[s["tone"]][1],act=activity)


def propose(s, idea):
    return _line(s,TALK[s["tone"]][0],idea=idea)


def sunset(s, c, focus, huts, sold):
    if c["plot"]=="sown":
        note = "今天下了种，明早记得去看看那块地。"
    elif not c["seed"]:
        note = "今晚的粥喝完了，锅边还留着点麦香。"
    elif c["choice"]=="home":
        note = "桥那头都能看见木屋的灯了。" if huts else "天黑了，帐篷里也透着风。"
    else:
        note = "今天的货已经送出去了。" if sold else "刚才又听见了桥头的车铃。"
    wish = {"arts":"让桥头也响起我们自己的歌", "home":"在河边多添几盏人家的灯火",
            "food":"让大家每天都吃上自己种的粮食", "trade":"给镇里挣下第一笔积蓄"}[focus]
    return note + _line(s,TALK[s["tone"]][3],goal=wish)


def project(town, aid, r, v):
    """Keep old saves live. Dialogue is a projection, never part of a receipt."""
    s = for_actor(town, aid)
    if not s:
        return
    r["speech"] = s
    if not v:
        return
    t, p = s["tone"],r["profile"]
    from .economy import account_day
    again = r.get("greeted")==account_day(town.s)
    r["lines"] = lines = dict(ask=_line(s,CHAT[t][2]), greet=_line(s,DAILY[t][0] if again else CHAT[t][0]),
                              meet=doing(s,r["activity"]))
    req = v["requests"].get(aid)
    if req:
        from .community import PLANS, WORK
        k = req["key"]
        idea = {
            "venture": "{me}攒了些钱想开一家"+PLANS.get(k,{}).get("name","店")+"，一起去看看地",
            "job": "{me}想换个班，试试"+WORK.get(k,"别的工作"),
            "rest": "{me}有点累了，今天想歇一天",
            "food": "{me}有点饿，想让大家每天都吃上热饭",
            "quiet": "昨晚被室友吵醒了，想和对方约个安静时间",
            "home": "再搭间木屋，给新来的邻居留个床位",
            "dream": "{me}想"+p["dream"]+"，想商量一下"+PLANS.get(k,{}).get("name","选址")+"的事",
        }.get(req["kind"])
        if idea:
            v["requests"][aid] = dict(req,text=propose(s,idea.replace("{me}",s["first"],1)))
    c = v["camp"]
    if not c:
        return
    if aid == v["friend"]:
        call, story, sow, soup, fire = CAMP[t]
        lines.update(call=call,story=_line(s,story),fire=fire,
                     sow=_line(s,sow),soup=_line(s,soup))
    if c["plot"]=="watered":
        lines["water"] = _line(s,DAILY[t][1],done="麦田浇透了，两小时后可以收割")
    elif c["plot"]=="harvested":
        lines["harvest"] = _line(s,DAILY[t][1],done="4 份小麦都收进粮仓了")
    if v["next_chore"] and (aid==v["friend"] or not v["friend"]):
        task = {"sow": "把麦种种到河边" if c["seed"] else "先花 4 G 补一袋麦种，再去播种",
                "draw": "去井边提桶水浇麦苗", "water":"把备好的水提到田边浇麦苗",
                "harvest":"趁麦子熟了，把这 4 份小麦收进仓库"}[v["next_chore"]]
        lines["tend"] = propose(s,task)


def reply(info, aid, message, factual, work):
    """Keep town quantities and event descriptions tied to one snapshot."""
    r, v = info["residents"][aid],info.get("village") or {}
    s, p = r["speech"],r["profile"]
    tone = s["tone"]
    hi, intro, _, remember, bye = CHAT[tone]
    _, _, free, ambition = TALK[tone]
    def has(*words):
        return any(w in message for w in words)
    def say(pattern,**values):
        return _line(s,pattern,**values)
    def fact():
        # Do not rewrite the names of people, town projects or recorded events.
        line = s["first"]+factual[1:] if factual.startswith("我") and not factual.startswith("我们") else factual
        return say(DAILY[tone][2],fact=line)
    if has("回忆","记得","以前","上次","那天","一起做") and v:
        rows = v["memories"].get(aid,[])
        m = next((m for m in reversed(rows) if not m["text"].startswith("镇长来找")),None)
        if m:
            return say(remember,memory=m["text"])
        if rows:
            return say(remember,memory="上次你来找"+s["first"]+"聊过天。")
        return "还没有一起做过什么事。"+say(free,hobby=p["hobby"])
    if v and has("能帮","想要","缺什么","需要","建议") and aid in v["requests"]:
        return v["requests"][aid]["text"]
    if has("怎么称呼我","你叫我什么","你会叫我","怎么叫我"):
        return say("{you}。这样叫你，可以吗？")
    if has("自我介绍","介绍一下你","你是谁","叫什么","你的名字","你叫什么","认识你","怎么称呼"):
        if s["first"]==r["name"]:
            intro = (intro.replace("{me}叫{name}","{name}呀").replace("{me}是{name}","{name}在这儿")
                     .replace("{me}名叫{name}","{name}，幸会"))
        return say(intro,name=r["name"],hobby=p["hobby"])
    if has("心愿","梦想","理想","想做什么") and not p["fulfilled"] and "暂缓" not in factual:
        return say(ambition,goal=p["dream"])
    if has("爱好","兴趣","喜欢什么","最喜欢","闲时","休闲"):
        return say(free,hobby=p["hobby"])
    if has("工作","在干","在做","上班","职业","忙什么") and not has("钱","工资","演出","想做","心愿"):
        return doing(s,r["activity"])+"现在的分工是"+work+"。"
    if has("你的性格","性格怎么样"):
        return say("{me}的性格算是{trait}吧。",trait=p["trait"])
    if has("近况","过得","怎么样","还好吗","最近如何","累吗","心情","好不好") and not has(
            "生意","收入","朋友","关系","活动","演出","订单","安排","提案","旅客","游客","营业","排练","作息","工资","生活费"):
        need = ("想歇一会儿" if r["energy"]<35 else "想找点热乎的吃" if r.get("hunger",0)>=46 else "")
        if need:
            return propose(s,s["first"]+need)
        return doing(s,r["activity"])
    if has("工资","钱包","收入","时薪","钱","库存","几份","小麦","面包","磨坊","木板","朋友","邻居","起床","作息",
           "买到","建好","营业","昨天","擅长","心愿","理想","梦想","演出","食堂","做饭","烹饪","住在哪里","房间"):
        return fact()
    if has("再见","拜拜","晚安","回头见","先走了"):
        return say(bye)
    if has("早安","早上好","嗨","你好","您好","哈喽","晚上好","午安","下午好","好久不见","在吗"):
        return r.get("lines",{}).get("greet") or say(hi)
    if has("谢谢","辛苦了","多谢"):
        return {"礼貌":"您太客气了，能帮上忙就好。","嘴硬":"顺手而已。别想太多。",
                "含蓄":"嗯……能帮上忙就好。","明快":"嘿嘿，小事一桩！","俏皮":"嘿，记得下次也夸夸"+s["first"]+"！",
                "冷静":"不必客气。","直率":"谢什么，应该的！","文雅":"举手之劳，何足挂齿。"
                }.get(tone,"不客气，你也辛苦啦。")
    if factual.startswith("我现在"+r["activity"]+"。") or has("随便聊","聊天","说点什么","聊点什么"):
        return say(free,hobby=p["hobby"])
    return fact()
