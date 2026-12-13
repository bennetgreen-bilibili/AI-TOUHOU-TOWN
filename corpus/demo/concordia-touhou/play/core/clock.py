# -*- coding: utf-8 -*-
"""play/core/clock.py —— 四季历法与时钟。

历法规则：
- 1 天 = 1440 分钟
- 1 周 = 7 天（周一..周日）
- 1 季 = 1 个月 = 28 天（正好 4 周）
- 1 年 = 4 个月（春/夏/秋/冬）= 112 天
"""

DAYS_PER_MONTH = 28
MONTHS_PER_YEAR = 4
DAYS_PER_YEAR = DAYS_PER_MONTH * MONTHS_PER_YEAR  # 112

SEASONS = (
    ("spring", "春"),
    ("summer", "夏"),
    ("autumn", "秋"),
    ("winter", "冬"),
)
WEEKDAYS = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")

# ------------------------------------------------------------------ 天气与月相（P2 环境节律）
WEATHERS = {
    "clear":  {"label": "晴", "desc": "天光清朗，微风正好", "spirit_bonus": 0, "mood_bonus": 1, "outdoor": True},
    "cloudy": {"label": "阴", "desc": "云层低垂，天色柔和", "spirit_bonus": 0, "mood_bonus": 0, "outdoor": True},
    "rain":   {"label": "雨", "desc": "细雨淅沥，檐下滴水成线", "spirit_bonus": 1, "mood_bonus": 0, "outdoor": False},
    "mist":   {"label": "雾", "desc": "薄雾漫过林梢，远景朦胧", "spirit_bonus": 1, "mood_bonus": 0, "outdoor": True},
    "snow":   {"label": "雪", "desc": "细雪纷飞，空气清冽", "spirit_bonus": 1, "mood_bonus": 0, "outdoor": False},
    "scarlet_mist": {"label": "异象·绯雾", "desc": "天际浮着淡淡绯色雾气，灵气隐隐躁动", "spirit_bonus": 2, "mood_bonus": 0, "outdoor": True},
}

SEASON_WEATHER_WEIGHTS = {
    "spring": (("clear", 45), ("cloudy", 25), ("rain", 20), ("mist", 10)),
    "summer": (("clear", 50), ("cloudy", 20), ("rain", 20), ("mist", 10)),
    "autumn": (("clear", 45), ("cloudy", 25), ("mist", 20), ("rain", 10)),
    "winter": (("clear", 35), ("cloudy", 25), ("snow", 30), ("mist", 10)),
}

MOON_PHASES = (
    ("new", "新月", 0),
    ("waxing", "上弦月", 0),
    ("full", "满月", 2),
    ("waning", "下弦月", 0),
)


def moon_phase_for_dom(dom):
    """每季 28 天正好一个完整朔望周期：14~16 日为满月。"""
    d = max(1, min(DAYS_PER_MONTH, int(dom)))
    if d <= 3 or d >= 27:
        return MOON_PHASES[0]
    if 14 <= d <= 16:
        return MOON_PHASES[2]
    if d < 14:
        return MOON_PHASES[1]
    return MOON_PHASES[3]


def _pick_deterministic_weather(seed, total_day, season_key, max_anomaly=0):
    """按 seed + 天数确定性抽取当日天气；若全局异变度偏高有概率出现异象绯雾。"""
    h = (int(seed) * 1315423911 + int(total_day) * 2654435761) & 0xFFFFFFFF
    roll = h % 100
    if int(max_anomaly) >= 65 and roll < 25:
        return "scarlet_mist"
    weights = SEASON_WEATHER_WEIGHTS.get(season_key) or SEASON_WEATHER_WEIGHTS["spring"]
    acc = 0
    for code, w in weights:
        acc += w
        if roll < acc:
            return code
    return "clear"


class ClockMixin(object):
    def fmt(self, minutes=None):
        """兼容旧接口：返回 (总第几天, 时, 分)。"""
        m = self.minutes if minutes is None else minutes
        return m // 1440 + 1, (m % 1440) // 60, m % 60

    def calendar(self, minutes=None):
        """返回完整四季历法字典（每季 1 个月 28 天，一年 4 个月 112 天）。"""
        total_day, hh, mm = self.fmt(minutes)
        day0 = total_day - 1
        year = day0 // DAYS_PER_YEAR + 1
        doy0 = day0 % DAYS_PER_YEAR
        month0 = doy0 // DAYS_PER_MONTH
        dom = doy0 % DAYS_PER_MONTH + 1
        weekday = day0 % 7
        season_key, season_cn = SEASONS[month0]
        m_key, m_label, m_spirit = moon_phase_for_dom(dom)
        return {
            "total_day": total_day,
            "year": year,
            "month": month0 + 1,
            "season_key": season_key,
            "season": season_cn,
            "dom": dom,
            "doy": doy0 + 1,
            "weekday": weekday,
            "weekday_name": WEEKDAYS[weekday],
            "hh": hh,
            "mm": mm,
            "moon_key": m_key,
            "moon": m_label,
            "moon_spirit_bonus": m_spirit,
        }

    def weather(self, minutes=None):
        """返回当前天气信息字典（支持存档覆盖，否则按 seed+日期确定性推演）。"""
        cal = self.calendar(minutes)
        ov = (self.d.get("clock") or {}).get("weather_override")
        if ov and ov in WEATHERS:
            code = ov
        else:
            regs = (self.d.get("regions") or {}).values()
            max_anom = max((int(r.get("anomaly", 0)) for r in regs), default=0)
            code = _pick_deterministic_weather(getattr(self, "seed", 17), cal["total_day"], cal["season_key"], max_anom)
        spec = WEATHERS.get(code) or WEATHERS["clear"]
        out = dict(spec)
        out["code"] = code
        return out

    def clock_text(self):
        c = self.calendar()
        return "第%d年 %s%d日 %s %02d:%02d" % (
            c["year"], c["season"], c["dom"], c["weekday_name"], c["hh"], c["mm"])

    def clock_short(self):
        _, hh, mm = self.fmt()
        return "%02d:%02d" % (hh, mm)
