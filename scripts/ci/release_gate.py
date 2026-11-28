"""The release gate: a stable or preview release (docs/RELEASING.md) is cut only when every condition holds on the
commit it is cut from. It refuses otherwise, and nothing overrides it.

    python scripts/ci/release_gate.py --tag v1.2.0-preview.1 [--sha COMMIT] [--wait-ci] [--out gate.json]

Run it before tagging (the owner's checkout, with GITHUB_TOKEN or GH_TOKEN for the API), and it runs again in the
Desktop app workflow (app.yml, job "Release gate") for every version tag: the release job needs it, so a tag that
fails the gate builds but publishes nothing.

The conditions, each on the commit the tag points at:

  version        the tag is the version form/__init__.py carries (v1.2.0-preview.1 <-> 1.2.0-preview.1)
  changelog      CHANGELOG.md has the version's section: `## X.Y.Z` for a stable release or a patch; for a preview
                 `## X.Y.0` or a `## Unreleased` with notes in it
  neutral names  tests/test_neutral_names.py passes
  full suite     CI (ci.yml), which runs the whole unit suite on every push to dev and main, passed on this commit
                 (--wait-ci waits for it, up to 3 hours)
  nightly        the nightly run (nightly.yml: the unit suite and the interface journeys on macOS, Windows and Linux)
                 passed on this commit, or on an ancestor that differs from it only in release bookkeeping
                 (BOOKKEEPING: the version, the changelog, the ledger), and no newer nightly of an ancestor failed
  compat         the compatibility watch's compat.json (SHA-256 checked) has no ❌ (not_working) for any program the
                 lock pins, at its pinned version, for this app version (and for dev, which it is cut from); a
                 list older than COMPAT_MAX_DAYS means the daily watch stopped, and is refused
  mirror         every asset of every released lock, and of this commit's lock, still resolves on the mirror
                 (scripts/compat/watch.py mirror-tags)

For a patch cut from main, run the Nightly workflow by hand with ref main first: the nightly run tests dev, so the
patch commit needs a record of its own.

`--bootstrap` exists for one situation only: the release that first brings nightly.yml to main. Scheduled workflows
run only from main, so before that release there is no nightly run and no compat.json to read. The gate accepts
--bootstrap only while main has no nightly.yml; then the nightly condition is met by the Interface tests workflow
(ui.yml: the journeys on Windows and Linux) passing on this commit as well as CI, and a missing compat.json is noted
instead of refused. Once main has nightly.yml, --bootstrap is refused.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from common import REPO, GitHub, log, summary  # noqa: E402

NIGHTLY_URL = f"https://raw.githubusercontent.com/{REPO}/ci-assets/status/nightly.json"
COMPAT_URL = "https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json"
BOOKKEEPING = ("form/__init__.py", "pyproject.toml", "CHANGELOG.md", "docs/STATUS.md")
COMPAT_MAX_DAYS = 3
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-(preview)\.(\d+))?$")


def kind_of(tag: str) -> tuple[str, str, str]:
    """(kind, version, base) for a release tag; kind is preview, stable or patch. Anything else raises."""
    m = TAG.match(tag or "")
    if not m:
        raise ValueError(f"{tag!r} is not a release tag (vX.Y.Z or vX.Y.0-preview.N)")
    base = f"{m[1]}.{m[2]}.{m[3]}"
    if m[4]:
        if m[3] != "0":
            raise ValueError(f"{tag}: a preview is of a minor version (X.Y.0-preview.N)")
        return "preview", f"{base}-preview.{m[5]}", base
    return ("patch" if m[3] != "0" else "stable"), base, base


class Env:
    """Everything the gate reads from outside. Tests pass a stand-in."""

    def __init__(self, sha: str, wait_ci: bool = False):
        self.sha = sha
        self.wait = wait_ci
        self.gh = GitHub()

    def now(self) -> dt.datetime:
        return dt.datetime.now(dt.timezone.utc)

    def git(self, *a: str) -> str:
        return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True).stdout

    def file(self, path: str) -> str | None:
        try:
            return self.git("show", f"{self.sha}:{path}")
        except subprocess.CalledProcessError:
            return None

    def is_ancestor(self, a: str, b: str) -> bool:
        return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=ROOT,
                              capture_output=True).returncode == 0

    def changed(self, a: str, b: str) -> list[str]:
        return self.git("diff", "--name-only", a, b).split()

    def fetch(self, url: str) -> bytes | None:
        req = urllib.request.Request(url, headers={"User-Agent": "form-studio-release-gate"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:                 # noqa: S310 (https, fixed hosts)
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def workflow_state(self, workflow: str) -> str:
        """passed, failed or waiting for the push runs of `workflow` on this commit (devbuild.py's rule)."""
        from devbuild import ci_state
        end = time.time() + (3 * 3600 if self.wait else 0)
        while True:
            res = self.gh.request("GET", f"/repos/{REPO}/actions/workflows/{workflow}/runs?head_sha={self.sha}"
                                         "&event=push&per_page=20")
            state = ci_state((res or {}).get("workflow_runs") or [])
            if state != "waiting" or time.time() >= end:
                return state
            log(f"{workflow} on {self.sha[:7]}: waiting")
            time.sleep(60)

    def main_has(self, path: str) -> bool:
        return self.gh.request("GET", f"/repos/{REPO}/contents/{path}?ref=main", ok404=True) is not None

    def neutral_names(self) -> tuple[bool, str]:
        r = subprocess.run([sys.executable, "-m", "unittest", "-q", "tests.test_neutral_names"], cwd=ROOT,
                           capture_output=True, text=True, env={**os.environ, "FORM_SKIP_UI": "1"})
        last = (r.stderr or r.stdout).strip().splitlines()
        return r.returncode == 0, last[-1] if last else ""

    def mirror(self) -> tuple[bool, str]:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "compat" / "watch.py"), "mirror-tags"], cwd=ROOT,
                           capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip().splitlines()
        return r.returncode == 0, "; ".join(out[:4])


def _row(name: str, ok, detail: str) -> dict:
    return {"name": name, "ok": ok, "detail": detail}


def check_version(env: Env, version: str) -> dict:
    text = env.file("form/__init__.py") or ""
    m = re.search(r'__version__ = "([^"]+)"', text)
    have = m.group(1) if m else ""
    return _row("version", have == version, f"form/__init__.py says {have or 'nothing'}"
                + ("" if have == version else f", the tag says {version}"))


def check_changelog(env: Env, kind: str, base: str) -> dict:
    sys.path.insert(0, str(HERE))
    from release_notes import section
    text = env.file("CHANGELOG.md") or ""
    if section(text, base) is not None and section(text, base).strip():
        return _row("changelog", True, f"## {base}")
    if kind == "preview":
        body = section(text, "Unreleased")
        if body and body.strip():
            return _row("changelog", True, "## Unreleased (the preview's notes)")
        return _row("changelog", False, f"no ## {base} and no ## Unreleased notes")
    return _row("changelog", False, f"no ## {base} section (rename ## Unreleased in the release commit)")


def check_suite(env: Env) -> dict:
    s = env.workflow_state("ci.yml")
    return _row("full suite", s == "passed", f"CI on this commit: {s}")


def check_nightly(env: Env, doc: dict | None, bootstrap: bool) -> dict:
    runs = [r for r in (doc or {}).get("runs", []) if isinstance(r, dict) and r.get("commit")]
    if bootstrap and not any(r["commit"] == env.sha or env.is_ancestor(r["commit"], env.sha) for r in runs):
        s = env.workflow_state("ui.yml")
        return _row("nightly", s == "passed", "no nightly run yet (it runs once nightly.yml is on main); "
                                              f"bootstrap: Interface tests on this commit: {s}")
    if doc is None:
        return _row("nightly", None, "no nightly record (status/nightly.json on ci-assets)")
    for r in reversed(runs):
        c = r["commit"]
        if c == env.sha:
            return _row("nightly", r.get("result") == "passed",
                        f"{r.get('result')} on this commit, {str(r.get('date'))[:10]}")
        if not env.is_ancestor(c, env.sha):
            continue
        extra = [p for p in env.changed(c, env.sha) if p not in BOOKKEEPING]
        if r.get("result") != "passed":
            return _row("nightly", False, f"the newest nightly of an ancestor ({c[:10]}, {str(r.get('date'))[:10]}) "
                                          "failed")
        if extra:
            return _row("nightly", False, f"the newest passing nightly is on {c[:10]}; since then "
                                          f"{len(extra)} file(s) beyond release bookkeeping changed "
                                          f"({', '.join(extra[:3])}): wait for tonight's run")
        return _row("nightly", True, f"passed on {c[:10]} ({str(r.get('date'))[:10]}); only release bookkeeping "
                                     "changed since")
    return _row("nightly", False, "no nightly run on this commit or an ancestor of it")


def check_compat(env: Env, kind: str, version: str, base: str, bootstrap: bool) -> dict:
    sys.path.insert(0, str(ROOT))
    from form.modules import compat as fcompat
    body = env.fetch(COMPAT_URL)
    sha = env.fetch(COMPAT_URL + ".sha256")
    if body is None or sha is None:
        return _row("compat", "noted" if bootstrap else None,
                    "compat.json is not published yet (the compatibility watch runs from main)")
    try:
        fcompat.verify(body, sha.decode("utf-8", "replace"))
        doc = fcompat.parse(body)
    except fcompat.CompatError as e:
        return _row("compat", False, str(e))
    gen = doc["generated"]
    try:
        age = (env.now() - dt.datetime.fromisoformat(gen.replace("Z", "+00:00"))).days
    except ValueError:
        return _row("compat", False, f"compat.json has no readable date ({gen!r})")
    if age > COMPAT_MAX_DAYS:
        return _row("compat", False, f"compat.json is {age} days old (the watch runs daily; it has stopped)")
    lock = json.loads(env.file("form/modules/lock.json") or "{}")
    pins = {aid: str(a.get("version") or "") for aid, a in (lock.get("apps") or {}).items()}
    x, y, z = (int(n) for n in base.split("."))
    apps = {version, base} | ({"dev"} if z == 0 else {f"{x}.{y}.{z - 1}"})
    bad = sorted({f"{e['program']} {e['version']} on {e['platform']} with {e['app']}" for e in doc["entries"]
                  if e["verdict"] == "not_working" and e["app"] in apps and e["program"] in pins
                  and fcompat._same(e["version"], pins[e["program"]])})
    if bad:
        return _row("compat", False, f"❌ for pinned programs: {'; '.join(bad[:6])}")
    n = sum(1 for e in doc["entries"] if e["app"] in apps and e["program"] in pins
            and fcompat._same(e["version"], pins[e["program"]]))
    return _row("compat", True, f"no ❌ for the {len(pins)} pinned programs ({n} verdicts for "
                                f"{', '.join(sorted(apps))}; list of {doc['generated'][:10]})")


def gate(tag: str, env: Env, bootstrap: bool = False) -> dict:
    kind, version, base = kind_of(tag)
    rows = []
    if bootstrap and env.main_has(".github/workflows/nightly.yml"):
        rows.append(_row("bootstrap", False, "main has nightly.yml: the bootstrap is over, the nightly run decides"))
        bootstrap = False
    rows.append(check_version(env, version))
    rows.append(check_changelog(env, kind, base))
    ok, why = env.neutral_names()
    rows.append(_row("neutral names", ok, why or ("passed" if ok else "failed")))
    rows.append(check_suite(env))
    raw = env.fetch(NIGHTLY_URL)
    try:
        doc = json.loads(raw) if raw else None
    except ValueError:
        doc = None
    rows.append(check_nightly(env, doc, bootstrap))
    rows.append(check_compat(env, kind, version, base, bootstrap))
    ok, why = env.mirror()
    rows.append(_row("mirror", ok, why))
    passed = all(r["ok"] is True or r["ok"] == "noted" for r in rows)
    return {"tag": tag, "kind": kind, "commit": env.sha, "bootstrap": bootstrap, "passed": passed, "conditions": rows}


def report(res: dict) -> str:
    mark = {True: "✅", False: "❌", None: "❌ not available", "noted": "⚠️ noted"}
    lines = [f"### Release gate: {res['tag']} ({res['kind']}) on `{res['commit'][:10]}`"
             + (" (bootstrap)" if res["bootstrap"] else ""), "",
             "| Condition | | Detail |", "|---|---|---|"]
    lines += [f"| {r['name']} | {mark.get(r['ok'], r['ok'])} | {r['detail'].replace('|', '/')} |"
              for r in res["conditions"]]
    lines += ["", "**Passed: the release may be published.**" if res["passed"] else
              "**Refused: nothing is published.** Fix what is ❌ and run the gate again."]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tag", required=True)
    ap.add_argument("--sha", default="", help="the commit (default: what the tag points at, else HEAD)")
    ap.add_argument("--wait-ci", action="store_true", help="wait for CI on the commit to finish")
    ap.add_argument("--bootstrap", action="store_true", help="only while main has no nightly.yml (see above)")
    ap.add_argument("--out", default="")
    a = ap.parse_args(argv)
    try:
        kind_of(a.tag)
    except ValueError as e:
        print(f"release gate: refused: {e}", file=sys.stderr)
        return 1
    sha = a.sha
    if not sha:
        r = subprocess.run(["git", "rev-parse", f"{a.tag}^{{commit}}"], cwd=ROOT, capture_output=True, text=True)
        sha = r.stdout.strip() if r.returncode == 0 else subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    res = gate(a.tag, Env(sha, a.wait_ci), a.bootstrap)
    text = report(res)
    print(text)
    summary(text)
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
