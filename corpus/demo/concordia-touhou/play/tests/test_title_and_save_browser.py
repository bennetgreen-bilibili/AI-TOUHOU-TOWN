# -*- coding: utf-8 -*-
"""标题画面与分页读档浏览器测试。"""
import os
import sys
import tempfile

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import gm as gm_mod
import run_play
import ui as ui_mod
import world as world_mod


def _make_entries(n=25):
    """构造 n 条混合存档（每 5 条里有 1 条手动档，按追加顺序）。"""
    out = []
    for i in range(1, n + 1):
        is_manual = (i % 5 == 0)
        kind = "manual" if is_manual else "auto"
        out.append({
            "file": "%s/%s_%04d.json" % (kind, kind, i),
            "kind": kind,
            "label": "手动存档%d" % i if is_manual else "行动%d" % i,
            "ts": "2026-12-%02d %02d:%02d:00" % (1 + i // 24, i % 24, i % 60),
            "clock": "第%d天 %02d:00" % (1 + i // 10, (8 + i) % 24),
            "place": "博丽神社·境内" if i % 2 else "人类村落·大路",
        })
    return out


def _box_lines(lines):
    return [ln for ln in lines if ln and ln[0] in ("╔", "╚", "║")]


def test_title_screen_alignment_and_content():
    """标题画面在 64/80/96 宽度、有/无存档下框线严格对齐且包含关键入口。"""
    entries = _make_entries(12)
    for w in (64, 80, 96):
        ui = ui_mod.UI(plain=True)
        ui.W = w
        ui.inner = w - 2
        for sample in ([], entries):
            lines = ui.render_title(
                entries=sample,
                cfg_summary="大模型：deepseek-chat @ https://api.deepseek.com/v1",
                cfg_files=["API配置.txt"],
                notice="测试提示",
            )
            box = _box_lines(lines)
            assert len(box) >= 12
            widths = {ui_mod.dwidth(ln) for ln in box}
            assert widths == {w}, (w, widths)
            blob = "\n".join(lines)
            assert "幻想乡日常" in blob
            assert "██▀▀▀▀▀██" in blob  # 符号画艺术字主体
            assert "▄▄██████████████████▄▄" in blob  # 鸟居符号画
            assert "1. 继续旅程" in blob
            assert "2. 新的开始" in blob
            assert "3. 读取存档" in blob
            assert "4. 模型设置" in blob
            assert "5. 离开" in blob
            if sample:
                assert "共 12 份存档" in blob
            else:
                assert "暂无存档" in blob


def test_saves_pagination_and_filtering():
    """分页读档正确倒序（1 号最新）、分页、按手动/自动筛选，且各宽度框线严格对齐。"""
    entries = _make_entries(25)  # 手动 5 份（5,10,15,20,25），自动 20 份
    for w in (64, 80, 96):
        ui = ui_mod.UI(plain=True)
        ui.W = w
        ui.inner = w - 2

        lines0, items0, meta0 = ui.render_saves_page(entries, page=0, per_page=10)
        assert meta0["total"] == 25
        assert meta0["total_pages"] == 3
        assert len(items0) == 10
        assert items0[0]["file"] == entries[-1]["file"]  # 1 号最新
        widths = {ui_mod.dwidth(ln) for ln in _box_lines(lines0)}
        assert widths == {w}, (w, widths)

        lines2, items2, meta2 = ui.render_saves_page(entries, page=2, per_page=10)
        assert meta2["page"] == 2
        assert len(items2) == 5
        assert items2[-1]["file"] == entries[0]["file"]  # 最后一页最后一条是最旧档
        assert {ui_mod.dwidth(ln) for ln in _box_lines(lines2)} == {w}

        _, man_items, man_meta = ui.render_saves_page(entries, page=0, per_page=10, kind_filter="manual")
        assert man_meta["total"] == 5
        assert all(e["kind"] == "manual" for e in man_items)

        _, auto_items, auto_meta = ui.render_saves_page(entries, page=0, per_page=10, kind_filter="auto")
        assert auto_meta["total"] == 20
        assert auto_meta["total_pages"] == 2
        assert all(e["kind"] == "auto" for e in auto_items)


def test_pick_save_interactive_navigation():
    """pick_save 支持 n/p 翻页、g 页码跳转、m/a 筛选、跨页选号与取消。"""
    entries = _make_entries(25)
    ui = ui_mod.UI(plain=True)
    ui.W = 80
    ui.inner = 78

    # 翻页并选择第 23 号（即原始列表倒数第 23 条 = entries[2]）
    inputs = iter(["p", "n", "g3", "n", "23"])
    ui.ask_raw = lambda _prompt="": next(inputs, "")
    picked = ui.pick_save(entries, per_page=10)
    assert picked is not None
    assert picked["file"] == entries[-23]["file"]

    # 筛选手动档并选择第 2 号（25 条中手动档倒序：25, 20, 15, 10, 5 → 第 2 号是 20）
    inputs2 = iter(["m", "2"])
    ui.ask_raw = lambda _prompt="": next(inputs2, "")
    picked2 = ui.pick_save(entries, per_page=10)
    assert picked2 is not None
    assert picked2["kind"] == "manual"
    assert picked2["label"] == "手动存档20"

    # 直接回车取消
    ui.ask_raw = lambda _prompt="": ""
    assert ui.pick_save(entries, per_page=10) is None


def test_main_menu_flows():
    """标题画面支持继续旅程、新的开始、分页读档与离开。"""
    with tempfile.TemporaryDirectory() as tmp:
        old_save_dir = run_play.SAVE_DIR
        try:
            run_play.SAVE_DIR = tmp
            os.makedirs(os.path.join(tmp, "auto"), exist_ok=True)
            entries = _make_entries(12)
            # 创建实际文件供存在性检查
            for e in entries:
                p = os.path.join(tmp, e["file"])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "w", encoding="utf-8") as f:
                    f.write("{}")
            idx = {"next": 13, "entries": entries}

            ui = ui_mod.UI(plain=True)
            # 1) 直接回车默认继续最新档
            ui.ask_raw = lambda _prompt="": ""
            res = run_play.main_menu(ui, idx)
            assert res == ("load", os.path.join(tmp, entries[-1]["file"]))

            # 2) 选 2 新的开始
            ui.ask_raw = lambda _prompt="": "2"
            assert run_play.main_menu(ui, idx) == ("new", None)

            # 3) 选 3 读档 -> n 翻到第 2 页 -> 选第 12 号（最旧档）
            seq = iter(["3", "n", "12"])
            ui.ask_raw = lambda _prompt="": next(seq, "")
            res3 = run_play.main_menu(ui, idx)
            assert res3 == ("load", os.path.join(tmp, entries[0]["file"]))

            # 4) 选 5 离开
            ui.ask_raw = lambda _prompt="": "5"
            assert run_play.main_menu(ui, idx) is None
        finally:
            run_play.SAVE_DIR = old_save_dir


def test_load_command_supports_beyond_15():
    """/load <序号> 可以直接读超过 15 号的旧档，不再被截断。"""
    with tempfile.TemporaryDirectory() as tmp:
        old_save_dir, old_auto, old_man, old_idx = (
            run_play.SAVE_DIR, run_play.AUTO_DIR, run_play.MAN_DIR, run_play.INDEX)
        try:
            run_play.SAVE_DIR = tmp
            run_play.AUTO_DIR = os.path.join(tmp, "auto")
            run_play.MAN_DIR = os.path.join(tmp, "manual")
            run_play.INDEX = os.path.join(tmp, "index.json")

            w = world_mod.World(seed=17)
            ui = ui_mod.UI(plain=True)
            for i in range(18):
                w.advance(10)
                run_play.save_auto(w, "步%d" % (i + 1), ui)

            # 当前在第 18 步之后，读第 17 号（非常早的旧档）
            host = gm_mod.GM(w, gm_mod.ModelCfg(no_ai=True))

            class _Args(object):
                box = False
                plain = True
                script = ""

            handled, new_host, new_world = run_play.handle_command("/load 17", host, w, ui, _Args())
            assert handled is True
            assert new_world.minutes < w.minutes
        finally:
            run_play.SAVE_DIR, run_play.AUTO_DIR, run_play.MAN_DIR, run_play.INDEX = (
                old_save_dir, old_auto, old_man, old_idx)
