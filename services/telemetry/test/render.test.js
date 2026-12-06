// @vitest-environment happy-dom
// The dashboard drawn in a DOM: every page, empty (as the live service is today) and with the local sample
// (test/sample.js, never sent anywhere). Empty pages say "No data yet" and show no number; nothing reads NaN or undefined.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import worker, { DASHBOARD_PAGES } from "../src/index.js";
import { fakeAssets } from "./assets.js";
import { makeD1 } from "./d1.js";
import { fakeGitHub, fillSample } from "./sample.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const shell = readFileSync(join(HERE, "..", "dashboard", "index.html"), "utf8");
const body = shell.slice(shell.indexOf("<body>") + 6, shell.indexOf("</body>"));
const empty = { DB: makeD1(), STATS_TOKEN: "local", ASSETS: fakeAssets() };
const sample = { DB: makeD1(), STATS_TOKEN: "local", ASSETS: fakeAssets(), UPSTREAM_FETCH: fakeGitHub() };
empty.UPSTREAM_FETCH = fakeGitHub({ fail: true }); // GitHub never answers here: the pages must say so, not break

beforeAll(async () => {
  sample.TUNING_SIGNING_KEY = JSON.parse(readFileSync(join(HERE, "fixtures", "signed-pack.json"), "utf8")).seed;
  await fillSample(sample);
}, 60000);
afterEach(() => { vi.unstubAllGlobals(); localStorage.clear(); });

async function render(env, page, token = "local") {
  vi.resetModules();
  window.happyDOM.setURL(`http://localhost/dashboard/${page}`);
  document.body.replaceChildren();
  document.body.insertAdjacentHTML("afterbegin", body.replace(/<noscript>[\s\S]*?<\/noscript>/, ""));
  if (token) localStorage.setItem("form-stats-token", token);
  const calls = [];
  vi.stubGlobal("fetch", async (url, init = {}) => {
    calls.push({ url: String(url), auth: init.headers?.authorization });
    return worker.fetch(new Request(new URL(url, "http://localhost"), { headers: init.headers }), env);
  });
  await import("../dashboard/app.js");
  for (let i = 0; i < 200 && !document.querySelector("#main > *") && !document.querySelector("#status.bad"); i++) await new Promise((r) => setTimeout(r, 5));
  return { main: document.querySelector("#main"), calls };
}

describe("the dashboard in a DOM", () => {
  it("asks for the token first and keeps it out of every address", async () => {
    const { calls } = await render(empty, "", "");
    expect(document.querySelector("#signin").hidden).toBe(false);
    expect(document.querySelector("#app").hidden).toBe(true);
    expect(calls).toEqual([]);
  });

  for (const page of DASHBOARD_PAGES) {
    it(`draws ${page} empty, honestly`, async () => {
      const { main, calls } = await render(empty, page);
      const text = main.textContent;
      expect(main.querySelector("h1"), page).not.toBeNull();
      expect(text).not.toMatch(/NaN|undefined|Infinity|\[object/);
      expect(text).toMatch(page === "algorithm" ? /No pack yet/ : /No data yet/);
      if (page !== "report") expect(main.querySelectorAll(".tile .v small, .hist .col .n:not(:empty)").length).toBe(0);
      for (const c of calls) {
        expect(c.url).not.toMatch(/token|local/);
        if (c.url.startsWith("/v1/stats")) expect(c.auth).toBe("Bearer local");
      }
    });

    it(`draws ${page} with sample data`, async () => {
      const { main } = await render(sample, page);
      expect(main.textContent).not.toMatch(/NaN|undefined|Infinity|\[object/);
      expect(main.querySelectorAll(".card, .tile, .hero, .report").length).toBeGreaterThan(0);
    });
  }

  it("shows the sample's numbers where they belong", async () => {
    let { main } = await render(sample, "overview");
    expect(main.querySelectorAll(".tile:not(.none)").length).toBeGreaterThanOrEqual(10);
    expect(main.querySelectorAll("svg rect, svg path.line").length).toBeGreaterThan(0);
    for (const page of ["marketing", "health", "usage"]) {
      ({ main } = await render(sample, page));
      const shown = [...main.querySelectorAll(".bar .n")].map((n) => n.textContent);
      expect(shown.length, page).toBeGreaterThan(0);
      expect(shown.filter((t) => t !== "0").length, page).toBe(shown.length); // a bar is drawn only for what was counted
    }
    ({ main } = await render(sample, "algorithm"));
    expect(main.textContent).toContain("Signature verified");
    expect(main.querySelector(".timeline")).not.toBeNull();
  });

  it("draws the E11-E16 panels from the sample: problems with their frames, app use, hardware, NPS, first launches", async () => {
    let { main } = await render(sample, "health");
    const problems = main.querySelectorAll("details.problem");
    expect(problems.length).toBe(4);
    const keyError = [...problems].find((p) => p.textContent.includes("KeyError"));
    expect(keyError.open).toBe(false);
    expect(keyError.querySelector(".frames code").textContent).toBe("form.studio:Studio.commit:812");
    expect(main.textContent).toContain("Crash-free sessions by version");
    expect(main.querySelector(".card .tbl td.r")).not.toBeNull();
    ({ main } = await render(sample, "usage"));
    for (const t of ["Panels opened", "Module installs", "Start and first frame", "Frame times per screen", "Hardware mix", "First run, step by step"]) {
      const c = [...main.querySelectorAll(".card")].find((x) => x.querySelector("h3")?.textContent.startsWith(t));
      expect(c, t).toBeDefined();
      expect(c.querySelector(".empty"), t).toBeNull();
    }
    ({ main } = await render(sample, "marketing"));
    expect(main.querySelector(".nps-score b").textContent).toMatch(/^[+-]?\d+$/);
    ({ main } = await render(sample, "overview"));
    const npsTile = [...main.querySelectorAll(".tile")].find((t) => t.querySelector(".k").textContent === "NPS");
    expect(npsTile.textContent).toMatch(/\d+ answers0–6 \d+% · 7–8 \d+% · 9–10 \d+%/);
    ({ main } = await render(sample, "growth"));
    const labels = [...main.querySelectorAll(".f-label")].map((x) => x.textContent);
    expect(labels).toEqual(["Site visitors", "Release downloads", "First launches", "New installs that share", "Made a design", "Accepted a design", "Exported"]);
    ({ main } = await render(sample, "report"));
    expect(main.textContent).toContain("NPS (answers)");
  });

  it("names Settings pages as 1.1 does, counting older page ids with the page that holds them now", async () => {
    const { settingsMerged, panelLabel } = await import("../dashboard/pages.js");
    const m = settingsMerged({ settings_apps: 2, settings_software: 3, settings_advanced: 1, settings_about: 1, settings_chat: 4, whatsnew: 5 });
    expect(m).toEqual({ settings_software: 5, settings_about: 2, settings_chat: 4, whatsnew: 5 });
    expect(Object.keys(m).map(panelLabel)).toEqual(["Settings › Modules", "Settings › About", "Settings › Agents", "whatsnew"]);
    expect(panelLabel("settings_updates")).toBe("Settings › Updates & network");
    expect(panelLabel("settings_printer")).toBe("Settings › Printing");
    const { main } = await render(sample, "health");
    const c = [...main.querySelectorAll(".card")].find((x) => x.querySelector("h3")?.textContent.startsWith("Error classes by version"));
    expect(c.querySelector(".empty")).toBeNull();
    expect([...c.querySelectorAll("th")].length).toBeGreaterThan(1);
  });

  it("draws the Updates section: success per system and version, a system under 90 % marked, codes and funnel", async () => {
    let { main } = await render(sample, "health");
    const sec = [...main.querySelectorAll(".sec")].find((x) => x.querySelector(".eyebrow")?.textContent === "Updates");
    expect(sec).toBeDefined();
    const cardOf = (t) => [...sec.querySelectorAll(".card")].find((c) => c.querySelector("h3 span")?.textContent === t);
    const bySystem = cardOf("Update success by system");
    expect(bySystem.querySelector(".empty")).toBeNull();
    expect(bySystem.querySelector(".card-meta small").textContent).toMatch(/^below 90%: .*windows x64/);
    expect(bySystem.querySelector(".card-meta small").textContent).not.toContain("macos");
    const winRow = [...bySystem.querySelectorAll("tbody tr")].find((r) => r.textContent.startsWith("windows x64"));
    expect(winRow.querySelector(".pill.bad")).not.toBeNull();
    expect(winRow.querySelector(".meter.fail")).not.toBeNull();
    const macRow = [...bySystem.querySelectorAll("tbody tr")].find((r) => r.textContent.startsWith("macos arm64"));
    expect(macRow.querySelector(".pill.bad")).toBeNull();
    expect(cardOf("Update success by version").textContent).toContain("1.1.0 → 1.2.0");
    const codes = cardOf("Installer exit codes");
    expect(codes.textContent).toContain("windows x64 · code 5");
    expect(codes.textContent).toContain("files still in use");
    const labels = [...cardOf("Update funnel").querySelectorAll(".f-label")].map((x) => x.textContent);
    expect(labels.slice(0, 4)).toEqual(["Offered", "Downloaded", "Started", "Ended OK"]);
    expect(cardOf("Updates that did not end OK, per day").querySelector(".empty")).toBeNull();
    ({ main } = await render(empty, "health"));
    const none = [...main.querySelectorAll(".sec")].find((x) => x.querySelector(".eyebrow")?.textContent === "Updates");
    expect(none.querySelectorAll(".empty").length).toBe(none.querySelectorAll(".card").length);
  });

  it("shows NPS honestly empty: no score without answers", async () => {
    const { main } = await render(empty, "overview");
    const npsTile = [...main.querySelectorAll(".tile")].find((t) => t.querySelector(".k").textContent === "NPS");
    expect(npsTile.classList.contains("none")).toBe(true);
  });

  it("shows today so far, GitHub now, and how fresh each source is", async () => {
    const { main } = await render(sample, "overview");
    const today = [...main.querySelectorAll(".sec")].find((x) => x.querySelector(".eyebrow")?.textContent === "Today so far");
    expect(today).toBeDefined();
    const seen = [...today.querySelectorAll(".tile")].find((t) => t.querySelector(".k").textContent === "Installs seen today");
    expect(Number(seen.querySelector(".v").textContent)).toBeGreaterThan(0);
    expect(today.querySelectorAll(".bar").length).toBeGreaterThan(0);
    const gh = [...main.querySelectorAll(".card")].find((c) => c.querySelector("h3 span")?.textContent === "GitHub now");
    expect(gh.textContent).toContain("312");
    expect(gh.textContent).toContain("FORM-windows-x64.zip");
    expect(gh.textContent).not.toContain("v9.9.9"); // a draft is never shown
    for (let i = 0; i < 100 && document.querySelectorAll("#fresh .fresh-item").length < 4; i++) await new Promise((r) => setTimeout(r, 5));
    const fresh = Object.fromEntries([...document.querySelectorAll("#fresh .fresh-item")].map((x) => [x.dataset.source, x]));
    expect(Object.keys(fresh)).toEqual(["live", "github", "marketing", "summaries"]);
    expect(fresh.live.textContent).toContain("updated just now");
    expect(fresh.marketing.textContent).toContain("updated 20 min ago");
    expect(fresh.marketing.title).toMatch(/about once a day on GitHub's side/);
    expect(fresh.summaries.title).toMatch(/hourly/);
    expect(fresh.summaries.textContent).toMatch(/through \d+ [A-Z][a-z]{2}/);
  });

  it("says GitHub is not available when it does not answer, and draws the rest", async () => {
    const { main } = await render(empty, "overview");
    const gh = [...main.querySelectorAll(".card")].find((c) => c.querySelector("h3 span")?.textContent === "GitHub now");
    expect(gh.querySelector(".empty").textContent).toContain("Not available");
    expect(main.textContent).not.toMatch(/NaN|undefined/);
  });

  it("refreshes everything with a real button: busy while it runs, GitHub's cache skipped, then updated", async () => {
    const { calls } = await render(sample, "overview");
    for (let i = 0; i < 100 && !calls.some((c) => c.url.startsWith("/v1/stats/github")); i++) await new Promise((r) => setTimeout(r, 5));
    const btn = document.querySelector("#refresh");
    expect(btn.tagName).toBe("BUTTON");
    expect(btn.getAttribute("type")).toBe("button");
    expect(btn.getAttribute("aria-label")).toMatch(/Refresh/);
    const before = calls.length;
    btn.click();
    expect(btn.getAttribute("aria-busy")).toBe("true");
    expect(btn.classList.contains("spinning")).toBe(true);
    expect(document.querySelector("#status").textContent).toBe("Refreshing…");
    btn.click(); // a second click while it runs starts nothing new
    for (let i = 0; i < 200 && btn.getAttribute("aria-busy"); i++) await new Promise((r) => setTimeout(r, 5));
    expect(btn.getAttribute("aria-busy")).toBeNull();
    expect(btn.classList.contains("spinning")).toBe(false);
    expect(document.querySelector("#status").textContent).toMatch(/^Updated /);
    const again = calls.slice(before);
    expect(again.filter((c) => c.url === "/v1/stats/github?refresh=1").length).toBe(1);
    expect(again.some((c) => c.url.startsWith("/v1/stats/live"))).toBe(true);
    expect(again.some((c) => c.url.startsWith("/v1/stats/growth"))).toBe(true);
    for (const c of again) if (c.url.startsWith("/v1/stats")) expect(c.auth).toBe("Bearer local");
  });

  it("signs out when the token stops working", async () => {
    await render(empty, "growth", "wrong");
    for (let i = 0; i < 100 && document.querySelector("#signin").hidden; i++) await new Promise((r) => setTimeout(r, 5));
    expect(document.querySelector("#signin").hidden).toBe(false);
    expect(localStorage.getItem("form-stats-token")).toBeNull();
  });
});
