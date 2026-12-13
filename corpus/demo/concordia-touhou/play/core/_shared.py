# -*- coding: utf-8 -*-
"""世界层：格子、子区域、地点路网、物体状态、人物状态与四条不变量。

数据从 playdata_world.json 读（由 make_world.py 生成）；没有那份文件时退回内置的小世界。

不变量：
  1. 物体必须存在；
  2. 够不着不能动（同地点会自动走过去，隔着地点直接拦）；
  3. 时间只进不退；
  4. 数值有上下限。
"""
import copy
import heapq
import json
import math
import os
import random
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if getattr(sys, "frozen", False):
    HERE = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
DATA = os.path.join(HERE, "playdata_world.json")

CLAMP = {
    "body": (0, 100), "spirit": (0, 100), "mood": (-100, 100), "drunk": (0, 100),
    "satiety": (0, 100), "coins": (0, 9999999),
    "aff": (-100, 100), "flag": (-100, 100),
}
STAT_NAMES = {"body": "体力", "spirit": "灵力", "mood": "心情", "drunk": "醉意",
              "satiety": "饱食", "coins": "文"}
FOOD_KINDS = {"food", "onigiri", "bento", "dango", "snack", "rice", "meal"}
FORTUNE_SPOTS = {"博丽神社", "守矢神社"}

PLACE_ALIAS = {
    "村里": "人类村落", "村子": "人类村落", "人间之里": "人类村落", "村子广场": "人类村落",
    "神社": "博丽神社", "红魔馆里": "红魔馆", "守矢": "守矢神社", "永远亭里": "永远亭",
    "白玉楼里": "白玉楼", "竹林": "迷途竹林", "湖畔": "雾之湖", "地底": "旧都",
}


def _objview(o):
    """把物体状态压成一行中文。"""
    st = o.get("state", {})
    kind = o.get("kind", o.get("label", ""))
    label = o.get("label", o.get("id", "物体"))
    if kind in ("kettle", "cup"):
        water = st.get("water", 0)
        if kind == "cup":
            filled = st.get("filled", 0)
            txt = "满的" if filled else "空的"
            if st.get("dirty"):
                txt += "，脏了"
            return "%s[%s]" % (label, txt)
        if water <= 0:
            txt = "空的"
        elif st.get("hot"):
            txt = "有热水"
        else:
            txt = "有水，凉的"
        if st.get("dirty"):
            txt += "，脏了"
        return "%s[%s]" % (label, txt)
    if kind == "stove":
        return "%s[%s，柴%d%%]" % (label, "点着" if st.get("lit") else "冷的", st.get("fuel", 0))
    if kind == "money_box":
        return "%s[内有 %d 文]" % (label, st.get("money", 0))
    if kind == "water_jar":
        return "%s[水 %d%%]" % (label, st.get("water", 0))
    if kind == "sake_jar":
        return "%s[剩 %d 杯]" % (label, st.get("remaining", 0))
    if kind == "shelf":
        return "%s[%d 本]" % (label, st.get("books", 0))
    if kind == "broom":
        return "%s[磨损 %d]" % (label, st.get("worn", 0))
    if kind == "table":
        return "%s[%s]" % (label, "干净" if st.get("clean", True) else "脏了")
    if kind in ("stone_lantern", "lamp", "lantern", "incense_burner", "chandelier", "magic_lamp"):
        return "%s[%s]" % (label, "亮着" if st.get("lit") else "灭的")
    if kind == "cabinet":
        return "%s[药 %d]" % (label, st.get("meds", 0))
    if kind in ("desk",):
        return "%s[%d 本书]" % (label, st.get("books", 0))
    if kind == "counter":
        return "%s[%s]" % (label, "开着" if st.get("open", True) else "关着")
    if kind == "bed":
        return "%s[%s]" % (label, "有人" if st.get("occupied") else "空着")
    if kind == "boat":
        return "%s[%s]" % (label, "泊着" if st.get("moored", True) else "漂走了")
    if kind == "cherry":
        return "%s[%s]" % (label, "开着花" if st.get("bloom") else "谢了")
    if kind == "beehive":
        return "%s[蜜 %d]" % (label, st.get("honey", 0))
    if kind == "tree":
        return "%s[枝叶%s]" % (label, "很密" if st.get("leafy", True) else "稀了")
    if kind == "well":
        return "%s[%s]" % (label, "绳上挂着桶" if st.get("bucket") else "井口很阴凉")
    if kind in ("board", "signpost", "blackboard"):
        return "%s[%s]" % (label, st.get("text") or "写着些字")
    if kind == "clock":
        return "%s[%s]" % (label, "停了" if st.get("stopped") else "走着")
    if kind == "painting":
        return "%s[%s]" % (label, "画中人的眼睛像在跟着你")
    if kind == "carpet":
        return "%s[绒毛压着陈年脚印]" % label
    if kind == "mirror":
        return "%s[映出你的人影]" % label
    if kind in ("candlestick",):
        return "%s[%s]" % (label, "蜡油堆成小山")
    if kind == "ladder":
        return "%s[搭在书架边]" % label
    if kind == "book":
        return "%s[%s]" % (label, "封蜡完好" if st.get("sealed") else "翻开着")
    if kind == "ring":
        return "%s[黄铜的]" % label
    if kind == "rack":
        return "%s[空着]" % label
    if kind == "gear":
        return "%s[%s]" % (label, "慢慢转着")
    if kind == "inkstone":
        return "%s[墨是干的]" % label
    if kind in ("dango", "onigiri", "food"):
        left = st.get("left")
        return "%s[%s]" % (label, "还剩 %d 份" % int(left) if left is not None else "能吃")
    if kind == "bowl":
        return "%s[空的]" % label
    if kind == "stone_bench":
        return "%s[%s]" % (label, "干净" if st.get("clean", True) else "落了灰")
    if kind == "stall":
        return "%s[%s]" % (label, "摆着货" if st.get("open", True) else "收了摊")
    if kind == "gravestone":
        return "%s[%s]" % (label, st.get("name") or "字迹旧了")
    if kind in ("box", "basket"):
        return "%s[%d 件]" % (label, len(st.get("items") or []))
    if kind == "bucket":
        return "%s[%s]" % (label, "有水" if st.get("water") else "空的")
    if kind == "stairs":
        return "%s[%s]" % (label, "往上" if st.get("up", True) else "往下")
    if kind == "tea_set":
        return "%s[%s]" % (label, "摆好了" if st.get("set", True) else "散着")
    return "%s[%s]" % (label, st.get("note", "没什么特别"))



# 初始关系的档位（数据里已经按正典铺好，这里只负责读出来给人看）
TIER_LABEL = (
    (25, "挚友"),
    (8, "熟人"),
    (-14, "陌生人"),
    (-29, "不对付"),
    (-100, "宿敌"),
)


def rel_label(v):
    for floor, name in TIER_LABEL:
        if v >= floor:
            return name
    return "宿敌"



# ---------------------------------------------------------------- 字符画地图
def _dw(s):
    """显示宽度：东亚宽字符算 2。"""
    import unicodedata
    n = 0
    for ch in str(s):
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def _fit(s, width):
    out, w = [], 0
    for ch in str(s):
        cw = 2 if _dw(ch) == 2 else 1
        if w + cw > width:
            break
        out.append(ch)
        w += cw
    return "".join(out)


def _clip(s, width):
    """超宽就截断并加省略号。"""
    s = str(s)
    if _dw(s) <= width:
        return s
    out, w = [], 0
    for ch in s:
        cw = 2 if _dw(ch) == 2 else 1
        if w + cw > width - 1:
            break
        out.append(ch)
        w += cw
    return "".join(out) + "…"


def _pad(s, width):
    s = _fit(s, width)
    return s + " " * max(0, width - _dw(s))


TILE_OBJ = {
    "kettle": "u", "cup": "u", "tea_set": "u", "water_jar": "u", "sake_jar": "u",
    "bowl": "u", "well": "u",
    "stove": "f", "lamp": "i", "lantern": "i", "stone_lantern": "i",
    "candlestick": "i", "incense_burner": "i", "chandelier": "i",
    "magic_lamp": "i", "lamp_post": "i",
    "shelf": "b", "desk": "b", "book": "b", "cabinet": "b", "rack": "b",
    "inkstone": "b", "basket": "b", "bucket": "b", "counter": "c",
    "table": "t", "bed": "T", "screen": "s", "chest": "h", "box": "h",
    "money_box": "$", "ring": "$",
    "tree": "Y", "cherry": "Y", "beehive": "Y", "mushroom": "Y", "reeds": "Y",
    "flower": "Y", "bamboo": "Y",
    "clock": "o", "gear": "o", "painting": "p", "mirror": "m", "carpet": ",",
    "board": "n", "signpost": "n", "blackboard": "n", "stall": "n",
    "torii": "n", "altar": "A", "statue": "S", "stairs": "^", "boat": "v",
    "gravestone": "+", "tomb": "+", "stone_bench": "=", "bridge": "=",
    "ladder": "l", "water": "~", "wall": "#", "gate": "+", "fence": "|",
    "broom": "l", "rope": "l", "coffin": "H", "brush": "b", "cushion": "c",
    "long_table": "t", "basin": "u", "mortar": "u", "mushrooms": "Y",
    "doll_stand": "D", "shrine_altar": "A", "pillar": "|", "river_bank": "~",
    "sunflower": "Y", "cloud_platform": "=", "peach_tree": "Y",
}


def tile_symbol(o):
    return TILE_OBJ.get(o.get("kind", ""), "?")


def load_default():
    if os.path.exists(DATA):
        try:
            with open(DATA, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return copy.deepcopy(DEFAULT_DATA)


DEFAULT_DATA = {
    "meta": {"title": "幻想乡日常", "unknown_minutes": 25},
    "clock": {"day": 1, "minutes": 480},
    "player": "博丽灵梦",
    "places": {
        "博丽神社": {
            "subs": {"境内": {"w": 24, "h": 16}, "廊下": {"w": 8, "h": 4}, "仓库": {"w": 6, "h": 6}},
            "doors": [["境内", "廊下"], ["廊下", "仓库"]],
            "alias": {"院子": "境内", "庭院": "境内", "神社": "境内", "神殿": "廊下", "屋里": "廊下",
                      "殿内": "廊下", "库房": "仓库", "杂物间": "仓库"},
        },
        "人类村落": {
            "subs": {"广场": {"w": 20, "h": 14}, "集市": {"w": 14, "h": 10}},
            "doors": [["广场", "集市"]], "alias": {"村里": "广场", "村子": "广场"},
        },
        "雾之湖": {"subs": {"湖畔": {"w": 20, "h": 14}}, "doors": [], "alias": {}},
    },
    "travel": {"博丽神社": {"人类村落": 25, "雾之湖": 35}, "人类村落": {"博丽神社": 25, "雾之湖": 20},
               "雾之湖": {"博丽神社": 35, "人类村落": 20}},
    "objects": {
        "博丽神社:境内:赛钱箱": {"id": "博丽神社:境内:赛钱箱", "label": "赛钱箱", "kind": "money_box",
                            "place": "博丽神社", "sub": "境内", "xy": [12, 8], "state": {"money": 120}},
        "博丽神社:境内:扫帚": {"id": "博丽神社:境内:扫帚", "label": "扫帚", "kind": "broom",
                           "place": "博丽神社", "sub": "境内", "xy": [11, 8], "state": {"worn": 10}},
        "博丽神社:境内:水缸": {"id": "博丽神社:境内:水缸", "label": "水缸", "kind": "water_jar",
                           "place": "博丽神社", "sub": "境内", "xy": [13, 9], "state": {"water": 60}},
        "博丽神社:廊下:茶壶": {"id": "博丽神社:廊下:茶壶", "label": "茶壶", "kind": "kettle",
                           "place": "博丽神社", "sub": "廊下", "xy": [4, 2], "state": {"water": 0, "hot": False}},
        "博丽神社:廊下:茶杯": {"id": "博丽神社:廊下:茶杯", "label": "茶杯", "kind": "cup",
                           "place": "博丽神社", "sub": "廊下", "xy": [4, 2], "state": {"dirty": False, "filled": 0}},
        "博丽神社:廊下:矮桌": {"id": "博丽神社:廊下:矮桌", "label": "矮桌", "kind": "table",
                           "place": "博丽神社", "sub": "廊下", "xy": [4, 2], "state": {"clean": True}},
        "博丽神社:廊下:灶": {"id": "博丽神社:廊下:灶", "label": "灶", "kind": "stove",
                          "place": "博丽神社", "sub": "廊下", "xy": [6, 2], "state": {"lit": False, "fuel": 30}},
        "博丽神社:仓库:旧书堆": {"id": "博丽神社:仓库:旧书堆", "label": "旧书堆", "kind": "shelf",
                            "place": "博丽神社", "sub": "仓库", "xy": [3, 3], "state": {"books": 20}},
        "人类村落:广场:告示板": {"id": "人类村落:广场:告示板", "label": "告示板", "kind": "board",
                            "place": "人类村落", "sub": "广场", "xy": [10, 7], "state": {}},
        "雾之湖:湖畔:小船": {"id": "雾之湖:湖畔:小船", "label": "小船", "kind": "boat",
                          "place": "雾之湖", "sub": "湖畔", "xy": [10, 7], "state": {}},
    },
    "actors": {
        "博丽灵梦": {"place": "博丽神社", "sub": "境内", "xy": [12, 8], "body": 72, "mood": 8, "drunk": 0,
                  "satiety": 62, "coins": 30, "awake": True, "speed": 1.0, "tags": ["巫女", "飞行"],
                  "aff": {"雾雨魔理沙": 3}, "sleep": [1380, 360],
                  "plan": [
                      {"start": 360, "end": 540, "place": "博丽神社", "sub": "境内", "act": "起床收拾"},
                      {"start": 540, "end": 720, "place": "博丽神社", "sub": "境内", "act": "打扫神社"},
                      {"start": 720, "end": 840, "place": "博丽神社", "sub": "廊下", "act": "吃午饭"},
                      {"start": 840, "end": 1080, "place": "博丽神社", "sub": "境内", "act": "扫院子"},
                      {"start": 1080, "end": 1260, "place": "博丽神社", "sub": "境内", "act": "收赛钱箱"},
                      {"start": 1260, "end": 1380, "place": "博丽神社", "sub": "廊下", "act": "回家歇着"},
                  ]},
        "雾雨魔理沙": {"place": "博丽神社", "sub": "境内", "xy": [10, 8], "body": 80, "mood": 12, "drunk": 0,
                   "satiety": 55, "coins": 12, "awake": True, "speed": 1.6, "tags": ["魔法使"],
                   "aff": {"博丽灵梦": 5}, "sleep": [1500, 420],
                   "plan": [
                       {"start": 420, "end": 600, "place": "博丽神社", "sub": "境内", "act": "来神社晃悠"},
                       {"start": 600, "end": 780, "place": "人类村落", "sub": "广场", "act": "去村落买书"},
                       {"start": 780, "end": 960, "place": "雾之湖", "sub": "湖畔", "act": "在湖边试验"},
                       {"start": 960, "end": 1140, "place": "博丽神社", "sub": "境内", "act": "回来找灵梦"},
                       {"start": 1140, "end": 1500, "place": "雾之湖", "sub": "湖畔", "act": "回家"},
                   ]},
    },
    "flags": {"村中警戒": 20, "神社香火": 15, "对玩家的评价": 0},
    "facts": [],
}


REUSABLE_KINDS = ("tool", "weapon", "book", "key")
CONSUMABLE_KINDS = ("food", "drink", "consumable")
REUSABLE_NAME_HINTS = (
    "御币", "八卦炉", "魔导书", "御守", "测速仪", "图纸", "底片", "零件",
    "刀", "剑", "扇", "镜", "相机", "怀表", "扫帚", "人偶", "宝塔", "葫芦", "伞",
)


def item_is_consumable(it):
    """三档道具消耗判断：可复用器具绝不被删；带 left 的按次数扣；吃食/消耗品用完即删。"""
    if not isinstance(it, dict):
        return True
    if "consumable" in it:
        return bool(it["consumable"])
    st = it.get("state") or {}
    if isinstance(st.get("left"), int):
        return True
    kind = str(it.get("kind") or "")
    if kind in REUSABLE_KINDS:
        return False
    if kind in CONSUMABLE_KINDS:
        return True
    label = str(it.get("label") or "")
    if any(k in label for k in REUSABLE_NAME_HINTS):
        return False
    return True


def item_usage_tag(it):
    """返回给人与 AI 看的简洁用途标签：可复用 / 余N / 一次性。"""
    if not item_is_consumable(it):
        return "可复用"
    st = (it or {}).get("state") or {}
    if isinstance(st.get("left"), int):
        return "余%d" % max(0, int(st["left"]))
    return "一次性"


def consume_item_from_bag(items, it):
    """安全消耗一件背包道具，返回 (状态, 剩余次数)：kept | decremented | removed。"""
    if not item_is_consumable(it):
        return "kept", None
    st = it.get("state")
    if isinstance(st, dict) and isinstance(st.get("left"), int):
        left = int(st["left"]) - 1
        if left > 0:
            st["left"] = left
            return "decremented", left
    if it in items:
        items.remove(it)
    return "removed", 0


# 按具体道具合理性定制双轨冷却：(关键字列表, 日常分钟冷却, 战中回合冷却, 冷却理由)
# 无冷却的日常工具（如扫帚、图纸、底片、零件）或一次性吃食均不强加冷却。
ITEM_COOLDOWN_PROFILES = (
    (("八卦炉",), 30, 2, "炉身发烫，正待散热"),
    (("御守",), 180, 3, "御守微光暂歇，需静待灵气回充"),
    (("魔导书", "妖魔书", "经卷"), 60, 2, "刚翻完秘典，神思还需缓一缓"),
    (("测速仪", "相机", "怀表"), 30, 2, "器械刚用过，正在重新校准上弦"),
    (("御币", "宝塔"), 20, 1, "法器灵气尚未平复"),
    (("楼观", "白楼", "刀", "剑", "人偶"), 15, 1, "需略作整势重聚灵丝"),
)


def item_cooldown_spec(it):
    """返回某件具体道具的 (日常分钟冷却, 战中回合冷却, 冷却理由)。"""
    if not isinstance(it, dict):
        return 0, 0, ""
    if "world_cd" in it or "battle_cd" in it:
        return (max(0, int(it.get("world_cd") or 0)),
                max(0, int(it.get("battle_cd") or 0)),
                str(it.get("cd_reason") or "尚在冷却中"))
    if item_is_consumable(it):
        return 0, 0, ""
    label = str(it.get("label") or "")
    for keys, wcd, bcd, reason in ITEM_COOLDOWN_PROFILES:
        if any(k in label for k in keys):
            return wcd, bcd, reason
    return 0, 0, ""


def item_world_cd_left(it, now_minutes):
    """返回该道具在当前世界时间下剩余的日常冷却分钟（0 表示可用）。"""
    st = (it or {}).get("state") or {}
    until = int(st.get("cd_until") or 0)
    return max(0, until - int(now_minutes))
