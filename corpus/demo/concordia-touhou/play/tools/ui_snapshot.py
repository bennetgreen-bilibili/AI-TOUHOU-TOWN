# -*- coding: utf-8 -*-
"""play/tools/ui_snapshot.py — 三档地图宽度的界面快照

同一个种子下，把玩家放在三个代表性地点，取 tilemap/describe_state/surround_info
的纯文本输出，与 tests/golden/ui_*.txt 比较。界面宽度改动会在这里暴露。

    python play/tools/ui_snapshot.py            # 比较
    python play/tools/ui_snapshot.py --update   # 重新生成
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as world_mod  # noqa: E402

GOLDEN = os.path.join(PLAY, "tests", "golden")
CASES = [("博丽神社", "境内"), ("红魔馆", "大门"), ("人类村落", "广场")]
WIDTHS = (80, 100, 120)


def make_text(place, sub, width):
    w = world_mod.World(seed=17)
    w.set_player("博丽灵梦")
    a = w.actor("博丽灵梦")
    a["place"] = place
    a["sub"] = sub
    size = (w.d["places"][place]["subs"][sub] or {})
    a["xy"] = [size.get("w", 8) // 2, size.get("h", 6) // 2]

    def flat(x):
        return "\n".join(x) if isinstance(x, list) else str(x)

    return "\n".join(flat(x) for x in
                      (w.tilemap(width), w.describe_state(), w.surround_info(width)))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    args = ap.parse_args(argv)
    os.makedirs(GOLDEN, exist_ok=True)
    bad = 0
    for i, (place, sub) in enumerate(CASES):
        for width in WIDTHS:
            text = make_text(place, sub, width)
            path = os.path.join(GOLDEN, "ui_%d_%d.txt" % (i, width))
            if args.update or not os.path.exists(path):
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text + "\n")
                print("写入 %s（%s/%s %d 列）" % (os.path.basename(path), place, sub, width))
                continue
            with open(path, "r", encoding="utf-8", newline="\n") as f:
                old = f.read()
            if old == text + "\n":
                print("一致 %s（%s/%s %d 列）" % (os.path.basename(path), place, sub, width))
            else:
                bad += 1
                print("不一致 %s（%s/%s %d 列）" % (os.path.basename(path), place, sub, width))
                oldl, newl = old.splitlines(), (text + "\n").splitlines()
                for n, (x, y) in enumerate(zip(oldl, newl), 1):
                    if x != y:
                        print("  首个差异 行%d\n   旧: %r\n   新: %r" % (n, x, y))
                        break
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
