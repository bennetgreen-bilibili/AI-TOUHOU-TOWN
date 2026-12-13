# -*- coding: utf-8 -*-
"""play/core/groups.py —— 团体财政、领袖收入分配与成员生活成本负担系统（E3）。

设计原则：
- 团体领袖掌握公库（treasury），可设定成员固定日薪、调整营收分成比例、发临时赏赐或自掏腰包注资；
- 团体每日统一从公库负担非零成本成员的生活开销（upkeep），让普通成员享有低压力的团体供养；
- 公库余额不足时绝不扣成负资产，而是切入「节衣缩食」状态，生成趣味叙事提醒领袖开源节流；
- 玩家扮演普通成员时可按日领薪/分成，并可凭信赖向领袖申请加薪。
"""

from core import effects as effects_mod
from core import economy as economy_mod

DEFAULT_GROUPS = {
    "红魔馆": {
        "name": "红魔馆",
        "region": "红魔馆",
        "leaders": ["蕾米莉亚·斯卡蕾特"],
        "members": ["芙兰朵露·斯卡蕾特", "十六夜咲夜", "红美铃", "帕秋莉·诺蕾姬", "小恶魔"],
        "treasury": 120000,
        "base_income": 3200,
        "member_share_pct": 30,
        "default_wages": {"芙兰朵露·斯卡蕾特": 400, "十六夜咲夜": 800, "红美铃": 420, "帕秋莉·诺蕾姬": 600, "小恶魔": 320},
        "upkeep_overrides": {"芙兰朵露·斯卡蕾特": 260, "帕秋莉·诺蕾姬": 350, "十六夜咲夜": 260, "红美铃": 240, "小恶魔": 180},
    },
    "永远亭": {
        "name": "永远亭",
        "region": "永远亭",
        "leaders": ["八意永琳", "蓬莱山辉夜"],
        "members": ["铃仙·优昙华院·因幡", "因幡帝"],
        "treasury": 95000,
        "base_income": 2600,
        "member_share_pct": 25,
        "default_wages": {"铃仙·优昙华院·因幡": 520, "因幡帝": 360},
        "upkeep_overrides": {"铃仙·优昙华院·因幡": 220, "因幡帝": 160},
    },
    "守矢神社": {
        "name": "守矢神社",
        "region": "守矢神社",
        "leaders": ["八坂神奈子", "洩矢诹访子"],
        "members": ["东风谷早苗"],
        "treasury": 68000,
        "base_income": 2200,
        "member_share_pct": 30,
        "default_wages": {"东风谷早苗": 550},
        "upkeep_overrides": {"东风谷早苗": 200},
    },
    "白玉楼": {
        "name": "白玉楼",
        "region": "白玉楼",
        "leaders": ["西行寺幽幽子"],
        "members": ["魂魄妖梦"],
        "treasury": 80000,
        "base_income": 1600,
        "member_share_pct": 25,
        "default_wages": {"魂魄妖梦": 480},
        "upkeep_overrides": {"魂魄妖梦": 180},
        "extra_upkeep": 420,  # 幽幽子惊人的茶点与伙食开销
        "extra_upkeep_label": "白玉楼茶点伙食",
    },
    "八云家": {
        "name": "八云家",
        "region": "博丽神社",
        "leaders": ["八云紫"],
        "members": ["八云蓝", "橙"],
        "treasury": 150000,
        "base_income": 2000,
        "member_share_pct": 25,
        "default_wages": {"八云蓝": 700, "橙": 220},
        "upkeep_overrides": {"八云蓝": 200, "橙": 120},
    },
    "命莲寺": {
        "name": "命莲寺",
        "region": "人间之里",
        "leaders": ["圣白莲"],
        "members": ["娜兹玲", "云居一轮", "村纱水蜜", "寅丸星", "多多良小伞"],
        "treasury": 42000,
        "base_income": 1800,
        "member_share_pct": 20,
        "default_wages": {"寅丸星": 360, "娜兹玲": 280, "云居一轮": 260, "村纱水蜜": 260, "多多良小伞": 180},
        "upkeep_overrides": {},
    },
    "神灵庙": {
        "name": "神灵庙",
        "region": "人间之里",
        "leaders": ["丰聪耳神子"],
        "members": ["苏我屠自古", "物部布都", "霍青娥"],
        "treasury": 60000,
        "base_income": 1900,
        "member_share_pct": 20,
        "default_wages": {"物部布都": 360, "苏我屠自古": 320, "霍青娥": 300},
        "upkeep_overrides": {},
    },
    "地灵殿": {
        "name": "地灵殿",
        "region": "地底旧都",
        "leaders": ["古明地觉"],
        "members": ["火焰猫燐", "灵乌路空", "古明地恋"],
        "treasury": 55000,
        "base_income": 1400,
        "member_share_pct": 20,
        "default_wages": {"火焰猫燐": 320, "灵乌路空": 320, "古明地恋": 200},
        "upkeep_overrides": {},
    },
}


def ensure_groups(world):
    """确保世界字典中已初始化内置团体财政结构（幂等，保留已有存档余额与自定义设置）。"""
    groups = world.d.setdefault("groups", {})
    actors = world.d.get("actors") or {}
    cur_day = int(getattr(world, "day", 1) or 1)
    for gid, spec in DEFAULT_GROUPS.items():
        if gid in groups and isinstance(groups[gid], dict):
            groups[gid].setdefault("last_settled_day", cur_day)
            groups[gid].setdefault("recent_ledger", [])
            continue
        leaders = [n for n in spec["leaders"] if n in actors]
        members = [n for n in spec["members"] if n in actors]
        if not leaders and not members:
            continue
        wages = {}
        upkeeps = {}
        for m in members:
            wages[m] = int((spec.get("default_wages") or {}).get(m, 300))
            if m in (spec.get("upkeep_overrides") or {}):
                upkeeps[m] = int(spec["upkeep_overrides"][m])
            else:
                _, uk, _ = economy_mod.actor_cost_tier(m, actors.get(m))
                upkeeps[m] = int(uk)
        groups[gid] = {
            "id": gid,
            "name": spec["name"],
            "region": spec["region"],
            "leaders": leaders,
            "members": members,
            "treasury": int(spec["treasury"]),
            "base_income": int(spec["base_income"]),
            "member_share_pct": int(spec["member_share_pct"]),
            "wages": wages,
            "upkeeps": upkeeps,
            "extra_upkeep": int(spec.get("extra_upkeep", 0)),
            "extra_upkeep_label": spec.get("extra_upkeep_label", ""),
            "austerity": False,
            "last_settled_day": cur_day,
            "recent_ledger": [],
        }
    return groups


def group_of_actor(world, actor_name=None):
    """查找角色所属团体，返回 (gid, group_dict, role)，无归属返回 (None, None, None)。"""
    groups = ensure_groups(world)
    name = actor_name or world.player
    for gid, g in groups.items():
        if name in (g.get("leaders") or []):
            return gid, g, "leader"
        if name in (g.get("members") or []):
            return gid, g, "member"
    return None, None, None


def total_daily_upkeep(group):
    """计算团体每日需负担的成员生活成本总额。"""
    u = sum(int(v) for v in (group.get("upkeeps") or {}).values())
    return u + int(group.get("extra_upkeep", 0))


def total_daily_wages(group):
    return sum(int(v) for v in (group.get("wages") or {}).values())


def set_member_wage(world, member_name, wage):
    """团体领袖调整某位成员的每日俸禄。"""
    gid, g, role = group_of_actor(world, world.player)
    if not g or role != "leader":
        return False, "只有团体领袖才能调整成员俸禄。"
    target = world._actor_name(member_name) if hasattr(world, "_actor_name") else member_name
    if target not in (g.get("members") or []):
        return False, "%s不是%s的成员。" % (member_name, g["name"])
    val = max(0, min(5000, int(wage)))
    old = int((g.get("wages") or {}).get(target, 0))
    g.setdefault("wages", {})[target] = val
    if val > old:
        effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": target, "affinity": 3, "trust": 2}, source="group_wage")
    elif val < old:
        effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": target, "affinity": -2, "trust": -1}, source="group_wage")
    world.add_fact("%s把%s在%s的日薪调为 %s" % (world.player, target, g["name"], economy_mod.format_coins(val)),
                   visible=0.4, kind="group")
    return True, "已将%s的日薪从 %s 调整为 %s。" % (
        target, economy_mod.format_coins(old), economy_mod.format_coins(val))


def set_split_ratio(world, pct):
    """团体领袖调整每日营收分给成员的比例（0%~80%）。"""
    gid, g, role = group_of_actor(world, world.player)
    if not g or role != "leader":
        return False, "只有团体领袖才能调整成员分成比例。"
    val = max(0, min(80, int(pct)))
    old = int(g.get("member_share_pct", 25))
    g["member_share_pct"] = val
    if val > old:
        for m in g.get("members") or []:
            effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": m, "affinity": 2, "trust": 1}, source="group_split")
    return True, "%s营收分成已调整为：成员分红 %d%%、公库留成 %d%%。" % (g["name"], val, 100 - val)


def fund_treasury(world, amount):
    """自掏腰包向所属团体公库注资。"""
    gid, g, role = group_of_actor(world, world.player)
    if not g:
        return False, "你目前不属于任何内置团体。"
    amt = max(1, int(amount))
    me = world.actor(world.player) or {}
    if int(me.get("coins", 0)) < amt:
        return False, "你身上只有 %s，不足以注资 %s。" % (
            economy_mod.format_coins(me.get("coins", 0)), economy_mod.format_coins(amt))
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -amt}, source="group_fund")
    g["treasury"] = int(g.get("treasury", 0)) + amt
    if g["treasury"] >= total_daily_upkeep(g) + total_daily_wages(g):
        g["austerity"] = False
    world.add_fact("%s向%s公库注资 %s" % (world.player, g["name"], economy_mod.format_coins(amt)),
                   visible=0.4, kind="group")
    return True, "已向%s公库注资 %s（当前公库余额：%s）。" % (
        g["name"], economy_mod.format_coins(amt), economy_mod.format_coins(g["treasury"]))


def draw_treasury(world, amount):
    """团体领袖从公库支取个人零用/活动经费（每日限额 5,000 文，过度支取影响成员观感）。"""
    gid, g, role = group_of_actor(world, world.player)
    if not g or role != "leader":
        return False, "只有团体领袖才能从公库支取经费。"
    amt = max(1, int(amount))
    today = int(getattr(world, "day", 1) or 1)
    if int(g.get("last_draw_day", 0)) != today:
        g["last_draw_day"] = today
        g["drawn_today"] = 0
    if int(g.get("drawn_today", 0)) + amt > 5000:
        return False, "领袖每日最多从公库支取 5,000 文（今日已支取 %s）。" % economy_mod.format_coins(g.get("drawn_today", 0))
    if int(g.get("treasury", 0)) < amt:
        return False, "%s公库只有 %s，不足以支取 %s。" % (
            g["name"], economy_mod.format_coins(g.get("treasury", 0)), economy_mod.format_coins(amt))
    g["treasury"] = int(g.get("treasury", 0)) - amt
    g["drawn_today"] = int(g.get("drawn_today", 0)) + amt
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": amt}, source="group_draw")
    reserve = (total_daily_upkeep(g) + total_daily_wages(g)) * 3
    warn = ""
    if g["treasury"] < reserve:
        for m in g.get("members") or []:
            effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": m,
                                             "affinity": -2, "trust": -1, "ripple": False}, source="group_draw")
        warn = "（公库偏紧，成员们私下小声嘀咕了几句）"
    world.add_fact("%s从%s公库支取了 %s 经费" % (world.player, g["name"], economy_mod.format_coins(amt)),
                   visible=0.35, kind="group")
    return True, "已从%s公库支取 %s 入袋（公库余 %s）。%s" % (
        g["name"], economy_mod.format_coins(amt), economy_mod.format_coins(g["treasury"]), warn)


def pay_from_group_treasury(world, gid, cost):
    """尝试由指定团体公库直接拨付产业升级/推广费用，返回 (ok, used_treasury)。"""
    if not gid or cost <= 0:
        return False, False
    g = (ensure_groups(world) or {}).get(gid)
    if not g:
        return False, False
    if int(g.get("treasury", 0)) < int(cost):
        return False, False
    g["treasury"] = int(g.get("treasury", 0)) - int(cost)
    return True, True


def grant_bonus(world, member_name, amount):
    """领袖从公库给指定成员发临时奖金。"""
    gid, g, role = group_of_actor(world, world.player)
    if not g or role != "leader":
        return False, "只有团体领袖才能从公库发放赏赐。"
    target = world._actor_name(member_name) if hasattr(world, "_actor_name") else member_name
    if target not in (g.get("members") or []):
        return False, "%s不是%s的成员。" % (member_name, g["name"])
    amt = max(50, int(amount))
    if int(g.get("treasury", 0)) < amt:
        return False, "%s公库只有 %s，不足以发放 %s 赏赐。" % (
            g["name"], economy_mod.format_coins(g.get("treasury", 0)), economy_mod.format_coins(amt))
    g["treasury"] = int(g.get("treasury", 0)) - amt
    ta = world.actor(target)
    if ta is not None:
        ta["coins"] = int(ta.get("coins", 0)) + amt
    aff_b = min(8, max(2, amt // 400))
    tr_b = min(5, max(1, amt // 600))
    effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": target,
                                     "affinity": aff_b, "trust": tr_b}, source="group_bonus")
    world.add_fact("%s从%s公库赏赐了%s %s" % (world.player, g["name"], target, economy_mod.format_coins(amt)),
                   visible=0.45, kind="group")
    return True, "已从%s公库向%s发放赏赐 %s（亲密+%d，信赖+%d；公库余 %s）。" % (
        g["name"], target, economy_mod.format_coins(amt), aff_b, tr_b, economy_mod.format_coins(g["treasury"]))


def request_raise(world, delta=150):
    """成员向团体领袖申请加薪（凭信赖/亲密判定）。"""
    gid, g, role = group_of_actor(world, world.player)
    if not g or role != "member":
        return False, "只有团体成员才能向领袖申请加薪。"
    leaders = g.get("leaders") or []
    leader = leaders[0] if leaders else ""
    tr = world.trust(world.player, leader) if (leader and hasattr(world, "trust")) else 0
    aff = world._rel(world.player, leader) if (leader and hasattr(world, "_rel")) else 0
    if tr < 12 and aff < 25:
        return False, "%s觉得还不到涨俸禄的时候（需信赖≥12 或 亲密≥25，当前信赖%+d/亲密%+d）。" % (
            leader or "领袖", tr, aff)
    inc = max(50, min(600, int(delta or 150)))
    cur = int((g.get("wages") or {}).get(world.player, 300))
    nxt = min(5000, cur + inc)
    g.setdefault("wages", {})[world.player] = nxt
    world.add_fact("%s同意把%s在%s的日薪提高到 %s" % (
        leader or "领袖", world.player, g["name"], economy_mod.format_coins(nxt)), visible=0.4, kind="group")
    return True, "%s点头答应了你的请求！你在%s的日薪提高至 %s。" % (
        leader or "领袖", g["name"], economy_mod.format_coins(nxt))


# ------------------------------------------------------------------ 每日团体财政结算
def settle_daily_groups(world, current_day=None):
    """跨日结算所有团体：公库进账 → 负担成员生活成本 → 按俸禄与分成发放收入；公库见底自动节衣缩食。"""
    day = int(current_day if current_day is not None else (getattr(world, "day", 1) or 1))
    groups = ensure_groups(world)
    reports = []

    for gid, g in groups.items():
        last_d = int(g.get("last_settled_day") or day)
        if day <= last_d:
            continue
        days_due = min(7, day - last_d)
        g["last_settled_day"] = day

        reg = g.get("region") or "人间之里"
        prosp = effects_mod.region_stat(world, reg, "prosperity")
        inc_mul = 0.8 + prosp / 120.0
        gross_inc = int(round(int(g.get("base_income", 1500)) * inc_mul)) * days_due
        g["treasury"] = int(g.get("treasury", 0)) + gross_inc

        upkeep_total = total_daily_upkeep(g) * days_due
        wages_map = g.get("wages") or {}
        members = [m for m in (g.get("members") or []) if world.actor(m)]
        share_pool = int(round(gross_inc * (int(g.get("member_share_pct", 25)) / 100.0)))
        per_member_share = (share_pool // len(members)) if members else 0

        wages_total = sum(int(wages_map.get(m, 0)) * days_due + per_member_share for m in members)
        need_total = upkeep_total + wages_total

        if int(g["treasury"]) >= need_total:
            g["treasury"] -= need_total
            g["austerity"] = False
            for m in members:
                pay = int(wages_map.get(m, 0)) * days_due + per_member_share
                ma = world.actor(m)
                if ma is not None and pay > 0:
                    ma["coins"] = int(ma.get("coins", 0)) + pay
            line = "第%d天【%s】财政：公库入账 %s，负担成员生活费 %s，发放俸禄与分成 %s，余额 %s" % (
                day, g["name"],
                economy_mod.format_coins(gross_inc),
                economy_mod.format_coins(upkeep_total),
                economy_mod.format_coins(wages_total),
                economy_mod.format_coins(g["treasury"]),
            )
        else:
            # 柔和兜底：不扣成负值，切入节衣缩食模式，按余额折算发放
            avail = max(0, int(g["treasury"]))
            ratio = (avail / float(need_total)) if need_total > 0 else 0.0
            g["treasury"] = 0
            g["austerity"] = True
            for m in members:
                pay = int(round((int(wages_map.get(m, 0)) * days_due + per_member_share) * ratio))
                ma = world.actor(m)
                if ma is not None:
                    ma["coins"] = int(ma.get("coins", 0)) + pay
                    ma["mood"] = max(-100, int(ma.get("mood", 0)) - 2)
                for ld in (g.get("leaders") or []):
                    if hasattr(world, "_rel_update"):
                        world._rel_update(ld, m, affinity_delta=-1, trust_delta=-1, ripple=False)
            line = "第%d天【%s】公库吃紧（切入节衣缩食）：仅勉强支付 %.0f%% 开销与俸禄，成员略有微词" % (
                day, g["name"], ratio * 100.0)
            if world.player in (g.get("leaders") or []) or world.player in members:
                world.add_fact("%s公库见底，这几日不得不节衣缩食，伙食清淡了不少" % g["name"],
                               visible=0.5, kind="group")

        ledger = g.setdefault("recent_ledger", [])
        ledger.append(line)
        g["recent_ledger"] = ledger[-6:]
        if world.player in (g.get("leaders") or []) or world.player in members:
            reports.append(line)

    # 非团体普通 NPC 每日轻量回血，保证长期模拟下 NPC 仍能参与逛店消费
    for nm, a in (world.d.get("actors") or {}).items():
        if nm == world.player:
            continue
        if int(a.get("coins", 0)) < 300:
            tier, _, _ = economy_mod.actor_cost_tier(nm, a)
            if tier != "free":
                a["coins"] = int(a.get("coins", 0)) + 260

    return reports


def summary_lines(world, actor_name=None):
    """生成给 GM / View / 前端看的所属团体财政摘要。"""
    gid, g, role = group_of_actor(world, actor_name or world.player)
    if not g:
        return []
    role_cn = "领袖" if role == "leader" else "成员"
    aust = "｜节衣缩食中" if g.get("austerity") else ""
    lines = [
        "%s（%s｜公库 %s｜日生活成本 %s｜成员分成 %d%%%s）" % (
            g["name"], role_cn,
            economy_mod.format_coins(g.get("treasury", 0)),
            economy_mod.format_coins(total_daily_upkeep(g)),
            int(g.get("member_share_pct", 25)),
            aust,
        )
    ]
    if role == "member":
        w = int((g.get("wages") or {}).get(actor_name or world.player, 0))
        lines.append("你的日薪：%s（基本食宿由%s公库负担）" % (economy_mod.format_coins(w), g["name"]))
    else:
        m_bits = ["%s(日薪%s/生活费%s)" % (
            m, economy_mod.format_coins((g.get("wages") or {}).get(m, 0)),
            economy_mod.format_coins((g.get("upkeeps") or {}).get(m, 0)))
            for m in (g.get("members") or [])[:6]]
        if m_bits:
            lines.append("成员分配：" + "、".join(m_bits))
    return lines


def detail_lines(world, actor_name=None):
    """供 /group 展示的完整团体财政面板（含最近账本与可用指令提示）。"""
    gid, g, role = group_of_actor(world, actor_name or world.player)
    if not g:
        return ["你目前是自由身，不属于任何内置团体。"]
    lines = summary_lines(world, actor_name=actor_name)
    ledger = (g.get("recent_ledger") or [])[-3:]
    if ledger:
        lines.append("── 最近公库流水 ──")
        for ln in reversed(ledger):
            lines.append("  · " + ln)
    if role == "leader":
        lines.append("领袖指令：/group wage <成员> <日薪> | split <分成%> | bonus <成员> <赏金> | fund <金额> | draw <金额>")
    else:
        lines.append("成员指令：/group raise [增量]（向领袖申请加薪） | /group fund <金额>（自掏腰包注资公库）")
    return lines
