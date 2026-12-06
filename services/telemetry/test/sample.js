// Made-up numbers for looking at the dashboard locally (test/local.js --sample) and for its render test. They are
// written straight into the local D1 stand-in: never sent to the live Worker. Deterministic (a seeded generator).
import { daily } from "../src/index.js";

function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32);
}
const dayOf = (n, now = new Date()) => { const d = new Date(now); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };

export async function fillSample(env, { days = 75, installs = 90, seed = 7 } = {}) {
  const r = rng(seed);
  const pick = (list) => list[Math.floor(r() * list.length)];
  const int = (a, b) => a + Math.floor(r() * (b - a + 1));
  const version = (n) => (n >= -12 ? "1.1.0" : n >= -40 ? "1.0.1" : "1.0.0");
  const db = env.DB.raw;

  // the anonymous count: grows from ~40 to ~180 a day; a new version takes over in about a week
  const ping = db.prepare("INSERT INTO pings (day, app, os, arch, started_ok, n, first) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET n = n + excluded.n, first = first + excluded.first");
  for (let n = -days; n <= 0; n++) {
    const total = Math.round((40 + (days + n) * 1.9) * (0.85 + r() * 0.3) * (n === 0 ? 0.45 : 1));
    for (let i = 0; i < total; i++) {
      const fresh = version(n);
      const age = n - (fresh === "1.1.0" ? -12 : fresh === "1.0.1" ? -40 : -days);
      const app = r() < Math.min(0.92, 0.2 + age * 0.11) ? fresh : version(n - 30);
      const os = r() < 0.62 ? ["macos", "arm64"] : r() < 0.7 ? ["windows", "x64"] : ["linux", "x64"];
      ping.run(dayOf(n), app, os[0], os[1], r() < 0.985 ? 1 : 0, 1, r() < 0.05 ? 1 : 0);
    }
  }

  // opt-in installs: each starts on some day and comes back less and less
  const row = db.prepare("INSERT OR REPLACE INTO days (install_id, day, app, os, arch, renderer, data, received) VALUES (?, ?, ?, ?, ?, ?, ?, ?)");
  const pending = []; // [day number, row]: written day by day below, so each day's pack sees only the days before it
  for (let i = 0; i < installs; i++) {
    const id = Array.from({ length: 32 }, () => "0123456789abcdef"[int(0, 15)]).join("");
    const start = -int(1, days);
    const keep = 0.25 + r() * 0.5;
    const hw = { cores: pick(["5-8", "9-16", "9-16", "17+", "3-4"]), ram: pick(["8-16g", "16-32g", "16-32g", "32-64g", "64g+"]), gpu: pick(["apple", "apple", "nvidia", "amd", "intel", "software"]) };
    const heard = pick(["github", "github", "reddit", "youtube", "friend", "search", "ai_assistant", "x", "discord"]);
    const score = pick(["9-10", "9-10", "9-10", "7-8", "7-8", "0-6"]);
    for (let n = start; n < 0; n++) {
      if (n !== start && r() > keep * Math.exp((start - n) / 60)) continue;
      const better = n > -25 ? 1 : 0; // later days go better, so packs and quality move
      const kind = pick(["bracket", "bracket", "enclosure", "enclosure", "gear", "holder", "adapter", "mechanism"]);
      const made = int(1, 4);
      const d = {
        day: dayOf(n), app: version(n), os: "macos", arch: "arm64", renderer: "gpu",
        tools: {
          create_design: { n: made + 1, fail: int(0, 1), p50: int(900, 2400), p90: int(3000, 9000), p99: 12000 },
          edit_design: { n: int(2, 9), fail: int(0, 1), p50: int(400, 1500), p90: int(2500, 7000), p99: 9000 },
          "export:step": { n: made, fail: 0, p50: int(200, 800), p90: int(900, 2500), p99: 3000 },
          get_project: { n: int(1, 6), fail: 0, p50: int(80, 300), p90: int(400, 1200), p99: 1500 },
          run_pipeline: { n: int(0, 2), fail: int(0, 1), p50: int(5000, 20000), p90: int(20000, 60000), p99: 80000 },
        },
        errors: r() < 0.4 ? { [pick(["KernelTimeout", "StdFail_NotDone", "ValueError", "Standard_ConstructionError"])]: int(1, 3) } : {},
        sizes: {},
        by_size: { solids: { "2-5": { n: int(3, 8), fail: int(0, 1), p50: 900, p90: int(2500, 4000) } }, faces: { "100-999": { n: int(3, 8), fail: 0, p50: 700, p90: int(2000, 3500) }, "1k-9k": { n: int(1, 4), fail: int(0, 1), p50: 2500, p90: int(7000, 11000) } } },
        features: { fillet: int(1, 6), shell: int(0, 3), pattern: int(0, 2), hole: int(1, 5) },
        routes: { "prismatic|kernel": { n: 5, ok: 4 + better }, "skin+features|subd_cage": { n: 3, ok: 1 + better }, "mechanism|kernel": { n: 2, ok: 1 } },
        refine: { fillet_tiers: { keep: 4, undo: int(0, 1) }, parting_line: { keep: 3, undo: int(1, 3) } },
        parts: { [kind]: made },
        tries_to_pass: { [kind]: { [pick(better ? ["1", "1", "1", "2", "3-5"] : ["1", "2", "2", "3-5", "6-10"])]: made } },
        edits_after: { person: { [pick(["1", "2-3", "2-3", "4-10"])]: 1 }, agent: { [pick(["1", "1", "2-3"])]: 1 } },
        time_to_accept: { [kind]: { [pick(better ? ["1-5m", "5-15m", "5-15m", "15-60m"] : ["5-15m", "15-60m", "15-60m", "1-4h"])]: int(0, made) } },
        proof: { bbox: { PASS: 3, FAIL: 1 - better, UNPROVEN: 0 }, hole_count: { PASS: 2, FAIL: 1, UNPROVEN: 0 }, min_wall: { PASS: 1 + better, FAIL: 1, UNPROVEN: 1 } },
        feature_fail: { fillet: { StdFail_NotDone: int(2, 5), Standard_ConstructionError: int(0, 2) }, shell: { BRepOffset_NotDone: int(0, 2) }, loft: { ValueError: int(0, 1) } },
        feature_retries: { fillet: { [pick(["1", "2", "3-5"])]: 1 } },
        topics: { [`${kind}|core`]: { read: 3, passed: 2 + better, accepted: 2 }, [`${kind}|dfm`]: { read: 2, passed: 1, accepted: 1 }, [`${kind}|aesthetics`]: { read: 2, passed: 2, accepted: 1 + better } },
        part_routes: { [`${kind}|prismatic`]: { n: 3, ok: 2 + better }, [`${kind}|skin+features`]: { n: 2, ok: 1 } },
        picks: { [pick(["concept_1_of_3", "concept_2_of_3", "concept_3_of_3", "switch"])]: 1 },
        undo: { revision: int(0, 3), refine: int(0, 1) },
        exports: { [pick(["step", "step", "stl", "3mf", "glb"])]: made },
        physical: {},
        agents: { [`${kind}|claude|claude-opus-5-5|${pick(["high", "medium", "xhigh"])}`]: { runs: made + 1, passed: made, accepted: made - (r() < 0.3 ? 1 : 0) }, ...(r() < 0.35 ? { [`${kind}|codex|gpt-5|medium`]: { runs: 2, passed: 1, accepted: 1 } } : {}) },
        cost: { [kind]: { [pick(["10-49c", "50-199c", "50-199c", "200-999c"])]: made } },
        tokens: { [kind]: { [pick(["10k-99k", "100k-999k", "100k-999k"])]: made } },
        // how the app is used (E12), the two optional questions (E16) and problem reports (E11)
        screens: { home: { [pick(["10-60s", "1-5m"])]: 1 }, work: { [pick(["5-30m", "30m-2h", "5-30m"])]: int(1, 2) }, designing: { [pick(["1-5m", "5-30m"])]: 1 } },
        panels: { [pick(["render", "settings_privacy", "settings_chat", "settings_apps", "settings_software", "variants", "slicer", "share", "parts"])]: int(1, 3), [pick(["concepts", "compare", "update", "import"])]: 1 },
        session_length: { [pick(["10-30m", "30-60m", "1-3h", "1-3h", "3-8h"])]: int(1, 2) },
        sessions: { [pick(["1", "1", "2", "3-5"])]: 1 },
        ...(n === start ? { funnel: Object.fromEntries(["app_started", "first_run_shown", "first_run_done", "home_shown", "consent_answered", "first_prompt", "first_design", "first_pass", "first_export", "first_accept"].slice(0, int(6, 10)).map((k) => [k, 1])) } : {}),
        discovered: r() < 0.3 ? { [pick(["render", "variants", "turntable", "share", "compare"])]: 1 } : {},
        settings_changed: r() < 0.2 ? { "refine.enabled": { false: 1 } } : {},
        start: { start: { [pick(hw.gpu === "software" ? ["2-5s", "5-10s"] : ["0.5-1s", "1-2s", "1-2s", "2-5s"])]: 1 }, first_frame: { [pick(["1-2s", "2-5s", "2-5s"])]: 1 } },
        frames: { work: { p50: { [pick(["8-16ms", "8-16ms", "16-33ms"])]: 1 }, p95: { [pick(hw.gpu === "software" ? ["50-100ms", "100ms+"] : ["16-33ms", "16-33ms", "33-50ms", "8-16ms"])]: 1 } },
                  home: { p50: { "0-8ms": 1 }, p95: { [pick(["8-16ms", "16-33ms"])]: 1 } } },
        memory: { [pick(["512m-1g", "1-2g", "1-2g", "2-4g"])]: 1 },
        hardware: hw,
        lang: { [pick(["en", "en", "en", "pt", "de", "es"])]: 1 },
        printers: r() < 0.4 ? { [pick(["bambu_x1", "bambu_p1", "prusa_mk4", "creality_k1"])]: 1 } : {},
        slicers: r() < 0.4 ? { [pick(["orca", "bambu", "prusa"])]: 1 } : {},
        mcp_clients: { [pick(["form_studio", "form_studio", "claude_code", "claude_desktop", "cursor", "codex"])]: 1 },
        modules: r() < 0.25 ? { [pick(["slicer.orca", "blender", "claude", "codex"])]: { [pick(["done", "done", "done", "failed", "cancelled"])]: 1 } } : {},
        ...(n === start ? { heard_from: { [heard]: 1 } } : {}),
        ...(n === start + 3 ? { nps: { [score]: 1 } } : {}),
        ...(r() < 0.18 ? { crashes: { [pick(["exception|25f4e79d0ecbfe83", "exception|25f4e79d0ecbfe83", "kernel_timeout|008c9de057e838ae", "native|7a1c0e93b2d4f611", "hang|c3d0b8a1e2f45690"])]: int(1, 2) } } : {}),
      };
      pending.push([n, [id, d.day, d.app, d.os, d.arch, d.renderer, JSON.stringify(d), d.day]]);
    }
  }

  // in-app updates, with their own generator (the rows above stay as they were): macOS and Linux land, Windows 1.1.0 →
  // 1.2.0 through the installer often ends with code 5 (files still in use), as the 1.2.0 release did
  const ru = rng(seed + 101);
  const upick = (list) => list[Math.floor(ru() * list.length)];
  const uint = (a, b) => a + Math.floor(ru() * (b - a + 1));
  const blank = { renderer: "gpu", tools: {}, errors: {}, sizes: { solids: {}, faces: {} }, by_size: { solids: {}, faces: {} }, features: {}, routes: {}, refine: {} };
  for (let i = 0; i < 60; i++) {
    const id = Array.from({ length: 32 }, () => "0123456789abcdef"[Math.floor(ru() * 16)]).join("");
    const [os, arch, mode] = upick([["macos", "arm64", "swap"], ["macos", "arm64", "swap"], ["windows", "x64", "installer"], ["windows", "x64", "installer"], ["linux", "x64", "swap"]]);
    const late = ru() < 0.5;
    const [from, to, n] = late ? ["1.1.0", "1.2.0", -uint(1, 5)] : ["1.0.1", "1.1.0", -uint(8, 30)];
    const bad = os === "windows" && late ? ru() < 0.4 : ru() < 0.03;
    const outcome = bad ? upick(os === "windows" ? ["failed", "failed", "failed", "replaced"] : ["restored", "stale"]) : "ok";
    const key = `apply|${mode}|${from}|${to}`;
    const servers = os === "windows" ? upick(["0", "0", "1", "2-3"]) : "0";
    const updates = { results: { [key]: { [outcome]: 1 } }, codes: outcome === "failed" && mode === "installer" ? { [key]: { 5: 1 } } : {},
      tool_servers: { [key]: { [servers]: 1 } }, steps: { [to]: { offered: 1, downloaded: 1, started: 1 } } };
    row.run(id, dayOf(n), outcome === "ok" ? to : from, os, arch, "gpu", JSON.stringify({ day: dayOf(n), app: outcome === "ok" ? to : from, os, arch, ...blank, updates }), dayOf(n));
  }

  // the problem samples (one per signature), as the app sends them
  const samp = db.prepare("INSERT OR REPLACE INTO crash_samples (sig, kind, \"where\", error, frames, dropped, app, first_day, last_day) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)");
  samp.run("25f4e79d0ecbfe83", "exception", "engine", "KeyError", JSON.stringify(["form.studio:Studio.commit:812", "form.server:make_handler.<locals>.Handler._post:1190"]), 9, "1.1.0", dayOf(-60), dayOf(-1));
  samp.run("008c9de057e838ae", "kernel_timeout", "kernel", "KernelTimeout", JSON.stringify(["form.kernel:op_view:0"]), 0, "1.1.0", dayOf(-50), dayOf(-2));
  samp.run("7a1c0e93b2d4f611", "native", "ui", "SIGSEGV", JSON.stringify([]), 0, "1.0.1", dayOf(-35), dayOf(-3));
  samp.run("c3d0b8a1e2f45690", "hang", "ui", "Hang", JSON.stringify(["form.app.bridge:Bridge.refresh:440", "form.app.workspace:Workspace.load:118"]), 2, "1.1.0", dayOf(-20), dayOf(-1));

  // marketing snapshots, one a day
  const mk = db.prepare("INSERT OR REPLACE INTO marketing (day, source, data, updated) VALUES (?, ?, ?, ?)");
  const stamp = new Date(Date.now() - 20 * 60000).toISOString(); // as if the hourly collector ran 20 minutes ago
  let stars = 120, members = 60, dl = { "v1.0.0": [0, 0, 0], "v1.0.1": [0, 0, 0], "v1.1.0": [0, 0, 0] };
  const assets = ["FORM-macos-arm64.zip", "FORM-windows-x64.zip", "FORM-linux-x64.AppImage"];
  const starsByDay = {};
  for (let n = -days; n <= 0; n++) {
    const day = dayOf(n);
    stars += int(1, 9) + (n === -30 ? 140 : 0);
    starsByDay[day] = stars;
    for (const tag of Object.keys(dl)) {
      const live = tag === "v1.1.0" ? n >= -12 : tag === "v1.0.1" ? n >= -40 : true;
      if (live) dl[tag] = dl[tag].map((v, i) => v + int(0, [9, 4, 2][i] * (tag === "v1.1.0" ? 3 : 1)));
    }
    const views = Array.from({ length: 14 }, (_, i) => ({ day: dayOf(n - 13 + i), count: int(80, 260), uniques: int(30, 110) }));
    mk.run(day, "github", JSON.stringify({
      stars, forks: Math.round(stars / 9), watchers: Math.round(stars / 14), open_issues: int(8, 20),
      views: { count: 0, uniques: 0, days: views }, clones: { days: views.map((v) => ({ day: v.day, count: Math.round(v.count / 6), uniques: Math.round(v.uniques / 5) })) },
      referrers: [{ referrer: "news.ycombinator.com", count: 420, uniques: 300 }, { referrer: "github.com", count: 210, uniques: 120 }, { referrer: "reddit.com", count: 160, uniques: 110 }, { referrer: "google.com", count: 90, uniques: 70 }],
      paths: [{ path: "/kaizensx/form-studio", title: "form-studio", count: 900, uniques: 500 }, { path: "/kaizensx/form-studio/releases", title: "Releases", count: 300, uniques: 210 }],
      releases: Object.entries(dl).map(([tag, v]) => ({ tag, assets: assets.map((name, i) => ({ name, downloads: v[i] })) })),
      ...(n === 0 ? { stars_by_day: starsByDay } : {}),
    }), stamp);
    if (n < 0) {
      const joins = int(1, 7), leaves = int(0, 2);
      members += joins - leaves;
      mk.run(day, "discord", JSON.stringify({ members, joins, leaves, messages: int(20, 140) }), stamp);
      mk.run(day, "site", JSON.stringify({
        visits: int(300, 900) + (n === -30 ? 2400 : 0), pageviews: int(900, 2600),
        paths: [{ path: "/form-studio/", n: int(200, 500) }, { path: "/form-studio/docs/", n: int(50, 150) }, { path: "/form-studio/showcase/", n: int(40, 120) }],
        referrers: [{ host: "news.ycombinator.com", n: int(10, 80) }, { host: "github.com", n: int(30, 90) }, { host: "google.com", n: int(10, 40) }],
        countries: [{ code: "US", n: int(100, 300) }, { code: "DE", n: int(40, 90) }, { code: "BR", n: int(30, 80) }, { code: "GB", n: int(20, 60) }],
        devices: [{ type: "desktop", n: int(250, 600) }, { type: "mobile", n: int(50, 200) }],
      }), stamp);
      mk.run(day, "sponsors", JSON.stringify({ count: 3 + Math.floor((days + n) / 12) }), stamp);
    }
  }

  // the summaries arrive day by day, and the daily job builds a tuning pack on each of the last 40 days
  pending.sort((a, b) => a[0] - b[0]);
  let i = 0;
  for (let n = -days; n <= 0; n++) {
    while (i < pending.length && pending[i][0] < n) row.run(...pending[i++][1]);
    if (n >= -40) await daily(env, new Date(`${dayOf(n)}T03:17:00Z`));
  }
}

/** A stand-in for GitHub's REST API (env.UPSTREAM_FETCH): made-up public numbers for the repository, its releases and
 *  the open pull request search. `calls` records every address asked, so a test can count how often GitHub was asked.
 *  `fail` makes every answer a 503. Nothing goes to the network. */
export function fakeGitHub({ calls = [], fail = false, stars = 312 } = {}) {
  const f = async (url) => {
    calls.push(String(url));
    const path = String(url).replace("https://api.github.com", "");
    const ok = (body) => new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
    if (fail) return new Response("{}", { status: 503 });
    if (/^\/repos\/[^/]+\/[^/?]+$/.test(path)) return ok({ stargazers_count: f.stars, forks_count: 31, subscribers_count: 12, open_issues_count: 17 });
    if (path.includes("/releases")) return ok([
      { tag_name: "v1.1.0", published_at: "2026-12-01T10:00:00Z", draft: false, prerelease: false, assets: [{ name: "FORM-macos-arm64.zip", download_count: 140 }, { name: "FORM-windows-x64.zip", download_count: 61 }] },
      { tag_name: "v1.1.0-rc.1", published_at: "2026-11-28T10:00:00Z", draft: false, prerelease: true, assets: [{ name: "FORM-macos-arm64.zip", download_count: 9 }] },
      { tag_name: "v9.9.9", draft: true, assets: [] },
    ]);
    if (path.startsWith("/search/issues")) return ok({ total_count: 5, items: [] });
    return new Response("{}", { status: 404 });
  };
  f.stars = stars;
  f.calls = calls;
  return f;
}
