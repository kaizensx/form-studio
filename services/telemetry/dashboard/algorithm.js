// The Algorithm page: what the community tuning pack has learned, pack by pack (GET /v1/stats/algorithm).
// Before and after numbers are correlations over the days around a pack, and the page says so.
import { addDays, card, dayList, empty, entries, h, meter, num, pct, pretty, section, sum, table, total } from "./common.js";

const NOPACK = "No pack yet; it builds once enough people share.";
const GROUPS = {
  deadlines: "Deadline coefficient", routes: "Route per brief", refine_off: "Refine rule turned off", hints: "Error hint",
  topic_order: "Guide topic order", feature_hints: "Preflight hint", part_routes: "Route per kind of part", model_hint: "Suggested model",
};
const show = (v) => (typeof v === "number" ? v.toFixed(2) : String(v ?? "—"));

function outcomes(impact, from, to) {
  const o = { designs: 0, pass: 0, fail: 0, tries: {}, accept: {} };
  for (const d of dayList(from, to)) {
    const x = impact[d];
    if (!x) continue;
    o.designs += x.designs; o.pass += x.pass; o.fail += x.fail;
    for (const [k, n] of entries(x.tries)) o.tries[k] = (o.tries[k] ?? 0) + n;
    for (const [k, n] of entries(x.accept)) o.accept[k] = (o.accept[k] ?? 0) + n;
  }
  return {
    n: o.designs,
    pass: o.pass + o.fail ? o.pass / (o.pass + o.fail) : null,
    first: total(o.tries) ? (o.tries["1"] ?? 0) / total(o.tries) : null,
    quick: total(o.accept) ? ((o.accept["0-1m"] ?? 0) + (o.accept["1-5m"] ?? 0) + (o.accept["5-15m"] ?? 0)) / total(o.accept) : null,
  };
}
const move = (a, b) => {
  if (a === null || b === null) return h("span", { class: "quiet", text: "not enough data" });
  const d = b - a;
  return h("span", {}, `${pct(a)} → ${pct(b)} `, h("span", { class: `delta ${d > 0 ? "up" : d < 0 ? "down" : ""}`, text: `${d >= 0 ? "+" : ""}${(d * 100).toFixed(1)} pt` }));
};

export async function algorithmPage(ctx) {
  const a = await ctx.algorithm();
  const packs = a.packs || [];
  const head = h("div", { class: "head" }, h("div", { class: "eyebrow", text: "Algorithm" }), h("h1", { text: "What the community taught it" }),
    h("p", { text: `Every value ships only with ${a.min_samples} samples from ${a.min_installs} installs over ${a.min_days ?? 3} days behind it, no install counting for more than ${Math.round((a.max_share ?? 0.1) * 100)}% of them. The app checks the signature and lets its own local learning win.` }));
  if (!packs.length) return [head, h("div", { class: "hero" }, empty("No pack yet", NOPACK.replace("No pack yet; i", "I")))];
  const cur = packs[packs.length - 1];
  const p = cur.pack;
  const inp = cur.inputs || {};
  const sigCls = { verified: "ok", invalid: "bad", unsigned: "warn", "no key": "warn" }[a.signature.status] || "";
  const values = sum(["deadlines"].map(() => total(Object.values(p.deadlines || {}).map((m) => Object.keys(m).length)))) +
    ["routes", "refine_off", "hints", "topic_order", "feature_hints", "part_routes", "model_hint"].reduce((n, k) => n + Object.keys(p[k] || {}).length, 0);

  const hero = h("div", { class: "hero" },
    h("div", { class: "hero-top" }, h("span", { class: "pill accent", text: `Pack ${packs.length} · schema ${p.schema}` }),
      h("span", { class: `pill ${sigCls}`, text: a.signature.status === "verified" ? "Signature verified" : `Signature: ${a.signature.status}` })),
    h("dl", { class: "facts" },
      [["Built", cur.generated], ["Installs behind it", num(inp.installs)], ["Daily summaries", num(inp.rows)], ["Values it sets", num(values)]]
        .map(([k, v]) => h("div", {}, h("dt", { text: k }), h("dd", { text: v })))),
    a.signature.public_key ? h("p", { class: "key", text: `Public key ${a.signature.public_key}. It must match PUBKEY in form/tuning.py.` }) : null);

  // what it learned, per kind of part
  const parts = [...new Set([...Object.keys(p.part_routes || {}), ...Object.keys(p.model_hint || {}), ...Object.keys(p.topic_order || {})])].sort();
  const partCards = parts.map((part) => {
    const r = p.part_routes?.[part];
    const m = p.model_hint?.[part];
    const t = p.topic_order?.[part] || [];
    return card({ title: pretty(part), body: h("dl", { class: "kv" },
      h("div", {}, h("dt", { text: "Best route" }), h("dd", {}, r ? h("span", {}, h("b", { text: r.route }), h("span", { class: "sub", text: `${pct(r.rate)} clean over ${num(r.n)} builds` })) : h("span", { class: "quiet", text: "not enough samples" }))),
      h("div", {}, h("dt", { text: "Suggested" }), h("dd", {}, m ? h("span", {}, h("b", { text: `${m.model} · ${m.effort}` }), h("span", { class: "sub", text: `${m.agent}: ${pct(m.rate)} accepted over ${num(m.n)} runs` })) : h("span", { class: "quiet", text: "not enough samples" }))),
      h("div", {}, h("dt", { text: "Guide topics" }), h("dd", {}, t.length ? h("div", { class: "topics" }, t.slice(0, 6).map((x) => h("span", { text: x }))) : h("span", { class: "quiet", text: "not enough samples" })))) });
  });
  const fh = entries(p.feature_hints);
  const failCard = card({ title: "Common failures and their preflight hints", wide: true,
    csv: () => [["feature", "error class", "count"], ...fh.flatMap(([f, l]) => l.map((x) => [f, x.error, x.n]))],
    body: fh.length ? table(["Feature", "Most common failures", ["Samples", "r"]], fh.map(([f, l]) => [pretty(f), l.map((x) => x.error).join(", "), num(sum(l.map((x) => x.n)))])) : empty("No data yet", "No feature failure has the minimum samples yet.") });
  const briefRoutes = entries(p.routes);
  const routeCard = card({ title: "Route per kind of brief", body: briefRoutes.length ? table(["Brief", "Route", ["Clean", "r"], ["Builds", "r"]], briefRoutes.map(([b, r]) => [b, r.route, pct(r.rate), num(r.n)])) : empty("No data yet", "No route has the minimum samples yet.") });
  const off = entries(p.refine_off);
  const offCard = card({ title: "Refine rules turned off", desc: "Rules people undo at least half the time.", body: off.length ? table(["Rule", ["Undone", "r"], ["Samples", "r"]], off.map(([k, v]) => [pretty(k), pct(v.undo_rate), num(v.n)])) : empty("None turned off", "No refine rule is undone often enough, with enough samples.") });
  const dlines = [];
  for (const dim of ["faces", "solids"]) for (const [b, v] of entries(p.deadlines?.[dim])) dlines.push([`${dim} ${b}`, v.coef.toFixed(2), `${(v.p90 / 1000).toFixed(1)} s`, num(v.n)]);
  const deadCard = card({ title: "Deadline coefficients", desc: "Time limits scale with the p90 of each size bucket.", body: dlines.length ? table(["Size bucket", ["Coefficient", "r"], ["p90", "r"], ["Samples", "r"]], dlines) : empty("No data yet", "No size bucket has the minimum samples yet.") });

  // what changed, pack by pack (newest first)
  const moved = packs.filter((x) => x.changes.length).reverse().slice(0, 30);
  const quietPacks = packs.length - packs.filter((x) => x.changes.length).length;
  const timeline = moved.length
    ? h("ol", { class: "timeline" }, moved.map((x) => h("li", {},
        h("div", { class: "when" }, x.generated, h("small", { text: x.first ? "first pack" : `${x.changes.length} change${x.changes.length === 1 ? "" : "s"}` })),
        h("ul", { class: "changes" }, x.changes.slice(0, 40).map((c) => h("li", {},
          h("span", { class: `tag ${c.kind}`, text: c.kind }),
          h("span", { class: "what" }, h("em", { text: `${GROUPS[c.group] || c.group} · ` }), `${pretty(c.key)}: `,
            c.kind === "changed" ? `${show(c.from)} → ${show(c.to)}` : c.kind === "added" ? show(c.to) : `was ${show(c.from)}`,
            c.rate !== undefined && c.rate !== null ? ` (${pct(c.rate)})` : ""),
          h("span", { class: "conf", title: "Samples behind the new value: its confidence", text: c.n ? `n=${num(c.n)}` : "" })))))))
    : empty("Nothing moved yet", "Each day's pack is compared with the one before; changes show here.");

  // impact: the outcomes 7 days before and after each pack that changed something
  // a pack from the last week has no full "after" yet: it waits rather than showing a half window
  const imp = moved.filter((x) => x.generated <= addDays(ctx.today, -7)).slice(0, 12).map((x) => {
    const before = outcomes(a.impact, addDays(x.generated, -7), addDays(x.generated, -1));
    const after = outcomes(a.impact, x.generated, addDays(x.generated, 6));
    return { day: x.generated, n: x.changes.length, before, after };
  });
  const impCard = card({ title: "Before and after each pack", wide: true, meta: "estimated",
    desc: "7 days before against 7 days after, from installs that share statistics; packs from the last 7 days wait for their full week. A correlation, not proof: other changes land on the same days.",
    csv: () => [["pack", "changes", "designs before", "designs after", "proof pass before", "after", "first try before", "after", "accepted within 15 min before", "after"],
      ...imp.map((r) => [r.day, r.n, r.before.n, r.after.n, r.before.pass ?? "", r.after.pass ?? "", r.before.first ?? "", r.after.first ?? "", r.before.quick ?? "", r.after.quick ?? ""])],
    body: imp.some((r) => r.before.n && r.after.n)
      ? table(["Pack", ["Designs", "r"], "Proof pass", "First-try pass", "Accepted ≤ 15 min"], imp.map((r) => [r.day, `${num(r.before.n)} → ${num(r.after.n)}`, move(r.before.pass, r.after.pass), move(r.before.first, r.after.first), move(r.before.quick, r.after.quick)]))
      : empty("No data yet", "Needs design outcomes on both sides of a pack date.") });

  // coverage: values that do not ship yet
  const lacking = [];
  for (const [g, list] of entries(inp.groups)) for (const v of list) if (v.need || v.need_installs) lacking.push({ g, ...v });
  lacking.sort((x, y) => y.n / (inp.min_samples || 50) - x.n / (inp.min_samples || 50));
  const covCard = card({ title: "Still learning", wide: true, meta: lacking.length ? `${num(lacking.length)} values` : null,
    desc: `Values with fewer than ${a.min_samples} samples or ${a.min_installs} installs. The closest first.`,
    csv: () => [["group", "value", "samples", "installs", "samples needed", "installs needed"], ...lacking.map((v) => [v.g, v.key, v.n, v.installs, v.need, v.need_installs])],
    body: lacking.length
      ? table(["Value", "", ["Samples", "r"], ["Installs", "r"], "Needs"], lacking.slice(0, 30).map((v) => [
          h("span", {}, h("span", { class: "quiet", text: `${GROUPS[v.g] || v.g} · ` }), pretty(v.key)), meter(Math.min(v.n / a.min_samples, v.installs / a.min_installs)),
          `${num(v.n)}/${a.min_samples}`, `${num(v.installs)}/${a.min_installs}`,
          [v.need ? `${num(v.need)} more samples` : "", v.need_installs ? `${v.need_installs} more installs` : ""].filter(Boolean).join(", ")]))
      : empty("Everything seen has enough samples", "New kinds of part or features show here until they do.") });

  return [head, hero,
    section("Learned", "What it learned, per kind of part", null, ...(partCards.length ? partCards : [card({ title: "Kinds of part", body: empty("No data yet", "No kind of part has the minimum samples yet.") })]), failCard),
    section("Rules", "Routes, refine rules and deadlines", null, routeCard, offCard, deadCard),
    section("History", "What changed, pack by pack", quietPacks ? `${quietPacks} pack${quietPacks === 1 ? "" : "s"} changed nothing and are left out.` : null, card({ title: "Timeline", wide: true, body: timeline })),
    section("Impact", "Did it help?", a.note, impCard),
    section("Coverage", "What it cannot say yet", null, covCard)];
}
