# -*- coding: utf-8 -*-
"""tests/test_species.py —— 东方种族特性与环境交互规则单元测试。"""

import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as W
from core import species as sp
from core import effects as effects_mod
from sidequest import nature as nature_mod


def test_world_species_defaults_complete():
    """全图 139 人种族无空缺，飞行/瞬移/天狗移速正确注入。"""
    w = W.World()
    actors = w.d["actors"]
    empty = [n for n, a in actors.items() if not (a.get("race") or "").strip()]
    assert not empty, "存在缺失 race 的角色: %s" % empty

    assert "飞行" in actors["雾雨魔理沙"]["tags"]
    assert "飞行" in actors["蕾米莉亚·斯卡蕾特"]["tags"]
    assert "飞行" not in actors["稗田阿求"]["tags"]
    assert "瞬移" in actors["八云紫"]["tags"]
    assert float(actors["射命丸文"]["speed"]) >= 1.6
    assert sp.has_parasol(actors["蕾米莉亚·斯卡蕾特"]), "蕾米莉亚应默认携带阳伞"


def test_vampire_nocturnal_sleep_not_overwritten():
    """修复 schedule 硬编码睡眠 Bug：吸血鬼深夜 02:00 醒着、白天 09:00 睡着。"""
    w = W.World()
    rem = w.actor("蕾米莉亚·斯卡蕾特")
    fla = w.actor("芙兰朵露·斯卡蕾特")
    reimu = w.actor("博丽灵梦")

    # 凌晨 02:00（120 分）
    w._hour_tick(120)
    assert rem["awake"] is True, "蕾米莉亚凌晨 2 点应醒着"
    assert fla["awake"] is True, "芙兰朵露凌晨 2 点应醒着"
    assert reimu["awake"] is False, "博丽灵梦凌晨 2 点应睡着"

    # 上午 09:00（540 分）
    w._hour_tick(540)
    assert rem["awake"] is False, "蕾米莉亚上午 9 点应睡着"
    assert fla["awake"] is False, "芙兰朵露上午 9 点应睡着"
    assert reimu["awake"] is True, "博丽灵梦上午 9 点应醒着"


def test_vampire_running_water_rain_and_sunlight():
    """吸血鬼畏惧流水（含雨幕）与日光，但不怕静水（雾之湖）、绯雾与室内；阳伞可缓解。"""
    w = W.World()
    w.set_player("芙兰朵露·斯卡蕾特")
    fla = w.actor("芙兰朵露·斯卡蕾特")
    fla["body"] = 80
    fla["mood"] = 10

    # 1. 雾之湖属静水，夜间晴天不应触发流水惩罚
    w.d["clock"]["minutes"] = 1440 + 22 * 60  # 22:00
    w.d["clock"]["weather_override"] = "clear"
    fla["place"], fla["sub"] = "雾之湖", "湖畔"
    haz_lake = sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")
    assert haz_lake["running_water"] == 0, "雾之湖属静水，不应触发流水弱点"
    assert haz_lake["sunlight"] == 0

    # 2. 三途川属流水，goto 与 hour_tick 均触发不适与掉体/心情
    fla["place"], fla["sub"] = "中有之道", "河岸"
    haz_river = sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")
    assert haz_river["running_water"] == 2
    before_body = fla["body"]
    err = w.apply({"op": "goto", "place": "三途川", "minutes": 5})
    assert err is None
    assert fla["body"] < before_body, "吸血鬼踏入三途川应掉体力"
    assert any("流水" in line for line in w.narration)

    # 3. 户外雨幕亦属流水；撑伞可减轻；室内无事
    w.d["clock"]["weather_override"] = "rain"
    fla["place"], fla["sub"] = "博丽神社", "境内"
    haz_rain = sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")
    assert haz_rain["rain"] == 2
    fla.setdefault("items", []).append({"label": "遮阳伞", "kind": "tool"})
    haz_rain_umb = sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")
    assert haz_rain_umb["rain"] == 1
    fla["place"], fla["sub"] = "红魔馆", "大厅"
    haz_in = sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")
    assert haz_in["rain"] == 0 and haz_in["sunlight"] == 0

    # 4. 正午烈日 vs 绯雾
    fla["items"] = []
    fla["place"], fla["sub"] = "博丽神社", "境内"
    w.d["clock"]["minutes"] = 1440 + 12 * 60  # 12:00
    w.d["clock"]["weather_override"] = "clear"
    assert sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")["sunlight"] == 2
    w.d["clock"]["weather_override"] = "scarlet_mist"
    haz_mist = sp.vampire_hazard(w, fla, name="芙兰朵露·斯卡蕾特")
    assert haz_mist["sunlight"] == 0
    assert any("绯雾" in r for r in haz_mist["reasons"])


def test_oni_drinking_and_non_eating_species():
    """鬼族千杯不醉且微醺区间宽；妖精/人偶/普通亡灵不饿，幽幽子大胃王照常掉饱食。"""
    w = W.World()
    w.set_player("伊吹萃香")
    suika = w.actor("伊吹萃香")
    suika["drunk"] = 0
    suika["spirit"] = 50
    w.apply({"op": "drink"})
    assert suika["drunk"] <= 5, "鬼族喝酒醉意增量应远低于人类，实际=%d" % suika["drunk"]
    assert suika["spirit"] > 50, "鬼族喝酒应额外回灵"
    suika["drunk"] = 75
    assert effects_mod.social_multiplier(suika, w.minutes, name="伊吹萃香") > 1.0

    # 非生者不掉饱食，幽幽子例外
    cirno = w.actor("琪露诺")
    yuyuko = w.actor("西行寺幽幽子")
    medicine = w.actor("梅蒂欣·梅兰可莉")
    for a in (cirno, yuyuko, medicine):
        a["satiety"] = 50
        a["sleep"] = [1380, 360]
    w._hour_tick(1440 + 10 * 60)  # 上午 10:00
    assert cirno["satiety"] == 50, "妖精不应自然掉饱食"
    assert medicine["satiety"] == 50, "人偶不应自然掉饱食"
    assert yuyuko["satiety"] < 50, "西行寺幽幽子大胃王应照常掉饱食"


def test_full_moon_tengu_hourai_and_view_tags():
    """满月白泽态、天狗高速飞行、蓬莱人不掉残机、状态卡展示同房 NPC 种族标签。"""
    w = W.World()
    # 第 15 天（满月）21:00
    w.d["clock"]["minutes"] = 14 * 1440 + 21 * 60
    assert sp.is_full_moon_night(w)
    keine = w.actor("上白泽慧音")
    tag = sp.npc_species_tag(w, "上白泽慧音", keine)
    assert "白泽态" in tag, "满月夜慧音标签应含白泽态，实际=%s" % tag

    # 战斗上下文：满月慧音加成 & 蓬莱人妹红低体不扣残机
    w.set_player("藤原妹红")
    w.actor("藤原妹红")["body"] = 20
    hp_mul, _, lives, notes = nature_mod.context(w, {"enemy": "上白泽慧音", "place": "寺子屋"})
    assert lives == 3, "蓬莱人低体力不应减少残机"
    assert hp_mul > 1.05 and any("白泽态" in s for s in notes)

    # 天狗速度高于普通飞行角色
    w.set_player("射命丸文")
    w.actor("射命丸文")["place"] = "博丽神社"
    aya_t = w.travel_floor({"op": "goto", "place": "月之都"})
    w.set_player("博丽灵梦")
    w.actor("博丽灵梦")["place"] = "博丽神社"
    reimu_t = w.travel_floor({"op": "goto", "place": "月之都"})
    assert aya_t <= reimu_t

    # 状态卡「同房间里」展示 NPC 种族标签
    keine["place"] = w.here_place()
    keine["sub"] = w.here_sub()
    keine["awake"] = True
    state = w.describe_state()
    assert "半白泽·白泽态" in state, "状态卡应展示同房 NPC 的种族/满月形态"
