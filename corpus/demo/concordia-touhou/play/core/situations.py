# -*- coding: utf-8 -*-
"""play/core/situations.py —— L2 连锁态势状态机（萌芽 → 发酵 → 高潮 → 余波）。

设计理念：
- 让幻想乡不再只有“随机抽签的一句话”，而是随时有 1~2 条正在发酵的连续事件；
- 每个态势有清晰四阶段：rumbling(萌芽) -> escalating(发酵) -> climax(高潮) -> aftermath(余波)；
- 玩家可通过多种方式介入（交涉/信赖、花钱/物资、跑腿/施术、或弹幕对决），
  即使玩家完全不管，NPC 也会在超时后自行收尾，世界保持鲜活运转。
"""

import json
import os
import sys

from core import effects as effects_mod

HERE = os.path.dirname(os.path.abspath(__file__))
SITUATIONS_FILE = os.path.join(os.path.dirname(HERE), "data", "events", "situations.json")

STAGES = ("rumbling", "escalating", "climax", "aftermath")
STAGE_LABELS = {
    "rumbling": "萌芽",
    "escalating": "发酵",
    "climax": "高潮",
    "aftermath": "余波",
}

MAX_ACTIVE = 2
COOLDOWN_MINUTES = 2 * 1440  # 同一态势结束后至少冷却 2 天再出现

# 关键人物作为「发起者/挑事者」的态势集合（扮演该角色时走发起者第一人称视角）
INITIATOR_SITUATIONS = {
    "lake_fairy_prank",
    "tengu_scoop_frenzy",
    "scarlet_grimoire_runaway",
    "forest_glowing_mushrooms",
    "old_capital_drinking_contest",
    "chireiden_pet_escape",
    "kirisame_grimoire_bazaar",
}

# L2 区域态势发酵至高潮时，可顺势催化对应的大支线（形成真正的因果链）
SITUATION_TO_QUEST = {
    "shrine_incense_drought": "faith_dispute",
    "hakurei_barrier_crack": "hakurei_barrier_patrol",
    "village_market_theft": "village_rumor",
    "suzunaan_youma_book": "suzunaan_forbidden_tome",
    "terakoya_courage_test": "terakoya_hist_expedition",
    "myouren_vegetarian_feast": "buddha_vs_tao",
    "mansion_tea_shortage": "scarlet_shadow",
    "scarlet_grimoire_runaway": "scarlet_library_rebellion",
    "lake_fairy_prank": "cirno_strongest_tournament",
    "bamboo_lost_traveler": "bamboo_elixir",
    "eientei_new_elixir_craze": "reisen_lunatic_waves",
    "hakugyokurou_banquet_prep": "hakugyokurou_late_sakura",
    "sanzu_ferry_queue": "sanzu_ferry_backlog",
    "moriya_onbashira_rite": "moriya_onbashira_grand",
    "kappa_contraption_trial": "kappa_bazaar_machine",
    "tengu_scoop_frenzy": "tengu_scoop_war",
    "forest_glowing_mushrooms": "marisa_master_spark_trial",
    "old_capital_drinking_contest": "old_capital_oni_cup",
    "chireiden_pet_escape": "chireiden_mind_maze",
    "geyser_steam_surge": "geyser_nuclear_core",
    "sunflower_field_bloom": "sunflower_field_pollen",
    "kirisame_grimoire_bazaar": "alice_grimoire_doll",
}

# 默认兜底模板（若 data/events/situations.json 存在则由 JSON 完整加载）
_BUILTIN_SITUATIONS = [
    {
        "id": "shrine_incense_drought",
        "title": "博丽神社香火冷清",
        "region": "博丽神社",
        "place": "博丽神社",
        "key_actor": "博丽灵梦",
        "trigger": {"stat": "prosperity", "op": "<=", "value": 30},
        "stage_lines": {
            "rumbling": "博丽神社最近参拜客稀少，灵梦对着空荡荡的赛钱箱连叹了好几口气。",
            "escalating": "神社香火迟迟不见起色，连山脚下的摊贩都开始议论博丽神社是不是要关门喝西北风了。",
            "climax": "灵梦索性把茶几搬到鸟居前打算办场临时茶话会拉拢人气，正缺个帮手张罗。",
            "aftermath_player": "经你一番张罗，博丽神社的石阶上重新热闹起来，灵梦嘴上不说，眼里却亮了不少。",
            "aftermath_auto": "魔理沙硬拉着几个熟人上山凑了场热闹，博丽神社总算勉强撑过了这阵冷清。",
        },
        "escalate_effects": [{"kind": "region", "region": "博丽神社", "stat": "prosperity", "delta": -2}],
        "resolve_rewards": [
            {"kind": "region", "region": "博丽神社", "stat": "prosperity", "delta": 18},
            {"kind": "region", "region": "博丽神社", "stat": "festivity", "delta": 10},
            {"kind": "rel", "target": "博丽灵梦", "affinity": 6, "trust": 5},
            {"kind": "rel_tag", "target": "博丽灵梦", "tag": "favor", "days": 7},
            {"kind": "stat", "stat": "coins", "delta": 500},
        ],
        "auto_effects": [{"kind": "region", "region": "博丽神社", "stat": "prosperity", "delta": 4}],
        "solutions": {
            "diplomacy": {"label": "呼朋唤友拉人气", "trust_req": 5, "desc": "凭着人脉招呼熟人上山参拜"},
            "economy": {"label": "捐献香火与茶点", "coins_cost": 350, "desc": "添些香火钱并买点茶点招待香客"},
            "help": {"label": "帮忙清扫修缮境内", "body_cost": 10, "desc": "挽起袖子把参道与鸟居拾掇一新"},
        },
    },
    {
        "id": "village_market_theft",
        "title": "人间之里集市失窃风波",
        "region": "人间之里",
        "place": "人类村落",
        "key_actor": "上白泽慧音",
        "trigger": {"stat": "alert", "op": ">=", "value": 18},
        "stage_lines": {
            "rumbling": "集市里接连有两家摊位丢了零星点心和铜钱，摊主们私下议论纷纷。",
            "escalating": "失窃的传闻在村巷里越传越广，村中警戒明显收紧，慧音也开始留心夜里的动静。",
            "climax": "有村民看见几个鬼鬼祟祟的影子往村口竹篱边溜，眼看就要闹出大乱子。",
            "aftermath_player": "失窃风波被你妥善平息，集市重归安宁，摊主们见了你都笑着多塞一块点心。",
            "aftermath_auto": "慧音带着巡夜村民守了两晚，小贼总算没敢再露头，只是村里气氛仍紧绷了几分。",
        },
        "escalate_effects": [{"kind": "region", "region": "人间之里", "stat": "alert", "delta": 6}],
        "resolve_rewards": [
            {"kind": "region", "region": "人间之里", "stat": "alert", "delta": -14},
            {"kind": "region", "region": "人间之里", "stat": "prosperity", "delta": 8},
            {"kind": "rel", "target": "上白泽慧音", "affinity": 5, "trust": 7},
            {"kind": "stat", "stat": "coins", "delta": 750},
        ],
        "auto_effects": [{"kind": "region", "region": "人间之里", "stat": "alert", "delta": 5}],
        "solutions": {
            "diplomacy": {"label": "联合熟人暗中查访", "trust_req": 8, "desc": "凭信赖向慧音与摊主们摸清线索"},
            "economy": {"label": "花钱买通消息并设饵", "coins_cost": 450, "desc": "在茶棚打听风声顺藤摸瓜"},
            "help": {"label": "协助巡逻抓现行", "body_cost": 12, "desc": "蹲守集市巷口把捣乱的家伙拦个正着"},
        },
    },
    {
        "id": "mansion_tea_shortage",
        "title": "红魔馆特选红茶告急",
        "region": "红魔馆",
        "place": "红魔馆",
        "key_actor": "十六夜咲夜",
        "trigger": {"stat": "prosperity", "op": ">=", "value": 40},
        "stage_lines": {
            "rumbling": "红魔馆茶室库存的顶级锡兰红茶见了底，咲夜正对着采购单微微蹙眉。",
            "escalating": "大小姐对午后红茶挑剔得很，咲夜频频往返村落与香霖堂寻找替代茶叶。",
            "climax": "茶会眼看就在眼前，若再凑不齐合心意的茶叶，红魔馆上下怕是要鸡飞狗跳。",
            "aftermath_player": "你替红魔馆解了红茶燃眉之急，咲夜难得露出一丝真心的笑意，邀你共饮头泡。",
            "aftermath_auto": "咲夜硬是赶在午茶前调配出一壶拼配红茶，勉强哄住了蕾米莉亚。",
        },
        "escalate_effects": [{"kind": "region", "region": "红魔馆", "stat": "alert", "delta": 4}],
        "resolve_rewards": [
            {"kind": "region", "region": "红魔馆", "stat": "festivity", "delta": 12},
            {"kind": "rel", "target": "十六夜咲夜", "affinity": 6, "trust": 6},
            {"kind": "rel", "target": "蕾米莉亚·斯卡蕾特", "affinity": 4, "trust": 3},
            {"kind": "stat", "stat": "coins", "delta": 1000},
        ],
        "auto_effects": [{"kind": "region", "region": "红魔馆", "stat": "festivity", "delta": -4}],
        "solutions": {
            "diplomacy": {"label": "托熟人调货救急", "trust_req": 10, "desc": "借着交情从香霖堂或白玉楼借来好茶"},
            "economy": {"label": "重金购入上等茶叶", "coins_cost": 650, "desc": "自掏腰包买下珍藏茶叶送去红魔馆"},
            "help": {"label": "亲赴山林采摘香草拼配", "body_cost": 10, "desc": "帮咲夜跑腿寻觅合适的配茶香料"},
        },
    },
    {
        "id": "lake_fairy_prank",
        "title": "雾之湖妖精冰雕闹剧",
        "region": "红魔馆",
        "place": "雾之湖",
        "key_actor": "琪露诺",
        "trigger": {"stat": "festivity", "op": ">=", "value": 15},
        "stage_lines": {
            "rumbling": "雾之湖岸边冒出一排歪歪扭扭的冰雕，妖精们正围着互相吹嘘谁冻得最像。",
            "escalating": "琪露诺一上头把半条湖畔小路都冻成了冰滑梯，路过的人险些摔了个跟头。",
            "climax": "一群妖精在湖面大张旗鼓地办起“最强冰雕大赛”，动静大得连红魔馆门前都听得见。",
            "aftermath_player": "你既捧了场又顺手收拾了冰滑梯，琪露诺得意洋洋地宣布你是她的头号观众。",
            "aftermath_auto": "午后太阳一晒，冰雕哗啦啦化了一半，妖精们一哄而散各自找乐子去了。",
        },
        "escalate_effects": [{"kind": "region", "region": "红魔馆", "stat": "festivity", "delta": 6}],
        "resolve_rewards": [
            {"kind": "region", "region": "红魔馆", "stat": "festivity", "delta": 10},
            {"kind": "rel", "target": "琪露诺", "affinity": 8, "trust": 4},
            {"kind": "stat", "stat": "mood", "delta": 8},
        ],
        "auto_effects": [],
        "solutions": {
            "diplomacy": {"label": "当评委顺势哄散妖精", "trust_req": 0, "desc": "给每座冰雕都夸上一句，皆大欢喜"},
            "economy": {"label": "买些点心分给妖精们", "coins_cost": 260, "desc": "用甜点把闹腾的妖精引到空地上玩"},
            "help": {"label": "陪琪露诺比划一场收场", "body_cost": 8, "desc": "陪她玩个痛快再把路上的冰清理掉"},
        },
    },
    {
        "id": "bamboo_lost_traveler",
        "title": "迷途竹林的迷路访客",
        "region": "永远亭",
        "place": "迷途竹林",
        "key_actor": "藤原妹红",
        "trigger": {"stat": "anomaly", "op": ">=", "value": 8},
        "stage_lines": {
            "rumbling": "竹林深处隐约传来呼喊声，似乎有采药的村人一脚踩进了迷路竹径。",
            "escalating": "天色渐暗，竹林里的雾气浓了起来，永远亭和妹红都注意到了林中的异动。",
            "climax": "迷路者在竹海里越绕越深，若不赶紧引路出去，怕是要在冷夜里冻坏。",
            "aftermath_player": "你顺利把迷路者带出竹林，妹红冲你点了点头，永远亭也送来几包草药致谢。",
            "aftermath_auto": "妹红提着火把在竹林里绕了半夜，总算把人安然送回了村口。",
        },
        "escalate_effects": [{"kind": "region", "region": "永远亭", "stat": "alert", "delta": 5}],
        "resolve_rewards": [
            {"kind": "region", "region": "永远亭", "stat": "alert", "delta": -10},
            {"kind": "rel", "target": "藤原妹红", "affinity": 6, "trust": 7},
            {"kind": "rel_tag", "target": "藤原妹红", "tag": "comrade", "days": 7},
            {"kind": "stat", "stat": "coins", "delta": 650},
        ],
        "auto_effects": [],
        "solutions": {
            "diplomacy": {"label": "请竹林熟客一同寻人", "trust_req": 6, "desc": "招呼妹红或妖怪兔分头引路"},
            "economy": {"label": "备好灯笼与热食进林", "coins_cost": 320, "desc": "带着灯火与热茶稳稳把人接出来"},
            "help": {"label": "凭直觉与灵力辨路搜救", "body_cost": 12, "desc": "循着竹叶风向深入林中带人脱困"},
        },
    },
    {
        "id": "hakugyokurou_banquet_prep",
        "title": "白玉楼点心备料告急",
        "region": "白玉楼",
        "place": "白玉楼",
        "key_actor": "魂魄妖梦",
        "trigger": {"stat": "festivity", "op": ">=", "value": 20},
        "stage_lines": {
            "rumbling": "幽幽子突然兴起想办一场赏景茶会，妖梦看着空了一半的食材库犯了愁。",
            "escalating": "妖梦抱着长长的采购单在石阶上来回奔波，生怕赶不上大小姐的胃口。",
            "climax": "茶会近在咫尺，后厨还差最后一批樱饼与甜果，妖梦忙得额头直冒汗。",
            "aftermath_player": "满桌精致茶点准时上齐，幽幽子吃得眉开眼笑，妖梦长舒一口气向你郑重道谢。",
            "aftermath_auto": "妖梦咬牙通宵赶工，总算勉强端出了够幽幽子塞牙缝的点心。",
        },
        "escalate_effects": [{"kind": "region", "region": "白玉楼", "stat": "festivity", "delta": 5}],
        "resolve_rewards": [
            {"kind": "region", "region": "白玉楼", "stat": "festivity", "delta": 14},
            {"kind": "rel", "target": "魂魄妖梦", "affinity": 7, "trust": 6},
            {"kind": "rel", "target": "西行寺幽幽子", "affinity": 5, "trust": 3},
            {"kind": "stat", "stat": "satiety", "delta": 25},
        ],
        "auto_effects": [],
        "solutions": {
            "diplomacy": {"label": "邀熟人各带拿手点心", "trust_req": 6, "desc": "把一场筹备变成热热闹闹的共享茶会"},
            "economy": {"label": "包圆集市点心摊送去", "coins_cost": 420, "desc": "直接从人间之里采购满满一篮点心"},
            "help": {"label": "进后厨搭把手揉面烤点心", "body_cost": 10, "desc": "和妖梦一起忙活，香气飘满回廊"},
        },
    },
]


def _load_situations():
    candidates = [SITUATIONS_FILE]
    base = getattr(sys, "_MEIPASS", "")
    if base:
        candidates.append(os.path.join(base, "data", "events", "situations.json"))
    for path in candidates:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            items = data.get("situations") if isinstance(data, dict) else data
            if isinstance(items, list) and items:
                return items
        except (OSError, ValueError):
            continue
    return list(_BUILTIN_SITUATIONS)


SITUATION_TEMPLATES = _load_situations()


def reload_situations():
    SITUATION_TEMPLATES[:] = _load_situations()
    return SITUATION_TEMPLATES


def _situations_store(world):
    return world.d.setdefault("situations", {"active": [], "history": []})


def active_situations(world):
    return list(_situations_store(world).get("active") or [])


def find_situation(world, query):
    q = str(query or "").strip()
    if not q:
        return None
    for s in _situations_store(world).get("active") or []:
        if q == s.get("id") or q in (s.get("title") or "") or q == s.get("place") or q == s.get("region"):
            return s
    return None


def _template_of(sid):
    for t in SITUATION_TEMPLATES:
        if t["id"] == sid:
            return t
    return None


def _view_template(world, tpl):
    """按当前玩家是否即 key_actor 适配态势文案与解决方案（防第三人称自指与 OOC）。"""
    if not tpl or world is None or world.player != tpl.get("key_actor"):
        return tpl
    out = dict(tpl)
    title = tpl.get("title") or "风波"
    place = tpl.get("place") or "此地"
    is_initiator = tpl.get("id") in INITIATOR_SITUATIONS
    orig_sols = tpl.get("solutions") or {}
    sols = {}
    if is_initiator:
        out["_player_role"] = "发起者视角"
        out["stage_lines"] = {
            "rumbling": "你在%s挑起的「%s」刚刚冒头，周围已经有人开始议论起来。" % (place, title),
            "escalating": "由你带头闹起来的「%s」越传越热，全看你打算顺势加码还是体面收场。" % title,
            "climax": "「%s」已经闹到人人皆知的地步，正是你亲自定调收官的时刻！" % title,
            "aftermath_player": "这场由你挑起的「%s」按你的心意痛快收尾，旁人倒也跟着乐呵了一回。" % title,
            "aftermath_auto": "折腾了半天，「%s」的热度渐渐散去，你也顺手拍拍衣袖翻篇了。" % title,
        }
        if "diplomacy" in orig_sols:
            sols["diplomacy"] = {
                "label": "顺势把场面圆成热闹聚会",
                "trust_req": 0,
                "desc": "拉着围观的熟人一起图个乐子，把风波变成趣谈",
            }
        if "economy" in orig_sols:
            sols["economy"] = {
                "label": "自掏腰包请茶点收官",
                "coins_cost": int(orig_sols["economy"].get("coins_cost", 300)),
                "desc": "买些点心分给大伙，皆大欢喜地收场",
            }
        if "help" in orig_sols:
            sols["help"] = {
                "label": "亲自出面把烂摊子收拾利落",
                "body_cost": int(orig_sols["help"].get("body_cost", 8)),
                "desc": "自己挑起的动静自己收尾，干净利落",
            }
    else:
        out["_player_role"] = "当事人视角"
        out["stage_lines"] = {
            "rumbling": "自家地盘%s这边冒出了「%s」的苗头，你得留心早点筹划。" % (place, title),
            "escalating": "「%s」在%s越演越烈，再拖下去自家这边怕是应付不过来。" % (title, place),
            "climax": "「%s」到了最紧要的关头，必须由你亲自拿主意把这阵风波摆平。" % title,
            "aftermath_player": "经你亲自操持，「%s」总算妥善平息，%s重新变得井井有条。" % (title, place),
            "aftermath_auto": "好在熟人们搭了把手，「%s」勉强撑了过去。" % title,
        }
        if "diplomacy" in orig_sols:
            sols["diplomacy"] = {
                "label": "招呼熟人来自家搭把手",
                "trust_req": 0,
                "desc": "凭着交情把亲友请来帮忙撑场子",
            }
        if "economy" in orig_sols:
            sols["economy"] = {
                "label": "自掏经费采购物资救急",
                "coins_cost": int(orig_sols["economy"].get("coins_cost", 300)),
                "desc": "花点本钱把眼前的缺口补齐",
            }
        if "help" in orig_sols:
            sols["help"] = {
                "label": "亲自挽袖动手把事办妥",
                "body_cost": int(orig_sols["help"].get("body_cost", 10)),
                "desc": "自家的事自己最上心，亲自上阵效率最高",
            }
    out["solutions"] = sols or orig_sols
    return out


def _in_cooldown(store, sid, now):
    for h in reversed(store.get("history") or []):
        if h.get("id") == sid:
            return (now - int(h.get("ended_at", 0))) < COOLDOWN_MINUTES
    return False


def _trigger_matches(world, tpl):
    trig = tpl.get("trigger") or {}
    if not trig:
        return True
    val = effects_mod.region_stat(world, tpl["region"], trig["stat"])
    op = trig.get("op")
    tgt = int(trig.get("value", 0))
    if op == "<=":
        return val <= tgt
    if op == ">=":
        return val >= tgt
    return True


def spawn_situation(world, tpl_id=None, at=None):
    """生成一条新的活跃连锁态势（供自动调度或测试显式调用）。"""
    effects_mod.ensure_world_systems(world.d)
    store = _situations_store(world)
    active = store.setdefault("active", [])
    now = world.minutes if at is None else int(at)
    active_ids = {s["id"] for s in active}

    if tpl_id:
        tpl = _template_of(tpl_id)
        if not tpl or tpl["id"] in active_ids:
            return None
    else:
        if len(active) >= MAX_ACTIVE:
            return None
        cands = [t for t in SITUATION_TEMPLATES
                 if t["id"] not in active_ids and not _in_cooldown(store, t["id"], now)
                 and _trigger_matches(world, t)]
        if not cands:
            cands = [t for t in SITUATION_TEMPLATES
                     if t["id"] not in active_ids and not _in_cooldown(store, t["id"], now)]
        if not cands:
            return None
        tpl = cands[int(world.rnd.random() * len(cands))]

    rec = {
        "id": tpl["id"],
        "title": tpl["title"],
        "region": tpl["region"],
        "place": tpl["place"],
        "key_actor": tpl["key_actor"],
        "stage": "rumbling",
        "progress": 10,
        "started_at": now,
        "updated_at": now,
    }
    active.append(rec)
    vtpl = _view_template(world, tpl)
    line = (vtpl.get("stage_lines") or {}).get("rumbling") or ("【态势萌芽】%s" % tpl["title"])
    world.add_fact("【%s】%s" % (tpl["title"], line), visible=0.65, kind="situation", at=now)
    here_reg = effects_mod.region_of_place(world.here_place()) if hasattr(world, "here_place") else ""
    if here_reg == tpl["region"]:
        world.narration.append("【风波初起】%s（可用 /situation 查看详情并介入）" % line)
    else:
        world.narration.append("【幻想乡风闻】听说%s那边「%s」：%s（/situation 查看）" % (
            tpl["place"], tpl["title"], line))
    return rec


def boost_situation(world, region, delta=8, at=None):
    """由 L1 事件或区域变动推进对应区域的活跃态势进度。"""
    store = _situations_store(world)
    for s in store.get("active") or []:
        if s.get("region") == region:
            s["progress"] = max(0, min(100, int(s.get("progress", 0)) + int(delta)))
            _sync_stage(world, s, at=at)
            return s
    return None


def _sync_stage(world, s, at=None):
    tpl = _template_of(s["id"])
    if not tpl:
        return
    now = world.minutes if at is None else int(at)
    prog = int(s.get("progress", 0))
    old_stage = s.get("stage", "rumbling")
    if prog >= 100:
        new_stage = "aftermath"
    elif prog >= 65:
        new_stage = "climax"
    elif prog >= 35:
        new_stage = "escalating"
    else:
        new_stage = "rumbling"

    if new_stage == old_stage:
        return
    s["stage"] = new_stage
    s["updated_at"] = now

    if new_stage in ("escalating", "climax"):
        for eff in tpl.get("escalate_effects") or []:
            effects_mod.apply_effect(world, eff, source="situation")
        vtpl = _view_template(world, tpl)
        line = (vtpl.get("stage_lines") or {}).get(new_stage) or ""
        if line:
            world.add_fact("【%s·%s】%s" % (s["title"], STAGE_LABELS[new_stage], line),
                           visible=0.75, kind="situation", at=now)
            if effects_mod.region_of_place(world.here_place()) == s["region"]:
                world.narration.append("【风波%s】%s" % (STAGE_LABELS[new_stage], line))
            elif new_stage == "climax":
                world.narration.append("【远方风闻·高潮】%s的「%s」愈演愈烈：%s（可前往处理或用 /situation 查看）" % (
                    s["place"], s["title"], line))
        if new_stage == "climax" and s.get("id") in SITUATION_TO_QUEST:
            from sidequest import model as sidequest_mod
            q_tpl = sidequest_mod.find(world, SITUATION_TO_QUEST[s["id"]])
            if q_tpl and not sidequest_mod.is_active(world, q_tpl) and not sidequest_mod.is_completed(world, q_tpl):
                day = now // 1440 + 1
                min_day = int((q_tpl.get("prereq") or {}).get("min_day", 2) or 2)
                if day >= max(2, min_day - 1):
                    sidequest_mod.activate_quest(
                        world, q_tpl,
                        cause="因「%s」愈演愈烈，%s" % (s["title"], q_tpl.get("trigger_line") or "事态进一步升级了。"),
                        at=now,
                    )
    elif new_stage == "aftermath":
        _finish_situation(world, s, by_player=False, at=now)


def _finish_situation(world, s, by_player=True, method="", at=None):
    tpl = _template_of(s["id"])
    store = _situations_store(world)
    now = world.minutes if at is None else int(at)
    store["active"] = [x for x in (store.get("active") or []) if x.get("id") != s["id"]]
    store.setdefault("history", []).append({
        "id": s["id"], "title": s["title"], "region": s["region"],
        "resolved_by": "player" if by_player else "auto",
        "method": method, "ended_at": now,
    })
    store["history"] = store["history"][-40:]
    if not tpl:
        return ""
    vtpl = _view_template(world, tpl)
    if by_player:
        self_skipped = False
        for eff in tpl.get("resolve_rewards") or []:
            e = dict(eff)
            if e.get("kind") in ("rel", "rel_tag"):
                if e.get("target") == world.player:
                    self_skipped = True
                    continue
                if not e.get("actor"):
                    e["actor"] = world.player
            effects_mod.apply_effect(world, e, source="situation_resolve")
        if self_skipped:
            effects_mod.apply_effect(world, {"kind": "stat", "stat": "mood", "delta": 5}, source="situation_resolve")
            effects_mod.apply_effect(world, {"kind": "faction", "faction": s.get("region"), "delta": 3}, source="situation_resolve")
        line = (vtpl.get("stage_lines") or {}).get("aftermath_player") or ("你化解了「%s」。" % s["title"])
        world.add_fact("【尘埃落定】%s（由%s化解）" % (s["title"], world.player),
                       visible=0.85, kind="situation_resolved", at=now)
    else:
        for eff in tpl.get("auto_effects") or []:
            effects_mod.apply_effect(world, eff, source="situation_auto")
        line = (vtpl.get("stage_lines") or {}).get("aftermath_auto") or ("「%s」自行告一段落。" % s["title"])
        world.add_fact("【风波平息】%s：%s" % (s["title"], line),
                       visible=0.6, kind="situation_auto", at=now)
        world.narration.append("【风波落幕】%s的「%s」已自行告一段落：%s" % (s["place"], s["title"], line))
    return line


def resolve_situation(world, query, method="help", require_here=False):
    """玩家介入解决一条活跃态势：支持 diplomacy(交涉) / economy(出钱) / help(亲力亲为) / battle(战斗胜利)。"""
    s = find_situation(world, query)
    if not s:
        return False, "当前没有与「%s」相关的活跃态势。" % query
    tpl = _template_of(s["id"])
    if not tpl:
        return False, "该态势缺少配置。"
    me = world.actor(world.player) or {}
    sols = tpl.get("solutions") or {}

    if method == "battle":
        line = _finish_situation(world, s, by_player=True, method="battle")
        return True, line

    spec = sols.get(method)
    if not spec:
        return False, "不支持的介入方式：%s（可用：%s）" % (method, "、".join(sols.keys()))

    if require_here and method != "diplomacy":
        here_p = world.here_place()
        here_reg = effects_mod.region_of_place(here_p)
        if here_p != s.get("place") and here_reg != s.get("region"):
            return False, "「%s」发生在 %s，你现在在 %s，需先前往当地才能亲手处理（或用 diplomacy 托熟人隔空周旋）。" % (
                s["title"], s.get("place"), here_p)

    if method == "diplomacy":
        req = int(spec.get("trust_req", 0))
        ka = tpl.get("key_actor") or ""
        cur_trust = world.trust(world.player, ka) if ka and ka != world.player else req
        if cur_trust < req:
            return False, "与%s的信赖还不够（需要 %d，当前 %d），不妨先多走动或换个法子。" % (ka, req, cur_trust)
    elif method == "economy":
        cost = int(spec.get("coins_cost", 10))
        if int(me.get("coins", 0)) < cost:
            return False, "手头文钱不够（需要 %d 文，当前 %d 文）。" % (cost, int(me.get("coins", 0)))
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "coins", "delta": -cost}, source="situation_cost")
    elif method == "help":
        bc = int(spec.get("body_cost", 8))
        effects_mod.apply_effect(world, {"kind": "stat", "stat": "body", "delta": -bc}, source="situation_cost")

    line = _finish_situation(world, s, by_player=True, method=method)
    return True, line


def tick_situations(world, at):
    """每 6 小时推进一次态势演化与新态势生成（纯逻辑、确定性、0 AI 调用）。"""
    if at % 360 != 0:
        return
    store = _situations_store(world)
    for s in list(store.get("active") or []):
        s["progress"] = min(100, int(s.get("progress", 0)) + 15)
        _sync_stage(world, s, at=at)
    # 若活跃态势不足上限，按概率萌芽新态势
    if len(store.get("active") or []) < MAX_ACTIVE:
        p = 0.65 if not store.get("active") else 0.35
        if world.rnd.random() < p:
            spawn_situation(world, at=at)


def summary_lines(world):
    """供状态卡与 UI 展示的活跃态势简报。"""
    out = []
    for s in active_situations(world):
        st_lbl = STAGE_LABELS.get(s.get("stage"), s.get("stage"))
        out.append("「%s」（%s·%s，进度%d%%）" % (
            s.get("title"), s.get("place"), st_lbl, int(s.get("progress", 0))))
    return out


def detail_lines(world):
    """供 /situation 展示的完整态势面板：现状描写、介入方式与条件、近期落幕风波。"""
    acts = active_situations(world)
    me = world.actor(world.player) or {}
    here_p = world.here_place() if hasattr(world, "here_place") else ""
    here_reg = effects_mod.region_of_place(here_p) if here_p else ""
    out = []
    if not acts:
        out.append("眼下幻想乡风平浪静，暂无特别发酵中的风波。")
    else:
        for s in acts:
            tpl = _view_template(world, _template_of(s["id"]) or {})
            st_key = s.get("stage") or "rumbling"
            st_lbl = STAGE_LABELS.get(st_key, st_key)
            loc_tag = "★此地" if (here_p == s.get("place") or here_reg == s.get("region")) else ("@" + str(s.get("place") or ""))
            role_s = (" · " + tpl["_player_role"]) if tpl.get("_player_role") else ""
            out.append("■「%s」（%s · %s · 进度 %d%% · 关键人物：%s%s）" % (
                s["title"], loc_tag, st_lbl, int(s.get("progress", 0)), s.get("key_actor") or "—", role_s))
            stage_desc = (tpl.get("stage_lines") or {}).get(st_key) or ""
            if stage_desc:
                out.append("   现状：%s" % stage_desc)
            sols = tpl.get("solutions") or {}
            ka = tpl.get("key_actor") or ""
            cur_tr = world.trust(world.player, ka) if (ka and ka != world.player and hasattr(world, "trust")) else 0
            cur_c = int(me.get("coins", 0))
            for mkey, spec in sols.items():
                if mkey == "diplomacy":
                    req = int(spec.get("trust_req", 0))
                    ok_s = "✓" if (ka == world.player or cur_tr >= req) else ("需信赖%d/当前%d" % (req, cur_tr))
                    cond = "信赖≥%d，可隔空周旋，%s" % (req, ok_s)
                elif mkey == "economy":
                    cost = int(spec.get("coins_cost", 300))
                    ok_s = "✓" if cur_c >= cost else "文钱不足"
                    cond = "花费 %d 文，%s" % (cost, ok_s)
                else:
                    bc = int(spec.get("body_cost", 10))
                    cond = "体力 -%d" % bc
                out.append("   · %s：%s（%s）— %s" % (mkey, spec.get("label", mkey), cond, spec.get("desc", "")))
            out.append("   用法：/situation %s <diplomacy|economy|help>" % s["place"])
    hist = (_situations_store(world).get("history") or [])[-2:]
    if hist:
        out.append("── 近期已平息的风波 ──")
        for h in reversed(hist):
            who = "由你化解" if h.get("resolved_by") == "player" else "由当地自行平息"
            out.append("  · 「%s」（%s，%s）" % (h.get("title"), h.get("region"), who))
    return out
