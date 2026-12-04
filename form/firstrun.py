"""First run (wave T): after the launcher (Welcome.qml: what to set up, the agent, the install) Form Studio shows the
person around once. FirstRun.qml: welcome, who designs with you (only agents that are really there), what it is for
(a 3D model or 3D printing, and a printer if they print), three parts to try, each a real brief built in the kernel,
then a guided first edit on the part that opened and a five-step tour of the window.

State lives in <data>/.form-firstrun.json: {"pending", "step", "sample", "done", "how", "ts"}. It is started only when
the launcher closes (start()), so a data folder made before this existed never sees it, and once it is done or
skipped it is never shown again unless the person asks for it (Help › Show Me Around on macOS, the window menu elsewhere, or the palette).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

FILE = ".form-firstrun.json"
STEPS = ("welcome", "agent", "purpose", "try", "edit", "tour")

# three parts to try, as real briefs. Each builds in the kernel when picked; the first edit is one real change.
SAMPLES = [
    {"id": "bracket", "title": "A shelf bracket", "line": "Holds an 18 mm shelf to a wall, two screws",
     "name": "Shelf bracket", "recipe": "shelf_bracket", "icon": "ruler",
     "brief": "A wall bracket for an 18 mm pine shelf, 200 mm deep, holding about 8 kg, fixed with two 4 mm wood screws.",
     "edit": {"param": "arm", "to": 140, "say": "Make the arm shorter"}},
    {"id": "enclosure", "title": "An enclosure", "line": "A two-part case for a small circuit board",
     "name": "Board enclosure", "recipe": "enclosure", "icon": "box",
     "brief": "A two-part enclosure for an 85 × 56 mm circuit board on four M2.5 standoffs, with room for 30 mm of parts.",
     "edit": {"param": "inner_h", "to": 40, "say": "Give the parts more room"}},
    {"id": "hinge", "title": "A hinged case", "line": "Prints in one piece, hinge and latch included",
     "name": "Hinged case", "maker": "hinge_box", "icon": "archive",
     "brief": "A small hinged case with a snap latch that prints closed in one piece.",
     "edit": {"param": "half_h", "to": 22, "say": "Make the case deeper"}},
]


def _path(cfg: dict) -> Path:
    return Path(cfg["data"]["dir"]) / FILE


def state(cfg: dict) -> dict:
    try:
        rec = json.loads(_path(cfg).read_text(encoding="utf-8"))
        if not isinstance(rec, dict):
            raise ValueError
    except (OSError, ValueError):
        rec = {}
    rec.setdefault("pending", False)
    rec.setdefault("done", False)
    rec.setdefault("step", "welcome")
    if rec["step"] not in STEPS:
        rec["step"] = "welcome"
    rec["show"] = bool(rec["pending"] and not rec["done"])
    if rec.get("sid"):                       # the first edit, after a restart too
        try:
            rec["edit"] = sample(rec["sid"])["edit"]
        except ValueError:
            pass
    rec["samples"] = [{k: v for k, v in s.items() if k not in ("recipe", "maker")} for s in SAMPLES]
    rec["suggest_library"] = _suggest_library()
    return rec


def _suggest_library() -> bool:
    """The optional Study library is mentioned once on the last card while it is not installed. Never installed
    from here: the line opens Settings › Modules, where Install is the person's choice."""
    try:
        from .exemplars import library
        return not library.installed()
    except Exception:                                   # noqa: BLE001
        return False


def _save(cfg: dict, rec: dict) -> dict:
    keep = {k: rec[k] for k in ("pending", "step", "sample", "sid", "done", "how", "ts", "edited") if k in rec}
    keep["ts"] = time.time()
    p = _path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(keep), encoding="utf-8")
    tmp.replace(p)
    return state(cfg)


def start(cfg: dict, again: bool = False) -> dict:
    """The launcher closed: show the first run, unless it was already done or skipped (again=True: Help asked)."""
    rec = state(cfg)
    if (rec["done"] or rec["pending"]) and not again:
        return rec
    return _save(cfg, {"pending": True, "done": False, "step": "welcome" if not again else rec.get("step", "welcome")})


def step(cfg: dict, name: str, **extra) -> dict:
    if name not in STEPS:
        raise ValueError(f"Unknown step {name!r}.")
    rec = state(cfg)
    rec.update({"step": name, **{k: v for k, v in extra.items() if v is not None}})
    return _save(cfg, rec)


def finish(cfg: dict, how: str = "done") -> dict:
    rec = state(cfg)
    rec.update({"pending": False, "done": True, "how": how if how in ("done", "skipped") else "done"})
    return _save(cfg, rec)


def sample(sid: str) -> dict:
    for s in SAMPLES:
        if s["id"] == sid:
            return s
    raise ValueError(f"Unknown part to try {sid!r}.")


def make_sample(st, sid: str, purpose: str | None = None) -> dict:
    """Build one of the three parts for real: a recipe or a maker's generator, with its brief. Returns
    {"project", "job", "edit"}; the pipeline runs as for any new design."""
    s = sample(sid)
    if s.get("maker"):
        from . import makers
        r = makers.make(st, s["maker"], name=s["name"], purpose=purpose)
        pid = r["project"]
        with st.lock(pid):                       # the person's words, as the brief, so the knowledge reads it
            p = st.load(pid)
            p.setdefault("brief", {})["text"] = s["brief"]
            st.save(p)
    else:
        p = st.create(s["name"], s["recipe"], s["brief"], None, purpose=purpose)
        pid = p["id"]
    job = st.run(pid)
    step(st.cfg, "edit", sample=pid, sid=sid)
    return {"project": pid, "job": job, "edit": s["edit"], "sample": sid}


def route(st, method: str, path: str, body: dict | None):
    if not path.startswith("/api/firstrun"):
        return None
    b = body if isinstance(body, dict) else {}
    if method == "GET" and path == "/api/firstrun":
        return state(st.cfg)
    if method != "POST":
        return None
    try:
        if path == "/api/firstrun/start":
            return start(st.cfg, again=bool(b.get("again")))
        if path == "/api/firstrun/step":
            return step(st.cfg, str(b.get("step") or ""), edited=b.get("edited"))
        if path == "/api/firstrun/finish":
            return finish(st.cfg, str(b.get("how") or "done"))
        if path == "/api/firstrun/sample":
            pur = b.get("purpose")
            return make_sample(st, str(b.get("id") or ""), purpose=pur if pur in ("print", "model") else None)
    except ValueError as e:
        from .studio import StudioError
        raise StudioError(str(e)) from None
    return None
