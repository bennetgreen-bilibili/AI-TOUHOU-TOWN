# -*- coding: utf-8 -*-
"""弹幕引擎、支线性质与结算的机械测试。"""

import copy
import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as world_mod
from combat import engine
from sidequest import model as sq
from sidequest import nature as nat_mod


def _spec(**kw):
    spec = {
        "seed": 17,
        "title": "测试弹幕",
        "enemy": "雾雨魔理沙",
        "enemy_hp": 20,
        "bombs": 2,
        "phases": [{"kind": "ring", "duration": 5, "interval": 0.5, "n": 8, "speed": 100}],
    }
    spec.update(kw)
    return spec


def test_battle_construct_and_result_shape():
    b = engine.Battle(_spec())
    r = b.result()
    for key in ("outcome", "time", "graze", "hits", "lives", "bombs",
                "enemy", "enemy_hp", "enemy_hp_max"):
        assert key in r, key
    assert r["outcome"] == "running"


def test_battle_uses_spec_lives():
    b = engine.Battle(_spec(lives=2))
    assert b.result()["lives"] == 2


def test_battle_headless_deterministic():
    a = engine.run_headless(_spec(), seconds=6)
    b = engine.run_headless(_spec(), seconds=6)
    assert a["outcome"] == b["outcome"]
    assert a["time"] == b["time"]
    assert a["graze"] == b["graze"]


def test_battle_small_hp_wins():
    r = engine.run_headless(_spec(enemy_hp=5), seconds=10)
    assert r["outcome"] == "won", r


def test_battle_timeout_when_enemy_tough():
    r = engine.run_headless(_spec(enemy_hp=9999), seconds=2)
    assert r["outcome"] == "running"
    assert r["enemy_hp"] > 0


def test_battle_bomb_spends_and_clears():
    b = engine.Battle(_spec(enemy_hp=100))
    before = b.result()["bombs"]
    b.update(0.0, {"bomb": True})
    after = b.result()
    assert after["bombs"] == before - 1


def test_battle_phase_kinds_known():
    for kind in engine.KINDS:
        r = engine.run_headless(
            _spec(phases=[{"kind": kind, "duration": 2, "interval": 0.5, "n": 3, "speed": 100}]),
            seconds=1)
        assert r["outcome"] in ("running", "won", "lost")


def _world():
    return world_mod.World()


def _aff(w, name):
    return int((w.actor(w.player).get("aff") or {}).get(name, 0))


def test_templates_validate_against_world():
    assert sq.validate(_world()) == []


def test_every_template_has_known_nature():
    w = _world()
    for t in sq.load():
        assert t.get("nature") in nat_mod.NATURES, t.get("id")
        assert nat_mod.NATURES[t["nature"]]["label"]


def test_build_spec_applies_nature_and_context():
    w = _world()
    t = sq.find(w, "夜巡")
    s = sq.build_spec(t, w)
    assert s["nature"] == "spar"
    assert s["enemy_hp"] < float(t["enemy_hp"])          # 切磋手下留情
    assert s["lives"] == 3
    assert len(s["phases"]) == len(t["phases"])
    assert s["seed"] == w.seed
    for p in s["phases"]:
        assert 40 <= p["speed"] <= 300


def test_build_spec_harder_when_exterminate():
    w = _world()
    base = dict(sq.find(w, "夜巡"))
    base["nature"] = "exterminate"
    hard = sq.build_spec(base, w)
    soft = sq.build_spec(sq.find(w, "夜巡"), w)
    assert hard["enemy_hp"] > soft["enemy_hp"]
    assert hard["bombs"] < soft["bombs"]


def test_build_spec_context_hostile_and_hurt():
    w = _world()
    t = sq.find(w, "夜巡")
    soft = sq.build_spec(t, w)
    w.actor(w.player).setdefault("aff", {})[t["enemy"]] = -50   # 你讨厌他
    w.actor(w.player)["body"] = 20                              # 带伤
    hard = sq.build_spec(t, w)
    assert hard["enemy_hp"] > soft["enemy_hp"]
    assert hard["lives"] == 2


def test_summary_line_has_nature_and_stars():
    w = _world()
    line = sq.summary(sq.find(w, "夜巡"), w)
    assert "【切磋】" in line and "★" in line and "难度" in line


def test_settle_spar_win_is_small_reward():
    w = _world()
    t = sq.find(w, "夜巡")
    me = w.actor(w.player)
    coins0 = int(me.get("coins") or 0)
    rel0 = _aff(w, t["enemy"])
    lines = sq.settle(w, t, {"outcome": "won", "time": 8.0, "graze": 9})
    eff = nat_mod.NATURES["spar"]["win"]
    assert lines and "【切磋】" not in lines[0]
    assert any("结算（切磋）" in ln for ln in lines), lines
    assert int(me.get("coins") or 0) == coins0 + eff["coins"]
    assert _aff(w, t["enemy"]) == rel0 + eff["rel"]
    assert w.d["battles"][-1]["outcome"] == "won"
    assert w.d["battles"][-1]["nature"] == "spar"


def test_settle_spar_lost_is_light():
    w = _world()
    t = sq.find(w, "夜巡")
    me = w.actor(w.player)
    me["coins"] = 50
    body0 = int(me.get("body", 10) or 10)
    rel0 = _aff(w, t["enemy"])
    lines = sq.settle(w, t, {"outcome": "lost", "time": 5.0, "graze": 0})
    assert any("结算（切磋）" in ln for ln in lines)
    assert me["coins"] == 50                                # 切磋输了不扣钱
    assert int(me.get("body", 10)) == max(1, body0 - 1)
    assert _aff(w, t["enemy"]) >= rel0                     # 输了也不掉好感


def test_settle_duel_lost_hurts_more():
    w = _world()
    t = dict(sq.find(w, "夜巡"))
    t["nature"] = "duel"
    me = w.actor(w.player)
    me["coins"] = 50
    body0 = int(me.get("body", 10) or 10)
    rel0 = _aff(w, t["enemy"])
    lines = sq.settle(w, t, {"outcome": "lost", "time": 5.0, "graze": 0})
    eff = nat_mod.NATURES["duel"]["lose"]
    assert any("结算（决斗）" in ln for ln in lines)
    assert me["coins"] == 50 - eff["coins"]
    assert int(me.get("body", 10)) == max(1, body0 - eff["body"])
    assert _aff(w, t["enemy"]) == rel0 + eff["rel"]


def test_settle_timeout_is_gentler_than_loss():
    w = _world()
    t = dict(sq.find(w, "夜巡"))
    t["nature"] = "exterminate"
    me = w.actor(w.player)
    me["coins"] = 100
    body0 = int(me.get("body", 10) or 10)
    rel0 = _aff(w, t["enemy"])
    lines = sq.settle(w, t, {"outcome": "timeout", "time": 60.0, "graze": 3})
    eff = nat_mod.NATURES["exterminate"]["timeout"]
    assert any("未分胜负" in ln for ln in lines)
    assert me["coins"] == 100
    assert int(me.get("body", 10)) == max(1, body0 - eff["body"])
    assert _aff(w, t["enemy"]) == rel0 + eff["rel"]


def test_settle_closed_changes_nothing():
    w = _world()
    t = sq.find(w, "夜巡")
    before = copy.deepcopy(w.d)
    lines = sq.settle(w, t, {"outcome": "closed"})
    assert lines and "没有损失" in lines[-1]
    assert w.d == before


def test_encounter_respects_cooldown():
    w = _world()
    w.d["last_encounter"] = w.minutes
    assert sq.encounter(w, chance=1.0, cooldown=90) is None
