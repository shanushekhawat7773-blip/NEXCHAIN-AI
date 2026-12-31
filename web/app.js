/* NEXCHAIN AI — Fast, XSS-Safe Enterprise SPA Controller */
"use strict";

const PAGE_TITLES = {
  executive: "Executive Tower",
  orders: "Order Explorer",
  "delivery-risk": "Delivery Risk AI",
  explainability: "Explainable SHAP",
  "profit-leakage": "Profit Leakage",
  forecasting: "Demand Forecast",
  regional: "Regional Network",
  copilot: "AI Copilot",
  recommendations: "Recommendations",
};

const PALETTE = {
  cobalt: "#2563EB",
  teal: "#0D9488",
  amber: "#D97706",
  rose: "#E11D48",
  indigo: "#4F46E5",
  navy: "#0E2346",
  slate: "#64748B",
};

const state = {
  page: "executive",
  cache: {},
  charts: {},
  fcRegime: "stable",
  recsAll: [],
  loadedPages: new Set(),
  ordOffset: 0,
  ordLimit: 25,
  ordRows: [],
  ordTotal: 0,
};

function showToast(msg) {
  const wrap = document.getElementById("toast-container");
  if (!wrap) return;
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = msg;
  wrap.appendChild(t);
  setTimeout(() => { t.style.opacity = "0"; setTimeout(() => t.remove(), 220); }, 2600);
}

/* Neutralize CSV formula injection (=, +, -, @) per OWASP guidance */
function safeCsvCell(val) {
  let s = String(val ?? "");
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  if (/[",\n\r]/.test(s)) s = `"${s.replace(/"/g, '""')}"`;
  return s;
}

/* ---------- Security & Formatting Helpers ---------- */
function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtMoney(n, compact = false) {
  const num = Number(n || 0);
  const sign = num < 0 ? "-" : "";
  const abs = Math.abs(num);
  if (compact && abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(2)}M`;
  if (compact && abs >= 1e3) return `${sign}$${(abs / 1e3).toFixed(1)}K`;
  return `${sign}$${abs.toLocaleString("en-US", { maximumFractionDigits: abs >= 100 ? 0 : 2 })}`;
}

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-US");
}

function fmtPct(n, d = 2) {
  return `${Number(n || 0).toFixed(d)}%`;
}

function safeMarkdownToHtml(text) {
  const lines = String(text || "").split("\n");
  let html = "";
  let inList = false;
  for (const raw of lines) {
    const line = esc(raw)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`]+)`/g, "<code>$1</code>");
    if (line.startsWith("- ")) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${line.slice(2)}</li>`;
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      if (line.trim()) html += `<p style="margin:4px 0;">${line}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

/* ---------- Network Layer with Timing ---------- */
async function apiFetch(url, opts = {}) {
  const t0 = performance.now();
  const res = await fetch(url, opts);
  const dt = Math.round(performance.now() - t0);
  const badge = document.getElementById("latency-badge");
  if (badge) badge.textContent = `${dt} ms`;
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err.detail) msg = err.detail;
    } catch (_) { /* ignore */ }
    throw new Error(msg);
  }
  return res.json();
}

async function cachedGet(key, url) {
  if (state.cache[key]) return state.cache[key];
  const data = await apiFetch(url);
  state.cache[key] = data;
  return data;
}

function showError(msg) {
  const el = document.getElementById("global-error");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function hideError() {
  document.getElementById("global-error").classList.add("hidden");
}

/* ---------- Chart.js Theme & Lifecycle ---------- */
function chartTheme() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  return {
    text: dark ? "#CBD5E1" : "#475569",
    grid: dark ? "rgba(148,163,184,0.12)" : "rgba(15,23,42,0.06)",
    surface: dark ? "#0C1629" : "#FFFFFF",
    navy: dark ? "#60A5FA" : "#0E2346",
  };
}

function makeChart(id, config) {
  if (state.charts[id]) {
    state.charts[id].destroy();
    delete state.charts[id];
  }
  const canvas = document.getElementById(id);
  if (!canvas || typeof Chart === "undefined") return null;
  const th = chartTheme();
  Chart.defaults.color = th.text;
  Chart.defaults.font.family = "'Inter', sans-serif";
  Chart.defaults.font.size = 11;
  const baseOpts = {
    responsive: true,
    maintainAspectRatio: false,
    animation: { duration: 320 },
    plugins: {
      legend: {
        position: "top",
        align: "end",
        labels: { boxWidth: 10, boxHeight: 10, usePointStyle: true, color: th.text, padding: 12 },
      },
      tooltip: {
        backgroundColor: "#071226",
        titleColor: "#F8FAFC",
        bodyColor: "#E2E8F0",
        padding: 10,
        cornerRadius: 8,
      },
    },
  };
  const merged = {
    ...config,
    options: {
      ...baseOpts,
      ...(config.options || {}),
      plugins: { ...baseOpts.plugins, ...((config.options && config.options.plugins) || {}) },
    },
  };
  const ch = new Chart(canvas, merged);
  state.charts[id] = ch;
  return ch;
}

function renderKpis(containerId, items) {
  const el = document.getElementById(containerId);
  el.innerHTML = items.map(it => {
    const bar = (typeof it.barPct === "number")
      ? `<div class="kpi-bar"><div class="kpi-bar-fill" style="width:${Math.max(2, Math.min(100, it.barPct))}%"></div></div>`
      : "";
    return `
      <div class="kpi-card ${esc(it.accent || "")}">
        <div class="kpi-label">${esc(it.label)}</div>
        <div class="kpi-val">${esc(it.value)}</div>
        <div class="kpi-sub">${esc(it.sub || "")}</div>
        ${bar}
      </div>
    `;
  }).join("");
}

function renderTable(tableId, columns, rows, rowClassFn = null) {
  const el = document.getElementById(tableId);
  const thead = `<thead><tr>${columns.map(c => `<th>${esc(c.label)}</th>`).join("")}</tr></thead>`;
  const tbody = `<tbody>${rows.map(r => {
    const cls = rowClassFn ? rowClassFn(r) : "";
    return `<tr class="${esc(cls)}">${columns.map(c => `<td>${esc(c.fmt ? c.fmt(r[c.key], r) : (r[c.key] ?? "—"))}</td>`).join("")}</tr>`;
  }).join("")}</tbody>`;
  el.innerHTML = thead + tbody;
}

function fillSelect(id, options, placeholder = null) {
  const el = document.getElementById(id);
  if (!el) return;
  let html = placeholder ? `<option value="">${esc(placeholder)}</option>` : "";
  html += options.map(o => `<option value="${esc(o)}">${esc(o)}</option>`).join("");
  el.innerHTML = html;
}

/* ---------- Navigation ---------- */
function switchPage(page) {
  if (!PAGE_TITLES[page]) return;
  state.page = page;
  document.querySelectorAll(".page-view").forEach(v => v.classList.remove("active"));
  document.getElementById(`view-${page}`).classList.add("active");
  document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.page === page));
  document.getElementById("page-breadcrumb").textContent = PAGE_TITLES[page];
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("mobile-backdrop").classList.remove("open");
  hideError();
  ensurePageLoaded(page).catch(err => showError(`Failed loading ${PAGE_TITLES[page]}: ${err.message}`));
}

async function ensurePageLoaded(page) {
  if (state.loadedPages.has(page)) return;
  if (page === "executive") await loadExecutive();
  else if (page === "orders") await loadOrdersExplorer(true);
  else if (page === "delivery-risk") await loadDeliveryRisk();
  else if (page === "explainability") await loadExplainability();
  else if (page === "profit-leakage") await loadProfitability();
  else if (page === "forecasting") await loadForecasting();
  else if (page === "regional") await loadRegional();
  else if (page === "recommendations") await loadRecommendations();
  state.loadedPages.add(page);
}

/* ---------- VIEW 1: EXECUTIVE ---------- */
async function refreshExecutiveKpis() {
  const params = new URLSearchParams();
  const r = document.getElementById("f-region").value;
  const m = document.getElementById("f-mode").value;
  const c = document.getElementById("f-category").value;
  const s = document.getElementById("f-segment").value;
  if (r) params.append("region", r);
  if (m) params.append("shipping_mode", m);
  if (c) params.append("category", c);
  if (s) params.append("segment", s);
  const k = await apiFetch(`/api/v1/kpis${params.toString() ? "?" + params.toString() : ""}`);
  const lossOrderPct = k.total_orders > 0 ? (k.loss_making_orders / k.total_orders) * 100 : 0;
  renderKpis("exec-kpi-grid", [
    { label: "Total Orders", value: fmtNum(k.total_orders), sub: `${fmtNum(k.total_order_items)} line items`, accent: "navy" },
    { label: "Net Revenue", value: fmtMoney(k.total_revenue, true), sub: `Gross ${fmtMoney(k.gross_sales, true)}`, accent: "" },
    { label: "Total Profit", value: fmtMoney(k.total_profit, true), sub: `Margin ${fmtPct(k.profit_margin_pct)}`, accent: k.total_profit >= 0 ? "teal" : "rose", barPct: Math.max(0, k.profit_margin_pct * 2.5) },
    { label: "Avg Order Value", value: fmtMoney(k.avg_order_value), sub: "Net rev / order", accent: "navy" },
    { label: "Active Late Rate", value: fmtPct(k.active_late_rate_pct), sub: `On-time ${fmtPct(k.on_time_delivery_rate_pct)}`, accent: "amber", barPct: k.active_late_rate_pct },
    { label: "Loss-Making Orders", value: fmtNum(k.loss_making_orders), sub: `${fmtMoney(k.total_loss_amount, true)} loss`, accent: "rose", barPct: lossOrderPct },
  ]);
}

async function loadExecutive() {
  const [opts, monthly, modes, statuses, regions, cats] = await Promise.all([
    cachedGet("filterOpts", "/api/v1/analytics/filter-options"),
    cachedGet("v_monthly", "/api/v1/views/vw_monthly_delivery_performance?limit=100"),
    cachedGet("v_modes", "/api/v1/views/vw_shipping_mode_comparison?limit=20"),
    cachedGet("v_status", "/api/v1/views/vw_late_delivery_rate?limit=20"),
    cachedGet("v_regions", "/api/v1/views/vw_regional_order_performance?limit=50"),
    cachedGet("v_cats", "/api/v1/views/vw_product_category_profitability?limit=60"),
  ]);

  fillSelect("f-region", opts.regions, "All Regions (23)");
  fillSelect("f-mode", opts.shipping_modes, "All Modes (4)");
  fillSelect("f-category", opts.categories, "All Categories (50)");
  fillSelect("f-segment", opts.segments, "All Segments (3)");

  await refreshExecutiveKpis();
  const th = chartTheme();

  // Monthly Revenue & Profit combo
  const mRows = monthly.rows;
  makeChart("chart-monthly-rev", {
    type: "bar",
    data: {
      labels: mRows.map(r => r.order_year_month),
      datasets: [
        { label: "Net Revenue ($)", data: mRows.map(r => r.net_revenue), backgroundColor: "rgba(37,99,235,0.78)", borderRadius: 4, yAxisID: "y" },
        { label: "Total Profit ($)", type: "line", data: mRows.map(r => r.total_profit), borderColor: PALETTE.teal, backgroundColor: PALETTE.teal, borderWidth: 2.3, pointRadius: 2, tension: 0.3, yAxisID: "y1" },
      ],
    },
    options: {
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } },
        y: { grid: { color: th.grid }, ticks: { callback: v => fmtMoney(v, true) } },
        y1: { position: "right", grid: { display: false }, ticks: { callback: v => fmtMoney(v, true) } },
      },
    },
  });

  // Active late rate trend
  makeChart("chart-monthly-late", {
    type: "line",
    data: {
      labels: mRows.map(r => r.order_year_month),
      datasets: [{
        label: "Active Late Rate (%)",
        data: mRows.map(r => r.active_late_rate_pct),
        borderColor: PALETTE.amber,
        backgroundColor: "rgba(217,119,6,0.14)",
        fill: true,
        borderWidth: 2.4,
        pointRadius: 2,
        tension: 0.32,
      }],
    },
    options: { scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } }, y: { min: 40, max: 70, grid: { color: th.grid }, ticks: { callback: v => `${v}%` } } } },
  });

  // Shipping modes
  const sm = [...modes.rows].sort((a, b) => b.active_late_rate_pct - a.active_late_rate_pct);
  makeChart("chart-exec-mode", {
    type: "bar",
    data: {
      labels: sm.map(r => r.shipping_mode),
      datasets: [{
        label: "Active Late Rate (%)",
        data: sm.map(r => r.active_late_rate_pct),
        backgroundColor: sm.map(r => r.active_late_rate_pct >= 75 ? PALETTE.rose : r.active_late_rate_pct >= 45 ? PALETTE.amber : PALETTE.teal),
        borderRadius: 6,
      }],
    },
    options: { plugins: { legend: { display: false } }, scales: { x: { grid: { display: false } }, y: { max: 110, grid: { color: th.grid }, ticks: { callback: v => `${v}%` } } } },
  });

  // Status donut
  const colorMap = { "Late delivery": PALETTE.rose, "Advance shipping": PALETTE.teal, "Shipping on time": PALETTE.cobalt, "Shipping canceled": "#94A3B8" };
  makeChart("chart-exec-status", {
    type: "doughnut",
    data: {
      labels: statuses.rows.map(r => r.delivery_status),
      datasets: [{ data: statuses.rows.map(r => r.order_items), backgroundColor: statuses.rows.map(r => colorMap[r.delivery_status] || PALETTE.slate), borderWidth: 0 }],
    },
    options: { cutout: "62%", plugins: { legend: { position: "right" } } },
  });

  // Top 10 regions by late rate
  const topR = [...regions.rows].sort((a, b) => b.active_late_rate_pct - a.active_late_rate_pct).slice(0, 10);
  makeChart("chart-exec-regions", {
    type: "bar",
    data: {
      labels: topR.map(r => r.order_region),
      datasets: [{ label: "Active Late %", data: topR.map(r => r.active_late_rate_pct), backgroundColor: th.navy, borderRadius: 5 }],
    },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { min: 50, max: 64, grid: { color: th.grid }, ticks: { callback: v => `${v}%` } }, y: { grid: { display: false } } } },
  });

  // Top 10 categories by profit
  const topC = [...cats.rows].sort((a, b) => b.total_profit - a.total_profit).slice(0, 10);
  makeChart("chart-exec-cats", {
    type: "bar",
    data: {
      labels: topC.map(r => r.category_name),
      datasets: [{ label: "Total Profit ($)", data: topC.map(r => r.total_profit), backgroundColor: PALETTE.teal, borderRadius: 5 }],
    },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { grid: { color: th.grid }, ticks: { callback: v => fmtMoney(v, true) } }, y: { grid: { display: false } } } },
  });
}

/* ---------- VIEW 2: DELIVERY RISK AI ---------- */
async function loadDeliveryRisk() {
  const meta = await cachedGet("modelMeta", "/api/v1/models/metadata");
  const champ = meta.champion_model;
  const tm = meta.model_results[champ].test_metrics_05;
  const tuned = meta.model_results[champ].test_metrics_tuned;
  const sp = meta.split_strategy;

  renderKpis("ml-kpi-grid", [
    { label: "Champion Model", value: champ.toUpperCase(), sub: "Val-selected", accent: "navy" },
    { label: "Test ROC-AUC", value: tm.roc_auc.toFixed(4), sub: `PR-AUC ${tm.pr_auc.toFixed(4)}`, accent: "teal" },
    { label: "F1 (t=0.50)", value: tm.f1.toFixed(4), sub: `Tuned ${tuned.f1.toFixed(4)}`, accent: "" },
    { label: "Brier Score", value: tm.brier_score.toFixed(4), sub: `ECE ${tm.ece.toFixed(4)}`, accent: "amber" },
    { label: "Test Orders", value: fmtNum(sp.test_rows), sub: `Late ${sp.test_late_rate_pct}%`, accent: "navy" },
  ]);

  const fo = meta.feature_options;
  fillSelect("p-mode", fo.shipping_mode);
  fillSelect("p-market", fo.market);
  fillSelect("p-region", fo.order_region);
  fillSelect("p-segment", fo.customer_segment);
  fillSelect("p-payment", fo.payment_type);
  fillSelect("p-dept", fo.department_name);
  fillSelect("p-cat", fo.category_name);
  fillSelect("p-country", fo.customer_country);

  // Benchmark table
  const bRows = Object.entries(meta.model_results).map(([name, res]) => ({
    name,
    val_auc: res.val_metrics_05.roc_auc,
    test_auc: res.test_metrics_05.roc_auc,
    pr_auc: res.test_metrics_05.pr_auc,
    precision: res.test_metrics_05.precision,
    recall: res.test_metrics_05.recall,
    f1: res.test_metrics_05.f1,
    thr: res.val_tuned_threshold,
    f1_t: res.test_metrics_tuned.f1,
    brier: res.test_metrics_05.brier_score,
  })).sort((a, b) => b.test_auc - a.test_auc);

  renderTable("ml-benchmark-table", [
    { key: "name", label: "Model", fmt: v => v.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase()) },
    { key: "val_auc", label: "Val AUC", fmt: v => v.toFixed(4) },
    { key: "test_auc", label: "Test AUC", fmt: v => v.toFixed(4) },
    { key: "pr_auc", label: "PR-AUC", fmt: v => v.toFixed(4) },
    { key: "precision", label: "Precision", fmt: v => v.toFixed(4) },
    { key: "recall", label: "Recall", fmt: v => v.toFixed(4) },
    { key: "f1", label: "F1 (0.50)", fmt: v => v.toFixed(4) },
    { key: "thr", label: "Opt Thr", fmt: v => v.toFixed(2) },
    { key: "f1_t", label: "F1 (Tuned)", fmt: v => v.toFixed(4) },
    { key: "brier", label: "Brier", fmt: v => v.toFixed(4) },
  ], bRows, r => r.name === champ ? "champ-row" : "");

  // Curves
  const colors = [PALETTE.cobalt, PALETTE.teal, PALETTE.amber, PALETTE.indigo];
  const entries = Object.entries(meta.model_results);
  const th = chartTheme();

  makeChart("chart-roc", {
    type: "line",
    data: {
      datasets: [
        ...entries.map(([n, r], i) => ({
          label: n.replace(/_/g, " "),
          data: r.test_metrics_05.roc_curve.fpr.map((x, idx) => ({ x, y: r.test_metrics_05.roc_curve.tpr[idx] })),
          borderColor: colors[i % colors.length], borderWidth: 2, pointRadius: 0, fill: false,
        })),
        { label: "Random", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], borderColor: "#94A3B8", borderDash: [5, 5], borderWidth: 1.5, pointRadius: 0 },
      ],
    },
    options: { scales: { x: { type: "linear", min: 0, max: 1, grid: { color: th.grid } }, y: { min: 0, max: 1, grid: { color: th.grid } } } },
  });

  makeChart("chart-pr", {
    type: "line",
    data: {
      datasets: entries.map(([n, r], i) => ({
        label: n.replace(/_/g, " "),
        data: r.test_metrics_05.pr_curve.recall.map((x, idx) => ({ x, y: r.test_metrics_05.pr_curve.precision[idx] })),
        borderColor: colors[i % colors.length], borderWidth: 2, pointRadius: 0, fill: false,
      })),
    },
    options: { scales: { x: { type: "linear", min: 0, max: 1, grid: { color: th.grid } }, y: { min: 0, max: 1, grid: { color: th.grid } } } },
  });

  makeChart("chart-cal", {
    type: "line",
    data: {
      datasets: [
        ...entries.map(([n, r], i) => ({
          label: n.replace(/_/g, " "),
          data: r.test_metrics_05.calibration_curve.mean_predicted.map((x, idx) => ({ x, y: r.test_metrics_05.calibration_curve.fraction_positive[idx] })),
          borderColor: colors[i % colors.length], borderWidth: 2, pointRadius: 3, fill: false,
        })),
        { label: "Perfect", data: [{ x: 0, y: 0 }, { x: 1, y: 1 }], borderColor: "#94A3B8", borderDash: [5, 5], borderWidth: 1.5, pointRadius: 0 },
      ],
    },
    options: { scales: { x: { type: "linear", min: 0, max: 1, grid: { color: th.grid } }, y: { min: 0, max: 1, grid: { color: th.grid } } } },
  });

  const abl = meta.sla_ablation_test;
  document.getElementById("ablation-callout").innerHTML =
    `<strong>SLA Ablation Proof (Zero-Leakage Scientific Check):</strong> Removing <code>shipping_mode</code>, <code>days_for_shipment_scheduled</code>, and <code>is_priority_shipping</code> drops test ROC-AUC from <strong>${tm.roc_auc.toFixed(4)}</strong> to <strong>${abl.metrics.roc_auc.toFixed(4)}</strong> (PR-AUC ${abl.metrics.pr_auc.toFixed(4)}). ${esc(abl.interpretation)}`;
}

async function handlePredictSubmit(e) {
  e.preventDefault();
  const btn = document.getElementById("predict-btn");
  btn.disabled = true;
  btn.textContent = "Scoring...";
  hideError();
  try {
    const payload = {
      shipping_mode: document.getElementById("p-mode").value,
      market: document.getElementById("p-market").value,
      order_region: document.getElementById("p-region").value,
      customer_segment: document.getElementById("p-segment").value,
      payment_type: document.getElementById("p-payment").value,
      department_name: document.getElementById("p-dept").value,
      category_name: document.getElementById("p-cat").value,
      customer_country: document.getElementById("p-country").value,
      customer_state_clean: "CA",
      unit_price: Number(document.getElementById("p-price").value),
      quantity: Number(document.getElementById("p-qty").value),
      discount_rate: Number(document.getElementById("p-disc").value) / 100,
      order_date: document.getElementById("p-date").value.trim(),
    };
    const res = await apiFetch("/api/v1/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const pct = res.late_delivery_probability_pct;
    const arc = document.getElementById("gauge-arc");
    const circ = 314.16;
    arc.style.strokeDashoffset = String(circ * (1 - pct / 100));
    arc.style.stroke = pct >= 75 ? PALETTE.rose : pct >= 50 ? PALETTE.amber : PALETTE.teal;
    document.getElementById("gauge-pct").textContent = `${pct.toFixed(1)}%`;

    const badge = document.getElementById("pred-tier-badge");
    badge.textContent = res.risk_classification;
    badge.className = `badge badge-${res.risk_tier}`;

    document.getElementById("pred-actions").innerHTML = res.suggested_actions.map(a => `<li>${esc(a)}</li>`).join("");

    const factors = [...(res.major_contributing_factors || [])].sort((a, b) => Math.abs(b.shap_contribution) - Math.abs(a.shap_contribution));
    const th = chartTheme();
    makeChart("chart-local-shap", {
      type: "bar",
      data: {
        labels: factors.map(f => `${f.feature} = ${f.value}`),
        datasets: [{
          label: "SHAP Log-Odds",
          data: factors.map(f => f.shap_contribution),
          backgroundColor: factors.map(f => f.shap_contribution > 0 ? PALETTE.rose : PALETTE.teal),
          borderRadius: 4,
        }],
      },
      options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { grid: { color: th.grid } }, y: { grid: { display: false } } } },
    });
  } catch (err) {
    showError(`Prediction failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Live Risk Prediction";
  }
}

function getPredictPayload() {
  return {
    shipping_mode: document.getElementById("p-mode").value,
    market: document.getElementById("p-market").value,
    order_region: document.getElementById("p-region").value,
    customer_segment: document.getElementById("p-segment").value,
    payment_type: document.getElementById("p-payment").value,
    department_name: document.getElementById("p-dept").value,
    category_name: document.getElementById("p-cat").value,
    customer_country: document.getElementById("p-country").value,
    customer_state_clean: "CA",
    unit_price: Number(document.getElementById("p-price").value),
    quantity: Number(document.getElementById("p-qty").value),
    discount_rate: Number(document.getElementById("p-disc").value) / 100,
    order_date: document.getElementById("p-date").value.trim(),
  };
}

async function handleCompareModes() {
  const btn = document.getElementById("compare-modes-btn");
  const panel = document.getElementById("mode-compare-panel");
  btn.disabled = true;
  btn.textContent = "Simulating...";
  hideError();
  try {
    const res = await apiFetch("/api/v1/predict/compare-modes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(getPredictPayload()),
    });
    const rows = res.comparisons.map(c => {
      const col = c.late_delivery_probability_pct >= 75 ? PALETTE.rose : c.late_delivery_probability_pct >= 50 ? PALETTE.amber : PALETTE.teal;
      return `
        <div class="mc-row">
          <div><strong>${esc(c.shipping_mode)}</strong> <span class="muted small">(${c.scheduled_days}d)</span></div>
          <div class="mc-track"><div class="mc-fill" style="width:${Math.max(2, c.late_delivery_probability_pct)}%;background:${col}"></div></div>
          <div class="mono" style="text-align:right;font-weight:700;">${c.late_delivery_probability_pct.toFixed(1)}%</div>
          <span class="badge badge-${esc(c.risk_tier)}" style="text-align:center;">${esc(c.risk_tier)}</span>
        </div>
      `;
    }).join("");
    panel.innerHTML = `
      <div class="mc-head">
        <strong>What-If SLA Simulator · Best Option: <span style="color:var(--teal);">${esc(res.recommended_mode)}</span></strong>
        <span class="tag tag-teal">Up to −${res.max_risk_reduction_pct.toFixed(1)} pp Risk</span>
      </div>
      ${rows}
      <p class="muted small mt-8" style="margin-bottom:0;">${esc(res.disclaimer)}</p>
    `;
    panel.classList.remove("hidden");
    showToast(`Compared 4 shipping tiers — lowest risk: ${res.recommended_mode}`);
  } catch (err) {
    showError(`Mode comparison failed: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "Compare All 4 Modes";
  }
}

/* ---------- VIEW 9: ORDER EXPLORER ---------- */
async function loadOrdersExplorer(resetOffset = false) {
  if (resetOffset) state.ordOffset = 0;
  const params = new URLSearchParams({
    limit: String(state.ordLimit),
    offset: String(state.ordOffset),
    sort: document.getElementById("ord-sort").value,
  });
  const s = document.getElementById("ord-search").value.trim();
  const m = document.getElementById("ord-mode").value;
  if (s) params.append("search", s);
  if (m) params.append("shipping_mode", m);
  if (document.getElementById("ord-loss-only").checked) params.append("loss_only", "true");
  if (document.getElementById("ord-late-only").checked) params.append("late_only", "true");

  const data = await apiFetch(`/api/v1/orders/explorer?${params.toString()}`);
  state.ordRows = data.rows || [];
  state.ordTotal = data.total_rows || 0;
  const pageNum = Math.floor(state.ordOffset / state.ordLimit) + 1;
  const totalPages = Math.max(1, Math.ceil(state.ordTotal / state.ordLimit));
  document.getElementById("ord-count-label").textContent = `Orders (${fmtNum(state.ordTotal)} matched)`;
  document.getElementById("ord-page-info").textContent = `Page ${pageNum} / ${fmtNum(totalPages)}`;
  document.getElementById("ord-prev").disabled = state.ordOffset <= 0;
  document.getElementById("ord-next").disabled = state.ordOffset + state.ordLimit >= state.ordTotal;

  renderTable("ord-table", [
    { key: "order_id", label: "Order ID" },
    { key: "order_date", label: "Date", fmt: v => String(v || "").slice(0, 10) },
    { key: "order_region", label: "Region" },
    { key: "order_country", label: "Country" },
    { key: "shipping_mode", label: "Mode" },
    { key: "delivery_status", label: "Status" },
    { key: "item_count", label: "Items" },
    { key: "net_revenue", label: "Net Rev", fmt: v => fmtMoney(v) },
    { key: "order_profit", label: "Profit / Loss", fmt: v => fmtMoney(v) },
    { key: "profit_margin_pct", label: "Margin %", fmt: v => fmtPct(v) },
  ], state.ordRows);
}

function exportOrdersCsv() {
  if (!state.ordRows.length) {
    showToast("No rows to export.");
    return;
  }
  const cols = ["order_id", "order_date", "order_region", "order_country", "shipping_mode", "delivery_status", "customer_segment", "item_count", "net_revenue", "order_profit", "profit_margin_pct"];
  const lines = [cols.join(",")];
  for (const r of state.ordRows) {
    lines.push(cols.map(c => safeCsvCell(r[c])).join(","));
  }
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `nexchain_orders_page_${Math.floor(state.ordOffset / state.ordLimit) + 1}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
  showToast(`Exported ${state.ordRows.length} orders to CSV`);
}

/* ---------- COMMAND PALETTE (Ctrl+K) ---------- */
const CMD_ACTIONS = [
  { label: "Executive Tower", cat: "View", run: () => switchPage("executive") },
  { label: "Order-Level P&L Explorer", cat: "View", run: () => switchPage("orders") },
  { label: "Delivery Risk AI & What-If Simulator", cat: "View", run: () => switchPage("delivery-risk") },
  { label: "Explainable AI (SHAP)", cat: "View", run: () => switchPage("explainability") },
  { label: "Profit Leakage Intelligence", cat: "View", run: () => switchPage("profit-leakage") },
  { label: "Demand Forecasting Engine", cat: "View", run: () => switchPage("forecasting") },
  { label: "Regional Supply Chain Network", cat: "View", run: () => switchPage("regional") },
  { label: "AI Supply Chain Copilot", cat: "View", run: () => switchPage("copilot") },
  { label: "Business Recommendations", cat: "View", run: () => switchPage("recommendations") },
  { label: "Toggle Midnight / Daylight Theme", cat: "Action", run: () => toggleTheme() },
  { label: "Print / Save Executive PDF Brief", cat: "Action", run: () => window.print() },
  { label: "Ask Copilot: Which shipping mode performs best?", cat: "Copilot", run: () => { switchPage("copilot"); sendCopilotQuestion("Which shipping mode performs best?"); } },
  { label: "Ask Copilot: Which region is losing the most profit?", cat: "Copilot", run: () => { switchPage("copilot"); sendCopilotQuestion("Which region is losing the most profit?"); } },
  { label: "Open FastAPI Swagger Docs (/docs)", cat: "API", run: () => window.open("/docs", "_blank", "noopener") },
];

function openCmdPalette() {
  const modal = document.getElementById("cmd-modal");
  const inp = document.getElementById("cmd-input");
  modal.classList.remove("hidden");
  inp.value = "";
  renderCmdList("");
  inp.focus();
}

function closeCmdPalette() {
  document.getElementById("cmd-modal").classList.add("hidden");
}

function renderCmdList(query) {
  const q = query.trim().toLowerCase();
  const filtered = CMD_ACTIONS.filter(a => !q || a.label.toLowerCase().includes(q) || a.cat.toLowerCase().includes(q));
  const listEl = document.getElementById("cmd-list");
  if (!filtered.length) {
    listEl.innerHTML = `<div class="muted small" style="padding:14px;text-align:center;">No commands match "${esc(query)}".</div>`;
    return;
  }
  listEl.innerHTML = filtered.map((a, i) => `
    <button type="button" class="cmd-item ${i === 0 ? "selected" : ""}" data-cmd-idx="${CMD_ACTIONS.indexOf(a)}">
      <span>${esc(a.label)}</span>
      <span class="cmd-cat">${esc(a.cat)}</span>
    </button>
  `).join("");
  listEl.querySelectorAll(".cmd-item").forEach(btn => {
    btn.addEventListener("click", () => {
      closeCmdPalette();
      CMD_ACTIONS[Number(btn.dataset.cmdIdx)].run();
    });
  });
}

/* ---------- VIEW 3: EXPLAINABILITY (SHAP) ---------- */
async function loadExplainability() {
  const [shap, meta] = await Promise.all([
    cachedGet("shapGlobal", "/api/v1/models/shap"),
    cachedGet("modelMeta", "/api/v1/models/metadata"),
  ]);
  const topG = shap.grouped_importance[0];
  renderKpis("shap-kpi-grid", [
    { label: "Explained Model", value: String(shap.explained_model).toUpperCase(), sub: shap.method, accent: "navy" },
    { label: "Top Driver", value: topG.feature_group.replace(/_/g, " "), sub: `${topG.share_pct}% global share`, accent: "rose" },
    { label: "Test Sample Size", value: fmtNum(shap.sample_size), sub: "Chronological holdout", accent: "" },
    { label: "Base Log-Odds", value: shap.base_value_log_odds.toFixed(4), sub: "Baseline expected output", accent: "teal" },
  ]);

  const th = chartTheme();
  const g10 = shap.grouped_importance.slice(0, 10);
  makeChart("chart-shap-grouped", {
    type: "bar",
    data: {
      labels: g10.map(g => g.feature_group),
      datasets: [{ label: "Share of Mean |SHAP| (%)", data: g10.map(g => g.share_pct), backgroundColor: th.navy, borderRadius: 5 }],
    },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { grid: { color: th.grid }, ticks: { callback: v => `${v}%` } }, y: { grid: { display: false } } } },
  });

  const e12 = shap.top_encoded_features.slice(0, 12);
  makeChart("chart-shap-signed", {
    type: "bar",
    data: {
      labels: e12.map(e => e.feature),
      datasets: [{
        label: "Mean Signed SHAP",
        data: e12.map(e => e.mean_signed_shap),
        backgroundColor: e12.map(e => e.mean_signed_shap > 0 ? PALETTE.rose : PALETTE.teal),
        borderRadius: 5,
      }],
    },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { grid: { color: th.grid } }, y: { grid: { display: false } } } },
  });

  renderTable("shap-diag-table", [
    { key: "shipping_mode", label: "Shipping Mode" },
    { key: "n_test", label: "Test Orders", fmt: fmtNum },
    { key: "actual_late_rate_pct", label: "Actual Late %", fmt: v => fmtPct(v) },
    { key: "avg_predicted_prob_pct", label: "Avg Pred %", fmt: v => fmtPct(v) },
    { key: "min_prob_pct", label: "Min Pred %", fmt: v => fmtPct(v) },
    { key: "max_prob_pct", label: "Max Pred %", fmt: v => fmtPct(v) },
  ], meta.test_diagnostics_by_shipping_mode);
}

/* ---------- VIEW 4: PROFIT LEAKAGE ---------- */
async function loadProfitability() {
  const data = await cachedGet("profitability", "/api/v1/analytics/profitability");
  const s = data.summary;
  renderKpis("prof-kpi-grid", [
    { label: "Total Loss Exposure", value: fmtMoney(s.total_loss_amount, true), sub: "Negative-profit items", accent: "rose" },
    { label: "Loss-Making Orders", value: fmtNum(s.loss_making_orders), sub: `${s.loss_making_orders_pct}% of orders`, accent: "rose" },
    { label: "Loss-Making Items", value: fmtNum(s.loss_making_items), sub: `${s.loss_making_items_pct}% of items`, accent: "amber" },
    { label: "Low-Margin (0–5%)", value: fmtNum(s.low_margin_items), sub: "Thin contribution", accent: "amber" },
    { label: "Net Margin", value: fmtPct(s.profit_margin_net_pct), sub: fmtMoney(s.total_profit, true), accent: "teal" },
  ]);

  const st = data.statistical_tests;
  document.getElementById("prof-stat-banner").innerHTML =
    `<strong>Statistical Causality Check (Honest Data Evidence):</strong> Pearson <code>r</code> (Late vs. Profit) = <strong>${st.pearson_r_late_vs_profit}</strong> (p=${st.pearson_p_late_vs_profit}) · Welch t-test Late (<strong>${fmtMoney(st.mean_profit_late)}</strong>) vs. On-Time (<strong>${fmtMoney(st.mean_profit_ontime)}</strong>), p=${st.late_vs_ontime_profit_p_value} · Discount vs. Loss <code>r</code> = <strong>${st.pearson_r_discount_vs_loss_flag}</strong>. ${esc(st.finding)}`;

  const th = chartTheme();
  const cats = data.category_profitability.slice(0, 12);
  makeChart("chart-prof-leak", {
    type: "bar",
    data: {
      labels: cats.map(c => c.category_name),
      datasets: [{ label: "Leakage Score (0–100)", data: cats.map(c => c.leakage_score), backgroundColor: cats.map(c => c.leakage_score >= 60 ? PALETTE.rose : c.leakage_score >= 35 ? PALETTE.amber : PALETTE.cobalt), borderRadius: 5 }],
    },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { max: 100, grid: { color: th.grid } }, y: { grid: { display: false } } } },
  });

  makeChart("chart-prof-scatter", {
    type: "scatter",
    data: {
      datasets: [{
        label: "Products (Margin % vs Net Rev)",
        data: data.product_profitability.map(p => ({ x: p.net_revenue, y: p.profit_margin_pct })),
        backgroundColor: "rgba(225,29,72,0.58)",
        borderColor: PALETTE.rose,
        pointRadius: 5,
      }],
    },
    options: { scales: { x: { grid: { color: th.grid }, ticks: { callback: v => fmtMoney(v, true) } }, y: { grid: { color: th.grid }, ticks: { callback: v => `${v}%` } } } },
  });

  makeChart("chart-prof-discount", {
    type: "bar",
    data: {
      labels: data.discount_impact.map(d => d.discount_band),
      datasets: [
        { label: "Loss-Item Rate (%)", data: data.discount_impact.map(d => d.loss_rate_pct), backgroundColor: "rgba(225,29,72,0.78)", borderRadius: 5, yAxisID: "y" },
        { label: "Profit Margin (%)", type: "line", data: data.discount_impact.map(d => d.profit_margin_pct), borderColor: PALETTE.teal, borderWidth: 2.3, tension: 0.3, yAxisID: "y1" },
      ],
    },
    options: { scales: { x: { grid: { display: false } }, y: { max: 35, grid: { color: th.grid }, ticks: { callback: v => `${v}%` } }, y1: { position: "right", grid: { display: false }, ticks: { callback: v => `${v}%` } } } },
  });

  makeChart("chart-prof-mode", {
    type: "bar",
    data: {
      labels: data.shipping_mode_profitability.map(m => m.shipping_mode),
      datasets: [{ label: "Net Profit ($)", data: data.shipping_mode_profitability.map(m => m.total_profit), backgroundColor: th.navy, borderRadius: 6 }],
    },
    options: { plugins: { legend: { display: false } }, scales: { x: { grid: { display: false } }, y: { grid: { color: th.grid }, ticks: { callback: v => fmtMoney(v, true) } } } },
  });

  document.getElementById("prof-scenarios-grid").innerHTML = data.scenarios.map(sc => `
    <div class="scenario-card">
      <div class="tag tag-amber">${esc(sc.label)}</div>
      <div class="scenario-val">${fmtMoney(sc.estimated_profit_uplift, true)}</div>
      <div style="font-weight:700;font-size:13px;margin-bottom:4px;">${esc(sc.scenario)}</div>
      <div class="muted small">${esc(sc.assumption)}</div>
    </div>
  `).join("");

  renderTable("prof-orders-table", [
    { key: "order_id", label: "Order ID" },
    { key: "order_date", label: "Date" },
    { key: "order_region", label: "Region" },
    { key: "shipping_mode", label: "Shipping Mode" },
    { key: "net_revenue", label: "Net Rev", fmt: v => fmtMoney(v) },
    { key: "order_profit", label: "Profit / Loss", fmt: v => fmtMoney(v) },
    { key: "profit_margin_pct", label: "Margin %", fmt: v => fmtPct(v) },
  ], data.top_loss_orders);
}

/* ---------- VIEW 5: DEMAND FORECASTING ---------- */
function renderGlobalForecast(fc) {
  const s = state.fcRegime === "stable" ? fc.global_stable_regime : fc.global_full_history;
  const bestRow = s.leaderboard.find(r => r.model === s.best_model) || s.leaderboard[0];
  document.getElementById("fc-global-title").textContent =
    state.fcRegime === "stable" ? "Global Baseline Demand (Pre-Oct 2017 Stable Regime)" : "Global Demand (Full History incl. Oct 2017 Shift)";
  document.getElementById("fc-regime-note").innerHTML = `<strong>Regime Notice:</strong> ${esc(s.regime_shift_note)} <em>${esc(fc.distinction_note)}</em>`;

  renderKpis("fc-kpi-grid", [
    { label: "Best Model WAPE", value: fmtPct(bestRow.wape_pct), sub: s.best_model, accent: bestRow.wape_pct < 15 ? "teal" : "amber" },
    { label: "History Window", value: `${s.history_months} mo`, sub: `Zero-demand mo: ${s.zero_demand_months}`, accent: "navy" },
    { label: "Eligible Categories", value: String(fc.eligible_category_count), sub: "≥24 months history", accent: "" },
    { label: "Excluded Categories", value: String(fc.excluded_category_count), sub: "<24 mo (not extrapolated)", accent: "rose" },
  ]);

  const labels = [...s.historical_dates, ...s.forecast_dates];
  const histPad = [...s.historical_demand, ...Array(s.forecast_dates.length).fill(null)];
  const bridge = s.historical_demand[s.historical_demand.length - 1];
  const fcPad = [...Array(s.historical_dates.length - 1).fill(null), bridge, ...s.forecast_demand];
  const hiPad = [...Array(s.historical_dates.length).fill(null), ...s.forecast_upper_80];
  const loPad = [...Array(s.historical_dates.length).fill(null), ...s.forecast_lower_80];
  const th = chartTheme();

  makeChart("chart-fc-global", {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Historical Units", data: histPad, borderColor: th.navy, borderWidth: 2.3, pointRadius: 2, tension: 0.25 },
        { label: "Forecast", data: fcPad, borderColor: PALETTE.cobalt, borderDash: [6, 4], borderWidth: 2.5, pointRadius: 3, tension: 0.25 },
        { label: "Upper 80%", data: hiPad, borderColor: "rgba(37,99,235,0.22)", backgroundColor: "rgba(37,99,235,0.12)", fill: "+1", pointRadius: 0, borderWidth: 1 },
        { label: "Lower 80%", data: loPad, borderColor: "rgba(37,99,235,0.22)", pointRadius: 0, borderWidth: 1 },
      ],
    },
    options: { scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 10 } }, y: { grid: { color: th.grid } } } },
  });

  renderTable("fc-global-table", [
    { key: "model", label: "Model" },
    { key: "wape_pct", label: "WAPE %", fmt: v => fmtPct(v) },
    { key: "mae", label: "MAE", fmt: fmtNum },
    { key: "rmse", label: "RMSE", fmt: fmtNum },
  ], s.leaderboard, r => r.model === s.best_model ? "champ-row" : "");
}

function renderCategoryForecast(fc, catName) {
  const s = fc.category_forecasts[catName];
  if (!s) return;
  document.getElementById("fc-cat-note").textContent = `${s.planning_flag} · Best model: ${s.best_model} · ${s.regime_shift_note}`;
  const labels = [...s.historical_dates, ...s.forecast_dates];
  const histPad = [...s.historical_demand, ...Array(s.forecast_dates.length).fill(null)];
  const bridge = s.historical_demand[s.historical_demand.length - 1];
  const fcPad = [...Array(s.historical_dates.length - 1).fill(null), bridge, ...s.forecast_demand];
  const th = chartTheme();

  makeChart("chart-fc-cat", {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Historical", data: histPad, borderColor: th.navy, borderWidth: 2, pointRadius: 2, tension: 0.25 },
        { label: `Forecast (${s.best_model})`, data: fcPad, borderColor: PALETTE.teal, borderDash: [5, 4], borderWidth: 2.3, pointRadius: 2.5 },
      ],
    },
    options: { scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 9 } }, y: { grid: { color: th.grid } } } },
  });

  makeChart("chart-fc-season", {
    type: "bar",
    data: {
      labels: s.seasonality_index.map(x => `M${x.month}`),
      datasets: [{ label: "Seasonality Index", data: s.seasonality_index.map(x => x.index), backgroundColor: s.seasonality_index.map(x => x.index >= 1 ? PALETTE.teal : "#94A3B8"), borderRadius: 5 }],
    },
    options: { plugins: { legend: { display: false } }, scales: { x: { grid: { display: false } }, y: { grid: { color: th.grid } } } },
  });
}

async function loadForecasting() {
  const fc = await cachedGet("forecast", "/api/v1/forecast");
  renderGlobalForecast(fc);
  const catNames = Object.keys(fc.category_forecasts);
  fillSelect("fc-cat-select", catNames);
  renderCategoryForecast(fc, catNames[0]);

  renderTable("fc-cat-table", [
    { key: "category_name", label: "Category" },
    { key: "active_months", label: "Months" },
    { key: "best_model", label: "Best Model" },
    { key: "wape_pct", label: "WAPE %", fmt: v => fmtPct(v) },
    { key: "recent_6m_avg", label: "Recent 6M Avg" },
    { key: "forecast_next_6m_avg", label: "Forecast Avg" },
    { key: "forecast_vs_recent_pct", label: "Delta %", fmt: v => `${v >= 0 ? "+" : ""}${Number(v).toFixed(1)}%` },
    { key: "planning_flag", label: "Planning Signal" },
  ], fc.category_summary);

  document.getElementById("fc-excluded-chips").innerHTML = fc.excluded_short_history_categories
    .map(c => `<span class="chip-pill">${esc(c.category_name)} · ${esc(c.active_months)} mo</span>`).join("");
}

/* ---------- VIEW 6: REGIONAL ---------- */
async function loadRegional() {
  const data = await cachedGet("regional", "/api/v1/analytics/regional");
  document.getElementById("reg-caveat").innerHTML = `<strong>Geographic Integrity Note:</strong> ${esc(data.geographic_caveat)}`;

  renderKpis("reg-market-kpis", data.market_summary.map(m => ({
    label: m.market,
    value: fmtMoney(m.net_revenue, true),
    sub: `Late ${fmtPct(m.active_late_rate_pct, 1)} · Margin ${fmtPct(m.profit_margin_pct, 1)}`,
    accent: m.active_late_rate_pct >= 58 ? "rose" : m.active_late_rate_pct >= 56.5 ? "amber" : "teal",
  })));

  const th = chartTheme();
  makeChart("chart-reg-quad", {
    type: "scatter",
    data: {
      datasets: [{
        label: "Regions (Late % vs Margin %)",
        data: data.region_summary.map(r => ({ x: r.active_late_rate_pct, y: r.profit_margin_pct, label: r.order_region })),
        backgroundColor: "rgba(37,99,235,0.68)",
        borderColor: PALETTE.cobalt,
        pointRadius: 7,
      }],
    },
    options: {
      plugins: { tooltip: { callbacks: { label: ctx => `${ctx.raw.label}: Late ${ctx.raw.x.toFixed(1)}%, Margin ${ctx.raw.y.toFixed(1)}%` } } },
      scales: {
        x: { grid: { color: th.grid }, title: { display: true, text: "Active Late Delivery Rate (%)" } },
        y: { grid: { color: th.grid }, title: { display: true, text: "Profit Margin (%)" } },
      },
    },
  });

  // Precision CSS heatmap (23 regions × 4 shipping modes)
  const modes = ["First Class", "Second Class", "Same Day", "Standard Class"];
  const lookup = {};
  for (const row of data.shipping_mode_mix) {
    lookup[`${row.order_region}||${row.shipping_mode}`] = row.late_rate_pct;
  }
  const regs = data.region_summary.map(r => r.order_region);
  const cellColor = v => v >= 85 ? "#BE123C" : v >= 68 ? "#E11D48" : v >= 48 ? "#D97706" : "#0D9488";
  let hm = `<table class="hm-table"><thead><tr><th>Region</th>${modes.map(m => `<th>${esc(m.replace(" Class", ""))}</th>`).join("")}</tr></thead><tbody>`;
  for (const r of regs) {
    hm += `<tr><td class="hm-reg">${esc(r)}</td>`;
    for (const m of modes) {
      const v = lookup[`${r}||${m}`] ?? 0;
      hm += `<td><div class="hm-cell" style="background:${cellColor(v)}">${v.toFixed(0)}%</div></td>`;
    }
    hm += "</tr>";
  }
  hm += "</tbody></table>";
  document.getElementById("reg-heatmap").innerHTML = hm;

  renderTable("reg-countries-table", [
    { key: "order_country", label: "Country" },
    { key: "order_country_iso3", label: "ISO-3" },
    { key: "market", label: "Market" },
    { key: "order_items", label: "Items", fmt: fmtNum },
    { key: "net_revenue", label: "Net Revenue", fmt: v => fmtMoney(v) },
    { key: "active_late_rate_pct", label: "Active Late %", fmt: v => fmtPct(v) },
    { key: "profit_margin_pct", label: "Margin %", fmt: v => fmtPct(v) },
  ], data.country_summary);
}

/* ---------- VIEW 7: COPILOT ---------- */
async function sendCopilotQuestion(q) {
  const question = (q || "").trim();
  if (!question) return;
  const feed = document.getElementById("copilot-messages");
  const empty = feed.querySelector(".chat-empty");
  if (empty) empty.remove();

  const uDiv = document.createElement("div");
  uDiv.className = "msg msg-user";
  uDiv.textContent = question;
  feed.appendChild(uDiv);

  const bDiv = document.createElement("div");
  bDiv.className = "msg msg-bot";
  bDiv.textContent = "Querying validated analytical layer...";
  feed.appendChild(bDiv);
  feed.scrollTop = feed.scrollHeight;

  try {
    const res = await apiFetch("/api/v1/copilot/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    const srcText = (res.views_queried && res.views_queried.length)
      ? `Source: ${res.source} · Queried: ${res.views_queried.join(", ")}`
      : `Source: ${res.source}`;
    const limHtml = (res.limitations && res.limitations.length)
      ? `<div class="muted small" style="margin-top:6px;"><em>Caveat:</em> ${esc(res.limitations.join(" "))}</div>`
      : "";
    bDiv.innerHTML = `${safeMarkdownToHtml(res.answer)}${limHtml}<div class="msg-meta">${esc(srcText)}</div>`;
  } catch (err) {
    bDiv.textContent = `Error: ${err.message}`;
  }
  feed.scrollTop = feed.scrollHeight;
}

/* ---------- VIEW 8: RECOMMENDATIONS ---------- */
function renderRecommendations(prio = "ALL") {
  const list = prio === "ALL" ? state.recsAll : state.recsAll.filter(r => r.priority === prio);
  document.getElementById("rec-grid").innerHTML = list.map(r => `
    <div class="rec-card prio-${esc(r.priority)}">
      <div class="rec-top">
        <div class="rec-title">${esc(r.id)} · ${esc(r.category)}</div>
        <span class="badge badge-${esc(r.priority.toLowerCase())}">${esc(r.priority)}</span>
      </div>
      <div class="rec-body">
        <p><strong>Finding:</strong> ${esc(r.finding)}</p>
        <p><strong>Metric:</strong> ${esc(r.supporting_metric)}</p>
        <p><strong>Impact:</strong> ${esc(r.business_impact)}</p>
        <p class="rec-action"><strong>Action:</strong> ${esc(r.suggested_action)}</p>
      </div>
      <div class="rec-foot"><strong>Confidence / Caveat:</strong> ${esc(r.confidence_limitation)}</div>
    </div>
  `).join("");
}

async function loadRecommendations() {
  const data = await cachedGet("recs", "/api/v1/recommendations");
  state.recsAll = data.recommendations || [];
  renderRecommendations("ALL");
}

/* ---------- Theme Toggle ---------- */
function toggleTheme() {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
  html.setAttribute("data-theme", next);
  document.getElementById("theme-icon-moon").classList.toggle("hidden", next === "dark");
  document.getElementById("theme-icon-sun").classList.toggle("hidden", next !== "dark");
  // Re-render current active page charts for crisp theme colors
  state.loadedPages.delete(state.page);
  ensurePageLoaded(state.page).catch(() => {});
}

/* ---------- Bootstrap ---------- */
async function init() {
  // Bind navigation
  document.querySelectorAll(".nav-item").forEach(btn => {
    btn.addEventListener("click", () => switchPage(btn.dataset.page));
  });
  document.getElementById("quick-copilot-btn").addEventListener("click", () => switchPage("copilot"));
  document.getElementById("theme-toggle").addEventListener("click", toggleTheme);

  // Mobile drawer
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("mobile-backdrop");
  document.getElementById("menu-toggle").addEventListener("click", () => {
    sidebar.classList.toggle("open");
    backdrop.classList.toggle("open");
  });
  backdrop.addEventListener("click", () => {
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
  });

  // Filters
  ["f-region", "f-mode", "f-category", "f-segment"].forEach(id => {
    document.getElementById(id).addEventListener("change", () => {
      refreshExecutiveKpis().catch(err => showError(err.message));
    });
  });
  document.getElementById("f-reset").addEventListener("click", () => {
    ["f-region", "f-mode", "f-category", "f-segment"].forEach(id => { document.getElementById(id).value = ""; });
    refreshExecutiveKpis().catch(err => showError(err.message));
  });

  // Predict form + 4-mode simulator
  document.getElementById("predict-form").addEventListener("submit", handlePredictSubmit);
  document.getElementById("compare-modes-btn").addEventListener("click", handleCompareModes);

  // Order Explorer bindings
  let searchTimer = null;
  document.getElementById("ord-search").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadOrdersExplorer(true).catch(err => showError(err.message)), 260);
  });
  ["ord-mode", "ord-sort", "ord-loss-only", "ord-late-only"].forEach(id => {
    document.getElementById(id).addEventListener("change", () => loadOrdersExplorer(true).catch(err => showError(err.message)));
  });
  document.getElementById("ord-prev").addEventListener("click", () => {
    state.ordOffset = Math.max(0, state.ordOffset - state.ordLimit);
    loadOrdersExplorer(false).catch(err => showError(err.message));
  });
  document.getElementById("ord-next").addEventListener("click", () => {
    state.ordOffset += state.ordLimit;
    loadOrdersExplorer(false).catch(err => showError(err.message));
  });
  document.getElementById("ord-export-btn").addEventListener("click", exportOrdersCsv);

  // Command palette & print brief
  document.getElementById("cmd-trigger").addEventListener("click", openCmdPalette);
  document.getElementById("cmd-backdrop").addEventListener("click", closeCmdPalette);
  document.getElementById("cmd-input").addEventListener("input", e => renderCmdList(e.target.value));
  document.getElementById("print-brief-btn").addEventListener("click", () => {
    showToast("Opening Executive Brief print dialog...");
    window.print();
  });
  document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      openCmdPalette();
    } else if (e.key === "Escape") {
      closeCmdPalette();
    }
  });

  // Forecast controls
  document.querySelectorAll("[data-regime]").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-regime]").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.fcRegime = btn.dataset.regime;
      if (state.cache.forecast) renderGlobalForecast(state.cache.forecast);
    });
  });
  document.getElementById("fc-cat-select").addEventListener("change", e => {
    if (state.cache.forecast) renderCategoryForecast(state.cache.forecast, e.target.value);
  });

  // Copilot
  document.querySelectorAll("#copilot-chips .chip-btn").forEach(btn => {
    btn.addEventListener("click", () => sendCopilotQuestion(btn.dataset.q));
  });
  document.getElementById("copilot-form").addEventListener("submit", e => {
    e.preventDefault();
    const inp = document.getElementById("copilot-input");
    const q = inp.value;
    inp.value = "";
    sendCopilotQuestion(q);
  });

  // Recommendation priority filter
  document.querySelectorAll("#rec-filter-seg .seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#rec-filter-seg .seg-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      renderRecommendations(btn.dataset.prio);
    });
  });

  // Check system health & load executive view immediately
  try {
    const h = await apiFetch("/health");
    const dot = document.getElementById("status-dot");
    const txt = document.getElementById("status-text");
    if (h.status === "ok") {
      dot.classList.add("ok");
      txt.textContent = "Live · DB + XGBoost Ready";
    } else {
      dot.classList.add("err");
      txt.textContent = "Degraded — Check Artifacts";
    }
  } catch (_) {
    document.getElementById("status-dot").classList.add("err");
    document.getElementById("status-text").textContent = "API Offline";
  }

  try {
    await ensurePageLoaded("executive");
  } catch (err) {
    showError(`Unable to load Executive Dashboard: ${err.message}`);
  }
}

document.addEventListener("DOMContentLoaded", init);
