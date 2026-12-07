"""Strength studies of a design: defined once, run in the background, stored beside the revision.

A study is a definition kept in the project file (project.json → "strength"): its kind (static, modal, buckling), the
material, the supports and the loads, each on faces picked as points on the part (the same points analyze_selection
takes: design millimetres, each part as printed).

    d = define(st, p, {"kind": "static", "material": "AL-6061",
                       "fixtures": [{"type": "fixed", "faces": [[0, 10, 5]]}],
                       "loads": [{"type": "force", "faces": [[80, 10, 5]], "vector": [0, 0, -200]}]})
    job = start(st, p["id"], d["id"])            # a job in Studio.jobs: progress, cancel (get_job, cancel_job)
    r = result(st, p, d["id"])                   # the stored result, its state and how every number is known

**A result is an artifact with a key.** The key is made of the geometry key of the revision (the design's code, the
kernel, the values), the definition, the numbers of every material used and the engine with its library versions.
A result is current only when it exists under the key of the head revision; after any change to the geometry, the
material's sourced values, the loads or the engine, the stored result is stale and says which revision it describes.
Nothing here marks a result current by hand.

**Nothing is made up.** The solver runs in the FEA engine's own Python (form/fea/run.py). Without it a study cannot
run and says how to get it. A study that does not converge is stored as not converged, with why, and gives no safety
factor.

Supports: "fixed" (no movement), "roller" (free to slide in the face, no movement across it; a symmetry plane),
"pin" (a cylindrical face: free to turn about its axis, held across and along it), "hold" (no movement along the
directions given, free in the others), "displacement" (the face moved by a given vector, mm; a component given as
null is free), "spring" (an elastic support: k_N_mm3 / k_tangent_N_mm3 per square millimetre, or stiffness_N_mm /
stiffness_tangent_N_mm for the whole face; normal to the face and along it). Thermal conditions (kinds "thermal" and "thermal_stress"): "temperature" (deg
C), "heat_flux" (W/m2), "heat" (W over the faces), "convection" (h in W/(m2 K) and the ambient temperature); a face
with none is insulated. Loads: "force" (newtons, spread
evenly over the faces), "pressure" (MPa, pushing on the face), "preload" (a bolt's clamping force between two face
sets, a modelled connector), "gravity" (in g, with a direction), "moment" (a couple on the faces, N mm: torque on a
shaft's end, a bending moment on a beam's end), "remote_force" (a force acting at a point off the part, carried by
the faces: the force and its couple), "bearing" (a pin pressing on a bore: the cosine pressure on the half facing the
load). A modal study ignores loads; with no supports it is a free body.

Load cases: "load_cases": [{"name", "loads": [...]}] solves each case alone ("loads" are added to every case); the
lowest safety factor governs and is named. Criterion: "criterion": "auto" (von Mises for a ductile material, the
largest principal stress for a brittle one: cast iron, glass, ceramics, resin prints, or "brittle": true),
"von_mises" or "max_principal"; both factors are reported side by side when both can be judged.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from . import ENGINE, ENGINE_KIND, HOW_TO_GET, KIND_LABEL, KINDS, python
from . import material as material_mod

KEY_LAYERS = 1                  # bump when the layered material model changes a result
KEY_VERSION = 1                 # bump when the engine's method changes a result (form/fea/core.py ENGINE_VERSION too)
FIXTURES = ("fixed", "roller", "pin", "hold", "displacement", "spring")
LOADS = ("force", "pressure", "preload", "gravity", "moment", "remote_force", "bearing")
MAX_CASES = 12
THERMAL = ("temperature", "heat_flux", "heat", "convection")
NEED = {"thermal": ("k",), "thermal_stress": ("E", "poisson", "k", "cte")}       # material values a kind cannot run without
MESH_OPTIONS = {"h0": (0.01, 1e4), "levels_max": (3, 10), "dof_max": (2e4, 4e6), "budget_s": (5, 3600),
                "tol_disp": (1e-4, 0.2), "tol_stress": (1e-3, 0.3), "tol_freq": (1e-4, 0.2), "tol_buckling": (1e-4, 0.2),
                "singular_radius": (0.01, 100.0)}
BODY_KEYS = ("kind", "name", "fixtures", "loads", "material", "materials", "modes", "mesh", "thermal", "reference_C",
             "layers", "load_cases", "criterion")
SPRING_KEYS = ("k_N_mm3", "k_tangent_N_mm3", "stiffness_N_mm", "stiffness_tangent_N_mm")
FIXTURE_KEYS = {"fixed": {"type", "faces", "at"}, "roller": {"type", "faces", "at"}, "pin": {"type", "faces", "at"},
                "hold": {"type", "faces", "at", "directions", "direction"},
                "displacement": {"type", "faces", "at", "vector"},
                "spring": {"type", "faces", "at", *SPRING_KEYS}}
CASE_KEYS = {"name", "loads"}
LOAD_KEYS = {"force": {"type", "faces", "at", "vector", "magnitude", "direction"},
             "moment": {"type", "faces", "at", "vector", "magnitude", "direction"},
             "remote_force": {"type", "faces", "at", "vector", "magnitude", "direction", "point"},
             "bearing": {"type", "faces", "at", "vector", "magnitude", "direction", "axis"},
             "pressure": {"type", "faces", "at", "value_MPa", "value"},
             "preload": {"type", "faces", "faces_b", "force_N", "force", "axis"},
             "gravity": {"type", "g", "direction"}}
THERMAL_KEYS = {"temperature": {"type", "faces", "at", "value_C", "value"},
                "heat_flux": {"type", "faces", "at", "value_W_m2", "value"},
                "heat": {"type", "faces", "at", "value_W", "value"},
                "convection": {"type", "faces", "at", "h_W_m2K", "h", "ambient_C", "ambient"}}
G0 = 9806.65                    # mm/s2
MAX_STUDIES = 40
TIMEOUT_S = 3600


def _err(msg: str, hint: str = "", status: int = 400, **kw):
    from ..studio import StudioError
    return StudioError(msg, hint, status=status, **kw)


def H(*a) -> str:
    from ..studio import H as _h
    return _h(*a)


# ---- definition ------------------------------------------------------------------------------------------------

def _vec(v, what: str) -> list:
    try:
        out = [float(x) for x in v]
    except (TypeError, ValueError):
        raise _err(f"{what} is three numbers: x, y, z.") from None
    if len(out) != 3 or not all(math.isfinite(x) for x in out):
        raise _err(f"{what} is three numbers: x, y, z.")
    return out


def _faces(v, what: str) -> list:
    """Face references: a point [x, y, z], {"at": [x, y, z]}, or a list of them."""
    if isinstance(v, dict):
        v = [v]
    if isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v):
        v = [v]
    if not isinstance(v, (list, tuple)) or not v:
        raise _err(f"{what} needs at least one face: a point on it, [x, y, z] in design millimetres.",
                   "analyze_selection with {\"kind\": \"face\", \"at\": [x, y, z]} shows the face a point lands on.")
    if len(v) > 60:
        raise _err(f"{what} names more than 60 faces.")
    return [{"at": _vec(f["at"] if isinstance(f, dict) else f, f"A face of {what}")} for f in v]


def _one(d: dict, names: tuple, what: str):
    """The value under one of `names` (aliases of one value), refusing two of them given."""
    hit = [n for n in names if d.get(n) is not None]
    if len(hit) > 1:
        raise _err(f"{what}: {' and '.join(repr(n) for n in hit)} name the same value; give one.")
    return d.get(hit[0]) if hit else None


def _num(v, what: str, positive: bool = False) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise _err(f"{what} is a number, not {v!r}.") from None
    if not math.isfinite(x):
        raise _err(f"{what} is not a finite number.")
    if positive and not x > 0:
        raise _err(f"{what} = {x:g} must be more than zero.")
    return x


def _strict(d, allowed, where: str) -> dict:
    from ..strict import strict_keys
    return strict_keys(d, allowed, where)


def as_body(d: dict) -> dict:
    """A stored definition as a body clean() takes again (to change one input of a saved study)."""
    def body_loads(lds):
        loads = []
        for ld in lds or []:
            if ld["type"] == "gravity":
                v, g = ld["vector"], float(ld.get("g", 1.0))
                n = math.sqrt(sum(x * x for x in v)) or 1.0
                s = -1.0 if g < 0 else 1.0              # the vector carries g's sign; the direction must not twice
                loads.append({"type": "gravity", "g": g, "direction": [s * x / n for x in v] if any(v) else [0, 0, -1]})
            else:
                loads.append({k: v for k, v in ld.items()})
        return loads
    out = {"kind": d["kind"], "name": d.get("name") or "", "fixtures": [dict(f) for f in d.get("fixtures") or []],
           "loads": body_loads(d.get("loads")), "material": d.get("material"), "materials": dict(d.get("materials") or {}),
           "mesh": dict(d.get("mesh") or {})}
    if d.get("load_cases"):
        out["load_cases"] = [{"name": c["name"], "loads": body_loads(c["loads"])} for c in d["load_cases"]]
    if d.get("criterion"):
        out["criterion"] = d["criterion"]
    for k in ("modes", "reference_C"):
        if d.get(k) is not None:
            out[k] = d[k]
    if d.get("thermal"):
        out["thermal"] = [dict(c) for c in d["thermal"]]
    if d.get("layers"):
        out["layers"] = {k: v for k, v in d["layers"].items() if k in ("orientation", "sweep", "assume")}
    return out


def _vector_of(ld: dict, what: str, unit: str) -> list:
    """vector=[x, y, z], or magnitude and direction: the one given, never both."""
    if ld.get("vector") is not None and (ld.get("magnitude") is not None or ld.get("direction") is not None):
        raise _err(f"{what.capitalize()}: give vector, or magnitude and direction, not both.")
    if ld.get("vector") is not None:
        return _vec(ld["vector"], f"The vector of {what}")
    if ld.get("magnitude") is not None and ld.get("direction") is not None:
        d = _vec(ld["direction"], f"The direction of {what}")
        n = math.sqrt(sum(x * x for x in d))
        if n == 0:
            raise _err(f"The direction of {what} is zero.")
        return [_num(ld["magnitude"], f"The magnitude of {what}") * x / n for x in d]
    raise _err(f"{what.capitalize()} needs vector=[x, y, z] in {unit}, or magnitude and direction.")


def _load(ld, what: str, where: str) -> dict:
    """One load of a study (or of a load case), read strictly."""
    t = str((ld or {}).get("type") or "").lower()
    if t not in LOADS:
        raise _err(f"{what.capitalize()}: unknown type “{t}”.", "Types: " + ", ".join(LOADS) + ".")
    try:
        ld = _strict(ld, LOAD_KEYS[t], f"{where} ({t})")
    except Exception as e:
        if t == "force" and any(k in (ld or {}) for k in ("moment", "torque", "moment_Nmm")):
            e.hint = ("A moment is its own load: {\"type\": \"moment\", \"faces\": [...], \"vector\": [Mx, My, Mz]} "
                      "in N mm (a couple on the faces); a force acting off the part is {\"type\": \"remote_force\", "
                      "\"vector\": [...], \"point\": [x, y, z]}. " + (e.hint or ""))
        raise
    if t == "force":
        return {"type": t, "faces": _faces(_one(ld, ("faces", "at"), what), what),
                "vector": _vector_of(ld, what + " (a force)", "newtons")}
    if t == "moment":
        vec = _vector_of(ld, what + " (a moment)", "N mm (1 N m = 1000 N mm)")
        if not any(vec):
            raise _err(f"{what.capitalize()} (a moment) is zero.")
        return {"type": t, "faces": _faces(_one(ld, ("faces", "at"), what), what), "vector": vec}
    if t == "remote_force":
        if ld.get("point") is None:
            raise _err(f"{what.capitalize()} (a remote force) needs point=[x, y, z]: where the force acts, in design "
                       "millimetres.")
        return {"type": t, "faces": _faces(_one(ld, ("faces", "at"), what), what),
                "vector": _vector_of(ld, what + " (a remote force)", "newtons"), "point": _vec(ld["point"], f"The point of {what}")}
    if t == "bearing":
        item = {"type": t, "faces": _faces(_one(ld, ("faces", "at"), what), what),
                "vector": _vector_of(ld, what + " (a bearing load)", "newtons")}
        if not any(item["vector"]):
            raise _err(f"{what.capitalize()} (a bearing load) is zero.")
        if ld.get("axis") is not None:
            item["axis"] = _vec(ld["axis"], f"The axis of {what}")
            if not any(item["axis"]):
                raise _err(f"The axis of {what} is zero.")
        return item
    if t == "pressure":
        v = _one(ld, ("value_MPa", "value"), what)
        if v is None:
            raise _err(f"{what.capitalize()} (a pressure) needs value_MPa (1 MPa = 10 bar = 1 N/mm2).")
        val = _num(v, f"The pressure of {what} (value_MPa)")
        return {"type": t, "faces": _faces(_one(ld, ("faces", "at"), what), what), "value": val}
    if t == "preload":
        v = _one(ld, ("force_N", "force"), what)
        if v is None:
            raise _err(f"{what.capitalize()} (a preload) needs force_N, the bolt's clamping force.")
        force = _num(v, f"The clamping force of {what} (force_N)", positive=True)
        item = {"type": t, "faces": _faces(ld.get("faces"), f"{what} (under the head)"),
                "faces_b": _faces(ld.get("faces_b"), f"{what} (under the nut, or the thread)"), "force": force}
        if ld.get("axis") is not None:
            item["axis"] = _vec(ld["axis"], f"The axis of {what}")
        return item
    d = _vec(ld.get("direction") or [0, 0, -1], f"The direction of {what}")
    n = math.sqrt(sum(x * x for x in d))
    if n == 0:
        raise _err(f"The direction of {what} is zero.")
    g = _num(ld.get("g", 1.0), f"The g of {what}")
    if g == 0:
        raise _err(f"{what.capitalize()} (gravity) has g = 0: no load.", "Give g in multiples of 9.81 m/s2, e.g. 1.")
    return {"type": t, "vector": [g * G0 * x / n for x in d], "g": g}


def clean(body: dict) -> dict:
    """Check and normalise a study definition. Raises StudioError with a sentence that says what is wrong. Every key
    of the body, a support, a load and a thermal condition must be one this reads: an unknown one is refused, named,
    never dropped."""
    if not isinstance(body, dict):
        raise _err("A study is an object: kind, material, fixtures, loads.")
    body = _strict(body, BODY_KEYS, "strength_study")
    kind = str(body.get("kind") or "static").lower()
    if kind not in KINDS:
        raise _err(f"Unknown study kind “{kind}”.", "Kinds: static, modal, buckling, thermal, thermal_stress.")
    out = {"kind": kind, "name": " ".join(str(body.get("name") or "").split())[:80]}
    fixtures = []
    for i, f in enumerate(body.get("fixtures") or []):
        t = str((f or {}).get("type") or "fixed").lower()
        if t not in FIXTURES:
            raise _err(f"Support {i + 1}: unknown type “{t}”.", "Types: " + ", ".join(FIXTURES) + ".")
        f = _strict(f, FIXTURE_KEYS[t], f"fixtures[{i}] ({t})")
        item = {"type": t, "faces": _faces(_one(f, ("faces", "at"), f"fixtures[{i}]"), f"support {i + 1}")}
        if t == "displacement":
            v = f.get("vector")
            if not isinstance(v, (list, tuple)) or len(v) != 3:
                raise _err(f"Support {i + 1} (displacement) needs vector=[ux, uy, uz] in millimetres; null leaves that "
                           "direction free, e.g. [0.5, null, null].")
            vec = [None if x is None else _num(x, f"A component of the displacement of support {i + 1}") for x in v]
            if all(x is None for x in vec):
                raise _err(f"Support {i + 1} (displacement) holds nothing: every component is null.")
            item["vector"] = vec
        elif t == "spring":
            per = [k for k in ("k_N_mm3", "k_tangent_N_mm3") if f.get(k) is not None]
            tot = [k for k in ("stiffness_N_mm", "stiffness_tangent_N_mm") if f.get(k) is not None]
            if per and tot:
                raise _err(f"Support {i + 1} (spring): give the stiffness per area (k_N_mm3, k_tangent_N_mm3) or for "
                           "the whole face (stiffness_N_mm, stiffness_tangent_N_mm), not both.")
            if not per and not tot:
                raise _err(f"Support {i + 1} (spring) needs a stiffness: k_N_mm3 (N per mm of movement per mm2 of face, "
                           "across the face) and k_tangent_N_mm3 (along it), or stiffness_N_mm and "
                           "stiffness_tangent_N_mm for the whole face.")
            for k in per + tot:
                v = _num(f[k], f"{k} of support {i + 1}")
                if v < 0:
                    raise _err(f"{k} of support {i + 1} = {v:g} cannot be negative.")
                item[k] = v
            if not any(item.get(k) for k in SPRING_KEYS):
                raise _err(f"Support {i + 1} (spring) has zero stiffness: it holds nothing.")
        if t == "hold":
            if f.get("directions") is not None and f.get("direction") is not None:
                raise _err(f"fixtures[{i}]: give directions or direction, not both.")
            dirs = f.get("directions") or ([f["direction"]] if f.get("direction") else [])
            if dirs and isinstance(dirs[0], (int, float)):
                dirs = [dirs]
            if not 1 <= len(dirs) <= 3:
                raise _err(f"Support {i + 1} (hold) needs directions: one to three vectors the face may not move along, "
                           "e.g. [[0, 0, 1]].")
            item["directions"] = []
            for d in dirs:
                v = _vec(d, f"A direction of support {i + 1}")
                if not any(v):
                    raise _err(f"A direction of support {i + 1} is zero.")
                item["directions"].append(v)
        fixtures.append(item)
    loads = [_load(ld, f"load {i + 1}", f"loads[{i}]") for i, ld in enumerate(body.get("loads") or [])]
    cases = []
    if body.get("load_cases") is not None:
        lc = body["load_cases"]
        if not isinstance(lc, (list, tuple)) or not lc:
            raise _err("load_cases is a list of cases: [{\"name\": \"lifting\", \"loads\": [...]}, ...].")
        if len(lc) > MAX_CASES:
            raise _err(f"At most {MAX_CASES} load cases.")
        if kind != "static":
            raise _err(f"Load cases are for a static study, not a {KIND_LABEL[kind]} one.")
        names = set()
        for j, c in enumerate(lc):
            c = _strict(c, CASE_KEYS, f"load_cases[{j}]")
            name = " ".join(str(c.get("name") or f"case {j + 1}").split())[:60]
            if name in names:
                raise _err(f"Two load cases are named “{name}”.")
            names.add(name)
            cl = [_load(ld, f"load {k + 1} of case “{name}”", f"load_cases[{j}].loads[{k}]")
                  for k, ld in enumerate(c.get("loads") or [])]
            if not cl and not loads:
                raise _err(f"Load case “{name}” has no loads.")
            cases.append({"name": name, "loads": cl})
    thermal = []
    for i, c in enumerate(body.get("thermal") or []):
        t = str((c or {}).get("type") or "").lower()
        what = f"thermal condition {i + 1}"
        if t not in THERMAL:
            raise _err(f"{what.capitalize()}: unknown type “{t}”.", "Types: temperature, heat_flux, heat, convection.")
        c = _strict(c, THERMAL_KEYS[t], f"thermal[{i}] ({t})")
        item = {"type": t, "faces": _faces(_one(c, ("faces", "at"), what), what)}
        try:
            if t == "temperature":
                item["value"] = float(_one(c, ("value_C", "value"), what))
            elif t == "heat_flux":
                item["value"] = float(_one(c, ("value_W_m2", "value"), what))
            elif t == "heat":
                item["value"] = float(_one(c, ("value_W", "value"), what))
            else:
                item["h"] = float(_one(c, ("h_W_m2K", "h"), what))
                item["ambient"] = float(_one(c, ("ambient_C", "ambient"), what))
            if not all(math.isfinite(x) for x in (item.get("value", 0.0), item.get("h", 1.0), item.get("ambient", 0.0))):
                raise ValueError
                if item["h"] <= 0:
                    raise _err(f"The convection coefficient of {what} must be positive.")
        except (TypeError, ValueError):
            raise _err(f"{what.capitalize()} ({t}) needs " + {"temperature": "value_C", "heat_flux": "value_W_m2 (W per m2)",
                                                               "heat": "value_W (watts)", "convection":
                                                               "h_W_m2K and ambient_C"}[t] + ".") from None
        thermal.append(item)
    if kind in ("thermal", "thermal_stress"):
        if not any(c["type"] in ("temperature", "convection") for c in thermal):
            raise _err(f"A {KIND_LABEL[kind]} study needs a face held at a temperature, or a face with convection.",
                       "thermal=[{\"type\": \"temperature\", \"faces\": [[x, y, z]], \"value_C\": 80}, {\"type\": "
                       "\"convection\", \"faces\": [[x, y, z]], \"h_W_m2K\": 10, \"ambient_C\": 20}]")
        out["thermal"] = thermal
        try:
            out["reference_C"] = float(body.get("reference_C", 20.0))
        except (TypeError, ValueError):
            raise _err("reference_C is the temperature at which the part is free of thermal stress, in deg C.") from None
        if kind == "thermal_stress" and not fixtures:
            raise _err("A thermal stress study needs supports: at least enough to stop the part moving as a whole.",
                       "Rollers on three faces that meet at a corner hold a part without stopping it from expanding.")
    elif thermal:
        raise _err(f"Thermal conditions belong to a thermal or thermal_stress study, not to a {KIND_LABEL[kind]} one.")
    if kind in ("static", "buckling"):
        if not fixtures:
            raise _err(f"A {KIND_LABEL[kind]} study needs at least one support.",
                       "fixtures=[{\"type\": \"fixed\", \"faces\": [[x, y, z]]}]: a point on the face that is held.")
        moved = kind == "static" and any(f["type"] == "displacement" and any(f["vector"]) for f in fixtures)
        if not loads and not cases and not moved:
            raise _err(f"A {KIND_LABEL[kind]} study needs at least one load.",
                       "loads=[{\"type\": \"force\", \"faces\": [[x, y, z]], \"vector\": [0, 0, -100]}] (newtons).")
    if kind == "buckling" and any(f["type"] in ("displacement", "spring") for f in fixtures):
        raise _err("A buckling study takes rigid supports only (fixed, roller, pin, hold): springs and prescribed "
                   "displacements are for a static study.")
    out["fixtures"], out["loads"] = ([] if kind == "thermal" else fixtures), ([] if kind in ("modal", "thermal") else loads)
    if cases:
        out["load_cases"] = cases
    crit = body.get("criterion")
    if crit is not None and crit != "auto":
        from ..strict import strict_choice
        strict_choice(crit, material_mod.CRITERIA, "strength_study criterion")
        if kind not in ("static", "thermal_stress"):
            raise _err(f"A failure criterion is for a static study, not a {KIND_LABEL[kind]} one.")
        out["criterion"] = crit
    if kind == "modal" and loads:
        out["ignored"] = "Loads are ignored in a modal study (no prestress)."
    if kind == "thermal" and (loads or fixtures):
        out["ignored"] = "Supports and loads are ignored in a steady heat study; use thermal_stress for the stress."
    mat = body.get("material")
    if mat is not None and mat != "" and not isinstance(mat, (str, dict)):
        raise _err("material is a key of the materials library (\"AL-6061\") or an object of values with their source.")
    if isinstance(mat, dict):
        material_mod.check_given(mat, "material")
    out["material"] = mat if isinstance(mat, (str, dict)) and mat else None
    mats = body.get("materials") or {}
    if not isinstance(mats, dict):
        raise _err("materials is {part id: material} for a design of several parts.")
    for k, v in mats.items():
        if not v or not isinstance(v, (str, dict)):
            raise _err(f"materials[{k!r}] is empty or not a material: give a library key or an object of values.")
        if isinstance(v, dict):
            material_mod.check_given(v, f"materials[{k!r}]")
    out["materials"] = {str(k): v for k, v in mats.items()}
    if kind in ("modal", "buckling"):
        try:
            out["modes"] = max(1, min(int(body.get("modes") or (6 if kind == "modal" else 3)), 20))
        except (TypeError, ValueError):
            raise _err("modes is a whole number (1 to 20).") from None
    if body.get("layers"):
        ly = body["layers"]
        if not isinstance(ly, dict):
            raise _err("layers is an object: {\"orientation\": \"setup\" | an orientation id, \"sweep\": [...], \"assume\": {...}}.")
        ly = _strict(ly, ("orientation", "sweep", "assume"), "layers")
        if kind != "static":
            raise _err(f"A layered (printed) material is for a static study, not a {KIND_LABEL[kind]} one.")
        from .. import analysis
        o = str(ly.get("orientation") or "setup")
        if o != "setup" and not analysis.valid_orientation(o):
            raise _err(f"Unknown print orientation “{o}”.", "Use \"setup\" (the design's print orientation), one of "
                       + ", ".join(analysis.NAMED) + ", or a “down:x,y,z” id from print_orient.")
        sweep = ly.get("sweep")
        if sweep in (None, "auto", True):
            sweep = "auto"
        elif sweep in (False, "none", []):
            sweep = []
        else:
            if not isinstance(sweep, (list, tuple)) or len(sweep) > 8:
                raise _err("layers.sweep is \"auto\", [] or up to eight orientation ids.")
            for x in sweep:
                if not analysis.valid_orientation(x):
                    raise _err(f"Unknown print orientation “{x}” in layers.sweep.")
            sweep = [str(x) for x in sweep]
        assume = {}
        for k, v in (ly.get("assume") or {}).items():
            if k == "source":
                assume[k] = str(v)[:200]
            elif k in material_mod.LAYER_GIVEN:
                try:
                    assume[k] = float(v)
                except (TypeError, ValueError):
                    raise _err(f"layers.assume.{k} is a number.") from None
            else:
                raise _err(f"Unknown value “{k}” in layers.assume.", "Values: " + ", ".join(material_mod.LAYER_GIVEN) + ", source.")
        out["layers"] = {"orientation": o, "sweep": sweep, "assume": assume}
    mesh = {}
    for k, v in (body.get("mesh") or {}).items():
        if k not in MESH_OPTIONS:
            raise _err(f"Unknown mesh option “{k}”.", "Options: " + ", ".join(MESH_OPTIONS) + ".")
        lo, hi = MESH_OPTIONS[k]
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise _err(f"mesh.{k} is a number.") from None
        if not lo <= x <= hi:
            raise _err(f"mesh.{k} = {x:g} is outside {lo:g} to {hi:g}.")
        mesh[k] = int(x) if k in ("levels_max", "dof_max") else x
    out["mesh"] = mesh
    return out


def _store(p: dict) -> dict:
    return p.setdefault("strength", {})


def definitions(p: dict) -> list:
    return list((p.get("strength") or {}).values())


def get(p: dict, sid: str) -> dict:
    d = (p.get("strength") or {}).get(sid)
    if d is None:
        raise _err(f"Unknown study “{sid}”.", "strength_study lists a design's studies when called without a definition.",
                   status=404)
    return d


def define(st, p: dict, body: dict, by: str = "agent", sid: str | None = None) -> dict:
    """Add a study to the project, or replace the definition of study `sid`. Saves the project (under its lock)."""
    d = clean(body)
    if d.get("materials"):
        check_part_materials(d["materials"], _part_ids(st, p))
    with st.lock(p["id"]):
        cur = st.load(p["id"])
        store = _store(cur)
        old_of = ((store.get(sid) or {}).get("layers") or {}).get("of") if sid else None
        if old_of and d.get("layers"):
            d["layers"]["of"] = old_of                   # a layered twin stays the twin of its static study
        if sid is None:
            if len(store) >= MAX_STUDIES:
                raise _err(f"A design holds at most {MAX_STUDIES} studies.", "Remove one first.")
            sid = "s" + uuid.uuid4().hex[:7]
        elif sid not in store:
            raise _err(f"Unknown study “{sid}”.", status=404)
        n = len(store) + (0 if sid in store else 1)
        d.update({"id": sid, "name": d["name"] or (store.get(sid) or {}).get("name") or f"{KIND_LABEL[d['kind']].capitalize()} {n}",
                  "rev": cur["head"], "ts": time.time(), "by": by})
        store[sid] = d
        st.save(cur)
    p["strength"] = cur["strength"]
    return d


def remove(st, p: dict, sid: str) -> dict:
    with st.lock(p["id"]):
        cur = st.load(p["id"])
        if sid not in (cur.get("strength") or {}):
            raise _err(f"Unknown study “{sid}”.", status=404)
        cur["strength"].pop(sid)
        st.save(cur)
    shutil.rmtree(_dir(st, p, sid), ignore_errors=True)
    p["strength"] = cur.get("strength") or {}
    return {"removed": sid}


# ---- materials of a study --------------------------------------------------------------------------------------

def _part_ids(st, p: dict, rev: int | None = None) -> list:
    """Part ids of a design that declares an assembly (no kernel call), else []."""
    try:
        recipe = st.recipe(p, rev)
        if st._declares_assembly(recipe):
            spec = recipe.assembly(st.rev(p, rev)["values"])
            if spec is not None and len(spec.parts) >= 2:
                return [(q.id, q.material or "") for q in spec.parts]
    except Exception:                                    # noqa: BLE001 - a design that does not load has no parts here
        pass
    return []


def check_part_materials(materials: dict, parts: list) -> None:
    """materials={part id: material} names parts the design has; a part id it does not have would be ignored and the
    study run with another material (audit 2026-12-04), so it is refused, naming the parts there are."""
    ids = [pid_ for pid_, _ in parts]
    if not ids:
        raise _err(f"materials names part{'s' if len(materials) > 1 else ''} {', '.join(repr(k) for k in materials)}, "
                   "but this design is one solid (it declares no assembly of several parts).",
                   "Give material=... for a design of one solid; materials={part id: ...} is for a design whose "
                   "assembly() declares several parts.")
    unknown = [k for k in materials if k not in ids]
    if unknown:
        import difflib
        near = {k: difflib.get_close_matches(k, ids, n=1, cutoff=0.5) for k in unknown}
        raise _err("materials names part" + ("s " if len(unknown) > 1 else " ") +
                   ", ".join(f"{k!r}" + (f" (did you mean {near[k][0]!r}?)" if near[k] else "") for k in unknown) +
                   " that the design does not have; nothing was used.", "The design's parts: " + ", ".join(ids) + ".")


def materials_for(st, p: dict, d: dict, rev: int | None = None) -> dict:
    """{part id ("" for a design of one solid): resolved material}. A part's material is, in order: the study's own
    for that part, the study's material, the part's material in the design (set_appearance, or Part(material=)), the
    design's material."""
    from .. import materials as app
    parts = _part_ids(st, p, rev)
    if d.get("materials"):
        check_part_materials(d["materials"], parts)
    out = {}
    for pid_, declared in (parts or [("", "")]):
        choice = (d.get("materials") or {}).get(pid_) or d.get("material") \
            or app.resolved(p, pid_).get("material") or (app._key(declared) if declared else None)
        if not choice:
            who = f"part “{pid_}”" if pid_ else "the design"
            raise _err(f"No material is set for {who}, and a strength study needs one.",
                       "Give material=\"AL-6061\" (or the values with their source) with the study, or set the "
                       "design's material with set_appearance.")
        out[pid_] = material_mod.resolve(choice, NEED.get(d["kind"], material_mod.MECHANICAL))
        out[pid_]["criterion"], out[pid_]["criterion_why"] = material_mod.criterion(out[pid_], d.get("criterion") or "auto")
    if d.get("layers"):
        if any(m["criterion"] == "max_principal" for m in out.values()) and d.get("criterion") == "max_principal":
            raise _err("A layered (printed) study judges the layers with their own strengths; the max-principal "
                       "criterion is for a solid isotropic material.", "Leave criterion out, or study without layers.")
        for m in out.values():
            m["criterion"], m["criterion_why"] = "von_mises", "layered: the layers' own strengths"
        if len(out) != 1:
            raise _err("A layered (printed) study is for a design of one solid: this design has several parts.",
                       "Study the part on its own, or run the study without layers.")
        o = layer_orientation(p, d)
        (pid_, m), = out.items()
        m["layers"] = material_mod.layered(m, layer_axis(o), d["layers"].get("assume"))
        m["layers"]["orientation"] = o
    return out


def layer_orientation(p: dict, d: dict) -> str:
    """The print orientation a layered study is solved in: its own, or the design's print setup."""
    o = (d.get("layers") or {}).get("orientation") or "setup"
    return p.get("orientation") or "as_modelled" if o == "setup" else o


def layer_axis(orientation: str) -> list:
    """The build direction (across the layers) in the design frame: opposite to the direction that faces the plate."""
    from .. import analysis
    return [-float(x) for x in analysis.orientation_down(orientation)]


def layer_sweep(p: dict, d: dict) -> list:
    """The other build directions a layered study also solves: the ones named, or the six axis orientations."""
    from .. import analysis
    sw = (d.get("layers") or {}).get("sweep")
    chosen = layer_orientation(p, d)
    ids = list(analysis.NAMED) if sw == "auto" else list(sw or [])
    out, seen = [], [analysis.orientation_down(chosen)]
    for o in ids:
        dn = analysis.orientation_down(o)
        if any(float(dn @ k) > 0.9995 for k in seen):
            continue
        seen.append(dn)
        out.append({"id": o, "label": analysis.orientation_label(o), "axis": layer_axis(o)})
    return out


# ---- keys, the store and state ---------------------------------------------------------------------------------

def _dir(st, p: dict, sid: str) -> Path:
    return st.dir(p["id"]) / "artifacts" / "studies" / f"strength.{sid}"


def _engine_tag(cfg) -> list:
    from .. import engines
    info = engines.info(ENGINE, cfg) or {}
    return [KEY_VERSION, sorted(info.get("pins") or engines.SPECS[ENGINE]["pins"])]


def key(st, p: dict, d: dict, rev: int | None = None) -> str:
    mats = materials_for(st, p, d, rev)
    numbers = {k: [m["E"], m["nu"], m.get("density"), m.get("yield")] +
               ([m.get("k"), m.get("cte")] if d["kind"] in NEED else []) +
               (["max_principal", m.get("uts"), m.get("ucs")] if m.get("criterion") == "max_principal" else [])
               for k, m in mats.items()}
    core = {k: d.get(k) for k in ("kind", "fixtures", "loads", "modes", "mesh")}
    if d.get("load_cases"):
        core["load_cases"] = d["load_cases"]
    if d.get("layers"):
        (m,) = mats.values()
        ly = m["layers"]
        core["layers"] = [KEY_LAYERS, ly["orientation"], [ly.get(k) for k in ("E_p", "E_z", "nu_p", "nu_zp", "G_zp", "S_xy",
                                                                             "S_z", "S_shear")],
                          [s["id"] for s in layer_sweep(p, d)]]
    if d["kind"] in NEED:
        core.update(thermal=d.get("thermal"), reference_C=d.get("reference_C"))
    return H("fea", st.keys(p, rev)["geometry"], core, numbers, _engine_tag(st.cfg))


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except (OSError, ValueError):
        return None


def _write(path: Path, data) -> None:
    from .. import fsutil
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, default=float), encoding="utf-8")
    fsutil.replace(tmp, path)


def _log(st, p, sid) -> list:
    return _read(_dir(st, p, sid) / "log.json") or []


def _running_job(st, pid: str, sid: str):
    for j in st.jobs.values():
        if j.get("kind") == "strength" and j.get("project") == pid and j.get("study") == sid and j.get("state") == "running":
            return j
    return None


def state(st, p: dict, sid: str) -> dict:
    """One study's state: never | current | stale | failed | running | unavailable, with its headline when there is a
    result and, when stale, the revision the newest result describes."""
    d = get(p, sid)
    out = {"id": sid, "name": d["name"], "kind": d["kind"], "defined_on_rev": d.get("rev")}
    try:
        k = key(st, p, d)
    except Exception as e:                               # noqa: BLE001 - e.g. no material: the study cannot be keyed
        out.update({"state": "unavailable", "why": str(e), "hint": getattr(e, "hint", "")})
        return out
    out["key"] = k
    job = _running_job(st, p["id"], sid)
    if job is None and active(p["id"], sid) is not None:         # solved now by a run outside a strength job (the Bench)
        jid = active(p["id"], sid)
        job = (st.jobs.get(jid) if jid else None) or {"id": jid or None}
    res = _read(_dir(st, p, sid) / f"{k}.json")
    fail = _read(_dir(st, p, sid) / f"{k}.failed.json")
    log = [x for x in _log(st, p, sid) if x.get("ok")]
    if job is not None:
        out.update({"state": "running", "job": job["id"], "progress": (job.get("steps") or [{}])[0].get("progress")})
    elif res is not None:
        out.update({"state": "current", "rev": res.get("rev"), "headline": res.get("headline"), "evidence": res.get("evidence"),
                    "converged": res.get("converged"), "ts": res.get("ts")})
    elif fail is not None:
        out.update({"state": "failed", "error": fail.get("error"), "rev": fail.get("rev")})
    elif log:
        last = log[-1]
        old = _read(_dir(st, p, sid) / f"{last['key']}.json") or {}
        out.update({"state": "stale", "last_rev": last.get("rev"), "last_key": last.get("key"),
                    "headline": old.get("headline"), "evidence": old.get("evidence"),
                    "why": f"The stored result describes revision {last.get('rev')} with the inputs of that run; the "
                           "geometry, the material's values, the loads or the engine changed since. Run it again."})
    else:
        out["state"] = "never"
    if out["state"] in ("never", "stale", "failed") and python(st.cfg) is None:
        # it cannot run here: said as its state, so the row offers the install and never a Run that fails
        out.update({"state_before": out["state"], "state": "unavailable", "why": HOW_TO_GET, "unavailable": HOW_TO_GET})
    return out


def listing(st, p: dict) -> list:
    return [state(st, p, d["id"]) for d in definitions(p)]


def result(st, p: dict, sid: str, stale_ok: bool = True) -> dict:
    """The stored result of a study with its state. When the head's result is missing and stale_ok, the newest stored
    one, marked stale with the revision it describes."""
    s = state(st, p, sid)
    out = {"study": get(p, sid), "state": s}
    k = s.get("key") if s["state"] == "current" else (s.get("last_key") if stale_ok and s["state"] == "stale" else None)
    if k:
        out["result"] = _read(_dir(st, p, sid) / f"{k}.json")
        out["result_key"] = k
        if s["state"] == "stale" and out["result"] is not None:
            out["result"]["stale"] = True
            out["result"]["evidence"] = f"{out['result'].get('evidence')}, stale: describes revision {s.get('last_rev')}"
    return out


def field(st, p: dict, sid: str) -> dict:
    """The field data of the head's result (what the viewport colours): see docs/STRENGTH.md, "Field data"."""
    s = state(st, p, sid)
    if s["state"] != "current":
        raise _err(f"The study has no current result (state: {s['state']}).", "Run it first; a stale field is not drawn.",
                   status=409)
    f = _read(_dir(st, p, sid) / f"{s['key']}.field.json")
    if f is None:
        raise _err("The result has no field data.", status=404)
    return f


def field_path(st, p: dict, sid: str) -> Path | None:
    s = state(st, p, sid)
    f = _dir(st, p, sid) / f"{s.get('key')}.field.json"
    return f if s["state"] == "current" and f.is_file() else None


# ---- running ---------------------------------------------------------------------------------------------------

def singular_tail(r: dict) -> str:
    """The singular zones whose stress the verdict leaves out, said in the headline (not only in the record): a
    reader of the headline alone must know the peak excludes them."""
    zones = r.get("singularities") or []
    if not zones:
        return ""
    labels = sorted({z.get("label") or z.get("kind") for z in zones})
    rz = max(float(z.get("left_out_within_mm") or 0) for z in zones)
    return (f"; stress within {rz:.3g} mm of {len(zones)} singular zone{'s' if len(zones) > 1 else ''} ("
            + ", ".join(labels) + ") left out")


def headline(d: dict, r: dict) -> str:
    return _headline(d, r) + (singular_tail(r) if r.get("kind") == "static" else "")


def _headline(d: dict, r: dict) -> str:
    if r["kind"] == "thermal":
        tail = "" if r.get("converged") else " (not converged)"
        return (f"{r['t_min_C']:.4g} to {r['t_max_C']:.4g} °C; {r['heat_through_W']:.4g} W through the part{tail}")
    if r["kind"] == "static":
        if not r.get("converged"):
            return "not converged: " + (r.get("not_converged_because") or "")
        if r.get("thermal"):
            sf = r.get("safety_factor")
            head = f"safety factor {sf['value']:.2f} (at least {sf['low']:.2f})" if sf else "no safety factor (no yield strength)"
            return (f"{head}; peak von Mises {r['peak_von_mises_MPa']:.3g} MPa ± "
                    f"{100 * (r['discretisation_error']['stress'] or 0):.1f} % at {r['thermal']['t_min_C']:.4g} to "
                    f"{r['thermal']['t_max_C']:.4g} °C, max displacement {r['max_displacement_mm']:.3g} mm")
        err = 100 * (r["discretisation_error"]["stress"] or 0)
        sf = r.get("safety_factor")
        head = f"safety factor {sf['value']:.2f} (at least {sf['low']:.2f})" if sf else "no safety factor (no yield strength)"
        if r.get("layers"):
            lay = r["layers"]
            gov = {"across_layers": "across the layers", "in_plane": "in the layers",
                   "interlayer_shear": "in shear between the layers"}.get(lay.get("governing"), "")
            head = (head if sf else "no safety factor (no strength sourced)") + \
                (f" {gov}" if sf and gov else "") + f", printed {lay.get('orientation_label') or 'as set'}"
        if sf and "max_principal" in ((r.get("criterion") or {}).get("used") or []):
            head += f" by the largest principal stress ({r.get('peak_max_principal_MPa', 0):.3g} MPa; brittle)"
        if r.get("governing_case"):
            head += f", load case “{r['governing_case']['name']}” governs (of {len(r.get('load_cases') or [])})"
        return (f"{head}; peak von Mises {r['peak_von_mises_MPa']:.3g} MPa ± {err:.1f} %, "
                f"max displacement {r['max_displacement_mm']:.3g} mm")
    if r["kind"] == "modal":
        f = r["frequencies_Hz"]
        tail = "" if r.get("converged") else " (not converged)"
        return "natural frequencies " + ", ".join(f"{x:.4g}" for x in f[:4]) + (" ..." if len(f) > 4 else "") + " Hz" + tail
    tail = "" if r.get("converged") else " (not converged)"
    return f"buckles at {r['load_factor']:.3g} x the loads{tail}"


def _engine_spec(d: dict, prep: dict, mats: dict) -> dict:
    picks = iter(prep["picks"])

    def refs(faces):
        out = []
        for _ in faces:
            pk = next(picks)
            out.append({"samples": pk["samples"], "area": pk["area"], "_pick": pk})
        return out
    fixtures, loads = [], []
    for f in d["fixtures"]:
        rs = refs(f["faces"])
        item = {"type": f["type"], "faces": rs}
        if f["type"] == "hold":
            item["directions"] = f["directions"]
        if f["type"] == "displacement":
            item["vector"] = f["vector"]
        if f["type"] == "spring":
            total = f.get("stiffness_N_mm") is not None or f.get("stiffness_tangent_N_mm") is not None
            item.update(k_normal=f.get("stiffness_N_mm" if total else "k_N_mm3") or 0.0,
                        k_tangent=f.get("stiffness_tangent_N_mm" if total else "k_tangent_N_mm3") or 0.0, total=total)
        if f["type"] == "pin":
            bad = [r["_pick"] for r in rs if r["_pick"]["type"] != "cylinder"]
            if bad:
                raise _err(f"A pin needs a cylindrical face (a hole or a shaft); the face at {bad[0]['at']} is a "
                           f"{bad[0]['type']}.", "Use a roller on a flat face, or pick the wall of the hole.")
            item["axis"] = rs[0]["_pick"]["axis"]
        fixtures.append(item)
    def engine_loads(lds):
        out = []
        for ld in lds:
            if ld["type"] == "gravity":
                out.append({"type": "gravity", "vector": ld["vector"]})
                continue
            item = {k: v for k, v in ld.items() if k not in ("faces", "faces_b")}
            item["faces"] = refs(ld["faces"])
            if ld["type"] == "preload":
                item["faces_b"] = refs(ld["faces_b"])
            if ld["type"] == "bearing":
                bad = [r["_pick"] for r in item["faces"] if r["_pick"]["type"] != "cylinder"]
                if bad:
                    raise _err(f"A bearing load needs a cylindrical face (a bore, or a shaft); the face at "
                               f"{bad[0]['at']} is a {bad[0]['type']}.", "Pick the wall of the hole the pin sits in.")
                item.setdefault("axis", item["faces"][0]["_pick"]["axis"])
            out.append(item)
        return out
    loads = engine_loads(d["loads"])
    cases = [{"name": c["name"], "loads": engine_loads(c["loads"])} for c in d.get("load_cases") or []]
    conditions = []
    for c in d.get("thermal") or []:
        conditions.append({**{k: v for k, v in c.items() if k != "faces"}, "faces": refs(c["faces"])})
    for group in fixtures + loads + [x for c in cases for x in c["loads"]] + conditions:
        for k in ("faces", "faces_b"):
            for r in group.get(k) or []:
                r.pop("_pick", None)
    materials = []
    for part in prep["parts"]:
        m = material_mod.engine_material(mats[part["id"]])
        materials.append({**m, "centre": part["centre"], "part": part["id"]})
    spec = {"kind": ENGINE_KIND.get(d["kind"], d["kind"]), "materials": materials, "fixtures": fixtures, "loads": loads,
            "mesh": dict(d.get("mesh") or {})}
    if cases:
        spec["load_cases"] = cases
    if d["kind"] in NEED:
        spec["thermal"] = {"reference": d.get("reference_C", 20.0), "conditions": conditions}
    if d.get("modes"):
        spec["modes"] = d["modes"]
    if d.get("layers"):
        ly = next(iter(mats.values()))["layers"]
        spec["layers"] = {"id": ly["orientation"], "sweep": d.get("_sweep") or []}
    return spec


def check_bonding(d: dict, prep: dict) -> dict | None:
    """Parts are bonded only where they touch. A group of parts with a gap to the rest is not bonded to it, and
    contact across a gap is not modelled: a study that needs supports refuses when a group has none (it would float),
    and every result names which parts are bonded and which are not."""
    b = prep.get("bonding")
    if not b:
        return None
    fixed_parts = set()
    picks = iter(prep["picks"])
    for f in d.get("fixtures") or []:
        for _ in f["faces"]:
            fixed_parts.add(next(picks)["part"])
    out = {**b, "note": ("Parts are bonded where they touch (glued, a shared mesh), and only there: "
                         + ("; ".join(f"{a} with {c}" for a, c in b["pairs"]) if b["pairs"] else "no two parts touch")
                         + ". Contact (sliding, opening, closing a gap) is not modelled.")}
    if len(b["groups"]) > 1:
        out["note"] += (" Not bonded to each other, with a gap between them: " +
                        " | ".join(", ".join(g) for g in b["groups"]) + ".")
        if d["kind"] in ("static", "buckling", "thermal_stress"):
            loose = [g for g in b["groups"] if not fixed_parts & set(g)]
            if loose:
                raise _err("Part" + ("s " if sum(len(g) for g in loose) > 1 else " ") +
                           ", ".join(x for g in loose for x in g) + " touch no part that is held, so nothing holds "
                           "them: they are not bonded across a gap, and contact is not modelled. Nothing was solved.",
                           "Close the gap in the design (parts are bonded where they touch), hold those parts with a "
                           "support of their own, or study them apart.", kind="not_bonded")
    return out


def _picks(d: dict) -> list:
    out = []
    for f in d["fixtures"]:
        out.extend(f["faces"])
    for ld in d["loads"] + [x for c in d.get("load_cases") or [] for x in c["loads"]]:
        out.extend(ld.get("faces") or [])
        out.extend(ld.get("faces_b") or [])
    for c in d.get("thermal") or []:
        out.extend(c["faces"])
    return [{"at": x["at"]} for x in out]


def _spawn(py: Path, work: Path, on_progress, cancelled, module: str = "form.fea.run", timeout_s: float = TIMEOUT_S) -> int:
    from .. import engines
    cmd = [str(py), "-m", module, str(work)]
    env = engines.child_env({"OMP_NUM_THREADS": str(max(1, min(8, (os.cpu_count() or 2) // 2)))})
    if Path(py) == Path(sys.executable):              # a developer's environment: this Python, as it is
        env = {**os.environ, "PYTHONPATH": str(engines.src_root()) + os.pathsep + os.environ.get("PYTHONPATH", "")}
    kw = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if os.name == "nt" else {}
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env, **kw)
    err_tail = []

    def drain():
        for line in proc.stderr:
            err_tail.append(line)
            del err_tail[:-40]
    threading.Thread(target=drain, daemon=True).start()

    def pump():
        for line in proc.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if isinstance(ev, dict) and "progress" in ev:
                on_progress(ev)
    t = threading.Thread(target=pump, daemon=True)
    t.start()
    t0 = time.time()
    while proc.poll() is None:
        if cancelled():
            (work / "cancel").write_text("1", encoding="utf-8")
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
            return -1
        if time.time() - t0 > timeout_s:
            proc.kill()
            proc.wait(timeout=10)
            return -2
        time.sleep(0.1)
    t.join(timeout=2)
    for pipe in (proc.stdout, proc.stderr):
        try:
            pipe.close()
        except OSError:
            pass
    if proc.returncode not in (0, 1, 2) or not (work / "result.json").is_file():
        (work / "stderr.txt").write_text("".join(err_tail), encoding="utf-8")
    return proc.returncode


_ACTIVE: dict = {}                                       # (project, study) -> the job solving it ("" when none named)
_ACTIVE_LOCK = threading.Lock()


def active(pid: str, sid: str):
    """The job id solving this study in this process now ("" for a run with no job), or None."""
    with _ACTIVE_LOCK:
        return _ACTIVE.get((pid, sid))


def run(st, pid: str, sid: str, force: bool = False, on_progress=None, cancelled=None, job_id: str = "") -> dict:
    """Run a study now, in this thread, and store its result. Returns result(). A result already stored under the
    head's key is returned as it is unless force. One solve of a study at a time: a second one while it is being
    solved is refused (both would write the same work folder, and the second deleted the first's)."""
    with _ACTIVE_LOCK:
        if (pid, sid) in _ACTIVE:
            raise _err("This study is already being solved.", "Wait for that run to finish, or stop it.", status=409,
                       kind="running")
        _ACTIVE[(pid, sid)] = job_id or ""
    try:
        cached = _run(st, pid, sid, force, on_progress, cancelled)
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE.pop((pid, sid), None)
    # read once it no longer counts as being solved, so the state is the stored result's
    out = result(st, st.load(pid), sid)
    return {**out, "cached": True} if cached else out


def _run(st, pid: str, sid: str, force: bool = False, on_progress=None, cancelled=None) -> bool:
    """Solve and store (run() holds the one-solve-at-a-time guard). True when a result was already stored."""
    p = st.load(pid)
    d = get(p, sid)
    on_progress = on_progress or (lambda ev: None)
    cancelled = cancelled or (lambda: False)
    rev = st.rev(p)
    mats = materials_for(st, p, d)
    k = key(st, p, d)
    base = _dir(st, p, sid)
    if not force and (base / f"{k}.json").is_file():
        return True                                      # stored under the head's key already
    py = python(st.cfg)
    if py is None:
        raise _err("The strength solver is not installed, so the study was not run. No result was made up.", HOW_TO_GET,
                   status=409, kind="unavailable")
    work = base / f"{k}.work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    def fail(err: dict):
        _write(base / f"{k}.failed.json", {"error": err, "rev": rev["n"], "ts": time.time()})
        _append_log(st, p, sid, k, rev["n"], False)
        shutil.rmtree(work, ignore_errors=True)
    try:
        on_progress({"progress": "Preparing the solid", "fraction": 0.0})
        prep = st._k("fea_prepare", timeout=300, key=st.keys(p)["geometry"], recipe_id=st.rid(p), values=rev["values"],
                     out_step=str(work / "solid.step"), picks=_picks(d), p=p)
        if prep.get("error"):
            raise _err(prep["error"])
        bond = check_bonding(d, prep)
        spec = _engine_spec({**d, "_sweep": layer_sweep(p, d)} if d.get("layers") else d, prep, mats)
        if spec["kind"] == "static":                  # a second solver on the same mesh, when one is installed (ccx.py)
            from . import ccx
            spec["cross_check"] = {"ccx": ccx.find(st.cfg)}
        _write(work / "job.json", {"step": prep["step"], "spec": spec})
        code = _spawn(py, work, on_progress, cancelled)
        if code == -1:
            shutil.rmtree(work, ignore_errors=True)
            raise _err("Cancelled. No result was stored.", status=409, kind="cancelled")
        if code == -2:
            raise _err(f"The study did not finish in {TIMEOUT_S} s and was stopped.", "Give it a coarser start: mesh.h0.")
        out = _read(work / "result.json")
        if out is None:
            tail = (_read_text(work / "stderr.txt") or "")[-800:]
            raise _err("The solver stopped without a result." + (f" Its last words: {tail}" if tail else ""),
                       "Check the engine in Settings, Modules.", status=500, kind="engine")
        if out.get("error"):
            e = out["error"]
            if e.get("kind") == "cancelled":
                shutil.rmtree(work, ignore_errors=True)
                raise _err("Cancelled. No result was stored.", status=409, kind="cancelled")
            raise _err(e.get("message", "The study failed."), e.get("hint", ""), status=422, kind=e.get("kind"))
    except Exception as e:
        if getattr(e, "extra", {}).get("kind") != "cancelled":
            pub = e.public() if hasattr(e, "public") else {"message": f"{type(e).__name__}: {e}"}
            fail(pub if isinstance(pub, dict) else {"message": str(e)})
        raise
    out.update({
        "id": sid, "name": d["name"], "key": k, "rev": rev["n"], "ts": time.time(), "wall_seconds": round(time.time() - t0, 2),
        "definition": {x: d.get(x) for x in ("kind", "fixtures", "loads", "modes", "mesh", "thermal", "reference_C", "layers",
                                             "load_cases", "criterion") if x in d},
        "materials": {pid_ or "design": {x: m.get(x) for x in ("name", "key", "kind", "E", "nu", "density", "yield", "uts", "ucs",
                                                                "k", "cte", "strength_basis", "sources", "notes", "knockdown",
                                                                "brittle", "criterion", "criterion_why")}
                      for pid_, m in mats.items()},
        "units": {"E": "MPa", "yield": "MPa", "density": "kg/m3", "length": "mm", "force": "N", "stress": "MPa",
                  "k": "W/(m K)", "cte": "1/K", "temperature": "deg C", "heat": "W"},
        "faces": [{x: pk.get(x) for x in ("at", "part", "feature", "type", "area", "radius")} for pk in prep["picks"]],
        "frame": "assembled" if prep["assembled"] else "as built",
    })
    if bond is not None:
        out["bonding"] = bond
        if isinstance(out.get("mesh"), dict):
            out["mesh"]["bonded"] = bool(bond["pairs"])
            out["mesh"]["bonded_pairs"] = bond["pairs"]
        out["assumptions"] = [a for a in out.get("assumptions") or [] if "bonded where they touch" not in a] + [bond["note"]]
    notes = [n for m in mats.values() for n in m.get("notes") or []]
    if notes:
        out["material_notes"] = sorted(set(notes))
    sf = out.get("safety_factor")
    if d.get("layers") and out.get("layers"):
        from .. import analysis
        ml_ = next(iter(mats.values()))["layers"]
        lay = out["layers"]
        lay.update({"orientation": ml_["orientation"], "orientation_label": analysis.orientation_label(ml_["orientation"]),
                    "follows_print_setup": d["layers"]["orientation"] == "setup",
                    "material": {k: ml_.get(k) for k in ("how_known", "knockdown", "assumed", "notes")},
                    "evidence": out["evidence"] + ("; assumed: " + ", ".join(ml_["assumed"]) if ml_.get("assumed") else "")})
        for r_ in lay.get("by_orientation") or []:
            if analysis.valid_orientation(r_.get("id")):
                r_["label"] = analysis.orientation_label(r_["id"])
        if sf:
            words = {"across_layers": "tension across the layers against the Z strength",
                     "in_plane": "von Mises stress against the in-plane strength",
                     "interlayer_shear": "shear between the layers against the shear strength given"}
            sf["against"] = words.get(sf.get("against"), sf.get("against"))
            sf["strength_source"] = {"design": ml_["how_known"].get({"across_layers": "S_z", "in_plane": "S_xy",
                                                                     "interlayer_shear": "S_shear"}.get(lay.get("governing")))}
    elif sf:
        basis = sorted({("the largest principal stress against the ultimate tensile strength"
                         + (", the smallest against the compressive strength" if m.get("ucs") else
                            " (no compressive strength given: the tensile one is used in compression too, which is "
                            "on the safe side)") + "; brittle: " + str(m.get("criterion_why") or ""))
                        if m.get("criterion") == "max_principal" else (m.get("strength_basis") or "yield strength")
                        for m in mats.values()})
        sf["against"] = "; ".join(basis)
        sf["strength_source"] = {pid_ or "design": (m.get("sources") or {}).get("uts" if m.get("criterion") == "max_principal"
                                                                                and (m.get("sources") or {}).get("uts")
                                                                                else "yield")
                                 for pid_, m in mats.items()}
    out["headline"] = headline(d, out)
    out["how_known"] = (f"{out['evidence']}: {out['model']}; mesh of {out['mesh']['tets']:,} quadratic tetrahedra "
                        f"({out['mesh']['unknowns']:,} unknowns, mean size {out['mesh']['h_mean_mm']:g} mm); "
                        f"{len(out['convergence']['levels'])} refinements. Not a test of the made part.")
    fld = _read(work / "field.json")
    if fld is not None:
        fld.update({"study": sid, "key": k, "rev": rev["n"], "kind": d["kind"], "frame": out["frame"],
                    "evidence": out["evidence"]})
        _write(base / f"{k}.field.json", fld)
    _write(base / f"{k}.json", out)
    (base / f"{k}.failed.json").unlink(missing_ok=True)
    _append_log(st, p, sid, k, rev["n"], True)
    shutil.rmtree(work, ignore_errors=True)
    _prune(st, p, sid, keep=k)
    try:
        st.activity(pid, "study", f"{d['name']}: {out['headline']} [{out['evidence']}]", by="engine")
    except Exception:                                    # noqa: BLE001 - the feed is not the record
        pass
    return False


def pick_static(p: dict, sid="") -> str | list:
    """The static study a search uses as its strength constraint: the one named, else the design's only one. A list
    of ids: those studies together, as load cases (the constraint reads the lowest safety factor)."""
    if isinstance(sid, (list, tuple)):
        if not 1 <= len(sid) <= 12:
            raise _err("study=[...] names one to twelve static studies.")
        return [pick_static(p, str(x)) for x in sid] if len(sid) > 1 else pick_static(p, str(sid[0]))
    if sid:
        d = get(p, sid)
        if d["kind"] != "static":
            raise _err(f"Study “{sid}” is a {KIND_LABEL[d['kind']]} study; a strength constraint needs a static one.")
        return sid
    statics = [d for d in definitions(p) if d["kind"] == "static"]
    if not statics:
        raise _err("The design has no static strength study, so there is nothing for fea.safety_factor to be read from.",
                   "Define one first with strength_study (the faces that are held, the faces that are loaded, the "
                   "material); the search then solves it on its candidates.")
    if len(statics) > 1:
        raise _err("The design has several static studies; say which one the constraint is read from.",
                   "study=\"<id>\": " + ", ".join(f"{d['id']} ({d['name']})" for d in statics))
    return statics[0]["id"]


def evaluate(st, p: dict, sid: str, values: dict, budget_s: float = 45.0, rid: str | None = None, cancelled=None,
             mesh: dict | None = None) -> dict:
    """Solve a study on candidate parameter values (not a revision): the engine's result, stored nowhere. The picked
    points are the study's own; a candidate on which a point no longer lands on a face raises StudioError.
    rid: a design source other than the head's (an edit that is not saved yet); values are then the whole set.
    mesh: mesh options that replace the study's own for this solve."""
    d = get(p, sid)
    mats = materials_for(st, p, d)
    py = python(st.cfg)
    if py is None:
        raise _err("The strength solver is not installed, so the constraint cannot be checked. Nothing was made up.",
                   HOW_TO_GET, status=409, kind="unavailable")
    vals = dict(values) if rid else {**st.rev(p)["values"], **{k: float(v) for k, v in (values or {}).items()}}
    rid = rid or st.rid(p)
    work = _dir(st, p, sid) / f"candidate-{uuid.uuid4().hex[:8]}.work"
    work.mkdir(parents=True, exist_ok=True)
    try:
        prep = st._k("fea_prepare", timeout=300, key="pv-" + H(rid, vals), recipe_id=rid, values=vals,
                     out_step=str(work / "solid.step"), picks=_picks(d), p=p)
        if prep.get("error"):
            raise _err(prep["error"])
        check_bonding(d, prep)
        spec = _engine_spec({**d, "_sweep": []} if d.get("layers") else d, prep, mats)
        spec["mesh"] = {**spec.get("mesh", {}), "budget_s": min(float(spec.get("mesh", {}).get("budget_s", budget_s)), budget_s),
                        **(mesh or {})}
        _write(work / "job.json", {"step": prep["step"], "spec": spec})
        from .. import taskstore
        code = _spawn(py, work, lambda ev: None, cancelled or taskstore.cancelled)
        if code == -1:
            raise _err("Cancelled.", status=409, kind="cancelled")
        out = _read(work / "result.json")
        if out is None:
            raise _err("The solver stopped without a result.", status=500, kind="engine")
        if out.get("error"):
            raise _err(out["error"].get("message", "The study failed."), out["error"].get("hint", ""), status=422,
                       kind=out["error"].get("kind"))
        out["volume_mm3"] = prep.get("volume_mm3")
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _append_log(st, p, sid, k, rev, ok) -> None:
    with st.lock(p["id"]):
        entries = _log(st, p, sid)
        entries.append({"key": k, "rev": rev, "ts": time.time(), "ok": bool(ok)})
        _write(_dir(st, p, sid) / "log.json", entries[-60:])


def _prune(st, p, sid, keep: str, n: int = 6) -> None:
    """Keep the newest few results of a study (each a few hundred kB with its field)."""
    base = _dir(st, p, sid)
    files = sorted((f for f in base.glob("*.json") if f.name not in ("log.json",) and not f.name.endswith((".field.json", ".failed.json"))),
                   key=lambda f: f.stat().st_mtime, reverse=True)
    for f in files[n:]:
        if f.stem != keep:
            f.unlink(missing_ok=True)
            (base / f"{f.stem}.field.json").unlink(missing_ok=True)


def start(st, pid: str, sid: str, force: bool = False) -> dict:
    """Run a study in the background. Returns the job ({"id", "state", ...} in Studio.jobs: get_job waits for it,
    cancel_job stops it). A study that is already running returns its job."""
    from .. import taskstore
    p = st.load(pid)
    d = get(p, sid)
    running = _running_job(st, pid, sid)
    if running is not None:
        return running
    other = active(pid, sid)
    if other is not None:                                # solved now from the Bench: its job, not a second solve
        j = st.jobs.get(other) if other else None
        if j is not None:
            return j
        raise _err("This study is already being solved.", "Wait for that run to finish.", status=409, kind="running")
    materials_for(st, p, d)                              # refuse now what cannot run: no material, no engine
    if python(st.cfg) is None:
        raise _err("The strength solver is not installed, so the study was not run. No result was made up.", HOW_TO_GET,
                   status=409, kind="unavailable")
    step = {"node": "strength", "label": f"{KIND_LABEL[d['kind']].capitalize()} study: {d['name']}", "state": "running",
            "progress": {"label": "Queued", "value": 0.0}}
    job = {"id": uuid.uuid4().hex[:10], "project": pid, "kind": "strength", "study": sid, "state": "running",
           "started": time.time(), "steps": [step]}
    st.jobs[job["id"]] = job
    jid = job["id"]

    def on_progress(ev):
        step["progress"] = {"label": ev.get("progress"), "value": ev.get("fraction"), "seconds": ev.get("seconds")}
        st.jobs.save(job)

    def work():
        try:
            r = run(st, pid, sid, force=force, on_progress=on_progress, cancelled=lambda: st.jobs.cancel_requested(jid),
                    job_id=jid)
            step["state"] = "cached" if r.get("cached") else "done"
            job["state"] = "done"
            r = result(st, st.load(pid), sid)            # read again now that the job no longer counts as running
            job["result"] = {"study": sid, "state": r["state"]["state"], "headline": (r.get("result") or {}).get("headline"),
                             "evidence": (r.get("result") or {}).get("evidence"),
                             "converged": (r.get("result") or {}).get("converged")}
        except Exception as e:                           # noqa: BLE001 - the job carries the failure
            cancelled = getattr(e, "extra", {}).get("kind") == "cancelled"
            step["state"] = "cancelled" if cancelled else "failed"
            job["state"] = "cancelled" if cancelled else "failed"
            job["error"] = e.public() if hasattr(e, "public") else {"message": f"{type(e).__name__}: {e}"}
        step.pop("progress", None)
        job["finished"] = time.time()
        st.jobs.save(job)
        st.jobs.clear_cancel(jid)
    taskstore.child("strength", jid, pid, lambda: st.jobs.request_cancel(jid), lambda: job["state"] != "running",
                    lambda: (step.get("progress") or {}).get("label") or step["label"])
    threading.Thread(target=work, daemon=True, name=f"strength-{jid}").start()
    return job
