"""Complete source archives: a program's source with its git submodules in it.

GitHub's archive of a tag or commit (github.com/<repo>/archive/<ref>.tar.gz) leaves every git submodule out: the
folders are there and empty. For a program whose build takes code from submodules (OpenSCAD: manifold, Clipper2,
OpenCSG, mimalloc; SuperSlicer: ArcWelderLib, its profiles) that archive is not the corresponding source the GPL asks
for. Next to it the mirror keeps a complete one, `<name>-complete.tar.gz`, made here:

- `submodules_at(repo, ref)` reads `.gitmodules` at that ref (none: the plain archive is complete);
- `build(repo, ref, dest)` clones the ref with every submodule at the commit it pins, recursively, and writes every
  tracked file (`git ls-files --recurse-submodules`) into one tar under `<name>-<commit>/`, the layout of GitHub's
  archive, in a fixed order with fixed owners and the commit's time, gzip with no name or time in its header: the
  same ref gives the same bytes, so its SHA-256 can be pinned in tools.json like any other file.

`scripts/modules/build_mirror.py` stages one for every source whose ref has submodules, and
`scripts/compat/watch.py bump` names one for the new version when it moves a program.

    python scripts/modules/complete_source.py openscad/openscad edbc49b3e4... out/SOURCE-...-complete.tar.gz
"""
from __future__ import annotations

import gzip
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GITHUB_ARCHIVE = re.compile(r"^https://github\.com/([^/]+)/([^/]+)/archive/(?:refs/tags/)?(.+?)\.(tar\.gz|zip)$")
UA = {"User-Agent": "form-studio-modules"}
GIT_BASE = "https://github.com/"                # tests point it at local repositories


def github_ref(url: str) -> tuple[str, str] | None:
    """(owner/repo, ref) of a github.com archive URL, else None (a release tarball, another host)."""
    m = GITHUB_ARCHIVE.match(url or "")
    return (f"{m.group(1)}/{m.group(2)}", m.group(3)) if m else None


def _fetch_text(url: str) -> str | None:
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:            # noqa: S310 (raw.githubusercontent.com)
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def submodules_at(repo: str, ref: str, fetch=None) -> list[str]:
    """The submodule paths `.gitmodules` declares at `ref` ([] when the file is not there)."""
    fetch = fetch or _fetch_text
    text = fetch(f"https://raw.githubusercontent.com/{repo}/{urllib.parse.quote(ref, safe='')}/.gitmodules")
    if not text:
        return []
    return [m.group(1).strip() for m in re.finditer(r"^\s*path\s*=\s*(.+?)\s*$", text, re.M)]


def complete_name(name: str) -> str:
    """SOURCE-x-1.0.tar.gz -> SOURCE-x-1.0-complete.tar.gz (the plain archive keeps its name)."""
    for ext in (".tar.gz", ".tar.xz", ".tgz", ".zip"):
        if name.endswith(ext):
            stem = name[: -len(ext)]
            return f"{stem}-complete.tar.gz"
    return f"{name}-complete.tar.gz"


def _git(args: list[str], cwd: Path, run) -> str:
    r = run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"})
    if r.returncode:
        raise SystemExit(f"git {' '.join(args)}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout


def checkout(repo: str, ref: str, work: Path, run=subprocess.run) -> str:
    """Clone `repo` at `ref` with every submodule at its pinned commit, recursively. Returns the full commit."""
    work.mkdir(parents=True, exist_ok=True)
    _git(["init", "-q"], work, run)
    _git(["remote", "add", "origin", f"{GIT_BASE}{repo}.git"], work, run)
    _git(["fetch", "-q", "--depth", "1", "origin", ref], work, run)
    _git(["checkout", "-q", "FETCH_HEAD"], work, run)
    _git(["submodule", "update", "--init", "--recursive", "--depth", "1", "-q"], work, run)
    return _git(["rev-parse", "HEAD"], work, run).strip()


def write_tar(root: Path, files: list[str], prefix: str, mtime: int, dest: Path) -> None:
    """Every file under `prefix/`, sorted, owners 0, the commit's time; gzip with no name and time 0."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        dirs: set[str] = set()
        for rel in sorted(set(files)):
            parts = rel.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                d = "/".join(parts[:i])
                if d not in dirs:
                    dirs.add(d)
                    ti = tarfile.TarInfo(f"{prefix}/{d}/")
                    ti.type, ti.mode, ti.mtime = tarfile.DIRTYPE, 0o755, mtime
                    tar.addfile(ti)
            p = root / rel
            ti = tarfile.TarInfo(f"{prefix}/{rel}")
            ti.mtime = mtime
            if p.is_symlink():
                ti.type, ti.mode, ti.linkname = tarfile.SYMTYPE, 0o777, os.readlink(p)
                tar.addfile(ti)
            elif p.is_file():
                ti.size = p.stat().st_size
                ti.mode = 0o755 if os.access(p, os.X_OK) else 0o644
                with open(p, "rb") as f:
                    tar.addfile(ti, f)
    tmp = dest.with_name(dest.name + ".tmp")
    with open(tmp, "wb") as out, gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0, compresslevel=9) as gz:
        gz.write(raw.getvalue())
    os.replace(tmp, dest)


def build(repo: str, ref: str, dest: Path, run=subprocess.run, workdir: Path | None = None) -> str:
    """Write the complete source of `repo` at `ref` to `dest`. Returns the commit it was made from."""
    tmp = Path(tempfile.mkdtemp(prefix="complete-src-", dir=workdir))
    try:
        work = tmp / "src"
        commit = checkout(repo, ref, work, run)
        files = [x for x in _git(["ls-files", "--recurse-submodules", "-z"], work, run).split("\0") if x]
        mtime = int(_git(["log", "-1", "--format=%ct", "HEAD"], work, run).strip() or 0)
        name = repo.split("/", 1)[1]
        clean = ref[1:] if re.fullmatch(r"v\d.*", ref) else ref
        prefix = f"{name}-{commit if re.fullmatch(r'[0-9a-f]{40}', ref) else clean}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        write_tar(work, files, prefix, mtime, dest)
        return commit
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    repo, ref, dest = argv
    print(build(repo, ref, Path(dest)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
