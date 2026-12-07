# -*- coding: utf-8 -*-
"""世界层门面：状态、存取与核心规则入口。

B3 之后具体职责拆到 play/core/：
  clock 时间显示 / actor 人·地点·关系索引 / travel 路网与地图
  object 物体 / schedule 每刻推进 / relation 关系与恩怨
  view 界面渲染 / rule 变更应用与事实

外部只认 World，不直接依赖 core 里的类。
"""
import copy
import json
import os

from core._shared import *  # noqa: F401,F403
from core._shared import _clip, _dw, _fit, _pad, _objview  # noqa: F401
from core.clock import ClockMixin
from core.actor import ActorMixin
from core.travel import TravelMixin
from core.object import ObjectMixin
from core.schedule import ScheduleMixin
from core.relation import RelationMixin
from core.view import ViewMixin
from core.rule import RuleMixin


def migrate_save(ver, d):
    """把旧版存档的世界字典迁移到当前 schema；未知旧版直接报错。"""
    if ver == 0:
        return d
    raise ValueError("没有从存档版本 %d 迁移的规则" % ver)


class World(ClockMixin, ActorMixin, TravelMixin, ObjectMixin, ScheduleMixin,
            RelationMixin, ViewMixin, RuleMixin):
    def __init__(self, data=None, seed=17):
        if isinstance(data, str):
            data = None
        self.d = copy.deepcopy(data) if data else load_default()
        self.rnd = random.Random(seed)
        self.seed = seed
        self.log = []
        self.rejects = []
        self.last_walk = None
        self.narration = []
        self.d.setdefault("feuds", {})

    SAVE_SCHEMA = 1

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict) and "world" in raw and "schema_version" in raw:
            ver = int(raw.get("schema_version") or 1)
            if ver > cls.SAVE_SCHEMA:
                raise ValueError("存档版本 %d 高于本游戏支持的 %d，请先更新游戏"
                                 % (ver, cls.SAVE_SCHEMA))
            d = raw["world"]
            while ver < cls.SAVE_SCHEMA:
                d = migrate_save(ver, d)
                ver += 1
        else:
            d = raw          # v0 旧档：文件本身就是世界字典
        return cls(d)

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        payload = {"schema_version": self.SAVE_SCHEMA, "world": self.d}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)

    @property
    def player(self):
        return self.d["player"]

    @property
    def minutes(self):
        return self.d["clock"]["minutes"]

    @property
    def day(self):
        return self.d["clock"]["minutes"] // 1440 + 1

    EVENT_BANK = {
        "shrine": [
            ("{w}在神社门口摆了一排捡来的小石头", 0.35, {"神社香火": 1}, None),
            ("{w}把供品分了一半给路过的狐狸", 0.45, {"神社香火": 2}, None),
            ("{w}在赛钱箱前站了很久，最后什么也没投", 0.30, {}, None),
            ("{w}把石阶重新扫了一遍，扫完又觉得没扫干净", 0.30, {"神社香火": 1}, ("body", -2)),
            ("{w}把赛钱箱底下卡住的硬币抠了出来", 0.35, {"神社香火": 2}, ("coins", 2)),
            ("{w}在神殿里点了一炷香，坐了一会儿才走", 0.30, {"神社香火": 2}, ("mood", 2)),
            ("{w}把倒在路边的石灯笼扶正了", 0.30, {"神社香火": 1}, None),
        ],
        "village": [
            ("{w}在集市上为了一把菜刀跟人争起来", 0.55, {"村中警戒": 2}, ("feud", 2, "为了一把菜刀")),
            ("{w}在告示板前贴了张寻物启事", 0.40, {}, None),
            ("{w}把喝醉的熟人一路拖回了家", 0.35, {}, ("aff", 2)),
            ("{w}在铃奈庵门口跟店主聊了半天，最后什么也没买", 0.30, {}, None),
            ("{w}在寺子屋外头等孩子下课", 0.30, {}, ("mood", 1)),
            ("{w}帮人把翻倒的车扶起来，袖子蹭了一身灰", 0.35, {"村中警戒": -1}, ("body", -1)),
            ("{w}在鲵吞亭里坐了一下午，酒钱付了两次", 0.45, {}, ("drunk", 8)),
            ("{w}把集市上断掉的秤杆换了根新的", 0.30, {"村中警戒": -1}, None),
            ("{w}和卖菜的老婆婆为了几文钱讲了半天价", 0.35, {}, None),
        ],
        "mansion": [
            ("{w}把馆里的窗帘全拆下来洗了", 0.45, {}, ("body", -2)),
            ("{w}又没敲门就进了图书馆", 0.40, {}, None),
            ("{w}和门房吵了两句，因为来访簿上没写名字", 0.50, {}, ("feud", 1, "来访簿上没写名字")),
            ("{w}在厨房里研究了一晚上的甜点", 0.35, {}, ("satiety", 6)),
            ("{w}把走廊的地板擦得能照出人影", 0.30, {}, ("body", -2)),
            ("{w}在藏书室里发现一本没登记过的书", 0.45, {}, ("mood", 2)),
        ],
        "water": [
            ("{w}从水里捞上来一只湿透的鞋", 0.40, {}, None),
            ("{w}对着水面发呆，手里的鱼溜了", 0.30, {}, None),
            ("{w}在岸边和一艘空船较了半天劲", 0.35, {}, None),
            ("{w}在湖边洗了把脸，水凉得吸了口气", 0.25, {}, ("body", 1)),
            ("{w}绕着湖走了一圈，什么也没找到", 0.30, {}, ("body", -2)),
            ("{w}在河滩上捡到一截被水泡白的绳子", 0.35, {}, None),
        ],
        "mountain": [
            ("{w}在山道上滑了一跤，滚了一身土", 0.45, {}, ("body", -2)),
            ("{w}用相机拍到了什么，自己先乐了半天", 0.55, {}, ("mood", 2)),
            ("{w}在半山腰停下来，看了很久的云", 0.30, {}, None),
            ("{w}在瀑布底下站了一会儿，回来时头发还在滴水", 0.35, {}, None),
            ("{w}把挡路的大石头挪到了道边", 0.35, {}, ("body", -2)),
            ("{w}在山道上遇到人，指了路又忘了自己要去哪", 0.30, {}, None),
        ],
        "wild": [
            ("{w}在竹林里迷了路，走了小半个时辰才出来", 0.40, {}, ("body", -3)),
            ("{w}在花田边上睡着了，醒来满身都是花瓣", 0.35, {}, ("mood", 1)),
            ("{w}追着一只不认识的妖精跑远了", 0.45, {}, None),
            ("{w}在林子里捡了一兜能吃的菌子", 0.35, {}, ("satiety", 5)),
            ("{w}被什么声音吓了一跳，在原地站了好一会儿", 0.40, {}, ("mood", -2)),
        ],
        "other": [
            ("{w}一个人坐了很久", 0.25, {}, None),
            ("{w}把随身的包翻了一遍，像在清点什么", 0.20, {}, None),
            ("{w}和路过的人闲扯了几句就散了", 0.30, {}, None),
            ("{w}在路边蹲着看蚂蚁搬东西", 0.20, {}, None),
        ],
    }

    PLACE_EVENTS = {
        "博丽神社": [
            ("{w}把赛钱箱里的硬币一枚枚码好", 0.35, {"神社香火": 2}, ("coins", 3)),
            ("{w}在仓库里翻出半坛旧酒，尝了一口就皱眉", 0.35, {}, ("drunk", 4)),
            ("{w}把廊下的矮桌擦了一遍，又摆上茶具", 0.30, {}, None),
        ],
        "人类村落": [
            ("{w}在寺子屋帮孩子们默写，最后自己先睡着了", 0.40, {}, ("body", -1)),
            ("{w}在鲵吞亭替人垫了酒钱", 0.40, {}, ("feud", 1, "酒钱没还")),
            ("{w}在集市上支了个摊，半天没开张", 0.30, {}, None),
        ],
        "红魔馆": [
            ("{w}在图书馆整理了一上午的书，抽出一本又插回去", 0.30, {}, None),
            ("{w}把馆里的钟全拨快了一刻钟", 0.35, {}, None),
            ("{w}在后厨试做新点心，厨房飘出焦味", 0.45, {}, ("satiety", 4)),
        ],
        "白玉楼": [
            ("{w}在庭园里修剪了一整排枯枝", 0.30, {}, ("body", -2)),
            ("{w}对着石阶上落的花站了很久", 0.30, {}, None),
            ("{w}在楼里翻旧账本，翻到一半就叹气", 0.35, {}, ("mood", -1)),
        ],
        "永远亭": [
            ("{w}在药房里称了一下午的药", 0.30, {}, None),
            ("{w}被兔子们围住，口袋里塞满了不知名的草", 0.40, {}, None),
            ("{w}在诊室门口贴了张新的出诊时间", 0.25, {}, None),
        ],
        "香霖堂": [
            ("{w}把货架上的东西重新标了一遍价", 0.30, {}, None),
            ("{w}在柜台后打了个盹，有客人来也没醒", 0.35, {}, ("body", 1)),
            ("{w}从仓库里搬出一台谁都不认识的旧机器", 0.45, {}, None),
        ],
        "守矢神社": [
            ("{w}在参拜道上扫了半天落叶", 0.30, {"神社香火": 1}, ("body", -2)),
            ("{w}在御柱上系了新的注连绳", 0.35, {"神社香火": 2}, None),
        ],
        "地灵殿": [
            ("{w}在殿里擦了半天的地", 0.30, {}, ("body", -2)),
            ("{w}被宠物们缠着喂了一上午的食", 0.35, {}, None),
        ],
    }
