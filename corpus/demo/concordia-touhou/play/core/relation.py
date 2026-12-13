# -*- coding: utf-8 -*-
"""play/core/relation.py —— 统一多维关系（亲密 affinity / 信赖 trust / 动态标签 tags）与派系声望。

P1 重设计要点：
- 彻底修复旧版“NPC.aff[player] 与 player.aff[npc] 读写方向分裂”的隐患；
- 以 world.d["relations"][sorted_key] 为单一事实来源，写入时镜像同步旧 aff / pairs 保持向后兼容；
- 新增 trust（信赖度）与动态关系标签（如 恩情 / 不睦 / 共战之谊 / 酒友）。
"""

from core import effects as effects_mod
from core import bonds as bonds_mod
from core._shared import rel_label


class RelationMixin(object):
    def _rel_key(self, a, b):
        return "|".join(sorted([str(a), str(b)]))

    def _feud_key(self, a, b):
        return self._rel_key(a, b)

    def _feuds(self):
        return self.d.setdefault("feuds", {})

    def _feud(self, a, b):
        f = self._feuds().get(self._feud_key(a, b))
        if f and f.get("until", 0) > self.minutes:
            return f
        return None

    def _start_feud(self, a, b, days, reason):
        until = self.minutes + int(days) * 1440
        self._feuds()[self._feud_key(a, b)] = {"until": until, "reason": reason[:40],
                                                "a": a, "b": b}
        self.add_rel_tag(a, b, "feud", label="不睦", until=until)
        self.add_fact("%s和%s闹翻了（%s）" % (a, b, reason), visible=0.7, kind="feud")

    def _end_feud(self, key):
        f = self._feuds().pop(key, None)
        if f:
            a, b = f.get("a"), f.get("b")
            if a and b:
                self.remove_rel_tag(a, b, "feud")
            self.add_fact("%s和%s总算和好了" % (a, b), visible=0.5, kind="reconcile")

    def _pairs(self):
        return self.d.setdefault("pairs", {})

    def _relations(self):
        return self.d.setdefault("relations", {})

    def _seed_rel_entry(self, a, b):
        """从旧 aff / pairs 初始化统一关系条目（仅在首次访问该对关系时执行）。"""
        key = self._rel_key(a, b)
        rels = self._relations()
        if key in rels and isinstance(rels[key], dict):
            entry = rels[key]
            entry.setdefault("affinity", 0)
            entry.setdefault("trust", int(entry["affinity"] // 2))
            entry.setdefault("tags", [])
            return entry

        aa = (self.actor(a) or {}).get("aff") or {}
        bb = (self.actor(b) or {}).get("aff") or {}
        if b == self.player:
            v = int(aa.get(self.player, bb.get(a, 0)))
        elif a == self.player:
            v = int(bb.get(self.player, aa.get(b, 0)))
        else:
            p_val = self._pairs().get(key)
            if p_val is not None:
                v = int(p_val)
            else:
                v = (int(aa.get(b, 0)) + int(bb.get(a, 0))) // 2
        v = max(-100, min(100, v))
        entry = {
            "affinity": v,
            "trust": max(-100, min(100, v // 2)),
            "tags": [],
            "_synced": v,
        }
        rels[key] = entry
        self._sync_legacy_aff(a, b, v)
        return entry

    def _sync_legacy_aff(self, a, b, aff_val):
        """镜像同步旧 aff / pairs 字段，保证历史测试与 UI 读取完全一致。"""
        A = self.actor(a)
        B = self.actor(b)
        if A is not None and B is not None:
            A.setdefault("aff", {})[b] = aff_val
            B.setdefault("aff", {})[a] = aff_val
        if a != self.player and b != self.player:
            self._pairs()[self._rel_key(a, b)] = aff_val
        entry = self._relations().get(self._rel_key(a, b))
        if isinstance(entry, dict):
            entry["_synced"] = aff_val

    def relation(self, a, b):
        """返回 a 与 b 的完整多维关系视图（含结构关系 bond、活跃标签与不睦修正后的有效亲密）。"""
        if not a or not b or a == b:
            return {"affinity": 0, "trust": 0, "bond": "", "bond_note": "", "tags": []}
        entry = self._seed_rel_entry(a, b)
        # 清理过期标签
        now = self.minutes
        raw_tags = entry.get("tags") or []
        keep = [t for t in raw_tags if t.get("until") is None or int(t.get("until", 0)) > now]
        if len(keep) != len(raw_tags):
            entry["tags"] = keep
        aff = int(entry.get("affinity", 0))
        if self._feud(a, b):
            aff = max(-100, aff - 25)
        bond, bond_note = self._resolve_bond(a, b, entry)
        return {
            "affinity": max(-100, min(100, aff)),
            "trust": max(-100, min(100, int(entry.get("trust", 0)))),
            "bond": bond,
            "bond_note": bond_note,
            "tags": list(keep),
        }

    def _resolve_bond(self, a, b, entry=None):
        """解析一对角色的结构性关系标识（如 姐妹、主仆、式神、师徒）。"""
        if not a or not b or a == b:
            return "", ""
        if entry is None:
            entry = self._relations().get(self._rel_key(a, b))
        if isinstance(entry, dict) and entry.get("bond") is not None:
            b_val = str(entry.get("bond") or "").strip()
            b_note = str(entry.get("bond_note") or "").strip()
            if b_val:
                return b_val, b_note
        meta_pairs = (self.d.get("meta") or {}).get("relation_pairs")
        return bonds_mod.lookup_canonical_bond(a, b, meta_pairs=meta_pairs)

    def rel_bond(self, a, b):
        """返回 a 与 b 的结构关系标识（如 姐妹/主仆/师徒），无则返回空串。"""
        return self._resolve_bond(a, b)[0]

    def rel_bond_note(self, a, b):
        """返回 a 与 b 的结构关系说明，无则返回空串。"""
        return self._resolve_bond(a, b)[1]

    def set_rel_bond(self, a, b, bond, note=""):
        """设置或覆盖一对角色的结构关系标识。"""
        if not a or not b or a == b:
            return
        entry = self._seed_rel_entry(a, b)
        entry["bond"] = str(bond or "").strip()[:16]
        if note:
            entry["bond_note"] = str(note).strip()[:40]

    def rel_display(self, a, b):
        """返回综合关系标识：有结构关系时为「姐妹·挚友」「主仆·不对付」等，否则为好感档位。"""
        if not a or not b or a == b:
            return "陌生人"
        tier = rel_label(self._rel(a, b))
        bond = self.rel_bond(a, b)
        return bonds_mod.format_rel_display(bond, tier)

    def bonds_of(self, name):
        """列出某角色在当前世界中的所有结构关系 [(other, bond, note), ...]。"""
        actors = self.d.get("actors") or {}
        if not name or name not in actors:
            return []
        out = []
        for other in actors:
            if other == name:
                continue
            bond, note = self._resolve_bond(name, other)
            if bond:
                out.append((other, bond, note))
        return out

    def trust(self, a, b):
        return self.relation(a, b)["trust"]

    def rel_tags(self, a, b):
        return self.relation(a, b)["tags"]

    def add_rel_tag(self, a, b, tag_id, label=None, until=None):
        if not a or not b or a == b or not tag_id:
            return
        entry = self._seed_rel_entry(a, b)
        tags = entry.setdefault("tags", [])
        rec = {
            "id": str(tag_id),
            "label": str(label or effects_mod.REL_TAG_LABELS.get(tag_id, tag_id))[:16],
            "until": int(until) if until is not None else None,
        }
        for i, t in enumerate(tags):
            if t.get("id") == rec["id"]:
                tags[i] = rec
                return
        tags.append(rec)

    def remove_rel_tag(self, a, b, tag_id):
        if not a or not b or a == b or not tag_id:
            return
        entry = self._seed_rel_entry(a, b)
        entry["tags"] = [t for t in (entry.get("tags") or []) if t.get("id") != tag_id]

    def _rel(self, a, b):
        """a 与 b 的有效亲密度（统一单一来源；闹别扭扣 25）。"""
        if not a or not b or a == b:
            return 0
        key = self._rel_key(a, b)
        if key not in self._relations():
            entry = self._seed_rel_entry(a, b)
        else:
            entry = self._relations()[key]
            synced = entry.get("_synced", entry.get("affinity", 0))
            # 兼容外部/旧测试直接裸改 pairs 或单边/双边 aff 的写法
            override = None
            if a != self.player and b != self.player and key in self._pairs():
                pv = int(self._pairs()[key])
                if pv != synced:
                    override = pv
            if override is None:
                aa = (self.actor(a) or {}).get("aff") or {}
                bb = (self.actor(b) or {}).get("aff") or {}
                va = int(aa[b]) if b in aa else None
                vb = int(bb[a]) if a in bb else None
                if va is not None and va != synced:
                    override = va
                elif vb is not None and vb != synced:
                    override = vb
            if override is not None:
                ov = max(-100, min(100, override))
                entry["affinity"] = ov
                self._sync_legacy_aff(a, b, ov)
        v = int(entry.get("affinity", 0))
        if self._feud(a, b):
            v -= 25
        return max(-100, min(100, v))

    def _rel_update(self, a, b, affinity_delta=0, trust_delta=0, ripple=False):
        """底层统一更新一对角色的多维关系，并镜像同步旧 aff / pairs。"""
        if not a or not b or a == b:
            return {"affinity": 0, "trust": 0, "tags": []}
        entry = self._seed_rel_entry(a, b)
        if affinity_delta:
            entry["affinity"] = max(-100, min(100, int(entry.get("affinity", 0)) + int(affinity_delta)))
        if trust_delta:
            entry["trust"] = max(-100, min(100, int(entry.get("trust", 0)) + int(trust_delta)))
        self._sync_legacy_aff(a, b, entry["affinity"])
        if ripple and (affinity_delta or trust_delta):
            effects_mod._propagate_social_ripple(self, a, b, int(affinity_delta), int(trust_delta))
        return self.relation(a, b)

    def _rel_add(self, a, b, dv, trust_dv=0, ripple=False):
        """兼容旧接口：修改一对角色的关系（默认不强制涟漪，玩家交互经 EffectBus 触发涟漪）。"""
        if not a or not b or a == b:
            return
        self._rel_update(a, b, affinity_delta=int(dv or 0), trust_delta=int(trust_dv or 0), ripple=ripple)

    def faction_standing(self, place_or_faction=None):
        effects_mod.ensure_world_systems(self.d)
        key = place_or_faction or self.here_place()
        if key not in self.d["factions"]:
            key = effects_mod.region_of_place(key)
        return int(self.d["factions"].get(key, 0))

    def region_state(self, place_or_region=None):
        effects_mod.ensure_world_systems(self.d)
        key = place_or_region or self.here_place()
        if key not in self.d["regions"]:
            key = effects_mod.region_of_place(key)
        return dict(self.d["regions"].get(key) or {})

    def _mood(self, name, delta):
        a = self.actor(name)
        if a:
            a["mood"] = max(-100, min(100, int(a.get("mood", 0)) + delta))

    def _purge_feuds(self):
        for key in list(self._feuds()):
            if self._feuds()[key].get("until", 0) <= self.minutes:
                self._end_feud(key)

    @staticmethod
    def _cat_of(place):
        for key, words in (("shrine", ("神社", "祠")), ("mansion", ("红魔馆", "白玉楼", "永远亭", "邸")),
                           ("village", ("村落", "村", "集")), ("water", ("湖", "河", "泉", "川")),
                           ("mountain", ("山", "瀑布", "涧")), ("wild", ("森林", "竹林", "花田", "丘"))):
            if any(w in place for w in words):
                return key
        return "other"
