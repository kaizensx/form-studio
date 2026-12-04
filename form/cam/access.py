"""What the setups of a plan cannot reach: every part of the design's surface no tool axis of the plan can see.

A 3-axis setup reaches a point of the surface when the point faces the tool (its normal is not turned away from the
tool axis) and nothing of the part stands above it along the axis: a ray from just off the surface, up the tool
axis, meets no triangle. A face on the stock's underside in a setup is the blank's own face and counts as reached.
Whatever no setup reaches is a feature this program does not make (an undercut, a pocket on another side, a hole
across the axis): it is reported with where it is, how big, and the setups that would reach it, and a plan with
such a feature never simulates as a pass. The stock simulation cannot see it: it looks down the tool axis only.

Whether a tool fits (a slot narrower than the cutter, a corner tighter than its radius) is not judged here: that
is leftover, which the simulation measures."""
from __future__ import annotations

import numpy as np

AXES = {"+Z": (0, 0, 1), "−Z": (0, 0, -1), "+X": (1, 0, 0), "−X": (-1, 0, 0), "+Y": (0, 1, 0), "−Y": (0, -1, 0)}
FACING = -0.02          # n·u above this faces the tool (a vertical wall is 0)
OFFSET = 0.05           # mm off the surface where the ray starts
MIN_AREA = 0.25         # mm²: a region smaller than this is tessellation noise at an edge, not a feature


def _reached(P, N, tri, up, base_tol: float = 1e-3) -> np.ndarray:
    from ..dfm import geom

    class _S:
        pass
    s = _S()
    s.tri = (tri[:, 0], tri[:, 1], tri[:, 2])
    u = np.asarray(up, float)
    u = u / (np.linalg.norm(u) or 1.0)
    d = N @ u
    pr = geom.Projection(s, u, cells=200)
    ok = d > FACING
    out = np.zeros(len(P), bool)
    if ok.any():
        out[ok] = ~pr.blocked(P[ok] + OFFSET * N[ok], sign=1.0, eps=1e-3)
    # the stock's underside in this setup is the blank's own face
    zmin = float((tri.reshape(-1, 3) @ u).min())
    out |= (d < -0.98) & (P @ u <= zmin + base_tol)
    return out


def _regions(P, A, mask, h: float) -> list:
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree
    idx = np.nonzero(mask)[0]
    if not len(idx):
        return []
    pairs = cKDTree(P[idx]).query_pairs(1.5 * h, output_type="ndarray")
    g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(idx), len(idx)))
    n, lab = connected_components(g, directed=False)
    return [idx[lab == k] for k in range(n)]


def analyse(tri, ups: list, holes: list | None = None, max_samples: int = 30000) -> dict:
    """{"regions": [{"at", "area_mm2", "size_mm", "faces", "hole", "reached_by"}], "area_mm2", "proposed_setups",
    "method"}: what none of `ups` reaches, and the fewest extra axis setups that reach it."""
    from .sim import surface_samples
    tri = np.asarray(tri, float).reshape(-1, 3, 3)
    pts = tri.reshape(-1, 3)
    diag = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))) or 1.0
    P, N, A, h = surface_samples((tri[:, 0], tri[:, 1], tri[:, 2]), max(0.3, diag / 150.0), max_samples=max_samples)
    reached = np.zeros(len(P), bool)
    for up in ups:
        reached |= _reached(P, N, tri, up)
    out = {"regions": [], "area_mm2": 0.0, "proposed_setups": [], "sample_spacing_mm": round(h, 4),
           "method": "surface samples; reached when the sample faces the tool axis and a ray from 0.05 mm off it up "
                     "the axis meets no part of the design (the blank's underside counts as reached); the stock "
                     "simulation looks down the tool axis only and cannot see what this lists"}
    if reached.all():
        return out
    axis_reach = {name: _reached(P, N, tri, u) for name, u in AXES.items()}
    regions = []
    for r in _regions(P, A, ~reached, h):
        area = float(A[r].sum())
        if area < MIN_AREA:
            continue
        c = (P[r] * A[r, None]).sum(axis=0) / area
        lo, hi = P[r].min(axis=0), P[r].max(axis=0)
        nmean = (N[r] * A[r, None]).sum(axis=0)
        by = [name for name, m in axis_reach.items() if m[r].mean() >= 0.95]
        reg = {"at": [round(float(v), 2) for v in c], "area_mm2": round(area, 2),
               "size_mm": [round(float(v), 2) for v in hi - lo],
               "faces": _looks(nmean), "reached_by": by, "_r": r}
        for hl in holes or []:
            ax = np.asarray(hl["axis"], float)
            ax = ax / (np.linalg.norm(ax) or 1.0)
            v = c - np.asarray(hl["at"], float)
            radial = float(np.linalg.norm(v - (v @ ax) * ax))
            if radial <= hl["d"] / 2 + 0.5 and abs(float(v @ ax)) <= hl["depth"] / 2 + 0.5:
                reg["hole"] = f"Ø{hl['d']:g} mm hole along {_axis_name(ax)}, {hl['depth']:g} mm deep"
                break
        regions.append(reg)
    regions.sort(key=lambda g: -g["area_mm2"])
    # the fewest axis setups that reach every region one of them can reach (greedy cover)
    todo = {i for i, g in enumerate(regions) if g["reached_by"]}
    prop = []
    while todo:
        best = max(AXES, key=lambda a: sum(1 for i in todo if a in regions[i]["reached_by"]))
        got = {i for i in todo if best in regions[i]["reached_by"]}
        if not got:
            break
        prop.append(best)
        todo -= got
    for g in regions:
        g.pop("_r")
        if not g["reached_by"]:
            g["note"] = "no 3-axis setup along X, Y or Z reaches all of it (an undercut: a tilted setup, 4/5-axis or another process)"
    out["regions"] = regions
    out["area_mm2"] = round(sum(g["area_mm2"] for g in regions), 2)
    out["proposed_setups"] = prop
    return out


def _axis_name(v) -> str:
    k = int(np.argmax(np.abs(v)))
    return "XYZ"[k] if abs(v[k]) > 0.99 else "(" + ", ".join(f"{x:.2f}" for x in v) + ")"


def _looks(n) -> str:
    L = float(np.linalg.norm(n))
    if L < 1e-9:
        return "faces all round (a bore or a closed recess)"
    v = n / L
    k = int(np.argmax(np.abs(v)))
    side = ("+" if v[k] > 0 else "−") + "XYZ"[k]
    return f"faces looking {side}" + ("" if abs(v[k]) > 0.9 else " and around")


def text(reg: dict) -> str:
    what = reg.get("hole") or reg["faces"]
    by = (" (reachable from " + " or ".join(reg["reached_by"]) + ")") if reg["reached_by"] else " (no axis setup reaches it)"
    return f"{what} at ({', '.join(f'{v:g}' for v in reg['at'])}), {reg['area_mm2']:g} mm²{by}"
