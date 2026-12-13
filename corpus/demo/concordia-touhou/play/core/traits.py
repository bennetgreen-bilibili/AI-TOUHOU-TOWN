# -*- coding: utf-8 -*-
"""play/core/traits.py —— 由行为与传闻自然沉淀的玩家特质/名号系统（P3）。

设计理念：
- 不做“打怪升级”的传统 RPG 数值膨胀，而是把玩家在幻想乡的行事风格沉淀为 1~5 个名号；
- 特质会自动注入 GM 上下文与前端状态栏，让 NPC 根据你的名声给出不同的称呼与态度。
"""

TRAIT_DEFS = [
    {
        "id": "village_regular",
        "label": "人间之里的熟面孔",
        "desc": "村里摊贩与学堂都认得你，买东西与打听消息更方便",
        "check": lambda w: int((w.d.get("factions") or {}).get("人间之里", 0)) >= 20,
    },
    {
        "id": "shrine_patron",
        "label": "神社常客",
        "desc": "常在博丽或守矢神社走动，巫女与神明对你颇为熟稔",
        "check": lambda w: (
            int((w.d.get("factions") or {}).get("博丽神社", 0)) >= 20
            or int((w.d.get("factions") or {}).get("守矢神社", 0)) >= 20
        ),
    },
    {
        "id": "peacemaker",
        "label": "风波调停人",
        "desc": "擅长不动干戈化解纷争，口碑在幻想乡悄悄传开",
        "check": lambda w: (
            int(w.d.get("peace_resolutions") or 0) >= 1
            or any(h.get("resolved_by") == "player" and h.get("method") != "battle"
                   for h in ((w.d.get("situations") or {}).get("history") or []))
        ),
    },
    {
        "id": "danmaku_adept",
        "label": "弹幕好手",
        "desc": "在数场符卡对决中打出了名声，颇受好战角色敬重",
        "check": lambda w: sum(1 for b in (w.d.get("battles") or []) if b.get("outcome") == "won") >= 2,
    },
    {
        "id": "social_butterfly",
        "label": "八面玲珑",
        "desc": "在幻想乡各地广结善缘，去哪儿都有能说上话的熟人",
        "check": lambda w: sum(
            1 for n in (w.d.get("actors") or {})
            if n != w.player and w._rel(w.player, n) >= 25
        ) >= 5,
    },
    {
        "id": "night_walker",
        "label": "夜色常客",
        "desc": "红魔馆、竹林或地底的夜行居民对你并不陌生",
        "check": lambda w: any(
            int((w.d.get("factions") or {}).get(fac, 0)) >= 20
            for fac in ("红魔馆", "永远亭", "地底旧都")
        ),
    },
    {
        "id": "gensokyo_tycoon",
        "label": "幻想乡实业家",
        "desc": "名下产业小有名气，在幻想乡各处颇有商界口碑",
        "check": lambda w: any(
            v.get("owner") == w.player and (int(v.get("level", 1)) >= 2 or int(v.get("total_earned", 0)) >= 10000)
            for v in (w.d.get("ventures") or [])
        ),
    },
    {
        "id": "generous_patron",
        "label": "豪气东家",
        "desc": "出手阔绰、善待帮手或同僚，深得身边人信赖",
        "check": lambda w: any(
            v.get("owner") == w.player and len(v.get("staff") or []) >= 1
            for v in (w.d.get("ventures") or [])
        ),
    },
]


def evaluate_traits(world):
    """根据当前世界事实动态评估玩家名号/特质，写回并返回特质列表。"""
    unlocked = []
    for td in TRAIT_DEFS:
        try:
            if td["check"](world):
                unlocked.append({"id": td["id"], "label": td["label"], "desc": td["desc"]})
        except Exception:
            continue
    unlocked = unlocked[:5]
    world.d["player_traits"] = unlocked
    return unlocked


def trait_labels(world):
    return [t["label"] for t in evaluate_traits(world)]
