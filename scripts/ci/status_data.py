"""The release system's published records, and the status JSON the website's Status page reads.

    python scripts/ci/status_data.py nightly --jobs jobs.json --sha SHA --version V --run-url URL \
        [--prev nightly.json] --out nightly.json [--required-macos-journeys true|false] \
        [--shards "journeys:Windows x64:6,..." --journey-shards 6]
    python scripts/ci/status_data.py mirror --result mirror-result.json [--prev mirror.json] --out mirror.json
    python scripts/ci/status_data.py build [--releases r.json] [--dev-releases d.json] [--nightly n.json]
        [--mirror m.json] [--compat compat.json] [--dev-version 1.2.0] --out status.json
    python scripts/ci/status_data.py verdict --file nightly.json [--sha SHA] [--release]
        exit 0 when that run passed (--release: its release verdict, the unit suites and the essential journeys)

Where they live: the `ci-assets` branch of this repository (scripts/ci/assets.py), at
    status/nightly.json   every nightly run: the dev commit it tested, per system the unit suite and the journeys
    status/mirror.json    every weekly mirror integrity check
    status/status.json    the summary the Status page reads (versions, last nightly per system, compat, mirror)
and so at https://raw.githubusercontent.com/kaizensx/form-studio/ci-assets/status/<file>. The release gate
(scripts/ci/release_gate.py) reads nightly.json.

What blocks a release and what only reports (docs/RELEASING.md, The release gate): each record has `release`, passed
only when the unit suite and the essential journeys (scripts/ci/ui_shards.py ESSENTIAL, the job "essentials
(<system>)") passed on all three systems. `result` is the whole night, every journey with the speed and timing ones:
a failure there opens an item (the operations issue) and never holds a release. A record written before `release`
existed is read with `result` in its place.

A partial run (nightly.yml's `shards` input: only the journey and essentials shards that failed are run again; the
unit suites always run in full) passes only when every shard it ran passed on its commit B, every unit suite passed on B, and
every shard it did not run is carried (carry_from): it passed on B itself, or on an ancestor A of B whose diff to B is
release bookkeeping only (beyond_bookkeeping), and no record of that shard failed on a commit after A up to B, nor on A
after that pass. The record names, per shard, the commit and the run it was carried from (`carried`); the release gate
works the carry out again from the same records and refuses a record whose carry it would not make. Every record keeps
its per-shard results (`shards`), so a later partial run can carry from it; a record written before `shards` existed is
read back from its run's jobs.

The schemas only grow (docs/RELEASING.md, *The release system*): `schema` stays 1; fields are added, never renamed
or removed; a reader ignores what it does not know. Each record carries its own date, so a reader judges how old it
is when it reads it: nothing here ever says "current".
"""
from __future__ import annotations

import argparse
import datetime as dt
import functools
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SCHEMA = 1
NIGHTLY_KEEP = 120
MIRROR_KEEP = 60
SYSTEMS = ("linux", "macos", "windows")
PARTS = ("unit", "essentials", "journeys")
RELEASE_PARTS = ("unit", "essentials")                   # what blocks a release; the rest of the night reports
# how each nightly job is named (nightly.yml); the called CI workflow's jobs appear as "<caller> / <job>"
UNIT_JOB = {"linux": "test (ubuntu-latest)", "macos": "test (macos-latest)", "windows": "test (windows-latest)"}
JOURNEY_JOB = {"linux": "journeys (Linux", "macos": "journeys (macOS", "windows": "journeys (Windows"}
ESSENTIALS_JOB = {"linux": "essentials (Linux", "macos": "essentials (macOS", "windows": "essentials (Windows"}
FAILED = ("failure", "cancelled", "timed_out", "startup_failure", "action_required")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load(path: str | None, default):
    if not path:
        return default
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        return default
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        return default
    return d if isinstance(d, type(default)) else default


# ---- the nightly run ------------------------------------------------------------------------------------------------

def outcome(jobs: list[dict], match) -> str:
    """passed, failed, skipped or missing for the jobs whose name `match` accepts (all must pass)."""
    mine = [j for j in jobs if isinstance(j, dict) and match(str(j.get("name", "")))]
    if not mine:
        return "missing"
    concl = [str(j.get("conclusion") or j.get("status") or "") for j in mine]
    if any(c in FAILED for c in concl):
        return "failed"
    if all(c == "skipped" for c in concl):
        return "skipped"
    if all(c in ("success", "skipped") for c in concl):
        return "passed"
    return "failed"                                       # still running or unknown: never a pass


JOURNEY_JOB_RE = re.compile(r"^journeys \((?P<name>[^,()]+), (?P<i>\d+)/(?P<n>\d+)\)$")
JOURNEY_SYSTEM = {"Linux x64": "linux", "macOS arm64": "macos", "Windows x64": "windows"}
ESSENTIALS_JOB_RE = re.compile(r"^essentials \((?P<name>[^,()]+)\)$")


def journey_key(name: str, i: int, n: int) -> str:
    return f"journeys:{name}:{i}/{n}"


def essentials_key(name: str) -> str:
    return f"essentials:{name}"


def shard_results(jobs: list[dict]) -> dict:
    """Per shard: "unit:<system>" (the whole unit suite of a system, always run in full), "essentials:<name>" (the
    essential journeys of a system) and "journeys:<name>:<i>/<n>" (one journey shard), each passed, failed, skipped
    or missing."""
    out = {}
    for s in SYSTEMS:
        out[f"unit:{s}"] = outcome(jobs, lambda n, s=s: n == UNIT_JOB[s] or n.endswith(" / " + UNIT_JOB[s]))
    for j in jobs:
        name = str((j or {}).get("name", "")) if isinstance(j, dict) else ""
        m = JOURNEY_JOB_RE.match(name)
        if m and m["name"] in JOURNEY_SYSTEM:
            k = journey_key(m["name"], int(m["i"]), int(m["n"]))
            out[k] = outcome(jobs, lambda n, want=name: n == want)
        m = ESSENTIALS_JOB_RE.match(name)
        if m and m["name"] in JOURNEY_SYSTEM:
            out[essentials_key(m["name"])] = outcome(jobs, lambda n, want=name: n == want)
    return out


def parse_selection(text: str, journey_shards: int) -> list[str] | None:
    """nightly.yml's `shards` input as shard keys; None when it is empty (a full run). Entries:
    journeys:<Linux x64|Windows x64|macOS arm64>:<i> and essentials:<Linux x64|Windows x64|macOS arm64>;
    unit:<system>[:<i>] entries are accepted and change nothing, since the unit suites always run in full. Anything
    else raises ValueError."""
    items = [x.strip() for x in (text or "").split(",") if x.strip()]
    if not items:
        return None
    keys = []
    for it in items:
        parts = it.split(":")
        if parts[0] == "unit" and len(parts) in (2, 3) and parts[1] in SYSTEMS:
            continue
        if parts[0] == "essentials" and len(parts) == 2 and parts[1] in JOURNEY_SYSTEM:
            if essentials_key(parts[1]) not in keys:
                keys.append(essentials_key(parts[1]))
            continue
        if parts[0] != "journeys" or len(parts) != 3 or parts[1] not in JOURNEY_SYSTEM or not parts[2].isdigit() \
                or not 1 <= int(parts[2]) <= journey_shards:
            raise ValueError(f"{it!r} is not journeys:<{'|'.join(JOURNEY_SYSTEM)}>:<1..{journey_shards}>, "
                             f"essentials:<{'|'.join(JOURNEY_SYSTEM)}> or unit:<{'|'.join(SYSTEMS)}>")
        k = journey_key(parts[1], int(parts[2]), journey_shards)
        if k not in keys:
            keys.append(k)
    return keys


def all_journey_keys(journey_shards: int) -> list[str]:
    return [journey_key(n, i, journey_shards) for n in JOURNEY_SYSTEM for i in range(1, journey_shards + 1)]


def all_essentials_keys() -> list[str]:
    return [essentials_key(n) for n in JOURNEY_SYSTEM]


def all_rerun_keys(journey_shards: int) -> list[str]:
    """Every shard a partial run may run again, or carry: the essentials of each system, then the journey shards."""
    return all_essentials_keys() + all_journey_keys(journey_shards)


# ---- release bookkeeping ----------------------------------------------------------------------------------------------
# What may differ between a commit that has a nightly record and the commit a release is cut from (release_gate.py), or
# that a partial run carries a shard to (carry_from), without a run of its own: the changelog and the ledger, the
# version line of the files that carry the version (nothing else in them; the plugin manifest's is written from
# form/__init__.py by scripts/gen_skills.py), and the release tooling, each file by
# its exact name. The tooling is not in the app and no journey runs it; CI on the commit tests it.
BOOKKEEPING = ("CHANGELOG.md", "docs/STATUS.md")
VERSION_LINES = {"form/__init__.py": re.compile(r'__version__ = "[^"]*"'),
                 "pyproject.toml": re.compile(r'version = "[^"]*"'),
                 "plugins/form/.claude-plugin/plugin.json": re.compile(r'\s*"version": "[^"]*",?')}
RELEASE_TOOLING = ("scripts/ci/release_gate.py", "scripts/ci/status_data.py", "scripts/ci/release_notes.py",
                   "scripts/ci/next_version.py", "scripts/ci/pyver.py", "scripts/ci/common.py",
                   "scripts/compat/watch.py", "tests/test_release_system.py", "tests/test_release_line.py",
                   "docs/RELEASING.md", ".github/workflows/ci.yml")


def version_line_only(path: str, patch: str | None) -> bool:
    """The diff of `path` (unified, any context) changes its version line and nothing else."""
    rx = VERSION_LINES.get(path)
    if rx is None or not patch:
        return False
    lines = [ln[1:].rstrip("\r") for ln in patch.splitlines()
             if ln[:1] in "+-" and not ln.startswith(("+++ ", "--- "))]
    return bool(lines) and all(rx.fullmatch(ln) for ln in lines)


def beyond_bookkeeping(changes: dict | None) -> list[str]:
    """The paths of a diff (path -> its patch, which only the version files need; renames as a deletion and an
    addition, git diff --no-renames) that are more than release bookkeeping. None (a diff that could not be read) is
    never bookkeeping only."""
    if changes is None:
        return ["(the diff could not be read)"]
    return sorted(p for p, patch in changes.items()
                  if p not in BOOKKEEPING and p not in RELEASE_TOOLING and not version_line_only(p, patch))


def carry_from(key: str, sha: str, runs: list[dict], is_ancestor, beyond, shards_of) -> dict | None:
    """The earlier record a shard `key` that a partial run on `sha` did not run is carried from, or None.

    runs: the earlier records, oldest first. The newest record of `sha` or of an ancestor of it in which the shard ran
    decides: a failure there carries nothing. A pass on commit A carries only when A is `sha` or beyond(A, sha) is empty
    (only release bookkeeping changed), and no record of the shard failed on a commit after A (an ancestor of `sha`, or
    `sha` itself), whenever that record was written: a newer failure is never skipped over to reach an older pass."""
    line = [r for r in runs if isinstance(r, dict) and r.get("commit")
            and (r["commit"] == sha or is_ancestor(r["commit"], sha))]
    for r in reversed(line):
        got = shards_of(r).get(key)
        if got == "failed":
            return None
        if got != "passed":
            continue                                   # not run there (carried, skipped or missing): look further back
        c = r["commit"]
        if c != sha and beyond(c, sha):
            return None
        if any(o["commit"] != c and is_ancestor(c, o["commit"]) and shards_of(o).get(key) == "failed" for o in line):
            return None
        return r
    return None


def nightly_record(jobs: list[dict], sha: str, version: str, run_url: str, date: str | None = None,
                   required: dict | None = None, selection: list[str] | None = None, journey_shards: int = 0,
                   prev_runs: list[dict] | None = None, is_ancestor=None, shards_of=None, changes=None) -> dict:
    """The night's record. With a selection (a partial run) the shards it did not run are carried by carry_from:
    is_ancestor(a, b) says a is an ancestor of b, changes(a, b) gives the diff (beyond_bookkeeping's form, None when
    unknown; without it only a record of this very commit carries) and shards_of(run) an earlier record's per-shard
    results."""
    required = required or {}
    shards = shard_results(jobs)
    carried = {}
    if selection is not None:
        shards_of = shards_of or (lambda r: r.get("shards") or {})
        is_ancestor = is_ancestor or (lambda a, b: False)
        changes = changes or (lambda a, b: None)
        ran = set(selection)
        for k in all_rerun_keys(journey_shards):
            if k in ran:
                shards.setdefault(k, "missing")
                continue
            shards.pop(k, None)
            r = carry_from(k, sha, prev_runs or [], is_ancestor, lambda a, b: beyond_bookkeeping(changes(a, b)),
                           shards_of)
            if r is not None:
                carried[k] = {"commit": r["commit"], "run_url": r.get("run_url", ""), "date": r.get("date", "")}
            if k not in carried:
                shards[k] = "missing"                        # not run, and passed on no ancestor: never a pass
    systems = {}
    for s in SYSTEMS:
        unit = shards[f"unit:{s}"]
        ek = [k for k in all_essentials_keys() if JOURNEY_SYSTEM[k.split(":")[1]] == s]
        if selection is None:
            jour = outcome(jobs, lambda n, s=s: n.startswith(JOURNEY_JOB[s]))
            ess = outcome(jobs, lambda n, s=s: n.startswith(ESSENTIALS_JOB[s]))
        else:
            mine = [k for k in all_journey_keys(journey_shards) if JOURNEY_SYSTEM[k.split(":")[1]] == s]
            jour = "passed" if all(k in carried or shards.get(k) == "passed" for k in mine) else "failed"
            ess = "passed" if all(k in carried or shards.get(k) == "passed" for k in ek) else "failed"
        systems[s] = {"unit": unit, "essentials": ess, "journeys": jour,
                      "required": sorted(p for p in PARTS if required.get(f"{s}.{p}", True))}
    ok = all(systems[s][p] == "passed" for s in SYSTEMS for p in systems[s]["required"])
    release = all(systems[s][p] == "passed" for s in SYSTEMS for p in RELEASE_PARTS)
    rec = {"date": date or _now(), "commit": sha, "version": version, "run_url": run_url,
           "result": "passed" if ok else "failed", "release": "passed" if release else "failed",
           "release_parts": list(RELEASE_PARTS), "systems": systems, "shards": shards}
    if selection is not None:
        rec["partial"] = list(selection)
        rec["carried"] = carried
    return rec


def run_jobs_from_api(run_url: str) -> list[dict] | None:
    """The jobs of a nightly run's newest attempt, from GitHub's API (for a record written before `shards`)."""
    m = re.search(r"/actions/runs/(\d+)", run_url or "")
    if not m:
        return None
    from common import REPO, GitHub
    gh, out, page = GitHub(), [], 1
    while True:
        d = gh.request("GET", f"/repos/{REPO}/actions/runs/{m[1]}/jobs?filter=latest&per_page=100&page={page}", ok404=True)
        jobs = (d or {}).get("jobs") or []
        out += [{"name": j.get("name"), "conclusion": j.get("conclusion"), "status": j.get("status")} for j in jobs]
        if len(jobs) < 100:
            return out
        page += 1


@functools.lru_cache(maxsize=512)
def changes_by_api(a: str, b: str) -> dict | None:
    """The diff from a to b as beyond_bookkeeping reads it (GitHub's compare; a rename is its old and its new path).
    None when it cannot be read whole (the API lists at most 300 files)."""
    from common import REPO, GitHub
    d = GitHub().request("GET", f"/repos/{REPO}/compare/{a}...{b}?per_page=100", ok404=True)
    files = (d or {}).get("files")
    if not d or files is None or len(files) >= 300:
        return None
    out = {}
    for f in files:
        out[str(f.get("filename") or "")] = f.get("patch")
        if f.get("previous_filename"):
            out[str(f["previous_filename"])] = None
    return out


@functools.lru_cache(maxsize=4096)
def ancestor_by_api(a: str, b: str) -> bool:
    """a is b or an ancestor of b (GitHub's compare: b is ahead of a, or identical)."""
    from common import REPO, GitHub
    d = GitHub().request("GET", f"/repos/{REPO}/compare/{a}...{b}", ok404=True)
    return bool(d) and d.get("status") in ("ahead", "identical")


def add_run(prev: dict, rec: dict, keep: int = NIGHTLY_KEEP) -> dict:
    runs = [r for r in prev.get("runs", []) if isinstance(r, dict)] + [rec]
    rest = {k: v for k, v in prev.items() if k not in ("schema", "updated", "runs")}
    return {"schema": SCHEMA, "updated": rec["date"], **rest, "runs": runs[-keep:]}


def nightly_for(doc: dict, sha: str) -> dict | None:
    """The newest nightly run that tested `sha`, or None."""
    runs = [r for r in (doc or {}).get("runs", []) if isinstance(r, dict) and r.get("commit") == sha]
    return runs[-1] if runs else None


def release_verdict(rec: dict) -> str:
    """What a record says for a release: `release` (the unit suites and the essential journeys), or for a record
    written before it existed, the whole night's `result` (stricter, never looser)."""
    return str(rec.get("release") or rec.get("result") or "")


def failure_summary(rec: dict) -> list[str]:
    out = [f"release (unit suites and essential journeys): {release_verdict(rec)}"]
    out += [f"{s}: {p} {rec['systems'][s].get(p, 'missing')}"
            + ("" if p in RELEASE_PARTS else " (report only)")
            for s in SYSTEMS for p in rec["systems"][s].get("required", PARTS)
            if rec["systems"][s].get(p, "missing") != "passed"]
    if "partial" in rec:
        out.append(f"partial run of {', '.join(rec['partial']) or 'no journey shard'}")
        out += [f"{k}: carried from {v['commit'][:10]} ({v.get('run_url', '')})" for k, v in sorted(rec["carried"].items())]
        out += [f"{k}: {v}" for k, v in sorted(rec["shards"].items())
                if k.startswith(("journeys:", "essentials:")) and v != "passed"]
    return out


# ---- the mirror integrity check -------------------------------------------------------------------------------------

def add_check(prev: dict, res: dict, keep: int = MIRROR_KEEP) -> dict:
    checks = [c for c in prev.get("checks", []) if isinstance(c, dict)] + [res]
    return {"schema": SCHEMA, "updated": res.get("date", _now()), "checks": checks[-keep:]}


# ---- the summary for the Status page --------------------------------------------------------------------------------

RELEASE_TAG = re.compile(r"^v\d+\.\d+\.\d+$")


def versions(releases: list[dict], dev_releases: list[dict], dev_version: str) -> dict:
    """The release (one release line: vX.Y.Z from main) and the version dev carries. "preview" and dev's "build" stay
    in the record (it only grows) and are always None: there are no previews and no dev builds. `dev_releases` is
    accepted for older callers and ignored."""
    pub = [r for r in releases if isinstance(r, dict) and not r.get("draft") and r.get("published_at")
           and not r.get("prerelease") and RELEASE_TAG.match(r.get("tag_name") or "")]
    pub.sort(key=lambda r: r["published_at"], reverse=True)
    stable = pub[0] if pub else None

    def one(r):
        return {"version": r["tag_name"].lstrip("v"), "tag": r["tag_name"], "date": r.get("published_at", ""),
                "url": r.get("html_url", "")} if r else None
    return {"stable": one(stable), "preview": None, "dev": {"version": dev_version, "build": None}}


def compat_summary(doc: dict | None) -> dict | None:
    """Per Form Studio version: how many program versions work, do not work, were not tested; and the date."""
    if not doc:
        return None
    per: dict[str, dict[str, int]] = {}
    for e in doc.get("entries", []) or []:
        if not isinstance(e, dict):
            continue
        app = str(e.get("app") or "")
        v = str(e.get("verdict") or "")
        v = v if v in ("works", "not_working") else "untested"
        per.setdefault(app, {"works": 0, "not_working": 0, "untested": 0})[v] += 1
    fs = doc.get("form_studio") if isinstance(doc.get("form_studio"), dict) else {}
    return {"date": str(doc.get("generated") or ""), "apps": per,
            "form_studio": {k: str(fs.get(k) or "") for k in ("stable", "previous_stable", "dev")}}


def build(releases, dev_releases, nightly, mirror, compat, dev_version, now: str | None = None) -> dict:
    last = {}
    for s in SYSTEMS:
        for r in reversed((nightly or {}).get("runs", [])):
            if isinstance(r, dict) and s in (r.get("systems") or {}):
                last[s] = {"date": r.get("date", ""), "commit": r.get("commit", ""), "version": r.get("version", ""),
                           "run_url": r.get("run_url", ""), **{p: r["systems"][s].get(p, "missing") for p in PARTS}}
                break
    runs = [r for r in (nightly or {}).get("runs", []) if isinstance(r, dict)]
    checks = [c for c in (mirror or {}).get("checks", []) if isinstance(c, dict)]
    m = checks[-1] if checks else None
    return {"schema": SCHEMA, "generated": now or _now(),
            "versions": versions(releases or [], dev_releases or [], dev_version),
            "nightly": {"last": runs[-1] if runs else None, "systems": last},
            "compat": compat_summary(compat),
            "mirror": ({k: m.get(k) for k in ("date", "result", "tags", "assets", "resolved", "sampled", "verified",
                                              "index", "compat", "problems", "run_url")} if m else None)}


COMPAT_URL = "https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json"


def refresh(nightly: dict | None = None, mirror: dict | None = None) -> dict:
    """status.json from what is published: the releases (API), dev's version (the dev branch),
    nightly.json and mirror.json (ci-assets, unless newer ones are given) and compat.json (only when it matches its
    SHA-256). Standard library only; GITHUB_TOKEN raises the API's rate limit but is not needed."""
    import hashlib
    import urllib.request

    import assets
    from common import REPO, GitHub

    def raw(url):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "form-studio-status"}),
                                        timeout=60) as r:                            # noqa: S310
                return r.read()
        except OSError:
            return None

    def asset(path):
        b = assets.get(path)
        try:
            return json.loads(b) if b else None
        except ValueError:
            return None
    gh = GitHub()
    rel = gh.paginate(f"/repos/{REPO}/releases", 100)
    init = raw(f"https://raw.githubusercontent.com/{REPO}/dev/form/__init__.py") or b""
    m = re.search(rb'__version__ = "([^"]+)"', init)
    body, sha = raw(COMPAT_URL), raw(COMPAT_URL + ".sha256")
    compat = None
    if body and sha and hashlib.sha256(body).hexdigest() == sha.decode("utf-8", "replace").split()[0]:
        compat = json.loads(body)
    return build(rel, [], nightly or asset("status/nightly.json"), mirror or asset("status/mirror.json"), compat,
                 m.group(1).decode() if m else "")


# ---- command line -----------------------------------------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("nightly")
    n.add_argument("--jobs", required=True, help="the run's jobs (gh api .../runs/ID/jobs --paginate --jq .jobs)")
    n.add_argument("--sha", required=True)
    n.add_argument("--version", required=True)
    n.add_argument("--run-url", required=True)
    n.add_argument("--prev", default="")
    n.add_argument("--out", required=True)
    n.add_argument("--record", default="", help="also write this run's record alone here")
    n.add_argument("--required-macos-journeys", default="true")
    n.add_argument("--shards", default="", help="the journey shards a partial run ran (nightly.yml's shards input)")
    n.add_argument("--journey-shards", type=int, default=6, help="how many shards per system the journeys have")
    m = sub.add_parser("mirror")
    m.add_argument("--result", required=True)
    m.add_argument("--prev", default="")
    m.add_argument("--out", required=True)
    b = sub.add_parser("build")
    for k in ("releases", "dev-releases", "nightly", "mirror", "compat"):
        b.add_argument(f"--{k}", default="")
    b.add_argument("--dev-version", default="")
    b.add_argument("--out", required=True)
    r = sub.add_parser("refresh", help="build status.json from what is published now (the API, ci-assets, the mirror)")
    r.add_argument("--nightly", default="", help="a nightly.json newer than the published one")
    r.add_argument("--mirror", default="", help="a mirror.json newer than the published one")
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--file", required=True)
    v.add_argument("--sha", default="")
    v.add_argument("--release", action="store_true", help="the release verdict, not the whole night")
    a = ap.parse_args(argv)
    if a.cmd == "nightly":
        jobs = _load(a.jobs, [])
        req = {"macos.journeys": a.required_macos_journeys.strip().lower() not in ("false", "0", "no", "advisory")}
        prev = _load(a.prev, {})
        sel = parse_selection(a.shards, a.journey_shards)
        prev_runs = [r for r in prev.get("runs", []) if isinstance(r, dict)]

        seen: dict[str, dict] = {}

        def shards_of(r):
            if isinstance(r.get("shards"), dict):
                return r["shards"]
            url = r.get("run_url", "")
            if url not in seen:                       # read back from the run's jobs once per run
                got = run_jobs_from_api(url)
                seen[url] = shard_results(got) if got else {}
            return seen[url]
        rec = nightly_record(jobs, a.sha, a.version, a.run_url, required=req, selection=sel,
                             journey_shards=a.journey_shards, prev_runs=prev_runs, is_ancestor=ancestor_by_api,
                             shards_of=shards_of, changes=changes_by_api)
        Path(a.out).write_text(json.dumps(add_run(prev, rec), indent=1) + "\n", encoding="utf-8")
        if a.record:
            Path(a.record).write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
        print(f"nightly on {a.sha[:10]}: {rec['result']}" + "".join(f"\n  {x}" for x in failure_summary(rec)))
        return 0
    if a.cmd == "mirror":
        res = _load(a.result, {})
        if not res:
            raise SystemExit(f"{a.result}: no result")
        Path(a.out).write_text(json.dumps(add_check(_load(a.prev, {}), res), indent=1) + "\n", encoding="utf-8")
        return 0
    if a.cmd == "verdict":
        doc = _load(a.file, {})
        runs = doc.get("runs", [])
        r = nightly_for(doc, a.sha) if a.sha else (runs[-1] if runs else None)
        print(json.dumps(r, indent=1) if r else "no nightly run")
        return 0 if r and (release_verdict(r) if a.release else r.get("result")) == "passed" else 1
    if a.cmd == "refresh":
        doc = refresh(_load(a.nightly, {}) or None, _load(a.mirror, {}) or None)
        Path(a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(f"{a.out}: written")
        return 0
    if not a.dev_version:
        from sbom import app_version
        a.dev_version = app_version()
    doc = build(_load(a.releases, []), _load(a.dev_releases, []), _load(a.nightly, {}), _load(a.mirror, {}),
                _load(a.compat, {}) or None, a.dev_version)
    Path(a.out).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"{a.out}: stable {((doc['versions'] or {}).get('stable') or {}).get('version', '—')}, "
          f"nightly {((doc['nightly']['last'] or {}).get('result') or '—')}, "
          f"mirror {((doc['mirror'] or {}).get('result') or '—')}")
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
