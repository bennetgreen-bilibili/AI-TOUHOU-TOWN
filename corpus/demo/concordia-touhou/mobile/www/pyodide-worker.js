/* Pyodide Web Worker：完整复用本地 run_play.py 回合管线（叙述、同房搭话、传闻、数值结算、奇遇、6格快捷项与全部交互面板） */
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
  postProgress(15, "正在加载 Python 离线运行环境…");
  let base = PYODIDE_CDN;
  try {
    const probe = await fetch("./pyodide/pyodide.js", { method: "HEAD" });
    if (probe.ok) base = "./pyodide/";
  } catch (_) {}

  importScripts(base + "pyodide.js");
  postProgress(45, "正在初始化 Pyodide 内核…");
  pyodide = await loadPyodide({ indexURL: base });

  postProgress(72, "正在解压幻想乡世界数据（139 角色 / 44 地点）…");
  const resp = await fetch("./py_bundle.zip");
  if (!resp.ok) throw new Error("无法加载 py_bundle.zip（HTTP " + resp.status + "）");
  const buf = new Uint8Array(await resp.arrayBuffer());
  pyodide.FS.writeFile("/py_bundle.zip", buf);

  await pyodide.runPythonAsync(`
import sys, os, json, zipfile
import js

os.makedirs("/app", exist_ok=True)
with zipfile.ZipFile("/py_bundle.zip", "r") as zf:
    zf.extractall("/app")

if "/app" not in sys.path:
    sys.path.insert(0, "/app")

import gm as gm_mod
import world as world_mod
import app_session
from core import routines as routines_mod
from core import economy as economy_mod
from core import ventures as ventures_mod
from core import groups as groups_mod
from core import situations as situations_mod
from core import encounters as encounters_mod
from core import effects as effects_mod
from core import traits as traits_mod
from sidequest import model as sidequest

def _bridge_post(url, payload, key="", timeout=90):
    raw = js._jsSyncPost(str(url), json.dumps(payload, ensure_ascii=False), str(key or ""), float(timeout or 90))
    return json.loads(raw)

gm_mod._post = _bridge_post
_SESSION = None
_PENDING_ENC = None

def _make_cfg(cfg_dict):
    cfg_dict = cfg_dict or {}
    model = (cfg_dict.get("model") or "").strip()
    base = (cfg_dict.get("base") or "").strip().rstrip("/")
    key = (cfg_dict.get("key") or "").strip()
    no_ai = not (model and base)
    c = gm_mod.ModelCfg(base=base, key=key, model=model, local_model="", no_ai=no_ai)
    c.local_dead = True
    return c

def _local_choices(w):
    """与桌面 ui.py make_choices 保持一致的 6 个快捷动作（含赶约、同房搭话、手边物件、连通房间）。"""
    me = w.actor(w.player) or {}
    objs, door_c, nb_c, ppl, prio = [], [], [], [], []

    # 1. 赶约
    m = w.minutes % 1440
    for seg in routines_mod.day_commitments(w, w.player, w.minutes):
        if seg["key"] in (w.d.get("routine_log") or {}):
            continue
        if seg["place"] != me.get("place") and ((seg["start"] <= m < seg["end"]) or (0 < seg["start"] - m <= 180)):
            prio.append({"label": "赶约：去%s" % seg["place"], "input": "去%s" % seg["place"]})
            break

    # 2. 当地已触发支线
    local_qs = sidequest.at_place(w)
    if local_qs:
        r0 = sidequest.resolve(local_qs[0], w)
        prio.append({"label": "支线：%s" % r0["title"], "input": "/battle %s" % r0["id"]})

    # 3. 手边物件（与 ui.py 完全一致）
    for o in w.objects_in():
        if o.get("in_use") and o.get("in_use") != w.player:
            continue
        kind = o.get("kind")
        label = o.get("label")
        hit = {
            "kettle": ("照着茶壶来一杯", "把茶壶提过来，倒一杯茶"),
            "cup": ("看看茶杯", "看看茶杯"),
            "broom": ("拿扫帚扫一扫", "拿扫帚扫扫"),
            "money_box": (
                ("清点赛钱箱", "查看赛钱箱里的香火钱")
                if (w.player == "博丽灵梦" and me.get("place") == "博丽神社")
                else ("投一枚香火钱", "往赛钱箱里投一枚硬币")
            ),
            "stove": ("看看灶", "看看灶"),
            "sake_jar": ("舀一杯酒", "从酒坛里舀一杯酒"),
            "shelf": ("翻翻书架", "翻翻书架"),
            "water_jar": ("从水缸舀水", "从水缸里舀一瓢水"),
            "tea_set": ("泡壶茶", "在茶具边泡一壶茶"),
            "bed": ("躺一会儿", "在诊台上躺一会儿"),
        }.get(kind)
        if hit:
            objs.append({"label": hit[0], "input": hit[1]})
        elif len(objs) < 4:
            objs.append({"label": "打量" + label, "input": "看看" + label})

    # 4. 连通房间
    doors = w.d["places"].get(me.get("place"), {}).get("doors") or []
    cur = me.get("sub")
    for sub in w.subs():
        if sub == cur:
            continue
        if any((a == cur and b == sub) or (b == cur and a == sub) for a, b in doors):
            door_c.append({"label": "走到" + sub, "input": "走到" + sub})

    # 5. 同房人物
    here = [n for n in w.actors_in(awake_only=True) if n != w.player]
    here.sort(key=lambda n: w._rel(w.player, n), reverse=True)
    for n in here[:3]:
        rel_l = world_mod.rel_label(w._rel(w.player, n))
        tag = ("（%s）" % rel_l) if rel_l != "陌生人" else ""
        ppl.append({"label": "和%s%s说话" % (n, tag), "input": "跟%s搭话" % n})

    # 6. 邻近外出
    for place, mins in w.neighbors()[:2]:
        nb_c.append({"label": "去%s(%d分)" % (place, mins), "input": "去%s" % place})

    out = []
    seen = set()
    def _add(arr, limit=99):
        c = 0
        for item in arr:
            if item["label"] in seen or len(out) >= 5:
                continue
            seen.add(item["label"])
            out.append(item)
            c += 1
            if c >= limit:
                break

    _add(prio, 2)
    _add(ppl, 2)
    _add(objs, 3)
    _add(door_c, 1)
    _add(nb_c, 2)
    out.append({"label": "看看周围", "input": "看看周围"})
    return out[:6]

def _enriched_view(s):
    v = s.view()
    w = s.world
    v["choices"] = _local_choices(w)
    # 连通子区域
    me = w.actor(w.player) or {}
    doors = w.d["places"].get(me.get("place"), {}).get("doors") or []
    cur = me.get("sub")
    connected = []
    for a, b in doors:
        if a == cur and b not in connected:
            connected.append(b)
        elif b == cur and a not in connected:
            connected.append(a)
    v["location"]["connected_subs"] = connected
    v["active_duel"] = s.active_duel["duel"].status_summary() if s.active_duel else None
    v["pending_encounter"] = _PENDING_ENC
    return v

def _snapshot_actor(w):
    me = w.actor(w.player) or {}
    rels = {}
    for n in w.actors_in(awake_only=False):
        if n != w.player:
            rels[n] = int(w._rel(w.player, n))
    return {
        "body": int(me.get("body", 0)),
        "spirit": int(me.get("spirit", 60)),
        "mood": int(me.get("mood", 0)),
        "satiety": int(me.get("satiety", 0)),
        "drunk": int(me.get("drunk", 0)),
        "coins": int(me.get("coins", 0)),
        "place": me.get("place"),
        "sub": me.get("sub"),
        "rels": rels,
    }

def _calc_diffs(before, w):
    after = _snapshot_actor(w)
    diffs = []
    for k, zh in (("body", "体力"), ("spirit", "灵力"), ("mood", "心情"),
                  ("satiety", "饱食"), ("drunk", "醉意"), ("coins", "文")):
        d = after[k] - before[k]
        if d:
            diffs.append("%s %+d" % (zh, d))
    for n, v_after in after["rels"].items():
        if n in before["rels"]:
            d = v_after - before["rels"][n]
            if d:
                diffs.append("%s好感 %+d" % (n, d))
    moved_place = (after["place"] != before["place"])
    moved_sub = (after["sub"] != before["sub"])
    return diffs, moved_place, moved_sub

def api_list_actors():
    w = world_mod.World(seed=17)
    featured = ["博丽灵梦", "雾雨魔理沙", "八云紫", "蕾米莉亚·斯卡蕾特", "十六夜咲夜",
                "东风谷早苗", "魂魄妖梦", "西行寺幽幽子", "蓬莱山辉夜", "藤原妹红", "射命丸文", "琪露诺"]
    order = [n for n in featured if n in w.d["actors"]]
    for n in sorted(w.d["actors"].keys()):
        if n not in order:
            order.append(n)
    out = []
    for n in order:
        a = w.d["actors"][n]
        out.append({
            "name": n,
            "identity": a.get("identity") or "",
            "persona": (a.get("persona") or "")[:48],
            "place": a.get("place") or "",
        })
    return json.dumps(out, ensure_ascii=False)

def api_new_game(actor_name, cfg_json):
    global _SESSION, _PENDING_ENC
    _PENDING_ENC = None
    cfg = _make_cfg(json.loads(cfg_json or "{}"))
    w = world_mod.World(seed=17)
    if actor_name and actor_name in w.d["actors"]:
        w.set_player(actor_name)
    _SESSION = app_session.GameSession(world=w, cfg=cfg)
    return json.dumps({"ok": True, "view": _enriched_view(_SESSION), "save": json.dumps(w.d, ensure_ascii=False)}, ensure_ascii=False)

def api_load_game(save_json, cfg_json):
    global _SESSION, _PENDING_ENC
    _PENDING_ENC = None
    cfg = _make_cfg(json.loads(cfg_json or "{}"))
    with open("/tmp/load_slot.json", "w", encoding="utf-8") as f:
        f.write(save_json)
    _SESSION = app_session.GameSession.load("/tmp/load_slot.json", cfg=cfg)
    return json.dumps({"ok": True, "view": _enriched_view(_SESSION)}, ensure_ascii=False)

def api_set_cfg(cfg_json):
    global _SESSION
    cfg = _make_cfg(json.loads(cfg_json or "{}"))
    if _SESSION is not None:
        _SESSION.cfg = cfg
        _SESSION.gm.cfg = cfg
    return json.dumps({"ok": True}, ensure_ascii=False)

def api_test_cfg(cfg_json):
    cfg = _make_cfg(json.loads(cfg_json or "{}"))
    if cfg.no_ai:
        return json.dumps({"ok": True, "msg": "当前为纯规则离线模式（0 延迟，无需联网）"}, ensure_ascii=False)
    ok, msg = gm_mod.ping(cfg)
    return json.dumps({"ok": bool(ok), "msg": str(msg)}, ensure_ascii=False)

def api_step(text):
    global _SESSION, _PENDING_ENC
    if _SESSION is None:
        return json.dumps({"ok": False, "messages": ["会话尚未启动"]}, ensure_ascii=False)
    w = _SESSION.world
    raw = str(text or "").strip()

    # 若处于奇遇选择状态，处理奇遇选项
    if _PENDING_ENC is not None and not raw.startswith("/"):
        enc = _PENDING_ENC
        _PENDING_ENC = None
        if raw.isdigit() and 1 <= int(raw) <= len(enc.get("choices") or []):
            ok_e, msg_e = encounters_mod.resolve_encounter(w, enc, int(raw) - 1)
            return json.dumps({
                "ok": ok_e, "kind": "encounter_result",
                "clock": "%02d:%02d" % (w.fmt()[1], w.fmt()[2]),
                "narration": msg_e, "ambient": [], "rumor": "", "diffs": [],
                "view": _enriched_view(_SESSION), "save": json.dumps(w.d, ensure_ascii=False),
            }, ensure_ascii=False)
        return json.dumps({
            "ok": True, "kind": "encounter_result",
            "clock": "%02d:%02d" % (w.fmt()[1], w.fmt()[2]),
            "narration": "你微微摇头，没有插手，顺路走开了。", "ambient": [], "rumor": "", "diffs": [],
            "view": _enriched_view(_SESSION), "save": json.dumps(w.d, ensure_ascii=False),
        }, ensure_ascii=False)

    # 符卡对决中
    if _SESSION.active_duel is not None:
        res = _SESSION.step(raw)
        res["clock"] = "%02d:%02d" % (w.fmt()[1], w.fmt()[2])
        res["view"] = _enriched_view(_SESSION)
        res["save"] = json.dumps(w.d, ensure_ascii=False)
        return json.dumps(res, ensure_ascii=False)

    # 命令行 /xxx
    if raw.startswith("/"):
        res = _SESSION.step(raw)
        res["clock"] = "%02d:%02d" % (w.fmt()[1], w.fmt()[2])
        res["view"] = _enriched_view(_SESSION)
        res["save"] = json.dumps(w.d, ensure_ascii=False)
        return json.dumps(res, ensure_ascii=False)

    # 常规行动回合：完全对齐本地 run_play.py do_turn（同房搭话 + 叙述 + 传闻 + 数值变化 + 奇遇）
    before = _snapshot_actor(w)
    w.narration.clear()
    out = _SESSION.gm.turn(raw)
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

    diffs, moved_place, moved_sub = _calc_diffs(before, w)
    narr = (out.get("narration") or "").strip()
    if narr:
        _SESSION._push(narr)

    # 检查随机奇遇
    enc = encounters_mod.trigger_encounter(w)
    if enc:
        _PENDING_ENC = {
            "id": enc.get("id"),
            "title": enc.get("title"),
            "desc": enc.get("desc"),
            "choices": enc.get("choices") or [],
            "_raw": enc,
        }

    return json.dumps({
        "ok": True, "kind": "turn",
        "clock": "%02d:%02d" % (w.fmt()[1], w.fmt()[2]),
        "minutes": mins,
        "source": out.get("source") or "",
        "narration": narr,
        "ambient": ambient,
        "rumor": rumor,
        "diffs": diffs,
        "rejects": rejects,
        "moved_place": moved_place,
        "moved_sub": moved_sub,
        "encounter": ({"title": enc.get("title"), "desc": enc.get("desc"),
                       "choices": [c.get("label") for c in (enc.get("choices") or [])]} if enc else None),
        "view": _enriched_view(_SESSION),
        "save": json.dumps(w.d, ensure_ascii=False),
    }, ensure_ascii=False)

def api_resolve_encounter(idx):
    global _SESSION, _PENDING_ENC
    if _SESSION is None or _PENDING_ENC is None:
        return json.dumps({"ok": False, "narration": "当前没有待处理的奇遇。"}, ensure_ascii=False)
    w = _SESSION.world
    enc = _PENDING_ENC.get("_raw") or _PENDING_ENC
    _PENDING_ENC = None
    if idx is None or int(idx) < 0:
        msg = "你一时没拿定主意，便顺路走开了。"
        ok = True
    else:
        before = _snapshot_actor(w)
        ok, msg = encounters_mod.resolve_encounter(w, enc, int(idx))
        diffs, _, _ = _calc_diffs(before, w)
        return json.dumps({
            "ok": ok, "kind": "encounter_result",
            "clock": "%02d:%02d" % (w.fmt()[1], w.fmt()[2]),
            "narration": msg, "diffs": diffs,
            "view": _enriched_view(_SESSION), "save": json.dumps(w.d, ensure_ascii=False),
        }, ensure_ascii=False)
    return json.dumps({
        "ok": ok, "kind": "encounter_result",
        "clock": "%02d:%02d" % (w.fmt()[1], w.fmt()[2]),
        "narration": msg, "diffs": [],
        "view": _enriched_view(_SESSION), "save": json.dumps(w.d, ensure_ascii=False),
    }, ensure_ascii=False)

def api_calendar(season_key=""):
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False}, ensure_ascii=False)
    grid = routines_mod.build_month_calendar(_SESSION.world, season_key=(season_key or None))
    sched = routines_mod.describe_actor_schedule(_SESSION.world, _SESSION.world.player)
    return json.dumps({"ok": True, "grid": grid, "schedule": sched}, ensure_ascii=False)

def api_shop_detail():
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False}, ensure_ascii=False)
    w = _SESSION.world
    items = []
    for it in economy_mod.shop_items(w):
        it2 = dict(it)
        it2["effect_text"] = economy_mod.item_effect_summary(it)
        items.append(it2)
    bag_quotes = []
    for it in (w.items_of() or []):
        q = economy_mod.sell_quote(w, it)
        bag_quotes.append({"label": it.get("label"), "price": q["price"], "cross_region": q.get("cross_region"), "reason": q.get("reason") or ""})
    return json.dumps({
        "ok": True,
        "region": effects_mod.region_of_place(w.here_place()),
        "standing": w.faction_standing(),
        "bulletin": economy_mod.market_bulletin(w),
        "items": items,
        "bag_quotes": bag_quotes,
        "coins": (w.actor(w.player) or {}).get("coins", 0),
    }, ensure_ascii=False)

def api_biz_detail():
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False}, ensure_ascii=False)
    w = _SESSION.world
    owned = ventures_mod.list_ventures(w)
    nat = ventures_mod.native_venture_spec(w, w.player)
    owned_names = {v.get("name") for v in owned}
    owned_h = set(w.d.get("home_upgrades") or [])
    homes = [{"id": k, "label": u["label"], "cost": u.get("price", u.get("cost", 0)), "desc": u.get("desc", "")}
             for k, u in ventures_mod.HOME_UPGRADES.items() if k not in owned_h]
    archs = [{"key": k, "label": sp["label"], "startup": sp["startup"], "daily_cost": sp["daily_cost"], "desc": sp["desc"]}
             for k, sp in ventures_mod.ARCHETYPES.items()]
    strategies = [{"key": k, "label": sp["label"], "desc": sp["desc"]}
                  for k, sp in ventures_mod.STRATEGIES.items()]
    return json.dumps({
        "ok": True,
        "place": w.here_place(),
        "coins": (w.actor(w.player) or {}).get("coins", 0),
        "owned": owned,
        "native": (nat if (nat["name"] not in owned_names and len(owned) < 2) else None),
        "can_open_more": len(owned) < 2,
        "archetypes": archs,
        "strategies": strategies,
        "home_upgrades": homes,
        "bag": [it.get("label") for it in (w.items_of() or [])],
    }, ensure_ascii=False)

def api_quest_detail():
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False}, ensure_ascii=False)
    w = _SESSION.world
    active = []
    for t in sidequest.load():
        if sidequest.is_active(w, t):
            r = sidequest.resolve(t, w)
            active.append({
                "id": r.get("id"),
                "title": r.get("title"),
                "place": r.get("place"),
                "enemy": r.get("enemy"),
                "here": r.get("place") == w.here_place(),
                "nature_label": r.get("nature_label") or "",
                "reason": r.get("reason") or "",
            })
    here_actors = [n for n in w.actors_in(awake_only=True) if n != w.player]
    sits = situations_mod.active_situations(w) if hasattr(situations_mod, "active_situations") else []
    sit_lines = situations_mod.detail_lines(w)
    jobs = economy_mod.list_odd_jobs(w)
    return json.dumps({
        "ok": True,
        "place": w.here_place(),
        "active_quests": active,
        "here_actors": here_actors[:10],
        "situations": sit_lines,
        "jobs": jobs,
    }, ensure_ascii=False)

def api_bag_detail():
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False}, ensure_ascii=False)
    w = _SESSION.world
    v = _enriched_view(_SESSION)
    return json.dumps({
        "ok": True,
        "bag": v["player"]["bag"],
        "here_actors": [a["name"] for a in v["actors_here"] if a.get("awake")][:8],
    }, ensure_ascii=False)

def api_rel_detail():
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False}, ensure_ascii=False)
    w = _SESSION.world
    rows = []
    for n, a in (w.d.get("actors") or {}).items():
        if n == w.player:
            continue
        rel = w.relation(w.player, n)
        aff = int(rel.get("affinity", 0))
        if aff != 0 or rel.get("tags"):
            rows.append({
                "name": n, "aff": aff, "trust": int(rel.get("trust", 0)),
                "label": world_mod.rel_label(aff),
                "place": "%s·%s" % (a.get("place") or "", a.get("sub") or ""),
                "tags": [t.get("label") for t in (rel.get("tags") or []) if t.get("label")],
            })
    rows.sort(key=lambda r: r["aff"], reverse=True)
    gid, gobj, role = groups_mod.group_of_actor(w, w.player)
    return json.dumps({
        "ok": True,
        "relations": rows[:40],
        "group_lines": groups_mod.detail_lines(w),
        "has_group": bool(gid),
        "group_role": role or "",
        "traits": traits_mod.trait_labels(w),
    }, ensure_ascii=False)
`);

  postProgress(100, "博丽大结界已就绪！");
  ready = true;
}

self.onmessage = async (ev) => {
  const { id, action, payload } = ev.data || {};
  try {
    if (action === "init") {
      await initEngine();
      const actorsJson = pyodide.globals.get("api_list_actors")();
      self.postMessage({ id, ok: true, data: { actors: JSON.parse(actorsJson) } });
      return;
    }
    if (!ready) await initEngine();

    let outStr = "{}";
    if (action === "newGame") {
      outStr = pyodide.globals.get("api_new_game")(payload.actor || "博丽灵梦", JSON.stringify(payload.cfg || {}));
    } else if (action === "loadGame") {
      outStr = pyodide.globals.get("api_load_game")(payload.saveJson, JSON.stringify(payload.cfg || {}));
    } else if (action === "setCfg") {
      outStr = pyodide.globals.get("api_set_cfg")(JSON.stringify(payload.cfg || {}));
    } else if (action === "testCfg") {
      outStr = pyodide.globals.get("api_test_cfg")(JSON.stringify(payload.cfg || {}));
    } else if (action === "step") {
      outStr = pyodide.globals.get("api_step")(payload.text || "");
    } else if (action === "resolveEncounter") {
      outStr = pyodide.globals.get("api_resolve_encounter")(payload.idx);
    } else if (action === "calendar") {
      outStr = pyodide.globals.get("api_calendar")(payload.seasonKey || "");
    } else if (action === "shopDetail") {
      outStr = pyodide.globals.get("api_shop_detail")();
    } else if (action === "bizDetail") {
      outStr = pyodide.globals.get("api_biz_detail")();
    } else if (action === "questDetail") {
      outStr = pyodide.globals.get("api_quest_detail")();
    } else if (action === "bagDetail") {
      outStr = pyodide.globals.get("api_bag_detail")();
    } else if (action === "relDetail") {
      outStr = pyodide.globals.get("api_rel_detail")();
    }
    self.postMessage({ id, ok: true, data: JSON.parse(outStr) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err) });
  }
};
