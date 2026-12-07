# -*- coding: utf-8 -*-
"""动作层：把日程段渲染成一句具体、不重样的动作短句（0 次模型调用）。

第 1 层「确定性模拟」缺的最后一块。状态机已经知道「谁、此刻在哪、该做什么」，
这里只负责把

    (角色, 日程段原句, 地点, 在场的人, 心情, 天气, 第几次)

变成一句人能读、带性格的话；台词与岔路抉择仍归模型（第 3 层）。

设计要点
  1. 词条按「日程段原句的片段」索引（phrases.json 的 act 字段是子串，取最长命中），
     日程原文改写后自然失配 → 回落到按地点类别的通用池，不会用错旧词条。
  2. 同一角色同一天里不会连着出同一句（每人每个 (角色, 段) 维护最近两次的环形缓冲），
     跨天靠「用了几次」的计数自然轮换，所以第 2 天不会照抄第 1 天。
  3. 修饰语（同伴 / 心情 / 天气 / 走神）按概率追加，最多两条，句子不会被撑长。
  4. 全部随机决策都从 sha1(seed|name|act|第几次) 派生，不依赖调用顺序
     → 多线程、多进程跑出来的结果一致（这是给 A/B 用的可复现性）。

刻意不做的事：不从文本里解析「去X」来移动人。移动是状态机的职责，
模板句不再兼任移动指令（旧版那是靠 --dry 之外的正则兜的，模板化后必须切开）。
"""

from __future__ import annotations

import collections
import hashlib
import json
import os
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
PHRASES = os.path.join(HERE, "phrases.json")

# 地点 → 类别（顺序有意义：先匹配更具体的）
PLACE_CAT = [
    ("神社", "shrine"),
    ("白玉楼", "nether"),
    ("冥界", "nether"),
    ("红魔馆", "mansion"),
    ("永远亭", "eternal"),
    ("香霖堂", "village"),
    ("铃奈庵", "village"),
    ("寺子屋", "village"),
    ("稗田邸", "village"),
    # 幻想乡的「特殊界域」：光靠「村落」兜底会把天界写成村落
    ("天界", "realm"),
    ("后户之国", "realm"),
    ("畜生界", "realm"),
    ("圣域", "realm"),
    ("月面", "realm"),
    ("静海", "realm"),
    ("月之都", "realm"),
    ("魔界", "realm"),
    ("梦境世界", "realm"),
    ("辉针城", "realm"),
    ("幻想乡上空", "realm"),
    ("彼岸", "sanzu"),
    ("中有之道", "sanzu"),
    ("三途川", "sanzu"),
    ("赛之河原", "sanzu"),
    ("再思之道", "sanzu"),
    ("幽明结界", "sanzu"),
    ("旧地狱", "underworld"),
    ("旧都", "underworld"),
    ("地灵殿", "underworld"),
    ("间歇泉", "underworld"),
    ("幻想风穴", "underworld"),
    ("太阳花田", "flower"),
    ("无名之丘", "flower"),
    ("命莲寺", "temple"),
    ("神灵庙", "temple"),
    ("九天瀑布", "mountain"),
    ("玄武涧", "mountain"),
    ("虹龙洞", "mountain"),
    ("村落", "village"),
    ("竹林", "bamboo"),
    ("迷途之家", "forest"),
    ("森林", "forest"),
    ("山", "mountain"),
    ("湖", "lake"),
    ("兽道", "road"),
    ("境界", "void"),
]
OUTDOOR = {"shrine", "village", "forest", "mountain", "lake", "road", "bamboo",
           "realm", "sanzu", "flower", "temple", "unknown"}


def place_cat(place: str) -> str:
    for k, v in PLACE_CAT:
        if k in (place or ""):
            return v
    # 认不出的地点退回「中性」而不是「村落」：否则后户之国/畜生界会出现
    # 「在村落里慢慢走」，一眼就看出是套模板。
    return "unknown"


def _digest(*parts) -> bytes:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).digest()


class ActionBook:
    """phrase 库 + 渲染器。线程安全（只有计数器与环形缓冲需要锁）。"""

    def __init__(self, path: str | None = None, seed: int = 17):
        path = path or PHRASES
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.seed = seed
        self.chars: dict[str, list[dict]] = data.get("chars", {})
        self.generic: dict[str, list[str]] = data.get("generic", {})
        self.sleep_pool: list[str] = data.get("sleep", [])
        self.sleep_outdoor: list[str] = data.get("sleep_outdoor", [])
        self.mod = data.get("modifiers", {})
        self.quirks: dict[str, list[str]] = data.get("quirks", {})
        self.lock = threading.Lock()
        self.counter: dict[tuple, int] = collections.Counter()
        self.used: dict[tuple, collections.deque] = collections.defaultdict(
            lambda: collections.deque(maxlen=2))
        self.last_text: dict[str, str] = {}
        self.seen: dict[tuple, set] = collections.defaultdict(set)   # 本局已用过的整句
        self.day = 1
        self.pidx: dict[str, int] = {n: i for i, n in enumerate(sorted(self.chars))}
        self.stats = collections.Counter()
        self.texts: set[str] = set()

    # ---------- 内部 ----------
    def _match_key(self, name: str, act: str) -> str:
        best = ""
        for e in self.chars.get(name, []):
            k = e.get("act", "")
            if k and k in act and len(k) > len(best):
                best = k
        return best

    def _pick(self, name: str, key: str, variants: list[str], salt: int = 0) -> str:
        n = len(variants)
        if n == 1:
            return variants[0]
        with self.lock:
            self.counter[(name, key)] += 1
            nth = self.counter[(name, key)]
        h = _digest(self.seed, name, key, nth, salt)
        idx = (h[0] << 8 | h[1]) % n
        recent = self.used[(name, key)]
        for _ in range(n):
            if idx not in recent:
                break
            idx = (idx + 1) % n
        recent.append(idx)
        self.used[(name, key)] = recent
        return variants[idx]

    def _decorate(self, text: str, name: str, place: str, here, mood: float,
                  weather: str, h: bytes) -> tuple[str, bool]:
        cat = place_cat(place)
        mods: list[str] = []
        p = h[2] / 255.0
        q = h[3] / 255.0
        r = h[4] / 255.0
        s = h[5] / 255.0
        # 同伴：同场有人才说，且最多一句
        if here and p < 0.45:
            who = here[(h[6] if len(h) > 6 else 0) % len(here)]
            tpl = self.mod.get("companion", [])
            if tpl:
                mods.append(tpl[(h[7] if len(h) > 7 else 0) % len(tpl)].format(who=who))
        # 心情
        if len(mods) < 2 and q < 0.25:
            if mood >= 0.30:
                mods.extend([self.mod["mood_hi"][h[8] % len(self.mod["mood_hi"])]])
            elif mood <= -0.30:
                mods.extend([self.mod["mood_lo"][h[8] % len(self.mod["mood_lo"])]])
        # 天气（晴就别说，室外/室内分开）
        if len(mods) < 2 and r < 0.22:
            pool = self.mod.get(weather)
            if pool and (cat in OUTDOOR or (weather in ("雨", "雪") and cat != "void")):
                mods.append(pool[h[9] % len(pool)])
        return text + "".join(mods), s < self.deviation_p(name)

    def deviation_p(self, name: str) -> float:
        """走神/改道的概率：坐不住的角色高一些。"""
        return {"雾雨魔理沙": 0.12, "琪露诺": 0.12, "橙": 0.12, "伊吹萃香": 0.10,
                "射命丸文": 0.10, "博丽灵梦": 0.06, "八云紫": 0.08,
                "十六夜咲夜": 0.02, "魂魄妖梦": 0.03, "八意永琳": 0.03}.get(name, 0.05)

    # ---------- 对外 ----------
    def render(self, name: str, place: str, act: str, slot: int = 0,
               here=(), mood: float = 0.0, weather: str = "晴") -> str:
        """把一段日程渲染成一句话。act 为空时按地点类别兜底。"""
        act = act or ""
        key = self._match_key(name, act)
        self.stats["actions"] += 1
        if key:
            variants = next(e["variants"] for e in self.chars[name] if e["act"] == key)
        else:
            variants = self.generic.get(place_cat(place)) or [act or "安静地做着手上的事"]
            self.stats["fallback"] += 1
        ckey = (name, key or place_cat(place))
        # 同一段日程宁可换变体/换修饰语，也不要吐出一模一样的句子；
        # 实在换不出来（这一段的组合用完了）才允许复读。
        text, dev = "", False
        for salt in range(4):
            t = self._pick(name, ckey[1], variants, salt)
            h = _digest(self.seed, name, key, slot, salt, len(t))
            text, dev = self._decorate(t, name, place, list(here), mood, weather, h)
            if text not in self.seen[ckey]:
                break
            self.stats["collision"] += 1
        self.seen[ckey].add(text)
        if dev:
            qs = self.quirks.get(name) or []
            if qs:
                text += qs[_digest(self.seed, name, key, slot)[10] % len(qs)]
                self.stats["deviation"] += 1
        self.last_text[name] = text
        if text not in self.texts:
            self.texts.add(text)
        return text

    def render_sleep(self, name: str, place: str = "", slot: int = 0) -> str:
        """睡着的动作。

        睡眠句是全场共用的小池子。若按「谁先到谁先挑」，同一格睡下的
        几个人会抽出同一句（日志里四个人同时「翻了个身」）。这里按
        (人序号 × 5 + 时刻 + 天 × 7) 取模：12 条池子里同格必不撞
        （5 与 12 互质），隔天也换一条。
        """
        # 住在户外的（露米娅的树洞、琪露诺的湖）不该有「被子」「床头灯」
        if place_cat(place) in OUTDOOR and self.sleep_outdoor:
            pool = self.sleep_outdoor
        else:
            pool = self.sleep_pool or ["睡得很沉，呼吸匀匀的"]
        self.stats["sleep"] += 1
        # 步长与池长互质（30 与 7、12 与 7），同一刻同一片区域里的人尽量不撞句
        idx = (self.pidx.get(name, 0) * 7 + slot * 3 + self.day * 11) % len(pool)
        text = pool[idx]
        if text in self.seen[(name, "__sleep__")]:
            self.stats["collision"] += 1
            for step in range(1, len(pool)):
                t = pool[(idx + step) % len(pool)]
                if t not in self.seen[(name, "__sleep__")]:
                    text = t
                    break
        self.seen[(name, "__sleep__")].add(text)
        return text

    def summary(self) -> dict:
        d = {k: int(v) for k, v in self.stats.items()}
        d["unique_texts"] = len(self.texts)
        d["chars_with_phrases"] = len(self.chars)
        d["segments"] = sum(len(v) for v in self.chars.values())
        return d


if __name__ == "__main__":        # 自检：不跑模拟，直接把 phrases.json 过一遍
    import random
    book = ActionBook()
    data = json.load(open(os.path.join(HERE, "routines5.json"), encoding="utf-8"))
    seen = collections.Counter()
    for day in range(1, 4):
        for name, ch in data["characters"].items():
            for p in ch["plan"]:
                t = book.render(name, p["place"], p["act"], slot=day, weather="晴")
                seen[t] += 1
                if day == 1:
                    print(f"{name} @{p['place']}｜{t}")
    top = seen.most_common(5)
    print("\n三天总句数", sum(seen.values()), "唯一句", len(seen))
    print("最高频：", [(t, c) for t, c in top])
    print("统计：", book.summary())
