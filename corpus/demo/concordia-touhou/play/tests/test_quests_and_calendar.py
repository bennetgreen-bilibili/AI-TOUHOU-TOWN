# -*- coding: utf-8 -*-
"""大小支线、角色视角反转、四季历法（1季=1月=28天，1年=4月）与日/周/月/年惯例测试。"""

import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as world_mod
from core import clock as clock_mod
from core import routines as routines_mod
from sidequest import model as sq


def test_major_and_minor_templates_exist_and_validate():
    """模板库同时包含大支线（>=4）与小支线（>=10），且全部通过世界校验。"""
    w = world_mod.World(seed=17)
    assert sq.validate(w) == []
    tpls = sq.load()
    majors = [t for t in tpls if sq.scale_of(t) == "major"]
    minors = [t for t in tpls if sq.scale_of(t) == "minor"]
    assert len(majors) >= 4
    assert len(minors) >= 10


def test_sidequest_role_giver_and_enemy_reversal():
    """扮演委托人切当事人视角；扮演对手时反方反转，对手翻转为原委托人。"""
    w = world_mod.World(seed=17)
    tpl = sq.find(w, "赛钱箱保卫战")

    # 扮演博丽灵梦（原 giver）→ 当事人视角，对手仍是东风谷早苗
    w.set_player("博丽灵梦")
    r_giver = sq.resolve(tpl, w)
    assert r_giver["role"] == "giver"
    assert r_giver["enemy"] == "东风谷早苗"
    assert "灵梦懒得挪窝" not in r_giver["reason"]

    # 扮演东风谷早苗（原 enemy）→ 反方反转，对手翻转为博丽灵梦
    w.set_player("东风谷早苗")
    r_enemy = sq.resolve(tpl, w)
    assert r_enemy["role"] == "enemy"
    assert r_enemy["enemy"] == "博丽灵梦"
    assert "反方反转" in sq.summary(tpl, w)


def test_sidequest_self_alt_for_youmu():
    """扮演魂魄妖梦打半灵的试斩时，切到西行寺幽幽子特别试炼，不自己打自己。"""
    w = world_mod.World(seed=17)
    w.set_player("魂魄妖梦")
    tpl = sq.find(w, "半灵的试斩")
    r = sq.resolve(tpl, w)
    assert r["role"] == "self_alt"
    assert r["enemy"] == "西行寺幽幽子"
    assert r["enemy"] != w.player


def test_rel_add_ignores_self():
    """_rel_add(a, a) 不得给自己加好感。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    w._rel_add("博丽灵梦", "博丽灵梦", 10)
    assert "博丽灵梦" not in (w.actor("博丽灵梦").get("aff") or {})


def test_major_quest_multi_stage_progression():
    """大支线按阶段推进：每幕完成后进入幕间蛰伏（不强迫连打），全幕打完完结发额外奖金。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    tpl = sq.find(w, "信仰之争")
    assert sq.scale_of(tpl) == "major"
    idx0, total = sq.progress(w, tpl)
    assert idx0 == 0 and total >= 10

    sq.activate_quest(w, tpl, announce=False)
    incense0 = w.d["flags"]["神社香火"]
    lines1 = sq.settle(w, tpl, {"outcome": "won", "time": 10.0, "graze": 5})
    assert sq.progress(w, tpl) == (1, total)
    assert w.d["flags"]["神社香火"] > incense0
    assert any("大支线推进 1/" in ln for ln in lines1), lines1
    # 非连续触发：打完第一幕后进入幕间蛰伏期，不会立刻挂在活跃列表里强迫连打
    assert not sq.is_active(w, tpl)
    assert sq.is_dormant(w, tpl)

    # 第二幕地点应切换为守矢神社，对手为八坂神奈子
    r2 = sq.resolve(tpl, w)
    assert r2["place"] == "守矢神社"
    assert r2["enemy"] == "八坂神奈子"

    # 模拟推进到最后一幕并打完，应完结并给额外奖金
    w.d[sq.PROGRESS_KEY][tpl["id"]] = total - 1
    sq.activate_quest(w, tpl, announce=False)
    coins_before = int(w.actor(w.player).get("coins") or 0)
    lines_end = sq.settle(w, tpl, {"outcome": "won", "time": 15.0, "graze": 10})
    assert sq.is_completed(w, tpl)
    assert not sq.is_active(w, tpl) and not sq.is_dormant(w, tpl)
    assert any("大支线完结" in ln for ln in lines_end), lines_end
    assert int(w.actor(w.player).get("coins") or 0) > coins_before + 50


def test_four_season_calendar_math():
    """每季 1 个月 28 天，一年 4 个月 112 天。"""
    w = world_mod.World(seed=17)
    # 第 1 天：第1年 春1日 周一
    c1 = w.calendar(0)
    assert (c1["year"], c1["month"], c1["season"], c1["dom"], c1["weekday_name"]) == (1, 1, "春", 1, "周一")
    # 第 29 天：第1年 夏1日 周一
    c29 = w.calendar(28 * 1440)
    assert (c29["year"], c29["month"], c29["season"], c29["dom"], c29["weekday_name"]) == (1, 2, "夏", 1, "周一")
    # 第 57 天：第1年 秋1日
    c57 = w.calendar(56 * 1440)
    assert (c57["year"], c57["month"], c57["season"], c57["dom"]) == (1, 3, "秋", 1)
    # 第 85 天：第1年 冬1日
    c85 = w.calendar(84 * 1440)
    assert (c85["year"], c85["month"], c85["season"], c85["dom"]) == (1, 4, "冬", 1)
    # 第 113 天：第2年 春1日 周一
    c113 = w.calendar(clock_mod.DAYS_PER_YEAR * 1440)
    assert (c113["year"], c113["month"], c113["season"], c113["dom"], c113["weekday_name"]) == (2, 1, "春", 1, "周一")


def test_routines_yearly_monthly_weekly_priority():
    """年度节庆 > 月度惯例 > 周度惯例 > 每日计划，且所有节庆地点/人物均合法。"""
    w = world_mod.World(seed=17)
    for (sk, dom), fest in routines_mod.YEARLY_FESTIVALS.items():
        assert fest["place"] in w.d["places"], fest
        for actor in fest["actors"]:
            assert actor in w.d["actors"], actor

    # 春15日（第 15 天，day0=14）14:00 → 白玉楼花见会（年度节庆）
    marisa = w.actor("雾雨魔理沙")
    seg_y = routines_mod.scheduled_seg(w, "雾雨魔理沙", marisa, 14 * 1440 + 14 * 60)
    assert seg_y and seg_y["place"] == "白玉楼" and "花见" in seg_y["act"]

    # 第 2 天（周二，day0=1）15:00 → 魔理沙周二下午去红魔馆「借书」（周度惯例）
    seg_w = routines_mod.scheduled_seg(w, "雾雨魔理沙", marisa, 1 * 1440 + 15 * 60)
    assert seg_w and seg_w["place"] == "红魔馆"

    # 第 10 天（春10日，day0=9）11:00 → 魔理沙每月10日去香霖堂（月度惯例）
    seg_m = routines_mod.scheduled_seg(w, "雾雨魔理沙", marisa, 9 * 1440 + 11 * 60)
    assert seg_m and seg_m["place"] == "香霖堂"

    # 惯例摘要文本覆盖日/周/月/年四层
    desc = routines_mod.describe_actor_schedule(w, "雾雨魔理沙")
    joined = "\n".join(desc)
    assert "【每周】" in joined and "【每月】" in joined and "【每年】" in joined


def test_player_duty_attend_and_miss_consequences():
    """职责约定：按时到场加评价与文钱；旷工扣评价、留议论传闻。"""
    # 场景 A：扮演上白泽慧音，周一上午 09:00 在寺子屋履约授课
    w1 = world_mod.World(seed=17)
    w1.set_player("上白泽慧音")
    w1.d["clock"]["minutes"] = 9 * 60   # 第1天（春1日 周一）09:00
    w1.actor("上白泽慧音")["place"] = "寺子屋"
    eval0 = w1.d["flags"]["对玩家的评价"]
    coins0 = int(w1.actor("上白泽慧音").get("coins") or 0)
    routines_mod.tick_player_commitments(w1, 9 * 60)
    assert w1.d["flags"]["对玩家的评价"] > eval0
    assert int(w1.actor("上白泽慧音").get("coins") or 0) > coins0
    assert any("约定（职责）" in x for x in w1.narration)

    # 场景 B：扮演上白泽慧音，周一整上午在雾之湖摸鱼，12:00 后结算旷工
    w2 = world_mod.World(seed=17)
    w2.set_player("上白泽慧音")
    w2.actor("上白泽慧音")["place"] = "雾之湖"
    eval_b = w2.d["flags"]["对玩家的评价"]
    routines_mod.tick_player_commitments(w2, 12 * 60 + 15)
    assert w2.d["flags"]["对玩家的评价"] < eval_b
    assert any("没去寺子屋" in x for x in w2.narration)


def test_player_errand_miss_has_no_penalty():
    """私事约定：不去没有任何惩罚。"""
    w = world_mod.World(seed=17)
    w.set_player("雾雨魔理沙")
    # 第 10 天（春10日）魔理沙有 [私事] 10:00-14:00 香霖堂淘货；待在魔法森林到 15:00
    w.actor("雾雨魔理沙")["place"] = "魔法森林"
    eval0 = w.d["flags"]["对玩家的评价"]
    mood0 = int(w.actor("雾雨魔理沙").get("mood") or 0)
    routines_mod.tick_player_commitments(w, 9 * 1440 + 15 * 60)
    assert w.d["flags"]["对玩家的评价"] == eval0
    assert int(w.actor("雾雨魔理沙").get("mood") or 0) == mood0


def test_state_card_shows_commitment_hint():
    """状态卡应实时提醒玩家当下或临近的约定与后果。"""
    w = world_mod.World(seed=17)
    w.set_player("上白泽慧音")
    w.d["clock"]["minutes"] = 9 * 60 + 30   # 周一 09:30 授课时间
    w.actor("上白泽慧音")["place"] = "雾之湖"
    st = w.describe_state()
    assert "当下约定：" in st and "职责" in st and "旷工会有影响" in st


def test_concrete_battle_rewards_match_story():
    """战斗结算按具体事件走：赛钱箱保卫战赢了给100文+香火，雾之湖采访输了文文反而加好感。"""
    # 1. 赛钱箱保卫战（第三方玩家：魔理沙）：赢了给 100 文 + 灵梦好感 +8 + 神社香火 +4
    w = world_mod.World(seed=17)
    w.set_player("雾雨魔理沙")
    me = w.actor("雾雨魔理沙")
    c0 = int(me.get("coins") or 0)
    inc0 = w.d["flags"]["神社香火"]
    tpl = sq.find(w, "赛钱箱保卫战")
    sq.settle(w, tpl, {"outcome": "won", "time": 8.0, "graze": 4})
    assert int(me.get("coins") or 0) == c0 + 100
    assert w.d["flags"]["神社香火"] == inc0 + 4

    # 2. 雾之湖的采访：输了不扣钱，且委托人射命丸文好感反而 +3
    w2 = world_mod.World(seed=17)
    w2.set_player("博丽灵梦")
    me2 = w2.actor("博丽灵梦")
    me2["coins"] = 50
    aya0 = int((me2.get("aff") or {}).get("射命丸文", 0))
    tpl2 = sq.find(w2, "雾之湖的采访")
    sq.settle(w2, tpl2, {"outcome": "lost", "time": 6.0, "graze": 1})
    assert me2["coins"] == 50
    assert int((me2.get("aff") or {}).get("射命丸文", 0)) == aya0 + 3

    # 3. 扮演魔理沙打夜巡的加练（反方反转）：赢了直接把「顺手借来的魔导书」放进背包
    w3 = world_mod.World(seed=17)
    w3.set_player("雾雨魔理沙")
    tpl3 = sq.find(w3, "夜巡的加练")
    sq.settle(w3, tpl3, {"outcome": "won", "time": 9.0, "graze": 5})
    bag = [it.get("label") for it in (w3.actor("雾雨魔理沙").get("items") or [])]
    assert "顺手借来的魔导书" in bag, bag


def test_concrete_festival_and_routine_rewards():
    """不同具体约定给不同真实反馈：花见会给樱饼+醉意，慧音周一旷课扣评价。"""
    w = world_mod.World(seed=17)
    w.set_player("雾雨魔理沙")
    w.actor("雾雨魔理沙")["place"] = "白玉楼"
    # 春15日（day0=14）14:00 白玉楼花见会
    routines_mod.tick_player_commitments(w, 14 * 1440 + 14 * 60)
    bag = [it.get("label") for it in (w.actor("雾雨魔理沙").get("items") or [])]
    assert "花见樱饼" in bag, bag
    assert int(w.actor("雾雨魔理沙").get("drunk") or 0) >= 8
