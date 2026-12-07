# -*- coding: utf-8 -*-
"""M2 试做：角色卡（30 张）——infobox 展开 + fact 溯源 + 按作品序号截断的渲染预览。"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from mw import MW, extract_balanced, split_top_level

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
N_CARDS = 30

# 印刷品/访谈的近似序号（按发行时间插值到正作轴上，只用于 since 截断）
BOOK_ORD = {
    "东方香霖堂": 9.0, "东方文花帖（书籍）": 9.1, "东方求闻史纪": 9.5,
    "东方三月精": 10.1, "东方茨歌仙": 10.15, "东方儚月抄": 10.5,
    "东方铃奈庵": 13.1, "东方求闻口授": 13.5, "记忆中的幻想乡": 13.6,
    "人妖名鉴": 16.5, "东方文果真报": 18.5, "东方智灵奇传": 18.1,
    "东方醉蝶华": 18.6, "幻存神签": 19.5,
}
SIDE_ORD = {
    "东方萃梦想": 7.5, "东方文花帖": 9.05, "东方绯想天": 10.5,
    "东方非想天则": 12.5, "东方文花帖DS": 12.2, "妖精大战争": 12.3,
    "东方心绮楼": 13.5, "弹幕天邪鬼": 14.4, "东方深秘录": 14.5,
    "东方凭依华": 15.5, "秘封噩梦日记": 15.6, "东方刚欲异闻": 17.5,
    "弹幕狂们的黑市": 18.2,
}
PREVIEW = ["博丽灵梦", "雾雨魔理沙", "露米娅", "琪露诺", "红美铃",
           "帕秋莉·诺蕾姬", "十六夜咲夜", "蕾米莉亚·斯卡蕾特",
           "芙兰朵露·斯卡蕾特", "爱丽丝·玛格特洛依德"]


def strip_tags(s):
    s = re.sub(r"<[^>]+>", "", s)
    for a, b in (("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"),
                 ("&quot;", '"'), ("&#160;", " "), ("&nbsp;", " ")):
        s = s.replace(a, b)
    return s.strip()


def clean_text(s, fix=None):
    """去 wiki 标记：链接、简写模板、粗斜体、文件。"""
    if fix:
        s = re.sub(r"\{\{([^{}|]+)\}\}",
               lambda m: fix.get("{{" + m.group(1) + "}}", m.group(1)), s)
    s = re.sub(r"\[\[文件:[^\]]*\]\]", "", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", lambda m: m.group(1).split("|")[-1], s)
    s = re.sub(r"\{\{color[^|]*\|[^|]*\|([^}]*)\}\}", r"\1", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    s = re.sub(r"''+", "", s)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("'''", "")
    s = re.sub(r"[ \t\u3000]+", " ", s)
    return s.strip()


def clean_name(v):
    s = strip_tags(v)
    s = re.sub(r"[（(][a-zA-Zāáǎà\s]+[）)]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", s)
    return s


# ---------- 1. 角色名册 ----------

def resolve_titles(mw, names):
    """{{帕秋莉}} → 帕秋莉·诺蕾姬（一次请求批量解析）。"""
    shorthand = sorted({n for n in names if n.startswith("{{") and n.endswith("}}")})
    if not shorthand:
        return {}
    j = mw.call(action="expandtemplates",
                text="\n".join(shorthand), prop="wikitext")
    out = j["expandtemplates"]["wikitext"].split("\n")
    if len(out) != len(shorthand):
        return {}
    return {k: v.strip() for k, v in zip(shorthand, out)}


def load_roster(mw, title2seq):
    t = mw.pages_wikitext(["官方角色列表/角色数据"])["官方角色列表/角色数据"]["text"]
    cur_work, rows = None, []
    for line in t.split("\n"):
        line = line.strip()
        if not line or line.startswith("<!--"):
            continue
        m = re.match(r"^===?\s*(.+?)\s*===?$", line)
        if m:
            cur_work = m.group(1)
            continue
        if line.startswith("=="):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2 or not parts[0]:
            continue
        rows.append({
            "page": parts[0],
            "aliases": parts[7].split("，") if len(parts) > 7 and parts[7] else [],
            "category": parts[8] if len(parts) > 8 else "",
            "tags": parts[9] if len(parts) > 9 else "",
            "section": cur_work,
        })
    fixed = resolve_titles(mw, [r["page"] for r in rows])
    out, seen = [], set()
    for r in rows:
        r["page"] = fixed.get(r["page"], r["page"])
        if r["page"] in seen:
            continue
        seen.add(r["page"])
        sec = r["section"] or ""
        r["debut"] = 0 if sec in ("主角二人组", "主角") else title2seq.get(sec)
        if r["debut"] is None and sec:
            # 初登场写在书名/漫画名下（茨歌仙、人妖名鉴、求闻史纪…），不在 works.json 里
            ord_, kind_ = source_ordinal(sec, title2seq)
            if ord_ is not None and kind_ == "book":
                r["debut"] = ord_
        out.append(r)
    return fixed, out


# ---------- 2. infobox 展开 ----------

def expand_infobox(mw, title, wikitext):
    i = wikitext.find("{{官方角色信息")
    if i < 0:
        return {}
    box = extract_balanced(wikitext, i)
    if not box:
        return {}
    box = box.replace("{{PAGENAME}}", title)
    j = mw.call(action="parse", text=box, prop="text", title=title,
                contentmodel="wikitext", disablelimitreport=1)
    html = j["parse"]["text"]
    box_html = html.split('<div class="disambig-description"')[0]
    fields = {}
    for m in re.finditer(r"<td[^>]*>\s*<b>(.*?)</b>\s*</td>\s*<td[^>]*>(.*?)</td>",
                         box_html, re.S):
        fields[strip_tags(m.group(1))] = m.group(2)
    desc = ""
    dm = re.search(r'<div class="disambig-description"[^>]*>(.*?)</div>', html, re.S)
    if dm:
        d = strip_tags(dm.group(1))
        desc = d.split(" - ", 1)[-1].strip() if " - " in d else d
    return {"fields": fields, "desc": desc}


def parse_variants(cell_html):
    """解析「值（作品列表）」型的多值字段。"""
    if not cell_html:
        return []
    out = []
    for line in re.split(r"<br\s*/?>|</p>", cell_html):
        line = line.strip()
        if not line:
            continue
        works = []
        wm = re.search(r"<span[^>]*style=\"color:#808080;?\"[^>]*>(.*?)</span>", line, re.S)
        if wm:
            works = [w.strip() for w in
                     re.split(r"[、，,]", strip_tags(wm.group(1)).strip("（）()")) if w.strip()]
            line = line[:wm.start()]
        text = strip_tags(line).strip()
        text = re.sub(r"[0-9０-９]+$", "", text).strip()
        if text:
            out.append({"text": text, "works": works})
    return out


# ---------- 3. fact 解析 ----------

def fact_fallback(before):
    """句子为空时，取标记前最后一个短句作为陈述。"""
    s = clean_text(before)
    s = re.sub(r"^[\*#:;\s]+", "", s)
    segs = [x for x in re.split(r"(?<=[。！？；!?;])|\n", s) if x.strip()]
    if not segs:
        return ""
    last = segs[-1].strip()
    last = re.sub(r"^[\*#:;\s]+", "", last)
    return last[:150]


def parse_facts(wikitext):
    facts, pos = [], 0
    while True:
        i = wikitext.find("{{fact", pos)
        if i < 0:
            break
        chunk = extract_balanced(wikitext, i)
        if not chunk:
            pos = i + 6
            continue
        pos = i + len(chunk)
        inner = chunk[2:-2]
        if not inner.startswith("fact"):
            continue
        rest = inner[len("fact"):]
        if rest.startswith("|"):
            rest = rest[1:]
        segs = split_top_level(rest, "|")
        sentence = segs[0].strip() if segs else ""
        sources = segs[1:] if len(segs) > 1 else []
        targets = []
        for s in sources:
            targets += re.findall(r"\[\[([^\]|]+)", s)
        if not sentence:
            sentence = fact_fallback(wikitext[max(0, i - 400):i])
            sentence = "⟪由上文推断⟫" + sentence if sentence else ""
        facts.append({"sentence": sentence, "sources": targets})
    return facts


def source_ordinal(target, title2seq):
    t = target.split("#")[0].strip()
    for pre in ("游戏对话:", "附带文档:", "官方音乐:", "设定文档:", "访谈:", "附带文档："):
        if t.startswith(pre):
            t = t[len(pre):]
    name = t.split("/")[0].strip()
    if name in title2seq:
        return title2seq[name], "game"
    if name in BOOK_ORD:
        return BOOK_ORD[name], "book"
    for k, v in BOOK_ORD.items():
        if name.startswith(k):
            return v, "book"
    if "人妖名鉴" in name:
        return BOOK_ORD["人妖名鉴"], "book"
    if name.startswith("东方") and name[2:] in title2seq:
        return title2seq[name[2:]], "game"
    return None, "unknown"


def slugify(en_name):
    s = re.sub(r"[^A-Za-z0-9 ]", "", en_name or "").strip().lower()
    return re.sub(r"\s+", "-", s)


def main():
    mw = MW()
    works = json.load(open(os.path.join(DATA, "works.json"), encoding="utf-8"))
    title2seq = {}
    for w in works["all"]:
        if w["seq"]:
            title2seq[w["title"]] = w["seq"]
    title2seq.update(SIDE_ORD)

    fix, roster = load_roster(mw, title2seq)
    print(f"角色名册: {len(roster)} 条")

    mode = "all" if "--all" in sys.argv else "trial"
    lo, hi = (6, 20) if mode == "all" else (6, 8.5)
    cap = 999 if mode == "all" else N_CARDS
    cands = [r for r in roster
             if r["debut"] is not None
             and (r["debut"] == 0 or lo <= r["debut"] <= hi)
             and r["tags"] != "未实际登场"]
    cands.sort(key=lambda r: (r["debut"], r["page"]))
    picked = cands[:cap]
    print(f"选取 {len(picked)} 名: " + "、".join(r["page"] for r in picked))

    pages = mw.pages_wikitext([r["page"] for r in picked])
    cards = []
    stats = {"facts": 0, "with_since": 0, "derived": 0, "unknown_src": 0,
             "no_facts": 0, "no_src": 0}
    for r in picked:
        pg = pages.get(r["page"])
        if not pg:
            print(f"  ! 缺页 {r['page']}")
            continue
        wt = pg["text"]
        info = expand_infobox(mw, r["page"], wt)
        f = info.get("fields", {})
        abilities = parse_variants(f.get("能力", ""))
        races = parse_variants(f.get("种族", ""))
        jobs = parse_variants(f.get("职业", ""))

        out_facts = []
        for ft in parse_facts(wt):
            stats["facts"] += 1
            if not ft["sources"]:
                stats["no_src"] += 1
                continue
            if ft["sentence"].startswith("⟪由上文推断⟫"):
                stats["derived"] += 1
            ords, tgt = [], []
            for s in ft["sources"]:
                o, k = source_ordinal(s, title2seq)
                tgt.append({"page": s, "ordinal": o, "kind": k})
                if o is not None:
                    ords.append(o)
                if k == "unknown":
                    stats["unknown_src"] += 1
            text = clean_text(ft["sentence"], fix)
            if not text or text.startswith("{{") or text.startswith("|"):
                continue
            since = min(ords) if ords else None
            if since is not None:
                stats["with_since"] += 1
            out_facts.append({
                "text": text,
                "since": since,
                "sources": tgt,
            })
        out_facts.sort(key=lambda x: (x["since"] is None, x["since"] or 0))
        if not stats:
            pass
        cards.append({
            "id": slugify(f.get("英文名", "")) or str(pg["pageid"]),
            "page": r["page"],
            "pageid": pg["pageid"],
            "name": clean_name(f.get("人物名", r["page"])),
            "jp": strip_tags(f.get("日文名", "")),
            "en": strip_tags(f.get("英文名", "")),
            "race": races,
            "job": jobs,
            "desc": info.get("desc", ""),
            "aliases": r["aliases"],
            "debut": r["debut"],
            "ability_variants": abilities,
            "facts": out_facts,
        })
        if not out_facts:
            stats["no_facts"] += 1

    out_name = "cards-all.jsonl" if mode == "all" else "cards.jsonl"
    with open(os.path.join(DATA, out_name), "w", encoding="utf-8") as fh:
        for c in cards:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    wkname = {w["seq"]: w["title"] for w in works["all"] if w["seq"]}
    if mode != "all":
        for wk, fn in ((6, "cards-preview.md"), (12, "cards-preview-th12.md")):
            md = render_preview(cards, at_work=wk, fix=fix, work_name=wkname.get(wk, ""))
            with open(os.path.join(DATA, fn), "w", encoding="utf-8") as fh:
                fh.write(md)
    # 截断效果对比
    print("\n=== 截断效果（每张卡可见事实数）===")
    for wk in (6, 10, 14, 20):
        tot = sum(1 for c in cards for f in c["facts"]
                  if f["since"] is not None and f["since"] <= wk)
        print(f"  TH{wk:02d}: {tot} 条可见 / 全部 {sum(len(c['facts']) for c in cards)} 条")

    print("\n=== 统计 ===")
    print(f"卡片 {len(cards)} 张，fact 语句 {stats['facts']} 条")
    if stats["facts"]:
        print(f"  可映射 since: {stats['with_since']} "
              f"({stats['with_since']/stats['facts']*100:.1f}%)")
        print(f"  由上文推断补全的陈述: {stats['derived']}")
        print(f"  无出处: {stats['no_src']}；出处未识别: {stats['unknown_src']}")
    print(f"  无 fact 的角色: {stats['no_facts']}")
    print(f"请求数: {mw.requests_made}")
    print(f"已写入 {os.path.join(DATA,'cards.jsonl')}")
    print(f"已写入 {os.path.join(DATA,'cards-preview.md')}")


def render_preview(cards, at_work, limit=8, fix=None, work_name=""):
    by_page = {c["page"]: c for c in cards}
    lines = [f"# 角色卡试做预览（截断到 TH{at_work:02d}，即《{work_name}》发售时点）\n",
             "> 由脚本从 THBWiki wikitext 生成，未经人工修改。"
             "`since` = 该陈述最早可被佐证的作品序号；晚于截断值的陈述被隐藏。"
             "⟪由上文推断⟫ 表示源码省略了主语、由脚本取前一句补全。\n"]
    for page in PREVIEW:
        c = by_page.get(page)
        if not c:
            continue
        if c["debut"] is not None and c["debut"] > at_work:
            continue
        race = c["race"][0]["text"] if c["race"] else "?"
        job = c["job"][0]["text"] if c["job"] else "?"
        lines.append(f"## {c['name']}　{c['jp']}　({c['en']})")
        lines.append(f"种族：{race} | 职业：{job} | "
                     f"初登场：{'主角（TH00 起）' if c['debut'] == 0 else 'TH%02d' % int(c['debut'])} | "
                     f"别名：{'、'.join(c['aliases']) or '—'}")
        if c["desc"]:
            lines.append(f"\n**一句话**：{c['desc']}")
        if c["ability_variants"]:
            lines.append("\n**能力**（括号内为适用作品）：")
            for a in c["ability_variants"]:
                w = "、".join(a["works"])
                lines.append(f"- {a['text']}" + (f"　（{w}）" if w else ""))
        vis = [f for f in c["facts"]
               if f["since"] is not None and f["since"] <= at_work]
        unk = [f for f in c["facts"] if f["since"] is None]
        hid = len(c["facts"]) - len(vis) - len(unk)
        lines.append(f"\n**已知事实**（可见 {len(vis)} 条 / 时间未知 {len(unk)} 条 / 晚于截断隐藏 {hid} 条）：")
        for f in vis[:limit]:
            src = "、".join(clean_text(s["page"], fix) for s in f["sources"][:2])
            lines.append(f"- {f['text']}　`[since={f['since']:g} · {src}]`")
        if unk:
            lines.append("\n*时间未知（出处未能定位到作品轴，暂不参与截断）：*")
            for f in unk[:3]:
                src = "、".join(clean_text(s["page"], fix) for s in f["sources"][:2])
                lines.append(f"- {f['text']}　`[{src}]`")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
