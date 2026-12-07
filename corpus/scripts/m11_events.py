# -*- coding: utf-8 -*-
"""从语料库里挖「可能发生的事」——事件候选生成器。

输入：touhou.db 的 extra_facts（1,306 条，来自设定集/漫画的抽取陈述）
过滤：事件词 + 地点可识别 + 长度合适 + 复核不是「不支持」
输出：events-candidates.json（候选，带分数与出处，供人工过审）

用法：
  python m11_events.py                 # 生成候选
  python m11_events.py --limit 60      # 只看前 60
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))
DB = os.path.join(DATA, "touhou.db")

KW = {
    "异变": (r"异变", 3),
    "祭典": (r"祭典|庙会|例大祭|节分|庆典|祭り", 3),
    "宴会": (r"宴会|酒宴|聚会|宴", 3),
    "骚动": (r"骚动|骚乱|混乱|袭击|战争|骚灵", 2),
    "活动": (r"举办|举行|召开|开办|开张|开幕", 2),
    "来访": (r"来访|到访|拜访|现身|出现", 1),
}
SLOT_HINT = {
    "异变": "夜晚",
    "宴会": "夜晚",
    "祭典": "午后",
    "骚动": "上午",
}
NOISE = re.compile(r"游戏|符卡|弹幕|自机|关卡|难度|发售|杂志|单行本|插画|声优|销量|"
                   r"设定|资料|页面|翻译|版本|发售日|PV|动画|歌曲|曲名|专辑|"
                   r"是.{0,12}(巫女|女仆|妖怪|人类|角色|人物)$|擅长|的能力")
# 必须是「发生了什么事」的动词，纯身份描述（「是负责治退妖怪的巫女」）不算事件
ACTION = re.compile(r"举办|举行|召开|开办|开张|开幕|发生|引发|爆发|引起|出现|复活|醒来|"
                    r"袭击|卷入|参加|参与|前往|来到|闯入|逃走|出逃|封印|解封|倒塌|"
                    r"开起|办起|张罗|来袭|降临|停止|兴起")


def kinds_of(claim: str):
    hits = []
    for kind, (pat, score) in KW.items():
        if re.search(pat, claim):
            hits.append((kind, score))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=os.path.join(DATA, "events-candidates.json"))
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    locs = [r[0] for r in con.execute("SELECT name FROM locations")]
    chars = [r[0] for r in con.execute("SELECT name FROM characters")]
    rows = list(con.execute(
        "SELECT subject, claim, tier, work, verified, source FROM extra_facts "
        "WHERE verified <> '不支持' AND length(claim) BETWEEN 10 AND 70"))
    con.close()

    cands, seen = [], set()
    for subject, claim, tier, work, verified, source in rows:
        if NOISE.search(claim):
            continue
        kinds = kinds_of(claim)
        if not kinds or not ACTION.search(claim):
            continue
        kind, kscore = max(kinds, key=lambda x: x[1])

        # 地点：先看主语是不是地点，再看陈述里出现的真地名
        place = subject if subject in locs else ""
        if not place:
            hits = [n for n in locs if n in claim]
            if hits:
                place = max(hits, key=len)
        if not place:
            continue

        # 吸引谁：陈述里出现的角色 + 主语若是角色
        attract = [c for c in chars if c in claim][:6]
        if subject in chars and subject not in attract:
            attract.insert(0, subject)

        key = (claim[:24], place)
        if key in seen:
            continue
        seen.add(key)

        score = kscore + (2 if verified == "支持" else 0) + (1 if tier == 1 else 0) \
            + (1 if attract else 0) + min(len(claim) / 30, 1) - (2 if place == "幻想乡" else 0)
        cands.append({
            "name": f"{place}·{kind}",
            "place": place,
            "slot": SLOT_HINT.get(kind, "午后"),
            "kind": kind,
            "text": claim,
            "attract": attract,
            "subject": subject,
            "work": work,
            "tier": tier,
            "verified": verified,
            "score": round(score, 1),
            "source": f"自动挖掘：{work}",
        })

    cands.sort(key=lambda c: -c["score"])
    if args.limit:
        cands = cands[:args.limit]
    json.dump(cands, open(args.out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(f"候选 {len(cands)} 条 -> {args.out}")
    for c in cands[:15]:
        print(f"  [{c['score']}] {c['place']}/{c['kind']}/{c['slot']}  {c['text'][:40]}  "
              f"吸引={c['attract'][:3]}")


if __name__ == "__main__":
    main()
