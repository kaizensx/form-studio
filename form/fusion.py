"""Export for Autodesk Fusion: a design as a Python script that rebuilds a native, parametric timeline in Fusion.

    export(st, p, out=None)  ->  a script folder (Utilities > Scripts and Add-Ins > +), its STEP files and a report

"Autodesk Fusion" and "Fusion 360" are Autodesk's trademarks; they are used here only to say what the script is for.
Form Studio is not made or endorsed by Autodesk.

How it works. It shares the FreeCAD PartDesign export's analysis (form/partdesign.py): the kernel builds the design
once more with every hand feature watched (op `fusion_plan` runs op `partdesign_plan`) and writes each feature's solid
as B-rep and STEP. Each step of that plan is mapped here, without the kernel, to a Fusion operation:

    pad, pocket           sketch + ExtrudeFeature (Join / Cut / NewBody), distance, symmetric or through all
    revolution, groove    sketch + RevolveFeature about a sketch line
    fillet, chamfer       FilletFeature / ChamferFeature on the edges found again by length and midpoint
    hole                  HoleFeature: simple, counterbore or countersink (90 deg), at a point on its face
    linear/polar pattern  RectangularPatternFeature / CircularPatternFeature of the features they repeat
    thickness             ShellFeature, open at the face it removes

Every parameter becomes a Fusion user parameter (mm, deg or unitless), and every size taken from a parameter (feature
depths, radii, counts, and the sketch's named dimensions) is the parameter's name as its expression, so editing the
parameter in Fusion edits the model. Anything else is "not native": the solid after that step is imported from its
STEP file inside the script, with a comment, and listed in the report; a step that changes no solid (a datum plane,
a suppressed feature) is "not mapped". Nothing is dropped silently.

The script uses only Autodesk's public Fusion API (adsk.core, adsk.fusion). FUSION_API lists every name it uses, each
checked against Autodesk's published API reference; validate() parses a script and refuses any other API name. Fusion
is not run here: every result says "script not run in Fusion: unverified" until someone runs it in Fusion.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import shutil
from pathlib import Path

from .isolation import host_home, host_var

from . import partdesign

MARK = "Autodesk Fusion script written by Form Studio"
UNVERIFIED = "script not run in Fusion: unverified"
RUNTIME = Path(__file__).with_name("fusion_rt.py")
TRADEMARK = ("Autodesk Fusion is a trademark of Autodesk, Inc. This script is an export for it; Form Studio is not "
             "made or endorsed by Autodesk.")

# Every Autodesk API name the script uses, checked against Autodesk's published Fusion API reference
# (https://help.autodesk.com/view/fusion360/ENU/?guid=GUID-A92A4B10-3781-4925-94C6-47DA85A4F65A). Qualified as
# <namespace>.<Class>.<member>; the validator reads the member names.
FUSION_API = {
    "adsk.core.Application.get", "adsk.core.Application.activeProduct", "adsk.core.Application.userInterface",
    "adsk.core.Application.importManager", "adsk.core.UserInterface.messageBox",
    "adsk.core.ValueInput.createByString", "adsk.core.Point3D.create", "adsk.core.Point3D.x", "adsk.core.Point3D.y",
    "adsk.core.Point3D.z", "adsk.core.Point3D.distanceTo", "adsk.core.Vector3D.crossProduct",
    "adsk.core.Vector3D.x", "adsk.core.Vector3D.y", "adsk.core.Vector3D.z",
    "adsk.core.ObjectCollection.create", "adsk.core.ObjectCollection.add", "adsk.core.ObjectCollection.count",
    "adsk.core.Plane.cast", "adsk.core.Plane.normal", "adsk.core.Plane.origin", "adsk.core.BoundingBox3D.contains",
    "adsk.core.CurveEvaluator3D.getParameterExtents", "adsk.core.CurveEvaluator3D.getPointAtParameter",
    "adsk.core.ImportManager.createSTEPImportOptions", "adsk.core.ImportManager.importToTarget",
    "adsk.fusion.Design.cast", "adsk.fusion.Design.rootComponent", "adsk.fusion.Design.userParameters",
    "adsk.fusion.Design.designType", "adsk.fusion.DesignTypes.ParametricDesignType",
    "adsk.fusion.UserParameters.add", "adsk.fusion.UserParameters.itemByName", "adsk.fusion.UserParameter.expression",
    "adsk.fusion.Component.sketches", "adsk.fusion.Component.features", "adsk.fusion.Component.constructionPlanes",
    "adsk.fusion.Component.xYConstructionPlane", "adsk.fusion.Component.xZConstructionPlane",
    "adsk.fusion.Component.yZConstructionPlane", "adsk.fusion.Component.xConstructionAxis",
    "adsk.fusion.Component.yConstructionAxis", "adsk.fusion.Component.zConstructionAxis",
    "adsk.fusion.Component.occurrences", "adsk.fusion.Component.bRepBodies", "adsk.fusion.Component.name",
    "adsk.fusion.Occurrences.count", "adsk.fusion.Occurrences.item", "adsk.fusion.Occurrence.component",
    "adsk.fusion.BRepBodies.count", "adsk.fusion.BRepBodies.item",
    "adsk.fusion.ConstructionPlanes.createInput", "adsk.fusion.ConstructionPlanes.add",
    "adsk.fusion.ConstructionPlaneInput.setByOffset", "adsk.fusion.ConstructionPlane.geometry",
    "adsk.fusion.ConstructionPlane.name",
    "adsk.fusion.Sketches.add", "adsk.fusion.Sketch.name", "adsk.fusion.Sketch.xDirection",
    "adsk.fusion.Sketch.yDirection", "adsk.fusion.Sketch.modelToSketchSpace", "adsk.fusion.Sketch.sketchCurves",
    "adsk.fusion.Sketch.sketchPoints", "adsk.fusion.Sketch.profiles", "adsk.fusion.Sketch.geometricConstraints",
    "adsk.fusion.Sketch.sketchDimensions", "adsk.fusion.SketchCurves.sketchLines",
    "adsk.fusion.SketchCurves.sketchCircles", "adsk.fusion.SketchCurves.sketchArcs",
    "adsk.fusion.SketchLines.addByTwoPoints", "adsk.fusion.SketchCircles.addByCenterRadius",
    "adsk.fusion.SketchArcs.addByThreePoints", "adsk.fusion.SketchPoints.add",
    "adsk.fusion.SketchCurve.isConstruction", "adsk.fusion.SketchLine.startSketchPoint",
    "adsk.fusion.SketchLine.endSketchPoint", "adsk.fusion.SketchArc.centerSketchPoint",
    "adsk.fusion.SketchPoint.geometry", "adsk.fusion.SketchPoint.isFixed",
    "adsk.fusion.GeometricConstraints.addCoincident", "adsk.fusion.GeometricConstraints.addHorizontal",
    "adsk.fusion.GeometricConstraints.addVertical", "adsk.fusion.GeometricConstraints.addParallel",
    "adsk.fusion.GeometricConstraints.addPerpendicular", "adsk.fusion.GeometricConstraints.addTangent",
    "adsk.fusion.GeometricConstraints.addEqual",
    "adsk.fusion.SketchDimensions.addDistanceDimension", "adsk.fusion.SketchDimensions.addRadialDimension",
    "adsk.fusion.SketchDimensions.addDiameterDimension", "adsk.fusion.SketchDimensions.addAngularDimension",
    "adsk.fusion.SketchDimension.parameter", "adsk.fusion.ModelParameter.expression",
    "adsk.fusion.DimensionOrientations.AlignedDimensionOrientation",
    "adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation",
    "adsk.fusion.DimensionOrientations.VerticalDimensionOrientation",
    "adsk.fusion.Profiles.count", "adsk.fusion.Profiles.item", "adsk.fusion.Profile.areaProperties",
    "adsk.fusion.AreaProperties.area", "adsk.fusion.CalculationAccuracy.MediumCalculationAccuracy",
    "adsk.fusion.Features.extrudeFeatures", "adsk.fusion.Features.revolveFeatures",
    "adsk.fusion.Features.filletFeatures", "adsk.fusion.Features.chamferFeatures", "adsk.fusion.Features.holeFeatures",
    "adsk.fusion.Features.rectangularPatternFeatures", "adsk.fusion.Features.circularPatternFeatures",
    "adsk.fusion.Features.shellFeatures", "adsk.fusion.Features.removeFeatures",
    "adsk.fusion.FeatureOperations.NewBodyFeatureOperation", "adsk.fusion.FeatureOperations.JoinFeatureOperation",
    "adsk.fusion.FeatureOperations.CutFeatureOperation",
    "adsk.fusion.ExtentDirections.PositiveExtentDirection", "adsk.fusion.ExtentDirections.NegativeExtentDirection",
    "adsk.fusion.ExtrudeFeatures.createInput", "adsk.fusion.ExtrudeFeatures.add",
    "adsk.fusion.ExtrudeFeatureInput.setOneSideExtent", "adsk.fusion.ExtrudeFeatureInput.setSymmetricExtent",
    "adsk.fusion.ExtrudeFeatureInput.setTwoSidesExtent", "adsk.fusion.DistanceExtentDefinition.create",
    "adsk.fusion.ThroughAllExtentDefinition.create",
    "adsk.fusion.RevolveFeatures.createInput", "adsk.fusion.RevolveFeatures.add",
    "adsk.fusion.RevolveFeatureInput.setAngleExtent",
    "adsk.fusion.FilletFeatures.createInput", "adsk.fusion.FilletFeatures.add",
    "adsk.fusion.FilletFeatureInput.edgeSetInputs", "adsk.fusion.FilletEdgeSetInputs.addConstantRadiusEdgeSet",
    "adsk.fusion.ChamferFeatures.createInput2", "adsk.fusion.ChamferFeatures.add",
    "adsk.fusion.ChamferFeatureInput.chamferEdgeSets", "adsk.fusion.ChamferEdgeSets.addEqualDistanceChamferEdgeSet",
    "adsk.fusion.HoleFeatures.createSimpleInput", "adsk.fusion.HoleFeatures.createCounterboreInput",
    "adsk.fusion.HoleFeatures.createCountersinkInput", "adsk.fusion.HoleFeatures.add",
    "adsk.fusion.HoleFeatureInput.setPositionByPoint", "adsk.fusion.HoleFeatureInput.setDistanceExtent",
    "adsk.fusion.HoleFeatureInput.setAllExtent",
    "adsk.fusion.RectangularPatternFeatures.createInput", "adsk.fusion.RectangularPatternFeatures.add",
    "adsk.fusion.PatternDistanceType.SpacingPatternDistanceType",
    "adsk.fusion.CircularPatternFeatures.createInput", "adsk.fusion.CircularPatternFeatures.add",
    "adsk.fusion.CircularPatternFeatureInput.quantity", "adsk.fusion.CircularPatternFeatureInput.totalAngle",
    "adsk.fusion.CircularPatternFeatureInput.isSymmetric",
    "adsk.fusion.ShellFeatures.createInput", "adsk.fusion.ShellFeatures.add",
    "adsk.fusion.ShellFeatureInput.insideThickness", "adsk.fusion.RemoveFeatures.add",
    "adsk.fusion.ExtrudeFeature.bodies", "adsk.fusion.ExtrudeFeature.name",
    "adsk.fusion.BRepBody.edges", "adsk.fusion.BRepBody.faces", "adsk.fusion.BRepEdges.count",
    "adsk.fusion.BRepEdges.item", "adsk.fusion.BRepEdge.length", "adsk.fusion.BRepEdge.evaluator",
    "adsk.fusion.BRepFaces.count", "adsk.fusion.BRepFaces.item", "adsk.fusion.BRepFace.area",
    "adsk.fusion.BRepFace.centroid", "adsk.fusion.BRepFace.geometry", "adsk.fusion.BRepFace.boundingBox",
}
API_MEMBERS = {n.rsplit(".", 1)[1] for n in FUSION_API}
API_CLASSES = {n.rsplit(".", 1)[0] for n in FUSION_API}
API_CLASS_NAMES = {c.rsplit(".", 1)[1] for c in API_CLASSES}
# attribute names of plain Python (lists, dicts, os, math, json, files) the runtime uses: not Autodesk API
PY_NAMES = {"append", "pop", "get", "items", "path", "dirname", "abspath", "join", "isfile", "getcwd", "dist", "cos",
            "sin", "pi", "dump", "format", "format_exc", "core", "fusion", "body", "comp", "feats", "flip", "design"}
# Fusion refuses a user parameter named like a unit or a function of its expressions
RESERVED = {"mm", "cm", "m", "in", "ft", "deg", "rad", "pi", "e", "sin", "cos", "tan", "sqrt", "abs", "min", "max",
            "floor", "ceil", "round", "exp", "ln", "log", "sign", "um", "km", "yd", "mi"}


# ---- parameters ------------------------------------------------------------------------------------------------

def param_name(key: str) -> str:
    a = partdesign.alias_of(key)
    return "p_" + a if a.lower() in RESERVED else a


def fusion_unit(unit: str) -> str:
    u = (unit or "").strip()
    return {"mm": "mm", "°": "deg", "deg": "deg", "degrees": "deg"}.get(u, "")


def expression(value: float, unit: str) -> str:
    s = f"{float(value):.10g}"
    return f"{s} {unit}" if unit else s


def parse_expression(expr: str) -> tuple[float, str]:
    """A literal expression this module writes back to (value, unit): "12.5 mm" -> (12.5, "mm")."""
    m = re.fullmatch(r"\s*(-?[0-9.eE+-]+)\s*([a-z]*)\s*", expr)
    if not m:
        raise ValueError(f"not a literal expression: {expr!r}")
    return float(m.group(1)), m.group(2)


def user_parameters(params: list) -> list:
    out = []
    for p in params:
        u = fusion_unit(p.get("unit", ""))
        note = f"{p.get('label') or p['key']} (Form Studio parameter {p['key']}, {p.get('source', 'assumed')})"
        if p.get("unit") and not u:
            note += f"; unit {p['unit']} kept as a number"
        out.append({"key": p["key"], "name": param_name(p["key"]), "unit": u, "value": float(p["value"]),
                    "expression": expression(p["value"], u), "comment": note[:120]})
    return out


# ---- sketch regions: which profiles a feature takes ------------------------------------------------------------

def _poly(g) -> list:
    if g["t"] == "line":
        return [tuple(g["a"]), tuple(g["b"])]
    a0, a1 = g["a0"], g["a1"]
    if a1 < a0:
        a1 += 2 * math.pi
    o, r = g["o"], g["r"]
    n = max(8, int(64 * (a1 - a0) / (2 * math.pi)))
    return [(o[0] + r * math.cos(a0 + (a1 - a0) * i / n), o[1] + r * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


def _area(pts) -> float:
    return 0.5 * sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))


def _inside(p, poly) -> bool:
    x, y, c = p[0], p[1], False
    for i in range(len(poly) - 1):
        (x1, y1), (x2, y2) = poly[i], poly[i + 1]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def loops(geometry: list, tol: float = 1e-6) -> list:
    """Closed loops of the profile geometry (construction left out), each as a closed polyline."""
    out, segs = [], []
    for g in geometry:
        if g.get("c") or g["t"] == "point":
            continue
        if g["t"] == "circle":
            o, r = g["o"], g["r"]
            out.append([(o[0] + r * math.cos(2 * math.pi * i / 64), o[1] + r * math.sin(2 * math.pi * i / 64))
                        for i in range(65)])
        else:
            segs.append(_poly(g))
    while segs:
        chain = segs.pop(0)
        grown = True
        while grown and math.dist(chain[0], chain[-1]) > tol:
            grown = False
            for i, s in enumerate(segs):
                if math.dist(chain[-1], s[0]) <= tol:
                    chain += s[1:]
                elif math.dist(chain[-1], s[-1]) <= tol:
                    chain += s[::-1][1:]
                else:
                    continue
                segs.pop(i)
                grown = True
                break
        if math.dist(chain[0], chain[-1]) <= tol and len(chain) > 3:
            out.append(chain)
    return out


def regions(geometry: list) -> list:
    """Areas (mm²) of the regions an extrude of this sketch fills: loops at even depth minus the loops just inside."""
    ls = loops(geometry)
    inside = [[j for j, o in enumerate(ls) if j != i and _inside(lp[0], o) and abs(_area(o)) > abs(_area(lp))]
              for i, lp in enumerate(ls)]
    out = []
    for i, lp in enumerate(ls):
        if len(inside[i]) % 2:
            continue
        holes = [j for j in range(len(ls)) if i in inside[j] and len(inside[j]) == len(inside[i]) + 1]
        out.append(round(abs(_area(lp)) - sum(abs(_area(ls[j])) for j in holes), 6))
    return out


# ---- mapping a plan step to a Fusion operation -----------------------------------------------------------------

class NotNative(Exception):
    """A step with no Fusion equivalent in this export: imported as STEP, saying why."""


def _axis_index(v, what) -> int:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    i = max(range(3), key=lambda k: abs(v[k]))
    if abs(abs(v[i]) / n - 1) > 1e-6:
        raise NotNative(f"{what} is not along a world axis (X, Y or Z)")
    return i


def _sketch(sk: dict, names: dict, what: str, bound: list | None = None) -> dict:
    pl = sk["plane"]
    _axis_index(pl["z"], f"the sketch plane of {what}")
    cons = []
    for c in sk["constraints"]:
        c = dict(c)
        if c.get("bind") in names:
            c["expr"] = names[c["bind"]]
            if bound is not None:
                bound.append(c["bind"])
        cons.append(c)
    reg = regions(sk["geometry"])
    if not reg:
        raise NotNative(f"the sketch of {what} has no closed region")
    return {"plane": {k: pl[k] for k in ("origin", "x", "z")}, "geometry": sk["geometry"], "constraints": cons,
            "regions": reg}


def _axis_entity(sk: dict, ref: str) -> int:
    """Sketcher's Edge<n> (profile lines, from 1) or Axis<n> (construction lines, from 0) as a geometry index."""
    m = re.fullmatch(r"(Edge|Axis)(\d+)", ref or "")
    if not m:
        raise NotNative(f"the revolve axis {ref!r} is not a line of its sketch")
    construction, n = m.group(1) == "Axis", int(m.group(2)) - (0 if m.group(1) == "Axis" else 1)
    k = -1
    for i, g in enumerate(sk["geometry"]):
        if g["t"] == "line" and bool(g.get("c")) == construction:
            k += 1
            if k == n:
                return i
    raise NotNative(f"the revolve axis {ref} was not found in its sketch")


def map_step(st: dict, names: dict, units: dict, native: set) -> tuple[dict, list]:
    """One plan step as a Fusion operation and the parameters it binds; raises NotNative with the reason."""
    kind, fid, b = st["kind"], st["feature"], st.get("bind") or {}
    bound = []

    def E(slot, value, unit):
        key = b.get(slot)
        if key and key in names:
            bound.append(key)
            return names[key]
        return expression(value, unit)
    op = {"feature": fid, "name": re.sub(r"[^A-Za-z0-9_]", "_", fid)}
    if kind in ("pad", "pocket"):
        add = kind == "pad"
        op.update(op="extrude", add=add, sketch=_sketch(st["sketch"], names, fid, bound))
        if st.get("ends"):
            s1 = st.get("side1") or {}
            if st.get("side2") or st.get("taper") or st.get("offset") or s1.get("computed") or \
                    s1.get("Type") not in ("Length", "ThroughAll", "UpToLast"):
                raise NotNative(f"an extrude ending {s1.get('Type')} or with a second side, taper or offset")
            op["positive"] = add != bool(st.get("reversed"))
            if s1.get("Type") == "Length":
                op["depth"] = E("depth", s1["Length"], "mm")
            else:
                op["through"] = True
            op["symmetric"] = bool(st.get("midplane"))
        else:
            op["positive"] = add
            if st.get("through"):
                op.update(through=True, symmetric=bool(st.get("midplane")))
            else:
                op["depth"] = E("depth", st["depth"], "mm")
    elif kind in ("revolution", "groove"):
        if st.get("upto_face") or st.get("angle2"):
            raise NotNative("a revolve up to a face or with a second angle")
        op.update(op="revolve", add=kind == "revolution", sketch=_sketch(st["sketch"], names, fid, bound),
                  axis=_axis_entity(st["sketch"], st.get("axis_ref")), angle=E("angle", st["angle"], "deg"),
                  symmetric=bool(st.get("midplane")))
        if abs(st["angle"] - 360) > 1e-9 and not st.get("midplane"):
            op["note"] = "a partial revolve: which way Fusion turns it is unverified"
    elif kind in ("fillet", "chamfer"):
        op.update(op=kind, size=E("size", st["size"], "mm"), edges=st["edges"])
    elif kind == "hole":
        if st["style"] not in ("plain", "counterbore", "countersink"):
            raise NotNative(f"a {st['style']} hole")
        op.update(op="hole", style=st["style"], origin=st["origin"], normal=st["normal"], d=E("d", st["d"], "mm"))
        if st.get("depth"):
            op["depth"] = E("depth", st["depth"], "mm")
        if st["style"] != "plain":
            op["head_d"] = E("head_d", st["head_d"], "mm")
            op["head_depth"] = E("head_depth", st["head_depth"], "mm")
    elif kind in ("linear_pattern", "polar_pattern"):
        of = [st["of"]] if isinstance(st["of"], str) else list(st["of"])
        missing = [o for o in of if o not in native]
        if missing:
            raise NotNative(f"it repeats {', '.join(missing)}, which is not native here")
        i = _axis_index(st["axis"], "the pattern axis")
        count = E("count", st["count"], "")
        op.update(op=kind, of=of, axis=[1.0 if k == i else 0.0 for k in range(3)], count=count)
        if kind == "linear_pattern":
            step = E("step", st["step"], "mm")
            op["step"] = step if st["axis"][i] > 0 else f"-({step})"
        else:
            if math.dist(st.get("origin") or (0, 0, 0), (0, 0, 0)) > 1e-9:
                raise NotNative("a polar pattern about an axis not through the origin")
            sign = "" if st["axis"][i] > 0 else "-"
            op["total"] = f"{sign}({E('step', st['step'], 'deg')}) * ({count} - 1)"
    elif kind == "thickness":
        op.update(op="shell", faces=st["faces"], thickness=E("thickness", st["thickness"], "mm"))
    elif kind == "prism":
        raise NotNative(st.get("note") or "free code, decomposed for FreeCAD only")
    else:
        raise NotNative(st.get("why") or f"{kind} has no Fusion operation in this export")
    return op, bound


# A design of several solids: the PartDesign plan gives each part its own history; the Fusion script brings each part
# in as one STEP component of its finished solid.
PART_WHY = "one of several solids: it comes in as one STEP component of its finished solid; its features are not rebuilt"

UNMAPPED = {"empty": "changes no solid", "suppressed": "suppressed in Form Studio",
            "skipped": "left out of the build in Form Studio too"}


def fusion_plan(plan: dict, params: list, step_dir: str) -> tuple[dict, list]:
    """The plan the runtime builds from (params and ops) and the report, one row per feature. No kernel."""
    ups = user_parameters(params)
    names = {u["key"]: u["name"] for u in ups}
    units = {u["key"]: u["unit"] for u in ups}
    ops, rows, native = [], [], set()
    for k, part in enumerate(plan.get("parts") or []):     # several solids: one component each, from STEP
        name = re.sub(r"[^A-Za-z0-9_]", "_", part["feature"])
        if not part.get("brep"):                          # a part no step of the design made a solid for
            rows.append({"feature": part["feature"], "label": part.get("label", ""), "form": "part",
                         "status": "not mapped", "fusion": "", "why": "changes no solid", "params": []})
            continue
        why = part.get("why") or PART_WHY
        ops.append({"op": "step", "feature": part["feature"], "name": name, "replace": False,
                    "step": f"{step_dir}/{Path(part['brep']).stem}.step", "comment": "NOT NATIVE: " + why})
        rows.append({"feature": part["feature"], "label": part.get("label", ""), "form": "part", "status": "not native",
                     "fusion": "STEP import", "why": why, "params": []})
    for st in plan.get("steps") or []:
        row = {"feature": st["feature"], "label": st.get("label", ""), "form": st["kind"]}
        if st["kind"] in UNMAPPED or not st.get("brep"):
            why = st.get("why") or UNMAPPED.get(st["kind"], "changes no solid")
            if st["kind"] == "empty" and st.get("plane"):
                why = "a datum plane: changes no solid, not rebuilt"
            rows.append({**row, "status": "not mapped", "fusion": None, "why": why, "params": []})
            continue
        step = f"{step_dir}/{Path(st['brep']).stem}.step"
        try:
            op, bound = map_step(st, names, units, native)
            op["fallback"] = step
            ops.append(op)
            native.add(st["feature"])
            rows.append({**row, "status": "native", "fusion": op["op"], "params": sorted(set(bound)),
                         **({"note": op["note"]} if op.get("note") else {})})
        except NotNative as e:
            ops.append({"op": "step", "feature": st["feature"], "name": re.sub(r"[^A-Za-z0-9_]", "_", st["feature"]),
                        "step": step, "comment": f"NOT NATIVE: {e}"})
            rows.append({**row, "status": "not native", "fusion": "STEP import", "why": str(e), "params": []})
    return {"params": ups, "ops": ops}, rows


# ---- the script ------------------------------------------------------------------------------------------------

def script_text(fplan: dict, rows: list, title: str = "") -> str:
    lines = ["# -*- coding: utf-8 -*-", f"# {MARK}{(' for ' + title) if title else ''}.",
             f"# {TRADEMARK}",
             "# Run it in Autodesk Fusion: Utilities > Scripts and Add-Ins > + (this folder) > Run, with a new design",
             "# open. It adds a user parameter for every Form Studio parameter and rebuilds the features below as a",
             "# parametric timeline. Features marked NOT NATIVE are imported from the STEP file next to this script",
             "# (their sizes do not follow the parameters). " + UNVERIFIED + ".", "#", "# Features:"]
    for r in rows:
        tag = {"native": "native", "not native": "NOT NATIVE (STEP import)", "not mapped": "not mapped"}[r["status"]]
        lines.append(f"#   {r['feature']:<22} {r['form']:<16} {tag}" + (f": {r['why']}" if r.get("why") else ""))
    for op in fplan["ops"]:
        if op.get("comment"):
            lines.append(f"# {op['name']}: {op['comment']}")
    body = RUNTIME.read_text(encoding="utf-8").split('"""', 2)[2]
    return ("\n".join(lines) + "\n\ntrue, false, null = True, False, None    # the plan is JSON\nPLAN = "
            + json.dumps(fplan, indent=1) + "\n" + body)


def validate(text: str) -> dict:
    """Parse a script and check every attribute it uses: Autodesk API names must be in FUSION_API, and every
    adsk.core / adsk.fusion class and enum it names must be one FUSION_API lists. Raises ValueError otherwise."""
    tree = ast.parse(text)
    compile(tree, "<fusion script>", "exec")
    bad, used = [], set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "adsk" and a.name not in ("adsk.core", "adsk.fusion"):
                    bad.append(f"import {a.name}")
        if not isinstance(node, ast.Attribute):
            continue
        parts, n = [node.attr], node.value
        while isinstance(n, ast.Attribute):
            parts.insert(0, n.attr)
            n = n.value
        if isinstance(n, ast.Name) and n.id == "adsk":
            dotted = "adsk." + ".".join(parts)
            if len(parts) >= 2 and "adsk." + ".".join(parts[:2]) not in API_CLASSES:
                bad.append(dotted)
            elif len(parts) >= 3 and dotted not in FUSION_API:
                bad.append(dotted)
            used.add(dotted)
        elif node.attr not in API_MEMBERS and node.attr not in PY_NAMES:
            bad.append(node.attr)
        else:
            used.add(node.attr)
    if bad:
        raise ValueError("names outside the Fusion API allowlist: " + ", ".join(sorted(set(bad))))
    return {"ok": True, "names": sorted(used)}


def fusion_installed() -> str | None:
    home = host_home()
    for c in [*Path("/Applications").glob("Autodesk Fusion*.app"),
              home / "Library/Application Support/Autodesk/webdeploy",
              Path(host_var("LOCALAPPDATA") or "/nonexistent") / "Autodesk/webdeploy"]:
        if c.exists():
            return str(c)
    return None


# ---- kernel side -------------------------------------------------------------------------------------------------

def op_fusion_plan(key, recipe_id, values, out_dir, binds=None, tol=0.05):
    """The PartDesign export's watched build, then every step's solid as STEP too (the fallbacks)."""
    from build123d import export_step, import_brep
    plan = partdesign.op_partdesign_plan(key, recipe_id, values, out_dir, binds, tol)
    out = Path(out_dir)
    for part in plan.get("parts") or []:
        # each part carries its own history (steps); Fusion gets the part's finished solid, its last step's
        if not part.get("brep") and part.get("steps"):
            part["brep"] = part["steps"][-1]["brep"]
        part.pop("steps", None)
    for s in (plan.get("steps") or []) + (plan.get("parts") or []):
        if s.get("brep") and (out / s["brep"]).is_file():
            export_step(import_brep(str(out / s["brep"])), str(out / (Path(s["brep"]).stem + ".step")))
    for f in out.glob("*.brep"):                           # every solid the script uses is STEP now
        f.unlink()
    return plan


KERNEL_OPS = {"fusion_plan": op_fusion_plan}


def export(st, p: dict, out: str | os.PathLike | None = None) -> dict:
    """Write <folder>/<name>/<name>.py (a Fusion script folder) and its STEP files; return the report."""
    from . import edits
    from .recipes import SCAD_PREFIX
    from .studio import StudioError
    rev = st.rev(p)
    try:
        c = edits.canonical(st, p)
        rid, src = c["rid"], c["source"]
    except Exception:                                     # noqa: BLE001 - a built-in block or OpenSCAD design
        rid, src = st.rid(p), st.source_text(p) or ""
    if rid.startswith(SCAD_PREFIX):
        raise StudioError("This is a mesh design (OpenSCAD): there is no B-rep to rebuild in Autodesk Fusion.",
                          "Export its STEP or STL and insert it in Fusion instead.", status=409)
    vals = rev["values"]
    name = re.sub(r"[^A-Za-z0-9_]", "_", f"{p['id']}_r{rev['n']:02d}")
    root = Path(out).expanduser() if out else st.dir(p["id"]) / "fusion"
    folder = (root / name).resolve()
    script = folder / f"{name}.py"
    if folder.exists():
        if script.exists() and MARK not in script.read_text(encoding="utf-8", errors="replace")[:400]:
            raise StudioError(f"{script} exists and is not a script this export wrote; it is left as it is.",
                              "Choose another folder for the export.", status=409)
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    steps = folder / "steps"
    plan = st._k("fusion_plan", key=st.geometry_key(p, rid, vals), recipe_id=rid, values=vals,
                 out_dir=str(steps), binds=partdesign.bindings(src), p=p)
    recipe = st.recipe(p)
    params = []
    for k, val in vals.items():
        try:
            sp = recipe.spec(k)
            label, unit = sp.label, sp.unit
        except Exception:                                 # noqa: BLE001
            label, unit = k, ""
        params.append({"key": k, "label": label, "value": float(val), "unit": unit,
                       "source": rev.get("provenance", {}).get(k, {}).get("source", "assumed")})
    fplan, rows = fusion_plan(plan, params, "steps")
    fplan["log"] = f"{name}_log.json"
    text = script_text(fplan, rows, p["name"])
    check = validate(text)
    script.write_text(text, encoding="utf-8")
    return report(fplan, rows, {"script": str(script), "folder": str(folder), "steps_dir": str(steps),
                                "revision": rev["n"], "api_names": len(check["names"])})


def report(fplan: dict, rows: list, extra: dict | None = None) -> dict:
    bound = sorted({k for r in rows for k in r.get("params", [])})
    where = fusion_installed()
    return {**(extra or {}), "features": rows,
            "native": [r["feature"] for r in rows if r["status"] == "native"],
            "not_native": [r["feature"] for r in rows if r["status"] == "not native"],
            "not_mapped": [r["feature"] for r in rows if r["status"] == "not mapped"],
            "user_parameters": [{"name": u["name"], "expression": u["expression"], "unit": u["unit"]}
                                for u in fplan["params"]],
            "params_bound": bound, "verified": False, "status": UNVERIFIED,
            "fusion_found": where,
            "evidence": "computed: the plan from Form Studio's B-rep; the script is parsed and its API names checked "
                        "against an allowlist of Autodesk's published Fusion API. " + UNVERIFIED + ".",
            "trademark": TRADEMARK}


def main(argv=None) -> int:
    """form export fusion <project> [--out FOLDER]: prints the report as JSON."""
    import argparse

    from . import config
    from .studio import Studio, StudioError
    ap = argparse.ArgumentParser(prog="form export fusion",
                                 description="The design as a script for Autodesk Fusion that rebuilds a parametric "
                                             "timeline (" + UNVERIFIED + ").")
    ap.add_argument("project")
    ap.add_argument("--out", help="the folder to write the script folder in (default: <project folder>/fusion/)")
    a = ap.parse_args(argv)
    st = Studio(config.load())
    try:
        print(json.dumps(export(st, st.load(a.project), a.out), indent=1, ensure_ascii=False, default=str))
        return 0
    except StudioError as e:
        print(json.dumps({"error": e.public()}, ensure_ascii=False))
        return 2
    finally:
        st.kernel.stop()
