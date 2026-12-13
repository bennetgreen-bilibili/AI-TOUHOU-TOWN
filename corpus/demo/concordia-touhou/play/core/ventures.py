# -*- coding: utf-8 -*-
"""play/core/ventures.py —— 产业经营系统（原著本行 + 自由创业 + 升级造势 + 纯规则 NPC 客流）（E2/E3）。

设计原则：
- 双模式：支持激活角色原著本行，也支持在全图任意地点用「6 大骨架 + 自由命名与特色」创办原著没有的新产业；
- 柔和兜底：歇业时日维护费为 0；亏本/余额不足只扣至 0 并暂停扩展，绝不负资产或强制破产；
- 真实循环：每日结算时抽样当地/邻近活跃 NPC 真实扣钱光顾，并产出可读账本流水；
- 后期出口：支持 Lv1→Lv3 升级、雇佣熟人帮手、举办推广茶会/庙会、购置居所永久设施。
"""

from core import effects as effects_mod
from core import economy as economy_mod

# ------------------------------------------------------------------ 6 大通用产业骨架
ARCHETYPES = {
    "stall": {
        "label": "摊贩・餐饮",
        "startup": 1500,
        "daily_cost": 180,
        "base_rev": 560,
        "default_wage": 180,
        "tags": ("甜点", "点心", "美食", "酒", "茶"),
        "desc": "小吃、茶水或冰沙摊位，门槛低，受天气与节庆影响大",
    },
    "service": {
        "label": "跑腿・服务",
        "startup": 1800,
        "daily_cost": 120,
        "base_rev": 620,
        "default_wage": 200,
        "tags": ("御守", "雅物", "新奇"),
        "desc": "快递、护卫、占卜、祈祷或向导服务，吃声望与活跃态势",
    },
    "media": {
        "label": "报社・演艺",
        "startup": 3000,
        "daily_cost": 260,
        "base_rev": 880,
        "default_wage": 260,
        "tags": ("书", "新奇", "酒"),
        "desc": "新闻取材、戏班演艺或情报屋，世界事件与异变越热闹越赚",
    },
    "trade": {
        "label": "行商・当铺",
        "startup": 3000,
        "daily_cost": 300,
        "base_rev": 960,
        "default_wage": 280,
        "tags": ("外界", "新奇", "雅物", "机械"),
        "desc": "外界杂货、奇物代购与旧物寄售，吃熟客信任与繁盛度",
    },
    "workshop": {
        "label": "工坊・炼金",
        "startup": 4500,
        "daily_cost": 420,
        "base_rev": 1350,
        "default_wage": 360,
        "tags": ("机械", "药", "外界", "书"),
        "desc": "魔导具、制药、河童机械或手作工坊，高单价、吃口碑积累",
    },
    "club": {
        "label": "茶馆・会所",
        "startup": 10000,
        "daily_cost": 800,
        "base_rev": 2500,
        "default_wage": 450,
        "tags": ("红茶", "茶", "洋点心", "酒", "书"),
        "desc": "正式茶馆、民宿、租书屋或贵族沙龙，稳定高日结与人脉滚雪球",
    },
}

# 产业升级配置
LEVEL_CONFIG = {
    1: {"title": "起步摊位", "upgrade_cost": 0, "rev_mul": 1.0, "max_staff": 1},
    2: {"title": "正式铺面", "upgrade_cost": 15000, "rev_mul": 1.65, "max_staff": 2},
    3: {"title": "幻想乡招牌", "upgrade_cost": 60000, "rev_mul": 2.5, "max_staff": 3},
}

# ------------------------------------------------------------------ 原著本行模板（核心角色自有据点可零/低启动）
NATIVE_VENTURES = {
    "博丽灵梦": {
        "name": "博丽神社香火与御守",
        "archetype": "service",
        "place": "博丽神社",
        "startup": 0,
        "pitch": "整理参道、祈福驱邪、售卖手绘博丽御守与粗茶",
    },
    "雾雨魔理沙": {
        "name": "雾雨魔法店",
        "archetype": "workshop",
        "place": "魔法森林",
        "startup": 500,
        "pitch": "接异变退治与寻物委托，兼卖自制魔药与奇特魔导具",
    },
    "森近霖之助": {
        "name": "香霖堂",
        "archetype": "trade",
        "place": "香霖堂",
        "startup": 0,
        "pitch": "鉴定、收购并转售流落幻想乡的外界道具与古董",
    },
    "本居小铃": {
        "name": "铃奈庵",
        "archetype": "club",
        "place": "铃奈庵",
        "startup": 0,
        "pitch": "租借村中藏书、誊抄游记与鉴定罕见妖魔书",
    },
    "八意永琳": {
        "name": "永远亭药铺",
        "archetype": "workshop",
        "place": "永远亭",
        "startup": 0,
        "pitch": "配制秘传灵药、草药糖与竹林诊治",
    },
    "铃仙·优昙华院·因幡": {
        "name": "永远亭上门卖药",
        "archetype": "service",
        "place": "人类村落",
        "startup": 200,
        "pitch": "背着药箱走街串巷兜售永远亭特制药剂",
    },
    "河城荷取": {
        "name": "河童巧匠工坊",
        "archetype": "workshop",
        "place": "妖怪之山",
        "startup": 600,
        "pitch": "修理外界机械、打造光学道具与定制河童机关",
    },
    "米斯蒂娅·萝蕾拉": {
        "name": "夜雀屋台",
        "archetype": "stall",
        "place": "人类村落",
        "startup": 300,
        "pitch": "夜幕下架起炭火烤八目鳗，佐以歌声招徕往来食客",
    },
    "射命丸文": {
        "name": "文文。新闻社",
        "archetype": "media",
        "place": "妖怪之山",
        "startup": 400,
        "pitch": "四处取材刊印号外，靠独家八卦与商家广告营生",
    },
    "蕾米莉亚·斯卡蕾特": {
        "name": "红魔馆沙龙外烩",
        "archetype": "club",
        "place": "红魔馆",
        "startup": 0,
        "pitch": "举办红茶鉴赏会与高雅洋点心外烩，引领幻想乡风尚",
    },
    "十六夜咲夜": {
        "name": "红魔馆茶点工坊",
        "archetype": "club",
        "place": "红魔馆",
        "startup": 0,
        "pitch": "统筹红魔馆红茶、戚风蛋糕与礼仪外烩事务",
    },
    "东风谷早苗": {
        "name": "守矢信仰推广社",
        "archetype": "service",
        "place": "守矢神社",
        "startup": 0,
        "pitch": "派发风神护符、举办山顶祈福与收集人间之里信仰",
    },
    "奥野田美宵": {
        "name": "鲵吞亭酒馆",
        "archetype": "club",
        "place": "人类村落",
        "startup": 0,
        "pitch": "端出地道清酒与下酒小菜，招呼村里夜归的熟客",
    },
}

# 居所永久设施（后期大额个人消费出口）
HOME_UPGRADES = {
    "fine_teaset": {
        "id": "fine_teaset",
        "label": "上等红茶具",
        "price": 5000,
        "desc": "在家歇脚泡茶时额外恢复灵力与心情",
        "buff": {"id": "home_tea", "label": "雅致茶室", "effects": {"spirit_regen": 1}},
    },
    "bookshelf": {
        "id": "bookshelf",
        "label": "私家藏书架",
        "price": 12000,
        "desc": "收藏各地游记与魔导书，每日心境更平和",
        "buff": {"id": "home_study", "label": "书香静气", "effects": {"social_mul": 1.1}},
    },
    "sake_cellar": {
        "id": "sake_cellar",
        "label": "地窖陈酿酒桶",
        "price": 25000,
        "desc": "常备佳酿待客，访客与聚会氛围大幅升温",
        "buff": {"id": "home_cellar", "label": "陈酿待客", "effects": {"social_mul": 1.2}},
    },
}

# 大势力领袖名单（不能被玩家随便雇来当小伙计）
MAJOR_LEADERS = {
    "蕾米莉亚·斯卡蕾特", "八意永琳", "蓬莱山辉夜", "西行寺幽幽子",
    "八云紫", "八坂神奈子", "洩矢诹访子", "圣白莲", "丰聪耳神子", "古明地觉",
}

# 非消费型/特殊生物过滤名单（避免出现大鲶鱼掏钱买单等 OOC）
NON_CUSTOMER_ACTORS = {
    "大鲶鱼", "非想天则", "玄爷", "神玉", "菊理", "毛玉",
}

# 经营策略档位（每日可切换，形成真实决策取舍）
STRATEGIES = {
    "budget": {"label": "薄利拉口碑", "rev_mul": 0.85, "rep_bonus": 3, "desc": "定价亲民，营收略降但口碑涨得快"},
    "standard": {"label": "常规稳健", "rev_mul": 1.00, "rep_bonus": 1, "desc": "平稳经营，兼顾营收与口碑"},
    "premium": {"label": "精品限售", "rev_mul": 1.22, "rep_bonus": 0, "desc": "主打高价精品（需口碑≥25或备有原料）"},
}

# 餐厅/茶馆招牌菜谱库（米斯蒂娅夜雀屋台式备料迎客）
SIGNATURE_MENUS = {
    "grilled_lamprey": {
        "id": "grilled_lamprey", "label": "炭烤八目鳗", "archetypes": ("stall", "club"),
        "req_tags": {"鲜鱼", "水产"}, "serve_tags": {"美食", "热食", "酒", "主食"},
        "rev_mul": 1.32, "rep_bonus": 2, "desc": "夜雀屋台头牌，炭火炙烤鲜嫩滋香，酒客最爱",
    },
    "sakura_parfait": {
        "id": "sakura_parfait", "label": "樱果甜莓茶点", "archetypes": ("stall", "club"),
        "req_tags": {"水果", "甜点", "樱"}, "serve_tags": {"甜点", "点心", "樱", "洋点心"},
        "rev_mul": 1.28, "rep_bonus": 2, "desc": "鲜果配樱叶清香，深受幽幽子与红魔馆偏爱",
    },
    "mushroom_pot": {
        "id": "mushroom_pot", "label": "魔法林幻蕈锅", "archetypes": ("stall", "club"),
        "req_tags": {"美食", "农产", "新奇"}, "serve_tags": {"美食", "热食", "新奇", "主食"},
        "rev_mul": 1.30, "rep_bonus": 2, "desc": "微光菌菇慢炖浓汤，魔理沙与山林来客赞不绝口",
    },
    "royal_tea_set": {
        "id": "royal_tea_set", "label": "特选红茶下午茶", "archetypes": ("club", "stall"),
        "req_tags": {"茶", "红茶", "水果"}, "serve_tags": {"红茶", "茶", "雅物", "洋点心"},
        "rev_mul": 1.34, "rep_bonus": 2, "desc": "香气醇厚的头泡红茶佐司康，名流沙龙标配",
    },
    "oni_sake_platter": {
        "id": "oni_sake_platter", "label": "烈酒炭烤拼盘", "archetypes": ("stall", "club"),
        "req_tags": {"酒", "饮品", "鲜鱼"}, "serve_tags": {"酒", "饮品", "美食", "热食"},
        "rev_mul": 1.36, "rep_bonus": 2, "desc": "烈酒配炭烤鱼鲜，萃香与勇仪一闻就走不动道",
    },
    "soba_set": {
        "id": "soba_set", "label": "山麓手打荞麦面", "archetypes": ("stall", "club"),
        "req_tags": {"农产", "主食"}, "serve_tags": {"主食", "热食", "点心"},
        "rev_mul": 1.24, "rep_bonus": 2, "desc": "清汤荞麦配应季小菜，雨雪天格外暖胃",
    },
    "master_craft": {
        "id": "master_craft", "label": "精工魔导/灵药定制", "archetypes": ("workshop",),
        "req_tags": {"矿石", "药", "药草", "机械"}, "serve_tags": {"机械", "药", "外界", "新奇"},
        "rev_mul": 1.35, "rep_bonus": 2, "desc": "投入矿石或草药精制高单价定制器物与灵药",
    },
    "rare_consign": {
        "id": "rare_consign", "label": "稀缺风物专柜", "archetypes": ("trade",),
        "req_tags": {"外界", "新奇", "矿石", "雅物"}, "serve_tags": {"外界", "新奇", "雅物", "机械"},
        "rev_mul": 1.30, "rep_bonus": 2, "desc": "收储各地稀罕物顺应行情高价出货",
    },
    "scoop_special": {
        "id": "scoop_special", "label": "幻想乡头条特刊", "archetypes": ("media",),
        "req_tags": {"书", "新奇", "茶"}, "serve_tags": {"书", "新奇", "酒"},
        "rev_mul": 1.30, "rep_bonus": 2, "desc": "结合时下风波与节庆刊印热门号外",
    },
    "blessing_errand": {
        "id": "blessing_errand", "label": "特约祈福与急件", "archetypes": ("service",),
        "req_tags": {"御守", "茶", "药草"}, "serve_tags": {"御守", "雅物", "新奇"},
        "rev_mul": 1.26, "rep_bonus": 2, "desc": "承接熟人加急委托与定制祈福御守",
    },
}


def _is_valid_customer(name, actor_data):
    if not name or name in NON_CUSTOMER_ACTORS:
        return False
    a = actor_data or {}
    if int(a.get("coins", 0)) < 100:
        return False
    return True


def _default_menu_for(archetype, owner=""):
    if owner == "米斯蒂娅·萝蕾拉":
        return "grilled_lamprey"
    if owner in ("蕾米莉亚·斯卡蕾特", "十六夜咲夜"):
        return "royal_tea_set"
    return {
        "stall": "grilled_lamprey",
        "club": "royal_tea_set",
        "workshop": "master_craft",
        "trade": "rare_consign",
        "media": "scoop_special",
        "service": "blessing_errand",
    }.get(archetype, "soba_set")


def _place_foot_traffic(place):
    """不同地点的天然客流系数（全图皆可创业，但荒野/偏僻处天然偏冷清）。"""
    p = str(place or "")
    if any(k in p for k in ("人类村落", "人间之里", "铃奈庵", "香霖堂", "寺子屋", "鲵吞亭", "地底", "旧都")):
        return 1.25
    if any(k in p for k in ("博丽神社", "守矢神社", "红魔馆", "妖怪之山", "命莲寺", "永远亭")):
        return 1.05
    if any(k in p for k in ("雾之湖", "白玉楼", "魔法森林", "竹林")):
        return 0.85
    return 0.72  # 月之都/天界/偏僻秘境：小众但照样允许开脑洞产业


def native_venture_spec(world, actor_name=None):
    """返回指定角色的原著本行方案（核心角色走手写模板，130+ 其他角色按居所/身份自动兜底）。"""
    name = actor_name or world.player
    if name in NATIVE_VENTURES:
        return dict(NATIVE_VENTURES[name])
    a = world.actor(name) or {}
    home = a.get("home") or world.here_place()
    ident = " ".join(str(a.get(k) or "") for k in ("identity", "role", "race"))
    if any(k in ident for k in ("魔法", "药", "工匠", "河童")):
        arch, suffix, pitch = "workshop", "工坊", "发挥专长接单制作小件器物与药剂"
    elif any(k in ident for k in ("天狗", "记者", "乐", "骚灵", "歌手")):
        arch, suffix, pitch = "media", "艺社", "整理见闻、演出或撰写传单换取打赏"
    elif any(k in ident for k in ("商", "店", "馆")):
        arch, suffix, pitch = "trade", "杂货铺", "倒腾各地稀奇小物与日用杂货"
    elif any(k in ident for k in ("妖精", "兽", "兔")):
        arch, suffix, pitch = "stall", "林间小摊", "摆出采摘的野果、清茶与应季零嘴"
    else:
        arch, suffix, pitch = "service", "杂务屋", "替附近熟人跑腿、带路或处理零碎委托"
    tier, _, _ = economy_mod.actor_cost_tier(name, a)
    startup = 250 if tier == "free" else 800
    return {
        "name": "%s的%s" % (name, suffix),
        "archetype": arch,
        "place": home,
        "startup": startup,
        "pitch": pitch,
    }


def list_ventures(world, owner=None):
    """列出玩家（或指定角色）拥有的产业列表。"""
    who = owner or world.player
    vs = world.d.setdefault("ventures", [])
    return [v for v in vs if v.get("owner") == who]


def find_venture(world, query="", owner=None):
    vs = list_ventures(world, owner=owner)
    if not vs:
        return None
    q = str(query or "").strip()
    if not q:
        return vs[0]
    for v in vs:
        if q == v.get("id") or q == v.get("name") or q in str(v.get("name") or ""):
            return v
    return None


def _create_venture(world, name, archetype, place, pitch, startup_cost, is_native=False, group_id=None):
    owner = world.player
    existing = list_ventures(world, owner=owner)
    if len(existing) >= 2:
        return False, "你最多同时照看 2 家产业（1 主业 + 1 副业），先歇业或专注现有生意吧。", {}
    if archetype not in ARCHETYPES:
        return False, "未知产业类型「%s」，可选：%s" % (archetype, " / ".join(ARCHETYPES.keys())), {}

    me = world.actor(owner)
    if not me:
        return False, "玩家不在世界里。", {}
    cost = max(0, int(startup_cost))
    if int(me.get("coins", 0)) < cost:
        return False, "启动「%s」需要 %s，你身上只有 %s。" % (
            name, economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0))), {}

    if cost > 0:
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="venture")

    reg = effects_mod.region_of_place(place)
    arch_spec = ARCHETYPES[archetype]
    vid = "v_%d_%d" % (int(getattr(world, "day", 1) or 1), len(world.d.get("ventures") or []) + 1)
    v = {
        "id": vid,
        "owner": owner,
        "name": str(name)[:24],
        "archetype": archetype,
        "place": place,
        "region": reg,
        "pitch": str(pitch or arch_spec["desc"])[:80],
        "is_native": bool(is_native),
        "level": 1,
        "status": "open",
        "reputation": 10 if is_native else 5,
        "staff": [],
        "daily_cost": int(arch_spec["daily_cost"]),
        "total_earned": 0,
        "last_settled_day": int(getattr(world, "day", 1) or 1),
        "ad_until_day": 0,
        "group_id": group_id or "",
        "strategy": "standard",
        "signature_menu": _default_menu_for(archetype, owner),
        "pantry": [],
        "recent_ledger": [],
    }
    world.d.setdefault("ventures", []).append(v)
    effects_mod.apply_effect(world, {"kind": "region", "region": reg, "stat": "prosperity", "delta": 2}, source="venture")
    world.add_fact("%s在%s开张了「%s」（%s：%s）" % (
        owner, place, v["name"], arch_spec["label"], v["pitch"]), visible=0.65, kind="venture")
    return True, "「%s」在 %s 正式开张！（类型：%s，启动花费 %s）" % (
        v["name"], place, arch_spec["label"], economy_mod.format_coins(cost)), v


def open_native_venture(world, group_id=None):
    """一键激活当前角色的原著本行。"""
    spec = native_venture_spec(world, world.player)
    for v in list_ventures(world):
        if v.get("name") == spec["name"]:
            return False, "你已经开着「%s」了。" % spec["name"], v
    return _create_venture(
        world,
        name=spec["name"],
        archetype=spec["archetype"],
        place=spec["place"],
        pitch=spec["pitch"],
        startup_cost=spec["startup"],
        is_native=True,
        group_id=group_id,
    )


def open_custom_venture(world, name, archetype, place=None, pitch=""):
    """自由创业：在任意地点创办原著里没有的新产业。"""
    if not str(name or "").strip():
        return False, "请给新产业起个名字，例如：/biz open 幻想乡速递 service 用扫帚跨区送急件", {}
    arch = str(archetype or "").strip().lower()
    if arch not in ARCHETYPES:
        return False, "未知产业类型「%s」，可选：%s" % (arch, " / ".join(ARCHETYPES.keys())), {}
    loc = place or world.here_place()
    startup = int(ARCHETYPES[arch]["startup"])
    return _create_venture(world, name=name.strip(), archetype=arch, place=loc, pitch=pitch,
                           startup_cost=startup, is_native=False)


def toggle_venture(world, query=""):
    """切换产业开业 / 歇业（歇业时日维护费归 0，随时可零压躺平）。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业。可用 /biz native 启用本行，或 /biz open 自由创业。"
    if v.get("status") == "open":
        v["status"] = "paused"
        world.add_fact("%s暂时挂出了「%s」的歇业木牌" % (world.player, v["name"]), visible=0.35, kind="venture")
        return True, "「%s」已歇业（歇业期间不产生任何维护开销）。" % v["name"]
    v["status"] = "open"
    v["last_settled_day"] = int(getattr(world, "day", 1) or 1)
    world.add_fact("%s重新打开了「%s」的店门" % (world.player, v["name"]), visible=0.35, kind="venture")
    return True, "「%s」已恢复营业！" % v["name"]


def upgrade_venture(world, query=""):
    """产业升级：Lv1 → Lv2（15,000文）→ Lv3（60,000文）。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有可升级的产业。"
    cur = int(v.get("level", 1))
    if cur >= 3:
        return False, "「%s」已是最高级（Lv3 幻想乡招牌）。" % v["name"]
    nxt = cur + 1
    cost = int(LEVEL_CONFIG[nxt]["upgrade_cost"])
    me = world.actor(world.player) or {}
    paid_by_group = False
    gid = v.get("group_id") or ""
    if gid:
        try:
            from core import groups as _grp
            _, _, role = _grp.group_of_actor(world, world.player)
            if role == "leader":
                ok_g, used_g = _grp.pay_from_group_treasury(world, gid, cost)
                if ok_g and used_g:
                    paid_by_group = True
        except Exception:
            pass
    if not paid_by_group:
        if int(me.get("coins", 0)) < cost:
            return False, "升级「%s」到 Lv%d 需要 %s，你身上只有 %s。" % (
                v["name"], nxt, economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="venture_upgrade")
    v["level"] = nxt
    v["reputation"] = min(100, int(v.get("reputation", 0)) + 15)
    effects_mod.apply_effect(world, {"kind": "region", "region": v["region"], "stat": "prosperity", "delta": 5}, source="venture_upgrade")
    pay_src = "从公库拨款" if paid_by_group else "花费"
    world.add_fact("%s%s %s 把「%s」扩建为 %s！" % (
        world.player, pay_src, economy_mod.format_coins(cost), v["name"], LEVEL_CONFIG[nxt]["title"]),
        visible=0.75, kind="venture")
    return True, "%s %s，「%s」晋升为 Lv%d【%s】（帮手上限 %d 人，口碑 +15）！" % (
        pay_src, economy_mod.format_coins(cost), v["name"], nxt, LEVEL_CONFIG[nxt]["title"], LEVEL_CONFIG[nxt]["max_staff"])


def hire_staff(world, target_name, query="", wage=None):
    """雇佣熟人/帮手看店（信赖≥15 或 亲密≥25，非大势力领袖）。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业，无法雇佣帮手。"
    name = world._actor_name(target_name) if hasattr(world, "_actor_name") else target_name
    if not name or not world.actor(name) or name == world.player:
        return False, "没有找到可雇佣的对象「%s」。" % target_name
    if name in MAJOR_LEADERS:
        return False, "%s是一方势力领袖，不会来给你当伙计。" % name
    staff = v.setdefault("staff", [])
    if any(s.get("name") == name for s in staff):
        return False, "%s已经在「%s」帮忙了。" % (name, v["name"])
    max_staff = int(LEVEL_CONFIG.get(int(v.get("level", 1)), LEVEL_CONFIG[1])["max_staff"])
    if len(staff) >= max_staff:
        return False, "「%s」当前最多雇佣 %d 名帮手（升级铺面可扩容）。" % (v["name"], max_staff)
    tr = world.trust(world.player, name) if hasattr(world, "trust") else 0
    aff = world._rel(world.player, name) if hasattr(world, "_rel") else 0
    # 团体领袖调派自家团体成员时免除好感/信赖门槛
    is_own_member = False
    try:
        from core import groups as _grp
        gid, grp, role = _grp.group_of_actor(world, world.player)
        if role == "leader" and grp and name in (grp.get("members") or []):
            is_own_member = True
    except Exception:
        pass
    if not is_own_member and tr < 15 and aff < 25:
        return False, "和%s还不够熟（需信赖≥15 或 亲密≥25，当前信赖%+d/亲密%+d）。" % (name, tr, aff)

    arch = ARCHETYPES.get(v.get("archetype")) or ARCHETYPES["stall"]
    default_w = int(arch.get("default_wage", 240))
    # 团体领袖调派自家团体成员到团体产业时走职务分派，免重复发双薪
    is_duty = bool(is_own_member and v.get("group_id"))
    daily_wage = 0 if is_duty else max(100, int(wage if wage is not None else default_w))
    staff.append({"name": name, "wage": daily_wage, "duty": is_duty})
    effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": name, "affinity": 3, "trust": 3}, source="hire")
    if is_duty:
        world.add_fact("%s分派自家成员%s兼顾「%s」的日常打理" % (world.player, name, v["name"]), visible=0.45, kind="venture")
        return True, "已按团体职务分派%s照看「%s」（已领团体俸禄，不重复扣店面日薪）！" % (name, v["name"])
    world.add_fact("%s请来%s到「%s」帮忙（日薪 %s）" % (
        world.player, name, v["name"], economy_mod.format_coins(daily_wage)), visible=0.5, kind="venture")
    return True, "成功雇佣%s到「%s」帮忙（日薪 %s）！不仅离店时能稳健照看，同在店内还能叠加接待倍率。" % (
        name, v["name"], economy_mod.format_coins(daily_wage))


def fire_staff(world, target_name, query=""):
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业。"
    name = world._actor_name(target_name) if hasattr(world, "_actor_name") else target_name
    staff = v.get("staff") or []
    keep = [s for s in staff if s.get("name") != name]
    if len(keep) == len(staff):
        return False, "%s并不在「%s」任职。" % (target_name, v["name"])
    v["staff"] = keep
    return True, "已结清工钱，辞退了在「%s」帮忙的%s。" % (v["name"], name)


def host_promo_event(world, query="", budget=None):
    """出资举办茶会/试吃会/庙会推广，按铺面等级分档预算，拉升客流、节庆与好感。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业，无法举办推广活动。"
    lv = int(v.get("level", 1))
    default_budget = {1: 1000, 2: 2500, 3: 5000}.get(lv, 1000)
    cost = max(800, int(budget if budget is not None else default_budget))
    me = world.actor(world.player) or {}
    paid_by_group = False
    gid = v.get("group_id") or ""
    if gid:
        try:
            from core import groups as _grp
            _, _, role = _grp.group_of_actor(world, world.player)
            if role == "leader":
                ok_g, used_g = _grp.pay_from_group_treasury(world, gid, cost)
                if ok_g and used_g:
                    paid_by_group = True
        except Exception:
            pass
    if not paid_by_group:
        if int(me.get("coins", 0)) < cost:
            return False, "举办推广茶会需 %s，你身上只有 %s。" % (
                economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="venture_event")
    effects_mod.apply_effect(world, {"kind": "region", "region": v["region"], "stat": "festivity", "delta": 12}, source="venture_event")
    effects_mod.apply_effect(world, {"kind": "region", "region": v["region"], "stat": "prosperity", "delta": 6}, source="venture_event")
    v["reputation"] = min(100, int(v.get("reputation", 0)) + 8)
    v["ad_until_day"] = max(int(v.get("ad_until_day", 0)), int(getattr(world, "day", 1) or 1) + 3)

    # 在场熟人集体加好感
    guests = [n for n in world.actors_at(v["place"]) if n != world.player][:6]
    for n in guests:
        effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": n, "affinity": 3, "trust": 1},
                                 source="venture_event")
    guest_txt = ("（%s等 %d 位熟客捧场）" % ("、".join(guests[:3]), len(guests))) if guests else ""
    world.add_fact("%s出资 %s 为「%s」举办了热闹的茶点推广会，周边气氛一时火热！" % (
        world.player, economy_mod.format_coins(cost), v["name"]), visible=0.8, kind="venture")
    return True, "花费 %s 举办推广会%s！「%s」口碑 +8（未来 3 天客流 +40%%），%s节庆 +12、繁盛 +6。" % (
        economy_mod.format_coins(cost), guest_txt, v["name"], v["region"])


def set_venture_strategy(world, strategy, query=""):
    """切换产业每日经营策略：budget(薄利拉口碑) / standard(常规) / premium(精品限售)。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业。"
    alias = {"薄利": "budget", "口碑": "budget", "常规": "standard", "精品": "premium", "高价": "premium"}
    key = alias.get(str(strategy or "").strip(), str(strategy or "").strip().lower())
    if key not in STRATEGIES:
        opts = " / ".join("%s(%s)" % (k, s["label"]) for k, s in STRATEGIES.items())
        return False, "未知经营策略，可选：%s" % opts
    if key == "premium" and int(v.get("reputation", 0)) < 25 and not (v.get("pantry") or []):
        return False, "「%s」口碑不足 25 且原料库为空，暂撑不起「精品限售」（先备料 /biz stock 或攒口碑吧）。" % v["name"]
    v["strategy"] = key
    sp = STRATEGIES[key]
    return True, "已将「%s」的经营策略切换为【%s】（%s）。" % (v["name"], sp["label"], sp["desc"])


def set_venture_menu(world, menu_query, query=""):
    """设定今日招牌菜谱/主打业务（如炭烤八目鳗、樱果甜莓茶点、精工魔导定制等）。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业。"
    arch = v.get("archetype") or "stall"
    q = str(menu_query or "").strip().lower()
    avail = [m for m in SIGNATURE_MENUS.values() if arch in m["archetypes"]]
    pick = None
    for m in avail:
        if q == m["id"] or q in m["label"].lower():
            pick = m
            break
    if not pick:
        names = "、".join("%s(%s)" % (m["label"], m["id"]) for m in avail)
        return False, "该业态可选招牌：%s" % names
    v["signature_menu"] = pick["id"]
    return True, "已将「%s」的今日招牌定为【%s】（需备料标签：%s；%s）。" % (
        v["name"], pick["label"], "/".join(sorted(pick["req_tags"])), pick["desc"])


def stock_venture(world, item_query, query=""):
    """将背包里的农产/鲜果/鲜鱼/矿石或特产投入店铺原料库（备料后迎客与日结大幅增收）。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业可以备料。"
    q = str(item_query or "").strip()
    if not q:
        return False, "请指明要投入原料库的物品名，例如：/biz stock 八目鳗"
    me = world.actor(world.player) or {}
    items = me.get("items") or []
    idx = -1
    for i, it in enumerate(items):
        lbl = str(it.get("label") or "")
        if q == lbl or q in lbl:
            idx = i
            break
    if idx < 0:
        return False, "你背包里没有「%s」。" % q
    pantry = v.setdefault("pantry", [])
    if len(pantry) >= 12:
        return False, "「%s」的原料库已满（上限 12 份），先开店消耗一些吧。" % v["name"]
    it = items.pop(idx)
    base_p, _, tags = economy_mod._infer_item_meta(it)
    st = it.get("state") or {}
    entry = {
        "label": it.get("label"),
        "kind": it.get("kind") or "misc",
        "tags": list(tags),
        "quality": int(st.get("quality", 1)),
        "base_price": int(base_p),
    }
    pantry.append(entry)
    return True, "已将「%s」存入「%s」原料库（当前库存 %d/12；迎客与日结时将自动选用做招牌菜/原料）。" % (
        entry["label"], v["name"], len(pantry))


def _consume_matching_pantry(v, req_tags):
    pantry = v.get("pantry") or []
    if not pantry:
        return None
    req = set(req_tags or ())
    for i, item in enumerate(pantry):
        if not req or (set(item.get("tags") or ()) & req):
            return pantry.pop(i)
    return pantry.pop(0)


def tend_venture(world, query=""):
    """亲自照看/掌勺迎客（每日每店 1 次，耗时 60 分钟）：消耗备料端出招牌菜/精工品，匹配熟客口味赚小费与口碑。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业可照看。可用 /biz native 启用本行，或 /biz open 自由创业。"
    if v.get("status") != "open":
        return False, "「%s」目前正在歇业中，先用 /biz toggle 恢复营业再照看吧。" % v["name"]
    if world.here_place() != v.get("place"):
        return False, "「%s」开在 %s，你现在在 %s，得先回店里才能亲自照看。" % (
            v["name"], v.get("place"), world.here_place())
    today = int(getattr(world, "day", 1) or 1)
    if int(v.get("tended_day", 0)) == today:
        return False, "今天你已经亲自打理过「%s」了，明天再来或出去逛逛吧。" % v["name"]

    if hasattr(world, "advance"):
        world.advance(60)
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -6}, source="venture_tend")
    v["tended_day"] = today

    arch_key = v.get("archetype") or "stall"
    arch = ARCHETYPES.get(arch_key) or ARCHETYPES["stall"]
    menu_id = v.get("signature_menu") or _default_menu_for(arch_key, v.get("owner") or world.player)
    menu = SIGNATURE_MENUS.get(menu_id)
    used_stock = _consume_matching_pantry(v, menu["req_tags"] if menu else arch.get("tags"))
    matched_menu = bool(used_stock and menu and (set(used_stock.get("tags") or ()) & menu["req_tags"]))
    serve_tags = set(menu["serve_tags"]) if (menu and matched_menu) else set(arch.get("tags") or ())
    if used_stock:
        serve_tags |= set(used_stock.get("tags") or ())

    rep_gain = 2 + (menu["rep_bonus"] if matched_menu else (1 if used_stock else 0))
    v["reputation"] = min(100, int(v.get("reputation", 0)) + rep_gain)
    lv = int(v.get("level", 1))

    # 挑 1~2 位本地或口味契合的熟客来捧场（过滤大鲶鱼等非消费型生物）
    cands = []
    for nm, a in (world.d.get("actors") or {}).items():
        if nm == world.player or not _is_valid_customer(nm, a):
            continue
        pref_hit = bool(serve_tags & set(economy_mod.ACTOR_GIFT_PREFS.get(nm) or ()))
        same_p = a.get("place") == v.get("place")
        same_r = effects_mod.region_of_place(a.get("place")) == v.get("region")
        if same_p or same_r or pref_hit:
            score = (30 if same_p else (15 if same_r else 0)) + (30 if pref_hit else 0) + (world._rel(world.player, nm) if hasattr(world, "_rel") else 0)
            cands.append((score, nm, a, pref_hit))
    cands.sort(key=lambda x: x[0], reverse=True)
    guest_parts = []
    n_guests = 2 if (arch_key in ("stall", "club") and used_stock) else 1
    if cands:
        pool = cands[:8]
        world.rnd.shuffle(pool)
        for _, gname, ga, pref_hit in pool[:n_guests]:
            q_mul = 1.25 if (used_stock and int(used_stock.get("quality", 1)) >= 2) else 1.0
            m_mul = (menu["rev_mul"] if matched_menu else (1.15 if used_stock else 1.0))
            base_tip = (140 + lv * 80) * (1.28 if pref_hit else 1.0) * m_mul * q_mul
            tip = min(int(ga.get("coins", 0)) // 3, int(round(base_tip)))
            tip = max(80, tip)
            ga["coins"] = max(0, int(ga.get("coins", 0)) - tip)
            effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": tip}, source="venture_tend")
            aff_g = 3 if (pref_hit and matched_menu) else 2
            tr_g = 2 if (pref_hit and matched_menu) else 1
            effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": gname,
                                             "affinity": aff_g, "trust": tr_g}, source="venture_tend")
            v["total_earned"] = int(v.get("total_earned", 0)) + tip
            if pref_hit and matched_menu:
                reason = "尝到招牌「%s」赞不绝口" % menu["label"]
            elif pref_hit:
                reason = "正好合了口味"
            else:
                reason = "顺路捧场"
            guest_parts.append("%s%s，消费 %s（亲密+%d/信赖+%d）" % (
                gname, reason, economy_mod.format_coins(tip), aff_g, tr_g))
        world.add_fact("%s在「%s」亲自迎客，%s" % (world.player, v["name"], "；".join(guest_parts)),
                       visible=0.45, kind="venture")
    else:
        world.add_fact("%s在「%s」亲自忙活了一个时辰，把铺面打理得井井有条" % (world.player, v["name"]),
                       visible=0.35, kind="venture")

    stock_note = ""
    if used_stock and matched_menu:
        stock_note = "选用原料「%s」端出招牌【%s】，" % (used_stock["label"], menu["label"])
    elif used_stock:
        stock_note = "用上库存原料「%s」，" % used_stock["label"]
    guest_line = ("期间" + "；".join(guest_parts) + "。") if guest_parts else ""
    return True, "你花 60 分钟亲自打理「%s」：%s口碑 +%d，今日日结营收 +20%%。%s" % (
        v["name"], stock_note, rep_gain, guest_line)


MAX_DAILY_CRAFT = 2

# 原著店主专属自家商品配方（有原料库匹配原料则免材料费并出「特选」高品质）
NATIVE_CRAFT_RECIPES = {
    "米斯蒂娅·萝蕾拉": {
        "label": "招牌炭烤八目鳗", "kind": "food", "base_price": 420,
        "tags": ["美食", "鲜鱼", "热食"], "req_tags": {"鲜鱼", "水产"},
        "extra": {"satiety": 26, "mood": 5, "body": 6},
    },
    "博丽灵梦": {
        "label": "手绘博丽御守", "kind": "charm", "base_price": 420,
        "tags": ["御守", "雅物"], "req_tags": {"茶", "农产", "药草"},
        "extra": {"spirit": 10},
    },
    "雾雨魔理沙": {
        "label": "雾雨特制魔药", "kind": "misc", "base_price": 480,
        "tags": ["药", "新奇", "外界"], "req_tags": {"药草", "美食", "矿石"},
        "extra": {"spirit": 12, "mood": 3},
    },
    "八意永琳": {
        "label": "永远亭秘制灵药", "kind": "food", "base_price": 520,
        "tags": ["药", "药草", "甜点"], "req_tags": {"药", "药草"},
        "extra": {"body": 20, "spirit": 10},
    },
    "铃仙·优昙华院·因幡": {
        "label": "永远亭便携草药丸", "kind": "food", "base_price": 440,
        "tags": ["药", "药草", "甜点"], "req_tags": {"药", "药草"},
        "extra": {"body": 16, "spirit": 8},
    },
    "十六夜咲夜": {
        "label": "红魔馆手作红茶戚风", "kind": "food", "base_price": 480,
        "tags": ["红茶", "甜点", "洋点心"], "req_tags": {"茶", "红茶", "水果"},
        "extra": {"satiety": 22, "mood": 6},
    },
    "蕾米莉亚·斯卡蕾特": {
        "label": "红魔馆特选红茶礼盒", "kind": "drink", "base_price": 540,
        "tags": ["红茶", "茶", "雅物"], "req_tags": {"茶", "红茶", "水果"},
        "extra": {"mood": 6, "spirit": 8},
    },
    "河城荷取": {
        "label": "河童精工小机关", "kind": "misc", "base_price": 620,
        "tags": ["机械", "矿石", "新奇"], "req_tags": {"矿石", "机械"},
        "extra": {"mood": 4},
    },
    "本居小铃": {
        "label": "铃奈庵精装抄本", "kind": "book", "base_price": 500,
        "tags": ["书", "雅物"], "req_tags": {"书", "茶"},
        "extra": {"mood": 5},
    },
    "射命丸文": {
        "label": "文文特印号外特刊", "kind": "book", "base_price": 380,
        "tags": ["书", "新奇"], "req_tags": {"新奇", "茶"},
        "extra": {"mood": 4},
    },
    "奥野田美宵": {
        "label": "鲵吞亭特调清酒", "kind": "drink", "base_price": 450,
        "tags": ["酒", "饮品"], "req_tags": {"农产", "水果", "酒"},
        "extra": {"drunk": 16, "mood": 6},
    },
    "森近霖之助": {
        "label": "香霖堂修复古物", "kind": "misc", "base_price": 580,
        "tags": ["外界", "新奇", "雅物"], "req_tags": {"矿石", "外界", "新奇"},
        "extra": {"mood": 4},
    },
    "东风谷早苗": {
        "label": "守矢祝祷风神符", "kind": "charm", "base_price": 440,
        "tags": ["御守", "雅物"], "req_tags": {"农产", "茶"},
        "extra": {"spirit": 10},
    },
}

ARCHETYPE_CRAFT_RECIPES = {
    "stall": {"label": "招牌手作小吃", "kind": "food", "base_price": 340, "tags": ["美食", "点心", "热食"], "req_tags": {"农产", "鲜鱼", "水果"}, "extra": {"satiety": 20, "mood": 4}},
    "club": {"label": "特调茶点礼盒", "kind": "food", "base_price": 460, "tags": ["茶", "甜点", "雅物"], "req_tags": {"茶", "红茶", "水果"}, "extra": {"satiety": 18, "mood": 6}},
    "workshop": {"label": "精工手作器物", "kind": "misc", "base_price": 520, "tags": ["机械", "新奇", "矿石"], "req_tags": {"矿石", "药草"}, "extra": {"mood": 4}},
    "trade": {"label": "翻新奇物礼匣", "kind": "misc", "base_price": 480, "tags": ["外界", "新奇", "雅物"], "req_tags": {"矿石", "外界", "新奇"}, "extra": {"mood": 4}},
    "media": {"label": "精选印制特刊", "kind": "book", "base_price": 360, "tags": ["书", "新奇"], "req_tags": {"书", "茶"}, "extra": {"mood": 4}},
    "service": {"label": "手作祈福护符", "kind": "charm", "base_price": 380, "tags": ["御守", "雅物"], "req_tags": {"农产", "茶", "药草"}, "extra": {"spirit": 8}},
}


def craft_recipe_for(v, owner_name=""):
    who = owner_name or (v.get("owner") if v else "")
    if who in NATIVE_CRAFT_RECIPES:
        return dict(NATIVE_CRAFT_RECIPES[who])
    arch = (v or {}).get("archetype") or "stall"
    return dict(ARCHETYPE_CRAFT_RECIPES.get(arch) or ARCHETYPE_CRAFT_RECIPES["stall"])


def _produce_crafted_item(world, v, recipe, used_pantry=None, to_pantry=False):
    quality = 2 if (used_pantry is not None and (int(used_pantry.get("quality", 1)) >= 2 or (set(used_pantry.get("tags") or ()) & set(recipe.get("req_tags") or ())))) else 1
    lbl = ("特选" + recipe["label"]) if quality >= 2 else recipe["label"]
    price = int(round(recipe["base_price"] * (1.25 if quality >= 2 else 1.0)))
    if to_pantry and v is not None:
        pantry = v.setdefault("pantry", [])
        if len(pantry) < 12:
            pantry.append({
                "label": lbl,
                "kind": recipe["kind"],
                "tags": list(recipe["tags"]),
                "quality": quality,
                "base_price": price,
            })
            return lbl, "原料库"
    me = world.actor(world.player)
    if me is not None:
        st = {
            "tags": list(recipe["tags"]),
            "base_price": price,
            "origin_region": "自产",
            "quality": quality,
        }
        st.update(recipe.get("extra") or {})
        me.setdefault("items", []).append({
            "label": lbl,
            "kind": recipe["kind"],
            "state": st,
        })
    return lbl, "背包"


def craft_venture_goods(world, query="", to_pantry=False):
    """店主亲手制作自家招牌商品（每日每店限 2 批；优先用原料库免成本出特选品质，否则扣少量基础材料费）。"""
    v = find_venture(world, query)
    if not v:
        return False, "你名下还没有产业，无法制作自家商品。"
    today = int(getattr(world, "day", 1) or 1)
    if int(v.get("craft_day", 0)) != today:
        v["craft_day"] = today
        v["crafted_today"] = 0
    if int(v.get("crafted_today", 0)) >= MAX_DAILY_CRAFT:
        return False, "「%s」今天已经制作了 %d 批自家商品，明天再继续备货吧。" % (v["name"], MAX_DAILY_CRAFT)

    me = world.actor(world.player) or {}
    if int(me.get("body", 0)) < 8:
        return False, "你现在体力不足（需要 8 点），歇一会儿再动手吧。"

    recipe = craft_recipe_for(v, world.player)
    used_p = _consume_matching_pantry(v, recipe.get("req_tags")) if (v.get("pantry") and not to_pantry) else None
    mat_cost = 0
    if used_p is None:
        mat_cost = max(60, int(round(recipe["base_price"] * 0.35)))
        if int(me.get("coins", 0)) < mat_cost:
            return False, "制作「%s」需要 %s 材料费（或先往原料库备料），你身上只有 %s。" % (
                recipe["label"], economy_mod.format_coins(mat_cost), economy_mod.format_coins(me.get("coins", 0)))
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -mat_cost}, source="venture_craft")

    if hasattr(world, "advance"):
        world.advance(40)
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -6}, source="venture_craft")
    v["crafted_today"] = int(v.get("crafted_today", 0)) + 1
    v["reputation"] = min(100, int(v.get("reputation", 0)) + 1)

    lbl, dest = _produce_crafted_item(world, v, recipe, used_pantry=used_p, to_pantry=to_pantry)
    cost_s = ("消耗原料「%s」" % used_p["label"]) if used_p else ("花费材料费 %s" % economy_mod.format_coins(mat_cost))
    world.add_fact("%s在「%s」亲手制作了「%s」" % (world.player, v["name"], lbl), visible=0.35, kind="venture")
    return True, "你在「%s」%s，耗时 40 分钟制作出「%s」已放入%s（口碑 +1｜今日制作 %d/%d）。" % (
        v["name"], cost_s, lbl, dest, v["crafted_today"], MAX_DAILY_CRAFT)


def order_subordinate(world, target_name, task="craft", query=""):
    """店主指令雇佣的帮手，或团体领袖指令自家团体成员去工作：craft(制商品) / farm(照料田园) / gather(外出采集) / tend(代管营业)。"""
    name = world._actor_name(target_name) if hasattr(world, "_actor_name") else str(target_name or "").strip()
    if not name or not world.actor(name) or name == world.player:
        return False, "未找到可指令的手下「%s」。" % target_name

    # 校验权限：必须是玩家店铺帮手，或玩家担任领袖的团体成员
    staff_venture = None
    for v in list_ventures(world):
        if any(s.get("name") == name for s in (v.get("staff") or [])):
            staff_venture = v
            break
    is_group_sub = False
    try:
        from core import groups as _grp
        _, grp, role = _grp.group_of_actor(world, world.player)
        if role == "leader" and grp and name in (grp.get("members") or []):
            is_group_sub = True
    except Exception:
        pass
    if not staff_venture and not is_group_sub:
        return False, "%s既不是你雇佣的店铺帮手，也不是你麾下的团体成员，无法直接指派工作。" % name

    if hasattr(world, "_rel") and world._rel(world.player, name) < -10:
        return False, "%s现在对你颇有微词（亲密 %+d），不太愿意听你差遣。" % (name, world._rel(world.player, name))

    today = int(getattr(world, "day", 1) or 1)
    ord_store = world.d.setdefault("subordinate_orders", {"day": today, "done": []})
    if int(ord_store.get("day", 0)) != today:
        ord_store["day"] = today
        ord_store["done"] = []
    if name in (ord_store.get("done") or []):
        return False, "%s今天已经替你跑过一趟差事了，明天再派活吧。" % name

    v = find_venture(world, query) or staff_venture
    t_alias = {"制作": "craft", "制货": "craft", "备货": "craft", "种田": "farm", "田园": "farm", "浇水": "farm",
               "采集": "gather", "采矿": "gather", "打鱼": "gather", "看店": "tend", "营业": "tend"}
    t = t_alias.get(str(task or "craft").strip(), str(task or "craft").strip().lower())
    if t not in ("craft", "farm", "gather", "tend"):
        return False, "未知指令任务「%s」，可选：craft(制作商品) / farm(照料并收获田园) / gather(外出采集原料) / tend(代为主持今日营业)" % task

    if t == "craft":
        recipe = craft_recipe_for(v, world.player)
        used_p = _consume_matching_pantry(v, recipe.get("req_tags")) if (v and v.get("pantry")) else None
        lbl, dest = _produce_crafted_item(world, v, recipe, used_pantry=used_p, to_pantry=(v is not None and used_p is None))
        msg = "%s领命后麻利地制作出「%s」，已妥善存入%s！" % (name, lbl, dest)
    elif t == "farm":
        from core import homestead as hs_mod
        hs = hs_mod.ensure_homestead(world)
        actions = []
        w_cnt = 0
        for p in hs["plots"]:
            if p.get("crop") and int(p.get("watered_day", 0)) < today:
                p["watered_day"] = today
                p["days"] = int(p.get("days", 0)) + 1
                p["quality"] = min(2, int(p.get("quality", 1)) + 1)
                w_cnt += 1
        if w_cnt:
            actions.append("给 %d 块农田浇了水" % w_cnt)
        f_cnt = 0
        for p in hs["ponds"]:
            if p.get("fish") and int(p.get("fed_day", 0)) < today:
                p["fed_day"] = today
                p["days"] = int(p.get("days", 0)) + 1
                p["quality"] = min(2, int(p.get("quality", 1)) + 1)
                f_cnt += 1
        if f_cnt:
            actions.append("给 %d 口鱼塘投了饵" % f_cnt)
        ok_h, msg_h = hs_mod.harvest_all(world)
        if ok_h:
            actions.append(msg_h)
        if not actions:
            return False, "眼下田园里没有需要浇水、投喂或收获的活计，暂不用劳烦%s。" % name
        msg = "%s替你打理完田园：%s。" % (name, "；".join(actions))
    elif t == "gather":
        from core import homestead as hs_mod
        pool = [
            ("竹林药草", "crop", 380, ["药", "药草", "农产"]),
            ("鲜活八目鳗", "fish", 500, ["鲜鱼", "水产", "美食"]),
            ("雾峰嫩茶", "crop", 460, ["茶", "红茶", "农产"]),
            ("赤铜矿石", "ore", 320, ["矿石", "机械"]),
            ("魔法林幻蕈", "crop", 500, ["美食", "农产", "新奇"]),
        ]
        g_lbl, g_kind, g_price, g_tags = pool[int(world.rnd.random() * len(pool))]
        if v is not None and len(v.setdefault("pantry", [])) < 12:
            v["pantry"].append({"label": g_lbl, "kind": g_kind, "tags": list(g_tags), "quality": 1, "base_price": g_price})
            dest = "「%s」原料库" % v["name"]
        else:
            hs_mod._add_produce_item(world, g_lbl, g_kind, g_price, g_tags, quality=1)
            dest = "你的背包"
        msg = "%s外出采办归来，带回一份新鲜的「%s」放入了%s！" % (name, g_lbl, dest)
    else:  # tend
        if not v:
            return False, "你名下还没有产业可供%s代管营业。" % name
        if v.get("status") != "open":
            return False, "「%s」目前正在歇业中。" % v["name"]
        if int(v.get("tended_day", 0)) == today:
            return False, "「%s」今天已经有人主持过营业了。" % v["name"]
        v["tended_day"] = today
        v["reputation"] = min(100, int(v.get("reputation", 0)) + 2)
        msg = "%s代你在「%s」坐镇迎客，铺面井井有条（口碑 +2，今日日结营收 +20%%）！" % (name, v["name"])

    ord_store["done"].append(name)
    effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": name,
                                     "affinity": 1, "trust": 1, "ripple": False}, source="subordinate_order")
    world.add_fact("%s指派%s完成了差事：%s" % (world.player, name, msg[:40]), visible=0.35, kind="venture")
    return True, msg


def buy_home_upgrade(world, upgrade_id):
    """购置居所永久设施（后期大额个人消费出口）。"""
    spec = HOME_UPGRADES.get(upgrade_id)
    if not spec:
        for u in HOME_UPGRADES.values():
            if upgrade_id and upgrade_id in u["label"]:
                spec = u
                break
    if not spec:
        return False, "未找到居所设施「%s」，可选：%s" % (
            upgrade_id, "、".join("%s(%s)" % (u["label"], economy_mod.format_coins(u["price"])) for u in HOME_UPGRADES.values()))
    owned = world.d.setdefault("home_upgrades", [])
    if spec["id"] in owned:
        return False, "你已经添置过「%s」了。" % spec["label"]
    me = world.actor(world.player) or {}
    cost = int(spec["price"])
    if int(me.get("coins", 0)) < cost:
        return False, "添置「%s」需要 %s，你身上只有 %s。" % (
            spec["label"], economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="home_upgrade")
    owned.append(spec["id"])
    world.add_fact("%s花费 %s 为住处添置了「%s」" % (world.player, economy_mod.format_coins(cost), spec["label"]),
                   visible=0.45, kind="buy")
    return True, "花费 %s 添置「%s」：%s。" % (economy_mod.format_coins(cost), spec["label"], spec["desc"])


# ------------------------------------------------------------------ 每日纯规则结算 + NPC 抽样光顾
def settle_daily_ventures(world, current_day=None):
    """跨日结算所有营业中产业：纯规则抽样 NPC 真实扣钱消费、支付帮手薪水、写入账本。"""
    day = int(current_day if current_day is not None else (getattr(world, "day", 1) or 1))
    vs = world.d.get("ventures") or []
    if not vs:
        return []
    reports = []
    w_info = world.weather() if hasattr(world, "weather") else {"label": "晴"}
    w_label = str(w_info.get("label") or "")

    for v in vs:
        if v.get("status") != "open":
            v["last_settled_day"] = day
            continue
        last_d = int(v.get("last_settled_day") or day)
        if day <= last_d:
            continue
        days_due = min(7, day - last_d)
        v["last_settled_day"] = day

        arch = ARCHETYPES.get(v.get("archetype")) or ARCHETYPES["stall"]
        lv_cfg = LEVEL_CONFIG.get(int(v.get("level", 1)), LEVEL_CONFIG[1])
        reg = v.get("region") or effects_mod.region_of_place(v.get("place"))
        st = world.region_state(reg) if hasattr(world, "region_state") else {}

        # 计算经营倍率
        traffic = _place_foot_traffic(v.get("place"))
        prosp_mul = 0.75 + int(st.get("prosperity", 35)) / 100.0
        rep_mul = 0.85 + int(v.get("reputation", 10)) / 120.0
        ad_mul = 1.40 if int(v.get("ad_until_day", 0)) >= day else 1.0
        tend_mul = 1.20 if int(v.get("tended_day", 0)) >= (day - 1) and int(v.get("tended_day", 0)) > 0 else 1.0
        env_mul = 1.0
        if v.get("archetype") == "stall" and any(k in w_label for k in ("雨", "雪")):
            env_mul *= 0.80
        if v.get("archetype") == "media" and int(st.get("anomaly", 0)) >= 40:
            env_mul *= 1.30
        if int(st.get("festivity", 0)) >= 50:
            env_mul *= 1.20

        # 是否在店与帮手协同（每名帮手均可叠加接待倍率）
        owner = v.get("owner") or world.player
        owner_a = world.actor(owner) or {}
        staff = v.get("staff") or []
        if owner_a.get("place") == v.get("place"):
            attend_mul = 1.05 + 0.18 * len(staff)
        elif staff:
            attend_mul = 0.90 + 0.16 * (len(staff) - 1)
        else:
            attend_mul = 0.58

        # 经营策略、原料备货与节日/行情联动倍率
        strat = STRATEGIES.get(v.get("strategy") or "standard") or STRATEGIES["standard"]
        strat_mul = float(strat["rev_mul"])
        pantry_mul = 1.0
        if v.get("pantry"):
            used_p = v["pantry"].pop(0)
            pantry_mul = 1.24 if int(used_p.get("quality", 1)) >= 2 else 1.15
        mkt_mul, _ = economy_mod._env_demand_factor(world, reg, arch.get("tags"))

        gross_per_day = int(round(
            arch["base_rev"] * lv_cfg["rev_mul"] * traffic * prosp_mul * rep_mul
            * ad_mul * tend_mul * env_mul * attend_mul * strat_mul * pantry_mul * mkt_mul
        ))
        gross_total = max(80, gross_per_day) * days_due

        # 抽样 1~3 位活跃 NPC 真实扣钱光顾（过滤大鲶鱼等非消费型生物）
        arch_tags = set(arch.get("tags") or ())
        cands = []
        for nm, a in (world.d.get("actors") or {}).items():
            if nm == owner or not _is_valid_customer(nm, a):
                continue
            same_reg = effects_mod.region_of_place(a.get("place")) == reg
            rel = world._rel(owner, nm) if hasattr(world, "_rel") else 0
            pref_hit = bool(arch_tags & set(economy_mod.ACTOR_GIFT_PREFS.get(nm) or ()))
            if same_reg or rel >= 20 or pref_hit:
                score = rel + (15 if same_reg else 0) + (25 if pref_hit else 0)
                cands.append((nm, a, score, pref_hit))
        cands.sort(key=lambda x: x[2], reverse=True)
        pool = cands[:12]
        visitors = []
        if pool:
            world.rnd.shuffle(pool)
            n_vis = min(len(pool), 1 + int(v.get("level", 1)))
            for nm, a, _, pref_hit in pool[:n_vis]:
                base_sp = max(80, int(gross_per_day // max(2, n_vis + 1)))
                if pref_hit:
                    base_sp = int(round(base_sp * 1.15))
                spend = min(int(a.get("coins", 0)) // 3, base_sp)
                if spend >= 50:
                    a["coins"] = max(0, int(a.get("coins", 0)) - spend)
                    visitors.append((nm, spend))

        # 支付帮手日薪与店铺日维护费（柔和兜底：不扣成负资产）
        wage_total = 0
        for s in staff:
            w_amt = int(s.get("wage", 400)) * days_due
            sa = world.actor(s.get("name"))
            if sa is not None:
                sa["coins"] = int(sa.get("coins", 0)) + w_amt
                if hasattr(world, "_rel_update"):
                    world._rel_update(owner, s.get("name"), affinity_delta=1, trust_delta=1, ripple=False)
            wage_total += w_amt

        maint_total = int(v.get("daily_cost", arch["daily_cost"])) * days_due
        net = gross_total - maint_total - wage_total

        # 入账：如果绑定了团体公库且公库存在，入团体公库；否则入老板个人钱包
        gid = v.get("group_id") or ""
        grp = (world.d.get("groups") or {}).get(gid) if gid else None
        if grp is not None:
            grp["treasury"] = max(0, int(grp.get("treasury", 0)) + net)
            dest_label = "%s公库" % grp.get("name", gid)
        else:
            if net >= 0:
                effects_mod.apply_effect(world, {"kind": "stat", "actor": owner, "stat": "coins", "delta": net}, source="venture_daily")
            else:
                # 亏损只扣到 0，绝不负资产
                cur_c = int(owner_a.get("coins", 0))
                loss = min(cur_c, abs(net))
                if loss > 0:
                    effects_mod.apply_effect(world, {"kind": "stat", "actor": owner, "stat": "coins", "delta": -loss}, source="venture_daily")
            dest_label = "你的钱袋" if owner == world.player else ("%s的钱袋" % owner)

        v["total_earned"] = int(v.get("total_earned", 0)) + max(0, net)
        if net > 0:
            v["reputation"] = min(100, int(v.get("reputation", 0)) + int(strat.get("rep_bonus", 1)))
            effects_mod.apply_effect(world, {"kind": "region", "region": reg, "stat": "prosperity", "delta": 1}, source="venture_daily")

        vis_txt = ("；熟客光顾：" + "、".join("%s(%s)" % (nm, economy_mod.format_coins(sp)) for nm, sp in visitors)) if visitors else ""
        net_txt = ("+" if net >= 0 else "-") + economy_mod.format_coins(abs(net))
        line = "第%d天「%s」日结：营收 %s，维护 %s%s，净入 %s → %s%s" % (
            day, v["name"],
            economy_mod.format_coins(gross_total),
            economy_mod.format_coins(maint_total),
            ("，工钱 %s" % economy_mod.format_coins(wage_total)) if wage_total else "",
            net_txt,
            dest_label,
            vis_txt,
        )
        ledger = v.setdefault("recent_ledger", [])
        ledger.append(line)
        v["recent_ledger"] = ledger[-8:]
        reports.append(line)

    return reports


def summary_lines(world, owner=None):
    """生成给 GM / View / 前端看的简短产业摘要。"""
    vs = list_ventures(world, owner=owner)
    out = []
    for v in vs:
        arch = ARCHETYPES.get(v.get("archetype")) or {}
        st_cn = "营业中" if v.get("status") == "open" else "歇业"
        staff_names = [s.get("name") for s in (v.get("staff") or []) if s.get("name")]
        staff_txt = ("｜帮手:%s" % "、".join(staff_names)) if staff_names else ""
        out.append("「%s」Lv%d(%s·%s@%s｜口碑%d%s)" % (
            v["name"], int(v.get("level", 1)), st_cn, arch.get("label", v.get("archetype")),
            v["place"], int(v.get("reputation", 0)), staff_txt))
    return out


def detail_lines(world, owner=None):
    """供 /biz 展示的完整产业经营面板：财务明细、升级费用、帮手、最近账本与居所设施。"""
    vs = list_ventures(world, owner=owner)
    cur_day = int(getattr(world, "day", 1) or 1)
    out = []
    if not vs:
        out.append("你名下尚无产业。")
    else:
        for v in vs:
            arch = ARCHETYPES.get(v.get("archetype")) or {}
            lv = int(v.get("level", 1))
            lv_cfg = LEVEL_CONFIG.get(lv, LEVEL_CONFIG[1])
            st_cn = "营业中" if v.get("status") == "open" else "歇业(零扣费)"
            promo_txt = "｜推广中(至第%d天)" % int(v["ad_until_day"]) if int(v.get("ad_until_day", 0)) >= cur_day else ""
            tend_txt = "｜今日已照看(+20%)" if int(v.get("tended_day", 0)) == cur_day else ""
            out.append("■「%s」Lv%d【%s】%s · %s @ %s" % (
                v["name"], lv, lv_cfg["title"], st_cn, arch.get("label", v.get("archetype")), v["place"]))
            strat = STRATEGIES.get(v.get("strategy") or "standard") or STRATEGIES["standard"]
            menu_spec = SIGNATURE_MENUS.get(v.get("signature_menu") or _default_menu_for(v.get("archetype"), v.get("owner")))
            menu_s = ("｜招牌:%s" % menu_spec["label"]) if menu_spec else ""
            pantry_s = "｜原料:%d/12" % len(v.get("pantry") or [])
            out.append("   口碑 %d/100｜策略:%s%s%s｜日维护 %s｜累计净赚 %s%s%s" % (
                int(v.get("reputation", 0)),
                strat["label"], menu_s, pantry_s,
                economy_mod.format_coins(v.get("daily_cost", arch.get("daily_cost", 0))),
                economy_mod.format_coins(v.get("total_earned", 0)),
                promo_txt, tend_txt))
            staff = v.get("staff") or []
            if staff:
                s_bits = ["%s(日薪%s)" % (s["name"], economy_mod.format_coins(s.get("wage", 0))) for s in staff]
                out.append("   帮手（%d/%d）：%s" % (len(staff), lv_cfg["max_staff"], "、".join(s_bits)))
            else:
                out.append("   帮手（0/%d）：暂无（可用 /biz hire <熟人> 雇佣，默认日薪 %s）" % (
                    lv_cfg["max_staff"], economy_mod.format_coins(arch.get("default_wage", 240))))
            if lv < 3:
                nxt_cost = LEVEL_CONFIG[lv + 1]["upgrade_cost"]
                out.append("   下一级：Lv%d【%s】需 %s（/biz upgrade）" % (
                    lv + 1, LEVEL_CONFIG[lv + 1]["title"], economy_mod.format_coins(nxt_cost)))
            ledger = (v.get("recent_ledger") or [])[-3:]
            if ledger:
                out.append("   最近流水：")
                for ln in reversed(ledger):
                    out.append("     · " + ln)
    owned_home = set(world.d.get("home_upgrades") or [])
    if owned_home:
        labels = [HOME_UPGRADES[k]["label"] for k in owned_home if k in HOME_UPGRADES]
        out.append("已置居所设施：%s（在家歇脚与待客持续生效）" % "、".join(labels))
    else:
        avail = "、".join("%s(%s)" % (u["label"], economy_mod.format_coins(u["price"])) for u in HOME_UPGRADES.values())
        out.append("可置居所设施（/biz home <名称>）：%s" % avail)
    return out
