"""Publish the modules index: which modules tag serves which Form Studio versions, with the SHA-256 of each tag's lock.

    python scripts/modules/publish_index.py                          show the index it would publish (nothing is sent)
    python scripts/modules/publish_index.py --yes                    commit it to the mirror repo's `index` branch
    python scripts/modules/publish_index.py --app modules-1.2.0='>=1.3.0' --yes     a new tag with its range

The index is index.json on the `index` branch of the mirror repository (form/modules/lockindex.py index_url()), one
commit per change, so its URL never changes and every earlier index stays in the branch's history. Releases are
never touched. It is read by every Form Studio since the smart setup (lockindex.check), so it is add-only:

  * a published entry keeps its tag, app range and SHA-256 (lockindex.add_only refuses anything else);
  * a new modules tag is appended with the range it serves: --app TAG=RANGE, or, for the tag the lock in this
    checkout names, ">=" this checkout's version without its -dev (the release the lock ships with);
  * new fields may be added; readers ignore the fields they do not know.

Each entry's SHA-256 and size are those of the lock.json published on that tag, downloaded here and checked against
the tag it names inside. publish_mirror.py runs this after it publishes a new tag.
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from form import __version__  # noqa: E402
from form.modules import lock, lockindex, mirror  # noqa: E402

# The ranges of the tags published before the index existed, from what each Form Studio actually ships:
# 1.0.0 and 1.1.0 ship no module lock at all (they install programs their own way); modules-1.0.0 was the lock of
# 1.2.0 development builds only until modules-1.1.0 replaced it, before any of them could read an index.
KNOWN = {
    "modules-1.0.0": ("<0", "serves no app version: no release ships it (only 1.2.0 development builds before "
                            "modules-1.1.0, which have no index reader)"),
    "modules-1.1.0": (">=1.2.0", "the lock 1.2.0 ships (dev builds 1.2.0-dev and later)"),
    "modules-1.1.2": (">=1.0.0", "supersedes modules-1.1.1, whose OpenSCAD 2026.11.30 source archive is an older "
                                 "commit's (21780e09): this tag carries the source of the commit its builds report "
                                 "(edbc49b3); every other file is the same"),
}


def gh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", check=check)


def tags(repo: str) -> list[dict]:
    out = json.loads(gh("api", f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp").stdout or "[]")
    rel = [r for page in out for r in (page if isinstance(page, list) else [page])]
    return [r for r in rel if str(r.get("tag_name", "")).startswith("modules-") and not r.get("draft")
            and r.get("tag_name") != "modules-index"]


def lock_bytes(repo: str, tag: str) -> bytes:
    r = subprocess.run(["gh", "release", "download", tag, "--repo", repo, "--pattern", "lock.json", "--output", "-"],
                       capture_output=True, check=True)
    return r.stdout


def current(repo: str, branch: str) -> tuple[dict | None, str | None]:
    r = gh("api", f"repos/{repo}/contents/{lockindex.INDEX_FILE}?ref={branch}", check=False)
    if r.returncode != 0:
        return None, None
    d = json.loads(r.stdout)
    return json.loads(base64.b64decode(d["content"])), d["sha"]


def default_range(tag: str) -> str | None:
    if tag in KNOWN:
        return KNOWN[tag][0]
    try:
        shipped = json.loads(Path(lock.LOCK_FILE).read_text(encoding="utf-8")).get("tag")
    except (OSError, ValueError):
        shipped = None
    return ">=" + __version__.split("-", 1)[0] if tag == shipped else None


def build(repo: str, old: dict | None, ranges: dict[str, str], releases: list[dict], fetch) -> tuple[dict, list[str]]:
    """The new index (old entries kept as published, new tags appended) and what is wrong with it."""
    have = {e.get("tag") for e in (old or {}).get("locks", [])}
    add, bad = [], []
    for r in releases:
        t = r["tag_name"]
        if t in have:
            continue
        spec = ranges.get(t) or default_range(t)
        if not spec:
            bad.append(f"{t}: which app versions does it serve? pass --app {t}='>=X.Y.Z'")
            continue
        raw = fetch(t)
        try:
            inside = json.loads(raw).get("tag")
        except ValueError:
            inside = None
        if inside != t:
            bad.append(f"{t}: its lock.json names {inside!r}, not {t}")
            continue
        note = KNOWN.get(t, ("", ""))[1]
        add.append(lockindex.entry(t, spec, raw, r.get("published_at") or r.get("created_at") or "",
                                   mirror.MIRROR_BASE.replace(mirror.MIRROR_REPO, repo).format(tag=t) + "lock.json",
                                   note=note))
    new = lockindex.merge(old, add, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    return new, bad + lockindex.problems(new) + lockindex.add_only(old, new)


def push(repo: str, branch: str, body: bytes, sha: str | None, message: str) -> None:
    if gh("api", f"repos/{repo}/branches/{branch}", check=False).returncode != 0:
        head = json.loads(gh("api", f"repos/{repo}").stdout)["default_branch"]
        start = json.loads(gh("api", f"repos/{repo}/git/ref/heads/{head}").stdout)["object"]["sha"]
        gh("api", f"repos/{repo}/git/refs", "-X", "POST", "-f", f"ref=refs/heads/{branch}", "-f", f"sha={start}")
        print(f"created the branch {branch} on {repo}")
    args = ["api", f"repos/{repo}/contents/{lockindex.INDEX_FILE}", "-X", "PUT", "-f", f"message={message}",
            "-f", f"branch={branch}", "-f", "content=" + base64.b64encode(body).decode()]
    if sha:
        args += ["-f", f"sha={sha}"]
    gh(*args)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=mirror.MIRROR_REPO)
    ap.add_argument("--branch", default=lockindex.INDEX_BRANCH)
    ap.add_argument("--app", action="append", default=[], metavar="TAG=RANGE",
                    help="the app versions a new tag serves, e.g. modules-1.2.0='>=1.3.0'")
    ap.add_argument("--out", help="also write the index here")
    ap.add_argument("--yes", action="store_true", help="really commit it; without it nothing is sent")
    a = ap.parse_args(argv)
    ranges = dict(x.split("=", 1) for x in a.app if "=" in x)
    old, sha = current(a.repo, a.branch)
    new, bad = build(a.repo, old, ranges, tags(a.repo), lambda t: lock_bytes(a.repo, t))
    body = (json.dumps(new, indent=1) + "\n").encode()
    print(body.decode())
    if a.out:
        Path(a.out).write_bytes(body)
    if bad:
        print("refused:\n  " + "\n  ".join(bad))
        return 1
    if old is not None and old.get("locks") == new["locks"]:
        print(f"{a.repo}@{a.branch}/{lockindex.INDEX_FILE} already lists every tag; nothing to publish")
        return 0
    added = [e["tag"] for e in new["locks"] if e["tag"] not in {x.get("tag") for x in (old or {}).get("locks", [])}]
    if not a.yes:
        print(f"dry run: would commit {lockindex.INDEX_FILE} ({', '.join(added)} added) to {a.repo}@{a.branch} "
              "(pass --yes)")
        return 0
    push(a.repo, a.branch, body, sha, "Modules index: " + ", ".join(added))
    print(f"published https://raw.githubusercontent.com/{a.repo}/{a.branch}/{lockindex.INDEX_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
