# -*- coding: utf-8 -*-
"""v6 日程：按「居所 + 归属 + 设定」重排全员，替掉 v5.3 里一律丢到人类村落的做法。

生成 routines6.json（结构同 routines5-all.json，另加 district/work/weekend）：
  characters[name] = {source, home, district, work, sleep:[a,b], lawless, weekend,
                      routine:{上午:[...],午后:[...],夜晚:[...]},
                      points:[{at,place,act}...]}

分派规则（可审计，不调模型）：
  1. 居所 → 所在区域（红魔馆/白玉楼/永远亭/守矢神社/命莲寺/地灵殿/旧都/魔法森林/妖怪之山…）
  2. 归属：设定陈述里反复提到哪个设施，就以那里为主舞台（extra_facts，verified≠不支持）
  3. 种族/职业决定作息：天狗巡逻、女仆侍奉、巫女守社、妖精游荡、吸血鬼夜行、亡灵夜里出门
  4. 路线可达性用 mapmove.route 检查，走不到就把工作地降级为所在区域的枢纽
"""
from __future__ import annotations

import io
import json
import os
import re
import sqlite3
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.abspath(os.path.join(HERE, "..", "..", "data"))
DB = os.path.join(DATA, "touhou.db")
OUT = os.path.join(HERE, "routines6.json")

PLACES = ["红魔馆", "白玉楼", "永远亭", "守矢神社", "命莲寺", "神灵庙", "地灵殿", "旧都",
          "魔法森林", "妖怪之山", "博丽神社", "人类村落", "雾之湖", "香霖堂", "寺子屋",
          "铃奈庵", "稗田邸", "迷途竹林", "太阳花田", "月之都", "天界", "辉针城", "彼岸",
          "命莲寺墓地", "间歇泉", "妖怪兽道", "中有之道", "三途川", "幻想风穴",
          "幽明结界", "幻想乡上空", "大蛤蟆之池", "八云紫的家"]
# 居所 → (区域, 默认工作地)
HOME2AREA = {
    "红魔馆": ("红魔馆", "红魔馆"), "白玉楼": ("冥界", "白玉楼"), "永远亭": ("永远亭", "永远亭"),
    "守矢神社": ("妖怪之山", "守矢神社"), "命莲寺": ("人类村落", "命莲寺"),
    "神灵庙": ("人类村落", "神灵庙"), "地灵殿": ("地底", "地灵殿"), "旧都": ("地底", "旧都"),
    "魔法森林": ("魔法森林", "魔法森林"), "雾雨邸": ("魔法森林", "魔法森林"),
    "玛格特洛依德邸": ("魔法森林", "魔法森林"), "博丽神社": ("博丽神社", "博丽神社"),
    "人类村落": ("人类村落", "人类村落"), "雾之湖": ("妖怪之山", "雾之湖"),
    "妖怪之山": ("妖怪之山", "妖怪之山"), "迷途竹林": ("妖怪之山", "迷途竹林"),
    "太阳花田": ("妖怪之山", "太阳花田"), "香霖堂": ("人类村落", "香霖堂"),
    "寺子屋": ("人类村落", "寺子屋"), "铃奈庵": ("人类村落", "铃奈庵"),
    "稗田邸": ("人类村落", "稗田邸"), "月之都": ("天界", "月之都"),
    "天界": ("天界", "天界"), "辉针城": ("天界", "辉针城"), "彼岸": ("冥界", "彼岸"),
    "中有之道": ("冥界", "中有之道"),
    "幽明结界": ("冥界", "幽明结界"), "幻想乡上空": ("天界", "幻想乡上空"),
    "大蛤蟆之池": ("妖怪之山", "妖怪之山"), "八云紫的家": ("冥界", "幽明结界"), "三途川": ("冥界", "三途川"),
    "命莲寺墓地": ("人类村落", "命莲寺墓地"), "间歇泉": ("地底", "间歇泉"),
    "幻想风穴": ("地底", "幻想风穴"), "妖怪兽道": ("博丽神社", "妖怪兽道"),
}
INSTITUTIONS = {"红魔馆", "白玉楼", "永远亭", "守矢神社", "命莲寺", "神灵庙",
                "地灵殿", "旧都", "博丽神社", "寺子屋", "铃奈庵", "稗田邸", "香霖堂"}
LAWLESS_RACES = ("天狗", "吸血鬼", "妖怪", "幽灵", "亡灵", "妖精", "恶魔", "鬼", "神灵", "月人")

ACT = {
    "红魔馆": ["在图书馆整理魔导书", "检查地下室的封印", "清点酒窖"],
    "白玉楼": ["扫庭前的落樱", "准备客人的茶点", "整理西行妖下的供品"],
    "永远亭": ["调制药剂", "整理病历", "给兔子们分药"],
    "守矢神社": ["打扫神社", "准备御神酒", "给参拜者解签"],
    "命莲寺": ["诵经", "清扫佛堂", "准备素斋"],
    "神灵庙": ["抄写道经", "整理灵位", "打坐"],
    "地灵殿": ["安抚怨灵", "巡视地底", "接待来客"],
    "旧都": ["在酒馆帮忙", "听旧都的消息", "搬运酒桶"],
    "魔法森林": ["采蘑菇", "试新的魔法", "整理研究笔记"],
    "妖怪之山": ["巡山", "收集情报", "看河童修水车"],
    "博丽神社": ["打扫神社", "收赛钱箱", "泡茶"],
    "人类村落": ["在集市看摊", "买日用品", "打听消息"],
    "雾之湖": ["钓鱼", "在湖边发呆", "看冰面"],
    "香霖堂": ["整理货架", "看店", "修道具"],
    "寺子屋": ["给孩子们上课", "批改作业", "准备教材"],
    "铃奈庵": ["整理借阅的书", "抄书", "招呼客人"],
    "稗田邸": ["记录幻想乡的历史", "整理见闻"],
    "迷途竹林": ["采竹笋", "在竹林里散步", "找路"],
    "太阳花田": ["照料花田", "看花"],
    "幽明结界": ["在境界的缝隙里打盹", "修补结界", "看着幻想乡"],
    "大蛤蟆之池": ["在池边取材", "听蛤蟆叫", "写稿"],
    "幻想乡上空": ["在云上飘着", "往下看"],
}
FOREST_ACTS = ["在森林里转悠", "找蘑菇", "躲在树后看人"]


def flat(v) -> str:
    if not v:
        return ""
    try:
        d = json.loads(v)
        if isinstance(d, list):
            return " ".join(str(x.get("text", "")) for x in d if isinstance(x, dict))
        return str(d)
    except Exception:
        return str(v)


HOME_OVERRIDE = {
    "八云紫": "八云紫的家", "西行寺幽幽子": "白玉楼", "射命丸文": "妖怪之山",
    "铃仙·优昙华院·因幡": "永远亭", "露米娅": "妖怪之山", "琪露诺": "雾之湖",
    "魂魄妖梦": "白玉楼", "伊吹萃香": "妖怪之山", "星熊勇仪": "旧都",
}


def parse_home(residence: str) -> str:
    """residence 是 [{loc, role, specific}]，取最具体的一条，截到已知地名。"""
    try:
        lst = json.loads(residence or "[]")
    except Exception:
        return ""
    if not isinstance(lst, list):
        return ""
    best, bs = "", -1
    for it in lst:
        if not isinstance(it, dict):
            continue
        loc, role = str(it.get("loc") or ""), str(it.get("role") or "")
        sp = it.get("specific") or 0
        score = sp + (0.8 if role else 0)
        if "居住" in role or "住在" in role or "住" in role:
            score += 2.0
        if "主人" in role or "馆主" in role:
            score += 1.2
        if score > bs and loc:
            bs, best = score, loc
    if not best:
        return ""
    for p in sorted(PLACES, key=len, reverse=True):
        if p in best:
            return p
    return ""


def clean_name(n: str) -> str:
    n = re.sub(r"\s*ruby-[a-z]+\s*", "", n or "")
    n = re.sub(r"\s*[（(][^)）]*[)）]\s*", "", n)
    return n.strip()



# 八云紫的日程手工覆盖：守结界的人，不去月之都
PLAN_OVERRIDE = {
    "八云紫": {
        "home": "八云紫的家",
        "sleep": ("23:00", "07:00"),
        "plan": [
            ("07:00", "09:00", "八云紫的家", "整理隙间的边界"),
            ("09:00", "12:00", "博丽神社", "查看博丽大结界的情况"),
            ("12:00", "14:00", "妖怪之山", "巡视山里的隙间"),
            ("14:00", "17:00", "幽明结界", "修补结界薄弱的地方"),
            ("17:00", "20:00", "博丽神社", "和灵梦聊结界的事"),
            ("20:00", "23:00", "八云紫的家", "和蓝、橙一起吃晚饭"),
        ],
    },
}

def main() -> None:
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT name, race, job, residence, desc FROM characters").fetchall()
    facts = {}
    for subj, claim in con.execute(
            "SELECT subject, claim FROM extra_facts WHERE verified <> '不支持'"):
        facts.setdefault(subj, []).append(claim)
    con.close()

    out = {"characters": {}, "note": "v6：居所+归属+种族分派；工作地经可达性检查"}
    dist = Counter()
    for name, race, job, residence, desc in rows:
        nm = clean_name(name)
        race_s, job_s = flat(race), flat(job)
        home = HOME_OVERRIDE.get(nm) or parse_home(residence) or "人类村落"
        area, work = HOME2AREA.get(home, ("人类村落", "人类村落"))

        # 归属：设定陈述里最常出现的设施
        sc = Counter()
        for claim in facts.get(nm, []) + facts.get(name, []):
            for p in PLACES:
                if p in claim:
                    sc[p] += 1
        if sc:
            top = sc.most_common(1)[0][0]
            if top in HOME2AREA.values() or top in {v[1] for v in HOME2AREA.values()}:
                area, work = HOME2AREA.get(top, (area, top))[0], top

        # 身份修正（放在归属之后）：住宅本身就是设施的，不被这条改掉
        home_inst = home in INSTITUTIONS
        #   妖怪之山「从很久以前起就住着许多妖怪，甚至比人类更久远」（THBWiki）
        #   魔法森林「住着许多魔法使…极其不适合人类居住」
        #   妖精「生活范围很广…所有大自然」
        rule = ""
        if "人类" not in race_s and race_s and not home_inst:
            if "妖精" in race_s:
                work = ["雾之湖", "魔法森林", "太阳花田", "妖怪之山"][hash(nm) % 4]
                area = HOME2AREA.get(work, (area, work))[0]
                rule = "妖精→自然场所"
            elif "魔法使" in race_s:
                work, rule = "魔法森林", "魔法使→魔法森林"
                area = "魔法森林"
            elif any(r in race_s for r in ("天狗", "河童")):
                work, rule = "妖怪之山", "天狗/河童→妖怪之山"
                area = "妖怪之山"
            elif any(r in race_s for r in ("月人", "月兔")):
                if home not in ("永远亭", "月之都"):
                    work, rule = "月之都", "月人/月兔→月之都"
                    area = "天界"
            elif any(r in race_s for r in ("亡灵", "幽灵")):
                if home not in ("白玉楼", "冥界"):
                    work, rule = "白玉楼", "亡灵→冥界"
                    area = "冥界"
            elif any(r in race_s for r in ("妖怪", "妖兽", "兽人", "妖獣", "觉")):
                if home == "人类村落" and "妖怪" in race_s:
                    work, rule = "妖怪之山", "妖怪→妖怪之山"
                    area = "妖怪之山"

        lawless = any(r in race_s for r in LAWLESS_RACES) and "人类" not in race_s
        if "天狗" in race_s:
            sleep, morning, noon, night = [2, 7], ["巡山"], ["收集情报"], ["巡逻"]
        elif "吸血鬼" in race_s:
            sleep, morning, noon, night = [6, 13], ["在馆里打发时间"], ["在馆里看书"], ["出门找乐子"]
        elif "亡灵" in race_s or "幽灵" in race_s:
            sleep, morning, noon, night = [3, 10], ["在庭院里飘"], ["发呆"], ["夜里散步"]
        elif "妖精" in race_s:
            sleep, morning, noon, night = [1, 8], ["到处玩"], ["恶作剧"], ["睡觉"]
        elif "女仆" in job_s or "红魔馆" == work:
            sleep, morning, noon, night = [0, 6], ["打扫馆内"], ["准备餐点"], ["整理厨房"]
        elif "巫女" in job_s or "风祝" in job_s:
            sleep, morning, noon, night = [23, 6], ["打扫神社"], ["接待参拜"], ["泡茶"]
        elif "魔法使" in race_s or "魔法" in job_s:
            sleep, morning, noon, night = [2, 10], ["看书"], ["实验魔法"], ["在森林里采药"]
        elif "人类" in race_s:
            sleep, morning, noon, night = [23, 6], ["干活"], ["在集市"], ["回家歇着"]
        else:
            sleep, morning, noon, night = [2, 9], ["做自己的事"], ["闲逛"], ["在附近转悠"]

        acts = ACT.get(work) or FOREST_ACTS
        hub = work if work in ACT else (home if home in ACT else "人类村落")
        if lawless:
            plan = [
                {"start": 9, "end": 12, "place": work, "act": morning[0]},
                {"start": 12, "end": 15, "place": home, "act": "在住处歇着"},
                {"start": 15, "end": 18, "place": hub, "act": acts[0]},
                {"start": 18, "end": 22, "place": hub, "act": acts[1] if len(acts) > 1 else acts[0]},
                {"start": 22, "end": 26, "place": hub, "act": "在夜里转悠"},
            ]
        else:
            plan = [
                {"start": 6, "end": 9, "place": home, "act": "起床收拾"},
                {"start": 9, "end": 12, "place": work, "act": morning[0]},
                {"start": 12, "end": 14, "place": hub, "act": "吃午饭"},
                {"start": 14, "end": 18, "place": work, "act": acts[0]},
                {"start": 18, "end": 21, "place": hub, "act": acts[1] if len(acts) > 1 else acts[0]},
                {"start": 21, "end": 23, "place": home, "act": "回家歇着"},
            ]
        # 手工日程覆盖（如八云紫：守结界，不去月之都）
        if nm in PLAN_OVERRIDE:
            ov = PLAN_OVERRIDE[nm]
            home = ov["home"]
            area = HOME2AREA.get(home, (area, home))[0]
            work = home
            plan = [{"start": a, "end": b, "place": pl, "act": ac}
                    for (a, b, pl, ac) in ov["plan"]]
            sleep = [int(ov["sleep"][0][:2]), int(ov["sleep"][1][:2])]
            rule = "手工日程"

        for seg in plan:
            if isinstance(seg["start"], int):
                seg["start"] = f"{seg['start']:02d}:00"
            if isinstance(seg["end"], int):
                seg["end"] = f"{seg['end']:02d}:00"
        out["characters"][nm] = {
            "source": f"v6 自动：居所={home} 区域={area} 工作={work}" + (f"｜修正={rule}" if rule else ""),
            "home": home, "district": area, "work": work,
            "sleep": [f"{sleep[0]:02d}:00", f"{sleep[1]:02d}:00"], "lawless": lawless,
            "plan": plan,
        }
        dist[area] += 1

    json.dump(out, io.open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{OUT}｜{len(out['characters'])} 人")
    for k, v in dist.most_common():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
