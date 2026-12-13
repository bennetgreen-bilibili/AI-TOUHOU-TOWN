# -*- coding: utf-8 -*-
"""东方「符卡规则」文字回合博弈引擎与自由奇招单元测试。"""

import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import app_session
import world as world_mod
from combat import duel as duel_mod
from sidequest import model as sq


def test_duel_counter_mechanics_and_spell_break():
    """擦弹克密弹回灵、结界克狙击反震、符卡克蓄力触发【破符！】。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    spec = sq.build_spec(sq.find(w, "赛钱箱保卫战"), w)
    d = duel_mod.SpellDuel(spec, world=w, seed=17)

    # 1. 密弹压制 -> 擦弹周旋：无伤 + 回灵 + 涨势头
    d.intent = "volley"
    sp0, hp0 = d.p_spirit, d.p_hp
    out1 = d.step("graze")
    assert d.p_hp == hp0
    assert d.p_spirit > sp0
    assert d.momentum >= 1

    # 2. 狙击强攻 -> 灵力结界：无伤反震
    d.intent = "focus"
    hp1 = d.p_hp
    e1 = d.e_hp
    d.step("guard")
    assert d.p_hp == hp1
    assert d.e_hp < e1

    # 3. 蓄灵咏唱 -> 宣言符卡：触发【破符！】打断蓄力并重创
    d.intent = "charge"
    d.p_spirit = 50
    e2 = d.e_hp
    out3 = d.step("spell")
    assert any("破符" in ln for ln in out3["lines"]), out3["lines"]
    assert d.e_hp <= e2 - 40


def test_duel_free_move_and_food_item_consumption():
    """支持自由奇招见招拆招，且可在战斗中服用背包里的吃食回血回灵。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    w.actor("博丽灵梦").setdefault("items", []).append({"label": "永远亭安神丸", "kind": "food", "state": {}})
    spec = sq.build_spec(sq.find(w, "赛钱箱保卫战"), w)
    d = duel_mod.SpellDuel(spec, world=w, seed=17)

    # 自由奇招（规则关键词）
    e0 = d.e_hp
    out_f = d.step("free", free_text="端起桌上的热茶朝对方泼过去")
    assert d.e_hp < e0
    assert any("火热奇招" in ln for ln in out_f["lines"]), out_f["lines"]

    # 服用背包道具回血回灵并从背包消耗
    d.p_hp = 50
    d.p_spirit = 20
    out_i = d.step("item")
    assert any("永远亭安神丸" in ln for ln in out_i["lines"])
    assert d.p_spirit > 20
    bag_labels = [it.get("label") for it in (w.actor("博丽灵梦").get("items") or [])]
    assert "永远亭安神丸" not in bag_labels


def test_session_text_duel_full_flow_until_settlement():
    """GameSession 默认走文字符卡回合博弈，输入 1-4 或自由奇招即可打完并自动结算。"""
    s = app_session.GameSession(seed=17)
    sq.activate_quest(s.world, sq.find(s.world, "赛钱箱保卫战"), cause="测试触发", announce=False)
    r0 = s.step("/battle 赛钱箱保卫战")
    assert r0["ok"] and r0["kind"] == "battle_start"
    assert r0["view"]["active_duel"] is not None

    # 越界纯数字键不误当自由奇招
    r_bad = s.step("9")
    assert (not r_bad["ok"]) and r_bad["kind"] == "duel_invalid"

    settled = False
    for _ in range(12):
        ad = s.view()["active_duel"]
        if not ad:
            break
        intent = ad["telegraph"]["intent"]
        act = "1" if intent == "volley" else ("3" if intent == "focus" else "2")
        res = s.step(act)
        if res["kind"] == "battle_settled":
            settled = True
            break
    assert settled
    assert s.view()["active_duel"] is None


def test_duel_free_move_spam_is_countered():
    """同一类自由奇招连续复读时，第 2 次已有防备，第 3 次触发【招式看破】反吃重伤。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    spec = sq.build_spec(sq.find(w, "赛钱箱保卫战"), w)
    d = duel_mod.SpellDuel(spec, world=w, seed=17)
    d.e_hp = d.e_hp_max = 300
    out1 = d.step("free", free_text="端起热茶泼过去")
    out2 = d.step("free", free_text="再用热茶泼一次")
    out3 = d.step("free", free_text="继续泼热茶")
    assert any("火热奇招" in ln for ln in out1["lines"])
    assert any("已有防备" in ln for ln in out2["lines"])
    assert any("招式看破" in ln for ln in out3["lines"])


def test_duel_free_move_feasibility_and_object_grounding():
    """奇招必须受角色能力与现场物件约束：越界宣称零伤打回，现场真物件可借势破局。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    spec = sq.build_spec(sq.find(w, "赛钱箱保卫战"), w)
    d = duel_mod.SpellDuel(spec, world=w, seed=17)
    d.e_hp = d.e_hp_max = 300

    # 1. 灵梦不会暂停时间，规则拦截为【做不到】且敌伤为 0
    e0 = d.e_hp
    out_bad = d.step("free", free_text="我暂停时间绕到背后偷袭")
    assert d.e_hp == e0
    assert any("做不到" in ln for ln in out_bad["lines"]), out_bad["lines"]

    # 2. 博丽神社境内真有「扫帚」，借用现场物件触发【借势破局】
    out_obj = d.step("free", free_text="抄起手边的扫帚横扫弹幕")
    assert d.e_hp < e0
    assert any("借势破局" in ln for ln in out_obj["lines"]), out_obj["lines"]

    # 3. AI 裁判返回 invalid 强制 0 伤；返回 consume_item 真实扣除背包物品
    e1 = d.e_hp
    out_inv = d.step("free", free_text="召唤异界神兵",
                     ai_judge=lambda st, t: {"grade": "invalid", "enemy_dmg": 99, "player_dmg": 20, "narration": "空手啥也没召出来。"})
    assert d.e_hp == e1
    assert any("做不到" in ln for ln in out_inv["lines"])

    out_use = d.step("free", free_text="甩出符纸贴住对方眼睛",
                     ai_judge=lambda st, t: {"grade": "great", "enemy_dmg": 28, "player_dmg": 4, "consume_item": "符纸", "narration": "符纸正中额头！"})
    assert d.e_hp == e1 - 28
    # 灵梦初始符纸如果带 left 次数则递减，否则移除；确认消耗逻辑已生效
    fuzhi = [it for it in (w.actor("博丽灵梦").get("items") or []) if it.get("label") == "符纸"]
    assert not fuzhi or int((fuzhi[0].get("state") or {}).get("left", 0)) < 5


def test_reusable_and_counted_item_protection():
    """可复用器具绝不被 AI 误删；多份消耗品按 left 逐次扣减，归零才移除。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    me = w.actor("博丽灵梦")
    # 加入一个多份药丸（3 颗）
    me.setdefault("items", []).append({"label": "测试安神丸", "kind": "food", "state": {"left": 3}})
    spec = sq.build_spec(sq.find(w, "赛钱箱保卫战"), w)
    d = duel_mod.SpellDuel(spec, world=w, seed=17)
    d.e_hp = d.e_hp_max = 300

    # 1. AI 误填可复用的「御币」进 consume_item，引擎必须硬保护不删！
    d.step("free", free_text="挥舞御币扫开弹幕",
           ai_judge=lambda st, t: {"grade": "great", "enemy_dmg": 20, "player_dmg": 2, "consume_item": "御币", "narration": "御币生风！"})
    assert any(it.get("label") == "御币" for it in me["items"])

    # 2. 日常 use_item 误用可复用「御币」也不会删除
    assert w.apply({"op": "use_item", "label": "御币", "effect": {"mood": 1}}) is None
    assert any(it.get("label") == "御币" for it in me["items"])

    # 3. 多份道具「测试安神丸」按次数递减：3 -> 2 -> 1 -> 移除
    d.step("free", free_text="吞下一颗测试安神丸",
           ai_judge=lambda st, t: {"grade": "ok", "enemy_dmg": 10, "player_dmg": 2, "consume_item": "测试安神丸", "narration": "精神一振。"})
    pill = [it for it in me["items"] if it.get("label") == "测试安神丸"][0]
    assert pill["state"]["left"] == 2
    w.apply({"op": "use_item", "label": "测试安神丸", "effect": {"body": 5}})
    assert pill["state"]["left"] == 1
    w.apply({"op": "use_item", "label": "测试安神丸", "effect": {"body": 5}})
    assert not any(it.get("label") == "测试安神丸" for it in me["items"])


def test_item_specific_dual_track_cooldowns():
    """按具体道具合理性定制双轨冷却：八卦炉有日常30分+战中2合冷却，普通扫帚无冷却。"""
    w = world_mod.World(seed=17)
    w.set_player("雾雨魔理沙")
    me = w.actor("雾雨魔理沙")
    me.setdefault("items", []).append({"label": "旧扫帚", "kind": "tool", "state": {}})

    # 1. 普通扫帚：日常连续使用不加冷却
    assert w.apply({"op": "use_item", "label": "旧扫帚", "effect": {"mood": 1}}) is None
    assert w.apply({"op": "use_item", "label": "旧扫帚", "effect": {"mood": 1}}) is None

    # 2. 迷你八卦炉：日常用完进入 30 分钟散热冷却，未到时间被拦截，30 分钟后恢复
    assert w.apply({"op": "use_item", "label": "迷你八卦炉", "effect": {"spirit": 5}}) is None
    err = w.apply({"op": "use_item", "label": "迷你八卦炉", "effect": {"spirit": 5}})
    assert err and "散热" in err and "30 分钟" in err, err
    w.advance(30)
    assert w.apply({"op": "use_item", "label": "迷你八卦炉", "effect": {"spirit": 5}}) is None

    # 3. 战中回合冷却：魔理沙借迷你八卦炉出招后进入 2 回合冷却，下回合立刻再用被【尚未就绪】拦截
    spec = sq.build_spec(sq.find(w, "夜巡的加练"), w)
    d = duel_mod.SpellDuel(spec, world=w, seed=17)
    d.e_hp = d.e_hp_max = 300
    out1 = d.step("free", free_text="端起迷你八卦炉轰出一道星光")
    assert any("借物奇招" in ln for ln in out1["lines"])
    assert d.item_cd.get("迷你八卦炉") == 2
    e_before = d.e_hp
    out2 = d.step("free", free_text="再次催动迷你八卦炉")
    assert d.e_hp == e_before
    assert any("尚未就绪" in ln and "散热" in ln for ln in out2["lines"]), out2["lines"]
