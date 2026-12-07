# -*- coding: utf-8 -*-
"""孤立角色：在所有角色的条目里找「同句共现 + 关系词」，补边。"""
from __future__ import annotations

import io
import json
import os
import re

import m13b_relations_fill as B

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))
REL = os.path.join(DATA, "relations.json")

B.GROUPS.insert(5, ("friend", ["同居", "合称", "共同行动", "伙伴", "搭档", "一起玩"]))

rel = json.load(io.open(REL, encoding="utf-8"))
deg = {e["a"] for e in rel["edges"]} | {e["b"] for e in rel["edges"]}
sched = json.load(io.open(os.path.join(HERE, "..", "demo", "concordia-touhou",
                                       "routines6.json"), encoding="utf-8"))
names = list(sched["characters"])
alias = B.load_alias()
isolated = [n for n in names if n not in deg]
print("孤立", len(isolated), isolated)

pages = B.fetch_pages(names)
print("pagetext", len(pages))

added = {}
for me in isolated:
    canon = alias.get(me, me)
    hits = []
    for page, txt in pages.items():
        owner = alias.get(page, page)
        if owner == canon or page == me:
            continue
        for sec, body in B.sections(B.clean_wiki(txt)):
            if B.EXCLUDE.search(sec or ""):
                continue
            for s in re.split(r"(?<=[。！？])", body):
                s = s.strip()
                if not (8 <= len(s) <= 160) or me not in s:
                    continue
                i = s.find(me)
                for kind, words in B.GROUPS:
                    w = next((w for w in words if w in s and abs(s.find(w) - i) <= 40), None)
                    if w:
                        hits.append({"other": owner, "kind": kind, "quote": s[:150],
                                     "page": page, "word": w})
                        break
    if hits:
        # 每个对方取第一条
        seen, keep = set(), []
        for h in hits:
            if h["other"] in seen:
                continue
            seen.add(h["other"])
            keep.append(h)
        added[me] = keep[:4]
        print(f"  {me}: " + " | ".join(f"{h['other']}({h['kind']}/{h['word']})" for h in keep[:4]))

for me, hits in added.items():
    for h in hits:
        pair = tuple(sorted((alias.get(me, me), h["other"])))
        rel["edges"].append({"a": pair[0], "b": pair[1], "strength": 8,
                             "adjacent": 0, "co": 0, "ab": 0, "ba": 0,
                             "works": [], "source": "thbwiki-co"})
        rel["labels"].append({"a": alias.get(me, me), "b": h["other"], "kind": h["kind"],
                              "claim": h["quote"], "source": f"THBWiki:{h['page']}"})

json.dump(added, io.open(os.path.join(DATA, "relations-comention.json"), "w",
                         encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(rel, io.open(REL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
has = {e["a"] for e in rel["edges"]} | {e["b"] for e in rel["edges"]}
still = [n for n in isolated if n not in has]
print(f"补到 {len(added)} 人｜仍孤立 {len(still)}：{still}")
print(f"边 {len(rel['edges'])} 标签 {len(rel['labels'])}")
