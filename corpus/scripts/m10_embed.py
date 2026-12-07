#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m10_embed.py — 把语料库向量化，做语义检索（全部本地，bge-m3）。

为什么要单独一个库：`touhou.db` 每次 `build_db.py` 都删库重建，向量表放进去会被冲掉；
所以向量单独存 `corpus/data/vectors.db`（只追加、按 kind+ref 去重）。

收录四类文本（一条一个向量）：
  card  139 张角色卡的摘要（种族/职业/能力/一句话描述/前三条设定）——「这个角色是谁」
  loc    92 个地点的摘要 ——「这地方在哪、谁管」
  fact 1,308 条设定陈述（来自设定集/小说/漫画，含 tier 与主语）——「设定细节」
  line 23,148 句台词（中文，缺中文用日文）——「谁在什么场合说过什么」
  doc   外部出版物正文切块（小说/访谈/漫画转写）——「原文在哪」

模型：`bge-m3`（1024 维，中文强，Ollama 官方库）。32 条/批，约 12 条/s；全量约 30–40 分钟。

用法：
  python m10_embed.py build                 # 全量（断点续跑，已入向量库的跳过）
  python m10_embed.py build --kind fact     # 只向量化某一类
  python m10_embed.py query "谁最擅长做饭" -k 8
  python m10_embed.py query "红魔馆在哪" --kind loc
"""
from __future__ import annotations
import argparse, json, os, re, sqlite3, struct, sys, time
from urllib import request as urlreq

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB = os.path.join(DATA, "touhou.db")
VDB = os.path.join(DATA, "vectors.db")
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3")
BATCH = 32
DOC_CHUNK = 1200
DOC_OVERLAP = 120


# ---------- 向量服务 ----------
def get_embeddings(texts):
    body = json.dumps({"model": EMBED_MODEL, "input": texts,
                       "keep_alive": "30m"}).encode()
    req = urlreq.Request(OLLAMA + "/api/embed", data=body,
                         headers={"Content-Type": "application/json"})
    last = None
    for _ in range(3):
        try:
            with urlreq.urlopen(req, timeout=600) as r:
                d = json.loads(r.read())
            return [np.asarray(v, dtype=np.float32) for v in d["embeddings"]]
        except Exception as e:      # 首次加载模型可能超时，重试
            last = e
            time.sleep(3)
    raise RuntimeError(f"embed 失败: {last}")


def pack(v):
    v = v / (np.linalg.norm(v) + 1e-9)          # 预先归一化，检索时只做点积
    return v.astype(np.float32).tobytes()


def unpack(b):
    return np.frombuffer(b, dtype=np.float32)


# ---------- 语料 ----------
def _flat(v):
    """card_json 里的字段常是 [{text, works}] 或裸字符串，统一成纯文本。"""
    if not v:
        return ""
    if isinstance(v, str):
        s = v.strip()
        if s[:1] in "[{":
            try:
                return _flat(json.loads(s))
            except Exception:
                return s
        return s
    out = []
    if isinstance(v, list):
        for x in v:
            if isinstance(x, dict):
                t = (x.get("text") or "").strip()
                if t:
                    out.append(t)
            elif x:
                out.append(str(x))
    elif isinstance(v, dict):
        out.append(str(v.get("text") or ""))
    return "；".join(dict.fromkeys([x for x in out if x]))


def split_chunks(text, size=DOC_CHUNK, overlap=DOC_OVERLAP):
    text = re.sub(r"[ \t]+", " ", text or "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        if i + size >= len(text):
            break
        i += size - overlap
    return out


def collect(con):
    """产出 (kind, ref, text, meta)。"""
    # 1) 角色卡（characters 没有数字 id，用 page 作主键）
    for row in con.execute("select page,name,race,job,card_json from characters order by page"):
        d = dict(zip(["id", "name", "race", "job", "card_json"], row))
        try:
            card = json.loads(d.get("card_json") or "{}")
        except Exception:
            card = {}
        bits = [f"角色：{d['name']}"]
        race = _flat(d.get("race"))
        job = _flat(d.get("job"))
        if race:
            bits.append(f"种族：{race}")
        if job:
            bits.append(f"职业：{job}")
        if card.get("desc"):
            bits.append("描述：" + str(card["desc"]))
        ab = _flat(card.get("ability"))
        if ab:
            bits.append(f"能力：{ab}")
        for f in (card.get("facts") or [])[:4]:
            t = f.get("text") if isinstance(f, dict) else str(f)
            t = re.sub(r"^⟪由上文推断⟫", "", t or "")
            if t:
                bits.append(t)
        yield ("card", d["id"], "。".join(bits), {"name": d["name"]})

    # 2) 地点（无 description 字段，用 json 里的描述与关联）
    for r in con.execute("select page,name,category,located,json from locations order by page"):
        try:
            j = json.loads(r["json"] or "{}")
        except Exception:
            j = {}
        t = f"地点：{r['name']}。"
        if r["category"]:
            t += f"分类：{r['category']}。"
        if r["located"]:
            t += f"所在：{r['located']}。"
        if j.get("desc"):
            t += str(j["desc"])
        if j.get("related"):
            t += "。相关：" + str(j["related"])[:200]
        yield ("loc", r["page"], t[:1200], {"name": r["name"]})

    # 3) 设定陈述
    for r in con.execute("select id,subject,kind,claim,source from extra_facts order by id"):
        yield ("fact", r["id"], f"{r['subject']}：{r['claim']}",
               {"subject": r["subject"], "tier_kind": r["kind"], "source": r["source"]})

    # 4) 台词
    for r in con.execute("select id,work_name,speaker,stage,zh,ja from dialogue_lines order by id"):
        txt = (r["zh"] or "").strip()
        if len(re.sub(r"\s", "", txt)) < 4:
            txt = (r["ja"] or "").strip()
        if len(re.sub(r"\s", "", txt)) < 4:
            continue
        yield ("line", r["id"], txt,
               {"work": r["work_name"], "speaker": r["speaker"], "stage": r["stage"]})

    # 5) 出版物正文（含漫画转写）
    for r in con.execute("select id,work,title,text from external_docs where chars>0 order by id"):
        for i, ch in enumerate(split_chunks(r["text"])):
            yield ("doc", r["id"] * 1000 + i, ch,
                   {"work": r["work"], "title": r["title"], "chunk": i})


# ---------- build ----------
def build(kinds, limit):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    v = sqlite3.connect(VDB)
    v.execute("""CREATE TABLE IF NOT EXISTS vec(
        kind TEXT, ref INTEGER, text TEXT, meta TEXT, v BLOB,
        PRIMARY KEY(kind, ref))""")
    v.commit()
    have = {(k, r) for k, r in v.execute("select kind, ref from vec")}
    print(f"已有向量 {len(have)} 条", flush=True)

    buf, meta_buf, n = [], [], 0
    t0 = time.time()
    def flush():
        nonlocal buf, meta_buf
        if not buf:
            return
        vecs = get_embeddings(buf)
        v.executemany("insert or replace into vec(kind,ref,text,meta,v) values(?,?,?,?,?)",
                      [(k, r, t, json.dumps(m, ensure_ascii=False), pack(x))
                       for (k, r, t, m), x in zip(meta_buf, vecs)])
        v.commit()
        buf, meta_buf = [], []

    for kind, ref, text, meta in collect(con):
        if kinds and kind not in kinds:
            continue
        if (kind, ref) in have:
            continue
        buf.append(text[:2000])
        meta_buf.append((kind, ref, text[:2000], meta))
        n += 1
        if len(buf) >= BATCH:
            flush()
            if n % 512 == 0:
                print(f"  {n} 条  {n/(time.time()-t0):.1f} 条/s", flush=True)
        if limit and n >= limit:
            break
    flush()
    total = v.execute("select count(*) from vec").fetchone()[0]
    print(f"本次写入 {n} 条，累计 {total} 条，用时 {time.time()-t0:.0f}s", flush=True)


# ---------- query ----------
def search(q, k=8, kinds=None):
    """返回 [(score, kind, ref, text, meta), ...]，给 query.py 等程序用。"""
    v = sqlite3.connect(VDB)
    where, args = "", []
    if kinds:
        where = " where kind in (%s)" % ",".join("?" * len(kinds))
        args = list(kinds)
    rows = v.execute("select kind,ref,text,meta,v from vec" + where, args).fetchall()
    if not rows:
        return []
    qv = get_embeddings([q])[0]
    qv = qv / (np.linalg.norm(qv) + 1e-9)
    M = np.vstack([unpack(r[4]) for r in rows])
    sims = M @ qv
    idx = np.argsort(-sims)[:k]
    out = []
    for i in idx:
        out.append((float(sims[i]), rows[i][0], rows[i][1], rows[i][2],
                    json.loads(rows[i][3] or "{}")))
    return out


def query(q, k=8, kinds=None):
    rows = search(q, k, kinds)
    if not rows:
        print("向量库是空的，先跑 build")
        return
    print(f"查询：{q}（返回 {len(rows)} 条）\n")
    for sim, kind, ref, text, m in rows:
        tag = {"card": "角色", "loc": "地点", "fact": "设定", "line": "台词", "doc": "原文"}[kind]
        if kind == "line":
            head = f"{m.get('work','')}｜{m.get('speaker','')}"
        elif kind == "fact":
            head = m.get("subject", "")
        elif kind == "doc":
            head = f"{m.get('work','')}｜{m.get('title','')}"
        else:
            head = m.get("name", "")
        print(f"{sim:.3f} [{tag}] {head}")
        print(f"      {text[:110].replace(chr(10), ' ')}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "query"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--kind", action="append", default=None)
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "build":
        build(set(a.kind) if a.kind else None, a.limit)
    else:
        query(a.arg, a.k, set(a.kind) if a.kind else None)


if __name__ == "__main__":
    main()
