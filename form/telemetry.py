"""Usage statistics, opt-in (docs/PRIVACY.md). Off until the person says yes; asked once, with an equal "No".

What leaves the computer, and only after a yes: a summary of the local log (form/usage_log.py) for each finished day
since the yes, and, for the kinds the owner's schedule sends hourly (form/stats_schedule.py), today so far. The exact fields are FIELDS below; build() makes nothing else and test_telemetry.py
checks that no path, name, address, chat text, prompt or geometry can get in. Settings › Privacy shows the exact
JSON that would be sent next (pending()).

    {"schema": 1, "install_id": "<32 hex, random, renewable>", "days": [
      {"day": "2026-12-01", "app": "1.0.0", "os": "macos", "arch": "arm64", "renderer": "gpu",
       "tools":    {"create_design": {"n": 12, "fail": 1, "refused": 2, "p50": 8400, "p90": 21000, "p99": 30500}},
       "errors":   {"KernelTimeout": 1},
       "sizes":    {"solids": {"2-5": 9}, "faces": {"100-999": 7}},
       "by_size":  {"faces": {"100-999": {"n": 7, "fail": 0, "p50": 6100, "p90": 9000}}, "solids": {...}},
       "features": {"refine": 3},
       "routes":   {"prismatic|kernel": {"n": 4, "ok": 4}},
       "refine":   {"parting_line": {"keep": 3, "undo": 1}}}]}

A day also carries how the app is used (APP_FIELDS, form/usage_app.py), the two optional answers (FEEDBACK_FIELDS)
and problem counts per signature (CRASH_FIELDS, form/crash.py); a batch carries, once per signature, the problem's
record ("crash_samples": kind, where, error class, Form Studio's own frames as module:function:line, how many other
frames were dropped). Each kind of data goes only when the yes covered it ([stats] kinds, DATA_KINDS).

A tool's "fail" counts real failures (an unexpected exception); "refused" counts calls answered with a refusal that
names what to change (usage_log.refusal: a StudioError, a RecipeError, a deliberate ToolError). Up to 1.1.0 "fail"
counted both and "refused" was not sent. Durations are milliseconds. Sizes are buckets, never counts. The install id is random (secrets.token_hex), kept in
<data>/.metrics/stats-id, never the update rollout id, and made anew by "Delete my data".

Where it goes: [stats] endpoint (a Cloudflare Worker, services/telemetry/, storage in the EU). Until the endpoint is
set (the default is a placeholder), the summary is kept here and nothing is sent. POST <endpoint>/v1/ingest, HTTPS
only, at most once per interval of the signed schedule (form/stats_schedule.py: hourly, daily or off per kind; it can
only narrow what the yes covered, never widen it), a batch of the unsent days, three tries with a pause, then silence
until the next interval.

Only after the yes: the yes records its moment (state since, since_t), and on that day only the lines written after it
are summarised (day_lines). A day the Worker refuses (400, naming it in "at") is dropped, kept in state "rejected" with
the reason, and the other days go at once; the Worker takes one batch per install a day (409 for another).

Off switches: [stats] share = false (the default), or FORM_NO_TELEMETRY=1 (also stops "Delete my data" from being
retried in the background; pressing it still sends the one delete request).

Tests and CI: start() runs one daily thread per process and none in a test or CI process (form.test_run, which also
sets FORM_NO_STATS_THREAD=1 and FORM_STATS_ENDPOINT=off there), and guard() refuses any address but this computer's
in such a process, so no test reaches the statistics service.

Only a release build sends (send_refusal): the daily count and the batches leave only a packaged app built from a
release tag (form.release_build). A checkout, a worktree, a test, CI or a bundle a developer built locally never posts
to the service, and the lines such a copy writes in the local log (usage_log "b") are never summarised by a release
build sharing the same data folder.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import platform
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__, usage_log

SCHEMA = 1
PLACEHOLDER = "https://form-telemetry.<subdomain>.workers.dev"   # what configs saved before the service existed hold
DEFAULT_ENDPOINT = "https://form-telemetry.form-studio-bot.workers.dev"
PRIVACY_URL = "https://kaizensx.github.io/form-studio/docs/privacy.html"
STATE = "stats-state.json"
ID_FILE = "stats-id"
TIMEOUT = 10.0
TRIES = (0.0, 2.0, 8.0)             # pauses before each try
MAX_DAYS = 14                       # days in one batch
MAX_AGE_DAYS = 30                   # an older unsent day is never sent
MAX_BYTES = 48_000                  # the Worker refuses more than 64 KB
MAX_KEYS = 120                      # tools, errors, features: the most used ones when there are more
SOLIDS = ((1, "1"), (5, "2-5"), (20, "6-20"), (100, "21-100"), (None, "101+"))
FACES = ((99, "0-99"), (999, "100-999"), (9_999, "1k-9k"), (99_999, "10k-99k"), (None, "100k+"))
# Every field a day can carry, and nothing else (test_telemetry.py and the Worker hold the same list)
BASE_FIELDS = ("day", "app", "os", "arch", "renderer", "tools", "errors", "sizes", "by_size", "features", "routes", "refine")
# design outcomes (form/usage_signal.py, docs/PRIVACY.md): counts and buckets keyed by fixed lists only
SIGNAL_FIELDS = ("parts", "tries_to_pass", "edits_after", "time_to_accept", "proof", "feature_fail", "feature_retries",
                 "topics", "part_routes", "picks", "undo", "exports", "physical", "agents", "cost", "tokens")
# how the app itself is used (form/usage_app.py, E12) and the two optional questions (E16)
APP_FIELDS = ("screens", "panels", "session_length", "sessions", "funnel", "discovered", "settings_changed", "start",
              "frames", "memory", "hardware", "lang", "printers", "slicers", "mcp_clients", "modules", "updates")
FEEDBACK_FIELDS = ("heard_from", "nps")
# problems and crashes (form/crash.py, E11): {"<kind>|<signature>": count}; each signature's record goes once in the
# batch's crash_samples
CRASH_FIELDS = ("crashes",)
FIELDS = BASE_FIELDS + SIGNAL_FIELDS + APP_FIELDS + FEEDBACK_FIELDS + CRASH_FIELDS
# The kinds of data a yes covers. An answer records the kinds it was given for ([stats] kinds); a major version that
# adds a kind asks again, saying what is new. An answer from before the kinds were recorded covered design_use only.
DATA_KINDS = ("design_use", "app_use", "problems")
LEGACY_KINDS = ("design_use",)
KIND_FIELDS = {"design_use": BASE_FIELDS[5:] + SIGNAL_FIELDS, "app_use": APP_FIELDS + FEEDBACK_FIELDS,
               "problems": CRASH_FIELDS}
KIND_TEXT = {"design_use": "how long tools take, how designs get to good and how they fail",
             "app_use": "how the app is used: screens, start time, frame times, how app updates went and the class of "
                        "your hardware",
             "problems": "problem and crash reports: where in Form Studio's own code something failed"}
MAX_SAMPLES = 40                    # crash records in one batch
TRIES_B = ((1, "1"), (2, "2"), (5, "3-5"), (10, "6-10"), (None, "11+"))
EDITS = ((1, "1"), (3, "2-3"), (10, "4-10"), (None, "11+"))
RETRIES = ((1, "1"), (2, "2"), (5, "3-5"), (None, "6+"))
MINUTES = ((1, "0-1m"), (5, "1-5m"), (15, "5-15m"), (60, "15-60m"), (240, "1-4h"), (1440, "4-24h"), (None, "1d+"))
CENTS = ((9, "0-9c"), (49, "10-49c"), (199, "50-199c"), (999, "200-999c"), (None, "1000c+"))
TOKENS = ((9_999, "0-9k"), (99_999, "10k-99k"), (999_999, "100k-999k"), (None, "1m+"))
# What each kind of name may look like in a batch (the Worker checks the same): names from Form Studio's own code are
# lower-case snake_case, a failure is an exception class name, a brief and a route come from fixed lists. Anything else
# (a path, a sentence, an address, a token or key, which have capitals, digits up front or hyphens) is dropped.
IDENT = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
ERROR = re.compile(r"^[A-Z][A-Za-z0-9_]{0,47}$")
BRIEFS = ("prismatic", "revolve", "skin+features", "mechanism")         # form/staged.py ROUTES
ROUTES = ("kernel", "subd_cage", "sculpt_recon", "procedural")          # form/router.py ROUTES
# An app version as sent (a day's "app", the count's "app_version"): plain X.Y.Z, so the Worker never stores free text
# (it checks the same). A build with a suffix (1.0.0-dev, 1.1.0.dev0) counts as its X.Y.Z; anything else is not sent.
VERSION_RE = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,6}$")
MAX_REJECTED = 60                   # days the Worker refused, kept here with the reason (state "rejected")
_lock = threading.Lock()


# ---- settings -------------------------------------------------------------------------------------------------------

def _stats(cfg) -> dict:
    return (cfg or {}).get("stats") or {}


def killed() -> bool:
    return os.environ.get("FORM_NO_TELEMETRY", "").strip() not in ("", "0", "false", "no")


def sharing(cfg) -> bool:
    """The person said yes, and no kill switch is set."""
    return bool(_stats(cfg).get("share", False)) and not killed()


def endpoint(cfg) -> str:
    """The Worker's address (the old placeholder reads as the service), or "" when unset or not HTTPS (http only to this computer)."""
    v = str(os.environ.get("FORM_STATS_ENDPOINT") or _stats(cfg).get("endpoint") or "").strip().rstrip("/")
    if v == PLACEHOLDER:
        v = DEFAULT_ENDPOINT
    if not v or "<" in v or ">" in v:
        return ""
    if v.startswith("https://") or re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?(/|$)", v):
        return v
    return ""


def asked(cfg) -> bool:
    return bool(str(_stats(cfg).get("asked") or "").strip())


def _major(v: str) -> int:
    m = re.match(r"^\s*(\d+)", str(v or ""))
    return int(m.group(1)) if m else 0


def answered_kinds(cfg) -> tuple:
    """The kinds of data the person's answer covered (an answer from before kinds were recorded: LEGACY_KINDS)."""
    if not asked(cfg):
        return ()
    raw = str(_stats(cfg).get("kinds") or "").strip()
    if not raw:
        return LEGACY_KINDS
    return tuple(k for k in DATA_KINDS if k in raw.split(","))


def consented(cfg) -> tuple:
    """The kinds of data that may be sent: those the yes covered, when sharing."""
    return answered_kinds(cfg) if sharing(cfg) else ()


def new_kinds(cfg) -> tuple:
    """Kinds this version offers that the last answer did not cover."""
    got = answered_kinds(cfg)
    return tuple(k for k in DATA_KINDS if k not in got) if asked(cfg) else ()


def should_ask(cfg) -> bool:
    """Asked once. Asked again only when this version adds kinds of data the answer did not cover, and either the
    major version went up since, or a yes predates recorded kinds (a yes is never stretched to new kinds)."""
    if killed():
        return False
    if not asked(cfg):
        return True
    if not new_kinds(cfg):
        return False
    legacy_yes = not str(_stats(cfg).get("kinds") or "").strip() and bool(_stats(cfg).get("share", False))
    return legacy_yes or _major(__version__) > _major(str(_stats(cfg).get("asked") or ""))


def data_dir(cfg) -> Path:
    return Path(((cfg or {}).get("data") or {}).get("dir") or Path.home() / "FORM")


# ---- local state ----------------------------------------------------------------------------------------------------

def _state_path(cfg) -> Path:
    return usage_log.folder(data_dir(cfg)) / STATE


def load_state(cfg) -> dict:
    try:
        d = json.loads(_state_path(cfg).read_text(encoding="utf-8"))
        if isinstance(d, dict):
            return d
    except (OSError, ValueError):
        pass
    return {}


def save_state(cfg, st: dict) -> None:
    p = _state_path(cfg)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(st, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def install_id(cfg, renew: bool = False) -> str:
    p = usage_log.folder(data_dir(cfg)) / ID_FILE
    if not renew:
        try:
            v = p.read_text(encoding="utf-8").strip()
            if re.fullmatch(r"[0-9a-f]{32}", v):
                return v
        except OSError:
            pass
    v = secrets.token_hex(16)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(v, encoding="utf-8")
    except OSError:
        pass
    return v


def today(now: float | None = None) -> str:
    return usage_log.day_of(now if now is not None else time.time())


def app_version(v) -> str:
    """X.Y.Z of a version string (VERSION_RE), or "" when it has none."""
    m = re.match(r"^\s*v?(\d{1,4}\.\d{1,4}\.\d{1,6})(?:[-+.][0-9A-Za-z.+-]{0,24})?\s*$", str(v or ""))
    return m.group(1) if m else ""


# ---- the summary ----------------------------------------------------------------------------------------------------

def bucket(n, table) -> str:
    for hi, name in table:
        if hi is None or n <= hi:
            return name
    return table[-1][1]


def _pct(ms: list[int], p: float) -> int:
    if not ms:
        return 0
    s = sorted(ms)
    return int(s[min(len(s) - 1, max(0, int(round(p * len(s) + 0.5)) - 1))])


def _timing(rows: list[dict], full: bool = True) -> dict:
    ms = [int(r.get("ms") or 0) for r in rows if r.get("ms")]
    refused = sum(1 for r in rows if not r.get("ok", True) and r.get("refused") is True)
    out = {"n": len(rows), "fail": sum(1 for r in rows if not r.get("ok", True)) - refused,
           "p50": _pct(ms, 0.5), "p90": _pct(ms, 0.9)}
    if full:
        out["p99"] = _pct(ms, 0.99)
        out["refused"] = refused
    return out


def _top(d: dict, key=lambda v: v) -> dict:
    if len(d) <= MAX_KEYS:
        return d
    keep = sorted(d, key=lambda k: -key(d[k]))[:MAX_KEYS]
    return {k: d[k] for k in sorted(keep)}


def os_name() -> str:
    return "macos" if sys.platform == "darwin" else "windows" if sys.platform.startswith("win") else \
        "linux" if sys.platform.startswith("linux") else "other"


def arch() -> str:
    m = platform.machine().lower()
    return "arm64" if m in ("arm64", "aarch64") else "x64" if m in ("x86_64", "amd64") else "other"


def renderer() -> str:
    try:
        from .app import gpu
        return "software" if gpu.software_rendering() else "gpu"
    except Exception:                                  # noqa: BLE001
        return "unknown"


def summarise(lines: list[dict], day: str, env: dict | None = None) -> list[dict]:
    """One entry per app version that ran that day. Only identifiers that pass usage_log.token and counts go in."""
    env = env or {"os": os_name(), "arch": arch(), "renderer": renderer()}
    from . import build_kind
    # Lines a checkout, a test or a developer's own bundle wrote (usage_log "b") share the data folder with the release
    # app on the same computer: a release build never summarises them. A non-release process summarises every line
    # (Settings › Privacy shows what would go; it cannot send anyway, send_refusal).
    own_lines = build_kind() != "release"
    by_app: dict[str, list] = {}
    for r in lines:
        if not isinstance(r, dict) or r.get("kind") not in usage_log.KINDS:
            continue
        if r.get("b") and not own_lines:              # written by a checkout, a test or a developer's bundle
            continue
        app = app_version(r.get("app"))
        if not app:                                   # no X.Y.Z: the Worker would refuse the day, so it is left out
            continue
        by_app.setdefault(app, []).append(r)
    out = []
    for app in sorted(by_app):
        rows = by_app[app]
        tools: dict[str, list] = {}
        errors: dict[str, int] = {}
        sizes = {"solids": {}, "faces": {}}
        by_size: dict[str, dict[str, list]] = {"solids": {}, "faces": {}}
        features: dict[str, int] = {}
        routes: dict[str, dict] = {}
        refine: dict[str, dict] = {}
        for r in rows:
            kind = r["kind"]
            name = r.get("name") if isinstance(r.get("name"), str) and IDENT.match(r["name"]) else ""
            ok = bool(r.get("ok", True))
            err = r.get("error") if isinstance(r.get("error"), str) and ERROR.match(r["error"]) else ""
            if err:
                from . import usage_signal                   # a class a design's own code named stays here
                err = usage_signal.safe_error(err)
            if not ok and err and kind != "crash":         # problems are counted by signature (crashes)
                errors[err] = errors.get(err, 0) + 1
            if kind in ("tool", "build", "export") and name:
                tools.setdefault(name if kind == "tool" else f"{kind}:{name}", []).append(r)
            if kind == "feature" and name:
                features[name] = features.get(name, 0) + 1
            if kind == "route":
                b, rt = r.get("brief"), r.get("route")
                if b in BRIEFS and rt in ROUTES:
                    k = routes.setdefault(f"{b}|{rt}", {"n": 0, "ok": 0})
                    k["n"] += 1
                    k["ok"] += 1 if ok else 0
            if kind in ("refine_keep", "refine_undo"):
                op = r.get("op")
                if isinstance(op, str) and IDENT.match(op):
                    k = refine.setdefault(op, {"keep": 0, "undo": 0})
                    k["keep" if kind == "refine_keep" else "undo"] += 1
            if kind in ("tool", "build"):
                for dim, table in (("solids", SOLIDS), ("faces", FACES)):
                    n = r.get(dim)
                    if isinstance(n, int) and not isinstance(n, bool) and n >= 0:
                        b = bucket(n, table)
                        sizes[dim][b] = sizes[dim].get(b, 0) + 1
                        by_size[dim].setdefault(b, []).append(r)
        out.append({
            "day": day, "app": app, "os": env.get("os", "other"), "arch": env.get("arch", "other"),
            "renderer": env.get("renderer", "unknown"),
            "tools": _top({k: _timing(v) for k, v in sorted(tools.items())}, key=lambda v: v["n"]),
            "errors": _top(dict(sorted(errors.items()))),
            "sizes": sizes,
            "by_size": {dim: {b: _timing(v, full=False) for b, v in sorted(d.items())} for dim, d in by_size.items()},
            "features": _top(dict(sorted(features.items()))),
            "routes": _top(dict(sorted(routes.items())), key=lambda v: v["n"]),
            "refine": _top(dict(sorted(refine.items())), key=lambda v: v["keep"] + v["undo"]),
            **signal(rows),
            **app_use(rows),
            "crashes": crashes(rows),
        })
    return out


def app_use(rows: list[dict]) -> dict:
    """How the app is used that day (form/usage_app.py), in FIELDS' order."""
    from . import usage_app
    got = usage_app.summarise(rows)
    return {f: got[f] for f in APP_FIELDS + FEEDBACK_FIELDS}


def crashes(rows: list[dict]) -> dict:
    """{"<kind>|<signature>": how many} from the day's problem lines (form/crash.py)."""
    from . import crash
    out: dict = {}
    for r in rows:
        if r.get("kind") == "crash" and r.get("name") in crash.KINDS and isinstance(r.get("sig"), str) \
                and crash.SIG_RE.match(r["sig"]):
            k = f"{r['name']}|{r['sig']}"
            out[k] = out.get(k, 0) + 1
    return _top(dict(sorted(out.items())))


def _inc(d: dict, *path, by: int = 1) -> None:
    for k in path[:-1]:
        d = d.setdefault(k, {})
    d[path[-1]] = d.get(path[-1], 0) + by


def signal(rows: list[dict]) -> dict:
    """The design outcomes of a day (form/usage_signal.py), as counts and buckets over fixed lists. The local design
    key `d` groups lines by design here and is never written out; nothing that is not on a list gets in."""
    from . import contract
    from . import usage_signal as us
    out = {f: {} for f in SIGNAL_FIELDS}

    def part(r):
        return r.get("part") if r.get("part") in us.PART_KINDS else "other"
    seen: dict[str, str] = {}
    edits: dict[tuple, int] = {}
    retries: dict = {}
    cost: dict[str, list] = {}
    for r in rows:
        k, name, d = r.get("kind"), r.get("name"), r.get("d") if isinstance(r.get("d"), str) and us.KEY_RE.match(r["d"]) else ""
        if d and (d not in seen or seen[d] == "other"):
            seen[d] = part(r)
        if k == "design" and name == "passed" and isinstance(r.get("n"), int):
            _inc(out["tries_to_pass"], part(r), bucket(r["n"], TRIES_B))
            m = us.clean_model(r.get("agent"), r.get("model"), r.get("effort"))
            if m["agent"] and m["model"]:
                _inc(out["agents"], f"{part(r)}|{m['agent']}|{m['model']}|{m['effort']}", "passed")
        elif k == "design" and name == "accepted":
            _inc(out["time_to_accept"], part(r), bucket(int(r.get("ms") or 0) / 60000, MINUTES))
            m = us.clean_model(r.get("agent"), r.get("model"), r.get("effort"))
            if m["agent"] and m["model"]:
                _inc(out["agents"], f"{part(r)}|{m['agent']}|{m['model']}|{m['effort']}", "accepted")
        elif k == "design" and name == "edit_after" and d and r.get("who") in us.WHO:
            edits[(d, r["who"])] = edits.get((d, r["who"]), 0) + 1
        elif k == "proof" and r.get("req") in contract.KINDS and r.get("res") in contract.STATUSES:
            _inc(out["proof"], r["req"], r["res"])
        elif k == "feature_fail" and r.get("feat") in us.FEATURE_KINDS and ERROR.match(str(r.get("error") or "")):
            _inc(out["feature_fail"], r["feat"], us.safe_error(r["error"]))
        elif k == "feature_retry" and r.get("feat") in us.FEATURE_KINDS and isinstance(r.get("n"), int):
            _inc(out["feature_retries"], r["feat"], bucket(r["n"], RETRIES))
        elif k == "topic" and r.get("outcome") in ("read", "passed", "accepted") and isinstance(r.get("topic"), str) \
                and us.TOPIC_RE.match(r["topic"]):
            _inc(out["topics"], f"{part(r)}|{r['topic']}", r["outcome"])
        elif k == "route" and r.get("route") in BRIEFS + ROUTES and r.get("part") in us.PART_KINDS:
            _inc(out["part_routes"], f"{r['part']}|{r['route']}", "n")
            _inc(out["part_routes"], f"{r['part']}|{r['route']}", "ok", by=1 if r.get("ok") else 0)
        elif k == "pick" and name == "concept" and isinstance(r.get("idx"), int) and isinstance(r.get("of"), int):
            i, n = min(us.PICKS_MAX, max(1, r["idx"])), min(us.PICKS_MAX, max(1, r["of"]))
            _inc(out["picks"], f"concept_{min(i, n)}_of_{n}")
        elif k == "pick" and name == "switch":
            _inc(out["picks"], "switch")
        elif k == "undo" and name == "revision":
            _inc(out["undo"], "revision")
        elif k == "refine_undo":
            _inc(out["undo"], "refine")
        elif k == "export" and r.get("fmt") in us.EXPORT_FORMATS:
            _inc(out["exports"], r["fmt"])
        elif k == "physical" and isinstance(r.get("outcome"), str) and _physical(r["outcome"]):
            _inc(out["physical"], r["outcome"])
        elif k == "chat":
            m = us.clean_model(r.get("agent"), r.get("model"), r.get("effort"))
            if m["agent"] and m["model"]:
                _inc(out["agents"], f"{part(r)}|{m['agent']}|{m['model']}|{m['effort']}", "runs")
            key = d or "-"
            c = cost.setdefault(key, [part(r), 0, 0, False, False])
            if isinstance(r.get("cost_c"), int):
                c[1] += r["cost_c"]
                c[3] = True
            if isinstance(r.get("tokens"), int):
                c[2] += r["tokens"]
                c[4] = True
    for d, p in seen.items():
        _inc(out["parts"], p)
    for (d, w), n in edits.items():
        _inc(out["edits_after"], w, bucket(n, EDITS))
    for key, (p, cents, tok, has_c, has_t) in cost.items():
        if has_c:
            _inc(out["cost"], p, bucket(cents, CENTS))
        if has_t:
            _inc(out["tokens"], p, bucket(tok, TOKENS))
    for agents_row in out["agents"].values():
        for f in ("runs", "passed", "accepted"):
            agents_row.setdefault(f, 0)
    for row in out["topics"].values():
        for f in ("read", "passed", "accepted"):
            row.setdefault(f, 0)
    for row in out["proof"].values():
        for f in contract.STATUSES:
            row.setdefault(f, 0)
    out["agents"] = _top(out["agents"], key=lambda v: v["runs"] + v["passed"])
    out["topics"] = _top(out["topics"], key=lambda v: v["read"])
    return out


def _physical(v: str) -> bool:
    from . import usage_signal as us
    k, _, r = v.partition("_")
    if k == "other":
        return r == "recorded"
    return k in us.PHYSICAL and r in us.PHYSICAL[k]


def unsent_days(cfg, now: float | None = None) -> list[str]:
    """Finished days since the yes that were neither sent nor refused by the Worker, newest MAX_DAYS, none older
    than MAX_AGE_DAYS."""
    st = load_state(cfg)
    since = str(st.get("since") or "")
    if not since:
        return []
    t = today(now)
    oldest = (_dt.date.fromisoformat(t) - _dt.timedelta(days=MAX_AGE_DAYS)).isoformat()
    sent = set(st.get("sent") or []) | {r.get("day") for r in st.get("rejected") or [] if isinstance(r, dict)}
    days = [d for d in usage_log.days(data_dir(cfg)) if since <= d < t and d >= oldest and d not in sent]
    return days[-MAX_DAYS:]


def day_lines(cfg, day: str, st: dict | None = None) -> list[dict]:
    """A day's local log as a batch may use it: on the day of the yes, only the lines written after the yes (the
    hours before it are never sent; docs/PRIVACY.md)."""
    lines = usage_log.read_day(data_dir(cfg), day)
    st = load_state(cfg) if st is None else st
    since = str(st.get("since") or "")
    if since and day <= since:
        since_t = st.get("since_t")
        if not isinstance(since_t, (int, float)) or isinstance(since_t, bool):
            return []                                 # a yes recorded without its moment: that day stays here whole
        lines = [r for r in lines if isinstance(r, dict) and isinstance(r.get("t"), (int, float))
                 and not isinstance(r.get("t"), bool) and r["t"] >= since_t]
    return lines


def build(cfg, now: float | None = None, env: dict | None = None, schedule: dict | None = None) -> dict:
    """The batch that would be sent next (also when sharing is off: Settings shows what a yes would send).

    schedule: {kind: "hourly" | "daily" | "off"} (form/stats_schedule.py effective()): a kind that is "off" is left
    out, and the kinds that are "hourly" also carry today so far (the service replaces that day each hour)."""
    st = load_state(cfg)
    days = unsent_days(cfg, now) if st.get("since") else \
        [d for d in usage_log.days(data_dir(cfg)) if d < today(now)][-1:]
    entries = []
    for d in days:
        lines = day_lines(cfg, d, st) if st.get("since") else usage_log.read_day(data_dir(cfg), d)
        entries += summarise(lines, d, env)
    # only the kinds the yes covered (all of them while nothing is shared: Settings shows what a yes would send)
    kinds = consented(cfg) if sharing(cfg) else DATA_KINDS
    if schedule is not None:                          # "off" wins: the schedule only ever narrows the kinds
        kinds = tuple(k for k in kinds if schedule.get(k) in ("hourly", "daily"))
    _blank(entries, kinds)
    hourly = tuple(k for k in kinds if (schedule or {}).get(k) == "hourly")
    t = today(now)
    if hourly and st.get("since") and st.get("since") <= t and st.get("partial_refused") != t:
        part = summarise(day_lines(cfg, t, st), t, env)
        _blank(part, hourly)
        entries += part
    batch = {"schema": SCHEMA, "install_id": install_id(cfg), "days": entries}
    samples = crash_samples(cfg, entries) if "problems" in kinds else {}
    if samples:
        batch["crash_samples"] = samples
    while len(json.dumps(batch, separators=(",", ":"))) > MAX_BYTES and batch["days"]:
        batch["days"].pop(0)                          # the oldest waits for the next batch
    return batch


def _blank(entries: list[dict], kinds) -> None:
    for e in entries:
        for k, fields in KIND_FIELDS.items():
            if k not in kinds:
                for f in fields:
                    e[f] = {}


def crash_samples(cfg, entries: list[dict]) -> dict:
    """The record of each problem signature in these days that was not sent before (form/crash.py)."""
    from . import crash
    sent = set(load_state(cfg).get("crash_sent") or [])
    out = {}
    for e in entries:
        for k in sorted(e.get("crashes") or {}, key=lambda k: -e["crashes"][k]):
            sig = k.split("|", 1)[1]
            if sig in sent or sig in out or len(out) >= MAX_SAMPLES:
                continue
            s = crash.sample(sig, data_dir(cfg))
            if s:
                out[sig] = s
    return out


def pending(cfg, now: float | None = None) -> dict:
    """What Settings › Privacy shows under "See what is sent": the exact JSON, and where it would go."""
    batch = build(cfg, now)
    out = {"json": json.dumps(batch, indent=1, ensure_ascii=False), "batch": batch, "endpoint": endpoint(cfg),
           "sharing": sharing(cfg), "configured": bool(endpoint(cfg)),
           "days": sorted({d["day"] for d in batch["days"]}), "kinds": list(consented(cfg) if sharing(cfg) else DATA_KINDS)}
    from . import crash
    out["problems"] = crash.recent(data_dir(cfg), sent=set(load_state(cfg).get("crash_sent") or []))[:30]
    if not batch["days"]:                             # nothing waiting: today so far, every field, so it can be read
        t = today(now)
        ex = summarise(usage_log.read_day(data_dir(cfg), t), t)
        if ex:
            out["example_json"] = json.dumps(ex[-1], indent=1, ensure_ascii=False)
    return out


# ---- network --------------------------------------------------------------------------------------------------------

def local_url(url: str) -> bool:
    """An address on this computer (http or https to 127.0.0.1, [::1] or localhost)."""
    return bool(re.match(r"^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?(/|$)", str(url or "")))


def guard(url: str) -> None:
    """A test or CI process (form.test_run) never reaches the statistics service: this computer's addresses only."""
    from . import test_run
    if test_run() and not local_url(url):
        raise PermissionError("a test run never reaches the statistics service")


# Which copies may send (POST the daily count or a batch) to the statistics service: only a packaged release build
# (form.release_build). Never a test or CI process (form.test_run, CI, GITHUB_ACTIONS, FORM_TESTING), never a checkout
# (`uv run`, a worktree, `python -m form.mcp_server`), never a bundle built on a developer's computer or from a push to
# main. An address on this computer is always allowed (a test's own listener, a local Worker), and SEND_ANY_BUILD=1
# lets a checkout outside tests and CI reach another address (the Worker's own end-to-end checks against a staging
# Worker). A request to delete data ("Delete my data") is never refused by this: it only removes rows.
SEND_ANY_BUILD = "FORM_STATS_ANY_BUILD"


def _truthy(v) -> bool:
    return str(v or "").strip().lower() in ("1", "true", "yes")


def send_refusal(url: str = "") -> str:
    """Why this process may not send statistics to url, or "" when it may."""
    if local_url(url):
        return ""
    from . import build_kind
    kind = build_kind()
    if kind == "test" or any(_truthy(os.environ.get(k)) for k in ("CI", "GITHUB_ACTIONS", "FORM_TESTING")):
        return "a test or CI run"
    if kind == "release":
        return ""
    if _truthy(os.environ.get(SEND_ANY_BUILD)):
        return ""
    return "not a release build"


def may_send(url: str = "") -> bool:
    return not send_refusal(url)


def _request(method: str, url: str, body: dict | None = None, cfg=None):
    guard(url)
    if method != "DELETE":
        why = send_refusal(url)
        if why:
            raise PermissionError(f"statistics are sent only by a release build of Form Studio ({why})")
    data = json.dumps(body, separators=(",", ":")).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", "User-Agent": f"FormStudio/{__version__}"})
    from . import net
    try:
        with net.urlopen(req, timeout=TIMEOUT, cfg=cfg) as r:
            return r.status, r.read(70_000)
    except urllib.error.HTTPError as e:              # a refusal is an answer: its status and its reason
        try:
            return e.code, e.read(70_000)
        except Exception:                            # noqa: BLE001
            return e.code, b""


def _answer(fn, sleep=time.sleep) -> tuple[int, bytes]:
    """(status, body) of the first definite answer: accepted, or refused as it is (a 4xx but 429; trying again sends
    the same thing). (0, b"") when none came: offline, DNS, TLS, timeout, 5xx or 429 three times, or guard()."""
    for pause in TRIES:
        if pause:
            sleep(pause)
        try:
            status, body = fn()
        except PermissionError:                       # guard(): never tried again
            return 0, b""
        except Exception:                             # noqa: BLE001 - try again, then stop
            continue
        if 200 <= status < 300 or (400 <= status < 500 and status != 429):
            return status, body if isinstance(body, (bytes, bytearray)) else b""
    return 0, b""


def _try(fn, sleep=time.sleep) -> bool:
    return 200 <= _answer(fn, sleep)[0] < 300


def _hash(entries: list[dict]) -> str:
    import hashlib
    return hashlib.sha256(json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def _refusal(body) -> tuple[str, str]:
    """(at, reason) of the Worker's 400: the part of the batch it refused ("days[3]", "crash_samples" or "") and why."""
    try:
        d = json.loads(bytes(body or b"").decode("utf-8"))
    except (ValueError, UnicodeDecodeError, TypeError):
        return "", ""
    if not isinstance(d, dict):
        return "", ""
    at = d.get("at") if isinstance(d.get("at"), str) and re.fullmatch(r"days\[\d{1,3}\]|crash_samples", d["at"]) else ""
    return at, str(d.get("error") or "")[:120]


# The Worker's reason for a day outside its window (services/telemetry/src/index.js validateDay). A day refused for it
# is not yet finished in UTC when this clock is ahead of UTC midnight; it is never refused for good. A day too old for
# the Worker gets the same reason, but unsent_days() leaves out a day older than MAX_AGE_DAYS (the Worker keeps 35)
# long before, so trying again never loops on one day.
LATER_REASONS = ("day is not a recent finished day",)


def _later(reason: str) -> bool:
    """True when the Worker's 400 means "not yet": keep the day and try again tomorrow."""
    return any(r in (reason or "") for r in LATER_REASONS)


def _reject(st: dict, days: list[str], reason: str, t: str) -> None:
    """Days the Worker refused: never sent again, kept here with the reason (status() counts them)."""
    got = [r for r in st.get("rejected") or [] if isinstance(r, dict)]
    have = {r.get("day") for r in got}
    got += [{"day": d, "reason": reason or "refused", "on": t} for d in sorted(set(days)) if d not in have]
    st["rejected"] = got[-MAX_REJECTED:]


def send(cfg, now: float | None = None, sleep=time.sleep, force: bool = False, schedule: dict | None = None) -> dict:
    """The pending deletions, then the unsent days (and today so far for the kinds sent hourly), at most once per
    interval of the schedule (form/stats_schedule.py: hourly, daily or off per kind, only ever narrowing what the yes
    covered). Never raises; says what it did."""
    out = {"sent": [], "deleted": [], "skipped": ""}
    url = endpoint(cfg)
    if not url:
        out["skipped"] = "no endpoint"
        return out
    with _lock:
        st = load_state(cfg)
        if not killed():
            for old in list(st.get("pending_delete") or []):
                if _try(lambda: _request("DELETE", f"{url}/v1/install/{old}", cfg=cfg), sleep):
                    st["pending_delete"].remove(old)
                    out["deleted"].append(old)
            save_state(cfg, st)
        if not sharing(cfg):
            out["skipped"] = "not sharing"
            return out
        from . import stats_schedule
        sched = schedule if schedule is not None else stats_schedule.effective(cfg, now=now)
        freq = stats_schedule.combine(*(sched.get(k, "off") for k in consented(cfg)))
        if freq == "off":
            out["skipped"] = "off"
            return out
        t = today(now)
        if not force and not stats_schedule.due(freq, st.get("last_try_t"), now, str(st.get("last_try") or "")):
            out["skipped"] = "already today" if freq == "daily" else "not due"
            return out
        st["last_try"] = t
        st["last_try_t"] = round(time.time() if now is None else float(now), 3)
        save_state(cfg, st)
        out["rejected"] = []
        # A day the Worker refuses (400, naming it in "at") is dropped and logged here (state "rejected"), and the
        # rest goes again at once: a refused batch is not stored and does not use the install's one batch of the
        # day. A few rounds at most, then silence until tomorrow, so one bad day never blocks the others.
        for _round in range(4):
            batch = build(cfg, now, schedule=sched)
            part = [d for d in batch["days"] if d["day"] == t]
            part_hash = _hash(part) if part else ""
            if not batch["days"] or (len(part) == len(batch["days"]) and st.get("partial_day") == t
                                     and st.get("partial_hash") == part_hash and not batch.get("crash_samples")):
                out["skipped"] = "nothing new"
                return out
            code, body = _answer(lambda: _request("POST", f"{url}/v1/ingest", batch, cfg=cfg), sleep)
            days = sorted({d["day"] for d in batch["days"]})
            if 200 <= code < 300 or code == 409:      # 409: this install's batches of the day had already arrived
                st = load_state(cfg)
                # today so far is sent again each hour and once more, whole, when the day is done: never marked sent
                st["sent"] = sorted(set(st.get("sent") or []) | {d for d in days if d != t})[-120:]
                if part:
                    st["partial_day"], st["partial_hash"] = t, part_hash
                st["last_sent"] = t
                st["crash_sent"] = (list(st.get("crash_sent") or []) + sorted(batch.get("crash_samples") or {}))[-500:]
                save_state(cfg, st)
                out["sent"] = days
                return out
            if code != 400:
                return out                            # offline, busy, or refused for another reason: tomorrow
            at, reason = _refusal(body)
            i = int(at[5:-1]) if at.startswith("days[") else -1
            if 0 <= i < len(batch["days"]) and batch["days"][i]["day"] == t and _later(reason):
                # a service that does not take today so far yet (before 1.0.1): the finished days go now without it,
                # and today waits until it is done
                st = load_state(cfg)
                st["partial_refused"] = t
                save_state(cfg, st)
                continue
            if at != "crash_samples" and (not 0 <= i < len(batch["days"]) or _later(reason)):
                # a refusal of the whole batch (schema, install id, not JSON: "at" names no day), or a day the Worker
                # does not yet see as finished (this clock is ahead of UTC midnight): nothing is dropped, every day
                # stays unsent and goes again tomorrow
                out["skipped"] = "try again tomorrow"
                return out
            st = load_state(cfg)
            if at == "crash_samples":                 # the records are left out (marked sent); the days go again
                st["crash_sent"] = (list(st.get("crash_sent") or []) + sorted(batch.get("crash_samples") or {}))[-500:]
            else:                                     # only the day "at" names is refused for good
                bad = [batch["days"][i]["day"]]
                _reject(st, bad, reason, t)
                out["rejected"] += bad
            save_state(cfg, st)
        return out


# ---- what the person does -------------------------------------------------------------------------------------------

def set_consent(cfg, share: bool, now: float | None = None) -> dict:
    """The answer to the card or the Settings switch: written to studio.toml ([stats] share, asked)."""
    from . import config_edit
    was = sharing(cfg)
    config_edit.set_values(cfg, {"stats.share": bool(share), "stats.asked": __version__,
                                 "stats.kinds": ",".join(DATA_KINDS)})
    try:
        from . import usage_app
        usage_app.funnel("consent_answered", data_dir(cfg))
    except Exception:                                 # noqa: BLE001
        pass
    st = load_state(cfg)
    if share and not (was and st.get("since")):
        t = time.time() if now is None else now
        st["since"] = today(t)                        # only what is logged after the yes is ever sent: from this day,
        st["since_t"] = round(float(t), 3)            # and on it only the lines written after this moment (day_lines)
    if not share:
        st.pop("since", None)
        st.pop("since_t", None)
    save_state(cfg, st)
    try:                                              # the card was answered: the count's line was in front of them
        from . import ping
        ping.mark_noticed(cfg, now)
    except Exception:                                 # noqa: BLE001
        pass
    return status(cfg)


def delete(cfg, sleep=time.sleep) -> dict:
    """"Delete my data": ask the Worker to delete every row of this install id, then make a new id. A request that
    does not get through is kept and tried again each day (also when sharing is off)."""
    old = install_id(cfg)
    url = endpoint(cfg)
    ok = True
    if url:
        ok = _try(lambda: _request("DELETE", f"{url}/v1/install/{old}", cfg=cfg), sleep)
    with _lock:
        st = load_state(cfg)
        if url and not ok:
            st["pending_delete"] = sorted(set(st.get("pending_delete") or []) | {old})
        st["sent"] = []
        st["crash_sent"] = []
        if st.get("since"):
            st["since"], st["since_t"] = today(), round(time.time(), 3)
        save_state(cfg, st)
    new = install_id(cfg, renew=True)
    return {"deleted": ok if url else None, "queued": bool(url and not ok), "install_id": new[:8],
            "configured": bool(url), **status(cfg)}


def _questions(cfg) -> dict:
    try:
        from . import usage_app
        return usage_app.questions(cfg)
    except Exception:                                 # noqa: BLE001
        return {"heard": False, "nps": False}


def _problem_count(cfg) -> int:
    try:
        from . import crash
        return len(crash.recent(data_dir(cfg)))
    except Exception:                                 # noqa: BLE001
        return 0


def status(cfg) -> dict:
    st = load_state(cfg)
    from . import ping, tuning
    return {"share": bool(_stats(cfg).get("share", False)), "sharing": sharing(cfg), "killed": killed(),
            "asked": asked(cfg), "ask": should_ask(cfg), "configured": bool(endpoint(cfg)),
            "kinds": list(consented(cfg)), "new_kinds": [{"id": k, "text": KIND_TEXT[k]} for k in new_kinds(cfg)],
            "reask": asked(cfg) and should_ask(cfg), "questions": _questions(cfg), "problems": _problem_count(cfg),
            "endpoint": endpoint(cfg), "install_id": install_id(cfg)[:8], "since": st.get("since", ""),
            "last_sent": st.get("last_sent", ""), "pending_delete": len(st.get("pending_delete") or []),
            "privacy_url": PRIVACY_URL, "local_days": len(usage_log.days(data_dir(cfg))),
            "metrics_off": not usage_log.enabled(), "tuning": tuning.status(cfg), "count": ping.status(cfg),
            "count_notice": ping.enabled(cfg) and not ping.noticed(cfg),
            "rejected": len([r for r in st.get("rejected") or [] if isinstance(r, dict)]),
            "schedule": _schedule_status(cfg), "build": _build_kind(), "sends": may_send(endpoint(cfg))}


def _build_kind() -> str:
    from . import build_kind
    return build_kind()


def _schedule_status(cfg) -> dict:
    try:
        from . import stats_schedule
        return stats_schedule.status(cfg)
    except Exception:                                 # noqa: BLE001
        return {}


# ---- the daily run in the engine --------------------------------------------------------------------------------------

_daily: dict = {}                    # the one daily thread of this process: {"started", "cfg", "ready"}
_daily_lock = threading.Lock()


def start(cfg, ready=lambda: True, spawn=None) -> bool:
    """At engine start, in the background: the anonymous daily count (form/ping.py; ready() says whether this start
    went well), the daily statistics batch (when shared), the tuning pack (form/tuning.py) and Form Studio Live
    (form/live: its own switches, not the statistics consent; the fetch sends nothing).

    One thread per process, however many engines (Setup) are made: a later call only hands it the newer settings.
    Nothing starts with FORM_NO_STATS_THREAD=1, nor in a test or CI process (form.test_run) unless the caller passes
    its own spawn(). True when this call started it."""
    from . import test_run
    if os.environ.get("FORM_NO_STATS_THREAD") == "1" or (spawn is None and test_run()):
        return False
    with _daily_lock:
        _daily["cfg"], _daily["ready"] = cfg, ready
        if _daily.get("started"):
            return False
        _daily["started"] = True
    (spawn or (lambda fn: threading.Thread(target=fn, daemon=True, name="form-stats-daily").start()))(_loop)
    return True


def _loop() -> None:
    time.sleep(float(os.environ.get("FORM_STATS_DELAY_S", "120")))
    while True:
        cfg, ready = _daily.get("cfg"), _daily.get("ready") or (lambda: True)
        try:                                          # how often each kind goes, as the owner set it (signed)
            from . import ping, stats_schedule
            if ping.enabled(cfg) or sharing(cfg):
                stats_schedule.refresh(cfg)
        except Exception:                             # noqa: BLE001
            pass
        try:
            from . import ping
            ping.send(cfg, ready)
        except Exception:                             # noqa: BLE001
            pass
        try:
            from . import usage_app                   # the printer and slicer set up, once a day (product ids)
            usage_app.daily_inventory(cfg, data_dir(cfg))
        except Exception:                             # noqa: BLE001
            pass
        try:
            send(cfg)
        except Exception:                             # noqa: BLE001
            pass
        try:
            from . import tuning
            tuning.refresh(cfg)
        except Exception:                             # noqa: BLE001
            pass
        try:                                          # Form Studio Live: at most once a day, no id (form/live)
            from . import live
            live.refresh(cfg)
        except Exception:                             # noqa: BLE001
            pass
        time.sleep(3600)
