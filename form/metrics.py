"""Learning from use, level 1: how long the kernel's work takes on this computer, kept on this computer.

Every timed piece of work (a build, an export, the checks, a proof, a tool call) is written down with the size of
the design it worked on (solids, faces, triangles) and the kind of design (assembly, organic, mesh, prismatic):

    metrics.record(data_dir, "export", 184.3, ok=True, size={"solids": 257, "faces": 5626}, kind="assembly")
    metrics.estimate(data_dir, "export", size, kind)       # seconds this machine is likely to need, or None
    metrics.timed_out(data_dir, "prove", 162.0, size, kind) # a limit that was not enough: the next one grows

The record is <data>/.metrics/timings.jsonl (one JSON line per observation, the newest MAX_LINES kept). Nothing in it
names a design, a person or a file: only the operation, its seconds, whether it finished, the size and the kind.
Each observation is also a line of the local usage log (form/usage_log.py: kind "build" or "export", the operation as
its name, milliseconds, solids, faces), the shared format of learning from use; that log leaves the computer only as
the daily summary of a person who chose Share (form/telemetry.py, Settings › Privacy). Nothing here sends anything.
FORM_NO_METRICS=1 (or FORM_METRICS=0) records nothing; forget() clears the timings.

Studio.deadline() sizes kernel time limits from these estimates (form/studio.py), the MCP server decides from them
whether a pipeline is short enough to wait for (form/mcp_server.py), and the proof of a brief is skipped for a size
that timed out before (form/contract.py).
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from pathlib import Path

DIR = ".metrics"
FILE = "timings.jsonl"
MAX_LINES = 4000            # observations kept (the oldest go first)
MIN_SAMPLES = 2             # observations of an operation before they replace the prior

# A design's work for an operation, in "face equivalents": a solid costs as much as SOLID_FACES faces (each is a
# separate shell to sew, mesh and write), a triangle 1/TRI_PER_FACE of a face.
SOLID_FACES = 12.0
TRI_PER_FACE = 80.0

# Prior (fixed seconds, seconds per face equivalent) per operation on a quiet machine, until this computer has its own
# numbers. From the owner's Mac (M-series): the 257-solid V12 (5,626 faces, 426,112 triangles, 14,024 face
# equivalents) exported STEP + STL in 184 s (0.013 s each) and was still being checked at 300 s; a one-solid part of a
# few hundred faces exports in a second or two.
PRIOR = {
    "build": (2.0, 0.004),
    "export": (1.5, 0.010),
    "analyse": (2.0, 0.015),
    "prove": (2.0, 0.012),
    "summary": (2.0, 0.004),
    "view": (2.0, 0.004),
}
DEFAULT_PRIOR = (3.0, 0.010)

_lock = threading.Lock()
_cache: dict = {}            # path -> (mtime_ns, size, rows)


def work(size: dict | None) -> float:
    """The size of a design as one number (face equivalents)."""
    s = size or {}
    faces = float(s.get("faces") or 0)
    solids = float(s.get("solids") or 1)
    tris = float(s.get("triangles") or 0)
    return max(1.0, faces + SOLID_FACES * max(0.0, solids - 1) + tris / TRI_PER_FACE)


def bucket(size: dict | None) -> str:
    """A coarse size class, so that a bracket and an engine are never averaged together: s<solids>-f<faces>."""
    s = size or {}
    sol = int(s.get("solids") or 1)
    fac = int(s.get("faces") or 0)
    sb = "1" if sol <= 1 else "2-9" if sol < 10 else "10-49" if sol < 50 else "50-199" if sol < 200 else "200+"
    fb = "<500" if fac < 500 else "<2k" if fac < 2000 else "<10k" if fac < 10000 else "10k+"
    return f"s{sb}-f{fb}"


def kind_of(p: dict | None, recipe=None, size: dict | None = None) -> str:
    """The kind of design, for grouping: mesh (a mesh body), assembly (several solids), organic (surfaces: lofts,
    sweeps, a sculpt) or prismatic."""
    if recipe is not None and getattr(recipe, "mesh", False):
        return "mesh"
    rid = str((p or {}).get("recipe") or "")
    if rid.startswith("mesh:"):
        return "mesh"
    if int((size or {}).get("solids") or getattr(recipe, "solids", 1) or 1) > 1:
        return "assembly"
    cat = str(getattr(recipe, "category", "") or "").lower()
    tags = " ".join(map(str, getattr(recipe, "tags", None) or [])).lower()
    if any(w in cat + " " + tags for w in ("organic", "surface", "sculpt", "figure", "freeform")):
        return "organic"
    return "prismatic"


def _file(data) -> Path:
    return Path(data) / DIR / FILE


def enabled() -> bool:
    if os.environ.get("FORM_NO_METRICS", "").strip().lower() not in ("", "0", "false", "no"):
        return False
    return os.environ.get("FORM_METRICS", "1").strip().lower() not in ("0", "off", "false", "no")


def record(data, op: str, seconds: float, ok: bool = True, size: dict | None = None, kind: str = "",
           timeout: float | None = None, queued: float | None = None) -> None:
    """Write one observation. ok=False with timeout: the work did not finish within `timeout` seconds."""
    if not data or not enabled() or not isinstance(seconds, (int, float)) or seconds < 0:
        return
    s = size or {}
    row = {"ts": round(time.time()), "op": str(op), "s": round(float(seconds), 3), "ok": bool(ok),
           "w": round(work(s), 1), "b": bucket(s), "k": kind or ""}
    if timeout is not None:
        row["limit"] = round(float(timeout), 1)
    if queued:
        row["q"] = round(float(queued), 2)
    f = _file(data)
    try:                                           # the shared local log (form/usage_log.py), same observation
        from . import usage_log
        usage_log.record("export" if op == "export" else "build", op, int(float(seconds) * 1000), bool(ok),
                         "" if ok else "KernelTimeout", s.get("solids"), s.get("faces"), data_dir=data)
    except Exception:                              # noqa: BLE001 - a log never fails the work it describes
        pass
    try:
        with _lock:
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            if f.stat().st_size > MAX_LINES * 160:          # trim now and then, keeping the newest
                lines = f.read_text(encoding="utf-8").splitlines()[-MAX_LINES:]
                tmp = f.with_name(f.name + f".{os.getpid()}.tmp")
                tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
                os.replace(tmp, f)
    except OSError:
        pass


def timed_out(data, op: str, limit: float, size: dict | None = None, kind: str = "", queued: float | None = None) -> None:
    record(data, op, limit, ok=False, size=size, kind=kind, timeout=limit, queued=queued)


def rows(data) -> list[dict]:
    f = _file(data)
    try:
        st = f.stat()
    except OSError:
        return []
    key = str(f)
    with _lock:
        got = _cache.get(key)
        if got and got[0] == st.st_mtime_ns and got[1] == st.st_size:
            return got[2]
    out = []
    try:
        for ln in f.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("op") and isinstance(r.get("s"), (int, float)):
                out.append(r)
    except OSError:
        return []
    with _lock:
        _cache[key] = (st.st_mtime_ns, st.st_size, out)
    return out


def _q(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    if not xs:
        return 0.0
    i = min(len(xs) - 1, max(0, int(math.ceil(q * len(xs))) - 1))
    return xs[i]


def prior(op: str, size: dict | None) -> float:
    base, per = PRIOR.get(op, DEFAULT_PRIOR)
    return base + per * work(size)


MAX_ESTIMATE_S = 6 * 3600.0     # no estimate is longer than this (a limit is capped far below it: Studio.deadline)
SPEED_RANGE = (0.5, 3.0)        # how much faster or slower than the prior this computer may be judged from other sizes


def estimate(data, op: str, size: dict | None = None, kind: str = "", q: float = 0.9) -> dict:
    """{"seconds", "source": "prior" | "learned", "n"}: the time this operation is likely to need for a design of
    this size here.

    learned: the q-quantile of the seconds per face equivalent measured for this operation in the same size class
    (and kind, when it has MIN_SAMPLES of them), times the design's work. A rate is never carried across size
    classes: three 1.5 s exports of a box (a few face equivalents each) once predicted 3,393 s for a 257-solid
    engine, because fixed costs dominate a small design. Until the size class has its own samples it is the
    geometry prior (PRIOR), scaled by how this computer compares with the prior on what it did measure (the median,
    within SPEED_RANGE). A timed-out observation counts with its limit times 1.5: it needed more than that. Always
    within [the prior's fixed part, MAX_ESTIMATE_S]."""
    w = work(size)
    b = bucket(size)
    base, per = PRIOR.get(op, DEFAULT_PRIOR)
    rs = [r for r in rows(data) if r.get("op") == op] if data else []

    def took(r) -> float:
        return float(r["s"]) * (1.5 if not r.get("ok") and r.get("limit") else 1.0)

    def clamp(x: float) -> float:
        return round(min(MAX_ESTIMATE_S, max(base, x)), 2)
    for group in ([r for r in rs if r.get("b") == b and (not kind or r.get("k") == kind)],
                  [r for r in rs if r.get("b") == b]):
        if len(group) >= MIN_SAMPLES:
            rates = [took(r) / max(1.0, float(r.get("w") or 1.0)) for r in group[-200:]]
            return {"seconds": clamp(_q(rates, q) * w), "source": "learned", "n": len(group)}
    speed = 1.0
    if len(rs) >= MIN_SAMPLES:                      # other sizes say how fast this computer is, never the rate
        ratios = [took(r) / (base + per * max(1.0, float(r.get("w") or 1.0))) for r in rs[-200:]]
        speed = min(SPEED_RANGE[1], max(SPEED_RANGE[0], _q(ratios, 0.5)))
    return {"seconds": clamp((base + per * w) * speed), "source": "prior", "n": 0}


def failures(data, op: str, size: dict | None = None, kind: str = "", since_s: float = 7 * 86400) -> int:
    """How many times this operation timed out recently for designs of this size class (and kind)."""
    b = bucket(size)
    now = time.time()
    return sum(1 for r in rows(data) if r.get("op") == op and not r.get("ok") and r.get("b") == b
               and (not kind or r.get("k") == kind) and now - float(r.get("ts") or 0) <= since_s)


def summary(data) -> dict:
    """What has been learned, per operation and size class: count, median and 90th percentile seconds, timeouts.
    For Settings and `form metrics` (nothing in it names a design)."""
    out: dict = {}
    for r in rows(data):
        g = out.setdefault(r["op"], {}).setdefault(r.get("b") or "?", {"n": 0, "s": [], "timeouts": 0})
        g["n"] += 1
        if r.get("ok"):
            g["s"].append(float(r["s"]))
        else:
            g["timeouts"] += 1
    for op in out.values():
        for b, g in op.items():
            xs = g.pop("s")
            g["median_s"] = round(_q(xs, 0.5), 2) if xs else None
            g["p90_s"] = round(_q(xs, 0.9), 2) if xs else None
    return {"where": DIR + "/" + FILE, "kept_on_this_computer": True, "ops": out}


def forget(data) -> bool:
    try:
        _file(data).unlink()
        return True
    except OSError:
        return False
