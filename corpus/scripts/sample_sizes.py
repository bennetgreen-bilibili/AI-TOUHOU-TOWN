# -*- coding: utf-8 -*-
"""抽样量化：为 token 预算提供真实基线（不写盘，只打印统计）。"""
import io
import re
import sys
import statistics

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = "TouhouCorpusBuilder/0.1 (research corpus; contact: local@example.com)"
THB = "https://thwiki.cc/api.php"
FAN = "https://touhou.fandom.com/api.php"


def api(url, **params):
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    return r.json()


def stats(name, lens):
    if not lens:
        print(f"  {name}: 无样本")
        return
    lens = sorted(lens)
    med = statistics.median(lens)
    print(f"  {name}: n={len(lens)} min={lens[0]} median={med:.0f} "
          f"mean={statistics.mean(lens):.0f} p90={lens[int(len(lens)*0.9)] if len(lens)>1 else lens[0]} "
          f"max={lens[-1]} total={sum(lens)}")


print("=" * 72)
print("[1] THBWiki 分类线索")
for kw in ["角色", "人物", "地点", "场景", "作品", "游戏", "术语", "组织", "种族"]:
    try:
        d = api(THB, action="query", list="allcategories", acprefix=kw, aclimit=6)
        cats = [(c["category"], c.get("size")) for c in d["query"]["allcategories"]]
        if cats:
            print(f"  {kw}: {cats}")
    except Exception as e:
        print(f"  {kw}: ERR {e}")

print("=" * 72)
print("[2] THBWiki 随机 20 页正文长度 (prop=extracts)")
titles = [p["title"] for p in api(THB, action="query", list="random",
                                  rnnamespace=0, rnlimit=20)["query"]["random"]]
d = api(THB, action="query", prop="extracts", explaintext=1, titles="|".join(titles))
lens = []
for pg in d["query"]["pages"]:
    ex = pg.get("extract", "")
    lens.append(len(ex))
stats("THBWiki ns0", lens)
for pg in d["query"]["pages"][:3]:
    ex = pg.get("extract", "")
    print(f"    · {pg['title']}: {len(ex)} 字符 | {ex[:70]!r}")

print("=" * 72)
print("[3] Fandom 随机 10 页正文长度 (parse -> HTML)")
titles = [p["title"] for p in api(FAN, action="query", list="random",
                                  rnnamespace=0, rnlimit=10)["query"]["random"]]
lens = []
for t in titles:
    try:
        d = api(FAN, action="parse", page=t, prop="text", disablelimitreport=1)
        html = d["parse"]["text"]
        # 粗略去标签估长度（正式版用专门清洗器）
        txt = re.sub(r"<[^>]+>", " ", html)
        txt = re.sub(r"\s+", " ", txt).strip()
        lens.append(len(txt))
        if len(lens) <= 3:
            print(f"    · {t}: html={len(html)} text≈{len(txt)}")
    except Exception as e:
        print(f"    · {t}: FAIL {type(e).__name__}")
stats("Fandom ns0", lens)
