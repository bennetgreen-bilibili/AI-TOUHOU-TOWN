# -*- coding: utf-8 -*-
"""把 corpus/local/ 下的本地资料入库。支持 md / txt / json / jsonl / csv / tsv。

幂等：按文件内容 sha1 去重，重复运行只会更新元数据。
可选的 YAML-ish 头：
    ---
    title: xxx
    kind: 规则
    work: 6
    tags: a, b
    ---
"""
import csv
import hashlib
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL = os.path.join(ROOT, "local")
OUT = os.path.join(ROOT, "data", "local.jsonl")
EXTS = {".md", ".txt", ".json", ".jsonl", ".csv", ".tsv"}


def parse_front(text):
    meta = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            head = text[3:end]
            for line in head.split("\n"):
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            text = text[end + 4:].lstrip("\n")
    return meta, text


def read_file(path):
    ext = os.path.splitext(path)[1].lower()
    raw = open(path, "rb").read()
    sha = hashlib.sha1(raw).hexdigest()
    if ext in (".md", ".txt"):
        text = raw.decode("utf-8", errors="replace")
        meta, text = parse_front(text)
        return meta, text, sha
    if ext in (".json", ".jsonl"):
        text = raw.decode("utf-8", errors="replace")
        try:
            if ext == ".jsonl":
                items = [json.loads(l) for l in text.splitlines() if l.strip()]
            else:
                items = json.loads(text)
            return {}, json.dumps(items, ensure_ascii=False, indent=1), sha
        except Exception:
            return {}, text, sha
    if ext in (".csv", ".tsv"):
        text = raw.decode("utf-8-sig", errors="replace")
        delim = "," if ext == ".csv" else "\t"
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
        return {}, json.dumps(rows[:5000], ensure_ascii=False), sha
    return {}, "", sha


def main():
    if not os.path.isdir(LOCAL):
        print(f"目录不存在: {LOCAL}")
        return

    existing = {}
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            if line.strip():
                r = json.loads(line)
                existing[r["sha1"]] = r

    recs, files, chars = [], 0, 0
    for dirpath, _, names in os.walk(LOCAL):
        for n in sorted(names):
            ext = os.path.splitext(n)[1].lower()
            if ext not in EXTS:
                continue
            if n.lower() == "readme.md":
                continue
            path = os.path.join(dirpath, n)
            rel = os.path.relpath(path, LOCAL).replace("\\", "/")
            meta, text, sha = read_file(path)
            if sha in existing:
                rec = existing[sha]
                rec["source"] = rel
                rec["meta"] = meta
                recs.append(rec)
                files += 1
                continue
            recs.append({
                "source": rel,
                "title": meta.get("title") or os.path.splitext(n)[0],
                "kind": meta.get("kind", "普通"),
                "work": meta.get("work"),
                "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
                "ext": ext.lstrip("."),
                "chars": len(text),
                "sha1": sha,
                "text": text,
            })
            files += 1
            chars += len(text)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        for r in recs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    new = [r for r in recs if r["sha1"] not in existing]
    print(f"本地资料: {files} 个文件，新增 {len(new)}，总字符 {sum(r['chars'] for r in recs):,}")
    for r in recs[:20]:
        print(f"  [{r['kind']}] {r['title'][:30]:<32} {r['chars']:>8,} 字  {r['source']}")
    print(f"\n→ {OUT}")


if __name__ == "__main__":
    main()
