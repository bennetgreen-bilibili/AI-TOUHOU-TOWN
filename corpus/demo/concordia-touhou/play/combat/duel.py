# -*- coding: utf-8 -*-
"""combat/duel.py —— 东方「符卡规则」文字回合博弈引擎（纯逻辑，零 UI 依赖）。

设计理念：
- 还原《东方求闻史纪》中的符卡对决礼仪：敌方每回合亮出清晰征兆，玩家以
  「擦弹周旋 / 宣言符卡 / 灵力结界 / 寻常弹幕或道具 / 自由奇招」见招拆招；
- 深度联动日常状态：读取并写回真实灵力、受带伤/醉意/好感/昼夜影响、可消耗背包吃食/药丸；
- 角色招式描写与克制反馈按具体角色意象定制，全程留在文字心流中，桌面与手机端共用。
"""

import random

from core._shared import (
    consume_item_from_bag, item_cooldown_spec, item_is_consumable, item_usage_tag,
)
from core import abilities as abilities_mod

MAX_ROUNDS = 8
SPELL_COST = 18

# 四种清晰可预判的敌方意图（构成「读招 → 拆招」策略闭环）
INTENTS = {
    "volley": {
        "label": "密弹压制",
        "hint": "弹海铺天盖地，正面硬拼极易吃亏，空隙只在弹幕边缘",
        "dmg": 24,
        "counter": "graze",
    },
    "focus": {
        "label": "狙击强攻",
        "hint": "灵力凝于一点直锁要害，闪避难逃其锋，须以守为攻",
        "dmg": 30,
        "counter": "guard",
    },
    "feint": {
        "label": "游走试探",
        "hint": "步法松散、意在试探，正是抢占先手压制的良机",
        "dmg": 16,
        "counter": "spell",
    },
    "charge": {
        "label": "蓄灵咏唱",
        "hint": "周身灵光急聚、空门大开，若不趁机打断，下合必迎重击",
        "dmg": 10,
        "counter": "spell",
    },
}

# 角色专属招式意象（按意图展现不同东方风味，未收录角色用通用优雅描写）
ENEMY_FLAVOR = {
    "东风谷早苗": {
        "volley": "早苗轻旋御币，五芒星光如骤雨般在风中铺开，卷起满地落叶。",
        "focus": "她合掌低吟祝词，一道青白神风骤然收束，直逼你面门而来。",
        "feint": "早苗踏风掠过半空，袖间散出几缕试探性的星弹，笑意从容。",
        "charge": "她高举起御币，周身云气翻涌，星辉正飞快向掌心聚拢！",
    },
    "雾雨魔理沙": {
        "volley": "魔理沙斜骑扫帚划出一道弧线，五彩星尘弹幕劈头盖脸洒了下来。",
        "focus": "她把迷你八卦炉稳稳端平，炉口白炽光芒大盛，显然要轰出一记重炮！",
        "feint": "魔理沙压低帽檐绕着场边疾掠，随手甩出几发刁钻的激光试探虚实。",
        "charge": "「接好咯！」她将八卦炉举过肩头，炽热魔力发出嗡嗡低鸣！",
    },
    "十六夜咲夜": {
        "volley": "银光一闪，数十柄飞刀在半空定格半瞬，随即如寒雨般封死退路。",
        "focus": "怀表发出清脆一响，几道赤红银刃贴着视线死角悄无声息刺来！",
        "feint": "咲夜步履轻盈地横移半步，指尖几枚银针封住了你惯常的走位。",
        "charge": "她垂眸按住怀表表冠，四周空气骤然一凝，仿佛连风声都要停住！",
    },
    "魂魄妖梦": {
        "volley": "白楼剑轻颤，细密如樱瓣的剑气在庭院里织成一片寒网。",
        "focus": "妖梦沉腰收刀，楼观剑脊泛起雪亮寒芒，蓄势待发的一斩直锁咽喉！",
        "feint": "半灵绕着她盘旋一圈，妖梦脚步微错，试探着逼近你的身位。",
        "charge": "她双刀并立身前，庭院落樱瞬间悬停半空，剑意正节节攀升！",
    },
    "琪露诺": {
        "volley": "琪露诺叉腰大笑，无数晶莹尖锐的冰锥从四周冷雾里齐齐射出！",
        "focus": "她鼓起腮帮子凝出一块巨大的棱形冰枪，呼啸着朝你砸来！",
        "feint": "冰妖精在半空滴溜溜转了两圈，胡乱撒出一把叮当作响的碎冰。",
        "charge": "「看我最强的一招！」寒气骤降，湖面般的霜纹在她周身疯狂蔓延！",
    },
    "芙兰朵露·斯卡蕾特": {
        "volley": "七彩翼晶叮咚轻响，璀璨却危险的绯红弹幕如万花筒般绽开。",
        "focus": "芙兰歪着头伸出指尖，一缕炽烈得像火剑般的光束骤然劈落！",
        "feint": "她咯咯笑着在空中一晃，分出几道真假难辨的残影绕向你身侧。",
        "charge": "「这个游戏真好玩——」她张开双臂，空气里浮起令人心悸的红光！",
    },
    "蕾米莉亚·斯卡蕾特": {
        "volley": "蝠翼轻振，猩红如酒的圆弹化作华丽而致命的扇面铺压下来。",
        "focus": "蕾米莉亚指间凝出一杆绯红长枪，带着撕裂夜空的威压破空掷出！",
        "feint": "她优雅地晃了晃指尖，几道血色链弹封住了外围空隙。",
        "charge": "猩红之月的虚影在她身后悄然浮现，整座大厅的威压陡然沉重！",
    },
    "露米娅": {
        "volley": "漆黑雾气翻滚着吐出成片暗红光弹，连落脚处的石板都被阴影吞没。",
        "focus": "露米娅平举双臂猛地前扑，一团凝实的暗影光球挟着冷风撞来！",
        "feint": "她在黑雾里忽隐忽现，只甩出几颗慢悠悠却不好捉摸的暗弹。",
        "charge": "黑雾迅速向她掌心坍缩，周围的光线仿佛一下子暗了大半！",
    },
    "八坂神奈子": {
        "volley": "四根御柱虚影轰然立起，厚重如山岚的神威弹幕层层压下。",
        "focus": "神奈子袖袍一挥，一道携着雷鸣的御柱直坠而下，气势骇人！",
        "feint": "山神负手悬于高处，随手洒下几轮规整却沉稳的环状弹幕。",
        "charge": "她背后的注连绳猎猎作响，漫山风雷正朝她掌中汇聚！",
    },
    "八意永琳": {
        "volley": "长弓轻鸣，化作银河般的箭雨沿着精密轨道交错织落。",
        "focus": "永琳双眸微眯，一箭贯穿重重弹幕，精准封向你的必经之路！",
        "feint": "她从容退开半步，几枚药瓶虚影在半空炸开细碎的星光试探。",
        "charge": "月辉般澄澈的灵力在弓弦上拉满，星象阵图缓缓展开！",
    },
    "藤原妹红": {
        "volley": "炽白凤凰火顺着气流炸开，满场火星如夏夜烟火般席卷而来。",
        "focus": "妹红踏步腾空，双翼燃起烈焰，化作一道赤红火柱迎面撞来！",
        "feint": "她甩了甩衣袖，几簇跳跃的火苗封住了左右闪避的空地。",
        "charge": "「热身结束了！」不死鸟的羽翼在她身后彻底舒展，热浪扑面！",
    },
    "博丽灵梦": {
        "volley": "红白御札如漫天花雨般四散旋开，看似随性却暗合阵势。",
        "focus": "灵梦手腕一抖，数枚阴阳玉带着凌厉灵压直逼你胸前！",
        "feint": "她轻飘飘在半空折转，几张追踪灵符不紧不慢地绕向你身侧。",
        "charge": "红白巫女并指结印，耀眼的博丽灵光在她周身层层绽放！",
    },
    "帕秋莉·诺蕾姬": {
        "volley": "魔导书哗啦翻页，火水木金土五色弹幕沿着精妙几何轨交织铺开。",
        "focus": "她轻咳一声点出指尖，一道炽烈如日轮的光柱穿透书架尘埃射来！",
        "feint": "帕秋莉静静悬浮原地，几枚幽蓝水弹划出刁钻弧线试探虚实。",
        "charge": "七曜魔力在魔导书上空飞速旋转，空气顿时沉重而灼热！",
    },
    "八云紫": {
        "volley": "一道道漆黑隙间在四周悄然裂开，无数紫红光弹从死角鱼贯涌出。",
        "focus": "紫轻摇折扇，半空隙间骤然张大，凌厉的境界光束直锁要害！",
        "feint": "她掩口轻笑，身影在隙间里若隐若现，几道散弹不紧不慢地封住退路。",
        "charge": "「动与静的境界，可要看仔细了。」四周空间开始发出细微的扭曲声！",
    },
    "西行寺幽幽子": {
        "volley": "粉白樱瓣与幽蓝蝶弹如春风过境般绵密铺开，美得令人屏息。",
        "focus": "幽幽子折扇轻指，一群苍白冥蝶收束成线，无声无息扑向你面门！",
        "feint": "她优雅地旋身半圈，几缕游魂般的青色光弹随风飘来。",
        "charge": "巨大的幽冥樱影在她身后缓缓盛开，漫天蝶光正向掌心聚拢！",
    },
    "爱丽丝·玛格特洛依德": {
        "volley": "十余具人偶齐齐展臂，红蓝交错的丝线弹幕织成密不透风的罗网。",
        "focus": "上海人偶提枪疾冲，借着魔力丝线牵引直刺你的破绽！",
        "feint": "爱丽丝指尖轻弹魔丝，几具人偶绕到侧翼射出试探性激光。",
        "charge": "魔导书光辉大盛，整排人偶同时举起光枪进入齐射阵型！",
    },
    "射命丸文": {
        "volley": "团扇一挥，狂风卷着漫天红叶与风刃弹幕劈头盖脸压了下来。",
        "focus": "文文身影瞬间拉出一道残影，挟着音爆般的罡风直冲你而来！",
        "feint": "她一边在半空绕圈一边举起相机咔嚓一闪，顺手甩出几道风弹。",
        "charge": "「抓拍到好角度了！」旋风在她脚下急速盘旋，风压骤然飙升！",
    },
    "铃仙·优昙华院·因幡": {
        "volley": "绯红眼眸微微一闪，视野里的弹幕瞬间重影交错、真假难辨。",
        "focus": "铃仙抬手指尖连点，几发锐利的月面波弹沿着诡异折线直逼要害！",
        "feint": "她轻巧后跃，几道淡紫催眠波纹在空气里荡开试探步法。",
        "charge": "赤色瞳光骤然炽盛，四周景物仿佛都在狂气波长里微微晃动！",
    },
    "伊吹萃香": {
        "volley": "葫芦口倾出漫天密弹，大大小小的光球像骤雨般砸满全场。",
        "focus": "萃香咧嘴一笑，手中灵力骤然凝成一颗沉重无比的巨岩光球砸来！",
        "feint": "她摇摇晃晃灌了口酒，随手甩出几串捉摸不定的酒雾弹幕。",
        "charge": "「这才像话嘛！」鬼族的恐怖怪力与雾气在她周身轰然沸腾！",
    },
    "比那名居天子": {
        "volley": "绯想之剑挥出漫天彩霞般的灵气弹，伴着要石虚影层层压下。",
        "focus": "天子高举绯想之剑劈落，一道赤金剑气携着地鸣直斩而来！",
        "feint": "她踩着要石居高临下俯视，随手洒下几轮带着挑衅意味的环弹。",
        "charge": "「尝尝天人的气魄吧！」绯色云霞在她头顶翻涌汇聚，威势骇人！",
    },
    "古明地觉": {
        "volley": "第三只眼幽光微闪，竟化出你熟悉的心象弹幕铺天盖地涌来。",
        "focus": "觉轻声叹息，数道粉蓝心波精准预判了你的落脚点直刺而来！",
        "feint": "她抱臂静立，几圈缓缓扩散的心形光弹封住了外围走位。",
        "charge": "「让我看看，你心里最怕的弹幕是什么呢？」第三只眼骤然亮起！",
    },
    "古明地恋": {
        "volley": "无意识绽放的蔷薇弹幕毫无章法地满场乱飞，反倒更难捉摸。",
        "focus": "恋恋蹦跳着贴近过来，几道冷不防的暗红玫瑰刺直戳破绽！",
        "feint": "她哼着小调在视野边缘飘忽游走，洒下几串轻飘飘的心弹。",
        "charge": "「好玩的游戏要开始咯～」无数荆棘与蔷薇光影在她身后铺开！",
    },
    "灵乌路空": {
        "volley": "控制棒轰然作响，炽白耀眼的核热光弹如烈日碎屑般倾泻而下！",
        "focus": "阿空举起右臂控制棒，一颗刺目炽热的迷你太阳呼啸着砸向你！",
        "feint": "她拍动黑翼在半空盘旋，甩出几轮滚烫的橙红火球试探。",
        "charge": "警告般的蜂鸣响彻全场，刺目的白炽核热正在她掌心急剧膨胀！",
    },
    "圣白莲": {
        "volley": "超人卷轴自行展开，金紫交辉的法轮弹幕如莲华般层层绽放。",
        "focus": "白莲合十念诵真言，身影化作紫电般的残光欺身压来！",
        "feint": "她乘着柔和佛光游走外圈，洒下几道规整优雅的莲瓣弹。",
        "charge": "魔导卷轴辉光大作，浩荡而温暖的魔力在她周身节节攀升！",
    },
    "丰聪耳神子": {
        "volley": "七星剑轻划，十道璀璨金光如诏令般在半空织出华丽光网。",
        "focus": "神子目光如炬，七星剑直指你的破绽，一道凌厉金芒破空而来！",
        "feint": "她从容踱步，几道灵巧的星芒弹幕试探着逼近你的身位。",
        "charge": "「来，让我听听你的愿望吧！」万千圣光在她身后如星河聚拢！",
    },
}

DEFAULT_FLAVOR = {
    "volley": "{enemy}扬手洒出大片交错弹幕，密密麻麻的光点瞬间铺满视野。",
    "focus": "{enemy}目光一凝，将灵力收束成一道凌厉光束直逼你的要害！",
    "feint": "{enemy}轻盈游走，甩出几道节奏刁钻的弹幕试探你的步法。",
    "charge": "{enemy}深吸一口气，周身灵光剧烈翻涌，正在蓄势准备强力一击！",
}


# 规则模式下的自由奇招关键词（--no-ai 或模型降级时也能写出彩）
FREE_MOVE_PATTERNS = [
    (("茶", "热", "火", "烤", "暖"), "火热奇招",
     "你灵机一动借势扬起一股热气，竟把对方的弹幕节奏搅乱了半拍！", 24, 6, 1),
    (("帽", "裙", "发", "眼", "晃", "假动作", "佯攻", "虚晃"), "声东击西",
     "你故意卖了个破绽虚晃一招，对方果然微微一愣，露出了难得的空档！", 22, 4, 1),
    (("绕", "背", "后", "贴", "钻", "滑", "借风", "飞"), "身法巧取",
     "你贴着弹幕边缘顺风切入死角，轻巧地化解了正面压力并顺手回敬一击！", 18, 2, 1),
    (("劝", "聊", "停", "说", "笑", "谈", "茶点", "请客", "赔"), "以话破局",
     "你一边轻巧避弹一边抛出一句意想不到的调侃，对方的攻势肉眼可见地缓了下来！", 16, 4, 1),
    (("酒", "醉", "摇", "飘"), "醉步奇袭",
     "你借着几分飘忽的步法左右摇晃，反倒让对手摸不准落点，趁机抢回主动！", 19, 5, 1),
]


# 规则模式下不讲武德/失礼招数关键词（战术上可能打乱节奏，但会显著拉低对手好感与评价）
RUDE_FREE_KEYWORDS = (
    "撒灰", "扬沙", "丢泥", "扔泥", "吐口水", "骂", "辱骂", "脏话",
    "偷袭", "阴招", "掀桌", "砸烂", "踢裆", "耍赖", "耍无赖", "咬人", "泼脏水",
)

# 规则模式下明显越界/凭空编造的词（除非角色能力里真包含对应词）
IMPOSSIBLE_CLAIMS = (
    ("核弹", "导弹", "宇宙飞船", "外星人", "坦克", "机枪", "秒杀", "一拳打死", "无敌", "直接赢"),
    ("暂停时间", "时间停止", "时停"),
    ("瞬移", "空间传送"),
)


class SpellDuel(object):
    """一场东方符卡规则回合博弈。"""

    def __init__(self, spec, world=None, seed=17):
        self.spec = dict(spec or {})
        self.world = world
        self.seed = int(self.spec.get("seed", seed))
        self.rng = random.Random(self.seed)

        self.enemy_name = self.spec.get("enemy") or "对手"
        self.player_name = (getattr(world, "player", "") if world is not None else "") or self.spec.get("player") or "你"

        me = (world.actor(world.player) if world is not None else None) or {}
        en = (world.actor(self.enemy_name) if world is not None else None) or {}

        # 个体特殊能力原型与被动机制
        self.player_ab = abilities_mod.classify_ability(self.player_name, me)
        self.enemy_ab = abilities_mod.classify_ability(self.enemy_name, en)

        # 多符卡配置（若 spec 明确传入列表则优先使用，否则从角色档案与正典库补全）
        raw_p_spells = list(self.spec.get("player_spells") or [])
        if raw_p_spells:
            self.player_spells = [
                abilities_mod.classify_spell(sp, i, len(raw_p_spells))
                for i, sp in enumerate(raw_p_spells[:4])
            ]
        else:
            fb_p = [self.spec.get("player_spell")] if self.spec.get("player_spell") else None
            self.player_spells = abilities_mod.build_spell_loadout(
                self.player_name, me, fallback_spells=fb_p
            )
        self.player_spell = self.spec.get("player_spell") or (
            self.player_spells[0]["name"] if self.player_spells else "灵符「一击必中」"
        )

        raw_e_spells = list(self.spec.get("enemy_spells") or [])
        if raw_e_spells:
            self.enemy_spells = list(raw_e_spells)
        else:
            fb_e = [self.spec.get("spell_name")] if self.spec.get("spell_name") else None
            e_loadout = abilities_mod.build_spell_loadout(
                self.enemy_name, en, fallback_spells=fb_e
            )
            self.enemy_spells = [c["name"] for c in e_loadout]
        if self.spec.get("spell_name") and self.spec.get("spell_name") not in self.enemy_spells:
            self.enemy_spells.append(self.spec.get("spell_name"))
        self.enemy_spell = self.spec.get("spell_name") or (
            self.enemy_spells[-1] if self.enemy_spells else ("%s · 秘传符卡" % self.enemy_name)
        )
        self.enemy_spell_stage = 0  # 0=常规 1=一符 2=终符

        # 敌我数值：直接与日常体征和战斗难度挂钩
        diff_stars = int(self.spec.get("difficulty", 2) or 2)
        hp_scale = 1.35 + diff_stars * 0.08
        self.e_hp_max = max(65, int(round(float(self.spec.get("enemy_hp", 80)) * hp_scale)))
        self.e_hp = self.e_hp_max
        self.p_hp_max = 100
        body = int(me.get("body", 80) or 80)
        self.p_hp = self.p_hp_max if body >= 40 else max(48, body + 28)
        self.p_spirit = int(me.get("spirit", 60) or 60)
        self._init_spirit = self.p_spirit
        self._item_spirit_gain = 0
        self.drunk = int(me.get("drunk", 0) or 0)
        self.momentum = int(self.player_ab.get("start_momentum", 0))
        self.graze_count = 0
        self.hits_taken = 0
        self.round = 1
        self.state = "running"  # running | won | lost | timeout | closed
        self.spell_active = False
        self.charged_next = False
        self.enemy_weakened = False
        self.notes = list(self.spec.get("notes") or [])
        self.history = []
        self.used_free_tags = {}
        self.item_cd = {}  # 战中道具回合冷却 {label: remaining_rounds}
        self.free_aff = 0
        self.free_trust = 0
        self.free_impressions = []

        # 难度缩放（1★ 温和，3★+ 有明显压迫感；叠加我方特殊能力对敌方弹幕的削弱）
        self.e_dmg_mul = (0.78 + diff_stars * 0.16) * float(self.player_ab.get("enemy_dmg_mul", 1.0))
        self.intent = self._roll_intent()

    # ------------------------------------------------------------------ 敌方招式与预告
    def _roll_intent(self):
        if self.charged_next:
            self.charged_next = False
            return "focus"
        if self.spell_active and self.rng.random() < 0.35:
            return "charge"
        pool = ("volley", "focus", "feint", "charge")
        weights = (0.35, 0.25, 0.25, 0.15) if not self.spell_active else (0.35, 0.35, 0.15, 0.15)
        r = self.rng.random()
        acc = 0.0
        for k, w in zip(pool, weights):
            acc += w
            if r <= acc:
                return k
        return "volley"

    def telegraph(self):
        """生成当前回合的敌方征兆与东方风描写。"""
        info = INTENTS[self.intent]
        flav = ENEMY_FLAVOR.get(self.enemy_name) or DEFAULT_FLAVOR
        scene = flav.get(self.intent, DEFAULT_FLAVOR[self.intent]).format(enemy=self.enemy_name)
        if self.charged_next:
            scene += "（上一轮的蓄力已臻顶峰，这一击威力惊人！）"
        return {
            "round": self.round,
            "max_rounds": MAX_ROUNDS,
            "intent": self.intent,
            "intent_label": info["label"],
            "hint": info["hint"],
            "scene": scene,
            "spell_active": self.spell_active,
            "enemy_spell": self.enemy_spell if self.spell_active else "",
        }

    def available_food(self):
        """检查玩家背包里可用的吃食/药丸。"""
        if self.world is None:
            return None
        for it in (self.world.items_of() or []):
            if it.get("kind") in ("food", "drink"):
                return it
        return None

    def spell_cost(self, card):
        """计算某张符卡的实际耗灵（计入角色能力修正）。"""
        base = int((card or {}).get("cost", SPELL_COST))
        delta = int(self.player_ab.get("spell_cost_delta", 0))
        return max(8, base + delta)

    def _spell_option_label(self, card):
        cost = self.spell_cost(card)
        burst_tag = "，★势头爆发" if self.momentum >= 2 else ""
        return "宣言符卡[%s]：%s（耗灵 %d｜%s%s）" % (
            card.get("label", "均衡"), card.get("name", self.player_spell),
            cost, card.get("brief", ""), burst_tag,
        )

    def options(self):
        """返回当前回合给玩家展示的按钮选项（1~4 保持经典键位，5~7 展开其余符卡）。"""
        first_card = self.player_spells[0] if self.player_spells else {
            "name": self.player_spell, "label": "均衡", "cost": SPELL_COST, "brief": "攻守兼备"
        }
        opts = [
            {"key": "1", "action": "graze", "label": "擦弹周旋（贴弹避险、回灵蓄势）"},
            {"key": "2", "action": "spell:0", "label": self._spell_option_label(first_card)},
            {"key": "3", "action": "guard", "label": "灵力结界（稳守卸力、伺机反震）"},
        ]
        food = self.available_food()
        if food:
            heal_mul = float(self.player_ab.get("item_heal_mul", 1.0))
            hp_g = int(round(28 * heal_mul))
            sp_g = int(round(18 * heal_mul))
            opts.append({"key": "4", "action": "item",
                         "label": "服用「%s」（回气血 +%d、回灵 +%d）" % (food["label"], hp_g, sp_g)})
        else:
            opts.append({"key": "4", "action": "strike",
                         "label": "寻常弹幕牵制（零消耗稳扎稳打）"})
        # 多符卡：第 2～4 张符卡依次放在 5/6/7 键
        for idx, card in enumerate(self.player_spells[1:4], start=1):
            opts.append({
                "key": str(4 + idx),
                "action": "spell:%d" % idx,
                "label": self._spell_option_label(card),
            })
        return opts

    def parse_input(self, raw):
        """统一解析玩家输入（兼容 1..N 选项键、符卡名、撤退与自由奇招）。"""
        txt = str(raw or "").strip()
        if not txt:
            return "", ""
        if txt.lower() in ("0", "quit", "escape", "run", "q", "退出", "撤退", "认输"):
            return "quit", ""
        for opt in self.options():
            if txt == opt["key"]:
                return opt["action"], ""
        if txt.isdigit():
            return "", ""
        # 直接输入己方某张符卡的名字（或关键词）也可直接施放
        for idx, card in enumerate(self.player_spells):
            nm = card.get("name") or ""
            if nm and (txt == nm or (len(txt) >= 3 and txt in nm)):
                return "spell:%d" % idx, ""
        return "free", txt

    def world_context(self):
        """提取当前战局的真实世界事实（能力、背包、现场物件、地点、好感）供裁判核验。"""
        if self.world is None:
            return {
                "place": self.spec.get("place") or "", "sub": "",
                "objects_here": [], "player_bag": [],
                "player_identity": "", "player_ability": "", "player_tags": [],
                "enemy_identity": "", "enemy_ability": "", "enemy_tags": [],
                "rel": 0, "rel_label": "陌生人",
            }
        w = self.world
        me = w.actor(w.player) or {}
        en = w.actor(self.enemy_name) or {}
        rel = w._rel(w.player, self.enemy_name) if self.enemy_name in (w.d.get("actors") or {}) else 0
        try:
            rl = w.rel_display(w.player, self.enemy_name) if hasattr(w, "rel_display") else "陌生人"
        except Exception:
            rl = "陌生人"
        bag_detail = []
        for it in (w.items_of() or []):
            lb = it.get("label")
            if not lb:
                continue
            cd_left = int(self.item_cd.get(lb, 0))
            if cd_left > 0:
                bag_detail.append("%s[冷却剩%d合]" % (lb, cd_left))
            else:
                bag_detail.append("%s[%s]" % (lb, item_usage_tag(it)))
        return {
            "place": w.here_place(),
            "sub": w.here_sub(),
            "objects_here": [o.get("label") for o in (w.objects_in() or []) if o.get("label")],
            "player_bag": [it.get("label") for it in (w.items_of() or []) if it.get("label")],
            "player_bag_detail": bag_detail,
            "player_identity": me.get("identity") or "",
            "player_ability": me.get("ability") or "",
            "player_tags": list(me.get("tags") or []),
            "enemy_identity": en.get("identity") or "",
            "enemy_ability": en.get("ability") or "",
            "enemy_tags": list(en.get("tags") or []),
            "rel": rel,
            "rel_label": rl,
        }

    def status_summary(self):
        """给 UI 和 AI 判定使用的战局快照（含真实世界事实约束）。"""
        return {
            "round": self.round, "max_rounds": MAX_ROUNDS,
            "player": self.player_name, "p_hp": self.p_hp, "p_hp_max": self.p_hp_max,
            "p_spirit": self.p_spirit, "momentum": self.momentum,
            "enemy": self.enemy_name, "e_hp": self.e_hp, "e_hp_max": self.e_hp_max,
            "spell_active": self.spell_active, "enemy_spell": self.enemy_spell,
            "enemy_spells": list(self.enemy_spells),
            "player_spells": [dict(c) for c in self.player_spells],
            "player_passive": "%s（%s）" % (self.player_ab["passive_label"], self.player_ab["passive_desc"])
            if self.player_ab.get("ability_text") else "",
            "enemy_passive": "%s" % self.enemy_ab["passive_label"]
            if self.enemy_ab.get("ability_text") else "",
            "enemy_weakened": self.enemy_weakened,
            "telegraph": self.telegraph(),
            "options": self.options(),
            "notes": list(self.notes),
            "context": self.world_context(),
            "state": self.state,
        }

    # ------------------------------------------------------------------ 执行一回合
    def _apply_enemy_damage(self, dmg, lines):
        dmg = max(0, int(round(dmg)))
        self.e_hp = max(0, self.e_hp - dmg)
        if self.e_hp <= 0:
            self.state = "won"
            lines.append("随着最后一波弹幕散成星屑，%s收势退开一步，胜负已分！" % self.enemy_name)
            return
        # 多阶段符卡宣言：若敌方有多张符卡，75% 血开一符，40% 血开终符；单卡维持 55% 触发
        if len(self.enemy_spells) >= 2:
            if self.enemy_spell_stage < 2 and self.e_hp <= int(self.e_hp_max * 0.40):
                self.enemy_spell_stage = 2
                self.spell_active = True
                self.enemy_spell = self.enemy_spells[-1]
                self.charged_next = True
                lines.append("【终符宣言】%s灵力彻底解放，绚丽法阵映亮全场——『%s』！" % (
                    self.enemy_name, self.enemy_spell))
            elif self.enemy_spell_stage < 1 and self.e_hp <= int(self.e_hp_max * 0.75):
                self.enemy_spell_stage = 1
                self.spell_active = True
                self.enemy_spell = self.enemy_spells[0]
                lines.append("【符卡宣言】%s神色一凛，周身灵光化作华丽法阵——『%s』！" % (
                    self.enemy_name, self.enemy_spell))
        elif not self.spell_active and self.e_hp <= int(self.e_hp_max * 0.55):
            self.enemy_spell_stage = 2
            self.spell_active = True
            self.charged_next = True
            lines.append("【符卡宣言】%s神色一凛，周身灵光骤然化作华丽法阵——『%s』！" % (
                self.enemy_name, self.enemy_spell))

    def _apply_player_damage(self, dmg, lines):
        dmg = max(0, int(round(dmg)))
        if dmg <= 0:
            return
        self.p_hp = max(0, self.p_hp - dmg)
        self.hits_taken += 1
        if self.p_hp <= 0:
            self.state = "lost"
            lines.append("弹幕余波震得你气息一乱，连退数步稳住身形——这一场你落了下风。")

    def _sync_spirit(self):
        if self.world is not None:
            me = self.world.actor(self.world.player)
            if me is not None:
                # 战内擦弹回灵仅服务于本场对决，不得把世界灵力凭空刷到高于开战前（除非战中服药）
                cap = min(100, int(self._init_spirit) + int(self._item_spirit_gain))
                me["spirit"] = max(0, min(cap, int(self.p_spirit)))

    def step(self, action, free_text="", ai_judge=None):
        """推进一个回合，返回 {lines, status, finished, result}。"""
        if self.state != "running":
            return {"lines": [], "status": self.status_summary(), "finished": True, "result": self.result()}

        act = (action or "").strip().lower()
        if act in ("quit", "escape", "run", "退出", "撤退", "认输"):
            self.state = "closed"
            self._sync_spirit()
            return {"lines": ["你收起灵力向后飘退，主动结束了这场交锋。"],
                    "status": self.status_summary(), "finished": True, "result": self.result()}

        intent = self.intent
        e_base = INTENTS[intent]["dmg"] * self.e_dmg_mul
        chip = 0
        if self.spell_active:
            e_base *= 1.22 if self.enemy_spell_stage >= 2 else 1.12
            chip = 6 if self.enemy_spell_stage >= 2 else 4  # 符卡阶段弹幕余波压迫，避免满血白嫖
        lines = []
        if self.enemy_weakened:
            self.enemy_weakened = False
            e_base *= 0.75
            chip = max(0, chip - 2)
            lines.append("（%s方才遭干扰节拍大乱，这一轮攻势明显弱了几分！）" % self.enemy_name)
        p_dmg = 0
        e_dmg = e_base

        graze_sp_b = int(self.player_ab.get("graze_spirit_bonus", 0))
        guard_sp_b = int(self.player_ab.get("guard_spirit_bonus", 0))
        guard_dmg_m = float(self.player_ab.get("guard_dmg_mul", 1.0))
        cnt_dmg_b = int(self.player_ab.get("counter_dmg_bonus", 0))
        cnt_sp_b = int(self.player_ab.get("counter_spirit_bonus", 0))

        if act == "graze":
            if intent == "volley":
                self.graze_count += 3
                sp_gain = 18 + graze_sp_b + cnt_sp_b
                self.p_spirit = min(100, self.p_spirit + sp_gain)
                self.momentum = min(3, self.momentum + 1)
                p_dmg = 16 + cnt_dmg_b
                e_dmg = chip
                extra = "，余波轻擦衣角" if chip else ""
                lines.append("你贴着光弹边缘踏步穿行，衣袂被灵风带起——擦弹回灵 +%d，顺势反打了一轮%s！" % (sp_gain, extra))
            elif intent == "charge":
                self.graze_count += 1
                sp_gain = 12 + graze_sp_b
                self.p_spirit = min(100, self.p_spirit + sp_gain)
                self.charged_next = True
                p_dmg = 8
                e_dmg = 0
                lines.append("你趁机绕场调息回灵 +%d，但也没能打断%s的咏唱，下回合要小心！" % (sp_gain, self.enemy_name))
            elif intent == "feint":
                self.graze_count += 2
                sp_gain = 12 + graze_sp_b
                self.p_spirit = min(100, self.p_spirit + sp_gain)
                p_dmg = 10
                e_dmg = e_base * 0.45
                lines.append("你在试探弹幕里游刃有余地穿梭，回灵 +%d，略略擦破点衣角。" % sp_gain)
            else:  # focus
                self.graze_count += 1
                sp_gain = 6 + graze_sp_b
                self.p_spirit = min(100, self.p_spirit + sp_gain)
                p_dmg = 6
                e_dmg = e_base * 0.95
                lines.append("对方这一击凝而不散、直锁落点，你勉强侧身却仍被劲风扫中！")

        elif act == "spell" or act.startswith("spell:"):
            s_idx = 0
            if ":" in act:
                try:
                    s_idx = int(act.split(":", 1)[1])
                except ValueError:
                    s_idx = 0
            if not self.player_spells:
                card = {"name": self.player_spell, "id": "balanced", "label": "均衡",
                        "cost": SPELL_COST, "dmg_mul": 1.0, "incoming_mul": 1.0,
                        "momentum_gain": 0, "weaken_next": False}
            else:
                card = self.player_spells[max(0, min(len(self.player_spells) - 1, s_idx))]
            sp_name = card.get("name") or self.player_spell
            cost = self.spell_cost(card)
            style_dmg = float(card.get("dmg_mul", 1.0)) * float(self.player_ab.get("spell_dmg_mul", 1.0))
            in_mul = float(card.get("incoming_mul", 1.0))
            if self.p_spirit < cost:
                lines.append("你想展开『%s』，却觉丹田灵力见底（需 %d 灵力），只得仓促甩出几发寻常弹幕！" % (
                    sp_name, cost))
                p_dmg = 9
                e_dmg = e_base * 1.0
            else:
                self.p_spirit -= cost
                burst = 1.45 if self.momentum >= 2 else 1.0
                burst_note = ""
                if self.momentum >= 2:
                    self.momentum = 0
                    burst_note = "（积攒的势头轰然爆发！）"
                if intent == "charge":
                    p_dmg = (44 + cnt_dmg_b) * style_dmg * burst
                    e_dmg = 0
                    self.charged_next = False
                    if cnt_sp_b:
                        self.p_spirit = min(100, self.p_spirit + cnt_sp_b)
                    lines.append("【破符！】你抢在咏唱成型前高喝『%s』%s，璀璨灵光正中空门，生生打断了%s的蓄力！" % (
                        sp_name, burst_note, self.enemy_name))
                elif intent == "feint":
                    p_dmg = (32 + cnt_dmg_b) * style_dmg * burst
                    e_dmg = e_base * 0.35 * in_mul
                    lines.append("你抓准%s步法松散的刹那展开『%s』%s，正面对轰彻底压过对方气焰！" % (
                        self.enemy_name, sp_name, burst_note))
                elif intent == "volley":
                    p_dmg = 22 * style_dmg * burst
                    e_dmg = e_base * 0.85 * in_mul
                    if card.get("id") == "ward":
                        lines.append("你迎着密弹张开『%s』%s，结界光幕稳稳挡下大半弹雨并反推回去！" % (
                            sp_name, burst_note))
                    else:
                        lines.append("你迎着密弹硬开『%s』%s，光浪劈开半片弹海，却也被密集流弹击中不少。" % (
                            sp_name, burst_note))
                else:  # focus
                    p_dmg = 20 * style_dmg * burst
                    e_dmg = e_base * 0.95 * in_mul
                    if card.get("id") == "ward":
                        lines.append("你以『%s』%s正面架住%s的狙击强攻，光壁震鸣间卸去大半劲力！" % (
                            sp_name, burst_note, self.enemy_name))
                    else:
                        lines.append("『%s』%s与%s的强攻正面硬撼，气浪四散，你被震得连退数步！" % (
                            sp_name, burst_note, self.enemy_name))
                # 符卡战术特效
                if card.get("momentum_gain"):
                    self.momentum = min(3, self.momentum + int(card["momentum_gain"]))
                    lines.append("（速攻抢拍得手，势头 +%d！）" % int(card["momentum_gain"]))
                if card.get("weaken_next"):
                    self.enemy_weakened = True
                    lines.append("（干扰生效，%s下回合的攻势将被削弱！）" % self.enemy_name)

        elif act == "guard":
            sp_gain = 8 + guard_sp_b
            self.p_spirit = min(100, self.p_spirit + sp_gain)
            if intent == "focus":
                self.momentum = min(3, self.momentum + 1)
                p_dmg = 18 + cnt_dmg_b
                e_dmg = chip * guard_dmg_m
                if cnt_sp_b:
                    self.p_spirit = min(100, self.p_spirit + cnt_sp_b)
                extra = "，结界边缘微微震颤" if chip else ""
                lines.append("你指尖结印撑起澄明结界，将%s志在必得的强攻稳稳卸开，余波反震得对方身形一滞%s！" % (
                    self.enemy_name, extra))
            elif intent == "charge":
                self.charged_next = True
                p_dmg = 0
                e_dmg = 0
                lines.append("你稳守阵脚提防偷袭，而%s趁机把咏唱推向了顶峰！" % self.enemy_name)
            else:
                p_dmg = 6
                e_dmg = e_base * 0.40 * guard_dmg_m
                lines.append("你撑起灵力结界稳住身位，任由弹幕在光幕外叮当作响地弹开，趁隙回灵 +%d。" % sp_gain)

        elif act == "item":
            food = self.available_food()
            if food and self.world is not None:
                items = (self.world.actor(self.world.player) or {}).get("items") or []
                status_c, left = consume_item_from_bag(items, food)
                heal_mul = float(self.player_ab.get("item_heal_mul", 1.0))
                hp_gain = int(round(28 * heal_mul))
                sp_gain = int(round(18 * heal_mul))
                self.p_hp = min(self.p_hp_max, self.p_hp + hp_gain)
                self.p_spirit = min(100, self.p_spirit + sp_gain)
                self._item_spirit_gain += sp_gain
                e_dmg = e_base * 0.45
                tail = ("（还剩 %d 份）" % left) if status_c == "decremented" else ""
                lines.append("你趁弹幕间隙匆忙咽下「%s」%s，暖意化开，气血 +%d、灵力 +%d！" % (
                    food["label"], tail, hp_gain, sp_gain))
            else:
                p_dmg = 13
                e_dmg = e_base * 0.85
                lines.append("你随手甩出一串寻常弹幕牵制住%s。" % self.enemy_name)

        elif act == "strike":
            p_dmg = 15 + (4 if intent == "feint" else 0)
            e_dmg = e_base * 0.80
            self.p_spirit = min(100, self.p_spirit + 5)
            lines.append("你不急于消耗大招，用连绵稳健的寻常弹幕与%s周旋，伺机消耗对方气力。" % self.enemy_name)

        else:  # free: 玩家自由输入一句话见招拆招！
            p_dmg, e_dmg = self._resolve_free_move(free_text or action, e_base, lines, ai_judge)

        # 微醺状态彩蛋：醉意高时偶发“醉拳步法”减伤
        if self.drunk >= 60 and e_dmg > 0 and self.rng.random() < 0.30:
            e_dmg *= 0.5
            lines.append("（酒劲上头，你脚步歪打正着一晃，竟奇妙地避开了大半弹幕！）")

        self._apply_enemy_damage(p_dmg, lines)
        if self.state == "running":
            self._apply_player_damage(e_dmg, lines)

        if self.state == "running":
            if self.round >= MAX_ROUNDS:
                self.state = "timeout"
                lines.append("交锋已满 %d 合，双方各自收势喘息，谁也没能彻底压倒对方。" % MAX_ROUNDS)
            else:
                self.round += 1
                self.intent = self._roll_intent()
                # 每过一回合，战中道具冷却递减 1
                for k in list(self.item_cd):
                    self.item_cd[k] -= 1
                    if self.item_cd[k] <= 0:
                        self.item_cd.pop(k, None)

        self._sync_spirit()
        self.history.append({"round": self.round, "action": act, "lines": list(lines)})
        return {
            "lines": lines,
            "status": self.status_summary(),
            "finished": self.state != "running",
            "result": self.result(),
        }

    def _consume_bag_item(self, label):
        """安全消耗背包道具：可复用器具绝不删除，多份物品按次数扣减。返回 (是否变动, 提示语)。"""
        if not label or self.world is None:
            return False, ""
        items = (self.world.actor(self.world.player) or {}).get("items") or []
        for it in items:
            if it.get("label") == label:
                if not item_is_consumable(it):
                    return False, ""
                st, left = consume_item_from_bag(items, it)
                if st == "decremented":
                    return True, "（用掉 1 份「%s」，还剩 %d 份）" % (label, left)
                if st == "removed":
                    return True, "（消耗了身上的「%s」）" % label
                return False, ""
        return False, ""

    def _rule_impossible_reason(self, text, ctx):
        """无 AI 模式下拦截明显违背角色能力或世界观的荒谬宣称。"""
        ab = (ctx.get("player_ability") or "") + " " + " ".join(ctx.get("player_tags") or [])
        if any(k in text for k in IMPOSSIBLE_CLAIMS[0]):
            return "幻想乡里压根没这东西，你光顾着瞎琢磨，反倒露了大破绽！"
        if any(k in text for k in IMPOSSIBLE_CLAIMS[1]) and "时间" not in ab:
            return "你并不是能操纵时间的人，喊了一声停却什么也没发生，反倒白挨了一轮弹幕！"
        if any(k in text for k in IMPOSSIBLE_CLAIMS[2]) and "瞬移" not in ab and "境界" not in ab:
            return "你使不出瞬移，脚下慢了半拍，被对手抓个正着！"
        return ""

    def _find_bag_item(self, label):
        if not label or self.world is None:
            return None
        for it in (self.world.items_of() or []):
            if it.get("label") == label:
                return it
        return None

    def _trigger_battle_item_cd(self, it):
        """若该具体道具有战中冷却，则按其专属回合数进入冷却（+1 因本回合结束即减 1）。"""
        if not it:
            return
        _, bcd, _ = item_cooldown_spec(it)
        if bcd > 0:
            self.item_cd[it["label"]] = bcd + 1

    def _record_free_impression(self, aff_dv, trust_dv, note, lines):
        """记录自由招数给对手留下的印象与好感/信赖倾向，并在回合中给出即时反馈。"""
        aff_dv = max(-4, min(4, int(aff_dv or 0)))
        trust_dv = max(-3, min(3, int(trust_dv or 0)))
        note = str(note or "").strip()[:16]
        if aff_dv == 0 and trust_dv == 0 and not note:
            return
        self.free_aff = max(-8, min(8, self.free_aff + aff_dv))
        self.free_trust = max(-6, min(6, self.free_trust + trust_dv))
        if note and note not in self.free_impressions:
            self.free_impressions.append(note)
        bits = []
        if aff_dv:
            bits.append("好感 %+d" % aff_dv)
        if trust_dv:
            bits.append("信赖 %+d" % trust_dv)
        tag = ("「%s」" % note) if note else ""
        if aff_dv < 0 or trust_dv < 0:
            lines.append("（%s对此招颇有微词%s：%s）" % (self.enemy_name, tag, "、".join(bits) or "印象不佳"))
        elif aff_dv > 0 or trust_dv > 0:
            lines.append("（%s眼前一亮%s：%s）" % (self.enemy_name, tag, "、".join(bits) or "颇为赞赏"))

    def _resolve_free_move(self, text, e_base, lines, ai_judge=None):
        """自由奇招判定：先验能力/物件事实、战中道具冷却与防复读，优先 AI 裁判。"""
        ctx = self.world_context()
        # 若玩家提及的背包道具正处于战中冷却，直接给出专属冷却反馈
        for item_name in ctx.get("player_bag") or []:
            if item_name and item_name in text and self.item_cd.get(item_name, 0) > 0:
                it = self._find_bag_item(item_name)
                _, _, reason = item_cooldown_spec(it)
                lines.append("【尚未就绪】「%s」%s（还需 %d 合），这一瞬间没能派上用场，被对手抢了先机！" % (
                    item_name, reason or "还在冷却中", self.item_cd[item_name]))
                return 0, e_base * 0.85

        matched_tag = None
        matched_pat = None
        for keys, tag, desc, dmg, sp_gain, mom in FREE_MOVE_PATTERNS:
            if any(k in text for k in keys):
                matched_tag = tag
                matched_pat = (tag, desc, dmg, sp_gain, mom)
                break
        sig = matched_tag or ("raw:" + text[:12])
        seen_n = int(self.used_free_tags.get(sig, 0))
        self.used_free_tags[sig] = seen_n + 1

        if seen_n >= 2:
            lines.append("【招式看破】同样的路数用第三回早已被%s摸透！对方冷笑一声反手封死退路，你吃了记暗亏！" % self.enemy_name)
            self._record_free_impression(-1, -1, "套路陈旧", lines)
            return 4, e_base * 1.15
        if seen_n == 1:
            lines.append("【已有防备】%s早防着你再使这招，轻巧避开大半并顺势反压了回来！" % self.enemy_name)
            return 10, e_base * 0.85

        if callable(ai_judge):
            judged = ai_judge(self.status_summary(), text)
            if isinstance(judged, dict) and judged.get("narration"):
                grade = str(judged.get("grade") or "ok").lower()
                sp_dv = int(judged.get("spirit_delta", 0))
                self.p_spirit = max(0, min(100, self.p_spirit + sp_dv))
                consumed = judged.get("consume_item") or ""
                if consumed:
                    changed, note_c = self._consume_bag_item(consumed)
                    if changed and note_c:
                        lines.append(note_c)
                j_aff = int(judged.get("aff_delta", 0) or 0)
                j_trust = int(judged.get("trust_delta", 0) or 0)
                j_imp = str(judged.get("impression") or "").strip()
                if grade == "invalid":
                    lines.append("【做不到】" + judged["narration"])
                    self._record_free_impression(j_aff or -1, j_trust or -1, j_imp or "异想天开", lines)
                    return 0, max(int(e_base * 0.90), min(42, int(judged.get("player_dmg", e_base))))
                p_dmg = int(judged.get("enemy_dmg", 20))
                e_dmg = int(judged.get("player_dmg", int(e_base * 0.50)))
                if grade == "great":
                    self.momentum = min(3, self.momentum + 1)
                    self.graze_count += 2
                    if j_aff == 0 and j_trust == 0:
                        j_aff, j_trust = 1, 1
                        j_imp = j_imp or "奇招惊艳"
                for item_name in ctx.get("player_bag") or []:
                    if item_name and item_name in text:
                        self._trigger_battle_item_cd(self._find_bag_item(item_name))
                lines.append(judged["narration"])
                self._record_free_impression(j_aff, j_trust, j_imp, lines)
                return max(0, min(50, p_dmg)), max(0, min(42, e_dmg))

        # 无 AI 兜底：先查明显越界/做不到
        bad_reason = self._rule_impossible_reason(text, ctx)
        if bad_reason:
            lines.append("【做不到】" + bad_reason)
            self._record_free_impression(-1, -1, "异想天开", lines)
            return 0, e_base * 0.95

        # 不讲武德/失礼招数：虽可能出其不意，但明显拉低对手好感与评价
        if any(k in text for k in RUDE_FREE_KEYWORDS):
            lines.append("【失礼奇袭】你使出一记不按常理的损招「%s」，%s眉头一皱，虽被搅乱半拍却明显动了火气！" % (
                text[:20], self.enemy_name))
            self._record_free_impression(-3, -2, "不讲武德", lines)
            return 16, e_base * 0.65

        # 优先核验玩家是否巧妙动用了背包或现场真实存在的物件
        for item_name in ctx.get("player_bag") or []:
            if item_name and item_name in text:
                it = self._find_bag_item(item_name)
                self._trigger_battle_item_cd(it)
                self.p_spirit = min(100, self.p_spirit + 6)
                self.momentum = min(3, self.momentum + 1)
                self.graze_count += 1
                lines.append("【借物奇招】你顺手亮出身上的「%s」借势出招，出乎意料地打乱了%s的节奏！" % (
                    item_name, self.enemy_name))
                self._record_free_impression(1, 1, "借物灵巧", lines)
                return 26, e_base * 0.40
        for obj_name in ctx.get("objects_here") or []:
            if obj_name and obj_name in text:
                self.p_spirit = min(100, self.p_spirit + 5)
                self.momentum = min(3, self.momentum + 1)
                self.graze_count += 1
                lines.append("【借势破局】你借着近旁的「%s」掩护身形顺势反击，%s一时竟没防住！" % (
                    obj_name, self.enemy_name))
                self._record_free_impression(1, 1, "借势巧妙", lines)
                return 24, e_base * 0.42

        if matched_pat:
            tag, desc, dmg, sp_gain, mom = matched_pat
            self.p_spirit = min(100, self.p_spirit + sp_gain)
            self.momentum = min(3, self.momentum + mom)
            self.graze_count += 1
            lines.append("【%s】%s" % (tag, desc))
            if tag == "以话破局":
                self._record_free_impression(2, 1, "谈笑化解", lines)
            else:
                self._record_free_impression(1, 1, tag, lines)
            return dmg, e_base * 0.48

        self.p_spirit = min(100, self.p_spirit + 4)
        lines.append("你临机应变——「%s」，出其不意的路数令%s略微一顿，双方各换了一招！" % (
            text[:28], self.enemy_name))
        return 16, e_base * 0.65

    # ------------------------------------------------------------------ 结算（与弹幕窗同构）
    def result(self):
        return {
            "mode": "duel",
            "outcome": self.state if self.state != "running" else "running",
            "time": round(self.round * 4.5, 1),
            "graze": int(self.graze_count),
            "hits": int(self.hits_taken),
            "lives": 1 if self.p_hp > 0 else 0,
            "p_hp": int(self.p_hp),
            "p_hp_max": int(self.p_hp_max),
            "bombs": self.momentum,
            "enemy": self.enemy_name,
            "enemy_hp": round(float(self.e_hp), 1),
            "enemy_hp_max": round(float(self.e_hp_max), 1),
            "spell_triggered": bool(self.spell_active),
            "rounds": self.round,
            "free_aff": int(self.free_aff),
            "free_trust": int(self.free_trust),
            "free_impressions": list(self.free_impressions),
        }
