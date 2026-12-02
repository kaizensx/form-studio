"""Propose the next release's version by the rules in docs/RELEASING.md. It proposes; it never tags or publishes.

    python scripts/ci/next_version.py [--kind auto|stable|patch] [--releases releases.json] [--json]

Inputs: the version dev carries (form/__init__.py, plain X.Y.Z: the release it leads to), the release tags
(`git tag -l 'v*'`), the published releases when given (`gh api repos/kaizensx/form-studio/releases > releases.json`;
without them every tag counts as published), the CHANGELOG's `## Unreleased` section and the commit subjects since
the latest release.

There is one release line: releases are `vX.Y.Z`, from main. There are no previews and no dev builds. The rules
(docs/RELEASING.md, *Version numbers*):

- **Release** (`stable`) `vX.Y.0`: the version dev carries, when it is not released yet.
- **Patch** `vX.Y.(Z+1)` of the latest release: fixes only, so it is "not ready" when the Unreleased notes add
  features (an `### Added` or `### New` section).
- **Major**: when the Unreleased notes have a `### Breaking` section, or a commit subject says `BREAKING`, something
  stops working the old way and the next minor version becomes the next major (X+1.0.0); dev's version must be moved
  first, and the proposal says so.
- `auto` picks the release of the version dev carries when that is newer than the latest release, else a patch.

Exit code 0 when the proposal is ready to cut, 3 when it is not (the reasons are printed), 1 on an error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-(preview|dev)\.(\d+))?$")   # old suffixed tags are read, never proposed
NOT_READY = 3


def parse(tag: str) -> tuple | None:
    m = TAG.match(tag or "")
    if not m:
        return None
    return int(m[1]), int(m[2]), int(m[3]), m[4] or "", int(m[5] or 0)


def dev_version(text: str) -> tuple[int, int, int]:
    m = re.search(r'__version__ = "(\d+)\.(\d+)\.(\d+)(?:-[^"]*)?"', text)
    if not m:
        raise ValueError("form/__init__.py has no X.Y.Z version")
    return int(m[1]), int(m[2]), int(m[3])


def unreleased(changelog: str) -> str:
    m = re.search(r"^##\s+Unreleased\s*$", changelog, re.M)
    if not m:
        return ""
    rest = changelog[m.end():]
    n = re.search(r"^##\s", rest, re.M)
    return rest[: n.start() if n else len(rest)]


def has_section(body: str, *names: str) -> bool:
    return any(re.search(rf"^###\s+{re.escape(n)}\b", body, re.M | re.I) for n in names)


def _date(s: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def propose(kind: str, dev: tuple[int, int, int], tags: list[str], releases: list[dict] | None, changelog: str,
            subjects: list[str], now: dt.datetime | None = None) -> dict:
    """The proposal: {"kind", "version", "tag", "ready", "reasons", "notes"}."""
    now = now or dt.datetime.now(dt.timezone.utc)
    published = {}                                        # tag -> published_at (None when only the tag is known)
    if releases is None:
        published = {t: None for t in tags}
    else:
        for r in releases:
            if not r.get("draft") and r.get("published_at"):
                published[r.get("tag_name", "")] = _date(r["published_at"])
    pv = {t: parse(t) for t in set(tags) | set(published)}
    pv = {t: v for t, v in pv.items() if v and v[3] != "dev"}
    stables = sorted((v[:3], t) for t, v in pv.items() if not v[3] and t in published)
    latest = stables[-1][0] if stables else (0, 0, 0)
    body = unreleased(changelog)
    breaking = has_section(body, "Breaking") or any("BREAKING" in s for s in subjects)
    reasons, notes = [], []
    base = dev
    if breaking and dev[0] == latest[0] and kind != "patch":
        base = (latest[0] + 1, 0, 0)
        notes.append(f"Breaking changes since {'.'.join(map(str, latest))}: the next version is a major one. Set dev "
                     f"to {'.'.join(map(str, base))} first (form/__init__.py and pyproject.toml).")
        reasons.append("dev's version must become the next major version first")

    v = ".".join(map(str, base))
    if kind == "auto":
        kind = "stable" if base > latest and f"v{v}" not in published else "patch"
        notes.append("auto: " + (f"the release of {v}, the version dev carries" if kind == "stable"
                                 else "a patch of the latest release (dev carries a released version)"))

    if kind == "stable":
        tag, version = f"v{v}", v
        if tag in published:
            reasons.append(f"{tag} is already released; dev should carry the next version")
    elif kind == "patch":
        if latest == (0, 0, 0):
            raise ValueError("no stable release to patch")
        version = f"{latest[0]}.{latest[1]}.{latest[2] + 1}"
        tag = f"v{version}"
        if has_section(body, "Added", "New"):
            reasons.append("the Unreleased notes add features; a patch carries fixes only (set dev to the next minor version)")
        if not has_section(body, "Fixed"):
            reasons.append("the Unreleased notes have no ### Fixed section")
    else:
        raise ValueError(f"unknown kind {kind!r}")
    if not body.strip():
        reasons.append("CHANGELOG.md has no ## Unreleased notes")
    return {"kind": kind, "version": version, "tag": tag, "ready": not reasons, "reasons": reasons, "notes": notes,
            "latest_stable": ".".join(map(str, latest)) if stables else ""}


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--kind", default="auto", choices=["auto", "stable", "patch"])
    ap.add_argument("--releases", help="the releases as JSON (gh api repos/OWNER/REPO/releases)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    tags = _git("tag", "-l", "v*").split()
    releases = json.loads(Path(a.releases).read_text(encoding="utf-8")) if a.releases else None
    stable = sorted((parse(t)[:3], t) for t in tags if parse(t) and not parse(t)[3])
    since = stable[-1][1] if stable else ""
    subjects = _git("log", "--format=%s", f"{since}..HEAD" if since else "HEAD").splitlines()
    try:
        p = propose(a.kind, dev_version((ROOT / "form" / "__init__.py").read_text(encoding="utf-8")), tags, releases,
                    (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), subjects)
    except ValueError as e:
        print(f"next_version: {e}", file=sys.stderr)
        return 1
    if a.json:
        print(json.dumps(p, indent=1))
    else:
        print(f"{p['kind']}: {p['tag']} ({'ready' if p['ready'] else 'not ready'})")
        for r in p["reasons"]:
            print(f"  not ready: {r}")
        for n in p["notes"]:
            print(f"  note: {n}")
    return 0 if p["ready"] else NOT_READY


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
