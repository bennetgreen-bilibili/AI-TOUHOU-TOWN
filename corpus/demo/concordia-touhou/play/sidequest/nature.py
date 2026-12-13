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
        "win": {
            "coins": 0, "rel": 4, "trust": 3, "body": 0, "spirit": 6, "mood": 4,
            "enemy_tag": "mentor", "witness_rel": (1, 0),
        },
        "lose": {
            "coins": 0, "rel": 2, "trust": 2, "body": 1, "spirit": 4,
            "enemy_tag": "mentor",
        },
        "timeout": {"coins": 0, "rel": 1, "trust": 1, "body": 1},
        "win_line": "点到为止的一场，双方都留了手，彼此切磋颇有心得。",
        "lose_line": "输是输了，但对方收手很快，还顺带指点了你两句。",
    },
    "game": {
        "label": "游戏", "stakes": 1,
        "difficulty": {"hp_mul": 0.80, "bullet_mul": 0.80, "speed_mul": 0.95},
        "bombs_delta": 1,
        "win": {
            "coins": 450, "rel": 3, "trust": 1, "body": 0, "mood": 5,
            "region": {"festivity": 6}, "witness_rel": (2, 0),
        },
        "lose": {
            "coins": 150, "rel": 1, "body": 1, "mood": -1,
            "region": {"festivity": 3}, "witness_rel": (1, 0),
        },
        "timeout": {"coins": 0, "rel": 1, "body": 1, "region": {"festivity": 2}},
        "win_line": "赢了彩头，周遭气氛也热闹了起来，对方只当是玩闹。",
        "lose_line": "彩头归了对方，大家笑闹一场，倒没人真往心里去。",
    },
    "duel": {
        "label": "决斗", "stakes": 2,
        "difficulty": {"hp_mul": 1.00, "bullet_mul": 1.00, "speed_mul": 1.00},
        "bombs_delta": 0,
        "win": {
            "coins": 1200, "rel": 2, "trust": 5, "body": 0, "mood": 4,
            "faction": 4, "enemy_tag": "comrade", "witness_rel": (1, 2),
        },
        "lose": {
            "coins": 500, "rel": 0, "trust": 2, "body": 2, "mood": -4,
            "faction": -1,
        },
        "timeout": {"coins": 0, "rel": 0, "trust": 1, "body": 1},
        "win_line": "堂堂正正赢下来的一场，双方都记住了彼此的斤两。",
        "lose_line": "愿赌服输，虽失了一点颜面，却也在交手中摸清了对方路数。",
    },
    "defend": {
        "label": "守护", "stakes": 2,
        "difficulty": {"hp_mul": 1.10, "bullet_mul": 1.10, "speed_mul": 1.00},
        "bombs_delta": 0,
        "win": {
            "coins": 1000, "rel": 0, "trust": 2, "body": 0,
            "giver_rel": 4, "faction": 6, "giver_tag": "favor",
            "region": {"alert": -8, "prosperity": 5}, "witness_rel": (1, 2),
        },
        "lose": {
            "coins": 400, "rel": -2, "body": 2,
            "faction": -3, "region": {"alert": 8, "prosperity": -4},
        },
        "timeout": {"coins": 0, "rel": -1, "body": 1, "region": {"alert": 3}},
        "win_line": "守住的东西安然无恙，委托人与周遭街坊都松了口气。",
        "lose_line": "东西没守住，好在人没大碍，四周风声也跟着紧了起来。",
        "reverse_win_line": "反客为主，你硬生生压过了守方的气势。",
        "reverse_lose_line": "攻势受挫，对方守得滴水不漏。",
    },
    "exterminate": {
        "label": "讨伐", "stakes": 3,
        "difficulty": {"hp_mul": 1.30, "bullet_mul": 1.20, "speed_mul": 1.05},
        "bombs_delta": -1,
        "win": {
            "coins": 1800, "rel": -2, "trust": 3, "body": 0,
            "giver_rel": 5, "faction": 8, "enemy_tag": "suspicion", "giver_tag": "favor",
            "region": {"anomaly": -12, "alert": -8}, "witness_rel": (1, 3),
        },
        "lose": {
            "coins": 800, "rel": -4, "body": 3,
            "faction": -4, "region": {"anomaly": 10, "alert": 10},
        },
        "timeout": {"coins": 0, "rel": -2, "body": 2, "region": {"anomaly": 4, "alert": 4}},
        "win_line": "这一场打出了威名，周遭躁动的异变气息也随之平复。",
        "lose_line": "讨伐失手，伤得不轻，当地的异变与戒备反而更重了。",
        "reverse_win_line": "你正面击退了前来讨伐的对手，一时间风声鹤唳。",
        "reverse_lose_line": "没能拦住对方的讨伐，只得暂避锋芒。",
    },
    "emergency": {
        "label": "突发", "stakes": 3,
        "difficulty": {"hp_mul": 1.15, "bullet_mul": 1.15, "speed_mul": 1.05},
        "bombs_delta": 0,
        "win": {
            "coins": 900, "rel": 1, "trust": 3, "body": 0,
            "giver_rel": 4, "giver_tag": "favor",
            "faction": 5, "region": {"anomaly": -10, "alert": -6}, "witness_rel": (2, 3),
        },
        "lose": {
            "coins": 300, "rel": -1, "body": 3,
            "faction": -2, "region": {"anomaly": 8, "alert": 6, "prosperity": -4},
        },
        "timeout": {"coins": 0, "rel": 0, "body": 2, "region": {"anomaly": 3, "alert": 3}},
        "win_line": "突发骚动被迅速压了下去，在场众人无不暗松一口气。",
        "lose_line": "事情闹大了些，你替旁人挡了最重的一下，周遭一时乱作一团。",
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
    # 统一经由 World._rel 读取亲密关系（修复旧版只读 me["aff"] 导致的双向分裂）
    rel = world._rel(world.player, enemy) if hasattr(world, "_rel") else int((me.get("aff") or {}).get(enemy, 0))
    if rel >= 40:
        hp_mul *= 0.92
        bullet_mul *= 0.90
        notes.append("%s 手下留情" % enemy)
    elif rel <= -20:
        hp_mul *= 1.08
        bullet_mul *= 1.10
        notes.append("%s 动了真格" % enemy)
    from core import species as species_mod
    my_prof = species_mod.classify_species(world.player, me)
    body = int(me.get("body") or 0)
    if 0 < body < 40 and not my_prof["hourai"]:
        lives = 2
        notes.append("你身上还带着伤")
    hour = world.fmt()[1]
    en_actor = actors.get(enemy) or {}
    race = species_mod.resolve_race(enemy, en_actor)
    en_prof = species_mod.classify_species(enemy, en_actor)
    if (hour >= 21 or hour < 5) and any(k in race for k in ("妖", "灵", "鬼")):
        hp_mul *= 1.05
        notes.append("入夜后的 %s 更精神" % enemy)
    if en_prof["full_moon_form"] and species_mod.is_full_moon_night(world):
        hp_mul *= 1.10
        bullet_mul *= 1.08
        notes.append("满月激发了 %s 的%s" % (enemy, en_prof["full_moon_form"]))
    if en_prof["key"] == "vampire":
        haz = species_mod.vampire_hazard(world, en_actor, name=enemy,
                                         place=tpl.get("place") or me.get("place"),
                                         sub=me.get("sub"))
        if haz["sunlight"] >= 2 or haz["running_water"] >= 2 or haz["rain"] >= 2:
            hp_mul *= 0.90
            notes.append("日光或流水削弱了 %s" % enemy)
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
