# -*- coding: utf-8 -*-
"""本地 Ollama 客户端：重活（抽取/归类/摘要）交给本机模型，省云端 token。

用法：
    python corpus/scripts/local_llm.py --file x.txt --task extract
    python corpus/scripts/local_llm.py --text "..." --prompt "..."

环境变量：OLLAMA_HOST（默认 127.0.0.1:11434）、OLLAMA_MODEL（默认 qwen3.5:9b）
"""
import argparse
import io
import json
import os
import sys
import time
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

HOST = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:9b")
URL = f"http://{HOST}/api/chat"


def chat(messages, model=MODEL, fmt=None, temperature=0.2, num_ctx=8192, timeout=600, think=False):
    body = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": think,
        "options": {"temperature": temperature, "num_ctx": num_ctx},
    }
    if fmt:
        body["format"] = fmt
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8"))
    msg = data.get("message", {}).get("content", "")
    return msg, time.time() - t0, data.get("eval_count", 0)


def json_task(text, instruction, model=MODEL, num_ctx=8192):
    """要求模型返回 JSON；失败时返回 {"error": ...} 而不是抛异常。"""
    schema = {
        "type": "object",
        "properties": {"items": {"type": "array", "items": {"type": "object"}}},
        "required": ["items"],
    }
    msg, secs, toks = chat(
        [{"role": "system", "content": instruction},
         {"role": "user", "content": text}],
        model=model, fmt=schema, num_ctx=num_ctx)
    try:
        out = json.loads(msg)
    except Exception:
        out = {"error": "invalid json", "raw": msg[:500]}
    return out, secs, toks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--text")
    ap.add_argument("--prompt", default="请用中文概括这段文字的核心设定信息，分条列出。")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--max-chars", type=int, default=6000)
    a = ap.parse_args()

    text = a.text
    if a.file:
        raw = open(a.file, "rb").read()
        for enc in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
    text = (text or "")[: a.max_chars]
    msg, secs, toks = chat(
        [{"role": "system", "content": a.prompt},
         {"role": "user", "content": text}],
        model=a.model)
    print(msg)
    print(f"\n[{a.model}] {secs:.1f}s, {toks} tok, {toks / max(secs, .001):.1f} tok/s", file=sys.stderr)


if __name__ == "__main__":
    main()
