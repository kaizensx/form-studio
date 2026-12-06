// Form Studio's usage statistics service: a Cloudflare Worker with a D1 database in the EU jurisdiction.
//
//   POST   /v1/ping            the anonymous daily count (form/ping.py): adds one to a counter; no row per request
//   POST   /v1/ingest          a batch of day summaries, today so far included (form/telemetry.py); the schema is checked, the size capped
//   DELETE /v1/install/:id     every row of one install id ("Delete my data" in the app)
//   GET    /v1/tuning          the signed community tuning pack (form/tuning.py); anyone may read it
//   GET    /v1/schedule        the signed sending schedule (form/stats_schedule.py): hourly, daily or off per kind
//   GET    /v1/stats           the owner's dashboard data; needs `Authorization: Bearer <STATS_TOKEN>`
//                              (crash and problem reports arrive in the daily batch: day field `crashes`, batch field
//                              `crash_samples`, one record per signature, kept in table crash_samples)
//   GET    /v1/stats/algorithm every tuning pack built, what fed it and what it changed; the same bearer token
//   GET    /v1/stats/growth    active, new and retained installs, the funnel, adoption, quality per version; same token
//   GET    /v1/stats/marketing the daily marketing snapshots (GitHub, site, Discord, sponsors); same token
//   GET    /v1/stats/live      today so far (UTC): installs counted, new installs, versions, systems; same token
//   GET    /v1/stats/github    stars, forks, watchers, issues, latest releases' downloads; cached 5 min; same token
//   GET/POST /v1/stats/schedule the Sending page: read, or set and sign, the sending schedule; same token
//   POST   /v1/marketing       one day's marketing snapshot from the collection workflow (upserts the day); same token
//   GET    /dashboard[/...]    the owner's dashboard pages (static files in dashboard/, no data); data only via /v1/stats*
//   cron (daily)               deletes rows older than 12 months, then builds and signs the tuning pack
//
// Privacy rules this file keeps (docs/PRIVACY.md): the client's IP address is never read, stored or logged (no
// header is read but Authorization and Content-Length, and nothing is ever written to the console); only the fields
// in FIELDS are accepted, each an identifier or a number; a row is keyed by a random install id, never by anything
// about the person. Secrets: STATS_TOKEN (dashboard), TUNING_SIGNING_KEY (Ed25519 seed, 64 hex). wrangler.toml holds
// none.

import LISTS from "./lists.json" with { type: "json" }; // the attribute lets plain Node (npm run dashboard) load it too

export const SCHEMA = 1;
export const MAX_BODY = 64 * 1024;
export const MAX_DAYS = 14;
export const MAX_AGE_DAYS = 35;
export const RETENTION_MONTHS = 12;
// per install id and UTC day: a copy on the hourly schedule sends today so far each hour (replacing the day's row) and
// the finished days; more than this is refused as a duplicate (409)
export const INGESTS_PER_DAY = 30;
export const DELETES_PER_DAY = 10; // per install id
export const MIN_SAMPLES = 50; // a tuning value needs this many samples behind it
export const MIN_INSTALLS = 20; // ... from at least this many installs
export const MIN_DAYS = 3; // ... over at least this many distinct days
export const MAX_SHARE = 0.1; // ... and no install counts for more than this share of its samples
export const PING_FIELDS = ["day", "app_version", "os", "arch", "started_ok", "first_day"];
const PING_REQUIRED = ["day", "app_version", "os", "arch", "started_ok"]; // first_day: optional (older copies)
export const MAX_PING = 1024;
export const BASE_FIELDS = ["day", "app", "os", "arch", "renderer", "tools", "errors", "sizes", "by_size", "features", "routes", "refine"];
// design outcomes (E9): optional, so a copy from before them still sends a valid day; the same lists as form/usage_signal.py
export const SIGNAL_FIELDS = ["parts", "tries_to_pass", "edits_after", "time_to_accept", "proof", "feature_fail", "feature_retries", "topics", "part_routes", "picks", "undo", "exports", "physical", "agents", "cost", "tokens"];
// how the app is used (E12), the two optional answers (E16) and problem counts (E11): optional, so an older copy
// still sends a valid day; every key and bucket comes from LISTS (lists.json, written from form/usage_app.py)
export const APP_FIELDS = ["screens", "panels", "session_length", "sessions", "funnel", "discovered", "settings_changed", "start", "frames", "memory", "hardware", "lang", "printers", "slicers", "mcp_clients", "modules", "updates"];
export const FEEDBACK_FIELDS = ["heard_from", "nps"];
export const CRASH_FIELDS = ["crashes"];
export const FIELDS = [...BASE_FIELDS, ...SIGNAL_FIELDS, ...APP_FIELDS, ...FEEDBACK_FIELDS, ...CRASH_FIELDS];
export const MAX_SAMPLES = 40;
export const MAX_FRAMES = 24;
export { LISTS };
export const PART_KINDS = ["bracket", "enclosure", "gear", "mechanism", "organic", "adapter", "holder", "fastener", "assembly", "game_asset", "mesh_to_cad", "other"];
export const FEATURE_KINDS = ["fillet", "chamfer", "shell", "loft", "sweep", "boolean", "pattern", "thread", "text", "hole", "extrude", "cut", "revolve", "mirror", "draft", "rib", "split", "thicken", "texture", "lattice", "sketch", "other"];
export const EXPORT_FORMATS = ["step", "stl", "3mf", "obj", "glb", "gltf", "usdz", "dxf", "svg", "pdf", "png", "fcstd", "urdf", "mjcf", "gcode", "zip", "formstudio", "md", "json", "csv", "other"];
export const EFFORTS = ["low", "medium", "high", "xhigh", "max", "default"];
export const REQ_KINDS = ["bbox", "extent", "volume", "part_count", "face_count", "hole_count", "cylinder", "bolt_circle", "pattern", "hole_rect", "min_wall", "thread"];
export const PHYSICAL = {"fit": ["too_tight", "good", "too_loose", "other"], "machined": ["good", "gouged", "collision", "chatter", "other"], "widths": ["recorded", "other"], "test": ["pass", "fail", "recorded", "other"], "print": ["good", "failed", "recorded", "other"]};
const B_TRIES = ["1", "2", "3-5", "6-10", "11+"];
const B_EDITS = ["1", "2-3", "4-10", "11+"];
const B_RETRIES = ["1", "2", "3-5", "6+"];
const B_MINUTES = ["0-1m", "1-5m", "5-15m", "15-60m", "1-4h", "4-24h", "1d+"];
const B_CENTS = ["0-9c", "10-49c", "50-199c", "200-999c", "1000c+"];
const B_TOKENS = ["0-9k", "10k-99k", "100k-999k", "1m+"];
// the same grammar as form/telemetry.py: names from Form Studio's code, exception class names, fixed lists
const IDENT = /^[a-z][a-z0-9_]{0,47}$/;
const TOOL = /^((build|export):)?[a-z][a-z0-9_]{0,47}$/;
const ERROR = /^[A-Z][A-Za-z0-9_]{0,47}$/;
const BRIEFS = ["prismatic", "revolve", "skin+features", "mechanism"];
const ROUTES = ["kernel", "subd_cage", "sculpt_recon", "procedural"];
const BUCKET = /^[0-9a-z+-]{1,12}$/;
const APP = /^\d{1,4}\.\d{1,4}\.\d{1,6}$/; // an app version is plain X.Y.Z (form/telemetry.py VERSION_RE)
const ID = /^[0-9a-f]{32}$/;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const OS = ["macos", "windows", "linux", "other"];
const ARCH = ["arm64", "x64", "other"];
const RENDERER = ["gpu", "software", "unknown"];
const MAX_KEYS = 120;

const json = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
const fail = (status, error, at) => json(at ? { error, at } : { error }, status);

// ---- validation -------------------------------------------------------------------------------------------------------

class Invalid extends Error {
  constructor(message, at = "") {
    super(message);
    this.at = at; // the part of a batch that was refused: "days[3]", "crash_samples" (the app drops it and sends the rest)
  }
}

function isCount(v) {
  return Number.isInteger(v) && v >= 0 && v < 1e9;
}

function obj(v, where) {
  if (!v || typeof v !== "object" || Array.isArray(v)) throw new Invalid(`${where} is not an object`);
  if (Object.keys(v).length > MAX_KEYS) throw new Invalid(`${where} has too many keys`);
  return v;
}

function keysOnly(v, allowed, where) {
  for (const k of Object.keys(v)) if (!allowed.includes(k)) throw new Invalid(`${where}.${k} is not a known field`);
}

function counts(v, where, keyRe = IDENT) {
  for (const [k, n] of Object.entries(obj(v, where))) {
    if (!keyRe.test(k)) throw new Invalid(`${where} has a key that is not an identifier`);
    if (!isCount(n)) throw new Invalid(`${where}.${k} is not a count`);
  }
}

function timings(v, where, keyRe, fields, optional = []) {
  for (const [k, t] of Object.entries(obj(v, where))) {
    if (!keyRe.test(k)) throw new Invalid(`${where} has a key that is not an identifier`);
    obj(t, `${where}.${k}`);
    keysOnly(t, [...fields, ...optional], `${where}.${k}`);
    for (const f of fields) if (!isCount(t[f])) throw new Invalid(`${where}.${k}.${f} is not a count`);
    for (const f of optional) if (f in t && !isCount(t[f])) throw new Invalid(`${where}.${k}.${f} is not a count`);
  }
}

function utcDay(d = new Date()) {
  return d.toISOString().slice(0, 10);
}

function addDays(day, n) {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return utcDay(d);
}

/** Throws Invalid unless the day entry is exactly what form/telemetry.py makes. */
export function validateDay(d, today = utcDay()) {
  obj(d, "day entry");
  keysOnly(d, FIELDS, "day entry");
  for (const f of BASE_FIELDS) if (!(f in d)) throw new Invalid(`day entry has no ${f}`);
  // a finished day, or today so far (from 1.0.1, for the kinds the schedule sends hourly; replaced until the day is done)
  if (!DAY.test(d.day) || d.day > today || d.day < addDays(today, -MAX_AGE_DAYS)) throw new Invalid("day is not a recent finished day");
  if (typeof d.app !== "string" || !APP.test(d.app)) throw new Invalid("app is not a version");
  if (!OS.includes(d.os) || !ARCH.includes(d.arch) || !RENDERER.includes(d.renderer)) throw new Invalid("os, arch or renderer is not known");
  // refused (after 1.1.0): calls answered with a refusal naming what to change; "fail" then counts real failures only
  timings(d.tools, "tools", TOOL, ["n", "fail", "p50", "p90", "p99"], ["refused"]);
  counts(d.errors, "errors", ERROR);
  obj(d.sizes, "sizes");
  keysOnly(d.sizes, ["solids", "faces"], "sizes");
  for (const dim of ["solids", "faces"]) counts(d.sizes[dim] ?? {}, `sizes.${dim}`, BUCKET);
  obj(d.by_size, "by_size");
  keysOnly(d.by_size, ["solids", "faces"], "by_size");
  for (const dim of ["solids", "faces"]) timings(d.by_size[dim] ?? {}, `by_size.${dim}`, BUCKET, ["n", "fail", "p50", "p90"]);
  counts(d.features, "features");
  for (const [k, r] of Object.entries(obj(d.routes, "routes"))) {
    const [brief, route, more] = k.split("|");
    if (more !== undefined || !BRIEFS.includes(brief) || !ROUTES.includes(route)) throw new Invalid("routes has a key that is not brief|route");
    obj(r, "routes entry");
    keysOnly(r, ["n", "ok"], "routes entry");
    if (!isCount(r.n) || !isCount(r.ok)) throw new Invalid("routes entry is not counts");
  }
  for (const [k, r] of Object.entries(obj(d.refine, "refine"))) {
    if (!IDENT.test(k)) throw new Invalid("refine has a key that is not an identifier");
    obj(r, "refine entry");
    keysOnly(r, ["keep", "undo"], "refine entry");
    if (!isCount(r.keep) || !isCount(r.undo)) throw new Invalid("refine entry is not counts");
  }
  validateSignal(d);
  validateApp(d);
  return d;
}

const inList = (list) => (k) => list.includes(k);
// model ids of known families only (form/usage_signal.py MODEL_PATTERN, via lists.json); the app sends any other as "other"
const MODEL = new RegExp(LISTS.model_pattern);
const AGENT = /^[a-z][a-z0-9_-]{0,31}$/;
const TOPIC = /^[a-z][a-z0-9_-]{0,47}$/;
const PHYS = (k) => {
  const i = k.indexOf("_");
  const [kind, res] = [k.slice(0, i), k.slice(i + 1)];
  return kind === "other" ? res === "recorded" : (PHYSICAL[kind] || []).includes(res);
};
const pair = (a, b) => (k) => {
  const p = k.split("|");
  return p.length === 2 && a(p[0]) && b(p[1]);
};
// agents only tests and journeys use (form/usage_signal.py SYNTHETIC_AGENTS): a day that names one is refused, and
// rows stored before this check are left out when read (realRows)
export const SYNTHETIC_AGENTS = ["fake", "test", "uitest", "mock", "dummy"];
const AGENT_KEY = (k) => {
  const p = k.split("|");
  return p.length === 4 && PART_KINDS.includes(p[0]) && AGENT.test(p[1]) && !SYNTHETIC_AGENTS.includes(p[1]) && MODEL.test(p[2]) && EFFORTS.includes(p[3]);
};
const PICK = (k) => k === "switch" || /^concept_[1-9]_of_[1-9]$/.test(k);

// a map whose keys pass `key` and whose values are counts, or maps passing `inner`, or {fields} of counts
function mapOf(v, where, key, inner) {
  for (const [k, x] of Object.entries(obj(v, where))) {
    if (!key(k)) throw new Invalid(`${where} has a key that is not on its list`);
    if (typeof inner === "function") inner(x, `${where}.${k}`);
    else if (Array.isArray(inner)) {
      obj(x, `${where}.${k}`);
      keysOnly(x, inner, `${where}.${k}`);
      for (const f of inner) if (!isCount(x[f] ?? 0)) throw new Invalid(`${where}.${k}.${f} is not a count`);
    } else if (!isCount(x)) throw new Invalid(`${where}.${k} is not a count`);
  }
}
const countsBy = (key) => (x, w) => mapOf(x, w, key);

const SIGNAL = {
  parts: (v) => mapOf(v, "parts", inList(PART_KINDS)),
  tries_to_pass: (v) => mapOf(v, "tries_to_pass", inList(PART_KINDS), countsBy(inList(B_TRIES))),
  edits_after: (v) => mapOf(v, "edits_after", inList(["person", "agent"]), countsBy(inList(B_EDITS))),
  time_to_accept: (v) => mapOf(v, "time_to_accept", inList(PART_KINDS), countsBy(inList(B_MINUTES))),
  proof: (v) => mapOf(v, "proof", inList(REQ_KINDS), ["PASS", "FAIL", "UNPROVEN"]),
  feature_fail: (v) => mapOf(v, "feature_fail", inList(FEATURE_KINDS), countsBy((k) => ERROR.test(k))),
  feature_retries: (v) => mapOf(v, "feature_retries", inList(FEATURE_KINDS), countsBy(inList(B_RETRIES))),
  topics: (v) => mapOf(v, "topics", pair(inList(PART_KINDS), (t) => TOPIC.test(t)), ["read", "passed", "accepted"]),
  part_routes: (v) => mapOf(v, "part_routes", pair(inList(PART_KINDS), inList([...BRIEFS, ...ROUTES])), ["n", "ok"]),
  picks: (v) => mapOf(v, "picks", PICK),
  undo: (v) => mapOf(v, "undo", inList(["refine", "revision"])),
  exports: (v) => mapOf(v, "exports", inList(EXPORT_FORMATS)),
  physical: (v) => mapOf(v, "physical", PHYS),
  agents: (v) => mapOf(v, "agents", AGENT_KEY, ["runs", "passed", "accepted"]),
  cost: (v) => mapOf(v, "cost", inList(PART_KINDS), countsBy(inList(B_CENTS))),
  tokens: (v) => mapOf(v, "tokens", inList(PART_KINDS), countsBy(inList(B_TOKENS))),
};

/** Throws Invalid unless every design-outcome field is counts over its fixed lists. */
export function validateSignal(d) {
  for (const f of SIGNAL_FIELDS) if (f in d) SIGNAL[f](d[f]);
}

// ---- how the app is used, the answers, problems (E11, E12, E16) ---------------------------------------------------------
const SIG = /^[0-9a-f]{16}$/;
const FRAME = /^form(\.[A-Za-z_][A-Za-z0-9_]{0,47}){0,8}:[A-Za-z_<?][A-Za-z0-9_<>.?]{0,79}:\d{1,6}$/;
const L = (name) => inList(LISTS[name]);
const CRASH_KEY = (k) => {
  const p = k.split("|");
  return p.length === 2 && LISTS.crash_kinds.includes(p[0]) && SIG.test(p[1]);
};
const APP_CHECK = {
  screens: (v) => mapOf(v, "screens", L("screens"), countsBy(L("visit"))),
  panels: (v) => mapOf(v, "panels", L("panels")),
  session_length: (v) => mapOf(v, "session_length", L("session")),
  sessions: (v) => mapOf(v, "sessions", L("per_day")),
  funnel: (v) => mapOf(v, "funnel", L("funnel")),
  discovered: (v) => mapOf(v, "discovered", L("features")),
  settings_changed: (v) => {
    for (const [k, x] of Object.entries(obj(v, "settings_changed"))) {
      const values = Object.hasOwn(LISTS.settings, k) ? LISTS.settings[k] : null;
      if (!Array.isArray(values)) throw new Invalid("settings_changed has a key that is not a setting");
      mapOf(x, `settings_changed.${k}`, inList(values));
    }
  },
  start: (v) => mapOf(v, "start", inList(["start", "first_frame"]), countsBy(L("start"))),
  frames: (v) => mapOf(v, "frames", L("screens"), (x, w) => mapOf(x, w, inList(["p50", "p95"]), countsBy(L("frame")))),
  memory: (v) => mapOf(v, "memory", L("memory")),
  hardware: (v) => {
    obj(v, "hardware");
    keysOnly(v, ["cores", "ram", "gpu"], "hardware");
    const ok = { cores: LISTS.cores, ram: LISTS.ram, gpu: LISTS.gpu };
    for (const [k, x] of Object.entries(v)) if (!ok[k].includes(x)) throw new Invalid(`hardware.${k} is not on its list`);
  },
  lang: (v) => {
    mapOf(v, "lang", (k) => /^[a-z]{2}$/.test(k));
    if (Object.keys(v).length > 3) throw new Invalid("lang has too many keys");
  },
  printers: (v) => mapOf(v, "printers", L("printers")),
  slicers: (v) => mapOf(v, "slicers", L("slicers")),
  mcp_clients: (v) => mapOf(v, "mcp_clients", L("mcp_clients")),
  modules: (v) => mapOf(v, "modules", L("modules"), countsBy(L("results"))),
  updates: (v) => validateUpdates(v),
  heard_from: (v) => {
    mapOf(v, "heard_from", L("heard"));
    if (Object.keys(v).length > 1) throw new Invalid("heard_from is one answer");
  },
  nps: (v) => mapOf(v, "nps", L("nps")),
  crashes: (v) => mapOf(v, "crashes", CRASH_KEY),
};

// in-app updates (form/usage_app.py "update"): "<action>|<mode>|<from X.Y.Z>|<to X.Y.Z>", an exit code as an integer
// within a process exit code's range (signed 32-bit or unsigned 32-bit), outcome and step names from lists.json
const UPDATE_KEY = (k) => {
  const p = k.split("|");
  return p.length === 4 && LISTS.update_actions.includes(p[0]) && LISTS.update_modes.includes(p[1]) && APP.test(p[2]) && APP.test(p[3]);
};
export const UPDATE_CODE_MIN = -(2 ** 31);
export const UPDATE_CODE_MAX = 2 ** 32 - 1;
const EXIT_CODE = (k) => /^(0|-?[1-9]\d{0,9})$/.test(k) && Number(k) >= UPDATE_CODE_MIN && Number(k) <= UPDATE_CODE_MAX;
export function validateUpdates(v) {
  obj(v, "updates");
  keysOnly(v, ["results", "codes", "tool_servers", "steps"], "updates");
  if ("results" in v) mapOf(v.results, "updates.results", UPDATE_KEY, countsBy(L("update_outcomes")));
  if ("codes" in v) mapOf(v.codes, "updates.codes", UPDATE_KEY, countsBy(EXIT_CODE));
  if ("tool_servers" in v) mapOf(v.tool_servers, "updates.tool_servers", UPDATE_KEY, countsBy(L("tool_servers")));
  if ("steps" in v) mapOf(v.steps, "updates.steps", (k) => APP.test(k), countsBy(L("update_steps")));
  return v;
}

/** Throws Invalid unless every app-use, answer and problem field is counts over its fixed lists. */
export function validateApp(d) {
  for (const f of [...APP_FIELDS, ...FEEDBACK_FIELDS, ...CRASH_FIELDS]) if (f in d) APP_CHECK[f](d[f]);
}

/** Throws Invalid unless every problem record is fixed parts only: kind, where, error class, own frames, a count. */
export function validateSamples(v) {
  obj(v, "crash_samples");
  if (Object.keys(v).length > MAX_SAMPLES) throw new Invalid("crash_samples has too many records");
  for (const [sig, r] of Object.entries(v)) {
    if (!SIG.test(sig)) throw new Invalid("crash_samples has a key that is not a signature");
    obj(r, "crash sample");
    keysOnly(r, ["kind", "where", "error", "frames", "dropped"], "crash sample");
    if (!LISTS.crash_kinds.includes(r.kind) || !LISTS.crash_where.includes(r.where)) throw new Invalid("crash sample kind or where is not known");
    if (typeof r.error !== "string" || !ERROR.test(r.error)) throw new Invalid("crash sample error is not a class name");
    if (!Array.isArray(r.frames) || r.frames.length > MAX_FRAMES) throw new Invalid("crash sample frames is not a short list");
    for (const f of r.frames) if (typeof f !== "string" || !FRAME.test(f)) throw new Invalid("a crash frame is not module:function:line of Form Studio's own code");
    if (!isCount(r.dropped)) throw new Invalid("crash sample dropped is not a count");
  }
  return v;
}

/** The batch, checked: {schema, install_id, days, crash_samples?}. */
export function validateBatch(b, today = utcDay()) {
  obj(b, "batch");
  keysOnly(b, ["schema", "install_id", "days", "crash_samples"], "batch");
  if (b.schema !== SCHEMA) throw new Invalid("schema is not 1");
  if (typeof b.install_id !== "string" || !ID.test(b.install_id)) throw new Invalid("install_id is not 32 hex digits");
  if (!Array.isArray(b.days) || b.days.length < 1 || b.days.length > MAX_DAYS * 4) throw new Invalid("days is not a short list");
  const seen = new Set();
  b.days.forEach((d, i) => {
    try {
      validateDay(d, today);
    } catch (e) {
      if (e instanceof Invalid) throw new Invalid(e.message, `days[${i}]`);
      throw e;
    }
    const k = `${d.day}|${d.app}`;
    if (seen.has(k)) throw new Invalid("a day and version is in the batch twice", `days[${i}]`);
    seen.add(k);
  });
  if ("crash_samples" in b) {
    try {
      validateSamples(b.crash_samples);
    } catch (e) {
      if (e instanceof Invalid) throw new Invalid(e.message, "crash_samples");
      throw e;
    }
  }
  return b;
}

/** Throws Invalid unless the ping is exactly what form/ping.py sends: those six fields, nothing else. */
export function validatePing(p, today = utcDay()) {
  obj(p, "ping");
  keysOnly(p, PING_FIELDS, "ping");
  for (const f of PING_REQUIRED) if (!(f in p)) throw new Invalid(`ping has no ${f}`);
  if ("first_day" in p && typeof p.first_day !== "boolean") throw new Invalid("first_day is not true or false");
  if (!DAY.test(p.day) || p.day > today || p.day < addDays(today, -1)) throw new Invalid("day is not today");
  if (typeof p.app_version !== "string" || !APP.test(p.app_version)) throw new Invalid("app_version is not a version");
  if (!OS.includes(p.os) || !ARCH.includes(p.arch)) throw new Invalid("os or arch is not known");
  if (typeof p.started_ok !== "boolean") throw new Invalid("started_ok is not true or false");
  return p;
}

// ---- rate limit (per install id, per UTC day) -------------------------------------------------------------------------

async function allow(env, id, kind, limit, today) {
  const row = await env.DB.prepare(
    "INSERT INTO rate (install_id, kind, day, n) VALUES (?1, ?2, ?3, 1) " +
      "ON CONFLICT (install_id, kind, day) DO UPDATE SET n = n + 1 RETURNING n",
  )
    .bind(id, kind, today)
    .first();
  return (row?.n ?? 1) <= limit;
}

/** Takes back one count of allow(): the work it allowed did not happen (a failed write must not use the day's batch). */
async function unallow(env, id, kind, today) {
  await env.DB.prepare("UPDATE rate SET n = n - 1 WHERE install_id = ?1 AND kind = ?2 AND day = ?3 AND n > 0")
    .bind(id, kind, today)
    .run();
}

// ---- routes ------------------------------------------------------------------------------------------------------------

async function readBody(request) {
  const len = Number(request.headers.get("content-length") || 0);
  if (len > MAX_BODY) return null;
  const buf = await request.arrayBuffer();
  if (buf.byteLength > MAX_BODY) return null;
  return new TextDecoder().decode(buf);
}

async function ingest(request, env, today) {
  const text = await readBody(request);
  if (text === null) return fail(413, "The batch is larger than 64 KB.");
  let batch;
  try {
    batch = validateBatch(JSON.parse(text), today);
  } catch (e) {
    return fail(400, e instanceof Invalid ? e.message : "The batch is not JSON.", e instanceof Invalid ? e.at : "");
  }
  // one batch per install id per UTC day: a duplicate is refused and changes nothing (a refused batch above did not
  // count). 409, so the app knows its batch of the day is in and does not try again.
  if (!(await allow(env, batch.install_id, "ingest", INGESTS_PER_DAY, today))) return fail(409, "This install's batch of the day has arrived already.");
  try {
    await store(env, batch, today);
  } catch (e) {
    // nothing was stored (or only part of it): the count is taken back, so the app's retry is stored, not told 409
    try {
      await unallow(env, batch.install_id, "ingest", today);
    } catch {
      // the 500 below still goes out; the app tries again tomorrow
    }
    throw e;
  }
  return json({ ok: true, days: batch.days.length });
}

async function store(env, batch, today) {
  const stmt = env.DB.prepare(
    "INSERT INTO days (install_id, day, app, os, arch, renderer, data, received) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8) " +
      "ON CONFLICT (install_id, day, app) DO UPDATE SET os = excluded.os, arch = excluded.arch, " +
      "renderer = excluded.renderer, data = excluded.data, received = excluded.received",
  );
  await env.DB.batch(
    batch.days.map((d) => stmt.bind(batch.install_id, d.day, d.app, d.os, d.arch, d.renderer, JSON.stringify(d), today)),
  );
  // one record per problem signature, with no install id: its frames as first reported (a later sample never
  // replaces them, so no one install can rewrite a record others see), when it was first and last reported
  const samples = Object.entries(batch.crash_samples || {});
  if (samples.length) {
    const apps = batch.days.map((d) => d.app).sort();
    const s = env.DB.prepare(
      "INSERT INTO crash_samples (sig, kind, \"where\", error, frames, dropped, app, first_day, last_day) " +
        "VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?8) ON CONFLICT (sig) DO UPDATE SET app = excluded.app, " +
        "last_day = excluded.last_day",
    );
    await env.DB.batch(samples.map(([sig, r]) => s.bind(sig, r.kind, r.where, r.error, JSON.stringify(r.frames), r.dropped, apps[apps.length - 1], today)));
  }
}

async function ping(request, env, today) {
  const len = Number(request.headers.get("content-length") || 0);
  if (len > MAX_PING) return fail(413, "A ping is small.");
  const buf = await request.arrayBuffer();
  if (buf.byteLength > MAX_PING) return fail(413, "A ping is small.");
  let p;
  try {
    p = validatePing(JSON.parse(new TextDecoder().decode(buf)), today);
  } catch (e) {
    return fail(400, e instanceof Invalid ? e.message : "The ping is not JSON.");
  }
  // one counter per (day, version, os, arch, outcome): nothing about this request is kept
  await env.DB.prepare(
    "INSERT INTO pings (day, app, os, arch, started_ok, n, first) VALUES (?1, ?2, ?3, ?4, ?5, 1, ?6) " +
      "ON CONFLICT (day, app, os, arch, started_ok) DO UPDATE SET n = n + 1, first = first + excluded.first",
  )
    .bind(p.day, p.app_version, p.os, p.arch, p.started_ok ? 1 : 0, p.first_day ? 1 : 0)
    .run();
  return new Response(null, { status: 204 });
}

/** Daily active installs from the counters: per day the total and failed starts, by version and by OS. */
export function pingTotals(rows) {
  const days = {};
  for (const r of rows) {
    const d = (days[r.day] ??= { total: 0, failed: 0, by_version: {}, by_os: {} });
    d.total += r.n;
    if (!r.started_ok) d.failed += r.n;
    d.by_version[r.app] = (d.by_version[r.app] ?? 0) + r.n;
    const os = `${r.os} ${r.arch}`;
    d.by_os[os] = (d.by_os[os] ?? 0) + r.n;
  }
  return days;
}

async function remove(id, env, today) {
  if (!ID.test(id)) return fail(400, "The install id is 32 hex digits.");
  if (!(await allow(env, id, "delete", DELETES_PER_DAY, today))) return fail(429, "Too many requests today.");
  const r = await env.DB.prepare("DELETE FROM days WHERE install_id = ?1").bind(id).run();
  await env.DB.prepare("DELETE FROM rate WHERE install_id = ?1 AND kind = 'ingest'").bind(id).run();
  return json({ ok: true, deleted: r?.meta?.changes ?? 0 });
}

async function tuningPack(env) {
  const row = await env.DB.prepare("SELECT body, sig FROM tuning WHERE id = 1").first();
  if (!row) return fail(404, "No tuning pack yet.");
  return json({ body: row.body, sig: row.sig }, 200, { "cache-control": "public, max-age=3600" });
}

// ---- the sending schedule (form/stats_schedule.py): how often each kind goes, set by the owner, signed -------------------

/** The kinds a schedule sets and the frequencies each may take. The anonymous count is one per day by its nature. */
export const SCHEDULE_FREQS = {
  count: ["daily", "off"],
  design_use: ["hourly", "daily", "off"],
  app_use: ["hourly", "daily", "off"],
  problems: ["hourly", "daily", "off"],
};
export const DEFAULT_SCHEDULE = { count: "daily", design_use: "hourly", app_use: "hourly", problems: "hourly" };

/** Throws Invalid unless `c` names only known kinds with allowed frequencies; returns every kind filled in. */
export function validateSchedule(c) {
  obj(c, "categories");
  keysOnly(c, Object.keys(SCHEDULE_FREQS), "categories");
  for (const [k, v] of Object.entries(c)) if (!SCHEDULE_FREQS[k].includes(v)) throw new Invalid(`${k} is not one of ${SCHEDULE_FREQS[k].join(", ")}`);
  return { ...DEFAULT_SCHEDULE, ...c };
}

/** The exact text that is signed: "kind" keeps a schedule and a tuning pack from ever being read as each other. */
export function scheduleBody(categories, issued) {
  return JSON.stringify({ schema: 1, kind: "form-schedule", issued, categories: validateSchedule(categories) });
}

async function readSchedule(env) {
  return env.DB.prepare("SELECT body, sig, updated FROM schedule WHERE id = 1").first();
}

/** GET /v1/schedule: public, like the tuning pack (a plain GET, no id). The owner's schedule, or the defaults signed
 *  now when none was set; 404 without a signing key (the app keeps its built-in defaults). */
async function scheduleOut(env) {
  const row = await readSchedule(env);
  if (row) return json({ body: row.body, sig: row.sig }, 200, { "cache-control": "public, max-age=300" });
  if (!env.TUNING_SIGNING_KEY) return fail(404, "No schedule yet.");
  const body = scheduleBody(DEFAULT_SCHEDULE, "2026-12-03T00:00:00.000Z");
  return json({ body, sig: await signPack(body, env.TUNING_SIGNING_KEY) }, 200, { "cache-control": "public, max-age=300" });
}

/** GET /v1/stats/schedule: what the dashboard shows; POST: the owner sets it (signed and kept). Same token. */
async function scheduleAdmin(request, env, now = new Date()) {
  if (!authorised(request, env)) return refused();
  const meta = { freqs: SCHEDULE_FREQS, defaults: DEFAULT_SCHEDULE, signing: Boolean(env.TUNING_SIGNING_KEY) };
  if (request.method === "POST") {
    if (!env.TUNING_SIGNING_KEY) return fail(503, "The Worker has no signing key (TUNING_SIGNING_KEY), so it cannot sign a schedule.");
    const text = await readBody(request);
    if (text === null || text.length > 4096) return fail(413, "A schedule is small.");
    let body;
    try {
      const b = JSON.parse(text);
      obj(b, "request");
      keysOnly(b, ["categories"], "request");
      body = scheduleBody(b.categories, now.toISOString());
    } catch (e) {
      return fail(400, e instanceof Invalid ? e.message : "The schedule is not JSON.");
    }
    const sig = await signPack(body, env.TUNING_SIGNING_KEY);
    await env.DB.prepare(
      "INSERT INTO schedule (id, body, sig, updated) VALUES (1, ?1, ?2, ?3) " +
        "ON CONFLICT (id) DO UPDATE SET body = excluded.body, sig = excluded.sig, updated = excluded.updated",
    ).bind(body, sig, now.toISOString()).run();
  }
  const row = await readSchedule(env);
  const current = row ? JSON.parse(row.body) : null;
  return json({ ...meta, categories: current?.categories ?? DEFAULT_SCHEDULE, issued: current?.issued ?? null, updated: row?.updated ?? null, set: Boolean(row) },
    200, { ...CORS, "cache-control": "no-store" });
}

function sameToken(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || !b) return false;
  const x = new TextEncoder().encode(a);
  const y = new TextEncoder().encode(b);
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i] ?? 0) ^ (y[i] ?? 0);
  return diff === 0;
}

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-methods": "GET, POST, OPTIONS",
  "access-control-allow-headers": "authorization, content-type",
  "access-control-max-age": "86400",
};

async function rowsSince(env, since) {
  const { results } = await env.DB.prepare("SELECT install_id, day, app, data FROM days WHERE day >= ?1").bind(since).all();
  return realRows((results || []).map((r) => ({ install_id: r.install_id, day: r.day, app: r.app, d: JSON.parse(r.data) })));
}

/** The installs whose rows show they were a test or a development copy: one that ever named a test's own agent
 * (SYNTHETIC_AGENTS). Up to 1.1.0 such copies could send; their rows stay stored (production data is never deleted
 * here) and are left out of everything read: the dashboard, the tuning pack, the growth and quality pages. */
export function syntheticInstalls(rows) {
  const out = new Set();
  for (const { install_id, d } of rows) {
    for (const k of Object.keys(d?.agents ?? {})) {
      if (SYNTHETIC_AGENTS.includes(k.split("|")[1])) out.add(install_id);
    }
  }
  return out;
}

/** rows without the synthetic installs' rows; the array carries how many installs and rows were left out. */
export function realRows(rows) {
  const bad = syntheticInstalls(rows);
  const kept = bad.size ? rows.filter((r) => !bad.has(r.install_id)) : rows;
  kept.excluded = { installs: bad.size, rows: rows.length - kept.length };
  return kept;
}

function weighted(rows, f) {
  let n = 0;
  let s = 0;
  for (const r of rows) {
    n += r.n;
    s += r.n * r[f];
  }
  return n ? Math.round(s / n) : 0;
}

/** The owner's dashboard: errors by version, durations by size bucket, features and tools used. */
function deepAdd(into, from) {
  for (const [k, v] of Object.entries(from || {})) {
    if (typeof v === "number") into[k] = (into[k] ?? 0) + v;
    else if (v && typeof v === "object") deepAdd((into[k] ??= {}), v);
  }
  return into;
}

/** The design outcomes over all rows, summed field by field (every value is a count). */
export function sumSignal(rows) {
  const out = Object.fromEntries(SIGNAL_FIELDS.map((f) => [f, {}]));
  for (const { d } of rows) for (const f of SIGNAL_FIELDS) if (d[f]) deepAdd(out[f], d[f]);
  return out;
}

export function aggregate(rows) {
  const installs = new Set();
  const versions = {};
  const errors = {};
  const sizes = { solids: {}, faces: {} };
  const tools = {};
  const features = {};
  const daysSeen = {};
  for (const { install_id, day, app, d } of rows) {
    installs.add(install_id);
    (versions[app] ??= new Set()).add(install_id);
    daysSeen[day] = (daysSeen[day] ?? 0) + 1;
    for (const [e, n] of Object.entries(d.errors)) {
      (errors[app] ??= {})[e] = (errors[app][e] ?? 0) + n;
    }
    for (const dim of ["solids", "faces"]) {
      for (const [b, t] of Object.entries(d.by_size[dim] ?? {})) (sizes[dim][b] ??= []).push(t);
    }
    for (const [name, t] of Object.entries(d.tools)) (tools[name] ??= []).push(t);
    for (const [f, n] of Object.entries(d.features)) features[f] = (features[f] ?? 0) + n;
  }
  const timing = (list) => ({
    n: list.reduce((a, t) => a + t.n, 0),
    fail: list.reduce((a, t) => a + t.fail, 0),
    refused: list.reduce((a, t) => a + (t.refused ?? 0), 0),
    p50: weighted(list, "p50"),
    p90: weighted(list, "p90"),
  });
  return {
    installs: installs.size,
    rows: rows.length,
    days: daysSeen,
    versions: Object.fromEntries(Object.entries(versions).map(([v, s]) => [v, s.size])),
    errors_by_version: errors,
    durations_by_size: Object.fromEntries(
      Object.entries(sizes).map(([dim, m]) => [dim, Object.fromEntries(Object.entries(m).map(([b, l]) => [b, timing(l)]))]),
    ),
    tools: Object.fromEntries(Object.entries(tools).map(([k, l]) => [k, timing(l)])),
    features,
    signal: sumSignal(rows),
    updates: updateStats(rows),
    ...appUse(rows),
    note: "Percentiles across installs are means of each day's percentiles, weighted by count: an approximation.",
  };
}

/** How in-app updates ended, from each row's `updates` (form/usage_app.py), for the dashboard's Updates panel:
 *   by_platform: { "<os> <arch>": { <outcome>: n, total } }          per system, every outcome summed
 *   by_path:     { "<from>|<to>": { <outcome>: n, total, modes: { installer|swap: n }, platforms: { "<os> <arch>": { ok, total } } } }
 *   by_day:      { day: { "<os> <arch>": { ok, total } } }           the day the outcome was read (the next start)
 *   codes:       { "<os> <arch>": { "<exit code>": n } }             installer exit codes of the outcomes that were not ok
 *   codes_by_path: { "<from>|<to>": { "<exit code>": n } }
 *   tool_servers: { bucket: n }                                      agents' tool servers ended for an update
 *   funnel:      { "<to>": { offered, downloaded, started, ok, not_ok } }
 * Rollbacks (action "rollback") are counted apart in rollbacks: { <outcome>: n, total }. */
export function updateStats(rows) {
  const out = { by_platform: {}, by_path: {}, by_day: {}, codes: {}, codes_by_path: {}, tool_servers: {}, funnel: {}, rollbacks: {} };
  const add = (m, k, n = 1) => (m[k] = (m[k] ?? 0) + n);
  for (const { day, d } of rows) {
    const u = d.updates;
    if (!u || typeof u !== "object") continue;
    const plat = `${d.os} ${d.arch}`;
    for (const [key, outcomes] of Object.entries(u.results || {})) {
      const [action, mode, from, to] = key.split("|");
      const n = sumOf(outcomes);
      const ok = outcomes.ok ?? 0;
      if (action === "rollback") {
        deepAdd(out.rollbacks, outcomes);
        add(out.rollbacks, "total", n);
        continue;
      }
      const p = (out.by_platform[plat] ??= { total: 0 });
      deepAdd(p, outcomes);
      p.total += n;
      const path = (out.by_path[`${from}|${to}`] ??= { total: 0, modes: {}, platforms: {} });
      deepAdd(path, outcomes);
      path.total += n;
      add(path.modes, mode, n);
      const pp = (path.platforms[plat] ??= { ok: 0, total: 0 });
      pp.ok += ok;
      pp.total += n;
      if (day) {
        const dd = ((out.by_day[day] ??= {})[plat] ??= { ok: 0, total: 0 });
        dd.ok += ok;
        dd.total += n;
      }
      const f = (out.funnel[to] ??= { offered: 0, downloaded: 0, started: 0, ok: 0, not_ok: 0 });
      f.ok += ok;
      f.not_ok += n - ok;
      for (const [code, c] of Object.entries(u.codes?.[key] || {})) {
        add((out.codes[plat] ??= {}), code, c);
        add((out.codes_by_path[`${from}|${to}`] ??= {}), code, c);
      }
      deepAdd(out.tool_servers, u.tool_servers?.[key] || {});
    }
    for (const [to, steps] of Object.entries(u.steps || {})) {
      const f = (out.funnel[to] ??= { offered: 0, downloaded: 0, started: 0, ok: 0, not_ok: 0 });
      for (const k of ["offered", "downloaded", "started"]) f[k] += steps[k] ?? 0;
    }
  }
  return out;
}

function authorised(request, env) {
  const auth = request.headers.get("authorization") || "";
  return Boolean(env.STATS_TOKEN) && sameToken(auth.replace(/^Bearer\s+/i, ""), env.STATS_TOKEN);
}
const refused = () => new Response(JSON.stringify({ error: "Not authorised." }), { status: 401, headers: { "content-type": "application/json", ...CORS } });

async function stats(request, env, url) {
  if (!authorised(request, env)) return refused();
  const days = Math.max(1, Math.min(366, Number(url.searchParams.get("days")) || 30));
  const since = addDays(utcDay(), -days);
  const rows = await rowsSince(env, since);
  const out = aggregate(rows);
  out.excluded = rows.excluded ?? { installs: 0, rows: 0 };
  const { results: samples } = await env.DB.prepare("SELECT * FROM crash_samples").all();
  out.crashes = crashTable(out.crash_counts, samples || []);
  delete out.crash_counts;
  const { results } = await env.DB.prepare("SELECT day, app, os, arch, started_ok, n FROM pings WHERE day >= ?1").bind(since).all();
  return json({ since, ...out, active: pingTotals(results || []) }, 200, { ...CORS, "cache-control": "no-store" });
}

/** How the app is used, the answers and the problems, over all rows (E11, E12, E16). Each value is a count. The
 * shapes the dashboard reads (services/telemetry/README.md, "Fields the dashboard reads"):
 *   crashes:  { "<signature>": { kind, n, installs, first_version, last_version, days: { day: n }, where, error, frames,
 *               dropped, by_version, by_os, first_day, last_day } }        (joined with crash_samples by stats())
 *   sessions: { "<version>": { n, crashed } }       crashed: native crashes and Qt fatal errors (they end a session)
 *   usage:    { screens, screen_time, session_length, discovery, settings, first_run, slicers, printers, mcp_clients,
 *               languages, hardware, frame_ms, memory_mb, heard_about }    hardware class: "<gpu>|<ram bucket>"
 *   heard_from: { answer: n }      nps: { "0-6", "7-8", "9-10", answered, score }
 * plus app_use (every app-use field summed as sent) and hardware (cores, ram, gpu, classes: install-days). */
export function appUse(rows) {
  const use = Object.fromEntries(APP_FIELDS.filter((f) => f !== "hardware").map((f) => [f, {}]));
  const hardware = { cores: {}, ram: {}, gpu: {}, classes: {} };
  const usage = { screens: {}, screen_time: {}, session_length: {}, discovery: {}, settings: {}, first_run: {}, slicers: {},
                  printers: {}, mcp_clients: {}, languages: {}, hardware: {}, frame_ms: {}, memory_mb: {}, heard_about: {} };
  const heard_from = {};
  const nps = { "0-6": 0, "7-8": 0, "9-10": 0 };
  const crash_counts = {};
  const sessions = {};
  const add = (m, k, n = 1) => (m[k] = (m[k] ?? 0) + n);
  for (const { install_id, app, day, d } of rows) {
    for (const f of Object.keys(use)) if (d[f]) deepAdd(use[f], d[f]);
    const cls = d.hardware && d.hardware.gpu ? `${d.hardware.gpu}|${d.hardware.ram}` : "";
    if (cls) {
      for (const k of ["cores", "ram", "gpu"]) if (d.hardware[k]) add(hardware[k], d.hardware[k]);
      add(hardware.classes, cls);
      add(usage.hardware, cls);
    }
    for (const [screen, b] of Object.entries(d.screens || {})) {
      add(usage.screens, screen, sumOf(b));
      deepAdd((usage.screen_time[screen] ??= {}), b);
    }
    deepAdd(usage.session_length, d.session_length || {});
    deepAdd(usage.discovery, d.discovered || {});
    for (const [k, v] of Object.entries(d.settings_changed || {})) add(usage.settings, k, sumOf(v));
    deepAdd(usage.first_run, d.funnel || {});
    deepAdd(usage.slicers, d.slicers || {});
    deepAdd(usage.printers, d.printers || {});
    deepAdd(usage.mcp_clients, d.mcp_clients || {});
    deepAdd(usage.languages, d.lang || {});
    deepAdd(usage.heard_about, d.heard_from || {});
    if (cls && d.frames?.work?.p95) deepAdd((usage.frame_ms[cls] ??= {}), d.frames.work.p95);
    if (cls && d.memory) deepAdd((usage.memory_mb[cls] ??= {}), d.memory);
    deepAdd(heard_from, d.heard_from || {});
    deepAdd(nps, d.nps || {});
    const ns = sumOf(d.session_length || {});
    let ended = 0;
    for (const [k, n] of Object.entries(d.crashes || {})) {
      const [kind, sig] = k.split("|");
      const c = (crash_counts[sig] ??= { kind, n: 0, ids: new Set(), by_version: {}, by_os: {}, days: {} });
      c.n += n;
      c.ids.add(install_id);
      add(c.by_version, app, n);
      add(c.by_os, `${d.os} ${d.arch}`, n);
      if (day) add(c.days, day, n);
      if (kind === "native" || kind === "qt_fatal") ended += n;
    }
    if (ns || ended) {
      const v = (sessions[app] ??= { n: 0, crashed: 0 });
      v.n += Math.max(ns, ended);        // a session that crashed may never have written its length
      v.crashed += ended;
    }
  }
  const answered = nps["0-6"] + nps["7-8"] + nps["9-10"];
  return {
    app_use: use,
    usage,
    sessions,
    hardware,
    heard_from,
    nps: { ...nps, answered, score: answered ? Math.round(((nps["9-10"] - nps["0-6"]) / answered) * 100) : null },
    crash_counts,
  };
}

function vcmp(a, b) {
  const pa = String(a).split(/[.+-]/).map((x) => (/^\d+$/.test(x) ? Number(x) : x));
  const pb = String(b).split(/[.+-]/).map((x) => (/^\d+$/.test(x) ? Number(x) : x));
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const x = pa[i] ?? 0;
    const y = pb[i] ?? 0;
    if (x === y) continue;
    return typeof x === typeof y ? (x < y ? -1 : 1) : typeof x === "number" ? 1 : -1;
  }
  return 0;
}

/** The top problems keyed by signature: counts per version, OS and day, joined with each signature's record. */
export function crashTable(counts, samples) {
  const by = Object.fromEntries(samples.map((s) => [s.sig, s]));
  const list = Object.entries(counts || {})
    .map(([sig, c]) => {
      const s = by[sig];
      const versions = Object.keys(c.by_version).sort(vcmp);
      return [sig, {
        kind: c.kind, n: c.n, installs: c.ids.size, first_version: versions[0] ?? null, last_version: versions[versions.length - 1] ?? null,
        days: c.days, by_version: c.by_version, by_os: c.by_os,
        where: s?.where ?? null, error: s?.error ?? null, frames: s ? JSON.parse(s.frames) : [], dropped: s?.dropped ?? null,
        first_day: s?.first_day ?? null, last_day: s?.last_day ?? null,
      }];
    })
    .sort((a, b) => b[1].n - a[1].n || b[1].installs - a[1].installs)
    .slice(0, 100);
  return Object.fromEntries(list);
}

// ---- the daily job: retention, then the tuning pack -----------------------------------------------------------------

// What keeps one install (or a few) from steering the pack: every value needs MIN_SAMPLES samples from MIN_INSTALLS
// installs over MIN_DAYS distinct days, and no install counts for more than MAX_SHARE of a value's samples (a larger
// contribution is scaled down to that share, its rates and durations with it). With the one batch per install per day
// that ingest accepts, a poisoned value needs many installs over several days.

/** One candidate value: its counts per install, and the days they came from. */
function candidate() {
  return { per: new Map(), days: new Set() };
}

function feed(v, id, day, fields) {
  const s = v.per.get(id) ?? v.per.set(id, {}).get(id);
  for (const [f, x] of Object.entries(fields)) s[f] = (s[f] ?? 0) + (Number(x) || 0);
  if (day) v.days.add(day);
}

/** The largest weight one install may count with, so that none has more than `share` of the capped total:
 *  c = share * sum(min(w, c)). 0 when there are too few installs for any cap to hold. */
export function shareCap(weights, share = MAX_SHARE) {
  const w = weights.filter((x) => x > 0).sort((a, b) => b - a);
  let rest = w.reduce((a, x) => a + x, 0);
  for (let k = 0; k < w.length; k++) {
    if (k * share >= 1) return 0;
    const c = (share * rest) / (1 - k * share); // the k largest capped at c, the rest as they are
    if (w[k] <= c && (k === 0 || w[k - 1] >= c)) return c;
    rest -= w[k];
  }
  return 0;
}

/** A candidate's counts with each install's share capped: {ok, n, installs, days, sum}. weight(s): its sample count. */
export function fairly(v, weight, min = MIN_SAMPLES, minInstalls = MIN_INSTALLS, minDays = MIN_DAYS, share = MAX_SHARE) {
  const all = [...v.per.values()].filter((s) => weight(s) > 0);
  const c = shareCap(all.map(weight), share);
  let n = 0;
  const sum = {};
  for (const s of all) {
    const f = Math.min(1, c / weight(s));
    n += weight(s) * f;
    for (const [k, x] of Object.entries(s)) sum[k] = (sum[k] ?? 0) + x * f;
  }
  return { ok: n >= min - 1e-9 && all.length >= minInstalls && v.days.size >= minDays, n: Math.round(n), installs: all.length, days: v.days.size, sum };
}

/** What shared statistics teach, with at least MIN_SAMPLES samples from MIN_INSTALLS installs over MIN_DAYS days behind
 *  every value, no install counting for more than MAX_SHARE of it. */
export function buildTuning(rows, today = utcDay(), min = MIN_SAMPLES, minInstalls = MIN_INSTALLS, minDays = MIN_DAYS) {
  const groups = {};
  const put = (group, key, id, day, fields) => feed(((groups[group] ??= {})[key] ??= candidate()), id, day, fields);
  for (const { install_id: id, day, d } of rows) {
    for (const dim of ["solids", "faces"]) {
      for (const [b, t] of Object.entries(d.by_size?.[dim] ?? {})) put(`deadlines_${dim}`, b, id, day, { n: t.n, p90w: t.n * t.p90 });
    }
    for (const [k, r] of Object.entries(d.routes ?? {})) put("routes", k, id, day, { n: r.n, ok: r.ok });
    for (const [op, r] of Object.entries(d.refine ?? {})) put("refine", op, id, day, { keep: r.keep, undo: r.undo });
    for (const [cls, n] of Object.entries(d.errors ?? {})) put("errors", cls, id, day, { n });
    for (const [k, t] of Object.entries(d.topics ?? {})) put("topics", k, id, day, { read: t.read ?? 0, passed: t.passed ?? 0, accepted: t.accepted ?? 0 });
    for (const [feat, m] of Object.entries(d.feature_fail ?? {})) for (const [cls, n] of Object.entries(m)) put("feature_fail", `${feat}|${cls}`, id, day, { n });
    for (const [k, r] of Object.entries(d.part_routes ?? {})) put("part_routes", k, id, day, { n: r.n ?? 0, ok: r.ok ?? 0 });
    for (const [k, a] of Object.entries(d.agents ?? {})) put("agents", k, id, day, { runs: a.runs ?? 0, passed: a.passed ?? 0, accepted: a.accepted ?? 0 });
    // default performance per hardware class (GPU vendor class and RAM bucket): sessions whose workspace frame p95
    // was 33 ms or slower
    const hw = d.hardware;
    const p95 = d.frames?.work?.p95;
    if (hw?.gpu && hw?.ram && p95) {
      let n = 0;
      let slow = 0;
      for (const [b, k] of Object.entries(p95)) {
        n += k;
        if (["33-50ms", "50-100ms", "100ms+"].includes(b)) slow += k;
      }
      put("perf", `${hw.gpu}|${hw.ram}`, id, day, { n, slow });
    }
  }
  const each = (group, weight) =>
    Object.entries(groups[group] ?? {}).map(([key, v]) => [key, fairly(v, weight, min, minInstalls, minDays)]).filter(([, r]) => r.ok);
  const byN = (s) => s.n;
  const rate = (a, b) => Math.round((a / b) * 1000) / 1000;

  const deadlines = { solids: {}, faces: {} };
  for (const dim of ["solids", "faces"]) {
    const kept = each(`deadlines_${dim}`, byN).map(([b, r]) => [b, Math.round(r.sum.p90w / r.sum.n), r.n]);
    const p90s = kept.map(([, p90]) => p90).sort((a, b) => a - b);
    const mid = p90s.length ? p90s[Math.floor(p90s.length / 2)] || 1 : 1;
    for (const [b, p90, n] of kept) if (p90 > 0) deadlines[dim][b] = { p90, n, coef: Math.round((p90 / mid) * 100) / 100 };
  }
  const routes = {};
  for (const [k, r] of each("routes", byN)) {
    const [brief, route] = k.split("|");
    const cand = { route, rate: rate(r.sum.ok, r.sum.n), n: r.n };
    const best = routes[brief];
    if (!best || cand.rate > best.rate || (cand.rate === best.rate && cand.n > best.n)) routes[brief] = cand;
  }
  const refine_off = {};
  for (const [op, r] of each("refine", (s) => s.keep)) {
    const undo = r.sum.keep ? Math.min(1, r.sum.undo / r.sum.keep) : 0;
    if (undo >= 0.5) refine_off[op] = { undo_rate: Math.round(undo * 1000) / 1000, n: r.n };
  }
  const hints = {};
  for (const [cls, r] of each("errors", byN).sort((a, b) => b[1].n - a[1].n).slice(0, 20)) hints[cls] = { n: r.n };
  // guide topics per kind of part: those read with designs that passed and were accepted first
  const topic_order = {};
  for (const [k, r] of each("topics", (s) => s.read)) {
    const [part, topic] = k.split("|");
    const score = (r.sum.passed + r.sum.accepted) / Math.max(1e-9, 2 * r.sum.read);
    (topic_order[part] ??= []).push({ topic, score, n: r.n });
  }
  for (const part of Object.keys(topic_order)) {
    topic_order[part] = topic_order[part].sort((a, b) => b.score - a.score || b.n - a.n).map((t) => t.topic).slice(0, 12);
  }
  // preflight hints per feature kind: its most common failure classes
  const feature_hints = {};
  for (const [k, r] of each("feature_fail", byN).sort((a, b) => b[1].n - a[1].n)) {
    const [feat, cls] = k.split("|");
    if ((feature_hints[feat] ??= []).length < 3) feature_hints[feat].push({ error: cls, n: r.n });
  }
  // the construction route that works most often per kind of part
  const part_routes = {};
  for (const [k, r] of each("part_routes", byN)) {
    const [part, route] = k.split("|");
    const cand = { route, rate: rate(r.sum.ok, r.sum.n), n: r.n };
    const best = part_routes[part];
    if (!best || cand.rate > best.rate || (cand.rate === best.rate && cand.n > best.n)) part_routes[part] = cand;
  }
  // a suggested agent, model and effort per kind of part (a hint, never forced): the most often accepted; a model
  // that is not on the allow-list ("other") is never suggested
  const model_hint = {};
  const runsOf = (s) => Math.max(s.runs ?? 0, s.passed ?? 0, s.accepted ?? 0);
  for (const [k, r] of each("agents", runsOf)) {
    const [part, agent, model, effort] = k.split("|");
    if (model === "other" || !MODEL.test(model)) continue;
    const runs = Math.max(r.sum.runs, r.sum.passed, r.sum.accepted);
    const cand = { agent, model, effort, rate: rate(r.sum.accepted, runs), n: r.n };
    if (!model_hint[part] || cand.rate > model_hint[part].rate) model_hint[part] = cand;
  }
  // simple_animation: most sessions on that class were slow (form/tuning.py simple_animation reads it; the app does
  // not act on it yet)
  const perf = {};
  for (const [cls, r] of each("perf", byN)) {
    const share = rate(r.sum.slow, r.sum.n);
    perf[cls] = { slow_share: share, simple_animation: share >= 0.5, n: r.n };
  }
  return { schema: SCHEMA, generated: today, min_samples: min, deadlines, routes, refine_off, hints, perf,
           topic_order, feature_hints, part_routes, model_hint };
}

function hex(buf) {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Sign the pack's exact text with the Ed25519 seed in TUNING_SIGNING_KEY (64 hex). */
export async function signPack(body, seedHex) {
  seedHex = String(seedHex ?? "").trim();
  if (!/^[0-9a-fA-F]{64}$/.test(seedHex || "")) throw new Error("TUNING_SIGNING_KEY is not a 32-byte hex seed");
  const prefix = "302e020100300506032b657004220420"; // PKCS#8 wrapping of an Ed25519 seed (RFC 8410)
  const der = new Uint8Array((prefix + seedHex).match(/../g).map((h) => parseInt(h, 16)));
  const key = await crypto.subtle.importKey("pkcs8", der, { name: "Ed25519" }, false, ["sign"]);
  return hex(await crypto.subtle.sign({ name: "Ed25519" }, key, new TextEncoder().encode(body)));
}

export async function daily(env, now = new Date()) {
  const today = utcDay(now);
  const cut = new Date(now);
  cut.setUTCMonth(cut.getUTCMonth() - RETENTION_MONTHS);
  await env.DB.prepare("DELETE FROM days WHERE day < ?1").bind(utcDay(cut)).run();
  await env.DB.prepare("DELETE FROM pings WHERE day < ?1").bind(utcDay(cut)).run();
  await env.DB.prepare("DELETE FROM crash_samples WHERE last_day < ?1").bind(utcDay(cut)).run();
  await env.DB.prepare("DELETE FROM rate WHERE day < ?1").bind(addDays(today, -2)).run();
  await env.DB.prepare("DELETE FROM tuning_history WHERE generated < ?1").bind(addDays(today, -PACK_HISTORY)).run();
  await env.DB.prepare("DELETE FROM marketing WHERE day < ?1").bind(utcDay(cut)).run();
  if (!env.TUNING_SIGNING_KEY) return { pack: false };
  const rows = await rowsSince(env, addDays(today, -30));
  const body = JSON.stringify(buildTuning(rows, today));
  const sig = await signPack(body, env.TUNING_SIGNING_KEY);
  await env.DB.prepare(
    "INSERT INTO tuning (id, body, sig, generated) VALUES (1, ?1, ?2, ?3) " +
      "ON CONFLICT (id) DO UPDATE SET body = excluded.body, sig = excluded.sig, generated = excluded.generated",
  )
    .bind(body, sig, today)
    .run();
  // the Algorithm page's history: the same pack, and the counts behind every value it could carry (no install id)
  await env.DB.prepare(
    "INSERT INTO tuning_history (generated, body, sig, inputs) VALUES (?1, ?2, ?3, ?4) " +
      "ON CONFLICT (generated) DO UPDATE SET body = excluded.body, sig = excluded.sig, inputs = excluded.inputs",
  )
    .bind(today, body, sig, JSON.stringify(tuningInputs(rows)))
    .run();
  return { pack: true };
}

// ---- the Algorithm page (E10b): every pack, what fed it, what moved, and the outcomes around it ---------------------

export const PACK_HISTORY = 400; // days of packs kept (the rows behind them go after 12 months anyway)
const MAX_INPUTS = 200; // candidate values listed per group

/** Every value the pack could carry, with its samples, installs and days and how many more it needs (MIN_SAMPLES
 *  from MIN_INSTALLS installs over MIN_DAYS days; the samples here are not yet capped per install, buildTuning caps
 *  them). Counts only: no install id leaves this function. */
export function tuningInputs(rows, min = MIN_SAMPLES, minInstalls = MIN_INSTALLS, minDays = MIN_DAYS) {
  const m = {};
  let day = "";
  const add = (group, key, id, fields) => {
    const e = ((m[group] ??= {})[key] ??= { sum: {}, ids: new Set(), days: new Set() });
    for (const [f, v] of Object.entries(fields)) e.sum[f] = (e.sum[f] ?? 0) + (Number(v) || 0);
    e.ids.add(id);
    if (day) e.days.add(day);
  };
  for (const { install_id: id, day: dd, d } of rows) {
    day = dd || "";
    for (const dim of ["solids", "faces"]) for (const [b, t] of Object.entries(d.by_size?.[dim] ?? {})) add("deadlines", `${dim}|${b}`, id, { n: t.n });
    for (const [k, r] of Object.entries(d.routes ?? {})) add("routes", k, id, { n: r.n });
    for (const [op, r] of Object.entries(d.refine ?? {})) add("refine_off", op, id, { n: r.keep });
    for (const [cls, n] of Object.entries(d.errors ?? {})) add("hints", cls, id, { n });
    for (const [k, t] of Object.entries(d.topics ?? {})) add("topic_order", k, id, { n: t.read });
    for (const [f, by] of Object.entries(d.feature_fail ?? {})) for (const [cls, n] of Object.entries(by)) add("feature_hints", `${f}|${cls}`, id, { n });
    for (const [k, r] of Object.entries(d.part_routes ?? {})) add("part_routes", k, id, { n: r.n });
    for (const [k, a] of Object.entries(d.agents ?? {})) add("model_hint", k, id, { runs: a.runs, passed: a.passed, accepted: a.accepted });
  }
  const groups = {};
  for (const [g, km] of Object.entries(m)) {
    groups[g] = Object.entries(km)
      .map(([key, e]) => {
        const n = g === "model_hint" ? Math.max(e.sum.runs ?? 0, e.sum.passed ?? 0, e.sum.accepted ?? 0) : e.sum.n ?? 0;
        return { key, n, installs: e.ids.size, days: e.days.size, need: Math.max(0, min - n),
                 need_installs: Math.max(0, minInstalls - e.ids.size), need_days: Math.max(0, minDays - e.days.size) };
      })
      .sort((a, b) => b.n - a.n || a.key.localeCompare(b.key))
      .slice(0, MAX_INPUTS);
  }
  return { rows: rows.length, installs: new Set(rows.map((r) => r.install_id)).size, min_samples: min, min_installs: minInstalls,
           min_days: minDays, max_share: MAX_SHARE, groups };
}

/** A pack's outputs as flat values: "group|key" -> {group, key, value, rate?, n?}. */
export function packValues(pack) {
  const out = {};
  const put = (group, key, value, extra = {}) => (out[`${group}|${key}`] = { group, key, value, ...extra });
  const p = pack || {};
  for (const dim of ["solids", "faces"]) for (const [b, v] of Object.entries(p.deadlines?.[dim] ?? {})) put("deadlines", `${dim}|${b}`, v.coef, { n: v.n, p90: v.p90 });
  for (const [brief, v] of Object.entries(p.routes ?? {})) put("routes", brief, v.route, { rate: v.rate, n: v.n });
  for (const [op, v] of Object.entries(p.refine_off ?? {})) put("refine_off", op, "off", { rate: v.undo_rate, n: v.n });
  for (const [cls, v] of Object.entries(p.hints ?? {})) put("hints", cls, "hint", { n: v.n });
  for (const [part, list] of Object.entries(p.topic_order ?? {})) put("topic_order", part, list.join(" > "));
  for (const [f, list] of Object.entries(p.feature_hints ?? {})) put("feature_hints", f, list.map((h) => h.error).join(", "), { n: list.reduce((a, h) => a + h.n, 0) });
  for (const [part, v] of Object.entries(p.part_routes ?? {})) put("part_routes", part, v.route, { rate: v.rate, n: v.n });
  for (const [part, v] of Object.entries(p.model_hint ?? {})) put("model_hint", part, `${v.agent} · ${v.model} · ${v.effort}`, { rate: v.rate, n: v.n });
  return out;
}

/** What moved from one pack to the next: values added, removed, or changed (a number or a rate by 0.05 or more, any
 *  text). Each change carries the samples behind the new value: its confidence. */
export function packDiff(prev, next) {
  const a = packValues(prev);
  const b = packValues(next);
  const out = [];
  const moved = (x, y) =>
    typeof x.value === "number" && typeof y.value === "number"
      ? Math.abs(x.value - y.value) >= 0.05
      : x.value !== y.value || (x.rate !== undefined && y.rate !== undefined && Math.abs(x.rate - y.rate) >= 0.05);
  for (const [k, y] of Object.entries(b)) {
    const x = a[k];
    if (!x) out.push({ kind: "added", group: y.group, key: y.key, to: y.value, rate: y.rate, n: y.n });
    else if (moved(x, y)) out.push({ kind: "changed", group: y.group, key: y.key, from: x.value, to: y.value, from_rate: x.rate, rate: y.rate, n: y.n });
  }
  for (const [k, x] of Object.entries(a)) if (!b[k]) out.push({ kind: "removed", group: x.group, key: x.key, from: x.value, n: x.n });
  return out;
}

/** The design outcomes per day, for the before and after of each pack: proof PASS/FAIL, tries and time buckets. */
export function dailyOutcomes(rows) {
  const out = {};
  for (const { day, d } of rows) {
    const o = (out[day] ??= { designs: 0, pass: 0, fail: 0, tries: {}, accept: {} });
    for (const n of Object.values(d.parts ?? {})) o.designs += n;
    for (const r of Object.values(d.proof ?? {})) {
      o.pass += r.PASS ?? 0;
      o.fail += r.FAIL ?? 0;
    }
    for (const by of Object.values(d.tries_to_pass ?? {})) deepAdd(o.tries, by);
    for (const by of Object.values(d.time_to_accept ?? {})) deepAdd(o.accept, by);
  }
  return out;
}

function unhex(h) {
  return new Uint8Array((h.match(/../g) || []).map((x) => parseInt(x, 16)));
}

/** Does `sig` verify for `body` under the public key of the Worker's signing seed? Also returns that public key, so
 *  the owner can compare it with form/tuning.py PUBKEY. */
export async function packSignature(body, sig, seedHex) {
  seedHex = String(seedHex ?? "").trim();
  if (!/^[0-9a-fA-F]{64}$/.test(seedHex)) return { status: "no key", public_key: "" };
  if (!/^[0-9a-f]{128}$/.test(sig || "")) return { status: "unsigned", public_key: "" };
  const der = unhex("302e020100300506032b657004220420" + seedHex);
  const priv = await crypto.subtle.importKey("pkcs8", der, { name: "Ed25519" }, true, ["sign"]);
  const { x } = await crypto.subtle.exportKey("jwk", priv);
  const raw = Uint8Array.from(atob(x.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  const pub = await crypto.subtle.importKey("raw", raw, { name: "Ed25519" }, false, ["verify"]);
  const ok = await crypto.subtle.verify({ name: "Ed25519" }, pub, unhex(sig), new TextEncoder().encode(body));
  return { status: ok ? "verified" : "invalid", public_key: hex(raw) };
}

async function algorithm(request, env, url) {
  if (!authorised(request, env)) return refused();
  const limit = Math.max(1, Math.min(PACK_HISTORY, Number(url.searchParams.get("packs")) || 120));
  const days = Math.max(1, Math.min(366, Number(url.searchParams.get("days")) || 90));
  const since = addDays(utcDay(), -days);
  const { results } = await env.DB.prepare("SELECT generated, body, sig, inputs FROM tuning_history ORDER BY generated DESC LIMIT ?1")
    .bind(limit)
    .all();
  const rows = (results || []).reverse();
  const packs = [];
  let prev = null;
  for (const r of rows) {
    const pack = JSON.parse(r.body);
    packs.push({ generated: r.generated, pack, inputs: JSON.parse(r.inputs), changes: packDiff(prev, pack), first: !prev });
    prev = pack;
  }
  const last = rows[rows.length - 1];
  const signature = last ? await packSignature(last.body, last.sig, env.TUNING_SIGNING_KEY) : { status: "none", public_key: "" };
  const impact = dailyOutcomes(await rowsSince(env, since));
  return json(
    { since, min_samples: MIN_SAMPLES, min_installs: MIN_INSTALLS, min_days: MIN_DAYS, max_share: MAX_SHARE, packs, signature, impact,
      note: "Before and after a pack is a correlation over the outcomes of those days, not proof that the pack caused it." },
    200,
    { ...CORS, "cache-control": "no-store" },
  );
}

// ---- the owner's dashboard page: static files from dashboard/ (Workers static assets), only under /dashboard --------
// The page holds no data: it asks /v1/stats and /v1/stats/algorithm with the token the owner pasted (kept in the
// browser's localStorage, sent only as a bearer header). Strict headers: no inline script or style, no framing, no index.

// every page is the same shell (index.html); app.js draws the page the path names
export const DASHBOARD_PAGES = ["overview", "growth", "marketing", "health", "usage", "quality", "algorithm", "report", "sending"];
export const DASHBOARD_FILES = {
  "": "index.html",
  ...Object.fromEntries(DASHBOARD_PAGES.map((p) => [p, "index.html"])),
  ...Object.fromEntries(["app.css", "app.js", "common.js", "pages.js", "algorithm.js", "report.js", "sending.js", "mark.svg", "geist.woff2", "geist-mono.woff2"].map((f) => [f, f])),
};
const DASHBOARD_TYPES = { html: "text/html; charset=utf-8", css: "text/css; charset=utf-8", js: "text/javascript; charset=utf-8",
  svg: "image/svg+xml", woff2: "font/woff2" };
export const DASHBOARD_CSP = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; " +
  "connect-src 'self'; manifest-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
export const DASHBOARD_HEADERS = {
  "content-security-policy": DASHBOARD_CSP,
  "x-frame-options": "DENY",
  "x-robots-tag": "noindex, nofollow, noarchive",
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "cross-origin-opener-policy": "same-origin",
  "cross-origin-resource-policy": "same-origin",
  "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
  "strict-transport-security": "max-age=31536000",
  "cache-control": "no-cache",
};

async function dashboard(request, env, url) {
  const rest = url.pathname.replace(/^\/dashboard\/?/, "").replace(/\/$/, "");
  const name = Object.hasOwn(DASHBOARD_FILES, rest) ? DASHBOARD_FILES[rest] : undefined;
  const plain = (status, text) => new Response(text, { status, headers: { ...DASHBOARD_HEADERS, "content-type": "text/plain; charset=utf-8" } });
  if (!name) return plain(404, "Not found.");
  if (!env.ASSETS) return plain(503, "The dashboard files are not deployed with this Worker.");
  // only the file's own path goes to the asset store: no header of the request (its Authorization least of all)
  const r = await env.ASSETS.fetch(new Request(new URL(`/${name}`, url.origin)));
  if (!r.ok) return plain(404, "Not found.");
  const type = DASHBOARD_TYPES[name.split(".").pop()];
  return new Response(request.method === "HEAD" ? null : r.body, { status: 200, headers: { ...DASHBOARD_HEADERS, "content-type": type } });
}

// ---- growth, health and quality over time (E14): read-only, from the same tables, never an install id out ---------

const dayNum = (day) => Math.round(Date.parse(`${day}T00:00:00Z`) / 864e5);
const weekStart = (day) => {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7)); // Monday
  return utcDay(d);
};
const sumOf = (m) => Object.values(m || {}).reduce((a, v) => a + (typeof v === "number" ? v : sumOf(v)), 0);

/** Retention, cohorts and the opt-in funnel from (install, day) activity and each install's first day. */
export function retention(firsts, activity, since, today = utcDay()) {
  const first = new Map(firsts.map((r) => [r.install_id, r.first]));
  const daysOf = new Map();
  for (const { install_id, day } of activity) (daysOf.get(install_id) ?? daysOf.set(install_id, new Set()).get(install_id)).add(day);
  const last = dayNum(today) - 1; // the newest finished day
  const rolling = Object.fromEntries([1, 7, 30].map((k) => [`d${k}`, { eligible: 0, retained: 0 }]));
  const cohorts = {};
  for (const [id, f] of first) {
    if (f < since) continue;
    const seen = [...(daysOf.get(id) ?? [])].map(dayNum);
    const f0 = dayNum(f);
    for (const k of [1, 7, 30]) {
      if (f0 + k > last) continue;
      rolling[`d${k}`].eligible += 1;
      if (seen.some((x) => x >= f0 + k)) rolling[`d${k}`].retained += 1;
    }
    const c = (cohorts[weekStart(f)] ??= { size: 0, weeks: [] });
    c.size += 1;
    for (const w of new Set(seen.filter((x) => x >= f0).map((x) => Math.floor((x - f0) / 7)))) c.weeks[w] = (c.weeks[w] ?? 0) + 1;
  }
  for (const c of Object.values(cohorts)) c.weeks = Array.from({ length: c.weeks.length }, (_, i) => c.weeks[i] ?? 0);
  return { rolling, cohorts };
}

/** Per day: sharing installs, weekly and monthly sharing installs, new ones, designs made, accepted and exported. */
export function dailyGrowth(rows, firsts, activity, since, today = utcDay()) {
  const out = {};
  for (let d = since; d <= today; d = addDays(d, 1)) out[d] = { sharing: 0, wau: 0, mau: 0, new: 0, designs: 0, accepted: 0, exports: 0 };
  const byDay = new Map();
  for (const { install_id, day } of activity) (byDay.get(day) ?? byDay.set(day, new Set()).get(day)).add(install_id);
  for (const day of Object.keys(out)) {
    const w = new Set();
    const m = new Set();
    for (let i = 0; i < 30; i++) {
      const ids = byDay.get(addDays(day, -i));
      if (!ids) continue;
      for (const id of ids) {
        m.add(id);
        if (i < 7) w.add(id);
      }
    }
    out[day].sharing = byDay.get(day)?.size ?? 0;
    out[day].wau = w.size;
    out[day].mau = m.size;
  }
  for (const { first } of firsts) if (out[first]) out[first].new += 1;
  for (const { day, d } of rows) {
    const o = out[day];
    if (!o) continue;
    o.designs += sumOf(d.parts);
    o.accepted += sumOf(d.time_to_accept);
    o.exports += sumOf(d.exports);
  }
  return out;
}

/** The opt-in funnel for installs first seen since `since`: made a design, accepted one, exported one. */
export function optinFunnel(rows, firsts, since) {
  const fresh = new Set(firsts.filter((r) => r.first >= since).map((r) => r.install_id));
  const made = new Set();
  const accepted = new Set();
  const exported = new Set();
  for (const { install_id, d } of rows) {
    if (!fresh.has(install_id)) continue;
    if (sumOf(d.parts) > 0) made.add(install_id);
    if (sumOf(d.time_to_accept) > 0) accepted.add(install_id);
    if (sumOf(d.exports) > 0) exported.add(install_id);
  }
  return { new_installs: fresh.size, made: made.size, accepted: accepted.size, exported: exported.size };
}

/** The design outcomes per app version, so quality can be read release by release. */
export function qualityByVersion(rows) {
  const out = {};
  for (const { app, d } of rows) {
    const q = (out[app] ??= { designs: 0, tries: {}, accept: {}, edits: {}, proof: { PASS: 0, FAIL: 0, UNPROVEN: 0 }, feature_fail: 0 });
    q.designs += sumOf(d.parts);
    for (const by of Object.values(d.tries_to_pass ?? {})) deepAdd(q.tries, by);
    for (const by of Object.values(d.time_to_accept ?? {})) deepAdd(q.accept, by);
    for (const by of Object.values(d.edits_after ?? {})) deepAdd(q.edits, by);
    for (const r of Object.values(d.proof ?? {})) deepAdd(q.proof, r);
    q.feature_fail += sumOf(d.feature_fail);
  }
  return out;
}

/** The anonymous count per day and per version: totals, failed starts, and the version mix (for adoption). */
export function pingSeries(results) {
  const days = {};
  const versions = {};
  for (const r of results) {
    const d = (days[r.day] ??= { total: 0, failed: 0, by_version: {} });
    d.total += r.n;
    if (!r.started_ok) d.failed += r.n;
    d.by_version[r.app] = (d.by_version[r.app] ?? 0) + r.n;
    const v = (versions[r.app] ??= { total: 0, failed: 0, first: r.day, last: r.day });
    v.total += r.n;
    if (!r.started_ok) v.failed += r.n;
    if (r.day < v.first) v.first = r.day;
    if (r.day > v.last) v.last = r.day;
  }
  return { days, versions };
}

async function growth(request, env, url) {
  if (!authorised(request, env)) return refused();
  const days = Math.max(1, Math.min(366, Number(url.searchParams.get("days")) || 90));
  const today = utcDay();
  const since = addDays(today, -days);
  const { results: firsts } = await env.DB.prepare("SELECT install_id, MIN(day) AS first FROM days GROUP BY install_id").all();
  const { results: activity } = await env.DB.prepare("SELECT DISTINCT install_id, day FROM days WHERE day >= ?1").bind(addDays(since, -30)).all();
  const rows = await rowsSince(env, since);
  const { results: pings } = await env.DB.prepare("SELECT day, app, started_ok, n, first FROM pings WHERE day >= ?1").bind(since).all();
  return json(
    {
      since,
      daily: dailyGrowth(rows, firsts || [], activity || [], since, today),
      ping: pingSeries(pings || []),
      retention: retention(firsts || [], activity || [], since, today),
      funnel: { ...optinFunnel(rows, firsts || [], since), first_launches: (pings || []).reduce((a, r) => a + (r.first ?? 0), 0) },
      quality_by_version: qualityByVersion(rows),
      note: "Weekly, monthly, new and retained installs count only installs that share statistics (opt-in); the anonymous count has no id.",
    },
    200,
    { ...CORS, "cache-control": "no-store" },
  );
}

// ---- marketing numbers (E14): daily snapshots the collection workflow posts (public GitHub and Discord numbers, the
// site's cookieless Web Analytics). Same bearer token; checked for shape and size; nothing about a person. ----------

export const MARKETING_SOURCES = ["github", "discord", "site", "sponsors"];
export const MAX_MARKETING = 256 * 1024;
const MKEY = /^[A-Za-z0-9_.:/ -]{1,64}$/;

function cleanValue(v, depth, budget) {
  if (--budget.n < 0) throw new Invalid("the snapshot has too many values");
  if (v === null || typeof v === "boolean") return v;
  if (typeof v === "number") {
    if (!Number.isFinite(v) || Math.abs(v) > 1e12) throw new Invalid("a number is out of range");
    return v;
  }
  if (typeof v === "string") {
    // public text only (a referrer's host, a page path, a release tag); control characters are dropped, length capped
    return v.replace(/[\u0000-\u001f\u007f]/g, "").slice(0, 200);
  }
  if (depth > 6) throw new Invalid("the snapshot is nested too deeply");
  if (Array.isArray(v)) {
    if (v.length > 1000) throw new Invalid("a list is too long");
    return v.map((x) => cleanValue(x, depth + 1, budget));
  }
  if (typeof v === "object") {
    const out = {};
    for (const [k, x] of Object.entries(v)) {
      if (!MKEY.test(k)) throw new Invalid("a key is not a plain name");
      out[k] = cleanValue(x, depth + 1, budget);
    }
    return out;
  }
  throw new Invalid("a value is not JSON data");
}

/** {day, github?, discord?, site?, sponsors?}: the day is today or one of the three days before. */
export function validateMarketing(b, today = utcDay()) {
  obj(b, "snapshot");
  keysOnly(b, ["day", ...MARKETING_SOURCES], "snapshot");
  if (!DAY.test(b.day ?? "") || b.day > today || b.day < addDays(today, -3)) throw new Invalid("day is not a recent day");
  const budget = { n: 20000 };
  const out = { day: b.day };
  for (const s of MARKETING_SOURCES) if (s in b) out[s] = cleanValue(obj(b[s], s), 0, budget);
  if (Object.keys(out).length === 1) throw new Invalid("the snapshot has no source");
  return out;
}

async function marketingIn(request, env, today) {
  if (!authorised(request, env)) return refused();
  const len = Number(request.headers.get("content-length") || 0);
  if (len > MAX_MARKETING) return fail(413, "The snapshot is larger than 256 KB.");
  const buf = await request.arrayBuffer();
  if (buf.byteLength > MAX_MARKETING) return fail(413, "The snapshot is larger than 256 KB.");
  let snap;
  try {
    snap = validateMarketing(JSON.parse(new TextDecoder().decode(buf)), today);
  } catch (e) {
    return fail(400, e instanceof Invalid ? e.message : "The snapshot is not JSON.");
  }
  // one row per day and source: the hourly collector posts the same day again and again, and each post replaces the
  // day's numbers (an upsert, never a new row), with the time it was written
  const stmt = env.DB.prepare(
    "INSERT INTO marketing (day, source, data, updated) VALUES (?1, ?2, ?3, ?4) " +
      "ON CONFLICT (day, source) DO UPDATE SET data = excluded.data, updated = excluded.updated",
  );
  const sources = MARKETING_SOURCES.filter((s) => s in snap);
  const now = new Date().toISOString();
  await env.DB.batch(sources.map((s) => stmt.bind(snap.day, s, JSON.stringify(snap[s]), now)));
  return json({ ok: true, day: snap.day, sources });
}

async function marketingOut(request, env, url) {
  if (!authorised(request, env)) return refused();
  const days = Math.max(1, Math.min(400, Number(url.searchParams.get("days")) || 90));
  const since = addDays(utcDay(), -days);
  const { results } = await env.DB.prepare("SELECT day, source, data, updated FROM marketing WHERE day >= ?1 ORDER BY day").bind(since).all();
  const out = {};
  const updated = {}; // per source, the newest time any of its rows was written (null for rows from before 0007)
  for (const r of results || []) {
    (out[r.day] ??= {})[r.source] = JSON.parse(r.data);
    if (r.updated && !(updated[r.source] > r.updated)) updated[r.source] = r.updated;
  }
  return json({ since, days: out, updated }, 200, { ...CORS, "cache-control": "no-store" });
}

// ---- close to live (GET /v1/stats/live, GET /v1/stats/github): the current UTC day as it fills, and the public
// GitHub numbers through a short cache. Same bearer token; counts only, never an install id. ------------------------

/** Today so far, from the anonymous count's counters (each copy adds one on its first start of the UTC day, so this
 * moves as copies start) and the rate table (one row per sharing install whose batch arrived today; counted, never
 * read out). Reads only the rows of today and yesterday: pings by its primary key (day first), rate is two days. */
async function live(request, env) {
  if (!authorised(request, env)) return refused();
  const today = utcDay();
  const yesterday = addDays(today, -1);
  const { results } = await env.DB.prepare("SELECT day, app, os, arch, started_ok, n, first FROM pings WHERE day >= ?1 AND day <= ?2")
    .bind(yesterday, today)
    .all();
  const totals = pingTotals(results || []);
  const firsts = {};
  for (const r of results || []) firsts[r.day] = (firsts[r.day] ?? 0) + (r.first ?? 0);
  const of = (day) => ({ installs: totals[day]?.total ?? 0, failed: totals[day]?.failed ?? 0, new: firsts[day] ?? 0, by_version: totals[day]?.by_version ?? {}, by_os: totals[day]?.by_os ?? {} });
  const batches = await env.DB.prepare("SELECT COUNT(*) AS n FROM rate WHERE kind = 'ingest' AND day = ?1 AND n > 0").bind(today).first();
  const latest = await env.DB.prepare("SELECT MAX(day) AS day FROM days").first();
  return json(
    {
      day: today,
      now: new Date().toISOString(),
      today: of(today),
      yesterday: of(yesterday),
      summaries: { batches_today: batches?.n ?? 0, latest_day: latest?.day ?? null },
      note: "Live: a copy is counted on its first start of the UTC day. Usage summaries cover finished days only and arrive once a day per sharing install.",
    },
    200,
    { ...CORS, "cache-control": "no-store" },
  );
}

export const GITHUB_REPO = "kaizensx/form-studio";
export const GITHUB_TTL_MS = 5 * 60 * 1000; // the dashboard's numbers are at most this old
export const GITHUB_FORCE_MS = 60 * 1000; // a forced refresh (the dashboard's Refresh button) asks GitHub at most this often
const GITHUB_RELEASES = 5;

async function githubJson(env, path) {
  const headers = { accept: "application/vnd.github+json", "x-github-api-version": "2022-11-28", "user-agent": "form-telemetry" };
  if (env.GITHUB_TOKEN) headers.authorization = `Bearer ${env.GITHUB_TOKEN}`; // optional Worker secret; public routes need none
  const r = await (env.UPSTREAM_FETCH ?? fetch)(`https://api.github.com${path}`, { headers });
  if (!r.ok) throw new Error(`GitHub answered ${r.status}`);
  return r.json();
}

/** The public numbers from GitHub's REST API: the repository's counts and the latest releases' downloads per asset. */
export async function fetchGitHub(env, repo = GITHUB_REPO) {
  const [r, rel, prs] = await Promise.all([
    githubJson(env, `/repos/${repo}`),
    githubJson(env, `/repos/${repo}/releases?per_page=${GITHUB_RELEASES}`),
    // open_issues_count counts pull requests too: the search's total splits them (a missing search leaves it out)
    githubJson(env, `/search/issues?q=${encodeURIComponent(`repo:${repo} is:pr is:open`)}&per_page=1`).catch(() => null),
  ]);
  const openPrs = Number.isInteger(prs?.total_count) ? prs.total_count : null;
  const releases = (Array.isArray(rel) ? rel : []).filter((x) => !x.draft).slice(0, GITHUB_RELEASES).map((x) => {
    const assets = (x.assets || []).slice(0, 50).map((a) => ({ name: String(a.name).slice(0, 200), downloads: a.download_count | 0 }));
    return { tag: String(x.tag_name).slice(0, 64), published: String(x.published_at || "").slice(0, 10), prerelease: Boolean(x.prerelease), downloads: assets.reduce((s, a) => s + a.downloads, 0), assets };
  });
  return {
    repo,
    stars: r.stargazers_count | 0,
    forks: r.forks_count | 0,
    watchers: r.subscribers_count | 0,
    open_issues: openPrs === null ? r.open_issues_count | 0 : Math.max(0, (r.open_issues_count | 0) - openPrs),
    open_prs: openPrs,
    issues_include_prs: openPrs === null,
    releases,
  };
}

/** GET /v1/stats/github[?refresh=1]: the cached answer while it is under 5 minutes old; ?refresh=1 asks GitHub now,
 * unless anyone asked in the last minute (then the cached answer comes back with `throttled`). One row in live_cache,
 * shared by every Cloudflare location, so the limit holds however many tabs click. A failed ask keeps the last good
 * answer and says `stale`. */
async function githubLive(request, env, url, now = Date.now()) {
  if (!authorised(request, env)) return refused();
  const force = url.searchParams.get("refresh") === "1";
  const row = await env.DB.prepare("SELECT fetched, tried, data FROM live_cache WHERE key = 'github'").first();
  const cached = row && row.fetched ? JSON.parse(row.data) : null;
  const fresh = cached && now - row.fetched < GITHUB_TTL_MS;
  const recent = row && now - row.tried < GITHUB_FORCE_MS;
  const answer = (data, fetched, extra = {}) =>
    json({ ...data, fetched_at: new Date(fetched).toISOString(), age_s: Math.round((now - fetched) / 1000), ...extra }, 200, { ...CORS, "cache-control": "no-store" });
  if (cached && (fresh && !force || recent)) return answer(cached, row.fetched, { cached: true, throttled: force && recent, retry_after_s: recent ? Math.ceil((GITHUB_FORCE_MS - (now - row.tried)) / 1000) : 0 });
  if (!cached && recent) return fail(503, "GitHub was asked less than a minute ago; try again shortly.");
  // claim the attempt first, so concurrent requests see it and do not all go to GitHub
  await env.DB.prepare(
    "INSERT INTO live_cache (key, fetched, tried, data) VALUES ('github', 0, ?1, '{}') ON CONFLICT (key) DO UPDATE SET tried = excluded.tried",
  ).bind(now).run();
  try {
    const data = await fetchGitHub(env);
    await env.DB.prepare("UPDATE live_cache SET fetched = ?1, data = ?2 WHERE key = 'github'").bind(now, JSON.stringify(data)).run();
    return answer(data, now, { cached: false });
  } catch (e) {
    if (cached) return answer(cached, row.fetched, { cached: true, stale: true, error: String(e?.message || "GitHub did not answer").slice(0, 120) });
    return fail(502, "GitHub did not answer.");
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const today = utcDay();
    try {
      if (url.pathname === "/v1/ping" && request.method === "POST") return await ping(request, env, today);
      if (url.pathname === "/v1/ingest" && request.method === "POST") return await ingest(request, env, today);
      const m = url.pathname.match(/^\/v1\/install\/([^/]+)$/);
      if (m && request.method === "DELETE") return await remove(m[1], env, today);
      if (url.pathname === "/v1/tuning" && request.method === "GET") return await tuningPack(env);
      if (url.pathname === "/v1/schedule" && request.method === "GET") return await scheduleOut(env);
      if (url.pathname === "/v1/stats" && request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
      if (url.pathname === "/v1/stats" && request.method === "GET") return await stats(request, env, url);
      if (url.pathname.startsWith("/v1/stats/") && request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
      if (url.pathname === "/v1/stats/algorithm" && request.method === "GET") return await algorithm(request, env, url);
      if (url.pathname === "/v1/stats/growth" && request.method === "GET") return await growth(request, env, url);
      if (url.pathname === "/v1/stats/marketing" && request.method === "GET") return await marketingOut(request, env, url);
      if (url.pathname === "/v1/stats/live" && request.method === "GET") return await live(request, env);
      if (url.pathname === "/v1/stats/github" && request.method === "GET") return await githubLive(request, env, url);
      if (url.pathname === "/v1/stats/schedule" && (request.method === "GET" || request.method === "POST")) return await scheduleAdmin(request, env);
      if (url.pathname === "/v1/marketing" && request.method === "POST") return await marketingIn(request, env, today);
      if (/^\/dashboard(\/|$)/.test(url.pathname) && (request.method === "GET" || request.method === "HEAD")) return await dashboard(request, env, url);
      return fail(404, "Not found.");
    } catch {
      return fail(500, "Something went wrong."); // nothing about the request is logged
    }
  },
  async scheduled(_event, env, ctx) {
    ctx.waitUntil(daily(env));
  },
};
