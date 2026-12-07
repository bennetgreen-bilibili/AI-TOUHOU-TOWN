# -*- coding: utf-8 -*-
"""手工关系表：每条给出 (a, b, kind, 页面, 关键词)，脚本从页面原文取含关键词的整句作为引文；
取不到就跳过并报告——保证每条引文都真的出自 THBWiki。"""
from __future__ import annotations

import io
import json
import os
import re

import m13b_relations_fill as B

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))
REL = os.path.join(DATA, "relations.json")

# (a, b, kind, 页面, 关键词, 期望共现的秒数关键字)
TABLE = [
    ("秋静叶", "秋穰子", "family", "秋静叶", "姐姐", ["秋静叶"]),
    ("犬走椛", "射命丸文", "rival", "犬走椛", "争吵", ["犬走椛"]),
    ("绵月依姬", "绵月丰姬", "family", "绵月依姬", "姐妹", ["绵月依姬"]),
    ("绵月依姬", "八意永琳", "teacher", "绵月依姬", "师父", ["绵月依姬"]),
    ("绵月依姬", "蓬莱山辉夜", "family", "绵月依姬", "辉夜", ["绵月依姬"]),
    ("秦心", "丰聪耳神子", "servant", "秦心", "神子", ["秦心"]),
    ("八云紫", "八云蓝", "servant", "八云紫", "式神", ["八云紫"]),
    ("八云紫", "橙", "servant", "八云紫", "橙", ["八云紫"]),
    ("八云紫", "博丽灵梦", "friend", "八云紫", "好友", ["八云紫"]),
    ("奥野田美宵", "雾雨魔理沙", "friend", "奥野田美宵", "魔理沙", ["奥野田美宵"]),
    ("大妖精", "琪露诺", "friend", "琪露诺", "捉迷藏", ["大妖精"]),
    ("魂魄妖忌", "魂魄妖梦", "teacher", "魂魄妖梦", "剑术老师", ["魂魄妖忌"]),
    ("魂魄妖忌", "西行寺幽幽子", "servant", "西行寺幽幽子", "专属园艺师", ["魂魄妖忌"]),
    ("森近霖之助", "雾雨魔理沙", "friend", "雾雨魔理沙", "迷你八卦炉", ["森近霖之助"]),
    ("稗田阿求", "本居小铃", "friend", "稗田阿求", "深厚的友谊", ["本居小铃"]),
    ("稗田阿求", "上白泽慧音", "teacher", "稗田阿求", "关系非常密切", ["慧音"]),
    ("比那名居天子", "永江衣玖", "friend", "比那名居天子", "来往", ["永江衣玖"]),
    ("依神女苑", "依神紫苑", "family", "依神女苑", "妹妹", ["依神紫苑"]),
    ("宫出口瑞灵", "八云紫", "rival", "八云紫", "宫出口瑞灵", ["宫出口瑞灵"]),
    ("大鲶鱼", "红美铃", "rival", "红美铃", "大鲶鱼", ["大鲶鱼"]),
    ("宇佐见堇子", "茨木华扇", "friend", "宇佐见堇子", "交好", ["华扇"]),
    ("小恶魔", "帕秋莉·诺蕾姬", "servant", "帕秋莉·诺蕾姬", "使魔", ["小恶魔"]),
    ("桑尼米尔克", "露娜切露德", "friend", "桑尼米尔克", "光之三妖精", ["露娜"]),
    ("桑尼米尔克", "斯塔萨菲雅", "friend", "桑尼米尔克", "光之三妖精", ["斯塔"]),
    ("露娜切露德", "斯塔萨菲雅", "friend", "露娜切露德", "光之三妖精", ["斯塔"]),
]

rel = json.load(io.open(REL, encoding="utf-8"))
have = {(e["a"], e["b"]) for e in rel["edges"]} | {(e["b"], e["a"]) for e in rel["edges"]}
pages = B.fetch_pages(sorted({t[3] for t in TABLE}))
added, missed = [], []
for a, b, kind, page, kw, must in TABLE:
    if (a, b) in have:
        continue
    txt = pages.get(page)
    if not txt:
        missed.append((a, b, "无页面"))
        continue
    got = None
    for sec, body in B.sections(B.clean_wiki(txt)):
        if B.EXCLUDE.search(sec or ""):
            continue
        for s in re.split(r"(?<=[。！？])", body):
            s = s.strip()
            short_a = a.split("（")[0][:2]
            if kw in s and (a in s or b in s or short_a in s) and 8 <= len(s) <= 200:
                got = s
                break
        if got:
            break
    if not got:
        missed.append((a, b, "句内共现未命中"))
        continue
    rel["edges"].append({"a": a, "b": b, "strength": 10, "adjacent": 0, "co": 0,
                         "ab": 0, "ba": 0, "works": [], "source": "thbwiki-manual"})
    rel["labels"].append({"a": a, "b": b, "kind": kind, "claim": got,
                          "source": f"THBWiki:{page}"})
    added.append((a, b, kind, got[:70]))

json.dump(rel, io.open(REL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"加 {len(added)} 条；未命中 {len(missed)}")
for x in added:
    print("  +", x[0], "-", x[1], x[2], x[3])
for x in missed:
    print("  !", x)
print(f"边 {len(rel['edges'])} 标签 {len(rel['labels'])}")
