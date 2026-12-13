# -*- coding: utf-8 -*-
"""play/core/species.py —— 东方幻想乡种族特性与环境交互规则（基于《东方求闻史纪》等一设）。

设计目标：
1. 轻量氛围向、贴合东方正典，不搞传统 RPG 数值膨胀，但让不同种族在作息、移动、
   饮食、酒量、天气/月相/流水反应与 GM 叙事中呈现出真实可感的差异；
2. 特别补齐原世界数据中遗漏的典型特性：
   - 吸血鬼（蕾米莉亚/芙兰朵露）：昼伏夜出、畏惧日光（绯雾或阳伞可遮蔽）、畏惧流水
     （三途川/玄武涧/九天瀑布/间歇泉/中有之道，以及户外雨幕；雾之湖属静水不在此列）；
   - 鬼族（萃香/勇仪/残无）：千杯不醉、微醺区间极宽、饮酒回灵增心情、忌炒豆；
   - 妖精：自然化身、零饥饿、极速恢复、天生飞行；
   - 幽灵/亡灵/骚灵/怨灵：非生者不饥（西行寺幽幽子大胃王例外）、酒量较耐、夜间灵力更旺；
   - 人偶/付丧神/埴轮：器物之身不饥、受人气繁盛滋养；
   - 神明：以区域繁盛/香火为灵力源泉，不限博丽/守矢神社；
   - 天狗：疾风高速飞行（射命丸文/姬海棠果/饭纲丸龙/犬走椛）；
   - 河童/人鱼：亲水体质，水岸与雨天灵力心情双增；
   - 蓬莱人（妹红/辉夜/永琳）：不老不死，体力自愈快、战中豁免带伤掉残机；
   - 半白泽/狼女（慧音/影狼）：满月之夜触发白泽态/月狼狂气，灵力与战斗气势提升；
   - 妖怪魔法使（爱丽丝/帕秋莉/圣白莲/成美）：舍食魔法不饥、魔力自回（人类魔理沙保留饮食但骑扫帚会飞）；
   - 觉（古明地觉）：读心之眼，状态卡可感知同房者心绪；
   - 飞行与瞬移：全幻想乡除少数普通人类/弱小角色外普遍会飞，八云紫/丰姬/隐岐奈等具备瞬移。
"""

from core import scene as scene_mod

# 原数据中缺失 race 的 6 位角色补全
RACE_FALLBACK = {
    "蕾拉·普莉兹姆利巴": "人类",
    "魂魄妖忌": "人类与幽灵的混血",
    "因幡天为": "妖怪兔",
    "无名的读书妖怪": "妖怪",
    "大鲶鱼": "妖怪",
    "嫦娥": "月人",
}

# 明确不会飞行的少数角色（普通村人/外界人类等；其余幻想乡居民普遍具备浮空或飞行能力）
NON_FLYERS = {
    "稗田阿求",
    "本居小铃",
    "森近霖之助",
    "宇佐见堇子",
    "蕾拉·普莉兹姆利巴",
    "少名针妙丸",
}

# 具备空间移动/隙间/门户等瞬移能力的角色
TELEPORTERS = {
    "八云紫",
    "绵月丰姬",
    "摩多罗隐岐奈",
}

# 蓬莱人（服下蓬莱之药的不老不死存在）
HOURAI_ACTORS = {
    "藤原妹红",
    "蓬莱山辉夜",
    "八意永琳",
}

# 虽属亡灵/非人却依旧爱吃、会饿的大胃王
BIG_EATER_ACTORS = {
    "西行寺幽幽子",
}

# 睁着第三只眼、具备读心能力的觉（古明地恋已闭眼，不列入）
MIND_READERS = {
    "古明地觉",
}

# 天狗移动速度加成（幻想乡最速）
TENGU_SPEED = {
    "射命丸文": 1.7,
    "姬海棠果": 1.6,
    "饭纲丸龙": 1.6,
    "犬走椛": 1.35,
}

# 吸血鬼畏惧的「流水」地点与子区域（《东方求闻史纪》：流水不可越，雨亦属流水；雾之湖为静水不计）
RUNNING_WATER_PLACES = {
    "三途川",
    "九天瀑布",
    "玄武涧",
    "间歇泉",
    "中有之道",
}
RUNNING_WATER_SUBS = (
    "瀑布", "溪谷", "河岸", "渡口", "渡船", "泉边", "温泉",
)

# 静水地点（河童/人鱼亲水，但吸血鬼不怕静水）
STILL_WATER_PLACES = {
    "雾之湖",
}

# 遮阳/挡雨器具关键词
PARASOL_KEYWORDS = ("阳伞", "红伞", "遮阳伞", "油纸伞", "伞")


def resolve_race(name, actor=None):
    """获取角色的规范种族文本（补全原数据空缺）。"""
    a = actor or {}
    r = str(a.get("race") or "").strip()
    if r:
        return r
    return RACE_FALLBACK.get(str(name or ""), "")


def is_indoor(place, sub):
    """借助 core.scene 主题判定当前子区域是否为室内（遮蔽阳光与雨水）。"""
    theme = scene_mod.classify_theme(place, sub)
    return bool((theme or {}).get("indoor", False))


def is_running_water(place, sub=""):
    """判定该处是否属于流动水域（河流、瀑布、溪谷、间歇泉等；雾之湖属静水返回 False）。"""
    p = str(place or "")
    s = str(sub or "")
    if p in STILL_WATER_PLACES:
        return False
    if p in RUNNING_WATER_PLACES:
        return True
    return any(k in s for k in RUNNING_WATER_SUBS)


def is_water_spot(place, sub=""):
    """判定该处是否为水景（流水或静水，供河童/人鱼亲水加成使用）。"""
    p = str(place or "")
    if p in STILL_WATER_PLACES or is_running_water(p, sub):
        return True
    theme = scene_mod.classify_theme(p, sub)
    return (theme or {}).get("id") == "water"


def has_parasol(actor):
    """检查角色背包中是否携带阳伞/雨伞等遮蔽物。"""
    if not isinstance(actor, dict):
        return False
    for it in (actor.get("items") or []):
        lbl = str((it or {}).get("label") or "")
        if any(k in lbl for k in PARASOL_KEYWORDS):
            return True
    return False


def is_full_moon_night(world, at=None):
    """是否为满月之夜（18:00–05:59 且月相为满月）。"""
    if world is None or not hasattr(world, "calendar"):
        return False
    cal = world.calendar(at)
    hh = int(cal.get("hh", 12))
    return cal.get("moon_key") == "full" and (hh >= 18 or hh < 6)


def _weather_code(world, at=None):
    if world is None or not hasattr(world, "weather"):
        return "clear"
    return str((world.weather(at) or {}).get("code") or "clear")


def _hour_of(world, at=None):
    if at is not None:
        return (int(at) % 1440) // 60
    if world is not None and hasattr(world, "fmt"):
        return int(world.fmt()[1])
    return 12


def classify_species(name, actor=None):
    """把 139 名角色归纳到东方种族特性原型，返回完整特性字典。"""
    nm = str(name or "")
    a = actor or {}
    race = resolve_race(nm, a)
    job = str(a.get("job") or "")
    ab = str(a.get("ability") or "")
    text = "%s %s" % (race, job)

    prof = {
        "key": "human",
        "label": race or "人类",
        "nocturnal": False,
        "fear_sunlight": False,
        "fear_running_water": False,
        "water_affinity": False,
        "can_fly": nm not in NON_FLYERS,
        "can_teleport": nm in TELEPORTERS or ("瞬移" in ab) or ("瞬间移动" in ab),
        "speed": 1.0,
        "satiety_decay": 1,         # 每小时饱食自然消耗（0=无需进食，1=正常）
        "body_decay": 2,            # 醒着每小时体力自然消耗
        "sleep_body_regen": 6,      # 睡眠每小时体力恢复
        "drunk_gain_mul": 1.0,      # 饮酒涨醉意倍率
        "drunk_sober_rate": 2,      # 每小时醒酒速度
        "drunk_sweet_spot": (20, 55),
        "drunk_misstep_threshold": 70,
        "night_spirit_bonus": 0,    # 夜间（19:00-05:59）每小时额外灵力
        "outdoor_spirit_bonus": 0,  # 室外自然灵力恢复
        "faith_spirit": False,      # 神明信仰灵力联动
        "hourai": nm in HOURAI_ACTORS,
        "full_moon_form": "",       # 满月变身名（白泽 / 狼女）
        "mind_read": nm in MIND_READERS,
        "weakness_note": "",
    }

    if "吸血鬼" in race:
        prof.update({
            "key": "vampire",
            "label": "吸血鬼",
            "nocturnal": True,
            "fear_sunlight": True,
            "fear_running_water": True,
            "body_decay": 1,
            "sleep_body_regen": 8,
            "night_spirit_bonus": 2,
            "drunk_gain_mul": 0.8,
            "weakness_note": "畏日光与流水（含雨幕），晴日/雨天外出须撑阳伞或避于绯雾之下",
        })
    elif ("鬼" in race and "天邪鬼" not in race and "牛鬼" not in race) or race in ("鬼", "人鬼"):
        prof.update({
            "key": "oni",
            "label": race or "鬼",
            "body_decay": 1,
            "sleep_body_regen": 8,
            "drunk_gain_mul": 0.35,
            "drunk_sober_rate": 3,
            "drunk_sweet_spot": (15, 85),
            "drunk_misstep_threshold": 95,
            "night_spirit_bonus": 1,
            "weakness_note": "千杯不醉、越饮越畅；唯独忌讳炒豆",
        })
    elif "妖精" in race:
        prof.update({
            "key": "fairy",
            "label": "妖精",
            "satiety_decay": 0,
            "body_decay": 1,
            "sleep_body_regen": 12,
            "outdoor_spirit_bonus": 1,
            "weakness_note": "自然化身，恢复极快，不惧饥寒",
        })
    elif any(k in race for k in ("亡灵", "幽灵", "骚灵", "船幽灵", "怨灵", "水子之灵")) and "混血" not in race:
        prof.update({
            "key": "ghost",
            "label": race,
            "satiety_decay": 1 if nm in BIG_EATER_ACTORS else 0,
            "body_decay": 1,
            "sleep_body_regen": 8,
            "drunk_gain_mul": 0.5,
            "night_spirit_bonus": 1,
            "weakness_note": "大胃王亡灵，唯独对美食念念不忘" if nm in BIG_EATER_ACTORS else "非生者之躯，不饥不寒",
        })
    elif any(k in race for k in ("人偶", "付丧神", "埴轮", "伞妖", "面灵气")):
        prof.update({
            "key": "tsukumogami",
            "label": race,
            "satiety_decay": 0,
            "body_decay": 1,
            "drunk_gain_mul": 0.5,
            "weakness_note": "器物化形，无需五谷，喜人气与细心爱护",
        })
    elif any(k in race for k in ("神明", "神灵", "之神", "厄神", "疫病神", "贫穷神", "秘神", "猿神", "女神", "道祖神", "古神人")):
        prof.update({
            "key": "god",
            "label": race,
            "satiety_decay": 0,
            "body_decay": 1,
            "faith_spirit": True,
            "weakness_note": "信仰即灵力，身处繁盛香火之地灵气充盈",
        })
    elif "天狗" in race:
        prof.update({
            "key": "tengu",
            "label": race,
            "speed": TENGU_SPEED.get(nm, 1.5),
            "body_decay": 1,
            "outdoor_spirit_bonus": 1,
            "weakness_note": "疾风迅捷，穿行山野如履平地",
        })
    elif any(k in race for k in ("河童", "人鱼")):
        prof.update({
            "key": "kappa_mermaid",
            "label": race,
            "water_affinity": True,
            "body_decay": 1,
            "weakness_note": "亲水体质，水岸与细雨中格外精神",
        })
    elif "半白泽" in race:
        prof.update({
            "key": "half_hakutaku",
            "label": "半白泽",
            "full_moon_form": "白泽态",
            "weakness_note": "满月之夜化为白泽，灵力与气势大涨",
        })
    elif "狼女" in race:
        prof.update({
            "key": "werewolf",
            "label": "狼女",
            "body_decay": 1,
            "night_spirit_bonus": 1,
            "full_moon_form": "满月狼态",
            "weakness_note": "满月之夜狼性觉醒，力气与灵气倍增",
        })
    elif ("魔法使" in race or "魔女" in race) and "人类" not in race:
        prof.update({
            "key": "youkai_magician",
            "label": race,
            "satiety_decay": 0,
            "body_decay": 1,
            "outdoor_spirit_bonus": 1,
            "weakness_note": "修习舍食魔法，不必进食，以魔力维生",
        })
    elif "觉" in race:
        prof.update({
            "key": "satori",
            "label": "觉",
            "body_decay": 1,
            "night_spirit_bonus": 1,
            "weakness_note": "第三只眼能洞悉旁人表层心绪" if nm in MIND_READERS else "紧闭第三只眼，凭无意识随性漫游",
        })
    elif race and not any(k in race for k in ("人类", "女高中生")):
        # 其余妖怪/妖兽/月人/仙人/天人/死神/阎魔等
        prof.update({
            "key": "youkai",
            "label": race,
            "body_decay": 1,
            "night_spirit_bonus": 1 if any(k in race for k in ("妖", "夜", "虫", "蜘蛛", "猫", "狐", "狸", "鼠", "鵺", "僵尸", "鬼", "丑女", "魑魅")) else 0,
        })

    # 叠加蓬莱人特性（藤原妹红 / 蓬莱山辉夜 / 八意永琳）
    if prof["hourai"]:
        prof["sleep_body_regen"] = max(prof["sleep_body_regen"], 12)
        prof["body_decay"] = 1
        note = "蓬莱之躯不老不死，伤疲自愈极快"
        prof["weakness_note"] = (prof["weakness_note"] + "；" + note) if prof["weakness_note"] else note

    return prof


def vampire_hazard(world, actor, name="", at=None, place=None, sub=None):
    """评估吸血鬼在指定时空是否遭受日光或流水（含雨幕）影响。"""
    prof = classify_species(name, actor)
    res = {"sunlight": 0, "running_water": 0, "rain": 0, "parasol": False, "reasons": []}
    if not (prof["fear_sunlight"] or prof["fear_running_water"]):
        return res

    a = actor or {}
    p = place if place is not None else a.get("place")
    s = sub if sub is not None else a.get("sub")
    indoor = is_indoor(p, s)
    wcode = _weather_code(world, at)
    hh = _hour_of(world, at)
    parasol = has_parasol(a)
    res["parasol"] = parasol

    # 1. 流水（河流、瀑布、溪谷、间歇泉等；雾之湖属静水不触发）
    if prof["fear_running_water"] and is_running_water(p, s):
        res["running_water"] = 2
        res["reasons"].append("身处流水之畔，吸血鬼颇感不适与虚弱")

    # 2. 雨天户外（东方一设：雨亦属流水，撑伞可大幅缓和）
    if prof["fear_running_water"] and not indoor and wcode == "rain":
        if parasol:
            res["rain"] = 1
            res["reasons"].append("细雨属流水，幸好撑着伞挡住大半雨丝")
        else:
            res["rain"] = 2
            res["reasons"].append("户外雨幕如流水倾泻，吸血鬼浑身发沉")

    # 3. 阳光（06:00-17:59 户外，非绯雾/雨/雪；晴天最强，阴天较轻；撑阳伞可遮蔽）
    if prof["fear_sunlight"] and not indoor and 6 <= hh < 18:
        if wcode == "scarlet_mist":
            res["reasons"].append("异象绯雾遮天蔽日，吸血鬼在白昼也能自在行动")
        elif wcode in ("clear", "cloudy", "mist"):
            if parasol:
                res["sunlight"] = 1 if wcode == "clear" else 0
                if wcode == "clear":
                    res["reasons"].append("正午日光刺眼，撑着阳伞勉强遮住烈日")
            else:
                res["sunlight"] = 2 if wcode == "clear" else 1
                if wcode == "clear":
                    res["reasons"].append("白昼烈日直射，吸血鬼体力与精神迅速流失")
                else:
                    res["reasons"].append("天光虽有云雾遮掩，白昼户外仍令吸血鬼有些不适")

    return res


def is_asleep(actor, minutes, name=""):
    """按角色自身作息窗口判断此刻是否处于睡眠时段（不再用 23:00-06:00 覆盖夜行种）。"""
    a = actor or {}
    sl = a.get("sleep")
    if not sl or len(sl) < 2:
        prof = classify_species(name, a)
        sl = [360, 780] if prof["nocturnal"] else [1380, 360]
    s, e = int(sl[0]) % 1440, int(sl[1]) % 1440
    m = int(minutes) % 1440
    return (s <= m or m < e) if s > e else (s <= m < e)


def species_drink_effects(name, actor, base_drunk=12):
    """按种族返回饮酒时的 (醉意增量, 心情额外加成, 灵力额外加成, 简短注记)。"""
    prof = classify_species(name, actor)
    drunk_dv = max(1, int(round(base_drunk * prof["drunk_gain_mul"])))
    if prof["key"] == "oni":
        return drunk_dv, 2, 3, "鬼族酒豪痛饮一杯，反倒越喝越精神"
    if prof["key"] in ("ghost", "tsukumogami"):
        return drunk_dv, 1, 0, ""
    return drunk_dv, 0, 0, ""


def apply_species_defaults(name, actor):
    """补全角色的种族、飞行/瞬移标签、移动速度与吸血鬼遮阳伞/作息（幂等，可用于旧档迁移与世界构建）。"""
    if not isinstance(actor, dict):
        return actor
    race = resolve_race(name, actor)
    if race and not actor.get("race"):
        actor["race"] = race
    prof = classify_species(name, actor)

    tags = list(actor.get("tags") or [])
    if race and race not in tags:
        tags.insert(0, race)
    if prof["can_fly"] and "飞行" not in tags:
        tags.append("飞行")
    if prof["can_teleport"] and "瞬移" not in tags:
        tags.append("瞬移")
    actor["tags"] = tags

    if prof["speed"] > float(actor.get("speed") or 1.0):
        actor["speed"] = prof["speed"]

    # 吸血鬼若没有设置白天作息，补上昼伏夜出窗口；蕾米莉亚默认随身带阳伞
    if prof["key"] == "vampire":
        if not actor.get("sleep") or actor.get("sleep") == [1380, 360]:
            actor["sleep"] = [360, 780]
        if name == "蕾米莉亚·斯卡蕾特" and not has_parasol(actor):
            actor.setdefault("items", []).append({
                "label": "绯红阳伞", "kind": "tool", "consumable": False,
                "state": {"note": "遮蔽日光与细雨"},
            })

    return actor


def species_status_hints(world, name, actor):
    """生成给状态卡与 GM 看的当前种族状态提示（0~2 条简短中文）。"""
    a = actor or {}
    prof = classify_species(name, a)
    hints = []

    # 1. 吸血鬼日光 / 流水 / 雨幕提示
    if prof["key"] == "vampire":
        haz = vampire_hazard(world, a, name=name)
        hints.extend(haz["reasons"][:2])
        hh = _hour_of(world)
        if (hh >= 19 or hh < 5) and not haz["running_water"] and haz["rain"] < 2:
            hints.append("夜幕降临，正是吸血鬼精力最充沛的时刻")

    # 2. 半白泽 / 狼女 满月变身
    if prof["full_moon_form"] and is_full_moon_night(world):
        if prof["key"] == "half_hakutaku":
            hints.append("满月高悬，你已化为白泽态（灵力与威势大增）")
        else:
            hints.append("满月高悬，狼女血脉躁动（力量与灵气倍增）")

    # 3. 河童 / 人鱼 亲水
    if prof["water_affinity"]:
        wcode = _weather_code(world)
        if is_water_spot(a.get("place"), a.get("sub")) or (wcode == "rain" and not is_indoor(a.get("place"), a.get("sub"))):
            hints.append("水汽润泽，%s身处水边或雨中格外精神" % prof["label"])

    # 4. 鬼族豪饮
    if prof["key"] == "oni":
        drunk = int(a.get("drunk", 0))
        if drunk >= 15:
            hints.append("鬼族千杯不醉，这点酒意正好助兴")

    # 5. 蓬莱人
    if prof["hourai"] and int(a.get("body", 100)) < 40:
        hints.append("蓬莱之躯正在飞快自愈疲惫与伤势")

    # 6. 觉读心（仅玩家为古明地觉且同房有醒着的人时）
    if prof["mind_read"] and world is not None and name == getattr(world, "player", ""):
        here = [n for n in world.actors_in(awake_only=True) if n != name]
        if here:
            moods = []
            for n in here[:3]:
                oa = world.actor(n) or {}
                m = int(oa.get("mood", 0))
                tag = "心情颇佳" if m >= 15 else ("有些烦闷" if m <= -15 else "心绪平静")
                moods.append("%s(%s)" % (n, tag))
            hints.append("读心感知：" + "、".join(moods))

    return hints[:2]


def npc_species_tag(world, name, actor):
    """给状态卡「同房间里」展示的简短种族标签（如 吸血鬼 / 鸦天狗 / 半白泽·白泽态）。"""
    import re
    prof = classify_species(name, actor)
    lbl = prof["label"] or resolve_race(name, actor) or "居民"
    lbl = re.sub(r"\s*[（(][^)）]*[)）]\s*", "", lbl).strip() or "居民"
    if prof["full_moon_form"] and is_full_moon_night(world):
        return "%s·%s" % (lbl, prof["full_moon_form"])
    if prof["hourai"] and "蓬莱" not in lbl:
        return "%s·蓬莱人" % lbl
    return lbl
