# -*- coding: utf-8 -*-
"""play/core/relation.py —— 由 world.py 机械拆分（B3）。"""


class RelationMixin(object):
    def _feud_key(self, a, b):
        return "|".join(sorted([a, b]))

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
        self.add_fact("%s和%s闹翻了（%s）" % (a, b, reason), visible=0.7, kind="feud")

    def _end_feud(self, key):
        f = self._feuds().pop(key, None)
        if f:
            self.add_fact("%s和%s总算和好了" % (f.get("a"), f.get("b")), visible=0.5, kind="reconcile")

    def _pairs(self):
        return self.d.setdefault("pairs", {})

    def _rel(self, a, b):
        """a 对 b 的好感：跟玩家算 aff，NPC 之间算 pairs（双向对称）；闹别扭再扣一截。"""
        aa = (self.actor(a) or {}).get("aff") or {}
        bb = (self.actor(b) or {}).get("aff") or {}
        if b == self.player:
            v = int(aa.get(self.player, 0))
        elif a == self.player:
            v = int(bb.get(self.player, 0))
        else:
            v = self._pairs().get("|".join(sorted([a, b])), None)
            if v is None:
                v = (int(aa.get(b, 0)) + int(bb.get(a, 0))) // 2
        if self._feud(a, b):
            v -= 25
        return max(-100, min(100, v))

    def _rel_add(self, a, b, dv):
        """改一对 NPC 的关系；玩家跟人的关系走 aff。"""
        if a == self.player or b == self.player:
            other = b if a == self.player else a
            me = self.actor(self.player) or {}
            aff = me.setdefault("aff", {})
            aff[other] = max(-100, min(100, int(aff.get(other, 0)) + dv))
            return
        key = "|".join(sorted([a, b]))
        old = self._rel(a, b)
        self._pairs()[key] = max(-100, min(100, old + dv))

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
