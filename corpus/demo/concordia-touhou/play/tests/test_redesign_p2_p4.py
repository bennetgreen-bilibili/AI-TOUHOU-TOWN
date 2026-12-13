# -*- coding: utf-8 -*-
"""play/tests/test_redesign_p2_p4.py — P2~P4 重设计专项测试（天气月相/连锁态势/特质/非战斗支线/前端指令）"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as W  # noqa: E402
import app_session  # noqa: E402
from core import situations as situations_mod  # noqa: E402
from core import traits as traits_mod  # noqa: E402
from sidequest import model as sidequest  # noqa: E402


def test_weather_and_moon_deterministic():
    """天气与月相确定性推演，满月落在每季 14~16 日，高异变度可触发异象绯雾。"""
    w1 = W.World(seed=17)
    w2 = W.World(seed=17)
    assert w1.weather() == w2.weather()
    # 第 15 天（dom=15）为满月且提供夜间灵力加成
    cal15 = w1.calendar(14 * 1440 + 60)
    assert cal15["dom"] == 15 and cal15["moon"] == "满月" and cal15["moon_spirit_bonus"] == 2
    # 手动天气覆盖可生效
    w1.d["clock"]["weather_override"] = "rain"
    assert w1.weather()["code"] == "rain" and w1.weather()["label"] == "雨"


def test_situation_lifecycle_and_auto_resolution():
    """态势可从萌芽自动演化到发酵/高潮并在无人干预时由 NPC 自动收尾。"""
    w = W.World(seed=21)
    s = situations_mod.spawn_situation(w, "shrine_incense_drought", at=0)
    assert s is not None and s["stage"] == "rumbling"
    # 推进进度触发发酵与高潮
    situations_mod.boost_situation(w, "博丽神社", delta=30, at=360)
    assert situations_mod.find_situation(w, "shrine_incense_drought")["stage"] == "escalating"
    situations_mod.boost_situation(w, "博丽神社", delta=35, at=720)
    assert situations_mod.find_situation(w, "shrine_incense_drought")["stage"] == "climax"
    # 推满 100 自动收尾进 history
    situations_mod.boost_situation(w, "博丽神社", delta=40, at=1080)
    assert situations_mod.find_situation(w, "shrine_incense_drought") is None
    hist = (w.d.get("situations") or {}).get("history") or []
    assert hist and hist[-1]["id"] == "shrine_incense_drought" and hist[-1]["resolved_by"] == "auto"


def test_situation_player_resolution_and_trait_unlock():
    """玩家介入化解态势获得奖励并自动沉淀【风波调停人】名号。"""
    w = W.World(seed=22)
    w.set_player("博丽灵梦")
    w.actor("博丽灵梦")["coins"] = 1000
    situations_mod.spawn_situation(w, "village_market_theft", at=0)
    prosp_before = w.region_state("人间之里")["prosperity"]
    ok, msg = situations_mod.resolve_situation(w, "village_market_theft", method="economy")
    assert ok and "失窃" in msg
    assert w.region_state("人间之里")["prosperity"] > prosp_before
    labels = traits_mod.trait_labels(w)
    assert "风波调停人" in labels, labels


def test_sidequest_non_combat_peaceful_resolution():
    """支线支持非战斗和平化解（信赖劝说/茶点赔礼/熟人说和），并同步给奖励与推进。"""
    w = W.World(seed=23)
    w.set_player("博丽灵梦")
    tpl = sidequest.find(w, "夜巡")
    assert tpl is not None
    r = sidequest.resolve(tpl, w)
    enemy = r["enemy"]
    # 提升信赖以解锁 persuade
    w._rel_update("博丽灵梦", enemy, affinity_delta=20, trust_delta=15)
    opts = {o["method"]: o for o in sidequest.non_combat_options(w, r)}
    assert opts["persuade"]["available"] is True
    ok, lines = sidequest.resolve_peacefully(w, tpl, method="persuade")
    assert ok and any("和平结算" in ln for ln in lines)
    assert int(w.d.get("peace_resolutions") or 0) >= 1
    assert "风波调停人" in traits_mod.trait_labels(w)


def test_app_session_p4_view_and_commands():
    """无头会话暴露天气/态势/特质/商铺，并支持 /shop、/situation、/peace 指令。"""
    sess = app_session.GameSession(seed=24)
    w = sess.world
    w.set_player("博丽灵梦")
    w.actor("博丽灵梦")["coins"] = 80
    situations_mod.spawn_situation(w, "shrine_incense_drought", at=0)

    v = sess.view()
    assert "weather" in v and "situations" in v
    assert "traits" in v["player"] and "shop" in v["location"]
    assert len(v["situations"]) >= 1

    r_shop = sess.step("/shop")
    assert r_shop["ok"] and r_shop["kind"] == "shop"
    r_buy = sess.step("/shop 神社粗茶饼")
    assert r_buy["ok"] and r_buy["kind"] == "shop_buy"

    r_sit = sess.step("/situation")
    assert r_sit["ok"] and any("博丽神社香火冷清" in m for m in r_sit["messages"])
    r_res = sess.step("/situation 博丽神社香火冷清 help")
    assert r_res["ok"] and r_res["kind"] == "situation_resolve"

    # describe_state 包含天气月相与玩家名号
    st = w.describe_state()
    assert "｜" in st and "你的名号：" in st
