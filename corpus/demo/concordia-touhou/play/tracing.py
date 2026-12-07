# -*- coding: utf-8 -*-
"""play/tracing.py — 模型调用录制 / 回放

用途：把一次真实对局的每次模型请求与响应写成 trace.jsonl；
之后用 --replay 在完全不联网、不调模型的情况下重放同一局。

设计约束：
- 只记录 chat() 这一层，不记录随机数（随机数由 World(seed) 固定）。
- 按调用顺序回放；记录用完后返回错误，由 GM 走规则兜底。
- 线程锁只是防多线程调用，本游戏是单线程。
"""
import json
import os
import threading

_LOCK = threading.Lock()
_rec = None
_replay = None
_pos = 0
stats = {"recorded": 0, "replayed": 0, "miss": 0}


def configure(trace="", replay=""):
    """trace: 写入路径；replay: 读取路径。二者互斥，replay 优先。"""
    global _rec, _replay, _pos
    if replay:
        _replay = []
        with open(replay, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    _replay.append(json.loads(line))
        _pos = 0
        return stats
    if trace:
        path = os.path.abspath(trace)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        _rec = open(path, "w", encoding="utf-8")
    return stats


def close():
    global _rec
    if _rec is not None:
        try:
            _rec.close()
        except OSError:
            pass
        _rec = None


def reset():
    """清掉录制/回放状态（测试用）。"""
    global _rec, _replay, _pos
    close()
    _replay = None
    _pos = 0


def record(which, messages, text, err):
    global _rec
    if _rec is None:
        return
    with _LOCK:
        _rec.write(json.dumps(
            {"which": which, "messages": messages, "text": text, "err": err},
            ensure_ascii=False) + "\n")
        _rec.flush()
        stats["recorded"] += 1


def replay(which):
    """有回放时返回 (text, err)；没有回放返回 None。"""
    global _pos
    if _replay is None:
        return None
    with _LOCK:
        if _pos >= len(_replay):
            stats["miss"] += 1
            return (None, "replay 记录已用完（第 %d 次请求）" % (_pos + 1))
        item = _replay[_pos]
        _pos += 1
        stats["replayed"] += 1
        return (item.get("text"), item.get("err") or "")


def summary():
    return dict(stats)
