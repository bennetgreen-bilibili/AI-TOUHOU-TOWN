# -*- coding: utf-8 -*-
"""play/core/view.py —— 由 world.py 机械拆分（B3）。"""
from core._shared import rel_label


class ViewMixin(object):
    def describe_state(self):
        me = self.actor(self.player) or {}
        lines = []
        lines.append("时间：第 %d 天 %02d:%02d" % self.fmt())
        ident = me.get("identity") or "/".join(me.get("tags", []))
        if me.get("ability"):
            ident = ident + "，" + me["ability"]
        lines.append("你：%s（%s）体力%d 灵力%d 心情%+d 醉意%d 饱食%d 文%d"
                     % (self.player, ident, me.get("body", 0), me.get("spirit", 60),
                        me.get("mood", 0), me.get("drunk", 0), me.get("satiety", 0), me.get("coins", 0)))
        hints = []
        if me.get("body", 100) < 20:
            hints.append("你累得眼皮发沉，走远路会慢很多")
        if me.get("satiety", 100) < 15:
            hints.append("肚子在叫，再不吃要掉体力")
        if me.get("drunk", 0) >= 60:
            hints.append("酒劲上头，说话和走路都不太稳")
        if me.get("spirit", 100) < 20:
            hints.append("灵力见底，用不了几次符卡")
        if hints:
            lines.append("体征：" + "；".join(hints))
        lines.append("位置：%s·%s" % (me.get("place"), me.get("sub")))
        bag = [it.get("label") for it in self.items_of()]
        lines.append("身上：" + ("、".join(bag) if bag else "空着手"))
        subs = self.subs()
        ps = me.get("place")
        doors = [d for d in (self.d["places"].get(ps, {}).get("doors") or [])]
        reach = []
        for s in subs:
            if s == me.get("sub"):
                continue
            if any((a == me.get("sub") and b == s) or (b == me.get("sub") and a == s) for a, b in doors):
                reach.append(s)
        if reach:
            lines.append("本地点能去的子区域：%s（其他子区域没门通）" % "、".join(reach))
        objs = self.objects_in()
        if objs:
            lines.append("附近：" + "、".join(self.object_view(o) for o in objs[:10]))
        here = [n for n in self.actors_in(awake_only=False) if n != self.player]
        if here:
            bits = []
            for n in here[:8]:
                a = self.actor(n)
                v = self._rel(self.player, n)
                bits.append("%s（%s，%s %+d）"
                            % (n, "醒着" if a.get("awake", True) else "睡着",
                               rel_label(v), v))
            lines.append("同房间里：" + "、".join(bits))
        else:
            lines.append("同房间里：没有别人")
        others = [n for n in self.actors_at(ps) if n != self.player]
        link = []
        for i, a in enumerate(others):
            for b in others[i + 1:]:
                v = self._rel(a, b)
                if abs(v) >= 8:
                    link.append((abs(v), a, b, v))
        link.sort(reverse=True)
        if link:
            lines.append("他们之间：" + "、".join(
                "%s—%s %s(%+d)" % (a, b, rel_label(v), v)
                for _, a, b, v in link[:3]))
        vs = [x for x in (self.d.get("visits") or []) if x.get("place") == ps]
        if vs:
            lines.append("最近串门：" + "；".join(
                "%s来找%s" % (x["a"], x["b"]) for x in vs[-2:]))
        same_place = [n for n in self.actors_at(ps) if n != self.player and n not in here]
        if same_place:
            lines.append("同一地点别处：" + "、".join(same_place[:8]))
        nbs = self.neighbors()[:6]
        if nbs:
            lines.append("从这里出发（步行分钟）：" + "、".join("%s %d" % (n, w) for n, w in nbs))
        lines.append("世界：" + " ".join("%s%d" % (k, v) for k, v in self.d["flags"].items()))
        recent = [f for f in self.d["facts"][-3:]]
        if recent:
            lines.append("最近发生：" + "；".join(f["text"] for f in recent))
        heard = []
        for f in reversed(self.d["facts"][-60:]):
            sp = [n for n in (f.get("known") or []) if n != self.player]
            if sp and f.get("kind") not in ("arrive", "walk"):
                heard.append("%s（%d 人在说）" % (f["text"], len(sp)))
            if len(heard) >= 2:
                break
        if heard:
            lines.append("村里在传：" + "；".join(reversed(heard)))
        feuds = []
        for f in self._feuds().values():
            if f.get("until", 0) <= self.minutes:
                continue
            a, b = f.get("a"), f.get("b")
            if self.player in (a, b) or a in here or b in here:
                left = max(0, f["until"] - self.minutes)
                feuds.append("%s 与 %s 不睦（%s，还要 %d 小时）"
                             % (a, b, f.get("reason", "一点小事"), int(left // 60)))
        if feuds:
            lines.append("不睦：" + "；".join(feuds[:3]))
        return "\n".join(lines)
