"""The release system's published records, and the status JSON the website's Status page reads.

    python scripts/ci/status_data.py nightly --jobs jobs.json --sha SHA --version V --run-url URL \
        [--prev nightly.json] --out nightly.json [--required-macos-journeys true|false]
    python scripts/ci/status_data.py mirror --result mirror-result.json [--prev mirror.json] --out mirror.json
    python scripts/ci/status_data.py build [--releases r.json] [--dev-releases d.json] [--nightly n.json]
        [--mirror m.json] [--compat compat.json] [--dev-version 1.2.0-dev] --out status.json
    python scripts/ci/status_data.py verdict --file nightly.json [--sha SHA]       exit 0 when that run passed

Where they live: the `ci-assets` branch of this repository (scripts/ci/assets.py), at
    status/nightly.json   every nightly run: the dev commit it tested, per system the unit suite and the journeys
    status/mirror.json    every weekly mirror integrity check
    status/status.json    the summary the Status page reads (versions, last nightly per system, compat, mirror)
and so at https://raw.githubusercontent.com/kaizensx/form-studio/ci-assets/status/<file>. The release gate
(scripts/ci/release_gate.py) reads nightly.json.

The schemas only grow (docs/RELEASING.md, *The release system*): `schema` stays 1; fields are added, never renamed
or removed; a reader ignores what it does not know. Each record carries its own date, so a reader judges how old it
is when it reads it: nothing here ever says "current".
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

SCHEMA = 1
NIGHTLY_KEEP = 120
MIRROR_KEEP = 60
SYSTEMS = ("linux", "macos", "windows")
PARTS = ("unit", "journeys")
# how each nightly job is named (nightly.yml); the called CI workflow's jobs appear as "<caller> / <job>"
UNIT_JOB = {"linux": "test (ubuntu-latest)", "macos": "test (macos-latest)", "windows": "test (windows-latest)"}
JOURNEY_JOB = {"linux": "journeys (Linux", "macos": "journeys (macOS", "windows": "journeys (Windows"}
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


def nightly_record(jobs: list[dict], sha: str, version: str, run_url: str, date: str | None = None,
                   required: dict | None = None) -> dict:
    required = required or {}
    systems = {}
    for s in SYSTEMS:
        unit = outcome(jobs, lambda n, s=s: n == UNIT_JOB[s] or n.endswith(" / " + UNIT_JOB[s]))
        jour = outcome(jobs, lambda n, s=s: n.startswith(JOURNEY_JOB[s]))
        systems[s] = {"unit": unit, "journeys": jour,
                      "required": sorted(p for p in PARTS if required.get(f"{s}.{p}", True))}
    ok = all(systems[s][p] == "passed" for s in SYSTEMS for p in systems[s]["required"])
    return {"date": date or _now(), "commit": sha, "version": version, "run_url": run_url,
            "result": "passed" if ok else "failed", "systems": systems}


def add_run(prev: dict, rec: dict, keep: int = NIGHTLY_KEEP) -> dict:
    runs = [r for r in prev.get("runs", []) if isinstance(r, dict)] + [rec]
    rest = {k: v for k, v in prev.items() if k not in ("schema", "updated", "runs")}
    return {"schema": SCHEMA, "updated": rec["date"], **rest, "runs": runs[-keep:]}


def nightly_for(doc: dict, sha: str) -> dict | None:
    """The newest nightly run that tested `sha`, or None."""
    runs = [r for r in (doc or {}).get("runs", []) if isinstance(r, dict) and r.get("commit") == sha]
    return runs[-1] if runs else None


def failure_summary(rec: dict) -> list[str]:
    return [f"{s}: {p} {rec['systems'][s][p]}" for s in SYSTEMS for p in rec["systems"][s].get("required", PARTS)
            if rec["systems"][s][p] != "passed"]


# ---- the mirror integrity check -------------------------------------------------------------------------------------

def add_check(prev: dict, res: dict, keep: int = MIRROR_KEEP) -> dict:
    checks = [c for c in prev.get("checks", []) if isinstance(c, dict)] + [res]
    return {"schema": SCHEMA, "updated": res.get("date", _now()), "checks": checks[-keep:]}


# ---- the summary for the Status page --------------------------------------------------------------------------------

DEV_TAG = re.compile(r"-dev\.\d+$")


def versions(releases: list[dict], dev_releases: list[dict], dev_version: str) -> dict:
    pub = [r for r in releases if isinstance(r, dict) and not r.get("draft") and r.get("published_at")
           and not DEV_TAG.search(r.get("tag_name") or "")]
    pub.sort(key=lambda r: r["published_at"], reverse=True)
    stable = next((r for r in pub if not r.get("prerelease")), None)
    preview = next((r for r in pub if r.get("prerelease")), None)
    devb = sorted((r for r in dev_releases if isinstance(r, dict) and DEV_TAG.search(r.get("tag_name") or "")
                   and not r.get("draft")), key=lambda r: r.get("published_at") or "", reverse=True)

    def one(r):
        return {"version": r["tag_name"].lstrip("v"), "tag": r["tag_name"], "date": r.get("published_at", ""),
                "url": r.get("html_url", "")} if r else None
    if preview and stable and preview["published_at"] < stable["published_at"]:
        preview_now = None                                 # the stable release is newer than every preview
    else:
        preview_now = preview
    return {"stable": one(stable), "preview": one(preview_now), "dev": {"version": dev_version, "build": one(devb[0]) if devb else None}}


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
DEV_REPO = "kaizensx/form-studio-dev"


def refresh(nightly: dict | None = None, mirror: dict | None = None) -> dict:
    """status.json from what is published: the releases of both repositories (API), dev's version (the dev branch),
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
    devrel = gh.paginate(f"/repos/{DEV_REPO}/releases", 30)
    init = raw(f"https://raw.githubusercontent.com/{REPO}/dev/form/__init__.py") or b""
    m = re.search(rb'__version__ = "([^"]+)"', init)
    body, sha = raw(COMPAT_URL), raw(COMPAT_URL + ".sha256")
    compat = None
    if body and sha and hashlib.sha256(body).hexdigest() == sha.decode("utf-8", "replace").split()[0]:
        compat = json.loads(body)
    return build(rel, devrel, nightly or asset("status/nightly.json"), mirror or asset("status/mirror.json"), compat,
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
    a = ap.parse_args(argv)
    if a.cmd == "nightly":
        jobs = _load(a.jobs, [])
        req = {"macos.journeys": a.required_macos_journeys.strip().lower() not in ("false", "0", "no", "advisory")}
        rec = nightly_record(jobs, a.sha, a.version, a.run_url, required=req)
        Path(a.out).write_text(json.dumps(add_run(_load(a.prev, {}), rec), indent=1) + "\n", encoding="utf-8")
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
        return 0 if r and r.get("result") == "passed" else 1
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
    sys.exit(main())
