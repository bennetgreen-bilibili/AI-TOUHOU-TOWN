# -*- coding: utf-8 -*-
"""play/core/abilities.py —— 东方角色个体特殊能力与多符卡战术定位系统。

设计理念：
- 不做 139 份孤立硬编码，而是将《东方》全员的个体能力（actor["ability"]）归纳为
  10 类贴合一设的能力原型（Archetype），让日常赶路、状态展示、GM 扮演与符卡对决都有实打实的机制体现；
- 同步管理 spellcards.json 的正典符卡库，并为每张符卡赋予清晰的战术定位
  （速攻 / 重炮 / 结界 / 干扰 / 均衡），让多符卡战斗具备真实的取舍深度。
"""

import io
import json
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
_PLAY_DIR = os.path.dirname(_HERE)
_SPELLS_PATH = os.path.join(_PLAY_DIR, "spellcards.json")
_SPELLS_CACHE = None


def load_spellcards():
    """加载并缓存 spellcards.json。"""
    global _SPELLS_CACHE
    if _SPELLS_CACHE is not None:
        return _SPELLS_CACHE
    try:
        with io.open(_SPELLS_PATH, encoding="utf-8") as f:
            raw = json.load(f)
        _SPELLS_CACHE = {
            k: list(v) for k, v in (raw or {}).items()
            if not str(k).startswith("_") and isinstance(v, list)
        }
    except Exception:
        _SPELLS_CACHE = {}
    return _SPELLS_CACHE


def sync_actor_spells(name, actor):
    """将 spellcards.json 中的最新正典符卡同步补齐到角色档案（兼容旧存档）。"""
    if not isinstance(actor, dict):
        return []
    canon = load_spellcards().get(name)
    cur = list(actor.get("spells") or [])
    if canon:
        merged = list(cur)
        for sp in canon:
            if sp not in merged:
                merged.append(sp)
        # 若原本顺序落后于正典清单且全包含，则以正典顺序为准（由浅入深）
        if set(merged) == set(canon):
            merged = list(canon)
        actor["spells"] = merged
        return merged
    return cur


# ==============================================================================
# 1. 符卡战术定位（让多张符卡在战斗中各有分工）
# ==============================================================================

SPELL_STYLES = {
    "quick": {
        "id": "quick",
        "label": "速攻",
        "cost": 13,
        "dmg_mul": 0.84,
        "incoming_mul": 0.85,
        "momentum_gain": 1,
        "weaken_next": False,
        "brief": "低耗抢攻，命中后势头+1",
    },
    "balanced": {
        "id": "balanced",
        "label": "均衡",
        "cost": 18,
        "dmg_mul": 1.00,
        "incoming_mul": 1.00,
        "momentum_gain": 0,
        "weaken_next": False,
        "brief": "攻守兼备，稳健破符",
    },
    "burst": {
        "id": "burst",
        "label": "重炮",
        "cost": 24,
        "dmg_mul": 1.32,
        "incoming_mul": 1.05,
        "momentum_gain": 0,
        "weaken_next": False,
        "brief": "高耗爆发，蓄势破符威力惊人",
    },
    "ward": {
        "id": "ward",
        "label": "结界",
        "cost": 16,
        "dmg_mul": 0.88,
        "incoming_mul": 0.52,
        "momentum_gain": 0,
        "weaken_next": False,
        "brief": "攻防一体，本合大幅减免来袭伤害",
    },
    "disrupt": {
        "id": "disrupt",
        "label": "干扰",
        "cost": 16,
        "dmg_mul": 0.94,
        "incoming_mul": 0.88,
        "momentum_gain": 0,
        "weaken_next": True,
        "brief": "扰乱节拍，削弱对手下合攻势",
    },
}

_WARD_KW = (
    "结界", "鬼缚阵", "护身符", "盾", "屏", "壁", "圣域", "光学迷彩", "龟甲",
    "庇护", "守护", "壶中的天地", "抑制", "超我", "无主之物",
)
_BURST_KW = (
    "梦想封印", "炮", "火花", "莱瓦汀", "冈格尼尔", "核聚变", "核热", "耀斑",
    "悉皆杀", "毁", "永劫斩", "慈航斩", "辟之剑", "大奇迹", "神风", "反魂蝶",
    "百万", "终极", "熔毁", "极乐", "三步必杀", "权现降临", "不死之药", "凯风快晴",
    "全人类", "天地开辟", "星降", "七星之剑", "天魔", "噬龙", "虚无", "邪恶坠落",
    "纯粹", "凤翼天翔", "皇家烈焰", "大年收获", "星辰风暴", "太乙真火", "豪族乱舞",
    "地狱火", "蓬莱玉枝", "幻想乡传说", "肌肉爆炸", "盛宴", "神明所踏",
)
_DISRUPT_KW = (
    "幻世", "幻视", "催眠", "恶梦", "狂梦", "毒", "厄运", "厄符", "暗符",
    "夜符", "夜盲", "夜雀", "声符", "迷", "完美冻结", "私人广场", "逆符", "逆针",
    "逆弓", "怨灵", "蛊毒", "瘴气", "妒符", "沉船", "漩涡", "鬼缚术", "枷符",
    "陷阱", "生神停止", "诅咒", "无声", "丑时", "审判", "罪符", "脑指纹",
    "幻想", "正体不明", "变化", "杀人玩偶", "阿波罗13", "恐怖", "本我", "情绪",
)
_QUICK_KW = (
    "明珠暗投", "星尘", "风符", "疾风", "旋符", "落叶", "步伐", "狂犬", "小弹",
    "探测棒", "投钱", "快门", "冰瀑", "月光", "日光", "星光", "花符", "萤符",
    "现世斩", "飞翔", "博爱", "鳞波", "独行", "太鼓", "弦奏", "管灵", "冥键",
    "连拍", "侦", "凤凰卵", "尾鳍", "开运", "唐伞", "回声", "狂舞", "灰",
)


def classify_spell(spell_name, idx=0, total=1):
    """为单张符卡推断战术定位，返回完整配置字典。"""
    s = str(spell_name or "")
    style_id = None
    if any(k in s for k in _WARD_KW):
        style_id = "ward"
    elif any(k in s for k in _BURST_KW):
        style_id = "burst"
    elif any(k in s for k in _DISRUPT_KW):
        style_id = "disrupt"
    elif any(k in s for k in _QUICK_KW):
        style_id = "quick"
    else:
        if total >= 2 and idx == total - 1:
            style_id = "burst"
        elif total >= 3 and idx == 0:
            style_id = "quick"
        else:
            style_id = "balanced"
    info = dict(SPELL_STYLES[style_id])
    info["name"] = s
    return info


def build_spell_loadout(name, actor=None, fallback_spells=None):
    """构建角色在战斗中可用的符卡组（确保至少 2 张有区分度的招式，优先使用正典符卡）。"""
    a = actor if isinstance(actor, dict) else {}
    raw = list(a.get("spells") or [])
    if not raw:
        raw = list(load_spellcards().get(name) or [])
    if not raw and fallback_spells:
        raw = list(fallback_spells)
    if not raw:
        ab = str(a.get("ability") or "").strip()
        ab_clean = ab.replace("程度的能力", "").replace("的能力", "").rstrip("的，。")
        if ab_clean and len(ab_clean) <= 6:
            raw = [
                "%s · %s演武" % (name, ab_clean),
                "%s · 秘传终符" % name,
            ]
        elif ab_clean:
            prof = classify_ability(name, a)
            plab = prof.get("passive_label") or "秘法"
            raw = [
                "%s · %s演武" % (name, plab),
                "%s · 秘传终符" % name,
            ]
        else:
            raw = [
                "灵符「一击必中」",
                "%s · 秘传终符" % (name or "幻想"),
            ]

    cards = [classify_spell(sp, i, len(raw)) for i, sp in enumerate(raw[:4])]
    # 若多张卡落入完全同一风格，微调首/末卡保证有战术区分
    if len(cards) >= 2 and len({c["id"] for c in cards}) == 1:
        if cards[0]["id"] != "quick":
            first_name = cards[0]["name"]
            cards[0] = dict(SPELL_STYLES["quick"])
            cards[0]["name"] = first_name
        if cards[-1]["id"] != "burst":
            last_name = cards[-1]["name"]
            cards[-1] = dict(SPELL_STYLES["burst"])
            cards[-1]["name"] = last_name
    return cards


# ==============================================================================
# 2. 角色个体特殊能力原型（Archetype）
# ==============================================================================

ARCHETYPES = {
    "space": {
        "id": "space",
        "label": "空间·境界",
        "passive_label": "隙间步法",
        "passive_desc": "跨地赶路大幅提速；战中擦弹回灵 +3 且更易避险",
        "travel_mul": 0.45,
        "can_blink": False,
        "spell_dmg_mul": 1.00,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 1.00,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 3,
        "counter_dmg_bonus": 0,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 0.96,
        "start_momentum": 0,
        "shop_discount": 0.0,
    },
    "time": {
        "id": "time",
        "label": "时间·须臾",
        "passive_label": "瞬息先机",
        "passive_desc": "赶路省时；开战自带 1 点势头，符卡耗灵 -2",
        "travel_mul": 0.60,
        "can_blink": False,
        "spell_dmg_mul": 1.04,
        "spell_cost_delta": -2,
        "guard_dmg_mul": 1.00,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 2,
        "counter_dmg_bonus": 0,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 1.00,
        "start_momentum": 1,
        "shop_discount": 0.0,
    },
    "barrier": {
        "id": "barrier",
        "label": "灵气·结界",
        "passive_label": "澄明护持",
        "passive_desc": "结界防线更稳（受击 -20% 且额外回灵 +3）",
        "travel_mul": 1.00,
        "can_blink": False,
        "spell_dmg_mul": 1.02,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 0.80,
        "guard_spirit_bonus": 3,
        "graze_spirit_bonus": 0,
        "counter_dmg_bonus": 0,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 0.96,
        "start_momentum": 0,
        "shop_discount": 0.0,
    },
    "power": {
        "id": "power",
        "label": "破坏·强攻",
        "passive_label": "刚猛威压",
        "passive_desc": "符卡与强攻伤害 +12%，正面压制力极强",
        "travel_mul": 1.00,
        "can_blink": False,
        "spell_dmg_mul": 1.12,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 1.00,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 0,
        "counter_dmg_bonus": 3,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 1.00,
        "start_momentum": 0,
        "shop_discount": 0.0,
    },
    "element": {
        "id": "element",
        "label": "元素·天象",
        "passive_label": "万象调律",
        "passive_desc": "符卡耗灵 -2，势头爆发与元素奇招威力提升",
        "travel_mul": 0.90,
        "can_blink": False,
        "spell_dmg_mul": 1.06,
        "spell_cost_delta": -2,
        "guard_dmg_mul": 1.00,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 0,
        "counter_dmg_bonus": 0,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 1.00,
        "start_momentum": 0,
        "shop_discount": 0.0,
    },
    "illusion": {
        "id": "illusion",
        "label": "幻术·精神",
        "passive_label": "迷心惑影",
        "passive_desc": "扰乱对手准头，来袭弹幕伤害降低 10%",
        "travel_mul": 1.00,
        "can_blink": False,
        "spell_dmg_mul": 1.00,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 0.95,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 2,
        "counter_dmg_bonus": 0,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 0.90,
        "start_momentum": 0,
        "shop_discount": 0.0,
    },
    "fate": {
        "id": "fate",
        "label": "命运·福祸",
        "passive_label": "趋吉避凶",
        "passive_desc": "市集交易偶得优待；战中危急时刻更易逢凶化吉",
        "travel_mul": 1.00,
        "can_blink": False,
        "spell_dmg_mul": 1.05,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 0.90,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 2,
        "counter_dmg_bonus": 2,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 0.94,
        "start_momentum": 0,
        "shop_discount": 0.10,
    },
    "alchemy": {
        "id": "alchemy",
        "label": "医药·造物",
        "passive_label": "精研器药",
        "passive_desc": "吃食与药丸回复效果 +25%，善用随身器具",
        "travel_mul": 1.00,
        "can_blink": False,
        "spell_dmg_mul": 1.00,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 0.95,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 0,
        "counter_dmg_bonus": 0,
        "counter_spirit_bonus": 0,
        "item_heal_mul": 1.25,
        "enemy_dmg_mul": 1.00,
        "start_momentum": 0,
        "shop_discount": 0.05,
    },
    "insight": {
        "id": "insight",
        "label": "洞察·博闻",
        "passive_label": "见微知著",
        "passive_desc": "精准克制拆招时额外造成 +5 伤害并回灵 +2",
        "travel_mul": 1.00,
        "can_blink": False,
        "spell_dmg_mul": 1.00,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 0.95,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 1,
        "counter_dmg_bonus": 5,
        "counter_spirit_bonus": 2,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 0.96,
        "start_momentum": 0,
        "shop_discount": 0.05,
    },
    "rhythm": {
        "id": "rhythm",
        "label": "音律·巧技",
        "passive_label": "灵动节拍",
        "passive_desc": "身法轻快，擦弹与牵制额外回灵 +2",
        "travel_mul": 0.92,
        "can_blink": False,
        "spell_dmg_mul": 1.02,
        "spell_cost_delta": 0,
        "guard_dmg_mul": 1.00,
        "guard_spirit_bonus": 0,
        "graze_spirit_bonus": 2,
        "counter_dmg_bonus": 2,
        "counter_spirit_bonus": 1,
        "item_heal_mul": 1.00,
        "enemy_dmg_mul": 0.98,
        "start_momentum": 0,
        "shop_discount": 0.0,
    },
}

# 明确角色覆盖（高精度保证核心人气角色的机制贴合一设）
_EXACT_ARCHETYPE = {
    # 空间·境界
    "八云紫": "space",
    "小野塚小町": "space",
    "绵月丰姬": "space",
    "摩多罗隐岐奈": "space",
    "霍青娥": "space",
    "清兰": "space",
    "宇佐见堇子": "space",
    # 时间·须臾
    "十六夜咲夜": "time",
    "蓬莱山辉夜": "time",
    # 灵气·结界
    "博丽灵梦": "barrier",
    "东风谷早苗": "barrier",
    "八坂神奈子": "barrier",
    "洩矢诹访子": "barrier",
    "四季映姬·夜摩仙那度": "barrier",
    "绵月依姬": "barrier",
    "坂田合欢": "barrier",
    "高丽野阿吽": "barrier",
    # 破坏·强攻
    "雾雨魔理沙": "power",
    "芙兰朵露·斯卡蕾特": "power",
    "灵乌路空": "power",
    "星熊勇仪": "power",
    "伊吹萃香": "power",
    "风见幽香": "power",
    "红美铃": "power",
    "魂魄妖梦": "power",
    "比那名居天子": "power",
    "骊驹早鬼": "power",
    "姬虫百百世": "power",
    "云居一轮": "power",
    "天火人血枪": "power",
    "鬼人正邪": "power",
    "纯狐": "power",
    "日白残无": "power",
    # 元素·天象
    "帕秋莉·诺蕾姬": "element",
    "琪露诺": "element",
    "蕾蒂·霍瓦特洛克": "element",
    "射命丸文": "element",
    "河城荷取": "element",
    "村纱水蜜": "element",
    "永江衣玖": "element",
    "苏我屠自古": "element",
    "物部布都": "element",
    "藤原妹红": "element",
    "秋静叶": "element",
    "秋穰子": "element",
    "若鹭姬": "element",
    "大妖精": "element",
    "山城高岭": "element",
    "饭纲丸龙": "element",
    # 幻术·精神
    "铃仙·优昙华院·因幡": "illusion",
    "古明地觉": "illusion",
    "古明地恋": "illusion",
    "米斯蒂娅·萝蕾拉": "illusion",
    "克劳恩皮丝": "illusion",
    "哆来咪·苏伊特": "illusion",
    "秦心": "illusion",
    "水桥帕露西": "illusion",
    "封兽鵺": "illusion",
    "二岩猯藏": "illusion",
    "露米娅": "illusion",
    "桑尼米尔克": "illusion",
    "露娜切露德": "illusion",
    "西行寺幽幽子": "illusion",
    "吉吊八千慧": "illusion",
    "奥野田美宵": "illusion",
    "驹草山如": "illusion",
    "渡里贝子": "illusion",
    "宫出口瑞灵": "illusion",
    # 命运·福祸
    "蕾米莉亚·斯卡蕾特": "fate",
    "因幡天为": "fate",
    "键山雏": "fate",
    "稀神探女": "fate",
    "依神紫苑": "fate",
    "依神女苑": "fate",
    "寅丸星": "fate",
    "豪德寺三花": "fate",
    "天弓千亦": "fate",
    # 医药·造物
    "八意永琳": "alchemy",
    "梅蒂欣·梅兰可莉": "alchemy",
    "森近霖之助": "alchemy",
    "爱丽丝·玛格特洛依德": "alchemy",
    "八云蓝": "alchemy",
    "埴安神袿姬": "alchemy",
    "玉造魅须丸": "alchemy",
    "茨木华扇": "alchemy",
    "庭渡久侘歌": "alchemy",
    "宫古芳香": "alchemy",
    "铃瑚": "alchemy",
    "饕餮尤魔": "alchemy",
    "圣白莲": "alchemy",
    "少名针妙丸": "alchemy",
    # 洞察·博闻
    "稗田阿求": "insight",
    "本居小铃": "insight",
    "丰聪耳神子": "insight",
    "上白泽慧音": "insight",
    "犬走椛": "insight",
    "斯塔萨菲雅": "insight",
    "娜兹玲": "insight",
    "小恶魔": "insight",
    "姬海棠果": "insight",
    "丁礼田舞": "insight",
    "尔子田里乃": "insight",
    "菅牧典": "insight",
}

# 真正能跨地瞬移/隙间直达的角色
_BLINK_ACTORS = frozenset(("八云紫", "绵月丰姬", "摩多罗隐岐奈"))


def classify_ability(name, actor=None):
    """根据角色名与 ability 文本返回能力原型与机制参数。"""
    a = actor if isinstance(actor, dict) else {}
    ab = str(a.get("ability") or "").strip()

    aid = _EXACT_ARCHETYPE.get(name)
    if not aid:
        if any(k in ab for k in ("界线", "距离", "门扉", "异次元", "连接", "穿墙", "墙壁", "超能力")):
            aid = "space"
        elif any(k in ab for k in ("时间", "须臾", "永远")):
            aid = "time"
        elif any(k in ab for k in ("灵气", "奇迹", "圣域", "神佛", "神灵", "黑白", "乾", "坤", "阻止变化")):
            aid = "barrier"
        elif any(k in ab for k in ("破坏", "核", "怪力", "剑术", "脚力", "虚无", "翻转", "血与火", "噬龙")):
            aid = "power"
        elif any(k in ab for k in ("冷气", "寒冷", "火", "水", "风", "雷", "雪", "雾", "花", "红叶", "丰收", "山河", "星空", "森林")):
            aid = "element"
        elif any(k in ab for k in ("疯狂", "发狂", "读心", "无意识", "梦", "感情", "记忆", "精神", "嫉妒", "黑暗", "光线", "声音", "变化", "原形", "海市蜃楼", "意志")):
            aid = "illusion"
        elif any(k in ab for k in ("命运", "厄运", "不幸", "招财", "财产", "逆转", "所有权", "幸运")):
            aid = "fate"
        elif any(k in ab for k in ("药", "毒", "治愈", "人偶", "偶像", "勾玉", "式神", "吸收", "吃", "团子", "魔法", "物品")):
            aid = "alchemy"
        elif any(k in ab for k in ("千里", "感应", "过目不忘", "倾听", "历史", "文字", "书籍", "寻物", "念写", "弱点", "解读")):
            aid = "insight"
        else:
            aid = "rhythm"

    prof = dict(ARCHETYPES[aid])
    prof["ability_text"] = ab
    if name in _BLINK_ACTORS:
        prof["can_blink"] = True
        prof["travel_mul"] = 0.25
    return prof


def ability_summary(name, actor=None):
    """给角色面板和状态卡用的简短能力机制说明。"""
    prof = classify_ability(name, actor)
    ab = prof.get("ability_text") or ""
    if not ab:
        return ""
    return "%s（%s·%s：%s）" % (ab, prof["label"], prof["passive_label"], prof["passive_desc"])


def npc_ability_snippet(name, actor=None):
    """给同房 NPC 状态卡用的简短能力标签（10~14字，省 token 又能触发 GM 扮演）。"""
    a = actor if isinstance(actor, dict) else {}
    ab = str(a.get("ability") or "").strip()
    if not ab:
        return ""
    # 去掉常见冗余尾巴，保持紧凑
    ab = ab.replace("的能力", "").rstrip("的，。")
    if len(ab) > 14:
        ab = ab[:13] + "…"
    return ab
