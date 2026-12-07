# -*- coding: utf-8 -*-
"""弹幕引擎与支线的机械测试。"""

import copy
import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as world_mod
from combat import engine
from sidequest import model as sq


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


def test_templates_validate_against_world():
    assert sq.validate(_world()) == []


def test_build_spec_matches_template():
    w = _world()
    t = sq.find(w, "夜巡")
    s = sq.build_spec(t, w)
    assert s["enemy"] == t["enemy"]
    assert s["enemy_hp"] == float(t["enemy_hp"])
    assert len(s["phases"]) == len(t["phases"])
    assert s["seed"] == w.seed


def test_settle_win_writes_coins_rel_fact():
    w = _world()
    t = sq.find(w, "夜巡")
    me = w.actor(w.player)
    coins0 = int(me.get("coins") or 0)
    lines = sq.settle(w, t, {"outcome": "won", "time": 8.0, "graze": 9})
    assert lines and "报酬" in lines[-1]
    assert int(me.get("coins") or 0) == coins0 + int(t["reward"]["coins"])
    assert w.d["battles"][-1]["outcome"] == "won"


def test_settle_lost_is_light_penalty():
    w = _world()
    t = sq.find(w, "夜巡")
    me = w.actor(w.player)
    me["coins"] = 50
    body0 = int(me.get("body", 10) or 10)
    lines = sq.settle(w, t, {"outcome": "lost", "time": 5.0, "graze": 0})
    assert lines and "损失" in lines[-1]
    assert me["coins"] == 50 - int(t["penalty"]["coins"])
    assert int(me.get("body", 10)) == max(1, body0 - 1)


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
