# -*- coding: utf-8 -*-
"""play/core/events.py —— 幻想乡日常事件库与触发逻辑（JSON 外置 + 多维分层抽取）。

设计原则：
1. 时段自洽：每条事件带 time 标签（any/morning/day/afternoon/evening/night），
   不会在半夜触发「理了一上午书」或「等孩子下课」。
2. 叙事与状态一致：凡涉及双人关系变动（aff/feud）的事件必含 {o} 占位符，
   对象按当前关系倾向筛选（友好事件优先熟人/避开宿敌，争执事件避开挚友）。
3. 多维混合抽取：角色专属（防 OOC）+ 季节/天气/月相 + 全图 44 地点专属 + 类别通用兜底。
4. 近期去重冷却：同一事件短时间内不重复刷屏。
5. 数据外置：优先从 play/data/events/*.json 加载，支持 PyInstaller _MEIPASS。
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(os.path.dirname(HERE), "data", "events")


def _ev(text, vis=0.35, flags=None, act=None, time="any", rel="any", places=None):
    d = {
        "text": text,
        "vis": float(vis),
        "flags": dict(flags or {}),
        "act": tuple(act) if isinstance(act, (list, tuple)) and act else None,
        "time": time or "any",
        "rel": rel or "any",
    }
    if places:
        d["places"] = list(places)
    return d


def _normalize_ev(raw):
    if isinstance(raw, dict):
        return _ev(
            raw.get("text", ""),
            vis=raw.get("vis", 0.35),
            flags=raw.get("flags"),
            act=raw.get("act"),
            time=raw.get("time", "any"),
            rel=raw.get("rel", "any"),
            places=raw.get("places"),
        )
    return None


def _load_json(filename):
    candidates = [os.path.join(DATA_DIR, filename)]
    base = getattr(sys, "_MEIPASS", "")
    if base:
        candidates.append(os.path.join(base, "data", "events", filename))
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            continue
    return None


def time_matches(tag, hour):
    """检查事件时段标签是否符合当前小时（0..23）。"""
    if not tag or tag == "any":
        return True
    if tag == "morning":
        return 5 <= hour < 12
    if tag == "afternoon":
        return 12 <= hour < 18
    if tag == "day":
        return 6 <= hour < 19
    if tag == "evening":
        return 17 <= hour < 22
    if tag == "night":
        return hour >= 19 or hour < 5
    return True


# ------------------------------------------------------------------ 内置兜底池（JSON 缺失时使用）
_FALLBACK_EVENT_BANK = {
    "other": [
        _ev("{w}找了处背风的石阶安静坐了一会儿，目光落在远处的云影上", 0.25, {}, ("mood", 1), "any"),
        _ev("{w}和路过的{o}停下脚步寒暄了几句，各自打听了些近处的动静才分开", 0.35, {}, ("aff", 1), "day", "friendly"),
    ],
}

EVENT_BANK = {}
PLACE_EVENTS = {}
SEASON_EVENTS = {}
WEATHER_EVENTS = {}
MOON_EVENTS = {}
ACTOR_EVENTS = {}


def _load_dict_of_lists(raw):
    out = {}
    if not isinstance(raw, dict):
        return out
    for k, items in raw.items():
        if not isinstance(items, list):
            continue
        norm = [e for e in (_normalize_ev(x) for x in items) if e and e["text"]]
        if norm:
            out[k] = norm
    return out


def reload_events():
    """从 data/events/*.json 重新加载所有 L1 事件池（原地更新字典以保持外部引用有效）。"""
    cats = _load_dict_of_lists(_load_json("categories.json"))
    if not cats:
        cats = {k: list(v) for k, v in _FALLBACK_EVENT_BANK.items()}
    EVENT_BANK.clear()
    EVENT_BANK.update(cats)

    places = {}
    for fname in ("places_core.json", "places_outer.json"):
        part = _load_dict_of_lists(_load_json(fname))
        for k, v in part.items():
            places.setdefault(k, []).extend(v)
    PLACE_EVENTS.clear()
    PLACE_EVENTS.update(places)

    env = _load_json("environment.json") or {}
    SEASON_EVENTS.clear()
    SEASON_EVENTS.update(_load_dict_of_lists(env.get("seasons")))
    WEATHER_EVENTS.clear()
    WEATHER_EVENTS.update(_load_dict_of_lists(env.get("weathers")))
    MOON_EVENTS.clear()
    MOON_EVENTS.update(_load_dict_of_lists(env.get("moons")))

    actors = {}
    for fname in ("actors.json", "actors_main.json", "actors_extra.json"):
        part = _load_dict_of_lists(_load_json(fname))
        for k, v in part.items():
            actors.setdefault(k, []).extend(v)
    ACTOR_EVENTS.clear()
    ACTOR_EVENTS.update(actors)


reload_events()


def event_counts():
    """返回各层 L1 事件数量统计。"""
    return {
        "categories": sum(len(v) for v in EVENT_BANK.values()),
        "places": sum(len(v) for v in PLACE_EVENTS.values()),
        "seasons": sum(len(v) for v in SEASON_EVENTS.values()),
        "weathers": sum(len(v) for v in WEATHER_EVENTS.values()),
        "moons": sum(len(v) for v in MOON_EVENTS.values()),
        "actors": sum(len(v) for v in ACTOR_EVENTS.values()),
    }


# ------------------------------------------------------------------ 互动文案变体池
# 注意：每档第 0 条保留 test_play.py 断言的关键短语，保证向后兼容。
ROOM_LINES = {
    "close": [
        "{n}在你旁边坐下，顺手把茶推过来，跟你说了几句体己话",
        "{n}自然地凑近半步，压低声音跟你分享起方才听来的趣事",
        "{n}朝你招了招手，顺手分了一小块点心过来，眉眼弯弯地聊起家常",
        "{n}见你在这儿，脚步明显放轻了些，在身旁落座闲谈起来",
    ],
    "friendly": [
        "{n}过来搭话，聊了几句村里最近的事",
        "{n}朝你笑着打了个招呼，顺口问起你今天打算去哪儿逛逛",
        "{n}停在你桌边寒暄了几句，说起路上刚碰见的一件小事",
        "{n}向你挥了挥手，聊了会儿天气与近处的风声",
    ],
    "neutral": [
        "{n}朝你点了个头，没多说什么",
        "{n}瞥了你一眼，礼貌地微微颔首便继续忙手头的事",
        "{n}从你身旁经过，脚步顿了半拍，算是打过照面",
        "{n}看了看你，神色平淡地移开了视线",
    ],
    "cold": [
        "{n}哼了一声，往旁边挪了两步",
        "{n}眉头微不可察地皱了一下，故意把脸转向了另一边",
        "{n}冷淡地扫了你一眼，嘴角压着，明显不想多费口舌",
        "{n}见你也在，手里的动作顿了顿，默不作声地拉开了距离",
    ],
    "hostile": [
        "{n}盯着你看了一会儿，周身隐隐浮起一层戒备的灵压",
        "{n}目光沉沉地盯着你，空气里顿时多了几分剑拔弩张的寒意",
        "{n}冷笑一声，手指微动，显然随时防着你先出手",
    ],
}

DRUNK_ROOM_LINES = [
    "{n}跟你说了两句，你答得有点含糊，自己先笑了",
    "{n}凑过来搭话，你顺着话头接了一句牛头不对马嘴的，惹得对方哭笑不得",
    "{n}闻见你满身酒气，无奈地摇了摇头，嘱咐你早点醒酒",
]

VISIT_LINES = [
    "{a}特地来找{b}，两人寻了个角落说了好一阵话",
    "{a}提着点心串门来找{b}，屋里很快传出轻快的笑声",
    "{a}晃悠过来找{b}消磨时间，两人凑在一处闲聊起来",
    "{a}专程绕路来看{b}，站着聊了几句又意犹未尽地坐了下来",
]

CONTACT_LINES = {
    "close": [
        "{a}和{b}凑在一起低声说了会儿话，神情颇为投机",
        "{a}拉着{b}在檐下聊起了近况，时不时互相打趣两句",
        "{a}和{b}并肩站着闲谈，看起来熟稔得很",
    ],
    "clash_mild": [
        "{a}和{b}因为一点鸡毛蒜皮的小事拌了两句嘴",
        "{a}和{b}话不投机，各自嘟囔着别过头去",
        "{a}和{b}互相呛了两句，气氛一时有些发僵",
    ],
    "clash_hard": [
        "{a}和{b}一照面就冷着脸，谁也没理谁",
        "{a}和{b}隔着半间屋子互相瞪了一眼，空气里隐隐带刺",
        "{a}见{b}也在场，冷哼一声便径直绕开了",
    ],
    "world_clash": [
        "{a}和{b}在{sub}迎面撞上，三言两语就起了口角",
        "{a}和{b}在{sub}旧怨未消，互相冷嘲热讽了半晌",
        "{a}和{b}在{sub}针锋相对地争了几句，引得旁人纷纷侧目",
    ],
}


def pick_other(world, who, names, rel_req="any"):
    """按关系要求在同地点 NPC 里挑选合适的互动对象 {o}。"""
    others = [n for n in names if n != who]
    if not others:
        return None
    if rel_req == "friendly":
        good = [n for n in others if world._rel(who, n) >= 8 and not world._feud(who, n)]
        if not good:
            good = [n for n in others if world._rel(who, n) >= -14 and not world._feud(who, n)]
        pool = good
    elif rel_req == "tense":
        bad = [n for n in others if world._rel(who, n) <= 5]
        if not bad:
            bad = [n for n in others if world._rel(who, n) < 25]
        pool = bad
    else:
        pool = others
    if not pool:
        return None
    return pool[int(world.rnd.random() * len(pool))]


# 纯天气/景物/独处内心感受类关键词：适合作为现场氛围描写，不适合被 NPC 当成「传闻」转述
_NON_RUMOR_AMBIENT_HINTS = (
    "仰望", "铅云", "闷风", "山雨欲来", "空气里", "神思清明", "神清气爽",
    "令人", "心境", "胸口发闷", "闭目养神", "思绪", "什么也不必去想",
    "连呼吸都", "微风拂过", "暖阳", "余晖", "暮色", "晚霞", "独酌",
    "发呆", "打了个盹", "犯起春困",
)


def is_rumorable_text(text):
    """兜底判断一条 ambient 文本是否适合作为传闻转述（兼容旧存档）。"""
    txt = str(text or "").strip()
    if not txt:
        return False
    return not any(k in txt for k in _NON_RUMOR_AMBIENT_HINTS)


def is_rumorable_event(ev):
    """判断一条 L1 事件是否值得被 NPC 当作传闻口口相传。

    双人互动、影响世界变量或涉及金钱交易的事件适合流传；
    来自天气/季节/月相池的独处抒情，或纯景物/内心感受描写只留作现场氛围，不进传闻。
    """
    if not isinstance(ev, dict):
        return False
    txt = str(ev.get("text") or "")
    act = ev.get("act")
    social = ("{o}" in txt) or (bool(act) and act[0] in ("aff", "feud"))
    if social or bool(ev.get("flags")):
        return True
    if ev.get("_source") == "env":
        return False
    if act and act[0] == "coins":
        return True
    return is_rumorable_text(txt)


def select_event(world, place, names, hour):
    """按角色专属 / 季节天气月相 / 地点专属 / 类别通用混合挑选一条事件。"""
    w_info = world.weather() if hasattr(world, "weather") else {"code": "clear", "outdoor": True}
    cal = world.calendar() if hasattr(world, "calendar") else {}
    indoor_bias = not w_info.get("outdoor", True)
    recent = set(getattr(world, "_recent_events", None) or [])

    def _pick(pool, check_place=False):
        if not pool:
            return None
        cands = []
        for e in pool:
            if not time_matches(e.get("time"), hour):
                continue
            if check_place and e.get("places") and place not in e["places"]:
                continue
            needs_other = ("{o}" in e["text"]) or (e.get("act") and e["act"][0] in ("aff", "feud"))
            if needs_other and len(names) < 2:
                continue
            cands.append(e)
        fresh = [e for e in cands if e["text"] not in recent]
        if fresh:
            cands = fresh
        if indoor_bias and cands:
            cozy = [e for e in cands if any(k in e["text"] for k in ("屋", "廊", "茶", "书", "厨", "灯", "厅", "室", "炉", "檐"))]
            if cozy and world.rnd.random() < 0.6:
                cands = cozy
        if not cands:
            return None
        return cands[int(world.rnd.random() * len(cands))]

    # 1. 角色专属日常（28% 概率，命中在场有专属池的 NPC 时绑定 _who 防 OOC）
    actor_cands = [n for n in names if n in ACTOR_EVENTS]
    if actor_cands and world.rnd.random() < 0.28:
        who = actor_cands[int(world.rnd.random() * len(actor_cands))]
        ev = _pick(ACTOR_EVENTS[who], check_place=True)
        if ev:
            out = dict(ev)
            out["_who"] = who
            return out

    # 2. 季节 / 天气 / 月相专属日常（22% 概率）
    env_pool = []
    season_key = cal.get("season_key")
    if season_key and season_key in SEASON_EVENTS:
        env_pool.extend(SEASON_EVENTS[season_key])
    weather_code = w_info.get("code")
    if weather_code and weather_code in WEATHER_EVENTS:
        env_pool.extend(WEATHER_EVENTS[weather_code])
    moon_key = cal.get("moon_key")
    if moon_key in MOON_EVENTS and (hour >= 19 or hour < 5):
        env_pool.extend(MOON_EVENTS[moon_key])
    if env_pool and world.rnd.random() < 0.22:
        ev = _pick(env_pool)
        if ev:
            out = dict(ev)
            out["_source"] = "env"
            return out

    # 3. 地点专属池 + 类别通用池混合抽取
    place_pool = PLACE_EVENTS.get(place) or []
    cat_pool = EVENT_BANK.get(world._cat_of(place)) or EVENT_BANK.get("other") or []
    if place_pool and world.rnd.random() < 0.65:
        primary, fallback = place_pool, cat_pool
    else:
        primary, fallback = cat_pool, place_pool
    return _pick(primary) or _pick(fallback)
