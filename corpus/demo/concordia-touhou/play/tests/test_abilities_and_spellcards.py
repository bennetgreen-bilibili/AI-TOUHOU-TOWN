# -*- coding: utf-8 -*-
"""角色个体特殊能力与多符卡战术博弈系统测试。"""

import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as world_mod
from combat import duel as duel_mod
from combat import engine as engine_mod
from core import abilities as abilities_mod
from sidequest import model as sq


def test_spellcards_catalog_expanded_and_synced():
    """spellcards.json 覆盖 90+ 角色且每人至少 2 张正典符卡，加载世界时自动同步。"""
    sc = abilities_mod.load_spellcards()
    assert len(sc) >= 90, len(sc)
    for nm, cards in sc.items():
        assert len(cards) >= 2, (nm, cards)

    w = world_mod.World(seed=17)
    for nm in ("博丽灵梦", "雾雨魔理沙", "十六夜咲夜", "露米娅", "河城荷取", "古明地觉", "灵乌路空", "爱丽丝·玛格特洛依德"):
        sp = w.actor(nm).get("spells") or []
        assert len(sp) >= 2, (nm, sp)


def test_multi_spellcard_options_and_styles_in_duel():
    """战斗中展示多张符卡（键位 2/5/6/7），且速攻/结界/干扰各自生效。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    spec = sq.build_spec(sq.find(w, "赛钱箱保卫战"), w)
    assert len(spec.get("player_spells") or []) >= 3
    d = duel_mod.SpellDuel(spec, world=w, seed=17)

    opts = d.options()
    keys = [o["key"] for o in opts]
    assert "2" in keys and "5" in keys and "6" in keys, keys
    assert d.parse_input("5")[0] == "spell:1"
    assert d.parse_input("梦想封印")[0].startswith("spell:")

    # 1. 速攻符卡（明珠暗投）：耗灵低于标准 18，且命中后势头 +1
    quick_idx = next(i for i, c in enumerate(d.player_spells) if c["id"] == "quick")
    d.p_spirit = 60
    d.momentum = 0
    d.intent = "feint"
    d.step("spell:%d" % quick_idx)
    assert d.momentum >= 1, "速攻符卡应提供势头 +1"

    # 2. 结界符卡（八方鬼缚阵/二重结界）：面对密弹时大幅减伤
    ward_idx = next(i for i, c in enumerate(d.player_spells) if c["id"] == "ward")
    d.e_hp = d.e_hp_max = 400
    d.p_hp = 100
    d.p_spirit = 60
    d.intent = "volley"
    out_w = d.step("spell:%d" % ward_idx)
    hp_after_ward = d.p_hp
    assert any("结界光幕" in ln for ln in out_w["lines"]), out_w["lines"]

    # 3. 干扰符卡（如十六夜咲夜·幻世「世界」）：使敌方下回合被削弱
    w.set_player("十六夜咲夜")
    d2 = duel_mod.SpellDuel(sq.build_spec(sq.find(w, "赛钱箱保卫战"), w), world=w, seed=17)
    dis_idx = next(i for i, c in enumerate(d2.player_spells) if c["id"] == "disrupt")
    d2.e_hp = d2.e_hp_max = 400
    d2.p_spirit = 80
    d2.intent = "feint"
    out_d = d2.step("spell:%d" % dis_idx)
    assert d2.enemy_weakened is True
    assert any("削弱" in ln for ln in out_d["lines"]), out_d["lines"]
    # 下回合消耗 weakened 标记并输出提示
    out_next = d2.step("guard")
    assert d2.enemy_weakened is False
    assert any("攻势明显弱了几分" in ln for ln in out_next["lines"]), out_next["lines"]
    assert hp_after_ward > 80


def test_enemy_multi_phase_spellcards():
    """敌方拥有多张符卡时，75% 血开一符，40% 血开终符。"""
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    spec = {
        "enemy": "雾雨魔理沙",
        "enemy_hp": 100,
        "enemy_spells": ["魔符「星尘幻想」", "恋符「极限火花」"],
        "spell_name": "恋符「极限火花」",
        "difficulty": 2,
    }
    d = duel_mod.SpellDuel(spec, world=w, seed=17)
    lines1 = []
    d._apply_enemy_damage(int(d.e_hp_max * 0.30), lines1)
    assert d.enemy_spell_stage == 1
    assert d.enemy_spell == "魔符「星尘幻想」"
    assert any("符卡宣言" in ln for ln in lines1), lines1

    lines2 = []
    d._apply_enemy_damage(int(d.e_hp_max * 0.35), lines2)
    assert d.enemy_spell_stage == 2
    assert d.enemy_spell == "恋符「极限火花」"
    assert any("终符宣言" in ln for ln in lines2), lines2


def test_character_abilities_in_daily_and_combat():
    """角色个体能力在赶路、状态卡、同房 NPC 展示与战斗被动中均有真实体现。"""
    w = world_mod.World(seed=17)

    # 1. 八云紫：隙间直达，跨图 travel_floor 为 1 分钟
    w.set_player("八云紫")
    w.actor("八云紫")["place"] = "博丽神社"
    w.actor("八云紫")["sub"] = "境内"
    assert w.travel_floor({"op": "goto", "place": "红魔馆"}) == 1

    # 2. 十六夜咲夜：开战自带势头 1，且符卡耗灵 -2
    w.set_player("十六夜咲夜")
    d_sakuya = duel_mod.SpellDuel({"enemy": "琪露诺", "enemy_hp": 100, "difficulty": 2}, world=w, seed=17)
    assert d_sakuya.momentum == 1
    assert d_sakuya.player_ab["id"] == "time"

    # 3. 八意永琳：医药造物，战中吃药回血/回灵 +25%
    w.set_player("八意永琳")
    w.actor("八意永琳").setdefault("items", []).append({"label": "蓬莱草药丸", "kind": "food", "state": {}})
    d_eirin = duel_mod.SpellDuel({"enemy": "琪露诺", "enemy_hp": 100, "difficulty": 2}, world=w, seed=17)
    d_eirin.p_hp = 50
    d_eirin.p_spirit = 20
    d_eirin.intent = "charge"
    out_e = d_eirin.step("item")
    # 50 + 35(永琳医药加成) - 敌方本合余波伤害(约5) = 80，明显高于普通角色的 +28
    assert d_eirin.p_hp >= 78, d_eirin.p_hp
    assert any("+35" in ln for ln in out_e["lines"]), out_e["lines"]

    # 4. describe_state 同时展示玩家「特殊能力」与同房 NPC 的「能力:」
    w.set_player("博丽灵梦")
    w.actor("十六夜咲夜")["place"] = w.here_place()
    w.actor("十六夜咲夜")["sub"] = w.here_sub()
    desc = w.describe_state()
    assert "特殊能力：" in desc, desc
    assert "能力:操纵时间" in desc, desc


def test_stg_engine_multi_spell_phases_and_bomb_cycle():
    """实时弹幕引擎支持敌方一符/终符切换与玩家多符卡 Bomb 轮换。"""
    spec = {
        "enemy": "雾雨魔理沙",
        "enemy_hp": 100,
        "enemy_spells": ["魔符「星尘幻想」", "恋符「极限火花」"],
        "player_spells": ["珠符「明珠暗投」", "灵符「梦想封印」"],
        "bombs": 2,
    }
    b = engine_mod.Battle(spec, seed=17)
    b._damage_enemy(30)
    assert b.enemy["spell_stage"] == 1
    assert b.enemy["spell_name"] == "魔符「星尘幻想」"
    b._bomb()
    assert b.player_banner_text == "珠符「明珠暗投」"
    assert b.enemy["spell_stage"] == 2 or b.state == "won"


if __name__ == "__main__":
    test_spellcards_catalog_expanded_and_synced()
    test_multi_spellcard_options_and_styles_in_duel()
    test_enemy_multi_phase_spellcards()
    test_character_abilities_in_daily_and_combat()
    test_stg_engine_multi_spell_phases_and_bomb_cycle()
    print("OK: test_abilities_and_spellcards passed!")
