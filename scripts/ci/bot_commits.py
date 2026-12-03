"""No commit authored or committed by a bot lands on dev or main.

The repository's contributors are people (today: kaizensx). Dependabot's updates land as kaizensx's commits
(dependabot-land.yml), and every branch the automation pushes is committed as kaizensx (scripts/ci/as_owner.sh). This
check fails when a new commit's author or committer is a bot: dependabot, github-actions, or any `*[bot]` account.
The one exception is GitHub's own web-flow committer (GitHub <noreply@github.com>) on a squash or merge made on
github.com, when the author is kaizensx.

    bot_commits.py git RANGE               the commits in RANGE (git log), e.g. origin/dev..HEAD (scripts/premerge.sh)
    bot_commits.py api BASE HEAD           the commits HEAD adds to BASE, from the GitHub API (ci.yml: a pull
                                           request's base and head, or a push's before and after)
    bot_commits.py api - HEAD              one commit (a branch's first push)

Exit 1 when one is found, with each listed (and in the job summary).
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import GitHub, summary  # noqa: E402

OWNER_LOGIN = "kaizensx"
OWNER_EMAILS = {"186626266+kaizensx@users.noreply.github.com", "kaizensx@users.noreply.github.com"}
WEB_FLOW_EMAILS = {"noreply@github.com"}
BOT_NAMES = ("dependabot", "github-actions", "renovate")
BOT_EMAILS = {"action@github.com", "actions@github.com", "support@github.com"}


def is_bot(name: str = "", email: str = "", login: str = "", kind: str = "") -> bool:
    name, email, login = (name or "").lower(), (email or "").lower(), (login or "").lower()
    if kind == "Bot" or login.endswith("[bot]") or "[bot]" in email or name.endswith("[bot]"):
        return True
    if email in BOT_EMAILS:
        return True
    return any(b == name or b == login or re.search(rf"(^|\+){re.escape(b)}(\[bot\])?@", email) for b in BOT_NAMES)


def is_web_flow(name: str = "", email: str = "", login: str = "") -> bool:
    return (email or "").lower() in WEB_FLOW_EMAILS or (login or "").lower() == "web-flow"


def is_owner(email: str = "", login: str = "") -> bool:
    return (login or "").lower() == OWNER_LOGIN or (email or "").lower() in OWNER_EMAILS


def problems(commits: list[dict]) -> list[str]:
    """commits: {"sha", "subject", "author": {name, email, login, type}, "committer": {...}}. One line per bad commit."""
    bad = []
    for c in commits:
        a, m = c.get("author") or {}, c.get("committer") or {}
        why = []
        if is_bot(a.get("name", ""), a.get("email", ""), a.get("login", ""), a.get("type", "")):
            why.append(f"author {a.get('name')} <{a.get('email')}>")
        if is_web_flow(m.get("name", ""), m.get("email", ""), m.get("login", "")):
            if not is_owner(a.get("email", ""), a.get("login", "")):
                why.append(f"committer GitHub (web-flow) for author {a.get('name')} <{a.get('email')}>, not kaizensx")
        elif is_bot(m.get("name", ""), m.get("email", ""), m.get("login", ""), m.get("type", "")):
            why.append(f"committer {m.get('name')} <{m.get('email')}>")
        if why:
            bad.append(f"{str(c.get('sha', ''))[:10]} {str(c.get('subject', ''))[:80]}: " + "; ".join(why))
    return bad


def from_git(rng: str) -> list[dict]:
    out = subprocess.run(["git", "log", "--format=%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%s%x1e", rng],
                         capture_output=True, text=True, check=True).stdout
    res = []
    for rec in out.split("\x1e"):
        f = rec.strip("\n").split("\x1f")
        if len(f) == 6:
            res.append({"sha": f[0], "subject": f[5], "author": {"name": f[1], "email": f[2]},
                        "committer": {"name": f[3], "email": f[4]}})
    return res


def _api_commit(c: dict) -> dict:
    g = c.get("commit") or {}
    msg = (g.get("message") or "").splitlines()
    side = lambda k: {"name": (g.get(k) or {}).get("name", ""), "email": (g.get(k) or {}).get("email", ""),
                      "login": (c.get(k) or {}).get("login", ""), "type": (c.get(k) or {}).get("type", "")}
    return {"sha": c.get("sha", ""), "subject": msg[0] if msg else "", "author": side("author"),
            "committer": side("committer")}


def from_api(gh: GitHub, base: str, head: str) -> list[dict]:
    if not base or set(base) <= {"0", "-"}:
        return [_api_commit(gh.request("GET", gh.r(f"/commits/{head}")))]
    out = []
    for page in range(1, 11):          # 100 a page; a push of more than 1000 commits is checked in its first 1000
        cmp = gh.request("GET", gh.r(f"/compare/{base}...{head}?per_page=100&page={page}")) or {}
        chunk = cmp.get("commits") or []
        out += [_api_commit(c) for c in chunk]
        if len(chunk) < 100:
            break
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("git")
    g.add_argument("range")
    a_ = sub.add_parser("api")
    a_.add_argument("base")
    a_.add_argument("head")
    a = ap.parse_args(argv)
    commits = from_git(a.range) if a.cmd == "git" else from_api(GitHub(), a.base, a.head)
    bad = problems(commits)
    if not bad:
        print(f"{len(commits)} commits checked: no bot is an author or committer.")
        return 0
    for line in bad:
        print(f"::error::Bot commit: {line}")
    summary("### Bot commits\n\nOnly kaizensx commits land on dev and main (docs/WORKFLOW.md, *Only kaizensx commits*). "
            "Commit these again as kaizensx:\n\n" + "\n".join(f"- `{line}`" for line in bad) + "\n")
    return 1


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
