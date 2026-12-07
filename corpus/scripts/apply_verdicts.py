#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""apply_verdicts.py — 把 m7_verify.py 的复核结论回写到 extra_facts.verified。

为什么单独一个脚本：`build_db.py` 会**删库重建**（`os.remove(DB)`），
extra_facts 由 `m6_merge.py` 重建，复核结论只能在两者之后再灌回去。
verdicts 的持久真源是 `corpus/data/verify.jsonl`（断点续跑、跨重建不丢）。

用法（固定顺序）：
  python build_db.py && python m6_merge.py && python apply_verdicts.py
"""
from __future__ import annotations
import io, json, os, sqlite3, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB = os.path.join(DATA, "touhou.db")
VER = os.path.join(DATA, "verify.jsonl")


def main():
    if not os.path.exists(VER):
        print("没有 verify.jsonl，跳过")
        return
    best, order = {}, {"支持": 0, "无关": 1, "不支持": 2}
    for line in io.open(VER, encoding="utf-8"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        v = d.get("verdict")
        if v not in order:
            continue
        key = (d.get("subject", ""), (d.get("claim") or "")[:40])
        # 同一 (主语, 陈述) 出现多次时取最差判定，避免乐观覆盖
        if key not in best or order[v] > order[best[key]]:
            best[key] = v

    con = sqlite3.connect(DB)
    cols = [r[1] for r in con.execute("PRAGMA table_info(extra_facts)")]
    if "verified" not in cols:
        con.execute("ALTER TABLE extra_facts ADD COLUMN verified TEXT DEFAULT ''")
    got = set()
    for (subj, claim), v in best.items():
        if not subj or not claim:
            continue
        cur = con.execute(
            "UPDATE extra_facts SET verified=? WHERE subject=? AND claim LIKE ?",
            (v, subj, claim + "%"))
        if cur.rowcount:
            got.add((subj, claim))
    con.commit()
    stat = dict(con.execute("select verified, count(*) from extra_facts group by verified"))
    print(f"回写 {len(got)} 条；当前分布 {stat}")
    con.close()


if __name__ == "__main__":
    main()
