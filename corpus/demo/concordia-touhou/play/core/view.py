# -*- coding: utf-8 -*-
"""play/core/view.py —— 由 world.py 机械拆分（B3）。"""
from core._shared import rel_label
from core import routines as routines_mod
from core import effects as effects_mod
from core import situations as situations_mod
from core import traits as traits_mod
from core import economy as economy_mod
from core import ventures as ventures_mod
from core import groups as groups_mod
from core import species as species_mod
from core import abilities as abilities_mod


class ViewMixin(object):
    def describe_state(self):
        me = self.actor(self.player) or {}
        lines = []
        cal = self.calendar()
        w_info = self.weather() if hasattr(self, "weather") else {"label": "晴"}
        lines.append("时间：%s（第 %d 天｜%s·%s）" % (
            self.clock_text(), self.fmt()[0], w_info.get("label", "晴"), cal.get("moon", "")))
        chints = routines_mod.player_commitment_hints(self)
        if chints:
            lines.append("当下约定：" + "；".join(chints[:2]))
        ident = me.get("identity") or "/".join(me.get("tags", []))
        if me.get("ability"):
            ident = ident + "，" + me["ability"]
        lines.append("你：%s（%s）体力%d 灵力%d 心情%+d 醉意%d 饱食%d 文%d"
                     % (self.player, ident, me.get("body", 0), me.get("spirit", 60),
                        me.get("mood", 0), me.get("drunk", 0), me.get("satiety", 0), me.get("coins", 0)))
        prof = species_mod.classify_species(self.player, me)
        hints = []
        if me.get("body", 100) < 20:
            hints.append("你累得眼皮发沉，走远路会慢很多")
        if prof["satiety_decay"] > 0 and me.get("satiety", 100) < 15:
            hints.append("肚子在叫，再不吃要掉体力")
        if me.get("drunk", 0) >= max(60, prof["drunk_misstep_threshold"] - 10):
            hints.append("酒劲上头，说话和走路都不太稳")
        if me.get("spirit", 100) < 20:
            hints.append("灵力见底，用不了几次符卡")
        if hints:
            lines.append("体征：" + "；".join(hints))
        sp_hints = species_mod.species_status_hints(self, self.player, me)
        if sp_hints:
            lines.append("种族状态：" + "；".join(sp_hints))
        ab_sum = abilities_mod.ability_summary(self.player, me)
        if ab_sum:
            lines.append("特殊能力：" + ab_sum)
        buffs = effects_mod.active_buffs(me, self.minutes)
        buff_labels = [b.get("label") for b in buffs if b.get("label")]
        lo_d, hi_d = prof["drunk_sweet_spot"]
        if lo_d <= int(me.get("drunk", 0)) <= hi_d:
            buff_labels.insert(0, "微醺(社交更顺)")
        if int(me.get("satiety", 0)) >= 75:
            buff_labels.append("饱足(心境舒畅)")
        if buff_labels:
            lines.append("当下状态增益：" + "、".join(buff_labels[:4]))
        t_labels = traits_mod.trait_labels(self)
        if t_labels:
            lines.append("你的名号：" + "、".join(t_labels[:4]))
        v_lines = ventures_mod.summary_lines(self)
        if v_lines:
            lines.append("你的产业：" + "；".join(v_lines[:2]))
        g_lines = groups_mod.summary_lines(self)
        if g_lines:
            lines.append("所属团体：" + g_lines[0])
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
                rel_info = self.relation(self.player, n)
                v = rel_info["affinity"]
                tr = rel_info["trust"]
                tgs = [t.get("label") for t in (rel_info.get("tags") or []) if t.get("label")]
                tag_txt = (" [%s]" % "/".join(tgs[:2])) if tgs else ""
                disp = self.rel_display(self.player, n)
                sp_tag = species_mod.npc_species_tag(self, n, a)
                ab_snip = abilities_mod.npc_ability_snippet(n, a)
                ab_part = ("｜能力:%s" % ab_snip) if ab_snip else ""
                bits.append("%s（%s%s，%s，%s %+d/信赖%+d%s）"
                            % (n, sp_tag, ab_part, "醒着" if a.get("awake", True) else "睡着",
                               disp, v, tr, tag_txt))
            lines.append("同房间里：" + "、".join(bits))
        else:
            lines.append("同房间里：没有别人")
        others = [n for n in self.actors_at(ps) if n != self.player]
        link = []
        for i, a in enumerate(others):
            for b in others[i + 1:]:
                v = self._rel(a, b)
                bond = self.rel_bond(a, b)
                if abs(v) >= 8 or bond:
                    link.append((abs(v) + (20 if bond else 0), a, b, v))
        link.sort(reverse=True)
        if link:
            lines.append("他们之间：" + "、".join(
                "%s—%s %s(%+d)" % (a, b, self.rel_display(a, b), v)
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
        reg = effects_mod.region_of_place(ps)
        rst = self.region_state(reg)
        f_st = self.faction_standing(reg)
        lines.append("所在区域：%s（繁盛%d 警戒%d 异变%d 节庆%d｜派系声望%+d）"
                     % (reg, rst.get("prosperity", 0), rst.get("alert", 0),
                        rst.get("anomaly", 0), rst.get("festivity", 0), f_st))
        atm = effects_mod.region_atmosphere_hints(self, ps)
        if atm:
            lines.append("区域氛围：" + "；".join(atm[:2]))
        sit_lines = situations_mod.summary_lines(self)
        if sit_lines:
            lines.append("幻想乡近况：" + "；".join(sit_lines[:2]))
        recent = [f for f in self.d["facts"][-3:]]
        if recent:
            lines.append("最近发生：" + "；".join(f["text"] for f in recent))
        heard = []
        for f in reversed(self.d["facts"][-60:]):
            sp = [n for n in (f.get("known") or []) if n != self.player]
            if sp and f.get("kind") not in ("arrive", "walk") and f.get("rumorable") is not False:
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
