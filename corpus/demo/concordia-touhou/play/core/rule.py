# -*- coding: utf-8 -*-
"""play/core/rule.py —— 由 world.py 机械拆分（B3）。"""
from core._shared import (
    CLAMP, FOOD_KINDS, FORTUNE_SPOTS,
    consume_item_from_bag, item_cooldown_spec, item_world_cd_left,
)
from core import effects as effects_mod
from core import economy as economy_mod
from core import events as events_mod
from core import situations as situations_mod
from core import species as species_mod


class RuleMixin(object):
    def apply(self, change, from_gm=False):
        if not isinstance(change, dict):
            return "改动必须是对象"
        op = change.get("op")
        me = self.actor(self.player)
        if not me:
            return "玩家不在世界里"
        if op == "obj":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            err = self._check_target(me, o)
            if err:
                return err
            st = change.get("state") or {}
            if not isinstance(st, dict):
                return "state 必须是对象"
            o.setdefault("state", {}).update(st)
            return None
        if op == "new_obj":
            oid = change.get("id") or ("%s:%s:%s" % (me.get("place"), me.get("sub"), change.get("kind", "物件")))
            if oid in self.d["objects"]:
                return "「%s」已经存在" % oid
            self.d["objects"][oid] = {
                "id": oid, "label": change.get("label") or change.get("kind") or "物件",
                "kind": change.get("kind") or "thing",
                "place": me.get("place"), "sub": me.get("sub"),
                "xy": list(me.get("xy", [1, 1]))[:2],
                "state": dict(change.get("state") or {}),
            }
            return None
        if op == "move":
            place = self.resolve_place(change.get("place") or me.get("place"))
            if not place:
                return "没有「%s」这个地方" % change.get("place")
            if place != me.get("place"):
                return "换地点请用 goto"
            sub = self.resolve_sub(place, change.get("sub") or "")
            if not sub:
                return "%s没有「%s」这个子区域（有：%s）" % (place, change.get("sub"), "、".join(self.subs(place)))
            if not self.connected(me.get("sub"), sub):
                return "从%s到%s没有门相通" % (me.get("sub"), sub)
            sub = self._drunk_misstep(place, sub) or sub
            me["sub"] = sub
            sp = self.d["places"][place]["subs"][sub]
            me["xy"] = [max(1, sp["w"] // 2), max(1, sp["h"] // 2)]
            self.add_fact("%s走到了%s·%s" % (self.player, place, sub), visible=0.2, kind="walk")
            return None
        if op == "goto":
            place = self.resolve_place(change.get("place") or "")
            if not place:
                return "没有「%s」这个地方" % change.get("place")
            if place == me.get("place"):
                sub = self.resolve_sub(place, change.get("sub") or "") if change.get("sub") else me.get("sub")
                if sub and sub != me.get("sub"):
                    me["sub"] = sub
                    sp = self.d["places"][place]["subs"][sub]
                    me["xy"] = [max(1, sp["w"] // 2), max(1, sp["h"] // 2)]
                return None
            dist = self.travel_minutes(me.get("place"), place)
            if dist is None:
                return "从%s去不了%s" % (me.get("place"), place)
            tags0 = me.get("tags", [])
            prof0 = species_mod.classify_species(self.player, me)
            if int(me.get("body", 100)) < 10 and dist > 8 and "瞬移" not in tags0 and not prof0["can_teleport"] and not prof0["hourai"]:
                return "你累得抬不动腿，走不了这么远（先歇一会儿，或换条近路）"
            floor = self.travel_floor(change) or 1
            if int(change.get("minutes") or 0) and int(change["minutes"]) < floor:
                return "从这里到%s至少要 %d 分钟，你写的 %d 分钟太快了" % (place, floor, int(change["minutes"]))
            sub = self.resolve_sub(place, change.get("sub") or "") or next(iter(self.d["places"][place]["subs"]))
            me["place"] = place
            me["sub"] = self._drunk_misstep(place, sub)
            sp = self.d["places"][place]["subs"][me["sub"]]
            me["xy"] = [max(1, sp["w"] // 2), max(1, sp["h"] // 2)]
            self.add_fact("%s来到了%s·%s" % (self.player, place, me["sub"]), visible=0.4, kind="travel")
            # 吸血鬼踏入流水之地或无遮挡烈日/雨幕时的即时体征反应
            haz = species_mod.vampire_hazard(self, me, name=self.player, place=place, sub=me["sub"])
            if haz["running_water"] >= 2:
                me["body"] = max(0, int(me.get("body", 60)) - 5)
                me["mood"] = max(-100, int(me.get("mood", 0)) - 3)
                self.narration.append("流水气息扑面而来，吸血鬼的本能令你倍感不适，只得紧贴岸边避开水势。")
            elif haz["rain"] >= 2:
                me["body"] = max(0, int(me.get("body", 60)) - 3)
                self.narration.append("细雨如流水般打落，未带雨具令你颇为难受。")
            elif haz["sunlight"] >= 2:
                me["body"] = max(0, int(me.get("body", 60)) - 3)
                self.narration.append("白昼烈日灼人，没有阳伞遮蔽令你有些头晕乏力。")
            return None
        if op in ("body", "spirit", "mood", "drunk", "satiety", "coins"):
            res = effects_mod.apply_effect(self, {
                "kind": "stat", "stat": op,
                "actor": change.get("actor") or self.player,
                "delta": int(change.get("delta", 0)),
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else res["error"]
        if op == "aff":
            actor_key = change.get("actor") or ""
            other = change.get("target") or self.player
            if not actor_key and change.get("target") and change.get("target") != self.player:
                actor_key = change.get("target")
                other = self.player
            res = effects_mod.apply_effect(self, {
                "kind": "rel", "actor": other, "target": actor_key,
                "affinity": int(change.get("delta", 0)),
                "trust": int(change.get("trust", 0)),
            }, from_gm=from_gm, source="rule")
            if not res["ok"]:
                return "没有「%s」这个人" % (change.get("actor") or change.get("target"))
            return None
        if op == "trust":
            actor_key = change.get("actor") or change.get("target") or ""
            res = effects_mod.apply_effect(self, {
                "kind": "rel", "actor": self.player, "target": actor_key,
                "affinity": 0, "trust": int(change.get("delta", 0)),
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else ("没有「%s」这个人" % actor_key)
        if op == "rel_tag":
            actor_key = change.get("actor") or change.get("target") or ""
            res = effects_mod.apply_effect(self, {
                "kind": "rel_tag", "actor": self.player, "target": actor_key,
                "tag": change.get("tag"), "label": change.get("label"),
                "days": change.get("days"), "remove": bool(change.get("remove", False)),
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else res["error"]
        if op == "region":
            res = effects_mod.apply_effect(self, {
                "kind": "region",
                "region": change.get("region"),
                "place": change.get("place") or self.here_place(),
                "stat": change.get("stat"),
                "delta": int(change.get("delta", 0)),
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else res["error"]
        if op == "faction":
            res = effects_mod.apply_effect(self, {
                "kind": "faction",
                "faction": change.get("faction"),
                "place": change.get("place") or self.here_place(),
                "delta": int(change.get("delta", 0)),
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else res["error"]
        if op == "buff":
            res = effects_mod.apply_effect(self, {
                "kind": "buff",
                "actor": change.get("actor") or self.player,
                "id": change.get("id") or "flavor",
                "label": change.get("label") or "好心情",
                "minutes": int(change.get("minutes") or 120),
                "effects": change.get("effects") or {},
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else res["error"]
        if op == "flag":
            res = effects_mod.apply_effect(self, {
                "kind": "flag", "name": change.get("name"),
                "delta": int(change.get("delta", 0)),
            }, from_gm=from_gm, source="rule")
            return None if res["ok"] else res["error"]
        if op == "resolve_situation":
            ok, msg = situations_mod.resolve_situation(
                self, change.get("id") or change.get("title") or self.here_place(),
                method=str(change.get("method") or "help"),
            )
            if ok and msg:
                self.narration.append(msg)
            return None if ok else msg
        if op == "sleep":
            a = self.actor(change.get("actor") or self.player)
            if not a:
                return "没有「%s」这个人" % change.get("actor")
            a["awake"] = bool(change.get("awake", True))
            return None
        if op == "use":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            err = self._check_target(me, o)
            if err:
                return err
            o["in_use"] = self.player
            o["use_until"] = self.minutes + max(1, min(180, int(change.get("minutes") or 20)))
            o.pop("waiters", None)
            return None
        if op == "wait":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            err = self._check_target(me, o, ignore_hold=True)
            if err:
                return err
            mins = max(1, min(180, int(change.get("minutes") or 20)))
            holder = o.get("in_use")
            if not holder or holder == self.player:
                o["in_use"] = self.player
                o["use_until"] = self.minutes + mins
                o.pop("waiters", None)
                return None
            ws = o.setdefault("waiters", [])
            if self.player in ws:
                return "你已经在等「%s」了" % o.get("label")
            if len(ws) >= 6:
                return "等「%s」的人已经排了 %d 个" % (o.get("label"), len(ws))
            ws.append(self.player)
            return None
        if op == "free":
            o = self.obj(change.get("id") or change.get("label") or "")
            if not o:
                return "世界上没有「%s」这样东西" % (change.get("id") or change.get("label"))
            if o.get("in_use") not in (None, self.player):
                return "「%s」不在你手上" % o.get("label")
            held = [w for w in (o.get("waiters") or []) if w != self.player]
            if o.get("in_use") == self.player:
                o.pop("in_use", None)
                o.pop("use_until", None)
            o["waiters"] = held or []
            if not held:
                o.pop("waiters", None)
            elif held:
                self._hand_over(o, self.minutes)
            return None
        if op == "plan":
            who = self.actor(change.get("actor") or "")
            if not who:
                return "没有「%s」这个人" % change.get("actor")
            wname = self._actor_name(change.get("actor") or "")
            segs = change.get("segments")
            if isinstance(segs, list) and segs:
                segs = segs[:6]
                t0 = self.minutes
                ov = self.d.setdefault("overrides", {}).setdefault(wname, [])
                for seg in segs:
                    if not isinstance(seg, dict):
                        return "segments 里每一项都必须是对象"
                    place = self.resolve_place(seg.get("place") or who.get("place"))
                    if not place:
                        return "没有「%s」这个地方" % seg.get("place")
                    sub = self.resolve_sub(place, seg.get("sub") or "") or next(iter(self.d["places"][place]["subs"]))
                    mins = max(15, min(720, int(seg.get("minutes") or 60)))
                    ov.append({"start": t0, "end": t0 + mins, "place": place, "sub": sub,
                               "act": str(seg.get("act") or "被玩家说动，改了主意")[:40]})
                    t0 += mins
                self.add_fact("%s改了一整天的安排" % wname, visible=0.5, kind="plan")
                return None
            place = self.resolve_place(change.get("place") or who.get("place"))
            if not place:
                return "没有「%s」这个地方" % change.get("place")
            sub = self.resolve_sub(place, change.get("sub") or "") or next(iter(self.d["places"][place]["subs"]))
            mins = max(15, min(720, int(change.get("minutes") or 120)))
            ov = self.d.setdefault("overrides", {}).setdefault(wname, [])
            ov.append({"start": self.minutes, "end": self.minutes + mins,
                       "place": place, "sub": sub,
                       "act": str(change.get("act") or "被玩家说动，改了主意")[:40]})
            self.add_fact("%s决定去%s·%s" % (wname, place, sub), visible=0.5, kind="plan")
            return None
        if op == "clear_plan":
            wname = self._actor_name(change.get("actor") or "")
            if not self.actor(wname):
                return "没有「%s」这个人" % change.get("actor")
            (self.d.get("overrides") or {}).pop(wname, None)
            return None
        if op == "eat":
            o = self.obj(change.get("id") or change.get("label") or "")
            if o:
                if o.get("kind") not in FOOD_KINDS:
                    return "「%s」不是能吃的" % o.get("label")
                err = self._check_target(me, o)
                if err:
                    return err
                st = o.setdefault("state", {})
                left = st.get("left")
                if left is not None and int(left) <= 0:
                    return "「%s」已经吃完了" % o.get("label")
                if left is not None:
                    st["left"] = int(left) - 1
                st["eaten"] = True
                me["satiety"] = min(100, int(me.get("satiety", 60)) + 25)
                me["body"] = min(100, int(me.get("body", 60)) + 6)
                self.add_fact("%s吃了些%s" % (self.player, o.get("label")), visible=0.25, kind="eat")
                return None
            for cand in self.objects_in():
                st = cand.get("state") or {}
                if cand.get("kind") in FOOD_KINDS and int(st.get("left", 1)) > 0:
                    return self.apply({"op": "eat", "id": cand["id"]})
            return "这里没有能直接吃的东西（可以花几文钱买）"
        if op == "buy":
            item = str(change.get("item") or "吃食")[:20]
            # 若未显式指定 cost 且命中当前区域招牌商铺，走完整经济/Buff 闭环
            if change.get("cost") is None and economy_mod.find_shop_item(self, item):
                ok, msg, _ = economy_mod.buy_item(self, item, consume_now=change.get("consume"))
                return None if ok else msg
            cost = max(0, min(5000, int(change.get("cost") or 4)))
            if int(me.get("coins", 0)) < cost:
                return "你身上只有 %d 文，买不起%s（要 %d 文）" % (int(me.get("coins", 0)), item, cost)
            effects_mod.apply_effect(self, {"kind": "stat", "stat": "coins", "delta": -cost}, source="buy")
            effects_mod.apply_effect(self, {"kind": "stat", "stat": "satiety", "delta": 15}, source="buy")
            effects_mod.apply_effect(self, {"kind": "stat", "stat": "mood", "delta": 1}, source="buy")
            effects_mod.apply_effect(self, {"kind": "region", "place": self.here_place(), "stat": "prosperity", "delta": 1}, source="buy")
            self.add_fact("%s花了 %d 文买%s" % (self.player, cost, item), visible=0.2, kind="buy")
            return None
        if op == "sell":
            item = str(change.get("item") or change.get("label") or "")
            ok, msg, _ = economy_mod.sell_item(self, item)
            return None if ok else msg
        if op == "drink":
            o = self.obj(change.get("id") or change.get("label") or "")
            if o:
                if o.get("kind") not in ("sake", "sake_jar", "bottle", "wine"):
                    return "「%s」不是酒" % o.get("label")
                err = self._check_target(me, o)
                if err:
                    return err
                st = o.setdefault("state", {})
                if int(st.get("remaining", 1)) <= 0:
                    return "「%s」已经空了" % o.get("label")
                st["remaining"] = int(st.get("remaining", 1)) - 1
                name = o.get("label")
            else:
                name = "酒"
            drunk_dv, mood_b, spirit_b, sp_note = species_mod.species_drink_effects(self.player, me, base_drunk=12)
            me["drunk"] = min(100, int(me.get("drunk", 0)) + drunk_dv)
            me["satiety"] = min(100, int(me.get("satiety", 60)) + 3)
            me["mood"] = max(-100, min(100, int(me.get("mood", 0)) + 1 + mood_b))
            if spirit_b:
                me["spirit"] = min(100, int(me.get("spirit", 60)) + spirit_b)
            if sp_note:
                self.narration.append(sp_note)
            self.add_fact("%s喝了点%s" % (self.player, name), visible=0.25, kind="drink")
            return None
        if op == "spell":
            name = str(change.get("name") or "").strip()
            spells = me.get("spells") or []
            if not spells:
                return "%s的符卡里没有记录，不能凭空施术" % self.player
            hit = None
            for sp in spells:
                if name and (name == sp or name in sp or sp.endswith(name)):
                    hit = sp
                    break
            if not hit:
                return "「%s」不在你的符卡里（有：%s）" % (name, "、".join(spells))
            if int(me.get("spirit", 60)) < 12:
                return "灵力不够了（要 12 点，现在 %d 点），歇一歇或回神社" % int(me.get("spirit", 60))
            me["spirit"] = max(0, int(me.get("spirit", 60)) - 12)
            me["body"] = max(0, int(me.get("body", 60)) - 2)
            tgt = change.get("target")
            if tgt:
                a = self.actor(tgt)
                if not a:
                    return "没有「%s」这个人" % tgt
                if change.get("attack"):
                    a["body"] = max(0, int(a.get("body", 60)) - 8)
                    a["mood"] = max(-100, int(a.get("mood", 0)) - 8)
                    aff = a.setdefault("aff", {})
                    aff[self.player] = max(-100, int(aff.get(self.player, 0)) - 10)
                    self.add_fact("%s对%s用了%s，两个人打了起来" % (self.player, tgt, hit),
                                  visible=0.7, kind="fight")
                else:
                    a["mood"] = min(100, int(a.get("mood", 0)) + 2)
                    self.add_fact("%s对%s用了%s，像是打个招呼" % (self.player, tgt, hit),
                                  visible=0.4, kind="spell")
                return None
            if me.get("place") in FORTUNE_SPOTS and "神社香火" in self.d["flags"]:
                self.d["flags"]["神社香火"] = max(-100, min(100, int(self.d["flags"]["神社香火"]) + 2))
            self.add_fact("%s用了%s" % (self.player, hit), visible=0.5, kind="spell")
            return None
        if op == "give":
            label = str(change.get("label") or change.get("item") or "")[:20]
            if not label:
                return "要给的东西得有名字"
            to = self._actor_name(change.get("to") or self.player)
            target = self.actor(to)
            if not target:
                return "没有「%s」这个人" % change.get("to")
            if change.get("from"):
                gname = self._actor_name(change.get("from"))
                giver = self.actor(gname)
                if not giver:
                    return "没有「%s」这个人" % change.get("from")
                got = self.item_of(label, gname)
                if not got:
                    return "%s身上没有「%s」" % (gname, label)
                giver["items"].remove(got)
                item = got
            else:
                item = {"label": label, "kind": change.get("kind") or "misc",
                        "state": dict(change.get("state") or {})}
            target.setdefault("items", []).append(item)
            if to == self.player:
                self.add_fact("你得到「%s」" % label, visible=0.25, kind="item")
            else:
                self.add_fact("你把「%s」给了%s" % (label, to), visible=0.3, kind="item")
                # 玩家主动送礼给 NPC：按角色喜好自动提升亲密与信赖，并触发涟漪
                if not change.get("from"):
                    tags = (item.get("state") or {}).get("tags") or []
                    aff_b, trust_b, note = economy_mod.gift_reaction(to, label, item.get("kind") or "misc", tags)
                    effects_mod.apply_effect(self, {
                        "kind": "rel", "actor": self.player, "target": to,
                        "affinity": aff_b, "trust": trust_b,
                    }, source="gift")
                    if note:
                        self.narration.append(note)
            return None
        if op == "use_item":
            label = str(change.get("label") or change.get("item") or "")[:20]
            it = self.item_of(label)
            if not it:
                return "你身上没有「%s」" % label
            left_cd = item_world_cd_left(it, self.minutes)
            if left_cd > 0:
                _, _, reason = item_cooldown_spec(it)
                return "「%s」还不能再用（%s，还差 %d 分钟）" % (label, reason or "冷却中", left_cd)
            eff = change.get("effect") or {}
            if not isinstance(eff, dict):
                return "effect 必须是对象"
            for k in ("body", "spirit", "mood", "drunk", "satiety", "coins"):
                if k in eff:
                    lo, hi = CLAMP[k]
                    me[k] = max(lo, min(hi, int(me.get(k, 0)) + int(eff[k])))
            self.add_fact("你用了「%s」" % label, visible=0.15, kind="item")
            wcd, _, _ = item_cooldown_spec(it)
            if wcd > 0:
                it.setdefault("state", {})["cd_until"] = self.minutes + wcd
            if change.get("consume", True):
                consume_item_from_bag(me["items"], it)
            return None
        if op == "drop":
            label = str(change.get("label") or change.get("item") or "")[:20]
            it = self.item_of(label)
            if not it:
                return "你身上没有「%s」" % label
            me["items"].remove(it)
            oid = "%s:%s:%s" % (me.get("place"), me.get("sub"), it["label"])
            self.d["objects"][oid] = {
                "id": oid, "label": it["label"], "kind": it.get("kind") or "misc",
                "place": me.get("place"), "sub": me.get("sub"),
                "xy": list(me.get("xy", [1, 1]))[:2], "state": dict(it.get("state") or {}),
            }
            return None
        if op == "fact":
            self.add_fact(str(change.get("text") or "")[:120], visible=float(change.get("visible", 0.5)),
                          sub=me.get("sub"), kind=str(change.get("kind") or "event"))
            return None
        return "未知的改动：%s" % op

    def add_fact(self, text, visible=0.5, sub=None, kind="event", at=None, rumorable=True):
        if not text:
            return
        t = self.minutes if at is None else int(at)
        fact = {
            "t": t, "day": t // 1440 + 1, "minutes": t % 1440,
            "text": text, "visible": visible, "sub": sub if sub is not None else self.here_sub(),
            "kind": kind, "known": [self.player],
        }
        if not rumorable:
            fact["rumorable"] = False
        self.d["facts"].append(fact)
        if len(self.d["facts"]) > 400:
            self.d["facts"] = self.d["facts"][-400:]

    def rumor_on_meet(self, who, cooldown=0):
        a = self.actor(who)
        if not a:
            return ""
        if cooldown > 0:
            last_min = int(self.d.get("_last_rumor_min", -999))
            if self.minutes - last_min < cooldown:
                return ""
        for f in reversed(self.d["facts"][-80:]):
            known = f.get("known") or []
            if who in known or f.get("heard_by_player") or f.get("rumorable") is False \
                    or f.get("kind") in ("arrive", "walk", "travel", "chat", "nod", "cold"):
                continue
            ftxt = str(f.get("text") or "").strip()
            if not ftxt or "你" in ftxt or who in ftxt or (self.player and self.player in ftxt):
                continue
            if f.get("kind") == "ambient" and "rumorable" not in f and not events_mod.is_rumorable_text(ftxt):
                continue
            age = self.day - f["day"]
            if age > 3 or age < 0:
                continue
            decay = 1.0 if age == 0 else (0.5 if age == 1 else 0.2)
            p = min(0.95, float(f.get("visible", 0.3)) * decay * 0.7)
            if self.rnd.random() >= p:
                continue
            f.setdefault("known", []).append(who)
            f["heard_by_player"] = True
            self.d["_last_rumor_min"] = self.minutes
            via = (f.get("via") or {}).get(who)
            other = [n for n in (f.get("known") or []) if n != who and n != self.player]
            heard = via or (other[0] if other else "")
            body = ftxt.rstrip("。.；;")
            if heard and heard != self.player:
                return "%s随口提起，听%s说，%s。" % (who, heard, body)
            if body.startswith(("听说", "据说")):
                return "%s闲聊时提起，%s。" % (who, body)
            return "%s闲聊时提起，听说%s。" % (who, body)
        return ""

    def world_line(self):
        return "　".join("%s%d" % (k, v) for k, v in self.d["flags"].items())
