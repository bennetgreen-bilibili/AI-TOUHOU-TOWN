# -*- coding: utf-8 -*-
"""play/core/encounters.py —— L3 玩家可交互随机奇遇系统（路遇抉择）。

设计原则：
1. 轻量有选择：玩家在幻想乡日常走动/闲逛时按概率触发，提供 2~3 个有差异的选项；
2. 条件自洽：按当前地点、地点类别、时段、季节、天气、在场角色与近期去重筛选；
3. 真实反馈：所有数值、文钱、关系、区域态势与 Buff 变动统一走 EffectBus；
4. 0 AI 调用、确定性随机（基于 world.rnd）、支持 PyInstaller _MEIPASS 打包。
"""

import json
import os
import sys

from core import effects as effects_mod
from core import events as events_mod

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(os.path.dirname(HERE), "data", "events", "encounters.json")
LAST_KEY = "last_choice_encounter"
RECENT_KEY = "recent_choice_encounters"


def _data_paths():
    yield DATA_FILE
    base = getattr(sys, "_MEIPASS", "")
    if base:
        yield os.path.join(base, "data", "events", "encounters.json")


def load_encounters():
    for path in _data_paths():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return list(data.get("encounters") or [])
            if isinstance(data, list):
                return list(data)
        except (OSError, ValueError):
            continue
    return []


ENCOUNTER_BANK = load_encounters()


def reload_encounters():
    global ENCOUNTER_BANK
    ENCOUNTER_BANK = load_encounters()
    return ENCOUNTER_BANK


_SHORT_NAMES = {
    "博丽灵梦": "灵梦", "雾雨魔理沙": "魔理沙", "十六夜咲夜": "咲夜",
    "蕾米莉亚·斯卡蕾特": "蕾米莉亚", "芙兰朵露·斯卡蕾特": "芙兰朵露", "帕秋莉·诺蕾姬": "帕秋莉",
    "红美铃": "美铃", "魂魄妖梦": "妖梦", "西行寺幽幽子": "幽幽子",
    "上白泽慧音": "慧音", "藤原妹红": "妹红", "八意永琳": "永琳",
    "蓬莱山辉夜": "辉夜", "铃仙·优昙华院·因幡": "铃仙", "东风谷早苗": "早苗",
    "八坂神奈子": "神奈子", "洩矢诹访子": "诹访子", "河城荷取": "荷取",
    "射命丸文": "文文", "本居小铃": "小铃", "稗田阿求": "阿求",
    "森近霖之助": "霖之助", "伊吹萃香": "萃香", "八云紫": "八云紫",
    "圣白莲": "白莲", "丰聪耳神子": "神子", "古明地觉": "古明地觉",
    "琪露诺": "琪露诺", "米斯蒂娅·萝蕾拉": "米斯蒂娅", "奥野田美宵": "美宵",
    "星熊勇仪": "星熊勇仪", "小野塚小町": "小町", "四季映姬·夜摩仙那度": "映姬",
    "风见幽香": "幽香", "因幡天为": "因幡天为", "二岩猯藏": "猯藏",
}


def _matches_encounter(world, enc, place, cat, hour, season, weather, present):
    player = getattr(world, "player", "")
    if player and player in (enc.get("exclude_players") or []):
        return False
    places = enc.get("places")
    if places and place not in places:
        return False
    cats = enc.get("cats")
    if cats and cat not in cats:
        return False
    if not events_mod.time_matches(enc.get("time", "any"), hour):
        return False
    seasons = enc.get("seasons")
    if seasons and season not in seasons:
        return False
    weathers = enc.get("weathers")
    if weathers and weather not in weathers:
        return False
    req_actors = enc.get("actors")
    if req_actors:
        if not any(a in present for a in req_actors):
            return False
    if enc.get("needs_npc") and not present:
        return False
    # 防自指 OOC：若选项奖励直接指向玩家本人，或正文写死了玩家本人名字，则跳过该奇遇
    if player:
        short = _SHORT_NAMES.get(player, "")
        for ch in enc.get("choices") or []:
            for eff in ch.get("effects") or []:
                if eff.get("kind") in ("rel", "rel_tag") and eff.get("target") == player:
                    return False
            out_txt = str(ch.get("outcome") or "")
            if player in out_txt or (len(short) >= 2 and short in out_txt):
                return False
        intro_txt = str(enc.get("intro") or "")
        if player in intro_txt or (len(short) >= 2 and short in intro_txt):
            return False
    return True


def _resolve_encounter(world, enc, present):
    """将模板里的 {actor} / {place} 占位符绑定到具体在场 NPC 与地点。"""
    out = dict(enc)
    place = world.here_place()
    actor = ""
    req_actors = enc.get("actors") or []
    if req_actors:
        cands = [a for a in req_actors if a in present]
        if cands:
            actor = cands[int(world.rnd.random() * len(cands))]
    elif present and (enc.get("needs_npc") or "{actor}" in (enc.get("intro") or "")):
        actor = present[int(world.rnd.random() * len(present))]
    out["_actor"] = actor
    out["_place"] = place
    out["title"] = str(enc.get("title") or "路遇奇事").format(actor=actor, place=place)
    out["intro"] = str(enc.get("intro") or "").format(actor=actor, place=place)
    choices = []
    for ch in enc.get("choices") or []:
        c = dict(ch)
        c["label"] = str(ch.get("label") or "").format(actor=actor, place=place)
        c["outcome"] = str(ch.get("outcome") or "").format(actor=actor, place=place)
        choices.append(c)
    out["choices"] = choices
    return out


def trigger_encounter(world, chance=0.10, cooldown=60, force=False):
    """按概率与冷却抽取一条符合当前情境的 L3 玩家奇遇，无合适则返回 None。"""
    bank = ENCOUNTER_BANK or reload_encounters()
    if not bank:
        return None
    last = world.d.get(LAST_KEY)
    if not force and last is not None and (world.minutes - int(last)) < cooldown:
        return None
    if not force and world.rnd.random() >= chance:
        return None

    place = world.here_place()
    cat = world._cat_of(place) if hasattr(world, "_cat_of") else "other"
    hour = (world.minutes % 1440) // 60
    cal = world.calendar() if hasattr(world, "calendar") else {}
    season = cal.get("season_key", "spring")
    weather = (world.weather() if hasattr(world, "weather") else {}).get("code", "clear")
    present = [n for n in world.actors_in(awake_only=True) if n != world.player]

    cands = [
        e for e in bank
        if _matches_encounter(world, e, place, cat, hour, season, weather, present)
    ]
    if not cands:
        return None

    recent = set(world.d.get(RECENT_KEY) or [])
    fresh = [e for e in cands if e.get("id") not in recent]
    if fresh:
        cands = fresh

    # 优先有专属地点/角色/天气/季节匹配的奇遇，让玩家更常碰到贴合当下的事件
    specific = [e for e in cands if e.get("places") or e.get("actors") or e.get("weathers") or e.get("seasons")]
    if specific and world.rnd.random() < 0.70:
        pool = specific
    else:
        pool = cands

    pick = pool[int(world.rnd.random() * len(pool))]
    world.d[LAST_KEY] = world.minutes
    rec_list = list(world.d.get(RECENT_KEY) or [])
    if pick.get("id"):
        rec_list.append(pick["id"])
        world.d[RECENT_KEY] = rec_list[-30:]
    return _resolve_encounter(world, pick, present)


def check_choice_available(world, enc, choice):
    """检查选项前置条件（文钱/体力/灵力），返回 (ok, reason)。"""
    me = world.actor(world.player) or {}
    coins_cost = int(choice.get("coins_cost", 0))
    if coins_cost > 0 and int(me.get("coins", 0)) < coins_cost:
        return False, "文钱不足（需要 %d 文，当前 %d 文）" % (coins_cost, int(me.get("coins", 0)))
    body_cost = int(choice.get("body_cost", 0))
    if body_cost > 0 and int(me.get("body", 0)) < body_cost:
        return False, "体力不足（需要 %d，当前 %d）" % (body_cost, int(me.get("body", 0)))
    spirit_cost = int(choice.get("spirit_cost", 0))
    if spirit_cost > 0 and int(me.get("spirit", 0)) < spirit_cost:
        return False, "灵力不足（需要 %d，当前 %d）" % (spirit_cost, int(me.get("spirit", 0)))
    return True, ""


def resolve_choice(world, enc, choice_idx):
    """结算玩家所选奇遇选项，返回 (ok, outcome_text, applied_notes)。"""
    choices = enc.get("choices") or []
    if not (0 <= choice_idx < len(choices)):
        return False, "无效的选项。", []
    ch = choices[choice_idx]
    ok, reason = check_choice_available(world, enc, ch)
    if not ok:
        return False, reason, []

    notes = []
    coins_cost = int(ch.get("coins_cost", 0))
    if coins_cost > 0:
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -coins_cost}, source="encounter")
        notes.append("文钱 -%d" % coins_cost)
    body_cost = int(ch.get("body_cost", 0))
    if body_cost > 0:
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -body_cost}, source="encounter")
        notes.append("体力 -%d" % body_cost)
    spirit_cost = int(ch.get("spirit_cost", 0))
    if spirit_cost > 0:
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "spirit", "delta": -spirit_cost}, source="encounter")
        notes.append("灵力 -%d" % spirit_cost)

    actor = enc.get("_actor") or ""
    place = enc.get("_place") or world.here_place()
    region = effects_mod.region_of_place(place)
    for eff in ch.get("effects") or []:
        e = dict(eff)
        kind = e.get("kind")
        if kind in ("rel", "rel_tag"):
            if e.get("target") == "{actor}":
                if not actor:
                    continue
                e["target"] = actor
            if not e.get("actor"):
                e["actor"] = world.player
        elif kind == "region" and e.get("region") == "{region}":
            e["region"] = region
        elif kind == "faction" and e.get("faction") == "{region}":
            e["faction"] = region
        effects_mod.apply_effect(world, e, source="encounter")
        if kind == "stat":
            lbl = {"coins": "文钱", "body": "体力", "spirit": "灵力", "mood": "心情",
                   "satiety": "饱食", "drunk": "醉意"}.get(e.get("stat"), e.get("stat"))
            dv = int(e.get("delta", 0))
            if dv:
                notes.append("%s %+d" % (lbl, dv))
        elif kind == "rel" and e.get("target"):
            aff = int(e.get("affinity", 0))
            tr = int(e.get("trust", 0))
            parts = []
            if aff:
                parts.append("好感%+d" % aff)
            if tr:
                parts.append("信赖%+d" % tr)
            if parts:
                notes.append("%s %s" % (e["target"], "/".join(parts)))
        elif kind == "flag" and e.get("name"):
            dv = int(e.get("delta", 0))
            if dv:
                notes.append("%s %+d" % (e["name"], dv))

    outcome = ch.get("outcome") or "这件事告一段落。"
    world.add_fact("【奇遇·%s】%s" % (enc.get("title", "路遇"), outcome),
                   visible=0.5, kind="encounter")
    return True, outcome, notes
