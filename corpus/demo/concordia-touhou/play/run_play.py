# -*- coding: utf-8 -*-
"""幻想乡日常 —— 把「随便说话、随便走走」跑起来的入口。

    python play/run_play.py                 # 用 playdata_world.json 开局
    python play/run_play.py --list          # 看能扮演谁
    python play/run_play.py --as 雾雨魔理沙
    python play/run_play.py --no-ai         # 不用模型，规则版
    python play/run_play.py --fake          # 假模型演示（0 调用）

存档：每次输入都会写一份自动存档到 saves/auto/，最多留 100 份；
/save 存手动档，/load 列出最近的存档按序号读回。
"""
import argparse
import copy
import getpass
import io
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm                                                    # noqa: E402
import tracing                                               # noqa: E402
import ui as ui_mod                                          # noqa: E402
import world as world_mod                                    # noqa: E402
from combat import launch as battle_launch                   # noqa: E402
from sidequest import model as sidequest                     # noqa: E402

if getattr(sys, "frozen", False):
    HERE = os.path.dirname(sys.executable)

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    if not sys.stdin.isatty():
        # 从管道/重定向读入时按 UTF-8 解，免得 Windows 控制台按 GBK 解出乱码
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def _safe(text):
    """去掉代理项等无法写进 JSON 的字符（管道输入解错时会带进来）。"""
    return "".join(ch for ch in (text or "")
                   if not (0xD800 <= ord(ch) <= 0xDFFF))

DATA = world_mod.DATA
INI = os.path.join(HERE, "run_play.ini")
API_INI = os.path.join(HERE, "api.ini")
CONFIG_TXT = os.path.join(HERE, "API配置.txt")   # 用户手改的纯文本配置，升级不会被覆盖
CFG_FILES = []                                   # 实际读到的配置文件，启动时显示
SAVE_DIR = os.environ.get("PLAY_SAVE_DIR") or os.path.join(HERE, "saves")
AUTO_DIR = os.path.join(SAVE_DIR, "auto")
MAN_DIR = os.path.join(SAVE_DIR, "manual")
INDEX = os.path.join(SAVE_DIR, "index.json")
AUTO_MAX = 100

HELP = """\
指令：
  /api            设置大模型（模型名/API 地址/密钥）与本地兜底模型，写进 API配置.txt
  /save [名字]    存手动档
  /load [序号]    列出最近的存档，按序号读回；不带序号会先列出来
  /autosave       看自动存档用量与最近几档
  /status         看当前状态
  /look           看看周围
  /bag            看看自己身上有什么
  /hint [目标]    问 AI「怎么样才能…」，只给建议，不改变世界
  /battle [支线]  打一场弹幕支线；不带名字就在当前地点挑一场
  /info [名字]    角色资料（身份/能力/人设/别名/符卡/关系）
  /rel            关系表（挚友/熟人/不对付/宿敌/不睦）
  /as 名字        换扮演的角色（如 /as 雾雨魔理沙）
  /help           这份说明
  /quit           离开（会存一次）

玩法：
  直接打字，比如「把茶壶提过来倒一杯」「去人类村落看看」「跟魔理沙说句话」；
  也可以输入下面的数字选项。时间由 AI 判定，走过路的时间不会少于路网距离。
"""

CFG = {"model": "", "base": "", "key": "", "local_model": "", "ollama": ""}
ENV = {"model": "PLAY_MODEL", "base": "PLAY_OAI_BASE", "key": "PLAY_OAI_KEY",
       "local_model": "PLAY_LOCAL_MODEL", "ollama": "OLLAMA_BASE"}

# 手写 ini 时常用的别名（大小写不敏感），免得写 API_KEY= 就被静默忽略
ALIASES = {
    # 纯文本配置里允许写中文键，免得为难
    "model": ("play_model", "model", "模型", "模型名"),
    "base": ("play_oai_base", "oai_base", "api_base", "openai_base", "base",
             "api地址", "地址", "接口地址"),
    "key": ("play_oai_key", "oai_key", "api_key", "openai_api_key", "openai_key", "key",
            "密钥", "api密钥", "apikey"),
    "local_model": ("play_local_model", "local_model", "本地模型", "兜底模型"),
    "ollama": ("ollama_base", "ollama", "ollama地址"),
}
_WARNED = set()


# ------------------------------------------------------------------ 配置
def _kv_lines(path):
    """宽松解析：支持 = ／ ： ／ :，去引号，容忍 BOM、缩进、空行和注释。"""
    out = []
    try:
        text = io.open(path, encoding="utf-8-sig").read()
    except Exception as exc:
        print("读取 %s 失败：%s" % (path, exc))
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(";") or line.startswith("//"):
            continue
        cut = -1
        for sep in ("=", "：", ":"):
            i = line.find(sep)
            if i > 0 and (cut < 0 or i < cut):
                cut = i
        if cut <= 0:
            continue
        k = line[:cut].strip()
        v = line[cut + 1:].strip()
        v = v.strip('"').strip("'").strip("“”‘’").strip()
        if k and v:
            out.append((k, v))
    return out


def load_ini():
    """读配置：run_play.ini（旧）→ api.ini（旧）→ API配置.txt（新的，优先）。"""
    CFG_FILES.clear()
    for path in (INI, API_INI, CONFIG_TXT):
        if not os.path.exists(path):
            continue
        before = dict(CFG)
        for k, v in _kv_lines(path):
            low = k.lower()
            for key, env in ENV.items():
                if low == env.lower() or low in ALIASES[key]:
                    CFG[key] = v
        if CFG != before or os.path.abspath(path) == os.path.abspath(CONFIG_TXT):
            CFG_FILES.append(path)
    for key, env in ENV.items():
        if CFG[key]:
            os.environ[env] = CFG[key]


TXT_TEMPLATE = """# 幻想乡日常 —— API 配置（这个文件不会随更新被覆盖）
# 改完保存，重新启动游戏即可。键名可以写英文，也可以写中文。
# 只需填前三行就能用：模型 / API地址 / 密钥

模型=%s
API地址=%s
密钥=%s
本地模型=%s
Ollama地址=%s
"""


def write_api_ini():
    """写外置纯文本配置（同时留一份 api.ini 给旧版本读）。"""
    os.makedirs(HERE, exist_ok=True)
    with io.open(CONFIG_TXT, "w", encoding="utf-8", newline="\n") as f:
        f.write(TXT_TEMPLATE % (CFG.get("model", ""), CFG.get("base", ""),
                                CFG.get("key", ""), CFG.get("local_model", ""),
                                CFG.get("ollama", "")))
    with io.open(API_INI, "w", encoding="utf-8", newline="\n") as f:
        f.write("# 由游戏内 /api 写入；也可以直接改这个文件\n")
        for key, env in ENV.items():
            f.write("%s=%s\n" % (env, CFG.get(key, "")))


def mask(key):
    if not key:
        return "（未设）"
    return "…" + key[-4:] if len(key) > 4 else "已设"


def describe_cfg(cfg, args):
    if getattr(args, "fake", False):
        return "模式：演示（假模型，0 调用）"
    if getattr(args, "no_ai", False):
        return "模式：规则（0 调用）"
    if cfg.base and cfg.model:
        return "大模型：%s @ %s（密钥 %s）——每回合优先调用" % (
            cfg.model, cfg.base, "已设" if cfg.key else "未设！")
    missing = [n for n, v in (("模型名", cfg.model), ("API 地址", cfg.base)) if not v]
    return "大模型未启用：还缺 %s；每回合先用本地模型" % "、".join(missing or ["配置"])


def new_cfg(args):
    return gm.ModelCfg(
        base=CFG.get("base") or getattr(args, "oai_base", "") or "",
        key=CFG.get("key") or getattr(args, "oai_key", "") or "",
        model=CFG.get("model") or getattr(args, "model", "") or "",
        local_model=CFG.get("local_model") or getattr(args, "local_model", "") or gm.DEFAULT_LOCAL,
        local_base=(CFG.get("ollama") or "") + "/v1" if CFG.get("ollama") else None,
        fake=getattr(args, "fake", False), no_ai=getattr(args, "no_ai", False),
        temperature=getattr(args, "temp", 0.8), timeout=getattr(args, "timeout", 90))


# ------------------------------------------------------------------ 存档
def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def load_index():
    try:
        with open(INDEX, "r", encoding="utf-8") as f:
            idx = json.load(f)
    except Exception:
        idx = {}
    idx.setdefault("next", 1)
    idx.setdefault("entries", [])
    return idx


def save_index(idx):
    os.makedirs(SAVE_DIR, exist_ok=True)
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=1)


def _entry(world, file, kind, label):
    return {"file": file, "kind": kind, "label": label[:40], "ts": _now(),
            "clock": world.clock_text(), "place": "%s·%s" % (world.here_place(), world.here_sub())}


def save_auto(world, label, ui):
    label = _safe(label)
    os.makedirs(AUTO_DIR, exist_ok=True)
    idx = load_index()
    name = "auto_%04d.json" % idx["next"]
    idx["next"] += 1
    world.save(os.path.join(AUTO_DIR, name))
    idx["entries"].append(_entry(world, os.path.join("auto", name), "auto", label))
    autos = [e for e in idx["entries"] if e.get("kind") == "auto"]
    while len(autos) > AUTO_MAX:
        old = autos.pop(0)
        try:
            os.remove(os.path.join(SAVE_DIR, old["file"]))
        except OSError:
            pass
        idx["entries"].remove(old)
    save_index(idx)
    ui.auto_n = len([e for e in idx["entries"] if e.get("kind") == "auto"])
    return ui.auto_n


def save_manual(world, label, ui):
    label = _safe(label)
    os.makedirs(MAN_DIR, exist_ok=True)
    idx = load_index()
    slug = "".join(ch for ch in (label or "手动") if ch.isalnum() or ch in "_-")[:20] or "手动"
    name = "manual_%s_%04d.json" % (slug, idx["next"])
    idx["next"] += 1
    world.save(os.path.join(MAN_DIR, name))
    idx["entries"].append(_entry(world, os.path.join("manual", name), "manual", label or "手动存档"))
    save_index(idx)
    return name


def list_saves(ui, idx, n=15):
    items = idx["entries"][-n:][::-1]
    if not items:
        print("还没有存档。")
        return []
    print("\n  最近的存档（序号越大越新）：")
    for i, e in enumerate(items):
        tag = "自动" if e.get("kind") == "auto" else "手动"
        print("   %2d) [%s] %s  %s  %s  %s" % (i + 1, tag, e.get("ts"), e.get("clock"),
                                             e.get("place"), e.get("label")))
    print()
    return items


# ------------------------------------------------------------------ 变更
def _dedupe(text):
    """把模型偶发的重复句收掉，空行也折掉。"""
    seen, out = set(), []
    for ln in (text or "").split("\n"):
        for sent in ln.replace("！", "。").replace("？", "。").split("。"):
            key = sent.strip()
            if not key or key in seen:
                continue
            seen.add(key)
            out.append(key + "。")
    return "".join(out)


def probe(world, changes):
    """在副本上试一遍，拿到会被打回的原因（不动真世界）。"""
    tmp = copy.deepcopy(world)
    errs = []
    for c in changes or []:
        if not isinstance(c, dict):
            errs.append("改动格式不对")
            continue
        err = tmp.apply(c)
        if err:
            errs.append(err)
    return errs


def do_turn(text, host, world, ui, args):
    start = world.minutes
    res = host.turn(text)
    api_err = res.get("api_error")
    if api_err and api_err not in _WARNED:
        _WARNED.add(api_err)
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]),
                "（大模型没接上，已用本地接手：%s）" % str(api_err)[:90])
    rejects = probe(world, res.get("changes") or [])
    first_rejects = list(rejects)
    src = res.get("source", "")
    if rejects and src in ("big", "local") and not args.fake:
        res = host.turn(text, reject_note="；".join(rejects))
        rejects = probe(world, res.get("changes") or [])
        if not (res.get("changes") or []) and first_rejects:
            # 重问后模型干脆什么都不改了：把第一次没落地的原因留着给玩家看
            rejects = first_rejects
    floors = []
    for c in res.get("changes") or []:
        f = world.travel_floor(c)
        if f:
            floors.append(f)
    floor = max(floors) if floors else 0
    for c in res.get("changes") or []:
        err = world.apply(c)
        if err:
            rejects.append(err)
    mins = int(res.get("minutes") or 1)
    if floor:
        mins = max(mins, floor)
    mins = max(1, min(480, mins))
    world.advance(mins)
    clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
    for line in world.narration:
        ui.push(clock, line)
    world.narration.clear()
    narration = _dedupe(res.get("narration") or "") or "（没有叙述）"
    ui.push(clock, narration)
    if text.strip():
        world.add_fact("你%s" % text.strip()[:28], visible=0.35, kind="act")
    rumor = ""
    for who in world.actors_in(awake_only=True):
        if who != world.player:
            rumor = world.rumor_on_meet(who)
            if rumor:
                break
    if rumor:
        ui.push(clock, rumor)
    if rejects:
        ui.push(clock, "（有 %d 处没落地：%s）" % (len(rejects), "；".join(rejects[:3])))
    calls = host.cfg.calls
    footer = "用了 %d 分钟　来源 %s　调用 大%d/本%d/拒%d" % (
        mins, src or "?", calls.get("big", 0), calls.get("local", 0), calls.get("fail", 0))
    return footer


# ------------------------------------------------------------------ 交互
def set_api(ui, host, args, world):
    print("\n  当前：大模型 %s @ %s（密钥 %s）\n        本地 %s @ %s\n" % (
        CFG.get("model") or "未设", CFG.get("base") or "未设", mask(CFG.get("key")),
        CFG.get("local_model") or gm.DEFAULT_LOCAL, CFG.get("ollama") or gm.OLLAMA))
    print("  直接回车保持原值，输入 - 清空。\n")
    model = ui.ask_raw(" 模型名（如 deepseek-chat）[%s]: " % (CFG.get("model") or "未设"))
    base = ui.ask_raw(" API 地址（如 https://api.deepseek.com/v1）[%s]: " % (CFG.get("base") or "未设"))
    if getattr(args, "script", ""):
        key = ui.ask_raw(" API KEY（回车保持）: ")      # 脚本/管道模式下 getpass 会吞输入
    else:
        try:
            key = getpass.getpass(" API KEY（不显示，回车保持）[%s]: " % mask(CFG.get("key")))
        except Exception:
            key = ui.ask_raw(" API KEY（回车保持）: ")
    local = ui.ask_raw(" 本地兜底模型 [%s]: " % (CFG.get("local_model") or gm.DEFAULT_LOCAL))
    ollama = ui.ask_raw(" Ollama 地址 [%s]: " % (CFG.get("ollama") or gm.OLLAMA))

    for name, val in (("model", model), ("base", base), ("key", key),
                      ("local_model", local), ("ollama", ollama)):
        val = (val or "").strip()
        if val == "-":
            CFG[name] = ""
        elif val:
            CFG[name] = val
    write_api_ini()
    for k, env in ENV.items():
        if CFG[k]:
            os.environ[env] = CFG[k]
        else:
            os.environ.pop(env, None)
    cfg = new_cfg(args)
    host.cfg = cfg
    print("\n  已写入 %s" % CONFIG_TXT)
    print("  （api.ini 也同步了一份，旧版本可读）")
    if cfg.base and cfg.model and not cfg.fake:
        print("  正在测试大模型……", end="", flush=True)
        ok, msg = gm.ping(cfg)
        print(("  通了" if ok else "  没通") + "：" + msg)
    print("  大模型：%s @ %s（密钥 %s）；本地：%s @ %s\n" % (
        CFG.get("model") or "未设", CFG.get("base") or "未设", mask(CFG.get("key")),
        cfg.local_model, cfg.ollama))


def battle_run(tpl, world, ui):
    """开一场弹幕窗，把胜负结算写回世界。"""
    spec = sidequest.build_spec(tpl, world)
    print("  【%s】" % (tpl.get("title") or "弹幕"))
    print("  " + sidequest.summary(tpl, world))
    if tpl.get("reason"):
        print("  " + tpl["reason"])
    if tpl.get("intro"):
        print("  " + tpl["intro"])
    clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
    ui.push(clock, "【支线·%s】%s" % (spec.get("nature_label"), tpl.get("title") or "弹幕"))
    print("  弹幕窗开了：方向键/WASD 移动，Shift 低速，X 符卡，Esc 暂停。")
    result = battle_launch.run_battle(spec)
    for line in sidequest.settle(world, tpl, result):
        print("  " + line)
        ui.push("", line)
    return result


def do_battle(rest, world, ui):
    tpl = sidequest.find(world, rest)
    if tpl is None and not (rest or "").strip():
        cand = sidequest.at_place(world)
        if cand:
            tpl = cand[0]
    if tpl is None:
        print("  这里没有可打的支线；可以 /battle 夜巡 指定名字。")
        return
    battle_run(tpl, world, ui)


def main_menu(ui, idx):
    """标题菜单：新游戏 / 读档 / 退出。返回 ("new",None)、("load",路径) 或 None。"""
    entries = idx.get("entries") or []
    lines = [
        "",
        "        " + "幻想乡日常",
        "        —— 一个可以随便说话、随便走走的幻想乡 ——",
        "",
        "   1. 新游戏",
        "   2. 读档（共 %d 份）" % len(entries),
        "   3. 退出",
        "",
    ]
    ui.draw(lines)
    while True:
        raw = ui.ask_raw(" 选择 [1/2/3]: ")
        if raw in ("", "1"):
            return ("new", None)
        if raw == "2":
            if not entries:
                print("  还没有存档。")
                continue
            items = list_saves(ui, idx)
            sel = ui.ask_raw(" 读哪一档？（回车取消）: ")
            if not sel:
                continue
            try:
                entry = items[int(sel) - 1]
            except (ValueError, IndexError):
                print("  没有这个序号。")
                continue
            return ("load", os.path.join(SAVE_DIR, entry["file"]))
        if raw in ("3", "q", "quit"):
            return None
        print("  输入 1、2 或 3。")


def handle_command(cmd, host, world, ui, args):
    """返回 (handled, new_host, new_world)"""
    parts = cmd.split(None, 1)
    c = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if c in ("/q", "/quit", "/exit"):
        return "quit", host, world
    if c in ("/help", "/h", "/?"):
        print(HELP)
        return True, host, world
    if c == "/api":
        set_api(ui, host, args, world)
        return True, host, world
    if c == "/save":
        name = save_manual(world, rest or "手动", ui)
        print("  已存档：%s" % name)
        return True, host, world
    if c == "/autosave":
        idx = load_index()
        autos = [e for e in idx["entries"] if e.get("kind") == "auto"]
        print("  自动存档 %d/%d 份，最近：" % (len(autos), AUTO_MAX))
        for e in autos[-2:]:
            print("   %s  %s  %s" % (e.get("ts"), e.get("clock"), e.get("place")))
        return True, host, world
    if c == "/load":
        idx = load_index()
        if not rest:
            items = list_saves(ui, idx)
            if not items:
                return True, host, world
            sel = ui.ask_raw(" 读哪一档？（回车取消）: ")
        else:
            items = list_saves(ui, idx)
            sel = rest
        try:
            n = int(sel)
            entry = items[n - 1]
        except (ValueError, IndexError, TypeError):
            print("  没有这个序号。")
            return True, host, world
        path = os.path.join(SAVE_DIR, entry["file"])
        try:
            world = world_mod.World.load(path)
        except Exception as exc:
            print("  读档失败：%s" % exc)
            return True, host, world
        host = gm.GM(world, host.cfg)
        host.scene_brief = ""
        ui.hist = []
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), "（读档：%s）" % entry.get("ts"))
        print("  已读档：%s" % entry.get("ts"))
        return True, host, world
    if c == "/as":
        name = world._actor_name(rest) if rest else ""
        if not name or not world.actor(name):
            print("  没有「%s」这个人。用 /status 或 --list 看有哪些人。" % rest)
            return True, host, world
        world.set_player(name)
        a = world.actor(name)
        world.d["places"][a.get("place")]  # 校验地点存在
        ui.hist = []
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), "（现在是 %s）" % name)
        return True, host, world
    if c in ("/info", "/资料", "/who"):
        ui.show_info(world, rest)
        return True, host, world
    if c in ("/rel", "/关系"):
        ui.show_relations(world)
        return True, host, world
    if c in ("/bag", "/道具", "/物品"):
        ui.show_bag(world)
        return True, host, world
    if c in ("/battle", "/duel", "/fight"):
        do_battle(rest, world, ui)
        return True, host, world
    if c in ("/hint", "/提示", "/advice"):
        advice, src, err = gm.hint(world, host.cfg, rest, fake=getattr(args, "fake", False))
        advice, src, err = gm.hint(world, host.cfg, rest, fake=getattr(args, "fake", False))
        clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
        ui.push(clock, "【提示】%s" % (rest or "现在能做什么"))
        print("\n  【提示】%s　（%s）" % ("—— " + rest if rest else "现在能做什么", src))
        for i, a in enumerate(advice, 1):
            print("   %d. %s" % (i, a))
            ui.push("", "  %d. %s" % (i, a))
        if err:
            print("   （模型没接上，用的是本地规则建议：%s）" % err[:80])
        return True, host, world
    if c in ("/look", "/status"):
        if c == "/look":
            for ln in world.describe_state().split("\n"):
                print("  " + ln)
        else:
            me = world.actor(world.player) or {}
            print("  %s　体力%d 心情%+d 醉意%d 饱食%d 文%d" % (
                world.player, me.get("body", 0), me.get("mood", 0), me.get("drunk", 0),
                me.get("satiety", 0), me.get("coins", 0)))
            print("  %s·%s　%s" % (world.here_place(), world.here_sub(), world.clock_text()))
        return True, host, world
    return False, host, world


def run(args):
    if args.config:
        global CONFIG_TXT
        CONFIG_TXT = os.path.abspath(args.config)
    load_ini()
    tracing.configure(getattr(args, "trace", "") or "", getattr(args, "replay", "") or "")
    if args.list:
        w = world_mod.World.load(args.data) if args.data else world_mod.World()
        names = sorted(w.d["actors"])
        print("可扮演 %d 人：" % len(names))
        print("、".join(names))
        return 0
    world = world_mod.World.load(args.data) if args.data else (
        world_mod.World.load(args.load) if args.load else
        world_mod.World(seed=getattr(args, "seed", 17)))
    if args.as_name:
        name = world._actor_name(args.as_name)
        if not world.actor(name):
            print("没有「%s」这个人。" % args.as_name)
            return 1
        world.set_player(name)
    cfg = new_cfg(args)
    print("  " + describe_cfg(cfg, args))
    if CFG_FILES:
        print("  配置：%s" % "、".join(os.path.basename(p) for p in CFG_FILES))
    ui = ui_mod.UI(plain=args.plain)
    idx = load_index()
    ui.auto_n = len([e for e in idx["entries"] if e.get("kind") == "auto"])

    loaded = bool(args.load)
    if (not args.script and not args.as_name and not args.load
            and sys.stdin.isatty()):
        choice = main_menu(ui, idx)
        if choice is None:
            print("  下次见。")
            return 0
        if choice[0] == "load":
            try:
                world = world_mod.World.load(choice[1])
            except Exception as exc:
                print("  读档失败：%s" % exc)
                return 1
            loaded = True
    host = gm.GM(world, cfg)
    if not loaded and not args.as_name and (getattr(args, "pick", False)
                                            or (not args.script and sys.stdin.isatty())):
        who = ui.pick_actor(world)
        world.set_player(who)

    inputs = None
    if args.script:
        try:
            with open(args.script, "r", encoding="utf-8") as f:
                inputs = [ln.rstrip("\n") for ln in f]
        except OSError as exc:
            print("读不了脚本：%s" % exc)
            return 1
    else:
        ui.splash(world, cfg)

    turns = 0

    def act_loop(line):
        nonlocal host, world
        line = line.strip()
        if not line:
            return True
        if line.startswith("/"):
            act, host, world = handle_command(line, host, world, ui, args)
            if act == "quit":
                save_auto(world, "退出", ui)
                print("  下次见。")
                return False
            if act is True:
                save_auto(world, _safe(line)[:40], ui)
            return True
        if line.isdigit() and ui.choices:
            k = int(line)
            if not (1 <= k <= len(ui.choices)):
                return True
            line = ui.choices[k - 1][1]
            print("  " + line)
        t0 = time.time()
        footer = do_turn(line, host, world, ui, args)
        save_auto(world, _safe(line)[:40], ui)
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]),
                "（%s　%.1fs）" % (footer.strip(), time.time() - t0))
        if not args.script and not getattr(args, "no_encounter", False):
            tpl = sidequest.encounter(world)
            if tpl:
                print("  ……半路上有人拦住了你。")
                battle_run(tpl, world, ui)
                save_auto(world, "支线", ui)
        return True

    if inputs is None:
        ui.make_choices(world)
        ui.frame(world, host)
        while True:
            line = ui.ask()
            if not line:
                continue
            turns += 1
            if not act_loop(line):
                break
            if args.turns and turns >= args.turns:
                break
            ui.make_choices(world)
            ui.frame(world, host)
    else:
        for raw in inputs:
            line = raw.strip()
            if not line:
                continue
            turns += 1
            ui.make_choices(world)
            ui.frame(world, host)
            print("  > " + line)
            if not act_loop(line):
                break
            ui.frame(world, host)
            if args.turns and turns >= args.turns:
                break
    if args.save and not os.path.exists(args.save):
        world.save(args.save)
        print("已另存：%s" % args.save)
    return 0


def main():
    if "--battle-window" in sys.argv:
        i = sys.argv.index("--battle-window")
        from combat import window
        return window.main(sys.argv[i + 1:])
    p = argparse.ArgumentParser(description="幻想乡日常")
    p.add_argument("--as", dest="as_name", default="", help="扮演谁（不给就开局选）")
    p.add_argument("--pick", action="store_true", help="强制开局选人（管道/脚本里也能用）")
    p.add_argument("--list", action="store_true")
    p.add_argument("--data", default="", help="世界数据 json（默认 playdata_world.json）")
    p.add_argument("--load", default="", help="开局载入存档")
    p.add_argument("--save", default="", help="退出时另存到指定路径")
    p.add_argument("--model", default="")
    p.add_argument("--oai-base", default="")
    p.add_argument("--oai-key", default="")
    p.add_argument("--local-model", default="")
    p.add_argument("--fake", action="store_true", help="假模型演示，0 调用")
    p.add_argument("--no-ai", action="store_true", help="纯规则，0 调用")
    p.add_argument("--plain", action="store_true", help="不要清屏/颜色")
    p.add_argument("--config", default="", help="手工指定配置文件（默认读 exe 同目录 API配置.txt）")
    p.add_argument("--script", default="")
    p.add_argument("--turns", type=int, default=0)
    p.add_argument("--temp", type=float, default=0.8)
    p.add_argument("--timeout", type=int, default=90)
    p.add_argument("--seed", type=int, default=17, help="世界随机种子（回放/快照用）")
    p.add_argument("--no-encounter", action="store_true", help="关掉随机弹幕遭遇")
    p.add_argument("--trace", default="", help="把模型调用录到 jsonl（录制）")
    p.add_argument("--replay", default="", help="按 jsonl 回放模型调用，不联网（回放）")
    args = p.parse_args()
    try:
        return run(args)
    except KeyboardInterrupt:
        print("\n下次见。")
        return 0
    finally:
        tracing.close()


if __name__ == "__main__":
    sys.exit(main())
