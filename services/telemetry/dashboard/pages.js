// The dashboard's pages: Overview, Growth, Marketing, Health, Usage and Quality. Each one reads the Worker's routes
// through ctx, derives what it shows, and says "No data yet" wherever nothing has arrived. No number is invented:
// a day with no data is a gap, not a zero.
import {
  addDays, bars, card, dayList, empty, entries, funnel, h, has, heatmap, histogram, meter, ms, num, pct, pretty, section,
  seriesClass, shortDay, sorted, stackBars, sum, table, tile, timeChart, topKeys, total, trend,
} from "./common.js";

// the bucket lists the app sends (form/usage_signal.py), in order
export const B = {
  tries: ["1", "2", "3-5", "6-10", "11+"],
  edits: ["1", "2-3", "4-10", "11+"],
  retries: ["1", "2", "3-5", "6+"],
  minutes: ["0-1m", "1-5m", "5-15m", "15-60m", "1-4h", "4-24h", "1d+"],
  cents: ["0-9c", "10-49c", "50-199c", "200-999c", "1000c+"],
  tokens: ["0-9k", "10k-99k", "100k-999k", "1m+"],
};
// the app-use lists (services/telemetry/src/lists.json, written from form/usage_app.py), in order
export const L = {
  start: ["0-0.5s", "0.5-1s", "1-2s", "2-5s", "5-10s", "10s+"],
  memory: ["0-256m", "256-512m", "512m-1g", "1-2g", "2-4g", "4-8g", "8g+"],
  frame: ["0-8ms", "8-16ms", "16-33ms", "33-50ms", "50-100ms", "100ms+"],
  per_day: ["1", "2", "3-5", "6-10", "11+"],
  session: ["0-1m", "1-10m", "10-30m", "30-60m", "1-3h", "3-8h", "8h+"],
  visit: ["0-10s", "10-60s", "1-5m", "5-30m", "30m-2h", "2h+"],
  cores: ["1-2", "3-4", "5-8", "9-16", "17+"],
  ram: ["0-4g", "4-8g", "8-16g", "16-32g", "32-64g", "64g+"],
  gpu: ["apple", "nvidia", "amd", "intel", "software", "other"],
  results: ["done", "failed", "cancelled"],
  funnel: ["app_started", "first_run_shown", "first_run_done", "home_shown", "consent_answered", "first_prompt", "first_design", "first_pass", "first_export", "first_accept"],
};
const RESULT_CLS = { done: "s-pass", failed: "s-fail", cancelled: "s-unproven" };
const ordered = (m, order) => [...order.filter((k) => m?.[k]), ...Object.keys(m || {}).filter((k) => !order.includes(k))];

/** The NPS answers: counts per group, their shares, and the score (9-10 less 0-6, in points), or null with none. */
export function npsOf(n) {
  const g = { "0-6": n?.["0-6"] ?? 0, "7-8": n?.["7-8"] ?? 0, "9-10": n?.["9-10"] ?? 0 };
  const answered = g["0-6"] + g["7-8"] + g["9-10"];
  return { ...g, answered, score: answered ? Math.round(((g["9-10"] - g["0-6"]) / answered) * 100) : null };
}
const NPS_KEYS = ["0-6", "7-8", "9-10"];
const NPS_CLS = { "0-6": "s-fail", "7-8": "s-unproven", "9-10": "s-pass" };
const NPS_HINT = "Appears when people answer the optional question in the app (opt-in).";
export const npsSub = (x) => [`${num(x.answered)} answers`, `0–6 ${pct(x["0-6"] / x.answered)} · 7–8 ${pct(x["7-8"] / x.answered)} · 9–10 ${pct(x["9-10"] / x.answered)}`];
function npsCard(n) {
  const x = npsOf(n);
  return card({ title: "Would recommend (NPS)", desc: "0 to 10: how likely to recommend Form Studio. Score: the share of 9–10 less the share of 0–6.",
    csv: () => [["group", "answers"], ...NPS_KEYS.map((k) => [k, x[k]]), ["score", x.score ?? ""]],
    body: x.answered ? h("div", { class: "nps" },
      h("div", { class: "nps-score" }, h("b", { text: `${x.score > 0 ? "+" : ""}${x.score}` }), h("span", { text: `from ${num(x.answered)} answers` })),
      stackBars([{ label: "Answers", parts: NPS_KEYS.map((k) => ({ key: k, v: x[k], cls: NPS_CLS[k] })) }], { keys: NPS_KEYS, keyLabel: (k) => `${k} (${pct(x[k] / x.answered)})`, keyClass: (_, k) => NPS_CLS[k], valueText: () => "" }))
      : empty("No data yet", NPS_HINT) });
}

const CENTS_LABEL = { "0-9c": "< $0.10", "10-49c": "$0.10–0.49", "50-199c": "$0.50–1.99", "200-999c": "$2–9.99", "1000c+": "$10+" };

const flatBuckets = (m) => { const out = {}; for (const by of Object.values(m || {})) for (const [b, n] of entries(by)) out[b] = (out[b] ?? 0) + n; return out; };
const hist = (m, order, label = (x) => x) => histogram(order.map((b) => ({ x: label(b), n: m?.[b] ?? 0 })));
const rowsOf = (m, n = 12, label = pretty) => sorted(m).slice(0, n).map(([k, v]) => ({ label: label(k), value: total(v) }));
const csvMap = (head, m) => () => [head, ...sorted(m).map(([k, v]) => [k, total(v)])];
const csvBuckets = (m) => () => { const out = [["group", "bucket", "count"]]; for (const [g, by] of entries(m)) for (const [b, n] of entries(by)) out.push([g, b, n]); return out; };
const opt = (cond, node, title, hint) => (cond ? node : empty(title, hint));
const OPTIN = "Appears when installs that share statistics send their daily summary.";
// Settings pages by their names since 1.1.0 (form/app/qml/Form/SettingsPages.js): the ids the app sends stay
// settings_<page id>; ids of earlier versions are counted with the page that now holds what they meant
export const SETTINGS_PAGES = { general: "General", chat: "Agents", software: "Modules", printer: "Printing", costs: "Costs",
  appearance: "Appearance", backups: "Backups", updates: "Updates & network", privacy: "Privacy", about: "About" };
export const SETTINGS_ALIASES = { agents: "chat", engines: "software", modules: "software", apps: "software", advanced: "about",
  setup: "software", network: "updates" };
/** A panel or feature map with every settings_<id> under its current page (counts of older ids added in). */
export function settingsMerged(m) {
  const out = {};
  for (const [k, v] of entries(m)) {
    const t = k.startsWith("settings_") ? k.slice(9) : null;
    const key = t === null ? k : `settings_${SETTINGS_ALIASES[t] || t}`;
    out[key] = (out[key] ?? 0) + total(v);
  }
  return out;
}
/** "Settings › Agents" for settings_chat (and its older ids); anything else as pretty() writes it. */
export const panelLabel = (k) => {
  if (!String(k).startsWith("settings_")) return pretty(k);
  const t = k.slice(9), id = SETTINGS_ALIASES[t] || t;
  return `Settings › ${SETTINGS_PAGES[id] || pretty(t)}`;
};
const E12 = "Appears when the app sends usage details (plan row E12).";

// ---- marketing snapshots, as series by day ----
export function market(m) {
  const days = m?.days || {};
  const keys = Object.keys(days).sort();
  const of = (d, src) => days[d]?.[src];
  const latest = (src) => { for (let i = keys.length - 1; i >= 0; i--) if (days[keys[i]][src]) return days[keys[i]][src]; return null; };
  const carry = (points) => { // cumulative counts carried forward from the first known day (a count does not vanish)
    const ks = Object.keys(points).sort();
    return (d) => { let v = null; for (const k of ks) { if (k > d) break; v = points[k]; } return v; };
  };
  const starPts = { ...(latest("github")?.stars_by_day || {}) };
  for (const k of keys) if (typeof of(k, "github")?.stars === "number") starPts[k] = of(k, "github").stars;
  const dlTotal = (d) => { const g = of(d, "github"); return g?.releases ? sum(g.releases.map((r) => sum((r.assets || []).map((a) => a.downloads || 0)))) : null; };
  const traffic = (kind) => { const out = {}; for (const k of keys) for (const x of of(k, "github")?.[kind]?.days || []) out[x.day] = x; return out; };
  const views = traffic("views");
  const clones = traffic("clones");
  const level = (src, f) => (d) => { const v = of(d, src)?.[f]; return typeof v === "number" ? v : null; };
  return {
    has: (src) => keys.some((k) => days[k][src]),
    latest,
    stars: carry(starPts),
    hasStars: Object.keys(starPts).length > 0,
    downloads: (d) => { const a = dlTotal(d); const b = dlTotal(addDays(d, -1)); return a === null || b === null ? null : Math.max(0, a - b); },
    downloadsTotal: dlTotal,
    views: (d) => views[d]?.count ?? null,
    viewers: (d) => views[d]?.uniques ?? null,
    clones: (d) => clones[d]?.count ?? null,
    visits: level("site", "visits"),
    pageviews: level("site", "pageviews"),
    members: level("discord", "members"),
    joins: level("discord", "joins"),
    // leaves, when the bot cannot count them: the joins less the day's net change in members
    leaves: (d) => {
      const v = level("discord", "leaves")(d);
      if (v !== null) return v;
      const j = level("discord", "joins")(d), a = level("discord", "members")(d), b = level("discord", "members")(addDays(d, -1));
      return j === null || a === null || b === null ? null : Math.max(0, j - (a - b));
    },
    messages: level("discord", "messages"),
    sponsors: level("sponsors", "count"),
    forks: level("github", "forks"),
    watchers: level("github", "watchers"),
    sumIn: (days2, f) => { const v = days2.map(f).filter((x) => x !== null); return v.length ? sum(v) : null; },
    merged: (src, f, dl) => { const out = {}; for (const d of dl) for (const x of of(d, src)?.[f] || []) { const k = x.path ?? x.referrer ?? x.host ?? x.code ?? x.type ?? x.name; out[k] = (out[k] ?? 0) + (x.n ?? x.count ?? 0); } return out; },
  };
}

const lastIn = (dl, f) => { for (let i = dl.length - 1; i >= 0; i--) { const v = f(dl[i]); if (v !== null && v !== undefined) return v; } return null; };
const seriesOf = (dl, f) => dl.map((d) => f(d));
const allNull = (vals) => vals.every((v) => v === null || v === undefined);
const lineCard = (title, dl, f, { desc, hint, fmt, meta, wide } = {}) => {
  const vals = seriesOf(dl, f);
  return card({ title, desc, meta, wide, csv: () => [["day", "value"], ...dl.map((d, i) => [d, vals[i] ?? ""])],
    body: allNull(vals) ? empty("No data yet", hint) : timeChart(dl, [{ key: title, values: vals.map((v) => v ?? 0) }], { line: true, fmt, wide }) });
};

// ---- close to live: today so far (the anonymous count, as copies start) and GitHub now (cached up to 5 minutes) ----
const LIVE_HINT = "Counts copies on their first start of the UTC day, as they start. Usage summaries cover finished days only.";
const GH_DOWN = "GitHub did not answer the service just now; the hourly numbers on the Marketing page still show.";

export function todaySection(lv) {
  const t = lv?.today, y = lv?.yesterday;
  const seen = (t?.installs ?? 0) > 0;
  const k = [
    { k: "Installs seen today", v: lv ? num(t.installs) : null, sub: `yesterday ${num(y?.installs ?? 0)} (whole day)`, noTrend: true, hint: "Could not read today's count." },
    { k: "New installs today", v: lv ? num(t.new) : null, sub: "first day of counting (a local flag, no id)", noTrend: true, hint: "Could not read today's count." },
    { k: "Failed starts today", v: lv ? num(t.failed) : null, sub: seen ? `${pct(t.failed / t.installs, 1)} of today's starts` : "of today's starts", noTrend: true, hint: "Could not read today's count." },
    { k: "Summaries in today", v: lv ? num(lv.summaries.batches_today) : null, sub: lv?.summaries.latest_day ? `daily; they cover days up to ${shortDay(lv.summaries.latest_day)}` : "daily, once per sharing install", noTrend: true, hint: OPTIN },
  ];
  const rowsFrom = (m, label = (x) => x) => sorted(m).map(([key, v]) => ({ label: label(key), value: v }));
  return section("Today so far", `${lv ? shortDay(lv.day) : "Today"} (UTC), live`, LIVE_HINT,
    h("div", { class: "tiles wide-span" }, k.map(tile)),
    card({ title: "Today by version", meta: "live", csv: () => [["version", "installs"], ...sorted(t?.by_version).map(([key, v]) => [key, v])],
      body: seen ? bars(rowsFrom(t.by_version)) : empty("None yet today", LIVE_HINT) }),
    card({ title: "Today by system", meta: "live", csv: () => [["system", "installs"], ...sorted(t?.by_os).map(([key, v]) => [key, v])],
      body: seen ? bars(rowsFrom(t.by_os, pretty)) : empty("None yet today", LIVE_HINT) }));
}

export function githubNowCard(gh, { wide = false } = {}) {
  const rel = gh?.releases || [];
  const latest = rel[0];
  const meta = gh ? `${gh.stale ? "last good answer" : "cached up to 5 min"}` : null;
  return card({ title: "GitHub now", meta, wide,
    desc: "Stars, forks, watchers, open issues and the latest releases' downloads, from GitHub's API. Repository traffic is not here: GitHub only updates it about once a day.",
    csv: () => (gh ? [["what", "value"], ["stars", gh.stars], ["forks", gh.forks], ["watchers", gh.watchers], ["open issues", gh.open_issues], ["open pull requests", gh.open_prs ?? ""],
      ...rel.flatMap((r) => r.assets.map((a) => [`${r.tag} ${a.name}`, a.downloads]))] : null),
    body: gh ? h("div", {},
      h("dl", { class: "kv" }, [["Stars", gh.stars], ["Forks", gh.forks], ["Watchers", gh.watchers], [gh.issues_include_prs ? "Open issues and PRs" : "Open issues", gh.open_issues], ...(gh.open_prs === null ? [] : [["Open pull requests", gh.open_prs]])]
        .map(([key, v]) => h("div", {}, h("dt", { text: key }), h("dd", { class: "big", text: num(v) })))),
      latest ? table(["Release", "Asset", ["Downloads", "r"]], rel.flatMap((r) => (r.assets.length ? r.assets : [{ name: "(no assets)", downloads: 0 }]).map((a) => [`${r.tag}${r.prerelease ? " (pre)" : ""}`, a.name, num(a.downloads)])))
        : empty("No releases yet", "Downloads appear with the first published release."))
      : empty("Not available", GH_DOWN) });
}

// ---- Overview ----
async function overview(ctx) {
  const [g, m, st, sl, lv, gh] = await Promise.all([ctx.growth(), ctx.marketing(), ctx.stats(), ctx.statsLong(), ctx.live().catch(() => null), ctx.github()]);
  const nps = npsOf(st.nps);
  // problem reports per day, summed over signatures (opt-in); a day without any is a gap until the first report
  const probDays = {};
  for (const c of Object.values(sl.crashes || {})) for (const [d, n] of entries(c.days)) probDays[d] = (probDays[d] ?? 0) + n;
  const anyProb = Object.keys(probDays).length > 0;
  const prob = (d) => (anyProb ? probDays[d] ?? 0 : null);
  const mk = market(m);
  const P = g.ping.days, D = g.daily;
  const dl = ctx.days();
  const optin = Object.values(D).some((x) => x.sharing > 0);
  const dai = (d) => P[d]?.total ?? null;
  const T = (f, kind) => ({ t7: trend(f, 7, kind), t30: trend(f, 30, kind) });
  const rateOver = (f) => { const v = dl.map(f).filter(Boolean); const a = sum(v.map((x) => x[0])), b = sum(v.map((x) => x[1])); return b ? a / b : null; };
  const anyPing = Object.keys(P).length > 0;
  const k = [
    { k: "Active installs today", v: anyPing ? num(P[ctx.today]?.total ?? 0) : null, sub: `yesterday ${num(P[addDays(ctx.today, -1)]?.total ?? 0)}`, ...T(dai, "level"), spark: dl.map(dai), kind: "level", hint: "Appears with the first anonymous count." },
    { k: "Weekly active (sharing)", v: optin ? num(lastIn(dl, (d) => D[d]?.wau)) : null, ...T((d) => D[d]?.wau ?? null, "level"), spark: dl.map((d) => D[d]?.wau ?? null), kind: "level", hint: OPTIN },
    { k: "Monthly active (sharing)", v: optin ? num(lastIn(dl, (d) => D[d]?.mau)) : null, ...T((d) => D[d]?.mau ?? null, "level"), spark: dl.map((d) => D[d]?.mau ?? null), kind: "level", hint: OPTIN },
    { k: "New installs (sharing)", v: optin ? num(sum(dl.map((d) => D[d]?.new ?? 0))) : null, ...T((d) => D[d]?.new ?? null), spark: dl.map((d) => D[d]?.new ?? null), hint: OPTIN },
    { k: "Share rate", v: optin && anyPing ? pct(rateOver((d) => (P[d]?.total ? [Math.min(D[d]?.sharing ?? 0, P[d].total), P[d].total] : null)), 1) : null, kind: "rate",
      ...T((d) => (P[d]?.total ? [Math.min(D[d]?.sharing ?? 0, P[d].total), P[d].total] : null), "rate"), spark: dl.map((d) => (P[d]?.total ? (D[d]?.sharing ?? 0) / P[d].total : null)), hint: "Sharing installs over daily active installs." },
    { k: "Crash-free starts", v: anyPing ? pct(rateOver((d) => (P[d] ? [P[d].total - P[d].failed, P[d].total] : null)), 1) : null, kind: "rate",
      ...T((d) => (P[d] ? [P[d].total - P[d].failed, P[d].total] : null), "rate"), spark: dl.map((d) => (P[d]?.total ? 1 - P[d].failed / P[d].total : null)), hint: "Appears with the first anonymous count." },
    { k: "Designs accepted", v: optin ? num(sum(dl.map((d) => D[d]?.accepted ?? 0))) : null, ...T((d) => D[d]?.accepted ?? null), spark: dl.map((d) => D[d]?.accepted ?? null), hint: OPTIN },
    { k: "GitHub stars", v: mk.hasStars ? num(lastIn(dl, mk.stars)) : null, ...T(mk.stars, "level"), spark: dl.map(mk.stars), kind: "level", hint: "Appears after the first daily collection." },
    { k: "Site visitors", v: mk.has("site") ? num(mk.sumIn(dl, mk.visits)) : null, ...T(mk.visits), spark: dl.map(mk.visits), hint: "Appears when Web Analytics data is collected." },
    { k: "Downloads", v: mk.has("github") && mk.sumIn(dl, mk.downloads) !== null ? num(mk.sumIn(dl, mk.downloads)) : null, ...T(mk.downloads), spark: dl.map(mk.downloads), hint: "Counted from the second daily collection." },
    { k: "Discord members", v: mk.has("discord") ? num(lastIn(dl, mk.members)) : null, ...T(mk.members, "level"), spark: dl.map(mk.members), kind: "level", hint: "Appears after the first daily collection." },
    { k: "Problem reports", v: anyProb ? num(sum(dl.map(prob))) : null, ...T(prob), spark: dl.map(prob), invert: true, hint: "Appears when the app sends problem reports (opt-in)." },
    { k: "NPS", v: nps.answered ? `${nps.score > 0 ? "+" : ""}${nps.score}` : null, noTrend: true, sub: nps.answered ? npsSub(nps) : null, hint: NPS_HINT },
    { k: "Sponsors", v: mk.has("sponsors") ? num(lastIn(dl, mk.sponsors)) : null, ...T(mk.sponsors, "level"), spark: dl.map(mk.sponsors), kind: "level", hint: "Needs the SPONSORS_TOKEN secret." },
  ];
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Overview" }), h("h1", { text: "How Form Studio is doing" }),
      h("p", { text: "Every number is an aggregate. Trends compare the last 7 and 30 finished days with the ones before." })),
    todaySection(lv),
    h("div", { class: "tiles" }, k.map(tile)),
    section("GitHub", "Right now", "Live from GitHub through the service's 5-minute cache; the Refresh button asks again (at most once a minute).", githubNowCard(gh, { wide: true })),
    section("Growth", "Installs and interest", null,
      lineCard("Daily active installs", dl, dai, { desc: "The anonymous daily count: one per running copy per day.", hint: "Appears with the first anonymous count.", wide: true }),
      lineCard("Release downloads per day", dl, mk.downloads, { hint: "Counted from the second daily collection." }),
      lineCard("Site visitors per day", dl, mk.visits, { hint: "Appears when Web Analytics data is collected." })),
  ];
}

// ---- Growth ----
async function growthPage(ctx) {
  const [g, m, st] = await Promise.all([ctx.growth(), ctx.marketing(), ctx.stats()]);
  const mk = market(m);
  const dl = ctx.days();
  const P = g.ping.days, D = g.daily;
  const f = g.funnel;
  const steps = [
    { label: "Site visitors", n: mk.sumIn(dl, mk.visits), note: "Cloudflare Web Analytics, cookieless" },
    { label: "Release downloads", n: mk.sumIn(dl, mk.downloads), note: "every asset on GitHub Releases" },
    { label: "First launches", n: f.first_launches || null, note: "the anonymous count's first day: no id, a counter only" },
    { label: "New installs that share", n: f.new_installs || null, note: "opt-in only: of the first launches, the copies that also share statistics" },
    { label: "Made a design", n: f.new_installs ? f.made : null, note: "of those installs" },
    { label: "Accepted a design", n: f.new_installs ? f.accepted : null, note: "released or approved" },
    { label: "Exported", n: f.new_installs ? f.exported : null, note: "STEP, STL, 3MF and the rest" },
  ];
  // versions per day (anonymous count) and OS per day
  const vt = {}; for (const d of dl) for (const [v, n] of entries(P[d]?.by_version)) vt[v] = (vt[v] ?? 0) + n;
  const vkeys = topKeys(vt, 5);
  const vseries = vkeys.map((key) => ({ key, values: dl.map((d) => key === "other" ? sum(entries(P[d]?.by_version).filter(([v]) => !vkeys.includes(v)).map(([, n]) => n)) : P[d]?.by_version?.[key] ?? 0) }));
  const A = st.active || {};
  const ot = {}; for (const d of dl) for (const [o, n] of entries(A[d]?.by_os)) ot[o] = (ot[o] ?? 0) + n;
  const okeys = topKeys(ot, 5);
  const oseries = okeys.map((key) => ({ key, values: dl.map((d) => key === "other" ? sum(entries(A[d]?.by_os).filter(([o]) => !okeys.includes(o)).map(([, n]) => n)) : A[d]?.by_os?.[key] ?? 0) }));
  // adoption: days from a version's first count to half of the day's active installs
  const adoption = entries(g.ping.versions).sort((a, b) => (a[1].first < b[1].first ? 1 : -1)).map(([v, x]) => {
    const share = (d) => (P[d]?.total ? (P[d].by_version?.[v] ?? 0) / P[d].total : 0);
    const half = dayList(x.first).find((d) => share(d) >= 0.5);
    const now = share(addDays(ctx.today, -1)) || share(ctx.today);
    const peak = Math.max(...dayList(x.first).map(share));
    const daysTo = half ? Math.round((Date.parse(half) - Date.parse(x.first)) / 864e5) : null;
    return [v, x.first, daysTo === null ? "not yet" : `${daysTo} d`, pct(now, 0), pct(peak, 0)];
  });
  const R = g.retention;
  const cohortRows = entries(R.cohorts).sort((a, b) => (a[0] < b[0] ? 1 : -1)).slice(0, 12).map(([wk, c]) => ({ label: `Week of ${shortDay(wk)}`, size: c.size, cells: c.weeks.map((n) => (c.size ? n / c.size : null)) }));
  const width = Math.min(13, Math.max(0, ...cohortRows.map((r) => r.cells.length)));
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Growth" }), h("h1", { text: "From a visit to a design" }),
      h("p", { text: g.note })),
    section("Funnel", "Conversion, step by step", "Each step's share of the one before, over the selected days.",
      card({ title: "Growth funnel", wide: true, csv: () => [["step", "count"], ...steps.map((x) => [x.label, x.n ?? ""])],
        body: steps.some((x) => x.n) ? funnel(steps) : empty("No data yet", "The funnel fills as visitors, downloads and sharing installs arrive.") })),
    section("Installs", "Active, new and by version", null,
      lineCard("Daily active installs", dl, (d) => P[d]?.total ?? null, { hint: "Appears with the first anonymous count." }),
      lineCard("Weekly active (sharing)", dl, (d) => (D[d]?.wau || null), { hint: OPTIN }),
      card({ title: "New installs per day (sharing)", csv: () => [["day", "new"], ...dl.map((d) => [d, D[d]?.new ?? 0])],
        body: dl.some((d) => D[d]?.new) ? timeChart(dl, [{ key: "new", values: dl.map((d) => D[d]?.new ?? 0) }]) : empty("No data yet", OPTIN) }),
      card({ title: "Active installs by version", desc: "The anonymous count, stacked by version.", csv: () => [["day", ...vkeys], ...dl.map((d, i) => [d, ...vseries.map((x) => x.values[i])])],
        body: vkeys.length ? timeChart(dl, vseries) : empty("No data yet", "Appears with the first anonymous count.") }),
      card({ title: "Active installs by system", csv: () => [["day", ...okeys], ...dl.map((d, i) => [d, ...oseries.map((x) => x.values[i])])],
        body: okeys.length ? timeChart(dl, oseries) : empty("No data yet", "Appears with the first anonymous count.") }),
      card({ title: "Version adoption", desc: "Days from a version's first count until it runs on half the day's active installs.",
        csv: () => [["version", "first seen", "to half", "now", "peak"], ...adoption],
        body: adoption.length ? table(["Version", "First seen", ["To 50%", "r"], ["Now", "r"], ["Peak", "r"]], adoption) : empty("No data yet", "Appears with the first anonymous count.") })),
    section("Retention", "Do people come back?", "Opt-in installs only, by their random id: still sending on or after day 1, 7 and 30.",
      card({ title: "Rolling retention", csv: () => [["day", "eligible", "retained"], ...entries(R.rolling).map(([k, v]) => [k, v.eligible, v.retained])],
        body: Object.values(R.rolling).some((x) => x.eligible) ? bars(entries(R.rolling).map(([k, v]) => ({ label: `Day ${k.slice(1)}`, value: v.eligible ? v.retained / v.eligible : 0, valueText: v.eligible ? `${pct(v.retained / v.eligible, 0)} of ${num(v.eligible)}` : "not yet" })), { max: 1 }) : empty("No data yet", OPTIN) }),
      card({ title: "Weekly cohorts", wide: true, desc: "Share of each week's new sharing installs active in each week after their first.",
        csv: () => [["cohort", "size", ...Array.from({ length: width }, (_, i) => `week ${i}`)], ...cohortRows.map((r) => [r.label, r.size, ...r.cells.map((c) => (c === null || c === undefined ? "" : c.toFixed(3)))])],
        body: cohortRows.length ? heatmap(cohortRows, Array.from({ length: width }, (_, i) => `W${i}`)) : empty("No data yet", OPTIN) })),
  ];
}

// ---- Marketing ----
async function marketingPage(ctx) {
  const [m, st, now] = await Promise.all([ctx.marketing(), ctx.stats(), ctx.github()]);
  const mk = market(m);
  const dl = ctx.days();
  const gh = mk.latest("github");
  const NOGH = "Appears after the first daily collection (Marketing numbers workflow).";
  const NOSITE = "Appears when the collector can read Web Analytics (Account Analytics: Read on the Cloudflare token).";
  const NODC = "Appears after the first daily collection, with the Discord bot.";
  const rel = gh?.releases || [];
  const perVersion = Object.fromEntries(rel.map((r) => [r.tag, sum((r.assets || []).map((a) => a.downloads || 0))]));
  const perAsset = {}; for (const r of rel) for (const a of r.assets || []) perAsset[a.name] = (perAsset[a.name] ?? 0) + (a.downloads || 0);
  const perOs = {}; for (const [n, v] of entries(perAsset)) { const os = /mac|darwin/i.test(n) ? "macOS" : /win/i.test(n) ? "Windows" : /linux|appimage|\.deb|\.rpm/i.test(n) ? "Linux" : "other"; perOs[os] = (perOs[os] ?? 0) + v; }
  const listCard = (title, src, f, hint, label = (k) => k) => {
    const merged = mk.merged(src, f, dl);
    return card({ title, csv: csvMap(["name", "count"], merged), body: has(merged) ? bars(rowsOf(merged, 10, label)) : empty("No data yet", hint) });
  };
  const ghList = (title, f, keyOf) => {
    const list = gh?.[f] || [];
    return card({ title, meta: "last 14 days", csv: () => [["name", "count", "unique"], ...list.map((x) => [keyOf(x), x.count, x.uniques])],
      body: list.length ? bars(list.slice(0, 10).map((x) => ({ label: keyOf(x), value: x.count, sub: `${num(x.uniques)} unique` }))) : empty("No data yet", "Needs traffic access on the collector's token (FORM_OPS_TOKEN).") });
  };
  const heard = st.heard_from;
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Marketing" }), h("h1", { text: "Who finds Form Studio, and where" }),
      h("p", { text: "Public GitHub and Discord numbers, our own repository traffic, and the site's cookieless Web Analytics. Collected every hour; each run replaces the day's numbers. GitHub's repository traffic only updates about once a day on GitHub's side." })),
    section("GitHub", "Repository", null,
      githubNowCard(now, { wide: true }),
      card({ title: "Stars", csv: () => [["day", "stars"], ...dl.map((d) => [d, mk.stars(d) ?? ""])],
        body: mk.hasStars ? timeChart(dl, [{ key: "stars", values: dl.map((d) => mk.stars(d) ?? 0) }], { line: true }) : empty("No data yet", NOGH) }),
      card({ title: "Forks and watchers", csv: () => [["day", "forks", "watchers"], ...dl.map((d) => [d, mk.forks(d) ?? "", mk.watchers(d) ?? ""])],
        body: gh ? h("dl", { class: "kv" }, [["Forks", gh.forks], ["Watchers", gh.watchers], ["Open issues", gh.open_issues], ["Stars", gh.stars]].map(([k, v]) => h("div", {}, h("dt", { text: k }), h("dd", { class: "big", text: num(v) })))) : empty("No data yet", NOGH) }),
      card({ title: "Traffic", meta: "daily on GitHub", desc: "Views and unique visitors of the repository, per day. GitHub updates these about once a day; the hourly collection only re-reads them.", csv: () => [["day", "views", "unique", "clones"], ...dl.map((d) => [d, mk.views(d) ?? "", mk.viewers(d) ?? "", mk.clones(d) ?? ""])],
        body: dl.some((d) => mk.views(d) !== null) ? timeChart(dl, [{ key: "unique visitors", values: dl.map((d) => mk.viewers(d) ?? 0) }, { key: "repeat views", values: dl.map((d) => Math.max(0, (mk.views(d) ?? 0) - (mk.viewers(d) ?? 0))) }]) : empty("No data yet", "Needs traffic access on the collector's token (FORM_OPS_TOKEN).") }),
      lineCard("Clones", dl, mk.clones, { hint: "Needs traffic access on the collector's token (FORM_OPS_TOKEN)." }),
      ghList("Top referrers", "referrers", (x) => x.referrer),
      ghList("Top pages", "paths", (x) => x.path),
      card({ title: "Downloads by version", meta: "all time", csv: csvMap(["version", "downloads"], perVersion), body: has(perVersion) ? bars(rowsOf(perVersion, 10, (k) => k)) : empty("No data yet", NOGH) }),
      card({ title: "Downloads by system", meta: "all time", csv: csvMap(["system", "downloads"], perOs), body: has(perOs) ? bars(rowsOf(perOs, 5, (k) => k)) : empty("No data yet", NOGH) }),
      card({ title: "Downloads by asset", meta: "all time", csv: csvMap(["asset", "downloads"], perAsset), body: has(perAsset) ? bars(rowsOf(perAsset, 10, (k) => k)) : empty("No data yet", NOGH) })),
    section("Site", "kaizensx.github.io/form-studio", "Cloudflare Web Analytics: no cookies, no consent banner, aggregates only.",
      lineCard("Visitors", dl, mk.visits, { hint: NOSITE }),
      lineCard("Page views", dl, mk.pageviews, { hint: NOSITE }),
      listCard("Top pages", "site", "paths", NOSITE),
      listCard("Referrers", "site", "referrers", NOSITE),
      listCard("Countries", "site", "countries", NOSITE),
      listCard("Devices", "site", "devices", NOSITE, pretty)),
    section("Community", "Discord, sponsors and word of mouth", null,
      lineCard("Discord members", dl, mk.members, { hint: NODC }),
      card({ title: "Joins and leaves", csv: () => [["day", "joins", "leaves"], ...dl.map((d) => [d, mk.joins(d) ?? "", mk.leaves(d) ?? ""])],
        body: dl.some((d) => mk.joins(d) !== null) ? timeChart(dl, [{ key: "joins", values: dl.map((d) => mk.joins(d) ?? 0) }, { key: "leaves", values: dl.map((d) => mk.leaves(d) ?? 0) }]) : empty("No data yet", NODC) }),
      lineCard("Messages per day", dl, mk.messages, { hint: NODC }),
      lineCard("Sponsors", dl, mk.sponsors, { hint: "Needs the SPONSORS_TOKEN secret (owner step)." }),
      card({ title: "How did you hear about us", desc: "Answers to the optional question in the app.", csv: csvMap(["answer", "count"], heard),
        body: has(heard) ? bars(rowsOf(heard, 12, (k) => HEARD[k] || pretty(k))) : empty("No data yet", "Appears when the app's optional question is answered (opt-in).") }),
      npsCard(st.nps)),
  ];
}

// ---- Health ----
// ---- in-app updates (Health) ----
// a system whose updates succeed less often than this is marked
export const UPDATE_ALERT = 0.9;
export const UPDATE_OUTCOMES = ["ok", "failed", "restored", "restore_failed", "stale", "not_switched", "replaced"];
const OUTCOME_CLS = { ok: "s-pass", failed: "s-fail", restored: "s4", restore_failed: "s-fail", stale: "s-unproven", not_switched: "s3", replaced: "s2" };
const OUTCOME_LABEL = { ok: "OK", failed: "Failed", restored: "Restored", restore_failed: "Restore failed", stale: "Never finished",
  not_switched: "Not switched", replaced: "Replaced by hand" };
// Inno Setup's exit codes (form/appupdate.py INNO_CODES)
export const INNO = { 1: "could not start", 2: "cancelled", 3: "could not prepare", 4: "stopped part way", 5: "files still in use",
  6: "ended", 7: "files still in use", 8: "Windows must restart first" };
const rate = (x) => (x?.total ? (x.ok ?? 0) / x.total : null);
const rateCell = (x) => { const r = rate(x); const low = r !== null && r < UPDATE_ALERT;
  return h("span", {}, low ? h("span", { class: "pill bad", text: pct(r, 1) }) : pct(r, 1), meter(r ?? 0, low ? "fail" : "pass")); };
const notOk = (x) => UPDATE_OUTCOMES.filter((k) => k !== "ok" && x?.[k]).map((k) => `${OUTCOME_LABEL[k].toLowerCase()} ${num(x[k])}`).join(", ") || "—";
const pathLabel = (k) => k.replace("|", " → ");

/** The Updates section: success per system and per from→to path, the installer's exit codes, and the funnel. */
export function updatesSection(st, dl) {
  const u = st.updates || {};
  const plats = entries(u.by_platform).sort((a, b) => (b[1].total ?? 0) - (a[1].total ?? 0));
  const low = plats.filter(([, x]) => rate(x) !== null && rate(x) < UPDATE_ALERT).map(([p]) => p);
  const paths = entries(u.by_path).sort((a, b) => vcmp(a[0].split("|")[1], b[0].split("|")[1]) || (b[1].total ?? 0) - (a[1].total ?? 0));
  const codes = []; for (const [p, m] of entries(u.codes)) for (const [c, n] of entries(m)) codes.push([p, c, n]);
  codes.sort((a, b) => b[2] - a[2]);
  const fun = entries(u.funnel).sort((a, b) => vcmp(a[0], b[0]));
  const days = dl.filter((d) => u.by_day?.[d]);
  const dayPlats = [...new Set(days.flatMap((d) => Object.keys(u.by_day[d])))];
  const HINT = "Appears when installs that share statistics start after an in-app update.";
  return section("Updates", "Do in-app updates land?",
    `Counted by the first start after an update, per system. A system under ${pct(UPDATE_ALERT)} success is marked.`,
    card({ title: "Update success by system", meta: low.length ? `below ${pct(UPDATE_ALERT)}: ${low.join(", ")}` : null,
      desc: "OK: the new version runs. Anything else, by how it ended.",
      csv: () => [["system", "updates", ...UPDATE_OUTCOMES], ...plats.map(([p, x]) => [p, x.total, ...UPDATE_OUTCOMES.map((k) => x[k] ?? 0)])],
      body: plats.length ? table(["System", ["Updates", "r"], ["Success", "r"], "Not OK"], plats.map(([p, x]) => [
        rate(x) !== null && rate(x) < UPDATE_ALERT ? h("b", { text: p }) : p, num(x.total), rateCell(x), notOk(x)])) : empty("No data yet", HINT) }),
    card({ title: "Update success by version", desc: "From the version that was running to the one it went to, per system.",
      csv: () => [["from", "to", "updates", ...UPDATE_OUTCOMES, "installer", "swap"], ...paths.map(([k, x]) => [...k.split("|"), x.total, ...UPDATE_OUTCOMES.map((o) => x[o] ?? 0), x.modes?.installer ?? 0, x.modes?.swap ?? 0])],
      body: paths.length ? table(["From → to", ["Updates", "r"], ["Success", "r"], "Per system"], paths.slice(0, 12).map(([k, x]) => [
        pathLabel(k), num(x.total), rateCell(x),
        entries(x.platforms).map(([p, y]) => `${p} ${pct(rate(y))}`).join(" · ") || "—"])) : empty("No data yet", HINT) }),
    card({ title: "Installer exit codes", desc: "Codes of the updates that did not end OK, per system (Inno Setup's meaning where it has one).",
      csv: () => [["system", "code", "count"], ...codes],
      body: codes.length ? bars(codes.slice(0, 12).map(([p, c, n]) => ({ label: `${p} · code ${c}`, value: n, sub: INNO[c] ?? null, cls: "s-fail" }))) : empty("No data yet", "Appears when an installer update ends with an exit code other than 0.") }),
    card({ title: "Update funnel", desc: "Per version offered: downloaded, started, and how many ended OK at the next start.",
      csv: () => [["version", "offered", "downloaded", "started", "ok", "not ok"], ...fun.map(([v, f]) => [v, f.offered, f.downloaded, f.started, f.ok, f.not_ok])],
      body: fun.length ? h("div", {}, fun.slice(0, 3).map(([v, f]) => h("div", {}, h("span", { class: "pair-k", text: v }),
        funnel([{ label: "Offered", n: f.offered }, { label: "Downloaded", n: f.downloaded }, { label: "Started", n: f.started },
          { label: "Ended OK", n: f.ok, note: f.not_ok ? `${num(f.not_ok)} not OK` : "" }])))) : empty("No data yet", HINT) }),
    card({ title: "Updates that did not end OK, per day", wide: true,
      csv: () => [["day", "system", "ok", "updates"], ...days.flatMap((d) => entries(u.by_day[d]).map(([p, x]) => [d, p, x.ok, x.total]))],
      body: days.length ? timeChart(dl, dayPlats.map((p) => ({ key: p, values: dl.map((d) => { const x = u.by_day?.[d]?.[p]; return x ? x.total - x.ok : 0; }) })), { keyLabel: (k) => k }) : empty("No data yet", HINT) }),
    card({ title: "Tool servers ended for an update", desc: "Agents' tool servers that held the app folder and were closed so the update could go in.",
      csv: csvMap(["tool servers", "updates"], u.tool_servers),
      body: has(u.tool_servers) ? hist(u.tool_servers, ["0", "1", "2-3", "4+"]) : empty("No data yet", HINT) }),
    ...(u.rollbacks?.total ? [card({ title: "Rollbacks", desc: "Going back to the version kept before an update, by how it ended.",
      csv: () => [["outcome", "count"], ...UPDATE_OUTCOMES.map((k) => [k, u.rollbacks[k] ?? 0])],
      body: bars(UPDATE_OUTCOMES.filter((k) => u.rollbacks[k]).map((k) => ({ label: OUTCOME_LABEL[k], value: u.rollbacks[k], cls: OUTCOME_CLS[k] }))) })] : []));
}

async function healthPage(ctx) {
  const [g, st] = await Promise.all([ctx.growth(), ctx.stats()]);
  const dl = ctx.days();
  const P = g.ping.days;
  const starts = entries(g.ping.versions).sort((a, b) => (a[1].first < b[1].first ? 1 : -1));
  const sessions = entries(st.sessions);
  const crashes = entries(st.crashes).sort((a, b) => (b[1].n ?? 0) - (a[1].n ?? 0)).slice(0, 15);
  const tools = entries(st.tools).sort((a, b) => b[1].p90 - a[1].p90).slice(0, 12);
  const errs = {}; for (const m of Object.values(st.errors_by_version || {})) for (const [e, n] of entries(m)) errs[e] = (errs[e] ?? 0) + n;
  const errVers = Object.keys(st.errors_by_version || {}).sort(vcmp).slice(0, 4);
  const errRows = sorted(errs).slice(0, 15);
  const hw = (field, order) => {
    const m = st.usage?.[field];
    if (!has(m)) return empty("No data yet", E12);
    const keys = ordered(Object.assign({}, ...Object.values(m)), order);
    const cls = (i) => (order === L.frame ? FRAME_CLS[order.indexOf(keys[i])] : seriesClass(i, keys[i]));
    // the ten busiest hardware classes, each split by its buckets in order (slow frames and big memory in warm colours)
    return stackBars(sorted(m).slice(0, 10).map(([c, by]) => ({ label: c.split("|").map(pretty).join(" · "), parts: keys.map((b, i) => ({ key: b, v: by[b] ?? 0, cls: cls(i) })) })), { keys, keyLabel: (k) => k, keyClass: cls });
  };
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Health" }), h("h1", { text: "Does it start, and does it stay up?" }),
      h("p", { text: "Starts from the anonymous count; sessions, crashes and timings from installs that share statistics." })),
    section("Stability", "Starts, sessions and crashes", null,
      card({ title: "Crash-free starts by version", csv: () => [["version", "starts", "failed", "crash-free"], ...starts.map(([v, x]) => [v, x.total, x.failed, x.total ? (1 - x.failed / x.total).toFixed(4) : ""])],
        body: starts.length ? table(["Version", ["Starts", "r"], ["Failed", "r"], ["Crash-free", "r"]], starts.map(([v, x]) => [v, num(x.total), num(x.failed), h("span", {}, pct(x.total ? 1 - x.failed / x.total : null, 1), meter(x.total ? 1 - x.failed / x.total : 0, "pass"))])) : empty("No data yet", "Appears with the first anonymous count.") }),
      card({ title: "Crash-free sessions by version", csv: () => [["version", "sessions", "crashed"], ...sessions.map(([v, x]) => [v, x.n, x.crashed])],
        body: sessions.length ? table(["Version", ["Sessions", "r"], ["Crashed", "r"], ["Crash-free", "r"]], sessions.map(([v, x]) => [v, num(x.n), num(x.crashed), h("span", {}, pct(x.n ? 1 - x.crashed / x.n : null, 1), meter(x.n ? 1 - x.crashed / x.n : 0, "pass"))])) : empty("No data yet", "Appears when the app sends crash reports (plan row E11).") }),
      card({ title: "Failed starts per day", csv: () => [["day", "failed", "starts"], ...dl.map((d) => [d, P[d]?.failed ?? "", P[d]?.total ?? ""])],
        body: dl.some((d) => P[d]) ? timeChart(dl, [{ key: "failed", values: dl.map((d) => P[d]?.failed ?? 0) }]) : empty("No data yet", "Appears with the first anonymous count.") }),
      card({ title: "Top problems", wide: true, meta: crashes.length ? `${num(crashes.length)} signatures` : null,
        desc: "Grouped by signature. Open one for Form Studio's own frames (module:function:line); everything else is scrubbed in the app.",
        csv: () => [["signature", "kind", "where", "error", "count", "installs", "first version", "last version", "first day", "last day", "frames"],
          ...crashes.map(([sig, c]) => [sig, c.kind ?? "", c.where ?? "", c.error ?? "", c.n ?? 0, c.installs ?? "", c.first_version ?? "", c.last_version ?? "", c.first_day ?? "", c.last_day ?? "", (c.frames || []).join(" < ")])],
        body: crashes.length ? table(["Problem", "Kind", ["Count", "r"], ["Installs", "r"], "Versions", "Trend"], crashes.map(([sig, c]) => [
          problem(sig, c), h("span", { class: `pill ${KIND_CLS[c.kind] || ""}`, text: pretty(c.kind ?? "—") }), num(c.n), num(c.installs), `${c.first_version ?? "?"} → ${c.last_version ?? "?"}`,
          dl.some((d) => c.days?.[d]) ? h("span", { class: "spark-cell", title: `${sum(dl.map((d) => c.days?.[d] ?? 0))} in the last ${dl.length} days` }, sparkSvg(dl.map((d) => c.days?.[d] ?? 0))) : "—"]))
          : empty("No data yet", "Appears when the app sends problem reports (opt-in, plan row E11).") })),
    updatesSection(st, dl),
    section("Speed", "Where time goes", null,
      card({ title: "Slowest tools", meta: "p90", desc: "Failed: an unexpected error. Refused: the input was refused with what to change (counted apart after 1.1.0; up to 1.1.0, failed counted both).",
        csv: () => [["tool", "calls", "failed", "refused", "p50 ms", "p90 ms"], ...tools.map(([k, t]) => [k, t.n, t.fail, t.refused ?? 0, t.p50, t.p90])],
        body: tools.length ? bars(tools.map(([k, t]) => ({ label: k, value: t.p90, valueText: ms(t.p90), sub: `p50 ${ms(t.p50)} · ${num(t.n)} calls · ${num(t.fail)} failed` + (t.refused ? ` · ${num(t.refused)} refused` : "") }))) : empty("No data yet", OPTIN) }),
      card({ title: "Error classes", csv: csvMap(["error", "count"], errs), body: has(errs) ? bars(rowsOf(errs, 12, (k) => k)) : empty("No data yet", OPTIN) }),
      card({ title: "Error classes by version", desc: "The newest versions side by side: a class that grows or first shows on a release is where to look.",
        csv: () => [["error", ...errVers], ...errRows.map(([e]) => [e, ...errVers.map((v) => st.errors_by_version[v]?.[e] ?? 0)])],
        body: errRows.length ? table(["Error", ...errVers.map((v) => [v, "r"])], errRows.map(([e]) => [e, ...errVers.map((v) => num(st.errors_by_version[v]?.[e] ?? 0))])) : empty("No data yet", OPTIN) }),
      card({ title: "Frame time by hardware class", csv: csvBuckets(st.usage?.frame_ms), body: hw("frame_ms", L.frame), meta: "p95, top 10" }),
      card({ title: "Memory by hardware class", csv: csvBuckets(st.usage?.memory_mb), body: hw("memory_mb", L.memory), meta: "top 10" })),
  ];
}
const KIND_CLS = { native: "bad", qt_fatal: "bad", kernel_crash: "bad", exception: "warn", kernel_timeout: "warn", hang: "warn", qt_critical: "warn" };
const HEARD = { ai_assistant: "An AI assistant", x: "X", github: "GitHub", youtube: "YouTube", reddit: "Reddit", discord: "Discord", search: "Search", friend: "A friend", blog: "A blog", other: "Other" };
/** A problem's cell: its error and where, and on click its frames, innermost first. */
function problem(sig, c) {
  const frames = c.frames || [];
  return h("details", { class: "problem" },
    h("summary", {}, h("b", { text: c.error || pretty(c.kind || "problem") }), h("span", { class: "quiet", text: ` in ${c.where || "?"}` }), h("code", { class: "sig", text: sig })),
    h("div", { class: "frames" },
      frames.length ? h("ol", {}, frames.map((f) => h("li", {}, h("code", { text: f })))) : h("p", { class: "quiet", text: "No frames: this kind has none, or no sample has arrived yet." }),
      c.dropped ? h("p", { class: "quiet", text: `${num(c.dropped)} other frames dropped (not Form Studio's code).` }) : null,
      h("p", { class: "quiet", text: [c.first_day && `first ${c.first_day}`, c.last_day && `last ${c.last_day}`, entries(c.by_os).map(([o, n]) => `${o} ${num(n)}`).join(", ")].filter(Boolean).join(" · ") })));
}

const FRAME_CLS = ["s-pass", "s1", "s4", "s3", "s2", "s-fail"];
const modeOf = (m, order) => { let best = null; for (const k of order) if ((m?.[k] ?? 0) > (m?.[best] ?? 0)) best = k; return best; };

function sparkSvg(vals) {
  const W = 90, H = 20, max = Math.max(1, ...vals);
  const d = vals.map((v, i) => `${i ? "L" : "M"}${((i / Math.max(1, vals.length - 1)) * W).toFixed(1)} ${(H - 2 - (v / max) * (H - 4)).toFixed(1)}`).join("");
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "spark mini");
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  p.setAttribute("d", d); p.setAttribute("fill", "none"); p.setAttribute("stroke", "var(--signal)"); p.setAttribute("stroke-width", "1.4");
  svg.append(p);
  return svg;
}

// test and development copies the service left out when reading (stats.excluded: installs that named a test's own agent)
const excludedNote = (st) => (st.excluded?.installs ? ` Left out: ${st.excluded.installs} test or development ${st.excluded.installs === 1 ? "install" : "installs"} (${st.excluded.rows} install-days), kept stored but not counted.` : "");

// ---- Usage ----
async function usagePage(ctx) {
  const st = await ctx.stats();
  const sig = st.signal || {};
  const u = st.usage || {};
  const au = st.app_use || {};
  const simple = (title, m, hint, label = pretty, desc) => card({ title, desc, csv: csvMap(["name", "count"], m), body: has(m) ? bars(rowsOf(m, 12, label)) : empty("No data yet", hint) });
  const routes = entries(sig.part_routes).sort((a, b) => (b[1].n ?? 0) - (a[1].n ?? 0));
  const models = {};
  for (const [k, v] of entries(sig.agents)) {
    const [, agent, model, effort] = k.split("|");
    const e = (models[`${model} · ${effort}`] ??= { agent: new Set(), runs: 0, passed: 0, accepted: 0 });
    e.agent.add(agent); e.runs += v.runs ?? 0; e.passed += v.passed ?? 0; e.accepted += v.accepted ?? 0;
  }
  const mrows = entries(models).sort((a, b) => b[1].runs - a[1].runs);
  const screenTime = u.screen_time;
  const stKeys = has(screenTime) ? ordered(Object.assign({}, ...Object.values(screenTime)), L.visit) : [];
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Usage" }), h("h1", { text: "What people do with it" }),
      h("p", { text: "From installs that share statistics: fixed lists and buckets, never content." + excludedNote(st) })),
    section("The app", "Screens, features and settings", null,
      simple("Screens and panels", u.screens, E12),
      card({ title: "Time per screen", csv: csvBuckets(screenTime), body: stKeys.length ? stackBars(entries(screenTime).map(([k, by]) => ({ label: pretty(k), parts: stKeys.map((b, i) => ({ key: b, v: by[b] ?? 0, cls: seriesClass(i, b) })) })), { keys: stKeys, keyLabel: (k) => k }) : empty("No data yet", E12) }),
      card({ title: "Session length", csv: csvMap(["bucket", "count"], u.session_length), body: has(u.session_length) ? hist(u.session_length, L.session) : empty("No data yet", E12) }),
      simple("Feature discovery", settingsMerged(u.discovery), E12, panelLabel, "Features used for the first time. Settings pages by their 1.1 names; older page ids are counted with the page that holds them now."),
      simple("Settings changed", u.settings, E12, (k) => k, "Keys only, never values."),
      simple("Features used", st.features, OPTIN)),
    section("Inside the app", "Panels, modules, speed and machines", null,
      simple("Panels opened", settingsMerged(au.panels), E12, panelLabel, "Settings pages by their 1.1 names; older page ids are counted with the page that holds them now."),
      card({ title: "Module installs", desc: "Installs and updates of modules, by result.",
        csv: () => [["module", ...L.results], ...entries(au.modules).map(([k, r]) => [k, ...L.results.map((x) => r[x] ?? 0)])],
        body: has(au.modules) ? stackBars(sorted(au.modules).slice(0, 14).map(([k, r]) => ({ label: k, parts: L.results.map((x) => ({ key: x, v: r[x] ?? 0, cls: RESULT_CLS[x] })), sub: r.failed ? `${pct(r.failed / total(r))} failed` : null })),
          { keys: L.results, keyLabel: (k) => k, keyClass: (_, k) => RESULT_CLS[k] }) : empty("No data yet", E12) }),
      card({ title: "Start and first frame", desc: "From launch to a working app, and to its first drawn frame.",
        csv: () => [["measure", "bucket", "count"], ...["start", "first_frame"].flatMap((k) => entries(au.start?.[k]).map(([b, n]) => [k, b, n]))],
        body: has(au.start) ? h("div", { class: "pair" }, ["start", "first_frame"].map((k) => h("div", {}, h("span", { class: "pair-k", text: k === "start" ? "Start" : "First frame" }), hist(au.start?.[k] || {}, L.start)))) : empty("No data yet", E12) }),
      card({ title: "Frame times per screen", meta: "p95", desc: "How long the slow frames take on each screen: 16 ms and under is smooth.",
        csv: () => [["screen", "percentile", "bucket", "count"], ...entries(au.frames).flatMap(([s, p]) => entries(p).flatMap(([q, by]) => entries(by).map(([b, n]) => [s, q, b, n])))],
        body: has(au.frames) ? stackBars(entries(au.frames).map(([s, p]) => ({ label: pretty(s), parts: L.frame.map((b, i) => ({ key: b, v: p.p95?.[b] ?? 0, cls: FRAME_CLS[i] })), sub: modeOf(p.p50, L.frame) ? `p50 mostly ${modeOf(p.p50, L.frame)}` : null })),
          { keys: L.frame, keyLabel: (k) => k, keyClass: (i) => FRAME_CLS[i] }) : empty("No data yet", E12) }),
      card({ title: "Sessions per day", csv: csvMap(["sessions", "install-days"], au.sessions), body: has(au.sessions) ? hist(au.sessions, L.per_day) : empty("No data yet", E12) }),
      card({ title: "Hardware mix", desc: "Install-days by cores, memory and graphics.",
        csv: () => [["dimension", "value", "install-days"], ...["cores", "ram", "gpu"].flatMap((k) => entries(st.hardware?.[k]).map(([v, n]) => [k, v, n]))],
        body: has(st.hardware?.gpu) ? h("div", { class: "hw" }, [["cores", "Cores"], ["ram", "Memory"], ["gpu", "Graphics"]].map(([k, t]) => h("div", {}, h("span", { class: "pair-k", text: t }),
          bars(ordered(st.hardware[k], L[k]).map((v) => ({ label: k === "gpu" ? pretty(v) : v, value: st.hardware[k][v] })))))) : empty("No data yet", E12) }),
      card({ title: "First run, step by step", desc: "Installs that reached each step, in order.",
        csv: csvMap(["step", "installs"], u.first_run),
        body: has(u.first_run) ? bars(ordered(u.first_run, L.funnel).map((k) => ({ label: pretty(k), value: u.first_run[k] }))) : empty("No data yet", E12) }),
      simple("Languages", u.languages, E12, (k) => k.toUpperCase())),
    section("Designs", "What people make", null,
      simple("Kinds of part", sig.parts, OPTIN),
      card({ title: "Routes and their success", csv: () => [["kind · route", "builds", "clean"], ...routes.map(([k, v]) => [k, v.n ?? 0, v.ok ?? 0])],
        body: routes.length ? table(["Kind · route", ["Builds", "r"], ["Clean", "r"]], routes.slice(0, 14).map(([k, v]) => [pretty(k), num(v.n ?? 0), h("span", {}, pct(v.n ? (v.ok ?? 0) / v.n : null), meter(v.n ? (v.ok ?? 0) / v.n : 0, "pass"))])) : empty("No data yet", OPTIN) }),
      simple("Export formats", sig.exports, OPTIN, (k) => k.toUpperCase()),
      simple("Concept picks", sig.picks, OPTIN, (k) => (k === "switch" ? "Switched concept" : k.replace(/concept_(\d)_of_(\d)/, "Concept $1 of $2")))),
    section("Tools around it", "Slicers, printers and agents", null,
      simple("Slicers", u.slicers, E12, (k) => k),
      simple("Printers", u.printers, E12, (k) => k),
      simple("MCP clients", u.mcp_clients, E12, (k) => k),
      card({ title: "Models and effort", wide: true, desc: "Runs, and the share that passed the checks and was accepted.",
        csv: () => [["model · effort", "agents", "runs", "passed", "accepted"], ...mrows.map(([k, v]) => [k, [...v.agent].join(" "), v.runs, v.passed, v.accepted])],
        body: mrows.length ? table(["Model · effort", "Agents", ["Runs", "r"], ["Passed", "r"], ["Accepted", "r"]], mrows.map(([k, v]) => [k, [...v.agent].join(", "), num(v.runs),
          h("span", {}, pct(v.runs ? v.passed / v.runs : null), meter(v.runs ? v.passed / v.runs : 0, "pass")), h("span", {}, pct(v.runs ? v.accepted / v.runs : null), meter(v.runs ? v.accepted / v.runs : 0))])) : empty("No data yet", OPTIN) }),
      card({ title: "Cost per design", csv: csvBuckets(sig.cost), body: has(sig.cost) ? hist(flatBuckets(sig.cost), B.cents, (b) => CENTS_LABEL[b]) : empty("No data yet", OPTIN) }),
      card({ title: "Tokens per design", csv: csvBuckets(sig.tokens), body: has(sig.tokens) ? hist(flatBuckets(sig.tokens), B.tokens) : empty("No data yet", OPTIN) })),
  ];
}

// ---- Quality ----
const firstTry = (tries) => (total(tries) ? (tries["1"] ?? 0) / total(tries) : null);
const within15 = (acc) => (total(acc) ? ((acc["0-1m"] ?? 0) + (acc["1-5m"] ?? 0) + (acc["5-15m"] ?? 0)) / total(acc) : null);
const vcmp = (a, b) => b.localeCompare(a, undefined, { numeric: true });

async function qualityPage(ctx) {
  const [st, g] = await Promise.all([ctx.stats(), ctx.growth()]);
  const sig = st.signal || {};
  const proofKeys = ["PASS", "FAIL", "UNPROVEN"];
  const pcls = { PASS: "s-pass", FAIL: "s-fail", UNPROVEN: "s-unproven" };
  const proof = entries(sig.proof).sort((a, b) => total(b[1]) - total(a[1]));
  const ff = sig.feature_fail || {};
  const clsTot = {}; for (const m of Object.values(ff)) for (const [c, n] of entries(m)) clsTot[c] = (clsTot[c] ?? 0) + n;
  const ckeys = topKeys(clsTot, 5);
  const ffRows = sorted(ff).slice(0, 12).map(([feat, m]) => ({ label: pretty(feat), parts: ckeys.map((c, i) => ({ key: c, v: c === "other" ? total(Object.fromEntries(entries(m).filter(([k]) => !ckeys.includes(k)))) : m[c] ?? 0, cls: seriesClass(i, c) })) }));
  const ea = sig.edits_after || {};
  const ver = entries(g.quality_by_version).sort((a, b) => vcmp(a[0], b[0]));
  const pr = (p) => (p.PASS + p.FAIL ? p.PASS / (p.PASS + p.FAIL) : null);
  return [
    h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Quality" }), h("h1", { text: "Do designs come out right?" }),
      h("p", { text: "Design outcomes from installs that share statistics, over the selected days, and release by release." })),
    section("Outcomes", "From the request to an accepted design", null,
      card({ title: "Tries until a design passes", meta: total(sig.tries_to_pass) ? `first try ${pct(firstTry(flatBuckets(sig.tries_to_pass)))}` : null, csv: csvBuckets(sig.tries_to_pass),
        body: has(sig.tries_to_pass) ? hist(flatBuckets(sig.tries_to_pass), B.tries) : empty("No data yet", OPTIN) }),
      card({ title: "Edits after the agent", desc: "Edits made after a design passed, by who made them.", csv: csvBuckets(ea),
        body: has(ea) ? stackBars(entries(ea).map(([who, by]) => ({ label: who === "person" ? "By the person" : "By the agent", parts: B.edits.map((b, i) => ({ key: b, v: by[b] ?? 0, cls: seriesClass(i, b) })) })), { keys: B.edits, keyLabel: (k) => `${k} edits` }) : empty("No data yet", OPTIN) }),
      card({ title: "Time to an accepted design", meta: total(sig.time_to_accept) ? `within 15 min ${pct(within15(flatBuckets(sig.time_to_accept)))}` : null, csv: csvBuckets(sig.time_to_accept),
        body: has(sig.time_to_accept) ? hist(flatBuckets(sig.time_to_accept), B.minutes) : empty("No data yet", OPTIN) }),
      card({ title: "Proof sheet by requirement", csv: () => [["requirement", ...proofKeys], ...proof.map(([k, v]) => [k, ...proofKeys.map((p) => v[p] ?? 0)])],
        body: proof.length ? stackBars(proof.map(([k, v]) => ({ label: pretty(k), parts: proofKeys.map((p) => ({ key: p, v: v[p] ?? 0, cls: pcls[p] })) })), { keys: proofKeys, keyLabel: (k) => k, keyClass: (_, k) => pcls[k], valueText: (r) => `${pct(r.parts[0].v / (sum(r.parts.map((p) => p.v)) || 1))} pass` }) : empty("No data yet", OPTIN) }),
      card({ title: "Feature failures by error class", wide: true, csv: () => { const out = [["feature", "error class", "count"]]; for (const [f, m] of entries(ff)) for (const [c, n] of entries(m)) out.push([f, c, n]); return out; },
        body: ffRows.length ? stackBars(ffRows, { keys: ckeys, keyLabel: (k) => k }) : empty("No data yet", OPTIN) }),
      card({ title: "Retries per feature", csv: csvBuckets(sig.feature_retries), body: has(sig.feature_retries) ? hist(flatBuckets(sig.feature_retries), B.retries) : empty("No data yet", OPTIN) })),
    section("Per release", "Quality, version by version", "Read a change of numbers together with its sample: small versions move a lot.",
      card({ title: "Outcomes by version", wide: true,
        csv: () => [["version", "designs", "first-try pass", "proof pass", "accepted within 15 min", "feature failures"], ...ver.map(([v, q]) => [v, q.designs, firstTry(q.tries)?.toFixed(3) ?? "", pr(q.proof)?.toFixed(3) ?? "", within15(q.accept)?.toFixed(3) ?? "", q.feature_fail])],
        body: ver.length ? table(["Version", ["Designs", "r"], ["First-try pass", "r"], ["Proof pass", "r"], ["Accepted ≤ 15 min", "r"], ["Feature failures", "r"]],
          ver.map(([v, q]) => [v, num(q.designs), pct(firstTry(q.tries)), pct(pr(q.proof)), pct(within15(q.accept)), num(q.feature_fail)])) : empty("No data yet", OPTIN) })),
  ];
}

export const PAGES = {
  overview: { title: "Overview", render: overview },
  growth: { title: "Growth", render: growthPage },
  marketing: { title: "Marketing", render: marketingPage },
  health: { title: "Health", render: healthPage },
  usage: { title: "Usage", render: usagePage },
  quality: { title: "Quality", render: qualityPage },
};
export { firstTry, within15 };
