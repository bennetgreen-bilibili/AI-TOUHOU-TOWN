# -*- coding: utf-8 -*-
"""M0：建立正作清单（序号 >= 6 且 整数作 = 是）。"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from mw import MW, parse_infobox

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "works.json")


def clean(v):
    """去掉 ref 标签与模板，留纯文本。"""
    v = re.sub(r"<ref[^>]*>.*?</ref>", "", v, flags=re.S)
    v = re.sub(r"<ref[^>]*/>", "", v)
    v = re.sub(r"\{\{[^}]*\}\}", "", v)
    return v.strip()


def main():
    mw = MW()
    pages = mw.embedded_in("官方游戏信息", ns=0)
    print(f"引用 {{{{官方游戏信息}}}} 的条目: {len(pages)}")

    data = mw.pages_wikitext(pages)
    rows = []
    for title, pg in data.items():
        box = parse_infobox(pg["text"], "官方游戏信息")
        if not box:
            continue
        seq = clean(box.get("序号", ""))
        is_int = clean(box.get("整数作", ""))
        rows.append({
            "title": title,
            "pageid": pg["pageid"],
            "seq": int(seq) if seq.isdigit() else None,
            "integer": is_int == "是",
            "subseq": clean(box.get("子序号", "")),
            "cn_name": clean(box.get("中文名", "")),
            "jp_name": clean(box.get("日文名", "")),
            "abbr": clean(box.get("中文简称", "")),
            "category": clean(box.get("分类", "")),
            "title_slogan": clean(box.get("作品称号", "")),
            "release": clean(box.get("正式版发行日期", "")
                             or box.get("制品版发行日期", "")),
            "info_date": clean(box.get("信息公开日期", "")),
        })

    rows.sort(key=lambda r: (r["seq"] if r["seq"] is not None else 99,
                             r["subseq"] or ""))
    print(f"解析成功: {len(rows)}\n")
    print(f"{'序号':<5}{'整数':<5}{'子序号':<6}{'发行日期':<14}{'标题'}")
    print("-" * 78)
    for r in rows:
        seq = r["seq"] if r["seq"] is not None else "-"
        print(f"{str(seq):<5}{'是' if r['integer'] else '否':<5}"
              f"{(r['subseq'] or '-'):<6}{(r['release'] or '-'):<14}{r['title']}")

    main_works = [r for r in rows if r["seq"] is not None
                  and r["seq"] >= 6 and r["integer"]]
    print(f"\n>>> 正作（序号>=6 且 整数作=是）: {len(main_works)} 部")
    for r in main_works:
        print(f"    TH{r['seq']:02d}  {r['release'][:10]:<12} {r['title']}")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"all": rows, "main": main_works}, f, ensure_ascii=False, indent=2)
    print(f"\n已写入 {os.path.abspath(OUT)}")
    print(f"请求数: {mw.requests_made}")


if __name__ == "__main__":
    main()
