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


COMMANDS = ["/help 帮助", "/api 模型", "/save 存档", "/load 读档", "/autosave 存档用量",
            "/info 资料", "/rel 关系", "/bag 道具", "/hint 提示", "/look 周围",
            "/status 状态", "/as 换人", "/quit 离开"]


def wrap_text(s, width):
    """按显示宽度折行（中文算 2 格），行内尽量在空格处断开。"""
    width = max(4, int(width))
    out = []
    for raw in str(s).split("\n"):
        cur, cw = "", 0
        for ch in raw:
            wch = dwidth(ch)
            if cur and cw + wch > width:
                if " " in cur and len(cur) > width // 2:
                    cut = cur.rfind(" ")
                    out.append(cur[:cut].rstrip())
                    cur = cur[cut + 1:] + ch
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
            print("  能力：%s" % a["ability"])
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
            for x in sp:
                print("    · %s" % x)
        else:
            print("    （暂无记录——只收录了能确认的符卡，不编造）")
        if name != w.player:
            print("  对你：%s（%+d）" % (rel_tier(aff), aff))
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
            extra = ""
            if st.get("left") is not None:
                extra = "　还剩 %s" % st["left"]
            elif st:
                extra = "　" + "、".join("%s=%s" % (k, v) for k, v in list(st.items())[:3])
            print("    · %s（%s）%s" % (it.get("label"), it.get("kind") or "杂物", extra))

    def show_relations(self, w):
        """关系表：按档位分组 + 全乡不睦 + 统计。"""
        actors = w.d.get("actors") or {}
        me = w.actor(w.player)
        aff = me.get("aff") or {}
        groups = {"挚友": [], "熟人": [], "不对付": [], "宿敌": []}
        for n in actors:
            if n == w.player:
                continue
            v = aff.get(n, 0)
            for label, lo, hi in (("挚友", 25, 999), ("熟人", 8, 24),
                                  ("不对付", -29, -14), ("宿敌", -100, -30)):
                if lo <= v <= hi:
                    groups[label].append((n, v))
                    break
        print("")
        print("  " + "─" * 54)
        print("  关系表　　你：%s　　全乡 %d 人" % (w.player, len(actors)))
        for label in ("挚友", "熟人", "不对付", "宿敌"):
            rows = sorted(groups[label], key=lambda x: -x[1])
            if not rows:
                continue
            print("  ── %s ──" % label)
            for n, v in rows[:12]:
                a = actors.get(n) or {}
                print("   %s（%+d）　在 %s·%s" % (n, v, a.get("place"), a.get("sub")))
            if len(rows) > 12:
                print("   …另有 %d 人同档" % (len(rows) - 12))
        feuds = w._feuds()
        if feuds:
            print("  ── 不睦（全乡） ──")
            for key, f in list(feuds.items())[:10]:
                parts = key.split("|") + ["?", "?"]
                left = max(0, int(f.get("until", 0)) - w.minutes)
                print("   %s ↔ %s　%s（还要 %d 小时）" % (
                    parts[0], parts[1], f.get("reason") or "说不上来", left // 60))
        total = sum(len(v) for v in groups.values())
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
                "money_box": ("投一枚香火钱", "往赛钱箱里投一枚硬币"),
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
            if label_of:
                lb = label_of(w._rel(w.player, n))
                if lb != "陌生人":
                    tag = "（%s）" % lb
            ppl.append(("和%s%s说话" % (n, tag) if tag else "和%s说话" % n, "跟%s搭话" % n))

        ordered = ppl[:2] + objs[:3] + door_c[:1] + nb_c[:2]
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

        # ---- 2D 格子图 + 周围空间 ----
        try:
            mp = w.tilemap(self.inner, max_h=20)
        except Exception:
            mp = []
        if mp:
            L.append(self._mid())
            for ln in mp:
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
            return input(BOLD + "> " + OFF).strip()
        except (EOFError, KeyboardInterrupt):
            return "/quit"

    def ask_raw(self, prompt):
        try:
            return input(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            return ""

    def pick_actor(self, w, default="博丽灵梦"):
        """开局选人：正典里露过脸的人排前面，分页，也可以直接打名字。"""
        actors = w.d["actors"]
        core = []
        meta = w.d.get("meta") or {}
        for row in meta.get("relation_pairs") or []:
            for n in (row[0], row[1]):
                if n in actors and n not in core:
                    core.append(n)
        rest = [n for n in sorted(actors) if n not in core]
        order = core + rest
        per = 12
        page = 0
        total = (len(order) + per - 1) // per
        while True:
            print("")
            print("  选择你要扮演的角色（共 %d 人，第 %d/%d 页）"
                  % (len(order), page + 1, total))
            print("  种族·职业与人设来自角色卡；输入编号或名字，n 下一页，p 上一页")
            print("  " + "-" * 56)
            for i, n in enumerate(order[page * per:(page + 1) * per]):
                a = actors.get(n) or {}
                ident = a.get("identity") or "/".join(a.get("tags") or [])
                desc = a.get("desc") or ""
                head = "  %2d) %s" % (page * per + i + 1, n)
                print(head if dwidth(head) <= self.W else fit(head, self.W))
                info = (ident + "｜" if ident else "") + desc
                for line in wrap_text(info, self.W - 1):
                    print("      " + line)
            print("  " + "-" * 56)
            try:
                raw = input("> ").strip()          # EOF（管道尽头）就直接用默认人，别一直翻页
            except (EOFError, KeyboardInterrupt):
                return default
            if not raw:
                page = (page + 1) % total
                continue
            low = raw.lower()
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
            print("  没这个人，翻页按回车，退出按 q。")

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
