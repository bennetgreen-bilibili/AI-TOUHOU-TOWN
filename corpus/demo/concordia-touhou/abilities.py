# -*- coding: utf-8 -*-
"""角色的「移动能力」：同一个地点，不同角色走/飞到的时间不一样。

两个来源：
  1. 种族：天狗能飞、妖精会飘、幽灵穿墙、鬼跑得快、人类只能走；
  2. 能力关键词：飞行、瞬间移动、境界、时间停止……

输出 `speed_of(name) -> (倍数, 方式, 说明)`：
  · 倍数是「相对人类步行」的速度倍率（2.0 = 用时减半）；
  · 方式 ∈ walk / fly / fast / warp；warp 直接按 1 格算（15 分钟）——
    境界、瞬移这类能力不该被里程表卡住。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "..", "data"))

# 种族基准（人类 = 1.0）
RACE = [
    (r"天狗", 4.0, "fly"), (r"吸血鬼", 2.5, "fly"), (r"恶魔", 2.5, "fly"),
    (r"妖精", 3.0, "fly"), (r"幽灵|亡灵", 1.5, "walk"), (r"神灵", 2.0, "fly"),
    (r"妖怪|付丧神", 2.0, "fly"), (r"鬼|夜叉", 2.0, "walk"),
    (r"月兔|玉兔", 2.5, "fly"), (r"月人|天人", 2.0, "fly"),
    (r"魔法使", 2.0, "fly"), (r"巫女|风祝|人类|僧|道士|尼|巫子", 1.0, "walk"),
]

# 能力关键词（覆盖种族，倍数更极端）
ABILITY = [
    (r"瞬间移动|瞬移|传送|空间移动", 0.05, "warp"),
    (r"境界", 0.05, "warp"),
    (r"光速|光子|时间停止|停止时间|操纵时间", 3.0, "fast"),
    (r"飞行|飞翔|飞上|飞在|腾空", 2.5, "fly"),
    (r"速度|加速|迅捷", 2.0, "fast"),
]

# 手工校正：数据里能力字段写得太笼统的角色
OVERRIDE = {
    "博丽灵梦": (2.5, "fly", "巫女，但习惯直接飞"),
    "雾雨魔理沙": (3.0, "fly", "骑扫帚飞行"),
    "十六夜咲夜": (3.0, "fast", "时间停止赶路（限制：不能带别人）"),
    "八云紫": (0.05, "warp", "境界：隙间直达"),
    "蕾米莉亚·斯卡蕾特": (2.5, "fly", "吸血鬼飞行"),
    "东风谷早苗": (2.5, "fly", "风祝，飞行"),
    "射命丸文": (4.0, "fly", "天狗最快"),
    "魂魄妖梦": (2.0, "fast", "半人半灵，跑得快"),
    "西行寺幽幽子": (1.5, "walk", "亡灵，慢悠悠"),
    "八意永琳": (2.0, "walk", "月人，脚程稳"),
    "蓬莱山辉夜": (1.5, "walk", "公主不赶路"),
    "上白泽慧音": (1.0, "walk", "人类教师"),
    "本居小铃": (1.0, "walk", "人类"),
    "稗田阿求": (1.0, "walk", "人类"),
    "茨木华扇": (2.0, "walk", "仙人/鬼"),
    "伊吹萃香": (2.0, "walk", "鬼，走得快"),
    "星熊勇仪": (2.0, "walk", "鬼"),
    "琪露诺": (3.0, "fly", "妖精会飞但没方向感"),
    "露米娅": (2.0, "fly", "妖怪"),
    "米斯蒂娅·萝蕾拉": (2.0, "fly", "夜雀"),
    "橙": (3.0, "fly", "猫又，活蹦乱跳"),
    "八云蓝": (2.5, "fly", "九尾狐"),
    "藤原妹红": (2.5, "fly", "不死人，飞行"),
    "河城荷取": (2.5, "fly", "河童，飞行/游水"),
    "犬走椛": (4.0, "fly", "白狼天狗"),
    "射命丸文": (4.0, "fly", "天狗最快"),
}

_cache: dict[str, tuple[float, str, str]] = {}
_con = None


def _db():
    global _con
    if _con is None:
        _con = sqlite3.connect(os.path.join(DATA, "touhou.db"), check_same_thread=False)
        _con.row_factory = sqlite3.Row
    return _con


def _text(v) -> str:
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            return v
    if isinstance(v, list):
        return "、".join(x.get("text", "") if isinstance(x, dict) else str(x) for x in v)
    return str(v or "")


def speed_of(name: str) -> tuple[float, str, str]:
    """(倍数, 方式, 说明)；查不到默认按人类步行。"""
    if name in _cache:
        return _cache[name]
    if name in OVERRIDE:
        mult, mode, why = OVERRIDE[name]
        _cache[name] = (mult, mode, why)
        return _cache[name]
    r = _db().execute("SELECT race, job, card_json FROM characters WHERE name = ?",
                      (name,)).fetchone()
    if not r:
        _cache[name] = (1.0, "walk", "库里没有，按人类步行")
        return _cache[name]
    race, job = _text(r["race"]), _text(r["job"])
    try:
        card = json.loads(r["card_json"] or "{}")
    except Exception:
        card = {}
    ability = _text(card.get("ability"))
    mult, mode, why = 1.0, "walk", "人类步行"
    for pat, m, md in RACE:
        if re.search(pat, race):
            mult, mode, why = m, md, f"种族：{race}"
            break
    for pat, m, md in ABILITY:
        if re.search(pat, ability):
            mult, mode, why = m, md, f"能力：{_first_hit(pat, ability)}"
            break
    if re.search(r"飞", job) or re.search(r"飞", ability):
        if mode == "walk":
            mult, mode = 2.0, "fly"
    _cache[name] = (mult, mode, why)
    return _cache[name]


def _first_hit(pat: str, text: str) -> str:
    m = re.search(pat, text)
    if not m:
        return text[:12]
    i = max(0, m.start() - 4)
    return text[i:m.end() + 6].strip()


def table(names: list[str]) -> list[tuple[str, float, str, str]]:
    out = []
    for n in names:
        mult, mode, why = speed_of(n)
        out.append((n, mult, mode, why))
    return sorted(out, key=lambda x: -x[1])


if __name__ == "__main__":
    import sys

    names = sys.argv[1:] or ["博丽灵梦", "雾雨魔理沙", "十六夜咲夜", "八云紫",
                             "射命丸文", "本居小铃", "琪露诺", "西行寺幽幽子"]
    for n, mult, mode, why in table(names):
        print(f"{n:14s} ×{mult:<5g}{mode:5s}{why}")

# ── 通行资格 ─────────────────────────────────────────────────────────────
# 路网上有些地方不是「走得快慢」的问题，而是「去不去得了」：
#   walk        普通道路，谁都能走
#   sky         要飞上去（幻想乡上空、辉针城）
#   heaven      天界（有顶天）：飞上去，或本来就是亡灵/幽灵
#   dead        冥界那一侧：中有之道 → 三途川 → 彼岸，得是亡灵/幽灵，或被带过去
#   otherworld  魔界、梦境世界：没有隙间/梦境能力进不去
#   moon        月之都：只有隙间（或月之使者）能到
SEVERITY = {"walk": 0, "sky": 1, "heaven": 1, "dead": 2, "otherworld": 3, "moon": 4}

REQ_TEXT = {
    "sky": "要能飞",
    "heaven": "要能飞、或是亡灵",
    "dead": "要渡过三途川（亡灵/幽灵，或被带过去）",
    "otherworld": "要能开隙间/入梦",
    "moon": "只有隙间能到月球",
}


def _race(name: str) -> str:
    """尽量从库里拿种族；拿不到就用空串。"""
    try:
        con = sqlite3.connect(os.path.join(DATA, "touhou.db"), check_same_thread=False)
        row = con.execute("SELECT race FROM characters WHERE name=?", (name,)).fetchone()
        con.close()
        if row and row[0]:
            return row[0]
    except Exception:
        pass
    return (OVERRIDE.get(name) or ("", "", ""))[2] if name in OVERRIDE else ""


def can_go(name: str, req: str) -> tuple[bool, str]:
    """能不能满足 req 这一级的通行要求。"""
    if req in ("", None, "walk"):
        return True, ""
    mult, mode, why = speed_of(name)
    race = _race(name)
    if req in ("sky", "heaven"):
        if mode in ("fly", "warp") or re.search(r"妖精|天狗|吸血鬼|恶魔|幽灵|亡灵|神灵|月人|天人", race):
            return True, ""
        return False, REQ_TEXT[req]
    if req == "dead":
        if re.search(r"亡灵|幽灵|半人半灵", race) or mode == "warp":
            return True, ""
        return False, REQ_TEXT["dead"]
    if req in ("otherworld", "moon"):
        if mode == "warp":
            return True, ""
        return False, REQ_TEXT[req]
    return True, ""
