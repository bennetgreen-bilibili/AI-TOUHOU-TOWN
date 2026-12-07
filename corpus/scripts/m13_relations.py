# -*- coding: utf-8 -*-
"""从 23,148 句游戏对话里挖人物关系网。

关系不是「谁认识谁」这种二元，而是三个可量化的信号：
  · 同场（同一个 Stage 里都出现过）—— 认识 / 有交集
  · 对话相邻（A 说完 B 接话）        —— 真的在对话
  · 提起（A 的台词里出现 B 的名字）  —— 单方面的关注 / 依赖 / 敌意

输出 relations.json：
  edges: [{a, b, strength, adjacent, co, ab, ba, works}]
  labels: [{a, b, kind, claim, source}]   # 家人/主从/同僚/宿敌，来自设定陈述 + 手写表
  top: {name: [{other, strength, kind}]}  # 每个人的前几名

strength 是 -1..1 的归一化亲密度（先只做正向，敌意靠 kind=rival 标），
相邻对话权重 3、同场 1、单向提起 2（双方各算）。
"""
from __future__ import annotations

import io
import json
import os
import re
import sqlite3
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))
DB = os.path.join(DATA, "touhou.db")
DIALOGUES = os.path.join(DATA, "dialogues.jsonl")
OUT = os.path.join(DATA, "relations.json")

# 设定里明确的关系（手写，宁可少不可错）；kind: family/servant/rival/friend/colleague/teacher
CANON = [
    ("蕾米莉亚·斯卡蕾特", "芙兰朵露·斯卡蕾特", "family", "姐妹"),
    ("十六夜咲夜", "蕾米莉亚·斯卡蕾特", "servant", "红魔馆的女仆长与主人"),
    ("十六夜咲夜", "芙兰朵露·斯卡蕾特", "servant", "照顾二小姐"),
    ("红美铃", "十六夜咲夜", "colleague", "同为红魔馆门卫/女仆"),
    ("帕秋莉·诺蕾姬", "蕾米莉亚·斯卡蕾特", "friend", "红魔馆的住客与主人"),
    ("帕秋莉·诺蕾姬", "小恶魔", "servant", "图书馆的主人与其使魔"),
    ("西行寺幽幽子", "魂魄妖梦", "servant", "白玉楼的主人与其庭师"),
    ("魂魄妖梦", "魂魄妖忌", "family", "祖孙"),
    ("八云紫", "八云蓝", "servant", "式神与主人"),
    ("八云蓝", "橙", "servant", "式神与式神的式神"),
    ("八云紫", "橙", "servant", "间接照看"),
    ("茨木华扇", "伊吹萃香", "friend", "同为鬼之四天王"),
    ("星熊勇仪", "伊吹萃香", "friend", "同为鬼之四天王"),
    ("东风谷早苗", "八坂神奈子", "servant", "守矢神社的巫女与神"),
    ("东风谷早苗", "洩矢诹访子", "servant", "守矢神社的巫女与神"),
    ("圣白莲", "云居一轮", "colleague", "命莲寺的僧侣"),
    ("圣白莲", "村纱水蜜", "colleague", "命莲寺的僧侣"),
    ("丰聪耳神子", "物部布都", "servant", "神灵庙的道士与随从"),
    ("丰聪耳神子", "苏我屠自古", "servant", "神灵庙的道士与随从"),
    ("藤原妹红", "蓬莱山辉夜", "rival", "千年宿敌"),
    ("蓬莱山辉夜", "八意永琳", "servant", "永远亭的公主与药师"),
    ("因幡帝", "八意永琳", "servant", "永远亭的兔子"),
    ("博丽灵梦", "伊吹萃香", "friend", "神社的常客"),
    ("博丽灵梦", "雾雨魔理沙", "friend", "同为解决异变者"),
    ("雾雨魔理沙", "森近霖之助", "friend", "香霖堂的老相识"),
    ("上白泽慧音", "藤原妹红", "friend", "人里与竹林的旧识"),
    ("上白泽慧音", "稗田阿求", "colleague", "寺子屋与稗田家"),
    ("本居小铃", "稗田阿求", "friend", "铃奈庵与稗田家"),
    ("射命丸文", "犬走椛", "colleague", "天狗同僚"),
    ("射命丸文", "姬海棠果", "colleague", "天狗记者同行"),
    ("饭纲丸龙", "射命丸文", "servant", "天狗的上司与部下"),
    ("古明地觉", "古明地恋", "family", "姐妹"),
    ("古明地觉", "火焰猫燐", "servant", "地灵殿的主人与其宠物"),
    ("古明地觉", "灵乌路空", "servant", "地灵殿的主人与其宠物"),
    ("四季映姬·夜摩仙那度", "小野塚小町", "colleague", "阎魔与死神"),
    ("八意永琳", "铃仙·优昙华院·因幡", "servant", "永远亭的药师与月兔"),
]


def clean(n: str) -> str:
    n = re.sub(r"\s*ruby-[a-z]+\s*", "", n or "")
    n = re.sub(r"\s*[（(][^)）]*[)）]\s*", "", n)
    return n.strip()


def load_names() -> dict[str, str]:
    """返回 {各种写法: 规范名}。"""
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT name, jp, en, card_json FROM characters").fetchall()
    con.close()
    alias: dict[str, str] = {}
    for name, jp, en, cj in rows:
        canon = clean(name)
        alias[canon] = canon
        for k in (name, jp, en):
            k = clean(k or "")
            if k:
                alias.setdefault(k, canon)
        if cj:
            try:
                d = json.loads(cj)
                for a in d.get("aliases") or []:
                    a = clean(str(a))
                    if a:
                        alias.setdefault(a, canon)
            except Exception:
                pass
    return alias


def main() -> None:
    alias = load_names()
    names = sorted({v for v in alias.values()}, key=len, reverse=True)

    adj = defaultdict(int)          # 相邻对话
    co = defaultdict(int)           # 同场
    ab = defaultdict(int)           # A 提起 B
    works = defaultdict(set)
    lines = 0

    with io.open(DIALOGUES, encoding="utf-8") as f:
        for raw in f:
            rec = json.loads(raw)
            work = rec.get("work_name") or rec.get("work")
            lines += 1
            for sec in rec.get("sections") or []:
                turns = sec.get("turns") or []
                speakers = []
                for t in turns:
                    sp = clean(t.get("speaker", ""))
                    if sp in alias:
                        speakers.append(alias[sp])
                uniq = sorted(set(speakers))
                for i in range(len(uniq)):
                    for j in range(i + 1, len(uniq)):
                        co[(uniq[i], uniq[j])] += 1
                        works[(uniq[i], uniq[j])].add(work)
                # 相邻
                prev = None
                seen = set()
                for sp in speakers:
                    if prev and prev != sp:
                        k = tuple(sorted((prev, sp)))
                        if k not in seen:
                            adj[k] += 1
                            seen.add(k)
                        works[k].add(work)
                    prev = sp
                # 提起
                for t in turns:
                    sp = clean(t.get("speaker", ""))
                    sp = alias.get(sp)
                    if not sp:
                        continue
                    text = (t.get("zh") or "") + (t.get("ja") or "")
                    for nm in names:
                        if len(nm) < 2 or nm == sp:
                            continue
                        if nm in text:
                            other = alias.get(nm, nm)
                            if other and other != sp:
                                ab[(sp, other)] += 1
                                works[(sp, other)].add(work)

    edges = []
    keys = {tuple(sorted(k)) for k in adj} | {tuple(sorted(k)) for k in co} \
        | {tuple(sorted(k)) for k in ab}
    edges_seen = set()
    for a, b in keys:
        if a == b:
            continue
        k = tuple(sorted((a, b)))
        if k in edges_seen:
            continue
        edges_seen.add(k)
        s = adj.get(k, 0) * 3 + co.get(k, 0) * 1 + ab.get((a, b), 0) * 2 + ab.get((b, a), 0) * 2
        if s <= 0:
            continue
        edges.append({"a": a, "b": b, "strength": s,
                      "adjacent": adj.get(k, 0), "co": co.get(k, 0),
                      "ab": ab.get((a, b), 0), "ba": ab.get((b, a), 0),
                      "works": sorted(works.get(k, []))})
    edges.sort(key=lambda e: -e["strength"])
    print("去重后边数", len(edges))

    labels = [{"a": a, "b": b, "kind": k, "claim": c, "source": "手写设定"}
              for a, b, k, c in CANON]
    con = sqlite3.connect(DB)
    for subj, claim in con.execute(
            "SELECT subject, claim FROM extra_facts WHERE kind='relation' AND verified='支持'"):
        labels.append({"a": subj, "b": "", "kind": "relation", "claim": claim,
                       "source": "抽取陈述"})
    con.close()

    top = defaultdict(list)
    for e in edges[:4000]:
        top[e["a"]].append({"other": e["b"], "strength": e["strength"]})
        top[e["b"]].append({"other": e["a"], "strength": e["strength"]})

    json.dump({"edges": edges[:4000], "labels": labels, "top": top},
              io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"页 {lines}｜边 {len(edges)}｜标签 {len(labels)}｜{OUT}")
    for e in edges[:15]:
        print(f"  {e['a']} ↔ {e['b']}: {e['strength']}（相邻{e['adjacent']} 同场{e['co']} 提起{e['ab']}/{e['ba']}）")


if __name__ == "__main__":
    main()
