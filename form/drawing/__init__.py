"""Engineering drawings, GD&T and PMI from the B-rep (wave F).

    from form import drawing
    out = drawing.build(st, p, sheet="A3", projection="first")   # PDF, SVG, DXF, PNG, the sheet scene, a report
    drawing.export_pmi(st, p)                                     # STEP AP242 with semantic PMI, read back
    drawing.set_spec(st, pid, {"datums": [...], "gdt": [...], "fits": [...], "surface": [...]})
    drawing.set_dimension(st, p, "dim_lin_z_0_1", 8.0)            # a dimension is its parameter: edit it

What a drawing says and where it comes from:

- Views: OCCT hidden-line removal on the solid (form/drawing/views.py), first or third angle (ISO 5456-2), a full
  section through the bores when the part has any, an isometric; the largest ISO 5455 scale that fits the sheet.
- Dimensions: sizes measured on the B-rep; each size parameter of the design is bound to the size it equals (proved
  by building the design again with the parameter nudged, when the drawing may), so the drawing reports "N of N size
  parameters dimensioned, 0 twice", lists the ones it cannot show and what they drive, and editing a dimension
  commits a new value for its parameter. Placement is the layout algorithm in form/drawing/sheet.py.
- Tolerances: fits by ISO 286 classes the design or the person states (limits computed: form/iso286.py), the
  rest by the general tolerance in the title block (ISO 2768, a default the report says was not stated).
- GD&T, datums, surface texture: only what the design (a `drawing(v)` method returning a spec) or the person
  (`set_spec`) declares, checked against ISO 1101 / ISO 5459 / ISO 21920-1.
- The spec's face selectors: {"face": i}, {"feature": id, "normal": [x, y, z]}, {"feature": id, "cylinder": True,
  "d": mm}, {"param": key} (the faces of the size bound to that parameter).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

VERSION = 5          # what a drawing is made of (layout rules included); part of its cache key
SPEC_FILE = "drawing.json"

# what a drawing spec may say: lists of declarations, and single choices. Every other key is refused by name.
SPEC_LISTS = ("datums", "gdt", "fits", "surface", "notes", "tolerances")
SPEC_SCALARS = ("general", "geometric", "holes", "sheet", "projection", "section", "placement", "scale", "units",
                "standard")
SPEC_KEYS = SPEC_LISTS + SPEC_SCALARS
ITEM_KEYS = {"datums": ("letter", "at", "id"), "fits": ("class", "at", "id"),
             "gdt": ("type", "value", "datums", "diameter", "modifier", "at", "id"),
             "surface": ("ra", "process", "lay", "at", "id"), "tolerances": ("param", "dim", "tol", "id")}
ASSEMBLY_SPEC_KEYS = ("sheet", "projection")
# a face selector ("at") as resolve() reads it
SELECTOR_KEYS = ("feature", "normal", "cylinder", "d", "param", "face", "largest")
# the single choices of a spec (validate_spec holds the same values); scale and the sheet sizes are checked there
SPEC_CHOICES = {"general": ("f", "m", "c", "v"), "geometric": ("H", "K", "L"), "holes": ("baseline", "chain"),
                "units": ("mm", "inch"), "standard": ("iso", "asme")}


def _item_key(kind: str, item):
    """What makes two declarations the same one, so a correction replaces the first instead of adding a second:
    a datum by its letter, the rest by their id or the face they are on (and a frame by its characteristic)."""
    if not isinstance(item, dict):
        return (kind, json.dumps(item, sort_keys=True, default=str))
    if kind == "datums":
        return (kind, item.get("letter"))
    if item.get("id"):
        return (kind, "id", item["id"])
    at = json.dumps(item.get("at") if kind != "tolerances" else [item.get("param"), item.get("dim")], sort_keys=True,
                    default=str)
    return (kind, item.get("type") if kind == "gdt" else "", at)


def _upsert(kind: str, base: list, new: list) -> list:
    """base with each of new added, a declaration of the same thing (_item_key) replacing the earlier one in place."""
    out = list(base)
    for it in new:
        k = _item_key(kind, it)
        i = next((j for j, x in enumerate(out) if _item_key(kind, x) == k), None)
        if i is None:
            out.append(it)
        else:
            out[i] = it
    return out


class DrawingError(ValueError):
    def __init__(self, message, hint=""):
        super().__init__(message)
        self.hint = hint


# ── the spec: what the design and the person declare ───────────────────────

def stored_spec(st, pid: str) -> dict:
    f = st.dir(pid) / SPEC_FILE
    if f.is_file():
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def design_spec(recipe, values: dict) -> dict:
    fn = getattr(recipe, "drawing", None)
    if not callable(fn):
        return {}
    try:
        out = fn(recipe.validate(values))
    except Exception as e:  # noqa: BLE001  (a design's drawing() that raises declares nothing; the report says so)
        return {"_error": f"drawing() raised {type(e).__name__}: {e}"}
    return out if isinstance(out, dict) else {}


def merged_spec(st, p: dict, n: int | None = None) -> dict:
    r = st.rev(p, n)
    d = design_spec(st.recipe(p, r["n"]), r["values"])
    s = stored_spec(st, p["id"])
    out = {"from_design": bool(d), "from_person": bool(s)}
    for k in SPEC_LISTS:                     # what the person states replaces the design's declaration of the same
        out[k] = _upsert(k, list(d.get(k) or []), list(s.get(k) or []))
    for k in SPEC_SCALARS:
        out[k] = s.get(k, d.get(k))
    if d.get("_error"):
        out["design_error"] = d["_error"]
    return out


def validate_spec(spec: dict) -> list[str]:
    from . import gdt as G
    from . import standards as STD
    from .. import iso286
    out = []
    for k, items in spec.items():
        if k in ITEM_KEYS:
            for i, it in enumerate(items or []):
                if not isinstance(it, dict):
                    out.append(f"{k}[{i}] must be an object")
                    continue
                bad = [x for x in it if x not in ITEM_KEYS[k]]
                if bad:
                    out.append(f"{k}[{i}]: unknown key{'s' if len(bad) > 1 else ''} {', '.join(map(repr, bad))} "
                               f"(accepted: {', '.join(ITEM_KEYS[k])})")
    for i, t in enumerate(spec.get("tolerances") or []):
        if not isinstance(t, dict):
            continue
        if bool(t.get("param")) == bool(t.get("dim")):
            out.append(f"tolerances[{i}]: name the size by param (a parameter key) or dim (a dimension id), one of them")
        tv = t.get("tol")
        ok = (isinstance(tv, (int, float)) and not isinstance(tv, bool) and tv > 0) or (
            isinstance(tv, (list, tuple)) and len(tv) == 2 and all(isinstance(x, (int, float)) for x in tv)
            and float(tv[0]) < float(tv[1]))
        if not ok:
            out.append(f"tolerances[{i}]: tol is ±t (a number > 0, mm) or [lower, upper] in mm (got {tv!r})")
    if spec.get("scale") is not None:
        try:
            a, b = (int(x) for x in str(spec["scale"]).split(":"))
            if (a, b) not in STD.SCALES:
                raise ValueError
        except ValueError:
            out.append(f"scale {spec['scale']!r} is not an ISO 5455 scale; use one of "
                       + ", ".join(STD.scale_text(x) for x in STD.SCALES))
    for k in ("geometric", "units", "standard"):
        if spec.get(k) not in (None, *SPEC_CHOICES[k]):
            out.append(f"{k} must be {' or '.join(SPEC_CHOICES[k])}" + (" (ISO 2768-2)" if k == "geometric" else ""))
    if spec.get("sheet") is not None and spec["sheet"] not in STD.SHEETS:
        out.append(f"sheet must be one of {', '.join(STD.SHEETS)}")
    if spec.get("projection") is not None and spec["projection"] not in STD.PROJECTIONS:
        out.append("projection must be first or third")
    for g in spec.get("gdt") or []:
        out += [f"gdt {g.get('type')}: {x}" for x in G.validate(g)]
        if "at" not in g:
            out.append(f"gdt {g.get('type')}: say which face it is on (at)")
    letters = [d.get("letter") for d in spec.get("datums") or []]
    for d in spec.get("datums") or []:
        if d.get("letter") not in G.LETTERS:
            out.append(f"datum {d.get('letter')!r} is not a datum letter (A-Z without I, O, Q)")
    if len(set(letters)) != len(letters):
        out.append("a datum letter is declared twice")
    for g in spec.get("gdt") or []:
        for dl in g.get("datums") or []:
            if str(dl).rstrip("MLP") not in letters:
                out.append(f"gdt {g.get('type')} refers to datum {dl}, which is not declared")
    for f in spec.get("fits") or []:
        try:
            iso286.parse_class(f.get("class", ""))
        except iso286.FitError as e:
            out.append(str(e))
    for s in spec.get("surface") or []:
        out += [f"surface: {x}" for x in G.surface_problems(s)]
    if spec.get("general") and spec["general"] not in SPEC_CHOICES["general"]:
        out.append("general tolerance class must be f, m, c or v (ISO 2768-1)")
    if spec.get("holes") and spec["holes"] not in SPEC_CHOICES["holes"]:
        out.append("holes must be baseline or chain (ISO 129-1)")
    return out


def set_spec(st, pid: str, spec: dict, replace: bool = False) -> dict:
    """Store what the person declares for the drawing (datums, GD&T, fits, surface, notes, general tolerance)."""
    import difflib
    with st.lock(pid):
        cur = {} if replace else stored_spec(st, pid)
        for k, v in (spec or {}).items():
            if k in SPEC_LISTS:
                # a declaration of the same thing (a datum letter, a frame's characteristic on the same face, a fit
                # or a surface on the same face, or the same id) replaces the earlier one: a corrected flatness
                # leaves one frame, not both
                cur[k] = _upsert(k, [] if replace else list(cur.get(k) or []), list(v or []))
            elif k in SPEC_SCALARS:
                cur[k] = v
            else:
                near = difflib.get_close_matches(str(k), SPEC_KEYS, n=1, cutoff=0.5)
                raise DrawingError(f"unknown drawing spec key {k!r}" + (f" (did you mean {near[0]!r}?)" if near else "")
                                   + "; nothing was stored.", "Accepted keys: " + ", ".join(SPEC_KEYS) + ".")
        problems = validate_spec(cur)
        if problems:
            raise DrawingError("The drawing spec cannot be used: " + "; ".join(problems))
        (st.dir(pid) / SPEC_FILE).write_text(json.dumps(cur, indent=1), encoding="utf-8")
    return cur


# ── resolving face selectors on the measured B-rep ─────────────────────────

def resolve(sel: dict, m: dict, binding: dict | None = None, cands=None) -> list[dict]:
    """Faces a selector names, each with the geometry an annotation needs."""
    import numpy as np
    from . import views as V
    out = []
    if not isinstance(sel, dict):
        raise DrawingError(f"a face selector is a dict, got {sel!r}")
    if "param" in sel:
        row = (binding or {}).get(sel["param"])
        if not row or not row.get("candidate"):
            raise DrawingError(f"parameter {sel['param']!r} is not bound to a size on the drawing")
        c = next(c for c in cands if c["id"] == row["candidate"])
        faces = c.get("faces") or []
        return [g for i in faces for g in resolve({"face": i}, m)]
    if "face" in sel:
        i = int(sel["face"])
        for pl in m["planes"]:
            if pl["face"] == i:
                return [{"face": i, "type": "plane", "normal": list(V.AXES[pl["axis"]] * pl["sense"]), "box": pl["box"],
                         "feature": pl["feature"]}]
        for c in m["cylinders"]:
            if c["face"] == i and c["axis"]:
                return [{"face": i, "type": "cylinder", "axis": c["axis"], "at": c["at"], "along": c["along"],
                         "r": c["r"], "feature": c["feature"]}]
        raise DrawingError(f"face {i} is not an axis-aligned plane or cylinder of the part, so it cannot be annotated")
    feat = sel.get("feature")
    if sel.get("cylinder"):
        cs = [c for c in m["cylinders"] if c["axis"] and c["full"] and (feat is None or c["feature"] == feat)]
        if sel.get("d") is not None:
            cs = [c for c in cs if abs(2 * c["r"] - float(sel["d"])) < 1e-3]
        else:
            big = max((c["r"] for c in cs), default=None)
            cs = [c for c in cs if c["r"] == big]
        for c in cs:
            out += resolve({"face": c["face"]}, m)
    elif sel.get("normal") is not None:
        n = np.asarray(sel["normal"], float)
        n /= np.linalg.norm(n)
        ps = [pl for pl in m["planes"] if (feat is None or pl["feature"] == feat)
              and float(V.AXES[pl["axis"]] @ n) * pl["sense"] > 0.999]
        if sel.get("largest", True) and ps:
            ps = [max(ps, key=lambda q: q["area"])]
        for pl in ps:
            out += resolve({"face": pl["face"]}, m)
    if not out:
        raise DrawingError(f"no face matches {sel}", "Name a feature and a normal, a cylinder (d=...), or a face index.")
    return out


# ── the drawing from what the kernel measured ──────────────────────────────

def make(raw: dict, params: list, values: dict, spec: dict, title: dict, sheet: str = "A3", projection: str = "first",
         theme: str = "night", threads: dict | None = None) -> dict:
    """Compose the sheet and its report from the kernel's views and measurements (pure Python). threads: {feature
    id: {"size": "M3", "pitch", "depth"}} for tapped holes, so their diameter is written as the thread."""
    from . import dims as D
    from .. import iso286
    from . import sheet as SH
    from . import standards as STD
    m = raw["measure"]
    cands = D.candidates(m)
    rows = D.bind(params, values, cands, raw.get("perturbed"))
    binding = {r["param"]: r for r in rows}
    plan = D.choose(cands, rows, spec.get("holes") or "baseline")
    stated = bool(spec.get("general"))
    gen = spec.get("general") or "m"
    geo = spec.get("geometric") or "K"
    units = spec.get("units") or "mm"
    problems = validate_spec(spec)
    if problems:
        raise DrawingError("The drawing spec cannot be used: " + "; ".join(problems))
    fits_by_dim, fits_report = {}, []
    for f in spec.get("fits") or []:
        faces = {g["face"] for g in resolve(f["at"], m, binding, cands)}
        c = next((c for c in cands if c["kind"] in ("diameter", "linear", "radius") and faces & set(c.get("faces") or [])
                  and c["kind"] == "diameter"), None) or next((c for c in cands if faces & set(c.get("faces") or [])), None)
        if c is None:
            raise DrawingError(f"fit {f['class']}: no dimensioned size on those faces")
        lim = iso286.limits(f["class"], c["value"])
        fits_by_dim[c["id"]] = lim
        fits_report.append({"class": lim["class"], "nominal": c["value"], "min": lim["min"], "max": lim["max"],
                            "upper_um": lim["upper_um"], "lower_um": lim["lower_um"], "how": lim["how"],
                            "candidate": c["id"], "source": lim["source"]})
        if not any(p["id"] == c["id"] for p in plan):
            plan.append({**c, "param": None, "binding": "model"})
    given_tol, tol_report = {}, []
    for t in spec.get("tolerances") or []:
        cid = (binding.get(t["param"]) or {}).get("candidate") if t.get("param") else str(t["dim"]).removeprefix("dim_")
        c = next((c for c in cands if c["id"] == cid), None) if cid else None
        if c is None:
            raise DrawingError(f"tolerance on {t.get('param') or t.get('dim')}: no size on the drawing is "
                               + ("bound to that parameter" if t.get("param") else "that dimension"),
                               "Use a param the report binds, or a dimension id from the report.")
        tv = t["tol"]
        lo, hi = (-abs(float(tv)), abs(float(tv))) if isinstance(tv, (int, float)) else (float(tv[0]), float(tv[1]))
        given_tol[c["id"]] = (lo, hi)
        tol_report.append({"candidate": c["id"], "param": t.get("param"), "lower": lo, "upper": hi})
        if not any(q["id"] == c["id"] for q in plan):
            plan.append({**c, "param": None, "binding": "model"})
    for q in plan:
        if q["id"] in given_tol and q["id"] not in fits_by_dim:
            q["_tol"] = given_tol[q["id"]]
        q["_units"] = units
        if q.get("kind") == "diameter" and q.get("inner") and threads:
            th = [threads.get(f) for f in q.get("features") or []]
            if th and all(th) and len({x["size"] for x in th}) == 1 and all(
                    abs(float(x.get("drill") or q["value"]) - q["value"]) < 0.02 for x in th):
                depths = {x.get("depth") or 0 for x in th}
                q["_thread"] = {**th[0], "depth": depths.pop() if len(depths) == 1 else None}
    ann = {"fits_by_dim": fits_by_dim, "datum": [], "gdt": [], "surface": []}
    for d in spec.get("datums") or []:
        geo_f = resolve(d["at"], m, binding, cands)
        ann["datum"].append({"letter": d["letter"], "faces": [g["face"] for g in geo_f], "_faces_geo": geo_f})
    for i, g in enumerate(spec.get("gdt") or []):
        geo_f = resolve(g["at"], m, binding, cands)
        ann["gdt"].append({**{k: v for k, v in g.items() if k != "at"}, "id": g.get("id") or f"g{i + 1}",
                           "faces": [x["face"] for x in geo_f], "_faces_geo": geo_f})
    for i, s in enumerate(spec.get("surface") or []):
        geo_f = resolve(s["at"], m, binding, cands)
        ann["surface"].append({**{k: v for k, v in s.items() if k != "at"}, "id": s.get("id") or f"s{i + 1}",
                               "faces": [x["face"] for x in geo_f], "_faces_geo": geo_f})
    # a position frame's feature is located by basic (boxed) dimensions from its datums, not by a toleranced one
    basic_report = D.basic_locations(plan, cands, ann["gdt"], ann["datum"], m["planes"])
    for q in plan:
        if q.get("basic"):
            q["_units"] = units
            q.pop("_tol", None)
    if any(q.get("basic") for q in plan):
        ann["notes_basic"] = True
    # the general tolerance is written only when it is stated: an unstated class is not a requirement of the part
    notes = ([f"General tolerances ISO 2768-{gen}{geo}"] if stated else []) \
        + (["Dimensioning and tolerancing per ASME Y14.5-2018"] if spec.get("standard") == "asme" else []) \
        + (["Dimensions in inches"] if units == "inch" else []) + [str(n) for n in spec.get("notes") or []]
    if any(q.get("basic") for q in plan):
        notes.append("Boxed dimensions are theoretically exact (ISO 1101): the frames tolerate them")
    notes = dedupe_notes(notes)
    ann["notes"] = notes
    title = {**title, "tolerance": STD.tolerance_note(gen, geo) if stated else ""}
    if not title.get("material"):
        import re as _re
        mt = next((_re.match(r"\s*material\s*[:=]\s*(.+)", n, _re.I) for n in notes if _re.match(r"\s*material\s*[:=]", n, _re.I)), None)
        val = mt.group(1).strip().rstrip(".") if mt else ""
        if mt and not _re.fullmatch(r"(to be (specified|decided|confirmed)|tbd|tbc|n/?a|unknown|none|-+)", val, _re.I):
            title["material"] = val[:48]
            title.setdefault("mass_evidence", "material from the drawing's note; no density chosen, so no mass")
    places = SH.decimals_for(gen)                 # the drawing's precision rule: sizes written to 0.01 mm (2768-f/m)
    for d in plan:
        d["_decimals"] = places
    # a section is never named with a datum's letter (ISO 5459 and 128-3 share the alphabet on one sheet)
    letters = {d["letter"] for d in ann["datum"]}
    if any(x.get("id") in letters for x in raw.get("sections") or []):
        from . import gdt as G
        taken = set(letters) | {x.get("id") for x in raw["sections"]}
        secs = []
        for x in raw["sections"]:
            if x.get("id") in letters:
                new = next(c for c in G.LETTERS if c not in taken)
                taken.add(new)
                x = {**x, "id": new}
            secs.append(x)
        raw = {**raw, "sections": secs}
    fixed = tuple(int(x) for x in str(spec["scale"]).split(":")) if spec.get("scale") else None
    try:
        sc = SH.compose(raw, plan, ann, title, sheet, projection, theme, cands=cands, scale=fixed)
    except ValueError as e:
        raise DrawingError(str(e), "Give a smaller scale, a larger sheet, or leave scale out.") from None
    sc["title"] = title.get("title", "Drawing")
    comp = D.completeness(rows)
    placed = [g["meta"] for g in _groups(sc, "dimension")]
    dims_report = []
    for g in _groups(sc, "dimension"):
        mt = g["meta"]
        dims_report.append({"id": g["id"], "text": mt["text"], "value": mt["value"], "kind": mt["kind"], "view": mt["view"],
                            "param": mt["param"], "binding": mt["binding"], "feature": mt["feature"],
                            "tolerance": _tol_of(mt, gen, stated, given_tol.get(g["id"][4:])),
                            "decimals": 3 if mt.get("fit") else places,
                            **({"thread": mt["thread"]} if mt.get("thread") else {})})
        # "value" is the size measured on the B-rep, "text" what the sheet writes (rounded to "decimals")
    report = {"completeness": comp, "bindings": rows, "dimensions": dims_report, "fits": fits_report,
              "overlaps": SH.overlaps(sc), "unplaced": sc["unplaced"], "scale": sc["scale"], "sheet": sheet,
              "projection": projection, "general_tolerance": {"class": f"{gen}{geo}" if stated else None,
                                                              "stated": stated, "standard": "ISO 2768-1/-2",
                                                              **({} if stated else {"note": "not stated: no general "
                                                                  "tolerance is written on the sheet or in PMI"})},
              "units": units, "standard": spec.get("standard") or "iso", "tolerances": tol_report,
              "scale_stated": bool(fixed),
              "annotations": {"datums": len(ann["datum"]), "gdt": len(ann["gdt"]), "surface": len(ann["surface"])},
              "fits_sheet": sc["fits_sheet"], "placed": len(placed), "dropped": sc["dropped"],
              "basic": basic_report}
    return {"sheet": sc, "report": report, "annotations": ann, "plan": plan, "cands": cands}


def dedupe_notes(notes: list) -> list:
    """The notes with repeats dropped: a note whose words are all in an earlier one ("Unless stated, Ra 3.2" after
    "Surface finish Ra 3.2 unless stated") says nothing new."""
    import re as _re
    stop = {"the", "a", "an", "of", "to", "and", "all", "is", "are", "on", "in", "per", "surface", "finish"}
    out, seen = [], []
    for n in notes:
        w = {t for t in _re.findall(r"[a-z0-9.]+", n.lower()) if t not in stop}
        if len(w) >= 2 and any(w <= s or s <= w for s in seen if len(s) >= 2):
            if any(s < w for s in seen):                 # the new one says more: it replaces the shorter one
                k = next(i for i, s in enumerate(seen) if s < w)
                out[k], seen[k] = n, w
            continue
        out.append(n)
        seen.append(w)
    return out


def _tol_of(meta: dict, gen: str, stated: bool = True, given=None) -> dict:
    from . import standards as STD
    if meta.get("basic"):
        return {"kind": "basic", "why": "theoretically exact: the feature control frame tolerates it"}
    if meta.get("fit"):
        f = meta["fit"]
        return {"kind": "fit", "class": f["class"], "upper": f["upper_um"] / 1000, "lower": f["lower_um"] / 1000}
    if given:
        return {"kind": "given", "upper": given[1], "lower": given[0]}
    if not stated:
        return {"kind": "none", "why": "no general tolerance stated (spec general=f|m|c|v states one)"}
    try:
        if meta["kind"] == "radius":
            t = STD.general_break(meta["value"], gen)
        else:
            t = STD.general_linear(meta["value"], gen)
        return {"kind": "general", "class": gen, "upper": t, "lower": -t}
    except STD.StandardError as e:
        return {"kind": "none", "why": str(e)}


def _groups(sc, role):
    from . import scene as S
    return S.groups(sc, role)


def pmi_annotations(made: dict) -> list:
    """The drawing's semantic content as PMI: every dimension with its tolerance on its faces, the datums and the
    geometric tolerances."""
    out = []
    by = {c["id"]: c for c in made["cands"]}
    for d in made["report"]["dimensions"]:
        cid = d["id"][4:]
        c = by.get(cid)
        if c is None or not c.get("faces"):
            continue
        tol = d["tolerance"]
        row = {"kind": "dimension", "id": d["id"], "value": c["value"]}
        if c["kind"] == "diameter":
            row.update(type="diameter", faces=list(c["faces"]))
        elif c["kind"] == "radius":
            row.update(type="radius", faces=list(c["faces"]))
        elif c["kind"] == "linear" and c.get("planes"):
            a, b = c["planes"]
            row.update(type="linear", faces=[a["face"]], faces2=[b["face"]])
        else:
            continue
        if tol.get("kind") in ("fit", "general", "given"):
            row.update(upper=round(tol["upper"], 6), lower=round(tol["lower"], 6))
        if tol.get("kind") == "fit":
            row["fit"] = tol["class"]
        out.append(row)
    for a in made["annotations"]["datum"]:
        out.append({"kind": "datum", "letter": a["letter"], "faces": a["faces"]})
    for a in made["annotations"]["gdt"]:
        out.append({"kind": "gdt", **{k: v for k, v in a.items() if not k.startswith("_")}})
    return out


def pmi_omitted(made: dict) -> list:
    """The drawing's dimensions that PMI does not carry, each with why: an overall extent (it has no faces of its
    own to attach to) and a hole pitch (between axes, not faces), and a thread written only as its drill."""
    by = {c["id"]: c for c in made["cands"]}
    out = []
    for d in made["report"]["dimensions"]:
        c = by.get(d["id"][4:])
        if c is None:
            why = "not a measured size"
        elif not c.get("faces"):
            why = "an overall extent: no face of its own to attach PMI to"
        elif c["kind"] == "pitch":
            why = "a pitch between hole axes: AP242 PMI here attaches to faces, not axes"
        elif c["kind"] == "linear" and not c.get("planes"):
            why = "a location with no pair of planes to attach to"
        elif c["kind"] not in ("diameter", "radius", "linear"):
            why = f"a {c['kind']} size has no PMI type here"
        else:
            if d.get("thread"):
                out.append({"id": d["id"], "text": d["text"], "why": "the thread travels as its drill diameter only"})
            continue
        out.append({"id": d["id"], "text": d["text"], "why": why})
    return out


# ── studio glue ────────────────────────────────────────────────────────────

def _params(recipe) -> list:
    return [p.public() if hasattr(p, "public") else dict(p) for p in recipe.params]


def _title(st, p, r, volume) -> dict:
    gk = st.keys(p, r["n"])["geometry"]
    rel = _release_of(st, p, r["n"])
    return {"title": p["name"], "number": p["id"], "revision": f"r{r['n']:02d}",
            "date": time.strftime("%Y-%m-%d", time.localtime(r.get("ts") or time.time())), "sheet": "1/1",
            "type": "Detail drawing", "creator": "", "owner": "", "approved": rel.get("approved", ""),
            **material_and_mass(st, p, r["n"]),
            "release": rel.get("hash") or f"unreleased · {gk[:12]}", "language": "en", "_geometry": gk,
            "_volume_mm3": volume}


def material_and_mass(st, p: dict, n: int) -> dict:
    """The title block's Material and Mass, from wave C's mass properties on the B-rep (form/massprops.py) and the
    sourced materials library (form/material_library.py): {"material", "mass", "mass_evidence"}. A part with no
    material chosen leaves both fields empty (never a default), and mass_evidence says why."""
    from .. import massprops
    try:
        res = massprops.compute(st, p, rev=n)
    except Exception as e:  # noqa: BLE001  (a title block never fails a drawing; it says what it could not fill)
        return {"material": "", "mass": "", "mass_evidence": f"not computed: {e}"}
    mats = {}
    for x in res.get("parts") or []:
        if x.get("material"):
            mats.setdefault(x["material"]["id"], x["material"])
    t = res.get("total")
    if not t:
        names = ", ".join(m["label"] for m in mats.values())
        return {"material": names if len(mats) == 1 else "", "mass": "",
                "mass_evidence": " ".join(res.get("notes") or []) or "no material chosen"}
    if len(mats) == 1:
        m = next(iter(mats.values()))
        material = m["label"]
        ev = (f"computed: B-rep volume × {m['density_kg_m3']:g} kg/m³ (density: {m['density_source']}, "
              f"{m['density_evidence']}; material {m['why']})")
    else:
        material = "see parts list"
        ev = "computed: B-rep volume × density, per part: " + "; ".join(
            f"{x['label']} {x['mass_g']:.4g} g ({x['material']['label']}, {x['material']['density_kg_m3']:g} kg/m³, "
            f"{x['material']['density_source']})" for x in res["parts"] if x.get("material"))
    g = t["mass_g"]
    mass = f"{g:.4g} g" if g < 1000 else f"{g / 1000:.4g} kg"
    if any((x.get("material") or {}).get("kind") == "filament" for x in res["parts"]):
        ev += "; printed parts taken as solid (100 % infill)"
    return {"material": material, "mass": mass, "mass_evidence": ev}


def _release_of(st, p, n) -> dict:
    for rel in p.get("releases") or []:
        if rel.get("rev") == n:
            return {"hash": str(rel.get("sha256") or rel.get("hash") or rel.get("name") or "")[:16],
                    "approved": rel.get("approved_by") or ""}
    return {}


def raw_views(st, p: dict, r: dict, spec: dict, prove: bool = True) -> dict:
    """The kernel's part: views, a section when the part has bores, measurements, nudged builds."""
    gk = st.keys(p, r["n"])["geometry"]
    recipe = st.recipe(p, r["n"])
    perturb = {}
    if prove:
        for q in recipe.params:
            if q.unit == "mm" and isinstance(r["values"].get(q.key), (int, float)):
                v = r["values"][q.key]
                d = q.step if q.step and q.step >= 0.01 else max(0.05 * (q.max - q.min), 1e-3)
                perturb[q.key] = d if v + d <= q.max else -d if v - d >= q.min else (q.max - v) / 2 or (q.min - v) / 2
    sections = spec.get("_sections") or []
    raw = st._k("drawing_views", timeout=300, key=gk, recipe_id=st.rid(p, r["n"]), values=r["values"], p=p, rev=r["n"],
                views=["front", "top", "right", "iso"], sections=sections, perturb=perturb)
    return raw


def auto_section(m: dict) -> list:
    """A full section A-A through the bores along z (the plane through their axes, seen from the front) when the
    part has holes; none otherwise."""
    holes = [c for c in m["cylinders"] if c["full"] and c["inner"] and c["axis"] == "z"]
    if not holes:
        return []
    big = max(holes, key=lambda c: c["r"])
    y = big["at"][1]
    return [{"id": "A", "origin": [0.0, y, 0.0], "normal": [0.0, -1.0, 0.0], "right": [1.0, 0.0, 0.0]}]


FORMATS = ("pdf", "svg", "dxf", "png")


def _writable(formats) -> tuple[tuple, list]:
    """The formats this install can write, and the ones it cannot: PDF and PNG are drawn by Qt, which an engine-only
    install (no app extra) does not have; SVG, DXF and the scene need nothing more."""
    from . import render
    if render.qt_ready():
        return tuple(formats), []
    return tuple(f for f in formats if f not in render.QT_FORMATS), [f for f in formats if f in render.QT_FORMATS]


def _resolve(st, p: dict, n, sheet, projection):
    from . import standards as STD
    r = st.rev(p, n)
    spec = merged_spec(st, p, r["n"])
    sheet = sheet or spec.get("sheet") or ("ANSI B" if spec.get("standard") == "asme" and "ANSI B" in STD.SHEETS
                                           else "A3")
    projection = projection or spec.get("projection") or ("third" if spec.get("standard") == "asme" else "first")
    if sheet not in STD.SHEETS:
        raise DrawingError(f"sheet must be one of {', '.join(STD.SHEETS)}")
    if projection not in STD.PROJECTIONS:
        raise DrawingError("projection must be first or third")
    return r, spec, sheet, projection


def cache_key(st, p: dict, r: dict, spec: dict, sheet: str, projection: str, theme: str = "night", prove: bool = True,
              formats=FORMATS) -> str:
    """What a drawing is made of: the geometry, the spec, the options, the name, the release, the formats written,
    and the title block's material and mass (wave C's study key: every part's material and density)."""
    from .. import massprops
    from ..studio import H
    gk = st.keys(p, r["n"])["geometry"]
    return H("drawing", VERSION, gk, spec, sheet, projection, theme, prove, p["name"], _release_of(st, p, r["n"]),
             massprops.study_key(st, p, r["n"]), sorted(formats))[:16]


def cached(st, p: dict, n: int | None = None, sheet: str | None = None, projection: str | None = None,
           theme: str = "night", prove: bool = True, formats=FORMATS) -> dict | None:
    """The drawing build() would return, if it is already made for these inputs; None otherwise (no kernel)."""
    r, spec, sheet, projection = _resolve(st, p, n, sheet, projection)
    key = cache_key(st, p, r, spec, sheet, projection, theme, prove, _writable(formats)[0])
    meta = st.dir(p["id"]) / "artifacts" / "side" / f"drawing-{key}" / "drawing.json"
    return json.loads(meta.read_text(encoding="utf-8")) if meta.is_file() else None


def build(st, p: dict, n: int | None = None, sheet: str | None = None, projection: str | None = None,
          theme: str = "night", prove: bool = True, formats=FORMATS) -> dict:
    """Make the drawing of revision n (default the head): files, the sheet scene, the report. Cached by geometry,
    spec and options (cache_key)."""
    from . import render
    r, spec, sheet, projection = _resolve(st, p, n, sheet, projection)
    gk = st.keys(p, r["n"])["geometry"]
    formats, without_qt = _writable(formats)
    key = cache_key(st, p, r, spec, sheet, projection, theme, prove, formats)
    out_dir = st.dir(p["id"]) / "artifacts" / "side" / f"drawing-{key}"
    meta = out_dir / "drawing.json"
    if meta.is_file():
        return json.loads(meta.read_text(encoding="utf-8"))
    # sections need the measurements first: one call measures, a second (cached B-rep) cuts
    if spec.get("section") is not False:
        probe = st._k("drawing_views", timeout=300, key=gk, recipe_id=st.rid(p, r["n"]), values=r["values"], p=p,
                      rev=r["n"], views=[], sections=[], perturb=None)
        spec["_sections"] = auto_section(probe["measure"])
    raw = raw_views(st, p, r, spec, prove)
    recipe = st.recipe(p, r["n"])
    title = _title(st, p, r, raw["measure"].get("volume"))
    made = make(raw, _params(recipe), r["values"], spec, {k: v for k, v in title.items() if not k.startswith("_")},
                sheet, projection, theme, threads=tapped_holes(st, p, r))
    out_dir.mkdir(parents=True, exist_ok=True)
    base = f"{p['id']}_r{r['n']:02d}_{sheet.replace(' ', '')}"
    files = {}
    sc = made["sheet"]
    (out_dir / "sheet.json").write_text(json.dumps(sc), encoding="utf-8")
    (out_dir / "raw.json").write_text(json.dumps({"raw": raw, "params": _params(recipe), "values": r["values"], "spec": {k: v for k, v in spec.items() if k != "_sections"}, "title": {k: v for k, v in title.items() if not k.startswith("_")}}), encoding="utf-8")
    files["scene"] = "sheet.json"
    if "svg" in formats:
        (out_dir / f"{base}.svg").write_text(render.svg(sc), encoding="utf-8")
        files["svg"] = f"{base}.svg"
    if "dxf" in formats:
        render.dxf(sc, str(out_dir / f"{base}.dxf"))
        files["dxf"] = f"{base}.dxf"
    if "pdf" in formats or "png" in formats:
        paper = render.themed(sc, "paper")
        render.qt(paper, pdf=str(out_dir / f"{base}.pdf") if "pdf" in formats else None,
                  png=str(out_dir / f"{base}-paper.png") if "png" in formats else None)
        if "pdf" in formats:
            files["pdf"] = f"{base}.pdf"
        if "png" in formats:
            render.qt(render.themed(sc, "night"), png=str(out_dir / f"{base}-night.png"))
            files["png"] = f"{base}-paper.png"
            files["png_night"] = f"{base}-night.png"
    res = {"rev": r["n"], "key": key, "dir": str(out_dir), "files": files,
           "paths": {k: str(out_dir / v) for k, v in files.items()}, "report": made["report"],
           "geometry": gk, "spec": {k: v for k, v in spec.items() if not k.startswith("_")},
           "title": {k: v for k, v in title.items() if not k.startswith("_")}}
    if without_qt:
        res["not_written"] = {f: "drawn by Qt, which this install does not have (pip install 'form-studio[app]')"
                              for f in without_qt}
    (out_dir / "pmi_annotations.json").write_text(json.dumps(pmi_annotations(made)), encoding="utf-8")
    (out_dir / "pmi_omitted.json").write_text(json.dumps(pmi_omitted(made)), encoding="utf-8")
    meta.write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def build_assembly(st, p: dict, n: int | None = None, sheet: str | None = None, projection: str | None = None,
                   theme: str = "night", parts: bool = True, formats=("svg", "pdf", "png")) -> dict:
    """The assembly drawing of revision n: sheet 1 with views, item balloons, the parts list and the overall and
    interface sizes; with parts, one dimensioned sheet per item. SVG, PDF and PNG per sheet and one PDF of every
    sheet (form/drawing/assembly.py). Cached by geometry, materials and options."""
    from . import assembly as A
    from .. import massprops
    from ..studio import H
    r, spec, sheet, projection = _resolve(st, p, n, sheet, projection)
    formats, without_qt = _writable(formats)
    gk = st.keys(p, r["n"])["geometry"]
    key = H("drawing-assembly", VERSION, A.VERSION, gk, sheet, projection, theme, parts, p["name"], _release_of(st, p, r["n"]),
            massprops.study_key(st, p, r["n"]), sorted(formats))[:16]
    out_dir = st.dir(p["id"]) / "artifacts" / "side" / f"assembly-{key}"
    meta = out_dir / "assembly.json"
    if meta.is_file():
        return json.loads(meta.read_text(encoding="utf-8"))
    try:
        raw = st._k("drawing_assembly", timeout=900, key=gk, recipe_id=st.rid(p, r["n"]), values=r["values"], p=p,
                    rev=r["n"], details=parts)
    except ValueError as e:
        raise DrawingError(str(e), "drawing(kind=\"part\") draws a single part.")
    chosen = p.get("parts") or {}
    for x in raw["parts"]:                      # what the person chose for a part wins over the design's default
        m = (chosen.get(x["id"]) or {}).get("material")
        if m:
            x["material"] = m
    title = {k: v for k, v in _title(st, p, r, raw["assembly"]["measure"].get("volume")).items() if not k.startswith("_")}
    title.update(material="see parts list", mass="")
    made = A.make_sheets(raw, title, sheet, projection, theme, details=parts, params=_params(st.recipe(p, r["n"])),
                         values=r["values"])
    files = A.write(made, out_dir, f"{p['id']}_r{r['n']:02d}_{sheet.replace(' ', '')}", formats)
    res = {"rev": r["n"], "key": key, "dir": str(out_dir), "files": files, "bom": made["bom"], "report": made["report"],
           "geometry": gk, "title": title}
    if without_qt:
        res["not_written"] = {f: "drawn by Qt, which this install does not have (pip install 'form-studio[app]')"
                              for f in without_qt}
    meta.write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def export_pmi(st, p: dict, n: int | None = None, sheet: str | None = None) -> dict:
    """STEP AP242 with the drawing's dimensions, tolerances, datums and GD&T attached to faces, read back and
    compared annotation by annotation."""
    from . import pmi
    d = build(st, p, n, sheet=sheet, formats=())
    r = st.rev(p, n)
    ann = json.loads((Path(d["dir"]) / "pmi_annotations.json").read_text(encoding="utf-8"))
    path = Path(d["dir"]) / f"{p['id']}_r{r['n']:02d}_AP242.step"
    gk = st.keys(p, r["n"])["geometry"]
    out = st._k("drawing_pmi", timeout=300, key=gk, recipe_id=st.rid(p, r["n"]), values=r["values"], p=p, rev=r["n"],
                path=str(path), annotations=ann)
    written = _sig_written(st, p, r, gk, ann, out)
    rows = pmi.compare(written, out["read_back"])
    om = Path(d["dir"]) / "pmi_omitted.json"
    omitted = json.loads(om.read_text(encoding="utf-8")) if om.is_file() else []
    res = {"path": str(path), "schema": out["read_back"]["schema"], "rows": rows,
           "written": len(ann), "passed": sum(x["status"] == "PASS" for x in rows),
           "drawing_dimensions": len(d["report"]["dimensions"]), "omitted": omitted,
           "read_back": {k: len(v) for k, v in out["read_back"].items() if isinstance(v, list)},
           "note": "Fit classes travel as their limits (a size range); OCCT's AP242 writer does not keep the class "
                   "name, so it is listed in the drawing, not read from the file. Each frame's datums are compared in "
                   "order (primary, secondary, tertiary) with their material modifiers. A datum no tolerance references is read from the file's STEP entities (OCCT's reader keeps only datums a tolerance uses). omitted lists the drawing's "
                   "sizes the file does not carry, and why."}
    (Path(d["dir"]) / "pmi_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    return res


def tapped_holes(st, p: dict, r: dict) -> dict:
    """{feature id: {"size", "pitch", "drill", "depth"}} for the tapped holes of a feature design (a hole whose
    standard is tapped). Empty for a design written another way: the drawing then says only what it measures."""
    try:
        from .. import featureprog, feature_repick, parts
        src = st.source_text(p, r["n"]) or ""
        if not featureprog.is_feature_design(src):
            return {}
        out = {}
        for fid in featureprog.feature_ids(src):
            try:
                o = feature_repick.options(src, fid, r["values"])
            except Exception:  # noqa: BLE001  (a feature the reader does not follow: not a tapped hole it knows)
                continue
            if not o or o.get("kind") != "hole" or o.get("standard") != "tapped":
                continue
            size = parts._size(str(o.get("size") or ""))
            drill = r["values"].get(f"{fid}_d") or (parts.TAP_DRILL.get(size) or [None])[0]
            out[fid] = {"size": size, "pitch": parts.PITCH.get(size), "drill": drill,
                        "depth": float(r["values"].get(f"{fid}_depth") or 0.0)}
        return out
    except Exception:  # noqa: BLE001  (no source to read: no thread is claimed)
        return {}


def _sig_written(st, p, r, gk, ann, out):
    return out.get("written") or ann


def set_dimension(st, p: dict, dim_id: str, value: float, expect_head: int | None = None, rev: int | None = None) -> dict:
    """Change a dimension: commits the new value of the parameter it is bound to. A model size without a
    parameter cannot be edited (it follows from the others)."""
    d = build(st, p, rev, formats=())
    row = next((x for x in d["report"]["dimensions"] if x["id"] == dim_id), None)
    if row is None:
        raise DrawingError(f"no dimension {dim_id!r} on the drawing", "Read the drawing's report for dimension ids.")
    if not row.get("param"):
        raise DrawingError(f"{row['text']} is a size of the model, not a parameter",
                           "Change the parameters it follows from; the report lists what each parameter drives.")
    b = next(x for x in d["report"]["bindings"] if x["param"] == row["param"])
    val = float(value) / float(b.get("factor") or 1.0)
    return {"param": row["param"], "value": val, "dimension": dim_id, "binding": b["status"],
            "commit": st.commit(p, {row["param"]: val}, expect_head=expect_head,
                                note=f"Drawing: {row['text']} → {value:g}")}
