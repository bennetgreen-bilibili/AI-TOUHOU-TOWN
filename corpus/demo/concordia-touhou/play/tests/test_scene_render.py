# -*- coding: utf-8 -*-
"""符号画场景生成与手机端兼容性测试。"""
import json
import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import app_session
import ui as ui_mod
import world as world_mod
from core import scene as scene_mod
from core._shared import _dw


def _box_lines(rows):
    return [r for r in rows if r and r[0] in ("┌", "└", "│", "╔", "╚", "║")]


def test_scene_data_is_json_serializable_and_in_session_view():
    """GameSession.view()['scene'] 必须可直接 JSON 序列化，供手机端前端直接消费。"""
    s = app_session.GameSession(seed=17)
    v = s.view()
    assert "scene" in v and isinstance(v["scene"], dict)
    sc = v["scene"]
    blob = json.dumps(sc, ensure_ascii=False)
    assert sc["place"] == "博丽神社" and sc["sub"] == "境内"
    assert sc["theme"]["id"] == "shrine"
    assert sc["atmosphere"]["season"] == "spring"
    assert any(d["target"] == "廊下" for d in sc["doors"])
    assert any(a["is_player"] and 0.0 <= a["nx"] <= 1.0 and 0.0 <= a["ny"] <= 1.0 for a in sc["actors"])
    assert len(blob) > 50


def test_all_places_render_cleanly_on_desktop_and_mobile_widths():
    """全乡 44 个地点在桌面(80)与手机竖屏(36)下均不超宽、边框严格对齐、无 ANSI 污染。"""
    w = world_mod.World(seed=17)
    me = w.actor(w.player)
    checked = 0
    for place, pdata in (w.d.get("places") or {}).items():
        subs = pdata.get("subs") or {}
        if not subs:
            continue
        sub = next(iter(subs))
        dims = subs[sub] or {}
        me.update({"place": place, "sub": sub, "xy": [dims.get("w", 8) // 2, dims.get("h", 6) // 2]})
        for width in (80, 36):
            rows = w.tilemap(width=width, max_h=18)
            assert rows, (place, sub, width)
            # 1. 不超宽、不含 ANSI 转义码
            for ln in rows:
                assert "\033[" not in ln, (place, sub, ln)
                assert _dw(ln) <= width, (place, sub, width, _dw(ln), ln)
            # 2. 框线与内容行宽度完全一致，不会右框错位
            box = _box_lines(rows)
            assert len(box) >= 3, (place, sub, width)
            widths = {_dw(ln) for ln in box}
            assert len(widths) == 1, (place, sub, width, widths, box)
        checked += 1
    assert checked >= 40


def test_mobile_compact_mode_preserves_long_names_and_doors():
    """手机超窄屏(32列)下不截断超长人名，且边框门标签与图例完整不超宽。"""
    w = world_mod.World(seed=17)
    me = w.actor(w.player)
    me.update({"place": "红魔馆", "sub": "大门", "xy": [4, 3]})
    w.actor("赫卡提亚·拉碧斯拉祖利").update({"place": "红魔馆", "sub": "大门", "xy": [1, 1]})

    rows = w.tilemap(width=32, max_h=16)
    assert all(_dw(ln) <= 32 for ln in rows)
    box = _box_lines(rows)
    assert len({_dw(ln) for ln in box}) == 1
    assert any("门厅" in ln for ln in box)
    joined = "".join(rows).replace(" ", "")
    for ch in "赫卡提亚·拉碧斯拉祖利":
        assert ch in joined
    # 手机紧凑模式图例更精简
    assert "★你" in rows[-1]


def test_atmosphere_changes_with_time_and_season():
    """昼夜与季节变化会反映在场景数据与抬头氛围标签中。"""
    w = world_mod.World(seed=17)
    # 推到冬夜 22:00（第 3 季结束后的冬 1 日）
    w.d["clock"]["minutes"] = 28 * 3 * 1440 + 22 * 60
    sc = w.scene_data()
    assert sc["atmosphere"]["season"] == "winter"
    assert sc["atmosphere"]["period"] == "night"
    rows = scene_mod.render_scene(sc, width=80)
    assert "[冬·夜]" in rows[0]


def test_compact_map_keeps_all_entities():
    """ui._compact_map 折叠连续纯背景行时，绝不丢失任何人物和物体。"""
    w = world_mod.World(seed=17)
    rows = w.tilemap(width=80, max_h=20)
    compacted = ui_mod._compact_map(rows)
    assert len(compacted) <= len(rows)
    joined = "\n".join(compacted)
    assert "博丽灵梦" in joined
    assert "赛钱箱" in joined


def test_streaming_ui_never_clears_screen_and_stays_compact():
    """流式界面（show_scene / show_turn / show_prompt / show_map）不清屏、无大框、底栏紧凑。"""
    import contextlib
    import io

    w = world_mod.World(seed=17)
    ui = ui_mod.UI(plain=False)
    ui.make_choices(w)

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ui.show_scene(w)
        ui.show_turn("08:05", 5, narration="风吹过鸟居。\n「早安。」", diffs=["体力 -2", "灵力 +3"])
        ui.show_prompt(w)
    out = buf.getvalue()
    assert "\033[2J" not in out
    assert "╔" not in out and "╚" not in out
    assert "博丽神社·境内" in out
    assert "风吹过鸟居。" in out
    assert "体力 -2" in out
    assert "/map 地图" in out

    # 底栏本身保持极简（<= 8 行），不占满屏
    pbuf = io.StringIO()
    with contextlib.redirect_stdout(pbuf):
        ui.show_prompt(w)
    plines = [ln for ln in pbuf.getvalue().splitlines() if ln.strip()]
    assert len(plines) <= 8, plines

    # /map 按需输出 2D 地图，同样不清屏
    mbuf = io.StringIO()
    with contextlib.redirect_stdout(mbuf):
        ui.show_map(w)
    mout = mbuf.getvalue()
    assert "\033[2J" not in mout
    assert "博丽灵梦" in mout
