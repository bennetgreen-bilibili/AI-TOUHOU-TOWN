/* Pyodide Web Worker：离线运行 play/app_session.py，并将 gm._post 桥接到 Worker 同步 XHR */
/* global importScripts, loadPyodide */

let pyodide = null;
let ready = false;

// 优先使用同目录本地 ./pyodide/（打进 APK/IPA 后可 100% 离线），否则走 jsDelivr CDN
const PYODIDE_CDN = "https://cdn.jsdelivr.net/pyodide/v0.27.4/full/";

function postProgress(pct, text) {
  self.postMessage({ type: "progress", pct, text });
}

// 供 Python gm._post 调用的同步 HTTP POST（Web Worker 内合法且不阻塞主线程 UI）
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

def _bridge_post(url, payload, key="", timeout=90):
    raw = js._jsSyncPost(str(url), json.dumps(payload, ensure_ascii=False), str(key or ""), float(timeout or 90))
    return json.loads(raw)

gm_mod._post = _bridge_post
_SESSION = None

def _make_cfg(cfg_dict):
    cfg_dict = cfg_dict or {}
    model = (cfg_dict.get("model") or "").strip()
    base = (cfg_dict.get("base") or "").strip().rstrip("/")
    key = (cfg_dict.get("key") or "").strip()
    no_ai = not (model and base)
    c = gm_mod.ModelCfg(base=base, key=key, model=model, local_model="", no_ai=no_ai)
    c.local_dead = True  # 手机端无本地 Ollama，避免多余探测
    return c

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
    global _SESSION
    cfg = _make_cfg(json.loads(cfg_json or "{}"))
    w = world_mod.World(seed=17)
    if actor_name and actor_name in w.d["actors"]:
        w.set_player(actor_name)
    _SESSION = app_session.GameSession(world=w, cfg=cfg)
    return json.dumps({"ok": True, "view": _SESSION.view(), "save": json.dumps(w.d, ensure_ascii=False)}, ensure_ascii=False)

def api_load_game(save_json, cfg_json):
    global _SESSION
    cfg = _make_cfg(json.loads(cfg_json or "{}"))
    with open("/tmp/load_slot.json", "w", encoding="utf-8") as f:
        f.write(save_json)
    _SESSION = app_session.GameSession.load("/tmp/load_slot.json", cfg=cfg)
    return json.dumps({"ok": True, "view": _SESSION.view()}, ensure_ascii=False)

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
    global _SESSION
    if _SESSION is None:
        return json.dumps({"ok": False, "messages": ["会话尚未启动"]}, ensure_ascii=False)
    res = _SESSION.step(str(text))
    res["save"] = json.dumps(_SESSION.world.d, ensure_ascii=False)
    return json.dumps(res, ensure_ascii=False)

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
        "bulletin": economy_mod.market_bulletin(w),
        "items": items,
        "bag_quotes": bag_quotes,
        "coins": (w.actor(w.player) or {}).get("coins", 0),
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
    } else if (action === "calendar") {
      outStr = pyodide.globals.get("api_calendar")(payload.seasonKey || "");
    } else if (action === "shopDetail") {
      outStr = pyodide.globals.get("api_shop_detail")();
    }
    self.postMessage({ id, ok: true, data: JSON.parse(outStr) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err) });
  }
};
