# -*- coding: utf-8 -*-
"""play/core/object.py —— 由 world.py 机械拆分（B3）。"""
from core._shared import _objview


class ObjectMixin(object):
    def obj(self, ref):
        o = self.d["objects"].get(ref)
        if o:
            return o
        me = self.actor(self.player) or {}
        cands = [x for x in self.d["objects"].values()
                 if x.get("label") == ref and x.get("place") == me.get("place")]
        if len(cands) == 1:
            return cands[0]
        if not cands:
            cands = [x for x in self.d["objects"].values() if x.get("label") == ref or x.get("id") == ref]
        return cands[0] if len(cands) == 1 else None

    def objects_in(self, sub=None, place=None):
        place = place or self.here_place()
        sub = sub or self.here_sub()
        return [o for o in self.d["objects"].values()
                if o.get("place") == place and o.get("sub") == sub]

    def object_view(self, o):
        text = _objview(o)
        holder = o.get("in_use")
        if holder:
            text += "（%s 正用着）" % holder
        return text

    def _check_target(self, me, o, ignore_hold=False):
        holder = o.get("in_use")
        if holder and holder != self.player and not ignore_hold:
            return "「%s」正被%s用着，等一下或换一样" % (o.get("label"), holder)
        if o.get("place") != me.get("place"):
            return "「%s」不在%s，你现在在%s" % (o.get("label"), o.get("place"), me.get("place"))
        if o.get("sub") != me.get("sub"):
            if not self.connected(me.get("sub"), o.get("sub")):
                return "从%s到%s没有门相通" % (me.get("sub"), o.get("sub"))
            me["sub"] = o.get("sub")
            me["xy"] = list(o.get("xy", [1, 1]))[:2]
            self.last_walk = o.get("sub")
        return None
