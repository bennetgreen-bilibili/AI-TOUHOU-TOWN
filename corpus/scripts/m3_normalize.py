# -*- coding: utf-8 -*-
"""M3a-2：对话说话人规范化（展开 {{模板}}、剥掉「？？？（X）」包装）+ 角色-对话索引。"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from mw import MW

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
PATH = os.path.join(DATA, "dialogues.jsonl")


def main():
    mw = MW()
    rows = [json.loads(l) for l in open(PATH, encoding="utf-8")]

    tpls = set()
    for r in rows:
        for s in r["sections"]:
            for t in s["turns"]:
                for m in re.findall(r"\{\{[^{}]*\}\}", t["speaker"]):
                    tpls.add(m)

    mapping = {}
    for tpl in sorted(tpls):
        try:
            j = mw.call(action="expandtemplates", text=tpl, prop="wikitext")
            mapping[tpl] = re.sub(r"<[^>]+>", "", j["expandtemplates"]["wikitext"]).strip()
        except Exception as e:
            print("FAIL", tpl, e)
            mapping[tpl] = tpl
    print(f"展开 {len(mapping)} 个说话人模板：")
    for k, v in list(mapping.items())[:12]:
        print(f"  {k} -> {v}")

    def norm(sp):
        s = sp
        for k, v in mapping.items():
            s = s.replace(k, v)
        s = re.sub(r"^(？+|？+)$", "", s).strip()
        m = re.match(r"^[？]+（(.+)）$", s)
        if m:
            s = m.group(1).strip()
        s = s.replace("[[", "").replace("]]", "").strip()
        return s

    idx = {}
    for r in rows:
        for s in r["sections"]:
            for t in s["turns"]:
                t["speaker_raw"] = t["speaker"]
                t["speaker"] = norm(t["speaker"])
                c = idx.setdefault(t["speaker"], {"total": 0, "works": {}})
                c["total"] += 1
                c["works"][str(r["work"])] = c["works"].get(str(r["work"]), 0) + 1

    with open(PATH, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(DATA, "dialogue-index.json"), "w", encoding="utf-8") as fh:
        json.dump(idx, fh, ensure_ascii=False, indent=1)

    total = sum(v["total"] for v in idx.values())
    print(f"\n角色 {len(idx)} 个 / 总句数 {total}")
    print("Top12:")
    for k, v in sorted(idx.items(), key=lambda x: -x[1]["total"])[:12]:
        ws = ",".join(sorted(v["works"], key=lambda z: float(z)))
        print(f"  {v['total']:5d}  {k:<14} {ws}")
    print(f"请求数: {mw.requests_made}")


if __name__ == "__main__":
    main()
