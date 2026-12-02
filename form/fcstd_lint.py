"""A lint for FreeCAD PartDesign files (.FCStd): is the file one clean, native, editable feature tree, and where does
it carry the dimensions the design is meant to have.

Any .FCStd works: one an agent's own FreeCAD script wrote, Form Studio's PartDesign export, a file a person made.
FreeCAD's command line (freecadcmd) opens the file and collects facts (SCRIPT below: bodies, their features in build
order, shapes, sketches, feature properties, planar and cylindrical faces); this module turns the facts into findings
in plain English, each with how to fix it natively in PartDesign, and answers the dimension self-check.

What it checks, from FreeCAD's own PartDesign semantics:
  * one non-empty PartDesign::Body holds the part (a second Body with features is a second part);
  * the Body's shape is exactly one valid solid, and it is the shape of its Tip (the last feature that builds it);
  * every object that carries faces is a native PartDesign feature, a sketch, a datum or an origin object; a
    Part::Feature (a baked solid), a FeaturePython, a Part workbench primitive or boolean, a ShapeBinder or a Body
    that starts from a BaseFeature has no editable history;
  * per feature, the volume and topology before and after it: a feature that changed nothing (a Pocket cutting air,
    a Pad inside the solid, a reversed direction) is flagged;
  * counts (faces, edges, vertices), volume, area, the axis-aligned box and an oriented box (principal axes).

The dimension self-check (dimensions=[{"name": .., "value": ..}]) looks each value up in what the model carries:
sketch circles and arcs (radius, diameter, sweep angle), segment lengths, constraint values, feature properties (Pad
and Pocket lengths, pattern occurrences and angles, hole diameters, fillet radii, ...), and what the solid shows
(distances between parallel planar faces, cylinder diameters and counts, a hole's axis to a face, axis to axis).
A value held only by the solid or only by a spreadsheet cell is reported as such: no sketch or feature drives it.

The CLI: form fcstd lint FILE [--dims JSON] [--allow-python] (JSON: a list of {"name", "value"} or an object
{name: value}).

Untrusted files: FreeCAD runs Python code when it opens a document with scripted objects (a FeaturePython's Proxy
names a module and class that FreeCAD imports). Before FreeCAD starts, the file's Document.xml is read here, without
FreeCAD, and a file with any Python-backed object is refused unless the caller passes allow_python=True
(--allow-python).
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TIMEOUT = 180.0

#: native PartDesign object types: they build the Body from sketches, datums and their own parameters
NATIVE = {
    "PartDesign::Pad", "PartDesign::Pocket", "PartDesign::Revolution", "PartDesign::Groove", "PartDesign::Hole",
    "PartDesign::Fillet", "PartDesign::Chamfer", "PartDesign::Draft", "PartDesign::Thickness",
    "PartDesign::LinearPattern", "PartDesign::PolarPattern", "PartDesign::Mirrored", "PartDesign::Scaled",
    "PartDesign::MultiTransform", "PartDesign::Plane", "PartDesign::Line", "PartDesign::Point",
    "PartDesign::CoordinateSystem", "Sketcher::SketchObject", "App::Origin", "App::Plane", "App::Line",
    "App::Point",
}
#: prefixes of native types (AdditiveBox, SubtractiveCylinder, AdditiveLoft, SubtractivePipe, AdditiveHelix, ...)
NATIVE_PREFIXES = ("PartDesign::Additive", "PartDesign::Subtractive")
#: objects that only group or place other objects: their own shape is their children's
CONTAINERS = {"PartDesign::Body", "App::Part", "App::Link", "App::LinkGroup", "App::DocumentObjectGroup",
              "App::Origin"}

ADDITIVE = ("PartDesign::Pad", "PartDesign::Revolution", "PartDesign::Additive")
SUBTRACTIVE = ("PartDesign::Pocket", "PartDesign::Groove", "PartDesign::Hole", "PartDesign::Subtractive")
DRESS = ("PartDesign::Fillet", "PartDesign::Chamfer", "PartDesign::Draft", "PartDesign::Thickness")
TRANSFORM = ("PartDesign::LinearPattern", "PartDesign::PolarPattern", "PartDesign::Mirrored", "PartDesign::Scaled",
             "PartDesign::MultiTransform")

#: feature properties that hold a size, an angle or a count
FEATURE_PROPS = ("Length", "Length2", "Offset", "Angle", "Angle2", "Occurrences", "Diameter", "Depth", "Radius",
                 "Size", "Size2", "Value", "Pitch", "Height", "Turns", "Width", "Radius1", "Radius2", "Radius3",
                 "Polygon", "Circumradius", "Growth", "DrillPointAngle", "CounterboreDiameter", "CounterboreDepth",
                 "CounterSinkAngle", "TaperedAngle", "Factor")
ANGLE_PROPS = {"Angle", "Angle2", "DrillPointAngle", "CounterSinkAngle", "TaperedAngle"}
COUNT_PROPS = {"Occurrences", "Polygon"}

#: the most of Document.xml read before FreeCAD starts (a larger one is refused, not read in part)
SCAN_CAP = 64 * 1024 * 1024


class LintError(Exception):
    def __init__(self, message: str, hint: str = ""):
        super().__init__(message)
        self.hint = hint


# -- what runs inside FreeCAD ---------------------------------------------------------------------------------------
# Plain FreeCAD API only; every object is read in its own try so one odd object never hides the rest.
SCRIPT = r'''
import json, math, sys, traceback
import FreeCAD as App
ARGS = json.loads(__ARGS__)
out = {"ok": False}

def q(v):
    try:
        return float(v.Value)
    except AttributeError:
        return float(v)

def vec(v):
    return [float(v.x), float(v.y), float(v.z)]

def shape_facts(s):
    r = {"null": True}
    try:
        if s is None or s.isNull():
            return r
        r = {"null": False, "solids": len(s.Solids), "shells": len(s.Shells), "faces": len(s.Faces),
             "edges": len(s.Edges), "vertexes": len(s.Vertexes), "volume": float(s.Volume), "area": float(s.Area)}
        try:
            r["valid"] = bool(s.isValid())
        except Exception:
            r["valid"] = None
        bb = s.BoundBox
        if bb.isValid():
            r["bbox"] = [[bb.XMin, bb.YMin, bb.ZMin], [bb.XMax, bb.YMax, bb.ZMax]]
    except Exception as e:
        r["error"] = str(e)[:200]
    return r

def obb(s):
    """Extents of an oriented box: the principal axes of inertia and the global axes, whichever box is smaller.
    Each frame's box is the shape's own bounding box after a rotation into that frame (no tessellation)."""
    try:
        frames = [[App.Vector(1, 0, 0), App.Vector(0, 1, 0), App.Vector(0, 0, 1)]]
        try:
            pp = s.PrincipalProperties if s.ShapeType in ("Solid", "CompSolid", "Compound") else None
            if pp is None and s.Solids:
                pp = s.Solids[0].PrincipalProperties
            if pp:
                frames.append([App.Vector(pp["FirstAxisOfInertia"]), App.Vector(pp["SecondAxisOfInertia"]),
                               App.Vector(pp["ThirdAxisOfInertia"])])
        except Exception:
            pass
        best = None
        for fr in frames:
            for a in fr:
                a.normalize()
            m = App.Matrix(fr[0].x, fr[0].y, fr[0].z, 0, fr[1].x, fr[1].y, fr[1].z, 0,
                           fr[2].x, fr[2].y, fr[2].z, 0, 0, 0, 0, 1)
            t = s.copy()
            t.transformShape(m)
            try:
                bb = t.optimalBoundingBox(False, False)
            except Exception:
                bb = t.BoundBox
            ext = [bb.XLength, bb.YLength, bb.ZLength]
            vol = ext[0] * ext[1] * ext[2]
            if best is None or vol < best[0] * (1 - 1e-9):
                best = (vol, ext, [vec(a) for a in fr])
        return {"extents": sorted(best[1], reverse=True), "axes": best[2]}
    except Exception as e:
        return {"error": str(e)[:200]}

def sketch_facts(sk):
    r = {"name": sk.Name, "label": sk.Label, "circles": [], "arcs": [], "segments": [], "constraints": []}
    try:
        for i, g in enumerate(sk.Geometry):
            try:
                cons = bool(sk.getConstruction(i))
            except Exception:
                cons = False
            t = g.TypeId
            if t == "Part::GeomCircle":
                r["circles"].append({"i": i, "r": float(g.Radius), "c": vec(g.Center), "construction": cons})
            elif t == "Part::GeomArcOfCircle":
                sweep = math.degrees(float(g.LastParameter) - float(g.FirstParameter))
                r["arcs"].append({"i": i, "r": float(g.Radius), "c": vec(g.Center), "sweep": sweep,
                                  "construction": cons})
            elif t == "Part::GeomLineSegment":
                r["segments"].append({"i": i, "len": float(g.StartPoint.distanceToPoint(g.EndPoint)),
                                      "a": vec(g.StartPoint), "b": vec(g.EndPoint), "construction": cons})
    except Exception as e:
        r["error"] = str(e)[:200]
    try:
        for j, c in enumerate(sk.Constraints):
            if c.Type in ("Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"):
                v = q(c.Value)
                if c.Type == "Angle":
                    v = math.degrees(v)
                r["constraints"].append({"i": j, "type": c.Type, "name": c.Name or "", "value": v,
                                         "driving": bool(getattr(c, "Driving", True))})
    except Exception as e:
        r["error"] = str(e)[:200]
    return r

def props(o):
    r = {}
    for p in ARGS["feature_props"]:
        if p not in o.PropertiesList:
            continue
        try:
            v = getattr(o, p)
            if isinstance(v, bool):
                continue
            r[p] = q(v)
        except Exception:
            pass
    for p in ("Type", "Reversed", "Midplane", "Refine"):
        if p in o.PropertiesList:
            try:
                r[p] = str(getattr(o, p))
            except Exception:
                pass
    return r

def faces_of(s, cap=400):
    planes, cyls, cones = [], [], []
    for f in s.Faces[:cap * 4]:
        try:
            srf = f.Surface
            t = srf.TypeId
            if t == "Part::GeomPlane" and len(planes) < cap:
                planes.append({"n": vec(srf.Axis), "p": vec(srf.Position), "area": float(f.Area)})
            elif t == "Part::GeomCone" and len(cones) < cap:
                cones.append({"half_angle": math.degrees(float(srf.SemiAngle)), "axis": vec(srf.Axis)})
            elif t == "Part::GeomCylinder" and len(cyls) < cap:
                cyls.append({"r": float(srf.Radius), "axis": vec(srf.Axis), "c": vec(srf.Center),
                             "area": float(f.Area)})
        except Exception:
            pass
    radii = set()
    for e in s.Edges[:cap * 10]:
        try:
            if e.Curve.TypeId in ("Part::GeomCircle", "Part::GeomArcOfCircle") and len(radii) < cap:
                radii.add(round(float(e.Curve.Radius), 6))
        except Exception:
            pass
    return {"planes": planes, "cylinders": cyls, "cones": cones, "circle_edges": sorted(radii)}

def state(o):
    try:
        return [str(x) for x in o.State]
    except Exception:
        return []

try:
    doc = App.openDocument(ARGS["path"], True)
    saved = {}
    for o in doc.Objects:
        try:
            saved[o.Name] = float(o.Shape.Volume) if hasattr(o, "Shape") and not o.Shape.isNull() else None
        except Exception:
            saved[o.Name] = None
    try:
        doc.recompute()
    except Exception as e:
        out["recompute_error"] = str(e)[:300]
    objs = []
    for o in doc.Objects:
        r = {"name": o.Name, "label": o.Label, "type": o.TypeId, "state": state(o)}
        try:
            r["parents"] = [p.Name for p in o.InList]
        except Exception:
            r["parents"] = []
        try:
            r["visible"] = bool(o.Visibility)
        except Exception:
            pass
        if hasattr(o, "Shape"):
            try:
                r["shape"] = shape_facts(o.Shape)
            except Exception as e:
                r["shape"] = {"null": True, "error": str(e)[:200]}
        if "BaseFeature" in o.PropertiesList:
            try:
                r["base"] = o.BaseFeature.Name if o.BaseFeature else None
            except Exception:
                r["base"] = None
        if o.TypeId == "PartDesign::Body":
            try:
                r["group"] = [g.Name for g in o.Group]
                r["tip"] = o.Tip.Name if o.Tip else None
            except Exception:
                r["group"], r["tip"] = [], None
            try:
                if o.Tip is not None and not o.Tip.Shape.isNull() and not o.Shape.isNull():
                    r["tip_same"] = bool(o.Shape.isPartner(o.Tip.Shape) or o.Shape.isSame(o.Tip.Shape))
                    if not r["tip_same"]:
                        r["tip_same"] = abs(o.Shape.Volume - o.Tip.Shape.Volume) <= 1e-6 * max(1.0, abs(o.Shape.Volume)) \
                            and len(o.Shape.Faces) == len(o.Tip.Shape.Faces)
            except Exception:
                pass
            try:
                if not o.Shape.isNull():
                    r["obb"] = obb(o.Shape)
                    r["geometry"] = faces_of(o.Shape)
            except Exception:
                pass
        if o.TypeId == "Sketcher::SketchObject":
            r["sketch"] = sketch_facts(o)
            try:
                att = o.AttachmentSupport if "AttachmentSupport" in o.PropertiesList else o.Support
                r["attached_to"] = [a[0].Name for a in att] if att else []
            except Exception:
                pass
        if o.TypeId.startswith("PartDesign::") or o.TypeId.startswith("Part::"):
            r["props"] = props(o)
        if o.TypeId == "Spreadsheet::Sheet":
            cells = []
            try:
                for cell in o.getUsedCells():
                    try:
                        v = o.get(cell)
                        cells.append({"cell": cell, "alias": o.getAlias(cell) or "", "value": q(v)})
                    except Exception:
                        pass
            except Exception:
                pass
            r["cells"] = cells[:2000]
        r["saved_volume"] = saved.get(o.Name)
        objs.append(r)
    out.update({"ok": True, "freecad": ".".join(App.Version()[:3]), "objects": objs})
except Exception as e:
    out = {"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:300]), "trace": traceback.format_exc()[-1500:]}
with open(ARGS["out"], "w") as f:
    json.dump(out, f)
'''


def script(path: str, out: str) -> str:
    """The FreeCAD script that reads `path` and writes its facts as JSON to `out`."""
    args = json.dumps({"path": str(path), "out": str(out), "feature_props": list(FEATURE_PROPS)})
    return SCRIPT.replace("__ARGS__", repr(args), 1)


# -- the pre-scan: Python-backed objects, read from Document.xml without FreeCAD --------------------------------------
# FreeCAD's own modules: a type attribute "Module::Class" whose class FreeCAD does not know makes it import Module
# (`this::Foo` runs `import this`), so a type from any other module is refused before FreeCAD starts.
TYPE_MODULES = frozenset({
    "App", "Base", "Part", "PartDesign", "Sketcher", "Spreadsheet", "Materials", "Material", "Mesh", "MeshPart",
    "Points", "Import", "Measure", "Surface", "TechDraw", "Drawing", "Fem", "Path", "CAM", "Assembly", "Robot",
    "Inspection", "ReverseEngineering", "Image", "Web", "Start", "Data", "Gui"})
COPY_CAP = 4 * 1024 * 1024 * 1024                         # what the copy FreeCAD opens may hold, all members together


def _is_document(name: str) -> bool:
    return name.replace("\\", "/").lstrip("./").lower() == "document.xml"


def _read_document(path: Path, cap: int) -> bytes:
    """Document.xml's bytes. Exactly one member may be a Document.xml (a second one could be what FreeCAD reads)."""
    try:
        with zipfile.ZipFile(path) as z:
            docs = [i for i in z.infolist() if _is_document(i.filename)]
            if not docs:
                raise LintError(f"{path.name} has no Document.xml: it is not a FreeCAD document.",
                                "Save the part from FreeCAD with doc.saveAs('part.FCStd').")
            if len(docs) > 1 or docs[0].filename != "Document.xml":
                raise LintError(f"{path.name} holds {len(docs)} Document.xml entries"
                                + ("" if len(docs) > 1 else f" (as {docs[0].filename!r})")
                                + ", which FreeCAD never writes; it was not checked.",
                                "Open it only if you trust it: pass allow_python=True (--allow-python).")
            with z.open(docs[0]) as f:
                return f.read(cap + 1)
    except (zipfile.BadZipFile, OSError) as e:
        raise LintError(f"{path.name} is not a readable FreeCAD document (a .FCStd is a zip archive): {e}",
                        "Save the part from FreeCAD with doc.saveAs('part.FCStd').") from None


def _checked_copy(path: Path, data: bytes, into: Path) -> Path:
    """A new .FCStd in `into` whose Document.xml is exactly the scanned bytes and whose other members are the
    file's own (never a second Document.xml), so FreeCAD opens what was checked and nothing else."""
    out = into / path.name
    total = len(data)
    try:
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            dst.writestr("Document.xml", data)
            for info in src.infolist():
                if _is_document(info.filename) or info.is_dir():
                    continue
                total += info.file_size
                if total > COPY_CAP:
                    raise LintError(f"{path.name} unpacks to more than {COPY_CAP >> 30} GB; it was not opened.",
                                    "Open it only if you trust it: pass allow_python=True (--allow-python).")
                with src.open(info) as fi, dst.open(zipfile.ZipInfo(info.filename, info.date_time), "w") as fo:
                    shutil.copyfileobj(fi, fo, 1 << 20)
    except (zipfile.BadZipFile, OSError) as e:
        raise LintError(f"{path.name} could not be copied for FreeCAD: {e}",
                        "Save the part from FreeCAD with doc.saveAs('part.FCStd').") from None
    return out


def _local(name: str) -> str:
    """An element's or attribute's name without a namespace or a prefix."""
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def scan_python(path: str | Path, cap: int | None = None) -> list[dict]:
    """The Python-backed objects in a .FCStd, read from its Document.xml without FreeCAD: objects and extensions whose
    type is a Python one (Part::FeaturePython, App::FeaturePython, PartDesign::FeaturePython, ...), every <Python>
    value that names a module or class (a Proxy FreeCAD would import on open), and every type from a module that is
    not FreeCAD's own (TYPE_MODULES: FreeCAD imports the module of a type it does not know). Each item: {"object",
    "type", "module", "class"}. Raises LintError when the file cannot be checked (not a zip, no Document.xml or more
    than one, too large, a DTD or entity declaration, an XML namespace, not XML)."""
    return _scan(Path(path), _read_document(Path(path), SCAN_CAP if cap is None else cap),
                 SCAN_CAP if cap is None else cap)


def _scan(path: Path, data: bytes, cap: int) -> list[dict]:
    if len(data) > cap:
        raise LintError(f"{path.name}'s Document.xml is larger than {cap // (1024 * 1024) or cap} "
                        f"{'MB' if cap >= 1024 * 1024 else 'bytes'}; it was not checked for scripted objects.",
                        "Open it only if you trust it: pass allow_python=True (--allow-python).")
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise LintError(f"{path.name}'s Document.xml declares a DTD or entities, which FreeCAD never writes; it was "
                        "not read.", "Open it only if you trust it: pass allow_python=True (--allow-python).")
    found: list[dict] = []
    seen = set()
    current = None                                           # the object whose data is being read
    in_data = False

    def add(obj, typ, module="", cls=""):
        key = (obj, typ, module, cls)
        if key not in seen:
            seen.add(key)
            found.append({"object": obj, "type": typ, "module": module, "class": cls})
    try:
        for ev, el in ET.iterparse(io.BytesIO(data), events=("start", "end", "start-ns")):
            if ev == "start-ns":
                raise LintError(f"{path.name}'s Document.xml declares an XML namespace, which FreeCAD never writes; "
                                "it was not read.", "Open it only if you trust it: pass allow_python=True "
                                "(--allow-python).")
            tag = _local(el.tag)
            if ev == "start":
                if any(_local(k) != k for k in el.attrib):
                    raise LintError(f"{path.name}'s Document.xml has a prefixed attribute, which FreeCAD never "
                                    "writes; it was not read.",
                                    "Open it only if you trust it: pass allow_python=True (--allow-python).")
                typ = el.get("type") or ""
                if "::" in typ and typ.split("::", 1)[0] not in TYPE_MODULES:
                    add((current if in_data else None) or el.get("name") or "?", typ, typ.split("::", 1)[0])
                if tag == "ObjectData":
                    in_data = True
                elif tag == "Object":
                    if in_data:
                        current = el.get("name") or current
                    elif "Python" in (el.get("type") or ""):
                        add(el.get("name") or "?", el.get("type"))
                elif tag == "Extension" and "Python" in (el.get("type") or ""):
                    add(current or "?", el.get("type"))
                elif tag == "Python" and (el.get("module") or el.get("class")):
                    add(current or "?", "PropertyPythonObject", el.get("module") or "", el.get("class") or "")
            else:
                if tag == "ObjectData":
                    in_data = False
                elif tag == "Object" and in_data:
                    current = None
                el.clear()
    except ET.ParseError as e:
        raise LintError(f"{path.name}'s Document.xml is not well-formed XML: {e}",
                        "Open it in FreeCAD to see whether it loads.") from None
    # one row per object where a type and a Proxy both name it: merge
    rows: dict = {}
    for f in found:
        r = rows.setdefault(f["object"], {"object": f["object"], "type": "", "module": "", "class": ""})
        if f["type"] != "PropertyPythonObject" and not r["type"]:
            r["type"] = f["type"]
        for k in ("module", "class"):
            if f[k] and not r[k]:
                r[k] = f[k]
    for r in rows.values():
        r["type"] = r["type"] or "PropertyPythonObject"
    return list(rows.values())


def _python_refusal(path: Path, rows: list[dict]) -> LintError:
    bits = []
    for r in rows[:12]:
        code = ".".join(x for x in (r["module"], r["class"]) if x)
        bits.append(f"{r['object']} ({r['type']}" + (f", Python {code}" if code else "") + ")")
    more = f" and {len(rows) - 12} more" if len(rows) > 12 else ""
    mods = sorted({r["module"] for r in rows if r["module"]})
    return LintError(f"{path.name} holds Python-backed objects that FreeCAD would run code for when it opens the "
                     f"file: {', '.join(bits)}{more}." + (f" Modules it would import: {', '.join(mods)}." if mods else ""),
                     "Not opened. If you trust the file and its source, pass allow_python=True (CLI: --allow-python).")


def find_freecad(exe: str | None = None) -> str | None:
    if exe:
        return exe
    from . import cad_bridges
    try:
        from . import config
        cfg = config.load()
    except Exception:                                   # no studio.toml, or a broken one: the usual places only
        cfg = None
    return cad_bridges.find_freecad(cfg)


def collect(path: str | Path, exe: str | None = None, timeout: float = TIMEOUT, allow_python: bool = False) -> dict:
    """Run freecadcmd on the file and return its raw facts. FreeCAD gets a settings folder of its own.
    A file with Python-backed objects (scan_python) is refused before FreeCAD starts unless allow_python is True."""
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise LintError(f"No file at {path}.", "Pass the full path of a .FCStd file.")
    if path.suffix.lower() != ".fcstd":
        raise LintError(f"{path.name} is not a FreeCAD document (.FCStd).", "Save the part with doc.saveAs('part.FCStd').")
    checked = None
    if not allow_python:
        checked = _read_document(path, SCAN_CAP)
        python = _scan(path, checked, SCAN_CAP)
        if python:
            raise _python_refusal(path, python)
    fc = find_freecad(exe)
    if not fc:
        raise LintError("FreeCAD's command line (freecadcmd) was not found.",
                        "Install FreeCAD, or set FORM_FREECADCMD to the freecadcmd executable.")
    d = tempfile.mkdtemp(prefix="form-fcstd-lint-")
    try:
        res = Path(d) / "facts.json"
        sc = Path(d) / "lint_fcstd.py"
        home = Path(d) / "home"
        home.mkdir()
        # FreeCAD opens a copy made of exactly the bytes the pre-scan read, never the file itself again
        if checked is None:
            target = path
        else:
            (Path(d) / "doc").mkdir()
            target = _checked_copy(path, checked, Path(d) / "doc")
        sc.write_text(script(str(target), str(res)), encoding="utf-8")
        try:
            r = subprocess.run([fc, str(sc)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, cwd=d, stdin=subprocess.DEVNULL,
                               env=dict(os.environ, FREECAD_USER_HOME=str(home)))
        except subprocess.TimeoutExpired:
            raise LintError(f"FreeCAD did not finish reading the file within {timeout:g} s.",
                            "A very heavy recompute; try again with a longer timeout.") from None
        except OSError as e:
            raise LintError(f"FreeCAD could not start: {e}", "Check FORM_FREECADCMD.") from None
        if not res.is_file():
            tail = " ".join(((r.stdout or "") + (r.stderr or "")).strip().splitlines()[-3:])[:300]
            raise LintError("FreeCAD did not report a result." + (f" Last output: {tail}" if tail else ""),
                            "Open the file in FreeCAD to see whether it loads.")
        facts = json.loads(res.read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if not facts.get("ok"):
        raise LintError(f"FreeCAD could not read {path.name}: {facts.get('error', 'unknown error')}",
                        "Open it in FreeCAD; a file saved by a newer FreeCAD may not load in an older one.")
    return facts


# -- findings (plain Python: testable without FreeCAD) --------------------------------------------------------------
def _kind(t: str) -> str:
    if t.startswith(ADDITIVE):
        return "additive"
    if t.startswith(SUBTRACTIVE):
        return "subtractive"
    if t.startswith(DRESS):
        return "dress-up"
    if t.startswith(TRANSFORM):
        return "pattern"
    return "other"


def is_native(t: str) -> bool:
    return t in NATIVE or t.startswith(NATIVE_PREFIXES)


def _fix_for(t: str) -> str:
    if t == "Part::Feature":
        return ("It is a baked solid with no history. Rebuild it inside the Body as a sketch plus Pad, Pocket, "
                "Revolution or Groove (or an Additive/Subtractive primitive), then delete the Part::Feature.")
    if t in ("Part::FeaturePython", "PartDesign::FeaturePython") or t.endswith("Python"):
        return ("A scripted object's shape is code, not a feature tree. Build the same shape from sketches with "
                "PartDesign features.")
    if t in ("PartDesign::ShapeBinder", "PartDesign::SubShapeBinder"):
        return ("A binder copies another object's geometry. Draw the sketch it stands for with its own dimensions, "
                "or attach the sketch to the Body's origin or a datum plane.")
    if t == "PartDesign::FeatureBase":
        return ("The Body starts from a base shape (BaseFeature) with no history. Clear the Body's BaseFeature and "
                "rebuild that shape as the first sketch and Pad or Revolution.")
    if t == "PartDesign::Boolean":
        return ("A Boolean combines other Bodies. Build those shapes as Pad/Pocket/Revolution/Groove features in "
                "the one Body (a cutting tool becomes a Pocket or Groove), then delete the tool Bodies.")
    if t in ("Part::Cut", "Part::Fuse", "Part::MultiFuse", "Part::Common", "Part::MultiCommon"):
        return "A Part workbench boolean has no PartDesign history. Use a Pocket (cut) or a Pad (add) in the Body."
    if t.startswith("Part::"):
        return ("A Part workbench object. Use the PartDesign equivalent in the Body: a sketch with Pad or "
                "Revolution, or PartDesign's Additive/Subtractive primitive (AdditiveBox, SubtractiveCylinder, ...).")
    if t.startswith("Mesh::"):
        return "A mesh is not a solid feature. Remodel it as sketches and PartDesign features."
    return "Replace it with native PartDesign features built from sketches inside the Body."


def _f(level: str, code: str, message: str, fix: str = "", **extra) -> dict:
    return {"level": level, "code": code, "message": message, "fix": fix, **extra}


def _same(a: dict | None, b: dict | None) -> bool:
    """Two shapes the same as far as volume and topology go (a feature that did nothing)."""
    if not a or not b or a.get("null") or b.get("null"):
        return False
    va, vb = a.get("volume", 0.0), b.get("volume", 0.0)
    if abs(va - vb) > 1e-7 * max(1.0, abs(va), abs(vb)):
        return False
    return all(a.get(k) == b.get(k) for k in ("faces", "edges", "vertexes", "solids"))


def _r(x, n=4):
    return None if x is None else round(float(x), n)


def main_body(objs: list[dict]) -> dict | None:
    """The Body that is the part: of the Bodies with faces, the largest one that is not a tool another Body's
    Boolean consumes."""
    by = {o["name"]: o for o in objs}

    def vol(o):
        return ((o.get("shape") or {}).get("volume") or 0.0)
    full = [o for o in objs if o["type"] == "PartDesign::Body" and not (o.get("shape") or {}).get("null", True)
            and ((o.get("shape") or {}).get("faces") or 0) > 0]
    tools = {o["name"] for o in full if any(by.get(p, {}).get("type") == "PartDesign::Boolean"
                                            for p in o.get("parents") or [])}
    pool = [o for o in full if o["name"] not in tools] or full
    return max(pool, key=vol) if pool else None


def analyse(facts: dict) -> dict:
    """Findings, bodies and the per-feature volume table from the FreeCAD facts."""
    objs = facts.get("objects") or []
    by = {o["name"]: o for o in objs}
    findings: list[dict] = []
    bodies = [o for o in objs if o["type"] == "PartDesign::Body"]

    def shp(o):
        return (o or {}).get("shape") or {"null": True}

    def has_faces(o):
        s = shp(o)
        return not s.get("null") and (s.get("faces") or 0) > 0

    nonempty = [b for b in bodies if has_faces(b)]
    for o in objs:                                           # objects FreeCAD could not recompute
        st = set(o.get("state") or [])
        if st & {"Invalid", "Error", "RecomputeError"}:
            findings.append(_f("error", "feature_error", f"{o['label']} ({o['type']}) fails to recompute in FreeCAD "
                               f"(state: {', '.join(sorted(st))}).",
                               "Open it in FreeCAD to see the message; usually a sketch that is not closed, a profile "
                               "that does not meet the solid, or a reference to a face that no longer exists.",
                               object=o["name"]))
    if facts.get("recompute_error"):
        findings.append(_f("error", "recompute", f"The document does not recompute: {facts['recompute_error']}",
                           "Fix the first feature in error, then recompute again."))

    if not bodies:
        findings.append(_f("error", "no_body", "There is no PartDesign Body: the part has no feature tree.",
                           "Create one Body and build the part in it from sketches with Pad, Pocket, Revolution, "
                           "Groove, Hole, Fillet, Chamfer and patterns."))
    elif not nonempty:
        findings.append(_f("error", "empty_body", "Every PartDesign Body is empty: nothing carries the part's shape.",
                           "Add a sketch and a Pad (or Revolution) to the Body."))
    if len(nonempty) > 1:
        names = ", ".join(b["label"] for b in nonempty)
        findings.append(_f("error", "several_bodies", f"{len(nonempty)} Bodies carry geometry ({names}); a part is "
                           "one Body.",
                           "Rebuild everything in one Body: a helper body that adds material becomes a Pad or "
                           "Revolution there, one that removes material becomes a Pocket, Groove or Subtractive "
                           "primitive. Then delete the extra Bodies.", bodies=[b["name"] for b in nonempty]))
    for b in bodies:
        if b not in nonempty and len(bodies) > 1:
            findings.append(_f("info", "empty_body", f"{b['label']} is an empty Body.", "Delete it.",
                               object=b["name"]))

    main = main_body(objs)

    # shape-bearing objects that are not native PartDesign features
    nonnative = []
    for o in objs:
        t = o["type"]
        if t in CONTAINERS or is_native(t) or t == "Spreadsheet::Sheet":
            continue
        if not has_faces(o):
            continue
        nonnative.append(o)
        inside = list(dict.fromkeys(by[p]["label"] for p in o.get("parents") or [] if p in by and
                                    by[p]["type"] == "PartDesign::Body"))
        where = "used by " + ", ".join(inside) if inside else "outside any Body"
        findings.append(_f("error", "not_native", f"{o['label']} is a {t} ({where}): a shape with no "
                           "PartDesign feature history.", _fix_for(t), object=o["name"], type=t))
    for b in bodies:                                        # a Body built on a base shape
        g = b.get("group") or []
        for n in g:
            o = by.get(n)
            if o and o["type"] == "PartDesign::FeatureBase" and o not in nonnative:
                findings.append(_f("error", "not_native", f"{b['label']} starts from a base shape "
                                   f"({o['label']}) that has no history.", _fix_for("PartDesign::FeatureBase"),
                                   object=n, type=o["type"]))

    # one solid, valid, Tip backs the Body
    body_rows = []
    for b in nonempty:
        s = shp(b)
        row = {"name": b["name"], "label": b["label"], "tip": b.get("tip"),
               "features": [n for n in b.get("group") or [] if by.get(n, {}).get("type", "").startswith("PartDesign::")
                            and by[n]["type"] not in ("PartDesign::Plane", "PartDesign::Line", "PartDesign::Point",
                                                      "PartDesign::CoordinateSystem")],
               **{k: s.get(k) for k in ("solids", "faces", "edges", "vertexes", "valid")},
               "volume": _r(s.get("volume")), "area": _r(s.get("area")), "bbox": s.get("bbox"),
               "obb_extents": [_r(x) for x in ((b.get("obb") or {}).get("extents") or [])] or None}
        if s.get("bbox"):
            lo, hi = s["bbox"]
            row["bbox_size"] = [_r(hi[i] - lo[i]) for i in range(3)]
        body_rows.append(row)
        if s.get("solids") != 1:
            n = s.get("solids") or 0
            findings.append(_f("error", "not_one_solid", f"{b['label']}'s shape is {n} solids, not one.",
                               "Join the pieces (a Pad that connects them, or a Pocket that does not cut the part in "
                               "two); separate parts belong in separate files." if n > 1 else
                               "The Body's result is not a solid: check that its first feature is a Pad or "
                               "Revolution of a closed sketch.", object=b["name"]))
        if s.get("valid") is False:
            findings.append(_f("error", "invalid_shape", f"{b['label']}'s shape is not a valid solid (OCCT check).",
                               "Look for zero-thickness walls, a sketch touching itself, or a fillet larger than its "
                               "face; then recompute.", object=b["name"]))
        tip = b.get("tip")
        if not tip:
            findings.append(_f("error", "no_tip", f"{b['label']} has no Tip.",
                               "Set the Body's Tip to its last feature (right-click it, Set tip).", object=b["name"]))
        else:
            if b.get("tip_same") is False:
                findings.append(_f("error", "tip_mismatch", f"{b['label']}'s shape is not the shape of its Tip "
                                   f"({by.get(tip, {}).get('label', tip)}).",
                                   "Recompute the document and set the Tip to the last feature.", object=b["name"]))
            feats = row["features"]
            if tip in feats and feats.index(tip) < len(feats) - 1:
                after = [by[n]["label"] for n in feats[feats.index(tip) + 1:]]
                findings.append(_f("warning", "after_tip", f"{', '.join(after)} come{'s' if len(after) == 1 else ''} "
                                   f"after the Tip ({by[tip]['label']}) and {'is' if len(after) == 1 else 'are'} not in "
                                   "the part.", "Set the Tip to the last feature, or delete the features after it.",
                                   object=b["name"], features=after))

    # per-feature volume change, in build order (BaseFeature chain)
    table = []
    for b in nonempty:
        for n in b.get("group") or []:
            o = by.get(n)
            if not o or "base" not in o or not o["type"].startswith("PartDesign::"):
                continue
            k = _kind(o["type"])
            after = shp(o)
            before = shp(by.get(o.get("base"))) if o.get("base") else None
            va = after.get("volume") if not after.get("null") else None
            vb = (before or {}).get("volume") if before and not before.get("null") else (0.0 if not o.get("base") else None)
            row = {"feature": o["name"], "label": o["label"], "type": o["type"], "kind": k, "body": b["name"],
                   "base": o.get("base"), "volume_before": _r(vb), "volume_after": _r(va),
                   "delta": _r(va - vb) if va is not None and vb is not None else None,
                   "faces_after": after.get("faces")}
            props = o.get("props") or {}
            if _same(before, after) and k != "other":
                row["changed_nothing"] = True
                what = {"additive": "added no material", "subtractive": "removed no material",
                        "dress-up": "changed nothing", "pattern": "added no copies that change the solid"}[k]
                hint = {"additive": "Its profile lies inside the solid or points away from where material is "
                                    "missing: check the sketch position, flip Reversed, or use Midplane.",
                        "subtractive": "It cuts air: its profile does not overlap the solid, or it points away from it. "
                                       "Flip Reversed, move the sketch onto the face it should cut, or use Type "
                                       "ThroughAll for a through cut.",
                        "dress-up": "Its edges or faces may have been renamed by an earlier change; pick them again.",
                        "pattern": "Check the direction, the length or angle, and that Occurrences is more than 1."}[k]
                if props.get("Reversed"):
                    hint += f" (Reversed is {props['Reversed']}.)"
                findings.append(_f("warning", "changed_nothing", f"{o['label']} ({o['type'].split('::')[1]}) {what}: "
                                   "the solid before and after it is the same.", hint, object=o["name"]))
            elif row["delta"] is not None and k in ("additive", "subtractive"):
                d = row["delta"]
                tol = 1e-7 * max(1.0, abs(va or 0.0))
                if (k == "additive" and d < -tol) or (k == "subtractive" and d > tol):
                    row["unexpected_sign"] = True
                    findings.append(_f("warning", "unexpected_sign", f"{o['label']} is {k} but the volume went "
                                       f"{'down' if d < 0 else 'up'} by {abs(d):.4g} mm³.",
                                       "Check its Type and Reversed: it may be refining or replacing the solid "
                                       "rather than adding or cutting.", object=o["name"]))
            table.append(row)

    if not findings:
        findings.append(_f("info", "clean", "Structure is clean: one Body, one valid solid backed by its Tip, only "
                           "native PartDesign features, and every feature changes the solid."))
    errors = sum(1 for f in findings if f["level"] == "error")
    warnings = sum(1 for f in findings if f["level"] == "warning")
    return {"ok": errors == 0, "errors": errors, "warnings": warnings, "findings": findings,
            "body": next((r for r in body_rows if main and r["name"] == main["name"]), None),
            "bodies": body_rows if len(body_rows) > 1 else [], "features": table, "non_native": [o["name"] for o in nonnative]}


# -- dimension self-check --------------------------------------------------------------------------------------------
def _cand(value, kind, source, at, parametric, prio: int = 1) -> dict:
    """prio orders a group's candidates when the cap cuts it: 0 a value someone set (a constraint, a feature
    property), 1 the geometry's own sizes, 2 what follows from where things are (centres, corners, offsets)."""
    return {"value": float(value), "kind": kind, "source": source, "at": at, "parametric": parametric, "_prio": prio}


def _fair_cap(groups: list[list[dict]], cap: int) -> list[dict]:
    """At most `cap` candidates, shared fairly: every group (one per object, one for the solid) gets the same quota
    and a group that needs less gives the rest to the others; inside a group the highest priority goes first."""
    sizes = [len(g) for g in groups]
    if sum(sizes) <= cap:
        quota = max(sizes, default=0)
    else:
        lo, hi = 0, max(sizes)                               # the largest quota whose total fits
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if sum(min(n, mid) for n in sizes) <= cap:
                lo = mid
            else:
                hi = mid - 1
        quota = lo
    left = cap - sum(min(n, quota) for n in sizes)
    out = []
    for g in groups:
        take = min(len(g), quota)
        if take < len(g) and left > 0:                        # the remainder, one each, in object order
            take += 1
            left -= 1
        out += sorted(g, key=lambda c: c["_prio"])[:take]     # stable: build order within a priority
    for c in out:
        c.pop("_prio", None)
    return out


def _unit(v) -> list[float]:
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    u = [x / n for x in v]
    for x in u:                                              # one sign per direction
        if abs(x) > 1e-9:
            return u if x > 0 else [-y for y in u]
    return u


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _sub(a, b):
    return [x - y for x, y in zip(a, b)]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a):
    return math.sqrt(_dot(a, a))


def candidates(facts: dict, cap: int = 4000) -> list[dict]:
    """Every value the model carries: sketches and feature properties (parametric), the solid (measured), cells."""
    objs = facts.get("objects") or []
    groups: list[list[dict]] = []
    for o in objs:
        out: list[dict] = []
        groups.append(out)
        sk = o.get("sketch")
        if sk:
            lab = o["label"]
            radii: dict = {}
            for c in sk["circles"]:
                tag = " (construction)" if c.get("construction") else ""
                out.append(_cand(c["r"], "length", "sketch", f"{lab}: circle {c['i']} radius{tag}", True))
                out.append(_cand(2 * c["r"], "length", "sketch", f"{lab}: circle {c['i']} diameter{tag}", True))
                if not c.get("construction"):
                    radii[round(c["r"], 6)] = radii.get(round(c["r"], 6), 0) + 1
            for a in sk["arcs"]:
                out.append(_cand(a["r"], "length", "sketch", f"{lab}: arc {a['i']} radius", True))
                out.append(_cand(2 * a["r"], "length", "sketch", f"{lab}: arc {a['i']} diameter", True))
                out.append(_cand(abs(a["sweep"]), "angle", "sketch", f"{lab}: arc {a['i']} sweep angle", True))
            for s in sk["segments"]:
                tag = " (construction)" if s.get("construction") else ""
                out.append(_cand(s["len"], "length", "sketch", f"{lab}: line {s['i']} length{tag}", True))
            for c in sk["constraints"]:
                kind = "angle" if c["type"] == "Angle" else "length"
                nm = f" '{c['name']}'" if c.get("name") else ""
                ref = "" if c.get("driving", True) else " (reference)"
                out.append(_cand(abs(c["value"]), kind, "sketch", f"{lab}: {c['type']} constraint {c['i']}{nm}{ref}",
                                 True, prio=0))
            for r, n in radii.items():
                if n > 1:
                    out.append(_cand(n, "count", "sketch", f"{lab}: {n} circles of Ø{2 * r:g}", True))
            out += _sketch_layout(lab, sk)
        pr = o.get("props") or {}
        t = o["type"]
        if t.startswith(("PartDesign::", "Part::")) and pr:
            for k, v in pr.items():
                if not isinstance(v, (int, float)) or k not in FEATURE_PROPS:
                    continue
                if k in ("Length2", "Angle2") and "Two" not in str(pr.get("Type", "")):
                    continue                                 # only read by the two-sided types
                if k == "Length" and str(pr.get("Type", "")) in ("ThroughAll", "UpToFirst", "UpToFace", "UpToShape"):
                    continue                                 # the extent comes from the solid, not from Length
                if k == "Offset" and abs(v) < 1e-12:
                    continue
                kind = "angle" if k in ANGLE_PROPS else ("count" if k in COUNT_PROPS else "length")
                out.append(_cand(abs(v), kind, "feature", f"{o['label']} ({t.split('::')[1]}): {k}",
                                 t.startswith("PartDesign::"), prio=0))
            if t == "PartDesign::Hole" and pr.get("Diameter"):
                out.append(_cand(pr["Diameter"] / 2, "length", "feature", f"{o['label']} (Hole): radius", True))
        for c in o.get("cells") or []:
            nm = c["alias"] or c["cell"]
            out.append(_cand(c["value"], "any", "spreadsheet", f"{o['label']}: cell {nm}", False, prio=0))
    main = main_body(objs)
    if main and main.get("geometry"):
        solid = [_cand(e, "length", "solid", f"overall size ({['longest', 'middle', 'shortest'][i]} extent)", False,
                       prio=0) for i, e in enumerate((main.get("obb") or {}).get("extents") or [])]
        groups.append(solid + _geometry_candidates(main))
    return _fair_cap(groups, cap)


def _sketch_layout(lab: str, sk: dict) -> list[dict]:
    """Where a sketch places things: circle centres from the sketch origin and from each other, corner angles and
    line directions."""
    out = []
    cs = [c for c in sk["circles"] + sk["arcs"] if not c.get("construction") and c.get("c")][:40]
    for c in cs:
        d = math.hypot(c["c"][0], c["c"][1])
        if d > 1e-6:
            out.append(_cand(d, "length", "sketch", f"{lab}: centre of the Ø{2 * c['r']:g} circle {c['i']} from the "
                             "sketch origin", True))
            out.append(_cand(2 * d, "length", "sketch", f"{lab}: centre of the Ø{2 * c['r']:g} circle {c['i']} lies on "
                             f"a circle of Ø{2 * d:g} about the origin", True))
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            d = math.hypot(cs[i]["c"][0] - cs[j]["c"][0], cs[i]["c"][1] - cs[j]["c"][1])
            if d > 1e-6:
                out.append(_cand(d, "length", "sketch", f"{lab}: centre to centre, circles {cs[i]['i']} and "
                                 f"{cs[j]['i']}", True))
    segs = [g for g in sk["segments"] if not g.get("construction") and g.get("a") and g["len"] > 1e-9][:200]
    seen = set()
    for g in segs:
        a = math.degrees(math.atan2(g["b"][1] - g["a"][1], g["b"][0] - g["a"][0])) % 180
        x = min(a, 180 - a)
        if 1e-6 < x < 90 - 1e-6 and round(x, 6) not in seen:
            seen.add(round(x, 6))
            out.append(_cand(x, "angle", "sketch", f"{lab}: line {g['i']} at {x:g}° to the sketch X axis", True))
            out.append(_cand(90 - x, "angle", "sketch", f"{lab}: line {g['i']} at {90 - x:g}° to the sketch Y axis",
                             True))
    corners = set()
    for i, g in enumerate(segs):
        for h in segs[i + 1:]:
            for p, q in ((g["a"], g["b"]), (g["b"], g["a"])):
                for r, t in ((h["a"], h["b"]), (h["b"], h["a"])):
                    if math.dist(p, r) < 1e-6:
                        u, w = _sub(q, p), _sub(t, r)
                        cosv = max(-1.0, min(1.0, _dot(u, w) / (_norm(u) * _norm(w))))
                        ang = math.degrees(math.acos(cosv))
                        if 1e-6 < ang < 180 - 1e-6 and abs(ang - 90) > 1e-6 and round(ang, 6) not in corners:
                            corners.add(round(ang, 6))
                            out.append(_cand(ang, "angle", "sketch", f"{lab}: corner of lines {g['i']} and {h['i']}",
                                             True))
    for c in out:                                            # where things are: after the sizes when capped
        c["_prio"] = 2
    return out


def _geometry_candidates(body: dict) -> list[dict]:
    g = body.get("geometry") or {}
    out = []
    groups: dict = {}                                        # parallel planar faces by direction
    rep: dict = {}                                           # each direction's exact unit vector
    for p in g.get("planes") or []:
        u = _unit(p["n"])
        key = tuple(round(x, 5) for x in u)
        rep.setdefault(key, u)
        groups.setdefault(key, set()).add(round(_dot(rep[key], p["p"]), 6))
    for key, ds in groups.items():
        ds = sorted(ds)[:60]
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                out.append(_cand(ds[j] - ds[i], "length", "solid", f"distance between parallel faces (normal "
                                 f"{_fmtv(key)})", False))
    holes: list = []                                         # cylinders by axis line and radius
    for c in g.get("cylinders") or []:
        u = _unit(c["axis"])
        for h in holes:
            if abs(h["r"] - c["r"]) < 1e-6 and abs(abs(_dot(h["u"], u)) - 1) < 1e-6 and \
                    _norm(_cross(_sub(c["c"], h["c"]), h["u"])) < 1e-5:
                break
        else:
            holes.append({"r": c["r"], "u": u, "c": c["c"]})
    by_r: dict = {}
    for h in holes:
        by_r[round(h["r"], 6)] = by_r.get(round(h["r"], 6), 0) + 1
        out.append(_cand(2 * h["r"], "length", "solid", f"cylinder Ø{2 * h['r']:g} diameter", False))
        out.append(_cand(h["r"], "length", "solid", f"cylinder Ø{2 * h['r']:g} radius", False))
    for r, n in by_r.items():
        out.append(_cand(n, "count", "solid", f"{n} cylindrical faces of Ø{2 * r:g} (distinct axes)", False))
        same = [h for h in holes if round(h["r"], 6) == r]
        if n >= 3 and all(abs(abs(_dot(same[0]["u"], h["u"])) - 1) < 1e-6 for h in same):
            u = same[0]["u"]                                 # equal holes on one circle: the bolt circle
            pts = [_sub(h["c"], [x * _dot(u, h["c"]) for x in u]) for h in same]
            ctr = [sum(p[k] for p in pts) / n for k in range(3)]
            rad = [_norm(_sub(p, ctr)) for p in pts]
            if rad[0] > 1e-6 and max(rad) - min(rad) <= 1e-4 * max(1.0, rad[0]):
                out.append(_cand(2 * rad[0], "length", "solid", f"{n} cylinders Ø{2 * r:g} on a circle of "
                                 f"Ø{2 * rad[0]:g} (diameter)", False))
                out.append(_cand(rad[0], "length", "solid", f"{n} cylinders Ø{2 * r:g} on a circle of "
                                 f"Ø{2 * rad[0]:g} (radius)", False))
                out.append(_cand(360.0 / n, "angle", "solid", f"{n} cylinders Ø{2 * r:g} spaced {360.0 / n:g}° apart",
                                 False))
    dirs = [rep[k] for k in groups][:30]                    # angles between planar face directions
    seen = set()
    for i in range(len(dirs)):
        for j in range(i + 1, len(dirs)):
            th = math.degrees(math.acos(max(-1.0, min(1.0, abs(_dot(dirs[i], dirs[j]))))))
            if 1e-6 < th < 90 - 1e-6 and round(th, 6) not in seen:
                seen.add(round(th, 6))
                out.append(_cand(th, "angle", "solid", f"angle between planar faces ({th:g}°)", False))
                out.append(_cand(180 - th, "angle", "solid", f"angle between planar faces ({180 - th:g}°)", False))
    have = {round(h["r"], 6) for h in holes}
    for r in g.get("circle_edges") or []:                    # circular edges (revolved and turned parts)
        if r not in have and r > 1e-9:
            out.append(_cand(2 * r, "length", "solid", f"circular edge Ø{2 * r:g} (diameter)", False))
            out.append(_cand(r, "length", "solid", f"circular edge Ø{2 * r:g} (radius)", False))
    for c in (g.get("cones") or [])[:40]:
        h = abs(c["half_angle"])
        out.append(_cand(h, "angle", "solid", f"cone half-angle {h:g}°", False))
        out.append(_cand(2 * h, "angle", "solid", f"cone included angle {2 * h:g}°", False))
    for h in holes[:40]:                                     # axis to planar faces parallel to it
        for key, ds in groups.items():
            if abs(_dot(rep[key], h["u"])) > 1e-6:
                continue
            base = _dot(rep[key], h["c"])
            for d in sorted(ds, key=lambda d: abs(d - base))[:4]:
                if abs(d - base) > 1e-9:
                    out.append(_cand(abs(d - base), "length", "solid", f"axis of cylinder Ø{2 * h['r']:g} to a face "
                                     f"(normal {_fmtv(key)})", False))
    hs = holes[:30]
    for i in range(len(hs)):                                 # axis to axis (pitch)
        for j in range(i + 1, len(hs)):
            a, b = hs[i], hs[j]
            if abs(abs(_dot(a["u"], b["u"])) - 1) > 1e-6:
                continue
            d = _norm(_cross(_sub(b["c"], a["c"]), a["u"]))
            if d > 1e-6:
                out.append(_cand(d, "length", "solid", f"axis to axis, cylinders Ø{2 * a['r']:g} and Ø{2 * b['r']:g}",
                                 False))
    return out


def _fmtv(v) -> str:
    return "(" + ", ".join(f"{x:.3g}" for x in v) + ")"


def _tol(v: float, kind: str) -> float:
    if kind == "count":
        return 0.0
    return max(0.005, 5e-4 * abs(v))


def _norm_dims(dimensions) -> list[dict]:
    if dimensions is None:
        return []
    if isinstance(dimensions, dict):
        dimensions = [{"name": k, "value": v} for k, v in dimensions.items()]
    out = []
    for i, d in enumerate(dimensions):
        if not isinstance(d, dict) or "value" not in d:
            raise LintError(f"Dimension {i + 1} needs a value: {d!r}.",
                            'Pass dimensions as [{"name": "width", "value": 40}, ...].')
        try:
            v = float(d["value"])
        except (TypeError, ValueError):
            raise LintError(f"Dimension {d.get('name', i + 1)!r} has a value that is not a number: {d['value']!r}.",
                            "Give the number alone, in mm or degrees.") from None
        kind = str(d.get("kind") or "any").lower()
        if kind not in ("any", "length", "angle", "count"):
            raise LintError(f"Dimension {d.get('name', i + 1)!r}: kind must be length, angle, count or any.")
        out.append({"name": str(d.get("name") or f"#{i + 1}"), "value": v, "kind": kind})
    return out


SOURCE_RANK = {"sketch": 0, "feature": 1, "solid": 2, "spreadsheet": 3}

#: words that make a dimension's name an angle ("draft_angle", "PressureAngle")
ANGLE_WORDS = {"angle", "angles", "deg", "degree", "degrees"}
#: words that make a dimension's name a count ("hole_count", "n_teeth", "numSlots", "bolts")
COUNT_WORDS = {"count", "counts", "number", "num", "qty", "quantity", "n", "occurrences", "instances", "copies",
               "holes", "slots", "teeth", "ribs", "spokes", "bolts", "screws", "pins", "fins", "vents", "legs",
               "studs", "posts", "bosses", "notches", "tabs", "clips", "magnets", "blades", "lobes", "fingers"}

#: words that make a dimension's name a size, which win over a count word ("holes_diameter" is a diameter)
SIZE_WORDS = {"diameter", "diameters", "dia", "diam", "radius", "radii", "width", "length", "height", "depth",
              "thickness", "thick", "size", "pitch", "spacing", "offset", "distance", "gap", "clearance", "wall",
              "od", "id", "mm", "wide", "long", "tall", "deep", "high", "span", "chamfer", "fillet", "margin"}


def name_tokens(name: str) -> set[str]:
    """The words of a dimension's name: split on anything not a letter or digit and on camelCase, lower case
    ("rectangle_width" is {"rectangle", "width"}; "DraftAngle" is {"draft", "angle"})."""
    s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", str(name))
    return {w.lower() for w in re.split(r"[^A-Za-z0-9]+", s) if w}


def check_dimensions(facts: dict, dimensions) -> list[dict]:
    dims = _norm_dims(dimensions)
    if not dims:
        return []
    cands = candidates(facts)
    rows = []
    for d in dims:
        v, want = d["value"], d["kind"]
        words = name_tokens(d["name"])
        if want == "any" and words & ANGLE_WORDS:
            want = "angle"                                   # "pressure_angle", "draft angle": degrees
        elif want == "any" and words & COUNT_WORDS and not words & SIZE_WORDS and float(v).is_integer():
            want = "count"                                   # "hole_count", "n_teeth": a number of things
        if want == "any":                                    # a size; a count or an angle only when asked
            pool = [c for c in cands if c["kind"] not in ("angle", "count")]
        else:
            pool = [c for c in cands if c["kind"] in (want, "any")]
        hits = []
        for c in pool:
            tol = _tol(v, c["kind"] if c["kind"] != "any" else "length")
            if abs(c["value"] - v) <= tol:
                hits.append(c)
        hits.sort(key=lambda c: (SOURCE_RANK[c["source"]], abs(c["value"] - v)))
        seen, where = set(), []
        for c in hits:
            if c["at"] in seen:
                continue
            seen.add(c["at"])
            where.append({"at": c["at"], "source": c["source"], "kind": c["kind"], "value": _r(c["value"], 6)})
        row = {"name": d["name"], "value": v, "kind": want, "carried": False, "where": where[:6]}
        driving = [w for w in where if w["source"] in ("sketch", "feature")]
        if driving:
            row["carried"] = True
            row["note"] = f"Carried by {driving[0]['at']}" + (f" and {len(driving) - 1} more" if len(driving) > 1 else "") + "."
        elif any(w["source"] == "solid" for w in where):
            row["carried"] = "solid only"
            row["note"] = ("The solid shows it, but no sketch dimension or feature property holds it: it follows "
                           "from other values. To make it editable, constrain it in a sketch or set it as a feature "
                           "property.")
        elif where:
            row["carried"] = "spreadsheet only"
            row["note"] = ("Only a spreadsheet cell holds it; no sketch or feature reads that cell. Bind the sketch "
                           "constraint or feature property to the cell with an expression.")
        else:
            row["note"] = "Not carried anywhere in the model."
            near: dict = {}                                  # the closest distinct values, best source first
            for c in sorted(pool, key=lambda c: (abs(c["value"] - v), SOURCE_RANK[c["source"]])):
                near.setdefault(round(c["value"], 6), c)
                if len(near) == 3:
                    break
            row["nearest"] = [{"at": c["at"], "source": c["source"], "value": _r(c["value"], 6),
                               "off_by": _r(c["value"] - v, 6)} for c in near.values()]
        rows.append(row)
    return rows


# -- the entry points -------------------------------------------------------------------------------------------------
def inspect(path: str | Path, dimensions=None, exe: str | None = None, timeout: float = TIMEOUT,
            allow_python: bool = False) -> dict:
    """Lint one .FCStd: structure findings, counts, volume table, and (with dimensions) the self-check.
    allow_python: open a file with Python-backed objects (FeaturePython, a Proxy naming a module) in FreeCAD anyway;
    by default such a file is refused before FreeCAD starts, since opening it runs its code."""
    dims = _norm_dims(dimensions)                             # refuse bad input before FreeCAD starts
    facts = collect(path, exe, timeout, allow_python=allow_python)
    out = {"file": str(Path(path).expanduser().resolve()), "freecad": facts.get("freecad"), **analyse(facts)}
    if dims:
        rows = check_dimensions(facts, dims)
        out["dimensions"] = rows
        missing = [r["name"] for r in rows if r["carried"] is False]
        weak = [r["name"] for r in rows if r["carried"] in ("solid only", "spreadsheet only")]
        out["dimensions_summary"] = {"given": len(rows), "carried": sum(1 for r in rows if r["carried"] is True),
                                     "solid_or_sheet_only": weak, "not_carried": missing}
        if missing:
            out["findings"].append(_f("warning", "dimension_missing", f"{len(missing)} of {len(rows)} dimensions are "
                                      f"not carried by the model: {', '.join(missing[:12])}.",
                                      "Compare each with its nearest candidates: a wrong value, a radius drawn where "
                                      "a diameter was meant, or a feature not built yet."))
            out["warnings"] += 1
    out["summary"] = summary(out)
    return out


def summary(r: dict) -> str:
    b = r.get("body") or {}
    head = ("Clean: " if r["ok"] and not r["warnings"] else
            f"{r['errors']} error{'s' * (r['errors'] != 1)}, {r['warnings']} warning{'s' * (r['warnings'] != 1)}: ")
    bits = []
    if b:
        bits.append(f"{b.get('label')} has {b.get('solids')} solid(s), {b.get('faces')} faces, "
                    f"{b.get('edges')} edges, {b.get('vertexes')} vertices, volume {b.get('volume')} mm³")
    first = [f["message"].rstrip(".") for f in r["findings"] if f["level"] == "error"][:2]
    return head + "; ".join(bits + first)


def main(argv=None) -> int:
    """form fcstd lint FILE [--dims JSON|@file.json] [--allow-python]: prints the report as JSON."""
    import argparse
    ap = argparse.ArgumentParser(prog="form fcstd lint",
                                 description="Check a FreeCAD PartDesign file: one Body, one solid, native features, "
                                             "features that change the solid, and where the given dimensions live.")
    ap.add_argument("file")
    ap.add_argument("--dims", default=None, help='JSON: [{"name": "width", "value": 40}, ...] or {"width": 40}; '
                                                  "@file.json reads it from a file")
    ap.add_argument("--timeout", type=float, default=TIMEOUT)
    ap.add_argument("--allow-python", action="store_true",
                    help="open the file even when it holds Python-backed objects (FeaturePython, a Proxy naming a "
                         "module): FreeCAD runs their code on open, so only for files you trust")
    a = ap.parse_args(argv)
    try:
        dims = None
        if a.dims:
            text = a.dims
            if a.dims.startswith("@"):
                try:
                    text = Path(a.dims[1:]).expanduser().read_text(encoding="utf-8")
                except (OSError, ValueError) as e:
                    raise LintError(f"--dims could not read {a.dims[1:]}: {getattr(e, 'strerror', None) or e}",
                                    "Give the path of a JSON file after @, or the JSON itself.") from None
            try:
                dims = json.loads(text)
            except ValueError as e:
                raise LintError(f"--dims is not JSON: {e}", '--dims \'[{"name": "width", "value": 40}]\'') from None
        print(json.dumps(inspect(a.file, dims, timeout=a.timeout, allow_python=a.allow_python), indent=1, ensure_ascii=False))
        return 0
    except LintError as e:
        print(json.dumps({"error": {"message": str(e), "hint": e.hint}}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
