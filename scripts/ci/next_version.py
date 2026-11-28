"""Propose the next release's version by the rules in docs/RELEASING.md. It proposes; it never tags or publishes.

    python scripts/ci/next_version.py [--kind auto|preview|stable|patch] [--releases releases.json] [--json]

Inputs: the version dev carries (form/__init__.py, X.Y.0-dev), the release tags (`git tag -l 'v*'`), the published
releases when given (`gh api repos/kaizensx/form-studio/releases > releases.json`; without them every tag counts as
published), the CHANGELOG's `## Unreleased` section and the commit subjects since the latest stable tag.

The rules (docs/RELEASING.md, *Version numbers* and *Three kinds of release*):

- **Preview** `vX.Y.0-preview.N` of the version dev carries. N is one more than the highest preview of X.Y.0 that was
  *published*: a number is spent only when its release is published, so a tag whose build never became a release is
  moved, not skipped. At most one preview a week: a newer one is "not ready" until 7 days after the last.
- **Stable** `vX.Y.0`: only after a preview of X.Y.0 has been out for at least 3 days.
- **Patch** `vX.Y.(Z+1)` of the latest stable release: fixes only, so it is "not ready" when the Unreleased notes add
  features (an `### Added` or `### New` section).
- **Major**: when the Unreleased notes have a `### Breaking` section, or a commit subject says `BREAKING`, something
  stops working the old way and the next minor version becomes the next major (X+1.0.0); dev's version must be moved
  first, and the proposal says so.
- `auto` picks stable when a preview of the version dev carries has run its 3 days, else a preview.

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
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:-(preview|dev)\.(\d+))?$")
PREVIEW_EVERY_DAYS = 7
PREVIEW_SOAK_DAYS = 3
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
                     f"to {'.'.join(map(str, base))}-dev first (form/__init__.py and pyproject.toml).")
        reasons.append("dev's version must become the next major version first")

    def previews_of(b):
        return sorted((v[4], t) for t, v in pv.items() if v[:3] == b and v[3] == "preview")

    def published_previews_of(b):
        return [(n, t) for n, t in previews_of(b) if t in published]

    if kind == "auto":
        pp = published_previews_of(base)
        first = min((published[t] for _, t in pp if published[t]), default=None)
        soaked = bool(pp) and (first is None or (now - first).days >= PREVIEW_SOAK_DAYS)
        kind = "stable" if soaked and f"v{'.'.join(map(str, base))}" not in published else "preview"
        notes.append(f"auto: {kind} ({'a preview has run its ' + str(PREVIEW_SOAK_DAYS) + ' days' if kind == 'stable' else 'no preview of this version has run its ' + str(PREVIEW_SOAK_DAYS) + ' days yet'})")

    v = ".".join(map(str, base))
    if kind == "preview":
        pp = published_previews_of(base)
        n = (pp[-1][0] if pp else 0) + 1
        tag = f"v{v}-preview.{n}"
        if tag in pv and tag not in published:
            notes.append(f"{tag} is tagged but was never published: move that tag to the fixed commit, keep the number")
        last = max((d for t, d in published.items() if d and pv.get(t) and pv[t][3] == "preview"), default=None)
        if last and (now - last).days < PREVIEW_EVERY_DAYS:
            reasons.append(f"the last preview was published {last.date()}; previews come at most once a week "
                           f"(next from {(last + dt.timedelta(days=PREVIEW_EVERY_DAYS)).date()})")
        if f"v{v}" in published:
            reasons.append(f"v{v} is already released; dev should carry the next version")
        version = f"{v}-preview.{n}"
    elif kind == "stable":
        tag, version = f"v{v}", v
        pp = published_previews_of(base)
        if not pp:
            reasons.append(f"no preview of {v} has been published (every minor version is a preview first)")
        else:
            first = min((published[t] for _, t in pp if published[t]), default=None)
            if first and (now - first).days < PREVIEW_SOAK_DAYS:
                reasons.append(f"the first preview of {v} was published {first.date()}; it runs at least "
                               f"{PREVIEW_SOAK_DAYS} days before the stable release")
        if tag in published:
            reasons.append(f"{tag} is already released")
    elif kind == "patch":
        if latest == (0, 0, 0):
            raise ValueError("no stable release to patch")
        version = f"{latest[0]}.{latest[1]}.{latest[2] + 1}"
        tag = f"v{version}"
        if has_section(body, "Added", "New"):
            reasons.append("the Unreleased notes add features; a patch carries fixes only (cut a preview instead)")
        if not has_section(body, "Fixed"):
            reasons.append("the Unreleased notes have no ### Fixed section")
    else:
        raise ValueError(f"unknown kind {kind!r}")
    if not body.strip():
        reasons.append("CHANGELOG.md has no ## Unreleased notes")
    return {"kind": kind, "version": version, "tag": tag, "ready": not reasons, "reasons": reasons, "notes": notes,
            "latest_stable": ".".join(map(str, latest)) if stables else ""}


def _git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--kind", default="auto", choices=["auto", "preview", "stable", "patch"])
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
    sys.exit(main())
