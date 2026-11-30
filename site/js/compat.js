// /compat/: the modules section (programs.json, the compatibility watch's compat.json copied at deploy; drawn again
// here so how old it is is judged when the page is read) and the nightly slicer matrix (data.json and history.json,
// copied from the ci-assets branch at deploy). The section's first drawing is site/tools/compat_programs.py's.
import "./nav.js?v=0e5625ba";
import { ago, esc, lineChart, loadJSON, sampleNames, tile, when } from "./cidata.js?v=0e5625ba";

const $ = (s) => document.querySelector(s);

const fmtTime = (s) => {
  if (!Number.isFinite(s)) return "";
  const m = Math.round(s / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}` : `${m} min`;
};

function cell(c) {
  if (!c) return '<td><span class="fine">—</span></td>';
  const cls = { ok: "ok", "check-failed": "warn", "slice-failed": "bad", "build-failed": "err" }[c.state] || "err";
  const head = { ok: "Sliced", "check-failed": "Sliced", "slice-failed": "No slice", "build-failed": "No build" }[c.state] || c.state;
  const sliced = c.state === "ok" || c.state === "check-failed";
  const sub = sliced ? `${fmtTime(c.time_s)} · ${Number.isFinite(c.filament_g) ? c.filament_g.toFixed(1) + " g" : ""}` : "";
  const fails = c.rollup && c.rollup.FAIL ? `${c.rollup.FAIL} check${c.rollup.FAIL > 1 ? "s" : ""} fail` : "";
  const tip = [head, sub, fails, c.layers ? `${c.layers} layers` : "", c.error || ""].filter(Boolean).join(" · ");
  return `<td><div class="ci-cell ${cls}" title="${esc(tip)}"><b>${esc(head)}</b><span>${esc(sub || fails || (c.error || "").slice(0, 40))}</span></div></td>`;
}

const PLATS = [["macos-arm64", "macOS · Apple silicon"], ["macos-x86_64", "macOS · Intel"], ["windows-x86_64", "Windows"],
  ["linux-x86_64", "Linux"]];
const STALE_DAYS = 2;
const vt = (v) => {
  const [main, build = ""] = String(v || "").split("+");
  const n = (main.match(/\d+/g) || []).map(Number);
  while (n.length && n.length < 6) n.push(0);
  return n.concat((build.match(/\d+/g) || []).map(Number));
};
const cmpV = (a, b) => {
  const x = vt(a), y = vt(b);
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] ?? -1) - (y[i] ?? -1);
    if (d) return d;
  }
  return 0;
};
const day = (iso) => String(iso || "").slice(0, 10);

function progCell(e, pinned, offered, stale) {
  if (e && e.verdict === "works")
    return `<div class="ci-cell ok${stale ? " stale" : ""}"><b>${stale ? "✅ Worked" : "✅ Works"}</b><span>${esc(day(e.date))}</span></div>`;
  if (e && e.verdict === "not_working") {
    const sub = [e.step || "", e.last_good ? `last good ${e.last_good}` : ""].filter(Boolean).join(" · ");
    return `<div class="ci-cell bad"><b>❌ Not working on this version</b><span>${esc(sub)}</span></div>`;
  }
  if (!offered && !e) return '<div class="ci-cell err"><b>—</b><span>no build here</span></div>';
  if (e && e.step === "adapter") return '<div class="ci-cell err"><b>—</b><span>not in this Form Studio version</span></div>';
  if (e && e.step === "no build") return '<div class="ci-cell err"><b>⚠️ Not tested yet</b><span>no build for this platform</span></div>';
  if (pinned && !e) return '<div class="ci-cell pin"><b>Pinned version</b><span>not run by the watch yet</span></div>';
  return '<div class="ci-cell warn"><b>⚠️ Not tested yet</b><span></span></div>';
}

function progTable(doc, app, pins, stale, names) {
  const label = (a) => ((doc.programs || {})[a] || {}).label || names[a] || a;
  const entries = (doc.entries || []).filter((e) => e && e.app === app);
  const kind = (a) => (a.startsWith("slicer.") ? 0 : 1);
  const progs = [...new Set([...Object.keys(pins), ...entries.map((e) => e.program).filter(Boolean)])]
    .sort((a, b) => kind(a) - kind(b) || label(a).localeCompare(label(b)));
  const rows = [];
  for (const aid of progs) {
    const pv = (((doc.programs || {})[aid] || {}).pinned || {})[app] || (app === "dev" ? (pins[aid] || {}).version : "") || "";
    const vers = [...new Set([...entries.filter((e) => e.program === aid).map((e) => e.version), ...(pv ? [pv] : [])])]
      .sort((a, b) => cmpV(b, a)).slice(0, 3);
    for (const v of vers) {
      const tds = PLATS.map(([p]) => {
        const e = entries.find((x) => x.program === aid && cmpV(x.version, v) === 0 && x.platform === p);
        const offered = ((pins[aid] || {}).platforms || PLATS.map((q) => q[0])).includes(p);
        return `<td>${progCell(e, v === pv, offered, stale)}</td>`;
      }).join("");
      rows.push(`<tr><th scope="row">${esc(label(aid))} · ${esc(v)}${v === pv ? '<span class="tag">Pinned</span>' : ""}</th>${tds}</tr>`);
    }
  }
  if (!rows.length)        // nothing recorded for this version: one calm line, not an empty table (compat_programs.py too)
    return `<div class="ci-empty"><b>Nothing recorded for Form Studio ${esc(app)} yet</b><span>The watch adds a row for each module it runs with this version.</span></div>`;
  return `<div class="ci-scroll" tabindex="0" role="region" aria-label="Modules with Form Studio ${esc(app)}"><table class="ci-matrix ci-programs">` +
    `<thead><tr><th scope="col">Module · version</th>${PLATS.map(([, n]) => `<th scope="col">${esc(n)}</th>`).join("")}</tr></thead>` +
    `<tbody>${rows.join("")}</tbody></table></div>`;
}

async function programs() {
  const box = $("#programs");
  const meta = document.getElementById("prog-pins");
  if (!box || !meta) return;
  let doc;
  try {
    doc = await loadJSON("programs.json");
  } catch {
    return;                                               // the stamped section stands: the watch has not run
  }
  if (!doc || !(doc.schema >= 1)) return;
  const { pins, dev: devBuilt, labels: names = {} } = JSON.parse(meta.textContent);
  const fs = doc.form_studio || {};
  const dev = fs.dev || devBuilt, stable = fs.stable || "";
  const gen = Date.parse(doc.generated || "");
  const days = gen ? Math.floor((Date.now() - gen) / 86400000) : 0;
  const stale = !!gen && days >= STALE_DAYS;
  let h = `<div class="ci-versions"><span>Form Studio stable <b>${esc(stable || "—")}</b></span><span>dev <b>${esc(dev)}</b></span></div>`;
  h += `<p class="ci-stamp" id="prog-stamp">Last checked ${esc(day(doc.generated))} (${esc(ago(doc.generated))})` +
    (stale ? ` · the watch has not run for ${days} days, so these are past results, not current ones` : "") +
    (doc.run_url ? ` · <a href="${esc(doc.run_url)}">workflow run</a>` : "") + "</p>";
  const secs = [...(stable ? [[stable, `With Form Studio ${stable}`]] : []), ["dev", `With Form Studio dev (${dev})`]];
  for (const [app, title] of secs) h += `<h3 class="ci-sub">${esc(title)}</h3>` + progTable(doc, app, pins, stale, names);
  const label = (a) => ((doc.programs || {})[a] || {}).label || names[a] || a;
  const plats = Object.fromEntries(PLATS);
  const word = { works: "works", not_working: "not working" };
  const hist = (doc.history || []).filter((x) => x && x.program).slice(-20).reverse();
  if (hist.length) {
    h += '<h3 class="ci-sub">History</h3><ul class="ci-history">' + hist.map((x) =>
      `<li><span>${esc(day(x.date))}</span> ${esc(label(x.program))} · ${esc(x.version)} · ${esc(plats[x.platform] || x.platform)}` +
      ` · Form Studio ${esc(x.app)}: <b>${esc(word[x.verdict] || "not tested")}</b></li>`).join("") + "</ul>";
  }
  h += meta.outerHTML;
  box.innerHTML = h;
}

async function main() {
  programs();
  let d;
  try {
    d = await loadJSON("data.json");
  } catch (e) {
    $("#stamp").textContent = "";
    $("#matrix").outerHTML = '<div class="ci-empty"><b>No nightly matrix yet</b><span>Each night every slicer module is run on macOS, Windows and Linux; the matrix appears after the first night.</span></div>';
    return;
  }
  const t = d.totals || {};
  $("#stamp").innerHTML = `Last run ${esc(when(d.generated))} (${esc(ago(d.generated))})` +
    (d.run_url ? ` · <a href="${esc(d.run_url)}">workflow run</a>` : "") +
    (d.commit ? ` · commit <a href="https://github.com/kaizensx/form-studio/commit/${esc(d.commit)}">${esc(d.commit.slice(0, 7))}</a>` : "");
  const pct = t.cells ? Math.round((100 * t.sliced) / t.cells) : 0;
  $("#tiles").innerHTML = [
    tile(`${t.sliced ?? 0}/${t.cells ?? 0}`, "", "design × slicer pairs sliced"),
    tile(pct, "%", "of the matrix sliced"),
    tile(t.ok ?? 0, "", "sliced with every check passing"),
    tile((d.slicers || []).length, "", "slicers"),
    tile((d.recipes || []).length, "", "samples"),
  ].join("");
  const slicers = d.slicers || [];
  const head = `<thead><tr><th scope="col">Sample</th>${slicers.map((s) => `<th scope="col">${esc(s.name)}<span class="ver">${esc(s.version || "")}</span></th>`).join("")}</tr></thead>`;
  const name = await sampleNames();       // numbered, never named (cidata.js); the same number as on Build timings
  const recipes = [...(d.recipes || [])].sort((a, b) => (parseInt(name(a.id).slice(7)) || 1e9) - (parseInt(name(b.id).slice(7)) || 1e9));
  const body = recipes.map((r) => `<tr><th scope="row">${esc(name(r.id))}</th>` +
    slicers.map((s) => cell((d.cells[r.id] || {})[s.kind])).join("") + "</tr>").join("");
  $("#matrix").innerHTML = head + `<tbody>${body}</tbody>`;
  $("#machine").innerHTML = 'For tools: <a href="data.json">data.json</a> (schema 1), <a href="history.json">history.json</a> and <a href="badge.json">badge.json</a>, a shields.io endpoint.';
  try {
    const h = await loadJSON("history.json");
    const rows = h.filter((x) => x.cells);
    $("#trend").innerHTML = lineChart(rows.map((x) => ({
      x: new Date(x.date), y: x.sliced ?? x.ok, label: `${when(x.date)}: ${x.sliced ?? x.ok} of ${x.cells} sliced`,
    })), { fmt: (v) => v.toFixed(0), title: "Cells sliced per night", max: Math.max(...rows.map((x) => x.cells)) });
  } catch {
    $("#trend").innerHTML = '<p class="fine">No history yet.</p>';
  }
}
main();
