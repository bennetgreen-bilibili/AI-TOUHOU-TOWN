# -*- coding: utf-8 -*-
"""M3b：地点入库（{{官方场景信息}}，92 条）。"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from mw import MW, parse_infobox, extract_balanced, split_top_level

DATA = os.path.join(os.path.dirname(__file__), "..", "data")

BOOK_ORD = {
    "东方求闻史纪": 9.5, "东方求闻口授": 13.5, "东方文花帖（书籍）": 9.1,
    "东方文果真报": 18.5, "宇佐见的魔法书": 15.0, "东方幻存神签": 19.5,
    "东方三月精": 10.1, "东方儚月抄": 10.5, "东方茨歌仙": 10.15,
    "东方铃奈庵": 13.1, "东方醉蝶华": 18.6, "东方智灵奇传": 18.1,
    "东方香霖堂": 9.0, "记忆中的幻想乡": 13.6, "东方外来韦编": 15.2,
}


def clean(v):
    v = re.sub(r"<ref[^>]*>.*?</ref>", "", v, flags=re.S)
    v = re.sub(r"<ref[^>]*/>", "", v)
    v = v.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    v = re.sub(r"<[^>]+>", "", v)
    v = re.sub(r"\{\{([^{}]*)\}\}", lambda m: m.group(1).split("|")[0], v)
    v = re.sub(r"\[\[([^\[\]|]*\|)?([^\[\]]*)\]\]", r"\2", v)
    return re.sub(r"\s+", " ", v).strip()


def parse_facts(text):
    """提取 {{fact|句子|出处}}；返回 [{text, source}]"""
    out = []
    i = 0
    while True:
        i = text.find("{{fact", i)
        if i < 0:
            break
        body = extract_balanced(text, i)
        if not body:
            i += 6
            continue
        inner = body[len("{{"):-2]
        parts = split_top_level(inner, "|")
        if parts and parts[0].strip() == "fact":
            sent = parts[1].strip() if len(parts) > 1 else ""
            src = parts[2].strip() if len(parts) > 2 else ""
            if sent:
                out.append({"text": clean(sent), "source": src})
        i += len(body)
    return out


def src_to_seq(src, title2seq):
    m = re.match(r"^\[\[([^\]|]+)", src.strip())
    page = m.group(1) if m else src.strip()
    page = re.sub(r"^[^:]*:", "", page).strip()
    if page in title2seq:
        return title2seq[page]
    for k, v in title2seq.items():
        if page.startswith(k):
            return v
    if page in BOOK_ORD:
        return BOOK_ORD[page]
    for k, v in BOOK_ORD.items():
        if page.startswith(k):
            return v
    return None


def main():
    mw = MW()
    works = json.load(open(os.path.join(DATA, "works.json"), encoding="utf-8"))
    title2seq = {w["title"]: w["seq"] for w in works["all"] if w["seq"]}

    pages, cont = [], {}
    while True:
        j = mw.call(action="query", list="embeddedin", eititle="Template:官方场景信息",
                    einamespace=0, eilimit=500, **cont)
        pages += [p["title"] for p in j["query"]["embeddedin"]]
        if "continue" not in j:
            break
        cont = j["continue"]
    print(f"场景条目: {len(pages)}")

    data = mw.pages_wikitext(pages)
    out = []
    for t, pg in data.items():
        box = parse_infobox(pg["text"], "官方场景信息")
        if not box:
            continue
        games = []
        for k, v in box.items():
            m = re.match(r"游戏作品(\d+)$", k)
            if m:
                note = box.get(f"{k}说明", "")
                games.append({"name": clean(v), "note": clean(note),
                              "seq": title2seq.get(clean(v))})
        games.sort(key=lambda g: (g["seq"] is None, g["seq"] or 0))
        books = []
        for k, v in box.items():
            m = re.match(r"书籍作品(\d+)(?:-\d+)?$", k)
            if m:
                books.append(clean(v))
        facts = []
        for f in parse_facts(pg["text"]):
            f["since"] = src_to_seq(f["source"], title2seq)
            facts.append(f)
        facts.sort(key=lambda f: (f["since"] is None, f["since"] or 0))
        seqs = [g["seq"] for g in games if g["seq"]] + [f["since"] for f in facts if f["since"]]
        out.append({
            "name": clean(box.get("名称", t)),
            "page": t,
            "jp": clean(box.get("日文名", "")),
            "en": clean(box.get("英文名", "")),
            "category": clean(box.get("类别", "")),
            "located": clean(box.get("所在地", "")),
            "related": clean(box.get("相关角色", "")),
            "games": games,
            "books": sorted(set(books)),
            "facts": facts,
            "debut": min(seqs) if seqs else None,
        })

    out.sort(key=lambda r: (r["debut"] is None, r["debut"] or 0, r["name"]))
    with open(os.path.join(DATA, "locations.jsonl"), "w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    nfact = sum(len(r["facts"]) for r in out)
    nsince = sum(1 for r in out for f in r["facts"] if f["since"])
    print(f"地点 {len(out)} 个；fact 陈述 {nfact} 条，可映射序号 {nsince}")
    print(f"有 debut 的 {sum(1 for r in out if r['debut'] is not None)} 个")
    print("\n示例（前 6 个，按首次登场排序）：")
    for r in out[:6]:
        print(f"  {str(r['debut']):<5} {r['name']:<8} [{r['category']}] 游戏:{len(r['games'])} "
              f"fact:{len(r['facts'])} | {r['located'][:40]}")
    print(f"请求数: {mw.requests_made}")


if __name__ == "__main__":
    main()
