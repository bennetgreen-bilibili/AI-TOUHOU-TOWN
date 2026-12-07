# -*- coding: utf-8 -*-
"""设计验证探针：确认 infobox 结构化程度、作品发行日期字段、是否有年表页。"""
import io
import json
import re
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = "TouhouCorpusBuilder/0.1 (design probe; contact: local@example.com)"
API = "https://thwiki.cc/api.php"


def api(**p):
    p.setdefault("format", "json")
    p.setdefault("formatversion", "2")
    r = requests.get(API, params=p, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(j["error"])
    return j


print("=" * 72)
print("[1] 角色页 infobox 结构（博丽灵梦 wikitext 前 60 行）")
d = api(action="query", prop="revisions", titles="博丽灵梦",
        rvprop="content|timestamp", rvslots="main")
rev = d["query"]["pages"][0]["revisions"][0]
wt = rev["slots"]["main"]["content"]
print(f"  页面长度 {len(wt)} 字符, 最后编辑 {rev['timestamp']}")
for line in wt.split("\n")[:60]:
    print("   |", line)

print("=" * 72)
print("[2] 模板清单（角色页用到哪些模板）")
tmpls = sorted(set(re.findall(r"\{\{\s*([^|}\n]+)", wt)))
print("  ", tmpls[:25])

print("=" * 72)
print("[3] 正作页面与发行日期字段")
for q in ["东方红魔乡", "红魔乡"]:
    try:
        s = api(action="query", list="search", srsearch=q, srlimit=5)["query"]["search"]
        print(f"  search '{q}': {[x['title'] for x in s]}")
    except Exception as e:
        print(f"  search '{q}' FAIL {e}")

print("=" * 72)
print("[4] 年表 / 时间线页是否存在")
for q in ["年表", "时间线", "东方Project年表", "作品列表", "游戏列表"]:
    try:
        s = api(action="query", list="search", srsearch=f"intitle:{q}", srlimit=5)["query"]["search"]
        if s:
            print(f"  '{q}': {[x['title'] for x in s]}")
    except Exception as e:
        print(f"  '{q}' FAIL {e}")
