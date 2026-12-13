/* 幻想乡日常 · 移动端前端控制器（A2 纯本地离线 Pyodide + PWA/Capacitor） */

const STORAGE_API = "touhou_api_cfg_v1";
const STORAGE_AUTOSAVE = "touhou_autosave_v1";
const STORAGE_MANUAL_SAVES = "touhou_manual_saves_v1";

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
  actors: [],
  view: null,
  duel: null,
  lastSaveJson: "",
  busy: false,
  apiCfg: loadApiCfg(),
};

const $ = (id) => document.getElementById(id);

function loadApiCfg() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_API) || "{}") || {};
  } catch (_) {
    return {};
  }
}

function saveApiCfg(cfg) {
  state.apiCfg = cfg;
  localStorage.setItem(STORAGE_API, JSON.stringify(cfg));
  syncApiUI();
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
      $("boot-fill").style.width = msg.pct + "%";
      $("boot-text").textContent = msg.text;
      return;
    }
    const p = state.pending.get(msg.id);
    if (!p) return;
    state.pending.delete(msg.id);
    if (msg.ok) p.resolve(msg.data);
    else p.reject(new Error(msg.error || "执行失败"));
  };
  state.worker.onerror = (err) => {
    $("boot-text").textContent = "加载引擎失败：" + (err.message || err);
  };
}

/* ================= 首页 & API 设置 ================= */
function syncApiUI() {
  const c = state.apiCfg || {};
  $("cfg-model").value = c.model || "";
  $("cfg-base").value = c.base || "";
  $("cfg-key").value = c.key || "";
  const badge = $("home-api-badge");
  if (c.model && c.base) {
    badge.textContent = c.model + (c.key ? " · 已设密钥" : " · 缺密钥");
    badge.className = "badge " + (c.key ? "badge-ok" : "badge-accent");
  } else {
    badge.textContent = "纯规则离线";
    badge.className = "badge";
  }
}

function refreshHomeSaves() {
  const raw = localStorage.getItem(STORAGE_AUTOSAVE);
  const btn = $("btn-continue");
  if (!raw) {
    btn.classList.add("hidden");
    return;
  }
  try {
    const meta = JSON.parse(raw);
    btn.classList.remove("hidden");
    btn.disabled = false;
    $("continue-sub").textContent = `${meta.actor || "博丽灵梦"} · ${meta.clock || ""} · ${meta.place || ""}`;
  } catch (_) {
    btn.classList.add("hidden");
  }
}

function persistAutoSave(saveJson, view) {
  if (!saveJson || !view) return;
  state.lastSaveJson = saveJson;
  const meta = {
    ts: new Date().toLocaleString(),
    actor: view.player?.name || "",
    clock: view.clock_text || "",
    place: `${view.location?.place || ""}·${view.location?.sub || ""}`,
    saveJson,
  };
  try {
    localStorage.setItem(STORAGE_AUTOSAVE, JSON.stringify(meta));
  } catch (_) {}
}

function listManualSaves() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_MANUAL_SAVES) || "[]") || [];
  } catch (_) {
    return [];
  }
}

function addManualSave(note) {
  if (!state.lastSaveJson || !state.view) return;
  const list = listManualSaves();
  list.unshift({
    id: Date.now(),
    ts: new Date().toLocaleString(),
    note: note || "手动存档",
    actor: state.view.player?.name || "",
    clock: state.view.clock_text || "",
    place: `${state.view.location?.place || ""}·${state.view.location?.sub || ""}`,
    saveJson: state.lastSaveJson,
  });
  localStorage.setItem(STORAGE_MANUAL_SAVES, JSON.stringify(list.slice(0, 20)));
}

/* ================= 游戏主渲染 ================= */
function enterGame(view, initialNote) {
  state.view = view;
  state.duel = null;
  $("screen-home").classList.add("hidden");
  $("screen-game").classList.remove("hidden");
  $("story-feed").innerHTML = "";
  if (initialNote) appendCard(initialNote, "system");
  renderView();
}

function appendCard(text, kind = "narration", meta = "") {
  if (!text) return;
  const div = document.createElement("div");
  div.className = "msg-card " + kind;
  if (meta) {
    const m = document.createElement("div");
    m.className = "msg-meta";
    m.textContent = meta;
    div.appendChild(m);
  }
  const body = document.createElement("div");
  body.textContent = text;
  div.appendChild(body);
  const feed = $("story-feed");
  feed.appendChild(div);
  feed.scrollTop = feed.scrollHeight;
}

function renderView() {
  const v = state.view;
  if (!v) return;
  const p = v.player || {};
  const loc = v.location || {};
  const clk = v.clock || {};
  const wth = v.weather || {};

  $("hud-loc").textContent = `${loc.place || ""}·${loc.sub || ""}`;
  $("hud-clock").textContent = `${clk.season || ""}${clk.dom || 1}日 ${clk.weekday_name || ""} ${String(clk.hh ?? 8).padStart(2, "0")}:${String(clk.mm ?? 0).padStart(2, "0")} · ${wth.label || ""}`;

  $("hud-stats").innerHTML = [
    `<span class="stat-pill">${esc(p.name || "")}</span>`,
    `<span class="stat-pill">体力 ${p.body ?? 0}</span>`,
    `<span class="stat-pill">灵力 ${p.spirit ?? 0}</span>`,
    `<span class="stat-pill">心情 ${(p.mood ?? 0) >= 0 ? "+" : ""}${p.mood ?? 0}</span>`,
    `<span class="stat-pill">文 ${p.coins ?? 0}</span>`,
  ].join("");

  // Scene card
  const actors = (v.actors_here || []).slice(0, 8);
  const actorBtns = actors.map((a) =>
    `<button class="tag-btn" data-say="跟${esc(a.name)}搭话">${esc(a.name)}(${esc(a.rel_label)}${a.rel >= 0 ? "+" : ""}${a.rel})</button>`
  ).join("");
  const extraActors = (v.actors_here || []).length > 8 ? `<span class="clock-pill">等 ${(v.actors_here || []).length} 人</span>` : "";
  const nbBtns = (loc.neighbors || []).slice(0, 4).map((n) =>
    `<button class="tag-btn" data-say="去${esc(n.place)}">去${esc(n.place)}(${n.minutes}分)</button>`
  ).join("");
  const commits = (v.commitments || []).length
    ? `<div class="scene-line"><strong>约定：</strong>${esc(v.commitments.join("；"))}</div>`
    : "";

  $("scene-card").innerHTML = `
    <div class="scene-line"><strong>同房：</strong>${actors.length ? "" : "眼下空无一人"}</div>
    ${actors.length ? `<div class="inline-tags">${actorBtns}${extraActors}</div>` : ""}
    ${commits}
    ${nbBtns ? `<div class="inline-tags">${nbBtns}</div>` : ""}
  `;
  $("scene-card").querySelectorAll("[data-say]").forEach((btn) => {
    btn.onclick = () => sendStep(btn.getAttribute("data-say"));
  });

  // Choices strip
  const strip = $("choices-strip");
  strip.innerHTML = "";
  (v.choices || []).forEach((ch) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice-pill";
    b.textContent = ch.label;
    b.onclick = () => sendStep(ch.input);
    strip.appendChild(b);
  });

  renderDuelPanel();
}

function renderDuelPanel() {
  const el = $("duel-panel");
  const d = state.duel;
  if (!d) {
    el.classList.add("hidden");
    el.innerHTML = "";
    return;
  }
  el.classList.remove("hidden");
  const ePct = Math.max(0, Math.min(100, Math.round((d.enemy_hp / Math.max(1, d.enemy_hp_max)) * 100)));
  const pPct = Math.max(0, Math.min(100, Math.round((d.player_hp / Math.max(1, d.player_hp_max)) * 100)));
  const stars = "★".repeat(d.momentum || 0) + "☆".repeat(Math.max(0, 3 - (d.momentum || 0)));
  const opts = d.options || [
    { key: "1", label: "擦弹周旋" },
    { key: "2", label: "宣言符卡" },
    { key: "3", label: "灵力结界" },
    { key: "4", label: "弹幕牵制" },
  ];
  el.innerHTML = `
    <div class="duel-head">
      <span>符卡对决 · 第 ${d.round}/${d.max_rounds} 合</span>
      <span class="badge badge-gold">势头 ${stars}</span>
    </div>
    <div style="font-size:13px;margin-top:6px;">${esc(d.enemy_name)} 气血 ${d.enemy_hp}/${d.enemy_hp_max}</div>
    <div class="hp-bar"><i style="width:${ePct}%"></i></div>
    <div style="font-size:13px;">你 气血 ${d.player_hp}/${d.player_hp_max} · 灵力 ${d.player_spirit}</div>
    <div class="hp-bar player"><i style="width:${pPct}%"></i></div>
    ${d.telegraph ? `<div class="duel-telegraph"><strong>征兆：</strong>${esc(d.telegraph)}</div>` : ""}
    <div class="duel-grid">
      ${opts.map((o) => `<button type="button" class="btn btn-soft btn-sm" data-duel="${esc(o.key)}">${esc(o.key)}) ${esc(o.label)}</button>`).join("")}
    </div>
    <div style="font-size:11px;color:var(--muted);margin-top:6px;">也可在下方输入框直接打一句话施展「自由奇招」，或输入「退出」收手。</div>
  `;
  el.querySelectorAll("[data-duel]").forEach((b) => {
    b.onclick = () => sendStep(b.getAttribute("data-duel"));
  });
}

async function sendStep(text) {
  const clean = (text || "").trim();
  if (!clean || state.busy) return;
  state.busy = true;
  $("btn-send").disabled = true;
  if (!clean.startsWith("/")) appendCard(clean, "user");
  try {
    const res = await rpc("step", { text: clean });
    if (res.view) state.view = res.view;
    if (res.save) persistAutoSave(res.save, res.view);

    if (res.kind === "battle_start" || res.kind === "duel_round") {
      state.duel = res.duel || null;
    } else if (res.kind === "battle_settled") {
      state.duel = null;
    }

    const body = (res.messages || []).filter(Boolean).join("\n");
    if (body) {
      const meta = res.minutes ? `${state.view?.clock_text || ""}（+${res.minutes}分）` : "";
      appendCard(body, res.ok ? "narration" : "system", meta);
    }
    renderView();
  } catch (err) {
    appendCard("执行出错：" + err.message, "system");
  } finally {
    state.busy = false;
    $("btn-send").disabled = false;
  }
}

/* ================= 底部抽屉与各功能面板 ================= */
function openSheet(title, renderFn) {
  $("sheet-title").textContent = title;
  const body = $("sheet-body");
  body.innerHTML = "";
  renderFn(body);
  $("sheet-backdrop").classList.remove("hidden");
}

function closeSheet() {
  $("sheet-backdrop").classList.add("hidden");
}

function openCharacterPicker() {
  openSheet("选择扮演角色（共 " + state.actors.length + " 人）", (body) => {
    const search = document.createElement("input");
    search.placeholder = "搜索角色名 / 身份 / 地点…";
    search.style.cssText = "width:100%;padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--bg);color:var(--text);";
    const listWrap = document.createElement("div");
    listWrap.style.cssText = "display:flex;flex-direction:column;gap:8px;";

    const renderList = (kw = "") => {
      listWrap.innerHTML = "";
      const q = kw.trim().toLowerCase();
      const matched = state.actors.filter((a) =>
        !q || a.name.toLowerCase().includes(q) || a.identity.toLowerCase().includes(q) || a.place.toLowerCase().includes(q)
      ).slice(0, 40);
      matched.forEach((a) => {
        const row = document.createElement("div");
        row.className = "list-item";
        row.innerHTML = `
          <div class="list-item-main">
            <div class="list-item-title">${esc(a.name)} <span class="badge">${esc(a.identity)}</span></div>
            <div class="list-item-sub">${esc(a.persona || a.place)}</div>
          </div>
          <button class="btn btn-primary btn-sm">选她</button>
        `;
        row.querySelector("button").onclick = async () => {
          closeSheet();
          const res = await rpc("newGame", { actor: a.name, cfg: state.apiCfg });
          persistAutoSave(res.save, res.view);
          enterGame(res.view, `你以「${a.name}」的身份踏入了幻想乡。`);
        };
        listWrap.appendChild(row);
      });
    };
    search.oninput = () => renderList(search.value);
    body.appendChild(search);
    body.appendChild(listWrap);
    renderList();
  });
}

async function openCalendarSheet(seasonKey = "") {
  const res = await rpc("calendar", { seasonKey });
  if (!res.ok) return;
  const g = res.grid;
  const seasons = ["spring", "summer", "autumn", "winter"];
  const sLabels = { spring: "春月", summer: "夏月", autumn: "秋月", winter: "冬月" };

  openSheet(`幻想乡四季日历 · 第${g.year}年 ${sLabels[g.season_key]}`, (body) => {
    const bar = document.createElement("div");
    bar.className = "cal-season-bar";
    bar.innerHTML = seasons.map((sk) =>
      `<button class="chip ${sk === g.season_key ? "active" : ""}" data-sk="${sk}">${sLabels[sk]}</button>`
    ).join("");
    bar.querySelectorAll("[data-sk]").forEach((b) => {
      b.onclick = () => openCalendarSheet(b.getAttribute("data-sk"));
    });
    body.appendChild(bar);

    const fc = document.createElement("div");
    fc.className = "scene-line";
    fc.textContent = "近三日天象：" + (g.forecast || []).join(" ｜ ");
    body.appendChild(fc);

    const grid = document.createElement("div");
    grid.className = "cal-grid";
    ["一", "二", "三", "四", "五", "六", "日"].forEach((wd) => {
      const h = document.createElement("div");
      h.className = "cal-wd";
      h.textContent = "周" + wd;
      grid.appendChild(h);
    });

    const detailBox = document.createElement("div");
    detailBox.className = "list-item";
    detailBox.style.display = "block";

    const showDay = (d) => {
      detailBox.innerHTML = `
        <div class="list-item-title">第${g.year}年 ${g.season}${d.dom}日 ${d.weekday_cn} · ${esc(d.weather)} · ${esc(d.moon)}</div>
        <div class="list-item-sub" style="margin-top:6px;white-space:pre-wrap;">${
          d.events.length ? d.events.map((e) => "· " + esc(e)).join("\n") : "· 暂无固定节庆或周期约定，可自由安排行程。"
        }</div>
      `;
    };

    g.days.forEach((d) => {
      const cell = document.createElement("button");
      cell.type = "button";
      cell.className = "cal-cell" + (d.is_today ? " today" : "");
      const marks = (d.has_festival ? "★" : "") + (d.has_monthly ? "◆" : (d.has_weekly ? "●" : "")) + (d.is_full_moon ? "○" : "");
      cell.innerHTML = `<span>${d.dom}</span><span class="cal-marks">${marks || "&nbsp;"}</span>`;
      cell.onclick = () => {
        grid.querySelectorAll(".cal-cell").forEach((c) => c.classList.remove("selected"));
        cell.classList.add("selected");
        showDay(d);
      };
      grid.appendChild(cell);
    });
    body.appendChild(grid);

    const legend = document.createElement("div");
    legend.style.cssText = "font-size:12px;color:var(--muted);text-align:center;";
    legend.textContent = "红框=今日  ★节庆  ◆月度日程  ●周常约定  ○满月（点日期查看详情）";
    body.appendChild(legend);
    body.appendChild(detailBox);
    showDay(g.days.find((d) => d.is_today) || g.days[0]);
  });
}

async function openShopSheet() {
  const res = await rpc("shopDetail");
  if (!res.ok) return;
  openSheet(`当地商铺（持有 ${res.coins} 文）`, (body) => {
    (res.bulletin || []).forEach((ln) => {
      const p = document.createElement("div");
      p.className = "scene-line";
      p.textContent = ln;
      body.appendChild(p);
    });
    (res.items || []).forEach((it) => {
      const row = document.createElement("div");
      row.className = "list-item";
      row.innerHTML = `
        <div class="list-item-main">
          <div class="list-item-title">${esc(it.label)} <span class="badge badge-gold">${it.final_price} 文</span></div>
          <div class="list-item-sub">余 ${it.stock_left}${it.effect_text ? " · " + esc(it.effect_text) : ""}</div>
        </div>
        <div style="display:flex;gap:5px;">
          <button class="btn btn-primary btn-sm" data-buy="now">买</button>
          <button class="btn btn-soft btn-sm" data-buy="pack">收包</button>
        </div>
      `;
      row.querySelector('[data-buy="now"]').onclick = async () => {
        await sendStep("/shop " + it.label);
        openShopSheet();
      };
      row.querySelector('[data-buy="pack"]').onclick = async () => {
        await sendStep("/shop " + it.label + " --pack");
        openShopSheet();
      };
      body.appendChild(row);
    });
    if ((res.bag_quotes || []).length) {
      const h = document.createElement("div");
      h.style.cssText = "font-weight:700;margin-top:8px;";
      h.textContent = "出售背包物品";
      body.appendChild(h);
      res.bag_quotes.forEach((b) => {
        const row = document.createElement("div");
        row.className = "list-item";
        row.innerHTML = `
          <div class="list-item-main">
            <div class="list-item-title">${esc(b.label)} → ${b.price} 文</div>
            <div class="list-item-sub">${b.cross_region ? "★跨区溢价 " : ""}${esc(b.reason)}</div>
          </div>
          <button class="btn btn-soft btn-sm">卖出</button>
        `;
        row.querySelector("button").onclick = async () => {
          await sendStep("/sell " + b.label);
          openShopSheet();
        };
        body.appendChild(row);
      });
    }
  });
}

function openSavesSheet(fromHome = false) {
  openSheet("存档管理", (body) => {
    if (!fromHome && state.lastSaveJson) {
      const saveBtn = document.createElement("button");
      saveBtn.className = "btn btn-primary";
      saveBtn.textContent = "立即新建手动存档";
      saveBtn.onclick = () => {
        const note = prompt("给这份存档起个备注（可留空）：", "") || "手动存档";
        addManualSave(note);
        openSavesSheet(false);
      };
      body.appendChild(saveBtn);
    }

    const list = listManualSaves();
    if (!list.length) {
      const empty = document.createElement("div");
      empty.className = "scene-line";
      empty.textContent = "暂无手动存档（每次行动都会自动保存最新进度）。";
      body.appendChild(empty);
    }
    list.forEach((s) => {
      const row = document.createElement("div");
      row.className = "list-item";
      row.innerHTML = `
        <div class="list-item-main">
          <div class="list-item-title">${esc(s.note)} · ${esc(s.actor)}</div>
          <div class="list-item-sub">${esc(s.clock)} · ${esc(s.place)} (${esc(s.ts)})</div>
        </div>
        <button class="btn btn-soft btn-sm">读取</button>
      `;
      row.querySelector("button").onclick = async () => {
        closeSheet();
        const res = await rpc("loadGame", { saveJson: s.saveJson, cfg: state.apiCfg });
        enterGame(res.view, `已读取存档：${s.note}`);
      };
      body.appendChild(row);
    });

    // 导出 / 导入 JSON 文本（方便朋友换机备份）
    const ioWrap = document.createElement("div");
    ioWrap.style.cssText = "display:flex;gap:8px;margin-top:8px;";
    ioWrap.innerHTML = `
      <button class="btn btn-soft btn-sm" style="flex:1;" id="btn-export-json">复制存档文本</button>
      <button class="btn btn-soft btn-sm" style="flex:1;" id="btn-import-json">导入存档文本</button>
    `;
    body.appendChild(ioWrap);
    ioWrap.querySelector("#btn-export-json").onclick = async () => {
      const raw = state.lastSaveJson || (JSON.parse(localStorage.getItem(STORAGE_AUTOSAVE) || "{}").saveJson || "");
      if (!raw) return alert("当前没有可导出的存档。");
      await navigator.clipboard.writeText(raw);
      alert("存档 JSON 已复制到剪贴板，可粘贴发给微信/备忘录保存！");
    };
    ioWrap.querySelector("#btn-import-json").onclick = async () => {
      const txt = prompt("请粘贴之前导出的存档 JSON 文本：");
      if (!txt) return;
      try {
        JSON.parse(txt);
        const res = await rpc("loadGame", { saveJson: txt, cfg: state.apiCfg });
        persistAutoSave(txt, res.view);
        closeSheet();
        enterGame(res.view, "已成功导入并读取存档！");
      } catch (e) {
        alert("导入失败：" + e.message);
      }
    };
  });
}

function openMoreSheet() {
  openSheet("更多功能", (body) => {
    const actions = [
      ["接取当地零工", () => { closeSheet(); sendStep("/job"); }],
      ["查看团体财政", () => { closeSheet(); sendStep("/group"); }],
      ["查看区域风波", () => { closeSheet(); sendStep("/situation"); }],
      ["查看人际关系", () => { closeSheet(); sendStep("/rel"); }],
      ["切换扮演角色", () => { closeSheet(); openCharacterPicker(); }],
      ["存档管理 / 导出备份", () => openSavesSheet(false)],
      ["返回首页修改 API 配置", () => {
        closeSheet();
        $("screen-game").classList.add("hidden");
        $("screen-home").classList.remove("hidden");
        refreshHomeSaves();
      }],
    ];
    actions.forEach(([label, fn]) => {
      const b = document.createElement("button");
      b.className = "btn btn-soft";
      b.textContent = label;
      b.onclick = fn;
      body.appendChild(b);
    });
  });
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ================= 启动与事件绑定 ================= */
window.addEventListener("DOMContentLoaded", async () => {
  syncApiUI();
  refreshHomeSaves();

  // 注册 PWA Service Worker（离线缓存）
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }

  // 首页 API 预设按钮
  $("api-presets").querySelectorAll("[data-preset]").forEach((chip) => {
    chip.onclick = () => {
      const p = PRESETS[chip.getAttribute("data-preset")];
      $("cfg-model").value = p.model;
      $("cfg-base").value = p.base;
      if (p.key !== undefined) $("cfg-key").value = p.key;
      $("api-status-msg").textContent = p.model ? `已填入 ${chip.textContent} 预设，粘贴密钥后点「保存配置」即可。` : "已切换为纯规则离线模式（0 延迟）。";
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
    $("api-status-msg").textContent = cfg.model ? "已保存大模型配置（仅存本机）。" : "已保存：纯规则离线模式。";
  };

  $("btn-test-api").onclick = async () => {
    const cfg = {
      model: $("cfg-model").value.trim(),
      base: $("cfg-base").value.trim(),
      key: $("cfg-key").value.trim(),
    };
    saveApiCfg(cfg);
    $("api-status-msg").textContent = "正在测试连通性…";
    try {
      const r = await rpc("testCfg", { cfg });
      $("api-status-msg").textContent = (r.ok ? "✅ " : "❌ ") + r.msg;
    } catch (e) {
      $("api-status-msg").textContent = "❌ 测试失败：" + e.message;
    }
  };

  $("btn-continue").onclick = async () => {
    const meta = JSON.parse(localStorage.getItem(STORAGE_AUTOSAVE) || "{}");
    if (!meta.saveJson) return;
    const res = await rpc("loadGame", { saveJson: meta.saveJson, cfg: state.apiCfg });
    state.lastSaveJson = meta.saveJson;
    enterGame(res.view, `欢迎回来，${meta.actor || "博丽灵梦"}。`);
  };

  $("btn-new-game").onclick = () => openCharacterPicker();
  $("btn-home-saves").onclick = () => openSavesSheet(true);
  $("btn-back-home").onclick = () => {
    $("screen-game").classList.add("hidden");
    $("screen-home").classList.remove("hidden");
    refreshHomeSaves();
  };

  $("sheet-close").onclick = closeSheet;
  $("sheet-backdrop").onclick = (ev) => { if (ev.target === $("sheet-backdrop")) closeSheet(); };

  $("input-form").onsubmit = (ev) => {
    ev.preventDefault();
    const val = $("cmd-input").value;
    $("cmd-input").value = "";
    sendStep(val);
  };

  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.onclick = () => {
      const tab = b.getAttribute("data-tab");
      if (tab === "cal") openCalendarSheet();
      else if (tab === "shop") openShopSheet();
      else if (tab === "biz") sendStep("/biz");
      else if (tab === "bag") sendStep("/bag");
      else if (tab === "quest") sendStep("/quest");
      else if (tab === "more") openMoreSheet();
    };
  });

  // 启动 Pyodide Worker
  initWorker();
  try {
    const data = await rpc("init");
    state.actors = data.actors || [];
    $("boot-bar").classList.add("hidden");
    $("btn-new-game").disabled = false;
    $("btn-home-saves").disabled = false;
    refreshHomeSaves();
  } catch (err) {
    $("boot-text").textContent = "初始化失败：" + err.message;
  }
});
