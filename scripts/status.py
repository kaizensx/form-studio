"""Regenerate the branch ledger in docs/STATUS.md from git, so it never goes stale.

    python scripts/status.py                 # rewrite the part of docs/STATUS.md between the branch markers
    python scripts/status.py --print         # print the table only, change nothing
    python scripts/status.py --check         # exit 1 when docs/STATUS.md is not what this would write
    python scripts/status.py --base origin/dev --fetch

Run `git fetch origin --prune` first (or pass --fetch). Every remote branch is one row, in one of four states:

- **merged**: its tip is an ancestor of the base. The row names the first commit on the base's first-parent line
  that holds it (the merge) and that commit's date.
- **superseded**: not an ancestor, but merging it into the base would change nothing (`git merge-tree` gives the
  base's own tree): its work landed through another branch.
- **ahead**: merging it would change files. The row counts its commits the base lacks, how many of them have no
  patch-equivalent commit in the base (`git cherry`), and the files it would change.
- **conflicts**: it cannot be merged into the base without resolving conflicts; read it by hand.
- **separate**: no common ancestor (an orphan branch such as `ci-assets`); never merged.

For ahead and conflicting branches the row also says how many of the lines the branch adds stand verbatim in the
base's copy of the same file: a reworked branch whose work landed another way keeps most of them.

Only the text between the markers is rewritten; everything else in STATUS.md is written by people.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "docs" / "STATUS.md"
START = "<!-- branches:start (written by scripts/status.py; do not edit by hand) -->"
END = "<!-- branches:end -->"
SKIP = {"origin", "origin/HEAD"}


def git(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    # git show and git diff print binary files (PNG, ICNS) as raw bytes: decode them leniently, never crash on them
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", check=check)


def out(*args: str) -> str:
    return git(*args).stdout.strip()


def remote_branches(remote: str = "origin") -> list[str]:
    refs = out("for-each-ref", f"refs/remotes/{remote}", "--format=%(refname:short)").splitlines()
    return sorted(r for r in refs if r and r not in SKIP and not r.endswith("/HEAD"))


_FIRST: dict[str, list[str]] = {}


def first_parents(base: str) -> list[str]:
    """The base's first-parent line, newest first."""
    if base not in _FIRST:
        _FIRST[base] = out("rev-list", "--first-parent", base).splitlines()
    return _FIRST[base]


def merged_at(branch: str, base: str) -> tuple[str, str]:
    """The oldest commit on the base's first-parent line that holds the branch's tip (the tip itself when it was
    fast-forwarded or committed there)."""
    line = first_parents(base)
    tip = out("rev-parse", branch)
    if tip in set(line):
        sha = tip
    else:
        desc = set(out("rev-list", "--ancestry-path", f"{branch}..{base}").splitlines())
        sha = next((c for c in reversed(line) if c in desc), tip)
    return out("rev-parse", "--short", sha), out("log", "-1", "--format=%cs", sha)


def lines_kept(branch: str, base: str) -> tuple[int, int]:
    """Of the non-blank lines the branch adds since its merge base, how many stand verbatim in the base's copy of
    the same file. A judgement by content: a reworked branch that landed elsewhere keeps most of its lines."""
    mb = out("merge-base", base, branch)
    kept = total = 0
    for f in out("diff", "--name-only", "--diff-filter=AM", mb, branch).splitlines():
        have = {ln.strip() for ln in git("show", f"{base}:{f}", check=False).stdout.splitlines()}
        for ln in out("diff", "-U0", mb, branch, "--", f).splitlines():
            if ln.startswith("+") and not ln.startswith("+++") and ln[1:].strip():
                total += 1
                kept += ln[1:].strip() in have
    return kept, total


def audit(branch: str, base: str) -> dict:
    tip = out("rev-parse", "--short", branch)
    row = {
        "branch": branch,
        "tip": tip,
        "date": out("log", "-1", "--format=%cs", branch),
        "subject": out("log", "-1", "--format=%s", branch),
    }
    if git("merge-base", "--is-ancestor", branch, base, check=False).returncode == 0:
        sha, date = merged_at(branch, base)
        return {**row, "state": "merged", "at": sha, "on": date}
    if not git("merge-base", base, branch, check=False).stdout.strip():
        return {**row, "state": "separate", "ahead": out("rev-list", "--count", branch)}
    ahead = out("rev-list", "--count", "--no-merges", f"{base}..{branch}")
    row["kept"] = lines_kept(branch, base)
    unique = sum(1 for ln in out("cherry", base, branch).splitlines() if ln.startswith("+"))
    mt = git("merge-tree", "--write-tree", "--name-only", base, branch, check=False)
    if mt.returncode == 1:
        files = [f for f in mt.stdout.splitlines()[1:] if f and not f.startswith(("Auto-merging", "CONFLICT"))]
        return {**row, "state": "conflicts", "ahead": ahead, "unique": unique, "files": files}
    if mt.returncode != 0:
        return {**row, "state": "unknown", "ahead": ahead, "unique": unique, "files": [mt.stderr.strip()[:200]]}
    tree = mt.stdout.splitlines()[0]
    files = out("diff", "--name-only", base, tree).splitlines()
    if not files:
        return {**row, "state": "superseded", "ahead": ahead, "unique": unique}
    return {**row, "state": "ahead", "ahead": ahead, "unique": unique, "files": files}


def table(rows: list[dict], base: str) -> str:
    head = out("rev-parse", "--short", base)
    lines = [
        f"Base `{base}` at `{head}` ({out('log', '-1', '--format=%cs', base)}). "
        f"{sum(r['state'] == 'merged' for r in rows)} merged, "
        f"{sum(r['state'] == 'superseded' for r in rows)} superseded, "
        f"{sum(r['state'] in ('ahead', 'conflicts', 'unknown') for r in rows)} to read by hand, "
        f"{sum(r['state'] == 'separate' for r in rows)} with a separate history.",
        "",
        "| Branch | State | Tip | Detail |",
        "|---|---|---|---|",
    ]
    for r in rows:
        name = r["branch"].split("/", 1)[1]
        if r["state"] == "merged":
            detail = f"merged into {base.split('/')[-1]} at `{r['at']}` on {r['on']}"
        elif r["state"] == "separate":
            detail = f"its own history ({r['ahead']} commits, no common ancestor with the base): not meant to merge"
        elif r["state"] == "superseded":
            detail = (
                f"{r['ahead']} commits not in the base ({r['unique']} without a patch twin); "
                "merging changes nothing: the work is in the base"
            )
        else:
            files = r.get("files", [])
            shown = ", ".join(f"`{f}`" for f in files[:6]) + (f" and {len(files) - 6} more" if len(files) > 6 else "")
            word = "would conflict in" if r["state"] == "conflicts" else "would change"
            k, t = r["kept"]
            detail = (
                f"**{r['ahead']} commits not in the base ({r['unique']} without a patch twin); {word} {shown}; "
                f"{k} of {t} added lines stand in the base**"
            )
        subject = r["subject"].replace("|", "/").replace("`", "'")
        subject = subject if len(subject) <= 70 else subject[:67] + "..."
        lines.append(f"| `{name}` | {r['state']} | `{r['tip']}` {r['date']} `{subject}` | {detail} |")
    return "\n".join(lines)


def render(base: str) -> str:
    return table([audit(b, base) for b in remote_branches()], base)


def replace(text: str, block: str) -> str:
    if START not in text or END not in text:
        raise SystemExit(f"{STATUS} has no branch markers ({START} ... {END})")
    pre, rest = text.split(START, 1)
    _, post = rest.split(END, 1)
    return f"{pre}{START}\n{block}\n{END}{post}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="origin/dev")
    ap.add_argument("--fetch", action="store_true", help="git fetch origin --prune first")
    ap.add_argument("--print", action="store_true", help="print the table, change nothing")
    ap.add_argument("--check", action="store_true", help="exit 1 when STATUS.md is stale")
    a = ap.parse_args(argv)
    if a.fetch:
        git("fetch", "origin", "--prune")
    block = render(a.base)
    if a.print:
        print(block)
        return 0
    text = STATUS.read_text(encoding="utf-8")
    new = replace(text, block)
    if a.check:
        if new != text:
            print("docs/STATUS.md is stale: run python scripts/status.py", file=sys.stderr)
            return 1
        return 0
    STATUS.write_text(new, encoding="utf-8")
    print(f"wrote {STATUS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
