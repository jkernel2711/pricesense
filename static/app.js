"use strict";

const $ = (id) => document.getElementById(id);
const state = { products: [], events: [], cat: "All", search: "", sort: "drop", selected: null, chart: null };

// Scraped and imported text is untrusted: escape before using innerHTML.
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const fmtCache = {};
function money(v, cur) {
  if (v == null) return "–";
  const c = cur || "INR";
  const key = c;
  if (!fmtCache[key]) {
    try {
      fmtCache[key] = new Intl.NumberFormat(c === "INR" ? "en-IN" : "en-US", {
        style: "currency", currency: c, maximumFractionDigits: c === "INR" ? 0 : 2,
      });
    } catch { fmtCache[key] = { format: (n) => `${c} ${n.toFixed(2)}` }; }
  }
  return fmtCache[key].format(v);
}
const pct = (v, digits = 1) => v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(digits)}%`;
const stars = (r) => r == null ? "" : "★".repeat(Math.round(r)) + "☆".repeat(5 - Math.round(r));
const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const offPct = (p) => p.mrp && p.current_price < p.mrp ? Math.round((1 - p.current_price / p.mrp) * 100) : 0;
const weekChange = (p) => p.price_7d_ago ? (p.current_price - p.price_7d_ago) / p.price_7d_ago * 100 : null;
const ORIGIN = { live: "Live", catalogue: "Demo", import: "Imported" };

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : res.statusText);
  return data;
}

function toast(msg, isErr = false) {
  const t = $("toast");
  t.textContent = msg;
  t.className = "toast" + (isErr ? " err" : "");
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.hidden = true), 4200);
}

async function busy(btn, label, fn) {
  const old = btn.textContent;
  btn.disabled = true; btn.textContent = label;
  try { return await fn(); }
  catch (e) { toast(e.message, true); }
  finally { btn.disabled = false; btn.textContent = old; }
}

// ================================================================ market view

async function loadMarket() {
  [state.products, state.events] = await Promise.all([api("/api/products"), api("/api/events")]);
  renderHeadline();
  renderCategories();
  renderGrid();
}

function renderHeadline() {
  const ps = state.products;
  if (!ps.length) {
    $("headline").textContent = "Track your first product to see where its price is heading.";
    $("subline").textContent = "Use Track a product for a store page, Import prices for an official price feed, or run python -m tracker.seed --india for the demo catalogue.";
    return;
  }
  const cheaper = ps.filter((p) => (weekChange(p) ?? 0) < -0.5).length;
  const ev = state.events.find((e) => e.ongoing) || state.events.find((e) => e.days_until <= 30);
  const lead = !ev ? "" : ev.ongoing
    ? `<span class="hl-event">${esc(ev.name)} is on now.</span> `
    : `<span class="hl-event">${esc(ev.name)} starts in ${ev.days_until} day${ev.days_until === 1 ? "" : "s"}.</span> `;
  const tail = cheaper
    ? `${cheaper} of your ${ps.length} products cost less than a week ago.`
    : `None of your ${ps.length} products got cheaper this week.`;
  $("headline").innerHTML = lead + esc(tail);

  const cats = new Set(ps.map((p) => p.category || "Other")).size;
  const demo = ps.filter((p) => p.origin === "catalogue").length;
  $("subline").textContent =
    `Tracking ${ps.length} products in ${cats} categories.` +
    (demo ? ` ${demo} come from the India demo catalogue, with approximate prices and simulated history.` : "");
}

function renderCategories() {
  const counts = {};
  state.products.forEach((p) => { const c = p.category || "Other"; counts[c] = (counts[c] || 0) + 1; });
  const cats = ["All", ...Object.keys(counts).sort()];
  if (!cats.includes(state.cat)) state.cat = "All";
  $("categories").innerHTML = cats.map((c) => `
    <button class="cat" role="tab" aria-selected="${c === state.cat}" data-cat="${esc(c)}">
      ${esc(c)}<span class="n">${c === "All" ? state.products.length : counts[c]}</span>
    </button>`).join("");
  $("categories").querySelectorAll(".cat").forEach((b) => b.addEventListener("click", () => {
    state.cat = b.dataset.cat; renderCategories(); renderGrid();
  }));
}

const SORTS = {
  drop: (a, b) => (weekChange(a) ?? 0) - (weekChange(b) ?? 0),
  discount: (a, b) => offPct(b) - offPct(a),
  sentiment: (a, b) => (b.sentiment_score ?? -2) - (a.sentiment_score ?? -2),
  "price-asc": (a, b) => a.current_price - b.current_price,
  "price-desc": (a, b) => b.current_price - a.current_price,
  name: (a, b) => (a.name || "").localeCompare(b.name || ""),
};

function sparkSVG(values, falling) {
  if (values.length < 2) return "";
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const pts = values.map((v, i) => `${(i / (values.length - 1) * 100).toFixed(1)},${(30 - (v - min) / span * 26 - 2).toFixed(1)}`);
  const color = falling ? "#0e9384" : "#7a7194";
  return `<svg class="spark" viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true">
    <polyline points="${pts.join(" ")}" fill="none" stroke="${color}" stroke-width="1.8" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}

function renderGrid() {
  const q = state.search.trim().toLowerCase();
  const list = state.products
    .filter((p) => state.cat === "All" || (p.category || "Other") === state.cat)
    .filter((p) => !q || `${p.name} ${p.brand || ""} ${p.category || ""}`.toLowerCase().includes(q))
    .sort(SORTS[state.sort]);
  $("grid-empty").hidden = list.length > 0;
  $("grid").innerHTML = list.map((p) => {
    const wk = weekChange(p);
    const off = offPct(p);
    const atLow = p.min_price != null && p.points > 2 && p.current_price <= p.min_price;
    const name = p.brand && p.name?.startsWith(p.brand) ? p.name.slice(p.brand.length).trim() : p.name;
    return `
    <button class="tag card" data-id="${p.id}" aria-label="${esc(p.name)}, ${esc(money(p.current_price, p.currency))}">
      <span class="tag-hole" aria-hidden="true"></span>
      <span class="brand">${esc(p.brand || p.source || "")}</span>
      <span class="name">${esc(name || p.url)}</span>
      <span class="price-row">
        <span class="price">${esc(money(p.current_price, p.currency))}</span>
        ${off ? `<span class="mrp">${esc(money(p.mrp, p.currency))}</span><span class="off">${off}% off</span>` : ""}
      </span>
      ${sparkSVG(p.spark || [], (wk ?? 0) < 0)}
      <span class="card-foot">
        <span class="wk ${wk == null ? "" : wk < -0.5 ? "down" : wk > 0.5 ? "up" : ""}">${wk == null ? "New" : Math.abs(wk) < 0.5 ? "No change this week" : `${pct(wk)} this week`}</span>
        <span class="mood ${esc(p.sentiment_label || "")}" title="Review sentiment"><i></i>${esc(p.sentiment_label || "no reviews")}</span>
      </span>
      ${atLow ? `<span class="badge lowest">Lowest price tracked</span>` : `<span class="badge ${p.origin === "live" ? "live" : ""}">${ORIGIN[p.origin] || p.origin}</span>`}
    </button>`;
  }).join("");
  $("grid").querySelectorAll(".card").forEach((c) =>
    c.addEventListener("click", () => { location.hash = `p/${c.dataset.id}`; }));
}

// ================================================================ detail view

async function openDetail(id) {
  state.selected = id;
  try {
    const d = await api(`/api/products/${id}`);
    const switching = $("detail").hidden;
    $("market").hidden = true;
    $("detail").hidden = false;
    if (switching) window.scrollTo({ top: 0 });
    renderDetail(d);
  } catch (e) { toast(e.message, true); location.hash = ""; }
}

function renderDetail(d) {
  const { product: p, forecast: fc, sentiment: s, reviews } = d;
  const cur = p.currency;
  const st = fc.stats || {};
  document.title = `${p.name} · PriceSense`;

  $("d-crumbs").textContent = [p.category, p.brand].filter(Boolean).join(" / ") || p.source || "";
  $("d-name").textContent = p.name || p.url;
  const live = p.origin === "live";
  $("d-url").hidden = !live;
  $("d-url").href = live ? p.url : "#";
  $("refresh-btn").hidden = !live;
  $("d-origin").innerHTML = live
    ? `Checked automatically from the store page. Last checked ${esc(new Date(p.last_scraped_at).toLocaleString("en-IN"))}.` +
      (p.last_error ? ` <strong>Last check failed: ${esc(p.last_error)}</strong>` : "")
    : p.origin === "catalogue"
      ? `<strong>Demo catalogue item.</strong> The price is an approximate typical selling price, and its history and reviews are simulated. Import an official price feed to track it for real.`
      : `Prices come from your imported feed. Last import ${esc(new Date(p.last_scraped_at).toLocaleString("en-IN"))}.`;

  const off = offPct(p);
  $("d-mrp").textContent = off ? money(p.mrp, cur) : "";
  $("d-price").textContent = money(p.current_price, cur);
  $("d-off").hidden = !off;
  $("d-off").textContent = `${off}% off`;
  $("d-low").textContent = st.min != null
    ? (p.current_price <= st.min ? "This is the lowest price tracked." : `Lowest tracked: ${money(st.min, cur)}. Highest: ${money(st.max, cur)}.`)
    : "";

  $("advice").textContent = fc.advice
    ? fc.advice.replace(/(as low as |to ~)(\d+(?:\.\d+)?)/g, (_m, pre, n) => pre.replace("~", "about ") + money(Number(n), cur)) + "."
    : (fc.message || "");
  setDelta($("f-30"), st.change_30d_pct);
  setDelta($("f-7"), st.change_7d_pct);
  $("f-h").textContent = fc.horizon_days ?? "";
  $("f-fc").textContent = fc.points?.length ? money(fc.points.at(-1).price, cur) : "–";
  $("f-fc").className = fc.direction === "falling" ? "down" : fc.direction === "rising" ? "up" : "";
  $("f-sent").textContent = s ? s.label[0].toUpperCase() + s.label.slice(1) : "–";
  $("f-sent").className = s ? s.label : "";

  $("sim-note").hidden = !d.has_synthetic_history;
  $("fc-method").textContent = fc.method && fc.method !== "none"
    ? `Forecast model: ${fc.method}${fc.backtest_mape_pct != null ? `, typical one-day error ${fc.backtest_mape_pct}%` : ""}. The shaded pink band is the 80% range; marigold bands are sale events.`
    : "";
  drawChart(d.history, fc, d.events || [], cur);
  renderSentiment(s, reviews, d.sentiment_engine_available);
}

function setDelta(el, v) {
  el.textContent = pct(v);
  el.className = v == null ? "" : v < -0.05 ? "down" : v > 0.05 ? "up" : "";
}

// Shades sale-event windows behind the lines.
const saleBands = {
  id: "saleBands",
  beforeDatasetsDraw(chart, _args, opts) {
    const { ctx, chartArea: a, scales: { x } } = chart;
    const labels = chart.data.labels;
    ctx.save();
    for (const ev of opts.events || []) {
      const i0 = labels.findIndex((l) => l >= ev.start);
      let i1 = labels.findIndex((l) => l > ev.end);
      if (i0 < 0) continue;
      if (i1 < 0) i1 = labels.length;
      const x0 = x.getPixelForValue(i0) - 2, x1 = x.getPixelForValue(i1 - 1) + 2;
      ctx.fillStyle = opts.fill;
      ctx.fillRect(x0, a.top, Math.max(x1 - x0, 3), a.bottom - a.top);
      ctx.fillStyle = opts.text;
      ctx.font = `600 11px ${cssVar("--font")}`;
      ctx.fillText(ev.name.replace(/ Sale.*$/, ""), x0 + 4, a.top + 13);
    }
    ctx.restore();
  },
};

function drawChart(history, fc, events, cur) {
  const day = (iso) => iso.slice(0, 10);
  const byDay = new Map();
  history.forEach((h) => byDay.set(day(h.ts), h.price));
  const points = fc.points || [];
  const start = history.length ? new Date(day(history[0].ts)) : new Date();
  const lastHist = history.length ? day(history.at(-1).ts) : null;
  const end = points.length ? new Date(points.at(-1).date) : new Date(lastHist || Date.now());

  // Continuous daily axis; history forward-filled so price changes show as steps.
  const labels = [], hist = [];
  let last = null;
  for (let d = new Date(start); d <= end; d.setUTCDate(d.getUTCDate() + 1)) {
    const k = d.toISOString().slice(0, 10);
    labels.push(k);
    if (lastHist && k <= lastHist) { if (byDay.has(k)) last = byDay.get(k); hist.push(last); }
    else hist.push(null);
  }
  const fcMap = new Map(points.map((p) => [p.date, p]));
  const anchorIdx = lastHist ? labels.indexOf(lastHist) : -1;
  const series = (key) => labels.map((k, i) =>
    i === anchorIdx ? hist[i] : fcMap.has(k) ? fcMap.get(k)[key] : null);

  const rani = cssVar("--rani"), ink2 = cssVar("--ink-2"), line = cssVar("--line"), mari = cssVar("--marigold");
  const cfg = {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Price", data: hist, borderColor: mari, backgroundColor: mari + "1f", fill: "origin",
          stepped: "before", pointRadius: 0, borderWidth: 2.5 },
        { label: "Forecast", data: series("price"), borderColor: rani, borderDash: [6, 5], pointRadius: 0, borderWidth: 2.2, tension: 0.3 },
        { label: "Upper", data: series("upper"), borderColor: "transparent", pointRadius: 0, fill: "+1", backgroundColor: rani + "29", tension: 0.3 },
        { label: "Lower", data: series("lower"), borderColor: "transparent", pointRadius: 0, fill: false, tension: 0.3 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: { duration: 500 },
      interaction: { mode: "index", intersect: false },
      plugins: {
        saleBands: { events, fill: mari + "1a", text: mari },
        legend: { display: false },
        tooltip: {
          filter: (c) => c.raw != null && c.dataset.label !== "Lower",
          callbacks: {
            title: (items) => new Date(items[0].label).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }),
            label: (c) => c.dataset.label === "Upper" ? `Could reach up to ${money(c.raw, cur)}` : `${c.dataset.label}: ${money(c.raw, cur)}`,
          },
        },
      },
      scales: {
        x: { ticks: { color: ink2, maxTicksLimit: 7, maxRotation: 0,
               callback: (_v, i) => new Date(labels[i]).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) },
             grid: { display: false } },
        y: { ticks: { color: ink2, callback: (v) => money(v, cur) }, grid: { color: line } },
      },
    },
    plugins: [saleBands],
  };
  if (state.chart) state.chart.destroy();
  state.chart = new Chart($("price-chart"), cfg);
}

function renderSentiment(s, reviews, engineAvail) {
  $("sent-body").hidden = !s;
  $("sent-empty").hidden = !!s;
  $("rev-count").textContent = reviews.length;
  const perReview = new Map((s?.per_review || []).map((r) => [r.id, r]));

  if (s) {
    $("meter-dot").style.left = `${((s.score + 1) / 2) * 100}%`;
    $("sent-summary").textContent = s.summary;
    $("pros").innerHTML = s.pros.map((x) => `<li>${esc(x)}</li>`).join("") || "<li>Nothing stood out.</li>";
    $("cons").innerHTML = s.cons.map((x) => `<li>${esc(x)}</li>`).join("") || "<li>Nothing stood out.</li>";
    $("engine-label").textContent = s.engine.startsWith("llm:")
      ? `Analysed by the language model (${s.engine.slice(4)}) from ${s.review_count} reviews.`
      : `Analysed by the offline word-list model from ${s.review_count} reviews.${engineAvail === "lexicon" ? " Set LLM_API_KEY and LLM_MODEL in .env for language-model analysis." : ""}`;
  }

  const pos = cssVar("--teal"), neg = cssVar("--vermilion"), mix = cssVar("--amber");
  $("aspects").innerHTML = (s?.aspects || []).map((a) => {
    const w = Math.abs(a.score) * 50;
    const color = a.score > 0.2 ? pos : a.score < -0.2 ? neg : mix;
    return `<div class="aspect"><span>${esc(a.aspect[0].toUpperCase() + a.aspect.slice(1))}</span>
      <div class="aspect-bar" title="Sentiment ${a.score}"><div class="aspect-fill" style="left:${a.score >= 0 ? 50 : 50 - w}%;width:${Math.max(w, 1.5)}%;background:${color}"></div></div>
      <span class="aspect-n" title="Mentions">${a.mentions}</span></div>`;
  }).join("") || `<p class="empty-note">No topics found yet.</p>`;

  const counts = { positive: 0, mixed: 0, negative: 0 };
  perReview.forEach((r) => counts[r.label]++);
  const total = perReview.size || 1;
  $("dist-bar").innerHTML = [["positive", pos], ["mixed", mix], ["negative", neg]]
    .filter(([k]) => counts[k]).map(([k, c]) => `<div style="flex:${counts[k] / total};background:${c}"></div>`).join("");
  $("dist-legend").innerHTML = [["positive", "Happy"], ["mixed", "Mixed"], ["negative", "Unhappy"]]
    .map(([k, l]) => `<span class="${k}">${l} ${counts[k]}</span>`).join("");

  $("reviews").innerHTML = reviews.slice().reverse().map((r) => {
    const pr = perReview.get(r.id);
    return `<li class="${pr?.label || ""}">
      <div class="rv-top"><span class="rv-title">${esc(r.title || "Review")}</span>${r.rating != null ? `<span class="stars" aria-label="${r.rating} stars">${stars(r.rating)}</span>` : ""}</div>
      <p>${esc(r.body)}</p>
      <div class="rv-foot">
        <span>${esc(r.author || "Anonymous")}${r.source === "demo" ? ` <span class="demo-pill">sample</span>` : r.source === "manual" ? " (added by you)" : ""}</span>
        ${pr ? `<span class="rv-score ${pr.label}">${pr.label} ${pr.score > 0 ? "+" : ""}${pr.score.toFixed(2)}</span>` : ""}
      </div></li>`;
  }).join("") || `<li>No reviews stored yet.</li>`;
}

// ===================================================================== routing

function route() {
  const m = location.hash.match(/^#p\/(\d+)$/);
  if (m) return openDetail(Number(m[1]));
  state.selected = null;
  document.title = "PriceSense";
  $("detail").hidden = true;
  $("market").hidden = false;
  loadMarket().catch((e) => toast(e.message, true));
}
window.addEventListener("hashchange", route);

// ===================================================================== events

$("home-link").addEventListener("click", (e) => { e.preventDefault(); location.hash = ""; });
$("back").addEventListener("click", () => { location.hash = ""; });
$("search").addEventListener("input", (e) => {
  state.search = e.target.value;
  if (!$("market").hidden) renderGrid(); else location.hash = "";
});
$("sort").addEventListener("change", (e) => { state.sort = e.target.value; renderGrid(); });

document.querySelectorAll("dialog [data-close]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));
$("open-track").addEventListener("click", () => { $("track-msg").textContent = ""; $("track-dialog").showModal(); });
$("open-import").addEventListener("click", () => { $("import-msg").textContent = ""; $("import-dialog").showModal(); });

$("track-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const msg = $("track-msg");
  busy($("track-btn"), "Reading the page…", async () => {
    msg.className = "form-msg"; msg.textContent = "";
    try {
      const d = await api("/api/products", { method: "POST", body: { url: $("track-url").value.trim() } });
      $("track-dialog").close();
      $("track-url").value = "";
      toast(`Now tracking ${d.product.name}`);
      location.hash = `p/${d.product.id}`;
    } catch (err) { msg.className = "form-msg err"; msg.textContent = err.message; }
  });
});

$("import-file").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (f) $("import-text").value = await f.text();
});
$("import-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const msg = $("import-msg");
  busy($("import-btn"), "Importing…", async () => {
    msg.className = "form-msg"; msg.textContent = "";
    try {
      const r = await api("/api/import", { method: "POST", body: { text: $("import-text").value } });
      msg.textContent = `Imported ${r.imported} rows.` + (r.errors.length ? ` Skipped: ${r.errors.join("; ")}` : "");
      if (r.imported) { toast(`Imported ${r.imported} prices`); await loadMarket(); }
    } catch (err) { msg.className = "form-msg err"; msg.textContent = err.message; }
  });
});

$("refresh-btn").addEventListener("click", () => busy($("refresh-btn"), "Checking…", async () => {
  renderDetail(await api(`/api/products/${state.selected}/refresh`, { method: "POST" }));
  toast("Price checked");
}));

$("delete-btn").addEventListener("click", () => busy($("delete-btn"), "Removing…", async () => {
  await api(`/api/products/${state.selected}`, { method: "DELETE" });
  toast("Stopped tracking");
  location.hash = "";
}));

$("reanalyze").addEventListener("click", () => busy($("reanalyze"), "Analysing…", async () => {
  await api(`/api/products/${state.selected}/sentiment`, { method: "POST", body: { engine: "auto" } });
  await openDetail(state.selected);
  toast("Sentiment updated");
}));

$("review-form").addEventListener("submit", (e) => {
  e.preventDefault();
  busy(e.target.querySelector("button"), "Adding…", async () => {
    const rating = $("rv-rating").value;
    await api(`/api/products/${state.selected}/reviews`, {
      method: "POST",
      body: { reviews: [{ body: $("rv-body").value, rating: rating ? Number(rating) : null }] },
    });
    $("rv-body").value = ""; $("rv-rating").value = "";
    await openDetail(state.selected);
    toast("Review added");
  });
});

route();
