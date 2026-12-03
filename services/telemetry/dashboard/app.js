// The owner's dashboard: sign-in, the shell, the range, and the page the path names (/dashboard/<page>).
// The token is pasted once and kept in this browser's localStorage; it is sent only as a bearer header to /v1/stats*.
import { $, AuthError, addDays, ago, api, autoRefresh, dayList, h, pref, shortDay, theme, token, utcDay } from "./common.js";
import { PAGES } from "./pages.js";
import { algorithmPage } from "./algorithm.js";
import { reportPage } from "./report.js";
import { sendingPage } from "./sending.js";

const ALL = { ...PAGES, algorithm: { title: "Algorithm", render: algorithmPage }, report: { title: "Weekly report", render: reportPage },
  sending: { title: "Sending", render: sendingPage } };
const ORDER = ["overview", "growth", "marketing", "health", "usage", "quality", "algorithm", "report", "sending"];
const RANGES = [7, 30, 90];

theme.init();
const page = (() => {
  const p = location.pathname.replace(/^\/dashboard\/?/, "").replace(/\/$/, "");
  return ORDER.includes(p) ? p : "overview";
})();
let range = RANGES.includes(Number(pref.get("range"))) ? Number(pref.get("range")) : 30;

// every route is fetched once per range; the long window (61 days) backs the 7- and 30-day trends
const cache = new Map();
const once = (key, fn) => { if (!cache.has(key)) cache.set(key, fn().catch((e) => { cache.delete(key); throw e; })); return cache.get(key); };
const long = () => Math.max(range, 61);
let forceGitHub = false; // the Refresh button asks the Worker to skip its 5-minute GitHub cache (it allows that once a minute)
const ctx = {
  get range() { return range; },
  get today() { return utcDay(); },
  since: () => addDays(utcDay(), -range),
  days: () => dayList(addDays(utcDay(), -range), addDays(utcDay(), -1)), // finished days only: today is still filling
  stats: () => once(`stats:${range}`, () => api(`/v1/stats?days=${range}`)),
  statsLong: () => once(`stats:${long()}`, () => api(`/v1/stats?days=${long()}`)),
  growth: () => once(`growth:${long()}`, () => api(`/v1/stats/growth?days=${long()}`)),
  marketing: () => once(`marketing:${long()}`, () => api(`/v1/stats/marketing?days=${long()}`)),
  algorithm: () => once(`algorithm:${range}`, () => api(`/v1/stats/algorithm?days=${Math.max(range, 90)}`)),
  tuning: () => once("tuning", () => api("/v1/tuning", { auth: false })),
  schedule: () => once("schedule", () => api("/v1/stats/schedule")),
  // close to live: today so far, and GitHub's public numbers (null when GitHub did not answer: the page says so)
  live: () => once("live", () => api("/v1/stats/live")),
  github: () => once("github", () => api(`/v1/stats/github${forceGitHub ? "?refresh=1" : ""}`)).catch((e) => { if (e instanceof AuthError) throw e; return null; }),
};

// how fresh each source is, under the header: live, GitHub (cached up to 5 min), hourly marketing, daily summaries
const fresh = { live: null, github: null, marketing: null, summaries: null };
const SOURCES = [
  ["live", "Today so far", "Live: a copy is counted on its first start of the UTC day, as it starts."],
  ["github", "GitHub", "Stars, forks, issues and downloads from GitHub, cached by the service for up to 5 minutes."],
  ["marketing", "Marketing", "Collected every hour. GitHub's repository traffic itself only updates about once a day on GitHub's side."],
  ["summaries", "Usage summaries", "As the Sending page sets it: hourly (today so far, each hour) or daily (the finished days, once a day), per kind."],
];
function freshText(key) {
  const v = fresh[key];
  if (!v) return "not yet";
  if (key === "summaries") return v.day ? `through ${shortDay(v.day)}` : "none yet";
  return `updated ${ago(v)}`;
}
function drawFresh() {
  const el = $("#fresh");
  if (!el) return;
  el.replaceChildren(...SOURCES.map(([key, label, tip]) => h("span", { class: "fresh-item", title: tip, "data-source": key },
    h("b", { text: label }), " ", h("span", { text: freshText(key) }))));
}
async function loadFresh() {
  const [lv, gh, mk] = await Promise.allSettled([ctx.live(), ctx.github(), ctx.marketing()]);
  if (lv.status === "fulfilled") { fresh.live = lv.value.now; fresh.summaries = { day: lv.value.summaries?.latest_day ?? null }; }
  if (gh.status === "fulfilled" && gh.value) fresh.github = gh.value.fetched_at;
  if (mk.status === "fulfilled") { const u = Object.values(mk.value?.updated || {}).sort(); fresh.marketing = u.at(-1) ?? null; }
  drawFresh();
}

function signIn(message = "") {
  $("#app").hidden = true;
  $("#signin").hidden = false;
  $("#signin-error").textContent = message;
  $("#token").value = "";
  $("#token").focus();
}

/** Draws the page. `quiet` (a refresh): keeps what is on screen until the new numbers are in, then keeps the scroll
 *  position and the problems that were open, so a refresh every minute never jumps the page. */
async function draw({ quiet = false } = {}) {
  const main = $("#main");
  const info = ALL[page];
  document.title = `${info.title} · Form Studio statistics`;
  for (const b of document.querySelectorAll(".seg button")) b.setAttribute("aria-pressed", String(Number(b.dataset.days) === range));
  if (!quiet) {
    $("#status").textContent = "Loading…";
    $("#status").className = "status";
  }
  main.setAttribute("aria-busy", "true");
  try {
    const [body] = await Promise.all([info.render(ctx), loadFresh()]);
    const y = window.scrollY;
    const open = new Set([...main.querySelectorAll("details[open] > summary")].map((x) => x.textContent));
    main.replaceChildren(...[body].flat());
    if (quiet) {
      for (const d of main.querySelectorAll("details")) if (open.has(d.querySelector("summary")?.textContent)) d.open = true;
      window.scrollTo?.(0, y);
    }
    $("#status").textContent = `Updated ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · last ${range} days`;
    $("#status").className = "status";
  } catch (e) {
    if (e instanceof AuthError) { token.clear(); cache.clear(); timer?.stop(); timer = null; signIn("The token no longer works. Paste it again."); return; }
    $("#status").textContent = e.message || "Could not reach the service.";
    $("#status").className = "status bad";
  } finally {
    main.removeAttribute("aria-busy");
  }
}

// refresh: every 60 s while the tab is visible (paused while hidden), and now with the Refresh button
let timer = null;
let busy = null;
function refresh({ manual = false } = {}) {
  if (busy) return busy;
  const btn = $("#refresh");
  btn.setAttribute("aria-busy", "true");
  btn.classList.add("spinning");
  if (manual) { $("#status").textContent = "Refreshing…"; $("#status").className = "status"; }
  cache.clear();
  forceGitHub = manual;
  busy = draw({ quiet: true }).finally(() => {
    forceGitHub = false;
    busy = null;
    btn.removeAttribute("aria-busy");
    btn.classList.remove("spinning");
    if (manual) timer?.reset();
  });
  return busy;
}

function shell() {
  const tabs = $("#tabs");
  tabs.replaceChildren(...ORDER.map((p) => h("a", { href: `/dashboard/${p === "overview" ? "" : p}`, "aria-current": p === page ? "page" : null, text: ALL[p].title })));
  $("#range").replaceChildren(...RANGES.map((d) => h("button", { type: "button", "data-days": d, "aria-pressed": String(d === range), text: `${d}d`, onclick: () => {
    range = d;
    pref.set("range", String(d));
    draw();
  } })));
  $("#signin").hidden = true;
  $("#app").hidden = false;
  document.body.dataset.page = page;
  draw();
  timer?.stop();
  timer = autoRefresh(() => refresh());
}

$("#signin-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const t = $("#token").value.trim();
  if (!t) return;
  const btn = $("#signin-form button");
  btn.disabled = true;
  $("#signin-error").textContent = "";
  token.set(t);
  try {
    await api("/v1/stats?days=1"); // the only check: the Worker's own gate
    shell();
  } catch (e) {
    token.clear();
    $("#signin-error").textContent = e instanceof AuthError ? "That token was refused." : e.message || "Could not reach the service.";
  } finally {
    btn.disabled = false;
  }
});
$("#signout").addEventListener("click", () => { timer?.stop(); timer = null; token.clear(); cache.clear(); $("#main").replaceChildren(); signIn("Signed out. The token is removed from this browser."); });
$("#refresh").addEventListener("click", () => refresh({ manual: true }));
setInterval(drawFresh, 30000); // "updated X min ago" keeps counting between refreshes
$("#theme").addEventListener("click", () => theme.toggle());
$("#print").addEventListener("click", () => window.print());

if (token.get()) shell();
else signIn();
