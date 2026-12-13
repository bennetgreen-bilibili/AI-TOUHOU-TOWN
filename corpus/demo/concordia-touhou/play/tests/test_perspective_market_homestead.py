# -*- coding: utf-8 -*-
"""事件视角/防OOC、动态物价防刷、田园农果渔矿与餐厅/产业深化综合测试。"""

import os
import sys

PLAY_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY_DIR not in sys.path:
    sys.path.insert(0, PLAY_DIR)

import world as world_mod  # noqa: E402
from app_session import GameSession  # noqa: E402
from core import economy as economy_mod  # noqa: E402
from core import encounters as encounters_mod  # noqa: E402
from core import groups as groups_mod  # noqa: E402
from core import homestead as homestead_mod  # noqa: E402
from core import situations as situations_mod  # noqa: E402
from core import ventures as ventures_mod  # noqa: E402
from sidequest import model as sidequest  # noqa: E402


def test_event_perspectives_and_no_self_ooc():
    """验证 L2 态势、L3 奇遇、L4 支线在扮演关键角色时不出现自指与主客倒置。"""
    w = world_mod.World(seed=17)

    # 1. L2 态势：扮演博丽灵梦处理神社香火冷清 -> 第一人称当事人视角，不给自己加好感
    w.set_player("博丽灵梦")
    situations_mod.spawn_situation(w, "shrine_incense_drought")
    detail = "\n".join(situations_mod.detail_lines(w))
    assert "当事人视角" in detail
    assert "灵梦对着空荡荡" not in detail
    ok_s, msg_s = situations_mod.resolve_situation(w, "博丽神社", method="help")
    assert ok_s and "灵梦嘴上不说" not in msg_s

    # 2. L2 态势：扮演琪露诺处理雾之湖冰雕闹剧 -> 发起者视角
    w.set_player("琪露诺")
    w.actor("琪露诺")["place"] = "雾之湖"
    situations_mod.spawn_situation(w, "lake_fairy_prank")
    detail_c = "\n".join(situations_mod.detail_lines(w))
    assert "发起者视角" in detail_c
    assert "陪琪露诺比划" not in detail_c

    # 3. L3 奇遇：扮演灵梦不能命中给灵梦加好感的 hakurei_donation_box；扮演琪露诺不能命中 lake_ice_prank
    w.set_player("博丽灵梦")
    enc_box = next(e for e in encounters_mod.ENCOUNTER_BANK if e.get("id") == "hakurei_donation_box")
    assert not encounters_mod._matches_encounter(w, enc_box, "博丽神社", "shrine", 14, "spring", "clear", [])
    w.set_player("琪露诺")
    enc_ice = next(e for e in encounters_mod.ENCOUNTER_BANK if e.get("id") == "lake_ice_prank")
    assert not encounters_mod._matches_encounter(w, enc_ice, "雾之湖", "lake", 14, "spring", "clear", [])

    # 4. L4 支线：扮演圣白莲打 faith_dispute#8 不应说“你在命莲寺闹出动静”
    w.set_player("圣白莲")
    q_fd = sidequest.find(w, "faith_dispute")
    w.d.setdefault("quest_progress", {})["faith_dispute"] = 7
    r_fd = sidequest.resolve(q_fd, w)
    assert r_fd["role"] == "enemy"
    assert "闹出动静" not in (r_fd.get("reason") or "")

    # 扮演咲夜打 scarlet_shadow#10（同势力内部事务）不应说“大小姐找上门砸你的地盘”
    w.set_player("十六夜咲夜")
    q_sc = sidequest.find(w, "scarlet_shadow")
    w.d.setdefault("quest_progress", {})["scarlet_shadow"] = 9
    r_sc = sidequest.resolve(q_sc, w)
    assert r_sc["stance"] == "internal_drama"
    assert "已经找上门来" not in (r_sc.get("reason") or "")


def test_market_rebalance_limits_and_events():
    """验证跨区价差拉平、禁止无限进货/抛售、节日与随机行情影响物价及零工防 OOC。"""
    s = GameSession(seed=17)
    w = s.world
    me = w.actor(w.player)
    me["coins"] = 50000
    me["place"] = "人类村落"

    # 打包进货每日限 10 件
    economy_mod.ensure_market(w)
    w.d["market"]["stock"]["人间之里"]["dango"] = 20
    for _ in range(economy_mod.MAX_DAILY_PACK_BUY):
        ok, _, _ = economy_mod.buy_item(w, "三色团子", consume_now=False, place="人类村落")
        assert ok
    ok_over, msg_over, _ = economy_mod.buy_item(w, "三色团子", consume_now=False, place="人类村落")
    assert not ok_over and "打包进货" in msg_over

    # 跨区出售同品限 4 件且价差温和（非 1.4x~1.55x 暴利）
    me["place"] = "红魔馆"
    w.d["market"]["event_override"] = "calm"
    q1 = None
    for idx in range(economy_mod.MAX_DAILY_SAME_SELL):
        ok_s, _, qs = economy_mod.sell_item(w, "三色团子", place="红魔馆")
        assert ok_s
        if idx == 0:
            q1 = qs
    ok_extra, msg_extra, _ = economy_mod.sell_item(w, "三色团子", place="红魔馆")
    assert not ok_extra
    assert "暂时收不下" in msg_extra
    assert q1["price"] <= int(round(q1["base_price"] * 1.28))

    # 随机行情事件能拉高对应标签售价
    w.d["market"]["event_override"] = "tea_delay"
    bull = "\n".join(economy_mod.market_bulletin(w))
    assert "红茶船队晚点" in bull
    tea_item = {"label": "雾峰嫩茶", "kind": "crop", "state": {"tags": ["茶", "红茶"], "base_price": 460, "origin_region": "自产"}}
    q_tea_high = economy_mod.sell_quote(w, tea_item, place="红魔馆")
    w.d["market"]["event_override"] = "calm"
    q_tea_calm = economy_mod.sell_quote(w, tea_item, place="红魔馆")
    assert q_tea_high["price"] > q_tea_calm["price"]

    # 蕾米莉亚在红魔馆接零工不会出现“擦银器”
    w.set_player("蕾米莉亚·斯卡蕾特")
    jobs = economy_mod.list_odd_jobs(w, place="红魔馆")
    assert all("擦拭银器" not in j["label"] for j in jobs)


def test_homestead_and_restaurant_supply_chain():
    """验证农田/果园/鱼塘/矿产完整链路，以及米斯蒂娅夜雀屋台备料+招牌菜迎客。"""
    s = GameSession(seed=29)
    w = s.world
    w.set_player("米斯蒂娅·萝蕾拉")
    me = w.actor("米斯蒂娅·萝蕾拉")
    me["coins"] = 20000
    me["place"] = "人类村落"

    # 1. 初始无赠送农田：直接播种会被拦下，必须先开垦
    assert not s.step("/farm plant 稻米")["ok"]
    assert s.step("/farm build farm")["ok"]
    assert s.step("/farm plant 稻米")["ok"]
    assert s.step("/farm water")["ok"]
    assert s.step("/farm build orchard")["ok"]
    assert s.step("/farm orchard 樱果")["ok"]
    assert s.step("/farm build pond")["ok"]
    assert s.step("/farm pond 八目鳗")["ok"]
    assert s.step("/farm feed")["ok"]
    assert s.step("/farm build mine")["ok"]
    assert s.step("/farm mine")["ok"]

    # 2. 推进 3 天让全部成熟并一键收获
    for _ in range(9):
        w.advance(480)
    r_harv = s.step("/farm harvest")
    assert r_harv["ok"]
    bag_labels = [it["label"] for it in me.get("items") or []]
    assert any("八目鳗" in lb for lb in bag_labels)
    assert any("稻米" in lb for lb in bag_labels)

    # 3. 米斯蒂娅启用夜雀屋台，自制招牌商品 + 备料 + 设菜单与策略 + 亲自掌勺迎客
    assert s.step("/biz native")["ok"]
    r_craft = s.step("/biz craft")
    assert r_craft["ok"] and "招牌炭烤八目鳗" in r_craft["messages"][0]
    assert s.step("/biz stock 八目鳗")["ok"]
    assert s.step("/biz menu 炭烤八目鳗")["ok"]
    assert s.step("/biz strategy budget")["ok"]
    r_tend = s.step("/biz tend")
    assert r_tend["ok"]
    assert "炭烤八目鳗" in r_tend["messages"][0]
    assert "大鲶鱼" not in r_tend["messages"][0]


def test_group_leader_treasury_upgrade_and_duty_staff():
    """验证团体领袖可用公库升级产业、支取零用，且职务分派自家成员免双重发薪。"""
    s = GameSession(seed=31)
    w = s.world
    w.set_player("蕾米莉亚·斯卡蕾特")
    me = w.actor("蕾米莉亚·斯卡蕾特")
    c0 = me["coins"]
    t0 = groups_mod.group_of_actor(w, "蕾米莉亚·斯卡蕾特")[1]["treasury"]

    assert s.step("/biz native")["ok"]
    r_hire = s.step("/biz hire 十六夜咲夜")
    assert r_hire["ok"] and "不重复扣店面日薪" in r_hire["messages"][0]
    v = ventures_mod.find_venture(w)
    assert v["staff"][0]["wage"] == 0

    # 升级优先从红魔馆公库扣 15,000 文，不扣蕾米莉亚个人钱包
    r_up = s.step("/biz upgrade")
    assert r_up["ok"] and "从公库拨款" in r_up["messages"][0]
    assert me["coins"] == c0
    assert groups_mod.group_of_actor(w, "蕾米莉亚·斯卡蕾特")[1]["treasury"] == t0 - 15000

    # 领袖支取零用
    r_draw = s.step("/group draw 2000")
    assert r_draw["ok"]
    assert me["coins"] == c0 + 2000

    # 领袖指令手下制作商品、外出采集、代为主持今日营业
    r_o1 = s.step("/group order 十六夜咲夜 craft")
    assert r_o1["ok"] and "红魔馆特选红茶礼盒" in r_o1["messages"][0]
    r_o2 = s.step("/group order 红美铃 gather")
    assert r_o2["ok"] and "外出采办归来" in r_o2["messages"][0]
    r_o3 = s.step("/group order 帕秋莉 tend")
    assert r_o3["ok"] and "坐镇迎客" in r_o3["messages"][0]
    # 同名手下当日不能重复压榨
    assert not s.step("/group order 十六夜咲夜 gather")["ok"]


def test_third_party_side_selection_and_relation_effects():
    """验证第三者关系感知提醒、选边站队（--side enemy）、委托人默认回报与中立调停双赢。"""
    s = GameSession(seed=37)
    w = s.world
    # 扮演雾雨魔理沙（第三者）碰到红魔馆支线 scarlet_shadow#1（giver=十六夜咲夜, enemy=红美铃）
    w.set_player("雾雨魔理沙")
    tpl = sidequest.find(w, "scarlet_shadow")
    assert tpl is not None
    sidequest.activate_quest(w, tpl, announce=False)
    w.actor("雾雨魔理沙")["place"] = "红魔馆"

    # 1. 与 enemy(红美铃) 亲密极高、与 giver(十六夜咲夜) 关系一般 -> 触发关系提醒
    w._rel_update("雾雨魔理沙", "红美铃", affinity_delta=45, trust_delta=15, ripple=False)
    r_default = sidequest.resolve(tpl, w)
    assert r_default["role"] == "third"
    assert "关系提醒" in r_default.get("relation_hint", "")
    assert "--side enemy" in r_default.get("relation_hint", "")

    # 2. 切换站队声援红美铃：对手变为十六夜咲夜，委托方变为红美铃
    r_side = s.step("/side scarlet_shadow enemy")
    assert r_side["ok"]
    r_flipped = sidequest.resolve(tpl, w)
    assert r_flipped["role"] == "third_side_enemy"
    assert r_flipped["enemy"] == "十六夜咲夜"
    assert r_flipped["giver"] == "红美铃"

    # 3. 切回默认站队并中立和平调停：双方同时涨亲密/信赖
    assert s.step("/side scarlet_shadow giver")["ok"]
    w._rel_update("雾雨魔理沙", "十六夜咲夜", affinity_delta=35, trust_delta=15, ripple=False)
    g_before = w._rel("雾雨魔理沙", "十六夜咲夜")
    e_before = w._rel("雾雨魔理沙", "红美铃")
    r_peace = s.step("/peace scarlet_shadow persuade")
    assert r_peace["ok"]
    assert w._rel("雾雨魔理沙", "十六夜咲夜") > g_before
    assert w._rel("雾雨魔理沙", "红美铃") > e_before
    assert any("双方皆添信赖" in m for m in r_peace["messages"])

    # 4. 守护/讨伐类默认给委托人加好感与人情，若帮外人打挚友会触发失望提示
    q_box = sidequest.find(w, "赛钱箱保卫战")
    assert q_box is not None
    w.set_player("琪露诺")
    w.actor("琪露诺")["place"] = "博丽神社"
    sidequest.activate_quest(w, q_box, announce=False)
    r_box = sidequest.resolve(q_box, w)
    w._rel_update("琪露诺", r_box["enemy"], affinity_delta=40, trust_delta=10, ripple=False)
    giver_before = w._rel("琪露诺", r_box["giver"])
    lines = sidequest.settle(w, q_box, {"outcome": "won", "time": 8.0, "graze": 2})
    assert w._rel("琪露诺", r_box["giver"]) > giver_before
    assert any("心里有些不是滋味" in ln for ln in lines)

