"""Re-pick what a hand feature was made on, or change its standard, after it was made (the property card, Wave B).

form/feature_redefine.py changes a hand feature's choices (an end condition, a boolean's operation). This module
changes the geometry it was picked on and the standard a hole was sized from, as edit ops on the feature's one call:

    fillet, chamfer, variable_fillet   edges_at      points near the edges to round (all of them, replacing the old)
    draft, move_face                   faces_at      points on the faces to tilt or move
    hole                               standard, size, fit, nominal, d, style (plain | counterbore | countersink),
                                       face_at (another face, at that point); the sizes come from the standard
                                       (ISO 273, the tap drill table, ISO 286, ISO 4762 / ISO 10642 heads), each
                                       with its source in the parameter's doc
    sweep                              path_at       points on a chain of the part's edges: the new path
    loft                               section_faces {index: point}: section `index` (1-based) becomes the flat face
                                       picked there; index one past the last adds a section
    mirror, split                      plane_at      a point on a flat face: the plane is that face
                                       plane_ref     a datum plane feature's id
                                       plane         XY | XZ | YZ (also from a face or a datum plane)
                                       keep          (split) both | above | below, with the plane in one change

Picks are read on the solid as it stood before the feature (the rollback view of the feature before it), the same
solid the feature receives when it is built, so a picked edge is found again on every rebuild. Every number stays a
parameter; a parameter the new call no longer reads is removed, one it newly reads is added. The ops go through
modelling.preview and modelling.commit like every hand edit: built in the kernel before anything is saved.

Nothing here imports the kernel.
"""
from __future__ import annotations

import ast
import re
import textwrap

from . import featureprog

REPICK = {
    "fillet": ("edges_at",), "chamfer": ("edges_at",), "variable_fillet": ("edges_at",),
    "draft": ("faces_at",), "move_face": ("faces_at",),
    "hole": ("face_at", "standard", "size", "fit", "nominal", "d", "style"),
    "sweep": ("path_at",), "loft": ("section_faces",),
    "mirror": ("plane_at", "plane_ref", "plane"), "split": ("plane_at", "plane_ref", "plane", "keep"),
}
KEYS = {"edges_at", "faces_at", "face_at", "standard", "size", "fit", "nominal", "d", "style", "path_at",
        "section_faces", "plane_at", "plane_ref"}
HOLE_STANDARDS = ("clearance", "tapped", "iso286", "plain")
HOLE_STYLES = ("plain", "counterbore", "countersink")
HANDFEAT = ("fillet", "chamfer", "hole", "pattern", "shell")


def _err(msg, hint="", **kw):
    from . import modelling
    return modelling._err(msg, hint, **kw)


def wants(kind: str, change: dict) -> bool:
    """Whether a change re-picks geometry or changes a standard (this module), not only a choice."""
    ch = set(change or {})
    if ch & KEYS:
        return True
    if kind in ("mirror", "split") and "plane" in ch:     # a datum asked for over a face or a datum plane
        return True
    return False


def _fn(source: str, fid: str):
    tree = ast.parse(featureprog.strip_partial(source))
    c = featureprog._feature_class(tree)
    fn = next((n for n in (c.body if c else []) if isinstance(n, ast.FunctionDef) and n.name == fid), None)
    if fn is None:
        raise _err(f"No feature “{fid}” in this design.")
    return fn


def call_of(source: str, fid: str):
    """(kind, the handfeat / handmore call it returns, its method) or (None, None, method)."""
    fn = _fn(source, fid)
    for r in ast.walk(fn):
        if isinstance(r, ast.Return) and isinstance(r.value, ast.Call):
            f = r.value.func
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                if f.value.id == "handfeat" and f.attr in HANDFEAT:
                    return f.attr, r.value, fn
                if f.value.id == "handmore":
                    return f.attr, r.value, fn
    return None, None, fn


def _lit(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, SyntaxError, TypeError):
        return None


def _py(x) -> str:
    from . import handsketch
    return handsketch._py(x)


def _kw(call, name):
    return next((k.value for k in call.keywords if k.arg == name), None)


def _assign(fn, name):
    for x in ast.walk(fn):
        if isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in x.targets):
            return x
    return None


def _label(fn) -> str:
    for d in fn.decorator_list:
        if isinstance(d, ast.Call) and d.args and isinstance(d.args[0], ast.Constant):
            return str(d.args[0].value)
    return ""


# ---- what a hole was sized from --------------------------------------------------------------------------------------

def hole_spec(call, fn, values: dict, fid: str) -> dict:
    """The hole's standard: its spec= when the call has one, else read from the label Form Studio wrote for it
    ("M3 clearance hole", "M4 tap-drill hole", "Ø8 H7 hole", "Ø5 hole"); a hole whose label was changed by hand
    counts as plain at its diameter."""
    s = _lit(_kw(call, "spec")) if _kw(call, "spec") is not None else None
    style = _lit(_kw(call, "style")) or "plain"
    if isinstance(s, dict) and s.get("standard") in HOLE_STANDARDS:
        out = dict(s)
    else:
        lab = _label(fn)
        m = re.match(r"(M\d+(?:\.\d+)?) clearance hole", lab)
        t = re.match(r"(M\d+(?:\.\d+)?) tap-drill hole", lab)
        i = re.match(r"Ø([\d.]+) ([A-Z]{1,2}\d{1,2}) hole", lab)
        if m:
            out = {"standard": "clearance", "size": m.group(1), "fit": "normal"}
        elif t:
            out = {"standard": "tapped", "size": t.group(1)}
        elif i:
            out = {"standard": "iso286", "nominal": float(i.group(1)), "fit": i.group(2)}
        else:
            out = {"standard": "plain"}
    if out["standard"] == "plain":
        out["d"] = values.get(f"{fid}_d")
    out["style"] = style if style in HOLE_STYLES else "plain"
    return out


def _hole_name(sz: dict, style: str) -> str:
    name = {"clearance": f"{sz.get('size', '')} clearance hole", "tapped": f"{sz.get('size', '')} tap-drill hole",
            "iso286": f"Ø{sz.get('nominal', 0):g} {sz.get('fit', '')} hole",
            "plain": f"Ø{sz['d']:g} hole"}[sz["standard"]]
    return name[0].upper() + name[1:] + ("" if style == "plain" else f", {style}")


def _auto_label(lab: str) -> bool:
    """A label Form Studio wrote (so a new standard may rename it), not one a person gave."""
    return bool(re.fullmatch(r"(M[\d.]+ (clearance|tap-drill)|Ø[\d.]+( [A-Z]{1,2}\d{1,2})?) hole(, (counterbore|countersink))?",
                             lab)) or bool(re.fullmatch(r"Hole \d+", lab))


# ---- options the card shows -------------------------------------------------------------------------------------------

def options(source: str, fid: str, values: dict | None = None) -> dict | None:
    """What a handfeat feature was made with (fillet, chamfer, hole, pattern, shell): its kind, how many edges or
    faces it names, a hole's standard. None for a feature written as code."""
    kind, call, fn = call_of(source, fid)
    if kind not in HANDFEAT:
        return None
    out: dict = {"kind": kind}
    if kind in ("fillet", "chamfer") and len(call.args) > 3:
        qs = _lit(call.args[3])
        out["edges"] = len(qs) if isinstance(qs, list) else None
    if kind == "hole":
        out.update(hole_spec(call, fn, values or {}, fid))
    return out


def extra(source: str, fid: str, kind: str) -> dict:
    """What a handmore feature was picked on, for its card: a loft's sections (each "sketch" or "face"), a sweep's
    path ("edges" or "sketch"), how many faces a draft or moved face names, how many edges a variable fillet does."""
    _k, call, fn = call_of(source, fid)
    out: dict = {}
    if call is None:
        return out
    if kind == "loft":
        a = _assign(fn, "sections")
        secs = _lit(a.value) if a is not None else None
        if isinstance(secs, list):
            out["sections"] = ["face" if isinstance(x, dict) and "face" in x else "sketch" for x in secs]
    elif kind == "sweep":
        a = _assign(fn, "path")
        pth = _lit(a.value) if a is not None else None
        out["path"] = "edges" if isinstance(pth, dict) and "edges" in pth else "sketch"
    elif kind in ("draft", "move_face", "variable_fillet") and len(call.args) > 2:
        qs = _lit(call.args[2])
        out["faces" if kind != "variable_fillet" else "edges"] = len(qs) if isinstance(qs, list) else None
    return out


# ---- picks on the solid before the feature ----------------------------------------------------------------------------

def _pts(x, what) -> list:
    if isinstance(x, (list, tuple)) and x and all(isinstance(t, (int, float)) for t in x):
        x = [x]
    out = []
    for i, t in enumerate(x or [], 1):
        t = t.get("at") if isinstance(t, dict) else t
        try:
            q = [float(v) for v in t]
            assert len(q) == 3
        except (TypeError, ValueError, AssertionError):
            raise _err(f"{what}: pick {i} is not a point.", "Each pick is [x, y, z] in design millimetres.")
        out.append(q)
    if not out:
        raise _err(f"{what}: nothing was picked.", "Pick on the part, then press Done.")
    return out


def before(st, p, c, fid) -> tuple[str, dict, str]:
    """(recipe id, values, kernel key) of the solid as it stood before feature fid: what the feature receives."""
    from . import modelling
    ids = featureprog.feature_ids(c["source"])
    if fid not in ids:
        raise _err(f"No feature “{fid}” in this design.")
    i = ids.index(fid)
    if i == 0:
        raise _err(f"{fid} is the first feature: there is no part before it to pick on.")
    vals = st.rev(p)["values"]
    rid = st._load_design(modelling.upto_source(c["source"], ids[i - 1]), "python")
    return rid, vals, "upto-" + st.geometry_key(p, rid, vals)


def pick(st, p, c, fid, kind, pts, opts=None) -> dict:
    rid, vals, key = before(st, p, c, fid)
    return st._k("model_pick", key=key, recipe_id=rid, values=vals, kind=kind,
                 picks=[{"at": q} for q in pts], opts=opts or {}, p=p)


def _faces(st, p, c, fid, pts, flat) -> list:
    return [pick(st, p, c, fid, "hole" if flat else "shell", [q])["face"]["query"] for q in pts]


# ---- the ops ----------------------------------------------------------------------------------------------------------

def _seg(src, node):
    return ast.get_source_segment(src, node)


def _apply_cuts(src: str, cuts: list) -> str:
    from . import edits
    for node, text in sorted(cuts, key=lambda t: (t[0].lineno, t[0].col_offset), reverse=True):
        src = edits._cut(src, node, text)
    return src


def _method_op(src: str, fid: str) -> dict:
    x, y = featureprog.method_spans(src)[fid]
    return {"op": "replace", "feature": fid, "code": textwrap.dedent("\n".join(src.splitlines()[x - 1:y]))}


def _qlist(qs: list) -> str:
    from . import modelling
    return "[\n            " + ",\n            ".join(modelling._lit(q) for q in qs) + "]"


def _range(declared, key, value, lo, hi) -> dict:
    q = declared.get(key)
    if q is None:
        return {}
    return {"min": round(min(float(q.min), lo, value), 4), "max": round(max(float(q.max), hi, value), 4)}


def ops(st, p: dict, c: dict, fid: str, change: dict, values: dict | None = None) -> tuple[list, str]:
    """(edit ops that re-pick feature fid or change its standard, a sentence of what changed)."""
    from . import handsketch, modelling, modelling_more
    src = c["source"]
    kind, call, fn = call_of(src, fid)
    if not kind:
        raise _err(f"{fid} is written as code, not made by hand.", "Ask your agent to change it, or edit its code.")
    allowed = REPICK.get(kind, ())
    bad = [k for k in change if k not in allowed and not (k in ("keep",) and kind == "split")]
    if bad:
        raise _err(f"{fid} ({kind.replace('_', ' ')}) cannot change {', '.join(sorted(bad))} here.",
                   ("It can change " + ", ".join(allowed) + ".") if allowed else "Its picks are fixed; ask your agent.")
    head = st.rev(p)["values"]
    vals = {**head, **{k: float(v) for k, v in (values or {}).items()}}
    declared = {q.key: q for q in st.recipes[c["rid"]].params} if c.get("rid") in st.recipes else {}
    cuts, pre, post, said = [], [], [], []
    n_args = len(call.args)

    if "edges_at" in change:
        got = pick(st, p, c, fid, "fillet", _pts(change["edges_at"], "The edges"))
        es = got["edges"]
        i = 3 if kind in ("fillet", "chamfer") else 2
        if n_args <= i:
            raise _err(f"{fid}'s call has no edge list to change.", "Ask your agent.")
        cuts.append((call.args[i], _qlist([e["query"] for e in es])))
        if kind == "variable_fillet" and n_args > 5:
            cuts.append((call.args[5], _py([e["ends"][0] for e in es])))
        said.append(f"{len(es)} edge{'s' if len(es) != 1 else ''} picked again")

    if "faces_at" in change:
        qs = _faces(st, p, c, fid, _pts(change["faces_at"], "The faces"), flat=False)
        if n_args <= 2:
            raise _err(f"{fid}'s call has no face list to change.", "Ask your agent.")
        cuts.append((call.args[2], _qlist(qs)))
        said.append(f"{len(qs)} face{'s' if len(qs) != 1 else ''} picked again")

    if kind == "hole" and set(change) & set(REPICK["hole"]):
        cur = hole_spec(call, fn, vals, fid)
        new = {**cur, **{k: change[k] for k in ("standard", "size", "fit", "nominal", "d", "style") if k in change}}
        std, style = new.get("standard") or "plain", new.get("style") or "plain"
        if std not in HOLE_STANDARDS:
            raise _err(f"Unknown hole standard “{std}”.", "clearance, tapped, iso286 or plain.")
        if style not in HOLE_STYLES:
            raise _err(f"Unknown hole style “{style}”.", "plain, counterbore or countersink.")
        if std != cur["standard"]:                     # a fit belongs to its standard: close/normal/loose or H7
            if std == "clearance" and new.get("fit") not in ("close", "normal", "loose"):
                new["fit"] = "normal"
            if std == "iso286":
                if not re.fullmatch(r"[A-Z]{1,2}\d{1,2}", str(new.get("fit") or "")):
                    new["fit"] = "H7"
                new.setdefault("nominal", round(float(vals.get(f"{fid}_d") or 0), 1) or None)
                if new.get("nominal") is None:
                    new["nominal"] = round(float(vals.get(f"{fid}_d") or 5), 1)
            if std == "plain" and "d" not in change:
                new["d"] = vals.get(f"{fid}_d")
        if std in ("clearance", "tapped") and not new.get("size"):
            new["size"] = "M3"
        at = _pts(change["face_at"], "The face")[0] if change.get("face_at") else _lit(call.args[3])
        opts = {k: new[k] for k in ("standard", "size", "fit", "nominal", "d") if new.get(k) is not None}
        opts["style"] = style
        got = pick(st, p, c, fid, "hole", [at], opts)
        sz, face = got["size"], got["face"]
        d = float(sz["d"])
        prov = "specified" if sz["standard"] != "plain" else "assumed"
        pre.append({"op": "set_param", "param": f"{fid}_d", "value": d, "doc": sz["source"],
                    **_range(declared, f"{fid}_d", d, max(0.3, d * 0.5), d * 2)})
        kw = ""
        want_heads = {}
        if style != "plain":
            want_heads[f"{fid}_head_d"] = (f"{style} Ø", float(sz["head_d"]), d, float(sz["head_d"]) * 2, 0.01)
            kw += f", style={modelling._q(style)}, head_d=v[{modelling._q(fid + '_head_d')}]"
            if style == "counterbore":
                hd = float(sz["head_depth"])
                want_heads[f"{fid}_head_depth"] = ("counterbore depth", hd, 0.1, max(1.0, hd * 3), 0.1)
                kw += f", head_depth=v[{modelling._q(fid + '_head_depth')}]"
        lab0 = _label(fn)
        for key, (what, v0, lo, hi, step) in want_heads.items():
            if key in declared:
                pre.append({"op": "set_param", "param": key, "value": v0, "doc": sz.get("head_source", ""),
                            **_range(declared, key, v0, lo, hi)})
            else:
                pre.append({"op": "insert", "param": modelling._param(key, f"{lab0 or fid} {what}", v0, lo, hi, fid,
                                                                       sz.get("head_source", ""), step=step, prov=prov)})
        for key in (f"{fid}_head_d", f"{fid}_head_depth"):
            if key in declared and key not in want_heads:
                post.append({"op": "delete", "param": key})
        spec = modelling.hole_spec(sz, {**opts})
        at_lit = [round(float(x), 4) for x in (face.get("at") or at)]
        new_call = (f"{_seg(src, call.func)}(body, self._form_trail, {modelling._lit(face['query'])},\n            "
                    f"{modelling._lit(at_lit)}, {_seg(src, call.args[4])}, {_seg(src, call.args[5])}{kw}, "
                    f"what={modelling._q(fid)},\n            spec={modelling._lit(spec)})")
        cuts.append((call, new_call))
        name = _hole_name(sz, style)
        if _auto_label(lab0) and name != lab0:
            post.append({"op": "rename", "feature": fid, "label": name})
        said.append(f"{name}, Ø{d:g} mm ({sz['source']})")

    if "path_at" in change:
        got = pick(st, p, c, fid, "fillet", _pts(change["path_at"], "The path"))
        a = _assign(fn, "path")
        if a is None:
            raise _err(f"{fid} has no path written in it to change.", "Ask your agent.")
        old = _lit(a.value)
        cuts.append((a.value, _py({"edges": [e["query"] for e in got["edges"]]})))
        if not (isinstance(old, dict) and "edges" in old):
            post += [{"op": "delete", "param": k} for k in sorted(declared) if k.startswith(fid + "_path_")]
        said.append(f"the path along {len(got['edges'])} picked edge{'s' if len(got['edges']) != 1 else ''}")

    if "section_faces" in change:
        a = _assign(fn, "sections")
        secs = _lit(a.value) if a is not None else None
        if not isinstance(secs, list):
            raise _err(f"{fid} has no sections written in it to change.", "Ask your agent.")
        sf = change["section_faces"] or {}
        if not isinstance(sf, dict) or not sf:
            raise _err("section_faces is {section number: [x, y, z]}.", "Section 1 is the first.")
        for k in sorted(sf, key=lambda t: int(t)):
            i = int(k)
            if not 1 <= i <= len(secs) + 1:
                raise _err(f"There is no section {i}; this loft has {len(secs)}.", f"1 to {len(secs) + 1} (one more adds a section).")
            q = _faces(st, p, c, fid, _pts(sf[k], f"Section {i}"), flat=True)[0]
            if i == len(secs) + 1:
                secs.append({"face": q})
                said.append(f"section {i} added on a picked face")
                continue
            old = secs[i - 1]
            if isinstance(old, dict) and "face" not in old:
                for prm in handsketch.params(old, f"{fid}_s{i}"):
                    if prm["key"] in declared:
                        post.append({"op": "delete", "param": prm["key"]})
            secs[i - 1] = {"face": q}
            said.append(f"section {i} on a picked face")
        body = ",\n        ".join(_py(s) if "face" in s else handsketch.literal(s, "        ") for s in secs)
        cuts.append((a.value, f"[\n        {body}]"))

    if kind in ("mirror", "split") and ({"plane_at", "plane_ref", "plane"} & set(change)):
        if change.get("plane_at"):
            pl = {"face": _faces(st, p, c, fid, _pts(change["plane_at"], "The plane"), flat=True)[0]}
            said.append("the plane on a picked face")
        elif change.get("plane_ref"):
            pl = modelling_more.plane_opt(st, p, c, str(change["plane_ref"]))
            said.append(f"the plane {change['plane_ref']}")
        else:
            v = str(change["plane"]).upper()
            if v not in ("XY", "XZ", "YZ"):
                raise _err(f"Unknown plane “{change['plane']}”.", "XY, XZ or YZ, a face (plane_at) or a datum plane (plane_ref).")
            old = _lit(call.args[2]) or {}
            pl = {"datum": v, "offset": float(old.get("offset") or 0) if isinstance(old, dict) and "datum" in old else 0.0}
            said.append(f"plane {v}")
        cuts.append((call.args[2], _py(pl)))
    if kind == "split" and "keep" in change:
        v = change["keep"]
        if v not in ("both", "above", "below"):
            raise _err(f"Unknown keep “{v}”.", "both, above or below.")
        if n_args <= 4:
            raise _err(f"{fid}'s call has no keep to change.", "Ask your agent.")
        if v == "both" and _lit(call.args[4]) != "both":
            pre += modelling_more._solids_ops(st, p, c, 1)
        cuts.append((call.args[4], modelling._q(v)))
        said.append(f"keep {v}")

    if not cuts:
        raise _err("Nothing to change.", "Pick again, or choose another standard.")
    new_src = _apply_cuts(src, cuts)
    out = pre + [_method_op(new_src, fid)] + post
    for k, v in (values or {}).items():
        if k in declared and not any(isinstance(x, dict) and x.get("param") == k for x in out):
            out.append({"op": "set_param", "param": k, "value": float(v)})
    return out, f"Changed {fid.replace('_', ' ').capitalize()}: " + ", ".join(said)
