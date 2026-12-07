# -*- coding: utf-8 -*-
"""弹幕窗的冒烟测试：无显示设备也能跑完一场并写出结果。"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
TMP = os.path.join(HERE, "_tmp", "window")


def test_window_bot_writes_result():
    os.makedirs(TMP, exist_ok=True)
    spec_path = os.path.join(TMP, "spec.json")
    out_path = os.path.join(TMP, "out.json")
    if os.path.exists(out_path):
        os.remove(out_path)
    spec = {"seed": 17, "title": "冒烟", "enemy": "雾雨魔理沙", "enemy_hp": 15,
            "bombs": 2, "phases": [{"kind": "ring", "duration": 4, "interval": 0.6,
                                    "n": 6, "speed": 90}]}
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, ensure_ascii=False)
    env = dict(os.environ)
    env["SDL_VIDEODRIVER"] = "dummy"
    env["SDL_AUDIODRIVER"] = "dummy"
    proc = subprocess.run(
        [sys.executable, "-m", "combat.window", spec_path, out_path,
         "--bot", "--seconds", "8"],
        cwd=PLAY, capture_output=True, text=True, timeout=120, env=env)
    assert proc.returncode == 0, proc.stderr[-500:]
    assert os.path.isfile(out_path), "窗口没有写出结果"
    with open(out_path, "r", encoding="utf-8") as f:
        result = json.load(f)
    assert result["outcome"] in ("won", "lost", "closed")
