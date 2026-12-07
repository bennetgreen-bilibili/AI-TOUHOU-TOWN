# -*- coding: utf-8 -*-
"""play/tests/test_legacy.py — 把旧 test_play.py 的 34 项自检包装成 test_*

旧测试直接调用 t_*()、失败写进 L.FAILS 后照常返回；这里逐条包装，
每条清空 FAILS 后断言为空。这样 runner 和 pytest 都能收集。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLAY = os.path.dirname(HERE)
if PLAY not in sys.path:
    sys.path.insert(0, PLAY)

import test_play as L  # noqa: E402

T_NAMES = [
    "t_json", "t_refusal", "t_world", "t_occupy", "t_plan", "t_gossip",
    "t_wait", "t_segments", "t_ambient", "t_talk_rel", "t_feud", "t_rel",
    "t_room_tiers", "t_pick", "t_hydrate", "t_cards", "t_travel", "t_data",
    "t_choices", "t_autosave", "t_api", "t_config_txt", "t_info_rel",
    "t_handoff", "t_norm", "t_ini_alias", "t_ping_fail", "t_fake_loop",
    "t_stats", "t_bag", "t_hint", "t_footer", "t_rel_world", "t_tilemap",
]


def _wrap(name):
    fn = getattr(L, name)

    def test():
        L.FAILS.clear()
        fn()
        assert not L.FAILS, "%s 失败：%s" % (name, "; ".join(str(x) for x in L.FAILS))

    test.__name__ = "test_" + name[2:]
    test.__doc__ = fn.__doc__
    return test


for _n in T_NAMES:
    globals()["test_" + _n[2:]] = _wrap(_n)
