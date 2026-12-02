"""The FreeCAD side of the PartDesign export (form/partdesign.py). This file runs inside FreeCADCmd, never in Form
Studio: form/partdesign.py writes it into the export script after the plan (PLAN = {...}), so the script stands alone.

It builds one PartDesign Body from the plan, one step at a time, and checks every step against the solid Form Studio
built for it (a B-rep file next to the script): the symmetric difference of the two solids, relative to the expected
volume the step changed (never less than STEP_FLOOR of the whole), must be within TOL. A native feature that does not recompute, or recomputes to another solid, is taken out
again; the step is then tried in its other variants (a direction reversed, a join kind), and when none matches it is
put in as a frozen solid (PartDesign Booleans in the same Body whose tool is a hidden Part solid, never a second
Body), and the report says so. The file has exactly one PartDesign Body with a solid for a design of one solid.
Only a step whose native feature recomputed to the expected solid is reported editable.

Edges and faces a fillet, chamfer or thickness acts on are found on the previous feature's shape in FreeCAD by their
geometry (centre of mass, length or area, direction), so the names written into the document (Edge12, Face3) are the
ones FreeCAD gives the solid it recomputed. FreeCAD's topological naming is still fragile: after an edit that changes
the topology before such a feature, FreeCAD may attach it to another edge or fail; the report says this too.
"""
# ruff: noqa: E402  (FreeCAD's modules exist only inside FreeCAD; they are imported in run())
import json
import math
import os
import sys

TAG = "FORM_PARTDESIGN_RESULT "
TOL = 2e-4                 # symmetric difference / the step's own change at which a step counts as the same solid
STEP_FLOOR = 1e-6          # the least change a step is measured against, as a share of the expected volume
SUPERSEDED = "Superseded: "  # the label prefix of a Body a later step had to start again from
TOOL = "Frozen tool: "     # the label of the hidden solid a frozen step's Boolean uses as its tool
MATCH = 2e-3               # mm: an edge's or face's centre of mass is found again within this
# Object types that make a PartDesign Body's solid natively (a sketch, a feature with its own parameters, a datum,
# the origin), and the ones that only hold others. Anything else that carries faces (a Part::Feature holding a
# solid, a binder) is baked geometry: lint() names it, and strict mode refuses the file.
NATIVE = {"Sketcher::SketchObject", "PartDesign::Pad", "PartDesign::Pocket", "PartDesign::Revolution",
          "PartDesign::Groove", "PartDesign::Hole", "PartDesign::AdditiveLoft", "PartDesign::SubtractiveLoft",
          "PartDesign::AdditivePipe", "PartDesign::SubtractivePipe", "PartDesign::AdditiveHelix",
          "PartDesign::SubtractiveHelix", "PartDesign::Fillet", "PartDesign::Chamfer", "PartDesign::Draft",
          "PartDesign::Thickness", "PartDesign::LinearPattern", "PartDesign::PolarPattern", "PartDesign::Mirrored",
          "PartDesign::Scaled", "PartDesign::MultiTransform", "PartDesign::Plane", "PartDesign::Line",
          "PartDesign::Point", "PartDesign::CoordinateSystem", "App::Origin", "App::Line", "App::Plane", "App::Point",
          "Spreadsheet::Sheet"}
NATIVE_PREFIXES = ("PartDesign::Additive", "PartDesign::Subtractive")    # primitives: box, cylinder, wedge...
CONTAINERS = {"PartDesign::Body", "PartDesign::Boolean", "PartDesign::FeatureBase"}


def _say(obj):
    sys.stdout.write(TAG + json.dumps(obj) + "\n")
    sys.stdout.flush()


def _stats(shape):
    try:
        bb = shape.optimalBoundingBox(False, False)
    except Exception:
        bb = shape.BoundBox
    return {"volume": float(shape.Volume), "faces": len(shape.Faces), "solids": len(shape.Solids),
            "valid": bool(shape.isValid()),
            "bbox": [[bb.XMin, bb.YMin, bb.ZMin], [bb.XMax, bb.YMax, bb.ZMax]]}


def _dev(actual, expected, before=None):
    """|A xor E| over what the step changed, |B xor E| (B: the solid before the step), never less than STEP_FLOOR of
    the expected volume; with no solid before it, over the expected volume. 0 is the same solid.

    Measured against the whole body, a small feature on a large one hides: a 2.4 mm pocket in a 200 x 200 x 10 plate
    is 3e-5 of the plate, so a pocket FreeCAD left out, or cut into air, would pass. Measured against its own change it
    is a deviation of 1."""
    if actual is None or actual.isNull() or not actual.Solids:
        return 1.0
    va, ve = actual.Volume, expected.Volume
    base = max(abs(ve), 1e-9)
    if before is not None and not before.isNull() and before.Solids:
        try:
            change = abs(before.Volume + ve - 2 * before.common(expected).Volume)
            base = max(change, STEP_FLOOR * abs(ve), 1e-9)
        except Exception:
            pass
    try:
        d = abs(va + ve - 2 * actual.common(expected).Volume) / base
    except Exception:
        d = 1.0
    if d > TOL and abs(va - ve) <= TOL * base:
        alt = _same_boundary(actual, expected)
        if alt is not None:
            d = min(d, alt / base)
    return d


def _same_boundary(a, e):
    """OCCT's boolean between two coincident solids can fail outright (a revolved cone against the same cone made
    another way: the common comes back empty). Then: the same volume and area, and every vertex and edge midpoint of
    each on the other's boundary; the volume difference (mm3) is the deviation. None when that does not hold."""
    import Part
    try:
        if abs(a.Area - e.Area) > TOL * max(e.Area, 1e-9):
            return None
        near = 1e-6 * max(e.BoundBox.DiagonalLength, 1.0)
        for x, y in ((a, e), (e, a)):
            pts = [v for v in x.Vertexes] + [Part.Vertex(ed.valueAt(0.5 * (ed.FirstParameter + ed.LastParameter)))
                                              for ed in x.Edges]
            if any(y.distToShape(p)[0] > near for p in pts):
                return None
        return abs(a.Volume - e.Volume)
    except Exception:
        return None


def _solid_of(doc):
    """The document's part: its one Body, or every Body's solid together for a design of several parts."""
    import Part
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and not o.Label.startswith((TOOL, SUPERSEDED))]
    if len(bodies) == 1:
        return bodies[0].Shape
    return Part.makeCompound([b.Shape for b in bodies if not b.Shape.isNull()])


def lint(doc, parts=1):
    """What a native-only reader checks: one Body with a solid (one per part), one solid in it, its Shape backed by
    its Tip, and no object outside the native leaves that carries faces."""
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    full = [b for b in bodies if not b.Shape.isNull() and b.Shape.Volume > 1e-9]
    baked = []
    for o in doc.Objects:
        t = o.TypeId
        if t in NATIVE or t in CONTAINERS or t.startswith(NATIVE_PREFIXES):
            continue
        try:
            faces = 0 if o.Shape.isNull() else len(o.Shape.Faces)
        except Exception:
            faces = 0
        if faces:
            baked.append({"object": o.Name, "type": t, "label": o.Label})
    tip_ok, solids = True, []
    for b in full:
        solids.append(len(b.Shape.Solids))
        tip = b.Tip
        if tip is None or tip.Shape.isNull() or abs(tip.Shape.Volume - b.Shape.Volume) > 1e-6 * max(b.Shape.Volume, 1):
            tip_ok = False
    problems = []
    if len(full) != parts:
        problems.append("%d PartDesign Bodies with a solid (%s); %d expected" % (len(full), ", ".join(b.Name for b in full)
                                                                                 or "none", parts))
    if any(n != 1 for n in solids):
        problems.append("a Body's shape is %s solids, not one" % solids)
    if not tip_ok:
        problems.append("a Body's shape is not its Tip's")
    if baked:
        problems.append("geometry not made by a PartDesign feature: " + ", ".join(
            "%s (%s)" % (x["object"], x["type"]) for x in baked))
    return {"bodies": len(full), "solids": solids, "tip_backs_shape": tip_ok, "baked": baked, "problems": problems,
            "native_only": not problems}


def run(plan, here, out_path):
    import FreeCAD as App
    import Part
    import Sketcher

    V = App.Vector
    rep = {"ok": False, "version": ".".join(str(x) for x in App.Version()[:3]), "steps": [], "bound": [],
           "notes": []}
    doc = App.newDocument(plan.get("doc") or "FormStudio")
    # Element names written in full, not as string-hasher ids: with the hasher, a fillet made by script lost its
    # edges on the first edit of the sketch before it (FreeCAD 1.1.4); with full names it keeps them.
    if "UseHasher" in doc.PropertiesList:
        doc.UseHasher = False
    sheet = doc.addObject("Spreadsheet::Sheet", "Params")
    sheet.Label = "Params"
    for col, head in zip("ABCDEFG", ("Parameter", "Key", "Value", "Unit", "Source", "Min", "Max")):
        sheet.set(col + "1", head)
    alias = {}
    for i, p in enumerate(plan.get("params") or [], start=2):
        sheet.set("A%d" % i, str(p["label"]))
        sheet.set("B%d" % i, str(p["key"]))
        sheet.set("C%d" % i, repr(float(p["value"])))
        sheet.set("D%d" % i, str(p.get("unit") or ""))
        sheet.set("E%d" % i, str(p.get("source") or ""))
        if p.get("min") is not None:
            sheet.set("F%d" % i, repr(float(p["min"])))
        if p.get("max") is not None:
            sheet.set("G%d" % i, repr(float(p["max"])))
        for name in (p["alias"], "p_" + p["alias"]):
            try:
                sheet.setAlias("C%d" % i, name)
                alias[p["key"]] = name
                break
            except Exception as e:
                why = e
        else:
            rep["notes"].append("parameter %s has no cell name in FreeCAD (%s)" % (p["key"], why))
    rep["aliases"] = dict(alias)
    doc.recompute()
    body = doc.addObject("PartDesign::Body", "Body")
    body.Label = plan.get("label") or "Body"
    origin = {f.Role: f for f in body.Origin.OriginFeatures}
    objs = {}
    bound_now = []
    current = {"part": None}                 # the part whose Body the steps go into (None: the one Body)

    def bind(obj, prop, key, scale=""):
        if key and key in alias:
            obj.setExpression(prop, "Params." + alias[key] + scale)
            bound_now.append(key)

    def load(name):
        """A solid the plan names: from the script itself (a frozen piece's tool), else from the steps folder next to
        it (what each step is checked against); None when neither has it (a check that cannot be made)."""
        if not name:
            return None
        s = Part.Shape()
        text = (plan.get("inline") or {}).get(name)
        if text is not None:
            s.importBrepFromString(text)
        else:
            path = os.path.join(here, name)
            if not os.path.isfile(path):
                return None
            s.read(path)
        if not s.Placement.isIdentity():
            # a solid written with a location (build123d's Pos()) keeps it as its Placement, which a Body's
            # BaseFeature drops: the geometry is moved there instead, so the solid stays where it was built
            solids = [Part.Solid(x) for x in s.Solids]
            if solids:
                s = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
        return s

    def placement(o, x, z):
        x, z = V(*x), V(*z)
        y = z.cross(x)
        m = App.Matrix(x.x, y.x, z.x, o[0], x.y, y.y, z.y, o[1], x.z, y.z, z.z, o[2], 0, 0, 0, 1)
        return App.Placement(m)

    def same_placement(a, b):
        return (a.Base - b.Base).Length < 1e-6 and all(
            (a.Rotation.multVec(V(*e)) - b.Rotation.multVec(V(*e))).Length < 1e-6 for e in ((1, 0, 0), (0, 0, 1)))

    def sketch(name, sk, made):
        s = body.newObject("Sketcher::SketchObject", name)
        made.append(s)
        pl = sk["plane"]
        want = placement(pl["origin"], pl["x"], pl["z"])
        if pl.get("ref") and objs.get(pl["ref"]) is not None:
            s.AttachmentSupport = [(objs[pl["ref"]], "")]
            s.MapMode = "FlatFace"
            s.recompute()
            if not same_placement(s.Placement, want):
                s.MapMode = "Deactivated"
                s.AttachmentSupport = []
                s.Placement = want
                rep["notes"].append("%s: the sketch is placed on %s's plane, not attached (FreeCAD orients it "
                                    "differently)" % (name, pl["ref"]))
        elif pl.get("datum"):
            s.AttachmentSupport = [(origin[pl["datum"] + "_Plane"], "")]
            s.MapMode = "FlatFace"
            s.AttachmentOffset = App.Placement(V(0, 0, float(pl.get("offset") or 0)), App.Rotation())
            s.recompute()
            if not same_placement(s.Placement, want):
                s.MapMode = "Deactivated"
                s.AttachmentSupport = []
                s.Placement = want
                rep["notes"].append("%s: FreeCAD's %s plane is oriented differently; the sketch is placed, not "
                                    "attached" % (name, pl["datum"]))
        else:
            s.MapMode = "Deactivated"
            s.Placement = want
        for g in sk["geometry"]:
            t = g["t"]
            if t == "line":
                geo = Part.LineSegment(V(g["a"][0], g["a"][1], 0), V(g["b"][0], g["b"][1], 0))
            elif t == "circle":
                geo = Part.Circle(V(g["o"][0], g["o"][1], 0), V(0, 0, 1), g["r"])
            elif t == "arc":
                geo = Part.ArcOfCircle(Part.Circle(V(g["o"][0], g["o"][1], 0), V(0, 0, 1), g["r"]), g["a0"], g["a1"])
            else:
                geo = Part.Point(V(g["p"][0], g["p"][1], 0))
            s.addGeometry(geo, bool(g.get("c")))
        for c in sk.get("constraints") or []:
            args = list(c["a"])
            if "v" in c:
                args.append(math.radians(c["v"]) if c.get("angle") else float(c["v"]))
            try:
                k = s.addConstraint(Sketcher.Constraint(c["t"], *args))
            except Exception as e:
                rep["notes"].append("%s: a %s constraint was not taken (%s)" % (name, c["t"], e))
                continue
            if c.get("name"):
                try:
                    s.renameConstraint(k, c["name"])
                    if c.get("bind") in alias:
                        s.setExpression("Constraints." + c["name"], "Params." + alias[c["bind"]] +
                                        (" * 1 deg" if c.get("angle") else ""))
                        bound_now.append(c["bind"])
                except Exception as e:
                    rep["notes"].append("%s: dimension %s is not bound (%s)" % (name, c["name"], e))
        try:
            red = list(s.RedundantConstraints or []) + list(s.ConflictingConstraints or [])
        except Exception:
            red = []
        if s.solve() != 0 or red:
            for k in sorted(set(red), reverse=True):
                s.delConstraint(k - 1)
            if red:
                rep["notes"].append("%s: %d redundant constraint(s) left out" % (name, len(set(red))))
        return s

    def match_edges(shape, sigs):
        names = []
        for sig in sigs:
            best = None
            for i, e in enumerate(shape.Edges):
                d = (e.CenterOfMass - V(*sig["c"])).Length + abs(e.Length - sig["l"])
                if best is None or d < best[0]:
                    best = (d, i)
            if best is None or best[0] > MATCH * max(1.0, sig["l"]):
                raise RuntimeError("an edge (at %.2f, %.2f, %.2f) is not on FreeCAD's solid" % tuple(sig["c"]))
            names.append("Edge%d" % (best[1] + 1))
        return names

    def match_faces(shape, sigs):
        names = []
        for sig in sigs:
            best = None
            for i, f in enumerate(shape.Faces):
                d = (f.CenterOfMass - V(*sig["c"])).Length + abs(f.Area - sig["a"]) / max(1.0, sig["a"])
                if best is None or d < best[0]:
                    best = (d, i)
            if best is None or best[0] > MATCH * 10:
                raise RuntimeError("a face (at %.2f, %.2f, %.2f) is not on FreeCAD's solid" % tuple(sig["c"]))
            names.append("Face%d" % (best[1] + 1))
        return names

    def axis_ref(ax, at, made):
        ax = [float(a) for a in ax]
        at = [float(a) for a in (at or (0, 0, 0))]
        if max(abs(a) for a in at) < 1e-9:
            for i, role in enumerate(("X_Axis", "Y_Axis", "Z_Axis")):
                if abs(abs(ax[i]) - 1) < 1e-9:
                    return (origin[role], [""]), ax[i] < 0
        d = body.newObject("PartDesign::Line", "Axis")
        made.append(d)
        d.MapMode = "Deactivated"
        d.Placement = App.Placement(V(*at), App.Rotation(V(0, 0, 1), V(*ax)))
        return (d, [""]), False

    def apply(o, variant):
        for k, v in (variant or {}).items():
            setattr(o, k, v)

    def pad_or_pocket(st, made, variant, sk, depth, key, kind, through=False, mid=False, name=None):
        s = sketch((name or st["feature"]) + "_sketch", sk, made)
        o = body.newObject("PartDesign::Pad" if kind == "pad" else "PartDesign::Pocket", name or st["feature"])
        made.append(o)
        o.Profile = s
        if through:
            o.Type = "ThroughAll"
            o.Midplane = bool(mid)
        else:
            o.Length = float(depth)
            bind(o, "Length", key)
        apply(o, variant)
        return o

    def plane_link(pl, prev, made):
        """A plane a mirror or draft names: an origin plane, a datum plane feature, a face, or a Plane placed there."""
        if pl.get("origin_plane"):
            return (origin[pl["origin_plane"] + "_Plane"], [""])
        if pl.get("ref") and objs.get(pl["ref"]) is not None:
            return (objs[pl["ref"]], [""])
        if pl.get("face"):
            return (prev, match_faces(prev.Shape, [pl["face"]]))
        d = body.newObject("PartDesign::Plane", "Plane")
        made.append(d)
        d.MapMode = "Deactivated"
        d.Placement = placement(pl["origin"], pl["x"], pl["z"])
        return (d, [""])

    def ends(st, o, variant, prev):
        bd = st.get("bind", {})
        ft = -1.0 if (variant or {}).get("flip_taper") else 1.0
        fo = -1.0 if (variant or {}).get("flip_offset") else 1.0
        two = "side2" in st
        if two:
            o.SideType = "Two sides"
        elif st.get("midplane"):
            o.SideType = "Symmetric"
        for n, sd in ((1, st["side1"]), (2, st.get("side2"))):
            if sd is None:
                continue
            suf = "" if n == 1 else "2"
            setattr(o, "Type" + suf, sd["Type"])
            if "Length" in sd:
                setattr(o, "Length" + suf, float(sd["Length"]))
                if not sd.get("computed"):
                    bind(o, "Length" + suf, bd.get("depth" if n == 1 else "depth2"))
            if sd.get("face"):
                setattr(o, "UpToFace" + suf, (prev, match_faces(prev.Shape, [sd["face"]])))
            off = st.get("offset" if n == 1 else "offset2") or 0.0
            if off:
                setattr(o, "Offset" + suf, -fo * float(off))
                bind(o, "Offset" + suf, bd.get("offset" if n == 1 else "offset2"), " * -1" if fo > 0 else "")
            tp = st.get("taper" if n == 1 else "taper2") or 0.0
            if tp:
                setattr(o, "TaperAngle" + suf, ft * float(tp))
                bind(o, "TaperAngle" + suf, bd.get("draft" if n == 1 else "draft2"),
                     " * 1 deg" if ft > 0 else " * -1 deg")
        if st.get("reversed"):
            o.Reversed = True

    def build(st, variant, made):
        k, fid = st["kind"], st["feature"]
        prev = body.Tip
        if k in ("pad", "pocket") and st.get("ends"):
            s = sketch(fid + "_sketch", st["sketch"], made)
            o = body.newObject("PartDesign::Pad" if k == "pad" else "PartDesign::Pocket", fid)
            made.append(o)
            o.Profile = s
            ends(st, o, variant, prev)
            return o
        if k in ("pad", "pocket"):
            return pad_or_pocket(st, made, variant, st["sketch"], st.get("depth"), st.get("bind", {}).get("depth"), k,
                                 through=st.get("through", False), mid=st.get("midplane", False))
        if k == "pipe":
            s = sketch(fid + "_sketch", st["sketch"], made)
            o = body.newObject("PartDesign::SubtractivePipe" if st.get("cut") else "PartDesign::AdditivePipe", fid)
            made.append(o)
            o.Profile = s
            if st.get("spine"):
                sp = sketch(fid + "_path", st["spine"], made)
                sp.Visibility = False
                o.Spine = (sp, ["Edge%d" % (i + 1) for i, g in enumerate(st["spine"]["geometry"]) if not g.get("c")])
            else:
                o.Spine = (prev, match_edges(prev.Shape, st["spine_edges"]))
            o.Mode = "Frenet" if st.get("frenet") else "Standard"
            apply(o, variant)
            return o
        if k == "loft":
            secs = [sketch("%s_s%d" % (fid, i + 1), sk, made) for i, sk in enumerate(st["sections"])]
            o = body.newObject("PartDesign::SubtractiveLoft" if st.get("cut") else "PartDesign::AdditiveLoft", fid)
            made.append(o)
            o.Profile = secs[0]
            o.Sections = secs[1:]
            o.Ruled = bool(st.get("ruled"))
            apply(o, variant)
            return o
        if k == "mirrored":
            o = body.newObject("PartDesign::Mirrored", fid)
            made.append(o)
            if st.get("of"):
                missing = [f for f in st["of"] if objs.get(f) is None]
                if missing:
                    raise RuntimeError("it mirrors %s, which is not a native feature here" % ", ".join(missing))
                o.Originals = [objs[f] for f in st["of"]]
            else:
                o.TransformMode = "Whole shape"
            o.MirrorPlane = plane_link(st["plane"], prev, made)
            apply(o, variant)
            return o
        if k == "draft":
            o = body.newObject("PartDesign::Draft", fid)
            made.append(o)
            o.Base = (prev, match_faces(prev.Shape, st["faces"]))
            o.NeutralPlane = plane_link(st["plane"], prev, made)
            o.Angle = float(st["angle"])
            bind(o, "Angle", st.get("bind", {}).get("angle"), " * 1 deg")
            if st.get("flip"):
                o.Reversed = not o.Reversed
            apply(o, {kk: (not o.Reversed if kk == "Reversed" else vv) for kk, vv in (variant or {}).items()})
            return o
        if k in ("revolution", "groove"):
            s = sketch(fid + "_sketch", st["sketch"], made)
            o = body.newObject("PartDesign::Revolution" if k == "revolution" else "PartDesign::Groove", fid)
            made.append(o)
            o.Profile = s
            o.ReferenceAxis = (s, [st["axis_ref"]])
            o.Angle = float(st["angle"])
            bind(o, "Angle", st.get("bind", {}).get("angle"), " * 1 deg")
            if st.get("upto_face"):
                o.Type = "UpToFace"
                o.UpToFace = (prev, match_faces(prev.Shape, [st["upto_face"]]))
            if st.get("angle2"):
                o.Type = "TwoAngles"
                o.Angle2 = float(st["angle2"])
                bind(o, "Angle2", st.get("bind", {}).get("angle2"), " * 1 deg")
            if st.get("midplane"):
                o.Midplane = True
            apply(o, variant)
            return o
        if k in ("fillet", "chamfer"):
            names = match_edges(prev.Shape, st["edges"])
            o = body.newObject("PartDesign::Fillet" if k == "fillet" else "PartDesign::Chamfer", fid)
            made.append(o)
            o.Base = (prev, names)
            if k == "fillet":
                o.Radius = float(st["size"])
                bind(o, "Radius", st.get("bind", {}).get("size"))
            else:
                o.ChamferType = "Equal distance"
                o.Size = float(st["size"])
                bind(o, "Size", st.get("bind", {}).get("size"))
            apply(o, variant)
            return o
        if k == "thickness":
            names = match_faces(prev.Shape, st["faces"])
            o = body.newObject("PartDesign::Thickness", fid)
            made.append(o)
            o.Base = (prev, names)
            o.Value = float(st["thickness"])
            o.Mode = "Skin"
            bind(o, "Value", st.get("bind", {}).get("thickness"))
            apply(o, variant)
            return o
        if k == "hole":
            sk = {"plane": {"origin": st["origin"], "x": st["x"], "z": st["normal"]},
                  "geometry": [{"t": "circle", "o": [0, 0], "r": st["d"] / 2}], "constraints": []}
            s = sketch(fid + "_sketch", sk, made)
            o = body.newObject("PartDesign::Hole", fid)
            made.append(o)
            o.Profile = s
            iso = (variant or {}).get("iso")
            if iso:
                o.ThreadType = "ISOMetricProfile"
                size = next((z for z in o.getEnumerationsOfProperty("ThreadSize") if z.split("x")[0] == iso["size"]), None)
                if size is None:
                    raise RuntimeError("FreeCAD has no ISO size " + iso["size"])
                o.ThreadSize = size
                o.Threaded = bool(iso.get("threaded"))
                if not o.Threaded:
                    o.ThreadFit = iso["fit"]
            else:
                o.ThreadType = "None"
                o.Diameter = float(st["d"])
                bind(o, "Diameter", st.get("bind", {}).get("d"))
            if st.get("depth"):
                o.DepthType = "Dimension"
                o.Depth = float(st["depth"])
                bind(o, "Depth", st.get("bind", {}).get("depth"))
            else:
                o.DepthType = "ThroughAll"
            o.DrillPoint = "Flat"
            style = st.get("style") or "plain"
            if style == "counterbore":
                o.HoleCutType = "Counterbore"
                o.HoleCutDiameter = float(st["head_d"])
                o.HoleCutDepth = float(st["head_depth"])
                bind(o, "HoleCutDiameter", st.get("bind", {}).get("head_d"))
                bind(o, "HoleCutDepth", st.get("bind", {}).get("head_depth"))
            elif style == "countersink":
                o.HoleCutType = "Countersink"
                o.HoleCutDiameter = float(st["head_d"])
                o.HoleCutCountersinkAngle = 90.0
                bind(o, "HoleCutDiameter", st.get("bind", {}).get("head_d"))
            o.recompute()
            if iso and abs(o.Diameter.Value - st["d"]) > 1e-3:
                raise RuntimeError("FreeCAD's %s %s hole is Ø%.3f, not Ø%.3f" % (iso["size"], iso.get("fit", ""),
                                                                                  o.Diameter.Value, st["d"]))
            return o
        if k in ("linear_pattern", "polar_pattern"):
            orig = objs.get(st["of"])
            if orig is None:
                raise RuntimeError("it repeats %s, which is not a native feature here" % st["of"])
            lin = k == "linear_pattern"
            ref, rev = axis_ref(st["axis"], None if lin else st.get("origin"), made)
            o = body.newObject("PartDesign::LinearPattern" if lin else "PartDesign::PolarPattern", fid)
            made.append(o)
            o.Originals = [orig]
            if lin:
                o.Direction = ref
            else:
                o.Axis = ref
            o.Reversed = rev
            o.Mode = "Spacing"
            o.Offset = float(st["step"])
            o.Occurrences = int(st["count"])
            bind(o, "Offset", st.get("bind", {}).get("step"), "" if lin else " * 1 deg")
            bind(o, "Occurrences", st.get("bind", {}).get("count"))
            apply(o, {kk: (not rev if kk == "Reversed" and vv == "flip" else vv) for kk, vv in (variant or {}).items()})
            return o
        if k == "prism":
            last = None
            for j, part in enumerate(st["parts"]):
                last = build_part(st, part, j, made)
            return last
        raise RuntimeError("no FreeCAD feature for kind " + k)

    def piece_mode(part):
        return part.get("mode") or ("fuse" if part["op"] in ("pad", "revolution", "loft") else "cut")

    def build_part(st, part, j, made):
        """One part of a step of free code: a sketch-based feature, a fillet or chamfer on edges found on the tip
        by their geometry, a loft between two sketches, or (op frozen) a Boolean whose tool is that piece."""
        fid, op = st["feature"], part["op"]
        name = "%s_%s%d" % (fid, op, j + 1)
        if op in ("revolution", "groove"):
            s = sketch(name + "_sketch", part["sketch"], made)
            last = body.newObject("PartDesign::Revolution" if op == "revolution" else "PartDesign::Groove", name)
            made.append(last)
            last.Profile = s
            last.ReferenceAxis = (s, [part["axis_ref"]])
            last.Angle = float(part["angle"])
        elif op in ("pad", "pocket"):
            last = pad_or_pocket(st, made, None, part["sketch"], part["length"], None, op,
                                 through=bool(part.get("through")), mid=bool(part.get("through")), name=name)
        elif op in ("fillet", "chamfer"):
            doc.recompute()
            prev = body.Tip
            names = match_edges(prev.Shape, part["edges"])
            last = body.newObject("PartDesign::Fillet" if op == "fillet" else "PartDesign::Chamfer", name)
            made.append(last)
            last.Base = (prev, names)
            if op == "fillet":
                last.Radius = float(part["size"])
            else:
                last.ChamferType = "Equal distance"
                last.Size = float(part["size"])
        elif op in ("loft", "subloft"):
            secs = [sketch("%s_s%d" % (name, i + 1), sk, made) for i, sk in enumerate(part["sections"])]
            last = body.newObject("PartDesign::AdditiveLoft" if op == "loft" else "PartDesign::SubtractiveLoft", name)
            made.append(last)
            last.Profile = secs[0]
            last.Sections = secs[1:]
            last.Ruled = bool(part.get("ruled"))
        elif op == "frozen":
            tool = doc.addObject("Part::Feature", name + "_solid")
            tool.Shape = load(part["brep"])
            tool.Visibility = False
            tool.Label = TOOL + fid
            last = body.newObject("PartDesign::Boolean", name)
            last.Type = "Fuse" if piece_mode(part) == "fuse" else "Cut"
            last.addObject(tool)
            made += [last, tool]
        else:
            raise RuntimeError("no FreeCAD feature for a piece made by " + op)
        body.Tip = last
        return last

    def piecewise(st, made, force=None):
        """The parts of a step one at a time, each checked against the solid before it with its piece added or cut;
        a native part that FreeCAD does not make the same is taken out and its piece goes in frozen, that piece
        only. Returns a row per piece."""
        cur = load(st.get("before_brep")) if st.get("before_brep") else None
        rows = []
        for j, part in enumerate(st["parts"]):
            piece = load(part.get("brep"))
            mode = piece_mode(part)
            if force is None and piece is None:
                raise RuntimeError("a %s part has no piece of its own to check against" % part["op"])
            want = None if piece is None else piece if cur is None else (
                cur.fuse(piece) if mode == "fuse" else cur.cut(piece))
            status, why = None, ""
            forced = force[j] if force else None
            if part["op"] != "frozen" and forced != "frozen":
                pm = []
                try:
                    build_part(st, part, j, pm)
                    doc.recompute()
                    bad = broken(pm)
                    if bad:
                        raise RuntimeError("did not recompute: " + ", ".join(bad))
                    dev = _dev(body.Tip.Shape, want, cur) if want is not None else 0.0
                    if dev > TOL and forced != "native":
                        raise RuntimeError("recomputed to another solid (%.4f%%)" % (dev * 100))
                    made += pm
                    status = "native"
                except Exception as e:
                    why = str(e)[:200]
                    remove(pm)
            if status is None:
                pm = []
                build_part(st, dict(part, op="frozen", mode=mode), j, pm)
                doc.recompute()
                if want is not None and _dev(body.Tip.Shape, want, cur) > TOL:
                    remove(pm)
                    raise RuntimeError("piece %s does not combine with the solid before it" % part.get("piece"))
                made += pm
                status = "frozen"
            row = {"piece": part.get("piece") or part["op"], "op": part["op"], "route": part.get("route", ""),
                   "status": status}
            if why:
                row["why"] = why
            rows.append(row)
            cur = want
        return rows

    def datum_plane(st):
        pl = st["plane"]
        want = placement(pl["origin"], pl["x"], pl["z"])
        d = body.newObject("PartDesign::Plane", st["feature"])
        at = st.get("attach")
        how = "placed"
        if at:
            d.AttachmentSupport = [(origin[at["datum"] + "_Plane"], "")]
            d.MapMode = "FlatFace"
            ax = V(1, 0, 0) if at.get("about", "x") == "x" else V(0, 1, 0)
            rot = App.Rotation(ax, float(at.get("angle") or 0))
            d.AttachmentOffset = App.Placement(rot.multVec(V(0, 0, float(at.get("offset") or 0))), rot)
            if not float(at.get("angle") or 0) and at.get("bind_offset"):
                bind(d, ".AttachmentOffset.Base.z", at["bind_offset"])
            elif not float(at.get("offset") or 0) and at.get("bind_angle"):
                bind(d, ".AttachmentOffset.Rotation.Angle", at["bind_angle"], " * 1 deg")
            doc.recompute()
            z_ok = (d.Placement.Rotation.multVec(V(0, 0, 1)) - want.Rotation.multVec(V(0, 0, 1))).Length < 1e-6
            on = abs((d.Placement.Base - want.Base).dot(want.Rotation.multVec(V(0, 0, 1)))) < 1e-6
            how = "native" if z_ok and on else "placed"
        if how == "placed":
            for e in list(d.ExpressionEngine):
                d.setExpression(e[0], None)
            bound_now.clear()
            d.MapMode = "Deactivated"
            d.AttachmentSupport = []
            d.Placement = want
            doc.recompute()
        objs[st["feature"]] = d
        rep["bound"] += [b for b in bound_now if b not in rep["bound"]]
        return {"status": "native", "objects": [d.Name], "bound": sorted(set(bound_now)), "dev": 0.0,
                "attached": how == "native"}

    def remove(made):
        for o in reversed(made):
            try:
                body.removeObject(o)
            except Exception:
                pass
            try:
                doc.removeObject(o.Name)
            except Exception:
                pass
        made.clear()
        doc.recompute()

    def broken(made):
        return [o.Name for o in made if not o.isValid() or "Invalid" in (o.State or [])]

    def restart(st, expected):
        """The last resort: the Body starts again from this step's solid. The Body before it and its features are
        taken out of the file (a second Body with a solid would be a second part), and the report says so."""
        nonlocal body, origin
        old, label = body, body.Label
        for o in list(old.Group):
            if o.isDerivedFrom("PartDesign::Boolean"):
                for t in list(o.Group):
                    try:
                        doc.removeObject(t.Name)
                    except Exception:
                        pass
        base = old.BaseFeature
        try:
            old.removeObjectsFromDocument()
        except Exception:
            pass
        doc.removeObject(old.Name)
        if base is not None:
            try:
                doc.removeObject(base.Name)
            except Exception:
                pass
        objs.clear()
        body = doc.addObject("PartDesign::Body", current["part"] or "Body")
        body.Label = label
        origin = {f.Role: f for f in body.Origin.OriginFeatures}
        f = doc.addObject("Part::Feature", st["feature"] + "_solid")
        f.Shape = expected
        f.Visibility = False
        body.BaseFeature = f
        doc.recompute()
        if current["part"]:
            rep.setdefault("restarts", {})[current["part"]] = st["i"]
        else:
            rep["restart_at"] = st["i"]
        rep["notes"].append("%s: FreeCAD could not combine this step's solid with the features before it, so the "
                            "Body starts again from it; the features before it are not in the file" % st["feature"])
        return [body, f]

    def frozen(st, expected):
        made = []
        tip = body.Tip
        if tip is not None and (tip.Shape.isNull() or not tip.Shape.Solids):
            return restart(st, expected)
        if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
            if body.BaseFeature is None and not [o for o in body.Group if o.isDerivedFrom("PartDesign::Feature")]:
                f = doc.addObject("Part::Feature", st["feature"] + "_solid")
                f.Shape = expected
                body.BaseFeature = f
                doc.recompute()
                return [f]
            raise RuntimeError("no solid to combine with")
        prev = tip.Shape

        def booleans(ops):
            made = []
            for op, shape in ops:
                # the tool is a plain hidden solid inside the Boolean, not a Body: the file keeps one Body
                tool = doc.addObject("Part::Feature", "%s_%s_solid" % (st["feature"], op.lower()))
                tool.Shape = shape
                tool.Visibility = False
                tool.Label = TOOL + st["feature"]
                b = body.newObject("PartDesign::Boolean", "%s_%s" % (st["feature"], op.lower()))
                b.Type = op
                b.addObject(tool)
                body.Tip = b
                made += [b, tool]
                doc.recompute()
            return made
        # first what the step added and cut (the earlier features stay live under it), else the whole solid
        eps = 1e-6 * max(expected.Volume, 1.0)
        ops = []
        try:
            add, cut = expected.cut(prev), prev.cut(expected)
            ops = [(op, sh) for op, sh in (("Fuse", add), ("Cut", cut)) if sh.Solids and sh.Volume > eps]
        except Exception:
            ops = []
        made = booleans(ops) if ops else []
        if not ops or _dev(body.Tip.Shape, expected, prev) > TOL:
            remove(made)
            made = booleans([("Fuse", expected), ("Common", expected)])
            if _dev(body.Tip.Shape, expected, prev) > TOL:
                remove(made)
                made = restart(st, expected)
        return made

    def run_steps(steps, part=None):
        for st in steps:
            row = {"i": st["i"], "feature": st["feature"], "label": st.get("label", ""), "kind": st["kind"],
                   "source": st.get("source", "")}
            if part:
                row["part"] = part
            if st["kind"] in ("suppressed", "skipped", "empty"):
                row["status"] = st["kind"]
                rep["steps"].append(row)
                continue
            if st["kind"] == "datum_plane":
                bound_now.clear()
                try:
                    row.update(datum_plane(st))
                except Exception as e:
                    row.update(status="failed", error=str(e)[:300])
                rep["steps"].append(row)
                continue
            expected = load(st.get("brep"))
            before = load(st.get("before_brep")) if st.get("before_brep") else None   # what the step changes from
            made, tried = [], []
            ok = False
            dec = (plan.get("decisions") or {}).get(str(st["i"]))
            cands = list(enumerate(st.get("variants") or [{}]))
            if dec is not None:                        # a replay: exactly what the checked run kept
                cands = [cands[dec["variant"]]] if dec["how"] == "native" else []
            if st["kind"] != "frozen":
                for vi, variant in cands:
                    bound_now.clear()
                    try:
                        main = build(st, variant, made)
                        if body.Tip is not main:            # a pattern made by script does not move the tip itself
                            body.Tip = main
                        doc.recompute()
                        bad = broken(made)
                        if bad:
                            raise RuntimeError("did not recompute: " + ", ".join(bad))
                        dev = _dev(body.Tip.Shape, expected, before) if expected is not None else 0.0
                        if dev > TOL and dec is None:
                            raise RuntimeError("recomputed to another solid (%.4f%% of the volume differs)" % (dev * 100))
                        ok = True
                        objs[st["feature"]] = main
                        row.update(status="decomposed" if st["kind"] == "prism" else "native", variant=vi, dev=dev,
                                   objects=[o.Name for o in made], bound=sorted(set(bound_now)))
                        if st["kind"] == "prism":
                            row["pieces"] = [{"piece": pt.get("piece") or pt["op"], "op": pt["op"],
                                              "route": pt.get("route", ""),
                                              "status": "frozen" if pt["op"] == "frozen" else "native"}
                                             for pt in st["parts"]]
                        if (variant or {}).get("iso"):
                            row["iso"] = variant["iso"]
                        rep["bound"] += [b for b in bound_now if b not in rep["bound"]]
                        break
                    except Exception as e:
                        tried.append(str(e)[:300])
                        remove(made)
            if not ok and st["kind"] == "prism" and (dec is None or dec["how"] == "pieces"):
                try:                                   # one part at a time: only what FreeCAD does not make freezes
                    made = []
                    pieces = piecewise(st, made, (dec or {}).get("pieces"))
                    dev = _dev(body.Tip.Shape, expected, before) if expected is not None else 0.0
                    if dev > TOL and dec is None:
                        raise RuntimeError("the parts together are another solid (%.4f%%)" % (dev * 100))
                    ok = True
                    row.update(status="decomposed", dev=dev, objects=[o.Name for o in made], pieces=pieces)
                except Exception as e:
                    tried.append("one part at a time: " + str(e)[:300])
                    remove(made)
            if ok and any(pc["status"] == "frozen" for pc in row.get("pieces") or []):
                row["status"] = "partial" if any(pc["status"] == "native" for pc in row["pieces"]) else "frozen"
            if not ok:
                try:
                    made = frozen(st, expected)
                    dev = _dev(body.Tip.Shape, expected, before)
                    row.update(status="frozen" if dev <= TOL else "failed", dev=dev, objects=[o.Name for o in made])
                except Exception as e:
                    row.update(status="failed", error=str(e)[:300])
            if tried:
                row["tried"] = tried
            if row.get("status") in ("native", "decomposed", "partial", "frozen"):
                d = {"how": "frozen" if row["status"] == "frozen" and "pieces" not in row else
                     "pieces" if "pieces" in row and "variant" not in row else "native"}
                if d["how"] == "native":
                    d["variant"] = row.get("variant", 0)
                if d["how"] == "pieces":
                    d["pieces"] = [pc["status"] for pc in row["pieces"]]
                rep.setdefault("decisions", {})[str(st["i"])] = d
            rep["steps"].append(row)

    if plan.get("parts"):                            # a design of several solids: one Body per part
        doc.removeObject(body.Name)
        for pt in plan["parts"]:
            body = doc.addObject("PartDesign::Body", pt["feature"])
            body.Label = pt["label"]
            origin = {f.Role: f for f in body.Origin.OriginFeatures}
            objs.clear()
            current["part"] = pt["feature"]
            run_steps(pt.get("steps") or [], pt["feature"])
    else:
        run_steps(plan["steps"])
    doc.recompute()
    final = _solid_of(doc)
    rep["freecad"] = _stats(final) if not final.isNull() else None
    exp = load(plan.get("final_brep"))
    if exp is not None and not final.isNull():
        rep["final_dev"] = _dev(final, exp)
    rep["invalid"] = [o.Name for o in doc.Objects if not o.isValid()]
    if not rep["bound"] and doc.getObject("Params") is not None:
        doc.removeObject("Params")                    # a sheet whose cells drive nothing is not written
        rep["sheet"] = "not written: no parameter drives a feature here"
    elif doc.getObject("Params") is not None:
        sh = doc.getObject("Params")
        sh.set("H1", "Drives")
        for i, p in enumerate(plan.get("params") or [], start=2):
            sh.set("H%d" % i, "yes" if p["key"] in rep["bound"] else "no")
        doc.recompute()
        rep["sheet"] = "written: %d of %d parameters drive features" % (len(rep["bound"]), len(plan.get("params") or []))
    rep["lint"] = lint(doc, 1 if plan.get("strict") else max(1, len(plan.get("parts") or [])))
    refused = [r for r in rep["steps"] if r.get("status") in ("frozen", "partial", "failed")]
    rep["saved"] = False
    if plan.get("strict") and (refused or not rep["lint"]["native_only"]):
        rep["strict_failed"] = True                   # nothing is written: the file would not be native
    elif not plan.get("dry"):
        doc.saveAs(out_path)
        rep["file"] = out_path
        rep["saved"] = True
        for state in plan.get("states") or []:        # the same tree at other values, saved next to it
            name = os.path.basename(str(state["file"]).replace("\\", "/"))   # next to the file, never elsewhere
            if not name.lower().endswith(".fcstd") or name in (".", "..", os.path.basename(out_path)):
                raise RuntimeError("a state's file must be a plain .FCStd name next to the export: %r" % state["file"])
            rep.setdefault("states", []).append(save_state(doc, os.path.join(here, name), state["cells"], alias))
            doc = App.openDocument(out_path)
    rep["ok"] = True
    return rep


def save_state(doc, path, cells, alias):
    """Set the Params cells of these parameters, recompute, save as path: what FreeCAD makes of the edit."""
    import FreeCAD as App
    sheet = doc.getObject("Params")
    out = {"file": path, "cells": {}, "missing": []}
    for key, value in cells.items():
        name = alias.get(key)
        cell = sheet.getCellFromAlias(name) if (sheet is not None and name) else None
        if not cell:
            out["missing"].append(key)
            continue
        sheet.set(cell, repr(float(value)))
        out["cells"][key] = float(value)
    doc.recompute()
    doc.saveAs(path)
    out["freecad"] = _stats(_solid_of(doc))
    out["invalid"] = [o.Name for o in doc.Objects if not o.isValid()]
    App.closeDocument(doc.Name)
    return out


def _same_file(a, b):
    try:
        return bool(a) and os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class _Private(object):
    """A document of its own for path: opened here and closed here. When path is already open (the script run as a
    macro in FreeCAD's window, where the export's own document stays open), a copy is opened instead, so a document
    someone else opened is never changed or closed."""

    def __init__(self, path):
        self.path, self.copy, self.doc = path, None, None

    def __enter__(self):
        import FreeCAD as App
        src = self.path
        if any(_same_file(getattr(d, "FileName", ""), self.path) for d in App.listDocuments().values()):
            import shutil
            import tempfile
            fd, self.copy = tempfile.mkstemp(suffix=".FCStd", prefix="form-check-")
            os.close(fd)
            shutil.copyfile(self.path, self.copy)
            src = self.copy
        self.doc = App.openDocument(src)
        return self.doc

    def __exit__(self, *exc):
        import FreeCAD as App
        try:
            if self.doc is not None:
                App.closeDocument(self.doc.Name)
        finally:
            if self.copy:
                try:
                    os.unlink(self.copy)
                except OSError:
                    pass
        return False


def edit(path, cells):
    """Open a saved export, set spreadsheet cells by their alias, recompute: what FreeCAD makes of the edit."""
    with _Private(path) as doc:
        sheet = doc.getObject("Params")
        for name, value in cells.items():
            cell = sheet.getCellFromAlias(name)
            if not cell:
                raise RuntimeError("no cell named " + name)
            sheet.set(cell, repr(float(value)))
        doc.recompute()
        return {"ok": True, "freecad": _stats(_solid_of(doc)),
                "invalid": [o.Name for o in doc.Objects if not o.isValid()]}


def check_file(path, parts=1):
    """Open a saved .FCStd again and say what is wrong with it: missing or empty, no solid, an invalid solid, objects
    FreeCAD marks invalid. [] when it is a file with a valid solid in it."""
    if not os.path.isfile(path):
        return ["%s was not written" % os.path.basename(path)]
    if os.path.getsize(path) == 0:
        return ["%s is empty" % os.path.basename(path)]
    problems = []
    with _Private(path) as doc:
        doc.recompute()
        shape = _solid_of(doc)
        if shape.isNull() or not shape.Solids or shape.Volume <= 1e-9:
            problems.append("%s holds no solid" % os.path.basename(path))
        elif not shape.isValid():
            problems.append("%s holds an invalid solid" % os.path.basename(path))
        bad = [o.Name for o in doc.Objects if not o.isValid()]
        if bad:
            problems.append("%s: FreeCAD marks %s invalid" % (os.path.basename(path), ", ".join(bad[:8])))
    return problems


def verdict(plan, rep, out_path, edit_cells=None):
    """Why this run did not produce what it was asked for: [] when every step built, the file (and every state file)
    is written, opens again with a valid solid, and matches Form Studio's solid when that is next to the script."""
    problems = []
    if not rep.get("ok"):
        return ["FreeCAD could not build the part: %s" % (rep.get("error") or "unknown error")]
    failed = [r.get("feature") or str(r.get("i")) for r in rep.get("steps") or [] if r.get("status") == "failed"]
    if failed:
        problems.append("step(s) failed: %s" % ", ".join(failed))
    if plan.get("dry"):
        return problems
    if not rep.get("saved"):
        problems.append("%s was not written%s" % (os.path.basename(out_path), " (strict: it would not be native "
                        "PartDesign: %s)" % "; ".join((rep.get("lint") or {}).get("problems") or []) if
                        rep.get("strict_failed") else ""))
        return problems
    parts = max(1, len(plan.get("parts") or []))
    problems += check_file(out_path, parts)
    fd = rep.get("final_dev")
    if fd is not None and fd > float(plan.get("final_tol") or 1e-3):
        problems.append("%s is not the design: %.3g%% of the volume differs" % (os.path.basename(out_path), fd * 100))
    want = plan.get("states") or []
    got = rep.get("states") or []
    if len(got) < len(want):
        problems.append("%d of %d state file(s) written" % (len(got), len(want)))
    for st in got:
        problems += check_file(st["file"], parts)
    if edit_cells and not (rep.get("edit") or {}).get("ok"):
        problems.append("the edit could not be applied")
    return problems


def main(plan, edit_cells=None):
    here = os.path.dirname(os.path.abspath(globals().get("__file__") or plan.get("script") or "."))
    if plan.get("here"):
        here = plan["here"]
    out = os.path.join(here, plan["fcstd"]) if not os.path.isabs(plan["fcstd"]) else plan["fcstd"]
    try:
        rep = run(plan, here, out)
        if edit_cells and rep.get("saved"):
            rep["edit"] = edit(out, {rep["aliases"].get(k, k): v for k, v in edit_cells.items()})
    except Exception as e:
        import traceback
        rep = {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "trace": traceback.format_exc()[-1500:]}
    try:
        problems = verdict(plan, rep, out, edit_cells)
    except Exception as e:                          # the check itself failed: that is a failure too
        problems = ["the written file could not be checked: %s: %s" % (type(e).__name__, e)]
    if problems:
        rep["failed"] = problems
    _say(rep)
    if problems:
        fail(problems)
    return rep


def fail(problems):
    """A run that did not produce its file(s) never looks like a success: the reasons on stderr and, from FreeCAD's
    command line, exit status 1 (freecadcmd itself exits 0 after an uncaught error). Inside FreeCAD's window an
    exception instead, so a failed macro never closes FreeCAD."""
    msg = "Form Studio PartDesign export FAILED:\n" + "\n".join("  - " + p for p in problems) + "\n"
    sys.stderr.write(msg)
    sys.stderr.flush()
    try:
        import FreeCAD as App
        gui = bool(getattr(App, "GuiUp", 0))
    except Exception:
        gui = False
    if gui:
        raise RuntimeError(msg)
    raise SystemExit(1)
