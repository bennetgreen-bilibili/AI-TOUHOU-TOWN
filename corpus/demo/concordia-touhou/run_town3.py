# -*- coding: utf-8 -*-
"""东方小镇 v5：全天日程 + 门禁 + 事件插队（24 小时 · 15 分钟一格）。

v5 与 v4.1 的差别：
  1) 日程来自 routines5.json（make_routines5.py 生成），每段带地点/动作/钟点，
     不是「早中晚三段」再拉伸；人物按钟点出现在该在的地方。
  2) 地点有营业时间（HOURS）：香霖堂 09:00–18:00 且周一休息、寺子屋 08:00–15:00、
     铃奈庵 09:00–19:00、红魔馆 09:00–23:00……关门时外人进不去，日程只能回家。
     大妖怪（紫/蕾米/幽幽子/萃香）不受门禁约束（lawless）。
  3) 事件有精确时刻：提前算出「该出发的时间」，到点前出发、事件开始时抵达；
     事件窗口内被钉在事件地点，结束后自动回日程。
  4) 同场对话有「会话上限」：同一地点 8 格（2 小时）内最多开一场，一场最多 3 句，
     避免两个人站在门口无限对话。
  5) 人在同一地点、同一动作上时按 --act-every 才会再行动一次；动作/地点一变立刻行动。

跑法：
  python run_town3.py --days 1 --dry                 # 只跑日程，不调模型（校验用）
  python run_town3.py --days 1 --act-every 4 --json town5-1d.meta.json
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import random
import re
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "..", "data"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "scripts")))

import abilities as AB  # noqa: E402
import actions as ACT  # noqa: E402
import mapmove as M  # noqa: E402
import run_town2 as T  # noqa: E402

SLOTS, SPH = 96, 4
SLOT_MIN = 15
EXOTIC = ["月之都", "天界", "彼岸", "魔界", "梦境世界", "辉针城"]
_LOG: list[str] = []


def log(t: str) -> None:
    _LOG.append(t)
WEATHERS = ["晴", "多云", "阴", "小雨", "雾"]
KIND_TENSION = {"异变": 2.2, "骚动": 1.6, "祭典": 0.7, "宴会": 0.9, "活动": 0.4, "日常": 0.2}
SEASON_BY_MONTH = {1: "冬", 2: "冬", 3: "春", 4: "春", 5: "春", 6: "夏",
                   7: "夏", 8: "夏", 9: "秋", 10: "秋", 11: "秋", 12: "冬"}
TRAVEL = "路上·"

SCHEDULE = "routines5.json"
_R5 = json.load(open(os.path.join(HERE, SCHEDULE), encoding="utf-8"))
HOURS = _R5["hours"]
R5 = _R5["characters"]
NPC = {n for n, ch in R5.items() if ch.get("role") == "npc"}

EVENTS = json.load(open(os.path.join(HERE, "events.json"), encoding="utf-8"))["events"]
_p = os.path.join(HERE, "events-auto.json")
if os.path.exists(_p):
    EVENTS = EVENTS + json.load(open(_p, encoding="utf-8"))

_db = sqlite3.connect(os.path.join(DATA, "touhou.db"), check_same_thread=False)
_cards = {n: json.loads(j) if j else {} for n, j in _db.execute("SELECT name, card_json FROM characters")}
LOC_DESC = {}
for n, j in _db.execute("SELECT name, json FROM locations"):
    try:
        d = json.loads(j)
        v = d.get("description")
        LOC_DESC[n] = re.sub(r"<[^>]+>", "", str((v[0] if isinstance(v, list) and v else v) or ""))[:70]
    except Exception:
        LOC_DESC[n] = ""
_facts = {}
for subj, claim in _db.execute(
        "SELECT subject, claim FROM extra_facts WHERE verified='支持' "
        "AND length(claim) BETWEEN 12 AND 48 ORDER BY tier"):
    _facts.setdefault(subj, claim)
_db.close()
MAP_NODES = set(M._adj)
LOC_NAMES = sorted(LOC_DESC, key=len, reverse=True)
BLOCKED = collections.Counter()
_BLOCK_SEEN: set[tuple[str, str, int]] = set()


def node(place: str) -> str:
    """把 DB 里的复合地点名对到路网节点（寺子屋/铃奈庵/红魔馆…）。"""
    if place in MAP_NODES:
        return place
    cands = [n for n in MAP_NODES if n in place or place in n]
    return max(cands, key=len) if cands else ""
DISP = {n: re.sub(r"\s*[（(][^)）]*[)）]\s*", "", n) for n in R5}


def escorts_how(mode: str) -> str:
    return {"warp": "隙间直达"}.get(mode, "")


def disp(n: str) -> str:
    return DISP.get(n, n).replace("ruby-cn", "").replace("ruby", "")


# ---------------------------------------------------------------- 时间
def hhmm(slot: int) -> str:
    m = (slot % SLOTS) * 15
    return f"{m // 60:02d}:{m % 60:02d}"


def slot_of(day: int, hour: int, minute: int = 0) -> int:
    return day * SLOTS + hour * SPH + minute // 15


def day_of(slot: int) -> int:
    return slot // SLOTS


def phase_of(slot: int) -> str:
    h = (slot % SLOTS) * 15 // 60
    return "清晨" if 4 <= h < 8 else "上午" if h < 12 else "午后" if h < 17 else "傍晚" if h < 19 else "夜里"


def minutes_of(t: str) -> int:
    if not t:
        return 0
    h, m = [int(x) for x in t.split(":")]
    return h * 60 + m


def hm(mins: int) -> str:
    return f"{mins // 60:02d}:{mins % 60:02d}"


# ---------------------------------------------------------------- 门禁
def is_open(place: str, slot: int) -> bool:
    h = HOURS.get(place)
    if not h:
        return True
    if h.get("closed_weekday") is not None:
        if (day_of(slot) - 1) % 7 == h["closed_weekday"]:   # 0 = 周一
            return False
    cur = (slot % SLOTS) * 15
    a, b = minutes_of(h["open"]), minutes_of(h["close"])
    return a <= cur < b


def keeper_of(place: str) -> str:
    return (HOURS.get(place) or {}).get("keeper", "")


def can_enter(name: str, place: str, slot: int) -> bool:
    if place not in HOURS:      # 没有营业时间的野外/异界：全天可进
        return True
    if is_open(place, slot):
        return True
    if keeper_of(place) == name or node(home_of(name)) == place:   # 店主/住户随时能进
        return True
    return bool((R5.get(name) or {}).get("lawless"))


def places_for(name: str) -> list[str]:
    return list(dict.fromkeys([r["place"] for r in (R5.get(name) or {}).get("plan", [])]))


# ---------------------------------------------------------------- 日程
def home_of(name: str) -> str:
    r = R5.get(name) or {}
    if r.get("home") and r["home"] != "幻想乡·境界":
        return r["home"]
    d = _cards.get(name) or {}
    res = d.get("residence") or []
    if res and res[0].get("loc"):
        return res[0]["loc"]
    return "人类村落"


def race_of(name: str) -> str:
    v = (_cards.get(name) or {}).get("race") or []
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return re.sub(r"<[^>]+>", "", v[0].get("text", ""))
    return ""


def in_sleep(name: str, slot: int) -> bool:
    r = R5.get(name)
    if not r:
        return False
    a, b = minutes_of(r["sleep"][0]), minutes_of(r["sleep"][1])
    cur = (slot % SLOTS) * 15
    return (a <= cur or cur < b) if a > b else (a <= cur < b)


def plan_at(name: str, slot: int) -> tuple[str, str, bool]:
    """(地点, 动作, 是否刚换段)。日程没覆盖的空档 → 在家歇着。"""
    r = R5.get(name)
    if not r:
        return home_of(name), "待在自己的住处", False
    cur = (slot % SLOTS) * 15
    home = home_of(name)
    for seg in r["plan"]:
        a, b = minutes_of(seg["start"]), minutes_of(seg["end"])
        hit = (a <= cur < b) if a < b else (cur >= a or cur < b)   # 跨午夜的段
        if hit:
            # 换段的第一格要报 True，否则移动只剩「每 16 格兜底一次」，
            # 人会滞留在上一段的地方最多 4 小时，嘴上演的却是新一段的戏。
            return seg["place"], seg["act"], cur == a
    return home, "在住处歇着", False


def at_time(name: str, slot: int) -> tuple[str, str, bool, bool]:
    """(地点, 动作, 刚换段, 在睡)。门禁挡住的「想去」改成「在家」。"""
    place, act, changed = plan_at(name, slot)
    sleep = in_sleep(name, slot)
    home = home_of(name)
    if sleep:
        return home, "睡下了", True, True
    raw = place
    place = node(place) or home
    if not can_enter(name, place, slot):
        key = (name, place, day_of(slot))
        if key not in _BLOCK_SEEN:
            _BLOCK_SEEN.add(key)
            BLOCKED[place] += 1
        # 被门禁挡在门外：留在原地，但不要再当成「刚换段」每格重算一次
        # （旧版恒返回 True，被挡的人每 15 分钟就重新行动一次，白烧调用）
        return home, "在住处歇着", False, False
    return place, act, changed, False


def find_place(text: str) -> str:
    """从台词里找地点：DB 里的名字带括号后缀，先按「括号前」的短名匹配。"""
    for n in LOC_NAMES:
        short = n.split("（")[0]
        if short and short in text:
            return n
    for n in LOC_NAMES:
        if n in text:
            return n
    return ""


# ---------------------------------------------------------------- 约定
DAY_OFF = {"明天": 1, "明日": 1, "后天": 2, "改日": 1, "下次": 1}
TIME_WORD = {"凌晨": 4, "一早": 7, "早上": 7, "上午": 9, "中午": 12, "正午": 12,
             "午后": 14, "下午": 15, "傍晚": 18, "黄昏": 18, "晚上": 20, "夜里": 22}
CN_NUM = {"零": 0, "一": 1, "两": 2, "二": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
TIME_RE = re.compile(r"(\d{1,2}|[零一两二三四五六七八九十]{1,3})\s*[点時时:：]\s*(\d{1,2})?")


def parse_when(text: str, now_slot: int) -> tuple[int, str] | None:
    if not re.search(r"明天|明日|后天|改日|下次|\d{1,2}\s*[点時时:：]", text):
        return None
    off = next((v for k, v in DAY_OFF.items() if k in text), 0)
    hour, minute = None, 0
    m = TIME_RE.search(text)
    if m:
        raw = m.group(1)
        hour = int(raw) if raw.isdigit() else CN_NUM.get(raw, 0)
        if m.group(2):
            minute = int(m.group(2))
        if re.search(r"下午|午后|傍晚|黄昏|晚上|夜里|中午|正午", text) and hour < 12:
            hour += 12
    if hour is None:
        for w, h in TIME_WORD.items():
            if w in text:
                hour = h
                break
    if hour is None:
        hour = 15 if off else 20
    hour = max(0, min(23, hour))
    if off == 0 and hour * SPH <= now_slot % SLOTS:
        off = 1
    target = (day_of(now_slot) + off) * SLOTS + hour * SPH + max(0, min(45, minute)) // 15
    return target, f"第{day_of(target)}天 {hhmm(target)}"


# ---------------------------------------------------------------- 状态
REL_STR: dict[tuple[str, str], float] = {}     # (a,b) -> 强度（来自对话/设定）
REL_KIND: dict[tuple[str, str], str] = {}      # (a,b) -> 关系类型（姐妹/主从/宿敌…）


def load_relations(path: str) -> None:
    if not os.path.exists(path):
        return
    try:
        d = json.load(open(path, encoding="utf-8"))
    except Exception:
        return
    for e in d.get("edges") or []:
        a, b = e.get("a"), e.get("b")
        if a and b:
            REL_STR[tuple(sorted((a, b)))] = float(e.get("strength") or 0)
    for it in d.get("labels") or []:
        a, b, k = it.get("a"), it.get("b"), it.get("kind")
        if a and b and k:
            REL_KIND[tuple(sorted((a, b)))] = str(k)


class State:
    def __init__(self, cast: list[str], start_day: int = 1, month: int = 6):
        self.cast = cast
        self.day = start_day
        self.days_run = 0
        self.month = month
        self.weather = ""
        self.tension = 0.0
        self.trust = collections.defaultdict(lambda: 50.0)
        self.mood = {n: 0.0 for n in cast}
        self.rel: dict[str, float] = {}
        self.promises: list[dict] = []
        self.transit: dict[str, dict] = {}
        self.lastdep: dict[str, int] = {}
        self.last_arrive: dict[str, int] = {}
        self.blocked_seen: set[tuple[str, str, int]] = set()
        self.nogo_seen: set[tuple[str, str]] = set()
        self.trip: dict[str, dict] = {}      # 临时出行：目的地 + 待到什么时候
        self.wander_cool: dict[str, int] = {}
        self.nogo: list[tuple[int, str, str, str, str]] = []
        self.stats = {"actions": 0, "moves": 0, "talks": 0, "lines": 0, "events": 0, "appt": 0,
                      "kept": 0, "kept_late": 0, "broken": 0, "late": 0,
                      "travel_min": 0, "blocked": 0, "by_place": collections.Counter(),
                      "by_char": collections.Counter(), "mood_curve": []}
        for a in cast:
            for b in cast:
                if a < b:
                    known = REL_STR.get(tuple(sorted((a, b))))
                    if known:
                        base = max(0.3, min(3.0, known / 50.0))
                    else:
                        base = 0.6 if race_of(a) == race_of(b) else -0.3
                        if home_of(a) == home_of(b):
                            base += 0.5
                    self.rel[f"{a}|{b}"] = round(base, 2)

    def relof(self, a: str, b: str) -> float:
        return max(-3.0, min(3.0, self.rel.get(f"{a}|{b}", self.rel.get(f"{b}|{a}", 0.0))))

    def bump(self, a: str, b: str, dv: float) -> None:
        k = f"{a}|{b}" if f"{a}|{b}" in self.rel else f"{b}|{a}"
        self.rel[k] = max(-3.0, min(3.0, self.rel.get(k, 0.0) + dv))

    def roll_weather(self, rnd: random.Random) -> str:
        # 随机源由主循环按天重播（--seed），供本类内部所有随机决策使用
        self.rnd = random.Random(0)
        self.weather = rnd.choice(WEATHERS)
        return self.weather

    @property
    def season(self) -> str:
        return SEASON_BY_MONTH.get(self.month, "夏")

    # ---------------- 行程 ----------------
    def depart(self, name: str, ctxs: dict, now: int, dest: str) -> int:
        src = ctxs[name].place
        mult, mode, why = AB.speed_of(name)
        # 先去得了再说：月之都/魔界/天界/彼岸不是快慢问题
        rt = M.route(src, dest, mult)
        need = rt["req"]
        if need != "walk":
            ok, why_not = AB.can_go(name, need)
            if not ok:
                n = self.try_ride(name, ctxs, now, dest)
                if n > 0:
                    return n
                if n == 0:          # 有过人，但被拒（try_ride 已记日志）
                    return 0
                self.stats["nogo"] = self.stats.get("nogo", 0) + 1
                key = (name, dest)
                if key not in self.nogo_seen:
                    self.nogo_seen.add(key)
                    self.nogo.append((now, name, src, dest, why_not))
                    log(f"[{hhmm(now)}] 〔去不了〕{name} 想去 {dest}，但{why_not}；只好留在{disp(src)}。")
                return 0
        if mode == "warp" or need in ("moon", "otherworld"):
            mins, n = 15, 1
        else:
            mins, n = rt["minutes"], max(1, math.ceil(rt["minutes"] / SLOT_MIN))
        if n <= 0 or mins <= 0:
            ctxs[name].place = dest
            return 0
        self.stats["travel_min"] += mins
        self.stats["moves"] += 1
        self.transit[name] = {"to": dest, "from": src, "depart": now,
                              "arrive": now + n, "slots": n, "mins": mins, "mode": mode}
        ctxs[name].place = TRAVEL + dest
        return n


    # ---------------- 求人带（不是所有地方都能自己走到） ----------------
    def try_ride(self, name: str, ctxs: dict, now: int, dest: str) -> int:
        src = ctxs[name].place
        need = M.route(src, dest, 1.0)["req"]
        here = [p for p in self.cast
                if p != name and ctxs[p].place == src and p not in self.transit]
        cand = [(self.relof(name, p), p) for p in here if AB.can_go(p, need)[0]]
        if not cand:
            return -1
        cand.sort(reverse=True)
        score, escort = cand[0]
        self.stats["ride_ask"] = self.stats.get("ride_ask", 0) + 1
        accept = score >= 0.3 or (score >= -0.6 and self.rnd.random() < 0.45)  # 种子化
        if not accept:
            self.stats["ride_no"] = self.stats.get("ride_no", 0) + 1
            log(f"[{hhmm(now)}] 〔求带被拒〕{name} 想去 {dest}，{escort} 没答应。")
            self.wander_cool[name] = now + 12
            return 0
        mult, mode, _why = AB.speed_of(escort)
        if mode == "warp" or need in ("moon", "otherworld"):
            mins, n = 15, 1
        else:
            r = M.route(src, dest, mult)
            mins = r["minutes"]
            n = max(1, math.ceil(mins / SLOT_MIN))
        for who in (escort, name):
            self.transit[who] = {"to": dest, "from": src, "depart": now,
                                 "arrive": now + n, "slots": n, "mins": mins,
                                 "mode": mode, "ride": True}
            ctxs[who].place = TRAVEL + dest
        self.stats["rides"] = self.stats.get("rides", 0) + 1
        self.stats["travel_min"] += mins
        self.bump(name, escort, 0.2)
        log(f"[{hhmm(now)}] 〔求带〕{name} 想去 {dest}，拜托 {escort}；"
            f"{escort} 答应了（{mins} 分钟{'，' + escorts_how(mode) if mode == 'warp' else ''}）。")
        return n

    def wander(self, name: str, ctxs: dict, now: int) -> bool:
        """偶然想出去看看：挑一个远地方，能自己到就自己去，到不了就找人带。"""
        if name in self.transit or name in self.trip:
            return False
        if now < self.wander_cool.get(name, -1):
            return False
        dest = self.rnd.choice(EXOTIC)
        src = ctxs[name].place
        r = M.route(src, dest, AB.speed_of(name)[0])
        log(f"[{hhmm(now)}] {name} 忽然想去 {dest} 看看。")
        n = self.depart(name, ctxs, now, dest)
        if n > 0:
            self.trip[name] = {"dest": dest, "until": now + n + self.rnd.randint(2, 4)}
            self.wander_cool[name] = now + 24
        return n > 0

    def arrive(self, name: str, ctxs: dict, now: int) -> dict | None:
        tr = self.transit.pop(name, None)
        if not tr:
            return None
        ctxs[name].place = tr["to"]
        self.last_arrive[name] = now
        if now > tr["arrive"]:
            self.stats["late"] += 1
        ctxs[name].push(f"{hhmm(now)}，你到了{disp(tr['to'])}。")
        return tr

    # ---------------- 约定 ----------------
    def register(self, who: str, others: list[str], line: str, place: str,
                 now_slot: int) -> dict | None:
        if not re.search(r"见|见面|等你|来吧|过来|一起去|碰头|碰面|约好|说好", line):
            return None
        if not (find_place(line) or re.search(r"这里|这边|老地方|原地|神社|村里|村落", line)):
            return None
        when = parse_when(line, now_slot)
        if not when or not others:
            return None
        target, label = when
        to = others[0]
        dest = find_place(line) or place
        p = {"from": who, "to": to, "at": target, "place": dest, "label": label,
             "text": line.strip("「」")[:60], "state": "pending"}
        self.promises.append(p)
        return p

    def settle(self, now_slot: int, ctxs: dict) -> list[str]:
        out = []
        for p in self.promises:
            if p["state"] != "pending" or p["at"] != now_slot:
                continue
            a, b = p["from"], p["to"]
            ok = (ctxs[a].place == p["place"] and ctxs[b].place == p["place"])
            late_ok = False
            if not ok:
                for who in (a, b):
                    tr = self.transit.get(who)
                    if tr and tr["to"] == p["place"] and tr["arrive"] <= p["at"] + 2:
                        late_ok = True
            if ok or late_ok:
                p["state"] = "kept" if ok else "kept_late"
                self.trust[p["to"]] += 5 if ok else 2
                self.mood[p["to"]] = min(1.0, self.mood[p["to"]] + (0.25 if ok else 0.1))
                self.bump(a, b, 0.8 if ok else 0.3)
                self.stats["kept" if ok else "kept_late"] += 1
                out.append(f"〔{'约定兑现' if ok else '迟到但到了'}·{hhmm(now_slot)}〕"
                           f"{disp(a)} 和 {disp(b)} 在{disp(p['place'])}碰面。")
                ctxs[b].push(f"{disp(a)}{'如约' if ok else '迟到了但'}在{disp(p['place'])}出现了。")
            else:
                p["state"] = "broken"
                self.trust[p["to"]] -= 10
                self.mood[p["to"]] = max(-1.0, self.mood[p["to"]] - 0.3)
                self.bump(a, b, -0.9)
                self.tension += 1.2
                self.stats["broken"] += 1
                out.append(f"〔约定落空·{hhmm(now_slot)}〕{disp(a)} 说好{disp(p['place'])}见 "
                           f"{disp(b)}，没出现。")
                ctxs[b].push(f"{disp(a)}没在{disp(p['place'])}出现，你白等了一场。")
        return out

    def close_day(self, ctxs: dict) -> list[str]:
        out, limit = [], (self.day + 1) * SLOTS
        for p in self.promises:
            if p["state"] == "pending" and p["at"] < limit:
                p["state"] = "broken"
                self.trust[p["to"]] -= 8
                self.tension += 0.8
                self.stats["broken"] += 1
                out.append(f"〔约定过期〕{disp(p['from'])} 说好 {p['label']} 在{disp(p['place'])}见 "
                           f"{disp(p['to'])}，没下文。")
        return out

    # ---------------- GM ----------------
    def gm_pick(self, rnd: random.Random):
        cands = [e for e in EVENTS if set(e.get("attract") or []) & set(self.cast)]
        if not cands:
            return None
        if self.tension >= 2.0:
            pool = [e for e in cands if e["kind"] in ("异变", "骚动")] or cands
        else:
            pool = [e for e in cands if e["kind"] not in ("异变",)] or cands
        return rnd.choice(pool)

    def social_mood(self, name: str, here: list[str]) -> float:
        m = self.mood[name] + 0.06 * len(here) + (self.trust[name] - 50) / 200.0
        return max(-1.0, min(1.0, m))

    def mood_word(self, v: float) -> str:
        return "心情很好" if v > 0.5 else "还算平静" if v > 0 else "有点低落" if v > -0.5 else "心里不痛快"

    def decay(self) -> None:
        for k in list(self.mood):
            self.mood[k] *= 0.85
        self.tension = max(0.0, self.tension * 0.7)

    def dump(self, path: str) -> None:
        json.dump({"cast": self.cast, "day": self.day, "month": self.month,
                   "weather": self.weather, "tension": self.tension,
                   "trust": dict(self.trust), "mood": self.mood, "rel": self.rel,
                   "promises": self.promises, "transit": self.transit},
                  open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str, cast: list[str]) -> "State":
        d = json.load(open(path, encoding="utf-8"))
        s = cls(cast or d["cast"], start_day=d["day"])
        for k in ("month", "weather", "tension", "mood", "rel", "promises"):
            if k in d and d[k] is not None:
                setattr(s, k, d[k])
        s.trust.update(d.get("trust") or {})
        return s


class Scene(T.TownContext):
    def __init__(self, name, place, at_work, recent=4, st: State | None = None):
        super().__init__(name, place, at_work=at_work, recent=recent)
        self.st = st
        self.here: list[str] = []
        self.now = 0
        self.event_text = ""
        self.door_text = ""
        self.flavour = ""

    def goal_line(self) -> str:
        s = self.st
        p, act, _, sleeping = at_time(self._name, self.now)
        out = [f"此刻该做的：{act}。"]
        long_goal = (_facts.get(self._name) or "")[:40]
        if long_goal:
            out.append(f"长期的牵挂：{long_goal}")
        if s:
            m = s.social_mood(self._name, self.here)
            out.append(f"心情：{s.mood_word(m)}（{m:+.1f}）")
            rels = sorted(((o, s.relof(self._name, o)) for o in s.cast if o != self._name),
                          key=lambda x: -x[1])[:2]
            if rels:
                def _tag(o, v):
                    k = REL_KIND.get(tuple(sorted((self._name, o))))
                    return f"{disp(o)}（{v:+.1f}{('·' + k) if k else ''}）"
                out.append("最熟的：" + "、".join(_tag(o, v) for o, v in rels))
            for p2 in [x for x in s.promises if x["from"] == self._name and x["state"] == "pending"][:1]:
                mins = M.minutes(p, p2["place"])
                out.append(f"答应过：{p2['label']} 在{disp(p2['place'])}见{disp(p2['to'])}"
                           f"（走一趟约 {mins} 分钟）。")
        return "\n".join(out)

    def _make_pre_act_value(self) -> str:
        st = self.st
        parts = [self._card(), f"你此刻在{disp(self.place)}。"]
        if st:
            parts.append(f"现在是第 {st.day} 天 {hhmm(self.now)}（{st.month} 月·{st.season}），天气{st.weather}。")
        if self.door_text:
            parts.append(self.door_text)
        if self.scene:
            parts.append("此刻眼前：\n" + self.scene)
        parts.append("你的状态：\n" + self.goal_line())
        if self.here:
            parts.append("在场：" + "、".join(disp(x) for x in self.here))
        if self.event_text:
            parts.append("今日镇上：" + self.event_text)
        facts = self._facts()
        if facts:
            parts.append("你记得的关于自己的事：\n" + facts)
        return "\n".join(p for p in parts if p)

    def module_text(self) -> str:
        return self._make_pre_act_value()


def build_agents(lm, st: State):
    from concordia.associative_memory import basic_associative_memory
    from concordia.components.agent import (concat_act_component,
                                            memory as memory_component,
                                            observation)
    from concordia.agents import entity_agent_with_logging
    agents, ctxs = {}, {}
    for name in st.cast:
        ctx = Scene(name, home_of(name), at_work=20.0, recent=4, st=st)
        ctx.now = st.day * SLOTS
        bank = basic_associative_memory.AssociativeMemoryBank(sentence_embedder=T.embed)
        comps = {
            "记忆": memory_component.AssociativeMemory(memory_bank=bank),
            "写入记忆": observation.ObservationToMemory(memory_component_key="记忆"),
            "见闻": observation.LastNObservations(history_length=4, memory_component_key="记忆"),
            "场景": ctx,
        }
        act = concat_act_component.ConcatActComponent(
            model=lm, component_order=["场景", "见闻"], prefix_entity_name=False)
        agents[name] = entity_agent_with_logging.EntityAgentWithLogging(
            agent_name=name, act_component=act, context_components=comps)
        ctxs[name] = ctx
    return agents, ctxs


def make_spec():
    from concordia.typing import entity as entity_lib
    return entity_lib.ActionSpec(
        call_to_action=("现在轮到{name}行动。按你此刻的安排做事，用一句话写{name}新做的一件事或说的话，20~45字。"
                        "只写自己；不要复述别人刚做过的事；不要写「{name}：」；"
                        "台词写进「」里；要离开这里就写「（前往：地点名）」。"),
        output_type=entity_lib.OutputType.FREE)


def make_appointment(lm, who: str, others: list[str], place: str, now: int) -> str:
    tgt = "、".join(disp(x) for x in others)
    for _ in range(3):
        prompt = (f"你是东方 Project 的{disp(who)}。现在是第 {day_of(now)} 天 {hhmm(now)}，你在{disp(place)}，"
                  f"和你在一起的还有{tgt}。\n"
                  f"你想约{'其中一位' if len(others) > 1 else tgt}明天见一面。"
                  "请用 25~40 字写一句你的邀约台词，必须同时说清三件事："
                  "①「明天」或「后天」；②一个具体时间（如下午三点、傍晚、中午）；"
                  "③一个幻想乡里真实存在的地点（博丽神社、人类村落、香霖堂、红魔馆、守矢神社、魔法森林、雾之湖）。"
                  "例：「明天下午三点，在博丽神社的鸟居下等你，别又睡过头了。」"
                  "用「」括起来，只输出台词。")
        text = T.clean_action(lm.sample_text(prompt, max_tokens=80, temperature=0.95), disp(who))
        m = re.search(r"[「“\"](.+?)[」”\"]", text)
        line = (m.group(1) if m else text).strip()[:80]
        if len(line) >= 10 and re.search(r"明天|后天", line) and find_place(line):
            return f"{disp(who)}：「{line}」"
    return ""


def panel_lines(st: State, lm, secs: float, plens: list[int]) -> list[str]:
    out = ["# 小镇观测面板（v5 · 全天日程 + 门禁）", ""]
    out.append(f"- 已跑：{st.days_run} 天　角色：{len(st.cast)}　天气：{st.weather}　张力：{st.tension:.1f}")
    out.append(f"- 调用：{lm.calls + (getattr(lm, "_fb", None).calls if getattr(lm, "_fb", None) else 0)} 次　兜底：{lm.fallbacks} 次　耗时：{secs:.0f} s")
    out.append(f"- 行程合计：{st.stats['travel_min']} 分钟　移动 {st.stats['moves']} 次　迟到抵达 {st.stats['late']} 次")
    out.append(f"- 门禁挡住 {sum(BLOCKED.values())} 次（{len(BLOCKED)} 个地点）")
    if plens:
        out.append(f"- prompt 平均 {sum(plens)/len(plens):.0f} 字（max {max(plens)}）")
    out += ["", "## 地点分布（落点）"]
    for p, c in st.stats["by_place"].most_common(12):
        out.append(f"- {disp(p)}：{c}")
    out += ["", "## 每人行动量"]
    for n, c in st.stats["by_char"].most_common():
        out.append(f"- {disp(n)}：{c}")
    out += ["", "## 约定"]
    out.append(f"- 兑现 {st.stats['kept']}　迟到 {st.stats['kept_late']}　落空 {st.stats['broken']}"
               f"　未了 {sum(1 for p in st.promises if p['state']=='pending')}")
    out += ["", "## 关系前五"]
    pairs = [(abs(v), v, *k.split("|")) for k, v in st.rel.items()]
    for _, v, a, b in sorted(pairs, reverse=True)[:5]:
        out.append(f"- {disp(a)} ↔ {disp(b)}：{v:+.1f}")
    return out


def run(args):
    global R5, NPC
    if args.schedule and os.path.basename(args.schedule) != os.path.basename(SCHEDULE):
        R5 = json.load(open(os.path.join(HERE, args.schedule), encoding="utf-8"))["characters"]
        NPC = {n for n, ch in R5.items() if ch.get("role") == "npc"}
        print(f"日程：{args.schedule}（{len(R5)} 人，其中 NPC {len(NPC)}）")
        DISP.clear()
        DISP.update({n: re.sub(r"\s*[（(][^)）]*[)）]\s*", "", n) for n in R5})
    st = State.load(args.load, args.cast.split(",") if args.cast else []) \
        if args.load and os.path.exists(args.load) else None
    cast = st.cast if st else (args.cast.split(",") if args.cast else list(R5))
    gone = [n for n in cast if (R5.get(n) or {}).get("status") == "gone"]
    if gone:
        cast = [n for n in cast if n not in gone]
        print(f"不在场（已故/退场）：{'、'.join(disp(n) for n in gone)}")
    if st is None:
        st = State(cast, start_day=args.start_day, month=args.month)

    # 第 1 层：动作由词条库渲染（0 次调用）；llm 模式保持旧行为（每段一次模型调用）
    book = None
    if args.act_mode == "phrases":
        book = ACT.ActionBook(seed=args.seed)
        missing = [n for n in st.cast if n not in book.chars]
        print(f"动作模式：phrases（{book.summary()['segments']} 段词条 / "
              f"{len(book.chars)} 人；无词条 {len(missing)} 人走通用池）", flush=True)
    else:
        print("动作模式：llm（每段一次模型调用）", flush=True)

    lm = None
    plens: list[int] = []
    agents, ctxs = {}, {}
    if not args.dry:
        if args.oai_base:
            import ollama_lm as OL
            key = args.oai_key or os.environ.get("DEEPSEEK_API_KEY", "")
            if not key:
                raise SystemExit("要用云端 API 请给 --oai-key 或设置 DEEPSEEK_API_KEY")
            lm = OL.OpenAIChatLM(model=args.model, base_url=args.oai_base,
                                 api_key=key, temp_floor=args.temp)
            lm.fallbacks = 0
        else:
            lm = T.FallbackLM(model=args.model, fallback_model=args.fallback, num_ctx=8192,
                              temp_floor=args.temp)
        lm.on_prompt = lambda p: plens.append(len(p))
        agents, ctxs = build_agents(lm, st)
    else:
        for name in st.cast:
            ctxs[name] = Scene(name, home_of(name), at_work=20.0, recent=4, st=st)
    spec = make_spec() if not args.dry else None

    out_lines = [f"# 东方小镇 v5·全天日程｜{args.model if not args.dry else 'dry'}｜"
                 f"{len(st.cast)} 角色｜{args.days} 天"]
    t0 = time.time()
    act_every = max(1, args.act_every)
    talk_gap = max(4, args.talk_gap)
    pool = ThreadPoolExecutor(max_workers=max(1, args.workers)) if not args.dry else None

    for _d in range(args.days):
        day = st.day
        rnd = random.Random(day * 131 + 17)
        st.rnd = rnd   # 当天所有随机决策共用同一个种子
        if book:
            book.day = day
        st.roll_weather(rnd)
        st.decay()
        event = st.gm_pick(rnd) if rnd.random() < args.event_p else None
        ev_at = ev_dur = None
        if event:
            if event.get("time"):
                _h, _m = [int(x) for x in event["time"].split(":")]
                ev_at = slot_of(day, _h, _m)
            else:
                ev_at = slot_of(day, 15, 0)
            ev_dur = int(event.get("duration", 2))
            st.stats["events"] += 1
            st.tension += KIND_TENSION.get(event["kind"], 0.4)
        out_lines.append(f"\n===== 第 {day} 天（{st.season}·{st.weather}，张力 {st.tension:.1f}）=====")
        if event:
            out_lines.append(f"[今日事件·{event['kind']}·{hhmm(ev_at)}] {event['name']}｜"
                             f"{disp(event['place'])}｜{event['text']}")
        # 谁要去事件：提前算出发时间
        ev_go: dict[str, int] = {}
        if event:
            for name in st.cast:
                if name not in event.get("attract", []):
                    continue
                cur = home_of(name)
                mult, mode, _ = AB.speed_of(name)
                mins = 15 if mode == "warp" else M.minutes(cur, event["place"], mult)
                ev_go[name] = ev_at - M.slots(cur, event["place"],
                                             1.0 if mode == "warp" else mult)
                _ = mins
        last_talk: dict[str, int] = {}
        last_act: dict[str, int] = {}
        last_sleep: dict[str, int] = {}

        for s in range(args.start_hour * SPH, args.end_hour * SPH):
            now = day * SLOTS + s
            if _LOG:
                out_lines.extend(_LOG)
                _LOG.clear()
            # 1) 到达
            for name in list(st.transit):
                if now >= st.transit[name]["arrive"]:
                    tr = st.arrive(name, ctxs, now)
                    if tr:
                        out_lines.append(f"[{hhmm(now)}] {disp(name)} 到达 {disp(tr['to'])}"
                                         f"（{tr.get('mins', 0)} 分钟）")
            # 2) 日程 / 事件 / 约定 → 出发
            for name in st.cast:
                if name in st.transit:
                    continue
                _tr = st.trip.get(name)
                if _tr:
                    if now < _tr["until"]:
                        ctxs[name].place = _tr["dest"]
                        ctxs[name].now = now
                        ctxs[name].act_now = "四处看看"
                        continue
                    st.trip.pop(name, None)
                place, act, changed, sleeping = at_time(name, now)
                if name in NPC:
                    ctxs[name].place = place
                    ctxs[name].now = now
                    ctxs[name].act_now = act
                    continue
                if event and ev_at is not None and ev_at <= now < ev_at + ev_dur \
                        and name in event.get("attract", []):
                    place, act, changed = event["place"], f"在{event['name']}", True
                elif event and name in event.get("attract", []) and ev_at is not None and now < ev_at:
                    # 事件前：按「从当前所在地走到事件地要多久」倒推，不能按家来算
                    _m, _mode, _ = AB.speed_of(name)
                    _need = 1 if _mode == "warp" else M.slots(ctxs[name].place, event["place"], _m)
                    # 多留一格余量：动作是异步的，卡到点出发容易晚一格
                    if now >= ev_at - _need - 1:
                        place, act, changed = event["place"], f"赶去{event['name']}", True
                pr = next((x for x in st.promises if x["state"] == "pending"
                           and (x["from"] == name or x["to"] == name)
                           and x["at"] - M.slots(ctxs[name].place, x["place"]) <= now <= x["at"]), None)
                if pr and not sleeping:
                    place = pr["place"]
                forced = bool(pr) or changed
                if (place != ctxs[name].place
                        and not ctxs[name].place.startswith(TRAVEL)
                        and (changed or forced or now - st.lastdep.get(name, -999) >= 16)):
                    if not can_enter(name, place, now):
                        key = (name, place, st.day)
                        if key in st.blocked_seen:
                            continue
                        st.blocked_seen.add(key)
                        st.stats["blocked"] += 1
                        out_lines.append(f"[{hhmm(now)}] {disp(name)} 想在{disp(place)}落脚，"
                                         f"但那里已经关门了")
                        continue
                    src = ctxs[name].place
                    st.lastdep[name] = now
                    n = st.depart(name, ctxs, now, place)
                    if n:
                        tr = st.transit[name]
                        tag = "隙间直达" if tr["mode"] == "warp" else f"{n} 格"
                        out_lines.append(f"[{hhmm(now)}] {disp(name)} 从 {disp(src)} 出发去 "
                                         f"{disp(place)}（{tr['mins']} 分钟，{tag}）")
                if (not ctxs[name].place.startswith(TRAVEL)
                        and ctxs[name].place != home_of(name)
                        and not can_enter(name, ctxs[name].place, now)):
                    key = (name, ctxs[name].place, st.day)
                    if key not in st.blocked_seen:
                        st.blocked_seen.add(key)
                        BLOCKED[ctxs[name].place] += 1
                    out_lines.append(f"[{hhmm(now)}] {disp(name)} 发现{disp(ctxs[name].place)}关门了，"
                                     f"只好回住处")
                    st.depart(name, ctxs, now, home_of(name))
                ctxs[name].now = now
                ctxs[name].act_now = act

            # 2.5) 偶然想出去看看（远地方：月之都/天界/彼岸/魔界/梦境/辉针城）
            if args.wander_p > 0:
                for name in st.cast:
                    if name in st.transit or name in st.trip or in_sleep(name, now):
                        continue
                    if rnd.random() < args.wander_p:
                        st.wander(name, ctxs, now)

            # 3) 事件开始 / 约定结算
            if event and ev_at is not None and now == ev_at:
                out_lines.append(f"〔事件开始·{hhmm(now)}〕{event['name']}｜{disp(event['place'])}｜"
                                 f"{event['text']}（{ev_dur * 15} 分钟）")
                print(f"〔事件开始〕{event['name']}", flush=True)
            for line in st.settle(now, ctxs):
                out_lines.append(line)
                print(line, flush=True)

            # 4) 行动者
            movers = []
            for name in st.cast:
                if name in NPC:
                    continue
                if name in st.transit:
                    continue
                if in_sleep(name, now):
                    # 睡着的人三小时一句就够：旧版 40% × 每 8 格，一晚上要出 5 条
                    # 「翻了个身」，而且这 5 条在全场共用的小池子里高度雷同。
                    if now - last_sleep.get(name, -999) >= args.sleep_every:
                        movers.append(name)
                    continue
                place, act, changed, sleeping = at_time(name, now)
                # 只有「刚换段」或「同一段里待够了 act_every 格」才行动；
                # 否则被门禁/约定临时钉在某处的人会每格都被叫醒（一天几千次调用）。
                if changed or now - last_act.get(name, -999) >= act_every:
                    movers.append(name)
                elif event and now == ev_at and name in event.get("attract", []):
                    movers.append(name)

            def do_act(name: str) -> dict:
                last_act[name] = now
                place = ctxs[name].place
                here = [o for o in st.cast if o != name and ctxs[o].place == place]
                # 同伴修饰语只算醒着的人：跟睡着的人「说着话」是硬伤
                awake = [disp(o) for o in here if not in_sleep(o, now)]
                ctxs[name].here = here
                act_text = getattr(ctxs[name], "act_now", "")
                sleeping = in_sleep(name, now)
                if sleeping:
                    last_sleep[name] = now
                if sleeping:
                    scene = f"{hhmm(now)}，深夜，你正在睡觉。"
                else:
                    scene = f"{hhmm(now)}，此刻你在{disp(place)}，{act_text}。"
                scene += ("在场的人：" + "、".join(
                    disp(o) + ("（NPC，不会主动搭话）" if o in NPC else "") for o in here
                ) + "。") if here else "这里暂时只有你一个人。"
                desc = LOC_DESC.get(place, "")
                if desc:
                    scene += f"（{desc}）"
                ctxs[name].scene = scene
                ctxs[name].event_text = (event["text"]
                                         if (event and ev_at is not None and ev_at <= now < ev_at + ev_dur
                                             and name in event.get("attract", [])) else "")
                if event and ev_at is not None and ev_at <= now < ev_at + ev_dur \
                        and name in event.get("attract", []):
                    ctxs[name].scene = (f"{hhmm(now)}，{disp(event['place'])}正在发生"
                                        f"「{event['name']}」：{event['text']}")
                if book:
                    if sleeping:
                        action = book.render_sleep(name, place=place, slot=now)
                    else:
                        action = book.render(name, place, act_text, slot=now,
                                             here=awake,
                                             mood=st.social_mood(name, here),
                                             weather=st.weather)
                elif args.dry:
                    action = act_text or "待着"
                else:
                    action = T.clean_action(agents[name].act(spec), disp(name))
                return {"name": name, "place": place, "here": here,
                        "action": action, "sleeping": sleeping}

            results = list(pool.map(do_act, movers)) if pool else [do_act(n) for n in movers]
            for r in results:
                name, place, action = r["name"], r["place"], r["action"]
                if book:
                    # 模板句不承担移动指令：位置只由状态机（日程/门禁/约定/事件）决定
                    newp, disp_txt = place, action
                else:
                    newp = T.move_to(action, place)
                    disp_txt = T.FIND_RE.sub("", T.GO_RE.sub("", action)).strip()
                if len(disp_txt) < 3 and not args.dry and not book:
                    action = T.clean_action(agents[name].act(spec), disp(name))
                    disp_txt = T.FIND_RE.sub("", T.GO_RE.sub("", action)).strip()
                    newp = T.move_to(action, place) or newp
                if len(disp_txt) < 3:
                    disp_txt = "（安静地做着手上的事）"
                moved = ""
                if newp != place and not newp.startswith(TRAVEL):
                    if not can_enter(name, newp, now):
                        moved = f"（想去{T.short_place(newp)}，但门没开，作罢）"
                    else:
                        n = st.depart(name, ctxs, now, newp)
                        if n:
                            tr = st.transit.get(name) or {}
                            moved = f"（出发去 {T.short_place(newp)}，约 {tr.get('mins', 0)} 分钟）"
                st.stats["actions"] += 1
                st.stats["by_char"][name] += 1
                if not ctxs[name].place.startswith(TRAVEL):
                    st.stats["by_place"][ctxs[name].place] += 1
                line = f"[{hhmm(now)}·{T.short_place(place)}] {disp(name)}：{disp_txt}{moved}"
                out_lines.append(line)
                print(line, flush=True)
                for o in st.cast:
                    if o != name and ctxs[o].place == place:
                        ctxs[o].push(f"{hhmm(now)} {disp(name)}：{disp_txt}")

            # 5) 同场对话（会话上限）
            by_place: dict[str, list[str]] = {}
            for name in st.cast:
                if name in NPC:
                    continue
                if ctxs[name].place.startswith(TRAVEL) or in_sleep(name, now):
                    continue
                by_place.setdefault(ctxs[name].place, []).append(name)
            for place, names in by_place.items():
                if args.dry or len(names) < 2 or s - last_talk.get(place, -999) < talk_gap:
                    continue
                last_talk[place] = s
                rounds = 1 if len(names) >= 3 else min(2, args.rounds)
                talk = T.converse(lm, names, ctxs, place, event["text"] if event else "",
                                  day, phase_of(now), rounds=rounds)
                if not talk:
                    continue
                st.stats["talks"] += 1
                st.stats["lines"] += len(talk)
                out_lines.append(f"—— {hhmm(now)} · {T.short_place(place)} 的对话 ——")
                for t in talk:
                    out_lines.append("  " + t)
                    print("  " + t, flush=True)
                    who = t.split("：")[0]
                    for o in names:
                        if o != who:
                            ctxs[o].push(t)
                            st.bump(who, o, 0.15)
                    p = st.register(who, [o for o in names if o != who], t, place, now)
                    if p:
                        st.stats["appt"] += 1
                        out_lines.append(f"  〔约定了〕{p['from']}→{p['to']}：{p['label']} @{p['place']}")
                        ctxs[p["to"]].push(f"{p['from']}跟你说：{p['text']}")
                if rnd.random() < args.appt_p:
                    who = names[0]
                    cand = sorted([n for n in names if n != who],
                                  key=lambda o: -st.relof(who, o))
                    line = make_appointment(lm, who, cand, place, now)
                    if line:
                        out_lines.append("  " + line)
                        print("  " + line, flush=True)
                        p = st.register(who, [n for n in names if n != who], line, place, now)
                        if p:
                            st.stats["appt"] += 1
                            out_lines.append(f"  〔约定了〕{p['from']}→{p['to']}：{p['label']} @{p['place']}")
                            ctxs[p["to"]].push(f"{p['from']}跟你说：{p['text']}")

        for line in st.close_day(ctxs):
            out_lines.append(line)
            print(line, flush=True)
        if not args.dry:
            for name in st.cast:
                T.end_of_day(lm, name, ctxs[name], day)
        st.stats["mood_curve"].append({n: round(st.mood[n], 2) for n in st.cast})
        st.day += 1
        st.days_run += 1
        st.month = st.month % 12 + 1

    if pool:
        pool.shutdown()
    secs = time.time() - t0
    calls = (lm.calls + (getattr(lm, "_fb", None).calls if getattr(lm, "_fb", None) else 0)) if lm else 0
    meta = {"model": args.model if not args.dry else "dry", "days": args.days, "cast": st.cast,
            "clock": "15min/96slots", "schedule": args.schedule, "act_mode": args.act_mode,
            "act_every_slots": act_every,
            "act_book": (book.summary() if book else None),
            "travel_min": st.stats["travel_min"], "moves": st.stats["moves"], "late": st.stats["late"],
            "blocked": sum(BLOCKED.values()), "calls": calls, "dry": bool(args.dry),
            "fallbacks": lm.fallbacks if lm else 0, "events": st.stats["events"],
            "talks": st.stats["talks"], "lines": st.stats["lines"], "actions": st.stats["actions"],
            "promises": len(st.promises), "kept": st.stats["kept"],
            "kept_late": st.stats["kept_late"], "broken": st.stats["broken"],
            "places": len(st.stats["by_place"]),
            "top_places": dict(st.stats["by_place"].most_common(8)),
            "nogo": st.stats.get("nogo", 0),
            "rides": st.stats.get("rides", 0), "ride_ask": st.stats.get("ride_ask", 0),
            "ride_no": st.stats.get("ride_no", 0),
            "prompt_tokens": (lm.prompt_tokens if lm else 0),
            "output_tokens": (lm.output_tokens if lm else 0),
            "prompt_avg": round(sum(plens) / max(1, len(plens)), 1),
            "prompt_max": max(plens) if plens else 0, "secs": round(secs, 1)}
    if meta.get("prompt_tokens"):
        log(f"[token] 输入 {meta['prompt_tokens']:,} / 输出 {meta['output_tokens']:,} tok")
    summary = (f"[完成] {calls} 次调用 / {secs:.1f} s / 兜底 {meta['fallbacks']} / "
               f"事件 {meta['events']} / 动作 {meta['actions']} / 移动 {meta['moves']} 次 "
               f"{meta['travel_min']} 分钟 / 门禁挡 {meta['blocked']} / "
               f"对话 {meta['talks']} 场 {meta['lines']} 句 / "
               f"约定 兑现{meta['kept']} 迟到{meta['kept_late']} 落空{meta['broken']}")
    out_lines.append(summary)
    print(summary, flush=True)
    out = args.out or os.path.join(HERE, f"town5-{args.days}d{'-dry' if args.dry else ''}.log")
    open(out, "w", encoding="utf-8").write("\n".join(out_lines))
    open(os.path.join(HERE, "panel.md"), "w", encoding="utf-8").write(
        "\n".join(panel_lines(st, lm, secs, plens)) if lm else "dry run")
    if args.json:
        json.dump(meta, open(args.json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("meta ->", args.json)
    if args.save:
        st.dump(args.save)
    return meta


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="qwen3.5:4b")
    p.add_argument("--fallback", default="qwen35-4b-abliterated:latest")
    p.add_argument("--days", type=int, default=1)
    p.add_argument("--start-hour", type=int, default=0, dest="start_hour")
    p.add_argument("--end-hour", type=int, default=24, dest="end_hour")
    p.add_argument("--act-every", type=int, default=4, dest="act_every")
    p.add_argument("--sleep-every", type=int, default=24, dest="sleep_every",
                   help="睡着的人每隔多少格出一句睡姿/梦话（默认 24 格 = 6 小时）")
    p.add_argument("--talk-gap", type=int, default=8, dest="talk_gap")
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--act-mode", default="llm", dest="act_mode", choices=["llm", "phrases"],
                   help="动作来源：llm=每段一次模型调用（旧行为）；phrases=词条库渲染，0 次调用")
    p.add_argument("--seed", type=int, default=17, help="phrases 模式的随机种子（固定即可复现）")
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--temp", type=float, default=0.9)
    p.add_argument("--event-p", type=float, default=0.8, dest="event_p")
    p.add_argument("--appt-p", type=float, default=0.3, dest="appt_p")
    p.add_argument("--wander-p", type=float, default=0.004, dest="wander_p")
    p.add_argument("--oai-base", default="", dest="oai_base",
                   help="OpenAI 兼容端点，如 https://api.deepseek.com")
    p.add_argument("--oai-key", default="", dest="oai_key")
    p.add_argument("--cast", default="")
    p.add_argument("--schedule", default="routines5.json",
                   help="日程文件：routines5.json / routines5-all.json")
    p.add_argument("--start-day", type=int, default=1, dest="start_day")
    p.add_argument("--month", type=int, default=6)
    p.add_argument("--dry", action="store_true")
    p.add_argument("--out", default="")
    p.add_argument("--json", default="")
    p.add_argument("--save", default="")
    p.add_argument("--load", default="")
    run(p.parse_args())


if __name__ == "__main__":
    main()
