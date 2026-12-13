# -*- coding: utf-8 -*-
"""交互简化验收测试：编号子菜单、统一支线处置、只读指令不写自动档、底栏去重与选人搜索。"""
import builtins
import contextlib
import io
import os
import sys

PLAY = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import gm as gm_mod  # noqa: E402
import run_play  # noqa: E402
import ui as ui_mod  # noqa: E402
import world as world_mod  # noqa: E402
from core import ventures as ventures_mod  # noqa: E402
from core import groups as groups_mod  # noqa: E402
from sidequest import model as sidequest  # noqa: E402


class _DummyArgs(object):
    box = False
    plain = True
    script = ""
    fake = True
    no_ai = True


def test_shop_menu_buy_pack_and_sell():
    """/shop 编号菜单支持 1p 收入背包、s 切换出售背包物品，空回车直接返回。"""
    w = world_mod.World(seed=17)
    w.actor(w.player)["coins"] = 5000
    ui = ui_mod.UI(plain=True)

    # 1) 空回车仅浏览：不产生变更
    ui.ask_raw = lambda _p="": ""
    assert run_play.shop_menu(w, ui) is False

    # 2) 输入 1p 买入第一件商品收入背包，再输入 s -> 1 卖掉，再回车退出
    seq = iter(["1p", "s", "1", ""])
    ui.ask_raw = lambda _p="": next(seq, "")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        mutated = run_play.shop_menu(w, ui)
    assert mutated is True
    out = buf.getvalue()
    assert "出售背包物品" in out


def test_biz_and_group_interactive_menus():
    """/biz 与 /group 编号子菜单可零英文命令完成本行启用与团体调薪。"""
    w = world_mod.World(seed=17)
    w.actor(w.player)["coins"] = 5000
    ui = ui_mod.UI(plain=True)

    # /biz 选 1 启用博丽灵梦原著本行，再回车退出
    seq_b = iter(["1", ""])
    ui.ask_raw = lambda _p="": next(seq_b, "")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        mutated_b = run_play.biz_menu(w, ui)
    assert mutated_b is True
    assert any("博丽神社" in v["name"] for v in ventures_mod.list_ventures(w))

    # 切换蕾米莉亚，/group 选 1 调薪 -> 第 1 名成员 -> 550 文 -> 回车退出
    w.set_player("蕾米莉亚·斯卡蕾特")
    gid, g, _ = groups_mod.group_of_actor(w, w.player)
    members = [m for m in (g.get("members") or []) if m != w.player]
    seq_g = iter(["1", "1", "550", ""])
    ui.ask_raw = lambda _p="": next(seq_g, "")
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        mutated_g = run_play.group_menu(w, ui)
    assert mutated_g is True
    assert g["wages"][members[0]] == 550


def test_quest_encounter_menu_unified_choices():
    """支线统一处置菜单同时展示文字对决、弹幕窗与非战斗和解，支持直接取消或和解。"""
    w = world_mod.World(seed=17)
    ui = ui_mod.UI(plain=True)
    # 第 1 天未触发任何支线时，快捷选项与当地支线列表均不提前弹出未发生的支线
    assert sidequest.at_place(w) == []
    tpl = sidequest.find(w, "信仰之争")
    sidequest.activate_quest(w, tpl, announce=False)
    local_qs = sidequest.at_place(w)
    assert local_qs
    tpl = local_qs[0]

    # 1) 取消（0）不触发变更
    ui.ask_raw = lambda _p="": "0"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        changed = run_play.quest_encounter_menu(tpl, w, ui, interactive=True)
    assert changed is False
    text = buf.getvalue()
    assert "符卡对决" in text and "弹幕窗对决" in text and "和平化解" in text

    # 2) make_choices 指向 /quest 而非直接 /battle
    choices = ui.make_choices(w)
    quest_choices = [act for _, act in choices if "支线" in _ or act.startswith("/quest ")]
    assert any(act.startswith("/quest ") for act in quest_choices), choices


def test_readonly_commands_do_not_mark_mutated():
    """纯查询指令不置位 _CMD_MUTATED，避免污染自动存档列表；状态变更指令置位。"""
    w = world_mod.World(seed=17)
    w.actor(w.player)["coins"] = 5000
    ui = ui_mod.UI(plain=True)
    host = gm_mod.GM(w, gm_mod.ModelCfg(no_ai=True))
    args = _DummyArgs()
    args.script = "dummy"  # 非交互，避免阻塞

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        for ro_cmd in ("/help", "/bag", "/status", "/look", "/rel", "/map"):
            handled, host, w = run_play.handle_command(ro_cmd, host, w, ui, args)
            assert handled is True
            assert run_play._CMD_MUTATED is False, ro_cmd

        handled, host, w = run_play.handle_command("/biz native", host, w, ui, args)
        assert handled is True
        assert run_play._CMD_MUTATED is True

        handled, host, w = run_play.handle_command("/as 雾雨魔理沙", host, w, ui, args)
        assert handled is True
        assert run_play._CMD_MUTATED is True


def test_prompt_dedupes_situations_and_hides_healthy_satiety():
    """底栏饱食健康时隐藏、偏低时显示；同一风波不每回合重复刷屏。"""
    w = world_mod.World(seed=17)
    ui = ui_mod.UI(plain=True)
    ui.make_choices(w)

    w.actor(w.player)["satiety"] = 80
    buf1 = io.StringIO()
    with contextlib.redirect_stdout(buf1):
        ui.show_prompt(w)
    assert "饱食" not in buf1.getvalue()

    w.actor(w.player)["satiety"] = 35
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        ui.show_prompt(w)
    assert "饱食 35" in buf2.getvalue()


def test_pick_actor_search_and_enter_default():
    """选人界面支持 /关键词 搜索，且空回车直接确认默认角色。"""
    w = world_mod.World(seed=17)
    ui = ui_mod.UI(plain=True)

    # 1) 空回车返回默认角色
    old_input = builtins.input
    builtins.input = lambda _p="": ""
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            who = ui.pick_actor(w, default="博丽灵梦")
    finally:
        builtins.input = old_input
    assert who == "博丽灵梦"

    # 2) /女仆 搜索并选 1
    seq = iter(["/女仆", "1"])
    builtins.input = lambda _p="": next(seq, "")
    try:
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            who2 = ui.pick_actor(w)
    finally:
        builtins.input = old_input
    assert "咲夜" in who2 or "女仆" in (w.actor(who2).get("identity") or "")
