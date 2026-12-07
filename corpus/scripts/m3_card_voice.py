# -*- coding: utf-8 -*-
"""M3c：把对话语料挂到角色卡上（voice 字段）。

卡片的 fact 陈述大多以《求闻史纪》为第一出处，早期时点几乎是空的；
游戏对话是 TH06–TH20 唯一的「一手」来源，因此把每个角色在各作的
台词量 / 出现舞台 / 3 句样例挂进卡片，早期时点也有东西可渲染。
"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def main():
    cards = [json.loads(l) for l in open(os.path.join(DATA, "cards-all.jsonl"), encoding="utf-8")]
    dial = [json.loads(l) for l in open(os.path.join(DATA, "dialogues.jsonl"), encoding="utf-8")]

    def norm(n):
        n = re.sub(r"\s*\([^)]*\)", "", n or "")
        return re.sub(r"\s+", "", n)

    name2page = {}
    for c in cards:
        c["name_plain"] = norm(c["name"])
        for n in [c["name"], c["name_plain"]] + [a for a in c.get("aliases", []) if a]:
            if n:
                name2page.setdefault(norm(n), c["page"])

    voice = {}
    for r in dial:
        for s in r["sections"]:
            for t in s["turns"]:
                sp = norm(t["speaker"])
                page = name2page.get(sp)
                if page is None:
                    # 允许「蕾米莉亚·斯卡蕾特」vs「蕾米莉亚」这类前缀匹配
                    for n, p in name2page.items():
                        if n and len(n) >= 3 and (sp.startswith(n) or n.startswith(sp)):
                            page = p
                            break
                if page is None:
                    continue
                v = voice.setdefault(page, {}).setdefault(
                    str(int(r["work"])), {"lines": 0, "stages": [], "samples": []})
                v["lines"] += 1
                if s["stage"] not in v["stages"]:
                    v["stages"].append(s["stage"])
                if len(v["samples"]) < 3 and t["zh"]:
                    v["samples"].append({"stage": s["stage"], "zh": t["zh"], "ja": t["ja"]})

    hit = 0
    for c in cards:
        v = voice.get(c["page"], {})
        c["voice"] = v
        if v:
            hit += 1
    with open(os.path.join(DATA, "cards-all.jsonl"), "w", encoding="utf-8") as fh:
        for c in cards:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    total = sum(x["lines"] for v in voice.values() for x in v.values())
    print(f"卡片 {len(cards)} 张，其中 {hit} 张挂上了台词；覆盖句数 {total}")
    print(f"未挂上台词的角色: {[c['name'] for c in cards if not c['voice']][:12]}")
    l = voice.get("博丽灵梦", {})
    print("\n博丽灵梦 各作台词量:", {k: v["lines"] for k, v in sorted(l.items(), key=lambda x: float(x[0]))})
    print("TH06 样例:", l.get("6", {}).get("samples", [{}])[0].get("zh", "")[:40])


if __name__ == "__main__":
    main()
