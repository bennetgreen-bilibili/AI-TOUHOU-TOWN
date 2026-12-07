# -*- coding: utf-8 -*-
"""把「太孤立 + 没有台词」的角色标成 NPC。

判据（写在 npc.json 里可复查）：
  isolated   —— relations.json 里没有任何边；
  no-voice   —— cards-all.jsonl 的 voice 为空（正作/格斗作里没说过一句台词）；
  minor      —— 边数 <= 3。
规则：isolated，或 (no-voice 且 minor)。
"""
from __future__ import annotations

import collections
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.abspath(os.path.join(HERE, ".."))
DATA = os.path.join(CORPUS, "data")
DEMO = os.path.join(CORPUS, "demo", "concordia-touhou")
OUT = os.path.join(DATA, "npc.json")
ROUTINES = os.path.join(DEMO, "routines6.json")

rel = json.load(io.open(os.path.join(DATA, "relations.json"), encoding="utf-8"))
deg = collections.Counter()
for e in rel["edges"]:
    deg[e["a"]] += 1
    deg[e["b"]] += 1

cards = {}
for line in io.open(os.path.join(DATA, "cards-all.jsonl"), encoding="utf-8"):
    c = json.loads(line)
    cards[c["name"]] = c

sch = json.load(io.open(ROUTINES, encoding="utf-8"))
out = {}
for name, ch in sch["characters"].items():
    c = cards.get(name, {})
    lines = sum(v.get("lines", 0) for v in (c.get("voice") or {}).values())
    d = deg.get(name, 0)
    reasons = []
    if d == 0:
        reasons.append("isolated")
    if lines == 0 and d <= 3:
        reasons.append("no-voice-minor")
    if reasons:
        out[name] = {"degree": d, "lines": lines, "reasons": reasons,
                     "race": c.get("race_text", ""), "debut": c.get("debut_work", "")}

for name, ch in sch["characters"].items():
    if name in out:
        ch["role"] = "npc"
        ch["npc_reason"] = "+".join(out[name]["reasons"])
        # NPC 的日程压缩成两段：白天在常态地点，晚上回家
        work = ch.get("work") or ch.get("home") or "人类村落"
        home = ch.get("home") or work
        ch["plan"] = [
            {"start": "08:00", "end": "18:00", "place": work, "act": "按部就班地打理自己的事"},
            {"start": "18:00", "end": ch["sleep"][1], "place": home, "act": "回住处待着"},
        ]
    else:
        ch["role"] = "agent"
        ch.pop("npc_reason", None)

json.dump(out, io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(sch, io.open(ROUTINES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"NPC {len(out)} / {len(sch['characters'])}")
for n, v in sorted(out.items(), key=lambda kv: -kv[1]["degree"]):
    print(f"  {n:16s} 边{v['degree']:2d} 台词{v['lines']:4d} {v['reasons']}")
