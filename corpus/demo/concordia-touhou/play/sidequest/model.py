# -*- coding: utf-8 -*-
"""sidequest/model.py —— 支线模板的读取、校验、视角反转、多阶段推进与结算。

支持两类支线（scale）：
- minor（小支线）：单场日常插曲；
- major（大支线）：包含 2..N 阶段（stages）的连续事件，带进度记录与世界影响。

支持角色视角适配（resolve）：
- 第三者视角（third）：受委托人所托，对阵 enemy；
- 当事人视角（giver）：玩家本人即委托人，亲自迎战 enemy；
- 反方视角反转（enemy）：玩家本人即原对手，身份反转迎战原委托人 giver；
- 自指特例（giver == enemy == player）：优先走 self_alt 替补对手，否则过滤不可接。
"""

import json
import os
import sys

from combat import engine
from core import effects as effects_mod
from core import events as events_mod
from core import situations as situations_mod
from sidequest import nature as nature_mod

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates.json")
ARCS_DIR = os.path.join(HERE, "arcs")
STATE_KEY = "battles"            # 打到世界里的支线记录
LAST_KEY = "last_encounter"      # 上次随机遭遇的分钟数
PROGRESS_KEY = "quest_progress"  # 大支线阶段进度 {quest_id: stage_idx}
COOLDOWN_KEY = "quest_cooldown"  # 小支线同日冷却 {quest_id: day}
ACTIVE_KEY = "active_quests"     # 已触发/进行中的支线 {quest_id: {"started_at": m, "cause": str}}
NEXT_STAGE_KEY = "quest_stage_ready"  # 大支线幕间蛰伏 {quest_id: {"ready_after": m, "stage_idx": n}}
ROUTES_KEY = "quest_routes"      # 大支线分支路线与隐式风格 {quest_id: {...}}
ENDINGS_KEY = "quest_endings"    # 已达成的支线结局徽章 {quest_id: {"id", "title", "badge", ...}}
SPAR_COUNT_KEY = "daily_battle_enemy"  # 当日同对手交手次数 {"day:enemy": n}
SIDE_KEY = "quest_sides"               # 第三者站队选择 {quest_id: "giver" | "enemy"}
MAX_ACTIVE_QUESTS = 5
MAX_ACTIVE_MAJOR = 3
SCALES = ("minor", "major")
SCALE_LABELS = {"minor": "小支线", "major": "大支线"}
ROLE_LABELS = {
    "third": "",
    "third_side_enemy": "声援反方",
    "giver": "当事人视角",
    "enemy": "反方反转",
    "self_alt": "特别试炼",
}
STYLE_LABELS = {"peace": "调停倾向", "martial": "激斗倾向", "balanced": "刚柔并济"}

_TEMPLATE_CACHE = None


def _paths():
    """源码在 sidequest/，打包后在 _MEIPASS/sidequest/。"""
    yield TEMPLATES
    base = getattr(sys, "_MEIPASS", "")
    if base:
        yield os.path.join(base, "sidequest", "templates.json")


def _arc_dirs():
    yield ARCS_DIR
    base = getattr(sys, "_MEIPASS", "")
    if base:
        yield os.path.join(base, "sidequest", "arcs")


def reload_templates():
    global _TEMPLATE_CACHE
    _TEMPLATE_CACHE = None
    return load()


def load():
    global _TEMPLATE_CACHE
    if _TEMPLATE_CACHE is not None:
        return list(_TEMPLATE_CACHE)
    items = []
    seen = set()
    for path in _paths():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for t in (data.get("templates") or []):
                tid = t.get("id")
                if tid and tid not in seen:
                    seen.add(tid)
                    items.append(t)
            break
        except (OSError, ValueError):
            continue
    for adir in _arc_dirs():
        if not os.path.isdir(adir):
            continue
        for fname in sorted(os.listdir(adir)):
            if not fname.endswith(".json"):
                continue
            fpath = os.path.join(adir, fname)
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                chunk = data.get("templates") if isinstance(data, dict) else data
                for t in (chunk or []):
                    tid = t.get("id")
                    if tid and tid not in seen:
                        seen.add(tid)
                        items.append(t)
            except (OSError, ValueError):
                continue
        break
    _TEMPLATE_CACHE = items
    return list(_TEMPLATE_CACHE)


def scale_of(tpl):
    s = (tpl or {}).get("scale") or ("major" if (tpl or {}).get("stages") else "minor")
    return s if s in SCALES else "minor"


def progress(world, tpl):
    """返回 (当前阶段索引, 总阶段数)。小支线恒为 (0, 1)。"""
    stages = (tpl or {}).get("stages") or []
    total = len(stages) if stages else 1
    if world is None or not stages:
        return 0, total
    qid = tpl.get("id") or ""
    idx = int((world.d.get(PROGRESS_KEY) or {}).get(qid, 0))
    return max(0, min(total, idx)), total


def is_completed(world, tpl):
    if scale_of(tpl) != "major":
        return False
    idx, total = progress(world, tpl)
    return idx >= total


def _validate_stage(tag, st, actors, places, problems):
    for field in ("giver", "place", "enemy"):
        if not st.get(field):
            problems.append("%s：缺 %s" % (tag, field))
    if st.get("giver") and st["giver"] not in actors:
        problems.append("%s：giver「%s」不在世界里" % (tag, st["giver"]))
    if st.get("enemy") and st["enemy"] not in actors:
        problems.append("%s：enemy「%s」不在世界里" % (tag, st["enemy"]))
    if st.get("place") and st["place"] not in places:
        problems.append("%s：place「%s」不在世界里" % (tag, st["place"]))
    alt = st.get("self_alt")
    if isinstance(alt, dict) and alt.get("enemy") and alt["enemy"] not in actors:
        problems.append("%s：self_alt.enemy「%s」不在世界里" % (tag, alt["enemy"]))
    if st.get("nature") not in nature_mod.NATURES:
        problems.append("%s：nature「%s」不认识" % (tag, st.get("nature")))
    hp = st.get("enemy_hp")
    if not isinstance(hp, (int, float)) or not 30 <= hp <= 300:
        problems.append("%s：enemy_hp 应在 30..300" % tag)
    bombs = st.get("bombs")
    if not isinstance(bombs, int) or not 0 <= bombs <= 5:
        problems.append("%s：bombs 应在 0..5" % tag)
    phases = st.get("phases")
    if not isinstance(phases, list) or not 1 <= len(phases) <= 4:
        problems.append("%s：phases 应为 1..4 段" % tag)
        return
    for j, ph in enumerate(phases):
        kind = ph.get("kind")
        if kind not in engine.KINDS:
            problems.append("%s 第%d段：kind「%s」不认识" % (tag, j + 1, kind))
        if not 2 <= float(ph.get("duration", 0)) <= 30:
            problems.append("%s 第%d段：duration 应在 2..30" % (tag, j + 1))
        if not 0.1 <= float(ph.get("interval", 0)) <= 2:
            problems.append("%s 第%d段：interval 应在 0.1..2" % (tag, j + 1))
        if not 1 <= int(ph.get("n", 0)) <= 40:
            problems.append("%s 第%d段：n 应在 1..40" % (tag, j + 1))
        if not 40 <= float(ph.get("speed", 0)) <= 300:
            problems.append("%s 第%d段：speed 应在 40..300" % (tag, j + 1))


def route_state(world, qid):
    """获取或初始化指定大支线的路线与隐式风格状态。"""
    if world is None or not qid:
        return {
            "route": "main", "route_label": "", "choices": [],
            "peace_count": 0, "fight_count": 0,
            "ending": "", "ending_title": "", "pending_branch": None,
        }
    store = world.d.setdefault(ROUTES_KEY, {})
    st = store.get(qid)
    if not isinstance(st, dict):
        st = {
            "route": "main", "route_label": "", "choices": [],
            "peace_count": 0, "fight_count": 0,
            "ending": "", "ending_title": "", "pending_branch": None,
        }
        store[qid] = st
    else:
        st.setdefault("route", "main")
        st.setdefault("route_label", "")
        st.setdefault("choices", [])
        st.setdefault("peace_count", 0)
        st.setdefault("fight_count", 0)
        st.setdefault("ending", "")
        st.setdefault("ending_title", "")
        st.setdefault("pending_branch", None)
    return st


def playstyle_of(world, qid):
    """根据该条大支线中和平调停与弹幕交手的比例，判定隐式玩法倾向。"""
    st = route_state(world, qid)
    pc = int(st.get("peace_count", 0) or 0)
    fc = int(st.get("fight_count", 0) or 0)
    if pc >= 2 and pc >= fc + 1:
        return "peace"
    if fc >= 2 and fc >= pc + 1:
        return "martial"
    return "balanced"


def branch_point(world, tpl, stage_idx=None):
    """返回指定幕（或 pending_branch 指向幕）的剧情分歧点及各选项可用状态。"""
    if world is None or not tpl:
        return None
    qid = tpl.get("id") or ""
    stages = tpl.get("stages") or []
    if stage_idx is None:
        pb = route_state(world, qid).get("pending_branch")
        if not isinstance(pb, dict):
            return None
        stage_idx = int(pb.get("stage_idx", -1))
    if not (0 <= int(stage_idx) < len(stages)):
        return None
    br = stages[int(stage_idx)].get("branch")
    if not isinstance(br, dict) or not (br.get("options") or []):
        return None
    st = route_state(world, qid)
    pc = int(st.get("peace_count", 0) or 0)
    fc = int(st.get("fight_count", 0) or 0)
    cur_style = playstyle_of(world, qid)
    opts = []
    for raw in br.get("options") or []:
        o = dict(raw)
        avail = True
        reason = ""
        req_peace = int(o.get("req_peace", 0) or 0)
        req_fight = int(o.get("req_fight", 0) or 0)
        req_style = o.get("req_style") or ""
        if req_peace > 0 and pc < req_peace:
            avail = False
            reason = "需先在本支线和平化解至少 %d 幕（当前 %d）" % (req_peace, pc)
        elif req_fight > 0 and fc < req_fight:
            avail = False
            reason = "需先在本支线正面交手胜出至少 %d 幕（当前 %d）" % (req_fight, fc)
        elif req_style and cur_style != req_style:
            avail = False
            reason = "需偏向%s（当前：%s）" % (
                STYLE_LABELS.get(req_style, req_style), STYLE_LABELS.get(cur_style, cur_style))
        o["available"] = avail
        o["reason"] = reason
        opts.append(o)
    return {
        "quest_id": qid,
        "quest_title": tpl.get("title") or qid,
        "stage_idx": int(stage_idx),
        "prompt": br.get("prompt") or "事态来到关键岔路口，你打算如何定调？",
        "playstyle": cur_style,
        "playstyle_label": STYLE_LABELS.get(cur_style, cur_style),
        "peace_count": pc,
        "fight_count": fc,
        "options": opts,
    }


def apply_branch_choice(world, tpl, choice_key_or_idx):
    """结算大支线剧情分歧选择，写回路线标记、世界效果与风闻事实。"""
    bp = branch_point(world, tpl)
    if not bp:
        return False, "当前没有待抉择的剧情分支。", []
    opts = bp["options"]
    pick = None
    if isinstance(choice_key_or_idx, int):
        if 0 <= choice_key_or_idx < len(opts):
            pick = opts[choice_key_or_idx]
    else:
        key = str(choice_key_or_idx or "").strip()
        if key.isdigit() and 1 <= int(key) <= len(opts):
            pick = opts[int(key) - 1]
        else:
            for o in opts:
                if key in (o.get("id"), o.get("route"), o.get("label")):
                    pick = o
                    break
    if not pick:
        return False, "无效的分支选项。", []
    if not pick.get("available", True):
        return False, pick.get("reason") or "当前未满足该分支条件。", []

    qid = bp["quest_id"]
    st = route_state(world, qid)
    st["route"] = pick.get("route") or st.get("route") or "main"
    st["route_label"] = pick.get("route_label") or pick.get("label") or st["route"]
    st["pending_branch"] = None
    st.setdefault("choices", []).append({
        "stage_idx": bp["stage_idx"],
        "choice_id": pick.get("id") or st["route"],
        "route": st["route"],
        "label": pick.get("label") or "",
    })

    notes = []
    for eff in pick.get("effects") or []:
        e = dict(eff)
        if e.get("kind") in ("rel", "rel_tag") and not e.get("actor"):
            e["actor"] = world.player
        effects_mod.apply_effect(world, e, source="quest_branch")
        if e.get("kind") == "stat":
            lbl = {"coins": "文钱", "body": "体力", "spirit": "灵力", "mood": "心情"}.get(e.get("stat"), e.get("stat"))
            dv = int(e.get("delta", 0))
            if dv:
                notes.append("%s %+d" % (lbl, dv))
        elif e.get("kind") == "region" and e.get("region"):
            rlbl = effects_mod.REGION_STAT_LABELS.get(e.get("stat"), e.get("stat"))
            dv = int(e.get("delta", 0))
            if dv:
                notes.append("%s%s %+d" % (e["region"], rlbl, dv))
        elif e.get("kind") == "faction" and e.get("faction"):
            dv = int(e.get("delta", 0))
            if dv:
                notes.append("%s声望 %+d" % (e["faction"], dv))

    outcome = pick.get("outcome") or ("你选择了「%s」，事态由此转向新的轨迹。" % (pick.get("label") or st["route_label"]))
    world.add_fact("【剧情抉择·%s】%s选择了「%s」：%s" % (
        bp["quest_title"], world.player, pick.get("label") or st["route_label"], outcome),
        visible=0.75, kind="quest_branch")
    return True, outcome, notes


def _resolve_ending(world, tpl, r, final_method="battle"):
    """大支线全幕完结时按路线与隐式风格判定多结局，结算结局奖励与徽章。"""
    qid = (tpl or r or {}).get("id") or ""
    title = (tpl or r or {}).get("title") or "大支线"
    st = route_state(world, qid)
    cur_route = st.get("route") or "main"
    cur_style = playstyle_of(world, qid)
    endings = (tpl or {}).get("endings") or []
    picked = None
    if isinstance(endings, list) and endings:
        # 1. 优先匹配隐藏/圆满结局（路线 c，或和平调停为主且存在 harmony 结局）
        for e in endings:
            if e.get("route") == cur_route:
                picked = e
                break
        if not picked and cur_style == "peace":
            for e in endings:
                if e.get("route") in ("c", "harmony", "peace"):
                    picked = e
                    break
        if not picked and cur_style == "martial":
            for e in endings:
                if e.get("route") in ("a", "martial"):
                    picked = e
                    break
        if not picked:
            picked = endings[0]

    lines = []
    if picked:
        st["ending"] = picked.get("id") or cur_route
        st["ending_title"] = picked.get("title") or "尘埃落定"
        bonus = int(picked.get("bonus_coins", r.get("major_bonus_coins", 3000)) or 0)
        if bonus:
            effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": bonus}, source="quest_ending")
        for eff in picked.get("effects") or []:
            e = dict(eff)
            if e.get("kind") in ("rel", "rel_tag"):
                if e.get("target") == world.player:
                    continue
                if not e.get("actor"):
                    e["actor"] = world.player
            effects_mod.apply_effect(world, e, source="quest_ending")
        badge = picked.get("badge") or picked.get("title") or title
        world.d.setdefault(ENDINGS_KEY, {})[qid] = {
            "id": st["ending"],
            "title": st["ending_title"],
            "badge": badge,
            "route": cur_route,
            "playstyle": cur_style,
            "day": int(getattr(world, "day", 1) or 1),
        }
        ep = picked.get("epilogue") or ("「%s」在你的斡旋与见证下迎来落幕。" % title)
        ep = _adapt_epilogue_for_player(ep, world.player, title, st["ending_title"])
        world.add_fact("【大支线结局·%s】%s达成结局「%s」：%s" % (
            title, world.player, st["ending_title"], ep), visible=0.95, kind="quest_ending")
        lines.append("【大支线完结 · 结局「%s」】%s" % (st["ending_title"], ep))
        lines.append("获得结局称号「%s」%s。" % (badge, ("，额外文钱 +%d" % bonus) if bonus else ""))
    else:
        bonus = int(r.get("major_bonus_coins", 5000))
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": bonus}, source="battle")
        world.add_fact("%s 彻底平息了大支线「%s」，消息很快传遍幻想乡。" % (world.player, title), visible=0.95)
        lines.append("【大支线完结】「%s」尘埃落定！额外获得文钱 +%d。" % (title, bonus))
    return lines


def validate(world, templates=None):
    """返回问题列表；空列表 = 全部可用。"""
    problems = []
    actors = world.d.get("actors") or {}
    places = world.d.get("places") or {}
    seen = set()
    for i, t in enumerate(templates if templates is not None else load()):
        tag = t.get("id") or "#%d" % i
        if tag in seen:
            problems.append("%s：id 重复" % tag)
        seen.add(tag)
        if not t.get("title"):
            problems.append("%s：缺 title" % tag)
        sc = t.get("scale", "minor")
        if sc not in SCALES:
            problems.append("%s：scale「%s」不认识" % (tag, sc))
        stages = t.get("stages")
        if stages is not None:
            if not isinstance(stages, list) or len(stages) < 2:
                problems.append("%s：大支线 stages 至少 2 幕" % tag)
                continue
            for si, st in enumerate(stages):
                merged = dict(t)
                merged.update(st)
                _validate_stage("%s#%d" % (tag, si + 1), merged, actors, places, problems)
                routes = st.get("routes")
                if isinstance(routes, dict):
                    for rkey, rov in routes.items():
                        if isinstance(rov, dict):
                            rmerged = dict(merged)
                            rmerged.update(rov)
                            _validate_stage("%s#%d[%s]" % (tag, si + 1, rkey), rmerged, actors, places, problems)
                br = st.get("branch")
                if isinstance(br, dict):
                    opts = br.get("options") or []
                    if len(opts) < 2:
                        problems.append("%s#%d：branch 选项少于 2 个" % (tag, si + 1))
                    for oi, opt in enumerate(opts):
                        if not opt.get("route") or not opt.get("label"):
                            problems.append("%s#%d branch#%d：缺 route 或 label" % (tag, si + 1, oi + 1))
            endings = t.get("endings")
            if endings is not None:
                if not isinstance(endings, list) or len(endings) < 2:
                    problems.append("%s：endings 至少 2 个" % tag)
                else:
                    for ei, end in enumerate(endings):
                        if not end.get("id") or not end.get("title") or not end.get("epilogue"):
                            problems.append("%s ending#%d：缺 id/title/epilogue" % (tag, ei + 1))
        else:
            _validate_stage(tag, t, actors, places, problems)
    return problems


_PLAYER_SHORT_NAMES = {
    "博丽灵梦": "灵梦", "雾雨魔理沙": "魔理沙", "十六夜咲夜": "咲夜",
    "蕾米莉亚·斯卡蕾特": "蕾米莉亚", "芙兰朵露·斯卡蕾特": "芙兰朵露", "帕秋莉·诺蕾姬": "帕秋莉",
    "红美铃": "美铃", "魂魄妖梦": "妖梦", "西行寺幽幽子": "幽幽子",
    "上白泽慧音": "慧音", "藤原妹红": "妹红", "八意永琳": "永琳",
    "蓬莱山辉夜": "辉夜", "铃仙·优昙华院·因幡": "铃仙", "东风谷早苗": "早苗",
    "八坂神奈子": "神奈子", "洩矢诹访子": "诹访子", "河城荷取": "荷取",
    "射命丸文": "文文", "本居小铃": "小铃", "稗田阿求": "阿求",
    "森近霖之助": "霖之助", "伊吹萃香": "萃香", "八云紫": "八云紫",
    "八云蓝": "八云蓝", "圣白莲": "白莲", "丰聪耳神子": "神子",
    "古明地觉": "觉", "古明地恋": "恋", "琪露诺": "琪露诺",
    "米斯蒂娅·萝蕾拉": "米斯蒂娅", "奥野田美宵": "美宵",
    "爱丽丝·玛格特洛依德": "爱丽丝", "星熊勇仪": "勇仪",
    "小野塚小町": "小町", "四季映姬·夜摩仙那度": "映姬",
}


def _adapt_epilogue_for_player(ep, player, title, ending_title):
    """若大支线结局尾声以第三人称提及玩家本人，转为第一人称当事人总结以防自指 OOC。"""
    if not ep or not player:
        return ep
    short = _PLAYER_SHORT_NAMES.get(player, "")
    if player in ep or (len(short) >= 2 and short in ep):
        return "在你的亲自定调与奔走之下，「%s」迎来了「%s」的落幕，当事各方的风波也就此翻过新的一页。" % (
            title, ending_title)
    return ep


def _infer_stance(eff, world):
    """推断一幕支线的主客立场：defender_vs_intruder / initiator_vs_responder / mutual_spar / internal_drama。"""
    explicit = eff.get("stance")
    if explicit in ("defender_vs_intruder", "initiator_vs_responder", "mutual_spar", "internal_drama"):
        return explicit
    giver = eff.get("giver") or ""
    enemy = eff.get("enemy") or ""
    place = eff.get("place") or ""
    nat = eff.get("nature") or "spar"
    if world is not None:
        ga = world.actor(giver) or {}
        ea = world.actor(enemy) or {}
        ghome = str(ga.get("home") or "")
        ehome = str(ea.get("home") or "")
        # 同势力/同居所内部事务
        same_home = bool(ghome and ehome and (ghome == ehome or ghome in ehome or ehome in ghome))
        same_fac = False
        try:
            gfac = effects_mod.faction_of_actor(world, giver)
            efac = effects_mod.faction_of_actor(world, enemy)
            same_fac = bool(gfac and efac and gfac == efac and gfac != "人间之里")
        except Exception:
            pass
        if same_home or same_fac:
            return "mutual_spar" if nat == "spar" else "internal_drama"
        enemy_is_host = bool(ehome and place and (ehome == place or ehome in place or place in ehome))
        giver_is_host = bool(ghome and place and (ghome == place or ghome in place or place in ghome))
        if nat == "spar":
            return "mutual_spar"
        if nat == "game":
            return "initiator_vs_responder"
        if enemy_is_host and not giver_is_host:
            return "mutual_spar" if nat == "duel" else "initiator_vs_responder"
    if nat == "spar":
        return "mutual_spar"
    if nat == "game":
        return "initiator_vs_responder"
    if nat in ("defend", "exterminate", "emergency"):
        return "defender_vs_intruder"
    return "mutual_spar"


def choose_side(world, tpl, side="giver"):
    """第三者为某条支线指定站队立场：giver(帮原委托方) 或 enemy(声援原对手方)。"""
    if world is None or not tpl:
        return False, "未找到对应支线。"
    qid = tpl.get("id") or ""
    s = str(side or "giver").strip().lower()
    if s in ("enemy", "反方", "对方", "对手"):
        s = "enemy"
    elif s in ("giver", "正方", "委托方", "委托人"):
        s = "giver"
    else:
        return False, "立场只能选 giver(帮委托方) 或 enemy(声援对手方)。"
    r0 = resolve(tpl, world, side="giver")
    if r0.get("role") not in ("third", "third_side_enemy"):
        return False, "你本人就是该事件的当事人，无法作为第三者切换站队。"
    world.d.setdefault(SIDE_KEY, {})[qid] = s
    if s == "enemy":
        return True, "你决定站在 %s 一边，准备替对方出面迎战 %s。" % (r0.get("orig_enemy"), r0.get("orig_giver"))
    return True, "你决定站在委托人 %s 一边，协助应对 %s。" % (r0.get("orig_giver"), r0.get("orig_enemy"))


def third_party_relation_hint(world, r):
    """当玩家作为第三者介入双人支线时，结合玩家与双方关系给出冲突提醒或调停建议。"""
    if world is None or not r:
        return ""
    if r.get("role") not in ("third", "third_side_enemy"):
        return ""
    og = r.get("orig_giver") or ""
    oe = r.get("orig_enemy") or ""
    if not og or not oe or og == oe or world.player in (og, oe):
        return ""
    g_rel = world._rel(world.player, og) if hasattr(world, "_rel") else 0
    e_rel = world._rel(world.player, oe) if hasattr(world, "_rel") else 0
    qid = r.get("id") or r.get("title") or ""
    if g_rel >= 25 and e_rel >= 25:
        return "【关系提醒】%s（亲密%+d）与 %s（亲密%+d）都是你的熟人，建议优先用 /peace 中立调停，两头不得罪且双方都涨信赖。" % (
            og, g_rel, oe, e_rel)
    if r.get("role") == "third" and e_rel >= 25 and e_rel >= g_rel + 15:
        return "【关系提醒】你与 %s 交情更深（亲密%+d vs %s %+d），帮 %s 出手可能伤及交情；可用 /battle %s --side enemy 改站 %s 一边，或 /peace 居中调停。" % (
            oe, e_rel, og, g_rel, og, qid, oe)
    if r.get("role") == "third" and g_rel <= -15:
        return "【关系提醒】你与委托人 %s 关系不睦（亲密%+d），未必非要替对方出头；可用 /battle %s --side enemy 站到 %s 一边，或 /peace 调停。" % (
            og, g_rel, qid, oe)
    return ""


def resolve(tpl, world=None, side=None):
    """按当前大支线进度、玩家角色与第三者站队解析出真正要打的支线视图。"""
    if not tpl:
        return None
    if tpl.get("_resolved") and side is None:
        return tpl
    sc = scale_of(tpl)
    idx, total = progress(world, tpl)
    stages = tpl.get("stages") or []
    completed = False
    if stages:
        if idx >= len(stages):
            completed = True
            stage = stages[-1]
            stage_no = len(stages)
        else:
            stage = stages[idx]
            stage_no = idx + 1
        eff = dict(tpl)
        eff.update(stage)
        # 若玩家已选定剧情分支，将对应分叉幕覆盖叠加到当前幕
        qid = tpl.get("id") or ""
        rs = route_state(world, qid) if world is not None else {}
        cur_route = rs.get("route") or "main"
        routes_map = stage.get("routes")
        if isinstance(routes_map, dict) and cur_route in routes_map and isinstance(routes_map[cur_route], dict):
            rov = routes_map[cur_route]
            eff.update(rov)
            stage_title = rov.get("title") or stage.get("title") or ("第 %d 幕" % stage_no)
        else:
            stage_title = stage.get("title") or ("第 %d 幕" % stage_no)
        eff["stage_title"] = stage_title
        eff["title"] = tpl.get("title") or eff["stage_title"]
        eff["stage_idx"] = idx
        eff["stage_no"] = stage_no
        eff["stage_total"] = total
        eff["route"] = cur_route
        eff["route_label"] = rs.get("route_label") or ""
        eff["playstyle"] = playstyle_of(world, qid) if world is not None else "balanced"
        eff["playstyle_label"] = STYLE_LABELS.get(eff["playstyle"], "")
        eff["ending"] = rs.get("ending") or ""
        eff["ending_title"] = rs.get("ending_title") or ""
        eff["pending_branch"] = rs.get("pending_branch")
    else:
        eff = dict(tpl)
        eff["stage_title"] = ""
        eff["stage_idx"] = 0
        eff["stage_no"] = 1
        eff["stage_total"] = 1
        eff["route"] = "main"
        eff["route_label"] = ""
        eff["playstyle"] = "balanced"
        eff["playstyle_label"] = ""
        eff["ending"] = ""
        eff["ending_title"] = ""
        eff["pending_branch"] = None

    eff["scale"] = sc
    eff["completed"] = completed
    eff["role"] = "third"
    eff["blocked_reason"] = ""
    eff["orig_giver"] = eff.get("giver") or ""
    eff["orig_enemy"] = eff.get("enemy") or ""

    player = getattr(world, "player", "") if world is not None else ""
    giver = eff.get("giver") or ""
    enemy = eff.get("enemy") or ""
    place = eff.get("place") or "此地"
    stance = _infer_stance(eff, world)
    eff["stance"] = stance

    if player and player == giver and player == enemy:
        alt = eff.get("self_alt")
        if isinstance(alt, dict) and alt.get("enemy") and alt["enemy"] != player:
            eff["role"] = "self_alt"
            eff["enemy"] = alt["enemy"]
            eff["giver"] = alt.get("giver") or alt["enemy"]
            for k in ("nature", "reason", "intro", "win", "lose", "enemy_hp", "bombs", "phases",
                      "spell_name", "win_eff", "lose_eff", "timeout_eff"):
                if k in alt:
                    eff[k] = alt[k]
        else:
            eff["blocked_reason"] = "这是你本人发起的支线，无法自己同自己交手。"
    elif player and player == giver:
        eff["role"] = "giver"
        ov = eff.get("as_giver") or {}
        if stance == "internal_drama":
            fb_reason = "自家这边的风波不好假手外人，你决定亲自找 %s 把话说透。" % enemy
            fb_intro = "你站到 %s 面前，示意按符卡规矩把这场自家分歧做个了断。" % enemy
            fb_win = "经过一番交手，你和 %s 终于把自家事务理顺了。" % enemy
            fb_lose = "这一回没能压住 %s 的架势，看来这事还得再从长计议。" % enemy
        elif stance == "mutual_spar":
            fb_reason = "既然约好了在%s切磋一场，你便亲自迎上 %s，以符卡论高下。" % (place, enemy)
            fb_intro = "你与 %s 各自退开几步，含笑摆开符卡架势。" % enemy
            fb_win = "你与 %s 痛快地交手一番并占得上风，双方都尽兴而归。" % enemy
            fb_lose = "这一局 %s 更胜半筹，你收起符卡记下了对方的招路。" % enemy
        elif stance == "initiator_vs_responder":
            fb_reason = "此事本就是你挑起的兴头，既然 %s 应声而来，便由你亲自接招。" % enemy
            fb_intro = "见 %s 依约现身，你干脆利落地抬手起势。" % enemy
            fb_win = "你漂亮地赢下这一场，%s 也心服口服地认了你的气势。" % enemy
            fb_lose = "没想到 %s 早有准备，这一回是你落了下风。" % enemy
        else:
            fb_reason = "事关%s的安宁，%s 已经找上门来，这次由你亲自出面解决。" % (place, enemy)
            fb_intro = "你不再假手他人，径直站到了 %s 面前。" % enemy
            fb_win = "你亲自压住了 %s 的势头，事情总算按你的意思收场。" % enemy
            fb_lose = "这一回没能占到便宜，%s 得意地退了出去。" % enemy
        eff["reason"] = ov.get("reason") or fb_reason
        eff["intro"] = ov.get("intro") or fb_intro
        eff["win"] = ov.get("win") or fb_win
        eff["lose"] = ov.get("lose") or fb_lose
        if ov.get("nature") in nature_mod.NATURES:
            eff["nature"] = ov["nature"]
        for k in ("win_eff", "lose_eff", "timeout_eff"):
            if k in ov:
                eff[k] = ov[k]
    elif player and player == enemy:
        eff["role"] = "enemy"
        eff["enemy"] = giver
        eff["giver"] = player
        ov = eff.get("as_enemy") or {}
        # 互换对手后清空原敌方手写符卡名，让 build_spec 自动选用新对手（原 giver）自己的符卡
        if ov.get("spell_name"):
            eff["spell_name"] = ov["spell_name"]
        else:
            eff.pop("spell_name", None)
        if stance == "internal_drama":
            fb_reason = "自家这边的风波闹到头上了，面对找上门的 %s，你决定用弹幕把话说透。" % giver
            fb_intro = "%s 迎面走来，神色认真，看来不先交手几合是谈不拢了。" % giver
            fb_win = "你稳稳压住了 %s 的势头，自家这场小风波总算按你的意思平息。" % giver
            fb_lose = "没能拗过 %s 这一回，你只得先暂且听对方安排。" % giver
        elif stance == "mutual_spar":
            fb_reason = "%s 专程来到%s向你递出战帖，你欣然应约，准备以弹幕会友。" % (giver, place)
            fb_intro = "%s 朝你微微颔首，摆开符卡架势：「那就请多指教了。」" % giver
            fb_win = "你稳稳接下 %s 的攻势并赢下这场切磋，对方连连赞叹。" % giver
            fb_lose = "这一场切磋 %s 略胜一筹，你收起弹幕笑着记下了这一局。" % giver
        elif stance == "initiator_vs_responder":
            fb_reason = "你本就是这场%s热闹的主角，见 %s 找上门来，正好由你亲自接招！" % (place, giver)
            fb_intro = "%s 站到你面前摆出架势，你干脆利落地迎了上去。" % giver
            fb_win = "你正面赢下了找上门来的 %s，把场子稳稳攥在手里。" % giver
            fb_lose = "这一回被 %s 抢了风头，你只得先收势另寻机会。" % giver
        else:
            fb_reason = "你在%s掀起的动静引来了出面拦路的 %s，看来这一关非闯不可。" % (place, giver)
            fb_intro = "%s 挡在你身前，眼神一凛，看来不打一场是过不去了。" % giver
            fb_win = "你漂亮地击退了拦路的 %s，按自己的步调扬长而去。" % giver
            fb_lose = "没能闯过 %s 这一关，你只得先暂避锋芒。" % giver
        eff["reason"] = ov.get("reason") or fb_reason
        eff["intro"] = ov.get("intro") or fb_intro
        eff["win"] = ov.get("win") or fb_win
        eff["lose"] = ov.get("lose") or fb_lose
        if ov.get("nature") in nature_mod.NATURES:
            eff["nature"] = ov["nature"]
        for k in ("win_eff", "lose_eff", "timeout_eff"):
            if k in ov:
                eff[k] = ov[k]
    elif player and giver and enemy and giver != enemy:
        # 第三者站队：若玩家显式或预先选择声援原对手方（side == "enemy"），则互换阵营帮原 enemy 对阵原 giver
        qid_s = eff.get("id") or ""
        picked_side = side
        if picked_side is None and world is not None:
            picked_side = (world.d.get(SIDE_KEY) or {}).get(qid_s)
        if picked_side == "enemy":
            eff["role"] = "third_side_enemy"
            eff["enemy"] = giver
            eff["giver"] = enemy
            eff.pop("spell_name", None)
            eff["reason"] = "你决定作为局外人站到 %s 一边，替对方出面迎战 %s。" % (enemy, giver)
            eff["intro"] = "你迈步挡在 %s 身前，直面找上门来的 %s：「这回我替这边出头。」" % (enemy, giver)
            eff["win"] = "你替 %s 压住了 %s 的气势，%s 感激地向你点了点头。" % (enemy, giver, enemy)
            eff["lose"] = "没能替 %s 拦下 %s，你们只得先暂且退让一步。" % (enemy, giver)

    eff["relation_hint"] = third_party_relation_hint(world, eff) if world is not None else ""
    eff["_resolved"] = True
    return eff


def find(world, key=""):
    """按 id/title/地名/人名找模板；key 为空时返回 None。"""
    key = (key or "").strip()
    if not key:
        return None
    for t in load():
        r = resolve(t, world)
        for field in ("id", "title", "place", "enemy", "giver", "orig_enemy", "orig_giver", "stage_title"):
            if r.get(field) == key:
                return t
    for t in load():
        r = resolve(t, world)
        if (key in (t.get("title") or "") or key in (t.get("id") or "")
                or key in (r.get("stage_title") or "")):
            return t
    return None


def is_active(world, tpl):
    """判断支线是否正处于可处理状态（大支线处于幕间蛰伏期时为 False，不会强迫连续打完）。"""
    if world is None or not tpl:
        return False
    if tpl.get("_impromptu"):
        return True
    qid = tpl.get("id") or ""
    if not qid or is_completed(world, tpl):
        return False
    return qid in (world.d.get(ACTIVE_KEY) or {})


def is_dormant(world, tpl):
    """判断大支线是否已开启但正处于幕间蛰伏期（静待后续风声，不需连续触发）。"""
    if world is None or not tpl:
        return False
    qid = tpl.get("id") or ""
    if not qid or is_completed(world, tpl) or is_active(world, tpl):
        return False
    if qid in (world.d.get(NEXT_STAGE_KEY) or {}):
        return True
    if scale_of(tpl) == "major":
        idx, total = progress(world, tpl)
        if 0 < idx < total:
            return True
    return False


def prereq_met(world, tpl, at=None, ignore_time=False):
    """检查支线（或大支线下一幕）的前置因果条件（天数、时段、区域态势、冷却与角色冲突）。"""
    if world is None or not tpl:
        return False
    r = resolve(tpl, world)
    if r.get("completed") or r.get("blocked_reason"):
        return False
    actors = world.d.get("actors") or {}
    if r.get("giver") not in actors or r.get("enemy") not in actors:
        return False
    now = world.minutes if at is None else int(at)
    day = now // 1440 + 1
    hour = (now % 1440) // 60
    cd_map = world.d.get(COOLDOWN_KEY) or {}
    if r.get("scale") != "major" and cd_map.get(r.get("id")) == day:
        return False
    # 大支线第二幕及以后：检查幕间蛰伏时间与当前幕时段（不要求连续触发）
    if r.get("scale") == "major" and int(r.get("stage_idx", 0)) > 0:
        ready_meta = (world.d.get(NEXT_STAGE_KEY) or {}).get(r.get("id"))
        if isinstance(ready_meta, dict) and now < int(ready_meta.get("ready_after", 0)):
            return False
        st_time = r.get("time")
        if not ignore_time and st_time and not events_mod.time_matches(st_time, hour):
            return False
        return True
    pre = tpl.get("prereq") or {}
    min_day = int(pre.get("min_day", 1) or 1)
    if day < min_day:
        return False
    if not ignore_time and pre.get("time"):
        if not events_mod.time_matches(pre["time"], hour):
            return False
    reg_any = pre.get("region_any") or []
    if reg_any:
        matched = False
        for cond in reg_any:
            val = effects_mod.region_stat(world, cond["region"], cond["stat"])
            op = cond.get("op", ">=")
            tgt = int(cond.get("value", 0))
            if (op == "<=" and val <= tgt) or (op == ">=" and val >= tgt):
                matched = True
                break
        if not matched:
            return False
    return True


def schedule_next_stage(world, qid, nxt_idx, gap_days=2, at=None):
    """大支线打完一幕后进入幕间蛰伏期（默认隔 2 天后再自然伺机触发下一幕）。"""
    if world is None or not qid:
        return
    now = world.minutes if at is None else int(at)
    gap = max(0, int(gap_days))
    if gap <= 0:
        return
    deactivate_quest(world, qid)
    world.d.setdefault(NEXT_STAGE_KEY, {})[qid] = {
        "ready_after": now + gap * 1440,
        "stage_idx": int(nxt_idx),
    }


def activate_quest(world, tpl, cause="", at=None, announce=True):
    """将一条满足因果的支线（或蛰伏期满的大支线下一幕）正式激活为进行中任务。"""
    if world is None or not tpl:
        return False
    qid = tpl.get("id") or ""
    if not qid or is_completed(world, tpl):
        return False
    act_map = world.d.setdefault(ACTIVE_KEY, {})
    if qid in act_map:
        return False
    r = resolve(tpl, world)
    if r.get("blocked_reason"):
        return False
    (world.d.get(NEXT_STAGE_KEY) or {}).pop(qid, None)
    now = world.minutes if at is None else int(at)
    is_cont = (r.get("scale") == "major" and int(r.get("stage_idx", 0)) > 0)
    why = (cause or r.get("trigger_line") or tpl.get("trigger_line")
           or r.get("reason") or ("「%s」的消息传了开来。" % (r.get("title") or qid)))
    act_map[qid] = {"started_at": now, "cause": why}
    if announce:
        title = r.get("title") or qid
        if is_cont and r.get("stage_title"):
            title = "%s · %s" % (title, r["stage_title"])
        place = r.get("place") or ""
        world.add_fact("【%s】%s" % (title, why), visible=0.75 if r.get("scale") == "major" else 0.55,
                       kind="quest_hook", at=now)
        tag = "剧情延续" if is_cont else "事端已起"
        if place == world.here_place():
            world.narration.append("【%s·%s】%s（可 /quest 或 /battle 处理）" % (tag, title, why))
        else:
            world.narration.append("【远方风闻·%s】听说%s那边：%s（可前往处理，/quest 查看）" % (title, place, why))
    return True


def deactivate_quest(world, qid):
    if world is None or not qid:
        return
    (world.d.get(ACTIVE_KEY) or {}).pop(qid, None)


def tick_quests(world, at):
    """每 2 小时自然推进支线触发：优先唤醒蛰伏期满的大支线下一幕，再按前因条件萌芽新支线。"""
    if at % 120 != 0:
        return
    act_map = world.d.setdefault(ACTIVE_KEY, {})
    # 超过 24 小时未理会的小支线自然散场，保持世界流动
    for qid, meta in list(act_map.items()):
        tpl = find(world, qid)
        if not tpl or is_completed(world, tpl):
            act_map.pop(qid, None)
            continue
        if scale_of(tpl) != "major" and (at - int(meta.get("started_at", at))) >= 1440:
            act_map.pop(qid, None)

    active_tpls = [find(world, qid) for qid in act_map]
    active_tpls = [t for t in active_tpls if t]
    if len(active_tpls) >= MAX_ACTIVE_QUESTS:
        return
    active_majors = sum(1 for t in active_tpls if scale_of(t) == "major")
    here = world.here_place()

    # 1. 优先检查蛰伏期满的大支线后续幕（非连续触发，隔日后自然续上）
    ready_map = world.d.get(NEXT_STAGE_KEY) or {}
    if ready_map and active_majors < MAX_ACTIVE_MAJOR:
        dormant_cands = []
        for qid in list(ready_map.keys()):
            if qid in act_map:
                ready_map.pop(qid, None)
                continue
            t = find(world, qid)
            if not t or is_completed(world, t):
                ready_map.pop(qid, None)
                continue
            if prereq_met(world, t, at=at):
                dormant_cands.append(t)
        if dormant_cands and world.rnd.random() < 0.45:
            pick = dormant_cands[int(world.rnd.random() * len(dormant_cands))]
            activate_quest(world, pick, at=at)
            return

    # 2. 按前因条件自然触发新的支线
    cands = []
    for t in load():
        qid = t.get("id") or ""
        if qid in act_map or qid in ready_map:
            continue
        if scale_of(t) == "major" and active_majors >= MAX_ACTIVE_MAJOR:
            continue
        if not prereq_met(world, t, at=at):
            continue
        cands.append(t)
    if not cands:
        return

    local_cands = [t for t in cands if resolve(t, world).get("place") == here]
    if local_cands and world.rnd.random() < 0.40:
        pick = local_cands[int(world.rnd.random() * len(local_cands))]
        activate_quest(world, pick, at=at)
    elif world.rnd.random() < 0.18:
        pick = cands[int(world.rnd.random() * len(cands))]
        activate_quest(world, pick, at=at)


def at_place(world, place=None, include_completed=False, include_cooldown=False, active_only=True):
    """当前地点可处理的支线：默认只返回已由因果触发/进行中的支线（未发生的不会提前冒出来）。"""
    place = place or world.here_place()
    actors = world.d.get("actors") or {}
    cd_map = world.d.get(COOLDOWN_KEY) or {}
    today = int(getattr(world, "day", 1) or 1)
    out = []
    for t in load():
        r = resolve(t, world)
        if not include_completed and r.get("completed"):
            continue
        if not include_cooldown and r.get("scale") != "major" and cd_map.get(r.get("id")) == today:
            continue
        if r.get("blocked_reason"):
            continue
        if place and r.get("place") != place:
            continue
        if active_only and not is_active(world, t):
            continue
        if r.get("giver") in actors and r.get("enemy") in actors:
            out.append(t)
    return out


def make_spar_template(world, target_name):
    """为在场的任意角色动态组装一场「即兴切磋」模板（不依赖 templates.json）。"""
    if world is None or not target_name:
        return None
    name = world._actor_name(target_name) if hasattr(world, "_actor_name") else target_name
    if not name or name == world.player:
        return None
    a = world.actor(name)
    if not a or not a.get("awake", True):
        return None
    if name not in set(world.actors_in(awake_only=True)):
        return None
    spells = a.get("spells") or []
    spell_name = spells[-1] if spells else ("%s · 秘传符卡" % name)
    place = world.here_place()
    return {
        "id": "spar:%s" % name,
        "title": "与%s的即兴切磋" % name,
        "scale": "minor",
        "nature": "spar",
        "place": place,
        "giver": name,
        "enemy": name,
        "spell_name": spell_name,
        "enemy_hp": 80,
        "bombs": 2,
        "reason": "你兴起向身旁的%s递出符卡战帖，对方欣然应约。" % name,
        "intro": "%s微笑着退开两步，摆开架势：「好啊，那就按符卡规则点到为止吧。」" % name,
        "win": "%s收起弹幕轻笑一声：「漂亮的一手，看来平日没少练嘛。」" % name,
        "lose": "%s轻巧收势，朝你点了点头：「还差半步火候，下次再讨教吧。」" % name,
        "phases": [
            {"kind": "ring", "duration": 10.0, "n": 10, "speed": 105.0, "interval": 1.1},
            {"kind": "aim", "duration": 10.0, "n": 6, "speed": 125.0, "interval": 0.9},
        ],
        "role": "third",
        "completed": False,
        "stage_idx": 0,
        "stage_no": 1,
        "stage_total": 1,
        "stage_title": "",
        "_resolved": True,
        "_impromptu": True,
    }


def list_all(world, active_only=False):
    """返回支线经当前角色与进度解析后的视图列表；active_only=True 时仅列出进行中、幕间蛰伏与已完结支线。"""
    here = world.here_place() if world is not None else ""
    items = []
    for t in load():
        r = resolve(t, world)
        r["active"] = is_active(world, t)
        r["dormant"] = is_dormant(world, t)
        r["prereq_met"] = prereq_met(world, t)
        act_meta = (world.d.get(ACTIVE_KEY) or {}).get(r.get("id")) if world is not None else None
        if isinstance(act_meta, dict) and act_meta.get("cause"):
            r["cause"] = act_meta["cause"]
        if active_only and not r["active"] and not r["dormant"] and not r.get("completed"):
            continue
        items.append(r)
    items.sort(key=lambda r: (
        2 if r.get("completed") else (1 if r.get("dormant") else 0),
        0 if r.get("place") == here else 1,
        0 if r.get("scale") == "major" else 1,
        r.get("id") or "",
    ))
    return items


def encounter(world, chance=0.06, cooldown=90):
    """随机遭遇：仅从当前地点满足前因条件（天数/时段/态势）或已激活的支线中抽取；遭遇时自动登记激活。"""
    last = world.d.get(LAST_KEY)
    if last is not None and world.minutes - int(last) < cooldown:
        return None
    here = world.here_place()
    cand = [
        t for t in at_place(world, place=here, active_only=False)
        if is_active(world, t) or prereq_met(world, t)
    ]
    if not cand or world.rnd.random() >= chance:
        return None
    minors = [t for t in cand if scale_of(t) == "minor"]
    pool = minors if minors else cand
    tpl = pool[world.rnd.randrange(len(pool))]
    world.d[LAST_KEY] = world.minutes
    if not is_active(world, tpl):
        activate_quest(world, tpl, announce=False)
    return tpl


def summary(tpl, world=None):
    """给玩家的性质/难度一行（大支线附阶段与视角标注）。"""
    r = resolve(tpl, world)
    nat, code = nature_mod.get(r)
    base = nature_mod.line(world, r, nat, code)
    tags = []
    if r.get("scale") == "major":
        tags.append("大支线 %d/%d" % (r["stage_no"], r["stage_total"]))
    else:
        tags.append("小支线")
    rl = ROLE_LABELS.get(r.get("role") or "third")
    if rl:
        tags.append(rl)
    return "[%s] %s" % (" · ".join(tags), base)


def build_spec(tpl, world=None):
    """模板 + 视角解析 + 性质 + 现场 → engine spec；数值在这里定死，引擎不含规则。"""
    r = resolve(tpl, world)
    nat, code = nature_mod.get(r)
    diff = nat["difficulty"]
    hp_mul, bullet_mul, lives, notes = nature_mod.context(world, r)
    hp = max(20, int(round(float(r.get("enemy_hp", 80)) * diff["hp_mul"] * hp_mul)))
    phases = []
    for p in r.get("phases") or []:
        q = dict(p)
        q["n"] = max(2, int(round(int(q.get("n", 8)) * diff["bullet_mul"] * bullet_mul)))
        q["speed"] = max(40.0, round(float(q.get("speed", 110)) * diff["speed_mul"], 1))
        phases.append(q)
    stars, _ = nature_mod.stars(world, r, nat)
    base_seed = int(getattr(world, "seed", 17)) if world is not None else 17
    fought = len((world.d.get(STATE_KEY) or [])) if world is not None else 0
    enemy_name = r.get("enemy") or "???"
    spell_name = r.get("spell_name") or ""
    player_spell = ""
    enemy_spells = []
    player_spells = []
    if world is not None:
        actors = world.d.get("actors") or {}
        esp = list((actors.get(enemy_name) or {}).get("spells") or [])
        if esp:
            enemy_spells = list(esp)
            if not spell_name:
                spell_name = esp[-1]
            elif spell_name not in enemy_spells:
                enemy_spells.append(spell_name)
        elif spell_name:
            enemy_spells = [spell_name]
        psp = list((actors.get(world.player) or {}).get("spells") or [])
        if psp:
            player_spells = list(psp)
            player_spell = psp[0]
    elif spell_name:
        enemy_spells = [spell_name]
    return {
        "seed": base_seed + fought,
        "title": r.get("title") or "弹幕",
        "place": r.get("place") or "",
        "player": getattr(world, "player", "") if world is not None else "",
        "enemy": enemy_name,
        "spell_name": spell_name,
        "enemy_spells": enemy_spells,
        "player_spell": player_spell,
        "player_spells": player_spells,
        "enemy_hp": hp,
        "bombs": max(1, min(4, int(r.get("bombs", 2)) + int(nat.get("bombs_delta", 0)))),
        "lives": lives,
        "phases": phases,
        "nature": code,
        "nature_label": nat["label"],
        "stakes": nat["stakes"],
        "difficulty": stars,
        "notes": list(notes),
        "scale": r.get("scale", "minor"),
        "role": r.get("role", "third"),
    }


def _coins(me, dv):
    me["coins"] = max(0, int(me.get("coins") or 0) + int(dv))


def _cost(eff):
    """损失表里的 coins 写的是正数金额，结算时转成负数。"""
    e = dict(eff or {})
    e["coins"] = -abs(int(e.get("coins", 0)))
    return e


def _clamp_stat(me, key, dv, lo=0, hi=100):
    me[key] = max(lo, min(hi, int(me.get(key) or 0) + int(dv)))


def _merge_eff(base_eff, custom_eff, is_cost=False):
    """以性质表为底，优先使用具体事件定制的奖惩字段。"""
    out = dict(_cost(base_eff) if is_cost else (base_eff or {}))
    if "body" in out:
        out["body_delta"] = -abs(int(out.pop("body") or 0))
    if isinstance(custom_eff, dict):
        for k, v in custom_eff.items():
            if k == "body":
                out["body_delta"] = int(v)
            else:
                out[k] = v
    return out


def _apply_rich(world, me, enemy, giver, eff, trust_bonus=0, grant_tag=None,
                stakes_transfer=False, place=None, reverse_role=False):
    """把一条具体化的奖惩字典统一经由 EffectBus 写回世界，返回展示片段列表。"""
    parts = []
    coins = int(eff.get("coins", 0))
    if coins:
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": coins}, source="battle")
        parts.append("文钱 %+d" % coins)
        # 彩头性质（游戏/决斗）让对手钱包同步流转，形成经济闭环
        if stakes_transfer and enemy and enemy != world.player:
            ea = world.actor(enemy)
            if ea is not None:
                if coins > 0:
                    ea["coins"] = max(0, int(ea.get("coins", 0)) - coins)
                else:
                    ea["coins"] = int(ea.get("coins", 0)) + abs(coins)

    rel = int(eff.get("rel", 0))
    eff_trust = int(eff.get("trust", 0)) + int(trust_bonus or 0)
    if (rel or eff_trust) and enemy and enemy != world.player:
        res = effects_mod.apply_effect(world, {
            "kind": "rel", "actor": world.player, "target": enemy,
            "affinity": rel, "trust": eff_trust,
        }, source="battle")
        if rel:
            parts.append("%s好感 %+d" % (enemy, rel))
        if eff_trust:
            parts.append("%s信赖 %+d" % (enemy, eff_trust))
        for rp in res.get("ripples") or []:
            if rp.get("kind") == "faction":
                parts.append(rp["text"])

    enemy_tag = eff.get("enemy_tag")
    if enemy_tag and enemy and enemy != world.player:
        effects_mod.apply_effect(world, {
            "kind": "rel_tag", "actor": world.player, "target": enemy,
            "tag": enemy_tag, "days": 7,
        }, source="battle")
        tag_lbl = effects_mod.REL_TAG_LABELS.get(enemy_tag, enemy_tag)
        parts.append("与%s结下「%s」" % (enemy, tag_lbl))

    giver_rel = int(eff.get("giver_rel", 0))
    g_tag = eff.get("giver_tag") or grant_tag
    if giver_rel and giver and giver not in (world.player, enemy):
        effects_mod.apply_effect(world, {
            "kind": "rel", "actor": world.player, "target": giver,
            "affinity": giver_rel, "trust": max(0, giver_rel // 2),
        }, source="battle")
        parts.append("%s好感 %+d" % (giver, giver_rel))
        if g_tag:
            effects_mod.apply_effect(world, {
                "kind": "rel_tag", "actor": world.player, "target": giver,
                "tag": g_tag, "days": 7,
            }, source="battle")

    for npc, dv in (eff.get("npc_rel") or {}).items():
        dv = int(dv)
        if dv and npc and npc != world.player and npc in (world.d.get("actors") or {}):
            effects_mod.apply_effect(world, {
                "kind": "rel", "actor": world.player, "target": npc,
                "affinity": dv, "trust": max(0, dv // 2),
            }, source="battle")
            parts.append("%s好感 %+d" % (npc, dv))

    # 区域四维态势联动（反方视角下，守护/讨伐对区域的影响反向翻转；若定制 flags 已映射到同维度则不重复叠加）
    battle_place = place or world.here_place()
    reg_name = effects_mod.region_of_place(battle_place)
    flag_covered = {
        effects_mod.FLAG_TO_REGION[fk]
        for fk, fv in (eff.get("flags") or {}).items()
        if int(fv or 0) and fk in effects_mod.FLAG_TO_REGION
    }
    for rstat, rdv in (eff.get("region") or {}).items():
        if (reg_name, rstat) in flag_covered:
            continue
        rdv = int(rdv)
        if reverse_role:
            rdv = -rdv
        if rdv:
            effects_mod.apply_effect(world, {
                "kind": "region", "region": reg_name, "stat": rstat, "delta": rdv,
            }, source="battle")
            rlbl = effects_mod.REGION_STAT_LABELS.get(rstat, rstat)
            parts.append("%s%s %+d" % (reg_name, rlbl, rdv))

    # 派系声望联动（反方视角下归属到玩家自身派系，而非守方派系）
    fac_dv = int(eff.get("faction", 0))
    if fac_dv:
        fac_target = effects_mod.faction_of_actor(world, world.player) if reverse_role else reg_name
        effects_mod.apply_effect(world, {
            "kind": "faction", "faction": fac_target, "delta": fac_dv,
        }, source="battle")
        parts.append("%s声望 %+d" % (fac_target, fac_dv))

    # 在场围观群众反馈（同房间最多 3 位清醒旁观者）
    w_rel = eff.get("witness_rel")
    if isinstance(w_rel, (list, tuple)) and len(w_rel) == 2 and not reverse_role:
        w_aff, w_tr = int(w_rel[0] or 0), int(w_rel[1] or 0)
        if w_aff or w_tr:
            spectators = [
                n for n in world.actors_in(awake_only=True)
                if n not in (world.player, enemy, giver)
            ][:3]
            if spectators:
                for sp in spectators:
                    effects_mod.apply_effect(world, {
                        "kind": "rel", "actor": world.player, "target": sp,
                        "affinity": w_aff, "trust": w_tr, "ripple": False,
                    }, source="battle_witness")
                names_txt = "、".join(spectators[:2]) + ("等" if len(spectators) > 2 else "")
                parts.append("围观的%s印象加深" % names_txt)

    body_dv = int(eff.get("body_delta", 0))
    if body_dv:
        me["body"] = max(1, min(100, int(me.get("body", 10) or 10) + body_dv))
        parts.append("体力 %+d" % body_dv)

    for key, cname in (
        ("spirit", "灵力"),
        ("mood", "心情"),
        ("satiety", "饱食"),
        ("drunk", "醉意"),
    ):
        dv = int(eff.get(key, 0))
        if dv:
            effects_mod.apply_effect(world, {"kind": "stat", "stat": key, "delta": dv}, source="battle")
            parts.append("%s %+d" % (cname, dv))

    for fk, fv in (eff.get("flags") or {}).items():
        fv = int(fv)
        if fv and fk in world.d.get("flags", {}):
            effects_mod.apply_effect(world, {"kind": "flag", "name": fk, "delta": fv}, source="battle")
            parts.append("%s %+d" % (fk, fv))

    item = eff.get("item")
    if isinstance(item, dict) and item.get("label"):
        bag = me.setdefault("items", [])
        bag.append({
            "label": item["label"],
            "kind": item.get("kind") or "misc",
            "state": dict(item.get("state") or {}),
        })
        parts.append("获得「%s」" % item["label"])

    return parts


def _effect_line(label, parts, stats, prefix=""):
    detail = "，".join(parts) or "无得失"
    return "结算（%s）：%s%s；%s。" % (label, prefix, detail, stats)


def settle(world, tpl, result):
    """把一场胜负按具体事件奖惩（性质表兜底）、战中表现与自由招数评价写回世界。"""
    result = result or {}
    outcome = result.get("outcome")
    r = tpl if (tpl or {}).get("_impromptu") else resolve(tpl, world)
    nat, code = nature_mod.get(r)
    label = nat["label"]
    me = world.d["actors"].get(world.player) or {}
    enemy = r.get("enemy") or ""
    giver = r.get("giver") or ""
    title = r.get("title") or "弹幕"
    is_duel = result.get("mode") == "duel"
    has_perf = ("hits" in result)
    hits = int(result.get("hits") or 0)
    graze = int(result.get("graze") or 0)
    rounds = int(result.get("rounds") or 0)
    if is_duel:
        stats = "历时 %d 合，擦弹 %d%s" % (rounds, graze, "，无伤" if (outcome == "won" and hits == 0) else "")
    else:
        stats = "擦弹 %d，用时 %.1f 秒" % (graze, float(result.get("time") or 0.0))

    today = int(getattr(world, "day", 1) or 1)
    spar_key = "%d:%s" % (today, enemy)
    spar_cnt = int((world.d.get(SPAR_COUNT_KEY) or {}).get(spar_key, 0)) if enemy else 0
    stakes_transfer = code in ("game", "duel")
    reverse_role = (r.get("role") in ("enemy", "third_side_enemy")
                    and code in ("defend", "exterminate")
                    and r.get("stance") == "defender_vs_intruder")
    battle_place = r.get("place") or world.here_place()
    lines = []
    effect = None

    if outcome == "won":
        eff = _merge_eff(nat["win"], r.get("win_eff"), is_cost=False)
        # 当日同对手反复交手的文钱收益递减（防刷：首次满额，二次半价，三次起仅练手）
        if r.get("scale") != "major" and eff.get("coins", 0) > 0 and spar_cnt >= 1:
            if spar_cnt == 1:
                eff["coins"] = max(50, int(round(eff["coins"] * 0.5 / 10.0)) * 10)
            else:
                eff["coins"] = 0

        grade_tag = ""
        extra_trust = 0
        if has_perf:
            p_hp = int(result.get("p_hp", 100) or 0)
            p_hp_max = max(1, int(result.get("p_hp_max", 100) or 100))
            if hits == 0:
                grade_tag = "【无伤完胜】"
                extra_trust = 2
                eff["mood"] = int(eff.get("mood", 0)) + 3
                if eff.get("coins", 0) > 0:
                    eff["coins"] = int(round(eff["coins"] * 1.2 / 10.0)) * 10
            elif (p_hp / float(p_hp_max)) <= 0.40 or (hits >= 4 and (p_hp / float(p_hp_max)) <= 0.65):
                grade_tag = "【险胜】"
                eff["body_delta"] = int(eff.get("body_delta", 0)) - min(12, 4 + hits * 2)
            elif hits > 0:
                eff["body_delta"] = int(eff.get("body_delta", 0)) - min(6, hits * 2)

        g_tag = "comrade" if r.get("scale") == "major" else None
        # 第三者帮外人对亲密熟人出手（讨伐/守护/突发），额外触发友方失望扣减
        betray_note = ""
        if (r.get("role") in ("third", "third_side_enemy")
                and code in ("defend", "exterminate", "emergency")
                and enemy and enemy != world.player
                and world._rel(world.player, enemy) >= 30):
            eff["rel"] = int(eff.get("rel", 0)) - 4
            eff["trust"] = int(eff.get("trust", 0)) - 2
            betray_note = "（你帮着外人对熟人出手，%s 心里有些不是滋味）" % enemy
        parts = _apply_rich(world, me, enemy, giver, eff, trust_bonus=extra_trust, grant_tag=g_tag,
                            stakes_transfer=stakes_transfer, place=battle_place, reverse_role=reverse_role)
        if betray_note:
            lines.append(betray_note)
        # 若当地有活跃态势，正向胜利顺带协助化解
        if not reverse_role:
            local_sit = situations_mod.find_situation(world, battle_place)
            if local_sit:
                ok_s, sit_line = situations_mod.resolve_situation(world, local_sit["id"], method="battle")
                if ok_s and sit_line:
                    lines.append("【态势平息】%s" % sit_line)
        world.add_fact("%s 在「%s」（%s）中%s赢了 %s。" % (
            world.player, title, label, ("无伤" if grade_tag == "【无伤完胜】" else ""), enemy),
            visible=0.85 if r.get("scale") == "major" else 0.7)
        lines.append((grade_tag + " " if grade_tag else "") + (r.get("win") or "你赢了。"))
        fallback_win = (nat.get("reverse_win_line") if reverse_role else None) or nat.get("win_line") or ""
        lines.append(eff.get("note") or fallback_win)
        effect = _effect_line(label, parts, stats)

        if r.get("scale") == "major" and not r.get("completed"):
            prog = world.d.setdefault(PROGRESS_KEY, {})
            qid = r.get("id") or ""
            done_idx = int(r.get("stage_idx", 0))
            nxt = done_idx + 1
            total = int(r.get("stage_total", 1))
            prog[qid] = nxt
            rs = route_state(world, qid)
            rs["fight_count"] = int(rs.get("fight_count", 0) or 0) + 1
            raw_tpl = find(world, qid) or tpl
            for fk, fv in (r.get("win_flags") or {}).items():
                if fk in world.d.get("flags", {}):
                    effects_mod.apply_effect(world, {"kind": "flag", "name": fk, "delta": int(fv)}, source="battle")
            if nxt < total:
                if branch_point(world, raw_tpl, stage_idx=done_idx):
                    rs["pending_branch"] = {"stage_idx": done_idx}
                nxt_r = resolve(raw_tpl, world)
                gap_days = int(nxt_r.get("gap_days", 2) if nxt_r.get("gap_days") is not None else 2)
                if gap_days > 0:
                    schedule_next_stage(world, qid, nxt, gap_days=gap_days)
                    lines.append("【大支线推进 %d/%d】此事暂告一段落；待过几日机缘成熟，后续风波自会再起。" % (
                        nxt, total))
                else:
                    lines.append("【大支线推进 %d/%d】下一幕「%s」：前往 %s，对手 %s。" % (
                        nxt, total, nxt_r.get("stage_title") or "", nxt_r.get("place") or "",
                        nxt_r.get("enemy") or ""))
            else:
                deactivate_quest(world, qid)
                (world.d.get(NEXT_STAGE_KEY) or {}).pop(qid, None)
                rs["pending_branch"] = None
                lines.extend(_resolve_ending(world, raw_tpl, r, final_method="battle"))
    elif outcome == "lost":
        eff = _merge_eff(nat["lose"], r.get("lose_eff"), is_cost=True)
        grade_tag = ""
        extra_trust = 0
        if has_perf:
            e_hp = float(result.get("enemy_hp", 100) or 0)
            e_hp_max = max(1.0, float(result.get("enemy_hp_max", 100) or 100))
            if e_hp / e_hp_max <= 0.25:
                grade_tag = "【惜败】"
                extra_trust = 2
                if eff.get("coins", 0) < 0:
                    eff["coins"] = -max(0, abs(eff["coins"]) // 2)
        parts = _apply_rich(world, me, enemy, giver, eff, trust_bonus=extra_trust,
                            stakes_transfer=stakes_transfer, place=battle_place, reverse_role=reverse_role)
        if has_perf and int(nat.get("stakes", 1)) >= 2:
            effects_mod.apply_effect(world, {
                "kind": "buff", "actor": world.player, "id": "battle_bruise",
                "label": "微恙", "minutes": 120, "effects": {},
            }, source="battle")
            parts.append("状态「微恙」")
        world.add_fact("%s 在「%s」（%s）中输给了 %s。" % (world.player, title, label, enemy),
                       visible=0.6)
        lines.append((grade_tag + " " if grade_tag else "") + (r.get("lose") or "你输了。"))
        fallback_lose = (nat.get("reverse_lose_line") if reverse_role else None) or nat.get("lose_line") or ""
        lines.append(eff.get("note") or fallback_lose)
        effect = _effect_line(label, parts, stats)
    elif outcome == "timeout":
        eff = _merge_eff(nat["timeout"], r.get("timeout_eff"), is_cost=True)
        parts = _apply_rich(world, me, enemy, giver, eff, place=battle_place, reverse_role=reverse_role)
        world.add_fact("%s 与 %s 的「%s」（%s）未分胜负。" % (world.player, enemy, title, label),
                       visible=0.5)
        lines.append("打到时限，双方都没能分出胜负。")
        effect = _effect_line(label, parts, stats, prefix="未分胜负，")
    elif outcome == "closed":
        if code not in ("spar", "game") and (rounds >= 2 or hits > 0):
            effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -4}, source="battle")
            effects_mod.apply_effect(world, {"kind": "stat", "stat": "mood", "delta": -3}, source="battle")
            lines.append("你趁隙撤出战圈，虽未分胜负，难免略损元气（体力 -4，心情 -3）。")
        else:
            lines.append("你收手退出了弹幕。本场点到为止，没有损失。")
    else:
        err = result.get("error") or "弹幕没能正常结束"
        lines.append("弹幕窗没有跑完（%s）。这次不算数。" % err)

    # 自由招数对对手好感与评价的独立写回（只要实际交过手并留下印象即生效）
    f_aff = int(result.get("free_aff") or 0)
    f_trust = int(result.get("free_trust") or 0)
    f_imps = [str(x) for x in (result.get("free_impressions") or []) if str(x).strip()]
    if (f_aff or f_trust or f_imps) and enemy and enemy != world.player and outcome in ("won", "lost", "timeout", "closed"):
        if f_aff or f_trust:
            effects_mod.apply_effect(world, {
                "kind": "rel", "actor": world.player, "target": enemy,
                "affinity": f_aff, "trust": f_trust,
            }, source="battle_style")
        fbits = []
        if f_aff:
            fbits.append("%s好感 %+d" % (enemy, f_aff))
        if f_trust:
            fbits.append("%s信赖 %+d" % (enemy, f_trust))
        imp_s = ("（%s）" % "、".join(f_imps[:3])) if f_imps else ""
        lines.append("自由招数评价%s：%s。" % (imp_s, "，".join(fbits) or "给对手留下了深刻印象"))
        if f_imps:
            world.add_fact("%s在交手中以「%s」令%s印象深刻。" % (world.player, "、".join(f_imps[:2]), enemy),
                           visible=0.55, kind="battle")

    if effect:
        lines.append(effect)
    if outcome in ("won", "lost", "timeout"):
        world.d.setdefault(STATE_KEY, []).append({
            "id": r.get("id"), "title": title, "enemy": enemy,
            "nature": code, "scale": r.get("scale", "minor"), "role": r.get("role", "third"),
            "outcome": outcome, "minutes": world.minutes,
        })
        world.d[STATE_KEY][:] = world.d[STATE_KEY][-80:]
        if r.get("scale") != "major" and r.get("id") and not r.get("_impromptu"):
            world.d.setdefault(COOLDOWN_KEY, {})[r.get("id")] = today
            deactivate_quest(world, r.get("id"))
        if enemy:
            sc = world.d.setdefault(SPAR_COUNT_KEY, {})
            sc[spar_key] = spar_cnt + 1
    return [ln for ln in lines if ln]


# ------------------------------------------------------------------ P3 非战斗多路径解法
def _find_mutual_ally(world, enemy):
    """寻找一位既与玩家交好（亲密>=20）又与对手相熟（亲密>=20）的共同熟人。"""
    if not enemy:
        return None
    best = None
    best_score = -1
    for name in world.d.get("actors") or {}:
        if name in (world.player, enemy):
            continue
        p_rel = world._rel(world.player, name)
        e_rel = world._rel(enemy, name)
        if p_rel >= 20 and e_rel >= 20:
            score = p_rel + e_rel
            if score > best_score:
                best_score = score
                best = name
    return best


def non_combat_options(world, tpl):
    """返回一条支线当前可用的非战斗化解方案列表。"""
    r = resolve(tpl, world)
    if not r:
        return []
    enemy = r.get("enemy") or ""
    me = world.actor(world.player) or {}
    nat, code = nature_mod.get(r)
    trust_val = world.trust(world.player, enemy) if enemy else 0
    aff_val = world._rel(world.player, enemy) if enemy else 0
    ally = _find_mutual_ally(world, enemy)
    bribe_cost = 450 if nat.get("stakes", 2) <= 2 else 850

    opts = [
        {
            "method": "persuade",
            "label": "以理服人 / 凭信赖劝说",
            "available": (trust_val >= 10 or aff_val >= 28),
            "reason": "" if (trust_val >= 10 or aff_val >= 28)
                      else "需与%s信赖≥10或亲密≥28（当前信赖%+d/亲密%+d）" % (enemy, trust_val, aff_val),
        },
        {
            "method": "treat",
            "label": "备茶点赔礼和解（%d文）" % bribe_cost,
            "cost": bribe_cost,
            "available": int(me.get("coins", 0)) >= bribe_cost and code != "exterminate",
            "reason": "讨伐类紧急冲突无法只靠茶点打发" if code == "exterminate"
                      else ("" if int(me.get("coins", 0)) >= bribe_cost else "文钱不足（需 %d 文）" % bribe_cost),
        },
        {
            "method": "ally",
            "label": ("请%s出面说和" % ally) if ally else "请共同熟人说和",
            "ally": ally,
            "available": bool(ally),
            "reason": "" if ally else "暂无与你和%s都熟络的中间人" % enemy,
        },
    ]
    return opts


def resolve_peacefully(world, tpl, method="persuade"):
    """以非战斗方式化解支线（persuade / treat / ally），同样推进大支线与奖励并沉淀调停人名声。"""
    r = resolve(tpl, world)
    if not r:
        return False, ["没有找到对应支线。"]
    opts = {o["method"]: o for o in non_combat_options(world, r)}
    opt = opts.get(method)
    if not opt:
        return False, ["不支持的非战斗方式：%s（可用：persuade 劝说 / treat 茶点 / ally 熟人说和）" % method]
    if not opt["available"]:
        return False, [opt.get("reason") or "当前条件不足。"]

    me = world.actor(world.player) or {}
    enemy = r.get("enemy") or ""
    giver = r.get("giver") or ""
    title = r.get("title") or "支线"
    nat, code = nature_mod.get(r)

    if method == "treat":
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -int(opt.get("cost", 15))}, source="peace")
        intro = "你笑盈盈地摆上一份热茶与点心，%s绷着的脸色顿时缓和下来，一场干戈化作闲谈。" % enemy
    elif method == "ally":
        ally = opt.get("ally") or "熟人"
        effects_mod.apply_effect(world, {"kind": "rel", "actor": world.player, "target": ally, "affinity": 2, "trust": 2}, source="peace")
        intro = "经%s从中打圆场，你与%s各自退了一步，把「%s」稳妥地揭了过去。" % (ally, enemy, title)
    else:
        intro = "凭着平日攒下的信赖，你三言两语点透了关节，%s思忖片刻便收了架势，点头应允。" % enemy

    reverse_role = (r.get("role") in ("enemy", "third_side_enemy") and code in ("defend", "exterminate")
                    and r.get("stance") == "defender_vs_intruder")
    battle_place = r.get("place") or world.here_place()
    eff = _merge_eff(nat["win"], r.get("win_eff"), is_cost=False)
    # 和平化解给更丰厚的信赖与亲密，文钱按 80% 算
    if eff.get("coins"):
        eff["coins"] = max(5, int(round(int(eff["coins"]) * 0.8)))
    # 第三者中立调停：双方同时涨亲密与信赖，两头不得罪
    if r.get("role") in ("third", "third_side_enemy"):
        eff["rel"] = max(2, int(eff.get("rel", 0)))
        eff["giver_rel"] = max(3, int(eff.get("giver_rel", 0)))
    parts = _apply_rich(world, me, enemy, giver, eff, trust_bonus=5, grant_tag="favor",
                        place=battle_place, reverse_role=reverse_role)
    if r.get("role") in ("third", "third_side_enemy") and giver and enemy and giver != enemy:
        parts.append("居中调停得当，%s 与 %s 双方皆添信赖" % (giver, enemy))
    world.d["peace_resolutions"] = int(world.d.get("peace_resolutions") or 0) + 1
    world.add_fact("%s不动干戈便化解了「%s」（与%s达成和解）。" % (world.player, title, enemy),
                   visible=0.8, kind="peace")
    lines = [intro, "和平结算（%s）：%s。" % (nat["label"], "，".join(parts) or "皆大欢喜")]

    # 大支线同样正常推进下一幕并累计和平调停倾向
    if r.get("scale") == "major" and not r.get("completed"):
        prog = world.d.setdefault(PROGRESS_KEY, {})
        qid = r.get("id") or ""
        done_idx = int(r.get("stage_idx", 0))
        nxt = done_idx + 1
        total = int(r.get("stage_total", 1))
        prog[qid] = nxt
        rs = route_state(world, qid)
        rs["peace_count"] = int(rs.get("peace_count", 0) or 0) + 1
        raw_tpl = find(world, qid) or tpl
        if nxt >= total:
            deactivate_quest(world, qid)
            (world.d.get(NEXT_STAGE_KEY) or {}).pop(qid, None)
            rs["pending_branch"] = None
            lines.extend(_resolve_ending(world, raw_tpl, r, final_method="peace"))
        else:
            if branch_point(world, raw_tpl, stage_idx=done_idx):
                rs["pending_branch"] = {"stage_idx": done_idx}
            nxt_r = resolve(raw_tpl, world)
            gap_days = int(nxt_r.get("gap_days", 2) if nxt_r.get("gap_days") is not None else 2)
            if gap_days > 0:
                schedule_next_stage(world, qid, nxt, gap_days=gap_days)
                lines.append("【大支线推进 %d/%d】此事暂告一段落，静待日后余波再起。" % (nxt, total))
            else:
                lines.append("【大支线推进 %d/%d】事情顺利转入下一阶段。" % (nxt, total))
    elif r.get("scale") != "major" and r.get("id"):
        world.d.setdefault(COOLDOWN_KEY, {})[r.get("id")] = int(getattr(world, "day", 1) or 1)
        deactivate_quest(world, r.get("id"))

    if not reverse_role:
        local_sit = situations_mod.find_situation(world, battle_place)
        if local_sit:
            ok_s, sit_line = situations_mod.resolve_situation(world, local_sit["id"], method="battle")
            if ok_s and sit_line:
                lines.append("【态势平息】%s" % sit_line)

    return True, lines
