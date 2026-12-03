// The sending schedule (form/stats_schedule.py): the owner sets it with the token, the Worker signs it with the tuning
// key, and the app reads it at GET /v1/schedule. The fixture is signed by form/modules/ed25519.py: Ed25519 is
// deterministic, so the Worker must sign the same body to the same bytes (tests/test_stats_schedule.py reads it too).
import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it } from "vitest";
import worker, { DEFAULT_SCHEDULE, packSignature, scheduleBody, signPack, validateSchedule } from "../src/index.js";
import { makeD1 } from "./d1.js";

const fixture = (name) => JSON.parse(readFileSync(new URL(`./fixtures/${name}`, import.meta.url), "utf8"));
const PACK = fixture("signed-pack.json");
const SCHED = fixture("signed-schedule.json");
const TOKEN = { authorization: "Bearer owner-token-for-tests" };
let env;
const call = (method, path, body, headers = {}) =>
  worker.fetch(new Request(`https://form-telemetry.example.workers.dev${path}`, {
    method, headers: { "content-type": "application/json", ...headers }, body: body === undefined ? undefined : JSON.stringify(body),
  }), env);

beforeEach(() => {
  env = { DB: makeD1(), STATS_TOKEN: "owner-token-for-tests", TUNING_SIGNING_KEY: PACK.seed };
});

describe("the sending schedule", () => {
  it("signs exactly as the app's Ed25519 does", async () => {
    expect(await signPack(SCHED.body, PACK.seed)).toBe(SCHED.sig);
    expect(JSON.parse(SCHED.body).categories).toEqual(SCHED.categories);
  });

  it("serves the defaults, signed, before the owner sets one; nothing without a key", async () => {
    const r = await call("GET", "/v1/schedule");
    expect(r.status).toBe(200);
    const { body, sig } = await r.json();
    expect(JSON.parse(body)).toMatchObject({ schema: 1, kind: "form-schedule", categories: DEFAULT_SCHEDULE });
    expect((await packSignature(body, sig, PACK.seed)).status).toBe("verified");
    expect(DEFAULT_SCHEDULE.design_use).toBe("hourly");
    delete env.TUNING_SIGNING_KEY;
    expect((await call("GET", "/v1/schedule")).status).toBe(404);
  });

  it("only the owner sets it; it is checked, signed, kept and served", async () => {
    const want = { count: "off", design_use: "daily", app_use: "hourly", problems: "off" };
    expect((await call("POST", "/v1/stats/schedule", { categories: want })).status).toBe(401);
    expect((await call("GET", "/v1/stats/schedule")).status).toBe(401);
    for (const bad of [{ categories: { count: "hourly" } }, { categories: { made_up: "off" } }, { categories: { app_use: "weekly" } },
      { categories: want, extra: 1 }, { categories: "off" }]) {
      expect((await call("POST", "/v1/stats/schedule", bad, TOKEN)).status, JSON.stringify(bad)).toBe(400);
    }
    const r = await call("POST", "/v1/stats/schedule", { categories: want }, TOKEN);
    expect(r.status).toBe(200);
    expect(await r.json()).toMatchObject({ categories: want, set: true, signing: true });
    const { body, sig } = await (await call("GET", "/v1/schedule")).json();
    expect(JSON.parse(body).categories).toEqual(want);
    expect(JSON.parse(body).issued).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$/);
    expect((await packSignature(body, sig, PACK.seed)).status).toBe("verified");
    expect((await (await call("GET", "/v1/stats/schedule", undefined, TOKEN)).json()).categories).toEqual(want);
  });

  it("a partial schedule is filled with the defaults; a missing key refuses to save", async () => {
    expect(validateSchedule({ app_use: "off" })).toEqual({ ...DEFAULT_SCHEDULE, app_use: "off" });
    expect(JSON.parse(scheduleBody({}, "2026-12-03T00:00:00.000Z")).kind).toBe("form-schedule");
    delete env.TUNING_SIGNING_KEY;
    expect((await call("POST", "/v1/stats/schedule", { categories: {} }, TOKEN)).status).toBe(503);
  });
});
