const PRESETS = [
  { brand: "Prusament", name: "Galaxy Black", hex: "#25252B", material: "PLA" },
  { brand: "Prusament", name: "Prusa Orange", hex: "#FF6600", material: "PLA" },
  { brand: "Prusament", name: "Pearl White", hex: "#F2F0EB", material: "PLA" },
  { brand: "Bambu Lab", name: "Jade White", hex: "#FFFFFF", material: "PLA" },
  { brand: "Bambu Lab", name: "Basic Black", hex: "#000000", material: "PLA" },
  { brand: "Bambu Lab", name: "Basic Red", hex: "#C12E1F", material: "PLA" },
  { brand: "Bambu Lab", name: "Bambu Green", hex: "#00AE42", material: "PLA" },
  { brand: "Bambu Lab", name: "Matte Latte Brown", hex: "#B7A582", material: "PLA" },
  { brand: "eSUN", name: "PLA+ Cold White", hex: "#F5F5F0", material: "PLA" },
  { brand: "eSUN", name: "PLA+ Black", hex: "#1A1A1A", material: "PLA" },
  { brand: "eSUN", name: "PLA+ Red", hex: "#D01012", material: "PLA" },
  { brand: "eSUN", name: "PLA+ Blue", hex: "#0066B3", material: "PLA" },
  { brand: "Sunlu", name: "PLA+ Black", hex: "#111111", material: "PLA" },
  { brand: "Sunlu", name: "PLA+ White", hex: "#F2F2F2", material: "PLA" },
  { brand: "Polymaker", name: "PolyTerra Peanut", hex: "#D8C4A8", material: "PLA" },
  { brand: "Snapmaker", name: "PLA White", hex: "#FFFFFF", material: "PLA" },
  { brand: "Snapmaker", name: "PLA Red", hex: "#E53935", material: "PLA" },
  { brand: "Snapmaker", name: "PLA Black", hex: "#212121", material: "PLA" },
];

const MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU", "PLA-CF", "其他"];

const $ = (sel) => document.querySelector(sel);

const spoolsEl = $("#spools");
const presetEl = $("#preset");
const versionEl = $("#version");
const resultsEl = $("#results");
const emptyEl = $("#empty");
const statusEl = $("#status");
const countEl = $("#result-count");
const progressEl = $("#progress");
const progressTextEl = $("#progress-text");
const hintEl = $("#hint");
const statsEl = $("#stats");

function hexForDisplay(value) {
  return (value || "#888888").toUpperCase();
}

function addSpool(color = "#FF6B2C", material = "PLA") {
  const row = document.createElement("div");
  row.className = "spool-row";
  row.innerHTML = `
    <input type="color" value="${color}" aria-label="耗材颜色" />
    <input type="text" value="${hexForDisplay(color)}" aria-label="颜色 HEX" maxlength="7" />
    <select aria-label="材料">${MATERIALS.map(
      (m) => `<option${m === material ? " selected" : ""}>${m}</option>`
    ).join("")}</select>
    <button class="remove" type="button" title="移除">×</button>
  `;
  const colorInput = row.querySelector('input[type="color"]');
  const textInput = row.querySelector('input[type="text"]');
  colorInput.addEventListener("input", () => {
    textInput.value = colorInput.value.toUpperCase();
  });
  textInput.addEventListener("input", () => {
    const v = textInput.value.trim();
    if (/^#?[0-9a-fA-F]{6}$/.test(v)) {
      colorInput.value = v.startsWith("#") ? v : "#" + v;
    }
  });
  row.querySelector(".remove").addEventListener("click", () => {
    row.remove();
    syncHint();
  });
  spoolsEl.appendChild(row);
  syncHint();
}

function collectSpools() {
  return Array.from(spoolsEl.querySelectorAll(".spool-row")).map((row) => {
    const hex = row.querySelector('input[type="color"]').value;
    return { color: hex, material: row.querySelector("select").value };
  });
}

function syncHint() {
  const n = spoolsEl.querySelectorAll(".spool-row").length;
  hintEl.textContent = n === 0 ? "至少添加一卷耗材。" : `当前 ${n} 卷耗材，模型用色数不会超过 ${n}。`;
}

function initPresets() {
  presetEl.innerHTML = `<option value="">从常见耗材快速添加…</option>`;
  PRESETS.forEach((p, i) => {
    const opt = document.createElement("option");
    opt.value = String(i);
    opt.textContent = `${p.brand} · ${p.name} (${p.hex})`;
    presetEl.appendChild(opt);
  });
  presetEl.addEventListener("change", () => {
    const idx = presetEl.value;
    if (idx === "") return;
    const p = PRESETS[Number(idx)];
    addSpool(p.hex, p.material);
    presetEl.value = "";
  });
  // start with four common spools
  ["#25252B", "#F2F0EB", "#C12E1F", "#0066B3"].forEach((c) => addSpool(c, "PLA"));
}

function deltaClass(value) {
  if (value <= 8) return "delta";
  if (value <= 16) return "delta";
  return "delta warn";
}

function formatMinutes(minutes) {
  if (!minutes) return "时长未知";
  if (minutes < 60) return `${Math.round(minutes)} 分钟`;
  const hours = minutes / 60;
  return hours >= 10 ? `${Math.round(hours)} 小时` : `${hours.toFixed(1)} 小时`;
}

function renderResults(data, elapsedMs) {
  resultsEl.innerHTML = "";
  const results = data.results || [];
  countEl.textContent = String(results.length);
  if (!results.length) {
    emptyEl.style.display = "block";
    emptyEl.innerHTML =
      data.candidates === 0
        ? `<p>模型库里还没有数据。请先点「抓取/刷新模型库」。</p>`
        : `<p>没有符合当前条件的模型。可以调高色差阈值、放宽时长或减少限制再试。</p>`;
    statusEl.textContent = `0 个结果 · 候选 ${data.candidates || 0} 个 · 用时 ${elapsedMs} ms`;
    return;
  }
  emptyEl.style.display = "none";
  statusEl.textContent = `返回 ${results.length} 个 · 候选 ${data.candidates} 个 · 过滤掉 ${data.filtered} 个 · 用时 ${elapsedMs} ms`;

  const frag = document.createDocumentFragment();
  results.forEach((item) => {
    const card = document.createElement("article");
    card.className = "card";
    const cover = item.thumb
      ? `<a class="cover" href="${item.url}" target="_blank" rel="noopener" style="background-image:url('${item.thumb}')"></a>`
      : `<span class="cover"></span>`;
    const swatches = (item.colors || [])
      .map((c) => `<span class="swatch" style="background:${c}" title="${c}"></span>`)
      .join("");
    const sourceLabel = item.source === "makerworld" ? "MakerWorld" : "Printables";
    card.innerHTML = `
      ${cover}
      <div class="body">
        <a class="title" href="${item.url}" target="_blank" rel="noopener">${item.title}</a>
        <div class="meta">
          <span class="chip src-${item.source}">${sourceLabel}</span>
          <span class="chip">${item.complexity}</span>
          ${item.material ? `<span class="chip">${item.material}</span>` : ""}
        </div>
        <div class="swatches">${swatches}</div>
        <div class="footer-row">
          <span>平均色差 <b class="${deltaClass(item.avg_delta_e)}">ΔE ${item.avg_delta_e}</b></span>
          <span>${item.weight_g ? Math.round(item.weight_g) + " g" : ""}</span>
        </div>
      </div>
    `;
    frag.appendChild(card);
  });
  resultsEl.appendChild(frag);
}

async function runSearch() {
  const spools = collectSpools();
  if (!spools.length) {
    syncHint();
    return;
  }
  const sources = Array.from(document.querySelectorAll(".source:checked")).map((el) => el.value);
  if (!sources.length) {
    statusEl.textContent = "请至少选择一个数据源。";
    return;
  }
  const mode = document.querySelector('input[name="mode"]:checked').value;
  const maxDelta = Number($("#max-delta").value);
  const maxHours = Number($("#max-minutes").value);
  const sort = $("#sort").value;
  const excludeSupport = $("#exclude-support").checked;
  const minColors = Number($("#min-colors").value);

  $("#search").disabled = true;
  statusEl.textContent = "搜索中…";
  const started = performance.now();
  try {
    const resp = await fetch("/api/search", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        spools,
        sources,
        mode,
        max_delta_e: maxDelta,
        max_minutes: maxHours > 0 ? maxHours * 60 : null,
        exclude_support: excludeSupport,
        min_colors: minColors,
        sort,
      }),
    });
    const data = await resp.json();
    renderResults(data, Math.round(performance.now() - started));
    refreshStats();
  } catch (err) {
    statusEl.textContent = "搜索失败：" + err;
  } finally {
    $("#search").disabled = false;
  }
}

function renderHarvest(job) {
  if (!job || job.status === "idle") {
    progressEl.hidden = true;
    return;
  }
  progressEl.hidden = false;
  const parts = Object.entries(job.per_source || {}).map(
    ([name, s]) => `${name}: ${s.with_colors}/${s.candidates || 0}`
  );
  progressTextEl.textContent =
    job.status === "running"
      ? `正在抓取模型详情… ${parts.join(" · ")}`
      : job.status === "done"
      ? `抓取完成：${parts.join(" · ")}`
      : "抓取失败";
  if (job.status !== "running") {
    setTimeout(() => (progressEl.hidden = true), 4000);
  }
}

async function runHarvest() {
  $("#harvest").disabled = true;
  statusEl.textContent = "开始抓取模型库…";
  try {
    let job = await (await fetch("/api/harvest", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({}),
    })).json();
    renderHarvest(job);
    while (job && job.status === "running") {
      await new Promise((r) => setTimeout(r, 2500));
      job = await (await fetch("/api/harvest/status")).json();
      renderHarvest(job);
      refreshStats();
    }
  } catch (err) {
    statusEl.textContent = "抓取失败：" + err;
  } finally {
    $("#harvest").disabled = false;
    refreshStats();
  }
}

async function refreshStats() {
  try {
    const stats = await (await fetch("/api/stats")).json();
    const parts = Object.entries(stats.models_by_source || {}).map(
      ([name, n]) => `${name} ${n}`
    );
    statsEl.textContent = parts.length ? `模型库：${parts.join(" · ")} 条带颜色模型` : "";
  } catch (err) {
    /* ignore */
  }
}

function bindControls() {
  $("#add-spool").addEventListener("click", () => addSpool());
  $("#search").addEventListener("click", runSearch);
  $("#harvest").addEventListener("click", runHarvest);
  $("#max-delta").addEventListener("input", (e) => {
    $("#delta-val").textContent = e.target.value;
  });
  $("#max-minutes").addEventListener("input", (e) => {
    const v = Number(e.target.value);
    $("#minutes-val").textContent = v === 0 ? "不限" : `${v} 小时`;
  });
  $("#min-colors").addEventListener("input", (e) => {
    $("#min-colors-val").textContent = e.target.value;
  });
}

async function init() {
  initPresets();
  bindControls();
  syncHint();
  try {
    const info = await (await fetch("/api/version")).json();
    versionEl.textContent = "version " + String(info.version).slice(0, 12);
    versionEl.title = info.version;
  } catch (err) {
    versionEl.textContent = "version unknown";
  }
  refreshStats();
}

init();
