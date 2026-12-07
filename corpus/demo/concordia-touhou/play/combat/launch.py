# -*- coding: utf-8 -*-
"""combat/launch.py —— 把一场弹幕交给窗口（或 headless）跑完，返回结果。

源码模式：起 python run_play.py --battle-window spec out
打包模式：起自己的 exe（exe 的 main 会先拦截 --battle-window）
headless：设 DSH_BATTLE_HEADLESS=1（或 run_battle(..., headless=True)）时直接用
engine.run_headless，不碰 pygame。
"""

import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
RUN_PLAY = os.path.join(PLAY, "run_play.py")
TMP = os.path.join(PLAY, "tests", "_tmp", "battle")


def _cmd():
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, RUN_PLAY]


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def run_battle(spec, timeout=300, headless=False):
    """按 spec 跑一场弹幕，返回 result dict；出不了结果时 outcome=error。"""
    spec = dict(spec or {})
    spec.setdefault("seed", 17)
    if headless or os.environ.get("DSH_BATTLE_HEADLESS") == "1":
        from . import engine
        try:
            result = engine.run_headless(
                spec, seconds=float(spec.get("headless_seconds", 8)),
                seed=int(spec.get("seed", 17)))
        except Exception as exc:
            return {"outcome": "error", "error": "%s: %s" % (type(exc).__name__, exc)}
        if result.get("outcome") == "running":
            result["outcome"] = "timeout"
        return result

    os.makedirs(TMP, exist_ok=True)
    stamp = "%d_%d" % (int(time.time() * 1000), os.getpid())
    spec_path = os.path.join(TMP, "spec_%s.json" % stamp)
    out_path = os.path.join(TMP, "result_%s.json" % stamp)
    _write(spec_path, spec)
    cmd = _cmd() + ["--battle-window", spec_path, out_path]
    if os.environ.get("DSH_BATTLE_BOT") == "1":
        cmd.append("--bot")
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=max(10, int(timeout)), env=env,
                              creationflags=flags)
    except subprocess.TimeoutExpired:
        return {"outcome": "error", "error": "弹幕窗超时未结束"}
    except Exception as exc:
        return {"outcome": "error", "error": "%s: %s" % (type(exc).__name__, exc)}
    if os.path.isfile(out_path):
        try:
            with open(out_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as exc:
            return {"outcome": "error", "error": "结果读不出来：%s" % exc}
    tail = (proc.stderr or proc.stdout or "弹幕窗没有写出结果").strip().splitlines()
    return {"outcome": "error", "error": tail[-1][:300] if tail else "弹幕窗没有写出结果"}
