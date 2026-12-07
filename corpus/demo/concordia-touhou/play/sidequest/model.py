# -*- coding: utf-8 -*-
"""sidequest/model.py —— 支线模板的读取、校验、打包与结算。

模板只引用世界里真实存在的人与地点；一场弹幕 = engine 的 spec。
胜负的分量与难度不写在模板里，由 nature（战斗性质）决定：
nature.py 给基础系数，这里再按现场上下文（好感、体力、昼夜）微调。
"""

import json
import os
import sys

from combat import engine
from sidequest import nature as nature_mod

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates.json")
STATE_KEY = "battles"          # 打到世界里的支线记录
LAST_KEY = "last_encounter"    # 上次随机遭遇的分钟数


def _paths():
    """源码在 sidequest/，打包后在 _MEIPASS/sidequest/。"""
    yield TEMPLATES
    base = getattr(sys, "_MEIPASS", "")
    if base:
        yield os.path.join(base, "sidequest", "templates.json")


def load():
    for path in _paths():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return list(data.get("templates") or [])
        except (OSError, ValueError):
            continue
    return []


def validate(world, templates=None):
    """返回问题列表；空列表 = 全部可用。"""
    problems = []
    actors = world.d.get("actors") or {}
    places = world.d.get("places") or {}
    seen = set()
    for i, t in enumerate(templates if templates is not None else load()):
        tag = t.get("id") or "#%d" % i
        if tag in seen:
            problems.append("%s：id 重复" % tag)
        seen.add(tag)
        for field in ("title", "giver", "place", "enemy"):
            if not t.get(field):
                problems.append("%s：缺 %s" % (tag, field))
        if t.get("giver") and t["giver"] not in actors:
            problems.append("%s：giver「%s」不在世界里" % (tag, t["giver"]))
        if t.get("enemy") and t["enemy"] not in actors:
            problems.append("%s：enemy「%s」不在世界里" % (tag, t["enemy"]))
        if t.get("place") and t["place"] not in places:
            problems.append("%s：place「%s」不在世界里" % (tag, t["place"]))
        if t.get("nature") not in nature_mod.NATURES:
            problems.append("%s：nature「%s」不认识" % (tag, t.get("nature")))
        hp = t.get("enemy_hp")
        if not isinstance(hp, (int, float)) or not 30 <= hp <= 300:
            problems.append("%s：enemy_hp 应在 30..300" % tag)
        bombs = t.get("bombs")
        if not isinstance(bombs, int) or not 0 <= bombs <= 5:
            problems.append("%s：bombs 应在 0..5" % tag)
        phases = t.get("phases")
        if not isinstance(phases, list) or not 1 <= len(phases) <= 4:
            problems.append("%s：phases 应为 1..4 段" % tag)
            continue
        for j, ph in enumerate(phases):
            kind = ph.get("kind")
            if kind not in engine.KINDS:
                problems.append("%s 第%d段：kind「%s」不认识" % (tag, j + 1, kind))
            if not 2 <= float(ph.get("duration", 0)) <= 30:
                problems.append("%s 第%d段：duration 应在 2..30" % (tag, j + 1))
            if not 0.1 <= float(ph.get("interval", 0)) <= 2:
                problems.append("%s 第%d段：interval 应在 0.1..2" % (tag, j + 1))
            if not 1 <= int(ph.get("n", 0)) <= 40:
                problems.append("%s 第%d段：n 应在 1..40" % (tag, j + 1))
            if not 40 <= float(ph.get("speed", 0)) <= 300:
                problems.append("%s 第%d段：speed 应在 40..300" % (tag, j + 1))
    return problems


def find(world, key=""):
    """按 id/title/地名找模板；key 为空时返回 None。"""
    key = (key or "").strip()
    if not key:
        return None
    for t in load():
        for field in ("id", "title", "place", "enemy", "giver"):
            if t.get(field) == key:
                return t
    for t in load():
        if key in (t.get("title") or "") or key in (t.get("id") or ""):
            return t
    return None


def at_place(world, place=None):
    """当前地点可打的支线（giver/enemy 都在世界里）。"""
    place = place or world.here_place()
    actors = world.d.get("actors") or {}
    out = []
    for t in load():
        if place and t.get("place") != place:
            continue
        if t.get("giver") in actors and t.get("enemy") in actors:
            out.append(t)
    return out


def encounter(world, chance=0.06, cooldown=90):
    """随机遭遇：返回模板或 None；不重复触发、有冷却。"""
    last = world.d.get(LAST_KEY)
    if last is not None and world.minutes - int(last) < cooldown:
        return None
    cand = at_place(world)
    if not cand or world.rnd.random() >= chance:
        return None
    tpl = cand[world.rnd.randrange(len(cand))]
    world.d[LAST_KEY] = world.minutes
    return tpl


def summary(tpl, world=None):
    """给玩家的性质/难度一行。"""
    nat, code = nature_mod.get(tpl)
    return nature_mod.line(world, tpl, nat, code)


def build_spec(tpl, world=None):
    """模板 + 性质 + 现场 → engine spec；数值在这里定死，引擎不含规则。"""
    nat, code = nature_mod.get(tpl)
    diff = nat["difficulty"]
    hp_mul, bullet_mul, lives, notes = nature_mod.context(world, tpl)
    hp = max(20, int(round(float(tpl.get("enemy_hp", 80)) * diff["hp_mul"] * hp_mul)))
    phases = []
    for p in tpl.get("phases") or []:
        q = dict(p)
        q["n"] = max(2, int(round(int(q.get("n", 8)) * diff["bullet_mul"] * bullet_mul)))
        q["speed"] = max(40.0, round(float(q.get("speed", 110)) * diff["speed_mul"], 1))
        phases.append(q)
    stars, _ = nature_mod.stars(world, tpl, nat)
    return {
        "seed": int(getattr(world, "seed", 17)) if world is not None else 17,
        "title": tpl.get("title") or "弹幕",
        "enemy": tpl.get("enemy") or "???",
        "enemy_hp": hp,
        "bombs": max(1, min(4, int(tpl.get("bombs", 2)) + int(nat.get("bombs_delta", 0)))),
        "lives": lives,
        "phases": phases,
        "nature": code,
        "nature_label": nat["label"],
        "stakes": nat["stakes"],
        "difficulty": stars,
        "notes": list(notes),
    }


def _coins(me, dv):
    me["coins"] = max(0, int(me.get("coins") or 0) + int(dv))


def _apply(world, me, enemy, eff):
    """按性质效果写回世界，返回要显示的一行效果。"""
    coins = int(eff.get("coins", 0))
    rel = int(eff.get("rel", 0))
    body = int(eff.get("body", 0))
    _coins(me, coins)
    if rel:
        # 关系轴是玩家一侧的 aff（ui.show_info 读的就是它）
        world._rel_add(world.player, enemy, rel)
    if body:
        me["body"] = max(1, int(me.get("body", 10) or 10) - body)
    return coins, rel, body


def _cost(eff):
    """损失表里的 coins 写的是正数金额，结算时转成负数。"""
    e = dict(eff or {})
    e["coins"] = -abs(int(e.get("coins", 0)))
    return e


def _effect_line(label, coins, rel, body, enemy, stats, prefix=""):
    parts = []
    if coins:
        parts.append("文钱 %+d" % coins)
    if rel:
        parts.append("%s好感 %+d" % (enemy, rel))
    if body:
        parts.append("体力 %+d" % -body)
    detail = "，".join(parts) or "无得失"
    return "结算（%s）：%s%s；%s。" % (label, prefix, detail, stats)


def settle(world, tpl, result):
    """把一场胜负按性质写回世界，返回要说给玩家听的几行字。"""
    result = result or {}
    outcome = result.get("outcome")
    nat, code = nature_mod.get(tpl)
    label = nat["label"]
    me = world.d["actors"].get(world.player) or {}
    enemy = tpl.get("enemy") or ""
    stats = "擦弹 %d，用时 %.1f 秒" % (int(result.get("graze") or 0),
                                    float(result.get("time") or 0.0))
    lines = []
    effect = None

    if outcome == "won":
        coins, rel, body = _apply(world, me, enemy, nat["win"])
        world.add_fact("%s 在「%s」（%s）中赢了 %s。" % (world.player, tpl.get("title"), label, enemy),
                       visible=0.7)
        lines.append(tpl.get("win") or "你赢了。")
        lines.append(nat.get("win_line") or "")
        effect = _effect_line(label, coins, rel, body, enemy, stats)
    elif outcome == "lost":
        coins, rel, body = _apply(world, me, enemy, _cost(nat["lose"]))
        world.add_fact("%s 在「%s」（%s）中输给了 %s。" % (world.player, tpl.get("title"), label, enemy),
                       visible=0.6)
        lines.append(tpl.get("lose") or "你输了。")
        lines.append(nat.get("lose_line") or "")
        effect = _effect_line(label, coins, rel, body, enemy, stats)
    elif outcome == "timeout":
        coins, rel, body = _apply(world, me, enemy, _cost(nat["timeout"]))
        world.add_fact("%s 与 %s 的「%s」（%s）未分胜负。" % (world.player, enemy, tpl.get("title"), label),
                       visible=0.5)
        lines.append("打到时限，双方都没能分出胜负。")
        effect = _effect_line(label, coins, rel, body, enemy, stats, prefix="未分胜负，")
    elif outcome == "closed":
        lines.append("你退出了弹幕。支线没有结果，也没有损失。")
    else:
        err = result.get("error") or "弹幕没能正常结束"
        lines.append("弹幕窗没有跑完（%s）。这次不算数。" % err)

    if effect:
        lines.append(effect)
    if outcome in ("won", "lost", "timeout"):
        world.d.setdefault(STATE_KEY, []).append({
            "id": tpl.get("id"), "title": tpl.get("title"), "enemy": enemy,
            "nature": code, "outcome": outcome, "minutes": world.minutes,
        })
        world.d[STATE_KEY][:] = world.d[STATE_KEY][-80:]
    return [ln for ln in lines if ln]
