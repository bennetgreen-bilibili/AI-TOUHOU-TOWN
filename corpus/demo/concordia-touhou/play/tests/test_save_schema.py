# -*- coding: utf-8 -*-
"""play/tests/test_save_schema.py — 存档 schema v1 与旧档迁移"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as W  # noqa: E402


def _tmp(name):
    d = os.path.join(HERE, "_tmp", "schema")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def test_new_save_roundtrip():
    w = W.World(seed=3)
    w.d["clock"]["minutes"] = 1234
    path = _tmp("new.json")
    w.save(path)
    raw = json.load(open(path, encoding="utf-8"))
    assert raw["schema_version"] == W.World.SAVE_SCHEMA and "world" in raw
    w2 = W.World.load(path)
    assert w2.minutes == 1234 and w2.player == w.player


def test_v0_save_still_loads():
    w = W.World(seed=4)
    w.d["clock"]["minutes"] = 77
    path = _tmp("old.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(w.d, f, ensure_ascii=False)
    w2 = W.World.load(path)
    assert w2.minutes == 77


def test_future_schema_rejected():
    path = _tmp("future.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"schema_version": 99, "world": {}}, f)
    try:
        W.World.load(path)
    except ValueError as exc:
        assert "99" in str(exc)
    else:
        raise AssertionError("未来版本存档应被拒绝")
