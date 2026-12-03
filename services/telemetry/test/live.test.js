// Close to live (services/telemetry/README.md, "Close to live"): today so far from the anonymous count as it arrives,
// GitHub's public numbers through a 5-minute cache that a forced refresh can skip at most once a minute, the hourly
// marketing upsert, and the dashboard's refresh timer. Every data route behind the token; never an install id out.
import { readFileSync } from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import worker, { GITHUB_FORCE_MS, GITHUB_TTL_MS, fetchGitHub } from "../src/index.js";
import { autoRefresh, ago } from "../dashboard/common.js";
import { makeD1 } from "./d1.js";
import { fakeGitHub } from "./sample.js";

const fixture = (name) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
const day = (n) => { const d = new Date(); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };
const TOKEN = { authorization: "Bearer owner-token-for-tests" };
const ID = "a".repeat(32);
let env;
const call = (method, path, body, headers = {}) =>
  worker.fetch(new Request(`https://form-telemetry.example.workers.dev${path}`, {
    method, headers: { "content-type": "application/json", ...headers }, body: body === undefined ? undefined : JSON.stringify(body),
  }), env);
const ping = (p) => call("POST", "/v1/ping", { day: day(0), app_version: "1.0.0", os: "macos", arch: "arm64", started_ok: true, ...p });

beforeEach(() => {
  env = { DB: makeD1(), STATS_TOKEN: "owner-token-for-tests", UPSTREAM_FETCH: fakeGitHub() };
});
afterEach(() => vi.useRealTimers());

describe("GET /v1/stats/live", () => {
  it("needs the token", async () => {
    expect((await call("GET", "/v1/stats/live")).status).toBe(401);
    expect((await call("GET", "/v1/stats/live", undefined, { authorization: "Bearer wrong" })).status).toBe(401);
    expect((await call("GET", "/v1/stats/live", undefined, TOKEN)).status).toBe(200);
  });

  it("is zero, not made up, before anything arrives", async () => {
    const lv = await (await call("GET", "/v1/stats/live", undefined, TOKEN)).json();
    expect(lv.day).toBe(day(0));
    expect(lv.today).toEqual({ installs: 0, failed: 0, new: 0, by_version: {}, by_os: {} });
    expect(lv.summaries).toEqual({ batches_today: 0, latest_day: null });
  });

  it("counts today's pings as they arrive: installs, new, failed, versions and systems", async () => {
    const get = async () => (await call("GET", "/v1/stats/live", undefined, TOKEN)).json();
    expect((await ping({ first_day: true })).status).toBe(204);
    expect((await get()).today.installs).toBe(1); // at once, no cron in between
    await ping({ app_version: "1.0.1", os: "windows", arch: "x64" });
    await ping({ started_ok: false });
    await ping({ day: day(1) }); // yesterday's, arriving late, stays on yesterday
    const lv = await get();
    expect(lv.today).toEqual({ installs: 3, failed: 1, new: 1, by_version: { "1.0.0": 2, "1.0.1": 1 }, by_os: { "macos arm64": 2, "windows x64": 1 } });
    expect(lv.yesterday.installs).toBe(1);
  });

  it("counts sharing installs whose batch arrived today, never naming one", async () => {
    const b = { schema: 1, install_id: ID, days: [{ ...fixture("day-from-app.json"), day: day(1) }] };
    expect((await call("POST", "/v1/ingest", b)).status).toBe(200);
    const text = await (await call("GET", "/v1/stats/live", undefined, TOKEN)).text();
    const lv = JSON.parse(text);
    expect(lv.summaries).toEqual({ batches_today: 1, latest_day: day(1) });
    expect(text).not.toContain(ID);
  });
});

describe("GET /v1/stats/github", () => {
  const get = (q = "") => call("GET", `/v1/stats/github${q}`, undefined, TOKEN);
  const at = (ms) => vi.setSystemTime(new Date(Date.UTC(2026, 11, 3, 12, 0, 0) + ms));
  beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); at(0); });

  it("needs the token, and asks GitHub nothing without it", async () => {
    expect((await call("GET", "/v1/stats/github")).status).toBe(401);
    expect((await call("GET", "/v1/stats/github?refresh=1", undefined, { authorization: "Bearer wrong" })).status).toBe(401);
    expect(env.UPSTREAM_FETCH.calls).toEqual([]);
  });

  it("returns the counts and the latest releases' downloads per asset, issues without pull requests", async () => {
    const g = await (await get()).json();
    expect(g).toMatchObject({ stars: 312, forks: 31, watchers: 12, open_issues: 12, open_prs: 5, issues_include_prs: false, cached: false, age_s: 0 });
    expect(g.releases.map((r) => r.tag)).toEqual(["v1.1.0", "v1.1.0-rc.1"]); // the draft is left out
    expect(g.releases[0]).toMatchObject({ downloads: 201, prerelease: false, assets: [{ name: "FORM-macos-arm64.zip", downloads: 140 }, { name: "FORM-windows-x64.zip", downloads: 61 }] });
    expect(env.UPSTREAM_FETCH.calls.every((u) => u.startsWith("https://api.github.com/"))).toBe(true);
  });

  it("serves the cache for 5 minutes, then asks again", async () => {
    await get();
    const asked = env.UPSTREAM_FETCH.calls.length;
    env.UPSTREAM_FETCH.stars = 400;
    at(GITHUB_TTL_MS - 1000);
    const c = await (await get()).json();
    expect(c).toMatchObject({ stars: 312, cached: true, age_s: 299 });
    expect(env.UPSTREAM_FETCH.calls.length).toBe(asked);
    at(GITHUB_TTL_MS + 1000);
    expect((await (await get()).json())).toMatchObject({ stars: 400, cached: false });
    expect(env.UPSTREAM_FETCH.calls.length).toBe(asked * 2);
  });

  it("lets ?refresh=1 skip the cache, at most once a minute however often it is clicked", async () => {
    await get();
    const asked = env.UPSTREAM_FETCH.calls.length;
    env.UPSTREAM_FETCH.stars = 313;
    at(10_000);
    for (let i = 0; i < 5; i++) {
      const t = await (await get("?refresh=1")).json();
      expect(t).toMatchObject({ stars: 312, cached: true, throttled: true });
      expect(t.retry_after_s).toBeGreaterThan(0);
    }
    expect(env.UPSTREAM_FETCH.calls.length).toBe(asked);
    at(GITHUB_FORCE_MS + 1000);
    expect(await (await get("?refresh=1")).json()).toMatchObject({ stars: 313, cached: false });
    expect(env.UPSTREAM_FETCH.calls.length).toBe(asked * 2);
    at(GITHUB_FORCE_MS + 2000);
    expect(await (await get("?refresh=1")).json()).toMatchObject({ stars: 313, cached: true, throttled: true });
    expect(env.UPSTREAM_FETCH.calls.length).toBe(asked * 2);
  });

  it("keeps the last good answer when GitHub fails, and says so; with none, 502 and no retry storm", async () => {
    await get();
    env.UPSTREAM_FETCH = fakeGitHub({ fail: true });
    at(GITHUB_TTL_MS + 1000);
    expect(await (await get()).json()).toMatchObject({ stars: 312, cached: true, stale: true });
    env.DB = makeD1();
    expect((await get()).status).toBe(502);
    expect((await get()).status).toBe(503); // asked less than a minute ago: GitHub is not asked again
    expect(env.UPSTREAM_FETCH.calls.length).toBe(3 + 3); // one ask for the stale answer, one for the 502
  });

  it("splits nothing when the pull request search fails, and says the issue count includes them", async () => {
    const base = fakeGitHub();
    const g = await fetchGitHub({ UPSTREAM_FETCH: async (u) => (String(u).includes("/search/") ? new Response("{}", { status: 403 }) : base(u)) });
    expect(g).toMatchObject({ open_issues: 17, open_prs: null, issues_include_prs: true });
  });
});

describe("POST /v1/marketing, hourly", () => {
  it("upserts: the same day posted every hour stays one row per source, with the newest numbers and time", async () => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(`${day(0)}T09:40:00Z`));
    expect((await call("POST", "/v1/marketing", { day: day(0), github: { stars: 10 }, site: { visits: 5 } }, TOKEN)).status).toBe(200);
    vi.setSystemTime(new Date(`${day(0)}T10:40:00Z`));
    expect((await call("POST", "/v1/marketing", { day: day(0), github: { stars: 12 } }, TOKEN)).status).toBe(200);
    const rows = env.DB.raw.prepare("SELECT source, data, updated FROM marketing WHERE day = ? ORDER BY source").all(day(0));
    expect(rows.map((r) => [r.source, JSON.parse(r.data), r.updated])).toEqual([
      ["github", { stars: 12 }, `${day(0)}T10:40:00.000Z`],
      ["site", { visits: 5 }, `${day(0)}T09:40:00.000Z`], // a source left out of a run keeps its last numbers
    ]);
    const m = await (await call("GET", "/v1/stats/marketing?days=3", undefined, TOKEN)).json();
    expect(m.days[day(0)].github.stars).toBe(12);
    expect(m.updated).toEqual({ github: `${day(0)}T10:40:00.000Z`, site: `${day(0)}T09:40:00.000Z` });
  });
});

describe("the dashboard's refresh timer", () => {
  const fakeDoc = () => {
    const t = new EventTarget();
    t.visibilityState = "visible";
    t.show = (v) => { t.visibilityState = v; t.dispatchEvent(new Event("visibilitychange")); };
    return t;
  };

  it("runs every 60 s while visible, pauses while hidden, and catches up on return", async () => {
    vi.useFakeTimers();
    const doc = fakeDoc();
    let runs = 0;
    const r = autoRefresh(() => { runs++; }, { doc });
    await vi.advanceTimersByTimeAsync(59_000);
    expect(runs).toBe(0);
    await vi.advanceTimersByTimeAsync(1_000);
    expect(runs).toBe(1);
    doc.show("hidden");
    expect(r.armed).toBe(false);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(runs).toBe(1); // nothing while hidden
    doc.show("visible");
    await vi.advanceTimersByTimeAsync(0);
    expect(runs).toBe(2); // more than a minute passed: at once
    doc.show("hidden");
    doc.show("visible"); // back within the minute: waits for the rest of it
    await vi.advanceTimersByTimeAsync(30_000);
    expect(runs).toBe(2);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(runs).toBe(3);
    r.stop();
    await vi.advanceTimersByTimeAsync(5 * 60_000);
    expect(runs).toBe(3);
  });

  it("restarts the wait after a manual refresh, and survives a failing run", async () => {
    vi.useFakeTimers();
    let runs = 0;
    const r = autoRefresh(() => { runs++; throw new Error("offline"); }, { doc: fakeDoc() });
    await vi.advanceTimersByTimeAsync(50_000);
    r.reset();
    await vi.advanceTimersByTimeAsync(50_000);
    expect(runs).toBe(0);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(runs).toBe(1);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(runs).toBe(2);
    r.stop();
  });

  it("says how long ago, plainly", () => {
    const now = Date.parse("2026-12-03T12:00:00Z");
    expect(ago("2026-12-03T11:59:30Z", now)).toBe("just now");
    expect(ago("2026-12-03T11:46:00Z", now)).toBe("14 min ago");
    expect(ago("2026-12-03T09:00:00Z", now)).toBe("3 h ago");
    expect(ago("2026-11-29T12:00:00Z", now)).toBe("4 d ago");
    expect(ago(null, now)).toBe("—");
  });
});
