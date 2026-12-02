// The weekly report: the last 7 finished days against the 7 before, on one page that prints well (File › Print, or
// the print button, then "Save as PDF"). For marketing and investors: aggregates only, and every gap says so.
import { addDays, api, dayList, empty, entries, h, num, pct, sorted, sum, total, trend } from "./common.js";
import { firstTry, market, npsOf } from "./pages.js";

export async function reportPage(ctx) {
  const [g, m, st, st14] = await Promise.all([ctx.growth(), ctx.marketing(), api("/v1/stats?days=7"), api("/v1/stats?days=14")]);
  // NPS answers are counts, so the week before is the 14 days less the last 7
  const npsNow = npsOf(st.nps);
  const npsPrev = npsOf(Object.fromEntries(["0-6", "7-8", "9-10"].map((k) => [k, (st14.nps?.[k] ?? 0) - (st.nps?.[k] ?? 0)])));
  const mk = market(m);
  const P = g.ping.days, D = g.daily;
  const end = addDays(ctx.today, -1);
  const week = dayList(addDays(end, -6), end);
  const row = (label, f, kind, fmt = num) => {
    const t = trend(f, 7, kind);
    const d = t.delta === null ? "—" : kind === "rate" ? `${t.delta >= 0 ? "+" : ""}${(t.delta * 100).toFixed(1)} pt` : `${t.delta >= 0 ? "+" : ""}${(t.delta * 100).toFixed(0)}%`;
    return { label, now: t.now === null ? "No data yet" : fmt(t.now), prev: t.prev === null ? "—" : fmt(t.prev), d, up: t.delta === null ? "" : t.delta > 0 ? "up" : t.delta < 0 ? "down" : "" };
  };
  const rows = [
    row("Daily active installs (average)", (d) => P[d]?.total ?? null, "level", (v) => num(Math.round(v))),
    row("Crash-free starts", (d) => (P[d] ? [P[d].total - P[d].failed, P[d].total] : null), "rate", (v) => pct(v, 1)),
    row("New installs that share", (d) => D[d]?.new ?? null, "flow"),
    row("Designs accepted", (d) => (D[d] ? D[d].accepted : null), "flow"),
    row("Release downloads", mk.downloads, "flow"),
    row("Site visitors", mk.visits, "flow"),
    row("GitHub stars (average)", mk.stars, "level", (v) => num(Math.round(v))),
    row("Discord members (average)", mk.members, "level", (v) => num(Math.round(v))),
    row("Discord messages", mk.messages, "flow"),
    (() => {
      const f = (x) => (x.score === null ? null : `${x.score > 0 ? "+" : ""}${x.score} (${num(x.answered)})`);
      const d = npsNow.score === null || npsPrev.score === null ? null : npsNow.score - npsPrev.score;
      return { label: "NPS (answers)", now: f(npsNow) ?? "No data yet", prev: f(npsPrev) ?? "—", d: d === null ? "—" : `${d >= 0 ? "+" : ""}${d}`, up: d === null ? "" : d > 0 ? "up" : d < 0 ? "down" : "" };
    })(),
  ];
  const sig = st.signal || {};
  const tries = {}; for (const by of Object.values(sig.tries_to_pass || {})) for (const [b, n] of entries(by)) tries[b] = (tries[b] ?? 0) + n;
  const top = (mp, n = 5) => sorted(mp).slice(0, n).map(([k, v]) => `${String(k).replaceAll("_", " ")} (${num(total(v))})`).join(", ");
  const refs = mk.latest("github")?.referrers || [];
  const highlights = [
    ["Kinds of part made", top(sig.parts)],
    ["Export formats", top(sig.exports)],
    ["First-try pass", total(tries) ? pct(firstTry(tries)) : ""],
    ["Repository referrers", refs.slice(0, 5).map((r) => `${r.referrer} (${num(r.count)})`).join(", ")],
    ["Site referrers", top(mk.merged("site", "referrers", week))],
  ];
  return [
    h("div", { class: "head report-head" }, h("div", { class: "eyebrow", text: "Weekly report" }),
      h("h1", { text: `Form Studio, ${week[0]} to ${week[6]}` }),
      h("p", { text: "The last 7 finished days against the 7 before. Aggregates only; a dash means there is no data for that period yet." })),
    h("section", { class: "sec" }, h("div", { class: "card wide report" },
      h("table", { class: "tbl" },
        h("thead", {}, h("tr", {}, h("th", { text: "Measure" }), h("th", { class: "r", text: "This week" }), h("th", { class: "r", text: "Week before" }), h("th", { class: "r", text: "Change" }))),
        h("tbody", {}, rows.map((r) => h("tr", {}, h("td", { text: r.label }), h("td", { class: "r", text: r.now }), h("td", { class: "r", text: r.prev }), h("td", { class: `r delta ${r.up}`, text: r.d }))))))),
    h("section", { class: "sec" }, h("header", {}, h("div", {}, h("div", { class: "eyebrow", text: "Highlights" }), h("h2", { text: "What happened" }))),
      h("div", { class: "card wide" }, highlights.some(([, v]) => v)
        ? h("dl", { class: "kv" }, highlights.map(([k, v]) => h("div", {}, h("dt", { text: k }), h("dd", { text: v || "No data yet" }))))
        : empty("No data yet", "The report fills as the statistics and the daily collection arrive."))),
    h("p", { class: "quiet print-note", text: `Made ${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC from the Form Studio statistics service. Opt-in numbers cover installs that share statistics; the daily count is anonymous.` }),
  ];
}
