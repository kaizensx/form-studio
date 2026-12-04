"""What the engine is waiting on right now, for the person watching a long job.

The kernel calls of this process (Studio._k), the feature a build is on (form/worker.py feature events), the wait
for a free kernel worker (KernelPool) and the pipeline step a job is on (Studio._run) say here what they do:

    tok = progress.kernel("export", "v12-engine", 412.0)     # in Studio._k, around every kernel call
    progress.queued(True) / progress.queued(False)            # KernelPool: waiting for a free worker
    progress.feature({"feature": "pistons", "i": 9, "of": 12}) # a build's feature_start event
    progress.feature({"kind": "op_progress", "text": "Casting wall rays: 1,200 of 25,641", "fraction": 0.05})
    progress.kernel_done(tok)
    progress.now()  -> {"waiting": {"kind": "export", "text": "Exporting STEP and STL", "s": 41.2, ...}, ...}

An MCP server that works for a conversation in Form Studio's chat (FORM_CONVERSATION and FORM_DATA set, form/chat.py)
also writes it to <data>/.conversations/<id>/now.json, at most every WRITE_EVERY_S and always when it changes kind;
the chat reads it (read()) into the live block and the error card, so "it seems stuck" becomes "Exporting STEP and
STL · 41 s of up to 412 s". Nothing leaves the computer.
"""
from __future__ import annotations

import itertools
import json
import os
import threading
import time
from pathlib import Path

WRITE_EVERY_S = 1.0
STALE_S = 15.0               # a now.json older than this (its process stopped writing) is not shown as current

# what each kernel operation is, in words (the waiting line of the live block)
SAY = {
    "summary": "Building the solid", "view": "Building the solid", "build": "Building the solid",
    "export": "Exporting STEP and STL", "analyse": "Running the checks", "prove": "Proving the brief",
    "mass": "Measuring mass", "render": "Rendering", "reference": "Reading the reference",
    "dfm": "Checking manufacturability", "select": "Selecting", "section": "Cutting a section",
}

_lock = threading.Lock()
_tl = threading.local()
_ids = itertools.count(1)
_calls: dict = {}            # token -> {op, project, since, limit, feature, i, of, queued, queued_since}
_step: dict = {}             # pipeline: {"label", "since", "project", "job"}
_last_write = 0.0
_last_kind = ""


def _say(op: str) -> str:
    return SAY.get(op, op.replace("_", " ").capitalize())


def kernel(op: str, project: str | None = None, limit: float | None = None) -> int:
    tok = next(_ids)
    with _lock:
        _calls[tok] = {"op": op, "project": project, "since": time.time(), "limit": limit}
    _tl.tok = tok
    _changed()
    return tok


def kernel_done(tok: int | None) -> None:
    with _lock:
        _calls.pop(tok, None)
    if getattr(_tl, "tok", None) == tok:
        _tl.tok = None
    _changed(force=True)


def queued(on: bool) -> None:
    """The current thread's kernel call waits for a free worker (on) or got one (off)."""
    tok = getattr(_tl, "tok", None)
    with _lock:
        c = _calls.get(tok)
        if c is None:
            return
        if on:
            c["queued"], c["queued_since"] = True, time.time()
        else:
            c["queued"] = False
            c["since"] = time.time()          # its own time starts when a worker takes it
    _changed(force=True)


def feature(ev: dict) -> None:
    """A build's progress event (form/featureprog.py feature_start / feature_done) on the current thread's call."""
    tok = getattr(_tl, "tok", None)
    if not isinstance(ev, dict):
        return
    with _lock:
        c = _calls.get(tok)
        if c is None:
            return
        if ev.get("kind") == "feature_start":
            c.update(feature=ev.get("feature"), i=ev.get("i"), of=ev.get("of"), feature_since=time.time())
        elif ev.get("kind") == "feature_done":
            c.setdefault("done", []).append({"feature": ev.get("feature"), "s": ev.get("s"), "status": ev.get("status")})
            del c["done"][:-6]
        elif ev.get("kind") == "op_progress":         # a long op's own words (form/kernel.py report)
            c.update(op_text=ev.get("text"), fraction=ev.get("fraction"))
    _changed()


def step(label: str | None, project: str | None = None, job: str | None = None) -> None:
    """The pipeline step a job is on (None: the job ended)."""
    with _lock:
        _step.clear()
        if label:
            _step.update(label=label, since=time.time(), project=project, job=job)
    _changed(force=True)


def others(tok: int | None = None) -> list[dict]:
    """The kernel calls of this process running besides `tok` (what competes with it for the computer):
    [{"op", "project", "s", "queued"?}], longest first."""
    t = time.time()
    with _lock:
        calls = [(k, dict(c)) for k, c in _calls.items() if k != tok]
    rows = [{"op": c["op"], **({"project": c["project"]} if c.get("project") else {}),
             "s": round(t - (c.get("queued_since") or c["since"]), 1), **({"queued": True} if c.get("queued") else {})}
            for _k, c in calls]
    return sorted(rows, key=lambda r: -r["s"])


def current() -> int | None:
    """The token of the current thread's kernel call, if any."""
    return getattr(_tl, "tok", None)


def now() -> dict:
    """{"waiting": {kind, text, s, limit?, feature?, i?, of?, project?} | None, "step": {...} | None,
    "features_done": [...]}: the longest-running kernel call of this process (the one a person waits on)."""
    t = time.time()
    with _lock:
        calls = [dict(c) for c in _calls.values()]
        st = dict(_step)
    out: dict = {"ts": t, "pid": os.getpid(), "waiting": None, "step": None}
    if st:
        out["step"] = {"label": st["label"], "s": round(t - st["since"], 1), "project": st.get("project"),
                       "job": st.get("job")}
    if calls:
        c = min(calls, key=lambda x: x.get("queued_since") or x["since"])
        if c.get("queued"):
            w = {"kind": "queued", "text": "Queued for a free kernel worker",
                 "s": round(t - (c.get("queued_since") or c["since"]), 1)}
        else:
            w = {"kind": c["op"], "text": c.get("op_text") or _say(c["op"]), "s": round(t - c["since"], 1)}
            if c.get("fraction") is not None:
                w["fraction"] = c["fraction"]
            if c.get("limit"):
                w["limit"] = round(float(c["limit"]), 0)
            if c.get("feature") and c["op"] in ("summary", "view", "build", "export", "analyse", "prove", "mass"):
                w["feature"], w["i"], w["of"] = c["feature"], c.get("i"), c.get("of")
                w["text"] = f"Building feature {c['feature']}"
                if c.get("feature_since"):
                    w["feature_s"] = round(t - c["feature_since"], 1)
        if c.get("project"):
            w["project"] = c["project"]
        out["waiting"] = w
        if c.get("done"):
            out["features_done"] = c["done"]
        out["calls"] = len(calls)
    return out


# ---- the file the chat reads ----------------------------------------------------------------------------------------

def _file() -> Path | None:
    cid, data = os.environ.get("FORM_CONVERSATION"), os.environ.get("FORM_DATA")
    if not cid or not data:
        return None
    d = Path(data) / ".conversations" / cid
    return d / "now.json" if d.is_dir() else None


def _changed(force: bool = False) -> None:
    global _last_write, _last_kind
    f = _file()
    if f is None:
        return
    snap = now()
    kind = ((snap.get("waiting") or {}).get("kind") or "") + "|" + ((snap.get("step") or {}).get("label") or "")
    t = time.monotonic()
    if not force and kind == _last_kind and t - _last_write < WRITE_EVERY_S:
        return
    _last_write, _last_kind = t, kind
    try:
        tmp = f.with_name(f".now.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(snap), encoding="utf-8")
        os.replace(tmp, f)
    except OSError:
        pass


def read(conv_dir: Path) -> dict | None:
    """What the conversation's tool server is waiting on, as it last wrote it; None when nothing is current. The
    seconds are brought up to now (the file is written on changes, not every second)."""
    f = Path(conv_dir) / "now.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    age = time.time() - float(d.get("ts") or 0)
    if not d.get("waiting") and not d.get("step"):
        return None
    if age > STALE_S and not _alive(d.get("pid")):
        return None
    for k in ("waiting", "step"):
        if isinstance(d.get(k), dict) and isinstance(d[k].get("s"), (int, float)):
            d[k]["s"] = round(d[k]["s"] + max(0.0, age), 1)
            if isinstance(d[k].get("feature_s"), (int, float)):
                d[k]["feature_s"] = round(d[k]["feature_s"] + max(0.0, age), 1)
    return d


def _alive(pid) -> bool:
    try:
        from .procs import pid_alive
        return bool(pid) and pid_alive(int(pid))
    except Exception:                                  # noqa: BLE001
        return False


def clear(conv_dir: Path) -> None:
    try:
        (Path(conv_dir) / "now.json").unlink()
    except OSError:
        pass
