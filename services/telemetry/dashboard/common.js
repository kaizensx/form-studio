// Shared pieces of the owner's dashboard: the token, the API, DOM and SVG helpers, number formats, and the hand-drawn
// charts. Nothing here holds data: every number comes from the Worker's /v1/stats* routes with the owner's token.
// Nothing is ever parsed as HTML: text goes in as text, so nothing from the data can become markup.

export const TOKEN_KEY = "form-stats-token";
const THEME_KEY = "form-stats-theme";

// ---- storage (localStorage can be off or throw: the page still works for this visit) ----
const store = {
  get(k) { try { return localStorage.getItem(k) || ""; } catch { return ""; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode: kept for this visit only */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* nothing to remove */ } },
};
let memoryToken = "";
export const token = {
  get: () => memoryToken || store.get(TOKEN_KEY),
  set: (t) => { memoryToken = t; store.set(TOKEN_KEY, t); },
  clear: () => { memoryToken = ""; store.del(TOKEN_KEY); },
};

export class AuthError extends Error {}

/** GET a Worker route with the bearer token. Never puts the token in the URL; no cookies, no referrer. */
export async function api(path, { auth = true } = {}) {
  const headers = auth ? { authorization: `Bearer ${token.get()}` } : {};
  const r = await fetch(path, { headers, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer" });
  if (r.status === 401) throw new AuthError("The token was refused.");
  if (r.status === 404 && !auth) return null;
  if (!r.ok) throw new Error(`The service answered ${r.status}.`);
  return r.json();
}

// ---- theme: the system's, unless the owner picked one ----
export const theme = {
  init() { const t = store.get(THEME_KEY); if (t === "light" || t === "dark") document.documentElement.dataset.theme = t; },
  toggle() {
    const dark = document.documentElement.dataset.theme
      ? document.documentElement.dataset.theme === "dark"
      : !matchMedia("(prefers-color-scheme: light)").matches;
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    store.set(THEME_KEY, next);
  },
};
export const pref = { get: (k) => store.get(`form-stats-${k}`), set: (k, v) => store.set(`form-stats-${k}`, v) };

// ---- DOM ----
export const $ = (sel, el = document) => el.querySelector(sel);

function apply(el, attrs) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "text") el.textContent = v;
    else if (k === "vars") for (const [n, x] of Object.entries(v)) el.style.setProperty(n, x);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  return el;
}
function append(el, kids) {
  for (const k of kids.flat(Infinity)) if (k !== null && k !== undefined && k !== false) el.append(k instanceof Node ? k : String(k));
  return el;
}
export const h = (tag, attrs, ...kids) => append(apply(document.createElement(tag), attrs), kids);
const NS = "http://www.w3.org/2000/svg";
export const s = (tag, attrs, ...kids) => append(apply(document.createElementNS(NS, tag), attrs), kids);

// ---- numbers ----
const nf = new Intl.NumberFormat("en", { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat("en", { maximumFractionDigits: 1 });
export const num = (n) => (n === null || n === undefined || Number.isNaN(n) ? "—" : Math.abs(n) >= 1e6 ? nf1.format(n / 1e6) + "M" : Math.abs(n) >= 1e4 ? nf1.format(n / 1e3) + "k" : Math.abs(n) < 10 && n % 1 ? nf1.format(n) : nf.format(n));
export const pct = (x, d = 0) => (x === null || x === undefined || !Number.isFinite(x) ? "—" : `${(x * 100).toFixed(d)}%`);
export const ms = (v) => (v >= 60000 ? `${(v / 60000).toFixed(1)} min` : v >= 1000 ? `${(v / 1000).toFixed(1)} s` : `${Math.round(v)} ms`);
export const sum = (a) => a.reduce((x, y) => x + (y || 0), 0);
export const total = (m) => (typeof m === "number" ? m : Object.values(m || {}).reduce((a, v) => a + total(v), 0));
export const entries = (m) => Object.entries(m || {});
export const sorted = (m) => entries(m).sort((a, b) => total(b[1]) - total(a[1]) || String(a[0]).localeCompare(String(b[0])));
export const has = (m) => total(m) > 0;
export const pretty = (k) => String(k).replaceAll("|", " · ").replaceAll("_", " ");

// ---- days ----
export const utcDay = (d = new Date()) => d.toISOString().slice(0, 10);
export function addDays(day, n) { const d = new Date(`${day}T00:00:00Z`); d.setUTCDate(d.getUTCDate() + n); return utcDay(d); }
export function dayList(from, to = utcDay()) { const out = []; for (let d = from; d <= to; d = addDays(d, 1)) out.push(d); return out; }
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const shortDay = (day) => `${Number(day.slice(8))} ${MON[Number(day.slice(5, 7)) - 1]}`;

/** A series' value over the last `n` finished days against the `n` before: sums for flows, means for levels, the
 *  ratio of sums for rates. Missing days are not zeros: a window with no data at all gives null. */
export function trend(byDay, n, kind = "flow", today = utcDay()) {
  const win = (end) => dayList(addDays(end, -n + 1), end).map((d) => byDay(d));
  const agg = (vals) => {
    if (kind === "rate") {
      const a = sum(vals.map((v) => v?.[0] ?? 0));
      const b = sum(vals.map((v) => v?.[1] ?? 0));
      return b ? a / b : null;
    }
    const got = vals.filter((v) => v !== null && v !== undefined);
    if (!got.length) return null;
    return kind === "level" ? sum(got) / got.length : sum(got);
  };
  const end = addDays(today, -1);
  const now = agg(win(end));
  const prev = agg(win(addDays(end, -n)));
  const delta = now === null || prev === null ? null : kind === "rate" ? now - prev : prev ? (now - prev) / prev : null;
  return { now, prev, delta };
}

// ---- building blocks ----
export function empty(title = "No data yet", hint = "") {
  return h("div", { class: "empty" }, h("b", { text: title }), hint ? h("span", { text: hint }) : null);
}

export function csvText(rows) {
  const cell = (v) => {
    let t = v === null || v === undefined ? "" : String(v);
    if (/^[=+\-@\t\r]/.test(t)) t = `'${t}`; // never a formula when opened in a spreadsheet
    return /[",\n]/.test(t) ? `"${t.replaceAll('"', '""')}"` : t;
  };
  return rows.map((r) => r.map(cell).join(",")).join("\n") + "\n";
}
export function download(name, text, type = "text/csv") {
  const url = URL.createObjectURL(new Blob([text], { type: `${type};charset=utf-8` }));
  const a = h("a", { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const slug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

/** A panel. `csv` returns the rows behind it (header first), or null when it has none. */
export function card({ title, meta, desc, wide, csv, body }) {
  const btn = csv
    ? h("button", { class: "btn ghost csv", type: "button", title: "Download this panel's data as CSV", onclick: () => {
        const rows = csv();
        if (rows && rows.length > 1) download(`form-studio-${slug(title)}-${utcDay()}.csv`, csvText(rows));
      } }, "CSV")
    : null;
  if (csv) { const rows = csv(); if (!rows || rows.length < 2) btn.disabled = true; }
  return h("article", { class: `card${wide ? " wide" : ""}` },
    h("h3", {}, h("span", { text: title }), h("span", { class: "card-meta" }, meta ? h("small", { text: meta }) : null, btn)),
    desc ? h("p", { class: "desc", text: desc }) : null,
    body);
}

export function section(eyebrow, title, desc, ...cards) {
  return h("section", { class: "sec" },
    h("header", {}, h("div", {}, h("div", { class: "eyebrow", text: eyebrow }), h("h2", { text: title })), desc ? h("p", { text: desc }) : null),
    h("div", { class: "grid" }, cards));
}

export function sparkline(values) {
  const vals = values.map((v) => (v === null || v === undefined ? null : v));
  const got = vals.filter((v) => v !== null);
  if (got.length < 2) return null;
  const W = 160, H = 28;
  const max = Math.max(...got), min = Math.min(...got);
  const span = max - min || 1;
  const x = (i) => (i / (vals.length - 1)) * W;
  const y = (v) => H - 2 - ((v - min) / span) * (H - 4);
  let d = "";
  vals.forEach((v, i) => { if (v !== null) d += `${d && vals[i - 1] !== null ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`; });
  return s("svg", { class: "spark", viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true" },
    s("path", { d, fill: "none", stroke: "var(--c1)", "stroke-width": 1.5, "vector-effect": "non-scaling-stroke", "stroke-linejoin": "round" }));
}

const deltaText = (t, kind) => {
  if (!t || t.delta === null) return "—";
  const v = kind === "rate" ? `${t.delta >= 0 ? "+" : ""}${(t.delta * 100).toFixed(1)} pt` : `${t.delta >= 0 ? "+" : ""}${(t.delta * 100).toFixed(0)}%`;
  return v;
};

/** An overview tile: the value, its 7- and 30-day trend, and a sparkline. */
export function tile({ k, v, unit, sub, t7, t30, spark, kind = "flow", invert = false, hint, noTrend = false }) {
  const none = v === null || v === undefined;
  const cls = (t) => (!t || t.delta === null || t.delta === 0 ? "d" : (t.delta > 0) !== invert ? "d up" : "d down");
  return h("div", { class: `tile${none ? " none" : ""}` },
    h("span", { class: "k", text: k }),
    h("span", { class: "v" }, none ? "—" : v, unit && !none ? h("small", { text: unit }) : null),
    none ? h("span", { class: "d", text: hint || "No data yet" }) : noTrend ? null : h("span", { class: "d-row" },
      h("span", { class: cls(t7), title: "Last 7 days against the 7 before", text: `7d ${deltaText(t7, kind)}` }),
      h("span", { class: cls(t30), title: "Last 30 days against the 30 before", text: `30d ${deltaText(t30, kind)}` })),
    ...(sub && !none ? [sub].flat().map((t) => h("span", { class: "d", text: t })) : []),
    none ? null : sparkline(spark || []));
}

// ---- charts (hand-drawn SVG; hover shows the day's numbers) ----
export const SERIES = ["s1", "s2", "s3", "s4", "s5", "s6"];
export const seriesClass = (i, key) => (key === "other" ? "s-other" : SERIES[i % SERIES.length]);

/** Keep the `n` largest keys and fold the rest into "other". */
export function topKeys(totals, n = 5) {
  const keys = entries(totals).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).map(([k]) => k);
  return keys.length > n ? [...keys.slice(0, n), "other"] : keys;
}

export function legend(keys, label = pretty, cls = seriesClass) {
  return h("div", { class: "legend" }, keys.map((k, i) => h("span", {}, h("i", { class: cls(i, k) }), label(k))));
}

function tipFor(wrap) {
  const tip = h("div", { class: "tip", role: "status" });
  wrap.append(tip);
  return {
    show(x, y, title, rows) {
      tip.replaceChildren(h("b", { text: title }), ...rows.map((r) => h("div", {}, r.cls ? h("i", { class: r.cls }) : null, h("span", { text: r.k }), h("strong", { text: r.v }))));
      const w = wrap.clientWidth;
      tip.style.left = `${Math.max(80, Math.min(w - 80, x))}px`;
      tip.style.top = `${y}px`;
      tip.classList.add("on");
    },
    hide() { tip.classList.remove("on"); },
  };
}

/** Columns per day, stacked by series: [{key, values}] over `days`. One series draws as a filled line. */
export function timeChart(days, series, { fmt = num, line = false, keyLabel = pretty, wide = false } = {}) {
  // drawn at about the size it shows, so the axis text stays 10-11 px on a wide card and on a small one
  const W = wide ? 1180 : 460, H = wide ? 250 : 170, L = 38, B = 20, T = 8;
  const totals = days.map((_, i) => sum(series.map((sr) => sr.values[i] || 0)));
  const max = Math.max(1, ...totals);
  const step = niceStep(max);
  const top = Math.ceil(max / step) * step || 1;
  const x0 = L, x1 = W - 4, y0 = T, y1 = H - B;
  const bw = (x1 - x0) / days.length;
  const Y = (v) => y1 - (v / top) * (y1 - y0);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Chart by day" });
  for (let v = 0; v <= top + 1e-9; v += step) {
    svg.append(s("line", { class: "gl", x1: x0, x2: x1, y1: Y(v), y2: Y(v) }), s("text", { class: "ax", x: x0 - 6, y: Y(v) + 3, "text-anchor": "end", text: fmt(v) }));
  }
  const ticks = Math.min(6, days.length);
  for (let t = 0; t < ticks; t++) {
    const i = Math.round((t / Math.max(1, ticks - 1)) * (days.length - 1));
    svg.append(s("text", { class: "ax", x: x0 + bw * (i + 0.5), y: H - 4, "text-anchor": t === 0 ? "start" : t === ticks - 1 ? "end" : "middle", text: shortDay(days[i]) }));
  }
  if (line && series.length === 1) {
    const vals = series[0].values;
    const X = (i) => x0 + bw * (i + 0.5);
    const pts = vals.map((v, i) => [X(i), Y(v || 0)]);
    const d = pts.map(([px, py], i) => `${i ? "L" : "M"}${px.toFixed(1)} ${py.toFixed(1)}`).join("");
    svg.append(s("path", { class: "area", d: `${d}L${X(vals.length - 1).toFixed(1)} ${y1}L${X(0).toFixed(1)} ${y1}Z` }), s("path", { class: "line", d }));
  } else {
    days.forEach((_, i) => {
      let acc = 0;
      series.forEach((sr, j) => {
        const v = sr.values[i] || 0;
        if (!v) return;
        const ya = Y(acc + v), yb = Y(acc);
        svg.append(s("rect", { class: seriesClass(j, sr.key), x: x0 + bw * i + bw * 0.14, width: Math.max(1, bw * 0.72), y: ya, height: Math.max(0.5, yb - ya - 0.5), rx: Math.min(2, bw * 0.2) }));
        acc += v;
      });
    });
  }
  const hair = s("line", { class: "hair", y1: y0, y2: y1, x1: x0, x2: x0, visibility: "hidden" });
  const dot = line ? s("circle", { class: "dot", r: 3.5, cx: x0, cy: y1, visibility: "hidden" }) : null;
  svg.append(hair, dot);
  const wrap = h("div", { class: "chart" }, svg);
  const tip = tipFor(wrap);
  svg.addEventListener("pointermove", (ev) => {
    const r = svg.getBoundingClientRect();
    const px = ((ev.clientX - r.left) / r.width) * W;
    const i = Math.max(0, Math.min(days.length - 1, Math.floor((px - x0) / bw)));
    const cx = x0 + bw * (i + 0.5);
    hair.setAttribute("x1", cx); hair.setAttribute("x2", cx); hair.setAttribute("visibility", "visible");
    if (dot) { dot.setAttribute("cx", cx); dot.setAttribute("cy", Y(series[0].values[i] || 0)); dot.setAttribute("visibility", "visible"); }
    const rows = series.map((sr, j) => ({ k: series.length > 1 ? keyLabel(sr.key) : "Value", v: fmt(sr.values[i] || 0), cls: series.length > 1 ? seriesClass(j, sr.key) : null })).filter((r, j) => series.length === 1 || series[j].values[i]);
    if (series.length > 1) rows.push({ k: "Total", v: fmt(totals[i]) });
    tip.show((cx / W) * r.width, (Y(totals[i]) / H) * r.height, shortDay(days[i]), rows);
  });
  svg.addEventListener("pointerleave", () => { tip.hide(); hair.setAttribute("visibility", "hidden"); dot?.setAttribute("visibility", "hidden"); });
  const out = h("div", { class: "chart-block" }, wrap);
  if (series.length > 1) out.prepend(legend(series.map((sr) => sr.key), keyLabel));
  return out;
}

function niceStep(max) {
  const raw = max / 4;
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  const m = raw / p;
  return Math.max(1, (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p);
}

/** Horizontal bars: [{label, value, sub, cls}]. */
export function bars(rows, { fmt = num, max } = {}) {
  const top = max ?? Math.max(1, ...rows.map((r) => r.value));
  return h("div", { class: "bars" }, rows.map((r) =>
    h("div", { class: "bar" },
      h("span", { class: "l", title: r.label, text: r.label }),
      h("span", { class: "n", text: r.valueText ?? fmt(r.value) }),
      h("span", { class: "track" }, h("span", { class: `fill${r.cls ? ` ${r.cls}` : ""}`, vars: { "--w": `${Math.max(0.5, (100 * r.value) / top)}%` } })),
      r.sub ? h("span", { class: "sub", text: r.sub }) : null)));
}

/** Horizontal stacked bars: [{label, parts: [{key, v, cls}], sub}], each as a share of its own total. */
export function stackBars(rows, { keys, keyLabel = pretty, valueText, keyClass } = {}) {
  return h("div", { class: "chart-block" },
    keys ? legend(keys, keyLabel, keyClass) : null,
    h("div", { class: "bars" }, rows.map((r) => {
      const t = sum(r.parts.map((p) => p.v)) || 1;
      return h("div", { class: "bar", title: r.parts.map((p) => `${keyLabel(p.key)}: ${num(p.v)}`).join("\n") },
        h("span", { class: "l", title: r.label, text: r.label }),
        h("span", { class: "n", text: valueText ? valueText(r) : num(t) }),
        h("span", { class: "track stack" }, r.parts.filter((p) => p.v > 0).map((p) => h("span", { class: `fill ${p.cls}`, vars: { "--w": `${(100 * p.v) / t}%` } }))),
        r.sub ? h("span", { class: "sub", text: r.sub }) : null);
    })));
}

/** Columns over ordered buckets: [{x, n}]. */
export function histogram(cols, { fmt = num } = {}) {
  const max = Math.max(1, ...cols.map((c) => c.n));
  return h("div", { class: "hist" }, cols.map((c) =>
    h("div", { class: "col", title: `${c.x}: ${fmt(c.n)}` },
      h("span", { class: "n", text: c.n ? fmt(c.n) : "" }),
      h("span", { class: "t", vars: { "--h": `${(100 * c.n) / max}%` } }),
      h("span", { class: "x", text: c.x }))));
}

/** A plain table: head is a list of [label, align] or labels; cells may be nodes. */
export function table(head, rows) {
  return h("div", { class: "scroll" }, h("table", { class: "tbl" },
    h("thead", {}, h("tr", {}, head.map((c) => { const [t, a] = Array.isArray(c) ? c : [c]; return h("th", { class: a === "r" ? "r" : null, text: t }); }))),
    h("tbody", {}, rows.map((r) => h("tr", {}, r.map((c, i) => { const a = Array.isArray(head[i]) ? head[i][1] : null; return h("td", { class: a === "r" ? "r" : null }, c instanceof Node ? c : String(c ?? "—")); }))))));
}
export const meter = (x, cls = "") => h("span", { class: `meter ${cls}` }, h("i", { vars: { "--w": `${Math.max(0, Math.min(1, x || 0)) * 100}%` } }));

/** A heatmap of rows by columns of shares 0..1 (cohorts by week): [{label, size, cells: [share|null]}]. */
export function heatmap(rows, cols) {
  return h("div", { class: "scroll" }, h("table", { class: "tbl heat" },
    h("thead", {}, h("tr", {}, h("th", { text: "Cohort" }), h("th", { class: "r", text: "Installs" }), cols.map((c) => h("th", { class: "r", text: c })))),
    h("tbody", {}, rows.map((r) => h("tr", {}, h("td", { text: r.label }), h("td", { class: "r", text: num(r.size) }),
      cols.map((_, i) => {
        const v = r.cells[i];
        return h("td", { class: "r hc", title: v === null || v === undefined ? "" : `${(v * 100).toFixed(1)}%` },
          v === null || v === undefined ? "" : h("span", { class: "heat-cell", vars: { "--a": String(0.08 + 0.82 * v) } }, `${Math.round(v * 100)}%`));
      }))))));
}

/** A funnel: [{label, n, note}] with the conversion from the step before. */
export function funnel(steps) {
  const max = Math.max(1, ...steps.map((st) => st.n ?? 0));
  return h("ol", { class: "funnel" }, steps.map((st, i) => {
    const prev = i ? steps[i - 1].n : null;
    const conv = st.n !== null && prev ? st.n / prev : null;
    return h("li", {},
      h("div", { class: "f-head" }, h("span", { class: "f-label", text: st.label }), h("span", { class: "f-n", text: st.n === null ? "—" : num(st.n) })),
      h("span", { class: "track" }, h("span", { class: "fill", vars: { "--w": `${st.n ? Math.max(0.6, (100 * st.n) / max) : 0}%` } })),
      h("div", { class: "f-foot" }, h("span", { text: st.note || "" }), i ? h("span", { class: "f-conv", text: st.n === null || prev === null ? "no data yet" : `${pct(conv, 1)} of the step before` }) : null));
  }));
}

// ---- freshness ----
/** "just now", "4 min ago", "2 h ago", "3 d ago" from an ISO time (or ms), against `now`; "—" when unknown. */
export function ago(when, now = Date.now()) {
  const t = typeof when === "number" ? when : Date.parse(when ?? "");
  if (!Number.isFinite(t)) return "—";
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 172800) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

/** Runs `run` every `every` ms while the page is visible, and not at all while it is hidden (visibilitychange). Coming
 *  back after the interval has passed runs it at once. `reset()` restarts the wait (after a manual refresh);
 *  `stop()` ends it. `doc` and the timer functions are parameters so the test can drive them. */
export function autoRefresh(run, { every = 60000, doc = document, now = () => Date.now(), timers = globalThis } = {}) {
  let timer = null;
  let last = now();
  let stopped = false;
  const visible = () => doc.visibilityState !== "hidden";
  const clear = () => { if (timer !== null) timers.clearTimeout(timer); timer = null; };
  const arm = (wait) => { clear(); if (!stopped && visible()) timer = timers.setTimeout(tick, Math.max(0, wait)); };
  async function tick() {
    timer = null;
    last = now();
    try { await run(); } catch { /* the page shows its own error; the next tick tries again */ }
    arm(every);
  }
  const onVisibility = () => { if (visible()) arm(last + every - now()); else clear(); };
  doc.addEventListener("visibilitychange", onVisibility);
  arm(every);
  return {
    reset() { last = now(); arm(every); },
    stop() { stopped = true; clear(); doc.removeEventListener("visibilitychange", onVisibility); },
    get armed() { return timer !== null; },
  };
}
