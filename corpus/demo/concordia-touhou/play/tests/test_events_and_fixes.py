# -*- coding: utf-8 -*-
"""事件引擎逻辑与 Bug 修复的单元测试。"""

import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import gm as gm_mod
import world as world_mod
from core import effects as effects_mod
from core import encounters as encounters_mod
from core import events as events_mod
from core import situations as situations_mod
from sidequest import model as sq


VALID_TIMES = {"any", "morning", "day", "afternoon", "evening", "night"}
VALID_RELS = {"any", "friendly", "tense"}


def test_event_bank_integrity():
    """所有事件模板必须时段合法、无重复、双人关系事件必须点名 {o}。"""
    seen = set()
    all_events = []
    for bank in (events_mod.EVENT_BANK, events_mod.PLACE_EVENTS):
        for group, items in bank.items():
            assert items, f"{group} 为空"
            for ev in items:
                txt = ev["text"]
                assert txt and "{w}" in txt, txt
                assert txt not in seen, f"重复事件：{txt}"
                seen.add(txt)
                assert ev["time"] in VALID_TIMES, ev
                assert ev["rel"] in VALID_RELS, ev
                act = ev.get("act")
                if act and act[0] in ("aff", "feud"):
                    assert "{o}" in txt, f"双人事件未写明对方 {{o}}：{txt}"
                all_events.append(ev)
    assert len(all_events) >= 80, len(all_events)


def test_event_time_filtering():
    """深夜不会抽到白昼/上午/下午事件，清晨不会抽到夜间事件。"""
    w = world_mod.World(seed=17)
    names = ["雾雨魔理沙", "东风谷早苗"]
    for _ in range(30):
        ev = events_mod.select_event(w, "博丽神社", names, hour=2)
        if ev:
            assert events_mod.time_matches(ev["time"], 2), ev
    for _ in range(30):
        ev = events_mod.select_event(w, "博丽神社", names, hour=9)
        if ev:
            assert events_mod.time_matches(ev["time"], 9), ev


def test_event_pick_other_respects_relation():
    """友好事件优先熟人且避开宿敌，争执事件避开挚友。"""
    w = world_mod.World(seed=17)
    who = "雾雨魔理沙"
    friend = "爱丽丝·玛格特洛依德"
    rival = "东风谷早苗"
    w._rel_add(who, friend, 50)
    w._rel_add(who, rival, -50)
    names = [who, friend, rival]
    for _ in range(20):
        assert events_mod.pick_other(w, who, names, "friendly") == friend
        assert events_mod.pick_other(w, who, names, "tense") == rival


def test_event_recent_dedup():
    """刚触发过的事件在近期冷却内不会被立即重抽。"""
    w = world_mod.World(seed=17)
    names = ["雾雨魔理沙", "十六夜咲夜"]
    ev1 = events_mod.select_event(w, "红魔馆", names, hour=14)
    assert ev1 is not None
    w._recent_events.append(ev1["text"])
    # 同一地点同小时再次抽取，应优先避开刚发生过的那条
    ev2 = events_mod.select_event(w, "红魔馆", names, hour=14)
    assert ev2 is not None and ev2["text"] != ev1["text"]


def test_rule_turn_eat_does_not_crash():
    """无 AI 规则模式输入「吃」不应触发 FOOD_KINDS NameError。"""
    w = world_mod.World(seed=17)
    host = gm_mod.GM(w, gm_mod.ModelCfg(no_ai=True))
    out = host.turn("吃点饭团")
    assert out["source"] == "rules"
    assert any(c.get("op") in ("eat", "buy") for c in out["changes"])


def test_aff_op_tolerates_target_fallback():
    """aff 变更若模型漏写 actor 但写了 target，应容错生效。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    before = int((w.actor("雾雨魔理沙").get("aff") or {}).get("博丽灵梦", 0))
    err = w.apply({"op": "aff", "target": "雾雨魔理沙", "delta": 3})
    assert err is None, err
    after = int((w.actor("雾雨魔理沙").get("aff") or {}).get("博丽灵梦", 0))
    assert after == before + 3


def test_battle_seed_varies_across_battles():
    """同局首场保持 world.seed，后续场次 seed 递增以增加弹幕变化。"""
    w = world_mod.World(seed=17)
    t = sq.find(w, "夜巡")
    s1 = sq.build_spec(t, w)
    assert s1["seed"] == 17
    sq.settle(w, t, {"outcome": "won", "time": 5.0, "graze": 3})
    s2 = sq.build_spec(t, w)
    assert s2["seed"] == 18


def test_expanded_event_banks_and_coverage():
    """外置 JSON 事件库覆盖全图 44 地点、80 位角色、四季天气月相，且全局无重、规模破千。"""
    w = world_mod.World(seed=17)
    places = set(w.d["places"].keys())
    actors = set(w.d["actors"].keys())

    # 全图 44 地点全覆盖
    assert places.issubset(set(events_mod.PLACE_EVENTS.keys())), places - set(events_mod.PLACE_EVENTS.keys())
    # 所有角色专属池均为合法角色
    assert set(events_mod.ACTOR_EVENTS.keys()).issubset(actors)
    assert len(events_mod.ACTOR_EVENTS) >= 80

    seen = set()
    for bank in (
        events_mod.EVENT_BANK,
        events_mod.PLACE_EVENTS,
        events_mod.SEASON_EVENTS,
        events_mod.WEATHER_EVENTS,
        events_mod.MOON_EVENTS,
        events_mod.ACTOR_EVENTS,
    ):
        for group, items in bank.items():
            assert items, f"{group} 为空"
            for ev in items:
                txt = ev["text"]
                assert txt and "{w}" in txt, txt
                assert txt not in seen, f"跨池重复事件：{txt}"
                seen.add(txt)
                assert ev["time"] in VALID_TIMES, ev
                assert ev["rel"] in VALID_RELS, ev
                act = ev.get("act")
                if act and act[0] in ("aff", "feud"):
                    assert "{o}" in txt, f"双人事件未写明 {{o}}：{txt}"
    assert len(seen) >= 1000, len(seen)


def test_situations_cover_all_regions():
    """L2 连锁态势覆盖全部 9 个区域，且关键人物与地点均合法。"""
    w = world_mod.World(seed=17)
    places = set(w.d["places"].keys())
    actors = set(w.d["actors"].keys())
    assert len(situations_mod.SITUATION_TEMPLATES) >= 24
    regs = set()
    ids = set()
    for tpl in situations_mod.SITUATION_TEMPLATES:
        assert tpl["id"] not in ids
        ids.add(tpl["id"])
        assert tpl["place"] in places, tpl["place"]
        assert tpl["key_actor"] in actors, tpl["key_actor"]
        assert tpl["region"] in effects_mod.CORE_REGIONS, tpl["region"]
        regs.add(tpl["region"])
    assert regs == set(effects_mod.CORE_REGIONS)


def test_l3_interactive_encounters_trigger_and_resolve():
    """L3 玩家可交互奇遇库合法且能正常触发与结算选项。"""
    w = world_mod.World(seed=17)
    assert len(encounters_mod.ENCOUNTER_BANK) >= 60
    enc = encounters_mod.trigger_encounter(w, force=True)
    assert enc is not None and enc.get("choices")
    before_facts = len(w.d.get("facts") or [])
    ok, outcome, notes = encounters_mod.resolve_choice(w, enc, 0)
    assert ok and outcome
    assert len(w.d.get("facts") or []) == before_facts + 1
    # 冷却期内非强制不重复触发
    assert encounters_mod.trigger_encounter(w, chance=1.0, cooldown=60, force=False) is None


def test_sidequest_causal_prereqs_and_no_manual_trigger():
    """第 1 天不凭空触发大支线，未发生支线不可手动开启，满足前因或态势高潮后才自然激活。"""
    from app_session import GameSession

    s = GameSession(seed=17)
    w = s.world
    faith = sq.find(w, "信仰之争")
    # 第 1 天不满足前置条件，也不处于激活态
    assert not sq.prereq_met(w, faith)
    assert not sq.is_active(w, faith)
    assert sq.at_place(w) == []
    # 手动 /battle 或 /peace 未发生的支线会被拒绝
    r_bat = s.step("/battle 信仰之争")
    assert not r_bat["ok"] and "尚未发生" in r_bat["messages"][0]
    r_pc = s.step("/peace 信仰之争")
    assert not r_pc["ok"] and "尚未发生" in r_pc["messages"][0]

    # 推进至第 3 天白天后满足前置条件，可被调度或态势高潮自然催化
    w.d["clock"]["minutes"] = 2 * 1440 + 10 * 60
    w.d["clock"]["day"] = 3
    assert sq.prereq_met(w, faith)

    # 博丽神社香火冷清发酵至高潮时，自然催化「信仰之争·山麓余波」
    sit = situations_mod.spawn_situation(w, tpl_id="shrine_incense_drought", at=w.minutes)
    assert sit is not None
    situations_mod.boost_situation(w, "博丽神社", delta=60, at=w.minutes)
    assert sq.is_active(w, faith)
    assert faith in sq.at_place(w)


def test_fifty_ten_stage_major_arcs_and_non_consecutive_wakeup():
    """验证 50 条大支线全部 >=10 幕、零校验报错，且幕间蛰伏到期后由调度自然唤醒。"""
    w = world_mod.World(seed=17)
    tpls = sq.reload_templates()
    majors = [t for t in tpls if sq.scale_of(t) == "major"]
    assert len(majors) >= 50
    assert all(len(t.get("stages") or []) >= 10 for t in majors)
    assert sq.validate(w, tpls) == []

    # 模拟完成第 1 幕进入幕间蛰伏，间隔未到前不唤醒，间隔到期后由 tick_quests 自然唤醒
    tpl = sq.find(w, "faith_dispute")
    sq.activate_quest(w, tpl, announce=False)
    sq.settle(w, tpl, {"outcome": "won", "time": 8.0, "graze": 3})
    assert sq.is_dormant(w, tpl) and not sq.is_active(w, tpl)

    # 1 天后仍在 2 天蛰伏期内，不应提前唤醒
    early_at = w.minutes + 1440
    assert not sq.prereq_met(w, tpl, at=early_at, ignore_time=True)

    # 2 天后（上午 10:00）蛰伏期满，tick_quests 应自然唤醒下一幕
    ready_at = ((w.minutes + 2 * 1440) // 1440 + 1) * 1440 + 10 * 60
    w.rnd.random = lambda: 0.0
    sq.tick_quests(w, ready_at)
    assert sq.is_active(w, tpl) and not sq.is_dormant(w, tpl)


def test_branching_forks_playstyle_and_multi_endings():
    """验证 50 条大支线全覆盖显式岔路口、隐式倾向解锁隐藏路线、分叉幕覆盖与多结局结算。"""
    w = world_mod.World(seed=17)
    tpls = sq.reload_templates()
    majors = [t for t in tpls if sq.scale_of(t) == "major"]
    assert len(majors) == 50
    assert sum(1 for t in majors for s in t["stages"] if s.get("branch")) == 100
    assert sum(len(t.get("endings") or []) for t in majors) == 150

    tpl = sq.find(w, "faith_dispute")
    # 1) 全靠武力打到第 3 幕结束：隐藏路线 c（需 req_peace >= 1）应处于未解锁状态
    w.d.setdefault(sq.PROGRESS_KEY, {})[tpl["id"]] = 2
    sq.activate_quest(w, tpl, announce=False)
    sq.settle(w, tpl, {"outcome": "won", "time": 9.0, "graze": 4})
    bp = sq.branch_point(w, tpl)
    assert bp is not None and bp["stage_idx"] == 2
    opt_c = [o for o in bp["options"] if o["route"] == "c"][0]
    assert not opt_c["available"]

    # 2) 若累计过和平化解（peace_count >= 1），隐藏路线 c 解锁，选定后第 4 幕真实分叉
    sq.route_state(w, tpl["id"])["peace_count"] = 1
    bp2 = sq.branch_point(w, tpl)
    opt_c2 = [o for o in bp2["options"] if o["route"] == "c"][0]
    assert opt_c2["available"]
    ok, msg, _ = sq.apply_branch_choice(w, tpl, "c")
    assert ok and msg
    assert sq.route_state(w, tpl["id"])["route"] == "c"
    r4_c = sq.resolve(tpl, w)
    # 对比默认主线，路线 c 下的第 4 幕标题/性质应产生真实分叉
    assert r4_c["stage_title"] != tpl["stages"][3]["title"]

    # 3) 推进至第 10 幕完结，应触发路线 c 对应的独立结局并写入结局徽章
    w.d[sq.PROGRESS_KEY][tpl["id"]] = 9
    sq.activate_quest(w, tpl, announce=False)
    lines = sq.settle(w, tpl, {"outcome": "won", "time": 12.0, "graze": 5})
    assert sq.is_completed(w, tpl)
    end_rec = (w.d.get(sq.ENDINGS_KEY) or {}).get(tpl["id"])
    assert end_rec is not None and end_rec["route"] == "c" and end_rec["badge"]
    assert any("结局" in ln for ln in lines), lines


def test_rumor_filters_weather_prose_and_formats_naturally():
    """纯天气/抒情氛围描写不进传闻，NPC 不会第三人称转述自己，且带来源时标点自然。"""
    # 1) 纯天气氛围事件应判定为不可流传
    cloudy_ev = dict(events_mod.WEATHER_EVENTS["cloudy"][0], _source="env")
    assert not events_mod.is_rumorable_event(cloudy_ev)
    # 带双人互动的环境事件仍可流传
    social_ev = next(e for e in events_mod.SEASON_EVENTS["spring"] if "{o}" in e["text"])
    assert events_mod.is_rumorable_event(dict(social_ev, _source="env"))

    w = world_mod.World(seed=17)
    w.d["facts"].clear()
    # 2) 旧存档风格（未带 rumorable 字段）的纯天气描写也会被兜底过滤
    w.add_fact("霍青娥仰望低垂的厚重铅云，闷风阵阵掠过树梢，空气里隐隐弥漫着山雨欲来的潮意。",
               visible=1.0, kind="ambient")
    # 3) NPC 自己的事不应由自己以第三人称提起
    w.add_fact("雾雨魔理沙在香霖堂淘到一枚铜铃铛。", visible=1.0, kind="ambient")
    for _ in range(10):
        assert w.rumor_on_meet("雾雨魔理沙") == ""

    # 4) 真实事件可被自然转述，且带来源时不出现「人名。听某人说」的断句 bug
    w.add_fact("八云紫与茨木华扇在博丽神社茶会上争执起来。", visible=1.0, kind="ambient")
    w.d["facts"][-1]["known"].append("十六夜咲夜")
    heard = ""
    for _ in range(10):
        heard = w.rumor_on_meet("雾雨魔理沙")
        if heard:
            break
    assert heard, "应能听到真实社交传闻"
    assert "雾雨魔理沙。" not in heard, heard
    assert "听十六夜咲夜说" in heard and "八云紫与茨木华扇" in heard, heard





