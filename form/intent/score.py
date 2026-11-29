"""The self-critique score: five axes, each 0-100 with what moved it, and the ranked fixes as edit_design ops.

    s = score.of(source, values, ctx, metrics=critique_metrics, section=section_props)
    s["axes"]["manufacturability"]  {"score", "evidence", "deductions": [{"why", "points"}], "unproven": [...]}
    s["overall"]                    mean of the axes that were scored
    s["fixes"]                      ranked: [{"rule", "ops", "safe", "why", "gain"}]

Axes and what each reads:
  manufacturability  the intent rules' rows for the process (form/intent/rules.py: specified limits) and, with
                     metrics, the thinnest walls against the process floor and sliver faces (computed on the solid).
  strength           proxies, not a stress result: R/T at inside corners (Stratasys: the stress concentration is high
                     below R/T = 0.5), sharp creases with no rounds at all, paper-thin wall share; the mid-height
                     section's second moment and section modulus are reported (computed) so an edit can be compared,
                     never scored alone. A strength study (strength_study) is the result; this is a prompt.
  aesthetics         symmetry, radius tiers (a consistent family of rounds), proportion near a classic ratio, sharp
                     edge share: judgement, evidence "heuristic".
  editability        literals still in the code (form/lift.py plan), operations per feature (form/codeops.py),
                     parameters with a doc: read from the text, "static".
  ergonomics         not scored: Form Studio has no sourced table of grip sizes or button forces yet. It says so.

Points are a ranking aid, never a verdict: every deduction names its cause, and the evidence class of each axis
is stated. Kernel-free; metrics and section come from the worker (critique.op_critique_metrics, op_section_props).
"""
from __future__ import annotations

AXES = ("manufacturability", "strength", "aesthetics", "editability", "ergonomics")
EVIDENCE = {"manufacturability": "specified limits, computed on the solid", "strength": "heuristic (proxies)",
            "aesthetics": "heuristic", "editability": "static", "ergonomics": "not scored"}
FLOOR = {"fdm": 0.8, "injection": 0.8, "cnc": 0.8, "sla": 0.5, "casting": 2.0}   # rules (Hubs) / purpose.PROCESSES
POINTS = {"fail": 25, "warn": 10}
DOMAIN_AXIS = {"corner": "strength", "snap": "strength"}


def _axis(score=100.0, evidence=""):
    return {"score": score, "evidence": evidence, "deductions": [], "unproven": []}


def shortfall(row: dict) -> float:
    """How far a row misses its limit, as a weight on its points: twice the relative miss, between 0.25 and 1 (a
    row with no number counts in full). So moving toward the limit is seen before the limit is reached."""
    m, lim = row.get("measured"), row.get("limit")
    if m is None or lim is None or abs(lim) < 1e-12:
        return 1.0
    return min(1.0, max(0.25, 2 * abs(lim - m) / abs(lim)))


def _take(ax, pts, why):
    ax["deductions"].append({"why": why, "points": round(pts, 1)})
    ax["score"] = max(0.0, ax["score"] - pts)


def editability(source: str, g: dict) -> dict:
    """Literals left, operations per feature, documented parameters (static)."""
    from .. import codeops, featureprog, lift
    ax = _axis(evidence=EVIDENCE["editability"])
    np_ = len(g.get("params") or {})
    try:
        sites = len(lift.plan(source)["sites"])
    except Exception:
        sites = 0
    if sites:
        share = sites / max(1, sites + np_)
        _take(ax, 40 * share, f"{sites} number(s) in the code could be parameters ({100 * share:.0f} % of the numbers)")
    heavy = []
    try:
        if featureprog.is_feature_design(source):
            for fid in featureprog.feature_ids(source):
                n = len([o for o in codeops.ops(source, fid) if o.get("kind") not in ("solid", "move")])
                if n > 3:
                    heavy.append((fid, n))
    except Exception:
        pass
    for fid, n in heavy[:5]:
        _take(ax, min(10, 2 * (n - 3)), f"feature {fid} does {n} operations (one feature, one idea)")
    undoc = [k for k, p in (g.get("params") or {}).items() if not p.get("doc") and p.get("group") == "interface"]
    if undoc:
        _take(ax, min(10, 2 * len(undoc)), f"{len(undoc)} interface parameter(s) without a doc: {', '.join(undoc[:4])}")
    ax["facts"] = {"params": np_, "literals_liftable": sites, "heavy_features": dict(heavy)}
    return ax


def of(source: str, values: dict | None, ctx, metrics: dict | None = None, section: dict | None = None,
       g: dict | None = None) -> dict:
    from . import graph as graph_mod
    from . import rules as rules_mod
    g = g or graph_mod.of(source)
    v = graph_mod.values_of(g, values)
    rows = rules_mod.check(g, v, ctx)
    axes = {a: _axis(evidence=EVIDENCE[a]) for a in AXES}
    for r in rows:
        ax = axes[DOMAIN_AXIS.get(r["domain"], "manufacturability")]
        if r["status"] in POINTS:
            _take(ax, POINTS[r["status"]] * shortfall(r), f"{r['rule']}: {r['text']}")
        elif r["status"] == "not_checked":
            ax["unproven"].append(f"{r['rule']}: {r['text']}")
    m = metrics or {}
    fixes = [dict(r["fix"], rule=r["rule"], status=r["status"]) for r in rows if r.get("fix")]
    walls = m.get("walls") or {}
    floor = FLOOR.get(ctx.process)
    if m:
        man, st, ae = axes["manufacturability"], axes["strength"], axes["aesthetics"]
        if floor and walls.get("p2_mm") is not None and walls["p2_mm"] < floor:
            _take(man, 25, f"thinnest walls (2nd percentile {walls['p2_mm']:g} mm) under the {floor:g} mm floor "
                           f"for {ctx.process} (computed on the solid)")
        if (m.get("sliver_faces") or 0) > 0:
            _take(man, min(10, 2 * m["sliver_faces"]), f"{m['sliver_faces']} sliver face(s) under 0.5 mm² (a "
                                                       "boolean that nearly missed)")
        med = walls.get("median_mm")
        rf = m.get("smallest_fillet_mm")
        sharp = m.get("sharp_edge_fraction")
        if med and rf is not None:
            rt = rf / med
            st["facts"] = {"r_over_t": round(rt, 3), "smallest_round_mm": rf, "median_wall_mm": med}
            ruled = any(r["rule"] == "corner.inside" and r["status"] in POINTS for r in rows)
            if rt < 0.5 and not ruled:                 # the parameter rule already counted this corner
                _take(st, 15 + 15 * (0.5 - rt) / 0.5, f"smallest round {rf:g} mm on a {med:g} mm median wall: R/T "
                                                      f"{rt:.2f} < 0.5 (Stratasys Direct, p. 6: high stress concentration)")
                fp = [k for k in g["roles"].get("fillet", []) if k in v and not g["params"][k]["frozen"]
                      and abs(float(v[k]) - rf) <= max(0.05, 0.05 * rf)]
                for k in fp:
                    if not any(f["param"] == k for f in fixes):
                        f = rules_mod._fix(g, k, 0.5 * med, "R/T = 0.5 at the smallest round (measured on the solid)", True)
                        fixes.append(dict(rules_mod.settle(f, v[k]), rule="corner.inside", status="warn",
                                          evidence="computed"))
        if sharp is not None and rf is None and sharp > 0.3:
            _take(st, 20, f"{100 * sharp:.0f} % of the edge length is a sharp crease and nothing is rounded: every "
                          "inside corner is a stress riser")
        if walls.get("thin_fraction"):
            _take(st, min(20, 400 * walls["thin_fraction"]), f"{100 * walls['thin_fraction']:.1f} % of the surface is "
                                                             "paper-thin (under 35 % of the median wall)")
        sym = m.get("symmetry") or {}
        best = max([x for x in sym.values() if isinstance(x, (int, float))] or [None]) if sym else None
        if best is not None and best < 0.6:
            _take(ae, 15 * (0.6 - best) / 0.6 + 5, f"mirror symmetry at best {best:.2f} (no plane of symmetry)")
        tiers = m.get("radius_tiers")
        if tiers is not None and tiers > 3:
            _take(ae, min(20, 5 * (tiers - 3)), f"{tiers} radius tiers: rounds that do not read as one family")
        if sharp is not None and sharp > 0.5 and ctx.purpose != "game":
            _take(ae, min(20, 40 * (sharp - 0.5)), f"{100 * sharp:.0f} % of the edges are sharp creases")
        rat = ((m.get("proportions") or {}).get("ratios") or [])
        off = [r for r in rat if r.get("off_pct", 0) > 15]
        if len(off) == len(rat) and rat:
            _take(ae, 5, "no proportion within 15 % of a classic ratio (" + ", ".join(
                f"{r['pair']} {r['ratio']:g}" for r in rat) + ")")
    else:
        for a in ("strength", "aesthetics"):
            axes[a]["score"] = None
            axes[a]["evidence"] = "not computed: no solid measured"
    if section:
        axes["strength"].setdefault("facts", {})["section"] = section
    axes["editability"] = editability(source, g)
    axes["ergonomics"] = {"score": None, "evidence": EVIDENCE["ergonomics"], "deductions": [],
                          "unproven": ["No sourced grip-size or button-force table: ergonomics is not scored."]}
    scored = [a["score"] for a in axes.values() if a["score"] is not None]
    for a in axes.values():
        if a["score"] is not None:
            a["score"] = round(a["score"], 1)
    sev = {"fail": 2, "warn": 1}
    fixes.sort(key=lambda f: (-(f.get("safe") is True), -sev.get(f.get("status"), 0), f["rule"]))
    for f in fixes:
        f["gain"] = POINTS.get(f.get("status"), 0)
    return {"axes": axes, "overall": round(sum(scored) / len(scored), 1) if scored else None, "rows": rows,
            "fixes": fixes, "context": ctx.public(),
            "note": "Points rank what to fix first; each deduction names its cause and evidence. Not a verdict."}


def validate_fixes(source: str, values: dict, fixes: list) -> list:
    """Mark a safe fix unsafe when the design's own constraints (preflight dry run) refuse the new value."""
    from .. import preflight
    base = {preflight.key(f) for f in preflight.check(source, values)["findings"] if f["severity"] == "error"}
    for f in fixes:
        if not f.get("safe"):
            continue
        nv = dict(values)
        for op in f["ops"]:
            nv[op["param"]] = op["value"]
        new = [x for x in preflight.check(source, nv)["findings"] if x["severity"] == "error" and preflight.key(x) not in base]
        if new:
            f["safe"] = False
            f["unsafe_why"] = "the design's own check refuses it: " + new[0]["message"][:160]
    return fixes


def combine_safe(fixes: list) -> dict:
    """One set of values for every safe fix (the first fix on a parameter wins)."""
    out: dict = {}
    for f in fixes:
        if f.get("safe"):
            for op in f["ops"]:
                out.setdefault(op["param"], op["value"])
    return out


# ---- kernel side: the section at mid-height ------------------------------------------------------------------

def section_props(shape, z: float | None = None) -> dict:
    """Area, second moments and least section modulus of the solid's cross-section at height z (mid-height by
    default), about the section's own centroid: computed on the B-rep (OCCT surface properties of the cut faces)."""
    from build123d import Keep, Plane
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    bb = shape.bounding_box()
    z = (bb.min.Z + bb.max.Z) / 2 if z is None else z
    below = shape.split(Plane.XY.offset(z), keep=Keep.BOTTOM)
    parts = [b for b in (below if isinstance(below, (list, tuple)) else [below]) if b is not None]
    if not parts:                                      # the split kept nothing (OCCT returns None, not an empty list)
        return {"z_mm": round(z, 3), "error": "the split at this height kept no solid", "evidence": "not computed"}
    faces = [f for b in parts for f in b.faces() if abs(f.center().Z - z) < 1e-4 and abs(f.normal_at().Z) > 0.999]
    if not faces:
        return {"z_mm": round(z, 3), "area_mm2": 0.0, "evidence": "computed"}
    props = GProp_GProps()
    for f in faces:
        BRepGProp.SurfaceProperties_s(f.wrapped, props)
    a = props.Mass()
    c = props.CentreOfMass()
    mat = props.MatrixOfInertia()
    ixx, iyy = mat.Value(1, 1), mat.Value(2, 2)      # about the centroid: integral of (y² + z²), z = 0 on the face
    fb = [f.bounding_box() for f in faces]
    cx = max(max(b.max.X for b in fb) - c.X(), c.X() - min(b.min.X for b in fb))
    cy = max(max(b.max.Y for b in fb) - c.Y(), c.Y() - min(b.min.Y for b in fb))
    sx = ixx / cy if cy > 1e-9 else None             # bending about X: fibre distance in Y
    sy = iyy / cx if cx > 1e-9 else None
    zs = [s for s in (sx, sy) if s]
    return {"z_mm": round(z, 3), "area_mm2": round(a, 3), "Ix_mm4": round(ixx, 2), "Iy_mm4": round(iyy, 2),
            "Sx_mm3": round(sx, 2) if sx else None, "Sy_mm3": round(sy, 2) if sy else None,
            "S_min_mm3": round(min(zs), 2) if zs else None, "evidence": "computed"}


def op_section_props(key, recipe_id, values, tol=0.05):
    from .. import kernel
    model = kernel._get_near(key, recipe_id, values, tol)
    try:
        return section_props(model["shape"])
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"[:200], "evidence": "not computed"}


KERNEL_OPS = {"intent_section": op_section_props}
