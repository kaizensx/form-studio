"""The Bench entry "Scan check" (Check): the attached scan against the head.

Current when a check is stored for the head's geometry and the newest attached scan; stale when either changed since;
never when no scan is attached, with the call that attaches one. Running it aligns the scan, maps its signed
deviation and its wall thickness (form/scan). The window draws the scan on the part coloured by its deviation, with
the scale, how it is known (the scan accuracy ASSUMED or given) and what it does not tell.
"""
from __future__ import annotations

ID = "scan_check"
LABEL = "Scan check"
EVIDENCE = "MEASURED from the scan; scan accuracy ASSUMED unless given"


def summary(st, p: dict) -> dict:
    from . import last, latest
    rec = latest(st, p)
    if rec is None:
        return {"state": "never", "headline": "", "empty": True,
                "why": "No scan is attached. Attach the scan of the made part in a conversation and ask your agent to "
                       "check it against the design."}
    r = last(st, p)
    if not r:
        return {"state": "never", "headline": "", "why": f"{rec['name']} is attached and not checked yet."}
    if r.get("geometry") == st.keys(p)["geometry"] and (r.get("scan") or {}).get("sha256") == rec["sha256"]:
        return {"state": "current", "headline": r.get("headline", ""), "rev": r.get("rev"),
                "evidence": r.get("evidence") or EVIDENCE}
    why = ("a newer scan is attached" if (r.get("scan") or {}).get("sha256") != rec["sha256"]
           else f"checked against r{r.get('rev')}; the design has changed since")
    return {"state": "stale", "headline": r.get("headline", ""), "rev": r.get("rev"), "why": why}


def run(st, pid: str) -> dict:
    from . import check
    r = check(st, pid)
    return {"headline": r["headline"], "evidence": r["evidence"],
            "detail": "; ".join(x["text"] for x in r.get("regions", [])[:3]),
            "data": {k: r.get(k) for k in ("deviation", "alignment", "uncertainty", "regions", "thickness", "scan")}}


def register_studies(register) -> None:
    from ..studies import Study
    register(Study(
        id=ID, group="study", label=LABEL,
        doc="A 3D scan of the made part against the design: aligned by its principal axes and point-to-plane ICP, its "
            "signed deviation on the part with the regions of extra and missing material, its wall thickness, with "
            "the uncertainty from the scan's accuracy, the alignment and the design's tessellation.",
        evidence=EVIDENCE, run=lambda ctx: run(ctx.st, ctx.p["id"]), state_fn=lambda ctx: summary(ctx.st, ctx.p),
        inputs=("geometry", "the attached scan (SHA-256)", "tolerance", "scan accuracy"),
        by="engine", app="scan", tool="scan_check", order=30, extra={"chapter": "check", "cli": "form scan check"}))
