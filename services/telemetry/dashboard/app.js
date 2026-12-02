// The owner's dashboard: sign-in, the shell, the range, and the page the path names (/dashboard/<page>).
// The token is pasted once and kept in this browser's localStorage; it is sent only as a bearer header to /v1/stats*.
import { $, AuthError, addDays, api, dayList, h, pref, theme, token, utcDay } from "./common.js";
import { PAGES } from "./pages.js";
import { algorithmPage } from "./algorithm.js";
import { reportPage } from "./report.js";

const ALL = { ...PAGES, algorithm: { title: "Algorithm", render: algorithmPage }, report: { title: "Weekly report", render: reportPage } };
const ORDER = ["overview", "growth", "marketing", "health", "usage", "quality", "algorithm", "report"];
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
const ctx = {
  get range() { return range; },
  today: utcDay(),
  since: () => addDays(utcDay(), -range),
  days: () => dayList(addDays(utcDay(), -range), addDays(utcDay(), -1)), // finished days only: today is still filling
  stats: () => once(`stats:${range}`, () => api(`/v1/stats?days=${range}`)),
  statsLong: () => once(`stats:${long()}`, () => api(`/v1/stats?days=${long()}`)),
  growth: () => once(`growth:${long()}`, () => api(`/v1/stats/growth?days=${long()}`)),
  marketing: () => once(`marketing:${long()}`, () => api(`/v1/stats/marketing?days=${long()}`)),
  algorithm: () => once(`algorithm:${range}`, () => api(`/v1/stats/algorithm?days=${Math.max(range, 90)}`)),
  tuning: () => once("tuning", () => api("/v1/tuning", { auth: false })),
};

function signIn(message = "") {
  $("#app").hidden = true;
  $("#signin").hidden = false;
  $("#signin-error").textContent = message;
  $("#token").value = "";
  $("#token").focus();
}

async function draw() {
  const main = $("#main");
  const info = ALL[page];
  document.title = `${info.title} · Form Studio statistics`;
  for (const b of document.querySelectorAll(".seg button")) b.setAttribute("aria-pressed", String(Number(b.dataset.days) === range));
  $("#status").textContent = "Loading…";
  $("#status").className = "status";
  main.setAttribute("aria-busy", "true");
  try {
    const body = await info.render(ctx);
    main.replaceChildren(...[body].flat());
    $("#status").textContent = `Updated ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · last ${range} days`;
  } catch (e) {
    if (e instanceof AuthError) { token.clear(); cache.clear(); signIn("The token no longer works. Paste it again."); return; }
    $("#status").textContent = e.message || "Could not reach the service.";
    $("#status").className = "status bad";
  } finally {
    main.removeAttribute("aria-busy");
  }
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
$("#signout").addEventListener("click", () => { token.clear(); cache.clear(); $("#main").replaceChildren(); signIn("Signed out. The token is removed from this browser."); });
$("#theme").addEventListener("click", () => theme.toggle());
$("#print").addEventListener("click", () => window.print());

if (token.get()) shell();
else signIn();
