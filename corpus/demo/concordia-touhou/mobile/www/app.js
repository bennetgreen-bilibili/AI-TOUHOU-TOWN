/* 幻想乡日常 · 纯命令行 ANSI 终端前端（与本地 run_play.py 体验一致） */

const STORAGE_API = "touhou_api_cfg_v1";
const STORAGE_SAVES = "touhou_term_saves_v1";
const STORAGE_FONT = "touhou_term_font_v1";

const PRESETS = {
  deepseek: { model: "deepseek-chat", base: "https://api.deepseek.com/v1" },
  qwen: { model: "qwen-plus", base: "https://dashscope.aliyuncs.com/compatible-mode/v1" },
  openai: { model: "gpt-4o-mini", base: "https://api.openai.com/v1" },
  rules: { model: "", base: "", key: "" },
};

const state = {
  worker: null,
  reqId: 0,
  pending: new Map(),
  busy: false,
  apiCfg: loadJson(STORAGE_API, {}),
  saves: loadJson(STORAGE_SAVES, []),
  fontSize: parseFloat(localStorage.getItem(STORAGE_FONT) || "13.5") || 13.5,
};

const $ = (id) => document.getElementById(id);

function loadJson(key, fallback) {
  try {
    return JSON.parse(localStorage.getItem(key) || "null") ?? fallback;
  } catch (_) {
    return fallback;
  }
}

function saveApiCfg(cfg) {
  state.apiCfg = cfg;
  localStorage.setItem(STORAGE_API, JSON.stringify(cfg));
  syncApiBadge();
}

function syncApiBadge() {
  const c = state.apiCfg || {};
  $("cfg-model").value = c.model || "";
  $("cfg-base").value = c.base || "";
  $("cfg-key").value = c.key || "";
  $("api-badge").textContent = (c.model && c.base)
    ? `${c.model}${c.key ? "" : "(缺密钥)"}`
    : "纯规则离线";
}

function pushSave(meta) {
  if (!meta || !meta.saveJson) return;
  meta.id = Date.now();
  if (meta.kind === "auto") {
    // 保留最近 10 份自动档 + 全部手动档
    const manuals = state.saves.filter((s) => s.kind === "manual");
    const autos = [meta, ...state.saves.filter((s) => s.kind !== "manual")].slice(0, 10);
    state.saves = [...autos, ...manuals].sort((a, b) => (b.id || 0) - (a.id || 0));
  } else {
    state.saves = [meta, ...state.saves].slice(0, 30);
  }
  try {
    localStorage.setItem(STORAGE_SAVES, JSON.stringify(state.saves));
  } catch (_) {
    state.saves = state.saves.slice(0, 6);
    try { localStorage.setItem(STORAGE_SAVES, JSON.stringify(state.saves)); } catch (__) {}
  }
}

/* ANSI 转义码 → HTML <span>（支持 BOLD/DIM/CYAN/YEL/GRN/RED/MAG） */
function ansiToHtml(text) {
  const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
  const re = /\x1b\[([0-9;]*)m/g;
  let out = "";
  let last = 0;
  let cls = [];
  let m;
  const openSpan = () => (cls.length ? `<span class="${cls.join(" ")}">` : "");
  const closeSpan = () => (cls.length ? "</span>" : "");

  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out += openSpan() + esc(text.slice(last, m.index)) + closeSpan();
    const codes = (m[1] || "0").split(";").map((x) => parseInt(x || "0", 10));
    codes.forEach((code) => {
      if (code === 0) cls = [];
      else if (code === 1) cls.push("a-bold");
      else if (code === 2) cls.push("a-dim");
      else if (code === 31) cls.push("a-red");
      else if (code === 32) cls.push("a-grn");
      else if (code === 33) cls.push("a-yel");
      else if (code === 35) cls.push("a-mag");
      else if (code === 36) cls.push("a-cyan");
    });
    last = re.lastIndex;
  }
  if (last < text.length) out += openSpan() + esc(text.slice(last)) + closeSpan();
  return out;
}

function writeTerm(text, clear = false) {
  const el = $("term");
  if (clear) el.innerHTML = "";
  if (text) {
    el.insertAdjacentHTML("beforeend", ansiToHtml(text));
  }
  const sc = $("term-scroll");
  sc.scrollTop = sc.scrollHeight;
}

function rpc(action, payload = {}) {
  return new Promise((resolve, reject) => {
    const id = ++state.reqId;
    state.pending.set(id, { resolve, reject });
    state.worker.postMessage({ id, action, payload });
  });
}

function initWorker() {
  state.worker = new Worker("./pyodide-worker.js");
  state.worker.onmessage = (ev) => {
    const msg = ev.data || {};
    if (msg.type === "progress") {
      writeTerm(`  [${msg.pct}%] ${msg.text}\n`, false);
      return;
    }
    const p = state.pending.get(msg.id);
    if (!p) return;
    state.pending.delete(msg.id);
    if (msg.ok) p.resolve(msg.data);
    else p.reject(new Error(msg.error || "执行失败"));
  };
  state.worker.onerror = (err) => {
    writeTerm("\n  [错误] 加载失败：" + (err.message || err) + "\n", false);
  };
}

function applyFont(sz) {
  state.fontSize = Math.max(9.5, Math.min(20, sz));
  document.documentElement.style.setProperty("--font-size", state.fontSize + "px");
  localStorage.setItem(STORAGE_FONT, String(state.fontSize));
}

async function sendInput(text) {
  if (state.busy) return;
  state.busy = true;
  $("btn-send").disabled = true;
  if (text) writeTerm(text + "\n", false);
  else writeTerm("\n", false);
  try {
    const res = await rpc("input", { text, saves: state.saves });
    if (res.auto_save) pushSave(res.auto_save);
    if (res.manual_save) pushSave(res.manual_save);
    writeTerm(res.text || "", Boolean(res.clear));
    if (res.open_api) $("api-modal").classList.remove("hidden");
  } catch (err) {
    writeTerm("\n  [错误] " + err.message + "\n", false);
  } finally {
    state.busy = false;
    $("btn-send").disabled = false;
  }
}

window.addEventListener("DOMContentLoaded", async () => {
  // 手机窄屏自动微调字号，保证 78~80 列 ASCII 鸟居与表格一屏对齐不折行
  if (!localStorage.getItem(STORAGE_FONT) && window.innerWidth < 520) {
    state.fontSize = Math.max(9.5, Math.min(12.5, (window.innerWidth - 22) / 48));
  }
  applyFont(state.fontSize);
  syncApiBadge();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }

  $("btn-font-dec").onclick = () => applyFont(state.fontSize - 1);
  $("btn-font-inc").onclick = () => applyFont(state.fontSize + 1);
  $("btn-clear").onclick = () => { $("term").innerHTML = ""; };
  $("btn-api").onclick = () => $("api-modal").classList.remove("hidden");
  $("btn-api-close").onclick = () => $("api-modal").classList.add("hidden");
  $("api-modal").onclick = (ev) => { if (ev.target === $("api-modal")) $("api-modal").classList.add("hidden"); };

  $("api-presets").querySelectorAll("[data-preset]").forEach((btn) => {
    btn.onclick = () => {
      const p = PRESETS[btn.getAttribute("data-preset")];
      $("cfg-model").value = p.model;
      $("cfg-base").value = p.base;
      if (p.key !== undefined) $("cfg-key").value = p.key;
      $("api-msg").textContent = p.model ? `已填入 ${btn.textContent} 预设，粘贴密钥后点「保存配置」。` : "已切回纯规则离线模式。";
    };
  });

  $("btn-save-api").onclick = async () => {
    const cfg = {
      model: $("cfg-model").value.trim(),
      base: $("cfg-base").value.trim(),
      key: $("cfg-key").value.trim(),
    };
    saveApiCfg(cfg);
    await rpc("setCfg", { cfg }).catch(() => {});
    $("api-msg").textContent = cfg.model ? "已保存到本机。" : "已保存：纯规则离线模式。";
  };

  $("btn-test-api").onclick = async () => {
    const cfg = {
      model: $("cfg-model").value.trim(),
      base: $("cfg-base").value.trim(),
      key: $("cfg-key").value.trim(),
    };
    saveApiCfg(cfg);
    $("api-msg").textContent = "正在测试连通性…";
    try {
      const r = await rpc("testCfg", { cfg });
      $("api-msg").textContent = (r.ok ? "通了：" : "没通：") + r.msg;
    } catch (e) {
      $("api-msg").textContent = "测试失败：" + e.message;
    }
  };

  $("quick-strip").querySelectorAll("[data-send]").forEach((btn) => {
    btn.onclick = () => sendInput(btn.getAttribute("data-send"));
  });

  $("cmd-form").onsubmit = (ev) => {
    ev.preventDefault();
    const val = $("cmd-input").value;
    $("cmd-input").value = "";
    sendInput(val);
  };

  initWorker();
  try {
    const cols = window.innerWidth >= 760 ? 96 : 78;
    const res = await rpc("boot", { cols, cfg: state.apiCfg, saves: state.saves });
    writeTerm(res.text || "", true);
    $("btn-send").disabled = false;
  } catch (err) {
    writeTerm("\n  [启动失败] " + err.message + "\n", false);
  }
});
