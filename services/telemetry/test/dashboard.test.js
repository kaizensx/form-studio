// The owner's dashboard (E10, E10b, E14, E15): the pages are served with strict headers and hold no data, every data
// route needs the token, the Algorithm history and the marketing snapshots are kept as counts only.
import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it } from "vitest";
import worker, { DASHBOARD_FILES, DASHBOARD_PAGES, daily, packDiff, tuningInputs, validateMarketing } from "../src/index.js";
import { fakeAssets } from "./assets.js";
import { makeD1 } from "./d1.js";
import { fakeGitHub } from "./sample.js";

const fixture = (name) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
const day = (n) => { const d = new Date(); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };
const TOKEN = { authorization: "Bearer owner-token-for-tests" };
let env;
const call = (method, path, body, headers = {}) =>
  worker.fetch(new Request(`https://form-telemetry.example.workers.dev${path}`, {
    method, headers: { "content-type": "application/json", ...headers }, body: body === undefined ? undefined : JSON.stringify(body),
  }), env);

beforeEach(() => {
  env = { DB: makeD1(), STATS_TOKEN: "owner-token-for-tests", ASSETS: fakeAssets() };
});

describe("GET /dashboard", () => {
  it("serves the page at every page's address, with strict headers", async () => {
    for (const p of ["/dashboard", "/dashboard/", ...DASHBOARD_PAGES.map((x) => `/dashboard/${x}`)]) {
      const r = await call("GET", p);
      expect(r.status, p).toBe(200);
      expect(r.headers.get("content-type")).toMatch(/^text\/html/);
      const csp = r.headers.get("content-security-policy");
      expect(csp).toContain("script-src 'self'");
      expect(csp).toContain("frame-ancestors 'none'");
      expect(csp).toContain("default-src 'none'");
      expect(csp).not.toMatch(/unsafe-inline|unsafe-eval/);
      expect(r.headers.get("x-robots-tag")).toContain("noindex");
      expect(r.headers.get("x-frame-options")).toBe("DENY");
      expect(r.headers.get("referrer-policy")).toBe("no-referrer");
      expect(r.headers.get("x-content-type-options")).toBe("nosniff");
    }
  });

  it("serves its scripts, sheet and fonts with their types, and nothing else", async () => {
    expect((await call("GET", "/dashboard/app.js")).headers.get("content-type")).toMatch(/^text\/javascript/);
    expect((await call("GET", "/dashboard/app.css")).headers.get("content-type")).toMatch(/^text\/css/);
    expect((await call("GET", "/dashboard/geist.woff2")).headers.get("content-type")).toBe("font/woff2");
    for (const p of ["/dashboard/../src/index.js", "/dashboard/Geist-LICENSE.txt", "/dashboard/index.html", "/dashboard/nope.js", "/dashboard/app.js/x", "/dashboardx"]) {
      expect((await call("GET", p)).status, p).toBe(404);
    }
    for (const f of new Set(Object.values(DASHBOARD_FILES))) expect((await call("GET", `/dashboard/${f === "index.html" ? "" : f}`)).status, f).toBe(200);
  });

  it("holds no data and no inline script or style: the page is a shell", async () => {
    const html = await (await call("GET", "/dashboard/")).text();
    expect(html).not.toMatch(/<script(?![^>]*\bsrc=)[^>]*>/);
    expect(html).not.toMatch(/<style|\sstyle=|\son[a-z]+=/i);
    expect(html).toContain('id="signin"');
    for (const f of ["app.js", "common.js", "pages.js", "algorithm.js", "report.js"]) {
      const js = readFileSync(new URL(`../dashboard/${f}`, import.meta.url), "utf8");
      expect(js, f).not.toMatch(/innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function/);
      expect(js, f).not.toMatch(/[?&]token=|sessionStorage|document\.cookie/);
    }
  });

  it("never passes the request's headers to the asset store, and needs no token for the shell", async () => {
    await call("GET", "/dashboard/", undefined, { ...TOKEN, cookie: "a=b" });
    const seen = env.ASSETS.seen.at(-1);
    expect(seen.headers.get("authorization")).toBeNull();
    expect(seen.headers.get("cookie")).toBeNull();
  });

  it("says so when the files are not deployed", async () => {
    delete env.ASSETS;
    expect((await call("GET", "/dashboard/")).status).toBe(503);
  });

  it("still needs the token for every data route", async () => {
    env.UPSTREAM_FETCH = fakeGitHub();
    for (const p of ["/v1/stats", "/v1/stats/algorithm", "/v1/stats/growth", "/v1/stats/marketing", "/v1/stats/live", "/v1/stats/github", "/v1/stats/github?refresh=1"]) {
      expect((await call("GET", p)).status, p).toBe(401);
      expect((await call("GET", p, undefined, { authorization: "Bearer wrong" })).status, p).toBe(401);
      expect((await call("GET", p, undefined, TOKEN)).status, p).toBe(200);
    }
    expect((await call("POST", "/v1/marketing", { day: day(0), github: { stars: 1 } })).status).toBe(401);
  });
});

describe("GET /v1/stats/algorithm", () => {
  const rows = (n, extra = {}) => {
    const out = [];
    for (let i = 0; i < n; i++) {
      const d = { ...fixture("day-from-app.json"), day: day(1 + (i % 3)), ...extra };
      d.part_routes = { "bracket|prismatic": { n: 10, ok: 9 } };
      d.agents = { "bracket|claude|claude-opus-5-5|high": { runs: 10, passed: 9, accepted: 8 } };
      out.push({ install_id: i.toString(16).padStart(32, "f"), day: d.day, app: d.app, d });
    }
    return out;
  };

  it("keeps every pack with its inputs, and shows what moved and how sure it is", async () => {
    const fx = fixture("signed-pack.json");
    env.TUNING_SIGNING_KEY = fx.seed;
    const ins = env.DB.raw.prepare("INSERT INTO days (install_id, day, app, os, arch, renderer, data, received) VALUES (?, ?, ?, 'macos', 'arm64', 'gpu', ?, ?)");
    for (const r of rows(10)) ins.run(r.install_id, r.day, r.app, JSON.stringify(r.d), r.day);
    await daily(env, new Date(`${day(2)}T03:17:00Z`));
    for (const r of rows(24).slice(10)) ins.run(r.install_id, r.day, r.app, JSON.stringify(r.d), r.day);
    await daily(env, new Date(`${day(1)}T03:17:00Z`));
    const r = await call("GET", "/v1/stats/algorithm", undefined, TOKEN);
    expect(r.status).toBe(200);
    const a = await r.json();
    expect(a.packs.map((p) => p.generated)).toEqual([day(2), day(1)]);
    expect(a.packs[0].pack.part_routes).toEqual({});
    const moved = a.packs[1].changes.find((c) => c.group === "part_routes");
    expect(moved).toMatchObject({ kind: "added", key: "bracket", to: "prismatic", n: 240 });
    expect(a.signature.status).toBe("verified");
    expect(a.signature.public_key).toMatch(/^[0-9a-f]{64}$/);
    const cov = a.packs[0].inputs.groups.part_routes.find((v) => v.key === "bracket|prismatic");
    expect(cov).toMatchObject({ n: 100, installs: 10, days: 3, need: 0, need_installs: 10, need_days: 0 });
    const text = JSON.stringify(a);
    for (let i = 0; i < 24; i++) expect(text).not.toContain(i.toString(16).padStart(32, "f"));
  });

  it("is empty, not made up, before the first pack", async () => {
    const a = await (await call("GET", "/v1/stats/algorithm", undefined, TOKEN)).json();
    expect(a.packs).toEqual([]);
    expect(a.signature.status).toBe("none");
  });

  it("diffs packs value by value", () => {
    const a = { routes: { prismatic: { route: "kernel", rate: 0.9, n: 60 } }, deadlines: { faces: { "1k-9k": { coef: 1, p90: 9, n: 70 } } } };
    const b = { routes: { prismatic: { route: "procedural", rate: 0.95, n: 80 } }, deadlines: { faces: { "1k-9k": { coef: 1.02, p90: 9, n: 90 } } }, refine_off: { x: { undo_rate: 0.6, n: 55 } } };
    const d = packDiff(a, b);
    expect(d.find((c) => c.group === "routes")).toMatchObject({ kind: "changed", from: "kernel", to: "procedural", n: 80 });
    expect(d.find((c) => c.group === "deadlines")).toBeUndefined(); // 0.02 is noise
    expect(d.find((c) => c.group === "refine_off")).toMatchObject({ kind: "added" });
    expect(packDiff(b, a).find((c) => c.group === "refine_off")).toMatchObject({ kind: "removed" });
  });

  it("counts inputs the way the pack does, with no install id", () => {
    const inp = tuningInputs(rows(2));
    expect(inp.installs).toBe(2);
    expect(JSON.stringify(inp)).not.toContain("0".repeat(32));
  });
});

describe("GET /v1/stats/growth", () => {
  it("counts weekly, new and retained installs, and never returns an id", async () => {
    const ins = env.DB.raw.prepare("INSERT INTO days (install_id, day, app, os, arch, renderer, data, received) VALUES (?, ?, '1.0.0', 'macos', 'arm64', 'gpu', ?, ?)");
    const d = (n) => JSON.stringify({ ...fixture("day-from-app.json"), day: day(n) });
    for (const n of [40, 39, 30, 2]) ins.run("a".repeat(32), day(n), d(n), day(n));
    ins.run("b".repeat(32), day(40), d(40), day(40));
    env.DB.raw.prepare("INSERT INTO pings (day, app, os, arch, started_ok, n) VALUES (?, '1.0.0', 'macos', 'arm64', 1, 9), (?, '1.0.0', 'macos', 'arm64', 0, 1)").run(day(2), day(2));
    const g = await (await call("GET", "/v1/stats/growth?days=61", undefined, TOKEN)).json();
    expect(g.daily[day(40)].new).toBe(2);
    expect(g.daily[day(39)].wau).toBe(2);
    expect(g.retention.rolling.d1).toEqual({ eligible: 2, retained: 1 });
    expect(g.retention.rolling.d30).toEqual({ eligible: 2, retained: 1 });
    expect(g.funnel).toMatchObject({ new_installs: 2, made: 2, exported: 2 });
    expect(g.ping.versions["1.0.0"]).toMatchObject({ total: 10, failed: 1 });
    expect(g.quality_by_version["1.0.0"].tries["3-5"]).toBe(5);
    expect(JSON.stringify(g)).not.toMatch(/aaaa|bbbb/);
  });
});

describe("the fields the E11-E16 panels read", () => {
  it("are in /v1/stats and /v1/stats/growth in the shapes the pages draw, behind the token, without an id", async () => {
    const id = "0123456789abcdef0123456789abcdef";
    const d = { ...fixture("day-from-app.json"), day: day(1) };
    expect((await call("POST", "/v1/ingest", { schema: 1, install_id: id, days: [d], crash_samples: fixture("crash-samples.json") })).status).toBe(200);
    for (const first_day of [true, false, true]) {
      expect((await call("POST", "/v1/ping", { day: day(0), app_version: "1.0.0", os: "macos", arch: "arm64", started_ok: true, first_day })).status).toBe(204);
    }
    expect((await call("GET", "/v1/stats")).status).toBe(401);
    const s = await (await call("GET", "/v1/stats?days=7", undefined, TOKEN)).json();
    // Health: top problems with their frames, sessions per version
    const c = s.crashes["25f4e79d0ecbfe83"];
    expect(c).toMatchObject({ kind: "exception", where: "engine", error: "KeyError", n: 2, installs: 1, first_version: "1.0.0", last_version: "1.0.0", dropped: 9 });
    expect(c.frames[0]).toBe("form.studio:Studio.commit:812");
    expect(c.days[day(1)]).toBe(2);
    expect(s.sessions["1.0.0"]).toMatchObject({ n: 1, crashed: 0 });
    // Usage: panels, modules by result, start and first frame, frames per screen, the hardware mix
    expect(s.app_use.panels.render).toBe(1);
    expect(s.app_use.modules["slicer.orca"].done).toBe(1);
    expect(s.app_use.start.first_frame["2-5s"]).toBe(1);
    expect(s.app_use.frames.work.p95["33-50ms"]).toBe(1);
    expect(s.hardware).toMatchObject({ cores: { "9-16": 1 }, ram: { "32-64g": 1 }, gpu: { apple: 1 } });
    // Marketing: how people heard, and the NPS split and score
    expect(s.heard_from).toEqual({ github: 1 });
    expect(s.nps).toMatchObject({ "9-10": 1, "0-6": 0, answered: 1, score: 100 });
    // Growth: first launches from the anonymous count's first-day flag
    const g = await (await call("GET", "/v1/stats/growth?days=7", undefined, TOKEN)).json();
    expect(g.funnel.first_launches).toBe(2);
    expect(JSON.stringify(s) + JSON.stringify(g)).not.toContain(id);
  });
});

describe("POST /v1/marketing", () => {
  const snap = { day: day(0), github: { stars: 120, forks: 9, referrers: [{ referrer: "news.ycombinator.com", count: 4, uniques: 3 }] } };

  it("keeps a day's snapshot per source and serves it back", async () => {
    expect((await call("POST", "/v1/marketing", snap, TOKEN)).status).toBe(200);
    expect((await call("POST", "/v1/marketing", { day: day(1), discord: { members: 50, joins: 2 }, site: { visits: 300 } }, TOKEN)).status).toBe(200);
    const m = await (await call("GET", "/v1/stats/marketing?days=7", undefined, TOKEN)).json();
    expect(m.days[day(0)].github.stars).toBe(120);
    expect(m.days[day(1)].discord.members).toBe(50);
    expect(m.days[day(1)].site.visits).toBe(300);
  });

  it("refuses odd shapes, old days and big bodies", async () => {
    for (const bad of [
      { day: day(9), github: { stars: 1 } }, { day: day(0) }, { day: day(0), github: { stars: 1 }, email: "a@b.c" },
      { day: day(0), github: { "bad key!": 1 } }, { day: day(0), github: { n: 1e13 } }, { day: day(0), github: [1] },
    ]) expect((await call("POST", "/v1/marketing", bad, TOKEN)).status, JSON.stringify(bad)).toBe(400);
    const big = { day: day(0), github: { paths: Array.from({ length: 900 }, () => ({ path: "x".repeat(300) })) } };
    expect((await call("POST", "/v1/marketing", big, TOKEN)).status).toBe(413);
    expect(validateMarketing({ day: day(0), site: { paths: [{ path: "/a\u0000b", n: 1 }] } }).site.paths[0].path).toBe("/ab");
  });
});
