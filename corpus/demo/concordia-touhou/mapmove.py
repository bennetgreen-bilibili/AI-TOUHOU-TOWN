# -*- coding: utf-8 -*-
"""幻想乡路网：地点之间的「人类步行」分钟数 + 按角色移动能力折算 + 转 15 分钟格。

数据来自 map.json（节点坐标 + 边），方位按 THBWiki 的 `located` 字段校正过：
神社在极东结界边境、妖怪之山在北、雾之湖在山脚、香霖堂在村落去魔法森林的路上、
太阳花田在山的反方向、辉针城在幻想乡上空、中有之道通往三途川。

`minutes(a, b, speed)` 里 speed 是相对人类步行的倍率（2.0 = 用时减半）。
"""
from __future__ import annotations

import heapq
import json
import math
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_MAP = json.load(open(os.path.join(_HERE, "map.json"), encoding="utf-8"))
UNKNOWN = _MAP.get("unknown_minutes", 25)
SLOT_MIN = 15

_adj: dict[str, dict[str, int]] = {}
for _a, _b, _m in _MAP.get("roads", []):
    _adj.setdefault(_a, {})[_b] = min(_m, _adj.get(_a, {}).get(_b, _m))
    _adj.setdefault(_b, {})[_a] = min(_m, _adj.get(_b, {}).get(_a, _m))

_cache: dict[tuple[str, str], int] = {}


def _walk(a: str, b: str) -> int:
    """人类步行的最短分钟数（不折算速度）。"""
    if a == b:
        return 0
    key = (a, b) if a < b else (b, a)
    if key in _cache:
        return _cache[key]
    if a not in _adj or b not in _adj:
        def norm(x):
            return x if x in _adj else "人类村落"
        ax, bx = norm(a), norm(b)
        extra = (0 if a in _adj else UNKNOWN) + (0 if b in _adj else UNKNOWN)
        base = _walk(ax, bx) if ax != bx else 0
        out = base + extra if (a in _adj or b in _adj) else UNKNOWN * 2
        _cache[key] = out
        return out
    dist, pq = {a: 0}, [(0, a)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == b:
            _cache[key] = d
            return d
        if d > dist.get(u, 1 << 30):
            continue
        for v, w in _adj[u].items():
            nd = d + w
            if nd < dist.get(v, 1 << 30):
                dist[v] = nd
                heapq.heappush(pq, (nd, v))
    _cache[key] = UNKNOWN * 2
    return _cache[key]


def minutes(a: str, b: str, speed: float = 1.0) -> int:
    """按速度倍率折算后的分钟数；同地为 0。"""
    if a == b:
        return 0
    base = _walk(a, b)
    return max(1, round(base / max(0.02, speed)))


def slots(a: str, b: str, speed: float = 1.0) -> int:
    """要走几格（15 分钟）；同地为 0。"""
    if a == b:
        return 0
    return max(1, math.ceil(minutes(a, b, speed) / SLOT_MIN))


def label(a: str, b: str, speed: float = 1.0) -> str:
    m = minutes(a, b, speed)
    h, mm = divmod(m, 60)
    dur = f"{h} 小时 {mm} 分" if h else f"{m} 分钟"
    return f"{a}→{b} 约 {dur}（{slots(a, b, speed)} 格）"


if __name__ == "__main__":
    import abilities

    for a, b in [("博丽神社", "人类村落"), ("人类村落", "红魔馆"), ("人类村落", "守矢神社"),
                 ("人类村落", "香霖堂"), ("博丽神社", "红魔馆"), ("人类村落", "地灵殿")]:
        print(label(a, b), "｜灵梦：", label(a, b, abilities.speed_of("博丽灵梦")[0]),
              "｜紫：", label(a, b, abilities.speed_of("八云紫")[0]))

# ── 通行等级：不是所有边都能走 ─────────────────────────────────────────
DEAD_SIDE = {"中有之道", "三途川", "彼岸", "幽明结界"}
SKY = {"幻想乡上空", "辉针城"}
OTHER = {"魔界", "梦境世界"}
ORDER = {"walk": 0, "sky": 1, "heaven": 1, "dead": 2, "otherworld": 3, "moon": 4}


def edge_access(a: str, b: str) -> str:
    """这条边属于哪一级通行要求。"""
    pair = {a, b}
    if "月之都" in pair:
        return "moon"
    if pair & OTHER:
        return "otherworld"
    if "天界" in pair:
        return "heaven"
    if pair & DEAD_SIDE:
        return "dead"
    if pair & SKY:
        return "sky"
    return "walk"


def _adj_typed() -> dict[str, dict[str, tuple[int, str]]]:
    out: dict[str, dict[str, tuple[int, str]]] = {}
    for a, b, m in _MAP.get("roads", []):
        acc = edge_access(a, b)
        for x, y in ((a, b), (b, a)):
            cur = out.setdefault(x, {}).get(y)
            if cur is None or (m, ORDER[acc]) < (cur[0], ORDER[cur[1]]):
                out[x][y] = (m, acc)
    return out


_TYPED = _adj_typed()


def route(a: str, b: str, speed: float = 1.0) -> dict:
    """从 a 到 b：返回 {ok, minutes, req, why}。

    要求取整条路径上最高的一级（这是保守做法：只要路上有一段要飞，就得会飞）。
    """
    if a == b:
        return {"ok": True, "minutes": 0, "req": "walk", "why": ""}
    if a not in _TYPED or b not in _TYPED:
        return {"ok": True, "minutes": max(1, round(UNKNOWN / max(0.02, speed))),
                "req": "walk", "why": ""}
    dist: dict[str, float] = {a: 0.0}
    req: dict[str, str] = {a: "walk"}
    pq = [(0.0, a)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == b:
            break
        if d > dist.get(u, 1e18):
            continue
        for v, (m, acc) in _TYPED[u].items():
            nd = d + m
            if nd < dist.get(v, 1e18):
                dist[v] = nd
                req[v] = max(req[u], acc, key=lambda k: ORDER[k])
                heapq.heappush(pq, (nd, v))
    if b not in dist:
        return {"ok": False, "minutes": 0, "req": "walk", "why": "没有路"}
    need = req.get(b, "walk")
    base = dist[b]
    if need == "moon":
        return {"ok": True, "minutes": 15, "req": "moon", "why": "隙间"}
    need_walk = max(base, 1)
    return {"ok": True, "minutes": max(1, round(need_walk / max(0.02, speed))),
            "req": need, "why": ""}
