// Codeonto dashboard: a small hash-routed SPA over the /api endpoints.
// Pages and KPIs come from GET /api/brands/{id}/config, so every industry renders from the same code.

const API = "/api";

const ICONS = {
  ownership: '<path d="M3 21V9l6-4v16M9 21h12V7l-6-3v17M13 10h4M13 14h4"/>',
  overview: '<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>',
  reviews: '<path d="M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 17.8 5.8 21l1.2-6.9-5-4.9 6.9-1z"/>',
  ai_replies: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
  activity: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  discounts: '<path d="M20.6 13.4l-7.2 7.2a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><circle cx="7.5" cy="7.5" r="1.2"/>',
  report_opens: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
  reports_control: '<path d="M12 2v3M5 5l2 2M19 5l-2 2"/><path d="M6 17h12l-1.5-2.5V10a4.5 4.5 0 0 0-9 0v4.5z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
  portfolio: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M9 4v16M15 4v16"/>',
  internal_menu: '<path d="M7 3v8a2 2 0 0 0 4 0V3M9 3v18M17 3c-2 2-3 4.5-3 8h3v10"/>',
  reply_service: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.5-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 11.5h7M8.5 14.5h4"/>',
  listings: '<path d="M12 21s-7-6.2-7-12a7 7 0 0 1 14 0c0 5.8-7 12-7 12z"/><circle cx="12" cy="9" r="2.5"/>',
  reports: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
  items: '<path d="M4 6h16M4 12h16M4 18h10"/><circle cx="19" cy="18" r="2"/>',
  tickets: '<path d="M3 8a2 2 0 0 0 0 4v4a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-4a2 2 0 0 1 0-4V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2z"/><path d="M13 5v2M13 11v2M13 17v1"/>',
  competitors: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  surveys: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V3h6v1M9 11h6M9 15h4"/>',
  social: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/>',
  alerts: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
  marketplace_sales: '<path d="M3 17l6-6 4 4 8-8"/><path d="M14 7h7v7"/>',
  marketplace_ops: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M9 2h6"/>',
  marketplace_funnel: '<path d="M3 4h18l-7 8.5V19l-4 2v-8.5z"/>',
  marketplace_ads: '<path d="M3 11v3a1 1 0 0 0 1 1h3l5 4V6L7 10H4a1 1 0 0 0-1 1z"/><path d="M16 8a5 5 0 0 1 0 8M19 5a9 9 0 0 1 0 14"/>',
  marketplace_discounts: '<path d="M19 5L5 19"/><circle cx="6.5" cy="6.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>',
  store_uptime: '<path d="M12 2v10"/><path d="M18.4 6.6a9 9 0 1 1-12.8 0"/>',
  stock_outs: '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
  reconciliation: '<rect x="2" y="6" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/><path d="M6 6V4h12v2"/>',
  setup: '<path d="M3 21h18M5 21V7l7-4 7 4v14"/><path d="M9 21v-6h6v6M9 10h.01M15 10h.01"/>',
  clients: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><circle cx="17" cy="9" r="2.5"/><path d="M16 14.2a5 5 0 0 1 5.5 4.8"/>',
  profile: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  team: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M19 8v6M16 11h6"/>',
  billing: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14"/>',
};

const PLATFORM_COLORS = {
  google: "#d9480f", zomato: "#e23744", swiggy: "#fc8019", magicpin: "#e91e63",
  tripadvisor: "#00aa6c", booking: "#003580", makemytrip: "#d63b3b", facebook: "#1877f2",
  instagram: "#c13584", practo: "#28328c", justdial: "#ff6f00", survey: "#64748b",
};
const SERIES = ["#d9480f", "#0b1229", "#f5a524", "#12a150", "#8b5cf6", "#e5484d"];

// Modules that have a dedicated page; everything else with KPIs uses the generic module page.
const MODULE_PRIMARY = {
  marketplace_sales: "net_revenue", marketplace_ops: "avg_prep_time", marketplace_funnel: "menu_views",
  marketplace_ads: "ad_roi", marketplace_discounts: "discount_pct_sales", store_uptime: "online_pct",
  stock_outs: "stock_out_items", listings: "listing_rating", tickets: "open_tickets",
};

// The five marketplace pages are one "Performance" entry in the sidebar, with a tab for each (see addPerfTabs).
const PERF_TABS = [["marketplace_sales", "Sales"], ["marketplace_ops", "Delivery & ops"], ["marketplace_funnel", "Customer funnel"],
  ["marketplace_ads", "Ads"], ["marketplace_discounts", "Discounts & offers"], ["menu_mix", "Menu mix"]];
const PERF_CODES = PERF_TABS.map(([c]) => c);

const state = {
  brands: [], brandId: null, config: null, locations: [],
  locationId: "", platform: "", days: 30, custom: null, charts: [],
};

// ---------- helpers ----------
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const icon = (name) => `<svg viewBox="0 0 24 24">${ICONS[name] || ICONS.overview}</svg>`;
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* storage unavailable */ } },
};

function csrfToken() {
  return (document.cookie.split("; ").find((c) => c.startsWith("csrftoken=")) || "").split("=")[1] || "";
}

// fetch with the session cookie and, on writes, the CSRF token Django expects
function apiFetch(url, opts = {}) {
  const method = (opts.method || "GET").toUpperCase();
  const headers = { ...(opts.headers || {}), ...(method === "GET" ? {} : { "X-CSRFToken": csrfToken() }) };
  return fetch(url, { cache: "no-store", ...opts, headers, credentials: "same-origin" });
}

// What a person may read when a request fails: a sentence the server wrote for people, else a plain one for the kind of failure.
// Status codes, "Internal Server Error" and exception text stay out of the page (they go to the browser console).
function friendlyStatus(status, body) {
  if (typeof body?.detail === "string" && body.detail.trim()) return body.detail;
  if (status === 403) return "You don't have access to this.";
  if (status === 404) return "We couldn't find that.";
  if (status === 409) return "That changed in the meantime. Please refresh and try again.";
  if (status === 429) return "Too many requests. Please wait a moment and try again.";
  if (status >= 500) return "Something went wrong on our side. Please try again in a moment.";
  return "That didn't work. Please try again.";
}
const userError = (message, extra = {}) => Object.assign(new Error(message), { friendly: true }, extra);
// Any error shown to a person goes through this: ours are worded for people; anything else (a bug, a library) is hidden.
function userMessage(e) {
  if (e && e.friendly) return e.message;
  console.error(e);
  return "Something went wrong. Please refresh the page and try again.";
}

async function api(path, params = {}, opts = {}) {
  const url = new URL(API + path, location.origin);
  Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
  let res;
  try { res = await apiFetch(url, opts); }
  catch (e) { console.error(e); throw userError("We couldn't reach Compass. Check your internet connection and try again.", { status: 0 }); }
  if (res.status === 401 && path !== "/auth/me") { showLogin(); throw userError("Please log in"); }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    console.error(`${res.status} ${res.statusText} from ${path}`);
    throw userError(friendlyStatus(res.status, body), { status: res.status, body });
  }
  return res.json();
}

// local calendar date (toISOString is UTC, which is still "yesterday" before 5:30 am IST)
function isoDate(d) { return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; }
function range() {
  if (state.custom) return { start: state.custom.start, end: state.custom.end };
  const end = new Date();
  const start = new Date(); start.setDate(end.getDate() - (state.days - 1));
  return { start: isoDate(start), end: isoDate(end) };
}
const dayLabel = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
function periodLabel() {
  if (!state.custom) return `last ${state.days} days`;
  if (state.custom.label) return state.custom.label;
  const { start, end } = state.custom;
  return start === end ? dayLabel(start) : `${dayLabel(start)} – ${dayLabel(end)}`;
}

function filterParams(extra = {}) {
  return { ...range(), outlet_id: state.locationId, platform: state.platform, ...extra };
}

const SHOW_CONSULT = false;  // the staff Consultations page: hidden from the menu for now (23 Dec 2026), still there at #/consult; true brings the link back
const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const plural = (n, w, many) => `${inr.format(n)} ${n === 1 ? w : many || `${w}s`}`;
function compactCount(v) {
  const a = Math.abs(v);
  return a >= 1e7 ? `${(v / 1e7).toFixed(1)} Cr` : a >= 1e5 ? `${(v / 1e5).toFixed(1)}L` : a >= 1e3 ? `${(v / 1e3).toFixed(1)}K` : inr.format(v);
}
function compactINR(v) {
  const a = Math.abs(v);
  if (a >= 1e7) return `₹${(v / 1e7).toFixed(2)} Cr`;
  if (a >= 1e5) return `₹${(v / 1e5).toFixed(2)} L`;
  if (a >= 1e3) return `₹${(v / 1e3).toFixed(1)}K`;
  return `₹${inr.format(v)}`;
}
function fmt(value, unit, compact = true) {
  if (value == null) return "—";
  const v = Number(value);
  switch (unit) {
    case "currency": return compact ? compactINR(v) : `₹${inr.format(v)}`;
    case "percent": return `${v.toFixed(1)}%`;
    case "rating": return v.toFixed(2);
    case "ratio": return `${v.toFixed(2)}x`;
    case "seconds": { const m = Math.floor(v / 60), s = Math.round(v % 60); return `${m}m ${String(s).padStart(2, "0")}s`; }
    case "minutes": return `${v.toFixed(1)} min`;
    default: return compact && Math.abs(v) >= 1e5 ? `${(v / 1e5).toFixed(2)} L` : inr.format(Math.round(v));
  }
}
function changeChip(k) {
  if (k.change_pct == null) return `<span class="chip flat">—</span>`;
  const good = (k.change_pct >= 0) === k.higher_is_better;
  const cls = Math.abs(k.change_pct) < 0.05 ? "flat" : good ? "up" : "down";
  return `<span class="chip ${cls}">${k.change_pct >= 0 ? "▲" : "▼"} ${Math.abs(k.change_pct).toFixed(1)}%</span>`;
}
function stars(r) {
  const n = Math.round(Number(r) || 0);
  return `<span class="stars">${"★".repeat(n)}<span class="off">${"★".repeat(5 - n)}</span></span>`;
}
function timeAgo(ts) {
  const diff = (Date.now() - new Date(ts)) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.max(1, Math.round(diff / 60))}m ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
  if (diff < 86400 * 30) return `${Math.round(diff / 86400)}d ago`;
  return new Date(ts).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}
// the ₹ "sales missed on stock-outs" estimate stays hidden (stock-outs page, item scorecard) until it only counts
// checked hours and leaves out items switched off on purpose; apps/insights STOCKOUT_LOSS_SHOWN is the server side
const SHOW_STOCK_LOSS = false;
const PLATFORM_ICONS = ["google", "zomato", "swiggy", "district"];
const outletAvatar = (u) => (u ? `<img src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer" style="width:28px;height:28px;border-radius:50%;object-fit:cover;vertical-align:-8px;margin-right:8px;border:1px solid var(--border)">` : "");
const districtLogo = `<img class="pill-icon" src="assets/district.png" alt="District" title="District, Zomato's dining app" style="display:inline-block;vertical-align:-4px;margin-right:6px">`;

function platformPill(code) {
  const icon = PLATFORM_ICONS.includes(code);
  const name = { google: "Google", zomato: "Zomato", swiggy: "Swiggy", district: "District" }[code] || code;
  return `<span class="pill">${icon ? `<img class="pill-icon" src="assets/${code}.png" alt="">` : `<span class="dot" style="background:${PLATFORM_COLORS[code] || "#94a3b8"}"></span>`}${esc(name)}</span>`;
}
function toast(msg) {
  const t = document.createElement("div"); t.className = "toast"; t.textContent = msg;
  document.body.appendChild(t); setTimeout(() => t.remove(), 2200);
}
function kpiMeta(code) { return state.config.kpis.find((k) => k.code === code); }
function moduleName(code) { return state.config.modules.find((m) => m.code === code)?.name || code; }

// ---------- charts ----------
Chart.defaults.font.family = "Inter, sans-serif";
Chart.defaults.color = "#64748b";
Chart.defaults.plugins.legend.labels.boxWidth = 10;
Chart.defaults.plugins.legend.labels.usePointStyle = true;

function destroyCharts() { state.charts.forEach((c) => c.destroy()); state.charts = []; }
function chart(canvas, config) { const c = new Chart(canvas, config); state.charts.push(c); return c; }

function lineChart(canvas, labels, datasets, unit) {
  return chart(canvas, {
    type: "line",
    data: {
      labels,
      datasets: datasets.map((d, i) => ({
        borderColor: d.color || SERIES[i], backgroundColor: (d.color || SERIES[i]) + "1f",
        fill: datasets.length === 1, tension: 0.35, pointRadius: labels.length <= 2 ? 6 : 0, pointHoverRadius: 6, pointBackgroundColor: d.color || SERIES[i], borderWidth: 2, ...d,
      })),
    },
    options: {
      maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: datasets.length > 1, position: "top", align: "end" },
        tooltip: { callbacks: { label: (c) => ` ${c.dataset.label}: ${fmt(c.parsed.y, unit, false)}` } },
      },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } },
        y: { grid: { color: "#eef1f5" }, border: { display: false }, ticks: { callback: (v) => fmt(v, unit) } },
      },
    },
  });
}

function shortDate(d) { return new Date(d).toLocaleDateString("en-IN", { day: "numeric", month: "short" }); }

// ---------- shell ----------
function applyCustomRange(start, end, label = "") {
  state.custom = { start, end, label };
  state.days = Math.round((new Date(end) - new Date(start)) / 86400000) + 1;  // labels like "vs previous N days" stay right
  $("#rangeSeg .active")?.classList.remove("active"); $("#customBtn").classList.add("active");
  $("#customBtn").textContent = periodLabel();
  $("#rangePop").hidden = true; render();
}

// false: the snapshot opens once, right after signing in. true (testing only) opens it every time you arrive on Overview.
const SNAP_ON_OVERVIEW = false;
// pages staff switched off for this client (Clients page): clients never see them, staff see them with this badge
const HIDDEN_BADGE = '<em class="soon" title="Switched off for this client: only staff see it">hidden</em>';
const pageOff = (code) => (state.config?.hidden_pages || []).includes(code);
let snapRoute = "";
function renderSidebar() {
  const route = currentRoute();
  const navLink = (code, name, extra = "") => `<a class="nav-item ${route === code || (code === "portfolio" && route === "action_points") ? "active" : ""}" href="#/${code}" title="${esc(name)}">
      ${icon(code)}<span>${esc(name)}</span>${extra}</a>`;
  let html = "";
  if (state.config) {
    const mods = state.config.modules;
    const link = (m) => {
      if (merged && m.code === "reviews") return `<a class="nav-item ${FEEDBACK_CODES.includes(route) ? "active" : ""}" href="#/reviews" title="Reviews &amp; complaints">${icon("reviews")}<span>Reviews &amp; complaints</span></a>`;
      const hasData = m.code === "overview" || m.code === "reviews" || m.code === "stock_outs" || m.code === "tickets" || m.code === "items" || m.code === "store_uptime" || m.code === "reconciliation" || m.code === "alerts" || m.code === "listings" || m.code === "competitors" || state.config.kpis.some((k) => k.module === m.code);
      if (m.hidden) return state.me?.is_staff ? navLink(m.code, m.name, HIDDEN_BADGE) : "";
      if (m.locked) return "";  // not in the client's plan: not listed
      return navLink(m.code, m.name, hasData ? "" : '<em class="soon">soon</em>');
    };
    const HIDDEN_NAV = ["ai_replies", "reports", "alerts"];  // taken off the sidebar for now
    const merged = feedbackTabs().length === 2;  // Reviews and Complaints share one menu entry (the page has a tab for each)
    const common = mods.filter((m) => m.scope === "common" && !HIDDEN_NAV.includes(m.code) && !(merged && m.code === "tickets"));
    const industry = mods.filter((m) => m.scope === "industry");
    // Reconciliation first (the most important), then one Performance entry for the five marketplace pages, then the rest
    const perf = industry.filter((m) => PERF_CODES.includes(m.code) && !m.locked && (state.me?.is_staff || !m.hidden));
    const perfLink = perf.length ? `<a class="nav-item ${PERF_CODES.includes(route) ? "active" : ""}" href="#/${perf[0].code}" title="Performance">
      ${icon("marketplace_sales")}<span>Performance</span></a>` : "";
    const extra = (code, name) => (pageOff(code) ? (state.me?.is_staff ? navLink(code, name, HIDDEN_BADGE) : "") : navLink(code, name));
    const diningLink = (state.hasDining ? extra("dining", "Slots & offers") : "") + (state.locations.some((l) => l.ownership) ? extra("ownership", "COCO vs FOCO") : "") + extra("report", "Export reports");
    const aggregator = [...industry.filter((m) => m.code === "reconciliation").map(link), perfLink, diningLink,
      ...industry.filter((m) => m.code !== "reconciliation" && !PERF_CODES.includes(m.code)).map(link)].join("");
    html += `<div class="nav-group">Reputation</div>${common.map(link).join("")}` +
      (industry.length ? `<div class="nav-group">Aggregator management</div>${aggregator}` : "");
  } else {
    html += navLink("overview", "Overview");
  }
  html += `<div class="nav-group">Setup</div>${state.me?.is_staff ? navLink("setup", "Brands & Outlets") : ""}` +
    (state.me?.can_manage && state.me?.client ? navLink("team", "Team") : "") +
    (state.me?.is_staff && state.me?.client ? navLink("alert-settings", "Alerts settings") + navLink("billing", "Billing") : "") + navLink("profile", "Profile");
  if (state.me?.is_staff) html += `<div class="nav-group">Internal</div>${navLink("portfolio", "Client portfolio")}${navLink("internal_menu", "Menu & Discounts")}${navLink("reports_control", "Reports control")}<div class="nav-group">Client management</div>${navLink("clients", "Clients")}${navLink("sessions", "Sessions")}${navLink("report_opens", "Report opens")}${navLink("reply_service", "Reply service")}${navLink("activity", "User activity")}${SHOW_CONSULT ? navLink("consult", "Consultations") : ""}`;
  $("#sidebar").innerHTML = html;
}

// ---------- outlet filter: pick the platform first, then one or more of its outlets ----------
// state.locationId holds the chosen outlet ids as "12" or "12,15,40" ("" = all); every API takes it as outlet_id
const selIds = () => (state.locationId ? String(state.locationId).split(",").filter(Boolean) : []);
const singleId = () => (selIds().length === 1 ? selIds()[0] : "");
const PLATFORM_ID = { zomato: "zomato", swiggy: "swiggy", google: "google" };
// Slots & offers has its own apps in the platform list, kept apart: the other pages have no District or EazyDiner numbers, and it has no Swiggy ones
const DINING_APPS = [{ code: "district", name: "District" }, { code: "eazydiner", name: "EazyDiner" }];
const mainPlatform = () => (currentRoute() === "dining" ? "" : state.platform);
const platformLocations = () => (PLATFORM_ID[mainPlatform()] ? state.locations.filter((l) => l[state.platform]) : state.locations);
const platformName = () => state.config?.connected_platforms.find((p) => p.code === mainPlatform())?.name || "";
const pickSel = new Set();
const OWNERSHIP = [["coco", "COCO", "Company owned (COCO)"], ["foco", "FOCO", "Franchise owned (FOCO)"]];

function outletsLabel() {
  const ids = selIds();
  if (!ids.length) return `All ${platformName() ? platformName() + " " : ""}outlets (${platformLocations().length})`;
  if (ids.length === 1) return state.locations.find((l) => String(l.id) === ids[0])?.label || "1 outlet";
  for (const [code, short] of OWNERSHIP) {  // exactly all of one kind: say so
    const kind = platformLocations().filter((l) => l.ownership === code);
    if (kind.length === ids.length && kind.every((l) => ids.includes(String(l.id)))) return `${short} outlets (${ids.length})`;
  }
  return `${ids.length} outlets`;
}

function showSelectedOutlet() {
  $("#locationBtn").textContent = outletsLabel();
  $("#locationBtn").title = selIds().map((id) => state.locations.find((l) => String(l.id) === id)?.label).filter(Boolean).join("\n");
}

function locationSub(l) {
  const ids = { zomato: l.zomato && `Zomato ${l.zomato}`, swiggy: l.swiggy && `Swiggy ${l.swiggy}`, google: l.google && "Google" };
  return [l.city, PLATFORM_ID[mainPlatform()] ? ids[state.platform] : l.resId].filter(Boolean).join(" · ");
}

// City, then its subzones: each narrows the list under it (and what "Select all" ticks); the search box works within them
const pickGeo = { city: "", area: "", own: "" };
const inGeo = (l) => (!pickGeo.city || l.city === pickGeo.city) && (!pickGeo.area || l.area === pickGeo.area) && (!pickGeo.own || l.ownership === pickGeo.own);
function matchingOutlets() {
  const words = $("#locationSearch").value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  return platformLocations().filter((l) => inGeo(l) && words.every((w) => l.search.includes(w)));
}

function renderOutletGeo() {
  const pool = platformLocations();
  const count = (list, key) => list.reduce((m, l) => (l[key] ? m.set(l[key], (m.get(l[key]) || 0) + 1) : m), new Map());
  const options = (all, m, picked) => `<option value="">${all}</option>` + [...m.keys()].sort((a, b) => a.localeCompare(b))
    .map((v) => `<option value="${esc(v)}" ${v === picked ? "selected" : ""}>${esc(v)} (${m.get(v)})</option>`).join("");
  const cities = count(pool, "city"), areas = count(pool.filter((l) => !pickGeo.city || l.city === pickGeo.city), "area");
  $("#locationCity").innerHTML = options("All cities", cities, pickGeo.city);
  $("#locationArea").innerHTML = options("All subzones", areas, pickGeo.area);
  $("#locationCity").hidden = cities.size < 2;
  $("#locationArea").hidden = areas.size < 2 && !pickGeo.area;
  $("#locationOwn").innerHTML = `<option value="">COCO and FOCO</option>` + OWNERSHIP.map(([code, , name]) =>
    `<option value="${code}" ${code === pickGeo.own ? "selected" : ""}>${name} (${pool.filter((l) => l.ownership === code).length})</option>`).join("");
  $("#locationOwn").hidden = !pool.some((l) => l.ownership);
  $("#locationGeo").hidden = $("#locationCity").hidden && $("#locationArea").hidden && $("#locationOwn").hidden;
}

function renderOutletList() {
  const pool = platformLocations();
  const matches = matchingOutlets();
  const narrowed = pickGeo.city || pickGeo.area || pickGeo.own || $("#locationSearch").value.trim();
  $("#locationList").innerHTML = (!matches.length ? "" : `<label class="outlet-filter-item outlet-filter-all"><input type="checkbox" id="locationAll" ${matches.every((l) => pickSel.has(String(l.id))) ? "checked" : ""}>
      <span><b>Select all${narrowed ? " matching" : ""}</b><small>${plural(matches.length, "outlet")}</small></span></label>`) +
    (matches.map((l) => `<label class="outlet-filter-item ${pickSel.has(String(l.id)) ? "on" : ""}" role="option" aria-selected="${pickSel.has(String(l.id))}">
        <input type="checkbox" data-location="${esc(l.id)}" ${pickSel.has(String(l.id)) ? "checked" : ""}>
        <span><b>${esc(l.label)}</b><small>${esc(locationSub(l))}</small></span></label>`).join("") ||
      `<p class="muted outlet-filter-empty">${pool.length ? "No outlets match" : `No outlets on ${esc(platformName())}`}</p>`);
  $("#locationCount").textContent = pickSel.size ? `${pickSel.size} selected` : "none selected = all";
}

function setOutletPicker(open) {
  $("#locationPop").hidden = !open;
  $("#locationBtn").setAttribute("aria-expanded", String(open));
  if (!open) return;
  pickSel.clear(); selIds().forEach((id) => pickSel.add(id));
  $("#locationSearch").value = "";
  pickGeo.city = ""; pickGeo.area = ""; pickGeo.own = "";
  renderOutletGeo();
  renderOutletList();
  $("#locationSearch").focus();
}

function applyOutlets(ids) {
  state.locationId = ids.join(",");
  showSelectedOutlet();
  setOutletPicker(false);
  render();
}

function renderFilters() {
  showSelectedOutlet();
  const dining = currentRoute() === "dining";
  $("#platformSelect").innerHTML = `<option value="">All platforms</option>` +
    (dining ? DINING_APPS : state.config.connected_platforms).map((p) => `<option value="${p.code}">${esc(p.name)}</option>`).join("");
  $("#platformSelect").value = dining ? state.diningApp || "" : state.platform;
}

async function loadBrand(id) {
  state.brandId = id; store.set("ss_brand", id);
  state.locationId = ""; state.platform = ""; state.diningApp = "";
  clearPayoutFilters();
  const [config, outlets, dining] = await Promise.all([api(`/brands/${id}/config`), api(`/brands/${id}/outlets`), api(`/brands/${id}/dining`, { summary: 1 }).catch(() => ({}))]);
  state.config = config;
  state.hasDining = Boolean(dining.has_dining);
  state.hasDiningPayouts = Boolean(dining.has_dining_payouts);
  state.locations = outlets.outlets.map((o) => {
    const name = o.area || o.outlet_name;
    const label = o.area && o.area.toLowerCase() !== o.outlet_name.toLowerCase() ? `${o.outlet_name} · ${o.area}` : name;
    const resId = [o.zomato && `Zomato ${o.zomato}`, o.swiggy && `Swiggy ${o.swiggy}`].filter(Boolean).join(" · ");
    return { id: o.id, name, label, ownership: o.ownership || "", city: o.city, area: o.area || "", resId, zomato: o.zomato || "", swiggy: o.swiggy || "", google: o.google || "",
             search: [name, o.outlet_name, o.city, o.zomato, o.swiggy].filter(Boolean).join(" ").toLowerCase() };
  }).sort((a, b) => a.city.localeCompare(b.city) || a.name.localeCompare(b.name));
  $("#brandIndustry").textContent = config.brand.industry_name + (config.brand.is_demo ? " · SAMPLE DATA" : "");
  renderFilters();
  const route = currentRoute();
  const offForClient = !state.me?.is_staff && (pageOff(route) || config.modules.some((m) => m.code === route && (m.hidden || m.locked)));
  if (offForClient || (!["setup", "clients", "profile", "team", "billing", "dining", "report", "ownership", "action_points"].includes(route) && !config.modules.some((m) => m.code === route))) location.hash = "#/overview";
  else render();
}

function currentRoute() { return (location.hash.replace(/^#\//, "") || "overview").split("?")[0].split("/")[0]; }
function routeParam() { return (location.hash.replace(/^#\//, "").split("?")[0].split("/")[1]) || ""; }

// While a page loads: blank for the first 300 ms (most pages are ready by then, so nothing flashes), then a grey
// shimmer in the rough shape of a page. Whatever the page renders replaces it.
let renderSeq = 0;
function showPageSkeleton(page) {
  const seq = ++renderSeq;
  page.innerHTML = `<div class="sk-wait"></div>`;
  setTimeout(() => {
    const wait = seq === renderSeq && page.querySelector(":scope > .sk-wait");
    if (!wait) return;
    wait.outerHTML = `<div class="sk" aria-busy="true" aria-label="Loading">
      <div class="sk-tiles">${'<div class="sk-box sk-tile"></div>'.repeat(4)}</div>
      <div class="sk-box sk-card">${'<div class="sk-line"></div>'.repeat(6)}</div></div>`;
  }, 300);
}

let pageSeq = 0;
async function render() {
  if (!state.me) return;
  ensureAssistant();
  renderSidebar();
  destroyCharts();
  STAT_PCT = {};  // each page sets its own tile bars
  closePicker();
  const route = currentRoute(), prevRoute = snapRoute; snapRoute = route;
  if (route === "reconciliation" && prevRoute !== route) clearPayoutFilters();
  // a slow page (Overview makes 8 requests) must not paint over the page opened after it: once a newer render starts,
  // this render's writes go to a throwaway element instead of the screen
  const mine = ++pageSeq, real = $("#page"), sink = document.createElement("div");
  const page = new Proxy(real, {
    get(t, k) { const o = pageSeq === mine ? t : sink, v = o[k]; return typeof v === "function" ? v.bind(o) : v; },
    set(t, k, v) { (pageSeq === mine ? t : sink)[k] = v; return true; },
  });
  // these pages write their own heading: the one of the client's page seen before (and its colours) must not stay above it
  const ownHead = ["portfolio", "sessions", "report_opens", "activity", "consult", "reports_control", "internal_menu", "reply_service", "alert-settings"].includes(route);
  $("#pageTitle").closest(".page-head").style.display = ownHead ? "none" : "";
  if (ownHead) real.classList.remove("ov-glass", "ov-page", "calm");
  showPageSkeleton(page);
  document.body.classList.remove("nav-open");

  // staff-only client management, independent of the selected brand
  if (route === "sessions") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderSessions(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "report_opens") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderReportOpens(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "discounts") { menuPage.tab = "discounts"; location.hash = "#/internal_menu"; return; }  // old links
  if (route === "activity") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try {
      if (routeParam()) await renderActivityUser(page, Number(routeParam()));
      else await renderActivity(page);
    } catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "consult") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderConsult(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "portfolio") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderPortfolio(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "reports_control") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderReportsControl(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "internal_menu") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderInternal(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "reply_service") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderReplyService(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "clients") {
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    try {
      if (routeParam()) await renderClient(page, Number(routeParam()));
      else await renderClients(page);
    } catch (e) {
      page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`;
    }
    return;
  }

  // the user's own account, independent of the selected brand
  if (route === "profile") {
    $("#filters").style.display = "none";
    return renderProfile(page);
  }

  // alert settings and billing are for Compass staff, who arrive from a client's page with its id in the address
  if (route === "alert-settings") {
    const clientId = Number(routeParam()) || state.me.client?.id;
    if (!state.me.is_staff || !clientId) { location.hash = state.me.is_staff ? "#/clients" : "#/overview"; return; }
    $("#filters").style.display = "none";
    try { await renderAlertSettings(page, clientId); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }
  if (route === "team") {
    const clientId = Number(routeParam()) || state.me.client?.id;
    if (!state.me.can_manage || !clientId) { location.hash = state.me.is_staff ? "#/clients" : "#/overview"; return; }
    $("#filters").style.display = "none";
    try {
      await renderTeam(page, clientId);
    } catch (e) {
      page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`;
    }
    return;
  }

  // the client's plan; staff arrive from a client's page with its id in the address
  if (route === "billing") {
    const clientId = Number(routeParam()) || state.me.client?.id;
    if (!state.me.is_staff || !clientId) { location.hash = state.me.is_staff ? "#/clients" : "#/overview"; return; }
    $("#filters").style.display = "none";
    try {
      await renderBilling(page, clientId);
    } catch (e) {
      page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`;
    }
    return;
  }

  // Brands & Outlets is set up by Compass staff only
  if (route === "setup" && !state.me.is_staff) { location.hash = "#/overview"; return; }

  // no brand yet: keep the normal layout and point to the next step
  if (!state.config) {
    $("#filters").style.display = "none";
    if (state.me.outlet_limited) {
      $("#pageTitle").textContent = "Overview";
      $("#pageSub").textContent = state.me.client ? state.me.client.name : "Codeonto";
      page.innerHTML = `<div class="card empty-state">${icon("setup")}
        <h3>No outlets assigned yet</h3>
        <p>Ask your account owner to give your login access to your outlets.</p></div>`;
      return;
    }
    if (route === "setup") {
      $("#pageTitle").textContent = "Brands & Outlets";
      $("#pageSub").textContent = "Create a brand, then map its stores";
      return renderSetup(page, { creating: true });
    }
    $("#pageTitle").textContent = "Overview";
    $("#pageSub").textContent = state.me.client ? state.me.client.name : "Codeonto";
    page.innerHTML = `<div class="card empty-state">${icon("setup")}
      <h3>No brands yet</h3>
      <p>${state.me.is_staff
        ? "Add a client and assign its Zomato, Swiggy and Google IDs, then create its brands."
        : "The Codeonto team is setting up your brands and outlets. They will appear here once they are ready."}</p>
      ${state.me.is_staff ? `<div class="btn-row" style="justify-content:center;margin-top:14px">
        <a class="btn blue" href="#/clients">Manage clients</a>
        <a class="btn light" href="#/setup">Create a brand</a>
      </div>` : ""}</div>`;
    return;
  }

  if (route === "action_points") {  // the brand picked in the header, on its own fixed dates: no filters
    if (!state.me.is_staff) { location.hash = "#/overview"; return; }
    $("#filters").style.display = "none";
    $("#pageTitle").textContent = "Action points";
    $("#pageSub").textContent = `${state.config.brand.name} · for the SocialSpork team only`;
    try { await renderActionPoints(page); }
    catch (e) { page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`; }
    return;
  }

  const isSetup = route === "setup";
  renderFilters();
  $("#filters").style.display = isSetup ? "none" : "";
  $("#outletFilter").style.display = route === "ownership" ? "none" : "";  // the comparison covers every outlet of the client
  $("#pageTitle").textContent = isSetup ? "Brands & Outlets" : PERF_CODES.includes(route) ? "Performance" : route === "dining" ? "Slots & offers" : route === "report" ? "Export reports" : route === "ownership" ? "COCO vs FOCO" : moduleName(route);
  $("#pageSub").textContent = isSetup
    ? "Name your brand and map each outlet to its Google, Zomato and Swiggy listing"
    : route === "ownership" ? `${state.config.brand.client} · all brands · ${periodLabel()}`
    : `${state.config.brand.name} · ${outletsLabel().replace(/ \(\d+\)$/, "")} · ${periodLabel()}`;
  const lockedModule = state.config.modules.find((m) => m.code === route && m.locked);
  if (lockedModule) return renderLocked(page, lockedModule);
  page.classList.toggle("ov-glass", !isSetup);
  page.classList.toggle("ov-page", route === "overview");  // the Overview page gets a little air under its title and a soft top edge on its gradient
  page.classList.toggle("calm", route === "reviews" || route === "tickets");  // a plainer look for these two pages: solid white cards, hairline borders, no gradients or glass
  try {
    if (isSetup) await renderSetup(page, { creating: Boolean(setup.newBrandClientId) });
    else if (route === "overview") { const arrived = prevRoute !== "overview"; await renderOverview(page); if (SNAP_ON_OVERVIEW && arrived) setTimeout(() => { if (currentRoute() === "overview") showSnapshot(true); }, 600); }
    else if (route === "reviews") await renderReviews(page);
    else if (route === "stock_outs") await renderStockOuts(page);
    else if (route === "tickets") await renderComplaints(page);
    else if (route === "items") await renderItems(page);
    else if (route === "store_uptime") await renderUptime(page);
    else if (route === "reconciliation") {
      if (state.hasDiningPayouts && state.reconView === "dining") await renderDiningPayouts(page);
      else { await (brandsTogether() ? renderBrandPayouts(page) : renderReconciliation(page)); addReconToggle(page); }
    }
    else if (route === "marketplace_ads") await renderAds(page);
    else if (route === "menu_mix") await renderMenuMix(page);
    else if (route === "alerts") await renderAlerts(page);
    else if (route === "listings") await renderListings(page);
    else if (route === "competitors") await renderCompetition(page);
    else if (route === "dining") await renderDiningPage(page);
    else if (route === "report") await renderReport(page);
    else if (route === "ownership") await renderOwnership(page);
    else if (state.config.kpis.some((k) => k.module === route)) await renderModule(page, route);
    else renderComingSoon(page, route);
    if (PERF_CODES.includes(route)) addPerfTabs(page, route);
    if (FEEDBACK_CODES.includes(route)) addFeedbackTabs(page, route);
    if (!isSetup) animateOverview(page);
  } catch (e) {
    page.innerHTML = `<div class="card empty-state"><h3>Couldn't load this page</h3><p>${esc(userMessage(e))}</p></div>`;
  }
}

// Tabs across the top of the Performance pages: one per marketplace page the brand has.
// Reviews and Complaints are two tabs of one place: what customers say. A client sees a tab only if that page is open to them.
const FEEDBACK_TABS = [["reviews", "Reviews"], ["tickets", "Complaints"]];
const FEEDBACK_CODES = FEEDBACK_TABS.map(([c]) => c);
const feedbackTabs = () => FEEDBACK_TABS.filter(([code]) => state.config?.modules.some((m) => m.code === code && !m.locked && (state.me?.is_staff || !m.hidden)));
function addFeedbackTabs(page, route) {
  const tabs = feedbackTabs();
  if (tabs.length < 2) return;
  page.insertAdjacentHTML("afterbegin", `<div class="segmented feedback-tabs" style="margin-bottom:16px">${tabs.map(([code, label]) =>
    `<button data-go="${code}" class="${code === route ? "active" : ""}">${label}</button>`).join("")}</div>`);
  page.querySelectorAll(".feedback-tabs [data-go]").forEach((b) => { b.onclick = () => { location.hash = `#/${b.dataset.go}`; }; });
}

function addPerfTabs(page, route) {
  const have = new Set(state.config.modules.filter((m) => !m.locked).map((m) => m.code));
  const tabs = PERF_TABS.filter(([code]) => (code === "menu_mix" ? state.me?.is_staff || !pageOff("menu_mix") : have.has(code)));  // Menu mix is not a module: it opens with Sales
  if (tabs.length < 2) return;
  page.insertAdjacentHTML("afterbegin", `<div class="segmented perf-tabs" style="margin-bottom:16px;flex-wrap:wrap">${tabs.map(([code, label]) =>
    `<button data-go="${code}" class="${code === route ? "active" : ""}">${label}</button>`).join("")}</div>`);
  page.querySelectorAll(".perf-tabs [data-go]").forEach((b) => { b.onclick = () => { location.hash = `#/${b.dataset.go}`; }; });
}

// ---------- Export reports: pick the modules and the dates, check the data, download Excel or PDF ----------
const expState = { start: "", end: "", order: null, preset: "", tables: false, compact: false, text: null };  // text: the person's own wording for the written part, null = automatic
const exSvg = (d, c = "currentColor") => `<svg class="ex-ico" viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="${c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const EX_ICON = {
  pdf: exSvg('<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>'),
  xlsx: exSvg('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 4v16"/>'),
  wa: `<svg class="ex-ico" viewBox="0 0 24 24" width="17" height="17" fill="#25D366"><path d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm5.2 14.1c-.2.6-1.3 1.2-1.8 1.2-.5.1-1 .2-3.3-.7-2.8-1.2-4.6-4-4.7-4.2-.1-.2-1.1-1.5-1.1-2.8s.7-2 .9-2.3c.2-.3.5-.3.7-.3h.5c.2 0 .4 0 .6.5l.9 2.1c.1.2.1.4 0 .5l-.4.6-.4.4c-.1.2-.3.3-.1.6.2.3.8 1.3 1.7 2.1 1.2 1 2.1 1.3 2.4 1.5.3.1.4.1.6-.1l.8-1c.2-.3.4-.2.6-.1l2 .9c.3.1.5.2.5.3.1.2.1.8-.1 1.4z"/></svg>`,
  more: exSvg('<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>'),
  mail: exSvg('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>', "#D9480F"),
};

async function renderReport(page) {
  const yest = new Date(); yest.setDate(yest.getDate() - 1);
  if (!expState.start) { const r = range(); expState.start = r.start; expState.end = r.end; }
  const meta = await api(`/brands/${state.brandId}/report`, { ...exportFilters(), check: 1 });
  const mods = new Map(meta.modules.map((m) => [m.key, m]));
  if (!expState.order) expState.order = meta.modules.map((m) => m.key);
  expState.order = expState.order.filter((k) => mods.has(k));
  const presets = [["7", "Last 7 days"], ["30", "Last 30 days"], ["month", "This month"], ["last", "Last month"]];
  const platName = state.platform ? platformName() : "All platforms";
  page.innerHTML = `<div class="ex-wrap"><div class="card ex">
    <h3>Export a report</h3>
    <p class="muted" style="margin:2px 0 14px">Pick the dates, drag what to include, and watch the preview. Download it as Excel or PDF, or send it.</p>
    <div class="ex-label">Dates</div>
    <div class="ex-row">${presets.map(([k, t]) => `<button type="button" class="chip-btn" data-preset="${k}">${t}</button>`).join("")}
      <span class="ex-dates"><label>From <input type="date" id="exStart" max="${isoDate(new Date())}"></label><label>To <input type="date" id="exEnd" max="${isoDate(new Date())}"></label></span></div>
    <div class="ex-label">What to include <small class="muted">drag between the lists, or drag to reorder</small> <button type="button" class="link-btn" id="exAll">all</button> · <button type="button" class="link-btn" id="exNone">none</button></div>
    <div class="ex-dnd">
      <div class="ex-col"><h4>In the report <small class="muted">in this order</small></h4><div class="ex-list" id="exIn" data-zone="in"></div></div>
      <div class="ex-col"><h4>Left out</h4><div class="ex-list" id="exOut" data-zone="out"></div></div>
    </div>
    <p class="muted" style="font-size:12.5px;margin:12px 0 10px">${esc(outletsLabel())} · ${esc(platName)}. Change these with the filters at the top of the page.</p>
    <div id="exCheck" class="rp-data">Checking the data…</div>
    <label class="ex-tables"><input type="checkbox" id="exCompact" ${expState.compact ? "checked" : ""}><span><b>Short report (3 pages)</b><small class="muted">Overview and next steps, Zomato and Swiggy side by side with weekdays against weekends, then payouts. Ignores the section list below.</small></span></label>
    <label class="ex-tables"><input type="checkbox" id="exTables" ${expState.tables ? "checked" : ""}><span><b>Include the detailed tables in the PDF</b><small class="muted">Off: the picture pages only. On: the picture pages plus every number, outlet by outlet.</small></span></label>
    <details class="ex-edit" id="exEdit"${expState.text ? " open" : ""}><summary><b>Edit the written text</b><small class="muted">Change or remove lines of the overview and next steps, add your own, or add a note. Applies to the PDF.</small></summary><div id="exEditBody"></div></details>
    <div class="ex-actions">
      <div class="ex-group"><span class="ex-glabel">Download</span><button class="btn light ex-btn" id="exPdf">${EX_ICON.pdf}PDF</button><button class="btn light ex-btn" id="exXlsx">${EX_ICON.xlsx}Excel</button></div>
      <div class="ex-group"><span class="ex-glabel">Share the PDF</span><button class="btn light ex-btn" id="exWa">${EX_ICON.wa}WhatsApp</button><button class="btn light ex-btn" id="exMail">${EX_ICON.mail}Email</button><button class="btn light ex-btn" id="exMore" title="AirDrop, Messages and other apps">${EX_ICON.more}More</button></div>
    </div></div>
    <aside class="ex-side"><div class="card ex-prev">
      <div class="ex-prev-head"><b>Preview</b><span class="ex-prev-r"><span class="muted" id="exPrevState"></span><button class="ex-z ex-max-btn" id="exMax" title="Maximize the preview (Esc to close)" aria-label="Maximize"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg></button></span></div>
      <div class="ex-frame-wrap"><iframe id="exFrame" title="Report preview"></iframe><div class="ex-busy" id="exBusy">Building the preview…</div></div>
      <div class="ex-send"><div class="ex-chip" id="exChip" draggable="true" title="Drag onto WhatsApp or Email">${EX_ICON.pdf}<span><b id="exChipName">report.pdf</b><small class="muted">drag me to send</small></span></div>
        <div class="ex-drop" data-via="wa">${EX_ICON.wa}<span>WhatsApp</span></div><div class="ex-drop" data-via="mail">${EX_ICON.mail}<span>Email</span></div><div class="ex-drop" data-via="system" title="AirDrop, Messages and other apps">${EX_ICON.more}<span>More apps</span></div></div>
    </div></aside></div>`;
  const setMax = (on) => { const p = page.querySelector(".ex-prev"); p.classList.toggle("ex-max", on); document.body.classList.toggle("ex-noscroll", on); $("#exMax").innerHTML = on ? `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M9 4v5H4M20 9h-5V4M15 20v-5h5M4 15h5v5"/></svg>` : `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>`; };
  $("#exMax").onclick = () => setMax(!page.querySelector(".ex-prev").classList.contains("ex-max"));
  if (!window._exEsc) { window._exEsc = true; document.addEventListener("keydown", (e) => { if (e.key === "Escape" && document.querySelector(".ex-prev.ex-max")) { document.querySelector(".ex-prev").classList.remove("ex-max"); document.body.classList.remove("ex-noscroll"); const b = document.getElementById("exMax"); if (b) b.innerHTML = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/></svg>`; } }); }
  const wrap = page.querySelector(".ex-wrap");  // per-render handlers go on this, not on `page`, which outlives the render
  const $s = $("#exStart"), $e = $("#exEnd");
  $s.value = expState.start; $e.value = expState.end;
  let cov = null, timer = null, prevTimer = null, prevSeq = 0, prevUrl = null, prevBlob = null, prevSig = "";
  const nm = (g) => `${g.name} (${g.platform === "swiggy" ? "Swiggy" : "Zomato"})`;
  const dayLbl = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  // a name a person would give it: "Brand Name - Golf Course - Zomato - Performance report - 20 Nov to 26 Nov 2026" (the outlet and the platform only when one is chosen)
  const fileBase = () => {
    const d = (iso, year) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(year ? { year: "numeric" } : {}) });
    const ids = String(state.locationId || "").split(",").filter(Boolean);
    const outlet = ids.length === 1 ? (state.locations.find((l) => String(l.id) === ids[0])?.name || "") : "";
    const plat = { zomato: "Zomato", swiggy: "Swiggy" }[state.platform] || "";
    const { start, end } = expState;
    const period = start === end ? d(start, true) : `${d(start, start.slice(0, 4) !== end.slice(0, 4))} to ${d(end, true)}`;
    return [state.config?.brand?.name, outlet, plat, "Performance report", period].filter(Boolean).join(" - ").replace(/[\\/:*?"<>|]/g, "");
  };
  const fileName = () => `${fileBase()}.pdf`;
  const sig = () => JSON.stringify([expState.start, expState.end, state.locationId, state.platform, expState.order, expState.tables, expState.compact, expState.text]);
  // with edited text the PDF is asked for by POST: the wording travels in the body, too long for an address
  const pdfFetch = (url) => (expState.text
    ? apiFetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: expState.text }) })
    : apiFetch(url));
  const pdfUrl = () => {  // modules is always sent: an empty list means "none", not "all"
    const url = new URL(`${API}/brands/${state.brandId}/report/pdf`, location.origin);
    const f = exportFilters();
    ["start", "end", "outlet_id", "platform"].forEach((k) => { if (f[k] !== "" && f[k] != null) url.searchParams.set(k, f[k]); });
    url.searchParams.set("modules", expState.order.join(","));
    if (expState.tables) url.searchParams.set("tables", "1");
    if (expState.compact) { url.searchParams.set("layout", "compact"); url.searchParams.set("modules", "overview,recommendations"); }  // the short report brings its own pages: only the written part comes from the section list
    return url;
  };
  const okToExport = () => expState.start && expState.end && expState.end >= expState.start && expState.order.length > 0;
  const paint = () => {
    page.querySelectorAll("[data-preset]").forEach((b) => b.classList.toggle("on", b.dataset.preset === expState.preset));
    $("#exPdf").disabled = $("#exXlsx").disabled = $("#exWa").disabled = $("#exMail").disabled = $("#exMore").disabled = !okToExport();
    $("#exChip").classList.toggle("off", !okToExport());
    $("#exChipName").textContent = fileName();
    $("#exChip").title = `${fileName()}\nDrag onto WhatsApp or Email`;  // the full name on hover, not only the hint
  };
  // ---- the PDF, built once per set of choices and reused by the preview, Download and Share ----
  const getPdf = async () => {
    if (prevBlob && prevSig === sig()) return prevBlob;
    const res = await pdfFetch(pdfUrl());
    if (!res.ok) throw userError("The file couldn't be made right now. Please try again in a moment.");
    return res.blob();
  };
  const refreshPreview = () => {
    clearTimeout(prevTimer);
    prevTimer = setTimeout(async () => {
      const seq = ++prevSeq, mine = sig(), busy = $("#exBusy"), st = $("#exPrevState");
      if (!busy) return;
      if (!okToExport()) { busy.textContent = expState.order.length ? "Pick a start date that is on or before the end date." : "Nothing is picked yet: drag a section into the report."; busy.classList.add("show"); st.textContent = ""; return; }
      busy.textContent = "Building the preview…"; busy.classList.add("show"); st.textContent = "updating";
      try {
        const res = await pdfFetch(pdfUrl());
        if (!res.ok) throw new Error("preview failed");
        const blob = await res.blob();
        if (seq !== prevSeq || !$("#exFrame")) return;  // a newer choice has been made since
        if (prevUrl) URL.revokeObjectURL(prevUrl);
        prevBlob = blob; prevSig = mine; prevUrl = URL.createObjectURL(blob);
        $("#exFrame").src = `${prevUrl}#toolbar=0&navpanes=0&view=FitH`;
        busy.classList.remove("show"); st.textContent = "up to date";
      } catch (err) {
        if (seq !== prevSeq) return;
        busy.textContent = "The preview couldn't be built right now. The download still works."; busy.classList.add("show"); st.textContent = "";
      }
    }, 550);
  };
  // ---- the two lists: what is in the report, in order, and what is left out ----
  const item = (k, inList) => { const m = mods.get(k); return `<div class="ex-item" draggable="true" data-key="${k}"><span class="ex-grip" aria-hidden="true">⠿</span><span class="ex-item-text"><b>${esc(m.name)}</b><small class="muted">${esc(m.about)}</small></span><button type="button" class="ex-x" data-toggle="${k}" aria-label="${inList ? "Leave out" : "Add to the report"} ${esc(m.name)}" title="${inList ? "Leave out" : "Add to the report"}">${inList ? "×" : "+"}</button></div>`; };
  const drawLists = () => {
    const out = meta.modules.map((m) => m.key).filter((k) => !expState.order.includes(k));
    $("#exIn").innerHTML = expState.order.map((k) => item(k, true)).join("") || `<p class="ex-empty muted">Drag sections here to put them in the report.</p>`;
    $("#exOut").innerHTML = out.map((k) => item(k, false)).join("") || `<p class="ex-empty muted">Everything is in the report.</p>`;
    paint();
  };
  const changed = () => { drawLists(); refreshPreview(); };
  const move = (key, zone, index) => {
    expState.order = expState.order.filter((k) => k !== key);
    if (zone === "in") expState.order.splice(Math.min(index ?? expState.order.length, expState.order.length), 0, key);
    changed();
  };
  const dropIndex = (list, y) => {  // where among the items a pointer at height y would drop
    const items = [...list.querySelectorAll(".ex-item:not(.dragging)")];
    const i = items.findIndex((el) => { const r = el.getBoundingClientRect(); return y < r.top + r.height / 2; });
    return i < 0 ? items.length : i;
  };
  let dragKey = null;
  page.querySelectorAll(".ex-list").forEach((list) => {
    list.addEventListener("dragover", (e) => { if (!dragKey) return; e.preventDefault(); list.classList.add("over"); const i = dropIndex(list, e.clientY); list.querySelectorAll(".ex-item").forEach((el) => el.classList.remove("before", "after")); const its = [...list.querySelectorAll(".ex-item:not(.dragging)")]; if (its[i]) its[i].classList.add("before"); else if (its.length) its[its.length - 1].classList.add("after"); });
    list.addEventListener("dragleave", (e) => { if (!list.contains(e.relatedTarget)) { list.classList.remove("over"); list.querySelectorAll(".ex-item").forEach((el) => el.classList.remove("before", "after")); } });
    list.addEventListener("drop", (e) => { if (!dragKey) return; e.preventDefault(); const key = dragKey; dragKey = null; const zone = list.dataset.zone, idx = zone === "in" ? dropIndex(list, e.clientY) : null; list.classList.remove("over"); move(key, zone, idx); });
  });
  wrap.addEventListener("dragstart", (e) => { const it = e.target.closest?.(".ex-item"); if (!it) return; dragKey = it.dataset.key; it.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", dragKey); });
  wrap.addEventListener("dragend", (e) => { dragKey = null; wrap.querySelectorAll(".dragging, .over, .before, .after").forEach((el) => el.classList.remove("dragging", "over", "before", "after")); });
  wrap.addEventListener("click", (e) => { const t = e.target.closest?.("[data-toggle]"); if (!t) return; const k = t.dataset.toggle; move(k, expState.order.includes(k) ? "out" : "in", null); });
  $("#exAll").onclick = () => { expState.order = meta.modules.map((m) => m.key); changed(); };
  $("#exNone").onclick = () => { expState.order = []; changed(); };
  // ---- the data check ----
  const check = async () => {
    paint();
    const box = $("#exCheck");
    if (!expState.start || !expState.end || expState.end < expState.start) { box.className = "rp-data warn"; box.textContent = "Pick a start date that is on or before the end date."; cov = null; return; }
    box.className = "rp-data"; box.textContent = "Checking the data…";
    try {
      const d = await api(`/brands/${state.brandId}/report`, { ...exportFilters(), check: 1 });
      cov = d.coverage;
      if (!cov.days) { box.className = "rp-data"; box.textContent = cov.note || ""; return; }
      if (cov.complete) { box.className = "rp-data ok"; box.textContent = `✓ Sales data is complete for all ${cov.days} days (${dayLbl(cov.from)} – ${dayLbl(cov.to)}). Today is left out, its numbers are still filling in.`; return; }
      box.className = "rp-data warn";
      box.innerHTML = `<details><summary>⚠ ${cov.gaps.length} outlet${cov.gaps.length === 1 ? "" : "s"}/platform${cov.gaps.length === 1 ? "" : "s"} have days with no sales data in ${dayLbl(cov.from)} – ${dayLbl(cov.to)}. Totals leave these days out.</summary>
        <table class="tbl"><thead><tr><th>Outlet</th><th>Days missing</th><th>Which days</th></tr></thead><tbody>${cov.gaps.slice(0, 30).map((g) => `<tr><td>${esc(nm(g))}</td><td>${g.missing_days}${g.no_data ? " (all)" : ""}</td><td>${esc(g.ranges.join(", "))}</td></tr>`).join("")}</tbody></table>
        ${cov.gaps.length > 30 ? `<p class="muted">…and ${cov.gaps.length - 30} more, all listed in the file.</p>` : ""}</details>`;
    } catch (err) { cov = null; box.className = "rp-data warn"; box.textContent = userMessage(err); }
  };
  const later = () => { clearTimeout(timer); timer = setTimeout(check, 350); };
  const setDates = (a, b, preset = "") => { expState.start = a; expState.end = b; expState.preset = preset; $s.value = a; $e.value = b; later(); paint(); refreshPreview(); };
  page.querySelectorAll("[data-preset]").forEach((b) => b.onclick = () => {
    const end = new Date(yest), k = b.dataset.preset;
    if (k === "7" || k === "30") { const st = new Date(end); st.setDate(end.getDate() - (Number(k) - 1)); setDates(isoDate(st), isoDate(end), k); }
    else if (k === "month") setDates(isoDate(new Date(end.getFullYear(), end.getMonth(), 1)), isoDate(end), k);
    else setDates(isoDate(new Date(end.getFullYear(), end.getMonth() - 1, 1)), isoDate(new Date(end.getFullYear(), end.getMonth(), 0)), k);
  });
  $s.onchange = () => setDates($s.value, expState.end);
  $e.onchange = () => setDates(expState.start, $e.value);
  $("#exTables").onchange = (e) => { expState.tables = e.target.checked; refreshPreview(); };
  $("#exCompact").onchange = (e) => { expState.compact = e.target.checked; refreshPreview(); };
  // ---- the written text, in the person's own words: loaded from the automatic text the first time the panel opens ----
  const lvls = ["High", "Medium", "Low"];
  const drawEdit = () => {
    const t = expState.text, body = $("#exEditBody");
    if (!body || !t) return;
    body.innerHTML = `<div class="ex-ed-part"><div class="ex-ed-h">Overview <small class="muted">one paragraph per box</small></div>
        ${t.overview.map((x, i) => `<div class="ex-ed-row"><textarea rows="3" data-ov="${i}">${esc(x)}</textarea><button type="button" class="ex-x" data-ov-del="${i}" title="Remove this paragraph" aria-label="Remove this paragraph">×</button></div>`).join("")}
        <button type="button" class="link-btn" id="exOvAdd">+ Add a paragraph</button></div>
      <div class="ex-ed-part"><div class="ex-ed-h">Recommended next steps</div>
        ${t.recommendations.map((x, i) => `<div class="ex-ed-rec"><div class="ex-ed-row"><input type="text" data-rt="${i}" value="${esc(x.title)}" placeholder="Step"><select data-rl="${i}">${lvls.map((l) => `<option${l === x.level ? " selected" : ""}>${l}</option>`).join("")}</select><button type="button" class="ex-x" data-rec-del="${i}" title="Remove this step" aria-label="Remove this step">×</button></div><textarea rows="2" data-rd="${i}" placeholder="What to do and why">${esc(x.detail)}</textarea></div>`).join("")}
        <button type="button" class="link-btn" id="exRecAdd">+ Add a step</button></div>
      <div class="ex-ed-part"><div class="ex-ed-h">Note <small class="muted">printed at the end of the overview</small></div><textarea rows="2" id="exNote" placeholder="e.g. Diwali week: the outlet was shut on 1 Nov">${esc(t.note || "")}</textarea></div>
      <p class="muted ex-ed-foot">Your wording replaces the automatic text in the PDF. Changed the dates or outlets? <button type="button" class="link-btn" id="exEdReset">Go back to the automatic text</button></p>`;
  };
  const loadEdit = async () => {
    const body = $("#exEditBody");
    body.innerHTML = `<p class="muted">Loading the text…</p>`;
    try {
      // the same dates, outlets and sections as the PDF: the next steps are worked out from the sections in the report
      const q = Object.fromEntries(pdfUrl().searchParams); delete q.tables; delete q.layout;
      const d = await api(`/brands/${state.brandId}/report`, q);
      const plain = (x) => String(x || "").replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
      expState.text = { overview: (d.overview || []).map(plain), recommendations: (d.recommendations || []).map((x) => ({ title: plain(x.title), detail: plain(x.detail), level: x.level || "Medium" })), note: "" };
      drawEdit(); refreshPreview();
    } catch (e) { body.innerHTML = `<p class="muted">The text couldn't be loaded right now. Close this and open it again.</p>`; }
  };
  $("#exEdit").addEventListener("toggle", () => { if ($("#exEdit").open && !expState.text) loadEdit(); });
  if (expState.text) drawEdit();
  let edTimer = null;
  const edited = () => { clearTimeout(edTimer); edTimer = setTimeout(refreshPreview, 700); };
  $("#exEditBody").addEventListener("input", (e) => {
    const t = expState.text, el = e.target, d = el.dataset;
    if (!t) return;
    if (d.ov != null) t.overview[+d.ov] = el.value;
    else if (d.rt != null) t.recommendations[+d.rt].title = el.value;
    else if (d.rd != null) t.recommendations[+d.rd].detail = el.value;
    else if (el.id === "exNote") t.note = el.value;
    else return;
    edited();
  });
  $("#exEditBody").addEventListener("change", (e) => { const d = e.target.dataset; if (d.rl != null && expState.text) { expState.text.recommendations[+d.rl].level = e.target.value; edited(); } });
  $("#exEditBody").addEventListener("click", (e) => {
    const t = expState.text, b = e.target.closest?.("button");
    if (!t || !b) return;
    if (b.dataset.ovDel != null) t.overview.splice(+b.dataset.ovDel, 1);
    else if (b.dataset.recDel != null) t.recommendations.splice(+b.dataset.recDel, 1);
    else if (b.id === "exOvAdd") t.overview.push("");
    else if (b.id === "exRecAdd") t.recommendations.push({ title: "", detail: "", level: "Medium" });
    else if (b.id === "exEdReset") { expState.text = null; loadEdit(); return; }
    else return;
    drawEdit(); edited();
  });
  // ---- Download ----
  const saveBlob = (blob, name) => { const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000); };
  const download = (kind) => async (e) => {
    const btn = e.currentTarget, label = btn.lastChild.textContent;
    if (cov && !cov.complete && cov.days) {  // tell them before the file is made, not after
      const lines = cov.gaps.slice(0, 6).map((g) => `• ${nm(g)}: ${g.no_data ? "no data at all" : g.ranges.join(", ")}`).join("\n");
      if (!confirm(`Some days have no sales data:\n\n${lines}${cov.gaps.length > 6 ? `\n…and ${cov.gaps.length - 6} more` : ""}\n\nThe file leaves these days out and lists them ${kind === "pdf" ? "on its last page" : 'on a "Data gaps" sheet'}. Download it anyway?`)) return;
    }
    btn.disabled = true; btn.lastChild.textContent = "Preparing…";
    try {
      if (kind === "pdf") saveBlob(await getPdf(), fileName());
      else {
        const url = new URL(`${API}/brands/${state.brandId}/report/xlsx`, location.origin);
        Object.entries(exportFilters()).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
        const res = await apiFetch(url);
        if (!res.ok) throw userError("The file couldn't be made right now. Please try again in a moment.");
        saveBlob(await res.blob(), `${fileBase()}.xlsx`);
      }
    } catch (err) { toast(userMessage(err)); }
    btn.disabled = false; btn.lastChild.textContent = label; paint();
  };
  $("#exXlsx").onclick = download("xlsx");
  $("#exPdf").onclick = download("pdf");
  // ---- Share the PDF: the phone's share sheet when it can attach the file, else download it and open WhatsApp / mail with the message ready ----
  const sharePdf = async (via, btn) => {
    if (!okToExport()) { toast("Pick the dates and at least one section first."); return; }
    const label = btn?.lastChild?.textContent;
    if (btn) { btn.disabled = true; btn.lastChild.textContent = "Preparing…"; }
    try {
      const blob = await getPdf(), name = fileName();
      const file = new File([blob], name, { type: "application/pdf" });
      const title = `${dayLbl(expState.start)} – ${dayLbl(expState.end)} report`;
      // the system share sheet on a phone or tablet (WhatsApp is in it) or when asked for ("More"); on a computer, WhatsApp and Email do the direct thing
      const touch = matchMedia("(pointer: coarse)").matches;
      if (navigator.canShare?.({ files: [file] }) && (via === "system" || touch)) { try { await navigator.share({ files: [file], title, text: title }); } catch (err) { if (err.name !== "AbortError") throw err; } }
      else if (via === "system") { saveBlob(blob, name); toast(`PDF downloaded: ${name}`); }
      else {
        // a browser on a computer can't attach a file to WhatsApp or mail, so the PDF is kept on the server under a long random address and the message carries that link
        let link = "";
        try {
          const url = pdfUrl(); url.pathname = url.pathname.replace(/\/report\/pdf$/, "/report/share");
          url.searchParams.set("name", name);  // the readable file name is kept on the server, so the link itself stays short
          const res = await apiFetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(expState.text ? { text: expState.text } : {}) });
          if (res.ok) link = location.origin + (await res.json()).path;
        } catch (e) { /* falls back to downloading the file below */ }
        if (link) {
          const msg = `${title}\n${link}`;
          if (via === "wa") window.open(`https://wa.me/?text=${encodeURIComponent(msg)}`, "_blank", "noopener");
          else location.href = `mailto:?subject=${encodeURIComponent(title)}&body=${encodeURIComponent(msg)}`;
          toast("Link ready: it opens the PDF and works for 7 days");
        } else {
          saveBlob(blob, name);
          const msg = `${title}.`;
          if (via === "wa") window.open(`https://wa.me/?text=${encodeURIComponent(msg)}`, "_blank", "noopener");
          else location.href = `mailto:?subject=${encodeURIComponent(title)}&body=${encodeURIComponent(msg)}`;
          toast(`PDF downloaded: attach ${name} in ${via === "wa" ? "WhatsApp" : "your mail"}`);
        }
      }
    } catch (err) { toast(userMessage(err)); }
    if (btn) { btn.disabled = false; btn.lastChild.textContent = label; paint(); }
  };
  $("#exWa").onclick = (e) => sharePdf("wa", e.currentTarget);
  $("#exMail").onclick = (e) => sharePdf("mail", e.currentTarget);
  $("#exMore").onclick = (e) => sharePdf("system", e.currentTarget);
  // ---- drag the report chip onto WhatsApp or Email ----
  const chip = $("#exChip");
  chip.addEventListener("dragstart", (e) => { if (!okToExport()) { e.preventDefault(); return; } dragKey = null; e.dataTransfer.effectAllowed = "copy"; e.dataTransfer.setData("text/plain", fileName()); wrap.classList.add("sending"); });
  chip.addEventListener("dragend", () => wrap.classList.remove("sending"));
  page.querySelectorAll(".ex-drop").forEach((z) => {
    z.addEventListener("dragover", (e) => { if (wrap.classList.contains("sending")) { e.preventDefault(); z.classList.add("over"); } });
    z.addEventListener("dragleave", () => z.classList.remove("over"));
    z.addEventListener("drop", (e) => { e.preventDefault(); z.classList.remove("over"); wrap.classList.remove("sending"); sharePdf(z.dataset.via, null); });
    z.addEventListener("click", () => sharePdf(z.dataset.via, null));
  });
  drawLists();
  check();
  refreshPreview();
}

// the filters an export uses: the page's own dates and modules, plus the outlet and platform picked at the top
function exportFilters() {
  return { start: expState.start, end: expState.end, outlet_id: state.locationId, platform: state.platform, modules: (expState.order || []).join(",") };
}

// Sidebar page "Slots & offers": dining offers and bookable slots, for brands that have a dining outlet.
async function renderDiningPage(page) {
  const v = state.diningTab === "menu" ? "menu" : "offers";
  page.innerHTML = `<div class="segmented recon-toggle" style="margin-bottom:16px;width:fit-content"><button data-v="offers" class="${v === "offers" ? "active" : ""}">Offers</button><button data-v="menu" class="${v === "menu" ? "active" : ""}">Menu</button></div>${v === "offers" ? `<button class="btn light" id="diningXlsx" style="float:right">Export Excel</button>` : ""}<div id="diningView"></div>`;
  $("#diningXlsx")?.addEventListener("click", (e) => exportDining(e.currentTarget));
  page.querySelector(".recon-toggle").onclick = (e) => {
    const b = e.target.closest("[data-v]"); if (!b || b.dataset.v === v) return;
    state.diningTab = b.dataset.v; renderDiningPage(page);
  };
  if (v === "menu") { renderDiningMenu($("#diningView"), await api(`/brands/${state.brandId}/dining/menu`, { outlet_id: state.locationId })); return; }
  const d = await api(`/brands/${state.brandId}/dining`, { outlet_id: state.locationId, ...range() });
  renderDiningView($("#diningView"), d);
}

// Download the Slots & offers page (same outlet and dates) as an .xlsx
async function exportDining(btn) {
  btn.disabled = true; const label = btn.textContent; btn.textContent = "Preparing…";
  try {
    const url = new URL(`${API}/brands/${state.brandId}/dining/export`, location.origin);
    Object.entries({ outlet_id: state.locationId, platform: state.diningApp, ...range() }).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
    const res = await apiFetch(url);
    if (!res.ok) throw userError("The file couldn't be made right now. Please try again in a moment.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = `slots-and-offers_${new Date().toISOString().slice(0, 10)}.xlsx`;
    a.click(); URL.revokeObjectURL(a.href);
  } catch (e) { toast(userMessage(e)); }
  btn.disabled = false; btn.textContent = label;
}

// Dining menu prices next to delivery prices: a summary strip, then one collapsed row per outlet.
function renderDiningMenu(box, d) {
  const outlets = d.outlets || [];
  if (!outlets.length) { box.innerHTML = `<div class="card empty-state"><h3>No dining outlets in this selection</h3></div>`; return; }
  const withData = outlets.filter((o) => o.compared);
  const all = withData.flatMap((o) => o.rows);
  const avg = all.length ? all.reduce((a, r) => a + r.diff_pct, 0) / all.length : null;
  const pill = (p) => p == null ? "" : `<span class="status ${Math.abs(p) < 1 ? "replied" : "pending"}">${p > 0 ? "+" : ""}${p.toFixed(1)}%</span>`;
  // the comparison numbers only appear once some dishes have been read and matched
  const strip = all.length ? `<div class="grid kpis" style="margin-bottom:16px">
    <div class="card kpi"><div class="kpi-top"><span class="kpi-label">Dishes compared</span></div><div class="kpi-value">${inr.format(all.length)}</div></div>
    <div class="card kpi"><div class="kpi-top"><span class="kpi-label">Dining vs delivery, average</span></div><div class="kpi-value">${(avg > 0 ? "+" : "") + avg.toFixed(1)}%</div></div>
    <div class="card kpi"><div class="kpi-top"><span class="kpi-label">Priced differently</span></div><div class="kpi-value">${inr.format(all.filter((r) => Math.abs(r.diff_pct) >= 1).length)}</div></div></div>` : "";
  const row = (r) => `<tr><td>${esc(r.name)}${r.note ? ` <small class="muted">${esc(r.note)}</small>` : ""}</td><td>₹${inr.format(r.delivery)}</td><td>₹${inr.format(r.dining)}</td><td>${pill(r.diff_pct)}</td></tr>`;
  const tbl = (rows) => `<table class="tbl"><thead><tr><th>Dish</th><th>Delivery</th><th>Dining</th><th>Difference</th></tr></thead><tbody>${rows.map(row).join("")}</tbody></table>`;
  const card = (o, i) => {
    const status = !o.pages ? "menu not collected yet" : !o.dishes ? `${o.pages} menu page${o.pages === 1 ? "" : "s"}` : !o.compared ? `${o.pages} pages · ${o.dishes} dishes read, none matched to delivery` : `${o.pages} pages · ${o.compared} dishes compared`;
    const top = o.rows.slice(0, 10), rest = o.rows.slice(10);
    const gallery = (o.images || []).length ? `<details class="dn-fold" ${o.dishes ? "" : "open"}><summary><b>Menu pages</b> <small class="muted">${o.images.length} · as shown on District</small></summary>
      <div class="menu-thumbs">${o.images.map((u, k) => `<button type="button" class="menu-thumb" data-lb="${i}" data-k="${k}" title="Open page ${k + 1}"><img loading="lazy" src="${esc(u)}" alt="Menu page ${k + 1}"></button>`).join("")}</div></details>` : "";
    return `<details class="card dining-card" style="margin-bottom:12px" ${i === 0 ? "open" : ""}>
      <summary class="card-head" style="cursor:pointer"><h3>${outletAvatar(o.logo)}${esc(o.name)}</h3><small class="muted">${esc(status)}</small>${pill(o.avg_diff_pct)}${districtLogo.replace("margin-right:6px","margin-left:10px;margin-right:0")}</summary>
      <p class="muted" style="margin:0 0 10px;font-size:12px">${o.menu_updated ? `District: ${esc(o.menu_updated.toLowerCase())}` : "District shows no update time"}${o.checked_at ? ` · checked ${timeAgo(o.checked_at)}` : ""}${o.synced_at ? ` · menu fetched ${timeAgo(o.synced_at)}` : ""}</p>
      ${top.length ? tbl(top) : ""}
      ${rest.length ? `<details class="dn-fold"><summary><b>All ${o.rows.length} compared dishes</b></summary>${tbl(rest)}</details>` : ""}
      ${o.unmatched.length ? `<details class="dn-fold"><summary><b>Not on the delivery menu</b> <small class="muted">${o.unmatched.length} dishes</small></summary>
        <table class="tbl"><tbody>${o.unmatched.map((r) => `<tr><td>${esc(r.name)}${r.note ? ` <small class="muted">${esc(r.note)}</small>` : ""}</td><td>₹${inr.format(r.dining)}</td></tr>`).join("")}</tbody></table></details>` : ""}
      ${gallery}</details>`;
  };
  box.innerHTML = strip + outlets.map(card).join("");
  box.onclick = (e) => {
    const t = e.target.closest("[data-lb]"); if (!t) return;
    const o = outlets[Number(t.dataset.lb)];
    openMenuViewer(o.name, o.images || [], Number(t.dataset.k) || 0);
  };
}

// Full-screen viewer for a menu's page images: arrows, keyboard, swipe, a strip of thumbnails, Esc or a click outside to close.
function openMenuViewer(title, images, start = 0) {
  if (!images.length) return;
  let i = Math.min(Math.max(start, 0), images.length - 1);
  const prevFocus = document.activeElement, prevOverflow = document.body.style.overflow;
  const el = document.createElement("div");
  el.className = "mv"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", `${title} menu`);
  el.innerHTML = `<div class="mv-bar"><span class="mv-title">${esc(title)}</span><span class="mv-count"></span><button type="button" class="mv-x" aria-label="Close">✕</button></div>
    <button type="button" class="mv-nav mv-prev" aria-label="Previous page">‹</button>
    <div class="mv-stage"><img class="mv-img" alt=""></div>
    <button type="button" class="mv-nav mv-next" aria-label="Next page">›</button>
    <div class="mv-strip">${images.map((u, k) => `<button type="button" data-k="${k}" aria-label="Page ${k + 1}"><img src="${esc(u)}" alt="" loading="lazy"></button>`).join("")}</div>`;
  const img = el.querySelector(".mv-img"), count = el.querySelector(".mv-count"), strip = el.querySelector(".mv-strip");
  const show = (n) => {
    i = (n + images.length) % images.length;
    img.classList.add("mv-loading"); img.src = images[i];
    img.onload = () => img.classList.remove("mv-loading");
    count.textContent = `${i + 1} / ${images.length}`;
    strip.querySelectorAll("button").forEach((b, k) => b.classList.toggle("on", k === i));
    strip.querySelector("button.on")?.scrollIntoView({ block: "nearest", inline: "center" });
    [i - 1, i + 1].forEach((k) => { const u = images[(k + images.length) % images.length]; new Image().src = u; });  // the neighbours load ahead
  };
  const close = () => { document.removeEventListener("keydown", onKey); el.remove(); document.body.style.overflow = prevOverflow; prevFocus?.focus?.(); };
  const onKey = (e) => { if (e.key === "Escape") close(); else if (e.key === "ArrowRight") show(i + 1); else if (e.key === "ArrowLeft") show(i - 1); };
  el.querySelector(".mv-x").onclick = close;
  el.querySelector(".mv-prev").onclick = () => show(i - 1);
  el.querySelector(".mv-next").onclick = () => show(i + 1);
  strip.onclick = (e) => { const b = e.target.closest("[data-k]"); if (b) show(Number(b.dataset.k)); };
  el.querySelector(".mv-stage").onclick = (e) => { if (e.target === e.currentTarget) close(); };
  let x0 = null;
  el.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  el.addEventListener("touchend", (e) => { if (x0 == null) return; const dx = e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 50) show(i + (dx < 0 ? 1 : -1)); });
  document.addEventListener("keydown", onKey);
  document.body.style.overflow = "hidden";
  document.body.appendChild(el);
  show(i);
  el.querySelector(".mv-x").focus();
}

// EazyDiner's offers for one outlet; staff paste the restaurant's page link once
function eazyBlock(o, staff) {
  const e = o.eazydiner;
  if (!e && !staff) return "";
  const list = (kind) => (e.offers || []).filter((x) => x.kind === kind).map((x) => `<span class="comp-cuisine on">${esc(x.title)}${x.left == null ? "" : ` · ${esc(x.left)} left`}</span>`).join("") || '<span class="muted">No offers</span>';
  const state = !e ? "Not linked" : e.read_at ? `checked ${timeAgo(e.read_at)}` : e.error ? "Could not be read" : "Linked, waiting for the first reading";
  return `<div class="eazy" data-outlet="${o.outlet_id}"><div class="eazy-head"><b>EazyDiner</b> <small class="muted">${state}</small></div>
    ${e?.error && staff ? `<p class="login-error" style="margin:4px 0 0">Last try failed: ${esc(e.error)}</p>` : ""}
    ${e?.read_at ? `<div class="eazy-row"><small>With a booking</small><div class="comp-cuisine-row">${list("booking")}</div></div><div class="eazy-row"><small>Walk-in</small><div class="comp-cuisine-row">${list("walkin")}</div></div>` : ""}
    ${staff ? `<details class="eazy-link" ${e?.read_at ? "" : "open"}><summary>${e ? "Change link or read now" : "Add link"}</summary><form class="eazy-form"><input name="url" type="text" value="${esc(e?.url || "")}" placeholder="Paste the restaurant's eazydiner.com link"><button class="btn light">Save and read</button><span class="login-error" data-err></span></form></details>` : ""}</div>`;
}

function renderDiningView(box, d) {
  if (!d.outlets.length) { box.innerHTML = `<div class="card empty-state"><h3>No dining outlets in this selection</h3></div>`; return; }
  const only = state.diningApp, eazy = (o) => (only === "district" ? "" : eazyBlock(o, d.can_set_limits));
  if (only === "eazydiner") {
    const linked = d.outlets.filter((o) => o.eazydiner);
    box.innerHTML = linked.map((o) => `<div class="card" style="margin-bottom:16px"><h3>${outletAvatar(o.logo)}${esc(o.name)}</h3>${eazy(o)}</div>`).join("")
      || `<div class="card empty-state"><h3>No outlet here is linked to EazyDiner yet</h3></div>`;
  } else box.innerHTML = d.outlets.map((o, i) => {
    if (!o.days.length) return `<div class="card" style="margin-bottom:16px"><h3>${esc(o.name)}</h3><p class="muted">No dining readings yet. The collector hasn't run for this outlet.</p>${eazy(o)}</div>`;
    const day = o.days[0];
    return `<details class="card dining-card" data-i="${i}" style="margin-bottom:16px" ${i === 0 ? "open" : ""}>
      <summary class="card-head" style="cursor:pointer"><h3>${outletAvatar(o.logo)}${esc(o.name)}</h3><small class="muted">checked ${timeAgo(o.last_checked)} · ${esc(o.readings)} reading${o.readings === 1 ? "" : "s"}</small>${districtLogo.replace("margin-right:6px","margin-left:10px;margin-right:0")}${only !== "district" && o.eazydiner?.offers?.length ? `<small class="eazy-tag">EazyDiner: ${o.eazydiner.offers.length} offer${o.eazydiner.offers.length === 1 ? "" : "s"}</small>` : ""}</summary>
      ${d.can_set_limits ? `<form class="dining-limits" data-outlet="${o.outlet_id}" style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:8px">
        <span class="muted">Alert when slots left are fewer than</span>
        <label>Lunch <input type="number" name="lunch" min="1" value="${o.limits.lunch ?? ""}" placeholder="off" style="width:80px"></label>
        <label>Dinner <input type="number" name="dinner" min="1" value="${o.limits.dinner ?? ""}" placeholder="off" style="width:80px"></label>
        <button class="btn light">Save</button><span class="login-error" data-err></span></form>` : ""}
      ${eazy(o)}
      <div class="eazy-head"><b>District</b></div>
      <div class="segmented dining-days" style="margin:8px 0 12px;flex-wrap:wrap">${o.days.map((x, k) => `<button data-k="${k}" class="${k === 0 ? "active" : ""}">${new Date(x.date + "T00:00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" })}</button>`).join("")}</div>
      <div class="dining-day">${diningDay(day)}</div>${diningPast(o.past || [])}</details>`;
  }).join("");
  box.querySelectorAll(".dining-limits").forEach((form) => form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = form.querySelector("[data-err]");
    err.textContent = "";
    try { await apiJSON(`/brands/${state.brandId}/dining/limits`, "POST", { outlet_id: Number(form.dataset.outlet), lunch: form.elements.lunch.value, dinner: form.elements.dinner.value }); toast("Saved"); }
    catch (x) { err.textContent = userMessage(x); }
  }));
  box.querySelectorAll(".eazy-form").forEach((form) => form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = form.querySelector("[data-err]"), btn = form.querySelector("button"), fold = form.closest(".eazy");
    const o = d.outlets.find((x) => String(x.outlet_id) === fold.dataset.outlet);
    err.textContent = ""; btn.disabled = true;
    try { o.eazydiner = (await apiJSON(`/brands/${state.brandId}/dining/eazydiner`, "POST", { outlet_id: o.outlet_id, url: form.elements.url.value })).eazydiner; renderDiningView(box, d); toast(o.eazydiner?.error ? "Saved, but it could not be read" : "Saved"); }
    catch (x) { err.textContent = userMessage(x); btn.disabled = false; }
  }));
  box.querySelectorAll(".dining-card").forEach((card) => {
    const o = d.outlets[Number(card.dataset.i)];
    card.querySelector(".dining-days").onclick = (e) => {
      const b = e.target.closest("[data-k]"); if (!b) return;
      card.querySelectorAll(".dining-days button").forEach((x) => x.classList.toggle("active", x === b));
      card.querySelector(".dining-day").innerHTML = diningDay(o.days[Number(b.dataset.k)]);
    };
  });
}

// Past dining dates in the chosen period: how much of each offer's capacity was taken (estimated from slots left).
function diningPast(rows) {
  const head = `<summary><b>Past days</b> <small class="muted">${esc(periodLabel())} · ${rows.length} rows</small></summary>`;
  if (!rows.length) return `<details class="dn-fold" style="margin-top:14px">${head}<p class="muted" style="margin:8px 0 0">No readings for past dates in this period. We keep the last 30 days.</p></details>`;
  const tone = (p) => (p == null ? "" : p >= 70 ? "color:#16a34a" : p < 30 ? "color:#dc2626" : "");
  return `<details class="dn-fold" style="margin-top:14px">${head}<p class="muted" style="margin:8px 0;font-size:12px">Booked = most slots we saw minus the last reading. An estimate: cancellations and manual changes also move the count.</p>
    <table class="tbl dn-past"><thead><tr><th>Meal</th><th>Offer</th><th>Slots</th><th>Booked</th><th>Filled</th></tr></thead><tbody>${rows.map((r, k) => {
      const first = k === 0 || rows[k - 1].date !== r.date;
      const when = new Date(r.date + "T00:00:00"), ago = Math.round((new Date().setHours(0, 0, 0, 0) - when) / 864e5);
      const band = first ? `<tr class="dn-dayband"><td colspan="5"><b>${when.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short" })}</b>${ago === 1 ? " <span>Yesterday</span>" : ago === 0 ? " <span>Today</span>" : ""}</td></tr>` : "";
      return `${band}<tr>
      <td>${esc(r.meal)}</td><td><b>${esc(r.offer)}</b></td><td>${esc(r.capacity)}</td><td>${esc(r.booked)}</td>
      <td style="${tone(r.fill_pct)}"><b>${r.fill_pct == null ? "—" : esc(r.fill_pct) + "%"}</b></td></tr>`; }).join("")}</tbody></table></details>`;
}

function diningDay(day) {
  const offers = day.offers.length ? `<table class="tbl"><thead><tr><th>Meal</th><th>Offer</th><th>Window</th><th>Slots left</th><th>Booked since first reading</th><th>Cover charge</th></tr></thead><tbody>${day.offers.map((o) => `<tr>
      <td>${esc(o.meal)}</td><td><b>${esc(o.offer)}</b></td><td><small>${esc(o.window)}</small></td>
      <td>${o.slots_left == null ? '<span class="muted">no limit shown</span>' : `<b>${esc(o.slots_left)}</b>`}</td>
      <td>${o.booked_since_first == null ? "—" : esc(o.booked_since_first)}</td><td>${o.cover_charge == null ? "—" : "₹" + esc(o.cover_charge)}</td></tr>`).join("")}</tbody></table>`
    : `<p class="muted">No offers on this day.</p>`;
  const byMeal = {};
  day.slots.forEach((s) => (byMeal[s.meal || "Slots"] = byMeal[s.meal || "Slots"] || []).push(s));
  const chip = (s, gone) => `<span class="comp-cuisine ${gone ? "" : "on"}" style="${gone ? "text-decoration:line-through;opacity:.5" : ""}" title="${gone ? "bookable earlier today, gone now" : "open"}">${esc(s.time || s)}${s.discount_pct ? ` · ${esc(s.discount_pct)}%` : ""}</span>`;
  const slots = Object.entries(byMeal).map(([m, list]) => `<details class="dn-fold"><summary><b>${esc(m)}</b> <small class="muted">${list.length} slots open · ${esc(list[0].time)} to ${esc(list[list.length - 1].time)}</small></summary><div class="comp-cuisine-row" style="margin-top:8px">${list.map((s) => chip(s, false)).join("")}</div></details>`).join("");
  const gone = day.gone.length ? `<details class="dn-fold"><summary><b>Gone since earlier readings</b> <small class="muted">${day.gone.length} full or closed</small></summary><div class="comp-cuisine-row" style="margin-top:8px">${day.gone.map((t) => chip({ time: t }, true)).join("")}</div></details>` : "";
  return offers + slots + gone;
}

function sparkline(points, tone = "#d9480f") {
  const v = points.map((p) => p.value).filter((x) => x != null);
  if (v.length < 2) return "";
  const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1, w = 100, h = 28;
  const xy = v.map((y, i) => [(i / (v.length - 1)) * w, h - 3 - ((y - lo) / span) * (h - 6)]);
  const line = xy.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><path d="${line} L${w} ${h} L0 ${h} Z" fill="${tone}" opacity=".12"/><path d="${line}" pathLength="1" fill="none" stroke="${tone}" stroke-width="1.8" vector-effect="non-scaling-stroke"/></svg>`;
}

// The badge on a KPI card: the platform logo(s) that supply the number, else the module icon.
function kpiBadge(k, moduleIcon) {
  const known = (k.platforms || []).filter((p) => PLATFORM_ICONS.includes(p));
  if (!known.length) return `<span class="kpi-icon">${icon(moduleIcon || k.module)}</span>`;
  return `<span class="kpi-logos" title="${esc(known.join(" + "))}">${known.map((p) => `<img src="assets/${p}.png" alt="${esc(p)}">`).join("")}</span>`;
}

function kpiCards(kpis, moduleIcon, sparks = {}) {
  if (!kpis.length) return "";
  if (moduleIcon) {
    const order = state.config.kpis.map((k) => k.code);
    kpis = [...kpis].sort((a, b) => order.indexOf(a.code) - order.indexOf(b.code));
  }
  return `<div class="grid kpis">${kpis.map((k) => `
    <div class="card kpi" data-kpi="${esc(k.code)}">
      <div class="kpi-top"><span class="kpi-label">${esc(k.name)}</span>${kpiBadge(k, moduleIcon)}</div>
      <div class="kpi-value">${fmt(k.value, k.unit)}</div>
      ${sparks[k.code] ? sparkline(sparks[k.code]) : ""}
      <div class="kpi-foot">${changeChip(k)}<span>vs previous ${state.days === 1 ? "day" : state.days + " days"}</span></div>
    </div>`).join("")}</div>`;
}

// a menu price: the offer price first when a deal is running, with the list price struck through
const menuPrice = (i) => i.offer_price ? `<b title="${esc(i.offer_text || "Offer price")}">₹${i.offer_price}</b> <small class="muted"><s>₹${i.price}</s></small>` : `₹${i.price ?? "—"}`;

// ---------- overview ----------
// the overview answers one question: what needs fixing right now across ratings, reviews, offline outlets and stock-outs
// Overview motion: tiles rise in one after another, their numbers count up, sparklines draw, rating bars fill. Skipped for people who ask for less motion.
function animateOverview(page) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  page.querySelectorAll(".ov-t, .kpi").forEach((t, i) => t.style.setProperty("--i", i));
  page.querySelectorAll(".card:not(.kpi)").forEach((c, i) => { c.classList.add("ov-rise"); c.style.setProperty("--r", Math.min(i, 6)); });
  // table rows come in one after another (the first dozen only, so long tables don't drag)
  page.querySelectorAll("tbody tr").forEach((tr, i) => { if (i < 12) { tr.classList.add("ov-row"); tr.style.setProperty("--ri", i); } });
  // a value that moved since this page was last drawn gets a brief glow in the direction it moved
  const route = location.hash || "#/overview";
  state.lastVals ||= {};
  page.querySelectorAll(".ov-t, .kpi, .cp-stat").forEach((card) => {
    const label = card.querySelector(".ov-t-label, .kpi-label, span")?.textContent?.trim(), val = card.querySelector(".ov-t-value, .kpi-value, b");
    if (!label || !val) return;
    const key = `${route}|${label}`, txt = val.textContent.replace(/[^\d.\-]/g, ""), now = parseFloat(txt), before = state.lastVals[key];
    if (before != null && isFinite(now) && now !== before) card.classList.add(now > before ? "pulse-up" : "pulse-down");
    if (isFinite(now)) state.lastVals[key] = now;
  });
  page.querySelectorAll(".ov-t-value, .kpi-value, .cp-stat b").forEach((el) => {
    const node = [...el.childNodes].find((n) => n.nodeType === 3 && /\d/.test(n.textContent));
    const m = node && node.textContent.match(/^(\D*?)(\d[\d,]*(?:\.\d+)?)(.*)$/s);
    if (!m) return;
    const end = parseFloat(m[2].replace(/,/g, "")), dec = (m[2].split(".")[1] || "").length, [pre, , post] = [m[1], m[2], m[3]];
    if (!isFinite(end) || end === 0) return;
    const t0 = performance.now() + 120 + Number(el.closest(".ov-t, .kpi")?.style.getPropertyValue("--i") || 0) * 70;
    const step = (now) => {
      const p = Math.min(1, Math.max(0, (now - t0) / 800)), e = 1 - Math.pow(1 - p, 3);
      node.textContent = pre + (end * e).toLocaleString("en-IN", { minimumFractionDigits: dec, maximumFractionDigits: dec }) + post;
      if (p < 1) requestAnimationFrame(step);
    };
    node.textContent = pre + (0).toLocaleString("en-IN", { minimumFractionDigits: dec }) + post;
    requestAnimationFrame(step);
  });
}

// ---------- the daily snapshot: yesterday as a deck of cards, opened once, right after signing in ----------
const snapSeen = (brandId, day) => { try { return localStorage.getItem(`snap:${brandId}:${day}`) === "1"; } catch { return false; } };
const snapMark = (brandId, day) => { try { localStorage.setItem(`snap:${brandId}:${day}`, "1"); } catch { /* it just shows again next time */ } };

function snapSections(d) {
  const nice = (iso, o) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", o);
  const money = (v) => `₹${inr.format(Math.round(v))}`;
  const chip = (c) => (c == null ? "" : `<span class="snap-chip ${c >= 0 ? "up" : "down"}">${c >= 0 ? "▲" : "▼"} ${Math.abs(c)}% vs last week</span>`);
  const compact = (v) => (v >= 1e5 ? `${(v / 1e5).toFixed(1).replace(/\.0$/, "")}L` : v >= 1e3 ? `${(v / 1e3).toFixed(1).replace(/\.0$/, "")}k` : `${Math.round(v)}`);
  const s = d.sales, out = [];
  const ratio = s.usual ? (s.value - s.usual) / s.usual : null;
  const verdict = ratio == null ? "" : ratio > 0.1 ? "above usual" : ratio < -0.1 ? "below usual" : "in line with usual";
  const max = Math.max(...s.bars.map((b) => b.sales), 1);
  out.push(["Sales", `<small class="snap-kicker">SALES</small><div class="snap-big"><span class="snap-cur">₹</span>${inr.format(Math.round(s.value))}</div>${chip(s.change)}
    <p class="snap-text">Your ${d.weekday} was <b>${verdict || "a normal day"}</b>${s.change != null ? `, ${s.change >= 0 ? "up" : "down"} ${Math.abs(s.change)}% on last ${d.weekday}` : ""}. ${d.orders.value ? `${inr.format(d.orders.value)} order${d.orders.value === 1 ? "" : "s"} came in.` : ""}</p>
    <div class="snap-bars">${s.bars.map((b, i) => `<div class="snap-bar ${i === s.bars.length - 1 ? "now" : ""}"><u style="--h:${Math.max(3, Math.round((b.sales / max) * 100))}%;--j:${i}"></u><em>${compact(b.sales)}</em><span>${i === s.bars.length - 1 ? "Yesterday" : nice(b.date, { day: "numeric", month: "short" })}</span></div>`).join("")}</div>
    ${d.ignored && d.ignored.length ? `<p class="snap-note">An unusually high reading was left out of the comparison: ${d.ignored.slice(0, 2).map((x) => `${esc(x.outlet)} on ${nice(x.date, { day: "numeric", month: "short" })} (${money(x.value)}, usually ${money(x.usual)})`).join("; ")}${d.ignored.length > 2 ? ` and ${d.ignored.length - 2} more` : ""}.</p>` : ""}`]);
  if (d.platforms.length) {
    const tot = d.platforms.reduce((t, p) => t + p.sales, 0) || 1, top = d.platforms[0], name = (p) => (p === "zomato" ? "Zomato" : p === "swiggy" ? "Swiggy" : p);
    out.push(["Platforms", `<small class="snap-kicker">PLATFORMS</small><h3>${name(top.platform)} ${d.platforms.length > 1 ? `brought ${Math.round((top.sales / tot) * 100)}% of yesterday's sales` : "carried yesterday"}</h3>
      <div class="snap-rank">${d.platforms.map((p, i) => `<div class="snap-row" style="--j:${i}"><i style="--w:${Math.max(6, Math.round((p.sales / top.sales) * 100))}%"></i><span>${i + 1}. ${name(p.platform)}</span><b>${money(p.sales)}</b></div>${p.change != null ? `<small class="snap-sub">${p.change >= 0 ? "▲" : "▼"} ${Math.abs(p.change)}% vs last ${d.weekday}</small>` : ""}`).join("")}</div>`]);
  }
  const O = d.outlets;
  if (O && O.compared && (O.up.length || O.down.length)) {
    const line = (o, good) => `<div class="snap-oline"><span>${esc(o.name)}</span><b class="${good ? "up" : "down"}">${good ? "+" : "−"}${money(Math.abs(o.diff))}</b><small>${o.sales ? money(o.sales) : "no sales"} vs ${money(o.last_week)} last ${d.weekday}${o.change != null ? ` · ${o.change >= 0 ? "▲" : "▼"} ${Math.abs(o.change)}%` : ""}</small></div>`;
    out.push(["Outlets", `<small class="snap-kicker">OUTLETS</small><h3>${O.down.length ? "Where yesterday slipped" : "Every outlet held up"}</h3>
      <p class="snap-text">${inr.format(O.reporting)} of ${inr.format(O.count)} outlet${O.count === 1 ? "" : "s"} reported sales, compared with last ${d.weekday}.</p>
      ${O.down.length ? `<div class="snap-olist"><h4>Biggest drops</h4>${O.down.map((o) => line(o, false)).join("")}</div>` : ""}
      ${O.up.length ? `<div class="snap-olist"><h4>Biggest gains</h4>${O.up.map((o) => line(o, true)).join("")}</div>` : ""}`]);
  }
  const r = d.reviews;  // null: Reviews is not one of this client's pages
  if (r) out.push(["Reviews", `<small class="snap-kicker">CUSTOMER REVIEWS</small><h3>${r.negative ? "Some customers weren't happy" : r.positive ? "Customers loved you yesterday" : "A quiet day for reviews"}</h3>
    <div class="snap-two"><div class="good"><b>${inr.format(r.positive)}</b><span>Positive reviews</span></div><div class="bad"><b>${inr.format(r.negative)}</b><span>Negative reviews</span></div></div>
    <p class="snap-text">${r.pending ? `<b>${inr.format(r.pending)}</b> review${r.pending === 1 ? " is" : "s are"} still waiting for a reply.` : "Every review has been answered."}</p>`]);
  const L = d.leakage;
  if (L.total > 0) {
    const R = 100, len = Math.PI * R, parts = [["Discounts", L.discounts, "#4f74d6"], ["Cancelled orders", L.cancelled, "#cf4f4f"], ["Ad spend", L.ads, "#8e98ab"]].filter((p) => p[1] != null);
    let off = 0;
    const arcs = parts.filter((p) => p[1] > 0).map(([, v, c]) => { const l = (v / L.total) * len; const el = `<path d="M20 120 A100 100 0 0 1 220 120" pathLength="${len}" stroke="${c}" stroke-dasharray="${l} ${len}" stroke-dashoffset="${-off}"/>`; off += l; return el; }).join("");
    out.push(["Leakage", `<small class="snap-kicker">REVENUE LEAKAGE</small><h3>Silent revenue killers</h3>
      <div class="snap-gauge"><svg viewBox="0 0 240 130" aria-hidden="true"><path class="bg" d="M20 120 A100 100 0 0 1 220 120"/>${arcs}</svg><div><b>${money(L.total)}</b><span>${s.value ? `${Math.round((L.total / (s.value + L.total)) * 100)}% of what was ordered` : "lost yesterday"}</span></div></div>
      ${parts.map(([n, v, c]) => `<div class="snap-leak"><span><i style="background:${c}"></i>${n}</span><b>${money(v)}</b><em><u style="--w:${L.total ? Math.round((v / L.total) * 100) : 0}%;background:${c}"></u></em></div>`).join("")}`]);
  }
  return out;
}

function openSnapshot(d) {
  document.getElementById("snapBg")?.remove();
  const secs = snapSections(d);
  const stale = d.date < new Date(Date.now() - 864e5).toISOString().slice(0, 10);
  const dateTxt = new Date(`${d.date}T00:00:00`).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) + (stale ? " · latest day with sales data" : "");
  const AC = { Sales: "#9a3412", Platforms: "#2c8a6b", Reviews: "#d29a2a", Outlets: "#7a55c7", Leakage: "#cf4f4f" };
  const bg = document.createElement("div");
  bg.id = "snapBg"; bg.className = "snap-bg";
  bg.innerHTML = `<div class="snap-panel" role="dialog" aria-modal="true" aria-label="Yesterday at a glance">
    <header class="snap-head"><div><small>${dateTxt}</small><h2>Yesterday at a glance</h2><small class="snap-scope">${esc(d.client)} · ${d.brands.length === 1 ? esc(d.brands[0]) : `${d.brands.length} brands`} · ${inr.format(d.outlet_count)} outlet${d.outlet_count === 1 ? "" : "s"}</small></div><button type="button" class="snap-x" data-snap="close" aria-label="Close">✕</button></header>
    <div class="snap-deck">${secs.map(([n, h]) => `<article class="snap-card" style="--ac:${AC[n] || "#9a3412"}"><section class="snap-sec">${h}</section></article>`).join("")}</div>
    <footer class="snap-foot"><div class="snap-dots">${secs.map(() => "<i></i>").join("")}</div><div class="snap-btns"><button type="button" class="snap-back" data-snap="prev">Back</button><button type="button" class="snap-next" data-snap="next">Next</button></div></footer></div>`;
  document.body.appendChild(bg);
  const cards = [...bg.querySelectorAll(".snap-card")], dots = [...bg.querySelectorAll(".snap-dots i")], back = bg.querySelector(".snap-back"), next = bg.querySelector(".snap-next");
  let i = 0;
  const close = () => { document.removeEventListener("keydown", onKey); bg.classList.add("out"); setTimeout(() => bg.remove(), 220); };
  const go = (n) => {
    i = Math.max(0, Math.min(cards.length - 1, n));
    cards.forEach((c, k) => { c.classList.toggle("on", k === i); c.classList.toggle("before", k < i); c.querySelectorAll(".snap-bar u,.snap-row i").forEach((e) => { e.style.animation = "none"; void e.offsetWidth; e.style.animation = ""; }); });
    dots.forEach((d, k) => d.classList.toggle("on", k === i));
    back.hidden = i === 0; next.textContent = i === cards.length - 1 ? "Done" : "Next";
  };
  const step = (d) => (d > 0 && i === cards.length - 1 ? close() : go(i + d));
  const onKey = (e) => { if (e.key === "Escape") close(); else if (e.key === "ArrowRight") step(1); else if (e.key === "ArrowLeft") step(-1); };
  document.addEventListener("keydown", onKey);
  bg.addEventListener("click", (e) => {
    if (e.target === bg) return close();
    const b = e.target.closest("[data-snap]"); if (!b) return;
    if (b.dataset.snap === "close") close(); else if (b.dataset.snap === "next") step(1); else if (b.dataset.snap === "prev") step(-1);
  });
  go(0);
}

async function showSnapshot(auto) {
  let d;
  try { d = await api(`/brands/${state.brandId}/snapshot`)  /* always the whole brand: the outlet and platform filters on the page do not change it */; } catch { if (!auto) toast("The snapshot couldn't be loaded right now"); return; }
  if (!d || d.empty) { if (!auto) toast("There is no sales data for yesterday yet"); return; }
  openSnapshot(d);
}

async function renderOverview(page) {
  // a tile's page is open, or shut (not in the plan, or switched off for this client): shut ones are left out, and their figures are not fetched
  const modOf = (code) => state.config.modules.find((m) => m.code === code);
  const has = (code) => !!modOf(code) && !modOf(code).locked;
  const opt = (p) => p.catch(() => null);
  const NO_REVIEWS = { total: 0, pending: 0, negative: 0, replied: 0, avg_rating: null, by_outlet: [], by_topic: null };
  const HEAD_KPIS = ["gross_revenue", "delivered_orders"].filter((c) => kpiMeta(c));  // the two tiles with a trend line
  const [kpiRes, summary, uptime, offLoss, stock, pay, payIssues, dropsRes, fresh, ...headTrends] = await Promise.all([
    api(`/brands/${state.brandId}/kpis`, filterParams()),
    has("reviews") ? api(`/brands/${state.brandId}/reviews/summary`, filterParams()) : NO_REVIEWS,
    has("store_uptime") ? opt(api(`/brands/${state.brandId}/uptime/summary`, filterParams())) : null,
    has("store_uptime") ? opt(api(`/brands/${state.brandId}/uptime/loss`, filterParams())) : null,
    has("stock_outs") ? opt(api(`/brands/${state.brandId}/stock-outs/summary`, filterParams())) : null,
    has("reconciliation") ? opt(api(`/brands/${state.brandId}/payouts/summary`, filterParams())) : null,
    has("reconciliation") ? opt(api(`/brands/${state.brandId}/payouts/cycles`, filterParams({ status: "issues", limit: 500 }))) : null,
    opt(api(`/brands/${state.brandId}/kpi-drops`, filterParams())),
    opt(api(`/brands/${state.brandId}/freshness`)),
    ...HEAD_KPIS.map((c) => opt(api(`/brands/${state.brandId}/kpis/${c}/trend`, filterParams()))),
  ]);
  if (!kpiRes.kpis.length && !summary.total && !uptime && !stock && !pay?.cycles) return renderNoData(page);
  const payByOutlet = new Map();
  (payIssues?.results || []).forEach((c) => payByOutlet.set(c.outlet_id, (payByOutlet.get(c.outlet_id) || 0) + 1));
  const platformRating = kpiRes.kpis.find((k) => k.code === "listing_rating" && k.value != null);
  const ratingCount = kpiRes.kpis.find((k) => k.code === "rating_count" && k.value);
  const weekRating = kpiRes.kpis.find((k) => k.code === "weekly_rating" && k.value != null);
  const rating = kpiRes.kpis.find((k) => k.code === "avg_rating");
  const offline = (uptime?.outlets || []).filter((o) => o.offline_since);

  // ---- the eight tiles: the numbers that matter, each linking to its page ----
  const PAY_SHORT = { payout_mismatch: "don't match orders", order_count_mismatch: "order count off", unsettled_orders: "orders unsettled",
    order_payout_math: "order payout off", order_fee_math: "order fee off", fee_rate_changed: "fee % changed", paid_without_utr: "no UTR", unknown_statement_section: "new statement section", overdue: "overdue", deductions_carried: "deductions carried over" };
  const PAY_MONEY = new Set(["payout_mismatch", "overdue", "fee_rate_changed", "order_payout_math", "order_fee_math"]);
  const kpi = (code) => kpiRes.kpis.find((k) => k.code === code && k.value != null);
  const sparkOf = (code) => ((headTrends[HEAD_KPIS.indexOf(code)] || []).length > 1 ? sparkline(headTrends[HEAD_KPIS.indexOf(code)]) : "");
  const T = (tone, href, label, value, sub, chip = "", foot = "") => `<a class="ov-t ${tone}" href="${href}">
      <span class="ov-t-label">${label}</span><div class="ov-t-value">${value}${chip}</div><span class="ov-t-sub">${sub}</span>${foot ? `<div class="ov-t-foot">${foot}</div>` : ""}</a>`;
  const vs = `vs previous ${state.days === 1 ? "day" : state.days + " days"}`;
  const tiles = [];
  const shownRating = platformRating || rating;
  if (shownRating || summary.avg_rating != null) {
    tiles.push(T((shownRating?.change_pct ?? 0) <= -2 ? "amber" : "ok", "#/reviews", "Rating",
      `${shownRating?.value != null ? fmt(shownRating.value, "rating") : fmt(summary.avg_rating, "rating")}<small>★</small>`,
      [ratingCount ? `${compactCount(ratingCount.value)} ratings` : "", weekRating ? `this week ${fmt(weekRating.value, "rating")}★` : ""].filter(Boolean).join(" · ") || `${inr.format(summary.total)} reviews`,
      shownRating ? changeChip(shownRating) : ""));
  }
  const revK = kpi("gross_revenue"), ordK = kpi("delivered_orders");
  // Sales from the platforms' business reports, before fees: Zomato's own "Sales" (gross_revenue) plus Swiggy's "Net Sales" (net_revenue), as the Export report adds them
  const salesParts = ["gross_revenue", "net_revenue"].map(kpi).filter(Boolean);
  if (salesParts.length) {
    const total = salesParts.reduce((t, k) => t + Number(k.value), 0);
    const before = salesParts.every((k) => k.previous_value != null) ? salesParts.reduce((t, k) => t + Number(k.previous_value), 0) : null;
    const change = before ? ((total - before) / before) * 100 : null;
    tiles.push(T((change ?? 0) <= -10 ? "amber" : "ok", "#/marketplace_sales", "Sales", fmt(total, "currency"), `${vs} · before fees`, changeChip({ change_pct: change, higher_is_better: true })));
  }
  if (ordK) tiles.push(T((ordK.change_pct ?? 0) <= -10 ? "amber" : "ok", "#/marketplace_sales", "Orders", fmt(ordK.value, ordK.unit), vs, changeChip(ordK), sparkOf("delivered_orders")));
  if (stock) {
    const loss = stock.period_loss;
    tiles.push(T(loss?.high ? "red" : stock.active ? "amber" : "ok", "#/stock_outs", "Sales lost to stock-outs",
      loss?.high ? `${rupeesShort(loss.low)}<small> – ${rupeesShort(loss.high)}</small>` : "—", loss?.high ? `estimated, best sellers, ${periodLabel()}` : "not enough order history to estimate"));
    const recentOut = stock.active - (stock.long_off || 0);  // items off for days are probably off the menu: counted apart, like on the Stock-outs page
    tiles.push(T(recentOut ? "amber" : "ok", "#/stock_outs", "Items out of stock", inr.format(recentOut), stock.active ? `across ${plural(stock.outlets_affected, "outlet")}${stock.long_off ? ` · +${inr.format(stock.long_off)} off ${stock.long_off_days}+ days` : ""}` : "Full menu live"));
  }
  if (uptime) tiles.push(T(offline.length ? "red" : "ok", "#/store_uptime", "Outlets offline", inr.format(offline.length),
    offline.length ? "Not taking orders right now" : `All online${uptime.uptime_pct != null ? ` · ${fmt(uptime.uptime_pct, "percent")} uptime` : ""}`, "",
    offLoss && offLoss.high > 0 ? `<span class="ov-loss lp-open" role="button" tabindex="0">Check estimated revenue loss ›</span>` : ""));
  if (has("reviews")) tiles.push(T(summary.pending ? (summary.negative ? "red" : "amber") : "ok", "#/reviews", "Reviews to reply", inr.format(summary.pending),
    summary.pending ? `${inr.format(summary.negative)} negative in this period` : "All replied"));
  if (pay?.cycles) tiles.push(T(pay.with_issues ? "red" : "ok", "#/reconciliation", "Payouts to check", inr.format(pay.with_issues),
    pay.with_issues ? (pay.discrepancy_total ? `${rupees(pay.discrepancy_total)} unexplained` : "mismatches to review") : `All ${inr.format(pay.reconciled)} checked payouts match`));

  // ---- alerts: everything that got worse or needs action, worst first, in one list ----
  const nameOf = new Map(platformLocations().map((l) => [l.id, l.name]));
  const modName = new Map(state.config.modules.map((m) => [m.code, m.name]));
  const alerts = [];
  // data that used to arrive and has gone quiet: said plainly, so nobody trusts old numbers
  const ageWords = (h) => (h < 48 ? `${Math.round(h)} hours` : `${Math.round(h / 24)} days`);
  (fresh?.sources || []).filter((f) => f.status === "late")
    .forEach((f) => alerts.push({ sev: f.age_hours > f.limit_hours * 3 ? "critical" : "warning", cat: "Data", title: `${f.label} (${f.platform}) not updated for ${ageWords(f.age_hours)}`, sub: "numbers on this page may be out of date", href: "#/overview", rank: 0.5 }));
  offline.forEach((o) => alerts.push({ sev: "critical", cat: "Offline hours", title: `${o.name} is offline`, sub: `since ${timeAgo(o.offline_since).replace(" ago", "")}`, href: "#/store_uptime", rank: 0 }));
  const foodSafety = (summary.by_topic?.topics || []).find((t) => t.slug === "food_safety");
  if (foodSafety?.negative) alerts.push({ sev: "critical", cat: "Reviews", title: `${plural(foodSafety.negative, "negative review")} about food safety`, sub: "stomach issues, hair, insects, spoiled food", href: "#/reviews", set: { topic: "food_safety", rating: "", status: "" }, rank: 1 });
  if (summary.pending) alerts.push({ sev: summary.negative ? "critical" : "warning", cat: "Reviews", title: `${plural(summary.pending, "review")} waiting for a reply`, sub: `${inr.format(summary.negative)} negative in this period`, href: "#/reviews", set: { status: "pending", rating: "", topic: "" }, rank: 2 });
  (pay?.issues || []).slice(0, 3).forEach((i) => alerts.push({ sev: PAY_MONEY.has(i.code) ? "critical" : "warning", cat: "Payouts", title: `${plural(i.count, "payout")}: ${PAY_SHORT[i.code] || i.label}`, sub: pay.discrepancy_total && i.code === "payout_mismatch" ? `${rupees(pay.discrepancy_total)} unexplained` : "open reconciliation", href: "#/reconciliation", rank: 3 }));
  [...(stock?.by_outlet || [])].filter((o) => o.active >= 10).sort((a, b) => b.active - a.active).slice(0, 3)
    .forEach((o) => alerts.push({ sev: "warning", cat: "Out of stock", title: `${plural(o.active, "item")} out of stock`, sub: nameOf.get(o.outlet_id) || `Outlet ${o.outlet_id}`, href: "#/stock_outs", rank: 4 }));
  (dropsRes?.drops || []).slice(0, 60).forEach((d) => {
    const pct = d.change_pct == null ? "" : `${Math.abs(d.change_pct).toFixed(0)}%`;
    const title = d.unit === "percent" || d.unit === "rating" ? `${d.name} fell from ${fmt(d.previous, d.unit)} to ${fmt(d.value, d.unit)}`
      : `${d.name} ${d.higher_is_better === false ? "rose" : "fell"} ${pct} (${fmt(d.previous, d.unit)} → ${fmt(d.value, d.unit)})`;
    alerts.push({ sev: d.severity, cat: modName.get(d.module) || d.module, title, sub: `${d.outlet}${d.city ? ` · ${d.city}` : ""} · vs previous ${state.days === 1 ? "day" : state.days + " days"}`, href: `#/${d.module}`, rank: 5 });
  });
  alerts.sort((a, b) => (a.sev === "critical" ? 0 : 1) - (b.sev === "critical" ? 0 : 1) || a.rank - b.rank);
  const alertCats = [...new Set(alerts.map((a) => a.cat))];
  const critical = alerts.filter((a) => a.sev === "critical").length;

  // ---- 3. one row per outlet, worst first ----
  // the rating column is the average stars of the reviews received in the selected dates (all apps), not a listing rating:
  // with fewer than OV_MIN_REVIEWS reviews it is shown in grey, so one bad review does not make an outlet look like it is failing
  const OV_MIN_REVIEWS = 3;
  const RATING_TIP = "Average stars of the reviews received in the selected dates, all apps together. Not your Zomato or Swiggy listing rating.";
  const rev = new Map((summary.by_outlet || []).map((o) => [o.outlet_id, o]));
  const up = new Map((uptime?.outlets || []).map((o) => [o.id, o]));
  const so = new Map((stock?.by_outlet || []).map((o) => [o.outlet_id, o]));
  const rows = platformLocations().filter((l) => !selIds().length || selIds().includes(String(l.id))).map((l) => ({
    ...l, rating: rev.get(l.id)?.avg_rating ?? null, nrev: rev.get(l.id)?.count || 0, pending: rev.get(l.id)?.pending || 0,
    offline: !!up.get(l.id)?.offline_since, uptime: up.get(l.id)?.uptime_pct ?? null, out: so.get(l.id)?.active || 0, pay: payByOutlet.get(l.id) || 0,
  })).sort((a, b) => b.offline - a.offline || b.pay - a.pay || b.out - a.out || b.pending - a.pending || (a.nrev >= OV_MIN_REVIEWS ? a.rating ?? 9 : 9) - (b.nrev >= OV_MIN_REVIEWS ? b.rating ?? 9 : 9));
  const bad = (cond, html) => `<td class="num ${cond ? "ov-bad" : ""}">${html}</td>`;

  // how much of the period's reviews have been answered: the one number on this page an owner can push to 100
  const healthyPct = summary.total ? Math.round((summary.replied / summary.total) * 100) : null;
  const healthRing = healthyPct == null ? "" : `<span class="ov-ring" title="${inr.format(summary.replied)} of ${inr.format(summary.total)} reviews in this period have a reply"><svg viewBox="0 0 36 36" width="30" height="30"><circle cx="18" cy="18" r="15" class="ov-ring-bg"/><circle cx="18" cy="18" r="15" class="ov-ring-fg ${healthyPct < 40 ? "low" : healthyPct < 75 ? "mid" : ""}" pathLength="100" stroke-dasharray="${healthyPct} 100"/></svg><b>${healthyPct}%</b><small class="muted">reviews replied</small></span>`;
  const ALERTS_SHOWN = 6, ROWS_SHOWN = 10;
  page.innerHTML = `
    <div class="ov-tgrid">${tiles.join("")}</div>
    <div class="card ov-alerts">
      <div class="card-head"><h3>${alerts.length ? "Needs attention" : "All clear"}</h3>${healthRing}${critical ? `<span class="ov-crit">${critical} critical</span>` : '<span class="muted">nothing needs fixing right now</span>'}</div>
      <div id="ovAlertList"></div>
    </div>
    <div class="card" style="margin-top:14px">
      <div class="card-head"><h3>Outlets at a glance</h3><span class="muted">worst first · click to focus</span></div>
      <div class="cp-scroll"><table class="ov-table"><thead><tr><th>Outlet</th>${has("reviews") ? `<th class="num" title="${RATING_TIP}">Reviews this period</th><th class="num">To reply</th>` : ""}
        ${uptime ? '<th class="num">Status</th>' : ""}${stock ? '<th class="num">Items out</th>' : ""}${pay?.cycles ? '<th class="num">Payouts to check</th>' : ""}</tr></thead><tbody id="ovRows"></tbody></table></div>
      <div id="ovRowsMore"></div>
    </div>`;

  page.querySelectorAll(".lp-open").forEach((b) => b.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); openLossPanel(offLoss); }));
  let allAlerts = false, allRows = false;
  const drawAlerts = () => {
    const list = allAlerts ? alerts : alerts.slice(0, ALERTS_SHOWN);
    $("#ovAlertList").innerHTML = list.map((a) => `<a class="ov-alert ${a.sev}" href="${a.href}" data-ai="${alerts.indexOf(a)}">
        <i class="ov-dot"></i><span class="ov-alert-text"><strong>${esc(a.title)}</strong><small>${esc(a.sub)}</small></span><span class="ov-alert-cat">${esc(a.cat)}</span></a>`).join("")
      + (alerts.length > ALERTS_SHOWN ? `<button type="button" class="ov-more" id="ovAlertsMore">${allAlerts ? "Show fewer" : `Show all ${alerts.length}`}</button>` : "");
    $("#ovAlertsMore")?.addEventListener("click", () => { allAlerts = !allAlerts; drawAlerts(); });
  };
  const drawRows = () => {
    const list = allRows ? rows : rows.slice(0, ROWS_SHOWN);
    $("#ovRows").innerHTML = list.map((r) => `<tr class="cp-click" data-outlet="${r.id}">
          <td><strong>${esc(r.name)}</strong><small class="muted">${esc(r.city || "")}</small></td>
          ${has("reviews") ? (() => {
            if (r.rating == null) return `<td class="num" title="${RATING_TIP}"><span class="muted">No reviews</span></td>`;
            const few = r.nrev < OV_MIN_REVIEWS;  // too few to judge: grey, never red
            const tone = few ? "few" : r.rating < 3.5 ? "low" : r.rating < 4 ? "mid" : "";
            return `<td class="num ${!few && r.rating < 3.5 ? "ov-bad" : ""}" title="${RATING_TIP}"><span class="ov-rbar"><i style="width:${Math.max(4, (r.rating / 5) * 100)}%" class="${tone}"></i></span>${fmt(r.rating, "rating")} ★<small class="muted ov-rcount">from ${plural(r.nrev, "review")}</small></td>`;
          })() + bad(r.pending > 0, r.pending || '<span class="muted">0</span>') : ""}
          ${uptime ? `<td class="num">${r.offline ? '<span class="ov-pill red">Offline</span>' : r.uptime != null ? `<span class="ov-pill ${r.uptime < 95 ? "amber" : "ok"}">${fmt(r.uptime, "percent")}</span>` : '<span class="muted">—</span>'}</td>` : ""}
          ${stock ? bad(r.out > 0, r.out || '<span class="muted">0</span>') : ""}
          ${pay?.cycles ? bad(r.pay > 0, r.pay || '<span class="muted">0</span>') : ""}</tr>`).join("");
    $("#ovRowsMore").innerHTML = rows.length > ROWS_SHOWN ? `<button type="button" class="ov-more" id="ovRowsBtn">${allRows ? "Show fewer" : `Show all ${rows.length} outlets`}</button>` : "";
    $("#ovRowsBtn")?.addEventListener("click", () => { allRows = !allRows; drawRows(); });
  };
  drawAlerts();
  drawRows();
  $("#ovAlertList").addEventListener("click", (e) => {
    const a = e.target.closest("[data-ai]");
    if (a && alerts[Number(a.dataset.ai)].set) Object.assign(reviewFilters, alerts[Number(a.dataset.ai)].set);
  });
  $("#ovRows").addEventListener("click", (e) => {
    const r = e.target.closest("[data-outlet]");
    if (r) { state.locationId = r.dataset.outlet; showSelectedOutlet(); render(); }
  });
}

// ---------- generic module page ----------
async function renderModule(page, module) {
  const modKpis = state.config.kpis.filter((k) => k.module === module);
  const selected = new URLSearchParams(location.hash.split("?")[1] || "").get("kpi")
    || MODULE_PRIMARY[module] || modKpis[0].code;
  const meta = kpiMeta(selected) || modKpis[0];
  const platforms = state.platform ? [] : state.config.connected_platforms;

  const sparkKpis = modKpis.filter((k) => k.code !== meta.code).slice(0, 7);  // each card gets a small trend line, which also fills the width a few cards leave
  const [kpiRes, trend, sparkRes, ...perPlatform] = await Promise.all([
    api(`/brands/${state.brandId}/kpis`, filterParams({ module })),
    api(`/brands/${state.brandId}/kpis/${meta.code}/trend`, filterParams()),
    Promise.all(sparkKpis.map((k) => api(`/brands/${state.brandId}/kpis/${k.code}/trend`, filterParams()).catch(() => []))),
    ...platforms.map((p) => api(`/brands/${state.brandId}/kpis/${meta.code}/trend`, filterParams({ platform: p.code }))),
  ]);
  const sparks = { [meta.code]: trend };
  sparkKpis.forEach((k, i) => { sparks[k.code] = sparkRes[i]; });
  if (!kpiRes.kpis.length) return renderNoData(page);
  const platformSeries = platforms
    .map((p, i) => ({ platform: p, points: perPlatform[i] }))
    .filter((s) => s.points.length);

  const funnel = module === "marketplace_funnel" ? funnelCard(kpiRes.kpis) : "";
  // one day selected: a lone dot on a chart says nothing, so show the day's number (and each platform's share of it) instead
  const single = trend.length <= 1;
  const kpi = kpiRes.kpis.find((k) => k.code === meta.code);
  const cur = trend[0]?.value ?? kpi?.value ?? null;
  const prev = kpi && kpi.change_pct != null && kpi.change_pct > -100 && kpi.value != null ? kpi.value / (1 + kpi.change_pct / 100) : null;
  const addable = !["percent", "rating", "ratio", "seconds", "minutes"].includes(meta.unit);  // only totals split into a share per platform
  const split = platformSeries.map((s) => ({ name: s.platform.name, code: s.platform.code, v: s.points.at(-1)?.value })).filter((x) => x.v != null && x.v > 0);
  const dayLabel = trend[0] ? new Date(trend[0].date).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" }) : "";
  const bar = (label, v, max, color) => `<div style="display:grid;grid-template-columns:104px 1fr 96px;align-items:center;gap:10px;margin:9px 0">
    <span class="muted">${esc(label)}</span><div style="background:#eef1f5;border-radius:6px;height:12px"><div style="width:${max ? Math.max(2, Math.abs(v) / max * 100) : 0}%;height:12px;border-radius:6px;background:${color}"></div></div>
    <b style="text-align:right">${fmt(v, meta.unit, false)}</b></div>`;
  const donut = addable && split.length > 1;
  // one day selected: a lone dot on a chart says nothing, so show the day against the previous one and split by platform
  const singleDay = () => `<div class="single-day" style="display:flex;flex-wrap:wrap;gap:12px 28px;align-items:center;padding:4px 0">
    ${donut ? `<div style="position:relative;width:170px;height:170px"><canvas id="cSplit"></canvas>
      <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;pointer-events:none"><b style="font-size:20px">${fmt(cur, meta.unit)}</b><span class="muted" style="font-size:12px">${dayLabel}</span></div></div>`
      : `<div><div class="muted">${dayLabel}</div><b style="font-size:30px">${fmt(cur, meta.unit, false)}</b></div>`}
    <div style="flex:1;min-width:260px">
      ${prev != null && cur != null ? bar("This day", cur, Math.max(cur, prev), "#d9480f") + bar("Previous day", prev, Math.max(cur, prev), "#cbd5e1") : ""}
      ${split.length > 1 ? `<div style="border-top:1px solid #eef1f5;margin:10px 0 2px"></div>` + split.map((x) => bar(x.name, x.v, Math.max(...split.map((y) => y.v)), PLATFORM_COLORS[x.code] || "#94a3b8")).join("") : ""}
    </div></div>`;
  page.innerHTML = `
    ${kpiCards(kpiRes.kpis, module, sparks)}
    ${module === "marketplace_sales" && state.platform !== "swiggy" ? `<p class="muted" style="margin:-6px 0 14px;font-size:12.5px">Net revenue: each app's own sales figure, already after the restaurant's discounts (Zomato Sales, Swiggy Net Sales). Gross sales adds each app's discount back; Zomato reports its discounts about two days late, so the latest days can show gross too low.</p>` : ""}
    ${module === "marketplace_discounts" ? `<p class="muted" style="margin:-6px 0 14px;font-size:12.5px">% of revenue is discount given ÷ all sales. % on discounted orders is Zomato's own figure, for orders that had a discount.</p>` : ""}
    ${funnel}
    <div class="card">
      <div class="card-head">
        <h3>${esc(meta.name)}${single ? "" : " trend"}</h3>
        <div class="tabs">${modKpis.map((k) => `<button class="tab ${k.code === meta.code ? "active" : ""}" data-kpi="${k.code}">${esc(k.name)}</button>`).join("")}</div>
      </div>
      ${single ? singleDay() : `<div class="chart-box"><canvas id="cTrend"></canvas></div>`}
    </div>
    <div class="card" id="obCard" style="margin-top:16px">
      <div class="card-head"><h3>Outlets side by side</h3><span class="muted">ranked by ${esc(meta.name)} · every figure on this page, one row per outlet</span>
        <button class="btn light" id="obToggle" type="button">Hide</button></div>
      <div id="obBody"></div>
    </div>`;

  const labels = trend.map((p) => shortDate(p.date));
  const datasets = platformSeries.length > 1
    ? platformSeries.map((s) => {
        const byDate = Object.fromEntries(s.points.map((p) => [p.date, p.value]));
        return { label: s.platform.name, data: trend.map((p) => byDate[p.date] ?? null), color: PLATFORM_COLORS[s.platform.code], fill: false };
      })
    : [{ label: meta.name, data: trend.map((p) => p.value) }];
  if (!single) lineChart($("#cTrend"), labels, datasets, meta.unit);
  else if (donut) chart($("#cSplit"), { type: "doughnut",
    data: { labels: split.map((x) => x.name), datasets: [{ data: split.map((x) => x.v), backgroundColor: split.map((x) => PLATFORM_COLORS[x.code] || "#94a3b8"), borderWidth: 2 }] },
    options: { maintainAspectRatio: false, cutout: "76%", plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => ` ${c.label}: ${fmt(c.parsed, meta.unit, false)}` } } } } });

  page.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => {
    location.hash = `#/${module}?kpi=${b.dataset.kpi}`;
  }));
  wireOutletTable(page, module, meta);
}

// ---------- outlets side by side: the page's totals broken down by outlet, every KPI of the module as a column ----------
const outletView = { key: "", data: null, sort: "", dir: "desc", q: "", open: true, tab: "" };
function wireOutletTable(page, module, meta) {
  const key = `${state.brandId}|${module}|${JSON.stringify(filterParams())}`;
  if (outletView.key !== key) Object.assign(outletView, { key, data: null, sort: "", dir: "desc", q: "", open: true, tab: "" });  // other brand, module, dates or outlets: start over
  if (outletView.tab !== meta.code) {  // a new tab on the page: rank by its KPI (best first)
    outletView.tab = meta.code; outletView.sort = meta.code; outletView.dir = meta.higher_is_better === false ? "asc" : "desc";
  }
  page.querySelectorAll(".kpi[data-kpi]").forEach((c) => { c.classList.add("kpi-click"); c.title = "Click to see this for every outlet"; });
  page.querySelectorAll(".kpi[data-kpi]").forEach((c) => c.addEventListener("click", () => openOutletTable(page, module, c.dataset.kpi, true)));
  $("#obToggle").addEventListener("click", () => (outletView.open ? closeOutletTable() : openOutletTable(page, module, "", false)));
  if (outletView.open) openOutletTable(page, module, "", false); else { $("#obBody").hidden = true; $("#obToggle").textContent = "Show"; }
}
function closeOutletTable() {
  outletView.open = false;
  $("#obBody").hidden = true;
  $("#obToggle").textContent = "Show";
}
async function openOutletTable(page, module, focus, scroll) {
  const body = $("#obBody");
  outletView.open = true;
  body.hidden = false;
  $("#obToggle").textContent = "Hide";
  if (focus) { outletView.sort = focus; outletView.dir = kpiMeta(focus)?.higher_is_better === false ? "asc" : "desc"; }
  if (!outletView.data) {
    body.innerHTML = `<p class="muted" style="padding:14px 4px">Loading every outlet…</p>`;
    const key = outletView.key;
    try {
      const d = await api(`/brands/${state.brandId}/outlet-table`, filterParams({ module }));
      if (outletView.key !== key) return;  // the page moved on while this loaded
      outletView.data = d;
    } catch (e) { body.innerHTML = `<p class="muted" style="padding:14px 4px">${esc(userMessage(e))}</p>`; return; }
  }
  drawOutletTable(page, module);
  if (scroll) $("#obCard").scrollIntoView({ behavior: "smooth", block: "start" });
}
function drawOutletTable(page, module) {
  const d = outletView.data, body = $("#obBody");
  if (!d || !d.outlets.length) { body.innerHTML = `<p class="muted" style="padding:14px 4px">No outlet figures for this period.</p>`; return; }
  const key = outletView.sort && d.kpis.some((k) => k.code === outletView.sort) ? outletView.sort : d.kpis[0].code;
  const sign = outletView.dir === "asc" ? 1 : -1;
  const q = outletView.q.trim().toLowerCase();
  const rows = d.outlets.filter((o) => !q || `${o.name} ${o.city || ""}`.toLowerCase().includes(q))
    .sort((a, b) => {
      const x = a.values[key]?.value, y = b.values[key]?.value;
      return x == null ? 1 : y == null ? -1 : sign * (x - y);
    });
  const top = Math.max(0, ...rows.map((o) => Math.abs(o.values[key]?.value ?? 0)));  // the longest bar in the sorted column
  const change = (v, k) => {
    if (!v || v.value == null || v.previous == null || v.previous === 0) return "";
    const pct = ((v.value - v.previous) / Math.abs(v.previous)) * 100;
    if (Math.abs(pct) < 0.05) return "";
    return `<small class="ob-ch ${(pct >= 0) === k.higher_is_better ? "up" : "down"}">${pct >= 0 ? "▲" : "▼"} ${Math.abs(pct).toFixed(1)}%</small>`;
  };
  body.innerHTML = `<div class="toolbar ob-bar"><input id="obQ" type="search" placeholder="Search outlet or city…" value="${esc(outletView.q)}">
      <span class="muted">${rows.length} of ${d.outlets.length} outlets · click a column to sort, a row to open that outlet</span>
      <button class="btn light" id="obCsv" type="button" style="margin-left:auto">Download CSV</button></div>
    <div class="table-wrap"><table class="cp-table ob-table"><thead><tr><th>#</th><th>Outlet</th><th>City</th>
      ${d.kpis.map((k) => `<th class="num ob-h ${k.code === key ? "on" : ""}" data-sort="${esc(k.code)}">${esc(k.name)}${k.code === key ? (sign === 1 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((o, i) => `<tr class="cp-click" data-outlet="${o.id}"><td><span class="rank ${i < 3 && !q ? "top" : ""}">${i + 1}</span></td><td><b>${esc(o.name)}</b></td><td class="muted">${esc(o.city || "")}</td>
      ${d.kpis.map((k) => {
        const v = o.values[k.code];
        if (!v || v.value == null) return `<td class="num ${k.code === key ? "ob-on" : ""}">—</td>`;
        const bar = k.code === key && top ? `<div class="bar" style="width:${Math.round((Math.abs(v.value) / top) * 70)}px"></div>` : "";
        return `<td class="num ${k.code === key ? "ob-on" : ""}">${bar ? `<div class="bar-cell">${bar}<span>${fmt(v.value, k.unit, false)}${change(v, k)}</span></div>` : `${fmt(v.value, k.unit, false)}${change(v, k)}`}</td>`;
      }).join("")}</tr>`).join("")}</tbody></table></div>`;
  body.querySelectorAll(".ob-h").forEach((h) => h.addEventListener("click", () => {
    outletView.dir = outletView.sort === h.dataset.sort && outletView.dir === "desc" ? "asc" : "desc";
    outletView.sort = h.dataset.sort;
    drawOutletTable(page, module);
  }));
  let timer;
  $("#obQ").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { outletView.q = e.target.value; drawOutletTable(page, module); const i = $("#obQ"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }, 200);
  });
  body.querySelectorAll("tbody tr").forEach((tr) => tr.addEventListener("click", () => {
    state.locationId = tr.dataset.outlet; showSelectedOutlet(); render();
  }));
  $("#obCsv").addEventListener("click", () => {
    const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [["Outlet", "City", ...d.kpis.map((k) => k.name)].map(cell).join(",")]
      .concat(rows.map((o) => [o.name, o.city || "", ...d.kpis.map((k) => o.values[k.code]?.value ?? "")].map(cell).join(",")));
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(new Blob(["\ufeff" + lines.join("\n")], { type: "text/csv" })), download: `outlets-${module}-${d.start}-to-${d.end}.csv` });
    a.click(); URL.revokeObjectURL(a.href);
  });
}

function funnelCard(kpis) {
  const by = Object.fromEntries(kpis.map((k) => [k.code, k.value]));
  const steps = [["Impressions", by.impressions], ["Menu views", by.menu_views], ["Add to cart", by.add_to_cart], ["Orders", by.funnel_orders]];
  if (!steps[0][1]) return "";
  return `<div class="card" style="margin-bottom:16px"><div class="card-head"><h3>Customer funnel</h3><span class="muted">step conversion</span></div>
    ${steps.map(([label, v], i) => `<div class="funnel-row">
      <span>${label}</span>
      <div><div class="funnel-bar" style="width:${Math.max(6, (v / steps[0][1]) * 100)}%">${fmt(v, "count")}</div></div>
      <span class="funnel-conv">${i ? `${((v / steps[i - 1][1]) * 100).toFixed(1)}%` : ""}</span>
    </div>`).join("")}</div>`;
}

// the outlets that need a look first: small cards (name, headline number, bar, badges); a click filters to that outlet, and the full table opens under them
function attentionCard({ hint, items, total, allKey, showAll, tableHtml }) {
  const card = (x) => `<button type="button" class="dn-ocard" data-outlet="${x.id}" title="${esc(x.full || "")}">
    <b class="dn-oname">${esc(x.name)}</b><small>${x.sub}</small>
    <i class="dn-obar"><u style="width:${Math.max(4, Math.round(x.pct))}%;background:${x.barColor}"></u></i>
    <span class="dn-oval ${x.tone || ""}">${x.value}</span>
    <span class="dn-pills">${(x.pills || []).map((t) => `<em class="${t.tone}">${t.text}</em>`).join("")}</span></button>`;
  return `<div class="card cp-card dn-attn"><div class="cp-head"><h3>Needs attention</h3><span class="muted">${hint}</span>
    ${total > items.length ? `<button type="button" class="dn-all" data-more="${allKey}">${showAll ? "Hide table" : `All ${total} outlets ›`}</button>` : ""}</div>
    <div class="dn-ocards">${items.map(card).join("")}</div>${showAll ? tableHtml : ""}</div>`;
}

// summary tiles (reviews, complaints, ...): an icon, the big number, a small note and, where it makes sense, a bar showing the share it stands for
const STAT_ICONS = [
  [/rating|avg/i, '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>'],
  [/negative|open|expir/i, '<path d="M12 4l9 16H3z"/><path d="M12 10v4M12 17v.01"/>'],
  [/pending|progress|window/i, '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'],
  [/resolved|replied/i, '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/>'],
  [/review|complaint/i, '<path d="M4 5h16v11H9l-5 4z"/>'],
  [/refund/i, '<path d="M7 5h10M7 9h10M7 5c5 0 5 7 0 7h-1l6 7"/>'],
];
let STAT_PCT = {};  // label -> 0..100, set by the page before it draws its tiles
function statTile(label, value, tone = "", sub = "", tip = "") {
  const ico = (STAT_ICONS.find(([re]) => re.test(label)) || [0, '<path d="M5 19V9M12 19V5M19 19v-7"/>'])[1];
  const pct = STAT_PCT[label];
  return `<div class="cp-stat ${tone}"${tip ? ` data-tip="${tip.replace(/"/g, "&quot;")}"` : ""}><span><i class="cs-ico"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ico}</svg></i>${label}</span>
    <b>${value}</b>${sub ? `<small>${sub}</small>` : ""}${pct != null && isFinite(pct) ? `<em class="cs-bar"><u style="--w:${Math.max(2, Math.min(100, pct)).toFixed(0)}%"></u></em>` : ""}</div>`;
}

// ---------- donut cards: a share of the whole, each slice a click-to-filter button (the legend holds the exact numbers) ----------
let dnQuiet = false;  // set while a pick re-draws the page, so the donuts do not replay their animation
const shade = (hex, amt) => {  // mix a #rrggbb colour toward white (amt > 0) or black (amt < 0)
  const n = parseInt(hex.slice(1), 16), t = amt < 0 ? 0 : 255, k = Math.abs(amt);
  const mix = (c) => Math.round(c + (t - c) * k);
  return `rgb(${mix(n >> 16)}, ${mix((n >> 8) & 255)}, ${mix(n & 255)})`;
};
// one calm palette for the breakdown rings: a Compass orange family for plain categories, and red / amber / green used only where they mean bad / middling / good
const DONUT_COLORS = ["#9a3412", "#d9480f", "#f08a5d", "#f6b493", "#fadbc8", "#8e98ab", "#5b6477", "#3b4252"];
const TONE = { bad: "#cf4f4f", mid: "#e0a63a", good: "#4a9d73" };
const DONUT_PLATFORM = { zomato: "#cf4f4f", swiggy: "#e08c3e" };
function donutCard(id, title, hint, slices, centerLabel, cls = "", foot = "") {
  slices = slices.filter((x) => x.count > 0);
  if (!slices.length) return { html: "", mount() {} };
  const total = slices.reduce((t, x) => t + x.count, 0), anyOn = slices.some((x) => x.on);
  const html = `<div class="dn-ring ${cls}"><div class="dn-rh"><b>${title}</b>${hint ? `<small>${hint}</small>` : ""}</div>
    <div class="dn-body"><div class="dn-chart"><canvas id="dn_${id}"></canvas><div class="dn-center"><b data-count="${total}">${inr.format(total)}</b><span>${centerLabel}</span></div></div>
    <div class="dn-legend">${slices.map((x) => `<button type="button" class="dn-item ${x.on ? "on" : ""}" data-dn="${id}:${x.key}" ${x.attr || ""} title="${esc([x.tip, x.sub].filter(Boolean).join(" · "))}">
      <i style="background:${x.color}"></i><span class="dn-name">${esc(x.label)}${x.sub ? `<em class="dn-sub">${esc(x.sub)}</em>` : ""}</span><b>${inr.format(x.count)}</b><span class="muted">${Math.round((x.count / total) * 100)}%</span></button>`).join("")}${foot}</div></div></div>`;
  const mount = () => {
    const el = document.getElementById(`dn_${id}`);
    if (!el) return;
    const ring = chart(el, { type: "doughnut",
      data: { labels: slices.map((x) => x.label), datasets: [{ data: slices.map((x) => x.count), borderWidth: 3, borderColor: "#fff", hoverOffset: 4,
        backgroundColor: (c) => {  // flat colours; the slices not picked fade out
          const x = slices[c.dataIndex];
          return !x ? "#ccc" : anyOn && !x.on ? shade(x.color, 0.6) : shade(x.color, 0.06);
        } }] },
      options: { maintainAspectRatio: false, devicePixelRatio: Math.max(2, window.devicePixelRatio || 1), cutout: "68%", layout: { padding: 8 }, animation: dnQuiet ? false : { animateRotate: true, animateScale: true, duration: 900, easing: "easeOutQuart" }, plugins: { legend: { display: false }, tooltip: { displayColors: false, padding: 6, bodyFont: { size: 12 }, callbacks: { title: () => "", label: (c) => `${c.label}: ${inr.format(c.parsed)}` } } },
        onClick: (e, els) => { if (els.length) document.querySelector(`[data-dn="${id}:${slices[els[0].index].key}"]`)?.click(); } } });
    document.querySelectorAll(`[data-dn^="${id}:"]`).forEach((b, i) => {  // hovering a legend row pops its slice out
      b.addEventListener("mouseenter", () => { ring.setActiveElements([{ datasetIndex: 0, index: i }]); ring.update(); });
      b.addEventListener("mouseleave", () => { ring.setActiveElements([]); ring.update(); });
    });
    const num = el.parentElement.querySelector("[data-count]");  // the centre number counts up as the ring draws
    if (num && !dnQuiet && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const end = Number(num.dataset.count), t0 = performance.now();
      const tick = (t) => { const k = Math.min(1, (t - t0) / 900); num.textContent = inr.format(Math.round(end * (1 - Math.pow(1 - k, 3)))); if (k < 1) requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    }
  };
  return { html, mount };
}

// ---------- reviews inbox ----------
const reviewFilters = { rating: "", status: "", q: "", contact: "", topic: "", platform: "", outlet: "", offset: 0 };
const reviewUi = { topicsAll: false, outletsAll: false, listOpen: false };  // the topic and outlet lists show the top few until asked for all
const REVIEW_TOP_TOPICS = 5, REVIEW_TOP_OUTLETS = 5;

let reviewRows = new Map();
const RATING_BAND = { 1: "neg", 2: "neg", 3: "mid", 4: "pos", 5: "pos" };
const REPLY_LABELS = { pending: "Pending", drafted: "Drafted", replied: "Replied", ignored: "Ignored" };

// Zomato and Swiggy ratings side by side per outlet: the latest in the dates picked (pick one day to see that day's ratings).
function ratingsXlsxUrl() {
  const url = new URL(`${API}/brands/${state.brandId}/ratings/xlsx`, location.origin);
  Object.entries({ ...range(), outlet_id: state.locationId }).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
  return url.pathname + url.search;
}

// saves the file a link gives, under the name the server chose; the button waits meanwhile, and a failure says why instead of doing nothing
async function downloadFile(btn, url) {
  const label = btn.textContent; btn.disabled = true; btn.textContent = "Preparing…";
  try {
    const res = await apiFetch(url);
    if (!res.ok) throw userError(res.status === 401 ? "You've been signed out. Please sign in again, then export." : friendlyStatus(res.status, await res.json().catch(() => null)));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = /filename="([^"]+)"/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "payouts";
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  } catch (e) { toast(userMessage(e)); }
  btn.disabled = false; btn.textContent = label;
}

// the file for exactly what the list shows now: the same filters the list sends, no paging
async function downloadXlsx(btn, path, params, name) {
  const label = btn.textContent; btn.disabled = true; btn.textContent = "Preparing…";
  try {
    const url = new URL(`${API}${path}`, location.origin);
    Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
    const res = await apiFetch(url);
    if (!res.ok) throw userError("The file couldn't be made right now. Please try again in a moment.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = `${name}_${new Date().toISOString().slice(0, 10)}.xlsx`;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  } catch (e) { toast(userMessage(e)); }
  btn.disabled = false; btn.textContent = label;
}

async function renderReviews(page) {
  const [s, kp] = await Promise.all([api(`/brands/${state.brandId}/reviews/summary`, filterParams()),
    api(`/brands/${state.brandId}/kpis`, filterParams()).catch(() => null)]);
  const listing = (kp?.kpis || []).find((k) => k.code === "listing_rating" && k.value != null);
  const ratingTotal = (kp?.kpis || []).find((k) => k.code === "rating_count" && k.value);
  const reviewTotal = (kp?.kpis || []).find((k) => k.code === "total_reviews" && k.value);
  const vsText = state.days === 1 ? "yesterday" : `${state.days} days ago`;
  const dRating = listing && listing.previous_value != null ? Number(listing.value) - Number(listing.previous_value) : null;
  const ratingTrend = dRating == null ? "" : Math.abs(dRating) < 0.005 ? ` · no change vs ${vsText}`
    : ` · <b style="color:var(${dRating > 0 ? "--green" : "--red"})">${dRating > 0 ? "▲" : "▼"} ${Math.abs(dRating).toFixed(2)}</b> vs ${vsText}`;
  const dReviews = reviewTotal && reviewTotal.previous_value != null ? Number(reviewTotal.value) - Number(reviewTotal.previous_value) : null;
  const reviewTrend = dReviews > 0 ? `+${compactCount(dReviews)} new reviews this period · ` : "";  // the platform's own rating, which counts every rated order
  const names = new Map(state.locations.map((l) => [l.id, l.name]));
  const short = (n) => n.split(" · ").slice(1).join(" · ") || n;
  const pct = (n, of = s.total) => (of ? `${Math.round((n / of) * 100)}%` : "—");
  const meter = (n, max) => `<span class="cp-meter"><i style="width:${(n / Math.max(1, max)) * 100}%"></i></span>`;
  const stat = statTile;
  const avg = (v) => (v == null ? "—" : `<span class="rv-avg ${v < 3.5 ? "cp-bad" : v < 4 ? "cp-warn" : ""}">${v.toFixed(2)} ★</span>`);
  const maxStar = Math.max(1, ...s.by_rating.map((r) => r.count));
  const maxPlat = Math.max(1, ...s.by_platform.map((r) => r.count));
  const maxNeg = Math.max(1, ...s.by_outlet.map((r) => r.negative));
  const allTopics = (s.by_topic?.topics || []).filter((t) => t.count).sort((a, b) => (b.slug === "food_safety" && b.negative) - (a.slug === "food_safety" && a.negative) || b.negative - a.negative || b.count - a.count);
  const topicList = reviewUi.topicsAll ? allTopics : allTopics.filter((t, i) => i < REVIEW_TOP_TOPICS || t.slug === reviewFilters.topic);
  const outletList = s.by_outlet;  // the full table, shown under the cards on request
  const attentionItems = s.by_outlet.slice(0, 4).map((r) => ({ id: r.outlet_id, name: short(names.get(r.outlet_id) || `Outlet ${r.outlet_id}`), full: names.get(r.outlet_id) || "",
    sub: `${inr.format(r.count)} review${r.count === 1 ? "" : "s"}`, value: r.avg_rating == null ? "—" : `${r.avg_rating.toFixed(2)} ★`, tone: r.avg_rating == null ? "" : r.avg_rating < 3.5 ? "bad" : r.avg_rating < 4 ? "warn" : "",
    pct: (r.negative / maxNeg) * 100, barColor: r.negative ? TONE.bad : "#cbd5e1",
    pills: [r.negative ? { text: `${inr.format(r.negative)} negative`, tone: "bad" } : null, r.pending ? { text: `${inr.format(r.pending)} pending`, tone: "warn" } : null].filter(Boolean) }));
  const ratingBands = [["neg", "1–2★", TONE.bad], ["mid", "3★", TONE.mid], ["pos", "4–5★", TONE.good]];
  const bandCount = (b) => s.by_rating.filter((r) => RATING_BAND[r.stars] === b).reduce((t, r) => t + r.count, 0);
  const ratingDonut = donutCard("rating", "By rating", "click a slice to filter", ratingBands.map(([b, label, color]) => ({ key: b, label, color, count: bandCount(b), on: reviewFilters.rating === b, attr: `data-band="${b}"`, tip: b === "neg" ? "Negative reviews" : b === "pos" ? "Positive reviews" : "Neutral reviews" })), "reviews");
  const platformDonut = donutCard("platform", "By platform", "where the reviews came from", s.by_platform.map((r, i) => ({ key: r.platform, label: r.platform === "zomato" ? "Zomato" : r.platform === "swiggy" ? "Swiggy" : r.platform, color: DONUT_PLATFORM[r.platform] || DONUT_COLORS[i % DONUT_COLORS.length], count: r.count, attr: `data-platform="${r.platform}"`, sub: r.avg_rating != null ? `avg ${r.avg_rating.toFixed(2)} ★` : "" })), "reviews");
  const topicDonut = donutCard("topic", "What customers talk about", `${reviewFilters.topic ? "click again to clear" : "click a slice to filter"}${s.by_topic?.no_text ? ` · ${inr.format(s.by_topic.no_text)} rated with no text` : ""}`,
    [...topicList.map((t, i) => ({ key: t.slug, label: t.slug === "other" ? "No specific topic" : t.label, color: t.slug === "food_safety" ? TONE.bad : DONUT_COLORS[i % DONUT_COLORS.length], count: t.count, on: reviewFilters.topic === t.slug,
        attr: `data-topic="${t.slug}"`, sub: t.negative ? `${inr.format(t.negative)} negative` : "", tip: `${t.count} review${t.count === 1 ? "" : "s"} mention this, ${t.negative} of them as a complaint` })),
     ...(!reviewUi.topicsAll && allTopics.length > topicList.length ? [{ key: "more", label: `${allTopics.length - topicList.length} more topics`, color: "#94a3b8", attr: 'data-more="topicsAll"',
        count: allTopics.filter((t) => !topicList.includes(t)).reduce((n, t) => n + t.count, 0) }] : [])], "mentions", "",
    reviewUi.topicsAll && allTopics.length > REVIEW_TOP_TOPICS ? '<button type="button" class="dn-item dn-more" data-more="topicsAll">Show fewer</button>' : "");
  const donuts = [ratingDonut, platformDonut, topicDonut];
  STAT_PCT = { "Platform rating": listing ? (Number(listing.value) / 5) * 100 : null, "Avg of reviews received": s.avg_rating != null ? (s.avg_rating / 5) * 100 : null,
    "Negative (1–2★)": s.total ? (s.negative / s.total) * 100 : null, "Pending reply": s.total ? (s.replied / s.total) * 100 : null };
  const showList = reviewUi.listOpen || reviewFilters.rating || reviewFilters.topic || reviewFilters.platform || reviewFilters.outlet || reviewFilters.status || reviewFilters.q || reviewFilters.contact;  // the list stays out of the way until a slice is clicked
  page.innerHTML = `
    <i id="lkMarker" hidden></i>
    <div class="card cp-stats">
      ${listing ? stat("Platform rating", `${Number(listing.value).toFixed(2)} ★`, "", `${ratingTotal ? compactCount(ratingTotal.value) + " ratings" : ""}${ratingTrend}`.replace(/^ · /, "")) : stat("Avg of reviews received", s.avg_rating != null ? `${s.avg_rating} ★` : "—", "", "only orders where the customer left a review")}${reviewTotal ? stat("Total reviews", compactCount(reviewTotal.value), "", `${reviewTrend}${inr.format(s.total)} in the feed · avg ${s.avg_rating != null ? s.avg_rating + " ★" : "—"}`) : stat("Reviews", inr.format(s.total))}
      ${stat("Negative (1–2★)", inr.format(s.negative), s.negative ? "bad" : "")}${stat("Pending reply", inr.format(s.pending), s.pending ? "warn" : "", `${inr.format(s.replied)} replied · ${pct(s.replied)}`)}
    </div>
    ${listing ? `<div class="btn-row" style="justify-content:flex-end;margin:-4px 0 12px"><a class="btn light" href="${esc(ratingsXlsxUrl())}"
      title="Every outlet's Zomato and Swiggy rating side by side, as of the end of the dates picked">Download ratings (Excel)</a></div>` : ""}
    ${s.total ? `<div class="dn-rings">${ratingDonut.html}${s.by_platform.length > 1 ? platformDonut.html : ""}${topicDonut.html}</div>
    ${attentionCard({ hint: "most negative first · click to filter", total: s.by_outlet.length, allKey: "outletsAll", showAll: reviewUi.outletsAll, items: attentionItems,
      tableHtml: `        <div class="cp-scroll"><table class="cp-table"><thead><tr><th>Outlet</th><th class="num">#</th><th class="num">Avg</th>
          <th class="num">1–2★</th><th></th><th class="num">Pending</th></tr></thead><tbody>
        ${outletList.map((r) => `<tr class="cp-click" data-outlet="${r.outlet_id}">
          <td class="cp-ellip" title="${esc(names.get(r.outlet_id) || "")}">${esc(short(names.get(r.outlet_id) || `Outlet ${r.outlet_id}`))}</td>
          <td class="num">${inr.format(r.count)}</td><td class="num">${avg(r.avg_rating)}</td>
          <td class="num ${r.negative ? "cp-bad" : "muted"}">${inr.format(r.negative)}</td><td class="cp-mcell">${meter(r.negative, maxNeg)}</td>
          <td class="num ${r.pending ? "cp-warn" : "muted"}">${inr.format(r.pending)}</td></tr>`).join("")}
        </tbody></table></div>` })}` : ""}
    ${showList ? `    <div class="card cp-card">
      <div class="toolbar cp-toolbar">
        <input id="rq" type="search" placeholder="Search review text…" value="${esc(reviewFilters.q)}">
        <select id="rRating"><option value="">All ratings</option><option value="neg">1–2 ★</option><option value="mid">3 ★</option><option value="pos">4–5 ★</option></select>
        <select id="rStatus"><option value="">Any status</option>${Object.entries(REPLY_LABELS).map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select>
        <label class="check nowrap" title="Customers who chose on Zomato to share their number with the restaurant"><input type="checkbox" id="rContact" ${reviewFilters.contact ? "checked" : ""}> Number shared</label>
        <span class="muted">${[reviewFilters.platform && (reviewFilters.platform === "zomato" ? "Zomato" : reviewFilters.platform === "swiggy" ? "Swiggy" : reviewFilters.platform), reviewFilters.outlet && short(names.get(Number(reviewFilters.outlet)) || `Outlet ${reviewFilters.outlet}`), reviewFilters.topic && (allTopics.find((x) => x.slug === reviewFilters.topic)?.label || reviewFilters.topic)].filter(Boolean).map(esc).join(" · ") || "click a row to read it and reply"}</span>
        <button class="btn light" id="dlReviews" style="margin-left:auto" title="Every review matching the filters above, not only the ones loaded">Download Excel</button>
        <button class="btn light" id="closeList">Hide list ✕</button>
      </div>
      <div class="table-wrap"><table class="cp-table cp-list"><thead><tr>
        <th>When</th><th>Outlet</th><th></th><th>Rating</th><th>Review</th><th>Customer</th><th>Reply</th></tr></thead>
        <tbody id="reviewList"></tbody></table></div>
      <div style="text-align:center;margin-top:8px"><button class="btn light" id="moreBtn">Load more</button></div>
    </div>`
      : `<div class="card cp-card dn-prompt"><span class="muted">Click a slice above to read those reviews.</span> <button class="btn light" id="showAll">Show all reviews</button></div>`}`;
  if (showList) { $("#rRating").value = reviewFilters.rating; $("#rStatus").value = reviewFilters.status; }
  donuts.forEach((d) => d.mount());
  let timer;
  $("#showAll")?.addEventListener("click", () => { reviewUi.listOpen = true; render(); });
  $("#closeList")?.addEventListener("click", () => { Object.assign(reviewFilters, { rating: "", status: "", q: "", contact: "", topic: "", platform: "", outlet: "" }); reviewSel.type = ""; reviewSel.key = ""; reviewUi.listOpen = false; render(); });
  $("#dlReviews")?.addEventListener("click", (e) => downloadXlsx(e.currentTarget, `/brands/${state.brandId}/reviews/xlsx`, {
    ...range(), outlet_id: reviewFilters.outlet || state.locationId, platform: reviewFilters.platform || state.platform, reply_status: reviewFilters.status,
    q: reviewFilters.q, rating: reviewFilters.rating, contact: reviewFilters.contact, topic: reviewFilters.topic }, "reviews"));
  $("#rq")?.addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => { reviewFilters.q = e.target.value; loadReviews(true); }, 300); });
  $("#rRating")?.addEventListener("change", (e) => { reviewFilters.rating = e.target.value; render(); });
  $("#rStatus")?.addEventListener("change", (e) => { reviewFilters.status = e.target.value; loadReviews(true); });
  $("#rContact")?.addEventListener("change", (e) => { reviewFilters.contact = e.target.checked ? "shared" : ""; loadReviews(true); });
  page.querySelectorAll("[data-more]").forEach((b) => b.addEventListener("click", () => { reviewUi[b.dataset.more] = !reviewUi[b.dataset.more]; render(); }));
  const cfg = { sel: reviewSel, types: ["band", "topic", "outlet", "platform"], many: "topic", noun: "review", noLines: true,
    labelOf: (t, k) => (t === "outlet" ? names.get(Number(k)) || `Outlet ${k}` : t === "band" ? { neg: "1–2★ reviews", mid: "3★ reviews", pos: "4–5★ reviews" }[k] : t === "platform" ? (k === "zomato" ? "Zomato" : k === "swiggy" ? "Swiggy" : k) : (allTopics.find((x) => x.slug === k)?.label || k)) };
  cfg.live = (type, key) => {  // a pick fills the list at the bottom of the page with exactly those reviews
    Object.assign(reviewFilters, { rating: type === "band" ? key : "", topic: type === "topic" ? key : "", outlet: type === "outlet" ? key : "", platform: type === "platform" ? key : "" });
    reviewUi.listOpen = Boolean(type); dnQuiet = true; render(); setTimeout(() => { dnQuiet = false; }, 1500);
  };
  bindLinks(page, s, cfg, () => {
  }, reviewLinks);
  if (!showList) return;
  $("#moreBtn").addEventListener("click", () => loadReviews(false));
  bindReviewTable($("#reviewList"));
  await loadReviews(true);
}

async function loadReviews(reset) {
  if (reset) { reviewFilters.offset = 0; reviewRows = new Map(); }
  const rows = await api(`/brands/${state.brandId}/reviews`, {
    ...range(), outlet_id: reviewFilters.outlet || state.locationId, platform: reviewFilters.platform || state.platform, reply_status: reviewFilters.status, q: reviewFilters.q,
    rating: reviewFilters.rating, contact: reviewFilters.contact, topic: reviewFilters.topic, limit: 50, offset: reviewFilters.offset,
  });
  reviewFilters.offset += rows.length;
  rows.forEach((r) => reviewRows.set(String(r.id), r));
  const list = $("#reviewList");
  const html = rows.map(reviewTableRow).join("");
  if (reset) list.innerHTML = html || `<tr><td colspan="7" class="muted" style="text-align:center;padding:24px">No reviews match these filters</td></tr>`;
  else list.insertAdjacentHTML("beforeend", html);
  $("#moreBtn").style.display = rows.length < 50 ? "none" : "";
}

// a Zomato review left after a visit (no order behind it), so a 1-star about "service" is read as table service, not delivery
const DINE_TAG = (r) => (r.dine_in ? ` <span class="dine-tag" title="Left after a dine-in visit, not a delivery order">Dine-in</span>` : "")
  + ((r.complaints || []).length ? ` <span class="complaint-tag" title="This order also has a complaint">Complaint</span>` : "");
function reviewTableRow(r) {
  const outlet = r.outlet_name.split(" · ").slice(1).join(" · ") || r.outlet_name;
  const tone = r.rating == null ? "" : r.rating <= 2 ? "neg" : r.rating < 4 ? "mid" : "pos";
  return `<tr class="cp-row" data-id="${r.id}">
    <td class="nowrap" title="${esc(new Date(r.reviewed_at).toLocaleString("en-IN"))}">${timeAgo(r.reviewed_at)}</td>
    <td class="cp-ellip" title="${esc(r.outlet_name)}">${esc(outlet)}</td>
    <td class="nowrap"><img class="pill-icon" src="assets/${esc(r.platform)}.png" alt="${esc(r.platform)}" title="${esc(r.platform)}">${DINE_TAG(r)}</td>
    <td><span class="rv-chip ${tone}">${r.rating != null ? `${r.rating} ★` : "—"}</span></td>
    <td class="rv-text ${r.body ? "" : "muted"}" title="${esc(r.body)}">${r.body ? esc(r.body) : "Rating only"}</td>
    <td class="cp-ellip">${esc(r.author_name || "Anonymous")}${r.contact ? ` <span title="Shared their number">📞</span>` : ""}</td>
    <td><span class="status ${r.reply_status}">${esc(REPLY_LABELS[r.reply_status] || r.reply_status)}</span></td></tr>`;
}

// a good general reply to start from, for outlets that do not use automatic replies: matched to the stars and to what the
// customer complained about. Staff can edit it before sending. (Outlets on automatic replies get theirs from the collector.)
const SAFETY_WORDS = /stomach|vomit|food poison|poison|hair|insect|cockroach|worm|hospital|sick|\bill\b|infection|fungus|plastic|glass/i;
const REPLY_TOPICS = [
  [/salt/i, "the food being too salty"], [/spic(y|e)|\bhot\b.*chilli|mirchi/i, "the spice level"], [/bland|tasteless|no taste|not tasty|taste/i, "the taste"],
  [/cold|not hot|lukewarm|thanda/i, "the food arriving cold"], [/late|delay|slow|waited|took (too )?long/i, "the delay with your order"],
  [/packag|spill|leak|box|seal/i, "the packaging"], [/missing|not delivered|wrong item|forgot|without|didn.?t (get|receive)/i, "the missing or incorrect item"],
  [/quantity|portion|small|less|little/i, "the portion size"], [/price|expensive|costly|overpriced|value/i, "the pricing"],
  [/stale|old|smell|rotten|spoil/i, "the freshness"], [/oily|oil\b|greasy|undercook|raw|burn|dry|hard|chewy|soggy/i, "how the food was cooked"],
];
function suggestReply(r) {
  const first = (r.author_name || "").trim().split(/\s+/)[0];
  const hi = first && !/^(anonymous|zomato|swiggy|customer|guest)$/i.test(first) ? `Hi ${first}` : "Hi there";
  const brand = state.config?.brand?.name ? state.config.brand.name.replace(/\b\w/g, (c) => c.toUpperCase()) : "";
  const sign = brand ? `\n\nWarm regards,\nTeam ${brand}` : "\n\nWarm regards,\nThe team";
  const stars = r.rating != null ? Math.round(r.rating) : null;
  const text = `${r.title || ""} ${r.body || ""}`;
  if (SAFETY_WORDS.test(text)) {
    return `${hi}, we are very sorry to hear this and we take it seriously. Food safety is our first priority. Please contact us with your order details so our team can look into it right away.${sign}`;
  }
  const topic = (REPLY_TOPICS.find(([re]) => re.test(text)) || [])[1];
  if (stars == null || stars >= 4) {
    if (topic) return `${hi}, thank you for the ${stars || ""}${stars ? "-star " : ""}rating and for your honest feedback about ${topic}. We have shared it with our kitchen team so we get it right next time. We look forward to serving you again soon.${sign}`;
    return text.trim() ? `${hi}, thank you so much for the kind words${stars ? ` and the ${stars}-star rating` : ""}! We are delighted you enjoyed your order and look forward to serving you again soon.${sign}`
      : `${hi}, thank you so much${stars ? ` for the ${stars}-star rating` : ""}! We are glad you enjoyed your order and hope to serve you again soon.${sign}`;
  }
  if (stars === 3) {
    return `${hi}, thank you for your feedback. We are sorry your experience was not perfect${topic ? `, especially ${topic}` : ""}. We have shared your comments with our team so we can improve, and we would love another chance to serve you better.${sign}`;
  }
  if (topic) return `${hi}, we are sorry about ${topic} on your recent order. This is not the standard we aim for, and we have shared your feedback with our team so it is put right. Please reach out to us so we can make it up to you.${sign}`;
  return `${hi}, we are sorry your order did not meet your expectations. We would like to understand what went wrong and make it right, so please reach out to us. We would love another chance to serve you better.${sign}`;
}

// a review and a complaint about the same order point at each other (the server sends them only when the client has both pages)
const COMPLAINT_STATUS = { open: "open", in_progress: "in progress", resolved: "resolved" };
function orderComplaintsHtml(r) {
  return (r.complaints || []).map((c) => `<div class="order-link"><span>⚠ This order also has a complaint:</span>
    <b>${esc(ISSUE_LABELS[c.issue_type] || c.issue_type || "Complaint")}</b> · ${esc(COMPLAINT_STATUS[c.status] || c.status)}${c.refund_amount ? ` · ${rupees(c.refund_amount)} refund` : ""}
    <a href="#/tickets" data-order-complaint="${esc(c.order_id)}">See complaint</a></div>`).join("");
}
function orderReviewHtml(c) {
  const v = c.review;
  if (!v) return "";
  return `<div class="order-link"><span>This order's review:</span> ${stars(v.rating)} <span class="status ${esc(v.reply_status)}">${esc(v.reply_status)}</span>
    ${v.body ? `<em>“${esc(v.body)}${v.body.length >= 160 ? "…" : ""}”</em>` : ""} <a href="#/reviews">Open reviews</a></div>`;
}
document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-order-complaint]");
  if (!a) return;
  complaintFilters.q = a.dataset.orderComplaint; complaintFilters.offset = 0; complaintUi.listOpen = true;  // the Complaints tab, searched for this order
});

function reviewDetail(r) {
  const canReply = r.reply_status !== "replied" && state.me?.can_edit !== false;
  const site = r.platform === "google" ? "Google" : "Zomato";
  return `<tr class="cp-detail" data-detail="${r.id}"><td colspan="7">
    <div class="review-body ${r.body ? "" : "empty"}">${r.body ? esc(r.body) : "Rating only, no text"}</div>
    ${r.latest_reply ? `<div class="latest-reply" style="margin-top:8px">${esc(r.latest_reply)}</div>` : ""}
    ${orderComplaintsHtml(r)}
    ${r.contact ? contactBox(r) : ""}
    ${r.queued ? `<div class="sess-note ok" style="margin-top:8px">✓ Queued: it goes to ${site} ${r.platform === "google" ? "within about 10 minutes" : "within a few hours"}, when the collector next runs.</div>` : ""}
    ${canReply && !r.queued && r.send_mode === "ai" ? '<div class="sess-note ok" style="margin-top:8px">Automatic replies are on for this outlet: if nobody sends one from here, a reply is written and posted within a few hours. Send the one below instead if you prefer.</div>' : ""}
    ${canReply && !r.queued ? '<div class="muted" style="margin:8px 0 2px;font-size:12px">Suggested reply: edit it before you send.</div>' : ""}
    ${canReply && !r.queued ? `<div class="reply-box" style="margin-top:8px"><textarea rows="4" placeholder="Write a reply…" data-suggested="1">${esc(suggestReply(r))}</textarea>
      <button class="btn light" data-reply>Save draft</button>${r.send_mode ? `<button class="btn blue" data-send title="Queue this reply to be posted on ${site}">Send to ${site}</button>` : ""}</div>` : ""}</td></tr>`;
}

// a reviewer's shared number (Zomato opt-in): masked until View, which the server logs; never kept after Hide
function contactBox(r, phone) {
  const shown = phone ? phone.replace(/(\d{5})(\d{5})/, "$1 $2") : r.contact.hint;
  return `<div class="rv-contact" data-contact="${r.id}" style="margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
    <span class="muted">Shared number</span><b class="nowrap">📞 ${esc(shown)}</b>
    ${phone ? `<a class="btn blue" target="_blank" rel="noopener" data-act="whatsapp"
         href="https://wa.me/91${esc(phone)}?text=${encodeURIComponent(contactMessage(r))}">WhatsApp</a>
      <button class="btn light" data-hide>Hide</button>` : `<button class="btn light" data-view>View</button>`}
    ${r.order_id ? `<span class="muted">Order ${esc(r.order_id)}</span>` : ""}</div>`;
}

function contactMessage(r) {
  const outlet = (r.outlet_name || "").split(" · ")[0];
  const name = (r.author_name || "").split(" ")[0];
  return r.rating != null && r.rating <= 2
    ? `Hi${name ? ` ${name}` : ""}, this is ${outlet}. We saw your review of your recent order${r.order_id ? ` (${r.order_id})` : ""} and we're sorry it wasn't right. Could you tell us what went wrong? We'd like to make it up to you.`
    : `Hi${name ? ` ${name}` : ""}, this is ${outlet}. Thank you for your review of your recent order! We'd love to hear what you'd like us to make for you next time.`;
}

async function contactClick(e) {
  const box = e.target.closest(".rv-contact");
  if (!box) return false;
  const r = reviewRows.get(box.dataset.contact);
  if (e.target.closest("[data-hide]")) { box.outerHTML = contactBox(r); return true; }
  const act = e.target.closest("[data-act]");
  if (act) { apiJSON(`/reviews/${r.id}/contact`, "POST", { action: act.dataset.act }).catch(() => {}); return true; }
  const view = e.target.closest("[data-view]");
  if (!view) return true;
  view.disabled = true;
  try {
    const { phone } = await apiJSON(`/reviews/${r.id}/contact`, "POST", { action: "view" });
    box.outerHTML = contactBox(r, phone);
  } catch (err) { toast(userMessage(err)); view.disabled = false; }
  return true;
}

function bindReviewTable(list) {
  list.addEventListener("click", async (e) => {
    if (await contactClick(e)) return;
    const sendBtn = e.target.closest("[data-send]");
    if (sendBtn) {
      const detail = sendBtn.closest(".cp-detail");
      const body = detail.querySelector("textarea").value.trim();
      if (!body) return toast("Write a reply first");
      const site = reviewRows.get(detail.dataset.detail)?.platform === "google" ? "Google" : "Zomato";
      if (!confirm(`Send this reply to ${site}${site === "Zomato" ? " now" : ""}? Once it is posted it can't be edited here.`)) return;
      sendBtn.disabled = true;
      const label = sendBtn.textContent;
      sendBtn.textContent = "Sending…";
      try {
        const res = await apiJSON(`/reviews/${detail.dataset.detail}/replies`, "POST", { body, send: true, source: body === suggestReply(reviewRows.get(detail.dataset.detail)) ? "template" : "manual" });
        if (!res.sent && !res.queued) throw userError(res.error || `${site} did not accept the reply`);
        const r = { ...reviewRows.get(detail.dataset.detail), latest_reply: body, queued: !!res.queued };
        if (res.sent) r.reply_status = "replied"; else if (r.reply_status === "pending") r.reply_status = "drafted";
        reviewRows.set(String(r.id), r);
        list.querySelector(`.cp-row[data-id="${r.id}"]`).outerHTML = reviewTableRow(r);
        detail.outerHTML = reviewDetail(r);
        toast(res.sent ? `Posted to ${site}` : `Queued: it will be posted to ${site} shortly`);
      } catch (err) { toast(userMessage(err)); sendBtn.disabled = false; sendBtn.textContent = label; }
      return;
    }
    const btn = e.target.closest("[data-reply]");
    if (btn) {
      const detail = btn.closest(".cp-detail");
      const body = detail.querySelector("textarea").value.trim();
      if (!body) return toast("Write a reply first");
      btn.disabled = true;
      try {
        await apiJSON(`/reviews/${detail.dataset.detail}/replies`, "POST", { body, source: body === suggestReply(reviewRows.get(detail.dataset.detail)) ? "template" : "manual" });
        const r = { ...reviewRows.get(detail.dataset.detail), latest_reply: body };
        if (r.reply_status === "pending") r.reply_status = "drafted";
        reviewRows.set(String(r.id), r);
        list.querySelector(`.cp-row[data-id="${r.id}"]`).outerHTML = reviewTableRow(r);
        detail.outerHTML = reviewDetail(r);
        toast("Draft saved");
      } catch (err) { toast(userMessage(err)); btn.disabled = false; }
      return;
    }
    const row = e.target.closest(".cp-row");
    if (!row) return;
    const open = list.querySelector(`[data-detail="${row.dataset.id}"]`);
    if (open) open.remove();
    else row.insertAdjacentHTML("afterend", reviewDetail(reviewRows.get(row.dataset.id)));
  });
}

function reviewRow(r) {
  return `<div class="review" data-id="${r.id}">
    <div class="review-head">
      <span class="review-author">${esc(r.author_name || "Anonymous")}</span>${stars(r.rating)}${platformPill(r.platform)}${DINE_TAG(r)}
      <span class="status ${r.reply_status}">${r.reply_status}</span>
      <span class="review-meta">${esc(r.outlet_name)} · ${timeAgo(r.reviewed_at)}</span>
    </div>
    <div class="review-body ${r.body ? "" : "empty"}">${r.body ? esc(r.body) : "Rating only, no text"}</div>
    ${r.latest_reply ? `<div class="latest-reply">${esc(r.latest_reply)}</div>` : ""}
    ${r.reply_status === "replied" ? "" : `<div class="reply-box"><textarea rows="1" placeholder="Write a reply…"></textarea><button class="btn blue" data-save>Save draft</button></div>`}
  </div>`;
}

function bindReplyBoxes(root) {
  root.querySelectorAll("[data-save]").forEach((btn) => btn.addEventListener("click", async () => {
    const card = btn.closest(".review");
    const body = card.querySelector("textarea").value.trim();
    if (!body) return toast("Write a reply first");
    btn.disabled = true;
    try {
      await api(`/reviews/${card.dataset.id}/replies`, {}, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ body }) });
      card.querySelector(".status").className = "status drafted";
      card.querySelector(".status").textContent = "drafted";
      card.querySelector(".reply-box").insertAdjacentHTML("beforebegin", `<div class="latest-reply">${esc(body)}</div>`);
      card.querySelector("textarea").value = "";
      toast("Draft saved");
    } catch (e) { toast(userMessage(e)); }
    btn.disabled = false;
  }));
}

// ---------- complaints: order complaints from Zomato / Swiggy, tracked as tickets ----------
const complaintFilters = { status: "", issue: "", q: "", outlet: "", offset: 0 };
const ISSUE_LABELS = { missing_items: "Missing items", wrong_items: "Wrong items", quality: "Quality", quantity: "Quantity",
  packaging: "Packaging / spillage", other: "Other" };
const TICKET_STATUS = [["open", "Open"], ["in_progress", "In progress"], ["resolved", "Resolved"]];
let complaintRows = new Map();
const complaintUi = { listOpen: false, outletsAll: false };
const EXPIRING_LABEL = "6 hours";

// ---------- connected highlight: click an item and everything linked to it lights up, with lines between the dots ----------
// cfg = { sel: {type, key}, types: [the kinds of clickable item, each marked data-<type>], labelOf(type, key), noRead: [types without a "Read them"] }
const complaintSel = { type: "", key: "" }, reviewSel = { type: "", key: "" };
function linkEls(page, type) { return [...page.querySelectorAll(`[data-${type}]`)].filter((el) => el.offsetParent !== null && el.tagName !== "TR"); }
function applySelection(page, s, cfg) {
  const sel = cfg.sel;
  page.querySelectorAll(".lk-n").forEach((n) => n.remove());
  page.querySelectorAll(".lk-rel, .lk-sel").forEach((el) => el.classList.remove("lk-rel", "lk-sel"));
  page.classList.toggle("lk-on", !!sel.type);
  page.querySelector("#lkSvg")?.remove(); page.querySelector("#lkBar")?.remove();
  cfg.types.forEach((t) => linkEls(page, t).forEach((el) => el.classList.add("lk")));
  if (!sel.type) return;
  const { type, key } = sel;
  const rows = (s.links || []).filter((l) => String(l[type]) === String(key));
  // a review (complaint) with several topics (dishes) is in several rows: n counts each mention, r each review once.
  // Picking a topic, every row is a different review, so n is right throughout; otherwise only the topic counts use n.
  const per = (t) => (type === cfg.many || t === cfg.many ? (l) => l.n : (l) => l.r ?? l.n);
  const total = rows.reduce((t, l) => t + per(type)(l), 0);
  const weight = {};
  cfg.types.filter((t) => t !== type).forEach((t) => {
    weight[t] = new Map();
    const count = per(t);
    rows.forEach((l) => { const k = String(l[t]); if (k !== "") weight[t].set(k, (weight[t].get(k) || 0) + count(l)); });
  });
  const selEl = linkEls(page, type).find((el) => el.dataset[type] === String(key));
  if (selEl) selEl.classList.add("lk-sel");
  const targets = [];
  Object.keys(weight).forEach((t) => linkEls(page, t).forEach((el) => {
    const n = weight[t].get(el.dataset[t]);
    if (!n) return;
    el.classList.add("lk-rel");
    el.insertAdjacentHTML("beforeend", `<span class="lk-n">${inr.format(n)}</span>`);
    targets.push({ el, n });
  }));
  page.insertAdjacentHTML("afterbegin", `<div id="lkBar" class="lk-bar"><span><b>${esc(cfg.labelOf(type, key))}</b> · ${inr.format(total)} ${cfg.noun || "item"}${total === 1 ? "" : "s"} linked</span>
    ${cfg.live ? '<button type="button" class="btn light" id="lkJump">Jump to the list ↓</button>' : (cfg.noRead || []).includes(type) ? "" : '<button type="button" class="btn blue" id="lkRead">Read them</button>'}<button type="button" class="btn light" id="lkClear">Clear</button></div>`);
  if (!selEl || !targets.length || cfg.noLines) return;  // the reviews page lights up what is linked without lines between the items
  requestAnimationFrame(() => drawLinks(page, selEl, targets));
}
// one click handler per page render: selects/clears the highlight, and "Read them" hands the selection to the page
function bindLinks(page, s, cfg, readThem, holder) {
  const marker = page.querySelector("#lkMarker");  // the handler lives only as long as this render, and never acts on another page
  const sel = cfg.sel;
  const onClick = (e) => {
    if (!marker || !marker.isConnected) return;
    if (e.target.closest("#lkClear")) { sel.type = ""; sel.key = ""; applySelection(page, s, cfg); cfg.live?.("", ""); return; }
    if (e.target.closest("#lkJump")) { page.querySelector("#reviewList, #complaintList")?.closest(".card")?.scrollIntoView({ behavior: "smooth", block: "start" }); return; }
    if (e.target.closest("#lkRead")) { const { type, key } = sel; sel.type = ""; sel.key = ""; readThem(type, key); return; }
    if (e.target.closest("#lkBar") || e.target.closest("#complaintList") || e.target.closest("#reviewList")) return;
    const el = e.target.closest(cfg.types.map((t) => `[data-${t}]`).join(", "));
    if (!el || !page.contains(el) || el.tagName === "TR") return;
    const type = cfg.types.find((t) => el.dataset[t] != null);
    sel.type = sel.key === String(el.dataset[type]) && sel.type === type ? "" : type;
    sel.key = sel.type ? String(el.dataset[type]) : "";
    applySelection(page, s, cfg);
    cfg.live?.(sel.type, sel.key);  // live pages fill the list below with the picked reviews straight away
  };
  if (holder.click) page.removeEventListener("click", holder.click);
  holder.click = onClick; page.addEventListener("click", onClick);
  if (holder.resize) window.removeEventListener("resize", holder.resize);
  holder.resize = () => { if (sel.type && marker.isConnected) applySelection(page, s, cfg); };
  window.addEventListener("resize", holder.resize);
  requestAnimationFrame(() => requestAnimationFrame(() => applySelection(page, s, cfg)));
}
const complaintLinks = {}, reviewLinks = {};
function drawLinks(page, selEl, targets) {
  page.querySelector("#lkSvg")?.remove();
  const base = page.getBoundingClientRect(), NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.id = "lkSvg"; svg.setAttribute("class", "lk-svg"); svg.setAttribute("width", page.scrollWidth); svg.setAttribute("height", page.scrollHeight);
  const box = (el) => { const r = el.getBoundingClientRect(); return { l: r.left - base.left, r: r.right - base.left, t: r.top - base.top, b: r.bottom - base.top, cx: (r.left + r.right) / 2 - base.left, cy: (r.top + r.bottom) / 2 - base.top }; };
  const a = box(selEl), max = Math.max(...targets.map((t) => t.n));
  targets.forEach(({ el, n }, i) => {
    const z = box(el); let d, p1, p2;
    if (z.t >= a.b - 4) { p1 = [a.cx, a.b]; p2 = [z.cx, z.t]; const m = (p1[1] + p2[1]) / 2; d = `M${p1[0]} ${p1[1]} C${p1[0]} ${m},${p2[0]} ${m},${p2[0]} ${p2[1]}`; }
    else if (z.b <= a.t + 4) { p1 = [a.cx, a.t]; p2 = [z.cx, z.b]; const m = (p1[1] + p2[1]) / 2; d = `M${p1[0]} ${p1[1]} C${p1[0]} ${m},${p2[0]} ${m},${p2[0]} ${p2[1]}`; }
    else { const right = z.cx > a.cx; p1 = [right ? a.r : a.l, a.cy]; p2 = [right ? z.l : z.r, z.cy]; const m = (p1[0] + p2[0]) / 2; d = `M${p1[0]} ${p1[1]} C${m} ${p1[1]},${m} ${p2[1] === p1[1] ? p2[1] : p2[1]},${p2[0]} ${p2[1]}`; }
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", d); path.setAttribute("class", "lk-path"); path.setAttribute("stroke-width", (1.5 + 3 * (n / max)).toFixed(1));
    svg.appendChild(path);
    const len = path.getTotalLength(); path.style.strokeDasharray = len; path.style.strokeDashoffset = len; path.style.animationDelay = `${i * 60}ms`;
    [p1, p2].forEach((pt, k) => { const c = document.createElementNS(NS, "circle"); c.setAttribute("cx", pt[0]); c.setAttribute("cy", pt[1]); c.setAttribute("r", 4.5); c.setAttribute("class", "lk-dot"); c.style.animationDelay = `${i * 60 + (k ? 450 : 0)}ms`; svg.appendChild(c); });
  });
  page.appendChild(svg);
}

async function renderComplaints(page) {
  const s = await api(`/brands/${state.brandId}/complaints/summary`, filterParams());
  const names = new Map(state.locations.map((l) => [l.id, l.name]));
  const short = (n) => n.split(" · ").slice(1).join(" · ") || n;
  const pct = (n) => (s.total ? `${Math.round((n / s.total) * 100)}%` : "—");
  const maxIssue = Math.max(1, ...s.by_issue.map((r) => r.count));
  const maxOutlet = Math.max(1, ...s.by_outlet.map((r) => r.count));
  const meter = (n, max) => `<span class="cp-meter"><i style="width:${(n / max) * 100}%"></i></span>`;
  const stat = statTile;
  const attentionItems = s.by_outlet.slice(0, 4).map((r) => ({ id: r.outlet_id, name: short(names.get(r.outlet_id) || `Outlet ${r.outlet_id}`), full: names.get(r.outlet_id) || "",
    sub: `${inr.format(r.count)} complaint${r.count === 1 ? "" : "s"}`, value: r.open ? `${inr.format(r.open)} open` : "none open", tone: r.open ? "bad" : "",
    pct: (r.count / maxOutlet) * 100, barColor: r.open ? TONE.bad : "#cbd5e1", pills: r.refunds ? [{ text: `${rupees(r.refunds)} refunds`, tone: "warn" }] : [] }));
  const issueColor = new Map(s.by_issue.map((r, i) => [r.issue_type, DONUT_COLORS[i % DONUT_COLORS.length]]));
  const issueName = (t) => ISSUE_LABELS[t] || t;
  const topIssue = s.by_issue[0], topDish = s.by_item?.[0], span = Math.max(1, Math.round((new Date(range().end) - new Date(range().start)) / 864e5) + 1);
  const change = s.previous_total ? Math.round(((s.total - s.previous_total) / s.previous_total) * 100) : null;
  const rep = s.repeat || { repeat: 0, first: 0 }, repPct = rep.repeat + rep.first ? Math.round((rep.repeat / (rep.repeat + rep.first)) * 100) : null;
  const glance = s.total ? `<div class="card cp-card dn-glance">
    <div class="dn-gline"><b>${inr.format(s.total)} complaint${s.total === 1 ? "" : "s"}</b> in the last ${span} day${span === 1 ? "" : "s"}${change == null ? "" : `, <span class="${change > 0 ? "up" : "down"}">${change > 0 ? "up" : "down"} ${Math.abs(change)}%</span> on the period before`}.
      ${topIssue ? ` Mostly <b>${esc(issueName(topIssue.issue_type).toLowerCase())}</b> (${Math.round((topIssue.count / s.total) * 100)}%)` : ""}${topDish ? `, and <b>${esc(topDish.dish)}</b> is the dish people mention most (${inr.format(topDish.count)}).` : "."}</div>
    <div class="dn-gfacts">${s.expiring ? `<span class="bad">${inr.format(s.expiring)} must be answered within ${EXPIRING_LABEL}</span>` : ""}${s.open ? `<span class="warn">${inr.format(s.open)} still open</span>` : `<span class="ok">Nothing open</span>`}${s.refunds ? `<span>${rupees(s.refunds)} refunded</span>` : ""}${repPct != null ? `<span>${repPct}% from repeat customers</span>` : ""}</div></div>` : "";
  const maxDish = Math.max(1, ...(s.by_item || []).map((r) => r.count));
  const dishes = s.by_item?.length ? `<div class="card cp-card dn-dishes"><div class="cp-head"><h3>Dishes behind the complaints</h3><span class="muted">click a dish to read its complaints</span></div>
    ${s.by_item.map((r) => `<button type="button" class="dn-dish ${complaintFilters.q === r.dish ? "on" : ""}" data-dish="${esc(r.dish)}">
      <span class="dn-dname" title="${esc(r.dish)}">${esc(r.dish)}</span>
      <i class="dn-dbar"><u style="width:${Math.max(4, Math.round((r.count / maxDish) * 100))}%;background:${issueColor.get(r.issues[0]?.issue_type) || "#94a3b8"}"></u></i>
      <b>${inr.format(r.count)}</b><em>${esc(r.issues.slice(0, 2).map((x) => issueName(x.issue_type)).join(", "))}</em></button>`).join("")}</div>` : "";
  const reasons = s.by_reason?.length ? `<div class="card cp-card dn-reasons"><div class="cp-head"><h3>What exactly went wrong</h3><span class="muted">click to read them</span></div>
    <div class="dn-chips">${s.by_reason.map((r) => `<button type="button" class="dn-chip ${complaintFilters.q === r.reason ? "on" : ""}" data-reason="${esc(r.reason)}">${esc(r.reason)} <b>${inr.format(r.count)}</b></button>`).join("")}</div></div>` : "";
  const whoDonut = donutCard("who", "Who complains", "repeat customers are your regulars", [{ key: "repeat", label: "Repeat customers", color: DONUT_COLORS[0], count: rep.repeat }, { key: "first", label: "First-time customers", color: DONUT_COLORS[3], count: rep.first }], "customers");
  const issueDonut = donutCard("issue", "By issue", "click a slice to filter", s.by_issue.map((r, i) => ({ key: r.issue_type, label: ISSUE_LABELS[r.issue_type] || r.issue_type, color: DONUT_COLORS[i % DONUT_COLORS.length],
    count: r.count, on: complaintFilters.issue === r.issue_type, attr: `data-issue="${esc(r.issue_type)}"`, sub: r.refunds ? `${rupees(r.refunds)} refunds` : "" })), "complaints");
  const statusDonut = donutCard("status", "By ticket status", "click a slice to filter", [["open", "Open", TONE.bad, s.open], ["in_progress", "In progress", TONE.mid, s.in_progress], ["resolved", "Resolved", TONE.good, s.resolved]]
    .map(([key, label, color, count]) => ({ key, label, color, count, on: complaintFilters.status === key, attr: `data-status="${key}"` })), "complaints");
  STAT_PCT = s.total ? { "Open": (s.open / s.total) * 100, "In progress": (s.in_progress / s.total) * 100, "Resolved": (s.resolved / s.total) * 100 } : {};
  const showList = complaintUi.listOpen || complaintFilters.issue || complaintFilters.status || complaintFilters.q || complaintFilters.outlet;  // the list stays out of the way until a slice is clicked
  page.innerHTML = `
    <i id="lkMarker" hidden></i>
    <div class="card cp-stats">
      ${stat("Complaints", inr.format(s.total), "", change == null ? "" : `<b style="color:var(${change > 0 ? "--red" : "--green"})">${change > 0 ? "▲" : "▼"} ${Math.abs(change)}%</b> vs the period before`, [topIssue ? `Mostly ${issueName(topIssue.issue_type).toLowerCase()} (${Math.round((topIssue.count / s.total) * 100)}%)` : "", topDish ? `${topDish.dish} is the dish people mention most (${topDish.count})` : "", repPct != null ? `${repPct}% from repeat customers` : ""].filter(Boolean).join(". "))}${stat("Open", inr.format(s.open), s.open ? "warn" : "")}
      ${stat("In progress", inr.format(s.in_progress))}${stat("Resolved", inr.format(s.resolved), "ok")}
      ${stat("Refunds", rupees(s.refunds))}
      ${stat("Expiring ≤6h", inr.format(s.expiring), s.expiring ? "bad" : "")}
    </div>
    ${s.total ? `<div class="dn-rings">${issueDonut.html}${statusDonut.html}${rep.repeat + rep.first ? whoDonut.html : ""}</div>
    <div class="dn-pair">${dishes}${reasons}</div>
    ${attentionCard({ hint: "most complaints first · click to filter", total: s.by_outlet.length, allKey: "outletsAll", showAll: complaintUi.outletsAll, items: attentionItems,
      tableHtml: `        <div class="cp-scroll"><table class="cp-table"><thead><tr><th>Outlet</th><th class="num">#</th><th class="num">Open</th><th></th><th class="num">Refunds</th></tr></thead><tbody>
        ${s.by_outlet.map((r) => `<tr class="cp-click" data-outlet="${r.outlet_id}">
          <td title="${esc(names.get(r.outlet_id) || "")}">${esc(short(names.get(r.outlet_id) || `Outlet ${r.outlet_id}`))}</td>
          <td class="num"><b>${inr.format(r.count)}</b></td><td class="num ${r.open ? "cp-warn" : "muted"}">${inr.format(r.open)}</td>
          <td class="cp-mcell">${meter(r.count, maxOutlet)}</td><td class="num">${rupees(r.refunds)}</td></tr>`).join("")}
        </tbody></table></div>` })}` : ""}
    ${showList ? `    <div class="card cp-card">
      <div class="toolbar cp-toolbar">
        <input id="cq" type="search" placeholder="Search order id, item, customer…" value="${esc(complaintFilters.q)}">
        <select id="cStatus"><option value="">Any status</option>${TICKET_STATUS.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select>
        ${complaintFilters.issue ? `<button class="btn light" id="cClear">${esc(ISSUE_LABELS[complaintFilters.issue] || complaintFilters.issue)} ✕</button>` : ""}
        <span class="muted">click a row for details and notes</span>
        <button class="btn light" id="dlComplaints" style="margin-left:auto" title="Every complaint matching the filters above, not only the ones loaded">Download Excel</button>
        <button class="btn light" id="closeList">Hide list ✕</button>
      </div>
      <div class="table-wrap"><table class="cp-table cp-list"><thead><tr>
        <th>Raised</th><th>Outlet</th><th></th><th>Issue</th><th>Items</th><th>Customer</th><th class="num">Refund</th>
        <th>Platform</th><th>Window</th><th>Ticket</th></tr></thead><tbody id="complaintList"></tbody></table></div>
      <div style="text-align:center;margin-top:8px"><button class="btn light" id="cMore">Load more</button></div>
    </div>`
      : `<div class="card cp-card dn-prompt"><span class="muted">Click a slice above to read those complaints.</span> <button class="btn light" id="showAll">Show all complaints</button></div>`}`;
  if (showList) $("#cStatus").value = complaintFilters.status;
  issueDonut.mount(); statusDonut.mount(); whoDonut.mount();
  $("#showAll")?.addEventListener("click", () => { complaintUi.listOpen = true; render(); });
  page.querySelectorAll("[data-more]").forEach((b) => b.addEventListener("click", () => { complaintUi[b.dataset.more] = !complaintUi[b.dataset.more]; render(); }));
  $("#closeList")?.addEventListener("click", () => { Object.assign(complaintFilters, { issue: "", status: "", q: "", outlet: "" }); complaintSel.type = ""; complaintSel.key = ""; complaintUi.listOpen = false; render(); });
  page.querySelectorAll("[data-status]").forEach((b) => b.addEventListener("click", () => {
    complaintFilters.status = complaintFilters.status === b.dataset.status ? "" : b.dataset.status; render();
  }));
  let timer;
  $("#dlComplaints")?.addEventListener("click", (e) => downloadXlsx(e.currentTarget, `/brands/${state.brandId}/complaints/xlsx`, filterParams({
    status: complaintFilters.status, issue_type: complaintFilters.issue, q: complaintFilters.q, outlet_id: complaintFilters.outlet || state.locationId }), "complaints"));
  $("#cq")?.addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => { complaintFilters.q = e.target.value; loadComplaints(true); }, 300); });
  $("#cStatus")?.addEventListener("change", (e) => { complaintFilters.status = e.target.value; loadComplaints(true); });
  $("#cClear")?.addEventListener("click", () => { complaintFilters.issue = ""; render(); });
  const cfg = { sel: complaintSel, types: ["dish", "issue", "outlet", "reason"], many: "dish", noun: "complaint", noLines: true,
    labelOf: (t, k) => (t === "outlet" ? names.get(Number(k)) || `Outlet ${k}` : t === "issue" ? ISSUE_LABELS[k] || k : k) };
  cfg.live = (type, key) => {  // a pick fills the list below with exactly those complaints
    Object.assign(complaintFilters, { issue: type === "issue" ? key : "", q: type === "dish" || type === "reason" ? key : "", outlet: type === "outlet" ? key : "" });
    complaintUi.listOpen = Boolean(type); dnQuiet = true; render(); setTimeout(() => { dnQuiet = false; }, 1500);
  };
  bindLinks(page, s, cfg, () => {
  }, complaintLinks);
  if (!showList) return;
  $("#cMore").addEventListener("click", () => loadComplaints(false));
  bindComplaints($("#complaintList"));
  await loadComplaints(true);
}

async function loadComplaints(reset) {
  if (reset) { complaintFilters.offset = 0; complaintRows = new Map(); }
  const rows = await api(`/brands/${state.brandId}/complaints`, filterParams({
    status: complaintFilters.status, issue_type: complaintFilters.issue, q: complaintFilters.q, outlet_id: complaintFilters.outlet || state.locationId, limit: 50, offset: complaintFilters.offset,
  }));
  complaintFilters.offset += rows.length;
  rows.forEach((c) => complaintRows.set(String(c.id), c));
  const list = $("#complaintList");
  const html = rows.map(complaintRow).join("");
  if (reset) list.innerHTML = html || `<tr><td colspan="10" class="muted" style="text-align:center;padding:24px">No complaints match these filters</td></tr>`;
  else list.insertAdjacentHTML("beforeend", html);
  $("#cMore").style.display = rows.length < 50 ? "none" : "";
}

function complaintWindow(c) {
  if (!c.expires_at || c.status === "resolved") return `<span class="muted">—</span>`;
  const left = (new Date(c.expires_at) - Date.now()) / 3600000;
  if (left <= 0) return `<span class="muted">closed</span>`;
  return `<span class="${left <= 6 ? "cp-bad" : "cp-warn"}">${left < 1 ? `${Math.round(left * 60)}m` : `${Math.round(left)}h`} left</span>`;
}

function complaintRow(c) {
  const canEdit = Boolean(state.me?.can_edit);
  const outlet = c.outlet_name.split(" · ").slice(1).join(" · ") || c.outlet_name;
  const ticket = canEdit
    ? `<select class="cp-status cp-${c.status}" data-status>${TICKET_STATUS.map(([v, l]) => `<option value="${v}" ${v === c.status ? "selected" : ""}>${l}</option>`).join("")}</select>`
    : `<span class="status cp-${c.status}">${esc(TICKET_STATUS.find(([v]) => v === c.status)?.[1] || c.status)}</span>`;
  return `<tr class="cp-row" data-id="${c.id}">
    <td class="nowrap" title="${esc(new Date(c.raised_at).toLocaleString("en-IN"))}">${timeAgo(c.raised_at)}</td>
    <td class="cp-ellip" title="${esc(c.outlet_name)}">${esc(outlet)}</td>
    <td><img class="pill-icon" src="assets/${esc(c.platform)}.png" alt="${esc(c.platform)}" title="${esc(c.platform)}"></td>
    <td class="nowrap">${esc(ISSUE_LABELS[c.issue_type] || c.issue_type || "—")}${c.note ? ' <span title="Has a note">📝</span>' : ""}</td>
    <td class="cp-ellip" title="${esc(c.items)}">${esc(c.items || "—")}</td>
    <td class="cp-ellip" title="${esc(c.customer_context)}">${esc(c.customer_name || "—")}</td>
    <td class="num">${c.refund_amount != null ? rupees(c.refund_amount) : "—"}</td>
    <td class="cp-ellip muted" title="${esc(c.resolution)}">${esc(c.platform_status || "—")}</td>
    <td class="nowrap">${complaintWindow(c)}</td>
    <td>${ticket}</td></tr>`;
}

// The Give refund and Dismiss buttons on a Zomato complaint are switched off for now (the backend can still do both). Set to true to bring them back.
const ZOMATO_ACTIONS_ON = false;

function complaintDetail(c) {
  const canEdit = Boolean(state.me?.can_edit);
  const kv = (k, v) => (v ? `<div><span>${k}</span>${esc(v)}</div>` : "");
  return `<tr class="cp-detail" data-detail="${c.id}"><td colspan="10"><div class="cp-kv">
      ${kv("Order", c.order_id)}${kv("Complaint", c.issue_detail)}${kv("Items", c.items)}${c.review ? `<div class="cp-wide">${orderReviewHtml(c)}</div>` : ""}
      ${kv("Customer", [c.customer_name, c.customer_context].filter(Boolean).join(" · "))}
      ${kv("Platform", [c.platform_status, c.resolution].filter(Boolean).join(" · "))}${kv("Assigned to", c.assigned_to)}
      ${kv("Note", c.note)}</div>
    ${ZOMATO_ACTIONS_ON && canEdit && c.platform === "zomato" && ["OPENED", "FEEDBACK_SUBMITTED"].includes(c.platform_status) ? `<div class="btn-row cp-zomato">
      <button class="btn blue" data-zact="refund">Give refund</button>
      ${c.platform_status === "OPENED" ? '<button class="btn light" data-zact="dismiss">Dismiss</button>' : '<span class="muted">Dismissed on Zomato</span>'}</div>` : ""}
    ${canEdit ? `<div class="reply-box"><textarea rows="1" placeholder="Note: what was done about it…"></textarea>
      <button class="btn blue" data-note>Save note</button></div>` : ""}</td></tr>`;
}

// Give a refund or dismiss a complaint on Zomato. A refund is money out of the payout and can't be undone: the choices come live
// from Zomato, the button names the amount, and a second confirmation is asked. The server checks everything again.
const exactRupees = (v) => `₹${Number(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const ZACT_STATUS = { sent: "sent", failed: "failed", unknown: "not confirmed", dry_run: "test only", sending: "sending" };
async function openZomatoComplaint(c, kind) {
  document.querySelector(".link-modal")?.remove();
  const m = document.createElement("div");
  m.className = "link-modal";
  const title = kind === "refund" ? "Give refund" : "Dismiss complaint";
  m.innerHTML = `<div class="card link-box"><div class="card-head"><h3>${title} · order ${esc(c.order_id)}</h3><button class="btn light" data-close>Close</button></div>
    <p class="muted" style="margin-top:0">${esc([c.outlet_name, c.customer_name, c.items].filter(Boolean).join(" · "))}</p>
    <div data-body><p class="muted">Reading this complaint from Zomato…</p></div></div>`;
  document.body.appendChild(m);
  m.addEventListener("click", (e) => { if (e.target === m || e.target.closest("[data-close]")) m.remove(); });
  const body = m.querySelector("[data-body]");
  let z;
  try { z = await api(`/complaints/${c.id}/zomato`); }
  catch (e) { body.innerHTML = `<p class="login-error">${esc(userMessage(e))}</p>`; return; }
  const open = z.state === "OPENED";
  if (!open && !(z.state === "FEEDBACK_SUBMITTED" && kind === "refund")) { body.innerHTML = `<p class="muted">Zomato shows this complaint as closed, so there is nothing to send.</p>`; return; }
  const history = z.history.length ? `<p class="muted" style="margin:10px 0 0">Earlier from here: ${z.history.map((h) => `${h.kind} ${h.amount != null ? exactRupees(h.amount) : ""} (${ZACT_STATUS[h.status] || h.status}, ${esc(h.by)}, ${timeAgo(h.at)})`).join("; ")}</p>` : "";
  const test = z.live ? "" : `<p class="sess-note">Test mode: nothing is sent to Zomato. You'll see the request that would be sent.</p>`;
  let form;
  if (kind === "refund" && open) {
    form = `<p>The customer asked for <b>${z.requested != null ? exactRupees(z.requested) : "an unknown amount"}</b>. This sends the full amount from your payout. For a part refund use Zomato's dashboard.</p>`;
  } else if (kind === "refund") {
    form = `<div class="cp-choices">${z.options.map((v, i) => `<label><input type="radio" name="zamt" value="${v}" ${i === 0 ? "checked" : ""}> ${exactRupees(v)}</label>`).join("")}
      <label><input type="radio" name="zamt" value="custom" ${z.options.length ? "" : "checked"}> Another amount
        <input type="number" data-custom min="${z.min}" max="${z.max}" step="0.01" placeholder="${z.min} to ${z.max}"></label></div>
      <p class="muted">The amount goes to the customer from your payout.</p>`;
  } else {
    form = `<div class="cp-choices">${z.reasons.map((r, i) => `<label><input type="radio" name="zreason" value="${esc(r)}" ${i === 0 ? "checked" : ""}> ${esc(r)}</label>`).join("")}</div>
      <textarea data-text rows="3" style="width:100%" placeholder="Write the reason (for Other reasons)" maxlength="300"></textarea>
      ${z.issues_on_order > 1 ? `<p class="muted">This order has ${z.issues_on_order} complaints; Zomato takes the reason for the order.</p>` : ""}`;
  }
  body.innerHTML = `${test}${form}<p class="login-error" data-err></p><div class="btn-row"><button class="btn blue" data-go></button></div>${history}`;
  const go = body.querySelector("[data-go]"), err = body.querySelector("[data-err]");
  const amount = () => {
    if (open) return z.requested;
    const picked = body.querySelector('[name="zamt"]:checked')?.value;
    return picked === "custom" ? Number(body.querySelector("[data-custom]").value) || null : Number(picked) || null;
  };
  const label = () => { go.textContent = kind === "dismiss" ? "Dismiss complaint" : amount() ? `Refund ${exactRupees(amount())}` : "Refund"; go.disabled = kind === "refund" && !amount(); };
  body.addEventListener("input", () => { err.textContent = ""; label(); });
  body.querySelector("[data-custom]")?.addEventListener("focus", () => { body.querySelector('[value="custom"]').checked = true; label(); });
  label();
  go.addEventListener("click", async () => {
    const data = kind === "refund" ? { action: "refund", amount: amount() }
      : { action: "dismiss", reason: body.querySelector('[name="zreason"]:checked')?.value, text: body.querySelector("[data-text]").value };
    const ask = kind === "refund" ? `Send ${exactRupees(data.amount)} to the customer for order ${c.order_id}? It comes out of your payout and can't be undone.`
      : `Dismiss the complaint on order ${c.order_id} on Zomato? This can't be undone.`;
    if (z.live && !confirm(ask)) return;
    go.disabled = true; err.textContent = "";
    try {
      const r = await apiJSON(`/complaints/${c.id}/zomato/action`, "POST", data);
      body.innerHTML = `<p class="${r.status === "sent" || r.status === "dry_run" ? "" : "login-error"}"><b>${esc(r.detail)}</b></p>
        ${r.status === "dry_run" ? `<pre style="background:#f5f6f8;padding:10px;font-size:12px;white-space:pre-wrap">${esc(JSON.stringify(r.payload, null, 2))}</pre>` : ""}`;
    } catch (e) { err.textContent = userMessage(e); go.disabled = false; }
  });
}

function bindComplaints(list) {
  const save = async (id, body) => {
    try {
      const c = await apiJSON(`/complaints/${id}`, "PATCH", body);
      complaintRows.set(String(c.id), c);
      const open = list.querySelector(`[data-detail="${c.id}"]`);
      list.querySelector(`.cp-row[data-id="${c.id}"]`).outerHTML = complaintRow(c);
      if (open) open.outerHTML = complaintDetail(c);
      toast("Saved");
    } catch (e) { toast(userMessage(e)); }
  };
  list.addEventListener("change", (e) => {
    const sel = e.target.closest("[data-status]");
    if (sel) save(sel.closest(".cp-row").dataset.id, { status: sel.value });
  });
  list.addEventListener("click", (e) => {
    if (e.target.closest("select")) return;
    const act = e.target.closest("[data-zact]");
    if (act) return openZomatoComplaint(complaintRows.get(act.closest(".cp-detail").dataset.detail), act.dataset.zact);
    const noteBtn = e.target.closest("[data-note]");
    if (noteBtn) {
      const note = noteBtn.closest(".cp-detail").querySelector("textarea").value.trim();
      if (!note) return toast("Write a note first");
      return save(noteBtn.closest(".cp-detail").dataset.detail, { note });
    }
    const row = e.target.closest(".cp-row");
    if (!row) return;
    const open = list.querySelector(`[data-detail="${row.dataset.id}"]`);
    if (open) open.remove();
    else row.insertAdjacentHTML("afterend", complaintDetail(complaintRows.get(row.dataset.id)));
  });
}

// ---------- menu mix (a Performance tab): what each item sells, Zomato and Swiggy apart. Clients see it: no complaints or flags here ----------
const mixView = { q: "", all: {} };
async function renderMenuMix(page) {
  const d = await api(`/brands/${state.brandId}/menu-mix`, filterParams());
  const some = d.apps.some((a) => a.items.length);
  page.innerHTML = `<div class="card cp-card mix-bar"><div class="toolbar cp-toolbar">
      <input id="mixQ" type="search" placeholder="Search item or category…" value="${esc(mixView.q)}">
      <span class="muted">Best sellers first${d.today_left_out ? " · today's items are added tomorrow" : ""}</span>
      <button type="button" class="btn light" id="mixXlsx" style="margin-left:auto" ${some ? "" : "disabled"}>Export Excel</button></div></div>
    <div class="mix-grid" id="mixGrid"></div>`;
  const TOP = 20;
  const draw = () => {
    const q = mixView.q.trim().toLowerCase();
    $("#mixGrid").innerHTML = d.apps.map((a) => {
      const z = a.code === "zomato", list = a.items.filter((x) => !q || x.name.toLowerCase().includes(q) || x.category.toLowerCase().includes(q));
      const shown = q || mixView.all[a.code] ? list : list.slice(0, TOP), max = a.items[0]?.units_pct || 1;
      return `<div class="card cp-card"><h3 class="mix-head"><span class="rc-plat ${a.code}">${a.name}</span><span class="muted">${plural(a.items.length, "item")} · ${plural(a.units, "unit")} sold${a.sales == null ? "" : ` · ${rupees(a.sales)} item sales`}</span></h3>
        ${a.missing_text ? `<p class="mix-gap">${esc(a.missing_text)}</p>` : ""}
        ${list.length ? `<div class="table-wrap"><table class="cp-table mix-table"><thead><tr><th>Item</th><th class="num">Units</th><th class="num">Share of units</th><th class="num">Orders</th>${z ? '<th class="num">Item sales</th><th class="num">Share of sales</th>' : ""}</tr></thead>
          <tbody>${shown.map((x) => `<tr><td><b>${esc(x.name)}</b>${x.category ? `<small class="muted">${esc(x.category)}</small>` : ""}</td><td class="num">${inr.format(x.units)}</td>
            <td class="num"><span class="mix-share"><i style="width:${Math.max(2, (100 * x.units_pct) / max).toFixed(0)}%"></i></span>${x.units_pct.toFixed(1)}%</td><td class="num">${inr.format(x.orders)}</td>
            ${z ? `<td class="num">${x.sales == null ? "—" : rupees(x.sales)}</td><td class="num">${x.sales_pct == null ? "—" : `${x.sales_pct.toFixed(1)}%`}</td>` : ""}</tr>`).join("")}</tbody></table></div>
          ${list.length > shown.length || (mixView.all[a.code] && !q && list.length > TOP) ? `<button type="button" class="btn light" data-mixall="${a.code}">${mixView.all[a.code] ? `Show the top ${TOP}` : `Show all ${inr.format(list.length)} items`}</button>` : ""}`
          : `<p class="muted">${q ? "No item matches this search." : "No item data for these dates."}</p>`}
        <p class="muted mix-note">${esc(a.note)}</p></div>`;
    }).join("") || `<div class="card empty-state"><h3>No item data for these dates</h3><p>Items are added the day after they are sold. Pick earlier dates, or Zomato or Swiggy.</p></div>`;
    page.querySelectorAll("[data-mixall]").forEach((b) => b.addEventListener("click", () => { mixView.all[b.dataset.mixall] = !mixView.all[b.dataset.mixall]; draw(); }));
  };
  $("#mixQ").addEventListener("input", (e) => { mixView.q = e.target.value; draw(); });
  $("#mixXlsx").addEventListener("click", (e) => downloadXlsx(e.currentTarget, `/brands/${state.brandId}/menu-mix/xlsx`, filterParams(), "menu-mix"));
  draw();
}

// ---------- item scorecard: every menu item's sales, stock-outs, complaints and ratings ----------
const itemView = { flagged: true, q: "", sort: "", dir: -1 };
let itemData = null;
const ITEM_COLS = [
  ["name", "Item", ""], ["revenue", "Sales", "num"], ["orders", "Orders", "num"], ["complaints", "Complaints", "num"],
  ["complaint_rate", "Per 100 orders", "num"], ["refunds", "Refunds", "num"], ["stockout_hours", "Hours out", "num"],
  ["stockout_loss", "Stock-out ₹", "num"], ["avg_item_rating", "Item ★", "num"], ["money_lost", "₹ lost", "num"],
];

async function renderItems(page) {
  itemData = await api(`/brands/${state.brandId}/items`, filterParams());
  const t = itemData.totals;
  const stat = statTile;
  page.innerHTML = `
    <div class="card cp-stats">
      ${stat("Items sold", inr.format(t.items))}${stat("Item sales", compactINR(t.revenue))}
      ${stat("Need action", inr.format(t.flagged), t.flagged ? "bad" : "")}${stat("₹ lost on items", rupees(t.money_lost), t.money_lost ? "warn" : "")}
      ${stat("Complaints / 100 orders", itemData.avg_complaint_rate.toFixed(2))}
    </div>
    <div class="card cp-card">
      <div class="toolbar cp-toolbar">
        <input id="iq" type="search" placeholder="Search item or category…" value="${esc(itemView.q)}">
        <div class="segmented" id="iFlag">${[[true, `Needs action (${t.flagged})`], [false, `All items (${itemData.items.length})`]]
          .map(([v, l]) => `<button data-v="${v}" class="${itemView.flagged === v ? "active" : ""}">${l}</button>`).join("")}</div>
        <span class="muted">₹ lost = refunds + the low end of sales missed on stock-outs · click a row for details</span>
        <button class="btn light" id="dlItems" style="margin-left:auto" title="Every item matching the filters above">Download Excel</button>
      </div>
      <div class="table-wrap"><table class="cp-table cp-list"><thead><tr>
        ${ITEM_COLS.map(([k, l, cls]) => `<th class="${cls} it-sort" data-sort="${k}">${l}${itemView.sort === k ? (itemView.dir < 0 ? " ▾" : " ▴") : ""}</th>`).join("")}
      </tr></thead><tbody id="itemList"></tbody></table></div>
    </div>`;
  let timer;
  $("#iq").addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => { itemView.q = e.target.value; drawItems(); }, 200); });
  $("#dlItems").addEventListener("click", (e) => downloadXlsx(e.currentTarget, `/brands/${state.brandId}/items/xlsx`,
    filterParams({ flagged: itemView.flagged ? "1" : "", q: itemView.q.trim() }), "item-scorecard"));
  page.querySelectorAll("#iFlag button").forEach((b) => b.addEventListener("click", () => { itemView.flagged = b.dataset.v === "true"; renderItems(page); }));
  page.querySelectorAll(".it-sort").forEach((th) => th.addEventListener("click", () => {
    itemView.dir = itemView.sort === th.dataset.sort ? -itemView.dir : -1; itemView.sort = th.dataset.sort; renderItems(page);
  }));
  $("#itemList").addEventListener("click", (e) => {
    const row = e.target.closest(".cp-row");
    if (!row) return;
    const open = row.nextElementSibling?.classList.contains("cp-detail") ? row.nextElementSibling : null;
    if (open) open.remove();
    else row.insertAdjacentHTML("afterend", itemDetail(itemData.items[Number(row.dataset.i)]));
  });
  drawItems();
}

function drawItems() {
  const q = itemView.q.trim().toLowerCase();
  let rows = itemData.items.map((r, i) => ({ ...r, i }))
    .filter((r) => (!itemView.flagged || r.flags.length) && (!q || r.name.toLowerCase().includes(q) || (r.category || "").toLowerCase().includes(q)));
  if (itemView.sort) {
    const k = itemView.sort;
    rows.sort((a, b) => (k === "name" ? a.name.localeCompare(b.name) : (a[k] ?? -1) - (b[k] ?? -1)) * itemView.dir);
  }
  const avg = itemData.avg_complaint_rate;
  const dash = '<span class="muted">—</span>';
  $("#itemList").innerHTML = rows.map((r) => `<tr class="cp-row ${r.flags.length ? "it-flag" : ""}" data-i="${r.i}">
      <td class="it-name" title="${esc(r.flags.join(" · "))}"><b>${esc(r.name)}</b><small>${esc(r.category || "")}${r.outlets ? ` · ${r.outlets} outlets` : ""}</small></td>
      <td class="num">${r.revenue ? compactINR(r.revenue) : dash}</td><td class="num">${r.orders ? inr.format(r.orders) : dash}</td>
      <td class="num">${r.complaints || dash}</td>
      <td class="num ${r.complaints >= 5 && r.complaint_rate >= 2 * avg ? "cp-bad" : ""}">${r.orders && r.complaints ? r.complaint_rate.toFixed(1) : dash}</td>
      <td class="num">${r.refunds ? rupees(r.refunds) : dash}</td>
      <td class="num">${r.stockout_hours ? inr.format(Math.round(r.stockout_hours)) : dash}</td>
      <td class="num">${r.stockout_loss_high ? `${rupeesShort(r.stockout_loss)} – ${rupeesShort(r.stockout_loss_high)}` : dash}</td>
      <td class="num ${r.avg_item_rating != null && r.avg_item_rating < 3.5 ? "cp-bad" : ""}">${r.avg_item_rating != null ? `${r.avg_item_rating.toFixed(1)} <small class="muted">(${r.rated})</small>` : dash}</td>
      <td class="num"><b>${r.money_lost ? rupees(r.money_lost) : dash}</b></td></tr>`).join("")
    || `<tr><td colspan="${ITEM_COLS.length}" class="muted" style="text-align:center;padding:24px">${itemView.flagged ? "No item needs action in this period 🎉" : "No item data for this filter"}</td></tr>`;
}

function itemDetail(r) {
  const issues = Object.entries(r.issues || {}).sort((a, b) => b[1] - a[1])
    .map(([k, n]) => `${esc(ISSUE_LABELS[k] || k)} <b>${n}</b>`).join(" · ");
  return `<tr class="cp-detail"><td colspan="${ITEM_COLS.length}">
    ${r.flags.length ? `<ul class="it-flags">${r.flags.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>` : '<p class="muted" style="margin:0 0 6px">No problems flagged.</p>'}
    <div class="cp-kv">
      <div><span>Units sold</span>${inr.format(Math.round(r.units))}${r.units ? ` · avg ${rupees(r.revenue / r.units)} each` : ""}</div>
      ${issues ? `<div><span>Complaints by issue</span>${issues}</div>` : ""}
      <div><span>Stock-outs</span>${r.stockouts ? `${r.stockouts === 1 ? "once" : `${r.stockouts} times`} · ${inr.format(Math.round(r.stockout_hours))} h out in total${SHOW_STOCK_LOSS ? ` · ${rupees(r.stockout_loss)} missed` : ""}` : "none"}</div>
      <div><span>Item ratings</span>${r.rated ? `${r.rated} ratings · ${r.bad_review_pct}% are 1–2★` : "none in this period"}</div>
    </div></td></tr>`;
}

// ---------- listings: profile health + Google performance ----------
async function renderListings(page) {
  const rows = await api(`/brands/${state.brandId}/listings`, { outlet_id: state.locationId, platform: state.platform });
  const avg = rows.length ? Math.round(rows.reduce((n, r) => n + r.health_score, 0) / rows.length) : null;
  const tone = (n) => (n >= 80 ? "ok" : n >= 60 ? "mid" : "bad");
  page.innerHTML = `
    ${rows.length ? `<div class="card lp-card">
      <div class="card-head"><h3>Listing health</h3><span class="muted">${rows.length} listing${rows.length === 1 ? "" : "s"} · average <b>${avg}/100</b></span></div>
      <div class="lp-grid">${rows.map((r) => `<div class="lp">
        <div class="lp-ring ${tone(r.health_score)}" style="--p:${r.health_score}"><b>${r.health_score}</b></div>
        <div class="lp-body">
          <div class="lp-title">${platformPill(r.platform)} <b>${esc(r.outlet_name)}</b></div>
          <div class="lp-facts muted">${esc(r.category || "No category")} · ${r.photo_count} photo${r.photo_count === 1 ? "" : "s"} ·
            ${r.last_post_at ? `last post ${timeAgo(r.last_post_at)}` : "no posts"}${r.open_status && r.open_status !== "OPEN" ? ` · <span class="bad-text">${esc(r.open_status.replace(/_/g, " ").toLowerCase())}</span>` : ""}</div>
          ${r.issues.length ? `<ul class="lp-issues">${r.issues.map((i) => `<li>${esc(i.label)}</li>`).join("")}</ul>` : `<div class="lp-good">✓ Nothing to fix</div>`}
        </div></div>`).join("")}</div></div>` : ""}
    <div id="lpKpis"></div>`;
  await renderModule($("#lpKpis"), "listings");
}

// ---------- alerts ----------
const alertFilters = { status: "open" };
const ALERT_ICON = { critical: "!", warning: "!", info: "i" };

async function renderAlerts(page) {
  const rows = await api(`/brands/${state.brandId}/alerts`, { outlet_id: state.locationId, status: alertFilters.status === "all" ? "all" : alertFilters.status });
  const open = rows.filter((r) => r.is_open);
  const count = (sev) => open.filter((r) => r.severity === sev).length;
  page.innerHTML = `
    <div class="stat-strip">
      <div class="card kpi"><span class="kpi-label">Critical</span><div class="kpi-value bad-text">${count("critical")}</div></div>
      <div class="card kpi"><span class="kpi-label">Warnings</span><div class="kpi-value amber-text">${count("warning")}</div></div>
      <div class="card kpi"><span class="kpi-label">Open alerts</span><div class="kpi-value">${open.length}</div></div>
    </div>
    <div class="card">
      <div class="toolbar"><div class="segmented" id="alStatus">${[["open", "Open"], ["resolved", "Resolved"], ["all", "All"]]
        .map(([v, l]) => `<button data-v="${v}" class="${alertFilters.status === v ? "active" : ""}">${l}</button>`).join("")}</div>
        <span class="muted">Checked automatically against reviews, Google performance, listing health, stock-outs and store uptime</span></div>
      ${rows.length ? rows.map((a) => `<div class="alert-row ${a.is_open ? a.severity : "done"}">
        <span class="alert-dot">${a.is_open ? ALERT_ICON[a.severity] : "✓"}</span>
        <div class="alert-main"><b>${esc(a.title)}</b><small>${esc(a.outlet_name)} · ${esc(a.detail)}</small></div>
        <span class="muted alert-when">${a.is_open ? `since ${timeAgo(a.first_seen_at)}` : `resolved ${timeAgo(a.resolved_at)}`}</span>
      </div>`).join("") : `<div class="empty-state"><h3>${alertFilters.status === "open" ? "All clear" : "Nothing here"}</h3><p>${alertFilters.status === "open" ? "No open alerts right now." : ""}</p></div>`}
    </div>`;
  $("#alStatus").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    alertFilters.status = b.dataset.v; renderAlerts(page);
  });
}

// ---------- billing: plans, checkout, invoices ----------
const billingView = { cycle: "monthly", choosing: null, outlets: null };
const PLAN_STATUS = { trial: "Trial", active: "Active", past_due: "Payment overdue", cancelled: "Cancelled" };

function renderLocked(page, module) {
  page.innerHTML = `<div class="card empty-state">${icon("lock")}
    <h3>${esc(module.name)} isn't in your plan</h3>
    <p>Contact Codeonto to upgrade your plan. Your data is kept and appears as soon as you do.</p>
    ${state.me.is_staff && state.me.client ? '<div class="btn-row" style="justify-content:center;margin-top:14px"><a class="btn blue" href="#/billing">See plans</a></div>' : ""}</div>`;
}

async function renderBilling(page, clientId) {
  const [plans, b] = await Promise.all([api("/billing/plans"), api(`/clients/${clientId}/billing`)]);
  const sub = b.subscription;
  $("#pageTitle").textContent = "Billing";
  $("#pageSub").textContent = state.me.is_staff ? `Plan and invoices for ${b.client.name}` : "Your plan, usage and invoices";
  if (billingView.outlets == null) billingView.outlets = Math.max(1, b.usage.outlets);
  const overLimit = sub?.outlet_limit != null && b.usage.outlets > sub.outlet_limit;
  const yearly = billingView.cycle === "annual";
  const priceLine = (p) => p.price_per_outlet == null ? "<b>Custom</b><small>talk to us</small>"
    : `<b>₹${inr.format(p.price_per_outlet)}</b><small>per outlet / month${yearly && p.annual_free_months ? `, billed yearly (${p.annual_free_months} months free)` : ""}</small>`;
  page.innerHTML = `
    <div class="card billing-current">
      <div class="card-head"><h3>Current plan</h3>${state.me.is_staff ? '<span class="muted">You are viewing this as Codeonto staff</span>' : ""}</div>
      ${sub ? `<div class="profile-details">
          <div class="profile-detail"><span class="muted">Plan</span><strong>${esc(sub.name)}</strong></div>
          <div class="profile-detail"><span class="muted">Status</span><strong class="${sub.status === "active" ? "payout-ok" : sub.status === "trial" && !sub.trial_expired ? "" : "payout-bad"}">${esc(sub.trial_expired ? "Trial ended" : PLAN_STATUS[sub.status])}</strong></div>
          <div class="profile-detail"><span class="muted">${sub.status === "trial" ? "Trial ends" : "Renews"}</span><strong>${(sub.status === "trial" ? sub.trial_ends_on : sub.current_period_end) ? dayLabel(sub.status === "trial" ? sub.trial_ends_on : sub.current_period_end) : "—"}</strong></div>
          <div class="profile-detail"><span class="muted">Billing</span><strong>${sub.cycle === "annual" ? "Yearly" : "Monthly"}</strong></div>
          <div class="profile-detail"><span class="muted">Outlets</span><strong class="${overLimit ? "payout-bad" : ""}">${inr.format(b.usage.outlets)}${sub.outlet_limit != null ? ` of ${inr.format(sub.outlet_limit)}` : ""}</strong></div>
          <div class="profile-detail"><span class="muted">Logins</span><strong>${inr.format(b.usage.logins)}${sub.max_logins ? ` of ${sub.max_logins}` : ""}</strong></div>
        </div>${overLimit ? '<p class="payout-bad" style="margin:12px 0 0">You have more outlets than your plan covers. Choose a plan with enough outlets below.</p>' : ""}`
      : `<p class="muted" style="margin:0">No plan yet: you have full access while your account is set up. ${inr.format(b.usage.outlets)} outlets, ${inr.format(b.usage.logins)} logins.</p>`}
      ${b.requests.length ? `<p class="billing-note">Requested: ${b.requests.map((r) => `${esc(r.plan)} (${r.cycle === "annual" ? "yearly" : "monthly"}, ${r.outlets} outlets)`).join(", ")}. Our team will contact you to activate it.</p>` : ""}
    </div>

    <div class="billing-plans-head">
      <h3>Plans</h3>
      <div class="segmented" id="billingCycle"><button data-c="monthly" class="${yearly ? "" : "active"}">Monthly</button><button data-c="annual" class="${yearly ? "active" : ""}">Yearly</button></div>
    </div>
    <div class="billing-plans">${plans.map((p) => `<div class="card billing-plan ${sub?.plan === p.code ? "current" : ""}">
        <h3>${esc(p.name)}</h3><p class="muted">${esc(p.description)}</p>
        <div class="billing-price">${priceLine(p)}</div>
        <ul>${p.features.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>
        <button class="btn ${sub?.plan === p.code ? "light" : "blue"}" data-choose="${p.code}">${p.price_per_outlet == null ? "Contact us" : sub?.plan === p.code ? "Renew or change outlets" : "Choose " + esc(p.name)}</button>
      </div>`).join("")}</div>

    <div id="checkout"></div>

    <div class="card" style="margin-top:20px">
      <div class="card-head"><h3>Invoices</h3></div>
      ${b.invoices.length ? `<div class="table-wrap"><table><thead><tr><th>Invoice</th><th>Period</th><th>Amount</th><th>GST</th><th>Total</th><th>Status</th></tr></thead><tbody>
        ${b.invoices.map((i) => `<tr><td>${esc(i.number)}</td><td>${dayLabel(i.period_start)} – ${dayLabel(i.period_end)}</td><td>${rupees(i.subtotal)}</td><td>${rupees(i.gst)}</td>
          <td><b>${rupees(i.total)}</b></td><td>${i.status === "paid" ? `<span class="status replied">Paid ${i.paid_on ? dayLabel(i.paid_on) : ""}</span>` : '<span class="status pending">Due</span>'}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="muted" style="margin:0">No invoices yet.</p>'}
    </div>
    ${state.me.is_staff ? staffBillingForm(plans, sub) : ""}`;

  $("#billingCycle").addEventListener("click", (e) => {
    const btn = e.target.closest("button"); if (!btn) return;
    billingView.cycle = btn.dataset.c; renderBilling(page, clientId);
  });
  page.querySelectorAll("[data-choose]").forEach((btn) => btn.addEventListener("click", () => {
    billingView.choosing = btn.dataset.choose;
    renderCheckout(plans.find((p) => p.code === btn.dataset.choose), clientId, page);
  }));
  if (billingView.choosing) renderCheckout(plans.find((p) => p.code === billingView.choosing), clientId, page);
  if (state.me.is_staff) wireStaffBilling(page, clientId);
}

async function renderCheckout(plan, clientId, page) {
  const box = $("#checkout");
  if (!plan) { box.innerHTML = ""; return; }
  const q = await api("/billing/quote", { plan: plan.code, cycle: billingView.cycle, outlets: billingView.outlets });
  box.innerHTML = `<div class="card billing-checkout">
    <div class="card-head"><h3>Checkout · ${esc(plan.name)}</h3><button class="btn light" id="checkoutClose">Cancel</button></div>
    <div class="form-row">
      <label>Outlets<input id="checkoutOutlets" type="number" min="1" max="10000" value="${billingView.outlets}"></label>
      <label>Billing<select id="checkoutCycle"><option value="monthly" ${billingView.cycle === "monthly" ? "selected" : ""}>Monthly</option><option value="annual" ${billingView.cycle === "annual" ? "selected" : ""}>Yearly</option></select></label>
    </div>
    ${q.total == null ? '<p class="muted">This plan is priced for you. Send a request and our team will get in touch.</p>' : `<table class="payout-statement billing-quote"><tbody>
      <tr><td>₹${inr.format(q.price_per_outlet)} × ${inr.format(q.outlets)} outlet${q.outlets === 1 ? "" : "s"} × ${q.months_billed} month${q.months_billed === 1 ? "" : "s"}${q.covers_months === 12 ? " (covers 12 months)" : ""}</td><td>${rupees(q.subtotal)}</td></tr>
      <tr><td>GST @ ${q.gst_percent}%</td><td>${rupees(q.gst)}</td></tr>
      <tr class="section total"><td>Total</td><td>${rupees(q.total)}</td></tr></tbody></table>`}
    <p class="billing-note">Online payment is coming soon. For now, this sends your request and our team will contact you to complete payment and activate the plan.</p>
    <button class="btn blue" id="checkoutPay">${q.total == null ? "Send request" : `Pay ${rupees(q.total)}`}</button>
  </div>`;
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  $("#checkoutClose").addEventListener("click", () => { billingView.choosing = null; box.innerHTML = ""; });
  $("#checkoutOutlets").addEventListener("change", (e) => { billingView.outlets = Math.max(1, Number(e.target.value) || 1); renderCheckout(plan, clientId, page); });
  $("#checkoutCycle").addEventListener("change", (e) => { billingView.cycle = e.target.value; renderBilling(page, clientId); });
  $("#checkoutPay").addEventListener("click", async (e) => {
    e.target.disabled = true;
    try {
      await apiJSON(`/clients/${clientId}/billing/requests`, "POST", { plan: plan.code, cycle: billingView.cycle, outlets: billingView.outlets });
      billingView.choosing = null;
      toast("Request sent. Our team will contact you to complete payment.");
      renderBilling(page, clientId);
    } catch (err) { toast(userMessage(err)); e.target.disabled = false; }
  });
}

function staffBillingForm(plans, sub) {
  const opt = (v, l, cur) => `<option value="${v}" ${v === cur ? "selected" : ""}>${l}</option>`;
  return `<form class="card" id="staffBilling" style="margin-top:20px">
    <div class="card-head"><h3>Set plan (staff)</h3><span class="muted">Use this after payment is received. Invoices are added in admin.</span></div>
    <div class="form-row">
      <label>Plan<select name="plan">${plans.map((p) => opt(p.code, p.name, sub?.plan)).join("")}</select></label>
      <label>Status<select name="status">${Object.entries(PLAN_STATUS).map(([v, l]) => opt(v, l, sub?.status || "trial")).join("")}</select></label>
      <label>Billing<select name="cycle">${opt("monthly", "Monthly", sub?.cycle || "monthly")}${opt("annual", "Yearly", sub?.cycle)}</select></label>
      <label>Outlets paid for<input name="outlet_limit" type="number" min="0" value="${sub?.outlet_limit ?? ""}" placeholder="No limit"></label>
      <label>Trial ends<input name="trial_ends_on" type="date" value="${sub?.trial_ends_on || ""}"></label>
      <label>Renews on<input name="current_period_end" type="date" value="${sub?.current_period_end || ""}"></label>
    </div>
    <label class="billing-check"><input type="checkbox" name="close_requests" checked> Mark open requests as handled</label>
    <button class="btn blue" type="submit">Save plan</button>
  </form>`;
}

function wireStaffBilling(page, clientId) {
  $("#staffBilling").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    try {
      await apiJSON(`/clients/${clientId}/billing`, "PATCH", { ...f, close_requests: f.close_requests === "on" });
      toast("Plan saved");
      renderBilling(page, clientId);
    } catch (err) { toast(userMessage(err)); }
  });
}

// ---------- payout reconciliation ----------
const payoutFilters = { status: "", q: "", open: null, issue: "", view: "list", basis: "net", aPlatform: "", aLayout: "", detail: false, combinedOpen: false, hyperpure: true };
const analyticsOpen = new Set();  // statement sections opened in the analytics view
const stmtSel = new Map();  // statement view: "outletId:platform" -> Set of unticked cycle ids
const rupeesShort = (v) => {  // ₹12.6k, ₹3.13 L, ₹1.2 Cr: for tight spaces
  const n = Math.abs(v || 0);
  return `₹${n >= 1e7 ? `${(n / 1e7).toFixed(2)} Cr` : n >= 1e5 ? `${(n / 1e5).toFixed(2)} L` : n >= 1e3 ? `${(n / 1e3).toFixed(1)}k` : Math.round(n)}`;
};
const rupees = (v) => (v == null ? "—" : `${v < 0 && Math.round(Math.abs(v)) ? "-" : ""}₹${inr.format(Math.abs(v))}`);  // no "-₹0" for tiny negatives
const cycleDates = (c) => (c.start_date === c.end_date ? dayLabel(c.start_date) : `${dayLabel(c.start_date)} – ${dayLabel(c.end_date)}`);

function payoutStatusPill(c) {
  if (c.issues.includes("overdue")) return '<span class="status pending">Overdue</span>';
  if (c.status === "PAID") return '<span class="status replied">Paid</span>';
  return `<span class="status drafted">${esc(c.status ? c.status[0] + c.status.slice(1).toLowerCase() : "Unknown")}</span>`;
}

function payoutCheckCell(c) {
  if (c.issues.some((i) => i !== "overdue")) return `<span class="payout-bad">${c.discrepancy && c.issues.includes("payout_mismatch") ? `${rupees(c.discrepancy)} off` : `${c.issues.length} to check`}</span>`;
  if (c.reconciled) return '<span class="payout-ok">Matches</span>';
  return '<span class="muted">After payment</span>';
}

// Ads & discounts performance from the payout statements: what was spent, what it likely brought, where it works
const AD_VERDICT = {
  works: ["Paying off", "good"], ok: ["Break-even", "warn"], costly: ["Costly", "bad"], no_lift: ["No clear lift", "warn"],
  unclear: ["Unclear", "muted"], always_on: ["Same spend daily", "muted"], too_little: ["Not enough data", "muted"], no_ads: ["No ads", "muted"],
};
// Weekly ad budgets: set an amount per outlet and platform, and see which are on course to exceed it. Warns only.
const BUDGET_STATUS = { over: ["Budget used", "bad"], near: ["80% used", "warn"], within: ["Under 80%", "good"], at_risk: ["Likely to cross", "bad"], early: ["Too early to say", "warn"], on_track: ["On track", "good"], no_data: ["No recent data", "muted"] };
async function renderAdBudgets(page) {
  if (!state.me.can_manage) return;  // staff and client admins only; the server refuses everyone else too
  const card = document.createElement("div");
  card.className = "card ad-budgets";
  card.style.marginBottom = "20px";
  page.append(card);
  let d, showAll = false;
  const load = async () => {
    try { d = await api(`/brands/${state.brandId}/ads/budgets`, filterParams()); draw(); }
    catch (e) { card.innerHTML = `<p class="muted">${esc(userMessage(e))}</p>`; }
  };
  const draw = () => {
    if (!d.rows.length) { card.innerHTML = '<p class="muted">No Zomato or Swiggy outlets here.</p>'; return; }
    const used = d.rows.filter((r) => r.status === "over" || r.status === "near");
    const likely = d.rows.filter((r) => r.status === "at_risk");
    const editable = d.rows.some((r) => r.can_edit);
    const set = d.rows.filter((r) => r.budget != null).length;
    card.innerHTML = `
      <div class="card-head"><h3>Weekly ad budgets · this week</h3><small class="muted">${shortDate(d.week_start)} – ${shortDate(d.week_end)} · not affected by the date filter · figures arrive a day or two late</small></div>
      ${used.length ? `<div class="ad-insight bad" style="margin-bottom:12px"><b>${plural(used.length, "budget")} 80% used or more this week</b><p>Actual spend, up to the date in each row.</p></div>` : ""}
      ${likely.length ? `<div class="ad-insight warn" style="margin-bottom:12px"><b>${plural(likely.length, "budget")} likely to be crossed (team only)</b><p>An estimate from the last 7 days' average. Check the platform before changing a campaign.</p></div>` : ""}
      ${used.length || likely.length ? "" : `<p class="muted">${set ? "No budget needs attention." : "Set a weekly budget to be warned as it gets used up."}</p>`}
      ${editable ? `<div class="btn-row" style="flex-wrap:wrap;margin-bottom:10px"><input type="number" min="1" id="budgetAll" placeholder="Same amount for all shown" style="width:220px">
        <button type="button" class="btn light" id="budgetFill">Fill all shown</button><button type="button" class="btn blue" id="budgetSave">Save budgets</button></div>` : ""}
      <div class="table-wrap" style="max-height:420px;overflow:auto"><table class="ov-table ad-table"><thead><tr><th>Outlet</th><th>Weekly budget (₹)</th><th class="num">Spent</th>
        ${d.forecast ? '<th class="num">Expected week</th>' : ""}<th>Data up to</th><th>Status</th></tr></thead><tbody>
      ${d.rows.map((r, i) => { const [label, tone] = BUDGET_STATUS[r.status] || ["No budget", "muted"];
        return `<tr ${set && !showAll && r.budget == null ? "hidden" : ""}><td><b>${esc(r.outlet)}</b><br><span class="muted">${esc([r.city, r.platform === "swiggy" ? "Swiggy" : "Zomato"].filter(Boolean).join(" · "))}</span></td>
          <td><input type="number" min="1" data-budget="${i}" value="${r.budget ?? ""}" style="width:110px" ${r.can_edit ? "" : "disabled"} aria-label="Weekly budget"></td>
          <td class="num">${rupees(r.spent)}</td>
          ${d.forecast ? `<td class="num">${r.projected == null ? "—" : rupees(r.projected)}</td>` : ""}
          <td>${r.data_up_to ? shortDate(r.data_up_to) : "—"}</td>
          <td><span class="ad-pill ${tone}">${label}</span>${r.runs_out && r.status !== "over" ? `<br><span class="muted">may run out ${shortDate(r.runs_out)}</span>` : ""}</td></tr>`; }).join("")}
      </tbody></table></div>
      ${set && set < d.rows.length ? `<button type="button" class="btn light" id="budgetShowAll" style="margin:12px 8px 0 0">${showAll ? "Show only outlets with a budget" : `Show all outlets (${d.rows.length - set} without a budget)`}</button>` : ""}
      <button type="button" class="btn light" id="budgetPast" style="margin-top:12px">Show past weeks</button><div id="budgetHistory" hidden></div>`;
    card.querySelector("#budgetShowAll")?.addEventListener("click", (e) => {  // hides rows rather than redrawing, so typed amounts stay
      showAll = !showAll;
      card.querySelectorAll("[data-budget]").forEach((x) => { x.closest("tr").hidden = !showAll && d.rows[x.dataset.budget].budget == null; });
      e.currentTarget.textContent = showAll ? "Show only outlets with a budget" : `Show all outlets (${d.rows.length - set} without a budget)`;
    });
    card.querySelector("#budgetPast").addEventListener("click", (e) => togglePastBudgets(e.currentTarget, card.querySelector("#budgetHistory")));
    card.querySelector("#budgetFill")?.addEventListener("click", () => {
      const v = card.querySelector("#budgetAll").value;
      if (v) card.querySelectorAll("tr:not([hidden]) [data-budget]:not([disabled])").forEach((x) => { x.value = v; });
    });
    card.querySelector("#budgetSave")?.addEventListener("click", async (e) => {
      const items = [...card.querySelectorAll("[data-budget]:not([disabled])")]
        .map((x) => ({ r: d.rows[x.dataset.budget], amount: x.value.trim() }))
        .filter(({ r, amount }) => (amount === "" ? r.budget != null : Number(amount) !== r.budget))
        .map(({ r, amount }) => ({ outlet_id: r.outlet_id, platform: r.platform, amount }));
      if (!items.length) { toast("Nothing has changed"); return; }
      const b = e.currentTarget; b.disabled = true;
      try { await apiJSON(`/brands/${state.brandId}/ads/budgets`, "POST", { items }); toast("Budgets saved"); await load(); }
      catch (x) { toast(userMessage(x)); b.disabled = false; }
    });
  };
  await load();
}

const PAST_STATUS = { over: ["Over", "bad"], within: ["Within", "good"], incomplete: ["Days missing", "muted"], none: ["No budget", "muted"], no_data: ["No data", "muted"] };

// The last finished weeks for one store and platform, against the budget that applied then.
async function togglePastBudgets(button, box) {
  if (!box.hidden) { box.hidden = true; button.textContent = "Show past weeks"; return; }
  button.disabled = true;
  try {
    const { rows } = await api(`/brands/${state.brandId}/ads/budgets/history`, filterParams());
    box.innerHTML = rows.length ? `<div style="margin:12px 0 8px"><select id="pastOutlet" aria-label="Outlet">${rows.map((r, i) =>
      `<option value="${i}">${esc(`${r.outlet} · ${r.platform === "swiggy" ? "Swiggy" : "Zomato"}${r.has_budget ? "" : " (no budget)"}`)}</option>`).join("")}</select></div>
      <div class="table-wrap"><table class="ov-table ad-table"><thead><tr><th>Week</th><th class="num">Budget</th><th class="num">Spent</th><th class="num">Used</th><th>Result</th></tr></thead><tbody></tbody></table></div>`
      : '<p class="muted">No past ad spend to show.</p>';
    const draw = (i) => {
      box.querySelector("tbody").innerHTML = rows[i].weeks.map((w) => { const [label, tone] = PAST_STATUS[w.status];
        const note = w.status === "over" ? ` by ${rupees(w.spent - w.budget)}` : "";
        return `<tr><td><b>${shortDate(w.week_start)} – ${shortDate(w.week_end)}</b>${w.days && w.days < 7 ? `<br><span class="muted">${w.days} of 7 days</span>` : ""}</td>
          <td class="num">${w.budget == null ? "—" : rupees(w.budget)}</td><td class="num">${w.spent == null ? "—" : rupees(w.spent)}</td>
          <td class="num">${w.budget == null || w.spent == null ? "—" : `${Math.round(100 * w.spent / w.budget)}%`}</td>
          <td><span class="ad-pill ${tone}">${label}${note}</span></td></tr>`; }).join("");
    };
    if (rows.length) { box.querySelector("#pastOutlet").addEventListener("change", (e) => draw(e.target.value)); draw(0); }
    box.hidden = false; button.textContent = "Hide past weeks";
  } catch (e) { toast(userMessage(e)); }
  button.disabled = false;
}

// Ad spend for each day from the business reports, Zomato and Swiggy stacked. A failure here must not break the page.
async function renderAdDaily(slot) {
  let days;
  try { days = (await api(`/brands/${state.brandId}/ads/daily`, filterParams())).days; }
  catch (e) { slot.innerHTML = `<p class="muted">${esc(userMessage(e))}</p>`; return; }
  const platforms = [["zomato", "Zomato"], ["swiggy", "Swiggy"]].filter(([c]) => days.some((d) => d[c]));
  if (!platforms.length) { slot.remove(); return; }
  const latest = platforms.map(([c, name]) => `${name} up to ${shortDate(days.filter((d) => d[c]).at(-1).day)}`).join(" · ");
  slot.innerHTML = `<div class="card-head"><h3>Ad spend by day</h3><small class="muted">from business reports · ${latest} · the newest day can still be filling in</small></div>
    <div style="height:240px"><canvas id="adByDay"></canvas></div>`;
  chart($("#adByDay"), {
    type: "bar",
    data: {
      labels: days.map((d) => shortDate(d.day)),
      datasets: platforms.map(([c, name]) => ({ label: name, data: days.map((d) => d[c]?.spend ?? null), backgroundColor: PLATFORM_COLORS[c], maxBarThickness: 40, stack: "s" })),
    },
    options: {
      maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, beginAtZero: true, ticks: { callback: (v) => compactINR(v) } } },
      plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ₹${inr.format(c.parsed.y)} (${plural(days[c.dataIndex][platforms[c.datasetIndex][0]]?.outlets || 0, "outlet")})` } } },
    },
  });
}

// The Ads tab is three short views rather than one long page. Budgets is for staff and client admins only.
async function renderAds(page) {
  const views = [["overview", "Overview"], ...(state.me.can_manage ? [["budgets", "Budgets"]] : []), ["payouts", "Payouts"]];
  const view = views.some(([v]) => v === state.adView) ? state.adView : "overview";
  const toggle = `<div class="segmented ad-views" style="margin-bottom:16px;width:fit-content">${views.map(([v, label]) =>
    `<button data-v="${v}" class="${v === view ? "active" : ""}">${label}</button>`).join("")}</div>`;
  const show = (html) => {
    page.innerHTML = toggle + html;
    page.querySelectorAll(".ad-views [data-v]").forEach((x) => { x.onclick = () => { state.adView = x.dataset.v; render(); }; });
  };
  if (view === "budgets") { show(""); await renderAdBudgets(page); return; }

  const [d, budgets] = await Promise.all([
    api(`/brands/${state.brandId}/ads/performance`, filterParams()),
    view === "overview" && state.me.can_manage ? api(`/brands/${state.brandId}/ads/budgets`, filterParams()).catch(() => null) : null,
  ]);
  const t = d.totals, p = d.previous;
  const change = (now, before, lowerIsBetter = false) => {
    if (now == null || !before) return "";
    const pct = Math.round(100 * (now - before) / before);
    if (!pct) return '<span class="ad-delta">same as before</span>';
    const good = lowerIsBetter ? pct < 0 : pct > 0;
    return `<span class="ad-delta ${good ? "good" : "bad"}">${pct > 0 ? "▲" : "▼"} ${Math.abs(pct)}% vs previous ${state.days === 1 ? "day" : state.days + " days"}</span>`;
  };
  const tile = (label, value, sub, delta = "") => `<div class="card kpi"><span class="kpi-label">${label}</span><div class="kpi-value">${value}</div><span class="muted">${sub}</span>${delta}</div>`;
  const none = '<div class="card empty-state" style="margin-bottom:20px"><h3>No ad spend found for this period</h3><p>Pick a longer date range, or check that business reports and payouts are being collected.</p></div>';
  const empty = !t.ads && !t.discounts;

  if (view === "payouts") {
    show(!d.outlets.length && !d.weekly.some((w) => w.ads || w.orders) ? none : `
    <div class="card" style="margin-bottom:20px"><div class="card-head"><h3>Payout weeks</h3>
      <small class="muted">Monday to Sunday weeks that overlap your dates · change vs the week before</small></div>
      <div class="table-wrap"><table class="ov-table ad-table"><thead><tr><th>Week</th><th class="num">Ad spend</th><th class="num">Discounts</th>
        <th class="num">Orders</th><th class="num">Sales</th><th class="num">Ads % of sales</th><th class="num">Net payout</th><th>How it went</th></tr></thead><tbody>
      ${d.weekly.map((w) => { const ch = (v, lowerIsBetter) => v == null || !v ? "" : `<br><span class="ad-delta ${(lowerIsBetter ? v < 0 : v > 0) ? "good" : "bad"}">${v > 0 ? "▲" : "▼"} ${Math.abs(v)}%</span>`;
        return `<tr><td><b>${shortDate(w.week)} – ${shortDate(w.week_end)}</b>${w.partial ? '<br><span class="muted">week still running</span>' : ""}</td>
        <td class="num">${compactINR(w.ads)}${ch(w.ads_change, true)}</td><td class="num">${compactINR(w.discounts)}${ch(w.discounts_change, true)}</td>
        <td class="num">${inr.format(w.orders)}${ch(w.orders_change)}</td><td class="num">${compactINR(w.order_value)}</td>
        <td class="num ${(w.ad_pct || 0) >= 15 ? "ad-hot" : ""}">${w.ad_pct ?? "—"}%</td><td class="num">${compactINR(w.net_payout)}</td>
        <td>${esc(w.note)}</td></tr>`; }).join("")}</tbody></table></div></div>
    <div class="card"><div class="card-head"><h3>Outlets: is the ad money working?</h3>
      <small class="muted">spend and % of sales are for your dates · ads' effect is from payouts over the last 12 months</small></div>
      <div class="table-wrap"><table class="ov-table ad-table"><thead><tr><th>Outlet</th><th class="num">Ad spend</th><th class="num">% of sales</th>
        <th class="num">Orders/week<br>with · without ads</th><th class="num">Extra orders/week<br>from ads</th>
        <th class="num">Cost per extra order<br>ads · discounts</th><th>Confidence</th><th>Verdict</th></tr></thead><tbody>
      ${d.outlets.length ? "" : '<tr><td colspan="8" class="muted">No outlet has payouts in these dates yet.</td></tr>'}
      ${d.outlets.map((o) => { const m = o.model, l = o.lift, [label, tone] = AD_VERDICT[m.verdict] || ["—", "muted"];
        const money = (v) => (v != null ? `₹${inr.format(v)}` : "—");
        return `<tr>
        <td><b>${esc(o.outlet)}</b><br><span class="muted">${esc([o.city, o.platform === "swiggy" ? "Swiggy" : "Zomato"].filter(Boolean).join(" · "))}</span></td>
        <td class="num">${compactINR(o.ads)}</td><td class="num ${(o.ad_pct || 0) >= 15 ? "ad-hot" : ""}">${o.ad_pct ?? "—"}%</td>
        <td class="num">${l.with_ads ?? "—"} · ${l.without_ads ?? "—"}</td>
        <td class="num">${m.extra_orders != null ? (m.extra_orders > 0 ? `+${m.extra_orders}` : m.extra_orders) : "—"}</td>
        <td class="num">${money(m.cost_per_extra)} · ${money(m.disc_cost_per_extra)}<br><span class="muted">avg order ${money(m.avg_order)}</span></td>
        <td>${m.confidence ? `<span class="ad-conf ${m.confidence}">${m.confidence}</span>` : "—"}</td>
        <td><span class="ad-pill ${tone}">${label}</span></td></tr>`; }).join("")}</tbody></table></div>
      <p class="muted" style="margin:10px 0 0">For each outlet, orders a day are modelled on ad spend, discounts, season (how busy the brand's other outlets were the same day:
        festivals, weather, weekdays) and trend; store uptime and stock-outs join once they have 3 months of history. "Paying off" means an extra order from ads cost
        under about a third of the average order, "Costly" over two thirds. "Unclear" means the data can't separate ads from everything else yet; a two-week pause at
        one outlet is the surest test.</p></div>`);
    return;
  }

  const used = budgets?.rows.filter((r) => r.status === "over" || r.status === "near").length || 0;
  const likely = budgets?.rows.filter((r) => r.status === "at_risk").length || 0;
  const alert = used || likely ? `<div class="ad-insight ${used ? "bad" : "warn"}" style="margin-bottom:16px;display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap">
    <b>${[used && `${plural(used, "weekly budget")} 80% used or more`, likely && `${plural(likely, "budget")} likely to be crossed (team only)`].filter(Boolean).join(" · ")}</b>
    <button type="button" class="btn light" id="adToBudgets">See budgets</button></div>` : "";
  show(alert + (empty ? none : `
    <div class="so-hero">
      <div><div class="so-big">${compactINR(t.ads)}<small>spent on ads</small></div>
        <p>${t.ad_pct ?? "—"}% of sales · plus ${compactINR(t.discounts)} in discounts · ${inr.format(t.orders)} orders · business reports, only the days you picked</p></div>
      <div class="so-now">Every ₹1 of ads came with<b>₹${t.roas ?? "—"} of sales</b></div>
    </div>
    <div class="grid ad-tiles" style="margin-bottom:20px">
      ${tile("Ad spend", compactINR(t.ads), `${t.ad_pct ?? "—"}% of sales`, change(t.ads, p.ads, true))}
      ${tile("Ad spend incl. GST", compactINR(t.ads * 1.18), `includes ${compactINR(t.ads * 0.18)} GST (18%)`, change(t.ads, p.ads, true))}
      ${tile("Ads + discounts", `${t.growth_pct ?? "—"}%`, "of sales spent on growth", change(t.growth_pct, p.growth_pct, true))}
      ${tile("Ad cost per order", t.ad_per_order != null ? `₹${inr.format(t.ad_per_order)}` : "—", "ad spend ÷ delivered orders", change(t.ad_per_order, p.ad_per_order, true))}
      ${tile("Orders", inr.format(t.orders), "delivered", change(t.orders, p.orders))}
    </div>
`) + '<div class="card" id="adDaily" style="margin-bottom:20px"></div>' + (empty ? "" : `
    ${d.insights.length ? `<div class="ad-insights">${d.insights.map((i) => `<div class="ad-insight ${i.tone}"><b>${esc(i.title)}</b><p>${esc(i.text)}</p></div>`).join("")}</div>` : ""}`));
  $("#adToBudgets")?.addEventListener("click", () => { state.adView = "budgets"; render(); });
  await renderAdDaily($("#adDaily"));
}

// Delivery | Dining switch on Reconciliation, for brands with a dining outlet. Each side is its own page render.
function reconToggleHtml() {
  const v = state.reconView === "dining" ? "dining" : "delivery";
  return `<div class="segmented recon-toggle" style="margin-bottom:16px;width:fit-content"><button data-v="delivery" class="${v === "delivery" ? "active" : ""}">Delivery</button><button data-v="dining" class="${v === "dining" ? "active" : ""}">Dining</button></div>`;
}
function addReconToggle(page) {
  if (!state.hasDiningPayouts) return;
  page.insertAdjacentHTML("afterbegin", reconToggleHtml());
  bindReconToggle(page);
}
function bindReconToggle(page) {
  page.querySelector(".recon-toggle")?.addEventListener("click", (e) => {
    const b = e.target.closest("[data-v]"); if (!b) return;
    state.reconView = b.dataset.v; render();
  });
}

// Zomato's "Payout Details" panel for one dining payout: sections with their lines, as Zomato names them
function payoutDetails(sections) {
  if (!sections?.length) return "";
  const colour = { add: "color:#12a150", deduct: "color:#e5484d" };
  const show = (type, v) => (v == null ? "—" : type === "TOTAL_TRANSACTIONS" || /_TRANSACTIONS$/.test(type) ? inr.format(v) : rupees(v));
  return `<div style="max-width:460px;margin-bottom:14px;border:1px solid #e5e9f0;border-radius:12px;padding:4px 16px"><h4 style="margin:10px 0">Payout details</h4>
    ${sections.map((s) => `<div style="border-top:1px solid #e5e9f0;padding:8px 0">
      <div style="display:flex;justify-content:space-between;gap:12px"><b>${esc(s.label)}</b><b style="${colour[s.tone] || ""}">${show(s.type, s.value)}</b></div>
      ${s.items.map((i) => `<div class="muted" style="display:flex;justify-content:space-between;gap:12px;margin-top:4px"><span>${esc(i.label)}</span><span>${show(i.type, i.value)}</span></div>`).join("")}</div>`).join("")}</div>`;
}

// One row per outlet and month from Zomato's consolidated dining report, in the columns of the brands' own payout sheets
function diningMonthlyHtml(m) {
  if (!m?.rows?.length) return "";
  const pct = (v) => (v == null ? "—" : `${v.toFixed(2)}%`);
  const month = (v) => new Date(`${v}T00:00:00`).toLocaleDateString("en-IN", { month: "short", year: "numeric" });
  const xlsx = new URL(`${API}/brands/${state.brandId}/dining/monthly/xlsx`, location.origin);
  Object.entries(filterParams()).forEach(([k, v]) => { if (v !== "" && v != null) xlsx.searchParams.set(k, v); });
  const cells = (r) => `<td class="num">${inr.format(r.bills)}</td><td class="num">${rupees(r.gross)}</td><td class="num">${rupees(r.discounts)}</td><td class="num">${pct(r.discount_pct)}</td>
    <td class="num">${rupees(r.net)}</td><td class="num">${rupees(r.ads_tax)}</td><td class="num">${rupees(r.ads)}</td><td class="num">${pct(r.ads_pct)}</td>
    <td class="num">${rupees(r.commission)}</td><td class="num">${rupees(r.tax_on_commission)}</td><td class="num"><b>${rupees(r.bank_credit)}</b></td>
    <td class="num">${pct(r.net_payout_pct)}</td><td class="num">${pct(r.gross_payout_pct)}</td>`;
  return `<div class="card" style="margin-bottom:16px"><div class="card-head"><h3>By month</h3>
      <small class="muted">from Zomato’s consolidated dining report, by bill date${m.updated ? ` · read ${shortDate(m.updated)}` : ""}</small>
      <a class="btn light" style="margin-left:auto" href="${xlsx}">Download Excel</a></div>
    <div class="table-wrap"><table class="ov-table"><thead><tr><th>Subzone</th><th>Month</th><th>Platform</th><th class="num">Bills</th><th class="num">Gross sales</th><th class="num">Discounts</th><th class="num">Discount %</th>
      <th class="num">Net sales (gross − discount)</th><th class="num">Ads + tax</th><th class="num">Ads</th><th class="num">Ads % of net</th><th class="num">Commission</th><th class="num">Tax on comm.</th>
      <th class="num">Bank credit</th><th class="num">Payout % of net</th><th class="num">Payout % of gross</th></tr></thead><tbody>
      ${m.rows.map((r) => `<tr><td><b>${esc(r.outlet)}</b>${r.res_id ? `<br><small class="muted">${esc(r.res_id)}</small>` : ""}</td><td>${month(r.month)}</td><td>${esc(r.platform)}</td>${cells(r)}</tr>`).join("")}
      <tr class="an-net"><td colspan="3"><b>Total</b></td>${cells(m.total)}</tr></tbody></table></div>
    <p class="muted" style="margin:8px 0 0;font-size:12.5px">Net sales is the bill less Zomato’s instant discount, which commission is charged on. Ads are the month’s ad charges less ad credits; “Ads” is that without the 18% GST. Bank credit is what the bills earned after commission and its tax, less the ads. Zomato’s “advance reverse” lines are left out: they only take back money it paid on the same bills in advance.</p></div>`;
}

async function renderDiningPayouts(page) {
  const [d, monthly] = await Promise.all([
    api(`/brands/${state.brandId}/dining/cycles`, filterParams()),
    api(`/brands/${state.brandId}/dining/monthly`, filterParams()).catch(() => null),
  ]);
  const s = d.summary;
  const label = { PAID: "Paid", "CARRIED FORWARD": "Carried forward" };
  const day = (v) => (v ? shortDate(v) : "");
  const red = (v) => (v < 0 ? "color:#e5484d" : "");
  const tile = (name, value, note) => `<div class="card kpi"><span class="kpi-label">${name}</span><div class="kpi-value" style="${red(value)}">${rupees(value)}</div><span class="muted">${note}</span></div>`;
  page.innerHTML = `${reconToggleHtml()}
    <div class="grid cols-3" style="margin-bottom:20px">
      ${tile("Billed (dining)", s.bill, `${inr.format(s.orders)} orders in ${plural(s.cycles, "payout")}`)}
      ${tile("Zomato commission", s.commission, "including tax")}
      ${tile("Earned on orders", s.net, "bill less discounts and commission")}
      ${tile("Ads", s.ads, "added or deducted on payouts")}
      ${tile("Other additions & deductions", s.other, s.advance_reversed ? `${rupees(s.advance_reversed)} of it is advance reversed` : "as Zomato lists them")}
      ${tile("Paid out on payouts", s.payout, s.advance_reversed ? "does not include money paid earlier as advance" : "payout amounts")}
    </div>
    ${s.incomplete ? `<p class="muted" style="margin:0 0 16px">${plural(s.incomplete, "payout")} did not add up exactly; marked “check” below.</p>` : ""}
    ${diningMonthlyHtml(monthly)}
    <div class="card" style="margin-bottom:16px"><div class="card-head"><h3>By outlet</h3><small class="muted">by payout date</small></div>
      <div class="table-wrap"><table class="ov-table"><thead><tr><th>Outlet</th><th class="num">Payouts</th><th class="num">Orders</th><th class="num">Billed</th><th class="num">Commission</th><th class="num">Earned</th><th class="num">Ads</th><th class="num">Other</th><th class="num">Paid out</th></tr></thead><tbody>
      ${d.outlets.map((o) => `<tr><td><b>${esc(o.name)}</b></td><td class="num">${inr.format(o.cycles)}</td><td class="num">${inr.format(o.orders)}</td><td class="num">${rupees(o.bill)}</td><td class="num">${rupees(o.commission)}</td><td class="num">${rupees(o.net)}</td><td class="num">${rupees(o.ads)}</td><td class="num">${rupees(o.other)}</td><td class="num">${rupees(o.payout)}</td></tr>`).join("") || '<tr><td colspan="9" class="muted">No dining payouts in these dates.</td></tr>'}</tbody></table></div></div>
    <div class="card"><div class="card-head"><h3>Payouts</h3><small class="muted">click a payout to see its orders and lines${s.cycles > d.cycles.length ? ` · newest ${d.cycles.length} of ${inr.format(s.cycles)}` : ""}</small></div>
      <div class="table-wrap"><table class="ov-table"><thead><tr><th>Paid on</th><th>Outlet</th><th>For</th><th>Status</th><th class="num">Orders</th><th class="num">Gross</th><th class="num">Ads</th><th class="num">Other</th><th class="num">Payout</th><th>Reference (UTR)</th></tr></thead><tbody>
      ${d.cycles.map((c) => `<tr class="dp-row" data-cycle="${esc(c.id)}" style="cursor:pointer"><td><b>${day(c.payout_date)}</b></td><td>${esc(c.outlet)}</td><td class="muted">${day(c.start)}${c.end && c.end !== c.start ? ` – ${day(c.end)}` : ""}</td>
        <td><small>${esc(label[c.status] || c.status)}${c.complete ? "" : ' · <span style="color:#e5484d">check</span>'}</small></td><td class="num">${inr.format(c.orders)}</td><td class="num">${rupees(c.gross)}</td><td class="num">${rupees(c.ads)}</td><td class="num">${rupees(c.other)}</td><td class="num">${rupees(c.payout)}</td><td><code>${esc(c.utr || "—")}</code></td></tr>`).join("")}</tbody></table></div></div>`;
  bindReconToggle(page);
  page.onclick = async (e) => {  // click a payout to open what is in it (assigned, so renders never stack handlers)
    const row = e.target.closest(".dp-row"); if (!row) return;
    const open = row.nextElementSibling;
    if (open?.classList.contains("dp-open")) { open.remove(); return; }
    const cell = document.createElement("tr"); cell.className = "dp-open";
    cell.innerHTML = `<td colspan="10"><small class="muted">Loading…</small></td>`; row.after(cell);
    try {
      const r = await api(`/brands/${state.brandId}/dining/cycles`, { ...filterParams(), cycle: row.dataset.cycle });
      const shown = (list, total) => (total > list.length ? `<small class="muted">showing ${list.length} of ${inr.format(total)}</small>` : "");
      const lines = r.lines.length ? `<div style="overflow:auto;max-height:300px;margin-bottom:10px"><table class="ov-table"><thead><tr><th>Line</th><th>Date</th><th>Order</th><th>Campaign / detail</th><th class="num">Amount</th></tr></thead><tbody>
        ${r.lines.map((l) => `<tr><td><small>${l.section === "ads" ? "Ads" : "Other"} · ${l.kind === "ADDITION" ? "credit" : "deduction"}</small></td><td class="muted">${day(l.date)}</td><td><code>${esc(l.order)}</code></td><td><small>${esc(l.details || l.campaign || "—")}</small></td><td class="num">${rupees(l.amount)}</td></tr>`).join("")}</tbody></table></div>${shown(r.lines, r.line_count)}` : "";
      cell.firstElementChild.innerHTML = `${payoutDetails(r.breakdown)}${lines}<div style="overflow:auto;max-height:420px"><table class="ov-table"><thead><tr><th>Transaction</th><th>Date</th><th>Type</th><th class="num">Bill</th><th class="num">Commissionable</th><th class="num">Commission</th><th class="num">Earned</th></tr></thead><tbody>
        ${r.orders.map((t) => `<tr><td><code>${esc(t.id)}</code></td><td class="muted">${day(t.date)}</td><td><small>${esc(t.type)}</small></td><td class="num">${rupees(t.bill)}</td><td class="num">${rupees(t.commissionable)}</td><td class="num">${rupees(t.commission)}</td><td class="num">${rupees(t.net)}</td></tr>`).join("")}</tbody></table></div>${shown(r.orders, r.order_count)}`;
    } catch (err) { cell.firstElementChild.innerHTML = `<small class="muted">${esc(userMessage(err))}</small>`; }
  };
}

// Zomato's own figure for a calendar month (counted by order date, as its Payouts page does), as the collector last read it
function zomatoMonthHtml(z) {
  if (!z) return "";
  if (!z.full_month) return `<p class="muted" style="margin:0 0 10px;font-size:12.5px">Pick one whole month (1st to last day) to see Zomato’s own net payout for it. The totals above count whole payout cycles ending in your dates.</p>`;
  const month = new Date(`${z.month}T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  if (!z.have) return `<p class="muted" style="margin:0 0 10px;font-size:12.5px">Zomato’s own figure for ${esc(month)} hasn’t been collected yet.</p>`;
  const asOf = new Date(z.as_of).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
  const partial = z.missing.length ? `<p style="margin:6px 0 0;color:var(--red);font-size:12.5px">Partial: ${z.have} of ${plural(z.outlets, "outlet")}. No figure for ${esc(z.missing.slice(0, 6).join(", "))}${z.missing.length > 6 ? ` and ${z.missing.length - 6} more` : ""}.</p>` : "";
  return `<details class="card" style="margin-bottom:10px"><summary style="cursor:pointer"><b>Zomato net payout, ${esc(month)}: ${rupees(z.net_payout)}</b> · ${inr.format(z.orders)} orders
      <span class="muted">· by order date up to ${shortDate(z.through)}, as of ${esc(asOf)}${z.final ? "" : " · Zomato can still change it"}</span></summary>
    <table class="payout-statement" style="max-width:520px;margin-top:10px"><tbody>${z.sections.filter((s) => !/total orders|estimated net payout|food delivery earnings/i.test(s.label)).map((s) => `<tr class="section"><td>${esc(s.label)}</td><td>${rupees(s.value)}</td></tr>
      ${s.items.map((i) => `<tr><td class="muted">${esc(i.label)}</td><td class="muted">${rupees(i.value)}</td></tr>`).join("")}`).join("")}</tbody></table></details>${partial}`;
}

// the list filters last only while you stay on the page: left on, they hide payouts the next time
function clearPayoutFilters() { Object.assign(payoutFilters, { status: "", q: "", issue: "", open: null }); }

// ---------- one client's brands side by side ("Brands together"), one row each and a total ----------
const brandPay = { client: null, on: false, off: new Set(), app: "", view: "totals" };  // off: brands unticked, kept while the same client is open
const clientBrands = () => { const id = state.config?.brand?.client_id; return id == null ? [] : (state.brands || []).filter((b) => b.client_id === id); };
function brandsTogether() {
  const id = state.config?.brand?.client_id;
  if (brandPay.client !== id) Object.assign(brandPay, { client: id, on: false, off: new Set(), app: "" });
  return brandPay.on && clientBrands().length > 1;
}
function brandsBarHtml() {
  const n = clientBrands().length;
  if (n < 2) return "";
  const on = brandsTogether();
  return `<div class="bp-bar"><div class="segmented" id="bpMode"><button type="button" data-together="" class="${on ? "" : "active"}">${esc(state.config.brand.name)}</button><button type="button" data-together="1" class="${on ? "active" : ""}">Brands together (${n})</button></div></div>`;
}
function bindBrandsBar(page) {
  page.querySelector("#bpMode")?.addEventListener("click", (e) => {
    const b = e.target.closest("[data-together]");
    if (!b || Boolean(b.dataset.together) === brandPay.on) return;
    brandPay.on = Boolean(b.dataset.together); render();
  });
}

async function renderBrandPayouts(page) {
  const brands = clientBrands(), picked = brands.filter((b) => !brandPay.off.has(b.id));
  const params = { ...range(), platform: state.platform, brands: picked.length === brands.length ? "" : picked.map((b) => b.id).join(",") };
  const path = `/clients/${state.config.brand.client_id}/payouts/brands`;
  const d = picked.length ? await api(path, params) : null;
  if (d && !d.apps.includes(brandPay.app)) brandPay.app = "";
  const xlsx = new URL(`${API}${path}/xlsx`, location.origin);
  Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) xlsx.searchParams.set(k, v); });
  const fig = (r) => (brandPay.app ? r.apps[brandPay.app] : r);
  const cells = (f) => (f.payouts ? `<td class="num">${inr.format(f.payouts)}<br><span class="muted">${plural(f.outlets, "outlet")}</span></td><td class="num">${inr.format(f.orders)}</td>
      <td class="num">${rupees(f.sales)}</td><td class="num">${rupees(f.deductions)}${f.deductions_pct == null ? "" : `<br><span class="muted">${f.deductions_pct.toFixed(2)}%</span>`}</td>
      <td class="num"><b>${rupees(f.payout)}</b></td><td class="num">${rupees(f.paid)}</td><td class="num">${rupees(f.to_be_paid)}</td><td class="num">${f.to_check ? `<span class="bad-text">${inr.format(f.to_check)}</span>` : "0"}</td>`
    : `<td colspan="8" class="muted">No payouts end within these dates</td>`);
  const noSales = d ? fig(d.total).no_sales : 0;
  // statement view: every ticked brand's own Statement view, one below another
  const inFull = brandPay.view === "statements";
  const stmtParams = { ...range(), platform: state.platform || brandPay.app };
  const sheets = d && inFull ? await Promise.all(d.rows.map(async (r) => {
    try { return { ...r, groups: (await api(`/brands/${r.id}/payouts/statements`, { ...stmtParams, ...(payoutFilters.hyperpure ? {} : { hyperpure: 0 }) })).groups }; }
    catch (e) { return { ...r, groups: [], error: userMessage(e) }; }
  })) : null;
  const sheetTotal = (x) => { const t = x.groups.map(stmtTotals); return `${plural(x.groups.length, "statement")} · ${plural(t.reduce((n, y) => n + y.n, 0), "payout")} · Net payout <b>${rupees(t.reduce((n, y) => n + paise(y.net), 0) / 100)}</b>`; };
  page.innerHTML = `${brandsBarHtml()}
    <div class="card">
      <div class="toolbar">
        <label class="payout-date">From <input id="bpFrom" type="date" value="${range().start}" max="${isoDate(new Date())}"></label>
        <label class="payout-date">To <input id="bpTo" type="date" value="${range().end}" max="${isoDate(new Date())}"></label>
        ${d?.apps.length > 1 ? `<div class="segmented" id="bpApp">${[["", "Both"], ...d.apps.map((a) => [a, a === "swiggy" ? "Swiggy" : "Zomato"])].map(([v, l]) => `<button type="button" data-app="${v}" class="${brandPay.app === v ? "active" : ""}">${l}</button>`).join("")}</div>` : ""}
        ${d ? `<div class="segmented" id="bpView">${[["totals", "Totals"], ["statements", "Statement view"]].map(([v, l]) => `<button type="button" data-bpview="${v}" class="${brandPay.view === v ? "active" : ""}">${l}</button>`).join("")}</div>` : ""}
        ${sheets?.some((x) => x.groups.some((g) => g.hyperpure)) ? `<label class="check hyper-check" title="Untick to see Zomato payouts as if the Hyperpure purchases had not been taken out of them. The exports follow this too."><input id="bpHyper" type="checkbox" ${payoutFilters.hyperpure ? "checked" : ""}> Deduct Hyperpure</label>` : ""}
        ${d && !inFull ? `<a class="btn blue" id="bpXlsx" href="${esc(xlsx.pathname + xlsx.search)}" download>Export Excel</a>` : ""}
        ${sheets?.some((x) => x.groups.length) ? '<span class="btn-row"><button type="button" class="btn blue" data-bpbook="book" title="One Excel of every ticked brand: a summary, then a sheet per outlet">Export Book</button><button type="button" class="btn light" data-bpbook="book/pdf" title="One PDF of every ticked brand">Export PDF</button></span>' : ""}
      </div>
      <div class="bp-picks"><span class="muted">Brands</span>${brands.map((b) => `<label class="check"><input type="checkbox" data-bp="${b.id}" ${brandPay.off.has(b.id) ? "" : "checked"}> ${esc(b.name)}</label>`).join("")}
        <button type="button" class="linkish" id="bpAll">${brandPay.off.size ? "Tick all" : "Untick all"}</button></div>
      ${sheets ? `${stmtBasisBar()}${sheets.map((x, i) => `<details class="bp-brand" data-sheet="${i}" open><summary><span class="bp-name">${esc(x.name)}</span><span class="muted" data-sheet-total>${x.groups.length ? sheetTotal(x) : ""}</span></summary>
          ${x.error ? `<p class="bad-text">${esc(x.error)}</p>` : x.groups.length ? renderStatementBlocks(x.groups, false) : '<p class="muted">No payouts end within these dates</p>'}</details>`).join("")}`
      : d ? `<div class="table-wrap"><table class="ov-table bp-table"><thead><tr><th>Brand</th><th class="num">Payouts</th><th class="num">Orders</th><th class="num">Net sales</th><th class="num">Deductions</th><th class="num">Net payout</th><th class="num">Paid</th><th class="num">To be paid</th><th class="num">To check</th></tr></thead>
        <tbody>${d.rows.map((r) => `<tr><td><button type="button" class="linkish" data-open-brand="${r.id}" title="Open this brand's payouts">${esc(r.name)}</button></td>${cells(fig(r))}</tr>`).join("")}</tbody>
        <tfoot><tr class="bp-total"><td>Total<br><span class="muted">${plural(d.rows.length, "brand")}</span></td>${cells(fig(d.total))}</tr></tfoot></table></div>
      <p class="muted" style="margin:10px 0 0">Payout cycles ending within your dates, all outlets of each brand. Deductions are everything between net sales and the payout: fees, taxes, ads, Hyperpure and adjustments.${noSales ? ` ${plural(noSales, "payout")} without a sales line on the statement ${noSales === 1 ? "is" : "are"} in Net payout but not in Net sales or Deductions.` : ""}</p>`
      : '<div class="empty-state"><h3>No brand ticked</h3><p>Tick at least one brand above.</p></div>'}
    </div>`;
  bindBrandsBar(page);
  const again = () => renderBrandPayouts(page).then(() => addReconToggle(page)).catch((e) => toast(userMessage(e)));
  const pickDates = () => {
    const start = $("#bpFrom").value, end = $("#bpTo").value;
    if (!start || !end) return;
    if (start > end) return toast("The start date is after the end date");
    applyCustomRange(start, end);
  };
  $("#bpFrom").addEventListener("change", pickDates);
  $("#bpTo").addEventListener("change", pickDates);
  $("#bpView")?.addEventListener("click", (e) => { const b = e.target.closest("[data-bpview]"); if (b && b.dataset.bpview !== brandPay.view) { brandPay.view = b.dataset.bpview; again(); } });
  $("#bpHyper")?.addEventListener("change", (e) => { payoutFilters.hyperpure = e.target.checked; e.target.disabled = true; again(); });
  if (sheets) page.querySelectorAll("[data-abasis]").forEach((b) => b.addEventListener("click", () => { payoutFilters.basis = b.dataset.abasis; again(); }));
  page.querySelectorAll("[data-sheet]").forEach((box) => {
    const x = sheets[Number(box.dataset.sheet)];
    wireStatementBlocks(box, x.groups);
    box.addEventListener("change", (e) => { if (e.target.dataset.cycle) box.querySelector("[data-sheet-total]").innerHTML = sheetTotal(x); });
  });
  // one file of every ticked brand, without the payouts unticked in their statements
  page.querySelectorAll("[data-bpbook]").forEach((b) => b.addEventListener("click", () => {
    const all = sheets.flatMap((x) => x.groups.flatMap((g) => g.cycles.map((c) => ({ id: c.id, off: stmtSel.get(stmtKey(g))?.has(c.id) })))), skip = all.filter((c) => c.off).map((c) => c.id);
    if (skip.length === all.length) return toast("Tick at least one payout cycle first");
    const url = new URL(`${API}${path}/${b.dataset.bpbook}`, location.origin);
    Object.entries({ ...params, ...stmtParams, skip: skip.join(","), hyperpure: payoutFilters.hyperpure ? "" : "0", basis: payoutFilters.basis }).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
    downloadFile(b, url);
  }));
  $("#bpApp")?.addEventListener("click", (e) => { const b = e.target.closest("[data-app]"); if (b) { brandPay.app = b.dataset.app; again(); } });
  page.querySelectorAll("[data-bp]").forEach((x) => x.addEventListener("change", () => { brandPay.off[x.checked ? "delete" : "add"](Number(x.dataset.bp)); again(); }));
  $("#bpAll").addEventListener("click", () => { if (brandPay.off.size) brandPay.off.clear(); else brands.forEach((b) => brandPay.off.add(b.id)); again(); });
  page.querySelectorAll("[data-open-brand]").forEach((b) => b.addEventListener("click", () => {
    brandPay.on = false;
    if (Number(b.dataset.openBrand) === Number(state.brandId)) return render();
    const sel = $("#brandSelect"); sel.value = b.dataset.openBrand; sel.dispatchEvent(new Event("change", { bubbles: true }));
  }));
}

// a brand's Statement view as an Excel book or PDF, with only the ticked payout cycles
function exportBook(btn, what, brandId, groups, params) {
  const url = new URL(`${API}/brands/${brandId}/payouts/${what}`, location.origin);
  Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
  const ticked = groups.flatMap((g) => g.cycles.filter((c) => !stmtSel.get(stmtKey(g))?.has(c.id)).map((c) => c.id));
  if (!ticked.length) return toast(groups.length ? "Tick at least one payout cycle first" : "There are no payouts to export for these filters");
  if (ticked.length < groups.reduce((n, g) => n + g.cycles.length, 0)) url.searchParams.set("cycles", ticked.join(","));
  if (!payoutFilters.hyperpure) url.searchParams.set("hyperpure", "0");
  url.searchParams.set("basis", payoutFilters.basis);
  return downloadFile(btn, url);
}

async function renderReconciliation(page) {
  const listParams = filterParams({ status: payoutFilters.status, q: payoutFilters.q, issue: payoutFilters.issue });
  const [summary, cycles, combined] = await Promise.all([
    api(`/brands/${state.brandId}/payouts/summary`, filterParams()),
    api(`/brands/${state.brandId}/payouts/cycles`, { ...listParams, limit: 200 }),
    api(`/brands/${state.brandId}/payouts/combined`, listParams).catch(() => null),
  ]);
  const statements = payoutFilters.view === "statements" ? await api(`/brands/${state.brandId}/payouts/statements`, { ...listParams, ...(payoutFilters.hyperpure ? {} : { hyperpure: 0 }) }) : null;
  const analytics = payoutFilters.view === "analytics" ? await api(`/brands/${state.brandId}/payouts/analytics`, { ...listParams, aplatform: payoutFilters.aPlatform, alayout: payoutFilters.aLayout }) : null;
  const analyticsXlsx = new URL(`${API}/brands/${state.brandId}/payouts/analytics/xlsx`, location.origin);
  Object.entries({ ...listParams, aplatform: analytics?.platform || "", alayout: analytics?.layout || "", basis: payoutFilters.basis }).forEach(([k, v]) => { if (v !== "" && v != null) analyticsXlsx.searchParams.set(k, v); });
  const exportUrl = new URL(`${API}/brands/${state.brandId}/payouts/export`, location.origin);
  Object.entries(listParams).forEach(([k, v]) => { if (v !== "" && v != null) exportUrl.searchParams.set(k, v); });
  const combinedXlsx = new URL(`${API}/brands/${state.brandId}/payouts/combined/xlsx`, location.origin);
  Object.entries({ ...listParams, basis: payoutFilters.basis }).forEach(([k, v]) => { if (v !== "" && v != null) combinedXlsx.searchParams.set(k, v); });
  // what is narrowing the list, said above it so an empty or short list is never a surprise
  const filtered = [
    payoutFilters.issue && `<b>${esc((summary.issues.find((i) => i.code === payoutFilters.issue) || {}).label || payoutFilters.issue)}</b>`,
    payoutFilters.status && `<b>${{ issues: "To check", paid: "Paid", to_be_paid: "To be paid" }[payoutFilters.status]}</b>`,
    payoutFilters.q && `search <b>“${esc(payoutFilters.q)}”</b>`,
  ].filter(Boolean);
  page.innerHTML = `${brandsBarHtml()}
    <div class="card rc-strip">
      <div class="rc-stat main ${summary.with_issues ? "bad" : ""}"><small>${summary.with_issues === 1 ? "Payout" : "Payouts"} to check</small><b>${inr.format(summary.with_issues)}</b><span>${inr.format(summary.reconciled)} of ${inr.format(summary.cycles)} checked</span></div>
      <div class="rc-stat"><small>Unexplained difference</small><b>${rupees(summary.discrepancy_total)}</b></div>
      <div class="rc-stat"><small>Paid in cycles</small><b>${rupees(summary.paid_total)}</b>${summary.zero_payouts ? `<span>${inr.format(summary.zero_payouts)} were ₹0 after ads and Hyperpure</span>` : ""}</div>
      <div class="rc-stat"><small>To be paid</small><b>${rupees(summary.to_be_paid_total)}</b><span>${inr.format(summary.to_be_paid_cycles)} payouts${summary.carried_forward_cycles ? ` · ${inr.format(summary.carried_forward_cycles)} carried forward` : ""}</span></div>
      <div class="rc-stat"><small>Commission take rate</small><b>${summary.take_rate == null ? "—" : `${summary.take_rate.toFixed(2)}%`}</b><span>${summary.commissionable_total ? `${rupees(summary.service_fee_total)} fee on ${rupees(summary.commissionable_total)} commissionable${summary.commissionable_gst_total ? ` · ${rupees(summary.commissionable_gst_total)} of it is customer GST` : ""}` : "service fee on checked orders"}</span></div>
    </div>
    ${zomatoMonthHtml(summary.zomato_month)}
    ${summary.new_lines?.length && state.me.is_staff ? `<details class="card new-lines" style="margin-bottom:12px"><summary><b>${plural(summary.new_lines.length, "new statement line")}</b> to review <span class="muted">· lines we haven't seen on a Zomato or Swiggy statement before, click to open</span></summary>
      <p class="muted" style="margin-top:10px">These appeared on Zomato or Swiggy payout statements for the first time. Until reviewed they count as deductions not tied to orders, and aren't counted as ad spend.</p>
      <table class="ov-table"><thead><tr><th>Platform</th><th>Line</th><th class="num">Payouts</th><th class="num">Total</th><th>Last seen</th><th></th></tr></thead><tbody>
      ${summary.new_lines.map((l) => `<tr><td>${l.platform === "swiggy" ? "Swiggy" : "Zomato"}</td><td><b>${esc(l.label)}</b><br><span class="muted">${esc(l.section)}</span></td>
        <td class="num">${inr.format(l.payouts)}</td><td class="num">${rupees(l.total)}</td><td class="muted">${shortDate(l.last_seen)}</td>
        <td>${state.me.is_staff ? `<span class="btn-row">${[["order", "Order charge"], ["ad", "Ad spend"], ["deduction", "Other deduction"]].map(([k, t]) =>
          `<button class="btn ${l.guess === k ? "blue" : "light"}" data-line="${l.id}" data-kind="${k}">${t}</button>`).join("")}</span>` : ""}</td></tr>`).join("")}
      </tbody></table></details>` : ""}
    ${summary.issues.length ? `<div class="rc-need"><span class="muted">Needs checking</span>${summary.issues.map((i) => { const on = payoutFilters.issue === i.code;
      return `<button type="button" class="rc-chip ${on ? "on" : ""}" data-payout-issue="${i.code}" title="${on ? "Click to clear" : "Show these payouts"}"><b>${inr.format(i.count)}</b> ${esc(i.label)}${on ? " ✕" : ""}</button>`; }).join("")}</div>` : ""}
    ${combined?.platforms.length ? `<details class="card payout-combined" id="combinedBox" style="margin-bottom:12px" ${payoutFilters.combinedOpen ? "open" : ""}>
      <summary class="rc-comb-sum"><div class="rc-comb-title"><b>Combined statement</b><span class="muted">${plural(combined.total.payouts, "payout")} · ${inr.format(combined.total.orders)} orders matching these filters</span></div>
        <div class="rc-comb-stats"><div><small>Net payout</small><b>${rupees(combined.total.net_payout)}</b></div><div class="paid"><small>Paid</small><b>${rupees(combined.total.paid)}</b></div><div class="due"><small>To be paid</small><b>${rupees(combined.total.to_be_paid)}</b></div></div>
        <span class="rc-comb-open"><span class="o1">Open details</span><span class="o2">Close details</span></span></summary>
      <div class="an-bar" style="margin:12px 16px 10px"><a class="btn light" href="${combinedXlsx}" download>Export Excel</a><button type="button" class="btn light" id="combinedPdf">Export PDF</button>
        <div class="segmented">${[["net", "% of net sales"], ["gross", "% of gross sales"]].map(([v, l]) => `<button type="button" data-abasis="${v}" class="${payoutFilters.basis === v ? "active" : ""}">${l}</button>`).join("")}</div>
        <span class="muted">${payoutFilters.basis === "gross" ? "Gross sales is before the restaurant's discounts." : "Net sales is after the restaurant's discounts."} The exports follow this.</span></div>
      <div class="payout-combined-grid">${combined.platforms.map((p) => `<div>
        <h4><span class="rc-plat ${p.platform === "swiggy" ? "swiggy" : "zomato"}">${p.platform === "swiggy" ? "Swiggy" : "Zomato"}</span> <span class="muted">· ${plural(p.payouts, "payout")} · ${plural(p.outlets, "outlet")} · ${inr.format(p.orders)} orders</span></h4>
        <table class="payout-statement"><tbody>${(() => { const pct = (v, of) => { const base = of[stmtBasis()]; return `<td class="pd-pct">${base ? `<span class="pct">${(100 * Math.abs(v) / base).toFixed(2)}%</span>` : ""}</td>`; };
          return p.sections.map((sec) => `${commRow(p.platform, sec.id, p.commissionable).replace("</tr>", "<td></td></tr>")}<tr class="section"><td>${esc(sec.label)}</td><td class="pc-amt">${rupees(sec.value)}</td>${pct(sec.value, sec)}</tr>
          ${sec.items.map((i) => `<tr><td class="muted">${esc(i.label)}</td><td class="muted pc-amt">${rupees(i.value)}</td>${pct(i.value, sec)}</tr>`).join("")}`).join("") + `<tr class="section total"><td>Net payout</td><td class="pc-amt">${rupees(p.net_payout)}</td>${pct(p.net_payout, p)}</tr>`; })()}</tbody></table></div>`).join("")}</div>
      <p class="muted" style="margin:8px 0 0">Adds up every payout matching the filters (dates, outlets, platform, status, search), the same ones the list and the CSV use. Zomato and Swiggy statements are laid out differently, so each is combined on its own.</p>
    </details>` : ""}
    <div class="card so-list">
      <div class="toolbar">
        <label class="payout-date">From <input id="payoutFrom" type="date" value="${range().start}" max="${isoDate(new Date())}"></label>
        <label class="payout-date">To <input id="payoutTo" type="date" value="${range().end}" max="${isoDate(new Date())}"></label>
        <input id="payoutSearch" type="search" placeholder="Search outlet or UTR…" value="${esc(payoutFilters.q)}">
        <div class="segmented" id="payoutView">${[["list", "List"], ["statements", "Statement view"], ["analytics", "Analytics"]].map(([v, l]) => `<button data-view="${v}" class="${payoutFilters.view === v ? "active" : ""}">${l}</button>`).join("")}</div>
        ${payoutFilters.view === "statements" ? '<button type="button" class="btn blue" data-book="book" title="Excel, one sheet per outlet">Export Book</button><button type="button" class="btn light" data-book="book/pdf">Export PDF</button>' : payoutFilters.view === "analytics" ? `<a class="btn blue" href="${analyticsXlsx}" download>Export Excel</a><button type="button" class="btn light" id="analyticsPdf">Export PDF</button><button type="button" class="btn light" id="payoutShare">${EX_ICON.wa} Share</button>` : `<a class="btn light" href="${exportUrl}" download>Export CSV</a><button type="button" class="btn light" id="payoutShare">${EX_ICON.wa} Share</button>`}
        <div class="segmented" id="payoutStatus">${[["", "All"], ["issues", "To check"], ["paid", "Paid"], ["to_be_paid", "To be paid"]]
          .map(([v, l]) => `<button data-v="${v}" class="${payoutFilters.status === v ? "active" : ""}">${l}</button>`).join("")}</div>
        ${statements?.groups.some((g) => g.hyperpure) ? `<label class="check hyper-check" title="Untick to see Zomato payouts as if the Hyperpure purchases had not been taken out of them. The exports follow this too."><input id="payoutHyper" type="checkbox" ${payoutFilters.hyperpure ? "checked" : ""}> Deduct Hyperpure</label>` : ""}
      </div>
      ${filtered.length ? `<div class="rc-filtered"><span>Showing only ${filtered.join(" · ")}</span><button type="button" class="btn light" id="payoutFilterClear">Show all payouts</button></div>` : ""}
      ${analytics ? renderAnalytics(analytics) : statements ? renderStatementBlocks(statements.groups) : cycles.results.length ? `<div class="table-wrap payout-table"><table>
        <thead><tr><th>Outlet</th><th>Cycle</th><th>Payout date</th><th>Status</th><th>UTR</th><th class="num">Orders</th><th class="num">Net payout</th><th>Check</th></tr></thead>
        <tbody>${cycles.results.map((c) => `<tr data-cycle="${c.id}" class="${String(payoutFilters.open) === String(c.id) ? "open" : ""} ${c.issues.some((i) => i !== "overdue") ? "rc-bad" : c.issues.includes("overdue") ? "rc-late" : ""}">
          <td><b>${esc(c.outlet)}</b><br><span class="rc-plat ${c.platform === "swiggy" ? "swiggy" : "zomato"}">${c.platform === "swiggy" ? "Swiggy" : "Zomato"}</span><span class="muted">${esc([c.city, c.res_id].filter(Boolean).join(" · "))}</span></td>
          <td>${cycleDates(c)}</td>
          <td class="muted">${c.payout_date ? dayLabel(c.payout_date) : "—"}</td>
          <td>${payoutStatusPill(c)}</td>
          <td><button class="payout-utr" data-open="${c.id}">${esc(c.utr || "View")}</button></td>
          <td class="num">${inr.format(c.order_count)}</td>
          <td class="num"><b>${rupees(c.net_payout)}</b></td>
          <td>${payoutCheckCell(c)}</td></tr>`).join("")}</tbody></table></div>
        ${cycles.total > cycles.results.length ? `<p class="muted" style="margin:10px 0 0">Showing ${inr.format(cycles.results.length)} of ${inr.format(cycles.total)}. Narrow the dates or search to see the rest.</p>` : ""}`
        : filtered.length ? `<div class="empty-state"><h3>No payouts match this filter</h3><p>Use “Show all payouts” above to clear it.</p></div>`
        : `<div class="empty-state"><h3>No payouts for these dates</h3><p>Pick other dates above. Payouts are collected once a day, for the recent dates the job covers.</p></div>`}
    </div>`;
  const pickDates = () => {
    const start = $("#payoutFrom").value, end = $("#payoutTo").value;
    if (!start || !end) return;
    if (start > end) return toast("The start date is after the end date");
    applyCustomRange(start, end);
  };
  bindBrandsBar(page);
  $("#payoutFrom").addEventListener("change", pickDates);
  $("#payoutTo").addEventListener("change", pickDates);
  let timer;
  $("#payoutSearch").addEventListener("input", (e) => {
    clearTimeout(timer);
    timer = setTimeout(() => { payoutFilters.q = e.target.value.trim(); renderReconciliation(page).then(() => { const s = $("#payoutSearch"); s.focus(); s.setSelectionRange(s.value.length, s.value.length); }); }, 300);
  });
  $("#payoutStatus").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    payoutFilters.status = b.dataset.v; renderReconciliation(page);
  });
  page.querySelectorAll("[data-line]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    try { await apiJSON(`/brands/${state.brandId}/payouts/line-types/${b.dataset.line}`, "POST", { kind: b.dataset.kind }); toast("Saved"); renderReconciliation(page); }
    catch (e) { toast(userMessage(e)); b.disabled = false; }
  }));
  page.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => { payoutFilters.view = b.dataset.view; renderReconciliation(page); }));
  if (statements) wireStatementBlocks(page, statements.groups);
  $("#combinedPdf")?.addEventListener("click", (e) => downloadFile(e.currentTarget, new URL(combinedXlsx.href.replace("/combined/xlsx", "/combined/pdf"))));
  $("#analyticsPdf")?.addEventListener("click", (e) => downloadFile(e.currentTarget, new URL(analyticsXlsx.href.replace("/analytics/xlsx", "/analytics/pdf"))));
  $("#payoutHyper")?.addEventListener("change", (e) => { payoutFilters.hyperpure = e.target.checked; e.target.disabled = true; renderReconciliation(page); });
  $("#combinedBox")?.addEventListener("toggle", (e) => { payoutFilters.combinedOpen = e.target.open; });
  page.querySelectorAll("[data-alayout]").forEach((b) => b.addEventListener("click", () => { payoutFilters.aLayout = b.dataset.alayout; analyticsOpen.clear(); renderReconciliation(page); }));
  page.querySelectorAll("[data-abasis]").forEach((b) => b.addEventListener("click", () => { payoutFilters.basis = b.dataset.abasis; renderReconciliation(page); }));
  page.querySelectorAll("[data-aplat]").forEach((b) => b.addEventListener("click", () => { payoutFilters.aPlatform = b.dataset.aplat; payoutFilters.aLayout = ""; analyticsOpen.clear(); renderReconciliation(page); }));
  page.querySelectorAll("[data-asec]").forEach((b) => b.addEventListener("click", () => { const k = b.dataset.asec; analyticsOpen.has(k) ? analyticsOpen.delete(k) : analyticsOpen.add(k); renderReconciliation(page); }));
  $("#aDetail")?.addEventListener("click", () => { payoutFilters.detail = !payoutFilters.detail; analyticsOpen.clear(); renderReconciliation(page); });
  $("#payoutShare")?.addEventListener("click", () => sharePayouts(payoutFilters.view === "analytics"
    ? { ...listParams, view: "analytics", aplatform: analytics?.platform, alayout: analytics?.layout, basis: payoutFilters.basis }
    : listParams));
  page.querySelectorAll("[data-book]").forEach((b) => b.addEventListener("click", () => exportBook(b, b.dataset.book, state.brandId, statements.groups, listParams)));
  page.querySelectorAll("[data-payout-issue]").forEach((b) => b.addEventListener("click", () => {
    payoutFilters.issue = payoutFilters.issue === b.dataset.payoutIssue ? "" : b.dataset.payoutIssue;
    if (payoutFilters.issue) payoutFilters.status = "";
    renderReconciliation(page).then(() => $(".payout-table, .so-list")?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }));
  $("#payoutFilterClear")?.addEventListener("click", () => { clearPayoutFilters(); renderReconciliation(page); });
  page.querySelectorAll("[data-open]").forEach((b) => b.addEventListener("click", () => togglePayoutDetail(b.closest("tr"), Number(b.dataset.open))));
}

// The listed payouts as a PDF behind a 7-day link. The send buttons are real links shown once the PDF is ready, so no browser blocks them as pop-ups.
async function sharePayouts(params) {
  document.querySelector(".link-modal")?.remove();
  const m = document.createElement("div");
  m.className = "link-modal";
  m.innerHTML = `<div class="card link-box" style="width:min(520px,100%)"><div class="card-head"><h3>Share these payouts</h3><button class="btn light" data-close>Close</button></div><div id="shareBody"><p class="muted">Making the PDF…</p></div></div>`;
  document.body.appendChild(m);
  m.addEventListener("click", (e) => { if (e.target === m || e.target.closest("[data-close]")) m.remove(); });
  const body = m.querySelector("#shareBody");
  try {
    const url = new URL(`${API}/brands/${state.brandId}/payouts/share`, location.origin);
    Object.entries(params).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
    const res = await apiFetch(url, { method: "POST" });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) throw userError(d.detail || "The PDF couldn't be made right now. Please try again in a moment.");
    const link = location.origin + d.path, msg = `${d.title}\n${link}`;
    const file = new File([await (await fetch(d.path)).blob()], d.name, { type: "application/pdf" });
    const canAttach = navigator.canShare?.({ files: [file] });
    body.innerHTML = `<p style="margin-top:0"><b>${esc(d.title)}</b><br><span class="muted">${plural(d.payouts, "payout")} · no UTR numbers or checks included</span></p>
      <div class="btn-row" style="flex-wrap:wrap">
        <a class="btn blue" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(msg)}">${EX_ICON.wa} WhatsApp</a>
        <a class="btn light" href="mailto:?subject=${encodeURIComponent(d.title)}&body=${encodeURIComponent(msg)}">${EX_ICON.mail} Email</a>
        <button type="button" class="btn light" id="shareCopy">Copy link</button>
        <a class="btn light" target="_blank" rel="noopener" href="${esc(d.path)}">Open PDF</a>
        ${canAttach ? `<button type="button" class="btn light" id="shareFile">${EX_ICON.more} Send the file</button>` : ""}
      </div>
      <p class="muted" style="margin-bottom:0">The link works for ${d.expires_days} days and needs no login, so anyone it is forwarded to can open it.</p>`;
    body.querySelector("#shareCopy").addEventListener("click", () => navigator.clipboard.writeText(link).then(() => toast("Link copied"), () => toast("Couldn't copy: use Open PDF and copy the address")));
    body.querySelector("#shareFile")?.addEventListener("click", () => navigator.share({ files: [file], title: d.title, text: d.title }).catch((err) => { if (err.name !== "AbortError") toast("Couldn't open the share sheet"); }));
  } catch (err) { body.innerHTML = `<p class="login-error">${esc(userMessage(err))}</p>`; }
}

// each statement line as a share of the net order value, like Zomato's own payout analytics (deductions shown as positive shares)
// Zomato: the commissionable value (what the service fee is charged on), shown as a line just above Service Fee (C)
const commRow = (platform, secId, v) => (platform === "zomato" && secId === "service_fee" && v ? `<tr class="comm-row"><td class="muted"><i>Commissionable value</i> <small>(service fee is charged on this)</small></td><td class="muted"><i>${rupees(v)}</i></td></tr>` : "");
// one payout: what the commissionable value is made of. When some of it is customer GST (Zomato does this for a few outlets) the GST row is highlighted with the fee it costs.
function commBreakup(d, secId) {
  const b = d.commissionable_breakup;
  if (d.platform !== "zomato" || secId !== "service_fee" || !b || !b.total) return "";
  if (!b.gst) return commRow("zomato", secId, b.total);
  const row = (label, v, cls = "muted") => `<tr class="comm-row"><td class="${cls}"><i>${label}</i></td><td class="${cls}"><i>${rupees(v)}</i></td></tr>`;
  return row("Commissionable value: items after restaurant discounts", b.items) + row("Commissionable value: packaging", b.packaging)
    + row("Commissionable value: customer GST <small>(Zomato charges its fee on this too)</small>", b.gst, "payout-culprit")
    + (b.other ? row("Commissionable value: other", b.other) : "")
    + row("Commissionable value (total)", b.total) + row(`Service fee charged on the GST part`, b.fee_on_gst, "payout-culprit");
}
// one payout's statement: each line's share of net or gross sales, in a column of its own so the amounts stay lined up
const pdBase = (d) => (payoutFilters.basis === "gross" ? d.gross_base : d.net_base);
const pdShare = (v, d) => (Number(v) && pdBase(d) ? `${(100 * Math.abs(Number(v)) / pdBase(d)).toFixed(1)}%` : "");
const pdPct = (v, d) => `<td class="pd-pct"><span class="pct" data-share="${Number(v) || 0}">${pdShare(v, d)}</span></td>`;
const pdNote = (d) => (payoutFilters.basis === "gross" ? `Gross sales ${rupees(d.gross_base)}: before the restaurant's discounts` : `Net sales ${rupees(d.net_base)}: after the restaurant's discounts`);

// ---------- alert settings: who gets WhatsApp / email alerts, for which outlets and alert types ----------
async function renderAlertSettings(page, clientId) {
  const d = await api(`/clients/${clientId}/alert-recipients`);
  const base = `/clients/${clientId}/alert-recipients`;
  const scopeText = (r) => r.outlet_ids.length ? plural(r.outlet_ids.length, "outlet") : r.brand_ids.length
    ? d.brands.filter((b) => r.brand_ids.includes(b.id)).map((b) => b.name).join(", ") : "All outlets";
  const card = (r) => `<div class="card al-card" data-r="${r.id ?? "new"}">
    <div class="al-row">
      <select name="channel"><option value="whatsapp" ${r.channel === "whatsapp" ? "selected" : ""}>WhatsApp</option><option value="email" ${r.channel === "email" ? "selected" : ""}>Email</option></select>
      <input name="address" placeholder="${r.channel === "email" ? "ops@brand.com" : "919876543210"}" value="${esc(r.address)}">
      <input name="name" placeholder="Name (e.g. Ops team)" value="${esc(r.name)}">
      <label class="al-active"><input type="checkbox" name="is_active" ${r.is_active ? "checked" : ""}> Active</label>
    </div>
    <div class="al-toggles">${d.toggles.map((t) => `<label><input type="checkbox" name="${t.key}" ${r[t.key] ? "checked" : ""}> ${esc(t.label)}</label>`).join("")}</div>
    <div class="al-row">
      <span class="muted">For:</span>
      <select name="scope"><option value="all" ${!r.brand_ids.length && !r.outlet_ids.length ? "selected" : ""}>All outlets</option>
        <option value="brands" ${r.brand_ids.length && !r.outlet_ids.length ? "selected" : ""}>Chosen brands</option>
        <option value="outlets" ${r.outlet_ids.length ? "selected" : ""}>Chosen outlets</option></select>
      <span class="muted al-scope-text">${esc(scopeText(r))}</span>
      <span class="muted" style="margin-left:auto">Quiet hours</span><input type="time" name="quiet_start" value="${r.quiet_start}"> to <input type="time" name="quiet_end" value="${r.quiet_end}">
    </div>
    <div class="al-pick" data-pick="brands" ${r.brand_ids.length && !r.outlet_ids.length ? "" : "hidden"}>${d.brands.map((b) => `<label><input type="checkbox" data-brand="${b.id}" ${r.brand_ids.includes(b.id) ? "checked" : ""}> ${esc(b.name)}</label>`).join("")}</div>
    <div class="al-pick" data-pick="outlets" ${r.outlet_ids.length ? "" : "hidden"}><input type="search" class="al-search" placeholder="Search outlets…">
      <div class="al-outlets">${d.outlets.map((o) => `<label data-q="${esc((o.name + " " + (o.city || "")).toLowerCase())}"><input type="checkbox" data-outlet="${o.id}" ${r.outlet_ids.includes(o.id) ? "checked" : ""}> ${esc(o.name)} <span class="muted">${esc(o.city || "")}</span></label>`).join("")}</div></div>
    <div class="btn-row"><button class="btn blue" data-save>${r.id ? "Save" : "Add recipient"}</button>
      ${r.id ? '<button class="btn light" data-test>Send test</button><button class="btn light" data-del>Remove</button>' : '<button class="btn light" data-cancel>Cancel</button>'}<span class="login-error" data-err></span></div>
  </div>`;
  const blank = { id: null, name: "", channel: "whatsapp", address: "", is_active: true, brand_ids: [], outlet_ids: [], quiet_start: "", quiet_end: "",
    ...Object.fromEntries(d.toggles.map((t) => [t.key, true])) };
  page.innerHTML = `<div class="page-head"><h2>Alerts settings</h2><p class="muted">Who gets WhatsApp or email alerts, for which outlets, and which alerts. Messages are grouped (one per alert type per check), and nothing is sent during a person's quiet hours.</p></div>
    <div id="alList">${d.recipients.map(card).join("") || '<div class="card empty-state"><h3>No one gets alerts yet</h3><p>Add a WhatsApp number or email below.</p></div>'}</div>
    <button class="btn blue" id="alAdd" style="margin:6px 0 18px">+ Add recipient</button>
    <div class="card"><div class="card-head"><h3>Recent alerts</h3></div>
      ${d.log.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>When</th><th>To</th><th>Alert</th><th>Message</th><th>Status</th></tr></thead><tbody>
        ${d.log.map((l) => `<tr><td class="muted">${timeAgo(l.at)}</td><td>${esc(l.to)}</td><td>${esc(l.kind)}</td><td>${esc(l.summary)}</td>
          <td>${l.status === "sent" ? '<span class="status replied">sent</span>' : `<span class="status pending" title="${esc(l.error)}">failed</span>`}</td></tr>`).join("")}</tbody></table></div>`
        : '<p class="muted">No alerts sent yet.</p>'}</div>`;
  const wire = (el) => {
    const pick = (name) => el.querySelector(`[data-pick="${name}"]`);
    el.querySelector('[name="scope"]').addEventListener("change", (e) => { pick("brands").hidden = e.target.value !== "brands"; pick("outlets").hidden = e.target.value !== "outlets"; });
    el.querySelector(".al-search")?.addEventListener("input", (e) => {
      const q = e.target.value.trim().toLowerCase();
      el.querySelectorAll(".al-outlets label").forEach((l) => { l.hidden = q && !l.dataset.q.includes(q); });
    });
    const id = el.dataset.r === "new" ? null : Number(el.dataset.r), err = el.querySelector("[data-err]");
    el.querySelector("[data-save]").addEventListener("click", async (e) => {
      const v = (n) => el.querySelector(`[name="${n}"]`), scope = v("scope").value;
      const body = { channel: v("channel").value, address: v("address").value, name: v("name").value, is_active: v("is_active").checked,
        quiet_start: v("quiet_start").value, quiet_end: v("quiet_end").value,
        brand_ids: scope === "brands" ? [...el.querySelectorAll("[data-brand]:checked")].map((c) => Number(c.dataset.brand)) : [],
        outlet_ids: scope === "outlets" ? [...el.querySelectorAll("[data-outlet]:checked")].map((c) => Number(c.dataset.outlet)) : [],
        ...Object.fromEntries(d.toggles.map((t) => [t.key, v(t.key).checked])) };
      if (scope !== "all" && !body.brand_ids.length && !body.outlet_ids.length) { err.textContent = `Tick at least one ${scope === "brands" ? "brand" : "outlet"}, or choose All outlets.`; return; }
      e.target.disabled = true;
      try { await apiJSON(id ? `${base}/${id}` : base, id ? "PUT" : "POST", body); toast("Saved"); renderAlertSettings(page, clientId); }
      catch (x) { err.textContent = userMessage(x); e.target.disabled = false; }
    });
    el.querySelector("[data-test]")?.addEventListener("click", async (e) => {
      e.target.disabled = true;
      try { await apiJSON(`${base}/${id}/test`, "POST", {}); toast("Test queued: the collector sends it on its next check, within about 5 minutes."); }
      catch (x) { err.textContent = userMessage(x); }
      e.target.disabled = false;
    });
    el.querySelector("[data-del]")?.addEventListener("click", async () => {
      if (!confirm("Remove this recipient? They stop getting alerts.")) return;
      try { await api(`${base}/${id}`, {}, { method: "DELETE" }); toast("Removed"); renderAlertSettings(page, clientId); } catch (x) { err.textContent = userMessage(x); }
    });
    el.querySelector("[data-cancel]")?.addEventListener("click", () => el.remove());
  };
  page.querySelectorAll(".al-card").forEach(wire);
  $("#alAdd").addEventListener("click", () => {
    if (page.querySelector('[data-r="new"]')) return;
    $("#alList").querySelector(".empty-state")?.remove();
    $("#alList").insertAdjacentHTML("beforeend", card(blank));
    wire(page.querySelector('[data-r="new"]'));
    page.querySelector('[data-r="new"] [name="address"]').focus();
  });
}

// ---------- staff: Zomato / Swiggy login sessions, stored encrypted in the database for every machine to use ----------
const SESSION_KINDS = {
  merchant: { zomato: "Paste a request to zomato.com copied as cURL from the logged-in merchant dashboard (it carries the cookies), or the cookie JSON.",
              swiggy: "Paste a request copied as cURL from the logged-in Swiggy partner app/dashboard (it carries access_token), or the session JSON." },
  merchant_app: { zomato: "Paste the merchant app's “Restaurant ratings” request copied as cURL (x-zomato-access-token)." },
  customer_app: { zomato: "Paste any request the Zomato customer app made to api.zomato.com, copied as cURL.",
                  swiggy: "Paste any request the Swiggy customer app made, copied as cURL." },
  district_app: { zomato: "Paste any request the District app made to api.edition.in (table booking, offers or slots), copied as cURL. It carries x-access-token." },
};

// the automatic "log in again" button: queued here, run by the collector worker on the Windows server
const fmtClock = (x) => new Date(x).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
function sessionHealth(a) {
  if (a.expired_at) return `<span class="status sess-bad" title="${esc(a.expired_reason || "")}">Expired ${timeAgo(a.expired_at)}</span>`;
  return a.reads_from === "database" ? '<span class="status replied">OK</span>' : '<span class="muted">—</span>';
}
function loginButton(a) {
  const r = a.refresh;
  if (r && (r.status === "queued" || r.status === "running")) {
    const what = r.status === "queued" ? "Waiting for the collector…" : "Logging in…";
    return `<button class="btn light" disabled title="${esc(what)}">⏳ Refreshing…</button>
      <div class="sess-note">${esc(what)} Started by ${esc(r.requested_by)} at ${fmtClock(r.requested_at)}</div>`;
  }
  const last = !r ? "" : r.status === "done"
    ? `<div class="sess-note ok">✓ Logged in again ${timeAgo(r.finished_at)} by ${esc(r.worker || "collector")}</div>`
    : `<div class="sess-note bad">✕ Last try failed ${timeAgo(r.finished_at)}: ${esc(r.error || "unknown error")}</div>`;
  return `<button class="btn blue" data-login="${a.id}" data-label="${esc(`${a.platform} · ${a.label}`)}">Log in again</button>${last}`;
}

// the outlets a login can see, and a staff button to ask the collector to re-read them from Zomato / Swiggy
function syncCell(a) {
  const isActive = (x) => x && ["queued", "running"].includes(x.status);
  const active = [a.outlet_sync, a.refresh].find(isActive);
  const r = a.outlet_sync;
  const head = `<b>${inr.format(a.outlets || 0)}</b> outlet${a.outlets === 1 ? "" : "s"}${a.last_synced_at ? ` <span class="muted">· synced ${timeAgo(a.last_synced_at)}</span>` : ""}`;
  if (active) {
    const what = active.kind === "outlets" ? (active.status === "queued" ? "Waiting for the collector…" : "Reading outlets…") : "A login is in progress…";
    return `${head}<div><button class="btn light" disabled title="${esc(what)}">⏳ ${active.kind === "outlets" ? "Syncing…" : "Busy"}</button></div><div class="sess-note">${esc(what)}</div>`;
  }
  const last = !r ? "" : r.status === "done"
    ? `<div class="sess-note ok">✓ ${esc(r.result || "synced")} · ${timeAgo(r.finished_at)}</div>`
    : `<div class="sess-note bad">✕ Last sync failed ${timeAgo(r.finished_at)}: ${esc(r.error || "unknown error")}</div>`;
  return `${head}<div><button class="btn light" data-sync="${a.id}" data-label="${esc(`${a.platform} · ${a.label}`)}" title="Ask the collector which outlets this login can see and add the new ones to the catalog">Sync outlets</button></div>${last}`;
}

// staff only: which Zomato outlets (by res ID) get review replies sent to Zomato. No row = no replies are ever sent.
let replyServicePlatform = "zomato";
// ---------- Reports control: the evening sales report on WhatsApp, each number with its own brands (staff only) ----------
// what a number gets: every brand, one team's (plus any brands ticked), or only the brands ticked in a searchable list. read() gives what to save
function rcBrandPicker(el, brands, teams, all, team, ids) {
  const picked = new Set(ids);
  const groups = new Map();
  brands.forEach((b) => groups.set(b.client, [...(groups.get(b.client) || []), b]));
  const now = all ? "all" : team || "pick";
  el.innerHTML = `<label>What this number gets <select data-scope class="pf-metric">${[["pick", "Only the brands I pick"], ...teams.map((t) => [t.code, `${t.name} (${t.brands} brand${t.brands === 1 ? "" : "s"})`]), ["all", "All brands (Codeonto team only)"]].map(([k, l]) => `<option value="${k}" ${k === now ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
    <p class="muted" data-teamnote></p>
    <div data-some><input type="search" data-find placeholder="Find a brand or client…" aria-label="Find a brand or client">
      <div class="rc-brands">${[...groups].map(([client, list]) => `<div data-group><small class="muted">${esc(client)}</small>${list.map((b) =>
        `<label class="rc-check" data-text="${esc(`${b.name} ${client}`.toLowerCase())}"><input type="checkbox" value="${b.id}" ${picked.has(b.id) ? "checked" : ""}> ${esc(b.name)}</label>`).join("")}</div>`).join("")}</div>
      <small class="muted" data-count></small></div>`;
  const scope = el.querySelector("[data-scope]"), boxes = [...el.querySelectorAll(".rc-brands input")];
  const draw = () => {
    el.querySelector("[data-some]").hidden = scope.value === "all";
    const t = teams.find((x) => x.code === scope.value);
    el.querySelector("[data-teamnote]").textContent = !t ? "" : t.brands ? "Follows the Clients page: a client moved to or from this team is added or dropped by itself. Tick brands below only to add others."
      : "No client is in this team yet. Set each client's team on the Clients page first, or nothing is sent.";
    const names = boxes.filter((x) => x.checked).map((x) => x.parentElement.textContent.trim());
    el.querySelector("[data-count]").textContent = names.length ? `${names.length} picked: ${names.join(", ")}` : scope.value === "pick" ? "No brand picked yet" : "No extra brands";
  };
  el.addEventListener("change", draw);
  el.querySelector("[data-find]").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    el.querySelectorAll(".rc-brands label").forEach((l) => { l.hidden = !l.dataset.text.includes(q); });
    el.querySelectorAll("[data-group]").forEach((g) => { g.hidden = !g.querySelector("label:not([hidden])"); });
  });
  draw();
  return () => ({ all_brands: scope.value === "all", team: ["all", "pick"].includes(scope.value) ? "" : scope.value, brands: scope.value === "all" ? [] : boxes.filter((x) => x.checked).map((x) => Number(x.value)) });
}

async function renderReportsControl(page) {
  const d = await api("/staff/reports-control");
  const when = (v) => (v ? new Date(v).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true, timeZone: "Asia/Kolkata" }) : "");
  const inr = (n) => "₹" + Number(n || 0).toLocaleString("en-IN");
  const snap = (name, x, at) => x.read
    ? `<div class="rc-snap"><b>${name}</b><span>${inr(x.sales)} · ${x.orders.toLocaleString("en-IN")} orders · ${x.trading} of ${x.outlets} outlets trading</span><span class="muted">read ${when(x.taken_at)}${x.evening ? "" : " · <b>not the evening reading yet</b>"}${x.whole ? "" : ` · <b>only ${x.outlets} of ${x.expected} outlets were read, so this total is not sent</b>`}</span></div>`
    : `<div class="rc-snap"><b>${name}</b><span class="muted">Nothing read yet today. The collector task reads it at ${at}.</span></div>`;
  const teamOf = (p) => d.teams.find((t) => t.code === p.team) || { name: p.team, brands: 0 }, teamSize = (p) => (p.team ? teamOf(p).brands : 0);
  const card = (r) => `<div class="card rc-card" data-slug="${esc(r.slug)}" style="margin-bottom:14px">
      <div class="card-head"><h3>${esc(r.name)} <span class="pill ${r.is_active ? "good" : "muted"}">${r.is_active ? "On" : "Off"}</span></h3>
        <button class="btn ${r.is_active ? "light" : "blue"}" data-rc-toggle>${r.is_active ? "Switch off" : "Switch on"}</button></div>
      ${r.times ? `<p class="muted">A WhatsApp message with today's dining slots left and booked at lunch and dinner, and a link to a PDF with every outlet. Each number gets only its team or the brands picked for it. Booked is an estimate: the most slots seen for the day minus those left.</p>
      <div class="rc-row">${r.times.concat("").map((t) => `<label>Send at<input type="time" data-rc-slot value="${esc(t)}"></label>`).join("")}
        <button class="btn light" data-rc-save>Save times</button>
        <span class="muted">India time. Clear a time to drop it. Slots are read every 15 minutes: ${r.outlets_read} dining outlet${r.outlets_read === 1 ? "" : "s"} read in the last 45 minutes${r.outlets_stale ? `, <b>${r.outlets_stale} not read</b>` : ""}.</span></div>` : `
      <p class="muted">A WhatsApp message with today's sales so far and a link to a PDF, overall and outlet-wise. Each number gets only its team or the brands picked for it. Zomato and Swiggy are shown apart (each app's own sales figure for the day so far).</p>
      <div class="rc-row"><label>Send at (India time)<input type="time" data-rc-time value="${esc(r.send_time)}"></label>
        <button class="btn light" data-rc-save>Save time</button>
        <span class="muted">The collector reads both apps at ${esc(r.collector_time)}, and again at 19:58 and 20:15 in case a login failed. If more than 20% of an app's outlets are missing, the message waits up to 30 minutes for a better reading, then goes without that app's figure and says so. With fewer missing it goes on time and names them.</span></div>
      <h4 style="margin:14px 0 6px">Figures read today <span class="muted">all brands</span></h4>${snap("Zomato", r.zomato, r.collector_time)}${snap("Swiggy", r.swiggy, r.collector_time)}`}
      <h4 style="margin:14px 0 6px">Who gets it</h4>
      <div class="rc-people">${r.recipients.length ? r.recipients.map((p) => `<div class="rc-person" data-person="${p.id}"><span><b>${esc(p.name || "No name")}</b> · ${esc(p.phone)}<br>
            <span class="${p.all_brands || p.brands.length || teamSize(p) ? "muted" : "bad-text"}">${p.all_brands ? "All brands" : [p.team && `${esc(teamOf(p).name)} (${teamSize(p)} brand${teamSize(p) === 1 ? "" : "s"})`, esc(p.brands.map((b) => b.name).join(", "))].filter(Boolean).join(" + ") || "No brands picked, so nothing is sent"}</span></span>
          <span><button class="btn light" data-rc-see>See message</button> <button class="btn light" data-rc-brands>Change team or brands</button> <button class="btn light" data-rc-test="${esc(p.phone)}">Send a test now</button> <button class="btn light" data-rc-del="${p.id}">Remove</button></span>
          <div class="rc-more" data-rc-more hidden></div></div>`).join("") : '<p class="muted">Nobody yet. Add a WhatsApp number to switch it on.</p>'}</div>
      <h4 style="margin:14px 0 6px">Add a number</h4>
      <div class="rc-row"><label>Name<input data-rc-name placeholder="Akash"></label><label>WhatsApp number<input data-rc-phone placeholder="919876543210"></label></div>
      <div class="rc-pick" data-rc-pick></div>
      <div class="rc-row"><button class="btn blue" data-rc-add>Add number</button></div>
      <p class="rc-err muted" data-rc-err></p>
      <h4 style="margin:14px 0 6px">What went out</h4>
      ${r.history.length ? `<table class="table"><thead><tr><th>When</th><th>To</th><th>Result</th></tr></thead><tbody>${r.history.map((h) => `<tr><td>${when(h.at)}</td><td>${esc(h.phone)}</td><td>${h.status === "failed" ? `<span class="bad">Failed</span> ${esc(h.error)}` : h.status === "test" ? "Test sent" : "Sent"}</td></tr>`).join("")}</tbody></table>` : '<p class="muted">Nothing sent yet.</p>'}
    </div>`;
  page.innerHTML = `<div class="page-head"><h2>Reports control</h2><p class="muted">Reports sent on WhatsApp. Switch each on or off, set when it goes, and choose who gets it, by team or by brand.</p></div>${d.reports.map(card).join("")}`;
  page.querySelectorAll(".rc-card").forEach((el) => {
    const slug = el.dataset.slug, err = el.querySelector("[data-rc-err]");
    const run = async (fn, ok) => { err.textContent = ""; try { await fn(); if (ok) toast(ok); renderReportsControl(page); } catch (x) { err.textContent = userMessage(x); } };
    const on = d.reports.find((r) => r.slug === slug).is_active;
    el.querySelector("[data-rc-toggle]").addEventListener("click", () => run(() => apiJSON(`/staff/reports-control/${slug}`, "PATCH", { is_active: !on }), on ? "Switched off" : "Switched on"));
    el.querySelector("[data-rc-save]").addEventListener("click", () => run(() => apiJSON(`/staff/reports-control/${slug}`, "PATCH", el.querySelector("[data-rc-slot]") ? { send_times: [...el.querySelectorAll("[data-rc-slot]")].map((x) => x.value).filter(Boolean) } : { send_time: el.querySelector("[data-rc-time]").value }), "Time saved"));
    const pickNew = rcBrandPicker(el.querySelector("[data-rc-pick]"), d.brands, d.teams, false, "", []);
    el.querySelector("[data-rc-add]").addEventListener("click", () => run(() => apiJSON(`/staff/reports-control/${slug}/recipients`, "POST", { name: el.querySelector("[data-rc-name]").value, phone: el.querySelector("[data-rc-phone]").value, ...pickNew() }), "Added"));
    el.querySelectorAll("[data-person]").forEach((row) => {
      const id = Number(row.dataset.person), more = row.querySelector("[data-rc-more]"), path = `/staff/reports-control/${slug}/recipients/${id}`;
      const p = d.reports.find((r) => r.slug === slug).recipients.find((x) => x.id === id);
      const open = (what) => { const same = !more.hidden && more.dataset.what === what; more.hidden = same; more.dataset.what = what; return !same; };
      row.querySelector("[data-rc-see]").addEventListener("click", async () => {
        if (!open("message")) return;
        more.innerHTML = '<p class="muted">Making the message and PDF…</p>';
        try {
          const m = await apiJSON(`${path}/message`, "POST", {});
          if (more.dataset.what !== "message") return;
          more.innerHTML = `<pre class="rc-preview">${esc(m.message)}</pre><p><a class="btn light" href="${esc(new URL(m.pdf).pathname)}" target="_blank" rel="noopener">Open the PDF</a> <span class="muted">Nothing was sent.</span></p>`;
        } catch (x) { if (more.dataset.what === "message") more.innerHTML = `<p class="bad-text">${esc(userMessage(x))}</p>`; }
      });
      row.querySelector("[data-rc-brands]").addEventListener("click", () => {
        if (!open("brands")) return;
        more.innerHTML = '<div class="rc-pick"></div><div class="rc-row"><button class="btn blue">Save</button></div>';
        const pick = rcBrandPicker(more.querySelector(".rc-pick"), d.brands, d.teams, p.all_brands, p.team, p.brands.map((b) => b.id));
        more.querySelector("button").addEventListener("click", () => run(() => apiJSON(path, "PATCH", pick()), "Saved"));
      });
    });
    el.querySelectorAll("[data-rc-del]").forEach((b) => b.addEventListener("click", () => run(() => api(`/staff/reports-control/${slug}/recipients/${b.dataset.rcDel}`, {}, { method: "DELETE" }), "Removed")));
    el.querySelectorAll("[data-rc-test]").forEach((b) => b.addEventListener("click", () => run(() => apiJSON(`/staff/reports-control/${slug}/test`, "POST", { phone: b.dataset.rcTest }), "Test sent")));
  });
}

async function renderReplyService(page) {
  const plat = replyServicePlatform, swiggy = plat === "swiggy";
  const d = await api(`/staff/reply-service?platform=${plat}`);
  const MODE = { manual: "Manual only (no automatic replies)", ai: swiggy ? "Automatic thank-you (4 and 5 stars)" : "Automatic AI replies" };
  page.innerHTML = `<div class="page-head"><h2>Reply service</h2>
      <div class="segmented rs-platform" style="margin:6px 0 10px"><button data-rs-plat="zomato" class="${swiggy ? "" : "active"}">Zomato</button><button data-rs-plat="swiggy" class="${swiggy ? "active" : ""}">Swiggy</button></div>
      ${swiggy ? '<p class="muted"><b>Swiggy</b> only lets a restaurant answer <b>4 and 5 star</b> ratings, with Swiggy\'s own ready-made thank-you: no AI writes it. Ratings whose text sounds like a complaint are left for a person. The collector sends them within about 15 minutes.</p>' : ""}
      <p class="muted">The <b>Send to Zomato</b> button on the Reviews page works for everyone who can edit an outlet. This page controls the <b>automatic replies</b>: <b>an outlet is answered automatically only if its res ID is listed below and switched on.</b> The collector on the Windows server answers new reviews right after each review fetch (every 2 hours) and sends queued replies every 15 minutes.</p></div>
    <div class="card"><div class="card-head"><h3>Switch on automatic replies</h3></div>
      <div class="rs-pick">
        <div class="rs-form">
          <label>Client<select id="rsClient"><option value="">All clients</option>${[...new Set(d.outlets.map((o) => o.client))].map((c) => `<option>${esc(c)}</option>`).join("")}</select></label>
          <label>Brand<select id="rsBrand"></select></label>
          <label>Find<input id="rsSearch" type="search" placeholder="Area, outlet or res ID…"></label>
        </div>
        <div class="rs-bar"><span id="rsCount" class="muted"></span><span><button class="btn light" id="rsAll" type="button">Select all shown</button> <button class="btn light" id="rsNone" type="button">Clear</button></span></div>
        <div id="rsList" class="rs-list"></div>
        <details class="rs-paste"><summary class="muted">Or paste res IDs</summary><textarea id="rsIds" rows="2" placeholder="22860943, 22394547"></textarea></details>
      </div>
      <div class="rs-form">
        <label>Most automatic replies a day, per outlet<input id="rsMax" type="number" min="1" max="500" value="60"></label>
        <label class="check" style="align-self:end"><input id="rsHold" type="checkbox" checked> Leave food-safety, refund and legal reviews for a person</label>
      </div>
      <label class="rs-wide" ${swiggy ? 'style="display:none"' : ""}>Sign-off, added under every automatic reply ({brand} becomes the brand name; leave empty for none)
        <textarea id="rsSign" rows="2">Warm regards,&#10;Team {brand}</textarea></label>
      <label class="rs-wide" ${swiggy ? 'style="display:none"' : ""}>Extra wording rules for the AI (optional), e.g. a contact number
        <textarea id="rsNotes" rows="2" placeholder="For ratings below 3, ask the guest to call 9XXXXXXXXX."></textarea></label>
      <label class="rs-wide" ${swiggy ? 'style="display:none"' : ""}>Contact line for ratings of 3 stars and below (optional): added under the reply, above the sign-off
        <textarea id="rsCall" rows="2" placeholder="We would like to make this right. Please call us on 9XXXXXXXXX or write to care@yourbrand.com."></textarea></label>
      <div class="btn-row"><button class="btn blue" id="rsSave">Switch on</button></div>
      <p class="muted" style="margin:8px 0 0">Only outlets mapped on Brands &amp; Outlets can be picked. The collector writes a reply with Gemini for each new unreplied review (up to 3 days old) at these outlets, and holds the risky ones for a person.</p></div>
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Who has it <span class="muted">${d.rows.length} outlet${d.rows.length === 1 ? "" : "s"}</span></h3><input id="rsFind" type="search" placeholder="Find a res ID or outlet…" style="max-width:240px"></div>
      <div id="rsTable"></div></div>`;
  const rows = new Map(d.rows.map((r) => [String(r.id), r]));
  const picked = new Set();
  const shown = () => {
    const c = $("#rsClient").value, b = $("#rsBrand").value, q = ($("#rsSearch").value || "").toLowerCase();
    return d.outlets.filter((o) => (!c || o.client === c) && (!b || o.brand === b) && (!q || [o.res_id, o.place, o.brand, o.city].some((v) => (v || "").toLowerCase().includes(q))));
  };
  const fillBrands = () => {
    const c = $("#rsClient").value, keep = $("#rsBrand").value;
    const brands = [...new Set(d.outlets.filter((o) => !c || o.client === c).map((o) => o.brand))];
    $("#rsBrand").innerHTML = `<option value="">All brands</option>${brands.map((x) => `<option ${x === keep ? "selected" : ""}>${esc(x)}</option>`).join("")}`;
  };
  const drawPick = () => {
    const list = shown();
    $("#rsList").innerHTML = list.length ? list.map((o) => `<label class="rs-item ${o.listed ? "muted" : ""}"><input type="checkbox" data-rs-pick="${esc(o.res_id)}" ${picked.has(o.res_id) ? "checked" : ""} ${o.listed ? "disabled" : ""}>
        <span><b>${esc(o.brand)}</b> · ${esc(o.place)}${o.city ? `, ${esc(o.city)}` : ""}<br><span class="muted">${esc(o.client)} · res ID ${esc(o.res_id)}${o.listed ? " · already listed below" : ""}</span></span></label>`).join("")
      : `<p class="muted">${d.outlets.length ? "No outlet matches." : `No ${swiggy ? "Swiggy" : "Zomato"} outlets are mapped yet: map them on Brands &amp; Outlets first.`}</p>`;
    $("#rsCount").textContent = `${picked.size} selected · ${list.length} shown`;
    page.querySelectorAll("[data-rs-pick]").forEach((x) => x.addEventListener("change", () => { x.checked ? picked.add(x.dataset.rsPick) : picked.delete(x.dataset.rsPick); $("#rsCount").textContent = `${picked.size} selected · ${shown().length} shown`; }));
  };
  fillBrands();
  drawPick();
  $("#rsClient").addEventListener("change", () => { fillBrands(); drawPick(); });
  $("#rsBrand").addEventListener("change", drawPick);
  $("#rsSearch").addEventListener("input", drawPick);
  $("#rsAll").addEventListener("click", () => { shown().filter((o) => !o.listed).forEach((o) => picked.add(o.res_id)); drawPick(); });
  $("#rsNone").addEventListener("click", () => { picked.clear(); drawPick(); });
  const draw = () => {
    const q = ($("#rsFind").value || "").toLowerCase();
    const list = d.rows.filter((r) => !q || [r.res_id, r.outlet, r.client, r.city].some((v) => (v || "").toLowerCase().includes(q)));
    $("#rsTable").innerHTML = list.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Res ID</th><th>Outlet</th><th>How</th><th class="num">Daily cap</th><th>Risky reviews</th><th>Status</th><th>Set by</th><th></th></tr></thead><tbody>
      ${list.map((r) => `<tr class="${r.is_active ? "" : "muted"}"><td class="nowrap"><b>${esc(r.res_id)}</b></td>
        <td>${r.mapped ? `${esc(r.outlet)}<br><span class="muted">${esc(r.client)}${r.city ? ` · ${esc(r.city)}` : ""}</span>` : '<span class="ov-bad">Not mapped to an outlet</span>'}</td>
        <td>${esc(MODE[r.mode] || r.mode)}${r.mode === "ai" ? `<br><span class="muted">${r.sign_off ? `signs off “${esc(r.sign_off.replace(/\n/g, " "))}”` : "no sign-off"}</span>${r.low_rating_contact ? `<br><span class="muted" title="${esc(r.low_rating_contact)}">3★ and below: contact line added</span>` : ""}` : ""}</td><td class="num">${r.mode === "ai" ? r.max_per_day : "—"}</td>
        <td>${r.mode === "ai" ? (r.hold_risky ? "held for a person" : "answered") : "—"}</td>
        <td>${r.is_active ? '<span class="status replied">On</span>' : '<span class="status pending">Off</span>'}</td>
        <td class="muted">${esc(r.enabled_by || "")}<br>${timeAgo(r.updated_at)}</td>
        <td class="nowrap">${r.mode === "ai" && !swiggy ? `<button class="btn light" data-rs-call="${r.id}">Contact line</button> ` : ""}<button class="btn light" data-rs-toggle="${r.id}">${r.is_active ? "Turn off" : "Turn on"}</button> <button class="btn light" data-rs-del="${r.id}">Remove</button></td></tr>`).join("")}
      </tbody></table></div>` : `<p class="muted">${d.rows.length ? "No match." : "No outlets yet, so no automatic replies are being sent for anyone."}</p>`;
    page.querySelectorAll("[data-rs-toggle]").forEach((b) => b.addEventListener("click", () => {
      const r = rows.get(b.dataset.rsToggle);
      save({ res_ids: [r.res_id], mode: r.mode, max_per_day: r.max_per_day, hold_risky: r.hold_risky, instructions: r.instructions, sign_off: r.sign_off, low_rating_contact: r.low_rating_contact, is_active: !r.is_active, allow_unmapped: true },
        r.is_active ? "Turned off: nothing more will be sent" : "Turned on");
    }));
    page.querySelectorAll("[data-rs-call]").forEach((b) => b.addEventListener("click", () => {
      const r = rows.get(b.dataset.rsCall);
      const line = prompt("Contact line added under the reply for ratings of 3 stars and below (number and/or email). Leave empty for none.", r.low_rating_contact || "");
      if (line === null) return;
      save({ res_ids: [r.res_id], mode: r.mode, max_per_day: r.max_per_day, hold_risky: r.hold_risky, instructions: r.instructions, sign_off: r.sign_off, low_rating_contact: line, is_active: r.is_active, allow_unmapped: true },
        line.trim() ? "Contact line saved" : "Contact line removed");
    }));
    page.querySelectorAll("[data-rs-del]").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm("Remove this outlet? Nothing more will be sent for it.")) return;
      try { await apiJSON(`/staff/reply-service/${b.dataset.rsDel}`, "DELETE", {}); toast("Removed"); renderReplyService(page); } catch (err) { toast(userMessage(err)); }
    }));
  };
  page.querySelectorAll("[data-rs-plat]").forEach((b) => b.addEventListener("click", () => { replyServicePlatform = b.dataset.rsPlat; renderReplyService(page); }));
  const save = async (body, done) => {
    try { await apiJSON("/staff/reply-service", "POST", { ...body, platform: plat }); toast(done); renderReplyService(page); } catch (err) { toast(userMessage(err)); }
  };
  $("#rsFind").addEventListener("input", draw);
  $("#rsSave").addEventListener("click", () => {
    const ids = [...new Set([...picked, ...$("#rsIds").value.split(/[\s,;]+/).filter(Boolean)])];
    if (!ids.length) return toast("Pick at least one outlet");
    if (!confirm(`Switch on AUTOMATIC replies for ${ids.length} outlet${ids.length === 1 ? "" : "s"}? The collector will ${swiggy ? "send Swiggy's thank-you on its own for their new 4 and 5 star ratings" : "write and send replies on its own for their new reviews"}.`)) return;
    save({ res_ids: ids, mode: "ai", max_per_day: Number($("#rsMax").value) || 60, hold_risky: $("#rsHold").checked, instructions: $("#rsNotes").value, sign_off: $("#rsSign").value, low_rating_contact: ($("#rsCall")?.value || ""), is_active: true },
      `Automatic replies on for ${ids.length} outlet${ids.length === 1 ? "" : "s"}`);
  });
  draw();
}

// ---- User activity (staff only): who signs in, from where, and how long they use the dashboard ----
// Every signed-in user's page pings once a minute while it is in front of them and was used in the last 2 minutes; that is what the time counts.
let lastInput = Date.now(), activityTimer = null;
["mousemove", "keydown", "click", "scroll", "touchstart"].forEach((ev) => addEventListener(ev, () => { lastInput = Date.now(); }, { passive: true, capture: true }));
function startActivityPing() {
  if (activityTimer) return;
  const beat = () => {
    if (!state.me || document.visibilityState !== "visible" || Date.now() - lastInput > 120000) return;
    apiFetch(new URL(`${API}/activity/ping`, location.origin), { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ page: currentRoute() }) }).catch(() => {});
  };
  beat();
  activityTimer = setInterval(beat, 60000);
}

const actState = { days: 30, q: "", tab: "users", staff: false };
const actMins = (m) => (m >= 60 ? `${Math.floor(m / 60)}h ${Math.round(m % 60)}m` : `${Math.round(m)}m`);
const actWhen = (ts) => (ts ? new Date(ts).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "—");
const actDaysPick = () => `<select id="actDays">${[7, 30, 90].map((d) => `<option value="${d}" ${d === actState.days ? "selected" : ""}>Last ${d} days</option>`).join("")}</select>`;
function actAttemptsTable(list, withUser) {
  if (!list.length) return '<p class="muted">No sign-in attempts in this period.</p>';
  return `<div class="table-wrap"><table class="ov-table"><thead><tr><th>When</th>${withUser ? "<th>Username typed</th>" : ""}<th>How</th><th>Result</th><th>IP</th><th>Device</th></tr></thead><tbody>
    ${list.map((a) => `<tr><td class="nowrap">${actWhen(a.at)}</td>${withUser ? `<td>${a.user_id ? `<a href="#/activity/${a.user_id}">${esc(a.username)}</a>` : `${esc(a.username) || "—"} <span class="muted">(no such login)</span>`}</td>` : ""}
      <td>${esc(a.method)}</td><td>${a.success ? '<span class="status replied">Signed in</span>' : `<span class="status pending">Failed</span> <span class="muted">${esc(a.reason)}</span>`}</td>
      <td class="nowrap">${esc(a.ip || "—")}</td><td>${esc(a.device || "—")}</td></tr>`).join("")}</tbody></table></div>`;
}

async function renderActivity(page) {
  page.innerHTML = `<div class="page-head"><h2>User activity</h2>
      <p class="muted">Who signs in, from where, and how long they use the dashboard. Time counts only while the dashboard is open in front of them and in use; a visit ends at logout or after 15 minutes without activity. Staff only. Kept for 90 days, then deleted.</p></div>
    <div class="card"><div class="act-pick act-bar">
      <div class="seg"><button class="btn ${actState.tab === "users" ? "blue" : "light"}" data-act-tab="users">Users</button><button class="btn ${actState.tab === "failed" ? "blue" : "light"}" data-act-tab="failed">Failed sign-ins</button></div>
      ${actDaysPick()}${actState.tab === "users" ? `<input id="actFind" type="search" placeholder="Find a user or client…" value="${esc(actState.q)}"><label class="check"><input id="actStaff" type="checkbox" ${actState.staff ? "checked" : ""}> Show staff</label>` : ""}
    </div><div id="actBody"><p class="muted">Loading…</p></div></div>`;
  page.querySelectorAll("[data-act-tab]").forEach((b) => b.addEventListener("click", () => { actState.tab = b.dataset.actTab; renderActivity(page); }));
  $("#actDays").onchange = (e) => { actState.days = Number(e.target.value); renderActivity(page); };
  if (actState.tab === "failed") {
    const d = await api("/staff/activity/attempts", { days: actState.days, failed: 1 });
    $("#actBody").innerHTML = actAttemptsTable(d.attempts, true);
    return;
  }
  const d = await api("/staff/activity", { days: actState.days });
  const draw = () => {
    const q = actState.q.toLowerCase();
    const list = d.users.filter((u) => (actState.staff || !u.is_staff) && (!q || `${u.username} ${u.name} ${u.client}`.toLowerCase().includes(q)));
    const used = list.filter((u) => u.visits), idle = list.length - used.length;
    $("#actBody").innerHTML = `<p class="muted">${used.length} of ${list.length} logins used the dashboard in the last ${d.days} days${idle ? `; <b>${idle}</b> didn't visit at all` : ""}.${d.unknown_failed ? ` ${d.unknown_failed} failed sign-ins used a username that doesn't exist (see Failed sign-ins).` : ""}</p>
      ${list.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>User</th><th>Client</th><th class="num">Visits</th><th class="num">Days active</th><th class="num">Time</th><th class="num">Avg visit</th><th>Last seen</th><th>Last IP / device</th><th class="num">Failed</th></tr></thead><tbody>
        ${list.map((u) => `<tr class="act-row-link ${u.visits ? "" : "muted"}" data-act-user="${u.id}"><td><a href="#/activity/${u.id}"><b>${esc(u.username)}</b></a>${u.name ? `<br><span class="muted">${esc(u.name)}</span>` : ""}${u.is_staff ? ' <span class="pill">Staff</span>' : ""}${u.is_active ? "" : ' <span class="pill">Disabled</span>'}</td>
          <td>${esc(u.client || "—")}</td><td class="num">${u.visits}</td><td class="num">${u.active_days}</td><td class="num">${u.minutes ? actMins(u.minutes) : "—"}</td>
          <td class="num">${u.avg_minutes ? actMins(u.avg_minutes) : "—"}</td><td class="nowrap">${u.last_seen ? timeAgo(u.last_seen) : `<span class="muted">${u.last_login ? `signed in ${timeAgo(u.last_login)}` : "never"}</span>`}</td>
          <td>${u.last_ip ? `${esc(u.last_ip)}<br><span class="muted">${esc(u.last_device)}</span>` : "—"}</td><td class="num">${u.failed_logins ? `<span class="ov-bad">${u.failed_logins}</span>` : "—"}</td></tr>`).join("")}
      </tbody></table></div>` : '<p class="muted">No users match.</p>'}`;
    $("#actBody").querySelectorAll("[data-act-user]").forEach((tr) => tr.addEventListener("click", (e) => { if (!e.target.closest("a")) location.hash = `#/activity/${tr.dataset.actUser}`; }));
  };
  $("#actFind").oninput = (e) => { actState.q = e.target.value; draw(); };
  $("#actStaff").onchange = (e) => { actState.staff = e.target.checked; draw(); };
  draw();
}

async function renderActivityUser(page, id) {
  const d = await api(`/staff/activity/users/${id}`, { days: actState.days });
  const u = d.user, total = d.sessions.reduce((n, s) => n + s.minutes, 0);
  page.innerHTML = `<div class="page-head"><h2><a href="#/activity" class="muted">User activity</a> / ${esc(u.username)}</h2>
      <p class="muted">${[u.name, u.client, u.is_staff ? "Compass staff" : ""].filter(Boolean).map(esc).join(" · ")}</p></div>
    <div class="card"><div class="act-pick">${actDaysPick()}</div>
      <div class="act-tiles"><div class="act-tile"><span class="muted">Visits</span><b>${d.sessions.length}</b></div>
        <div class="act-tile"><span class="muted">Time in use</span><b>${actMins(total)}</b></div>
        <div class="act-tile"><span class="muted">Sign-ins</span><b>${d.attempts.filter((a) => a.success).length}</b><span class="muted">${d.attempts.filter((a) => !a.success).length} failed</span></div></div>
      <h4 class="act-sub">Visits</h4>
      ${d.sessions.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Started</th><th class="num">In use</th><th class="num">Open for</th><th>Pages</th><th>IP</th><th>Device</th></tr></thead><tbody>
        ${d.sessions.map((s) => `<tr><td class="nowrap">${actWhen(s.started_at)}${s.open ? ' <span class="pill">Open</span>' : ""}</td><td class="num">${actMins(s.minutes)}</td><td class="num">${actMins(s.span_minutes)}</td>
          <td class="muted">${s.pages.slice(0, 4).map((p) => `${esc(p.page.replace(/_/g, " "))} ${actMins(p.minutes)}`).join(" · ") || "—"}</td><td class="nowrap">${esc(s.ip || "—")}</td><td>${esc(s.device || "—")}${s.source === "app" ? " (app)" : ""}</td></tr>`).join("")}
      </tbody></table></div>` : '<p class="muted">No visits in this period.</p>'}
      <h4 class="act-sub">Sign-in attempts</h4>${actAttemptsTable(d.attempts, false)}</div>`;
  $("#actDays").onchange = (e) => { actState.days = Number(e.target.value); renderActivityUser(page, id); };
}

// ---------- Consultations (staff): the daily advice each client gets on WhatsApp and email ----------
const consultState = { tab: "menu", day: "", all: false, outlet: 0, app: "zomato" };
const leadState = { area: "", cuisine: "", places: [], spot: null, found: [], rows: {}, failed: 0, note: "", busy: false, job: 0, picked: -1, pitch: null };
const CONSULT_STATUS = { preview: "Preview, not sent", sent: "Sent", failed: "Failed" };
const CONSULT_RESULT = { pending: "Waiting", worked: "Worked", not_yet: "Not yet", unclear: "No clear result" };
const CONSULT_LEVEL = { act: "Act today", watch: "Keep an eye on it", good: "Going well" };

async function renderConsult(page) {
  const tabs = [["menu", "Menu report"], ["leads", "Find new clients"], ["messages", "Messages"], ["advice", "Did it work?"], ["settings", "Who gets it"]];
  page.innerHTML = `<div class="page-head"><h2>Consultations</h2>
      <p class="muted">Each switched-on client gets a short daily message on WhatsApp and a full one by email: the 3 things most worth acting on, worked out from their figures by the playbook's rules, with a link to a page where they can listen in English or Hindi (the link works for 7 days). It goes out on its own each morning once yesterday's figures are in; a failed send is retried. Every number comes from the database; nothing is written by AI. Staff only.</p></div>
    <div class="card"><div class="act-pick act-bar"><div class="seg">${tabs.map(([k, l]) => `<button class="btn ${consultState.tab === k ? "blue" : "light"}" data-cons-tab="${k}">${l}</button>`).join("")}</div><span id="consPick"></span></div>
    <div id="consBody"><p class="muted">Loading…</p></div></div>`;
  page.querySelectorAll("[data-cons-tab]").forEach((b) => b.addEventListener("click", () => { consultState.tab = b.dataset.consTab; renderConsult(page); }));
  if (consultState.tab === "menu") return consultMenu();
  if (consultState.tab === "leads") return consultLeads();
  if (consultState.tab === "settings") return consultSettings(page);
  if (consultState.tab === "advice") return consultAdvice();
  const cur = state.brands.find((x) => x.id === state.brandId);
  const only = cur && !consultState.all ? cur : null;
  const d = await api("/staff/consultations", { ...(consultState.day ? { day: consultState.day } : {}), ...(only ? { client: only.client_id } : {}) });
  consultState.day = d.day;
  const days = d.days.includes(d.day) ? d.days : [d.day, ...d.days];
  $("#consPick").innerHTML = `${cur ? `<select id="consWho"><option value="one" ${only ? "selected" : ""}>${esc(cur.client)}</option><option value="all" ${only ? "" : "selected"}>All clients</option></select>` : ""}<select id="consDay">${days.map((x) => `<option value="${x}" ${x === d.day ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>
    <button class="btn light" id="consBuild">Preview this day</button>`;
  $("#consDay").onchange = (e) => { consultState.day = e.target.value; renderConsult(page); };
  if ($("#consWho")) $("#consWho").onchange = (e) => { consultState.all = e.target.value === "all"; renderConsult(page); };
  $("#consBuild").onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = "Working…";
    try { const r = await apiJSON("/staff/consultations/build", "POST", { day: d.day, ...(only ? { client: only.client_id } : {}) }); toast(r.said.join(" · ") || "No client is switched on"); renderConsult(page); }
    catch (err) { toast(userMessage(err)); e.target.disabled = false; e.target.textContent = "Preview this day"; }
  };
  $("#consBody").innerHTML = d.consultations.length ? d.consultations.map(consultCard).join("")
    : only && d.switched_on === false ? `<p class="muted">${esc(only.client)} isn't switched on, so it gets no consultation. Tick it under <b>Who gets it</b> to send it each morning, or press <b>Preview this day</b> to see what ${esc(d.day)}'s message would say. Nothing is sent.</p>`
    : only ? `<p class="muted">No consultation for ${esc(only.client)} on ${esc(d.day)} yet. <b>Preview this day</b> builds it without sending.</p>`
    : `<p class="muted">No consultations for ${esc(d.day)}. Switch clients on under <b>Who gets it</b>; they are sent each morning once yesterday's figures are in. <b>Preview this day</b> shows what a day's message would say, without sending it.</p>`;
  $("#consBody").querySelectorAll(".scatter").forEach((g) => g.addEventListener("click", () => zoomGraph(g)));
  $("#consBody").querySelectorAll("[data-heat-more]").forEach((b) => b.addEventListener("click", () => { b.previousElementSibling.querySelector(".heat-more").hidden = false; b.remove(); }));
  $("#consBody").querySelectorAll("[data-plan]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    try { await apiJSON("/staff/consultations/plan", "POST", { plan: Number(b.dataset.plan), action: b.dataset.act }); toast(b.dataset.act === "start" ? "Plan marked as started" : "Plan closed"); renderConsult(page); }
    catch (err) { toast(userMessage(err)); b.disabled = false; }
  }));
}

const CONSULT_PCT = (x) => (x * 100 >= 10 ? Math.round(x * 100) : Math.round(x * 1000) / 10);
function consultPicture(f) {
  if (!f?.apps?.length && !f?.cards?.length) return f?.lines?.length ? `<div class="cons-plan cons-funnel"><h4 class="act-sub">Funnel, last 4 weeks</h4><ul>${f.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>` : "";
  const fmt = (n) => Math.round(n).toLocaleString("en-IN");
  const apps = (f.apps || []).map((a) => {
    const top = Math.max(a.stages[0].count, 10), shades = ["#9a3412", "#d9480f", "#f08a5d", "#f6b493"];
    const rows = a.stages.map((x, i) => {
      const w = 34 + 66 * Math.max(0, Math.min(1, Math.log10(Math.max(x.count, 1)) / Math.log10(top)));
      const tone = !i ? "" : x.before && x.rate <= x.before * 0.9 ? "down" : x.before && x.rate >= x.before * 1.1 ? "up" : "";
      return `<div class="fn-row"><div class="fn-bar" style="width:${w}%;background:${shades[Math.min(i, 3)]}"><b>${fmt(x.count)}</b> ${esc(x.name)}</div>
        ${i ? `<span class="fn-chip ${tone}">${tone === "down" ? "▼" : tone === "up" ? "▲" : "→"} ${CONSULT_PCT(x.rate)}%${x.before ? ` <small>was ${CONSULT_PCT(x.before)}%</small>` : ""}</span>` : ""}</div>`;
    }).join("");
    const c = a.cost, kept = c ? Math.max(0, 1 - c.discount - c.ads) : 0;
    const seg = c ? [["disc", c.discount, "Discounts"], ["ad", c.ads, "Ads"], ["kept", kept, "Left for you"]].filter((z) => z[1] > 0)
      .map(([k, v, n]) => `<span class="${k}" style="width:${Math.min(v, 1) * 100}%">${v > 0.12 ? `${n} ${CONSULT_PCT(v)}` : v > 0.04 ? CONSULT_PCT(v) : ""}</span>`).join("") : "";
    return `<div class="fn-app"><div class="fn-title">${esc(a.name)} <small class="muted">last 4 weeks, against the 4 weeks before</small></div>${rows}
      ${c ? `<div class="fn-cost"><small class="muted">Where each ₹100 of orders goes</small><div class="fn-stack">${seg}</div></div>` : ""}
      ${a.ads?.split ? `<small class="muted">${CONSULT_PCT(a.ads.views)}% of views and ${CONSULT_PCT(a.ads.orders)}% of orders credited to ads</small>` : ""}</div>`;
  }).join("");
  const cards = (f.cards || []).map((x, i) => `<div class="fn-card ${esc(x.kind)}"><span class="fn-num">${i + 1}</span><div><b>${esc(x.title)}</b> <small class="muted">${esc(x.app)}</small><br>${esc(x.why)}<br><b>Do:</b> ${esc(x.do)}</div></div>`).join("");
  const leaks = (f.leaks || []).map((x) => `<li>${esc(x.line)}${x.evidence.map((e) => `<br><span class="muted">${esc(e)}</span>`).join("") || '<br><span class="muted">Nothing in our checks explains it yet.</span>'}</li>`).join("");
  return `<div class="cons-plan cons-funnel"><h4 class="act-sub">What is happening</h4>${apps}${f.note ? `<p class="muted">${esc(f.note)}</p>` : ""}
    ${consultOutlets(f)}
    ${cards ? `<h4 class="act-sub">What to do</h4>${cards}` : '<p class="muted">No funnel action to suggest from these figures.</p>'}
    ${leaks ? `<h4 class="act-sub">Outlets to fix first</h4><ul>${leaks}</ul>` : ""}</div>`;
}

const HEAT_COLS = [["seen", "Views vs the 3 weeks before"], ["open", "Saw it, opened the menu"], ["cart", "Opened, added to cart"], ["buy", "Cart, ordered"], ["order", "Opened, ordered"]];
function heatTone(r) { return r == null ? "" : r < 0.6 ? "h-bad" : r < 0.85 ? "h-warn" : r > 1.15 ? "h-good" : ""; }
function consultHeat(f) {
  const rows = f?.outlets || [];
  if (!rows.length) return "";
  const names = { zomato: "Zomato", swiggy: "Swiggy" };
  const blocks = ["zomato", "swiggy"].map((p) => {
    const mine = rows.filter((x) => x.platform === p);
    if (!mine.length) return "";
    const cols = HEAT_COLS.filter(([k]) => mine.some((x) => x.cells[k]));
    const sorted = [...mine].sort((a, b) => (a.worst ?? 9) - (b.worst ?? 9));
    const shown = sorted.slice(0, 15), typ = f.typical?.[p] || {};
    const cell = (x, k) => {
      const c = x.cells[k];
      if (!c) return '<td class="h-none">·</td>';
      const txt = k === "seen" ? `${c.ratio >= 1 ? "+" : "−"}${Math.abs(Math.round((c.ratio - 1) * 100))}%` : `${CONSULT_PCT(c.rate)}%`;
      return `<td class="${heatTone(c.ratio)}" title="${esc(k === "seen" ? `${Math.round(c.rate)} views a day now, ${Math.round(c.typical)} before` : `typical outlet: ${CONSULT_PCT(c.typical)}%`)}">${txt}</td>`;
    };
    const head = `<tr><th>Outlet</th>${cols.map(([k, l]) => `<th>${esc(l)}</th>`).join("")}</tr>`;
    const typical = `<tr class="h-typ"><td>Typical outlet</td>${cols.map(([k]) => `<td>${k === "seen" ? "" : typ[k] != null ? `${CONSULT_PCT(typ[k])}%` : ""}</td>`).join("")}</tr>`;
    const body = (list) => list.map((x) => `<tr><td>${esc(x.outlet)}</td>${cols.map(([k]) => cell(x, k)).join("")}</tr>`).join("");
    return `<div class="fn-title">${names[p]} <small class="muted">${mine.length} outlets, weakest first. Red: under 60% of the typical outlet; amber: under 85%; green: over 115%.</small></div>
      <div class="table-wrap"><table class="heat"><thead>${head}</thead><tbody>${typical}${body(shown)}</tbody>${sorted.length > shown.length ? `<tbody class="heat-more" hidden>${body(sorted.slice(15))}</tbody>` : ""}</table></div>
      ${sorted.length > shown.length ? `<button class="btn light" data-heat-more>Show all ${sorted.length}</button>` : ""}`;
  }).join("");
  return blocks ? `<h4 class="act-sub">Outlets against the typical outlet</h4>${blocks}` : "";
}

// click a small graph to see it large; click anywhere or press Escape to close
function zoomGraph(svg) {
  const box = document.createElement("div");
  box.className = "zoom-back";
  box.innerHTML = `<div class="zoom-card"><button class="zoom-x" aria-label="Close">×</button>${svg.outerHTML}</div>`;
  const close = () => { box.remove(); document.removeEventListener("keydown", esc2); };
  const esc2 = (e) => { if (e.key === "Escape") close(); };
  box.addEventListener("click", close);
  document.addEventListener("keydown", esc2);
  document.body.appendChild(box);
}

function consultScatter(f) {
  const rows = (f?.outlets || []).filter((x) => x.discount != null && x.conv);
  if (rows.length < 6) return "";
  const names = { zomato: "Zomato", swiggy: "Swiggy" };
  const out = ["zomato", "swiggy"].map((p) => {
    const mine = rows.filter((x) => x.platform === p);
    const typ = f.typical?.[p];
    if (mine.length < 6 || !typ || typ.discount == null) return "";
    const W = 560, H = 300, L = 46, B = 36, T = 12, R = 14;
    const xmax = Math.max(0.5, ...mine.map((x) => x.discount)) * 1.05, ymax = Math.max(...mine.map((x) => x.conv.rate), typ.buy || typ.order || 0.1) * 1.15;
    const sx = (v) => L + (v / xmax) * (W - L - R), sy = (v) => H - B - (v / ymax) * (H - B - T);
    const tc = mine[0].conv.typical, maxo = Math.max(...mine.map((x) => x.orders), 1);
    const dots = mine.map((x) => {
      const more = x.discount > typ.discount, less = x.conv.rate < tc * 0.85;
      const tone = more && less ? "#d64545" : !more && x.conv.rate > tc ? "#1f7a45" : "#f6b493";
      return `<circle cx="${sx(x.discount).toFixed(1)}" cy="${sy(x.conv.rate).toFixed(1)}" r="${(3 + 7 * Math.sqrt(x.orders / maxo)).toFixed(1)}" fill="${tone}" fill-opacity=".65" stroke="#fff"><title>${esc(x.outlet)}: discount ${CONSULT_PCT(x.discount)}%, ${CONSULT_PCT(x.conv.rate)}% ${x.cells.buy ? "of carts ordered" : "of menu opens ordered"}, ${x.orders} orders</title></circle>`;
    }).join("");
    const ticks = [0, 0.1, 0.2, 0.3, 0.4, 0.5].filter((v) => v <= xmax).map((v) => `<text x="${sx(v)}" y="${H - B + 14}" font-size="10" text-anchor="middle" fill="#6b7585">${Math.round(v * 100)}%</text>`).join("");
    const yt = [0, 0.25, 0.5, 0.75, 1].map((q) => q * ymax).map((v) => `<text x="${L - 6}" y="${sy(v) + 3}" font-size="10" text-anchor="end" fill="#6b7585">${Math.round(v * 100)}%</text>`).join("");
    return `<div class="fn-title">${names[p]} <small class="muted">each dot is an outlet; bigger means more orders. Red: gives more discount than the typical outlet and converts less.</small></div>
      <svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" class="scatter" role="img" title="Click to enlarge">
        <line x1="${sx(typ.discount)}" y1="${T}" x2="${sx(typ.discount)}" y2="${H - B}" stroke="#9aa5b5" stroke-dasharray="4 3"/><line x1="${L}" y1="${sy(tc)}" x2="${W - R}" y2="${sy(tc)}" stroke="#9aa5b5" stroke-dasharray="4 3"/>
        <line x1="${L}" y1="${H - B}" x2="${W - R}" y2="${H - B}" stroke="#c8d0dc"/><line x1="${L}" y1="${T}" x2="${L}" y2="${H - B}" stroke="#c8d0dc"/>
        ${dots}${ticks}${yt}<text x="${(L + W - R) / 2}" y="${H - 4}" font-size="11" text-anchor="middle" fill="#3a4557">Discount, share of order value</text>
        <text x="12" y="${(T + H - B) / 2}" font-size="11" text-anchor="middle" fill="#3a4557" transform="rotate(-90 12 ${(T + H - B) / 2})">${mine[0].cells.buy ? "Carts that became orders" : "Menu opens that became orders"}</text></svg>`;
  }).join("");
  return out ? `<h4 class="act-sub">Discounts against orders won</h4>${out}` : "";
}

// Owner view: a few outlet cards in plain words, each with a traffic light, what is wrong, and what to try. The numbers sit behind "Show numbers".
const OC_STEP = {
  seen: ["Views", "Check the outlet was online at lunch and dinner, and that photos and offers are up to date."],
  open: ["Opening the menu", "Try a brighter cover photo and put a best-seller or an offer at the very top."],
  cart: ["Adding to cart", "Look at prices and the top of the menu. Are your best-sellers easy to find?"],
  buy: ["Placing the order", "Check the delivery fee and time, and that the discount shows at checkout."],
  order: ["Placing the order", "Check prices, delivery time and that the discount shows at checkout."],
};
function ocFewer(r) { return r < 0.4 ? "far fewer" : r < 0.65 ? "about half as many" : "somewhat fewer"; }
function ocDrop(r) { const d = 1 - r; return d >= 0.55 ? "less than half" : d >= 0.4 ? "almost half" : d >= 0.25 ? "about a third" : "about a fifth"; }
function ocSentence(k, r, good) {
  if (good) return k === "seen" ? "Getting more views than 3 weeks ago." : `Doing better than your other outlets at ${OC_STEP[k][0].toLowerCase()}.`;
  if (k === "seen") return `Views are down by ${ocDrop(r)} compared with 3 weeks ago.`;
  const few = ocFewer(r), cap = few[0].toUpperCase() + few.slice(1);
  if (k === "open") return `${cap} people open your menu than at your other outlets.`;
  if (k === "cart") return `${cap} people add to cart than at your other outlets.`;
  return `${cap} orders come from the people who are ready to buy than at your other outlets.`;
}
function consultOutlets(f) {
  const rows = f?.outlets || [];
  if (!rows.length) return "";
  const names = { zomato: "Zomato", swiggy: "Swiggy" };
  const seen = {}, count = {};
  rows.forEach((x) => { const k = `${x.platform}|${x.outlet}`; seen[k] = (seen[k] || 0) + 1; });
  const label = (x) => { const k = `${x.platform}|${x.outlet}`; if (seen[k] < 2) return x.outlet; count[k] = (count[k] || 0) + 1; return `${x.outlet} (${count[k]} of ${seen[k]})`; };
  const items = rows.map((x) => {
    const entries = Object.entries(x.cells).filter(([, c]) => c.ratio != null);
    if (!entries.length) return null;
    const [wk, wc] = entries.reduce((a, b) => (b[1].ratio < a[1].ratio ? b : a));
    const [bk, bc] = entries.reduce((a, b) => (b[1].ratio > a[1].ratio ? b : a));
    const tone = wc.ratio < 0.6 ? "bad" : wc.ratio < 0.85 ? "warn" : bc.ratio > 1.15 ? "good" : "ok";
    return { x, name: label(x), tone, k: tone === "good" ? bk : wk, c: tone === "good" ? bc : wc, score: wc.ratio };
  }).filter(Boolean);
  const need = items.filter((i) => i.tone === "bad" || i.tone === "warn").sort((a, b) => a.score - b.score);
  const good = items.filter((i) => i.tone === "good").sort((a, b) => b.c.ratio - a.c.ratio).slice(0, 2);
  const fine = items.length - need.length;
  const pill = { bad: "Needs attention", warn: "Keep an eye on it", good: "Doing well" };
  const card = (i) => {
    const pct = Math.min(i.c.ratio, 1.5) / 1.5 * 100;
    const num = Object.entries(i.x.cells).map(([k, c]) => k === "seen" ? `Views a day: ${Math.round(c.rate)} now, ${Math.round(c.typical)} before` : `${OC_STEP[k][0]}: ${CONSULT_PCT(c.rate)}% here, ${CONSULT_PCT(c.typical)}% at your other outlets`).join("<br>");
    return `<div class="oc oc-${i.tone}"><div class="oc-top"><span class="oc-pill">${pill[i.tone]}</span><span class="oc-app">${names[i.x.platform]}</span></div>
      <h5>${esc(i.name)}</h5><p>${esc(ocSentence(i.k, i.c.ratio, i.tone === "good"))}</p>
      <div class="oc-bar" title="The line marks your other outlets"><i style="width:${pct.toFixed(0)}%"></i><b></b></div><small class="oc-key"><span>This outlet</span><span>Your other outlets</span></small>
      ${i.tone !== "good" ? `<div class="oc-tip"><span>💡</span>${esc(OC_STEP[i.k][1])}</div>` : ""}
      <details class="oc-num"><summary>Show numbers</summary><div>${num}</div></details></div>`;
  };
  const angry = rows.filter((x) => x.discount != null && x.conv && f.typical?.[x.platform]?.discount != null && x.discount > f.typical[x.platform].discount && x.conv.ratio < 0.85).length;
  const head = need.length ? `<h4 class="act-sub">Outlets to look at first</h4>` : `<h4 class="act-sub">Your outlets</h4>`;
  const body = need.length ? `<div class="oc-grid">${need.slice(0, 6).map(card).join("")}${good.map(card).join("")}</div>${need.length > 6 ? `<p class="muted">And ${need.length - 6} more. See the detailed view below.</p>` : ""}`
    : `<div class="oc-all"><span>🎉</span><div><b>No outlet is falling behind.</b> Every outlet is close to, or better than, your others.</div></div>${good.length ? `<div class="oc-grid">${good.map(card).join("")}</div>` : ""}`;
  const disc = angry ? `<div class="oc-note"><span>🏷️</span><div><b>${angry} outlet${angry > 1 ? "s give" : " gives"} more discount than your others but still win fewer orders.</b> A bigger discount is not buying more orders there.</div></div>` : "";
  return `${head}${body}${need.length && fine > 0 ? `<p class="muted oc-fine">${fine} other outlet${fine > 1 ? "s are" : " is"} doing fine.</p>` : ""}${disc}
    <details class="oc-detail"><summary>Detailed view with all the numbers</summary>${consultHeat(f)}${consultScatter(f)}</details>`;
}

function consultCard(c) {
  return `<div class="cons-card">
    <div class="cons-head"><b>${esc(c.client)}</b><span class="pill ${c.status === "sent" ? "ok" : c.status === "failed" ? "bad" : ""}">${esc(CONSULT_STATUS[c.status] || c.status)}</span>
      <span class="muted">${c.sent_at ? `sent ${timeAgo(c.sent_at)}` : `built ${timeAgo(c.created_at)}`}${c.status === "failed" ? ` · tried ${c.tries} time${c.tries === 1 ? "" : "s"}` : ""}</span>
      ${c.link ? (c.link_live ? `<a class="btn light" href="${esc(c.link)}" target="_blank" rel="noopener">Open owner's page</a>` : '<span class="muted">Owner\'s page expired</span>') : ""}</div>
    ${c.error ? `<p class="ov-bad">${esc(c.error)}</p>` : ""}${c.missing ? `<p class="muted">Figures still missing when built: ${esc(c.missing)}</p>` : ""}
    ${consultPicture(c.funnel)}
    ${c.plan?.title ? `<div class="cons-plan"><h4 class="act-sub">${esc(c.plan.title)}</h4><ul>${c.plan.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      ${c.plan_status === "proposed" ? `<button class="btn blue" data-plan="${c.plan.id}" data-act="start">Owner started it today</button> <button class="btn light" data-plan="${c.plan.id}" data-act="dismiss">Dismiss</button>`
        : c.plan_status === "running" ? `<span class="muted">Running.</span> <button class="btn light" data-plan="${c.plan.id}" data-act="dismiss">Stop the plan</button>` : ""}</div>` : ""}
    <div class="cons-cols"><div><h4 class="act-sub">WhatsApp</h4><pre class="cons-msg">${esc(c.text)}</pre></div>
      <div><h4 class="act-sub">Everything found (${c.findings.length})</h4>${c.findings.length ? `<ul class="cons-list">${c.findings.map((f) => `<li class="cons-${f.level}">
        <span class="cons-dot" title="${esc(CONSULT_LEVEL[f.level] || "")}"></span><div><b>${esc(f.outlet)}</b> <span class="muted">${esc(f.platform)} · ${esc(f.rule)}${f.rupees != null ? ` · ₹${Math.round(f.rupees).toLocaleString("en-IN")} at stake` : ""}${f.repeat ? " · told earlier" : ""}</span><br>${esc(f.problem)} <i>${esc(f.when)}: ${esc(f.action)}</i></div></li>`).join("")}</ul>` : '<p class="muted">Nothing crossed a threshold.</p>'}
        <details><summary class="muted">Email text</summary><pre class="cons-msg">${esc(c.email_text)}</pre></details></div></div></div>`;
}

async function consultAdvice() {
  const d = await api("/staff/consultations/advice", { days: 60 });
  const count = (r) => d.advice.filter((a) => a.result === r).length;
  $("#consBody").innerHTML = `<div class="act-tiles">${["worked", "not_yet", "unclear", "pending"].map((r) => `<div class="act-tile"><span class="muted">${CONSULT_RESULT[r]}</span><b>${count(r)}</b></div>`).join("")}</div>
    ${d.advice.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Given</th><th>Client / outlet</th><th>Advice</th><th class="num">₹ at stake</th><th>Result</th></tr></thead><tbody>
      ${d.advice.map((a) => `<tr><td class="nowrap">${esc(a.given_on)}<br><span class="muted">check ${esc(a.due)}</span></td><td>${esc(a.client)}<br><span class="muted">${esc(a.outlet)} · ${esc(a.platform)}</span></td>
        <td>${esc(a.problem)}<br><i>${esc(a.action)}</i></td><td class="num">${a.rupees != null ? `₹${Math.round(a.rupees).toLocaleString("en-IN")}` : "—"}</td>
        <td><span class="pill ${a.result === "worked" ? "ok" : a.result === "not_yet" ? "bad" : ""}">${CONSULT_RESULT[a.result]}</span><br><span class="muted">${esc(a.result_text)}</span></td></tr>`).join("")}
    </tbody></table></div>` : '<p class="muted">No advice sent in the last 60 days.</p>'}`;
}

// The menu report: one outlet on one app. A score, the three fixes worth the most, and whether to spend more on ads yet.
async function consultMenu() {
  const cur = state.brands.find((x) => x.id === state.brandId), body = $("#consBody");
  if (!cur) { body.innerHTML = '<p class="muted">Pick a client at the top of the page.</p>'; return; }
  const { outlets } = await api("/staff/consultations/menu", { client: cur.client_id });
  if (!outlets.length) { body.innerHTML = '<p class="muted">This client has no outlets yet.</p>'; return; }
  if (!outlets.some((o) => o.id === consultState.outlet)) consultState.outlet = outlets[0].id;
  $("#consPick").innerHTML = `<select id="menuOutlet">${outlets.map((o) => `<option value="${o.id}" ${o.id === consultState.outlet ? "selected" : ""}>${esc(o.name)}</option>`).join("")}</select>
    <select id="menuApp">${[["zomato", "Zomato"], ["swiggy", "Swiggy"]].map(([k, n]) => `<option value="${k}" ${k === consultState.app ? "selected" : ""}>${n}</option>`).join("")}</select>
    <button class="btn light" id="menuRead">Read menu now</button>`;
  const ask = { outlet: consultState.outlet, platform: consultState.app };
  const compare = async (read) => {
    const box = $("#menuCompare");
    if (!box) return;
    box.innerHTML = `<p class="muted">${read ? "Reading competitor menus…" : "Loading…"}</p>`;
    try {
      const c = read ? await apiJSON("/staff/consultations/menu", "POST", { ...ask, compare: true }) : await api("/staff/consultations/menu", { ...ask, compare: 1 });
      box.innerHTML = menuCompareHtml(c);
    } catch (err) { box.innerHTML = `<p class="muted">${esc(userMessage(err))}</p>`; }
  };
  const show = (d) => {
    body.innerHTML = menuReportHtml(d) + (consultState.app === "zomato"
      ? '<h4 class="act-sub">Against your competitors</h4><button class="btn blue" id="menuRivals">Compare menus</button><div id="menuCompare"></div>' : "");
    if ($("#menuRivals")) { $("#menuRivals").onclick = () => compare(true); compare(false); }
  };
  $("#menuOutlet").onchange = (e) => { consultState.outlet = Number(e.target.value); consultMenu(); };
  $("#menuApp").onchange = (e) => { consultState.app = e.target.value; consultMenu(); };
  $("#menuRead").onclick = async (e) => {
    e.target.disabled = true; e.target.textContent = "Reading…";
    body.innerHTML = '<p class="muted">Reading the menu from the app…</p>';
    try { show(await apiJSON("/staff/consultations/menu", "POST", ask)); }
    catch (err) { body.innerHTML = `<p class="muted">${esc(userMessage(err))}</p>`; }
    e.target.disabled = false; e.target.textContent = "Read menu now";
  };
  show(await api("/staff/consultations/menu", ask));
}

function menuReportHtml(d) {
  const m = d.menu;
  if (!m) return '<p class="muted">No menu has been read for this outlet on this app yet. Press <b>Read menu now</b>.</p>';
  const z = d.zomato, score = z ? z.score : null;
  const colour = score < 50 ? "#e5584d" : score < 70 ? "#f0a020" : "#2e9e5f", len = 2 * Math.PI * 54;
  const ring = score == null ? "" : `<svg width="132" height="132" viewBox="0 0 132 132" role="img" aria-label="Zomato menu score"><circle cx="66" cy="66" r="54" fill="none" stroke="#e8edf4" stroke-width="12"/>
    <circle cx="66" cy="66" r="54" fill="none" stroke="${colour}" stroke-width="12" stroke-linecap="round" stroke-dasharray="${(len * score / 100).toFixed(0)} ${len.toFixed(0)}" transform="rotate(-90 66 66)"/>
    <text x="66" y="72" text-anchor="middle" font-size="34" font-weight="700" fill="#0f172a">${score}%</text><text x="66" y="92" text-anchor="middle" font-size="11" fill="#64748b">Zomato score</text></svg>`;
  const head = z?.area_top != null ? (z.area_top > z.score ? `${z.area_top - z.score} points behind the top restaurants near you` : "Level with the top restaurants near you") : "Your menu";
  const fixes = m.fixes.map((f, i) => `<div class="mr-fix"><span class="mr-n">${i + 1}</span><b>${esc(f.title)}</b><p>${esc(f.why)}</p>
    ${f.dishes.length ? `<details><summary>Show the list</summary><div>${f.dishes.map(esc).join("<br>")}</div></details>` : ""}</div>`).join("");
  const c = m.cart;
  const figures = [c.rate != null ? `${(c.rate * 100).toFixed(0)} of every 100 people who open your menu add to cart${c.usual ? `, against ${(c.usual * 100).toFixed(0)} at ${c.against}` : ""}.` : "",
    c.ad_week ? `Ad spend now: about ₹${c.ad_week.toLocaleString("en-IN")} a week.` : ""].filter(Boolean).join(" ");
  return `<div class="mr">
    <div class="mr-hero">${ring}<div><h3>${head}</h3><div class="muted">${esc(m.name)} · ${m.dishes} dishes · read ${new Date(m.read_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</div></div></div>
    ${fixes ? `<h4 class="act-sub">To complete your menu</h4><div class="mr-grid">${fixes}</div>` : ""}
    <div class="mr-ads mr-${m.ads.tone}"><span>${m.ads.tone === "good" ? "🟢" : m.ads.tone === "warn" ? "🟠" : "🔴"}</span><div><b>${esc(m.ads.title)}</b><p>${esc(m.ads.why)}</p><small class="muted">${esc(figures)}</small></div></div>
</div>`;
}

// You against the competitors this outlet tracks: only figures counted from the menus, and what they sell that you don't.
function menuCompareHtml(c) {
  if (!c.rivals.length) return '<p class="muted">No competitors are tracked for this outlet yet. Add them on the Competitors page, then compare here.</p>';
  const pct = (v) => `${Math.round(v * 100)}%`;
  const row = (r, us) => `<tr class="${us ? "h-typ" : ""}"><td>${us ? "You" : esc(r.name)}</td>
    ${r.facts ? `<td>${r.facts.dishes}</td><td>${pct(r.facts.addon)}</td><td>${pct(r.facts.desc)}</td><td>${pct(r.facts.photo)}</td><td>${r.facts.price != null ? `₹${r.facts.price}` : "–"}</td>` : '<td colspan="5" class="muted">menu not read yet</td>'}<td>${r.rating ?? "–"}</td></tr>`;
  const missing = c.missing?.length ? `<h4 class="act-sub">They sell these, you don't</h4><ul class="mr-says">${c.missing.map((m) => `<li><b>${esc(m.kind)}</b>: ${m.at} of ${c.rivals.length} competitors</li>`).join("")}</ul>` : "";
  return `<div class="table-wrap"><table class="heat"><thead><tr><th>Restaurant</th><th>Dishes</th><th>With add-ons</th><th>With description</th><th>With photo</th><th>Middle price</th><th>Rating</th></tr></thead>
    <tbody>${c.us ? row(c.us, true) : ""}${c.rivals.map((r) => row(r)).join("")}</tbody></table></div>${missing}
    <p class="muted">Counted from each menu as the app shows it.${c.waiting ? ` ${c.waiting} more menus to read: press Compare again.` : ""}</p>`;
}

// The pitch report's choices: which restaurants from the search to set the prospect beside. Wrong matches are unticked here.
function pitchPickHtml(found, pick) {
  const us = found.find((f) => f.res_id === pick.id);
  return `<div class="card"><h4 class="act-sub">Pitch report for ${esc(us.name)}</h4>
    <p class="muted">A PDF to send them, with no score or flag. Tick up to 9 restaurants to set beside it, and untick any that don't belong.</p>
    <div class="ld-rivals">${found.filter((f) => f.res_id !== pick.id).map((f) => `<label><input type="checkbox" data-rival="${esc(f.res_id)}" ${pick.rivals.includes(f.res_id) ? "checked" : ""}> ${esc(f.name)}${f.client ? ' <span class="muted">(our client)</span>' : ""} <span class="muted">${f.distance_km != null ? `${f.distance_km} km` : ""}</span></label>`).join("")}</div>
    <div class="act-pick"><button class="btn blue" id="ldMake">Make the PDF</button><button class="btn light" id="ldCancel">Close</button></div></div>`;
}

// Find new clients: restaurants of a cuisine around a place, weak menus and big order totals first. For our team only.
function leadRowsHtml(found, rows) {
  const list = found.map((f) => ({ ...f, ...(rows[f.res_id] || {}) }));
  const rank = (r) => (r.client ? 3 : r.flag === "weak" ? 0 : r.flag === "fine" ? 1 : 2);
  list.sort((a, b) => rank(a) - rank(b) || (b.orders || 0) - (a.orders || 0));
  const flag = (r) => r.client ? '<span class="muted">Already a client</span>' : r.flag === "weak" ? '<b class="ld-weak">Needs work</b>' : r.flag === "fine" ? '<span class="ld-fine">Looks fine</span>'
    : r.dishes === null ? '<span class="muted">Menu too short</span>' : '<span class="muted">Not read yet</span>';
  return `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Restaurant</th><th>Menu</th><th class="num">Orders, 12 months</th><th class="num">Rating</th><th class="num">Dishes</th><th class="num">Middle price</th><th>Missing</th><th class="num">km</th><th></th></tr></thead><tbody>
    ${list.map((r) => `<tr><td><b>${esc(r.name)}</b><br><span class="muted">ID ${esc(r.res_id)}</span></td><td>${flag(r)}</td>
      <td class="num">${esc(r.orders_12m || "–")}</td><td class="num">${r.rating ?? "–"}</td><td class="num">${r.dishes ?? "–"}</td><td class="num">${r.price != null ? `₹${r.price}` : "–"}</td>
      <td>${esc((r.gaps || []).join(", ") || "–")}</td><td class="num">${r.distance_km ?? "–"}</td><td>${r.client || r.dishes == null ? "" : `<button class="btn light" data-pitch="${esc(r.res_id)}">Pitch report</button>`}</td></tr>`).join("")}</tbody></table></div>`;
}

// the line under the search: a spinner while something is being fetched, and grey rows until there is a list to show
const leadNoteHtml = (st) => (st.busy ? `<span class="comp-loading"><span class="comp-spin"></span>${esc(st.note)}</span>` : esc(st.note));
const leadListHtml = (st) => (st.found.length ? leadRowsHtml(st.found, st.rows)
  : st.busy ? `<div class="ld ld-rows">${'<i style="height:38px"></i>'.repeat(4)}</div>` : "");

async function consultLeads() {
  const body = $("#consBody"), st = leadState;
  $("#consPick").innerHTML = "";
  body.innerHTML = `<p class="muted">Restaurants on Zomato that could use our help. <b>For our team only:</b> the menu flag is our estimate, and about 1 "Needs work" in 4 is wrong. Don't show it to the restaurant.</p>
    <form id="ldFind" class="act-pick"><input id="ldArea" placeholder="Area, e.g. Hauz Khas" value="${esc(st.area)}" aria-label="Area"><input id="ldCuisine" placeholder="Cuisine, e.g. biryani" value="${esc(st.cuisine)}" aria-label="Cuisine"><button class="btn blue">Find area</button></form>
    <div id="ldPlaces" class="ld-places">${st.places.map((p, i) => `<button class="btn light ld-place${i === st.picked ? " on" : ""}" data-place="${i}">${esc(p.title)}<small>${esc(p.address)}</small></button>`).join("")}</div>
    <p class="muted" id="ldNote">${leadNoteHtml(st)}</p>
    <div id="ldPitch">${st.pitch ? pitchPickHtml(st.found, st.pitch) : ""}</div>
    <div id="ldRows">${leadListHtml(st)}</div>`;
  const draw = () => {
    if (consultState.tab !== "leads" || !$("#ldRows")) return;
    $("#ldNote").innerHTML = leadNoteHtml(st);
    $("#ldPitch").innerHTML = st.pitch ? pitchPickHtml(st.found, st.pitch) : "";
    $("#ldRows").innerHTML = leadListHtml(st);
  };
  const readAll = async (job) => {
    let left = st.found.filter((f) => !f.client).map((f) => f.res_id);
    const total = left.length;
    while (left.length && consultState.tab === "leads" && job === st.job) {
      st.note = `Reading menus: ${total - left.length} of ${total}. Stay on this page.`; draw();
      const got = await apiJSON("/staff/consultations/leads", "POST", { spot: st.spot, res_ids: left });
      if (job !== st.job) return;  // a newer search has taken over
      got.rows.forEach((r) => { st.rows[r.res_id] = r; });
      st.failed += got.failed.length; left = got.left;
    }
    st.note = `${total - left.length} of ${total} menus read${st.failed ? `, ${st.failed} couldn't be read` : ""}. Weak menus with the most orders are first.`;
  };
  // a new search or another area takes over from whatever is still being read
  const run = async (work) => {
    const job = ++st.job;
    st.busy = true;
    try { await work(job); } catch (err) { if (job === st.job) st.note = userMessage(err); }
    if (job === st.job) { st.busy = false; draw(); }
  };
  $("#ldFind").onsubmit = (e) => {
    e.preventDefault();
    st.area = $("#ldArea").value.trim(); st.cuisine = $("#ldCuisine").value.trim();
    if (st.area.length < 3 || !st.cuisine) { st.note = "Type an area and a cuisine."; return draw(); }
    run(async (job) => {
      st.note = "Looking for the area…"; draw();
      const places = (await api("/staff/consultations/leads", { q: st.area })).places.slice(0, 6);
      if (job !== st.job) return;
      st.places = places; st.picked = -1;
      st.note = st.places.length ? "Pick the place." : "Zomato found no such place.";
      if (consultState.tab === "leads") consultLeads();
    });
  };
  $("#ldPlaces").onclick = (e) => {
    const b = e.target.closest("[data-place]");
    if (!b) return;
    st.cuisine = $("#ldCuisine").value.trim();
    st.picked = Number(b.dataset.place);
    $("#ldPlaces").querySelectorAll("[data-place]").forEach((x) => x.classList.toggle("on", x === b));
    run(async (job) => {
      st.note = "Searching…"; st.pitch = null; st.found = []; st.rows = {}; st.failed = 0; draw();
      const got = await apiJSON("/staff/consultations/leads", "POST", { pick: st.places[Number(b.dataset.place)].pick, cuisine: st.cuisine });
      if (job !== st.job) return;
      st.spot = got.spot; st.found = got.restaurants;
      if (!st.found.length) { st.note = "No restaurants found for that cuisine there."; return; }
      await readAll(job);
    });
  };
  $("#ldRows").onclick = (e) => {
    const b = e.target.closest("[data-pitch]");
    if (!b) return;
    if (st.busy) { st.note = "Wait for the menus to be read."; return draw(); }
    const us = st.found.find((f) => f.res_id === b.dataset.pitch);
    // nearest in the app's order, leaving out our clients and the same restaurant's other listings
    st.pitch = { id: us.res_id, rivals: st.found.filter((f) => f.res_id !== us.res_id && !f.client && f.name !== us.name).slice(0, 9).map((f) => f.res_id) };
    draw();
    $("#ldPitch").scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  $("#ldPitch").onchange = (e) => {
    const box = e.target.closest("[data-rival]");
    if (!box) return;
    if (box.checked && st.pitch.rivals.length >= 9) { box.checked = false; st.note = "Nine at most. Untick one first."; $("#ldNote").textContent = st.note; return; }
    st.pitch.rivals = box.checked ? [...st.pitch.rivals, box.dataset.rival] : st.pitch.rivals.filter((i) => i !== box.dataset.rival);
  };
  $("#ldPitch").onclick = (e) => {
    if (e.target.id === "ldCancel") { st.pitch = null; return draw(); }
    if (e.target.id !== "ldMake" || st.busy) return;
    const { id, rivals } = st.pitch;
    if (!rivals.length) { st.note = "Tick at least one restaurant."; return draw(); }
    run(async () => {
      st.note = "Making the report… this can take a minute."; draw();
      let left = [id, ...rivals];  // any not read yet, or read over a week ago
      while (left.length) left = (await apiJSON("/staff/consultations/leads", "POST", { spot: st.spot, res_ids: left })).left;
      const res = await apiFetch(new URL(`${API}/staff/consultations/pitch`, location.origin), { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ spot: st.spot, res_id: id, rivals }) });
      if (!res.ok) throw userError((await res.json().catch(() => ({}))).detail || "The report couldn't be made right now. Please try again.");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") || "")?.[1] || "pitch-report.pdf";
      a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      st.note = "Report downloaded. Open it and check it before sending.";
    });
  };
}

async function consultSettings(page) {
  const d = await api("/staff/consultations/settings");
  $("#consBody").innerHTML = `<p class="muted">Switched-on clients get the message every morning, with no one approving it. Empty WhatsApp or email = the client's contact phone or email.</p>
    <div class="table-wrap"><table class="ov-table"><thead><tr><th>Client</th><th>On</th><th>WhatsApp</th><th>Email</th><th>Voice note</th><th></th></tr></thead><tbody>
    ${d.clients.map((c) => `<tr data-cons-client="${c.client}"><td><b>${esc(c.name)}</b></td><td><input type="checkbox" data-f="is_active" ${c.is_active ? "checked" : ""}></td>
      <td><input data-f="whatsapp" value="${esc(c.whatsapp)}" placeholder="${esc(c.contact_phone || "no contact phone")}"></td>
      <td><input data-f="email" value="${esc(c.email)}" placeholder="${esc(c.contact_email || "no contact email")}"></td>
      <td><select data-f="voice"><option value="en" ${c.voice === "en" ? "selected" : ""}>English first</option><option value="hi" ${c.voice === "hi" ? "selected" : ""}>Hindi first</option></select></td>
      <td><button class="btn light" data-cons-save>Save</button></td></tr>`).join("")}
    </tbody></table></div>`;
  $("#consBody").querySelectorAll("[data-cons-save]").forEach((b) => b.addEventListener("click", async () => {
    const tr = b.closest("tr"), body = { client: Number(tr.dataset.consClient) };
    tr.querySelectorAll("[data-f]").forEach((i) => { body[i.dataset.f] = i.type === "checkbox" ? i.checked : i.value; });
    b.disabled = true;
    try { await apiJSON("/staff/consultations/settings", "PUT", body); toast("Saved"); }
    catch (err) { toast(userMessage(err)); }
    b.disabled = false;
  }));
}

// ---------- staff: coupons running on Zomato / Swiggy for our outlets, what should be running, and what changed ----------
const discountsView = { platform: "", problems: false };

async function renderDiscounts(page) {
  const d = await api("/staff/discounts", menuPage.brand ? { brand: menuPage.brand } : {});
  brandPicker(d.brands);
  const brand = d.brands.find((x) => x.id === menuPage.brand);
  const PN = { zomato: "Zomato", swiggy: "Swiggy" };
  const offerLine = (o) => `<div>${o.code ? `<b>${esc(o.code)}</b> ` : ""}<span class="muted">${esc(o.text)}</span></div>`;
  const rows = d.rows.filter((r) => (!discountsView.platform || r.platform === discountsView.platform) && (!discountsView.problems || r.missing));
  const s = d.summary;
  page.innerHTML = `<p class="muted">Coupons are read from the apps and the partner dashboard. Ops are alerted when a coupon that was running goes missing or is removed.</p>
    <div class="act-tiles"><div class="act-tile"><span class="muted">Outlets read</span><b>${s.outlets_checked} / ${s.outlets_listed}</b></div>
      <div class="act-tile"><span class="muted">Coupons missing</span><b style="${s.missing ? "color:var(--red)" : ""}">${s.missing}</b></div>
      <div class="act-tile"><span class="muted">Last check</span><b>${s.last_check ? timeAgo(s.last_check) : "never"}</b></div></div>
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Outlets</h3>
      <div><select id="dscPlatform"><option value="">Both platforms</option><option value="zomato">Zomato</option><option value="swiggy">Swiggy</option></select>
      <label style="margin-left:10px"><input type="checkbox" id="dscProblems"> Only outlets with a missing coupon</label></div></div>
      ${rows.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Outlet</th><th>Running now</th><th>Meant to run (▸ set on the partner dashboard, ✓ on the menu page, ○ not on the menu page)</th><th>Checked</th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td><b>${esc(r.outlet)}</b><div class="muted">${PN[r.platform]}${r.res_id ? ` · ID ${esc(r.res_id)}` : ""}</div></td>
        <td>${r.checked_at ? (r.offers.length ? r.offers.map(offerLine).join("") : '<span class="muted">No offers shown</span>') : '<span class="muted">not read yet</span>'}</td>
        <td>${(r.partner || []).map((x) => `<div class="${x.showing === false ? "" : "muted"}" style="${x.showing === false ? "color:#b7791f;font-weight:600" : ""}" title="Set on the partner dashboard${x.end ? `, until ${x.end}` : ""}${x.showing === false ? ". Not on the menu page for our test customer. The menu page lists only a few offers, so it may still show in the cart" : x.showing ? ". On the menu page" : ""}">${x.showing === false ? "○ " : x.showing ? "✓ " : "▸ "}${esc(x.text)}${x.tag ? ` · ${esc(x.tag)}` : ""}${x.showing === false ? " — not on the menu page" : ""}</div>`).join("")}
          ${r.expected.map((e) => `<div style="${e.missing ? "color:var(--red);font-weight:600" : e.is_active ? "" : "opacity:.5"}">
            ${e.missing ? "⚠ " : ""}${e.code ? `<b>${esc(e.code)}</b> ` : ""}${esc(e.text)}${e.missing ? " — not running" : e.is_active ? "" : " (ended)"}
            <button class="btn light" data-toggle="${e.id}|${e.is_active ? 0 : 1}" style="padding:0 6px">${e.is_active ? "Ended" : "Resume"}</button>
            <button class="btn light" data-del="${e.id}" style="padding:0 6px" title="Remove from the list">✕</button></div>`).join("") || '<span class="muted">nothing listed yet</span>'}
</td>
        <td class="nowrap">${r.checked_at ? timeAgo(r.checked_at) : "—"}${r.changed_at ? `<div class="muted">changed ${timeAgo(r.changed_at)}</div>` : ""}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="muted" style="margin:12px 0">${brand || d.brands.length ? "Nothing to show for this brand." : "No restaurant is being watched. Press Choose restaurants to pick them."}</p>`}</div>
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Recent changes</h3></div>
      ${d.changes.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>When</th><th>Outlet</th><th></th><th>Offer</th></tr></thead><tbody>
      ${d.changes.map((c) => `<tr><td class="nowrap">${timeAgo(c.seen_at)}</td><td>${esc(c.outlet)} <span class="muted">${PN[c.platform]}</span></td>
        <td style="${c.kind === "removed" ? "color:var(--red);font-weight:600" : "color:#12a150"}">${c.kind === "removed" ? "Removed" : "Added"}</td>
        <td>${c.code ? `<b>${esc(c.code)}</b> ` : ""}<span class="muted">${esc(c.text)}</span></td></tr>`).join("")}</tbody></table></div>` : '<p class="muted" style="margin:12px 0">No changes seen yet.</p>'}</div>`;
  const again = () => renderDiscounts(page);
  const fail = (err) => toast(`Couldn't save: ${userMessage(err)}`);
  page.querySelector("#dscPlatform").value = discountsView.platform;
  page.querySelector("#dscProblems").checked = discountsView.problems;
  page.querySelector("#dscPlatform").addEventListener("change", (e) => { discountsView.platform = e.target.value; again(); });
  page.querySelector("#dscProblems").addEventListener("change", (e) => { discountsView.problems = e.target.checked; again(); });
  page.querySelectorAll("[data-toggle]").forEach((b) => b.addEventListener("click", async () => {
    const [id, on] = b.dataset.toggle.split("|");
    try { await apiJSON(`/staff/discounts/expected/${id}`, "POST", { is_active: on === "1" }); again(); } catch (err) { fail(err); }
  }));
  page.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
    try { await api(`/staff/discounts/expected/${b.dataset.del}`, {}, { method: "DELETE" }); again(); } catch (err) { fail(err); }
  }));
}

// ---------- staff: menu damage found by the collector ----------
const menuPage = { brand: 0, outlet: 0, choosing: false, tab: "menu" };  // brand: 0 is all brands; outlet: the one opened

// the one brand picker of the page, for the Menu and Discounts tabs. brands: [{id, name}] being watched
function brandPicker(brands) {
  const el = $("#brandPick");
  if (!el) return;
  if (menuPage.brand && !brands.some((b) => b.id === menuPage.brand)) menuPage.brand = 0;
  el.innerHTML = `<select id="brandSel" aria-label="Brand"><option value="0">All brands</option>${brands.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("")}</select>`;
  el.querySelector("select").value = String(menuPage.brand);
  el.querySelector("select").onchange = (e) => { Object.assign(menuPage, { brand: Number(e.target.value), outlet: 0 }); render(); };
}
const LOST = { photo: "Photo removed", desc: "Description removed", addon: "Add-ons removed", gone: "Dish not showing", price: "Price changed" };

// an outlet's name without the brand in it, however the brand is spelled there
function outletTitle(o) {
  const plain = (t) => t.toLowerCase().replace(/[^a-z0-9]/g, "");
  return o.name.split(" · ").filter((part) => plain(part) !== plain(o.brand)).join(" · ") || o.name;
}

// red: something is missing or changed. green: all good. grey: no menu of it has been read yet
// one row per brand (or per outlet inside a brand): the whole row is tinted, the counts sit in columns, a click opens the detail
function menuRow(attr, title, rows, withOutlets) {
  const read = rows.filter((r) => r.checked_at), bad = rows.filter((r) => r.no_photo || r.no_desc || r.changes);
  const state_ = bad.length ? "bad" : read.length ? "good" : "none";
  const app = (p) => {
    const read_ = rows.map((r) => r.apps[p]).filter(Boolean);
    if (!read_.length) return '<span class="muted">Not read</span>';
    const total = (k) => read_.reduce((n, a) => n + a[k], 0);
    const wrong = [total("changes") && `${total("changes")} changed`, total("no_photo") && `${total("no_photo")} no photo`, total("no_desc") && `${total("no_desc")} no description`].filter(Boolean);
    return wrong.length ? `<span class="mn-wrong">${wrong.join(" · ")}</span>` : '<span class="mn-fine">All good</span>';
  };
  // Zomato's own menu score: one outlet's, or the average of those the brand has a score for
  const sc = rows.map((r) => r.zomato_score).filter(Boolean);
  const score = sc.length ? `<b class="mn-sc" title="Zomato menu score${sc.length > 1 ? `, average of ${sc.length} of ${rows.length} outlets` : ""}${sc[0].top && sc.length === 1 ? ` · top nearby ${sc[0].top}` : ""}">${Math.round(sc.reduce((n, x) => n + x.score, 0) / sc.length)}</b>` : '<span class="muted">–</span>';
  return `<tr class="mn-row mn-${state_}" ${attr}><td class="mn-name"><b>${esc(title)}</b></td>
    ${withOutlets ? `<td class="num">${rows.length}${bad.length ? ` <span class="mn-wrong">· ${bad.length} red</span>` : ""}</td>` : ""}<td class="num">${score}</td><td>${app("zomato")}</td><td>${app("swiggy")}</td></tr>`;
}

function menuTable(rowsHtml, withOutlets) {
  const logo = (p, n) => `<img class="pill-icon" src="assets/${p}.png" alt="${n}" title="${n}"> ${n}`;
  return `<div class="table-wrap"><table class="mn-table"><thead><tr><th>${withOutlets ? "Brand" : "Outlet"}</th>${withOutlets ? '<th class="num">Outlets</th>' : ""}<th class="num" title="Zomato's own menu score">Zomato score</th>
    <th>${logo("zomato", "Zomato")}</th><th>${logo("swiggy", "Swiggy")}</th></tr></thead><tbody>${rowsHtml}</tbody></table></div>`;
}

// one page for both, with one list of restaurants: what the collector checks for coupons and for menus
async function renderInternal(page) {
  const tabs = [["menu", "Menu"], ["prices", "Zomato vs Swiggy prices"], ["discounts", "Discounts"], ["team", "Team alerts"]];
  page.innerHTML = `<div class="page-head"><h2>Menu &amp; Discounts</h2><p class="muted">The menus and coupons customers see on Zomato and Swiggy. Menus are checked at 8 am and 8 pm, coupons every 2 hours. For the Codeonto team only.</p>
    <button class="btn light" id="dlMenuScores" title="The latest saved Zomato menu score of every mapped outlet">Download Zomato menu scores (Excel)</button></div>
    <div class="act-pick act-bar"><div class="seg">${tabs.map(([k, l]) => `<button class="btn ${menuPage.tab === k && !menuPage.choosing ? "blue" : "light"}" data-tab="${k}">${l}</button>`).join("")}</div>
      <span id="brandPick"></span><button class="btn ${menuPage.choosing ? "blue" : "light"}" id="menuChoose">Choose restaurants</button></div><div id="internalBody"><p class="muted">Loading…</p></div>`;
  page.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => { Object.assign(menuPage, { tab: b.dataset.tab, choosing: false }); render(); }));
  $("#dlMenuScores").addEventListener("click", (e) => downloadXlsx(e.currentTarget, "/staff/menu-scores/xlsx", {}, "zomato-menu-scores"));
  page.querySelector("#menuChoose").onclick = () => { menuPage.choosing = true; render(); };
  const body = page.querySelector("#internalBody");
  if (menuPage.choosing || menuPage.tab === "menu") await renderMenuPage(body);
  else if (menuPage.tab === "prices") await renderMenuPrices(body);
  else if (menuPage.tab === "discounts") await renderDiscounts(body);
  else await renderTeamNumbers(body);
}

// our own team's WhatsApp numbers; clients never see these (their recipients are under Alerts settings)
async function renderTeamNumbers(body) {
  const d = await api("/staff/team-numbers");
  const blank = { phone: "", name: "", all_brands: false, team: "", brand_ids: [] };
  const teamName = (code) => d.teams.find((t) => t.code === code)?.name || code;
  const said = (n) => (n.all_brands ? "All brands" : [n.team && `${teamName(n.team)} team`, n.brands.length && plural(n.brands.length, "brand")].filter(Boolean).join(" + ") || "Choose a team or brands");
  body.innerHTML = `<div class="card"><p class="muted">These numbers get a WhatsApp message after each menu check that found something lost, with the worst outlets and a PDF of every dish, and one when a coupon goes missing. Each gets only the team or brands chosen under it. For the Codeonto team only.</p>
    <div id="teamRows"></div>
    <div class="btn-row"><button class="btn light" id="teamAdd">+ Add number</button><button class="btn blue" id="teamSave">Save</button></div></div>`;
  const rows = body.querySelector("#teamRows"), picks = new Map();  // each row -> what its picker has chosen
  const add = (n, open) => {
    const el = document.createElement("div");
    el.className = "mn-team";
    el.innerHTML = `<div class="mn-noterow"><input type="tel" name="phone" placeholder="WhatsApp number" aria-label="WhatsApp number" value="${esc(n.phone)}">
      <input type="text" name="name" maxlength="80" placeholder="Name" aria-label="Name" value="${esc(n.name)}">${n.phone ? '<button class="btn light" data-test title="Sends what the menu checks of the last 24 hours found, to the saved team or brands">Send a test now</button>' : ""}<button class="btn light" data-drop title="Remove">✕</button></div>
      <details class="mn-pick" ${open ? "open" : ""}><summary></summary><div class="rc-pick"></div></details>`;
    rows.append(el);
    const read = rcBrandPicker(el.querySelector(".rc-pick"), d.brands, d.teams, n.all_brands, n.team, n.brand_ids);
    const draw = () => { el.querySelector("summary").textContent = said(read()); };
    picks.set(el, read);
    el.addEventListener("change", draw);
    draw();
  };
  if (d.numbers.length) d.numbers.forEach((n) => add(n)); else add(blank, true);
  body.querySelector("#teamAdd").onclick = () => add(blank, true);
  rows.onclick = async (e) => {
    e.target.closest("[data-drop]")?.closest(".mn-team").remove();
    const test = e.target.closest("[data-test]");
    if (!test) return;
    test.disabled = true;
    try { await apiJSON("/staff/team-numbers/test", "POST", { phone: test.closest(".mn-team").querySelector('[name="phone"]').value.trim() }); toast("Test sent"); } catch (err) { toast(userMessage(err)); }
    test.disabled = false;
  };
  body.querySelector("#teamSave").onclick = async () => {
    const numbers = [...rows.children].map((r) => {
      const { all_brands, team, brands } = picks.get(r)();
      return { phone: r.querySelector('[name="phone"]').value.trim(), name: r.querySelector('[name="name"]').value, all_brands, team, brand_ids: brands };
    }).filter((n) => n.phone);
    try { await apiJSON("/staff/team-numbers", "POST", { numbers }); toast("Saved"); renderTeamNumbers(body); } catch (err) { toast(userMessage(err)); }
  };
}

// when each app was last read, and how many outlets still have no menu from it (closed, not live, or no spot found)
function menuChecked(d) {
  const at = (t) => new Date(t).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });
  return ["zomato", "swiggy"].map((p) => {
    const a = (d.by_app || {})[p] || {}, name = p === "zomato" ? "Zomato" : "Swiggy";
    return a.checked_at ? `<b>${name}</b> checked ${timeAgo(a.checked_at)} (${at(a.checked_at)})${a.unread ? `, <span title="Closed, not live on the app, or no spot found. Run the check again when the outlet is open.">${a.unread} outlet${a.unread === 1 ? "" : "s"} not read yet</span>` : ""}`
      : `<b>${name}</b> not read yet`;
  }).join(" · ") + ".";
}

async function renderMenuPage(page) {
  page.innerHTML = `<div class="card"><div class="act-pick act-bar"><span id="menuPick"></span></div><div id="menuBody"><p class="muted">Loading…</p></div></div>`;
  if (menuPage.choosing) return menuChoose();
  const d = await api("/staff/menu-changes");
  if (!$("#menuBody")) return;
  brandPicker([...new Map(d.outlets.map((o) => [o.brand_id, { id: o.brand_id, name: o.brand }])).values()]);
  const brandId = menuPage.brand;
  const outlets = d.outlets.filter((o) => !brandId || o.brand_id === brandId);
  const outlet = outlets.find((o) => o.id === menuPage.outlet);
  const red = (r) => r.no_photo || r.no_desc || r.changes;
  const back = outlet ? `<button class="btn light" id="menuBack">← ${esc(outlet.brand)} outlets</button>` : brandId ? '<button class="btn light" id="menuBack">← All brands</button>' : "";
  $("#menuPick").innerHTML = back + (d.outlets.length ? `<span class="ex-group"><span class="ex-glabel">Report</span>
    <button class="btn light ex-btn" data-share="file">Download Excel</button><button class="btn light ex-btn" data-share="wa">${EX_ICON.wa}WhatsApp</button><button class="btn light ex-btn" data-share="mail">${EX_ICON.mail}Email</button>
    <button class="btn light ex-btn" data-share="copy">Copy link</button></span>` : "");
  $("#menuPick").querySelectorAll("[data-share]").forEach((b) => b.addEventListener("click", () => shareMenuReport(b.dataset.share, b)));
  if ($("#menuBack")) $("#menuBack").onclick = () => { if (outlet) menuPage.outlet = 0; else menuPage.brand = 0; render(); };
  const checked = !d.outlets.length ? "No restaurant is being watched. Press Choose restaurants to pick them." : d.last_check ? menuChecked(d) : "No menu has been read yet. They turn red or green after the next menu check, at 8 am or 8 pm.";
  if (outlet) return menuOutlet(outlet);
  let table = "", count = 0;
  if (!brandId) {
    const brands = [...new Set(d.outlets.map((o) => o.brand_id))].map((id) => d.outlets.filter((o) => o.brand_id === id));
    brands.sort((a, b) => b.filter(red).length - a.filter(red).length || a[0].brand.localeCompare(b[0].brand));
    count = brands.length;
    table = menuTable(brands.map((rows) => menuRow(`data-brand="${rows[0].brand_id}"`, rows[0].brand, rows, true)).join(""), true);
  } else {
    const list = [...outlets].sort((a, b) => !!red(b) - !!red(a) || a.name.localeCompare(b.name));
    count = list.length;
    table = menuTable(list.map((o) => menuRow(`data-outlet="${o.id}"`, outletTitle(o), [o], false)).join(""), false);
  }
  $("#menuBody").innerHTML = `<p class="muted">${checked}</p>${count ? `<p class="mn-legend"><span class="mn-key mn-bad"></span>Something to fix <span class="mn-key mn-good"></span>All good <span class="mn-key mn-none"></span>Not read yet · click a row for the detail</p>${table}` : d.outlets.length ? '<p class="muted">No outlet of this brand is being watched.</p>' : ""}`;
  $("#menuBody").onclick = (e) => {
    const b = e.target.closest("[data-brand], [data-outlet]");
    if (!b) return;
    if (b.dataset.brand) menuPage.brand = Number(b.dataset.brand); else menuPage.outlet = Number(b.dataset.outlet);
    render();
  };
}

// the same outlet's two menus next to each other: which dishes cost more on one app. A click on an outlet opens its dishes
async function renderMenuPrices(page) {
  const d = await api("/staff/menu-prices");
  if (!page.isConnected) return;
  brandPicker([...new Map([...d.outlets].sort((a, b) => a.brand.localeCompare(b.brand)).map((o) => [o.brand_id, { id: o.brand_id, name: o.brand }])).values()]);
  const rows = d.outlets.filter((o) => !menuPage.brand || o.brand_id === menuPage.brand);
  const read = rows.filter((o) => !Object.keys(o.missing).length), PN = { zomato: "Zomato", swiggy: "Swiggy" };
  const sum = (k) => read.reduce((n, o) => n + o[k], 0);
  const money = (v) => `₹${inr.format(v)}`;
  const state_ = (o) => (Object.keys(o.missing).length || !o.both ? "none" : o.differ ? "bad" : "good");
  const why = (o) => Object.entries(o.missing).map(([p, t]) => `${PN[p]} ${t}`).join(", ") || "No dish has the same name on both";
  page.innerHTML = `<p class="muted">Each outlet's Zomato and Swiggy menus, dish by dish: the MRP (menu price before offers), and the price with the dish's own offer if it has one. GST, other charges and order coupons are left out. A dish with sizes is compared on its starting price.</p>
    <div class="act-tiles"><div class="act-tile"><span class="muted">Outlets compared</span><b>${read.length} / ${rows.length}</b></div>
      <div class="act-tile"><span class="muted">Dishes on both apps</span><b>${inr.format(sum("both"))}</b></div>
      <div class="act-tile"><span class="muted">MRP differs</span><b style="${sum("differ") ? "color:var(--red)" : ""}">${inr.format(sum("differ"))}</b></div>
      <div class="act-tile"><span class="muted">Offer price differs</span><b>${read.some((o) => o.offers_read) ? inr.format(sum("offer_differ")) : "–"}</b></div></div>
    ${read.some((o) => !o.offers_read) ? '<p class="muted">Offer prices are not saved yet for some outlets. They fill in after the next menu check (8 am and 8 pm) on both apps.</p>' : ""}
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Outlets</h3><button class="btn light" id="mpXlsx">Download Excel</button></div>
    ${rows.length ? `<p class="mn-legend"><span class="mn-key mn-bad"></span>MRP differs <span class="mn-key mn-good"></span>Same MRP <span class="mn-key mn-none"></span>Can't compare yet · click a row for the dishes</p>
      <div class="table-wrap"><table class="mn-table"><thead><tr><th>Outlet</th><th class="num">Dishes on both</th><th class="num">MRP differs</th><th class="num">Higher on Zomato</th><th class="num">Higher on Swiggy</th><th class="num">Offer price differs</th></tr></thead><tbody>
      ${rows.map((o) => { const st = state_(o); return `<tr class="mn-row mn-${st}" data-mp="${o.id}"><td class="mn-name"><b>${esc(o.brand)}</b><div class="muted">${esc(outletTitle(o))}</div></td>
        ${st === "none" ? `<td colspan="5"><span class="muted">${esc(why(o))}</span></td>` : `<td class="num">${o.both}</td><td class="num">${o.differ ? `<span class="mn-wrong">${o.differ}</span>` : '<span class="mn-fine">None</span>'}</td>
        <td class="num">${o.zomato_higher || "–"}</td><td class="num">${o.swiggy_higher || "–"}</td><td class="num">${o.offers_read ? o.offer_differ || "–" : '<span class="muted">Not read yet</span>'}</td>`}</tr>`; }).join("")}</tbody></table></div>`
      : '<p class="muted">No restaurant is being watched. Press Choose restaurants to pick them.</p>'}</div>`;
  page.querySelector("#mpXlsx").addEventListener("click", (e) => downloadXlsx(e.currentTarget, "/staff/menu-prices/xlsx", menuPage.brand ? { brand: menuPage.brand } : {}, "zomato-vs-swiggy-prices"));
  const gap = (v) => (v == null ? '<span class="muted">–</span>' : v ? `<b class="ld-weak">${PN[v > 0 ? "swiggy" : "zomato"]} +${money(Math.abs(v))}</b>` : '<span class="muted">Same</span>');
  const offer = (v) => (v == null ? '<span class="muted">No offer</span>' : money(v));
  const table = (list, two, offers) => `<div class="table-wrap"><table class="ov-table"><thead><tr><th>${two ? "Name on Zomato" : "Dish"}</th>${two ? "<th>Name on Swiggy</th>" : ""}<th class="num">Zomato MRP</th><th class="num">Swiggy MRP</th><th class="num">MRP higher on</th>
    ${offers ? '<th class="num">Zomato offer price</th><th class="num">Swiggy offer price</th><th class="num" title="An app without an offer is taken at its MRP">Costs more after offer</th>' : ""}</tr></thead><tbody>
    ${list.map((x) => `<tr><td>${esc(x.dish)}</td>${two ? `<td>${esc(x.swiggy_name)}</td>` : ""}<td class="num">${money(x.zomato)}</td><td class="num">${money(x.swiggy)}</td><td class="num">${gap(x.diff)}</td>
      ${offers ? `<td class="num">${offer(x.zomato_offer)}</td><td class="num">${offer(x.swiggy_offer)}</td><td class="num">${gap(x.offer_diff)}</td>` : ""}</tr>`).join("")}</tbody></table></div>`;
  const alone = (list, name) => list.length ? `<details class="mn-pick"><summary><b>Only on ${name}</b> <span class="muted">${list.length} dish${list.length === 1 ? "" : "es"}</span></summary><div class="mn-outs">${list.map((x) => `<span>${esc(x.dish)} <span class="muted">${money(x.price)}</span></span>`).join("")}</div></details>` : "";
  page.querySelectorAll("[data-mp]").forEach((tr) => tr.addEventListener("click", async () => {
    const open = tr.nextElementSibling;
    if (open?.matches(".mp-detail")) return open.remove();
    const o = rows.find((x) => String(x.id) === tr.dataset.mp);
    if (Object.keys(o.missing).length) return;
    tr.insertAdjacentHTML("afterend", '<tr class="mp-detail"><td colspan="6"><p class="muted">Loading…</p></td></tr>');
    const cell = tr.nextElementSibling.firstElementChild;
    try {
      const x = await api("/staff/menu-prices", { outlet: o.id });
      cell.innerHTML = `<p class="muted">Zomato menu read ${timeAgo(x.checked.zomato)} · Swiggy menu read ${timeAgo(x.checked.swiggy)}</p>
        ${x.differ.length ? table(x.differ, false, x.offers_read) : `<p class="muted">${x.both ? `All ${x.both} dishes on both apps have the same MRP${x.offers_read ? " and offer price" : ""}.` : "No dish has the same name on both apps."}</p>`}
        ${x.close.length ? `<h4 class="act-sub">Similar names, please check <span class="muted">not counted above</span></h4>${table(x.close, true, x.offers_read)}` : ""}
        ${alone(x.only_zomato, "Zomato")}${alone(x.only_swiggy, "Swiggy")}`;
    } catch (err) { cell.innerHTML = `<p class="muted">${esc(userMessage(err))}</p>`; }
  }));
}

// the whole menu report as an Excel file behind a link that needs no login (7 days), with a short summary, for anyone: WhatsApp, mail, or copied
async function shareMenuReport(via, btn) {
  const label = btn.lastChild.textContent; btn.disabled = true; btn.lastChild.textContent = "Preparing…";
  try {
    const r = await apiJSON("/staff/menu-report/share", "POST", {});
    const link = location.origin + r.path, msg = `${r.text}\n\nFull list (Excel): ${link}`;
    if (via === "wa") window.open(`https://wa.me/?text=${encodeURIComponent(msg)}`, "_blank", "noopener");
    else if (via === "mail") location.href = `mailto:?subject=${encodeURIComponent("Menu check report")}&body=${encodeURIComponent(msg)}`;
    else if (via === "file") { const a = document.createElement("a"); a.href = link; document.body.appendChild(a); a.click(); a.remove(); }
    else { await navigator.clipboard.writeText(msg); toast("Summary and link copied"); }
  } catch (err) { toast(userMessage(err)); }
  btn.disabled = false; btn.lastChild.textContent = label;
}

// which restaurants the collector watches: tick a brand for all its outlets, or outlets one by one
async function menuChoose() {
  const d = await api("/staff/menu-watch");
  if (!$("#menuBody")) return;
  const brands = [...new Set(d.outlets.map((o) => o.brand_id))].map((id) => d.outlets.filter((o) => o.brand_id === id));
  $("#menuPick").innerHTML = '<button class="btn blue" id="menuSave">Save</button><button class="btn light" id="menuCancel">Cancel</button><input type="search" id="menuFind" placeholder="Find a restaurant">';
  $("#menuBody").onclick = null;
  $("#menuBody").innerHTML = `<p class="muted">One list for Discounts and Menu: only the ticked restaurants are checked. With none ticked, coupons are still checked for every outlet and no menu is watched.</p>${brands.map((rows) => `<details class="mn-pick" data-name="${esc(rows.map((o) => `${o.brand} ${o.name}`).join(" ").toLowerCase())}">
    <summary><input type="checkbox" data-all> <b>${esc(rows[0].brand)}</b> <span class="muted"></span></summary>
    <div class="mn-outs">${rows.map((o) => `<label><input type="checkbox" value="${o.id}" ${o.watched ? "checked" : ""}> ${esc(o.name)}</label>`).join("")}</div></details>`).join("")}`;
  const sync = (box) => {
    const each = [...box.querySelectorAll("input[value]")], on = each.filter((i) => i.checked).length, all = box.querySelector("[data-all]");
    all.checked = on === each.length;
    all.indeterminate = on > 0 && on < each.length;
    box.querySelector("summary .muted").textContent = `${on} of ${each.length} outlets`;
  };
  $("#menuBody").querySelectorAll(".mn-pick").forEach((box) => {
    sync(box);
    box.addEventListener("change", (e) => {
      if (e.target.matches("[data-all]")) box.querySelectorAll("input[value]").forEach((i) => { i.checked = e.target.checked; });
      sync(box);
    });
  });
  $("#menuFind").oninput = (e) => $("#menuBody").querySelectorAll(".mn-pick").forEach((box) => { box.hidden = !box.dataset.name.includes(e.target.value.trim().toLowerCase()); });
  const leave = () => { menuPage.choosing = false; render(); };
  $("#menuCancel").onclick = leave;
  $("#menuSave").onclick = async () => {
    const ids = [...$("#menuBody").querySelectorAll("input[value]:checked")].map((i) => Number(i.value));
    try { await apiJSON("/staff/menu-watch", "POST", { outlet_ids: ids }); leave(); } catch (err) { toast(userMessage(err)); }
  };
}

// one outlet: what changed, then every dish without a photo or description on each app
async function menuOutlet(outlet) {
  const d = await api("/staff/menu-changes", { outlet: outlet.id });
  if (!$("#menuBody")) return;
  const PN = { zomato: "Zomato", swiggy: "Swiggy" };
  const was = (c) => c.kind === "price" ? `₹${esc(c.old)} → ₹${esc(c.new)}` : c.kind === "desc" ? `<span class="muted">${esc(c.old)}</span> <button class="btn light" data-copy="${c.id}">Copy</button>`
    : c.has_photo ? `<a class="btn light" href="${API}/staff/menu-changes/${c.id}/photo" download>Download photo</a>` : "–";
  const table = (rows, closed) => `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Dish</th><th>What happened</th><th>Before</th><th>${closed ? "Closed" : "Seen"}</th><th></th></tr></thead><tbody>
    ${rows.map((c) => `<tr><td>${esc(c.dish)}<div class="muted">${PN[c.platform]}</div></td><td>${LOST[c.kind] || esc(c.kind)}</td><td>${was(c)}</td>
      <td class="nowrap">${closed ? `${c.closed_how === "ok" ? "Marked OK" : "Back on the menu"}<div class="muted">${timeAgo(c.fixed_at)}</div>` : timeAgo(c.seen_at)}</td>
      <td>${closed ? "" : `<button class="btn light" data-ok="${c.id}" title="The change was meant">It's fine</button>`}</td></tr>`).join("")}</tbody></table></div>`;
  const gaps = (a) => `<h4 class="act-sub">${PN[a.platform]}: without a photo or description <span class="muted">checked ${timeAgo(a.checked_at)}</span>${a.score ? ` <span class="muted">· menu score <b>${a.score.score}</b>${a.score.top ? ` (top nearby ${a.score.top})` : ""}</span>` : ""}</h4>
    ${a.dishes.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Dish</th><th>Photo</th><th>Description</th><th>Note</th></tr></thead><tbody>
    ${a.dishes.map((x) => `<tr><td>${esc(x.name)}</td><td>${x.photo ? '<b class="ld-weak">Missing</b>' : "Yes"}</td><td>${x.desc ? '<b class="ld-weak">Missing</b>' : "Yes"}</td>
      <td><div class="mn-noterow" data-app="${a.platform}" data-dish="${esc(x.name)}"><input type="text" class="mn-note" maxlength="500" placeholder="Add a note" aria-label="Note for ${esc(x.name)}" value="${esc(x.note)}">
      <label class="muted">Don't alert until <input type="date" class="mn-until" value="${x.quiet_until || ""}"></label></div>${x.note_at ? `<div class="muted">Noted ${new Date(x.note_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })} by ${esc(x.note_by)}</div>` : ""}</td></tr>`).join("")}</tbody></table></div>` : '<p class="muted">Every dish has both.</p>'}`;
  $("#menuBody").onclick = null;
  $("#menuBody").innerHTML = `<h3>${esc(outlet.brand)} · ${esc(outletTitle(outlet))}</h3>
    ${d.open.length ? `<h4 class="act-sub">Changed</h4>${table(d.open, false)}` : ""}
    ${d.apps.length ? d.apps.map(gaps).join("") : '<p class="muted">No menu of this outlet has been read yet.</p>'}
    ${d.closed.length ? `<h4 class="act-sub">Closed this week</h4>${table(d.closed, true)}` : ""}`;
  // saved on leaving a box or pressing Enter; the page is not redrawn, so the next note can be typed straight away
  $("#menuBody").querySelectorAll(".mn-noterow").forEach((row) => row.addEventListener("change", async () => {
    const note = row.querySelector(".mn-note").value, until = row.querySelector(".mn-until").value;
    try { await apiJSON("/staff/menu-notes", "POST", { outlet_id: outlet.id, platform: row.dataset.app, dish: row.dataset.dish, note, quiet_until: until }); toast(note.trim() || until ? "Note saved" : "Note removed"); }
    catch (err) { toast(userMessage(err)); }
  }));
  $("#menuBody").querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
    await navigator.clipboard.writeText(d.open.concat(d.closed).find((c) => String(c.id) === b.dataset.copy).old); toast("Description copied");
  }));
  $("#menuBody").querySelectorAll("[data-ok]").forEach((b) => b.addEventListener("click", async () => {
    try { await apiJSON(`/staff/menu-changes/${b.dataset.ok}`, "POST", {}); render(); } catch (err) { toast(userMessage(err)); }
  }));
}

// ---------- staff: which clients open the reports we send ----------
// ---------- action points: what most needs doing for a brand, why its sales moved, and whether its ads and discounts pay (apps/consult/action_points.py) ----------
const apView = { tab: "todo", all: false };
const AP_APP = { zomato: "Zomato", swiggy: "Swiggy" };
const apMoney = (v) => (v == null ? "–" : `${v < 0 ? "−" : ""}₹${inr.format(Math.round(Math.abs(v)))}`);
const apDay = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const apApp = (p) => `<span class="ap-app ${p}">${AP_APP[p]}</span>`;
const apLevel = (l) => `<span class="ap-tag ${l === "urgent" ? "bad" : "mid"}">${l === "urgent" ? "Urgent" : "Watch"}</span>`;
const apCard = (x, i) => `<article class="card ap-card ${x.level}" data-key="${i}">
  <header><div><h3>${esc(x.outlet)} ${apApp(x.platform)}${apLevel(x.level)}</h3><p>${esc(x.label)}</p></div><div class="ap-money"><b>${apMoney(x.rupees)}</b><small>${esc(x.money)}</small></div></header>
  <dl><dt>What happened</dt><dd>${esc(x.what)}</dd>
    ${x.kind === "drop" ? `<dt>Likely reason</dt><dd>${x.why.length ? x.why.map(esc).join("<br>") : "Our checks found no clear reason."}</dd>` : x.why.length ? `<dt>Also seen</dt><dd>${x.why.map(esc).join("<br>")}</dd>` : ""}
    ${x.note ? `<dt>Keep in mind</dt><dd>${esc(x.note)}</dd>` : ""}<dt>Do this</dt><dd class="ap-do">${esc(x.do)}</dd></dl>
  ${x.message ? `<details class="ap-msg"><summary>Message for ${AP_APP[x.platform]}</summary><p>${esc(x.message)}</p></details>` : ""}
  <footer><small class="muted">Figures till ${apDay(x.till)}</small>${x.message ? '<button type="button" class="btn light" data-say>Copy message</button>' : ""}<button type="button" class="btn light" data-mark="not_needed">Not needed</button><button type="button" class="btn blue" data-mark="done">Done</button></footer></article>`;
// Done / Not needed on the cards in `box`; `after` gets the brand's fresh answer
function apMarks(box, points, brandId, after) {
  box.querySelectorAll("[data-say]").forEach((b) => b.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(points[Number(b.closest("[data-key]").dataset.key)].message); toast("Message copied"); }
    catch { b.closest("[data-key]").querySelector(".ap-msg").open = true; toast("Couldn't copy it. The message is open, copy it from there."); }
  }));
  box.querySelectorAll("[data-mark]").forEach((b) => b.addEventListener("click", async () => {
    const x = points[Number(b.closest("[data-key]").dataset.key)], done = b.dataset.mark === "done";
    b.disabled = true;
    try {
      const next = await apiJSON(`/staff/brands/${brandId}/action-points`, "POST", { outlet: x.outlet_id, platform: x.platform, kind: x.kind, status: b.dataset.mark });
      toast(done ? "Marked done. We'll check it after 2 weeks." : "Marked not needed");
      after(next);
    } catch (e) { b.disabled = false; toast(userMessage(e)); }
  }));
}
async function renderActionPoints(page) {
  const brandId = state.brandId;
  page.innerHTML = `<div class="card empty-state"><p>Working out the action points…</p></div>`;
  const d = await api(`/staff/brands/${brandId}/action-points`);
  if (currentRoute() === "action_points" && state.brandId === brandId) drawActionPoints(page, d);
}

function drawActionPoints(page, d) {
  if (d.demo) { page.innerHTML = `<div class="card empty-state"><h3>This is the sample client</h3><p>Its figures are made up, so there are no action points. Pick another brand at the top.</p></div>`; return; }
  const money = apMoney, day = apDay, app = apApp;
  const plus = (v) => `<span class="${v < 0 ? "ap-down" : v > 0 ? "ap-up" : ""}">${v > 0 ? "+" : ""}${money(v)}</span>`;
  const pc = (v) => (v == null ? "–" : `${(v * 100).toFixed(1)}%`);
  const store_ = (x) => `<td><b>${esc(x.outlet)}</b><small>${app(x.platform)}till ${day(x.till)}</small></td>`;
  const tag = (tone, t) => `<span class="ap-tag ${tone}">${t}</span>`;
  const table = (head, rows, none) => (rows.length ? `<div class="card table-wrap"><table class="ap-table"><thead><tr>${head.map((h, i) => `<th class="${i ? "num" : ""}">${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`
    : `<div class="card empty-state"><p>${none}</p></div>`);
  const tabs = [["todo", `To do (${d.points.length})`], ["sales", "Why sales moved"], ["ads", "Ads"], ["discounts", "Discounts"], ["marks", `Marked (${d.marks.length})`]];
  const left = d.outlets - d.judged;
  const views = {
    todo: () => {
      const shown = apView.all ? d.points : d.points.slice(0, d.top);
      return (shown.map((x) => apCard(x, d.points.indexOf(x))).join("")
        || `<div class="card empty-state"><h3>Nothing needs doing right now</h3><p>${d.judged ? "No big drop in sales, and no ads or discounts that are clearly not paying back." : "There are not enough days of figures to judge yet."}</p></div>`)
        + (d.points.length > d.top ? `<button type="button" class="btn light" id="apAll">${apView.all ? `Show the top ${d.top}` : `Show all ${d.points.length}`}</button>` : "");
    },
    sales: () => `<p class="muted ap-note">The last 7 days against a usual week. The four columns on the right split the change in sales between its causes, and add up to it.</p>`
      + table(["Outlet", "Sales, 7 days", "Usual week", "Change", "Views", "Menu opens", "Orders from opens", "Bill size"], d.sales.map((x) => {
        const s = x.steps, n = x.now, u = x.usual, cell = (k, a, b) => `<td class="num">${s ? plus(s[k]) : "–"}<small>${a} · was ${b}</small></td>`;
        return `<tr>${store_(x)}<td class="num"><b>${money(n.sales)}</b></td><td class="num">${money(u.sales)}</td><td class="num">${plus(x.change)}<small>${x.change_pct > 0 ? "+" : ""}${x.change_pct}%</small></td>
          ${cell("seen", inr.format(n.views), inr.format(u.views))}${cell("open", pc(n.open), pc(u.open))}${cell("order", pc(n.order), pc(u.order))}${cell("bill", money(n.bill), money(u.bill))}</tr>`; }), "Not enough days of figures yet."),
    ads: () => `<p class="muted ap-note">The last 4 weeks, for outlets that spent ₹3,000 or more. The apps credit an order to an ad when the person saw or clicked it, so some would have come anyway. For higher-priced outlets, ad visitors are also compared with outlets that have a similar bill.</p>`
      + table(["Outlet", "Ad spend", "Sales credited", "For every ₹100", "Ad visitors who order", "Other visitors who order", "At similar bills", "New / repeat / stopped", "Verdict"], d.ads.map((x) => `<tr>${store_(x)}
          <td class="num">${money(x.spend)}</td><td class="num">${money(x.ad_sales)}</td><td class="num"><b>${money(x.per_rupee * 100)}</b></td><td class="num">${pc(x.visitors)}</td><td class="num">${pc(x.others)}</td>
          <td class="num">${!x.audience ? "–" : x.audience.state === "unknown" ? `<small>${x.audience.peers ? `Only ${x.audience.peers}` : "None"} to compare</small>` : `${pc(x.audience.rate)}<small>${x.audience.state === "wrong" ? "Maybe the wrong people" : "No problem seen"} · ${x.audience.peers} outlets</small>`}</td>
          <td class="num">${x.mix ? ["new", "repeat", "lapsed"].map((k) => `${Math.round(x.mix[k] * 100)}%`).join(" / ") : "–"}</td>
          <td class="num">${{ weak: tag("bad", "Bringing too little"), ok: tag("mid", "Fair"), good: tag("good", "Working") }[x.verdict]}</td></tr>`), "No outlet spent ₹3,000 or more on ads in the last 4 weeks, or some days are missing."),
    discounts: () => `<p class="muted ap-note">The last 2 weeks against the 4 weeks before. Sales are after discount. We can only judge a discount when it changes.</p>`
      + table(["Outlet", "Discount per order", "Share of order value", "Orders a day", "Sales a day", "Other outlets", "Verdict"], d.discounts.map((x) => `<tr>${store_(x)}
          <td class="num"><b>${money(x.now.per_order)}</b><small>was ${money(x.before.per_order)}</small></td><td class="num">${pc(x.now.share)}<small>was ${pc(x.before.share)}</small></td>
          <td class="num">${x.now.orders.toFixed(1)}<small>was ${x.before.orders.toFixed(1)}</small></td><td class="num">${money(x.now.sales)}<small>${x.change_pct > 0 ? "+" : ""}${x.change_pct}%</small></td>
          <td class="num">${x.others == null ? "–" : `${x.others >= 1 ? "+" : ""}${((x.others - 1) * 100).toFixed(1)}%`}</td>
          <td class="num">${{ weak: tag("bad", "Not paying back"), good: tag("good", "Paying back"), cut_ok: tag("good", "Cut, sales held"), cut_hurt: tag("bad", "Cut, sales fell"), same: tag("", "No change to judge") }[x.verdict]}</td></tr>`), "Not enough days of figures yet."),
    marks: () => table(["Point", "Marked", "Result", ""], d.marks.map((m) => `<tr><td><b>${esc(m.outlet)}</b> ${app(m.platform)}<small>${esc(m.title)}</small><small>${esc(m.do)}</small></td>
        <td class="num">${m.status === "done" ? "Done" : "Not needed"}<small>${day(m.on)}${m.by ? ` · ${esc(m.by)}` : ""}</small></td>
        <td class="num">${m.result ? `${{ better: tag("good", "Better"), not_yet: tag("bad", "Not yet"), waiting: tag("mid", "Waiting"), unknown: tag("", "Can't tell") }[m.result.state]}<small>${esc(m.result.text)}</small>` : "–"}</td>
        <td class="num"><button type="button" class="btn light" data-undo="${m.id}">Undo</button></td></tr>`), "Points you mark Done or Not needed are listed here. A done point is checked again after 2 weeks."),
  };
  page.innerHTML = `<div class="ap-bar"><a class="btn light" href="#/portfolio">‹ Client portfolio</a><div class="segmented">${tabs.map(([k, t]) => `<button type="button" data-tab="${k}" class="${apView.tab === k ? "active" : ""}">${t}</button>`).join("")}</div>
      <span class="muted">${d.till ? `Figures till ${day(d.till)}` : ""}${left > 0 ? `${d.till ? " · " : ""}${plural(left, "outlet listing")} left out: some days are missing` : ""}</span></div>
    <div class="ap-body ${apView.tab}">${views[apView.tab]()}</div>`;
  const again = (next) => { if (currentRoute() === "action_points") drawActionPoints(page, next || d); };
  page.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => { apView.tab = b.dataset.tab; again(); }));
  page.querySelector("#apAll")?.addEventListener("click", () => { apView.all = !apView.all; again(); });
  const send = async (b, method, body, said) => {
    b.disabled = true;
    try { const next = await apiJSON(`/staff/brands/${state.brandId}/action-points`, method, body); toast(said); again(next); }
    catch (e) { b.disabled = false; toast(userMessage(e)); }
  };
  apMarks(page, d.points, state.brandId, again);
  page.querySelectorAll("[data-undo]").forEach((b) => b.addEventListener("click", () => send(b, "DELETE", { id: Number(b.dataset.undo) }, "Undone")));
}

// ---------- client portfolio: one row per client, one column per day, against week-to-date and month-to-date ----------
const TEAMS = [["team_a", "Team A"], ["team_b", "Team B"]];  // our own teams, as on the server (Client.TEAMS)
const teamOptions = (now, none = "No team") => [["", none], ...TEAMS].map(([k, l]) => `<option value="${k}" ${k === (now || "") ? "selected" : ""}>${l}</option>`).join("");
const pfInTeam = (c) => !portfolioPage.team || (portfolioPage.team === "none" ? !c.team : c.team === portfolioPage.team);
const portfolioPage = { tab: "", team: "", pick: new Set(), options: [], month: "", ref: "", platform: "", metric: "net_sales", q: "", sort: { key: "name", dir: 1 }, data: null, open: new Set(), shut: new Set(), all: false, show: { ids: false, sub: true, city: true }, from: "", to: "", need: "urgent", needWhy: "", needQ: "", needs: null, needOpen: null, collapsed: false, split: false, basis: "day", week: true, avgs: false, weeks: false };  // week: day columns of the compared day's week only; avgs: the four average columns
// kind: how a figure is shown. num/den: a ratio of two other series (return on ads, ads as a share of sales). lower: a smaller figure is the good news.
const PF_METRICS = [
  { key: "net_sales", label: "Net sales", kind: "inr" },
  { key: "gross_sales", label: "Gross sales", kind: "inr" },
  { key: "orders", label: "Orders", kind: "count" },
  { key: "ad_spend", label: "Ad spend", kind: "inr", neutral: true },
  { key: "ad_spend_gst", label: "Ad spend with 18% GST", kind: "inr", neutral: true, src: "ad_spend", times: 1.18 },
  { key: "ad_sales", label: "Ad sales", kind: "inr" },
  { key: "discounts", label: "Discounts", kind: "inr", neutral: true },
  { key: "discount_pct", label: "Discount % of gross sales", kind: "pct", num: "discounts", den: "gross_sales", lower: true },
  { key: "roas", label: "Ad return", kind: "x", num: "ad_sales", den: "ad_spend" },
  { key: "ads_pct", label: "Ads % of net sales", kind: "pct", num: "ad_spend", den: "net_sales", lower: true },
];
// the Dining tab: the same sheet for dine-in sales on Zomato District
const PF_DINING = [
  { key: "net_sales", label: "Net sales", kind: "inr" },
  { key: "gross_sales", label: "Gross sales", kind: "inr" },
  { key: "bills", label: "Bills", kind: "count" },
  { key: "avg_bill", label: "Average bill", kind: "inr", num: "gross_sales", den: "bills" },
  { key: "discounts", label: "Discounts", kind: "inr", neutral: true },
  { key: "discount_pct", label: "Discount % of gross sales", kind: "pct", num: "discounts", den: "gross_sales", lower: true },
];
const pfDining = () => portfolioPage.tab === "dining";
const pfMetrics = () => (pfDining() ? PF_DINING : PF_METRICS);
const pfMetric = () => pfMetrics().find((m) => m.key === portfolioPage.metric) || pfMetrics()[0];
const pfShift = (iso, n) => { const d = new Date(iso + "T00:00:00"); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
// the same date a month earlier (31 Mar -> 28 Feb: the last day of a shorter month)
const pfMonthBack = (iso) => { const [y, m, d] = iso.split("-").map(Number), last = new Date(y, m - 1, 0).getDate(); return pfShift(`${m === 1 ? y - 1 : y}-${String(m === 1 ? 12 : m - 1).padStart(2, "0")}-01`, Math.min(d, last) - 1); };
const pfWeekStart = (iso) => { const d = new Date(iso + "T00:00:00"); d.setDate(d.getDate() - ((d.getDay() + 6) % 7)); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

// {value, n}: the figure over days from..to (a ratio is total over total), and how many of those days had figures
function pfRange(series, m, from, to) {
  const sum = (arr) => { let s = 0, n = 0; for (let i = from; i <= to; i++) if (arr[i] != null) { s += arr[i]; n++; } return { s, n }; };
  if (m.num) {
    const a = sum(series[m.num]), b = sum(series[m.den]);
    return { value: b.s ? (a.s / b.s) * (m.kind === "pct" ? 100 : 1) : null, n: Math.min(a.n, b.n) };
  }
  const t = sum(series[m.src || m.key]);
  return { value: t.n ? t.s * (m.times || 1) : null, n: t.n };
}
// pfRange for comparing two stretches: where a row knows how many of its outlets were read each day, a day read for half of them is half a day
function pfSpan(series, m, from, to) {
  const x = pfRange(series, m, from, to);
  return series._of ? { value: x.value, n: series._read.slice(from, to + 1).reduce((a, b) => a + b, 0) / series._of, part: true } : x;
}
const pfDay = (series, m, i) => pfRange(series, m, i, i).value;
function pfFmt(v, m, full) {
  if (v == null) return "–";
  if (m.kind === "inr") return full ? rupees(v) : compactINR(v);
  if (m.kind === "count") return inr.format(v);
  if (m.kind === "x") return `${v.toFixed(2)}x`;
  return `${v.toFixed(1)}%`;
}
// a figure's cell: shown short (₹1.78 L), the full amount on hover (₹1,78,214)
const pfCell = (v, m, cls = "", after = "") => `<td class="${cls}"${v == null ? "" : ` title="${esc(pfFmt(v, m, true))}"`}>${pfFmt(v, m)}${after}</td>`;
const pfDelta = (day, base) => (day == null || !base ? null : ((day - base) / Math.abs(base)) * 100);
function pfDeltaCell(pct, m) {
  if (pct == null) return '<span class="muted">–</span>';
  const good = m.neutral ? null : m.lower ? pct < 0 : pct > 0;
  const cls = Math.abs(pct) < 0.5 ? "" : good == null ? "" : good ? "pf-up" : "pf-down";
  return `<span class="${cls}">${pct > 0 ? "+" : ""}${pct.toFixed(0)}%</span>`;
}

// the change against the same weekday last week: a big arrow and a plain percentage, green when better, red when worse
function pfChangeCell(pct, m) {
  if (pct == null) return '<span class="muted">–</span>';
  const good = m.neutral ? null : m.lower ? pct < 0 : pct > 0;
  const same = Math.abs(pct) < 0.5, cls = same || good == null ? "pf-flat" : good ? "pf-up" : "pf-down";
  return `<span class="pf-chg ${cls}">${same ? "▬" : pct > 0 ? "▲" : "▼"} ${Math.abs(pct).toFixed(0)}%</span>`;
}

// A stretch of days against an earlier one. {pct, note}: no percentage when one side misses many more days than the other, as it would compare
// unlike with like; a small gap keeps the percentage and the note says so.
function pfSpanChange(now, days, before, daysBefore) {
  const gap = Math.abs((days - now.n) - (daysBefore - before.n)), pct = pfDelta(now.value, before.value);
  const note = gap > 0.001 && now.part ? "Some outlets have days not read yet on one side" : gap ? `Figures for ${now.n} of ${days} days, against ${before.n} of ${daysBefore}` : "";
  return { pct: gap > 0.1 * Math.max(days, daysBefore) ? null : pct, note };
}
const pfSpanCell = (c, m, cls) => `<td class="${cls}"${c.note ? ` title="${esc(c.note)}"` : ""}>${pfChangeCell(c.pct, m)}${c.note && c.pct != null ? '<span class="muted">*</span>' : ""}</td>`;

// Every week (Monday to Sunday) that touches the month shown, or the picked range, each with the week before it. The week still running is set
// against the same days of the week before.
function pfWeeks(d) {
  let last = -1;
  const now = new Date(), today = d.days.indexOf(`${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`);
  const top = today < 0 ? d.days.length - 1 : today - 1;  // today is not over: half a day would read as a fall
  for (const c of d.clients) for (let i = top; i > last; i--) if (c.series.net_sales[i] != null) last = i;
  const ranged = d.range_from != null, end = ranged ? d.ref_index : last, out = [];
  if (end == null || end < 0) return out;
  const day = (i) => new Date(d.days[i] + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" });
  for (let from = d.days.indexOf(pfWeekStart(d.days[ranged ? d.range_from : d.month_from])); from >= 0 && from <= end; from += 7) {
    const to = Math.min(from + 6, end);
    out.push({ from, to, running: to < from + 6, label: to > from ? `${day(from)} – ${day(to)}` : day(from), before: from >= 7 ? `${day(from - 7)} – ${day(to - 7)}` : "" });
  }
  return out;
}

// one sheet row's figures for the chosen metric and reference day
function pfRow(client, m, d) {
  const s = client.series, r = d.ref_index;
  const day = r == null ? null : pfDay(s, m, r);
  const back = r == null ? -1 : d.days.indexOf(pfShift(d.days[r], -7));  // the same weekday last week
  const lw = back < 0 ? null : pfDay(s, m, back);
  const mback = r == null ? -1 : d.days.indexOf(pfMonthBack(d.days[r]));  // the same date last month
  const lm = mback < 0 ? null : pfDay(s, m, mback);
  const wtd = r == null ? { value: null, n: 0 } : pfRange(s, m, d.week_from, r);
  const mtd = r == null ? { value: null, n: 0 } : pfRange(s, m, d.month_from, r);
  // week on week and month on month: the days so far against the same days of last week, and the same dates of last month
  const none = { value: null, n: 0 }, pw = r == null ? -1 : d.week_from - 7, pm = r == null ? -1 : d.days.indexOf(pfMonthBack(d.days[d.month_from]));
  const lwtd = pw < 0 ? none : pfRange(s, m, pw, r - 7), lmtd = pm < 0 || mback < pm ? none : pfRange(s, m, pm, mback);
  const span = (from, to) => (r == null || from < 0 || to < from ? none : pfSpan(s, m, from, to));
  const wow = pfSpanChange(span(d.week_from, r), r - d.week_from + 1, span(pw, r - 7), r - d.week_from + 1), mom = pfSpanChange(span(d.month_from, r), r - d.month_from + 1, span(pm, mback), mback - pm + 1);
  // a total is compared with the average day; a ratio is already an average, so it is compared as it is
  const avg = (x) => (m.num ? x.value : x.n ? x.value / x.n : null);
  const rng = r == null || d.range_from == null ? { value: null, n: 0 } : pfRange(s, m, d.range_from, r);
  return { client, rt: rng.value, ra: avg(rng), day, lw, dl: pfDelta(day, lw), lm, dlm: pfDelta(day, lm), wtd: wtd.value, mtd: mtd.value, wtdAvg: avg(wtd), mtdAvg: avg(mtd),
           lwtd: lwtd.value, lmtd: lmtd.value, wow, mom, dwow: wow.pct, dmom: mom.pct,
           dw: pfDelta(day, avg(wtd)), dm: pfDelta(day, avg(mtd)) };
}

// Redraw a table without losing the place: it scrolls in its own box, which every redraw replaces
function pfKeepPlace(box, draw, top = false) {
  const was = box.querySelector(".pf-wrap"), y = top ? 0 : was?.scrollTop || 0, x = was?.scrollLeft || 0;
  draw();
  const now = box.querySelector(".pf-wrap");
  if (now) { now.scrollTop = y; now.scrollLeft = x; }
}

function drawPortfolioBody(page, top = false) {
  const d = portfolioPage.data, m = pfMetric(), q = portfolioPage.q.trim().toLowerCase();
  if (!d) return;  // the tab was just changed: its figures are on their way
  // the search finds a client, or outlets in it by brand, area, city or res ID: then only those outlets are listed, already open
  const named = (c) => !q || c.name.toLowerCase().includes(q);
  const outletHit = (o) => [o.name, o.brand, o.outlet, o.area, o.city, o.zomato_id, o.swiggy_id].some((x) => String(x || "").toLowerCase().includes(q));
  const outletsOf = (c) => (named(c) ? c.outlets : c.outlets.filter(outletHit));
  const clients = d.clients.filter((c) => named(c) || c.outlets?.some(outletHit));
  const total = { id: 0, name: `All clients (${clients.length})`, series: {} };
  for (const k of d.metrics) total.series[k] = d.days.map((_, i) => { let s = 0, any = false; for (const c of clients) { const v = c.series[k][i]; if (v != null) { s += v; any = true; } } return any ? s : null; });
  if (pfDining()) Object.assign(total.series, { _read: d.days.map((_, i) => clients.reduce((t, c) => t + c.series._read[i], 0)), _of: clients.reduce((t, c) => t + c.series._of, 0) });
  const rows = clients.map((c) => pfRow(c, m, d));
  if ((d.range_from != null) !== (portfolioPage.basis === "range")) portfolioPage.basis = d.range_from != null ? "range" : "day";  // picked dates are shown as picked
  const { key, dir } = portfolioPage.sort;
  const pick = (r) => (key === "name" ? r.client.name.toLowerCase() : r[key]);
  rows.sort((a, b) => { const x = pick(a), y = pick(b); if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * dir; });
  const ranged = d.range_from != null;  // a picked date range: its days only, compared on its last day
  const week = portfolioPage.week && !ranged && d.ref_index != null && d.week_from >= 0, avgs = portfolioPage.avgs;
  const days = d.days.map((iso, i) => ({ iso, i })).filter((x) => (ranged ? x.i >= d.range_from && x.i <= d.ref_index : week ? x.i >= d.week_from && x.i < d.week_from + 7 : x.i >= d.month_from) && (!portfolioPage.collapsed || x.i === d.ref_index));
  const th = (k, label, cls = "") => `<th class="${cls}" data-sort="${k}">${label}${key === k ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`;
  const dayHead = days.map(({ iso, i }) => `<th class="${i === d.ref_index ? "pf-ref" : ""}" ${ranged || i < d.month_from ? "" : `data-ref="${iso}" title="Compare ${esc(iso)} with the week and month so far"`}>${Number(iso.slice(8))}<small>${new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { weekday: "short" })}</small></th>`).join("");
  const cells = (client, r) => days.map(({ iso, i }) => {
    const v = pfDay(client.series, m, i), wk = [0, 6].includes(new Date(iso + "T00:00:00").getDay());
    const sr = client.series, miss = v != null && sr._of ? sr._of - sr._read[i] : 0;  // some of its outlets were not read that day
    return `<td class="${i === d.ref_index ? "pf-ref" : wk ? "pf-wknd" : ""}${v == null ? " pf-none" : ""}" title="${v == null ? "no figures" : esc(pfFmt(v, m, true))}${miss ? ` (${miss} of ${sr._of} outlets not read that day)` : ""}">${pfFmt(v, m)}${miss ? '<span class="muted">*</span>' : ""}</td>`;
  }).join("");
  const byWeek = portfolioPage.weeks, weeks = byWeek ? pfWeeks(d) : [];
  const weekHead = weeks.map((w) => `<th class="pf-week" title="${w.before ? `Compared with ${esc(w.before)}` : ""}">${esc(w.label)}<small>${w.running ? "so far, vs same days before" : "vs the week before"}</small></th>`).join("");
  const weekCells = (s) => weeks.map((w) => {
    const n = w.to - w.from + 1, now = pfSpan(s, m, w.from, w.to), c = pfSpanChange(now, n, w.from >= 7 ? pfSpan(s, m, w.from - 7, w.to - 7) : { value: null, n: 0 }, n);
    return pfCell(now.value, m, "pf-week", `<span class="pf-sub"${c.note ? ` title="${esc(c.note)}"` : ""}>${pfChangeCell(c.pct, m)}</span>`);
  }).join("");
  const isOpen = (c) => portfolioPage.all || portfolioPage.open.has(c.id) || (!named(c) && !portfolioPage.shut.has(c.id));
  const outletMain = (o) => { const b = o.brand || "", n = o.outlet || ""; return n && b && !n.toLowerCase().includes(b.toLowerCase()) && !b.toLowerCase().includes(n.toLowerCase()) ? `${b} · ${n}` : n || b || o.name; };
  const sh = portfolioPage.show, pl = portfolioPage.platform;
  const outletDetail = (o) => [sh.sub && o.area, sh.city && o.city,
    sh.ids && [(!pl || pl === "zomato") && o.zomato_id ? `Zomato ${o.zomato_id}` : "", (!pl || pl === "swiggy") && o.swiggy_id ? `Swiggy ${o.swiggy_id}` : ""].filter(Boolean).join(" · ")].filter(Boolean).join(" · ");
  const nameCell = (client, outlet) => outlet ? `<td class="pf-name pf-oname" title="${esc(outlet.name)}${outlet.city ? ", " + esc(outlet.city) : ""}"><span>${esc(outletMain(outlet))}</span>${outletDetail(outlet) ? `<small>${esc(outletDetail(outlet))}</small>` : ""}</td>`
    : !client.outlets?.length ? `<td class="pf-name" title="${esc(client.name)}">${esc(client.name)}</td>`
    : `<td class="pf-name pf-can" data-tog="${client.id}" title="${esc(client.name)}: ${isOpen(client) ? "hide" : "show"} outlets"><button class="pf-tog" aria-expanded="${isOpen(client)}">${isOpen(client) ? "▾" : "▸"}</button>${esc(client.name)} <small class="muted">${plural(client.outlets.length, "outlet")}</small></td>`;
  const line = (client, r, cls, outlet) => byWeek ? `<tr class="${cls}">${nameCell(client, outlet)}${weekCells((outlet || client).series)}${pfCell(r.mtd, m, "pf-sum")}${pfCell(r.lmtd, m, "pf-lm")}${pfSpanCell(r.mom, m, "pf-lm")}</tr>` : `<tr class="${cls}">${nameCell(client, outlet)}
    ${pfCell(r.day, m, "pf-sum")}${pfCell(r.lw, m, "pf-lw")}<td class="pf-lw">${pfChangeCell(r.dl, m)}</td>${pfCell(r.lm, m, "pf-lm")}<td class="pf-lm">${pfChangeCell(r.dlm, m)}</td>${pfCell(r.wtd, m, "pf-sum")}${pfCell(r.lwtd, m, "pf-lw")}${pfSpanCell(r.wow, m, "pf-lw")}${pfCell(r.mtd, m, "pf-sum")}${pfCell(r.lmtd, m, "pf-lm")}${pfSpanCell(r.mom, m, "pf-lm")}
    ${avgs ? `${pfCell(m.num ? null : r.wtdAvg, m)}${pfCell(m.num ? null : r.mtdAvg, m)}<td>${pfDeltaCell(r.dw, m)}</td><td>${pfDeltaCell(r.dm, m)}</td>` : ""}${ranged ? `${pfCell(r.rt, m, "pf-sum")}${pfCell(m.num ? null : r.ra, m)}` : ""}${cells(outlet || client, r)}</tr>`;
  const bySort = (a, b) => { const x = pick(a), y = pick(b); if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * dir; };
  const outletRows = (c) => !isOpen(c) ? "" : outletsOf(c).map((o) => ({ client: o, ...pfRow(o, m, d) })).sort((a, b) => key === "name" ? a.client.name.localeCompare(b.client.name) * dir : bySort(a, b))
    .map((r) => line(c, r, "pf-outlet", r.client)).join("");
  const refLabel = d.ref_index == null ? "–" : new Date(d.ref + "T00:00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
  const lastWeekLabel = d.ref_index == null ? "–" : new Date(pfShift(d.ref, -7) + "T00:00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
  const lastMonthLabel = d.ref_index == null ? "–" : new Date(pfMonthBack(d.ref) + "T00:00:00").toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
  const SPLIT = [["net_sales", "Net sales", "inr"], ["orders", "Orders", "count"], ["ad_spend", "Ad spend", "inr"], ["ads_pct", "Ad spend % of net sales", "pct", "ad_spend", "net_sales"], ["ad_sales", "Ad sales", "inr"],
    ["discounts", "Discounts", "inr"], ["discount_pct", "Discount % of gross sales", "pct", "discounts", "gross_sales"]];
  const LATE = ["ad_spend", "ad_sales", "discounts"], inTill = (p, k) => (LATE.includes(k) ? d.in_till?.[p]?.[k] ?? Infinity : Infinity);  // the last day an app's figures are in
  const logos = { zomato: '<img class="pill-icon" src="assets/zomato.png" alt="Zomato" title="Zomato">', swiggy: '<img class="pill-icon" src="assets/swiggy.png" alt="Swiggy" title="Swiggy">' };
  // which app's ads or discounts are still to come for the days shown
  const splitLate = () => { const r = d.ref_index; if (r == null) return "";
    const out = [["zomato", "Zomato"], ["swiggy", "Swiggy"]].flatMap(([p, name]) => [["ad_spend", "ad"], ["discounts", "discount"]].filter(([k]) => inTill(p, k) < r)
      .map(([k, word]) => `${name}'s ${word} figures are in ${inTill(p, k) < 0 ? "for none of these days" : `till ${new Date(d.days[inTill(p, k)] + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short" })}`}`));
    return out.length ? ` <b>${esc(out.join("; "))}.</b> The days still to come are left out of the percentages and the changes.` : ""; };
  const splitTable = () => {
    const r = d.ref_index, none = Object.fromEntries(d.metrics.map((k) => [k, d.days.map(() => null)]));
    const [lo, hi] = r == null ? [0, -1] : { day: [r, r], wtd: [d.week_from, r], mtd: [d.month_from, r], range: [d.range_from ?? d.month_from, r] }[portfolioPage.basis] || [r, r];
    const val = (series, k) => pfRange(series, { key: k }, lo, hi).value;
    // what each figure is compared with: the same days a week earlier, the same dates a month earlier, or the stretch just before a picked range
    const monthFirst = d.days[d.month_from];
    const [plo, phi] = r == null ? [-1, -2] : { day: [d.days.indexOf(pfShift(d.days[r], -7))].flatMap((i) => [i, i]), wtd: [lo - 7, hi - 7],
      mtd: [d.days.indexOf(pfMonthBack(monthFirst)), d.days.indexOf(pfMonthBack(d.days[r]))], range: [lo - (hi - lo + 1), lo - 1] }[portfolioPage.basis] || [-1, -2];
    const canCompare = plo >= 0 && phi >= plo;
    const prior = (series, k) => (canCompare ? pfRange(series, { key: k }, plo, phi).value : null);
    const sum = (list) => Object.fromEntries(d.metrics.map((k) => [k, d.days.map((_, i) => { let s = 0, any = false; for (const x of list) { const v = x[k][i]; if (v != null) { s += v; any = true; } } return any ? s : null; })]));
    // ads and discounts reach us later than sales: days an app's figures are not in yet are left out of the percentages and, on both sides, out of the changes
    const part = (series, k, late, p, before) => { let s = 0, n = 0; for (let i = lo; i <= Math.min(hi, inTill(p, late)); i++) { const at = before ? plo + i - lo : i; if (before && at > phi) break; const v = series[k][at]; if (v != null) { s += v; n++; } } return n ? s : null; };
    const over = (e, ps, k, late, before) => { let s = 0, any = false; for (const p of ps) { const v = part(e.platforms?.[p] || none, k, late, p, before); if (v != null) { s += v; any = true; } } return any ? s : null; };
    const waits = (k) => ["zomato", "swiggy"].some((p) => inTill(p, k) < hi);
    const ONE = { "pf-z": ["zomato"], "pf-s": ["swiggy"], "pf-sum": ["zomato", "swiggy"] };
    const change = (e, series, k, m, cls) => { if (!canCompare) return "";
      const now = waits(k) ? over(e, ONE[cls], k, k, false) : val(series, k), was = waits(k) ? over(e, ONE[cls], k, k, true) : prior(series, k);
      return `<span class="pf-sub">${pfChangeCell(pfDelta(now, was), m)}</span>`; };
    const share = (e, num, den, cls) => { const at = (b) => { const a = over(e, ONE[cls], num, num, b), s = over(e, ONE[cls], den, num, b); return a == null || !s ? null : (100 * a) / s; };
      const v = at(false), p = canCompare ? at(true) : null;
      return pfCell(v, { kind: "pct" }, cls, canCompare ? `<span class="pf-sub">${ptsCell(v != null && p != null ? v - p : null, true)}</span>` : ""); };
    const trio = (e) => SPLIT.map(([k, , kind, num, den]) => { const m = { kind, neutral: k === "ad_spend" || k === "discounts" }, both = { "pf-z": e.platforms?.zomato || none, "pf-s": e.platforms?.swiggy || none, "pf-sum": e.series };
      if (num) return Object.keys(both).map((cls) => share(e, num, den, cls)).join("");
      return Object.entries(both).map(([cls, s]) => pfCell(val(s, k), m, cls, change(e, s, k, m, cls))).join("")
        + (k === "ad_spend" ? pfCell(pfRange(e.series, { key: k, times: 1.18 }, lo, hi).value, m, "pf-sum pf-gst", change(e, e.series, k, m, "pf-sum")) : ""); }).join("");
    // serviceability: the online % each platform reports, averaged over the outlets and days picked (carried as a sum and a count, so a client is exactly its outlets)
    const onVal = (blk, a, b) => { if (!blk || a < 0) return null; let s = 0, n = 0; for (let i = a; i <= b; i++) { s += blk.s[i]; n += blk.n[i]; } return n ? s / n : null; };
    const sumOn = (list, k) => ({ s: d.days.map((_, i) => list.reduce((t, x) => t + (x.online?.[k]?.s[i] || 0), 0)), n: d.days.map((_, i) => list.reduce((t, x) => t + (x.online?.[k]?.n[i] || 0), 0)) });
    const ptsCell = (diff, lower) => diff == null ? '<span class="muted">–</span>' : Math.abs(diff) < 0.05 ? '<span class="pf-chg pf-flat">▬ 0 pts</span>'
      : `<span class="pf-chg ${diff > 0 !== !!lower ? "pf-up" : "pf-down"}">${diff > 0 ? "▲" : "▼"} ${Math.abs(diff).toFixed(1)} pts</span>`;
    const availCell = (blk, cls) => { const v = onVal(blk, lo, hi), p = canCompare ? onVal(blk, plo, phi) : null;
      return `<td class="${cls}">${v == null ? "–" : v.toFixed(1) + "%"}${canCompare ? `<span class="pf-sub">${ptsCell(v != null && p != null ? v - p : null)}</span>` : ""}</td>`; };
    const avail = (e) => availCell(e.online?.zomato, "pf-z") + availCell(e.online?.swiggy, "pf-s") + availCell(e.online?.total, "pf-sum");
    const row = (client, e, cls, outlet) => `<tr class="${cls}">${nameCell(client, outlet)}${trio(e)}${avail(e)}</tr>`;
    const total = { id: 0, name: `All clients (${clients.length})`, series: sum(clients.map((c) => c.series)), platforms: { zomato: sum(clients.map((c) => c.platforms?.zomato || none)), swiggy: sum(clients.map((c) => c.platforms?.swiggy || none)) },
      online: { zomato: sumOn(clients, "zomato"), swiggy: sumOn(clients, "swiggy"), total: sumOn(clients, "total") } };
    const body = clients.map((c) => row(c, c, "", null) + (isOpen(c) ? outletsOf(c).map((o) => row(c, o, "pf-outlet", o)).join("") : "")).join("");
    return `<div class="pf-wrap"><table class="pf-table pf-split"><thead><tr><th class="pf-name" rowspan="2">Client</th>${SPLIT.map(([k, l]) => `<th class="pf-grp" colspan="${k === "ad_spend" ? 4 : 3}">${l}</th>`).join("")}<th class="pf-grp" colspan="3" title="The share of the time the store was online, as Zomato and Swiggy report it, averaged over the outlets and days. Swiggy's comes two days late.">Serviceability</th></tr>
      <tr>${[...SPLIT, [""]].map(([k]) => `<th class="pf-z">${logos.zomato}</th><th class="pf-s">${logos.swiggy}</th><th>Total</th>${k === "ad_spend" ? "<th>Total<small>with 18% GST</small></th>" : ""}`).join("")}</tr></thead>
      <tbody>${row(total, total, "pf-total", null)}${body}</tbody></table></div>`;
  };
  const basisLabel = pfSplitDates(d);
  const against = { day: "the same day last week", wtd: "the same days last week", mtd: "the same dates last month", range: "the same number of days just before" }[portfolioPage.basis];
  pfKeepPlace(page.querySelector("#pfBody"), () => { page.querySelector("#pfBody").innerHTML = portfolioPage.split ? (clients.length ? `<p class="muted pf-basis">Figures for <b>${esc(basisLabel)}</b>, Zomato and Swiggy next to each other. The change under each figure is against <b>${esc(against)}</b>. Serviceability is the online % each platform reports, averaged; Swiggy's comes two days late, so it shows a dash for the latest two days. Ad spend % is ad spend before GST ÷ net sales; discount % is discounts ÷ gross sales.${splitLate()}</p>${splitTable()}` : '<div class="card empty-state"><h3>No clients</h3><p>Nothing matches, or no figures have come in for this month yet.</p></div>') : rows.length && byWeek ? `<div class="pf-wrap"><table class="pf-table"><thead><tr>${th("name", "Client", "pf-name")}${weekHead}${th("mtd", `MTD<small>till ${refLabel}</small>`)}${th("lmtd", "Last month<small>same dates</small>", "pf-lm")}${th("dmom", "Month on month<small>vs same dates</small>", "pf-lm")}</tr></thead>
      <tbody>${line(total, pfRow(total, m, d), "pf-total")}${rows.map((r) => line(r.client, r, "") + outletRows(r.client)).join("")}</tbody></table></div>` : rows.length ? `<div class="pf-wrap"><table class="pf-table"><thead><tr>
      ${th("name", "Client", "pf-name")}${th("day", `${refLabel}<small>the day</small>`)}${th("lw", `${lastWeekLabel}<small>same day last week</small>`, "pf-lw")}${th("dl", "Change<small>vs last week</small>", "pf-lw")}${th("lm", `${lastMonthLabel}<small>same date last month</small>`, "pf-lm")}${th("dlm", "Change<small>vs last month</small>", "pf-lm")}${th("wtd", "WTD<small>week so far</small>")}${th("lwtd", "Last week<small>same days</small>", "pf-lw")}${th("dwow", "Week on week<small>vs same days</small>", "pf-lw")}${th("mtd", "MTD<small>month so far</small>")}${th("lmtd", "Last month<small>same dates</small>", "pf-lm")}${th("dmom", "Month on month<small>vs same dates</small>", "pf-lm")}
      ${avgs ? `<th>WTD avg<small>per day</small></th><th>MTD avg<small>per day</small></th>${th("dw", "Day vs<small>WTD avg</small>")}${th("dm", "Day vs<small>MTD avg</small>")}` : ""}${ranged ? th("rt", "Range total<small>all days picked</small>") + "<th>Range avg<small>per day</small></th>" : ""}${dayHead}</tr></thead>
      <tbody>${line(total, pfRow(total, m, d), "pf-total")}${rows.map((r) => line(r.client, r, "") + outletRows(r.client)).join("")}</tbody></table></div>`
    : '<div class="card empty-state"><h3>No clients</h3><p>Nothing matches, or no figures have come in for this month yet.</p></div>'; }, top);
  drawNeeds(page);
  page.querySelectorAll("[data-sort]").forEach((h) => h.addEventListener("click", () => {
    const k = h.dataset.sort;
    portfolioPage.sort = { key: k, dir: portfolioPage.sort.key === k ? -portfolioPage.sort.dir : k === "name" ? 1 : -1 };
    drawPortfolioBody(page, true);
  }));
  page.querySelectorAll("[data-ref]").forEach((h) => h.addEventListener("click", () => setPortfolioRef(page, h.dataset.ref)));
  page.querySelectorAll("[data-tog]").forEach((b) => b.addEventListener("click", (e) => {
    e.stopPropagation();
    const id = Number(b.dataset.tog), { open, shut } = portfolioPage, opened = isOpen(d.clients.find((c) => c.id === id));
    if (portfolioPage.all) { portfolioPage.all = false; d.clients.forEach((c) => open.add(c.id)); }
    if (opened) { open.delete(id); shut.add(id); } else { open.add(id); shut.delete(id); }
    drawPortfolioBody(page);
    page.querySelector(`[data-tog="${id}"] .pf-tog`)?.focus({ preventScroll: true });
  }));
  const sp = portfolioPage.split, ranged2 = d.range_from != null;
  if (page.querySelector("#pfSplit")) page.querySelector("#pfSplit").className = `btn ${sp ? "blue" : "light"}`;
  page.querySelector("#pfMetrics").hidden = sp;
  page.querySelectorAll("[data-platform]").forEach((b) => { b.className = `btn ${!sp && b.dataset.platform === portfolioPage.platform ? "blue" : "light"}`; });
  page.querySelector("#pfBasis").hidden = !sp; page.querySelector("#pfDays").hidden = sp || byWeek; page.querySelector("#pfPlats").hidden = sp || pfDining();
  page.querySelectorAll("[data-by]").forEach((b) => { b.className = `btn ${!sp && (b.dataset.by === "weeks") === byWeek ? "blue" : "light"}`; });
  page.querySelectorAll("[data-basis]").forEach((b) => { b.hidden = (b.dataset.basis === "range") !== ranged2; b.className = `btn ${b.dataset.basis === portfolioPage.basis ? "blue" : "light"}`; });
  page.querySelectorAll("[data-step]").forEach((b) => { b.disabled = !pfStep(Number(b.dataset.step)); });
  const daysBtn = page.querySelector("#pfDays");
  if (daysBtn) { daysBtn.textContent = portfolioPage.collapsed ? "Show all days" : "Hide other days"; daysBtn.className = `btn ${portfolioPage.collapsed ? "blue" : "light"}`; }
  const avgBtn = page.querySelector("#pfAvgs");
  avgBtn.hidden = sp || byWeek; avgBtn.textContent = avgs ? "Hide averages" : "Show averages"; avgBtn.className = `btn ${avgs ? "blue" : "light"}`;
  pfPeriodLabel(page);
  const allBtn = page.querySelector("#pfOutlets");
  if (allBtn) allBtn.textContent = portfolioPage.all ? "Hide all outlets" : "Show all outlets";
  const s = portfolioPage.show, every = s.ids && s.sub && s.city;
  page.querySelectorAll("[data-show]").forEach((b) => { const k = b.dataset.show, on = k === "all" ? every : s[k]; b.classList.toggle("blue", on); b.classList.toggle("light", !on); });
}

// Needs attention, a button on the Delivery sheet: every outlet on the sheet with something to act on, worst first (apps/consult/action_points.py)
const PF_NEEDS = [["urgent", "Urgent"], ["watch", "Watch"], ["ok", "No action needed"], ["none", "Not enough figures"]];
// {level, points}: with one app picked, only that app's points count
function pfNeed(id) {
  const o = portfolioPage.needs?.get(id), p = portfolioPage.platform;
  const points = (o?.points || []).filter((x) => !p || x.platform === p), judged = (o?.judged || []).some((x) => !p || x === p);
  return { points, brand: o?.brand_id, level: points.some((x) => x.level === "urgent") ? "urgent" : points.length ? "watch" : judged ? "ok" : "none" };
}
async function loadNeeds(page) {
  try { portfolioPage.needs = new Map((await api("/staff/action-points")).outlets.map((o) => [o.id, o])); }
  catch (e) { const b = page.querySelector("#pfNeedsBtn"); if (b) b.title = `Couldn't work this out: ${userMessage(e)}`; return; }
  drawNeeds(page);
}
function drawNeeds(page) {
  const box = page.querySelector("#pfNeeds"), btn = page.querySelector("#pfNeedsBtn"), d = portfolioPage.data;
  if (!box || !d || !portfolioPage.needs) return;
  const top = (x) => Math.max(0, ...x.points.map((y) => (y.level === "urgent" ? 1e9 : 0) + y.rupees));
  const all = d.clients.flatMap((c) => (c.outlets || []).map((o) => ({ o, c, ...pfNeed(o.id) }))).sort((a, b) => top(b) - top(a) || a.o.name.localeCompare(b.o.name));
  const n = Object.fromEntries(PF_NEEDS.map(([k]) => [k, all.filter((x) => x.level === k).length]));
  btn.disabled = false;
  btn.innerHTML = `Needs attention${n.urgent ? ` <span class="pf-need urgent">${n.urgent} urgent</span>` : ""}`;
  if (!box.open) return;
  const name = (x) => { const b = x.o.brand || "", w = x.o.area || x.o.outlet || ""; return w && !b.toLowerCase().includes(w.toLowerCase()) ? `${b} · ${w}` : b || x.o.name; };
  // the points a row is about: the ones of the picked level and reason. Its first line is the reason, not the fall in sales the sheet already shows
  const about = (x) => x.points.filter((y) => (portfolioPage.need !== "urgent" || y.level === "urgent") && (!portfolioPage.needWhy || y.cause === portfolioPage.needWhy));
  const main = (x) => about(x).reduce((a, z) => (!a || (z.cause !== "none") - (a.cause !== "none") || z.rupees - a.rupees) > 0 ? z : a, null);
  const row = (x) => {
    if (!x.points.length) return `<li class="pf-needrow"><div><b>${esc(name(x))}</b><small>${esc(x.c.name)}${x.o.city ? ` · ${esc(x.o.city)}` : ""}</small></div></li>`;
    const y = main(x), more = x.points.length - 1, open = portfolioPage.needOpen === x.o.id;
    return `<li class="pf-needrow ${x.level} ${open ? "open" : ""}"><button type="button" data-need="${x.o.id}" aria-expanded="${open}"><span class="pf-needname"><b>${esc(name(x))}</b><small>${esc(x.c.name)}${x.o.city ? ` · ${esc(x.o.city)}` : ""}</small>
          <small>${apApp(y.platform)}${y.kind === "drop" ? `${apMoney(y.rupees)} less this week (${Math.round(y.change_pct)}%)` : `${apMoney(y.rupees)} ${esc(y.money)}`}</small></span>
        <span class="pf-needwhat">${esc(y.label)}<small>${esc(y.why[0] || y.what)}</small><small class="pf-needdo"><b>Do:</b> ${esc(y.do)}</small>${more ? `<small>+ ${plural(more, "more point")}</small>` : ""}</span><span class="pf-needgo">${open ? "▾" : "▸"}</span></button>
      ${open ? `<div class="pf-needopen">${x.points.map(apCard).join("")}<button type="button" class="btn light" data-deep="${x.brand}">See the whole brand ›</button></div>` : ""}</li>`;
  };
  const list = () => {
    const q = portfolioPage.needQ.trim().toLowerCase();
    const shown = all.filter((x) => x.level === portfolioPage.need && (!x.points.length || about(x).length) && (!q || [x.o.name, x.o.brand, x.o.area, x.o.city, x.c.name].some((t) => String(t || "").toLowerCase().includes(q))));
    if (shown.some((x) => x.points.length)) shown.sort((a, b) => (main(a).cause === "none") - (main(b).cause === "none") || main(b).rupees - main(a).rupees);  // a reason to act on first
    const ul = box.querySelector(".pf-needlist"), at = ul.scrollTop;
    ul.innerHTML = shown.map(row).join("") || `<li class="muted pf-neednone">${q ? "Nothing matches." : "No outlets here."}</li>`;
    ul.scrollTop = at;
    ul.querySelectorAll("[data-need]").forEach((b) => b.addEventListener("click", () => {
      const id = Number(b.dataset.need);
      portfolioPage.needOpen = portfolioPage.needOpen === id ? null : id;
      list();
      ul.querySelector(".pf-needrow.open")?.scrollIntoView({ block: "nearest" });
    }));
    const open = shown.find((x) => x.o.id === portfolioPage.needOpen && x.points.length);
    if (!open) return;
    apMarks(ul, open.points, open.brand, () => loadNeeds(page));
    ul.querySelector("[data-deep]").addEventListener("click", async (e) => {
      e.currentTarget.disabled = true;
      try {
        apView.tab = "todo";
        if (open.brand !== state.brandId) { await loadBrand(open.brand); if ($("#brandSelect")) $("#brandSelect").value = open.brand; }
        box.close();
        location.hash = "#/action_points";
      } catch (err) { toast(userMessage(err)); }
    });
  };
  const said = { urgent: "Sales in the last 7 days are down 30% or more, or by ₹10,000 or more, against a usual week.", watch: "A smaller drop, ads bringing too little, or a bigger discount that isn't paying back.",
    ok: "We checked sales here and found nothing to act on.", none: "Some days are missing, or the outlet is too new, so we can't judge sales yet." }[portfolioPage.need];
  // the reasons found in this group, the most common first: pick one to see every outlet with it
  const whys = new Map(), acts = ["urgent", "watch"].includes(portfolioPage.need);
  if (acts) for (const x of all) if (x.level === portfolioPage.need) for (const [k, l] of new Map(x.points.filter((y) => portfolioPage.need !== "urgent" || y.level === "urgent").map((y) => [y.cause, y.label]))) whys.set(k, { l, n: (whys.get(k)?.n || 0) + 1 });
  if (portfolioPage.needWhy && !whys.has(portfolioPage.needWhy)) portfolioPage.needWhy = "";
  const whyChips = [...whys].sort((a, b) => (a[0] === "none") - (b[0] === "none") || b[1].n - a[1].n);
  const was = box.querySelector(".pf-needlist")?.scrollTop || 0;
  box.innerHTML = `<header><h3>What to fix first</h3><button type="button" class="btn light" id="pfNeedShut">Close</button></header>
    <div class="pf-needbar"><div class="pf-needchips">${PF_NEEDS.map(([k, l]) => `<button type="button" class="pf-needchip ${k} ${portfolioPage.need === k ? "sel" : ""}" data-only-need="${k}">${l} <b>${n[k]}</b></button>`).join("")}</div>
      <input type="search" id="pfNeedFind" placeholder="Find an outlet, brand or client" value="${esc(portfolioPage.needQ)}"></div>
    <p class="muted">${said}</p>
    ${acts && whyChips.length ? `<div class="pf-whys"><span class="muted">Reason</span>${[["", { l: "All", n: n[portfolioPage.need] }], ...whyChips].map(([k, v]) => `<button type="button" class="pf-why ${portfolioPage.needWhy === k ? "sel" : ""}" data-why="${k}">${esc(v.l)} <b>${v.n}</b></button>`).join("")}</div>` : ""}<ul class="pf-needlist"></ul>`;
  list();
  box.querySelector(".pf-needlist").scrollTop = was;
  box.querySelector("#pfNeedShut").addEventListener("click", () => box.close());
  box.querySelector("#pfNeedFind").addEventListener("input", (e) => { portfolioPage.needQ = e.target.value; list(); });
  box.querySelectorAll("[data-only-need]").forEach((b) => b.addEventListener("click", () => {
    Object.assign(portfolioPage, { need: b.dataset.onlyNeed, needWhy: "", needOpen: null });
    box.querySelector(".pf-needlist").scrollTop = 0;
    drawNeeds(page);
  }));
  box.querySelectorAll("[data-why]").forEach((b) => b.addEventListener("click", () => {
    Object.assign(portfolioPage, { needWhy: b.dataset.why, needOpen: null });
    box.querySelector(".pf-needlist").scrollTop = 0;
    drawNeeds(page);
  }));
}

// Side by side: the dates its figures cover, in words
function pfSplitDates(d) {
  if (d.ref_index == null) return "–";
  const b = portfolioPage.basis, first = b === "wtd" ? pfWeekStart(d.ref) : b === "mtd" ? d.ref.slice(0, 8) + "01" : b === "range" ? d.days[d.range_from] : d.ref;
  const say = (iso, opts) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", ...opts });
  return first === d.ref ? say(d.ref, { weekday: "short", year: "numeric" }) : `${say(first, first.slice(0, 4) === d.ref.slice(0, 4) ? {} : { year: "numeric" })} – ${say(d.ref, { year: "numeric" })}`;
}
// Side by side, the ‹ › buttons: one day, week, month or picked stretch earlier or later. null when that has not happened yet
function pfStep(dir) {
  const { basis, ref, from, to } = portfolioPage, t = new Date(), today = `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
  const last = pfShift(today, -1), upTo = (iso) => (iso > last ? last : iso);  // yesterday: today's figures are not in yet
  if (!ref) return null;
  if (basis === "range") {
    const n = Math.round((new Date(to + "T12:00:00") - new Date(from + "T12:00:00")) / 864e5) + 1, a = pfShift(from, dir * n), b = pfShift(to, dir * n);
    return a > last ? null : { from: a, to: upTo(b) };
  }
  if (basis === "wtd") { const mon = pfShift(pfWeekStart(ref), 7 * dir); return mon > last ? null : { ref: upTo(pfShift(mon, 6)) }; }
  if (basis === "mtd") {
    const [y, m] = ref.split("-").map(Number), at = new Date(y, m - 1 + dir, 1), first = `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}-01`;
    return first > last ? null : { ref: upTo(pfShift(first, new Date(at.getFullYear(), at.getMonth() + 1, 0).getDate() - 1)) };
  }
  const day = pfShift(ref, dir);
  return day > last ? null : { ref: day };
}

// the period button: the picked range, the week shown, or the month
function pfPeriodLabel(page) {
  const { from, to, week, data: d } = portfolioPage;
  const fd = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  const monday = week && d.ref_index != null ? pfWeekStart(d.ref) : "";
  page.querySelector("#pfPeriod").textContent = (portfolioPage.split && d.ref_index != null ? pfSplitDates(d) : from && to ? `${fd(from)} – ${fd(to)}` : monday ? `Week ${fd(monday)} – ${fd(pfShift(monday, 6))}`
    : new Date(portfolioPage.month + "-01T00:00:00").toLocaleDateString("en-IN", { month: "long", year: "numeric" })) + " ▾";
}

async function setPortfolioRef(page, iso) {
  const d = portfolioPage.data, week = pfWeekStart(iso);
  if (iso.slice(0, 7) !== d.month) { Object.assign(portfolioPage, { ref: iso, month: iso.slice(0, 7) }); return loadPortfolio(page); }  // another month: its figures are not here
  if (!d.days.includes(iso) || !d.days.includes(pfShift(week, -7)) || !d.days.includes(pfShift(iso, -7)) || !d.days.includes(pfMonthBack(iso))) { portfolioPage.ref = iso; return loadPortfolio(page); }  // its week began in the month before the figures we hold
  Object.assign(d, { ref: iso, ref_index: d.days.indexOf(iso), week_from: d.days.indexOf(week) });
  portfolioPage.ref = iso;
  portfolioPage.ask = (portfolioPage.ask || 0) + 1;  // figures still on their way for the day before this click are not wanted any more
  drawPortfolioBody(page);
}

// the picker: which outlets are ticked ("" = all). A brand with every outlet ticked is sent as the brand, otherwise outlet by outlet.
function pfPickParams() {
  const sel = portfolioPage.pick;
  if (!sel.size) return { brands: "", outlets: "" };
  const brands = [], outlets = [];
  for (const c of portfolioPage.options) for (const b of c.brands) {
    const on = b.outlets.filter((o) => sel.has(o.id));
    if (on.length === b.outlets.length) brands.push(b.id); else on.forEach((o) => outlets.push(o.id));
  }
  return { brands: brands.join(","), outlets: outlets.join(",") };
}
function pfPickLabel(page) {
  const sel = portfolioPage.pick, btn = page.querySelector("#pfPickBtn");
  if (!btn) return;
  const brands = portfolioPage.options.flatMap((c) => c.brands).filter((b) => b.outlets.some((o) => sel.has(o.id)));
  const picked = brands.length === 1 ? brands[0].outlets.filter((o) => sel.has(o.id)) : [];
  btn.className = `btn ${sel.size ? "blue" : "light"}`;
  btn.textContent = (!sel.size ? "All brands & outlets" : brands.length !== 1 ? `${plural(brands.length, "brand")} · ${plural(sel.size, "outlet")}`
    : picked.length === brands[0].outlets.length ? brands[0].name : `${brands[0].name} · ${picked.length === 1 ? picked[0].name : plural(picked.length, "outlet")}`) + " ▾";
  page.querySelector("#pfPickClear").hidden = !sel.size;
}
function pfPickDraw(page, draft) {
  const q = (page.querySelector("#pfPickFind").value || "").trim().toLowerCase();
  const hit = (...t) => !q || t.some((x) => String(x || "").toLowerCase().includes(q));
  let shown = 0, html = "";
  for (const c of portfolioPage.options.filter(pfInTeam)) {
    let part = "";
    for (const b of c.brands) {
      const outs = b.outlets.filter((o) => hit(c.name, b.name, o.name));
      if (!outs.length) continue;
      shown += outs.length;
      const on = b.outlets.filter((o) => draft.has(o.id)).length;
      part += `<details class="pf-pickbrand" ${q || on ? "open" : ""}><summary><input type="checkbox" data-pbrand="${b.id}" aria-label="Tick ${esc(b.name)}" ${on === b.outlets.length ? "checked" : ""}><button type="button" class="pf-only" data-only="${b.outlets.map((o) => o.id).join(",")}"><b>${esc(b.name)}</b></button><span class="pf-more">${on ? `${on} of ` : ""}${plural(b.outlets.length, "outlet")}</span></summary>
        <div class="pf-pickouts">${outs.map((o) => `<div><input type="checkbox" data-pout="${o.id}" aria-label="Tick ${esc(o.name)}" ${draft.has(o.id) ? "checked" : ""}><button type="button" class="pf-only" data-only="${o.id}">${esc(o.name)}</button></div>`).join("")}</div></details>`;
    }
    if (part) html += `<div class="pf-pickclient">${esc(c.name)}</div>${part}`;
  }
  page.querySelector("#pfPickList").innerHTML = html || '<p class="muted">Nothing matches.</p>';
  page.querySelector("#pfPickCount").textContent = `${draft.size} outlet${draft.size === 1 ? "" : "s"} ticked`;
  page.querySelectorAll("#pfPickList [data-pbrand]").forEach((x) => { const b = portfolioPage.options.flatMap((c) => c.brands).find((y) => String(y.id) === x.dataset.pbrand), on = b.outlets.filter((o) => draft.has(o.id)).length; x.indeterminate = on > 0 && on < b.outlets.length; });
  return shown;
}

async function loadPortfolio(page) {
  const body = page.querySelector("#pfBody"), ask = (portfolioPage.ask = (portfolioPage.ask || 0) + 1);
  const said = ["Loading every client's figures…", "This is a big sheet, a few more seconds…"];
  const old = body.querySelector(".pf-wrap");
  if (old) {  // a table is up already: keep it, greyed out, with a line on top saying new figures are coming
    body.querySelector(".pf-wait")?.remove();
    old.classList.add("pf-stale");
    old.insertAdjacentHTML("beforebegin", `<div class="pf-wait ld-top" role="status"><span class="ld-ring"></span><b class="ld-msg">Updating the figures…</b></div>`);
  } else { body.innerHTML = `<div class="card" role="status">${loaderHtml("table", said)}</div>`; runLoader(body); }
  const qs = new URLSearchParams();
  if (portfolioPage.from && portfolioPage.to) { qs.set("from", portfolioPage.from); qs.set("to", portfolioPage.to); }
  else {
    if (portfolioPage.month) qs.set("month", portfolioPage.month);
    if (portfolioPage.ref) qs.set("date", portfolioPage.ref);
  }
  if (portfolioPage.platform) qs.set("platform", portfolioPage.platform);
  if (portfolioPage.split) qs.set("split", "1");
  if (pfDining()) qs.set("side", "dining");
  const picked = pfPickParams();
  if (picked.brands) qs.set("brands", picked.brands);
  if (picked.outlets) qs.set("outlets", picked.outlets);
  if (portfolioPage.team) qs.set("team", portfolioPage.team);
  let got;
  try { got = await api(`/staff/portfolio${qs.toString() ? `?${qs}` : ""}`); }
  catch (e) { if (ask !== portfolioPage.ask) return; throw e; }
  if (ask !== portfolioPage.ask) return;  // something else was picked meanwhile: its answer is the one to show
  portfolioPage.data = got;
  if (portfolioPage.justPicked && got.clients.length === 1) portfolioPage.open.add(got.clients[0].id);  // picked one: its outlets are what they came for
  portfolioPage.justPicked = false;
  portfolioPage.month = portfolioPage.data.month;
  portfolioPage.ref = portfolioPage.data.ref;
  if (portfolioPage.data.options) portfolioPage.options = portfolioPage.data.options;
  pfPickLabel(page);
  const un = got.unread || [];
  page.querySelector("#pfUnread").innerHTML = un.length ? `<details class="card pf-unread"><summary><b>${plural(un.length, "dining outlet")}</b> ${un.length === 1 ? "has" : "have"} no sales read for these dates and ${un.length === 1 ? "is" : "are"} not in the totals</summary><ul>${un.map((o) => `<li>${esc(o.client)} · ${esc(o.name)}${o.res_id ? ` <span class="muted">Zomato ${esc(o.res_id)}</span>` : ""}</li>`).join("")}</ul></details>` : "";
  const { from, to } = portfolioPage;
  page.querySelector("#pfMonth").value = portfolioPage.month;
  page.querySelector("#pfFrom").value = from;
  page.querySelector("#pfTo").value = to;
  drawPortfolioBody(page);
}

// the views of the portfolio: the daily sheet for delivery and for dining, and the month's delivery targets
const pfTabs = (on) => `<div class="seg pf-tabs">${[["", "Delivery"], ["dining", "Dining"], ["wallet", "Wallet share"], ["targets", "Delivery targets"]].map(([k, l]) => `<button class="btn ${k === on ? "blue" : "light"}" data-pftab="${k}">${l}</button>`).join("")}</div>`;
function pfTabClicks(page) {
  page.querySelectorAll("[data-pftab]").forEach((b) => b.addEventListener("click", () => {
    if (portfolioPage.tab === b.dataset.pftab) return;
    const was = pfDining();
    portfolioPage.tab = b.dataset.pftab;
    if (was !== pfDining()) {  // other outlets and other figures: nothing picked or opened on one side is carried to the other
      Object.assign(portfolioPage, { data: null, options: [], pick: new Set(), split: false, platform: "", q: "", ref: "" });
      if (!pfMetrics().some((m) => m.key === portfolioPage.metric)) portfolioPage.metric = "net_sales";
    }
    portfolioPage.ask = (portfolioPage.ask || 0) + 1;  // an answer still on its way for the other view is dropped
    renderPortfolio(page).catch((err) => toast(userMessage(err)));
  }));
}

// Wallet share: what ₹100 of food goes on, outlet by outlet, and what happens when one part is held and another moved (apps/consult/wallet.py)
const WS_PARTS = [["discount", "Discount"], ["ads", "Ads (with GST)"], ["fees", "App fees"], ["other", "Tax and other"], ["keeps", "Client gets"]];
const walletPage = { data: null, app: "zomato", q: "", only: "ready", sort: { key: "keeps", dir: 1 }, shown: 50, ask: 0, plan: null };
const wsName = (x) => (x.area && !x.brand.toLowerCase().includes(x.area.toLowerCase()) ? `${x.brand} · ${x.area}` : x.brand);
const wsPct = (v) => `${(Math.round(v * 10) / 10).toFixed(1).replace(/\.0$/, "")}%`;
const wsShare = (x, k) => (100 * x[k]) / x.food;
// a part below zero (a client left with less than nothing) has no width in the bar, its figure still says it
const wsBar = (share) => `<div class="ws-bar" role="img" aria-label="${WS_PARTS.map(([k, l]) => `${l} ${wsPct(share(k))}`).join(", ")}">${WS_PARTS.map(([k, l]) => `<i class="${k}" style="flex:${Math.max(0, share(k)).toFixed(2)} 0 0" title="${l} ${wsPct(share(k))}"></i>`).join("")}</div>`;

async function renderWallet(page) {
  const ask = ++walletPage.ask;
  page.innerHTML = `<div class="page-head"><div><h2>Client portfolio</h2><p class="muted">Where every ₹100 of food goes: discounts, ads, the app, and what the client gets. Click an outlet to try a different split.</p>
      <details class="muted"><summary>How to read this</summary><p>Food value is items and packaging before the discount. The figures cover the last 28 full days, about two days late because ads arrive late. Discount and ad spend are the app's own daily figures; ads include the 18% GST the app adds.
      App fees and tax come from paid statements. Days that are not paid yet use the outlet's own rate from its latest paid orders, so they are estimated. Client gets is before Hyperpure, display ads and old dues, which are listed apart when you open an outlet. An outlet with something missing shows no split.</p></details></div>${pfTabs("wallet")}</div>
    <div class="act-pick act-bar"><div class="seg">${[["zomato", "Zomato"], ["swiggy", "Swiggy"]].map(([k, l]) => `<button class="btn light" data-wsapp="${k}">${l}</button>`).join("")}</div>
      <select id="wsTeam" class="pf-metric" aria-label="Team">${[["", "All teams"], ...TEAMS.map(([k, l]) => [k, `${l} team`]), ["none", "No team yet"]].map(([k, l]) => `<option value="${k}" ${k === portfolioPage.team ? "selected" : ""}>${l}</option>`).join("")}</select>
      <input type="search" id="wsFind" placeholder="Find a client, brand or outlet" value="${esc(walletPage.q)}"><div id="wsOnly" class="pf-needchips"></div></div>
    <div id="wsBody"><p class="muted">Working it out…</p></div><dialog id="wsBox" class="pf-needs ws-box" aria-label="Try a different split"></dialog>`;
  pfTabClicks(page);
  const box = page.querySelector("#wsBox");
  box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
  page.querySelectorAll("[data-wsapp]").forEach((b) => b.addEventListener("click", () => { Object.assign(walletPage, { app: b.dataset.wsapp, shown: 50 }); drawWallet(page); }));
  page.querySelector("#wsTeam").addEventListener("change", (e) => {
    portfolioPage.team = e.target.value; walletPage.shown = 50;
    portfolioPage.options.filter((c) => !pfInTeam(c)).forEach((c) => c.brands.forEach((b) => b.outlets.forEach((o) => portfolioPage.pick.delete(o.id))));
    drawWallet(page);
  });
  page.querySelector("#wsFind").addEventListener("input", (e) => { walletPage.q = e.target.value; walletPage.shown = 50; drawWallet(page); });
  try { walletPage.data = await api("/staff/wallet-share"); }
  catch (e) { if (ask === walletPage.ask && portfolioPage.tab === "wallet") page.querySelector("#wsBody").innerHTML = `<div class="card empty-state"><h3>Couldn't load this</h3><p>${esc(userMessage(e))}</p></div>`; return; }
  if (ask === walletPage.ask && portfolioPage.tab === "wallet" && page.querySelector("#wsBody")) drawWallet(page);
}

function drawWallet(page) {
  const d = walletPage.data, body = page.querySelector("#wsBody");
  if (!d || !body) return;
  page.querySelectorAll("[data-wsapp]").forEach((b) => { b.classList.toggle("blue", b.dataset.wsapp === walletPage.app); b.classList.toggle("light", b.dataset.wsapp !== walletPage.app); });
  const q = walletPage.q.trim().toLowerCase();
  const mine = d.outlets.filter((x) => x.platform === walletPage.app && pfInTeam(x) && (!q || [x.brand, x.area, x.city, x.client].some((t) => t.toLowerCase().includes(q))));
  const ready = mine.filter((x) => !x.missing.length), gaps = mine.filter((x) => x.missing.length);
  const only = page.querySelector("#wsOnly");
  only.innerHTML = [["ready", "Ready", ready.length], ["gaps", "Data missing", gaps.length]].map(([k, l, n]) => `<button type="button" class="pf-needchip ${walletPage.only === k ? "sel" : ""}" data-wsonly="${k}">${l} <b>${n}</b></button>`).join("");
  only.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { Object.assign(walletPage, { only: b.dataset.wsonly, shown: 50 }); drawWallet(page); }));
  const more = (n) => (n > walletPage.shown ? `<button class="btn light" id="wsMore">Show ${Math.min(50, n - walletPage.shown)} more</button>` : "");
  if (walletPage.only === "gaps") {
    const list = [...gaps].sort((a, b) => a.missing.length - b.missing.length || wsName(a).localeCompare(wsName(b)));
    body.innerHTML = `<p class="muted">${Object.entries(d.need).map(([k, l]) => `${l}: missing at <b>${gaps.filter((x) => x.missing.includes(k)).length}</b>`).join(" · ")}</p>
      ${list.length ? `<div class="table-wrap"><table class="ws-table"><thead><tr><th>Outlet</th><th>What is missing</th></tr></thead><tbody>${list.slice(0, walletPage.shown).map((x) => `<tr><td><b>${esc(wsName(x))}</b><small>${esc(x.client)}${x.city ? ` · ${esc(x.city)}` : ""}</small></td><td>${x.missing.map((k) => esc(d.need[k])).join("<br>")}</td></tr>`).join("")}</tbody></table></div>${more(list.length)}` : '<p class="muted">Nothing is missing here.</p>'}`;
  } else if (!ready.length) {
    body.innerHTML = `<div class="card empty-state"><h3>No outlet is ready here</h3><p>${q ? "Nothing matches with every figure in." : "Look under Data missing to see what is not in yet."}</p></div>`;
  } else {
    const { key, dir } = walletPage.sort, val = (x) => (key === "name" ? wsName(x) : key === "food" ? x.food / x.days : wsShare(x, key));
    ready.sort((a, b) => dir * (key === "name" ? val(a).localeCompare(val(b)) : val(a) - val(b)));
    const sum = Object.fromEntries(["food", ...WS_PARTS.map(([k]) => k)].map((k) => [k, ready.reduce((t, x) => t + x[k], 0)]));
    const heads = [["name", "Outlet"], ["food", "Food a week"], ["", "Out of every ₹100"], ...WS_PARTS];
    body.innerHTML = `<div class="card ws-total"><b>${plural(ready.length, "outlet")} together, out of every ₹100 of food</b>${wsBar((k) => wsShare(sum, k))}<div class="ws-key">${WS_PARTS.map(([k, l]) => `<span><i class="${k}"></i>${l} <b>${wsPct(wsShare(sum, k))}</b></span>`).join("")}</div></div>
      <div class="table-wrap"><table class="ws-table"><thead><tr>${heads.map(([k, l]) => `<th class="${["name", ""].includes(k) ? "" : "num"}">${k ? `<button type="button" data-wssort="${k}">${l}${key === k ? (dir > 0 ? " ▲" : " ▼") : ""}</button>` : l}</th>`).join("")}</tr></thead>
      <tbody>${ready.slice(0, walletPage.shown).map((x) => `<tr class="ws-row" data-ws="${x.id}"><td><button type="button"><b>${esc(wsName(x))}</b></button><small>${esc(x.client)}${x.city ? ` · ${esc(x.city)}` : ""}</small></td><td class="num">${apMoney((x.food / x.days) * 7)}</td><td class="ws-barcell">${wsBar((k) => wsShare(x, k))}</td>${WS_PARTS.map(([k]) => `<td class="num ${k === "keeps" ? "ws-keeps" : ""}">${wsPct(wsShare(x, k))}</td>`).join("")}</tr>`).join("")}</tbody></table></div>${more(ready.length)}`;
    body.querySelectorAll("[data-wssort]").forEach((b) => b.addEventListener("click", () => {
      const k = b.dataset.wssort;
      walletPage.sort = { key: k, dir: walletPage.sort.key === k ? -walletPage.sort.dir : ["name", "keeps"].includes(k) ? 1 : -1 };
      drawWallet(page);
    }));
    body.querySelectorAll("[data-ws]").forEach((r) => r.addEventListener("click", () => openWallet(page, ready.find((x) => x.id === Number(r.dataset.ws)))));
  }
  body.querySelector("#wsMore")?.addEventListener("click", () => { walletPage.shown += 50; drawWallet(page); });
}

// Fees and tax are charged on what is left after the discount, so they move with it: gets = (100 - discount) x (1 - rate) - ads.
const WS_MAX = { discount: 70, ads: 60, keeps: 100 };
function wsSolve(p, moved, value) {
  const left = 1 - p.rate, third = ["keeps", "discount", "ads"].find((k) => k !== p.hold && k !== moved);
  const find = {
    keeps: (v) => (100 - v.discount) * left - v.ads,
    ads: (v) => (100 - v.discount) * left - v.keeps,
    discount: (v) => 100 - (v.keeps + v.ads) / left,
  };
  const v = { ...p.now, [moved]: Math.min(WS_MAX[moved], Math.max(0, value)) };
  v[third] = find[third](v);
  const kept = Math.min(WS_MAX[third], Math.max(0, v[third]));  // the part that gives way has run out: the one being moved stops there
  if (Math.abs(kept - v[third]) > 1e-9) { v[third] = kept; v[moved] = find[moved](v); }
  return v;
}
// what this outlet's own earlier weeks say about the new spend: {log, notes}. log is null when they can't tell
function wsPast(x, p) {
  const week = (x.food / x.days) * 7, tell = { few: `there are only ${x.past.weeks} full weeks to compare, and 12 are needed`, same: "it hardly changed before", unclear: "earlier weeks show no clear link" };
  let log = 0;
  const notes = [];
  for (const [k, word, at, was] of [["ads", "Ads", (p.now.ads * week) / 1e5, (p.was.ads * week) / 1e5], ["discount", "Discount", p.now.discount, p.was.discount]]) {
    if (Math.abs(p.now[k] - p.was[k]) < 0.05) continue;
    const e = x.past[k];
    if (e.says !== "clear") { notes.push(`${word}: ${tell[e.says]}.`); log = null; continue; }
    if (at < e.low || at > e.high) { notes.push(`${word}: this outlet has only tried ${k === "ads" ? `${apMoney(e.low * 1000)} to ${apMoney(e.high * 1000)} a week` : `${wsPct(e.low)} to ${wsPct(e.high)}`}.`); log = null; continue; }
    if (log !== null) log += e.effect * (at - was);
  }
  return { log, notes };
}

function openWallet(page, x) {
  const box = page.querySelector("#wsBox"), week = (x.food / x.days) * 7;
  const was = Object.fromEntries(["discount", "ads", "keeps"].map((k) => [k, wsShare(x, k)]));
  const p = walletPage.plan = { hold: "keeps", rate: (x.fees + x.other) / (x.food - x.discount), was, now: { ...was } };
  const names = { keeps: "Client gets", discount: "Discount", ads: "Ads (with GST)" };
  box.innerHTML = `<header><div><h3>${esc(wsName(x))}</h3><small class="muted">${apApp(x.platform)} ${esc(x.client)} · ${apDay(x.from)} to ${apDay(x.till)} · food worth ${apMoney(week)} a week</small></div><button type="button" class="btn light" id="wsShut">Close</button></header>
    <div class="ws-in"><div id="wsNowBar"></div>
      <p class="ws-hold"><b>Keep the same:</b> ${Object.entries(names).map(([k, l]) => `<label><input type="radio" name="wsHold" value="${k}" ${k === p.hold ? "checked" : ""}> ${l}</label>`).join("")}</p>
      ${Object.entries(names).map(([k, l]) => `<div class="ws-slide" data-part="${k}"><span>${l}</span><input type="range" min="0" max="${WS_MAX[k]}" step="0.5" aria-label="${l}, out of ₹100"><output></output></div>`).join("")}
      <div id="wsSays"></div>
      <p class="muted ws-note">${x.exact ? `App fees are exact for ${x.exact} of the ${x.days} days, from paid statements. The rest use` : "App fees use"} this outlet's own rate from ${plural(x.paid_orders, "paid order")}, up to ${apDay(x.paid_till)}.</p>
      ${x.apart.length ? `<p class="muted ws-note"><b>Also in its latest paid statements, not counted above:</b> ${x.apart.map((a) => `${esc(a.label)} ${apMoney(a.amount)}`).join(" · ")}</p>` : ""}
      <button type="button" class="btn light" id="wsReset">Back to today's split</button></div>`;
  const draw = (moving) => {
    const now = p.now, after = 100 - now.discount, fees = after * p.rate, get = (now.keeps * week) / 100, had = (was.keeps * week) / 100, changed = ["discount", "ads", "keeps"].some((k) => Math.abs(now[k] - was[k]) >= 0.05);
    const share = (k) => (k === "fees" ? (fees * x.fees) / (x.fees + x.other || 1) : k === "other" ? (fees * x.other) / (x.fees + x.other || 1) : now[k]);
    box.querySelector("#wsNowBar").innerHTML = `${wsBar(share)}<div class="ws-key">${WS_PARTS.map(([k, l]) => `<span><i class="${k}"></i>${l} <b>${wsPct(share(k))}</b></span>`).join("")}</div>`;
    box.querySelectorAll(".ws-slide").forEach((r) => {
      const k = r.dataset.part, i = r.querySelector("input"), diff = now[k] - was[k];
      i.disabled = p.hold === k;
      if (moving !== i) i.value = now[k];
      r.classList.toggle("held", p.hold === k);
      r.querySelector("output").innerHTML = `<b>${wsPct(now[k])}</b> ${apMoney((now[k] * week) / 100)} a week${Math.abs(diff) >= 0.05 ? `<small>${diff > 0 ? "+" : "−"}${wsPct(Math.abs(diff))} · was ${wsPct(was[k])}</small>` : ""}`;
    });
    const says = box.querySelector("#wsSays");
    if (!changed) { says.innerHTML = '<p class="muted">Move a slider to see what changes.</p>'; return; }
    const need = get > 0 ? 100 * (had / get - 1) : null, past = wsPast(x, p);
    // the new ad money is a fixed amount: extra orders bring food, and the discount, fees and tax that go with it
    const grown = past.log === null ? null : Math.exp(past.log), then = grown === null ? null : (week * grown * after * (1 - p.rate)) / 100 - (now.ads * week) / 100;
    says.innerHTML = `<ul class="ws-says"><li><b>If sales stay the same,</b> the client gets ${apMoney(get)} a week, ${Math.abs(get - had) < 1 ? "the same as today" : `against ${apMoney(had)} today`}.</li>
      ${Math.abs(get - had) < 1 ? "" : need === null || had <= 0 ? "" : `<li><b>To leave the client with the same money,</b> food sold ${need > 0 ? `must grow by ${wsPct(need)}` : `could fall by ${wsPct(-need)}`}.</li>`}
      <li><b>Will sales change?</b> ${grown === null ? `We can't tell from this outlet's past. ${past.notes.map(esc).join(" ")}` : `Its earlier weeks point to about ${wsPct(Math.abs(100 * (grown - 1)))} ${grown >= 1 ? "more" : "fewer"} orders, which would leave the client ${apMoney(then)} a week. This is an estimate from ${x.past.weeks} weeks, not a promise.`}</li></ul>`;
  };
  box.querySelector("#wsShut").addEventListener("click", () => box.close());
  box.querySelector("#wsReset").addEventListener("click", () => { p.now = { ...was }; draw(); });
  box.querySelectorAll('[name="wsHold"]').forEach((r) => r.addEventListener("change", () => { Object.assign(p, { hold: r.value, now: { ...was } }); draw(); }));
  box.querySelectorAll(".ws-slide input").forEach((i) => {
    i.addEventListener("input", () => { p.now = wsSolve(p, i.closest(".ws-slide").dataset.part, Number(i.value)); draw(i); });
    i.addEventListener("change", () => draw());  // let go: the handle goes back to where the split stopped
  });
  draw();
  if (!box.open) box.showModal();
}

// monthly net sales targets by res ID, divided over the days by weekday, against what was sold
const targetPage = { by: "brand", q: "", only: "", shown: new Set(), sort: { key: "pace", dir: 1 }, brandResult: null, month: "", open: new Set(), days: new Set(), result: null, ask: 0 };
const tgBy = () => `<div class="seg">${[["brand", "By brand"], ["outlet", "By outlet"]].map(([k, l]) => `<button class="btn ${k === targetPage.by ? "blue" : "light"}" data-tgby="${k}">${l}</button>`).join("")}</div>`;
const tgTeams = () => `<select id="tgTeam" class="pf-metric">${[["", "All teams"], ...TEAMS.map(([k, l]) => [k, `${l} team`]), ["none", "No team yet"]].map(([k, l]) => `<option value="${k}" ${k === portfolioPage.team ? "selected" : ""}>${l}</option>`).join("")}</select>`;
// Safari has no month picker, it shows "2026-12" as plain text: a list of months instead
const tgMonths = () => {
  const now = new Date(), list = [];
  for (let i = 3; i >= -12; i--) { const d = new Date(now.getFullYear(), now.getMonth() + i, 1); list.push(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`); }
  if (!list.includes(targetPage.month)) list.push(targetPage.month);
  return `<select id="tgMonth" class="pf-metric" aria-label="Month">${list.map((v) => `<option value="${esc(v)}" ${v === targetPage.month ? "selected" : ""}>${new Date(`${v}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</option>`).join("")}</select>`;
};
// the one set Excel for targets: brands and outlets, a column per month
const tgFormatBtn = '<button class="btn light" id="tgFormat" title="The Excel to fill in: targets by brand or by outlet, for this month and the next five">Download target format</button>';
const tgFormatClick = (page) => page.querySelector("#tgFormat").addEventListener("click", (e) => downloadXlsx(e.currentTarget, "/staff/targets/format", { month: targetPage.month, team: portfolioPage.team }, `target-format-${targetPage.month}`));
const tgKinds = (r) => (r.saved_brands != null && r.saved ? ` <span class="muted">(${[r.saved_brands ? `${r.saved_brands} by brand` : "", r.saved_outlets ? `${r.saved_outlets} by outlet` : ""].filter(Boolean).join(", ")})</span>` : "") + (r.same ? `<span class="muted"> · ${r.same} already the same</span>` : "") + (r.grouped ? `<span class="muted"> · shared group changed for ${plural(r.grouped, "brand")}</span>` : "");
const TG_STATUS = { reached: "Reached", on: "On track", near: "Slightly behind", behind: "Behind", near_miss: "Just missed", missed: "Missed" };
// one net sales target per brand and month, Zomato and Swiggy together, in the columns of the team's own sheet
async function renderBrandTargets(page) {
  page.innerHTML = `<div class="page-head"><div><h2>Client portfolio</h2><p class="muted">Monthly net sales targets, Zomato and Swiggy together. Click a client to see its brands and outlets.</p>
      <details class="muted"><summary>How to read this</summary><p>Press Download target format, fill in the months you want, by brand or by outlet, and upload it. Only targets are read, sales always come from the dashboard. An empty cell leaves the saved target as it is; 0 removes it. Your own sheet with a Brand and a Target column works too.
      Needed per day is the target divided by the days of the month. Average per day is net sales so far divided by the days that are over; today is not counted. When an app's last days are not in yet, it is averaged up to its last day. Ahead or behind compares the two: +10% means the brand sells 10% more a day than its target needs. Now needed is what is left of the target, divided over the days left, today included.
      A client with several brands is its brands added up. If only some of them have a target, only those are added, so sales and target are of the same brands. What is still needed is also added up brand by brand: a brand past its target does not cover for another.
      A brand without a target of its own uses its outlets' targets added up, once every outlet that sells has one.
      Brands that share one target are one row, with their sales added up. To set that up, write the same name under Shared group next to each of those brands in the target format, and the target next to one of them.
      On track: selling at least what a day needs. Slightly behind: up to 10% less. Behind: more than 10% less. The dark line on the bar is where the sales should be by now.
      The month before is shown at the end, only for reference: what was really sold, not a target. Planned growth is this month's target against those sales. It is a dash when that month is not over, or when many of its days have no figures.</p></details></div>${pfTabs("targets")}</div>
    <div class="act-pick act-bar">${tgBy()}${tgMonths()}${tgTeams()}
      <input type="search" id="tgFind" placeholder="Find a client, brand or outlet" value="${esc(targetPage.q)}">
      <button class="btn light" id="tgSheet" title="This table as Excel">Download Excel</button>
      ${tgFormatBtn}
      <button class="btn blue" id="tgUp">Upload targets</button><input type="file" id="tgFile" accept=".xlsx" hidden></div>
    <div id="tgResult"></div><div id="tgBody"></div>`;
  pfTabClicks(page);
  const again = () => renderPortfolio(page).catch((err) => toast(userMessage(err)));
  page.querySelectorAll("[data-tgby]").forEach((b) => b.addEventListener("click", () => { targetPage.by = b.dataset.tgby; again(); }));
  page.querySelector("#tgMonth").addEventListener("change", (e) => { if (e.target.value) { targetPage.month = e.target.value; targetPage.brandResult = null; again(); } });
  page.querySelector("#tgTeam").addEventListener("change", (e) => { portfolioPage.team = e.target.value; portfolioPage.pick.clear(); again(); });
  page.querySelector("#tgSheet").addEventListener("click", (e) => downloadXlsx(e.currentTarget, "/staff/targets/brands/xlsx", { month: targetPage.month, team: portfolioPage.team }, `brand-targets-${targetPage.month}`));
  tgFormatClick(page);
  const file = page.querySelector("#tgFile"), up = page.querySelector("#tgUp");
  up.addEventListener("click", () => file.click());
  file.addEventListener("change", async () => {
    if (!file.files[0]) return;
    const fd = new FormData();
    fd.append("file", file.files[0]);
    up.disabled = true; up.textContent = "Uploading…";
    try {
      const r = (targetPage.brandResult = await api("/staff/targets/brands", { month: targetPage.month }, { method: "POST", body: fd }));
      if (r.months.length && !r.months.includes(targetPage.month)) targetPage.month = r.months[0];  // show the month that was uploaded
      again();
    } catch (err) { toast(userMessage(err)); up.disabled = false; up.textContent = "Upload targets"; file.value = ""; }
  });
  drawTargetResult(page.querySelector("#tgResult"), again);
  const body = page.querySelector("#tgBody"), ask = ++targetPage.ask;
  body.innerHTML = '<div class="card"><p class="muted">Loading…</p></div>';
  let d;
  try { d = await api("/staff/targets/brands", { month: targetPage.month, team: portfolioPage.team }); }
  catch (err) { if (ask === targetPage.ask) body.innerHTML = `<div class="card empty-state"><h3>Couldn't load this</h3><p>${esc(userMessage(err))}</p></div>`; return; }
  if (ask !== targetPage.ask || !body.isConnected) return;
  drawBrandTargets(body, d);
  page.querySelector("#tgFind").addEventListener("input", (e) => { targetPage.q = e.target.value; targetPage.shown.clear(); drawBrandTargets(body, d); });
}

// what an upload did, and the names it could not match: pick the brand once, and it is remembered
function drawTargetResult(box, again) {
  const r = targetPage.brandResult;
  if (!r) { box.innerHTML = ""; return; }
  const unknown = r.unknown || [];
  const pick = (u) => `<select data-tgname><option value="">Leave out</option>${r.brands.map((b) => `<option value="${b.id}" ${b.id === u.guess ? "selected" : ""}>${esc(b.name)}${b.client && b.client !== b.name ? ` (${esc(b.client)})` : ""}</option>`).join("")}</select>`;
  box.innerHTML = `<div class="card tg-result"><b>${plural(r.saved, "target")} saved</b>${tgKinds(r)}${r.removed ? `, ${r.removed} removed` : ""}${r.blank ? ` <span class="muted">· ${plural(r.blank, "row")} had no target and ${r.blank === 1 ? "was" : "were"} left as ${r.blank === 1 ? "it is" : "they are"}</span>` : ""}
    ${r.problems?.length ? `<p class="pf-down">${plural(r.problems.length, "row")} could not be used:</p><ul>${r.problems.slice(0, 50).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}
    ${unknown.length ? `<p><b>${plural(unknown.length, "name")} in your sheet ${unknown.length === 1 ? "is" : "are"} not in the dashboard.</b> Pick the brand for each one. It is remembered for next time. A brand already picked is only a suggestion, please check it.</p>
      <table class="tg-match"><tbody>${unknown.map((u) => `<tr><td>${esc(u.name)}</td><td class="num">₹${inr.format(u.amount)}</td><td>${pick(u)}</td></tr>`).join("")}</tbody></table><button class="btn blue" id="tgMatch">Save these</button>` : ""}</div>`;
  box.querySelector("#tgMatch")?.addEventListener("click", async (e) => {
    const picks = [...box.querySelectorAll("[data-tgname]")].map((s, i) => ({ ...unknown[i], brand_id: Number(s.value) || null }));
    const rows = picks.filter((x) => x.brand_id).map(({ name, amount, month, brand_id }) => ({ name, amount, month, brand_id }));
    if (!rows.length) return toast("Pick a brand first.");
    e.target.disabled = true;
    try {
      const got = await apiJSON("/staff/targets/brands/match", "POST", { rows });
      targetPage.brandResult = { ...r, saved: r.saved + got.saved, removed: r.removed + got.removed, problems: [], blank: 0, unknown: picks.filter((x) => !x.brand_id) };
      again();
    } catch (err) { toast(userMessage(err)); e.target.disabled = false; }
  });
}

function drawBrandTargets(body, d) {
  const name = (ym) => new Date(`${ym}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long" }), month = name(d.month), last = name(d.last_month);
  const over = d.elapsed === d.days, started = d.elapsed > 0, left = d.days - d.elapsed, due = (100 * d.elapsed) / d.days;
  const till = started ? new Date(`${d.till}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "";
  const byId = new Map(d.rows.map((r) => [r.id, r])), has = (r) => r.target || r.now.total || r.last.total;
  const q = targetPage.q.trim().toLowerCase(), hit = (t) => String(t || "").toLowerCase().includes(q);
  const all = d.clients.map((c) => ({ ...c, rows: c.brands.map((id) => byId.get(id)).filter((r) => c.shared || has(r)) })).filter((c) => (c.shared ? has(c) : c.rows.length));
  const outletHit = (b) => b.outlets.some((o) => hit(o.name) || hit(o.city));
  const found = all.filter((c) => !q || hit(c.name) || c.rows.some((b) => hit(b.name) || hit(b.client) || outletHit(b)));
  const dash = '<span class="muted">–</span>', money = (v) => (v == null ? dash : `₹${inr.format(Math.round(v))}`), signed = (v) => `${v > 0 ? "+" : ""}${v.toFixed(1)}%`;
  if (!found.length) {
    body.innerHTML = `<div class="card empty-state"><h3>${all.length ? "Nothing matches" : "No brands to show"}</h3><p>Try another name, team or month.</p></div>`;
    return;
  }
  const keys = over ? ["missed", "near_miss", "reached"] : ["behind", "near", "on", "reached"], n = (k) => found.filter((c) => c.status === k).length;
  if (targetPage.only && !n(targetPage.only)) targetPage.only = "";
  const only = targetPage.only, withT = found.filter((c) => c.target && (!only || c.status === only)), without = only ? [] : found.filter((c) => !c.target);
  const get = { name: (r) => r.name.toLowerCase(), target: (r) => r.target, nt: (r) => r.now.total, reached: (r) => r.reached, avg: (r) => r.avg, pace: (r) => r.pace, need_now: (r) => r.need_now, lt: (r) => r.last.total, growth: (r) => r.growth };
  if (!started && ["nt", "reached", "avg", "pace", "need_now"].includes(targetPage.sort.key)) targetPage.sort = { key: "target", dir: -1 };
  const { key, dir } = targetPage.sort;
  const order = (list) => [...list].sort((a, b) => { const x = get[key](a), y = get[key](b); if (x == null && y == null) return (b.now.total ?? b.last.total ?? 0) - (a.now.total ?? a.last.total ?? 0); if (x == null) return 1; if (y == null) return -1; return (x < y ? -1 : x > y ? 1 : 0) * dir; });
  const th = (k, label, small = "", cls = "") => `<th data-tgsort="${k}" class="${cls}">${label}${key === k ? (dir > 0 ? " ▲" : " ▼") : ""}${small ? `<small>${small}</small>` : ""}</th>`;
  const apps = (x) => (x.zomato == null && x.swiggy == null ? "" : `<small class="tb-apps"><span title="Zomato"><i class="z"></i>${x.zomato == null ? "–" : money(x.zomato)}</span><span title="Swiggy"><i class="s"></i>${x.swiggy == null ? "–" : money(x.swiggy)}</span></small>`);
  const bar = (r) => (r.reached == null ? dash : `<div class="tb-prog"><div class="tb-bar ${r.status || ""}" title="${r.reached.toFixed(1)}% of the target${over ? "" : `, ${due.toFixed(0)}% of the month is over`}"><i style="width:${Math.min(100, Math.max(0, r.reached))}%"></i>${over ? "" : `<b style="left:${due}%"></b>`}</div><span>${r.reached.toFixed(1)}%</span></div>`);
  const chip = (r) => (r.status ? `<span class="tb-chip ${r.status}">${TG_STATUS[r.status]}</span>${r.pace == null ? "" : `<small>${signed(r.pace)}</small>`}` : dash);
  const gap = (r) => (r.missing ? `<small class="tg-gap" title="${plural(r.missing, "day")} of an outlet on an app without sales figures">Some sales not in yet</small>` : "");
  const lastGap = (r) => (r.last.days != null && r.last.days < d.last_days && d.last_over ? `<small class="tg-gap">${r.last.days ? `${r.last.days} of ${d.last_days} days` : "No sales read"}</small>` : "");
  // plain: an outlet, or a brand without a target: there is nothing to compare its sales with
  const cells = (r, outlet = false) => `<td>${r.target ? `<b>${money(r.target)}</b><small>${money(r.need)} a day</small>${r.from_outlets ? '<small title="This brand has no target of its own: its outlets\' targets added up">from its outlets</small>' : ""}` : outlet ? "" : `<span class="muted">${r.shared && r.outlets ? "Shared" : "No target"}</span>`}</td>
    ${started ? `<td><b>${money(r.now.total)}</b>${apps(r.now)}${gap(r)}</td><td class="tb-left">${r.target ? bar(r) : ""}</td><td>${money(r.avg)}</td><td class="tb-mid">${r.target ? chip(r) : ""}</td>${over ? "" : `<td>${!r.target ? "" : r.need_now === 0 ? '<span class="pf-up">Nothing more</span>' : `<b>${money(r.need_now)}</b>`}</td>`}` : ""}
    <td class="tg-line">${money(r.last.total)}${apps(r.last)}${lastGap(r)}</td><td>${r.growth == null ? (!r.target ? "" : dash) : signed(r.growth)}</td>`;
  // a search opens what it found inside a client or brand
  const cid = (c) => `c${c.id}`, bid = (b) => `b${b.id}`;
  const isOpen = (id, forced) => (targetPage.shown.has(id) ? !forced : forced);
  const many = (c) => c.rows.length > 1;
  const cOpen = (c) => isOpen(cid(c), !!q && !hit(c.name)), bOpen = (b) => isOpen(bid(b), !!q && !hit(b.name) && outletHit(b));
  const outlets = (b, deep) => (b.outlets.length ? b.outlets.map((o) => `<tr class="tb-outlet"><td class="pf-name ${deep ? "deep" : ""}">${esc(o.name)}${o.city ? `<small class="muted">${esc(o.city)}</small>` : ""}</td>${cells(o, true)}</tr>`).join("")
    : `<tr class="tb-outlet"><td class="pf-name ${deep ? "deep" : ""}"><span class="muted">No outlet has sales in these two months</span></td><td colspan="${!started ? 3 : over ? 7 : 8}"></td></tr>`);
  const tog = (id, open, what) => `<button class="tb-tog" data-tbopen="${id}" aria-expanded="${open}" aria-label="${open ? "Hide" : "Show"} ${esc(what)}">${open ? "▾" : "▸"}</button>`;
  const line = (c) => {
    const open = cOpen(c), b0 = c.rows[0], having = c.rows.filter((b) => b.target).length;
    const late = many(c) ? c.rows.filter((b) => ["behind", "missed"].includes(b.status)).length : 0;
    const small = c.shared ? `${c.rows.length} brands, one shared target` : many(c) ? `${c.rows.length} brands${having && having < c.rows.length ? `, ${having} with a target` : ""}${late && !["behind", "missed"].includes(c.status) ? ` · <span class="pf-down">${late} ${over ? "missed" : "behind"}</span>` : ""}`
      : `${b0.name !== c.name ? `${esc(b0.name)} · ` : ""}${plural(b0.outlets.length, "outlet")}`;
    const head = `<tr class="tb-client ${open ? "open" : ""}" data-tbrow="${cid(c)}"><td class="pf-name"><div>${tog(cid(c), open, c.name)}<span><b title="${esc(c.name)}">${esc(c.name)}</b><small class="muted">${small}</small></span></div></td>${cells(c)}</tr>`;
    if (!open) return head;
    if (!many(c)) return head + outlets(b0, false);
    return head + order(c.rows).map((b) => { const on = bOpen(b); return `<tr class="tb-brand" data-tbrow="${bid(b)}"><td class="pf-name"><div>${tog(bid(b), on, b.name)}<span><b title="${esc(b.name)}">${esc(b.name)}</b><small class="muted">${c.shared && b.client !== b.name && b.client !== c.name ? `${esc(b.client)} · ` : ""}${plural(b.outlets.length, "outlet")}</small></span></div></td>${cells(b)}</tr>${on ? outlets(b, true) : ""}`; }).join("");
  };
  const table = (list) => `<div class="pf-wrap"><table class="pf-table tb-table"><thead><tr>${th("name", "Client", "", "pf-name")}${th("target", `${esc(month)} target`, "and per day")}
      ${started ? `${th("nt", over ? "Sold" : "Sold so far", over ? "whole month" : `till ${till}`)}${th("reached", "Progress", "of the target", "tb-left")}${th("avg", "Average per day", over ? "" : "so far")}${th("pace", "Status", "average vs needed", "tb-mid")}${over ? "" : th("need_now", "Needed per day now", `${plural(left, "day")} left`)}` : ""}
      ${th("lt", `${esc(last)} sales`, "for reference", "tg-line")}${th("growth", "Planned growth", `target vs ${esc(last)}`)}</tr></thead><tbody>${order(list).map(line).join("")}</tbody></table></div>`;
  const t = d.total, card = (label, value, small = "", cls = "", tip = "") => `<div class="tb-card ${cls}" ${tip ? `title="${tip}"` : ""}><span>${label}</span><b>${value}</b>${small ? `<small>${small}</small>` : ""}</div>`;
  const cards = t && !q ? `<div class="tb-cards">${card(`${esc(month)} target`, money(t.target), `${plural(d.covered, "brand")} with a target`)}
    ${started ? `${card(over ? "Sold" : "Sold so far", money(t.now.total), `${over ? "whole month" : `till ${till}`}${t.missing ? ", some sales not in yet" : ""}`)}
    ${card("Reached", `${t.reached.toFixed(1)}%`, bar({ ...t, status: "" }), "wide")}
    ${t.pace == null ? "" : card("Average per day", money(t.avg), `<span class="${t.pace >= 0 ? "pf-up" : "pf-down"}">${signed(t.pace)}</span> against ${money(t.need)} needed`)}
    ${over ? "" : card("Needed per day now", money(t.need_now), `for the ${plural(left, "day")} left`, "", "Added up brand by brand: a brand past its target does not cover for another")}` : card("Needed per day", money(t.need), `over ${d.days} days`)}</div>` : "";
  const chips = started && found.some((c) => c.status) ? `<div class="tb-chips"><button class="${only ? "" : "sel"}" data-tbonly="">All ${found.filter((c) => c.target).length}</button>${keys.filter(n).map((k) => `<button class="tb-chip ${k} ${only === k ? "sel" : ""}" data-tbonly="${k}" aria-pressed="${only === k}">${TG_STATUS[k]} ${n(k)}</button>`).join("")}` : '<div class="tb-chips">';
  const ids = [...withT, ...without].flatMap((c) => [cid(c), ...(many(c) ? c.rows.map(bid) : [])]);
  const anyOpen = [...withT, ...without].some((c) => cOpen(c));
  const y = [...body.querySelectorAll(".pf-wrap")].map((w) => [w.scrollTop, w.scrollLeft]);
  body.innerHTML = `${cards}${chips}<button class="btn light tb-all" data-tball>${anyOpen ? "Close all" : "Open all"}</button></div>
    ${withT.length ? table(withT) : t || q ? "" : `<p class="muted tg-note">No targets for ${esc(month)} yet. Press <b>Download target format</b>, fill it in and upload it.</p>`}
    ${without.length ? (withT.length ? `<details class="tb-none" ${targetPage.none || q ? "open" : ""}><summary><b>No target yet</b> <span class="muted">${plural(without.length, "client")}, not in the totals above</span></summary>${table(without)}</details>` : table(without)) : ""}`;
  body.querySelectorAll(".pf-wrap").forEach((w, i) => { if (y[i]) [w.scrollTop, w.scrollLeft] = y[i]; });
  const redraw = () => drawBrandTargets(body, d);
  body.querySelector(".tb-none")?.addEventListener("toggle", (e) => { if (!q) targetPage.none = e.target.open; });
  body.querySelectorAll("[data-tbonly]").forEach((b) => b.addEventListener("click", () => { targetPage.only = b.dataset.tbonly === only ? "" : b.dataset.tbonly; redraw(); }));
  body.querySelector("[data-tball]").addEventListener("click", () => {
    targetPage.shown.clear();
    // what a search opens by itself counts as open already
    const forced = new Set([...withT, ...without].flatMap((c) => [...(q && !hit(c.name) ? [cid(c)] : []), ...(many(c) ? c.rows.filter((b) => q && !hit(b.name) && outletHit(b)).map(bid) : [])]));
    ids.forEach((id) => { if (forced.has(id) === anyOpen) targetPage.shown.add(id); });
    redraw();
  });
  body.querySelectorAll("[data-tbrow]").forEach((r) => r.addEventListener("click", () => {
    const id = r.dataset.tbrow, s = targetPage.shown, byKey = document.activeElement?.dataset?.tbopen === id;
    s.has(id) ? s.delete(id) : s.add(id);
    redraw();
    if (byKey) body.querySelector(`[data-tbopen="${id}"]`)?.focus({ preventScroll: true });
  }));
  body.querySelectorAll("[data-tgsort]").forEach((h) => h.addEventListener("click", () => {
    const k = h.dataset.tgsort;
    targetPage.sort = { key: k, dir: targetPage.sort.key === k ? -targetPage.sort.dir : k === "name" || k === "pace" ? 1 : -1 };
    redraw();
  }));
}

async function renderTargets(page) {
  const ym = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  if (!targetPage.month) targetPage.month = ym(new Date());
  if (targetPage.by === "brand") return renderBrandTargets(page);
  page.innerHTML = `<div class="page-head"><div><h2>Client portfolio</h2><p class="muted">Each outlet's monthly net sales target, Zomato and Swiggy together, divided over the days, and how much of it is reached.</p>
      <details class="muted"><summary>How to read this</summary><p>Press Download target format, fill in the months on the sheet By outlet and upload it. The month is divided by weekday: a Monday gets less than a Saturday, following how each outlet and all outlets together sold in the 8 weeks before the month. The days add up to the month's target.
      Net sales is the same figure as in Delivery. Today is not counted until it is over. A day that Zomato or Swiggy has not sent yet is left out of the percentage and taken as on target for what is still needed. "Needed per day" is the average for the days left; the day by day view shows it for each day.</p></details></div>${pfTabs("targets")}</div>
    <div class="act-pick act-bar">${tgBy()}${tgMonths()}
      <select id="tgTeam" class="pf-metric">${[["", "All teams"], ...TEAMS.map(([k, l]) => [k, `${l} team`]), ["none", "No team yet"]].map(([k, l]) => `<option value="${k}" ${k === portfolioPage.team ? "selected" : ""}>${l}</option>`).join("")}</select>
      ${tgFormatBtn}
      <button class="btn blue" id="tgUp">Upload targets</button><input type="file" id="tgFile" accept=".xlsx" hidden></div>
    <div id="tgResult"></div><div id="tgBody"></div>`;
  pfTabClicks(page);
  const again = () => renderPortfolio(page).catch((err) => toast(userMessage(err)));
  page.querySelector("#tgMonth").addEventListener("change", (e) => { if (e.target.value) { targetPage.month = e.target.value; targetPage.result = null; again(); } });
  page.querySelectorAll("[data-tgby]").forEach((b) => b.addEventListener("click", () => { targetPage.by = b.dataset.tgby; again(); }));
  page.querySelector("#tgTeam").addEventListener("change", (e) => {
    portfolioPage.team = e.target.value;
    portfolioPage.options.filter((c) => !pfInTeam(c)).forEach((c) => c.brands.forEach((b) => b.outlets.forEach((o) => portfolioPage.pick.delete(o.id))));
    again();
  });
  tgFormatClick(page);
  const file = page.querySelector("#tgFile"), up = page.querySelector("#tgUp");
  up.addEventListener("click", () => file.click());
  file.addEventListener("change", async () => {
    if (!file.files[0]) return;
    const fd = new FormData();
    fd.append("file", file.files[0]);
    up.disabled = true; up.textContent = "Uploading…";
    try {
      const r = await api("/staff/targets", { month: targetPage.month }, { method: "POST", body: fd });
      targetPage.result = r;
      if (r.months.length && !r.months.includes(targetPage.month)) targetPage.month = r.months[0];  // show the month that was uploaded
      again();
    } catch (err) { toast(userMessage(err)); up.disabled = false; up.textContent = "Upload targets"; file.value = ""; }
  });
  const res = targetPage.result;
  if (res) page.querySelector("#tgResult").innerHTML = `<div class="card tg-result"><b>${res.saved} target${res.saved === 1 ? "" : "s"} saved</b>${tgKinds(res)}${res.removed ? `, ${res.removed} removed` : ""}${res.blank ? ` <span class="muted">· ${res.blank} rows had no target and were left as they are</span>` : ""}
    ${res.problems.length ? `<p class="pf-down">${res.problems.length} row${res.problems.length === 1 ? " was" : "s were"} not saved:</p><ul>${res.problems.slice(0, 50).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>${res.problems.length > 50 ? `<p class="muted">and ${res.problems.length - 50} more</p>` : ""}` : ""}</div>`;
  const body = page.querySelector("#tgBody"), ask = ++targetPage.ask;
  body.innerHTML = '<div class="card"><p class="muted">Loading…</p></div>';
  let d;
  try { d = await api("/staff/targets", { month: targetPage.month, team: portfolioPage.team }); }
  catch (err) { if (ask === targetPage.ask) body.innerHTML = `<div class="card empty-state"><h3>Couldn't load this</h3><p>${esc(userMessage(err))}</p></div>`; return; }
  if (ask === targetPage.ask && body.isConnected) drawTargets(body, d);
}

function drawTargets(body, d) {
  const month = new Date(`${d.month}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  if (!d.clients.length) {
    body.innerHTML = `<div class="card empty-state"><h3>No targets for ${esc(month)} yet</h3><p>Press Download target format, fill in the sheet By outlet, and upload it.</p></div>`;
    return;
  }
  const money = (v) => (v == null ? '<span class="muted">–</span>' : `₹${inr.format(Math.round(v))}`);
  const tone = (p) => (p >= 100 ? "pf-up" : p >= 90 ? "tg-near" : "pf-down");
  const pct = (p, none = "–") => (p == null ? `<span class="muted">${none}</span>` : `<span class="pf-chg ${tone(p)}">${Math.round(p * 10) / 10}%</span>`);
  const dayName = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
  const last = d.elapsed ? dayName(d.days[d.elapsed - 1]) : "", over = d.elapsed === d.days.length;
  const cells = (r) => `<td class="pf-sum">${money(r.target)}</td><td>${money(d.elapsed ? r.due : null)}</td><td>${money(r.sold)}${r.missing ? `<small class="tg-gap" title="${r.missing} outlet-day${r.missing === 1 ? "" : "s"} without sales figures: left out of Reached">Some sales not in yet</small>` : ""}</td><td>${pct(r.pct, d.elapsed ? "No sales yet" : "–")}</td>
    ${d.elapsed ? `<td>${money(r.last_target)}</td><td>${money(r.last_sold)}</td><td>${pct(r.last_pct, "Not in yet")}</td>` : ""}
    ${over ? "" : `<td>${r.need_day == null ? money(r.plan_day) : r.need_day === 0 ? '<span class="pf-up">Reached</span>' : `<b>${money(r.need_day)}</b><small class="muted">planned ${money(r.plan_day)}</small>`}</td><td>${money(r.likely)}${r.likely != null ? `<small class="muted">${Math.round((100 * r.likely) / r.target)}% of target</small>` : ""}</td>`}`;
  const cols = 5 + (d.elapsed ? 3 : 0) + (over ? 0 : 2);
  const strip = (r) => `<tr class="tg-daysrow"><td colspan="${cols}"><div class="tg-days">${r.days.map(([t, a, need, of], i) => `<div class="tg-day ${a == null ? "" : a >= of ? "ok" : "low"}"><b>${esc(dayName(d.days[i]))}</b>
      <span>Target ${money(a == null ? t : of)}</span>${a != null && t - of > 1 ? '<span class="tg-gap">Some sales not in yet</span>' : ""}${i < d.elapsed ? `<span>${a == null ? "Not in yet" : `Sold ${money(a)}`}</span>` : need == null ? "" : `<span>Now needed ${money(need)}</span>`}</div>`).join("")}</div></td></tr>`;
  const daysBtn = (k) => `<button class="btn light tg-btn" data-tgdays="${k}">${targetPage.days.has(k) ? "Hide days" : "Day by day"}</button>`;
  const draw = () => {
    const rows = d.clients.map((c) => {
      const open = targetPage.open.has(c.id), k = `c${c.id}`;
      return `<tr><td class="pf-name pf-can" data-tgopen="${c.id}"><button class="pf-tog" aria-expanded="${open}" aria-label="Show outlets">${open ? "▾" : "▸"}</button><b>${esc(c.name)}</b>${daysBtn(k)}</td>${cells(c)}</tr>${targetPage.days.has(k) ? strip(c) : ""}
        ${open ? c.outlets.map((o) => `<tr class="pf-outlet"><td class="pf-name pf-oname"><span>${esc(o.name)}</span>${daysBtn(`o${o.id}`)}</td>${cells(o)}</tr>${targetPage.days.has(`o${o.id}`) ? strip(o) : ""}`).join("") : ""}`;
    }).join("");
    body.innerHTML = `${d.no_target ? `<p class="muted">${d.no_target} outlet${d.no_target === 1 ? " has" : "s have"} sales this month but no target, and ${d.no_target === 1 ? "is" : "are"} not counted here.</p>` : ""}
      <div class="pf-wrap"><table class="pf-table tg-table"><thead><tr><th class="pf-name">Client</th><th>${esc(month)} target</th><th>Target so far${last ? `<small>till ${esc(last)}</small>` : ""}</th><th>Net sales so far</th><th>Reached</th>
      ${d.elapsed ? `<th>Target<small>${esc(last)}</small></th><th>Net sales<small>${esc(last)}</small></th><th>Reached<small>${esc(last)}</small></th>` : ""}${over ? "" : "<th>Needed per day<small>for the days left</small></th><th>Likely month end</th>"}</tr></thead>
      <tbody>${rows}<tr class="pf-total"><td class="pf-name">All clients (${d.clients.length})${daysBtn("all")}</td>${cells(d.total)}</tr>${targetPage.days.has("all") ? strip(d.total) : ""}</tbody></table></div>`;
    const flip = (set, k) => { set.has(k) ? set.delete(k) : set.add(k); pfKeepPlace(body, draw); };
    body.querySelectorAll("[data-tgopen]").forEach((b) => b.addEventListener("click", () => flip(targetPage.open, Number(b.dataset.tgopen))));
    body.querySelectorAll("[data-tgdays]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); flip(targetPage.days, b.dataset.tgdays); }));
  };
  draw();
}

async function renderPortfolio(page) {
  if (portfolioPage.tab === "targets") return renderTargets(page);
  if (portfolioPage.tab === "wallet") return renderWallet(page);
  const dining = pfDining();
  page.innerHTML = `<div class="page-head"><div><h2>Client portfolio</h2><p class="muted">${dining ? "Dine-in sales on Zomato District, every client on one sheet." : "Every client on one sheet."} Click a day to compare it.</p>
      <details class="muted"><summary>How to read this</summary><p>Every client on one sheet, a column for each day. Click a day to compare it with the same day last week, the same date last month, and the week and month so far (weeks run Monday to Sunday). Week on week sets the week so far against the same days last week; month on month sets the month so far against the same dates last month. A * means a day or two is missing on one side (hover to see); with more missing, a dash is shown. Press Weeks to see every week of the month, each against the week before it.
      ${dining ? `These are the bills guests paid through Zomato District, on the day they paid. EazyDiner, Swiggy Dineout and bills paid directly at the restaurant are not included. Gross sales is the bill before Zomato’s instant discount; net sales is after it. A refund takes its amount off on the day it was made. Refunds and forfeited booking amounts are not counted as bills. A dash means the day has not been read yet; ₹0 means it was read and there were no bills. A * on a day means some of the client’s outlets were not read that day (hover to see how many).` : `Zomato and Swiggy are added together unless you pick one: net sales is Zomato Sales (already after its discounts) plus Swiggy Net Sales; gross sales adds each app's discounts back. Dining is not included. Zomato reports its discounts about two days after its sales, so the last two days can show too small a discount and a gross sales figure that is too low. A dash means no figures for that day yet.`}</p></details></div>${pfTabs(portfolioPage.tab)}</div>
    <div class="act-pick act-bar"><div class="pf-period"><button class="btn light" id="pfPeriod" title="Pick a month, a date range or a quick period"></button>
        <div class="pf-pop" id="pfPop" hidden>
          <div class="pf-presets">${[["tw", "This week"], ["7", "Last 7 days"], ["14", "Last 14 days"], ["30", "Last 30 days"], ["tm", "This month"], ["lm", "Last month"]].map(([k, l]) => `<button class="btn light" data-preset="${k}">${l}</button>`).join("")}</div>
          <label>A whole month <input type="month" id="pfMonth"></label>
          <div class="pf-fromto"><label>From <input type="date" id="pfFrom"></label><label>To <input type="date" id="pfTo"></label></div>
          <button class="btn blue" id="pfApply">Show these dates</button>
        </div></div>
      <select id="pfMetrics" class="pf-metric" title="The figure shown">${pfMetrics().map((x) => `<option value="${x.key}" ${x.key === portfolioPage.metric ? "selected" : ""}>${x.label}</option>`).join("")}</select>
      <div class="seg" id="pfBy" title="Days: a column for each day. Weeks: every week of the month against the week before it">${[["days", "Days"], ["weeks", "Weeks"]].map(([k, l]) => `<button class="btn light" data-by="${k}">${l}</button>`).join("")}${dining ? "" : '<button class="btn light" id="pfSplit" title="Zomato and Swiggy next to each other for sales, orders, ads and discounts. Press Days to go back to the daily sheet">Side by side</button>'}</div>
      <div class="seg" id="pfBasis" hidden><button class="btn light" data-step="-1" title="Earlier">‹</button>${[["day", "The day"], ["wtd", "Week so far"], ["mtd", "Month so far"], ["range", "Dates picked"]].map(([k, l]) => `<button class="btn light" data-basis="${k}">${l}</button>`).join("")}<button class="btn light" data-step="1" title="Later">›</button></div>
      <div class="seg" id="pfPlats" ${dining ? "hidden" : ""}>${[["", "Both"], ["zomato", "Zomato"], ["swiggy", "Swiggy"]].map(([k, l]) => `<button class="btn light" data-platform="${k}">${l}</button>`).join("")}</div>
      <select id="pfTeam" class="pf-metric" title="Only the clients of one team (set on the Clients page)">${[["", "All teams"], ...TEAMS.map(([k, l]) => [k, `${l} team`]), ["none", "No team yet"]].map(([k, l]) => `<option value="${k}" ${k === portfolioPage.team ? "selected" : ""}>${l}</option>`).join("")}</select>
      <div class="pf-period pf-pick"><button class="btn light" id="pfPickBtn" title="Pick brands or single outlets">All brands &amp; outlets ▾</button><button class="btn light" id="pfPickClear" title="Show every brand and outlet again" hidden>✕ Show all</button>
        <div class="pf-pop pf-pickpop" id="pfPickPop" hidden>
          <input type="search" id="pfPickFind" placeholder="Find a client, brand or outlet">
          <p class="muted pick-hint">Click a name to see only that one. Tick the boxes to see several together.</p>
          <div class="pf-pickbar"><span id="pfPickCount" class="muted"></span><span><button class="btn light" id="pfPickAll" type="button">Select all shown</button> <button class="btn light" id="pfPickNone" type="button">Clear</button></span></div>
          <div id="pfPickList" class="pf-picklist"></div>
          <button class="btn blue" id="pfPickApply">Show these</button>
        </div></div>
      <input type="search" id="pfSearch" placeholder="Find a client, brand or outlet" value="${esc(portfolioPage.q)}">
      <div class="pf-period pf-view"><button class="btn light" id="pfViewBtn" title="What the table shows">View ▾</button>
        <div class="pf-pop pf-viewpop" id="pfViewPop" hidden>
          <button class="btn light" id="pfOutlets">Show all outlets</button>
          <button class="btn light" id="pfDays" title="Hide every day column except the day being compared">Hide other days</button>
          <button class="btn light" id="pfAvgs" title="The average day this week and this month, and how the day compares with them">Show averages</button>
          <span class="muted">Under each outlet's name</span>
          <div class="pf-presets">${[["sub", "Subzone"], ["city", "City"], ["ids", "Res ID"], ["all", "All"]].map(([k, l]) => `<button class="btn light" data-show="${k}">${l}</button>`).join("")}</div>
        </div></div>
      ${dining ? "" : '<button class="btn light" id="pfNeedsBtn" title="Which outlets to pick up first, and what to do at each" disabled>Needs attention</button>'}<button class="btn light" id="pfXlsx" title="Every figure on its own sheet, a row per client with its outlets under it">Download Excel</button></div>
    <div id="pfUnread"></div>${dining ? "" : '<dialog id="pfNeeds" class="pf-needs" aria-label="Outlets that need attention"></dialog>'}<div id="pfBody"></div>`;
  if (!dining) {
    const box = page.querySelector("#pfNeeds");
    page.querySelector("#pfNeedsBtn").addEventListener("click", () => { Object.assign(portfolioPage, { needOpen: null, needQ: "" }); box.showModal(); drawNeeds(page); });
    box.addEventListener("click", (e) => { if (e.target === box) box.close(); });  // a click outside it
    loadNeeds(page);
  }
  pfTabClicks(page);
  page.querySelector("#pfMetrics").addEventListener("change", (e) => { portfolioPage.metric = e.target.value; drawPortfolioBody(page); });
  page.querySelectorAll("[data-platform]").forEach((b) => b.addEventListener("click", () => {
    if (portfolioPage.platform === b.dataset.platform && !portfolioPage.split) return;
    Object.assign(portfolioPage, { platform: b.dataset.platform, split: false });
    reload();
  }));
  page.querySelector("#pfOutlets").addEventListener("click", () => { portfolioPage.all = !portfolioPage.all; portfolioPage.open.clear(); drawPortfolioBody(page); });
  page.querySelectorAll("[data-show]").forEach((b) => b.addEventListener("click", () => {
    const s = portfolioPage.show, k = b.dataset.show;
    if (k === "all") { const on = !(s.ids && s.sub && s.city); s.ids = s.sub = s.city = on; } else s[k] = !s[k];
    drawPortfolioBody(page);
  }));
  page.querySelector("#pfXlsx").addEventListener("click", (e) => {
    const { from, to } = portfolioPage;
    downloadXlsx(e.currentTarget, "/staff/portfolio/xlsx", { ...(from && to ? { from, to, platform: portfolioPage.platform }
      : { month: portfolioPage.month, date: portfolioPage.ref, platform: portfolioPage.platform }), ...pfPickParams(), team: portfolioPage.team, side: dining ? "dining" : "" }, dining ? "dining-sales" : "client-portfolio");
  });
  page.querySelector("#pfSearch").addEventListener("input", (e) => { portfolioPage.q = e.target.value; portfolioPage.shut.clear(); drawPortfolioBody(page, true); });
  const reload = () => loadPortfolio(page).catch((err) => { page.querySelector("#pfBody").innerHTML = `<div class="card empty-state"><h3>Couldn't load this</h3><p>${esc(userMessage(err))}</p></div>`; });
  page.querySelector("#pfTeam").addEventListener("change", (e) => {
    portfolioPage.team = e.target.value;
    // ticked outlets of the other team are let go, so the button never counts outlets that are not shown
    portfolioPage.options.filter((c) => !pfInTeam(c)).forEach((c) => c.brands.forEach((b) => b.outlets.forEach((o) => portfolioPage.pick.delete(o.id))));
    pfPickLabel(page);
    reload();
  });
  const pop = page.querySelector("#pfPop");
  const goMonth = (m, week = false) => { Object.assign(portfolioPage, { month: m, ref: "", from: "", to: "", week: week && !portfolioPage.weeks, weekWas: week, basis: week ? "wtd" : "mtd" }); pop.hidden = true; reload(); };
  const goRange = (from, to) => { Object.assign(portfolioPage, { from, to, week: false, weekWas: false, basis: "range" }); pop.hidden = true; reload(); };
  page.querySelector("#pfPeriod").addEventListener("click", () => { pop.hidden = !pop.hidden; });
  const viewPop = page.querySelector("#pfViewPop");
  page.querySelector("#pfViewBtn").addEventListener("click", () => { viewPop.hidden = !viewPop.hidden; });
  page.addEventListener("click", (e) => { if (!e.target.closest("#pfPop, #pfPeriod")) pop.hidden = true; if (!e.target.closest(".pf-view")) viewPop.hidden = true; });
  page.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.preset, today = new Date(), ym = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    if (k === "tw") return goMonth("", true);  // no month asked: the server picks the latest day with figures
    if (k === "tm") return goMonth(ym(today));
    if (k === "lm") return goMonth(ym(new Date(today.getFullYear(), today.getMonth() - 1, 1)));
    const to = pfShift(pfShift(ym(today) + "-01", today.getDate() - 1), -1);  // yesterday: today's figures are not in yet
    goRange(pfShift(to, -(Number(k) - 1)), to);
  }));
  page.querySelector("#pfMonth").addEventListener("change", (e) => { if (e.target.value) goMonth(e.target.value); });
  page.querySelector("#pfApply").addEventListener("click", () => {
    const from = page.querySelector("#pfFrom").value, to = page.querySelector("#pfTo").value;
    if (!from || !to) return toast("Pick both dates.");
    if (from > to) return toast("The first date is after the last date.");
    goRange(from, to);
  });
  page.querySelector("#pfSplit")?.addEventListener("click", () => {
    if (portfolioPage.split) return;
    Object.assign(portfolioPage, { split: true, platform: "" });
    reload();  // the platforms apart are only fetched when asked for
  });
  page.querySelectorAll("[data-basis]").forEach((b) => b.addEventListener("click", () => { portfolioPage.basis = b.dataset.basis; drawPortfolioBody(page); }));
  page.querySelectorAll("[data-step]").forEach((b) => b.addEventListener("click", () => {
    const to = pfStep(Number(b.dataset.step));
    if (!to) return;
    if (to.from) return goRange(to.from, to.to);
    setPortfolioRef(page, to.ref).catch((err) => toast(userMessage(err)));
  }));
  page.querySelectorAll("[data-by]").forEach((b) => b.addEventListener("click", () => {
    const on = b.dataset.by === "weeks", back = portfolioPage.split;
    portfolioPage.split = false;  // Days or Weeks: out of Side by side
    if (on === portfolioPage.weeks) { if (back) drawPortfolioBody(page); return; }
    if (on) Object.assign(portfolioPage, { weekWas: portfolioPage.week, week: false });  // the weeks are the whole month's, and the period button says so
    else portfolioPage.week = !!portfolioPage.weekWas;
    portfolioPage.weeks = on;
    if (on && !["name", "mtd", "lmtd", "dmom"].includes(portfolioPage.sort.key)) portfolioPage.sort = { key: "name", dir: 1 };  // never sorted by a hidden column
    drawPortfolioBody(page);
  }));
  page.querySelector("#pfAvgs").addEventListener("click", () => {
    portfolioPage.avgs = !portfolioPage.avgs;
    if (!portfolioPage.avgs && ["dw", "dm"].includes(portfolioPage.sort.key)) portfolioPage.sort = { key: "name", dir: 1 };  // never sorted by a hidden column
    drawPortfolioBody(page);
  });
  page.querySelector("#pfDays").addEventListener("click", () => { portfolioPage.collapsed = !portfolioPage.collapsed; drawPortfolioBody(page); });
  // brand and outlet picker: tick brands or single outlets, then Show; nothing ticked means everything
  const pickPop = page.querySelector("#pfPickPop");
  let draft = new Set();
  page.querySelector("#pfPickBtn").addEventListener("click", () => {
    pickPop.hidden = !pickPop.hidden;
    if (!pickPop.hidden) { draft = new Set(portfolioPage.pick); page.querySelector("#pfPickFind").value = ""; pfPickDraw(page, draft);
      pickPop.style.left = "0px";  // near the right edge it opens further left, so none of it is cut off
      pickPop.style.left = `${Math.min(0, document.documentElement.clientWidth - 12 - pickPop.getBoundingClientRect().right)}px`;
      page.querySelector("#pfPickFind").focus(); }
  });
  page.addEventListener("click", (e) => { if (!e.target.closest(".pf-pick")) pickPop.hidden = true; });
  page.querySelector("#pfPickFind").addEventListener("input", () => pfPickDraw(page, draft));
  page.querySelector("#pfPickList").addEventListener("change", (e) => {
    const t = e.target, all = portfolioPage.options.flatMap((c) => c.brands);
    if (t.dataset.pbrand) all.find((b) => String(b.id) === t.dataset.pbrand).outlets.forEach((o) => (t.checked ? draft.add(o.id) : draft.delete(o.id)));
    else if (t.dataset.pout) { const id = Number(t.dataset.pout); t.checked ? draft.add(id) : draft.delete(id); }
    pfPickDraw(page, draft);
  });
  page.querySelector("#pfPickAll").addEventListener("click", () => {
    page.querySelectorAll("#pfPickList [data-pout]").forEach((x) => draft.add(Number(x.dataset.pout)));
    pfPickDraw(page, draft);
  });
  page.querySelector("#pfPickNone").addEventListener("click", () => { draft.clear(); pfPickDraw(page, draft); });
  const choose = (ids) => { portfolioPage.pick = new Set(ids); portfolioPage.justPicked = ids.size > 0; pickPop.hidden = true; pfPickLabel(page); reload(); };
  page.querySelector("#pfPickApply").addEventListener("click", () => choose(draft));
  page.querySelector("#pfPickClear").addEventListener("click", () => choose(new Set()));
  page.querySelector("#pfPickList").addEventListener("click", (e) => {
    const b = e.target.closest("[data-only]"); if (!b) return;
    e.preventDefault();  // inside a fold's title: the click is for the name, not for the fold
    choose(new Set(b.dataset.only.split(",").map(Number)));
  });
  await loadPortfolio(page);
}

async function renderReportOpens(page) {
  const d = await api("/staff/report-opens");
  const visit = (v) => `<div class="muted">${esc(timeAgo(v.at))} · ${esc(v.ip || "IP removed")} · ${esc(v.device || "unknown device")}${v.automatic ? " · automatic" : v.staff ? " · our staff" : ""}</div>`;
  page.innerHTML = `<div class="page-head"><h2>Report opens</h2><p class="muted">Report links sent or shared in the last ${d.days} days. Link previews, mail scanners and our own staff are not counted. IP addresses are removed after 90 days.</p></div>
    <div class="card"><div class="card-head"><h3>By brand</h3></div>
      ${d.brands.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Brand</th><th>Client</th><th class="num">Sent</th><th class="num">Opened</th><th>Last opened</th></tr></thead><tbody>
      ${d.brands.map((b) => `<tr><td><b>${esc(b.brand)}</b></td><td>${esc(b.client)}</td><td class="num">${b.sent}</td><td class="num">${b.opened}</td><td>${b.last_opened ? timeAgo(b.last_opened) : '<span class="muted">never</span>'}</td></tr>`).join("")}
      </tbody></table></div>` : '<p class="muted" style="margin:12px 0">No report links yet.</p>'}</div>
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Links</h3></div>
      ${d.links.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th>Sent</th><th>Brand</th><th>Report</th><th>Sent to</th><th class="num">Opens</th><th>Visits</th></tr></thead><tbody>
      ${d.links.map((l) => `<tr><td class="nowrap">${timeAgo(l.sent_at)}</td><td>${esc(l.brand)}</td><td>${esc(l.kind)}</td><td>${esc(l.sent_to) || '<span class="muted">shared by hand</span>'}</td>
        <td class="num">${l.opens || '<span style="color:var(--red)">not opened</span>'}</td><td>${l.visits.length ? `<details><summary>${l.visits.length} visit(s)</summary>${l.visits.map(visit).join("")}</details>` : '<span class="muted">none</span>'}</td></tr>`).join("")}
      </tbody></table></div>` : '<p class="muted" style="margin:12px 0">Nothing yet.</p>'}</div>`;
}

let sessionsPoll = null;
async function renderSessions(page) {
  clearTimeout(sessionsPoll);
  const d = await api("/staff/sessions");
  const when = (x) => (x ? `${timeAgo(x.updated_at)}<br><span class="muted">${esc(x.updated_by || "")}</span>` : '<span class="muted">not in database</span>');
  const btn = (platform, kind, id, label) => `<button class="btn light" data-sess="${platform}|${kind}|${id ?? ""}|${esc(label)}">Paste session</button>`;
  page.innerHTML = `<div class="page-head"><h2>Platform sessions</h2><p class="muted">Zomato and Swiggy logins, stored encrypted in the database. The Windows collector and this site read them from here, so a refresh here reaches every machine on its next run.</p></div>
    <div class="card"><div class="card-head"><h3>Collector accounts</h3></div>
      <div class="table-wrap"><table class="ov-table"><thead><tr><th>Account</th><th>Client</th><th>Status</th><th>Merchant dashboard</th><th>Automatic login</th><th>Outlets</th><th></th><th>Merchant app (ratings)</th><th></th></tr></thead><tbody>
      ${d.accounts.map((a) => `<tr class="${a.is_active ? "" : "muted"}"><td><b>${a.platform === "swiggy" ? "Swiggy" : "Zomato"} · ${esc(a.label)}</b>${a.is_active ? "" : " (inactive)"}</td>
        <td>${esc(a.client)}</td><td>${sessionHealth(a)}<div class="sess-note">reads from ${esc(a.reads_from)}</div></td>
        <td>${when(a.merchant)}</td><td class="sess-login">${loginButton(a)}</td><td class="sess-login">${syncCell(a)}</td><td>${btn(a.platform, "merchant", a.id, `${a.platform} · ${a.label}`)}</td>
        <td>${a.platform === "zomato" ? when(a.merchant_app) : '<span class="muted">—</span>'}</td><td>${a.platform === "zomato" ? btn(a.platform, "merchant_app", a.id, `${a.platform} · ${a.label} (merchant app)`) : ""}</td></tr>`).join("")}
      </tbody></table></div>
      <p class="muted" style="margin:10px 0 0">Saving a merchant session switches that account to read from the database. Collector logins (<code>run.py zomato session</code>) on any machine save here too once an account reads from the database.</p></div>
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Competitor search (customer app)</h3></div>
      <table class="ov-table"><tbody>${d.customer_app.map((c) => `<tr><td><b>${c.platform === "swiggy" ? "Swiggy" : "Zomato"}</b></td>
        <td>${c.session ? when(c.session) : c.file ? '<span class="muted">server file only</span>' : '<span class="muted">not set</span>'}</td>
        <td>${btn(c.platform, "customer_app", "", `${c.platform} customer app`)}</td></tr>`).join("")}</tbody></table></div>
    <div class="card" style="margin-top:14px"><div class="card-head"><h3>Dining offers and slots (District app)</h3></div>
      <table class="ov-table"><tbody><tr><td><b>Zomato · District</b><div class="sess-note">customer login used by the dining collector</div></td>
        <td>${d.district_app.session ? when(d.district_app.session) : d.district_app.file ? '<span class="muted">server file only</span>' : '<span class="muted">not set</span>'}</td>
        <td>${btn("zomato", "district_app", "", "Zomato District app")}</td></tr></tbody></table></div>`;
  page.querySelectorAll("[data-login]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    b.textContent = "⏳ Queuing…";
    try {
      await apiJSON(`/staff/sessions/${b.dataset.login}/refresh`, "POST", {});
      toast(`Logging in to ${b.dataset.label} again. This takes a minute or two.`);
    } catch (err) {
      toast(err.status === 409 ? "Someone already started a refresh for this login" : `Couldn't start: ${userMessage(err)}`);
    }
    renderSessions(page);
    checkSessionAlerts();
  }));
  page.querySelectorAll("[data-sync]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    b.textContent = "⏳ Queuing…";
    try {
      await apiJSON(`/staff/sessions/${b.dataset.sync}/sync-outlets`, "POST", {});
      toast(`Reading the outlets of ${b.dataset.label}. This takes a minute or two.`);
    } catch (err) {
      toast(err.status === 409 ? "A request for this login is already in progress" : `Couldn't start: ${userMessage(err)}`);
    }
    renderSessions(page);
  }));
  // while a login or an outlet sync is queued or running, keep the page current so everyone sees the same state
  if (d.accounts.some((a) => [a.refresh, a.outlet_sync].some((x) => x && ["queued", "running"].includes(x.status)))) {
    sessionsPoll = setTimeout(() => { if (currentRoute() === "sessions" && page.isConnected) renderSessions(page).catch(() => {}); }, 5000);
  } else checkSessionAlerts();
  page.querySelectorAll("[data-sess]").forEach((b) => b.addEventListener("click", () => {
    const [platform, kind, id, label] = b.dataset.sess.split("|");
    document.querySelector(".link-modal")?.remove();
    const m = document.createElement("div");
    m.className = "link-modal";
    m.innerHTML = `<div class="card link-box"><div class="card-head"><h3>Refresh ${esc(label)}</h3><button class="btn light" data-close>Cancel</button></div>
      <p class="muted" style="margin-top:0">${SESSION_KINDS[kind][platform] || ""} It's stored encrypted; nobody sees it again after saving.</p>
      <textarea id="sessText" rows="10" style="width:100%;font-family:monospace;font-size:12px" placeholder="curl -H '...' ..."></textarea>
      <p class="login-error" id="sessErr"></p><div class="btn-row"><button class="btn blue" id="sessSave">Save session</button></div></div>`;
    document.body.appendChild(m);
    m.addEventListener("click", (e) => { if (e.target === m || e.target.closest("[data-close]")) m.remove(); });
    m.querySelector("#sessSave").addEventListener("click", async (e) => {
      e.target.disabled = true;
      try {
        await apiJSON("/staff/sessions", "POST", { platform, kind, account_id: id ? Number(id) : null, text: m.querySelector("#sessText").value });
        m.remove(); toast("Session saved"); renderSessions(page);
      } catch (err) { m.querySelector("#sessErr").textContent = userMessage(err); e.target.disabled = false; }
    });
  }));
}

// ---------- statement view: per outlet, its payout cycles as columns and the statement lines as rows ----------
const stmtKey = (g) => `${g.outlet_id}:${g.platform}`;
const paise = (v) => Math.round((v || 0) * 100);  // add money in whole paise so totals never drift

const stmtBasis = () => (payoutFilters.basis === "gross" ? "gross_base" : "net_base");
const stmtTotalHtml = (g, t) => `<span>Selected combined total · ${t.n} of ${g.cycles.length}</span><b>${rupees(t.net)}</b>${t.share != null ? `<em>${t.share.toFixed(2)}% of ${payoutFilters.basis === "gross" ? "gross" : "net"} sales</em>` : ""}`;

function stmtTotals(g) {
  const off = stmtSel.get(stmtKey(g)) || new Set();
  const on = g.cycles.filter((c) => !off.has(c.id));
  const net = on.reduce((n, c) => n + paise(c.net_payout), 0), sales = on.every((c) => c[stmtBasis()]) ? on.reduce((n, c) => n + paise(c[stmtBasis()]), 0) : 0;
  return { n: on.length, net: net / 100, share: sales ? (100 * net) / sales : null };
}


// Zomato-style payout analytics: an outlet per column, every statement line as an amount and its share of net (or gross) sales
function renderAnalytics(a) {
  if (!a.columns.length) return '<div class="empty-state"><h3>No payouts for these dates</h3><p>Pick other dates above.</p></div>';
  const key = payoutFilters.basis === "gross" ? "gross_base" : "net_base";
  const cols = [...a.columns, a.total];
  const cell = (c, v) => `${rupees(v)}${c[key] ? ` <span class="pct">${(100 * Math.abs(v) / c[key]).toFixed(c === a.total ? 1 : 0)}%</span>` : ""}`;
  const val = (c, sid) => (c.values[sid] || { value: 0, items: {} });
  const head = (c) => `<th class="an-col ${c === a.total ? "an-total" : ""}"><span>${esc(c.name)}</span><small>${esc(c.city || "")}</small>${c.res_id ? `<b class="an-id">${esc(c.res_id)}</b>` : ""}${c.start ? `<em>${dayLabel(c.start)} – ${dayLabel(c.end)}</em>` : ""}</th>`;
  const rows = a.sections.map((sec) => {
    const open = payoutFilters.detail || analyticsOpen.has(sec.id);
    const nonzero = sec.items.filter((lab) => cols.some((c) => val(c, sec.id).items[lab]));
    const main = `<tr class="an-sec"><td class="an-label">${nonzero.length ? `<button class="an-chev ${open ? "open" : ""}" data-asec="${esc(sec.id)}" aria-label="Show lines">›</button>` : '<span class="an-chev"></span>'}${esc(sec.label)}</td>
      ${cols.map((c) => `<td class="num ${c === a.total ? "an-total" : ""}">${cell(c, val(c, sec.id).value)}</td>`).join("")}</tr>`;
    const items = open ? nonzero.map((lab) => `<tr class="an-item"><td class="an-label muted">${esc(lab)}</td>${cols.map((c) => `<td class="num muted ${c === a.total ? "an-total" : ""}">${cell(c, val(c, sec.id).items[lab] || 0)}</td>`).join("")}</tr>`).join("") : "";
    return main + items;
  }).join("");
  return `<div class="an-bar">
      ${a.platforms.length > 1 ? `<div class="segmented">${a.platforms.map((p) => `<button data-aplat="${p}" class="${a.platform === p ? "active" : ""}">${p === "swiggy" ? "Swiggy" : "Zomato"}</button>`).join("")}</div>` : ""}
      ${(a.layouts || []).length > 1 ? `<div class="segmented" title="The platform changed its statement layout, and the lines of the two layouts are not the same lines. Each is shown on its own so every percentage is accurate.">${a.layouts.map((L) => `<button data-alayout="${esc(L.key)}" class="${a.layout === L.key ? "active" : ""}">${esc(L.name)} format · ${dayLabel(L.from)} – ${dayLabel(L.to)}</button>`).join("")}</div>` : ""}
      <div class="segmented">${[["net", "% of net sales"], ["gross", "% of gross sales"]].map(([v, l]) => `<button data-abasis="${v}" class="${payoutFilters.basis === v ? "active" : ""}">${l}</button>`).join("")}</div>
      <button class="btn light" id="aDetail">${payoutFilters.detail ? "Hide lines" : "Show all lines"}</button>
      <span class="muted">${plural(a.total.cycles, "payout")} · ${plural(a.columns.length, "outlet")} · ${inr.format(a.total.orders)} orders · all payouts matching the filters above</span></div>
    <div class="table-wrap an-wrap"><table class="an-table"><thead><tr><th class="an-label">Metrics</th>${cols.map(head).join("")}</tr></thead>
      <tbody><tr class="an-sec"><td class="an-label"><span class="an-chev"></span>Total orders</td>${cols.map((c) => `<td class="num ${c === a.total ? "an-total" : ""}">${inr.format(c.orders)}</td>`).join("")}</tr>
      ${rows}
      <tr class="an-sec an-net"><td class="an-label"><span class="an-chev"></span>Net payout</td>${cols.map((c) => `<td class="num ${c === a.total ? "an-total" : ""}">${cell(c, c.net_payout)}</td>`).join("")}</tr></tbody></table></div>
    <p class="muted" style="margin:8px 0 0">Percentages are each line's share of ${payoutFilters.basis === "gross" ? "gross sales (net order value plus the discounts)" : "net sales (the statement's net order value)"}. Zomato and Swiggy statements are laid out differently, so each is shown on its own${(a.layouts || []).length > 1 ? ", and so is each statement layout the platform has used in these dates (switch above)" : ""}.</p>`;
}

const stmtBasisBar = () => `<div class="an-bar"><div class="segmented">${[["net", "% of net sales"], ["gross", "% of gross sales"]].map(([v, l]) => `<button data-abasis="${v}" class="${payoutFilters.basis === v ? "active" : ""}">${l}</button>`).join("")}</div>
      <span class="muted">Net sales is Zomato's net order value and Swiggy's total customer paid. Gross sales adds the restaurant's discounts back. The exports follow this.</span></div>`;

function renderStatementBlocks(groups, bar = true) {
  if (!groups.length) return '<div class="empty-state"><h3>No payouts for these filters</h3><p>Pick other dates, outlets or status above.</p></div>';
  const cell = (g, c) => (stmtSel.get(stmtKey(g))?.has(c.id) ? "off" : "");
  const base = stmtBasis();
  const money = (c, v) => `${rupees(v)}${c[base] ? `<span class="pct">${((100 * Math.abs(v)) / c[base]).toFixed(1)}%</span>` : ""}`;
  return (bar ? stmtBasisBar() : "") + groups.map((g, gi) => {
    const t = stmtTotals(g);
    return `<div class="stmt-block" data-g="${gi}">
      <div class="stmt-head"><div><b>${esc(g.outlet)}</b> <span class="stmt-chip">${esc(g.res_id || "")}</span>
        <span class="stmt-chip ${g.platform}">${g.platform === "swiggy" ? "Swiggy" : "Zomato"}</span><br><span class="muted">${esc([g.brand_outlet, g.city].filter(Boolean).join(" · "))}</span>${g.net_label !== "Net payout" ? `<br><span class="muted">Hyperpure of ${rupees(-g.hyperpure)} is left out, so this is more than what reached the bank</span>` : ""}</div>
        <div class="stmt-total">${stmtTotalHtml(g, t)}</div></div>
      <div class="table-wrap stmt-wrap"><table class="stmt"><thead><tr><th class="stmt-first">Particulars</th>
        ${g.cycles.map((c) => `<th class="${cell(g, c)}"><label class="stmt-pick"><input type="checkbox" data-cycle="${c.id}" ${cell(g, c) ? "" : "checked"}>
          ${shortDate(c.start_date)}${c.end_date !== c.start_date ? ` – ${shortDate(c.end_date)}` : ""}</label>
          <div>${payoutStatusPill(c)}</div>
          <small class="muted">${c.utr ? `UTR ${esc(c.utr)}` : "no UTR yet"}</small>${c.issues.length ? `<small class="stmt-issue">${esc(c.issues.join(", "))}</small>` : ""}</th>`).join("")}</tr></thead>
        <tbody><tr class="stmt-orders"><td class="stmt-first">Total orders</td>${g.cycles.map((c) => `<td class="num ${cell(g, c)}">${inr.format(c.orders)}</td>`).join("")}</tr>
        ${g.rows.map((r, ri) => `<tr class="stmt-sec" data-row="${gi}-${ri}"><td class="stmt-first">${r.items.length ? '<span class="stmt-caret">›</span>' : ""}${esc(r.label)}</td>
            ${g.cycles.map((c) => `<td class="num ${cell(g, c)}">${r.values[c.id] != null ? money(c, r.values[c.id]) : "—"}</td>`).join("")}</tr>
          ${r.items.map((it) => `<tr class="stmt-item" data-parent="${gi}-${ri}" hidden><td class="stmt-first muted">${esc(it.label)}</td>
            ${g.cycles.map((c) => `<td class="num muted ${cell(g, c)}">${it.values[c.id] != null ? money(c, it.values[c.id]) : "—"}</td>`).join("")}</tr>`).join("")}`).join("")}
        <tr class="stmt-net"><td class="stmt-first">${esc(g.net_label)}</td>${g.cycles.map((c) => `<td class="num ${cell(g, c)}">${money(c, c.net_payout)}</td>`).join("")}</tr>
        </tbody></table></div></div>`;
  }).join("");
}

function wireStatementBlocks(page, groups) {
  page.querySelectorAll(".stmt-sec").forEach((tr) => tr.addEventListener("click", () => {
    const open = tr.classList.toggle("open");
    page.querySelectorAll(`[data-parent="${tr.dataset.row}"]`).forEach((r) => { r.hidden = !open; });
  }));
  page.querySelectorAll(".stmt-block").forEach((block) => {
    const g = groups[Number(block.dataset.g)];
    block.querySelectorAll("[data-cycle]").forEach((box) => box.addEventListener("change", () => {
      const key = stmtKey(g), off = stmtSel.get(key) || new Set(), id = Number(box.dataset.cycle);
      box.checked ? off.delete(id) : off.add(id);
      stmtSel.set(key, off);
      const col = [...box.closest("tr").children].indexOf(box.closest("th"));
      block.querySelectorAll("tr").forEach((tr) => tr.children[col]?.classList.toggle("off", !box.checked));
      const t = stmtTotals(g);
      block.querySelector(".stmt-total").innerHTML = stmtTotalHtml(g, t);
    }));
  });
}

async function togglePayoutDetail(tr, id) {
  const open = tr.nextElementSibling?.classList.contains("payout-detail");
  document.querySelector(".payout-detail")?.remove();
  document.querySelector("tr.open")?.classList.remove("open");
  if (open) return;
  tr.classList.add("open");
  const row = document.createElement("tr");
  row.className = "payout-detail";
  row.innerHTML = '<td colspan="8"><div class="loading">Loading…</div></td>';
  tr.after(row);
  let d;
  try {
    d = await api(`/brands/${state.brandId}/payouts/cycles/${id}`);
  } catch (e) {
    row.innerHTML = `<td colspan="8" class="muted">${esc(userMessage(e))}</td>`;
    return;
  }
  const label = (code) => d.issue_labels[code] || code;
  // why each order may explain a payout that doesn't match: its own failed checks, plus orders that could account for the gap
  const gap = d.issues.includes("payout_mismatch") ? Number(d.discrepancy || 0) : 0;
  const reasons = (o) => {
    const r = o.issues.map((c) => ({ text: label(c), money: true }));
    if (gap && Math.abs(Math.abs(o.payout || 0) - Math.abs(gap)) <= 1) r.unshift({ text: `payout equals the ₹${inr.format(Math.abs(gap))} gap`, money: true, gap: true });
    if (o.unsettled_amount) r.push({ text: `₹${inr.format(o.unsettled_amount)} not settled`, money: true });
    return r;
  };
  const flagged = (o) => reasons(o).length > 0;
  const orders = [...d.orders].sort((a, b) => (reasons(b).some((x) => x.gap) - reasons(a).some((x) => x.gap)) || (flagged(b) - flagged(a)));
  const carried = d.issues.includes("deductions_carried");
  const ORDER_SECTIONS = ["total_order_value", "total_customer_paid", "total_fees", "total_taxes", "order_level_deductions", "tax_deductions", "additions", "complaint_cancellation_charges",
    "gross_order_value", "discounts_and_promotions", "net_order_value_subtotal", "service_fee", "tax_deductions_v2", "refunds_and_additions", "penalties_and_other_deductions"];  // Zomato's newer statement layout too
  const bigLines = d.breakdown.filter((sec) => !ORDER_SECTIONS.includes(sec.id)).flatMap((sec) => sec.items.filter((i) => i.value < 0).map((i) => ({ ...i, section: sec.label })))
    .sort((a, b) => a.value - b.value).slice(0, 3);
  const nGap = d.orders.filter((o) => reasons(o).some((x) => x.gap)).length;
  const nFlag = d.orders.filter(flagged).length;
  const explain = carried ? `The orders match the statement. ${d.platform === "swiggy" ? "Swiggy" : "Zomato"} paid ₹0 because deductions not tied to orders (${bigLines.map((l) => `${l.label} ${rupees(l.value)}`).join(", ") || "see the statement"}) were bigger than what the orders earned; ${rupees(-(d.expected_payout || 0))} carries into the next payout`
    : gap && !nGap && bigLines.length ? `No single order explains it. Biggest deductions not tied to orders: ${bigLines.map((l) => `${l.label} ${rupees(l.value)}`).join(", ")}`
    : gap ? (nGap ? `${plural(nGap, "order")} ${nGap === 1 ? "has" : "have"} a payout equal to the gap, so ${nGap === 1 ? "it was" : "they were"} likely left out of the payout`
      : nFlag ? `${plural(nFlag, "order")} flagged below may explain it` : "No single order explains it: likely a deduction or adjustment the order report doesn't show")
    : nFlag ? `${plural(nFlag, "order")} flagged` : "";
  // where the money went: what the orders earned, what ads and Hyperpure took off it, and what was paid. A payout of ₹0 is explained here, not flagged as an error.
  const sectionSum = (re) => d.breakdown.filter((x) => re.test(x.id || "")).reduce((t, x) => t + (Number(x.value) || 0), 0);
  const sectionTotal = (test) => d.breakdown.filter((x) => !ORDER_SECTIONS.includes(x.id) && test(`${x.id || ""} ${x.label || ""}`.toLowerCase())).reduce((t, x) => t + (Number(x.value) || 0), 0);
  const ads = sectionTotal((t) => /investments_in_growth|\bads\b/.test(t)), hyper = sectionTotal((t) => /hyperpure/.test(t));  // by id or title: "Ads deductions from previous weeks or other outlets" counts as ads
  const flow = (() => {
    if (!d.reconciled || d.orders_total == null) return "";
    const earned = Number(d.orders_total), paid = Number(d.net_payout || 0), other = Number(d.adjustments || 0) - ads - hyper;
    const part = (label, v, cls = "") => (Math.abs(v) >= 1 ? `<span class="pf-step ${cls}"><small>${label}</small><b>${rupees(v)}</b></span>` : "");
    const taken = -(ads + hyper + other);
    const eaten = earned > 0 ? taken / earned : 0;
    const bits = [ads && `ads ${rupees(-ads)}`, hyper && `Hyperpure ${rupees(-hyper)}`, Math.abs(other) >= 1 && `other ${rupees(-other)}`].filter(Boolean).join(", ");
    const note = !paid && earned > 0 && eaten >= 0.95 ? `Zomato paid ₹0 because deductions (${bits}) took the whole ₹${inr.format(Math.round(earned))} the orders earned.`
      : hyper < 0 && earned > 0 && -hyper / earned >= 0.4 ? `Hyperpure took ${Math.round((-hyper / earned) * 100)}% of what the orders earned.`
      : ads < 0 && earned > 0 && -ads / earned >= 0.2 ? `Ads took ${Math.round((-ads / earned) * 100)}% of what the orders earned.` : "";
    return `<div class="payout-flow">
      ${part("Orders earned", earned, "pf-earn")}${part("Ads", ads, ads < 0 && -ads / (earned || 1) >= 0.2 ? "pf-hot" : "")}${part("Hyperpure", hyper, hyper < 0 && -hyper / (earned || 1) >= 0.4 ? "pf-hot" : "")}${part("Other", other)}
      <span class="pf-step pf-paid"><small>${d.status === "PAID" ? "Paid" : "Payout"}</small><b>${rupees(paid)}</b></span>
      ${note ? `<span class="pf-note">${esc(note)}</span>` : ""}</div>`;
  })();
  row.innerHTML = `<td colspan="8"><div class="pd-head"><div><b>${esc(tr.querySelector("td b")?.textContent || "Payout")}</b> <span class="muted">· ${d.platform === "swiggy" ? "Swiggy" : "Zomato"} payout for ${esc(tr.children[1]?.textContent || "")}</span></div><button type="button" class="pd-close">Close ✕</button></div>
    <div class="pd-inner">
    ${d.issues.length ? `<ul class="payout-issues warn">${d.issues.map((i) => `<li>${esc(label(i))}</li>`).join("")}</ul>` : ""}
    ${flow}
    <div class="payout-columns">
      <div>
        <h4>${d.platform === "swiggy" ? "Swiggy" : "Zomato"}'s statement</h4>
        ${d.breakdown.length && d.net_base ? `<div class="pd-basis"><div class="segmented">${[["net", "% of net sales"], ["gross", "% of gross sales"]].map(([v, l]) => `<button type="button" data-pdbasis="${v}" class="${payoutFilters.basis === v ? "active" : ""}">${l}</button>`).join("")}</div><span class="muted" data-pdnote>${pdNote(d)}</span></div>` : ""}
        ${d.new_columns?.length ? `<p class="muted" style="margin:0 0 8px">Zomato added ${plural(d.new_columns.length, "column")} to this payout's order sheet: ${esc(d.new_columns.join(", "))}. Their values are saved with each order.</p>` : ""}
        ${d.breakdown.length ? `<table class="payout-statement pd-stmt"><tbody>${(() => { return d.breakdown.map((s) => `${commBreakup(d, s.id).replaceAll("</tr>", "<td></td></tr>")}<tr class="section"><td>${esc(s.label)}</td><td>${rupees(s.value)}</td>${pdPct(s.value, d)}</tr>
          ${s.items.filter((i) => i.value).map((i) => `<tr class="${(carried || gap) && bigLines.some((l) => l.label === i.label && l.value === i.value) ? "payout-culprit" : ""}"><td class="muted">${esc(i.label)}</td><td class="muted">${rupees(i.value)}</td>${pdPct(i.value, d)}</tr>`).join("")}`).join("") + `<tr class="section total"><td>Net payout</td><td>${rupees(d.net_payout)}</td>${pdPct(d.net_payout, d)}</tr>`; })()}</tbody></table>` : '<p class="muted">No statement available.</p>'}
      </div>
      <div>
        <h4>Our check</h4>
        ${d.reconciled ? `<table class="payout-statement"><tbody>
          <tr><td>Orders' payouts (${inr.format(d.orders.length)} orders)</td><td>${rupees(d.orders_total)}</td></tr>
          <tr><td>Not tied to an order (ads, Hyperpure)</td><td>${rupees(d.adjustments)}</td></tr>
          <tr class="section"><td>Expected payout</td><td>${rupees(d.expected_payout)}</td></tr>
          <tr><td>Net payout from ${d.platform === "swiggy" ? "Swiggy" : "Zomato"}</td><td>${rupees(d.net_payout)}</td></tr>
          <tr class="section total"><td>Difference</td><td class="${d.issues.includes("payout_mismatch") ? "payout-bad" : "payout-ok"}">${rupees(d.discrepancy)}</td></tr></tbody></table>`
          : '<p class="muted">Orders are checked once this payout is paid.</p>'}
      </div>
    </div>
    ${orders.length ? `<div class="payout-orders-head"><h4>Orders</h4>
      ${gap || nFlag || carried ? `<span class="payout-explain ${gap ? "bad" : carried ? "warn" : ""}">${gap ? `Difference ${rupees(gap)} · ` : ""}${esc(explain)}</span>` : ""}
      ${nFlag ? `<label class="muted"><input type="checkbox" class="payout-only-flagged"> Show only flagged orders</label>` : ""}</div>
      <div class="table-wrap payout-orders"><table>
      <thead><tr><th>Order ID</th><th>Date</th><th>Status</th><th>Gross value</th><th>Net value</th><th>Fee %</th><th>Fees</th><th>Taxes</th><th>Other</th><th>Payout</th><th>Settlement</th><th>Why flagged</th></tr></thead>
      <tbody>${orders.map((o) => `<tr class="${flagged(o) ? (reasons(o).some((x) => x.gap) ? "flagged gap" : "flagged") : ""}">
        <td>${esc(o.order_id)}</td>
        <td class="muted">${o.order_date ? new Date(o.order_date).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "—"}</td>
        <td>${esc(o.status)}</td><td>${rupees(o.gross_value)}</td><td>${rupees(o.net_order_value)}</td><td>${o.base_fee_pct}%${o.service_fee_pct !== o.base_fee_pct ? ` <span class="muted">+${(o.service_fee_pct - o.base_fee_pct).toFixed(1)}% distance</span>` : ""}</td><td>${rupees(o.fees_total)}</td>
        <td>${rupees(o.government_charges)}</td><td>${rupees(o.other_deductions)}</td><td><b>${rupees(o.payout)}</b></td>
        <td>${esc(o.settlement_status || "—")}${o.unsettled_amount ? ` <span class="muted">${rupees(o.unsettled_amount)} left</span>` : ""}</td>
        <td>${reasons(o).map((x) => `<span class="ov-issue ${x.money ? "money" : ""}">${esc(x.text)}</span>`).join(" ")}</td></tr>`).join("")}</tbody></table></div>` : ""}
  </div></td>`;
  row.querySelectorAll("[data-pdbasis]").forEach((b) => b.addEventListener("click", () => {
    payoutFilters.basis = b.dataset.pdbasis;  // the same choice as in the Statement view
    row.querySelectorAll("[data-pdbasis]").forEach((x) => x.classList.toggle("active", x === b));
    row.querySelectorAll("[data-share]").forEach((x) => { x.textContent = pdShare(x.dataset.share, d); });
    row.querySelector("[data-pdnote]").textContent = pdNote(d);
  }));
  row.querySelector(".pd-close")?.addEventListener("click", () => togglePayoutDetail(tr, id));
  tr.scrollIntoView({ behavior: "smooth", block: "nearest" });
  row.querySelector(".payout-only-flagged")?.addEventListener("change", (e) => {
    row.querySelectorAll(".payout-orders tbody tr").forEach((r) => { r.hidden = e.target.checked && !r.classList.contains("flagged"); });
  });
}

// ---------- store uptime ----------
const OFFLINE_CHECK_MS = 60 * 1000;
const OFFLINE_NOTICE_MS = 30 * 1000;
const OFFLINE_MAX_NOTICES = 3;  // one bad minute shouldn't cover the screen; the rest become a single summary

function offlineStack() {
  let stack = $("#offlineStack");
  if (!stack) {
    document.body.insertAdjacentHTML("beforeend", '<div class="offline-stack" id="offlineStack" role="status" aria-live="polite"></div>');
    stack = $("#offlineStack");
  }
  return stack;
}

// with two or more popups open, a "Close all" button sits above them
function syncCloseAll() {
  const stack = offlineStack(), n = stack.querySelectorAll(".offline-notice").length;
  let btn = stack.querySelector(".offline-closeall");
  if (n < 2) { btn?.remove(); return; }
  if (!btn) {
    btn = document.createElement("button");
    btn.type = "button";
    btn.className = "offline-closeall";
    btn.addEventListener("click", () => { stack.querySelectorAll(".offline-notice").forEach((x) => x.dispatchEvent(new Event("dismiss"))); stack.innerHTML = ""; });
  }
  stack.prepend(btn);  // always on top, above the newest popup
  btn.textContent = `Close all (${n})`;
}

function showOfflineNotice({ title, detail, when = "", open, online = false }) {
  const el = document.createElement("div");
  el.className = `offline-notice ${online ? "online" : ""}`;
  el.innerHTML = `<i class="offline-dot"></i>
    <div class="offline-text"><b>${esc(title)}</b><span>${esc(detail)}</span>${when ? `<small class="muted">${esc(when)}</small>` : ""}
      <button class="offline-view" type="button">View</button></div>
    <button class="offline-close" type="button" aria-label="Dismiss">×</button>`;
  let timer;
  const close = () => { clearTimeout(timer); el.remove(); syncCloseAll(); };
  el.addEventListener("dismiss", () => clearTimeout(timer));
  const arm = () => { clearTimeout(timer); timer = setTimeout(close, OFFLINE_NOTICE_MS); };
  el.querySelector(".offline-close").addEventListener("click", close);
  el.querySelector(".offline-view").addEventListener("click", () => { close(); open(); });
  el.addEventListener("mouseenter", () => clearTimeout(timer));  // stays while being read
  el.addEventListener("mouseleave", arm);
  offlineStack().prepend(el);
  syncCloseAll();
  arm();
}

async function openOfflineOutlet(row) {
  if (row) uptimeFilters.outlet = row.outlet_id;
  uptimeFilters.status = "";
  location.hash = "#/store_uptime";
  if (row && row.brand_id !== state.brandId) {
    $("#brandSelect").value = row.brand_id;
    await loadBrand(row.brand_id);
  }
}

// which changes this person has already been told about, kept per login so a shared browser doesn't mix them up
function unseenChanges(kind, rows) {
  const key = `ss_${kind}_seen_${state.me.username}`;
  const saved = store.get(key);
  const seen = new Set((saved || "").split(",").filter(Boolean).map(Number));
  store.set(key, rows.map((r) => r.id).join(","));
  return { firstVisit: saved == null, fresh: rows.filter((r) => !seen.has(r.id)) };
}

const noticeTime = (ts) => {
  const d = new Date(ts), t = d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  if (days <= 0) return t;
  return `${days === 1 ? "Yesterday" : d.toLocaleDateString("en-IN", { day: "numeric", month: "short" })}, ${t}`;
};
const manyOutlets = (n) => `${n} outlet${n === 1 ? "" : "s"}`;

function showChanges(fresh, one, summary, online) {
  if (fresh.length > OFFLINE_MAX_NOTICES) {
    showOfflineNotice({ title: summary, detail: "Open Offline hours to see which", open: () => openOfflineOutlet(), online });
    return;
  }
  fresh.forEach((r) => showOfflineNotice({ ...one(r), open: () => openOfflineOutlet(r), online }));
}

async function checkOffline() {
  if (document.hidden || !state.me) return;
  if (state.config?.modules.find((m) => m.code === "store_uptime")?.locked) return;  // Offline hours not in the plan or switched off: no popups either
  let changes;
  try {
    changes = await api("/uptime/changes", state.me.is_staff && state.brandId ? { brand_id: state.brandId } : {});
  } catch { return; }  // try again next minute; a popup is never worth an error message

  // only stores that just went down are news: ones offline for days are on Offline hours, not a popup
  const offline = unseenChanges("offline", changes.offline.filter((r) => Date.now() - new Date(r.since) < 3 * 36e5));
  if (offline.firstVisit) {  // first visit on this browser: these aren't news, so one summary instead of a popup each
    if (changes.offline.length) showOfflineNotice({ title: `${manyOutlets(changes.offline.length)} offline right now`, detail: "Open Offline hours to see which", open: () => openOfflineOutlet() });
  } else {
    showChanges(offline.fresh, (r) => ({ title: `${r.outlet} went offline`, detail: `${r.brand} · ${r.platform}`, when: noticeTime(r.since) }),
      `${manyOutlets(offline.fresh.length)} went offline`, false);
  }

  const back = unseenChanges("online", changes.back);
  if (!back.firstVisit) {
    showChanges(back.fresh, (r) => ({ title: `${r.outlet} is back online`, detail: `${r.brand} · ${r.platform}`,
      when: `${noticeTime(r.restored_at)} · was offline ${downtimeText(r.downtime_minutes)}` }),
      `${manyOutlets(back.fresh.length)} came back online`, true);
  }
}

// staff: a banner while any Zomato / Swiggy login has expired, linking to the Sessions page to log in again
async function checkSessionAlerts() {
  const bar = $("#sessionBanner");
  if (!bar || !state.me?.is_staff) return;
  let d;
  try { d = await api("/staff/sessions/alerts"); } catch { return; }
  if (!d.expired.length) { bar.hidden = true; return; }
  const names = d.expired.map((a) => `${a.platform === "swiggy" ? "Swiggy" : "Zomato"} · ${esc(a.label)}${a.refreshing ? " (logging in…)" : ""}`).join(", ");
  const key = d.expired.map((a) => `${a.platform}:${a.label}`).sort().join("|");  // closing the banner hides this set of expired logins until the set changes (or the tab is closed)
  let closed = ""; try { closed = sessionStorage.getItem("sessionBannerClosed") || ""; } catch { /* no storage: it just shows again */ }
  if (closed === key) { bar.hidden = true; return; }
  bar.innerHTML = `<span>⚠ ${d.expired.length === 1 ? "A platform login has" : `${d.expired.length} platform logins have`} expired: <b>${names}</b>. Data from ${d.expired.length === 1 ? "it" : "them"} stops updating until it's logged in again.</span>
    <span class="sb-act"><a class="btn light" href="#/sessions">Open Sessions</a><button type="button" class="sb-x" aria-label="Close" title="Close">✕</button></span>`;
  bar.querySelector(".sb-x").onclick = () => { bar.hidden = true; try { sessionStorage.setItem("sessionBannerClosed", key); } catch { /* ignore */ } };
  bar.hidden = false;
}

function startOfflineWatch() {
  checkSessionAlerts();
  setInterval(checkSessionAlerts, 120000);
  checkOffline();
  setInterval(checkOffline, OFFLINE_CHECK_MS);
  document.addEventListener("visibilitychange", checkOffline);  // catch up as soon as the tab is back
}

const uptimeFilters = { status: "", outlet: "" };

const offlineFor = (e) => downtimeText(e.downtime_minutes) || "under a minute";

let uptimeAll = false, uptimeCity = "";
const UP_TOP = 10;

// ---------- Estimated revenue loss: a slide-over panel (Offline hours page and the Overview tile) ----------
function openLossPanel(data, focusId) {
  if (!data || !(data.high > 0)) return;
  document.querySelector(".lp-root")?.remove();
  const root = document.createElement("div");
  root.className = "lp-root";
  const period = data.period ? `${shortDate(data.period.start)} – ${shortDate(data.period.end)}` : periodLabel();
  const rows = data.outlets || [];
  const maxHigh = Math.max(1, ...rows.map((o) => o.high));
  const nameCount = rows.reduce((m, o) => m.set(o.name, (m.get(o.name) || 0) + 1), new Map());
  const where = (o) => [o.city, nameCount.get(o.name) > 1 ? o.outlet_name : ""].filter(Boolean).join(" · ");  // the outlet's own name only where two share an area
  let focus = focusId != null ? rows.find((o) => String(o.outlet_id) === String(focusId)) : null;
  const close = () => { root.classList.remove("open"); document.removeEventListener("keydown", onKey); setTimeout(() => root.remove(), 380); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  const countUp = (el, a, b, ms = 900) => {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = `${rupeesShort(a)} – ${rupeesShort(b)}`; return; }
    const t0 = performance.now() + 250;
    const step = (now) => { const p = Math.min(1, Math.max(0, (now - t0) / ms)), e = 1 - Math.pow(1 - p, 3); el.textContent = `${rupeesShort(a * e)} – ${rupeesShort(b * e)}`; if (p < 1) requestAnimationFrame(step); };
    el.textContent = `${rupeesShort(0)} – ${rupeesShort(0)}`; requestAnimationFrame(step);
  };
  const draw = () => {
    const o = focus;
    root.innerHTML = `<div class="lp-scrim"></div>
      <aside class="lp-panel" role="dialog" aria-label="Estimated revenue loss">
        <header class="lp-head"><div>${o ? `<button class="lp-back" type="button">‹ All outlets</button>` : ""}<h3>${o ? esc(o.name) : "Estimated revenue loss"}</h3>
          <p>${o ? `${esc(where(o))} · ${esc(period)}` : `from being offline · ${esc(period)}`}</p></div><button class="lp-x" type="button" aria-label="Close">×</button></header>
        <section class="lp-hero"><span class="lp-label">${o ? "Sales we think were missed" : "Sales we think you missed"}</span>
          <b class="lp-big" id="lpBig">${rupeesShort(o ? o.low : data.low)} – ${rupeesShort(o ? o.high : data.high)}</b>
          <small>${o ? `${plural(o.offline_days, "day")} with offline time${o.avg_offline_pct != null ? `, offline about ${o.avg_offline_pct}% of opening hours on those days` : ""}` : `across ${plural(rows.length, "outlet")}`}</small></section>
        ${o ? dayView(o) : listView()}
        <footer class="lp-foot"><details><summary>How this is worked out</summary>
          <p>We take the share of each day an outlet was <b>offline</b>, from Zomato's and Swiggy's own online-time figure. Then we look at what that outlet <b>normally sells on that weekday</b>, using its last six weeks of normal days.</p>
          <p class="lp-formula">Usual sales for that weekday × share of the day offline</p>
          <p>Because not every missed order is lost, since some customers come back later or order elsewhere, we show a range. The bottom of the range is 60% of the full estimate.</p>
          <ul><li>It is an estimate, not a measurement: nobody can know which orders would have come.</li><li>It is the same idea as Zomato's own "Est. lost sales", and it covers Swiggy as well.</li><li>A day with no sales or online-time data is left out, not guessed.</li></ul></details>
          ${data.outlet_days_unestimated ? `<p class="muted">${plural(data.outlet_days_unestimated, "outlet-day")} left out: not enough sales data to estimate.</p>` : ""}</footer>
      </aside>`;
    root.querySelector(".lp-scrim").onclick = close;
    root.querySelector(".lp-x").onclick = close;
    root.querySelector(".lp-back")?.addEventListener("click", () => { focus = null; draw(); });
    root.querySelectorAll("[data-lp]").forEach((b) => b.addEventListener("click", () => { focus = rows.find((r) => String(r.outlet_id) === b.dataset.lp); draw(); root.querySelector(".lp-panel").scrollTop = 0; }));
    const big = root.querySelector("#lpBig"); countUp(big, o ? o.low : data.low, o ? o.high : data.high);
  };
  const listView = () => `<section class="lp-body"><h4>Outlets, biggest loss first</h4>
    ${rows.map((o, i) => `<button class="lp-row" type="button" data-lp="${o.outlet_id}" style="--i:${Math.min(i, 14)}">
      <span class="lp-name" title="${esc(o.outlet_name || "")}">${esc(o.name)} <small class="muted">${esc(where(o))}</small></span>
      <span class="lp-bar"><i style="width:${Math.max(3, (o.high / maxHigh) * 100)}%"></i></span>
      <b>${rupeesShort(o.low)} – ${rupeesShort(o.high)}</b></button>`).join("")}</section>`;
  const dayView = (o) => {
    const days = o.days || [], byDate = new Map(days.map((d) => [d.date, d]));
    const all = [], from = new Date(`${data.period.start}T00:00:00`), to = new Date(`${data.period.end}T00:00:00`);  // every day of the period, so quiet days show as gaps
    for (let t = new Date(from); t <= to && all.length < 120; t.setDate(t.getDate() + 1)) all.push(isoDate(t));
    const top = Math.max(1, ...days.map((d) => d.high)), peak = days.reduce((m, d) => (d.high > (m?.high || 0) ? d : m), null);
    const marks = new Set([0, Math.round((all.length - 1) * 0.25), Math.round((all.length - 1) * 0.5), Math.round((all.length - 1) * 0.75), all.length - 1]);  // five dates along the bottom, not one per bar
    const label = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
    return `<section class="lp-body"><h4>Day by day</h4>
      <div class="lp-days">${all.map((iso, i) => { const d = byDate.get(iso);
        return `<div class="lp-day ${d ? "" : "quiet"}" style="--i:${Math.min(i, 40)}" title="${esc(label(iso))}${d ? `: offline ${d.offline_pct}% · ${rupeesShort(d.low)} – ${rupeesShort(d.high)} · ${esc(d.source)}` : ": no offline time"}">
          <i style="height:${d ? Math.max(5, (d.high / top) * 100) : 0}%"></i>${d && peak && d.date === peak.date ? `<em>${rupeesShort(d.high)}</em>` : ""}${marks.has(i) ? `<span>${esc(label(iso))}</span>` : ""}</div>`; }).join("")}</div>
      <ul class="lp-list">${days.slice().sort((a, b) => b.high - a.high).slice(0, 6).map((d) => `<li><span>${esc(label(d.date))}</span><span class="muted">offline ${d.offline_pct}% · ${esc(d.source)}</span><b>${rupeesShort(d.low)} – ${rupeesShort(d.high)}</b></li>`).join("")}</ul></section>`;
  };
  document.body.appendChild(root);
  draw();
  document.addEventListener("keydown", onKey);
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.add("open")));
}

async function renderUptime(page) {
  const params = () => filterParams({ limit: 500, status: uptimeFilters.status, outlet_id: uptimeFilters.outlet || state.locationId });
  const [summary, episodes, offLoss] = await Promise.all([
    api(`/brands/${state.brandId}/uptime/summary`, filterParams()),
    api(`/brands/${state.brandId}/uptime/episodes`, params()),
    api(`/brands/${state.brandId}/uptime/loss`, filterParams()).catch(() => null),
  ]);
  const lossOf = new Map((offLoss?.outlets || []).map((o) => [o.outlet_id, o]));
  if (summary.uptime_pct == null && !episodes.length && !uptimeFilters.status) {
    page.innerHTML = `<div class="card empty-state">${icon("store_uptime")}
      <h3>No uptime checks for this period</h3>
      <p>Store uptime is checked live on Zomato every 5 minutes during opening hours. Numbers appear here after the first checks of this period.</p>
      ${uptimeFilters.outlet ? '<button class="btn light" id="uClear">Show all outlets</button>' : ""}</div>`;
    $("#uClear")?.addEventListener("click", () => { uptimeFilters.outlet = ""; renderUptime(page); });
    return;
  }
  const cityMap = new Map();
  summary.outlets.forEach((o) => {
    const c = cityMap.get(o.city || "Other") || { name: o.city || "Other", outlets: 0, off: 0, checks: 0, online: 0 };
    c.outlets++; c.off += o.offline_since ? 1 : 0; c.checks += o.checks || 0; c.online += o.online || 0; cityMap.set(c.name, c);
  });
  const cityList = [...cityMap.values()].map((c) => ({ ...c, pct: c.checks ? (100 * c.online) / c.checks : null }))
    .sort((a, b) => (a.pct ?? 101) - (b.pct ?? 101));
    const shown = uptimeCity ? summary.outlets.filter((o) => (o.city || "Other") === uptimeCity) : summary.outlets;
  // one square per day needs two or more days: for a one-day period (Today / Yesterday, which the other pages share), show the last 7 days instead
  let dayOf = (o) => o.days || {};
  let squaresNote = "";
  if (new Set(summary.outlets.flatMap((o) => Object.keys(o.days || {}))).size <= 1) {
    const end = new Date(), start = new Date(); start.setDate(end.getDate() - 6);
    try {
      const week = await api(`/brands/${state.brandId}/uptime/summary`, filterParams({ start: isoDate(start), end: isoDate(end) }));
      const byId = new Map(week.outlets.map((o) => [o.id, o.days || {}]));
      dayOf = (o) => byId.get(o.id) || {};
      squaresNote = "last 7 days, ";
    } catch { /* keep the one-day view */ }
  }
  const dayList = [...new Set(summary.outlets.flatMap((o) => Object.keys(dayOf(o))))].sort();
  const upColor = (v) => (v == null ? "#e6e9ef" : v >= 95 ? "#12a150" : v >= 85 ? "#7ccf8e" : v >= 70 ? "#f5a524" : "#e5484d");
  page.innerHTML = `
    <div class="so-hero">
      <div><span class="so-live"><i></i> Live</span>
        <div class="so-big">${inr.format(summary.offline_now)}<small> outlet${summary.offline_now === 1 ? "" : "s"} offline right now</small></div>
        ${offLoss && offLoss.high > 0 ? `<p><button class="lp-btn" id="lossBtn" type="button"><span>₹</span> Check estimated revenue loss <i>›</i></button></p>` : ""}
        <p>Zomato · during opening hours · ${summary.last_checked_at ? `last checked ${timeAgo(summary.last_checked_at)}` : "no checks yet"}</p>
        <p>${plural(summary.events, "offline event")} · avg downtime ${downtimeText(summary.avg_downtime) || (summary.offline_now ? "n/a, none back yet" : "—")} · total ${downtimeText(summary.total_downtime) || "0m"}</p></div>
      <div class="so-now">Uptime<b>${summary.uptime_pct == null ? "—" : `${summary.uptime_pct.toFixed(1)}%`}</b></div>
    </div>

    <div class="so-section"><h3>Cities <small>uptime in this period · click a city to filter its outlets</small></h3>
      <div class="so-rank">${cityList.map((c) => `
        <button class="so-rank-row ${uptimeCity === c.name ? "on" : ""}" data-ucity="${esc(c.name)}">
          <span>${esc(c.name)} <small class="muted">${plural(c.outlets, "outlet")}</small>${c.off ? ` <em class="uptime-off">${c.off} offline</em>` : ""}</span>
          <span class="so-bar"><i style="width:${c.pct == null ? 0 : 100 - c.pct}%;--tone:var(--red)"></i></span>
          <b class="${c.off ? "bad" : "ok"}">${c.pct == null ? "—" : `${c.pct.toFixed(1)}%`}</b></button>`).join("")}</div></div>

    <div class="so-section"><h3>Outlets <small>${dayList.length > 1 ? `${squaresNote}daily uptime, one square per day` : "uptime in this period"}, worst first · ${uptimeAll ? `all ${shown.length}` : `worst ${Math.min(UP_TOP, shown.length)} of ${shown.length}`}${uptimeCity ? ` in ${esc(uptimeCity)}` : ""} · click to filter</small></h3>
      <div class="up-heat">${(uptimeAll ? shown : shown.slice(0, UP_TOP)).map((o) => `
        <button class="up-row ${String(uptimeFilters.outlet) === String(o.id) ? "on" : ""}" data-outlet="${o.id}" title="${esc(o.name)}">
          <span class="up-name">${esc(o.name)} <small class="muted">${esc(o.city || "")}</small>${o.offline_since ? ' <em class="uptime-off">offline</em>' : ""}${lossOf.get(o.id) ? ` <small class="up-loss" data-loss="${o.id}" role="button" tabindex="0">Check estimated revenue loss ›</small>` : ""}${o.zomato_hours ? ` <small class="up-zh" title="Zomato's own count of hours this outlet was offline in this period">Zomato: ${o.zomato_hours.toFixed(1)} h offline</small>` : ""}</span>
          ${dayList.length > 1 ? `<span class="up-cells">${dayList.map((d) => { const v = dayOf(o)[d], zh = (o.zomato_days || {})[d]; const zc = zh == null ? null : zh >= 3 ? "#e5484d" : zh >= 0.5 ? "#f5a524" : "#cfe8d6";
          const day = new Date(d).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" });
          const what = v == null ? (zh != null ? "none of our checks that day" : "no checks recorded that day") : `${v.toFixed(1)}% uptime (${v >= 95 ? "online all day" : v >= 85 ? "a little downtime" : v >= 70 ? "some downtime" : "mostly offline"})`;
          return `<i style="background:${v == null && zc ? zc : upColor(v)}" title="${esc(o.name)}\n${day}\n${what}${zh != null ? `\nZomato's own count: ${zh.toFixed(1)} h offline` : ""}"></i>`; }).join("")}</span>` : ""}
          <b class="${o.offline_since ? "bad" : "ok"}">${o.uptime_pct == null ? "—" : `${o.uptime_pct.toFixed(1)}%`}</b></button>`).join("")}</div>
      ${shown.length > UP_TOP ? `<button class="btn light" id="uAll" style="margin-top:8px">${uptimeAll ? "Show fewer" : `Show all ${shown.length}`}</button>` : ""}</div>

    <div class="card so-list">
      <div class="toolbar">
        <div class="segmented" id="uStatus">${[["", "All"], ["active", "Offline now"], ["restored", "Back online"]]
          .map(([v, l]) => `<button data-v="${v}" class="${uptimeFilters.status === v ? "active" : ""}">${l}</button>`).join("")}</div>
        <button class="btn light" id="uClear" ${uptimeFilters.outlet ? "" : "hidden"}>Clear filter</button>
        <button class="btn light" id="uXlsx" style="margin-left:auto" title="Summary by city and outlet, day by day, and every offline event, for the period and outlet filter above">Download Excel</button>
      </div>
      ${episodes.length ? `<table><thead><tr><th>Outlet</th><th>Status</th><th>Went offline</th><th>Back online</th><th title="Only the minutes the store was meant to be open are counted, so time offline while closed (for example overnight) is left out.">Downtime (open hours) ⓘ</th></tr></thead>
        <tbody>${episodes.map((e) => `<tr>
          <td>${esc(e.outlet_name.split(" · ").slice(1).join(" · ") || e.outlet_name)}${e.zomato_id ? ` <span class="muted">${esc(e.zomato_id)}</span>` : ""}</td>
          <td><span class="status ${e.is_active ? "pending" : "replied"}">${e.is_active ? "Offline" : "Back"}</span></td>
          <td class="muted">${new Date(e.first_detected_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}</td>
          <td class="muted">${e.restored_at ? new Date(e.restored_at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "—"}</td>
          <td>${offlineFor(e)}</td></tr>`).join("")}</tbody></table>`
        : `<div class="empty-state"><h3>No offline events match</h3><p>Every checked outlet stayed online.</p></div>`}
    </div>`;
  // the revenue-loss panel: from the header button, or from an outlet's own link (which must not also filter the list)
  $("#lossBtn")?.addEventListener("click", () => openLossPanel(offLoss));
  page.querySelectorAll("[data-loss]").forEach((b) => {
    const open = (e) => { e.stopPropagation(); e.preventDefault(); openLossPanel(offLoss, b.dataset.loss); };
    b.addEventListener("click", open); b.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") open(e); });
  });
  page.querySelectorAll("[data-outlet]").forEach((b) => b.addEventListener("click", () => {
    uptimeFilters.outlet = String(uptimeFilters.outlet) === b.dataset.outlet ? "" : b.dataset.outlet;
    renderUptime(page);
  }));
  page.querySelectorAll("[data-ucity]").forEach((b) => b.addEventListener("click", () => {
    uptimeCity = uptimeCity === b.dataset.ucity ? "" : b.dataset.ucity; uptimeAll = false; renderUptime(page);
  }));
  $("#uStatus").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    uptimeFilters.status = b.dataset.v;
    renderUptime(page);
  });
  $("#uClear").addEventListener("click", () => { uptimeFilters.outlet = ""; renderUptime(page); });
  $("#uXlsx").addEventListener("click", (e) => downloadXlsx(e.currentTarget, `/brands/${state.brandId}/uptime/xlsx`,
    filterParams({ outlet_id: uptimeFilters.outlet || state.locationId }), "store-uptime"));
  $("#uAll")?.addEventListener("click", () => { uptimeAll = !uptimeAll; renderUptime(page); });
}

// best sellers that are out now, valued from the outlet's own order history (a range: the low end assumes some customers pick another dish),
// and orders turned away because an item was out (a measured loss, not an estimate)
let lossItems = [];
function topSellerStrip(summary, periodWord = "in this period") {
  lossItems = summary.period_loss?.items || [];
  const t = summary.top_sellers_out, rej = summary.stock_rejections, per = summary.period_loss;
  const hasPer = !!(per && per.high);
  const items = hasPer ? per.items : (t?.items || []);
  const nowByName = new Map((t?.items || []).map((x) => [x.item_name, x]));
  const dayOf = (name) => { const x = nowByName.get(name); return x && x.day_high ? Math.round((x.day_low + x.day_high) / 2) : 0; };  // what a whole normal day of this dish is worth, for a dish that is out right now
  if (!items.length && !(rej && rej.orders)) return `<div class="so-loss"><div class="so-loss-main"><span class="so-loss-label">Best sellers lost to stock-outs</span><small>none ${esc(periodWord)}, or not enough order history to value them</small></div></div>`;
  const range = (lo, hi) => (hi ? `${rupeesShort(lo)} – ${rupeesShort(hi)}` : "");
  const since = (ts) => new Date(ts).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });
  return `<div class="so-loss">
    ${items.length ? `<div class="so-loss-main"><span class="so-loss-label">${hasPer ? "Sales lost on your best dishes" : "Best dishes out right now"}</span>
        ${(() => {
          const lo = hasPer ? per.low : t?.low, hi = hasPer ? per.high : t?.high;
          if (!hi) return `<p class="sl-sub">Not enough order history yet to put a value on them.</p>`;
          return `<div class="sl-head"><b class="sl-big">${rupeesShort(Math.round((lo + hi) / 2))}</b>
            <span class="sl-sub">about, ${hasPer ? esc(periodWord) : "so far today"} <span class="muted">(somewhere between ${rupeesShort(lo)} and ${rupeesShort(hi)})</span></span></div>`;
        })()}
        ${hasPer && t?.items?.length ? `<p class="sl-now"><b>${plural(t.items.length, "best dish", "best dishes")}</b> ${t.items.length === 1 ? "is" : "are"} out right now${t.high ? `, costing about <b>${rupeesShort(Math.round((t.low + t.high) / 2))}</b> so far today` : ""}${(() => {
          const lo = t.items.reduce((a, x) => a + (x.day_low || 0), 0), hi = t.items.reduce((a, x) => a + (x.day_high || 0), 0);
          return hi ? `. A full day out would cost about <b>${rupeesShort(Math.round((lo + hi) / 2))}</b> <span class="muted">(${rupeesShort(lo)} – ${rupeesShort(hi)})</span>` : "";
        })()}.</p>` : ""}
        <div class="so-loss-items sl-list" id="lossItems">${(() => {
          const top = Math.max(...items.map((x) => x.high || 0), 1);
          return items.slice(0, 20).map((i) => {
            const priced = (hasPer || i.enough_history) && i.high;
            const click = hasPer && i.episodes?.length;
            return `<div class="sl-row ${click ? "clickable" : ""}" ${click ? `data-lossitem="${esc(i.item_name)}" role="button" tabindex="0"` : ""}>
              <div class="sl-name"><b>${esc(i.item_name)}</b><small>${plural(i.outlets, "outlet")}${i.price ? ` · ₹${inr.format(i.price)} each` : ""}${dayOf(i.item_name) ? ` · about ${rupeesShort(dayOf(i.item_name))} a day if it stays out` : ""}</small></div>
              <div class="sl-bar"><i style="width:${priced ? Math.max(4, (100 * i.high) / top) : 0}%"></i></div>
              <b class="sl-amt">${priced ? rupeesShort(Math.round((i.low + i.high) / 2)) : "—"}</b></div>`;
          }).join("");
        })()}</div>
        ${items.length > 5 ? `<button type="button" class="sl-more" id="lossMore" data-n="${Math.min(items.length, 20) - 5}">Show ${Math.min(items.length, 20) - 5} more dishes</button>` : ""}
        <div class="so-loss-detail" id="lossDetail" hidden></div>
        ${rej && rej.orders ? `<div class="sl-rej"><span><b>${plural(rej.orders, "order")}</b> turned away because dishes were out of stock · <b>${rupeesShort(rej.value)}</b> <span class="muted">(measured)</span></span>
          <button type="button" class="sl-more" id="rejMore">Details</button></div>
          <div class="sl-rej-detail" id="rejDetail" hidden>
            ${(rej.by_platform && Object.keys(rej.by_platform).length) ? `<p class="muted" style="margin:0 0 4px">${Object.entries(rej.by_platform).map(([k, v]) => `${k === "swiggy" ? "Swiggy" : "Zomato"} ${plural(v, "order")}`).join(" · ")}</p>` : ""}
            ${(rej.by_outlet || []).map((o) => `<div class="sl-rej-row"><span>${esc(o.outlet)}</span><span><b>${plural(o.orders, "order")}</b> · ${rupeesShort(o.value)}</span></div>`).join("")}
            <p class="muted" style="margin:6px 0 0">Orders the platform rejected or cancelled because an item was out of stock, from your order history.</p>
          </div>` : ""}
        <p class="so-loss-note"><span class="so-how" tabindex="0">How is this estimated?
          <span class="so-how-body">
            <span class="so-how-title">How this is estimated</span>
            <span class="so-how-line">1. For each outlet we find its best sellers: the dishes that make up most of its sales in the last 30 days of orders.</span>
            <span class="so-how-line">2. For each dish we work out how many it normally sells in each mealtime, using only the days it was in stock.</span>
            <span class="so-how-line">3. For every hour the dish was out, we count the sales it would normally have made in that mealtime.</span>
            <span class="so-how-line">4. We multiply by the dish's latest price. That is the high end.</span>
            <span class="so-how-line">5. The low end is 40% of that, because some customers order something else instead.</span>
            <span class="so-how-note">Example: a burger that normally sells 6 at lunch, out for all of lunch at ₹200, shows ₹480 – ₹1,200.</span>
            <span class="so-how-note">Each platform (Zomato, Swiggy) is valued with its own orders. Dishes with under 7 in-stock days of history get no figure. Each stock-out counts for at most its first 3 days; any days after that are not counted, because the dish may have been taken off the menu.</span>
          </span></span></p></div>` : ""}
    ${rej && rej.orders && !items.length ? `<div class="so-loss-side"><b>${plural(rej.orders, "order")}</b><small>turned away for items out of stock in this period · ${rupees(rej.value)} in orders (measured, not estimated)</small></div>` : ""}
  </div>`;
}

// click a dish in the loss box: every stock-out of it in the period, when it went out and came back, hours out, and the sales it cost
function showLossDetail(name) {
  const box = $("#lossDetail"), it = lossItems.find((x) => x.item_name === name);
  if (!box || !it) return;
  if (!box.hidden && box.dataset.item === name) { box.hidden = true; return; }  // click again to close
  const at = (ts) => new Date(ts).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true });
  const hrs = (h) => (h >= 48 ? `${Math.round(h / 24)} days` : h >= 1 ? `${Math.round(h)} h` : `${Math.round(h * 60)} min`);
  const meals = (m) => Object.entries(m || {}).map(([k, [lo, hi]]) => `${esc(k)} ${rupees(lo)}–${rupees(hi)}`).join(" · ") || "—";
  box.dataset.item = name;
  box.innerHTML = `<div class="so-loss-detail-head"><b>${esc(name)}</b> <span class="muted">${plural(it.episode_count, "stock-out")} in this period · ${rupees(it.low)} – ${rupees(it.high)} estimated sales lost</span>
      <button class="btn light" data-closeloss>Close</button></div>
    <table class="cp-table"><thead><tr><th>Outlet</th><th>Went out</th><th>Back</th><th>Out for</th><th class="num">Sales lost</th><th>By mealtime</th></tr></thead><tbody>
      ${it.episodes.map((e) => `<tr><td>${esc(e.outlet)}</td><td>${esc(at(e.from))}</td><td>${e.back ? esc(at(e.back)) : '<b class="bad">still out</b>'}</td><td>${hrs(e.hours)}${e.counted_hours < e.hours - 0.5 ? `<small class="muted"> · counted ${hrs(e.counted_hours)}</small>` : ""}</td>
        <td class="num">${e.negligible ? `<span class="muted" title="Under 5% of a normal day's sales of this dish here (about ${e.daily_units} a day). Estimated ${rupees(e.low)} – ${rupees(e.high)}">Negligible</span>` : `<b>${rupees(e.low)} – ${rupees(e.high)}</b>`}</td><td class="muted">${meals(e.meals)}</td></tr>`).join("")}</tbody></table>
    ${it.episode_count > it.episodes.length ? `<p class="muted">Showing the ${it.episodes.length} biggest of ${it.episode_count} stock-outs.</p>` : ""}
    <p class="muted">Estimate: what this dish normally sells in each mealtime at that outlet, for the hours it was out, at its latest price. The low end assumes 6 in 10 of those customers order something else. Each stock-out counts for at most its first 3 days, and times before the period start are cut off.</p>`;
  box.hidden = false;
}
document.addEventListener("click", (e) => {
  const more = e.target.closest("#lossMore");
  if (more) {
    const open = $("#lossItems").classList.toggle("open");
    more.textContent = open ? "Show fewer dishes" : `Show ${more.dataset.n} more dishes`;
    return;
  }
  const rejBtn = e.target.closest("#rejMore");
  if (rejBtn) { const box = $("#rejDetail"); box.hidden = !box.hidden; rejBtn.textContent = box.hidden ? "Details" : "Hide details"; return; }
  const chip = e.target.closest("[data-lossitem]");
  if (chip) return showLossDetail(chip.dataset.lossitem);
  if (e.target.closest("[data-closeloss]")) $("#lossDetail").hidden = true;
});
document.addEventListener("keydown", (e) => {
  const chip = e.key === "Enter" && e.target.closest?.("[data-lossitem]");
  if (chip) showLossDetail(chip.dataset.lossitem);
});

// ---------- stock-outs ----------
const MEALS = [
  { name: "Breakfast", hours: "5 am – 12 pm", from: 5, to: 12, tone: "#f5a524" },
  { name: "Lunch", hours: "12 – 4 pm", from: 12, to: 16, tone: "#e5484d" },
  { name: "Evening Snacks", hours: "4 – 7 pm", from: 16, to: 19, tone: "#a855f7" },
  { name: "Dinner", hours: "7 – 11 pm", from: 19, to: 23, tone: "#d9480f" },
  { name: "Late Night Dinner", hours: "11 pm – 5 am", from: 23, to: 29, tone: "#0b1229" },
];
const stockFilters = { status: "active", q: "", meal: "", outlet: "", city: "" };
let stockRows = [];
let stockShowMinor = false;
let stockAllOutlets = false;
const TOP_OUTLETS = 10;
// a dish that is back, was never out long and cost next to nothing is noise in the list: folded away until asked for
const MINOR_MINUTES = 15, MINOR_RUPEES = 100;

function currentMeal() {
  let h = Number(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata", hour: "numeric", hour12: false })) % 24;
  if (h < 5) h += 24;
  return (MEALS.find((m) => h >= m.from && h < m.to) || MEALS[4]).name;
}
const downtimeText = (m) => (m == null ? "" : m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`);

async function renderStockOuts(page) {
  const [summary, rows] = await Promise.all([
    api(`/brands/${state.brandId}/stock-outs/summary`, filterParams()),
    // active rows sort first, so ask for each kind separately or the restored ones fall off the end
    Promise.all([
      api(`/brands/${state.brandId}/stock-outs`, filterParams({ status: "out", limit: 5000 })),
      api(`/brands/${state.brandId}/stock-outs`, filterParams({ status: "restored", limit: 5000 })),
    ]).then(([a, r]) => [...a, ...r]),
  ]);
  stockRows = rows;
  stockShowMinor = false;
  const now = currentMeal();
  const restored = summary.restored;
  const { start, end } = range();
  const isToday = start === end;
  const hasToday = end === isoDate(new Date());  // "now" only means something when the period runs to today
  // cards: with today in the period, what is out right now by the meal it went out in (+ how many went out today);
  // for a past period, what went out in it
  const mealNum = (m) => m.count;
  const maxMeal = Math.max(1, ...summary.by_meal.map(mealNum));
  const periodWord = !isToday ? "in this period" : hasToday ? "today" : `on ${dayLabel(end)}`;
  const outlets = new Map();
  rows.forEach((r) => {
    const o = outlets.get(r.outlet_id) || { id: r.outlet_id, name: r.outlet_name, city: r.city || "Other", out: 0, total: 0 };
    o.total++; if (r.is_active) o.out++;
    outlets.set(r.outlet_id, o);
  });
  const outletList = [...outlets.values()].sort((a, b) => b.out - a.out || b.total - a.total);
  // cities first; a city's outlets on click (the worst few, the rest on request)
  const cities = new Map();
  outletList.forEach((o) => {
    const c = cities.get(o.city) || { name: o.city, out: 0, outlets: 0 };
    c.out += o.out; c.outlets++; cities.set(o.city, c);
  });
  const cityList = [...cities.values()].sort((a, b) => b.out - a.out || a.name.localeCompare(b.name));
  const maxCity = Math.max(1, ...cityList.map((c) => c.out));
  const cityOutlets = outletList.filter((o) => o.city === stockFilters.city);
  const maxOut = Math.max(1, ...cityOutlets.map((o) => o.out));
  const shownOutlets = stockAllOutlets ? cityOutlets
    : cityOutlets.filter((o, i) => (i < TOP_OUTLETS && o.out) || String(o.id) === String(stockFilters.outlet));

  page.innerHTML = `
    <div class="so-hero">
      <div><span class="so-live"><i></i> Live</span>
        <div class="so-big">${inr.format(summary.active - summary.long_off)}<small> items out of stock right now</small></div>
        <p>across ${summary.outlets_affected} outlet${summary.outlets_affected === 1 ? "" : "s"} · ${inr.format(restored)} back in stock · avg downtime ${downtimeText(summary.avg_downtime) || "—"}${summary.long_off ? ` · <b>${inr.format(summary.long_off)}</b> more off for ${summary.long_off_days}+ days (listed separately)` : ""}</p>
        ${SHOW_STOCK_LOSS ? `<p class="so-lost" title="Estimate: each item's usual sales for the hours it was out, using the outlet's own hour-by-hour order pattern${summary.lost_unpriced ? `. ${summary.lost_unpriced} stock-outs have no sales history, so no ₹` : ""}">
          <b>${rupees(summary.lost_sales)}</b> of sales missed in this period <small>(estimate)</small></p>` : ""}</div>
      ${hasToday ? `<div class="so-now">Now serving<b>${now}</b></div>` : ""}
    </div>

    ${topSellerStrip(summary, periodWord)}

    <div class="so-section"><h3>By mealtime <small data-tip="Items out ${periodWord}, counted under the first meal each went out in. Hover a tile for the sales lost in that meal; click it to filter.">items out ${periodWord}</small></h3>
      <div class="so-meals">${summary.by_meal.map((m) => {
        const meta = MEALS.find((x) => x.name === m.meal);
        const ml = summary.period_loss?.by_meal?.[m.meal];
        return `<button class="so-meal ${stockFilters.meal === m.meal ? "on" : ""} ${hasToday && m.meal === now ? "now" : ""}" data-meal="${m.meal}" style="--tone:${meta.tone}"${ml && ml.high ? ` data-tip="Best-seller sales lost in ${m.meal.toLowerCase()} hours: ${rupeesShort(ml.low)} – ${rupeesShort(ml.high)}"` : ""}>
          ${hasToday && m.meal === now ? '<em>NOW</em>' : ""}<span class="so-meal-name">${m.meal}</span><span class="so-meal-hours">${meta.hours}</span>
          <b>${inr.format(mealNum(m))}</b>
          <span class="so-bar"><i style="width:${(mealNum(m) / maxMeal) * 100}%"></i></span>
</button>`;
      }).join("")}</div>
      ${summary.long_off ? `<button class="so-earlier ${stockFilters.status === "long" ? "on" : ""}" id="sLong"><b>+${inr.format(summary.long_off)}</b> off for ${summary.long_off_days}+ days · may be removed from the menu${summary.long_off_top_sellers?.length ? ` · ${summary.long_off_top_sellers.length} top sellers ▾` : ""}</button>` : ""}
      ${summary.long_off_top_sellers?.length ? `<div class="so-long-top" id="longTop" hidden><b>Top sellers off ${summary.long_off_days}+ days:</b> ${summary.long_off_top_sellers.map((t) => `<span class="so-chip out" data-tip="out at ${plural(t.outlets, "outlet")}, longest ${t.days} days">${esc(t.item_name)} · ${t.days}d</span>`).join("")}<button class="so-link" id="sLongList">See all ${inr.format(summary.long_off)} items</button></div>` : ""}</div>

    ${outletList.length > 1 ? `<div class="so-section">${stockFilters.city
      ? `<h3><button class="so-back" id="sCities">‹ All cities</button> ${esc(stockFilters.city)} <small>items out of stock now · click an outlet to filter</small></h3>`
      : `<h3>Cities <small>items out of stock now · click a city for its outlets</small></h3>`}
      <div class="so-rank">${stockFilters.city ? shownOutlets.map((o) => `
        <button class="so-rank-row ${String(stockFilters.outlet) === String(o.id) ? "on" : ""}" data-outlet="${o.id}" title="${esc(o.name)}">
          <span>${esc(o.name.split(" · ").pop())}</span><span class="so-bar"><i style="width:${(o.out / maxOut) * 100}%"></i></span>
          <b class="${o.out ? "bad" : "ok"}">${o.out}</b></button>`).join("")
        : cityList.map((c) => `
        <button class="so-rank-row" data-city="${esc(c.name)}">
          <span>${esc(c.name)} <small class="muted">${plural(c.outlets, "outlet")}</small></span><span class="so-bar"><i style="width:${(c.out / maxCity) * 100}%"></i></span>
          <b class="${c.out ? "bad" : "ok"}">${inr.format(c.out)}</b></button>`).join("")}</div>
      ${!stockFilters.city ? "" : shownOutlets.length < cityOutlets.length ? `<button class="btn light so-more" id="sAllOutlets">Show all ${cityOutlets.length} outlets</button>`
        : stockAllOutlets && cityOutlets.length > TOP_OUTLETS ? `<button class="btn light so-more" id="sAllOutlets">Show top ${TOP_OUTLETS}</button>` : ""}</div>` : ""}

    <div class="card so-list">
      <div class="toolbar">
        <input id="sq" type="search" placeholder="Search item…" value="${esc(stockFilters.q)}">
        <div class="segmented" id="sStatus">${[["active", `Out now (${inr.format(summary.active - summary.long_off)})`],
          ["best", `Best selling (${inr.format(new Set(rows.filter(bestInPeriod).map((r) => r.item_name)).size)})`, "Best sellers that were out of stock in the dates picked, back now or not. Best sellers: the dishes that make up most of an outlet's sales over the last 30 days"],
          ["new", isToday ? `New ${periodWord}` : "New in period"], ["restored", "Back"], ["long", `Off ${summary.long_off_days}+ days${summary.long_off ? ` (${inr.format(summary.long_off)})` : ""}`]]
          .map(([v, l, tip]) => `<button data-v="${v}"${tip ? ` title="${tip}"` : ""} class="${stockFilters.status === v ? "active" : ""}">${l}</button>`).join("")}</div>
        <button class="btn light" id="sClear" ${stockFilters.meal || stockFilters.outlet || stockFilters.city ? "" : "hidden"}>Clear filters</button>
        <button class="btn blue" id="sExport">Export to Excel</button>
      </div>
      <div id="stockList"></div>
    </div>`;

  page.querySelectorAll("[data-meal]").forEach((b) => b.addEventListener("click", () => {
    stockFilters.meal = stockFilters.meal === b.dataset.meal ? "" : b.dataset.meal;
    if (stockFilters.meal && stockFilters.status !== "best") stockFilters.status = hasToday ? "active" : "new";
    renderStockOuts(page);
  }));
  page.querySelectorAll("[data-outlet]").forEach((b) => b.addEventListener("click", () => {
    stockFilters.outlet = String(stockFilters.outlet) === b.dataset.outlet ? "" : b.dataset.outlet; renderStockOuts(page);
  }));
  page.querySelectorAll("[data-city]").forEach((b) => b.addEventListener("click", () => {
    stockFilters.city = b.dataset.city; stockFilters.outlet = ""; stockAllOutlets = false; renderStockOuts(page);
  }));
  $("#sCities")?.addEventListener("click", () => { stockFilters.city = ""; stockFilters.outlet = ""; renderStockOuts(page); });
  $("#sAllOutlets")?.addEventListener("click", () => { stockAllOutlets = !stockAllOutlets; renderStockOuts(page); });
  $("#sExport").addEventListener("click", () => exportStockOuts($("#sExport")));
  $("#sClear").addEventListener("click", () => {
    stockFilters.meal = ""; stockFilters.outlet = ""; stockFilters.city = "";
    renderStockOuts(page);
  });
  const showLong = () => { stockFilters.status = "long"; stockFilters.meal = ""; renderStockOuts(page); };
  $("#sLongList")?.addEventListener("click", showLong);
  $("#sLong")?.addEventListener("click", () => { const top = $("#longTop"); if (top) top.hidden = !top.hidden; else showLong(); });
  $("#sStatus").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    stockFilters.status = b.dataset.v;
    $("#sStatus .active").classList.remove("active"); b.classList.add("active"); drawStockItems();
  });
  let timer;
  $("#sq").addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => { stockFilters.q = e.target.value; drawStockItems(); }, 200); });
  drawStockItems();
}

// Download what the page is showing (same filters) as an .xlsx
async function exportStockOuts(btn) {
  btn.disabled = true; const label = btn.textContent; btn.textContent = "Preparing…";
  try {
    const url = new URL(`${API}/brands/${state.brandId}/stock-outs/export`, location.origin);
    Object.entries(filterParams({ status: stockFilters.status, mealtime: stockFilters.meal, q: stockFilters.q,
      outlet_id: stockFilters.outlet || state.locationId })).forEach(([k, v]) => { if (v !== "" && v != null) url.searchParams.set(k, v); });
    const res = await apiFetch(url);
    if (!res.ok) throw userError("The file couldn't be made right now. Please try again in a moment.");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await res.blob());
    a.download = stockFilters.status === "best" ? `best-sellers-out-of-stock_${range().start}_to_${range().end}.xlsx` : `stock-outs_${new Date().toISOString().slice(0, 10)}.xlsx`;
    a.click(); URL.revokeObjectURL(a.href);
  } catch (e) { toast(userMessage(e)); }
  btn.disabled = false; btn.textContent = label;
}

// Status tabs. Items off for days have their own tab so they don't drown out today's stock-outs.
const bestInPeriod = (r) => r.best_seller && (!r.is_active || r.in_period);  // what is out now is listed whatever the dates: keep to the dates here
function statusMatch(r) {
  switch (stockFilters.status) {
    case "restored": return !r.is_active;
    case "long": return r.long_off;
    case "active": return r.is_active && !r.long_off;
    case "best": return bestInPeriod(r);
    case "new": return !r.earlier && !r.long_off;
    default: return true;
  }
}

// One line per dish: which outlets it is out at, in which meal, and for how long.
function drawStockItems() {
  const q = stockFilters.q.toLowerCase();
  const rows = stockRows.filter((r) =>
    statusMatch(r) &&
    (!stockFilters.meal || (r.range_meals || []).includes(stockFilters.meal)) &&
    (!stockFilters.outlet || String(r.outlet_id) === String(stockFilters.outlet)) &&
    (!stockFilters.city || r.city === stockFilters.city) &&
    (!q || r.item_name.toLowerCase().includes(q)));
  const byItem = new Map();
  rows.forEach((r) => { byItem.set(r.item_name, [...(byItem.get(r.item_name) || []), r]); });
  const all = [...byItem.entries()].map(([name, list]) => ({
    name, list, category: list[0].category, out: list.filter((r) => r.is_active).length,
    longest: Math.max(0, ...list.map((r) => r.downtime_minutes || 0)),
    lost: SHOW_STOCK_LOSS ? list.reduce((t, r) => t + (r.lost || 0), 0) : 0, priced: SHOW_STOCK_LOSS && list.some((r) => r.lost != null),
  })).sort((a, b) => b.out - a.out || b.lost - a.lost || b.list.length - a.list.length || a.name.localeCompare(b.name));
  const minor = (it) => !it.out && it.longest < MINOR_MINUTES && it.lost < MINOR_RUPEES;
  const best = stockFilters.status === "best";  // asked "which best sellers went out, and how often": every one counts, short ones too
  const hidden = best || stockFilters.q || stockShowMinor ? 0 : all.filter(minor).length;
  const items = hidden ? all.filter((it) => !minor(it)) : all;
  const short = (n) => esc(n.split(" · ").pop());
  const clock = (ts) => (ts ? new Date(ts).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true }) : "—");
  const { start: pStart, end: pEnd } = range();
  const inPeriod = pStart === pEnd ? (pEnd === isoDate(new Date()) ? "today" : `on ${dayLabel(pEnd)}`) : "in period";
  const comesBack = (t) => (t ? esc(t.replace(/^out of stock till\s*/i, "")) : "");
  // one expandable line per dish; the detail lists every episode with exact out / back times
  const detail = (it) => `<table class="so-detail"><thead><tr><th>Outlet</th><th>Meal</th><th>Went out</th><th>Back in</th><th class="num">Out ${inPeriod}</th>${SHOW_STOCK_LOSS ? '<th class="num">Sales missed</th>' : ""}<th>Platform says back</th></tr></thead><tbody>
    ${[...it.list].sort((x, y) => new Date(y.first_detected_at) - new Date(x.first_detected_at)).map((r) => `<tr>
      <td>${short(r.outlet_name)} <small class="muted">${r.platform === "swiggy" ? "Swiggy" : "Zomato"}</small></td><td>${esc(r.mealtime)}</td>
      <td title="${clock(r.first_detected_at)}">${r.earlier ? `<span class="muted">before ${pStart === pEnd ? dayLabel(pStart) : "period"}</span>` : clock(r.first_detected_at)}</td>
      <td>${r.is_active ? '<span class="status pending">still out</span>' : clock(r.restored_at)}</td>
      <td class="num">${r.period_minutes == null ? "—" : `${downtimeText(r.period_minutes) || "0m"}${r.is_active ? " so far" : ""}`}</td>
      ${!SHOW_STOCK_LOSS ? "" : `<td class="num">${r.lost == null ? '<span class="muted" title="No sales history for this item">—</span>' : rupees(r.lost)}</td>`}
      <td class="muted">${comesBack(r.back_at) || "—"}</td></tr>`).join("")}</tbody></table>`;
  const more = hidden ? `<button class="btn light so-minor" id="sMinor">Show ${hidden} minor stock-out${hidden === 1 ? "" : "s"} (back within ${MINOR_MINUTES} min, under ₹${MINOR_RUPEES})</button>` : "";
  $("#stockList").innerHTML = (items.length ? `<div class="so-count muted">${items.length} dish${items.length === 1 ? "" : "es"} · click a dish for exact times</div>` + items.map((it, i) => `
    <div class="so-item" data-i="${i}">
      <div class="so-item-main"><b>${esc(it.name)}</b>${it.list.some((r) => r.best_seller) ? '<span class="so-best" title="A best seller at one or more of these outlets">Best seller</span>' : ""}${it.category ? `<span class="so-cat">${esc(it.category)}</span>` : ""}${best ? `<span class="so-times">out ${plural(it.list.length, "time")} · ${downtimeText(it.list.reduce((t, r) => t + (r.period_minutes || 0), 0)) || "0m"} in total</span>` : ""}</div>
      <div class="so-item-outlets">${it.list.slice(0, 4).map((r) => `<span class="so-chip ${r.is_active ? "out" : "back"}" title="${esc(r.mealtime)} · went out ${clock(r.first_detected_at)}${r.is_active ? "" : ` · back ${clock(r.restored_at)}`}${r.back_at ? ` · ${r.platform === "swiggy" ? "Swiggy" : "Zomato"} says back ${comesBack(r.back_at)}` : ""}">${short(r.outlet_name)}<small>${esc(r.mealtime)} · ${r.platform === "swiggy" ? "Swiggy" : "Zomato"}</small></span>`).join("")}
        ${it.list.length > 4 ? `<span class="so-chip more">+${it.list.length - 4} more</span>` : ""}</div>
      <div class="so-item-lost num">${!SHOW_STOCK_LOSS ? "" : it.priced ? `<b>${rupees(it.lost)}</b><small class="muted">missed</small>` : '<span class="muted" title="No sales history for this item">—</span>'}</div>
      <div class="so-item-state">${it.out ? `<span class="status pending">${it.out} out</span>` : `<span class="status replied">back</span>`}
        <small class="muted">${it.out ? `longest out ${timeAgo(it.list.filter((r) => r.is_active).reduce((a, r) => (new Date(r.first_detected_at) < new Date(a.first_detected_at) ? r : a)).first_detected_at).replace(" ago", "")}` : `down ${downtimeText(it.longest)}`}</small></div>
      <div class="so-item-more" hidden>${detail(it)}</div>
    </div>`).join("") : `<div class="empty-state"><h3>${stockFilters.q ? "No stock-outs match these filters" : stockFilters.status === "new" ? "No new stock-outs in this period" : stockFilters.status === "active" ? "Nothing is out of stock right now" : stockFilters.status === "best" ? "No best-selling dish went out of stock in these dates" : "No stock-outs match these filters"}</h3></div>`) + more;
  $("#sMinor")?.addEventListener("click", () => { stockShowMinor = true; drawStockItems(); });
  $("#stockList").querySelectorAll(".so-item").forEach((row) => row.addEventListener("click", (e) => {
    if (e.target.closest(".so-item-more")) return;  // clicks inside the detail table do not collapse it
    const more = row.querySelector(".so-item-more");
    more.hidden = !more.hidden;
    row.classList.toggle("open", !more.hidden);
  }));
}

// ---------- setup: clients, brands & outlet mapping ----------
// Platform ids are never typed: every Zomato / Swiggy / Google id is picked from the synced catalog.
const PICK_PLATFORMS = [
  { code: "zomato", label: "Zomato" },
  { code: "swiggy", label: "Swiggy" },
  { code: "google", label: "Google" },
];
// Dine-in ids are typed by staff: [field, name, placeholder]
const DINE_IN = [["district", "District ID", "Number from District"], ["dineout", "Dineout ID", "Number from Swiggy Dineout"], ["eazydiner", "EazyDiner link", "Paste the eazydiner.com page link"]];
const setup = { rows: [], deleted: [], filter: "", dirty: false, bulkPlatform: "zomato", bulkSelected: new Map(), pairs: [] };

// Staff: load a brand's past reviews, business reports, payouts and orders. The site queues it; the Windows collector runs it in the background.
function setupBackfill(brandId, brandName) {
  const box = $("#bfStatus"), btn = $("#bfRun"), pick = $("#bfDays");
  if (!box || !btn) return;
  let timer;
  const period = (d) => (d === 30 ? "30 days" : d === 180 ? "6 months" : "3 months");
  const when = (t) => (t ? new Date(t).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "");
  const paint = (r) => {
    if (!r) { box.hidden = true; btn.disabled = false; return; }
    const active = r.status === "queued" || r.status === "running";
    box.hidden = false; box.className = `bf-status ${r.status}`;
    box.innerHTML = r.status === "queued"
      ? `<span class="ld-ring bf-ring"></span><span><b>Waiting to start</b> · last ${period(r.days)}${r.ahead ? ` · ${r.ahead} sync${r.ahead === 1 ? "" : "s"} ahead of it` : ""}<small>Asked by ${esc(r.requested_by)} at ${when(r.requested_at)}. The collector picks it up within a minute when it's free.</small></span>`
      : r.status === "running"
      ? `<span class="ld-ring bf-ring"></span><span><b>Syncing the last ${period(r.days)}…</b><small>${esc(r.progress || "Starting…")} · started ${when(r.started_at)}. You can leave this page; it carries on.</small></span>`
      : r.status === "done"
      ? `<span class="bf-mark">✓</span><span><b>Past data synced</b> · last ${period(r.days)} · ${esc(r.result || "")}<small>Finished ${when(r.finished_at)}, asked by ${esc(r.requested_by)}.</small></span>`
      : `<span class="bf-mark">!</span><span><b>The last sync didn't finish</b> · ${esc(r.result || "")}<small>${esc((r.error || "").split("\n")[0])} · ${when(r.finished_at)}. What was loaded is kept; sync again to load the rest.</small></span>`;
    btn.disabled = active; pick.disabled = active;
  };
  const poll = async () => {
    clearTimeout(timer);
    if (!$("#bfStatus")?.isConnected) return;  // the page changed
    try {
      const d = await api(`/brands/${brandId}/backfill`);
      paint(d.backfill);
      if (d.backfill && (d.backfill.status === "queued" || d.backfill.status === "running")) timer = setTimeout(poll, 15000);
    } catch { /* it tries again next time the page opens */ }
  };
  btn.addEventListener("click", async () => {
    const days = Number(pick.value), n = setup.rows.filter((r) => r.zomato_res_id || r.swiggy_id || r.zomato || r.swiggy).length || setup.rows.length;
    if (!confirm(`Load the last ${period(days)} of reviews, business reports, payouts and order history for ${brandName} (${n} outlet${n === 1 ? "" : "s"})?\n\nIt runs in the background on the collector and can take a while for a big brand. Anything already loaded is kept.`)) return;
    btn.disabled = true;
    try {
      paint((await apiJSON(`/brands/${brandId}/backfill`, "POST", { days })).backfill);
      timer = setTimeout(poll, 15000);
    } catch (e) {
      toast(userMessage(e));
      if (e.status === 409 && e.body?.backfill) { paint(e.body.backfill); timer = setTimeout(poll, 15000); } else btn.disabled = false;
    }
  });
  poll();
}

async function renderSetup(page, { creating = false } = {}) {
  const [industries, clients, data] = await Promise.all([
    api("/industries"), api("/clients"), creating ? null : api(`/brands/${state.brandId}/outlets`),
  ]);
  const brand = creating ? null : state.config.brand;
  const staff = state.me.is_staff;
  const first = creating && !state.brands.length;
  setup.rows = creating ? [] : data.outlets.map((o) => ({ ...o, labels: { ...o.labels }, dineWas: Object.fromEntries(DINE_IN.map(([k]) => [k, o[k] || ""])) }))
    .sort((a, b) => (a.area || "").toLowerCase().localeCompare((b.area || "").toLowerCase()) || (a.city || "").localeCompare(b.city || ""));  // same-area rows sit together
  setup.pairs = [];
  setup.deleted = []; setup.filter = ""; setup.dirty = false; setup.bulkSelected.clear();

  page.innerHTML = `
    <div class="card" style="margin-bottom:16px">
      <div class="card-head">
        <h3>${creating ? "New brand" : "Brand"}</h3>
        ${creating ? (first ? "" : `<button class="btn light" id="cancelNew">Cancel</button>`) : `<button class="btn light" id="newBrand">${icon("plus")} New brand</button>`}
      </div>
      <div class="form-row">
        ${staff
          ? `<label>Client<select id="clientSelect">
              ${clients.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}
              <option value="__new">+ New client…</option></select></label>
            <label id="newClientWrap" hidden>New client name<input id="newClientName" placeholder="Company name"></label>`
          : `<label>Client<input value="${esc(state.me.client?.name || "")}" disabled></label>`}
        <label>Brand name<input id="brandName" value="${creating ? "" : esc(brand.name)}" placeholder="As the client wants it shown"></label>
        <label>Industry<select id="brandIndustryInput">${industries.map((i) => `<option value="${i.code}">${esc(i.name)}</option>`).join("")}</select></label>
        <button class="btn blue" id="saveBrand">${creating ? "Create brand" : "Save brand"}</button>
        ${creating ? "" : `<button class="btn light" id="archiveBrand" title="Hide this brand everywhere. Nothing is deleted.">Archive brand</button>`}
      </div>
    </div>
    ${creating ? "" : `
    <div class="card">
      <div class="card-head">
        <h3>Outlets &amp; platform IDs <span class="muted" id="outletCount"></span></h3>
        <div class="btn-row">
          <input id="outletSearch" type="search" placeholder="Search outlets…">
          <button class="btn light" id="toggleCsv">Bulk upload CSV</button>
          <button class="btn light" id="toggleBulk">${icon("plus")} Add from catalog</button>
          <button class="btn light" id="suggestLinks" title="Find Zomato-only and Swiggy-only rows that are probably the same kitchen">Suggested links</button>
          <button class="btn light" id="mergeRows" title="Combine Zomato-only and Swiggy-only rows that share an area">Merge same-area rows</button>
          <button class="btn light" id="addOutlet">${icon("plus")} Empty row</button>
          ${staff ? `<span class="bf-box"><select id="bfDays" aria-label="How far back" title="How far back to load"><option value="30">Last 30 days</option><option value="90" selected>Last 3 months</option><option value="180">Last 6 months</option></select><button class="btn light" id="bfRun" title="Load this brand's past reviews, business reports and payouts from Zomato and Swiggy">Sync past data</button></span>` : ""}
          <button class="btn blue" id="saveOutlets">Save outlets</button>
        </div>
      </div>
      ${staff ? '<p class="bf-status" id="bfStatus" hidden></p>' : ""}
      <div class="bulk-panel" id="bulkPanel" hidden>
        <div class="btn-row">
          <div class="segmented" id="bulkTabs">${PICK_PLATFORMS.map((p) => `<button data-p="${p.code}" class="${p.code === setup.bulkPlatform ? "active" : ""}">${p.label}</button>`).join("")}</div>
          <input id="bulkSearch" type="search" placeholder="Search unmapped outlets by name, area, city or ID…">
          <button class="btn" id="bulkAdd" disabled>Add selected</button>
        </div>
        <p class="muted" style="margin:0">${staff
          ? `All unassigned IDs from the master tables plus ${esc(brand?.client || "")}'s own are listed; saving assigns picked IDs to ${esc(brand?.client || "")}.`
          : `Only ${esc(brand?.client || "")}'s IDs that aren't used by a store yet are listed.`} Each one becomes a store row; then pick its other platform IDs.</p>
        <div class="bulk-results" id="bulkResults"></div>
      </div>
      <div class="bulk-panel" id="csvPanel" hidden>
        <div class="btn-row">
          <input type="file" id="csvFile" accept=".csv,text/csv">
          <button class="btn light" id="csvTemplate">Download template</button>
          <button class="btn light" id="csvOwnership">Download COCO / FOCO list</button>
          <button class="btn blue" id="csvSave" disabled>Save</button>
        </div>
        <p class="muted" style="margin:0">Columns: <b>store_name, area, city, ownership, zomato_res_id, swiggy_id, google_location_id, district_id, dineout_id, eazydiner_link</b>.
          The last three are the dine-in IDs; a blank there leaves the store as it is.
          A store_name that already exists updates that store. Every row is checked first; nothing is saved unless all rows are valid.
          To only mark COCO / FOCO, upload <b>zomato_res_id, swiggy_id, ownership</b> (coco or foco; blank leaves a store as it is). It covers all of this client's brands.
          To link Swiggy IDs to Zomato stores, upload only <b>zomato_res_id, swiggy_id</b> (or z_rid, s_rid) without store_name or ownership. Rows with problems are skipped.</p>
        <div id="csvResult"></div>
      </div>
      <div class="table-wrap"><table class="setup-table">
        <thead><tr><th>Outlet name</th><th>Area</th><th>City</th><th>Ownership</th>${PICK_PLATFORMS.map((p) => `<th>${platformPill(p.code)}</th>`).join("")}${staff ? "<th>Dine-in</th>" : ""}<th></th></tr></thead>
        <tbody id="outletRows"></tbody>
      </table></div>
    </div>`}`;

  if (staff) $("#clientSelect").value = creating ? (setup.newBrandClientId ?? clients[0]?.id ?? "__new") : brand.client_id;
  if (creating) setup.newBrandClientId = null;
  if (staff) {
    const toggleNew = () => { $("#newClientWrap").hidden = $("#clientSelect").value !== "__new"; };
    $("#clientSelect").addEventListener("change", () => { toggleNew(); if (!$("#newClientWrap").hidden) $("#newClientName").focus(); });
    toggleNew();
  }
  $("#brandIndustryInput").value = creating ? "restaurant" : brand.industry_code;
  $("#saveBrand").addEventListener("click", () => saveBrand(creating));
  $("#archiveBrand")?.addEventListener("click", archiveBrand);
  lockIfViewer(page);
  if (creating) {
    $("#cancelNew")?.addEventListener("click", () => (state.config ? render() : (location.hash = "#/overview")));
    $("#brandName").focus();
    return;
  }
  if (staff) setupBackfill(state.brandId, brand?.name || "this brand");
  $("#toggleCsv").addEventListener("click", () => { $("#csvPanel").hidden = !$("#csvPanel").hidden; });
  if (csvState.result) { $("#csvPanel").hidden = false; renderCsvResult(csvState.result); csvState.result = null; }
  $("#csvTemplate").addEventListener("click", downloadTemplate);
  $("#csvOwnership").addEventListener("click", downloadOwnership);
  $("#csvFile").addEventListener("change", (e) => e.target.files[0] && previewCsv(e.target.files[0]));
  $("#csvSave").addEventListener("click", saveCsv);
  $("#newBrand").addEventListener("click", () => renderSetup(page, { creating: true }));
  $("#outletSearch").addEventListener("input", (e) => { setup.filter = e.target.value.toLowerCase(); renderOutletRows(); });
  $("#addOutlet").addEventListener("click", () => {
    setup.rows.unshift({ outlet_name: "", area: "", city: "", zomato: "", swiggy: "", google: "", labels: {} });
    setup.dirty = true; setup.filter = ""; $("#outletSearch").value = "";
    renderOutletRows(); $("#outletRows input")?.focus();
  });
  $("#saveOutlets").addEventListener("click", () => saveOutlets(false));
  $("#outletRows").addEventListener("input", (e) => {
    const input = e.target.closest("[data-field]"); if (!input) return;
    setup.rows[Number(input.dataset.idx)][input.dataset.field] = input.value; setup.dirty = true;
  });
  $("#outletRows").addEventListener("click", (e) => {
    const rm = e.target.closest("[data-remove]");
    if (rm) {
      const [row] = setup.rows.splice(Number(rm.dataset.remove), 1);
      if (row.id) setup.deleted.push(row.id);
      setup.dirty = true; return renderOutletRows();
    }
    const clear = e.target.closest("[data-clear]");
    if (clear) {
      const row = setup.rows[Number(clear.dataset.idx)];
      if (clear.dataset.clear === "zomato") forgetDistrict(row);
      row[clear.dataset.clear] = ""; delete row.labels[clear.dataset.clear];
      setup.dirty = true; return renderOutletRows();
    }
    const dine = e.target.closest("[data-dine]");
    if (dine) { const row = setup.rows[Number(dine.dataset.dine)]; row.dineOpen = !row.dineOpen; return renderOutletRows(); }
    const same = e.target.closest("[data-same]");
    if (same) { const row = setup.rows[Number(same.dataset.same)]; row.district = row.zomato; setup.dirty = true; return renderOutletRows(); }
    const link = e.target.closest("[data-link]");
    if (link) return linkPair(Number(link.dataset.link));
    const pick = e.target.closest("[data-pick]");
    if (pick) openPicker(pick, Number(pick.dataset.idx), pick.dataset.pick);
  });
  if (!creating) loadLinkPairs();

  // bulk add from catalog
  $("#mergeRows").addEventListener("click", mergeSameArea);
  $("#suggestLinks").addEventListener("click", showLinkSuggestions);
  $("#toggleBulk").addEventListener("click", () => {
    $("#bulkPanel").hidden = !$("#bulkPanel").hidden;
    if (!$("#bulkPanel").hidden) { loadBulk(); $("#bulkSearch").focus(); }
  });
  $("#bulkTabs").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    $("#bulkTabs .active").classList.remove("active"); b.classList.add("active");
    setup.bulkPlatform = b.dataset.p; setup.bulkSelected.clear(); loadBulk();
  });
  let t;
  $("#bulkSearch").addEventListener("input", () => { clearTimeout(t); t = setTimeout(loadBulk, 250); });
  $("#bulkResults").addEventListener("scroll", (e) => {
    const el = e.target;
    if (el.scrollTop + el.clientHeight >= el.scrollHeight - 80 && !bulkList.exhausted) loadBulk(false);
  });
  $("#bulkResults").addEventListener("change", async (e) => {
    const cb = e.target.closest("input[type=checkbox]"); if (!cb) return;
    if (cb.id === "bulkSelectAll") {
      const on = cb.checked;
      if (on) await loadAllBulk();
      bulkList.rows.forEach((r) => { if (on) setup.bulkSelected.set(r.id, r); else setup.bulkSelected.delete(r.id); });
      $("#bulkResults").querySelectorAll("input[data-item]").forEach((box) => { box.checked = on; });
      $("#bulkSelectAll").checked = on;
    } else {
      const item = JSON.parse(cb.dataset.item);
      if (cb.checked) setup.bulkSelected.set(item.id, item); else setup.bulkSelected.delete(item.id);
      const all = $("#bulkSelectAll");
      if (all) all.checked = [...$("#bulkResults").querySelectorAll("input[data-item]")].every((b) => b.checked);
    }
    $("#bulkAdd").disabled = !setup.bulkSelected.size;
    $("#bulkAdd").textContent = setup.bulkSelected.size ? `Add ${setup.bulkSelected.size} selected` : "Add selected";
  });
  $("#bulkAdd").addEventListener("click", () => {
    const p = setup.bulkPlatform;
    setup.bulkSelected.forEach((item) => {
      setup.rows.unshift({ outlet_name: item.name, area: item.area || "", city: item.city || "",
        zomato: "", swiggy: "", google: "", [p]: item.id, labels: { [p]: catalogLabel(item) } });
    });
    toast(`${setup.bulkSelected.size} outlet(s) added. Pick their other IDs, then Save outlets.`);
    setup.bulkSelected.clear(); setup.dirty = true; $("#bulkPanel").hidden = true; renderOutletRows();
  });
  renderOutletRows();
  if (!creating && brand) { renderGoogleCard(page, brand.client_id); renderInstagramCard(page, brand.client_id); }
}

// "Connect with Google": the client links their own Business Profile; no manager invite needed.
async function renderGoogleCard(page, clientId) {
  let info;
  try { info = await api(`/clients/${clientId}/google`); } catch { return; }
  const canEdit = Boolean(state.me.can_edit);
  const card = document.createElement("div");
  card.className = "card google-card";
  card.style.marginBottom = "16px";
  card.innerHTML = `
    <div class="card-head"><h3><img class="pill-icon" src="assets/google.png" alt=""> Google Business Profile</h3></div>
    <p class="muted" style="margin:0 0 12px">Connect the Google account that manages your listings. We then pull reviews, profile views, calls and listing health into this dashboard. We only post a reply to a review when you click Send to Google, and we never change anything else.</p>
    ${info.connections.length ? info.connections.map((c) => `<div class="g-conn">
        <span class="g-email"><b>${esc(c.email)}</b><small class="muted">connected ${timeAgo(c.connected_at)}</small></span>
        <span class="status ${c.status === "connected" ? "replied" : "pending"}">${c.status === "connected" ? "connected" : "needs reconnecting"}</span>
        ${canEdit && c.status === "connected" ? `<button class="btn light" data-gsync="${c.id}">Sync locations</button>` : ""}
        ${canEdit ? `<button class="btn light" data-disconnect="${c.id}">Disconnect</button>` : ""}</div>`).join("") : ""}
    ${canEdit ? `<button class="google-btn" id="googleConnect" ${info.configured ? "" : "disabled"}>
        <img src="assets/google.png" alt=""> ${info.connections.length ? "Connect another Google account" : "Connect with Google"}</button>
      ${info.configured ? "" : `<p class="muted" style="margin:8px 0 0">Not set up yet: ask Codeonto to add the Google keys.</p>`}` : ""}`;
  page.firstElementChild.insertAdjacentElement("afterend", card);
  $("#googleConnect")?.addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    try { location.href = (await api("/google/connect", { client_id: clientId })).url; }
    catch (err) { toast(userMessage(err)); e.currentTarget.disabled = false; }
  });
  card.querySelectorAll("[data-gsync]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true; b.textContent = "Syncing…";
    try {
      await api(`/google/connections/${b.dataset.gsync}/sync`, {}, { method: "POST" });
      toast("Fetching this account's Google locations. They'll appear in the Google list in a minute.");
      setTimeout(() => render(), 45000);
    } catch (err) { toast(userMessage(err)); b.disabled = false; b.textContent = "Sync locations"; }
  }));
  card.querySelectorAll("[data-disconnect]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Disconnect this Google account? Reviews and numbers already saved stay, but new ones stop arriving.")) return;
    try { await api(`/google/connections/${b.dataset.disconnect}`, {}, { method: "DELETE" }); toast("Google disconnected"); render(); }
    catch (err) { toast(userMessage(err)); }
  }));
}

// Instagram listening: connect the outlets' Business accounts, then see who tagged them and what people comment
async function renderInstagramCard(page, clientId) {
  let info;
  try { info = await api(`/clients/${clientId}/instagram`); } catch { return; }
  const canEdit = Boolean(state.me.can_edit);
  const card = document.createElement("div");
  card.className = "card";
  card.style.marginBottom = "16px";
  card.innerHTML = `
    <div class="card-head"><h3>Instagram</h3></div>
    <p class="muted" style="margin:0 0 12px">Connect your Instagram Business account (linked to a Facebook Page). We then show posts that tag you, your own posts and the comments on them. We never post or change anything.</p>
    ${info.connections.map((c) => `<div class="g-conn">
        <span class="g-email"><b>@${esc(c.username || "account")}</b><small class="muted">${c.followers != null ? `${esc(c.followers)} followers · ` : ""}${c.synced_at ? `synced ${timeAgo(c.synced_at)}` : "not synced yet"}</small></span>
        <span class="status ${c.status === "connected" ? "replied" : "pending"}" title="${esc(c.error || "")}">${c.status === "connected" ? "connected" : "needs attention"}</span>
        ${canEdit ? `<button class="btn light" data-igsync="${c.id}">Sync now</button><button class="btn light" data-igoff="${c.id}">Disconnect</button>` : ""}</div>`).join("")}
    ${canEdit ? `<button class="btn blue" id="igConnect" ${info.configured ? "" : "disabled"}>${info.connections.length ? "Connect another account" : "Connect Instagram"}</button>
      ${info.configured ? "" : `<p class="muted" style="margin:8px 0 0">Not set up yet: ask Codeonto to add the Meta keys.</p>`}` : ""}
    ${info.connections.length ? `<form id="igSearch" class="comp-search" style="margin-top:14px"><select name="type"><option value="hashtag">Hashtag</option><option value="username">Competitor username</option></select>
      <input name="q" placeholder="e.g. ramen, or a restaurant's Instagram name"><button class="btn blue">Search Instagram</button></form><div id="igResults"></div>` : ""}
    <div id="igFeed"></div>`;
  const after = $(".google-card") || page.firstElementChild;
  after.insertAdjacentElement("afterend", card);
  $("#igConnect")?.addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    try { location.href = (await api("/instagram/connect", { client_id: clientId })).url; }
    catch (err) { toast(userMessage(err)); e.currentTarget.disabled = false; }
  });
  card.querySelectorAll("[data-igsync]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true; b.textContent = "Syncing…";
    try { const r = await api(`/instagram/connections/${b.dataset.igsync}/sync`, {}, { method: "POST" }); toast(`${r.new} new item${r.new === 1 ? "" : "s"}`); render(); }
    catch (err) { toast(userMessage(err)); b.disabled = false; b.textContent = "Sync now"; }
  }));
  card.querySelectorAll("[data-igoff]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Disconnect this Instagram account? What we already saved stays.")) return;
    try { await api(`/instagram/connections/${b.dataset.igoff}`, {}, { method: "DELETE" }); toast("Instagram disconnected"); render(); }
    catch (err) { toast(userMessage(err)); }
  }));
  $("#igSearch")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget, out = $("#igResults");
    out.innerHTML = `<small class="muted">Searching…</small>`;
    try { out.innerHTML = igResults(await api(`/clients/${clientId}/instagram/search`, {}, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ type: f.type.value, q: f.q.value }) })); }
    catch (err) { out.innerHTML = `<small class="muted">${esc(userMessage(err))}</small>`; }
  });
  if (info.connections.length) loadInstagramFeed(clientId, "tag");
}

function igRows(list) {
  return list.length ? `<table class="tbl"><thead><tr><th>Who</th><th>What</th><th>Likes</th><th>Comments</th><th>When</th></tr></thead><tbody>${list.map((p) => `<tr>
    <td>${p.username ? `@${esc(p.username)}` : ""}</td><td><small>${esc((p.text || "").slice(0, 160))}</small> ${p.permalink ? `<a href="${esc(p.permalink)}" target="_blank" rel="noopener">open</a>` : ""}</td>
    <td>${esc(p.likes)}</td><td>${esc(p.comments)}</td><td><small class="muted">${p.posted_at ? timeAgo(p.posted_at) : ""}</small></td></tr>`).join("")}</tbody></table>` : `<p class="muted">No posts.</p>`;
}

function igResults(d) {
  if (d.type === "hashtag") return d.detail ? `<p class="muted">${esc(d.detail)}</p>` : `<h4 style="margin:14px 0 6px">Top posts for #${esc(d.q)}</h4>${igRows(d.top)}<h4 style="margin:14px 0 6px">Recent posts</h4>${igRows(d.recent)}`;
  const p = d.profile || {};
  return `<div style="margin:14px 0 6px"><b>@${esc(p.username)}</b> ${p.name ? `· ${esc(p.name)}` : ""}<br><small class="muted">${esc(p.followers_count ?? "?")} followers · ${esc(p.media_count ?? "?")} posts · avg ${esc(d.avg_likes)} likes and ${esc(d.avg_comments)} comments on the last ${d.posts.length}</small></div>${igRows(d.posts)}`;
}

async function loadInstagramFeed(clientId, kind) {
  const box = $("#igFeed");
  if (!box) return;
  const tabs = [["tag", "Tagged you"], ["comment", "Comments"], ["own", "Your posts"]];
  const d = await api(`/clients/${clientId}/instagram/feed`, { kind });
  box.innerHTML = `<div class="tabs" style="margin:14px 0 8px">${tabs.map(([k, l]) => `<button class="${k === kind ? "active" : ""}" data-igtab="${k}">${l}</button>`).join("")}</div>
    ${d.posts.length ? `<table class="tbl"><thead><tr><th>Who</th><th>What</th><th>Likes</th><th>When</th></tr></thead><tbody>${d.posts.map((p) => `<tr>
      <td>@${esc(p.username || p.account)}</td><td><small>${esc((p.text || "").slice(0, 160))}</small> ${p.permalink ? `<a href="${esc(p.permalink)}" target="_blank" rel="noopener">open</a>` : ""}</td>
      <td>${esc(p.likes)}</td><td><small class="muted">${p.posted_at ? timeAgo(p.posted_at) : ""}</small></td></tr>`).join("")}</tbody></table>`
      : `<p class="muted">Nothing yet. Press "Sync now" to read from Instagram.</p>`}`;
  box.querySelectorAll("[data-igtab]").forEach((b) => b.addEventListener("click", () => loadInstagramFeed(clientId, b.dataset.igtab)));
}

function instagramReturnNotice() {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  if (!q.get("instagram")) return;
  toast(q.get("instagram") === "connected" ? "Instagram connected. Press Sync now to read it." : `Instagram connection failed: ${q.get("reason") || "try again"}`);
  history.replaceState(null, "", "#/setup");
}
setTimeout(instagramReturnNotice, 800);

function catalogLabel(item) {
  return `${item.name} · ${item.area || item.city || ""} (${item.id})`;
}

const pickerBoost = () => ($("#brandName")?.value || state.config?.brand?.name || "").trim();

// A merged row's dine-in ids come along with it
function carryDineIn(keep, drop) { DINE_IN.forEach(([k]) => { keep[k] ||= drop[k]; }); }
// The District id is the outlet's Zomato id marked as dining, so it goes when that id leaves the row
function forgetDistrict(row) { if (row.district && row.district === row.zomato) { row.district = ""; if (row.dineWas) row.dineWas.district = ""; } }

// Move an id out of whichever other row holds it; a row left with no ids is removed.
function takeId(row, platform, id) {
  const other = setup.rows.find((r) => r !== row && r[platform] === id);
  if (!other) return;
  if (platform === "zomato") forgetDistrict(other);
  other[platform] = ""; delete other.labels[platform];
  if (!PICK_PLATFORMS.some((p) => other[p.code]) && !DINE_IN.some(([k]) => other[k])) {
    setup.rows.splice(setup.rows.indexOf(other), 1);
    if (other.id) setup.deleted.push(other.id);
  }
}

const normArea = (r) => (r.area || r.outlet_name || "").toLowerCase().replace(/[^a-z0-9 ]+/g, " ").replace(/\s+/g, " ").trim();

// Combine rows that hold different platforms' ids for the same area into one store.
// Zomato-only and Swiggy-only rows that are probably one kitchen (names differ between platforms): nothing links until
// someone ticks it and saves; saving moves the Swiggy row's whole history onto the kept row.
async function showLinkSuggestions() {
  if (setup.dirty && !confirm("Save or discard your unsaved outlet changes first? Suggestions are based on the saved outlets.")) return;
  let d;
  try { d = await api(`/brands/${state.brandId}/outlets/link-suggestions`); } catch (e) { toast(userMessage(e)); return; }
  document.querySelector(".link-modal")?.remove();
  const m = document.createElement("div");
  m.className = "link-modal";
  m.innerHTML = `<div class="card link-box">
    <div class="card-head"><h3>Suggested links · ${plural(d.pairs.length, "pair")}</h3><button class="btn light" data-close>Close</button></div>
    <p class="muted" style="margin-top:0">${inr.format(d.zomato_only)} Zomato-only and ${inr.format(d.swiggy_only)} Swiggy-only rows. Tick the pairs that are the same kitchen; confident ones are ticked for you.
      Linking puts both IDs on one row and moves the Swiggy row's reviews, payouts, uptime and the rest onto it. Nothing changes until you save outlets.</p>
    ${d.pairs.length ? `<div class="table-wrap"><table class="ov-table"><thead><tr><th><input type="checkbox" id="linkAll"></th><th>Zomato</th><th>Swiggy</th><th class="num">Match</th></tr></thead><tbody>
      ${d.pairs.map((p, i) => `<tr><td><input type="checkbox" data-pair="${i}" ${p.sure ? "checked" : ""}></td>
        <td><b>${esc(p.zomato.area || p.zomato.outlet_name)}</b><br><span class="muted">${esc(p.zomato.city || "")} · ${esc(p.zomato.zomato_id)}</span></td>
        <td><b>${esc(p.swiggy.area || p.swiggy.outlet_name)}</b><br><span class="muted">${esc(p.swiggy.city || "")} · ${esc(p.swiggy.swiggy_id)}</span></td>
        <td class="num">${Math.round(p.score * 100)}%${p.sure ? "" : '<br><span class="muted">check</span>'}</td></tr>`).join("")}</tbody></table></div>
      <div class="btn-row" style="margin-top:12px"><button class="btn blue" id="linkApply">Link selected</button></div>`
      : '<p class="muted">No likely pairs found. Link the rest by picking the other platform\'s ID on a row.</p>'}
  </div>`;
  document.body.appendChild(m);
  m.addEventListener("click", (e) => { if (e.target === m || e.target.closest("[data-close]")) m.remove(); });
  m.querySelector("#linkAll")?.addEventListener("change", (e) => m.querySelectorAll("[data-pair]").forEach((c) => { c.checked = e.target.checked; }));
  m.querySelector("#linkApply")?.addEventListener("click", () => {
    let linked = 0;
    m.querySelectorAll("[data-pair]:checked").forEach((c) => {
      const p = d.pairs[Number(c.dataset.pair)];
      const keep = setup.rows.find((r) => r.id === p.zomato.id), drop = setup.rows.find((r) => r.id === p.swiggy.id);
      if (!keep || !drop || keep.swiggy) return;
      keep.swiggy = drop.swiggy; keep.labels.swiggy = drop.labels.swiggy; keep.ownership ||= drop.ownership; carryDineIn(keep, drop);
      setup.rows.splice(setup.rows.indexOf(drop), 1);
      setup.deleted.push(drop.id);
      linked++;
    });
    m.remove();
    if (linked) { setup.dirty = true; renderOutletRows(); toast(`${plural(linked, "pair")} linked. Click Save outlets to keep it.`); }
  });
}

function mergeSameArea() {
  let merged = 0, unsure = 0;
  const groups = new Map();
  setup.rows.forEach((r) => { const k = normArea(r); if (k) groups.set(k, [...(groups.get(k) || []), r]); });
  groups.forEach((rows) => {
    if (rows.length < 2) return;
    const base = rows[0];
    for (const r of rows.slice(1)) {
      const clash = PICK_PLATFORMS.some((p) => base[p.code] && r[p.code]);
      if (clash) { unsure++; continue; }
      PICK_PLATFORMS.forEach((p) => { if (r[p.code]) { base[p.code] = r[p.code]; base.labels[p.code] = r.labels[p.code]; } });
      base.ownership ||= r.ownership; carryDineIn(base, r);
      setup.rows.splice(setup.rows.indexOf(r), 1);
      if (r.id) setup.deleted.push(r.id);
      merged++;
    }
  });
  if (merged) setup.dirty = true;
  renderOutletRows();
  toast(`${merged} row(s) merged${unsure ? `, ${unsure} left alone (same area but both already have the same platform)` : ""}`);
}

function pickedIds(platform) {
  return new Set(setup.rows.map((r) => r[platform]).filter(Boolean));
}

function syncBulkButton() {
  $("#bulkAdd").disabled = !setup.bulkSelected.size;
  $("#bulkAdd").textContent = setup.bulkSelected.size ? `Add ${setup.bulkSelected.size} selected` : "Add selected";
}

const bulkList = { rows: [], total: 0, loading: false, offset: 0, exhausted: false };

function bulkItemHtml(r) {
  return `<label class="bulk-item"><input type="checkbox" data-item='${esc(JSON.stringify(r))}' ${setup.bulkSelected.has(r.id) ? "checked" : ""}>
      <span><b>${esc(r.name)}</b> <span class="muted">${esc([r.area, r.city].filter(Boolean).join(", "))}</span></span>
      <code>${esc(r.id)}</code></label>`;
}

function bulkHeaderHtml() {
  const all = bulkList.rows.length && bulkList.rows.every((r) => setup.bulkSelected.has(r.id));
  return `<label class="bulk-item"><input type="checkbox" id="bulkSelectAll" ${all ? "checked" : ""}>
      <span><b>Select all ${bulkList.total}</b></span></label>`;
}

// Loads the next page of unmapped outlets (reset = start over); the list keeps loading as you scroll.
async function loadBulk(reset = true, pageSize = 100) {
  if (bulkList.loading) return;
  bulkList.loading = true;
  const p = setup.bulkPlatform;
  try {
    if (reset) { bulkList.rows = []; bulkList.offset = 0; }
    const taken = pickedIds(p);
    const res = await api(`/catalog/${p}`, { brand_id: state.brandId, q: $("#bulkSearch").value.trim(), unmapped: 1,
      limit: pageSize, offset: bulkList.offset });
    bulkList.offset += res.results.length;
    const fresh = res.results.filter((r) => !taken.has(r.id));
    bulkList.total = res.total;
    bulkList.rows.push(...fresh);
    bulkList.exhausted = res.results.length < pageSize;
    $("#bulkResults").innerHTML = bulkList.rows.length
      ? bulkHeaderHtml() + bulkList.rows.map(bulkItemHtml).join("")
      : `<p class="muted">No unmapped ${p} outlets match.</p>`;
  } finally { bulkList.loading = false; }
  syncBulkButton();
}

// Fetch everything that is still unloaded (used by Select all)
async function loadAllBulk() {
  while (!bulkList.exhausted && bulkList.offset < bulkList.total) await loadBulk(false, 500);
}

// the likeliest same-kitchen row on the other platform, offered right in the empty cell (one click links them)
function suggestionFor(r, platform) {
  if (!r.id || (platform !== "zomato" && platform !== "swiggy")) return "";
  const other = platform === "swiggy" ? "swiggy" : "zomato", mine = platform === "swiggy" ? "zomato" : "swiggy";
  const idx = setup.pairs.findIndex((p) => p[mine].id === r.id);
  if (idx < 0) return "";
  const o = setup.pairs[idx][other];
  return `<button class="pick-btn suggest-link" data-link="${idx}" title="${esc(`${o.outlet_name} · ${o.area || ""} · ${o.city || ""} (${o[other + "_id"]}). Click to link, then Save outlets.`)}">&#8596; ${esc(o.area || o.outlet_name)} · ${esc(o[other + "_id"])}<small>${Math.round(setup.pairs[idx].score * 100)}%${setup.pairs[idx].sure ? "" : " check"}</small></button>`;
}

async function loadLinkPairs() {
  try { setup.pairs = (await api(`/brands/${state.brandId}/outlets/link-suggestions`)).pairs || []; } catch { setup.pairs = []; }
  renderOutletRows();
}

function linkPair(idx) {
  const p = setup.pairs[idx];
  const keep = setup.rows.find((r) => r.id === p.zomato.id), drop = setup.rows.find((r) => r.id === p.swiggy.id);
  if (!keep || !drop || keep.swiggy) return;
  keep.swiggy = drop.swiggy; keep.labels.swiggy = drop.labels.swiggy; keep.ownership ||= drop.ownership; carryDineIn(keep, drop);
  setup.rows.splice(setup.rows.indexOf(drop), 1);
  setup.deleted.push(drop.id);
  setup.pairs.splice(idx, 1);
  setup.dirty = true;
  renderOutletRows();
  toast("Linked. Click Save outlets to keep it.");
}

function renderOutletRows() {
  const match = (r) => !setup.filter || [r.outlet_name, r.area, r.city, r.zomato, r.swiggy, r.google, r.district, r.dineout, r.eazydiner]
    .some((v) => (v || "").toLowerCase().includes(setup.filter));
  const visible = setup.rows.map((r, i) => [r, i]).filter(([r]) => match(r));
  $("#outletCount").textContent = `· ${setup.rows.length}${setup.deleted.length ? ` (${setup.deleted.length} to delete)` : ""}`;
  const cell = (r, i, p) => r[p]
    ? `<div class="id-chip" title="${esc(r.labels[p] || r[p])}"><button class="chip-pick" data-pick="${p}" data-idx="${i}">${esc(r[p])}</button><button class="chip-x" data-clear="${p}" data-idx="${i}" title="Unmap">×</button></div>`
    : `${suggestionFor(r, p)}<button class="pick-btn" data-pick="${p}" data-idx="${i}">+ Pick</button>`;
  const staff = state.me.is_staff, wide = staff ? 9 : 8;
  const dineCell = (r, i) => { const n = DINE_IN.filter(([k]) => r[k]).length;
    return `<td><button class="pick-btn ${n ? "has" : ""}" data-dine="${i}" aria-expanded="${Boolean(r.dineOpen)}">${n ? `${n} of 3` : "+ Add"} ${r.dineOpen ? "▴" : "▾"}</button></td>`; };
  const dineRow = (r, i) => `<tr class="dine-row"><td colspan="${wide}"><div class="dine-ids">${DINE_IN.map(([k, name, hint]) => `<label>${name}<input data-idx="${i}" data-field="${k}" value="${esc(r[k] || "")}" placeholder="${hint}">${
      k === "district" && r.zomato && !r.district ? `<button type="button" class="linkish" data-same="${i}">Same as Zomato ID (${esc(r.zomato)})</button>` : ""}</label>`).join("")}</div></td></tr>`;
  $("#outletRows").innerHTML = visible.length ? visible.map(([r, i]) => `<tr>
      <td><input data-idx="${i}" data-field="outlet_name" value="${esc(r.outlet_name)}" placeholder="e.g. Sector 29"></td>
      <td><input data-idx="${i}" data-field="area" value="${esc(r.area)}" placeholder="Area"></td>
      <td><input data-idx="${i}" data-field="city" value="${esc(r.city)}" placeholder="City"></td>
      <td><select data-idx="${i}" data-field="ownership" aria-label="Ownership"><option value="">Not set</option>${OWNERSHIP.map(([code, short]) => `<option value="${code}" ${r.ownership === code ? "selected" : ""}>${short}</option>`).join("")}</select></td>
      ${PICK_PLATFORMS.map((p) => `<td>${cell(r, i, p.code)}</td>`).join("")}
      ${staff ? dineCell(r, i) : ""}
      <td><button class="icon-del" data-remove="${i}" title="Remove outlet">${icon("trash")}</button></td>
    </tr>${staff && r.dineOpen ? dineRow(r, i) : ""}`).join("")
    : `<tr><td colspan="${wide}" class="muted" style="text-align:center;padding:24px">${setup.rows.length ? "No outlets match your search" : "No outlets yet. Use Add from catalog."}</td></tr>`;
}

// One floating picker for all platform cells
function openPicker(anchor, idx, platform) {
  closePicker();
  const row = setup.rows[idx];
  const pop = document.createElement("div");
  pop.className = "picker"; pop.id = "picker";
  pop.innerHTML = `
    <input type="search" placeholder="Search ${platform} by name, area, city or ID…" value="${esc(row.area || row.outlet_name || "")}">
    <label class="muted picker-opt"><input type="checkbox" id="pickAll"> include IDs already mapped (to move them)</label>
    <div class="picker-results"><p class="muted">Searching…</p></div>`;
  document.body.appendChild(pop);
  const r = anchor.getBoundingClientRect();
  pop.style.top = `${Math.min(window.innerHeight - 360, r.bottom + 4) + window.scrollY}px`;
  pop.style.left = `${Math.max(8, Math.min(window.innerWidth - 400, r.left)) + window.scrollX}px`;
  const input = pop.querySelector("input[type=search]");
  const load = async () => {
    const res = await api(`/catalog/${platform}`, { brand_id: state.brandId, q: input.value.trim(), unmapped: $("#pickAll").checked ? "" : 1, limit: 30, boost: pickerBoost() });
    const taken = pickedIds(platform);
    pop.querySelector(".picker-results").innerHTML = res.results.length ? res.results.map((it) => {
      const other = setup.rows.find((r) => r !== row && r[platform] === it.id);
      const usedHere = Boolean(other);
      return `<button class="picker-item" data-item='${esc(JSON.stringify(it))}'>
        <span><b>${esc(it.name)}</b> <span class="muted">${esc([it.area, it.city].filter(Boolean).join(", "))}</span>
        ${it.mapped_to ? `<br><small class="warn">mapped to ${esc(it.mapped_to)}</small>` : ""}${usedHere ? `<br><small class="warn">in your list as “${esc(other.outlet_name || "unnamed")}”; picking it merges that row into this one</small>` : ""}
        ${it.is_active ? "" : `<br><small class="warn">inactive</small>`}</span><code>${esc(it.id)}</code></button>`;
    }).join("") : `<p class="muted">No matches.</p>`;
  };
  let t;
  input.addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 250); });
  pop.querySelector("#pickAll").addEventListener("change", load);
  pop.addEventListener("click", (e) => {
    const b = e.target.closest(".picker-item"); if (!b) return;
    const it = JSON.parse(b.dataset.item);
    takeId(row, platform, it.id);
    if (platform === "zomato") forgetDistrict(row);
    row[platform] = it.id; row.labels[platform] = catalogLabel(it);
    if (!row.outlet_name) row.outlet_name = it.name;
    if (!row.area && it.area) row.area = it.area;
    if (!row.city && it.city) row.city = it.city;
    setup.dirty = true; closePicker(); renderOutletRows();
  });
  setTimeout(() => document.addEventListener("mousedown", outsidePicker), 0);
  input.focus(); input.select(); load();
}
function outsidePicker(e) { if (!e.target.closest("#picker")) closePicker(); }
function closePicker() { $("#picker")?.remove(); document.removeEventListener("mousedown", outsidePicker); }

async function saveBrand(creating) {
  const name = $("#brandName").value.trim();
  if (!name) return toast("Enter a brand name");
  let clientId = state.me.is_staff ? $("#clientSelect").value : state.me.client?.id;
  const btn = $("#saveBrand"); btn.disabled = true;
  try {
    if (clientId === "__new") {
      const clientName = $("#newClientName").value;
      if (!clientName.trim()) { btn.disabled = false; $("#newClientName").focus(); return toast("Enter the new client's name"); }
      clientId = (await apiJSON("/staff/clients", "POST", { name: clientName.trim() })).id;
    }
    const body = { name, industry_code: $("#brandIndustryInput").value, client_id: Number(clientId) };
    const id = creating
      ? (await apiJSON("/brands", "POST", body)).id
      : (await apiJSON(`/brands/${state.brandId}`, "PATCH", body), state.brandId);
    await loadBrandList();
    $("#brandSelect").value = id;
    toast(creating ? "Brand created. Now add its outlets." : "Brand saved");
    await loadBrand(id);
  } catch (e) { toast(userMessage(e)); }
  btn.disabled = false;
}

async function archiveBrand() {
  const b = state.brands.find((x) => x.id === state.brandId);
  if (!b || !confirm(`Archive "${b.name}"? It disappears from the dashboard for everyone. Nothing is deleted.`)) return;
  try {
    await apiJSON(`/brands/${b.id}`, "PATCH", { is_active: false });
    toast("Brand archived");
    await loadBrandList();
    if (!state.brands.length) { state.config = null; return render(); }
    $("#brandSelect").value = state.brands[0].id;
    await loadBrand(state.brands[0].id);
  } catch (e) { toast(userMessage(e)); }
}

async function saveOutlets(moveConflicts) {
  const btn = $("#saveOutlets"); btn.disabled = true;
  const payload = {
    outlets: setup.rows.map((r) => ({
      id: r.id, outlet_name: r.outlet_name, area: r.area, city: r.city, ownership: r.ownership || "",
      ...Object.fromEntries(PICK_PLATFORMS.map((p) => [p.code, r[p.code] || ""])),
      ...Object.fromEntries(DINE_IN.map(([k]) => [k, (r[k] || "").trim()]).filter(([k, v]) => v !== (r.dineWas?.[k] || ""))),  // only what changed
    })),
    delete_ids: setup.deleted,
    move_conflicts: moveConflicts,
  };
  try {
    const res = await apiFetch(`${API}/brands/${state.brandId}/outlets`, {
      method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(payload),
    });
    const body = await res.json().catch(() => ({}));
    if (res.status === 409 && body.conflicts) {
      const list = body.conflicts.map((c) => `• ${c.platform} ${c.id} → currently on "${c.mapped_to}"`).join("\n");
      btn.disabled = false;
      if (confirm(`These IDs are already used in another store of this client:\n\n${list}\n\nMove them to this store? All their history (reviews, payouts, uptime, stock-outs, metrics) moves too.`)) return saveOutlets(true);
      return;
    }
    if (!res.ok) throw userError(friendlyStatus(res.status, body), { status: res.status, body });
    toast(`Saved ${body.saved} outlet${body.saved === 1 ? "" : "s"}${body.deleted ? `, deleted ${body.deleted}` : ""}`);
    setup.dirty = false;
    await loadBrand(state.brandId);
  } catch (e) { toast(userMessage(e)); }
  btn.disabled = false;
}

async function apiJSON(path, method, body) {
  return api(path, {}, { method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
}

window.addEventListener("beforeunload", (e) => {
  if (currentRoute() === "setup" && setup.dirty) { e.preventDefault(); e.returnValue = ""; }
});

function renderNoData(page) {
  const platforms = state.config.connected_platforms.map((p) => p.name).join(" + ") || "no platforms";
  page.innerHTML = `<div class="card empty-state">${icon("store_uptime")}
    <h3>No data synced yet</h3>
    <p>${esc(state.config.brand.name)} has ${state.locations.length} outlets linked on ${esc(platforms)}.<br>
    Numbers appear here once reviews, orders and metrics are synced for this period.</p></div>`;
}

// ---------- competition: each outlet's Google rating against the nearby places it chose to compare with ----------
const km = (m) => (m == null ? "—" : m < 1000 ? `${m} m` : `${(m / 1000).toFixed(1)} km`);
const gRating = (p) => (p?.rating != null ? `${p.rating.toFixed(1)} ★` : '<span class="muted">—</span>');
const delta = (v, digits = 0, suffix = "") => (v == null || v === 0 ? '<span class="muted">—</span>'
  : `<span class="chip ${v > 0 ? "up" : "down"}">${v > 0 ? "▲" : "▼"} ${Math.abs(v).toFixed(digits)}${suffix}</span>`);

const SERVICE_LABELS = { delivery: "Delivery", dineIn: "Dine-in", takeout: "Takeaway", reservable: "Reservations", servesVegetarianFood: "Veg options" };
const clock = (m) => { if (m == null) return ""; const h = Math.floor(m / 60) % 24, mm = m % 60;
  return `${h % 12 || 12}${mm ? `:${String(mm).padStart(2, "0")}` : ""} ${h < 12 ? "AM" : "PM"}`; };
const todayHours = (t) => (!t ? '<span class="muted">—</span>' : t.open == null ? '<span class="muted">Closed today</span>'
  : t.open === 0 && t.close === 1440 ? "24 hours" : `${clock(t.open)} – ${clock(t.close)}`);
const services = (sv) => Object.entries(SERVICE_LABELS).filter(([k]) => sv?.[k]).map(([, l]) => `<span class="comp-svc">${l}</span>`).join("") || '<span class="muted">—</span>';

// Google Maps JavaScript API, loaded once on first use
let mapsReady;
function loadMaps(key) {
  mapsReady ||= new Promise((resolve, reject) => {
    window.__mapsInit = resolve;
    const tag = document.createElement("script");
    tag.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&callback=__mapsInit`;
    tag.async = true;
    tag.onerror = () => { mapsReady = null; reject(userError("The map couldn't be loaded. Please try again in a moment.")); };
    document.head.appendChild(tag);
  });
  return mapsReady;
}

// your outlet in red, compared places in blue, suggestions in grey; a grey pin's popup can start comparing with it
async function drawCompMap(el, key, me, comps, onCompare) {
  await loadMaps(key);
  const g = google.maps, center = { lat: me.lat, lng: me.lng };
  const map = new g.Map(el, { center, zoom: 14, mapTypeControl: false, streetViewControl: false, clickableIcons: false });
  new g.Circle({ map, center, radius: 2000, clickable: false, strokeColor: "#d9480f", strokeOpacity: 0.4, strokeWeight: 1, fillColor: "#d9480f", fillOpacity: 0.05 });
  const info = new g.InfoWindow(), markers = new Map();
  const STYLE = { me: ["#e5484d", 10, 3], tracked: ["#d9480f", 8, 2], suggested: ["#94a3b8", 7, 1] };
  const add = (p, kind) => {
    if (p.lat == null || markers.has(p.place_id)) return;
    const [color, scale, zIndex] = STYLE[kind];
    const m = new g.Marker({ map, zIndex, title: p.name, position: { lat: p.lat, lng: p.lng },
      icon: { path: g.SymbolPath.CIRCLE, scale, fillColor: color, fillOpacity: 1, strokeColor: "#fff", strokeWeight: 2 } });
    m.addListener("click", () => {
      const box = document.createElement("div");
      box.className = "comp-info";
      box.innerHTML = `<strong>${esc(p.name)}</strong><span>${p.rating != null ? `${p.rating.toFixed(1)} ★ · ` : ""}${inr.format(p.rating_count || 0)} ratings${p.distance_m != null ? ` · ${km(p.distance_m)}` : ""}</span>`;
      if (kind === "suggested") {
        const b = document.createElement("button");
        b.className = "btn blue"; b.textContent = "Compare";
        b.addEventListener("click", () => onCompare(p.place_id));
        box.appendChild(b);
      }
      info.setContent(box);
      info.open({ map, anchor: m });
    });
    markers.set(p.place_id, m);
  };
  add(me, "me");
  comps.forEach((c) => add(c, "tracked"));
  return { addSuggestions: (list) => list.filter((p) => !p.tracked).forEach((p) => add(p, "suggested")) };
}

// Competition has three sources: Google Maps listings and the Zomato and Swiggy apps. The tab is remembered across reloads.
const MARKET_NAMES = { zomato: "Zomato", swiggy: "Swiggy" };
const zName = () => MARKET_NAMES[state.compTab] || "Zomato";
async function renderCompetition(page) {
  // the platform filter at the top picks the matching tab, once each time it changes; a tab clicked afterwards is kept
  if (MARKET_NAMES[state.platform] && state.compFollow !== state.platform) { state.compTab = state.platform; state.compFollow = state.platform; }
  else if (!state.platform) state.compFollow = "";
  const tab = state.compTab || "google";
  page.innerHTML = `<div class="comp-tabs">
      <button class="${tab === "google" ? "active" : ""}" data-ctab="google">Google</button>
      <button class="${tab === "zomato" ? "active" : ""}" data-ctab="zomato">Zomato</button>
      <button class="${tab === "swiggy" ? "active" : ""}" data-ctab="swiggy">Swiggy</button></div>
    <div id="compBody"></div>`;
  page.querySelectorAll("[data-ctab]").forEach((b) => b.addEventListener("click", () => { state.compTab = b.dataset.ctab; render(); }));
  const body = $("#compBody");
  if (tab === "google") return renderGoogleComp(body);
  if (!singleId()) {
    body.innerHTML = `<div class="card empty-state">${icon("competitors")}<h3>Pick an outlet</h3>
      <p>${zName()} competition is set up per outlet. Choose one in the outlet filter above.</p></div>`;
    return;
  }
  return renderMarketComp(body, singleId());
}

// staff see the Zomato res id beside a restaurant's name; clients don't need it
const zIdTag = (id) => (state.me?.is_staff && state.compTab === "zomato" && id ? ` <small class="muted">(${esc(id)})</small>` : "");
const zBase = (outletId) => `/brands/${state.brandId}/competition/${outletId}/${state.compTab}`;
// a spot picked with "Look from another area": used by searches and menus until switched back, never saved
const zPeekKey = (outletId) => `${state.compTab}:${outletId}`;
const zPeek = (outletId) => (state.zPeek || {})[zPeekKey(outletId)];
const zOffer = (r) => (r.offers?.[0] ? `${esc(r.offers[0].text)}${r.offers.length > 1 ? ` <small class="muted">+${r.offers.length - 1} more</small>` : ""}` : '<span class="muted">—</span>');
// items missing a photo or description, as a count and share; a competitor shows green where it does better than you
const zGapPct = (n, of) => (n == null || !of ? null : Math.round((100 * n) / of));
function zGap(n, of, usN, usOf, isUs) {
  const pct = zGapPct(n, of);
  if (pct == null) return '<td class="num muted">—</td>';
  const worse = isUs ? false : zGapPct(usN, usOf) != null && pct < zGapPct(usN, usOf);
  return `<td class="num ${worse ? "comp-better" : ""}">${inr.format(n)} <small class="muted">(${pct}%)</small></td>`;
}
const zRating = (r) => (r.rating != null ? `${r.rating.toFixed(1)} ★${r.votes ? ` <small class="muted">(${esc(r.votes)})</small>` : ""}` : '<span class="muted">—</span>');

// the outlet's own cuisines on this app, as buttons: each runs the normal search for that cuisine around the outlet
async function loadMarketCuisines(outletId) {
  const box = $("#zCuisines"), form = $("#zSearch");
  if (!box || !form) return;
  box.innerHTML = `<small class="muted comp-loading"><i class="comp-spin"></i>Reading your ${zName()} cuisines…</small>`;
  try {
    const spot = zPeek(outletId)?.spot;
    const p = await api(`${zBase(outletId)}/cuisines`, spot ? { spot: JSON.stringify(spot) } : {});
    if (!$("#zCuisines")) return;  // the page changed while we waited
    if (!p.cuisines?.length) { box.innerHTML = p.detail ? `<small class="muted">${esc(p.detail)}</small>` : ""; return; }
    box.innerHTML = `<div class="comp-cuisine-head"><b>${esc(p.name || "This outlet")}</b> serves <small class="muted">click a cuisine to see who else serves it nearby</small></div>
      <div class="comp-cuisine-row">${p.cuisines.map((c) => `<button type="button" class="comp-cuisine" data-cuisine="${esc(c)}">${esc(c)}</button>`).join("")}</div>
      ${p.open_text || p.cost_text ? `<small class="muted">${[p.open_text, p.cost_text].filter(Boolean).map(esc).join(" · ")}</small>` : ""}
      ${p.from_outlet ? `<small class="muted" style="display:block">Cuisines are the brand's, read from the ${esc(p.from_outlet)} listing: this outlet has no ${esc(p.source || zName())} listing linked.</small>` : ""}`;
    loadSuggestedCompetitors(outletId, box, spot);
    box.onclick = (e) => {
      const b = e.target.closest("[data-cuisine]");
      if (!b) return;
      box.querySelectorAll(".comp-cuisine").forEach((x) => x.classList.toggle("on", x === b));
      form.q.value = b.dataset.cuisine;
      if (form.kind) form.kind.value = "";  // a tag from the outlet's own list searches the way it always did
      form.requestSubmit();
    };
  } catch (x) { if ($("#zCuisines")) box.innerHTML = `<small class="muted">The cuisines couldn't be loaded right now. Please try again in a moment.</small>`; }
}

const SEARCH_KINDS = [["", "All", "a restaurant, dish or cuisine"], ["restaurant", "Restaurant", "a restaurant name"], ["dish", "Dish", "a dish"], ["cuisine", "Cuisine", "a cuisine"]];

// 3-4 nearby restaurants that serve the same food as the outlet, to compare against in one click
async function loadSuggestedCompetitors(outletId, box, spot) {
  const slot = document.createElement("div");
  slot.className = "comp-suggest";
  slot.innerHTML = `<small class="muted comp-loading"><i class="comp-spin"></i>Finding competitors near you with the same food… the first time in an area this can take up to half a minute</small>`;
  box.appendChild(slot);
  try {
    const p = await api(`${zBase(outletId)}/suggested`, spot ? { spot: JSON.stringify(spot) } : {});
    if (!slot.isConnected) return;
    if (!p.suggestions?.length && !p.advertisers?.length) { slot.innerHTML = p.detail ? `<small class="muted">${esc(p.detail)}</small>` : ""; return; }
    const card = (r, i) => `<div class="sg-card" style="--i:${i}">
        <div class="sg-top"><b class="sg-name" title="${esc(r.name)}"><span class="sg-nm">${esc(r.name)}</span>${r.is_ad ? '<em class="comp-ad">Ad</em>' : ""}</b>${r.rating != null ? `<span class="sg-rate">${Number(r.rating).toFixed(1)} ★</span>` : ""}</div>
        ${zIdTag(r.res_id) ? `<div class="sg-meta">Res ID ${esc(r.res_id)}</div>` : ""}
        <div class="sg-meta">${[r.distance_km != null ? `${r.distance_km} km away` : "", r.delivery_time, r.cost_text].filter(Boolean).map(esc).join(" · ")}</div>
        <div class="sg-tags">${(r.own_cuisines?.length ? r.own_cuisines : r.cuisines).map((c) => `<span>${esc(c)}</span>`).join("")}</div>
        ${r.offer ? `<div class="sg-offer">${esc(r.offer)}</div>` : ""}
        ${r.also_ad ? '<div class="sg-also">Also paying for ads on this food</div>' : ""}
        <button class="btn light sg-track" type="button" data-sg="${esc(r.res_id)}">Compare with us</button></div>`;
    const how = p.source === "similar" ? `from ${zName()}'s own results for this restaurant, in ${zName()}'s order; ${zName()} doesn't say which are ads` : `from ${zName()}'s own lists for ${esc((p.cuisines || []).join(", "))}, only places tagged with one of these, without ads`;
    slot.innerHTML = `${p.suggestions?.length ? `<div class="comp-cuisine-head"><b>Competitors near you serving the same food</b> <small class="muted">${how}</small></div>
      <div class="sg-grid">${p.suggestions.map(card).join("")}</div>` : ""}
      ${p.advertisers?.length ? `<div class="comp-cuisine-head" style="margin-top:14px"><b>Paying for visibility on the same food</b> <small class="muted">they appear as ads in ${zName()}'s lists for these cuisines right now; ad slots change through the day</small></div>
      <div class="sg-grid">${p.advertisers.map(card).join("")}</div>` : ""}`;
    slot.querySelectorAll("[data-sg]").forEach((b) => b.addEventListener("click", async () => {
      const r = [...(p.suggestions || []), ...(p.advertisers || [])].find((x) => x.res_id === b.dataset.sg);
      b.disabled = true; b.textContent = "Adding…";
      try { await apiJSON(`${zBase(outletId)}/track`, "POST", { res_id: r.res_id, tracked: true, name: r.name, distance_km: r.distance_km, delivery_time: r.delivery_time, spot }); render(); }
      catch (e) { b.disabled = false; b.textContent = "Compare with us"; toast(userMessage(e)); }
    }));
  } catch (x) { if (slot.isConnected) slot.innerHTML = `<small class="muted">Suggested competitors couldn't be loaded right now.</small>`; }
}

async function renderMarketComp(page, outletId) {
  const d = await api(zBase(outletId));
  if (!d.configured) {
    page.innerHTML = `<div class="card empty-state">${icon("competitors")}<h3>${zName()} isn't connected yet</h3>
      <p>An admin needs to save a ${zName()} app session on the server (manage.py ${state.compTab}_app_session).</p></div>`;
    return;
  }
  if (!d.area) return renderMarketArea(page, outletId, null);
  const us = d.us;
  const rows = [...(us ? [{ ...us, is_us: true }] : []), ...d.competitors];
  page.innerHTML = `
    <div class="card">
      <form id="zSearch" class="comp-search comp-search-lg">${state.compTab === "zomato" ? `<select name="kind" id="zKind" aria-label="Search type" title="What to search for">${SEARCH_KINDS.map(([v, t]) => `<option value="${v}" ${(state.searchKind || "") === v ? "selected" : ""}>${t}</option>`).join("")}</select>` : ""}<input name="q" placeholder="Search a restaurant, dish or cuisine on ${zName()}, e.g. Meghana, biryani, chinese" autofocus>
        <button class="btn blue">Search</button></form>
      <p class="comp-last" id="zLast"></p><p class="login-error" id="zError"></p>
      <div id="zCuisines" class="comp-cuisines"></div>
      ${zPeek(outletId) ? `<p class="comp-peek">Viewing from <strong>${esc(zPeek(outletId).title)}</strong>${zPeek(outletId).address ? `, ${esc(zPeek(outletId).address)}` : ""}
          <small>just for now, not saved</small> · <button class="login-link" id="zPeekOff">Back to the outlet's location</button></p>`
        : `<p class="comp-near">Showing what customers see around <strong>${esc(d.area.title)}</strong>${d.area.address ? `, ${esc(d.area.address)}` : ""}
          · <button class="login-link" id="zPeekOn">Look from another area</button> · <button class="login-link" id="zChangeArea">Change outlet's location</button></p>`}
    </div>
    <div class="card" style="margin-top:16px">
      <div class="card-head"><h3>${d.competitors.length ? `You vs ${plural(d.competitors.length, "competitor")}` : `Your ${zName()} competitors`}</h3>
        <span class="btn-row">${!d.us && d.our_res_id ? `<button class="btn light" id="zLoadUs">Add our own ${zName()} menu</button>` : ""}
          ${d.competitors.length && d.our_res_id ? `<button class="btn blue" id="zH2HAll" type="button" title="You against the competitors ticked below, as pictures">Head to head (${d.competitors.length})</button>` : ""}
          ${d.competitors.length ? `<a class="btn blue" id="zExport" href="${API}${zBase(outletId)}/export${d.us ? "" : "?us=0"}" download>Export analysis to Excel (${d.competitors.length + (d.us ? 1 : 0)})</a>` : `<span class="muted">up to ${d.max_tracked}</span>`}</span></div>
      ${!d.our_res_id ? `<p class="comp-note">We couldn't find this outlet's own ${zName()} listing, so there's no "You" row to compare with. Search for your restaurant above and click <b>This is us</b>.</p>`
        : d.our_how !== "linked" ? `<p class="comp-near" style="margin:0 0 12px">Your ${zName()} listing: <strong>${esc(d.our_name || d.our_res_id)}</strong> (res ID ${esc(d.our_res_id)}, ${d.our_how === "picked" ? "chosen by you" : "found by your brand name"}) · <button class="login-link" id="zNotUs">Not us?</button></p>` : ""}
      ${rows.length ? `<div class="cp-scroll"><table class="ov-table"><thead><tr><th class="comp-sel">${d.competitors.length ? '<input type="checkbox" id="zSelAll" checked title="Select all for the analysis">' : ""}</th><th>Restaurant</th><th class="num">Rating</th><th>Top offer</th>
        <th class="num">Items</th><th class="num">Avg price</th><th class="num">Out of stock</th><th class="num">No photo</th><th class="num">No description</th><th class="num">Veg</th><th>Best seller</th><th></th></tr></thead><tbody>
        ${rows.map((r) => `<tr class="cp-click ${r.is_us ? "comp-me" : ""}" data-zview="${esc(r.res_id)}">
          <td class="comp-sel">${r.is_us ? `<input type="checkbox" id="zSelUs" checked title="Include your own outlet in the analysis">`
            : `<input type="checkbox" data-zsel="${esc(r.res_id)}" checked title="Include in the analysis">`}</td>
          <td><strong>${esc(r.name)}${zIdTag(r.res_id)}${r.is_us ? ' <em class="comp-you">You</em>' : ""}</strong><small class="muted">${[r.distance_km != null ? `${r.distance_km} km` : "", r.delivery_time, r.orders_12m ? `${esc(r.orders_12m)} orders in 12 months` : ""].filter(Boolean).join(" · ")}</small></td>
          <td class="num">${zRating(r)}</td><td class="comp-offer">${zOffer(r)}</td>
          <td class="num">${r.items ?? "—"}</td><td class="num">${r.avg_price ? `₹${inr.format(r.avg_price)}` : "—"}</td>
          <td class="num ${r.out_of_stock ? "ov-bad" : ""}">${r.out_of_stock ?? "—"}</td>
          ${zGap(r.no_photo, r.items, us?.no_photo, us?.items, r.is_us)}${zGap(r.no_desc, r.items, us?.no_desc, us?.items, r.is_us)}
          <td class="num">${r.veg_pct != null ? `${r.veg_pct}%` : "—"}</td>
          <td class="comp-offer">${r.top_sellers?.[0] ? `${esc(r.top_sellers[0].name)} <small class="muted">₹${r.top_sellers[0].price}</small>` : "—"}</td>
          <td class="num comp-acts">${r.is_us ? "" : `${d.our_res_id ? `<button class="btn light" data-zh2h="${esc(r.res_id)}" title="You against this restaurant">Head to head</button> ` : ""}<button class="btn light" data-zuntrack="${esc(r.res_id)}">Remove</button>`}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="muted" style="margin:0">Search above, then click <b>Compare</b> on the restaurants you want to keep an eye on.</p>`}
    </div>
    <div id="zDetail"></div>`;

  const err = (e) => { $("#zError").textContent = userMessage(e); };
  loadMarketCuisines(outletId);
  const track = async (r, on, quiet = false) => {
    try { await apiJSON(`${zBase(outletId)}/track`, "POST", { res_id: r.res_id, tracked: on, name: r.name, distance_km: r.distance_km, delivery_time: r.delivery_time, spot: zPeek(outletId)?.spot }); if (!quiet) render(); return true; }
    catch (e) { if (quiet) toast(userMessage(e)); else err(e); return false; }
  };
  const setUs = async (resId) => {
    try { await apiJSON(`${zBase(outletId)}/us`, "POST", { res_id: resId }); render(); } catch (e) { err(e); }
  };
  $("#zNotUs")?.addEventListener("click", () => setUs(null));
  $("#zChangeArea")?.addEventListener("click", () => renderMarketArea(page, outletId, d.area));
  $("#zPeekOn")?.addEventListener("click", () => renderMarketArea(page, outletId, d.area, true));
  $("#zPeekOff")?.addEventListener("click", () => { delete state.zPeek[zPeekKey(outletId)]; render(); });
  $("#zLoadUs")?.addEventListener("click", async (e) => {
    e.target.disabled = true; e.target.textContent = "Loading…";
    try { await api(`${zBase(outletId)}/restaurants/${d.our_res_id}`); render(); } catch (x) { err(x); e.target.disabled = false; }
  });
  // pick which competitors go into the Excel analysis: all by default
  const sels = [...page.querySelectorAll("[data-zsel]")];
  const syncExport = () => {
    const picked = sels.filter((c) => c.checked).map((c) => c.dataset.zsel);
    const withUs = Boolean($("#zSelUs")?.checked);  // no "You" row at all means the analysis is competitors only
    const a = $("#zExport");
    if (!a) return;
    const q = new URLSearchParams();
    if (picked.length && picked.length < sels.length) q.set("res_ids", picked.join(","));
    if (!withUs) q.set("us", "0");
    a.href = `${API}${zBase(outletId)}/export${q.toString() ? `?${q}` : ""}`;
    a.textContent = `Export analysis to Excel (${picked.length + (withUs ? 1 : 0)})`;
    // needs something to compare: two restaurants, or you and one competitor
    a.classList.toggle("disabled", !picked.length || (!withUs && picked.length < 2));
    const h = $("#zH2HAll");
    if (h) { h.textContent = `Head to head (${picked.length})`; h.disabled = !picked.length; h.dataset.ids = picked.join(","); }
    if ($("#zSelAll")) $("#zSelAll").checked = picked.length === sels.length;
  };
  sels.forEach((c) => { c.addEventListener("click", (e) => e.stopPropagation()); c.addEventListener("change", syncExport); });
  $("#zH2HAll")?.addEventListener("click", () => { const ids = (sels.filter((c) => c.checked).map((c) => c.dataset.zsel)); if (ids.length) openHeadToHead(outletId, ids); });
  $("#zSelAll")?.addEventListener("change", (e) => { sels.forEach((c) => { c.checked = e.target.checked; }); syncExport(); });
  $("#zSelUs")?.addEventListener("click", (e) => e.stopPropagation());
  $("#zSelUs")?.addEventListener("change", syncExport);
  // download through fetch so the button can say the report is being built (it takes a while)
  $("#zExport")?.addEventListener("click", async (e) => {
    e.preventDefault();
    const a = e.currentTarget;
    if (a.classList.contains("disabled") || a.dataset.busy) return;
    a.dataset.busy = "1"; a.classList.add("disabled");
    const label = a.textContent;
    a.textContent = "Preparing your report… this can take a minute";
    try {
      const res = await apiFetch(new URL(a.href, location.origin));
      if (!res.ok) throw userError("The file couldn't be made right now. Please try again in a moment.");
      const name = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") || "")?.[1] || `${state.compTab}-competition.xlsx`;
      const f = document.createElement("a");
      f.href = URL.createObjectURL(await res.blob()); f.download = name; f.click(); URL.revokeObjectURL(f.href);
      toast("Report downloaded");
    } catch (x) { toast(userMessage(x)); }
    delete a.dataset.busy; a.classList.remove("disabled"); a.textContent = label;
  });
  page.querySelectorAll("[data-zh2h]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); openHeadToHead(outletId, [b.dataset.zh2h], rows.find((x) => x.res_id === b.dataset.zh2h)?.name); }));
  page.querySelectorAll("[data-zuntrack]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); track({ res_id: b.dataset.zuntrack }, false); }));
  page.querySelectorAll("[data-zview]").forEach((tr) => tr.addEventListener("click", () => showMarketRestaurant(outletId, tr.dataset.zview, track)));
  let results = [];
  state.zSearchCache ||= {}; state.zLastSearch ||= {};
  const lastKey = `${state.compTab}:${outletId}`, FRESH_MS = 10 * 60 * 1000;
  const cacheKey = (q, kind) => JSON.stringify([state.compTab, outletId, q.toLowerCase(), kind || "", zPeek(outletId)?.spot || null]);
  const trackedIds = new Set((d.competitors || []).map((c) => String(c.res_id)));
  const showLast = () => {
    const e = state.zLastSearch[lastKey], box = $("#zLast"); if (!box) return;
    const mins = e ? Math.floor((Date.now() - e.at) / 60000) : 0;
    box.innerHTML = e ? `<small class="muted">Last search "${esc(e.asked)}" · ${inr.format(e.results.length)} restaurants · ${mins < 1 ? "just now" : `${mins} min ago`}</small> <button type="button" class="login-link" data-zshow>Show results</button>` : "";
  };
  $("#zLast")?.addEventListener("click", (ev) => { if (ev.target.closest("[data-zshow]") && state.zLastSearch[lastKey]) showResults(state.zLastSearch[lastKey]); });
  const kindBox = $("#zKind"), qBox = $("#zSearch")?.q;
  const hint = () => { const k = SEARCH_KINDS.find(([v]) => v === (kindBox?.value || "")); if (qBox && k) qBox.placeholder = `Search ${k[2]} on ${zName()}${k[0] ? "" : ", e.g. Meghana, biryani, chinese"}`; };
  kindBox?.addEventListener("change", () => { state.searchKind = kindBox.value; hint(); qBox?.focus(); });
  hint();

  // the results, in the pop-up (kept for a while, so looking at another restaurant never needs a new search)
  const showResults = (entry, dlg = null) => {
    results = entry.results;
    results.forEach((x) => { x.tracked = trackedIds.has(String(x.res_id)); });
    dlg = dlg || searchModal("", "", "");
    dlg.wide(false);
    dlg.set(`Results for "${entry.query || entry.asked}"`, entry.total ? `${inr.format(entry.total)} restaurants on ${zName()} · showing the first ${results.length}` : "",
      results.length ? results.map((x, i) => `<div class="cs-row">
        <span class="cs-thumb">${x.image ? `<img src="${esc(x.image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">` : ""}<b>${esc((x.name || "?").trim().charAt(0).toUpperCase())}</b></span>
        <span class="cs-main"><strong>${esc(x.name)}${zIdTag(x.res_id)}${x.is_ad ? ' <em class="comp-ad">Ad</em>' : ""}${x.suggested ? ' <em class="comp-ad">Name match</em>' : ""}${x.is_us ? ' <em class="comp-you">You</em>' : ""}</strong>
          <span class="cs-meta">${x.rating ? `<span class="cs-rate">${x.rating.toFixed(1)} ★</span>` : ""}${[x.distance_km != null ? `${x.distance_km} km` : "", x.delivery_time, x.area].filter(Boolean).map((t) => `<span>${esc(t)}</span>`).join("")}</span>
          ${x.suggested ? '<small class="cs-dishes">Zomato suggests this name. Open it to see its menu; delivery to this area isn\'t checked.</small>' : ""}
          ${x.offers?.[0]?.text ? `<span class="cs-offer">${esc(x.offers[0].text)}</span>` : ""}
          ${x.dishes?.length ? `<small class="cs-dishes">${x.dishes.slice(0, 3).map((dd) => `${esc(dd.name)}${dd.price ? ` ${esc(dd.price)}` : ""}`).join(" · ")}</small>`
            : x.cuisines?.length ? `<small class="cs-dishes">${[x.cuisines.slice(0, 4).join(", "), x.cost_for_two].filter(Boolean).map(esc).join(" · ")}</small>` : ""}</span>
        <span class="cs-act"><button class="btn light" data-zres="${i}" data-act="view">View</button>
          ${x.is_us ? "" : `${d.our_how === "linked" ? "" : `<button class="btn light" data-zres="${i}" data-act="us">This is us</button>`}
            <button class="btn ${x.tracked ? "light" : "blue"}" data-zres="${i}" data-act="track" ${x.tracked ? "disabled" : ""}>${x.tracked ? "Comparing" : "Compare"}</button>`}</span></div>`).join("")
        + (entry.more ? `<div class="cs-more"><button type="button" class="btn light" data-zmore ${entry.loading ? "disabled" : ""}>${entry.loading ? "Loading more…" : "Show more"}</button></div>` : "")
        : '<p class="muted cs-note">Nothing found.</p>');
    dlg.body.onclick = (ev) => {
      const moreBtn = ev.target.closest("[data-zmore]");
      if (moreBtn) { showMore(entry, dlg, moreBtn); return; }
      const b = ev.target.closest("[data-zres]");
      if (!b) return;
      const x = results[Number(b.dataset.zres)];
      if (b.dataset.act === "view") showDetail(entry, x, dlg);
      else if (b.dataset.act === "us") { dlg.close(); setUs(x.res_id); }
      else {
        b.disabled = true; b.textContent = "Adding…";
        track(x, true, true).then((ok) => {
          if (ok) { x.tracked = true; trackedIds.add(String(x.res_id)); dlg.changed = true; b.className = "btn light"; b.textContent = "Comparing ✓"; }
          else { b.disabled = false; b.textContent = "Compare"; }
        });
      }
    };
    dlg.onClose = () => { if (dlg.changed) render(); };  // what was added shows in the table behind once, when the pop-up is closed
    return dlg;
  };
  // the next restaurants of the same search, added under the ones already listed
  const showMore = async (entry, dlg, btn) => {
    if (entry.loading) return;
    entry.loading = true; btn.disabled = true; btn.textContent = "Loading more…";
    try {
      const r = await apiJSON(`${zBase(outletId)}/search`, "POST", { more: entry.more });
      const have = new Set(entry.results.map((x) => String(x.res_id)));
      entry.results.push(...r.results.filter((x) => !have.has(String(x.res_id))));
      entry.more = r.more;
      if (r.expired) toast("These results are old now. Search again to see more.");
    } catch (x) { toast(userMessage(x)); }
    entry.loading = false; showLast();
    // redraw only if the list is still what's open (not a restaurant, and the pop-up not closed), keeping the reader's place
    if (dlg.body.isConnected && dlg.body.querySelector("[data-zmore]")) { const at = dlg.body.scrollTop; showResults(entry, dlg); dlg.body.scrollTop = at; }
  };
  // a restaurant opens inside the same pop-up, with a way back to the results (which are still there)
  const showDetail = (entry, x, dlg) => {
    dlg.wide(true);
    dlg.set(x.name, "", '<div class="cs-back"><button type="button" class="login-link" data-csback>← Back to results</button></div><div class="cs-detail"></div>');
    dlg.body.onclick = (ev) => { if (ev.target.closest("[data-csback]")) showResults(entry, dlg); };
    showMarketRestaurant(outletId, x.res_id, async (r, on) => { const ok = await track(r, on, true); if (ok) { dlg.changed = true; trackedIds.add(String(r.res_id)); } return ok; }, false, dlg.body.querySelector(".cs-detail"));
  };

  $("#zSearch").addEventListener("submit", async (e) => {
    e.preventDefault(); $("#zError").textContent = "";
    const asked = (e.target.q.value || "").trim(), kind = e.target.kind?.value || "", ck = cacheKey(asked, kind);
    const hit = state.zSearchCache[ck];
    if (hit && Date.now() - hit.at < FRESH_MS) { state.zLastSearch[lastKey] = hit; showLast(); showResults(hit); return; }  // the same search a moment ago: no new call
    const btn = e.target.querySelector("button"); btn.disabled = true;
    const dlg = searchModal(`Results for "${asked}"`, "", loaderHtml("rows", [`Searching ${zName()} for "${asked}"…`, "Reading what customers see here…", "Collecting ratings, offers and photos…", "Nearly there…"]));
    runLoader(dlg.body);
    try {
      const r = await apiJSON(`${zBase(outletId)}/search`, "POST", { q: e.target.q.value, kind, spot: zPeek(outletId)?.spot });
      const entry = { asked, query: r.query, total: r.total, results: r.results, more: r.more, at: Date.now() };
      state.zSearchCache[ck] = entry; state.zLastSearch[lastKey] = entry;
      Object.keys(state.zSearchCache).sort((a, b2) => state.zSearchCache[a].at - state.zSearchCache[b2].at).slice(0, -20).forEach((k) => delete state.zSearchCache[k]);
      showLast(); showResults(entry, dlg);
    } catch (x) { dlg.close(); err(x); }
    btn.disabled = false;
  });
  showLast();
}

// a loader that says what is going on: a ring, a line of text that changes, and grey placeholders that shimmer where the content will be
// ---------- head to head: you against one or several competitors, as pictures (in the same modal the search results use) ----------
const H2H_COLORS = ["#d9480f", "#e08c3e", "#7c6cf0", "#14a37f", "#d6458a", "#0891b2", "#b08900"];
const h2hShort = (n) => (n.length > 24 ? `${n.slice(0, 23)}…` : n);
async function openHeadToHead(outletId, resIds, label = "") {
  const dlg = searchModal(`You vs ${label || (resIds.length === 1 ? "this restaurant" : `${resIds.length} competitors`)}`, "reading the menus…", "");
  dlg.wide(true);
  dlg.body.innerHTML = loaderHtml("tiles", ["Reading the menus…", "Matching dishes…", "Working out the price gaps…"]);
  runLoader(dlg.body);
  try {
    const d = await api(`/brands/${state.brandId}/competition/${outletId}/${state.compTab}/head-to-head`, { res_ids: resIds.join(",") });
    const n = d.rivals.length;
    dlg.set(`You vs ${n === 1 ? d.rivals[0].them.name : `${n} competitors`}`, n === 1 ? `${d.rivals[0].pair_count} matching dish${d.rivals[0].pair_count === 1 ? "" : "es"} compared` : "", h2hHtml(d));
    dlg.body.querySelector("#h2hAll")?.addEventListener("click", (e) => { dlg.body.querySelectorAll(".h2h-row.more").forEach((x) => x.classList.remove("more")); e.target.remove(); });
    dlg.body.querySelector("#h2hPrint")?.addEventListener("click", () => window.print());
  } catch (e) { dlg.set("Head to head", "", `<p class="muted" style="padding:16px 0">${esc(userMessage(e))}</p>`); }
}
function h2hHtml(d) {
  const people = [d.us, ...d.rivals.map((r) => r.them)], n = people.length, many = d.rivals.length > 1;
  const col = (i) => H2H_COLORS[i % H2H_COLORS.length];
  const key = `<span class="h2h-key">${people.map((p, i) => `<i style="background:${col(i)}"></i>${i ? esc(h2hShort(p.name)) : "You"}`).join(" ")}</span>`;
  const who = (x, i) => `<div class="h2h-who" style="border-top-color:${col(i)}"><small>${i ? "COMPETITOR" : "YOU"}</small><b>${esc(x.name)}</b>
    <span>${[x.rating != null ? `${Number(x.rating).toFixed(1)} ★` : "", x.votes ? `${esc(x.votes)} ratings` : "", esc(x.cost_text)].filter(Boolean).join(" · ")}</span></div>`;
  const verdicts = d.rivals.map((rv) => rv.verdict.length ? `${many ? `<h5>${esc(h2hShort(rv.them.name))}</h5>` : ""}<ul class="h2h-verdict">${rv.verdict.map((v) => `<li class="${v.tone}">${esc(v.text)}</li>`).join("")}</ul>` : "").join("");
  const metrics = [["Rating", "rating", (v) => Number(v).toFixed(1) + " ★"], ["Cost for one", "cost", (v) => `₹${inr.format(v)}`], ["Average item price", "avg_price", (v) => `₹${inr.format(v)}`],
    ["Menu items", "items", (v) => inr.format(v)], ["Veg items", "veg_pct", (v) => `${v}%`], ["Items with a photo", "photo_pct", (v) => `${v}%`],
    ["Items with a description", "desc_pct", (v) => `${v}%`], ["Out of stock now", "out_of_stock", (v) => inr.format(v)], ["Offers running", "offers", (v) => inr.format(v)]]
    .filter(([, k]) => people.some((p) => p[k] != null));
  const cols = `style="grid-template-columns:${many ? 150 : 160}px repeat(${n}, minmax(0, 1fr))"`;
  const bar = (v, max, color, f) => `<span class="h2h-bar"><i style="width:${v == null || !max ? 0 : Math.max(2, (v / max) * 100)}%;background:${color}"></i><b>${v == null ? "—" : f(v)}</b></span>`;
  const metricRows = metrics.map(([label, k, f]) => {
    const max = Math.max(...people.map((p) => p[k] || 0));
    return `<div class="h2h-m" ${cols}><span class="h2h-ml">${label}</span>${people.map((p, i) => bar(p[k], max, col(i), f)).join("")}</div>`;
  }).join("");
  const hy = [["Hygiene score", "score", (v) => v], ["Variants set up (dishes all sell)", "variant_pct", (v) => `${v}%`], ["Repeated dish names", "duplicates", (v) => v]];
  const hyRows = hy.filter(([, k]) => people.some((p) => p.hygiene?.[k] != null)).map(([label, k, f]) => {
    const max = Math.max(...people.map((p) => p.hygiene?.[k] || 0), k === "score" || k === "variant_pct" ? 100 : 0);
    return `<div class="h2h-m" ${cols}><span class="h2h-ml">${label}</span>${people.map((p, i) => bar(p.hygiene?.[k], max, col(i), f)).join("")}</div>`;
  }).join("");
  const h = d.us.hygiene || {};
  const fixes = [["no photo", h.no_photo, h.fix_photo], ["no real description", h.no_desc, h.fix_desc]]
    .filter(([, c]) => c).map(([what, c, ex]) => `<li><b>${inr.format(c)}</b> of your dishes ${what}${ex?.length ? ` <small class="muted">e.g. ${ex.map(esc).join(", ")}</small>` : ""}</li>`).join("");
  // the dishes both of us and at least one competitor sell, one row each: a dot per restaurant at its price
  const byDish = new Map();
  d.rivals.forEach((rv, ri) => rv.pairs.forEach((p) => { const e = byDish.get(p.dish) || { dish: p.dish, ours: p.ours, at: {} }; e.at[ri + 1] = p; byDish.set(p.dish, e); }));
  const ladder = [...byDish.values()].map((e) => ({ ...e, spread: Math.max(...Object.values(e.at).map((p) => Math.abs(p.diff))) })).sort((x, y) => y.spread - x.spread);
  const top = Math.max(1, ...ladder.map((e) => Math.max(e.ours, ...Object.values(e.at).map((p) => p.theirs))));
  const ladderRows = ladder.map((e, i) => {
    const pts = [[0, e.ours], ...Object.entries(e.at).map(([ri, p]) => [Number(ri), p.theirs])];
    const xs = pts.map(([, v]) => (v / top) * 100);
    const cheapest = Object.entries(e.at).reduce((best, [ri, p]) => (!best || p.theirs < best[1].theirs ? [ri, p] : best), null);
    const lo = cheapest[1].theirs;
    const gap = lo < e.ours ? `₹${inr.format(e.ours - lo)} cheaper${many ? ` at ${esc(h2hShort(people[cheapest[0]].name))}` : ""}` : lo > e.ours ? (many ? "you are the cheapest" : `₹${inr.format(lo - e.ours)} pricier`) : "same price";
    const tone = lo < e.ours ? "under" : lo > e.ours ? "over" : "same";
    return `<div class="h2h-row ${i >= 12 ? "more" : ""}"><span class="h2h-dish" title="${esc(e.dish)}">${esc(e.dish)}</span>
      <span class="h2h-track"><i class="h2h-line" style="left:${Math.min(...xs)}%;width:${Math.max(...xs) - Math.min(...xs)}%"></i>
        ${pts.map(([pi, v], j) => `<i class="h2h-dot" style="left:${xs[j]}%;background:${col(pi)};z-index:${pi ? 1 : 2}" title="${esc(pi ? h2hShort(people[pi].name) : "You")}: ₹${inr.format(v)}"></i>`).join("")}</span>
      <span class="h2h-prices">${pts.map(([pi, v]) => `<b style="color:${col(pi)}">₹${inr.format(v)}</b>`).join(" <small>·</small> ")}</span><em class="h2h-gap ${tone}">${gap}</em></div>`;
  }).join("");
  // dish types: yours, then each competitor's
  const types = new Map();
  d.rivals.forEach((rv, ri) => rv.mix.forEach((m) => { const e = types.get(m.type) || { type: m.type, vals: { 0: m.ours } }; e.vals[ri + 1] = m.theirs; types.set(m.type, e); }));
  const mix = [...types.values()].sort((x, y) => Math.max(...Object.values(y.vals)) - Math.max(...Object.values(x.vals))).slice(0, 8);
  const mixMax = Math.max(1, ...mix.flatMap((m) => Object.values(m.vals)));
  const mixRows = mix.map((m) => `<div class="h2h-m" ${cols}><span class="h2h-ml">${esc(m.type)}</span>${people.map((p, i) => bar(m.vals[i] ?? 0, mixMax, col(i), (v) => v)).join("")}</div>`).join("");
  const list = (arr, empty) => (arr.length ? `<ul>${arr.map((x) => `<li>${x}</li>`).join("")}</ul>` : `<p class="muted">${empty}</p>`);
  const sellers = (x) => list(x.top_sellers.map((t) => `${esc(t.name)} <small class="muted">${t.price ? `₹${inr.format(t.price)}` : ""}</small>`), "No best sellers read.");
  const lists = people.map((p, i) => `<div><h4><i class="h2h-sw" style="background:${col(i)}"></i>${i ? esc(h2hShort(p.name)) : "You"}: offers</h4>${list(p.offer_list.map(esc), "None running when the menu was read.")}<h4>Top sellers</h4>${sellers(p)}</div>`).join("");
  const more = (d.skipped?.length ? `<p class="muted">Not shown, menu not read yet: ${esc(d.skipped.join(", "))}.</p>` : "") + (d.truncated ? `<p class="muted">The first ${d.rivals.length} are shown.</p>` : "");
  return `<div class="h2h">
    <div class="h2h-top" style="grid-template-columns:repeat(${Math.min(n, 4)}, minmax(0, 1fr))">${people.map(who).join("")}</div>
    ${verdicts}
    <h4>Key numbers ${key}</h4><div class="h2h-metrics">${metricRows}</div>
    ${hyRows ? `<h4>Menu hygiene <small class="muted">score = photos 50%, descriptions 25%, variants 25% (variants judged on the dishes every compared restaurant sells)</small>${key}</h4><div class="h2h-metrics">${hyRows}</div>${fixes ? `<p class="muted" style="margin:10px 0 2px">What to fix on your menu</p><ul class="h2h-fix">${fixes}</ul>` : ""}` : ""}
    ${ladder.length ? `<h4>Price on matching dishes <small class="muted">the dot is the price; the line is the gap${ladder.length > 12 ? "; the biggest first" : ""}</small>${key}</h4>
      <div class="h2h-ladder">${ladderRows}</div>${ladder.length > 12 ? `<button class="btn light" id="h2hAll" type="button" style="margin-top:8px">Show all ${ladder.length}</button>` : ""}`
      : '<h4>Price on matching dishes</h4><p class="muted">No dishes with a close match on both menus.</p>'}
    ${mix.length ? `<h4>What is on the menu <small class="muted">number of dishes by type</small>${key}</h4><div class="h2h-metrics">${mixRows}</div>` : ""}
    <div class="h2h-lists" style="grid-template-columns:repeat(${Math.min(n, 3)}, minmax(0, 1fr))">${lists}</div>
    ${more}
    <div class="h2h-foot"><button class="btn light" id="h2hPrint" type="button">Print or save as PDF</button></div></div>`;
}

function loaderHtml(kind, msgs) {
  const sk = kind === "table" ? `<div class="ld-table">${`<div>${"<i></i>".repeat(8)}</div>`.repeat(10)}</div>` : kind === "rows"
    ? `<div class="ld-rows">${"<div class=\"ld-row\"><i class=\"ld-thumb\"></i><span><i></i><i></i><i></i></span><i class=\"ld-btn\"></i></div>".repeat(5)}</div>`
    : `<div class="ld-tiles"><i></i><i></i><i></i><i></i></div><div class="ld-cols"><span><i></i><i></i><i></i><i></i></span><span><i></i><i></i><i></i><i></i><i></i></span></div>`;
  return `<div class="ld" data-msgs="${esc(msgs.join("|"))}"><div class="ld-top"><span class="ld-ring"></span><b class="ld-msg">${esc(msgs[0])}</b></div>${sk}</div>`;
}
// changes the line of text while it waits, and stops by itself when the loader is gone
function runLoader(root) {
  const el = root.querySelector(".ld"); if (!el) return;
  const msgs = (el.dataset.msgs || "").split("|"), out = el.querySelector(".ld-msg"); let i = 0;
  const t = setInterval(() => { if (!el.isConnected) return clearInterval(t); i = (i + 1) % msgs.length; out.classList.remove("in"); void out.offsetWidth; out.textContent = msgs[i]; out.classList.add("in"); }, 2200);
}

// a compact pop-up for search results: opens at once with a waiting line, then set() fills it; closes on Esc, a click outside or the cross
function searchModal(title, sub, bodyHtml) {
  document.getElementById("csBg")?.remove();
  const bg = document.createElement("div");
  bg.id = "csBg"; bg.className = "cs-bg";
  bg.innerHTML = `<div class="cs-modal" role="dialog" aria-modal="true" aria-label="Search results">
    <div class="cs-head"><div><b class="cs-title"></b><small class="muted cs-sub"></small></div><button type="button" class="cs-x" aria-label="Close">✕</button></div>
    <div class="cs-body"></div></div>`;
  document.body.appendChild(bg);
  const body = bg.querySelector(".cs-body"), t = bg.querySelector(".cs-title"), u = bg.querySelector(".cs-sub");
  const close = () => { document.removeEventListener("keydown", onKey); bg.remove(); api.onClose?.(); };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  bg.addEventListener("click", (e) => { if (e.target === bg || e.target.closest(".cs-x")) close(); });
  const set = (title2, sub2, html) => { t.textContent = title2; u.textContent = sub2 || ""; body.innerHTML = html; body.scrollTop = 0; };
  const wide = (on) => bg.querySelector(".cs-modal").classList.toggle("cs-wide", !!on);
  const api = { body, set, close, wide, onClose: null, changed: false };
  set(title, sub, bodyHtml);
  return api;
}

// step one on a delivery app: where the outlet stands in the app, so searches and menus match what customers there see
function renderMarketArea(page, outletId, current, peek = false) {
  const outlet = state.locations.find((l) => String(l.id) === String(outletId));
  const title = peek ? "Look from another area" : current ? `Pick a different spot for ${esc(outlet?.name || "this outlet")}` : `Where is ${esc(outlet?.name || "this outlet")}?`;
  const help = peek ? "See which restaurants, offers and menus customers in another area get, for example a locality you deliver to or one you might open in. Nothing is saved: switch back any time."
    : current ? "Type the outlet's street or landmark and pick the closest match. This changes where all searches and comparisons for this outlet start from."
    : `We couldn't place this outlet on ${zName()} automatically. Type its street or landmark and pick the closest match.`;
  page.innerHTML = `<div class="card">
    <div class="card-head"><h3>${title}</h3>${current ? '<button class="btn light" id="zCancel">Cancel</button>' : ""}</div>
    <p class="muted" style="margin-top:0">${help}</p>
    <form id="zLoc" class="comp-search"><input name="q" value="${peek ? "" : esc([outlet?.name, outlet?.city].filter(Boolean).join(" "))}" placeholder="e.g. Koramangala Bengaluru" autofocus><button class="btn blue">Search</button></form>
    <p class="login-error" id="zError"></p><div id="zResults"></div></div>`;
  $("#zCancel")?.addEventListener("click", () => render());
  let found = [];
  $("#zLoc").addEventListener("submit", async (e) => {
    e.preventDefault(); $("#zError").textContent = "";
    try {
      found = await apiJSON(`${zBase(outletId)}/locations`, "POST", { q: e.target.q.value });
      $("#zResults").innerHTML = found.length ? found.map((f, i) => `<div class="comp-result">
          <span><strong>${esc(f.title)}</strong><small class="muted">${esc(f.address)}</small></span><span></span>
          <button class="btn blue" data-zpick="${i}">${peek ? "Look from here" : "Use this"}</button></div>`).join("") : '<p class="muted">No match. Try the area and city.</p>';
    } catch (x) { $("#zError").textContent = userMessage(x); }
  });
  $("#zResults").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-zpick]");
    if (!b) return;
    b.disabled = true;
    try {
      const pick = found[Number(b.dataset.zpick)];
      if (peek) { state.zPeek = { ...(state.zPeek || {}), [zPeekKey(outletId)]: await apiJSON(`${zBase(outletId)}/peek`, "POST", { pick }) }; }
      else await apiJSON(`${zBase(outletId)}/area`, "POST", { pick });
      render();
    }
    catch (x) { $("#zError").textContent = userMessage(x); b.disabled = false; }
  });
}

// pick menu photos, then cut out / re-background / add a logo on the server and download them as a zip
function photoEditor(outletId, r) {
  const form = $("#phForm");
  if (!form) return;
  const picks = () => [...document.querySelectorAll(".ph-pick:checked")].map((c) => c.value);
  const sync = () => { const n = picks().length; $("#phCount").textContent = `${n} selected`; $("#phOpen").disabled = !n; };
  document.querySelectorAll(".ph-pick").forEach((c) => c.addEventListener("change", sync));
  $("#phAll").addEventListener("change", (e) => { document.querySelectorAll(".ph-pick").forEach((c) => { c.checked = e.target.checked; }); sync(); });
  $("#phOpen").addEventListener("click", () => { form.hidden = false; });
  $("#phClose").addEventListener("click", () => { form.hidden = true; });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const ids = picks(), go = $("#phGo");
    const base = `${API}${zBase(outletId)}/restaurants/${encodeURIComponent(r.res_id)}/images/edit`;
    const job = [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, "0")).join("");
    const opts = (batch) => {
      const fd = new FormData();
      fd.append("job", job);
      fd.append("item_ids", JSON.stringify(batch));
      if (form.remove_bg.checked) fd.append("remove_bg", "1");
      if (form.match_light.checked) fd.append("match_light", "1");
      if (form.use_color.checked) fd.append("bg_color", form.bg_color.value);
      if (form.bg_image.files[0]) fd.append("bg_image", form.bg_image.files[0]);
      if (form.logo.files[0]) fd.append("logo", form.logo.files[0]);
      ["logo_pos", "logo_size", "logo_opacity", "size", "dish_size", "pos_x", "pos_y", "tilt"].forEach((k) => fd.append(k, form[k].value));
      return fd;
    };
    const fail = async (res) => { const b = await res.json().catch(() => ({})); throw userError(friendlyStatus(res.status, b), { status: res.status, body: b }); };
    $("#phError").textContent = ""; go.disabled = true;
    try {
      let failed = 0;
      for (let i = 0; i < ids.length; i += 4) {
        go.textContent = `Editing ${Math.min(i + 4, ids.length)} of ${ids.length}…`;
        const res = await apiFetch(base, { method: "POST", body: opts(ids.slice(i, i + 4)) });
        if (!res.ok) await fail(res);
        failed += (await res.json()).failed.length;
      }
      go.textContent = "Preparing zip…";
      const res = await apiFetch(`${base}/${job}`);
      if (!res.ok) await fail(res);
      const url = URL.createObjectURL(await res.blob());
      const a = Object.assign(document.createElement("a"), { href: url, download: (res.headers.get("content-disposition") || "").match(/filename="(.+)"/)?.[1] || "photos.zip" });
      a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000);
      if (failed) $("#phError").textContent = `${failed} photos couldn't be edited; their names are in could-not-edit.txt in the zip.`;
    } catch (x) { $("#phError").textContent = userMessage(x); }
    go.disabled = false; go.textContent = "Edit and download";
  });
}

// one restaurant's page on a delivery app: offers, combos, best sellers, categories and what is out of stock
// ctx: when opened from the All outlets table, {area, back}: the outlet's area is shown beside its name and Back returns to the table
async function showMarketRestaurant(outletId, resId, track, refresh = false, target = null, ctx = null) {
  const box = target || $("#zDetail");
  box.innerHTML = `<div class="card" style="margin-top:16px">${loaderHtml("detail", [`Opening the menu on ${zName()}…`, "Reading prices and offers…", "Counting dishes and photos…", "Checking what is out of stock…", "Nearly there…"])}</div>`;
  runLoader(box);
  if (!target) box.scrollIntoView({ behavior: "smooth", block: "start" });
  let r;
  const spot = zPeek(outletId)?.spot;
  state.zMenus ||= {};
  const memo = JSON.stringify([state.compTab, outletId, String(resId), spot || null]), kept = state.zMenus[memo];
  try {
    if (kept && !refresh && Date.now() - kept.at < 5 * 60 * 1000) r = kept.r;  // looked at a moment ago: no new call
    else { r = await api(`${zBase(outletId)}/restaurants/${encodeURIComponent(resId)}`, spot ? { spot: JSON.stringify(spot) } : {}); state.zMenus[memo] = { r, at: Date.now() }; }
  }
  catch (e) { box.innerHTML = `<div class="card" style="margin-top:16px"><p class="login-error">${esc(userMessage(e))}</p></div>`; return; }
  const ins = r.insights || {};
  const cats = Object.entries(ins.by_category || {});
  box.innerHTML = `<div class="card" style="margin-top:16px">
    ${ctx?.back ? '<p style="margin:0 0 8px"><button class="btn light" id="zBackOutlets" type="button">← Back to all outlets</button></p>' : ""}
    <div class="card-head"><h3>${esc(r.name)}${ctx?.area ? ` <span class="muted">· ${esc(ctx.area)}</span>` : ""}${zIdTag(r.res_id)} ${r.is_us ? '<em class="comp-you">You</em>' : ""}${r.orders_12m ? ` <small class="muted">${esc(r.orders_12m)} orders in 12 months</small>` : ""}</h3>
      <span class="btn-row"><small class="muted">menu read ${r.menu_refreshed_at ? timeAgo(r.menu_refreshed_at) : ""}</small>
        <button class="btn light" id="zRefresh">Refresh</button>
        ${state.me?.is_staff && state.compTab === "zomato" ? '<button class="btn light" id="zAllOutlets" title="Every outlet of this brand on Zomato">All outlets</button>' : ""}
        ${r.is_us ? "" : `<a class="btn light" href="${API}${zBase(outletId)}/export?res_ids=${encodeURIComponent(r.res_id)}" download>${r.has_us ? "Export vs us" : "Export"}</a>`}
        ${(r.items || []).length ? `<a class="btn light" href="${API}${zBase(outletId)}/restaurants/${encodeURIComponent(r.res_id)}/menu-export" download title="Every item with its prices, offer, veg, stock and photo link, as an Excel file">Download menu</a>` : ""}
        ${(r.items || []).some((i) => i.image) ? `<a class="btn light" href="${API}${zBase(outletId)}/restaurants/${encodeURIComponent(r.res_id)}/images" download>Download photos</a>` : ""}
        ${r.has_us && !r.is_us && (r.items || []).length ? '<button class="btn blue" id="zH2H" title="You against this restaurant, as pictures">Head to head</button>' : ""}
        ${r.is_us || r.tracked ? "" : '<button class="btn blue" id="zTrackThis">Compare</button>'}</span></div>
    <div class="ov-tiles">
      <div class="ov-tile"><span class="ov-tile-label">Rating</span><div class="ov-tile-value">${r.rating != null ? r.rating.toFixed(1) : "—"}<small>★</small></div><span class="ov-tile-sub">${[r.votes ? `${esc(r.votes)} ratings` : "", esc(r.cost_for_two || ""), esc((r.cuisines || []).join(", "))].filter(Boolean).join(" · ")}</span></div>
      <div class="ov-tile"><span class="ov-tile-label">Menu</span><div class="ov-tile-value">${ins.items ?? "—"}</div><span class="ov-tile-sub">items in ${ins.categories ?? "—"} categories · avg ₹${inr.format(ins.avg_price || 0)}</span></div>
      <div class="ov-tile ${(ins.out_of_stock || []).length ? "red" : ""}"><span class="ov-tile-label">Out of stock now</span><div class="ov-tile-value">${(ins.out_of_stock || []).length}</div><span class="ov-tile-sub">veg ${ins.veg_pct ?? "—"}% of the menu</span></div>
      <div class="ov-tile ${(ins.no_photo || []).length || (ins.no_desc || []).length ? "amber" : ""}"><span class="ov-tile-label">Menu content</span>
        <div class="ov-tile-value">${ins.photo_pct ?? "—"}<small class="muted">% photos</small></div>
        <span class="ov-tile-sub">${(ins.no_photo || []).length} items without a photo · ${(ins.no_desc || []).length} without a description (${ins.desc_pct ?? "—"}% described)</span></div>
    </div>
    <div id="zOutlets"></div>
    <div class="grid cols-2-even">
      <div><h4 class="comp-h">Offers running now</h4>${(r.offers || []).length ? r.offers.map((o) => `<div class="comp-line">${esc(o.text)}${o.code ? ` <code>${esc(o.code)}</code>` : ""}</div>`).join("") : '<p class="muted">No offers.</p>'}
        ${(r.combos || []).length ? `<h4 class="comp-h">Combos customers order</h4>${r.combos.map((c) => `<div class="comp-line">${esc(c.name)} <b>${esc(c.price)}</b> <small class="muted">${esc(c.ordered_by)}</small></div>`).join("")}` : ""}</div>
      <div><h4 class="comp-h">Best sellers</h4><table class="ov-table"><tbody>${(ins.top_sellers || []).map((t, i) => `<tr><td><span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span></td><td>${esc(t.name)}</td>
          <td class="num">${menuPrice(t)}</td><td class="num">${t.reorder != null ? `<small class="muted">reordered</small> ${Math.round(t.reorder * 100)}%`
            : state.compTab === "swiggy" && t.popularity ? `${inr.format(t.popularity)} <small class="muted">ratings</small>` : ""}</td></tr>`).join("")}</tbody></table></div>
    </div>
    <h4 class="comp-h">Categories</h4>
    <div class="cp-scroll"><table class="ov-table"><thead><tr><th>Category</th><th class="num">Items</th><th class="num">Avg price</th><th class="num">Range</th></tr></thead><tbody>
      ${cats.map(([c, v]) => `<tr><td>${esc(c)}</td><td class="num">${v.items}</td><td class="num">${v.avg_price ? `₹${inr.format(v.avg_price)}` : "—"}</td><td class="num muted">₹${v.min ?? "—"} – ₹${v.max ?? "—"}</td></tr>`).join("")}</tbody></table></div>
    ${(ins.out_of_stock || []).length ? `<h4 class="comp-h">Out of stock right now</h4><div class="comp-svcs">${ins.out_of_stock.map((n) => `<span class="comp-svc">${esc(n)}</span>`).join("")}</div>` : ""}
    ${(ins.no_photo || []).length ? `<details class="comp-menu"><summary>Without a photo · ${ins.no_photo.length} items</summary><div class="comp-svcs">${ins.no_photo.map((n) => `<span class="comp-svc">${esc(n)}</span>`).join("")}</div></details>` : ""}
    ${(ins.no_desc || []).length ? `<details class="comp-menu"><summary>Without a description · ${ins.no_desc.length} items</summary><div class="comp-svcs">${ins.no_desc.map((n) => `<span class="comp-svc">${esc(n)}</span>`).join("")}</div></details>` : ""}
    <details class="comp-menu"><summary>Full menu · ${(r.items || []).length} items</summary>
      ${(r.items || []).some((i) => i.image) ? `<div class="ph-bar"><label><input type="checkbox" id="phAll"> Select all photos</label>
        <span class="muted" id="phCount">0 selected</span><button class="btn blue" id="phOpen" disabled>Edit photos</button></div>
      <form id="phForm" class="ph-form" hidden>
        <label><input type="checkbox" name="remove_bg" checked> Remove background</label>
        <label>Background colour <input type="color" name="bg_color" value="#ffffff"> <span class="muted"><input type="checkbox" name="use_color" checked> use</span></label>
        <label>Background image <input type="file" name="bg_image" accept="image/*"></label>
        <label>Dish size <input type="range" name="dish_size" min="20" max="100" value="84"></label>
        <label>Dish left ↔ right <input type="range" name="pos_x" min="0" max="100" value="50"></label>
        <label>Dish up ↕ down <input type="range" name="pos_y" min="0" max="100" value="50"></label>
        <label>Table angle <input type="range" name="tilt" min="0" max="50" value="0"></label>
        <label><input type="checkbox" name="match_light" checked> Match background lighting</label>
        <label>Logo <input type="file" name="logo" accept="image/*"></label>
        <label>Logo position <select name="logo_pos"><option value="br">Bottom right</option><option value="bl">Bottom left</option><option value="tr">Top right</option><option value="tl">Top left</option><option value="c">Centre</option></select></label>
        <label>Logo size <input type="range" name="logo_size" min="5" max="60" value="20"></label>
        <label>Logo opacity <input type="range" name="logo_opacity" min="10" max="100" value="100"></label>
        <label>Output size <select name="size"><option value="1000">1000 × 1000</option><option value="800">800 × 800</option><option value="1200">1200 × 1200</option><option value="0">Keep original</option></select></label>
        <span class="btn-row"><button class="btn blue" id="phGo">Edit and download</button><button type="button" class="btn light" id="phClose">Close</button></span>
        <p class="login-error" id="phError"></p></form>` : ""}
      <table class="ov-table"><thead><tr><th></th><th>Item</th><th>Category</th><th class="num">Price</th><th>Tags</th></tr></thead><tbody>
      ${(r.items || []).map((i) => `<tr class="${i.in_stock ? "" : "comp-oos"}"><td>${i.image ? `<input type="checkbox" class="ph-pick" value="${esc(String(i.id))}">` : ""}</td><td>${i.image ? `<img class="comp-thumb" src="${esc(i.image)}" alt="" loading="lazy">` : '<span class="comp-thumb"></span>'}<span class="comp-diet ${i.veg ? "veg" : "nonveg"}"></span>${esc(i.name)}</td><td class="muted">${esc(i.category)}</td>
        <td class="num">${menuPrice(i)}</td><td>${[...i.tags, i.in_stock ? "" : "Out of stock"].filter(Boolean).map((t) => `<span class="comp-svc">${esc(t)}</span>`).join("")}</td></tr>`).join("")}</tbody></table></details>
  </div>`;
  $("#zRefresh").addEventListener("click", () => showMarketRestaurant(outletId, resId, track, true, target, ctx));
  $("#zBackOutlets")?.addEventListener("click", () => ctx.back());
  $("#zH2H")?.addEventListener("click", () => openHeadToHead(outletId, [r.res_id], r.name));
  $("#zAllOutlets")?.addEventListener("click", () => showAllOutlets(outletId, r, box, track));
  photoEditor(outletId, r);
  $("#zTrackThis")?.addEventListener("click", (e) => {
    const b = e.currentTarget; b.disabled = true; b.textContent = "Adding…";
    Promise.resolve(track(r, true)).then((ok) => { if (ok) b.textContent = "Comparing ✓"; else { b.disabled = false; b.textContent = "Compare"; } });
  });
}

// Compass staff: every outlet of the brand this restaurant belongs to (Zomato), as a filterable table that can be downloaded
async function showAllOutlets(outletId, r, box, track, keep = {}) {
  const holder = box.querySelector("#zOutlets");
  if (!holder) return;
  holder.innerHTML = `<div class="card" style="margin:12px 0"><p class="muted">Reading every ${esc(r.name)} outlet from ${zName()}…</p></div>`;
  const spot = zPeek(outletId)?.spot;
  let d;
  try { d = await api(`${zBase(outletId)}/restaurants/${encodeURIComponent(r.res_id)}/outlets`, spot ? { spot: JSON.stringify(spot) } : {}); }
  catch (e) { holder.innerHTML = `<div class="card" style="margin:12px 0"><p class="login-error">${esc(userMessage(e))}</p></div>`; return; }
  const all = d.outlets || [];
  const delivering = all.filter((o) => !o.status).length;
  const cities = [...new Set(all.map((o) => o.city).filter(Boolean))].sort();
  const draw = () => {
    const q = (holder.querySelector("#zOutQ")?.value || "").trim().toLowerCase(), city = holder.querySelector("#zOutCity")?.value || "";
    const rows = all.filter((o) => (!city || o.city === city) && (!q || `${o.area} ${o.city} ${o.res_id}`.toLowerCase().includes(q)));
    holder.querySelector("#zOutBody").innerHTML = rows.map((o) => `<tr>
      <td>${esc(o.area)}</td><td>${esc(o.city)}</td><td class="num">${o.rating != null ? o.rating.toFixed(1) : "—"}</td>
      <td>${o.status ? `<span class="muted">${esc(o.status)}</span>` : `${esc(o.delivery_time)}${o.distance_km != null ? ` · ${o.distance_km} km` : ""}`}</td>
      <td><small class="muted">${esc(o.res_id)}</small></td><td><button class="btn light" data-zout="${esc(o.res_id)}">Open</button></td></tr>`).join("")
      || `<tr><td colspan="6" class="muted">No outlet matches.</td></tr>`;
    holder.querySelector("#zOutCount").textContent = `${rows.length} of ${all.length}`;
    holder.querySelectorAll("[data-zout]").forEach((b) => b.addEventListener("click", () => {
      const o = all.find((x) => x.res_id === b.dataset.zout);
      const cur = { q: holder.querySelector("#zOutQ")?.value || "", city: holder.querySelector("#zOutCity")?.value || "" };
      showMarketRestaurant(outletId, b.dataset.zout, track, false, box, { area: [o?.area, o?.city].filter(Boolean).join(", "),
        back: async () => { await showMarketRestaurant(outletId, r.res_id, track, false, box); showAllOutlets(outletId, r, box, track, { ...cur, scrollTo: b.dataset.zout }); } });
    }));
  };
  holder.innerHTML = `<div class="card" style="margin:12px 0">
    <div class="card-head"><h3>All ${esc(d.name || r.name)} outlets <small class="muted">${all.length} in total · ${delivering} deliver to this outlet's area${d.read_at ? ` · read ${timeAgo(d.read_at)}` : ""}</small></h3>
      <span class="btn-row"><input id="zOutQ" type="search" placeholder="Search area or id" style="height:32px">
        <select id="zOutCity"><option value="">All cities</option>${cities.map((c) => `<option>${esc(c)}</option>`).join("")}</select>
        <small class="muted" id="zOutCount"></small>
        <button class="btn light" id="zOutCsv" type="button">Download CSV</button><button class="btn light" id="zOutRefresh" type="button">Refresh</button></span></div>
    <div class="cp-scroll" style="max-height:420px"><table class="ov-table"><thead><tr><th>Area</th><th>City</th><th class="num">Rating</th><th>Delivery to this outlet</th><th>Res ID</th><th></th></tr></thead><tbody id="zOutBody"></tbody></table></div></div>`;
  if (keep.q) holder.querySelector("#zOutQ").value = keep.q;
  if (keep.city) holder.querySelector("#zOutCity").value = keep.city;
  holder.querySelector("#zOutQ").addEventListener("input", draw);
  holder.querySelector("#zOutCity").addEventListener("change", draw);
  holder.querySelector("#zOutRefresh").addEventListener("click", async () => {
    try { await api(`${zBase(outletId)}/restaurants/${encodeURIComponent(r.res_id)}/outlets`, { refresh: 1, ...(spot ? { spot: JSON.stringify(spot) } : {}) }); } catch (e) { /* the redraw below shows the error */ }
    showAllOutlets(outletId, r, box, track);
  });
  holder.querySelector("#zOutCsv").addEventListener("click", () => {
    const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const csv = ["Res ID,Area,City,Rating,Delivery to this outlet,Delivery time,Distance km", ...all.map((o) => [o.res_id, o.area, o.city, o.rating, o.status || "Delivers", o.delivery_time, o.distance_km].map(cell).join(","))].join("\n");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["﻿" + csv], { type: "text/csv" }));
    a.download = `${(d.name || r.name).replace(/[^\w]+/g, "-")}-outlets.csv`;
    a.click(); URL.revokeObjectURL(a.href);
  });
  draw();
  const back = keep.scrollTo && holder.querySelector(`[data-zout="${keep.scrollTo}"]`);
  holder.scrollIntoView({ block: "start" });
  if (back) back.scrollIntoView({ block: "center" });  // the row that was opened, so you can pick up where you left off
}

async function renderGoogleComp(page) {
  const d = await api(`/brands/${state.brandId}/competition`, { outlet_id: state.locationId });
  if (!d.configured) {
    page.innerHTML = `<div class="card empty-state">${icon("competitors")}<h3>Competition isn't switched on yet</h3>
      <p>It compares each outlet's Google rating with nearby restaurants. An admin needs to add a Google Places API key to the server.</p></div>`;
    return;
  }
  if (!singleId()) return renderCompetitionAll(page, d.outlets);
  const o = d.outlets[0];
  if (!o) { page.innerHTML = `<div class="card empty-state"><h3>Outlet not found</h3></div>`; return; }
  if (!o.place) return renderLocate(page, o);

  const me = o.place, comps = o.competitors;
  const gap = o.competitor_avg != null && me.rating != null ? me.rating - o.competitor_avg : null;
  const rows = [{ ...me, mine: true }, ...comps].sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0));
  page.innerHTML = `
    <div class="ov-tiles">
      <div class="ov-tile ${o.rank === 1 ? "" : o.rank ? "amber" : ""}"><span class="ov-tile-label">Rank nearby</span>
        <div class="ov-tile-value">${o.rank ? `#${o.rank}<small class="muted">of ${o.of}</small>` : "—"}</div>
        <span class="ov-tile-sub">${comps.length ? "by Google rating, among places you compare with" : "Add competitors to see your rank"}</span></div>
      <div class="ov-tile"><span class="ov-tile-label">Your Google rating</span>
        <div class="ov-tile-value">${me.rating != null ? me.rating.toFixed(1) : "—"}<small>★</small>${delta(me.rating_change, 1)}</div>
        <span class="ov-tile-sub">${inr.format(me.rating_count || 0)} ratings${me.new_ratings ? ` · +${inr.format(me.new_ratings)} this week` : ""}</span></div>
      <div class="ov-tile ${gap != null && gap < 0 ? "red" : ""}"><span class="ov-tile-label">vs competitors</span>
        <div class="ov-tile-value">${gap == null ? "—" : `${gap >= 0 ? "+" : "−"}${Math.abs(gap).toFixed(2)}`}</div>
        <span class="ov-tile-sub">${o.competitor_avg != null ? `their average is ${o.competitor_avg.toFixed(2)} ★` : "No competitors yet"}</span></div>
    </div>
    ${d.maps_key && me.lat != null ? `<div class="card comp-map-card">
      <div class="card-head"><h3>Around you</h3><span class="comp-legend"><i class="me"></i>You<i class="tracked"></i>Comparing<i class="suggested"></i>Suggested · 2 km</span></div>
      <div id="compMap" class="comp-map"></div></div>` : ""}
    <div class="card">
      <div class="card-head"><h3>You vs ${comps.length ? plural(comps.length, "competitor") : "nearby places"}</h3>
        <button class="btn light" id="relocate">Change our Google listing</button></div>
      <div class="cp-scroll"><table class="ov-table"><thead><tr><th>#</th><th>Place</th><th class="num">Rating</th><th class="num">Ratings</th>
        <th class="num">This week</th><th class="num">Price for two</th><th>Today</th><th>Services</th><th class="num">Distance</th><th></th></tr></thead><tbody>
        ${rows.map((p, i) => {
          const later = !p.mine && p.today?.close != null && me.today?.close != null && p.today.close > me.today.close;
          const closed = p.status && p.status !== "OPERATIONAL";
          return `<tr class="cp-click ${p.mine ? "comp-me" : ""}" data-place="${esc(p.place_id)}"><td><span class="rank ${i < 3 ? "top" : ""}">${i + 1}</span></td>
          <td><strong>${esc(p.name)}${p.mine ? ' <em class="comp-you">You</em>' : ""}${closed ? ` <em class="comp-closed">${p.status === "CLOSED_PERMANENTLY" ? "Closed" : "Temporarily closed"}</em>` : ""}</strong>
            <small class="muted">${esc(p.address || "")}</small></td>
          <td class="num">${gRating(p)} ${delta(p.rating_change, 1)}</td><td class="num">${inr.format(p.rating_count || 0)}</td>
          <td class="num">${p.new_ratings ? `+${inr.format(p.new_ratings)}` : '<span class="muted">—</span>'}</td>
          <td class="num">${p.price_range ? esc(p.price_range) : '<span class="muted">—</span>'}</td>
          <td class="comp-hours ${later ? "ov-bad" : ""}" title="${esc((p.week || []).join("\n"))}">${todayHours(p.today)}${later ? "<small>open later than you</small>" : ""}</td>
          <td><div class="comp-svcs">${services(p.services)}</div></td>
          <td class="num">${p.mine ? "" : km(p.distance_m)}</td>
          <td class="num">${p.mine ? "" : `<button class="btn light" data-untrack="${esc(p.place_id)}">Remove</button>`}</td></tr>`;
        }).join("")}
      </tbody></table></div>
      ${comps.length ? "" : `<p class="muted" style="margin:12px 0 0">No competitors yet. Use "Suggest nearby" below, or add one by name.</p>`}
    </div>
    <div class="card" style="margin-top:16px">
      <div class="card-head"><h3>Add competitors</h3><span class="muted">up to ${d.max_tracked} per outlet</span></div>
      <div class="comp-add">
        <button class="btn blue" id="suggest">Suggest nearby</button>
        <form id="compSearch" class="comp-search"><input name="q" placeholder="Or search by name, e.g. Behrouz Biryani"><button class="btn light">Search</button></form>
      </div>
      <p class="login-error" id="compError"></p>
      <div id="compResults"></div>
    </div>`;

  const err = (e) => { $("#compError").textContent = userMessage(e); };
  let mapP = Promise.resolve(null);
  const show = (list) => {
    mapP.then((m) => m?.addSuggestions(list));
    $("#compResults").innerHTML = list.length ? list.map((p) => `<div class="comp-result">
        <span><strong>${esc(p.name)}</strong><small class="muted">${esc(p.address || "")}</small></span>
        <span class="num">${gRating(p)}<small class="muted">${inr.format(p.rating_count || 0)} ratings · ${km(p.distance_m)}</small></span>
        <button class="btn ${p.tracked ? "light" : "blue"}" data-track="${esc(p.place_id)}" ${p.tracked ? "disabled" : ""}>${p.tracked ? "Comparing" : "Compare"}</button></div>`).join("")
      : `<p class="muted">Nothing found.</p>`;
  };
  const trackBtn = async (pid, on) => {
    try { await apiJSON(`/brands/${state.brandId}/competition/${o.outlet_id}/track`, "POST", { place_id: pid, tracked: on }); render(); }
    catch (e) { err(e); }
  };
  $("#suggest").addEventListener("click", async (e) => {
    e.target.disabled = true; $("#compError").textContent = "";
    try { show(await apiJSON(`/brands/${state.brandId}/competition/${o.outlet_id}/suggest`, "POST", {})); } catch (x) { err(x); }
    e.target.disabled = false;
  });
  $("#compSearch").addEventListener("submit", async (e) => {
    e.preventDefault(); $("#compError").textContent = "";
    try { show(await apiJSON(`/brands/${state.brandId}/competition/${o.outlet_id}/search`, "POST", { q: e.target.q.value })); } catch (x) { err(x); }
  });
  $("#compResults").addEventListener("click", (e) => { const b = e.target.closest("[data-track]"); if (b) trackBtn(b.dataset.track, true); });
  page.querySelectorAll("[data-untrack]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); trackBtn(b.dataset.untrack, false); }));
  // click a row: what Google's reviewers say about that place, read live
  page.querySelectorAll("[data-place]").forEach((tr) => tr.addEventListener("click", async () => {
    const open = tr.nextElementSibling?.classList.contains("comp-detail");
    page.querySelectorAll(".comp-detail").forEach((d) => d.remove());
    if (open) return;
    tr.insertAdjacentHTML("afterend", `<tr class="comp-detail"><td colspan="11"><p class="muted">Loading what reviewers say…</p></td></tr>`);
    const cell = tr.nextElementSibling.firstElementChild;
    try {
      const r = await api(`/brands/${state.brandId}/competition/${o.outlet_id}/places/${encodeURIComponent(tr.dataset.place)}/reviews`);
      cell.innerHTML = `${r.summary ? `<div class="comp-summary"><span class="ov-tile-label">What reviewers say · summarised by Google</span><p>${esc(r.summary)}</p></div>`
          : '<p class="muted">Google has no review summary for this place yet.</p>'}
        ${r.reviews.map((v) => `<div class="comp-review"><span>${v.rating != null ? `${v.rating} ★` : ""} <strong>${esc(v.author)}</strong> <small class="muted">${esc(v.when)}</small></span>
          <p>${esc(v.text)}</p></div>`).join("")}`;
    } catch (e) { cell.innerHTML = `<p class="login-error">${esc(userMessage(e))}</p>`; }
  }));
  $("#relocate").addEventListener("click", () => renderLocate(page, o));
  if ($("#compMap")) {
    mapP = drawCompMap($("#compMap"), d.maps_key, me, comps, (pid) => trackBtn(pid, true))
      .catch((e) => { $("#compMap").innerHTML = `<p class="muted" style="padding:16px">${esc(userMessage(e))}</p>`; return null; });
  }
}

function renderCompetitionAll(page, outlets) {
  page.innerHTML = `<div class="card">
    <div class="card-head"><h3>Where each outlet stands</h3><span class="muted">Google rating vs the places each outlet compares with · click an outlet to open it</span></div>
    <div class="cp-scroll"><table class="ov-table"><thead><tr><th>Outlet</th><th class="num">Your rating</th><th class="num">Competitors avg</th>
      <th class="num">Rank</th><th class="num">Comparing</th></tr></thead><tbody>
      ${outlets.map((o) => {
        const behind = o.place?.rating != null && o.competitor_avg != null && o.place.rating < o.competitor_avg;
        return `<tr class="cp-click" data-outlet="${o.outlet_id}"><td><strong>${esc(o.name)}</strong><small class="muted">${esc(o.city || "")}</small></td>
          <td class="num ${behind ? "ov-bad" : ""}">${o.place ? gRating(o.place) : '<span class="muted">Not set up</span>'}</td>
          <td class="num">${o.competitor_avg != null ? `${o.competitor_avg.toFixed(2)} ★` : '<span class="muted">—</span>'}</td>
          <td class="num">${o.rank ? `#${o.rank} of ${o.of}` : '<span class="muted">—</span>'}</td>
          <td class="num">${o.competitors.length || '<span class="muted">0</span>'}</td></tr>`;
      }).join("")}
    </tbody></table></div></div>`;
  page.querySelectorAll("[data-outlet]").forEach((r) => r.addEventListener("click", () => {
    state.locationId = r.dataset.outlet; showSelectedOutlet(); render();
  }));
}

// step one for an outlet: pick which Google Maps listing is its own
async function renderLocate(page, o) {
  page.innerHTML = `<div class="card">
    <div class="card-head"><h3>Find ${esc(o.name)} on Google</h3></div>
    <p class="muted" style="margin-top:0">Pick this outlet's own Google Maps listing. Competitors are found around it.</p>
    <form id="locSearch" class="comp-search"><input name="q" placeholder="Search a different name or address"><button class="btn light">Search</button></form>
    <p class="login-error" id="compError"></p><div id="compResults"><p class="muted">Searching…</p></div></div>`;
  const run = async (q) => {
    $("#compError").textContent = "";
    try {
      const r = await apiJSON(`/brands/${state.brandId}/competition/${o.outlet_id}/locate`, "POST", q ? { q } : {});
      if (!q) $("#locSearch").q.placeholder = r.query;
      $("#compResults").innerHTML = r.results.length ? r.results.map((p) => `<div class="comp-result">
          <span><strong>${esc(p.name)}</strong><small class="muted">${esc(p.address || "")}</small></span>
          <span class="num">${gRating(p)}<small class="muted">${inr.format(p.rating_count || 0)} ratings</small></span>
          <button class="btn blue" data-pick="${esc(p.place_id)}">This is us</button></div>`).join("")
        : `<p class="muted">No match. Try the outlet's name with its area or street.</p>`;
    } catch (e) { $("#compError").textContent = userMessage(e); $("#compResults").innerHTML = ""; }
  };
  $("#locSearch").addEventListener("submit", (e) => { e.preventDefault(); run(e.target.q.value.trim()); });
  $("#compResults").addEventListener("click", async (e) => {
    const b = e.target.closest("[data-pick]");
    if (!b) return;
    b.disabled = true;
    try { await apiJSON(`/brands/${state.brandId}/competition/${o.outlet_id}/locate`, "POST", { place_id: b.dataset.pick }); render(); }
    catch (x) { $("#compError").textContent = userMessage(x); b.disabled = false; }
  });
  run("");
}

function renderComingSoon(page, module) {
  page.innerHTML = `<div class="card empty-state">${icon(module)}<h3>${esc(moduleName(module))} is coming soon</h3>
    <p>This module is enabled for ${esc(state.config.brand.name)} but has no data source connected yet.</p></div>`;
}

// ---------- client management (staff) ----------
const ID_TABS = [{ code: "zomato", label: "Zomato" }, { code: "swiggy", label: "Swiggy" }, { code: "google", label: "Google" }];

async function renderClients(page) {
  $("#pageTitle").textContent = "Clients";
  $("#pageSub").textContent = "Add clients, give them their Zomato / Swiggy / Google IDs and their logins";
  const data = await api("/staff/clients");
  const u = data.unassigned_ids;
  page.innerHTML = `
    <div class="stat-strip">
      <div class="card kpi"><span class="kpi-label">Clients</span><div class="kpi-value">${data.clients.length}</div></div>
      ${ID_TABS.map((t) => `<div class="card kpi"><span class="kpi-label">${t.label} IDs not assigned</span><div class="kpi-value">${inr.format(u[t.code])}</div></div>`).join("")}
    </div>
    <div class="card">
      <div class="card-head">
        <h3>All clients</h3>
        <div class="btn-row">
          <select id="clientTeam" title="Show one team's clients">${[["all", "All teams"], ...TEAMS, ["", "No team"]].map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select>
          <input id="clientSearch" type="search" placeholder="Search clients…">
          <button class="btn blue" id="addClientBtn">${icon("plus")} Add client</button>
        </div>
      </div>
      <form class="form-row add-client" id="addClientForm" hidden>
        <label>Client (company) name<input name="name" required placeholder="e.g. Massive Restaurants Pvt Ltd"></label>
        <label>Contact person<input name="contact_name"></label>
        <label>Email<input name="contact_email" type="email"></label>
        <label>Phone<input name="contact_phone"></label>
        <label>Team<select name="team">${teamOptions("")}</select></label>
        <button class="btn blue" type="submit">Create client</button>
      </form>
      <div class="table-wrap"><table class="clients-table">
        <thead><tr><th>Client</th><th>Team</th><th>Contact</th><th class="num">Brands</th><th class="num">Logins</th>
          ${ID_TABS.map((t) => `<th class="num">${platformPill(t.code)}</th>`).join("")}<th title="Read this client's live menus every few minutes for out-of-stock items. Untick to stop the requests"><label style="display:flex;gap:6px;align-items:center;cursor:pointer"><input type="checkbox" id="oosAll" title="Select or unselect all clients shown"> Stock-out tracking</label></th><th>Status</th></tr></thead>
        <tbody id="clientRows"></tbody>
      </table></div>
    </div>`;
  const draw = (q = "") => {
    const team = $("#clientTeam").value;
    const rows = data.clients.filter((c) => (team === "all" || c.team === team) && (!q || `${c.name} ${c.contact_name} ${c.contact_email}`.toLowerCase().includes(q)));
    $("#clientRows").innerHTML = rows.length ? rows.map((c) => `<tr class="click-row" data-id="${c.id}">
        <td><b>${esc(c.name)}</b></td><td><select class="teamPick" data-team="${c.id}" title="Move ${esc(c.name)} to a team">${teamOptions(c.team)}</select></td><td class="muted">${esc([c.contact_name, c.contact_email].filter(Boolean).join(" · "))}</td>
        <td class="num">${c.brands}</td><td class="num">${c.users}</td>
        ${ID_TABS.map((t) => `<td class="num">${c.ids[t.code]}</td>`).join("")}
        <td style="text-align:center"><input type="checkbox" class="oosToggle" data-oos="${c.id}" ${c.stockout_tracking ? "checked" : ""} title="Stock-out tracking on or off"></td>
        <td>${c.is_active ? '<span class="status replied">active</span>' : '<span class="status pending">inactive</span>'}</td></tr>`).join("")
      : `<tr><td colspan="10" class="muted" style="text-align:center;padding:24px">${data.clients.length ? "No clients match" : "No clients yet. Click Add client."}</td></tr>`;
    shown = rows;
    syncAll();
  };
  let shown = [];
  const syncAll = () => { const all = $("#oosAll"); if (all) { all.checked = shown.length > 0 && shown.every((c) => c.stockout_tracking); all.indeterminate = shown.some((c) => c.stockout_tracking) && !all.checked; } };
  draw();
  $("#clientSearch").addEventListener("input", (e) => draw(e.target.value.toLowerCase()));
  $("#clientTeam").addEventListener("change", () => draw($("#clientSearch").value.toLowerCase()));
  $("#clientRows").addEventListener("change", async (e) => {
    const pick = e.target.closest(".teamPick");
    if (pick) {  // saved at once; the row stays where it is, so several can be moved one after another
      const c = data.clients.find((x) => String(x.id) === pick.dataset.team);
      pick.disabled = true;
      try {
        c.team = (await apiJSON(`/staff/clients/${c.id}`, "PATCH", { team: pick.value })).team;
        toast(c.team ? `${c.name} moved to ${pick.selectedOptions[0].text}` : `${c.name}: no team`);
      } catch (err) { toast(userMessage(err)); }
      pick.value = c.team;
      pick.disabled = false;
      return;
    }
    const box = e.target.closest(".oosToggle");
    if (!box) return;
    const c = data.clients.find((x) => String(x.id) === box.dataset.oos);
    try {
      await apiJSON(`/staff/clients/${c.id}`, "PATCH", { stockout_tracking: box.checked });
      c.stockout_tracking = box.checked;
      toast(`${c.name}: stock-out tracking ${box.checked ? "on" : "off"}`);
      syncAll();
    } catch (err) { box.checked = !box.checked; toast(userMessage(err)); }
  });
  $("#oosAll").addEventListener("change", async (e) => {  // every client the list shows (the search narrows it), in one go
    const on = e.target.checked;
    const todo = shown.filter((c) => c.stockout_tracking !== on);
    if (todo.length && !confirm(`Switch stock-out tracking ${on ? "ON" : "OFF"} for ${todo.length} client${todo.length === 1 ? "" : "s"}?`)) { syncAll(); return; }
    let failed = 0;
    for (const c of todo) {
      try { await apiJSON(`/staff/clients/${c.id}`, "PATCH", { stockout_tracking: on }); c.stockout_tracking = on; } catch { failed += 1; }
    }
    draw($("#clientSearch").value.toLowerCase());
    toast(failed ? `${todo.length - failed} changed, ${failed} failed` : `Stock-out tracking ${on ? "on" : "off"} for ${todo.length} client${todo.length === 1 ? "" : "s"}`);
  });
  $("#clientRows").addEventListener("click", (e) => { if (e.target.closest(".oosToggle, .teamPick")) return; const tr = e.target.closest("[data-id]"); if (tr) location.hash = `#/clients/${tr.dataset.id}`; });
  $("#addClientBtn").addEventListener("click", () => { $("#addClientForm").hidden = !$("#addClientForm").hidden; $("#addClientForm [name=name]").focus(); });
  $("#addClientForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const c = await apiJSON("/staff/clients", "POST", Object.fromEntries(new FormData(e.target)));
      toast(`${c.name} created. Now assign its IDs.`);
      location.hash = `#/clients/${c.id}`;
    } catch (err) { toast(userMessage(err)); }
  });
}

const clientView = { platform: "zomato", avail: { q: "", page: 1, sel: new Set() }, owned: { q: "", page: 1, sel: new Set() } };

async function renderClient(page, clientId) {
  const c = await api(`/staff/clients/${clientId}`);
  $("#pageTitle").textContent = c.name;
  $("#pageSub").innerHTML = `<a href="#/clients">← All clients</a> · ${c.brands} brands · ${c.users} logins`;
  page.innerHTML = `
    <div class="card" style="margin-bottom:16px">
      <div class="card-head"><h3>Client details</h3></div>
      <form class="form-row" id="clientForm">
        <label>Client name<input name="name" value="${esc(c.name)}" required></label>
        <label>Contact person<input name="contact_name" value="${esc(c.contact_name)}"></label>
        <label>Email<input name="contact_email" type="email" value="${esc(c.contact_email)}"></label>
        <label>Phone<input name="contact_phone" value="${esc(c.contact_phone)}"></label>
        <label>Team<select name="team">${teamOptions(c.team)}</select></label>
        <label style="flex:1 1 320px">Report emails<input name="report_emails" value="${esc(c.report_emails)}" placeholder="${esc(c.contact_email || "owner@…, manager@…")}" title="Who gets the daily review email, separated by commas. Leave empty to use the email above."></label>
        <label class="check"><input type="checkbox" name="is_active" ${c.is_active ? "checked" : ""}> Active</label>
        <label class="check" title="Yesterday's sales report to the phone above, each morning once Zomato and Swiggy figures are in"><input type="checkbox" name="daily_report" ${c.daily_report ? "checked" : ""}> Daily sales report on WhatsApp</label>
        <label class="check" title="Yesterday's 1–2★ reviews and complaints, and the dishes they name, to the email above, each day at 10:00"><input type="checkbox" name="review_report" ${c.review_report ? "checked" : ""}> Daily review report by email</label>
        <label class="check" title="Read this client's live menus every few minutes to record items going out of stock. Off = no requests are made for them"><input type="checkbox" name="stockout_tracking" ${c.stockout_tracking ? "checked" : ""}> Stock-out tracking</label>
        <button class="btn blue" type="submit">Save</button>
        <button class="btn light" type="button" id="reportTest">Send test report</button>
      </form>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-head"><h3>Pages ${esc(c.name)} can see</h3><button class="btn blue" id="pagesSave">Save pages</button></div>
      <p class="muted" style="margin:0 0 12px">Untick a page to take it off ${esc(c.name)}'s sidebar and block it for all their logins. Overview is always on. You (staff) still see every page, marked "hidden".</p>
      <div class="page-picks" id="pagePicks">${["Reputation", "Aggregator management"].map((g) => `<div><div class="pp-group">${g}</div>
        ${c.page_choices.filter((p) => p.group === g).map((p) => `<label class="check"><input type="checkbox" data-page="${p.code}" ${c.hidden_pages.includes(p.code) ? "" : "checked"}> ${esc(p.name)}</label>`).join("")}</div>`).join("")}</div>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="card-head">
        <h3>Platform IDs</h3>
        <div class="segmented" id="idTabs">${ID_TABS.map((t) => `<button data-p="${t.code}" class="${t.code === clientView.platform ? "active" : ""}">${t.label} · ${c.ids[t.code]}</button>`).join("")}</div>
      </div>
      <p class="muted" style="margin:0 0 12px">Only IDs assigned here can be mapped to ${esc(c.name)}'s stores. Left: IDs no client owns yet. Right: ${esc(c.name)}'s IDs.</p>
      <div class="ids-cols">
        <div class="ids-box">
          <div class="ids-head"><b>Available</b><span class="muted" id="availCount"></span></div>
          <div class="btn-row"><input type="search" id="availSearch" placeholder="Search name, area, city or ID…"></div>
          <div class="btn-row ids-actions"><label class="check"><input type="checkbox" id="availAll"> Select page</label>
            <button class="btn blue" id="assignBtn" disabled>Assign →</button></div>
          <div class="id-list" id="availList"></div>
          <div class="ids-pager" id="availPager"></div>
        </div>
        <div class="ids-box">
          <div class="ids-head"><b>${esc(c.name)}'s IDs</b><span class="muted" id="ownedCount"></span></div>
          <div class="btn-row"><input type="search" id="ownedSearch" placeholder="Search this client's IDs…"></div>
          <div class="btn-row ids-actions"><label class="check"><input type="checkbox" id="ownedAll"> Select page</label>
            <button class="btn light" id="removeBtn" disabled>← Remove</button></div>
          <div class="id-list" id="ownedList"></div>
          <div class="ids-pager" id="ownedPager"></div>
        </div>
      </div>
    </div>

    <div class="grid cols-2-even">
      <div class="card">
        <div class="card-head"><h3>Logins</h3><div class="btn-row"><a class="btn light" href="#/billing/${clientId}">Plan &amp; billing</a><a class="btn light" href="#/team/${clientId}">Manage team</a><a class="btn light" href="#/alert-settings/${clientId}">Alerts settings</a></div></div>
        <table><thead><tr><th>Login</th><th>Role</th><th>Last login</th></tr></thead>
          <tbody>${c.user_list.length ? c.user_list.map((u) => `<tr>
            <td><b>${esc(u.username)}</b><br><span class="muted">${esc([u.name, u.email].filter(Boolean).join(" · "))}</span>${u.is_active ? "" : ' <span class="status pending">disabled</span>'}</td>
            <td>${esc(TEAM_ROLES[u.role] || u.role)}</td>
            <td class="muted">${u.last_login ? timeAgo(u.last_login) : "never"}</td></tr>`).join("")
            : `<tr><td colspan="3" class="muted">No logins yet. Use Manage team to add one so ${esc(c.name)} can sign in.</td></tr>`}</tbody></table>
      </div>
      <div class="card">
        <div class="card-head"><h3>Brands</h3><a class="btn light" href="#/setup" id="newBrandForClient">${icon("plus")} New brand</a></div>
        <table><thead><tr><th>Brand</th><th>Industry</th><th class="num">Stores</th><th></th></tr></thead>
          <tbody>${c.brand_list.length ? c.brand_list.map((b) => `<tr><td><b>${esc(b.name)}</b></td><td class="muted">${esc(b.industry)}</td>
            <td class="num">${b.stores}</td><td><button class="btn light" data-open-brand="${b.id}">Map stores</button></td></tr>`).join("")
            : `<tr><td colspan="4" class="muted">No brands yet. ${esc(c.name)} can create them after logging in, or you can with New brand.</td></tr>`}</tbody></table>
      </div>
    </div>`;

  // details
  $("#clientForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      await apiJSON(`/staff/clients/${clientId}`, "PATCH", { ...Object.fromEntries(f), is_active: f.get("is_active") === "on", daily_report: f.get("daily_report") === "on", review_report: f.get("review_report") === "on", stockout_tracking: f.get("stockout_tracking") === "on" });
      toast("Client saved"); renderClient(page, clientId);
    } catch (err) { toast(userMessage(err)); }
  });
  $("#pagesSave").addEventListener("click", async (e) => {
    const hidden = [...$("#pagePicks").querySelectorAll("[data-page]")].filter((x) => !x.checked).map((x) => x.dataset.page);
    e.target.disabled = true;
    try {
      await apiJSON(`/staff/clients/${clientId}`, "PATCH", { hidden_pages: hidden });
      toast(hidden.length ? `Saved: ${hidden.length} page${hidden.length > 1 ? "s" : ""} hidden from ${c.name}` : `Saved: ${c.name} sees every page`);
    } catch (err) { toast(userMessage(err)); }
    e.target.disabled = false;
  });
  $("#reportTest").addEventListener("click", async (e) => {
    const phone = prompt("Send yesterday's report on WhatsApp to which number? (use your own to check it)");
    if (!phone) return;
    e.target.disabled = true;
    try {
      const r = await apiJSON(`/staff/clients/${clientId}/daily-report-test`, "POST", { phone });
      toast(`Test report for ${r.brand} sent`);
    } catch (err) { toast(userMessage(err)); }
    e.target.disabled = false;
  });

  // ids
  const side = (key) => ({
    list: $(`#${key}List`), count: $(`#${key}Count`), pager: $(`#${key}Pager`), all: $(`#${key}All`),
    btn: key === "avail" ? $("#assignBtn") : $("#removeBtn"), state: clientView[key],
    scope: key === "avail" ? "available" : "owned",
  });
  const sides = { avail: side("avail"), owned: side("owned") };
  const updateBtn = (s) => { s.btn.disabled = !s.state.sel.size; s.btn.textContent = s.btn.id === "assignBtn"
    ? (s.state.sel.size ? `Assign ${s.state.sel.size} →` : "Assign →") : (s.state.sel.size ? `← Remove ${s.state.sel.size}` : "← Remove"); };
  const load = async (key) => {
    const s = sides[key];
    const res = await api(`/staff/clients/${clientId}/ids/${clientView.platform}`, { scope: s.scope, q: s.state.q, page: s.state.page });
    s.count.textContent = ` · ${inr.format(res.total)}`;
    s.all.checked = false;
    s.list.innerHTML = res.results.length ? res.results.map((r) => {
      const locked = key === "owned" && r.store;
      return `<label class="id-row ${r.is_active ? "" : "inactive"}">
        <input type="checkbox" value="${esc(r.id)}" ${locked ? "disabled" : ""} ${s.state.sel.has(r.id) ? "checked" : ""}>
        <span><b>${esc(r.name)}</b> <span class="muted">${esc([r.extra, r.city].filter(Boolean).join(", "))}</span>
          ${r.store ? `<br><small class="muted">used by ${esc(r.store)}</small>` : ""}${r.is_active ? "" : '<br><small class="warn">inactive</small>'}</span>
        ${r.is_dining == null ? "" : `<button type="button" class="btn light" data-dining="${esc(r.id)}" data-on="${r.is_dining ? 1 : 0}" title="Mark this id as a dine-in listing">${r.is_dining ? "Dining ✓" : "Dining"}</button>`}
        <code>${esc(r.id)}</code></label>`;
    }).join("") : `<p class="muted" style="padding:10px">${s.state.q ? "Nothing matches." : key === "avail" ? "No unassigned IDs left." : "No IDs assigned yet. Pick from the left."}</p>`;
    s.pager.innerHTML = res.pages > 1 ? `<button class="btn light" data-pg="-1" ${res.page <= 1 ? "disabled" : ""}>‹</button>
      <span class="muted">page ${res.page} / ${res.pages}</span><button class="btn light" data-pg="1" ${res.page >= res.pages ? "disabled" : ""}>›</button>` : "";
    updateBtn(s);
  };
  for (const [key, s] of Object.entries(sides)) {
    let t;
    $(`#${key}Search`).value = s.state.q;
    $(`#${key}Search`).addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { s.state.q = e.target.value.trim(); s.state.page = 1; load(key); }, 250); });
    s.list.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-dining]"); if (!b) return;
      e.preventDefault();
      try { await apiJSON(`/staff/clients/${clientId}/ids/${clientView.platform}`, "POST", { op: "dining", ids: [b.dataset.dining], value: b.dataset.on !== "1" }); load(key); }
      catch (err) { toast(userMessage(err)); }
    });
    s.list.addEventListener("change", (e) => { const cb = e.target; if (cb.type !== "checkbox") return; cb.checked ? s.state.sel.add(cb.value) : s.state.sel.delete(cb.value); updateBtn(s); });
    s.all.addEventListener("change", () => { s.list.querySelectorAll("input:not(:disabled)").forEach((cb) => { cb.checked = s.all.checked; cb.checked ? s.state.sel.add(cb.value) : s.state.sel.delete(cb.value); }); updateBtn(s); });
    s.pager.addEventListener("click", (e) => { const b = e.target.closest("[data-pg]"); if (!b) return; s.state.page += Number(b.dataset.pg); load(key); });
    s.btn.addEventListener("click", async () => {
      try {
        const res = await apiJSON(`/staff/clients/${clientId}/ids/${clientView.platform}`, "POST", { op: key === "avail" ? "assign" : "remove", ids: [...s.state.sel] });
        toast(res.message); s.state.sel.clear(); renderClient(page, clientId);
      } catch (err) { toast(userMessage(err)); }
    });
  }
  $("#idTabs").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    clientView.platform = b.dataset.p;
    for (const key of ["avail", "owned"]) Object.assign(clientView[key], { q: "", page: 1, sel: new Set() });
    renderClient(page, clientId);
  });
  load("avail"); load("owned");

  // brands
  page.querySelectorAll("[data-open-brand]").forEach((b) => b.addEventListener("click", async () => {
    $("#brandSelect").value = b.dataset.openBrand;
    location.hash = "#/setup";
    await loadBrand(Number(b.dataset.openBrand));
  }));
  $("#newBrandForClient").addEventListener("click", (e) => {
    e.preventDefault(); setup.newBrandClientId = clientId; location.hash = "#/setup";
  });
}

// ---------- login, user menu, viewer lock ----------
// sign-in screens share one split layout: brand panel on the left, the form on the right
function loginShell(form) {
  return `
    <div class="login-screen" id="loginScreen">
      <aside class="login-brand">
        <span class="brand-logo login-logo"><img class="brand-mark" src="assets/logo-mark.svg" alt="">Compass<small>by codeonto</small></span>
        <div class="login-pitch">
          <span class="login-eyebrow"><i></i>Live monitoring for restaurant brands</span>
          <h1>Every outlet, every platform, <span>one dashboard.</span></h1>
          <p>Reviews, complaints, uptime, payouts and item sales from Zomato, Swiggy and Google, in one place.</p>
          <div class="login-feats">
            <div><b>⭐ Reviews &amp; complaints</b><span>Reply before they cost you ratings</span></div>
            <div><b>📡 Store uptime</b><span>Know the moment an outlet goes offline</span></div>
            <div><b>📦 Stock-outs</b><span>Catch items that run out mid-service</span></div>
            <div><b>💸 Payouts</b><span>Reconcile every cycle, no spreadsheets</span></div>
          </div>
          <div class="login-sample" aria-hidden="true">
            <span class="dot"></span>
            <div><b>Outlet offline on Zomato</b><small>Example alert · sent on WhatsApp and email</small></div>
            <em>Alert</em>
          </div>
        </div>
        <div class="login-platforms">
          <small>Works with</small>
          <img src="assets/zomato.png" alt="Zomato"><img src="assets/swiggy.png" alt="Swiggy"><img src="assets/google.png" alt="Google">
        </div>
      </aside>
      <main class="login-main">
        <form class="login-card" id="loginForm">
          <span class="brand-logo login-logo login-logo-sm"><img class="brand-mark" src="assets/logo-mark.svg" alt="">Compass<small>by codeonto</small></span>
          ${form}
        </form>
      </main>
    </div>`;
}

function showLogin() {
  if ($("#loginScreen")) return;
  document.body.insertAdjacentHTML("beforeend", loginShell(`
        <div class="login-head"><h2>Welcome back</h2><p class="login-note">Sign in to see how your outlets are doing today.</p></div>
        <label>Username<input name="username" autocomplete="username" placeholder="you@brand.com" required autofocus></label>
        <label>Password<input name="password" type="password" autocomplete="current-password" placeholder="Your password" required></label>
        <p class="login-error" id="loginError"></p>
        <button class="btn blue login-submit" type="submit">Sign in</button>
        <button class="login-link" type="button" id="otpLink">Email me a login code instead</button>
        <button class="login-link" type="button" id="forgotLink">Forgot password?</button>`));
  $("#forgotLink").addEventListener("click", showForgot);
  $("#otpLink").addEventListener("click", () => showOtp());
  $("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = new FormData(e.target);
    try {
      await api("/auth/me").catch(() => null);  // sets the CSRF cookie
      await apiJSON("/auth/login", "POST", { username: f.get("username"), password: f.get("password") });
      try { sessionStorage.setItem("snapAfterLogin", "1"); } catch { /* no storage: no snapshot this time */ }
      location.reload();
    } catch (err) { $("#loginError").textContent = userMessage(err); }
  });
}

function showLoginCard(title, fields, submit) {
  $("#loginScreen")?.remove();
  document.body.insertAdjacentHTML("beforeend", loginShell(`
        <div class="login-head"><h2>${title}</h2></div>
        ${fields}
        <p class="login-error" id="loginError"></p>
        <button class="btn blue login-submit" type="submit">${submit}</button>
        <button class="login-link" type="button" id="backToLogin">Back to sign in</button>`));
  $("#backToLogin").addEventListener("click", () => {
    history.replaceState(null, "", location.pathname);  // drop any reset link so signing in doesn't return to it
    $("#loginScreen").remove();
    showLogin();
  });
}

// sign in with a 6-digit code emailed to the account: step 1 asks for the email, step 2 for the code
function showOtp(identifier = "") {
  if (!identifier) {
    showLoginCard("Sign in with a code", `
      <p class="login-note">Enter the email on your Codeonto login and we'll send you a 6-digit code.</p>
      <label>Email<input name="identifier" type="email" autocomplete="email" placeholder="you@brand.com" required autofocus></label>`, "Email me a code");
    $("#loginForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = e.target.querySelector('[type="submit"]'); btn.disabled = true;
      const who = new FormData(e.target).get("identifier").trim();
      try { await apiJSON("/auth/otp/request", "POST", { identifier: who }); showOtp(who); }
      catch (err) { $("#loginError").textContent = userMessage(err); btn.disabled = false; }
    });
    return;
  }
  showLoginCard("Enter your code", `
    <p class="login-note">If <b>${esc(identifier)}</b> has a Codeonto login, a 6-digit code is on its way. It expires in 10 minutes.</p>
    <label>Code<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9 ]{6,7}" maxlength="7" placeholder="123456" required autofocus></label>
    <button class="login-link" type="button" id="otpResend">Send a new code</button>`, "Sign in");
  $("#otpResend").addEventListener("click", async (e) => {
    e.target.disabled = true;
    try { await apiJSON("/auth/otp/request", "POST", { identifier }); toast("If you can ask for another one, a new code is on its way (one a minute)."); }
    catch (err) { toast(userMessage(err)); }
    setTimeout(() => { e.target.disabled = false; }, 60000);
  });
  $("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = e.target.querySelector('[type="submit"]'); btn.disabled = true;
    try {
      await api("/auth/me").catch(() => null);  // sets the CSRF cookie
      await apiJSON("/auth/otp/verify", "POST", { identifier, code: new FormData(e.target).get("code") });
      try { sessionStorage.setItem("snapAfterLogin", "1"); } catch { /* no storage: no snapshot this time */ }
      location.reload();
    } catch (err) { $("#loginError").textContent = userMessage(err); btn.disabled = false; }
  });
}

function showForgot() {
  showLoginCard("Forgot password", `
    <p class="login-note">Enter your username or email and we'll send you a link to choose a new password.</p>
    <label>Username or email<input name="identifier" autocomplete="username" required autofocus></label>`, "Send reset link");
  $("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target, btn = form.querySelector('[type="submit"]');
    btn.disabled = true;
    try {
      await apiJSON("/auth/password/forgot", "POST", { identifier: new FormData(form).get("identifier") });
      form.querySelector("label").remove();
      btn.remove();
      form.querySelector(".login-note").textContent = "If that login has an email address, a reset link is on its way. It expires in 1 hour, so check your spam folder if you don't see it.";
    } catch (err) { $("#loginError").textContent = userMessage(err); btn.disabled = false; }
  });
}

function showReset(uid, token) {
  showLoginCard("Choose a new password", `
    <label>New password<input name="next" type="password" autocomplete="new-password" required autofocus></label>
    <label>Confirm new password<input name="confirm" type="password" autocomplete="new-password" required></label>`, "Save password");
  $("#loginForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target, f = new FormData(form), error = $("#loginError"), btn = form.querySelector('[type="submit"]');
    error.textContent = "";
    if (f.get("next") !== f.get("confirm")) { error.textContent = "The passwords don't match"; return; }
    btn.disabled = true;
    try {
      await apiJSON("/auth/password/reset", "POST", { uid, token, new_password: f.get("next") });
      history.replaceState(null, "", location.pathname);
      form.querySelectorAll("label").forEach((l) => l.remove());
      btn.remove();
      form.querySelector("h2").insertAdjacentHTML("afterend", '<p class="login-note">Your password has been changed. You can sign in with it now.</p>');
    } catch (err) { error.textContent = userMessage(err); btn.disabled = false; }
  });
}

function renderUser() {
  const btn = $("#userBtn"), menu = $("#userMenu"), me = state.me;
  btn.textContent = me.name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  btn.title = me.name;
  const org = me.client ? `${me.client.name} · ${TEAM_ROLES[me.role] || me.role || ""}` : "Codeonto staff";
  menu.innerHTML = `
    <div class="user-pop-head"><b>${esc(me.name)}</b><span class="muted">${esc(org)}</span></div>
    <a class="user-pop-item" href="#/profile">${icon("profile")}Profile</a>
    ${me.can_manage && me.client ? `<a class="user-pop-item" href="#/team">${icon("team")}Team</a>` : ""}
    <button class="user-pop-item" id="logoutBtn" type="button">${icon("logout")}Log out</button>`;
  const setOpen = (open) => { menu.hidden = !open; btn.setAttribute("aria-expanded", String(open)); };
  btn.addEventListener("click", () => setOpen(menu.hidden));
  menu.addEventListener("click", (e) => { if (e.target.closest("a")) setOpen(false); });
  document.addEventListener("click", (e) => { if (!e.target.closest(".user-menu")) setOpen(false); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !menu.hidden) { setOpen(false); btn.focus(); }
  });
  $("#logoutBtn").addEventListener("click", async () => {
    await apiJSON("/auth/logout", "POST", {}).catch(() => null);
    location.reload();
  });
}

function renderProfile(page) {
  const me = state.me;
  $("#pageTitle").textContent = "Profile";
  $("#pageSub").textContent = "Your login details and password";
  const roleLabel = me.role ? me.role[0].toUpperCase() + me.role.slice(1) : "—";
  const detail = (label, value) => `<div class="profile-detail"><span class="muted">${label}</span><strong>${esc(value || "—")}</strong></div>`;
  page.innerHTML = `
    <div class="card">
      <div class="card-head"><h3>Your details</h3></div>
      <div class="profile-details">
        ${detail("Name", me.name)}
        ${detail("Username", me.username)}
        ${detail("Email", me.email)}
        ${detail("Client", me.client ? me.client.name : "Codeonto staff")}
        ${detail("Role", roleLabel)}
      </div>
    </div>
    <form class="card profile-password" id="passwordForm">
      <div class="card-head"><h3>Change password</h3></div>
      <input type="text" autocomplete="username" value="${esc(me.username)}" hidden>
      <div class="form-row">
        <label>Current password<input name="current" type="password" autocomplete="current-password" required></label>
        <label>New password<input name="next" type="password" autocomplete="new-password" required></label>
        <label>Confirm new password<input name="confirm" type="password" autocomplete="new-password" required></label>
      </div>
      <p class="login-error" id="passwordError"></p>
      <button class="btn blue" type="submit">Update password</button>
    </form>`;
  $("#passwordForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = e.target, f = new FormData(form), error = $("#passwordError");
    error.textContent = "";
    if (f.get("next") !== f.get("confirm")) { error.textContent = "The new passwords don't match"; return; }
    const btn = form.querySelector("button");
    btn.disabled = true;
    try {
      await apiJSON("/auth/password", "POST", { current_password: f.get("current"), new_password: f.get("next") });
      form.reset();
      toast("Password updated");
    } catch (err) { error.textContent = userMessage(err); }
    btn.disabled = false;
  });
}

// ---------- team: the owner's logins and which outlets each manager can see ----------
const TEAM_ROLES = { admin: "Owner", manager: "Outlet manager", viewer: "Viewer" };

function outletPicker(brands, selected = []) {
  const chosen = new Set(selected);
  const groups = brands.filter((b) => b.outlets.length).map((b) => `<div class="picker-brand">
      <label class="picker-all"><input type="checkbox" data-brand-all> <b>${esc(b.name)}</b> <span class="muted">· ${b.outlets.length}</span></label>
      ${b.outlets.map((o) => `<label class="id-row" data-search="${esc(`${b.name} ${o.name} ${o.city} ${o.zomato_id || ""}`.toLowerCase())}">
        <input type="checkbox" name="outlet" value="${o.id}" ${chosen.has(o.id) ? "checked" : ""}>
        <span><b>${esc(o.name)}</b> <span class="muted">${esc([o.city, o.zomato_id].filter(Boolean).join(" · "))}</span></span></label>`).join("")}
    </div>`).join("");
  return `<div class="outlet-picker">
    <input type="search" data-outlet-search placeholder="Search outlets" aria-label="Search outlets">
    <div class="id-list">${groups || `<p class="muted" style="padding:10px">No outlets yet. ${state.me?.is_staff ? "Add them under Brands &amp; Outlets first." : "The Codeonto team adds them for you."}</p>`}</div>
  </div>`;
}

function wireOutletPicker(root) {
  const syncAll = (group) => {
    const boxes = [...group.querySelectorAll('input[name="outlet"]')];
    group.querySelector("[data-brand-all]").checked = boxes.length > 0 && boxes.every((b) => b.checked);
  };
  root.querySelectorAll(".picker-brand").forEach((group) => {
    syncAll(group);
    group.addEventListener("change", (e) => {
      if (e.target.matches("[data-brand-all]")) {
        group.querySelectorAll('input[name="outlet"]').forEach((b) => { b.checked = e.target.checked; });
      } else syncAll(group);
    });
  });
  root.querySelector("[data-outlet-search]").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    root.querySelectorAll(".id-row[data-search]").forEach((row) => { row.hidden = !row.dataset.search.includes(q); });
  });
}

const pickedOutlets = (root) => [...root.querySelectorAll('input[name="outlet"]:checked')].map((b) => Number(b.value));

async function renderTeam(page, clientId) {
  const team = await api(`/clients/${clientId}/team`);
  $("#pageTitle").textContent = "Team";
  $("#pageSub").textContent = `Logins for ${team.client.name} and the outlets each manager can see`;
  const firstLogin = !team.users.length;  // a new client's first login is normally its owner
  const outletName = {};
  team.brands.forEach((b) => b.outlets.forEach((o) => { outletName[o.id] = o.name; }));
  const scopeText = (u) => {
    if (u.role !== "manager") return u.role === "viewer" ? "All outlets, read only" : "All outlets";
    const names = u.outlet_ids.map((id) => outletName[id]).filter(Boolean);
    return names.length ? (names.length > 2 ? `${names.slice(0, 2).join(", ")} +${names.length - 2} more` : names.join(", ")) : "No outlets";
  };
  page.innerHTML = `
    <div class="card">
      <div class="card-head"><h3>Logins</h3><div class="btn-row">
        ${state.me.is_staff ? `<a class="btn light" href="#/clients/${clientId}">Back to client</a>` : ""}
        <button class="btn blue" id="addMemberBtn">${icon("plus")} Add login</button></div></div>
      <form class="team-form" id="memberForm" hidden>
        <div class="form-row">
          <label>Username<input name="username" required autocomplete="off"></label>
          <label>Full name<input name="name" autocomplete="off"></label>
          <label>Email<input name="email" type="email" autocomplete="off"></label>
          <label>Password<input name="password" type="password" required autocomplete="new-password"></label>
          <label>Role<select name="role" id="memberRole">
            <option value="manager">Outlet manager: only their outlets, can draft replies</option>
            <option value="viewer">Viewer: all outlets, read only</option>
            <option value="admin" ${firstLogin ? "selected" : ""}>Owner: everything, including this page</option></select></label>
        </div>
        <div id="memberOutlets" ${firstLogin ? "hidden" : ""}><p class="team-hint">Outlets this manager can see</p>${outletPicker(team.brands)}</div>
        <p class="login-error" id="memberError"></p>
        <button class="btn blue" type="submit">Create login</button>
      </form>
      <div class="table-wrap team-table"><table>
        <thead><tr><th>Login</th><th>Role</th><th>Outlets</th><th>Last login</th><th></th></tr></thead>
        <tbody>${team.users.map((u) => {
          const self = u.username === state.me.username;
          return `<tr data-member="${u.id}">
            <td><b>${esc(u.username)}</b>${self ? ' <span class="muted">(you)</span>' : ""}<br><span class="muted">${esc([u.name, u.email].filter(Boolean).join(" · "))}</span>${u.is_active ? "" : ' <span class="status pending">disabled</span>'}</td>
            <td>${self ? esc(TEAM_ROLES[u.role]) : `<select data-role aria-label="Role for ${esc(u.username)}">${Object.entries(TEAM_ROLES).map(([v, l]) => `<option value="${v}" ${v === u.role ? "selected" : ""}>${l}</option>`).join("")}</select>`}</td>
            <td>${esc(scopeText(u))}</td>
            <td class="muted">${u.last_login ? timeAgo(u.last_login) : "never"}</td>
            <td>${self ? "" : `<div class="btn-row">
              ${u.role === "manager" ? '<button class="btn light" data-outlets>Outlets</button>' : ""}
              <button class="btn light" data-email>Email</button>
              <button class="btn light" data-pass>Password</button>
              <button class="btn light" data-toggle>${u.is_active ? "Disable" : "Enable"}</button>
              ${state.me.is_staff ? `<button class="icon-del" data-delete title="Delete login" aria-label="Delete ${esc(u.username)}">${icon("trash")}</button>` : ""}</div>`}</td>
          </tr>`;
        }).join("")}</tbody>
      </table></div>
    </div>`;

  const form = $("#memberForm");
  $("#addMemberBtn").addEventListener("click", () => { form.hidden = !form.hidden; });
  wireOutletPicker(form);
  $("#memberRole").addEventListener("change", (e) => { $("#memberOutlets").hidden = e.target.value !== "manager"; });
  form.addEventListener("change", () => { $("#memberError").textContent = ""; });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("#memberError").textContent = "";
    const f = Object.fromEntries(new FormData(form));
    delete f.outlet;
    try {
      const u = await apiJSON(`/clients/${clientId}/team`, "POST", { ...f, outlet_ids: pickedOutlets(form) });
      toast(`Login ${u.username} created`);
      renderTeam(page, clientId);
    } catch (err) { $("#memberError").textContent = userMessage(err); }
  });

  // the outlet picker opens in a row under the login; a new manager must pick outlets before the role is saved
  const openPicker = (tr, u, role) => {
    page.querySelector(".team-edit")?.remove();
    const edit = document.createElement("tr");
    edit.className = "team-edit";
    edit.innerHTML = `<td colspan="5"><p class="team-hint">Outlets ${esc(u.username)} can see</p>${outletPicker(team.brands, u.outlet_ids)}
      <div class="btn-row"><button class="btn blue" data-save>Save</button><button class="btn light" data-cancel>Cancel</button></div></td>`;
    tr.after(edit);
    wireOutletPicker(edit);
    edit.querySelector("[data-cancel]").addEventListener("click", () => renderTeam(page, clientId));
    edit.querySelector("[data-save]").addEventListener("click", async () => {
      try {
        await apiJSON(`/clients/${clientId}/team/${u.id}`, "PATCH", { role, outlet_ids: pickedOutlets(edit) });
        toast("Outlets updated");
        renderTeam(page, clientId);
      } catch (err) { toast(userMessage(err)); }
    });
  };

  const openEmail = (tr, u) => {
    page.querySelector(".team-edit")?.remove();
    const edit = document.createElement("tr");
    edit.className = "team-edit";
    edit.innerHTML = `<td colspan="5"><form>
      <p class="team-hint">Email for ${esc(u.username)}. Password resets and login codes are sent here.</p>
      <div class="form-row"><label>Email<input name="email" type="email" autocomplete="off" value="${esc(u.email)}"></label></div>
      <p class="login-error"></p>
      <div class="btn-row"><button class="btn blue" type="submit">Save email</button><button class="btn light" type="button" data-cancel>Cancel</button></div>
    </form></td>`;
    tr.after(edit);
    const form = edit.querySelector("form");
    form.elements.email.focus();
    edit.querySelector("[data-cancel]").addEventListener("click", () => edit.remove());
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiJSON(`/clients/${clientId}/team/${u.id}`, "PATCH", { email: form.elements.email.value.trim() });
        toast("Email updated");
        renderTeam(page, clientId);
      } catch (err) { edit.querySelector(".login-error").textContent = userMessage(err); }
    });
  };

  const openPassword = (tr, u) => {
    page.querySelector(".team-edit")?.remove();
    const edit = document.createElement("tr");
    edit.className = "team-edit";
    edit.innerHTML = `<td colspan="5"><form>
      <p class="team-hint">New password for ${esc(u.username)}. This signs them out everywhere.</p>
      <div class="form-row">
        <label>New password<input name="next" type="password" autocomplete="new-password" required></label>
        <label>Confirm new password<input name="confirm" type="password" autocomplete="new-password" required></label>
      </div>
      <p class="login-error"></p>
      <div class="btn-row"><button class="btn blue" type="submit">Save password</button><button class="btn light" type="button" data-cancel>Cancel</button></div>
    </form></td>`;
    tr.after(edit);
    const form = edit.querySelector("form"), error = edit.querySelector(".login-error");
    form.elements.next.focus();
    edit.querySelector("[data-cancel]").addEventListener("click", () => edit.remove());
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = new FormData(form);
      error.textContent = "";
      if (f.get("next") !== f.get("confirm")) { error.textContent = "The passwords don't match"; return; }
      const save = form.querySelector('[type="submit"]');
      save.disabled = true;
      try {
        await apiJSON(`/clients/${clientId}/team/${u.id}`, "PATCH", { password: f.get("next") });
        toast("Password changed");
        edit.remove();
      } catch (err) { error.textContent = userMessage(err); save.disabled = false; }
    });
  };

  const openDelete = (tr, u) => {
    page.querySelector(".team-edit")?.remove();
    const edit = document.createElement("tr");
    edit.className = "team-edit";
    edit.innerHTML = `<td colspan="5"><p class="team-hint">Delete ${esc(u.username)}? They won't be able to sign in any more. This can't be undone.</p>
      <div class="btn-row"><button class="btn danger" data-confirm>Delete login</button><button class="btn light" data-cancel>Cancel</button></div></td>`;
    tr.after(edit);
    edit.querySelector("[data-cancel]").addEventListener("click", () => edit.remove());
    edit.querySelector("[data-confirm]").addEventListener("click", async () => {
      try {
        await api(`/clients/${clientId}/team/${u.id}`, {}, { method: "DELETE" });
        toast("Login deleted");
        renderTeam(page, clientId);
      } catch (err) { toast(userMessage(err)); }
    });
  };

  page.querySelectorAll("[data-member]").forEach((tr) => {
    const u = team.users.find((x) => x.id === Number(tr.dataset.member));
    if (u.username === state.me.username) return;
    const url = `/clients/${clientId}/team/${u.id}`;
    tr.querySelector("[data-role]").addEventListener("change", async (e) => {
      if (e.target.value === "manager") return openPicker(tr, u, "manager");
      try { await apiJSON(url, "PATCH", { role: e.target.value }); toast("Role updated"); }
      catch (err) { toast(userMessage(err)); }
      renderTeam(page, clientId);
    });
    tr.querySelector("[data-outlets]")?.addEventListener("click", () => openPicker(tr, u, "manager"));
    tr.querySelector("[data-email]").addEventListener("click", () => openEmail(tr, u));
    tr.querySelector("[data-pass]").addEventListener("click", () => openPassword(tr, u));
    tr.querySelector("[data-delete]")?.addEventListener("click", () => openDelete(tr, u));
    tr.querySelector("[data-toggle]").addEventListener("click", async () => {
      try { await apiJSON(url, "PATCH", { is_active: !u.is_active }); renderTeam(page, clientId); } catch (err) { toast(userMessage(err)); }
    });
  });
}

function lockIfViewer(root) {
  if (state.me.can_edit) return;
  root.querySelectorAll("button, input, select").forEach((el) => {
    if (!["outletSearch"].includes(el.id)) el.disabled = true;
  });
}

// ---------- company owned against franchise owned, across all of the client's brands ----------
const ownMoney = (v) => (v == null ? "—" : `₹${inr.format(v)}`);
const ownNum = (v) => (v == null ? "—" : inr.format(v));
// [field, label, format, which way is better (1 higher, -1 lower, 0 neither: group totals follow the group's size)]
const OWN_ROWS = [
  ["outlets", "Outlets", ownNum, 0], ["outlets_with_sales", "Outlets with sales data", ownNum, 0],
  ["sales_per_outlet", "Sales per outlet", ownMoney, 1], ["orders_per_outlet", "Orders per outlet", ownNum, 1], ["avg_order_value", "Average order value", ownMoney, 1],
  ["avg_rating", "Average rating", (v) => (v == null ? "—" : `${v.toFixed(2)} ★`), 1],
  ["complaints_per_100_orders", "Complaints per 100 orders", (v) => (v == null ? "—" : v.toFixed(2)), -1],
  ["uptime_pct", "Store uptime", (v) => (v == null ? "—" : `${v}%`), 1],
  ["sales", "Total sales", ownMoney, 0], ["net_sales", "Net sales", ownMoney, 0], ["orders", "Total orders", ownNum, 0],
  ["outlets_with_payouts", "Outlets with payouts", ownNum, 0], ["payout_per_outlet", "Payout per outlet (paid + due)", ownMoney, 1],
  ["service_fee_pct", "Service fee rate", (v) => (v == null ? "—" : `${v.toFixed(2)}%`), -1],
  ["paid", "Total paid out", ownMoney, 0], ["to_be_paid", "Still to be paid", ownMoney, 0], ["service_fee", "Service fees", ownMoney, 0],
  ["reviews", "Reviews", ownNum, 0], ["complaints", "Complaints", ownNum, 0], ["refunds", "Complaint refunds", ownMoney, 0],
];

function ownershipGap(a, b) {
  if (a == null || b == null || !b) return "—";
  const pct = ((a - b) / Math.abs(b)) * 100;
  return `${pct > 0 ? "+" : ""}${pct.toFixed(1)}%`;
}

let ownBrand = "";  // the payout breakup can be narrowed to one brand

async function renderOwnershipPayouts(box, clientId, brands) {
  if (!brands.some((b) => String(b.id) === ownBrand)) ownBrand = "";
  const params = { ...range(), platform: state.platform, brand: ownBrand };
  let d;
  try { d = await api(`/clients/${clientId}/ownership-comparison/payouts`, params); }
  catch (e) { box.innerHTML = `<p class="muted">${esc(userMessage(e))}</p>`; return; }
  const xlsx = new URL(`${API}/clients/${clientId}/ownership-comparison/payouts/xlsx`, location.origin);
  Object.entries(params).forEach(([k, v]) => v && xlsx.searchParams.set(k, v));
  const money = (v) => `${v < 0 ? "−" : ""}₹${inr.format(Math.round(Math.abs(v)))}`;
  const cells = (c) => (c ? `<td class="num">${money(c.amount)}</td><td class="num">${money(c.per_outlet)}</td><td class="num">${c.pct == null ? "—" : `${c.pct.toFixed(2)}%`}</td>`
    : `<td class="num">—</td>`.repeat(3));
  const about = (s, name) => (s ? `${name}: ${plural(s.outlets, "outlet")}, ${plural(s.payouts, "payout")}` : `${name}: no payouts`);
  box.innerHTML = `
    <div class="card-head"><h3>Payout breakup</h3>
      <div class="btn-row"><select id="ownBrand" aria-label="Brand"><option value="">All brands</option>${brands.map((b) => `<option value="${b.id}" ${String(b.id) === ownBrand ? "selected" : ""}>${esc(b.name)}</option>`).join("")}</select>
      ${d.platforms.length ? `<a class="btn light" href="${esc(xlsx.pathname + xlsx.search)}">Download Excel</a>` : ""}</div></div>
    ${d.platforms.length ? d.platforms.map((p) => `
      <p style="margin:14px 0 6px">${platformPill(p.platform)} <span class="muted">${about(p.sides.coco, "COCO")} · ${about(p.sides.foco, "FOCO")}</span></p>
      <div class="table-wrap"><table class="tbl ov-table"><thead>
        <tr><th>Statement line</th><th class="num">COCO</th><th class="num">per outlet</th><th class="num">%</th><th class="num">FOCO</th><th class="num">per outlet</th><th class="num">%</th></tr></thead>
        <tbody>${p.rows.map((r) => `<tr><td${r.level ? ' style="padding-left:24px"' : ""}>${r.level ? esc(r.label) : `<strong>${esc(r.label)}</strong>`}</td>${cells(r.coco)}${cells(r.foco)}</tr>`).join("")}</tbody></table></div>`).join("")
      : '<p class="muted">No payouts end within these dates.</p>'}
    <p class="muted" style="margin:10px 0 0">The same lines as the combined statement on Reconciliation. % is of each side's net order value; per outlet counts outlets with payouts.</p>`;
  box.querySelector("#ownBrand").addEventListener("change", (e) => { ownBrand = e.target.value; renderOwnershipPayouts(box, clientId, brands); });
}

async function renderOwnership(page) {
  const d = await api(`/clients/${state.config.brand.client_id}/ownership-comparison`, { ...range(), platform: state.platform });
  const { coco, foco } = d.total;
  const better = (key, dir, side) => {
    const [a, b] = side === "coco" ? [coco[key], foco[key]] : [foco[key], coco[key]];
    return dir && a != null && b != null && (a - b) * dir > 0;
  };
  const cell = (key, fmtValue, dir, side) => `<td class="num">${better(key, dir, side) ? `<strong class="own-best">${fmtValue(d.total[side][key])}</strong>` : fmtValue(d.total[side][key])}</td>`;
  const brandCols = [["outlets", "Outlets", ownNum], ["sales_per_outlet", "Sales per outlet", ownMoney], ["avg_order_value", "Order value", ownMoney],
    ["payout_per_outlet", "Payout per outlet", ownMoney], ["service_fee_pct", "Fee rate", (v) => (v == null ? "—" : `${v.toFixed(2)}%`)],
    ["avg_rating", "Rating", OWN_ROWS[5][2]], ["complaints_per_100_orders", "Complaints / 100", OWN_ROWS[6][2]]];
  const missing = (g, name) => g.outlets > g.outlets_with_sales && !d.locked.includes("marketplace_sales")
    ? `${g.outlets - g.outlets_with_sales} of ${g.outlets} ${name} outlets have no sales data for this period.` : "";
  const notes = [missing(coco, "COCO"), missing(foco, "FOCO"),
    d.not_set ? `${plural(d.not_set, "outlet")} not marked COCO or FOCO ${d.not_set === 1 ? "is" : "are"} left out.` : "",
    d.locked.length ? "Figures your plan doesn't include show as —." : ""].filter(Boolean);
  page.innerHTML = `
    ${notes.length ? `<div class="card" style="margin-bottom:16px"><p class="muted" style="margin:0">${notes.map(esc).join(" ")}</p></div>` : ""}
    <div class="card" style="margin-bottom:16px">
      <div class="card-head"><h3>All brands together</h3></div>
      <div class="table-wrap"><table class="tbl ov-table"><thead><tr><th>Measure</th><th class="num">Company owned (COCO)</th><th class="num">Franchise owned (FOCO)</th><th class="num">COCO vs FOCO</th></tr></thead>
      <tbody>${OWN_ROWS.map(([key, label, f, dir]) => `<tr><td>${label}</td>${cell(key, f, dir, "coco")}${cell(key, f, dir, "foco")}
        <td class="num">${dir ? ownershipGap(coco[key], foco[key]) : ""}</td></tr>`).join("")}</tbody></table></div>
      <p class="muted" style="margin:10px 0 0">The better figure is in green. Per-outlet figures count only outlets with sales data. Zomato and Swiggy only. Payouts are those whose period ends within the dates chosen, as on Reconciliation.</p>
    </div>
    <div class="card" id="ownPayouts" style="margin-bottom:16px" ${d.locked.includes("reconciliation") ? "hidden" : ""}><p class="muted">Loading payout breakup…</p></div>
    <div class="card">
      <div class="card-head"><h3>Brand by brand</h3></div>
      <div class="table-wrap"><table class="tbl ov-table"><thead><tr><th>Brand</th><th>Ownership</th>${brandCols.map((c) => `<th class="num">${c[1]}</th>`).join("")}</tr></thead>
      <tbody>${d.brands.length ? d.brands.map((b) => ["coco", "foco"].filter((s) => b[s].outlets).map((s, i, all) => `<tr>
        ${i === 0 ? `<td rowspan="${all.length}"><strong>${esc(b.name)}</strong></td>` : ""}<td>${s.toUpperCase()}</td>
        ${brandCols.map(([key, , f]) => `<td class="num">${f(b[s][key])}</td>`).join("")}</tr>`).join("")).join("")
        : `<tr><td colspan="${brandCols.length + 2}" class="muted">No outlets are marked yet. ${state.me?.is_staff ? "Mark them on Brands &amp; Outlets." : "Ask the Codeonto team to mark them."}</td></tr>`}</tbody></table></div>
    </div>`;
  const box = page.querySelector("#ownPayouts");
  if (box && !d.locked.includes("reconciliation")) await renderOwnershipPayouts(box, state.config.brand.client_id, d.brands);
}

// ---------- bulk CSV upload ----------
const csvState = { text: "", result: null };

function downloadTemplate() {
  saveFile("store_name,area,city,ownership,zomato_res_id,swiggy_id,google_location_id,district_id,dineout_id,eazydiner_link\nSector 29,Sector 29,Gurugram,coco,,,,,,\n", "stores");
}

// the brand's saved stores with their current mark, ready to fill in and upload back
function downloadOwnership() {
  const q = (v) => `"${String(v || "").replace(/^[=+\-@]/, "'$&").replace(/"/g, '""')}"`;
  const rows = state.locations.filter((l) => l.zomato || l.swiggy).map((l) => [q(l.label), q(l.zomato), q(l.swiggy), q(l.ownership)].join(","));
  saveFile(["reference_name,zomato_res_id,swiggy_id,ownership", ...rows, ""].join("\n"), "ownership");
}

function saveFile(csv, kind) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  a.download = `${state.config.brand.name.replace(/[^a-z0-9]+/gi, "_")}_${kind}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

async function previewCsv(file) {
  csvState.text = await file.text();
  $("#csvSave").disabled = true;
  $("#csvResult").innerHTML = `<p class="muted">Checking…</p>`;
  try {
    const res = await apiJSON(`/brands/${state.brandId}/outlets/import`, "POST", { csv: csvState.text, commit: false });
    renderCsvResult(res);
  } catch (e) { $("#csvResult").innerHTML = `<p class="login-error">${esc(userMessage(e))}</p>`; }
}

// zomato_res_id + swiggy_id pairs: the good rows can be saved even when others have problems
function renderLinkResult(res) {
  const s = res.summary, count = s.add + s.move;
  $("#csvSave").disabled = res.committed || !count || !state.me.can_edit;
  $("#csvSave").textContent = !res.committed && count ? `Link ${plural(count, "store")}` : "Save";
  const ordered = [...res.rows].sort((a, b) => Boolean(b.errors.length) - Boolean(a.errors.length) || (b.action === "move") - (a.action === "move"));
  $("#csvResult").innerHTML = `
    ${res.file_errors.map((e) => `<p class="muted">${esc(e)}</p>`).join("")}
    <p><b>${s.rows}</b> rows · ${s.add} ${res.committed ? "added" : "to add"} · ${s.move} ${res.committed ? "moved" : "to move"} · ${s.unchanged} already linked · <b class="${s.errors ? "warn" : ""}">${s.errors} skipped</b></p>
    <div class="table-wrap" style="max-height:340px"><table class="setup-table">
      <thead><tr><th>Line</th><th>Store</th><th>City</th><th>Zomato</th><th>Swiggy</th><th>Action</th><th>Details</th></tr></thead>
      <tbody>${ordered.map((r) => `<tr class="${r.errors.length ? "row-error" : ""}">
        <td>${r.line}</td><td>${esc(r.outlet_name)}</td><td>${esc(r.city)}</td><td><code>${esc(r.zomato)}</code></td><td><code>${esc(r.swiggy)}</code></td>
        <td>${r.action}</td><td>${esc(r.errors.join("; ") || r.note || "✓")}</td></tr>`).join("")}</tbody>
    </table></div>`;
}

function renderCsvResult(res) {
  if (res.link) return renderLinkResult(res);
  const s = res.summary;
  const blocking = res.file_errors.filter((e) => !e.startsWith("Ignored"));
  const count = res.ownership_only ? s.update : s.rows;
  const ok = count && !s.errors && !blocking.length;
  $("#csvSave").disabled = !ok || !state.me.can_edit;
  $("#csvSave").textContent = ok ? `Save ${count} store${count === 1 ? "" : "s"}` : "Save";
  const cell = (v) => v ? `<code>${esc(v)}</code>` : `<span class="muted">—</span>`;
  $("#csvResult").innerHTML = `
    ${res.file_errors.map((e) => `<p class="${e.startsWith("Ignored") ? "muted" : "login-error"}">${esc(e)}</p>`).join("")}
    ${res.rows.length ? `<p><b>${s.rows}</b> rows · ${s.create} new · ${s.update} updates · <b class="${s.errors ? "warn" : ""}">${s.errors} with errors</b></p>
    <div class="table-wrap" style="max-height:340px"><table class="setup-table">
      <thead><tr><th>Line</th><th>Store</th><th>City</th><th>Ownership</th><th>Zomato</th><th>Swiggy</th><th>Google</th><th>Dine-in</th><th>Action</th><th>Problems</th></tr></thead>
      <tbody>${res.rows.map((r) => `<tr class="${r.errors.length ? "row-error" : ""}">
        <td>${r.line}</td><td>${esc(r.outlet_name)}</td><td>${esc(r.city || "")}</td><td>${esc(r.ownership === "" ? "Not set" : (r.ownership || "—").toUpperCase())}</td>
        <td>${cell(r.zomato)}</td><td>${cell(r.swiggy)}</td><td>${cell(r.google)}</td>
        <td>${DINE_IN.filter(([k]) => r[k]).map(([k, name]) => `${name.split(" ")[0]} <code>${esc(k === "eazydiner" ? r[k].match(/\d+(?=\D*$)/)?.[0] || r[k] : r[k])}</code>`).join("<br>") || cell("")}</td>
        <td>${r.action}</td><td>${r.errors.length ? r.errors.map(esc).join("<br>") : "✓"}</td></tr>`).join("")}</tbody>
    </table></div>` : ""}`;
}

async function saveCsv() {
  $("#csvSave").disabled = true;
  try {
    const res = await apiJSON(`/brands/${state.brandId}/outlets/import`, "POST", { csv: csvState.text, commit: true });
    if (!res.committed) return renderCsvResult(res);
    if (res.link) {  // keep the result on screen: it lists what was skipped
      toast(`Linked ${plural(res.summary.add + res.summary.move, "store")}${res.summary.errors ? `, skipped ${res.summary.errors}` : ""}`);
      csvState.result = res;  // shown again once the page has reloaded
      await loadBrand(state.brandId);
      return;
    }
    toast(res.ownership_only ? `Updated ownership of ${plural(res.summary.update, "store")}` : `Saved ${res.summary.rows} stores (${res.summary.create} new, ${res.summary.update} updated)`);
    await loadBrand(state.brandId);
  } catch (e) { toast(userMessage(e)); $("#csvSave").disabled = false; }
}

// ---------- boot ----------
async function loadBrandList() {
  // Brands grouped by client
  state.brands = await api("/brands");
  $(".brand-picker").style.display = state.brands.length ? "" : "none";
  const byClient = {};
  state.brands.forEach((b) => { (byClient[b.client] ||= []).push(b); });
  $("#brandSelect").innerHTML = Object.entries(byClient).map(([client, list]) =>
    `<optgroup label="${esc(client)} · ${list.length} brand${list.length === 1 ? "" : "s"}">${list.map((b) => `<option value="${b.id}">${esc(b.name)}</option>`).join("")}</optgroup>`).join("");
}

async function boot() {
  if (currentRoute() === "reset") {  // arrived from a password reset email
    const q = new URLSearchParams(location.hash.split("?")[1] || "");
    return showReset(q.get("uid") || "", q.get("token") || "");
  }
  try {
    state.me = await api("/auth/me");
  } catch (e) {
    if (e.status === 401) return showLogin();
    throw e;
  }
  renderUser();
  startOfflineWatch();
  startActivityPing();
  await loadBrandList();
  if (!state.brands.length) {
    state.config = null;
    return render();
  }
  const saved = store.get("ss_brand");
  const initial = state.brands.find((b) => String(b.id) === saved)?.id || state.brands[0].id;
  $("#brandSelect").value = initial;
  await loadBrand(initial);
  let fresh = false; try { fresh = sessionStorage.getItem("snapAfterLogin") === "1"; sessionStorage.removeItem("snapAfterLogin"); } catch { /* ignore */ }
  if (fresh && !SNAP_ON_OVERVIEW) setTimeout(() => showSnapshot(true), 600);  // the snapshot opens once, right after signing in
}

// back from Google's consent screen: tell the user how it went, then tidy the address bar
function googleReturnNotice() {
  const q = new URLSearchParams(location.hash.split("?")[1] || "");
  if (!q.get("google")) return;
  toast(q.get("google") === "connected" ? "Google connected. Locations appear after the first sync (a minute or two)." : `Google connection failed: ${q.get("reason") || "try again"}`);
  history.replaceState(null, "", "#/setup");
}
setTimeout(googleReturnNotice, 800);

$("#brandSelect").addEventListener("change", (e) => loadBrand(Number(e.target.value)));

// ---------- the brand picker: a search box over the brands, grouped by client ----------
// The hidden <select id="brandSelect"> stays the one place the chosen brand lives (other code reads and sets it); this is the face on it.
(() => {
  const sel = $("#brandSelect"), btn = $("#brandBtn"), pop = $("#brandPop"), box = $("#brandSearch"), list = $("#brandList");
  const nativeValue = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  const labelNow = () => (state.brands || []).find((b) => String(b.id) === String(sel.value))?.name || sel.selectedOptions[0]?.textContent || "Brand";
  const sync = () => { $("#brandBtnText").textContent = labelNow(); };
  Object.defineProperty(sel, "value", { get() { return nativeValue.get.call(this); }, set(v) { nativeValue.set.call(this, v); sync(); }, configurable: true });
  new MutationObserver(sync).observe(sel, { childList: true, subtree: true });  // the list was just filled in
  let shown = [], at = -1;
  const draw = () => {
    const words = box.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const byClient = new Map();
    (state.brands || []).forEach((b) => {
      const hay = `${b.name} ${b.client}`.toLowerCase();
      if (words.every((w) => hay.includes(w))) (byClient.get(b.client) || byClient.set(b.client, []).get(b.client)).push(b);
    });
    shown = [...byClient.values()].flat();
    const cur = String(sel.value);
    at = Math.max(0, shown.findIndex((b) => String(b.id) === cur));
    list.innerHTML = shown.length ? [...byClient.entries()].map(([client, bs]) => `<div class="brand-group">${esc(client)} <small>· ${bs.length} brand${bs.length === 1 ? "" : "s"}</small></div>` +
      bs.map((b) => `<div class="brand-opt ${String(b.id) === cur ? "cur" : ""}" role="option" data-id="${b.id}" aria-selected="${String(b.id) === cur}"><span class="tick">${String(b.id) === cur ? "✓" : ""}</span>${esc(b.name)}</div>`).join("")).join("")
      : `<div class="brand-none">No brand matches “${esc(box.value.trim())}”</div>`;
    mark();
  };
  const mark = () => { list.querySelectorAll(".brand-opt").forEach((el, i) => el.classList.toggle("hot", i === at)); list.querySelectorAll(".brand-opt")[at]?.scrollIntoView({ block: "nearest" }); };
  const open = () => { pop.hidden = false; btn.setAttribute("aria-expanded", "true"); box.value = ""; draw(); box.focus(); };
  const close = (back = true) => { pop.hidden = true; btn.setAttribute("aria-expanded", "false"); if (back) btn.focus(); };
  const pick = (id) => { if (id == null) return; close(); if (String(sel.value) !== String(id)) { sel.value = id; sel.dispatchEvent(new Event("change", { bubbles: true })); } };
  btn.addEventListener("click", () => (pop.hidden ? open() : close(false)));
  box.addEventListener("input", draw);
  box.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); at = Math.min(shown.length - 1, at + 1); mark(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); at = Math.max(0, at - 1); mark(); }
    else if (e.key === "Enter") { e.preventDefault(); pick(shown[at]?.id); }
    else if (e.key === "Escape") { e.preventDefault(); close(); }
  });
  list.addEventListener("click", (e) => { const o = e.target.closest(".brand-opt"); if (o) pick(o.dataset.id); });
  list.addEventListener("mousemove", (e) => { const o = e.target.closest(".brand-opt"); if (!o) return; const i = [...list.querySelectorAll(".brand-opt")].indexOf(o); if (i !== at) { at = i; mark(); } });
  document.addEventListener("click", (e) => { if (!pop.hidden && !e.target.closest(".brand-picker")) close(false); });
  sync();
})();

$("#locationBtn").addEventListener("click", () => setOutletPicker($("#locationPop").hidden));
$("#locationSearch").addEventListener("input", renderOutletList);
$("#locationCity").addEventListener("change", (e) => { pickGeo.city = e.target.value; pickGeo.area = ""; renderOutletGeo(); renderOutletList(); });
$("#locationArea").addEventListener("change", (e) => { pickGeo.area = e.target.value; renderOutletList(); });
// picking COCO or FOCO ticks all of them, so Apply is the only other click
$("#locationOwn").addEventListener("change", (e) => {
  pickGeo.own = e.target.value; pickSel.clear();
  if (pickGeo.own) matchingOutlets().forEach((l) => pickSel.add(String(l.id)));
  renderOutletList();
});
$("#locationList").addEventListener("change", (e) => {
  const box = e.target;
  if (box.id === "locationAll") {
    matchingOutlets().forEach((l) => (box.checked ? pickSel.add(String(l.id)) : pickSel.delete(String(l.id))));
  } else if (box.dataset.location) {
    box.checked ? pickSel.add(box.dataset.location) : pickSel.delete(box.dataset.location);
  }
  renderOutletList();
});
// a click on an outlet's name opens just that outlet; the box beside it ticks it, to see several together
$("#locationList").addEventListener("click", (e) => {
  const box = e.target.closest("span") && e.target.closest(".outlet-filter-item")?.querySelector("[data-location]");
  if (!box) return;
  e.preventDefault();
  applyOutlets([box.dataset.location]);
});
$("#locationApply").addEventListener("click", () => applyOutlets([...pickSel]));
$("#locationClear").addEventListener("click", () => applyOutlets([]));
$("#locationPop").addEventListener("keydown", (e) => {
  if (e.target.tagName === "SELECT") return;  // the arrow keys belong to the City / Subzone lists
  const items = [...$("#locationList").querySelectorAll("[data-location]")];
  const at = items.indexOf(document.activeElement);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const next = e.key === "ArrowDown" ? at + 1 : at - 1;
    if (next < 0) $("#locationSearch").focus(); else items[Math.min(next, items.length - 1)]?.focus();
  } else if (e.key === "Enter" && document.activeElement === $("#locationSearch")) {
    e.preventDefault();
    if (items[0] && e.target.value.trim()) applyOutlets([items[0].dataset.location]);
  }
});
document.addEventListener("click", (e) => { if (!e.target.closest("#outletFilter")) setOutletPicker(false); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("#locationPop").hidden) { setOutletPicker(false); $("#locationBtn").focus(); }
});
$("#platformSelect").addEventListener("change", (e) => {
  if (currentRoute() === "dining") { state.diningApp = e.target.value; state.diningTab = "offers"; return render(); }
  state.platform = e.target.value;
  const onPlatform = new Set(platformLocations().map((l) => String(l.id)));
  state.locationId = selIds().filter((id) => onPlatform.has(id)).join(",");
  showSelectedOutlet();
  render();
});
$("#rangeSeg").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.custom) {  // open the date pickers, pre-filled with the range in use
    const r = range();
    $("#rangeFrom").value = r.start; $("#rangeTo").value = r.end;
    $("#rangeFrom").max = $("#rangeTo").max = isoDate(new Date());
    $("#rangePop").hidden = !$("#rangePop").hidden;
    return;
  }
  state.custom = null; $("#rangePop").hidden = true; $("#customBtn").textContent = "Custom";
  $("#rangeSeg .active").classList.remove("active"); b.classList.add("active");
  state.days = Number(b.dataset.days); render();
});
$("#rangeApply").addEventListener("click", () => {
  const start = $("#rangeFrom").value, end = $("#rangeTo").value;
  if (!start || !end) return toast("Pick both dates");
  if (start > end) return toast("The start date is after the end date");
  applyCustomRange(start, end);
});
// quick picks: Today, Yesterday, Last 7/30 days, This month, Last month
$("#rangeQuick").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-quick]"); if (!b) return;
  const q = b.dataset.quick, now = new Date(), day = (n) => { const d = new Date(now); d.setDate(d.getDate() - n); return isoDate(d); };
  let start, end = isoDate(now);
  if (q === "today") start = end;
  else if (q === "yesterday") start = end = day(1);
  else if (q === "month") start = isoDate(new Date(now.getFullYear(), now.getMonth(), 1));
  else if (q === "lastmonth") { start = isoDate(new Date(now.getFullYear(), now.getMonth() - 1, 1)); end = isoDate(new Date(now.getFullYear(), now.getMonth(), 0)); }
  else start = day(Number(q) - 1);
  applyCustomRange(start, end, b.textContent);
});
document.addEventListener("click", (e) => { if (!e.target.closest("#rangePop, #rangeSeg")) $("#rangePop").hidden = true; });
$("#menuToggle").addEventListener("click", () => {
  if (window.matchMedia("(max-width: 860px)").matches) document.body.classList.toggle("nav-open");
  else {
    document.body.classList.toggle("collapsed");
    try { localStorage.setItem("sidebar", document.body.classList.contains("collapsed") ? "icons" : "open"); } catch (e) { /* private window */ }
  }
});
// desktop starts with the icon rail (it opens on hover) unless the person pinned it open
try { if (localStorage.getItem("sidebar") !== "open") document.body.classList.add("collapsed"); } catch (e) { document.body.classList.add("collapsed"); }
$("#scrim").addEventListener("click", () => document.body.classList.remove("nav-open"));
$("#fullscreenBtn").addEventListener("click", () => {
  if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen?.();
});
window.addEventListener("hashchange", render);

boot().catch((e) => { $("#page").innerHTML = `<div class="card empty-state"><h3>Something went wrong</h3><p>${esc(userMessage(e))}</p></div>`; });


// ---------- AI assistant (read-only chat) ----------
const assistant = { open: false, busy: false, thread: null, started: false, files: [] };  // files: the Excel of each answer that has data
const ASK_GROUPS = [
  ["Reviews", ["Summarise this week's negative reviews", "Which outlets have the lowest rating this month?"]],
  ["Sales", ["How are Swiggy and Zomato orders trending vs last week?", "Analyse my sales this month and tell me where we can grow revenue"]],
  ["Stock and listings", ["What is out of stock right now?", "Which outlets have the lowest Google listing health score?"]],
];

function ensureAssistant() {
  // staff only for now; remove it if a client logs in on the same page after a staff member
  if (!state.me?.is_staff) { $("#askBtn")?.remove(); $("#askPanel")?.remove(); return; }
  if ($("#askBtn")) return;
  document.body.insertAdjacentHTML("beforeend", `
    <button id="askBtn" class="ask-fab" title="Ask Codeonto Assistant">${icon("ai_replies")}<span>Ask</span></button>
    <aside id="askPanel" class="ask-panel" hidden role="dialog" aria-label="Codeonto Assistant">
      <header>
        <div class="ask-id"><span class="ask-av">${icon("ai_replies")}</span><div><b>Codeonto Assistant</b><small><i class="ask-live"></i>Read-only. Sees only your data</small></div></div>
        <span class="ask-acts"><button id="askNew" title="New conversation">New chat</button><button id="askClose" title="Close" aria-label="Close"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button></span></header>
      <div id="askMsgs" class="ask-msgs" aria-live="polite"></div>
      <form id="askForm" class="ask-form"><textarea id="askInput" rows="1" placeholder="Ask about reviews, sales, stock-outs…" maxlength="2000" aria-label="Your question"></textarea>
        <button class="ask-send" id="askSend" type="submit" title="Send" aria-label="Send" disabled><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg></button></form>
      <small class="ask-note">Enter to send, Shift+Enter for a new line. It can make mistakes: check important numbers.</small>
    </aside>`);
  try { assistant.thread = sessionStorage.getItem("ss_ask_thread"); } catch { /* private window */ }
  $("#askBtn").addEventListener("click", () => toggleAsk(true));
  $("#askClose").addEventListener("click", () => toggleAsk(false));
  $("#askNew").addEventListener("click", () => { assistant.thread = null; assistant.files = []; try { sessionStorage.removeItem("ss_ask_thread"); } catch { /* */ } $("#askMsgs").innerHTML = ""; askWelcome(); });
  $("#askForm").addEventListener("submit", (e) => { e.preventDefault(); sendAsk($("#askInput").value); });
  $("#askInput").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#askForm").requestSubmit(); } });
  $("#askInput").addEventListener("input", askSync);
  $("#askMsgs").addEventListener("click", (e) => {
    const x = e.target.closest("[data-askfile]"); if (x) return askDownload(assistant.files[Number(x.dataset.askfile)]);
    const b = e.target.closest("[data-copy]"); if (!b) return;
    navigator.clipboard?.writeText(b.dataset.copy).then(() => { b.textContent = "Copied"; setTimeout(() => { b.textContent = "Copy"; }, 1400); }).catch(() => {});
  });
  askWelcome();
}

function askDownload(file) {
  if (!file) return;
  const bytes = Uint8Array.from(atob(file.content), (c) => c.charCodeAt(0)), a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
  a.download = file.name;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

// the box grows with what is typed (up to 5 lines) and Send is only live when there is something to send
function askSync() {
  const t = $("#askInput"); t.style.height = "auto"; t.style.height = `${Math.min(t.scrollHeight, 120)}px`;
  $("#askSend").disabled = assistant.busy || !t.value.trim();
}

function toggleAsk(open) {
  assistant.open = open;
  $("#askPanel").hidden = !open; $("#askBtn").hidden = open;
  if (open) $("#askInput").focus();
}

function askWelcome() {
  $("#askMsgs").innerHTML = `<div class="ask-welcome"><span class="ask-av big">${icon("ai_replies")}</span>
    <h3>How can I help?</h3><p>Ask about your reviews, ratings, sales, stock-outs, payouts and listing health, and I'll explain what a number means.</p>
    ${ASK_GROUPS.map(([g, qs]) => `<div class="ask-group"><small>${esc(g)}</small>${qs.map((q) => `<button class="ask-chip" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>`).join("")}</div>`;
  $("#askMsgs").querySelectorAll(".ask-chip").forEach((b) => b.addEventListener("click", () => sendAsk(b.dataset.q)));
}

// small markdown subset: **bold**, `code`, lists, tables, headings, line breaks
function askMarkdown(text) {
  const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*\w])\*(\S(?:[^*\n]*?\S)?)\*(?![*\w])/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>");
  const out = []; const lines = text.split("\n"); let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (/^\s*\|.*\|\s*$/.test(l) && /^\s*\|[\s:|-]+\|\s*$/.test(lines[i + 1] || "")) {
      const cells = (r) => r.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
      const head = cells(l); i += 2; const body = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) body.push(cells(lines[i++]));
      out.push(`<div class="ask-table"><table><thead><tr>${head.map((h) => `<th>${inline(h)}</th>`).join("")}</tr></thead><tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
      const ordered = /^\s*\d+\./.test(l); const items = [];
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""));
      out.push(`<${ordered ? "ol" : "ul"}>${items.map((t) => `<li>${inline(t)}</li>`).join("")}</${ordered ? "ol" : "ul"}>`);
      continue;
    }
    if (/^#{1,4}\s/.test(l)) out.push(`<h4>${inline(l.replace(/^#{1,4}\s/, ""))}</h4>`);
    else if (l.trim()) out.push(`<p>${inline(l)}</p>`);
    i++;
  }
  return out.join("");
}

// Ask over Server-Sent Events: the "Thinking…" bubble shows each step ("Looking up your data", "Found 12 rows") and then the answer
// as it is written. Resolves with {answer, thread_id}; a refusal or failure throws like api() does.
async function askStream(body) {
  let res;
  try {
    res = await apiFetch(`${API}/assistant/chat/stream`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  } catch (e) { console.error(e); throw userError("We couldn't reach Codeonto. Check your internet connection and try again.", { status: 0 }); }
  if (res.status === 401) { showLogin(); throw userError("Please log in"); }
  if (!res.ok) {
    const b = await res.json().catch(() => ({}));
    throw userError(friendlyStatus(res.status, b), { status: res.status, body: b });
  }
  const bubble = () => $("#askThinking");
  const box = $("#askMsgs");
  let draft = "";
  const show = (html) => { if (bubble()) { bubble().innerHTML = html; box.scrollTop = box.scrollHeight; } };
  const reader = res.body.getReader(); const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    let chunk;
    try { chunk = await reader.read(); } catch (e) { console.error(e); throw userError("The connection dropped before the answer finished. Please try again."); }
    if (chunk.done) break;
    buf += decoder.decode(chunk.value, { stream: true });
    let cut;
    while ((cut = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, cut); buf = buf.slice(cut + 2);
      const event = (raw.match(/^event: (.*)$/m) || [])[1];
      const line = (raw.match(/^data: (.*)$/m) || [])[1];
      if (!event || line == null) continue;  // ": start" and other comments
      const data = JSON.parse(line);
      if (event === "step") { draft = ""; bubble()?.classList.add("thinking"); show(`<span class="dots"><i></i><i></i><i></i></span> ${esc(data)}…`); }
      else if (event === "token") { draft += data; show(askMarkdown(draft)); bubble()?.classList.remove("thinking"); }
      else if (event === "done") return data;
      else if (event === "error") throw userError(data.detail || "The assistant hit a problem answering that. Please try again.");
    }
  }
  throw userError("The connection dropped before the answer finished. Please try again.");
}

async function sendAsk(text) {
  text = (text || "").trim();
  if (!text || assistant.busy) return;
  assistant.busy = true;
  const box = $("#askMsgs");
  box.querySelector(".ask-welcome")?.remove();
  box.insertAdjacentHTML("beforeend", `<div class="ask-msg me">${esc(text)}</div><div class="ask-row"><span class="ask-av sm">${icon("ai_replies")}</span><div class="ask-msg bot thinking" id="askThinking"><span class="dots"><i></i><i></i><i></i></span> Thinking…</div></div>`);
  box.scrollTop = box.scrollHeight;
  $("#askInput").value = ""; askSync();
  try {
    const r = range();
    const res = await askStream({
      message: text, thread_id: assistant.thread,
      context: { brand_id: state.brandId, outlet_id: state.locationId, start: r.start, end: r.end, page: currentRoute() } });
    assistant.thread = res.thread_id;
    try { sessionStorage.setItem("ss_ask_thread", res.thread_id); } catch { /* */ }
    $("#askThinking").outerHTML = `<div class="ask-msg bot">${askMarkdown(res.answer)}<div class="ask-foot">${res.file ? `<button class="ask-xlsx" data-askfile="${assistant.files.push(res.file) - 1}" title="The table and all the rows behind this answer">Download Excel</button>` : ""}<button class="ask-copy" data-copy="${esc(res.answer)}">Copy</button></div></div>`;
  } catch (e) {
    $("#askThinking").outerHTML = e.body?.code === "not_configured"
      ? `<div class="ask-msg bot muted">The assistant isn't configured yet.</div>`
      : `<div class="ask-msg bot err">${esc(userMessage(e))}</div>`;
  }
  assistant.busy = false; askSync(); $("#askInput").focus();
  box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
}
