# -*- coding: utf-8 -*-
"""修正版基线 v2：分批随机抽样 + prop=info 字节数，估计全站正文规模。"""
import io
import statistics
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = "TouhouCorpusBuilder/0.1 (research corpus; contact: local@example.com)"
SITES = {"THBWiki": "https://thwiki.cc/api.php", "Fandom": "https://touhou.fandom.com/api.php"}


def api(url, **params):
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    j = r.json()
    if "error" in j:
        raise RuntimeError(f"API error: {j['error'].get('code')} - {j['error'].get('info')}")
    return j


def random_titles(url, n=100, batch=10):
    out = []
    while len(out) < n:
        d = api(url, action="query", list="random", rnnamespace=0, rnlimit=batch)
        out += [p["title"] for p in d["query"]["random"]]
    return list(dict.fromkeys(out))[:n]


def sizes_for(url, titles, chunk=50):
    sizes, info = [], {}
    for i in range(0, len(titles), chunk):
        d = api(url, action="query", prop="info", titles="|".join(titles[i:i + chunk]))
        for pg in d["query"]["pages"]:
            if "length" in pg:
                sizes.append(pg["length"])
                info[pg["title"]] = pg["length"]
    return sizes, info


for name, url in SITES.items():
    print("=" * 72)
    print(f"[{name}]")
    st = api(url, action="query", meta="siteinfo", siprop="statistics")["query"]["statistics"]
    articles = st["articles"]
    titles = random_titles(url, 100)
    sizes, _ = sizes_for(url, titles)
    sizes.sort()
    n = len(sizes)
    med, mean = statistics.median(sizes), statistics.mean(sizes)
    ratio = 3.0 if name == "THBWiki" else 1.0
    nonstub = [s for s in sizes if s > 800]
    big = [s for s in sizes if s > 5000]
    print(f"  articles={articles}  样本 n={n}")
    print(f"  字节 min={sizes[0]} p25={sizes[n // 4]} median={med:.0f} "
          f"p75={sizes[3 * n // 4]} p90={sizes[int(n * 0.9)]} max={sizes[-1]} mean={mean:.0f}")
    print(f"  >800B 占比 {len(nonstub)/n*100:.0f}%   >5KB 占比 {len(big)/n*100:.0f}%")
    print(f"  全站正文量级: 均值口径 {articles*mean/ratio/1e6:.2f} M 字符 | "
          f"仅非存根 {articles*(len(nonstub)/n)*statistics.mean(nonstub)/ratio/1e6:.2f} M 字符")
