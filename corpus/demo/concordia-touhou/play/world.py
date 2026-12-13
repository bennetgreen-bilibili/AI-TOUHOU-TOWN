# -*- coding: utf-8 -*-
"""世界层门面：状态、存取与核心规则入口。

B3 之后具体职责拆到 play/core/：
  clock 时间显示 / actor 人·地点·关系索引 / travel 路网与地图
  object 物体 / schedule 每刻推进 / relation 多维关系与派系声望
  view 界面渲染 / rule 变更应用与事实 / effects 效果总线与涟漪 / economy 区域商铺与送礼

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
from core import events as events_mod
from core import effects as effects_mod
from core import economy as economy_mod
from core import groups as groups_mod
from core import species as species_mod
from core import abilities as abilities_mod


def _migrate_v1_to_v2(d):
    """把 v1 存档迁移到 v2：合并分裂的 aff/pairs/feuds 到 relations，初始化 regions/factions。"""
    effects_mod.ensure_world_systems(d)
    rels = d.setdefault("relations", {})
    actors = d.get("actors") or {}
    pairs = d.get("pairs") or {}

    # 1. 先从 pairs 迁移 NPC-NPC 关系
    for key, v in pairs.items():
        if "|" not in key:
            continue
        iv = max(-100, min(100, int(v or 0)))
        rels.setdefault(key, {"affinity": iv, "trust": iv // 2, "tags": []})

    # 2. 合并 actors[*]["aff"]（双向取较新的非零值或均值，消除方向分裂）
    seen = {}
    for a_name, a_data in actors.items():
        for b_name, val in ((a_data or {}).get("aff") or {}).items():
            if not b_name or a_name == b_name:
                continue
            key = "|".join(sorted([a_name, b_name]))
            seen.setdefault(key, []).append(int(val or 0))
    for key, vals in seen.items():
        if key not in rels:
            avg = int(round(sum(vals) / float(len(vals))))
            avg = max(-100, min(100, avg))
            rels[key] = {"affinity": avg, "trust": avg // 2, "tags": []}

    # 3. 迁移活跃 feuds 为关系标签
    for key, f in (d.get("feuds") or {}).items():
        if key not in rels:
            rels[key] = {"affinity": 0, "trust": 0, "tags": []}
        tags = rels[key].setdefault("tags", [])
        if not any(t.get("id") == "feud" for t in tags):
            tags.append({"id": "feud", "label": "不睦", "until": f.get("until")})

    return d


def _migrate_v2_to_v3(d):
    """把 v2 存档迁移到 v3：初始化 market/ventures/groups，并把旧版小额文钱折算到 1文≈1日元新刻度。"""
    effects_mod.ensure_world_systems(d)
    if not d.get("_economy_v3"):
        actors = d.get("actors") or {}
        for nm, a in actors.items():
            if not isinstance(a, dict):
                continue
            old_c = int(a.get("coins") or 0)
            base_c = economy_mod.default_starting_coins(nm, a)
            # 旧版 1 文约等于新版 40~50 文；初始小额（<=100）直接按一设分层身家定标，旧档积蓄则按比例折算
            if old_c <= 100:
                a["coins"] = base_c
            elif old_c <= 300:
                a["coins"] = max(base_c, old_c * 45)
        d["_economy_v3"] = True
    return d


def migrate_save(ver, d):
    """把旧版存档的世界字典迁移到当前 schema；未知旧版直接报错。"""
    if ver == 0:
        return _migrate_v2_to_v3(_migrate_v1_to_v2(d))
    if ver == 1:
        return _migrate_v1_to_v2(d)
    if ver == 2:
        return _migrate_v2_to_v3(d)
    raise ValueError("没有从存档版本 %d 迁移的规则" % ver)


class World(ClockMixin, ActorMixin, TravelMixin, ObjectMixin, ScheduleMixin,
            RelationMixin, ViewMixin, RuleMixin):
    def __init__(self, data=None, seed=17):
        if isinstance(data, str):
            data = None
        self.d = copy.deepcopy(data) if data else load_default()
        effects_mod.ensure_world_systems(self.d)
        if not self.d.get("_economy_v3"):
            _migrate_v2_to_v3(self.d)
        self.rnd = random.Random(seed)
        self.seed = seed
        self.log = []
        self.rejects = []
        self.last_walk = None
        self.narration = []
        self._recent_events = []
        self.d.setdefault("feuds", {})
        for nm, a in (self.d.get("actors") or {}).items():
            species_mod.apply_species_defaults(nm, a)
            abilities_mod.sync_actor_spells(nm, a)
        groups_mod.ensure_groups(self)

    SAVE_SCHEMA = 3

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
            d = migrate_save(1, d)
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

    EVENT_BANK = events_mod.EVENT_BANK
    PLACE_EVENTS = events_mod.PLACE_EVENTS
