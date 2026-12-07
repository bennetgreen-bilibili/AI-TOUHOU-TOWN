# -*- coding: utf-8 -*-
"""play/core/schedule.py —— 由 world.py 机械拆分（B3）。"""
from core._shared import FORTUNE_SPOTS


class ScheduleMixin(object):
    def advance(self, minutes=1):
        minutes = max(1, min(480, int(minutes)))
        end = self.minutes + minutes
        at = self.minutes
        while at < end:
            nxt = min(end, (at // 15 + 1) * 15)
            self._npc_slot(at)
            self._release_uses(at)
            self._npc_relationship_contact(at)
            self._rel_visit(at)
            self._npc_events(at)
            self._npc_world_talk(at)
            self._room_lines(at)
            if at % 60 == 0 or nxt == end:
                self._hour_tick(at)
            at = nxt
        self.d["clock"]["minutes"] = end
        self.d["clock"]["day"] = end // 1440 + 1
        return minutes

    def _plan_seg(self, name, a, minutes):
        for seg in (self.d.get("overrides", {}) or {}).get(name, []):
            if seg["start"] <= minutes < seg["end"]:
                return seg
        m = minutes % 1440
        for seg in a.get("plan", []):
            s, e = seg["start"], seg["end"]
            if s <= m < e or (s > e and (m >= s or m < e)):
                return seg
        return None

    def _npc_slot(self, at):
        for name, ovs in list((self.d.get("overrides") or {}).items()):
            keep = [x for x in ovs if x["end"] > at]
            if keep:
                self.d["overrides"][name] = keep
            else:
                self.d["overrides"].pop(name, None)
        for name, a in self.d["actors"].items():
            if name == self.player:
                continue
            seg = self._plan_seg(name, a, at)
            if not seg:
                continue
            place, sub = seg["place"], seg["sub"]
            p = self.d["places"].get(place) or {}
            if sub not in p.get("subs", {}):
                sub = next(iter(p.get("subs", {})), sub)
            if a.get("place") != place or a.get("sub") != sub:
                a["place"], a["sub"] = place, sub
                sp = p.get("subs", {}).get(sub, {"w": 8, "h": 8})
                a["xy"] = [sp["w"] // 2, sp["h"] // 2]
                if a.get("place") == self.here_place() and a.get("sub") == self.here_sub():
                    self.add_fact("%s来了" % name, visible=0.4, kind="arrive")

    def _hand_over(self, o, at=None):
        """放下手里的东西；如果有人在排队，就把东西交给下一个人（0 调用）。"""
        o.pop("in_use", None)
        o.pop("use_until", None)
        ws = [w for w in (o.get("waiters") or []) if self._still_there(w, o)]
        if not ws:
            o.pop("waiters", None)
            return
        nxt = ws.pop(0)
        o["waiters"] = ws
        o["in_use"] = nxt
        o["use_until"] = (self.minutes if at is None else at) + 20
        self.add_fact("%s拿起了%s" % (nxt, o.get("label")), visible=0.3,
                      sub=o.get("sub"), kind="use", at=at)
        if nxt == self.player:
            self.narration.append("「%s」空出来了，轮到你了。" % o.get("label"))

    def _release_uses(self, at):
        for o in self.d["objects"].values():
            holder = o.get("in_use")
            if holder:
                a = self.actor(holder) or {}
                if a.get("place") != o.get("place") or a.get("sub") != o.get("sub") \
                        or at >= int(o.get("use_until") or 0):
                    self._hand_over(o, at)
            if o.get("waiters"):
                keep = [w for w in o["waiters"] if self._still_there(w, o)]
                if keep:
                    o["waiters"] = keep
                else:
                    o.pop("waiters", None)

    def _npc_events(self, at):
        """NPC 自己在过日子：按地点类型长出小事，写进事实，0 调用。"""
        if at % 60:
            return
        self._purge_feuds()
        places = [p for p in self.d["places"]
                  if any(a.get("place") == p for n, a in self.d["actors"].items()
                         if n != self.player and a.get("awake", True))]
        self.rnd.shuffle(places)
        fired = 0
        for place in places:
            if fired >= 2 or self.rnd.random() > 0.55:
                continue
            names = [n for n, a in self.d["actors"].items()
                     if a.get("place") == place and n != self.player and a.get("awake", True)]
            if not names:
                continue
            bank = self.PLACE_EVENTS.get(place) or self.EVENT_BANK[self._cat_of(place)]
            tmpl, vis, flag, act = bank[int(self.rnd.random() * len(bank))]
            who = names[int(self.rnd.random() * len(names))]
            if act and act[0] == "feud" and len(names) < 2:
                continue
            text = tmpl.format(w=who)
            a = self.actor(who) or {}
            self.add_fact(text, visible=vis, sub=a.get("sub"), kind="ambient", at=at)
            for k, dv in flag.items():
                if k in self.d["flags"]:
                    self.d["flags"][k] = max(-100, min(100, int(self.d["flags"][k]) + dv))
            if act:
                kind, val = act[0], act[1]
                if kind == "aff":
                    others = [n for n in names if n != who]
                    if others:
                        tgt = others[int(self.rnd.random() * len(others))]
                        aff = (self.actor(who) or {}).setdefault("aff", {})
                        aff[tgt] = max(-100, min(100, int(aff.get(tgt, 0)) + val))
                elif kind == "feud":
                    others = [n for n in names if n != who]
                    if others:
                        tgt = others[int(self.rnd.random() * len(others))]
                        if not self._feud(who, tgt):
                            self._start_feud(who, tgt, val, act[2] if len(act) > 2 else "一点小事")
                elif kind == "coins":
                    a["coins"] = max(0, int(a.get("coins", 0)) + val)
                else:
                    a[kind] = max(-100 if kind != "body" else 0,
                                  min(100, int(a.get(kind, 0)) + val))
            if a.get("place") == self.here_place() and a.get("sub") == self.here_sub():
                self.narration.append("旁边：%s" % text)
            fired += 1

    def _hour_tick(self, at):
        m = at % 1440
        for name, a in self.d["actors"].items():
            sl = a.get("sleep") or [1380, 360]
            s, e = sl[0], sl[1]
            asleep = (s <= m or m < e) if s > e else (s <= m < e)
            a["awake"] = not asleep
            if asleep:
                a["body"] = min(100, a.get("body", 60) + 6)
            elif m >= 360:
                a["body"] = max(0, a.get("body", 60) - 4)
            if m >= 360 and m < 1380:
                a["satiety"] = max(0, a.get("satiety", 60) - 2)
                if a.get("satiety", 100) < 15:
                    a["mood"] = max(-100, a.get("mood", 0) - 1)
                if a.get("satiety", 100) <= 0:
                    a["body"] = max(0, a.get("body", 60) - 2)
            # 酒醒：每小时降 2 点醉意
            if a.get("drunk", 0) > 0:
                a["drunk"] = max(0, a.get("drunk", 0) - 2)
            # 灵力：神社里回得快，睡着回一点，饿着回不动
            if a.get("satiety", 100) <= 0:
                pass
            elif a.get("place") in FORTUNE_SPOTS and not asleep:
                a["spirit"] = min(100, a.get("spirit", 60) + 3)
            elif asleep:
                a["spirit"] = min(100, a.get("spirit", 60) + 2)
            if m < 360 or m >= 1380:
                a["awake"] = False

    def _room_lines(self, at):
        """同房的人按关系档位跟你互动：熟人搭话、陌生人敷衍、宿敌没好脸。"""
        me = self.actor(self.player) or {}
        if not me.get("awake", True):
            return
        here = [n for n in self.actors_in(awake_only=True) if n != self.player]
        if not here:
            return
        mood = int(me.get("mood", 0))
        p = max(0.04, min(0.62, 0.18 + mood / 200.0))
        if self.rnd.random() > p:
            return
        n = here[int(self.rnd.random() * len(here))]
        v = self._rel(self.player, n)
        a = self.actor(n) or {}
        aff = a.setdefault("aff", {})
        if int(me.get("drunk", 0)) >= 60 and self.rnd.random() < 0.25:
            text = "%s跟你说了两句，你答得有点含糊，自己先笑了" % n
            aff[self.player] = max(-100, int(aff.get(self.player, 0)) - 1)
            self.add_fact(text, visible=0.35, sub=a.get("sub"), kind="chat", at=at)
            self.narration.append("同房：%s" % text)
            return
        if v >= 25:
            text = "%s在你旁边坐下，顺手把茶推过来，跟你说了几句体己话" % n
            aff[self.player] = min(100, int(aff.get(self.player, 0)) + 1)
            kind = "chat"
        elif v >= 8:
            text = "%s过来搭话，聊了几句村里最近的事" % n
            aff[self.player] = min(100, int(aff.get(self.player, 0)) + 1)
            kind = "chat"
        elif v >= -14:
            text = "%s朝你点了个头，没多说什么" % n
            kind = "nod"
        elif v >= -29:
            text = "%s哼了一声，往旁边挪了两步" % n
            kind = "cold"
        else:
            text = "%s盯着你看了一会儿，手按在腰间的家伙上" % n
            kind = "cold"
        self.add_fact(text, visible=0.35, sub=a.get("sub"), kind=kind, at=at)
        self.narration.append("同房：%s" % text)

    def _npc_world_talk(self, at):
        """NPC 在同一子区域碰面时交换消息：关系越好越肯说，冤家不说话、偶尔吵一句。"""
        groups = {}
        for name, a in self.d["actors"].items():
            if name == self.player or not a.get("awake", True):
                continue
            groups.setdefault((a.get("place"), a.get("sub")), []).append(name)
        facts = self.d.get("facts") or []
        for (place, sub), names in groups.items():
            if len(names) < 2:
                continue
            pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
            self.rnd.shuffle(pairs)
            for a, b in pairs[:3]:
                rel = self._rel(a, b)
                if self._feud(a, b) or rel <= -30:
                    if self.rnd.random() < 0.10:
                        txt = "%s和%s在%s起了口角" % (a, b, sub)
                        self.add_fact(txt, visible=0.5, sub=sub, kind="clash", at=at)
                        self._mood(a, -1)
                        self._mood(b, -1)
                    continue
                p = 0.25 + max(-0.15, min(0.55, rel / 160.0))
                for f in reversed(facts[-40:]):
                    known = f.get("known") or []
                    if b in known:
                        continue
                    if f.get("kind") in ("arrive", "walk", "use"):
                        continue
                    if self.day - f["day"] > 2:
                        continue
                    if self.rnd.random() >= p:
                        continue
                    known.append(b)
                    f["known"] = known
                    f.setdefault("via", {})[b] = a
                    f["gossip"] = f.get("gossip", 0) + 1
                    break

    def _rel_visit(self, at):
        """关系好的人会特地跑来找对方：给串门留痕，玩家在场时看得见。"""
        if self.rnd.random() > 0.12:
            return
        cands = []
        for key, v in self._pairs().items():
            if v < 25 or key in self._feuds():
                continue
            a, b = key.split("|")
            A = self.d["actors"].get(a)
            B = self.d["actors"].get(b)
            if not A or not B or not A.get("awake", True) or not B.get("awake", True):
                continue
            if A.get("place") == B.get("place") and A.get("sub") == B.get("sub"):
                continue
            if any(x["start"] <= at < x["end"] for x in (self.d.get("overrides", {}) or {}).get(a, [])):
                continue
            if any(x["start"] <= at < x["end"] for x in (self.d.get("overrides", {}) or {}).get(b, [])):
                continue
            cands.append((a, b))
        if not cands:
            return
        a, b = cands[int(self.rnd.random() * len(cands))]
        if self.rnd.random() < 0.5:
            a, b = b, a
        B = self.d["actors"][b]
        place, sub = B.get("place"), B.get("sub")
        span = self.d["places"].get(place, {}).get("subs", {}).get(sub) or {"w": 8, "h": 8}
        self.d.setdefault("overrides", {}).setdefault(a, []).append({
            "start": at, "end": at + 90, "place": place, "sub": sub,
            "act": "来找%s" % b})
        A = self.d["actors"][a]
        A["place"], A["sub"] = place, sub
        A["xy"] = [max(1, span["w"] // 2 - 2), max(1, span["h"] // 2)]
        text = "%s特地来找%s，两人说了一阵话" % (a, b)
        self.d.setdefault("visits", []).append({"t": at, "a": a, "b": b, "place": place, "sub": sub})
        self.d["visits"] = self.d["visits"][-40:]
        self._rel_add(a, b, 1)
        self.add_fact(text, visible=0.55, sub=sub, kind="visit", at=at)
        if self.place_of(self.player) == place:
            self.narration.append("串门：%s" % text)

    def _npc_relationship_contact(self, at):
        """同房间的 NPC 之间自己会搭话、拌嘴，好感跟着动——0 调用。"""
        groups = {}
        for name, a in self.d["actors"].items():
            if name == self.player or not a.get("awake", True):
                continue
            groups.setdefault((a.get("place"), a.get("sub")), []).append(name)
        for names in groups.values():
            if len(names) < 2:
                continue
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    key = "|".join(sorted([a, b]))
                    if key in self._feuds():
                        continue
                    rel = self._rel(a, b)
                    r = self.rnd.random()
                    if rel >= 25 and r < 0.30:
                        self._rel_add(a, b, 1)
                        if self.rnd.random() < 0.35:
                            self.add_fact("%s和%s凑在一起说了会儿话" % (a, b),
                                          visible=0.4, sub=(self.actor(a) or {}).get("sub"),
                                          kind="chat", at=at)
                    elif rel >= 8 and r < 0.12:
                        self._rel_add(a, b, 1)
                    elif -29 < rel <= -8 and r < 0.10:
                        self._rel_add(a, b, -1)
                        self.add_fact("%s和%s拌了两句嘴" % (a, b), visible=0.45,
                                      sub=(self.actor(a) or {}).get("sub"), kind="clash", at=at)
                    elif rel <= -30 and r < 0.10:
                        self._rel_add(a, b, -1)
                        self.add_fact("%s和%s一照面就冷着脸，谁也没理谁" % (a, b),
                                      visible=0.5, sub=(self.actor(a) or {}).get("sub"),
                                      kind="clash", at=at)
