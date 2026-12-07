# -*- coding: utf-8 -*-
"""M5：存在 / 登场语义修正 + 居所推断。

用户口径（m00394）：
- 求闻史纪等设定集不参与时间线截断；
- 后作才登场的角色，在前作时间点**已经存在**，只是「尚未登场」；
- 小镇要能模拟这些角色的行为。

因此：
- exists_from = 6（小镇开局时点，全员已存在；旧作角色同样视为存在）
- debut 只表示「首次在正作中登场」，用于剧情/登场判断，不再用于隐藏设定
- residence 从地点的「相关角色」字段反推，给未登场角色一个合理落脚点
"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def norm(n):
    n = re.sub(r"\s*\([^)]*\)", "", n or "")
    return re.sub(r"\s+", "", n)


def match_residence(card, locs):
    names = [norm(card["name"])] + [norm(a) for a in card.get("aliases", []) if a]
    names = [n for n in dict.fromkeys(names) if n and len(n) >= 2]
    keys = []
    for nm in names:
        keys.append(nm)
        for k in range(min(8, len(nm)), 2, -1):
            keys.append(nm[:k])
    keys = list(dict.fromkeys(keys))
    hits = []
    for loc in locs:
        rel = loc.get("related", "") or ""
        for nm in keys:
            idx = rel.find(nm)
            if idx < 0:
                continue
            tail = rel[idx + len(nm): idx + len(nm) + 40]
            m = re.match(r"^\s*（([^）]*)）", tail)
            role = m.group(1) if m else ""
            disp = re.split(r"[\s（(]", loc["name"])[0]
            if disp.startswith("ruby") or not disp:
                continue
            hits.append({"loc": disp, "role": role,
                         "debut": loc.get("debut"), "specific": len(loc["name"])})
            break
    seen = set()
    uniq = []
    for h in hits:
        if h["loc"] in seen:
            continue
        seen.add(h["loc"])
        uniq.append(h)
    hits = uniq
    hits.sort(key=lambda h: (h["role"] == "", -h["specific"]))
    return hits


def main():
    cards = [json.loads(l) for l in open(os.path.join(DATA, "cards-all.jsonl"), encoding="utf-8")]
    locs = [json.loads(l) for l in open(os.path.join(DATA, "locations.jsonl"), encoding="utf-8")]
    works = json.load(open(os.path.join(DATA, "works.json"), encoding="utf-8"))
    seq2name = {w["seq"]: w["title"] for w in works["all"] if w["seq"]}

    no_res = []
    for c in cards:
        c["exists_from"] = 6
        d = c.get("debut")
        c["debut_work"] = ("旧作" if d == 0 else seq2name.get(d, "")) if d is not None else ""
        res = match_residence(c, locs)
        c["residence"] = res[:3]
        if not res:
            no_res.append(c["name"])

    with open(os.path.join(DATA, "cards-all.jsonl"), "w", encoding="utf-8") as fh:
        for c in cards:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    print(f"卡片 {len(cards)} 张，推断出居所 {sum(1 for c in cards if c['residence'])} 张")
    print(f"无居所 {len(no_res)}: {no_res[:15]}")
    print("\n示例：")
    for nm in ("蕾米莉亚", "帕秋莉", "十六夜咲夜", "博丽灵梦", "古明地觉", "磐永阿梨夜"):
        c = next((x for x in cards if x["name"].startswith(nm)), None)
        if c:
            print(f"  {c['name']:<12} debut={c['debut_work'] or c['debut']:<10} "
                  f"居所={[(r['loc'], r['role'][:12]) for r in c['residence']]}")

    # 各时点「未登场但存在」的角色数
    print("\n各时点未登场角色数：")
    for wk in (6, 10, 14, 17, 20):
        n = sum(1 for c in cards if c["debut"] is not None and c["debut"] > wk)
        print(f"  TH{wk:02d}: {n} 名存在但尚未登场")


if __name__ == "__main__":
    main()
