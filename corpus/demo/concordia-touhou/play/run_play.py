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
from combat import duel as duel_mod                        # noqa: E402
from combat import launch as battle_launch                   # noqa: E402
from core import economy as economy_mod                    # noqa: E402
from core import effects as effects_mod                    # noqa: E402
from core import encounters as encounters_mod              # noqa: E402
from core import events as events_mod                      # noqa: E402
from core import groups as groups_mod                      # noqa: E402
from core import homestead as homestead_mod                # noqa: E402
from core import routines as routines_mod                  # noqa: E402
from core import situations as situations_mod              # noqa: E402
from core import traits as traits_mod                      # noqa: E402
from core import ventures as ventures_mod                  # noqa: E402
from sidequest import model as sidequest                   # noqa: E402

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
日常与探索：
  直接打字即可行动或对话（如「倒杯茶」「去人类村落」「跟魔理沙打招呼」），也可输入下方数字选项。
  /look           查看当前场景概要与 2D 地图（/map 仅看地图）
  /bag            查看背包物品
  /status         查看自身状态、名号与环境（/info [名字] 看任意角色资料）
  /rel            查看关系表与不睦记录
  /cal [名字]     查看四季历法与角色周期日程
  /log            回看最近剧情记录
  /hint [目标]    向 AI 询问下一步建议（不改变世界）

生活、经济与事件（不带参数直接打开编号菜单）：
  /shop           逛当地商铺（含编号买货、收入背包与出售背包物品）
  /job            接取或查看当地轻量零工（/job list 仅查看）
  /biz            经营产业（一键启用本行、自由创业、照看、升级、雇人、居所设施）
  /group          查看与管理所属团体财政（调薪、分成、赏赐、注资、申请加薪）
  /quest [支线]   查看进行中/已完结的支线，或处理已触发的当地支线
  /situation      查看并介入发酵中的区域风波（简写 /sit）
  /encounter      查看幻想乡随机事件库规模与近期奇遇记录（奇遇会在日常走动中自然触发）

系统与存档：
  /save [名字]    存手动档
  /load [序号]    分页浏览与筛选全部存档（顶部含自动/手动用量），或按序号直读
  /as 名字        切换扮演角色（如 /as 雾雨魔理沙）
  /api            按编号修改大模型 / 本地模型配置
  /help           这份说明
  /quit           离开（自动存档）

快捷直达（兼容命令行写法）：
  /battle [支线|角色] [--stg] · /peace [支线] [persuade|treat|ally] · /sell <物品>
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
_CMD_MUTATED = False


def _is_interactive(args):
    return (not getattr(args, "script", "")) and sys.stdin.isatty()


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
    entries = idx.get("entries") or []
    items = (entries[-n:] if n else entries)[::-1]
    if not items:
        print("还没有存档。")
        return []
    print("\n  最近的存档（1 号最新，共 %d 份）：" % len(entries))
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
        err = tmp.apply(c, from_gm=True)
        if err:
            errs.append(err)
    return errs


def _snapshot_state(world):
    me = world.actor(world.player) or {}
    return {
        "place": me.get("place"),
        "sub": me.get("sub"),
        "body": int(me.get("body", 0) or 0),
        "spirit": int(me.get("spirit", 0) or 0),
        "mood": int(me.get("mood", 0) or 0),
        "drunk": int(me.get("drunk", 0) or 0),
        "satiety": int(me.get("satiety", 0) or 0),
        "coins": int(me.get("coins", 0) or 0),
        "aff": dict(me.get("aff") or {}),
        "bag": [it.get("label") for it in (world.items_of() or []) if it.get("label")],
    }


def _diff_state(before, world):
    me = world.actor(world.player) or {}
    diffs = []
    for key, label in (("body", "体力"), ("spirit", "灵力"), ("mood", "心情"),
                       ("drunk", "醉意"), ("satiety", "饱食"), ("coins", "文")):
        d = int(me.get(key, 0) or 0) - before[key]
        if d:
            diffs.append("%s %+d" % (label, d))
    aff_now = me.get("aff") or {}
    for name in set(before["aff"]) | set(aff_now):
        d = int(aff_now.get(name, 0) or 0) - int(before["aff"].get(name, 0) or 0)
        if d:
            diffs.append("%s好感 %+d" % (name, d))
    bag_now = [it.get("label") for it in (world.items_of() or []) if it.get("label")]
    for item in bag_now:
        if bag_now.count(item) > before["bag"].count(item) and ("获得 " + item) not in diffs:
            diffs.append("获得 " + item)
    for item in before["bag"]:
        if before["bag"].count(item) > bag_now.count(item) and ("失去 " + item) not in diffs:
            diffs.append("失去 " + item)
    moved_place = (me.get("place") != before["place"])
    moved_sub = (me.get("sub") != before["sub"])
    return moved_place, moved_sub, diffs


def do_turn(text, host, world, ui, args):
    before = _snapshot_state(world)
    res = host.turn(text)
    api_err = res.get("api_error")
    if api_err and api_err not in _WARNED:
        _WARNED.add(api_err)
        msg = "（大模型没接上，已用本地接手：%s）" % str(api_err)[:90]
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg)
        if not getattr(args, "box", False):
            print("  " + msg)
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
        err = world.apply(c, from_gm=True)
        if err:
            rejects.append(err)
    mins = int(res.get("minutes") or 1)
    if floor:
        mins = max(mins, floor)
    mins = max(1, min(480, mins))
    world.advance(mins)
    clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
    ambient = list(world.narration)
    for line in ambient:
        ui.push(clock, line)
    world.narration.clear()
    narration = _dedupe(res.get("narration") or "") or "（没有叙述）"
    ui.push(clock, narration)
    if text.strip():
        world.add_fact("你%s" % text.strip()[:28], visible=0.35, kind="act")
    rumor = ""
    for who in world.actors_in(awake_only=True):
        if who != world.player:
            rumor = world.rumor_on_meet(who, cooldown=15)
            if rumor:
                break
    if rumor:
        ui.push(clock, rumor)
    if rejects:
        ui.push(clock, "（有 %d 处没落地：%s）" % (len(rejects), "；".join(rejects[:3])))
    moved_place, moved_sub, diffs = _diff_state(before, world)
    calls = host.cfg.calls
    footer = "用了 %d 分钟　来源 %s　调用 大%d/本%d/拒%d" % (
        mins, src or "?", calls.get("big", 0), calls.get("local", 0), calls.get("fail", 0))
    return {
        "clock": clock,
        "mins": mins,
        "narration": narration,
        "ambient": ambient,
        "rumor": rumor,
        "rejects": rejects,
        "moved_place": moved_place,
        "moved_sub": moved_sub,
        "diffs": diffs,
        "footer": footer,
    }


# ------------------------------------------------------------------ 交互
def set_api(ui, host, args, world=None):
    """按编号修改大模型 / 本地兜底配置，支持常用厂商一键预设，回车即保存并测试。"""
    presets = (
        ("DeepSeek", "deepseek-chat", "https://api.deepseek.com/v1"),
        ("通义千问 (DashScope)", "qwen-plus", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
        ("OpenAI", "gpt-4o-mini", "https://api.openai.com/v1"),
        ("纯规则模式（清空全部 API，0 延迟离线玩）", "", ""),
    )
    changed = False
    while True:
        print("\n  === 模型配置 ===")
        print("   p) 一键套用常用厂商预设（DeepSeek / 通义千问 / OpenAI / 纯规则）")
        print("   1) 模型名       ：%s" % (CFG.get("model") or "未设"))
        print("   2) API 地址     ：%s" % (CFG.get("base") or "未设"))
        print("   3) API 密钥     ：%s" % mask(CFG.get("key")))
        print("   4) 本地兜底模型 ：%s" % (CFG.get("local_model") or gm.DEFAULT_LOCAL or "未设"))
        print("   5) Ollama 地址  ：%s" % (CFG.get("ollama") or gm.OLLAMA))
        print("   0) 保存并测试（直接回车亦可；修改某项时输入 - 清空）")
        raw = ui.ask_raw(" 修改编号 [p / 1-5 / 0或回车完成]: ").strip().lower()
        if not raw or raw in ("0", "q", "done", "ok"):
            break
        if raw == "p":
            print("\n  常用厂商预设：")
            for idx_p, (pname, pmodel, pbase) in enumerate(presets, 1):
                tail = ("（%s）" % pmodel) if pmodel else ""
                print("   %d) %s%s" % (idx_p, pname, tail))
            praw = ui.ask_raw(" 选择预设 [1-%d / 回车取消]: " % len(presets)).strip()
            if praw.isdigit() and 1 <= int(praw) <= len(presets):
                pname, pmodel, pbase = presets[int(praw) - 1]
                CFG["model"] = pmodel
                CFG["base"] = pbase
                if not pmodel:
                    CFG["key"] = ""
                    print("  已清空云端 API 配置，将使用纯规则或本地模式。")
                else:
                    print("  已套用 %s 预设（模型：%s，地址：%s）。" % (pname, pmodel, pbase))
                    kval = ui.ask_raw("  请粘贴你的 API 密钥（回车跳过稍后再填）: ").strip()
                    if kval:
                        CFG["key"] = kval
                changed = True
            continue
        if raw == "1":
            val = ui.ask_raw(" 模型名（如 deepseek-chat，- 清空）: ").strip()
            if val == "-":
                CFG["model"] = ""
                changed = True
            elif val:
                CFG["model"] = val
                changed = True
        elif raw == "2":
            val = ui.ask_raw(" API 地址（如 https://api.deepseek.com/v1，- 清空）: ").strip()
            if val == "-":
                CFG["base"] = ""
                changed = True
            elif val:
                CFG["base"] = val
                changed = True
        elif raw == "3":
            if getattr(args, "script", ""):
                val = ui.ask_raw(" API KEY（- 清空）: ")
            else:
                try:
                    val = getpass.getpass(" API KEY（不显示，- 清空）: ")
                except Exception:
                    val = ui.ask_raw(" API KEY（- 清空）: ")
            val = (val or "").strip()
            if val == "-":
                CFG["key"] = ""
                changed = True
            elif val:
                CFG["key"] = val
                changed = True
        elif raw == "4":
            val = ui.ask_raw(" 本地兜底模型（- 恢复默认）: ").strip()
            if val == "-":
                CFG["local_model"] = ""
                changed = True
            elif val:
                CFG["local_model"] = val
                changed = True
        elif raw == "5":
            val = ui.ask_raw(" Ollama 地址（- 恢复默认）: ").strip()
            if val == "-":
                CFG["ollama"] = ""
                changed = True
            elif val:
                CFG["ollama"] = val
                changed = True
        else:
            print("  请输入 1-5 选择要改的项目，或直接回车保存。")

    if changed:
        write_api_ini()
        for k, env in ENV.items():
            if CFG[k]:
                os.environ[env] = CFG[k]
            else:
                os.environ.pop(env, None)
    cfg = new_cfg(args)
    if host is not None:
        host.cfg = cfg
    if changed:
        print("\n  已写入 %s" % CONFIG_TXT)
    if cfg.base and cfg.model and not cfg.fake:
        print("  正在测试大模型……", end="", flush=True)
        ok, msg = gm.ping(cfg)
        print(("  通了" if ok else "  没通") + "：" + msg)
    print("  当前：%s\n" % describe_cfg(cfg, args))
    return cfg


def shop_menu(world, ui):
    """交互式商铺菜单：支持编号购买（加 p 收入背包）与切换出售背包物品。返回是否产生变更。"""
    mutated = False
    while True:
        items = economy_mod.shop_items(world)
        me = world.actor(world.player) or {}
        bag = world.items_of() or []
        print("\n  %s 招牌商铺（派系声望 %+d · 持有 %s）：" % (
            effects_mod.region_of_place(world.here_place()),
            world.faction_standing(),
            economy_mod.format_coins(me.get("coins", 0)),
        ))
        for i, it in enumerate(items, 1):
            note = ("｜%s" % it["demand_note"]) if it.get("demand_note") else ""
            eff = economy_mod.item_effect_summary(it)
            eff_s = ("｜%s" % eff) if eff else ""
            print("   %2d) %s（%s｜余%d%s%s）" % (
                i, it["label"], economy_mod.format_coins(it["final_price"]),
                int(it.get("stock_left", 0)), eff_s, note))
        sell_hint = " / s 出售背包(%d件)" % len(bag) if bag else ""
        raw = ui.ask_raw(" 商铺 [编号购买 / 编号p收入背包%s / 回车返回]: " % sell_hint).strip()
        if not raw or raw.lower() in ("0", "q", "quit", "返回"):
            return mutated
        low = raw.lower()
        if low in ("s", "sell", "卖", "出售"):
            if not bag:
                print("  身上空着手，没有可卖的东西。")
                continue
            print("\n  出售背包物品（当地行情）：")
            for idx_b, it in enumerate(bag, 1):
                q = economy_mod.sell_quote(world, it)
                star = "★跨区溢价 " if q.get("cross_region") else ""
                print("   %2d) %s → %s（%s%s）" % (
                    idx_b, it.get("label"), economy_mod.format_coins(q["price"]), star, q.get("reason") or ""))
            sraw = ui.ask_raw(" 出售编号 [1-%d / 回车返回]: " % len(bag)).strip()
            if not sraw or sraw.lower() in ("0", "q"):
                continue
            if sraw.isdigit() and 1 <= int(sraw) <= len(bag):
                target_label = bag[int(sraw) - 1].get("label") or ""
            else:
                target_label = sraw
            ok_s, msg_s, _ = economy_mod.sell_item(world, target_label)
            print("  " + msg_s)
            if ok_s:
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_s)
                mutated = True
            continue
        pack = False
        tok = low
        if tok.endswith("p") and tok[:-1].strip().isdigit():
            pack = True
            tok = tok[:-1].strip()
        elif "--pack" in raw:
            pack = True
            tok = raw.replace("--pack", "").strip()
        if tok.isdigit() and 1 <= int(tok) <= len(items):
            item_q = items[int(tok) - 1]["label"]
        else:
            item_q = raw.replace("--pack", "").strip()
        ok_b, msg_b, _ = economy_mod.buy_item(world, item_q, consume_now=(False if pack else None))
        print("  " + msg_b)
        if ok_b:
            ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_b)
            mutated = True


def _pick_venture_query(world, ui, action_label):
    vs = ventures_mod.list_ventures(world)
    if not vs:
        return None
    if len(vs) == 1:
        return vs[0]["name"]
    print("  选择要%s的产业：" % action_label)
    for i, v in enumerate(vs, 1):
        st = "营业中" if v.get("status") == "open" else "歇业"
        print("   %d) %s（@%s · Lv%d · %s）" % (i, v["name"], v["place"], v.get("level", 1), st))
    raw = ui.ask_raw(" 产业编号 [1-%d / 回车取消]: " % len(vs)).strip()
    if raw.isdigit() and 1 <= int(raw) <= len(vs):
        return vs[int(raw) - 1]["name"]
    return None


def biz_menu(world, ui):
    """交互式产业经营菜单：用编号代替 9 个英文子指令。返回是否产生变更。"""
    mutated = False
    while True:
        vs = ventures_mod.detail_lines(world)
        owned = ventures_mod.list_ventures(world)
        nat = ventures_mod.native_venture_spec(world, world.player)
        owned_names = {v.get("name") for v in owned}
        print()
        for ln in vs:
            print("  " + ln)
        actions = []
        if owned:
            actions.append(("tend", "亲自照看产业（提升今日口碑与客流）"))
            actions.append(("strategy", "调整经营策略（薄利 / 常规 / 精品）"))
            actions.append(("stock", "向原料库备料（从背包投入农产/鱼矿/特产）"))
            actions.append(("toggle", "营业 / 歇业切换（歇业零扣费）"))
            actions.append(("upgrade", "升级产业规模"))
            actions.append(("staff", "雇佣 / 解雇帮手"))
            actions.append(("event", "举办茶会 / 推广造势"))
        if nat["name"] not in owned_names and len(owned) < 2:
            actions.append(("native", "启用原著本行：%s（@%s · 启动 %s）" % (
                nat["name"], nat["place"], economy_mod.format_coins(nat["startup"]))))
        if len(owned) < 2:
            actions.append(("open", "自由创办新产业（在当前地点 %s）" % world.here_place()))
        actions.append(("home", "购置居所永久设施"))

        print("")
        for i, (_, lbl) in enumerate(actions, 1):
            print("   %d) %s" % (i, lbl))
        raw = ui.ask_raw(" 产业操作 [1-%d / 回车返回]: " % len(actions)).strip()
        if not raw or raw.lower() in ("0", "q", "quit", "返回"):
            return mutated
        if not raw.isdigit() or not (1 <= int(raw) <= len(actions)):
            print("  请输入 1-%d 之间的编号。" % len(actions))
            continue
        code = actions[int(raw) - 1][0]
        ok_v, msg_v = False, ""
        if code == "native":
            gid, _, role = groups_mod.group_of_actor(world, world.player)
            ok_v, msg_v, _ = ventures_mod.open_native_venture(world, group_id=(gid if role == "leader" else None))
        elif code == "open":
            arch_keys = list(ventures_mod.ARCHETYPES.keys())
            print("\n  选择产业类型：")
            for i, k in enumerate(arch_keys, 1):
                sp = ventures_mod.ARCHETYPES[k]
                print("   %d) %s（启动 %s｜日维护 %s）— %s" % (
                    i, sp["label"], economy_mod.format_coins(sp["startup"]),
                    economy_mod.format_coins(sp["daily_cost"]), sp["desc"]))
            araw = ui.ask_raw(" 类型编号 [1-%d / 回车取消]: " % len(arch_keys)).strip()
            if not araw.isdigit() or not (1 <= int(araw) <= len(arch_keys)):
                continue
            arch = arch_keys[int(araw) - 1]
            vname = ui.ask_raw(" 店名（回车取消）: ").strip()
            if not vname:
                continue
            pitch = ui.ask_raw(" 一句话特色（可直接回车用默认）: ").strip()
            ok_v, msg_v, _ = ventures_mod.open_custom_venture(world, vname, arch, pitch=pitch)
        elif code == "tend":
            q = _pick_venture_query(world, ui, "照看")
            if q is None:
                continue
            ok_v, msg_v = ventures_mod.tend_venture(world, q)
        elif code == "strategy":
            q = _pick_venture_query(world, ui, "调整策略")
            if q is None:
                continue
            st_keys = list(ventures_mod.STRATEGIES.keys())
            print("\n  选择经营策略：")
            for idx_s, sk in enumerate(st_keys, 1):
                sp = ventures_mod.STRATEGIES[sk]
                print("   %d) %s — %s" % (idx_s, sp["label"], sp["desc"]))
            sraw = ui.ask_raw(" 策略编号 [1-%d / 回车取消]: " % len(st_keys)).strip()
            if not sraw.isdigit() or not (1 <= int(sraw) <= len(st_keys)):
                continue
            ok_v, msg_v = ventures_mod.set_venture_strategy(world, st_keys[int(sraw) - 1], query=q)
        elif code == "stock":
            q = _pick_venture_query(world, ui, "备料")
            if q is None:
                continue
            bag = world.items_of() or []
            if not bag:
                print("  背包空空如也，先去商铺打包、种田或钓鱼备点料吧。")
                continue
            print("\n  选择要投入原料库的物品：")
            for idx_b, it in enumerate(bag, 1):
                print("   %2d) %s" % (idx_b, it.get("label")))
            braw = ui.ask_raw(" 物品编号 [1-%d / 回车取消]: " % len(bag)).strip()
            if not braw.isdigit() or not (1 <= int(braw) <= len(bag)):
                continue
            ok_v, msg_v = ventures_mod.stock_venture(world, bag[int(braw) - 1].get("label") or "", query=q)
        elif code == "toggle":
            q = _pick_venture_query(world, ui, "切换状态")
            if q is None:
                continue
            ok_v, msg_v = ventures_mod.toggle_venture(world, q)
        elif code == "upgrade":
            q = _pick_venture_query(world, ui, "升级")
            if q is None:
                continue
            ok_v, msg_v = ventures_mod.upgrade_venture(world, q)
        elif code == "staff":
            q = _pick_venture_query(world, ui, "管理帮手")
            if q is None:
                continue
            sr = ui.ask_raw(" 1) 雇佣帮手  2) 解雇帮手 [回车取消]: ").strip()
            if sr == "1":
                who = ui.ask_raw(" 要雇佣的角色名（需有交情）: ").strip()
                if not who:
                    continue
                wraw = ui.ask_raw(" 日薪（直接回车按默认）: ").strip()
                wage = int(wraw) if wraw.isdigit() else None
                ok_v, msg_v = ventures_mod.hire_staff(world, who, query=q, wage=wage)
            elif sr == "2":
                who = ui.ask_raw(" 要解雇的角色名: ").strip()
                if not who:
                    continue
                ok_v, msg_v = ventures_mod.fire_staff(world, who, query=q)
            else:
                continue
        elif code == "event":
            q = _pick_venture_query(world, ui, "造势")
            if q is None:
                continue
            braw = ui.ask_raw(" 推广预算文钱（回车用默认）: ").strip()
            bval = int(braw) if braw.isdigit() else None
            ok_v, msg_v = ventures_mod.host_promo_event(world, query=q, budget=bval)
        elif code == "home":
            owned_h = set(world.d.get("home_upgrades") or [])
            h_items = [(k, u) for k, u in ventures_mod.HOME_UPGRADES.items() if k not in owned_h]
            if not h_items:
                print("  所有居所设施都已购齐了。")
                continue
            print("\n  可购置居所设施：")
            for i, (_, u) in enumerate(h_items, 1):
                print("   %d) %s（%s）— %s" % (
                    i, u["label"], economy_mod.format_coins(u["price"]), u.get("desc") or ""))
            hraw = ui.ask_raw(" 设施编号 [1-%d / 回车取消]: " % len(h_items)).strip()
            if not hraw.isdigit() or not (1 <= int(hraw) <= len(h_items)):
                continue
            ok_v, msg_v = ventures_mod.buy_home_upgrade(world, h_items[int(hraw) - 1][0])

        if msg_v:
            print("  " + msg_v)
        if ok_v:
            ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_v)
            _flush_narration(world, ui)
            mutated = True


def group_menu(world, ui):
    """交互式团体财政菜单：按领袖/成员身份只展示可用操作。返回是否产生变更。"""
    mutated = False
    while True:
        gl = groups_mod.detail_lines(world)
        print()
        for ln in gl:
            print("  " + ln)
        gid, g, role = groups_mod.group_of_actor(world, world.player)
        if not gid or not g:
            print()
            return mutated
        members = [m for m in (g.get("members") or []) if m != world.player]
        if role == "leader":
            actions = [
                ("wage", "调整成员日薪"),
                ("split", "调整公库分成比例"),
                ("bonus", "给成员发放赏赐"),
                ("fund", "向公库注资"),
            ]
        else:
            actions = [
                ("raise", "向领袖申请加薪"),
                ("fund", "向公库注资"),
            ]
        print("")
        for i, (_, lbl) in enumerate(actions, 1):
            print("   %d) %s" % (i, lbl))
        raw = ui.ask_raw(" 团体操作 [1-%d / 回车返回]: " % len(actions)).strip()
        if not raw or raw.lower() in ("0", "q", "quit", "返回"):
            return mutated
        if not raw.isdigit() or not (1 <= int(raw) <= len(actions)):
            print("  请输入 1-%d 之间的编号。" % len(actions))
            continue
        code = actions[int(raw) - 1][0]
        ok_g, msg_g = False, ""
        if code in ("wage", "bonus"):
            if not members:
                print("  目前没有其他成员。")
                continue
            for i, m in enumerate(members, 1):
                w_cur = (g.get("wages") or {}).get(m, 0)
                print("   %d) %s（当前日薪 %s）" % (i, m, economy_mod.format_coins(w_cur)))
            mr = ui.ask_raw(" 成员编号 [1-%d / 回车取消]: " % len(members)).strip()
            if not mr.isdigit() or not (1 <= int(mr) <= len(members)):
                continue
            target_m = members[int(mr) - 1]
            ar = ui.ask_raw(" 金额（文）: ").strip()
            if not ar.isdigit():
                print("  请输入数字金额。")
                continue
            if code == "wage":
                ok_g, msg_g = groups_mod.set_member_wage(world, target_m, int(ar))
            else:
                ok_g, msg_g = groups_mod.grant_bonus(world, target_m, int(ar))
        elif code == "split":
            sr = ui.ask_raw(" 成员分成百分比（0-80）: ").strip()
            if not sr.isdigit():
                print("  请输入整数百分比。")
                continue
            ok_g, msg_g = groups_mod.set_split_ratio(world, int(sr))
        elif code == "fund":
            fr = ui.ask_raw(" 注资金额（文）: ").strip()
            if not fr.isdigit():
                print("  请输入数字金额。")
                continue
            ok_g, msg_g = groups_mod.fund_treasury(world, int(fr))
        elif code == "raise":
            rr = ui.ask_raw(" 期望日薪增量（回车默认 150 文）: ").strip()
            inc = int(rr) if rr.isdigit() else 150
            ok_g, msg_g = groups_mod.request_raise(world, delta=inc)
        if msg_g:
            print("  " + msg_g)
        if ok_g:
            ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_g)
            mutated = True


def situation_menu(world, ui):
    """交互式区域风波菜单：查看并按编号选择介入化解。返回是否产生变更。"""
    sits = situations_mod.detail_lines(world)
    print()
    for ln in sits:
        print("  " + ln)
    actives = situations_mod.active_situations(world)
    if not actives:
        print()
        return False
    print("")
    for i, s in enumerate(actives, 1):
        at_here = "★此地" if s.get("place") == world.here_place() else ("@" + (s.get("place") or s.get("region") or "?"))
        print("   %d) 介入「%s」（%s）" % (i, s.get("title"), at_here))
    raw = ui.ask_raw(" 介入编号 [1-%d / 回车返回]: " % len(actives)).strip()
    if not raw or raw.lower() in ("0", "q", "quit", "返回"):
        return False
    if not raw.isdigit() or not (1 <= int(raw) <= len(actives)):
        print("  请输入 1-%d 之间的编号。" % len(actives))
        return False
    pick = actives[int(raw) - 1]
    ok_s, msg_s = situations_mod.resolve_situation(world, pick.get("id") or pick.get("title"), method="help", require_here=True)
    print("  " + msg_s)
    if ok_s:
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_s)
        return True
    return False


def choice_encounter_menu(enc, world, ui, interactive=True):
    """L3 玩家可交互随机奇遇菜单：展示情境并让玩家从 2~3 个选项中抉择。"""
    if not enc:
        return False
    choices = enc.get("choices") or []
    if not choices:
        return False
    print("\n  ══【奇遇·%s】══" % (enc.get("title") or "路遇奇事"))
    if enc.get("intro"):
        print("  " + enc["intro"])
    if not interactive:
        ok, outcome, notes = encounters_mod.resolve_choice(world, enc, 0)
        if ok:
            print("  " + outcome)
            if notes:
                print("  （%s）" % "，".join(notes))
        return ok
    print("")
    for i, ch in enumerate(choices, 1):
        avail, reason = encounters_mod.check_choice_available(world, enc, ch)
        costs = []
        if int(ch.get("coins_cost", 0)) > 0:
            costs.append("花%d文" % int(ch["coins_cost"]))
        if int(ch.get("body_cost", 0)) > 0:
            costs.append("体力-%d" % int(ch["body_cost"]))
        if int(ch.get("spirit_cost", 0)) > 0:
            costs.append("灵力-%d" % int(ch["spirit_cost"]))
        cost_s = ("（%s）" % "、".join(costs)) if costs else ""
        suffix = "" if avail else (" [暂不可选：%s]" % reason)
        print("   %d) %s%s%s" % (i, ch.get("label") or ("选项%d" % i), cost_s, suffix))
    print("   0) 装作没看见走开（回车跳过）")
    raw = ui.ask_raw(" 你的选择 [1-%d / 回车跳过]: " % len(choices)).strip()
    if not raw or raw.lower() in ("0", "q", "quit", "跳过", "返回"):
        print("  你略作停留，随即转身继续赶路。")
        return False
    if not raw.isdigit() or not (1 <= int(raw) <= len(choices)):
        print("  你一时没拿定主意，便顺路走开了。")
        return False
    ok, outcome, notes = encounters_mod.resolve_choice(world, enc, int(raw) - 1)
    print("  " + outcome)
    if ok and notes:
        print("  （%s）" % "，".join(notes))
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]),
                "【奇遇】%s" % outcome)
    return ok


def quest_encounter_menu(tpl, world, ui, cfg=None, interactive=True):
    """统一支线处置选择：把文字对决 / 弹幕窗 / 非战斗和解收敛到一步选择。返回是否产生变更。"""
    r = sidequest.resolve(tpl, world)
    if not r:
        print("  没有找到对应的支线。")
        return False
    if r.get("blocked_reason"):
        print("  " + r["blocked_reason"])
        return False
    if r.get("completed"):
        print("  大支线「%s」已经完结了。" % (r.get("title") or ""))
        return False
    if not sidequest.is_active(world, tpl):
        print("  「%s」眼下尚未发生，不能凭空开启；多在幻想乡走动、留意风闻与区域态势，时机到了自会触发。" % (r.get("title") or ""))
        return False
    if r.get("place") and r["place"] != world.here_place():
        print("  「%s」在 %s 触发，你现在在 %s；先去 %s 再处理吧。" % (
            r.get("title"), r["place"], world.here_place(), r["place"]))
        return False

    head = r.get("title") or "支线"
    if r.get("scale") == "major" and r.get("stage_title"):
        head = "%s · %s" % (head, r["stage_title"])
    print("\n  【%s】" % head)
    print("  " + sidequest.summary(r, world))
    if r.get("reason"):
        print("  " + r["reason"])
    if not interactive:
        battle_run(tpl, world, ui, cfg=cfg, use_stg=False, interactive=False)
        return True

    nc_opts = sidequest.non_combat_options(world, tpl) or []
    choices = [
        ("duel", "符卡对决（文字回合）", True, ""),
        ("stg", "弹幕窗对决（实时躲弹幕）", True, ""),
    ]
    for opt in nc_opts:
        choices.append((
            "peace:" + opt["method"],
            "和平化解：%s" % opt["label"],
            bool(opt.get("available")),
            opt.get("reason") or "",
        ))
    print("")
    for i, (_, lbl, avail, reason) in enumerate(choices, 1):
        suffix = "" if avail else ("（未满足：%s）" % reason if reason else "（暂不可用）")
        print("   %d) %s%s" % (i, lbl, suffix))
    print("   0) 暂不处理（回车返回）")
    raw = ui.ask_raw(" 处置方式 [1-%d / 回车返回]: " % len(choices)).strip()
    if not raw or raw.lower() in ("0", "q", "quit", "返回"):
        return False
    if not raw.isdigit() or not (1 <= int(raw) <= len(choices)):
        print("  已取消。")
        return False
    act_code = choices[int(raw) - 1][0]
    if act_code == "duel":
        battle_run(tpl, world, ui, cfg=cfg, use_stg=False, interactive=True)
        return True
    if act_code == "stg":
        battle_run(tpl, world, ui, cfg=cfg, use_stg=True, interactive=True)
        return True
    if act_code.startswith("peace:"):
        method = act_code.split(":", 1)[1]
        ok_p, p_lines = sidequest.resolve_peacefully(world, tpl, method=method)
        for ln in p_lines:
            print("  " + ln)
            if ok_p:
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), ln)
        if ok_p:
            quest_branch_menu(tpl, world, ui, interactive=True)
        return bool(ok_p)
    return False


def quest_branch_menu(tpl, world, ui, interactive=True):
    """大支线关键岔路口菜单：让玩家在 2~3 个立场选项中决定后续路线与结局走向。"""
    bp = sidequest.branch_point(world, tpl)
    if not bp:
        return False
    opts = bp["options"]
    print("\n  ══【剧情分歧 · %s】══" % bp["quest_title"])
    print("  当前倾向：%s（和解 %d 次 · 交手 %d 次）" % (
        bp["playstyle_label"], bp["peace_count"], bp["fight_count"]))
    print("  " + bp["prompt"])
    if not interactive:
        avail_idx = next((i for i, o in enumerate(opts) if o.get("available", True)), 0)
        ok, outcome, notes = sidequest.apply_branch_choice(world, tpl, avail_idx)
        if ok:
            print("  " + outcome)
            if notes:
                print("  （%s）" % "，".join(notes))
        return ok
    print("")
    for i, o in enumerate(opts, 1):
        avail = o.get("available", True)
        tag = "" if avail else (" [未解锁：%s]" % (o.get("reason") or "条件未足"))
        print("   %d) %s%s" % (i, o.get("label") or ("选项%d" % i), tag))
        if o.get("desc"):
            print("      %s" % o["desc"])
    while True:
        raw = ui.ask_raw(" 你的抉择 [1-%d]: " % len(opts)).strip()
        if not raw:
            avail_idx = next((i for i, o in enumerate(opts) if o.get("available", True)), 0)
            ok, outcome, notes = sidequest.apply_branch_choice(world, tpl, avail_idx)
            break
        if raw.isdigit() and 1 <= int(raw) <= len(opts):
            ok, outcome, notes = sidequest.apply_branch_choice(world, tpl, int(raw) - 1)
            if ok:
                break
            print("  " + outcome)
        else:
            print("  请输入 1-%d 之间的编号。" % len(opts))
    print("  " + outcome)
    if notes:
        print("  （%s）" % "，".join(notes))
    ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), "【剧情抉择】%s" % outcome)
    return True


def _pause_if_interactive(ui, args):
    """仅在旧版 --box 清屏大框模式下停顿，避免查看类指令被清屏刷没。"""
    if not getattr(args, "box", False):
        return
    if getattr(args, "script", "") or getattr(args, "plain", False):
        return
    if sys.stdin.isatty():
        ui.ask_raw("  [按回车返回画面] ")


def show_quests(world, ui):
    """列出已触发/进行中与已完结的支线（未发生的支线不会提前剧透或手动开启）。"""
    items = sidequest.list_all(world, active_only=True)
    here = world.here_place()
    active_items = [r for r in items if r.get("active") and not r.get("completed")]
    dormant_items = [r for r in items if r.get("dormant") and not r.get("completed")]
    done_items = [r for r in items if r.get("completed")]

    def _fmt_row(r):
        loc = "★此地" if r.get("place") == here and not r.get("completed") else ("@" + (r.get("place") or "?"))
        role = sidequest.ROLE_LABELS.get(r.get("role") or "third")
        rtag = (" [%s]" % role) if role else ""
        if r.get("scale") == "major":
            if r.get("completed"):
                end_s = (" · 结局「%s」" % r["ending_title"]) if r.get("ending_title") else ""
                prog = "已完结%s" % end_s
            else:
                rt_s = (" · %s" % r["route_label"]) if r.get("route_label") else ""
                prog = "第%d/%d幕·%s%s" % (
                    r["stage_no"], r["stage_total"], r.get("stage_title") or "", rt_s)
            row = "  · %s（%s）%s  %s  对手：%s" % (
                r.get("title"), prog, rtag, loc, r.get("enemy"))
        else:
            row = "  · %s%s  %s  对手：%s  %s" % (
                r.get("title"), rtag, loc, r.get("enemy"),
                sidequest.summary(r, world).split("] ", 1)[-1])
        if r.get("active") and not r.get("completed") and r.get("cause"):
            row += "\n     起因：%s" % r["cause"]
        return row

    print("\n  === 进行中的支线 ===")
    if active_items:
        for r in active_items:
            print(_fmt_row(r))
    else:
        print("  眼下暂无已触发的支线风波；多在幻想乡走动、留意风闻与区域态势，机缘到时自会有事找上门。")
    if dormant_items:
        print("\n  === 暂告一段落（静待后续风声）===")
        for r in dormant_items:
            rt_s = (" · 路线：%s" % r["route_label"]) if r.get("route_label") else ""
            print("  · %s（已完成 %d/%d 幕%s · 静待后续机缘）" % (
                r.get("title"), int(r.get("stage_idx", 0)), int(r.get("stage_total", 1)), rt_s))
    if done_items:
        print("\n  === 已完结的支线 ===")
        for r in done_items:
            print(_fmt_row(r))
    print("\n  提示：已触发的当地支线可用 /quest 或 /battle 处理，也可 /peace 和平化解；/battle 在场角色名 可随时邀约切磋。\n")


def _run_text_duel(spec, world, ui, cfg=None, interactive=True):
    """在文字界面无缝展开东方「符卡规则」回合博弈（零弹窗、支持多符卡与自由奇招）。"""
    d = duel_mod.SpellDuel(spec, world=world, seed=int(spec.get("seed", 17)))
    ai_judge = (lambda st, txt: gm.judge_duel_move(cfg, st, txt)) if cfg else None

    while d.state == "running":
        st = d.status_summary()
        tel = st["telegraph"]
        print("")
        print("  " + "─" * 56)
        sp_tag = "  ★『%s』" % st["enemy_spell"] if st["spell_active"] else ""
        print("  【第 %d/%d 合】%s 气血 %d/%d%s" % (
            st["round"], st["max_rounds"], st["enemy"], st["e_hp"], st["e_hp_max"], sp_tag))
        print("  %s 气血 %d/%d　灵力 %d　势头 %s" % (
            st["player"], st["p_hp"], st["p_hp_max"], st["p_spirit"],
            "★" * st["momentum"] + "☆" * (3 - st["momentum"])))
        if st.get("player_passive"):
            print("  ✦ 能力被动：%s" % st["player_passive"])
        print("  ▸ %s" % tel["scene"])
        print("    征兆：【%s】%s" % (tel["intent_label"], tel["hint"]))
        print("  " + "·" * 56)
        opts = st["options"]
        basic_opts = [o for o in opts if not str(o.get("action", "")).startswith("spell:")]
        spell_opts = [o for o in opts if str(o.get("action", "")).startswith("spell:")]
        if basic_opts:
            print("    【基础】")
            for opt in basic_opts:
                print("      %s) %s" % (opt["key"], opt["label"]))
        if spell_opts:
            print("    【符卡】")
            for opt in spell_opts:
                print("      %s) %s" % (opt["key"], opt["label"]))
        max_k = opts[-1]["key"] if opts else "4"
        print("    （或直接输入一句话施展自由奇招；输入 0 / 退出 可收手）")

        if not interactive:
            # 非交互/headless 自动按克制表演示拆招，确保脚本与冒烟顺滑完赛
            counter = duel_mod.INTENTS[tel["intent"]]["counter"]
            act = counter if (counter != "spell" or d.p_spirit >= duel_mod.SPELL_COST) else "graze"
            free = ""
        else:
            raw = ui.ask_raw("  出招 [1-%s 或自由输入]: " % max_k).strip()
            if not raw:
                continue
            act, free = d.parse_input(raw)
            if not act:
                continue

        out = d.step(act, free_text=free, ai_judge=ai_judge)
        for ln in out["lines"]:
            print("  " + ln)
    print("  " + "─" * 56)
    return d.result()


def battle_run(tpl, world, ui, cfg=None, use_stg=False, interactive=True):
    """开一场东方符卡对决（默认文字回合博弈；--stg 可切实时弹幕窗），结算写回世界。"""
    r = sidequest.resolve(tpl, world)
    if r.get("blocked_reason"):
        print("  " + r["blocked_reason"])
        return None
    if r.get("completed"):
        print("  大支线「%s」已经完结了。" % (r.get("title") or ""))
        return None
    spec = sidequest.build_spec(r, world)
    head = r.get("title") or "符卡对决"
    if r.get("scale") == "major" and r.get("stage_title"):
        head = "%s · %s" % (head, r["stage_title"])
    print("\n  【%s】" % head)
    print("  " + sidequest.summary(r, world))
    if r.get("reason"):
        print("  " + r["reason"])
    if r.get("intro"):
        print("  " + r["intro"])
    clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
    ui.push(clock, "【%s·%s】%s" % (
        sidequest.SCALE_LABELS.get(r.get("scale"), "支线"), spec.get("nature_label"), head))
    if use_stg:
        print("  弹幕窗开了：方向键/WASD 或鼠标左键拖拽移动，Shift/右键低速，X 符卡，Esc 暂停。")
        result = battle_launch.run_battle(spec)
    else:
        headless = os.environ.get("DSH_BATTLE_HEADLESS") == "1"
        result = _run_text_duel(spec, world, ui, cfg=cfg,
                                interactive=(interactive and not headless and sys.stdin.isatty()))
    for line in sidequest.settle(world, r, result):
        print("  " + line)
        ui.push("", line)
    if (result or {}).get("outcome") == "won":
        quest_branch_menu(tpl, world, ui, interactive=interactive)
    if (result or {}).get("outcome") in ("won", "lost", "timeout"):
        world.advance(12)
        _flush_narration(world, ui)
    return result


def _flush_narration(world, ui):
    """把斜杠指令推进时间期间积累的 world.narration（风波/约定/跨日账本）及时展示给玩家。"""
    notes = list(getattr(world, "narration", None) or [])
    if not notes:
        return
    clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
    for ln in notes:
        if str(ln).strip():
            print("  · " + str(ln).strip())
            ui.push(clock, str(ln).strip())
    world.narration.clear()


def do_battle(rest, world, ui, cfg=None, interactive=True):
    raw = (rest or "").strip()
    if raw.lower() in ("list", "ls", "列表", "查看"):
        show_quests(world, ui)
        return False
    force_here = "--here" in raw
    use_stg = "--stg" in raw
    side_arg = None
    clean_toks = []
    toks_b = raw.split()
    i = 0
    while i < len(toks_b):
        tk = toks_b[i]
        if tk in ("--here", "--stg"):
            i += 1
            continue
        if tk == "--side" and i + 1 < len(toks_b):
            side_arg = toks_b[i + 1]
            i += 2
            continue
        clean_toks.append(tk)
        i += 1
    key = " ".join(clean_toks).strip()
    tpl = None
    if key:
        cand_tpl = sidequest.find(world, key)
        if cand_tpl is not None and sidequest.is_active(world, cand_tpl):
            tpl = cand_tpl
        else:
            # 优先匹配同房在场角色即兴切磋，避免被未触发支线拦截或剧透
            spar_tpl = sidequest.make_spar_template(world, key)
            if spar_tpl is not None:
                tpl = spar_tpl
            elif cand_tpl is not None:
                tpl = cand_tpl
    else:
        cand = sidequest.at_place(world)
        if cand:
            tpl = cand[0]
    if tpl is None:
        print("  这里没有进行中的支线（或该角色不在场）；用 /quest 查看进行中的支线，或 /battle 在场角色名 即兴切磋。")
        return False
    if not tpl.get("_impromptu") and not sidequest.is_active(world, tpl):
        r_pre = sidequest.resolve(tpl, world)
        print("  「%s」眼下尚未发生，不能凭空开打；等时机成熟或风闻传开后再介入吧。" % (r_pre.get("title") or key))
        return False
    if side_arg is not None and not tpl.get("_impromptu"):
        ok_sd, msg_sd = sidequest.choose_side(world, tpl, side_arg)
        print("  " + msg_sd)
        if not ok_sd:
            return False
    r = sidequest.resolve(tpl, world)
    if r.get("relation_hint"):
        print("  " + r["relation_hint"])
    if not force_here and r.get("place") and r["place"] != world.here_place():
        print("  「%s」在 %s 触发，你现在在 %s。" % (
            r.get("title"), r["place"], world.here_place()))
        print("  可以先去 %s 再打，或输入 /battle %s --here 强制演练。" % (
            r["place"], key or r.get("id")))
        return False
    battle_run(tpl, world, ui, cfg=cfg, use_stg=use_stg, interactive=interactive)
    return True


def main_menu(ui, idx, cfg=None, args=None):
    """标题画面：继续旅程 / 新的开始 / 读取存档（分页） / 模型设置 / 离开。
    返回 ("new", None)、("load", 路径) 或 None。
    """
    entries = list(idx.get("entries") or [])
    notice = ""
    while True:
        cfg_summary = describe_cfg(cfg, args) if (cfg is not None and args is not None) else ""
        cfg_files = [os.path.basename(p) for p in CFG_FILES] if CFG_FILES else []
        lines = ui.render_title(entries=entries, cfg_summary=cfg_summary,
                                cfg_files=cfg_files, notice=notice)
        notice = ""
        ui.draw(lines)
        default_opt = "1" if entries else "2"
        raw = ui.ask_raw(" 请选择 [1-5，回车默认 %s]: " % default_opt).strip()
        if not raw:
            raw = default_opt
        low = raw.lower()
        if low == "1":
            if not entries:
                notice = "还没有存档，请先选择「2. 新的开始」。"
                continue
            path = os.path.join(SAVE_DIR, entries[-1]["file"])
            if not os.path.exists(path):
                notice = "最新存档文件不存在，请从「3. 读取存档」中另选一档。"
                continue
            return ("load", path)
        if low in ("2", "new"):
            return ("new", None)
        if low in ("3", "load"):
            if not entries:
                notice = "还没有存档。"
                continue
            entry = ui.pick_save(entries)
            if not entry:
                continue
            path = os.path.join(SAVE_DIR, entry["file"])
            if not os.path.exists(path):
                notice = "该存档文件不存在（%s）。" % entry.get("file")
                continue
            return ("load", path)
        if low in ("4", "api", "settings", "set"):
            if args is not None:
                cfg = set_api(ui, None, args, None)
                if not getattr(args, "plain", False):
                    ui.ask_raw("  [按回车返回标题画面] ")
                notice = "模型配置已更新。"
            else:
                notice = "当前模式不支持在菜单中修改模型设置。"
            continue
        if low in ("5", "0", "q", "quit", "exit"):
            return None
        notice = "请输入 1 到 5 之间的数字（或 q 离开）。"


def handle_command(cmd, host, world, ui, args):
    """返回 (handled, new_host, new_world)"""
    global _CMD_MUTATED
    _CMD_MUTATED = False
    parts = cmd.split(None, 1)
    c = parts[0].lower()
    rest = parts[1].strip() if len(parts) > 1 else ""
    interactive = _is_interactive(args)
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
        entries = list(idx.get("entries") or [])
        if not entries:
            print("  还没有存档。")
            return True, host, world
        entry = None
        rest_low = rest.lower()
        if not rest or rest_low in ("all", "manual", "auto", "全部", "手动", "自动"):
            kf = {"manual": "manual", "手动": "manual",
                  "auto": "auto", "自动": "auto"}.get(rest_low, "all")
            entry = ui.pick_save(entries, kind_filter=kf)
            if not entry:
                print("  已取消读档。")
                return True, host, world
        else:
            items = entries[::-1]
            try:
                n = int(rest)
                if not (1 <= n <= len(items)):
                    raise IndexError
                entry = items[n - 1]
            except (ValueError, IndexError, TypeError):
                print("  没有这个序号（共 %d 份存档，可用 /load 翻页查看）。" % len(items))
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
        if not getattr(args, "box", False):
            ui.show_scene(world)
            ui.show_map(world)
        return True, host, world
    if c == "/as":
        name = world._actor_name(rest) if rest else ""
        if not name or not world.actor(name):
            print("  没有「%s」这个人。用 /status 或 --list 看有哪些人。" % rest)
            return True, host, world
        world.set_player(name)
        a = world.actor(name)
        world.d["places"][a.get("place")]  # 校验地点存在
        _CMD_MUTATED = True
        ui.hist = []
        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), "（现在是 %s）" % name)
        print("  已切换扮演：%s（%s·%s）" % (name, a.get("place") or "", a.get("sub") or ""))
        if not getattr(args, "box", False):
            ui.show_scene(world)
            ui.show_map(world)
        return True, host, world
    if c in ("/info", "/资料", "/who"):
        ui.show_info(world, rest)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/rel", "/关系"):
        ui.show_relations(world)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/bag", "/道具", "/物品"):
        ui.show_bag(world)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/quest", "/quests", "/支线"):
        if rest:
            tpl = sidequest.find(world, rest)
            if not tpl:
                print("  没有找到「%s」对应的支线；输入 /quest 查看全部支线。" % rest)
            else:
                if quest_encounter_menu(tpl, world, ui, cfg=host.cfg, interactive=interactive):
                    _CMD_MUTATED = True
        else:
            show_quests(world, ui)
            if interactive:
                local_qs = sidequest.at_place(world)
                if local_qs:
                    print("  此地可立即处理：")
                    for i, t in enumerate(local_qs, 1):
                        r0 = sidequest.resolve(t, world)
                        print("   %d) %s（对手：%s）" % (i, r0.get("title"), r0.get("enemy")))
                    qraw = ui.ask_raw(" 处理支线 [1-%d / 回车返回]: " % len(local_qs)).strip()
                    if qraw.isdigit() and 1 <= int(qraw) <= len(local_qs):
                        if quest_encounter_menu(local_qs[int(qraw) - 1], world, ui, cfg=host.cfg, interactive=True):
                            _CMD_MUTATED = True
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/cal", "/calendar", "/历法", "/日程", "/日历"):
        cal = world.calendar()
        season_keys = ["spring", "summer", "autumn", "winter"]
        season_alias = {"春": "spring", "夏": "summer", "秋": "autumn", "冬": "winter",
                        "spring": "spring", "summer": "summer", "autumn": "autumn", "winter": "winter"}
        view_sk = cal["season_key"]
        target = world.player
        if rest:
            if rest.strip().lower() in season_alias:
                view_sk = season_alias[rest.strip().lower()]
            else:
                target = world._actor_name(rest)
                if not target or not world.actor(target):
                    print("  没有「%s」这个人（也可输入 /cal 春|夏|秋|冬 查看指定季节月历）。" % rest)
                    _pause_if_interactive(ui, args)
                    return True, host, world

        def _print_cal(sk_now):
            grid_lines, cal_data = routines_mod.render_month_calendar(world, actor_name=target, season_key=sk_now)
            print()
            for ln in grid_lines:
                print("  " + ln)
            print("\n  --- %s 的行动惯例时间表 ---" % target)
            sched = routines_mod.describe_actor_schedule(world, target)
            for ln in sched or ["  暂无特殊周期惯例，按日常作息自由活动。"]:
                print("  " + ln)
            print()
            return cal_data

        cal_data = _print_cal(view_sk)
        if interactive and not rest:
            while True:
                craw = ui.ask_raw(" 日历 [1-28 查当日安排 / n 下一季 / p 上一季 / 回车返回]: ").strip().lower()
                if not craw or craw in ("0", "q", "quit", "返回"):
                    break
                if craw in ("n", "next", "下", "下一季"):
                    view_sk = season_keys[(season_keys.index(view_sk) + 1) % 4]
                    cal_data = _print_cal(view_sk)
                elif craw in ("p", "prev", "上", "上一季"):
                    view_sk = season_keys[(season_keys.index(view_sk) - 1) % 4]
                    cal_data = _print_cal(view_sk)
                elif craw in season_alias:
                    view_sk = season_alias[craw]
                    cal_data = _print_cal(view_sk)
                elif craw.isdigit() and 1 <= int(craw) <= 28:
                    d_info = cal_data["days"][int(craw) - 1]
                    print("\n  【第%d年 %s%d日 %s】天象：%s · %s" % (
                        cal_data["year"], cal_data["season"], d_info["dom"],
                        d_info["weekday_cn"], d_info["weather"], d_info["moon"]))
                    if d_info["events"]:
                        for ev in d_info["events"]:
                            print("    · " + ev)
                    else:
                        print("    · 暂无固定节庆或周期约定，可自由安排行程。")
                    print()
                else:
                    print("  请输入 1-28 查某日详情，n/p 切换季节，或回车返回。")
        else:
            _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/side", "/站队"):
        sp = rest.split() if rest else []
        if len(sp) < 2:
            print("  用法：/side <支线ID或标题> <giver|enemy>")
        else:
            tpl = sidequest.find(world, sp[0])
            ok_sd, msg_sd = sidequest.choose_side(world, tpl, sp[1])
            print("  " + msg_sd)
            if ok_sd:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_sd)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/battle", "/duel", "/fight"):
        fought = do_battle(rest, world, ui, cfg=host.cfg, interactive=(not getattr(args, "script", "")))
        if fought:
            _CMD_MUTATED = True
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/hint", "/提示", "/advice"):
        advice, src, err = gm.hint(world, host.cfg, rest, fake=getattr(args, "fake", False))
        clock = "%02d:%02d" % (world.fmt()[1], world.fmt()[2])
        ui.push(clock, "【提示】%s" % (rest or "现在能做什么"))
        print("\n  【提示】%s　（%s）" % ("—— " + rest if rest else "现在能做什么", src))
        for i, a in enumerate(advice, 1):
            print("   %d. %s" % (i, a))
            ui.push("", "  %d. %s" % (i, a))
        if err:
            print("   （模型没接上，用的是本地规则建议：%s）" % err[:80])
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/map", "/地图"):
        ui.show_map(world)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/log", "/回顾", "/历史"):
        ui.show_history()
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/look", "/status"):
        if c == "/look":
            if getattr(args, "box", False):
                for ln in world.describe_state().split("\n"):
                    print("  " + ln)
            else:
                ui.show_scene(world)
                ui.show_map(world)
        else:
            me = world.actor(world.player) or {}
            cal = world.calendar()
            wth = world.weather() if hasattr(world, "weather") else {}
            env_s = ("　%s·%s" % (wth.get("label") or "", cal.get("moon") or "")) if (wth.get("label") or cal.get("moon")) else ""
            print("  %s　体力%d 灵力%d 心情%+d 醉意%d 饱食%d 文%d" % (
                world.player, me.get("body", 0), me.get("spirit", 60), me.get("mood", 0),
                me.get("drunk", 0), me.get("satiety", 0), me.get("coins", 0)))
            print("  %s·%s　%s%s" % (world.here_place(), world.here_sub(), world.clock_text(), env_s))
            ident = me.get("identity") or ""
            ab = me.get("ability") or ""
            if ident or ab:
                print("  身份：%s%s" % (ident, "　能力：" + ab if ab else ""))
            sp = me.get("spells") or []
            if sp:
                print("  符卡：%s" % "、".join(sp[:4]))
            trs = traits_mod.trait_labels(world)
            if trs:
                print("  名号：%s" % "、".join(trs))
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/market", "/行情"):
        print()
        for ln in economy_mod.market_bulletin(world):
            print("  " + ln)
        print()
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/farm", "/田园", "/种田"):
        if not rest:
            print()
            for ln in homestead_mod.detail_lines(world):
                print("  " + ln)
            print()
        else:
            toks = rest.split()
            sub_f = toks[0].lower()
            arg_f = rest[len(toks[0]):].strip()
            ok_f, msg_f = False, ""
            if sub_f in ("plant", "种", "播种"):
                ok_f, msg_f = homestead_mod.plant_crop(world, arg_f)
            elif sub_f in ("water", "浇水"):
                ok_f, msg_f = homestead_mod.water_plots(world)
            elif sub_f in ("orchard", "果园", "果树"):
                ok_f, msg_f = homestead_mod.plant_tree(world, arg_f)
            elif sub_f in ("pond", "鱼塘", "放养"):
                ok_f, msg_f = homestead_mod.stock_pond(world, arg_f)
            elif sub_f in ("feed", "投喂"):
                ok_f, msg_f = homestead_mod.feed_ponds(world)
            elif sub_f in ("mine", "采矿", "挖矿"):
                ok_f, msg_f = homestead_mod.mine_ores(world)
            elif sub_f in ("harvest", "收获", "采摘"):
                ok_f, msg_f = homestead_mod.harvest_all(world)
            elif sub_f in ("build", "扩建", "修建"):
                ok_f, msg_f = homestead_mod.build_facility(world, arg_f)
            else:
                msg_f = "未知 /farm 子指令，可用：plant / water / orchard / pond / feed / mine / harvest / build"
            print("  " + msg_f)
            if ok_f:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_f)
                _flush_narration(world, ui)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/shop", "/商铺", "/商店"):
        if not rest:
            if interactive:
                if shop_menu(world, ui):
                    _CMD_MUTATED = True
            else:
                print()
                for ln in economy_mod.market_bulletin(world):
                    print("  " + ln)
                items = economy_mod.shop_items(world)
                print("  %s 招牌商铺（派系声望 %+d）：" % (
                    effects_mod.region_of_place(world.here_place()), world.faction_standing()))
                for it in items:
                    note = ("｜%s" % it["demand_note"]) if it.get("demand_note") else ""
                    print("    · %s（%s｜余%d%s）" % (
                        it["label"], economy_mod.format_coins(it["final_price"]), int(it.get("stock_left", 0)), note))
                print("  用法：/shop 商品名 购买（加 --pack 收入背包）。\n")
        else:
            consume_now = None
            item_q = rest
            if "--pack" in rest:
                consume_now = False
                item_q = rest.replace("--pack", "").strip()
            ok_b, msg_b, _ = economy_mod.buy_item(world, item_q, consume_now=consume_now)
            print("  " + msg_b)
            if ok_b:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_b)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/sell", "/出售"):
        ok_s, msg_s, _ = economy_mod.sell_item(world, rest)
        print("  " + msg_s)
        if ok_s:
            _CMD_MUTATED = True
            ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_s)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/job", "/零工"):
        if rest in ("list", "列表"):
            jobs = economy_mod.list_odd_jobs(world)
            print("\n  %s 可接零工：" % effects_mod.region_of_place(world.here_place()))
            for j in jobs:
                print("    · %s（%d分钟｜报酬 %s）" % (j["label"], j["minutes"], economy_mod.format_coins(j["pay"])))
            print("  用法：/job 直接接取第一份，或 /job 零工名 指定接取。\n")
        else:
            ok_j, msg_j, _ = economy_mod.do_odd_job(world, rest)
            print("  " + msg_j)
            if ok_j:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_j)
                _flush_narration(world, ui)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/biz", "/产业"):
        if not rest:
            if interactive:
                if biz_menu(world, ui):
                    _CMD_MUTATED = True
            else:
                vs = ventures_mod.detail_lines(world)
                nat = ventures_mod.native_venture_spec(world, world.player)
                owned_names = {v.get("name") for v in ventures_mod.list_ventures(world)}
                print()
                for ln in vs:
                    print("  " + ln)
                if nat["name"] not in owned_names:
                    print("  原著本行可一键启用（/biz native）：%s（@%s，启动 %s）" % (
                        nat["name"], nat["place"], economy_mod.format_coins(nat["startup"])))
                print("  自由创业示例：/biz open 幻想乡速递 service 用扫帚跨区送急件")
                print("  子指令：native / open / tend(亲自照看) / toggle / upgrade / hire / fire / event / home\n")
        else:
            toks = rest.split()
            sub_c = toks[0].lower()
            arg = rest[len(toks[0]):].strip()
            ok_v, msg_v = False, ""
            if sub_c == "native":
                gid, _, role = groups_mod.group_of_actor(world, world.player)
                ok_v, msg_v, _ = ventures_mod.open_native_venture(world, group_id=(gid if role == "leader" else None))
            elif sub_c == "open":
                p3 = arg.split(None, 2)
                if len(p3) < 2:
                    msg_v = "用法：/biz open <店名> <stall|service|media|trade|workshop|club> [一句话特色]"
                else:
                    ok_v, msg_v, _ = ventures_mod.open_custom_venture(world, p3[0], p3[1], pitch=(p3[2] if len(p3) > 2 else ""))
            elif sub_c in ("tend", "照看", "看店"):
                ok_v, msg_v = ventures_mod.tend_venture(world, arg)
            elif sub_c == "toggle":
                ok_v, msg_v = ventures_mod.toggle_venture(world, arg)
            elif sub_c == "upgrade":
                ok_v, msg_v = ventures_mod.upgrade_venture(world, arg)
            elif sub_c == "hire":
                hp = arg.split()
                if not hp:
                    msg_v = "用法：/biz hire [店名] <角色名> [日薪]"
                else:
                    vq, target_h, wage = "", hp[0], None
                    if len(hp) >= 2 and ventures_mod.find_venture(world, hp[0]) and not hp[1].isdigit():
                        vq, target_h = hp[0], hp[1]
                        if len(hp) >= 3 and hp[2].isdigit():
                            wage = int(hp[2])
                    elif len(hp) >= 2 and hp[1].isdigit():
                        wage = int(hp[1])
                    ok_v, msg_v = ventures_mod.hire_staff(world, target_h, query=vq, wage=wage)
            elif sub_c == "fire":
                fp = arg.split()
                if not fp:
                    msg_v = "用法：/biz fire [店名] <角色名>"
                elif len(fp) >= 2 and ventures_mod.find_venture(world, fp[0]):
                    ok_v, msg_v = ventures_mod.fire_staff(world, fp[1], query=fp[0])
                else:
                    ok_v, msg_v = ventures_mod.fire_staff(world, arg)
            elif sub_c == "event":
                ep = arg.split()
                vq, b_val = "", None
                if len(ep) >= 1 and ep[0].isdigit():
                    b_val = int(ep[0])
                elif len(ep) >= 1:
                    vq = ep[0]
                    if len(ep) >= 2 and ep[1].isdigit():
                        b_val = int(ep[1])
                ok_v, msg_v = ventures_mod.host_promo_event(world, query=vq, budget=b_val)
            elif sub_c == "home":
                ok_v, msg_v = ventures_mod.buy_home_upgrade(world, arg)
            elif sub_c in ("stock", "备料", "入库"):
                sp = arg.split()
                if len(sp) >= 2 and ventures_mod.find_venture(world, sp[0]):
                    ok_v, msg_v = ventures_mod.stock_venture(world, sp[1], query=sp[0])
                else:
                    ok_v, msg_v = ventures_mod.stock_venture(world, arg)
            elif sub_c in ("menu", "招牌", "菜单"):
                sp = arg.split()
                if len(sp) >= 2 and ventures_mod.find_venture(world, sp[0]):
                    ok_v, msg_v = ventures_mod.set_venture_menu(world, sp[1], query=sp[0])
                else:
                    ok_v, msg_v = ventures_mod.set_venture_menu(world, arg)
            elif sub_c in ("strategy", "策略"):
                sp = arg.split()
                if len(sp) >= 2 and ventures_mod.find_venture(world, sp[0]):
                    ok_v, msg_v = ventures_mod.set_venture_strategy(world, sp[1], query=sp[0])
                else:
                    ok_v, msg_v = ventures_mod.set_venture_strategy(world, arg)
            elif sub_c in ("craft", "制作", "制货"):
                to_p = "--stock" in arg
                q_c = arg.replace("--stock", "").replace("--bag", "").strip()
                ok_v, msg_v = ventures_mod.craft_venture_goods(world, query=q_c, to_pantry=to_p)
            elif sub_c in ("order", "指派", "指令"):
                op = arg.split()
                if not op:
                    msg_v = "用法：/biz order <帮手或手下名> <craft|farm|gather|tend> [店名]"
                else:
                    ok_v, msg_v = ventures_mod.order_subordinate(
                        world, op[0], task=(op[1] if len(op) >= 2 else "craft"), query=(op[2] if len(op) >= 3 else ""))
            else:
                msg_v = "未知 /biz 子指令，可用：native / open / tend / craft / order / stock / menu / strategy / toggle / upgrade / hire / fire / event / home"
            print("  " + msg_v)
            if ok_v:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_v)
                _flush_narration(world, ui)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/group", "/团体"):
        if not rest:
            if interactive:
                if group_menu(world, ui):
                    _CMD_MUTATED = True
            else:
                gl = groups_mod.detail_lines(world)
                print()
                for ln in gl:
                    print("  " + ln)
                print()
        else:
            toks = rest.split()
            sub_g = toks[0].lower()
            ok_g, msg_g = False, ""
            if sub_g == "wage" and len(toks) >= 3 and toks[2].isdigit():
                ok_g, msg_g = groups_mod.set_member_wage(world, toks[1], int(toks[2]))
            elif sub_g == "split" and len(toks) >= 2 and toks[1].isdigit():
                ok_g, msg_g = groups_mod.set_split_ratio(world, int(toks[1]))
            elif sub_g == "bonus" and len(toks) >= 3 and toks[2].isdigit():
                ok_g, msg_g = groups_mod.grant_bonus(world, toks[1], int(toks[2]))
            elif sub_g == "fund" and len(toks) >= 2 and toks[1].isdigit():
                ok_g, msg_g = groups_mod.fund_treasury(world, int(toks[1]))
            elif sub_g in ("draw", "支取") and len(toks) >= 2 and toks[1].isdigit():
                ok_g, msg_g = groups_mod.draw_treasury(world, int(toks[1]))
            elif sub_g in ("order", "指派", "指令") and len(toks) >= 2:
                ok_g, msg_g = ventures_mod.order_subordinate(
                    world, toks[1], task=(toks[2] if len(toks) >= 3 else "craft"), query=(toks[3] if len(toks) >= 4 else ""))
            elif sub_g == "raise":
                inc = int(toks[1]) if (len(toks) >= 2 and toks[1].isdigit()) else 150
                ok_g, msg_g = groups_mod.request_raise(world, delta=inc)
            else:
                msg_g = "用法：/group [wage <成员> <日薪> | split <分成%> | bonus <成员> <赏金> | fund <金额> | draw <金额> | order <成员> <craft|farm|gather|tend> | raise [增量]]"
            print("  " + msg_g)
            if ok_g:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_g)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/encounter", "/enc", "/奇遇"):
        recent_enc = [f.get("text") for f in (world.d.get("facts") or []) if f.get("kind") == "encounter"][-8:]
        print("\n  ── 幻想乡奇遇见闻录 ──")
        if recent_enc:
            for ln in reversed(recent_enc):
                print("  · " + ln)
        else:
            print("  眼下还未撞见什么稀奇事；多在不同时段去各处走动、留意天气与月相，机缘自会找上门。")
        active_sits = situations_mod.summary_lines(world)
        if active_sits:
            print("\n  ── 乡间风声 ──")
            for ln in active_sits[:4]:
                print("  · " + ln)
        c_l1 = events_mod.event_counts()
        total_pool = sum(c_l1.values()) + len(situations_mod.SITUATION_TEMPLATES) + len(encounters_mod.ENCOUNTER_BANK) + len(sidequest.load())
        print("\n  （幻想乡四时流转，眼下共收有 %d 段可能邂逅的风物、风波与奇遇。）\n" % total_pool)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/situation", "/sit", "/态势"):
        if not rest:
            if interactive:
                if situation_menu(world, ui):
                    _CMD_MUTATED = True
            else:
                sits = situations_mod.detail_lines(world)
                print()
                for ln in sits:
                    print("  " + ln)
                print()
        else:
            force_here = "--here" in rest
            clean_r = rest.replace("--here", "").strip()
            sp = clean_r.split(None, 1)
            q_sit = sp[0]
            method = sp[1].strip() if len(sp) > 1 else "help"
            ok_s, msg_s = situations_mod.resolve_situation(world, q_sit, method=method, require_here=(not force_here))
            print("  " + msg_s)
            if ok_s:
                _CMD_MUTATED = True
                ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), msg_s)
        _pause_if_interactive(ui, args)
        return True, host, world
    if c in ("/peace", "/和解"):
        force_here = "--here" in rest
        clean_r = rest.replace("--here", "").strip()
        sp = clean_r.split(None, 1) if clean_r else []
        q_q = sp[0] if sp else ""
        method = sp[1].strip() if len(sp) > 1 else "persuade"
        tpl = sidequest.find(world, q_q) if q_q else (sidequest.at_place(world) or [None])[0]
        if not tpl:
            print("  当前地点没有进行中的支线；用 /quest 查看进行中的支线。")
        elif not sidequest.is_active(world, tpl):
            print("  「%s」眼下尚未发生，无需处理。" % (tpl.get("title") or q_q))
        else:
            r_p = sidequest.resolve(tpl, world)
            if not force_here and r_p.get("place") and r_p["place"] != world.here_place():
                print("  「%s」在 %s 触发，你现在在 %s；需先前往当地再出面和解（或加 --here 强制）。" % (
                    r_p.get("title"), r_p["place"], world.here_place()))
            else:
                ok_p, p_lines = sidequest.resolve_peacefully(world, tpl, method=method)
                for ln in p_lines:
                    print("  " + ln)
                    if ok_p:
                        ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]), ln)
                if ok_p:
                    _CMD_MUTATED = True
                    quest_branch_menu(tpl, world, ui, interactive=interactive)
        _pause_if_interactive(ui, args)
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
    from_menu = False
    if (not args.script and not args.as_name and not args.load
            and sys.stdin.isatty()):
        from_menu = True
        choice = main_menu(ui, idx, cfg=cfg, args=args)
        cfg = new_cfg(args)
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
    elif from_menu:
        print("\n  你现在是 %s。直接打字说话或做事，/help 看全部指令。" % world.player)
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
            if act is True and _CMD_MUTATED:
                save_auto(world, _safe(line)[:40], ui)
            elif act is False:
                print("  未知指令「%s」，输入 /help 查看可用指令。" % line.split()[0])
            return True
        if line.isdigit() and ui.choices:
            k = int(line)
            if not (1 <= k <= len(ui.choices)):
                return True
            line = ui.choices[k - 1][1]
            print("  " + line)
            if line.startswith("/"):
                act, host, world = handle_command(line, host, world, ui, args)
                if act is True and _CMD_MUTATED:
                    save_auto(world, _safe(line)[:40], ui)
                return True
        t0 = time.time()
        turn = do_turn(line, host, world, ui, args)
        elapsed = time.time() - t0
        save_auto(world, _safe(line)[:40], ui)
        if (turn.get("source") == "rules(API不可用)"
                and not getattr(host.cfg, "fallback_notified", False)):
            host.cfg.fallback_notified = True
            print("  [提示] 未配置大模型且未检测到本地 Ollama，已自动切为纯规则模式（后续 0 延迟）；输 /api 可随时接入大模型。")
        if getattr(args, "box", False):
            ui.push("%02d:%02d" % (world.fmt()[1], world.fmt()[2]),
                    "（%s　%.1fs）" % (turn["footer"].strip(), elapsed))
        else:
            ui.show_turn(
                clock=turn["clock"],
                mins=turn["mins"],
                narration=turn["narration"],
                ambient=turn["ambient"],
                rumor=turn["rumor"],
                diffs=turn["diffs"],
                rejects=turn["rejects"],
                elapsed=elapsed,
            )
            if turn["moved_place"] or turn["moved_sub"]:
                ui.show_scene(world, same_place=(not turn["moved_place"]))
                ui.show_map(world)
        if not args.script and not getattr(args, "no_encounter", False):
            tpl = sidequest.encounter(world)
            if tpl:
                print("  ……半路上有人拦住了你。")
                battle_run(tpl, world, ui, cfg=host.cfg, interactive=(not args.script))
                save_auto(world, "支线", ui)
            else:
                enc = encounters_mod.trigger_encounter(world)
                if enc and choice_encounter_menu(enc, world, ui, interactive=(not args.script)):
                    save_auto(world, "奇遇", ui)
        return True

    use_box = bool(getattr(args, "box", False))
    if inputs is None:
        ui.make_choices(world)
        if use_box:
            ui.frame(world, host)
        else:
            ui.show_scene(world)
            ui.show_map(world)
            ui.show_prompt(world)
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
            if use_box:
                ui.frame(world, host)
            else:
                ui.show_prompt(world)
    else:
        if not use_box:
            ui.show_scene(world)
        for raw in inputs:
            line = raw.strip()
            if not line:
                continue
            turns += 1
            ui.make_choices(world)
            if use_box:
                ui.frame(world, host)
            else:
                ui.show_prompt(world)
            print("  > " + line)
            if not act_loop(line):
                break
            if use_box:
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
    p.add_argument("--box", action="store_true", help="使用旧版全屏大框界面")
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
