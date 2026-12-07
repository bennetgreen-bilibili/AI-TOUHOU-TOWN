# -*- coding: utf-8 -*-
"""对比两条动作日志的「重复率 / 信息密度」。

用法:
    python analyze_actions.py town5-1d.log town5-2d-phrases.log

只看形如 `[08:15·博丽神社] 博丽灵梦：动作文本` 的行，按 `===== 第 N 天` 切天。
统计：动作数、人均每天、字面重复率、首分句重复率、最长连续重复、平均字数，
以及「同一句被同一个人重复了几次」的热点。
"""
import re
import sys
from collections import Counter, defaultdict

LINE = re.compile(r"^\[(\d{2}):(\d{2})·([^\]]+)\]\s*([^：]+)：(.*)$")
DAY = re.compile(r"^=====\s*第\s*(\d+)\s*天")
SPLIT = re.compile(r"[，。；、,;]")


def head(text):
    part = SPLIT.split(text)[0].strip()
    return part or text


def parse(path):
    days = []
    cur = []
    for raw in open(path, encoding="utf-8"):
        line = raw.rstrip("\n")
        if DAY.match(line):
            if cur:
                days.append(cur)
            cur = []
            continue
        m = LINE.match(line)
        if not m:
            continue
        hh, mm, place, name, text = m.groups()
        text = text.strip()
        if not text:
            continue
        cur.append({"clock": f"{hh}:{mm}", "place": place.strip(),
                    "name": name.strip(), "text": text})
    if cur:
        days.append(cur)
    return days


def stats(rows):
    n = len(rows)
    texts = [r["text"] for r in rows]
    uniq = len(set(texts))
    uniq_head = len({head(t) for t in texts})
    per = defaultdict(list)
    for r in rows:
        per[r["name"]].append(r["text"])
    runs, worst = 0, ("", 1)
    for name, seq in per.items():
        cur, prev = 1, None
        for t in seq:
            if t == prev:
                cur += 1
                if cur > worst[1]:
                    worst = (name, cur)
            else:
                if cur > 1:
                    runs += cur - 1
                cur, prev = 1, t
        if cur > 1:
            runs += cur - 1
    return {
        "n": n, "uniq": uniq, "uniq_head": uniq_head,
        "repeat": 1 - uniq / n, "repeat_head": 1 - uniq_head / n,
        "runs": runs, "worst": worst,
        "chars": sum(len(t) for t in texts) / n,
        "people": len({r["name"] for r in rows}),
    }


def report(path):
    days = parse(path)
    rows = [r for d in days for r in d]
    if not rows:
        print(f"== {path}: 没有动作行 ==")
        return None
    s = stats(rows)
    people = s["people"]
    print(f"== {path} ==")
    print(f"  {len(days)} 天 / 动作 {s['n']} 条 / {people} 人 → 人均每天 {s['n'] / (people * len(days)):.1f} 条")
    print(f"  字面重复率 {100 * s['repeat']:.1f}%（唯一 {s['uniq']}）"
          f"  首分句重复率 {100 * s['repeat_head']:.1f}%（唯一骨架 {s['uniq_head']}）")
    print(f"  平均 {s['chars']:.1f} 字  同一人连续重复 {s['runs']} 次（最长 {s['worst'][0]} ×{s['worst'][1]}）")
    for i, d in enumerate(days, 1):
        ds = stats(d)
        print(f"    第{i}天 {ds['n']:>3} 条  字面重复 {100 * ds['repeat']:>4.1f}%"
              f"  人均 {ds['n'] / ds['people']:.1f}")
    # 热点：同一个人把同一句用了 ≥2 次
    hot = Counter((r["name"], r["text"]) for r in rows)
    hot = [(k, v) for k, v in hot.items() if v > 1]
    hot.sort(key=lambda kv: -kv[1])
    if hot:
        print(f"  重复热点 {len(hot)} 组，前 8：")
        for (name, text), v in hot[:8]:
            print(f"    ×{v} {name}｜{text}")
    return s, hot


def main(paths):
    out = [report(p) for p in paths]
    good = [o for o in out if o]
    if len(good) >= 2:
        a, b = good[0][0], good[-1][0]
        print("\n== 对比（首条 vs 末条）==")
        print(f"  动作数       {a['n']:>5} → {b['n']:>5}")
        print(f"  字面重复率   {100 * a['repeat']:>4.1f}% → {100 * b['repeat']:>4.1f}%")
        print(f"  首分句重复   {100 * a['repeat_head']:>4.1f}% → {100 * b['repeat_head']:>4.1f}%")
        print(f"  连续重复     {a['runs']:>5} → {b['runs']:>5}")
        print(f"  平均字数     {a['chars']:>4.1f} → {b['chars']:>4.1f}")
    print("\n== 抽样（每人最多 4 条，末条日志）==")
    for r in parse(paths[-1])[-1][:400]:
        pass
    seen = Counter()
    for r in [x for d in parse(paths[-1]) for x in d]:
        if seen[r["name"]] >= 4:
            continue
        seen[r["name"]] += 1
        print(f"   {r['clock']} {r['place']:<8} {r['name']:<10} {r['text']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:] or ["town5-1d.log"])
