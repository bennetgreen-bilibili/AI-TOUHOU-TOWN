/* Pyodide Web Worker：直接运行本地 ui.py + 核心引擎，原汁原味输出 ANSI 终端文本 */
/* global importScripts, loadPyodide */

let pyodide = null;
let ready = false;

const PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v0.27.4/full/";

function postProgress(pct, text) {
  self.postMessage({ type: "progress", pct, text });
}

self._jsSyncPost = function (url, payloadJson, apiKey, timeoutSec) {
  const xhr = new XMLHttpRequest();
  xhr.open("POST", url, false);
  xhr.setRequestHeader("Content-Type", "application/json");
  if (apiKey) {
    xhr.setRequestHeader("Authorization", "Bearer " + apiKey);
  }
  xhr.send(payloadJson);
  if (xhr.status >= 200 && xhr.status < 300) {
    return xhr.responseText;
  }
  throw new Error("HTTP " + xhr.status + ": " + (xhr.responseText || xhr.statusText).slice(0, 220));
};

async function initEngine() {
  if (ready) return;
  postProgress(15, "正在加载 Python 运行环境…");
  let base = PYODIDE_CDN;
  try {
    const probe = await fetch("./pyodide/pyodide.js", { method: "HEAD" });
    if (probe.ok) base = "./pyodide/";
  } catch (_) {}

  importScripts(base + "pyodide.js");
  postProgress(45, "正在初始化 Pyodide 内核…");
  pyodide = await loadPyodide({ indexURL: base });

  postProgress(75, "正在解压幻想乡世界数据…");
  const resp = await fetch("./py_bundle.zip");
  if (!resp.ok) throw new Error("无法加载 py_bundle.zip（HTTP " + resp.status + "）");
  const buf = new Uint8Array(await resp.arrayBuffer());
  pyodide.FS.writeFile("/py_bundle.zip", buf);

  await pyodide.runPythonAsync(`
import sys, os, io, json, time, zipfile
import js

os.makedirs("/app", exist_ok=True)
with zipfile.ZipFile("/py_bundle.zip", "r") as zf:
    zf.extractall("/app")

if "/app" not in sys.path:
    sys.path.insert(0, "/app")

import gm as gm_mod
import ui as ui_mod
import world as world_mod
from combat import duel as duel_mod
from core import economy as economy_mod
from core import effects as effects_mod
from core import encounters as encounters_mod
from core import events as events_mod
from core import groups as groups_mod
from core import homestead as homestead_mod
from core import routines as routines_mod
from core import situations as situations_mod
from core import traits as traits_mod
from core import ventures as ventures_mod
from sidequest import model as sidequest

def _bridge_post(url, payload, key="", timeout=90):
    raw = js._jsSyncPost(str(url), json.dumps(payload, ensure_ascii=False), str(key or ""), float(timeout or 90))
    return json.loads(raw)

gm_mod._post = _bridge_post

HELP_TEXT = """日常与探索：
  直接打字即可行动或对话（如「倒杯茶」「去人类村落」「跟魔理沙打招呼」），也可输入下方数字选项。
  /look           查看当前场景概要与 2D 地图（/map 仅看地图）
  /bag            查看背包物品
  /status         查看自身状态、名号与环境（/info [名字] 看任意角色资料）
  /rel            查看关系表与不睦记录
  /cal [季节|人]  查看 28 天四季日历、天象预报与角色日程
  /log            回看最近剧情记录
  /hint [目标]    询问下一步建议（不改变世界）

生活、经济与事件：
  /shop           逛当地商铺（编号买货、编号p收入背包、s出售背包）
  /job            接取或查看当地轻量零工
  /biz            经营产业（启用本行、照看、策略、升级、造势、居所设施）
  /group          查看所属团体财政
  /quest          查看支线，/battle [角色名] 发起符卡对决，/peace 调停
  /situation      查看发酵中的区域风波（简写 /sit）
  /encounter      查看幻想乡奇遇见闻录

系统与存档：
  /save [备注]    存手动档
  /load           浏览并读取存档
  /as 名字        切换扮演角色（如 /as 雾雨魔理沙）
  /api            打开顶部 API 配置弹窗
  /menu           返回标题画面
  /help           这份说明"""

class TermGame:
    def __init__(self, cols=80):
        self.cols = max(64, min(96, int(cols or 80)))
        self.ui = ui_mod.UI(plain=False)
        self.ui.color = True
        self.ui.W = max(64, min(96, self.cols - 2))
        self.ui.inner = self.ui.W - 2
        self.cfg_dict = {}
        self.cfg = self._make_cfg({})
        self.world = None
        self.host = None
        self.mode = "title"        # title / pick_actor / play / shop / shop_sell / biz / cal / duel / encounter / load
        self.ctx = {}
        self.saves = []            # [{id, kind, ts, clock, place, note, saveJson}]

    def set_cols(self, cols):
        self.cols = max(64, min(96, int(cols or 80)))
        self.ui.W = max(64, min(96, self.cols - 2))
        self.ui.inner = self.ui.W - 2

    def _make_cfg(self, d):
        d = d or {}
        model = (d.get("model") or "").strip()
        base = (d.get("base") or "").strip().rstrip("/")
        key = (d.get("key") or "").strip()
        no_ai = not (model and base)
        c = gm_mod.ModelCfg(base=base, key=key, model=model, local_model="", no_ai=no_ai)
        c.local_dead = True
        return c

    def set_cfg(self, d):
        self.cfg_dict = dict(d or {})
        self.cfg = self._make_cfg(self.cfg_dict)
        if self.host is not None:
            self.host.cfg = self.cfg

    def cfg_summary(self):
        if self.cfg.no_ai:
            return "纯规则离线模式（0 延迟；点击顶部「API 设置」可接入大模型）"
        return "大模型：%s @ %s（%s）" % (self.cfg.model, self.cfg.base, "密钥已设" if self.cfg.key else "未设密钥")

    def _capture(self, fn):
        buf = io.StringIO()
        old = sys.stdout
        sys.stdout = buf
        try:
            fn()
        finally:
            sys.stdout = old
        return buf.getvalue()

    def _auto_save_meta(self, note=""):
        if not self.world:
            return None
        w = self.world
        return {
            "kind": "auto",
            "ts": time.strftime("%m-%d %H:%M"),
            "clock": w.clock_text(),
            "place": "%s·%s" % (w.here_place(), w.here_sub()),
            "actor": w.player,
            "note": (note or "")[:24],
            "saveJson": json.dumps(w.d, ensure_ascii=False),
        }

    def render_title_screen(self, notice=""):
        self.mode = "title"
        entries = []
        for s in self.saves:
            entries.append({
                "kind": s.get("kind", "auto"),
                "ts": s.get("ts", ""),
                "clock": s.get("clock", ""),
                "place": s.get("place", ""),
                "note": s.get("note", ""),
                "file": str(s.get("id", "")),
            })
        lines = self.ui.render_title(
            entries=entries,
            cfg_summary=self.cfg_summary(),
            cfg_files=["浏览器本地存储"],
            notice=notice,
        )
        default_opt = "1" if entries else "2"
        out = "\n".join(lines) + "\n\n 请选择 [1-5，回车默认 %s]: " % default_opt
        return out

    def _actor_order(self):
        w = world_mod.World(seed=17)
        featured = ["博丽灵梦", "雾雨魔理沙", "八云紫", "蕾米莉亚·斯卡蕾特", "十六夜咲夜",
                    "东风谷早苗", "魂魄妖梦", "西行寺幽幽子", "蓬莱山辉夜", "藤原妹红", "射命丸文", "琪露诺"]
        order = [n for n in featured if n in w.d["actors"]]
        for n in sorted(w.d["actors"].keys()):
            if n not in order:
                order.append(n)
        return w, order

    def _render_actor_picker(self, page=0, kw=""):
        w, order = self._actor_order()
        if kw:
            q = kw.lower()
            order = [n for n in order if q in n.lower() or q in (w.d["actors"][n].get("identity") or "").lower()]
        per = 8
        pages = max(1, (len(order) + per - 1) // per)
        page = max(0, min(pages - 1, page))
        self.ctx = {"page": page, "kw": kw, "order": order}
        lines = [
            "",
            "  选择你要扮演的角色（共 %d 人，第 %d/%d 页）" % (len(order), page + 1, pages),
            "  输入编号或名字；n/p 翻页，/关键词 搜索，回车默认 博丽灵梦",
            "  " + "-" * 56,
        ]
        chunk = order[page * per:(page + 1) * per]
        for i, n in enumerate(chunk, page * per + 1):
            a = w.d["actors"][n]
            ident = a.get("identity") or ""
            persona = (a.get("persona") or "")[:44]
            lines.append("  %2d) %s  · %s" % (i, n, ident))
            if persona:
                lines.append("      %s" % persona)
        lines.append("\n 选人 [编号/名字 / n翻页 / p上页 / /搜索 / 回车默认灵梦]: ")
        return "\n".join(lines)

    def _start_world(self, actor="博丽灵梦", save_json=None):
        if save_json:
            with open("/tmp/term_load.json", "w", encoding="utf-8") as f:
                f.write(save_json)
            self.world = world_mod.World.load("/tmp/term_load.json")
        else:
            self.world = world_mod.World(seed=17)
            if actor and actor in self.world.d["actors"]:
                self.world.set_player(actor)
        self.host = gm_mod.GM(self.world, self.cfg)
        self.ui.hist = []
        self.mode = "play"
        self.ctx = {}
        def _emit():
            print("\n  你现在是 %s。" % self.world.player)
            print("  直接说话做事，或输入选项编号；/help 看全部指令。")
            self.ui.make_choices(self.world)
            self.ui.show_scene(self.world)
            self.ui.show_prompt(self.world)
        return self._capture(_emit)

    def _show_prompt_text(self):
        def _emit():
            self.ui.make_choices(self.world)
            self.ui.show_prompt(self.world)
        return self._capture(_emit)

    def _snapshot(self):
        w = self.world
        me = w.actor(w.player) or {}
        rels = {n: int(w._rel(w.player, n)) for n in w.actors_in(awake_only=False) if n != w.player}
        return {
            "body": int(me.get("body", 0)), "spirit": int(me.get("spirit", 60)),
            "mood": int(me.get("mood", 0)), "satiety": int(me.get("satiety", 0)),
            "drunk": int(me.get("drunk", 0)), "coins": int(me.get("coins", 0)),
            "place": me.get("place"), "sub": me.get("sub"), "rels": rels,
        }

    def _diffs(self, before):
        after = self._snapshot()
        diffs = []
        for k, zh in (("body", "体力"), ("spirit", "灵力"), ("mood", "心情"),
                      ("satiety", "饱食"), ("drunk", "醉意"), ("coins", "文")):
            d = after[k] - before[k]
            if d:
                diffs.append("%s %+d" % (zh, d))
        for n, v in after["rels"].items():
            if n in before["rels"] and v != before["rels"][n]:
                diffs.append("%s好感 %+d" % (n, v - before["rels"][n]))
        return diffs, after["place"] != before["place"], after["sub"] != before["sub"]

    def _render_shop(self):
        w = self.world
        items = economy_mod.shop_items(w)
        me = w.actor(w.player) or {}
        bag = w.items_of() or []
        self.ctx = {"items": items}
        lines = ["", "  %s 招牌商铺（派系声望 %+d · 持有 %s）：" % (
            effects_mod.region_of_place(w.here_place()), w.faction_standing(),
            economy_mod.format_coins(me.get("coins", 0)))]
        for i, it in enumerate(items, 1):
            eff = economy_mod.item_effect_summary(it)
            eff_s = ("｜%s" % eff) if eff else ""
            note = ("｜%s" % it["demand_note"]) if it.get("demand_note") else ""
            lines.append("   %2d) %s（%s｜余%d%s%s）" % (
                i, it["label"], economy_mod.format_coins(it["final_price"]),
                int(it.get("stock_left", 0)), eff_s, note))
        sell_hint = " / s 出售背包(%d件)" % len(bag) if bag else ""
        lines.append(" 商铺 [编号购买 / 编号p收入背包%s / 回车返回]: " % sell_hint)
        return "\n".join(lines)

    def _render_biz(self):
        w = self.world
        vs = ventures_mod.detail_lines(w)
        owned = ventures_mod.list_ventures(w)
        nat = ventures_mod.native_venture_spec(w, w.player)
        owned_names = {v.get("name") for v in owned}
        actions = []
        if owned:
            actions.append(("tend", "亲自照看产业（提升今日口碑与客流）"))
            actions.append(("strategy", "切换经营策略（薄利 / 常规 / 精品）"))
            actions.append(("toggle", "营业 / 歇业切换（歇业零扣费）"))
            actions.append(("upgrade", "升级产业规模"))
            actions.append(("event", "举办茶会 / 推广造势"))
        if nat["name"] not in owned_names and len(owned) < 2:
            actions.append(("native", "启用原著本行：%s（@%s · 启动 %s）" % (
                nat["name"], nat["place"], economy_mod.format_coins(nat["startup"]))))
        actions.append(("home", "购置居所永久设施"))
        self.ctx = {"actions": actions, "owned": owned}
        lines = [""] + ["  " + ln for ln in vs] + [""]
        for i, (_, lbl) in enumerate(actions, 1):
            lines.append("   %d) %s" % (i, lbl))
        lines.append(" 产业操作 [1-%d / 回车返回]: " % len(actions))
        return "\n".join(lines)

    def _render_cal(self, sk=None):
        w = self.world
        sk = sk or w.calendar()["season_key"]
        grid_lines, cal_data = routines_mod.render_month_calendar(w, season_key=sk)
        sched = routines_mod.describe_actor_schedule(w, w.player)
        self.ctx = {"sk": sk, "cal_data": cal_data}
        lines = [""] + ["  " + ln for ln in grid_lines]
        lines.append("\n  --- %s 的行动惯例时间表 ---" % w.player)
        for ln in sched or ["暂无特殊周期惯例，按日常作息自由活动。"]:
            lines.append("  " + ln)
        lines.append("\n 日历 [1-28查当日 / n下一季 / p上一季 / 回车返回]: ")
        return "\n".join(lines)

    def _render_duel(self):
        d = self.ctx["duel"]
        st = d.status_summary()
        stars = "★" * st.get("momentum", 0) + "☆" * max(0, 3 - st.get("momentum", 0))
        sp_tag = ("  ★『%s』" % st["enemy_spell"]) if st.get("spell_active") else ""
        lines = [
            "",
            "  " + "─" * 56,
            "  【第 %d/%d 合】%s 气血 %d/%d%s" % (
                st["round"], st["max_rounds"], st["enemy"], st["e_hp"], st["e_hp_max"], sp_tag),
            "  %s 气血 %d/%d　灵力 %d　势头 %s" % (
                st["player"], st["p_hp"], st["p_hp_max"], st["p_spirit"], stars),
        ]
        tg = st.get("telegraph")
        if isinstance(tg, dict):
            if tg.get("line"):
                lines.append("  ▸ " + tg["line"])
            if tg.get("label"):
                lines.append("    征兆：【%s】%s" % (tg["label"], tg.get("hint", "")))
        elif tg:
            lines.append("  ▸ 征兆：%s" % tg)
        lines.append("  " + "·" * 56)
        for o in st.get("options") or []:
            lines.append("    %s) %s" % (o["key"], o["label"]))
        lines.append("    （输入 1-4，或直接打一句话施展自由奇招；输入 退出 可收手）")
        lines.append(" 符卡对决 > ")
        return "\n".join(lines)

    def _render_load(self):
        if not self.saves:
            self.mode = "play" if self.world else "title"
            return "  还没有存档。\n" + (self._show_prompt_text() if self.world else self.render_title_screen())
        lines = ["", "  === 存档列表（1 号最新）==="]
        for i, s in enumerate(self.saves[:15], 1):
            tag = "[手动]" if s.get("kind") == "manual" else "[自动]"
            lines.append("  %2d) %s %s  %s  %s  %s" % (
                i, tag, s.get("ts", ""), s.get("clock", ""), s.get("place", ""), s.get("note", "")))
        lines.append(" 读档 [输入序号 / 回车取消]: ")
        return "\n".join(lines)

    def handle_input(self, raw_text):
        raw = (raw_text or "").strip()
        low = raw.lower()
        open_api_modal = False
        save_event = None
        clear_screen = False

        # ---------- 标题画面 ----------
        if self.mode == "title":
            if not raw:
                raw = "1" if self.saves else "2"
                low = raw
            if low == "1":
                if not self.saves:
                    return {"text": self.render_title_screen("还没有存档，请先选择「2. 新的开始」。"), "clear": True}
                return {"text": self._start_world(save_json=self.saves[0]["saveJson"]), "clear": True}
            if low in ("2", "new"):
                self.mode = "pick_actor"
                return {"text": self._render_actor_picker(0, ""), "clear": True}
            if low in ("3", "load"):
                self.mode = "load"
                return {"text": self._render_load(), "clear": False}
            if low in ("4", "api"):
                return {"text": self.render_title_screen("已打开模型配置窗口。"), "clear": True, "open_api": True}
            if low in ("5", "q", "quit"):
                return {"text": "\n  下次见。（刷新页面或输入 2 可重新开始）\n", "clear": False}
            return {"text": self.render_title_screen("请输入 1 到 5 之间的数字。"), "clear": True}

        # ---------- 选人界面 ----------
        if self.mode == "pick_actor":
            if not raw:
                out = self._start_world("博丽灵梦")
                return {"text": out, "clear": True, "auto_save": self._auto_save_meta("开局")}
            if low in ("0", "q", "back"):
                return {"text": self.render_title_screen(), "clear": True}
            if low == "n":
                return {"text": self._render_actor_picker(self.ctx["page"] + 1, self.ctx["kw"]), "clear": True}
            if low == "p":
                return {"text": self._render_actor_picker(self.ctx["page"] - 1, self.ctx["kw"]), "clear": True}
            if raw.startswith("/"):
                return {"text": self._render_actor_picker(0, raw[1:].strip()), "clear": True}
            order = self.ctx.get("order") or []
            picked = ""
            if raw.isdigit() and 1 <= int(raw) <= len(order):
                picked = order[int(raw) - 1]
            else:
                for n in order:
                    if raw == n or raw in n:
                        picked = n
                        break
            if not picked:
                return {"text": "  没找到「%s」，请重新输入编号或关键词。\n" % raw + self._render_actor_picker(self.ctx["page"], self.ctx["kw"]), "clear": False}
            out = self._start_world(picked)
            return {"text": out, "clear": True, "auto_save": self._auto_save_meta("开局")}

        # ---------- 读档菜单 ----------
        if self.mode == "load":
            if not raw or low in ("0", "q"):
                self.mode = "play" if self.world else "title"
                return {"text": "  已取消读档。\n" + (self._show_prompt_text() if self.world else self.render_title_screen()), "clear": not bool(self.world)}
            if raw.isdigit() and 1 <= int(raw) <= len(self.saves):
                s = self.saves[int(raw) - 1]
                out = self._start_world(save_json=s["saveJson"])
                return {"text": "  已读档：%s\n" % s.get("ts", "") + out, "clear": True}
            return {"text": "  请输入有效序号，或回车取消。\n" + self._render_load(), "clear": False}

        # ---------- 奇遇选择 ----------
        if self.mode == "encounter":
            enc = self.ctx["enc"]
            self.mode = "play"
            w = self.world
            if raw.isdigit() and 1 <= int(raw) <= len(enc.get("choices") or []):
                before = self._snapshot()
                _, msg = encounters_mod.resolve_encounter(w, enc, int(raw) - 1)
                diffs, _, _ = self._diffs(before)
                txt = "\n  " + msg + (("\n  ▸ " + "  │  ".join(diffs)) if diffs else "") + "\n"
            else:
                txt = "\n  你一时没拿定主意，便顺路走开了。\n"
            return {"text": txt + self._show_prompt_text(), "auto_save": self._auto_save_meta("奇遇")}

        # ---------- 符卡对决 ----------
        if self.mode == "duel":
            d = self.ctx["duel"]
            r = self.ctx["resolved"]
            opts = d.options()
            key_map = {"1": "graze", "2": "spell", "3": "guard"}
            if raw in key_map:
                act, free = key_map[raw], ""
            elif raw == "4":
                act, free = opts[3]["action"], ""
            elif low in ("quit", "escape", "退出", "撤退", "认输", "0"):
                act, free = "quit", ""
            else:
                act, free = "free", raw
            out = d.step(act, free_text=free, ai_judge=lambda st, t: gm_mod.judge_duel_move(self.cfg, st, t))
            txt = "\n" + "\n".join("  " + ln for ln in out["lines"]) + "\n"
            if out["finished"]:
                self.mode = "play"
                settle_lines = sidequest.settle(self.world, r, out["result"])
                if out["result"].get("outcome") in ("won", "lost", "timeout"):
                    self.world.advance(12)
                txt += "  " + "─" * 56 + "\n" + "\n".join("  " + ln for ln in settle_lines) + "\n"
                return {"text": txt + self._show_prompt_text(), "auto_save": self._auto_save_meta("符卡对决")}
            return {"text": txt + self._render_duel()}

        # ---------- 商铺交互 ----------
        if self.mode == "shop":
            if not raw or low in ("0", "q"):
                self.mode = "play"
                return {"text": self._show_prompt_text()}
            if low in ("s", "sell", "卖"):
                bag = self.world.items_of() or []
                if not bag:
                    return {"text": "  身上空着手，没有可卖的东西。\n" + self._render_shop()}
                self.mode = "shop_sell"
                self.ctx["bag"] = bag
                lines = ["\n  出售背包物品（当地行情）："]
                for idx_b, it in enumerate(bag, 1):
                    q = economy_mod.sell_quote(self.world, it)
                    star = "★跨区溢价 " if q.get("cross_region") else ""
                    lines.append("   %2d) %s → %s（%s%s）" % (
                        idx_b, it.get("label"), economy_mod.format_coins(q["price"]), star, q.get("reason") or ""))
                lines.append(" 出售编号 [1-%d / 回车返回]: " % len(bag))
                return {"text": "\n".join(lines)}
            pack = low.endswith("p") and low[:-1].strip().isdigit()
            tok = low[:-1].strip() if pack else raw
            items = self.ctx.get("items") or []
            item_q = items[int(tok) - 1]["label"] if (tok.isdigit() and 1 <= int(tok) <= len(items)) else tok
            ok_b, msg_b, _ = economy_mod.buy_item(self.world, item_q, consume_now=(False if pack else None))
            return {"text": "  " + msg_b + "\n" + self._render_shop(),
                    "auto_save": self._auto_save_meta("购物") if ok_b else None}

        if self.mode == "shop_sell":
            self.mode = "shop"
            if not raw or low in ("0", "q"):
                return {"text": self._render_shop()}
            bag = self.ctx.get("bag") or []
            lbl = bag[int(raw) - 1].get("label") if (raw.isdigit() and 1 <= int(raw) <= len(bag)) else raw
            ok_s, msg_s, _ = economy_mod.sell_item(self.world, lbl)
            return {"text": "  " + msg_s + "\n" + self._render_shop(),
                    "auto_save": self._auto_save_meta("出售") if ok_s else None}

        # ---------- 产业交互 ----------
        if self.mode == "biz":
            if not raw or low in ("0", "q"):
                self.mode = "play"
                return {"text": self._show_prompt_text()}
            actions = self.ctx.get("actions") or []
            if not raw.isdigit() or not (1 <= int(raw) <= len(actions)):
                return {"text": "  请输入 1-%d 之间的编号。\n" % len(actions) + self._render_biz()}
            code = actions[int(raw) - 1][0]
            owned = self.ctx.get("owned") or []
            vname = owned[0]["name"] if owned else ""
            ok_v, msg_v = False, ""
            if code == "native":
                gid, _, role = groups_mod.group_of_actor(self.world, self.world.player)
                ok_v, msg_v, _ = ventures_mod.open_native_venture(self.world, group_id=(gid if role == "leader" else None))
            elif code == "tend":
                ok_v, msg_v = ventures_mod.tend_venture(self.world, vname)
            elif code == "toggle":
                ok_v, msg_v = ventures_mod.toggle_venture(self.world, vname)
            elif code == "upgrade":
                ok_v, msg_v = ventures_mod.upgrade_venture(self.world, vname)
            elif code == "event":
                ok_v, msg_v = ventures_mod.host_promo_event(self.world, vname)
            elif code == "strategy":
                cur_st = owned[0].get("strategy", "standard") if owned else "standard"
                nxt = {"budget": "standard", "standard": "premium", "premium": "budget"}.get(cur_st, "standard")
                ok_v, msg_v = ventures_mod.set_venture_strategy(self.world, nxt, query=vname)
            elif code == "home":
                owned_h = set(self.world.d.get("home_upgrades") or [])
                avail = [u["label"] for k, u in ventures_mod.HOME_UPGRADES.items() if k not in owned_h]
                if avail:
                    ok_v, msg_v = ventures_mod.buy_home_upgrade(self.world, avail[0])
                else:
                    msg_v = "所有居所设施都已购齐。"
            return {"text": "  " + msg_v + "\n" + self._render_biz(),
                    "auto_save": self._auto_save_meta("产业") if ok_v else None}

        # ---------- 日历交互 ----------
        if self.mode == "cal":
            if not raw or low in ("0", "q"):
                self.mode = "play"
                return {"text": self._show_prompt_text()}
            sks = ["spring", "summer", "autumn", "winter"]
            cur_sk = self.ctx["sk"]
            if low in ("n", "next"):
                return {"text": self._render_cal(sks[(sks.index(cur_sk) + 1) % 4])}
            if low in ("p", "prev"):
                return {"text": self._render_cal(sks[(sks.index(cur_sk) - 1) % 4])}
            if raw.isdigit() and 1 <= int(raw) <= 28:
                cd = self.ctx["cal_data"]
                d = cd["days"][int(raw) - 1]
                lines = ["\n  【第%d年 %s%d日 %s】天象：%s · %s" % (
                    cd["year"], cd["season"], d["dom"], d["weekday_cn"], d["weather"], d["moon"])]
                for ev in d["events"] or ["暂无固定节庆或周期约定，可自由安排行程。"]:
                    lines.append("    · " + ev)
                lines.append("\n 日历 [1-28查当日 / n下一季 / p上一季 / 回车返回]: ")
                return {"text": "\n".join(lines)}
            return {"text": "  请输入 1-28 查某日详情，n/p 翻季，或回车返回。\n 日历 > "}

        # ---------- 主游戏循环 ----------
        w = self.world
        if not raw:
            return {"text": self._show_prompt_text()}

        # 数字快捷选项
        if raw.isdigit() and self.ui.choices:
            k = int(raw)
            if 1 <= k <= len(self.ui.choices):
                raw = self.ui.choices[k - 1][1]
                low = raw.lower()

        # 指令处理
        if raw.startswith("/"):
            parts = raw.split(None, 1)
            c = parts[0].lower()
            rest = parts[1].strip() if len(parts) > 1 else ""
            if c in ("/help", "/?"):
                return {"text": "\n" + HELP_TEXT + "\n" + self._show_prompt_text()}
            if c in ("/menu", "/quit", "/exit"):
                return {"text": self.render_title_screen(), "clear": True}
            if c == "/api":
                return {"text": "  已打开模型配置窗口。\n" + self._show_prompt_text(), "open_api": True}
            if c == "/look":
                out = self._capture(lambda: (self.ui.show_scene(w), self.ui.show_map(w)))
                return {"text": out + self._show_prompt_text()}
            if c in ("/map", "/地图"):
                out = self._capture(lambda: self.ui.show_map(w))
                return {"text": out + self._show_prompt_text()}
            if c in ("/bag", "/道具"):
                out = self._capture(lambda: self.ui.show_bag(w))
                return {"text": out + self._show_prompt_text()}
            if c in ("/rel", "/关系"):
                out = self._capture(lambda: self.ui.show_relations(w))
                return {"text": out + self._show_prompt_text()}
            if c in ("/info", "/资料"):
                out = self._capture(lambda: self.ui.show_info(w, rest))
                return {"text": out + self._show_prompt_text()}
            if c in ("/log", "/回顾"):
                out = self._capture(lambda: self.ui.show_history())
                return {"text": out + self._show_prompt_text()}
            if c == "/status":
                me = w.actor(w.player) or {}
                cal = w.calendar()
                wth = w.weather()
                lines = [
                    "\n  %s　体力%d 灵力%d 心情%+d 醉意%d 饱食%d 文%d" % (
                        w.player, me.get("body", 0), me.get("spirit", 60), me.get("mood", 0),
                        me.get("drunk", 0), me.get("satiety", 0), me.get("coins", 0)),
                    "  %s·%s　%s　%s·%s" % (w.here_place(), w.here_sub(), w.clock_text(), wth.get("label", ""), cal.get("moon", "")),
                    "  身份：%s　能力：%s" % (me.get("identity", ""), me.get("ability", "")),
                ]
                if me.get("spells"):
                    lines.append("  符卡：%s" % "、".join(me["spells"][:4]))
                trs = traits_mod.trait_labels(w)
                if trs:
                    lines.append("  名号：%s" % "、".join(trs))
                return {"text": "\n".join(lines) + "\n" + self._show_prompt_text()}
            if c in ("/cal", "/calendar", "/日历", "/历法", "/日程"):
                self.mode = "cal"
                return {"text": self._render_cal()}
            if c in ("/shop", "/商铺", "/商店"):
                self.mode = "shop"
                return {"text": self._render_shop()}
            if c in ("/biz", "/产业"):
                self.mode = "biz"
                return {"text": self._render_biz()}
            if c in ("/job", "/零工"):
                ok_j, msg_j, _ = economy_mod.do_odd_job(w, rest)
                extra = "\n".join("  · " + ln for ln in list(w.narration))
                w.narration.clear()
                return {"text": "\n  " + msg_j + (("\n" + extra) if extra else "") + "\n" + self._show_prompt_text(),
                        "auto_save": self._auto_save_meta("零工") if ok_j else None}
            if c in ("/group", "/团体"):
                lines = ["\n"] + ["  " + ln for ln in groups_mod.detail_lines(w)]
                return {"text": "\n".join(lines) + "\n" + self._show_prompt_text()}
            if c in ("/situation", "/sit", "/态势"):
                lines = ["\n"] + ["  " + ln for ln in situations_mod.detail_lines(w)]
                return {"text": "\n".join(lines) + "\n" + self._show_prompt_text()}
            if c in ("/encounter", "/enc", "/奇遇"):
                rec = [f.get("text") for f in (w.d.get("facts") or []) if f.get("kind") == "encounter"][-8:]
                lines = ["\n  ── 幻想乡奇遇见闻录 ──"]
                lines.extend(["  · " + x for x in reversed(rec)] if rec else ["  眼下还未撞见什么稀奇事；多在各处走动，机缘自会找上门。"])
                return {"text": "\n".join(lines) + "\n" + self._show_prompt_text()}
            if c in ("/quest", "/quests", "/支线"):
                active = [sidequest.resolve(t, w) for t in sidequest.load() if sidequest.is_active(w, t)]
                lines = ["\n  === 进行中的支线 ==="]
                if active:
                    for r0 in active:
                        lines.append("  · %s（@%s · 对手：%s）" % (r0.get("title"), r0.get("place"), r0.get("enemy")))
                else:
                    lines.append("  眼下暂无已触发的支线风波；/battle 在场角色名 可随时邀约切磋。")
                return {"text": "\n".join(lines) + "\n" + self._show_prompt_text()}
            if c in ("/battle", "/duel", "/fight"):
                tpl = None
                if rest:
                    cand = sidequest.find(w, rest)
                    if cand is not None and sidequest.is_active(w, cand):
                        tpl = cand
                    else:
                        tpl = sidequest.make_spar_template(w, rest) or cand
                else:
                    loc_q = sidequest.at_place(w)
                    tpl = loc_q[0] if loc_q else None
                if tpl is None:
                    return {"text": "  这里没有可打的支线（或该角色不在场）；可用 /battle 在场角色名 即兴切磋。\n" + self._show_prompt_text()}
                if not tpl.get("_impromptu") and not sidequest.is_active(w, tpl):
                    r_pre = sidequest.resolve(tpl, w)
                    return {"text": "  「%s」眼下尚未发生，不能凭空开打。\n" % r_pre.get("title") + self._show_prompt_text()}
                r = sidequest.resolve(tpl, w)
                spec = sidequest.build_spec(r, w)
                d = duel_mod.SpellDuel(spec, world=w, seed=int(spec.get("seed", 17)))
                self.mode = "duel"
                self.ctx = {"duel": d, "resolved": r}
                intro = "\n  【%s】\n  %s\n  %s\n" % (r.get("title", "符卡切磋"), r.get("reason", ""), r.get("intro", ""))
                return {"text": intro + self._render_duel()}
            if c == "/as":
                name = w._actor_name(rest) if rest else ""
                if not name or not w.actor(name):
                    return {"text": "  没有「%s」这个人。\n" % rest + self._show_prompt_text()}
                w.set_player(name)
                a = w.actor(name)
                self.ui.hist = []
                out = "  已切换扮演：%s（%s·%s）\n" % (name, a.get("place", ""), a.get("sub", ""))
                out += self._capture(lambda: (self.ui.show_scene(w), self.ui.show_prompt(w)))
                return {"text": out, "auto_save": self._auto_save_meta("换人:" + name)}
            if c == "/save":
                meta = self._auto_save_meta(rest or "手动存档")
                meta["kind"] = "manual"
                return {"text": "  已存入手动档：%s\n" % meta["note"] + self._show_prompt_text(), "manual_save": meta}
            if c == "/load":
                self.mode = "load"
                return {"text": self._render_load()}
            if c in ("/hint", "/提示"):
                adv, src, _ = gm_mod.hint(w, self.cfg, rest)
                lines = ["\n  【提示】（%s）" % src] + ["   %d. %s" % (i, a) for i, a in enumerate(adv, 1)]
                return {"text": "\n".join(lines) + "\n" + self._show_prompt_text()}
            return {"text": "  未知指令「%s」，输入 /help 查看全部指令。\n" % c + self._show_prompt_text()}

        # 常规回合
        t0 = time.time()
        before = self._snapshot()
        w.narration.clear()
        out = self.host.turn(raw)
        mins = max(1, min(480, int(out.get("minutes") or 5)))
        rejects = []
        for ch in out.get("changes") or []:
            err = w.apply(ch, from_gm=True)
            if err:
                rejects.append(err)
        w.advance(mins)
        ambient = list(w.narration)
        w.narration.clear()
        rumor = ""
        for who in w.actors_in(awake_only=True):
            if who != w.player:
                rumor = w.rumor_on_meet(who, cooldown=15)
                if rumor:
                    break
        diffs, moved_place, moved_sub = self._diffs(before)
        elapsed = time.time() - t0
        clock = "%02d:%02d" % (w.fmt()[1], w.fmt()[2])
        narr = (out.get("narration") or "").strip()
        if narr:
            self.ui.push(clock, narr)

        def _emit_turn():
            print("  › " + raw)
            self.ui.show_turn(clock=clock, mins=mins, narration=narr, ambient=ambient,
                              rumor=rumor, diffs=diffs, rejects=rejects, elapsed=elapsed)
            if moved_place or moved_sub:
                self.ui.show_scene(w, same_place=(not moved_place))

        txt = self._capture(_emit_turn)

        # 随机奇遇
        enc = encounters_mod.trigger_encounter(w)
        if enc:
            self.mode = "encounter"
            self.ctx = {"enc": enc}
            lines = ["\n  ══【奇遇·%s】══" % enc.get("title", ""), "  " + enc.get("desc", ""), ""]
            for i, ch in enumerate(enc.get("choices") or [], 1):
                lines.append("   %d) %s" % (i, ch.get("label", "")))
            lines.append("   0) 装作没看见走开（回车跳过）")
            lines.append(" 你的选择 [1-%d / 回车跳过]: " % len(enc.get("choices") or []))
            return {"text": txt + "\n".join(lines), "auto_save": self._auto_save_meta(raw)}

        return {"text": txt + self._show_prompt_text(), "auto_save": self._auto_save_meta(raw)}

_GAME = TermGame(80)

def api_boot(cols, cfg_json, saves_json):
    _GAME.set_cols(cols)
    _GAME.set_cfg(json.loads(cfg_json or "{}"))
    _GAME.saves = json.loads(saves_json or "[]")
    return json.dumps({"text": _GAME.render_title_screen(), "clear": True}, ensure_ascii=False)

def api_input(text, saves_json):
    _GAME.saves = json.loads(saves_json or "[]")
    res = _GAME.handle_input(text)
    return json.dumps(res, ensure_ascii=False)

def api_set_cfg(cfg_json):
    _GAME.set_cfg(json.loads(cfg_json or "{}"))
    return json.dumps({"ok": True, "summary": _GAME.cfg_summary()}, ensure_ascii=False)

def api_test_cfg(cfg_json):
    c = _GAME._make_cfg(json.loads(cfg_json or "{}"))
    if c.no_ai:
        return json.dumps({"ok": True, "msg": "纯规则离线模式（0 延迟，无需联网）"}, ensure_ascii=False)
    ok, msg = gm_mod.ping(c)
    return json.dumps({"ok": bool(ok), "msg": str(msg)}, ensure_ascii=False)
`);

  postProgress(100, "博丽大结界已就绪！");
  ready = true;
}

self.onmessage = async (ev) => {
  const { id, action, payload } = ev.data || {};
  try {
    if (action === "boot") {
      await initEngine();
      const out = pyodide.globals.get("api_boot")(
        payload.cols || 80,
        JSON.stringify(payload.cfg || {}),
        JSON.stringify(payload.saves || [])
      );
      self.postMessage({ id, ok: true, data: JSON.parse(out) });
      return;
    }
    if (!ready) await initEngine();
    let out = "{}";
    if (action === "input") {
      out = pyodide.globals.get("api_input")(payload.text || "", JSON.stringify(payload.saves || []));
    } else if (action === "setCfg") {
      out = pyodide.globals.get("api_set_cfg")(JSON.stringify(payload.cfg || {}));
    } else if (action === "testCfg") {
      out = pyodide.globals.get("api_test_cfg")(JSON.stringify(payload.cfg || {}));
    }
    self.postMessage({ id, ok: true, data: JSON.parse(out) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err) });
  }
};
