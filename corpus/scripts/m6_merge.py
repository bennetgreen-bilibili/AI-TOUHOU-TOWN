#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m6_merge.py — 把本地模型抽取的设定陈述清洗后写入 touhou.db 的 extra_facts 表。

清洗规则：
  * 主语规整（去注音括号、去空格、前缀匹配到 DB 正式名）
  * 丢弃游戏机制/元信息类陈述（弹幕、自机、关卡、难度、字体、发售…）
  * 同主语同陈述去重，保留 ev_ok 更高、tier 更小的一条
"""
from __future__ import annotations
import io, json, os, re, sqlite3, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB = os.path.join(DATA, "touhou.db")
SRC = os.path.join(DATA, "extracted.jsonl")
SRC2 = os.path.join(DATA, "extracted-manga.jsonl")
EXT2 = os.path.join(DATA, "external-manga.jsonl")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m6_extract as M  # 复用同一套分块逻辑

META = re.compile(
    r"弹幕|自机|关卡|难度|字体|发售|页面|排版|插图|封面|游戏系统|"
    r"操作|键位|收益|分数|符卡|声优|CV|销量|pv|PV|面道中|BOSS|慢动作|"
    r"特效|残机|灵击|无伤|判定|擦弹|难度|通版|速通|"
    r"更新|版本号|补丁|DLC|追加弹速")
DROP_KINDS = {"item"}
REL_WORDS = ["式神", "妹妹", "姐姐", "哥哥", "弟弟", "女儿", "父亲", "母亲", "妻子", "丈夫",
             "主人", "仆人", "部下", "上司", "恋人", "老师", "弟子", "爷爷", "奶奶", "孙子"]


def norm_subject(s: str) -> str:
    s = re.sub(r"[（(][^）)]*[）)]", "", s)
    s = re.sub(r"\s+", "", s)
    return s.strip("·・ ")


def main():
    con = sqlite3.connect(DB)
    names = {}
    for (n,) in con.execute("select name from characters"):
        if n:
            names[n] = n
    for (n,) in con.execute("select name from locations"):
        if n:
            names[n] = n
    for n in list(names):
        if "·" in n:
            names.setdefault(n.split("·")[0], names[n])
        if "（" in n:
            names.setdefault(n.split("（")[0], names[n])

    def canon(s):
        if s in names:
            return names[s]
        if len(s) >= 2:
            for k, v in names.items():
                if k.startswith(s) or s.startswith(k):
                    return v
            # 「华扇」→「茨木华扇」「小铃」→「本居小铃」：短名是长名的后缀，唯一才认
            tail = sorted({names[k] for k in names if k.endswith(s)})
            if len(tail) == 1:
                return tail[0]
        return None
        return None

    ext = {d["path"]: d for d in (json.loads(l) for l in io.open(M.EXT, encoding="utf-8"))}
    if os.path.exists(EXT2):
        ext.update({d["path"]: d for d in (json.loads(l) for l in io.open(EXT2, encoding="utf-8"))})
    chunk_cache = {}

    def chunk_of(path, idx):
        key = (path, idx)
        if key not in chunk_cache:
            d = ext.get(path)
            if not d:
                chunk_cache[key] = None
            else:
                chunks = M.split_chunks(d.get("text") or "")
                chunk_cache[key] = chunks[idx] if idx < len(chunks) else None
        return chunk_cache[key]

    def too_far(subj, ev, chunk, alias_set):
        """主语名与证据在原文中的距离过远，视为张冠李戴。"""
        if not chunk:
            return False
        if ev and any(a in ev for a in alias_set if a):
            return False
        hits = [m.start() for a in alias_set if a for m in re.finditer(re.escape(a), chunk)]
        if not hits:
            return True
        if not ev:
            return False
        pos = chunk.find(ev[:20])
        if pos < 0:
            return False
        return min(abs(pos - h) for h in hits) > 320

    old_ver = {}
    try:
        for s_, cl_, v_ in con.execute("select subject,claim,verified from extra_facts"):
            if v_:
                old_ver[(s_, (cl_ or "")[:40])] = v_
    except sqlite3.OperationalError:
        pass
    rows = []
    for p_ in (SRC, SRC2):
        if os.path.exists(p_):
            rows += [json.loads(l) for l in io.open(p_, encoding="utf-8")]
    alias_of = {}
    for n in names:
        alias_of.setdefault(names[n], set()).add(n)
    seen, out, drop = {}, 0, {"subject": 0, "meta": 0, "kind": 0, "dup": 0, "far": 0, "relation": 0}
    for r in rows:
        for f in (r.get("facts") or []):
            s = canon(norm_subject(f.get("subject", "")))
            if not s:
                drop["subject"] += 1
                continue
            claim = re.sub(r"\s+", " ", f.get("claim", "")).strip()
            if META.search(claim):
                drop["meta"] += 1
                continue
            rel = [w for w in REL_WORDS if w in claim]
            if rel and not any(w in f.get("evidence", "") for w in rel):
                drop["relation"] += 1
                continue
            if f.get("kind") in DROP_KINDS and len(claim) < 12:
                drop["kind"] += 1
                continue
            ch = chunk_of(r.get("path"), r.get("chunk", 0))
            if too_far(s, f.get("evidence", ""), ch, alias_of.get(s, {s})):
                drop["far"] += 1
                continue
            key = (s, claim[:40])
            item = {"subject": s, "kind": f.get("kind") or "setting", "claim": claim,
                    "evidence": f.get("evidence", ""), "ev_ok": 1 if f.get("ev_ok") else 0,
                    "tier": r.get("tier", 2), "work": r.get("work") or "",
                    "source": (r.get("title") or r.get("path") or "")[:80],
                    "model": "qwen3.5:4b",
                    "verified": old_ver.get((s, claim[:40]), "")}
            if key in seen:
                old = seen[key]
                if (item["tier"], -item["ev_ok"]) < (old["tier"], -old["ev_ok"]):
                    seen[key] = item
                drop["dup"] += 1
                continue
            seen[key] = item

    con.execute("DROP TABLE IF EXISTS extra_facts")
    con.execute("""CREATE TABLE extra_facts(
        id INTEGER PRIMARY KEY, subject TEXT, kind TEXT, claim TEXT, evidence TEXT,
        ev_ok INTEGER, tier INTEGER, work TEXT, source TEXT, model TEXT, verified TEXT DEFAULT '')""")
    con.executemany(
        "INSERT INTO extra_facts(subject,kind,claim,evidence,ev_ok,tier,work,source,model,verified) "
        "VALUES(:subject,:kind,:claim,:evidence,:ev_ok,:tier,:work,:source,:model,:verified)",
        list(seen.values()))
    con.execute("DROP TABLE IF EXISTS extra_fts")
    try:
        con.execute("CREATE VIRTUAL TABLE extra_fts USING fts5(claim, subject, "
                    "content='extra_facts', content_rowid='id', tokenize='trigram')")
        con.execute("INSERT INTO extra_fts(rowid,claim,subject) SELECT id,claim,subject FROM extra_facts")
    except sqlite3.OperationalError as e:
        print("FTS 建表失败:", e)
    con.commit()
    n = con.execute("select count(*) from extra_facts").fetchone()[0]
    subj = con.execute("select count(distinct subject) from extra_facts").fetchone()[0]
    print(f"extra_facts {n} 条，覆盖 {subj} 个主体；丢弃 {drop}")
    con.close()


if __name__ == "__main__":
    main()
