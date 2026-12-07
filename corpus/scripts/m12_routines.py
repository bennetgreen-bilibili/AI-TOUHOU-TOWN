# -*- coding: utf-8 -*-
"""给全部角色批量生成「生活轨迹」（routines-all.json）。

规则化生成，不调模型：
  居所  <- card_json.residence[0].loc（没有就人类村落）
  上午  <- 居所 + 按「职业/种族」选的动作
  午后  <- 常去的公共地点（按种族挑：妖精/妖怪去人类村落，魔法使去香霖堂，
           天狗去妖怪之山，神职去人类村落传教…）
  夜晚  <- 回居所
每条都带 "auto": true 和生成依据，方便人工复核后再改。

用法：
  python m12_routines.py                       # 全部 139 人
  python m12_routines.py --out ../demo/concordia-touhou/routines-all.json
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "data"))
DB = os.path.join(DATA, "touhou.db")
DEFAULT_OUT = os.path.abspath(os.path.join(
    HERE, "..", "demo", "concordia-touhou", "routines-all.json"))

# 职业/种族 → (上午动作, 午后目的地偏好, 午后动作, 夜晚动作)
ROLE_RULES = [
    (r"巫女|风祝|神职|现人神|祝",
     "打扫神社、准备祭仪", ["人类村落", "博丽神社", "守矢神社"], "去村落传教、分发护符", "在神社守夜"),
    (r"女仆|从者|佣人",
     "打扫宅邸、整理器皿", ["人类村落", "香霖堂"], "出门采买", "伺候主人、准备晚餐"),
    (r"魔法使|魔女|炼金",
     "读魔法书、调配药剂", ["香霖堂", "魔法森林"], "去香霖堂找书", "在工房里做实验"),
    (r"天狗|记者",
     "在山上巡逻", ["妖怪之山", "人类村落"], "取材、写新闻", "整理稿件"),
    (r"妖精",
     "在附近玩耍、恶作剧", ["人类村落", "魔法森林"], "去村子里捣乱", "回巢睡觉"),
    (r"吸血鬼",
     "在馆内消磨时间", ["人类村落", "红魔馆"], "出门散步", "在馆里开夜宴"),
    (r"亡灵|幽灵|幽灵",
     "在住处附近徘徊", ["人类村落", "白玉楼"], "四处飘荡", "回住处发呆"),
    (r"妖怪|妖|鬼|神",
     "巡视自己的地盘", ["人类村落", "香霖堂", "妖怪之山"], "下山看看动静", "回到住处"),
    (r"人类|村民",
     "处理日常事务", ["人类村落", "香霖堂"], "去村落走动", "回家休息"),
]
FALLBACK_RULE = ("处理自己的日常事务", ["人类村落", "香霖堂"], "在附近走动、见见熟人", "回到住处")


def rule_for(text: str):
    for pat, *rest in ROLE_RULES:
        if re.search(pat, text or ""):
            return rest
    return FALLBACK_RULE


def flat(v) -> str:
    """card_json 里的字段是 [{'text': '人类', 'works': []}] 这种。"""
    if not v:
        return ""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            return v
    if isinstance(v, list):
        return "、".join(str(x.get("text", "")) if isinstance(x, dict) else str(x) for x in v)
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    con = sqlite3.connect(DB)
    rows = list(con.execute("SELECT name, card_json FROM characters ORDER BY name"))
    facts = {}
    for subj, claim in con.execute(
            "SELECT subject, claim FROM extra_facts WHERE verified='支持' ORDER BY tier, length(claim)"):
        facts.setdefault(subj, claim)
    con.close()

    out = {}
    for name, js in rows:
        d = json.loads(js) if js else {}
        res = d.get("residence") or []
        home = res[0]["loc"] if res and res[0].get("loc") else "人类村落"
        race = flat(d.get("race"))
        job = flat(d.get("job"))
        role = job or race
        am, hubs, pm, night = rule_for(role)
        hub = next((h for h in hubs if h != home), hubs[0])
        out[name] = {
            "auto": True,
            "source": f"自动生成：race={race or '?'} job={job or '?'} home={home}",
            "routine": {
                "上午": {"place": home, "act": am},
                "午后": {"place": hub, "act": pm},
                "夜晚": {"place": home, "act": night},
            },
            "deviation": [h for h in ["人类村落", "香霖堂", "博丽神社", "魔法森林"] if h != home][:3],
            "note": facts.get(name, "")[:60],
        }
        if args.limit:
            out = dict(list(out.items())[:args.limit])
            break

    json.dump({"characters": out,
               "generic": {"routine": {
                   "上午": {"place": "{home}", "act": "处理自己的日常事务"},
                   "午后": {"place": "{home}", "act": "在附近走动、见见熟人"},
                   "夜晚": {"place": "{home}", "act": "回到住处休息"}}}},
              open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"{len(out)} 条轨迹 -> {args.out}")
    for name in list(out)[:8]:
        r = out[name]["routine"]
        print(f"  {name}: {r['上午']['place']} → {r['午后']['place']} → {r['夜晚']['place']}  ({out[name]['source']})")


if __name__ == "__main__":
    main()
