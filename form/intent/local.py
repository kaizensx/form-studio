"""Build a design source in this process: for the benchmark (scripts/intent_bench.py) and the tests only.

Imports the CAD kernel (build123d / OCCT). The MCP server, the app and the CLI never import this module: they build
through the worker (form/worker.py), the way every other design is built. This follows tests/design_bench/bench.py:
the kernel's own build path with its resolver pointed at the loaded design.
"""
from __future__ import annotations

import atexit
import hashlib
import shutil
import tempfile
import time
from pathlib import Path

_DIR = Path(tempfile.mkdtemp(prefix="form-intent-"))
atexit.register(shutil.rmtree, _DIR, True)              # the sources written here go with the process


def load(source: str):
    """The design's Recipe instance from its source (a RecipeError when it does not load)."""
    from ..recipes import SOURCE_PREFIX, load_source
    h = hashlib.sha256(source.encode()).hexdigest()[:16]
    f = _DIR / f"{h}.py"
    f.write_text(source, encoding="utf-8")
    return load_source(f, SOURCE_PREFIX + h)


def build(source: str, values: dict | None = None, metrics: bool = False, section: bool = False,
          tol: float = 0.05) -> dict:
    """{"ok", "skipped": [...], "log", "error", "s", "values", "metrics"?, "section"?} for one build."""
    from .. import critique, kernel
    t0 = time.time()
    try:
        recipe = load(source)
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:400], "skipped": [], "s": 0.0, "stage": "load"}
    vals = {**recipe.defaults(), **(values or {})}
    key = "intent-" + hashlib.sha256((source + repr(sorted(vals.items()))).encode()).hexdigest()[:20]
    old = kernel.resolve
    kernel.resolve = lambda rid: recipe
    kernel._cache.clear()
    try:
        model = kernel._build(key, vals, tol)
        kernel._cache[(key, tol)] = model
        out = {"ok": not model.get("skipped"), "skipped": model.get("skipped") or [], "log": model.get("log") or [],
               "values": vals, "valid": bool(model["shape"].is_valid), "volume_mm3": round(float(model["volume"]), 3)}
        if metrics:
            out["metrics"] = critique.op_critique_metrics(key, key, vals, tol)
        if section:
            from .score import section_props
            try:
                out["section"] = section_props(model["shape"])
            except Exception as e:                     # a section that cannot be cut is not a failed build
                out["section"] = {"error": f"{type(e).__name__}: {e}"[:200], "evidence": "not computed"}
    except Exception as e:
        import traceback
        out = {"ok": False, "error": f"{type(e).__name__}: {e}"[:400], "skipped": [], "values": vals, "stage": "build",
               "trace": traceback.format_exc()[-1200:]}
    finally:
        kernel.resolve = old
        kernel._cache.clear()
    out["s"] = round(time.time() - t0, 2)
    return out
