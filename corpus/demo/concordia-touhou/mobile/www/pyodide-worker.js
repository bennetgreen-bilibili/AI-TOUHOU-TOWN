/* Pyodide Web Worker：加载本地/多CDN Pyodide，解压 py_bundle.zip 并运行独立的 term_driver.py */
/* global importScripts, loadPyodide */

let pyodide = null;
let driver = null;
let ready = false;

const PYODIDE_SOURCES = [
  "./pyodide/",
  "https://fastly.jsdelivr.net/pyodide/v0.27.4/full/",
  "https://cdn.jsdelivr.net/pyodide/v0.27.4/full/",
];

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

async function fetchWithTimeout(url, ms) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try {
    return await fetch(url, { method: "HEAD", signal: ctrl.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function pickPyodideBase() {
  for (const base of PYODIDE_SOURCES) {
    try {
      const r = await fetchWithTimeout(base + "pyodide.js", 5000);
      if (r.ok) return base;
    } catch (_) {}
  }
  return PYODIDE_SOURCES[PYODIDE_SOURCES.length - 1];
}

async function initEngine() {
  if (ready) return;
  postProgress(12, "正在连接 Python 运行环境…");
  const base = await pickPyodideBase();
  postProgress(25, "正在加载 Pyodide 内核（" + (base === "./pyodide/" ? "同源高速" : "CDN") + "）…");
  importScripts(base + "pyodide.js");

  postProgress(50, "正在初始化 Python 解释器…");
  pyodide = await loadPyodide({ indexURL: base });

  postProgress(75, "正在解压幻想乡世界数据…");
  const resp = await fetch("./py_bundle.zip");
  if (!resp.ok) throw new Error("无法加载 py_bundle.zip（HTTP " + resp.status + "）");
  const buf = new Uint8Array(await resp.arrayBuffer());
  pyodide.FS.writeFile("/py_bundle.zip", buf);

  postProgress(88, "正在启动博丽大结界…");
  pyodide.runPython(
    "import os, sys, zipfile\n" +
    "os.makedirs('/app', exist_ok=True)\n" +
    "with zipfile.ZipFile('/py_bundle.zip', 'r') as zf:\n" +
    "    zf.extractall('/app')\n" +
    "if '/app' not in sys.path:\n" +
    "    sys.path.insert(0, '/app')\n"
  );
  driver = pyodide.pyimport("term_driver");
  driver.install_js_bridge(self._jsSyncPost);

  postProgress(100, "就绪！");
  ready = true;
}

self.onmessage = async (ev) => {
  const { id, action, payload } = ev.data || {};
  try {
    if (action === "boot") {
      await initEngine();
      const out = driver.api_boot(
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
      out = driver.api_input(payload.text || "", JSON.stringify(payload.saves || []));
    } else if (action === "setCfg") {
      out = driver.api_set_cfg(JSON.stringify(payload.cfg || {}));
    } else if (action === "testCfg") {
      out = driver.api_test_cfg(JSON.stringify(payload.cfg || {}));
    }
    self.postMessage({ id, ok: true, data: JSON.parse(out) });
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err) });
  }
};
