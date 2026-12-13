# -*- coding: utf-8 -*-
"""play/core/schedule.py —— 由 world.py 机械拆分（B3）。"""
from core._shared import FORTUNE_SPOTS
from core import events as events_mod
from core import routines as routines_mod
from core import effects as effects_mod
from core import situations as situations_mod
from core import ventures as ventures_mod
from core import groups as groups_mod
from core import homestead as homestead_mod
from core import species as species_mod


class ScheduleMixin(object):
    def advance(self, minutes=1):
        minutes = max(1, min(480, int(minutes)))
        end = self.minutes + minutes
        at = self.minutes
        while at < end:
            nxt = min(end, (at // 15 + 1) * 15)
            self._npc_slot(at)
            routines_mod.tick_player_commitments(self, at)
            self._release_uses(at)
            self._npc_relationship_contact(at)
            self._rel_visit(at)
            self._npc_events(at)
            situations_mod.tick_situations(self, at)
            from sidequest import model as sidequest_mod
            sidequest_mod.tick_quests(self, at)
            self._npc_world_talk(at)
            self._room_lines(at)
            if (nxt // 60) > (at // 60):
                self._hour_tick(nxt)
            at = nxt
        old_day = int(self.d["clock"].get("day", self.minutes // 1440 + 1) or 1)
        self.d["clock"]["minutes"] = end
        new_day = end // 1440 + 1
        self.d["clock"]["day"] = new_day
        if new_day > old_day:
            for ln in ventures_mod.settle_daily_ventures(self, new_day):
                self.narration.append(ln)
            for ln in groups_mod.settle_daily_groups(self, new_day):
                self.narration.append(ln)
            for ln in homestead_mod.tick_daily_homestead(self, new_day):
                self.narration.append(ln)
        return minutes

    def _plan_seg(self, name, a, minutes):
        for seg in (self.d.get("overrides", {}) or {}).get(name, []):
            if seg["start"] <= minutes < seg["end"]:
                return seg
        if a.get("plan"):
            cyc = routines_mod.scheduled_seg(self, name, a, minutes)
            if cyc:
                return cyc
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
        """NPC 自己在过日子：按地点、时段与关系长出小事，写进事实，0 调用。"""
        if at % 60:
            return
        self._purge_feuds()
        hour = (at % 1440) // 60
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
            ev = events_mod.select_event(self, place, names, hour)
            if not ev:
                continue
            who = ev.get("_who") or names[int(self.rnd.random() * len(names))]
            act = ev.get("act")
            needs_other = ("{o}" in ev["text"]) or (act and act[0] in ("aff", "feud"))
            tgt = None
            if needs_other:
                tgt = events_mod.pick_other(self, who, names, ev.get("rel") or "any")
                if not tgt:
                    continue
            text = ev["text"].format(w=who, o=tgt or "")
            a = self.actor(who) or {}
            self.add_fact(text, visible=ev["vis"], sub=a.get("sub"), kind="ambient", at=at,
                          rumorable=events_mod.is_rumorable_event(ev))
            recent = getattr(self, "_recent_events", None)
            if recent is not None:
                recent.append(ev["text"])
                if len(recent) > 60:
                    del recent[:-60]
            for k, dv in (ev.get("flags") or {}).items():
                if k in self.d["flags"]:
                    effects_mod.apply_effect(self, {"kind": "flag", "name": k, "delta": int(dv)}, source="ambient")
            # L1 日常微事件为对应区域活跃态势轻轻蓄能
            situations_mod.boost_situation(self, effects_mod.region_of_place(place), delta=3, at=at)
            if act:
                kind, val = act[0], act[1]
                if kind == "aff" and tgt:
                    self._rel_add(who, tgt, val)
                    self._mood(who, 1)
                    self._mood(tgt, 1)
                elif kind == "feud" and tgt:
                    if not self._feud(who, tgt):
                        self._start_feud(who, tgt, val, act[2] if len(act) > 2 else "一点小事")
                        self._mood(who, -1)
                        self._mood(tgt, -1)
                elif kind == "coins":
                    a["coins"] = max(0, int(a.get("coins", 0)) + val)
                elif kind not in ("aff", "feud"):
                    a[kind] = max(-100 if kind != "body" else 0,
                                  min(100, int(a.get(kind, 0)) + val))
            if a.get("place") == self.here_place() and a.get("sub") == self.here_sub():
                self.narration.append("旁边：%s" % text)
            fired += 1

    def _hour_tick(self, at):
        m = at % 1440
        hh = m // 60
        is_night = (hh >= 19 or hh < 6)
        wcode = str((self.weather(at) or {}).get("code") or "clear") if hasattr(self, "weather") else "clear"
        full_moon = species_mod.is_full_moon_night(self, at)
        for name, a in self.d["actors"].items():
            prof = species_mod.classify_species(name, a)
            asleep = species_mod.is_asleep(a, at, name=name)
            a["awake"] = not asleep
            vampire_exposed = (
                prof["key"] == "vampire"
                and name == self.player
                and (not species_mod.is_indoor(a.get("place"), a.get("sub"))
                     or species_mod.is_running_water(a.get("place"), a.get("sub")))
            )
            if asleep and not vampire_exposed:
                a["body"] = min(100, a.get("body", 60) + prof["sleep_body_regen"])
            else:
                # 轻量氛围向：按种族体力消耗；蓬莱人低体力时自愈极快
                if prof["hourai"] and int(a.get("body", 60)) < 50:
                    a["body"] = min(100, a.get("body", 60) + 4)
                else:
                    a["body"] = max(0, a.get("body", 60) - prof["body_decay"])

            # 饱食：无需进食的种族（妖精/亡灵/人偶/神明/妖怪魔法使等）不自然掉饱食，也不因低饱食掉心情
            if prof["satiety_decay"] > 0 and not asleep:
                a["satiety"] = max(0, a.get("satiety", 60) - prof["satiety_decay"])
                if a.get("satiety", 60) >= 75:
                    a["mood"] = min(100, a.get("mood", 0) + 1)
                elif a.get("satiety", 100) < 15:
                    a["mood"] = max(-100, a.get("mood", 0) - 1)
            elif int(a.get("satiety", 60)) >= 75 and not asleep:
                a["mood"] = min(100, a.get("mood", 0) + 1)

            # 酒醒：按种族醒酒速度（鬼族醒酒更快）
            if a.get("drunk", 0) > 0:
                a["drunk"] = max(0, a.get("drunk", 0) - prof["drunk_sober_rate"])

            # 吸血鬼日光与流水（含户外雨幕）影响：玩家暴露在户外/流水时不受白天作息窗口豁免
            if prof["key"] == "vampire" and (not asleep or vampire_exposed):
                haz = species_mod.vampire_hazard(self, a, name=name, at=at)
                if haz["sunlight"] == 2:
                    a["body"] = max(0, a.get("body", 60) - 4)
                    a["mood"] = max(-100, a.get("mood", 0) - 2)
                elif haz["sunlight"] == 1:
                    a["body"] = max(0, a.get("body", 60) - 1)
                if haz["running_water"] >= 2:
                    a["body"] = max(0, a.get("body", 60) - 5)
                    a["mood"] = max(-100, a.get("mood", 0) - 3)
                if haz["rain"] == 2:
                    a["body"] = max(0, a.get("body", 60) - 4)
                    a["mood"] = max(-100, a.get("mood", 0) - 2)
                elif haz["rain"] == 1:
                    a["body"] = max(0, a.get("body", 60) - 1)
                if name == self.player and (haz["sunlight"] >= 2 or haz["running_water"] >= 2 or haz["rain"] >= 2):
                    if haz["reasons"]:
                        self.narration.append(haz["reasons"][0] + "。")

            # 灵力：结合地点灵气、区域繁盛度、天气/月相、种族特性与风味 Buff 恢复
            spirit_bonus = effects_mod.region_spirit_bonus(self, a.get("place"))
            if hasattr(self, "weather"):
                spirit_bonus += int((self.weather(at) or {}).get("spirit_bonus", 0))
            if hasattr(self, "calendar") and (m >= 1140 or m < 300):
                spirit_bonus += int((self.calendar(at) or {}).get("moon_spirit_bonus", 0))
            if is_night and prof["night_spirit_bonus"] > 0:
                spirit_bonus += prof["night_spirit_bonus"]
            if prof["outdoor_spirit_bonus"] > 0 and not species_mod.is_indoor(a.get("place"), a.get("sub")):
                spirit_bonus += prof["outdoor_spirit_bonus"]
            if prof["faith_spirit"]:
                prosp = effects_mod.region_stat(self, a.get("place"), "prosperity")
                if prosp >= 50:
                    spirit_bonus += 2
                elif prosp >= 30:
                    spirit_bonus += 1
            if prof["water_affinity"] and (
                species_mod.is_water_spot(a.get("place"), a.get("sub"))
                or (wcode == "rain" and not species_mod.is_indoor(a.get("place"), a.get("sub")))
            ):
                spirit_bonus += 2
                if not asleep:
                    a["mood"] = min(100, a.get("mood", 0) + 1)
            if prof["full_moon_form"] and full_moon:
                spirit_bonus += 3
            for b in effects_mod.active_buffs(a, at):
                spirit_bonus += int((b.get("effects") or {}).get("spirit_regen", 0))
            if name == self.player and a.get("place") == a.get("home"):
                home_ups = set(self.d.get("home_upgrades") or [])
                if "fine_teaset" in home_ups:
                    spirit_bonus += 1
                    if not asleep and int(a.get("mood", 0)) < 25:
                        a["mood"] = min(25, int(a.get("mood", 0)) + 1)
                if "bookshelf" in home_ups:
                    spirit_bonus += 1
                if "sake_cellar" in home_ups and not asleep:
                    guests = [n for n in self.actors_in(awake_only=True) if n != self.player]
                    if guests:
                        a["mood"] = min(100, int(a.get("mood", 0)) + 2)
            if a.get("place") in FORTUNE_SPOTS and not asleep:
                a["spirit"] = min(100, a.get("spirit", 60) + 3 + spirit_bonus)
            elif asleep:
                a["spirit"] = min(100, a.get("spirit", 60) + 2 + min(1, spirit_bonus))
            elif spirit_bonus > 0:
                a["spirit"] = min(100, a.get("spirit", 60) + spirit_bonus)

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
            pool = events_mod.DRUNK_ROOM_LINES
            text = pool[int(self.rnd.random() * len(pool))].format(n=n)
            self.add_fact(text, visible=0.35, sub=a.get("sub"), kind="chat", at=at)
            self.narration.append("同房：%s" % text)
            return
        if v >= 25:
            pool = events_mod.ROOM_LINES["close"]
            self._rel_update(self.player, n, affinity_delta=1, ripple=False)
            kind = "chat"
        elif v >= 8:
            pool = events_mod.ROOM_LINES["friendly"]
            self._rel_update(self.player, n, affinity_delta=1, ripple=False)
            kind = "chat"
        elif v >= -14:
            pool = events_mod.ROOM_LINES["neutral"]
            kind = "nod"
        elif v >= -29:
            pool = events_mod.ROOM_LINES["cold"]
            kind = "cold"
        else:
            pool = events_mod.ROOM_LINES["hostile"]
            kind = "cold"
        text = pool[int(self.rnd.random() * len(pool))].format(n=n)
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
                        pool = events_mod.CONTACT_LINES["world_clash"]
                        txt = pool[int(self.rnd.random() * len(pool))].format(a=a, b=b, sub=sub)
                        self.add_fact(txt, visible=0.5, sub=sub, kind="clash", at=at)
                        self._mood(a, -1)
                        self._mood(b, -1)
                    continue
                p = 0.25 + max(-0.15, min(0.55, rel / 160.0))
                for f in reversed(facts[-40:]):
                    known = f.get("known") or []
                    if b in known:
                        continue
                    if f.get("kind") in ("arrive", "walk", "use") or f.get("rumorable") is False:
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
            if a == self.player or b == self.player:
                continue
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
        vpool = events_mod.VISIT_LINES
        text = vpool[int(self.rnd.random() * len(vpool))].format(a=a, b=b)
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
                            pool = events_mod.CONTACT_LINES["close"]
                            txt = pool[int(self.rnd.random() * len(pool))].format(a=a, b=b)
                            self.add_fact(txt,
                                          visible=0.4, sub=(self.actor(a) or {}).get("sub"),
                                          kind="chat", at=at)
                    elif rel >= 8 and r < 0.12:
                        self._rel_add(a, b, 1)
                    elif -29 < rel <= -8 and r < 0.10:
                        self._rel_add(a, b, -1)
                        pool = events_mod.CONTACT_LINES["clash_mild"]
                        txt = pool[int(self.rnd.random() * len(pool))].format(a=a, b=b)
                        self.add_fact(txt, visible=0.45,
                                      sub=(self.actor(a) or {}).get("sub"), kind="clash", at=at)
                    elif rel <= -30 and r < 0.10:
                        self._rel_add(a, b, -1)
                        pool = events_mod.CONTACT_LINES["clash_hard"]
                        txt = pool[int(self.rnd.random() * len(pool))].format(a=a, b=b)
                        self.add_fact(txt,
                                      visible=0.5, sub=(self.actor(a) or {}).get("sub"),
                                      kind="clash", at=at)
