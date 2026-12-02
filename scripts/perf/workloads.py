"""Representative Form Studio workloads for profiling: the same MCP tools a person's agent calls, run headless with
the geometry kernel in this process (so a profiler sees the kernel's Python as well as the server's).

    .venv/bin/python -m scripts.perf.workloads build       # recipes and code designs: bracket, enclosure, grip, gears
    .venv/bin/python -m scripts.perf.workloads pipeline    # run_pipeline: exports (STEP/STL/3MF) and the checks
    .venv/bin/python -m scripts.perf.workloads render      # render sheets
    .venv/bin/python -m scripts.perf.workloads mesh        # analyze_reference and compare_to_reference on an
                                                           # exported STL
    .venv/bin/python -m scripts.perf.workloads thumbs      # small turntables: many frames through the renderer
    .venv/bin/python -m scripts.perf.workloads all

Everything goes to a temporary FORM_DATA (or the one set in the environment); nothing else on the machine is read
or written. Prints one JSON line per step with its wall time.
"""
from __future__ import annotations

import asyncio
import json
import os
import pickle
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class InProcessKernel:
    """The kernel worker's loop (form/worker.py _serve) without the process: one op at a time, results copied the way
    the pipe copies them."""

    restarts = 0
    last_failure = None
    size = 1

    def __init__(self):
        self._lock = threading.RLock()

    def call(self, op: str, timeout: float = 60, on_progress=None, **kwargs):
        from form import featureprog, kernel, marks
        from form.recipes import RecipeError, meshsolid
        from form.worker import KernelFailure
        with self._lock:
            meshsolid.set_paths(kwargs.pop("_refs", None))
            marks.set_context(kwargs.pop("_mark", None))
            prog = kwargs.pop("_progress", on_progress is not None)
            kernel.PROGRESS = (lambda d: on_progress(d)) if (prog and on_progress) else None
            kernel.PROGRESS_MESH = prog is True
            featureprog.STRETCH = float(kwargs.pop("_stretch", 1.0) or 1.0)
            try:
                out = kernel.OPS[op](**kwargs)
            except RecipeError as e:
                raise KernelFailure({**e.public(), "kind": "recipe"}) from e
            except Exception as e:  # noqa: BLE001 - same report as the worker
                raise KernelFailure({"message": f"{type(e).__name__}: {e}", "kind": "internal"}) from e
            return pickle.loads(pickle.dumps(out))

    def map(self, op, calls, timeout=120):
        return [self.call(op, timeout=timeout, **c) for c in calls]

    def warm(self, *a, **k):
        return 1

    def status(self):
        return {"workers": 1, "busy": 0}

    def stop(self):
        pass

    shutdown = stop


def _studio():
    from form import mcp_server
    st = mcp_server.studio()
    if not isinstance(st.kernel, InProcessKernel):
        st.kernel.stop()
        st.kernel = InProcessKernel()
    return mcp_server, st


SRV = None


def tool(_tool: str, **kw):
    name = _tool
    global SRV
    from form import mcp_server
    if SRV is None:
        SRV = mcp_server.build()
    t = time.perf_counter()
    out = asyncio.run(SRV.call_tool(_tool, kw))
    dt = time.perf_counter() - t
    err = getattr(out, "is_error", getattr(out, "isError", False))
    print(json.dumps({"tool": name, "s": round(dt, 3), "error": bool(err),
                      **({"project": kw.get("project") or kw.get("name")} if kw.get("project") or kw.get("name") else {})}),
          flush=True)
    if err:
        texts = [getattr(b, "text", "") for b in getattr(out, "content", [])]
        raise SystemExit(f"{name} failed: {' '.join(texts)[:800]}")
    structured = getattr(out, "structured_content", None) or getattr(out, "structuredContent", None)
    if isinstance(structured, dict):
        return structured.get("result", structured)
    blocks = [b.text for b in getattr(out, "content", []) if getattr(b, "text", None)]
    try:
        return json.loads(blocks[0]) if blocks else {}
    except ValueError:
        return {"text": blocks}


def _wait(project: str, job: dict) -> None:
    jid = job.get("job") or job.get("id")
    while job.get("state") == "running" and jid:
        job = tool("get_job", project=project, job=jid, wait_s=120)


DESIGNS = [  # (project name, exemplar) - a bracket, an enclosure, a textured grip handle, a gear assembly, a knob
    ("Gusseted bracket", "gusseted_bracket"),
    ("Screw post enclosure", "screw_post_enclosure"),
    ("Bike grip", "bike_grip"),
    ("Knurled knob", "knurled_knob"),
    ("Planetary gearbox", "planetary_gearbox"),
]
RECIPES = [("Shelf bracket", "shelf_bracket", {}), ("Enclosure", "enclosure", {})]


def _pid(out: dict) -> str:
    for k in ("project", "id"):
        v = out.get(k)
        if isinstance(v, dict) and v.get("id"):
            return v["id"]
        if isinstance(v, str):
            return v
    raise SystemExit(f"no project id in {str(out)[:300]}")


def build() -> list[str]:
    from form import exemplars
    pids = []
    for name, recipe, values in RECIPES:
        pids.append(_pid(tool("create_project", name=name, recipe=recipe, values=values, run=False, purpose="print")))
    for name, ex in DESIGNS:
        # Studio.create_design directly: the tool's brief-and-plan gate is policy; the build behind it is the same
        _, st = _studio()
        t = time.perf_counter()
        p = st.create_design(name, exemplars.get(ex)["source"], purpose="print")
        print(json.dumps({"tool": "create_design", "s": round(time.perf_counter() - t, 3), "project": name}), flush=True)
        pids.append(p["id"])
    return pids


def pipeline(pids) -> None:
    for pid in pids:
        _wait(pid, tool("run_pipeline", project=pid, force=True, wait_s=300))


def render(pids) -> None:
    for pid in pids:
        tool("render", project=pid, view="sheet")
        tool("render", project=pid, view="iso")


def mesh(pids) -> None:
    _, st = _studio()
    for pid in pids[:3]:
        p = st.load(pid)
        stl = next(iter(sorted(st.dir(pid).rglob("*.stl"))), None)
        if stl is None:
            _wait(pid, tool("run_pipeline", project=pid, force=False, wait_s=300))
            stl = next(iter(sorted(st.dir(pid).rglob("*.stl"))), None)
        if stl is None:
            continue
        ref = tool("import_reference", project=pid, path=str(stl), name="exported")
        rname = (ref.get("reference") or {}).get("name") if isinstance(ref.get("reference"), dict) else ref.get("name")
        rname = rname or "exported"
        tool("analyze_reference", project=pid, reference=rname)
        tool("compare_to_reference", project=pid, reference=rname)   # the export is bed-placed: far from the design
        del p


def thumbs(pids) -> None:
    """Small turntables (form/animate.py): many frames through the renderer, each small enough to record."""
    from form import animate
    _, st = _studio()
    out = Path(os.environ["FORM_DATA"]) / "thumbs"
    out.mkdir(exist_ok=True)
    for pid in pids:
        t = time.perf_counter()
        animate.turntable(st, st.load(pid), out / f"{pid}.gif", frames=12, size=(160, 120))
        print(json.dumps({"tool": "turntable", "s": round(time.perf_counter() - t, 3), "project": pid}), flush=True)


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    what = argv[0] if argv else "all"
    made = not os.environ.get("FORM_DATA")
    if made:
        os.environ["FORM_DATA"] = tempfile.mkdtemp(prefix="form-perf-")
    os.environ.setdefault("FORM_SKIP_UI", "1")
    try:
        return run(what)
    finally:
        if made and not os.environ.get("FORM_PERF_KEEP"):     # a temporary data folder goes with the run
            import shutil
            shutil.rmtree(os.environ["FORM_DATA"], ignore_errors=True)


def run(what: str) -> int:
    _studio()
    t = time.perf_counter()
    pids = build()
    if what in ("pipeline", "all"):
        pipeline(pids)
    if what == "mesh":
        pipeline(pids[:3])
    if what in ("thumbs", "all"):
        thumbs(pids)
    if what in ("render", "all"):
        render(pids)
    if what in ("mesh", "all"):
        mesh(pids)
    print(json.dumps({"workload": what, "total_s": round(time.perf_counter() - t, 2)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
