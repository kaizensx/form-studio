"""The Bench entry of the strength studies (the Bench is form/studies.py).

The Bench lists every study of a design with its state. Strength registers one entry, "strength", through the hook
the Bench gives later waves: this module is named in `studies.PROVIDERS` and has `register_studies(register)`, so the
entry appears in the Bench, the palette, `form study list` and list_studies.

A design can hold several strength studies (form/fea/study.py), each with its own key and stored result, so the entry
keeps its own record (`state_fn`): it is current only when every defined study is current for the head revision,
stale when any is, and its headline is the lowest safety factor among the current static studies (or the first
study's headline when none gives one). Its run action solves every study that is not current, one after another.
With no study defined it is "never", and names the tool that defines one.
"""
from __future__ import annotations

ID = "strength"
EVIDENCE = "simulated (FEA, linear static, converged to N %)"
ORDER = ("running", "failed", "unavailable", "stale", "never", "current")     # the entry shows its worst study


def summary(st, p: dict) -> dict:
    """The state of the design's strength studies as one Bench entry. Importable without the Bench."""
    from . import HOW_TO_GET, python
    from . import study
    rows = study.listing(st, p)
    if not rows:
        out = {"state": "never", "headline": "", "studies": [], "empty": True,
               "why": "No strength study is defined for this design yet (strength_study: pick the faces that are held "
                      "and the faces that are loaded)."}
        if python(st.cfg) is None:
            out.update({"state": "unavailable", "state_before": "never", "why": HOW_TO_GET})
        return out
    rows = with_definitions(p, rows)
    worst = min(rows, key=lambda r: ORDER.index(r["state"]) if r["state"] in ORDER else 0)
    out = {"state": worst["state"], "studies": rows, "rev": worst.get("rev") or worst.get("last_rev"), "headline": ""}
    if worst["state"] == "unavailable" and not worst.get("key"):
        out["edit"] = worst["id"]               # it cannot be keyed (its material): the setup opens on this study
    factors = []
    for r in rows:
        if r["state"] != "current" or r["kind"] != "static":
            continue
        res = study.result(st, p, r["id"]).get("result") or {}
        if res.get("safety_factor"):
            factors.append((res["safety_factor"]["value"], res))
    if factors:
        _, res = min(factors, key=lambda x: x[0])
        out.update({"headline": res["headline"], "evidence": res["evidence"]})
    else:
        first = next((r for r in rows if r.get("headline")), None)
        if first:
            out.update({"headline": first["headline"], "evidence": first.get("evidence") or EVIDENCE})
    if worst["state"] in ("stale", "failed", "unavailable"):
        out["why"] = worst.get("why") or (worst.get("error") or {}).get("message") or ""
    if worst["state"] == "running":
        out["job"] = worst.get("job")
    return out


def with_definitions(p: dict, rows: list) -> list:
    """Each study's row with its definition (what the setup starts from when it is opened on that study)."""
    from . import study
    out = []
    for r in rows:
        try:
            d = study.get(p, r["id"])
        except Exception:                                # noqa: BLE001 - a row without its definition is still a row
            out.append(r)
            continue
        out.append({**r, "definition": {k: d.get(k) for k in ("kind", "name", "fixtures", "loads", "material", "materials",
                                                                "thermal", "reference_C", "modes", "layers", "mesh")
                                         if d.get(k) is not None}})
    return out


def run_all(st, pid: str, force: bool = False, cancelled=None, layers: bool | None = None, job_id: str = "") -> dict:
    """Solve every study of the design that is not current (with layers True/False: only the layered ones, or only
    the others). Returns the entry's summary afterwards. cancelled: the job's stop flag, passed to every solve."""
    from . import study
    p = st.load(pid)
    for r in study.listing(st, p):
        if layers is not None and bool(study.get(p, r["id"]).get("layers")) != layers:
            continue
        if cancelled and cancelled():
            from ..studio import StudioError
            raise StudioError("Cancelled. No result was stored for the studies not yet solved.", status=409, kind="cancelled")
        if force or r["state"] in ("never", "stale", "failed"):
            study.run(st, pid, r["id"], force=force, cancelled=cancelled, job_id=job_id)
    p = st.load(pid)
    s = summary(st, p)
    return {"headline": s.get("headline") or "", "evidence": s.get("evidence") or EVIDENCE,
            "detail": f"{len(s.get('studies') or [])} strength studies", "data": {"studies": s.get("studies")}}


def register_studies(register) -> None:
    """The Bench's hook for later waves (form/studies.py PROVIDERS)."""
    from ..studies import Study
    register(Study(
        id=ID, group="study", label="Strength",
        doc="Stress, displacement and a safety factor under the loads you define, with the discretisation error "
            "stated; also natural frequencies and buckling.",
        evidence=EVIDENCE,
        run=lambda ctx: run_all(ctx.st, ctx.p["id"], cancelled=getattr(ctx, "cancelled", None),
                                job_id=(getattr(ctx, "job", None) or {}).get("id") or ""),
        state_fn=lambda ctx: summary(ctx.st, ctx.p),
        needs=("step",), inputs=("geometry", "material", "supports and loads", "engine"),
        by="engine", app="strength", tool="strength_study", heavy=True, order=24))
