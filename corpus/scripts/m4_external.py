# -*- coding: utf-8 -*-
"""M4：外部官方出版物入库（原地索引，不搬文件）。

来源目录：D:\\BaiduNetdiskDownload\\东方Project官方出版物整合（13 GB）
- .txt/.md  → 全文入库（UTF-8/GBK 自动探测）
- .pdf      → 若有 pypdf 则抽文本，否则只登记路径
- .zip      → 只登记目录清单（不解压）
- .rar      → 只登记路径与大小（无 unrar 工具）
- 图片/扫描 → 只按作品统计数量，等 OCR 管线
"""
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r"D:\BaiduNetdiskDownload\东方Project官方出版物整合"
OUT = os.path.join(ROOT, "data", "external.jsonl")
TEXTS = {".txt", ".md"}


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8(replace)"


def main():
    if not os.path.isdir(SRC):
        sys.exit(f"目录不存在: {SRC}")

    recs, skipped = [], {"img": 0, "other": 0}
    for dirpath, _, names in os.walk(SRC):
        for n in sorted(names):
            path = os.path.join(dirpath, n)
            ext = os.path.splitext(n)[1].lower()
            rel = os.path.relpath(path, SRC).replace("\\", "/")
            work = rel.split("/")[0]
            rec = {"source": rel, "work": work, "title": os.path.splitext(n)[0],
                   "ext": ext.lstrip("."), "path": path, "chars": 0, "text": ""}

            if ext in TEXTS:
                text, enc = read_text(path)
                rec["text"] = text
                rec["chars"] = len(text)
                rec["enc"] = enc
            elif ext == ".pdf":
                try:
                    from pypdf import PdfReader
                    rd = PdfReader(path)
                    text = "\n".join((p.extract_text() or "") for p in rd.pages)
                    rec["text"] = text
                    rec["chars"] = len(text)
                except Exception as e:
                    rec["note"] = f"pdf 抽取失败: {e}"
            elif ext == ".zip":
                try:
                    with zipfile.ZipFile(path) as z:
                        entries = z.namelist()
                    rec["entries"] = len(entries)
                    rec["listing"] = entries[:200]
                except Exception as e:
                    rec["note"] = f"zip 读取失败: {e}"
            elif ext == ".rar":
                rec["note"] = "rar：无解压工具，仅登记"
            elif ext in (".jpg", ".jpeg", ".png", ".bmp", ".webp"):
                skipped["img"] += 1
                continue
            else:
                skipped["other"] += 1
                continue
            recs.append(rec)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        for r in recs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    texts = [r for r in recs if r["chars"]]
    print(f"索引 {len(recs)} 个文件（图片 {skipped['img']} 张、其他 {skipped['other']} 个未入索引）")
    print(f"其中有文本的 {len(texts)} 个，合计 {sum(r['chars'] for r in texts):,} 字符")
    print("\n按作品汇总（文本字符数）：")
    agg = {}
    for r in texts:
        a = agg.setdefault(r["work"], [0, 0])
        a[0] += 1
        a[1] += r["chars"]
    for k, v in sorted(agg.items(), key=lambda x: -x[1][1]):
        print(f"  {v[1]:>9,} 字 / {v[0]:>3} 个文本   {k}")
    print(f"\n→ {OUT}")


if __name__ == "__main__":
    main()
