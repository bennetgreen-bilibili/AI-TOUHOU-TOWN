# -*- coding: utf-8 -*-
"""验证时间轴可行性：年表页结构、作品发行日期字段、游戏对话页结构。"""
import io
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


def extract(title, chars=1800):
    d = api(action="query", prop="extracts", explaintext=1, exlimit=1, titles=title)
    pg = d["query"]["pages"][0]
    return (pg.get("extract") or "")[:chars]


print("=" * 72)
print("[1] 幻想乡年表 —— 是否带作品时间点")
print(extract("幻想乡年表")[:1500])

print("=" * 72)
print("[2] 东方红魔乡 —— 作品页字段")
wt = api(action="query", prop="revisions", titles="东方红魔乡",
         rvprop="content", rvslots="main")["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
for line in wt.split("\n")[:35]:
    print("   |", line)

print("=" * 72)
print("[3] 游戏对话命名空间结构")
d = api(action="query", list="allpages", apnamespace=508, aplimit=10)
print("  前 10 页:", [p["title"] for p in d["query"]["allpages"]])
d2 = api(action="query", list="allpages", apnamespace=508, aplimit=1)
print("  抽样:", d2["query"]["allpages"])

print("=" * 72)
print("[4] 中日对照对话页正文样例")
print(extract("游戏对话:东方红魔乡/博丽灵梦/中日对照", 900))
