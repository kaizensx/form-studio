"""The release gate: a release or patch (docs/RELEASING.md) is cut only when every condition holds on the commit it
is cut from. It refuses otherwise, and nothing overrides it.

    python scripts/ci/release_gate.py --tag v1.2.0 [--sha COMMIT] [--wait-ci] [--out gate.json]

Run it before tagging (the owner's checkout, with GITHUB_TOKEN or GH_TOKEN for the API), and it runs again in the
Desktop app workflow (app.yml, job "Release gate") for every version tag: the release job needs it, so a tag that
fails the gate builds but publishes nothing.

The conditions, each on the commit the tag points at:

  on main        the commit is on origin/main (main is what was released; a tag anywhere else is refused)
  version        the tag is the version form/__init__.py carries (v1.2.0 <-> 1.2.0)
  changelog      CHANGELOG.md has the version's section, `## X.Y.Z`, and `## Unreleased` has no entries (they are
                 folded into the release's section before tagging)
  neutral names  tests/test_neutral_names.py passes
  full suite     CI (ci.yml), which runs the whole unit suite on every push to dev and main, passed on this commit
                 (--wait-ci waits for it, up to 3 hours)
  release check  the unit suites and the essential journeys (scripts/ci/ui_shards.py ESSENTIAL) on macOS, Windows
                 and Linux passed on this commit: the release verdict (status_data.py `release`) of a run of the Nightly
                 workflow on it. A partial run is enough and is how a release is checked (`gh workflow run nightly.yml
                 -f ref=<sha> -f shards="essentials:Linux x64,essentials:Windows x64,essentials:macOS arm64"`: the
                 unit suites always run in full, and the essentials beside them, nothing else). It also passes on
                 on an ancestor whose diff to it (git diff --no-renames) is release bookkeeping only
                 (status_data.beyond_bookkeeping: the changelog, the ledger, the version line of form/__init__.py and
                 pyproject.toml and nothing else in them, and the release tooling by exact name), and no newer nightly
                 of an ancestor failed it. A partial run's carried shards are worked out again (status_data.carry_from)
                 and the record is refused unless every carry is one the rule makes
  nightly        reported, never refuses: the newest full nightly run (every journey, the speed, timing and memory
                 ones too) on this commit or an ancestor of it, with its date and what failed. A failure there has
                 an item on the operations repository; it never holds a release
  compat         the compatibility watch's compat.json (SHA-256 checked) has no ❌ (not_working) new with this release
                 for any program the lock pins, at its pinned version, for this app version (and for dev, which it is
                 cut from); a ❌ the last release published on GitHub has too is noted (a deleted release never
                 counts). No verdict at all for those versions is "not available" and refuses, except for the first
                 release of a new line (no release of the same major version is published on GitHub): noted. A list
                 older than COMPAT_MAX_DAYS means the daily watch stopped, and is refused
  mirror         every asset of every released lock, and of this commit's lock, still resolves on the mirror
                 (scripts/compat/watch.py mirror-tags)
  signing        which signing secrets the release workflow has (FORM_SIGN_MACOS, FORM_SIGN_NOTARY,
                 FORM_SIGN_WINDOWS: "true" or "false", set by app.yml from the secrets, never the secrets themselves).
                 Never refuses: without them the row says "noted: unsigned" and the release notes say so too

For a patch cut from main, run the release check (the partial Nightly run above) on the patch commit first: the
nightly run tests dev, so the patch commit needs a record of its own.

`--bootstrap` exists for one situation only: a repository whose main does not have nightly.yml yet (scheduled
workflows run only from main, so there is no nightly run and no compat.json to read). It is given by hand to a local
run; the release workflow (app.yml) never passes it. The gate accepts --bootstrap only while main has no nightly.yml;
then the nightly condition is met by the Interface tests workflow (ui.yml: the journeys on Windows and Linux) passing
on this commit as well as CI, and a missing compat.json is noted instead of refused. Once main has nightly.yml,
--bootstrap is refused, and the whole gate with it.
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
if __name__ == "__main__":
    import pyver                       # a Mac's system python3 (3.9) runs this again with 3.12 (pyver.py)
    pyver.ensure(__file__, ROOT)
from common import REPO, GitHub, log, summary  # noqa: E402
import status_data  # noqa: E402
from release_notes import signing_state  # noqa: E402
from status_data import BOOKKEEPING, RELEASE_TOOLING, VERSION_LINES, beyond_bookkeeping, release_verdict  # noqa: E402,F401

NIGHTLY_URL = f"https://raw.githubusercontent.com/{REPO}/ci-assets/status/nightly.json"
COMPAT_URL = "https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json"
COMPAT_MAX_DAYS = 3
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def kind_of(tag: str) -> tuple[str, str, str]:
    """(kind, version, base) for a release tag; kind is stable (a release) or patch. Anything else raises."""
    m = TAG.match(tag or "")
    if not m:
        raise ValueError(f"{tag!r} is not a release tag (vX.Y.Z)")
    base = f"{m[1]}.{m[2]}.{m[3]}"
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
        return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout

    def file(self, path: str) -> str | None:
        try:
            return self.git("show", f"{self.sha}:{path}")
        except subprocess.CalledProcessError:
            return None

    def is_ancestor(self, a: str, b: str) -> bool:
        return subprocess.run(["git", "merge-base", "--is-ancestor", a, b], cwd=ROOT,
                              capture_output=True).returncode == 0

    def changes(self, a: str, b: str) -> dict:
        """Every path the diff from a to b touches (a rename as its old and its new path) -> its zero-context patch for
        the version files (status_data.VERSION_LINES), None for the rest (beyond_bookkeeping needs no more)."""
        names = [p for p in self.git("diff", "--no-renames", "--name-only", "-z", a, b).split("\0") if p]
        return {p: (self.git("diff", "--no-renames", "-U0", a, b, "--", p) if p in VERSION_LINES else None)
                for p in names}

    def shards_of(self, r: dict) -> dict:
        """A nightly record's per-shard results; one written before `shards` existed is read back from its run."""
        if isinstance(r.get("shards"), dict):
            return r["shards"]
        url = r.get("run_url", "")
        cache = self.__dict__.setdefault("_shards", {})
        if url not in cache:
            try:
                got = status_data.run_jobs_from_api(url)
            except Exception:                                                  # noqa: BLE001
                got = None
            cache[url] = status_data.shard_results(got) if got else {}
        return cache[url]

    def on_main(self) -> bool | None:
        """The commit is main or an ancestor of it (GitHub's compare; the local origin/main when the API cannot
        answer). None when neither can tell."""
        try:
            d = self.gh.request("GET", f"/repos/{REPO}/compare/main...{self.sha}", ok404=True)
            if d:
                return d.get("status") in ("behind", "identical")
        except Exception:                                                      # noqa: BLE001
            pass
        r = subprocess.run(["git", "merge-base", "--is-ancestor", self.sha, "origin/main"], cwd=ROOT,
                           capture_output=True)
        return {0: True, 1: False}.get(r.returncode)

    def releases(self) -> list[str]:
        """The versions released on GitHub now: published, not a draft, not a pre-release, tagged vX.Y.Z. A release
        that was deleted is not among them."""
        out = []
        for r in self.gh.paginate(f"/repos/{REPO}/releases", 100) or []:
            if isinstance(r, dict) and not r.get("draft") and not r.get("prerelease") and r.get("published_at") \
                    and TAG.match(r.get("tag_name") or ""):
                out.append(r["tag_name"][1:])
        return out

    def signing(self) -> dict | None:
        return signing_state(os.environ)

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
        """passed, failed or waiting for the push runs of `workflow` on this commit (common.ci_state's rule)."""
        from common import ci_state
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
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "FORM_SKIP_UI": "1"})
        last = (r.stderr or r.stdout).strip().splitlines()
        return r.returncode == 0, last[-1] if last else ""

    def mirror(self) -> tuple[bool, str]:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "compat" / "watch.py"), "mirror-tags"], cwd=ROOT,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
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
    if not (section(text, base) or "").strip():
        return _row("changelog", False, f"no ## {base} section (rename ## Unreleased in the release commit)")
    left = [ln.strip() for ln in (section(text, "Unreleased") or "").splitlines() if ln.strip()
            and not ln.lstrip().startswith("#")]
    if left:
        return _row("changelog", False, f"## Unreleased still has {len(left)} line(s) ({left[0][:60]}): fold them "
                                        f"into ## {base} before tagging")
    return _row("changelog", True, f"## {base}; ## Unreleased has no entries")


def check_on_main(env: Env) -> dict:
    on = env.on_main()
    if on is None:
        return _row("on main", None, "cannot tell whether the commit is on main (no API answer, no origin/main here)")
    return _row("on main", bool(on), "the commit is on origin/main" if on else
                "the commit is not on origin/main: push main first, then the tag")


def check_signing(env: Env) -> dict:
    st = env.signing()
    if st is None:
        return _row("signing", "noted", "not known here: the release workflow's gate reads which signing secrets "
                                        "are set")
    missing = [n for k, n in (("macos", "macOS Developer ID"), ("notarized", "macOS notarization"),
                              ("windows", "Windows code signing")) if not st.get(k)]
    if not missing:
        return _row("signing", True, "macOS signed and notarized, Windows signed")
    return _row("signing", "noted", f"unsigned: no {', no '.join(missing)} (the release notes say so)")


def check_suite(env: Env) -> dict:
    s = env.workflow_state("ci.yml")
    return _row("full suite", s == "passed", f"CI on this commit: {s}")


def _carried(env: Env, r: dict, before: list[dict]) -> tuple[bool, str]:
    """A partial nightly run (status_data.py: only the failed shards run again): (every shard it carried is one
    status_data.carry_from carries from the records written before it, the text naming each shard and where it was
    carried from). A carry from a commit that is not an ancestor, across code changes, or over a newer failure of the
    shard is refused, whatever the record says."""
    if "partial" not in r:
        return True, ""
    carried = r.get("carried") or {}

    def beyond(a, b):
        return beyond_bookkeeping(env.changes(a, b))
    bad = []
    for k, v in sorted(carried.items()):
        src = status_data.carry_from(k, r["commit"], before, env.is_ancestor, beyond, env.shards_of)
        if src is None or src.get("commit") != v.get("commit"):
            bad.append(k)
    by = {}
    for k, v in sorted(carried.items()):
        by.setdefault(str(v.get("commit") or "")[:10], []).append(k.split(":", 1)[1])
    text = (f"; a partial run of {len(r.get('partial') or [])} journey shard(s), "
            + ("the others carried: " + "; ".join(f"{', '.join(v)} from {c}" for c, v in by.items())
               if by else "none carried"))
    if bad:
        text += (f"; carried where the rule carries nothing (not an ancestor, code changed since, or a newer "
                 f"failure of the shard): {', '.join(bad)}")
    return not bad, text


def _report_only(r: dict) -> str:
    """The part of a night that failed without holding the release: named in the row, never a refusal."""
    if r.get("result") == "passed" or release_verdict(r) != "passed" or "release" not in r:
        return ""
    bad = sorted({f"{s} {p}" for s, v in (r.get("systems") or {}).items() if isinstance(v, dict)
                  for p, x in v.items() if p not in ("required", *r.get("release_parts", ())) and x != "passed"})
    return f"; report only, not holding the release: {', '.join(bad) or 'the full night'} failed (an item is open)"


def check_release(env: Env, doc: dict | None, bootstrap: bool) -> dict:
    runs = [r for r in (doc or {}).get("runs", []) if isinstance(r, dict) and r.get("commit")]
    if bootstrap and not any(r["commit"] == env.sha or env.is_ancestor(r["commit"], env.sha) for r in runs):
        s = env.workflow_state("ui.yml")
        return _row("release check", s == "passed", "no nightly run yet (it runs once nightly.yml is on main); "
                                              f"bootstrap: Interface tests on this commit: {s}")
    if doc is None:
        return _row("release check", None, "no nightly record (status/nightly.json on ci-assets)")
    for i in range(len(runs) - 1, -1, -1):
        r = runs[i]
        c = r["commit"]
        if c != env.sha and not env.is_ancestor(c, env.sha):
            continue
        ok, how = _carried(env, r, runs[:i])
        how += _report_only(r)
        verdict = release_verdict(r)
        if c == env.sha:
            return _row("release check", verdict == "passed" and ok,
                        f"{verdict} on this commit (unit suites and essential journeys), "
                        f"{str(r.get('date'))[:10]}{how}")
        extra = beyond_bookkeeping(env.changes(c, env.sha))
        if verdict != "passed" or not ok:
            return _row("release check", False, f"the newest nightly of an ancestor ({c[:10]}, {str(r.get('date'))[:10]}) "
                                          f"failed{how}")
        if extra:
            return _row("release check", False, f"the newest passing nightly is on {c[:10]}; since then "
                                          f"{len(extra)} file(s) beyond release bookkeeping changed "
                                          f"({', '.join(extra[:3])}): run the release check on this commit")
        return _row("release check", True, f"passed on {c[:10]} ({str(r.get('date'))[:10]}); only release bookkeeping "
                                     f"changed since{how}")
    return _row("release check", False, "no run of the Nightly workflow on this commit: run the release check (the "
                                        "unit suites and the essentials, docs/RELEASING.md)")


def check_nightly(env: Env, doc: dict | None) -> dict:
    """Reported, never refused: the newest full nightly (not a partial run) on this commit or an ancestor, its date
    and what failed in it. The night's every journey and its speed, timing and memory checks inform; they never hold
    a release."""
    runs = [r for r in (doc or {}).get("runs", []) if isinstance(r, dict) and r.get("commit") and "partial" not in r]
    for r in reversed(runs):
        c = r["commit"]
        if c != env.sha and not env.is_ancestor(c, env.sha):
            continue
        where = "this commit" if c == env.sha else f"an ancestor, {c[:10]}"
        res = str(r.get("result") or release_verdict(r) or "unknown")
        bad = sorted({f"{s} {p}" for s, v in (r.get("systems") or {}).items() if isinstance(v, dict)
                      for p, x in v.items() if p not in ("required",) and x != "passed"})
        return _row("nightly", "noted", f"report only: {res} on {where} ({str(r.get('date'))[:10]})"
                                        + (f"; failed: {', '.join(bad)}" if bad and res != "passed" else "")
                                        + (f"; {r['run_url']}" if r.get("run_url") else ""))
    return _row("nightly", "noted", "report only: no full nightly run on this commit or an ancestor yet")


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
    failing = [e for e in doc["entries"] if e["verdict"] == "not_working" and e["app"] in apps
               and e["program"] in pins and fcompat._same(e["version"], pins[e["program"]])]
    # A ❌ the last published release has too (same program, version and platform) is not this release's doing:
    # holding the release keeps nobody from it. It is noted, and only a ❌ that is new with this release blocks.
    def _num(v: str) -> tuple[int, ...] | None:
        return tuple(int(p) for p in v.split(".")) if re.fullmatch(r"\d+\.\d+\.\d+", v or "") else None
    # "the last release" is one published on GitHub now: the verdicts of a release that was deleted never count
    released = sorted((v for v in set(env.releases()) if _num(v) and _num(v) < _num(base)), key=_num)
    last = released[-1] if released else ""
    before = {(e["program"], e["version"], e["platform"]) for e in doc["entries"]
              if last and e["app"] == last and e["verdict"] == "not_working"}
    new = sorted({f"{e['program']} {e['version']} on {e['platform']} with {e['app']}" for e in failing
                  if (e["program"], e["version"], e["platform"]) not in before})
    old = sorted({f"{e['program']} {e['version']} on {e['platform']}" for e in failing
                  if (e["program"], e["version"], e["platform"]) in before})
    if new:
        return _row("compat", False, f"❌ for pinned programs: {'; '.join(new[:6])}")
    if old:
        return _row("compat", True, f"no ❌ new with this release; {len(old)} already ❌ with {last}, noted for a "
                                    f"patch: {'; '.join(old[:6])}")
    n = sum(1 for e in doc["entries"] if e["app"] in apps and e["program"] in pins
            and fcompat._same(e["version"], pins[e["program"]]))
    if n == 0:
        if not any(_num(v)[0] == x for v in released):
            return _row("compat", "noted", f"no verdicts yet for {', '.join(sorted(apps))} at the pinned versions: "
                                           f"the first release of the {x}.x line, noted (list of {doc['generated'][:10]})")
        return _row("compat", None, f"no verdicts for {', '.join(sorted(apps))} at the pinned versions (list of "
                                    f"{doc['generated'][:10]}): the watch has not tested this release")
    return _row("compat", True, f"no ❌ for the {len(pins)} pinned programs ({n} verdicts for "
                                f"{', '.join(sorted(apps))}; list of {doc['generated'][:10]})")


def gate(tag: str, env: Env, bootstrap: bool = False) -> dict:
    kind, version, base = kind_of(tag)
    rows = []
    if bootstrap and env.main_has(".github/workflows/nightly.yml"):
        rows.append(_row("bootstrap", False, "main has nightly.yml: the bootstrap is over, the nightly run decides"))
        bootstrap = False
    rows.append(check_on_main(env))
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
    rows.append(check_release(env, doc, bootstrap))
    rows.append(check_nightly(env, doc))
    rows.append(check_compat(env, kind, version, base, bootstrap))
    ok, why = env.mirror()
    rows.append(_row("mirror", ok, why))
    rows.append(check_signing(env))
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
    if sha:                                         # a branch, HEAD or a short hash: the commit it names
        r = subprocess.run(["git", "rev-parse", "--verify", f"{sha}^{{commit}}"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            print(f"release gate: refused: {sha!r} is not a commit here", file=sys.stderr)
            return 1
        sha = r.stdout.strip()
    else:
        r = subprocess.run(["git", "rev-parse", f"{a.tag}^{{commit}}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        sha = r.stdout.strip() if r.returncode == 0 else subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout.strip()
    res = gate(a.tag, Env(sha, a.wait_ci), a.bootstrap)
    text = report(res)
    print(text)
    summary(text)
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
