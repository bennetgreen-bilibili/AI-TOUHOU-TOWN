# -*- coding: utf-8 -*-
"""play/core/effects.py —— 统一效果总线（EffectBus）、区域/派系态势与社交涟漪引擎。

设计原则（P1）：
1. 所有数值、关系、区域态势、派系声望、Buff 变动统一经由 apply_effect / apply_effects 落库；
2. 保留 AI（GM）在区间内微调数值的自由度，规则层统一做步长限幅与边界校验；
3. 显著行为自动触发社交涟漪（挚友同向、宿敌反向）与派系声望联动；
4. 每个区域态势都有明确的“生产者”与“消费者”（灵力回复、物价折扣、氛围钩子），
   并兼容旧版 flags（神社香火 / 村中警戒 / 对玩家的评价）的双向同步。
"""

from core._shared import CLAMP

# ------------------------------------------------------------------ 8 大核心区域 / 派系定义
CORE_REGIONS = (
    "博丽神社",
    "人间之里",
    "红魔馆",
    "白玉楼",
    "永远亭",
    "守矢神社",
    "妖怪之山",
    "地底旧都",
    "幻想乡野外",
)

REGION_STAT_KEYS = ("alert", "prosperity", "anomaly", "festivity")
REGION_STAT_LABELS = {
    "alert": "警戒",
    "prosperity": "繁盛",
    "anomaly": "异变度",
    "festivity": "节庆氛围",
}

DEFAULT_REGIONS = {
    "博丽神社": {"alert": 10, "prosperity": 15, "anomaly": 10, "festivity": 15},
    "人间之里": {"alert": 20, "prosperity": 45, "anomaly": 10, "festivity": 25},
    "红魔馆":   {"alert": 25, "prosperity": 55, "anomaly": 15, "festivity": 20},
    "白玉楼":   {"alert": 10, "prosperity": 40, "anomaly": 10, "festivity": 25},
    "永远亭":   {"alert": 15, "prosperity": 45, "anomaly": 10, "festivity": 15},
    "守矢神社": {"alert": 15, "prosperity": 50, "anomaly": 15, "festivity": 25},
    "妖怪之山": {"alert": 30, "prosperity": 35, "anomaly": 15, "festivity": 15},
    "地底旧都": {"alert": 20, "prosperity": 45, "anomaly": 20, "festivity": 30},
    "幻想乡野外": {"alert": 15, "prosperity": 20, "anomaly": 15, "festivity": 10},
}

# 旧 flags 与新区域态势的双向映射（兼容旧事件/测试）
FLAG_TO_REGION = {
    "神社香火": ("博丽神社", "prosperity"),
    "村中警戒": ("人间之里", "alert"),
}

# GM 单回合步长限幅（保留 AI 微调自由度，防止小模型越界飘移）
GM_STEP_LIMITS = {
    "body": (-25, 45),
    "spirit": (-35, 45),
    "mood": (-15, 15),
    "drunk": (-20, 25),
    "satiety": (-20, 40),
    "coins": (-5000, 5000),
    "affinity": (-10, 10),
    "trust": (-10, 10),
    "region": (-15, 15),
    "faction": (-12, 12),
}

# 关系标签的默认中文名
REL_TAG_LABELS = {
    "favor": "欠你人情",
    "owed": "你欠人情",
    "feud": "不睦",
    "comrade": "共战之谊",
    "drinking_buddy": "酒友",
    "suspicion": "心存戒备",
    "mentor": "指点之谊",
    "confidant": "知心之交",
}


def region_of_place(place):
    """将幻想乡 44 处地点映射到 8 大核心区域/派系之一（或幻想乡野外）。"""
    p = str(place or "")
    if not p:
        return "幻想乡野外"
    if any(k in p for k in ("博丽", "神社后山")):
        return "博丽神社"
    if any(k in p for k in ("村落", "人间之里", "寺子屋", "铃奈庵", "鲵吞亭", "命莲寺", "神灵庙", "稗田", "香霖堂")):
        return "人间之里"
    if any(k in p for k in ("红魔馆", "雾之湖")):
        return "红魔馆"
    if any(k in p for k in ("白玉楼", "冥界", "彼岸", "三途川", "是非曲直")):
        return "白玉楼"
    if any(k in p for k in ("永远亭", "迷途竹林", "竹林", "月之都")):
        return "永远亭"
    if any(k in p for k in ("守矢", "风神之湖")):
        return "守矢神社"
    if any(k in p for k in ("妖怪之山", "玄武涧", "九天瀑布", "天界", "有顶天", "森林")):
        return "妖怪之山"
    if any(k in p for k in ("地灵殿", "旧都", "灼热地狱", "间歇泉", "地底")):
        return "地底旧都"
    return "幻想乡野外"


def faction_of_actor(world, name):
    """根据角色的 home/work/residence_text 推断其归属派系。"""
    a = world.actor(name) if hasattr(world, "actor") else (world.d.get("actors") or {}).get(name)
    if not a:
        return "幻想乡野外"
    for field in ("home", "work", "place", "residence_text"):
        val = a.get(field)
        if val:
            reg = region_of_place(val)
            if reg != "幻想乡野外":
                return reg
    return "幻想乡野外"


def ensure_world_systems(d):
    """确保世界字典拥有 P1 所需的 regions / factions / relations 结构。"""
    regs = d.setdefault("regions", {})
    for name, defaults in DEFAULT_REGIONS.items():
        if name not in regs or not isinstance(regs[name], dict):
            regs[name] = dict(defaults)
        else:
            for k, v in defaults.items():
                regs[name].setdefault(k, v)
    # 首次初始化时从旧 flags 同步已有值
    flags = d.get("flags") or {}
    for fk, (reg, stat) in FLAG_TO_REGION.items():
        if fk in flags:
            regs[reg][stat] = max(0, min(100, int(flags[fk])))

    factions = d.setdefault("factions", {})
    for name in CORE_REGIONS:
        if name != "幻想乡野外":
            factions.setdefault(name, 0)

    d.setdefault("relations", {})
    d.setdefault("market", {})
    d.setdefault("ventures", [])
    d.setdefault("groups", {})
    return d


def _clip_step(kind, delta, from_gm=False):
    dv = int(delta or 0)
    if from_gm and kind in GM_STEP_LIMITS:
        lo, hi = GM_STEP_LIMITS[kind]
        dv = max(lo, min(hi, dv))
    return dv


# ------------------------------------------------------------------ 区域态势消费者（真正影响玩法）
def region_stat(world, place_or_region, stat):
    ensure_world_systems(world.d)
    reg = place_or_region if place_or_region in world.d["regions"] else region_of_place(place_or_region)
    return int((world.d["regions"].get(reg) or {}).get(stat, 0))


def region_spirit_bonus(world, place):
    """区域繁盛/香火与异变度对灵力恢复的修正。"""
    prosp = region_stat(world, place, "prosperity")
    anom = region_stat(world, place, "anomaly")
    bonus = 0
    if prosp >= 60:
        bonus += 2
    elif prosp >= 35:
        bonus += 1
    if anom >= 60:
        bonus += 1  # 灵气躁动：灵力反而更容易涌动
    return bonus


def region_price_factor(world, place):
    """结合区域繁盛度与玩家派系声望，给出商品价格系数（轻量氛围向：偏向优惠而非惩罚）。"""
    ensure_world_systems(world.d)
    reg = region_of_place(place)
    standing = int((world.d.get("factions") or {}).get(reg, 0))
    prosp = region_stat(world, reg, "prosperity")
    factor = 1.0
    if standing >= 30:
        factor -= 0.20
    elif standing >= 12:
        factor -= 0.10
    if prosp >= 70:
        factor -= 0.10
    elif region_stat(world, reg, "alert") >= 75:
        factor += 0.10
    return max(0.65, min(1.15, round(factor, 2)))


def region_atmosphere_hints(world, place):
    """将当前所在区域的态势阈值翻译成给 GM 和玩家看的氛围钩子。"""
    ensure_world_systems(world.d)
    reg = region_of_place(place)
    st = world.d["regions"].get(reg) or {}
    hints = []
    if st.get("prosperity", 0) >= 65:
        hints.append("%s眼下香火/人气正旺，往来热闹、灵气也充盈" % reg)
    elif st.get("prosperity", 0) <= 15 and reg in ("博丽神社", "守矢神社"):
        hints.append("%s最近有些冷清，赛钱箱里空落落的" % reg)
    if st.get("alert", 0) >= 65:
        hints.append("%s风声偏紧，巡逻和戒备比平日严了些" % reg)
    if st.get("anomaly", 0) >= 55:
        hints.append("%s一带灵气隐隐躁动，像是有什么异变苗头" % reg)
    if st.get("festivity", 0) >= 60:
        hints.append("%s洋溢着热闹的节庆气氛，大家兴致都很高" % reg)
    standing = int((world.d.get("factions") or {}).get(reg, 0))
    if standing >= 30:
        hints.append("你在%s颇受熟人欢迎（买东西常能算便宜些）" % reg)
    elif standing <= -25:
        hints.append("你在%s名声不太好，旁人看你的眼神多了几分提防" % reg)
    return hints


# ------------------------------------------------------------------ 角色轻量 Buff 读写
def active_buffs(actor, now_minutes):
    """清理过期 Buff 并返回当前生效的 Buff 列表。"""
    if not actor:
        return []
    raw = actor.get("buffs") or []
    keep = [b for b in raw if b.get("until") is None or int(b.get("until", 0)) > int(now_minutes)]
    if len(keep) != len(raw):
        actor["buffs"] = keep
    return keep


def add_buff(actor, buff_id, label, until, effects=None):
    """添加或刷新角色身上的轻量氛围 Buff。"""
    if not actor or not buff_id:
        return None
    buffs = actor.setdefault("buffs", [])
    entry = {
        "id": str(buff_id),
        "label": str(label or buff_id)[:20],
        "until": int(until) if until is not None else None,
        "effects": dict(effects or {}),
    }
    for i, b in enumerate(buffs):
        if b.get("id") == entry["id"]:
            buffs[i] = entry
            return entry
    buffs.append(entry)
    return entry


def social_multiplier(actor, now_minutes, name=""):
    """计算当前角色从微醺/美食 Buff 获得的社交亲和倍率（轻量正向增益，按种族调整微醺区间）。"""
    from core import species as species_mod
    mul = 1.0
    drunk = int((actor or {}).get("drunk", 0))
    prof = species_mod.classify_species(name, actor)
    lo_d, hi_d = prof["drunk_sweet_spot"]
    if lo_d <= drunk <= hi_d:
        mul *= 1.25  # 微醺：更放得开、聊得来
    for b in active_buffs(actor, now_minutes):
        sm = float((b.get("effects") or {}).get("social_mul") or 1.0)
        mul *= sm
    return min(1.8, mul)


# ------------------------------------------------------------------ 社交与派系涟漪传播
def _propagate_social_ripple(world, actor_a, actor_b, aff_delta, trust_delta, source=""):
    """当玩家与某个 NPC 关系显著变动时，自动向其亲友、宿敌及所属派系传播次级涟漪。"""
    ripples = []
    if world.player not in (actor_a, actor_b):
        return ripples
    target = actor_b if actor_a == world.player else actor_a
    if not target or target == world.player:
        return ripples

    # 1. 派系声望联动（|aff| >= 4 或 |trust| >= 4）
    primary = aff_delta if abs(aff_delta) >= abs(trust_delta) else trust_delta
    if abs(primary) >= 4:
        fac = faction_of_actor(world, target)
        if fac != "幻想乡野外":
            f_dv = int(round(primary * 0.35))
            if f_dv == 0:
                f_dv = 1 if primary > 0 else -1
            factions = world.d.setdefault("factions", {})
            factions[fac] = max(-100, min(100, int(factions.get(fac, 0)) + f_dv))
            ripples.append({"kind": "faction", "faction": fac, "delta": f_dv,
                            "text": "%s声望 %+d" % (fac, f_dv)})

    # 2. 亲友与宿敌涟漪（|aff_delta| >= 5）
    if abs(aff_delta) >= 5:
        friends = []
        rivals = []
        for other in world.d.get("actors") or {}:
            if other in (world.player, target):
                continue
            rel_val = world._rel(target, other)
            if rel_val >= 25:
                friends.append((rel_val, other))
            elif rel_val <= -25:
                rivals.append((rel_val, other))
        friends.sort(reverse=True)
        rivals.sort()

        f_step = int(round(aff_delta * 0.25))
        if f_step == 0:
            f_step = 1 if aff_delta > 0 else -1
        for _, fn in friends[:2]:
            world._rel_update(world.player, fn, affinity_delta=f_step, ripple=False)
            ripples.append({"kind": "friend_ripple", "actor": fn, "delta": f_step,
                            "text": "经由%s传开，%s对你的印象 %+d" % (target, fn, f_step)})

        if aff_delta != 0 and rivals:
            r_step = -1 if aff_delta > 0 else 1
            _, rn = rivals[0]
            world._rel_update(world.player, rn, affinity_delta=r_step, ripple=False)
            ripples.append({"kind": "rival_ripple", "actor": rn, "delta": r_step,
                            "text": "%s听说你与%s走动，态度微变 %+d" % (rn, target, r_step)})

    return ripples


# ------------------------------------------------------------------ 统一效果执行器（EffectBus）
def apply_effect(world, effect, from_gm=False, source=""):
    """执行单条标准 Effect，返回 {"ok": bool, "error": str, "applied": dict, "ripples": list}。"""
    ensure_world_systems(world.d)
    if not isinstance(effect, dict):
        return {"ok": False, "error": "效果必须是对象", "applied": {}, "ripples": []}
    kind = effect.get("kind") or effect.get("op") or ""
    ripples = []

    if kind == "stat":
        stat = effect.get("stat")
        if stat not in CLAMP:
            return {"ok": False, "error": "未知属性：%s" % stat, "applied": {}, "ripples": []}
        who = world.actor(effect.get("actor") or world.player)
        if not who:
            return {"ok": False, "error": "没有「%s」这个人" % effect.get("actor"), "applied": {}, "ripples": []}
        dv = _clip_step(stat, effect.get("delta", 0), from_gm=from_gm)
        lo, hi = CLAMP[stat]
        old = int(who.get(stat, 0))
        new = max(lo, min(hi, old + dv))
        who[stat] = new
        return {"ok": True, "error": "", "applied": {"kind": "stat", "stat": stat, "old": old, "new": new, "delta": new - old}, "ripples": ripples}

    if kind == "rel":
        a_name = world._actor_name(effect.get("actor") or world.player)
        b_name = world._actor_name(effect.get("target") or "")
        if not b_name or not world.actor(a_name) or not world.actor(b_name):
            return {"ok": False, "error": "关系对象不存在", "applied": {}, "ripples": []}
        aff_dv = _clip_step("affinity", effect.get("affinity", effect.get("delta", 0)), from_gm=from_gm)
        trust_dv = _clip_step("trust", effect.get("trust", 0), from_gm=from_gm)
        # 玩家发起的正向亲密变动享微醺/美食 Buff 轻加成
        if aff_dv > 0 and world.player in (a_name, b_name) and effect.get("apply_buffs", True):
            me_a = world.actor(world.player) or {}
            mul = social_multiplier(me_a, world.minutes, name=world.player)
            if me_a.get("place") == me_a.get("home"):
                home_ups = set(world.d.get("home_upgrades") or [])
                if "bookshelf" in home_ups:
                    mul *= 1.1
                if "sake_cellar" in home_ups:
                    mul *= 1.2
                mul = min(1.8, mul)
            if mul > 1.0:
                aff_dv = max(aff_dv, int(round(aff_dv * mul)))
        res = world._rel_update(a_name, b_name, affinity_delta=aff_dv, trust_delta=trust_dv, ripple=False)
        if effect.get("ripple", True) and (aff_dv or trust_dv):
            ripples.extend(_propagate_social_ripple(world, a_name, b_name, aff_dv, trust_dv, source=source))
        return {"ok": True, "error": "", "applied": {"kind": "rel", "a": a_name, "b": b_name,
                                                     "affinity_delta": aff_dv, "trust_delta": trust_dv,
                                                     "state": res}, "ripples": ripples}

    if kind == "rel_tag":
        a_name = world._actor_name(effect.get("actor") or world.player)
        b_name = world._actor_name(effect.get("target") or "")
        tag_id = str(effect.get("tag") or "").strip()
        if not tag_id or not world.actor(a_name) or not world.actor(b_name):
            return {"ok": False, "error": "关系标签对象或标签名无效", "applied": {}, "ripples": []}
        remove = bool(effect.get("remove", False))
        if remove:
            world.remove_rel_tag(a_name, b_name, tag_id)
        else:
            label = str(effect.get("label") or REL_TAG_LABELS.get(tag_id, tag_id))[:16]
            days = effect.get("days")
            until = (world.minutes + int(days) * 1440) if days is not None else None
            world.add_rel_tag(a_name, b_name, tag_id, label=label, until=until)
        return {"ok": True, "error": "", "applied": {"kind": "rel_tag", "a": a_name, "b": b_name, "tag": tag_id, "remove": remove}, "ripples": ripples}

    if kind == "region":
        reg = effect.get("region") or region_of_place(effect.get("place") or world.here_place())
        stat = effect.get("stat")
        if reg not in world.d["regions"] or stat not in REGION_STAT_KEYS:
            return {"ok": False, "error": "未知区域或态势项：%s.%s" % (reg, stat), "applied": {}, "ripples": []}
        dv = _clip_step("region", effect.get("delta", 0), from_gm=from_gm)
        old = int(world.d["regions"][reg].get(stat, 0))
        new = max(0, min(100, old + dv))
        world.d["regions"][reg][stat] = new
        # 双向同步旧 flags
        for fk, (f_reg, f_stat) in FLAG_TO_REGION.items():
            if f_reg == reg and f_stat == stat and fk in (world.d.get("flags") or {}):
                world.d["flags"][fk] = new
        return {"ok": True, "error": "", "applied": {"kind": "region", "region": reg, "stat": stat, "old": old, "new": new, "delta": new - old}, "ripples": ripples}

    if kind == "faction":
        fac = effect.get("faction") or region_of_place(effect.get("place") or world.here_place())
        if fac == "幻想乡野外":
            return {"ok": True, "error": "", "applied": {"kind": "faction", "faction": fac, "delta": 0}, "ripples": []}
        dv = _clip_step("faction", effect.get("delta", 0), from_gm=from_gm)
        factions = world.d.setdefault("factions", {})
        old = int(factions.get(fac, 0))
        new = max(-100, min(100, old + dv))
        factions[fac] = new
        return {"ok": True, "error": "", "applied": {"kind": "faction", "faction": fac, "old": old, "new": new, "delta": new - old}, "ripples": ripples}

    if kind == "buff":
        who = world.actor(effect.get("actor") or world.player)
        if not who:
            return {"ok": False, "error": "Buff 目标角色不存在", "applied": {}, "ripples": []}
        mins = max(15, min(720, int(effect.get("minutes") or 120)))
        entry = add_buff(who, effect.get("id") or "flavor", effect.get("label") or "好心情",
                         world.minutes + mins, effect.get("effects"))
        return {"ok": True, "error": "", "applied": {"kind": "buff", "buff": entry}, "ripples": ripples}

    if kind == "flag":
        name = effect.get("name")
        if name not in (world.d.get("flags") or {}):
            return {"ok": False, "error": "没有「%s」这个变量" % name, "applied": {}, "ripples": []}
        dv = int(effect.get("delta", 0))
        old = int(world.d["flags"][name])
        new = max(-100, min(100, old + dv))
        world.d["flags"][name] = new
        # 双向同步到对应区域态势
        if name in FLAG_TO_REGION:
            reg, stat = FLAG_TO_REGION[name]
            world.d["regions"][reg][stat] = max(0, min(100, new))
        return {"ok": True, "error": "", "applied": {"kind": "flag", "name": name, "old": old, "new": new, "delta": new - old}, "ripples": ripples}

    return {"ok": False, "error": "未知效果类型：%s" % kind, "applied": {}, "ripples": []}


def apply_effects(world, effects, from_gm=False, source=""):
    """批量执行效果列表，汇总所有结果与涟漪。"""
    results = []
    all_ripples = []
    errors = []
    for eff in effects or []:
        r = apply_effect(world, eff, from_gm=from_gm, source=source)
        results.append(r)
        all_ripples.extend(r.get("ripples") or [])
        if not r["ok"]:
            errors.append(r["error"])
    return {"ok": not errors, "errors": errors, "results": results, "ripples": all_ripples}
