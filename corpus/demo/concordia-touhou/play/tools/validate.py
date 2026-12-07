# -*- coding: utf-8 -*-
"""play/tools/validate.py — 世界数据引用完整性检查

检查 playdata_world.json（或 --data 指定文件）：
地点/子区域引用、物体 id、路网端点、关系键、人物数值范围、玩家存在。
退出码 0 = 通过；1 = 有问题。
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
DEFAULT_DATA = os.path.join(PLAY, "playdata_world.json")
STAT_RANGE = {"body": (0, 100), "spirit": (0, 100), "mood": (-100, 100),
              "drunk": (0, 100), "satiety": (0, 100)}


def check(d):
    errs = []
    places = d.get("places") or {}
    actors = d.get("actors") or {}
    objects = d.get("objects") or {}

    if d.get("player") not in actors:
        errs.append("player 不存在：%r" % d.get("player"))

    for pname, p in places.items():
        subs = p.get("subs") or {}
        if not subs:
            errs.append("地点无子区域：%s" % pname)
        for door in p.get("doors") or []:
            if len(door) != 2 or door[0] not in subs or door[1] not in subs:
                errs.append("门指向不存在的子区域：%s %r" % (pname, door))
        for al, target in (p.get("alias") or {}).items():
            if target not in subs:
                errs.append("别名指向不存在的子区域：%s %s→%s" % (pname, al, target))

    for name, a in actors.items():
        place, sub = a.get("place"), a.get("sub")
        if place not in places:
            errs.append("人物地点不存在：%s → %r" % (name, place))
        elif sub not in (places[place].get("subs") or {}):
            errs.append("人物子区域不存在：%s → %s/%r" % (name, place, sub))
        for k, (lo, hi) in STAT_RANGE.items():
            v = a.get(k)
            if not isinstance(v, int) or not lo <= v <= hi:
                errs.append("人物数值越界：%s.%s=%r（允许 %d..%d）" % (name, k, v, lo, hi))

    for key, o in objects.items():
        if o.get("id") != key:
            errs.append("物体 id 不一致：%s ≠ %r" % (key, o.get("id")))
        place, sub = o.get("place"), o.get("sub")
        if place not in places:
            errs.append("物体地点不存在：%s → %r" % (key, place))
        elif sub not in (places[place].get("subs") or {}):
            errs.append("物体子区域不存在：%s → %s/%r" % (key, place, sub))

    for src, dests in (d.get("travel") or {}).items():
        if src not in places:
            errs.append("路网起点不存在：%r" % src)
        for dst, minutes in (dests or {}).items():
            if dst not in places:
                errs.append("路网终点不存在：%s→%r" % (src, dst))
            if not isinstance(minutes, int) or minutes <= 0:
                errs.append("路网耗时非法：%s→%s=%r" % (src, dst, minutes))

    for key, v in (d.get("pairs") or {}).items():
        parts = key.split("|")
        if len(parts) != 2:
            errs.append("关系键格式错误：%r" % key)
            continue
        a, b = parts
        if a not in actors or b not in actors:
            errs.append("关系指向不存在的人：%r" % key)
        if a > b:
            errs.append("关系键未排序：%r" % key)
        if not isinstance(v, int):
            errs.append("关系值非整数：%r=%r" % (key, v))

    return errs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DEFAULT_DATA)
    args = ap.parse_args(argv)
    with open(args.data, "r", encoding="utf-8") as f:
        d = json.load(f)
    errs = check(d)
    for e in errs[:30]:
        print(" ✗ " + e)
    if len(errs) > 30:
        print(" … 另有 %d 条" % (len(errs) - 30))
    print("数据检查：%d 条问题（地点 %d / 人物 %d / 物体 %d / 关系 %d）" % (
        len(errs), len(d.get("places") or {}), len(d.get("actors") or {}),
        len(d.get("objects") or {}), len(d.get("pairs") or {})))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
