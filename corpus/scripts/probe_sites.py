# -*- coding: utf-8 -*-
"""探测两个东方 wiki 的 API 能力：命名空间、规模、正文抽取方式是否可用。"""
import io
import sys

import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = "TouhouCorpusBuilder/0.1 (research corpus; contact: local@example.com)"
SITES = {
    "thbwiki": "https://thwiki.cc/api.php",
    "fandom": "https://touhou.fandom.com/api.php",
}


def api(url, **params):
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=40)
    r.raise_for_status()
    return r.json()


def main():
    for name, url in SITES.items():
        print("=" * 70)
        print(f"[{name}] {url}")
        try:
            g = api(url, action="query", meta="siteinfo",
                    siprop="general|statistics|namespaces|extensions")["query"]
        except Exception as e:
            print(f"  FAIL: {type(e).__name__}: {e}")
            continue

        gen = g["general"]
        print(f"  sitename={gen['sitename']}  lang={gen['lang']}  "
              f"generator={gen['generator']}  server={gen['server']}")
        st = g.get("statistics", {})
        print(f"  statistics: pages={st.get('pages')} articles={st.get('articles')} "
              f"edits={st.get('edits')} images={st.get('images')}")

        # 内容命名空间（content=1 才是"条目"）
        ns = g.get("namespaces", {})
        content_ns = []
        for k, v in ns.items():
            if v.get("content"):
                content_ns.append((int(k), v.get("name") or "(main)"))
        print(f"  内容命名空间: {content_ns}")

        exts = [e.get("name") for e in g.get("extensions", [])]
        has_extracts = "TextExtracts" in exts
        has_cirrus = "CirrusSearch" in exts
        print(f"  TextExtracts={has_extracts}  CirrusSearch={has_cirrus}  "
              f"扩展数={len(exts)}")

        # 各内容命名空间的页面数（用 allpages 的 totalhits 估算，一次请求）
        for nsid, nsname in content_ns:
            try:
                d = api(url, action="query", list="allpages", apnamespace=nsid,
                        aplimit=1, apfilterredir="nonredirects")
                # allpages 没有 totalhits，改用统计接口
                d2 = api(url, action="query", meta="siteinfo",
                         siprop="statistics")["query"]["statistics"]
                print(f"    ns={nsid}({nsname}) 抽样OK title={d['query']['allpages'][0]['title'] if d.get('query',{}).get('allpages') else 'EMPTY'}")
            except Exception as e:
                print(f"    ns={nsid} 抽样失败 {type(e).__name__}")

        # 正文抽取三条路线测试
        title = "Reimu Hakurei" if name == "fandom" else "博丽灵梦"
        print(f"  -- 正文抽取测试: {title}")

        # 路线C: TextExtracts
        if has_extracts:
            try:
                d = api(url, action="query", prop="extracts", explaintext=1,
                        titles=title, exlimit="max")
                pg = d["query"]["pages"][0]
                ex = pg.get("extract", "")
                print(f"     [C] extracts: {len(ex)} 字符 | {ex[:60]!r}")
            except Exception as e:
                print(f"     [C] extracts FAIL {type(e).__name__}: {str(e)[:100]}")

        # 路线A: parse -> HTML
        try:
            d = api(url, action="parse", page=title, prop="text", disablelimitreport=1)
            html = d["parse"]["text"]
            print(f"     [A] parse HTML: {len(html)} 字符")
        except Exception as e:
            print(f"     [A] parse FAIL {type(e).__name__}: {str(e)[:100]}")

        # 路线B: wikitext
        try:
            d = api(url, action="query", prop="revisions", titles=title,
                    rvprop="content|timestamp|user", rvslots="main")
            rev = d["query"]["pages"][0]["revisions"][0]
            wt = rev["slots"]["main"]["content"]
            print(f"     [B] wikitext: {len(wt)} 字符 | {wt[:60]!r}")
        except Exception as e:
            print(f"     [B] wikitext FAIL {type(e).__name__}: {str(e)[:100]}")


if __name__ == "__main__":
    main()
