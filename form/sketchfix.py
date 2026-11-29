"""Sketch repair and auto-constrain: a drawn or imported sketch (form/handsketch.py data) made clean, then fully
constrained with the design intent the drawing shows.

repair(sketch, tol) closes gaps up to tol (endpoints within tol become one point), removes zero-length and duplicate
edges, merges collinear segments that meet end to end, and reports self-intersections. It never moves a point by
more than tol, and every point it moves is listed with how far.

constrain(sketch, tol, angle_tol) adds what the geometry already shows within the tolerances, in order of intent:
coincident ends, horizontal and vertical lines, concentric centres, tangent joins, parallel and perpendicular lines,
equal lengths and radii, symmetry about the origin's axes (construction lines through a fixed origin point), a fixed
anchor, then dimensions (round values when a round value is within tol) until no degree of freedom is left. Each
candidate is kept only when the sketch still solves and the degrees of freedom drop (a redundant or conflicting one
is skipped and counted). The solved sketch is compared with the drawing: every point that moved is reported, and
those that moved more than tol are listed apart as moved_beyond_tol.

Plain Python over the numpy solver (form.sketch2d): no kernel is needed.
"""
from __future__ import annotations

import copy
import math

from . import handsketch as HS
from .sketch2d import SketchError

TOL = 0.05            # mm
ANGLE_TOL = 1.0       # degrees


def _bad(msg: str, hint: str = "") -> SketchError:
    return SketchError(msg, "sketch", hint)


def _tols(tol, angle_tol):
    if not (isinstance(tol, (int, float)) and math.isfinite(tol) and 0 < tol <= 5):
        raise _bad(f"tol must be a length above 0 and at most 5 mm, not {tol!r}.")
    if not (isinstance(angle_tol, (int, float)) and math.isfinite(angle_tol) and 0 < angle_tol <= 10):
        raise _bad(f"angle_tol must be above 0 and at most 10 degrees, not {angle_tol!r}.")
    return float(tol), float(angle_tol)


def _dof(d: dict) -> tuple[bool, int, str]:
    s = HS.solve(d)
    return s["ok"], (s["dof"] if s["ok"] else -1), s.get("error", "")


# ── repair ─────────────────────────────────────────────────────────────────

def _compact(d: dict, keep_pts: set | None = None) -> dict:
    """Drop points nothing uses; renumber entities' and constraints' point indices."""
    used = {j for e in d["entities"] for j in e["p"]} | set(d["fixed"]) | {j for c in d["constraints"] for j in c.get("p") or []}
    if keep_pts:
        used |= keep_pts
    order = sorted(used)
    new = {o: i for i, o in enumerate(order)}
    d["points"] = [d["points"][o] for o in order]
    d["fixed"] = sorted({new[j] for j in d["fixed"]})
    for e in d["entities"]:
        e["p"] = [new[j] for j in e["p"]]
    for c in d["constraints"]:
        if c.get("p"):
            c["p"] = [new[j] for j in c["p"]]
    return d


def _drop_entities(d: dict, gone: set, report: list) -> None:
    if not gone:
        return
    new, k = {}, 0
    for i in range(len(d["entities"])):
        if i not in gone:
            new[i] = k
            k += 1
    keep = []
    for c in d["constraints"]:
        es = c.get("e") or []
        if any(j in gone for j in es):
            report.append({"constraint": c["k"], "why": "it named an edge that was removed"})
            continue
        if es:
            c["e"] = [new[j] for j in es]
        keep.append(c)
    d["constraints"] = keep
    d["entities"] = [e for i, e in enumerate(d["entities"]) if i not in gone]


def _merge_points(d: dict, tol: float, moved: list, notes: list) -> int:
    """Endpoints within tol become one point (the gap closed): union by distance, the group's mean kept, unless that
    would move one of them more than tol (then it is reported, not merged). A fixed point stays put."""
    P = d["points"]
    n = len(P)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    centres = {e["p"][0] for e in d["entities"] if e["k"] in ("circle", "arc")}
    for i in range(n):
        for j in range(i + 1, n):
            if math.dist(P[i], P[j]) <= tol and (i in centres) == (j in centres):
                parent[root(i)] = root(j)
    groups: dict = {}
    for i in range(n):
        groups.setdefault(root(i), []).append(i)
    remap, merged = {}, 0
    for g in groups.values():
        if len(g) < 2:
            continue
        fx = [i for i in g if i in d["fixed"]]
        at = P[fx[0]] if fx else [sum(P[i][0] for i in g) / len(g), sum(P[i][1] for i in g) / len(g)]
        far = max(math.dist(P[i], at) for i in g)
        if far > tol or len(fx) > 1:
            notes.append({"points": g, "why": f"close together but merging would move one {far:.4g} mm (> tol)"})
            continue
        keep = min(g)
        for i in g:
            mv = math.dist(P[i], at)
            if mv > 1e-12:
                moved.append({"point": i, "by_mm": round(mv, 6), "why": "gap closed"})
            remap[i] = keep
        P[keep] = [at[0], at[1]]
        merged += len(g) - 1
    for e in d["entities"]:
        e["p"] = [remap.get(j, j) for j in e["p"]]
    for c in d["constraints"]:
        if c.get("p"):
            c["p"] = [remap.get(j, j) for j in c["p"]]
    d["fixed"] = sorted({remap.get(j, j) for j in d["fixed"]})
    d["constraints"] = [c for c in d["constraints"] if not (c["k"] == "coincident" and len(set(c.get("p") or [])) < 2)]
    return merged


def _seg_x(a, b, c, e, eps=1e-9):
    """The crossing point of segments a-b and c-e, or None. Touching only at shared ends is not a crossing."""
    r = (b[0] - a[0], b[1] - a[1])
    s = (e[0] - c[0], e[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < eps:
        return None
    t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    if 1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6:
        return (a[0] + t * r[0], a[1] + t * r[1])
    return None


def _polyline(d: dict, i: int, n: int = 24) -> list:
    e, P = d["entities"][i], d["points"]
    if e["k"] == "line":
        return [P[e["p"][0]], P[e["p"][1]]]
    c = P[e["p"][0]]
    if e["k"] == "circle":
        r = e["r"]
        return [(c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]
    s, t = P[e["p"][1]], P[e["p"][2]]
    r = math.dist(c, s)
    a0, a1 = math.atan2(s[1] - c[1], s[0] - c[0]), math.atan2(t[1] - c[1], t[0] - c[0])
    if a1 <= a0:
        a1 += 2 * math.pi
    return [(c[0] + r * math.cos(a0 + (a1 - a0) * k / n), c[1] + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]


def intersections(d: dict) -> list:
    """Edges of the profile that cross each other (not at a shared end): [{"entities": [i, j], "at": [x, y]}]."""
    out = []
    prof = [i for i, e in enumerate(d["entities"]) if not e.get("construction")]
    polys = {i: _polyline(d, i) for i in prof}
    for a in range(len(prof)):
        for b in range(a + 1, len(prof)):
            i, j = prof[a], prof[b]
            hit = None
            for p0, p1 in zip(polys[i][:-1], polys[i][1:]):
                for q0, q1 in zip(polys[j][:-1], polys[j][1:]):
                    hit = _seg_x(p0, p1, q0, q1)
                    if hit:
                        break
                if hit:
                    break
            if hit:
                out.append({"entities": [i, j], "at": [round(hit[0], 4), round(hit[1], 4)]})
    return out


def repair(sketch: dict, tol: float = TOL, angle_tol: float = ANGLE_TOL) -> dict:
    """The sketch repaired and what was done: {"sketch", "changes": {...}, "moved", "self_intersections", "dof"}."""
    tol, angle_tol = _tols(tol, angle_tol)
    d = copy.deepcopy(HS.check(sketch))
    ok0, dof0, _ = _dof(d)
    moved, notes, dropped = [], [], []
    ch = {"gaps_closed": 0, "zero_length_removed": 0, "duplicates_removed": 0, "collinear_merged": 0}
    ch["gaps_closed"] = _merge_points(d, tol, moved, notes)
    P = d["points"]
    # zero-length edges: a line whose ends are one point, an arc with no sweep or no radius
    gone = set()
    for i, e in enumerate(d["entities"]):
        if e["k"] == "line" and (e["p"][0] == e["p"][1] or math.dist(P[e["p"][0]], P[e["p"][1]]) <= tol):
            gone.add(i)
        elif e["k"] == "arc" and (e["p"][1] == e["p"][2] or math.dist(P[e["p"][0]], P[e["p"][1]]) <= tol):
            gone.add(i)
    ch["zero_length_removed"] = len(gone)
    # a zero-length line's two ends are one place: join them so the lines either side still meet
    for i in gone:
        e = d["entities"][i]
        if e["k"] == "line" and e["p"][0] != e["p"][1]:
            a, b = e["p"]
            mv = math.dist(P[a], P[b])
            if mv > 1e-12:
                moved.append({"point": b, "by_mm": round(mv, 6), "why": "joined across a zero-length edge"})
            for f in d["entities"]:
                f["p"] = [a if j == b else j for j in f["p"]]
            for c in d["constraints"]:
                if c.get("p"):
                    c["p"] = [a if j == b else j for j in c["p"]]
    _drop_entities(d, gone, dropped)
    # duplicates: the same edge twice (either direction), a circle twice
    seen, gone = {}, set()
    for i, e in enumerate(d["entities"]):
        if e["k"] == "line":
            key = ("line", frozenset(e["p"]), bool(e.get("construction")))
        elif e["k"] == "circle":
            key = ("circle", e["p"][0], round(e["r"] / tol), bool(e.get("construction")))
        else:
            key = ("arc", tuple(e["p"]), bool(e.get("construction")))
        if key in seen:
            gone.add(i)
        else:
            seen[key] = i
    ch["duplicates_removed"] = len(gone)
    _drop_entities(d, gone, dropped)
    # collinear segments meeting end to end at a point nothing else uses: one line
    while True:
        P = d["points"]
        deg: dict = {}
        for i, e in enumerate(d["entities"]):
            for j in e["p"]:
                deg.setdefault(j, []).append(i)
        held = {j for c in d["constraints"] for j in c.get("p") or []} | set(d["fixed"])
        held_e = {j for c in d["constraints"] for j in c.get("e") or []}
        done = False
        for j, es in deg.items():
            if len(es) != 2 or j in held or any(i in held_e for i in es):
                continue
            a, b = (d["entities"][i] for i in es)
            if a["k"] != "line" or b["k"] != "line" or bool(a.get("construction")) != bool(b.get("construction")):
                continue
            pa = a["p"][0] if a["p"][1] == j else a["p"][1]
            pb = b["p"][0] if b["p"][1] == j else b["p"][1]
            u = (P[j][0] - P[pa][0], P[j][1] - P[pa][1])
            w = (P[pb][0] - P[j][0], P[pb][1] - P[j][1])
            ang = math.degrees(abs(math.atan2(u[0] * w[1] - u[1] * w[0], u[0] * w[0] + u[1] * w[1])))
            L = math.dist(P[pa], P[pb])
            off = abs((P[pb][0] - P[pa][0]) * (P[pa][1] - P[j][1]) - (P[pa][0] - P[j][0]) * (P[pb][1] - P[pa][1])) / L if L else 0
            if ang <= angle_tol and off <= tol:
                if off > 1e-12:
                    moved.append({"point": j, "by_mm": round(off, 6), "why": "collinear segments merged (point removed)"})
                a["p"] = [pa, pb] if a["p"][0] == pa else [pb, pa]
                _drop_entities(d, {es[1]}, dropped)
                ch["collinear_merged"] += 1
                done = True
                break
        if not done:
            break
    _compact(d)
    ok1, dof1, err = _dof(d)
    out = {"ok": ok1, "sketch": d, "changes": ch, "moved": moved, "moved_beyond_tol": [m for m in moved if m["by_mm"] > tol],
           "self_intersections": intersections(d), "dof": {"before": dof0 if ok0 else None, "after": dof1 if ok1 else None},
           "tol_mm": tol, "angle_tol_deg": angle_tol, "evidence": "computed from the sketch's points"}
    if notes:
        out["not_merged"] = notes
    if dropped:
        out["constraints_dropped"] = dropped
    if not ok1:
        out["error"] = err
    s = HS.solve(d)
    out["closed"] = bool(s.get("closed"))
    return out


# ── auto-constrain ─────────────────────────────────────────────────────────

def nice(v: float, tol: float) -> float:
    """The roundest value within tol of v (1, 0.5, 0.1, 0.05, 0.01 mm steps), else v to 0.001."""
    for step in (10.0, 5.0, 1.0, 0.5, 0.1, 0.05, 0.01):
        r = round(v / step) * step
        if abs(r - v) <= tol:
            return round(r, 6)
    return round(v, 3)


def _dir(P, e):
    a, b = P[e["p"][0]], P[e["p"][1]]
    return (b[0] - a[0], b[1] - a[1])


def _ang(u, w) -> float:
    """Angle between two directions, 0..90 degrees, for lines (sense ignored)."""
    c = abs(u[0] * w[0] + u[1] * w[1]) / ((math.hypot(*u) * math.hypot(*w)) or 1)
    return math.degrees(math.acos(min(1.0, c)))


def constrain(sketch: dict, tol: float = TOL, angle_tol: float = ANGLE_TOL, dimensions: bool = True,
              name_dims: bool = True, symmetry: bool = True) -> dict:
    """The sketch with constraints inferred (and dimensions until fully constrained) and the report:
    {"ok", "sketch", "added": [...], "skipped": {...}, "dof": {"before", "after"}, "moved", "moved_beyond_tol"}."""
    tol, angle_tol = _tols(tol, angle_tol)
    d = copy.deepcopy(HS.check(sketch))
    ok0, dof0, err0 = _dof(d)
    if not ok0:
        raise _bad(f"The sketch does not solve as it is: {err0}", "Run repair_sketch first, or remove the conflicting constraint.")
    orig = [list(p) for p in d["points"]]
    P = d["points"]
    E = d["entities"]
    added, skipped = [], {"redundant": 0, "conflicting": 0}
    have = {(c["k"], tuple(c.get("e") or []), tuple(c.get("p") or [])) for c in d["constraints"]}
    state = {"dof": dof0}

    def tryc(c: dict, why: str) -> bool:
        key = (c["k"], tuple(c.get("e") or []), tuple(c.get("p") or []))
        if key in have:
            return False
        d["constraints"].append(c)
        ok, dof, _ = _dof(d)
        if not ok or dof >= state["dof"]:
            d["constraints"].pop()
            skipped["conflicting" if not ok else "redundant"] += 1
            return False
        have.add(key)
        state["dof"] = dof
        added.append({**{k: v for k, v in c.items() if k in ("k", "e", "p", "value", "name")}, "why": why, "dof_after": dof})
        return True

    lines = [i for i, e in enumerate(E) if e["k"] == "line" and not e.get("construction")]
    rounds = [i for i, e in enumerate(E) if e["k"] in ("circle", "arc") and not e.get("construction")]
    # 1 coincident: distinct points at one place (repair merges them; a sketch that keeps them gets the constraint)
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            if math.dist(P[i], P[j]) <= tol:
                tryc({"k": "coincident", "p": [i, j]}, f"ends {math.dist(P[i], P[j]):.3g} mm apart")
    # 2 horizontal / vertical
    for i in lines:
        u = _dir(P, E[i])
        a = math.degrees(math.atan2(abs(u[1]), abs(u[0])))
        if a <= angle_tol:
            tryc({"k": "horizontal", "e": [i]}, f"{a:.3g}° off horizontal")
        elif 90 - a <= angle_tol:
            tryc({"k": "vertical", "e": [i]}, f"{90 - a:.3g}° off vertical")
    # 3 concentric: centres at one place
    for a in range(len(rounds)):
        for b in range(a + 1, len(rounds)):
            ca, cb = E[rounds[a]]["p"][0], E[rounds[b]]["p"][0]
            if ca != cb and math.dist(P[ca], P[cb]) <= tol:
                tryc({"k": "coincident", "p": [ca, cb]}, "concentric")
    # 4 tangent: a line or arc meeting an arc at its end along the arc's tangent
    for r in [i for i in rounds if E[i]["k"] == "arc"]:
        c, s, t = E[r]["p"]
        for i, e in enumerate(E):
            if i == r or e.get("construction") or e["k"] == "circle":
                continue
            shared = ({s, t} & set(e["p"][-2:] if e["k"] == "arc" else e["p"]))
            for q in shared:
                rad = (P[q][0] - P[c][0], P[q][1] - P[c][1])
                if e["k"] == "line":
                    other = _dir(P, e)
                    if abs(90 - _ang(rad, other)) <= angle_tol:
                        tryc({"k": "tangent", "e": [i, r]}, "line meets the arc along its tangent")
                else:
                    c2 = e["p"][0]
                    rad2 = (P[q][0] - P[c2][0], P[q][1] - P[c2][1])
                    if _ang(rad, rad2) <= angle_tol and i < r:
                        tryc({"k": "tangent", "e": [i, r]}, "arcs meet along one tangent")
    # 5 parallel / perpendicular, between lines not already horizontal or vertical
    hv = {c["e"][0] for c in d["constraints"] if c["k"] in ("horizontal", "vertical")}
    for a in range(len(lines)):
        for b in range(a + 1, len(lines)):
            i, j = lines[a], lines[b]
            if i in hv and j in hv:
                continue
            g = _ang(_dir(P, E[i]), _dir(P, E[j]))
            if g <= angle_tol:
                tryc({"k": "parallel", "e": [i, j]}, f"{g:.3g}° apart")
            elif 90 - g <= angle_tol:
                tryc({"k": "perpendicular", "e": [i, j]}, f"{90 - g:.3g}° off square")
    # 6 equal: lengths, then radii (each to the first of its group)
    def rlen(i):
        e = E[i]
        return math.dist(P[e["p"][0]], P[e["p"][1]]) if e["k"] == "line" else (e["r"] if e["k"] == "circle" else math.dist(P[e["p"][0]], P[e["p"][1]]))
    for group in (lines, rounds):
        firsts: list = []
        for i in group:
            ref = next((f for f in firsts if abs(rlen(f) - rlen(i)) <= tol), None)
            if ref is None:
                firsts.append(i)
            else:
                tryc({"k": "equal", "e": [ref, i]}, f"lengths {rlen(ref):.4g} and {rlen(i):.4g} mm")
    # 7 symmetry about the origin's axes, the origin a fixed point
    origin = None

    def origin_pt():
        nonlocal origin
        if origin is None:
            at = next((i for i, p in enumerate(P) if math.hypot(*p) <= tol), None)
            if at is None:
                P.append([0.0, 0.0])
                orig.append([0.0, 0.0])
                at = len(P) - 1
            d["fixed"] = sorted(set(d["fixed"]) | {at})
            origin = at
            ok, dof, _ = _dof(d)
            state["dof"] = dof
            added.append({"k": "fix", "p": [at], "why": "the origin", "dof_after": dof})
        return origin
    if symmetry and P and state["dof"] > 0:
        ext = max(max(abs(p[0]), abs(p[1])) for p in P) or 10.0
        for axis in ("y", "x"):         # mirror across the Y axis (x -> -x), then across the X axis
            k = 0 if axis == "y" else 1
            pairs = []
            used = set()
            for i in range(len(P)):
                if P[i][k] <= tol or i in used:
                    continue
                m = [P[i][0], P[i][1]]
                m[k] = -m[k]
                j = next((j for j in range(len(P)) if j != i and j not in used and math.dist(P[j], m) <= tol), None)
                if j is not None:
                    pairs.append((i, j))
                    used |= {i, j}
            if not pairs:
                continue
            o = origin_pt()
            P.append([0.0, round(ext, 3)] if axis == "y" else [round(ext, 3), 0.0])
            orig.append(list(P[-1]))
            E.append({"k": "line", "p": [o, len(P) - 1], "construction": True})
            ax = len(E) - 1
            d["constraints"].append({"k": "vertical" if axis == "y" else "horizontal", "e": [ax]})
            d["constraints"].append({"k": "length", "e": [ax], "value": round(ext, 3)})
            ok, dof, _ = _dof(d)
            state["dof"] = dof
            added.append({"k": "construction_axis", "e": [ax], "why": f"symmetry across the {axis.upper()} axis",
                          "dof_after": dof})
            for i, j in pairs:
                tryc({"k": "symmetric", "p": [i, j], "e": [ax]}, f"mirror pair across the {axis.upper()} axis")
            for i in range(len(P) - 1):
                if abs(P[i][k]) <= tol and i != o and any(i in e["p"] for e in E[:ax]):
                    tryc({"k": "on", "p": [i], "e": [ax]}, f"on the {axis.upper()} axis")
    # 8 an anchor: a fixed point
    if not d["fixed"] and state["dof"] > 0 and P:
        origin_pt()                                 # a point at the origin is fixed; else a fixed origin point is added
    # 9 dimensions until fully constrained
    if dimensions and state["dof"] > 0:
        n_dim = [0]

        def nm(base):
            if not name_dims:
                return ""
            n_dim[0] += 1
            names = {c.get("name") for c in d["constraints"]}
            k = n_dim[0]
            while f"{base}{k}" in names:
                k += 1
            return f"{base}{k}"

        def trydim(c, why):
            c["name"] = nm({"length": "len", "radius": "r", "diameter": "dia", "hdist": "x", "vdist": "y"}[c["k"]])
            if not c["name"]:
                c.pop("name")
            if not tryc(c, why):
                n_dim[0] -= 1
        for i in rounds:
            e = E[i]
            if e["k"] == "circle":
                trydim({"k": "diameter", "e": [i], "value": nice(2 * e["r"], tol)}, "diameter")
            else:
                trydim({"k": "radius", "e": [i], "value": nice(math.dist(P[e["p"][0]], P[e["p"][1]]), tol)}, "radius")
        for i in sorted(lines, key=lambda i: -rlen(i)):
            if state["dof"] == 0:
                break
            trydim({"k": "length", "e": [i], "value": nice(rlen(i), tol)}, "length")
        o = origin if origin is not None else (d["fixed"][0] if d["fixed"] else None)
        if o is not None:
            for i in range(len(P)):
                if state["dof"] == 0:
                    break
                if i == o:
                    continue
                for k, kind in ((0, "hdist"), (1, "vdist")):
                    v = P[i][k] - P[o][k]
                    if abs(v) > tol:
                        trydim({"k": kind, "p": [o, i], "value": nice(v, tol)}, "position from the origin")
                    else:
                        tryc({"k": kind, "p": [o, i], "value": 0.0}, "on the origin's axis")
    s = HS.solve(d)
    if not s["ok"]:
        raise _bad(f"The constrained sketch did not solve: {s['error']}", "Nothing was changed.")
    moved = []
    for i, (p, q) in enumerate(zip(orig, s["points"])):
        dd = math.dist(p, q)
        if dd > 1e-6:
            moved.append({"point": i, "from": [round(p[0], 6), round(p[1], 6)], "to": q, "by_mm": round(dd, 6)})
    d["points"] = [list(p) for p in s["points"]]
    return {"ok": True, "sketch": d, "added": added, "skipped": skipped,
            "dof": {"before": dof0, "after": s["dof"]}, "fully_constrained": s["fully_constrained"],
            "moved": moved, "moved_beyond_tol": [m for m in moved if m["by_mm"] > tol],
            "max_move_mm": round(max((m["by_mm"] for m in moved), default=0.0), 6),
            "closed": s["closed"], "tol_mm": tol, "angle_tol_deg": angle_tol,
            "evidence": "inferred from the drawn geometry within the tolerances; solved by form.sketch2d"}


# ── DXF profile to a sketch ────────────────────────────────────────────────

def from_dxf(path: str, scale: float = 1.0) -> dict:
    """A DXF's LINE, ARC, CIRCLE and straight LWPOLYLINE/POLYLINE segments as sketch data on XY (no point merged:
    repair does that and says so). Bulged polyline segments become arcs. Other entity kinds are listed as skipped."""
    import ezdxf
    try:
        doc = ezdxf.readfile(path)
    except (OSError, ezdxf.DXFError) as e:
        raise _bad(f"Not a readable DXF: {e}") from e
    d = HS.empty({"datum": "XY", "offset": 0})
    pts, ents, skipped = d["points"], d["entities"], {}

    def pt(x, y):
        pts.append([round(float(x) * scale, 9), round(float(y) * scale, 9)])
        return len(pts) - 1

    def arc_pts(cx, cy, r, a0, a1):
        c = pt(cx, cy)
        s = pt(cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
        e = pt(cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
        ents.append({"k": "arc", "p": [c, s, e]})

    def bulge_arc(p0, p1, b):
        # the arc from p0 to p1 with bulge b (tan of a quarter of the sweep; positive counter-clockwise)
        th = 4 * math.atan(b)
        ch = math.dist(p0, p1)
        r = ch / (2 * math.sin(abs(th) / 2))
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        h = math.sqrt(max(0.0, r * r - (ch / 2) ** 2)) * (1 if abs(th) < math.pi else -1)
        ux, uy = (p1[0] - p0[0]) / ch, (p1[1] - p0[1]) / ch
        sgn = 1 if b > 0 else -1
        cx, cy = mx - sgn * uy * h, my + sgn * ux * h
        s, e = (p0, p1) if b > 0 else (p1, p0)
        c = pt(cx, cy)
        ents.append({"k": "arc", "p": [c, pt(*s), pt(*e)]})
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "LINE":
            a, b = e.dxf.start, e.dxf.end
            ents.append({"k": "line", "p": [pt(a.x, a.y), pt(b.x, b.y)]})
        elif t == "CIRCLE":
            c = e.dxf.center
            ents.append({"k": "circle", "p": [pt(c.x, c.y)], "r": float(e.dxf.radius) * scale})
        elif t == "ARC":
            c = e.dxf.center
            arc_pts(c.x, c.y, float(e.dxf.radius), float(e.dxf.start_angle), float(e.dxf.end_angle))
        elif t in ("LWPOLYLINE", "POLYLINE"):
            if t == "LWPOLYLINE":
                vs = [(v[0], v[1], v[4]) for v in e.get_points("xyseb")]
                closed = e.closed
            else:
                vs = [(v.dxf.location.x, v.dxf.location.y, v.dxf.bulge) for v in e.vertices]
                closed = e.is_closed
            n = len(vs)
            for k in range(n if closed else n - 1):
                x0, y0, b = vs[k]
                x1, y1, _ = vs[(k + 1) % n]
                if abs(b) > 1e-9:
                    bulge_arc((x0, y0), (x1, y1), b)
                else:
                    ents.append({"k": "line", "p": [pt(x0, y0), pt(x1, y1)]})
        else:
            skipped[t] = skipped.get(t, 0) + 1
    if not ents:
        raise _bad("The DXF has no lines, arcs or circles to make a sketch from.", "Export the outline as LINE/ARC/LWPOLYLINE.")
    d["skipped"] = skipped
    return d


def _strip(d: dict) -> dict:
    return {k: d[k] for k in ("plane", "points", "fixed", "entities", "constraints")}


def import_profile(path: str, tol: float = TOL, angle_tol: float = ANGLE_TOL, scale: float = 1.0) -> dict:
    """A DXF profile read, repaired and constrained: the sketch edit_sketch or add_feature takes, with both reports."""
    raw = from_dxf(path, scale)
    skipped = raw.pop("skipped", {})
    rep = repair(raw, tol, angle_tol)
    con = constrain(rep["sketch"], tol, angle_tol)
    return {"sketch": _strip(con["sketch"]), "repair": {k: v for k, v in rep.items() if k != "sketch"},
            "constrain": {k: v for k, v in con.items() if k != "sketch"}, "skipped_entities": skipped}
