# -*- coding: utf-8 -*-
"""ERA 风格的终端界面：状态栏 + 日志 + 编号选项 + 指令行。

所有颜色只用在整行或整段，行内不插转义码，保证框线对得齐。
"""
import shutil
import sys

DIM = "\033[2m"
BOLD = "\033[1m"
CYAN = "\033[36m"
YEL = "\033[33m"
GRN = "\033[32m"
RED = "\033[31m"
MAG = "\033[35m"
OFF = "\033[0m"

JOURNAL = 7


def _enable_vt():
    if not sys.stdout.isatty():
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.GetStdHandle(-11)
        mode = ctypes.c_uint()
        if k.GetConsoleMode(h, ctypes.byref(mode)):
            k.SetConsoleMode(h, mode.value | 0x0004 | 0x0002 | 0x0001)
    except Exception:
        pass



def rel_tier(v):
    """关系档位（与 world.rel_label 同一套阈值，避免循环 import）。"""
    v = int(v or 0)
    if v >= 25:
        return "挚友"
    if v >= 8:
        return "熟人"
    if v >= -14:
        return "陌生人"
    if v >= -29:
        return "不对付"
    return "宿敌"


def dwidth(s):
    w = 0
    for ch in s:
        w += 2 if (0x1100 <= ord(ch) <= 0x115F or 0x2E80 <= ord(ch) <= 0xA4CF
                   or 0xAC00 <= ord(ch) <= 0xD7A3 or 0xF900 <= ord(ch) <= 0xFAFF
                   or 0xFE30 <= ord(ch) <= 0xFE4F or 0xFF00 <= ord(ch) <= 0xFF60
                   or 0xFFE0 <= ord(ch) <= 0xFFE6 or 0x20000 <= ord(ch) <= 0x3FFFD) else 1
    return w


def fit(s, width):
    if width <= 0:
        return ""
    out = []
    w = 0
    for ch in s:
        cw = dwidth(ch)
        if w + cw > width:
            break
        out.append(ch)
        w += cw
    return "".join(out)


def pad(s, width):
    s = fit(s, width)
    return s + " " * max(0, width - dwidth(s))


COMMANDS = ["/shop 商铺", "/biz 产业", "/group 团体", "/quest 支线", "/situation 风波",
            "/bag 道具", "/look 周围", "/map 地图", "/info 资料", "/rel 关系",
            "/cal 历法", "/hint 提示", "/save 存档", "/load 读档", "/api 模型", "/as 换人",
            "/help 帮助", "/quit 离开"]


ITEM_KIND_LABELS = {
    "tool": "器具", "food": "吃食", "drink": "饮品", "misc": "杂物",
    "book": "书卷", "weapon": "兵刃", "key": "信物", "thing": "物件",
    "paper": "符纸", "herb": "药草", "tea": "茶品", "sake": "酒水",
    "charm": "御守", "material": "素材",
}


_BG_ONLY_CHARS = set(" ·.',*~≈^:/\\|+")


def _compact_map(lines):
    """折叠符号画里连续多行纯空/纯背景纹理行，保持一屏可读且不丢任何人和物。"""
    if len(lines) <= 12:
        return lines
    out = []
    empty_run = 0
    for ln in lines:
        is_blank_grid = (
            len(ln) >= 2
            and ln[0] in ("|", "│", "║")
            and ln[-1] == ln[0]
            and all(ch in _BG_ONLY_CHARS for ch in ln[1:-1])
        )
        if is_blank_grid:
            empty_run += 1
            if empty_run <= 1:
                out.append(ln)
        else:
            empty_run = 0
            out.append(ln)
    return out


_NO_START_PUNCT = set("，。！？、；：）》】」』…,.!?;:)]}")


def wrap_text(s, width):
    """按显示宽度折行（中文算 2 格），避头点，行内尽量在空格处断开，但不拆开「标签 +数字」。"""
    width = max(4, int(width))
    out = []
    for raw in str(s).split("\n"):
        cur, cw = "", 0
        for ch in raw:
            wch = dwidth(ch)
            if cur and cw + wch > width:
                # 避头点：标点尽量留在行尾，不折到下一行开头
                if ch in _NO_START_PUNCT and cw + wch <= width + 2:
                    cur += ch
                    cw += wch
                    continue
                if " " in cur and len(cur) > width // 2:
                    cut = cur.rfind(" ")
                    tail = cur[cut + 1:] + ch
                    if tail and tail[0] in "+-0123456789" and cut > 0:
                        out.append(cur)
                        cur, cw = ch, wch
                    else:
                        out.append(cur[:cut].rstrip())
                        cur = tail
                        cw = dwidth(cur)
                else:
                    out.append(cur)
                    cur, cw = ch, wch
            else:
                cur += ch
                cw += wch
        out.append(cur)
    return out or [""]


def bar(v, span=10, lo=0, hi=100):
    v = max(lo, min(hi, int(v)))
    n = int(round((v - lo) / float(hi - lo) * span))
    return "#" * n + "-" * (span - n)


class UI(object):
    def __init__(self, plain=False):
        _enable_vt()
        self.plain = plain
        cols = shutil.get_terminal_size((100, 30)).columns
        self.W = max(64, min(96, cols - 2))
        self.inner = self.W - 2
        self.hist = []
        self.choices = []
        self.auto_n = 0
        self.auto_max = 100
        self._last_sit_sig = None

    def _c(self, text, color=""):
        if self.plain or not color:
            return text
        return color + text + OFF

    def _rule(self, ch="─", width=None, color=DIM):
        n = min(width or self.W - 2, 74)
        return "  " + self._c(ch * max(20, n), color)

    def _emit_wrapped(self, text, indent="  ", hang=0, color="", width=None):
        max_w = max(36, (width or min(self.W - 4, 74)) - dwidth(indent) - hang)
        out = []
        for i, ln in enumerate(wrap_text(text, max_w)):
            pad_in = indent + (" " * hang if i else "")
            out.append(pad_in + self._c(ln, color))
        return out

    # ------------------------------------------------------------ 框线
    def _top(self):
        line = "╔" + "═" * self.inner + "╗"
        return line if self.plain else CYAN + line + OFF

    def _mid(self):
        line = "╠" + "═" * self.inner + "╣"
        return line if self.plain else CYAN + line + OFF

    def _bot(self):
        line = "╚" + "═" * self.inner + "╝"
        return line if self.plain else CYAN + line + OFF

    def _line(self, text, color=""):
        body = pad(fit(text, self.inner), self.inner)
        if self.plain:
            return "║" + body + "║"
        if color:
            body = color + body + OFF
        return CYAN + "║" + OFF + body + CYAN + "║" + OFF

    def _center(self, text, width=None):
        w = self.inner if width is None else int(width)
        t = fit(text, w)
        rem = max(0, w - dwidth(t))
        left = rem // 2
        return " " * left + t + " " * (rem - left)

    def _title_top(self, border=RED):
        line = "╔" + "═" * self.inner + "╗"
        return line if self.plain else border + line + OFF

    def _title_bot(self, border=RED):
        line = "╚" + "═" * self.inner + "╝"
        return line if self.plain else border + line + OFF

    def _title_line(self, text="", color="", border=RED):
        body = pad(fit(text, self.inner), self.inner)
        if self.plain:
            return "║" + body + "║"
        if color:
            body = color + body + OFF
        return border + "║" + OFF + body + border + "║" + OFF

    # ------------------------------------------------------------ 选项

    # ------------------------------------------------------------ 资料页 / 关系表
    def show_info(self, w, name=""):
        """角色资料：身份、能力、人设、别名、住处、初登场、符卡、对玩家的关系。"""
        asked = name
        name = w._actor_name(name or w.player)
        if name not in (w.d.get("actors") or {}):
            print("  没有叫「%s」的人。" % (asked or name))
            return
        a = w.d["actors"][name]
        ident = a.get("identity") or "/".join(a.get("tags") or []) or "居民"
        aff = (w.actor(w.player).get("aff") or {}).get(name, 0)
        print("")
        print("  " + "─" * 54)
        print("  %s" % name)
        print("  %s｜%s" % (ident, a.get("desc") or "（角色卡上没写人设）"))
        if a.get("ability"):
            from core import abilities as _ab_mod
            print("  能力：%s" % _ab_mod.ability_summary(name, a))
        if a.get("aliases"):
            print("  别名：%s" % "、".join(a["aliases"]))
        if a.get("residence_text"):
            print("  住处：%s" % a["residence_text"])
        if a.get("debut"):
            print("  初登场：%s" % a["debut"])
        if name != w.player:
            print("  状态：%s　在：%s·%s" % (
                "醒着" if a.get("awake", True) else "睡着", a.get("place"), a.get("sub")))
        sp = a.get("spells") or []
        print("  符卡：")
        if sp:
            from core import abilities as _ab_mod
            loadout = _ab_mod.build_spell_loadout(name, a)
            by_nm = {c["name"]: c for c in loadout}
            for x in sp:
                c = by_nm.get(x)
                if c:
                    print("    · %s  [%s｜耗灵%d：%s]" % (x, c["label"], c["cost"], c["brief"]))
                else:
                    print("    · %s" % x)
        else:
            print("    （暂无记录——只收录了能确认的符卡，不编造）")
        if name != w.player:
            rel_info = w.relation(w.player, name) if hasattr(w, "relation") else {"affinity": aff, "trust": 0, "bond": "", "bond_note": "", "tags": []}
            v = rel_info["affinity"]
            disp = w.rel_display(w.player, name) if hasattr(w, "rel_display") else rel_tier(v)
            note = rel_info.get("bond_note") or ""
            tgs = [t.get("label") for t in (rel_info.get("tags") or []) if t.get("label")]
            extra = []
            if note:
                extra.append(note)
            if tgs:
                extra.append("标签：" + "、".join(tgs[:3]))
            suffix = ("　" + "｜".join(extra)) if extra else ""
            print("  对你：%s（%+d）%s" % (disp, v, suffix))
        if hasattr(w, "bonds_of"):
            my_bonds = w.bonds_of(name)
            if my_bonds:
                b_txt = "、".join("%s（%s）" % (o, b) for o, b, _ in my_bonds[:6])
                if len(my_bonds) > 6:
                    b_txt += " 等 %d 人" % len(my_bonds)
                print("  人际：%s" % b_txt)
        f = w._feud(w.player, name)
        if f:
            left = max(0, int(f.get("until", 0)) - w.minutes)
            print("  不睦：%s（还要 %d 小时）" % (f.get("reason") or "说不上来", left // 60))
        print("  " + "─" * 54)

    def show_bag(self, w):
        """身上的东西：名称、种类、还剩多少。"""
        items = w.items_of()
        print("  身上（%d 件）" % len(items))
        if not items:
            print("    空着手。")
            return
        for it in items:
            st = it.get("state") or {}
            kind_cn = ITEM_KIND_LABELS.get(it.get("kind") or "", it.get("kind") or "杂物")
            try:
                from core._shared import item_usage_tag as _utag, item_world_cd_left as _cdleft
                ut = _utag(it)
                cdl = _cdleft(it, w.minutes)
            except Exception:
                ut, cdl = "", 0
            extra_bits = []
            if st.get("left") is not None and "余" not in ut:
                extra_bits.append("还剩 %s" % st["left"])
            else:
                if isinstance(st.get("buff"), dict) and st["buff"].get("label"):
                    extra_bits.append("增益：%s" % st["buff"]["label"])
                if st.get("origin_region"):
                    extra_bits.append("产自：%s" % st["origin_region"])
                _hide = {"tags", "buff", "base_price", "origin_region", "satiety", "mood", "body", "spirit", "drunk", "cd_until", "left"}
                pub_kv = [(k, v) for k, v in st.items() if k not in _hide and not isinstance(v, (dict, list))]
                if pub_kv:
                    extra_bits.append("、".join("%s=%s" % (k, v) for k, v in pub_kv[:3]))
            if cdl > 0:
                extra_bits.append("冷却剩 %d 分" % cdl)
            extra = ("　" + "｜".join(extra_bits)) if extra_bits else ""
            tag = ("%s·%s" % (kind_cn, ut)) if ut else kind_cn
            print("    · %s（%s）%s" % (it.get("label"), tag, extra))

    def show_relations(self, w):
        """关系表：按档位分组（同时标注姐妹/主仆等关系标识）+ 全乡不睦 + 统计。"""
        actors = w.d.get("actors") or {}
        groups = {"挚友": [], "熟人": [], "不对付": [], "宿敌": []}
        bonded_neutral = []
        for n in actors:
            if n == w.player:
                continue
            v = w._rel(w.player, n) if hasattr(w, "_rel") else ((w.actor(w.player) or {}).get("aff") or {}).get(n, 0)
            bond = w.rel_bond(w.player, n) if hasattr(w, "rel_bond") else ""
            matched = False
            for label, lo, hi in (("挚友", 25, 999), ("熟人", 8, 24),
                                  ("不对付", -29, -14), ("宿敌", -100, -30)):
                if lo <= v <= hi:
                    groups[label].append((n, v, bond))
                    matched = True
                    break
            if not matched and bond:
                bonded_neutral.append((n, v, bond))
        print("")
        print("  " + "─" * 54)
        print("  关系表　　你：%s　　全乡 %d 人" % (w.player, len(actors)))
        def _fmt_row(n, v, bond):
            a = actors.get(n) or {}
            tags = []
            if bond:
                tags.append(bond)
            if hasattr(w, "rel_tags"):
                for t in w.rel_tags(w.player, n):
                    lb = t.get("label")
                    if lb and lb not in tags:
                        tags.append(lb)
            tag_s = (" [%s]" % "·".join(tags[:2])) if tags else ""
            return "   %s%s（%+d）　在 %s·%s" % (n, tag_s, v, a.get("place"), a.get("sub"))

        for label in ("挚友", "熟人", "不对付", "宿敌"):
            rows = sorted(groups[label], key=lambda x: (-1 if x[2] else 0, -x[1]))
            if not rows:
                continue
            print("  ── %s ──" % label)
            for n, v, bond in rows[:12]:
                print(_fmt_row(n, v, bond))
            if len(rows) > 12:
                print("   …另有 %d 人同档" % (len(rows) - 12))
        if bonded_neutral:
            print("  ── 身份关系（平淡） ──")
            for n, v, bond in sorted(bonded_neutral, key=lambda x: -x[1])[:12]:
                print(_fmt_row(n, v, bond))
        feuds = w._feuds()
        if feuds:
            print("  ── 不睦（全乡） ──")
            for key, f in list(feuds.items())[:10]:
                parts = key.split("|") + ["?", "?"]
                left = max(0, int(f.get("until", 0)) - w.minutes)
                print("   %s ↔ %s　%s（还要 %d 小时）" % (
                    parts[0], parts[1], f.get("reason") or "说不上来", left // 60))
        total = sum(len(v) for v in groups.values()) + len(bonded_neutral)
        print("  ── 统计：%s ──" % "　".join("%s %d" % (k, len(v)) for k, v in groups.items()))
        print("  其余 %d 人是点头之交" % max(0, len(actors) - 1 - total))
        print("  " + "─" * 54)

    def make_choices(self, w):
        """0 调用生成可选动作：先招呼人，再动手边的东西，最后才走。"""
        me = w.actor(w.player) or {}
        objs, door_c, nb_c, ppl = [], [], [], []

        for o in w.objects_in():
            if o.get("in_use") and o.get("in_use") != w.player:
                continue
            kind = o.get("kind")
            label = o.get("label")
            hit = {
                "kettle": ("照着茶壶来一杯", "把茶壶提过来，倒一杯茶"),
                "cup": ("看看茶杯", "看看茶杯"),
                "broom": ("拿扫帚扫一扫", "拿扫帚扫扫"),
                "money_box": (
                    ("清点赛钱箱", "查看赛钱箱里的香火钱")
                    if (w.player == "博丽灵梦" and me.get("place") == "博丽神社")
                    else ("投一枚香火钱", "往赛钱箱里投一枚硬币")
                ),
                "stove": ("看看灶", "看看灶"),
                "sake_jar": ("舀一杯酒", "从酒坛里舀一杯酒"),
                "shelf": ("翻翻书架", "翻翻书架"),
                "water_jar": ("从水缸舀水", "从水缸里舀一瓢水"),
                "tea_set": ("泡壶茶", "在茶具边泡一壶茶"),
                "bed": ("躺一会儿", "在诊台上躺一会儿"),
            }.get(kind)
            if hit:
                objs.append(hit)
            elif len(objs) < 4:
                objs.append(("打量" + label, "看看" + label))

        doors = w.d["places"].get(me.get("place"), {}).get("doors") or []
        cur = me.get("sub")
        for sub in w.subs():
            if sub == cur:
                continue
            if any((a == cur and b == sub) or (b == cur and a == sub) for a, b in doors):
                door_c.append(("走到" + sub, "走到" + sub))

        for place, minutes in w.neighbors()[:3]:
            nb_c.append(("去%s(%d分)" % (place, minutes), "去%s" % place))

        here = [n for n in w.actors_in(awake_only=True) if n != w.player]
        try:
            import world as _W
            here.sort(key=lambda n: w._rel(w.player, n), reverse=True)
            label_of = _W.rel_label
        except Exception:
            label_of = None
        for n in here:
            tag = ""
            if hasattr(w, "rel_display"):
                lb = w.rel_display(w.player, n)
                if lb and lb != "陌生人":
                    tag = "（%s）" % lb
            elif label_of:
                lb = label_of(w._rel(w.player, n))
                if lb != "陌生人":
                    tag = "（%s）" % lb
            ppl.append(("和%s%s说话" % (n, tag) if tag else "和%s说话" % n, "跟%s搭话" % n))

        special = []
        try:
            from core import routines as _R
            m = w.minutes % 1440
            for seg in _R.day_commitments(w, w.player, w.minutes):
                key = seg["key"]
                if key in (w.d.get("routine_log") or {}):
                    continue
                if seg["place"] != me.get("place") and (
                        (seg["start"] <= m < seg["end"]) or (0 < seg["start"] - m <= 180)):
                    special.append(("赶约：去%s" % seg["place"], "去%s" % seg["place"]))
                    break
        except Exception:
            pass
        try:
            from core import situations as _SIT
            from core import effects as _EFF
            here_p = me.get("place")
            here_reg = _EFF.region_of_place(here_p)
            for s in _SIT.active_situations(w):
                if s.get("place") == here_p or s.get("region") == here_reg:
                    special.append(("风波：%s" % s["title"], "/situation"))
                    break
        except Exception:
            pass
        try:
            from sidequest import model as _SQ
            local_qs = _SQ.at_place(w)
            if local_qs:
                r0 = _SQ.resolve(local_qs[0], w)
                special.append(("支线：%s" % r0["title"], "/quest %s" % r0["id"]))
        except Exception:
            pass

        ordered = special[:2] + ppl[:2] + objs[:3] + door_c[:1] + nb_c[:2]
        seen, uniq = set(), []
        for label, act in ordered:
            if label in seen:
                continue
            seen.add(label)
            uniq.append((label, act))
        look = ("看看周围", "看看周围")
        if len(uniq) > 5:
            uniq = uniq[:5]
        uniq.append(look)
        self.choices = uniq[:6]
        return self.choices

    # ------------------------------------------------------------ 画面
    def _push(self, L, text, color="", hang=0):
        """折行后逐行加进 L；续行按 hang 缩进。"""
        width = self.inner - hang
        pieces = wrap_text(text, width)
        for i, ln in enumerate(pieces):
            if i:
                ln = " " * hang + ln
            L.append(self._line(ln, color))

    def frame(self, w, gm=None, footer=""):
        me = w.actor(w.player) or {}
        L = [self._top()]
        head = " 幻想乡日常  │ %s │ %s·%s" % (w.clock_text(), me.get("place"), me.get("sub"))
        auto = "AUTO %d/%d " % (self.auto_n, self.auto_max)
        if dwidth(head) + dwidth(auto) + 1 <= self.inner:
            gap = self.inner - dwidth(head) - dwidth(auto)
            L.append(self._line(head + " " * gap + auto))
        else:
            self._push(L, head)
            L.append(self._line(pad(auto, self.inner), DIM))
        L.append(self._mid())

        body = int(me.get("body", 0) or 0)
        spirit = int(me.get("spirit", 60) or 0)
        stats = " %s  体力 %s %3d  灵力 %s %3d  心情 %+d" % (
            w.player, bar(body), body, bar(spirit), spirit, me.get("mood", 0))
        stats2 = " 醉 %d  饱食 %d  文 %d" % (me.get("drunk", 0), me.get("satiety", 0),
                                             me.get("coins", 0))
        col = GRN if body >= 60 else (YEL if body >= 30 else RED)
        self._push(L, stats, col)
        self._push(L, stats2, col)

        ident = me.get("identity") or ""
        ab = me.get("ability") or ""
        if ident or ab:
            self._push(L, (" 身份：" + ident) + ("　能力：" + ab if ab else ""), DIM)
        sp = me.get("spells") or []
        if sp:
            self._push(L, " 符卡：" + "　".join(sp[:2]) + ("　…" if len(sp) > 2 else ""), DIM)
        bag = [it.get("label") for it in (w.items_of() or [])]
        self._push(L, " 身上：" + ("、".join(bag) if bag else "空着手"), DIM)

        here = [n for n in w.actors_in(awake_only=False) if n != w.player]
        if here:
            bits = []
            for n in here[:3]:
                a = w.actor(n) or {}
                if hasattr(w, "rel_display"):
                    lb = w.rel_display(w.player, n)
                else:
                    try:
                        import world as _W
                        lb = _W.rel_label(w._rel(w.player, n))
                    except Exception:
                        lb = "好感"
                bits.append("%s(%s %s%+d)" % (n, "醒着" if a.get("awake", True) else "睡着",
                                              lb, w._rel(w.player, n)))
            if len(here) > 3:
                bits.append("等 %d 人" % len(here))
            self._push(L, " 同房：" + " ".join(bits), hang=6)
        else:
            self._push(L, " 同房：没有人")

        objs = [w.object_view(o) for o in w.objects_in()]
        self._push(L, " 附近：" + (", ".join(objs[:6]) if objs else "什么也没有"), hang=6)

        try:
            from core import routines as _R
            chints = _R.player_commitment_hints(w)
            if chints:
                self._push(L, " 约定：" + "；".join(chints[:2]), YEL, hang=6)
        except Exception:
            pass
        try:
            from sidequest import model as _SQ
            local_qs = _SQ.at_place(w)
            if local_qs:
                qnames = "、".join(_SQ.resolve(t, w)["title"] for t in local_qs[:2])
                self._push(L, " 支线：%s（/battle 开打）" % qnames, MAG, hang=6)
        except Exception:
            pass

        # ---- 2D 符号画场景 + 周围空间 ----
        try:
            mp = _compact_map(w.tilemap(self.inner, max_h=20))
        except Exception:
            mp = []
        if mp:
            L.append(self._mid())
            last_i = len(mp) - 1
            for i, ln in enumerate(mp):
                if i == 0:
                    L.append(self._line(ln, BOLD))
                elif i == last_i:
                    L.append(self._line(ln, DIM))
                elif ln.startswith(("┌", "└", "╔", "╚")):
                    L.append(self._line(ln, CYAN))
                else:
                    L.append(self._line(ln))
        try:
            sur = w.surround_info(self.inner)
        except Exception:
            sur = []
        for ln in sur:
            self._push(L, ln, hang=1)

        L.append(self._mid())
        L.append(self._line(" 日志（最近 %d 条）" % JOURNAL, DIM))
        recent = self.hist[-JOURNAL:]
        for clock, text in recent:
            self._push(L, " " + clock + " " + text, hang=7)
        for _ in range(JOURNAL - len(recent)):
            L.append(self._line(""))
        L.append(self._mid())
        if self.choices:
            labels = ["%d %s" % (i + 1, c[0]) for i, c in enumerate(self.choices)]
            if self.inner < 56:
                for lab in labels:
                    self._push(L, " " + lab, hang=4)
            else:
                half = (len(labels) + 1) // 2
                for r in range(half):
                    right = labels[r + half] if r + half < len(labels) else ""
                    self._push(L, " " + pad(labels[r], self.inner // 2 - 2) + right)
        else:
            L.append(self._line(" （没有可选项，直接说话）"))
        L.append(self._mid())
        if footer:
            self._push(L, " " + footer, DIM, hang=1)
        for ln in wrap_text("  ".join(COMMANDS), self.inner - 2):
            self._push(L, " " + ln, DIM, hang=1)
        L.append(self._bot())
        self.draw(L)

    # ------------------------------------------------------------ 流式界面（默认）
    def show_scene(self, w, same_place=False):
        """进入新地点/开局/读档/查看周围时，输出精简的场景概要（不刷全屏大框）。"""
        me = w.actor(w.player) or {}
        place, sub = me.get("place") or "?", me.get("sub") or "?"
        out = ["", self._rule("═" if not same_place else "─", color=CYAN)]
        head = "%s·%s" % (place, sub)
        env_bits = [w.clock_text()]
        try:
            wth = w.weather() if hasattr(w, "weather") else {}
            cal = w.calendar() if hasattr(w, "calendar") else {}
            if wth.get("label"):
                env_bits.append(wth["label"])
            if cal.get("moon"):
                env_bits.append(cal["moon"])
        except Exception:
            pass
        out.append("  " + self._c(head, BOLD + CYAN) + "  " + self._c("│  " + " · ".join(env_bits), DIM))

        here = [n for n in w.actors_in(awake_only=False) if n != w.player]
        if here:
            bits = []
            for n in here[:6]:
                a = w.actor(n) or {}
                v = w._rel(w.player, n)
                lb = w.rel_display(w.player, n) if hasattr(w, "rel_display") else rel_tier(v)
                st = "" if a.get("awake", True) else "·睡着"
                bits.append("%s(%s%+d%s)" % (n, lb, v, st))
            if len(here) > 6:
                bits.append("等 %d 人" % len(here))
            out.extend(self._emit_wrapped("同房：" + "、".join(bits), hang=6))
        else:
            out.append("  " + self._c("同房：四下无人", DIM))

        objs = [w.object_view(o) for o in w.objects_in()]
        if objs:
            out.extend(self._emit_wrapped("附近：" + "、".join(objs[:6]), hang=6, color=DIM))

        # 连通与外出（同地点换子房间时不再重复外出/约定/支线）
        doors = (w.d.get("places") or {}).get(place, {}).get("doors") or []
        linked = []
        for s in w.subs():
            if s != sub and any((a == sub and b == s) or (b == sub and a == s) for a, b in doors):
                linked.append(s)
        nav_parts = []
        if linked:
            nav_parts.append("连通：" + "、".join(linked))
        if not same_place:
            nbs = ["%s(%d分)" % (p, m) for p, m in w.neighbors()[:4]]
            if nbs:
                nav_parts.append("外出：" + "、".join(nbs))
        if nav_parts:
            out.extend(self._emit_wrapped("  │  ".join(nav_parts), hang=6, color=DIM))

        if not same_place:
            try:
                from core import routines as _R
                chints = _R.player_commitment_hints(w)
                if chints:
                    out.extend(self._emit_wrapped("约定：" + "；".join(chints[:2]), hang=6, color=YEL))
            except Exception:
                pass
            try:
                from sidequest import model as _SQ
                local_qs = _SQ.at_place(w)
                if local_qs:
                    qnames = "、".join(_SQ.resolve(t, w)["title"] for t in local_qs[:2])
                    out.extend(self._emit_wrapped("支线：%s（/battle 开打 · /peace 和解）" % qnames, hang=6, color=MAG))
            except Exception:
                pass
            try:
                from core import situations as _SIT
                sits = _SIT.summary_lines(w)
                if sits:
                    out.extend(self._emit_wrapped("风波：%s（/situation 查看）" % "；".join(sits[:2]), hang=6, color=YEL))
                    self._last_sit_sig = tuple(sits[:2])
                else:
                    self._last_sit_sig = ()
            except Exception:
                pass

        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()

    def show_map(self, w):
        """按需输出 2D 符号画场景与周边连通信息（/map）。"""
        out = [""]
        try:
            mp = _compact_map(w.tilemap(self.inner, max_h=20))
        except Exception:
            mp = []
        if mp:
            last_i = len(mp) - 1
            for i, ln in enumerate(mp):
                if i == 0:
                    out.append("  " + self._c(ln, BOLD))
                elif i == last_i:
                    out.append("  " + self._c(ln, DIM))
                elif ln.startswith(("┌", "└", "╔", "╚")):
                    out.append("  " + self._c(ln, CYAN))
                else:
                    out.append("  " + ln)
        try:
            sur = w.surround_info(self.inner)
        except Exception:
            sur = []
        for ln in sur:
            out.extend(self._emit_wrapped(ln.strip(), hang=2, color=DIM))
        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()

    def show_turn(self, clock, mins, narration="", ambient=None, rumor="",
                  diffs=None, rejects=None, elapsed=None):
        """流式输出单回合剧情：时间分割线 + 环境事件 + 剧情正文 + 传闻 + 数值变化。"""
        story_w = max(50, min(self.W - 4, 74))
        tag = " %s（+%d分" % (clock, int(mins or 0))
        if elapsed is not None and elapsed >= 0.3:
            tag += " · %.1fs" % elapsed
        tag += "）"
        bar_len = max(6, story_w - dwidth(tag) - 2)
        out = ["", "  " + self._c("──" + tag + "─" * bar_len, DIM)]

        for line in (ambient or []):
            if str(line).strip():
                out.extend(self._emit_wrapped("· " + str(line).strip(), hang=2, color=CYAN, width=story_w))

        paras = [p.strip() for p in (narration or "").split("\n") if p.strip()]
        if paras:
            if ambient:
                out.append("")
            for idx, para in enumerate(paras):
                if idx > 0:
                    out.append("")
                out.extend(self._emit_wrapped(para, indent="  ", hang=0, width=story_w))

        if rumor and str(rumor).strip():
            out.append("")
            out.extend(self._emit_wrapped("[传闻] " + str(rumor).strip(), hang=7, color=DIM + CYAN, width=story_w))

        if diffs:
            out.append("")
            out.extend(self._emit_wrapped("▸ " + "  │  ".join(diffs), hang=2, color=YEL, width=story_w))

        if rejects:
            out.extend(self._emit_wrapped("（未落地：" + "；".join(rejects[:3]) + "）",
                                          hang=2, color=DIM + YEL, width=story_w))

        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()

    def show_prompt(self, w):
        """精简底栏：1 行状态 + 2~3 行快捷选项 + 1 行常用指令。"""
        me = w.actor(w.player) or {}
        body = int(me.get("body", 0) or 0)
        spirit = int(me.get("spirit", 60) or 0)
        drunk = int(me.get("drunk", 0) or 0)
        bcol = GRN if body >= 60 else (YEL if body >= 30 else RED)

        bits = [
            self._c(w.player, BOLD),
            self._c("体力 %d" % body, bcol),
            "灵力 %d" % spirit,
            "心情 %+d" % int(me.get("mood", 0) or 0),
        ]
        satiety = int(me.get("satiety", 0) or 0)
        if drunk > 0:
            bits.append(self._c("醉 %d" % drunk, YEL))
        if satiety < 50:
            bits.append(self._c("饱食 %d" % satiety, YEL if satiety < 30 else ""))
        bits.append("文 %d" % int(me.get("coins", 0) or 0))
        hh, mm = w.fmt()[1], w.fmt()[2]
        loc = self._c("│  %s·%s %02d:%02d" % (me.get("place"), me.get("sub"), hh, mm), DIM)

        out = ["", self._rule("─", color=DIM), "  " + "  ".join(bits) + "  " + loc]

        try:
            from core import situations as _SIT
            sits = _SIT.summary_lines(w)
            sig = tuple(sits[:2]) if sits else ()
            if sig and sig != self._last_sit_sig:
                out.extend(self._emit_wrapped("风波变化：" + "；".join(sig) + "（/situation 介入）",
                                              hang=6, color=YEL))
            self._last_sit_sig = sig
        except Exception:
            pass

        if self.choices:
            labels = ["%d %s" % (i + 1, c[0]) for i, c in enumerate(self.choices)]
            col_w = min(self.W - 4, 74)
            if col_w < 54:
                for lab in labels:
                    out.append("  " + lab)
            else:
                half = (len(labels) + 1) // 2
                cell = max(24, col_w // 2 - 1)
                left_max = max(12, cell - 2)
                for r in range(half):
                    lraw = labels[r]
                    if dwidth(lraw) > left_max:
                        lraw = fit(lraw, max(4, left_max - 2)) + "…"
                    left = pad(lraw, left_max) + "  "
                    right = labels[r + half] if r + half < len(labels) else ""
                    out.append("  " + left + right)
        else:
            out.append("  " + self._c("（直接打字说话或做事）", DIM))

        out.append("  " + self._c("/shop 商铺  /biz 产业  /quest 支线  /bag 道具  /map 地图  /load 读档  /help 更多", DIM))
        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()

    def show_history(self, limit=15):
        """回看最近若干条剧情记录（/log）。"""
        recent = self.hist[-limit:]
        if not recent:
            print("  还没有剧情记录。")
            return
        out = ["", self._rule("─", color=DIM), "  " + self._c("最近剧情（共 %d 条）" % len(recent), BOLD)]
        for clock, text in recent:
            head = (clock + " ") if clock else "      "
            out.extend(self._emit_wrapped(head + text, hang=6))
        out.append(self._rule("─", color=DIM))
        sys.stdout.write("\n".join(out) + "\n")
        sys.stdout.flush()

    def draw(self, lines):
        if not self.plain:
            sys.stdout.write("\033[2J\033[H")
        sys.stdout.write("\n".join(lines) + "\n")
        sys.stdout.flush()

    # ------------------------------------------------------------ 交互
    def push(self, clock, text):
        for ln in (text or "").split("\n"):
            if ln.strip():
                self.hist.append((clock, ln.strip()))
        self.hist = self.hist[-60:]

    def ask(self):
        try:
            prompt = "> " if self.plain else (BOLD + "> " + OFF)
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            return "/quit"

    def ask_raw(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            return ""

    def pick_actor(self, w, default="博丽灵梦"):
        """开局选人：正典里露过脸的人排前面，分页，支持 /关键词 搜索，回车默认选角。"""
        actors = w.d["actors"]
        core = []
        meta = w.d.get("meta") or {}
        for row in meta.get("relation_pairs") or []:
            for n in (row[0], row[1]):
                if n in actors and n not in core:
                    core.append(n)
        rest = [n for n in sorted(actors) if n not in core]
        all_order = core + rest
        per = 8
        page = 0
        query = ""
        while True:
            if query:
                q_low = query.lower()
                order = []
                for n in all_order:
                    a = actors.get(n) or {}
                    hay = " ".join([
                        n,
                        str(a.get("identity") or ""),
                        str(a.get("desc") or ""),
                        " ".join(a.get("aliases") or ()),
                    ]).lower()
                    if q_low in hay:
                        order.append(n)
            else:
                order = all_order
            total = max(1, (len(order) + per - 1) // per)
            page = max(0, min(page, total - 1))
            print("")
            q_tag = (" · 筛选「%s」" % query) if query else ""
            print("  选择你要扮演的角色（共 %d 人%s，第 %d/%d 页）"
                  % (len(order), q_tag, page + 1, total))
            print("  输入编号或名字；n/p 翻页，/关键词 搜索，回车默认 %s" % default)
            print("  " + "-" * 56)
            if not order:
                print("  （没有匹配的角色，输入 / 清除筛选）")
            for i, n in enumerate(order[page * per:(page + 1) * per]):
                a = actors.get(n) or {}
                ident = a.get("identity") or "/".join(a.get("tags") or [])
                desc = a.get("desc") or ""
                head = "  %2d) %s%s" % (page * per + i + 1, n, ("  · " + ident) if ident else "")
                print(head if dwidth(head) <= self.W else fit(head, self.W))
                if desc:
                    for line in wrap_text(desc, self.W - 6):
                        print("      " + line)
            print("  " + "-" * 56)
            try:
                raw = input(" 选人 [编号/名字 / n / p / /搜索 / 回车=%s]: " % default).strip()
            except (EOFError, KeyboardInterrupt):
                return default
            if not raw:
                return default
            low = raw.lower()
            if raw.startswith("/"):
                kw = raw[1:].strip()
                query = "" if kw.lower() in ("", "all", "clear", "全部") else kw
                page = 0
                continue
            if low in ("n", "next"):
                page = (page + 1) % total
                continue
            if low in ("p", "prev"):
                page = (page - 1) % total
                continue
            if low in ("q", "quit"):
                return default
            if raw.isdigit():
                i = int(raw) - 1
                if 0 <= i < len(order):
                    return order[i]
                print("  没有这个编号。")
                continue
            name = w._actor_name(raw)
            if name and name in actors:
                return name
            print("  没这个人，可输入 /关键词 搜索，n/p 翻页，或直接回车选 %s。" % default)

    def splash(self, w, cfg):
        big = "未配置（用本地模型或规则）"
        if cfg.base and cfg.model:
            big = "%s @ %s（密钥%s）" % (cfg.model, cfg.base, "已设" if cfg.key else "未设")
        lines = []
        if not self.plain:
            lines.append("\033[2J\033[H")
        mark = (lambda t, c=BOLD + MAG: c + t + OFF) if not self.plain else (lambda t, c="": t)
        b = (lambda t: BOLD + t + OFF) if not self.plain else (lambda t: t)
        lines += [
            "",
            "        " + mark("幻想乡日常"),
            "        —— 一个可以随便说话、随便走走的幻想乡 ——",
            "",
            "  大模型： " + big,
            "  本地  ： %s @ %s" % (cfg.local_model, cfg.ollama),
            "",
            "  你现在是 " + b(w.player) + "。",
            "  直接说话做事，或输入选项编号；/help 看全部指令。",
            "",
            "  " + ("" if self.plain else DIM) + "第一次玩可以先 /api 填 API 地址和密钥；不填就用本地 Ollama，再不行用规则。" + ("" if self.plain else OFF),
            "",
        ]
        self.draw(lines)

    # ------------------------------------------------------------ 标题画面 & 分页读档
    _TITLE_TORII = (
        ("      .  *      ▄▄██████████████████▄▄      *  .      ", BOLD + RED),
        ("           *  ▀▀▀▀▀  ██        ██  ▀▀▀▀▀  *           ", RED),
        ("     .      ▄▄▄▄▄▄▄▄▄██▄▄▄▄▄▄▄▄██▄▄▄▄▄▄▄▄▄      .     ", BOLD + RED),
        ("          ░░░░░░░    ██  博丽  ██    ░░░░░░░          ", BOLD + YEL),
        ("        ░░░░░░░░░░   ██        ██   ░░░░░░░░░░        ", RED),
    )

    _TITLE_GLYPHS = (
        ("  ▄█  ▄▄▄▄▄", "▄▄█▄▄ ██▀██", "   ▄█▀ ▄▄  ", " ██▀▀▀▀▀██ ", "  ▄  █  ▄  "),
        ("▄██▄▄    ██", " ▄█▄  ██▀██", " ▄██▄▄█▀   ", " ██     ██ ", "██▀▀▀▀▀▀▀██"),
        (" ▄█▀ ▄   ██", "▀ █▀▀ ██▀██", "    ▄█▀    ", " ██▄▄▄▄▄██ ", "  ██▀▀▀██  "),
        ("██▄▄█▀   ██", "  ▀   ▀▀▀▀▀", "  ▄██▄▄▄▄  ", " ██     ██ ", "  ▀▀▀█▀▀▀  "),
        ("    █ ▄  ██", "▄█ ▄▀  ▀  █", "     ▄█▀   ", " ██     ██ ", " ██▀▀█▀▀██ "),
        ("       ▀██▀", "   █▄▄▄▄▄▄▀", "   ▄█▀     ", " ██▄▄▄▄▄██ ", " ▀▀  █  ▀▀ "),
    )

    _TITLE_ART_COLORS = (
        BOLD + RED,
        BOLD + RED,
        BOLD + MAG,
        BOLD + MAG,
        BOLD + YEL,
        BOLD + YEL,
    )

    def render_title(self, entries=None, cfg_summary="", cfg_files=None, notice=""):
        """渲染东方和风符号画艺术字标题画面（严格按 dwidth 对齐，兼容 64-96 列与 plain 模式）。"""
        entries = list(entries or [])
        n_total = len(entries)
        n_manual = sum(1 for e in entries if e.get("kind") != "auto")
        n_auto = n_total - n_manual
        latest = entries[-1] if entries else None

        sep = "  " + "─" * max(10, self.inner - 4) + "  "
        art_gap = "  " if self.inner >= 68 else " "

        lines = [
            "",
            self._title_top(),
            self._title_line(self._center("───  博 丽 大 结 界  ·  T O U H O U   T O W N  ───"), color=DIM + YEL),
        ]
        for row_txt, row_col in self._TITLE_TORII:
            lines.append(self._title_line(self._center(row_txt), color=row_col))
        lines.append(self._title_line())
        for idx_r, row_parts in enumerate(self._TITLE_GLYPHS):
            art_line = art_gap.join(row_parts)
            lines.append(self._title_line(self._center(art_line), color=self._TITLE_ART_COLORS[idx_r]))
        lines += [
            self._title_line(),
            self._title_line(self._center("── 幻想乡日常 · 一个可以随便说话、随便走走的幻想乡 ──"), color=DIM),
            self._title_line(sep, color=DIM),
        ]

        if latest:
            l_tag = "自动" if latest.get("kind") == "auto" else "手动"
            l_ts = str(latest.get("ts") or "")
            if len(l_ts) >= 16 and l_ts[4:5] == "-":
                l_ts = l_ts[5:16]
            l_desc = "[%s] %s  %s  %s" % (
                l_tag, l_ts, latest.get("clock") or "", latest.get("place") or "")
            lines.append(self._title_line("    1. 继续旅程   " + l_desc, color=BOLD + GRN))
        else:
            lines.append(self._title_line("    1. 继续旅程   （暂无存档）", color=DIM))

        lines.append(self._title_line("    2. 新的开始   踏入幻想乡，自由挑选扮演角色", color=BOLD))
        if n_total:
            load_desc = "共 %d 份存档（手动 %d · 自动 %d，支持翻页与筛选）" % (
                n_total, n_manual, n_auto)
            lines.append(self._title_line("    3. 读取存档   " + load_desc, color=CYAN))
        else:
            lines.append(self._title_line("    3. 读取存档   （暂无存档）", color=DIM))
        lines.append(self._title_line("    4. 模型设置   配置大模型 API 或本地 Ollama"))
        lines.append(self._title_line("    5. 离开       暂别幻想乡", color=DIM))
        lines.append(self._title_line(sep, color=DIM))

        if cfg_summary:
            lines.append(self._title_line("    " + cfg_summary, color=DIM))
        if cfg_files:
            lines.append(self._title_line("    配置：" + "、".join(cfg_files), color=DIM))
        if notice:
            lines.append(self._title_line("    提示：" + notice, color=YEL))

        lines.append(self._title_bot())
        lines.append("")
        return lines

    def render_saves_page(self, entries, page=0, per_page=10, kind_filter="all", notice=""):
        """渲染分页读档画面。返回 (lines, page_items, meta)。

        entries 按原始追加顺序传入；展示时倒序（1 号最新）。
        """
        ordered = list(entries or [])[::-1]
        n_all = len(ordered)
        n_manual = sum(1 for e in ordered if e.get("kind") != "auto")
        n_auto = n_all - n_manual

        if kind_filter == "manual":
            filtered = [e for e in ordered if e.get("kind") != "auto"]
        elif kind_filter == "auto":
            filtered = [e for e in ordered if e.get("kind") == "auto"]
        else:
            kind_filter = "all"
            filtered = ordered

        per_page = max(1, int(per_page or 10))
        total = len(filtered)
        total_pages = max(1, (total + per_page - 1) // per_page)
        page = max(0, min(int(page or 0), total_pages - 1))
        start = page * per_page
        page_items = filtered[start:start + per_page]

        def _tab(key, label, count):
            txt = "%s %d" % (label, count)
            return ("[%s]" % txt) if kind_filter == key else txt

        tabs = "  ".join([
            _tab("all", "全部", n_all),
            _tab("manual", "手动", n_manual),
            _tab("auto", "自动", n_auto),
        ])
        page_info = "第 %d/%d 页 · 1 号最新" % (page + 1, total_pages)
        head_gap = max(2, self.inner - 4 - dwidth("读取存档  " + tabs) - dwidth(page_info))
        head_text = "  读取存档  " + tabs + " " * head_gap + page_info
        if dwidth(head_text) > self.inner:
            head_text = "  读取存档  %s  (%d/%d)" % (tabs, page + 1, total_pages)

        sep = "  " + "─" * max(10, self.inner - 4) + "  "
        lines = [
            "",
            self._top(),
            self._line(head_text, color=BOLD + CYAN),
            self._line(sep, color=DIM),
        ]

        if not page_items:
            empty_msg = "当前分类下还没有存档。" if n_all else "还没有任何存档。"
            lines.append(self._line())
            lines.append(self._line(self._center(empty_msg), color=DIM))
            lines.append(self._line())
        else:
            num_w = max(2, len(str(total)))
            for offset, e in enumerate(page_items):
                idx_no = start + offset + 1
                is_auto = (e.get("kind") == "auto")
                tag = "自动" if is_auto else "手动"
                ts = str(e.get("ts") or "")
                if len(ts) >= 16 and ts[4:5] == "-":
                    ts = ts[5:16]
                clock = str(e.get("clock") or "")
                place = str(e.get("place") or "")
                label = str(e.get("label") or "")
                row = "  %*d) [%s] %-11s  %s  %s" % (num_w, idx_no, tag, ts, clock, place)
                if label:
                    row += "  " + label
                lines.append(self._line(row, color=("" if is_auto else YEL)))

        lines.append(self._line(sep, color=DIM))
        ctrl1 = "输入序号读档 ｜ n 下一页  p 上一页  g页码 跳转"
        ctrl2 = "m 仅手动  a 仅自动  all 全部 ｜ 回车/q 返回"
        if dwidth(ctrl1 + " ｜ " + ctrl2) <= max(30, self.inner - 4):
            lines.append(self._line("  " + ctrl1 + " ｜ " + ctrl2, color=DIM))
        else:
            for c_ln in (ctrl1, ctrl2):
                for ln in wrap_text(c_ln, max(30, self.inner - 4)):
                    lines.append(self._line("  " + ln, color=DIM))
        if notice:
            lines.append(self._line("  提示：" + notice, color=YEL))
        lines.append(self._bot())
        lines.append("")

        meta = {
            "page": page,
            "per_page": per_page,
            "total_pages": total_pages,
            "total": total,
            "filtered": filtered,
            "start": start,
            "kind_filter": kind_filter,
            "counts": {"all": n_all, "manual": n_manual, "auto": n_auto},
        }
        return lines, page_items, meta

    def pick_save(self, entries, per_page=10, kind_filter="all"):
        """交互式分页读档选择器。返回选中的 entry dict，取消返回 None。"""
        entries = list(entries or [])
        if not entries:
            print("  还没有存档。")
            return None
        page = 0
        kf = kind_filter if kind_filter in ("all", "manual", "auto") else "all"
        notice = ""
        while True:
            lines, _, meta = self.render_saves_page(
                entries, page=page, per_page=per_page, kind_filter=kf, notice=notice)
            page = meta["page"]
            notice = ""
            self.draw(lines)
            raw = self.ask_raw(" 读档 [序号 / n / p / m / a / q]: ").strip()
            if not raw:
                return None
            low = raw.lower()
            if low in ("q", "quit", "b", "back", "0", "取消", "返回"):
                return None
            if low in ("n", "next", "+", ">", "下一页"):
                if page + 1 < meta["total_pages"]:
                    page += 1
                else:
                    notice = "已经是最后一页了（第 %d/%d 页）。" % (page + 1, meta["total_pages"])
                continue
            if low in ("p", "prev", "-", "<", "上一页"):
                if page > 0:
                    page -= 1
                else:
                    notice = "已经是第一页了。"
                continue
            if low in ("f", "first", "首页"):
                page = 0
                continue
            if low in ("l", "last", "末页"):
                page = meta["total_pages"] - 1
                continue
            if low in ("m", "manual", "手动"):
                kf = "all" if kf == "manual" else "manual"
                page = 0
                continue
            if low in ("a", "auto", "自动"):
                kf = "all" if kf == "auto" else "auto"
                page = 0
                continue
            if low in ("all", "全部"):
                kf = "all"
                page = 0
                continue
            # 跳页：支持 g2 / g 2 / p2 / p 2
            if (low.startswith("g") or low.startswith("p")) and len(low) > 1:
                num_str = low[1:].strip()
                if num_str.isdigit():
                    target_p = int(num_str) - 1
                    if 0 <= target_p < meta["total_pages"]:
                        page = target_p
                    else:
                        notice = "页码超出范围（1-%d）。" % meta["total_pages"]
                    continue
            if raw.isdigit():
                k = int(raw)
                filtered = meta["filtered"]
                if 1 <= k <= len(filtered):
                    return filtered[k - 1]
                notice = "没有第 %d 号存档（当前范围 1-%d）。" % (k, len(filtered))
                continue
            notice = "无效输入：请输入序号读档，或 n/p 翻页、g页码 跳转、m/a 筛选、q 返回。"
