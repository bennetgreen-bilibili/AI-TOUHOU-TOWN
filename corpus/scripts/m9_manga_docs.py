#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m9_manga_docs.py — 把 m8_vlm_ocr.py 的逐页转写结果按「压缩包 = 一话/一卷」拼成文档。

输出 corpus/data/external-manga.jsonl，字段与 external.jsonl 对齐
（source/work/title/ext/chars/path/note/text），外加 pages。
这样 m6_extract.py 能直接读（--src 支持多个文件），tier_of() 会按「茨歌仙/铃奈庵…」判为 tier 3。

系列名从压缩包**完整路径**里找，因为很多包被放在「第X话」「新」这类章节目录下，
只用父目录名会拼错书名（实测出现过 book 全是「新」的情况）。
"""
from __future__ import annotations
import io, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OCR = os.path.join(DATA, "ocr.jsonl")
OUT = os.path.join(DATA, "external-manga.jsonl")

SERIES = [
    ("茨歌仙", "东方茨歌仙 ～ Wild and Horned Hermit"),
    ("铃奈庵", "东方铃奈庵 ～ Forbidden Scrollery"),
    ("醉蝶华", "东方醉蝶华 ～ 食莲者们的醉醒"),
    ("智灵奇传", "东方智灵奇传 犯规侦探觉"),
    ("三月精", "东方三月精"),
    ("四月精", "东方四月精"),
    ("儚月抄", "东方儚月抄"),
    ("妖精大战争", "妖精大战争"),
    ("文花帖", "东方文花帖"),
    ("求闻", "求闻史纪"),
    ("香霖堂", "东方香霖堂"),
    ("人妖名鉴", "东方Project人妖名鉴"),
    ("紫香花", "东方紫香花"),
    ("梦月抄", "东方梦月抄"),
    ("M-1", "东方M-1"),
    ("巫女", "东方巫女"),
    ("四格", "东方四格"),
]


def series_of(path: str) -> str:
    for key, name in SERIES:
        if key.lower() in path.lower():
            return name
    return "未分类漫画"


def natural(name: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def main():
    docs = {}
    for line in io.open(OCR, encoding="utf-8"):
        d = json.loads(line)
        if not d.get("text"):
            continue
        arc = d["arc"]
        key = arc
        docs.setdefault(key, []).append((natural(str(d.get("page", ""))), d["text"]))

    out = []
    for arc, pages in sorted(docs.items()):
        pages.sort(key=lambda x: x[0])
        text = "\n\n".join(t for _, t in pages)
        if len(re.sub(r"\s", "", text)) < 150:
            continue
        out.append({
            "source": "manga_ocr",
            "work": series_of(arc),
            "title": os.path.splitext(os.path.basename(arc))[0][:60],
            "ext": os.path.splitext(arc)[1].lower(),
            "chars": len(re.sub(r"\s", "", text)),
            "path": arc,
            "note": f"VLM 转写 {len(pages)} 页",
            "pages": len(pages),
            "text": text,
        })

    with io.open(OUT, "w", encoding="utf-8") as f:
        for d in out:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    tot = sum(d["chars"] for d in out)
    by = {}
    for d in out:
        by[d["work"]] = by.get(d["work"], 0) + d["chars"]
    sys.stdout.write(f"文档 {len(out)} 篇，{tot} 字 -> {OUT}\n")
    for w, c in sorted(by.items(), key=lambda x: -x[1]):
        sys.stdout.write(f"  {c:>7} {w}\n")


if __name__ == "__main__":
    main()
