"""The runtime of an Autodesk Fusion export (form/fusion.py writes it after the plan): run inside Fusion.

It is plain Python on Autodesk's public Fusion API (adsk.core, adsk.fusion) and nothing else from Autodesk. Every API
name it uses is in form/fusion.py FUSION_API, the allowlist the tests check it against. Fusion calls run(context).
Lengths given to adsk.core.Point3D are centimetres (Fusion's internal unit); every feature size is a ValueInput
string with its unit, or the name of a user parameter, so editing the parameter edits the model.
"""
import json
import math
import os
import traceback

import adsk.core
import adsk.fusion

LOG = []                                     # what happened, shown at the end and written next to the script


def _note(msg):
    LOG.append(msg)


def _here():
    try:
        return os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return os.getcwd()


def _pt(p):
    return adsk.core.Point3D.create(p[0] / 10.0, p[1] / 10.0, p[2] / 10.0)


def _val(expr):
    return adsk.core.ValueInput.createByString(expr)


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _world(pl, uv):
    o, x, z = pl["origin"], pl["x"], pl["z"]
    y = _cross(z, x)
    return [o[i] + uv[0] * x[i] + uv[1] * y[i] for i in range(3)]


class State:
    def __init__(self, design):
        self.design = design
        self.comp = design.rootComponent
        self.body = None
        self.feats = {}


# ---- geometry lookups (the mock test replaces these: they read real B-rep) ---------------------------------------

def pick_profiles(sketch, areas):
    """The profiles whose area (mm²) matches a region the plan names; all profiles when none match."""
    coll = adsk.core.ObjectCollection.create()
    left = list(areas)
    allp = []
    for i in range(sketch.profiles.count):
        pr = sketch.profiles.item(i)
        allp.append(pr)
        a = pr.areaProperties(adsk.fusion.CalculationAccuracy.MediumCalculationAccuracy).area * 100.0
        for j, want in enumerate(left):
            if abs(a - want) <= max(1e-3, 5e-3 * want):
                coll.add(pr)
                left.pop(j)
                break
    if left or coll.count == 0:
        _note("%s: %d region(s) not matched by area; all profiles used" % (sketch.name, len(left)))
        coll = adsk.core.ObjectCollection.create()
        for pr in allp:
            coll.add(pr)
    return coll


def _mid(edge):
    ok, s, e = edge.evaluator.getParameterExtents()
    ok, p = edge.evaluator.getPointAtParameter((s + e) / 2.0)
    return [p.x * 10.0, p.y * 10.0, p.z * 10.0]


def find_edges(body, sigs):
    coll = adsk.core.ObjectCollection.create()
    for sig in sigs:
        best, bd = None, 1e9
        want = sig.get("m") or sig["c"]
        for i in range(body.edges.count):
            e = body.edges.item(i)
            if abs(e.length * 10.0 - sig["l"]) > max(1e-3, 1e-4 * sig["l"]):
                continue
            d = math.dist(_mid(e), want)
            if d < bd:
                best, bd = e, d
        if best is None or bd > 0.05:
            raise RuntimeError("an edge (length %.3f mm) was not found on the body" % sig["l"])
        coll.add(best)
    return coll


def find_faces(body, sigs):
    coll = adsk.core.ObjectCollection.create()
    for sig in sigs:
        best, bd = None, 1e9
        for i in range(body.faces.count):
            f = body.faces.item(i)
            if abs(f.area * 100.0 - sig["a"]) > max(1e-3, 1e-4 * sig["a"]):
                continue
            c = f.centroid
            d = math.dist([c.x * 10.0, c.y * 10.0, c.z * 10.0], sig["c"])
            if d < bd:
                best, bd = f, d
        if best is None or bd > 0.05:
            raise RuntimeError("a face (area %.3f mm²) was not found on the body" % sig["a"])
        coll.add(best)
    return coll


def find_hole_face(body, origin, normal):
    p = _pt(origin)
    for i in range(body.faces.count):
        f = body.faces.item(i)
        pl = adsk.core.Plane.cast(f.geometry)
        if pl is None:
            continue
        n = pl.normal
        if n.x * normal[0] + n.y * normal[1] + n.z * normal[2] < 0.999:
            continue
        o = pl.origin
        if abs((p.x - o.x) * n.x + (p.y - o.y) * n.y + (p.z - o.z) * n.z) > 1e-5:
            continue
        if f.boundingBox.contains(p):
            return f
    raise RuntimeError("the face of a hole was not found on the body")


# ---- the timeline ----------------------------------------------------------------------------------------------

def _plane(S, pl, name):
    """A sketch plane: a base construction plane, offset when the plan's plane is not through the origin."""
    z = pl["z"]
    ax = max(range(3), key=lambda i: abs(z[i]))
    base = [S.comp.yZConstructionPlane, S.comp.xZConstructionPlane, S.comp.xYConstructionPlane][ax]
    if abs(pl["origin"][ax]) < 1e-9:
        return base
    bn = base.geometry.normal                             # the offset is along the base plane's own normal
    off = pl["origin"][ax] * ([bn.x, bn.y, bn.z][ax] or 1.0)
    if abs(off) < 1e-9:
        return base
    inp = S.comp.constructionPlanes.createInput()
    inp.setByOffset(base, _val("%.6g mm" % off))
    cp = S.comp.constructionPlanes.add(inp)
    cp.name = name + "_plane"
    return cp


def sketch(S, sk, name):
    pl = sk["plane"]
    s = S.comp.sketches.add(_plane(S, pl, name))
    s.name = name
    xd, yd = s.xDirection, s.yDirection
    n = xd.crossProduct(yd)
    S.flip = (n.x * pl["z"][0] + n.y * pl["z"][1] + n.z * pl["z"][2]) < 0

    def sp(uv):
        return s.modelToSketchSpace(_pt(_world(pl, uv)))
    lines, circles, arcs, pts = s.sketchCurves.sketchLines, s.sketchCurves.sketchCircles, s.sketchCurves.sketchArcs, \
        s.sketchPoints
    made = []
    for g in sk["geometry"]:
        if g["t"] == "line":
            e = lines.addByTwoPoints(sp(g["a"]), sp(g["b"]))
        elif g["t"] == "circle":
            e = circles.addByCenterRadius(sp(g["o"]), g["r"] / 10.0)
        elif g["t"] == "arc":
            a0, a1 = g["a0"], g["a1"]
            if a1 < a0:
                a1 += 2 * math.pi
            o, r = g["o"], g["r"]
            at = [[o[0] + r * math.cos(a), o[1] + r * math.sin(a)] for a in (a0, (a0 + a1) / 2.0, a1)]
            e = arcs.addByThreePoints(sp(at[0]), sp(at[1]), sp(at[2]))
        else:
            e = pts.add(sp(g["p"]))
        if g["t"] != "point" and g.get("c"):
            e.isConstruction = True
        made.append(e)
    want = {}                                             # (geometry, position) -> its point in sketch space
    for i, g in enumerate(sk["geometry"]):
        if g["t"] == "line":
            want[(i, 1)], want[(i, 2)] = g["a"], g["b"]
        elif g["t"] == "point":
            want[(i, 1)] = g["p"]
        else:
            want[(i, 3)] = g["o"]
            if g["t"] == "arc":
                want[(i, 1)] = [g["o"][0] + g["r"] * math.cos(g["a0"]), g["o"][1] + g["r"] * math.sin(g["a0"])]
                want[(i, 2)] = [g["o"][0] + g["r"] * math.cos(g["a1"]), g["o"][1] + g["r"] * math.sin(g["a1"])]

    def point(gi, pos):
        """The sketch point of entity gi nearest to where the plan has it (Fusion may number arc ends otherwise)."""
        e = made[gi]
        if sk["geometry"][gi]["t"] == "point":
            return e
        if pos == 3:
            return e.centerSketchPoint
        target = sp(want[(gi, pos)])
        cands = [e.startSketchPoint, e.endSketchPoint]
        return min(cands, key=lambda q: q.geometry.distanceTo(target))
    gc, dims = s.geometricConstraints, s.sketchDimensions
    for c in sk["constraints"]:
        t, a = c["t"], c["a"]
        try:
            if t == "Coincident":
                gc.addCoincident(point(a[0], a[1]), point(a[2], a[3]))
            elif t == "Horizontal":
                gc.addHorizontal(made[a[0]])
            elif t == "Vertical":
                gc.addVertical(made[a[0]])
            elif t == "Parallel":
                gc.addParallel(made[a[0]], made[a[1]])
            elif t == "Perpendicular":
                gc.addPerpendicular(made[a[0]], made[a[1]])
            elif t == "Tangent":
                gc.addTangent(made[a[0]], made[a[1]])
            elif t == "Equal":
                gc.addEqual(made[a[0]], made[a[1]])
            elif t in ("DistanceX", "DistanceY") and len(a) == 2:
                point(a[0], a[1]).isFixed = True              # a fixed point of our sketch
            elif c.get("expr"):                                # a named dimension, driven by its user parameter
                tp = sp(c.get("text") or [0.0, 0.0])
                if t == "Distance" and len(a) == 1:
                    d = dims.addDistanceDimension(made[a[0]].startSketchPoint, made[a[0]].endSketchPoint,
                                                  adsk.fusion.DimensionOrientations.AlignedDimensionOrientation, tp)
                elif t == "Distance":
                    d = dims.addDistanceDimension(point(a[0], a[1]), point(a[2], a[3]),
                                                  adsk.fusion.DimensionOrientations.AlignedDimensionOrientation, tp)
                elif t in ("DistanceX", "DistanceY"):
                    o = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation if t == "DistanceX" else \
                        adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
                    d = dims.addDistanceDimension(point(a[0], a[1]), point(a[2], a[3]), o, tp)
                elif t == "Radius":
                    d = dims.addRadialDimension(made[a[0]], tp)
                elif t == "Diameter":
                    d = dims.addDiameterDimension(made[a[0]], tp)
                elif t == "Angle":
                    d = dims.addAngularDimension(made[a[0]], made[a[1]], tp)
                else:
                    continue
                d.parameter.expression = c["expr"]
        except Exception as e:                                # a constraint Fusion refuses: noted, never hidden
            _note("%s: a %s constraint was not taken (%s)" % (name, t, e))
    return s, made


def _op(S, add):
    if S.body is None:
        return adsk.fusion.FeatureOperations.NewBodyFeatureOperation
    return adsk.fusion.FeatureOperations.JoinFeatureOperation if add else adsk.fusion.FeatureOperations.CutFeatureOperation


def _dir(S, positive):
    if S.flip:
        positive = not positive
    return adsk.fusion.ExtentDirections.PositiveExtentDirection if positive else \
        adsk.fusion.ExtentDirections.NegativeExtentDirection


def _body_of(S, f):
    if S.body is None and f.bodies.count:
        S.body = f.bodies.item(0)


def do_extrude(S, op):
    s, _ = sketch(S, op["sketch"], op["name"] + "_sketch")
    ex = S.comp.features.extrudeFeatures
    inp = ex.createInput(pick_profiles(s, op["sketch"]["regions"]), _op(S, op["add"]))
    if op.get("through"):
        if op.get("symmetric"):
            inp.setTwoSidesExtent(adsk.fusion.ThroughAllExtentDefinition.create(),
                                  adsk.fusion.ThroughAllExtentDefinition.create())
        else:
            inp.setOneSideExtent(adsk.fusion.ThroughAllExtentDefinition.create(), _dir(S, op["positive"]))
    elif op.get("symmetric"):
        inp.setSymmetricExtent(_val(op["depth"]), True)
    else:
        inp.setOneSideExtent(adsk.fusion.DistanceExtentDefinition.create(_val(op["depth"])), _dir(S, op["positive"]))
    f = ex.add(inp)
    _body_of(S, f)
    return f


def do_revolve(S, op):
    s, made = sketch(S, op["sketch"], op["name"] + "_sketch")
    rv = S.comp.features.revolveFeatures
    inp = rv.createInput(pick_profiles(s, op["sketch"]["regions"]), made[op["axis"]], _op(S, op["add"]))
    inp.setAngleExtent(bool(op.get("symmetric")), _val(op["angle"]))
    f = rv.add(inp)
    _body_of(S, f)
    return f


def do_fillet(S, op):
    fl = S.comp.features.filletFeatures
    inp = fl.createInput()
    inp.edgeSetInputs.addConstantRadiusEdgeSet(find_edges(S.body, op["edges"]), _val(op["size"]), False)
    return fl.add(inp)


def do_chamfer(S, op):
    ch = S.comp.features.chamferFeatures
    inp = ch.createInput2()
    inp.chamferEdgeSets.addEqualDistanceChamferEdgeSet(find_edges(S.body, op["edges"]), _val(op["size"]), False)
    return ch.add(inp)


def do_hole(S, op):
    hf = S.comp.features.holeFeatures
    if op["style"] == "counterbore":
        inp = hf.createCounterboreInput(_val(op["d"]), _val(op["head_d"]), _val(op["head_depth"]))
    elif op["style"] == "countersink":
        inp = hf.createCountersinkInput(_val(op["d"]), _val(op["head_d"]), _val("90 deg"))
    else:
        inp = hf.createSimpleInput(_val(op["d"]))
    inp.setPositionByPoint(find_hole_face(S.body, op["origin"], op["normal"]), _pt(op["origin"]))
    if op.get("depth"):
        inp.setDistanceExtent(_val(op["depth"]))
    else:
        inp.setAllExtent(adsk.fusion.ExtentDirections.PositiveExtentDirection)
    return hf.add(inp)


def _axis(S, v):
    i = max(range(3), key=lambda k: abs(v[k]))
    return [S.comp.xConstructionAxis, S.comp.yConstructionAxis, S.comp.zConstructionAxis][i]


def _entities(S, of):
    coll = adsk.core.ObjectCollection.create()
    for fid in of:
        coll.add(S.feats[fid])
    return coll


def do_linear_pattern(S, op):
    rp = S.comp.features.rectangularPatternFeatures
    inp = rp.createInput(_entities(S, op["of"]), _axis(S, op["axis"]), _val(op["count"]), _val(op["step"]),
                         adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    return rp.add(inp)


def do_polar_pattern(S, op):
    cp = S.comp.features.circularPatternFeatures
    inp = cp.createInput(_entities(S, op["of"]), _axis(S, op["axis"]))
    inp.quantity = _val(op["count"])
    inp.totalAngle = _val(op["total"])
    inp.isSymmetric = False
    return cp.add(inp)


def do_shell(S, op):
    sh = S.comp.features.shellFeatures
    inp = sh.createInput(find_faces(S.body, op["faces"]), False)
    inp.insideThickness = _val(op["thickness"])
    return sh.add(inp)


def do_step(S, op):
    """Not native: the solid Form Studio built after this feature, imported from its STEP file. The body before it
    is removed, so the timeline goes on from this solid. Its sizes are not bound to the user parameters."""
    path = os.path.join(_here(), op["step"])
    if not os.path.isfile(path):
        raise RuntimeError("the STEP file %s is not next to the script" % op["step"])
    app = adsk.core.Application.get()
    before = S.comp.occurrences.count
    if S.body is not None and op.get("replace", True):
        S.comp.features.removeFeatures.add(S.body)
    opts = app.importManager.createSTEPImportOptions(path)
    app.importManager.importToTarget(opts, S.comp)
    comp = S.comp
    if S.comp.occurrences.count > before:                # Fusion put the STEP in a component of its own
        comp = S.comp.occurrences.item(S.comp.occurrences.count - 1).component
        comp.name = op["name"]
    if op.get("replace", True):
        S.comp = comp
        S.body = comp.bRepBodies.item(comp.bRepBodies.count - 1) if comp.bRepBodies.count else None
    _note("%s: not native, imported from %s" % (op["name"], op["step"]))
    return None


DO = {"extrude": do_extrude, "revolve": do_revolve, "fillet": do_fillet, "chamfer": do_chamfer, "hole": do_hole,
      "linear_pattern": do_linear_pattern, "polar_pattern": do_polar_pattern, "shell": do_shell, "step": do_step}


def parameters(design, params):
    up = design.userParameters
    for p in params:
        have = up.itemByName(p["name"])
        if have:
            have.expression = p["expression"]
        else:
            up.add(p["name"], _val(p["expression"]), p["unit"], p["comment"])


def build(design, plan):
    S = State(design)
    S.flip = False
    parameters(design, plan["params"])
    for op in plan["ops"]:
        try:
            f = DO[op["op"]](S, op)
        except Exception as e:                                 # the feature fails in Fusion: say so, go on
            _note("%s: %s failed in Fusion (%s)" % (op["name"], op["op"], e))
            f = None
            if op.get("fallback"):
                try:
                    do_step(S, {"op": "step", "name": op["name"], "step": op["fallback"]})
                except Exception as e2:
                    _note("%s: the STEP fallback failed too (%s)" % (op["name"], e2))
        if f is not None:
            try:
                f.name = op["name"]
            except Exception:
                pass
            S.feats[op["feature"]] = f
    return S


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox("Open a design first (File > New Design), then run this script again.")
            return
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        build(design, PLAN)  # noqa: F821 - PLAN is written above this runtime by form/fusion.py
        try:
            with open(os.path.join(_here(), PLAN["log"]), "w", encoding="utf-8") as fh:  # noqa: F821
                json.dump({"log": LOG}, fh, indent=1)
        except Exception:
            pass
        ui.messageBox("Form Studio export rebuilt.\n" + ("\n".join(LOG[:30]) if LOG else "Every feature was taken."))
    except Exception:
        if ui:
            ui.messageBox("Failed:\n{}".format(traceback.format_exc()))
