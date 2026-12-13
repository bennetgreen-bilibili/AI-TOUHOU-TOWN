# -*- coding: utf-8 -*-
"""play/tests/test_redesign_p1.py — P1 重设计（统一效果总线/多维关系/区域态势/经济送礼/v2 迁移）"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as W  # noqa: E402
from core import effects as effects_mod  # noqa: E402
from core import economy as economy_mod  # noqa: E402
from sidequest import nature as nature_mod  # noqa: E402


def _tmp(name):
    d = os.path.join(HERE, "_tmp", "p1")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def test_unified_relation_no_split():
    """修复旧版双向分裂：通过 op=aff 改关系后，双向读取与战斗上下文完全一致。"""
    w = W.World(seed=11)
    w.set_player("博丽灵梦")
    before = w._rel("博丽灵梦", "十六夜咲夜")
    err = w.apply({"op": "aff", "actor": "十六夜咲夜", "delta": 8})
    assert err is None
    after_ab = w._rel("博丽灵梦", "十六夜咲夜")
    after_ba = w._rel("十六夜咲夜", "博丽灵梦")
    assert after_ab == after_ba == before + 8
    # 推到 >= 40 时，nature.context 能立刻读到并触发“手下留情”
    w._rel_update("博丽灵梦", "十六夜咲夜", affinity_delta=50)
    _, _, _, notes = nature_mod.context(w, {"enemy": "十六夜咲夜"})
    assert any("手下留情" in n for n in notes), notes


def test_multidim_relation_and_tags():
    """亲密、信赖独立变动，且动态关系标签支持挂载、读取与过期清理。"""
    w = W.World(seed=12)
    w.set_player("博丽灵梦")
    t0 = w.trust("博丽灵梦", "上白泽慧音")
    assert w.apply({"op": "trust", "actor": "上白泽慧音", "delta": 7}) is None
    assert w.trust("博丽灵梦", "上白泽慧音") == t0 + 7
    assert w.apply({"op": "rel_tag", "actor": "上白泽慧音", "tag": "favor", "days": 2}) is None
    tags = w.rel_tags("博丽灵梦", "上白泽慧音")
    assert any(t["id"] == "favor" and t["label"] == "欠你人情" for t in tags)
    # 超过 2 天后自动过期
    w.d["clock"]["minutes"] += 3 * 1440
    tags_after = w.rel_tags("博丽灵梦", "上白泽慧音")
    assert not any(t["id"] == "favor" for t in tags_after)


def test_gm_step_clamping():
    """AI 区间微调保留自由度，但 from_gm=True 时超出步长上限会被自动限幅。"""
    w = W.World(seed=13)
    w.set_player("博丽灵梦")
    before_aff = w._rel("博丽灵梦", "雾雨魔理沙")
    assert w.apply({"op": "aff", "actor": "雾雨魔理沙", "delta": 80}, from_gm=True) is None
    after_aff = w._rel("博丽灵梦", "雾雨魔理沙")
    assert after_aff - before_aff <= 10, (before_aff, after_aff)

    me = w.actor("博丽灵梦")
    me["mood"] = 0
    assert w.apply({"op": "mood", "delta": -90}, from_gm=True) is None
    assert me["mood"] == -15


def test_social_and_faction_ripples():
    """对红魔馆核心角色显著提升关系，会自动联动红魔馆派系声望及其挚友。"""
    w = W.World(seed=14)
    w.set_player("博丽灵梦")
    fac_before = w.faction_standing("红魔馆")
    # 确保蕾米莉亚与咲夜是挚友
    w._rel_update("蕾米莉亚·斯卡蕾特", "十六夜咲夜", affinity_delta=40)
    sakuya_before = w._rel("博丽灵梦", "十六夜咲夜")
    res = effects_mod.apply_effect(w, {
        "kind": "rel", "actor": "博丽灵梦", "target": "蕾米莉亚·斯卡蕾特",
        "affinity": 8, "trust": 4,
    }, source="test")
    assert res["ok"]
    assert w.faction_standing("红魔馆") > fac_before
    assert w._rel("博丽灵梦", "十六夜咲夜") > sakuya_before
    assert len(res["ripples"]) >= 2


def test_region_state_producers_and_consumers():
    """区域四维态势与旧 flags 双向同步，且真实影响灵力回复、商铺折扣与氛围钩子。"""
    w = W.World(seed=15)
    w.set_player("博丽灵梦")
    # 旧 flag 写入自动同步到博丽神社.prosperity
    assert w.apply({"op": "flag", "name": "神社香火", "delta": 55}) is None
    assert w.region_state("博丽神社")["prosperity"] >= 70
    assert effects_mod.region_spirit_bonus(w, "博丽神社") >= 2
    hints = effects_mod.region_atmosphere_hints(w, "博丽神社")
    assert any("香火/人气正旺" in h for h in hints), hints

    # 派系声望提高带来商铺折扣
    base_price = economy_mod.find_shop_item(w, "三色团子", place="人类村落")["final_price"]
    assert w.apply({"op": "faction", "faction": "人间之里", "delta": 35}) is None
    disc_price = economy_mod.find_shop_item(w, "三色团子", place="人类村落")["final_price"]
    assert disc_price < base_price, (base_price, disc_price)


def test_light_cozy_stats_and_economy_gift_loop():
    """轻量氛围向：饿到 0 不再扣体力；买招牌甜点挂 Buff；送投其所好礼物额外加亲密与信赖。"""
    w = W.World(seed=16)
    w.set_player("博丽灵梦")
    me = w.actor("博丽灵梦")
    me["place"] = "人类村落"
    me["satiety"] = 0
    me["body"] = 80
    # 推进 1 小时白天：仅扣 2 点基础体力，不再因饿额外扣体力
    w.d["clock"]["minutes"] = 600
    w._hour_tick(600)
    assert me["body"] == 78, me["body"]

    # 购买招牌三色团子：扣钱、加饱食、挂风味 Buff、提升人间之里繁盛
    me["coins"] = 500
    prosp_before = w.region_state("人间之里")["prosperity"]
    assert w.apply({"op": "buy", "item": "三色团子"}) is None
    assert me["coins"] < 500
    assert any(b["id"] == "sweet_aftertaste" for b in effects_mod.active_buffs(me, w.minutes))
    assert w.region_state("人间之里")["prosperity"] == prosp_before + 1

    # 送白玉楼樱饼给西行寺幽幽子：命中喜好，触发额外亲密与信赖
    aff_0 = w._rel("博丽灵梦", "西行寺幽幽子")
    tr_0 = w.trust("博丽灵梦", "西行寺幽幽子")
    assert w.apply({"op": "give", "to": "西行寺幽幽子", "label": "白玉楼樱饼", "kind": "food"}) is None
    assert w._rel("博丽灵梦", "西行寺幽幽子") >= aff_0 + 6
    assert w.trust("博丽灵梦", "西行寺幽幽子") >= tr_0 + 3


def test_v1_to_v2_save_migration():
    """旧版 v1 存档可无损迁移至 v2（合并关系、迁移不睦标签、同步区域态势）。"""
    w = W.World(seed=17)
    d = json.loads(json.dumps(w.d))
    # 模拟纯 v1 存档：删掉 v2 字段，写入 v1 的 aff / feuds / flags
    d.pop("relations", None)
    d.pop("regions", None)
    d.pop("factions", None)
    d["flags"]["神社香火"] = 66
    d["actors"]["雾雨魔理沙"]["aff"]["博丽灵梦"] = 42
    d["feuds"]["博丽灵梦|琪露诺"] = {"until": 99999, "reason": "冰块之争", "a": "博丽灵梦", "b": "琪露诺"}
    path = _tmp("v1_legacy.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"schema_version": 1, "world": d}, f, ensure_ascii=False)

    w2 = W.World.load(path)
    assert W.World.SAVE_SCHEMA >= 2
    assert w2.region_state("博丽神社")["prosperity"] == 66
    assert any(t["id"] == "feud" for t in w2.rel_tags("博丽灵梦", "琪露诺"))
    assert w2._rel("博丽灵梦", "雾雨魔理沙") >= 30
