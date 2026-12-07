# -*- coding: utf-8 -*-
"""对仍然孤立的角色做「整页宽松扫描」，只输出候选供人工过审，不写回。"""
from __future__ import annotations

import io
import json
import os
import re

import m13b_relations_fill as B

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))

rel = json.load(io.open(os.path.join(DATA, "relations.json"), encoding="utf-8"))
deg = {e["a"] for e in rel["edges"]} | {e["b"] for e in rel["edges"]}
sched = json.load(io.open(os.path.join(HERE, "..", "demo", "concordia-touhou",
                                       "routines6.json"), encoding="utf-8"))
names = list(sched["characters"])
isolated = [n for n in names if n not in deg]
alias = B.load_alias()
all_names = sorted({alias.get(n, n) for n in names}, key=len, reverse=True)

pages = B.fetch_pages(isolated)
out = {}
for title, text in pages.items():
    me = alias.get(title, title)
    cand = []
    for sec, body in B.sections(B.clean_wiki(text)):
        if B.EXCLUDE.search(sec or ""):
            continue
        for s in re.split(r"(?<=[。！？])", body):
            s = s.strip()
            if not (8 <= len(s) <= 200):
                continue
            for nm in all_names:
                if nm == me or nm not in s:
                    continue
                i = s.find(nm)
                for kind, words in B.GROUPS:
                    if any(w in s and abs(s.find(w) - i) <= 40 for w in words):
                        cand.append({"sec": sec, "other": alias.get(nm, nm),
                                     "kind": kind, "quote": s[:150]})
                        break
                else:
                    continue
                break
    if cand:
        out[me] = cand[:8]

json.dump(out, io.open(os.path.join(DATA, "relations-candidates.json"), "w",
                       encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"仍有候选 {len(out)}/{len(isolated)}")
for me, cs in out.items():
    print(f"{me}: " + " | ".join(f"{c['other']}({c['kind']}) {c['quote'][:60]}" for c in cs[:3]))
