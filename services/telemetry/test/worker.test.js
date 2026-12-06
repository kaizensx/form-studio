import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it } from "vitest";
import worker, { APP_FIELDS, CRASH_FIELDS, FEEDBACK_FIELDS, FIELDS, INGESTS_PER_DAY, MAX_BODY, MIN_INSTALLS, SYNTHETIC_AGENTS, buildTuning, daily, realRows, shareCap, signPack, syntheticInstalls, updateStats, validateDay } from "../src/index.js";
import { makeD1 } from "./d1.js";

const fixture = (name) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
const ID = "0123456789abcdef0123456789abcdef";
const ID2 = "fedcba9876543210fedcba9876543210";
const day = (n) => {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() - n);
  return d.toISOString().slice(0, 10);
};
const entry = (n = 1) => ({ ...fixture("day-from-app.json"), day: day(n) });
const batch = (id = ID, days = [entry()]) => ({ schema: 1, install_id: id, days });
// rows of `n` installs (24 by default, over three days): the crowd a tuning value needs
const idOf = (i) => i.toString(16).padStart(32, "f");
const crowd = (make, n = 24, days = 3) => {
  const rows = [];
  for (let i = 0; i < n; i++) {
    const d = { ...entry(1 + (i % days)) };
    make(d, i);
    rows.push({ install_id: idOf(i), day: d.day, app: d.app, d });
  }
  return rows;
};

let env;
const call = (method, path, body, headers = {}) =>
  worker.fetch(
    new Request(`https://form-telemetry.example.workers.dev${path}`, {
      method,
      headers: { "content-type": "application/json", ...headers },
      body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body),
    }),
    env,
  );

beforeEach(() => {
  env = { DB: makeD1(), STATS_TOKEN: "owner-token-for-tests" };
});

describe("POST /v1/ingest", () => {
  it("accepts the summary the app makes (fixture written by form/telemetry.py)", async () => {
    const r = await call("POST", "/v1/ingest", batch());
    expect(r.status).toBe(200);
    const rows = env.DB.raw.prepare("SELECT * FROM days").all();
    expect(rows).toHaveLength(1);
    expect(rows[0].install_id).toBe(ID);
    expect(Object.keys(JSON.parse(rows[0].data)).sort()).toEqual([...FIELDS].sort());
  });

  it("stores no IP address, header or time of day", async () => {
    await call("POST", "/v1/ingest", batch(), { "cf-connecting-ip": "203.0.113.9", "x-forwarded-for": "203.0.113.9", "user-agent": "FormStudio/1.0.0" });
    const dump = JSON.stringify(env.DB.raw.prepare("SELECT * FROM days").all()) + JSON.stringify(env.DB.raw.prepare("SELECT * FROM rate").all());
    expect(dump).not.toContain("203.0.113.9");
    expect(dump).not.toContain("FormStudio/");
    const cols = env.DB.raw.prepare("PRAGMA table_info(days)").all().map((c) => c.name);
    expect(cols.join(" ")).not.toMatch(/ip|addr|agent|email|name|path/);
    expect(env.DB.raw.prepare("SELECT received FROM days").get().received).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it("refuses unknown fields, paths, free text and bad ids", async () => {
    const bad = [
      batch("not-an-id"),
      batch(ID, [{ ...entry(), email: "a@b.c" }]),
      batch(ID, [{ ...entry(), tools: { "/Users/me/secret.step": { n: 1, fail: 0, p50: 1, p90: 1, p99: 1 } } }]),
      batch(ID, [{ ...entry(), errors: { "File not found: bracket.step": 1 } }]),
      batch(ID, [{ ...entry(), features: { refine: "many" } }]),
      batch(ID, [{ ...entry(), routes: { "my lamp|kernel": { n: 1, ok: 1 } } }]),
      batch(ID, [{ ...entry(-1) }]),
      { ...batch(), prompt: "make me a hook" },
    ];
    for (const b of bad) expect((await call("POST", "/v1/ingest", b)).status).toBe(400);
    expect((await call("POST", "/v1/ingest", "{not json")).status).toBe(400);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
  });

  it("caps the size", async () => {
    const big = JSON.stringify(batch()) + " ".repeat(MAX_BODY);
    expect((await call("POST", "/v1/ingest", big)).status).toBe(413);
  });

  it("accepts the hourly batches of a day, replacing the day, and refuses more than INGESTS_PER_DAY", async () => {
    expect(INGESTS_PER_DAY).toBe(30);
    expect((await call("POST", "/v1/ingest", batch())).status).toBe(200);
    const again = { ...entry(), tools: {} };
    expect((await call("POST", "/v1/ingest", batch(ID, [again]))).status).toBe(200);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(1); // one row per install, day and version
    expect(JSON.parse(env.DB.raw.prepare("SELECT data FROM days").get().data).tools).toEqual({}); // replaced
    for (let i = 2; i < INGESTS_PER_DAY; i++) await call("POST", "/v1/ingest", batch());
    const dup = await call("POST", "/v1/ingest", batch(ID, [entry()]));
    expect(dup.status).toBe(409);
    expect(JSON.parse(env.DB.raw.prepare("SELECT data FROM days").get().data).tools).not.toEqual({}); // the last stored
    expect((await call("POST", "/v1/ingest", batch(ID2))).status).toBe(200);
  });

  it("does not count a refused batch as the day's batch", async () => {
    expect((await call("POST", "/v1/ingest", batch(ID, [{ ...entry(), email: "a@b.c" }]))).status).toBe(400);
    expect((await call("POST", "/v1/ingest", batch())).status).toBe(200);
  });

  it("does not count a batch it failed to store, so the app's retry is stored (S2)", async () => {
    const real = env.DB.batch;
    let broken = true;
    env.DB.batch = async (stmts) => {
      if (broken) throw new Error("D1 is down");
      return real(stmts);
    };
    expect((await call("POST", "/v1/ingest", batch())).status).toBe(500);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
    broken = false;
    expect((await call("POST", "/v1/ingest", batch())).status).toBe(200);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(1);
    expect(env.DB.raw.prepare("SELECT n FROM rate WHERE kind = 'ingest'").get().n).toBe(1); // the failed one was taken back
  });

  it("takes today so far (the hourly schedule), and refuses a later day with the reason the app tries again on (S3)", async () => {
    expect((await call("POST", "/v1/ingest", batch(ID, [entry(2), entry(0)]))).status).toBe(200);
    const r = await call("POST", "/v1/ingest", batch(ID, [entry(2), entry(-1)]));
    expect(r.status).toBe(400);
    expect(await r.json()).toMatchObject({ at: "days[1]", error: "day is not a recent finished day" });
    expect((await call("POST", "/v1/ingest", batch(ID, [entry(2)]))).status).toBe(200);
  });

  it("names the day it refuses, so the app can drop it and send the rest", async () => {
    const r = await call("POST", "/v1/ingest", batch(ID, [entry(2), { ...entry(1), app: "1.0.0 (Alice's Mac)" }]));
    expect(r.status).toBe(400);
    expect(await r.json()).toMatchObject({ at: "days[1]" });
    const s = await call("POST", "/v1/ingest", { ...batch(), crash_samples: { nope: {} } });
    expect(await s.json()).toMatchObject({ at: "crash_samples" });
    const twice = await call("POST", "/v1/ingest", batch(ID, [entry(1), entry(1)]));
    expect(twice.status).toBe(400);
    expect(await twice.json()).toMatchObject({ at: "days[1]" });
  });

  it("takes an app version only as X.Y.Z", async () => {
    for (const app of ["1.0.0-dev", "1.0", "v1.0.0", "1.0.0.0", "a".repeat(32), "1.0.0+build"]) {
      expect((await call("POST", "/v1/ingest", batch(ID, [{ ...entry(), app }]))).status, app).toBe(400);
    }
    expect((await call("POST", "/v1/ingest", batch(ID, [{ ...entry(), app: "12.3.45" }]))).status).toBe(200);
  });

  it("keeps a problem's frames as first reported", async () => {
    const sig = "25f4e79d0ecbfe83";
    const rec = (frames) => ({ kind: "exception", where: "engine", error: "KeyError", frames, dropped: 0 });
    await call("POST", "/v1/ingest", { ...batch(), crash_samples: { [sig]: rec(["form.studio:run:12"]) } });
    await call("POST", "/v1/ingest", { ...batch(ID2), crash_samples: { [sig]: rec(["form.chat:planted:1"]) } });
    expect(JSON.parse(env.DB.raw.prepare("SELECT frames FROM crash_samples").get().frames)).toEqual(["form.studio:run:12"]);
  });
});

describe("POST /v1/ping (the anonymous daily count)", () => {
  const ping = (over = {}) => ({ day: day(0), app_version: "1.0.0", os: "macos", arch: "arm64", started_ok: true, ...over });

  it("only adds to a daily counter: no row per request, no IP, no header", async () => {
    const headers = { "cf-connecting-ip": "203.0.113.9", "x-real-ip": "203.0.113.9", "user-agent": "FormStudio/1.0.0" };
    for (let i = 0; i < 3; i++) expect((await call("POST", "/v1/ping", ping(), headers)).status).toBe(204);
    expect((await call("POST", "/v1/ping", ping({ started_ok: false }), headers)).status).toBe(204);
    const rows = env.DB.raw.prepare("SELECT * FROM pings ORDER BY started_ok").all();
    expect(rows.map((r) => ({ ...r }))).toEqual([
      { day: day(0), app: "1.0.0", os: "macos", arch: "arm64", started_ok: 0, n: 1, first: 0 },
      { day: day(0), app: "1.0.0", os: "macos", arch: "arm64", started_ok: 1, n: 3, first: 0 },
    ]);
    const cols = env.DB.raw.prepare("PRAGMA table_info(pings)").all().map((c) => c.name);
    expect(cols).toEqual(["day", "app", "os", "arch", "started_ok", "n", "first"]);
    const everything = ["days", "rate", "tuning", "pings"].map((t) => JSON.stringify(env.DB.raw.prepare(`SELECT * FROM ${t}`).all())).join("");
    expect(everything).not.toContain("203.0.113.9");
    expect(everything).not.toContain("FormStudio/");
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM rate").get().n).toBe(0);
  });

  it("accepts exactly the five fields", async () => {
    const bad = [
      { ...ping(), install_id: ID },
      { ...ping(), id: "x" },
      (({ started_ok, ...p }) => p)(ping()),
      ping({ started_ok: "yes" }),
      ping({ os: "/Users/alice" }),
      ping({ app_version: "1.0.0 (Alice's Mac)" }),
      ping({ app_version: "1.0.0-dev" }),
      ping({ app_version: "x".repeat(32) }),
      ping({ day: day(5) }),
    ];
    for (const b of bad) expect((await call("POST", "/v1/ping", b)).status).toBe(400);
    expect((await call("POST", "/v1/ping", JSON.stringify(ping()) + " ".repeat(2048))).status).toBe(413);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM pings").get().n).toBe(0);
  });

  it("shows daily active installs per version and OS on the dashboard", async () => {
    await call("POST", "/v1/ping", ping());
    await call("POST", "/v1/ping", ping({ app_version: "1.0.1", os: "windows", arch: "x64", started_ok: false }));
    const s = await (await call("GET", "/v1/stats", undefined, { authorization: "Bearer owner-token-for-tests" })).json();
    expect(s.active[day(0)]).toEqual({ total: 2, failed: 1, by_version: { "1.0.0": 1, "1.0.1": 1 }, by_os: { "macos arm64": 1, "windows x64": 1 } });
  });

  it("is kept 12 months like the rest", async () => {
    env.DB.raw.prepare("INSERT INTO pings VALUES ('2025-10-01', '1.0.0', 'macos', 'arm64', 1, 5, 0)").run();
    await call("POST", "/v1/ping", ping());
    await daily(env, new Date());
    expect(env.DB.raw.prepare("SELECT day FROM pings").all().map((r) => r.day)).toEqual([day(0)]);
  });
});

describe("DELETE /v1/install/:id", () => {
  it("deletes every row of that id and nothing else", async () => {
    await call("POST", "/v1/ingest", batch(ID, [entry(1), entry(2)]));
    await call("POST", "/v1/ingest", batch(ID2));
    const r = await call("DELETE", `/v1/install/${ID}`);
    expect(r.status).toBe(200);
    expect((await r.json()).deleted).toBe(2);
    const left = env.DB.raw.prepare("SELECT install_id FROM days").all();
    expect(left.map((x) => x.install_id)).toEqual([ID2]);
    expect((await call("DELETE", "/v1/install/../../etc")).status).toBe(404);
    expect((await call("DELETE", "/v1/install/nothex")).status).toBe(400);
  });
});

describe("the daily job", () => {
  it("deletes rows older than 12 months", async () => {
    const ins = env.DB.raw.prepare("INSERT INTO days VALUES (?, ?, '1.0.0', 'macos', 'arm64', 'gpu', '{}', ?)");
    ins.run(ID, "2025-10-01", "2025-10-02");
    ins.run(ID, day(3), day(2));
    await daily(env, new Date());
    expect(env.DB.raw.prepare("SELECT day FROM days").all().map((x) => x.day)).toEqual([day(3)]);
  });

  it("signs the tuning pack exactly as the app checks it (same signature as form/modules/ed25519.py)", async () => {
    const fx = fixture("signed-pack.json");
    expect(await signPack(fx.body, fx.seed)).toBe(fx.sig);
  });

  it("builds and serves a signed pack when the key is set", async () => {
    const fx = fixture("signed-pack.json");
    env.TUNING_SIGNING_KEY = fx.seed;
    expect((await call("GET", "/v1/tuning")).status).toBe(404);
    await daily(env, new Date());
    const r = await call("GET", "/v1/tuning");
    expect(r.status).toBe(200);
    const env2 = await r.json();
    expect(await signPack(env2.body, fx.seed)).toBe(env2.sig);
    expect(JSON.parse(env2.body).schema).toBe(1);
  });
});

describe("buildTuning", () => {
  const usual = (d) => {
    d.by_size = { solids: {}, faces: { "100-999": { n: 20, fail: 0, p50: 4000, p90: 9000 }, "1k-9k": { n: 2, fail: 0, p50: 1, p90: 2 } } };
    d.routes = { "prismatic|kernel": { n: 10, ok: 9 }, "prismatic|procedural": { n: 10, ok: 5 } };
    d.refine = { parting_line: { keep: 10, undo: 7 }, fillet_tiers: { keep: 10, undo: 1 } };
    d.errors = { KernelTimeout: 10, Rare: 1 };
  };
  const rows = crowd(usual);

  it("ships only values with enough samples from enough installs over enough days", () => {
    expect(MIN_INSTALLS).toBe(20);
    const p = buildTuning(rows, "2099-01-01");
    expect(p.deadlines.faces["100-999"].p90).toBe(9000);
    expect(p.deadlines.faces["1k-9k"]).toBeUndefined();
    expect(p.routes.prismatic.route).toBe("kernel");
    expect(Object.keys(p.refine_off)).toEqual(["parting_line"]);
    expect(Object.keys(p.hints)).toEqual(["KernelTimeout"]);
    expect(buildTuning(rows.slice(0, 19), "2099-01-01").routes).toEqual({}); // 19 installs
    expect(buildTuning(crowd(usual, 24, 2), "2099-01-01").routes).toEqual({}); // two days
  });

  it("never carries an install id, a day of one install, or text", () => {
    const text = JSON.stringify(buildTuning(rows, "2099-01-01"));
    for (const r of rows) expect(text).not.toContain(r.install_id);
    for (let n = 1; n <= 3; n++) expect(text).not.toContain(day(n));
    expect(text).not.toMatch(/[/\\@]/);
  });

  it("caps any one install at a tenth of a value's samples", () => {
    expect(shareCap([10, 10, 10])).toBe(0); // three installs can never each be under a tenth
    const even = Array(20).fill(5);
    expect(shareCap(even)).toBeCloseTo(10); // a tenth of 100: no one is above it
    const skewed = [1000, ...Array(19).fill(5)];
    const c = shareCap(skewed);
    expect(c / skewed.reduce((a, w) => a + Math.min(w, c), 0)).toBeCloseTo(0.1);
    // one install with a flood of samples cannot turn a route around, or carry a value alone
    const honest = crowd((d) => { usual(d); d.routes = { "prismatic|kernel": { n: 10, ok: 9 }, "prismatic|procedural": { n: 10, ok: 5 } }; }, 20);
    const flood = crowd((d) => { usual(d); d.routes = { "prismatic|procedural": { n: 100000, ok: 100000 } }; }, 1);
    flood[0].install_id = idOf(999);
    expect(buildTuning([...honest, ...flood], "2099-01-01").routes.prismatic.route).toBe("kernel");
    const alone = crowd((d) => { usual(d); d.errors = { PlantedError: 100000 }; }, 1);
    const quiet = crowd((d) => { usual(d); d.errors = { PlantedError: 1 }; }, 21).slice(1);
    expect(buildTuning([...alone, ...quiet], "2099-01-01").hints.PlantedError).toBeUndefined(); // 2.2 capped samples
  });
});

describe("GET /v1/stats", () => {
  it("needs the owner's token", async () => {
    expect((await call("GET", "/v1/stats")).status).toBe(401);
    expect((await call("GET", "/v1/stats", undefined, { authorization: "Bearer wrong" })).status).toBe(401);
    env.STATS_TOKEN = "";
    expect((await call("GET", "/v1/stats", undefined, { authorization: "Bearer " })).status).toBe(401);
  });

  it("returns errors by version, durations by size bucket and features", async () => {
    await call("POST", "/v1/ingest", batch());
    const r = await call("GET", "/v1/stats?days=30", undefined, { authorization: "Bearer owner-token-for-tests" });
    expect(r.status).toBe(200);
    const s = await r.json();
    expect(s.installs).toBe(1);
    expect(s.errors_by_version["1.0.0"].KernelTimeout).toBe(1);
    expect(s.durations_by_size.faces["100-999"].n).toBe(1);
    expect(s.features.refine).toBe(1);
    expect(JSON.stringify(s)).not.toContain(ID);
  });
});

describe("design outcomes (E9)", () => {
  it("accepts the outcomes the app makes, and a day from before them", async () => {
    const d = entry();
    expect(Object.keys(d.tries_to_pass)).toEqual(["bracket"]);
    expect((await call("POST", "/v1/ingest", batch(ID, [d]))).status).toBe(200);
    const old = entry(2);
    for (const f of ["parts", "tries_to_pass", "edits_after", "time_to_accept", "proof", "feature_fail", "feature_retries",
      "topics", "part_routes", "picks", "undo", "exports", "physical", "agents", "cost", "tokens"]) delete old[f];
    expect(() => validateDay(old)).not.toThrow();
  });

  it("refuses anything that is not on its list", async () => {
    const planted = [
      { tries_to_pass: { "a shelf for Maya": { 1: 1 } } },
      { tries_to_pass: { bracket: { 7: 1 } } },
      { edits_after: { maya: { 1: 1 } } },
      { time_to_accept: { bracket: { "37 minutes": 1 } } },
      { proof: { "my hole": { PASS: 1, FAIL: 0, UNPROVEN: 0 } } },
      { proof: { bbox: { PASS: 1, MAYBE: 1 } } },
      { feature_fail: { fillet: { "Error: /Users/alice/x.step": 1 } } },
      { feature_fail: { "maya_fillet": { ValueError: 1 } } },
      { topics: { "bracket|My Notes": { read: 1, passed: 0, accepted: 0 } } },
      { topics: { "bracket|core|x": { read: 1 } } },
      { part_routes: { "bracket|my route": { n: 1, ok: 1 } } },
      { picks: { "concept_12_of_3": 1 } },
      { undo: { "ctrl-z": 1 } },
      { exports: { "secret.step": 1 } },
      { physical: { "fit_Maya says it wobbles": 1 } },
      { agents: { "bracket|claude|Alice's Model|high": { runs: 1, passed: 0, accepted: 0 } } },
      { agents: { "bracket|claude|claude-opus-5-5|turbo": { runs: 1, passed: 0, accepted: 0 } } },
      { cost: { bracket: { "$4.20": 1 } } },
      { tokens: { bracket: { "100k-999k": "many" } } },
      { parts: { "lamp for my kitchen": 1 } },
      { secret_field: {} },
    ];
    for (const extra of planted) {
      expect((await call("POST", "/v1/ingest", batch(ID, [{ ...entry(), ...extra }]))).status, JSON.stringify(extra)).toBe(400);
    }
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
  });

  it("shows the outcomes on the dashboard", async () => {
    await call("POST", "/v1/ingest", batch());
    const s = await (await call("GET", "/v1/stats", undefined, { authorization: "Bearer owner-token-for-tests" })).json();
    expect(s.signal.tries_to_pass.bracket["3-5"]).toBe(1);
    expect(s.signal.proof.hole_count.FAIL).toBe(1);
    expect(s.signal.feature_fail.fillet.StdFail_NotDone).toBe(1);
    expect(s.signal.exports.step).toBe(1);
  });

  it("feeds the tuning pack only with enough samples from enough installs", () => {
    const rows = crowd((d) => {
      d.topics = { "bracket|core": { read: 10, passed: 9, accepted: 8 }, "bracket|dfm": { read: 10, passed: 2, accepted: 1 }, "gear|mechanisms": { read: 2, passed: 2, accepted: 2 } };
      d.feature_fail = { fillet: { StdFail_NotDone: 10, ValueError: 1 } };
      d.part_routes = { "bracket|prismatic": { n: 10, ok: 9 }, "bracket|skin+features": { n: 10, ok: 3 } };
      d.agents = { "bracket|claude|claude-opus-5-5|high": { runs: 10, passed: 9, accepted: 8 }, "bracket|codex|gpt-5|medium": { runs: 10, passed: 5, accepted: 2 },
                   "gear|custom|other|high": { runs: 10, passed: 10, accepted: 10 } };
    });
    const p = buildTuning(rows, "2099-01-01");
    expect(p.topic_order.bracket).toEqual(["core", "dfm"]);
    expect(p.topic_order.gear).toBeUndefined();
    expect(p.feature_hints.fillet.map((h) => h.error)).toEqual(["StdFail_NotDone"]);
    expect(p.part_routes.bracket.route).toBe("prismatic");
    expect(p.model_hint.bracket).toMatchObject({ agent: "claude", model: "claude-opus-5-5", effort: "high" });
    expect(p.model_hint.gear).toBeUndefined(); // a model off the allow-list is never suggested
    const few = buildTuning(rows.slice(0, 3), "2099-01-01");
    expect([few.topic_order, few.feature_hints, few.part_routes, few.model_hint]).toEqual([{}, {}, {}, {}]);
    const text = JSON.stringify(p);
    for (const r of rows) expect(text).not.toContain(r.install_id);
  });
});

describe("validateDay", () => {
  it("knows the same fields as form/telemetry.py", () => {
    expect(Object.keys(fixture("day-from-app.json")).sort()).toEqual([...FIELDS].sort());
    expect(() => validateDay(entry())).not.toThrow();
  });
});

describe("problems and crashes (E11)", () => {
  const samples = () => fixture("crash-samples.json");
  const auth = { authorization: "Bearer owner-token-for-tests" };

  it("keeps one record per signature with no install id, and counts per version and OS", async () => {
    expect((await call("POST", "/v1/ingest", { ...batch(), crash_samples: samples() })).status).toBe(200);
    expect((await call("POST", "/v1/ingest", { ...batch(ID2), crash_samples: samples() })).status).toBe(200);
    const rows = env.DB.raw.prepare("SELECT * FROM crash_samples ORDER BY sig").all();
    expect(rows).toHaveLength(2);
    const cols = env.DB.raw.prepare("PRAGMA table_info(crash_samples)").all().map((c) => c.name);
    expect(cols.join(" ")).not.toMatch(/install|ip|addr|agent|email|name|path|message/);
    expect(JSON.stringify(rows)).not.toContain(ID);
    const s = await (await call("GET", "/v1/stats", undefined, auth)).json();
    const [sig, top] = Object.entries(s.crashes)[0];
    expect(sig).toMatch(/^[0-9a-f]{16}$/);
    expect(top).toMatchObject({ kind: "exception", n: 4, installs: 2, first_version: "1.0.0", last_version: "1.0.0",
      where: "engine", error: "KeyError", dropped: 9 });
    expect(top.days[day(1)]).toBe(4);
    expect(top.by_os["macos arm64"]).toBe(4);
    expect(top.frames[0]).toBe("form.studio:Studio.commit:812");
    expect(Object.values(s.crashes)[1]).toMatchObject({ kind: "kernel_timeout", n: 2, error: "KernelTimeout" });
    expect(s.sessions["1.0.0"]).toEqual({ n: 2, crashed: 0 });
    expect(JSON.stringify(s)).not.toContain(ID);
  });

  it("refuses messages, paths, other code's frames and unknown kinds", async () => {
    const sig = Object.keys(samples())[0];
    const good = samples()[sig];
    const planted = [
      { [sig]: { ...good, message: "KeyError: '/Users/alice/secret.step'" } },
      { [sig]: { ...good, error: "No such file: secret.step" } },
      { [sig]: { ...good, frames: ["/Users/alice/form/x.py:run:3"] } },
      { [sig]: { ...good, frames: ["numpy.core:sum:12"] } },
      { [sig]: { ...good, frames: ["form.studio:Studio.commit:812 alice"] } },
      { [sig]: { ...good, kind: "panic" } },
      { [sig]: { ...good, where: "alice-laptop" } },
      { [sig]: { ...good, dropped: -1 } },
      { "not-a-signature": good },
      { [sig]: { ...good, locals: { password: "hunter2" } } },
    ];
    for (const crash_samples of planted) {
      expect((await call("POST", "/v1/ingest", { ...batch(), crash_samples })).status, JSON.stringify(crash_samples)).toBe(400);
    }
    const days = [
      { crashes: { "exception|nothex": 1 } },
      { crashes: { "panic|0123456789abcdef": 1 } },
      { crashes: { "exception|0123456789abcdef": "many" } },
    ];
    for (const extra of days) expect((await call("POST", "/v1/ingest", batch(ID, [{ ...entry(), ...extra }]))).status).toBe(400);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM crash_samples").get().n).toBe(0);
  });

  it("forgets a record a year after it was last reported", async () => {
    env.DB.raw.prepare("INSERT INTO crash_samples VALUES ('0123456789abcdef', 'native', 'app', 'SIGSEGV', '[]', 0, '1.0.0', '2025-01-01', '2025-01-01')").run();
    await daily(env, new Date());
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM crash_samples").get().n).toBe(0);
  });
});

describe("how the app is used and the two questions (E12, E16)", () => {
  const auth = { authorization: "Bearer owner-token-for-tests" };

  it("accepts what the app makes and shows it on the dashboard", async () => {
    await call("POST", "/v1/ingest", batch());
    const s = await (await call("GET", "/v1/stats", undefined, auth)).json();
    expect(s.app_use.screens.work["5-30m"]).toBe(1);
    expect(s.app_use.settings_changed["refine.enabled"].false).toBe(1);
    expect(s.app_use.frames.work.p95["33-50ms"]).toBe(1);
    expect(s.hardware.gpu.apple).toBe(1);
    expect(s.hardware.classes["apple|32-64g"]).toBe(1);
    expect(s.app_use.mcp_clients.claude_code).toBe(1);
    expect(s.heard_from.github).toBe(1);
    expect(s.nps).toMatchObject({ "0-6": 0, "7-8": 0, "9-10": 1, answered: 1, score: 100 });
    // the shapes the dashboard reads (README, "Fields the dashboard reads")
    expect(s.usage).toMatchObject({
      screens: { home: 1, work: 2 }, screen_time: { work: { "5-30m": 1, "10-60s": 1 } }, session_length: { "30-60m": 1 },
      discovery: { render: 1 }, settings: { "refine.enabled": 1, "network.proxy": 1 }, first_run: { first_design: 1 },
      slicers: { orca: 1 }, printers: { bambu_x1: 1 }, mcp_clients: { claude_code: 1 }, languages: { en: 1 },
      hardware: { "apple|32-64g": 1 }, frame_ms: { "apple|32-64g": { "33-50ms": 1 } }, memory_mb: { "apple|32-64g": { "1-2g": 1 } },
      heard_about: { github: 1 },
    });
    expect(s.sessions).toEqual({ "1.0.0": { n: 1, crashed: 0 } });
  });

  it("refuses anything off the lists", async () => {
    const planted = [
      { screens: { "my secret screen": { "0-10s": 1 } } },
      { screens: { home: { "37s": 1 } } },
      { panels: { "/Users/alice": 1 } },
      { funnel: { "made a hook for Maya": 1 } },
      { discovered: { telepathy: 1 } },
      { settings_changed: { "network.proxy": { "http://alice:pw@proxy": 1 } } },
      { settings_changed: { "data.dir": { "/Users/alice/FORM": 1 } } },
      { settings_changed: { "secret.key": { changed: 1 } } },
      JSON.parse(`{"settings_changed": {"__proto__": {"changed": 1}}}`),
      { start: { start: { "1234ms": 1 } } },
      { frames: { work: { p99: { "0-8ms": 1 } } } },
      { memory: { "1.5g": 1 } },
      { hardware: { cores: "12", ram: "32-64g", gpu: "apple" } },
      { hardware: { cores: "9-16", ram: "32-64g", gpu: "Apple M3 Max" } },
      { hardware: { cores: "9-16", hostname: "alice-mbp" } },
      { lang: { "en-GB": 1 } },
      { lang: { english: 1 } },
      { printers: { "Alice's X1C": 1 } },
      { slicers: { "OrcaSlicer 2.3": 1 } },
      { mcp_clients: { "alice-agent": 1 } },
      { modules: { "slicer.orca": { ok: 1 } } },
      { modules: { "my.module": { done: 1 } } },
      { heard_from: { "my friend Maya": 1 } },
      { heard_from: { github: 1, reddit: 1 } },
      { nps: { 9: 1 } },
      { nps: { "9-10": "great" } },
    ];
    for (const extra of planted) {
      expect((await call("POST", "/v1/ingest", batch(ID, [{ ...entry(), ...extra }]))).status, JSON.stringify(extra)).toBe(400);
    }
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
  });

  it("accepts a day from a copy that does not send these fields", () => {
    const old = entry(2);
    for (const f of [...APP_FIELDS, ...FEEDBACK_FIELDS, ...CRASH_FIELDS]) delete old[f];
    expect(() => validateDay(old)).not.toThrow();
  });

  it("learns default performance per hardware class only with enough samples from enough installs", () => {
    const rows = crowd((d) => {
      d.hardware = { cores: "3-4", ram: "4-8g", gpu: "intel" };
      d.frames = { work: { p50: { "16-33ms": 10 }, p95: { "50-100ms": 8, "16-33ms": 2 } } };
    });
    const p = buildTuning(rows, "2099-01-01");
    expect(p.perf["intel|4-8g"]).toMatchObject({ simple_animation: true, n: 240 });
    expect(buildTuning(rows.slice(0, 3), "2099-01-01").perf).toEqual({});
  });
});

describe("the anonymous count's first day (funnel: first launches)", () => {
  const ping = (over = {}) => ({ day: day(0), app_version: "1.0.0", os: "macos", arch: "arm64", started_ok: true, ...over });
  const auth = { authorization: "Bearer owner-token-for-tests" };

  it("adds first launches to a counter, never an id; an older copy without the flag still counts", async () => {
    expect((await call("POST", "/v1/ping", ping({ first_day: true }))).status).toBe(204);
    expect((await call("POST", "/v1/ping", ping({ first_day: false }))).status).toBe(204);
    expect((await call("POST", "/v1/ping", ping())).status).toBe(204);
    expect((await call("POST", "/v1/ping", ping({ first_day: "yes" }))).status).toBe(400);
    expect((await call("POST", "/v1/ping", ping({ first_day: 1 }))).status).toBe(400);
    expect(env.DB.raw.prepare("SELECT n, first FROM pings").all().map((r) => ({ ...r }))).toEqual([{ n: 3, first: 1 }]);
    const g = await (await call("GET", "/v1/stats/growth", undefined, auth)).json();
    expect(g.funnel.first_launches).toBe(1);
  });
});

describe("test and development copies, refusals (after 1.1.0)", () => {
  const owner = { authorization: "Bearer owner-token-for-tests" };

  it("refuses a day that names a test's own agent", async () => {
    for (const agent of SYNTHETIC_AGENTS) {
      const d = { ...entry(), agents: { [`bracket|${agent}|claude-opus-5-5|high`]: { runs: 15, passed: 0, accepted: 0 } } };
      const r = await call("POST", "/v1/ingest", batch(ID, [d]));
      expect(r.status, agent).toBe(400);
      expect((await r.json()).at).toBe("days[0]");
    }
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
  });

  it("leaves out, when read, every row of an install stored before that check, and says how many", async () => {
    await call("POST", "/v1/ingest", batch(ID));                       // a real install
    const fake = { ...entry(), agents: { "bracket|fake|default|default": { runs: 15, passed: 0, accepted: 0 },
                                         "bracket|codex|default|default": { runs: 3, passed: 0, accepted: 0 } } };
    const other = { ...entry(2) };
    // rows as an older Worker stored them (no check then): written straight into the table
    for (const d of [fake, other]) {
      env.DB.raw.prepare("INSERT INTO days (install_id, day, app, os, arch, renderer, data, received) VALUES (?, ?, ?, ?, ?, ?, ?, ?)").run(ID2, d.day, d.app, d.os, d.arch, d.renderer, JSON.stringify(d), d.day);
    }
    const rows = [{ install_id: ID, day: entry().day, app: "1.0.0", d: entry() }, { install_id: ID2, day: fake.day, app: "1.0.0", d: fake },
                  { install_id: ID2, day: other.day, app: "1.0.0", d: other }];
    expect([...syntheticInstalls(rows)]).toEqual([ID2]);
    const kept = realRows(rows);
    expect(kept.map((r) => r.install_id)).toEqual([ID]);
    expect(kept.excluded).toEqual({ installs: 1, rows: 2 });
    const s = await (await call("GET", "/v1/stats", undefined, owner)).json();
    expect(s.installs).toBe(1);
    expect(s.excluded).toEqual({ installs: 1, rows: 2 });
    expect(Object.keys(s.signal.agents).some((k) => k.includes("|fake|"))).toBe(false);
    expect(Object.keys(s.signal.agents).some((k) => k.includes("|codex|"))).toBe(false);
    // nothing stored was deleted
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days WHERE install_id = ?").get(ID2).n).toBe(2);
  });

  it("takes refusals apart from failures, and a day from before them", async () => {
    const d = entry();
    expect(d.tools.create_design.refused).toBe(1);
    expect((await call("POST", "/v1/ingest", batch(ID, [d]))).status).toBe(200);
    const s = await (await call("GET", "/v1/stats", undefined, owner)).json();
    expect(s.tools.create_design.fail).toBe(1);
    expect(s.tools.create_design.refused).toBe(1);
    const old = entry(2);
    for (const t of Object.values(old.tools)) delete t.refused;
    expect(() => validateDay(old)).not.toThrow();
    const bad = entry(3);
    bad.tools.create_design.refused = "two";
    expect(() => validateDay(bad)).toThrow();
  });
});

describe("in-app updates (form/usage_app.py event update)", () => {
  const KEY = "apply|installer|1.1.0|1.2.0";
  const withUpdates = (updates, n = 1) => ({ ...entry(n), updates });
  const auth = { authorization: "Bearer owner-token-for-tests" };

  it("accepts the outcomes, exit codes, tool servers and steps the app sends", async () => {
    expect(fixture("day-from-app.json").updates.codes[KEY]).toEqual({ 5: 1 });
    const ok = { results: { [KEY]: { failed: 1, ok: 2 }, "rollback|swap|1.2.0|1.1.0": { restored: 1 } },
      codes: { [KEY]: { 5: 1, "-1073741819": 1, 3221225477: 1 } }, tool_servers: { [KEY]: { "2-3": 1 } },
      steps: { "1.2.0": { offered: 3, downloaded: 2, started: 2 } } };
    expect(() => validateDay(withUpdates(ok))).not.toThrow();
    expect(() => validateDay(withUpdates({}))).not.toThrow();
    expect((await call("POST", "/v1/ingest", batch(ID, [withUpdates(ok)]))).status).toBe(200);
  });

  it("refuses anything off the lists, a version that is not X.Y.Z, a code out of range and free text", async () => {
    const bad = [
      { results: { [KEY]: { exploded: 1 } } },                                   // an outcome not on the list
      { results: { "apply|msi|1.1.0|1.2.0": { ok: 1 } } },                      // a mode not on the list
      { results: { "upgrade|swap|1.1.0|1.2.0": { ok: 1 } } },                   // an action not on the list
      { results: { "apply|swap|1.1.0|1.2.0-dev": { ok: 1 } } },                 // a version with a suffix
      { results: { "apply|swap|1.1.0|C:/Users/alice/FORM": { ok: 1 } } },       // a path
      { results: { "apply|swap|1.1.0": { ok: 1 } } },                           // a key too short
      { results: { [KEY]: { ok: -1 } } },                                       // not a count
      { results: { [KEY]: { ok: 1.5 } } },
      { codes: { [KEY]: { 4294967296: 1 } } },                                  // above an unsigned 32-bit code
      { codes: { [KEY]: { "-2147483649": 1 } } },                               // below a signed one
      { codes: { [KEY]: { "05": 1 } } },                                        // not a plain integer
      { codes: { [KEY]: { "five": 1 } } },
      { tool_servers: { [KEY]: { 7: 1 } } },                                    // a count, not its bucket
      { steps: { "1.2.0": { installed: 1 } } },                                 // a step not on the list
      { steps: { latest: { offered: 1 } } },
      { results: {}, log: { [KEY]: 1 } },                                       // a field that is not known
      "failed",
    ];
    for (const u of bad) {
      expect(() => validateDay(withUpdates(u)), JSON.stringify(u)).toThrow();
      expect((await call("POST", "/v1/ingest", batch(ID, [withUpdates(u)]))).status, JSON.stringify(u)).toBe(400);
    }
    expect(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM days").get().n).toBe(0);
  });

  it("sums success per system and per version, keeps the failures' codes, and builds the funnel", async () => {
    const day = (os, arch, results, codes = {}, steps = {}, n = 1) => ({ day: `D${n}`, d: { ...entry(n), os, arch, updates: { results, codes, tool_servers: {}, steps } } });
    const rows = [
      day("windows", "x64", { [KEY]: { failed: 3, ok: 1 } }, { [KEY]: { 5: 3 } }, { "1.2.0": { offered: 4, downloaded: 4, started: 4 } }),
      day("macos", "arm64", { "apply|swap|1.1.0|1.2.0": { ok: 9 } }, {}, { "1.2.0": { offered: 10, downloaded: 9, started: 9 } }, 2),
      day("linux", "x64", { "rollback|swap|1.2.0|1.1.0": { ok: 1 } }),
    ];
    const u = updateStats(rows);
    expect(u.by_platform["windows x64"]).toEqual({ total: 4, failed: 3, ok: 1 });
    expect(u.by_platform["macos arm64"]).toEqual({ total: 9, ok: 9 });
    expect(u.by_platform["linux x64"]).toBeUndefined();          // a rollback is counted apart
    expect(u.rollbacks).toEqual({ ok: 1, total: 1 });
    expect(u.by_path["1.1.0|1.2.0"].total).toBe(13);
    expect(u.by_path["1.1.0|1.2.0"].modes).toEqual({ installer: 4, swap: 9 });
    expect(u.by_path["1.1.0|1.2.0"].platforms["windows x64"]).toEqual({ ok: 1, total: 4 });
    expect(u.codes).toEqual({ "windows x64": { 5: 3 } });
    expect(u.funnel["1.2.0"]).toEqual({ offered: 14, downloaded: 13, started: 13, ok: 10, not_ok: 3 });
    expect(u.by_day.D1["windows x64"]).toEqual({ ok: 1, total: 4 });

    expect((await call("POST", "/v1/ingest", batch(ID, [withUpdates(fixture("day-from-app.json").updates)]))).status).toBe(200);
    const st = await (await call("GET", "/v1/stats?days=30", undefined, auth)).json();
    expect(st.updates.by_platform["macos arm64"]).toEqual({ total: 1, failed: 1 });
    expect(st.updates.codes["macos arm64"]).toEqual({ 5: 1 });
    expect(st.updates.funnel["1.2.0"]).toMatchObject({ offered: 1, downloaded: 1, started: 1, not_ok: 1 });
  });
});
