# -*- coding: utf-8 -*-
"""play/core/actor.py —— 由 world.py 机械拆分（B3）。"""


class ActorMixin(object):
    def actor(self, name):
        a = self.d["actors"].get(name)
        if a is None:
            a = self.d["actors"].get(self._actor_name(name))
        return a

    def items_of(self, name=None):
        a = self.actor(name or self.player)
        if not a:
            return []
        return a.setdefault("items", [])

    def item_of(self, ref, name=None):
        ref = str(ref or "")
        for it in self.items_of(name):
            if it.get("label") == ref or (ref and ref in it.get("label", "")):
                return it
        return None

    def _actor_name(self, name):
        if name in self.d["actors"]:
            return name
        for k in self.d["actors"]:
            if name and (k.startswith(name) or k.endswith(name) or name in k):
                return k
        return name

    def place_of(self, name=None):
        a = self.actor(name or self.player) or {}
        return a.get("place")

    def sub_of(self, name=None):
        a = self.actor(name or self.player) or {}
        return a.get("sub")

    def here_sub(self):
        return self.sub_of()

    def here_place(self):
        return self.place_of()

    def subs(self, place=None):
        p = self.d["places"].get(place or self.here_place())
        return list(p["subs"]) if p else []

    def connected(self, sub_a, sub_b):
        p = self.d["places"].get(self.here_place())
        if not p:
            return False
        for a, b in p["doors"]:
            if (a == sub_a and b == sub_b) or (b == sub_a and a == sub_b):
                return True
        return sub_a == sub_b

    def neighbors(self, place=None):
        g = self.d["travel"].get(place or self.here_place()) or {}
        return sorted(g.items(), key=lambda kv: (kv[1], kv[0]))

    def actors_in(self, sub=None, place=None, awake_only=False):
        place = place or self.here_place()
        sub = sub or self.here_sub()
        out = []
        for name, a in self.d["actors"].items():
            if a.get("place") != place or a.get("sub") != sub:
                continue
            if awake_only and not a.get("awake", True):
                continue
            out.append(name)
        out.sort(key=lambda n: 0 if n == self.player else 1)
        return out

    def actors_at(self, place):
        return [n for n, a in self.d["actors"].items() if a.get("place") == place]

    def near(self, who, ref):
        o = self.obj(ref)
        if not o:
            return False, "世界上没有「%s」这样东西" % ref
        a = self.actor(who)
        if not a:
            return False, "没有「%s」这个人" % who
        if o.get("place") != a.get("place"):
            return False, "「%s」不在%s" % (o.get("label"), a.get("place"))
        if o.get("sub") != a.get("sub"):
            return False, "「%s」在%s" % (o.get("label"), o.get("sub"))
        ax, ay = a["xy"]
        ox, oy = o.get("xy", [ax, ay])
        if abs(ax - ox) + abs(ay - oy) > 3:
            return False, "你离「%s」太远了" % o.get("label")
        return True, ""

    def set_player(self, name):
        """换个视角：存档里的 player 改掉，缺关系的人顺手补上。"""
        n = self._actor_name(name)
        if not n or n not in self.d["actors"]:
            return None
        self.d["player"] = n
        self.seed_relations_for(n)
        return n

    def seed_relations_for(self, name):
        """新加进来的角色（或删过 aff 的人）：按世界数据里的正典配对补一份初始好感。"""
        name = self._actor_name(name)
        a = self.d["actors"].get(name)
        if not a:
            return None
        a.setdefault("aff", {})
        meta = self.d.get("meta") or {}
        tiers = meta.get("relation_tiers") or {}
        for row in meta.get("relation_pairs") or []:
            x, y, tier = row[0], row[1], row[2]
            if name not in (x, y):
                continue
            other = y if name == x else x
            if other not in self.d["actors"]:
                continue
            v = int(tiers.get(tier, 0))
            if other not in a["aff"]:
                a["aff"][other] = v
            if name not in self.d["actors"][other].setdefault("aff", {}):
                self.d["actors"][other]["aff"][name] = v
        return a

    def _still_there(self, name, o):
        a = self.actor(name) or {}
        return a.get("place") == o.get("place") and a.get("sub") == o.get("sub")
