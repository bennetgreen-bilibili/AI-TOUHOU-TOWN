# -*- coding: utf-8 -*-
"""play/test_play.py — 自检（不联网、不耗额度）

    python play/test_play.py

覆盖：JSON 抽取、拒答识别、世界层四条不变量、跨地点与行程下限、
拒答→本地接手→中性化、ERA 选项、自动存档上限、API 配置、假模型整局流程。
"""
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# 测试临时目录放在项目内，不依赖系统 temp（受限环境/CI 也能跑）
TMP = os.path.join(HERE, "tests", "_tmp", "legacy")
shutil.rmtree(TMP, ignore_errors=True)
os.makedirs(os.path.join(TMP, "saves"), exist_ok=True)
os.environ["PLAY_SAVE_DIR"] = os.path.join(TMP, "saves")

import gm as G
import ui as U
import run_play as R          # noqa: E402
import world as W       # noqa: E402
import run_play as R    # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    if cond:
        print("  ok   %s" % name)
    else:
        print("  FAIL %s  %s" % (name, detail))
        FAILS.append(name)


def t_json():
    raw = '当然。\n```json\n{"narration":"x","minutes":3,"changes":[]}\n```\n以上。'
    data = G.extract_json(raw)
    check("从包裹文本里抽出 JSON", data and data["minutes"] == 3, str(data))
    check("截断坏 JSON 返回 None", G.extract_json('{"a":1') is None)


def t_refusal():
    check("识别中文拒答", G.is_refusal("抱歉，我无法协助生成这段内容。"))
    check("识别英文拒答", G.is_refusal("I'm sorry, but I can't help with that."))
    check("JSON 里的抱歉不算拒答", not G.is_refusal('{"narration":"她抱歉地笑了笑","minutes":2}'))


def t_world():
    w = W.World(W.DEFAULT_DATA)
    check("不变量1 不存在的物体被拦", w.apply({"op": "obj", "id": "月光宝盒", "state": {}}) is not None)
    w.d["actors"]["博丽灵梦"]["sub"] = "境内"
    tea = w.obj("茶壶")
    check("不变量2 同地点摸到茶壶（自动走过去）",
          w.apply({"op": "obj", "id": "茶壶", "state": {"hot": True}}) is None
          and tea["state"]["hot"] is True)
    t0 = w.minutes
    w.advance(30)
    check("不变量3 时间只进不退", w.minutes == t0 + 30)
    w.apply({"op": "body", "delta": -999})
    check("不变量4 体力下限 0", w.d["actors"]["博丽灵梦"]["body"] == 0)
    w.apply({"op": "body", "delta": 999})
    check("不变量4 体力上限 100", w.d["actors"]["博丽灵梦"]["body"] == 100)
    check("人名别名（灵梦→博丽灵梦）", w.apply({"op": "sleep", "actor": "灵梦", "awake": True}) is None)
    check("没门的子区域被拦", w.apply({"op": "move", "sub": "后山不存在的房间"}) is not None)


def t_occupy():
    w = W.World(W.DEFAULT_DATA)
    w.d["actors"]["博丽灵梦"]["sub"] = "廊下"
    tea = w.obj("茶壶")
    tea["in_use"], tea["use_until"] = "雾雨魔理沙", w.minutes + 30
    err = w.apply({"op": "obj", "id": "茶壶", "state": {"hot": True}})
    check("被别人占着的东西被拦", err is not None and "用着" in err, str(err))
    check("打被拦时不改状态", tea["state"].get("hot") is not True)
    check("状态卡写明谁在用", "正用着" in w.object_view(tea))
    check("选项里跳过被占的东西", all("茶" not in c[1] or "看" in c[0] for c in __import__("ui").UI(plain=True).make_choices(w)))
    # 人离开后释放
    w.d["actors"]["雾雨魔理沙"]["sub"] = "境内"
    w.advance(15)
    check("人走开后自动释放", not tea.get("in_use"))
    # 自己用再放开
    check("自己可以占着用", w.apply({"op": "use", "id": "茶壶", "minutes": 10}) is None
          and tea.get("in_use") == "博丽灵梦")
    check("可以主动放开", w.apply({"op": "free", "id": "茶壶"}) is None and not tea.get("in_use"))


def t_plan():
    w = W.World(W.DEFAULT_DATA)
    w.d["actors"]["博丽灵梦"]["sub"] = "境内"
    err = w.apply({"op": "plan", "actor": "魔理沙", "place": "博丽神社", "sub": "廊下",
                   "act": "被灵梦叫来喝茶", "minutes": 60})
    check("能改 NPC 接下来做什么", err is None, str(err))
    w.advance(15)
    m = w.d["actors"]["雾雨魔理沙"]
    check("NPC 按新计划动了", (m.get("place"), m.get("sub")) == ("博丽神社", "廊下"),
          "%s·%s" % (m.get("place"), m.get("sub")))
    check("状态卡里有改计划的记录", "村里在传" in w.describe_state() or "决定去" in w.describe_state())
    w.advance(480)
    w.advance(480)
    check("计划过期后清掉", not (w.d.get("overrides") or {}).get("雾雨魔理沙"))
    check("改到不存在的人被拦", w.apply({"op": "plan", "actor": "不存在的人", "place": "博丽神社"}) is not None)


def t_gossip():
    w = W.World(W.DEFAULT_DATA)
    import copy as _copy
    base = _copy.deepcopy(w.d["actors"]["雾雨魔理沙"])
    for n in ("八云紫", "茨木华扇"):
        a = _copy.deepcopy(base)
        a.update({"place": "博丽神社", "sub": "境内", "awake": True})
        w.d["actors"][n] = a
    w.add_fact("灵梦在集市买了一大袋糖", visible=1.0)
    for _ in range(8):
        w.advance(15)
    fact = [f for f in w.d["facts"] if "糖" in f["text"]][0]
    known = fact.get("known") or []
    others = [n for n in known if n != w.player]
    check("NPC 之间会互相传话", bool(others), str(known))
    card = w.describe_state()
    check("状态卡里出现「村里在传」", "村里在传" in card, card[-200:])


def t_wait():

    w = W.World(W.DEFAULT_DATA)
    w.d["actors"]["博丽灵梦"]["sub"] = "廊下"
    m = w.d["actors"]["雾雨魔理沙"]
    m.update({"place": "博丽神社", "sub": "廊下", "xy": [4, 2]})
    tea = w.obj("茶壶")
    tea["in_use"], tea["use_until"] = "雾雨魔理沙", w.minutes + 30
    check("被占着时 wait 会排队", w.apply({"op": "wait", "id": "茶壶", "minutes": 10}) is None)
    check("排队名单里有自己", tea.get("waiters") == ["博丽灵梦"], str(tea.get("waiters")))
    check("重复排队被拦", "已经" in (w.apply({"op": "wait", "id": "茶壶"}) or ""))
    m["sub"] = "境内"
    w.advance(15)
    check("前一个人一放下就轮到排队的人", tea.get("in_use") == "博丽灵梦", str(tea.get("in_use")))
    check("轮到时有提示", any("轮到" in x for x in w.narration), str(w.narration))
    check("排队名单清空", not tea.get("waiters"))
    w.apply({"op": "free", "id": "茶壶"})
    check("空着时 wait 直接拿到", w.apply({"op": "wait", "id": "茶壶"}) is None
          and tea.get("in_use") == "博丽灵梦")


def t_segments():

    w = W.World(W.DEFAULT_DATA)
    w.d["actors"]["雾雨魔理沙"]["place"] = "人类村落"
    err = w.apply({"op": "plan", "actor": "魔理沙", "segments": [
        {"place": "博丽神社", "sub": "廊下", "act": "去神社坐一会儿", "minutes": 30},
        {"place": "雾之湖", "sub": "湖畔", "act": "去湖边", "minutes": 30},
    ]})
    check("能一次排好几段计划", err is None, str(err))
    w.advance(15)
    m = w.d["actors"]["雾雨魔理沙"]
    check("第一段到位", (m["place"], m["sub"]) == ("博丽神社", "廊下"), "%s·%s" % (m["place"], m["sub"]))
    w.advance(30)
    check("第二段接上", (m["place"], m["sub"]) == ("雾之湖", "湖畔"), "%s·%s" % (m["place"], m["sub"]))
    w.apply({"op": "clear_plan", "actor": "魔理沙"})
    check("clear_plan 立刻清掉", not (w.d.get("overrides") or {}).get("雾雨魔理沙"))
    check("段数过多被截断而不是报错", w.apply({"op": "plan", "actor": "魔理沙", "segments": [
        {"place": "博丽神社", "minutes": 15}] * 9}) is None)


def _add_npc(w, name, like="雾雨魔理沙", place="博丽神社", sub="境内"):
    import copy as _c
    a = _c.deepcopy(w.d["actors"][like])
    a.update({"place": place, "sub": sub, "awake": True, "plan": [], "aff": {}})
    a["sleep"] = [1380, 360]
    w.d["actors"][name] = a


def t_ambient():

    w = W.World(W.DEFAULT_DATA)
    _add_npc(w, "八云紫")
    _add_npc(w, "茨木华扇")
    w.advance(480)
    amb = [f for f in w.d["facts"] if f.get("kind") == "ambient"]
    check("NPC 自己在过日子", len(amb) >= 2, "ambient=%d" % len(amb))
    check("事件带地点之外也有影响", any(k in w.d["flags"] for k in w.d["flags"]))
    w.advance(480)
    w.advance(480)
    known = [f for f in w.d["facts"] if f.get("kind") == "ambient"
             and any(n != w.player for n in (f.get("known") or []))]
    check("NPC 之间把事传开了", bool(known), "%d/%d" % (len(known), len(amb)))
    check("第二天还有人记得", any(w.day - f["day"] >= 1 for f in known))
    w.d["actors"]["博丽灵梦"]["awake"] = True
    w.d["actors"]["博丽灵梦"]["place"] = "博丽神社"
    w.d["actors"]["博丽灵梦"]["sub"] = "境内"
    heard = ""
    for n in ("雾雨魔理沙",):
        a = w.d["actors"][n]
        a.update({"place": "博丽神社", "sub": "境内", "awake": True})
        heard = w.rumor_on_meet(n) or heard
    check("遇到人时会听说昨天的事", bool(heard), heard[:40])


def t_talk_rel():

    w = W.World(W.DEFAULT_DATA)
    l = w.d["actors"]["博丽灵梦"]
    m = w.d["actors"]["雾雨魔理沙"]
    m.update({"place": "博丽神社", "sub": "境内", "awake": True})
    l.update({"place": "博丽神社", "sub": "境内", "awake": True})
    _add_npc(w, "八云紫")
    w._pairs()["八云紫|雾雨魔理沙"] = -60
    w.d["actors"]["雾雨魔理沙"]["plan"] = []
    w.add_fact("有人在神社后面挖了个坑", visible=1.0)
    for _ in range(8):
        w.advance(15)
    f = [x for x in w.d["facts"] if "挖了个坑" in x["text"]][0]
    check("冤家之间不传话", "八云紫" not in (f.get("known") or []), str(f.get("known")))
    w._pairs()["八云紫|雾雨魔理沙"] = 60
    for _ in range(20):
        w.advance(15)
    check("关系好就会说", "八云紫" in (f.get("known") or []), str(f.get("known")))
    check("传话有来源可查", bool(f.get("via")))


def t_feud():

    w = W.World(W.DEFAULT_DATA)
    w.d["actors"]["雾雨魔理沙"].update({"place": "人类村落", "sub": "广场", "plan": []})
    _add_npc(w, "八云紫")
    _add_npc(w, "茨木华扇")
    z, h = w.d["actors"]["八云紫"], w.d["actors"]["茨木华扇"]
    z["aff"]["茨木华扇"] = 40
    h["aff"]["八云紫"] = 40
    base = w._rel("八云紫", "茨木华扇")
    w._start_feud("八云紫", "茨木华扇", 2, "为了一把菜刀")
    check("闹翻后关系掉下来", w._rel("八云紫", "茨木华扇") <= base - 20,
          "%d -> %d" % (base, w._rel("八云紫", "茨木华扇")))
    check("不睦写进状态卡", "不睦" in w.describe_state(), w.describe_state()[-120:])
    f = [x for x in w.d["facts"] if "闹翻了" in x["text"]][0]
    check("闹翻这件事本身会传", f.get("visible", 0) >= 0.6)
    w.add_fact("神社后面埋了个坛子", visible=1.0)
    for _ in range(12):
        w.advance(15)
    g = [x for x in w.d["facts"] if "坛子" in x["text"]][0]
    check("不睦的人之间不传话", "八云紫" not in (g.get("known") or [])
          and "茨木华扇" not in (g.get("known") or []), str(g.get("known")))
    for _ in range(4):
        w.advance(480)
        w.advance(480)
    check("一两天后自动和好", not w._feud("八云紫", "茨木华扇"))
    check("和好也有记录", any("和好了" in x["text"] for x in w.d["facts"]))


def t_rel():
    """熟人/陌生人/宿敌的初始好感要能对上号。"""
    w = W.World()
    a = w.d["actors"]
    check("正典：灵梦与魔理沙是挚友", w._rel("博丽灵梦", "雾雨魔理沙") >= 28,
          str(w._rel("博丽灵梦", "雾雨魔理沙")))
    check("正典：灵梦与八云紫不对付", w._rel("博丽灵梦", "八云紫") <= -12)
    check("正典：辉夜与妹红是宿敌", w._rel("蓬莱山辉夜", "藤原妹红") <= -30)
    check("无关的人是陌生人", w._rel("博丽灵梦", "赤蛮奇") == 0)
    check("标签分得开", (W.rel_label(30), W.rel_label(12), W.rel_label(0),
                         W.rel_label(-15), W.rel_label(-35))
          == ("挚友", "熟人", "陌生人", "不对付", "宿敌"))
    check("世界数据里确实铺了关系", len(a["博丽灵梦"]["aff"]) >= 5
          and a["蓬莱山辉夜"]["aff"].get("藤原妹红") == -35)
    check("状态卡标出档位", "挚友" in w.describe_state() or "熟人" in w.describe_state(),
          w.describe_state()[-100:])


def t_room_tiers():
    """同房互动要按档位变脸：挚友、熟人、陌生人、不对付、宿敌。"""
    cases = [
        (30, "体己话"),
        (12, "过来搭话"),
        (0, "点了个头"),
        (-15, "哼了一声"),
        (-35, "盯着你"),
    ]
    for v, phrase in cases:
        w = W.World(W.DEFAULT_DATA)
        _add_npc(w, "八云紫")
        w.d["actors"]["八云紫"]["aff"] = {w.player: v}
        w.d["actors"][w.player]["aff"] = {"八云紫": v}
        w.d["actors"]["雾雨魔理沙"].update({"place": "人类村落", "sub": "广场", "plan": []})
        w.rnd.random = lambda: 0.0
        w.advance(15)
        ok = any(phrase in x for x in w.narration)
        check("档位 %+d 的反应是「%s」" % (v, phrase), ok, str(w.narration[-2:]))


def t_pick():
    w = W.World(W.DEFAULT_DATA)
    import ui as U
    u = U.UI(plain=True)
    import builtins
    seq = ["2", "魔理沙"]
    old_input = builtins.input
    builtins.input = lambda prompt="": seq.pop(0)
    try:
        who = u.pick_actor(w)
        who2 = u.pick_actor(w)
    finally:
        builtins.input = old_input
    check("按编号选人", who == "雾雨魔理沙", who)
    check("按名字选人", who2 == "雾雨魔理沙")


def t_hydrate():
    w = W.World()
    del w.d["actors"]["雾雨魔理沙"]["aff"]
    n = w.set_player("魔理沙")
    check("换视角成功", n == "雾雨魔理沙" and w.player == "雾雨魔理沙")
    aff = w.actor("雾雨魔理沙").get("aff") or {}
    check("缺关系的人自动补上", aff.get("博丽灵梦") == 30, str(aff.get("博丽灵梦")))
    check("对方也认得回来", (w.actor("博丽灵梦").get("aff") or {}).get("雾雨魔理沙") == 30)


def t_cards():
    import builtins
    import contextlib
    w = W.World()
    actors = w.d["actors"]
    lack = [n for n in actors if not actors[n].get("desc")]
    check("每个人都有角色卡人设", not lack, lack[:5])
    check("灵梦身份是巫女", "巫女" in (actors["博丽灵梦"].get("identity") or ""))
    check("魔理沙身份含魔法使", "魔法使" in (actors["雾雨魔理沙"].get("identity") or ""))
    check("咲夜身份含女仆", "女仆" in (actors["十六夜咲夜"].get("identity") or ""))
    check("能力已抽出来", "时间" in (actors["十六夜咲夜"].get("ability") or ""))

    # 选人页：两行式，名字与身份人设都在，且不截断
    buf = io.StringIO()
    old_input = builtins.input
    builtins.input = lambda prompt="": "1"
    try:
        with contextlib.redirect_stdout(buf):
            who = U.UI(plain=True).pick_actor(w)
    finally:
        builtins.input = old_input
    text = buf.getvalue()
    check("选人页能选人", who == "博丽灵梦")
    check("选人页有身份行", "人类·巫女" in text)
    check("选人页有人设行", "博丽的巫女" in text)
    check("选人页长名不截断", "蕾米莉亚·斯卡蕾特" in text)
    check("选人页身份不重复", "魔法使·魔法使" not in text)


def t_travel():
    w = W.World(W.DEFAULT_DATA)
    w.d["actors"]["博丽灵梦"]["sub"] = "境内"
    check("能算到别处的步行分钟", w.travel_minutes("博丽神社", "人类村落") == 25)
    check("会飞的角色行程下限按 1/8", w.travel_floor({"op": "goto", "place": "人类村落"}) == 3)
    check("goto 不存在的地点被拦", w.apply({"op": "goto", "place": "不存在的城"}) is not None)
    check("goto 人类村落成功", w.apply({"op": "goto", "place": "人类村落"}) is None
          and w.here_place() == "人类村落")
    check("goto 后地点里的子区域合法", w.here_sub() in w.subs())
    # 走向隔壁子区域
    w.d["actors"]["博丽灵梦"]["place"] = "博丽神社"
    w.d["actors"]["博丽灵梦"]["sub"] = "境内"
    check("走门去廊下", w.apply({"op": "move", "sub": "廊下"}) is None and w.here_sub() == "廊下")


def t_data():
    data = W.load_default()
    check("世界数据有 44 个地点", len(data["places"]) >= 40, str(len(data["places"])))
    check("世界数据有 100+ 人", len(data["actors"]) >= 100, str(len(data["actors"])))
    check("人物日程地点都真实存在",
          all(seg["place"] in data["places"] for a in data["actors"].values() for seg in a["plan"]))
    check("每个子区域至少一件物体",
          all(any(o["place"] == p and o["sub"] == s for o in data["objects"].values())
              for p, d in data["places"].items() for s in d["subs"]))
    w = W.World(data)
    ok = all(w.travel_minutes("博丽神社", p) is not None for p in data["places"])
    check("所有地点步行可达", ok)


def t_choices():
    w = W.World(W.DEFAULT_DATA)
    import ui as U
    ui = U.UI(plain=True)
    ch = ui.make_choices(w)
    check("有编号选项", 2 <= len(ch) <= 6, str(len(ch)))
    check("选项标签不重复", len({c[0] for c in ch}) == len(ch))


def t_autosave():
    w = W.World(W.DEFAULT_DATA)
    import ui as U
    ui = U.UI(plain=True)
    n1 = R.save_auto(w, "第一次", ui)
    check("自动存档写入", n1 == 1 and os.path.exists(os.path.join(R.AUTO_DIR, "auto_0001.json")))
    idx = R.load_index()
    check("索引记录了一档", len([e for e in idx["entries"] if e.get("kind") == "auto"]) == 1)
    # 把索引塞到 100 档，再存一档，应淘汰最旧
    ents = []
    for i in range(R.AUTO_MAX):
        ents.append({"file": "auto/fake_%03d.json" % i, "kind": "auto", "label": "旧",
                     "ts": "t", "clock": "第1天 08:00", "place": "博丽神社·境内"})
    idx["entries"] = ents
    R.save_index(idx)
    n2 = R.save_auto(w, "第一百零一次", ui)
    idx2 = R.load_index()
    check("自动存档上限 100", n2 == R.AUTO_MAX and len([e for e in idx2["entries"] if e.get("kind") == "auto"]) == R.AUTO_MAX,
          str(n2))
    save_manual_name = R.save_manual(w, "测试手动档", ui)
    check("手动存档写入", os.path.exists(os.path.join(R.MAN_DIR, save_manual_name)))


def t_api():
    w = W.World(W.DEFAULT_DATA)
    old = (R.API_INI, R.CONFIG_TXT)
    R.API_INI = os.path.join(TMP, "api.ini")
    R.CONFIG_TXT = os.path.join(TMP, "API配置.txt")
    try:
        R.CFG.update({"model": "deepseek-chat", "base": "https://api.deepseek.com/v1",
                      "key": "sk-abcdef123456", "local_model": "qwen35-4b-abliterated:latest",
                      "ollama": "http://127.0.0.1:11434"})
        R.write_api_ini()
        txt = open(R.API_INI, "r", encoding="utf-8").read()
        check("api.ini 写了模型", "PLAY_MODEL=deepseek-chat" in txt, txt[:200])
        check("api.ini 写了密钥", "PLAY_OAI_KEY=sk-abcdef123456" in txt)
        check("密钥显示打码", R.mask("sk-abcdef123456") == "…3456")
        cfg = R.new_cfg(type("A", (), {"fake": False, "no_ai": False, "temp": 0.8, "timeout": 90})())
        check("新配置生效", cfg.model == "deepseek-chat" and cfg.base.startswith("https://api.deepseek.com"))
        host = G.GM(w, cfg)
        cfg2 = R.new_cfg(type("A", (), {"fake": False, "no_ai": False, "temp": 0.8,
                                        "timeout": 90, "model": "local-only",
                                        "oai_base": "", "oai_key": "",
                                        "local_model": ""})())
        host.cfg = cfg2
        check("主持人可以中途换配置", host.cfg.base == cfg2.base)
    finally:
        R.API_INI, R.CONFIG_TXT = old
        R.CFG.update({"model": "", "base": "", "key": "", "local_model": "", "ollama": ""})


def t_config_txt():
    path = os.path.join(TMP, "API配置.txt")
    io.open(path, "w", encoding="utf-8").write(
        "# 注释\n模型: my-model\nAPI地址： https://example.com/v1\n"
        "密钥 = \"sk-abc123\"\n本地模型=qwen35-4b-abliterated\n")
    old = (R.INI, R.API_INI, R.CONFIG_TXT, R.CFG.copy())
    R.INI = os.path.join(TMP, "no.ini")
    R.API_INI = os.path.join(TMP, "no2.ini")
    R.CONFIG_TXT = path
    for k in R.CFG:
        R.CFG[k] = ""
    try:
        R.load_ini()
        check("纯文本读模型", R.CFG["model"] == "my-model")
        check("纯文本读地址", R.CFG["base"] == "https://example.com/v1")
        check("纯文本读密钥去引号", R.CFG["key"] == "sk-abc123")
        check("纯文本读本地模型", R.CFG["local_model"] == "qwen35-4b-abliterated")
        check("配置文件名被记录", any(p.endswith("API配置.txt") for p in R.CFG_FILES))
        # 写回：中文键模板
        R.write_api_ini()
        txt = io.open(path, encoding="utf-8").read()
        check("写回含中文键", "模型=my-model" in txt and "密钥=sk-abc123" in txt)
        check("写回含说明", "不会随更新被覆盖" in txt)
    finally:
        R.INI, R.API_INI, R.CONFIG_TXT = old[0], old[1], old[2]
        R.CFG.clear()
        R.CFG.update(old[3])
        for k in ("PLAY_MODEL", "PLAY_OAI_BASE", "PLAY_OAI_KEY", "PLAY_LOCAL_MODEL"):
            os.environ.pop(k, None)


def t_info_rel():
    import contextlib
    w = W.World()
    u = U.UI(plain=True)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        u.show_info(w, "八云紫")
    t = buf.getvalue()
    check("资料页有名字", "八云紫" in t)
    check("资料页有能力", "操纵界线" in t)
    check("资料页有符卡", "四重结界" in t)
    check("资料页有对玩家的关系", "对你：" in t)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        u.show_info(w, "查无此人")
    check("查不到的人有提示", "没有叫" in buf.getvalue())
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        u.show_relations(w)
    t = buf.getvalue()
    check("关系表有标题", "关系表" in t)
    check("关系表有档位", "挚友" in t and "熟人" in t)
    check("关系表有统计", "统计" in t)
    check("关系表列出魔理沙", "雾雨魔理沙" in t)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        u.frame(w)
    flat = buf.getvalue()
    check("顶栏有身份", "身份：人类·巫女" in flat)
    check("顶栏有能力", "能力：操纵灵气" in flat)
    check("顶栏有符卡", "珠符" in flat)


def t_handoff():
    """大模型拒答 → 本地接手 → 写回中性简报；全程 monkeypatch，不联网。"""
    w = W.World(W.DEFAULT_DATA)
    cfg = G.ModelCfg()
    host = G.GM(w, cfg)
    calls = []

    def fake_chat(cfg_, messages, which="big", max_tokens=700, temperature=None):
        calls.append(which)
        if which == "big":
            return "抱歉，我无法协助生成这段内容。", ""
        if messages[0]["content"].startswith("把下面这段"):
            return "玩家在廊下倒了茶，茶壶变热。", ""
        return ('{"narration":"本地接手：她给壶里续了水。","minutes":4,'
                '"changes":[{"op":"obj","id":"茶壶","state":{"water":0.8}}]}'), ""

    old = G.chat
    G.chat = fake_chat
    try:
        res = host.turn("倒杯茶")
    finally:
        G.chat = old
    check("拒答后由本地接手", res.get("source") == "local", str(res.get("source")))
    check("中性简报写回上下文", "茶" in (host.scene_brief or ""), host.scene_brief)
    check("走了 big→local→local(中性化)", calls == ["big", "local", "local"], str(calls))


def t_norm():
    """模型把 narration 写成数组、minutes 写成字符串也能收。"""
    d = {"narration": ["你倒了茶。", "茶香散开。"], "minutes": "7", "changes": []}
    G._norm(d)
    check(" narration 数组拼成一段", d["narration"] == "你倒了茶。茶香散开。")
    check("minutes 转成整数", d["minutes"] == 7 and isinstance(d["minutes"], int))
    d2 = {"narration": None, "minutes": "abc"}
    G._norm(d2)
    check("异常值兜底", d2["narration"] == "" and d2["minutes"] == 5)


def t_ini_alias():
    """手写的 API_KEY= / MODEL= / API_BASE= 也要认得。"""
    import tempfile
    d = tempfile.mkdtemp(prefix="inialias_")
    path = os.path.join(d, "api.ini")
    io.open(path, "w", encoding="utf-8").write(
        "API_KEY=sk-x\nMODEL=m1\nAPI_BASE=http://127.0.0.1:1/v1\nOLLAMA_BASE=http://127.0.0.1:11434\n")
    old_ini, old_api, old_txt = R.INI, R.API_INI, R.CONFIG_TXT
    R.INI, R.API_INI, R.CONFIG_TXT = path + ".none", path, path + ".none2"
    for k in R.CFG:
        R.CFG[k] = ""
    try:
        R.load_ini()
        check("别名 API_KEY 生效", bool(R.CFG.get("key")))
        check("别名 MODEL 生效", R.CFG.get("model") == "m1")
        check("别名 API_BASE 生效", R.CFG.get("base") == "http://127.0.0.1:1/v1")
    finally:
        R.INI, R.API_INI, R.CONFIG_TXT = old_ini, old_api, old_txt


def t_ping_fail():
    cfg = G.ModelCfg(base="http://127.0.0.1:1/v1", key="k", model="m", timeout=3)
    ok, msg = G.ping(cfg)
    check("ping 失败要给出原因", (not ok) and ("URLError" in msg or "HTTP" in msg), msg[:60])


def t_fake_loop():
    script = os.path.join(TMP, "inp.txt")
    with open(script, "w", encoding="utf-8") as f:
        f.write("倒杯茶\n去廊下\n/save 测试档\n/load 1\n/quit\n")
    out = subprocess.run([sys.executable, os.path.join(HERE, "run_play.py"),
                          "--fake", "--plain", "--script", script, "--turns", "2"],
                         capture_output=True, text=True, encoding="utf-8",
                         env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=180)
    check("假模型整局退出码 0", out.returncode == 0, (out.stderr or "")[-500:])
    check("画出了状态栏", ("幻想乡日常" in out.stdout or "博丽神社" in out.stdout) and "体力" in out.stdout)
    check("有编号选项", "1 " in out.stdout and "看看周围" in out.stdout)
    check("回合有叙述", "壶身有点凉" in out.stdout, (out.stdout or "")[-300:])
    check("自动存档落到临时目录", os.path.isdir(os.path.join(TMP, "saves", "auto")))


def t_stats():
    w = W.World()
    w.set_player("雾雨魔理沙")
    me = w.actor("雾雨魔理沙")
    me.update({"place": "博丽神社", "sub": "境内", "xy": [10, 6], "body": 95,
               "spirit": 60, "mood": 0, "drunk": 0, "satiety": 50, "coins": 30})
    me["body"] = 5
    err = w.apply({"op": "goto", "place": "永远亭"})
    check("体力<10 走不了远路", bool(err) and ("走不动" in err or "抬不动" in err), err)
    me["body"] = 95
    check("体力够就能走", w.apply({"op": "goto", "place": "永远亭"}) is None)
    me.update({"place": "博丽神社", "sub": "境内"})
    me["body"] = 15
    slow = w.travel_floor({"op": "goto", "place": "红魔馆"})
    me["body"] = 95
    fast = w.travel_floor({"op": "goto", "place": "红魔馆"})
    check("体力低时路更慢", slow > fast, (slow, fast))

    # 吃：集市里的饭团
    me.update({"place": "人类村落", "sub": "集市", "body": 50, "satiety": 30})
    rice = [o for o in w.objects_in() if o["label"] == "饭团"][0]
    me["satiety"] = 30
    check("吃一口加饱食", w.apply({"op": "eat", "id": "饭团"}) is None)
    check("吃了饱食涨到 55", me["satiety"] == 55, me["satiety"])
    check("吃一口体力也涨", me["body"] == 56, me["body"])
    check("饭团份数减一", int(rice["state"]["left"]) == 5, rice["state"])
    for _ in range(5):
        me["satiety"] = 20
        w.apply({"op": "eat", "id": "饭团"})
    check("吃光后再吃被打回", bool(w.apply({"op": "eat", "id": "饭团"})))

    # 买
    w.actor(w.player)["coins"] = 30
    check("钱不够买不了", bool(w.apply({"op": "buy", "item": "酒", "cost": 99})))
    check("买得起就能买", w.apply({"op": "buy", "item": "团子", "cost": 4}) is None)
    check("买东西扣钱", w.actor(w.player)["coins"] == 26, w.actor(w.player)["coins"])

    # 喝
    me.update({"place": "博丽神社", "sub": "廊下", "drunk": 0})
    jar = w.obj("酒坛")
    before = int(jar["state"].get("remaining", 0))
    check("喝一杯加醉意", w.apply({"op": "drink", "id": "酒坛"}) is None)
    check("醉意涨到 12", me["drunk"] == 12, me["drunk"])
    check("坛里少一份", int(jar["state"]["remaining"]) == before - 1)
    jar["state"]["remaining"] = 0
    check("空坛喝不出东西", bool(w.apply({"op": "drink", "id": "酒坛"})))

    # 符卡
    w.set_player("博丽灵梦")
    me = w.actor("博丽灵梦")
    me.update({"place": "博丽神社", "sub": "境内", "spirit": 80, "body": 70})
    w.d["flags"]["神社香火"] = 10
    sp = me["spells"][0]
    check("灵力够就能用符卡", w.apply({"op": "spell", "name": sp}) is None)
    check("用符卡扣 12 点灵力", me["spirit"] == 68, me["spirit"])
    check("神社用符卡加香火", int(w.d["flags"]["神社香火"]) == 12, w.d["flags"]["神社香火"])
    check("不认识的符卡被打回", bool(w.apply({"op": "spell", "name": "月亮「不存在的符」"})))
    me["spirit"] = 5
    check("灵力不足被打回", bool(w.apply({"op": "spell", "name": sp})))
    me["spirit"] = 80
    before_aff = int(w.actor("雾雨魔理沙").get("aff", {}).get(w.player, 0))
    w.actor("雾雨魔理沙").update({"place": "博丽神社", "sub": "境内", "body": 70})
    check("对熟人用符卡也算出手", w.apply({"op": "spell", "name": sp, "target": "雾雨魔理沙",
                                          "attack": True}) is None)
    check("挨了一发掉好感", int(w.actor("雾雨魔理沙")["aff"][w.player]) < before_aff)

    # 神社回灵力
    me.update({"spirit": 50, "satiety": 60, "place": "博丽神社", "sub": "境内"})
    w.advance(60)
    check("神社里每小时回灵力", me["spirit"] >= 53, me["spirit"])

    # 醉酒拐错门
    me.update({"drunk": 80, "place": "博丽神社", "sub": "境内", "body": 90})
    w.rnd.random = lambda: 0.0
    w.apply({"op": "move", "sub": "廊下"})
    check("醉了会拐错门", any("拐错了门" in x for x in w.narration), w.narration[-2:])

    # 体征提示与界面
    me.update({"body": 5, "satiety": 5, "drunk": 65, "spirit": 5})
    st = w.describe_state()
    check("体征提示体力", "走远路" in st)
    check("体征提示饥饿", "肚子在叫" in st)
    check("体征提示醉酒", "酒劲上头" in st)
    check("体征提示灵力", "灵力见底" in st)
    ui = U.UI(plain=True)
    out = io.StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        ui.frame(w)
    finally:
        sys.stdout = old
    check("界面显示灵力", "灵力" in out.getvalue())


def t_bag():
    w = W.World()
    labels = [it["label"] for it in w.items_of()]
    check("玩家有起始道具", "御币" in labels, labels)
    check("状态卡写身上", "身上：御币" in w.describe_state())
    check("从身上丢东西", w.apply({"op": "drop", "label": "御币"}) is None)
    check("丢掉之后身上没有", all(it["label"] != "御币" for it in w.items_of()))
    check("丢下的东西落到地上", any(o["label"] == "御币" for o in w.objects_in()))
    check("给 NPC 东西", w.apply({"op": "give", "to": "雾雨魔理沙", "label": "团子",
                                 "kind": "food"}) is None)
    check("NPC 收到东西", any(it["label"] == "团子" for it in w.items_of("雾雨魔理沙")))
    check("从 NPC 那里拿东西", w.apply({"op": "give", "from": "雾雨魔理沙", "label": "团子"}) is None)
    check("拿到自己身上", any(it["label"] == "团子" for it in w.items_of()))
    check("NPC 身上没了", all(it["label"] != "团子" for it in w.items_of("雾雨魔理沙")))
    me = w.actor(w.player)
    me["spirit"] = 50
    check("用道具改数值", w.apply({"op": "use_item", "label": "团子",
                                  "effect": {"spirit": 5}, "consume": False}) is None)
    check("道具效果生效", me["spirit"] == 55, me["spirit"])
    check("不消耗还留在身上", any(it["label"] == "团子" for it in w.items_of()))
    check("用不存在的道具被打回", bool(w.apply({"op": "use_item", "label": "月光宝盒"})))
    ui = U.UI(plain=True)
    out = io.StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        ui.frame(w)
    finally:
        sys.stdout = old
    check("界面写出身上", "身上：" in out.getvalue())


def t_hint():
    w = W.World()
    cfg = G.ModelCfg(fake=False, no_ai=True)
    adv, src, err = G.hint(w, cfg, "怎么才能让神社香火变高")
    check("规则版给建议", len(adv) > 0 and src == "rule", (adv, src))
    check("建议里有香火相关", any("香火" in x or "符卡" in x for x in adv), adv)
    adv2, src2, _ = G.hint(w, cfg, "怎么赚钱")
    check("问题不同建议不同", any("集市" in x or "钱" in x for x in adv2), adv2)
    cfg2 = G.ModelCfg(fake=False, no_ai=False, base="http://x/v1", model="m")
    old_chat = G.chat
    def fake_chat(cfg, msgs, which="big", max_tokens=700, temperature=None):
        return '{"advice": ["先去赛钱箱投一枚钱", "然后在神社里用一次符卡"]}', ""
    G.chat = fake_chat
    try:
        adv3, src3, _ = G.hint(w, cfg2, "香火")
    finally:
        G.chat = old_chat
    check("模型版采纳建议", src3 == "big" and len(adv3) == 2, (adv3, src3))
    check("模型版建议内容", "赛钱箱" in adv3[0])


def t_footer():
    w = W.World()
    ui = U.UI(plain=True)
    out = io.StringIO()
    old = sys.stdout
    sys.stdout = out
    try:
        ui.frame(w)
    finally:
        sys.stdout = old
    text = out.getvalue()
    for cmd in ("/bag", "/hint", "/info", "/rel", "/save", "/load", "/as", "/quit"):
        check("底部有指令 %s" % cmd, cmd in text)


def t_rel_world():
    w = W.World()
    pairs = w._pairs()
    check("数据里有 NPC 关系", len(pairs) > 1000, len(pairs))
    check("关系对称可取", w._rel("八云紫", "八云蓝") == w._rel("八云蓝", "八云紫"))
    check("玩家关系单独算", w._rel(w.player, "雾雨魔理沙") >= 25,
          w._rel(w.player, "雾雨魔理沙"))
    # 让两个熟人在同一间屋子里，关系应该自己往上走
    w.d["actors"]["八云紫"].update({"place": "博丽神社", "sub": "境内", "awake": True})
    w.d["actors"]["八云蓝"].update({"place": "博丽神社", "sub": "境内", "awake": True})
    w._pairs()["八云紫|八云蓝"] = 40
    w.rnd.random = lambda: 0.0
    before = w._rel("八云紫", "八云蓝")
    w.advance(15)
    check("同房关系会升温", w._rel("八云紫", "八云蓝") > before,
          (before, w._rel("八云紫", "八云蓝")))
    # 关系好的人会特地来找对方
    w2 = W.World()
    w2.d["actors"]["八云紫"].update({"place": "博丽神社", "sub": "境内", "awake": True})
    w2.d["actors"]["八云蓝"].update({"place": "人类村落", "sub": "广场", "awake": True})
    for k in list(w2._pairs()):
        w2._pairs()[k] = 0
    w2._pairs()["八云紫|八云蓝"] = 40
    w2.rnd.random = lambda: 0.0
    for _ in range(96):
        w2.advance(15)
        if w2.d.get("visits"):
            break
    check("发生过串门", bool(w2.d.get("visits")), w2.d.get("visits"))
    v = (w2.d.get("visits") or [{}])[-1]
    check("串门双方在场", w2.d["actors"][v["a"]]["place"] == v["place"])
    check("串门写了事实", any(f["kind"] == "visit" for f in w2.d["facts"]))
    me = w2.actor(w2.player)
    me["place"], me["sub"] = v["place"], v["sub"]
    st = w2.describe_state()
    check("状态卡写出串门", "最近串门" in st)


def main():
    try:
        for fn in (t_json, t_refusal, t_world, t_occupy, t_plan, t_gossip,
                   t_wait, t_segments, t_ambient, t_talk_rel, t_feud, t_rel,
                   t_room_tiers, t_pick, t_hydrate, t_norm, t_ini_alias, t_ping_fail,
                   t_travel, t_data, t_choices,
                   t_autosave, t_api, t_config_txt, t_info_rel, t_handoff, t_fake_loop, t_tilemap, t_cards, t_stats, t_bag, t_hint, t_footer, t_rel_world):
            print("\n[%s]" % fn.__name__)
            fn()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("\n" + ("全部通过" if not FAILS else "失败 %d 项：%s" % (len(FAILS), FAILS)))
    return 0 if not FAILS else 1



def _flat(rows):
    body = "".join(x.strip("|") for x in rows if not x.startswith("+"))
    return body.replace(" ", "").replace("\u3000", "")


def _sub(needle, hay):
    it = iter(hay.replace("·", ""))
    return all(ch in it for ch in needle.replace("·", ""))


def t_tilemap():
    w = W.World()
    me = w.actor(w.player)
    me.update({"place": "红魔馆", "sub": "图书馆", "xy": [8, 6]})
    rows = w.tilemap(90)
    check("格子图有标题", any("红魔馆·图书馆" in x for x in rows))
    check("格子图上写名字", any("博丽灵梦" in x for x in rows))
    check("格子图有玩家标记", any("★" in x for x in rows))
    check("格子图有物体名", any(("书架" in x or "灯台" in x) for x in rows))
    check("格子图不超宽", all(W._dw(x) <= 90 for x in rows))

    me.update({"place": "红魔馆", "sub": "大门", "xy": [4, 3]})
    crowd = _flat(w.tilemap(90))
    everyone = [n for n in w.actors_in(sub="大门", place="红魔馆")]
    check("拥挤时的名字都写全", all(_sub(n, crowd) for n in everyone), everyone)
    w.actor("赫卡提亚·拉碧斯拉祖利").update({"place": "红魔馆", "sub": "大门", "xy": [1, 1]})
    crowd2 = _flat(w.tilemap(90))
    check("超长名字也不截断", _sub("赫卡提亚·拉碧斯拉祖利", crowd2))

    me.update({"place": "红魔馆", "sub": "大厅", "xy": [10, 7]})
    tall = w.tilemap(90, max_h=8)
    check("小视窗会缩格", any("缩格" in x for x in tall))
    sur = w.surround_info(90)
    check("周围有其它区域", any("同地点其它区域" in x for x in sur))
    check("周围有连着的房间", any("这间连着" in x for x in sur))
    check("周围有可去地点", any("出去可去" in x for x in sur))


if __name__ == "__main__":
    sys.exit(main())
