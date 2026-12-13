/* 幻想乡日常 · 移动端前端控制器（完全对齐本地 ERA 体验：流式剧情、2×3快捷栏、奇遇卡、零命令行交互面板） */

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

/* ================= ERA 风格主界面渲染 ================= */
function enterGame(view, introNote) {
  state.view = view;
  state.duel = view.active_duel || null;
  $("screen-home").classList.add("hidden");
  $("screen-game").classList.remove("hidden");
  $("story-feed").innerHTML = "";
  if (introNote) appendNotice(introNote);
  appendSceneBanner(view);
  renderChrome();
}

function scrollFeed() {
  const feed = $("story-feed");
  feed.scrollTop = feed.scrollHeight;
}

function appendNotice(text) {
  if (!text) return;
  const div = document.createElement("div");
  div.className = "msg-card system";
  div.textContent = text;
  $("story-feed").appendChild(div);
  scrollFeed();
}

function appendSceneBanner(v) {
  if (!v) return;
  const loc = v.location || {};
  const clk = v.clock || {};
  const wth = v.weather || {};
  const actors = (v.actors_here || []);
  const objs = (v.objects_here || []);
  const conn = loc.connected_subs || [];
  const nbs = (loc.neighbors || []).slice(0, 4);
  const commits = v.commitments || [];

  const shownActors = actors.slice(0, 6).map((a) => {
    const sleep = a.awake ? "" : "·睡着";
    return `${a.name}(${a.rel_label}${a.rel >= 0 ? "+" : ""}${a.rel}${sleep})`;
  }).join("、") + (actors.length > 6 ? `、等 ${actors.length} 人` : "");

  const el = document.createElement("div");
  el.className = "scene-banner";
  el.innerHTML = `
    <div class="scene-banner-title">
      <span>${esc(loc.place || "")}·${esc(loc.sub || "")}</span>
      <span style="font-weight:400;font-size:12px;color:var(--muted);">${esc(v.clock_text || "")} · ${esc(wth.label || "")} · ${esc(clk.moon || "")}</span>
    </div>
    <div class="scene-line"><strong>同房：</strong>${esc(shownActors || "眼下空无一人")}</div>
    ${objs.length ? `<div class="scene-line"><strong>附近：</strong>${esc(objs.join("、"))}</div>` : ""}
    ${(conn.length || nbs.length) ? `
      <div class="inline-tags">
        ${conn.map((s) => `<button class="tag-btn" data-go="走到${esc(s)}">走到${esc(s)}</button>`).join("")}
        ${nbs.map((n) => `<button class="tag-btn" data-go="去${esc(n.place)}">去${esc(n.place)}(${n.minutes}分)</button>`).join("")}
      </div>` : ""}
    ${commits.length ? `<div class="scene-line" style="margin-top:4px;"><strong>约定：</strong>${esc(commits.join("；"))}</div>` : ""}
  `;
  el.querySelectorAll("[data-go]").forEach((b) => {
    b.onclick = () => sendStep(b.getAttribute("data-go"));
  });
  $("story-feed").appendChild(el);
  scrollFeed();
}

function appendTurnBlock(actionText, res) {
  const block = document.createElement("div");
  block.className = "turn-block";

  if (actionText && !actionText.startsWith("/")) {
    const echo = document.createElement("div");
    echo.className = "turn-action-echo";
    echo.textContent = "› " + actionText;
    block.appendChild(echo);
  }

  const divLine = document.createElement("div");
  divLine.className = "turn-divider";
  divLine.textContent = res.minutes ? `${res.clock || ""}（+${res.minutes}分）` : (res.clock || "");
  block.appendChild(divLine);

  (res.ambient || []).forEach((ln) => {
    const a = document.createElement("div");
    a.className = "turn-ambient";
    a.textContent = "· " + ln;
    block.appendChild(a);
  });

  if (res.narration) {
    const n = document.createElement("div");
    n.className = "turn-narration";
    n.textContent = res.narration;
    block.appendChild(n);
  }

  if (res.rumor) {
    const r = document.createElement("div");
    r.className = "turn-rumor";
    r.textContent = "[传闻] " + res.rumor;
    block.appendChild(r);
  }

  if (res.diffs && res.diffs.length) {
    const d = document.createElement("div");
    d.className = "turn-diffs";
    d.textContent = "▸ " + res.diffs.join("  │  ");
    block.appendChild(d);
  }

  $("story-feed").appendChild(block);

  if (res.encounter) {
    appendEncounterCard(res.encounter);
  }
  if (res.moved_place || res.moved_sub) {
    appendSceneBanner(res.view);
  }
  scrollFeed();
}

function appendEncounterCard(enc) {
  const card = document.createElement("div");
  card.className = "encounter-card";
  card.innerHTML = `
    <div class="encounter-title">【奇遇 · ${esc(enc.title || "")}】</div>
    <div class="turn-narration">${esc(enc.desc || "")}</div>
    <div class="enc-btns" style="display:flex;flex-direction:column;gap:6px;">
      ${(enc.choices || []).map((lbl, idx) =>
        `<button type="button" class="btn btn-soft btn-sm" style="justify-content:flex-start;" data-enc="${idx}">${idx + 1}) ${esc(lbl)}</button>`
      ).join("")}
      <button type="button" class="btn btn-soft btn-sm" style="justify-content:flex-start;color:var(--muted);" data-enc="-1">0) 装作没看见走开</button>
    </div>
  `;
  card.querySelectorAll("[data-enc]").forEach((btn) => {
    btn.onclick = async () => {
      card.querySelectorAll("button").forEach((b) => (b.disabled = true));
      const idx = parseInt(btn.getAttribute("data-enc"), 10);
      const r = await rpc("resolveEncounter", { idx });
      if (r.view) state.view = r.view;
      if (r.save) persistAutoSave(r.save, r.view);
      appendTurnBlock("", { clock: r.clock, narration: r.narration, diffs: r.diffs });
      renderChrome();
    };
  });
  $("story-feed").appendChild(card);
  scrollFeed();
}

function renderChrome() {
  const v = state.view;
  if (!v) return;
  const p = v.player || {};
  const loc = v.location || {};
  const clk = v.clock || {};
  const wth = v.weather || {};

  $("hud-loc").textContent = `${loc.place || ""}·${loc.sub || ""}`;
  $("hud-clock").textContent = `${clk.season || ""}${clk.dom || 1}日 ${clk.weekday_name || ""} ${String(clk.hh ?? 8).padStart(2, "0")}:${String(clk.mm ?? 0).padStart(2, "0")} · ${wth.label || ""}`;

  const satTag = (p.satiety ?? 60) < 50 ? `<span class="stat-pill">饱食 ${p.satiety}</span>` : "";
  const drunkTag = (p.drunk ?? 0) > 0 ? `<span class="stat-pill">醉 ${p.drunk}</span>` : "";
  $("hud-stats").innerHTML = [
    `<span class="stat-pill">${esc(p.name || "")}</span>`,
    `<span class="stat-pill">体力 ${p.body ?? 0}</span>`,
    `<span class="stat-pill">灵力 ${p.spirit ?? 0}</span>`,
    `<span class="stat-pill">心情 ${(p.mood ?? 0) >= 0 ? "+" : ""}${p.mood ?? 0}</span>`,
    satTag,
    drunkTag,
    `<span class="stat-pill">文 ${p.coins ?? 0}</span>`,
  ].filter(Boolean).join("");

  // 2×3 ERA 编号快捷栏
  const strip = $("choices-strip");
  strip.innerHTML = "";
  (v.choices || []).forEach((ch, idx) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice-item";
    b.innerHTML = `<span class="choice-num">${idx + 1}</span><span>${esc(ch.label)}</span>`;
    b.onclick = () => sendStep(ch.input, ch.label);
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

async function sendStep(text, displayLabel = "") {
  let clean = (text || "").trim();
  if (!clean || state.busy) return;

  // 支持直接输入 1~6 触发底部编号快捷项（与本地终端一致）
  if (!state.duel && /^[1-6]$/.test(clean) && state.view?.choices) {
    const ch = state.view.choices[parseInt(clean, 10) - 1];
    if (ch) {
      displayLabel = ch.label;
      clean = ch.input;
    }
  }

  state.busy = true;
  $("btn-send").disabled = true;
  try {
    const res = await rpc("step", { text: clean });
    if (res.view) state.view = res.view;
    if (res.save) persistAutoSave(res.save, res.view);

    if (res.kind === "battle_start" || res.kind === "duel_round") {
      state.duel = res.duel || res.view?.active_duel || null;
      const body = (res.messages || []).filter(Boolean).join("\n");
      if (body) appendTurnBlock(displayLabel || clean, { clock: res.clock, narration: body });
    } else if (res.kind === "battle_settled") {
      state.duel = null;
      const body = (res.messages || []).filter(Boolean).join("\n");
      if (body) appendTurnBlock("", { clock: res.clock, narration: body });
    } else if (res.kind === "turn" || res.kind === "encounter_result") {
      appendTurnBlock(displayLabel || clean, res);
    } else {
      const body = (res.messages || []).filter(Boolean).join("\n");
      if (body) appendNotice(body);
    }
    renderChrome();
  } catch (err) {
    appendNotice("执行出错：" + err.message);
  } finally {
    state.busy = false;
    $("btn-send").disabled = false;
  }
}

/* ================= 底部抽屉与全图形化交互面板（零命令行） ================= */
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

function openCharacterPicker(switchInGame = false) {
  openSheet(switchInGame ? "切换扮演角色" : "选择扮演角色（共 " + state.actors.length + " 人）", (body) => {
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
          if (switchInGame) {
            await sendStep("/as " + a.name);
            appendSceneBanner(state.view);
          } else {
            const res = await rpc("newGame", { actor: a.name, cfg: state.apiCfg });
            persistAutoSave(res.save, res.view);
            enterGame(res.view, `你现在是 ${a.name}。直接说话做事，或点选下方编号动作。`);
          }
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
    legend.textContent = "红框=今日  ★节庆  ◆月度日程  ●周常约定  ○满月";
    body.appendChild(legend);
    body.appendChild(detailBox);
    showDay(g.days.find((d) => d.is_today) || g.days[0]);
  });
}

async function openShopSheet() {
  const res = await rpc("shopDetail");
  if (!res.ok) return;
  openSheet(`${res.region} 招牌商铺（持有 ${res.coins} 文）`, (body) => {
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
      row.querySelector('[data-buy="now"]').onclick = async () => { await sendStep("/shop " + it.label); openShopSheet(); };
      row.querySelector('[data-buy="pack"]').onclick = async () => { await sendStep("/shop " + it.label + " --pack"); openShopSheet(); };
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
        row.querySelector("button").onclick = async () => { await sendStep("/sell " + b.label); openShopSheet(); };
        body.appendChild(row);
      });
    }
  });
}

async function openBizSheet() {
  const res = await rpc("bizDetail");
  if (!res.ok) return;
  openSheet(`产业经营（持有 ${res.coins} 文）`, (body) => {
    if (res.owned && res.owned.length) {
      res.owned.forEach((v) => {
        const card = document.createElement("div");
        card.className = "list-item";
        card.style.cssText = "display:block;";
        const st = v.status === "open" ? "营业中" : "已歇业";
        card.innerHTML = `
          <div class="list-item-title">${esc(v.name)} <span class="badge badge-gold">Lv${v.level} · ${st}</span></div>
          <div class="list-item-sub">@${esc(v.place)} · 口碑 ${v.reputation}/100 · 原料 ${(v.pantry || []).length}/12 · 日维护 ${v.daily_cost} 文 · 累计净赚 ${v.total_profit || 0} 文</div>
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">
            <button class="btn btn-primary btn-sm" data-act="tend">亲自照看</button>
            <button class="btn btn-soft btn-sm" data-act="toggle">${v.status === "open" ? "歇业" : "恢复营业"}</button>
            <button class="btn btn-soft btn-sm" data-act="upgrade">升级规模</button>
            <button class="btn btn-soft btn-sm" data-act="event">茶会造势</button>
            <button class="btn btn-soft btn-sm" data-act="strategy">切换策略</button>
          </div>
        `;
        card.querySelector('[data-act="tend"]').onclick = async () => { await sendStep("/biz tend " + v.name); openBizSheet(); };
        card.querySelector('[data-act="toggle"]').onclick = async () => { await sendStep("/biz toggle " + v.name); openBizSheet(); };
        card.querySelector('[data-act="upgrade"]').onclick = async () => { await sendStep("/biz upgrade " + v.name); openBizSheet(); };
        card.querySelector('[data-act="event"]').onclick = async () => { await sendStep("/biz event " + v.name); openBizSheet(); };
        card.querySelector('[data-act="strategy"]').onclick = async () => {
          const next = v.strategy === "budget" ? "standard" : (v.strategy === "standard" ? "premium" : "budget");
          await sendStep(`/biz strategy ${v.name} ${next}`);
          openBizSheet();
        };
        body.appendChild(card);
      });
    } else {
      const tip = document.createElement("div");
      tip.className = "scene-line";
      tip.textContent = "你名下还没有产业，可以一键启用原著本行，或在当前地点自由创业。";
      body.appendChild(tip);
    }

    if (res.native) {
      const btn = document.createElement("button");
      btn.className = "btn btn-primary";
      btn.textContent = `一键启用本行：${res.native.name}（启动 ${res.native.startup} 文）`;
      btn.onclick = async () => { await sendStep("/biz native"); openBizSheet(); };
      body.appendChild(btn);
    }

    if (res.home_upgrades && res.home_upgrades.length) {
      const h = document.createElement("div");
      h.style.cssText = "font-weight:700;margin-top:6px;";
      h.textContent = "居所永久设施";
      body.appendChild(h);
      res.home_upgrades.forEach((u) => {
        const row = document.createElement("div");
        row.className = "list-item";
        row.innerHTML = `
          <div class="list-item-main">
            <div class="list-item-title">${esc(u.label)} <span class="badge">${u.cost} 文</span></div>
            <div class="list-item-sub">${esc(u.desc)}</div>
          </div>
          <button class="btn btn-soft btn-sm">购置</button>
        `;
        row.querySelector("button").onclick = async () => { await sendStep("/biz home " + u.label); openBizSheet(); };
        body.appendChild(row);
      });
    }
  });
}

async function openBagSheet() {
  const res = await rpc("bagDetail");
  if (!res.ok) return;
  openSheet(`随身背包（${(res.bag || []).length} 件）`, (body) => {
    if (!(res.bag || []).length) {
      body.innerHTML = `<div class="scene-line">背包里空空如也。</div>`;
      return;
    }
    res.bag.forEach((it) => {
      const row = document.createElement("div");
      row.className = "list-item";
      row.innerHTML = `
        <div class="list-item-main">
          <div class="list-item-title">${esc(it.label)} <span class="badge">${esc(it.kind_label || "物件")}</span></div>
          <div class="list-item-sub">${esc(it.usage_tag || "")}</div>
        </div>
        <button class="btn btn-soft btn-sm">使用</button>
      `;
      row.querySelector("button").onclick = async () => {
        closeSheet();
        await sendStep("使用" + it.label);
      };
      body.appendChild(row);
    });
  });
}

async function openQuestSheet() {
  const res = await rpc("questDetail");
  if (!res.ok) return;
  openSheet("支线、零工与切磋", (body) => {
    // 1. 进行中支线
    const h1 = document.createElement("div");
    h1.style.fontWeight = "700";
    h1.textContent = "进行中的支线";
    body.appendChild(h1);
    if (res.active_quests && res.active_quests.length) {
      res.active_quests.forEach((q) => {
        const row = document.createElement("div");
        row.className = "list-item";
        row.style.display = "block";
        row.innerHTML = `
          <div class="list-item-title">${esc(q.title)} <span class="badge badge-accent">${esc(q.place)}</span></div>
          <div class="list-item-sub">${esc(q.reason || ("对手：" + q.enemy))}</div>
          ${q.here ? `
            <div style="display:flex;gap:6px;margin-top:8px;">
              <button class="btn btn-primary btn-sm" data-q="battle">符卡对决</button>
              <button class="btn btn-soft btn-sm" data-q="peace">和平调停</button>
            </div>` : ""}
        `;
        const b1 = row.querySelector('[data-q="battle"]');
        if (b1) b1.onclick = () => { closeSheet(); sendStep("/battle " + q.id); };
        const b2 = row.querySelector('[data-q="peace"]');
        if (b2) b2.onclick = () => { closeSheet(); sendStep("/peace " + q.id); };
        body.appendChild(row);
      });
    } else {
      const e = document.createElement("div");
      e.className = "scene-line";
      e.textContent = "眼下暂无已触发的支线风波；多在幻想乡走动，机缘到时自会有事找上门。";
      body.appendChild(e);
    }

    // 2. 当地轻量零工
    if (res.jobs && res.jobs.length) {
      const h2 = document.createElement("div");
      h2.style.cssText = "font-weight:700;margin-top:8px;";
      h2.textContent = `${res.place} 可接零工`;
      body.appendChild(h2);
      res.jobs.forEach((j) => {
        const row = document.createElement("div");
        row.className = "list-item";
        row.innerHTML = `
          <div class="list-item-main">
            <div class="list-item-title">${esc(j.label)}</div>
            <div class="list-item-sub">耗时 ${j.minutes} 分钟 · 报酬 ${j.pay} 文</div>
          </div>
          <button class="btn btn-soft btn-sm">接取</button>
        `;
        row.querySelector("button").onclick = () => { closeSheet(); sendStep("/job " + j.label); };
        body.appendChild(row);
      });
    }

    // 3. 同房即兴切磋
    if (res.here_actors && res.here_actors.length) {
      const h3 = document.createElement("div");
      h3.style.cssText = "font-weight:700;margin-top:8px;";
      h3.textContent = "同房邀约符卡切磋";
      body.appendChild(h3);
      const wrap = document.createElement("div");
      wrap.className = "inline-tags";
      res.here_actors.forEach((nm) => {
        const b = document.createElement("button");
        b.className = "chip";
        b.textContent = "切磋 · " + nm;
        b.onclick = () => { closeSheet(); sendStep("/battle " + nm); };
        wrap.appendChild(b);
      });
      body.appendChild(wrap);
    }
  });
}

async function openRelSheet() {
  const res = await rpc("relDetail");
  if (!res.ok) return;
  openSheet("人际关系与团体", (body) => {
    if (res.traits && res.traits.length) {
      const t = document.createElement("div");
      t.className = "scene-line";
      t.innerHTML = `<strong>当前名号：</strong>${esc(res.traits.join("、"))}`;
      body.appendChild(t);
    }
    if (res.has_group && res.group_lines) {
      const gcard = document.createElement("div");
      gcard.className = "list-item";
      gcard.style.display = "block";
      gcard.innerHTML = `<div class="list-item-title">所属团体</div><div class="list-item-sub" style="white-space:pre-wrap;margin-top:4px;">${esc(res.group_lines.join("\n"))}</div>`;
      body.appendChild(gcard);
    }
    (res.relations || []).forEach((r) => {
      const row = document.createElement("div");
      row.className = "list-item";
      row.innerHTML = `
        <div class="list-item-main">
          <div class="list-item-title">${esc(r.name)} <span class="badge">${esc(r.label)} ${r.aff >= 0 ? "+" : ""}${r.aff}</span></div>
          <div class="list-item-sub">在 ${esc(r.place)}${r.tags.length ? " · " + esc(r.tags.join("/")) : ""}</div>
        </div>
      `;
      body.appendChild(row);
    });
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
      alert("存档已复制到剪贴板，可粘贴保存备用！");
    };
    ioWrap.querySelector("#btn-import-json").onclick = async () => {
      const txt = prompt("请粘贴之前导出的存档文本：");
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
  openSheet("更多", (body) => {
    const actions = [
      ["人际关系与团体", () => openRelSheet()],
      ["重新查看当前场景", () => { closeSheet(); appendSceneBanner(state.view); }],
      ["切换扮演角色", () => openCharacterPicker(true)],
      ["存档管理 / 导出备份", () => openSavesSheet(false)],
      ["返回首页修改 API 设置", () => {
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

  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch(() => {});
  }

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

  $("btn-new-game").onclick = () => openCharacterPicker(false);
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
      else if (tab === "biz") openBizSheet();
      else if (tab === "bag") openBagSheet();
      else if (tab === "quest") openQuestSheet();
      else if (tab === "more") openMoreSheet();
    };
  });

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
