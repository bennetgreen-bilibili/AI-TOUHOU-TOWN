# -*- coding: utf-8 -*-
"""手机移植三项基础测试：GameSession 无头会话、弹幕相对拖拽输入、素材清单完整性。"""

import json
import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import app_session
from combat import engine


def test_game_session_view_is_json_serializable():
    """GameSession.view() 必须可直接 JSON 序列化下发给手机/Web 前端。"""
    s = app_session.GameSession(seed=17)
    v = s.view()
    blob = json.dumps(v, ensure_ascii=False)
    assert "博丽灵梦" in blob and "博丽神社" in blob
    assert v["clock"]["season"] == "春"
    assert isinstance(v["choices"], list) and len(v["choices"]) > 0


def test_game_session_step_and_battle_roundtrip():
    """无头会话可完整走通：查历法 -> 查支线 -> 开战拿到 spec -> 传回结果结算并推进时间。"""
    s = app_session.GameSession(seed=17)
    r_cal = s.step("/cal")
    assert r_cal["ok"] and r_cal["kind"] == "calendar"

    r_q = s.step("/quest")
    assert r_q["ok"] and r_q["kind"] == "quest_list"

    # 开局在博丽神社先激活本地支线，再开战
    from sidequest import model as sq
    sq.activate_quest(s.world, sq.find(s.world, "赛钱箱保卫战"), cause="测试触发", announce=False)
    r_start = s.step("/battle 赛钱箱保卫战")
    assert r_start["ok"] and r_start["kind"] == "battle_start"
    assert r_start["battle_spec"] is not None
    assert r_start["view"]["pending_battle"] is not None

    m0 = s.world.minutes
    r_fin = s.finish_battle({"outcome": "won", "time": 7.5, "graze": 4})
    assert r_fin["ok"] and r_fin["kind"] == "battle_settled"
    assert s.world.minutes == m0 + 12
    assert r_fin["view"]["pending_battle"] is None


def test_battle_pointer_relative_drag_and_focus_sensitivity():
    """弹幕引擎支持触屏/鼠标相对拖拽 dx/dy，低速聚焦时灵敏度降低，且受边界限幅。"""
    spec = {
        "seed": 17, "enemy": "雾雨魔理沙", "enemy_hp": 100, "bombs": 2,
        "phases": [{"kind": "ring", "duration": 5, "interval": 0.5, "n": 6, "speed": 100}],
    }
    b1 = engine.Battle(spec, seed=17)
    x0, y0 = b1.player["x"], b1.player["y"]
    b1.update(1.0 / 60.0, {"dx": 20.0, "dy": -10.0, "focus": False})
    assert round(b1.player["x"] - x0, 2) == 20.0
    assert round(b1.player["y"] - y0, 2) == -10.0

    # 低速聚焦时相对位移按 0.55 倍微调
    b2 = engine.Battle(spec, seed=17)
    b2.update(1.0 / 60.0, {"dx": 20.0, "dy": -10.0, "focus": True})
    assert round(b2.player["x"] - x0, 2) == 11.0
    assert round(b2.player["y"] - y0, 2) == -5.5

    # 单帧超大位移限幅 <= 28px 防穿墙
    b3 = engine.Battle(spec, seed=17)
    b3.update(1.0 / 60.0, {"dx": 200.0, "dy": 0.0})
    assert b3.player["x"] - x0 <= 28.01


def test_asset_manifest_files_exist():
    """combat/assets/manifest.json 中声明的所有 PNG 素材都必须真实存在。"""
    adir = os.path.join(PLAY, "combat", "assets")
    mpath = os.path.join(adir, "manifest.json")
    assert os.path.exists(mpath)
    with open(mpath, "r", encoding="utf-8") as f:
        mf = json.load(f)
    assert mf["logical_canvas"] == [480, 640]
    for group in ("backgrounds", "effects", "bullets", "sprites"):
        for _, fname in mf[group].items():
            assert os.path.exists(os.path.join(adir, fname)), fname
