# -*- coding: utf-8 -*-
"""探测分类结构，为语料库选定种子分类。"""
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


def cat_info(url, cat):
    """返回分类成员数与前几个成员。"""
    try:
        d = api(url, action="query", prop="categoryinfo",
                titles=f"Category:{cat}")
        pg = d["query"]["pages"][0]
        info = pg.get("categoryinfo", {})
        d2 = api(url, action="query", list="categorymembers",
                 cmtitle=f"Category:{cat}", cmlimit=8, cmtype="page|subcat")
        members = [m["title"] for m in d2["query"]["categorymembers"]]
        return info, members
    except Exception as e:
        return f"ERR {type(e).__name__}", []


THB_CATS = ["人物", "地点", "作品", "游戏", "物品", "符卡", "术语", "组织",
            "种族", "音乐", "设定", "角色"]
FAN_CATS = ["Characters", "Locations", "Games", "Music", "Species",
            "Organizations", "Items", "Spell Cards", "Terminology"]

for name, url in SITES.items():
    print("=" * 72)
    print(f"[{name}]")
    cats = THB_CATS if name == "thbwiki" else FAN_CATS
    for c in cats:
        info, members = cat_info(url, c)
        if isinstance(info, str):
            print(f"  {c:14s} {info}")
            continue
        print(f"  {c:14s} pages={info.get('pages',0):6d} subcat={info.get('subcats',0):3d} "
              f"| {members[:4]}")

    # 根分类：不带前缀的所有分类里最大的几个
    try:
        d = api(url, action="query", list="allcategories",
                aclimit=20, acprop="size", acsort="size")
        print("  -- 最小分类抽样(验证接口) --")
        print("    ", [(c["category"], c.get("size")) for c in d["query"]["allcategories"][:2]])
    except Exception as e:
        print("  allcategories ERR", e)
