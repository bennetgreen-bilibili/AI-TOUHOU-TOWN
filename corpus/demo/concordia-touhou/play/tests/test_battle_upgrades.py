# -*- coding: utf-8 -*-
"""战斗结算升级、自由招数好感/评价、防刷冷却与在场角色即兴切磋测试。"""

import os
import sys

PLAY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY_DIR not in sys.path:
    sys.path.insert(0, PLAY_DIR)

import world as world_mod  # noqa: E402
from app_session import GameSession  # noqa: E402
from combat import duel as duel_mod  # noqa: E402
from sidequest import model as sq  # noqa: E402


def test_free_move_impressions_affect_affinity_and_settle():
    """自由招数的风雅/借物奇招加好感与评价，不讲武德的损招扣好感与评价，并在结算写回世界。"""
    w = world_mod.World(seed=17)
    tpl = sq.find(w, "赛钱箱保卫战")
    spec = sq.build_spec(tpl, w)
    enemy = spec["enemy"]

    # 1. 借物奇招（御币）+ 谈笑化解 -> 正向评价与好感
    d1 = duel_mod.SpellDuel(spec, world=w, seed=17)
    out1 = d1.step("free", free_text="我顺手挥动御币挑开弹幕")
    assert d1.free_aff > 0 and d1.free_trust > 0
    assert any("借物灵巧" in x for x in d1.free_impressions)
    assert any("眼前一亮" in ln for ln in out1["lines"])

    # 2. 不讲武德（撒灰偷袭）-> 负向评价与好感
    d2 = duel_mod.SpellDuel(spec, world=w, seed=17)
    out2 = d2.step("free", free_text="我抓起一把香灰朝对方脸上一扬偷袭")
    assert d2.free_aff < 0 and d2.free_trust < 0
    assert any("不讲武德" in x for x in d2.free_impressions)
    assert any("颇有微词" in ln for ln in out2["lines"])

    # 3. 结算写回自由招数评价与好感
    aff0 = w._rel(w.player, enemy)
    res = d2.result()
    res["outcome"] = "closed"
    lines = sq.settle(w, tpl, res)
    assert any("自由招数评价" in ln and "不讲武德" in ln for ln in lines)
    assert w._rel(w.player, enemy) < aff0


def test_settlement_grading_duel_stats_and_retreat():
    """验证无伤完胜加成、文字博弈合数统计、惜败减损与严肃战斗撤退代价。"""
    w = world_mod.World(seed=17)
    tpl = sq.find(w, "赛钱箱保卫战")
    me = w.actor(w.player)
    c0 = int(me.get("coins", 0))

    # 无伤完胜（mode=duel, hits=0）
    lines = sq.settle(w, tpl, {
        "mode": "duel", "outcome": "won", "hits": 0, "graze": 4,
        "rounds": 4, "p_hp": 100, "p_hp_max": 100,
    })
    assert any("【无伤完胜】" in ln for ln in lines)
    assert any("历时 4 合" in ln and "无伤" in ln for ln in lines)
    assert int(me.get("coins", 0)) > c0

    # 惜败（enemy_hp <= 25%）
    w2 = world_mod.World(seed=17)
    tpl2 = sq.find(w2, "半灵的试斩")
    me2 = w2.actor(w2.player)
    me2["coins"] = 2000
    lines2 = sq.settle(w2, tpl2, {
        "mode": "duel", "outcome": "lost", "hits": 4, "graze": 2,
        "rounds": 6, "enemy_hp": 15, "enemy_hp_max": 100,
    })
    assert any("【惜败】" in ln for ln in lines2)
    assert any("微恙" in ln for ln in lines2)

    # 严肃战斗中途撤退扣体力与心情
    w3 = world_mod.World(seed=17)
    tpl3 = sq.find(w3, "赛钱箱保卫战")
    b0 = int(w3.actor(w3.player).get("body", 70))
    lines3 = sq.settle(w3, tpl3, {"mode": "duel", "outcome": "closed", "rounds": 3, "hits": 1})
    assert any("撤出战圈" in ln for ln in lines3)
    assert int(w3.actor(w3.player).get("body", 0)) < b0


def test_minor_quest_cooldown_and_impromptu_spar():
    """验证小支线当日冷却防刷，以及 /battle <在场角色名> 发起即兴切磋。"""
    s = GameSession(seed=17)
    w = s.world
    tpl = sq.find(w, "赛钱箱保卫战")
    # 未触发时不应出现在当地可打列表；经因果激活后才出现
    assert tpl not in sq.at_place(w)
    sq.activate_quest(w, tpl, announce=False)
    assert tpl in sq.at_place(w)
    sq.settle(w, tpl, {"mode": "duel", "outcome": "won", "hits": 1, "graze": 2, "rounds": 3})
    # 打完后同日进入冷却，不再出现在当地可打列表
    assert tpl not in sq.at_place(w)

    # 对同房在场角色发起即兴切磋
    present = [n for n in w.actors_in(awake_only=True) if n != w.player]
    assert present
    target = present[0]
    r = s.step("/battle " + target)
    assert r["ok"] and r["kind"] == "battle_start"
    assert r["battle_spec"]["enemy"] == target
    assert r["battle_spec"]["nature"] == "spar"
    # 出招一次自由奇招后收手
    r2 = s.step("笑着晃了一下衣袖试探步法")
    assert r2["ok"] and r2["kind"] == "duel_round"
    r3 = s.step("退出")
    assert r3["ok"] and r3["kind"] == "battle_settled"


def test_nature_world_impacts_witnesses_and_reverse_role():
    """验证六类性质差异化世界影响：区域态势、派系声望、关系标签、围观者与反方反转语义。"""
    from core import effects as effects_mod

    # 1. 切磋（spar）：不给钱，涨灵力与「指点之谊」，同房围观者印象加深
    w = world_mod.World(seed=17)
    present = [n for n in w.actors_in(awake_only=True) if n != w.player]
    target = present[0]
    spectator = present[1]
    spar_tpl = sq.make_spar_template(w, target)
    c0 = int(w.actor(w.player).get("coins", 0))
    sp0 = w._rel(w.player, spectator)
    lines = sq.settle(w, spar_tpl, {"mode": "duel", "outcome": "won", "hits": 1, "graze": 2, "rounds": 3})
    assert int(w.actor(w.player).get("coins", 0)) == c0
    assert any("指点之谊" in ln for ln in lines)
    assert w._rel(w.player, spectator) > sp0

    # 2. 讨伐（exterminate）：异变度/警戒下降、派系声望大涨、对手挂「心存戒备」
    w2 = world_mod.World(seed=17)
    w2.d["regions"]["人间之里"]["anomaly"] = 40
    w2.d["regions"]["人间之里"]["alert"] = 40
    tpl_ex = sq.find(w2, "村口的夜退治")
    f0 = int(w2.d["factions"]["人间之里"])
    lines2 = sq.settle(w2, tpl_ex, {"mode": "duel", "outcome": "won", "hits": 1, "graze": 3, "rounds": 4})
    assert w2.d["regions"]["人间之里"]["anomaly"] < 40
    assert w2.d["regions"]["人间之里"]["alert"] < 40
    assert int(w2.d["factions"]["人间之里"]) > f0
    assert any("心存戒备" in ln for ln in lines2)

    # 3. 游戏（game）：拉升当地节庆氛围
    w3 = world_mod.World(seed=17)
    fest0 = w3.d["regions"]["红魔馆"]["festivity"]
    tpl_g = sq.find(w3, "雾之湖的采访")
    sq.settle(w3, tpl_g, {"mode": "duel", "outcome": "won", "hits": 1, "graze": 2, "rounds": 3})
    assert w3.d["regions"]["红魔馆"]["festivity"] > fest0

    # 4. 反方视角反转（扮演早苗打「赛钱箱保卫战」defend）：胜后博丽神社警戒上升而非下降，且声望归守矢神社
    w4 = world_mod.World(seed=17)
    w4.set_player("东风谷早苗")
    alert0 = w4.d["regions"]["博丽神社"]["alert"]
    moriya0 = int(w4.d["factions"]["守矢神社"])
    tpl_def = sq.find(w4, "赛钱箱保卫战")
    lines4 = sq.settle(w4, tpl_def, {"mode": "duel", "outcome": "won", "hits": 1, "graze": 2, "rounds": 3})
    assert w4.d["regions"]["博丽神社"]["alert"] > alert0
    assert int(w4.d["factions"]["守矢神社"]) > moriya0
    assert not any("守住的东西安然无恙" in ln for ln in lines4)

