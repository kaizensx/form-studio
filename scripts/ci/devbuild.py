"""Dev builds: what .github/workflows/dev-builds.yml runs around the desktop build of a push to dev.

    python scripts/ci/devbuild.py version --run 57               v1.2.0-dev.57 (form/__init__.py's version, run number)
    python scripts/ci/devbuild.py wait-ci --sha <commit>          wait for CI on that push: 0 passed, 3 did not
    python scripts/ci/devbuild.py prune [--keep 10] [--dry-run]   keep only the newest dev builds on DEV_REPO

The builds are published as pre-releases on a separate public repository, DEV_REPO, so the main repository's release
list stays clean and nothing that announces releases (Discord, the release draft) sees them. Dev builds are
disposable: unlike the modules mirror, which is append-only, DEV_REPO keeps only the newest KEEP of them. prune
refuses any other repository and any tag that is not a dev build, whatever calls it.

The Dev update channel reads DEV_REPO (form/updates.py DEV_LIST_API); Stable and Preview never do.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import REPO, GitHub, log  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEV_REPO = "kaizensx/form-studio-dev"
KEEP = 10
NOT_PASSED = 3                 # wait-ci's exit code when CI failed or never finished (an error exits 1)
DEV_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)-dev\.(\d+)$")


def is_dev_build(tag: str) -> bool:
    return bool(DEV_TAG.match(str(tag or "")))


def version(run: int, init: Path | None = None) -> str:
    """The tag of a dev build: the version dev carries (X.Y.Z-dev) and the workflow's run number."""
    text = (init or ROOT / "form" / "__init__.py").read_text(encoding="utf-8")
    v = re.search(r'__version__ = "([^"]+)"', text).group(1)
    base = v.split("-", 1)[0]
    if not re.fullmatch(r"\d+\.\d+\.\d+", base) or not v.endswith("-dev"):
        raise SystemExit(f"dev carries {v!r}, not X.Y.Z-dev (docs/RELEASING.md); no dev build is made from it")
    tag = f"v{base}-dev.{int(run)}"
    assert is_dev_build(tag)
    return tag


def ci_state(runs: list[dict]) -> str:
    """'passed', 'failed' or 'waiting' for the CI runs of one push (the newest attempt of each counts)."""
    runs = [r for r in runs or [] if r.get("event") == "push"]
    if not runs:
        return "waiting"
    r = max(runs, key=lambda r: (r.get("run_attempt") or 1, r.get("id") or 0))
    if r.get("status") != "completed":
        return "waiting"
    return "passed" if r.get("conclusion") == "success" else "failed"


def wait_ci(gh: GitHub, sha: str, workflow: str = "ci.yml", timeout: float = 3 * 3600, every: float = 60) -> int:
    end = time.time() + timeout
    while True:
        res = gh.request("GET", f"/repos/{REPO}/actions/workflows/{workflow}/runs?head_sha={sha}&event=push&per_page=20")
        state = ci_state((res or {}).get("workflow_runs") or [])
        log(f"CI on {sha[:7]}: {state}")
        if state != "waiting":
            return 0 if state == "passed" else NOT_PASSED
        if time.time() > end:
            log("CI did not finish in time; no dev build is published")
            return NOT_PASSED
        time.sleep(every)


def to_prune(releases: list[dict], keep: int = KEEP) -> list[dict]:
    """The dev builds beyond the newest `keep`. Anything that is not a dev build is never in the list."""
    dev = [r for r in releases if is_dev_build(r.get("tag_name", ""))]
    dev.sort(key=lambda r: tuple(int(x) for x in DEV_TAG.match(r["tag_name"]).groups()), reverse=True)
    return dev[max(0, keep):]


def prune(gh: GitHub, repo: str, keep: int = KEEP) -> list[str]:
    if repo != DEV_REPO:
        raise SystemExit(f"refused: only {DEV_REPO} is pruned; every other repository keeps its releases")
    rel = gh.paginate(f"/repos/{repo}/releases", 300)
    gone = []
    for r in to_prune(rel, keep):
        assert is_dev_build(r["tag_name"])
        gh.request("DELETE", f"/repos/{repo}/releases/{r['id']}")
        gh.request("DELETE", f"/repos/{repo}/git/refs/tags/{r['tag_name']}", ok404=True)
        gone.append(r["tag_name"])
    log(f"kept the newest {keep} dev builds; removed {len(gone)}: {', '.join(gone) or 'none'}")
    return gone


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("version")
    v.add_argument("--run", type=int, required=True)
    w = sub.add_parser("wait-ci")
    w.add_argument("--sha", required=True)
    w.add_argument("--workflow", default="ci.yml")
    w.add_argument("--timeout", type=float, default=3 * 3600)
    p = sub.add_parser("prune")
    p.add_argument("--repo", default=DEV_REPO)
    p.add_argument("--keep", type=int, default=KEEP)
    p.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "version":
        print(version(a.run))
        return 0
    if a.cmd == "wait-ci":
        return wait_ci(GitHub(), a.sha, a.workflow, a.timeout)
    prune(GitHub(repo=a.repo, dry_run=a.dry_run), a.repo, a.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
