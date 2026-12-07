# -*- coding: utf-8 -*-
"""把 map.json 画成 PNG + SVG（同一套坐标）。

坐标存在 map.json 的 pos 里，改布局只改那一处。节点名太长时显示短名。
"""
from __future__ import annotations

import json
import math
import os

import sys
sys.path.insert(0, ".")
from PIL import Image, ImageDraw, ImageFont
import mapmove as MM

HERE = os.path.dirname(os.path.abspath(__file__))
M = json.load(open(os.path.join(HERE, "map.json"), encoding="utf-8"))
ROADS = M["roads"]
POS = {k: tuple(v) for k, v in M["pos"].items()}

GROUND = {"博丽神社", "命莲寺", "神灵庙", "无名之丘", "雾之湖", "红魔馆", "妖怪兽道",
          "香霖堂", "人类村落", "寺子屋", "铃奈庵", "稗田邸", "魔法森林", "雾雨邸",
          "太阳花田", "玄武涧", "妖怪之山", "九天瀑布", "守矢神社", "虹龙洞",
          "迷途竹林", "永远亭", "妖怪狸森林", "玛格特洛依德邸"}
UNDER = {"间歇泉", "幻想风穴", "地灵殿", "旧地狱", "旧都"}
AFTER = {"冥界", "白玉楼", "中有之道", "三途川", "彼岸", "赛之河原", "再思之道", "幽明结界"}
SKY = {"天界", "月之都", "幻想乡上空"}
OTHER = {"魔界", "梦境世界", "辉针城"}

COL = {"地面": "#2c7a7b", "地底": "#c05621", "彼岸": "#6b46c1", "天界": "#b7791f", "其他": "#4a5568"}


def group(n: str) -> str:
    if n in GROUND:
        return "地面"
    if n in UNDER:
        return "地底"
    if n in AFTER:
        return "彼岸"
    if n in SKY:
        return "天界"
    return "其他"


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def short(n: str) -> str:
    return n.split("（")[0].split(" ")[0]


W, H = 1040, 780
F = "C:/Windows/Fonts/msyh.ttc"
img = Image.new("RGB", (W, H), "#f7fafc")
d = ImageDraw.Draw(img, "RGBA")
f_title = ImageFont.truetype(F, 22)
f_note = ImageFont.truetype(F, 12)
f_lab = ImageFont.truetype(F, 11)
STROKE = (255, 255, 255, 235)
f_w = ImageFont.truetype(F, 9)
f_dist = ImageFont.truetype(F, 15)
f_sm = ImageFont.truetype(F, 11)

d.text((24, 20), "幻想乡路网（示意；边上的数字＝步行分钟）", font=f_title, fill="#1a202c")
d.text((24, 50), "map.json · 未知路段按 25 分钟 · 按地形分区着色 · 非官方比例",
       font=f_note, fill="#718096")

# 分区：极淡的椭圆底色（只做视觉分区，不画边框，避免压线）
DIST = M.get("districts") or {}
for name, spec in DIST.items():
    rg = spec.get("region") or {}
    if not rg:
        continue
    col = rgb(spec["color"])
    d.ellipse([rg["cx"] - rg["rx"], rg["cy"] - rg["ry"],
               rg["cx"] + rg["rx"], rg["cy"] + rg["ry"]], fill=col + (18,))
for name, spec in DIST.items():
    rg = spec.get("region") or {}
    if not rg:
        continue
    sx, sy = rg["cx"], rg["cy"] - rg["ry"] + 24
    for _ in range(20):
        if all(math.hypot(sx - x, sy - y) > 40 for x, y in POS.values()):
            break
        sy += 18
    d.text((sx, sy), name, font=f_dist, fill=rgb(spec["color"]), anchor="mm",
           stroke_width=3, stroke_fill=(250, 250, 250))

ACCESS_STYLE = {
    "walk": ("#8b98a6", None),
    "sky": ("#4a90d9", (7, 5)),
    "heaven": ("#4a90d9", (7, 5)),
    "dead": ("#9b74c9", (7, 5)),
    "otherworld": ("#e08a3c", (6, 4)),
    "moon": ("#e08a3c", (6, 4)),
}
for a, b, w in ROADS:
    if a not in POS or b not in POS:
        continue
    x1, y1 = POS[a]
    x2, y2 = POS[b]
    col = rgb(COL[group(a) if group(a) == group(b) else ("其他" if a in OTHER else group(a))])
    acc = MM.edge_access(a, b)
    if acc == "walk":
        d.line([x1, y1, x2, y2], fill=col + (120,), width=2)
    else:
        acol = rgb(ACCESS_STYLE[acc][0])
        # 虚线：分段画
        n = 7
        for i in range(n):
            t0, t1 = i / n, (i + 0.55) / n
            d.line([x1 + (x2 - x1) * t0, y1 + (y2 - y1) * t0,
                    x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1], fill=acol + (200,), width=2)
    if w >= 20:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        d.rectangle([mx - 9, my - 7, mx + 9, my + 7], fill=(247, 250, 252, 235))
        d.text((mx, my), str(w), font=f_w, fill="#2d3748", anchor="mm")

# LEGEND_DONE 图例：虚线 = 不能步行
_ly = 74
for _lab, _col in (("实线 步行可达", "#8b98a6"), ("虚线 要飞（天界/上空）", "#4a90d9"),
                   ("虚线 要过三途川（亡者）", "#9b74c9"), ("虚线 要隙间（月都/魔界/梦境）", "#e08a3c")):
    d.line([24, _ly, 52, _ly], fill=rgb(_col) + (220,), width=3)
    d.text((58, _ly), _lab, font=f_sm, fill="#4a5568", anchor="lm")
    _ly += 17

for n, (x, y) in sorted(POS.items(), key=lambda kv: kv[0]):
    col = rgb(COL[group(n)])
    r = 7 if group(n) == "地面" else 6
    d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    d.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], outline=col + (90,), width=1)
    tx, ty = x + 11, y
    if n in ("幻想乡上空", "月之都", "天界"):
        tx, ty = x - 11, y - 12
    anchor = "lm" if tx > x else "mm"
    d.text((tx, ty), short(n), font=f_lab, fill="#1a202c", anchor=anchor,
           stroke_width=2, stroke_fill=(247, 250, 252))

img.save(os.path.join(HERE, "map.png"))

# ---- SVG ----
svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
       'font-family="Microsoft YaHei, sans-serif">',
       f'<rect width="100%" height="100%" fill="#f7fafc"/>',
       '<text x="24" y="34" font-size="22" fill="#1a202c">幻想乡路网（示意；边上的数字＝步行分钟）</text>',
       '<text x="24" y="58" font-size="12" fill="#718096">map.json · 未知路段按 25 分钟 · 非官方比例</text>',
       ]
for _name, _spec in (M.get("districts") or {}).items():
    _sx, _sy = _spec["seed"]
    _col = _spec["color"]
    svg.append(f'<circle cx="{_sx}" cy="{_sy}" r="3" fill="{_col}"/>')
    svg.append(f'<text x="{_sx}" y="{_sy}" font-size="15" text-anchor="middle" '
               f'fill="{_col}">{_name}</text>')
for a, b, w in ROADS:
    if a not in POS or b not in POS:
        continue
    x1, y1 = POS[a]
    x2, y2 = POS[b]
    col = COL[group(a) if group(a) == group(b) else ("其他" if a in OTHER else group(a))]
    svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="1.8" opacity=".5"/>')
    if w >= 20:
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        svg.append(f'<rect x="{mx-9}" y="{my-7}" width="18" height="14" fill="#f7fafc" opacity=".9"/>')
        svg.append(f'<text x="{mx}" y="{my+2}" font-size="9" fill="#2d3748" text-anchor="middle">{w}</text>')
for n, (x, y) in POS.items():
    col = COL[group(n)]
    svg.append(f'<circle cx="{x}" cy="{y}" r="{7 if group(n)=="地面" else 6}" fill="{col}"/>')
    svg.append(f'<text x="{x+11}" y="{y+4}" font-size="11" fill="#1a202c">{short(n)}</text>')
svg.append("</svg>")
open(os.path.join(HERE, "map.svg"), "w", encoding="utf-8").write("\n".join(svg))
print("map.png / map.svg:", len(POS), "节点,", len(ROADS), "条路")
