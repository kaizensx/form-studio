"""Which Dependabot pull requests land now (dependabot-land.yml).

Dependabot keeps opening its pull requests (and its alerts), but none is merged as it is: a merged Dependabot pull
request would make dependabot[bot] an author on dev and main. dependabot-land.yml applies the change of each green one
as a new commit of kaizensx, pushes it to dev with the owner's token, and closes the pull request.

A pull request lands (always on dev) when it is open, by dependabot[bot], against dev (or main: a security update
targets the default branch), every check on its head passed (success,
neutral or skipped; nothing pending), and either it was named by hand (workflow_dispatch `pr`) or it is an update of
GitHub Actions without a major version (what dependabot-auto-merge.yml merged before). Python and npm updates, and
major versions, wait for a person: run the workflow with their number.

    dependabot_land.py plan [--pr N] [--out plan.json]   the pull requests to land: [{number, title, head, base_sha}]

The token is GITHUB_TOKEN or GH_TOKEN (read access is enough).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import GitHub, log, md, summary  # noqa: E402

DEPENDABOT = "dependabot[bot]"
OK = {"success", "neutral", "skipped"}


def ecosystem(head_ref: str) -> str:
    """dependabot/github_actions/... -> github_actions."""
    parts = (head_ref or "").split("/")
    return parts[1] if len(parts) > 2 and parts[0] == "dependabot" else ""


def update_types(message: str) -> set[str]:
    return set(re.findall(r"update-type:\s*(version-update:semver-[a-z]+)", message or ""))


def automatic(head_ref: str, message: str) -> bool:
    types = update_types(message)
    return ecosystem(head_ref) == "github_actions" and bool(types) and "version-update:semver-major" not in types


def green(check_runs: list[dict], statuses: list[dict]) -> tuple[bool, str]:
    """Every check run finished well and every commit status is success; and there is at least one check."""
    if not check_runs and not statuses:
        return False, "no checks yet"
    latest: dict[str, dict] = {}
    for c in check_runs:                       # a re-run replaces the earlier run of the same name
        k = c.get("name", "")
        if k not in latest or (c.get("id") or 0) > (latest[k].get("id") or 0):
            latest[k] = c
    for c in latest.values():
        if c.get("status") != "completed":
            return False, f"{c.get('name')} is {c.get('status')}"
        if c.get("conclusion") not in OK:
            return False, f"{c.get('name')}: {c.get('conclusion')}"
    seen: dict[str, str] = {}
    for s in statuses:                         # newest first, as the API returns them
        seen.setdefault(s.get("context", ""), s.get("state", ""))
    for ctx, state in seen.items():
        if state != "success":
            return False, f"{ctx}: {state}"
    return True, "green"


def plan(gh: GitHub, only: int | None = None) -> list[dict]:
    pulls = [gh.request("GET", gh.r(f"/pulls/{only}"))] if only else gh.paginate(gh.r("/pulls?state=open"), 300)
    out, rows = [], []
    for p in pulls:
        n, ref = p.get("number"), (p.get("head") or {}).get("ref", "")
        if (p.get("user") or {}).get("login") != DEPENDABOT or p.get("state") != "open":
            if only:
                rows.append(f"| #{n} | not an open Dependabot pull request | skipped |")
            continue
        if (p.get("base") or {}).get("ref") not in ("dev", "main") or \
                ((p.get("head") or {}).get("repo") or {}).get("full_name") != gh.repo:
            rows.append(f"| #{n} | not a branch of this repository against dev or main | skipped |")
            continue
        sha = p["head"]["sha"]
        msg = ((gh.request("GET", gh.r(f"/commits/{sha}")) or {}).get("commit") or {}).get("message", "")
        if not only and not automatic(ref, msg):
            rows.append(f"| #{n} | {ecosystem(ref)} {', '.join(sorted(update_types(msg))) or '?'} | waits for a person |")
            continue
        runs = (gh.request("GET", gh.r(f"/commits/{sha}/check-runs?per_page=100")) or {}).get("check_runs") or []
        sts = gh.paginate(gh.r(f"/commits/{sha}/statuses"), 300)
        ok, why = green(runs, sts)
        if not ok:
            rows.append(f"| #{n} | {why} | not yet |")
            continue
        rows.append(f"| #{n} | {md(p.get('title', ''), 80)} | lands |")
        out.append({"number": n, "title": p.get("title", ""), "head": ref, "head_sha": sha,
                    "base_sha": (p.get("base") or {}).get("sha", "")})
    if rows:
        summary("### Dependabot pull requests\n\n| Pull request | State | Result |\n|---|---|---|\n" + "\n".join(rows) + "\n")
    log(f"{len(out)} to land of {len(pulls)}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--pr", type=int, default=0)
    p.add_argument("--out")
    a = ap.parse_args(argv)
    res = plan(GitHub(), a.pr or None)
    text = json.dumps(res)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
