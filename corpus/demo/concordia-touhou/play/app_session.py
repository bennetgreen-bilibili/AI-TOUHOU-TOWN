# -*- coding: utf-8 -*-
"""play/app_session.py —— 与 UI 完全解耦的游戏会话门面（桌面终端 / 手机 Web / 原生 App 共用）。

设计要点：
- 零 print / 零 input / 零终端或 pygame 依赖；
- step(text) 接收玩家输入（自然语言、数字快捷项或 /指令），返回纯数据结果 + 最新 view()；
- 触发战斗时返回 battle_spec（不直接弹窗），由前端（pygame 或手机 HTML5 Canvas）跑完后
  调用 finish_battle(result) 写回世界与推进时间。
"""

import gm as gm_mod
import world as world_mod
from combat import duel as duel_mod
from core import routines as routines_mod
from core import effects as effects_mod
from core import economy as economy_mod
from core import ventures as ventures_mod
from core import groups as groups_mod
from core import homestead as homestead_mod
from core import situations as situations_mod
from core import traits as traits_mod
from core._shared import item_is_consumable, item_usage_tag, item_world_cd_left
from sidequest import model as sidequest

ITEM_KIND_LABELS = {
    "tool": "器具", "food": "吃食", "drink": "饮品", "misc": "杂物",
    "book": "书卷", "weapon": "兵刃", "key": "信物", "thing": "物件",
    "paper": "符纸", "herb": "药草", "tea": "茶品", "sake": "酒水",
    "charm": "御守", "material": "素材",
}


class GameSession(object):
    """无头游戏会话：统一承接状态读取、回合推进、指令查询与战斗闭环。"""

    def __init__(self, world=None, cfg=None, seed=17):
        self.world = world if world is not None else world_mod.World(seed=seed)
        self.cfg = cfg if cfg is not None else gm_mod.ModelCfg(no_ai=True)
        self.gm = gm_mod.GM(self.world, self.cfg)
        self.logs = []
        self.pending_battle = None
        self.active_duel = None

    @classmethod
    def load(cls, path, cfg=None):
        w = world_mod.World.load(path)
        return cls(world=w, cfg=cfg)

    def save(self, path):
        self.world.save(path)

    # ------------------------------------------------------------------ 日志与快捷项
    def _push(self, text):
        if not text:
            return
        hh, mm = self.world.fmt()[1], self.world.fmt()[2]
        self.logs.append({"clock": "%02d:%02d" % (hh, mm), "text": str(text)})
        if len(self.logs) > 80:
            del self.logs[:-80]

    def _choices(self):
        w = self.world
        me = w.actor(w.player) or {}
        out = []
        # 1. 临近/当下约定赶场
        m = w.minutes % 1440
        for seg in routines_mod.day_commitments(w, w.player, w.minutes):
            if seg["key"] in (w.d.get("routine_log") or {}):
                continue
            if seg["place"] != me.get("place") and (
                    (seg["start"] <= m < seg["end"]) or (0 < seg["start"] - m <= 180)):
                out.append({"label": "赶约：去%s" % seg["place"], "input": "去%s" % seg["place"]})
                break
        # 2. 本地可打支线
        local_qs = sidequest.at_place(w)
        if local_qs:
            r0 = sidequest.resolve(local_qs[0], w)
            out.append({"label": "支线：%s" % r0["title"], "input": "/battle %s" % r0["id"]})
        # 3. 同房角色搭话
        here = [n for n in w.actors_in(awake_only=True) if n != w.player]
        here.sort(key=lambda n: w._rel(w.player, n), reverse=True)
        for n in here[:2]:
            out.append({"label": "和%s说话" % n, "input": "跟%s搭话" % n})
        # 4. 邻近地点
        for place, mins in w.neighbors()[:2]:
            out.append({"label": "去%s(%d分)" % (place, mins), "input": "去%s" % place})
        out.append({"label": "看看周围", "input": "看看周围"})
        return out[:6]

    # ------------------------------------------------------------------ ViewModel（纯 JSON）
    def view(self):
        """导出前端渲染所需的完整纯数据快照（可直接 json.dumps 下发给手机/Web）。"""
        w = self.world
        me = w.actor(w.player) or {}
        cal = w.calendar()
        bag = [{
            "label": it.get("label"),
            "kind": it.get("kind") or "misc",
            "kind_label": ITEM_KIND_LABELS.get(it.get("kind") or "", "杂物"),
            "consumable": item_is_consumable(it),
            "usage_tag": item_usage_tag(it),
            "cooldown_left": item_world_cd_left(it, w.minutes),
            "state": dict(it.get("state") or {}),
        } for it in (w.items_of() or [])]

        here_actors = []
        for n in w.actors_in(awake_only=False):
            if n == w.player:
                continue
            a = w.actor(n) or {}
            rel_info = w.relation(w.player, n)
            v = rel_info["affinity"]
            here_actors.append({
                "name": n,
                "awake": bool(a.get("awake", True)),
                "rel": v,
                "trust": rel_info["trust"],
                "rel_bond": rel_info.get("bond") or "",
                "rel_tags": [t.get("label") for t in (rel_info.get("tags") or []) if t.get("label")],
                "rel_label": w.rel_display(w.player, n),
            })

        local_quests = []
        for t in sidequest.at_place(w):
            r = sidequest.resolve(t, w)
            local_quests.append({
                "id": r["id"], "title": r["title"], "scale": r["scale"],
                "role": r["role"], "enemy": r["enemy"], "place": r["place"],
                "summary": sidequest.summary(r, w),
                "relation_hint": r.get("relation_hint") or "",
                "non_combat": sidequest.non_combat_options(w, r),
            })

        return {
            "clock": cal,
            "clock_text": w.clock_text(),
            "weather": w.weather(),
            "situations": situations_mod.active_situations(w),
            "player": {
                "name": w.player,
                "identity": me.get("identity") or "",
                "ability": me.get("ability") or "",
                "body": int(me.get("body", 0) or 0),
                "spirit": int(me.get("spirit", 60) or 0),
                "mood": int(me.get("mood", 0) or 0),
                "drunk": int(me.get("drunk", 0) or 0),
                "satiety": int(me.get("satiety", 0) or 0),
                "coins": int(me.get("coins", 0) or 0),
                "coins_text": economy_mod.format_coins(me.get("coins", 0)),
                "cost_tier": economy_mod.actor_cost_tier(w.player, me)[0],
                "spells": list(me.get("spells") or []),
                "bag": bag,
                "traits": traits_mod.evaluate_traits(w),
                "ventures": ventures_mod.list_ventures(w),
                "group": groups_mod.group_of_actor(w, w.player)[1],
                "buffs": [{"id": b.get("id"), "label": b.get("label")}
                          for b in effects_mod.active_buffs(me, w.minutes)],
            },
            "location": {
                "place": w.here_place(),
                "sub": w.here_sub(),
                "region": effects_mod.region_of_place(w.here_place()),
                "region_state": w.region_state(),
                "faction_standing": w.faction_standing(),
                "atmosphere": effects_mod.region_atmosphere_hints(w, w.here_place()),
                "shop": [{"id": it["id"], "label": it["label"], "price": it["final_price"],
                          "kind": it["kind"], "stock_left": it.get("stock_left", 0)}
                         for it in economy_mod.shop_items(w)],
                "odd_jobs": economy_mod.list_odd_jobs(w),
                "subs": list(w.subs()),
                "neighbors": [{"place": p, "minutes": m} for p, m in w.neighbors()[:6]],
            },
            "scene": w.scene_data(),
            "actors_here": here_actors,
            "objects_here": [w.object_view(o) for o in w.objects_in()],
            "commitments": routines_mod.player_commitment_hints(w),
            "quests_here": local_quests,
            "choices": self._choices(),
            "flags": dict(w.d.get("flags") or {}),
            "logs": list(self.logs[-12:]),
            "pending_battle": self.pending_battle["spec"] if self.pending_battle else None,
            "active_duel": self.active_duel["duel"].status_summary() if self.active_duel else None,
        }

    # ------------------------------------------------------------------ 统一交互入口
    def step(self, raw_input):
        """处理一次玩家输入（支持数字选项、/指令与自由文本），返回纯数据响应字典。"""
        text = (raw_input or "").strip()
        if not text:
            return {"ok": True, "kind": "noop", "messages": [], "battle_spec": None, "view": self.view()}

        if self.active_duel is not None:
            return self._step_duel(text)

        if text.isdigit():
            cs = self._choices()
            idx = int(text) - 1
            if 0 <= idx < len(cs):
                text = cs[idx]["input"]
            else:
                return {"ok": False, "kind": "error", "messages": ["没有这个编号选项。"],
                        "battle_spec": None, "view": self.view()}

        if text.startswith("/"):
            return self._handle_cmd(text)
        return self._handle_turn(text)

    def _handle_cmd(self, line):
        w = self.world
        parts = line.split(None, 1)
        c = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""

        if c in ("/status", "/状态"):
            me = w.actor(w.player) or {}
            cal = w.calendar()
            wth = w.weather() if hasattr(w, "weather") else {}
            wth_lbl = wth.get("label") or ""
            moon_lbl = cal.get("moon") or ""
            env_s = ("　%s·%s" % (wth_lbl, moon_lbl)) if (wth_lbl or moon_lbl) else ""
            msgs = [
                "%s　体力%d 灵力%d 心情%+d 醉意%d 饱食%d 文%d" % (
                    w.player, me.get("body", 0), me.get("spirit", 60), me.get("mood", 0),
                    me.get("drunk", 0), me.get("satiety", 0), me.get("coins", 0)),
                "%s·%s　%s%s" % (w.here_place(), w.here_sub(), w.clock_text(), env_s),
            ]
            ident = me.get("identity") or ""
            ab = me.get("ability") or ""
            if ident or ab:
                msgs.append("身份：%s%s" % (ident, "　能力：" + ab if ab else ""))
            sp = me.get("spells") or []
            if sp:
                msgs.append("符卡：%s" % "、".join(sp[:4]))
            trs = traits_mod.trait_labels(w)
            if trs:
                msgs.append("名号：%s" % "、".join(trs))
            return {"ok": True, "kind": "status", "messages": msgs,
                    "battle_spec": None, "view": self.view()}

        if c in ("/quest", "/quests", "/支线"):
            items = sidequest.list_all(w, active_only=True)
            msgs = ["%s｜%s（@%s，对手：%s）" % (
                sidequest.SCALE_LABELS.get(r["scale"], "支线"), r["title"], r["place"], r["enemy"])
                for r in items] or ["眼下暂无已触发的支线风波；多在幻想乡走动、留意风闻与区域态势，机缘到时自会触发。"]
            return {"ok": True, "kind": "quest_list", "messages": msgs,
                    "data": items, "battle_spec": None, "view": self.view()}

        if c in ("/cal", "/calendar", "/历法", "/日程", "/日历"):
            season_alias = {"春": "spring", "夏": "summer", "秋": "autumn", "冬": "winter",
                            "spring": "spring", "summer": "summer", "autumn": "autumn", "winter": "winter"}
            cal = w.calendar()
            view_sk = cal["season_key"]
            target = w.player
            if rest:
                if rest.strip().lower() in season_alias:
                    view_sk = season_alias[rest.strip().lower()]
                else:
                    target = w._actor_name(rest)
                    if not target or not w.actor(target):
                        return {"ok": False, "kind": "error", "messages": ["没有「%s」这个人。" % rest],
                                "battle_spec": None, "view": self.view()}
            month_grid = routines_mod.build_month_calendar(w, actor_name=target, season_key=view_sk)
            sched = routines_mod.describe_actor_schedule(w, target)
            fests = month_grid["festivals"]
            msgs = ["当前：%s" % w.clock_text()] + (["本季节庆：" + "；".join(fests)] if fests else []) + sched
            return {"ok": True, "kind": "calendar", "messages": msgs,
                    "data": {"calendar": cal, "festivals": fests, "schedule": sched, "month_grid": month_grid},
                    "battle_spec": None, "view": self.view()}

        if c == "/as":
            name = w._actor_name(rest) if rest else ""
            if not name or not w.actor(name):
                return {"ok": False, "kind": "error", "messages": ["没有「%s」这个人。" % rest],
                        "battle_spec": None, "view": self.view()}
            w.set_player(name)
            self._push("（现在扮演：%s）" % name)
            return {"ok": True, "kind": "switch_actor", "messages": ["已切换扮演：%s" % name],
                    "battle_spec": None, "view": self.view()}

        if c in ("/hint", "/提示", "/advice"):
            adv, src, _ = gm_mod.hint(w, self.cfg, rest, fake=self.cfg.fake)
            return {"ok": True, "kind": "hint", "messages": adv, "source": src,
                    "battle_spec": None, "view": self.view()}

        if c in ("/side", "/站队"):
            sp = rest.split() if rest else []
            if len(sp) < 2:
                return {"ok": False, "kind": "side", "messages": ["用法：/side <支线ID或标题> <giver|enemy>"],
                        "battle_spec": None, "view": self.view()}
            tpl = sidequest.find(w, sp[0])
            ok_sd, msg_sd = sidequest.choose_side(w, tpl, sp[1])
            if ok_sd:
                self._push(msg_sd)
            return {"ok": ok_sd, "kind": "side", "messages": [msg_sd],
                    "battle_spec": None, "view": self.view()}

        if c in ("/battle", "/duel", "/fight"):
            force_here = "--here" in rest
            use_stg = "--stg" in rest
            side_arg = None
            clean_toks = []
            toks_b = rest.split()
            i = 0
            while i < len(toks_b):
                tk = toks_b[i]
                if tk in ("--here", "--stg"):
                    i += 1
                    continue
                if tk == "--side" and i + 1 < len(toks_b):
                    side_arg = toks_b[i + 1]
                    i += 2
                    continue
                clean_toks.append(tk)
                i += 1
            key = " ".join(clean_toks).strip()
            tpl = None
            if key:
                cand_tpl = sidequest.find(w, key)
                if cand_tpl is not None and sidequest.is_active(w, cand_tpl):
                    tpl = cand_tpl
                else:
                    spar_tpl = sidequest.make_spar_template(w, key)
                    if spar_tpl is not None:
                        tpl = spar_tpl
                    elif cand_tpl is not None:
                        tpl = cand_tpl
            else:
                cand = sidequest.at_place(w)
                tpl = cand[0] if cand else None
            if tpl is None:
                return {"ok": False, "kind": "battle_unavailable",
                        "messages": ["这里没有可打的支线（或该角色不在场）；用 /quest 查看全部支线，或 /battle 在场角色名 即兴切磋。"],
                        "battle_spec": None, "view": self.view()}
            if side_arg is not None and not tpl.get("_impromptu"):
                ok_sd, msg_sd = sidequest.choose_side(w, tpl, side_arg)
                if not ok_sd:
                    return {"ok": False, "kind": "battle_unavailable", "messages": [msg_sd],
                            "battle_spec": None, "view": self.view()}
            r = sidequest.resolve(tpl, w)
            if r.get("blocked_reason"):
                return {"ok": False, "kind": "battle_unavailable", "messages": [r["blocked_reason"]],
                        "battle_spec": None, "view": self.view()}
            if r.get("completed"):
                return {"ok": False, "kind": "battle_unavailable",
                        "messages": ["大支线「%s」已经完结。" % r["title"]],
                        "battle_spec": None, "view": self.view()}
            if not tpl.get("_impromptu") and not sidequest.is_active(w, tpl):
                return {"ok": False, "kind": "battle_unavailable",
                        "messages": ["「%s」眼下尚未发生，不能凭空开启；等时机成熟或风闻传开后再介入吧。" % r["title"]],
                        "battle_spec": None, "view": self.view()}
            if not force_here and r.get("place") and r["place"] != w.here_place():
                return {"ok": False, "kind": "battle_wrong_place",
                        "messages": ["「%s」在 %s 触发，你现在在 %s。" % (r["title"], r["place"], w.here_place())],
                        "battle_spec": None, "view": self.view()}
            spec = sidequest.build_spec(r, w)
            msgs = [sidequest.summary(r, w), r.get("relation_hint") or "", r.get("reason") or "", r.get("intro") or ""]
            msgs = [m for m in msgs if m]
            self._push("【%s】%s" % (sidequest.SCALE_LABELS.get(r["scale"], "支线"), r["title"]))
            if use_stg:
                self.pending_battle = {"resolved": r, "spec": spec}
                return {"ok": True, "kind": "battle_start", "messages": msgs,
                        "battle_spec": spec, "view": self.view()}
            d = duel_mod.SpellDuel(spec, world=w, seed=int(spec.get("seed", 17)))
            self.active_duel = {"resolved": r, "spec": spec, "duel": d}
            self.pending_battle = {"resolved": r, "spec": spec}
            return {"ok": True, "kind": "battle_start", "messages": msgs,
                    "battle_spec": spec, "duel": d.status_summary(), "view": self.view()}

        if c in ("/market", "/行情"):
            msgs = economy_mod.market_bulletin(w)
            return {"ok": True, "kind": "market", "messages": msgs, "battle_spec": None, "view": self.view()}

        if c in ("/farm", "/田园", "/种田"):
            if not rest:
                return {"ok": True, "kind": "farm_status", "messages": homestead_mod.detail_lines(w),
                        "data": homestead_mod.ensure_homestead(w), "battle_spec": None, "view": self.view()}
            toks = rest.split()
            sub_f = toks[0].lower()
            arg_f = rest[len(toks[0]):].strip()
            if sub_f in ("plant", "种", "播种"):
                ok_f, msg_f = homestead_mod.plant_crop(w, arg_f)
            elif sub_f in ("water", "浇水"):
                ok_f, msg_f = homestead_mod.water_plots(w)
            elif sub_f in ("orchard", "果园", "果树"):
                ok_f, msg_f = homestead_mod.plant_tree(w, arg_f)
            elif sub_f in ("pond", "鱼塘", "放养"):
                ok_f, msg_f = homestead_mod.stock_pond(w, arg_f)
            elif sub_f in ("feed", "投喂"):
                ok_f, msg_f = homestead_mod.feed_ponds(w)
            elif sub_f in ("mine", "采矿", "挖矿"):
                ok_f, msg_f = homestead_mod.mine_ores(w)
            elif sub_f in ("harvest", "收获", "采摘"):
                ok_f, msg_f = homestead_mod.harvest_all(w)
            elif sub_f in ("build", "扩建", "修建"):
                ok_f, msg_f = homestead_mod.build_facility(w, arg_f)
            else:
                return {"ok": False, "kind": "farm_help",
                        "messages": ["未知 /farm 子指令，可用：plant / water / orchard / pond / feed / mine / harvest / build"],
                        "battle_spec": None, "view": self.view()}
            msgs = [msg_f]
            if ok_f:
                self._push(msg_f)
                for ln in list(w.narration):
                    msgs.append(ln)
                    self._push(ln)
                w.narration.clear()
            return {"ok": ok_f, "kind": "farm_" + sub_f, "messages": msgs,
                    "data": homestead_mod.ensure_homestead(w), "battle_spec": None, "view": self.view()}

        if c == "/shop":
            if not rest:
                items = economy_mod.shop_items(w)
                msgs = list(economy_mod.market_bulletin(w))
                msgs.append("%s 招牌商铺（派系声望 %+d）：" % (effects_mod.region_of_place(w.here_place()), w.faction_standing()))
                for it in items:
                    note = ("｜%s" % it["demand_note"]) if it.get("demand_note") else ""
                    msgs.append("· %s（%s｜余%d%s）" % (
                        it["label"], economy_mod.format_coins(it["final_price"]), int(it.get("stock_left", 0)), note))
                return {"ok": True, "kind": "shop", "messages": msgs, "battle_spec": None, "view": self.view()}
            consume_now = None
            item_q = rest
            if "--pack" in rest:
                consume_now = False
                item_q = rest.replace("--pack", "").strip()
            ok_b, msg_b, _ = economy_mod.buy_item(w, item_q, consume_now=consume_now)
            if ok_b:
                self._push(msg_b)
            return {"ok": ok_b, "kind": "shop_buy", "messages": [msg_b], "battle_spec": None, "view": self.view()}

        if c in ("/sell", "/出售"):
            ok_s, msg_s, q_data = economy_mod.sell_item(w, rest)
            if ok_s:
                self._push(msg_s)
            return {"ok": ok_s, "kind": "shop_sell", "messages": [msg_s], "data": q_data,
                    "battle_spec": None, "view": self.view()}

        if c in ("/job", "/零工"):
            if rest in ("list", "列表"):
                jobs = economy_mod.list_odd_jobs(w)
                msgs = ["%s 可接零工：" % effects_mod.region_of_place(w.here_place())]
                for j in jobs:
                    msgs.append("· %s（%d分钟｜报酬 %s）" % (j["label"], j["minutes"], economy_mod.format_coins(j["pay"])))
                return {"ok": True, "kind": "odd_job_list", "messages": msgs, "data": jobs,
                        "battle_spec": None, "view": self.view()}
            ok_j, msg_j, j_data = economy_mod.do_odd_job(w, rest)
            msgs = [msg_j]
            if ok_j:
                self._push(msg_j)
                for ln in list(w.narration):
                    msgs.append(ln)
                    self._push(ln)
                w.narration.clear()
            return {"ok": ok_j, "kind": "odd_job", "messages": msgs, "data": j_data,
                    "battle_spec": None, "view": self.view()}

        if c in ("/biz", "/产业"):
            if not rest:
                vs = ventures_mod.detail_lines(w)
                nat = ventures_mod.native_venture_spec(w, w.player)
                owned_names = {v.get("name") for v in ventures_mod.list_ventures(w)}
                msgs = list(vs)
                if nat["name"] not in owned_names:
                    msgs.append("原著本行可一键启用（/biz native）：%s（@%s，启动 %s）" % (
                        nat["name"], nat["place"], economy_mod.format_coins(nat["startup"])))
                msgs.append("自由创业示例：/biz open 幻想乡速递 service 用扫帚跨区送急件")
                return {"ok": True, "kind": "biz_status", "messages": msgs,
                        "data": ventures_mod.list_ventures(w), "battle_spec": None, "view": self.view()}
            toks = rest.split()
            sub_c = toks[0].lower()
            arg = rest[len(toks[0]):].strip()
            v_d = {}
            if sub_c == "native":
                gid, _, role = groups_mod.group_of_actor(w, w.player)
                ok_v, msg_v, v_d = ventures_mod.open_native_venture(w, group_id=(gid if role == "leader" else None))
            elif sub_c == "open":
                p3 = arg.split(None, 2)
                if len(p3) < 2:
                    return {"ok": False, "kind": "biz_open",
                            "messages": ["用法：/biz open <店名> <stall|service|media|trade|workshop|club> [一句话特色]"],
                            "battle_spec": None, "view": self.view()}
                ok_v, msg_v, v_d = ventures_mod.open_custom_venture(w, p3[0], p3[1], pitch=(p3[2] if len(p3) > 2 else ""))
            elif sub_c in ("tend", "照看", "看店"):
                ok_v, msg_v = ventures_mod.tend_venture(w, arg)
            elif sub_c == "toggle":
                ok_v, msg_v = ventures_mod.toggle_venture(w, arg)
            elif sub_c == "upgrade":
                ok_v, msg_v = ventures_mod.upgrade_venture(w, arg)
            elif sub_c == "hire":
                hp = arg.split()
                if not hp:
                    return {"ok": False, "kind": "biz_hire", "messages": ["用法：/biz hire [店名] <角色名> [日薪]"],
                            "battle_spec": None, "view": self.view()}
                vq, target_h, wage = "", hp[0], None
                if len(hp) >= 2 and ventures_mod.find_venture(w, hp[0]) and not hp[1].isdigit():
                    vq, target_h = hp[0], hp[1]
                    if len(hp) >= 3 and hp[2].isdigit():
                        wage = int(hp[2])
                elif len(hp) >= 2 and hp[1].isdigit():
                    wage = int(hp[1])
                ok_v, msg_v = ventures_mod.hire_staff(w, target_h, query=vq, wage=wage)
            elif sub_c == "fire":
                fp = arg.split()
                if len(fp) >= 2 and ventures_mod.find_venture(w, fp[0]):
                    ok_v, msg_v = ventures_mod.fire_staff(w, fp[1], query=fp[0])
                else:
                    ok_v, msg_v = ventures_mod.fire_staff(w, arg)
            elif sub_c == "event":
                ep = arg.split()
                vq, b_val = "", None
                if len(ep) >= 1 and ep[0].isdigit():
                    b_val = int(ep[0])
                elif len(ep) >= 1:
                    vq = ep[0]
                    if len(ep) >= 2 and ep[1].isdigit():
                        b_val = int(ep[1])
                ok_v, msg_v = ventures_mod.host_promo_event(w, query=vq, budget=b_val)
            elif sub_c == "home":
                ok_v, msg_v = ventures_mod.buy_home_upgrade(w, arg)
            elif sub_c in ("stock", "备料", "入库"):
                sp = arg.split()
                if len(sp) >= 2 and ventures_mod.find_venture(w, sp[0]):
                    ok_v, msg_v = ventures_mod.stock_venture(w, sp[1], query=sp[0])
                else:
                    ok_v, msg_v = ventures_mod.stock_venture(w, arg)
            elif sub_c in ("menu", "招牌", "菜单"):
                sp = arg.split()
                if len(sp) >= 2 and ventures_mod.find_venture(w, sp[0]):
                    ok_v, msg_v = ventures_mod.set_venture_menu(w, sp[1], query=sp[0])
                else:
                    ok_v, msg_v = ventures_mod.set_venture_menu(w, arg)
            elif sub_c in ("strategy", "策略"):
                sp = arg.split()
                if len(sp) >= 2 and ventures_mod.find_venture(w, sp[0]):
                    ok_v, msg_v = ventures_mod.set_venture_strategy(w, sp[1], query=sp[0])
                else:
                    ok_v, msg_v = ventures_mod.set_venture_strategy(w, arg)
            elif sub_c in ("craft", "制作", "制货"):
                to_p = "--stock" in arg
                q_c = arg.replace("--stock", "").replace("--bag", "").strip()
                ok_v, msg_v = ventures_mod.craft_venture_goods(w, query=q_c, to_pantry=to_p)
            elif sub_c in ("order", "指派", "指令"):
                op = arg.split()
                if not op:
                    return {"ok": False, "kind": "biz_order",
                            "messages": ["用法：/biz order <帮手或手下名> <craft|farm|gather|tend> [店名]"],
                            "battle_spec": None, "view": self.view()}
                ok_v, msg_v = ventures_mod.order_subordinate(
                    w, op[0], task=(op[1] if len(op) >= 2 else "craft"), query=(op[2] if len(op) >= 3 else ""))
            else:
                return {"ok": False, "kind": "biz_help",
                        "messages": ["未知 /biz 子指令，可用：native / open / tend / craft / order / stock / menu / strategy / toggle / upgrade / hire / fire / event / home"],
                        "battle_spec": None, "view": self.view()}
            msgs = [msg_v]
            if ok_v:
                self._push(msg_v)
                for ln in list(w.narration):
                    msgs.append(ln)
                    self._push(ln)
                w.narration.clear()
            return {"ok": ok_v, "kind": "biz_" + sub_c, "messages": msgs, "data": v_d,
                    "battle_spec": None, "view": self.view()}

        if c in ("/group", "/团体"):
            if not rest:
                gl = groups_mod.detail_lines(w)
                return {"ok": True, "kind": "group_status", "messages": gl,
                        "data": groups_mod.group_of_actor(w, w.player)[1], "battle_spec": None, "view": self.view()}
            toks = rest.split()
            sub_g = toks[0].lower()
            if sub_g == "wage" and len(toks) >= 3 and toks[2].isdigit():
                ok_g, msg_g = groups_mod.set_member_wage(w, toks[1], int(toks[2]))
            elif sub_g == "split" and len(toks) >= 2 and toks[1].isdigit():
                ok_g, msg_g = groups_mod.set_split_ratio(w, int(toks[1]))
            elif sub_g == "bonus" and len(toks) >= 3 and toks[2].isdigit():
                ok_g, msg_g = groups_mod.grant_bonus(w, toks[1], int(toks[2]))
            elif sub_g == "fund" and len(toks) >= 2 and toks[1].isdigit():
                ok_g, msg_g = groups_mod.fund_treasury(w, int(toks[1]))
            elif sub_g in ("draw", "支取") and len(toks) >= 2 and toks[1].isdigit():
                ok_g, msg_g = groups_mod.draw_treasury(w, int(toks[1]))
            elif sub_g in ("order", "指派", "指令") and len(toks) >= 2:
                ok_g, msg_g = ventures_mod.order_subordinate(
                    w, toks[1], task=(toks[2] if len(toks) >= 3 else "craft"), query=(toks[3] if len(toks) >= 4 else ""))
            elif sub_g == "raise":
                inc = int(toks[1]) if (len(toks) >= 2 and toks[1].isdigit()) else 150
                ok_g, msg_g = groups_mod.request_raise(w, delta=inc)
            else:
                return {"ok": False, "kind": "group_help",
                        "messages": ["用法：/group [wage <成员> <日薪> | split <分成%> | bonus <成员> <赏金> | fund <金额> | draw <金额> | order <成员> <craft|farm|gather|tend> | raise [增量]]"],
                        "battle_spec": None, "view": self.view()}
            if ok_g:
                self._push(msg_g)
            return {"ok": ok_g, "kind": "group_" + sub_g, "messages": [msg_g],
                    "battle_spec": None, "view": self.view()}

        if c in ("/situation", "/sit"):
            if not rest:
                msgs = situations_mod.detail_lines(w)
                return {"ok": True, "kind": "situation", "messages": msgs, "battle_spec": None, "view": self.view()}
            force_here = "--here" in rest
            clean_r = rest.replace("--here", "").strip()
            sp = clean_r.split(None, 1)
            q_sit = sp[0]
            method = sp[1].strip() if len(sp) > 1 else "help"
            ok_s, msg_s = situations_mod.resolve_situation(w, q_sit, method=method, require_here=(not force_here))
            if ok_s:
                self._push(msg_s)
            return {"ok": ok_s, "kind": "situation_resolve", "messages": [msg_s], "battle_spec": None, "view": self.view()}

        if c == "/peace":
            force_here = "--here" in rest
            clean_r = rest.replace("--here", "").strip()
            sp = clean_r.split(None, 1) if clean_r else []
            q_q = sp[0] if sp else ""
            method = sp[1].strip() if len(sp) > 1 else "persuade"
            tpl = sidequest.find(w, q_q) if q_q else (sidequest.at_place(w) or [None])[0]
            if not tpl:
                return {"ok": False, "kind": "peace", "messages": ["当前没有可化解的进行中支线。"],
                        "battle_spec": None, "view": self.view()}
            if not sidequest.is_active(w, tpl):
                return {"ok": False, "kind": "peace",
                        "messages": ["「%s」眼下尚未发生，无需处理。" % (tpl.get("title") or q_q)],
                        "battle_spec": None, "view": self.view()}
            r_p = sidequest.resolve(tpl, w)
            if not force_here and r_p.get("place") and r_p["place"] != w.here_place():
                return {"ok": False, "kind": "peace_wrong_place",
                        "messages": ["「%s」在 %s 触发，你现在在 %s；需先前往当地再和解（或加 --here）。" % (
                            r_p.get("title"), r_p["place"], w.here_place())],
                        "battle_spec": None, "view": self.view()}
            ok_p, p_lines = sidequest.resolve_peacefully(w, tpl, method=method)
            if ok_p:
                for ln in p_lines:
                    self._push(ln)
            bp = sidequest.branch_point(w, tpl) if ok_p else None
            return {"ok": ok_p, "kind": "peace", "messages": p_lines,
                    "branch_prompt": bp, "battle_spec": None, "view": self.view()}

        if c in ("/branch", "/抉择"):
            sp = rest.split(None, 1) if rest else []
            if len(sp) < 2:
                return {"ok": False, "kind": "branch", "messages": ["用法：/branch <支线ID或标题> <选项编号或路线>"],
                        "battle_spec": None, "view": self.view()}
            tpl = sidequest.find(w, sp[0])
            if not tpl:
                return {"ok": False, "kind": "branch", "messages": ["未找到对应支线：%s" % sp[0]],
                        "battle_spec": None, "view": self.view()}
            ok_b, msg_b, notes_b = sidequest.apply_branch_choice(w, tpl, sp[1])
            if ok_b:
                self._push("【剧情抉择】" + msg_b)
            return {"ok": ok_b, "kind": "branch",
                    "messages": [msg_b] + (["（%s）" % "，".join(notes_b)] if notes_b else []),
                    "battle_spec": None, "view": self.view()}

        return {"ok": False, "kind": "unknown_cmd", "messages": ["未知指令：%s" % c],
                "battle_spec": None, "view": self.view()}

    def _handle_turn(self, player_input):
        w = self.world
        w.narration.clear()
        out = self.gm.turn(player_input)
        mins = max(1, min(480, int(out.get("minutes") or 5)))
        msgs = []
        errs = []
        for ch in out.get("changes") or []:
            err = w.apply(ch, from_gm=True)
            if err:
                errs.append(err)
        w.advance(mins)
        narr = (out.get("narration") or "").strip()
        if narr:
            msgs.append(narr)
            self._push(narr)
        for ln in list(w.narration):
            msgs.append(ln)
            self._push(ln)
        return {
            "ok": True, "kind": "turn", "minutes": mins,
            "source": out.get("source") or "",
            "messages": msgs, "errors": errs,
            "battle_spec": None, "view": self.view(),
        }

    def _step_duel(self, text):
        """在无头会话内直接推进文字符卡回合博弈，打完自动结算。"""
        ctx = self.active_duel
        d = ctx["duel"]
        opts = d.options()
        key_map = {"1": "graze", "2": "spell", "3": "guard"}
        if text in key_map:
            act, free = key_map[text], ""
        elif text == "4":
            act, free = opts[3]["action"], ""
        elif text.lower() in ("quit", "escape", "退出", "撤退", "认输"):
            act, free = "quit", ""
        else:
            act, free = "free", text

        ai_judge = lambda st, t: gm_mod.judge_duel_move(self.cfg, st, t)
        out = d.step(act, free_text=free, ai_judge=ai_judge)
        msgs = list(out["lines"])
        for ln in msgs:
            self._push(ln)
        if out["finished"]:
            r = ctx["resolved"]
            self.active_duel = None
            self.pending_battle = None
            settle_lines = sidequest.settle(self.world, r, out["result"])
            if out["result"].get("outcome") in ("won", "lost", "timeout"):
                self.world.advance(12)
            for ln in settle_lines:
                self._push(ln)
            msgs.extend(settle_lines)
            return {"ok": True, "kind": "battle_settled", "messages": msgs,
                    "result": out["result"], "view": self.view()}
        return {"ok": True, "kind": "duel_round", "messages": msgs,
                "duel": out["status"], "view": self.view()}

    def finish_battle(self, result):
        """接收前端（pygame 或手机 Canvas）传回的战斗结果并结算写回世界。"""
        if not self.pending_battle:
            return {"ok": False, "kind": "no_battle", "messages": ["当前没有进行中的战斗。"],
                    "view": self.view()}
        r = self.pending_battle["resolved"]
        self.pending_battle = None
        self.active_duel = None
        lines = sidequest.settle(self.world, r, result or {})
        if (result or {}).get("outcome") in ("won", "lost", "timeout"):
            self.world.advance(12)
        for ln in lines:
            self._push(ln)
        return {"ok": True, "kind": "battle_settled", "messages": lines, "view": self.view()}
