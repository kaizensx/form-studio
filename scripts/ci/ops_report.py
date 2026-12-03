"""Automated failure reports, kept out of public view.

Every report the automation makes about its own runs (the nightly tests, the release smoke test, broken links, the
mirror check, the compatibility watch, the upstream radar) goes to the private operations repository
(kaizensx/form-studio-ops) as an issue, written with the owner's token (FORM_OPS_TOKEN), and into the run's job
summary. It never goes to an issue on the public repository: when the token is missing, refused, or the operations
repository is not private, the report stays in the job summary and the step prints a ::warning::.

    ops_report.py report --title T --state fail --body-file F      open the issue, or comment on the open one
    ops_report.py report --title T --state pass [--body-file F]    close the open issue with that title, if any
    ops_report.py batch --file reports.json [--once]               one issue per {"title", "body"}: an open issue
                                                                   with the same title is left alone (with --once,
                                                                   any issue with that title, open or closed)

Environment: OPS_TOKEN (the FORM_OPS_TOKEN secret; may be empty), OPS_REPO (default kaizensx/form-studio-ops).
The step never fails because of the report: the workflow decides its own result.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import REPO, GitHub, log, run_url, summary  # noqa: E402

OPS_REPO = "kaizensx/form-studio-ops"
MAX_BODY = 60_000          # an issue body or comment holds 65 536 characters
MAX_SUMMARY = 200_000      # the job summary holds 1 MiB per step; several reports share it


def warn(text: str) -> None:
    print(f"::warning::{text}", flush=True)


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit] + "\n\n… (cut; the full text is in the run's job summary)"


class Ops:
    """The operations repository's issues, or None when it cannot be written: then everything stays in the summary."""

    def __init__(self, gh: GitHub):
        self.gh = gh

    @classmethod
    def open(cls, token: str | None = None, repo: str | None = None, gh: GitHub | None = None) -> "Ops | None":
        token = os.environ.get("OPS_TOKEN", "") if token is None else token
        repo = repo or os.environ.get("OPS_REPO") or OPS_REPO
        if repo == REPO or repo.lower() == "kaizensx/form-studio":
            warn(f"Reports never go to the public repository {repo}: this one stays in the job summary.")
            return None
        if gh is None and not token:
            warn("FORM_OPS_TOKEN is not set: the report is in this run's job summary only (docs/WORKFLOW.md).")
            return None
        gh = gh or GitHub(token=token, repo=repo)
        try:
            meta = gh.request("GET", f"/repos/{repo}")
        except Exception as e:  # noqa: BLE001  (a refused token, a network failure: the summary keeps the report)
            warn(f"FORM_OPS_TOKEN cannot read {repo} ({str(e)[:160]}): the report is in this run's job summary only.")
            return None
        if not (meta or {}).get("private"):
            warn(f"{repo} is not private: the report is in this run's job summary only.")
            return None
        return cls(gh)

    def find(self, title: str, state: str = "open") -> dict | None:
        """The newest issue with exactly this title (pull requests left out)."""
        if state == "open":
            items = self.gh.paginate(self.gh.r("/issues?state=open"), 1000)
        else:
            q = urllib.parse.quote(f'repo:{self.gh.repo} is:issue in:title "{title}"')
            items = (self.gh.request("GET", f"/search/issues?q={q}&per_page=100") or {}).get("items") or []
        hits = [i for i in items if not i.get("pull_request") and (i.get("title") or "").strip() == title.strip()]
        return max(hits, key=lambda i: i.get("number", 0)) if hits else None

    def fail(self, title: str, body: str) -> str:
        cur = self.find(title)
        body = clip(body, MAX_BODY)
        if cur:
            self.gh.request("POST", self.gh.r(f"/issues/{int(cur['number'])}/comments"), {"body": body})
            return f"commented on #{cur['number']}"
        new = self.gh.request("POST", self.gh.r("/issues"), {"title": title, "body": body}) or {}
        return f"opened #{new.get('number', '?')}"

    def passed(self, title: str, body: str) -> str:
        cur = self.find(title)
        if not cur:
            return "nothing open"
        n = int(cur["number"])
        self.gh.request("POST", self.gh.r(f"/issues/{n}/comments"), {"body": clip(body, MAX_BODY)})
        self.gh.request("PATCH", self.gh.r(f"/issues/{n}"), {"state": "closed", "state_reason": "completed"})
        return f"closed #{n}"

    def once(self, title: str, body: str, ever: bool) -> str:
        if self.find(title, "all" if ever else "open"):
            return "reported before" if ever else "already open"
        new = self.gh.request("POST", self.gh.r("/issues"), {"title": title, "body": clip(body, MAX_BODY)}) or {}
        return f"opened #{new.get('number', '?')}"


def _guard(fn, what: str) -> str:
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        warn(f"The operations issue could not be written ({str(e)[:160]}): {what} is in this run's job summary only.")
        return "not written"


def report(title: str, state: str, body: str, ops: Ops | None) -> str:
    link = f"[Run]({run_url()})"
    if state == "fail":
        text = f"{body.rstrip()}\n\n{link}" if body.strip() else f"Failed: {link}."
        summary(f"### {title}\n\n{clip(text, MAX_SUMMARY)}\n")
        result = _guard(lambda: ops.fail(title, text), "the report") if ops else "summary only"
    else:
        text = body.strip() or f"Passing again: {link}."
        summary(f"### {title}\n\nPassing. {link}\n")
        result = _guard(lambda: ops.passed(title, text), "the result") if ops else "summary only"
    log(f"{title}: {result}")
    return result


def batch(items: list[dict], ops: Ops | None, ever: bool) -> list[str]:
    out, used = [], 0
    for i in items:
        title, body = str(i.get("title") or "").strip(), str(i.get("body") or "")
        if not title:
            continue
        part = f"### {title}\n\n{clip(body, 20_000)}\n"
        if used + len(part) < MAX_SUMMARY:
            summary(part)
            used += len(part)
        result = _guard(lambda: ops.once(title, body, ever), "this report") if ops else "summary only"
        log(f"{title}: {result}")
        out.append(result)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("report")
    r.add_argument("--title", required=True)
    r.add_argument("--state", choices=("fail", "pass"), required=True)
    r.add_argument("--body-file")
    b = sub.add_parser("batch")
    b.add_argument("--file", required=True)
    b.add_argument("--once", action="store_true", help="skip a title reported before, open or closed")
    a = ap.parse_args(argv)
    if a.cmd == "report":
        body = Path(a.body_file).read_text(encoding="utf-8", errors="replace") if a.body_file else ""
        report(a.title, a.state, body, Ops.open())
    else:
        items = json.loads(Path(a.file).read_text(encoding="utf-8"))
        if items:
            batch(items if isinstance(items, list) else [], Ops.open(), a.once)
        else:
            log("nothing to report")
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
