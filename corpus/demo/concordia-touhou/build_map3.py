# -*- coding: utf-8 -*-
"""给 map.json 定义「分区」，并做一次自检。

幻想乡没有官方地图，分区是按 THBWiki `located` 字段 + 常用设定做的近似：
每个分区一个重心，节点归到最近的重心（Voronoi），再把同区节点包成一块淡色区域。

  · 人类村落（人间之里）：中心，寺子屋/铃奈庵/稗田邸/香霖堂；
  · 博丽神社：极东结界边境，神社与妖怪兽道；
  · 妖怪之山：北面大山，天狗/河童/守矢神社，山脚是雾之湖与玄武涧；
  · 魔法森林：西面，魔法使与妖怪；
  · 冥界：东南，中有之道—三途川—彼岸—白玉楼；
  · 地底：南面地下，旧都/旧地狱/地灵殿/间歇泉；
  · 天界：东北上空，幻想乡上空/辉针城/天界。

月之都、辉针城、魔界、梦境世界在幻想乡之外，不参与划分。
"""
from __future__ import annotations

import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MAP = os.path.join(HERE, "map.json")

# name: (重心, 颜色, 说明)
DISTRICTS = {
    "人类村落": ((455, 452), "#5b8fc0", "人间之里：寺子屋、铃奈庵、稗田邸、香霖堂路口"),
    "博丽神社": ((915, 285), "#c07070", "极东结界边境，神社与妖怪兽道"),
    "妖怪之山": ((700, 215), "#5f8f5a", "天狗/河童/守矢神社；山脚是雾之湖与玄武涧"),
    "魔法森林": ((215, 545), "#8f74a8", "魔法使与妖怪的森林，雾雨邸/玛格特洛依德邸"),
    "冥界": ((870, 610), "#a8874a", "中有之道—三途川—彼岸—白玉楼"),
    "地底": ((500, 665), "#b5763c", "旧都/旧地狱/地灵殿/间歇泉，幻想乡地下"),
    "天界": ((880, 90), "#4a7fa8", "幻想乡上空、辉针城、天界（有顶天）"),
}

OUTSIDE = {"月之都", "辉针城", "魔界", "梦境世界"}
OUTSIDE_NOTE = "月之都、辉针城、魔界、梦境世界在幻想乡之外，图中只标点，不划区"

# 显式归属（按 THBWiki `located` 与常用设定；比「最近重心」更可控）
MEMBERS = {
    "人类村落": ["人类村落", "寺子屋", "铃奈庵", "稗田邸", "香霖堂",
              "命莲寺", "命莲寺墓地", "神灵庙"],
    "博丽神社": ["博丽神社", "妖怪兽道"],
    "妖怪之山": ["妖怪之山", "守矢神社", "九天瀑布", "玄武涧", "雾之湖", "红魔馆",
              "虹龙洞", "迷途竹林", "永远亭", "无名之丘", "太阳花田"],
    "魔法森林": ["魔法森林", "雾雨邸", "玛格特洛依德邸"],
    "冥界": ["冥界", "白玉楼", "幽明结界", "中有之道", "三途川", "彼岸", "赛之河原", "再思之道"],
    "地底": ["地底", "旧地狱", "旧都", "地灵殿", "间歇泉", "幻想风穴"],
    "天界": ["天界", "幻想乡上空"],
}
MEMBER_OF = {n: k for k, ns in MEMBERS.items() for n in ns}


def owner(x: float, y: float) -> str:
    best, bd = "", 1e18
    for name, (seed, _c, _n) in DISTRICTS.items():
        d = math.hypot(x - seed[0], y - seed[1])
        if d < bd:
            bd, best = d, name
    return best


def hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(points)
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def pad(poly: list[tuple[float, float]], d: float) -> list[tuple[float, float]]:
    """把凸包向外推 d 像素（简单的中心放缩 + 每个点沿法线外移）。"""
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    out = []
    for x, y in poly:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1.0
        out.append((x + dx / ln * d, y + dy / ln * d))
    return out


def main() -> None:
    m = json.load(open(MAP, encoding="utf-8"))
    groups: dict[str, list[tuple[float, float]]] = {k: [] for k in DISTRICTS}
    for name, (x, y) in m["pos"].items():
        k = MEMBER_OF.get(name)
        if k:
            groups[k].append((x, y))

    out = {}
    for k, (seed, color, note) in DISTRICTS.items():
        pts = groups.get(k, [])
        poly = pad(hull(pts), 26) if len(pts) >= 3 else []
        if pts:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            rx = max(math.hypot(p[0] - cx, 0) for p in pts) + 55
            ry = max(math.hypot(p[1] - cy, 0) for p in pts) + 45
        else:
            cx, cy, rx, ry = 0, 0, 0, 0
        out[k] = {"seed": list(seed), "color": color, "note": note,
                  "region": {"cx": round(cx, 1), "cy": round(cy, 1),
                             "rx": round(rx, 1), "ry": round(ry, 1)},
                  "members": sorted(n for n in MEMBERS.get(k, []) if n in m["pos"]),
                  "poly": [[round(x, 1), round(y, 1)] for x, y in poly]}
    m["districts"] = out
    m["district_note"] = OUTSIDE_NOTE
    json.dump(m, open(MAP, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    bad = [n for n in m["pos"] if n not in MEMBER_OF and n not in OUTSIDE]
    print(f"districts={len(out)} nodes={len(m['pos'])} 未归属={len(bad)}")
    for k, v in out.items():
        print(f"  {k:6s} {len(v['members']):2d} 个节点：{'、'.join(v['members'])}")


if __name__ == "__main__":
    main()
