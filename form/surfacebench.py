"""Two Bench entries about the design's triangles:

  "Texture" (Design)       the texture feature the head carries (form/texturing.py), its textured export mesh
                           audited: closed, oriented, self-intersections, triangle quality. Current for the head's
                           geometry; never when the design carries no texture, with the call that puts one on.
  "Mesh quality" (Make)    the head's B-rep as a process-grade mesh (form/procmesh.py): watertight, conforming,
                           min angle, aspect, slivers and the deviation from the reference, with the OCCT start's
                           numbers beside them, and the mesh as STL. Keyed by the geometry.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

TEXTURE, MESHQ = "texture", "mesh_quality"


def _tdir(st, p) -> Path:
    d = st.dir(p["id"]) / "artifacts" / "texture"
    d.mkdir(parents=True, exist_ok=True)
    return d


def texture_summary(st, p: dict) -> dict:
    from .texturing import current
    cur = current(st, p)
    if not cur:
        return {"state": "never", "headline": "",
                "why": "No texture on this design: texture(project, kind=\"knurl\", depth=0.4, scale=2) puts one on "
                       "as a feature (or `form texture design`)."}
    f = _tdir(st, p) / f"{st.keys(p)['geometry'][:24]}.json"
    if f.is_file():
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
            return {"state": "current", "headline": r.get("headline", ""), "rev": r.get("rev"),
                    "evidence": "computed on the textured export mesh"}
        except (OSError, ValueError):
            pass
    return {"state": "never", "headline": "", "why": f"{cur.get('kind', 'A texture')} is on the design; its export mesh "
                                                     "has not been audited for this revision."}


def texture_run(st, pid: str) -> dict:
    from .texturing import export_audit
    p = st.load(pid)
    r = export_audit(st, p, _tdir(st, p), "stl")
    a = r["audit"]
    q = a["quality"]
    head = (f"{r['triangles']:,} triangles; " + ("printable: closed, oriented, no self-intersection" if a["printable"]
                                                  else "not printable as is: " + "; ".join(a["why_not"]))
            + f"; min angle {q['min_angle_deg']:.1f}°")
    rec = {"headline": head, "rev": p["head"], "ts": time.time(), "audit": a, "file": r.get("file"),
           "texture": r.get("texture")}
    (_tdir(st, p) / f"{st.keys(p)['geometry'][:24]}.json").write_text(json.dumps(rec, indent=1, default=float),
                                                                      encoding="utf-8")
    return {"headline": head, "evidence": "computed on the textured export mesh", "files": [r["file"]] if r.get("file") else [],
            "data": rec}


def mesh_run(st, pid: str, target_mm: float | None = None, chord_mm: float = 0.02) -> dict:
    from .procmesh import mesh_design
    p = st.load(pid)
    d = st.dir(pid) / "artifacts" / "procmesh"
    d.mkdir(parents=True, exist_ok=True)
    g = st.keys(p)["geometry"][:24]
    out = str(d / f"{g}-{target_mm or 'auto'}.stl")
    r = mesh_design(st, pid, target_mm=target_mm or 0.0, chord_mm=chord_mm, out=out)
    (d / "last.json").write_text(json.dumps({**r, "geometry": st.keys(p)["geometry"]}, indent=1, default=float),
                                 encoding="utf-8")
    return {"headline": r["headline"], "evidence": "computed on the mesh", "files": [out],
            "data": {k: r.get(k) for k in ("quality", "base_quality", "edge_vs_target", "deviation", "watertight",
                                           "target_mm", "chord_mm", "triangles", "brep")}}


def register_studies(register) -> None:
    from .studies import Study
    register(Study(
        id=TEXTURE, group="study", label="Texture",
        doc="The displacement texture the design carries as a feature (knurl, hex, leather, wood, carbon, brick, "
            "Voronoi, an image): its textured export mesh audited (closed, oriented, self-intersections, triangle "
            "quality). The STEP keeps the smooth body; STL, 3MF, OBJ, GLB and the stage carry the texture.",
        evidence="computed on the textured export mesh", run=lambda ctx: texture_run(ctx.st, ctx.p["id"]),
        state_fn=lambda ctx: texture_summary(ctx.st, ctx.p), inputs=("geometry (the texture's kind and parameters are in it)",),
        by="engine", app="", tool="texture", order=40, extra={"chapter": "design", "cli": "form texture design"}))
    register(Study(
        id=MESHQ, group="route", label="Mesh quality",
        doc="The B-rep as a process-grade mesh for texturing, lattices, slicing and FEA preparation: watertight, "
            "conforming across faces, near-equilateral, at a target edge length that shortens where it curves; min "
            "angle, aspect, slivers and the deviation from the surface, beside the kernel's own tessellation.",
        evidence="computed on the mesh", run=lambda ctx: mesh_run(ctx.st, ctx.p["id"]),
        inputs=("geometry", "target edge (1/60 of the part's size)", "chord 0.02 mm"), heavy=True,
        by="engine", app="", tool="mesh_quality", order=60, extra={"chapter": "make", "cli": "form mesh quality"}))
