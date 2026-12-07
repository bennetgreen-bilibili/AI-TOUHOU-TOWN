# -*- coding: utf-8 -*-
"""把所有 JSONL 汇入一个可查询的 SQLite：corpus/data/touhou.db

表：
  works(seq, title, release, info_date)
  characters(page, name, jp, en, debut, race, job, desc, card_json)
  locations(page, name, category, debut, located, json)
  dialogue_lines(id, work, work_name, route, page, stage, speaker, ja, zh)
  status_events(work, route, stage, event)
  local_docs(id, source, title, kind, work, tags, chars, text)
  + 可选 FTS5：dialogue_fts(zh, speaker, work), local_fts(text)
"""
import io
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB = os.path.join(DATA, "touhou.db")


def jl(name):
    p = os.path.join(DATA, name)
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def main():
    works = json.load(open(os.path.join(DATA, "works.json"), encoding="utf-8"))
    cards = jl("cards-all.jsonl") or jl("cards.jsonl")
    locs = jl("locations.jsonl")
    dial = jl("dialogues.jsonl")
    local = jl("local.jsonl")

    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    c = con.cursor()
    c.executescript("""
    CREATE TABLE works(seq REAL PRIMARY KEY, title TEXT, release TEXT, info_date TEXT);
    CREATE TABLE characters(page TEXT PRIMARY KEY, name TEXT, jp TEXT, en TEXT,
        debut REAL, race TEXT, job TEXT, desc TEXT, card_json TEXT,
        exists_from REAL, debut_work TEXT, residence TEXT);
    CREATE TABLE locations(page TEXT PRIMARY KEY, name TEXT, category TEXT,
        debut REAL, located TEXT, json TEXT);
    CREATE TABLE dialogue_lines(id INTEGER PRIMARY KEY, work REAL, work_name TEXT,
        route TEXT, page TEXT, stage TEXT, speaker TEXT, ja TEXT, zh TEXT);
    CREATE TABLE status_events(work REAL, route TEXT, stage TEXT, event TEXT);
    CREATE TABLE local_docs(id INTEGER PRIMARY KEY, source TEXT, title TEXT,
        kind TEXT, work TEXT, tags TEXT, chars INT, text TEXT);
    CREATE TABLE external_docs(id INTEGER PRIMARY KEY, source TEXT, work TEXT, title TEXT,
        ext TEXT, chars INT, text TEXT, path TEXT, note TEXT);
    CREATE INDEX idx_dl_speaker ON dialogue_lines(speaker);
    CREATE INDEX idx_dl_work ON dialogue_lines(work);
    CREATE INDEX idx_dl_route ON dialogue_lines(route);
    CREATE INDEX idx_char_debut ON characters(debut);
    CREATE INDEX idx_loc_debut ON locations(debut);
    """)

    for w in works["all"]:
        if w["seq"]:
            c.execute("INSERT OR REPLACE INTO works VALUES(?,?,?,?)",
                      (w["seq"], w["title"],
                       w.get("release") or w.get("正式版发行日期") or "",
                       w.get("info_date") or ""))

    for card in cards:
        c.execute("INSERT OR REPLACE INTO characters VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
            card["page"], card["name"], card.get("jp", ""), card.get("en", ""),
            card.get("debut"), json.dumps(card.get("race", []), ensure_ascii=False),
            json.dumps(card.get("job", []), ensure_ascii=False),
            card.get("desc", ""), json.dumps(card, ensure_ascii=False),
            card.get("exists_from"), card.get("debut_work", ""),
            json.dumps(card.get("residence", []), ensure_ascii=False)))

    for r in locs:
        c.execute("INSERT OR REPLACE INTO locations VALUES(?,?,?,?,?,?)", (
            r["page"], r["name"], r.get("category", ""), r.get("debut"),
            r.get("located", ""), json.dumps(r, ensure_ascii=False)))

    nlines = 0
    for r in dial:
        for s in r["sections"]:
            for e in s["events"]:
                c.execute("INSERT INTO status_events VALUES(?,?,?,?)",
                          (r["work"], r["route"], s["stage"], e))
            for t in s["turns"]:
                c.execute("INSERT INTO dialogue_lines(work,work_name,route,page,stage,speaker,ja,zh)"
                          " VALUES(?,?,?,?,?,?,?,?)",
                          (r["work"], r["work_name"], r["route"], r["page"],
                           s["stage"], t["speaker"], t["ja"], t["zh"]))
                nlines += 1

    ext = jl("external.jsonl") + jl("external-manga.jsonl")
    for r in ext:
        c.execute("INSERT INTO external_docs(source,work,title,ext,chars,text,path,note)"
                  " VALUES(?,?,?,?,?,?,?,?)",
                  (r["source"], r.get("work", ""), r.get("title", ""), r.get("ext", ""),
                   r.get("chars", 0), r.get("text", ""), r.get("path", ""), r.get("note", "")))

    for r in local:
        c.execute("INSERT INTO local_docs(source,title,kind,work,tags,chars,text)"
                  " VALUES(?,?,?,?,?,?,?)",
                  (r["source"], r["title"], r.get("kind", ""), r.get("work", ""),
                   ",".join(r.get("tags", [])), r["chars"], r["text"]))

    fts = False
    try:
        c.executescript("""
        CREATE VIRTUAL TABLE dialogue_fts USING fts5(
            zh, speaker, work, route, stage, content='', tokenize='trigram');
        INSERT INTO dialogue_fts(rowid, zh, speaker, work, route, stage)
            SELECT id, zh, speaker, work, route, stage FROM dialogue_lines;
        CREATE VIRTUAL TABLE local_fts USING fts5(text, title, content='', tokenize='trigram');
        INSERT INTO local_fts(rowid, text, title) SELECT id, text, title FROM local_docs;
        CREATE VIRTUAL TABLE external_fts USING fts5(text, title, content='', tokenize='trigram');
        INSERT INTO external_fts(rowid, text, title) SELECT id, text, title FROM external_docs WHERE chars > 0;
        """)
        fts = True
    except sqlite3.OperationalError as e:
        print(f"FTS5 不可用（{e}），跳过全文索引")

    con.commit()

    print(f"数据库: {DB}")
    for t in ("works", "characters", "locations", "dialogue_lines",
              "status_events", "local_docs", "external_docs"):
        n = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        print(f"  {t:<16} {n:>7,}")
    print(f"  对话句数          {nlines:>7,}   FTS5: {'on' if fts else 'off'}")
    con.close()


if __name__ == "__main__":
    main()
