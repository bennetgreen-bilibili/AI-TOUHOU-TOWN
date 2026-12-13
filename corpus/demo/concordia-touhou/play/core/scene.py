# -*- coding: utf-8 -*-
"""play/core/scene.py —— 场景纯数据模型与响应式符号画渲染器。

设计目标（桌面终端 & 手机端共用）：
1. 数据与表现分离：`build_scene(world)` 输出纯 JSON 字典，直接供 `GameSession.view()`
   下发给手机端（Web / Canvas / 原生 App）渲染，无需解析 ASCII 文本；
2. 响应式符号画：`render_scene(scene, width, max_h)` 自动适配桌面宽屏（>=60）、
   中屏（40..59）与手机竖屏窄屏（<40），严格保证每行显示宽度 <= width；
3. 视觉清晰美观：按地点/子区域匹配东方幻想乡主题纹理与框线、在边框嵌入门/出口标记、
   显示季节与昼夜氛围、按真实显示宽度排版（彻底消除中英文间隔号空格与实体粘连）；
4. 全平台字体安全：仅使用标准 Box-Drawing 与 BMP 稳定宽度符号，禁用宽度不稳定的 Emoji，
   且返回纯文本（无 ANSI 转义码），着色交由具体前端决定。
"""
import hashlib

from core._shared import _clip, _dw, _fit


# ---------------------------------------------------------------------------
# 主题定义：44 个幻想乡地点 + 子区域自动归类
# ---------------------------------------------------------------------------
# border: ("tl", "h", "tr", "v", "bl", "br", "dl", "dr")
BORDER_STYLES = {
    "single": ("┌", "─", "┐", "│", "└", "┘", "┤", "├"),
    "double": ("╔", "═", "╗", "║", "╚", "╝", "╡", "╞"),
}

THEMES = {
    "shrine": {
        "id": "shrine",
        "label": "神社境内",
        "palette": "vermilion",
        "indoor": False,
        "border": "single",
        "ground": "sand",
        "path_axis": "v",
        "edge_glyphs": ("*", "'", "."),
        "ground_glyphs": (".", "·"),
        "density": 0.08,
    },
    "mansion": {
        "id": "mansion",
        "label": "馆舍厅堂",
        "palette": "crimson",
        "indoor": True,
        "border": "double",
        "ground": "carpet",
        "path_axis": "v",
        "edge_glyphs": (":", "."),
        "ground_glyphs": ("·",),
        "density": 0.05,
    },
    "tatami": {
        "id": "tatami",
        "label": "和风室内",
        "palette": "warm_wood",
        "indoor": True,
        "border": "single",
        "ground": "tatami",
        "path_axis": None,
        "edge_glyphs": (".",),
        "ground_glyphs": ("·",),
        "density": 0.04,
    },
    "water": {
        "id": "water",
        "label": "水岸烟波",
        "palette": "azure",
        "indoor": False,
        "border": "single",
        "ground": "water",
        "path_axis": None,
        "edge_glyphs": ("~", "≈", "~"),
        "ground_glyphs": ("~", "."),
        "density": 0.14,
    },
    "bamboo": {
        "id": "bamboo",
        "label": "竹林幽径",
        "palette": "jade",
        "indoor": False,
        "border": "single",
        "ground": "bamboo",
        "path_axis": "v",
        "edge_glyphs": ("|", "/", "\\", "'"),
        "ground_glyphs": (".", "'"),
        "density": 0.12,
    },
    "forest": {
        "id": "forest",
        "label": "林间秘境",
        "palette": "moss",
        "indoor": False,
        "border": "single",
        "ground": "forest",
        "path_axis": "h",
        "edge_glyphs": ("*", "^", "'", ","),
        "ground_glyphs": (".", ","),
        "density": 0.11,
    },
    "garden": {
        "id": "garden",
        "label": "花庭原野",
        "palette": "blossom",
        "indoor": False,
        "border": "single",
        "ground": "garden",
        "path_axis": None,
        "edge_glyphs": ("*", "'", ","),
        "ground_glyphs": (".", "*"),
        "density": 0.10,
    },
    "village": {
        "id": "village",
        "label": "村落街市",
        "palette": "ochre",
        "indoor": False,
        "border": "single",
        "ground": "cobble",
        "path_axis": "h",
        "edge_glyphs": (".", ":"),
        "ground_glyphs": ("·", "."),
        "density": 0.06,
    },
    "sky": {
        "id": "sky",
        "label": "云天幻境",
        "palette": "indigo",
        "indoor": False,
        "border": "double",
        "ground": "cloud",
        "path_axis": None,
        "edge_glyphs": ("~", "*", "."),
        "ground_glyphs": (".", "~"),
        "density": 0.10,
    },
    "cavern": {
        "id": "cavern",
        "label": "幽穴石境",
        "palette": "slate",
        "indoor": True,
        "border": "double",
        "ground": "stone",
        "path_axis": None,
        "edge_glyphs": ("^", ":", "."),
        "ground_glyphs": (".", ":"),
        "density": 0.10,
    },
}

# 子区域室内关键词（优先判定室内外）
_INDOOR_SUBS = (
    "廊下", "仓库", "教室", "店内", "后屋", "客厅", "书房", "店面", "房间",
    "工房", "里屋", "门厅", "大厅", "走廊", "图书馆", "地下书库", "卧室",
    "地下室", "钟楼", "小屋", "大殿", "竹屋", "诊室", "药房", "病房",
    "本堂", "本殿", "藏书房", "酒馆", "殿内", "回廊", "城中",
)

# 物体语义图标（全为严格 1 列宽 BMP 符号，供数据层与可选图标渲染）
OBJ_GLYPHS = {
    "money_box": "¤", "shrine_altar": "Ω", "torii": "Π",
    "stone_lantern": "¤", "lamp": "*", "lantern": "*", "candlestick": "*",
    "chandelier": "*", "magic_lamp": "*", "incense_burner": "~",
    "kettle": "u", "cup": "u", "tea_set": "u", "water_jar": "u",
    "sake_jar": "u", "well": "◎", "basin": "u", "bowl": "u",
    "shelf": "=", "book": "=", "desk": "=", "table": "=", "long_table": "=",
    "counter": "=", "cabinet": "=", "rack": "=", "blackboard": "=", "board": "=",
    "bed": "H", "coffin": "H", "cushion": "o", "stone_bench": "=",
    "tree": "*", "cherry": "*", "peach_tree": "*", "sunflower": "*",
    "mushrooms": ",", "reeds": "|", "beehive": "o",
    "boat": "v", "river_bank": "~", "cloud_platform": "~",
    "gravestone": "+", "clock": "o", "gear": "o", "mirror": "◇",
    "painting": "□", "carpet": ":", "screen": "|", "pillar": "|",
    "stairs": "^", "ladder": "H", "broom": "/", "stove": "#",
}

SEASON_FLAVOR = {
    "spring": ("春", "*"),
    "summer": ("夏", "'"),
    "autumn": ("秋", ","),
    "winter": ("冬", "+"),
}


def _period_of(hh):
    hh = int(hh or 0) % 24
    if 5 <= hh < 8:
        return "dawn", "黎明"
    if 8 <= hh < 11:
        return "morning", "晨"
    if 11 <= hh < 14:
        return "noon", "午"
    if 14 <= hh < 17:
        return "afternoon", "晡"
    if 17 <= hh < 19:
        return "dusk", "暮"
    return "night", "夜"


def classify_theme(place, sub):
    """根据地点与子区域名称自动匹配场景主题（新增地点也有合理兜底）。"""
    p = str(place or "")
    s = str(sub or "")

    # 1. 红魔馆 / 地灵殿 / 辉针城 室内与大门
    if any(k in p for k in ("红魔馆", "地灵殿", "辉针城")):
        if any(k in s for k in ("地下", "洞")):
            return THEMES["cavern"]
        if any(k in s for k in ("城下", "大门")):
            t = dict(THEMES["mansion"])
            t["indoor"] = False
            t["label"] = "馆门前庭"
            return t
        return THEMES["mansion"]

    # 2. 水景类
    if any(k in p for k in ("雾之湖", "三途川", "九天瀑布", "玄武涧", "间歇泉", "中有之道")) or any(
            k in s for k in ("湖畔", "冰面", "瀑布", "溪谷", "河岸", "渡口", "渡船", "泉边", "温泉", "水井旁")):
        return THEMES["water"]

    # 3. 天界 / 云海 / 月都 / 梦境
    if any(k in p for k in ("幻想乡上空", "天界", "月之都", "梦境世界", "幽明结界")):
        if "庭院" in s:
            return THEMES["garden"]
        return THEMES["sky"]

    # 4. 洞窟 / 墓地 / 地狱 / 魔界
    if any(k in p for k in ("虹龙洞", "幻想风穴", "旧地狱", "命莲寺墓地", "赛之河原", "魔界")) or any(
            k in s for k in ("洞口", "洞内", "墓地", "墓碑", "焦土", "石滩", "石堆", "风穴")):
        return THEMES["cavern"]

    # 5. 竹林
    if "竹林" in p or "竹林" in s:
        if "竹屋" in s:
            return THEMES["tatami"]
        return THEMES["bamboo"]

    # 6. 明确室内子区域
    if any(k in s for k in _INDOOR_SUBS):
        return THEMES["tatami"]

    # 7. 神社 / 寺庙室外
    if any(k in p for k in ("神社", "命莲寺", "神灵庙")):
        return THEMES["shrine"]

    # 8. 花田 / 庭院 / 丘陵 / 冥界花海
    if any(k in p for k in ("太阳花田", "无名之丘", "彼岸", "白玉楼", "冥界")) or any(
            k in s for k in ("庭院", "花田", "花海", "花丛", "丘顶")):
        return THEMES["garden"]

    # 9. 森林 / 山道 / 兽道
    if any(k in p for k in ("森林", "兽道", "妖怪之山", "再思之道")) or any(
            k in s for k in ("林间", "山道", "山脚", "兽道", "空地", "小道", "树下")):
        return THEMES["forest"]

    # 10. 村落 / 街道 / 商铺
    if any(k in p for k in ("村落", "旧都", "香霖堂", "铃奈庵", "寺子屋", "稗田邸", "永远亭")):
        return THEMES["village"]

    return THEMES["village"]


def _coord_hash(seed_str, x, y):
    h = hashlib.md5(("%s:%d:%d" % (seed_str, x, y)).encode("utf-8")).digest()
    return (h[0] << 8 | h[1]) / 65535.0


def _assign_door_edges(doors):
    """给相连子区域分配稳定的边框方位（top / bottom），便于画在框线上与手机端定位。"""
    edges = ["top", "bottom", "top", "bottom"]
    out = []
    for i, target in enumerate(doors):
        edge = edges[i % len(edges)]
        same_edge_idx = i // 2
        pos = 0.5 if len(doors) <= 2 else (0.28 if same_edge_idx == 0 else 0.72)
        out.append({"target": target, "edge": edge, "pos": round(pos, 2)})
    return out


# ---------------------------------------------------------------------------
# 1. 纯数据场景模型（供桌面渲染器 & 手机端 JSON API 共用）
# ---------------------------------------------------------------------------
def build_scene(world, place=None, sub=None):
    """构建当前（或指定）子区域的纯数据场景快照，可直接 JSON 序列化。"""
    me = world.actor(world.player) or {}
    loc = place if place is not None else me.get("place")
    cur = sub if sub is not None else me.get("sub")
    pdata = (world.d.get("places") or {}).get(loc) or {}
    dims = (pdata.get("subs") or {}).get(cur) or {}
    w = int(dims.get("w") or 0)
    h = int(dims.get("h") or 0)
    if not w or not h:
        return None

    theme = dict(classify_theme(loc, cur))
    cal = world.calendar() if hasattr(world, "calendar") else {
        "season_key": "spring", "season": "春", "hh": 8, "mm": 0
    }
    period_id, period_label = _period_of(cal.get("hh", 8))
    season_key = cal.get("season_key", "spring")
    season_label, season_glyph = SEASON_FLAVOR.get(season_key, ("春", "*"))

    raw_doors = pdata.get("doors") or []
    near = list(dict.fromkeys(
        [b for a, b in raw_doors if a == cur] + [a for a, b in raw_doors if b == cur]
    ))
    doors = _assign_door_edges(near)

    actors_here = []
    all_names = [n for n in world.actors_in(sub=cur, place=loc) if n == world.player]
    all_names += [n for n in world.actors_in(sub=cur, place=loc) if n != world.player]
    for n in all_names:
        a = world.actor(n) or {}
        xy = a.get("xy") or [w // 2, h // 2]
        is_player = (n == world.player)
        awake = bool(a.get("awake", True))
        rel = 0 if is_player else int(world._rel(world.player, n))
        actors_here.append({
            "name": n,
            "is_player": is_player,
            "awake": awake,
            "rel": rel,
            "badge": "★" if is_player else ("○" if awake else "◌"),
            "x": max(0, min(w - 1, int(xy[0]))),
            "y": max(0, min(h - 1, int(xy[1]))),
            "nx": round(max(0.0, min(1.0, (int(xy[0]) + 0.5) / float(w))), 3),
            "ny": round(max(0.0, min(1.0, (int(xy[1]) + 0.5) / float(h))), 3),
        })

    objects_here = []
    for o in world.objects_in(sub=cur, place=loc):
        xy = o.get("xy") or [0, 0]
        kind = o.get("kind") or ""
        objects_here.append({
            "id": o.get("id") or "",
            "label": o.get("label") or "?",
            "kind": kind,
            "glyph": OBJ_GLYPHS.get(kind, "◇"),
            "x": max(0, min(w - 1, int(xy[0]))),
            "y": max(0, min(h - 1, int(xy[1]))),
            "nx": round(max(0.0, min(1.0, (int(xy[0]) + 0.5) / float(w))), 3),
            "ny": round(max(0.0, min(1.0, (int(xy[1]) + 0.5) / float(h))), 3),
        })

    return {
        "version": 2,
        "place": loc,
        "sub": cur,
        "width": w,
        "height": h,
        "theme": {
            "id": theme["id"],
            "label": theme["label"],
            "palette": theme["palette"],
            "indoor": bool(theme["indoor"]),
            "border": theme["border"],
            "ground": theme["ground"],
        },
        "atmosphere": {
            "season": season_key,
            "season_label": season_label,
            "season_glyph": season_glyph,
            "period": period_id,
            "period_label": period_label,
            "hh": int(cal.get("hh", 8)),
            "mm": int(cal.get("mm", 0)),
        },
        "doors": doors,
        "actors": actors_here,
        "objects": objects_here,
    }


# ---------------------------------------------------------------------------
# 2. 响应式符号画渲染器（基于半角列精确排版，支持桌面与手机窄屏）
# ---------------------------------------------------------------------------
def _chars_with_width(text):
    """把字符串拆成 (ch, cw) 列表，cw 为 1 或 2。"""
    return [(ch, 2 if _dw(ch) == 2 else 1) for ch in str(text)]


def _split_long_label(label, max_cols):
    """仅当单个标签比整幅画布还宽时才拆行，优先在 '·' 处断开。"""
    if _dw(label) <= max_cols:
        return [label]
    if "·" in label:
        parts = label.split("·")
        out, cur = [], ""
        for i, part in enumerate(parts):
            piece = part if i == 0 else ("·" + part)
            if cur and _dw(cur + piece) > max_cols:
                out.append(cur)
                cur = piece
            else:
                cur += piece
        if cur:
            out.append(cur)
        # 若某段依然超宽，再按宽度硬切
        final = []
        for seg in out:
            if _dw(seg) <= max_cols:
                final.append(seg)
            else:
                final.extend(_hard_split(seg, max_cols))
        return final
    return _hard_split(label, max_cols)


def _hard_split(text, max_cols):
    out, cur, cw = [], "", 0
    for ch, wch in _chars_with_width(text):
        if cur and cw + wch > max_cols:
            out.append(cur)
            cur, cw = ch, wch
        else:
            cur += ch
            cw += wch
    if cur:
        out.append(cur)
    return out or [text]


def _make_border_line(left, horiz, right, colw, door_labels, dl="┤", dr="├"):
    """生成带门/出口嵌字的水平框线，严格保证总宽 = colw + 2。"""
    if not door_labels or colw < 10:
        return left + horiz * colw + right

    # 拼装门标签：如 "┤ 廊下 ├"（窄屏下压缩空格为 "┤廊下├"）
    compact = colw < 34
    tags = []
    for name in door_labels[:2]:
        tag = ("%s%s%s" % (dl, name, dr)) if compact else ("%s %s %s" % (dl, name, dr))
        if _dw(tag) <= colw - 2:
            tags.append(tag)
    if not tags:
        return left + horiz * colw + right

    if len(tags) == 1:
        tag = tags[0]
        tw = _dw(tag)
        pad_l = (colw - tw) // 2
        pad_r = colw - tw - pad_l
        return left + horiz * pad_l + tag + horiz * pad_r + right

    t1, t2 = tags[0], tags[1]
    w1, w2 = _dw(t1), _dw(t2)
    if w1 + w2 + 4 > colw:
        # 放不下两个门就只嵌第一个，剩余仍在 surround_info 展示
        pad_l = (colw - w1) // 2
        pad_r = colw - w1 - pad_l
        return left + horiz * pad_l + t1 + horiz * pad_r + right

    rem = colw - w1 - w2
    gap_l = max(1, rem // 4)
    gap_r = max(1, rem // 4)
    gap_m = rem - gap_l - gap_r
    return left + horiz * gap_l + t1 + horiz * gap_m + t2 + horiz * gap_r + right


def _bg_glyph(theme, atmosphere, seed_str, x, y, gw, gh, compact):
    """确定性生成稀疏、克制的场景地形点缀字符（长度始终为 1 列）。"""
    # 手机窄屏更克制，降低背景密度确保文字清晰
    density = theme["density"] * (0.55 if compact else 1.0)
    is_edge = (x == 0 or y == 0 or x == gw - 1 or y == gh - 1)
    hval = _coord_hash(seed_str, x, y)

    # 参道 / 地毯 / 街道中轴提示（极淡）
    axis = theme.get("path_axis")
    if not compact:
        if axis == "v" and x == gw // 2 and (y % 2 == 1):
            return ":" if theme["id"] == "mansion" else "·"
        if axis == "h" and y == gh // 2 and (x % 3 == 1):
            return "·"

    # 边缘地形意象（水波、树影、竹节、岩壁）
    if is_edge and hval < density * 2.2:
        glyphs = theme["edge_glyphs"]
        idx = int(hval * 997) % len(glyphs)
        return glyphs[idx]

    # 室外花庭/神社在对应季节撒极少量的季节落花/雪点
    if not theme["indoor"] and theme["id"] in ("garden", "shrine", "forest", "bamboo"):
        if hval < density * 0.45:
            return atmosphere.get("season_glyph", "*")

    # 内部地面极稀疏点阵
    if hval < density:
        glyphs = theme["ground_glyphs"]
        idx = int(hval * 991) % len(glyphs)
        return glyphs[idx]

    return " "


def render_scene(scene, width=92, max_h=20, mode="auto"):
    """将纯数据 scene 渲染为严格对齐的纯文本符号画行列表。

    参数:
        scene: build_scene() 返回的场景字典
        width: 可用最大显示列宽（桌面通常 78..120，手机竖屏通常 32..46）
        max_h: 最大建议高度行数
        mode: "auto" | "wide" | "compact"
    """
    if not scene:
        return []

    width = max(24, int(width or 92))
    max_h = max(8, int(max_h or 20))
    compact = (mode == "compact") or (mode == "auto" and width < 48)

    w = int(scene["width"])
    h = int(scene["height"])
    loc = scene["place"]
    cur = scene["sub"]
    theme_id = scene["theme"]["id"]
    theme = THEMES.get(theme_id, THEMES["village"])
    atmo = scene.get("atmosphere") or {}
    doors = scene.get("doors") or []

    # 1. 计算缩放因子 k 与逻辑格子尺寸 (gw, gh)
    # 桌面：每逻辑格默认 2 列宽；手机窄屏：保持每格 2 列但按 width 自动缩格
    avail_cells_w = max(8, (width - 2) // 2)
    avail_cells_h = max(4, max_h - 4)
    k = 1
    while (w + k - 1) // k > avail_cells_w or (h + k - 1) // k > avail_cells_h:
        k += 1
    gw = max(8, (w + k - 1) // k)
    gh = max(4, (h + k - 1) // k)

    # 为了让小房间（如 8×6 红魔馆大门）也能优雅舒展、减少长名频繁折行：
    # 在桌面/中屏下给最小画布内宽一个下限（不超过 width - 2）
    min_colw = min(width - 2, 28 if compact else 40)
    colw = max(gw * 2, min_colw)
    colw = min(colw, width - 2)
    # 保持偶数宽，便于中轴对称
    if colw % 2 == 1 and colw > 10:
        colw -= 1

    # 2. 行缓冲：每行是一个长度为 colw 的半角列槽位数组
    #    每个槽位为单字符（宽1）、宽字符（宽2，其下一格为 None 占位）
    seed_str = "%s/%s/%s" % (loc, cur, atmo.get("season", "spring"))

    def make_bg_row(y_idx):
        slots = [" "] * colw
        occ = [False] * colw
        for gx in range(gw):
            cx = int(round(gx * (colw - 1) / float(max(1, gw - 1)))) if gw > 1 else colw // 2
            cx = max(0, min(colw - 1, cx))
            g = _bg_glyph(theme, atmo, seed_str, gx, y_idx, gw, gh, compact)
            if g != " ":
                slots[cx] = g
        return [slots, occ]

    def make_blank_row():
        return [[" "] * colw, [False] * colw]

    def can_place(occ, start, span):
        if start < 0 or start + span > colw:
            return False
        # 实体左右尽量留 1 列呼吸空间，防止文字粘连
        lo = max(0, start - 1)
        hi = min(colw, start + span + 1)
        return not any(occ[lo:hi])

    def write_at(row_buf, start, text):
        slots, occ = row_buf
        pos = start
        for ch, cw in _chars_with_width(text):
            if pos + cw > colw:
                break
            slots[pos] = ch
            occ[pos] = True
            if cw == 2:
                slots[pos + 1] = None
                occ[pos + 1] = True
            pos += cw
        # 清理紧邻左右可能残留的背景杂点，让实体四周干净透气
        if start > 0 and not occ[start - 1]:
            slots[start - 1] = " "
        if pos < colw and not occ[pos]:
            slots[pos] = " "

    def try_put(row_buf, target_col, text):
        span = _dw(text)
        if span > colw:
            return False
        # 首选居中/锚定在 target_col 附近
        ideal = max(0, min(colw - span, target_col))
        if can_place(row_buf[1], ideal, span):
            write_at(row_buf, ideal, text)
            return True
        # 在同行左右就近搜寻空位（优先离原始坐标最近的位置）
        for delta in range(1, colw):
            for cand in (ideal - delta, ideal + delta):
                if 0 <= cand <= colw - span and can_place(row_buf[1], cand, span):
                    write_at(row_buf, cand, text)
                    return True
        return False

    row_layers = {}

    def put_entity(y_idx, x_orig, text):
        y_idx = max(0, min(gh - 1, y_idx))
        # 把原始坐标映射到画布列位置
        target_col = int(round((x_orig / float(max(1, w))) * max(0, colw - 2)))
        layers = row_layers.setdefault(y_idx, [make_bg_row(y_idx)])
        for buf in layers:
            if try_put(buf, target_col, text):
                return
        # 若单个标签宽度超出整个画布（如超窄手机屏 + 赫卡提亚·拉碧斯拉祖利），优雅折行
        if _dw(text) > colw:
            for chunk in _split_long_label(text, colw):
                nb = make_blank_row()
                layers.append(nb)
                write_at(nb, 0, chunk)
            return
        # 否则新开一条溢出副行，整体放入，不把名字腰斩
        nb = make_blank_row()
        layers.append(nb)
        ideal = max(0, min(colw - _dw(text), target_col))
        write_at(nb, ideal, text)

    # 3. 放置人物（玩家优先，其次同房 NPC；超拥挤房间最多展示 12 位熟人/在场者，避免画布撑爆）与物体
    all_actors = list(scene.get("actors") or [])
    p_actors = [a for a in all_actors if a.get("is_player")]
    npc_actors = [a for a in all_actors if not a.get("is_player")]
    max_npcs = 12
    hidden_npcs = 0
    if len(npc_actors) > max_npcs:
        npc_actors.sort(key=lambda a: (int(a.get("rel", 0)), 1 if a.get("awake", True) else 0), reverse=True)
        hidden_npcs = len(npc_actors) - max_npcs
        npc_actors = npc_actors[:max_npcs]
    for a in p_actors + npc_actors:
        gy = int(a["y"]) // k
        badge = a.get("badge") or ("★" if a.get("is_player") else "○")
        label = badge + a["name"]
        put_entity(gy, int(a["x"]), label)

    obj_prefix = "·" if compact else "◇"
    for o in scene.get("objects") or []:
        gy = int(o["y"]) // k
        label = obj_prefix + (o.get("label") or "?")
        put_entity(gy, int(o["x"]), label)

    # 4. 组装输出行：抬头 + 上框（含门） + 内容行 + 下框（含门） + 简洁图例
    tl, hz, tr, vt, bl, br, dl, dr = BORDER_STYLES.get(theme["border"], BORDER_STYLES["single"])
    top_doors = [d["target"] for d in doors if d.get("edge") == "top"]
    bot_doors = [d["target"] for d in doors if d.get("edge") == "bottom"]

    # 抬头行：左侧地点与尺寸，右侧季节昼夜与主题名（窄屏自动精简）
    left_title = "%s·%s %d×%d" % (loc, cur, w, h)
    season_cn = atmo.get("season_label", "")
    period_cn = atmo.get("period_label", "")
    atmo_tag = "[%s·%s]" % (season_cn, period_cn) if (season_cn and period_cn) else ""
    theme_tag = scene["theme"].get("label") or theme["label"]
    box_w = colw + 2

    if not compact and atmo_tag:
        right_title = "%s %s" % (theme_tag, atmo_tag)
        if _dw(left_title) + _dw(right_title) + 2 <= box_w:
            gap = box_w - _dw(left_title) - _dw(right_title)
            header = left_title + " " * gap + right_title
        elif _dw(left_title) + _dw(atmo_tag) + 1 <= box_w:
            gap = box_w - _dw(left_title) - _dw(atmo_tag)
            header = left_title + " " * gap + atmo_tag
        else:
            header = _clip(left_title, width)
    elif atmo_tag and _dw(left_title) + _dw(atmo_tag) + 1 <= min(width, box_w):
        gap = min(width, box_w) - _dw(left_title) - _dw(atmo_tag)
        header = left_title + " " * gap + atmo_tag
    else:
        header = _clip(left_title, width)

    rows = [header]
    rows.append(_make_border_line(tl, hz, tr, colw, top_doors, dl, dr))

    def render_slots(slots):
        return "".join(ch for ch in slots if ch is not None)

    for y_idx in range(gh):
        layers = row_layers.get(y_idx)
        if layers is None:
            layers = [make_bg_row(y_idx)]
        for buf in layers:
            rows.append(vt + render_slots(buf[0]) + vt)

    rows.append(_make_border_line(bl, hz, br, colw, bot_doors, dl, dr))

    # 底部图例：紧凑清晰，保留缩格提示关键字（兼容测试与提示信息）
    extra_crowd = ("  另%d人在场" % hidden_npcs) if hidden_npcs > 0 else ""
    if compact:
        scale_txt = ("缩格%d×%d" % (k, k)) if k > 1 else "1:1"
        legend = "★你 ○人 %s物  %s%s" % (obj_prefix, scale_txt, extra_crowd)
    else:
        scale_txt = ("缩格 %d×%d" % (k, k)) if k > 1 else "未缩格"
        legend = "★你  ○醒着  ◌睡着  %s物件  %s门%s  %s%s" % (obj_prefix, dl, dr, scale_txt, extra_crowd)
    rows.append(_clip(legend, width))
    return rows
