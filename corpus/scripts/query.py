# -*- coding: utf-8 -*-
"""语料库查询入口（给小镇 / 手工验收用）。v0.3

语义（2026-12 口径）：
  · 角色「存在 ≠ 登场」：全员在开局（TH06）即存在，debut 只表示正作首次登场。
  · 设定集（求闻史纪/口授/人妖名鉴…）不参与时间线截断，默认全量可见；
    需要严格时间线时加 --gate（只显示 since <= at 的陈述）。

  python corpus/scripts/query.py card 博丽灵梦 --at 6
  python corpus/scripts/query.py card 东风谷早苗 --at 8        # 存在但未登场
  python corpus/scripts/query.py card 博丽灵梦 --at 6 --gate   # 严格截断（默认不截）
  python corpus/scripts/query.py loc 红魔馆 --at 6
  python corpus/scripts/query.py say 神社 --work 6 --speaker 博丽灵梦
  python corpus/scripts/query.py who 魔法森林
  python corpus/scripts/query.py find 博丽大结界             # 外部出版物全文检索
  python corpus/scripts/query.py stats
"""
import argparse
import json
import os
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "touhou.db")

SIDE_ORD = {"萃梦想": 7.5, "绯想天": 10.5, "非想天则": 12.5, "文花帖": 9.05,
            "文花帖DS": 12.2, "妖精大战争": 12.3, "心绮楼": 13.5, "弹幕天邪鬼": 14.4,
            "深秘录": 14.5, "凭依华": 15.5, "秘封噩梦日记": 15.6, "刚欲异闻": 17.5,
            "弹幕狂们的黑市": 18.2}
BOOK_ORD = {"求闻史纪": 9.5, "求闻口授": 13.5, "文花帖（书籍）": 9.1, "文果真报": 18.5,
            "宇佐见的魔法书": 15.0, "幻存神签": 19.5, "三月精": 10.1, "儚月抄": 10.5,
            "茨歌仙": 10.15, "铃奈庵": 13.1, "醉蝶华": 18.6, "智灵奇传": 18.1,
            "香霖堂": 9.0, "人妖名鉴": 16.5, "记忆中的幻想乡": 13.6}


def con():
    if not os.path.exists(DB):
        sys.exit(f"数据库不存在: {DB}\n先跑 build_db.py")
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def build_ord(c):
    m = {}
    for r in c.execute("SELECT seq,title FROM works"):
        m[r["title"].replace("东方", "")] = r["seq"]
    m.update(SIDE_ORD)
    m.update(BOOK_ORD)
    return m


def ordinal_of(name, om):
    if name in om:
        return om[name]
    for k, v in om.items():
        if k and (k in name or name in k):
            return v
    return None


def th(x):
    return f"TH{int(x):02d}" if float(x).is_integer() else f"TH{float(x):04.1f}"


def render_card(c, at, as_json=False, om=None, gate=False):
    card = json.loads(c["card_json"])
    facts = [f for f in card["facts"]
             if not gate or (f["since"] is not None and f["since"] <= at)]
    facts.sort(key=lambda f: (f["since"] is None, f["since"] or 99))
    voice = {k: v for k, v in (card.get("voice") or {}).items() if float(k) <= at}

    debut = card.get("debut")
    exists = c["exists_from"] if c["exists_from"] is not None else 6
    debut_work = c["debut_work"] or ("旧作" if debut == 0 else (th(debut) if debut else ""))
    residence = c["residence"] or ""
    try:
        rs = json.loads(residence) if residence.startswith("[") else []
        residence = "、".join(x.get("loc", "") for x in rs if x.get("loc"))
    except Exception:
        pass
    unseen = (debut not in (0, None)) and float(debut) > at

    presence = {"exists_from": exists, "debut_work": debut_work,
                "residence": residence, "at": at, "appeared": not unseen,
                "status": card.get("status", "present"),
                "status_note": card.get("status_note", "")}
    if as_json:
        return json.dumps({"presence": presence, "name": card["name"],
                           "race": card["race"], "job": card["job"],
                           "ability": card["ability_variants"], "desc": card["desc"],
                           "facts": facts, "voice": voice},
                          ensure_ascii=False, indent=1)

    L = [f"# {card['name']}  ({card.get('jp','')} / {card.get('en','')})"]
    L.append(f"截断至 {th(at)}｜存在自 {th(exists)}｜正作初登场 {debut_work}"
             + (f"｜居所 {residence}" if residence else ""))
    if unseen:
        L.append(f"⚠ 该角色在 {th(at)} 尚未登场（正作初登场于 {debut_work}）。"
                 f"以下为「已存在但未登场」状态：按居所/身份推演，不含登场后的剧情经历。")
    L.append(f"陈述 {len(facts)}/{len(card['facts'])} 条可见"
             + ("（严格时间线）" if gate else "（设定集全量）"))

    races = [v["text"] for v in card["race"]]
    jobs = [v["text"] for v in card["job"]]
    if races:
        L.append("种族: " + "；".join(races))
    if jobs:
        L.append("职业: " + "；".join(jobs))
    ab = []
    om = om or {}
    for v in card["ability_variants"]:
        ws = v.get("works") or []
        ords = [ordinal_of(w, om) for w in ws]
        known = [o for o in ords if o is not None]
        if known and min(known) > at and len(known) == len(ords):
            continue
        ab.append(v["text"] + (f"（{'、'.join(str(w) for w in ws)}）" if ws else ""))
    if ab:
        L.append("能力: " + "；".join(ab))
    if card["desc"]:
        L.append("描述: " + card["desc"])
    if facts:
        L.append("\n## 已知设定" + ("" if gate else "（设定集默认全量，标注首次出处）"))
        for f in facts[:60]:
            tag = th(f["since"]) if f["since"] is not None else "?"
            L.append(f"- [{tag}] {f['text']}")
    if voice:
        L.append("\n## 台词量")
        L.append("  " + "  ".join(f"TH{int(k):02d}:{v['lines']}句"
                                 for k, v in sorted(voice.items(), key=lambda x: float(x[0]))))
        latest = sorted(voice.items(), key=lambda x: float(x[0]))[-1]
        if latest[1]["samples"]:
            L.append(f"\n## 最近台词（TH{int(latest[0]):02d} 样例）")
            for s in latest[1]["samples"]:
                L.append(f"- {s['stage']}｜{s['zh']}")
    elif unseen:
        L.append("\n（尚无台词——未登场）")
    return "\n".join(L)


def render_loc(d, at, gate=False):
    L = [f"# {d['name']}  ({d.get('jp','')})  [{d.get('category','')}]",
         f"首次登场: {d['debut']}｜所在地: {d.get('located','') or '—'}",
         f"相关角色: {d.get('related','') or '—'}"]
    games = [g for g in d["games"] if g.get("seq") and g["seq"] <= at]
    if games:
        L.append("\n## 登场作品（<= 截断）")
        for g in games:
            L.append(f"- {th(g['seq'])} {g['name']}｜{g['note']}")
    fs = [f for f in d["facts"] if not gate or (f["since"] is not None and f["since"] <= at)]
    if fs:
        fs.sort(key=lambda f: (f["since"] is None, f["since"] or 99))
        L.append("\n## 已知设定")
        for f in fs[:40]:
            tag = th(f["since"]) if f["since"] is not None else "?"
            L.append(f"- [{tag}] {f['text']}")
    return "\n".join(L)


def extra_block(c, subject, limit=14):
    """设定集/小说/漫画里由本地模型抽取的补遗陈述（不参与时间线截断）。

    复核结论（verified 列，9B 逐条回原文核对）：
      支持  = 原文确实这么说（排最前）
      无关  = 原文在说别的东西（排后，多为「她的书/她的馆」这类间接陈述）
      不支持 = 主语挂错或原文矛盾（默认不展示，误抽的居多）
    """
    rows = c.execute(
        "SELECT kind,claim,source,tier,verified FROM extra_facts WHERE subject=? "
        "AND verified != '不支持' AND length(claim) >= 8 "
        "ORDER BY tier, CASE verified WHEN '支持' THEN 0 WHEN '无关' THEN 1 ELSE 2 END, "
        "ev_ok DESC LIMIT ?", (subject, limit)).fetchall()
    if not rows:
        return ""
    L = ["\n## 设定集补遗（本地抽取，含设定集/小说/访谈）"]
    for r in rows:
        L.append(f"- [{r['kind']}] {r['claim']}（{r['source'][:26]}）")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["card", "loc", "say", "who", "find", "facts", "stats", "sem"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--at", type=float, default=20.0)
    ap.add_argument("--work", type=float, default=None)
    ap.add_argument("--speaker", default=None)
    ap.add_argument("-k", "--limit", type=int, default=10)
    ap.add_argument("--kind", action="append", default=None,
                    help="sem 用：card / loc / fact / line / doc，可重复")
    ap.add_argument("--gate", action="store_true", help="严格时间线：只显示 since<=at 的设定")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    c = con()

    if a.cmd == "sem":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import m10_embed as E
        if a.json:
            rows = E.search(a.arg, a.limit, set(a.kind) if a.kind else None)
            print(json.dumps([{"score": s, "kind": k, "ref": r, "text": x, "meta": m}
                              for s, k, r, x, m in rows], ensure_ascii=False, indent=1))
        else:
            E.query(a.arg, a.limit, set(a.kind) if a.kind else None)
        return

    if a.cmd == "card":
        row = c.execute("SELECT * FROM characters WHERE name=? OR name LIKE ? OR page LIKE ?",
                        (a.arg, f"%{a.arg}%", f"%{a.arg}%")).fetchone()
        if not row:
            sys.exit(f"未找到角色: {a.arg}")
        out = render_card(row, a.at, a.json, build_ord(c), a.gate)
        print(out if a.json else out + extra_block(c, row["name"]))

    elif a.cmd == "loc":
        row = c.execute("SELECT * FROM locations WHERE name=? OR name LIKE ?",
                        (a.arg, f"%{a.arg}%")).fetchone()
        if not row:
            sys.exit(f"未找到地点: {a.arg}")
        d = json.loads(row["json"])
        if a.json:
            print(json.dumps(d, ensure_ascii=False, indent=1))
            return
        print(render_loc(d, a.at, a.gate) + extra_block(c, row["name"]))

    elif a.cmd == "say":
        sql = "SELECT speaker,work,route,stage,ja,zh FROM dialogue_lines WHERE (zh LIKE ? OR ja LIKE ?)"
        args = [f"%{a.arg}%", f"%{a.arg}%"]
        if a.work is not None:
            sql += " AND work=?"; args.append(a.work)
        if a.speaker:
            sql += " AND speaker LIKE ?"; args.append(f"%{a.speaker}%")
        sql += " LIMIT ?"; args.append(a.limit)
        rows = c.execute(sql, args).fetchall()
        for r in rows:
            print(f"TH{int(r['work']):02d} {r['route']} / {r['stage']}｜{r['speaker']}")
            print(f"  中: {r['zh']}".replace("\n", " / "))
            if r["ja"]:
                print(f"  日: {r['ja']}".replace("\n", " / "))
        if not rows:
            print("（无匹配）")

    elif a.cmd == "who":
        q = f"%{a.arg}%"
        for r in c.execute("SELECT name,debut,category,located FROM locations "
                           "WHERE name LIKE ? OR json LIKE ? LIMIT 5", (q, q)):
            print(f"地点  {r['name']} [{r['category']}] debut={r['debut']} 所在地={r['located'] or '—'}")
        for r in c.execute("SELECT name,debut,debut_work,residence,desc FROM characters "
                           "WHERE name LIKE ? OR desc LIKE ? OR residence LIKE ? LIMIT 8", (q, q, q)):
            res = r["residence"] or ""
            try:
                res = "、".join(x.get("loc", "") for x in json.loads(res)) if res.startswith("[") else res
            except Exception:
                pass
            print(f"角色  {r['name']} 初登场={r['debut_work']} 居所={res or '—'}｜{(r['desc'] or '')[:50]}")
        for r in c.execute("SELECT speaker,work,zh FROM dialogue_lines WHERE zh LIKE ? LIMIT 3", (q,)):
            print(f"台词  TH{int(r['work']):02d} {r['speaker']}｜{r['zh'][:50]}".replace("\n", " / "))

    elif a.cmd == "find":
        q = a.arg
        use_fts = len(q) >= 3      # trigram 至少要 3 个字，短词直接 LIKE

        # 1) 外部出版物 / 漫画转写全文
        rows = []
        if use_fts:
            try:
                rows = c.execute(
                    "SELECT d.id,d.work,d.title,d.path,d.chars,"
                    " substr(d.text,1,110) AS snip "
                    "FROM external_fts f JOIN external_docs d ON d.id=f.rowid "
                    "WHERE external_fts MATCH ? ORDER BY rank LIMIT ?",
                    (q, a.limit)).fetchall()
            except sqlite3.OperationalError:
                rows = []
        if not rows:
            rows = c.execute(
                "SELECT id,work,title,path,chars,substr(text,1,80) AS snip FROM external_docs "
                "WHERE text LIKE ? LIMIT ?", (f"%{q}%", a.limit)).fetchall()
        for r in rows:
            print(f"[{r['id']}] {r['work']}｜{r['title']}（{r['chars']} 字）")
            print(f"   {r['snip']}".replace("\n", " "))
            print(f"   {r['path']}")

        # 2) 从出版物里抽出来的结构化陈述（设定集补遗的真源）
        fs = []
        if use_fts:
            try:
                fs = c.execute(
                    "SELECT f.subject,f.claim,f.source,f.tier FROM extra_fts x "
                    "JOIN extra_facts f ON f.id=x.rowid WHERE extra_fts MATCH ? "
                    "ORDER BY rank LIMIT ?", (q, a.limit)).fetchall()
            except sqlite3.OperationalError:
                fs = []
        if not fs:
            fs = c.execute(
                "SELECT subject,claim,source,tier FROM extra_facts "
                "WHERE claim LIKE ? OR subject LIKE ? ORDER BY tier LIMIT ?",
                (f"%{q}%", f"%{q}%", a.limit)).fetchall()
        if fs:
            print("\n抽取陈述：")
            for f in fs:
                print(f"  [tier{f['tier']}] {f['subject']}｜{f['claim'][:90]}（{f['source'][:20]}）")
        if not rows and not fs:
            print("（无匹配）")

    elif a.cmd == "facts":
        q = f"%{a.arg}%"
        rows = c.execute(
            "SELECT subject,kind,claim,source,tier,ev_ok FROM extra_facts "
            "WHERE subject LIKE ? OR claim LIKE ? ORDER BY tier, ev_ok DESC LIMIT ?",
            (q, q, a.limit)).fetchall()
        if not rows:
            print("（无匹配）")
        for r in rows:
            print(f"T{r['tier']} {r['subject']}｜{r['kind']}｜{r['claim']}")
            print(f"    出处：{r['source']}")

    elif a.cmd == "stats":
        cols = [r[1] for r in c.execute("PRAGMA table_info(external_docs)")]
        tables = ["works", "characters", "locations", "dialogue_lines",
                  "status_events", "local_docs", "external_docs", "extra_facts"]
        for t in tables:
            n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"{t:<16} {n:>7,}")
        print("\n各作台词:")
        for r in c.execute("SELECT work,work_name,COUNT(*) n FROM dialogue_lines GROUP BY work ORDER BY work"):
            print(f"  TH{int(r['work']):02d} {r['work_name']:<8} {r['n']:>5}")
        print("\n各时点：已存在 / 已登场")
        n_all = c.execute("SELECT COUNT(*) FROM characters").fetchone()[0]
        for at in (6, 8, 10, 12, 14, 16, 18, 20):
            n_seen = c.execute("SELECT COUNT(*) FROM characters WHERE debut IS NOT NULL AND debut<>0 AND debut<=?",
                               (at,)).fetchone()[0]
            print(f"  TH{at:02d}  存在 {n_all-n_seen:>3} / 登场 {n_seen:>3}  合计 {n_all}")
        print("\n居所覆盖:",
              c.execute("SELECT COUNT(*) FROM characters WHERE COALESCE(residence,'') "
                        "NOT IN ('', '[]')").fetchone()[0],
              "/", c.execute("SELECT COUNT(*) FROM characters").fetchone()[0])


if __name__ == "__main__":
    main()
