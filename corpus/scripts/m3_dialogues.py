# -*- coding: utf-8 -*-
"""M3a：游戏对话入库（ns=508，中日对照页）。

对话页是 THBWiki 扩展的自定义行格式（__DIALOGUE__）：
  char <角色> / ja <日文> / zh <中文> / status <场景事件> / bgm / remark / name
因此可以直接按行解析，不需要 HTML。
"""
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from mw import MW

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
KEYS = {"char", "ja", "zh", "status", "bgm", "remark", "name", "se", "gap"}


def clean(s):
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S)
    s = re.sub(r"<ref[^>]*/>", "", s)
    return s.strip()


def parse_page(text):
    """返回 {sections:[{stage, turns, events}], header:{}}"""
    header = {}
    hm = re.search(r"\{\{游戏对话提示头部(.*?)\}\}", text, re.S)
    if hm:
        for k, v in re.findall(r"\|([^=|]+)=([^\n|]*)", hm.group(1)):
            header[k.strip()] = v.strip()

    sections, turns, events = [], [], []
    stage, cur_key, buf = "开场", None, []

    def flush():
        nonlocal cur_key, buf
        if cur_key is None:
            buf = []
            return
        val = clean("\n".join(buf)).strip()
        buf = []
        if cur_key == "char":
            if val:
                turns.append({"speaker": val.replace("[[", "").replace("]]", ""),
                              "ja": "", "zh": ""})
        elif cur_key == "ja":
            if turns:
                turns[-1]["ja"] = val
        elif cur_key == "zh":
            if turns:
                turns[-1]["zh"] = val
        elif cur_key == "status":
            if val:
                events.append(val)
        elif cur_key in ("bgm",):
            if val:
                events.append("BGM: " + val)
        elif cur_key == "name":
            events.append("称号: " + val.replace("\n", " "))
        cur_key = None

    def new_turn(**kw):
        return kw

    for raw in text.split("\n"):
        line = raw.rstrip()
        s = line.strip()
        sm = re.match(r"^==\s*(.+?)\s*==$", s)
        if sm:
            flush()
            if turns or events:
                sections.append({"stage": stage, "turns": turns, "events": events})
            stage, turns, events = sm.group(1), [], []
            continue
        if s in KEYS:
            flush()
            cur_key = s
            continue
        if cur_key is not None:
            buf.append(line)
    flush()
    if turns or events:
        sections.append({"stage": stage, "turns": turns, "events": events})
    return {"header": header, "sections": sections}


def main():
    mw = MW()
    works = json.load(open(os.path.join(DATA, "works.json"), encoding="utf-8"))
    main_works = works["main"]
    out = []
    stats = []
    for w in main_works:
        seq, name = w["seq"], w["title"]
        titles, cont = [], {}
        while True:
            j = mw.call(action="query", list="allpages", apnamespace=508,
                        apprefix=f"{name}/", aplimit=500, **cont)
            titles += [p["title"] for p in j["query"]["allpages"]]
            if "continue" not in j:
                break
            cont = j["continue"]
        titles = [t for t in titles if t.endswith("/中日对照")]
        data = mw.pages_wikitext(titles) if titles else {}
        npages = nturns = 0
        for t, pg in data.items():
            route = t.split("/", 1)[1][: -len("/中日对照")]
            parsed = parse_page(pg["text"])
            turns = [x for s in parsed["sections"] for x in s["turns"] if x["zh"] or x["ja"]]
            nturns += len(turns)
            npages += 1
            out.append({
                "work": seq, "work_name": name, "page": t, "route": route,
                "header": parsed["header"],
                "sections": [{"stage": s["stage"], "turns": s["turns"], "events": s["events"]}
                             for s in parsed["sections"] if s["turns"] or s["events"]],
            })
        stats.append((seq, name, npages, nturns,
                      len(mw.pages_wikitext(titles) if False else {})))
        print(f"TH{seq:02d} {name}: {npages} 页 / {nturns} 句")

    with open(os.path.join(DATA, "dialogues.jsonl"), "w", encoding="utf-8") as fh:
        for r in out:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    total_turns = sum(len(x["turns"]) for r in out for x in r["sections"])
    chars = {}
    for r in out:
        for s in r["sections"]:
            for t in s["turns"]:
                chars[t["speaker"]] = chars.get(t["speaker"], 0) + 1
    print(f"\n合计 {len(out)} 页 / {total_turns} 句")
    print(f"发言角色 {len(chars)} 个；Top10:")
    for k, v in sorted(chars.items(), key=lambda x: -x[1])[:10]:
        print(f"  {v:5d}  {k}")
    print(f"请求数: {mw.requests_made}")
    print(f"已写入 {os.path.join(DATA,'dialogues.jsonl')}")


if __name__ == "__main__":
    main()
