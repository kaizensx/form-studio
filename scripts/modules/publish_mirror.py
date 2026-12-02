"""Publish the module mirror: upload a staged, checked mirror as the release assets of one tag on the mirror repo.

    python scripts/modules/publish_mirror.py                    show what would be uploaded (nothing is sent)
    python scripts/modules/publish_mirror.py --yes              upload with `gh release upload`
    python scripts/modules/publish_mirror.py --create --yes     first create the mirror repo (public), then upload
    python scripts/modules/publish_mirror.py --yes --app '>=1.3.0'   the app versions the new tag serves, for the index

The owner runs this; nothing else does. It refuses to publish unless every asset the lock lists is in the staging
folder with its pinned size and SHA-256 (build_mirror.py --download all makes that folder). A split file is uploaded
as its parts; the whole file is not an asset. An asset already on the
release with the same name is left alone when its size matches and refused when it differs: a published file never
changes under the same tag. A new module version is a new tag and a new lock.

The mirror is append-only: a release or an asset on it is never deleted, replaced or edited, so every lock any Form
Studio release ships keeps resolving for as long as people run that release (docs/RELEASING.md). gh() refuses
`release delete`, `release delete-asset`, `release edit`, `repo delete` and `upload --clobber` whatever calls it, and
`scripts/compat/watch.py mirror-tags` checks in CI that every released lock's assets are still there.

The mirror is a separate repository (form/modules/mirror.py MIRROR_REPO) so its releases never reach the main repo's
release list or its release announcements.

After a tag is published, the modules index (index.json on the mirror's `index` branch) gains an entry for it with
the app versions it serves (--app, else ">=" this checkout's version without -dev) and its lock's SHA-256
(scripts/modules/publish_index.py); without it no app would take the new tag as a module update.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from form.modules import lock, mirror  # noqa: E402

BATCH = 20
README = """# Form Studio modules

The pinned files Form Studio installs its optional modules from: Python wheels, the module installer and Python
builds for each platform; the programs Form Studio drives (slicers, Blender, FreeCAD, OpenSCAD, KiCad, Freerouting)
as their official release files at the version Form Studio was tested with, with the Java runtime and the unpacking
tool they need; and the data modules (the example library, the learned-reconstruction weights). Every file comes with
its licence, every copyleft component with the exact source archive of the same version, and every data module with
its attribution.

Each release tag matches one lock file shipped with Form Studio (`form/modules/lock.json`), which lists every file
here with its size and SHA-256. Form Studio checks both before it uses a file. A file larger than one release asset
may be is carried as `.partN` files; Form Studio joins them and checks the whole file as well as each part.

Releases here are never deleted and their files never change, so every Form Studio release keeps finding the files
its lock names. The `compat` branch holds the compatibility list (`compat.json`) Form Studio and its website read;
the `index` branch holds the modules index (`index.json`): which tag serves which Form Studio versions.

The learned-reconstruction weights are licensed CC BY-NC 4.0: non-commercial use only. Their licence and attribution
are beside them (`LICENCE-CAD-Recode-CC-BY-NC-4.0.txt`, `ATTRIBUTION-CAD-Recode-*.md`).

Every file keeps its own licence; see the `LICENCE-*.txt` and `SOURCE-*` assets of each release and
[THIRD_PARTY_NOTICES.md](https://github.com/kaizensx/form-studio/blob/main/THIRD_PARTY_NOTICES.md).
"""


class AppendOnly(RuntimeError):
    pass


def refuse_destructive(args: tuple[str, ...]) -> None:
    """The mirror is append-only: nothing here may delete, replace or edit what is published."""
    a = [x.lower() for x in args]
    if "--clobber" in a or (a[:1] == ["repo"] and "delete" in a[:2]) or \
            (a[:1] == ["release"] and len(a) > 1 and a[1] in ("delete", "delete-asset", "edit")) or \
            (a[:1] == ["api"] and any(x in ("delete", "-xdelete", "--method=delete") for x in a)) or \
            (a[:1] == ["api"] and "-x" in a and a[a.index("-x") + 1:a.index("-x") + 2] in (["delete"], ["patch"])):
        raise AppendOnly(f"refused: `gh {' '.join(args)}` would delete or replace something on the mirror, which is "
                         "append-only (a new version is a new tag).")


def gh(*args: str, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess:
    refuse_destructive(args)
    return subprocess.run(["gh", *args], check=check, capture_output=capture, text=True, encoding="utf-8", errors="replace")


def staged_ok(staging: Path, lk: dict) -> list[str]:
    return [f["name"] for f in lock.assets(lk) if not mirror.verified(staging / f["name"], f)]


def create_repo(repo: str, dry: bool) -> None:
    print(f"create {repo} (public) with a README and the licence files")
    if dry:
        return
    if gh("repo", "view", repo, check=False).returncode == 0:
        print(f"  {repo} exists already; left as it is")
        return
    with tempfile.TemporaryDirectory() as d:
        w = Path(d)
        (w / "README.md").write_text(README, encoding="utf-8")
        for name in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            (w / name).write_bytes((ROOT / name).read_bytes())
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=w, check=True)
        subprocess.run(["git", "add", "."], cwd=w, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "Form Studio modules mirror"], cwd=w, check=True)
        gh("repo", "create", repo, "--public", "--description", "Pinned files for Form Studio's optional modules",
           "--source", str(w), "--push", capture=False)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--staging", default=str(ROOT / ".dev" / "modules-mirror"))
    ap.add_argument("--lock", default=str(lock.LOCK_FILE))
    ap.add_argument("--repo", default=mirror.MIRROR_REPO)
    ap.add_argument("--create", action="store_true", help="create the mirror repo first (gh repo create --public)")
    ap.add_argument("--app", default="", help="the app versions this tag serves in the modules index, e.g. '>=1.3.0'")
    ap.add_argument("--yes", action="store_true", help="really upload; without it nothing is sent")
    a = ap.parse_args(argv)
    staging = Path(a.staging).expanduser().resolve()
    lk = json.loads(Path(a.lock).read_text(encoding="utf-8"))
    bad = lock.validate(lk)
    if bad:
        print("The lock is not valid:\n  " + "\n  ".join(bad))
        return 2
    tag = lk["tag"]
    expected = mirror.MIRROR_BASE.format(tag=tag)
    wrong = [f["name"] for f in lock.assets(lk) if not f["url"].startswith(expected)]
    if wrong:
        print(f"{len(wrong)} files in the lock point somewhere other than {expected}; rebuild the lock.")
        return 2
    if lk.get("sources_pending"):
        print("Copyleft components without their source in the mirror; add them (build_mirror.py SOURCES) first:")
        for k, why in lk["sources_pending"].items():
            print(f"  {k}: {why}")
        return 1
    missing = staged_ok(staging, lk)
    if missing:
        print(f"{len(missing)} files are not staged with their pinned hash (run build_mirror.py --download all):")
        for n in missing[:20]:
            print("  " + n)
        return 1
    total = sum(f["size"] for f in lock.assets(lk))
    print(f"{len(lock.assets(lk))} assets, {total / 1e9:.2f} GB, all hashes match; release {tag} on {a.repo}")
    dry = not a.yes
    if dry:
        print("dry run: nothing is created or uploaded (pass --yes)")
    if a.create:
        create_repo(a.repo, dry)
    if dry:
        return 0
    if gh("release", "view", tag, "--repo", a.repo, check=False).returncode != 0:
        gh("release", "create", tag, "--repo", a.repo, "--title", tag, "--notes",
           f"Pinned module files for Form Studio (lock {tag}). Every file is listed with its SHA-256 in lock.json.",
           capture=False)
    have = {x["name"]: x["size"] for x in json.loads(gh("release", "view", tag, "--repo", a.repo, "--json", "assets").stdout)["assets"]}
    todo = []
    for f in lock.assets(lk) + [{"name": "lock.json", "size": (staging / "lock.json").stat().st_size}]:
        if f["name"] in have:
            if have[f["name"]] != f["size"]:
                print(f"{f['name']} is on the release with another size; refused. A tag's files never change.")
                return 1
            continue
        todo.append(str(staging / f["name"]))
    for i in range(0, len(todo), BATCH):
        gh("release", "upload", tag, "--repo", a.repo, *todo[i:i + BATCH], capture=False)
        print(f"uploaded {min(i + BATCH, len(todo))} of {len(todo)}")
    print(f"published: {expected}")
    return update_index(a.repo, tag, a.app)


def update_index(repo: str, tag: str, app: str = "") -> int:
    """Add the tag just published to the modules index (add-only; an entry already there stays as it is)."""
    import publish_index
    return publish_index.main(["--repo", repo, "--yes", *(["--app", f"{tag}={app}"] if app else [])])


if __name__ == "__main__":
    sys.exit(main())
