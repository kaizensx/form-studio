"""Clean a scan and reduce it within a stated error.

    clean(V, F)      the listed, safe repairs of form/meshrepair.py: fins and non-manifold edges, orientation, small
                     holes filled (and, with cap_planar, a flat opening such as the open underside of a scan),
                     loose debris dropped. Every repair is listed with its count.
    reduce(V, F, max_error_mm)
                     edge-collapse simplification that keeps a closed mesh closed (manifold3d's, Apache-2.0), with
                     its tolerance searched so that the deviation MEASURED both ways (form/meshrepair.deviation:
                     exact point-to-triangle distance on samples of each surface) stays within max_error_mm: the
                     tolerance is halved until it does, then grown back by bisection to the fewest triangles that
                     still hold the bound. The bound is on the samples measured, which the result states.
"""
from __future__ import annotations

import numpy as np


def clean(V, F, fill: bool = True, cap_planar: bool = False, drop_debris: bool = True) -> tuple:
    from ..meshrepair import repair
    W, G, repairs, top = repair(V, F, fill=fill, cap_planar=cap_planar, drop_debris=drop_debris)
    return W, G, {"repairs": repairs, "closed": bool(top.get("closed")), "boundary_loops": top.get("boundary_loops"),
                  "large_holes": top.get("large_holes"), "triangles": int(len(G))}


def reduce(V, F, max_error_mm: float, target: int | None = None) -> tuple:
    """(V, F, record): the fewest triangles found within max_error_mm (measured), or at least down to `target`."""
    from ..meshrepair import deviation, has_manifold
    if not has_manifold():
        return V, F, {"reduced": False, "why": "the simplifier is not installed here"}
    import manifold3d as m3
    man = m3.Manifold(m3.Mesh(vert_properties=np.asarray(V, np.float32), tri_verts=np.asarray(F, np.uint32)))
    if man.status() != m3.Error.NoError:
        return V, F, {"reduced": False, "why": "the mesh is not closed and manifold: clean it first (fill holes)"}
    n0 = int(len(F))
    tries = []

    def attempt(tol):
        s = man.simplify(float(tol)).to_mesh()
        W = np.asarray(s.vert_properties)[:, :3].astype(np.float64)
        G = np.asarray(s.tri_verts).astype(np.int64)
        dv = deviation(V, F, W, G, n=40000)
        tries.append({"tolerance_mm": round(float(tol), 5), "triangles": int(len(G)), "measured_max_mm": dv["max_mm"]})
        return W, G, dv
    tol = float(max_error_mm)
    best = None
    for _ in range(8):                                   # down until the measured deviation holds the bound
        W, G, dv = attempt(tol)
        if dv["max_mm"] <= max_error_mm:
            best = (tol, W, G, dv)
            break
        tol /= 2
    if best is None:
        return V, F, {"reduced": False, "why": f"no simplification held {max_error_mm:g} mm", "tries": tries}
    lo, hi = best[0], best[0] * 2
    for _ in range(4):                                   # back up toward the bound: fewer triangles
        if target and len(best[2]) <= target:
            break
        W, G, dv = attempt(hi)
        if dv["max_mm"] <= max_error_mm:
            best, lo, hi = (hi, W, G, dv), hi, hi * 2
        else:
            mid = (lo + hi) / 2
            W, G, dv = attempt(mid)
            if dv["max_mm"] <= max_error_mm:
                best, lo = (mid, W, G, dv), mid
            hi = mid
    tol, W, G, dv = best
    return W, G, {"reduced": True, "triangles_in": n0, "triangles": int(len(G)), "ratio": round(len(G) / max(n0, 1), 4),
                  "bound_mm": float(max_error_mm), "collapse_tolerance_mm": round(tol, 5), "deviation": dv,
                  "within_bound": dv["max_mm"] <= max_error_mm, "tries": tries,
                  "method": "edge collapse that keeps the mesh closed; the deviation is measured both "
                            "ways on samples, not assumed"}
