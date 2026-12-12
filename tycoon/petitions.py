"""Resident requests and feedback driven by observed service, local to one town."""
from .economy import account_day
from .state import Rejected, integer
from .profiles import speaks_for_shop


REASONS = {
    "空岗": "店里没人开门，能安排一位负责人吗？",
    "通路受阻": "负责人被挡在路上了，能看看门锁和通道吗？",
    "缺勤": "负责人没来上班，能找人替班吗？",
    "通勤中": "开始营业时负责人还在路上，能帮忙看看通勤路线吗？",
    "岗位不匹配": "有人没排上，能换位更熟练的员工吗？",
    "等待超时": "等了太久，下次再来。",
    "离开队伍": "我得先走了。",
    "余额不足": "我的钱不够了。",
    "缺料": "店里缺材料，能安排备货吗？",
    "设备满载": "高峰时有人没排上，能添台设备吗？",
}



def init_petitions(state):
    """Group original voices once. Older towns have no reliable breakdown of missed visits."""
    petitions = {}
    for aid, resident in state["residents"].items():
        if not speaks_for_shop(resident):
            continue
        key = resident["wish"]
        petition = petitions.setdefault(key, dict(day=1, status="pending", voices={}, issues={}))
        petition["voices"][aid] = resident["quote"]
    if "development" in state:
        for key in ("cafe", "arcade"):
            petitions.setdefault(key, dict(day=1, status="pending", voices={}, issues={}))
    for key, shop in state["businesses"].items():
        petitions[key]["status"] = "built"
        shop["losses"] = {"旧档未分类": shop["missed"]} if shop["missed"] else {}
    state.update(petitions=petitions, rules_version=3)


def validate_petitions(state):
    petitions = state["petitions"]
    residents = state["residents"]
    if set(petitions) != ({"cafe", "arcade"} if "development" in state else {r["wish"] for r in residents.values()}):
        raise ValueError("建设心愿缺失")
    for key, petition in petitions.items():
        shop = state["businesses"].get(key)
        voices = {aid: r["quote"] for aid, r in residents.items() if r["wish"] == key and speaks_for_shop(r)}
        integer(petition["day"], 1, account_day(state))
        statuses = ("built",) if shop else ("pending", "deferred")
        if petition["voices"] != voices or petition["status"] not in statuses:
            raise ValueError("建设心愿与居民或设施不符")
        issues = petition["issues"]
        if not isinstance(issues, dict) or (issues and not shop):
            raise ValueError("居民反馈异常")
        for reason, issue in issues.items():
            if (reason not in REASONS or issue["status"] not in ("pending", "deferred")
                    or not issue["voices"] or not set(issue["voices"]).issubset(residents)):
                raise ValueError("改善提案异常")
            integer(issue["day"], 1, account_day(state))

            for voice in issue["voices"].values():
                integer(voice["day"], issue["day"], account_day(state))
                if not isinstance(voice["quote"], str):
                    raise ValueError("提议内容异常")
        if shop:
            losses = shop["losses"]
            if (set(losses).difference(REASONS, {"旧档未分类"})
                    or sum(integer(n, 1) for n in losses.values()) != shop["missed"]):
                raise ValueError("未接待人数与原因不符")


def set_deferred(petition, reason, defer):
    if not isinstance(reason, str):
        raise Rejected("请选择有效的提案。")
    target = petition["issues"].get(reason) if reason else petition
    if not target or target["status"] != ("pending" if defer else "deferred"):
        raise Rejected("提案状态已改变，请重新查看。")
    target["status"] = "deferred" if defer else "pending"


def observe_visit(state, key, aid, reason):
    issues = state["petitions"][key]["issues"]
    if not reason:
        for cause in list(issues):
            issues[cause]["voices"].pop(aid, None)
            if not issues[cause]["voices"]:
                del issues[cause]
        return
    shop = state["businesses"][key]
    shop["missed"] += 1
    losses = shop["losses"]
    losses[reason] = losses.get(reason, 0) + 1
    day = account_day(state)
    issue = issues.setdefault(reason, dict(day=day, voices={}, status="pending"))
    hour, minute = divmod(state["clock"]["minute"] % 1440, 60)
    issue["voices"].setdefault(aid, dict(day=day, quote=f"{hour:02}:{minute:02} {REASONS[reason]}"))


def feedback(petition, shop, job):
    if not shop:
        return next(iter(petition["voices"].values()), "暂时没有居民提出这份心愿。")
    if not shop["worker"]:
        return "地方有了，还需要一位" + job + "来开门。"
    status = shop["status"]
    if status in ("缺勤", "通路受阻", "门未连通或已锁"):
        return REASONS.get(status, REASONS["通路受阻"])
    issues = petition["issues"]
    for reason in REASONS:
        if reason in issues and issues[reason]["status"] == "pending":
            return REASONS[reason]
    if issues:
        return "改善提案已暂缓，等镇长有空再处理。"
    if shop["status"] == "待上班":
        return "人选定了，等下一轮看看接待情况吧。"
    if shop["served"] or shop["last_served"]:
        return "心愿实现了，谢谢镇长！"
    return "人选定了，期待第一次营业！"
