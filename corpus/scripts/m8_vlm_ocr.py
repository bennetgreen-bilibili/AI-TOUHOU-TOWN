#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m8_vlm_ocr.py — 用本地多模态模型（qwen3.5:4b）把中文漫画扫图整页转成文本。

思路：qwen3.5 原生支持图片（/api/chat 的 images 字段），把页面缩到 1000px 宽，
让它按「从右到左、从上到下的顺序抄写中文」。实测 2 s/页、几乎逐句正确；
Tesseract 面对竖排手写体气泡完全不可用，已弃用。

落盘策略：解压临时目录放在 D 盘（CORPUS_TMP，默认 D:\TOUHOU_CORPUS_TMP），
**每个压缩包处理完即删**，避免 C 盘被 8 GB 扫图撑爆（2026-12-05 踩过 WinError 112）。
断点续跑：key = sha1(f"{arc}#{相对路径}")，已完成的页连同「无文字」页都记在 ocr.jsonl。
"""
from __future__ import annotations
import argparse, base64, hashlib, io, json, os, re, shutil, subprocess, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib import request as urlreq

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
TMP = os.environ.get("CORPUS_TMP", r"D:\TOUHOU_CORPUS_TMP")
SRC_ROOT = r"D:\BaiduNetdiskDownload\东方Project官方出版物整合"
OUT = os.path.join(DATA, "ocr.jsonl")
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
MODEL = os.environ.get("VLM_MODEL", "qwen3.5:4b")
WIDTH = 1000
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
PROMPT = ("只抄写图中的中文文字，按从右到左、从上到下的顺序，每行一句，"
          "不要解释、不要翻译、不要脑补；如果图中没有中文，只回复：无")
SKIP_PARTS = {"日文原版扫图", "原", "生肉", "原版", "raw", "Raw"}


def is_japanese(path: str) -> bool:
    parts = re.split(r"[\\/]", path)
    if any(p in SKIP_PARTS for p in parts):
        return True
    return "日文" in path or "日本" in path


def archives(only: str = ""):
    out = []
    for dirpath, dirs, files in os.walk(SRC_ROOT):
        if is_japanese(dirpath):
            dirs[:] = []
            continue
        for fn in files:
            if fn.lower().endswith((".rar", ".zip")):
                p = os.path.join(dirpath, fn)
                if only and only not in p:
                    continue
                out.append(p)
    out.sort()
    return out


def list_images(arc: str):
    """列出压缩包里的图片相对路径（不解压）。zip 用 zipfile，rar 用 bsdtar。"""
    names = []
    try:
        if arc.lower().endswith(".zip"):
            with zipfile.ZipFile(arc) as z:
                names = [n for n in z.namelist() if n.lower().endswith(IMG_EXT)]
        else:
            r = subprocess.run(["tar", "-tf", arc], capture_output=True, text=True,
                               errors="replace")
            if r.returncode != 0:
                return []
            names = [n.strip() for n in r.stdout.splitlines() if n.strip().lower().endswith(IMG_EXT)]
    except Exception:
        return []
    return sorted(names)


def extract(arc: str, dst: str) -> bool:
    os.makedirs(dst, exist_ok=True)
    try:
        if arc.lower().endswith(".zip"):
            with zipfile.ZipFile(arc) as z:
                for n in z.namelist():
                    if n.lower().endswith(IMG_EXT):
                        target = os.path.join(dst, n)
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with z.open(n) as src, open(target, "wb") as f:
                            shutil.copyfileobj(src, f)
        else:
            r = subprocess.run(["tar", "-xf", arc, "-C", dst], capture_output=True)
            return r.returncode == 0
    except Exception:
        return False
    return True


def ocr_page(path: str):
    im = Image.open(path).convert("RGB")
    if im.width > WIDTH:
        im = im.resize((WIDTH, round(im.height * WIDTH / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode()
    body = json.dumps({
        "model": MODEL, "stream": False, "think": False,
        "options": {"temperature": 0, "num_predict": 420},
        "messages": [{"role": "user", "content": PROMPT, "images": [b64]}],
        "keep_alive": "30m",
    }).encode()
    req = urlreq.Request(OLLAMA + "/api/chat", data=body,
                         headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urlreq.urlopen(req, timeout=900) as r:
        d = json.loads(r.read())
    msg = d.get("message") or {}
    txt = (msg.get("content") or msg.get("thinking") or "").strip()
    return re.sub(r"\n{3,}", "\n\n", txt), time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0, help="本次最多处理多少页")
    ap.add_argument("--only", default="", help="只处理路径含该子串的压缩包")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    arcs = archives(a.only)
    done = set()
    if os.path.exists(OUT):
        for line in io.open(OUT, encoding="utf-8"):
            try:
                done.add(json.loads(line)["key"])
            except Exception:
                pass

    todo_total = 0
    plans = []
    for arc in arcs:
        names = list_images(arc)
        pend = [(n, hashlib.sha1(f"{arc}#{n}".encode("utf-8")).hexdigest()[:16])
                for n in names]
        pend = [(n, k) for n, k in pend if k not in done]
        todo_total += len(pend)
        if pend:
            plans.append((arc, pend))
    print(f"压缩包 {len(arcs)} 个，待识别 {todo_total} 页，已完成 {len(done)} 页", flush=True)
    if a.dry:
        for arc, pend in plans[:5]:
            print(" ", len(pend), os.path.basename(os.path.dirname(arc)), os.path.basename(arc))
        return

    n = c = 0
    t0 = time.time()
    budget = a.limit or 10 ** 9
    with io.open(OUT, "a", encoding="utf-8") as fo:
        for arc, pend in plans:
            if n >= budget:
                break
            pend = pend[: budget - n]
            book = os.path.basename(os.path.dirname(arc))
            dst = os.path.join(TMP, hashlib.sha1(arc.encode("utf-8")).hexdigest()[:12])
            shutil.rmtree(dst, ignore_errors=True)
            if not extract(arc, dst):
                print("  解压失败:", arc, flush=True)
                shutil.rmtree(dst, ignore_errors=True)
                continue
            try:
                with ThreadPoolExecutor(a.workers) as ex:
                    futs = {}
                    for rel, key in pend:
                        p = os.path.join(dst, rel)
                        if not os.path.exists(p):
                            futs[key] = ex.submit(lambda: ("", 0.0))
                        else:
                            futs[key] = ex.submit(ocr_page, p)
                    for rel, key in pend:
                        fut = futs[key]
                        try:
                            text, secs = fut.result()
                        except Exception as e:
                            text, secs = "", 0.0
                            fo.write(json.dumps({"key": key, "arc": arc, "book": book,
                                                 "page": rel, "error": repr(e)[:160],
                                                 "text": ""}, ensure_ascii=False) + "\n")
                            fo.flush()
                            n += 1
                            continue
                        if text in ("无", "無") or len(re.sub(r"\s", "", text)) < 2:
                            text = ""
                        fo.write(json.dumps({"key": key, "arc": arc, "book": book,
                                             "page": rel, "chars": len(re.sub(r"\s", "", text)),
                                             "text": text, "secs": round(secs, 1)},
                                            ensure_ascii=False) + "\n")
                        fo.flush()
                        n += 1
                        c += len(re.sub(r"\s", "", text))
                        if n % 10 == 0:
                            print(f"  {n}/{todo_total} 页 {c} 字 {(time.time()-t0)/n:.1f}s/页", flush=True)
            finally:
                shutil.rmtree(dst, ignore_errors=True)
    print(f"完成 {n} 页，{c} 字，{time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
