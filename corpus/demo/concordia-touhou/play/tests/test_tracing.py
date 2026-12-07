# -*- coding: utf-8 -*-
"""play/tests/test_tracing.py — 录制/回放（B2）"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import gm  # noqa: E402
import tracing  # noqa: E402


class _Cfg:
    def __init__(self):
        self.calls = {"big": 0, "local": 0}
        self.last_error = ""


def _write_trace(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def test_record_and_replay_roundtrip(tmp_path=None):
    tmp = tmp_path or os.path.join(HERE, "_tmp", "tracing")
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, "trace.jsonl")
    tracing.reset()
    tracing.configure(trace=path)
    tracing.record("big", [{"role": "user", "content": "a"}], "答复一", "")
    tracing.record("local", [], None, "boom")
    tracing.close()
    tracing.configure(replay=path)
    assert tracing.replay("big") == ("答复一", "")
    assert tracing.replay("local") == (None, "boom")
    text, err = tracing.replay("big")
    assert text is None and "用完" in err
    tracing.reset()


def test_gm_chat_uses_replay():
    tmp = os.path.join(HERE, "_tmp", "tracing")
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, "reply.jsonl")
    _write_trace(path, [{"which": "big", "messages": [], "text": '{"ok":1}', "err": ""}])
    tracing.reset()
    tracing.configure(replay=path)
    cfg = _Cfg()
    text, err = gm.chat(cfg, [{"role": "user", "content": "x"}], "big")
    assert text == '{"ok":1}' and err == ""
    assert cfg.calls["big"] == 1
    tracing.reset()


def test_replay_exhausted_sets_error():
    tmp = os.path.join(HERE, "_tmp", "tracing")
    os.makedirs(tmp, exist_ok=True)
    path = os.path.join(tmp, "empty.jsonl")
    _write_trace(path, [])
    tracing.reset()
    tracing.configure(replay=path)
    cfg = _Cfg()
    text, err = gm.chat(cfg, [], "big")
    assert text is None and "用完" in err
    assert cfg.last_error == err
    tracing.reset()
