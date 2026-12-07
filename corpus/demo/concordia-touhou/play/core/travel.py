# -*- coding: utf-8 -*-
"""play/core/travel.py —— 由 world.py 机械拆分（B3）。"""
import heapq
import math
from core._shared import PLACE_ALIAS, _clip, _dw, _fit, _pad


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

    def tilemap(self, width=92, max_h=20):
        """当前子区域的 2D 格子图：每格 2 字符宽，人和物体直接写名字，名字一定写全。"""
        me = self.actor(self.player) or {}
        loc, cur = me.get("place"), me.get("sub")
        pdata = self.d.get("places", {}).get(loc) or {}
        dims = (pdata.get("subs") or {}).get(cur) or {}
        w, h = int(dims.get("w") or 0), int(dims.get("h") or 0)
        if not w or not h:
            return []
        avail = max(8, (width - 2) // 2)
        avail_h = max(4, max_h - 3)
        k = 1
        while (w + k - 1) // k > avail or (h + k - 1) // k > avail_h:
            k += 1
        gw, gh = (w + k - 1) // k, (h + k - 1) // k
        colw = gw * 2

        def cell(ch):
            return ch if _dw(ch) == 2 else ch + " "

        def new_canvas(dots):
            return [(["· "] * gw if dots else ["  "] * gw), [False] * gw]

        row_lines = {}

        def put(canvas, xc, text):
            cells, occ = canvas
            if len(text) > gw:
                return False
            if xc + len(text) > gw:
                xc = max(0, gw - len(text))
            if any(occ[xc + i] for i in range(len(text))):
                return False
            for i, ch in enumerate(text):
                cells[xc + i] = cell(ch)
                occ[xc + i] = True
            return True

        def put_row(y, xc, text):
            lines = row_lines.setdefault(y, [new_canvas(True)])
            for cv in lines:
                if put(cv, xc, text):
                    return
            if len(text) > gw:
                rest = text
                while rest:
                    chunk, rest = rest[:gw], rest[gw:]
                    lines.append(new_canvas(False))
                    put(lines[-1], 0, chunk)
                return
            cv = new_canvas(False)
            lines.append(cv)
            put(cv, xc, text)

        names = [n for n in self.actors_in(sub=cur, place=loc) if n == self.player]
        names += [n for n in self.actors_in(sub=cur, place=loc) if n != self.player]
        for n in names:
            a = self.actor(n) or {}
            xy = a.get("xy") or [w // 2, h // 2]
            label = ("★" if n == self.player else "") + n
            put_row(int(xy[1]) // k, int(xy[0]) // k, label)
        for o in self.objects_in(sub=cur, place=loc):
            xy = o.get("xy") or [0, 0]
            put_row(int(xy[1]) // k, int(xy[0]) // k, o.get("label") or "?")

        rows = ["+" + "-" * colw + "+"]
        for y in range(gh):
            for cv in row_lines.get(y, [new_canvas(True)]):
                rows.append("|" + "".join(cv[0]) + "|")
        rows.append("+" + "-" * colw + "+")
        rows.insert(0, _clip("%s·%s %d×%d" % (loc, cur, w, h), width))
        note = "★你　其余字是人名或物名　每格 2 字符宽"
        note += ("；缩格 %d×%d" % (k, k)) if k > 1 else "；未缩格"
        note += "；写全（挤不下就换行）"
        rows.append(_clip(note, width))
        return rows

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
            out.append(" 出去可去：" + "、".join("%s(%d分)" % (p, m) for p, m in ns[:6]))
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
        if "瞬移" in tags:
            return 1
        if "飞行" in tags:
            base = max(1, dist // 8)
        else:
            base = max(1, int(math.ceil(dist * 0.25)))
        body = int(me.get("body", 100))
        if body < 20:
            base = max(base, max(1, int(math.ceil(dist * 0.5))))
        if body < 10:
            base = max(base, dist)
        return base

    def _drunk_misstep(self, place, sub):
        """醉得厉害时，本地点里可能拐错到另一扇门。"""
        me = self.actor(self.player) or {}
        if int(me.get("drunk", 0)) < 70:
            return sub
        cur = (self.actor(self.player) or {}).get("sub")
        cand = [x for x in self.subs(place) if x != cur and self.connected(cur, x)]
        if not cand or self.rnd.random() > 0.20:
            return sub
        pick = cand[int(self.rnd.random() * len(cand))]
        self.narration.append("你脚步有点飘，拐错了门，进了%s" % pick)
        return pick
