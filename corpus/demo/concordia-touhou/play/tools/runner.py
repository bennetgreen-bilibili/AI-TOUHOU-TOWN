# -*- coding: utf-8 -*-
"""play/tools/runner.py — 不依赖 pytest 的测试执行器

收集 play/tests/test_*.py 里所有 test_* 函数，逐个执行。
退出码 0 = 全过；1 = 有失败。--json 输出机读结果。
"""
import argparse
import importlib.util
import json
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
TESTS = os.path.join(PLAY, "tests")


def discover():
    if not os.path.isdir(TESTS):
        return []
    return [os.path.join(TESTS, f) for f in sorted(os.listdir(TESTS))
            if f.startswith("test_") and f.endswith(".py")]


def load_module(path):
    name = "t_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def collect(paths):
    """返回 [(名称, 可调用)]；导入失败记为伪测试。"""
    items = []
    for path in paths:
        base = os.path.splitext(os.path.basename(path))[0]
        try:
            mod = load_module(path)
        except Exception:
            items.append((base + "::<import>", None, traceback.format_exc()))
            continue
        for attr in sorted(dir(mod)):
            if attr.startswith("test_") and callable(getattr(mod, attr)):
                items.append((base + "::" + attr, getattr(mod, attr), None))
    return items


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="", help="把结果写到 json")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    items = collect(discover())
    failed = []
    started = time.time()
    for name, fn, err in items:
        if err is not None:
            failed.append({"name": name, "error": err})
            if not args.quiet:
                print("失败 %s（导入）" % name)
            continue
        if not args.quiet:
            print("运行 %s" % name)
        try:
            fn()
        except Exception:
            failed.append({"name": name, "error": traceback.format_exc()})
            print("失败 %s\n%s" % (name, traceback.format_exc()))
        else:
            if not args.quiet:
                print("通过 %s" % name)

    ok = len(items) - len(failed)
    msg = "测试：%d 项，通过 %d，失败 %d，%.1fs" % (
        len(items), ok, len(failed), time.time() - started)
    print(msg)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"total": len(items), "passed": ok, "failed": failed}, f,
                      ensure_ascii=False, indent=1)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
