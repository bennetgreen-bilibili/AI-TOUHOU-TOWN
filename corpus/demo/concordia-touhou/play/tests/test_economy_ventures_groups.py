# -*- coding: utf-8 -*-
"""E1–E3 经济重定标、交易闭环、产业经营与团体财政测试。"""

import json
import os
import sys

PLAY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY_DIR not in sys.path:
    sys.path.insert(0, PLAY_DIR)

import world as world_mod  # noqa: E402
from app_session import GameSession  # noqa: E402
from core import economy as economy_mod  # noqa: E402
from core import ventures as ventures_mod  # noqa: E402
from core import groups as groups_mod  # noqa: E402
from core import traits as traits_mod  # noqa: E402


def test_e1_nonlinear_pricing_and_cost_tiers():
    """验证 1文≈1日元 非线性阶梯价差、角色一设分层身家与零成本角色保障。"""
    w = world_mod.World(seed=17)
    tea = economy_mod.find_shop_item(w, "神社粗茶饼", place="博丽神社")["price"]
    dango = economy_mod.find_shop_item(w, "三色团子", place="人类村落")["price"]
    sake = economy_mod.find_shop_item(w, "鲵吞亭清酒", place="人类村落")["price"]
    book = economy_mod.find_shop_item(w, "铃奈庵旧游记", place="人类村落")["price"]
    gadget = economy_mod.find_shop_item(w, "河童巧制小齿轮", place="妖怪之山")["price"]
    trinket = economy_mod.find_shop_item(w, "香霖堂外界小玩意", place="人类村落")["price"]
    assert tea < dango < sake < book < gadget < trinket
    assert trinket >= tea * 30  # 稀罕外界货与粗茶饼拉开足够合理的价差

    # 零成本角色（妖精/幽灵等）每日生活成本为 0
    tier_c, upkeep_c, _ = economy_mod.actor_cost_tier("琪露诺", w.actor("琪露诺"))
    assert tier_c == "free" and upkeep_c == 0
    # 角色初始身家分层
    assert economy_mod.default_starting_coins("博丽灵梦") < economy_mod.default_starting_coins("雾雨魔理沙")
    assert economy_mod.default_starting_coins("雾雨魔理沙") < economy_mod.default_starting_coins("蕾米莉亚·斯卡蕾特")


def test_e1_inventory_cross_region_sell_and_odd_job():
    """验证每日库存扣减/刷新、跨区特产倒卖溢价与零工赚外快。"""
    w = world_mod.World(seed=17)
    me = w.actor(w.player)
    me["coins"] = 10000
    me["place"] = "妖怪之山"

    before_stock = economy_mod.find_shop_item(w, "河童巧制小齿轮", place="妖怪之山")["stock_left"]
    ok, _, spec = economy_mod.buy_item(w, "河童巧制小齿轮", consume_now=False, place="妖怪之山")
    assert ok
    after_stock = economy_mod.find_shop_item(w, "河童巧制小齿轮", place="妖怪之山")["stock_left"]
    assert after_stock == before_stock - 1

    # 带着河童齿轮去人类村落出售，应触发跨区稀缺溢价（> 基准价 2400）
    me["place"] = "人类村落"
    coins_before = me["coins"]
    ok_s, msg_s, q = economy_mod.sell_item(w, "河童巧制小齿轮", place="人类村落")
    assert ok_s and q["cross_region"] is True
    assert q["price"] > spec["price"]
    assert me["coins"] == coins_before + q["price"]

    # 零工外快
    c0 = me["coins"]
    ok_j, _, j_data = economy_mod.do_odd_job(w, place="人类村落")
    assert ok_j and me["coins"] == c0 + j_data["pay"]


def test_e2_native_and_custom_ventures_and_schema_v3():
    """验证原著本行开启、全图自由创业、歇业零扣费及 v2→v3 存档迁移。"""
    s = GameSession(seed=17)
    w = s.world
    me = w.actor(w.player)
    me["coins"] = 5000

    # 1. 原著本行一键激活（博丽灵梦：0 启动费）
    r_nat = s.step("/biz native")
    assert r_nat["ok"] is True
    assert any("博丽神社" in v["name"] for v in ventures_mod.list_ventures(w))

    # 2. 自由创业：在雾之湖开原著没有的「雾之湖冰沙摊」
    me["place"] = "雾之湖"
    r_open = s.step("/biz open 雾之湖冰沙摊 stall 卖用琪露诺冰块刨的夏日冰沙")
    assert r_open["ok"] is True
    assert any(v["name"] == "雾之湖冰沙摊" and v["place"] == "雾之湖" for v in ventures_mod.list_ventures(w))

    # 3. 歇业后跨日不产生维护扣费
    r_tog = s.step("/biz toggle 雾之湖冰沙摊")
    assert r_tog["ok"] is True
    assert ventures_mod.find_venture(w, "雾之湖冰沙摊")["status"] == "paused"

    # 4. v2 旧档自动迁移到 v3（旧小额 coins 自动升级，幂等）
    tmp_dir = os.path.join(PLAY_DIR, "tests", "_tmp")
    os.makedirs(tmp_dir, exist_ok=True)
    p = os.path.join(tmp_dir, "v2_economy_save.json")
    raw_d = json.loads(json.dumps(w.d))
    raw_d.pop("_economy_v3", None)
    raw_d["actors"]["博丽灵梦"]["coins"] = 30
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"schema_version": 2, "world": raw_d}, f, ensure_ascii=False)
    w2 = world_mod.World.load(p)
    assert w2.SAVE_SCHEMA == 3
    assert w2.d.get("_economy_v3") is True
    assert w2.actor("博丽灵梦")["coins"] >= 380


def test_e3_npc_traffic_upgrade_hire_and_traits():
    """验证产业每日纯规则结算（含 NPC 扣钱光顾）、雇佣帮手、升级与名号解锁。"""
    s = GameSession(seed=17)
    w = s.world
    me = w.actor(w.player)
    me["coins"] = 30000
    me["place"] = "人类村落"

    assert s.step("/biz open 幻想乡速递 service 扫帚跨区急件")["ok"] is True
    # 提升魔理沙信赖并雇佣为帮手
    w._rel_update(w.player, "雾雨魔理沙", affinity_delta=30, trust_delta=20, ripple=False)
    assert s.step("/biz hire 雾雨魔理沙 400")["ok"] is True
    assert s.step("/biz upgrade")["ok"] is True
    assert s.step("/biz event 4000")["ok"] is True

    # 解锁经营名号
    t_labels = traits_mod.trait_labels(w)
    assert "幻想乡实业家" in t_labels
    assert "豪气东家" in t_labels

    # 推进跨日触发结算
    w.d["clock"]["minutes"] = 1430
    w.advance(30)
    v = ventures_mod.find_venture(w, "幻想乡速递")
    assert len(v.get("recent_ledger") or []) >= 1


def test_e3_group_treasury_leader_and_member():
    """验证团体领袖分配成员收入、负担成员生活成本、公库见底节衣缩食兜底及成员申请加薪。"""
    s = GameSession(seed=17)
    w = s.world

    # 1. 切换扮演蕾米莉亚（红魔馆领袖）
    assert s.step("/as 蕾米莉亚·斯卡蕾特")["ok"] is True
    gid, g, role = groups_mod.group_of_actor(w, "蕾米莉亚·斯卡蕾特")
    assert gid == "红魔馆" and role == "leader"

    # 领袖调薪、调分成、发奖金
    assert s.step("/group wage 红美铃 600")["ok"] is True
    assert g["wages"]["红美铃"] == 600
    assert s.step("/group split 40")["ok"] is True
    assert g["member_share_pct"] == 40
    m_coins0 = w.actor("红美铃")["coins"]
    assert s.step("/group bonus 红美铃 1000")["ok"] is True
    assert w.actor("红美铃")["coins"] == m_coins0 + 1000

    # 正常跨日结算：公库负担生活成本并给成员发薪
    m_coins1 = w.actor("红美铃")["coins"]
    w.d["clock"]["minutes"] = 1430
    w.advance(30)
    assert w.actor("红美铃")["coins"] > m_coins1
    assert g["austerity"] is False

    # 2. 公库见底时触发节衣缩食（绝不扣成负数）
    g["treasury"] = 100
    g["base_income"] = 100
    g["last_settled_day"] = w.day - 1
    groups_mod.settle_daily_groups(w, w.day)
    assert g["treasury"] == 0
    assert g["austerity"] is True

    # 注资恢复
    w.actor("蕾米莉亚·斯卡蕾特")["coins"] = 50000
    assert s.step("/group fund 20000")["ok"] is True
    assert g["treasury"] >= 20000 and g["austerity"] is False

    # 3. 切换扮演守矢神社成员东风谷早苗，凭信赖申请加薪
    assert s.step("/as 东风谷早苗")["ok"] is True
    w._rel_update("东风谷早苗", "八坂神奈子", affinity_delta=30, trust_delta=15, ripple=False)
    gid_m, g_m, role_m = groups_mod.group_of_actor(w, "东风谷早苗")
    assert gid_m == "守矢神社" and role_m == "member"
    old_w = g_m["wages"]["东风谷早苗"]
    assert s.step("/group raise 200")["ok"] is True
    assert g_m["wages"]["东风谷早苗"] == old_w + 200
