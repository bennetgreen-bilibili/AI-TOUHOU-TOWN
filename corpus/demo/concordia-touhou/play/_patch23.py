# -*- coding: utf-8 -*-
"""v23：顶部显示身份/能力/符卡；/info 资料页、/rel 关系表。"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def rd(n):
    return io.open(os.path.join(HERE, n), encoding="utf-8").read()


def wr(n, s):
    io.open(os.path.join(HERE, n), "w", encoding="utf-8", newline="\n").write(s)


# ------------------------------------------------------------ spellcards.json 清理
sp = json.load(io.open(os.path.join(HERE, "spellcards.json"), encoding="utf-8"))
sp.pop("东风谷早苗2", None)
io.open(os.path.join(HERE, "spellcards.json"), "w", encoding="utf-8", newline="\n").write(
    json.dumps(sp, ensure_ascii=False, indent=2) + "\n")

# ------------------------------------------------------------ make_world.py
s = rd("make_world.py")
assert "SPELLS" not in s

old = '''CARDS, CARD_INDEX = load_cards()'''
new = '''CARDS, CARD_INDEX = load_cards()

try:
    SPELLS = json.load(io.open(os.path.join(HERE, "spellcards.json"), encoding="utf-8"))
except (OSError, ValueError):
    SPELLS = {}
SPELLS = {k: v for k, v in SPELLS.items() if not k.startswith("_") and isinstance(v, list)}'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    return {"race": race, "job": job, "ability": ab, "desc": desc,
            "identity": ident, "tags": tags}'''
new = '''    aliases = list(card.get("aliases") or []) if card else []
    debut = (card.get("debut_work") or "") if card else ""
    resi = ""
    for r in (card.get("residence") or []) if card else []:
        if (r or {}).get("loc"):
            resi = r["loc"] + ("（" + r["role"] + "）" if r.get("role") else "")
            break
    return {"race": race, "job": job, "ability": ab, "desc": desc,
            "identity": ident, "tags": tags, "aliases": aliases,
            "debut": debut, "residence_text": resi,
            "spells": list(SPELLS.get(name) or [])}'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''            "identity": extra["identity"],'''
new = '''            "identity": extra["identity"],
            "aliases": extra["aliases"],
            "debut": extra["debut"],
            "residence_text": extra["residence_text"],
            "spells": extra["spells"],'''
assert s.count(old) == 1
s = s.replace(old, new)
wr("make_world.py", s)

# ------------------------------------------------------------ ui.py：顶部两行 + 资料/关系页
s = rd("ui.py")
old = '''        # 同房间的人'''
new = '''        ident = me.get("identity") or ""
        ab = me.get("ability") or ""
        if ident or ab:
            self._push(L, ("身份：%s" % ident) + ("　能力：%s" % ab if ab else ""), DIM)
        sp = me.get("spells") or []
        if sp:
            self._push(L, "符卡：" + "　".join(sp[:2]) + ("　…" if len(sp) > 2 else ""), DIM)

        # 同房间的人'''
assert s.count(old) == 1
s = s.replace(old, new)

info_rel = '''
    # ------------------------------------------------------------ 资料页 / 关系表
    def show_info(self, w, name=""):
        """角色资料：身份、能力、人设、别名、住处、初登场、符卡、对玩家的关系。"""
        name = w._actor_name(name or w.player) or (name or w.player)
        a = (w.d.get("actors") or {}).get(name)
        if not a:
            print("  没有叫「%s」的人。" % name)
            return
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
            print("  状态：%s　出现在：%s·%s" % (
                "醒着" if a.get("awake") else "睡着", a.get("place"), a.get("sub")))
        print("  符卡：")
        sp = a.get("spells") or []
        if sp:
            for x in sp:
                print("    · %s" % x)
        else:
            print("    （暂无记录——只收录了能确认的符卡，不编造）")
        if name != w.player:
            print("  对你：%s（%+d）" % (w.rel_label(aff), aff))
        f = w._feud(w.player, name)
        if f:
            print("  不睦：%s（还要 %d 小时）" % (f.get("reason") or "说不上来",
                                              max(0, int(f.get("until", 0) - w.minutes)) // 60))
        print("  " + "─" * 54)

    def show_relations(self, w):
        """关系表：按档位分组，列出对玩家有态度的人，以及全乡的不睦。"""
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
                print("   %s %s（%+d）　在 %s·%s" % (
                    n, label, v, a.get("place"), a.get("sub")))
            if len(rows) > 12:
                print("   …另有 %d 人同档" % (len(rows) - 12))
        feuds = w._feuds()
        if feuds:
            print("  ── 不睦（全乡） ──")
            for key, f in list(feuds.items())[:10]:
                a, b = (key.split("|") + ["?", "?"])[:2]
                print("   %s ↔ %s　%s（还要 %d 小时）" % (
                    a, b, f.get("reason") or "说不上来",
                    max(0, int(f.get("until", 0) - w.minutes)) // 60))
        total = sum(len(v) for v in groups.values())
        print("  ── 统计：%s ──" % "　".join(
            "%s %d" % (k, len(v)) for k, v in groups.items()))
        print("  其余 %d 人是点头之交（不会主动找你麻烦，也不会主动帮你）"
              % max(0, len(actors) - 1 - total))
        print("  " + "─" * 54)

'''
anchor = "    # ------------------------------------------------------------ 选项\n"
if anchor not in s:
    anchor = "    def make_choices(self, w):"
    assert s.count(anchor) == 1
    s = s.replace(anchor, info_rel + anchor, 1)
else:
    s = s.replace(anchor, info_rel + anchor, 1)
wr("ui.py", s)
print("make_world/ui patched")
