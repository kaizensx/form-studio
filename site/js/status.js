// /status/: the released versions, the last nightly run per system, the compatibility summary and the mirror's health.
// The first drawing is site/tools/status_page.py's, from status.json at build time; this draws it again from the same
// file (deployed beside the page, so no other host is asked), judging each part's age now: a part older than its
// limit says when it last ran and never reads as current. Keep the rules in step with status_page.py.
import "./nav.js?v=92f29b4a";
import { esc, loadJSON } from "./cidata.js?v=92f29b4a";

const STALE = { nightly: 2, compat: 2, mirror: 8 };
const SYSTEMS = [["linux", "Linux"], ["macos", "macOS"], ["windows", "Windows"]];
const WORD = { passed: ["ok", "Passed"], failed: ["bad", "Failed"], skipped: ["err", "Skipped"], missing: ["err", "Did not run"] };
const day = (iso) => String(iso || "").slice(0, 10);
const age = (iso) => {
  const t = Date.parse(iso);
  return Number.isFinite(t) ? Math.floor((Date.now() - t) / 86400000) : null;
};

function cell(state, date, stale) {
  let [cls, word] = WORD[state] || ["err", "Unknown"];
  if (stale && state === "passed") word = "Passed then";
  return `<div class="ci-cell ${cls}${stale ? " stale" : ""}"><b>${esc(word)}</b><span>${esc(day(date))}</span></div>`;
}

function versions(v = {}) {
  const one = (label, r, none, why) => r
    ? `<div><span class="k">${label}</span><b><a href="${esc(r.url)}">${esc(r.version)}</a></b><span class="d">Released ${esc(day(r.date))}</span></div>`
    : `<div class="none"><span class="k">${label}</span><b>${none}</b><span class="d">${why}</span></div>`;
  const dv = v.dev || {}, b = dv.build;
  const dev = `<div${dv.version ? "" : ' class="none"'}><span class="k">Dev</span><b>${esc(dv.version || "Not set")}</b><span class="d">` +
    (b ? `Latest build <a href="${esc(b.url)}">${esc(b.version)}</a>, ${esc(day(b.date))}` : "Next version; no dev build published yet") + "</span></div>";
  return `<div class="ci-versions" id="st-versions">${one("Stable", v.stable, "Not published", "No stable release yet")}${one("Preview", v.preview, "None", "No preview newer than stable")}${dev}</div>`;
}

function nightly(n) {
  const systems = (n && n.systems) || {}, last = n && n.last;
  if (!Object.keys(systems).length)
    return '<p class="ci-stamp" id="st-nightly-stamp">The nightly run has not run yet. It tests dev on Linux, macOS and Windows every night once it is part of a release.</p>';
  const rows = SYSTEMS.map(([k, name]) => {
    const s = systems[k];
    if (!s) return `<tr><th scope="row">${name}</th><td colspan="2"><div class="ci-cell err"><b>No run yet</b><span></span></div></td><td></td></tr>`;
    const a = age(s.date), stale = a === null || a >= STALE.nightly;
    const c = esc(String(s.commit || "").slice(0, 7));
    const link = s.run_url ? `<a href="${esc(s.run_url)}">${c}</a>` : c;
    return `<tr><th scope="row">${name}</th><td>${cell(s.unit, s.date, stale)}</td><td>${cell(s.journeys, s.date, stale)}</td>` +
      `<td><span class="fine">${esc(s.version)} · ${link}</span></td></tr>`;
  }).join("");
  const a = age(last && last.date);
  let txt = `Last run ${esc(day(last && last.date))}: <b>${esc((last && last.result) || "—")}</b>`;
  if (a === null || a >= STALE.nightly) txt += ` · no nightly run for ${a ?? "?"} days, so these are past results, not current ones`;
  return `<p class="ci-stamp" id="st-nightly-stamp">${txt}</p><div class="ci-scroll" tabindex="0" role="region" aria-label="The last nightly run per system">` +
    '<table class="ci-matrix"><thead><tr><th scope="col">System</th><th scope="col">Unit suite</th><th scope="col">Interface journeys</th>' +
    `<th scope="col">Version · commit</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function compat(c) {
  if (!c) return '<p class="ci-stamp" id="st-compat-stamp">The compatibility watch has not published results yet. <a href="../compat/">Compatibility</a> shows the pinned versions.</p>';
  const a = age(c.date), stale = a === null || a >= STALE.compat, st = stale ? " stale" : "";
  let txt = `Checked ${esc(day(c.date))}`;
  if (stale) txt += ` · the watch has not run for ${a ?? "?"} days, so these are past results`;
  const apps = Object.entries(c.apps || {}).sort(([x], [y]) => (x !== "dev") - (y !== "dev") || x.localeCompare(y));
  const rows = apps.map(([app, k]) => `<tr><th scope="row">Form Studio ${esc(app)}</th>` +
    `<td><div class="ci-cell ok${st}"><b>${Number(k.works) || 0} work</b><span></span></div></td>` +
    `<td><div class="ci-cell ${k.not_working ? "bad" : "ok"}${st}"><b>${Number(k.not_working) || 0} not working</b><span></span></div></td>` +
    `<td><div class="ci-cell warn"><b>${Number(k.untested) || 0} not tested</b><span></span></div></td></tr>`).join("");
  return `<p class="ci-stamp" id="st-compat-stamp">${txt} · <a href="../compat/">every module and platform</a></p>` +
    '<div class="ci-scroll" tabindex="0" role="region" aria-label="Compatibility per Form Studio version"><table class="ci-matrix">' +
    '<thead><tr><th scope="col">Version</th><th scope="col">Works</th><th scope="col">Not working</th><th scope="col">Not tested</th></tr></thead>' +
    `<tbody>${rows}</tbody></table></div>`;
}

function mirror(m) {
  if (!m) return '<p class="ci-stamp" id="st-mirror-stamp">The weekly mirror check has not run yet. It runs once it is part of a release.</p>';
  const a = age(m.date), stale = a === null || a >= STALE.mirror, st = stale ? " stale" : "";
  let txt = `Checked ${esc(day(m.date))}`;
  if (stale) txt += ` · not checked for ${a ?? "?"} days, so this is a past result`;
  const nRes = Number(m.resolved) || 0, nAll = Number(m.assets) || 0, nOk = Number(m.verified) || 0, nS = Number(m.sampled) || 0;
  const parts = [["Files resolve", `${nRes} of ${nAll}`, nAll > 0 && nRes === nAll],
    ["Sampled and hashed", `${nOk} of ${nS} match`, nS > 0 && nOk === nS],
    ["Modules index", m.index === "ok" ? "readable" : "a problem", m.index === "ok"],
    ["Compatibility list", m.compat === "ok" ? "matches its checksum" : "a problem", m.compat === "ok"]];
  const cells = parts.map(([k, v, ok]) => `<div class="ci-cell ${ok ? "ok" : "bad"}${st}"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("");
  return `<p class="ci-stamp" id="st-mirror-stamp">${txt}: <b>${esc(m.result || "—")}</b></p><div class="st-mirror">${cells}</div>`;
}

// one part of the page as one card; a part with nothing published yet says so in one line (status_page.py: the same)
function card(key, title, body) {
  const empty = !["<table", "st-mirror", "ci-versions"].some((m) => body.includes(m));
  return `<section class="st-card${empty ? " empty" : ""}" aria-labelledby="${key}"><h2 class="ci-sub" id="${key}">${title}</h2>${body}</section>`;
}

async function main() {
  const box = document.getElementById("status");
  if (!box) return;
  let doc;
  try {
    doc = await loadJSON("status.json");
  } catch {
    return;                                   // the build's drawing stays: it already says what it was built from
  }
  if (!doc || !(Number(doc.schema) >= 1)) return;
  box.innerHTML = [
    `<p class="ci-stamp" id="st-generated">Published data as of ${esc(day(doc.generated))}.</p>`,
    card("versions", "Versions", versions(doc.versions || {})),
    card("nightly", "Nightly tests of dev", nightly(doc.nightly)),
    card("compat", "Compatibility", compat(doc.compat)),
    card("mirror", "Modules mirror", mirror(doc.mirror))].join("\n");
}

main();
