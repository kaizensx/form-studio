"""The gate scripts run on the Python the project is built with (pyproject.toml: 3.12), not whatever `python3` is.

A Mac's system `python3` is 3.9: its old TLS stack got spurious 500s from github.com, which once failed a release
gate's mirror check. `ensure()` at the top of a script started with an older Python runs the same command again
with 3.12, found in this order: the checkout's .venv, the main checkout's .venv (from a git worktree), `python3.12`
on PATH, then `uv run --python 3.12`. Standard library only, and valid on 3.9.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

WANT = (3, 12)
GUARD = "FORM_GATE_PY_REEXEC"          # set on the child: never more than one hop


def _venv_python(root: Path) -> Path | None:
    for p in (root / ".venv" / "bin" / "python", root / ".venv" / "Scripts" / "python.exe"):
        if p.exists():
            return p
    return None


def _main_checkout(root: Path) -> Path | None:
    """The main checkout of a git worktree (the folder that holds the shared .git), or None."""
    try:
        r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    common = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    return common.parent if common is not None and common.name == ".git" else None


def _version(exe) -> tuple[int, int] | None:
    try:
        r = subprocess.run([str(exe), "-c", "import sys; print(*sys.version_info[:2])"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        a, b = r.stdout.split()
        return int(a), int(b)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def candidates(root: Path) -> list[list[str]]:
    """Commands that start a Python, best first (each still checked for its version before use)."""
    out = []
    for r in (root, _main_checkout(root)):
        p = _venv_python(r) if r is not None else None
        if p is not None and [str(p)] not in out:
            out.append([str(p)])
    exe = shutil.which("python3.12")
    if exe:
        out.append([exe])
    uv = shutil.which("uv")
    if uv:
        out.append([uv, "run", "--no-project", "--python", "3.12", "python"])
    return out


def ensure(script: str | Path, root: str | Path, argv: list[str] | None = None) -> None:
    """Return when this Python is new enough; otherwise run the script again with one that is and exit with its
    code. Without any, say so and go on (the checks themselves still run)."""
    if sys.version_info[:2] >= WANT or os.environ.get(GUARD):
        return
    args = [str(script), *(sys.argv[1:] if argv is None else argv)]
    for cmd in candidates(Path(root)):
        if cmd[0].endswith("uv") or _version(cmd[0]) == WANT:
            env = dict(os.environ, **{GUARD: "1"})
            print(f"{Path(script).name}: Python {sys.version_info[0]}.{sys.version_info[1]} is too old here; "
                  f"running with {' '.join(cmd)}", file=sys.stderr, flush=True)
            raise SystemExit(subprocess.call([*cmd, *args], env=env))
    print(f"{Path(script).name}: Python {'.'.join(map(str, WANT))} not found (no .venv, python3.12 or uv); "
          f"going on with {sys.version.split()[0]}", file=sys.stderr, flush=True)
