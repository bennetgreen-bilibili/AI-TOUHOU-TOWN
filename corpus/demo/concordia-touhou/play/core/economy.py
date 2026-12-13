# -*- coding: utf-8 -*-
"""play/core/economy.py —— 区域招牌风物、交易闭环、跨区价差与低成本生活保障（E1）。

设计原则（三轨制：零压生存 × 团体供养 × 自由立业）：
- 货币采用「1 文 ≈ 1 日元」非线性阶梯价差（5 文赛钱 → 80~680 文吃喝 → 2,400~3,500 文稀罕物 → 15,000+ 文铺面）；
- 妖精/幽灵/隐居者等零成本角色 daily_upkeep=0，永远不会因缺钱卡关；
- 商铺支持买卖闭环、每日库存、天气/态势价格波动以及跨区特产溢价（1.25x~1.55x）；
- 送礼给投其所好的角色会获得额外亲密与信赖，并沉淀人情。
"""

from core import effects as effects_mod

# ------------------------------------------------------------------ 角色生活成本分层与初始身家
FREE_COST_KEYWORDS = ("妖精", "幽灵", "亡灵", "神灵", "神明", "鬼", "骚灵", "付丧神", "地缚灵")

STARTING_COINS_OVERRIDE = {
    "博丽灵梦": 380,
    "雾雨魔理沙": 2200,
    "东风谷早苗": 2600,
    "上白泽慧音": 3600,
    "森近霖之助": 8500,
    "本居小铃": 6800,
    "米斯蒂娅·萝蕾拉": 5600,
    "射命丸文": 7200,
    "河城荷取": 6400,
    "奥野田美宵": 5200,
    "十六夜咲夜": 9500,
    "红美铃": 3200,
    "魂魄妖梦": 4200,
    "铃仙·优昙华院·因幡": 3800,
    "蕾米莉亚·斯卡蕾特": 68000,
    "帕秋莉·诺蕾姬": 42000,
    "八意永琳": 52000,
    "蓬莱山辉夜": 48000,
    "西行寺幽幽子": 45000,
    "八云紫": 75000,
    "八云蓝": 18000,
    "八坂神奈子": 36000,
    "洩矢诹访子": 32000,
    "圣白莲": 26000,
    "丰聪耳神子": 38000,
    "古明地觉": 34000,
    "琪露诺": 120,
    "大妖精": 90,
    "露米娅": 80,
}

MANAGED_KEYWORDS = ("红魔馆", "永远亭", "守矢神社", "白玉楼", "香霖堂", "铃奈庵", "命莲寺", "神灵庙", "地灵殿", "八云")


def format_coins(amount):
    """千分位格式化文钱显示（如 3,500 文）。"""
    return "%s 文" % ("{:,}".format(int(amount or 0)))


def actor_cost_tier(name, actor_data=None):
    """判定角色生活成本档位：返回 (tier, daily_upkeep, label)。

    tier:
      - 'free':    0 文/日（妖精/幽灵/亡灵/野生妖怪等，完全零成本生活）
      - 'frugal':  120 文/日（简朴独居者，可选消费，不强迫扣成负值）
      - 'managed': 260 文/日（大宅/体面势力成员，通常由团体公库承担）
    """
    a = actor_data or {}
    text = " ".join(str(a.get(k) or "") for k in ("race", "identity", "species", "role"))
    if any(k in text for k in FREE_COST_KEYWORDS) or name in ("琪露诺", "大妖精", "露米娅", "莉莉霍瓦特"):
        return "free", 0, "零成本自给"
    home_txt = " ".join(str(a.get(k) or "") for k in ("home", "work", "residence_text"))
    if any(k in home_txt for k in MANAGED_KEYWORDS):
        return "managed", 260, "体面生活（可由团体供养）"
    return "frugal", 120, "简朴生活"


def default_starting_coins(name, actor_data=None):
    """按东方一设分层返回角色的合理初始文钱。"""
    if name in STARTING_COINS_OVERRIDE:
        return STARTING_COINS_OVERRIDE[name]
    tier, _, _ = actor_cost_tier(name, actor_data)
    h = sum(ord(ch) * (i + 1) for i, ch in enumerate(str(name or "x")))
    if tier == "free":
        return 60 + (h % 240)
    if tier == "managed":
        return 2800 + (h % 4500)
    return 1500 + (h % 2500)


# ------------------------------------------------------------------ 各核心区域招牌货单（1文≈1日元阶梯价差）
REGION_SHOPS = {
    "人间之里": [
        {"id": "dango", "label": "三色团子", "kind": "food", "price": 150, "stock": 6,
         "satiety": 18, "mood": 3, "tags": ["甜点", "点心"],
         "buff": {"id": "sweet_aftertaste", "label": "团子甜香", "minutes": 150, "effects": {"social_mul": 1.15}}},
        {"id": "geidontei_sake", "label": "鲵吞亭清酒", "kind": "drink", "price": 450, "stock": 5,
         "drunk": 18, "mood": 4, "satiety": 4, "tags": ["酒", "饮品"],
         "buff": {"id": "fine_sake", "label": "佳酿余韵", "minutes": 180, "effects": {"social_mul": 1.2}}},
        {"id": "suzunaan_book", "label": "铃奈庵旧游记", "kind": "book", "price": 1200, "stock": 3,
         "mood": 3, "tags": ["书", "雅物"]},
        {"id": "kourindou_trinket", "label": "香霖堂外界小玩意", "kind": "misc", "price": 3500, "stock": 2,
         "mood": 4, "tags": ["新奇", "外界", "杂物"]},
    ],
    "博丽神社": [
        {"id": "shrine_tea", "label": "神社粗茶饼", "kind": "food", "price": 80, "stock": 6,
         "satiety": 14, "spirit": 8, "mood": 2, "tags": ["茶", "点心"],
         "buff": {"id": "calm_tea", "label": "茶意清心", "minutes": 150, "effects": {"spirit_regen": 1}}},
        {"id": "hakurei_amulet", "label": "博丽御守", "kind": "misc", "price": 500, "stock": 4,
         "spirit": 10, "tags": ["御守", "雅物"]},
    ],
    "红魔馆": [
        {"id": "scarlet_tea", "label": "红魔馆锡兰红茶", "kind": "drink", "price": 520, "stock": 5,
         "satiety": 8, "mood": 5, "spirit": 6, "tags": ["红茶", "茶", "雅物"],
         "buff": {"id": "black_tea", "label": "红茶醇香", "minutes": 180, "effects": {"social_mul": 1.2}}},
        {"id": "chiffon_cake", "label": "红茶戚风蛋糕", "kind": "food", "price": 600, "stock": 4,
         "satiety": 22, "mood": 6, "tags": ["甜点", "点心", "洋点心"],
         "buff": {"id": "cake_joy", "label": "甜点好心情", "minutes": 180, "effects": {"social_mul": 1.15}}},
    ],
    "白玉楼": [
        {"id": "sakura_mochi", "label": "白玉楼樱饼", "kind": "food", "price": 240, "stock": 6,
         "satiety": 20, "mood": 5, "tags": ["甜点", "点心", "樱"],
         "buff": {"id": "sakura_scent", "label": "樱叶余香", "minutes": 180, "effects": {"social_mul": 1.2}}},
        {"id": "yuyuko_tea", "label": "幽玄玉露茶", "kind": "drink", "price": 560, "stock": 4,
         "spirit": 12, "mood": 4, "tags": ["茶", "雅物"]},
    ],
    "永远亭": [
        {"id": "moon_dango", "label": "月见团子", "kind": "food", "price": 180, "stock": 6,
         "satiety": 20, "spirit": 8, "mood": 4, "tags": ["甜点", "点心"],
         "buff": {"id": "moon_calm", "label": "清辉润心", "minutes": 180, "effects": {"spirit_regen": 1}}},
        {"id": "herbal_candy", "label": "永远亭草药糖", "kind": "food", "price": 420, "stock": 5,
         "body": 15, "spirit": 6, "mood": 2, "tags": ["药", "甜点"]},
    ],
    "守矢神社": [
        {"id": "moriya_charm", "label": "守矢风神护符", "kind": "misc", "price": 550, "stock": 4,
         "spirit": 10, "tags": ["御守", "雅物"]},
        {"id": "mountain_soba", "label": "山巅荞麦面", "kind": "food", "price": 280, "stock": 6,
         "satiety": 24, "body": 8, "mood": 3, "tags": ["点心", "主食", "热食"]},
    ],
    "妖怪之山": [
        {"id": "kappa_gadget", "label": "河童巧制小齿轮", "kind": "misc", "price": 2400, "stock": 3,
         "mood": 3, "tags": ["新奇", "外界", "机械"]},
        {"id": "grilled_fish", "label": "溪畔烤岩鱼", "kind": "food", "price": 220, "stock": 6,
         "satiety": 22, "body": 6, "mood": 3, "tags": ["美食", "主食", "热食"]},
    ],
    "地底旧都": [
        {"id": "oni_sake", "label": "旧都烈烧酒", "kind": "drink", "price": 680, "stock": 4,
         "drunk": 26, "mood": 6, "body": 5, "tags": ["酒", "饮品"],
         "buff": {"id": "oni_warmth", "label": "鬼酒豪气", "minutes": 210, "effects": {"social_mul": 1.3}}},
        {"id": "hot_skewers", "label": "旧都炭烤串", "kind": "food", "price": 260, "stock": 6,
         "satiety": 22, "mood": 4, "tags": ["美食", "点心", "热食"]},
    ],
}

# 快速按商品名或 ID 反查基准设定
_CATALOG_BY_LABEL = {}
_CATALOG_BY_ID = {}
for _reg, _rows in REGION_SHOPS.items():
    for _it in _rows:
        _meta = dict(_it)
        _meta["origin_region"] = _reg
        _CATALOG_BY_LABEL[_it["label"]] = _meta
        _CATALOG_BY_ID[_it["id"]] = _meta

# ------------------------------------------------------------------ 轻量零工 / 委托（给不开店的玩家赚外快）
ODD_JOBS = {
    "人间之里": [
        {"id": "suzunaan_sort", "label": "帮铃奈庵整理旧书架", "minutes": 60, "pay": 420, "body": -6, "faction": 2},
        {"id": "kourindou_errand", "label": "替香霖堂送一趟外界杂货", "minutes": 90, "pay": 650, "body": -8, "faction": 2},
    ],
    "博丽神社": [
        {"id": "shrine_sweep", "label": "帮忙清扫神社参道落叶", "minutes": 60, "pay": 320, "body": -6, "faction": 3},
    ],
    "红魔馆": [
        {"id": "mansion_silver", "label": "帮红魔馆擦拭银器与整理茶具", "minutes": 90, "pay": 780, "body": -8, "faction": 2},
    ],
    "白玉楼": [
        {"id": "garden_prune", "label": "帮妖梦修剪白玉楼庭院花木", "minutes": 75, "pay": 520, "body": -7, "faction": 2},
    ],
    "永远亭": [
        {"id": "herb_gather", "label": "在迷途竹林采摘指定草药", "minutes": 75, "pay": 620, "body": -8, "faction": 3},
    ],
    "守矢神社": [
        {"id": "moriya_flyer", "label": "替守矢神社派发参拜指南", "minutes": 60, "pay": 460, "body": -6, "faction": 2},
    ],
    "妖怪之山": [
        {"id": "kappa_parts", "label": "帮河童分拣溪边零件与浮木", "minutes": 90, "pay": 720, "body": -9, "faction": 2},
    ],
    "地底旧都": [
        {"id": "old_city_crates", "label": "帮旧都酒馆搬运酒桶", "minutes": 75, "pay": 680, "body": -9, "faction": 2},
    ],
}

# 角色送礼偏好关键词（未收录角色也有通用兜底）
ACTOR_GIFT_PREFS = {
    "博丽灵梦": ("茶", "甜点", "点心", "御守"),
    "雾雨魔理沙": ("书", "新奇", "外界", "酒", "甜点"),
    "蕾米莉亚·斯卡蕾特": ("红茶", "洋点心", "雅物", "酒"),
    "十六夜咲夜": ("红茶", "茶", "洋点心", "雅物"),
    "帕秋莉·诺蕾姬": ("书", "红茶", "茶", "雅物"),
    "西行寺幽幽子": ("甜点", "点心", "美食", "樱", "主食"),
    "魂魄妖梦": ("甜点", "茶", "点心", "樱"),
    "蓬莱山辉夜": ("雅物", "甜点", "新奇", "茶"),
    "八意永琳": ("药", "茶", "雅物", "书"),
    "伊吹萃香": ("酒", "饮品", "美食"),
    "星熊勇仪": ("酒", "饮品", "美食"),
    "森近霖之助": ("外界", "新奇", "机械", "茶"),
    "河城荷取": ("机械", "外界", "新奇", "甜点"),
    "本居小铃": ("书", "甜点", "茶"),
    "东风谷早苗": ("外界", "甜点", "御守", "主食"),
    "射命丸文": ("酒", "新奇", "茶", "美食"),
}


# ------------------------------------------------------------------ 每日进货/抛售/零工限额（防无限刷钱，同时不卡正常种田与经营）
MAX_DAILY_PACK_BUY = 10  # 每日全图打包囤货上限（即时吃喝不占额度）
MAX_DAILY_SELL = 12      # 每日全图市集抛售总件数上限
MAX_DAILY_SAME_SELL = 4  # 同一种商品每日全图限售件数
MAX_DAILY_JOBS = 3       # 每日零工次数上限

# ------------------------------------------------------------------ 固定节日物价波动（按 season_key + dom）
FESTIVAL_MARKET_MODS = (
    {"season": "spring", "days": (2, 3, 4), "name": "新年初诣", "tags": {"御守", "酒", "甜点", "茶"}, "delta": 0.20},
    {"season": "spring", "days": (14, 15, 16), "name": "樱花赏花祭", "tags": {"甜点", "点心", "酒", "水果", "樱"}, "delta": 0.22},
    {"season": "summer", "days": (7, 8, 9), "name": "七夕纳凉会", "tags": {"甜点", "茶", "鲜鱼", "水产"}, "delta": 0.18},
    {"season": "summer", "days": (20, 21, 22), "name": "雾湖纳凉祭", "tags": {"甜点", "饮品", "水果", "鲜鱼"}, "delta": 0.20},
    {"season": "autumn", "days": (14, 15, 16), "name": "中秋月见祭", "tags": {"甜点", "点心", "酒", "茶", "农产"}, "delta": 0.24},
    {"season": "autumn", "days": (24, 25, 26), "name": "红叶丰收祭", "tags": {"美食", "农产", "水果", "酒"}, "delta": 0.18},
    {"season": "winter", "days": (14, 15, 16), "name": "冬至围炉节", "tags": {"热食", "酒", "茶", "红茶", "药"}, "delta": 0.22},
    {"season": "winter", "days": (26, 27, 28), "name": "除夕忘年会", "tags": {"酒", "美食", "甜点", "御守"}, "delta": 0.24},
)

# ------------------------------------------------------------------ 每日随机市集行情事件（确定性按 seed + day 抽取）
DAILY_MARKET_EVENTS = (
    {"id": "calm", "label": "市集平稳", "desc": "今日各处物价平稳，暂无特别波动", "tags": set(), "delta": 0.0},
    {"id": "tea_delay", "label": "红茶船队晚点", "desc": "外运红茶与茶叶紧俏（茶/红茶 +18%）", "tags": {"茶", "红茶"}, "delta": 0.18},
    {"id": "herb_bumper", "label": "竹林药草丰收", "desc": "永远亭草药大丰收（药/药草 -14%）", "tags": {"药", "药草"}, "delta": -0.14},
    {"id": "oni_banquet", "label": "旧都斗酒热潮", "desc": "地底与村落酒肆抢购烈酒（酒/饮品 +20%）", "tags": {"酒", "饮品"}, "delta": 0.20},
    {"id": "kappa_clearance", "label": "河童工坊清仓", "desc": "山麓零件与矿料供应充足（机械/矿石 -12%）", "tags": {"机械", "矿石"}, "delta": -0.12},
    {"id": "sweet_craze", "label": "村落点心热潮", "desc": "里巷茶点与鲜果走俏（甜点/点心/水果 +16%）", "tags": {"甜点", "点心", "水果"}, "delta": 0.16},
    {"id": "anomaly_scare", "label": "异变风声起", "desc": "众人纷纷囤积护符与药剂（御守/药/机械 +18%）", "tags": {"御守", "药", "机械"}, "delta": 0.18},
    {"id": "lake_fish_run", "label": "雾湖渔汛丰收", "desc": "鲜鱼与水产大丰收（鲜鱼/水产 -14%）", "tags": {"鲜鱼", "水产"}, "delta": -0.14},
    {"id": "kourindou_auction", "label": "外界奇物赏鉴会", "desc": "外界杂物与稀有矿石受追捧（外界/新奇/矿石 +16%）", "tags": {"外界", "新奇", "矿石"}, "delta": 0.16},
    {"id": "grain_demand", "label": "各大势力采买粮果", "desc": "农产与鲜鱼收购看涨（农产/鲜鱼/美食 +16%）", "tags": {"农产", "鲜鱼", "美食"}, "delta": 0.16},
)

# 活跃 L2 态势对物价的直接拉动
SITUATION_MARKET_MODS = {
    "mansion_tea_shortage": ("红魔馆红茶告急", {"红茶", "茶"}, 0.22),
    "hakugyokurou_banquet_prep": ("白玉楼茶会备料", {"甜点", "点心", "水果", "农产"}, 0.18),
    "eientei_new_elixir_craze": ("永远亭新药热潮", {"药", "药草"}, 0.18),
    "old_capital_drinking_contest": ("旧都斗酒大会", {"酒", "饮品", "鲜鱼", "美食"}, 0.20),
    "shrine_incense_drought": ("神社祈福热", {"御守"}, 0.12),
    "kappa_contraption_trial": ("河童机关试作", {"机械", "矿石"}, 0.16),
}


# ------------------------------------------------------------------ 市场库存与环境需求修正
def ensure_market(world):
    """按当日懒刷新各地商铺库存与买卖限额；同一天内跨回合保留消耗。"""
    day = int(getattr(world, "day", 1) or 1)
    mkt = world.d.setdefault("market", {})
    if int(mkt.get("day", 0) or 0) != day or not isinstance(mkt.get("stock"), dict):
        stock = {}
        for reg, rows in REGION_SHOPS.items():
            stock[reg] = {it["id"]: int(it.get("stock", 5)) for it in rows}
        mkt["day"] = day
        mkt["stock"] = stock
        mkt["cross_sold"] = {}
        mkt["pack_bought_today"] = 0
        mkt["sold_today"] = 0
        mkt["sold_by_label"] = {}
        mkt["jobs_today"] = 0
    mkt.setdefault("cross_sold", {})
    mkt.setdefault("pack_bought_today", 0)
    mkt.setdefault("sold_today", 0)
    mkt.setdefault("sold_by_label", {})
    mkt.setdefault("jobs_today", 0)
    return mkt


def today_festival_mod(world):
    """返回当日命中的固定节日物价修正字典，无节日返回 None。"""
    cal = world.calendar() if hasattr(world, "calendar") else {}
    sk = cal.get("season_key", "spring")
    dom = int(cal.get("dom", 1) or 1)
    for f in FESTIVAL_MARKET_MODS:
        if f["season"] == sk and dom in f["days"]:
            return f
    return None


def today_market_event(world):
    """按 seed + total_day 确定性抽取当日市集行情事件（支持 world.d['market']['event_override'] 测试覆盖）。"""
    mkt = ensure_market(world)
    ov = mkt.get("event_override")
    if ov:
        for ev in DAILY_MARKET_EVENTS:
            if ev["id"] == ov:
                return ev
    day = int(getattr(world, "day", 1) or 1)
    seed = int(getattr(world, "seed", 17) or 17)
    idx = ((seed * 2654435761 + day * 40503) & 0xFFFFFFFF) % len(DAILY_MARKET_EVENTS)
    return DAILY_MARKET_EVENTS[idx]


def market_bulletin(world):
    """返回今日物价行情简报列表（供 /shop 与 /market 展示）。"""
    mkt = ensure_market(world)
    lines = []
    fest = today_festival_mod(world)
    if fest:
        lines.append("【节日行情】%s：相关商品（%s）价格 %+.0f%%" % (
            fest["name"], "、".join(sorted(fest["tags"])[:4]), fest["delta"] * 100))
    ev = today_market_event(world)
    if ev and ev.get("delta"):
        lines.append("【今日市集】%s — %s" % (ev["label"], ev["desc"]))
    else:
        lines.append("【今日市集】%s — %s" % (ev["label"], ev["desc"]))
    for s in (world.d.get("situations") or {}).get("active") or []:
        sid = s.get("id")
        if sid in SITUATION_MARKET_MODS:
            lbl, tgs, dv = SITUATION_MARKET_MODS[sid]
            lines.append("【风波带动】%s：%s %+.0f%%" % (lbl, "、".join(sorted(tgs)[:3]), dv * 100))
    lines.append("【今日额度】打包囤货 %d/%d｜市集出售 %d/%d｜零工 %d/%d" % (
        int(mkt.get("pack_bought_today", 0)), MAX_DAILY_PACK_BUY,
        int(mkt.get("sold_today", 0)), MAX_DAILY_SELL,
        int(mkt.get("jobs_today", 0)), MAX_DAILY_JOBS,
    ))
    return lines


def _env_demand_factor(world, reg, item_tags):
    """结合天气、固定节日、随机行情事件与区域态势返回需求修正系数与原因说明。"""
    tags = set(item_tags or ())
    factor = 1.0
    notes = []
    w_info = world.weather() if hasattr(world, "weather") else {"label": "晴"}
    w_label = str(w_info.get("label") or "")
    st = world.region_state(reg) if hasattr(world, "region_state") else {}

    if any(k in w_label for k in ("雨", "雪")) and (tags & {"热食", "药", "茶", "红茶"}):
        factor += 0.10
        notes.append("雨雪紧俏")
    if int(st.get("festivity", 0)) >= 55 and (tags & {"酒", "甜点", "点心"}):
        factor += 0.12
        notes.append("节庆热销")
    if int(st.get("anomaly", 0)) >= 50 and (tags & {"御守", "药", "机械"}):
        factor += 0.14
        notes.append("异变紧俏")

    fest = today_festival_mod(world)
    if fest and (tags & fest["tags"]):
        factor += float(fest["delta"])
        notes.append(fest["name"])

    ev = today_market_event(world)
    if ev and ev.get("delta") and (tags & ev["tags"]):
        factor += float(ev["delta"])
        notes.append(ev["label"])

    for s in (world.d.get("situations") or {}).get("active") or []:
        sid = s.get("id")
        if sid in SITUATION_MARKET_MODS:
            slbl, stgs, sdv = SITUATION_MARKET_MODS[sid]
            if tags & stgs:
                factor += float(sdv)
                notes.append(slbl)

    return max(0.70, min(1.42, round(factor, 2))), ("、".join(notes) if notes else "")


def shop_items(world, place=None):
    """返回当前地点所属区域的实时货单（含声望/繁盛折扣、环境需求与当日库存）。"""
    loc = place or world.here_place()
    reg = effects_mod.region_of_place(loc)
    raw = REGION_SHOPS.get(reg) or REGION_SHOPS["人间之里"]
    shop_reg = reg if reg in REGION_SHOPS else "人间之里"
    mkt = ensure_market(world)
    reg_stock = mkt["stock"].setdefault(shop_reg, {it["id"]: int(it.get("stock", 5)) for it in raw})

    base_factor = effects_mod.region_price_factor(world, loc)
    out = []
    for it in raw:
        row = dict(it)
        env_f, note = _env_demand_factor(world, shop_reg, it.get("tags"))
        final_f = max(0.60, min(1.35, round(base_factor * env_f, 2)))
        row["region"] = shop_reg
        row["origin_region"] = shop_reg
        row["final_price"] = max(10, int(round(it["price"] * final_f)))
        row["discount"] = final_f < 0.99
        row["demand_note"] = note
        row["stock_left"] = max(0, int(reg_stock.get(it["id"], it.get("stock", 5))))
        out.append(row)
    return out


def find_shop_item(world, query, place=None):
    q = str(query or "").strip()
    if not q:
        return None
    for it in shop_items(world, place):
        if q == it["id"] or q == it["label"] or q in it["label"]:
            return it
    return None


def gift_reaction(target_name, item_label, item_kind="misc", item_tags=None):
    """评估送礼给某人的喜好契合度，返回 (affinity_bonus, trust_bonus, note)。"""
    tags = set(item_tags or [])
    lbl = str(item_label or "")
    if item_kind == "food":
        tags.add("点心")
    elif item_kind == "drink":
        tags.add("饮品")
    elif item_kind == "book":
        tags.add("书")
    for kw, tg in (("茶", "茶"), ("红茶", "红茶"), ("酒", "酒"), ("团子", "甜点"), ("樱饼", "甜点"),
                   ("蛋糕", "甜点"), ("书", "书"), ("游记", "书"), ("御守", "御守"), ("药", "药"),
                   ("外界", "外界"), ("齿轮", "机械")):
        if kw in lbl:
            tags.add(tg)

    prefs = set(ACTOR_GIFT_PREFS.get(target_name) or ())
    if prefs and (tags & prefs):
        return 6, 3, "%s收到「%s」眼前一亮，正好合了心意" % (target_name, lbl)
    if item_kind in ("food", "drink", "book"):
        return 3, 1, "%s收下了「%s」，礼貌地道了声谢" % (target_name, lbl)
    return 2, 1, "%s接过了「%s」" % (target_name, lbl)


def item_effect_summary(spec):
    """生成商品简短效果说明（供 /shop 列表与购买回执展示）。"""
    parts = []
    labels = (("satiety", "饱食"), ("body", "体力"), ("spirit", "灵力"), ("mood", "心情"), ("drunk", "醉意"))
    for k, zh in labels:
        v = int(spec.get(k) or 0)
        if v:
            parts.append("%s%+d" % (zh, v))
    b = spec.get("buff")
    if isinstance(b, dict) and b.get("label"):
        parts.append("状态·%s" % b["label"])
    if not parts:
        kind_hint = {"book": "赠礼/研读", "tool": "实用器具", "misc": "特色奇物", "charm": "护身御守"}.get(spec.get("kind") or "", "")
        if kind_hint:
            parts.append(kind_hint)
    return " ".join(parts)


def buy_item(world, query, consume_now=None, place=None):
    """在当前区域购买招牌商品：默认吃食/饮品可直接享用并挂风味 Buff，也可打包进背包。"""
    spec = find_shop_item(world, query, place=place)
    if not spec:
        return False, "这里没有卖「%s」" % query, {}
    if int(spec.get("stock_left", 0)) <= 0:
        return False, "%s今日已售罄，明天再来吧。" % spec["label"], {}
    me = world.actor(world.player)
    if not me:
        return False, "玩家不在世界里", {}
    cost = int(spec["final_price"])
    if int(me.get("coins", 0)) < cost:
        return False, "你身上只有 %s，买不起%s（需 %s）" % (
            format_coins(me.get("coins", 0)), spec["label"], format_coins(cost)), {}

    auto_eat = (spec["kind"] in ("food", "drink")) if consume_now is None else bool(consume_now)
    mkt = ensure_market(world)
    if not auto_eat and int(mkt.get("pack_bought_today", 0)) >= MAX_DAILY_PACK_BUY:
        return False, "今天已经打包进货 %d 件了，掌柜劝你别一次性囤太多，明天再来进货吧。" % MAX_DAILY_PACK_BUY, {}

    # 扣库存与文钱
    reg_stock = mkt["stock"].setdefault(spec["region"], {})
    reg_stock[spec["id"]] = max(0, int(reg_stock.get(spec["id"], spec.get("stock", 5))) - 1)
    if not auto_eat:
        mkt["pack_bought_today"] = int(mkt.get("pack_bought_today", 0)) + 1

    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="shop")
    effects_mod.apply_effect(world, {"kind": "region", "region": spec["region"], "stat": "prosperity", "delta": 1}, source="shop")

    if auto_eat:
        for k in ("satiety", "mood", "spirit", "body", "drunk"):
            if spec.get(k):
                effects_mod.apply_effect(world, {"kind": "stat", "stat": k, "delta": int(spec[k])}, source="shop")
        if spec.get("buff"):
            b = spec["buff"]
            effects_mod.apply_effect(world, {
                "kind": "buff", "id": b["id"], "label": b["label"],
                "minutes": b.get("minutes", 150), "effects": b.get("effects") or {},
            }, source="shop")
        world.add_fact("%s花了 %s 买了份%s享用" % (world.player, format_coins(cost), spec["label"]), visible=0.2, kind="buy")
    else:
        me.setdefault("items", []).append({
            "label": spec["label"],
            "kind": spec["kind"],
            "state": {
                "tags": list(spec.get("tags") or []),
                "buff": spec.get("buff"),
                "base_price": int(spec["price"]),
                "origin_region": spec["origin_region"],
            },
        })
        world.add_fact("%s花了 %s 买下「%s」收进怀里" % (world.player, format_coins(cost), spec["label"]), visible=0.2, kind="buy")

    if auto_eat:
        eff_txt = item_effect_summary(spec)
        eff_s = ("（%s）" % eff_txt) if eff_txt else ""
        return True, "花了 %s 买下并享用了%s%s" % (format_coins(cost), spec["label"], eff_s), spec
    return True, "花了 %s 买下%s，已收入背包" % (format_coins(cost), spec["label"]), spec


# ------------------------------------------------------------------ 出售回收与跨区特产价差
def _infer_item_meta(item):
    label = str(item.get("label") or "")
    st = item.get("state") or {}
    cat = _CATALOG_BY_LABEL.get(label)
    base_price = int(st.get("base_price") or (cat["price"] if cat else 0))
    if base_price <= 0:
        kind = item.get("kind") or "misc"
        base_price = {"food": 160, "drink": 360, "book": 900, "tool": 1200, "weapon": 1600}.get(kind, 300)
    origin = st.get("origin_region") or (cat["origin_region"] if cat else "")
    tags = list(st.get("tags") or (cat.get("tags") if cat else []))
    return base_price, origin, tags


def sell_quote(world, item, place=None):
    """计算一件背包物品在当前地点的收购价（拉平跨区差价为温和微利，主要靠节日/随机行情与自产农渔矿获利）。"""
    loc = place or world.here_place()
    reg = effects_mod.region_of_place(loc)
    base_price, origin, tags = _infer_item_meta(item)
    standing = int((world.d.get("factions") or {}).get(reg, 0))
    prosp = effects_mod.region_stat(world, reg, "prosperity")
    env_f, env_note = _env_demand_factor(world, reg, tags)

    is_produced = (origin == "自产") or (item.get("kind") in ("crop", "fruit", "fish", "ore"))
    cross_region = bool(origin and origin != "自产" and origin != reg)
    mkt = ensure_market(world)
    lbl = str(item.get("label") or "")
    sold_same = int((mkt.get("sold_by_label") or {}).get(lbl, 0))

    if is_produced:
        # 农田/果园/鱼塘/矿产自产物资：按市价收购，吃节日与随机行情加成
        mul = 0.96 + (0.06 if standing >= 20 else 0.0)
        mul = min(1.38, round(mul * env_f, 2))
        reason = "新鲜自产物资收购%s" % (("（" + env_note + "）") if env_note else "")
    elif cross_region and sold_same < MAX_DAILY_SAME_SELL:
        # 拉平后的温和跨区微利（1.04x~1.12x），叠加节日/行情事件最高 1.28x，杜绝无脑跑图暴利
        mul = 1.04 + (0.04 if prosp >= 45 else 0.02) + (0.04 if standing >= 20 else 0.0)
        mul = min(1.28, round(mul * env_f, 2))
        reason = "异地特产微利转手（原产：%s%s）" % (origin, ("，" + env_note) if env_note else "")
    elif cross_region:
        mul = 0.72 + (0.06 if standing >= 20 else 0.0)
        mul = min(0.84, round(mul * env_f, 2))
        reason = "同类特产今日已趋饱和，按常规回收"
    else:
        mul = 0.62 + (0.12 if standing >= 30 else (0.06 if standing >= 12 else 0.0))
        mul = min(0.86, round(mul * env_f, 2))
        reason = "当地常规回收%s" % (("（" + env_note + "）") if env_note else "")

    price = max(20, int(round(base_price * mul)))
    return {
        "price": price,
        "base_price": base_price,
        "cross_region": cross_region,
        "is_produced": is_produced,
        "origin_region": origin,
        "target_region": reg,
        "reason": reason,
    }


def sell_item(world, query, place=None):
    """出售玩家背包中的一件物品（含每日总抛售与同品限售防刷钱限制）。"""
    q = str(query or "").strip()
    if not q:
        return False, "请指明要出售的物品名，例如：/sell 河童巧制小齿轮", {}
    me = world.actor(world.player)
    if not me:
        return False, "玩家不在世界里", {}
    mkt = ensure_market(world)
    if int(mkt.get("sold_today", 0)) >= MAX_DAILY_SELL:
        return False, "今日市集收购名额已满（每日上限 %d 件），明天再来出手吧。" % MAX_DAILY_SELL, {}

    items = me.get("items") or []
    idx = -1
    for i, it in enumerate(items):
        lbl = str(it.get("label") or "")
        if q == lbl or q in lbl:
            idx = i
            break
    if idx < 0:
        return False, "你身上没有「%s」可以出售。" % q, {}

    item = items[idx]
    lbl = str(item.get("label") or "")
    sold_same = int((mkt.get("sold_by_label") or {}).get(lbl, 0))
    if sold_same >= MAX_DAILY_SAME_SELL:
        return False, "「%s」今天已经出手 %d 件了，掌柜摆手表示暂时收不下更多。" % (lbl, MAX_DAILY_SAME_SELL), {}

    quote = sell_quote(world, item, place=place)
    items.pop(idx)
    price = int(quote["price"])
    mkt["sold_today"] = int(mkt.get("sold_today", 0)) + 1
    sb = mkt.setdefault("sold_by_label", {})
    sb[lbl] = sold_same + 1
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": price}, source="sell")
    if quote["cross_region"]:
        cs_key = "%s|%s" % (quote["target_region"], lbl)
        cs_map = mkt.setdefault("cross_sold", {})
        cs_map[cs_key] = int(cs_map.get(cs_key, 0)) + 1
        effects_mod.apply_effect(world, {"kind": "region", "region": quote["target_region"], "stat": "prosperity", "delta": 1}, source="sell")
    world.add_fact("%s在%s以 %s 售出了「%s」（%s）" % (
        world.player, quote["target_region"], format_coins(price), lbl, quote["reason"]),
        visible=0.25, kind="sell")
    return True, "售出「%s」获得 %s（%s｜今日已售 %d/%d）" % (
        lbl, format_coins(price), quote["reason"], mkt["sold_today"], MAX_DAILY_SELL), quote


# ------------------------------------------------------------------ 零工委托（非经营玩家的外快通道，含身份防 OOC 与每日上限）
_OWNER_DUTY_BY_REGION = {
    "博丽神社": {"id": "owner_shrine_duty", "label": "巡检神社结界与整理赛钱箱", "minutes": 60, "pay": 260, "body": -5, "faction": 4},
    "红魔馆": {"id": "owner_mansion_duty", "label": "巡视红魔馆馆务与审阅茶会账目", "minutes": 60, "pay": 0, "body": -4, "faction": 4, "treasury": 650},
    "白玉楼": {"id": "owner_hakugyokurou_duty", "label": "巡视白玉楼庭院与筹划赏樱事务", "minutes": 60, "pay": 0, "body": -4, "faction": 4, "treasury": 520},
    "永远亭": {"id": "owner_eientei_duty", "label": "检视永远亭药材库与诊务记录", "minutes": 60, "pay": 0, "body": -4, "faction": 4, "treasury": 580},
    "守矢神社": {"id": "owner_moriya_duty", "label": "主持守矢神社山巅祈福与信仰统计", "minutes": 60, "pay": 0, "body": -4, "faction": 4, "treasury": 540},
    "地底旧都": {"id": "owner_chireiden_duty", "label": "巡查地灵殿与旧都往来事务", "minutes": 60, "pay": 0, "body": -4, "faction": 4, "treasury": 520},
}


def _is_region_leader_or_host(world, reg):
    player = getattr(world, "player", "")
    if reg == "博丽神社" and player == "博丽灵梦":
        return True, None
    try:
        from core import groups as _grp
        gid, g, role = _grp.group_of_actor(world, player)
        if role == "leader" and g and g.get("region") == reg:
            return True, gid
    except Exception:
        pass
    return False, None


def list_odd_jobs(world, place=None):
    loc = place or world.here_place()
    reg = effects_mod.region_of_place(loc)
    is_host, _ = _is_region_leader_or_host(world, reg)
    if is_host and reg in _OWNER_DUTY_BY_REGION:
        return [dict(_OWNER_DUTY_BY_REGION[reg])]
    return list(ODD_JOBS.get(reg) or ODD_JOBS["人间之里"])


def do_odd_job(world, query="", place=None):
    mkt = ensure_market(world)
    if int(mkt.get("jobs_today", 0)) >= MAX_DAILY_JOBS:
        return False, "今天已经忙活完 %d 趟差事了，歇口气明天再接吧。" % MAX_DAILY_JOBS, {}
    jobs = list_odd_jobs(world, place=place)
    q = str(query or "").strip()
    chosen = jobs[0] if not q else None
    if chosen is None:
        for j in jobs:
            if q == j["id"] or q in j["label"]:
                chosen = j
                break
    if not chosen:
        return False, "这里没有找到对应的零工「%s」。" % q, {}
    loc = place or world.here_place()
    reg = effects_mod.region_of_place(loc)
    _, leader_gid = _is_region_leader_or_host(world, reg)
    if hasattr(world, "advance"):
        world.advance(int(chosen.get("minutes", 60)))
    mkt["jobs_today"] = int(mkt.get("jobs_today", 0)) + 1
    pay = int(chosen.get("pay", 0))
    if pay > 0:
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": pay}, source="odd_job")
    t_inc = int(chosen.get("treasury", 0))
    if t_inc > 0 and leader_gid:
        grp = (world.d.get("groups") or {}).get(leader_gid)
        if grp is not None:
            grp["treasury"] = int(grp.get("treasury", 0)) + t_inc
    if chosen.get("body"):
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": int(chosen["body"])}, source="odd_job")
    if chosen.get("faction"):
        effects_mod.apply_effect(world, {"kind": "faction", "region": reg, "delta": int(chosen["faction"])}, source="odd_job")
    if t_inc > 0 and leader_gid:
        world.add_fact("%s完成了「%s」，为公库整理入账 %s" % (world.player, chosen["label"], format_coins(t_inc)),
                       visible=0.3, kind="odd_job")
        return True, "完成「%s」（耗时 %d 分钟），公库入账 %s，%s声望 +%d。" % (
            chosen["label"], int(chosen["minutes"]), format_coins(t_inc), reg, int(chosen.get("faction", 0))), chosen
    world.add_fact("%s在%s做了一趟零工「%s」，赚到 %s" % (world.player, reg, chosen["label"], format_coins(pay)),
                   visible=0.3, kind="odd_job")
    return True, "完成「%s」（耗时 %d 分钟），获得 %s，%s声望 +%d。" % (
        chosen["label"], int(chosen["minutes"]), format_coins(pay), reg, int(chosen.get("faction", 0))), chosen
