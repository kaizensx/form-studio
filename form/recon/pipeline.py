"""Mesh to editable CAD, end to end. Kernel worker only (form/kernel.py runs `op_reconstruct`).

    Layer 2  first: the program route (program.py), sketches extruded and lofted between levels read straight off
             the mesh, the rest kept as the mesh's own slices. It is built only when its own prediction says it can
             be enough alone; when it verifies and its Params drive most of the surface, it is the result and the
             slower layers below are not built.
    Layer 0  the mesh as an exact solid                              solid.layer0
    Floor    what is recognised on it becomes features at once (a     mixed.py, patterns.py
             pattern of teeth, planes as thickness, width and level
             dimensions), the rest stays frozen: never 0 % editable when faces were recognised. The program route is
             read again against it when its prediction beats it.
    Layer 1  analytic faces where they fit, frozen facets elsewhere segment.segment + brep.build
    Layer 2  a feature recipe on the Layer 1 solid (tree.py, features.py), compared with the program route

Budget by predicted gain: after the floor, each route gets at most the share of the budget that matches the share of
the surface it could still add (_gain_cap), and a route worth less than MIN_STAGE_S is not started.

Each layer is verified against the mesh before it is offered; the result is the verified layer whose Params drive the
most of the surface ("editable"), and every result says how far it is from the mesh and whether that is within the
tolerance asked for. Nothing is decimated, nothing is repaired without being listed under "repairs". While it runs it
reports progress about every second (a heartbeat repeats the last step while a long one runs).
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import numpy as np

from . import bounded
from . import denoise
from . import mesh as meshmod
from . import verify

LIMITS = [
    "Units are taken as millimetres unless the file says otherwise (3MF does).",
    "Accuracy is measured against the mesh, not against the object it was made from: the mesh's own chord error "
    "and any scan noise are part of the input.",
    "Scan noise is measured (input.noise); when there is any, the sketches are read from a copy with every vertex put "
    "back on its fitted plane, cylinder or cone, and the result is still measured against the mesh as given.",
    "Safe repairs run first and are listed under repairs: sliver triangles hanging off an edge are removed, triangles "
    "facing the wrong way are turned, small holes are filled; a hole wider than half the part or larger than 2 % of "
    "its surface is not guessed, and such a mesh is refused with the route to take instead.",
    "Planes, cylinders, cones, spheres and tori are recognised as such. Smooth regions none of them explains are fitted "
    "with B-spline patches (freeform: smooth CAD within the tolerance, not a dimension you can change); what neither "
    "explains stays as frozen facets.",
    "Layer 2 rebuilds a base (extrusion stack, revolution, or the reconstructed solid kept exactly) and puts holes, "
    "fillets and chamfers back as operations; a feature that does not verify stays in the base and is listed.",
    "A curved surface is accepted when every mesh vertex on it is within the tolerance; a freeform surface that a "
    "simple one approximates within the tolerance is reported as that simple surface.",
    "Editable is the share of the result's surface that its Params make (sketches, extrusions, holes, fillets): "
    "what the mesh's own facets or a kept slice of the mesh make is not editable, however exact it is.",
]

PROGRAM_ENOUGH = 80.0      # % of the surface from its features at which the program route's result is taken alone
PROGRAM_SHARE = 0.25       # of the budget the program route may use; the layers below then get their own full budget
LEARNED = True             # ask the optional learned engine (learned/) for a candidate when it is installed
PROGRAM_SLACK = 25.0       # seconds the program route may run past its share before it is stopped (bounded.py)
LAYER1_SHARE = 0.55        # of the time left after Layer 0 that Layer 1 may use; Layer 2 has the rest
LEARNED_SHARE = 0.3        # of the time left that the optional learned engine may use
FINISH_S = 15.0            # seconds kept back for writing the result (STEP, deviation map, dimension check)
GATE_SHARE = 0.04          # of the budget the critics (gates.py) may use in all, ranking the candidates
GATE_CELLS = 2_000_000     # voxels of the critics' occupancy grid
NOISE_SHARE = 0.05         # of the budget measuring the scan noise and snapping the vertices may use
MIXED = True               # build the floor (mixed.py: recognised features on the exact solid) before the other routes
MIXED_SHARE = 0.3          # of the budget the floor may use
GAIN_K = 1.0               # a route after the floor may use at most its predicted gain (the share of the surface it can
                           # still add to the best so far) times this, of the budget: 10 % to gain, 10 % of the budget
FLOOR_CREDIT = 0.5         # what a share of the surface the floor makes editable counts for, against real features
LAYER_GAIN_K = 0.5         # the same for Layer 1 and the feature search together, which can only make recipes of the
                           # surfaces Layer 1 recognises
MIN_STAGE_S = 8.0          # a route whose predicted worth is less time than this is not started


class Heartbeat:
    """Progress at least every `every` seconds: the last message is sent again (with the time so far) while a long
    step runs, so the app and the agent always see that work goes on. Thread-safe: one lock round every send."""

    def __init__(self, progress, every: float = 1.0):
        self.progress, self.every = progress, every
        self.lock = threading.Lock()
        self.last = None
        self.t0 = self.sent = time.perf_counter()
        self.done = threading.Event()
        self.thread = None
        if progress is not None:
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()

    def say(self, d):
        if self.progress is None:
            return
        with self.lock:
            self.last = dict(d)
            self.sent = time.perf_counter()
            self.progress(d)

    def _run(self):
        while not self.done.wait(0.25):
            with self.lock:
                if self.last is None or time.perf_counter() - self.sent < self.every:
                    continue
                d = dict(self.last)
                d["text"] = f"{self.last.get('text', '')} ({time.perf_counter() - self.t0:.0f} s)"
                d["heartbeat"] = True
                self.sent = time.perf_counter()
                try:
                    self.progress(d)
                except Exception:                       # noqa: BLE001
                    pass

    def stop(self):
        self.done.set()
        if self.thread is not None:
            self.thread.join(timeout=2)


def _step(shape, path: Path) -> None:
    from build123d import Shape, export_step
    export_step(Shape.cast(shape) if not hasattr(shape, "wrapped") else shape, str(path))


def _round(d, n=6):
    return {k: (round(v, n) if isinstance(v, float) else v) for k, v in d.items() if not k.startswith("_")}


def load(path: Path, fill: bool = True, weld_tol: float = 1e-6):
    """Read, weld, inspect. Returns (V, F, input_report, repairs)."""
    T, info = meshmod.read_triangles(path)
    V, F, w = meshmod.weld(T, weld_tol)
    top = meshmod.topology(V, F)
    repairs = []
    if w["dropped_collapsed"] or w["dropped_zero_area"] or w["dropped_duplicate"]:
        repairs.append({"repair": "dropped triangles", "collapsed": w["dropped_collapsed"], "zero_area": w["dropped_zero_area"],
                        "duplicate": w["dropped_duplicate"]})
    if w["merged_near_vertices"]:
        repairs.append({"repair": "welded near vertices", "count": w["merged_near_vertices"], "within_mm": weld_tol})
    large = []
    if not top["closed"] or top["flipped_edges"] or top["volume_mm3"] < 0:
        # every safe repair, each listed (form/meshrepair.py): fins and extra triangles on an edge, orientation, small
        # holes, a mesh that is inside out. A large opening is never guessed: it stays open and the mesh is refused
        from .. import meshrepair
        V, F, more, top = meshrepair.repair(V, F, fill=fill, top=top)
        repairs += more
        large = top.get("large_holes") or []
    report = {**info, "weld": w, "topology": _round(top)}
    if large:
        report["topology"]["large_holes"] = large
    if top["_non_manifold_at"]:
        report["topology"]["non_manifold_at"] = top["_non_manifold_at"]
    return V, F, report, repairs


def reconstruct(path, out_dir, name: str | None = None, tolerance: float = 0.02, layer: int = 2,
                budget_s: float = 240.0, progress=None, fill_holes: bool = True) -> dict:
    """Reconstruct a mesh file as CAD. Writes <name>.step (the best verified layer), <name>_layer0.step (when Layer 0
    is built), <name>_report.json, <name>_deviation.json and, when Layer 2 succeeds, <name>_recipe.py (and the kept
    slices it reads, <name>_kept*.step). Returns the report."""
    beat = Heartbeat(progress)
    try:
        with bounded.session():                         # one warm helper for the bounded steps, started now
            return _reconstruct(path, out_dir, name, tolerance, layer, budget_s, beat.say if progress else None,
                                fill_holes)
    finally:
        beat.stop()


def _reconstruct(path, out_dir, name, tolerance, layer, budget_s, progress, fill_holes) -> dict:
    from . import solid
    t0 = time.perf_counter()
    hard = t0 + float(budget_s)                         # nothing runs past this: the steps that can are bounded
    fin = min(FINISH_S, 0.15 * float(budget_s))         # kept back for writing the result
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = Path(path)
    name = name or path.stem
    say = progress or (lambda d: None)
    say({"stage": "read", "text": f"Reading {path.name}", "fraction": 0.0})
    V, F, inp, repairs = load(path, fill=fill_holes)
    n = len(F)
    if n > 200_000:
        say({"stage": "read", "text": f"{n:,} triangles: this takes a while; nothing is decimated", "fraction": 0.01})
    tol = float(tolerance)
    rep = {"version": 1, "evidence": "computed", "input": inp, "repairs": repairs, "tolerance_mm": tol,
           "budget_s": float(budget_s),
           "layer_requested": int(layer), "layers": {}, "limits": list(LIMITS)}
    mvol = verify.mesh_volume(V, F)
    if not inp["topology"]["closed"]:
        from .. import meshrepair
        rep["error"] = (f"The mesh is not closed ({meshrepair.open_text(inp['topology'])} after the safe repairs), "
                        "so it does not bound a solid.")
        big = inp["topology"].get("large_holes") or []
        if big:
            b = max(big, key=lambda r: r["span_mm"])
            rep["error"] += (f" {len(big)} of its holes are too large to fill without guessing (the largest is "
                             f"{b['span_mm']:g} mm across, {b['area_mm2']:g} mm2, at {b['at']}); the small ones were "
                             "filled and are listed as repairs.")
            rep["hint"] = ("Do not call this again with the same file. Next: import_reference(project, path) to use it "
                           "as a reference to design around, or ask the person ONE question: the wall thickness to give "
                           "the open surface, or a closed export.")
        else:
            rep["hint"] = ("Do not call this again with the same file: the repairs already ran. Next: "
                           "import_reference(project, path) to use it as a reference to design around.")
        rep["next"] = "reference_only"
        return _finish(rep, out, name, t0)

    # scan noise, measured: when there is any, the program route reads a copy of the mesh with every vertex put back
    # on its fitted plane, cylinder or cone (denoise.py); what it builds is verified against the mesh as given
    Vr = V
    if layer >= 2:
        try:
            Vr, nrep = denoise.measure_and_snap(V, F, tol, deadline=time.perf_counter() + NOISE_SHARE * float(budget_s))
        except Exception as e:                          # noqa: BLE001
            Vr, nrep = V, {"error": f"{type(e).__name__}: {e}"[:300]}
        rep["input"]["noise"] = nrep
        if nrep.get("noisy"):
            say({"stage": "read", "text": f"Scan noise about {nrep['noise_mm']:g} mm: reading the surfaces through it",
                 "fraction": 0.02})
    gx = _Gates(V, F, tol, budget_s)

    # Layer 2, the program route, first: built only when its own prediction (program.predicted_share) says it can be
    # enough alone (PROGRAM_ENOUGH); when it verifies and drives most of the surface, it is the result and nothing
    # else is built. Otherwise it stops after reading the slices and is tried again against the floor below
    prog = None
    tp0 = time.perf_counter()
    if layer >= 2:
        prog = _run_program(Vr, V, F, tol, name, out, say, rep, hard, fin, tp0, PROGRAM_SHARE * float(budget_s),
                            float(budget_s), PROGRAM_ENOUGH)
        # the other candidates, one after another, each through the same gates as the program route: verified against
        # the mesh, then the critics (gates.py), then the share of the surface their Params drive (_Gates.better)
        ctx = {"V": V, "F": F, "tol": tol, "name": name, "say": say, "budget_s": budget_s, "rep": rep, "hard": hard,
               "fin": fin, "better": gx.better}
        for key, offer in CANDIDATES:
            try:
                prog = offer(prog, ctx)
            except Exception as e:                      # noqa: BLE001
                rep.setdefault("candidates_failed", []).append({"candidate": key, "error": f"{type(e).__name__}: {e}"[:300]})
        if prog.get("verified") and prog["report"].get("editable_pct", 0.0) >= PROGRAM_ENOUGH \
                and gx.verdict(prog) is not False:
            why = (f"The program route verified first with {prog['report']['editable_pct']:g}% of the surface made by "
                   "its features; the slower layers were not needed.")
            rep["layers"]["0"] = {"skipped": why}
            rep["layers"]["1"] = {"skipped": why}
            rep["gates"] = gx.summary()
            rep["program_seconds"] = round(time.perf_counter() - tp0, 2)
            return _take_program(rep, prog, V, F, mvol, out, name, t0, tol, budget_s)
        rep["program_seconds"] = round(time.perf_counter() - tp0, 2)

    # Layer 0: the mesh as an exact solid is the fallback of every result, and the floor below is built on it
    say({"stage": "layer0", "text": "Building the exact solid", "fraction": 0.3})
    P0 = T0 = c0 = None
    # Layer 0 may use all the time there is
    run0 = bounded.run(_layer0_child, (V, F), timeout_s=hard - 1.0 - time.perf_counter(),
                       progress=lambda d: say({**d, "fraction": 0.3 + 0.05 * d.get("fraction", 0)}))
    if run0["status"] in ("ok", "unbounded"):
        sh0, i0 = run0["value"]
    else:
        sh0, i0 = None, {"error": run0.get("error")}
        _cut(rep, "Layer 0 (the mesh as an exact solid)", run0)
    L0 = {"built": bool(i0.get("solid")), **{k: i0[k] for k in ("valid", "faces", "solids", "volume_mm3", "seconds") if k in i0}}
    if i0.get("solid"):
        P0, T0 = solid.tessellate(sh0, max(tol / 10, 1e-4))
        c0 = verify.compare(V, F, P0, T0)
        L0.update(_round(c0))
        _step(sh0, out / f"{name}_layer0.step")
        L0["step"] = f"{name}_layer0.step"
    else:
        L0["error"] = (f"Layer 0 {i0['error']}." if i0.get("error") else
                       f"Sewing left {i0.get('free_edges', 0)} free edges; the triangles do not close into a solid.")
    rep["layers"]["0"] = L0
    best = ("0", sh0, P0, T0, c0, None) if L0.get("valid") else None

    # The floor (mixed.py): what is recognised on the exact solid becomes features at once (a pattern of teeth, planes
    # as thickness, width and level dimensions), the rest stays frozen. Every route after it is a candidate against
    # it, and each gets time in proportion to what it can still add (_gain_cap): budget by predicted gain
    floor = None
    if layer >= 2 and MIXED and best is not None and c0 is not None and c0["hausdorff_mm"] <= tol:
        floor = _floor(V, F, sh0, tol, name, out, say, hard, fin, budget_s, rep)

    if layer >= 2:
        # the program route again, when its first reading stopped at the prediction and the prediction beats the floor
        pred = prog["report"].get("predicted_pct")
        if pred is not None and not prog.get("source") and float(pred) > _share(floor):
            tp1 = time.perf_counter()
            cap = _gain_cap(floor, budget_s)
            # both readings together keep to the route's share: the second has what the first left of it
            mine = max(0.0, PROGRAM_SHARE * float(budget_s) - float(rep.get("program_seconds") or 0.0))
            again = _run_program(Vr, V, F, tol, name, out, say, rep, hard, fin, tp1,
                                 min(mine, cap), float(budget_s), _floor_pct(floor),
                                 gain=_gain(floor))
            rep["program_seconds"] = round(rep.get("program_seconds", 0.0) + time.perf_counter() - tp1, 2)
            if gx.better(again, prog):
                prog = again
        if floor is not None and floor.get("verified") and _floor_better(floor, prog):
            floor["report"]["also_tried"] = [{k: prog["report"].get(k) for k in (
                "method", "verified", "hausdorff_mm", "editable_pct", "predicted_pct", "error")
                if prog["report"].get(k) is not None}]
            prog = floor

    # A spur gear is recognised from the mesh itself (gears.py); when its parametric gear is within the tolerance,
    # it is the result and the surface-by-surface layer is not needed
    gear = None
    if layer >= 2 and best is not None:
        gear = _gear(V, F, tol, name, say)
        if gear is not None and gear.get("verified"):
            rep["layers"]["1"] = {"skipped": "A parametric gear was found and verified against the mesh first (Layer 2)."}

    # what Layer 1 and the feature search may still add over the best so far, as time (budget by predicted gain)
    held = prog if (prog or {}).get("verified") else floor
    held = held if (held or {}).get("verified") else None
    # without a verified result in hand nothing is predicted: Layer 1 and the feature search have the time there is
    cap2 = LAYER_GAIN_K / GAIN_K * _gain_cap(held, budget_s) if layer >= 2 and held else float("inf")
    if layer >= 2 and cap2 < MIN_STAGE_S and not (gear and gear.get("verified")):
        rep["layers"]["1"] = {"skipped": f"Layer 1 and the feature search could add at most "
                                         f"{_gain(held):.3g}% of the surface "
                                         "to the result so far: not worth the time."}

    # Layer 1
    regions = l1shape = None
    tl1 = time.perf_counter()
    if layer >= 1 and best is not None and not (gear and gear.get("verified")) and \
            not (layer >= 2 and cap2 < MIN_STAGE_S):
        say({"stage": "layer1", "text": "Finding planes, cylinders, cones, spheres and tori", "fraction": 0.6})
        lim = min(LAYER1_SHARE * _left(hard, fin), 0.6 * cap2)
        run1 = bounded.run(_layer1, (V, F, tol), {"budget_s": max(5.0, 0.4 * lim)}, timeout_s=lim,
                           progress=lambda d: say({**d, "fraction": 0.6 + 0.2 * d.get("fraction", 0)}))
        if run1["status"] in ("ok", "unbounded"):
            got = run1["value"]
            for r in got.get("regions") or []:          # surfaces cached on a fit do not cross the process boundary
                if r.prim is not None and "_geom" in r.prim.p and r.prim.p["_geom"] is None:
                    del r.prim.p["_geom"]
        else:
            got = {"report": {"error": f"Layer 1 {run1.get('error')}; Layer 0 is the result."}}
            _cut(rep, "Layer 1 (planes, cylinders, cones, spheres, tori and B-spline patches)", run1)
        rep["layers"]["1"] = got["report"]
        if got.get("shape") is not None:
            regions = got["regions"]
            l1shape = got["shape"]
            if got["cmp"]["hausdorff_mm"] <= tol or best is None:
                best = ("1", got["shape"], got["P"], got["T"], got["cmp"], regions)
            else:                                       # outside the tolerance: Layer 0 stays the better answer
                rep["layers"]["1"]["note"] = (f"{got['cmp']['hausdorff_mm']:.4g} mm from the mesh, more than the {tol:g} mm "
                                              "asked for: Layer 0 stays the result below it.")

    # Layer 2
    recipe = None
    prog_wins = False
    refs = []
    ref_paths = {}
    if gear is not None and gear.get("verified"):
        recipe = gear["source"]
        (out / f"{name}_recipe.py").write_text(recipe, encoding="utf-8")
        rep["layers"]["2"] = {**gear["report"], "file": f"{name}_recipe.py", "driven_by_params_pct": 100.0}
        best = ("2", gear["shape"], gear["P"], gear["T"], gear["cmp"], None)
    elif layer >= 2 and regions is not None and (held or {}).get("verified") and \
            float(rep["layers"]["1"].get("parametric_area_pct") or 0.0) <= _share(held):
        rep["layers"]["2"] = {"method": "feature tree", "skipped": (
            f"Layer 1 recognised {rep['layers']['1'].get('parametric_area_pct'):g}% of the surface, not more than the "
            f"{_share(held):g}% the result in hand makes editable: the feature search was not run.")}
    elif layer >= 2 and regions is not None:
        say({"stage": "layer2", "text": "Looking for features: base, holes, fillets, chamfers, patterns", "fraction": 0.8})
        lim = min(_left(hard, fin), max(0.0, cap2 - (time.perf_counter() - tl1)))
        run2 = bounded.run(layer2, (V, F, regions, l1shape, tol, name, out, rep["layers"]["1"]),
                           {"deadline": time.perf_counter() + 0.85 * lim}, timeout_s=lim,
                           progress=lambda d: say({**d, "fraction": 0.8 + 0.17 * d.get("fraction", 0)}))
        if run2["status"] in ("ok", "unbounded"):
            r2 = run2["value"]
        else:
            r2 = {"report": {"method": "feature tree", "error": f"The feature search {run2.get('error')}"}}
            _cut(rep, "Layer 2's feature search (base, holes, fillets, chamfers, patterns)", run2)
        if gear is not None:
            r2["report"]["also_tried"] = r2["report"].get("also_tried", []) + [
                {k: gear["report"].get(k) for k in ("method", "base", "verified", "hausdorff_mm", "error") if gear["report"].get(k) is not None}]
        if prog is not None and (_floor_better(prog, r2) if prog is floor else gx.better(prog, r2)):
            # the program route (or the floor) is the better answer: it is taken whole below (_take_program)
            prog["report"]["also_tried"] = prog["report"].get("also_tried", []) + [
                {k: r2["report"].get(k) for k in ("method", "base", "verified", "hausdorff_mm", "driven_by_params_pct", "error")
                 if r2["report"].get(k) is not None}]
            r2 = {"report": r2["report"]}
            prog_wins = True
        elif prog is not None:
            r2["report"]["also_tried"] = r2["report"].get("also_tried", []) + [
                {k: prog["report"].get(k) for k in ("method", "verified", "hausdorff_mm", "editable_pct", "error")
                 if prog["report"].get(k) is not None}]
        rep["layers"]["2"] = r2["report"]
        if r2.get("source") and not prog_wins:
            recipe = r2["source"]
            (out / f"{name}_recipe.py").write_text(recipe, encoding="utf-8")
            rep["layers"]["2"]["file"] = f"{name}_recipe.py"
            if r2.get("verified"):
                best = ("2", r2["shape"], r2["P"], r2["T"], r2["cmp"], regions)
                refs = sorted(r2.get("refs") or [])
                ref_paths = dict(r2["refs"]) if isinstance(r2.get("refs"), dict) else {}

    rep["gates"] = gx.summary()
    if prog is not None and prog.get("verified") and (best is None or best[0] != "2" or prog_wins) and \
            (best is None or gx.verdict(prog) is not False):     # a program the critics fail never beats the mesh's faces
        before = rep["layers"]["2"].get("also_tried", []) if isinstance(rep["layers"].get("2"), dict) else []
        mine = prog["report"].get("also_tried", [])
        rep["layers"]["2"] = {**prog["report"], "also_tried": mine + [t for t in before if t not in mine]}
        return _take_program(rep, prog, V, F, mvol, out, name, t0, tol, budget_s)
    if best is None:
        rep["error"] = "No layer produced a valid solid."
        return _finish(rep, out, name, t0)
    lay, shape, P, T, cmp, regs = best
    _step(shape, out / f"{name}.step")
    vol = solid.check(shape)["volume_mm3"]
    # what the surfaces are (Layer 1's split; a gear found first is all recipe), and for a recipe how much of the
    # area its Params drive
    area = rep["layers"]["1"] if lay in ("1", "2") else None
    if lay == "2" and (area or {}).get("skipped"):
        par, ff = 100.0, 0.0
    else:
        par = (area or {}).get("parametric_area_pct", 0.0)
        ff = (area or {}).get("freeform_area_pct", 0.0)
    rep["layer_achieved"] = int(lay)
    rep["result"] = {"layer": int(lay), "step": f"{name}.step", "recipe": f"{name}_recipe.py" if recipe else None,
                     "recipe_references": refs if lay == "2" else [],
                     "recipe_verified": bool(lay == "2"), "volume_mm3": round(vol, 4), "mesh_volume_mm3": round(mvol, 4),
                     "volume_delta_mm3": round(vol - mvol, 4), "volume_delta_pct": round(100 * (vol - mvol) / mvol, 5) if mvol else None,
                     "hausdorff_mm": round(cmp["hausdorff_mm"], 6), "parametric_area_pct": par, "freeform_area_pct": ff,
                     "frozen_area_pct": round(max(0.0, 100.0 - par - ff), 2),
                     "driven_by_params_pct": rep["layers"]["2"].get("driven_by_params_pct") if lay == "2" else 0.0}
    if lay == "2" and recipe:
        _dimensions(rep, recipe, ref_paths, t0, budget_s, say)
    _headline(rep, tol)
    dmap = verify.deviation_map(P, T, cmp["_rec_dev"], tol)
    (out / f"{name}_deviation.json").write_text(json.dumps(dmap), encoding="utf-8")
    rep["result"]["deviation_map"] = f"{name}_deviation.json"
    return _finish(rep, out, name, t0)


def _offer_learned(prog, ctx):
    """The optional learned engine's candidate (learned/), when it is installed and switched on (form/use.py): its own
    child process and time slice."""
    rep, say, hard, fin = ctx["rep"], ctx["say"], ctx["hard"], ctx["fin"]
    if not (LEARNED and _left(hard, fin) > 0 and _learned_installed()):
        return prog
    V, F, tol, name = ctx["V"], ctx["F"], ctx["tol"], ctx["name"]
    from . import learned as _lm
    if _lm.candidate is not _lm.CANDIDATE:              # replaced in this process (a test): run it here
        got_l = {"status": "unbounded", "value": _learned(V, F, tol, name, say)}
    else:
        got_l = bounded.run(_learned_child, (V, F, tol, name),
                            timeout_s=min(LEARNED_SHARE * _left(hard, fin), ctx.get("cap", float("inf"))), progress=say)
    lc = got_l.get("value") if got_l["status"] in ("ok", "unbounded") else None
    if got_l["status"] not in ("ok", "unbounded"):
        _cut(rep, "the learned engine", got_l)
    if lc is None:
        return prog
    rep["learned"] = {"status": "installed", **{k: lc["report"].get(k) for k in (
        "engine", "licence", "verified", "hausdorff_mm", "params", "model_seconds", "seconds", "error")
        if lc["report"].get(k) is not None}}
    if lc.get("verified") and ctx["better"](lc, prog):  # verified and better, or it is never the result
        lc["report"]["also_tried"] = [{k: prog["report"].get(k) for k in (
            "method", "verified", "hausdorff_mm", "editable_pct", "error") if prog["report"].get(k) is not None}]
        rep["learned"]["chosen"] = True
        return lc
    return prog


def _offer_cadfit(prog, ctx):
    """The optional CADFit candidate (cadfit/): off unless its switch is on ([recon] cadfit = true, form/use.py); its
    own time slice and child process."""
    from . import cadfit
    return cadfit.offer(prog, ctx["V"], ctx["F"], ctx["tol"], ctx["name"], ctx["say"], ctx["budget_s"], ctx["rep"],
                        ctx["better"], left_s=min(_left(ctx["hard"], ctx["fin"]), ctx.get("cap", float("inf"))))


# Candidates beside the program route, in order: each gets the best so far and returns it or its own verified, better
# candidate. A new generator (a learned model, a search) is one entry here, and it goes through the same gates.
CANDIDATES = [("learned", _offer_learned), ("cadfit", _offer_cadfit)]


def _against_input(c, V, F, tol):
    """A candidate built from the denoised copy, measured against the mesh as given: its deviation is that one, and it
    is verified only when that is within the tolerance."""
    if not isinstance(c, dict) or c.get("P") is None:
        return c
    rp = c.setdefault("report", {})
    cmp = verify.compare(V, F, c["P"], c["T"])
    if rp.get("hausdorff_mm") is not None:
        rp["hausdorff_to_denoised_mm"] = rp["hausdorff_mm"]
    rp["hausdorff_mm"] = round(cmp["hausdorff_mm"], 6)
    rp["read_from"] = "the denoised copy of the mesh; deviation measured against the mesh as given"
    c["cmp"] = cmp
    if c.get("verified") and cmp["hausdorff_mm"] > tol + 1e-12:
        c["verified"] = False
        rp["error"] = (f"Built from the denoised mesh it is {cmp['hausdorff_mm']:.4g} mm from the mesh as given, more "
                       f"than the {tol:g} mm tolerance.")
    return c


class _Gates:
    """The critics (gates.py) as a ranking step, within GATE_SHARE of the budget in all. A candidate's verdict is
    computed once, when it is compared with another verified one (or before the program route is taken alone), and
    kept in its report under "gates". When the share is spent a verdict is "not run" and counts as no objection."""

    def __init__(self, V, F, tol, budget_s):
        self.V, self.F, self.tol = V, F, tol
        self.share = GATE_SHARE * float(budget_s)
        self.left, self.last = self.share, 0.0
        self.runs, self.skipped = 0, 0

    def verdict(self, c):
        """True (passes), False (a gate failed) or None (not run)."""
        if not isinstance(c, dict) or not c.get("verified") or c.get("P") is None:
            return None
        rp = c.setdefault("report", {})
        if isinstance(rp.get("gates"), dict):
            return rp["gates"].get("passed")
        if self.left < max(0.25, 1.2 * self.last):
            rp["gates"] = {"verdict": "not run: the gates' share of the time budget was spent", "passed": None}
            self.skipped += 1
            return None
        from . import gates
        t = time.perf_counter()
        try:
            g = gates.check(self.V, self.F, c["P"], c["T"], self.tol, cells=GATE_CELLS)
            rp["gates"] = {"verdict": g["verdict"], "passed": bool(g["passed"]), "failed": g["failed"],
                           "occupancy_iou": g["occupancy"]["iou"], "seconds": g["seconds"],
                           "missing_void_mm3": g["occupancy"]["missing_void_mm3"],
                           "openings": g["openings"]["mismatches"][:4]}
        except Exception as e:                          # noqa: BLE001
            rp["gates"] = {"verdict": f"error: {type(e).__name__}: {e}"[:200], "passed": None}
        dt = time.perf_counter() - t
        self.left -= dt
        self.last = dt
        self.runs += 1
        return rp["gates"].get("passed")

    def better(self, a, b) -> bool:
        """_better, with the critics' verdict computed first for two verified candidates."""
        if isinstance(a, dict) and isinstance(b, dict) and a.get("verified") and b.get("verified"):
            self.verdict(a)
            self.verdict(b)
        return _better(a, b)

    def summary(self) -> dict:
        return {"share_s": round(self.share, 2), "spent_s": round(self.share - self.left, 2), "runs": self.runs,
                "not_run": self.skipped}


def _left(hard, fin=FINISH_S) -> float:
    """Seconds left before the budget's end, less what writing the result takes (fin)."""
    return hard - fin - time.perf_counter()


def _cut(rep, what, run):
    """Note a step that the budget (or a crash) cut short: the result is the best found without it."""
    rep.setdefault("cut_short", []).append({"step": what, "status": run["status"], "seconds": run.get("seconds"),
                                            "why": run.get("error")})


def _learned_on() -> bool:
    """The "Use in Form Studio" switch of CAD-Recode (form/use.py): off, it is never asked, installed or not."""
    try:
        from .. import use
        return use.on("recon.learned")
    except Exception:                                   # noqa: BLE001
        return False


def _learned_installed() -> bool:
    try:
        from . import learned
        return _learned_on() and bool(learned.status()["installed"])
    except Exception:                                   # noqa: BLE001
        return False


def _layer0_estimate(n_tris: int) -> float:
    """Seconds Layer 0 takes for this many triangles, about (measured: 2.3 s for 9,480 in the helper)."""
    return 2.0 + n_tris / 4000.0


def _gain(best) -> float:
    """The share of the surface a route could still add to `best` (a verified candidate, or None). The floor's
    pushed faces count FLOOR_CREDIT of a feature each: a later route can still turn them into holes, fillets and
    sketches."""
    if not isinstance(best, dict) or not best.get("verified"):
        return 100.0
    got = _share(best)
    if str(best.get("report", {}).get("method", "")).startswith("mixed"):
        got *= FLOOR_CREDIT
    return max(0.0, 100.0 - got)


def _run_program(Vr, V, F, tol, name, out, say, rep, hard, fin, tstart, share, budget_s, floor_pct, gain=None):
    """The program route in its bounded step: its own deadline `share` seconds from `tstart` (plus slack), not built
    when its prediction is not above `floor_pct`. Returns the candidate (a report with the error when it failed)."""
    allowed = min(share + min(PROGRAM_SLACK, share), _left(hard, fin))
    in_time = min(PROGRAM_SHARE * float(budget_s) + PROGRAM_SLACK, _left(hard, fin))
    if in_time < MIN_STAGE_S:                           # the budget, not the gain, leaves no room for it
        _cut(rep, "the program route (sketches and extrusions)",
             {"status": "not started", "seconds": 0.0, "error": f"only {max(in_time, 0.0):.1f} s were left for it"})
        return {"report": {"method": "sketches and extrusions",
                           "error": f"Not started: {max(in_time, 0.0):.1f} s were left for it"}}
    if allowed < MIN_STAGE_S:
        # its first reading has no floor to gain over (gain is None): then it is the budget itself that is too
        # small for the route's share (a budget of 10 to 16 s crashed here on the missing number)
        why = (f"Not started: it could add at most {gain:.3g}% of the surface to the floor, worth {allowed:.0f} s of "
               f"the budget (less than {MIN_STAGE_S:g} s)") if gain is not None else \
            (f"Not started: its share of a {budget_s:g} s budget is {allowed:.0f} s (less than {MIN_STAGE_S:g} s)")
        rep["program_skipped"] = why
        return {"report": {"method": "sketches and extrusions", "error": why}}
    say({"stage": "layer2", "text": "Reading the part as sketches and extrusions", "fraction": 0.02})
    sb = share / PROGRAM_SHARE                          # the route's deadline is tstart + PROGRAM_SHARE * sb = + share
    if _program is not _PROGRAM:                        # replaced in this process (a test, the bench's "before")
        got = {"status": "unbounded", "value": _program(Vr, F, tol, name, out, say, tstart, sb)}
    else:
        got = bounded.run(_program_child, (Vr, F, tol, name, out, tstart, sb, floor_pct), timeout_s=allowed,
                          progress=lambda d: say({**d, "fraction": 0.02 + 0.28 * d.get("fraction", 0)}))
    prog = got.get("value") if got["status"] in ("ok", "unbounded") else None
    if prog is None:
        prog = {"report": {"method": "sketches and extrusions", "error": f"The program route {got.get('error')}"}}
        _cut(rep, "the program route (sketches and extrusions)", got)
    if Vr is not V:
        prog = _against_input(prog, V, F, tol)
    return prog


def _floor_better(f, c) -> bool:
    """Is the floor `f` a better answer than candidate `c`? Both are checked against the mesh; the floor's editable
    share counts FLOOR_CREDIT (its pushed faces are weaker features than holes, fillets and sketches), and the critics
    (gates.py) do not rank them: the floor is the exact solid with faces that move, nothing for them to catch, so a
    critic's verdict on the other one would decide alone."""
    if not (isinstance(f, dict) and f.get("verified")):
        return False
    if not (isinstance(c, dict) and c.get("verified")):
        return True
    a, b = FLOOR_CREDIT * _share(f), _share(c)
    if round(a, 1) != round(b, 1):
        return a > b
    return float(f["report"].get("hausdorff_mm") or 1e9) < float(c["report"].get("hausdorff_mm") or 1e9)


def _share(c) -> float:
    """The share of the surface a verified candidate's Params make (0 for anything else)."""
    if not isinstance(c, dict) or not c.get("verified"):
        return 0.0
    rp = c.get("report", {})
    return float(rp.get("editable_pct", rp.get("driven_by_params_pct")) or 0.0)


def _floor_pct(floor):
    """The share of the surface the verified floor makes editable (None without one)."""
    return None if not (isinstance(floor, dict) and floor.get("verified")) else _share(floor)


def _gain_cap(best, budget_s) -> float:
    """Seconds a route after `best` is worth: its predicted gain as a share of the budget (GAIN_K)."""
    return GAIN_K * float(budget_s) * _gain(best) / 100.0


def _floor(V, F, sh0, tol, name, out, say, hard, fin, budget_s, rep):
    """The mixed result on Layer 0 (mixed.py) in its own bounded step, within MIXED_SHARE of the budget. Returns the
    candidate (None when it failed) and notes it in the report under "mixed"."""
    say({"stage": "layer2", "text": "Turning what is recognised into features", "fraction": 0.08})
    lim = min(MIXED_SHARE * float(budget_s), _left(hard, fin))
    if lim < MIN_STAGE_S:
        rep["mixed"] = {"error": f"Not started: {lim:.1f} s were left for it"}
        _cut(rep, "the mixed result (recognised features on the exact solid)",
             {"status": "not started", "seconds": 0.0, "error": f"only {lim:.1f} s were left for it"})
        return None
    got = bounded.run(_mixed_child, (V, F, sh0, tol, name, out), {"deadline": time.perf_counter() + 0.8 * lim},
                      timeout_s=lim, progress=lambda d: say({**d, "fraction": 0.08 + 0.2 * d.get("fraction", 0)}))
    if got["status"] not in ("ok", "unbounded") or got.get("value") is None:
        _cut(rep, "the mixed result (recognised features on the exact solid)", got)
        rep["mixed"] = {"error": f"The mixed result {got.get('error')}"}
        return None
    c = got["value"]
    rep["mixed"] = {k: c["report"].get(k) for k in ("verified", "editable_pct", "hausdorff_mm", "params", "face_params",
                                                     "pattern", "budget", "stopped", "seconds", "error")
                    if c["report"].get(k) is not None}
    return c


def _mixed_child(V, F, sh0, tol, name, out, deadline=None, progress=None):
    from . import mixed
    return mixed.recipe(V, F, sh0, tol, name=name, out_dir=out, progress=progress, deadline=deadline,
                        base_doc="Layer 0: the mesh as an exact solid, its coplanar facets merged into planes.")


def _layer0_child(V, F, progress=None):
    from . import solid
    return solid.layer0(V, F, progress=progress)


def _learned_child(V, F, tol, name, progress=None):
    return _learned(V, F, tol, name, progress or (lambda d: None))


def _program_child(V, F, tol, name, out, t0, budget_s, floor_pct=None, progress=None):
    """_program in the bounded child: the plan (only used in this process) is not sent back."""
    got = _program(V, F, tol, name, out, progress or (lambda d: None), t0, budget_s, raw=True, floor_pct=floor_pct)
    got.pop("plan", None)
    return got


def _program(V, F, tol, name, out, say, t0, budget_s, raw=False, floor_pct=None) -> dict:
    """The program route (program.py), within PROGRAM_SHARE of the budget. Never raises."""
    from . import program
    try:
        return program.recipe(V, F, tol, name=name, limit=tol, out_dir=out,
                              progress=say if raw else lambda d: say({**d, "fraction": 0.02 + 0.6 * d.get("fraction", 0)}),
                              deadline=t0 + PROGRAM_SHARE * float(budget_s), floor_pct=floor_pct)
    except Exception as e:                              # noqa: BLE001
        return {"report": {"method": "sketches and extrusions", "error": f"{type(e).__name__}: {e}"[:300]}}


def _learned(V, F, tol, name, say):
    """The learned engine's candidate (learned/), or None when it is not installed. Never raises."""
    try:
        from . import learned
        if not _learned_on() or not learned.status()["installed"]:
            return None
        say({"stage": "layer2", "text": "Asking the learned engine for a sketch program", "fraction": 0.3})
        return learned.candidate(V, F, tol, name=name, limit=tol)
    except Exception as e:                              # noqa: BLE001
        return {"report": {"method": "learned engine", "error": f"{type(e).__name__}: {e}"[:300]}, "verified": False}


_PROGRAM = _program


def _better(a, b) -> bool:
    """Is recipe result a better answer than b: verified first, then the critics' verdict (gates.py: a candidate they
    fail, say one that fills a cavity solid, ranks below every verified one they pass or did not run on), then the
    share of the surface its Params drive, then the distance to the mesh."""
    def key(r):
        rp = r.get("report", {})
        drv = rp.get("editable_pct", rp.get("driven_by_params_pct")) or 0.0
        g = rp.get("gates") if isinstance(rp.get("gates"), dict) else {}
        return (bool(r.get("verified")), g.get("passed") is not False, round(float(drv), 1),
                -float(rp.get("hausdorff_mm") or 1e9))
    return key(a) > key(b)


def _take_program(rep, prog, V, F, mvol, out, name, t0, tol, budget_s=240.0):
    """Finish the report with the program route's result."""
    from . import solid
    r2 = prog["report"]
    rep["layers"].setdefault("2", r2)
    if rep["layers"]["2"] is not r2 and not rep["layers"]["2"].get("kind") == "program":
        rep["layers"]["2"] = r2
    (out / f"{name}_recipe.py").write_text(prog["source"], encoding="utf-8")
    rep["layers"]["2"]["file"] = f"{name}_recipe.py"
    shape, P, T, cmp = prog["shape"], prog["P"], prog["T"], prog["cmp"]
    _step(shape, out / f"{name}.step")
    vol = solid.check(shape)["volume_mm3"]
    edit = float(r2.get("editable_pct", 0.0))
    rep["layer_achieved"] = 2
    rep["result"] = {"layer": 2, "step": f"{name}.step", "recipe": f"{name}_recipe.py",
                     "recipe_references": sorted(prog.get("refs") or []), "recipe_verified": True,
                     "method": r2.get("method") or "sketches and extrusions",
                     "volume_mm3": round(vol, 4), "mesh_volume_mm3": round(mvol, 4),
                     "volume_delta_mm3": round(vol - mvol, 4),
                     "volume_delta_pct": round(100 * (vol - mvol) / mvol, 5) if mvol else None,
                     "hausdorff_mm": round(cmp["hausdorff_mm"], 6),
                     # the features make planes, cylinders and cones; the kept slices are the mesh's own facets
                     "parametric_area_pct": round(edit, 2), "freeform_area_pct": 0.0,
                     "frozen_area_pct": round(100.0 - edit, 2), "driven_by_params_pct": round(edit, 2),
                     "params": r2.get("params")}
    if isinstance(r2.get("gates"), dict):
        rep["result"]["gates"] = r2["gates"].get("verdict")
    refs = prog.get("refs") or {}
    if isinstance(prog.get("dimensions"), dict):        # the mixed result rebuilt every Param as it kept it
        rep["result"]["dimensions"] = prog["dimensions"]
    else:
        _dimensions(rep, prog["source"], {k: str(v) for k, v in refs.items()} if isinstance(refs, dict) else {},
                    t0, budget_s, lambda d: None)
    _headline(rep, tol)
    dmap = verify.deviation_map(P, T, cmp["_rec_dev"], tol)
    (out / f"{name}_deviation.json").write_text(json.dumps(dmap), encoding="utf-8")
    rep["result"]["deviation_map"] = f"{name}_deviation.json"
    return _finish(rep, out, name, t0)


DIMENSION_TIME = (5.0, 30.0)   # seconds the dimension check may take: at least, at most (within what is left)


def _dimensions(rep, src, refs, t0, budget_s, say):
    """Which Params are real dimensions that move (program.movable_dimensions), within what is left of the budget."""
    from . import program
    left = float(budget_s) - (time.perf_counter() - t0) - 3.0
    say({"stage": "layer2", "text": "Checking which dimensions can be changed", "fraction": 0.96})
    try:
        d = program.movable_dimensions(src, refs, deadline=time.perf_counter()
                                       + min(DIMENSION_TIME[1], max(min(DIMENSION_TIME[0], FINISH_S - 5.0), left)))
    except Exception as e:                              # noqa: BLE001
        d = {"error": f"{type(e).__name__}: {e}"[:300], "params": 0, "dimensions": 0, "movable": 0}
    rep["result"]["dimensions"] = d


def _headline(rep, tol):
    """Editable first, then the deviation and whether it is within the tolerance asked for.

    Editable is the share of the design's Params that are real dimensions (lengths, diameters, radii, angles, levels;
    not the positions of sketch corners: program.is_dimension) and that move at least 0.5 mm with the design still
    building. The share of the surface that parametric features make (positions included) is reported beside it as
    feature_area_pct."""
    res = rep["result"]
    area = float(res.get("driven_by_params_pct") or 0.0)
    res["feature_area_pct"] = round(area, 2)
    d = res.get("dimensions") or {}
    n, mv = int(d.get("params") or 0), int(d.get("movable") or 0)
    res["editable_pct"] = round(100.0 * mv / n, 1) if n else 0.0
    h = float(res.get("hausdorff_mm") or 0.0)
    res["within_tolerance"] = bool(h <= tol + 1e-12)
    # the other number, never merged with editable: the share of the surface that is real CAD faces (analytic,
    # B-spline, or made by a feature) rather than a facet copy of the mesh, counted only within the tolerance
    res["brep_pct"] = round(max(0.0, 100.0 - float(res.get("frozen_area_pct") or 0.0)), 2) if res["within_tolerance"] else 0.0
    if n:
        what = (f"{res['editable_pct']:g}% editable ({mv} of {n} Params are dimensions that move "
                f"{d.get('move', 0.5):g} mm), {h:.4g} mm from the mesh; {res['feature_area_pct']:g}% of the surface "
                "from parametric features")
    else:
        what = f"0% editable (an exact copy of the mesh as a solid, no dimensions), {h:.4g} mm from the mesh"
    what += f"; {res['brep_pct']:g}% of the surface is real CAD faces"
    frozen = float(res.get("frozen_area_pct") or 0.0)
    if n and frozen > 25.0:
        # most of the surface is the mesh itself: say that first, so "editable" is not read as "made of features"
        what = (f"{frozen:g}% of the surface is still the mesh (frozen facets), not features; " + what)
        res["remodel_hint"] = ("For real features over the whole surface, rebuild it by hand: analyze_reference gives "
                               "the section_stack (loft rows, the top surface, the rim) for a tapered or sculpted "
                               "body, then compare_to_reference.")
    nz = (rep.get("input") or {}).get("noise") or {}
    if nz.get("noisy"):
        res["scan_noise_mm"] = nz["noise_mm"]
        what += f"; scan noise measured at {nz['noise_mm']:g} mm"
    res["headline"] = what + ("" if res["within_tolerance"] else f", outside the {tol:g} mm asked for")
    if not res["within_tolerance"]:
        res["warning"] = (f"The result is {h:.4g} mm from the mesh, more than the {tol:g} mm tolerance asked for: the best "
                          "verified layer is offered, but it is not within the tolerance.")


def _gear(V, F, tol, name, say):
    """The parametric spur gear of the mesh, or None when the mesh is not one (checked about its principal axes)."""
    from . import gears
    c = V.mean(axis=0)
    _, _, vt = np.linalg.svd(V - c, full_matrices=False)
    for d in vt[::-1]:
        try:
            g, _ = gears.analyse(V, F, d, tol)
        except Exception:                               # noqa: BLE001
            continue
        if g is not None and g["flank_fit_mm"] <= max(3 * tol, 0.05 * g["module"]):
            say({"stage": "layer2", "text": f"A spur gear: {g['teeth']} teeth; building it as a parametric gear", "fraction": 0.3})
            try:
                return gears.recipe(V, F, [d], tol, name=name)
            except Exception as e:                      # noqa: BLE001
                return {"report": {"method": "spur gear", "error": f"{type(e).__name__}: {e}"[:300]}}
    return None


def layer2(V, F, regions, l1shape, tol, name, out, l1rep, progress=None, deadline=None) -> dict:
    """The best verified recipe: the feature tree (tree.py) first, the single extrusion or revolution (features.py)
    when the tree is not within the limit. Both are reported."""
    from . import features, tree
    limit = max(tol, l1rep.get("hausdorff_mm", 0.0) * 1.05)
    say = progress or (lambda d: None)
    tried = []
    try:
        t = tree.recipe(V, F, l1shape, tol, name=name, limit=limit, out_dir=out,
                        progress=lambda d: say({**d, "fraction": 0.8 * d.get("fraction", 0)}), deadline=deadline)
    except Exception as e:                              # noqa: BLE001
        t = {"report": {"method": "feature tree", "error": f"{type(e).__name__}: {e}"[:300]}}
    if l1rep.get("exact_edges") and (not t.get("verified") or t["report"].get("base") in ("embedded solid", None)) and \
            (deadline is None or time.perf_counter() < deadline):
        # the feature search reads turned and stacked bases off the faces of the Layer 1 solid; built with the mesh's
        # own boundaries it sometimes finds a base the exact-edged solid hides: try that solid too, keep the better
        from . import brep
        keep = brep.EXACT_EDGES
        try:
            brep.EXACT_EDGES = False
            plain, info = brep.build(V, F, regions, tol)
        finally:
            brep.EXACT_EDGES = keep
        if plain is not None and info.get("valid"):
            try:
                t2 = tree.recipe(V, F, plain, tol, name=name, limit=limit, out_dir=out, deadline=deadline,
                                 progress=lambda d: say({**d, "fraction": 0.8 * d.get("fraction", 0)}))
            except Exception:                           # noqa: BLE001
                t2 = None
            if t2 is not None and t2.get("verified") and (not t.get("verified") or
                                                        (t2["report"].get("driven_by_params_pct") or 0) >
                                                        (t["report"].get("driven_by_params_pct") or 0)):
                t2["report"]["layer1_edges"] = "the mesh's own boundaries (the exact-edged solid hid the base)"
                t = t2
    tried.append(t)
    if not t.get("verified") and (deadline is None or time.perf_counter() < deadline):
        try:
            f = features.recipe(V, F, regions, tol, name=name, limit=limit,
                                progress=lambda d: say({**d, "fraction": 0.8 + 0.2 * d.get("fraction", 0)}))
            f["report"]["method"] = "single extrusion or revolution"
        except Exception as e:                          # noqa: BLE001
            f = {"report": {"method": "single extrusion or revolution", "error": f"{type(e).__name__}: {e}"[:300]}}
        tried.append(f)
    best = next((r for r in tried if r.get("verified")), None) or next((r for r in tried if r.get("source")), tried[0])
    rep = dict(best["report"])
    others = [r["report"] for r in tried if r is not best]
    if others:
        rep["also_tried"] = [{k: o.get(k) for k in ("method", "base", "kind", "verified", "hausdorff_mm", "error") if o.get(k) is not None}
                             for o in others]
    return {**best, "report": rep}


def _finish(rep, out, name, t0):
    rep["seconds"] = round(time.perf_counter() - t0, 2)
    if rep.get("cut_short") and isinstance(rep.get("result"), dict):
        steps = "; ".join(f"{c['step']} ({c['status']} after {c.get('seconds') or 0:.0f} s)" for c in rep["cut_short"])
        rep["result"]["cut_short"] = [c["step"] for c in rep["cut_short"]]
        rep["result"]["note"] = (f"The time budget ({rep.get('budget_s', 0):g} s) cut short: {steps}. This is the best "
                                 "result found within it; a larger budget may find more.")
    (out / f"{name}_report.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    return rep


def vertex_dev(r, V, F) -> float:
    return float(np.abs(r.prim.dist(V[np.unique(F[r.tris])])).max())


def _allowance(V, F, tris, reg, tol, chord=None):
    """Largest deviation each triangle of a region may have: the tolerance, plus on a curved surface the chord error a
    straight-edged triangle of that size must have there. `chord` is the mesh's chord error measured on surfaces that
    fit exactly; when known it caps that allowance."""
    if not reg.parametric or reg.kind == "plane":
        return np.full(len(tris), tol)
    if reg.kind == "bspline":                       # the flat facet's middle against the smooth surface: its chord error
        a, b, c = V[F[tris, 0]], V[F[tris, 1]], V[F[tris, 2]]
        sag = np.max(np.abs(np.c_[reg.prim.dist((a + b + c) / 3), reg.prim.dist((a + b) / 2), reg.prim.dist((b + c) / 2),
                                  reg.prim.dist((c + a) / 2)]), axis=1)
        return tol + 1.25 * sag
    from .segment import chord_error
    ce = chord_error(reg.prim, V[F[tris, 0]], V[F[tris, 1]], V[F[tris, 2]])
    return tol + (np.minimum(ce, chord * 1.25) if chord is not None else ce)


def _layer1(V, F, tol, budget_s, progress):
    from . import brep, segment, solid
    t0 = time.perf_counter()
    regions, st = segment.segment(V, F, tol, budget_s=budget_s, progress=progress)
    from . import freeform
    try:
        regions, st["freeform"] = freeform.apply(V, F, regions, tol, progress=progress)
    except Exception as e:                              # noqa: BLE001
        st["freeform"] = {"error": f"{type(e).__name__}: {e}"[:300]}
    rounds = []
    cmp = None
    for attempt in range(5):
        shape, info = brep.build(V, F, regions, tol, progress=progress)
        frozen = []
        partial = {}                                    # region id -> its triangles that are off the surface
        if shape is None or not info.get("valid"):
            ids = sorted({f["region"] for f in info.get("face_failures", [])} | set(info.get("free_edge_regions", [])))
            if shape is not None and not ids:
                ids = brep.bad_regions(shape, regions, V, F)
            if not ids:                                 # no face to blame: the B-spline patches go first
                ids = [r.id for r in regions if r.kind == "bspline"]
            if not ids:
                rounds.append({"build": _round(info), "frozen": []})
                break
            frozen = ids
            cmp = None
        else:
            P, T = solid.tessellate(shape, max(tol / 10, 1e-4))
            cmp = verify.compare(V, F, P, T)
            dev = cmp["_tri_dev"]
            # the mesh's own chord error, seen where a curved surface fits the vertices almost exactly
            exact = [r for r in regions if r.parametric and r.kind != "plane" and vertex_dev(r, V, F) < tol / 20]
            chord = max((float(dev[r.tris].max()) for r in exact), default=None)
            for r in regions:
                off = dev[r.tris] > _allowance(V, F, r.tris, r, tol, chord)
                if r.parametric and np.any(off):
                    frozen.append(r.id)
                    if r.kind == "plane" and attempt < 3:         # a plane keeps the triangles that are on it
                        partial[r.id] = r.tris[off]
        rounds.append({"build": {k: info[k] for k in ("faces", "valid", "edges_line", "edges_circle", "edges_arc", "edges_curve",
                                                                 "edges_segment", "edges_exact", "corners_moved", "exact_edges")
                                 if k in info}, "hausdorff_mm": round(cmp["hausdorff_mm"], 6) if cmp else None,
                       "frozen_regions": [{"id": i, "kind": regions[i].kind} for i in frozen]})
        if not frozen:
            break
        regions = _freeze(V, F, regions, frozen, partial)
        shape = None
    summ = segment.summary(regions)
    rep = {**summ, "segmentation": st, "rounds": rounds, "exact_edges": bool(info.get("exact_edges")),
           "surfaces": [{"kind": r.kind, "triangles": int(len(r.tris)), "area_mm2": round(r.area, 4), **(r.prim.public() if r.prim else {})}
                        for r in sorted(regions, key=lambda r: -r.area) if r.parametric][:300]}
    if shape is None or cmp is None or not rounds or rounds[-1].get("frozen_regions"):
        rep["error"] = "The analytic faces did not close into a valid solid; Layer 0 is the result."
        rep["seconds"] = round(time.perf_counter() - t0, 2)
        return {"report": rep}
    vol = solid.check(shape)["volume_mm3"]
    rep.update({"valid": True, "volume_mm3": round(vol, 4), **_round(cmp), "seconds": round(time.perf_counter() - t0, 2)})
    return {"report": rep, "shape": shape, "regions": regions, "P": P, "T": T, "cmp": cmp}


def _freeze(V, F, regions, ids, partial=None):
    """Turn regions into frozen facets, one per triangle, and renumber. A region in `partial` freezes only the given
    triangles; the rest keep its surface, one region per connected piece (a plane with a bad corner stays a plane)."""
    from .segment import Region
    _, A = meshmod.tri_normals(V, F)
    ids = set(ids)
    partial = partial or {}
    out = []
    for r in regions:
        if r.id in ids and r.id in partial and len(partial[r.id]) < len(r.tris):
            bad = set(partial[r.id].tolist())
            good = np.array([t for t in r.tris.tolist() if t not in bad])
            out += [Region(0, "facet", np.array([t]), None, float(A[t])) for t in sorted(bad)]
            for piece in _pieces(F, good):
                out.append(Region(0, r.kind, piece, r.prim, float(A[piece].sum()), dict(r.info)))
        elif r.id in ids:
            out += [Region(0, "facet", np.array([t]), None, float(A[t])) for t in r.tris.tolist()]
        else:
            out.append(r)
    for i, r in enumerate(out):
        r.id = i
    return out


def _pieces(F, tris):
    """Triangles split into pieces connected through shared edges."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    tris = np.asarray(tris)
    if len(tris) < 2:
        return [tris] if len(tris) else []
    sub = F[tris]
    E = np.sort(np.concatenate([sub[:, [0, 1]], sub[:, [1, 2]], sub[:, [2, 0]]]), axis=1)
    owner = np.tile(np.arange(len(tris)), 3)
    _, inv = np.unique(E, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    o = np.argsort(inv, kind="stable")
    a, b = owner[o][:-1], owner[o][1:]
    same = inv[o][1:] == inv[o][:-1]
    g = coo_matrix((np.ones(int(same.sum())), (a[same], b[same])), shape=(len(tris), len(tris)))
    k, lab = connected_components(g, directed=False)
    return [tris[lab == i] for i in range(k)]
