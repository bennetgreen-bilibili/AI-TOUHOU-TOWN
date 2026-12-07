# -*- coding: utf-8 -*-
"""给关系网里「没有边」的角色补关系：从 THBWiki 页面正文里找他们和别人的关系。

做法（不调模型，可审计）：
  1. 读 relations.json 找孤立角色（139 人里没有边的）；
  2. 批量取这些页面（外加八云紫，用来做手工日程依据）的 wikitext；
  3. 按句切分，句子里同时出现「本人 + 另一个角色名 + 关系词」就记一条；
     关系词映射到 family/servant/rival/friend/colleague/teacher/neighbor；
  4. 「人际关系」小节的行（- [[某人]]：说明）单独抽，可信度最高；
  5. 合并进 relations.json：edges 加 source=thbwiki，labels 带原文引句。

输出另存 corpus/data/relations-lore.json，方便单独审阅。
"""
from __future__ import annotations

import io
import json
import os
import re
import sqlite3
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))
DB = os.path.join(DATA, "touhou.db")
REL = os.path.join(DATA, "relations.json")
OUT = os.path.join(DATA, "relations-lore.json")
UA = {"User-Agent": "TouhouTownCorpus/1.0 (local research; contact unavailable)"}
API = "https://thwiki.cc/api.php"

KIND = [
    ("姐妹", "family"), ("姊妹", "family"), ("哥哥", "family"), ("弟弟", "family"),
    ("妹妹", "family"), ("姐姐", "family"), ("双胞胎", "family"), ("家人", "family"),
    ("父亲", "family"), ("母亲", "family"), ("女儿", "family"), ("孙子", "family"),
    ("主人", "servant"), ("女仆", "servant"), ("式神", "servant"), ("部下", "servant"),
    ("属下", "servant"), ("上司", "servant"), ("仆从", "servant"), ("侍奉", "servant"),
    ("弟子", "teacher"), ("老师", "teacher"), ("师傅", "teacher"), ("师父", "teacher"),
    ("宿敌", "rival"), ("仇敌", "rival"), ("敌对", "rival"), ("天敌", "rival"),
    ("朋友", "friend"), ("友人", "friend"), ("好友", "friend"), ("同伴", "friend"),
    ("同僚", "colleague"), ("同事", "colleague"), ("同伴", "colleague"),
    ("恋人", "love"), ("夫妻", "love"), ("妻子", "love"), ("丈夫", "love"),
    ("邻居", "neighbor"), ("同乡", "neighbor"),
    ("来往", "friend"), ("相识", "friend"), ("认识", "friend"),
    ("争吵", "rival"), ("不和", "rival"), ("上下级", "servant"), ("照顾", "friend"),
]

GROUPS = [
    ("servant", ["主人", "女仆", "式神", "部下", "属下", "上司", "仆从", "侍奉", "宠物", "士兵"]),
    ("teacher", ["师父", "师傅", "老师", "弟子"]),
    ("family", ["姐妹", "姊妹", "哥哥", "弟弟", "妹妹", "姐姐", "双胞胎", "家人",
                "父亲", "母亲", "女儿", "妻子", "丈夫"]),
    ("rival", ["宿敌", "仇敌", "敌对", "天敌", "争吵", "不和"]),
    ("friend", ["朋友", "友人", "好友", "同伴", "来往", "相识", "认识", "照顾"]),
    ("love", ["恋人", "夫妻"]),
    ("neighbor", ["邻居", "同乡"]),
]


_SCHED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "demo",
                      "concordia-touhou", "routines6.json")
try:
    NAMES = set(json.load(io.open(_SCHED, encoding="utf-8"))["characters"])
except Exception:
    NAMES = set()


def clean_wiki(t: str) -> str:
    # 1) 先保留 fact 模板正文（这一步必须在删模板之前）
    prev = None
    while prev != t:
        prev = t
        t = re.sub(r"\{\{\s*fact\s*\|([^{}|]*)\|[^{}]*\}\}", r"\1", t)
    # 2) {{角色名}} 展开成名字，其它模板删掉
    def _tmpl(m):
        inner = m.group(1).strip()
        return inner if inner in NAMES else ""

    t = re.sub(r"\{\{([^{}]*)\}\}", _tmpl, t)
    prev = None
    while prev != t:
        prev = t
        t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    # 3) [[X|Y]] -> Y, [[X]] -> X（Y 为空时用 X）
    def _link(m):
        target = m.group(1).strip()
        disp = (m.group(2) or "").strip()
        return disp or target

    t = re.sub(r"\[\[([^\]\|]+)(?:\|([^\]]*))?\]\]", _link, t)
    return t


EXCLUDE = re.compile(r"二次创作|游戏|符卡|音乐|出场|立绘|图像|注释|参考|导航|外部|画廊|语音|设计|主题曲")


def sections(text: str) -> list[tuple[str, str]]:
    """按 == 标题 == 切段，返回 [(标题, 正文)]。"""
    out, cur, buf = [], "", []
    for line in text.splitlines():
        m = re.match(r"^={2,}\s*(.+?)\s*={2,}\s*$", line)
        if m:
            if cur:
                out.append((cur, "\n".join(buf)))
            cur, buf = m.group(1), []
        else:
            buf.append(line)
    if cur:
        out.append((cur, "\n".join(buf)))
    return out


def api(params: dict) -> dict:
    q = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
    req = urllib.request.Request(f"{API}?{q}", headers=UA)
    return json.load(urllib.request.urlopen(req, timeout=60))


def fetch_pages(titles: list[str]) -> dict[str, str]:
    out = {}
    for i in range(0, len(titles), 20):
        chunk = titles[i:i + 20]
        d = api({"action": "query", "prop": "revisions", "rvslots": "main",
                 "rvprop": "content", "titles": "|".join(chunk), "redirects": "1"})
        for p in d.get("query", {}).get("pages") or []:
            try:
                out[p["title"]] = p["revisions"][0]["slots"]["main"]["content"]
            except Exception:
                continue
    return out


def load_alias() -> dict[str, str]:
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT name, jp, en, card_json FROM characters").fetchall()
    con.close()
    alias = {}
    for name, jp, en, cj in rows:
        canon = re.sub(r"\s*[（(][^)）]*[)）]\s*", "", name or "").strip()
        if not canon:
            continue
        alias[canon] = canon
        for k in (jp, en):
            k = (k or "").strip()
            if k:
                alias.setdefault(k, canon)
        if cj:
            try:
                for a in json.loads(cj).get("aliases") or []:
                    a = str(a).strip()
                    if a:
                        alias.setdefault(a, canon)
            except Exception:
                pass
    return alias


def kind_of(sentence: str) -> str:
    for w, k in KIND:
        if w in sentence:
            return k
    return ""


def main() -> None:
    rel = json.load(io.open(REL, encoding="utf-8"))
    deg = set()
    for e in rel["edges"]:
        deg.add(e["a"])
        deg.add(e["b"])

    cast = re.sub(r"\s*[（(].*", "", " ".join([]))  # noqa
    sched = json.load(io.open(os.path.join(
        HERE, "..", "demo", "concordia-touhou", "routines6.json"), encoding="utf-8"))
    names = list(sched["characters"].keys())
    isolated = [n for n in names if n not in deg]
    print(f"孤立 {len(isolated)} 人：{'、'.join(isolated)}")

    alias = load_alias()
    all_names = sorted({alias.get(n, n) for n in names} - set(isolated), key=len, reverse=True)

    # 页面：孤立角色 + 八云紫（手工日程依据）
    targets = isolated + [n for n in ("八云紫",) if n not in isolated]
    pages = fetch_pages(targets)
    print(f"取到页面 {len(pages)}/{len(targets)}")

    found: dict[str, list[dict]] = {}
    quotes: dict[str, list[str]] = {}
    for title, text in pages.items():
        me = alias.get(title, title)
        hits = []
        text = clean_wiki(text)
        for title2, body in sections(text):
            if EXCLUDE.search(title2 or ""):
                continue
            for s in re.split(r"(?<=[。！？])", body):
                s = s.strip()
                if len(s) < 8 or len(s) > 300:
                    continue
                in_rel = "人际关系" in (title2 or "")
                if not in_rel and me not in s and title not in s:
                    continue
                pick = None
                for nm in all_names:
                    if not nm or nm == me or nm not in s:
                        continue
                    i = s.find(nm)
                    for kind, words in GROUPS:
                        hits_w = [w for w in words if w in s and abs(s.find(w) - i) <= 60]
                        if hits_w:
                            pick = (nm, kind)
                            break
                    if pick:
                        break
                if pick:
                    hits.append({"other": alias.get(pick[0], pick[0]), "kind": pick[1],
                                 "quote": s[:140], "sec": title2 or "正文"})
        if hits:
            found[me] = hits
            quotes[me] = [h["quote"] for h in hits[:5]]

    # 合并进 relations.json
    for me, hits in found.items():
        cnt: dict[tuple[str, str], int] = {}
        for h in hits:
            key = (h["other"], h["kind"])
            cnt[key] = cnt.get(key, 0) + 1
        for (other, k), n in cnt.items():
            pair = tuple(sorted((me, other)))
            rel["edges"].append({"a": pair[0], "b": pair[1], "strength": min(30, 8 * n),
                                 "adjacent": 0, "co": 0, "ab": 0, "ba": 0,
                                 "works": [], "source": "thbwiki"})
            rel["labels"].append({"a": me, "b": other, "kind": k,
                                  "claim": next(h["quote"] for h in hits
                                                if h["other"] == other and h["kind"] == k),
                                  "source": f"THBWiki:{me}"})

    json.dump({"found": found, "quotes": quotes}, io.open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    has = set()
    for e in rel["edges"]:
        has.add(e["a"])
        has.add(e["b"])
    still = [n for n in isolated if n not in has]
    print(f"补到 {len(found)} 人｜仍孤立 {len(still)}：{'、'.join(still)}")
    for me, hits in list(found.items())[:8]:
        print(f"  {me}: " + "、".join(f"{h['other']}({h['kind']})" for h in hits[:3]))

    # 回写（先备份）
    bak = REL + ".bak"
    if not os.path.exists(bak):
        io.open(bak, "w", encoding="utf-8").write(io.open(REL, encoding="utf-8").read())
    json.dump(rel, io.open(REL, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"已写回 {REL}（边 {len(rel['edges'])}，标签 {len(rel['labels'])}）")


if __name__ == "__main__":
    main()
