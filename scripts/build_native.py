"""Build the native speed-ups: every Rust port in .fast/ports/<id>/ into .fast/lib, where the module that uses it looks.

    .venv/bin/python scripts/build_native.py             # build what can be built; never fails the caller
    .venv/bin/python scripts/build_native.py --require   # fail when a port does not build (CI)
    .venv/bin/python scripts/build_native.py --check     # import each built library and say which are in use

The ports were written and verified with fast-anything (MIT, https://github.com/EL4CTEO/fast-anything): each replays the
calls recorded from real workloads against the Python it replaces. The module keeps its Python and ends with a short
block that swaps the Rust in when the library is importable, so a checkout or bundle without these libraries (no Rust
toolchain, an unsupported platform) runs the Python exactly as before. FAST_ANYTHING_DISABLE=1 forces the Python.

The libraries use Python's stable ABI (abi3, 3.10+): one build per platform and architecture. Release builds here are
portable (no -C target-cpu=native, unlike fast-anything's per-machine builds), so the packaged app runs on any machine
of its platform. Each port is its own Cargo crate; they share one target folder (.fast/target).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORTS = ROOT / ".fast" / "ports"
LIB = ROOT / ".fast" / "lib"
TARGET = ROOT / ".fast" / "target"


def crates() -> list[Path]:
    return sorted(p.parent for p in PORTS.glob("*/Cargo.toml"))


def ext_name(crate: Path) -> str:
    """The [lib] name in the crate's Cargo.toml (the module Python imports)."""
    in_lib = False
    for line in (crate / "Cargo.toml").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("["):
            in_lib = s == "[lib]"
        elif in_lib and s.startswith("name"):
            return s.split("=", 1)[1].strip().strip('"')
    raise ValueError(f"{crate / 'Cargo.toml'} has no [lib] name")


def artifact(ext: str) -> tuple[str, str]:
    """(file cargo builds, the name Python imports it by)."""
    if sys.platform == "win32":
        return f"{ext}.dll", f"{ext}.pyd"
    if sys.platform == "darwin":
        return f"lib{ext}.dylib", f"{ext}.abi3.so"
    return f"lib{ext}.so", f"{ext}.abi3.so"


def rustflags() -> str:
    """Portable code generation. Set through CARGO_ENCODED_RUSTFLAGS, which takes precedence over the per-machine
    flags in each crate's .cargo/config.toml (target-cpu=native)."""
    if sys.platform == "darwin":                  # an extension resolves the interpreter's symbols when it loads
        return "\x1f".join(["-C", "link-arg=-undefined", "-C", "link-arg=dynamic_lookup"])
    return ""


def build(crate: Path, log) -> Path:
    ext = ext_name(crate)
    env = {**os.environ, "CARGO_TARGET_DIR": str(TARGET), "PYO3_PYTHON": sys.executable,
           "CARGO_ENCODED_RUSTFLAGS": rustflags()}
    if sys.platform == "darwin" and "MACOSX_DEPLOYMENT_TARGET" not in env:
        env["MACOSX_DEPLOYMENT_TARGET"] = "12.0"   # the app's LSMinimumSystemVersion
    cmd = ["cargo", "build", "--release", "--locked" if (crate / "Cargo.lock").exists() else "--quiet"]
    out = subprocess.run(cmd, cwd=crate, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode:
        raise RuntimeError(f"cargo build failed for {crate.name}:\n{out.stderr[-4000:]}")
    built, name = artifact(ext)
    LIB.mkdir(parents=True, exist_ok=True)
    dest = LIB / name
    # a new file, not the old one overwritten: macOS kills a process that loads a library whose signed pages were
    # rewritten in place (the old inode stays valid for a process that already has it open)
    tmp = dest.with_name(dest.name + ".new")
    shutil.copyfile(TARGET / "release" / built, tmp)
    os.replace(tmp, dest)
    log(f"built {crate.name} -> {dest.relative_to(ROOT)}")
    return dest


def check() -> list[dict]:
    """Each port's library: importable here, and in use by its module."""
    import importlib
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    rows = []
    for crate in crates():
        port = crate.name                          # <module>.<function>
        module, _, func = port.rpartition(".")
        try:
            mod = importlib.import_module(module)
            fn = getattr(mod, func)
            native = type(fn).__name__ == "builtin_function_or_method"
        except Exception as e:  # noqa: BLE001 - reported, never raised
            rows.append({"port": port, "native": False, "error": f"{type(e).__name__}: {e}"})
            continue
        rows.append({"port": port, "native": native})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--require", action="store_true", help="fail when cargo is missing or a port does not build")
    ap.add_argument("--check", action="store_true", help="only report which ports are in use")
    a = ap.parse_args(argv)
    log = lambda s: print(s, flush=True)  # noqa: E731
    if a.check:
        rows = check()
        print(json.dumps(rows, indent=2))
        return 0 if all(r["native"] for r in rows) or not a.require else 1
    if shutil.which("cargo") is None:
        log("cargo not found: the native speed-ups are not built and the Python runs instead.")
        return 1 if a.require else 0
    t = time.time()
    failed = []
    for crate in crates():
        try:
            build(crate, log)
        except Exception as e:  # noqa: BLE001 - one port that does not build leaves the others
            failed.append(crate.name)
            log(str(e))
    log(f"{len(crates()) - len(failed)} of {len(crates())} native ports built in {time.time() - t:.1f} s"
        + (f"; not built (their Python runs): {', '.join(failed)}" if failed else ""))
    return 1 if failed and a.require else 0


if __name__ == "__main__":
    raise SystemExit(main())
