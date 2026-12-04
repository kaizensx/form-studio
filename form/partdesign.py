"""A design as a native FreeCAD PartDesign feature tree (.FCStd): editable history, not a baked solid.

    export(st, p, out=None, edit=None)  ->  the .FCStd, the script that made it, and a report of every feature

How it works:

1. The kernel builds the design once more with every hand feature watched (op `partdesign_plan`, in the worker):
   each call of form/handsketch.py (extrude, cut, revolve) and form/handfeat.py (fillet, chamfer, hole, pattern,
   shell) is recorded with the arguments it ran with, and the solid after every feature is written as a B-rep file.
   Which arguments are parameters is read from the feature's source (`v["fillet_1_r"]`: bindings()).
2. Each feature becomes PartDesign: a sketch (Sketcher geometry, its constraints and its named dimensions) and a Pad,
   Pocket, Revolution or Groove; a Fillet or Chamfer on the edges it picked; a Hole (with the ISO size and fit when
   FreeCAD's table gives the same diameter); a LinearPattern or PolarPattern of the feature it repeats; a Thickness
   for a shell. A feature written as free code goes through form/partdesign_routes.py: rounded and bevelled edges
   become a Fillet or Chamfer on those edges, and each piece it added or cut a sketch and a Pad or Pocket (a prism,
   or through all), a Revolution or Groove (about any axis, or a revolved tool the solid trims) or a Loft between
   two caps (the sketches are editable; their sizes are not bound to the parameters).
3. The parameters go into a Spreadsheet ("Params"), one aliased cell each, and every feature size taken directly
   from a parameter is an expression on its cell, so editing the cell edits the model as the parameter does here.
   The sheet is written only when some parameter drives a feature; its Drives column says which.
4. freecadcmd runs the script (form/partdesign_fc.py after the plan) twice. The checked run builds the Body step by
   step, checks each step against Form Studio's solid for it, and takes out a native feature that does not
   recompute to that solid. Strict (the default): a step with no native form is refused, with the construction to
   use, and no file is written. Not strict: that step, or only its leftover piece, goes in frozen (a Boolean whose
   tool is a baked solid, in the one Body, never a second Body). The kept run replays what the checked run kept,
   with any solid it needs inside the script, and saves the .FCStd (and any edited states next to it): the script
   rebuilds them with FreeCAD alone. Only features that recomputed to the expected solid are reported editable. The
   report gives volume, bounding box and face count of both solids, the deviation, and a lint of the file (one Body
   with a solid, one solid, its Tip, nothing baked).

FreeCAD's topological naming is still fragile: a fillet, chamfer or thickness names edges and faces (Edge12, Face3)
of the solid before it. They are found by geometry on FreeCAD's own recomputed solid, so they are right for the
exported values; after an edit that changes the topology before them, FreeCAD may attach them elsewhere or fail.

Nothing here imports OCCT at module level; op_partdesign_plan runs in the kernel worker.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

try:
    import fcntl
except ImportError:                                     # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:                                     # not Windows
    msvcrt = None

HAND_CALLS = {"handsketch": ("extrude", "revolve"), "handfeat": ("fillet", "chamfer", "hole", "pattern", "shell"),
              "handmore": ("sweep", "loft", "rib", "mirror", "draft", "move_face", "thicken", "boolean", "split",
                           "variable_fillet", "datum_plane", "datum_axis")}
# features PartDesign has no equivalent for: frozen (or decomposed into Pad/Pocket when the step is a prism), with why
NO_PD = {"handmore.rib": "PartDesign has no rib feature",
         "handmore.move_face": "PartDesign has no move/offset-face feature",
         "handmore.thicken": "PartDesign's Thickness hollows a solid; it does not thicken a surface",
         "handmore.boolean": "the bodies are one design's solids, not PartDesign Bodies",
         "handmore.split": "PartDesign has no split (it is Part workbench's Slice)",
         "handmore.variable_fillet": "PartDesign's Fillet has one radius; a variable radius has no equivalent",
         "handmore.datum_axis": "a datum axis changes no solid"}
TIMEOUT = 600.0
FINAL_TOL = 1e-3      # the saved file's solid against Form Studio's (symmetric difference / volume) for a success
NOT_STRICT = ("strict=False (MCP) or --not-strict (CLI: form export fcstd <project> --not-strict) writes the file "
              "as before strict became the default: steps with no native form go in as frozen solids (a Boolean "
              "whose tool is a baked solid), and the report names each one")
STATE_KEYS = ("file", "values")      # one entry of states=[...]: a .FCStd name and {parameter: value}
MARK = "FreeCAD PartDesign export written by Form Studio"   # the first comment line of every export script
TOPONAMING = ("FreeCAD's topological naming is still fragile: fillets, chamfers and thicknesses name edges and faces "
              "of the solid before them (Edge12, Face3). They were found by geometry on FreeCAD's own recomputed "
              "solid, so they are right for these values; after an edit that changes the topology before them FreeCAD "
              "may attach them to other edges or fail to recompute.")
FIT = {"close": "Fine", "normal": "Medium", "loose": "Coarse"}


# ---- reading the source: which arguments of a hand call are parameters ----------------------------------------------

def _sig(mod: str, fn: str):
    from . import handfeat, handmore, handsketch
    return inspect.signature(getattr({"handfeat": handfeat, "handsketch": handsketch, "handmore": handmore}[mod], fn))


def bindings(source: str) -> dict:
    """{feature id: {"call": "handfeat.fillet", "args": {argument name: parameter key}}} for every feature method that
    makes exactly one hand call, read from the source (no kernel). An argument counts only when it is v["key"]."""
    from . import featureprog
    try:
        tree = ast.parse(featureprog.strip_partial(source or ""))
    except SyntaxError:
        return {}
    c = featureprog._feature_class(tree)
    out: dict = {}
    for fn in (c.body if c else []):
        if not isinstance(fn, ast.FunctionDef) or not featureprog._is_feature(fn):
            continue
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and isinstance(n.func.value, ast.Name) and n.func.attr in HAND_CALLS.get(n.func.value.id, ())]
        if len(calls) != 1:
            continue
        call = calls[0]
        mod, name = call.func.value.id, call.func.attr
        names = list(_sig(mod, name).parameters)
        args: dict = {}

        def key(node):
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == "v" \
                    and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                return node.slice.value
            return None
        for i, a in enumerate(call.args):
            if i < len(names) and key(a):
                args[names[i]] = key(a)
        for kw in call.keywords:
            if kw.arg and key(kw.value):
                args[kw.arg] = key(kw.value)
        out[fn.name] = {"call": f"{mod}.{name}", "args": args}
    return out


# Names FreeCAD's expression parser reads as a unit or a constant: an alias spelt like one is refused ("Invalid alias")
UNIT_NAMES = frozenset((
    "nm um mm cm dm m km mil in ft thou yd mi ml l g mg kg t ug lb oz st cwt s ms us ns min h A mA kA MA K mK uK "
    "mol cd N kN MN mN Pa kPa MPa GPa J kJ mJ eV keV MeV kWh Ws W mW kW MW V mV kV C F mF uF nF pF Ohm kOhm MOhm "
    "S mS uS Wb T mT G H mH uH Hz kHz MHz GHz deg rad gon M sqft cft psi ksi mph kmh lbf kgf mmHg torr atm bar mbar "
    "e pi E PI").split())


def alias_of(key: str) -> str:
    """A spreadsheet alias for a parameter key: FreeCAD refuses names that read as a cell (d1, ab12), as a unit or a
    constant (W, T, t, H, C, mm, pi) or that start oddly; those get a p_ in front."""
    a = re.sub(r"[^A-Za-z0-9_]", "_", key)
    if not a or not a[0].isalpha() or re.fullmatch(r"[A-Za-z]{1,3}\d+", a) or a in UNIT_NAMES:
        a = "p_" + a
    return a


# ---- kernel side: the build, watched -------------------------------------------------------------------------------

def _v3(v) -> list:
    return [float(v.X), float(v.Y), float(v.Z)]


def _stats(shape) -> dict:
    bb = shape.bounding_box()
    return {"volume": float(shape.volume), "faces": len(shape.faces()), "solids": len(shape.solids()),
            "bbox": [[bb.min.X, bb.min.Y, bb.min.Z], [bb.max.X, bb.max.Y, bb.max.Z]]}


def _edge_sig(e) -> dict:
    from build123d import CenterOf
    # "m": the point halfway along the edge (the Autodesk Fusion export matches edges by it; FreeCAD's runner uses "c")
    return {"c": _v3(e.center(CenterOf.MASS)), "l": float(e.length), "geom": e.geom_type.name,
            "m": _v3(e.position_at(0.5))}


def _face_sig(f) -> dict:
    from build123d import CenterOf
    return {"c": _v3(f.center(CenterOf.MASS)), "a": float(f.area)}


def _plane_dict(plane, datum=None, offset=0.0) -> dict:
    d = {"origin": _v3(plane.origin), "x": _v3(plane.x_dir), "z": _v3(plane.z_dir)}
    if datum:
        d.update(datum=datum, offset=float(offset or 0))
    return d


def _hand_sketch(data: dict, v: dict, fid: str, plane) -> dict:
    """Our sketch as Sketcher geometry and constraints, at the values it was built with. Sketcher numbers vertices
    by (geometry, position): 1 start, 2 end, 3 centre; a point shared by entities is one Coincident per extra use."""
    from . import handsketch
    from .handsketch import DIMENSIONS
    d = handsketch.check(data)
    sk, vals = handsketch.build(d, v, fid + "_")
    sol = sk.solve(vals)
    P = sol.pts
    geo, refs = [], {}
    for i, e in enumerate(d["entities"]):
        c = bool(e.get("construction"))
        ent = sk.ents[i]
        if e["k"] == "line":
            geo.append({"t": "line", "a": list(P[e["p"][0]]), "b": list(P[e["p"][1]]), "c": c})
            refs.setdefault(e["p"][0], []).append((i, 1))
            refs.setdefault(e["p"][1], []).append((i, 2))
        elif e["k"] == "circle":
            geo.append({"t": "circle", "o": list(P[e["p"][0]]), "r": sol.radius(ent), "c": c})
            refs.setdefault(e["p"][0], []).append((i, 3))
        else:
            a0, a1 = sol.arc_angles(ent)
            geo.append({"t": "arc", "o": list(P[e["p"][0]]), "r": sol.radius(ent), "a0": a0, "a1": a1, "c": c})
            refs.setdefault(e["p"][0], []).append((i, 3))
            refs.setdefault(e["p"][1], []).append((i, 1))
            refs.setdefault(e["p"][2], []).append((i, 2))
    for j in range(len(d["points"])):
        if j not in refs:
            refs[j] = [(len(geo), 1)]
            geo.append({"t": "point", "p": list(P[j]), "c": True})
    cons = []
    for j, rs in refs.items():
        for r in rs[1:]:
            cons.append({"t": "Coincident", "a": [rs[0][0], rs[0][1], r[0], r[1]]})

    def ref(j):
        return list(refs[j][0])
    for j in d["fixed"]:
        x, y = P[j]
        cons += [{"t": "DistanceX", "a": ref(j), "v": x}, {"t": "DistanceY", "a": ref(j), "v": y}]
    for c in d["constraints"]:
        k, es, ps = c["k"], c.get("e") or [], c.get("p") or []
        row = None
        if k == "coincident":
            row = {"t": "Coincident", "a": ref(ps[0]) + ref(ps[1])}
        elif k == "fix":
            for j in ps:
                x, y = P[j]
                cons += [{"t": "DistanceX", "a": ref(j), "v": x}, {"t": "DistanceY", "a": ref(j), "v": y}]
        elif k in ("horizontal", "vertical"):
            row = {"t": k.capitalize(), "a": [es[0]]}
        elif k in ("parallel", "perpendicular", "tangent", "equal"):
            row = {"t": k.capitalize(), "a": [es[0], es[1]]}
        elif k == "midpoint":
            row = {"t": "Symmetric", "a": [es[0], 1, es[0], 2] + ref(ps[0])}
        elif k == "on":
            row = {"t": "PointOnObject", "a": ref(ps[0]) + [es[0]]}
        elif k == "symmetric":
            row = {"t": "Symmetric", "a": ref(ps[0]) + ref(ps[1]) + [es[0]]}
        elif k in DIMENSIONS:
            name = c.get("name") or ""
            val = float(vals.get(name, c["value"])) if name else float(c["value"])
            if k == "length":
                row = {"t": "Distance", "a": [es[0]]}
            elif k == "radius":
                row = {"t": "Radius", "a": [es[0]]}
            elif k == "diameter":
                row = {"t": "Diameter", "a": [es[0]]}
            elif k == "angle":
                row = {"t": "Angle", "a": [es[0], es[1]], "angle": True}
            elif k == "distance":
                row = {"t": "Distance", "a": ref(ps[0]) + ([es[0]] if es else ref(ps[1]))}
            elif k == "hdist":
                row = {"t": "DistanceX", "a": ref(ps[0]) + ref(ps[1])}
            else:
                row = {"t": "DistanceY", "a": ref(ps[0]) + ref(ps[1])}
            row["v"] = val
            if name:                                    # named by its parameter key: a bare "h" or "d" reads as a unit
                row.update(name=f"{fid}_{name}", bind=f"{fid}_{name}")
        if row:
            cons.append(row)
    pl = d["plane"]
    if "datum" in pl and not isinstance(pl.get("offset"), str):
        pd = _plane_dict(plane, pl["datum"], pl.get("offset") or 0)
    else:
        pd = _plane_dict(plane)
        if pl.get("ref"):
            pd["ref"] = pl["ref"]
    return {"plane": pd, "geometry": geo, "constraints": cons}


def _sketch_axis_ref(data: dict, axis_entity: int) -> str:
    """Sketcher's name for a line of the sketch as a revolve axis: Edge<n> for profile lines, Axis<n> for
    construction lines (Sketcher counts each kind on its own, from 1 and from 0)."""
    ents = data["entities"]
    if ents[axis_entity].get("construction"):
        n = sum(1 for e in ents[:axis_entity] if e["k"] == "line" and e.get("construction"))
        return f"Axis{n}"
    n = sum(1 for e in ents[:axis_entity] if not e.get("construction"))
    return f"Edge{n + 1}"


def _hole_iso(label: str, doc: str) -> list:
    """FreeCAD Hole variants that name the ISO size this hole was made from (clearance or tapped), from the
    feature's label as form/modelling.py writes it ("M3 clearance hole") and its parameter's source."""
    m = re.match(r"^(M\d+(?:\.\d+)?) (clearance|tap-drill) hole", label or "")
    if not m:
        return []
    if m.group(2) == "clearance":
        fit = next((FIT[w] for w in FIT if (doc or "").rstrip().endswith(w)), "Medium")
        return [{"iso": {"size": m.group(1), "fit": fit}}]
    return [{"iso": {"size": m.group(1), "threaded": True}}]


# ---- prisms: a free-code step's added or cut volume, recognised as an extruded profile --------------------------------

def _normal(f):
    return f.normal_at(f.center())


def _side_ok(f, d) -> bool:
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_SurfaceOfExtrusion
    s = BRepAdaptor_Surface(f.wrapped)
    t = s.GetType()
    if t == GeomAbs_Plane:
        return abs(_normal(f).dot(d)) < 1e-6
    if t == GeomAbs_Cylinder:
        a = s.Cylinder().Axis().Direction()
        return abs(abs(a.X() * d.X + a.Y() * d.Y + a.Z() * d.Z) - 1) < 1e-6
    if t == GeomAbs_SurfaceOfExtrusion:
        a = s.Direction()
        return abs(abs(a.X() * d.X + a.Y() * d.Y + a.Z() * d.Z) - 1) < 1e-6
    return False


def _cap_geometry(face, plane) -> list | None:
    """The cap's edges as sketch geometry in plane's coordinates, or None when one is not a line, circle or arc."""
    from build123d import Vector
    o, x, y = plane.origin, plane.x_dir, plane.y_dir

    def loc(p):
        r = Vector(p) - o
        return [r.dot(x), r.dot(y)]
    out = []
    for e in face.edges():
        g = e.geom_type.name
        if g not in ("LINE", "CIRCLE"):                  # a section's spline that is a line or an arc after all
            a, b = e.position_at(0), e.position_at(1)
            ab = b - a
            ts = (0.13, 0.31, 0.5, 0.69, 0.87)
            if ab.length > 1e-9 and all(((e.position_at(t) - a).cross(ab)).length / ab.length < 1e-6 for t in ts):
                out.append({"t": "line", "a": loc(a), "b": loc(b)})
                continue
            arc = _arc_through(loc(a), loc(e.position_at(0.5)), loc(b), [loc(e.position_at(t)) for t in ts])
            if arc is None:
                return None
            out.append(arc)
            continue
        if g == "LINE":
            out.append({"t": "line", "a": loc(e.position_at(0)), "b": loc(e.position_at(1))})
        elif g == "CIRCLE":
            c = loc(e.arc_center)
            r = float(e.radius)
            if e.is_closed:
                out.append({"t": "circle", "o": c, "r": r})
                continue
            s, m, t = loc(e.position_at(0)), loc(e.position_at(0.5)), loc(e.position_at(1))
            cross = (s[0] - c[0]) * (m[1] - c[1]) - (s[1] - c[1]) * (m[0] - c[0])
            a, b = (s, t) if cross > 0 else (t, s)
            a0 = math.atan2(a[1] - c[1], a[0] - c[0])
            a1 = math.atan2(b[1] - c[1], b[0] - c[0])
            while a1 <= a0 + 1e-9:
                a1 += 2 * math.pi
            out.append({"t": "arc", "o": c, "r": r, "a0": a0, "a1": a1})
        else:
            return None
    return out


def _arc_through(s, m, t, samples) -> dict | None:
    """The circle arc from s through m to t (sketch coordinates) when every sample lies on it, else None."""
    ax, ay, bx, by, cx, cy = s[0], s[1], m[0], m[1], t[0], t[1]
    closed = math.hypot(ax - cx, ay - cy) < 1e-9
    if closed:                                           # a whole circle: s, a quarter and the middle
        cx, cy = samples[1]
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    r = math.hypot(ax - ux, ay - uy)
    if any(abs(math.hypot(p[0] - ux, p[1] - uy) - r) > 1e-6 * max(1.0, r) for p in samples):
        return None
    if closed:
        return {"t": "circle", "o": [ux, uy], "r": r}
    cross = (ax - ux) * (by - uy) - (ay - uy) * (bx - ux)
    a, b = (s, t) if cross > 0 else (t, s)
    a0 = math.atan2(a[1] - uy, a[0] - ux)
    a1 = math.atan2(b[1] - uy, b[0] - ux)
    while a1 <= a0 + 1e-9:
        a1 += 2 * math.pi
    return {"t": "arc", "o": [ux, uy], "r": r, "a0": a0, "a1": a1}


def prism(solid, op: str) -> dict | None:
    """{"op": pad | pocket, "sketch", "length"} when the solid is a planar profile extruded straight: two opposite
    planar caps of the same area, every other face parallel to the direction, volume = area x height."""
    from build123d import Plane
    planes = [f for f in solid.faces() if f.geom_type.name == "PLANE"]
    vol = float(solid.volume)
    best = None                                          # the pair with the largest cap: the sketch a person draws
    for i, a in enumerate(planes):
        na = _normal(a)
        for b in planes[i + 1:]:
            if na.dot(_normal(b)) > -1 + 1e-7 or abs(a.area - b.area) > 1e-6 * max(a.area, 1.0):
                continue
            h = (b.center() - a.center()).dot(-na)
            if h <= 1e-6 or abs(a.area * h - vol) > 1e-5 * max(vol, 1e-9):
                continue
            if best is not None and a.area <= best[0].area:
                continue
            if not all(_side_ok(f, na) for f in solid.faces() if not (f.is_same(a) or f.is_same(b))):
                continue
            best = (a, na, h)
    if best is None:
        return None
    a, na, h = best
    z = -na if op == "pad" else na                       # a pad grows along the sketch normal, a pocket against it
    pl = Plane(origin=a.center(), z_dir=z)
    geo = _cap_geometry(a, pl)
    if geo is None:
        return None
    return {"op": op, "length": float(h), "sketch": {"plane": _plane_dict(pl), "geometry": geo, "constraints": []}}


# ---- the kernel op -------------------------------------------------------------------------------------------------

def op_partdesign_plan(key, recipe_id, values, out_dir, binds=None, tol=0.05):
    """Build the design with every hand call watched; write each feature's solid as a B-rep into out_dir.
    Returns the plan form/partdesign_fc.py builds from (every number computed on the B-rep)."""
    from build123d import export_brep

    from . import featureprog, handfeat, handmore, handsketch
    from .recipes import resolve
    recipe = resolve(recipe_id)
    v = recipe.validate(values)
    binds = binds or {}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    calls: list = []
    orig = {}

    def watch(mod, name):
        fn = getattr(mod, name)
        orig[(mod, name)] = fn
        sig = inspect.signature(fn)

        def w(*a, **kw):
            res = fn(*a, **kw)
            try:
                ba = sig.bind(*a, **kw)
                ba.apply_defaults()
                calls.append({"call": f"{mod.__name__.split('.')[-1]}.{name}", "args": dict(ba.arguments), "out": res})
            except TypeError:
                pass
            return res
        setattr(mod, name, w)

    for mod, names in ((handsketch, HAND_CALLS["handsketch"]), (handfeat, HAND_CALLS["handfeat"]),
                       (handmore, HAND_CALLS["handmore"])):
        for n in names:
            watch(mod, n)
    feats: list = []                                    # (fid, before, after, calls)
    is_fd = isinstance(recipe, featureprog.FeatureDesign)
    lookup = featureprog._lookup
    featureprog._lookup = lambda *a, **k: None          # build every feature: a checkpoint would not run the call
    wrapped = []
    try:
        if is_fd:
            for fid in type(recipe)._form_steps:
                meth = getattr(recipe, fid)

                def runner(vv, body, _fid=fid, _m=meth):
                    mark = len(calls)
                    res = _m(vv, body)
                    after = res
                    if isinstance(after, (list, tuple)) and after and hasattr(after[-1], "shape"):
                        after = after[-1].shape
                    elif hasattr(after, "shape") and not hasattr(after, "volume"):
                        after = after.shape
                    feats.append((_fid, body, body if after is None else after, calls[mark:]))
                    return res
                setattr(recipe, fid, runner)
                wrapped.append(fid)
        featureprog.begin()
        stages = recipe.build(v)
    finally:
        featureprog._lookup = lookup
        for (mod, name), fn in orig.items():
            setattr(mod, name, fn)
        for fid in wrapped:
            recipe.__dict__.pop(fid, None)
    final = stages[-1].shape
    skipped = {d.get("feature") for d in featureprog._REPORT.get("skipped") or []}
    meta = getattr(type(recipe), "_form_meta", {}) or {}
    labels = {f.id: f.label for f in getattr(recipe, "features", []) or []}
    if not is_fd:                                       # a plain Recipe: its stages, each a step of free code
        feats, prev = [], None
        for s in stages:
            feats.append((s.feature, prev, s.shape, []))
            prev = s.shape
    if len(final.solids()) != 1:                         # one Body per part, each rebuilt from its own history
        seq = [(f[0], labels.get(f[0], f[0]), f[2]) for f in feats
               if f[0] not in skipped and not (meta.get(f[0]) or {}).get("suppressed") and f[2] is not None]
        parts = _parts_plan(seq, final, out, export_brep)
        export_brep(final, str(out / "final.brep"))
        return {"steps": [], "parts": parts, "final": _stats(final), "final_brep": "final.brep", "design": "parts"}
    steps = []
    done_ids = set()
    last_brep = None
    for fid in (type(recipe)._form_steps if is_fd else [f[0] for f in feats]):
        label = labels.get(fid, fid)
        if is_fd and (meta.get(fid) or {}).get("suppressed"):
            steps.append({"i": len(steps), "feature": fid, "label": label, "kind": "suppressed"})
            continue
        rec = next((f for f in feats if f[0] == fid and id(f) not in done_ids), None)
        if rec is None or fid in skipped:
            steps.append({"i": len(steps), "feature": fid, "label": label, "kind": "skipped",
                          "why": "left out of the build in Form Studio too"})
            continue
        done_ids.add(id(rec))
        _fid, before, after, cs = rec
        if after is before or _unchanged(before, after):  # a new but equal solid changes nothing either
            row = {"i": len(steps), "feature": fid, "label": label, "kind": "empty"}
            if len(cs) == 1 and cs[0]["call"] == "handmore.datum_plane":
                try:
                    row.update(_datum_step(cs[0]["args"], before, binds.get(fid) or {}))
                except Exception as e:                     # noqa: BLE001 - reported; it changes no solid
                    row["why"] = f"the datum plane could not be read ({type(e).__name__})"
            steps.append(row)
            continue
        st = {"i": len(steps), "feature": fid, "label": label, "brep": f"step_{len(steps):02d}.brep",
              "expect": _stats(after), "before_brep": last_brep}
        export_brep(after, str(out / st["brep"]))
        st.update(_native(fid, label, before, after, cs, binds.get(fid) or {}, recipe, v, steps))
        _write_pieces(st, out, export_brep)
        last_brep = st["brep"]
        steps.append(st)
    export_brep(final, str(out / "final.brep"))
    return {"steps": steps, "final": _stats(final), "final_brep": "final.brep", "design": "feature" if is_fd else "recipe"}


def _unchanged(before, after) -> bool:
    """The step returned a solid equal to the one before it (a new object, the same geometry): it changes nothing,
    like a step that returns its body, and goes in as an empty step, never through the routes."""
    if before is None or after is None:
        return False
    from . import partdesign_routes as routes
    return routes.same(before, after, 1e-9)


def _write_pieces(st: dict, out: Path, export_brep) -> None:
    """Each piece a step was split into is written next to the step's solid: a frozen piece is a Boolean with it as
    the tool, and FreeCAD checks a native piece against the solid before it with that piece added or cut."""
    for j, (shape, part) in enumerate(st.pop("_pieces", None) or [], 1):
        if shape is not None:
            part["brep"] = f"{st['brep'][:-5]}_p{j:02d}.brep"
            export_brep(shape, str(out / part["brep"]))


def _overlaps(s, part) -> bool:
    """Whether solid s becomes this part: the same B-rep (it passed through unchanged), else boxes that meet and a
    boolean intersection with volume. Most solids of most steps are one of the two cheap cases."""
    from . import partdesign_routes as routes
    if routes.identical(s, part):
        return True
    try:
        A, B = s.bounding_box(), part.bounding_box()
        if any(getattr(A.min, k) > getattr(B.max, k) + 1e-6 or getattr(B.min, k) > getattr(A.max, k) + 1e-6 for k in "XYZ"):
            return False
        return float((s & part).volume) > 1e-6 * max(float(part.volume), 1e-9)
    except Exception:                                    # noqa: BLE001
        return False


def _restrict(shape, part):
    """The solids of shape that become this part (they overlap it), as one shape; None when there are none."""
    from build123d import Compound
    if shape is None:
        return None
    keep = [s for s in shape.solids() if _overlaps(s, part)]
    if not keep:
        return None
    return keep[0] if len(keep) == 1 else Compound(keep)


def _parts_plan(seq, final, out: Path, export_brep) -> list:
    """A design of several solids: one Body per part. Each part's history is every step's solids that become it;
    each change in it goes through the same routes as a single solid's step (native features, then frozen pieces)."""
    from . import partdesign_routes as routes
    parts, i = [], 0
    for k, whole in enumerate(final.solids(), 1):
        steps, prev, last_brep = [], None, None
        for fid, label, after in seq:
            x = _restrict(after, whole)
            if x is None or (prev is not None and routes.same(prev, x, 1e-9)):
                continue
            st = {"i": i, "feature": f"p{k}_{fid}", "label": f"Part {k}: {label}", "part": f"part_{k}",
                  "brep": f"step_{i:02d}.brep", "expect": _stats(x), "before_brep": last_brep}
            export_brep(x, str(out / st["brep"]))
            st.update(_code_step(prev, x, "free code", "code"))
            _write_pieces(st, out, export_brep)
            steps.append(st)
            last_brep, prev, i = st["brep"], x, i + 1
        parts.append({"feature": f"part_{k}", "label": f"Part {k}", "steps": steps})
    return parts


def _code_step(before, after, why: str, source: str) -> dict:
    """A step by the routes of form/partdesign_routes.py: native features, a frozen piece only for what none of them
    makes, the whole step frozen only when no piece is native."""
    from . import partdesign_routes as routes
    try:
        d = routes.decompose(before, after)
    except Exception:                                    # noqa: BLE001 - reported as frozen
        d = None
    if d and d["parts"] and d["frozen"] < len(d["parts"]):
        n, fz = len(d["parts"]), d["frozen"]
        how = sorted({p["route"] for p in d["parts"] if p["op"] != "frozen"})
        note = (f"{why}: {n - fz} native PartDesign feature(s) ({', '.join(how)})"
                + (f"; {fz} piece(s) no route makes stay frozen" if fz else "")
                + "; their sizes are not bound to the parameters")
        return {"kind": "prism", "source": source, "parts": d["parts"], "_pieces": d["pieces"], "note": note}
    return {"kind": "frozen", "source": source,
            "why": f"{why}; no sketch-based feature, fillet or chamfer makes it, so it is a frozen solid"}


class _NoPD(Exception):
    """A hand feature with no PartDesign equivalent: it goes in decomposed or frozen, saying why."""


PAD_TYPES = {"blind": "Length", "mid": "Length", "vertex": "Length", "face": "UpToFace", "offset": "UpToFace",
             "next": "UpToFirst"}


def _pad_plan(a, data, sk, b, args, before, trail, plane, fid) -> dict:
    """A Pad or Pocket with its end conditions (Type, Midplane, Reversed, Offset, TaperAngle, a second side)."""
    from build123d import Vector

    from . import handfeat
    if float(a.get("thin") or 0):
        raise _NoPD("a thin feature: PartDesign's Pad and Pocket have no thin wall")
    add = a.get("mode") == "add"
    depth = float(a.get("depth") or 0)
    end = a.get("end") or ""
    if not end and not a.get("end2") and not a.get("draft") and not a.get("reverse"):     # the classic form
        if add:
            return {"kind": "pad", "source": "hand", "sketch": sk, "depth": depth, "bind": b}
        return {"kind": "pocket", "source": "hand", "sketch": sk, "depth": depth, "bind": b,
                "through": depth <= 0, "midplane": depth <= 0 and "datum" in data["plane"]}
    end = end or ("blind" if depth > 0 else ("through" if not add else "blind"))
    notes = []
    b = dict(b)
    for k in ("offset", "draft", "depth2", "offset2", "draft2"):
        if args.get(k):
            b[k] = args[k]

    def side(e, dep, to, d):
        out = {"Type": ("UpToLast" if add else "ThroughAll") if e == "through" else PAD_TYPES[e]}
        if e in ("blind", "mid"):
            out["Length"] = dep
        if e == "vertex":
            out["Length"] = (Vector(*to) - plane.origin).dot(d)
            out["computed"] = True
            notes.append("up to vertex: FreeCAD holds the depth to the vertex as a length")
        if e in ("face", "offset"):
            out["face"] = _face_sig(handfeat.find_face(before, trail, to, fid))
        return out
    n = plane.z_dir * ((-1.0 if not add else 1.0) * (-1.0 if a.get("reverse") else 1.0))
    row = {"kind": "pad" if add else "pocket", "source": "hand", "sketch": sk, "bind": b, "ends": True,
           "side1": side(end, depth, a.get("to"), n), "midplane": end == "mid",
           "reversed": bool(a.get("reverse")), "offset": float(a.get("offset") or 0) if end == "offset" else 0.0,
           "taper": float(a.get("draft") or 0)}
    if a.get("end2"):
        row["side2"] = side(a["end2"], float(a.get("depth2") or 0), a.get("to2"), -n)
        row["offset2"] = float(a.get("offset2") or 0) if a["end2"] == "offset" else 0.0
        row["taper2"] = float(a.get("draft2") or 0)
    if notes:
        row["note"] = "; ".join(notes)
    # FreeCAD's signs for the taper and the offset are tried both ways; the solid decides
    row["variants"] = [{}, {"flip_taper": True}, {"flip_offset": True}, {"flip_taper": True, "flip_offset": True}]
    return row


def _plane_ref(spec, before, trail, v, what) -> dict:
    """A plane a mirror or draft names, as FreeCAD can name it: an origin plane, a datum plane feature, or a face."""
    from . import handsketch
    pl = handsketch.resolve_plane(spec, before, trail, what, v)
    out = _plane_dict(pl)
    if "datum" in spec and not float(spec.get("offset") or 0):
        out["origin_plane"] = spec["datum"]
    elif "ref" in spec:
        out["ref"] = spec["ref"]
    elif "face" in spec:
        from . import handfeat
        out["face"] = _face_sig(handfeat.find_face(before, trail, spec["face"], what))
    return out


def _datum_step(a, before, bind) -> dict:
    """A datum plane feature as a PartDesign Plane: attached to an origin plane with an offset and a turn where it
    is written that way (both bound to the spreadsheet), else placed where it is."""
    from . import handsketch
    spec = a["spec"]
    v = a.get("v") or {}
    pl = handsketch.resolve_plane(spec, before, list(a.get("trail") or []), "datum", v)
    row = {"kind": "datum_plane", "source": "hand", "plane": _plane_dict(pl)}
    if isinstance(spec.get("base"), str) and "through" not in spec:
        row["attach"] = {"datum": spec["base"], "offset": handsketch._val(spec.get("offset", 0), v),
                         "angle": handsketch._val(spec.get("angle", 0), v), "about": spec.get("about", "x"),
                         "bind_offset": spec.get("offset") if isinstance(spec.get("offset"), str) else None,
                         "bind_angle": spec.get("angle") if isinstance(spec.get("angle"), str) else None}
    return row


def _native(fid, label, before, after, cs, bind, recipe, v, steps) -> dict:
    """The PartDesign form of one step: a native feature from its one hand call, else a decomposition, else frozen."""
    from . import handfeat, handsketch
    args = (bind or {}).get("args") or {}
    one = cs[0] if len(cs) == 1 and cs[0]["args"].get("body") is before and cs[0]["out"] is after else None
    why = "free code"
    if one is not None:
        a, call = one["args"], one["call"]
        b = {k: args[n] for k, n in (("depth", "depth"), ("angle", "angle"), ("size", "radius"), ("size", "length"),
                                     ("d", "d"), ("head_d", "head_d"), ("head_depth", "head_depth"),
                                     ("count", "count"), ("step", "step"), ("thickness", "thickness")) if n in args}
        try:
            vv = a.get("v") or v
            if call in ("handsketch.extrude", "handsketch.revolve"):
                data = handsketch.check(a.get("data"))
                trail0 = list(a.get("trail") or [])
                plane = handsketch.plane_of(data, before, trail0, fid, vv)
                sk = _hand_sketch(data, vv, fid, plane)
                if a.get("mode") == "new":
                    raise _NoPD("a new body beside the first: a PartDesign Body holds one solid")
                if call == "handsketch.extrude":
                    return _pad_plan(a, data, sk, b, args, before, trail0, plane, fid)
                kind = "revolution" if a.get("mode") == "add" else "groove"
                row = {"kind": kind, "source": "hand", "sketch": sk, "angle": float(a["angle"]), "bind": b,
                       "axis_ref": _sketch_axis_ref(data, int(a["axis_entity"])),
                       "variants": [{}, {"Reversed": True}]}
                if a.get("end") == "face":
                    from . import handfeat
                    row["upto_face"] = _face_sig(handfeat.find_face(before, trail0, a["to"], fid))
                if float(a.get("angle2") or 0):
                    row["angle2"] = float(a["angle2"])
                    if args.get("angle2"):
                        b["angle2"] = args["angle2"]
                if a.get("mid"):
                    row["midplane"] = True
                if a.get("reverse"):
                    row["variants"] = [{"Reversed": True}, {}]
                return row
            if call == "handmore.sweep":
                if abs(float(a.get("twist") or 0)) > 1e-9:
                    raise _NoPD("a twisted sweep: PartDesign's Pipe has no twist")
                if a.get("mode") == "new":
                    raise _NoPD("a new body beside the first: a PartDesign Body holds one solid")
                pd = handsketch.check(a["profile"])
                trail0 = list(a.get("trail") or [])
                prof = _hand_sketch(pd, vv, fid, handsketch.plane_of(pd, before, trail0, fid, vv))
                row = {"kind": "pipe", "source": "hand", "cut": a.get("mode") == "cut", "sketch": prof, "bind": b,
                       "frenet": bool(a.get("frenet")), "variants": [{"Transition": "Right corner"}, {}]}
                path = a["path"]
                if isinstance(path, dict) and "edges" in path:
                    from . import handfeat
                    row["spine_edges"] = [_edge_sig(e) for e in handfeat.find_edges(before, trail0, path["edges"], fid)]
                else:
                    pdd = handsketch.check(path)
                    row["spine"] = _hand_sketch(pdd, vv, fid + "_path", handsketch.plane_of(pdd, before, trail0, fid, vv))
                return row
            if call == "handmore.loft":
                if a.get("mode") == "new":
                    raise _NoPD("a new body beside the first: a PartDesign Body holds one solid")
                trail0 = list(a.get("trail") or [])
                secs = []
                for i, sd in enumerate(a["sections"], 1):
                    d = handsketch.check(sd)
                    secs.append(_hand_sketch(d, vv, f"{fid}_s{i}", handsketch.plane_of(d, before, trail0, fid, vv)))
                return {"kind": "loft", "source": "hand", "cut": a.get("mode") == "cut", "sections": secs,
                        "ruled": bool(a.get("ruled")), "bind": b, "variants": [{}]}
            if call == "handmore.mirror":
                of = a.get("of")
                return {"kind": "mirrored", "source": "hand", "of": ([of] if isinstance(of, str) else list(of or [])),
                        "plane": _plane_ref(a["plane"], before, list(a.get("trail") or []), vv, fid), "bind": b,
                        "variants": [{}]}
            if call == "handmore.draft":
                from . import handfeat
                trail0 = list(a.get("trail") or [])
                faces = [handfeat.find_face(before, trail0, q, fid) for q in a["faces"]]
                if args.get("angle"):
                    b["angle"] = args["angle"]
                return {"kind": "draft", "source": "hand", "angle": float(a["angle"]),
                        "faces": [_face_sig(f) for f in faces],
                        "plane": _plane_ref(a["neutral"], before, trail0, vv, fid), "flip": bool(a.get("flip")),
                        "bind": b, "variants": [{}, {"Reversed": True}]}
            if call in NO_PD:
                raise _NoPD(NO_PD[call])
            trail = list(a.get("trail") or [])
            if call in ("handfeat.fillet", "handfeat.chamfer"):
                edges = handfeat.find_edges(before, trail, a["edges"], fid)
                return {"kind": call.split(".")[1], "source": "hand", "size": float(a.get("radius") or a.get("length")),
                        "edges": [_edge_sig(e) for e in edges], "bind": b}
            if call == "handfeat.hole":
                from build123d import Plane, Vector
                f = handfeat.find_face(before, trail, a["face"], fid)
                n = Vector(*handfeat._vec(f.normal_at(f.center()))).normalized()
                p = Vector(*a["at"])
                p = p - n * ((p - f.center()).dot(n))
                pl = Plane(origin=p, z_dir=n)
                doc = ""
                if b.get("d"):
                    try:
                        doc = recipe.spec(b["d"]).doc
                    except Exception:
                        doc = ""
                return {"kind": "hole", "source": "hand", "origin": _v3(p), "normal": _v3(n), "x": _v3(pl.x_dir),
                        "d": float(a["d"]), "depth": float(a.get("depth") or 0), "style": a.get("style") or "plain",
                        "head_d": float(a.get("head_d") or 0), "head_depth": float(a.get("head_depth") or 0),
                        "bind": b, "variants": _hole_iso(label, doc) + [{}]}
            if call == "handfeat.pattern":
                kind = "linear_pattern" if a["kind"] == "linear" else "polar_pattern"
                return {"kind": kind, "source": "hand", "of": a["of"], "count": int(round(a["count"])),
                        "step": float(a["step"]), "axis": [float(x) for x in a["axis"]],
                        "origin": [float(x) for x in (a.get("origin") or (0, 0, 0))], "bind": b,
                        "variants": [{}, {"Reversed": "flip"}]}
            if call == "handfeat.shell":
                if not a.get("open_face"):
                    why = "a closed shell (no open face): PartDesign Thickness needs a face to remove"
                else:
                    f = handfeat.find_face(before, trail, a["open_face"], fid)
                    return {"kind": "thickness", "source": "hand", "thickness": float(a["thickness"]),
                            "faces": [_face_sig(f)], "bind": b,
                            "variants": [{"Join": "Arc"}, {"Join": "Arc", "Reversed": True}, {"Join": "Intersection"},
                                         {"Join": "Intersection", "Reversed": True}]}
        except _NoPD as e:
            why = str(e)
        except Exception as e:                           # noqa: BLE001 - reported, the step goes in another way
            why = f"its {call} could not be read ({type(e).__name__}: {str(e)[:160]})"
    elif len(cs) > 1:
        why = f"{len(cs)} hand calls in one feature"
    return _code_step(before, after, why, "code" if one is None else "hand")


KERNEL_OPS = {"partdesign_plan": op_partdesign_plan}


# ---- the script and the run ----------------------------------------------------------------------------------------

RUNNER = Path(__file__).with_name("partdesign_fc.py")


def script_text(plan: dict, title: str = "") -> str:
    """The FreeCAD script: a header, the plan, the runner. Run it with FreeCAD (freecadcmd script.py, or the macro
    editor): it writes plan["fcstd"] next to itself and prints one tagged JSON line."""
    title = re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", title or "").strip()   # one comment line, whatever the name
    head = ("# -*- coding: utf-8 -*-\n"
            f"# {MARK}{(' for ' + title) if title else ''}.\n"
            "# Run it with FreeCAD (freecadcmd this.py): it builds the feature tree, checks every feature against the\n"
            "# solid Form Studio built (the .brep files in the folder next to it) and saves the .FCStd it names.\n")
    body = RUNNER.read_text(encoding="utf-8")
    body = body.split('"""', 2)[2]                       # the runner without its module docstring
    return head + "\ntrue, false, null = True, False, None    # the plan is JSON\nPLAN = " + json.dumps(plan, indent=1) + "\n" + body + "\n\nmain(PLAN, PLAN.get('edit'))\n"


def parse(text: str) -> dict:
    from .partdesign_fc import TAG
    for line in reversed((text or "").splitlines()):
        i = line.find(TAG)
        if i >= 0:
            try:
                return json.loads(line[i + len(TAG):])
            except ValueError:
                break
    return {"ok": False, "error": "FreeCAD did not report a result. Last output: " +
            " ".join((text or "").strip().splitlines()[-4:])[:400]}


def run_freecad(exe: str, script: Path, timeout: float = TIMEOUT) -> dict:
    """freecadcmd on the script, with a FreeCAD settings folder of its own (the person's FreeCAD settings are not
    read or written)."""
    home = tempfile.mkdtemp(prefix="form-fc-home-")
    try:
        # `freecadcmd script.py` imports the script, which leaves a __pycache__ next to the person's files (and once
        # made a refused export's pending folder look foreign to the next one): run it with runpy instead, which
        # compiles in memory, with byte-code writing off for anything it imports
        boot = ("import sys; sys.dont_write_bytecode = True; import runpy; "
                f"runpy.run_path({str(script)!r}, run_name='__main__')")
        r = subprocess.run([exe, "-c", boot], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, cwd=str(script.parent), stdin=subprocess.DEVNULL,
                           env=dict(os.environ, FREECAD_USER_HOME=home, PYTHONDONTWRITEBYTECODE="1"))
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"FreeCAD did not finish within {timeout:g} s."}
    except OSError as e:
        return {"ok": False, "error": f"FreeCAD could not start: {e}"}
    finally:
        shutil.rmtree(home, ignore_errors=True)
    return parse((r.stdout or "") + "\n" + (r.stderr or ""))


def _pct(a, b) -> float:
    return round(100.0 * abs(a - b) / max(abs(b), 1e-9), 6)


def parity(ours: dict, theirs: dict | None) -> dict:
    if not theirs:
        return {}
    db = max(abs(x - y) for lo_hi in zip(theirs["bbox"], ours["bbox"]) for x, y in zip(*lo_hi))
    return {"volume_mm3": {"form": round(ours["volume"], 4), "freecad": round(theirs["volume"], 4),
                           "deviation_pct": _pct(theirs["volume"], ours["volume"])},
            "bbox_mm": {"form": ours["bbox"], "freecad": theirs["bbox"], "max_deviation_mm": round(db, 6)},
            "faces": {"form": ours["faces"], "freecad": theirs["faces"]},
            "valid_in_freecad": theirs.get("valid")}


EDITABLE = {"native", "decomposed"}


def all_steps(plan: dict) -> list:
    """The plan's steps, a design of several parts' steps part after part."""
    return list(plan.get("steps") or []) + [s for p in plan.get("parts") or [] for s in p.get("steps") or []]


ADVICE = {
    "handmore.rib": "a sketch of the rib's outline on its mid plane, padded Symmetric to the plane by its thickness",
    "handmore.move_face": "change the dimension of the sketch whose feature made that face",
    "handmore.thicken": "a sketch of the section and a Pad (or a Thickness of a solid)",
    "handmore.boolean": "one Body: sketch the second solid's outline on a face of the first and Pad or Pocket it",
    "handmore.split": "a sketch on the split plane covering the half you remove, pocketed Through all",
    "handmore.variable_fillet": "a constant-radius Fillet, or a Loft between sections at each radius",
}
GENERIC = ("write this step so it maps 1:1: a planar profile extruded straight (a sketch and a Pad or Pocket), a "
           "profile revolved about an axis (Revolution or Groove), a constant-radius fillet or an equal-distance "
           "chamfer on edges, a loft between two planar sections, a hole, or a linear or polar pattern of one of "
           "those (form.handsketch and form.handfeat write each as its PartDesign feature)")


def _advice(st: dict, row: dict) -> str:
    why = (st.get("why") or "") + " " + (st.get("note") or "")
    for call, use in ADVICE.items():
        if NO_PD.get(call, "\0") in why:
            return use
    frozen = [pc for pc in row.get("pieces") or [] if pc.get("status") == "frozen"]
    if frozen:
        return ("the piece(s) " + ", ".join(pc.get("piece") or pc.get("op", "") for pc in frozen) + " have no native "
                "form: " + GENERIC)
    return GENERIC


def summarise(plan: dict, res: dict, params: list, strict: bool = False) -> dict:
    rows, editable, frozen, refused = [], [], [], []
    by = {r["i"]: r for r in res.get("steps") or []}
    restarts = dict(res.get("restarts") or {})
    if res.get("restart_at") is not None:
        restarts.setdefault("", res["restart_at"])
    for st in all_steps(plan):
        r = by.get(st["i"], {})
        status = r.get("status") or ("not run" if not res.get("ok") else st["kind"])
        row = {"feature": st["feature"], "label": st.get("label", ""), "planned": st["kind"], "status": status,
               "editable": status in EDITABLE}
        for k in ("objects", "bound", "dev", "tried", "error", "iso", "pieces"):
            if r.get(k) not in (None, [], ""):
                row[k] = round(r[k], 8) if k == "dev" else r[k]
        if st.get("why"):
            row["why"] = st["why"]
        if st.get("note"):
            row["note"] = st["note"]
        if st.get("part"):
            row["part"] = st["part"]
        at = restarts.get(st.get("part") or "")
        if status in EDITABLE and at is not None and st["i"] < at:
            status = row["status"] = "superseded"
            row["editable"] = False
            row.pop("objects", None)
            row["note"] = ("not in the file: a later step starts the one Body again from its own solid, so the "
                           "features before it were taken out")
        if strict and status in ("frozen", "partial", "failed"):
            row["was"] = status
            status = row["status"] = "refused"
            row["use"] = _advice(st, row)
            refused.append({"feature": st["feature"], "label": st.get("label", ""),
                            "why": st.get("why") or row.get("error") or "; ".join(row.get("tried") or [])
                            or "FreeCAD did not make it the same solid", "use": row["use"]})
        if status in EDITABLE:
            editable.append(st["feature"])
        elif status in ("frozen", "partial", "failed", "superseded", "refused"):
            frozen.append(st["feature"])
        rows.append(row)
    bound = sorted(set(res.get("bound") or []))
    return {"features": rows, "editable": editable, "non_parametric": frozen, "refused": refused,
            "params_bound": bound, "params_in_sheet_only": sorted(p["key"] for p in params if p["key"] not in bound)}


def export(st, p: dict, out: str | os.PathLike | None = None, edit: dict | None = None,
           timeout: float = TIMEOUT, strict: bool = True, states: list | None = None) -> dict:
    """See _export. One export to a file name runs at a time (a second is refused with 409)."""
    with contextlib.ExitStack() as hold:
        return _export(st, p, out, edit, timeout, strict, states, hold)


def _export(st, p: dict, out, edit, timeout, strict, states, hold: contextlib.ExitStack) -> dict:
    """Write <out>.FCStd (a PartDesign Body), the script that made it and its step solids, built and checked in
    FreeCAD. edit: {parameter key: value} also opens the file, sets those cells, recomputes and reports what FreeCAD
    makes of it, next to Form Studio's own build at those values.

    strict (the default): the file is written only when it is native through and through: one Body with a solid,
    one solid, its Shape backed by its Tip, and nothing but PartDesign features, sketches and datums making it. A
    step no native route makes is "refused" (StudioError, status 422) with the feature, the reason and the native
    construction to use instead; nothing is saved. strict=False writes such a step frozen (a Boolean whose tool is
    a baked solid) and says so: a file for looking at, not for a reader that wants native features.

    states: [{"file": "name.FCStd", "values": {key: value}}]: the same script also saves the tree at those values,
    next to itself (set the Params cells, recompute, save), each compared with Form Studio's build at them.

    The script is run twice: once checking every step against Form Studio's solids, then once more as the script
    that is kept, which replays what the check kept and carries any solid it needs inside itself, so it rebuilds
    the file(s) with nothing but FreeCAD (the steps folder is only for checking)."""
    from . import cad_bridges, edits
    from .strict import strict_keys
    from .studio import StudioError
    # what only the design knows is checked first, before FreeCAD is looked for or anything is built: a parameter the
    # design does not have is refused by name, never dropped
    vals = st.rev(p)["values"]
    given = [("edit", edit or {})]
    for i, sv in enumerate(states or []):
        given.append((f"states[{i}].values", strict_keys(sv, STATE_KEYS, f"freecad_partdesign states[{i}]").get("values") or {}))
    for where, d in given:
        unknown = [k for k in d if k not in vals]
        if unknown:
            raise StudioError(f"freecad_partdesign {where}: no parameter {', '.join(repr(u) for u in unknown)}; "
                              "nothing was exported.", "Parameters: " + ", ".join(vals) + ".", params=unknown)
    exe = cad_bridges.freecad(st.cfg)
    if not exe:
        from . import use
        raise StudioError("FreeCAD's command line (freecadcmd) is not available." if use.on("freecad", st.cfg)
                          else use.off_reason("freecad"),
                          "Install FreeCAD from https://www.freecad.org/downloads.php (1.0 or newer), or set [cad] "
                          "freecad in studio.toml.", status=409)
    rev = st.rev(p)
    try:
        c = edits.canonical(st, p)
        rid, src = c["rid"], c["source"]
    except Exception:                                     # noqa: BLE001 - a built-in block or OpenSCAD design
        rid, src = st.rid(p), st.source_text(p) or ""
    from .recipes import SCAD_PREFIX
    if rid.startswith(SCAD_PREFIX):
        raise StudioError("This is a mesh design (OpenSCAD): there is no B-rep to rebuild as PartDesign.",
                          "Open its STL in FreeCAD's Mesh workbench instead.", status=409)
    vals = rev["values"]
    name = f"{p['id']}_r{rev['n']:02d}"
    if out:
        target = Path(out).expanduser()
        if target.suffix.lower() != ".fcstd":
            target = target / f"{name}.FCStd" if (target.is_dir() or not target.suffix) else target.with_suffix(".FCStd")
    else:
        target = st.dir(p["id"]) / "partdesign" / f"{name}.FCStd"
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    steps_dir = target.parent / f"{target.stem}_steps"
    script = target.with_suffix(".py")
    if script.exists() and MARK not in script.read_text(encoding="utf-8", errors="replace")[:400]:
        raise StudioError(f"{script.name} exists and is not a script this export wrote; it is left as it is.",
                          "Choose another file name or folder for the export.", status=409)
    if steps_dir.exists() and any(f.is_dir() or f.suffix != ".brep" for f in steps_dir.iterdir()):
        raise StudioError(f"{steps_dir.name} holds files this export did not write; it is left as it is.",
                          "Choose another file name or folder for the export.", status=409)
    for sv in states or []:                               # a state is saved next to the file, never anywhere else
        f = str(sv.get("file") or "")
        if (not f.lower().endswith(".fcstd") or Path(f).name != f or f in (".", "..") or "\\" in f
                or f.lower() == target.name.lower()):
            raise StudioError(f"A state's file must be a plain .FCStd name next to the export, not {f!r}.",
                              'states: [{"file": "edited.FCStd", "values": {"key": value}}]', status=400)
    # Everything is written in a pending folder first and moved next to the file only when FreeCAD saved it and it is
    # the design: a refused or failed export leaves the previous export, its script and its steps as they were.
    pending = target.parent / f"{target.stem}_pending"
    hold.enter_context(_export_lock(target, StudioError))
    _clear_pending(pending, target, StudioError)
    _make_pending(pending)
    stage_steps, stage_script = pending / steps_dir.name, pending / script.name
    plan = st._k("partdesign_plan", key=st.geometry_key(p, rid, vals), recipe_id=rid, values=vals,
                 out_dir=str(stage_steps), binds=bindings(src), p=p)
    if strict and plan.get("parts"):
        n = len(plan["parts"])
        shutil.rmtree(pending, ignore_errors=True)
        raise StudioError(
            f"Not written: this design is {n} separate solids, and a native PartDesign file holds one Body with one "
            f"solid (it would need {n} PartDesign Bodies).",
            "Make it one solid (join the parts in the design), or export each part as a design of its own (one Body "
            f"per part); or export with {NOT_STRICT.split(' writes ')[0]}, which writes one PartDesign Body per part "
            "in one file, each native where it can be.", status=422, parts=n, refused=[])
    recipe = st.recipe(p)
    params = []
    for k, val in vals.items():
        try:
            sp = recipe.spec(k)
            label, unit, lo, hi = sp.label, sp.unit, sp.min, sp.max
        except Exception:                                 # noqa: BLE001
            label, unit, lo, hi = k, "", None, None
        params.append({"key": k, "alias": alias_of(k), "label": label, "value": float(val), "unit": unit,
                       "source": rev.get("provenance", {}).get(k, {}).get("source", "assumed"), "min": lo, "max": hi})
    plan = {**plan, "doc": re.sub(r"[^A-Za-z0-9_]", "_", p["name"])[:40] or "FormStudio", "label": p["name"],
            "params": params, "fcstd": target.name, "here": "", "steps_dir": steps_dir.name}
    # the B-rep files sit in the steps folder: the plan names them relative to it
    for s in all_steps(plan):
        for d in [s] + list(s.get("parts") or []):
            for k in ("brep", "before_brep"):
                if d.get(k):
                    d[k] = f"{steps_dir.name}/{d[k]}"
    plan["final_brep"] = f"{steps_dir.name}/{plan['final_brep']}"
    if edit:
        plan["edit"] = {k: float(x) for k, x in edit.items()}
    plan["strict"] = bool(strict)
    plan["final_tol"] = FINAL_TOL                       # the script itself fails (exit 1) past this, too

    def failed(res):
        from . import compat
        why = compat.wrap_message("freecad", cad_bridges.version(exe), res.get("error", ""), res.get("trace", ""))
        return StudioError("FreeCAD could not build the PartDesign tree: " + (f"{why[0]} {why[1]}" if why else
                           res.get("error", "")), "Nothing was replaced; the script that failed is kept in "
                           + str(stage_script), status=422)
    # 1. the checked run: every step against Form Studio's solid; nothing is saved
    stage_script.write_text(script_text({**plan, "dry": True}, p["name"]), encoding="utf-8")
    res = run_freecad(exe, stage_script, timeout)
    if not res.get("ok"):
        raise failed(res)
    summary = summarise(plan, res, params, strict)
    if strict and (summary["refused"] or not (res.get("lint") or {}).get("native_only", True)):
        raise StudioError(
            f"Not written: {len(summary['refused'])} step(s) have no native PartDesign form here "
            f"({', '.join(r['feature'] for r in summary['refused'])}). Exports are strict by default; {NOT_STRICT}."
            if summary["refused"] else
            "Not written: the file would not be native PartDesign (" + "; ".join(res["lint"]["problems"]) + "). "
            f"Exports are strict by default; {NOT_STRICT}.",
            "Build each refused step with the construction named for it (refused[].use), or export with strict=False "
            "(MCP) or --not-strict (CLI) for a file that holds those steps as frozen solids (not native).", status=422,
            refused=summary["refused"], lint=res.get("lint"), features=summary["features"], script=str(stage_script))
    # 2. the script that is kept: the checked run's choices, any solid a frozen step needs inside it; it saves
    keep = {**plan, "decisions": res.get("decisions") or {}, "states": [
        {"file": sv["file"], "cells": {k: float(x) for k, x in sv["values"].items()}} for sv in states or []]}
    keep["inline"] = _inline_solids(keep, pending)
    stage_script.write_text(script_text(keep, p["name"]), encoding="utf-8")
    res2 = run_freecad(exe, stage_script, timeout)
    if not res2.get("ok"):
        raise failed(res2)
    if not res2.get("saved") or not (pending / target.name).is_file():
        lint2 = res2.get("lint") or {}
        raise StudioError("Not written: FreeCAD's final run did not save the file"
                          + (" (it would not be native PartDesign: " + "; ".join(lint2.get("problems") or []) + ")"
                             if res2.get("strict_failed") else "") + ".",
                          f"Nothing was replaced. {NOT_STRICT[0].upper()}{NOT_STRICT[1:]}; the script is kept in "
                          + str(stage_script), status=422, lint=lint2 or None, script=str(stage_script))
    fd = res2.get("final_dev")
    if fd is None or fd > FINAL_TOL:                     # an empty Body, or another solid, is never a success
        raise StudioError("Not written: the file FreeCAD built is not the design ("
                          + ("it has no solid" if fd is None or (res2.get("freecad") or {}).get("volume", 0) <= 0
                             else f"{fd * 100:.3g}% of the volume differs") + ").",
                          "Nothing was replaced; the steps' report says which step went wrong. The script is kept in "
                          + str(stage_script), status=422, features=summary["features"], script=str(stage_script),
                          final_deviation=fd)
    if res2.get("failed"):                               # the kept script's own verdict: it exited 1 for these
        raise StudioError("Not written: the kept script's own check failed (" + "; ".join(res2["failed"]) + ").",
                          "Nothing was replaced; the script is kept in " + str(stage_script), status=422,
                          failed=res2["failed"], script=str(stage_script))
    _swap_in(pending, target, steps_dir, script, [sv["file"] for sv in states or []], StudioError)
    res2.update(_moved(res2, pending, target.parent))
    for k in ("final_dev", "freecad"):                  # the kept file's own numbers
        if res2.get(k) is not None:
            res[k] = res2[k]
    res.update({k: res2[k] for k in ("lint", "sheet", "saved", "states", "edit", "invalid", "aliases") if k in res2})
    out_rep = {"fcstd": str(target) if res2.get("saved") else None, "script": str(script), "steps_dir": str(steps_dir),
               "strict": bool(strict), "lint": res.get("lint"), "sheet": res.get("sheet"),
               "self_contained": "the script rebuilds the file(s) without the steps folder (the folder holds the "
                                 "solids each step was checked against)",
               "freecad": res.get("version"), "revision": rev["n"], **summary,
               "parity": parity(plan["final"], res.get("freecad")),
               "final_deviation": round(res.get("final_dev", 1.0), 8) if res.get("final_dev") is not None else None,
               "notes": res.get("notes") or [], "toponaming": TOPONAMING,
               "evidence": "computed: built and recomputed in FreeCAD " + str(res.get("version")) + ", compared with "
                           "Form Studio's B-rep (volume, bounding box, face count, symmetric difference per feature)"}
    if res.get("invalid"):
        out_rep["invalid_in_freecad"] = res["invalid"]
    for sv, got in zip(states or [], res.get("states") or []):
        new = {**vals, **{k: float(x) for k, x in sv["values"].items()}}
        try:
            mine = st._k("partdesign_solid", key=st.geometry_key(p, rid, new), recipe_id=rid, values=new, p=p)
        except Exception:                                 # noqa: BLE001
            mine = None
        got["parity"] = parity(mine, got.get("freecad")) if mine else None
        got["values"] = sv["values"]
        if got.get("missing"):
            got["note"] = ("these parameters drive no feature in the file, so the saved state does not change with "
                           "them: " + ", ".join(got["missing"]))
    if res.get("states"):
        out_rep["states"] = res["states"]
    if edit:
        theirs = (res.get("edit") or {}).get("freecad")
        new = {**vals, **{k: float(x) for k, x in edit.items()}}
        try:
            mine = st._k("partdesign_solid", key=st.geometry_key(p, rid, new), recipe_id=rid, values=new, p=p)
        except Exception as e:                            # noqa: BLE001
            mine = None
            out_rep["edit_note"] = f"Form Studio did not build these values: {e}"
        out_rep["edit"] = {"values": edit, "freecad": theirs, "invalid": (res.get("edit") or {}).get("invalid"),
                           **({"parity": parity(mine, theirs)} if mine and theirs else {}), "saved": False,
                           "note": "The edit was made on a copy in memory; the saved file keeps the exported values."}
    return out_rep


PENDING_OK = {".brep", ".py", ".fcstd", ".fcbak"}
PENDING_MARK = ".form-export"                         # written in a pending folder this export made, first thing
PREVIOUS = ".previous"                                # the previous export while the new one is moved in


def _clear_pending(pending: Path, target: Path, err) -> None:
    """The pending folder of an export that did not finish (a refusal keeps its script there): removed before the
    next run, but only when this export made it (its marker is there) and it holds nothing but what an export
    writes. A folder of the same name without the marker is the person's own and is never touched."""
    if not pending.exists() and not pending.is_symlink():
        return
    if pending.is_symlink() or not pending.is_dir() or not (pending / PENDING_MARK).is_file():
        raise err(f"{pending.name} exists and is not a folder this export made; it is left as it is.",
                  "Choose another file name or folder for the export.", status=409)
    back = pending / PREVIOUS
    if back.exists() and any(back.iterdir()):
        raise err(f"{pending.name} holds the previous export ({PREVIOUS}), which could not be put back after a "
                  "failed replace; it is left as it is.",
                  f"Move the files in {back} back next to {target.name} (or delete them), then export again.",
                  status=409)
    for f in pending.rglob("*"):
        rel = f.relative_to(pending).parts
        if "__pycache__" in rel or f.suffix.lower() == ".pyc" or rel[0] in (PENDING_MARK, PREVIOUS):
            continue                                    # Python's own cache of the script, never the person's
        if f.is_file() and (f.suffix.lower() not in PENDING_OK or
                            (f.suffix == ".py" and MARK not in f.read_text(encoding="utf-8", errors="replace")[:400])):
            raise err(f"{pending.name} holds files this export did not write; it is left as it is.",
                      "Choose another file name or folder for the export.", status=409)
    shutil.rmtree(pending)


def _make_pending(pending: Path) -> None:
    pending.mkdir()                                     # under the export lock, after _clear_pending: never there
    (pending / PENDING_MARK).write_text("Form Studio export in progress; removed when it ends.\n", encoding="utf-8")


@contextlib.contextmanager
def _export_lock(target: Path, err):
    """One export to a file name at a time, across processes: a second one is refused (409), never interleaved."""
    d = Path(tempfile.gettempdir()) / "form-export-locks"
    d.mkdir(parents=True, exist_ok=True)
    f = d / (hashlib.sha256(str(target).casefold().encode("utf-8")).hexdigest()[:32] + ".lock")
    fd = os.open(f, os.O_RDWR | os.O_CREAT, 0o600)
    locked = False
    try:
        try:
            if fcntl:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            elif msvcrt:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            locked = True
        except OSError:
            raise err(f"Another export to {target.name} is running.",
                      "Wait for it to finish, or export to another file name.", status=409) from None
        yield
    finally:
        if locked:
            try:
                if fcntl:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                elif msvcrt:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
        os.close(fd)


def _swap_in(pending: Path, target: Path, steps_dir: Path, script: Path, states: list, err=None) -> None:
    """Move what the export wrote in the pending folder next to the file, replacing the previous export's: all or
    nothing. The previous files are first moved aside (pending/.previous); if any move fails (on Windows, a file
    open in another program) everything is put back as it was and err (409) says which file could not be replaced."""
    if err is None:
        from .studio import StudioError as err
    here = target.parent
    back = pending / PREVIOUS
    back.mkdir(exist_ok=True)
    names = [steps_dir.name, target.name, script.name, *states]
    aside, placed, now = [], [], None
    try:
        for n in names:
            now = n
            new, old = pending / n, here / n
            if not (new.exists() or n == steps_dir.name):
                continue                                # nothing new for it: the previous one stays
            if old.exists() or old.is_symlink():
                os.replace(old, back / n)
                aside.append(n)
            if new.exists():
                os.replace(new, old)
                placed.append(n)
    except OSError as e:
        lost = []
        for n in reversed(placed):
            try:
                os.replace(here / n, pending / n)
            except OSError:
                lost.append(n)
        for n in reversed(aside):
            try:
                os.replace(back / n, here / n)
            except OSError:
                lost.append(n)
        why = e.strerror or type(e).__name__
        raise err(f"Not written: {now} could not be replaced ({why})."
                  + (f" These could not be put back and are in {back}: {', '.join(lost)}." if lost else
                     " The previous export is as it was."),
                  f"Close {now} in any program that has it open (FreeCAD, a viewer, a sync client) and export again.",
                  status=409, file=str(here / now)) from None
    shutil.rmtree(pending, ignore_errors=True)


def _moved(res: dict, pending: Path, here: Path) -> dict:
    """The paths FreeCAD reported inside the pending folder, where they are now."""
    def fix(v):
        if isinstance(v, str) and v.startswith(str(pending)):
            return str(here / Path(v).relative_to(pending))
        return v
    out = {}
    if res.get("file"):
        out["file"] = fix(res["file"])
    if res.get("states"):
        out["states"] = [{**s, "file": fix(s.get("file"))} for s in res["states"]]
    return out


def _inline_solids(plan: dict, here: Path) -> dict:
    """The B-rep text of every solid the kept script builds with (a frozen step's solid, a frozen piece), so it
    rebuilds without the steps folder."""
    need = set()
    dec = plan.get("decisions") or {}
    for st in all_steps(plan):
        d = dec.get(str(st["i"])) or {}
        if d.get("how") == "frozen" and st.get("brep"):
            need.add(st["brep"])
        for j, part in enumerate(st.get("parts") or []):
            forced = (d.get("pieces") or [None] * (j + 1))[j] if d.get("how") == "pieces" else None
            if part.get("brep") and (part.get("op") == "frozen" or forced == "frozen"):
                need.add(part["brep"])
    out = {}
    for name in sorted(need):
        f = here / name
        if f.is_file():
            out[name] = f.read_text(encoding="utf-8", errors="replace")
    return out


def op_partdesign_solid(key, recipe_id, values, tol=0.05):
    """Volume, bounding box and face count of the design at these values (for the edit check)."""
    from . import kernel
    return _stats(kernel._brep(key, recipe_id, values)["shape"])


KERNEL_OPS["partdesign_solid"] = op_partdesign_solid


# ---- the command line: form export fcstd <project> ----------------------------------------------------------------

def main(argv=None) -> int:
    """form export fcstd <project> [--out PATH] [--edit key=value ...] [--state FILE key=value,...] [--not-strict]:
    prints the report as JSON."""
    import argparse

    from . import config
    from .studio import Studio, StudioError
    ap = argparse.ArgumentParser(prog="form export fcstd",
                                 description="The design as a FreeCAD PartDesign feature tree (.FCStd), built and "
                                             "checked in FreeCAD's command line.")
    ap.add_argument("project")
    ap.add_argument("--out", help="the .FCStd to write, or a folder (default: <project folder>/partdesign/)")
    ap.add_argument("--edit", nargs="*", default=[], metavar="KEY=VALUE",
                    help="also set these spreadsheet cells in FreeCAD, recompute and compare with Form Studio's build")
    ap.add_argument("--state", nargs=2, action="append", default=[], metavar=("FILE", "KEY=VALUE,..."),
                    help="also save the tree at these values as FILE next to it (from the same script)")
    ap.add_argument("--not-strict", action="store_true",
                    help="write steps with no native form as frozen solids (baked; not a native PartDesign file)")
    a = ap.parse_args(argv)
    states = []
    for name, kvs in a.state:
        try:
            states.append({"file": name, "values": {k: float(v) for k, v in (x.split("=", 1) for x in kvs.split(","))}})
        except ValueError:
            print(json.dumps({"error": {"message": f"--state takes FILE key=value,key=value, not {kvs!r}"}}))
            return 2
    edit = {}
    for kv in a.edit:
        k, sep, v = kv.partition("=")
        try:
            edit[k] = float(v)
        except ValueError:
            sep = ""
        if not sep:
            print(json.dumps({"error": {"message": f"--edit takes key=value, not {kv!r}"}}))
            return 2
    st = Studio(config.load())
    try:
        print(json.dumps(export(st, st.load(a.project), a.out, edit or None, strict=not a.not_strict,
                                states=states or None), indent=1, ensure_ascii=False, default=str))
        return 0
    except StudioError as e:
        print(json.dumps({"error": e.public()}, ensure_ascii=False))
        return 2
    finally:
        st.kernel.stop()
