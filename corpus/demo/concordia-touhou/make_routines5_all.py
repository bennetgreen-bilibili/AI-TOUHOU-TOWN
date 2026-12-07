# -*- coding: utf-8 -*-
"""把库里所有出过场的角色都排进日程（routines5-all.json）。

24 人的手写日程（routines5.json）原样保留；其余角色按「种族 + 职业 + 居所」
自动生成 4 段日程，格式与 routines5.json 完全一致，所以 run_town3.py 能直接吃。

  python make_routines5_all.py            # 生成 routines5-all.json
  python run_town3.py --schedule routines5-all.json --days 1 --dry
"""
from __future__ import annotations

import io
import json
import os
import re
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "..", "data"))
DB = os.path.join(DATA, "touhou.db")

# 种族 → 睡觉时间（人类早睡，妖怪/妖精夜猫子，亡灵不用睡）
SLEEP = [
    (r"亡灵|幽灵", ("01:00", "09:00")),
    (r"天狗|吸血鬼|恶魔|妖精", ("02:00", "09:30")),
    (r"月人|月兔", ("23:00", "07:00")),
    (r"妖怪|付丧神|鬼|夜叉|神灵", ("23:30", "07:30")),
]
DEFAULT_SLEEP = ("22:30", "06:30")

# 职业/种族 → 白天的去处
WORK = [
    (r"巫女|风祝", None),                       # 守着自己的神社
    (r"女仆|侍女", None),                       # 守着自己的馆
    (r"教师|寺子屋", "寺子屋"),
    (r"书店|铃奈庵|书商", "铃奈庵"),
    (r"天狗|记者", "妖怪之山"),
    (r"妖精", "雾之湖"),
    (r"月人|月兔|药师", "永远亭"),
    (r"亡灵|幽灵", "白玉楼"),
    (r"鬼|夜叉", "旧都"),
    (r"妖怪|神|道教|僧", "人类村落"),
    (r"人类", "人类村落"),
]

ACTS = {
    "守": ["守着自己的地方，收拾打扫", "在门口坐着，等客人上门", "翻看旧账本和信件"],
    "寺子屋": ["给孩子们上课，讲历史", "改作业，训话", "整理课本与戒尺"],
    "铃奈庵": ["整理书架上新到的书", "给客人推荐书", "修补被虫蛀的旧书"],
    "妖怪之山": ["巡山，记下可疑的足迹", "在山道上写稿", "跟同伴交换消息"],
    "雾之湖": ["在湖边玩耍、冻点冰", "追着青蛙跑", "躲在草丛里恶作剧"],
    "永远亭": ["配药、照看病人", "整理药材柜", "跟兔子们核对清单"],
    "白玉楼": ["扫庭院、修剪枯枝", "接待来参拜的幽灵", "在走廊上发呆"],
    "旧都": ["在旧都街上喝酒逛摊", "跟人比力气", "看地底的灯火"],
    "人类村落": ["在村里逛，跟人闲聊", "采买日用品", "帮人干点零活"],
    "家": ["在住处歇着，整理东西", "做饭、洗衣服", "睡个回笼觉"],
}


def flat(v) -> str:
    """card_json 里的 [{'text': ...}] 或 {'text': ...} 转成纯文本。"""
    if not v:
        return ""
    if isinstance(v, str):
        return v
    try:
        d = json.loads(v) if isinstance(v, str) else v
    except Exception:
        return str(v)
    if isinstance(d, list):
        return "；".join(str(x.get("text", "")) for x in d if isinstance(x, dict))
    if isinstance(d, dict):
        return str(d.get("text", ""))
    return str(d)


def home_of(row) -> str:
    res = row["residence"]
    try:
        d = json.loads(res) if res else []
        if d and isinstance(d, list):
            return d[0].get("loc") or d[0].get("name") or "人类村落"
    except Exception:
        pass
    return "人类村落"


def sleep_of(race: str, job: str) -> list[str]:
    text = (race or "") + (job or "")
    for pat, s in SLEEP:
        if re.search(pat, text):
            return list(s)
    return list(DEFAULT_SLEEP)


def work_of(race: str, job: str, home: str) -> str:
    text = (race or "") + (job or "")
    for pat, place in WORK:
        if re.search(pat, text):
            return place or home
    return "人类村落"


def acts_for(place: str, home: str) -> list[str]:
    if place == home:
        return ACTS["家"]
    return ACTS.get(place, ACTS["人类村落"])


def make_entry(name: str, race: str, job: str, desc: str, home: str) -> dict:
    sl = sleep_of(race, job)
    work = work_of(race, job, home)
    a = acts_for(work, home)
    b = acts_for(home, home)
    return {
        "home": home,
        "sleep": sl,
        "lawless": bool(re.search(r"天狗|吸血鬼|恶魔|幽灵|亡灵|神灵|大妖怪", race or "")),
        "plan": [
            {"start": "07:00", "end": "11:00", "place": work, "act": a[0]},
            {"start": "11:00", "end": "13:00", "place": "人类村落", "act": "吃午饭，顺便打听点消息"
             if work != "人类村落" else "吃午饭，歇一会儿"},
            {"start": "13:00", "end": "18:00", "place": work, "act": a[1]},
            {"start": "18:00", "end": sl[0], "place": home, "act": b[0]},
        ],
        "source": f"自动：种族 {race or '—'}、职业 {job or '—'}、居所 {home}；{desc[:40]}",
        "auto": True,
    }


def main() -> None:
    cur = json.load(io.open(os.path.join(HERE, "routines5.json"), encoding="utf-8"))
    chars = dict(cur["characters"])

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = con.execute("""
        SELECT name, race, job, desc, residence FROM characters
        WHERE card_json IS NOT NULL AND card_json <> ''
        ORDER BY name
    """).fetchall()
    con.close()

    added = 0
    for r in rows:
        name = r["name"]
        if name in chars:
            continue
        home = home_of(r)
        chars[name] = make_entry(name, flat(r["race"]), flat(r["job"]), flat(r["desc"]), home)
        added += 1

    out = {"generated_by": "make_routines5_all.py", "hours": cur["hours"], "characters": chars}
    path = os.path.join(HERE, "routines5-all.json")
    json.dump(out, io.open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{path}: {len(chars)} 个角色（手写 {len(cur['characters'])} + 自动 {added}），"
          f"{sum(len(v['plan']) for v in chars.values())} 段日程")


if __name__ == "__main__":
    main()
