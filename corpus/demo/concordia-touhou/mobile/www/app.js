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

/* 与 play/ui.py 的 dwidth() 保持完全一致的列宽判定 */
function charCols(cp) {
  return (
    (cp >= 0x1100 && cp <= 0x115f) ||
    (cp >= 0x2e80 && cp <= 0xa4cf) ||
    (cp >= 0xac00 && cp <= 0xd7a3) ||
    (cp >= 0xf900 && cp <= 0xfaff) ||
    (cp >= 0xfe30 && cp <= 0xfe4f) ||
    (cp >= 0xff00 && cp <= 0xff60) ||
    (cp >= 0xffe0 && cp <= 0xffe6) ||
    (cp >= 0x20000 && cp <= 0x3fffd)
  ) ? 2 : 1;
}

/* 将单格宽度对齐到 0.5px，确保宽字符 (2 × cell) 无子像素累积偏差 */
function calcCellMetrics(sz) {
  const cellPx = Math.ceil(sz * 0.54 * 2) / 2;
  const rowPx = Math.max(Math.ceil(sz * 1.18), Math.round(sz * 1.25));
  return { cellPx, rowPx };
}

function fitMobileFontSize(cols) {
  const avail = Math.max(260, window.innerWidth - 22);
  const boxCols = Math.max(64, cols - 2);
  for (let sz = 12.5; sz >= 7.5; sz -= 0.5) {
    if (calcCellMetrics(sz).cellPx * boxCols <= avail) return sz;
  }
  return 7.5;
}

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

const ANSI_MAP = {
  1: "a-bold",
  2: "a-dim",
  31: "a-red",
  32: "a-grn",
  33: "a-yel",
  35: "a-mag",
  36: "a-cyan",
};

const GRID_LINE_RE = /[╔═╗║╠╣╚╝┌─┐│├┤└┘╡╞▀▄█░★○◌◇◎□¤≈·×]| {2,}|\t/;

function escHtml(s) {
  return s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

function renderGridSegment(text, colState) {
  let out = "";
  let spaces = 0;

  const flushSpaces = () => {
    if (!spaces) return;
    const raw = " ".repeat(spaces);
    out += spaces === 1
      ? '<i class="c1"> </i>'
      : `<i class="c1" style="width:calc(var(--cell)*${spaces})">${raw}</i>`;
    colState.col += spaces;
    spaces = 0;
  };

  for (const ch of text) {
    if (ch === " ") {
      spaces += 1;
      continue;
    }
    if (ch === "\t") {
      const nextStop = 4 - ((colState.col + spaces) % 4);
      spaces += nextStop;
      continue;
    }
    flushSpaces();
    const cp = ch.codePointAt(0);
    const w = charCols(cp);
    colState.col += w;
    const isBoxOrBlock = cp >= 0x2500 && cp <= 0x259f;
    const cellCls = w === 2 ? "c2" : (cp >= 0x80 && !isBoxOrBlock ? "c1 cs" : "c1");
    out += `<i class="${cellCls}">${escHtml(ch)}</i>`;
  }
  flushSpaces();
  return out;
}

/* ANSI 转义码 → HTML（对含框线、符号画或连续空格的行启用逐格定宽） */
function ansiToHtml(text) {
  const normalized = String(text).replace(/\r\n?/g, "\n");
  const lines = normalized.split("\n");
  const re = /\x1b\[([0-9;]*)m/g;
  let cls = [];

  return lines.map((line) => {
    const segs = [];
    let plain = "";
    let last = 0;
    let m;
    re.lastIndex = 0;

    while ((m = re.exec(line)) !== null) {
      if (m.index > last) {
        const chunk = line.slice(last, m.index);
        segs.push({ cls: cls.slice(), text: chunk });
        plain += chunk;
      }
      const codes = (m[1] || "0").split(";").map((x) => parseInt(x || "0", 10));
      for (const code of codes) {
        if (code === 0) {
          cls = [];
        } else {
          const name = ANSI_MAP[code];
          if (name && !cls.includes(name)) cls.push(name);
        }
      }
      last = re.lastIndex;
    }
    if (last < line.length) {
      const chunk = line.slice(last);
      segs.push({ cls: cls.slice(), text: chunk });
      plain += chunk;
    }

    const isGrid = GRID_LINE_RE.test(plain);
    const colState = { col: 0 };
    let rowHtml = "";
    for (const seg of segs) {
      const body = isGrid ? renderGridSegment(seg.text, colState) : escHtml(seg.text);
      rowHtml += seg.cls.length ? `<span class="${seg.cls.join(" ")}">${body}</span>` : body;
    }
    return rowHtml;
  }).join("\n");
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

function applyFont(sz, persist = true) {
  state.fontSize = Math.max(7.5, Math.min(20, Math.round(sz * 2) / 2));
  const { cellPx, rowPx } = calcCellMetrics(state.fontSize);
  const root = document.documentElement.style;
  root.setProperty("--font-size", state.fontSize + "px");
  root.setProperty("--cell", cellPx + "px");
  root.setProperty("--row-h", rowPx + "px");
  if (persist) {
    localStorage.setItem(STORAGE_FONT, String(state.fontSize));
  }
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
  const cols = window.innerWidth >= 760 ? 96 : 78;
  // 手机窄屏按实际单格宽度自动缩放，未手动调整时不写死缓存
  if (!localStorage.getItem(STORAGE_FONT) && window.innerWidth < 520) {
    state.fontSize = fitMobileFontSize(cols);
    applyFont(state.fontSize, false);
  } else {
    applyFont(state.fontSize, false);
  }
  syncApiBadge();

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }

  $("btn-font-dec").onclick = () => applyFont(state.fontSize - 1, true);
  $("btn-font-inc").onclick = () => applyFont(state.fontSize + 1, true);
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
    const res = await rpc("boot", { cols, cfg: state.apiCfg, saves: state.saves });
    writeTerm(res.text || "", true);
    $("btn-send").disabled = false;
  } catch (err) {
    writeTerm("\n  [启动失败] " + err.message + "\n", false);
  }
});