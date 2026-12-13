# -*- coding: utf-8 -*-
"""从 map.json / routines6.json 生成一份可玩的完整世界数据 playdata_world.json。

    python play/make_world.py

- 地点：map.json 的 44 个节点全部保留，给主要地点手工划了子区域，其余用一个「开阔地」。
- 路网：map.json 的 roads（步行分钟）直接搬过来，互不相连的飞地按 unknown_minutes 接到人类村落。
- 人物：routines6.json 的 139 人，按日程的 act 关键词分配到子区域。
- 物体：主要子区域手工摆，其余按室内/室外给默认物件。
"""
import io
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAP = os.path.join(ROOT, "map.json")
ROUTINES = os.path.join(ROOT, "routines6.json")
OUT = os.path.join(HERE, "playdata_world.json")


# ---------------------------------------------------------------- 角色卡
CARD_LIB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))),
                        "data", "cards-all.jsonl")


def _norm_name(s):
    s = re.sub(r"[（(][^)）]*[)）]", "", s or "")
    return re.sub(r"[\s·・:：]", "", s).lower()


def load_cards():
    """读 cards-all.jsonl，返回 (按原名, 按归一化名的索引)。缺文件就空着。"""
    cards, index = {}, {}
    try:
        with io.open(CARD_LIB, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                c = json.loads(line)
                if c.get("name"):
                    cards[c["name"]] = c
                for nm in [c.get("name"), c.get("name_plain")] + list(c.get("aliases") or []):
                    if nm:
                        index.setdefault(_norm_name(nm), c)
    except OSError:
        pass
    return cards, index


def card_of(name, cards, index):
    c = cards.get(name) or index.get(_norm_name(name))
    if c:
        return c
    # 一两个字对不上（斯卡雷特/斯卡蕾特 之类）：按前四个字唯一匹配
    key = _norm_name(name)[:4]
    hits = {id(v): v for k, v in index.items() if k.startswith(key)}
    return next(iter(hits.values())) if len(hits) == 1 else None


def card_fields(card):
    """从角色卡抽出显示用字段：种族、职业、能力、一句话人设、身份。"""
    if not card:
        return "", "", "", "幻想乡的居民", "居民"
    race = ((card.get("race") or [{}])[0] or {}).get("text") or ""
    job = ((card.get("job") or [{}])[0] or {}).get("text") or ""
    ab = ""
    for v in card.get("ability_variants") or []:
        t = (v or {}).get("text") or ""
        if t:
            ab = t
            break
    ab = re.sub(r"[（(][^)）]*[)）]", "", ab)
    ab = ab.replace("主要拥有", "").replace("程度的能力", "").strip("，, ")
    desc = (card.get("desc") or "").replace("新作角色。", "").strip()
    parts = []
    for x in (race, job):
        if x and x not in parts:
            parts.append(x)
    ident = "·".join(parts)
    if not desc:
        desc = (race + "的居民") if race else "幻想乡的居民"
    return race, job, ab, desc, ident


CARDS, CARD_INDEX = load_cards()

try:
    SPELLS = json.load(io.open(os.path.join(HERE, "spellcards.json"), encoding="utf-8"))
except (OSError, ValueError):
    SPELLS = {}
SPELLS = {k: v for k, v in SPELLS.items() if not k.startswith("_") and isinstance(v, list)}


def starter_items(extra, name):
    """每人身上带一点自己的东西（标签决定）。"""
    tags = extra.get("tags") or []
    if "巫女" in tags:
        return [{"label": "御币", "kind": "tool", "state": {}},
                {"label": "符纸", "kind": "paper", "state": {"left": 5}}]
    if "魔法使" in tags:
        return [{"label": "迷你八卦炉", "kind": "tool", "state": {}},
                {"label": "蘑菇干", "kind": "food", "state": {"left": 1}}]
    if "女仆" in tags:
        return [{"label": "银怀表", "kind": "tool", "state": {}},
                {"label": "手帕", "kind": "cloth", "state": {}}]
    if "妖怪" in tags or "妖精" in tags:
        return [{"label": "小布袋", "kind": "bag", "state": {}}]
    return [{"label": "手帕", "kind": "cloth", "state": {}}]


def actor_extra(name):
    """种族/职业/能力/人设/身份，以及按能力派生的行动标签。"""
    card = card_of(name, CARDS, CARD_INDEX)
    race, job, ab, desc, ident = card_fields(card)
    tags = [x for x in (race, job) if x] or ["乡民"]
    if "飞行" in ab or "飞翔" in ab or "飞" in ab:
        tags.append("飞行")
    if "瞬移" in ab or "瞬间移动" in ab:
        tags.append("瞬移")
    aliases = list(card.get("aliases") or []) if card else []
    debut = (card.get("debut_work") or "") if card else ""
    resi = ""
    for r in (card.get("residence") or []) if card else []:
        if (r or {}).get("loc"):
            resi = r["loc"] + ("（" + r["role"] + "）" if r.get("role") else "")
            break
    return {"race": race, "job": job, "ability": ab, "desc": desc,
            "identity": ident, "tags": tags, "aliases": aliases,
            "debut": debut, "residence_text": resi,
            "spells": list(SPELLS.get(name) or [])}


# ---------------------------------------------------------------- 子区域
# 地点 -> [(子区域, 宽, 高), ...]；第一个是入口
SUBS = {
    "博丽神社": [("境内", 24, 16), ("廊下", 8, 4), ("仓库", 6, 6)],
    "人类村落": [("广场", 20, 14), ("集市", 14, 10), ("村口", 8, 6), ("水井旁", 6, 6)],
    "寺子屋": [("教室", 14, 10), ("廊下", 10, 4)],
    "铃奈庵": [("店内", 10, 8), ("后屋", 6, 6)],
    "稗田邸": [("客厅", 12, 10), ("书房", 10, 8), ("庭院", 12, 10)],
    "鲵吞亭": [("厅堂", 14, 10), ("后厨", 8, 8)],
    "香霖堂": [("店面", 12, 10), ("仓库", 8, 8)],
    "命莲寺": [("本堂", 14, 12), ("墓地", 16, 12)],
    "神灵庙": [("本殿", 14, 12), ("庭院", 12, 10)],
    "红魔馆": [("大门", 8, 6), ("门厅", 12, 8), ("大厅", 20, 14), ("走廊", 26, 4),
               ("图书馆", 20, 16), ("地下书库", 14, 12), ("大小姐的卧室", 14, 12),
               ("地下室", 12, 10), ("钟楼", 8, 8)],
    "白玉楼": [("走廊", 16, 6), ("客厅", 12, 10), ("庭院", 14, 12), ("藏书房", 10, 8)],
    "永远亭": [("诊室", 12, 10), ("药房", 10, 8), ("庭院", 12, 10), ("病房", 10, 8)],
    "守矢神社": [("境内", 20, 14), ("大殿", 12, 10)],
    "妖怪之山": [("山脚", 18, 12), ("山道", 12, 12)],
    "雾之湖": [("湖畔", 20, 14), ("冰面", 14, 10)],
    "魔法森林": [("林间小路", 18, 12), ("空地", 12, 12)],
    "雾雨邸": [("客厅", 10, 8), ("房间", 8, 8)],
    "玛格特洛依德邸": [("工房", 12, 10), ("里屋", 8, 8)],
    "旧都": [("街道", 18, 12), ("酒馆", 12, 10)],
    "地灵殿": [("殿内", 14, 12), ("回廊", 16, 6)],
    "中有之道": [("渡口", 16, 10), ("河岸", 10, 10)],
    "三途川": [("河岸", 16, 10), ("渡船", 10, 6)],
    "彼岸": [("花海", 18, 12), ("河岸", 14, 10)],
    "太阳花田": [("花田", 20, 14), ("小屋", 8, 6)],
    "天界": [("云上平台", 16, 12), ("天界庭院", 14, 10)],
    "辉针城": [("城下", 14, 12), ("城中", 12, 10)],
    "月之都": [("月面", 16, 12), ("宫殿外", 14, 10)],
    "魔界": [("入口", 12, 10), ("荒野", 16, 12)],
    "幻想乡上空": [("云海", 16, 12), ("高天", 18, 14)],
    "妖怪兽道": [("兽道", 16, 10), ("岔路口", 8, 8)],
    "玄武涧": [("溪谷", 16, 12), ("岩上", 10, 8)],
    "九天瀑布": [("瀑布", 14, 12), ("崖边", 10, 8)],
    "无名之丘": [("丘顶", 14, 10), ("花丛", 12, 10)],
    "再思之道": [("小道", 14, 10), ("树下", 8, 6)],
    "赛之河原": [("石滩", 16, 10), ("石堆", 10, 8)],
    "幽明结界": [("结界口", 12, 10), ("结界内", 12, 10)],
    "冥界": [("冥界原野", 16, 12), ("白玉楼前", 16, 12), ("阶梯", 8, 6)],
    "命莲寺墓地": [("墓地", 14, 12), ("墓碑间", 12, 10)],
    "后户之国": [("里", 14, 14)],
    "迷途竹林": [("竹林小径", 18, 12), ("竹屋", 8, 6)],
    "虹龙洞": [("洞口", 14, 12), ("洞内", 14, 10)],
    "妖怪狸森林": [("林间", 14, 12), ("空地", 10, 8)],
    "间歇泉": [("泉边", 14, 10), ("温泉", 10, 8)],
    "幻想风穴": [("风穴口", 12, 10), ("洞内", 12, 8)],
    "梦境世界": [("梦境", 16, 12), ("梦的岔路", 10, 8)],
    "旧地狱": [("街口", 12, 10), ("焦土", 16, 12)],
}

# 门：不写则「第一个子区域」连到其余所有子区域
DOORS = {
    "博丽神社": [("境内", "廊下"), ("廊下", "仓库")],
    "人类村落": [("广场", "集市"), ("广场", "村口"), ("广场", "水井旁")],
    "寺子屋": [("教室", "廊下")],
    "铃奈庵": [("店内", "后屋")],
    "稗田邸": [("客厅", "书房"), ("客厅", "庭院")],
    "鲵吞亭": [("厅堂", "后厨")],
    "香霖堂": [("店面", "仓库")],
    "命莲寺": [("本堂", "墓地")],
    "神灵庙": [("本殿", "庭院")],
    "红魔馆": [("大门", "门厅"), ("门厅", "大厅"), ("大厅", "走廊"), ("走廊", "图书馆"),
               ("图书馆", "地下书库"), ("走廊", "大小姐的卧室"), ("大小姐的卧室", "地下室"),
               ("走廊", "钟楼")],
    "白玉楼": [("走廊", "客厅"), ("走廊", "庭院"), ("走廊", "藏书房")],
    "永远亭": [("诊室", "药房"), ("诊室", "庭院"), ("诊室", "病房")],
    "守矢神社": [("境内", "大殿")],
    "妖怪之山": [("山脚", "山道")],
    "雾之湖": [("湖畔", "冰面")],
    "魔法森林": [("林间小路", "空地")],
    "雾雨邸": [("客厅", "房间")],
    "玛格特洛依德邸": [("工房", "里屋")],
    "旧都": [("街道", "酒馆")],
    "地灵殿": [("殿内", "回廊")],
    "中有之道": [("渡口", "河岸")],
    "太阳花田": [("花田", "小屋")],
    "辉针城": [("城下", "城中")],
    "妖怪兽道": [("兽道", "岔路口")],
    "迷途竹林": [("竹林小径", "竹屋")],
}

ALIAS = {
    "博丽神社": {"院子": "境内", "庭院": "境内", "神社": "境内", "神殿": "廊下", "屋里": "廊下",
             "殿内": "廊下", "库房": "仓库", "杂物间": "仓库"},
    "人类村落": {"村里": "广场", "村子": "广场", "大路": "广场", "市集": "集市", "井边": "水井旁"},
    "稗田邸": {"宅子": "客厅", "屋里": "客厅"},
    "红魔馆": {"馆里": "大厅", "书库": "地下书库", "馆内": "门厅", "闺房": "大小姐的卧室"},
    "白玉楼": {"楼里": "客厅", "庭园": "庭院"},
    "永远亭": {"诊所": "诊室"},
}

# ---------------------------------------------------------------- 物体
# (子区域) -> [(名字, kind, state)]
OBJ = {
    ("博丽神社", "境内"): [
        ("赛钱箱", "money_box", {"money": 120}),
        ("扫帚", "broom", {"worn": 10}),
        ("水缸", "water_jar", {"water": 60}),
        ("石灯笼", "stone_lantern", {"lit": False}),
    ],
    ("博丽神社", "廊下"): [
        ("供果", "food", {"left": 2}),
        ("茶壶", "kettle", {"water": 0, "hot": False}),
        ("茶杯", "cup", {"dirty": False, "filled": 0}),
        ("矮桌", "table", {"clean": True}),
        ("酒坛", "sake_jar", {"remaining": 6}),
    ],
    ("博丽神社", "仓库"): [
        ("旧书堆", "shelf", {"books": 20}),
        ("木箱", "box", {}),
    ],
    ("人类村落", "广场"): [
        ("告示板", "board", {}),
        ("水井", "well", {"water": True}),
        ("石凳", "stone_bench", {}),
    ],
    ("人类村落", "集市"): [
        ("摊位", "stall", {"goods": "干货"}),
        ("团子摊", "dango", {"left": 8}),
        ("饭团", "onigiri", {"left": 6}),
        ("下酒菜", "food", {"left": 3}),
        ("竹筐", "basket", {}),
    ],
    ("人类村落", "村口"): [
        ("木牌", "signpost", {}),
    ],
    ("人类村落", "水井旁"): [
        ("水井", "well", {"water": True}),
        ("木桶", "bucket", {}),
    ],
    ("寺子屋", "教室"): [
        ("书桌", "desk", {"books": 6}),
        ("黑板", "blackboard", {}),
        ("书架", "shelf", {"books": 40}),
    ],
    ("铃奈庵", "店内"): [
        ("书架", "shelf", {"books": 120}),
        ("柜台", "counter", {"open": True}),
        ("灯台", "lamp", {"lit": True}),
    ],
    ("稗田邸", "客厅"): [
        ("矮桌", "table", {}),
        ("茶具", "tea_set", {}),
        ("书架", "shelf", {"books": 60}),
    ],
    ("稗田邸", "书房"): [
        ("书案", "desk", {"books": 12}),
        ("墨笔", "brush", {}),
        ("书架", "shelf", {"books": 80}),
    ],
    ("稗田邸", "庭院"): [
        ("庭木", "tree", {}),
        ("石灯笼", "stone_lantern", {"lit": False}),
    ],
    ("鲵吞亭", "厅堂"): [
        ("酒坛", "sake_jar", {"remaining": 3}),
        ("矮桌", "table", {}),
        ("酒盏", "cup", {"dirty": False, "filled": 0}),
    ],
    ("鲵吞亭", "后厨"): [
        ("灶", "stove", {"lit": False, "fuel": 50}),
        ("水缸", "water_jar", {"water": 80}),
        ("菜篮", "basket", {}),
    ],
    ("香霖堂", "店面"): [
        ("柜台", "counter", {"open": True}),
        ("货架", "shelf", {"books": 30}),
        ("茶壶", "kettle", {"water": 1, "hot": False}),
    ],
    ("香霖堂", "仓库"): [
        ("木箱", "box", {}),
        ("旧书堆", "shelf", {"books": 60}),
    ],
    ("命莲寺", "本堂"): [
        ("香炉", "incense_burner", {"lit": False}),
        ("蒲团", "cushion", {}),
    ],
    ("命莲寺", "墓地"): [
        ("墓碑", "gravestone", {}),
        ("扫帚", "broom", {"worn": 20}),
    ],
    ("红魔馆", "大门"): [
        ("门灯", "lamp", {"lit": True}),
        ("门环", "ring", {}),
    ],
    ("红魔馆", "门厅"): [
        ("红毯", "carpet", {}),
        ("挂钟", "clock", {"stopped": True}),
        ("衣帽架", "rack", {}),
    ],
    ("红魔馆", "大厅"): [
        ("吊灯", "chandelier", {"lit": True}),
        ("长桌", "long_table", {}),
        ("肖像画", "painting", {}),
    ],
    ("红魔馆", "走廊"): [
        ("烛台", "candlestick", {"lit": True}),
        ("画框", "painting", {}),
    ],
    ("红魔馆", "图书馆"): [
        ("书架", "shelf", {"books": 300}),
        ("书桌", "desk", {"books": 20}),
        ("灯台", "lamp", {"lit": True}),
        ("梯子", "ladder", {}),
    ],
    ("红魔馆", "地下书库"): [
        ("旧书架", "shelf", {"books": 900}),
        ("禁书柜", "cabinet", {"locked": True}),
        ("封蜡书", "book", {"sealed": True}),
    ],
    ("红魔馆", "大小姐的卧室"): [
        ("大床", "bed", {"occupied": False}),
        ("镜子", "mirror", {}),
        ("棺木", "coffin", {"lid": "half"}),
    ],
    ("红魔馆", "钟楼"): [
        ("大钟", "clock", {"stopped": False}),
        ("铜齿轮", "gear", {}),
    ],
    ("红魔馆", "图书馆"): [
        ("书架", "shelf", {"books": 300}),
        ("书桌", "desk", {"books": 20}),
        ("灯台", "lamp", {"lit": True}),
    ],
    ("红魔馆", "地下室"): [
        ("酒坛", "sake_jar", {"remaining": 2}),
        ("石棺", "coffin", {}),
    ],
    ("白玉楼", "客厅"): [
        ("矮桌", "table", {}),
        ("茶具", "tea_set", {}),
        ("屏风", "screen", {}),
    ],
    ("白玉楼", "庭院"): [
        ("樱花树", "cherry", {"bloom": True}),
        ("石碑", "gravestone", {}),
    ],
    ("白玉楼", "藏书房"): [
        ("书架", "shelf", {"books": 400}),
        ("书案", "desk", {"books": 12}),
        ("墨砚", "inkstone", {}),
    ],
    ("永远亭", "诊室"): [
        ("诊台", "bed", {"occupied": False}),
        ("药柜", "cabinet", {"meds": 40}),
        ("水盆", "basin", {"water": True}),
    ],
    ("永远亭", "药房"): [
        ("药柜", "cabinet", {"meds": 80}),
        ("药碾", "mortar", {}),
    ],
    ("永远亭", "病房"): [
        ("病床", "bed", {"occupied": False}),
        ("屏风", "screen", {}),
        ("药碗", "bowl", {}),
    ],
    ("雾之湖", "湖畔"): [
        ("小船", "boat", {}),
        ("芦苇", "reeds", {}),
    ],
    ("魔法森林", "林间小路"): [
        ("蘑菇圈", "mushrooms", {}),
        ("树", "tree", {}),
    ],
    ("雾雨邸", "客厅"): [
        ("矮桌", "table", {}),
        ("魔法炉", "stove", {"lit": True, "fuel": 30}),
    ],
    ("玛格特洛依德邸", "工房"): [
        ("人偶架", "doll_stand", {"dolls": 6}),
        ("工作台", "desk", {"books": 3}),
    ],
    ("守矢神社", "境内"): [
        ("赛钱箱", "money_box", {"money": 40}),
        ("注连绳", "rope", {}),
    ],
    ("守矢神社", "大殿"): [
        ("神龛", "shrine_altar", {}),
        ("酒坛", "sake_jar", {"remaining": 1}),
    ],
    ("妖怪之山", "山脚"): [
        ("石阶", "stairs", {}),
        ("鸟居", "torii", {}),
    ],
    ("旧都", "街道"): [
        ("灯笼", "lantern", {"lit": True}),
        ("石阶", "stairs", {}),
    ],
    ("旧都", "酒馆"): [
        ("酒坛", "sake_jar", {"remaining": 5}),
        ("矮桌", "table", {}),
    ],
    ("地灵殿", "殿内"): [
        ("石柱", "pillar", {}),
        ("火炉", "stove", {"lit": True, "fuel": 20}),
    ],
    ("中有之道", "渡口"): [
        ("渡船", "boat", {}),
        ("三途川的岸", "river_bank", {}),
    ],
    ("太阳花田", "花田"): [
        ("向日葵", "sunflower", {}),
        ("蜂箱", "beehive", {"honey": 4}),
    ],
    ("天界", "云上平台"): [
        ("云台", "cloud_platform", {}),
        ("天界的桃树", "peach_tree", {"fruit": 12}),
    ],
}

# 没手工摆物件的子区域：室内给桌子灯，室外给树和石灯笼
INDOOR_HINT = re.compile(r"邸|屋|堂|寺|社|馆|城|殿|庵|亭|室|房|大殿|本殿|本堂|教室|店内|店内|廊下|回廊|地下室|书库|厨房|后厨")

# ---------------------------------------------------------------- 日程
RULES = [
    (["门", "迎客", "迎接"], ["大门", "门厅"]),
    (["厅", "客"], ["大厅", "客厅"]),
    (["走廊", "巡夜", "守夜"], ["走廊"]),
    (["钟", "钟楼"], ["钟楼"]),
    (["地下", "禁书"], ["地下书库", "地下室"]),
    (["病房", "养病"], ["病房"]),
    (["茶", "喝茶", "茶会"], ["廊下", "客厅", "茶间"]),
    (["书", "看书", "读书", "写作", "记录"], ["书房", "图书馆", "书架", "书案"]),
    (["酒", "喝酒", "宴"], ["厅堂", "酒馆", "矮桌"]),
    (["睡", "打盹", "休息"], ["卧室", "房间", "里屋"]),
    (["扫", "打扫", "清理"], ["境内", "庭院", "墓地"]),
    (["吃", "饭"], ["厅堂", "矮桌", "饭桌"]),
    (["厨", "做饭", "灶"], ["后厨"]),
    (["药", "诊", "看病"], ["诊室", "药房"]),
    (["礼", "拜", "参拜", "祈祷"], ["本堂", "大殿", "本殿"]),
    (["工", "制作", "人偶", "修理"], ["工房", "工作台"]),
    (["练", "修行", "巡"], ["山脚", "山道", "兽道"]),
]


def pick_sub(place, act, subs):
    names = [s[0] for s in subs]
    if not act:
        return names[0]
    for kw, prefer in RULES:
        if any(k in act for k in kw):
            for p in prefer:
                if p in names:
                    return p
    for n in names:
        if n in act:
            return n
    return names[0]


def hhmm(s):
    h, m = s.split(":")[:2]
    return int(h) * 60 + int(m)


def main():
    m = json.load(open(MAP, encoding="utf-8"))
    pos = m["pos"]
    roads = m["roads"]
    unknown = m.get("unknown_minutes", 25)
    rt = json.load(open(ROUTINES, encoding="utf-8"))

    places = {}
    for name in pos:
        subs = SUBS.get(name) or [("开阔地", 16, 12)]
        doors = DOORS.get(name)
        if not doors:
            doors = [(subs[0][0], s[0]) for s in subs[1:]]
        places[name] = {
            "subs": {s[0]: {"w": s[1], "h": s[2]} for s in subs},
            "doors": doors,
            "alias": ALIAS.get(name, {}),
        }

    travel = {n: {} for n in pos}
    for a, b, minutes in roads:
        if a in travel and b in travel:
            travel[a][b] = int(minutes)
            travel[b][a] = int(minutes)

    # 连通性：从博丽神社出发到不了的飞地，接一条 unknown_minutes 的「飞行/绕行」边
    import heapq

    def reach(start):
        dist = {start: 0}
        pq = [(0, start)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1e9):
                continue
            for v, w in travel[u].items():
                nd = d + w
                if nd < dist.get(v, 1e9):
                    dist[v] = nd
                    heapq.heappush(pq, (nd, v))
        return dist

    got = reach("博丽神社")
    for name in pos:
        if name not in got:
            travel[name]["人类村落"] = travel["人类村落"][name] = unknown

    objects = {}
    for (place, sub), items in OBJ.items():
        if place not in places or sub not in places[place]["subs"]:
            continue
        w = places[place]["subs"][sub]["w"]
        h = places[place]["subs"][sub]["h"]
        for i, (label, kind, state) in enumerate(items):
            oid = "%s:%s:%s" % (place, sub, label)
            objects[oid] = {
                "id": oid,
                "label": label,
                "kind": kind,
                "place": place,
                "sub": sub,
                "xy": [max(1, w // 2 - (i % 3 - 1) * 2), max(1, h // 2 + (i % 2))],
                "state": dict(state),
            }

    for place, p in places.items():
        for sub in p["subs"]:
            if (place, sub) in OBJ:
                continue
            indoor = bool(INDOOR_HINT.search(place + sub))
            w = p["subs"][sub]["w"]
            h = p["subs"][sub]["h"]
            items = [("矮桌", "table", {}), ("灯台", "lamp", {"lit": True})] if indoor else \
                    [("树", "tree", {}), ("石灯笼", "stone_lantern", {"lit": False})]
            for i, (label, kind, state) in enumerate(items):
                oid = "%s:%s:%s" % (place, sub, label)
                objects[oid] = {
                    "id": oid, "label": label, "kind": kind, "place": place, "sub": sub,
                    "xy": [max(1, w // 2 + i), max(1, h // 2)], "state": dict(state),
                }


    # ---------------- 人物
    name_fix = {"八云紫的家": "幻想乡上空"}
    actors = {}
    for name, c in rt["characters"].items():
        plan = []
        for seg in c.get("plan", []):
            place = name_fix.get(seg["place"], seg["place"])
            if place not in places:
                place = "人类村落"
            plan.append({
                "start": hhmm(seg["start"]),
                "end": hhmm(seg["end"]),
                "place": place,
                "sub": pick_sub(place, seg.get("act", ""), SUBS.get(place) or [("开阔地", 16, 12)]),
                "act": seg.get("act", ""),
            })
        plan.sort(key=lambda s: s["start"])
        sl = [hhmm(c["sleep"][0]), hhmm(c["sleep"][1])] if c.get("sleep") else [1380, 360]
        first = plan[0] if plan else {"place": "人类村落", "sub": "广场"}
        p = places[first["place"]]["subs"]
        sub = first["sub"] if first["sub"] in p else next(iter(p))
        w, h = p[sub]["w"], p[sub]["h"]
        seed = sum(ord(ch) for ch in name)
        extra = actor_extra(name)
        actors[name] = {
            "items": starter_items(extra, name),
            "race": extra["race"],
            "job": extra["job"],
            "ability": extra["ability"],
            "desc": extra["desc"],
            "identity": extra["identity"],
            "aliases": extra["aliases"],
            "debut": extra["debut"],
            "residence_text": extra["residence_text"],
            "spells": extra["spells"],
            "place": first["place"],
            "sub": sub,
            "xy": [1 + seed * 7 % max(1, w - 2), 1 + seed * 13 % max(1, h - 2)],
            "body": 60 + seed % 31,
            "spirit": 55 + seed % 26,
            "mood": -8 + seed % 25,
            "drunk": 0,
            "satiety": 55 + seed % 40,
            "coins": 5 + seed % 70,
            "awake": True,
            "speed": 1.0,
            "tags": extra["tags"],
            "plan": plan,
            "sleep": sl,
            "home": c.get("home", first["place"]),
            "work": c.get("work", ""),
        }

    player = "博丽灵梦" if "博丽灵梦" in actors else next(iter(actors))
    pa = actors[player]
    pa.update({"body": 72, "spirit": 80, "mood": 8, "satiety": 62, "coins": 30,
               "aff": {"雾雨魔理沙": 3}})
    pa.update({k: v for k, v in actor_extra(player).items() if k != "tags"})
    pa["tags"] = ["人类", "巫女", "飞行"]
    pl0 = pa["plan"][0] if pa["plan"] else {"place": "博丽神社", "sub": "境内"}
    start_min = 480
    pa["place"] = pl0["place"]
    pa["sub"] = pl0["sub"]
    psub = places[pl0["place"]]["subs"][pl0["sub"]]
    pa["xy"] = [psub["w"] // 2, psub["h"] // 2]

    for nm, a in actors.items():
        if "aff" not in a:
            a["aff"] = {}
        from core import species as species_mod
        species_mod.apply_species_defaults(nm, a)
    seed_relations(actors)
    pairs = {}
    for a in actors:
        for b, v in (actors[a].get("aff") or {}).items():
            if b in actors and b != a:
                key = "|".join(sorted([a, b]))
                v2 = int((actors[b].get("aff") or {}).get(a, v))
                pairs[key] = (int(v) + v2) // 2

    data = {
        "meta": {
            "title": "幻想乡日常",
            "from": "map.json + routines6.json",
            "unknown_minutes": unknown,
            "places": len(places),
            "actors": len(actors),
            "objects": len(objects),
            "relations": {"tiers": TIERS, "pairs": len(PAIRS)},
            "relation_tiers": TIERS,
            "relation_pairs": PAIRS,
            "relation_pairs_n": len(pairs),
        },
        "clock": {"day": 1, "minutes": start_min},
        "player": player,
        "places": places,
        "travel": travel,
        "objects": objects,
        "actors": actors,
        "pairs": pairs,
        "flags": {"村中警戒": 20, "神社香火": 15, "对玩家的评价": 0},
        "facts": [],
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("写出 %s" % OUT)
    print("  地点 %d / 子区域 %d / 物体 %d / 人物 %d"
          % (len(places), sum(len(p["subs"]) for p in places.values()), len(objects), len(actors)))


# ── 初始关系：熟人 / 陌生人 / 不对付 / 宿敌 ────────────────────────
# 好感只是数字，但数字一开始就该有来处：熟人来自一起过日子，宿敌来自旧账。
TIERS = {"挚友": 30, "熟人": 12, "陌生人": 0, "不对付": -15, "宿敌": -35}

PAIRS = [
    ("博丽灵梦", "雾雨魔理沙", "挚友", "一起退治妖怪的老搭档"),
    ("博丽灵梦", "八云紫", "不对付", "紫总在背后安排，灵梦烦这个"),
    ("博丽灵梦", "蕾米莉亚·斯卡蕾特", "不对付", "异变时被闹过好几回"),
    ("博丽灵梦", "十六夜咲夜", "熟人", "红魔馆来客，互相留面子"),
    ("博丽灵梦", "东风谷早苗", "熟人", "同为巫女，香火是竞争也是交情"),
    ("博丽灵梦", "伊吹萃香", "熟人", "常来神社讨酒喝"),
    ("博丽灵梦", "依神紫苑", "熟人", "住在神社里的穷神"),
    ("雾雨魔理沙", "爱丽丝·玛格特洛依德", "熟人", "邻居，偶尔互相借东西"),
    ("雾雨魔理沙", "帕秋莉·诺蕾姬", "不对付", "借书不还，图书馆不欢迎她"),
    ("雾雨魔理沙", "十六夜咲夜", "不对付", "常被从红魔馆赶出来"),
    ("雾雨魔理沙", "河城荷取", "熟人", "一起捣鼓过道具"),
    ("十六夜咲夜", "蕾米莉亚·斯卡蕾特", "挚友", "主仆"),
    ("十六夜咲夜", "红美铃", "熟人", "红魔馆日常搭档"),
    ("帕秋莉·诺蕾姬", "小恶魔", "熟人", "图书馆的帮手"),
    ("蕾米莉亚·斯卡蕾特", "芙兰朵露·斯卡蕾特", "挚友", "姐妹"),
    ("八云紫", "八云蓝", "挚友", "式神"),
    ("八云蓝", "橙", "挚友", "式神"),
    ("八云紫", "西行寺幽幽子", "挚友", "千年的朋友"),
    ("魂魄妖梦", "西行寺幽幽子", "挚友", "主仆"),
    ("东风谷早苗", "八坂神奈子", "挚友", "守矢一家"),
    ("东风谷早苗", "洩矢诹访子", "挚友", "守矢一家"),
    ("八坂神奈子", "洩矢诹访子", "挚友", "守矢一家"),
    ("上白泽慧音", "藤原妹红", "挚友", "老交情"),
    ("上白泽慧音", "稗田阿求", "熟人", "寺子屋与家史"),
    ("稗田阿求", "本居小铃", "挚友", "铃奈庵的常客"),
    ("蓬莱山辉夜", "藤原妹红", "宿敌", "千年的旧账"),
    ("蓬莱山辉夜", "八意永琳", "挚友", "主仆"),
    ("蓬莱山辉夜", "铃仙·优昙华院·因幡", "熟人", "月兔，主人与客人"),
    ("八意永琳", "铃仙·优昙华院·因幡", "挚友", "师徒"),
    ("射命丸文", "博丽灵梦", "不对付", "总来采访，灵梦嫌烦"),
    ("射命丸文", "犬走椛", "熟人", "天狗同僚"),
    ("射命丸文", "河城荷取", "不对付", "互相看不上手艺与报道"),
    ("琪露诺", "大妖精", "挚友", "冰精与妖精"),
    ("琪露诺", "露米娅", "熟人", "雾之湖常客"),
    ("琪露诺", "米斯蒂娅·萝蕾拉", "熟人", "雾之湖常客"),
    ("露米娅", "米斯蒂娅·萝蕾拉", "熟人", "雾之湖常客"),
    ("古明地觉", "古明地恋", "挚友", "姐妹"),
    ("古明地觉", "火焰猫燐", "挚友", "宠物与主人"),
    ("古明地觉", "灵乌路空", "挚友", "宠物与主人"),
    ("伊吹萃香", "八云紫", "熟人", "老相识"),
    ("上白泽慧音", "本居小铃", "熟人", "寺子屋的学生"),
    ("博丽灵梦", "稗田阿求", "熟人", "村里的事常找她查"),
    ("博丽灵梦", "上白泽慧音", "熟人", "寺子屋的先生"),
    ("博丽灵梦", "本居小铃", "熟人", "铃奈庵的常客"),
    ("博丽灵梦", "橙", "熟人", "紫的式神，常来"),
    ("博丽灵梦", "八云蓝", "不对付", "替紫跑腿，灵梦嫌麻烦"),
    ("博丽灵梦", "琪露诺", "熟人", "雾之湖的冰精"),
    ("博丽灵梦", "露米娅", "熟人", "雾之湖的妖怪"),
    ("博丽灵梦", "米斯蒂娅·萝蕾拉", "熟人", "兽道的烧烤摊"),
    ("博丽灵梦", "古明地觉", "熟人", "地底的读心妖怪"),
    ("雾雨魔理沙", "稗田阿求", "熟人", "常来借书查资料"),
    ("雾雨魔理沙", "本居小铃", "熟人", "铃奈庵的常客"),
    ("雾雨魔理沙", "橙", "熟人", "紫家的猫"),
    ("十六夜咲夜", "帕秋莉·诺蕾姬", "熟人", "红魔馆同僚"),
    ("十六夜咲夜", "芙兰朵露·斯卡蕾特", "熟人", "照看二小姐"),
    ("红美铃", "帕秋莉·诺蕾姬", "熟人", "红魔馆同僚"),
    ("红美铃", "芙兰朵露·斯卡蕾特", "熟人", "门番与二小姐"),
    ("小恶魔", "蕾米莉亚·斯卡蕾特", "熟人", "图书馆的帮手"),
    ("魂魄妖梦", "八云紫", "熟人", "紫与幽幽子是旧识"),
    ("魂魄妖梦", "伊吹萃香", "熟人", "冥界的酒客"),
    ("东风谷早苗", "上白泽慧音", "熟人", "守矢与寺子屋的往来"),
    ("射命丸文", "雾雨魔理沙", "不对付", "互揭老底"),
    ("河城荷取", "犬走椛", "熟人", "天狗与水栖的往来"),
    ("伊吹萃香", "上白泽慧音", "熟人", "宴席上的老相识"),
    ("古明地觉", "博丽灵梦", "熟人", "地底异变后的往来"),
]


def rel_label(v):
    if v >= TIERS["挚友"] - 5:
        return "挚友"
    if v >= 8:
        return "熟人"
    if v <= TIERS["宿敌"] + 5:
        return "宿敌"
    if v <= TIERS["不对付"]:
        return "不对付"
    return "陌生人"


def seed_relations(actors):
    """写初始好感：正典配对优先，再补同住/同工/同村的熟识，剩下的就是陌生人。"""
    for a, b, tier, _why in PAIRS:
        if a in actors and b in actors and a != b:
            actors[a]["aff"][b] = TIERS[tier]
            actors[b]["aff"][a] = TIERS[tier]

    def groups(key):
        g = {}
        for n, a in actors.items():
            v = a.get(key) or ""
            if v:
                g.setdefault(v, []).append(n)
        return g

    for group in groups("home").values():
        if not 2 <= len(group) <= 12:
            continue
        for a in group:
            for b in group:
                if a != b and b not in actors[a]["aff"]:
                    actors[a]["aff"][b] = TIERS["熟人"] - 4

    for group in groups("work").values():
        if not 2 <= len(group) <= 12:
            continue
        for a in group:
            for b in group:
                if a != b and b not in actors[a]["aff"]:
                    actors[a]["aff"][b] = TIERS["熟人"]

    # 街坊：日程里常去同样的地方（住处之外）才算点头之交，避免「同住一村就算熟人」的大锅饭
    visits = {}
    for n, a in actors.items():
        places = {s.get("place") for s in (a.get("plan") or [])}
        places.discard(a.get("home"))
        places.discard(None)
        visits[n] = places
    names = sorted(actors)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a in actors[b]["aff"]:
                continue
            common = len(visits.get(a, set()) & visits.get(b, set()))
            if common >= 3:
                v = 6
            elif common == 2:
                v = 4
            else:
                continue
            actors[a]["aff"][b] = v
            actors[b]["aff"][a] = v

    # 同村街坊：点头之交 +2（数值上仍算「陌生人」档，只是见面不那么冷）
    for a in actors:
        for b in actors:
            if a != b and b not in actors[a]["aff"]:
                if actors[a].get("home") == actors[b].get("home") == "人类村落":
                    actors[a]["aff"][b] = 2
    return actors


if __name__ == "__main__":
    main()
