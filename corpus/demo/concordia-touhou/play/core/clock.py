# -*- coding: utf-8 -*-
"""play/core/clock.py —— 由 world.py 机械拆分（B3）。"""


class ClockMixin(object):
    def fmt(self, minutes=None):
        m = self.minutes if minutes is None else minutes
        return m // 1440 + 1, (m % 1440) // 60, m % 60

    def clock_text(self):
        d, hh, mm = self.fmt()
        return "第 %d 天 %02d:%02d" % (d, hh, mm)

    def clock_short(self):
        d, hh, mm = self.fmt()
        return "%02d:%02d" % (hh, mm)
