# -*- coding: utf-8 -*-
"""把 play/ 的无头 Python 核心与世界数据打包成 mobile/www/py_bundle.zip（供 Pyodide 离线加载）。

用法：
    python corpus/demo/concordia-touhou/mobile/build_bundle.py
"""
import os
import zipfile

MOBILE_DIR = os.path.dirname(os.path.abspath(__file__))
PLAY_DIR = os.path.normpath(os.path.join(MOBILE_DIR, "..", "play"))
OUT_ZIP = os.path.join(MOBILE_DIR, "www", "py_bundle.zip")

INCLUDE_FILES = [
    "app_session.py",
    "gm.py",
    "tracing.py",
    "ui.py",
    "world.py",
    "playdata_world.json",
    "spellcards.json",
]

INCLUDE_DIRS = [
    "core",
    "sidequest",
    "data/events",
]

# combat/ 中仅打包纯逻辑模块（不含桌面 pygame 窗口）
COMBAT_FILES = [
    "combat/__init__.py",
    "combat/duel.py",
    "combat/engine.py",
]


def _should_skip(rel_path):
    parts = rel_path.replace("\\", "/").split("/")
    if "__pycache__" in parts or any(p.endswith((".pyc", ".pyo")) for p in parts):
        return True
    return False


def build():
    os.makedirs(os.path.dirname(OUT_ZIP), exist_ok=True)
    count = 0
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in INCLUDE_FILES + COMBAT_FILES:
            src = os.path.join(PLAY_DIR, rel)
            if os.path.isfile(src):
                zf.write(src, rel.replace("\\", "/"))
                count += 1
        driver_src = os.path.join(MOBILE_DIR, "term_driver.py")
        if os.path.isfile(driver_src):
            zf.write(driver_src, "term_driver.py")
            count += 1
        for d in INCLUDE_DIRS:
            root = os.path.join(PLAY_DIR, d)
            if not os.path.isdir(root):
                continue
            for dirpath, _, filenames in os.walk(root):
                for fn in sorted(filenames):
                    full = os.path.join(dirpath, fn)
                    rel = os.path.relpath(full, PLAY_DIR).replace("\\", "/")
                    if _should_skip(rel):
                        continue
                    zf.write(full, rel)
                    count += 1
    size_kb = os.path.getsize(OUT_ZIP) / 1024.0
    print("已生成 %s（%d 个文件，%.1f KB）" % (OUT_ZIP, count, size_kb))


if __name__ == "__main__":
    build()
