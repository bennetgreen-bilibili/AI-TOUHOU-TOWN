# -*- coding: utf-8 -*-
"""sidequest/nature.py —— 战斗性质表。

同一套弹幕，性质不同，胜负的分量就不同：
切磋（spar）点到为止，输了也长本事；讨伐（exterminate）输了要伤筋动骨。
难度也由性质决定：性质给基础系数，再叠加现场上下文（好感、体力、昼夜）。
模板只写 nature 字段，不再各自硬编码 reward/penalty。
"""

NATURES = {
    "spar": {
        "label": "切磋", "stakes": 1,
        "difficulty": {"hp_mul": 0.75, "bullet_mul": 0.70, "speed_mul": 0.90},
        "bombs_delta": 1,
        "win": {"coins": 10, "rel": 4, "body": 0},
        "lose": {"coins": 0, "rel": 1, "body": 1},
        "timeout": {"coins": 0, "rel": 0, "body": 1},
        "win_line": "点到为止的一场，双方都留了手。",
        "lose_line": "输是输了，但对方收手很快，还指点了你两句。",
    },
    "game": {
        "label": "游戏", "stakes": 1,
        "difficulty": {"hp_mul": 0.80, "bullet_mul": 0.80, "speed_mul": 0.95},
        "bombs_delta": 1,
        "win": {"coins": 15, "rel": 3, "body": 0},
        "lose": {"coins": 5, "rel": 0, "body": 1},
        "timeout": {"coins": 0, "rel": 0, "body": 1},
        "win_line": "赢了彩头，对方也只当是玩。",
        "lose_line": "彩头归了对方，倒没什么人真往心里去。",
    },
    "duel": {
        "label": "决斗", "stakes": 2,
        "difficulty": {"hp_mul": 1.00, "bullet_mul": 1.00, "speed_mul": 1.00},
        "bombs_delta": 0,
        "win": {"coins": 40, "rel": 6, "body": 0},
        "lose": {"coins": 20, "rel": -4, "body": 2},
        "timeout": {"coins": 0, "rel": -1, "body": 1},
        "win_line": "堂堂正正赢下来的一场。",
        "lose_line": "愿赌服输，对方也记住了你的斤两。",
    },
    "defend": {
        "label": "守护", "stakes": 2,
        "difficulty": {"hp_mul": 1.10, "bullet_mul": 1.10, "speed_mul": 1.00},
        "bombs_delta": 0,
        "win": {"coins": 35, "rel": 8, "body": 0},
        "lose": {"coins": 15, "rel": -3, "body": 2},
        "timeout": {"coins": 0, "rel": -2, "body": 1},
        "win_line": "守住的东西还在，委托人也松了口气。",
        "lose_line": "东西没守住，好在人没大碍。",
    },
    "exterminate": {
        "label": "讨伐", "stakes": 3,
        "difficulty": {"hp_mul": 1.30, "bullet_mul": 1.20, "speed_mul": 1.05},
        "bombs_delta": -1,
        "win": {"coins": 60, "rel": 10, "body": 0},
        "lose": {"coins": 30, "rel": -6, "body": 3},
        "timeout": {"coins": 0, "rel": -3, "body": 2},
        "win_line": "这一场打出了名声。",
        "lose_line": "讨伐失手，伤得不轻，对方也记下了这笔。",
    },
    "emergency": {
        "label": "突发", "stakes": 3,
        "difficulty": {"hp_mul": 1.15, "bullet_mul": 1.15, "speed_mul": 1.05},
        "bombs_delta": 0,
        "win": {"coins": 30, "rel": 5, "body": 0},
        "lose": {"coins": 10, "rel": -2, "body": 3},
        "timeout": {"coins": 0, "rel": -1, "body": 2},
        "win_line": "事情压下去了，没人受伤是万幸。",
        "lose_line": "事情闹大了些，你替人挡了最重的一下。",
    },
}

DEFAULT_NATURE = "duel"


def get(tpl):
    """模板的性质；不认识的按决斗算（旧模板兼容）。"""
    code = (tpl or {}).get("nature") or DEFAULT_NATURE
    return NATURES.get(code) or NATURES[DEFAULT_NATURE], (code if code in NATURES else DEFAULT_NATURE)


def context(world, tpl):
    """现场上下文：好感、体力、昼夜。返回 (hp_mul, bullet_mul, lives, notes)。"""
    hp_mul = 1.0
    bullet_mul = 1.0
    lives = 3
    notes = []
    if world is None:
        return hp_mul, bullet_mul, lives, notes
    actors = world.d.get("actors") or {}
    enemy = tpl.get("enemy") or ""
    me = actors.get(world.player) or {}
    # 游戏里的关系轴是「玩家对某人」的 aff（见 ui.show_info）
    rel = int((me.get("aff") or {}).get(enemy, 0))
    if rel >= 40:
        hp_mul *= 0.92
        bullet_mul *= 0.90
        notes.append("%s 手下留情" % enemy)
    elif rel <= -20:
        hp_mul *= 1.08
        bullet_mul *= 1.10
        notes.append("%s 动了真格" % enemy)
    body = int(me.get("body") or 0)
    if 0 < body < 40:
        lives = 2
        notes.append("你身上还带着伤")
    hour = world.fmt()[1]
    race = str((actors.get(enemy) or {}).get("race") or "")
    if (hour >= 21 or hour < 5) and any(k in race for k in ("妖", "灵", "鬼")):
        hp_mul *= 1.05
        notes.append("入夜后的 %s 更精神" % enemy)
    return hp_mul, bullet_mul, lives, notes


def stars(world, tpl, nat):
    """1..5 星难度：性质打底，上下文加减。"""
    n = int(nat.get("stakes", 2))
    hp_mul, bullet_mul, lives, notes = context(world, tpl)
    if any("留手" in s for s in notes):
        n -= 1
    if any("真格" in s for s in notes):
        n += 1
    if lives < 3:
        n += 1
    if any("更精神" in s for s in notes):
        n += 1
    return max(1, min(5, n)), notes


def line(world, tpl, nat, code):
    """给玩家看的一行：【切磋】难度 ★★☆（说明）。"""
    n, notes = stars(world, tpl, nat)
    glyph = "★" * n + "☆" * (5 - n)
    tail = "（%s）" % "；".join(notes) if notes else ""
    return "【%s】难度 %s  %d/5%s" % (nat.get("label") or code, glyph, n, tail)
