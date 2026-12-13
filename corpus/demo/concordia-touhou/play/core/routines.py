# -*- coding: utf-8 -*-
"""play/core/routines.py —— 角色日/周/月/年四层行动惯例时间表与具体化约定奖惩。

设计原则：
- 分类表 COMMITMENT_KINDS 仅作兜底默认；
- 每一条具体约定（年度节庆 / 月度惯例 / 周度惯例）可独立定义专属的
  attend_eff / miss_eff / attend_line / miss_line / attend_fact / miss_fact，
  支持文钱、体力、灵力、心情、饱食、醉意、特定人物好感、世界变量与获得具体物品。
"""

from core.clock import SEASONS, WEEKDAYS


COMMITMENT_KINDS = {
    "duty": {
        "label": "职责",
        "miss_hint": "旷工会有影响",
        "attend": {"coins": 8, "mood": 2, "rel": 2, "flags": {"对玩家的评价": 2}},
        "miss": {"mood": -2, "flags": {"对玩家的评价": -2}},
        "attend_line": "你按时到{place}履约（{act}），事情办得妥帖，旁人看在眼里。",
        "miss_line": "你没去{place}（{act}），这回算是旷了工，周围隐约有些议论。",
        "miss_fact": "{w}今天没按惯例去{place}（{act}），不少人都在念叨。",
        "attend_fact": "{w}准点在{place}忙完了分内事（{act}）。",
    },
    "festival": {
        "label": "节庆",
        "miss_hint": "一年难得一回",
        "attend": {"mood": 5, "rel": 3, "flags": {"对玩家的评价": 2}},
        "miss": {"mood": -1},
        "attend_line": "你赶上了{place}的{act}，灯火人声里颇有几分热闹滋味。",
        "miss_line": "你错过了今年的{act}，后来听路人说起，据说相当热闹。",
        "miss_fact": "",
        "attend_fact": "{w}现身{place}参加了{act}，和熟人们聊得颇为尽兴。",
    },
    "social": {
        "label": "社交",
        "miss_hint": "爽约会让熟人念叨",
        "attend": {"mood": 3, "rel": 2, "flags": {"对玩家的评价": 1}},
        "miss": {"mood": -1, "flags": {"对玩家的评价": -1}},
        "attend_line": "你照约来到{place}（{act}），熟人见你准点露面，气氛热络了不少。",
        "miss_line": "你放了{place}的鸽子（{act}），等在那边的人怕是有些纳闷。",
        "miss_fact": "{w}今天爽约没去{place}（{act}）。",
        "attend_fact": "{w}如约在{place}露面（{act}）。",
    },
    "errand": {
        "label": "私事",
        "miss_hint": "不去也没关系",
        "attend": {"coins": 4, "mood": 2},
        "miss": {},
        "attend_line": "你顺道去了趟{place}（{act}），办完心里踏实不少。",
        "miss_line": "",
        "miss_fact": "",
        "attend_fact": "",
    },
    "mischief": {
        "label": "趣事",
        "miss_hint": "随兴而为，不去反倒省事",
        "attend": {"coins": 5, "mood": 4},
        "miss": {},
        "attend_line": "你照惯例跑去{place}折腾了一回（{act}），乐子倒是找足了。",
        "miss_line": "",
        "miss_fact": "",
        "attend_fact": "{w}又照惯例跑去{place}了（{act}）。",
    },
}


def _seg(start, end, place, sub, act, kind="errand",
         attend_eff=None, miss_eff=None,
         attend_line="", miss_line="", attend_fact="", miss_fact=""):
    return {
        "start": start, "end": end, "place": place, "sub": sub,
        "act": act, "kind": kind,
        "attend_eff": dict(attend_eff or {}),
        "miss_eff": dict(miss_eff or {}),
        "attend_line": attend_line,
        "miss_line": miss_line,
        "attend_fact": attend_fact,
        "miss_fact": miss_fact,
    }


# ------------------------------------------------------------------ 年度四季节庆（每条专属体验）
YEARLY_FESTIVALS = {
    ("spring", 1): {
        "name": "元日初诣", "kind": "festival",
        "place": "博丽神社", "sub": "境内", "start": 540, "end": 840,
        "act": "元日初诣参拜",
        "attend_eff": {
            "mood": 6, "spirit": 10, "satiety": 8, "rel": 3,
            "flags": {"神社香火": 5, "对玩家的评价": 2},
            "item": {"label": "初诣御守", "kind": "misc"},
        },
        "attend_line": "初春晨雾里人声鼎沸，你喝了碗温热的甜酒，在鸟居前许下新年愿望。",
        "miss_line": "元日清晨没去博丽神社凑热闹，听回来的人说今年难得香火极旺。",
        "actors": [
            "博丽灵梦", "雾雨魔理沙", "上白泽慧音", "森近霖之助", "爱丽丝·玛格特洛依德",
            "十六夜咲夜", "魂魄妖梦", "射命丸文", "琪露诺", "本居小铃",
        ],
    },
    ("spring", 15): {
        "name": "白玉楼花见会", "kind": "festival",
        "place": "白玉楼", "sub": "庭园", "start": 780, "end": 1080,
        "act": "白玉楼花见会",
        "attend_eff": {
            "mood": 7, "satiety": 15, "drunk": 8, "rel": 3,
            "npc_rel": {"西行寺幽幽子": 4, "魂魄妖梦": 3},
            "item": {"label": "花见樱饼", "kind": "food"},
        },
        "attend_line": "落樱如雪飘进酒碟，你在白玉楼廊下吃着樱饼赏花，惬意得几乎忘了时辰。",
        "miss_line": "今年白玉楼的花见会没赶上，据说西行妖下的樱花开得格外盛。",
        "actors": [
            "西行寺幽幽子", "魂魄妖梦", "博丽灵梦", "雾雨魔理沙", "十六夜咲夜",
            "蕾米莉亚·斯卡蕾特", "爱丽丝·玛格特洛依德", "八云紫",
        ],
    },
    ("summer", 15): {
        "name": "雾之湖纳凉祭", "kind": "festival",
        "place": "雾之湖", "sub": "湖畔", "start": 840, "end": 1140,
        "act": "雾之湖纳凉祭",
        "attend_eff": {
            "body": 10, "mood": 6, "rel": 3,
            "npc_rel": {"琪露诺": 4},
        },
        "attend_line": "冰凉的湖风驱散了盛夏暑气，岸边妖精们冻出的刨冰意外地解渴。",
        "miss_line": "大热天没去雾之湖纳凉，错过了岸边冰凉的刨冰摊。",
        "actors": [
            "琪露诺", "博丽灵梦", "雾雨魔理沙", "射命丸文", "河城荷取",
            "东风谷早苗", "露米娅", "大妖精",
        ],
    },
    ("autumn", 15): {
        "name": "永远亭中秋赏月", "kind": "festival",
        "place": "永远亭", "sub": "庭院", "start": 1080, "end": 1320,
        "act": "永远亭中秋赏月",
        "attend_eff": {
            "mood": 6, "satiety": 12, "spirit": 10, "rel": 3,
            "npc_rel": {"蓬莱山辉夜": 3, "八意永琳": 3},
            "item": {"label": "月见团子", "kind": "food"},
        },
        "attend_line": "竹林上空明月如盘，永远亭的月见团子软糯香甜，满院清辉让人心境澄明。",
        "miss_line": "中秋之夜没去永远亭赏月，只远远看见竹林那边亮着一串灯笼。",
        "actors": [
            "蓬莱山辉夜", "八意永琳", "铃仙·优昙华院·因幡", "藤原妹红", "上白泽慧音",
            "博丽灵梦", "雾雨魔理沙", "魂魄妖梦", "西行寺幽幽子",
        ],
    },
    ("autumn", 28): {
        "name": "秋末丰收大集", "kind": "festival",
        "place": "人类村落", "sub": "广场", "start": 600, "end": 1020,
        "act": "秋末丰收大集",
        "attend_eff": {
            "coins": 600, "satiety": 14, "mood": 5, "rel": 2,
            "flags": {"村中警戒": -3, "对玩家的评价": 2},
        },
        "attend_line": "村落广场摆满新收的栗子与甜柿，你逛了一圈淘到不少便宜好货。",
        "miss_line": "错过了秋末丰收大集，听村民说今年新酿的秋酒特别香。",
        "actors": [
            "上白泽慧音", "本居小铃", "森近霖之助", "博丽灵梦", "雾雨魔理沙",
            "东风谷早苗", "河城荷取", "圣白莲", "寅丸星",
        ],
    },
    ("winter", 28): {
        "name": "神社忘年宴", "kind": "festival",
        "place": "博丽神社", "sub": "境内", "start": 1020, "end": 1320,
        "act": "博丽神社忘年宴",
        "attend_eff": {
            "satiety": 20, "drunk": 16, "mood": 8, "rel": 4,
            "flags": {"神社香火": 5, "对玩家的评价": 3},
        },
        "attend_line": "岁末雪夜篝火熊熊，大伙围着暖桌举杯辞旧岁，这一年的疲惫全融在热酒里。",
        "miss_line": "岁末忘年宴没到场，第二天听魔理沙说昨晚神社闹腾到了后半夜。",
        "actors": [
            "博丽灵梦", "雾雨魔理沙", "十六夜咲夜", "蕾米莉亚·斯卡蕾特", "魂魄妖梦",
            "西行寺幽幽子", "东风谷早苗", "射命丸文", "上白泽慧音", "藤原妹红",
        ],
    },
}


# ------------------------------------------------------------------ 月度固定日惯例（每条具体奖惩）
MONTHLY_ROUTINES = {
    "博丽灵梦": {
        1: [_seg(540, 720, "博丽神社", "境内", "月初大扫除、清点赛钱箱", kind="duty",
                 attend_eff={"coins": 200, "body": -4, "mood": 2, "flags": {"神社香火": 4}},
                 miss_eff={"mood": 0, "flags": {"神社香火": -4}},
                 attend_line="你把石阶扫得一尘不染，还从赛钱箱底清点出二百文香火钱，神社总算像点样子。",
                 miss_line="月初偷懒没扫石阶，落叶积了厚厚一层，来参拜的人看了一眼就掉头走了。",
                 miss_fact="博丽神社月初没人打扫，石阶上积了不少枯叶。")],
        25: [_seg(780, 960, "人类村落", "广场", "月末下山采买茶叶与日用", kind="errand",
                  attend_eff={"coins": -180, "mood": 3, "item": {"label": "新焙粗茶", "kind": "food"}},
                  attend_line="趁月末集市挑了包实惠的新茶，这下神社下个月不愁没茶招待熟客了。")],
    },
    "雾雨魔理沙": {
        10: [_seg(600, 840, "香霖堂", "店面", "去香霖堂淘外界旧货", kind="errand",
                  attend_eff={"mood": 4, "npc_rel": {"森近霖之助": 3},
                              "item": {"label": "奇怪的外界零件", "kind": "misc"}},
                  attend_line="在香霖堂的杂物堆里翻出件闪闪发亮的外界小玩意，跟霖之助扯了半天价。")],
        25: [_seg(780, 960, "人类村落", "广场", "月末集市采购魔药材料", kind="errand",
                  attend_eff={"coins": -150, "spirit": 8, "mood": 3},
                  attend_line="在集市角落收齐了几味罕见干草，回去又能配新魔药了。")],
    },
    "十六夜咲夜": {
        1: [_seg(540, 720, "人类村落", "广场", "月初替红魔馆采买整月红茶与食材", kind="duty",
                 attend_eff={"coins": 400, "mood": 2, "npc_rel": {"蕾米莉亚·斯卡蕾特": 3}, "flags": {"对玩家的评价": 2}},
                 miss_eff={"mood": -2, "npc_rel": {"蕾米莉亚·斯卡蕾特": -3}, "flags": {"对玩家的评价": -1}},
                 attend_line="整月红茶与新鲜肉蔬一一清点入库，馆里上下井井有条。",
                 miss_line="忘了月初进村采购，今晚红魔馆的餐桌只得临时改用库存应付。")],
        15: [_seg(840, 1080, "红魔馆", "大厅", "筹办红魔馆月中大茶会", kind="duty",
                  attend_eff={"mood": 3, "satiety": 8, "npc_rel": {"蕾米莉亚·斯卡蕾特": 4, "帕秋莉·诺蕾姬": 3}},
                  miss_eff={"mood": -3, "npc_rel": {"蕾米莉亚·斯卡蕾特": -4}},
                  attend_line="银器擦得锃亮，三层茶点准时上桌，大小姐与帕秋莉都相当满意。",
                  miss_line="月中茶会缺了女仆长调度，妖精女仆们在厨房忙成一团。")],
    },
    "帕秋莉·诺蕾姬": {
        15: [_seg(840, 1020, "红魔馆", "大厅", "出席红魔馆月中茶会", kind="social",
                  attend_eff={"mood": 4, "satiety": 8, "body": 4, "npc_rel": {"蕾米莉亚·斯卡蕾特": 3}},
                  miss_eff={"mood": -1, "npc_rel": {"蕾米莉亚·斯卡蕾特": -1}},
                  attend_line="难得走出阴暗的图书馆晒了会儿午后阳光，热红茶让气色好了些。",
                  miss_line="又一头扎进魔导书里忘了月中茶会，蕾米派人端了壶冷掉的茶下来。")],
    },
    "蕾米莉亚·斯卡蕾特": {
        15: [_seg(840, 1080, "红魔馆", "大厅", "主持红魔馆月中茶会", kind="social",
                  attend_eff={"mood": 5, "satiety": 10, "npc_rel": {"十六夜咲夜": 3, "帕秋莉·诺蕾姬": 3}},
                  miss_eff={"mood": -2, "npc_rel": {"十六夜咲夜": -1}},
                  attend_line="在正厅优雅地主持了月中茶会，红茶香气与笑语让红魔馆格外气派。")],
    },
    "八意永琳": {
        1: [_seg(600, 900, "人类村落", "广场", "月初下山为村民义诊发药", kind="duty",
                 attend_eff={"coins": 600, "spirit": -5, "mood": 3,
                             "flags": {"村中警戒": -3, "对玩家的评价": 4}},
                 miss_eff={"mood": -2, "flags": {"村中警戒": 2, "对玩家的评价": -4}},
                 attend_line="一上午诊完二十余位村民，药匣见底，村里人对永远亭愈发敬重。",
                 miss_line="月初没下山义诊，村口早早排起队的几户人家只得空手折返。",
                 miss_fact="永远亭月初没有下山义诊，村里几户等药的人家颇为焦急。")],
    },
    "铃仙·优昙华院·因幡": {
        1: [_seg(600, 900, "人类村落", "广场", "随师父下山卖药义诊", kind="duty",
                 attend_eff={"coins": 480, "body": -4, "npc_rel": {"八意永琳": 4}, "flags": {"对玩家的评价": 2}},
                 miss_eff={"mood": -3, "npc_rel": {"八意永琳": -4}},
                 attend_line="背着沉甸甸的药箱在村里忙活了一上午，师父难得夸你动作利落。",
                 miss_line="月初卖药没露面，回去免不了被永琳师父好一顿说教。")],
        20: [_seg(660, 840, "迷途竹林", "竹林小径", "巡查竹林界标与药田", kind="duty",
                  attend_eff={"body": -3, "mood": 2, "npc_rel": {"八意永琳": 2}},
                  miss_eff={"npc_rel": {"八意永琳": -2}},
                  attend_line="把竹林药田外围的迷路标牌重新扶正，没让野兔糟蹋草药。")],
    },
    "东风谷早苗": {
        1: [_seg(540, 780, "守矢神社", "境内", "主持月初山顶祈愿祭", kind="duty",
                 attend_eff={"spirit": 8, "mood": 4, "npc_rel": {"八坂神奈子": 3},
                             "flags": {"神社香火": 3, "对玩家的评价": 2}},
                 miss_eff={"mood": -2, "npc_rel": {"八坂神奈子": -3}, "flags": {"神社香火": -2}},
                 attend_line="山风里祝词清亮，祈愿祭顺顺利利，神奈子大人在殿内满意颔首。",
                 miss_line="月初祈愿祭居然缺席，山顶的御柱冷清了一上午。")],
        15: [_seg(780, 960, "人类村落", "广场", "月中下山传教发传单", kind="mischief",
                  attend_eff={"mood": 4, "flags": {"神社香火": 2}, "npc_rel": {"博丽灵梦": -1}},
                  attend_line="在村落广场发完一整叠守矢神社宣传册，成功拉到两位好奇的香客。")],
    },
    "上白泽慧音": {
        1: [_seg(540, 720, "人类村落", "广场", "月初巡查村口账册与防务", kind="duty",
                 attend_eff={"coins": 8, "mood": 2, "flags": {"村中警戒": -3, "对玩家的评价": 3}},
                 miss_eff={"mood": -2, "flags": {"村中警戒": 2, "对玩家的评价": -2}},
                 attend_line="核清了村口巡夜排班与粮仓账册，乡邻们见你稳重都安心不少。",
                 miss_line="月初防务核查没到场，巡夜的几个年轻人一时不知该听谁的。")],
        15: [_seg(840, 1020, "铃奈庵", "店面", "月中去铃奈庵借阅新到的史料", kind="errand",
                  attend_eff={"mood": 4, "npc_rel": {"本居小铃": 3}},
                  attend_line="在铃奈庵借到两本品相完好的旧乡志，顺便嘱咐小铃小心妖魔书。")],
    },
    "圣白莲": {
        1: [_seg(540, 780, "命莲寺", "境内", "主持命莲寺月初讲经法会", kind="duty",
                 attend_eff={"spirit": 8, "mood": 4, "flags": {"神社香火": 3, "对玩家的评价": 3}},
                 miss_eff={"mood": -2, "flags": {"对玩家的评价": -2}},
                 attend_line="晨钟悠远，台下人与妖怪并肩听经，寺内一片祥和。")],
    },
    "河城荷取": {
        25: [_seg(660, 960, "妖怪之山", "山道", "主持河童月末杂物技术集市", kind="duty",
                  attend_eff={"coins": 25, "mood": 4, "flags": {"对玩家的评价": 2}},
                  miss_eff={"coins": -5, "mood": -2},
                  attend_line="几台新改的水力小机械一抢而空，荷包顿时鼓了不少！")],
    },
    "森近霖之助": {
        1: [_seg(540, 720, "香霖堂", "店面", "月初盘点外界古董与账目", kind="duty",
                 attend_eff={"coins": 10, "mood": 3},
                 miss_eff={"mood": -1},
                 attend_line="把货架上蒙灰的外界旧物重新编目入账，还翻出件值钱的旧怀表。")],
    },
}


# ------------------------------------------------------------------ 周度固定星期惯例（每条具体奖惩）
WEEKLY_ROUTINES = {
    "博丽灵梦": {
        5: [_seg(1020, 1200, "人类村落", "广场", "周六傍晚下山逛集市顺带蹭酒", kind="errand",
                 attend_eff={"satiety": 8, "drunk": 6, "mood": 4},
                 attend_line="周六傍晚在村口集市白蹭了两杯清酒和一串烤团子，美滋滋。")],
        6: [_seg(780, 1020, "博丽神社", "境内", "周日午后在廊下喝茶待客", kind="social",
                 attend_eff={"mood": 4, "body": 5, "rel": 2, "flags": {"神社香火": 1}},
                 miss_eff={"mood": 0, "npc_rel": {"雾雨魔理沙": -1}},
                 attend_line="周日午后在檐下泡好热茶，三两熟人陆续上门闲聊，神社热闹了不少。",
                 miss_line="周日下午神社空无一人，来串门的魔理沙对着空茶壶嘀咕了半天。")],
    },
    "雾雨魔理沙": {
        1: [_seg(840, 1020, "红魔馆", "图书馆", "周二下午潜进红魔馆「借书」", kind="mischief",
                 attend_eff={"spirit": 10, "mood": 5, "npc_rel": {"帕秋莉·诺蕾姬": -2, "十六夜咲夜": -1},
                             "item": {"label": "红魔馆旧魔导书", "kind": "misc"}},
                 miss_eff={"npc_rel": {"帕秋莉·诺蕾姬": 1}},
                 attend_line="趁帕秋莉打盹顺走一本厚厚的星象魔导书，收获颇丰！",
                 miss_line="",
                 attend_fact="魔理沙周二又从红魔馆图书馆顺走了一本书。")],
        4: [_seg(780, 960, "魔法森林", "森林深处", "周五下午采蘑菇做魔药实验", kind="errand",
                 attend_eff={"spirit": 6, "satiety": 5, "mood": 3, "item": {"label": "发光蘑菇", "kind": "food"}},
                 attend_line="在树根阴凉处采了一满篮发光蘑菇，晚上熬锅蘑菇汤顺带炼药。")],
        6: [_seg(840, 1080, "博丽神社", "境内", "周日下午去博丽神社串门喝茶", kind="social",
                 attend_eff={"mood": 4, "satiety": 6, "npc_rel": {"博丽灵梦": 3}},
                 miss_eff={"npc_rel": {"博丽灵梦": -1}},
                 attend_line="一屁股坐到神社廊下顺走半碟仙贝，和灵梦扯了一下午闲篇。")],
    },
    "上白泽慧音": {
        0: [_seg(540, 720, "寺子屋", "教室", "周一上午在寺子屋给孩子授课", kind="duty",
                 attend_eff={"coins": 6, "mood": 3, "flags": {"村中警戒": -1, "对玩家的评价": 2}},
                 miss_eff={"mood": -3, "flags": {"村中警戒": 2, "对玩家的评价": -3}},
                 attend_line="周一早课书声琅琅，几个调皮孩子今天破天荒全背出了课文。",
                 miss_line="周一上午没去寺子屋，孩子们在院子里闹翻了天，家长们议论纷纷。",
                 miss_fact="慧音老师周一上午居然旷课了，寺子屋的孩子闹了一上午。")],
        2: [_seg(540, 720, "寺子屋", "教室", "周三上午讲授幻想乡历史课", kind="duty",
                 attend_eff={"coins": 6, "mood": 3, "flags": {"村中警戒": -1, "对玩家的评价": 2}},
                 miss_eff={"mood": -3, "flags": {"村中警戒": 1, "对玩家的评价": -3}},
                 attend_line="周三的历史课讲得绘声绘色，连窗外路过的村民都停下听了半晌。",
                 miss_line="周三的历史课落了空，村里人直纳闷向来守时的慧音去哪了。")],
        4: [_seg(540, 720, "寺子屋", "教室", "周五上午组织默写与随堂考", kind="duty",
                 attend_eff={"coins": 6, "mood": 2, "flags": {"村中警戒": -1, "对玩家的评价": 2}},
                 miss_eff={"mood": -2, "flags": {"对玩家的评价": -2}},
                 attend_line="收齐一摞墨迹未干的默写本，这一周的课业总算圆满收尾。",
                 miss_line="周五的随堂考临时取消，几个偷懒的孩子倒是乐坏了，家长却不太高兴。")],
    },
    "十六夜咲夜": {
        2: [_seg(600, 780, "人类村落", "广场", "周三上午进村采购新鲜蔬果", kind="duty",
                 attend_eff={"coins": 8, "mood": 2, "npc_rel": {"蕾米莉亚·斯卡蕾特": 2}},
                 miss_eff={"mood": -2, "npc_rel": {"蕾米莉亚·斯卡蕾特": -2}},
                 attend_line="在集市挑中了最新鲜的浆果与香草，今晚甜点有着落了。")],
        6: [_seg(840, 1020, "红魔馆", "大厅", "周日下午准备全馆红茶点心", kind="duty",
                 attend_eff={"satiety": 8, "mood": 3, "npc_rel": {"蕾米莉亚·斯卡蕾特": 2, "红美铃": 2}},
                 miss_eff={"mood": -2, "npc_rel": {"蕾米莉亚·斯卡蕾特": -2}},
                 attend_line="刚出炉的司康配大吉岭红茶，连门口打盹的美铃都分到了一块。")],
    },
    "射命丸文": {
        3: [_seg(780, 1020, "人类村落", "广场", "周四下午进村采风搜集新闻素材", kind="errand",
                 attend_eff={"coins": 12, "mood": 4},
                 attend_line="在茶棚底下顺手挖到三条劲爆八卦，下期《文文。新闻》稿费稳了！")],
        5: [_seg(600, 840, "雾之湖", "湖畔", "周六上午去雾之湖蹲守妖精趣闻", kind="mischief",
                 attend_eff={"coins": 8, "mood": 4, "npc_rel": {"琪露诺": -1}},
                 attend_line="在雾之湖偷拍到妖精们冻青蛙失手的滑稽瞬间，笑得差点拿不稳相机。")],
    },
    "爱丽丝·玛格特洛依德": {
        1: [_seg(660, 840, "人类村落", "广场", "周二去村落布庄挑选人偶丝线", kind="errand",
                 attend_eff={"coins": -3, "mood": 4, "spirit": 5},
                 attend_line="买到一卷光泽极佳的细金丝，回去给上海人偶换身新裙装。")],
        5: [_seg(780, 960, "香霖堂", "店面", "周六去香霖堂看稀奇杂货", kind="errand",
                 attend_eff={"mood": 3, "npc_rel": {"森近霖之助": 2}},
                 attend_line="在香霖堂翻到一只精巧的外界发条齿轮，正好能拿来改良人偶关节。")],
    },
    "魂魄妖梦": {
        2: [_seg(600, 780, "人类村落", "广场", "周三下山采买白玉楼整周食材", kind="duty",
                 attend_eff={"body": -3, "mood": 2, "npc_rel": {"西行寺幽幽子": 4}},
                 miss_eff={"mood": -3, "npc_rel": {"西行寺幽幽子": -2}},
                 attend_line="扛着两大筐鲜蔬和糯米回到白玉楼，幽幽子大人高兴得直拍手。",
                 miss_line="周三没下山买菜，白玉楼的米缸眼看就要见底了。")],
        6: [_seg(540, 720, "白玉楼", "庭园", "周日清晨修剪庭园樱枝与练剑", kind="duty",
                 attend_eff={"body": -3, "spirit": 8, "mood": 3},
                 miss_eff={"mood": -1},
                 attend_line="迎着晨雾挥剑修剪完一整排枯枝，剑气比上周更利落了几分。")],
    },
    "琪露诺": {
        6: [_seg(780, 1020, "雾之湖", "湖畔", "周日下午拉着妖精们在湖面比试冰弹", kind="mischief",
                 attend_eff={"mood": 6, "spirit": 6, "rel": 2},
                 attend_line="把半个湖面冻成了滑冰场，妖精们一致高呼你是雾之湖最强！")],
    },
    "东风谷早苗": {
        3: [_seg(780, 960, "人类村落", "广场", "周四下午下山在村口宣传守矢信仰", kind="mischief",
                 attend_eff={"mood": 4, "flags": {"神社香火": 2}},
                 attend_line="热情洋溢地向路过村民介绍了守矢神社的御利益，收获不少掌声。")],
        6: [_seg(600, 780, "博丽神社", "境内", "周日上午去博丽神社「交流信仰」", kind="mischief",
                 attend_eff={"mood": 4, "npc_rel": {"博丽灵梦": -1}},
                 attend_line="趁灵梦还没完全睡醒去鸟居下溜达了一圈，气得她直挥扫帚。")],
    },
    "河城荷取": {
        3: [_seg(840, 1020, "香霖堂", "店面", "周四下午去香霖堂研究外界零件", kind="errand",
                 attend_eff={"mood": 4, "npc_rel": {"森近霖之助": 3}, "coins": 5},
                 attend_line="帮霖之助修好一台外界收音机，顺手赚了笔手工费和一堆废铜线。")],
    },
    "铃仙·优昙华院·因幡": {
        4: [_seg(660, 840, "人类村落", "广场", "周五进村送药与回收空药瓶", kind="duty",
                 attend_eff={"coins": 10, "mood": 2, "npc_rel": {"八意永琳": 2}, "flags": {"对玩家的评价": 1}},
                 miss_eff={"mood": -2, "npc_rel": {"八意永琳": -2}},
                 attend_line="挨家挨户送完常备药并收齐空药瓶，任务干净利落。")],
    },
    "藤原妹红": {
        5: [_seg(960, 1140, "迷途竹林", "竹林小径", "周六傍晚护送迷路旅人出竹林", kind="social",
                 attend_eff={"mood": 4, "flags": {"村中警戒": -2, "对玩家的评价": 3}},
                 miss_eff={"flags": {"村中警戒": 1}},
                 attend_line="顺手把两个在竹林里打转的采药人送回村口，他们千恩万谢。")],
    },
}


def _in_seg(m, seg):
    s, e = seg["start"], seg["end"]
    return (s <= m < e) if s <= e else (m >= s or m < e)


def _generic_routine(name, actor, cal, m):
    """未单写专属惯例的角色，也按周/月赋予合乎常识的轻度周期惯例。"""
    h = sum(ord(ch) for ch in name)
    if cal["dom"] == 25 and (h % 4 == 0) and 600 <= m < 780:
        return _seg(600, 780, "人类村落", "广场", "月末集市日来村落逛逛", kind="errand")
    if cal["weekday"] == 6 and (h % 6 == 0) and 840 <= m < 960:
        home = actor.get("place") or ""
        if home != "博丽神社":
            return _seg(840, 960, "博丽神社", "境内", "周日午后来神社散步参拜", kind="errand")
    return None


def day_commitments(world, name, minutes=None):
    """返回指定角色在当天（按 minutes 所在日期）的全部周期约定列表（按开始时间排序）。"""
    cal = world.calendar(minutes)
    out = []

    fest = YEARLY_FESTIVALS.get((cal["season_key"], cal["dom"]))
    if fest and name in fest["actors"]:
        s = _seg(
            fest["start"], fest["end"], fest["place"], fest["sub"],
            fest["act"], kind=fest.get("kind", "festival"),
            attend_eff=fest.get("attend_eff"),
            miss_eff=fest.get("miss_eff"),
            attend_line=fest.get("attend_line", ""),
            miss_line=fest.get("miss_line", ""),
            attend_fact=fest.get("attend_fact", ""),
            miss_fact=fest.get("miss_fact", ""),
        )
        s["key"] = "%d:Y:%s:%d" % (cal["total_day"], cal["season_key"], cal["dom"])
        s["scope"] = "yearly"
        out.append(s)

    for i, seg in enumerate((MONTHLY_ROUTINES.get(name) or {}).get(cal["dom"]) or []):
        s = dict(seg)
        s["key"] = "%d:M:%d:%d" % (cal["total_day"], cal["dom"], i)
        s["scope"] = "monthly"
        out.append(s)

    for i, seg in enumerate((WEEKLY_ROUTINES.get(name) or {}).get(cal["weekday"]) or []):
        s = dict(seg)
        s["key"] = "%d:W:%d:%d" % (cal["total_day"], cal["weekday"], i)
        s["scope"] = "weekly"
        out.append(s)

    out.sort(key=lambda x: x["start"])
    return out


def scheduled_seg(world, name, actor, minutes):
    """按 年 → 月 → 周 → 通用周期 顺序查询在给定分钟是否命中惯例；未命中返回 None。"""
    cal = world.calendar(minutes)
    m = minutes % 1440

    fest = YEARLY_FESTIVALS.get((cal["season_key"], cal["dom"]))
    if fest and name in fest["actors"] and _in_seg(m, fest):
        return _seg(fest["start"], fest["end"], fest["place"], fest["sub"],
                    "%s：%s" % (fest["name"], fest["act"]), kind=fest.get("kind", "festival"))

    for seg in (MONTHLY_ROUTINES.get(name) or {}).get(cal["dom"]) or []:
        if _in_seg(m, seg):
            return seg

    for seg in (WEEKLY_ROUTINES.get(name) or {}).get(cal["weekday"]) or []:
        if _in_seg(m, seg):
            return seg

    return _generic_routine(name, actor, cal, m)


def _merge_commitment_eff(base, custom):
    """以分类表为底，优先使用该具体约定的专属奖惩；若 custom 非空则完全以其为主。"""
    if custom:
        return dict(custom)
    return dict(base or {})


def _apply_commitment(world, seg, attended):
    """按具体约定（无定制时回退分类表）执行玩家履约或爽约的奖惩与叙事落盘。"""
    kind = seg.get("kind") or "errand"
    spec = COMMITMENT_KINDS.get(kind) or COMMITMENT_KINDS["errand"]
    custom_eff = seg.get("attend_eff") if attended else seg.get("miss_eff")
    eff = _merge_commitment_eff(spec["attend"] if attended else spec["miss"], custom_eff)
    me = world.actor(world.player) or {}
    place = seg.get("place") or ""
    act = seg.get("act") or ""
    parts = []

    coins = int(eff.get("coins", 0))
    if coins:
        me["coins"] = max(0, int(me.get("coins") or 0) + coins)
        parts.append("文钱 %+d" % coins)

    for key, cname, lo, hi in (
        ("body", "体力", 1, 100),
        ("spirit", "灵力", 0, 100),
        ("mood", "心情", -100, 100),
        ("satiety", "饱食", 0, 100),
        ("drunk", "醉意", 0, 100),
    ):
        dv = int(eff.get(key, 0))
        if dv:
            me[key] = max(lo, min(hi, int(me.get(key) or 0) + dv))
            parts.append("%s %+d" % (cname, dv))

    for fk, fv in (eff.get("flags") or {}).items():
        fv = int(fv)
        if fv and fk in world.d.get("flags", {}):
            cur = int(world.d["flags"][fk])
            world.d["flags"][fk] = max(-100, min(100, cur + fv))
            parts.append("%s %+d" % (fk, fv))

    for npc, dv in (eff.get("npc_rel") or {}).items():
        dv = int(dv)
        if dv and npc and npc != world.player and npc in (world.d.get("actors") or {}):
            world._rel_add(world.player, npc, dv)
            parts.append("%s好感 %+d" % (npc, dv))

    if attended and eff.get("rel"):
        touched = 0
        for other in world.actors_at(place):
            if other != world.player:
                world._rel_add(world.player, other, int(eff["rel"]))
                touched += 1
        if touched:
            parts.append("在场熟人好感 %+d" % int(eff["rel"]))

    item = eff.get("item")
    if isinstance(item, dict) and item.get("label"):
        me.setdefault("items", []).append({
            "label": item["label"],
            "kind": item.get("kind") or "misc",
            "state": dict(item.get("state") or {}),
        })
        parts.append("获得「%s」" % item["label"])

    line_tmpl = (seg.get("attend_line") if attended else seg.get("miss_line")) or (
        spec["attend_line"] if attended else spec["miss_line"])
    if line_tmpl:
        line = line_tmpl.format(place=place, act=act)
        tail = ("（%s）" % "，".join(parts)) if parts else ""
        world.narration.append("约定（%s）：%s%s" % (spec["label"], line, tail))

    fact_tmpl = (seg.get("attend_fact") if attended else seg.get("miss_fact")) or (
        spec["attend_fact"] if attended else spec["miss_fact"])
    if fact_tmpl:
        world.add_fact(fact_tmpl.format(w=world.player, place=place, act=act),
                       visible=0.55 if kind in ("duty", "festival") else 0.4,
                       kind="routine")


def tick_player_commitments(world, at):
    """推进时检查玩家当日的周期约定：在场即履约，过时未到按具体约定结算爽约。"""
    me = world.actor(world.player)
    if not me:
        return
    m = at % 1440
    log = world.d.setdefault("routine_log", {})
    here = me.get("place")
    for seg in day_commitments(world, world.player, at):
        key = seg["key"]
        if key in log:
            continue
        if _in_seg(m, seg):
            if here == seg["place"]:
                log[key] = "attended"
                _apply_commitment(world, seg, attended=True)
        elif m >= seg["end"]:
            log[key] = "missed"
            _apply_commitment(world, seg, attended=False)
    if len(log) > 80:
        for old_k in list(log.keys())[:-60]:
            log.pop(old_k, None)


def player_commitment_hints(world):
    """供状态卡 describe_state() 显示的玩家当下约定与临近预告。"""
    me = world.actor(world.player) or {}
    here = me.get("place")
    m = world.minutes % 1440
    log = world.d.get("routine_log") or {}
    hints = []
    for seg in day_commitments(world, world.player, world.minutes):
        key = seg["key"]
        kind = seg.get("kind") or "errand"
        spec = COMMITMENT_KINDS.get(kind) or COMMITMENT_KINDS["errand"]
        st = log.get(key)
        if _in_seg(m, seg):
            if here == seg["place"]:
                hints.append("[%s] %s（你正在%s按约行事）" % (spec["label"], seg["act"], seg["place"]))
            elif st == "attended":
                hints.append("[%s] %s（今日已赴约 @%s）" % (spec["label"], seg["act"], seg["place"]))
            else:
                hints.append("[%s] %s（应去%s，%s）" % (
                    spec["label"], seg["act"], seg["place"], spec["miss_hint"]))
        elif not st and 0 < seg["start"] - m <= 180:
            hints.append("稍后 %s [%s] %s（@%s，%s）" % (
                _fmt_hm(seg["start"]), spec["label"], seg["act"], seg["place"], spec["miss_hint"]))
    return hints


def _fmt_hm(mins):
    return "%02d:%02d" % ((mins % 1440) // 60, mins % 60)


def describe_actor_schedule(world, name):
    """生成某个角色的 日/周/月/年 完整惯例摘要文本列表（含性质标签）。"""
    a = world.actor(name) or {}
    lines = []

    daily = a.get("plan") or []
    if daily:
        parts = ["%s-%s %s(%s)" % (_fmt_hm(s["start"]), _fmt_hm(s["end"]),
                                   s.get("place", "?"), s.get("act") or s.get("sub", ""))
                 for s in daily[:5]]
        lines.append("【每日】" + "；".join(parts))

    w_map = WEEKLY_ROUTINES.get(name) or {}
    if w_map:
        wparts = []
        for wd in sorted(w_map):
            for seg in w_map[wd]:
                k = (COMMITMENT_KINDS.get(seg.get("kind")) or {}).get("label", "私事")
                wparts.append("%s %s-%s [%s]%s" % (
                    WEEKDAYS[wd], _fmt_hm(seg["start"]), _fmt_hm(seg["end"]), k, seg["act"]))
        lines.append("【每周】" + "；".join(wparts))
    else:
        h = sum(ord(ch) for ch in name)
        if h % 6 == 0:
            lines.append("【每周】周日 14:00-16:00 [私事]来博丽神社散步参拜")

    m_map = MONTHLY_ROUTINES.get(name) or {}
    if m_map:
        mparts = []
        for dom in sorted(m_map):
            for seg in m_map[dom]:
                k = (COMMITMENT_KINDS.get(seg.get("kind")) or {}).get("label", "私事")
                mparts.append("每月%d日 %s-%s [%s]%s" % (
                    dom, _fmt_hm(seg["start"]), _fmt_hm(seg["end"]), k, seg["act"]))
        lines.append("【每月】" + "；".join(mparts))
    else:
        h = sum(ord(ch) for ch in name)
        if h % 4 == 0:
            lines.append("【每月】每月25日 10:00-13:00 [私事]来人类村落逛月末大集")

    yparts = []
    season_cn = dict(SEASONS)
    for (sk, dom), fest in YEARLY_FESTIVALS.items():
        if name in fest["actors"]:
            yparts.append("%s%d日 [节庆]%s（@%s）" % (season_cn[sk], dom, fest["name"], fest["place"]))
    if yparts:
        lines.append("【每年】" + "；".join(yparts))

    return lines


def season_festivals(season_key):
    """列出指定季节的全部年度节庆。"""
    season_cn = dict(SEASONS)
    out = []
    for (sk, dom), fest in sorted(YEARLY_FESTIVALS.items(), key=lambda kv: kv[0][1]):
        if sk == season_key:
            out.append("%s%d日 %s（%s-%s @%s）" % (
                season_cn[sk], dom, fest["name"],
                _fmt_hm(fest["start"]), _fmt_hm(fest["end"]), fest["place"]))
    return out


def build_month_calendar(world, actor_name=None, season_key=None):
    """生成指定季节（28天·4周）的结构化月历数据（供终端 /cal 与手机前端共用）。"""
    from core.clock import (
        DAYS_PER_MONTH, DAYS_PER_YEAR, WEATHERS,
        _pick_deterministic_weather, moon_phase_for_dom,
    )
    cal = world.calendar()
    target = actor_name or world.player
    sk = season_key or cal["season_key"]
    season_keys = [k for k, _ in SEASONS]
    if sk not in season_keys:
        sk = cal["season_key"]
    month_idx = season_keys.index(sk)
    season_cn = dict(SEASONS)[sk]
    year = int(cal["year"])
    is_cur_season = (sk == cal["season_key"])
    cur_dom = int(cal["dom"]) if is_cur_season else -1
    seed = int(getattr(world, "seed", 17) or 17)

    days = []
    for dom in range(1, DAYS_PER_MONTH + 1):
        doy0 = month_idx * DAYS_PER_MONTH + (dom - 1)
        total_day = (year - 1) * DAYS_PER_YEAR + doy0 + 1
        mins = (total_day - 1) * 1440 + 540
        wd = (total_day - 1) % 7
        moon_code, moon_cn, _ = moon_phase_for_dom(dom)
        wcode = _pick_deterministic_weather(seed, total_day, sk, max_anomaly=0)
        wlabel = (WEATHERS.get(wcode) or {}).get("label", "晴")
        segs = day_commitments(world, target, mins)
        fest = YEARLY_FESTIVALS.get((sk, dom))
        has_fest = bool(fest)
        has_monthly = any(s.get("scope") == "monthly" for s in segs)
        has_weekly = any(s.get("scope") == "weekly" for s in segs)
        is_full_moon = (moon_code == "full")
        events = []
        if fest:
            events.append("[节庆] %s（%s-%s @%s）" % (
                fest["name"], _fmt_hm(fest["start"]), _fmt_hm(fest["end"]), fest["place"]))
        for s in segs:
            if s.get("scope") == "yearly":
                continue
            kl = (COMMITMENT_KINDS.get(s.get("kind")) or {}).get("label", "日程")
            events.append("[%s] %s（%s-%s @%s）" % (
                kl, s["act"], _fmt_hm(s["start"]), _fmt_hm(s["end"]), s["place"]))
        days.append({
            "dom": dom,
            "weekday": wd,
            "weekday_cn": WEEKDAYS[wd],
            "total_day": total_day,
            "is_today": is_cur_season and (dom == cur_dom),
            "moon": moon_cn,
            "is_full_moon": is_full_moon,
            "weather": wlabel,
            "has_festival": has_fest,
            "has_monthly": has_monthly,
            "has_weekly": has_weekly,
            "events": events,
        })

    # 近 3 日天气预报（从当前日期起算）
    forecast = []
    cur_total = int(cal["total_day"])
    for off in range(3):
        td = cur_total + off
        c_f = world.calendar((td - 1) * 1440 + 540)
        wc = _pick_deterministic_weather(seed, td, c_f["season_key"], max_anomaly=0)
        wl = (WEATHERS.get(wc) or {}).get("label", "晴")
        tag = "今日" if off == 0 else ("明日" if off == 1 else "后日")
        forecast.append("%s(%s%d日) %s·%s" % (tag, c_f["season"], c_f["dom"], wl, c_f["moon"]))

    return {
        "year": year,
        "season_key": sk,
        "season": season_cn,
        "actor": target,
        "is_current_season": is_cur_season,
        "today_dom": cur_dom,
        "today_text": world.clock_text(),
        "festivals": season_festivals(sk),
        "forecast": forecast,
        "days": days,
    }


def render_month_calendar(world, actor_name=None, season_key=None):
    """渲染终端友好（宽度 <= 68 列）的 28 天月历网格文本行列表。"""
    data = build_month_calendar(world, actor_name=actor_name, season_key=season_key)
    wth = world.weather() if hasattr(world, "weather") else {}
    cal = world.calendar()
    today_env = " · %s · %s" % (wth.get("label") or "晴", cal.get("moon") or "")
    lines = [
        "┌──────────────────────────────────────────────────────────────┐",
        "│  幻想乡四季日历 · 第%d年 %s月（28天·4周）  视角：%s" % (
            data["year"], data["season"], data["actor"]),
        "│  当前：%s%s" % (data["today_text"], today_env),
        "├──────────────────────────────────────────────────────────────┤",
        "│   周一     周二     周三     周四     周五     周六     周日 │",
    ]
    for week in range(4):
        cells = []
        for wd in range(7):
            d = data["days"][week * 7 + wd]
            marks = ""
            if d["has_festival"]:
                marks += "★"
            if d["has_monthly"]:
                marks += "◆"
            elif d["has_weekly"]:
                marks += "●"
            if d["is_full_moon"] and len(marks) < 2:
                marks += "○"
            num = "%2d" % d["dom"]
            if d["is_today"]:
                cell = "[%s%s]" % (num.strip(), marks)
            else:
                cell = " %s%s" % (num, marks)
            # 按视觉宽度对齐到 9 格（★◆●○ 占 2 格宽）
            vis = sum(2 if ord(ch) > 127 else 1 for ch in cell)
            cells.append(cell + " " * max(0, 9 - vis))
        lines.append("│ " + "".join(cells) + "│")
    lines.extend([
        "├──────────────────────────────────────────────────────────────┤",
        "│  图例：[日]今日  ★节庆  ◆月度日程  ●周常约定  ○满月          │",
        "└──────────────────────────────────────────────────────────────┘",
    ])
    if data["festivals"]:
        lines.append("本季（%s月）节庆：%s" % (data["season"], "；".join(data["festivals"])))
    if data["forecast"]:
        lines.append("近三日天象：%s" % " ｜ ".join(data["forecast"]))
    return lines, data
