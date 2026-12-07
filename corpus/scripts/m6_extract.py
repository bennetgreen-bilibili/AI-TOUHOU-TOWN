#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""m6_extract.py — 用本地 Ollama 模型从外部出版物文本里抽取角色/地点设定陈述。

优先级（用户 m00910 定的）：设定集 > 小说 > 漫画（漫画最低，AI 认不准画面）。
  tier 1 设定集：求闻史纪 / 人妖名鉴 / 求闻口授 / 幻存神签 / 记忆中的幻想乡
  tier 2 小说与设定资料：香霖堂 / 儚月抄 / 文果真报 / 文花帖（书籍）/ 访谈（=其他资料）
  tier 3 漫画：茨歌仙 / 铃奈庵 / 醉蝶华 / 三月精 / 智灵奇传 / 妖精大战争等

输出 corpus/data/extracted.jsonl，一行一个 chunk 的结果，可断点续跑。
用法:
  python m6_extract.py --tier 1 --limit 3 --dry      # 只列计划，不调用模型
  python m6_extract.py --tier 1                      # 抽取
  python m6_extract.py --all --workers 2             # 全部按优先级顺序抽取
"""
from __future__ import annotations
import argparse, hashlib, io, json, os, re, sqlite3, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB = os.path.join(DATA, "touhou.db")
EXT = os.path.join(DATA, "external.jsonl")
OUT = os.path.join(DATA, "extracted.jsonl")

OLLAMA = os.environ.get("OLLAMA_HOST", "127.0.0.1:11434")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA

TIER1 = ["求闻史纪", "人妖名鉴", "求闻口授", "幻存神签", "记忆中的幻想乡"]
TIER3 = ["茨歌仙", "铃奈庵", "醉蝶华", "三月精", "智灵奇传", "妖精大战争",
         "妖精", "漫画", "四格"]

CHUNK = 1200          # 每块字符数
OVERLAP = 150


def tier_of(doc) -> int:
    w = (doc.get("work") or "") + " " + (doc.get("title") or "") + " " + (doc.get("path") or "")
    if any(k in w for k in TIER1):
        return 1
    if any(k in w for k in TIER3):
        return 3
    return 2


def load_names():
    """返回 (alias->canon 索引, canon->别名集合, 地名索引, 名单文本)。"""
    con = sqlite3.connect(DB)
    alias2canon, canon_alias = {}, {}
    for page, name, jp, en, card in con.execute(
            "select page,name,jp,en,card_json from characters"):
        if not name:
            continue
        names = {name}
        for alias in (jp, en):
            if alias:
                names.add(alias)
        try:
            card = json.loads(card or "{}")
        except Exception:
            card = {}
        for a in card.get("aliases") or []:
            if a:
                names.add(a)
        # 短名：全名前缀（帕秋莉·诺蕾姬 → 帕秋莉）、去掉“·”前段
        for n in list(names):
            if "·" in n:
                names.add(n.split("·")[0])
            if "・" in n:
                names.add(n.split("・")[0])
        canon_alias[name] = names
        for n in names:
            alias2canon.setdefault(n, name)
    locs = {}
    for (name,) in con.execute("select name from locations"):
        if name:
            locs[name] = name
            locs.setdefault(name.split("（")[0], name)
    con.close()
    return alias2canon, canon_alias, locs


def resolve_name(subj, alias2canon, locs):
    if not subj:
        return None
    if subj in alias2canon:
        return alias2canon[subj]
    if subj in locs:
        return locs[subj]
    # 前缀/包含匹配（唯一命中才接受）
    cands = {v for k, v in alias2canon.items() if len(subj) >= 2 and (k.startswith(subj) or subj.startswith(k))}
    if len(cands) == 1:
        return next(iter(cands))
    cands = {v for k, v in locs.items() if len(subj) >= 2 and (k.startswith(subj) or subj.startswith(k))}
    if len(cands) == 1:
        return next(iter(cands))
    return None


def split_chunks(text: str):
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    if len(text) <= CHUNK:
        return [text]
    paras = text.split("\n")
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 1 > CHUNK and cur:
            chunks.append(cur.strip())
            cur = cur[-OVERLAP:] if OVERLAP else ""
        cur += p + "\n"
    if cur.strip():
        chunks.append(cur.strip())
    return [c for c in chunks if len(c) > 200]


SYS = ("你是东方Project资料整理员。从给定片段中抽取关于角色或地点的设定陈述。"
       "规则：1) 只依据片段明文，不得补充片段外的常识；2) subject 必须从提供的名单中原样选；"
       "3) claim 用一句中文陈述，5-60 字；4) kind ∈ relation/personality/ability/history/setting/item；"
       "5) 片段没有可用信息就返回空数组。只输出 JSON。")


def make_prompt(doc, chunk, names_line, locs_line):
    return (
        f"角色名单（姓名原样使用）：{names_line}\n"
        f"地点名单：{locs_line}\n\n"
        f"出处：《{doc.get('title') or doc.get('path')}》\n\n"
        f"片段：\n{chunk}\n\n"
        '输出格式：{"facts":[{"subject":"名单中的名字","kind":"relation|personality|ability|history|setting|item",'
        '"claim":"陈述","evidence":"原文不超过30字的摘录"}]}'
    )


SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "subject": {"type": "string"},
                    "kind": {"type": "string",
                             "enum": ["relation", "personality", "ability", "history", "setting", "item"]},
                    "claim": {"type": "string"},
                    "evidence": {"type": "string"},
                },
                "required": ["subject", "kind", "claim"],
            },
        }
    },
    "required": ["facts"],
}


def call_ollama(prompt, model, num_ctx=16384, timeout=900):
    import urllib.request
    body = json.dumps({
        "model": model, "stream": False, "think": False,
        "format": SCHEMA,
        "options": {"temperature": 0.1, "num_ctx": num_ctx, "num_predict": 1200},
        "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(OLLAMA + "/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read())
    msg = data.get("message") or {}
    content = msg.get("content") or msg.get("thinking") or ""
    return content, time.time() - t0, data.get("eval_count", 0)


def parse_json(content: str):
    s = content.strip()
    m = re.search(r"\{.*\}", s, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tier", type=int, action="append", default=None, help="只跑这些 tier")
    ap.add_argument("--limit", type=int, default=0, help="最多处理多少个 chunk")
    ap.add_argument("--docs", type=int, default=0, help="最多处理多少篇文档")
    ap.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", "qwen3.5:4b"))
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--chunk", type=int, default=0, help="覆盖默认块大小")
    ap.add_argument("--out", default="", help="输出文件（默认 data/extracted.jsonl）")
    ap.add_argument("--src", default="", help="输入 jsonl，可逗号分隔多个（默认 data/external.jsonl）")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    global CHUNK, OUT
    if args.chunk:
        CHUNK = args.chunk
    if args.out:
        OUT = args.out if os.path.isabs(args.out) else os.path.join(DATA, args.out)

    alias2canon, canon_alias, locs = load_names()
    names_line = "、".join(sorted(canon_alias, key=len)[:220])
    locs_line = "、".join(sorted(locs, key=len)[:110])

    srcs = [x.strip() for x in (args.src or "").split(",") if x.strip()] or [EXT]
    docs = []
    for s_ in srcs:
        p_ = s_ if os.path.isabs(s_) else os.path.join(DATA, s_)
        if not os.path.exists(p_):
            continue
        docs += [json.loads(l) for l in io.open(p_, encoding="utf-8")]
    docs = [d for d in docs if (d.get("chars") or 0) > 0 and (d.get("text") or "").strip()]
    for d in docs:
        d["tier"] = tier_of(d)
    tiers = args.tier or [1, 2, 3]
    docs = [d for d in docs if d["tier"] in tiers]
    docs.sort(key=lambda d: (d["tier"], -(d.get("chars") or 0)))
    if args.docs:
        docs = docs[:args.docs]

    tasks = []
    for d in docs:
        for i, ch in enumerate(split_chunks(d["text"])):
            key = hashlib.sha1(f"{d['path']}#{i}".encode()).hexdigest()[:16]
            tasks.append((key, d, i, ch))

    done = set()
    if os.path.exists(OUT):
        for line in io.open(OUT, encoding="utf-8"):
            try:
                done.add(json.loads(line)["key"])
            except Exception:
                pass
    todo = [t for t in tasks if t[0] not in done]
    if args.limit:
        todo = todo[:args.limit]

    by_tier = {}
    for t in tasks:
        by_tier[t[1]["tier"]] = by_tier.get(t[1]["tier"], 0) + 1
    print(f"文档 {len(docs)} 篇；chunk {len(tasks)}；已完成 {len(tasks)-len([t for t in tasks if t[0] not in done])}；"
          f"本次 {len(todo)}；按 tier {by_tier}", flush=True)
    if args.dry:
        for d in docs[:10]:
            print(f"  [T{d['tier']}] {d.get('chars')}字  {d.get('title') or d.get('path')}")
        return

    def run(task):
        key, d, i, ch = task
        try:
            content, secs, toks = call_ollama(make_prompt(d, ch, names_line, locs_line), args.model, num_ctx=args.ctx)
        except Exception as e:
            return {"key": key, "path": d["path"], "tier": d["tier"], "chunk": i,
                    "error": repr(e)[:200], "facts": []}
        obj = parse_json(content) or {"facts": []}
        facts, dropped = [], 0
        for f in obj.get("facts", []):
            subj = (f.get("subject") or "").strip()
            canon = resolve_name(subj, alias2canon, locs)
            if not canon:
                dropped += 1
                continue
            claim = re.sub(r"\s+", " ", (f.get("claim") or "")).strip()
            if not (4 <= len(claim) <= 120):
                dropped += 1
                continue
            ev = (f.get("evidence") or "")[:60].strip()
            # 证据校验：主角名必须在片段里出现，否则多半是张冠李戴
            alts = canon_alias.get(canon) or {canon}
            if not any(a and a in ch for a in alts):
                dropped += 1
                continue
            ev_ok = bool(ev) and (ev in ch or re.sub(r"\s+", "", ev) in re.sub(r"\s+", "", ch))
            facts.append({"subject": canon, "kind": f.get("kind") or "setting",
                          "claim": claim, "evidence": ev, "ev_ok": ev_ok})
        return {"key": key, "path": d["path"], "title": d.get("title"), "work": d.get("work"),
                "tier": d["tier"], "chunk": i, "doc_chars": d.get("chars"),
                "secs": round(secs, 1), "toks": toks, "dropped": dropped, "facts": facts}

    n_ok = n_fact = 0
    t0 = time.time()
    with io.open(OUT, "a", encoding="utf-8") as fo, ThreadPoolExecutor(args.workers) as ex:
        for res in ex.map(run, todo):
            fo.write(json.dumps(res, ensure_ascii=False) + "\n")
            fo.flush()
            n_ok += 1
            n_fact += len(res["facts"])
            if n_ok % 5 == 0:
                el = time.time() - t0
                print(f"  {n_ok}/{len(todo)}  facts={n_fact}  {el/n_ok:.1f}s/chunk", flush=True)
    print(f"完成 {n_ok} chunk，{n_fact} 条事实，{time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
