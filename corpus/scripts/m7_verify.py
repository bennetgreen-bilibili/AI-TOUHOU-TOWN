#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m7_verify.py — 用 9B 模型逐条复核已入库的设定陈述。

做法：从 extracted.jsonl 找回每条陈述所在的原块，把「块 + 主语 + 陈述」一起给 9B，
让它只回答 支持 / 不支持 / 无关，结果写 data/verify.jsonl（可断点续跑）。
不直接改库：复核完用 --apply 把 不支持 的标低信任（ev_ok=0）并写 verified 列。
"""
from __future__ import annotations
import argparse, hashlib, io, json, os, re, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor
from urllib import request as urlreq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m6_extract as M

OUT = os.path.join(DATA, "verify.jsonl")
SYS = ("你是严格的资料校对员。给你一段原文片段和一条关于某个角色的陈述，"
       "判断片段是否明确支持这条陈述。只回答三个词之一：支持 / 不支持 / 无关。"
       "不要解释，不要补充常识；片段没写到就算无关。")

CHUNK_CACHE = {}


def chunk_of(doc, idx):
    k = (doc["path"], idx)
    if k not in CHUNK_CACHE:
        chunks = M.split_chunks(doc.get("text") or "")
        CHUNK_CACHE[k] = chunks[idx] if idx < len(chunks) else ""
    return CHUNK_CACHE[k]


def ask(model, chunk, subject, claim):
    prompt = f"片段：\n{chunk[:1800]}\n\n陈述：{claim}\n关于：{subject}\n"
    body = json.dumps({
        "model": model, "stream": False, "think": False,
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 8},
        "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": prompt}],
    }).encode()
    req = urlreq.Request(M.OLLAMA + "/api/chat", data=body,
                         headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urlreq.urlopen(req, timeout=600) as r:
        d = json.loads(r.read())
    msg = d.get("message") or {}
    txt = (msg.get("content") or msg.get("thinking") or "").strip()
    return txt[:12], time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3.5:9b")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    con = sqlite3.connect(M.DB)
    cols = [r[1] for r in con.execute("PRAGMA table_info(extra_facts)")]
    if "verified" not in cols:
        con.execute("ALTER TABLE extra_facts ADD COLUMN verified TEXT DEFAULT ''")
        con.commit()
    keep = {(r[0], r[1]) for r in con.execute("SELECT subject, claim FROM extra_facts")}
    done_ver = {(r[0], r[1]) for r in con.execute(
        "SELECT subject, claim FROM extra_facts WHERE COALESCE(verified,'') <> ''")}

    docs = {}
    for ext_name in ("external.jsonl", "external-manga.jsonl"):
        p_ = os.path.join(DATA, ext_name)
        if os.path.exists(p_):
            docs.update({d["path"]: d for d in
                         (json.loads(l) for l in io.open(p_, encoding="utf-8"))})
    rows = []
    for ex_name in ("extracted.jsonl", "extracted-manga.jsonl"):
        p_ = os.path.join(DATA, ex_name)
        if os.path.exists(p_):
            rows += [json.loads(l) for l in io.open(p_, encoding="utf-8")]
    tasks, seen = [], set()
    for r in rows:
        for f in (r.get("facts") or []):
            s = re.sub(r"\s+", " ", f.get("claim", "")).strip()
            if not s or s[:40] in seen:
                continue
            # 只复核已入库的（用 claim 前缀匹配）
            hit = [x for x in keep if x[1].startswith(s[:40])]
            if not hit:
                continue
            if hit[0] in done_ver:
                continue
            seen.add(s[:40])
            tasks.append((r, f, hit[0]))

    done = set()
    if os.path.exists(OUT):
        for line in io.open(OUT, encoding="utf-8"):
            try:
                done.add(json.loads(line)["key"])
            except Exception:
                pass
    todo = [t for t in tasks if hashlib.sha1((t[2][0] + "|" + t[1]["claim"]).encode()).hexdigest()[:16] not in done]
    if a.limit:
        todo = todo[:a.limit]
    print(f"待复核 {len(tasks)}，本次 {len(todo)}，模型 {a.model}", flush=True)

    def run(t):
        r, f, (subj, claim) = t
        key = hashlib.sha1((subj + "|" + claim).encode()).hexdigest()[:16]
        ch = chunk_of(docs[r["path"]], r.get("chunk", 0))
        try:
            verdict, secs = ask(a.model, ch, subj, claim)
        except Exception as e:
            verdict, secs = "ERROR:" + repr(e)[:60], 0
        return {"key": key, "subject": subj, "claim": claim, "verdict": verdict,
                "secs": round(secs, 1), "source": r.get("title") or r.get("path")}

    stat = {"支持": 0, "不支持": 0, "无关": 0, "其他": 0}
    t0 = time.time()
    with io.open(OUT, "a", encoding="utf-8") as fo, ThreadPoolExecutor(a.workers) as ex:
        for i, res in enumerate(ex.map(run, todo), 1):
            fo.write(json.dumps(res, ensure_ascii=False) + "\n"); fo.flush()
            stat[res["verdict"] if res["verdict"] in stat else "其他"] += 1
            if i % 10 == 0:
                print(f"  {i}/{len(todo)} {stat} {(time.time()-t0)/i:.1f}s", flush=True)
    print("完成", stat, f"{time.time()-t0:.0f}s", flush=True)

    if a.apply:
        n = 0
        for line in io.open(OUT, encoding="utf-8"):
            d = json.loads(line)
            v = d["verdict"]
            label = "支持" if v == "支持" else ("不支持" if v == "不支持" else "无关")
            cur = con.execute("UPDATE extra_facts SET verified=? WHERE subject=? AND claim LIKE ?",
                              (label, d["subject"], d["claim"][:40] + "%"))
            n += cur.rowcount
        con.commit()
        print(f"已回写 verified {n} 行", flush=True)
        for v, c in con.execute("SELECT verified, COUNT(*) FROM extra_facts GROUP BY verified"):
            print(f"  {v or '(空)'}: {c}")


if __name__ == "__main__":
    main()
