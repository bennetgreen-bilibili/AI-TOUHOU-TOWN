# -*- coding: utf-8 -*-
"""play/core/travel.py —— 由 world.py 机械拆分（B3）。"""
import heapq
import math
from core._shared import PLACE_ALIAS, _clip, _dw, _fit, _pad
from core import scene as scene_mod
from core import species as species_mod
from core import abilities as abilities_mod


class TravelMixin(object):
    def travel_minutes(self, a, b):
        if a == b:
            return 0
        g = self.d["travel"]
        if a not in g or b not in g:
            return None
        dist = {a: 0}
        pq = [(0, a)]
        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, 1 << 30):
                continue
            if u == b:
                return d
            for v, w in g[u].items():
                nd = d + w
                if nd < dist.get(v, 1 << 30):
                    dist[v] = nd
                    heapq.heappush(pq, (nd, v))
        return None

    def resolve_place(self, name):
        if name in self.d["places"]:
            return name
        if name in PLACE_ALIAS:
            return PLACE_ALIAS[name]
        for k in self.d["places"]:
            if name and name in k:
                return k
        return None

    def resolve_sub(self, place, name):
        p = self.d["places"].get(place)
        if not p:
            return None
        if name in p["subs"]:
            return name
        alias = p.get("alias", {})
        if name in alias:
            return alias[name]
        for k, v in alias.items():
            if k in name:
                return v
        for k in p["subs"]:
            if name and (name in k or k in name):
                return k
        return None

    @staticmethod
    def _door_lines(links, width):
        out, line, first = [], "", True
        for i, piece in enumerate(links):
            cand = (line + "、" + piece) if line else piece
            room = width - (6 if first else 4)
            if _dw(cand) > room and line:
                out.append(("门：" if first else "    ") + line)
                first = False
                line = piece
            else:
                line = cand
        if line:
            out.append(("门：" if first else "    ") + line)
        return out

    def scene_data(self, place=None, sub=None):
        """当前（或指定）子区域的纯数据场景模型，供终端符号画与手机/Web 前端共用。"""
        return scene_mod.build_scene(self, place=place, sub=sub)

    def tilemap(self, width=92, max_h=20, mode="auto"):
        """当前子区域的响应式符号画：按主题/昼夜/门装饰，支持桌面宽屏与手机窄屏。"""
        sc = self.scene_data()
        if not sc:
            return []
        return scene_mod.render_scene(sc, width=width, max_h=max_h, mode=mode)

    def local_map(self, width=62):
        """当前地点的局部地图：每个子区域一个小方块，标出人和东西。"""
        me = self.actor(self.player) or {}
        place = me.get("place")
        cur = me.get("sub")
        pdata = self.d.get("places", {}).get(place)
        if not pdata:
            return []
        submap = pdata.get("subs") or {}
        names = list(submap)
        if not names:
            return []
        doors = pdata.get("doors") or []
        bw = max(16, min(24, max((_dw(n) for n in names), default=4) + 9))
        cols = max(1, (width + 2) // (bw + 2))
        rows = []
        for i in range(0, len(names), cols):
            chunk = names[i:i + cols]
            boxes = []
            for nm in chunk:
                inner = bw - 2
                title = ("▸" if nm == cur else "") + nm
                dims = submap.get(nm) or {}
                if dims.get("w"):
                    tag = "%d×%d" % (dims["w"], dims["h"])
                    if _dw(title) + _dw(tag) + 2 <= inner:
                        title = title + " " + tag
                lines = ["┌" + _pad(_fit(title, inner), inner) + "┐"]
                act = []
                for n in self.actors_in(sub=nm, place=place):
                    a = self.actor(n) or {}
                    if n == self.player:
                        act.append("●你")
                    else:
                        act.append(("○" if a.get("awake", True) else "◌") + n)
                act_txt = ""
                for piece in act:
                    cand = (act_txt + " " + piece).strip()
                    if _dw(cand) > inner:
                        act_txt = _clip(cand, inner)
                        break
                    act_txt = cand
                objs = ["·" + o.get("label", "?")
                        for o in self.objects_in(sub=nm, place=place)]
                obj_txt = ""
                shown = 0
                for piece in objs:
                    cand = (obj_txt + " " + piece).strip()
                    if _dw(cand) > inner:
                        rest = len(objs) - shown
                        obj_txt = _clip(obj_txt + " …+%d" % rest, inner)
                        break
                    obj_txt, shown = cand, shown + 1
                body = []
                if act_txt:
                    body.append(act_txt)
                if obj_txt:
                    body.append(obj_txt)
                if not body:
                    body.append("——")
                for txt in body[:2]:
                    lines.append("│" + _pad(_clip(txt, inner), inner) + "│")
                while len(lines) < 4:
                    lines.append("│" + " " * inner + "│")
                lines.append("└" + "─" * inner + "┘")
                boxes.append(lines)
            for r in range(5):
                rows.append(" ".join(b[r] for b in boxes))
        links = ["%s—%s" % (a, b) for a, b in doors]
        if links:
            rows.extend(self._door_lines(links, width))
        rows.append("▸当前  ●你  ○醒着  ◌睡着  ·物体")
        return rows

    def surround_info(self, width=92):
        """周围空间：同地点其它子区域（人/物数）、门、可去的地点（步行分钟）。"""
        me = self.actor(self.player) or {}
        place, cur = me.get("place"), me.get("sub")
        pdata = self.d.get("places", {}).get(place) or {}
        out = []
        subs = pdata.get("subs") or {}
        if len(subs) > 1:
            bits = []
            for nm in subs:
                if nm == cur:
                    continue
                ppl = len(self.actors_in(sub=nm, place=place))
                objs = len(self.objects_in(sub=nm, place=place))
                bits.append("%s(%d人/%d物)" % (nm, ppl, objs))
            out.append(" 同地点其它区域：" + "、".join(bits))
        doors = pdata.get("doors") or []
        near = [b for a, b in doors if a == cur] + [a for a, b in doors if b == cur]
        if near:
            out.append(" 这间连着：" + "、".join(dict.fromkeys(near)))
        ns = [(p, m) for p, m in self.neighbors(place) if m < 999][:6]
        if ns:
            prefix = " 出去可去："
            parts = []
            for idx_n, (p, m) in enumerate(ns):
                seg = "%s(%d分)" % (p, m)
                cand = prefix + "、".join(parts + [seg])
                rem = len(ns) - (idx_n + 1)
                suffix = (" 等%d处" % rem) if rem > 0 else ""
                if len(cand.encode("gbk", "ignore")) + len(suffix.encode("gbk", "ignore")) > max(20, int(width)):
                    if parts:
                        out.append(prefix + "、".join(parts) + (" 等%d处" % (len(ns) - idx_n)))
                    else:
                        out.append(_clip(cand, width))
                    break
                parts.append(seg)
            else:
                out.append(prefix + "、".join(parts))
        return [_clip(x, width) for x in out]

    def travel_floor(self, change):
        """goto 到另一处至少要花的分钟（飞行/瞬移按 1 分钟算）。"""
        if not isinstance(change, dict) or change.get("op") != "goto":
            return None
        me = self.actor(self.player) or {}
        place = self.resolve_place(change.get("place") or "")
        if not place or place == me.get("place"):
            return None
        dist = self.travel_minutes(me.get("place"), place)
        if dist is None:
            return None
        tags = me.get("tags", [])
        prof = species_mod.classify_species(self.player, me)
        ab_prof = abilities_mod.classify_ability(self.player, me)
        speed = max(0.5, float(me.get("speed") or prof["speed"] or 1.0))
        if "瞬移" in tags or prof["can_teleport"] or ab_prof["can_blink"]:
            return 1
        if "飞行" in tags or prof["can_fly"]:
            base = max(1, int(dist // (8.0 * speed)))
        else:
            base = max(1, int(math.ceil(dist * 0.25 / speed)))
        tmul = float(ab_prof.get("travel_mul", 1.0))
        if tmul < 0.99:
            base = max(1, int(round(base * tmul)))
        body = int(me.get("body", 100))
        if body < 20:
            base = max(base, max(1, int(math.ceil(dist * 0.5 / speed))))
        if body < 10:
            base = max(base, max(1, int(math.ceil(dist / speed))))
        return base

    def _drunk_misstep(self, place, sub):
        """醉得厉害时，本地点里可能拐错到另一扇门（鬼族酒量极深，阈值更高）。"""
        me = self.actor(self.player) or {}
        prof = species_mod.classify_species(self.player, me)
        if int(me.get("drunk", 0)) < prof["drunk_misstep_threshold"]:
            return sub
        cur = (self.actor(self.player) or {}).get("sub")
        cand = [x for x in self.subs(place) if x != cur and self.connected(cur, x)]
        if not cand or self.rnd.random() > 0.20:
            return sub
        pick = cand[int(self.rnd.random() * len(cand))]
        self.narration.append("你脚步有点飘，拐错了门，进了%s" % pick)
        return pick
