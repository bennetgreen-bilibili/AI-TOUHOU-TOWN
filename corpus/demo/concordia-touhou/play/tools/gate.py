# -*- coding: utf-8 -*-
"""play/tools/gate.py — 统一门禁

按顺序跑：单测 runner → 战斗链路 → 数据 validate → 7 天黄金基线 → 三档 UI 快照
→ 假模型冒烟 → 纯规则冒烟。任何一步失败都记进 gate-report.json 并返回非 0。

    python play/tools/gate.py
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
PY = sys.executable
TMP = os.path.join(PLAY, "tests", "_tmp", "gate")
SMOKE = os.path.join(PLAY, "tools", "smoke.txt")

BATTLE_CHECK = "\n".join([
    "import sys",
    "sys.path.insert(0, %r)" % PLAY,
    "import world, sidequest.model as sq",
    "from sidequest import nature as nm",
    "from combat import launch",
    "w = world.World()",
    "bad = sq.validate(w)",
    "assert not bad, bad",
    "codes = set(t.get('nature') for t in sq.load())",
    "assert codes <= set(nm.NATURES), codes",
    "t = sq.find(w, '夜巡')",
    "sp = sq.build_spec(t, w)",
    "assert sp['nature'] == 'spar' and sp['lives'] >= 2, sp",
    "r = launch.run_battle(sp, headless=True)",
    "assert r['outcome'] in ('won', 'lost', 'timeout'), r",
    "assert sq.settle(w, t, r)",
    "print('战斗链路 ok：%s / %s / %s' % (t['id'], t.get('nature'), r['outcome']))",
])


def run(cmd, cwd=PLAY, env=None):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=os.path.join(PLAY, "gate-report.json"))
    args = ap.parse_args(argv)
    os.makedirs(TMP, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PLAY_SAVE_DIR"] = os.path.join(TMP, "saves")
    env["DSH_BATTLE_HEADLESS"] = "1"
    steps = []

    def step(name, cmd, check=None):
        started = time.time()
        code, out = run(cmd, env=env)
        ok = code == 0 and (check(out) if check else True)
        steps.append({"name": name, "ok": ok, "exit": code,
                      "seconds": round(time.time() - started, 1),
                      "tail": out[-2000:]})
        print(("通过 " if ok else "失败 ") + name)
        if not ok:
            print(out[-3000:])
        return ok

    ok = step("单测", [PY, os.path.join(HERE, "runner.py"), "--quiet",
                       "--json", os.path.join(TMP, "tests.json")])
    ok = step("战斗链路", [PY, "-c", BATTLE_CHECK], lambda s: "战斗链路 ok" in s) and ok
    ok = step("数据检查", [PY, os.path.join(HERE, "validate.py")]) and ok
    ok = step("黄金基线", [PY, os.path.join(HERE, "golden.py")]) and ok
    ok = step("界面快照", [PY, os.path.join(HERE, "ui_snapshot.py")]) and ok
    smoke = [PY, os.path.join(PLAY, "run_play.py"), "--plain", "--as", "博丽灵梦",
             "--script", SMOKE, "--turns", "3"]
    ok = step("假模型冒烟", smoke + ["--fake"], lambda s: "第" in s) and ok
    ok = step("纯规则冒烟", smoke + ["--no-ai"], lambda s: "第" in s) and ok

    report = {"ok": ok, "steps": steps, "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    with open(args.report, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("\n门禁%s，报告：%s" % ("通过" if ok else "未通过", args.report))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
