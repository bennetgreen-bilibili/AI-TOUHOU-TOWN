# -*- coding: utf-8 -*-
"""play/tools/golden.py — 7 天零输入黄金基线

同一个种子（默认 17）推进 7×96 次 advance(15)，导出归一化世界快照，
和 tests/golden/world_7d.json 比较。任何状态差异都会逐字段报出来。

    python play/tools/golden.py            # 比较
    python play/tools/golden.py --update   # 重新生成基线
"""
import argparse
import difflib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as world_mod  # noqa: E402

GOLDEN = os.path.join(PLAY, "tests", "golden", "world_7d.json")
KEYS = ("place", "sub", "awake", "body", "spirit", "mood", "drunk", "satiety", "bun")


def snapshot(w):
    d = w.d
    actors = {}
    for name, a in d["actors"].items():
        row = {k: a.get(k) for k in KEYS}
        row["items"] = len(a.get("items") or [])
        actors[name] = row
    objects = {}
    for key, o in d["objects"].items():
        objects[key] = {"place": o.get("place"), "sub": o.get("sub"),
                        "state": o.get("state") or {}}
    facts = d.get("facts") or []
    kinds = {}
    for f in facts:
        kinds[f.get("kind", "?")] = kinds.get(f.get("kind", "?"), 0) + 1
    return {
        "minutes": d["clock"]["minutes"],
        "actors": actors,
        "objects": objects,
        "pairs": d.get("pairs") or {},
        "travel": d.get("travel") or {},
        "feuds": d.get("feuds") or {},
        "visits": len(d.get("visits") or []),
        "log_n": len(w.log),
        "facts": {
            "n": len(facts),
            "kinds": kinds,
            "tail": [{"k": f.get("kind"), "t": (f.get("text") or "")[:40]}
                     for f in facts[-20:]],
        },
    }


def build(seed=17, days=7):
    w = world_mod.World(seed=seed)
    w.set_player("博丽灵梦")
    for _ in range(days * 96):
        w.advance(15)
    return snapshot(w)


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def diff_text(a, b, limit=40):
    old = json.dumps(a, ensure_ascii=False, sort_keys=True, indent=1).splitlines()
    new = json.dumps(b, ensure_ascii=False, sort_keys=True, indent=1).splitlines()
    out = list(difflib.unified_diff(old, new, "golden", "now", lineterm="", n=1))
    return "\n".join(out[:limit])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--seed", type=int, default=17)
    args = ap.parse_args(argv)
    now = build(seed=args.seed)
    if args.update or not os.path.exists(GOLDEN):
        os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
        with open(GOLDEN, "w", encoding="utf-8") as f:
            json.dump(now, f, ensure_ascii=False, sort_keys=True, indent=1)
        print("黄金基线已写入：%s" % GOLDEN)
        return 0
    with open(GOLDEN, "r", encoding="utf-8") as f:
        old = json.load(f)
    if canon(old) == canon(now):
        print("黄金基线一致（%d 分钟，%d 人物，%d 物体）" % (
            now["minutes"], len(now["actors"]), len(now["objects"])))
        return 0
    print("黄金基线不一致：")
    print(diff_text(old, now))
    return 1


if __name__ == "__main__":
    sys.exit(main())
