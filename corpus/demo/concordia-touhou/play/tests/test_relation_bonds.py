# -*- coding: utf-8 -*-
"""play/tests/test_relation_bonds.py — 结构性人物关系标识（姐妹/主仆/式神/师徒等）测试。"""
import io
import os
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import world as W  # noqa: E402
import ui as UI  # noqa: E402
from core import bonds as bonds_mod  # noqa: E402


def test_canonical_bonds_all_valid_actors():
    w = W.World(seed=1)
    actors = set((w.d.get("actors") or {}).keys())
    missing = [(a, b) for a, b, _, _ in bonds_mod.CANONICAL_BONDS if a not in actors or b not in actors]
    assert not missing, f"未知角色名: {missing}"


def test_rel_bond_and_display():
    w = W.World(seed=2)
    # 姐妹 + 挚友
    assert w.rel_bond("蕾米莉亚·斯卡蕾特", "芙兰朵露·斯卡蕾特") == "姐妹"
    assert w.rel_display("蕾米莉亚·斯卡蕾特", "芙兰朵露·斯卡蕾特") == "姐妹·挚友"

    # 主仆 + 挚友
    assert w.rel_bond("十六夜咲夜", "蕾米莉亚·斯卡蕾特") == "主仆"
    assert w.rel_display("十六夜咲夜", "蕾米莉亚·斯卡蕾特") == "主仆·挚友"

    # 宿敌不重复成「宿敌·宿敌」
    assert w.rel_bond("蓬莱山辉夜", "藤原妹红") == "宿敌"
    assert w.rel_display("蓬莱山辉夜", "藤原妹红") == "宿敌"

    # 主仆好感降为平淡（0）时只显示「主仆」，不显示「主仆·陌生人」
    w._rel_update("十六夜咲夜", "蕾米莉亚·斯卡蕾特", affinity_delta=-30)
    assert w.rel_display("十六夜咲夜", "蕾米莉亚·斯卡蕾特") == "主仆"

    # 主仆好感降为不对付时显示「主仆·不对付」
    w._rel_update("十六夜咲夜", "蕾米莉亚·斯卡蕾特", affinity_delta=-20)
    assert w.rel_display("十六夜咲夜", "蕾米莉亚·斯卡蕾特") == "主仆·不对付"

    # 动态设置自定义关系
    w.set_rel_bond("博丽灵梦", "上白泽慧音", "茶友", "常在村口喝茶")
    rel = w.relation("博丽灵梦", "上白泽慧音")
    assert rel["bond"] == "茶友"
    assert rel["bond_note"] == "常在村口喝茶"
    assert "茶友" in w.rel_display("博丽灵梦", "上白泽慧音")


def test_ui_and_state_show_bonds():
    w = W.World(seed=3)
    w.set_player("蕾米莉亚·斯卡蕾特")
    # 把芙兰和咲夜放到同一房间以验证 show_scene / describe_state / make_choices
    me = w.actor("蕾米莉亚·斯卡蕾特")
    for nm in ("芙兰朵露·斯卡蕾特", "十六夜咲夜"):
        a = w.actor(nm)
        a["place"] = me["place"]
        a["sub"] = me["sub"]
        a["awake"] = True

    state_txt = w.describe_state()
    assert "姐妹·挚友" in state_txt, state_txt
    assert "主仆·挚友" in state_txt, state_txt

    u = UI.UI(plain=True)
    buf = io.StringIO()
    with redirect_stdout(buf):
        u.show_relations(w)
    rel_out = buf.getvalue()
    assert "[姐妹]" in rel_out, rel_out
    assert "[主仆]" in rel_out, rel_out

    buf2 = io.StringIO()
    with redirect_stdout(buf2):
        u.show_info(w, "芙兰朵露·斯卡蕾特")
    info_out = buf2.getvalue()
    assert "姐妹·挚友" in info_out, info_out
    assert "人际：" in info_out, info_out

    buf3 = io.StringIO()
    with redirect_stdout(buf3):
        u.show_scene(w)
    scene_out = buf3.getvalue()
    assert "姐妹·挚友" in scene_out or "主仆·挚友" in scene_out, scene_out

    choices = u.make_choices(w)
    labels = " ".join(c[0] for c in choices)
    assert "姐妹·挚友" in labels or "主仆·挚友" in labels, choices


if __name__ == "__main__":
    test_canonical_bonds_all_valid_actors()
    test_rel_bond_and_display()
    test_ui_and_state_show_bonds()
    print("OK test_relation_bonds")
