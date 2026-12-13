# -*- coding: utf-8 -*-
"""play/core/homestead.py —— 幻想乡田园与采集经营系统（农田 / 果园 / 鱼塘 / 矿产）。

设计原则：
- 农田（farm）：默认赠 1 块起步菜地（可扩至 4 块），播种→浇水（雨天免浇）→跨日成熟→收获，应季增产；
- 果园（orchard）：开辟后可种多年生果树（最多 3 棵），成熟后每 2 天循环结果，免反复重种；
- 鱼塘（pond）：修筑后可投放鱼苗（含八目鳗、雾湖冰鱼、岩鱼、灵泉锦鲤），投喂加速成长，鲜鱼可直供餐厅；
- 矿产（mine）：每日可亲自勘探采矿（每日上限 2 次，防刷），也可修建私人矿井每日自动出矿，直供工坊或市集；
- 所有产出真实进入背包，可食用、送礼、看行情在市集出售，或通过 /biz stock 投入自家店铺做招牌原料。
"""

from core import effects as effects_mod
from core import economy as economy_mod

# ------------------------------------------------------------------ 农田作物目录
CROPS = {
    "rice": {
        "id": "rice", "label": "幻想稻米", "seed_cost": 90, "grow_days": 2,
        "base_price": 260, "best_seasons": ("summer", "autumn"),
        "tags": ["农产", "主食"], "satiety": 18, "mood": 2,
    },
    "soba": {
        "id": "soba", "label": "山麓荞麦", "seed_cost": 110, "grow_days": 2,
        "base_price": 300, "best_seasons": ("autumn", "winter"),
        "tags": ["农产", "主食", "热食"], "satiety": 20, "body": 6,
    },
    "herb": {
        "id": "herb", "label": "竹林药草", "seed_cost": 140, "grow_days": 2,
        "base_price": 380, "best_seasons": ("spring", "summer"),
        "tags": ["药", "药草", "农产"], "body": 14, "spirit": 6,
    },
    "strawberry": {
        "id": "strawberry", "label": "红雾甜莓", "seed_cost": 130, "grow_days": 2,
        "base_price": 360, "best_seasons": ("spring", "summer"),
        "tags": ["甜点", "水果", "农产"], "satiety": 14, "mood": 5,
    },
    "tea_leaf": {
        "id": "tea_leaf", "label": "雾峰嫩茶", "seed_cost": 160, "grow_days": 3,
        "base_price": 460, "best_seasons": ("spring", "autumn"),
        "tags": ["茶", "红茶", "农产"], "spirit": 10, "mood": 4,
    },
    "mushroom": {
        "id": "mushroom", "label": "魔法林幻蕈", "seed_cost": 180, "grow_days": 3,
        "base_price": 500, "best_seasons": ("autumn", "summer"),
        "tags": ["美食", "农产", "新奇"], "satiety": 18, "spirit": 8,
    },
}

# ------------------------------------------------------------------ 果园多年生果树目录
TREES = {
    "persimmon": {
        "id": "persimmon", "label": "妖怪山甜柿", "tree_name": "甜柿树",
        "sapling_cost": 450, "grow_days": 2, "regrow_days": 2,
        "base_price": 380, "best_seasons": ("autumn",),
        "tags": ["水果", "点心"], "satiety": 16, "mood": 4,
    },
    "apple": {
        "id": "apple", "label": "红魔红苹果", "tree_name": "红苹果树",
        "sapling_cost": 520, "grow_days": 2, "regrow_days": 2,
        "base_price": 420, "best_seasons": ("autumn", "winter"),
        "tags": ["水果", "甜点", "洋点心"], "satiety": 16, "mood": 5,
    },
    "sakura_fruit": {
        "id": "sakura_fruit", "label": "白玉樱果", "tree_name": "樱果树",
        "sapling_cost": 620, "grow_days": 3, "regrow_days": 2,
        "base_price": 480, "best_seasons": ("spring",),
        "tags": ["水果", "甜点", "樱"], "satiety": 18, "mood": 6,
    },
    "peach": {
        "id": "peach", "label": "天界仙桃", "tree_name": "仙桃树",
        "sapling_cost": 850, "grow_days": 3, "regrow_days": 2,
        "base_price": 600, "best_seasons": ("summer", "spring"),
        "tags": ["水果", "甜点", "雅物"], "satiety": 20, "spirit": 10, "mood": 6,
    },
}

# ------------------------------------------------------------------ 鱼塘鱼苗目录
FISH_SPECIES = {
    "carp": {
        "id": "carp", "label": "玄武溪岩鱼", "fry_cost": 120, "grow_days": 2,
        "base_price": 360, "tags": ["鲜鱼", "水产", "热食"], "satiety": 22, "body": 6,
    },
    "ice_fish": {
        "id": "ice_fish", "label": "雾湖冰鱼", "fry_cost": 150, "grow_days": 2,
        "base_price": 430, "tags": ["鲜鱼", "水产", "点心"], "satiety": 18, "mood": 5,
    },
    "lamprey": {
        "id": "lamprey", "label": "鲜活八目鳗", "fry_cost": 180, "grow_days": 2,
        "base_price": 500, "tags": ["鲜鱼", "水产", "美食"], "satiety": 26, "body": 8,
    },
    "spirit_koi": {
        "id": "spirit_koi", "label": "灵泉锦鲤", "fry_cost": 280, "grow_days": 3,
        "base_price": 740, "tags": ["鲜鱼", "水产", "雅物"], "spirit": 12, "mood": 6,
    },
}

# ------------------------------------------------------------------ 矿产目录
ORES = (
    {"id": "copper_ore", "label": "赤铜矿石", "base_price": 320, "weight": 40, "tags": ["矿石", "机械"]},
    {"id": "magic_crystal", "label": "魔力结晶", "base_price": 560, "weight": 30, "tags": ["矿石", "新奇", "雅物"]},
    {"id": "obsidian", "label": "地底黑曜石", "base_price": 660, "weight": 20, "tags": ["矿石", "新奇"]},
    {"id": "kappa_alloy", "label": "河童精钢锭", "base_price": 820, "weight": 10, "tags": ["矿石", "机械", "外界"]},
)

RICH_MINE_PLACES = ("妖怪之山", "玄武涧", "地底", "旧都", "地灵殿", "灼热地狱", "魔法森林", "迷途竹林")

BUILD_COSTS = {
    "farm": {"label": "扩建农田地块", "cost": 1200, "max": 4},
    "orchard": {"label": "开辟果园", "cost": 2200, "max": 3},
    "pond": {"label": "修筑鱼塘", "cost": 2500, "max": 2},
    "mine": {"label": "搭建私人矿井", "cost": 4000, "max": 1},
}

MAX_DAILY_MINE = 3


def ensure_homestead(world):
    """确保田园经营数据结构存在（幂等；初始无赠送农田，需自行开垦）。"""
    cur_day = int(getattr(world, "day", 1) or 1)
    hs = world.d.setdefault("homestead", {})
    if not isinstance(hs.get("plots"), list):
        hs["plots"] = []
    hs.setdefault("orchard_slots", 0)
    hs.setdefault("trees", [])
    hs.setdefault("pond_slots", 0)
    hs.setdefault("ponds", [])
    hs.setdefault("mine_shaft", False)
    hs.setdefault("mine_day", cur_day)
    hs.setdefault("mined_today", 0)
    hs.setdefault("mine_cache", [])
    hs.setdefault("last_tick_day", cur_day)
    hs.setdefault("total_harvests", 0)
    return hs


def _match_catalog(catalog, query):
    q = str(query or "").strip().lower()
    if not q:
        return None
    if q in catalog:
        return catalog[q]
    for k, v in catalog.items():
        if q in k or q in v["label"] or q in v.get("tree_name", ""):
            return v
    return None


def _add_produce_item(world, label, kind, base_price, tags, extra_state=None, quality=1):
    me = world.actor(world.player)
    if not me:
        return
    final_label = ("特选" + label) if quality >= 2 else label
    final_price = int(round(base_price * (1.25 if quality >= 2 else 1.0)))
    st = {
        "tags": list(tags),
        "base_price": final_price,
        "origin_region": "自产",
        "quality": int(quality),
    }
    if extra_state:
        st.update(extra_state)
    me.setdefault("items", []).append({
        "label": final_label,
        "kind": kind,
        "state": st,
    })
    return final_label


# ------------------------------------------------------------------ 扩建基础设施
def build_facility(world, kind):
    hs = ensure_homestead(world)
    k = str(kind or "").strip().lower()
    alias = {"农田": "farm", "田": "farm", "果园": "orchard", "鱼塘": "pond", "矿井": "mine", "矿产": "mine", "矿": "mine"}
    k = alias.get(k, k)
    spec = BUILD_COSTS.get(k)
    if not spec:
        return False, "可选扩建设施：farm(农田 1,200文) / orchard(果园 2,200文) / pond(鱼塘 2,500文) / mine(私人矿井 4,000文)"

    if k == "farm" and len(hs["plots"]) >= spec["max"]:
        return False, "农田已扩建至上限（%d 块）。" % spec["max"]
    if k == "orchard" and int(hs.get("orchard_slots", 0)) >= spec["max"]:
        return False, "果园规模已达上限（%d 棵果树位）。" % spec["max"]
    if k == "pond" and int(hs.get("pond_slots", 0)) >= spec["max"]:
        return False, "鱼塘已达上限（%d 口）。" % spec["max"]
    if k == "mine" and hs.get("mine_shaft"):
        return False, "你已经搭建好私人矿井了（每日自动出矿）。"

    me = world.actor(world.player) or {}
    cost = int(spec["cost"])
    if int(me.get("coins", 0)) < cost:
        return False, "%s需要 %s，你身上只有 %s。" % (
            spec["label"], economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))

    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="homestead")
    if k == "farm":
        hs["plots"].append({"crop": None, "days": 0, "watered_day": 0, "quality": 1})
        msg = "花费 %s 扩建了第 %d 块农田！" % (economy_mod.format_coins(cost), len(hs["plots"]))
    elif k == "orchard":
        hs["orchard_slots"] = int(hs.get("orchard_slots", 0)) + 1
        msg = "花费 %s 开辟了果园新树位（当前 %d 位，可用 /farm orchard <果树> 栽种）。" % (
            economy_mod.format_coins(cost), hs["orchard_slots"])
    elif k == "pond":
        hs["pond_slots"] = int(hs.get("pond_slots", 0)) + 1
        hs["ponds"].append({"fish": None, "days": 0, "fed_day": 0, "quality": 1})
        msg = "花费 %s 修筑了第 %d 口鱼塘（可用 /farm pond <鱼苗> 放养）。" % (
            economy_mod.format_coins(cost), hs["pond_slots"])
    else:
        hs["mine_shaft"] = True
        msg = "花费 %s 搭建了私人矿井！今后每日跨日将自动开采一份矿石存入矿筐（/farm harvest 领取）。" % economy_mod.format_coins(cost)

    world.add_fact("%s花费 %s 完成了「%s」" % (world.player, economy_mod.format_coins(cost), spec["label"]),
                   visible=0.45, kind="homestead")
    return True, msg


# ------------------------------------------------------------------ 农田操作
def plant_crop(world, query):
    hs = ensure_homestead(world)
    if not hs["plots"]:
        return False, "你还没有开垦农田，先用 /farm build farm（1,200 文）开垦第一块农田吧。"
    spec = _match_catalog(CROPS, query)
    if not spec:
        names = "、".join("%s(%s,%d文)" % (c["label"], c["id"], c["seed_cost"]) for c in CROPS.values())
        return False, "未找到作物「%s」，可选：%s" % (query, names)
    empty = next((p for p in hs["plots"] if not p.get("crop")), None)
    if not empty:
        return False, "所有农田（%d 块）都种满了，先收获或用 /farm build farm 扩建吧。" % len(hs["plots"])
    me = world.actor(world.player) or {}
    cost = int(spec["seed_cost"])
    if int(me.get("coins", 0)) < cost:
        return False, "购买%s种子需要 %s，你身上只有 %s。" % (
            spec["label"], economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="homestead")
    empty["crop"] = spec["id"]
    empty["days"] = 0
    empty["watered_day"] = 0
    empty["quality"] = 1
    cal = world.calendar() if hasattr(world, "calendar") else {}
    in_season = cal.get("season_key") in spec.get("best_seasons", ())
    tip = "（正当应季，收成与品质更佳！）" if in_season else ""
    return True, "花费 %s 播下了「%s」种子（预计 %d 天成熟）。%s" % (
        economy_mod.format_coins(cost), spec["label"], spec["grow_days"], tip)


def water_plots(world):
    hs = ensure_homestead(world)
    today = int(getattr(world, "day", 1) or 1)
    targets = [p for p in hs["plots"] if p.get("crop") and int(p.get("watered_day", 0)) < today]
    if not targets:
        return False, "当前没有需要浇水的在种农田。"
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -4}, source="homestead")
    for p in targets:
        p["watered_day"] = today
        p["days"] = int(p.get("days", 0)) + 1
        p["quality"] = min(2, int(p.get("quality", 1)) + 1)
    if hasattr(world, "advance"):
        world.advance(20)
    return True, "你提着木桶给 %d 块农田细心浇水施肥（耗时 20 分钟，体力 -4，生长加速且品质提升为「特选」）。" % len(targets)


# ------------------------------------------------------------------ 果园操作
def plant_tree(world, query):
    hs = ensure_homestead(world)
    slots = int(hs.get("orchard_slots", 0))
    if slots <= 0:
        return False, "你还没有开辟果园，先用 /farm build orchard（2,200 文）开辟果园吧。"
    if len(hs["trees"]) >= slots:
        return False, "果园树位已满（%d/%d），可用 /farm build orchard 扩建。" % (len(hs["trees"]), slots)
    spec = _match_catalog(TREES, query)
    if not spec:
        names = "、".join("%s(%s,%d文)" % (t["tree_name"], t["id"], t["sapling_cost"]) for t in TREES.values())
        return False, "未找到果树「%s」，可选：%s" % (query, names)
    me = world.actor(world.player) or {}
    cost = int(spec["sapling_cost"])
    if int(me.get("coins", 0)) < cost:
        return False, "购买%s苗需要 %s，你身上只有 %s。" % (
            spec["tree_name"], economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="homestead")
    hs["trees"].append({"tree": spec["id"], "days": 0, "mature": False})
    return True, "花费 %s 在果园栽下了「%s」（%d 天挂果，此后每 %d 天循环结果）。" % (
        economy_mod.format_coins(cost), spec["tree_name"], spec["grow_days"], spec["regrow_days"])


# ------------------------------------------------------------------ 鱼塘操作
def stock_pond(world, query):
    hs = ensure_homestead(world)
    if int(hs.get("pond_slots", 0)) <= 0:
        return False, "你还没有修筑鱼塘，先用 /farm build pond（2,500 文）修筑一口鱼塘吧。"
    empty = next((p for p in hs["ponds"] if not p.get("fish")), None)
    if not empty:
        return False, "所有鱼塘都已放养鱼苗，等成熟捕捞或扩建鱼塘吧。"
    spec = _match_catalog(FISH_SPECIES, query)
    if not spec:
        names = "、".join("%s(%s,%d文)" % (f["label"], f["id"], f["fry_cost"]) for f in FISH_SPECIES.values())
        return False, "未找到鱼苗「%s」，可选：%s" % (query, names)
    me = world.actor(world.player) or {}
    cost = int(spec["fry_cost"])
    if int(me.get("coins", 0)) < cost:
        return False, "购买%s鱼苗需要 %s，你身上只有 %s。" % (
            spec["label"], economy_mod.format_coins(cost), economy_mod.format_coins(me.get("coins", 0)))
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="homestead")
    empty["fish"] = spec["id"]
    empty["days"] = 0
    empty["fed_day"] = 0
    empty["quality"] = 1
    return True, "花费 %s 向鱼塘投放了「%s」鱼苗（预计 %d 天可捕捞）。" % (
        economy_mod.format_coins(cost), spec["label"], spec["grow_days"])


def feed_ponds(world):
    hs = ensure_homestead(world)
    today = int(getattr(world, "day", 1) or 1)
    targets = [p for p in hs["ponds"] if p.get("fish") and int(p.get("fed_day", 0)) < today]
    if not targets:
        return False, "当前没有需要投喂的鱼塘。"
    me = world.actor(world.player) or {}
    bait_cost = 40 * len(targets)
    if int(me.get("coins", 0)) < bait_cost:
        return False, "鱼饵需要 %s，你身上文钱不够。" % economy_mod.format_coins(bait_cost)
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -bait_cost}, source="homestead")
    for p in targets:
        p["fed_day"] = today
        p["days"] = int(p.get("days", 0)) + 1
        p["quality"] = min(2, int(p.get("quality", 1)) + 1)
    return True, "花费 %s 给 %d 口鱼塘撒下精制鱼饵，鱼群欢腾抢食（成长加速且品质提升为「特选」）。" % (
        economy_mod.format_coins(bait_cost), len(targets))


# ------------------------------------------------------------------ 矿产勘探与采掘
def _roll_ore(world, rich=False):
    total = sum(o["weight"] + (8 if rich and o["base_price"] >= 560 else 0) for o in ORES)
    r = world.rnd.random() * total
    acc = 0.0
    for o in ORES:
        w = o["weight"] + (8 if rich and o["base_price"] >= 560 else 0)
        acc += w
        if r <= acc:
            return o
    return ORES[0]


def mine_ores(world):
    """亲自勘探采矿（每日限 2 次，耗时 45 分钟、体力 -10，矿脉区域出稀有矿概率更高）。"""
    hs = ensure_homestead(world)
    today = int(getattr(world, "day", 1) or 1)
    if int(hs.get("mine_day", 0)) != today:
        hs["mine_day"] = today
        hs["mined_today"] = 0
    if int(hs.get("mined_today", 0)) >= MAX_DAILY_MINE:
        return False, "今天已经采矿 %d 次了，矿脉需要喘口气，明天再来吧。" % MAX_DAILY_MINE
    me = world.actor(world.player) or {}
    if int(me.get("body", 0)) < 12:
        return False, "你现在体力不足（至少需要 12 点），先吃点东西或歇一会儿再去采矿吧。"

    place = world.here_place()
    rich = any(k in place for k in RICH_MINE_PLACES)
    if hasattr(world, "advance"):
        world.advance(45)
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -10}, source="homestead")
    hs["mined_today"] = int(hs.get("mined_today", 0)) + 1
    ore = _roll_ore(world, rich=rich)
    quality = 2 if (rich and world.rnd.random() < 0.35) else 1
    lbl = _add_produce_item(world, ore["label"], "ore", ore["base_price"], ore["tags"], quality=quality)
    hs["total_harvests"] = int(hs.get("total_harvests", 0)) + 1
    world.add_fact("%s在%s勘探采掘，挖到了「%s」" % (world.player, place, lbl), visible=0.3, kind="homestead")
    tip = "（此地矿脉富集！）" if rich else "（去妖怪之山或地底矿脉更容易挖到稀有矿石）"
    return True, "你在%s挥镐采掘 45 分钟（体力 -10），收获「%s」已收入背包（今日采矿 %d/%d）。%s" % (
        place, lbl, hs["mined_today"], MAX_DAILY_MINE, tip)


# ------------------------------------------------------------------ 一键收获（农田 + 果园 + 鱼塘 + 矿井）
def harvest_all(world):
    """一次性收获所有已成熟的农田、果园、鱼塘产出与私人矿井积攒的矿石。"""
    hs = ensure_homestead(world)
    cal = world.calendar() if hasattr(world, "calendar") else {}
    season_key = cal.get("season_key", "spring")
    gained = []

    # 1. 农田
    for p in hs["plots"]:
        cid = p.get("crop")
        if not cid or cid not in CROPS:
            continue
        spec = CROPS[cid]
        if int(p.get("days", 0)) >= int(spec["grow_days"]):
            in_season = season_key in spec.get("best_seasons", ())
            q = 2 if (int(p.get("quality", 1)) >= 2 or in_season) else 1
            qty = 2 if (in_season and int(p.get("quality", 1)) >= 2) else 1
            for _ in range(qty):
                lbl = _add_produce_item(
                    world, spec["label"], "crop", spec["base_price"], spec["tags"],
                    extra_state={k: spec[k] for k in ("satiety", "mood", "body", "spirit") if k in spec},
                    quality=q,
                )
                gained.append(lbl)
            p["crop"] = None
            p["days"] = 0
            p["watered_day"] = 0
            p["quality"] = 1

    # 2. 果园（多年生循环结果）
    for t in hs["trees"]:
        tid = t.get("tree")
        if not tid or tid not in TREES:
            continue
        spec = TREES[tid]
        need = int(spec["regrow_days"] if t.get("mature") else spec["grow_days"])
        if int(t.get("days", 0)) >= need:
            in_season = season_key in spec.get("best_seasons", ())
            q = 2 if in_season else 1
            lbl = _add_produce_item(
                world, spec["label"], "fruit", spec["base_price"], spec["tags"],
                extra_state={k: spec[k] for k in ("satiety", "mood", "body", "spirit") if k in spec},
                quality=q,
            )
            gained.append(lbl)
            t["mature"] = True
            t["days"] = 0

    # 3. 鱼塘
    for p in hs["ponds"]:
        fid = p.get("fish")
        if not fid or fid not in FISH_SPECIES:
            continue
        spec = FISH_SPECIES[fid]
        if int(p.get("days", 0)) >= int(spec["grow_days"]):
            q = int(p.get("quality", 1))
            lbl = _add_produce_item(
                world, spec["label"], "fish", spec["base_price"], spec["tags"],
                extra_state={k: spec[k] for k in ("satiety", "mood", "body", "spirit") if k in spec},
                quality=q,
            )
            gained.append(lbl)
            p["fish"] = None
            p["days"] = 0
            p["fed_day"] = 0
            p["quality"] = 1

    # 4. 私人矿井缓存
    cache = list(hs.get("mine_cache") or [])
    if cache:
        for oid in cache:
            ore = next((o for o in ORES if o["id"] == oid), ORES[0])
            lbl = _add_produce_item(world, ore["label"], "ore", ore["base_price"], ore["tags"], quality=1)
            gained.append(lbl)
        hs["mine_cache"] = []

    if not gained:
        return False, "眼下还没有成熟的作物、鲜果、成鱼或待领矿石。"

    hs["total_harvests"] = int(hs.get("total_harvests", 0)) + len(gained)
    effects_mod.apply_effect(world, {"kind": "stat", "stat": "mood", "delta": min(8, 2 + len(gained))}, source="homestead")
    world.add_fact("%s收获了一批新鲜田园物产：%s" % (world.player, "、".join(gained[:5])), visible=0.35, kind="homestead")
    return True, "丰收啦！获得：%s（已收入背包，可吃/送礼/看行情 /sell 出售/或 /biz stock 供给自家店铺）。" % "、".join(gained)


# ------------------------------------------------------------------ 跨日推进生长
def tick_daily_homestead(world, current_day=None):
    """跨日推进农田/果园/鱼塘成长与私人矿井自动出矿，返回简明晨报列表。"""
    day = int(current_day if current_day is not None else (getattr(world, "day", 1) or 1))
    hs = ensure_homestead(world)
    last_d = int(hs.get("last_tick_day") or day)
    if day <= last_d:
        return []
    days_due = min(7, day - last_d)
    hs["last_tick_day"] = day
    hs["mine_day"] = day
    hs["mined_today"] = 0

    w_label = str((world.weather() if hasattr(world, "weather") else {}).get("label") or "")
    rainy = any(k in w_label for k in ("雨", "雪"))
    ready_notes = []

    for p in hs["plots"]:
        cid = p.get("crop")
        if cid and cid in CROPS:
            p["days"] = int(p.get("days", 0)) + days_due
            if rainy:
                p["watered_day"] = day
            if p["days"] >= int(CROPS[cid]["grow_days"]):
                ready_notes.append(CROPS[cid]["label"])

    for t in hs["trees"]:
        tid = t.get("tree")
        if tid and tid in TREES:
            t["days"] = int(t.get("days", 0)) + days_due
            need = int(TREES[tid]["regrow_days"] if t.get("mature") else TREES[tid]["grow_days"])
            if t["days"] >= need:
                ready_notes.append(TREES[tid]["label"])

    for p in hs["ponds"]:
        fid = p.get("fish")
        if fid and fid in FISH_SPECIES:
            p["days"] = int(p.get("days", 0)) + days_due
            if p["days"] >= int(FISH_SPECIES[fid]["grow_days"]):
                ready_notes.append(FISH_SPECIES[fid]["label"])

    if hs.get("mine_shaft"):
        cache = hs.setdefault("mine_cache", [])
        for _ in range(days_due):
            if len(cache) < 6:
                ore = _roll_ore(world, rich=True)
                cache.append(ore["id"])
        if cache:
            ready_notes.append("矿井出矿×%d" % len(cache))

    if not ready_notes:
        return []
    rain_s = "（今日细雨自动润田）" if rainy else ""
    return ["【田园晨报】%s 可收获：%s（用 /farm harvest 一键收取）" % (rain_s, "、".join(ready_notes[:6]))]


# ------------------------------------------------------------------ 面板展示
def detail_lines(world):
    hs = ensure_homestead(world)
    out = ["══ 幻想乡田园与采集 ══"]
    # 农田
    if not hs["plots"]:
        out.append("· 农田（0/4 块）：尚未开垦（/farm build farm，1,200 文）")
    else:
        p_bits = []
        for i, p in enumerate(hs["plots"], 1):
            cid = p.get("crop")
            if not cid or cid not in CROPS:
                p_bits.append("田#%d:空地" % i)
            else:
                sp = CROPS[cid]
                st = "★可收获" if int(p.get("days", 0)) >= sp["grow_days"] else ("%d/%d天" % (int(p.get("days", 0)), sp["grow_days"]))
                q = "·特选" if int(p.get("quality", 1)) >= 2 else ""
                p_bits.append("田#%d:%s(%s%s)" % (i, sp["label"], st, q))
        out.append("· 农田（%d/4 块）：%s" % (len(hs["plots"]), "｜".join(p_bits)))
    # 果园
    oslots = int(hs.get("orchard_slots", 0))
    if oslots <= 0:
        out.append("· 果园：未开辟（/farm build orchard，2,200 文）")
    else:
        t_bits = []
        for t in hs["trees"]:
            sp = TREES.get(t.get("tree"))
            if sp:
                need = sp["regrow_days"] if t.get("mature") else sp["grow_days"]
                st = "★可采摘" if int(t.get("days", 0)) >= need else ("%d/%d天" % (int(t.get("days", 0)), need))
                t_bits.append("%s(%s)" % (sp["tree_name"], st))
        out.append("· 果园（%d/%d 树位）：%s" % (len(hs["trees"]), oslots, "｜".join(t_bits) or "空位待栽"))
    # 鱼塘
    pslots = int(hs.get("pond_slots", 0))
    if pslots <= 0:
        out.append("· 鱼塘：未修筑（/farm build pond，2,500 文）")
    else:
        f_bits = []
        for i, p in enumerate(hs["ponds"], 1):
            fid = p.get("fish")
            if not fid or fid not in FISH_SPECIES:
                f_bits.append("塘#%d:空塘" % i)
            else:
                sp = FISH_SPECIES[fid]
                st = "★可捕捞" if int(p.get("days", 0)) >= sp["grow_days"] else ("%d/%d天" % (int(p.get("days", 0)), sp["grow_days"]))
                f_bits.append("塘#%d:%s(%s)" % (i, sp["label"], st))
        out.append("· 鱼塘（%d/%d 口）：%s" % (len(hs["ponds"]), pslots, "｜".join(f_bits)))
    # 矿产
    shaft_s = ("已建私人矿井（待领矿石 %d 份）" % len(hs.get("mine_cache") or [])) if hs.get("mine_shaft") else "未建私人矿井（/farm build mine，4,000 文）"
    out.append("· 矿产：今日勘探 %d/%d 次｜%s" % (int(hs.get("mined_today", 0)), MAX_DAILY_MINE, shaft_s))
    out.append("指令：/farm plant <稻米/荞麦/药草/甜莓/嫩茶/幻蕈> | water | orchard <果树> | pond <八目鳗/冰鱼/岩鱼/锦鲤> | feed | mine | harvest | build <farm|orchard|pond|mine>")
    return out
