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

HERE = os.path.dirname(os.path.abspath(__file__))
if getattr(sys, "frozen", False):
    HERE = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
DATA = os.path.join(HERE, "playdata_world.json")

CLAMP = {
    "body": (0, 100), "spirit": (0, 100), "mood": (-100, 100), "drunk": (0, 100),
    "satiety": (0, 100), "coins": (0, 9999),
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


class World(object):
    def __init__(self, data=None, seed=17):
        if isinstance(data, str):
            data = None
        self.d = copy.deepcopy(data) if data else load_default()
        self.rnd = random.Random(seed)
        self.seed = seed
        self.log = []
        self.rejects = []
        self.last_walk = None
        self.narration = []
        self.d.setdefault("feuds", {})

    # ---------------------------------------------------------- 存取
    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            return cls(json.load(f))

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False, indent=1)

    # ---------------------------------------------------------- 基本
    @property
    def player(self):
        return self.d["player"]

    @property
    def minutes(self):
        return self.d["clock"]["minutes"]

    @property
    def day(self):
        return self.d["clock"]["minutes"] // 1440 + 1

    def fmt(self, minutes=None):
        m = self.minutes if minutes is None else minutes
        return m // 1440 + 1, (m % 1440) // 60, m % 60

    def clock_text(self):
        d, hh, mm = self.fmt()
        return "第 %d 天 %02d:%02d" % (d, hh, mm)

    def clock_short(self):
        d, hh, mm = self.fmt()
        return "%02d:%02d" % (hh, mm)

    def actor(self, name):
        a = self.d["actors"].get(name)
        if a is None:
            a = self.d["actors"].get(self._actor_name(name))
        return a

    def items_of(self, name=None):
        a = self.actor(name or self.player)
        if not a:
            return []
        return a.setdefault("items", [])

    def item_of(self, ref, name=None):
        ref = str(ref or "")
        for it in self.items_of(name):
            if it.get("label") == ref or (ref and ref in it.get("label", "")):
                return it
        return None

    def _actor_name(self, name):
        if name in self.d["actors"]:
            return name
        for k in self.d["actors"]:
            if name and (k.startswith(name) or k.endswith(name) or name in k):
                return k
        return name

    def place_of(self, name=None):
        a = self.actor(name or self.player) or {}
        return a.get("place")

    def sub_of(self, name=None):
        a = self.actor(name or self.player) or {}
        return a.get("sub")

    def here_sub(self):
        return self.sub_of()

    def here_place(self):
        return self.place_of()

    # ---------------------------------------------------------- 地点
    def subs(self, place=None):
        p = self.d["places"].get(place or self.here_place())
        return list(p["subs"]) if p else []

    def connected(self, sub_a, sub_b):
        p = self.d["places"].get(self.here_place())
        if not p:
            return False
        for a, b in p["doors"]:
            if (a == sub_a and b == sub_b) or (b == sub_a and a == sub_b):
                return True
        return sub_a == sub_b

    def neighbors(self, place=None):
        g = self.d["travel"].get(place or self.here_place()) or {}
        return sorted(g.items(), key=lambda kv: (kv[1], kv[0]))

    def travel_minutes(self, a, b):
        if a == b:
            return 0
        g = self.d["travel"]
        if a not in g or b not in g:
            return None
        dist = {a: 0}
        pq = [(0, a)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1 << 30):
                continue
            if u == b:
                return d
            for v, w in g[u].items():
                nd = d + w
                if nd < dist.get(v, 1 << 30):
                    dist[v] = nd
                    heapq.heappush(pq, (nd, v))
        return None

    def resolve_place(self, name):
        if name in self.d["places"]:
            return name
        if name in PLACE_ALIAS:
            return PLACE_ALIAS[name]
        for k in self.d["places"]:
            if name and name in k:
                return k
        return None

    def resolve_sub(self, place, name):
        p = self.d["places"].get(place)
        if not p:
            return None
        if name in p["subs"]:
            return name
        alias = p.get("alias", {})
        if name in alias:
            return alias[name]
        for k, v in alias.items():
            if k in name:
                return v
        for k in p["subs"]:
            if name and (name in k or k in name):
                return k
        return None

    # ---------------------------------------------------------- 物体
    def obj(self, ref):
        o = self.d["objects"].get(ref)
        if o:
            return o
        me = self.actor(self.player) or {}
        cands = [x for x in self.d["objects"].values()
                 if x.get("label") == ref and x.get("place") == me.get("place")]
        if len(cands) == 1:
            return cands[0]
        if not cands:
            cands = [x for x in self.d["objects"].values() if x.get("label") == ref or x.get("id") == ref]
        return cands[0] if len(cands) == 1 else None

    def objects_in(self, sub=None, place=None):
        place = place or self.here_place()
        sub = sub or self.here_sub()
        return [o for o in self.d["objects"].values()
                if o.get("place") == place and o.get("sub") == sub]

    def object_view(self, o):
        text = _objview(o)
        holder = o.get("in_use")
        if holder:
            text += "（%s 正用着）" % holder
        return text

    # ---------------------------------------------------------- 人物
    def actors_in(self, sub=None, place=None, awake_only=False):
        place = place or self.here_place()
        sub = sub or self.here_sub()
        out = []
        for name, a in self.d["actors"].items():
            if a.get("place") != place or a.get("sub") != sub:
                continue
            if awake_only and not a.get("awake", True):
                continue
            out.append(name)
        out.sort(key=lambda n: 0 if n == self.player else 1)
        return out

    def actors_at(self, place):
        return [n for n, a in self.d["actors"].items() if a.get("place") == place]

    def near(self, who, ref):
        o = self.obj(ref)
        if not o:
            return False, "世界上没有「%s」这样东西" % ref
        a = self.actor(who)
        if not a:
            return False, "没有「%s」这个人" % who
        if o.get("place") != a.get("place"):
            return False, "「%s」不在%s" % (o.get("label"), a.get("place"))
        if o.get("sub") != a.get("sub"):
            return False, "「%s」在%s" % (o.get("label"), o.get("sub"))
        ax, ay = a["xy"]
        ox, oy = o.get("xy", [ax, ay])
        if abs(ax - ox) + abs(ay - oy) > 3:
            return False, "你离「%s」太远了" % o.get("label")
        return True, ""

    # ---------------------------------------------------------- 时间
    def advance(self, minutes=1):
        minutes = max(1, min(480, int(minutes)))
        end = self.minutes + minutes
        at = self.minutes
        while at < end:
            nxt = min(end, (at // 15 + 1) * 15)
            self._npc_slot(at)
            self._release_uses(at)
            self._npc_relationship_contact(at)
            self._rel_visit(at)
            self._npc_events(at)
            self._npc_world_talk(at)
            self._room_lines(at)
            if at % 60 == 0 or nxt == end:
                self._hour_tick(at)
            at = nxt
        self.d["clock"]["minutes"] = end
        self.d["clock"]["day"] = end // 1440 + 1
        return minutes

    def _plan_seg(self, name, a, minutes):
        for seg in (self.d.get("overrides", {}) or {}).get(name, []):
            if seg["start"] <= minutes < seg["end"]:
                return seg
        m = minutes % 1440
        for seg in a.get("plan", []):
            s, e = seg["start"], seg["end"]
            if s <= m < e or (s > e and (m >= s or m < e)):
                return seg
        return None

    def _npc_slot(self, at):
        for name, ovs in list((self.d.get("overrides") or {}).items()):
            keep = [x for x in ovs if x["end"] > at]
            if keep:
                self.d["overrides"][name] = keep
            else:
                self.d["overrides"].pop(name, None)
        for name, a in self.d["actors"].items():
            if name == self.player:
                continue
            seg = self._plan_seg(name, a, at)
            if not seg:
                continue
            place, sub = seg["place"], seg["sub"]
            p = self.d["places"].get(place) or {}
            if sub not in p.get("subs", {}):
                sub = next(iter(p.get("subs", {})), sub)
            if a.get("place") != place or a.get("sub") != sub:
                a["place"], a["sub"] = place, sub
                sp = p.get("subs", {}).get(sub, {"w": 8, "h": 8})
                a["xy"] = [sp["w"] // 2, sp["h"] // 2]
                if a.get("place") == self.here_place() and a.get("sub") == self.here_sub():
                    self.add_fact("%s来了" % name, visible=0.4, kind="arrive")

    def _still_there(self, name, o):
        a = self.actor(name) or {}
        return a.get("place") == o.get("place") and a.get("sub") == o.get("sub")

    def _hand_over(self, o, at=None):
        """放下手里的东西；如果有人在排队，就把东西交给下一个人（0 调用）。"""
        o.pop("in_use", None)
        o.pop("use_until", None)
        ws = [w for w in (o.get("waiters") or []) if self._still_there(w, o)]
        if not ws:
            o.pop("waiters", None)
            return
        nxt = ws.pop(0)
        o["waiters"] = ws
        o["in_use"] = nxt
        o["use_until"] = (self.minutes if at is None else at) + 20
        self.add_fact("%s拿起了%s" % (nxt, o.get("label")), visible=0.3,
                      sub=o.get("sub"), kind="use", at=at)
        if nxt == self.player:
            self.narration.append("「%s」空出来了，轮到你了。" % o.get("label"))

    def _release_uses(self, at):
        for o in self.d["objects"].values():
            holder = o.get("in_use")
            if holder:
                a = self.actor(holder) or {}
                if a.get("place") != o.get("place") or a.get("sub") != o.get("sub") \
                        or at >= int(o.get("use_until") or 0):
                    self._hand_over(o, at)
            if o.get("waiters"):
                keep = [w for w in o["waiters"] if self._still_there(w, o)]
                if keep:
                    o["waiters"] = keep
                else:
                    o.pop("waiters", None)

    def _feud_key(self, a, b):
        return "|".join(sorted([a, b]))

    def _feuds(self):
        return self.d.setdefault("feuds", {})

    def _feud(self, a, b):
        f = self._feuds().get(self._feud_key(a, b))
        if f and f.get("until", 0) > self.minutes:
            return f
        return None

    def _start_feud(self, a, b, days, reason):
        until = self.minutes + int(days) * 1440
        self._feuds()[self._feud_key(a, b)] = {"until": until, "reason": reason[:40],
                                                "a": a, "b": b}
        self.add_fact("%s和%s闹翻了（%s）" % (a, b, reason), visible=0.7, kind="feud")

    def _end_feud(self, key):
        f = self._feuds().pop(key, None)
        if f:
            self.add_fact("%s和%s总算和好了" % (f.get("a"), f.get("b")), visible=0.5, kind="reconcile")

    def _pairs(self):
        return self.d.setdefault("pairs", {})

    def _rel(self, a, b):
        """a 对 b 的好感：跟玩家算 aff，NPC 之间算 pairs（双向对称）；闹别扭再扣一截。"""
        aa = (self.actor(a) or {}).get("aff") or {}
        bb = (self.actor(b) or {}).get("aff") or {}
        if b == self.player:
            v = int(aa.get(self.player, 0))
        elif a == self.player:
            v = int(bb.get(self.player, 0))
        else:
            v = self._pairs().get("|".join(sorted([a, b])), None)
            if v is None:
                v = (int(aa.get(b, 0)) + int(bb.get(a, 0))) // 2
        if self._feud(a, b):
            v -= 25
        return max(-100, min(100, v))

    def _rel_add(self, a, b, dv):
        """改一对 NPC 的关系；玩家跟人的关系走 aff。"""
        if a == self.player or b == self.player:
            other = b if a == self.player else a
            me = self.actor(self.player) or {}
            aff = me.setdefault("aff", {})
            aff[other] = max(-100, min(100, int(aff.get(other, 0)) + dv))
            return
        key = "|".join(sorted([a, b]))
        old = self._rel(a, b)
        self._pairs()[key] = max(-100, min(100, old + dv))

    def _npc_relationship_contact(self, at):
        """同房间的 NPC 之间自己会搭话、拌嘴，好感跟着动——0 调用。"""
        groups = {}
        for name, a in self.d["actors"].items():
            if name == self.player or not a.get("awake", True):
                continue
            groups.setdefault((a.get("place"), a.get("sub")), []).append(name)
        for names in groups.values():
            if len(names) < 2:
                continue
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    key = "|".join(sorted([a, b]))
                    if key in self._feuds():
                        continue
                    rel = self._rel(a, b)
                    r = self.rnd.random()
                    if rel >= 25 and r < 0.30:
                        self._rel_add(a, b, 1)
                        if self.rnd.random() < 0.35:
                            self.add_fact("%s和%s凑在一起说了会儿话" % (a, b),
                                          visible=0.4, sub=(self.actor(a) or {}).get("sub"),
                                          kind="chat", at=at)
                    elif rel >= 8 and r < 0.12:
                        self._rel_add(a, b, 1)
                    elif -29 < rel <= -8 and r < 0.10:
                        self._rel_add(a, b, -1)
                        self.add_fact("%s和%s拌了两句嘴" % (a, b), visible=0.45,
                                      sub=(self.actor(a) or {}).get("sub"), kind="clash", at=at)
                    elif rel <= -30 and r < 0.10:
                        self._rel_add(a, b, -1)
                        self.add_fact("%s和%s一照面就冷着脸，谁也没理谁" % (a, b),
                                      visible=0.5, sub=(self.actor(a) or {}).get("sub"),
                                      kind="clash", at=at)

    def _rel_visit(self, at):
        """关系好的人会特地跑来找对方：给串门留痕，玩家在场时看得见。"""
        if self.rnd.random() > 0.12:
            return
        cands = []
        for key, v in self._pairs().items():
            if v < 25 or key in self._feuds():
                continue
            a, b = key.split("|")
            A = self.d["actors"].get(a)
            B = self.d["actors"].get(b)
            if not A or not B or not A.get("awake", True) or not B.get("awake", True):
                continue
            if A.get("place") == B.get("place") and A.get("sub") == B.get("sub"):
                continue
            if any(x["start"] <= at < x["end"] for x in (self.d.get("overrides", {}) or {}).get(a, [])):
                continue
            if any(x["start"] <= at < x["end"] for x in (self.d.get("overrides", {}) or {}).get(b, [])):
                continue
            cands.append((a, b))
        if not cands:
            return
        a, b = cands[int(self.rnd.random() * len(cands))]
        if self.rnd.random() < 0.5:
            a, b = b, a
        B = self.d["actors"][b]
        place, sub = B.get("place"), B.get("sub")
        span = self.d["places"].get(place, {}).get("subs", {}).get(sub) or {"w": 8, "h": 8}
        self.d.setdefault("overrides", {}).setdefault(a, []).append({
            "start": at, "end": at + 90, "place": place, "sub": sub,
            "act": "来找%s" % b})
        A = self.d["actors"][a]
        A["place"], A["sub"] = place, sub
        A["xy"] = [max(1, span["w"] // 2 - 2), max(1, span["h"] // 2)]
        text = "%s特地来找%s，两人说了一阵话" % (a, b)
        self.d.setdefault("visits", []).append({"t": at, "a": a, "b": b, "place": place, "sub": sub})
        self.d["visits"] = self.d["visits"][-40:]
        self._rel_add(a, b, 1)
        self.add_fact(text, visible=0.55, sub=sub, kind="visit", at=at)
        if self.place_of(self.player) == place:
            self.narration.append("串门：%s" % text)

    def _room_lines(self, at):
        """同房的人按关系档位跟你互动：熟人搭话、陌生人敷衍、宿敌没好脸。"""
        me = self.actor(self.player) or {}
        if not me.get("awake", True):
            return
        here = [n for n in self.actors_in(awake_only=True) if n != self.player]
        if not here:
            return
        mood = int(me.get("mood", 0))
        p = max(0.04, min(0.62, 0.18 + mood / 200.0))
        if self.rnd.random() > p:
            return
        n = here[int(self.rnd.random() * len(here))]
        v = self._rel(self.player, n)
        a = self.actor(n) or {}
        aff = a.setdefault("aff", {})
        if int(me.get("drunk", 0)) >= 60 and self.rnd.random() < 0.25:
            text = "%s跟你说了两句，你答得有点含糊，自己先笑了" % n
            aff[self.player] = max(-100, int(aff.get(self.player, 0)) - 1)
            self.add_fact(text, visible=0.35, sub=a.get("sub"), kind="chat", at=at)
            self.narration.append("同房：%s" % text)
            return
        if v >= 25:
            text = "%s在你旁边坐下，顺手把茶推过来，跟你说了几句体己话" % n
            aff[self.player] = min(100, int(aff.get(self.player, 0)) + 1)
            kind = "chat"
        elif v >= 8:
            text = "%s过来搭话，聊了几句村里最近的事" % n
            aff[self.player] = min(100, int(aff.get(self.player, 0)) + 1)
            kind = "chat"
        elif v >= -14:
            text = "%s朝你点了个头，没多说什么" % n
            kind = "nod"
        elif v >= -29:
            text = "%s哼了一声，往旁边挪了两步" % n
            kind = "cold"
        else:
            text = "%s盯着你看了一会儿，手按在腰间的家伙上" % n
            kind = "cold"
        self.add_fact(text, visible=0.35, sub=a.get("sub"), kind=kind, at=at)
        self.narration.append("同房：%s" % text)

    def _npc_world_talk(self, at):
        """NPC 在同一子区域碰面时交换消息：关系越好越肯说，冤家不说话、偶尔吵一句。"""
        groups = {}
        for name, a in self.d["actors"].items():
            if name == self.player or not a.get("awake", True):
                continue
            groups.setdefault((a.get("place"), a.get("sub")), []).append(name)
        facts = self.d.get("facts") or []
        for (place, sub), names in groups.items():
            if len(names) < 2:
                continue
            pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
            self.rnd.shuffle(pairs)
            for a, b in pairs[:3]:
                rel = self._rel(a, b)
                if self._feud(a, b) or rel <= -30:
                    if self.rnd.random() < 0.10:
                        txt = "%s和%s在%s起了口角" % (a, b, sub)
                        self.add_fact(txt, visible=0.5, sub=sub, kind="clash", at=at)
                        self._mood(a, -1)
                        self._mood(b, -1)
                    continue
                p = 0.25 + max(-0.15, min(0.55, rel / 160.0))
                for f in reversed(facts[-40:]):
                    known = f.get("known") or []
                    if b in known:
                        continue
                    if f.get("kind") in ("arrive", "walk", "use"):
                        continue
                    if self.day - f["day"] > 2:
                        continue
                    if self.rnd.random() >= p:
                        continue
                    known.append(b)
                    f["known"] = known
                    f.setdefault("via", {})[b] = a
                    f["gossip"] = f.get("gossip", 0) + 1
                    break

    def _mood(self, name, delta):
        a = self.actor(name)
        if a:
            a["mood"] = max(-100, min(100, int(a.get("mood", 0)) + delta))

    # 模板：(一句话, 显目度, 世界变量增减, 副作用)
    # 副作用：("aff",n) ("body",n) ("mood",n) ("satiety",n) ("drunk",n) ("coins",n)
    #        ("feud",天数,"原因")
    EVENT_BANK = {
        "shrine": [
            ("{w}在神社门口摆了一排捡来的小石头", 0.35, {"神社香火": 1}, None),
            ("{w}把供品分了一半给路过的狐狸", 0.45, {"神社香火": 2}, None),
            ("{w}在赛钱箱前站了很久，最后什么也没投", 0.30, {}, None),
            ("{w}把石阶重新扫了一遍，扫完又觉得没扫干净", 0.30, {"神社香火": 1}, ("body", -2)),
            ("{w}把赛钱箱底下卡住的硬币抠了出来", 0.35, {"神社香火": 2}, ("coins", 2)),
            ("{w}在神殿里点了一炷香，坐了一会儿才走", 0.30, {"神社香火": 2}, ("mood", 2)),
            ("{w}把倒在路边的石灯笼扶正了", 0.30, {"神社香火": 1}, None),
        ],
        "village": [
            ("{w}在集市上为了一把菜刀跟人争起来", 0.55, {"村中警戒": 2}, ("feud", 2, "为了一把菜刀")),
            ("{w}在告示板前贴了张寻物启事", 0.40, {}, None),
            ("{w}把喝醉的熟人一路拖回了家", 0.35, {}, ("aff", 2)),
            ("{w}在铃奈庵门口跟店主聊了半天，最后什么也没买", 0.30, {}, None),
            ("{w}在寺子屋外头等孩子下课", 0.30, {}, ("mood", 1)),
            ("{w}帮人把翻倒的车扶起来，袖子蹭了一身灰", 0.35, {"村中警戒": -1}, ("body", -1)),
            ("{w}在鲵吞亭里坐了一下午，酒钱付了两次", 0.45, {}, ("drunk", 8)),
            ("{w}把集市上断掉的秤杆换了根新的", 0.30, {"村中警戒": -1}, None),
            ("{w}和卖菜的老婆婆为了几文钱讲了半天价", 0.35, {}, None),
        ],
        "mansion": [
            ("{w}把馆里的窗帘全拆下来洗了", 0.45, {}, ("body", -2)),
            ("{w}又没敲门就进了图书馆", 0.40, {}, None),
            ("{w}和门房吵了两句，因为来访簿上没写名字", 0.50, {}, ("feud", 1, "来访簿上没写名字")),
            ("{w}在厨房里研究了一晚上的甜点", 0.35, {}, ("satiety", 6)),
            ("{w}把走廊的地板擦得能照出人影", 0.30, {}, ("body", -2)),
            ("{w}在藏书室里发现一本没登记过的书", 0.45, {}, ("mood", 2)),
        ],
        "water": [
            ("{w}从水里捞上来一只湿透的鞋", 0.40, {}, None),
            ("{w}对着水面发呆，手里的鱼溜了", 0.30, {}, None),
            ("{w}在岸边和一艘空船较了半天劲", 0.35, {}, None),
            ("{w}在湖边洗了把脸，水凉得吸了口气", 0.25, {}, ("body", 1)),
            ("{w}绕着湖走了一圈，什么也没找到", 0.30, {}, ("body", -2)),
            ("{w}在河滩上捡到一截被水泡白的绳子", 0.35, {}, None),
        ],
        "mountain": [
            ("{w}在山道上滑了一跤，滚了一身土", 0.45, {}, ("body", -2)),
            ("{w}用相机拍到了什么，自己先乐了半天", 0.55, {}, ("mood", 2)),
            ("{w}在半山腰停下来，看了很久的云", 0.30, {}, None),
            ("{w}在瀑布底下站了一会儿，回来时头发还在滴水", 0.35, {}, None),
            ("{w}把挡路的大石头挪到了道边", 0.35, {}, ("body", -2)),
            ("{w}在山道上遇到人，指了路又忘了自己要去哪", 0.30, {}, None),
        ],
        "wild": [
            ("{w}在竹林里迷了路，走了小半个时辰才出来", 0.40, {}, ("body", -3)),
            ("{w}在花田边上睡着了，醒来满身都是花瓣", 0.35, {}, ("mood", 1)),
            ("{w}追着一只不认识的妖精跑远了", 0.45, {}, None),
            ("{w}在林子里捡了一兜能吃的菌子", 0.35, {}, ("satiety", 5)),
            ("{w}被什么声音吓了一跳，在原地站了好一会儿", 0.40, {}, ("mood", -2)),
        ],
        "other": [
            ("{w}一个人坐了很久", 0.25, {}, None),
            ("{w}把随身的包翻了一遍，像在清点什么", 0.20, {}, None),
            ("{w}和路过的人闲扯了几句就散了", 0.30, {}, None),
            ("{w}在路边蹲着看蚂蚁搬东西", 0.20, {}, None),
        ],
    }

    PLACE_EVENTS = {
        "博丽神社": [
            ("{w}把赛钱箱里的硬币一枚枚码好", 0.35, {"神社香火": 2}, ("coins", 3)),
            ("{w}在仓库里翻出半坛旧酒，尝了一口就皱眉", 0.35, {}, ("drunk", 4)),
            ("{w}把廊下的矮桌擦了一遍，又摆上茶具", 0.30, {}, None),
        ],
        "人类村落": [
            ("{w}在寺子屋帮孩子们默写，最后自己先睡着了", 0.40, {}, ("body", -1)),
            ("{w}在鲵吞亭替人垫了酒钱", 0.40, {}, ("feud", 1, "酒钱没还")),
            ("{w}在集市上支了个摊，半天没开张", 0.30, {}, None),
        ],
        "红魔馆": [
            ("{w}在图书馆整理了一上午的书，抽出一本又插回去", 0.30, {}, None),
            ("{w}把馆里的钟全拨快了一刻钟", 0.35, {}, None),
            ("{w}在后厨试做新点心，厨房飘出焦味", 0.45, {}, ("satiety", 4)),
        ],
        "白玉楼": [
            ("{w}在庭园里修剪了一整排枯枝", 0.30, {}, ("body", -2)),
            ("{w}对着石阶上落的花站了很久", 0.30, {}, None),
            ("{w}在楼里翻旧账本，翻到一半就叹气", 0.35, {}, ("mood", -1)),
        ],
        "永远亭": [
            ("{w}在药房里称了一下午的药", 0.30, {}, None),
            ("{w}被兔子们围住，口袋里塞满了不知名的草", 0.40, {}, None),
            ("{w}在诊室门口贴了张新的出诊时间", 0.25, {}, None),
        ],
        "香霖堂": [
            ("{w}把货架上的东西重新标了一遍价", 0.30, {}, None),
            ("{w}在柜台后打了个盹，有客人来也没醒", 0.35, {}, ("body", 1)),
            ("{w}从仓库里搬出一台谁都不认识的旧机器", 0.45, {}, None),
        ],
        "守矢神社": [
            ("{w}在参拜道上扫了半天落叶", 0.30, {"神社香火": 1}, ("body", -2)),
            ("{w}在御柱上系了新的注连绳", 0.35, {"神社香火": 2}, None),
        ],
        "地灵殿": [
            ("{w}在殿里擦了半天的地", 0.30, {}, ("body", -2)),
            ("{w}被宠物们缠着喂了一上午的食", 0.35, {}, None),
        ],
    }

    @staticmethod
    def _cat_of(place):
        for key, words in (("shrine", ("神社", "祠")), ("mansion", ("红魔馆", "白玉楼", "永远亭", "邸")),
                           ("village", ("村落", "村", "集")), ("water", ("湖", "河", "泉", "川")),
                           ("mountain", ("山", "瀑布", "涧")), ("wild", ("森林", "竹林", "花田", "丘"))):
            if any(w in place for w in words):
                return key
        return "other"

    def _purge_feuds(self):
        for key in list(self._feuds()):
            if self._feuds()[key].get("until", 0) <= self.minutes:
                self._end_feud(key)

    def _npc_events(self, at):
        """NPC 自己在过日子：按地点类型长出小事，写进事实，0 调用。"""
        if at % 60:
            return
        self._purge_feuds()
        places = [p for p in self.d["places"]
                  if any(a.get("place") == p for n, a in self.d["actors"].items()
                         if n != self.player and a.get("awake", True))]
        self.rnd.shuffle(places)
        fired = 0
        for place in places:
            if fired >= 2 or self.rnd.random() > 0.55:
                continue
            names = [n for n, a in self.d["actors"].items()
                     if a.get("place") == place and n != self.player and a.get("awake", True)]
            if not names:
                continue
            bank = self.PLACE_EVENTS.get(place) or self.EVENT_BANK[self._cat_of(place)]
            tmpl, vis, flag, act = bank[int(self.rnd.random() * len(bank))]
            who = names[int(self.rnd.random() * len(names))]
            if act and act[0] == "feud" and len(names) < 2:
                continue
            text = tmpl.format(w=who)
            a = self.actor(who) or {}
            self.add_fact(text, visible=vis, sub=a.get("sub"), kind="ambient", at=at)
            for k, dv in flag.items():
                if k in self.d["flags"]:
                    self.d["flags"][k] = max(-100, min(100, int(self.d["flags"][k]) + dv))
            if act:
                kind, val = act[0], act[1]
                if kind == "aff":
                    others = [n for n in names if n != who]
                    if others:
                        tgt = others[int(self.rnd.random() * len(others))]
                        aff = (self.actor(who) or {}).setdefault("aff", {})
                        aff[tgt] = max(-100, min(100, int(aff.get(tgt, 0)) + val))
                elif kind == "feud":
                    others = [n for n in names if n != who]
                    if others:
                        tgt = others[int(self.rnd.random() * len(others))]
                        if not self._feud(who, tgt):
                            self._start_feud(who, tgt, val, act[2] if len(act) > 2 else "一点小事")
                elif kind == "coins":
                    a["coins"] = max(0, int(a.get("coins", 0)) + val)
                else:
                    a[kind] = max(-100 if kind != "body" else 0,
                                  min(100, int(a.get(kind, 0)) + val))
            if a.get("place") == self.here_place() and a.get("sub") == self.here_sub():
                self.narration.append("旁边：%s" % text)
            fired += 1

    def _hour_tick(self, at):
        m = at % 1440
        for name, a in self.d["actors"].items():
            sl = a.get("sleep") or [1380, 360]
            s, e = sl[0], sl[1]
            asleep = (s <= m or m < e) if s > e else (s <= m < e)
            a["awake"] = not asleep
            if asleep:
                a["body"] = min(100, a.get("body", 60) + 6)
            elif m >= 360:
                a["body"] = max(0, a.get("body", 60) - 4)
            if m >= 360 and m < 1380:
                a["satiety"] = max(0, a.get("satiety", 60) - 2)
                if a.get("satiety", 100) < 15:
                    a["mood"] = max(-100, a.get("mood", 0) - 1)
                if a.get("satiety", 100) <= 0:
                    a["body"] = max(0, a.get("body", 60) - 2)
            # 酒醒：每小时降 2 点醉意
            if a.get("drunk", 0) > 0:
                a["drunk"] = max(0, a.get("drunk", 0) - 2)
            # 灵力：神社里回得快，睡着回一点，饿着回不动
            if a.get("satiety", 100) <= 0:
                pass
            elif a.get("place") in FORTUNE_SPOTS and not asleep:
                a["spirit"] = min(100, a.get("spirit", 60) + 3)
            elif asleep:
                a["spirit"] = min(100, a.get("spirit", 60) + 2)
            if m < 360 or m >= 1380:
                a["awake"] = False

    # ---------------------------------------------------------- 状态卡
    def seed_relations_for(self, name):
        """新加进来的角色（或删过 aff 的人）：按世界数据里的正典配对补一份初始好感。"""
        name = self._actor_name(name)
        a = self.d["actors"].get(name)
        if not a:
            return None
        a.setdefault("aff", {})
        meta = self.d.get("meta") or {}
        tiers = meta.get("relation_tiers") or {}
        for row in meta.get("relation_pairs") or []:
            x, y, tier = row[0], row[1], row[2]
            if name not in (x, y):
                continue
            other = y if name == x else x
            if other not in self.d["actors"]:
                continue
            v = int(tiers.get(tier, 0))
            if other not in a["aff"]:
                a["aff"][other] = v
            if name not in self.d["actors"][other].setdefault("aff", {}):
                self.d["actors"][other]["aff"][name] = v
        return a

    def set_player(self, name):
        """换个视角：存档里的 player 改掉，缺关系的人顺手补上。"""
        n = self._actor_name(name)
        if not n or n not in self.d["actors"]:
            return None
        self.d["player"] = n
        self.seed_relations_for(n)
        return n


    # ------------------------------------------------------------ 字符画地图
    @staticmethod
    def _door_lines(links, width):
        out, line, first = [], "", True
        for i, piece in enumerate(links):
            cand = (line + "、" + piece) if line else piece
            room = width - (6 if first else 4)
            if _dw(cand) > room and line:
                out.append(("门：" if first else "    ") + line)
                first = False
                line = piece
            else:
                line = cand
        if line:
            out.append(("门：" if first else "    ") + line)
        return out

    def tilemap(self, width=92, max_h=20):
        """当前子区域的 2D 格子图：每格 2 字符宽，人和物体直接写名字，名字一定写全。"""
        me = self.actor(self.player) or {}
        loc, cur = me.get("place"), me.get("sub")
        pdata = self.d.get("places", {}).get(loc) or {}
        dims = (pdata.get("subs") or {}).get(cur) or {}
        w, h = int(dims.get("w") or 0), int(dims.get("h") or 0)
        if not w or not h:
            return []
        avail = max(8, (width - 2) // 2)
        avail_h = max(4, max_h - 3)
        k = 1
        while (w + k - 1) // k > avail or (h + k - 1) // k > avail_h:
            k += 1
        gw, gh = (w + k - 1) // k, (h + k - 1) // k
        colw = gw * 2

        def cell(ch):
            return ch if _dw(ch) == 2 else ch + " "

        def new_canvas(dots):
            return [(["· "] * gw if dots else ["  "] * gw), [False] * gw]

        row_lines = {}

        def put(canvas, xc, text):
            cells, occ = canvas
            if len(text) > gw:
                return False
            if xc + len(text) > gw:
                xc = max(0, gw - len(text))
            if any(occ[xc + i] for i in range(len(text))):
                return False
            for i, ch in enumerate(text):
                cells[xc + i] = cell(ch)
                occ[xc + i] = True
            return True

        def put_row(y, xc, text):
            lines = row_lines.setdefault(y, [new_canvas(True)])
            for cv in lines:
                if put(cv, xc, text):
                    return
            if len(text) > gw:
                rest = text
                while rest:
                    chunk, rest = rest[:gw], rest[gw:]
                    lines.append(new_canvas(False))
                    put(lines[-1], 0, chunk)
                return
            cv = new_canvas(False)
            lines.append(cv)
            put(cv, xc, text)

        names = [n for n in self.actors_in(sub=cur, place=loc) if n == self.player]
        names += [n for n in self.actors_in(sub=cur, place=loc) if n != self.player]
        for n in names:
            a = self.actor(n) or {}
            xy = a.get("xy") or [w // 2, h // 2]
            label = ("★" if n == self.player else "") + n
            put_row(int(xy[1]) // k, int(xy[0]) // k, label)
        for o in self.objects_in(sub=cur, place=loc):
            xy = o.get("xy") or [0, 0]
            put_row(int(xy[1]) // k, int(xy[0]) // k, o.get("label") or "?")

        rows = ["+" + "-" * colw + "+"]
        for y in range(gh):
            for cv in row_lines.get(y, [new_canvas(True)]):
                rows.append("|" + "".join(cv[0]) + "|")
        rows.append("+" + "-" * colw + "+")
        rows.insert(0, _clip("%s·%s %d×%d" % (loc, cur, w, h), width))
        note = "★你　其余字是人名或物名　每格 2 字符宽"
        note += ("；缩格 %d×%d" % (k, k)) if k > 1 else "；未缩格"
        note += "；写全（挤不下就换行）"
        rows.append(_clip(note, width))
        return rows

    def local_map(self, width=62):
        """当前地点的局部地图：每个子区域一个小方块，标出人和东西。"""
        me = self.actor(self.player) or {}
        place = me.get("place")
        cur = me.get("sub")
        pdata = self.d.get("places", {}).get(place)
        if not pdata:
            return []
        submap = pdata.get("subs") or {}
        names = list(submap)
        if not names:
            return []
        doors = pdata.get("doors") or []
        bw = max(16, min(24, max((_dw(n) for n in names), default=4) + 9))
        cols = max(1, (width + 2) // (bw + 2))
        rows = []
        for i in range(0, len(names), cols):
            chunk = names[i:i + cols]
            boxes = []
            for nm in chunk:
                inner = bw - 2
                title = ("▸" if nm == cur else "") + nm
                dims = submap.get(nm) or {}
                if dims.get("w"):
                    tag = "%d×%d" % (dims["w"], dims["h"])
                    if _dw(title) + _dw(tag) + 2 <= inner:
                        title = title + " " + tag
                lines = ["┌" + _pad(_fit(title, inner), inner) + "┐"]
                act = []
                for n in self.actors_in(sub=nm, place=place):
                    a = self.actor(n) or {}
                    if n == self.player:
                        act.append("●你")
                    else:
                        act.append(("○" if a.get("awake", True) else "◌") + n)
                act_txt = ""
                for piece in act:
                    cand = (act_txt + " " + piece).strip()
                    if _dw(cand) > inner:
                        act_txt = _clip(cand, inner)
                        break
                    act_txt = cand
                objs = ["·" + o.get("label", "?")
                        for o in self.objects_in(sub=nm, place=place)]
                obj_txt = ""
                shown = 0
                for piece in objs:
                    cand = (obj_txt + " " + piece).strip()
                    if _dw(cand) > inner:
                        rest = len(objs) - shown
                        obj_txt = _clip(obj_txt + " …+%d" % rest, inner)
                        break
                    obj_txt, shown = cand, shown + 1
                body = []
                if act_txt:
                    body.append(act_txt)
                if obj_txt:
                    body.append(obj_txt)
                if not body:
                    body.append("——")
                for txt in body[:2]:
                    lines.append("│" + _pad(_clip(txt, inner), inner) + "│")
                while len(lines) < 4:
                    lines.append("│" + " " * inner + "│")
                lines.append("└" + "─" * inner + "┘")
                boxes.append(lines)
            for r in range(5):
                rows.append(" ".join(b[r] for b in boxes))
        links = ["%s—%s" % (a, b) for a, b in doors]
        if links:
            rows.extend(self._door_lines(links, width))
        rows.append("▸当前  ●你  ○醒着  ◌睡着  ·物体")
        return rows

    def surround_info(self, width=92):
        """周围空间：同地点其它子区域（人/物数）、门、可去的地点（步行分钟）。"""
        me = self.actor(self.player) or {}
        place, cur = me.get("place"), me.get("sub")
        pdata = self.d.get("places", {}).get(place) or {}
        out = []
        subs = pdata.get("subs") or {}
        if len(subs) > 1:
            bits = []
            for nm in subs:
                if nm == cur:
                    continue
                ppl = len(self.actors_in(sub=nm, place=place))
                objs = len(self.objects_in(sub=nm, place=place))
                bits.append("%s(%d人/%d物)" % (nm, ppl, objs))
            out.append(" 同地点其它区域：" + "、".join(bits))
        doors = pdata.get("doors") or []
        near = [b for a, b in doors if a == cur] + [a for a, b in doors if b == cur]
        if near:
            out.append(" 这间连着：" + "、".join(dict.fromkeys(near)))
        ns = [(p, m) for p, m in self.neighbors(place) if m < 999][:6]
        if ns:
            out.append(" 出去可去：" + "、".join("%s(%d分)" % (p, m) for p, m in ns[:6]))
        return [_clip(x, width) for x in out]

    def describe_state(self):
        me = self.actor(self.player) or {}
        lines = []
        lines.append("时间：第 %d 天 %02d:%02d" % self.fmt())
        ident = me.get("identity") or "/".join(me.get("tags", []))
        if me.get("ability"):
            ident = ident + "，" + me["ability"]
        lines.append("你：%s（%s）体力%d 灵力%d 心情%+d 醉意%d 饱食%d 文%d"
                     % (self.player, ident, me.get("body", 0), me.get("spirit", 60),
                        me.get("mood", 0), me.get("drunk", 0), me.get("satiety", 0), me.get("coins", 0)))
        hints = []
        if me.get("body", 100) < 20:
            hints.append("你累得眼皮发沉，走远路会慢很多")
        if me.get("satiety", 100) < 15:
            hints.append("肚子在叫，再不吃要掉体力")
        if me.get("drunk", 0) >= 60:
            hints.append("酒劲上头，说话和走路都不太稳")
        if me.get("spirit", 100) < 20:
            hints.append("灵力见底，用不了几次符卡")
        if hints:
            lines.append("体征：" + "；".join(hints))
        lines.append("位置：%s·%s" % (me.get("place"), me.get("sub")))
        bag = [it.get("label") for it in self.items_of()]
        lines.append("身上：" + ("、".join(bag) if bag else "空着手"))
        subs = self.subs()
        ps = me.get("place")
        doors = [d for d in (self.d["places"].get(ps, {}).get("doors") or [])]
        reach = []
        for s in subs:
            if s == me.get("sub"):
                continue
            if any((a == me.get("sub") and b == s) or (b == me.get("sub") and a == s) for a, b in doors):
                reach.append(s)
        if reach:
            lines.append("本地点能去的子区域：%s（其他子区域没门通）" % "、".join(reach))
        objs = self.objects_in()
        if objs:
            lines.append("附近：" + "、".join(self.object_view(o) for o in objs[:10]))
        here = [n for n in self.actors_in(awake_only=False) if n != self.player]
        if here:
            bits = []
            for n in here[:8]:
                a = self.actor(n)
                v = self._rel(self.player, n)
                bits.append("%s（%s，%s %+d）"
                            % (n, "醒着" if a.get("awake", True) else "睡着",
                               rel_label(v), v))
            lines.append("同房间里：" + "、".join(bits))
        else:
            lines.append("同房间里：没有别人")
        others = [n for n in self.actors_at(ps) if n != self.player]
        link = []
        for i, a in enumerate(others):
            for b in others[i + 1:]:
                v = self._rel(a, b)
                if abs(v) >= 8:
                    link.append((abs(v), a, b, v))
        link.sort(reverse=True)
        if link:
            lines.append("他们之间：" + "、".join(
                "%s—%s %s(%+d)" % (a, b, rel_label(v), v)
                for _, a, b, v in link[:3]))
        vs = [x for x in (self.d.get("visits") or []) if x.get("place") == ps]
        if vs:
            lines.append("最近串门：" + "；".join(
                "%s来找%s" % (x["a"], x["b"]) for x in vs[-2:]))
        same_place = [n for n in self.actors_at(ps) if n != self.player and n not in here]
        if same_place:
            lines.append("同一地点别处：" + "、".join(same_place[:8]))
        nbs = self.neighbors()[:6]
        if nbs:
            lines.append("从这里出发（步行分钟）：" + "、".join("%s %d" % (n, w) for n, w in nbs))
        lines.append("世界：" + " ".join("%s%d" % (k, v) for k, v in self.d["flags"].items()))
        recent = [f for f in self.d["facts"][-3:]]
        if recent:
            lines.append("最近发生：" + "；".join(f["text"] for f in recent))
        heard = []
        for f in reversed(self.d["facts"][-60:]):
            sp = [n for n in (f.get("known") or []) if n != self.player]
            if sp and f.get("kind") not in ("arrive", "walk"):
                heard.append("%s（%d 人在说）" % (f["text"], len(sp)))
            if len(heard) >= 2:
                break
        if heard:
            lines.append("村里在传：" + "；".join(reversed(heard)))
        feuds = []
        for f in self._feuds().values():
            if f.get("until", 0) <= self.minutes:
                continue
            a, b = f.get("a"), f.get("b")
            if self.player in (a, b) or a in here or b in here:
                left = max(0, f["until"] - self.minutes)
                feuds.append("%s 与 %s 不睦（%s，还要 %d 小时）"
                             % (a, b, f.get("reason", "一点小事"), int(left // 60)))
        if feuds:
            lines.append("不睦：" + "；".join(feuds[:3]))
        return "\n".join(lines)

    # ---------------------------------------------------------- 改状态
    def _check_target(self, me, o, ignore_hold=False):
        holder = o.get("in_use")
        if holder and holder != self.player and not ignore_hold:
            return "「%s」正被%s用着，等一下或换一样" % (o.get("label"), holder)
        if o.get("place") != me.get("place"):
            return "「%s」不在%s，你现在在%s" % (o.get("label"), o.get("place"), me.get("place"))
        if o.get("sub") != me.get("sub"):
            if not self.connected(me.get("sub"), o.get("sub")):
                return "从%s到%s没有门相通" % (me.get("sub"), o.get("sub"))
            me["sub"] = o.get("sub")
            me["xy"] = list(o.get("xy", [1, 1]))[:2]
            self.last_walk = o.get("sub")
        return None

    def apply(self, change):
        if not isinstance(change, dict):
            return "改动必须是对象"
        op = change.get("op")
        me = self.actor(self.player)
        if not me:
            return "玩家不在世界里"
        if op == "obj":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            err = self._check_target(me, o)
            if err:
                return err
            st = change.get("state") or {}
            if not isinstance(st, dict):
                return "state 必须是对象"
            o.setdefault("state", {}).update(st)
            return None
        if op == "new_obj":
            oid = change.get("id") or ("%s:%s:%s" % (me.get("place"), me.get("sub"), change.get("kind", "物件")))
            if oid in self.d["objects"]:
                return "「%s」已经存在" % oid
            self.d["objects"][oid] = {
                "id": oid, "label": change.get("label") or change.get("kind") or "物件",
                "kind": change.get("kind") or "thing",
                "place": me.get("place"), "sub": me.get("sub"),
                "xy": list(me.get("xy", [1, 1]))[:2],
                "state": dict(change.get("state") or {}),
            }
            return None
        if op == "move":
            place = self.resolve_place(change.get("place") or me.get("place"))
            if not place:
                return "没有「%s」这个地方" % change.get("place")
            if place != me.get("place"):
                return "换地点请用 goto"
            sub = self.resolve_sub(place, change.get("sub") or "")
            if not sub:
                return "%s没有「%s」这个子区域（有：%s）" % (place, change.get("sub"), "、".join(self.subs(place)))
            if not self.connected(me.get("sub"), sub):
                return "从%s到%s没有门相通" % (me.get("sub"), sub)
            sub = self._drunk_misstep(place, sub) or sub
            me["sub"] = sub
            sp = self.d["places"][place]["subs"][sub]
            me["xy"] = [max(1, sp["w"] // 2), max(1, sp["h"] // 2)]
            self.add_fact("%s走到了%s·%s" % (self.player, place, sub), visible=0.2, kind="walk")
            return None
        if op == "goto":
            place = self.resolve_place(change.get("place") or "")
            if not place:
                return "没有「%s」这个地方" % change.get("place")
            if place == me.get("place"):
                sub = self.resolve_sub(place, change.get("sub") or "") if change.get("sub") else me.get("sub")
                if sub and sub != me.get("sub"):
                    me["sub"] = sub
                    sp = self.d["places"][place]["subs"][sub]
                    me["xy"] = [max(1, sp["w"] // 2), max(1, sp["h"] // 2)]
                return None
            dist = self.travel_minutes(me.get("place"), place)
            if dist is None:
                return "从%s去不了%s" % (me.get("place"), place)
            tags0 = me.get("tags", [])
            if int(me.get("body", 100)) < 10 and dist > 8 and "飞行" not in tags0 and "瞬移" not in tags0:
                return "你累得抬不动腿，走不了这么远（先歇一会儿，或换条近路）"
            floor = self.travel_floor(change) or 1
            if int(change.get("minutes") or 0) and int(change["minutes"]) < floor:
                return "从这里到%s至少要 %d 分钟，你写的 %d 分钟太快了" % (place, floor, int(change["minutes"]))
            sub = self.resolve_sub(place, change.get("sub") or "") or next(iter(self.d["places"][place]["subs"]))
            me["place"] = place
            me["sub"] = self._drunk_misstep(place, sub)
            sp = self.d["places"][place]["subs"][me["sub"]]
            me["xy"] = [max(1, sp["w"] // 2), max(1, sp["h"] // 2)]
            self.add_fact("%s来到了%s·%s" % (self.player, place, me["sub"]), visible=0.4, kind="travel")
            return None
        if op in ("body", "spirit", "mood", "drunk", "satiety", "coins"):
            who = self.actor(change.get("actor") or self.player)
            if not who:
                return "没有「%s」这个人" % change.get("actor")
            lo, hi = CLAMP[op]
            who[op] = max(lo, min(hi, int(who.get(op, 0)) + int(change.get("delta", 0))))
            return None
        if op == "aff":
            a = self.actor(change.get("actor") or "")
            if not a:
                return "没有「%s」这个人" % change.get("actor")
            other = change.get("target") or self.player
            aff = a.setdefault("aff", {})
            aff[other] = max(-100, min(100, int(aff.get(other, 0)) + int(change.get("delta", 0))))
            return None
        if op == "flag":
            name = change.get("name")
            if name not in self.d["flags"]:
                return "没有「%s」这个变量" % name
            self.d["flags"][name] = max(-100, min(100, int(self.d["flags"][name]) + int(change.get("delta", 0))))
            return None
        if op == "sleep":
            a = self.actor(change.get("actor") or self.player)
            if not a:
                return "没有「%s」这个人" % change.get("actor")
            a["awake"] = bool(change.get("awake", True))
            return None
        if op == "use":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            err = self._check_target(me, o)
            if err:
                return err
            o["in_use"] = self.player
            o["use_until"] = self.minutes + max(1, min(180, int(change.get("minutes") or 20)))
            o.pop("waiters", None)
            return None
        if op == "wait":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            err = self._check_target(me, o, ignore_hold=True)
            if err:
                return err
            mins = max(1, min(180, int(change.get("minutes") or 20)))
            holder = o.get("in_use")
            if not holder or holder == self.player:
                o["in_use"] = self.player
                o["use_until"] = self.minutes + mins
                o.pop("waiters", None)
                return None
            ws = o.setdefault("waiters", [])
            if self.player in ws:
                return "你已经在等「%s」了" % o.get("label")
            if len(ws) >= 6:
                return "等「%s」的人已经排了 %d 个" % (o.get("label"), len(ws))
            ws.append(self.player)
            return None
        if op == "free":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            if o.get("in_use") not in (None, self.player):
                return "「%s」不在你手上" % o.get("label")
            held = [w for w in (o.get("waiters") or []) if w != self.player]
            if o.get("in_use") == self.player:
                o.pop("in_use", None)
                o.pop("use_until", None)
            o["waiters"] = held or []
            if not held:
                o.pop("waiters", None)
            elif held:
                self._hand_over(o, self.minutes)
            return None
        if op == "plan":
            who = self.actor(change.get("actor") or "")
            if not who:
                return "没有「%s」这个人" % change.get("actor")
            wname = self._actor_name(change.get("actor") or "")
            segs = change.get("segments")
            if isinstance(segs, list) and segs:
                segs = segs[:6]
                t0 = self.minutes
                ov = self.d.setdefault("overrides", {}).setdefault(wname, [])
                for seg in segs:
                    if not isinstance(seg, dict):
                        return "segments 里每一项都必须是对象"
                    place = self.resolve_place(seg.get("place") or who.get("place"))
                    if not place:
                        return "没有「%s」这个地方" % seg.get("place")
                    sub = self.resolve_sub(place, seg.get("sub") or "") or next(iter(self.d["places"][place]["subs"]))
                    mins = max(15, min(720, int(seg.get("minutes") or 60)))
                    ov.append({"start": t0, "end": t0 + mins, "place": place, "sub": sub,
                               "act": str(seg.get("act") or "被玩家说动，改了主意")[:40]})
                    t0 += mins
                self.add_fact("%s改了一整天的安排" % wname, visible=0.5, kind="plan")
                return None
            place = self.resolve_place(change.get("place") or who.get("place"))
            if not place:
                return "没有「%s」这个地方" % change.get("place")
            sub = self.resolve_sub(place, change.get("sub") or "") or next(iter(self.d["places"][place]["subs"]))
            mins = max(15, min(720, int(change.get("minutes") or 120)))
            ov = self.d.setdefault("overrides", {}).setdefault(wname, [])
            ov.append({"start": self.minutes, "end": self.minutes + mins,
                       "place": place, "sub": sub,
                       "act": str(change.get("act") or "被玩家说动，改了主意")[:40]})
            self.add_fact("%s决定去%s·%s" % (wname, place, sub), visible=0.5, kind="plan")
            return None
        if op == "clear_plan":
            wname = self._actor_name(change.get("actor") or "")
            if not self.actor(wname):
                return "没有「%s」这个人" % change.get("actor")
            (self.d.get("overrides") or {}).pop(wname, None)
            return None
        if op == "eat":
            o = self.obj(change.get("id") or change.get("label") or "")
            if o:
                if o.get("kind") not in FOOD_KINDS:
                    return "「%s」不是能吃的" % o.get("label")
                err = self._check_target(me, o)
                if err:
                    return err
                st = o.setdefault("state", {})
                left = st.get("left")
                if left is not None and int(left) <= 0:
                    return "「%s」已经吃完了" % o.get("label")
                if left is not None:
                    st["left"] = int(left) - 1
                st["eaten"] = True
                me["satiety"] = min(100, int(me.get("satiety", 60)) + 25)
                me["body"] = min(100, int(me.get("body", 60)) + 6)
                self.add_fact("%s吃了些%s" % (self.player, o.get("label")), visible=0.25, kind="eat")
                return None
            for cand in self.objects_in():
                st = cand.get("state") or {}
                if cand.get("kind") in FOOD_KINDS and int(st.get("left", 1)) > 0:
                    return self.apply({"op": "eat", "id": cand["id"]})
            return "这里没有能直接吃的东西（可以花几文钱买）"
        if op == "buy":
            item = str(change.get("item") or "吃食")[:20]
            cost = max(0, min(50, int(change.get("cost") or 4)))
            if int(me.get("coins", 0)) < cost:
                return "你身上只有 %d 文，买不起%s（要 %d 文）" % (int(me.get("coins", 0)), item, cost)
            me["coins"] = int(me.get("coins", 0)) - cost
            me["satiety"] = min(100, int(me.get("satiety", 60)) + 15)
            me["mood"] = max(-100, min(100, int(me.get("mood", 0)) + 1))
            self.add_fact("%s花了 %d 文买%s" % (self.player, cost, item), visible=0.2, kind="buy")
            return None
        if op == "drink":
            o = self.obj(change.get("id") or change.get("label") or "")
            if o:
                if o.get("kind") not in ("sake", "sake_jar", "bottle", "wine"):
                    return "「%s」不是酒" % o.get("label")
                err = self._check_target(me, o)
                if err:
                    return err
                st = o.setdefault("state", {})
                if int(st.get("remaining", 1)) <= 0:
                    return "「%s」已经空了" % o.get("label")
                st["remaining"] = int(st.get("remaining", 1)) - 1
                name = o.get("label")
            else:
                name = "酒"
            me["drunk"] = min(100, int(me.get("drunk", 0)) + 12)
            me["satiety"] = min(100, int(me.get("satiety", 60)) + 3)
            me["mood"] = max(-100, min(100, int(me.get("mood", 0)) + 1))
            self.add_fact("%s喝了点%s" % (self.player, name), visible=0.25, kind="drink")
            return None
        if op == "spell":
            name = str(change.get("name") or "").strip()
            spells = me.get("spells") or []
            if not spells:
                return "%s的符卡里没有记录，不能凭空施术" % self.player
            hit = None
            for sp in spells:
                if name and (name == sp or name in sp or sp.endswith(name)):
                    hit = sp
                    break
            if not hit:
                return "「%s」不在你的符卡里（有：%s）" % (name, "、".join(spells))
            if int(me.get("spirit", 60)) < 12:
                return "灵力不够了（要 12 点，现在 %d 点），歇一歇或回神社" % int(me.get("spirit", 60))
            me["spirit"] = max(0, int(me.get("spirit", 60)) - 12)
            me["body"] = max(0, int(me.get("body", 60)) - 2)
            tgt = change.get("target")
            if tgt:
                a = self.actor(tgt)
                if not a:
                    return "没有「%s」这个人" % tgt
                if change.get("attack"):
                    a["body"] = max(0, int(a.get("body", 60)) - 8)
                    a["mood"] = max(-100, int(a.get("mood", 0)) - 8)
                    aff = a.setdefault("aff", {})
                    aff[self.player] = max(-100, int(aff.get(self.player, 0)) - 10)
                    self.add_fact("%s对%s用了%s，两个人打了起来" % (self.player, tgt, hit),
                                  visible=0.7, kind="fight")
                else:
                    a["mood"] = min(100, int(a.get("mood", 0)) + 2)
                    self.add_fact("%s对%s用了%s，像是打个招呼" % (self.player, tgt, hit),
                                  visible=0.4, kind="spell")
                return None
            if me.get("place") in FORTUNE_SPOTS and "神社香火" in self.d["flags"]:
                self.d["flags"]["神社香火"] = max(-100, min(100, int(self.d["flags"]["神社香火"]) + 2))
            self.add_fact("%s用了%s" % (self.player, hit), visible=0.5, kind="spell")
            return None
        if op == "give":
            label = str(change.get("label") or change.get("item") or "")[:20]
            if not label:
                return "要给的东西得有名字"
            to = self._actor_name(change.get("to") or self.player)
            target = self.actor(to)
            if not target:
                return "没有「%s」这个人" % change.get("to")
            if change.get("from"):
                gname = self._actor_name(change.get("from"))
                giver = self.actor(gname)
                if not giver:
                    return "没有「%s」这个人" % change.get("from")
                got = self.item_of(label, gname)
                if not got:
                    return "%s身上没有「%s」" % (gname, label)
                giver["items"].remove(got)
                item = got
            else:
                item = {"label": label, "kind": change.get("kind") or "misc",
                        "state": dict(change.get("state") or {})}
            target.setdefault("items", []).append(item)
            if to == self.player:
                self.add_fact("你得到「%s」" % label, visible=0.25, kind="item")
            else:
                self.add_fact("你把「%s」给了%s" % (label, to), visible=0.3, kind="item")
            return None
        if op == "use_item":
            label = str(change.get("label") or change.get("item") or "")[:20]
            it = self.item_of(label)
            if not it:
                return "你身上没有「%s」" % label
            eff = change.get("effect") or {}
            if not isinstance(eff, dict):
                return "effect 必须是对象"
            for k in ("body", "spirit", "mood", "drunk", "satiety", "coins"):
                if k in eff:
                    lo, hi = CLAMP[k]
                    me[k] = max(lo, min(hi, int(me.get(k, 0)) + int(eff[k])))
            self.add_fact("你用了「%s」" % label, visible=0.15, kind="item")
            if change.get("consume", True):
                me["items"].remove(it)
            return None
        if op == "drop":
            label = str(change.get("label") or change.get("item") or "")[:20]
            it = self.item_of(label)
            if not it:
                return "你身上没有「%s」" % label
            me["items"].remove(it)
            oid = "%s:%s:%s" % (me.get("place"), me.get("sub"), it["label"])
            self.d["objects"][oid] = {
                "id": oid, "label": it["label"], "kind": it.get("kind") or "misc",
                "place": me.get("place"), "sub": me.get("sub"),
                "xy": list(me.get("xy", [1, 1]))[:2], "state": dict(it.get("state") or {}),
            }
            return None
        if op == "fact":
            self.add_fact(str(change.get("text") or "")[:120], visible=float(change.get("visible", 0.5)),
                          sub=me.get("sub"), kind=str(change.get("kind") or "event"))
            return None
        return "未知的改动：%s" % op

    def _drunk_misstep(self, place, sub):
        """醉得厉害时，本地点里可能拐错到另一扇门。"""
        me = self.actor(self.player) or {}
        if int(me.get("drunk", 0)) < 70:
            return sub
        cur = (self.actor(self.player) or {}).get("sub")
        cand = [x for x in self.subs(place) if x != cur and self.connected(cur, x)]
        if not cand or self.rnd.random() > 0.20:
            return sub
        pick = cand[int(self.rnd.random() * len(cand))]
        self.narration.append("你脚步有点飘，拐错了门，进了%s" % pick)
        return pick

    def travel_floor(self, change):
        """goto 到另一处至少要花的分钟（飞行/瞬移按 1 分钟算）。"""
        if not isinstance(change, dict) or change.get("op") != "goto":
            return None
        me = self.actor(self.player) or {}
        place = self.resolve_place(change.get("place") or "")
        if not place or place == me.get("place"):
            return None
        dist = self.travel_minutes(me.get("place"), place)
        if dist is None:
            return None
        tags = me.get("tags", [])
        if "瞬移" in tags:
            return 1
        if "飞行" in tags:
            base = max(1, dist // 8)
        else:
            base = max(1, int(math.ceil(dist * 0.25)))
        body = int(me.get("body", 100))
        if body < 20:
            base = max(base, max(1, int(math.ceil(dist * 0.5))))
        if body < 10:
            base = max(base, dist)
        return base

    # ---------------------------------------------------------- 事实
    def add_fact(self, text, visible=0.5, sub=None, kind="event", at=None):
        if not text:
            return
        t = self.minutes if at is None else int(at)
        self.d["facts"].append({
            "t": t, "day": t // 1440 + 1, "minutes": t % 1440,
            "text": text, "visible": visible, "sub": sub if sub is not None else self.here_sub(),
            "kind": kind, "known": [self.player],
        })
        if len(self.d["facts"]) > 400:
            self.d["facts"] = self.d["facts"][-400:]

    def rumor_on_meet(self, who):
        a = self.actor(who)
        if not a:
            return ""
        for f in reversed(self.d["facts"][-80:]):
            if who in (f.get("known") or []) or f.get("kind") == "arrive":
                continue
            age = self.day - f["day"]
            if age > 3 or age < 0:
                continue
            decay = 1.0 if age == 0 else (0.5 if age == 1 else 0.2)
            p = min(0.95, float(f.get("visible", 0.3)) * decay * 0.7)
            if self.rnd.random() >= p:
                continue
            f.setdefault("known", []).append(who)
            via = (f.get("via") or {}).get(who)
            other = [n for n in (f.get("known") or []) if n != who]
            heard = via or (other[0] if other else "")
            src = ("听%s说，" % heard) if heard and heard != self.player else ""
            return "%s%s%s" % (who, "主动提起：" if not src else "。%s" % src,
                               f["text"].rstrip("。.；;"))
        return ""

    def world_line(self):
        return "　".join("%s%d" % (k, v) for k, v in self.d["flags"].items())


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
