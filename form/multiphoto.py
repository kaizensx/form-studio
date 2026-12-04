"""Several photos of one object (front, side, top) to an editable parametric design, with every size assumed.

    from form import multiphoto
    out = multiphoto.read(["front.jpg", "side.jpg"], views=["front", "right"])   # pure: no Studio, no kernel
    out["dimensions"]                       # each size with sigma (1 standard uncertainty) and U95 (k = 2)
    res = multiphoto.run(st, paths, views)  # read, brief, design, build, then each view's residual against its photo

Nothing here is a second photo or drawing stack: each photo is read by the single-photo trace (form/phototrace.py:
silhouette at sub-pixel positions, scale from a bank card, coin or ruler, lines, arcs and circles), and the views
are turned into a design by the drawing-to-CAD source writer (form/drawing/tocad.py): the intersection of each
view's outline extruded through the part, rounded corners as fillets, through holes as cuts, every level a Param.

The steps, and what each trusts:

1. Per photo: phototrace.trace gives the object's outline in mm in the photo's plane, its holes (what the photo
   sees through), and the scale with its relative uncertainty. A photo without its own reference takes its scale
   from a view that has one, over the size both views share (front and right share the height), or from a length
   the person gave (dimension={"axis": "x", "mm": L}). The trace turns the outline so its longest straight side is
   level; a turn by a quarter is undone here, so each photo's up stays up.
2. Views: front looks along +Y (right = +X, up = +Z), right along -X (right = +Y, up = +Z), top along -Z (right =
   +X, up = +Y); back, left and bottom are the mirrored ones (form/drawing/views.py's bases). Without view hints
   the photos are taken as front, right, top in that order, and the result says so (assumed).
3. Sizes: an axis seen in two views is the weighted mean of both (inverse variance); two views that disagree by
   more than their combined U95 are reported as a conflict. An axis no view shows must be given (dimension=);
   otherwise nothing is built and the result asks for it.
4. Uncertainty per size (k = 1, the "sigma"): sqrt((sqrt(2) u_edge)^2 + (D u_s)^2) with u_edge = 0.5 px in that
   photo's millimetres (assumed, phototrace.U_EDGE_PX) and u_s the scale's relative uncertainty (the reference's
   tolerance and its own edges, or the transferred size's sigma). Not in it, and said so: parallax (a deep object
   is not in the card's plane), lens distortion, a camera not square on to the face, and for coin or ruler
   references any tilt.
5. Design: design_brief (every dimension source "assumed", the bounding box as a contract assertion with its U95),
   then create_design with the tocad-written FeatureDesign (purpose "model"); each Param is "assumed" and its note
   gives its sigma and the views it came from.
6. Residual: the built solid's tessellation (the same mesh the bench renders) is drawn in each photo's view and
   laid on that photo's silhouette, both from their lower-left corner: IoU and the mean, 95th percentile and largest
   contour distance in mm. These are measured, between the model and what the photos show; they are not the
   object's accuracy.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import phototrace as PT

VERSION = 1
EVIDENCE = "estimated from photos"
# view -> ((model axis, sign) of the photo's right, (model axis, sign) of its up); form/drawing/views.py's bases
VIEW_AXES = {
    "front": (("x", 1), ("z", 1)), "back": (("x", -1), ("z", 1)),
    "right": (("y", 1), ("z", 1)), "left": (("y", -1), ("z", 1)),
    "top": (("x", 1), ("y", 1)), "bottom": (("x", 1), ("y", -1)),
}
ALIASES = {"side": "right", "plan": "top", "elevation": "front"}
DEFAULT_ORDER = ("front", "right", "top")
FILLET_SWEEP = (70.0, 110.0)          # an arc between two lines turning this much is a rounded corner (a fillet)


class MultiPhotoError(ValueError):
    def __init__(self, msg: str, hint: str = ""):
        super().__init__(msg)
        self.hint = hint


def _vname(v) -> str:
    n = str(v or "").strip().lower()
    n = ALIASES.get(n, n)
    if n not in VIEW_AXES:
        raise MultiPhotoError(f"Unknown view “{v}”.", "Use front, side (right), top, back, left or bottom.")
    return n


def _rot(P, deg):
    a = math.radians(deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return np.asarray(P, float) @ R.T


# ── 1. one photo ─────────────────────────────────────────────────────────────────────────────────────────────────

def _trace_view(path: str, view: str, ref, part_at=None) -> dict:
    """One photo as a view: outline, holes and polygon in the photo's own millimetres (or pixels, without a
    reference), upright as photographed."""
    # a reference without a kind is a card (phototrace's default), never "no reference"
    if ref in (None, "none", False) or (isinstance(ref, dict) and str(ref.get("kind") or "card").lower() == "none"):
        r = PT.trace(path, {"kind": "scale", "px_per_mm": 1.0}, part_at)
        scaled = False
    else:
        r = PT.trace(path, dict(ref), part_at)
        scaled = True
    # phototrace levels the longest straight side; a quarter turn of that is undone so the photo's up stays up
    k = round(r["rotation_deg"] / 90.0)
    outline = np.array(r["outline_mm"], float)
    prims = r["primitives"]
    if k:
        outline = _rot(outline, -90.0 * k)
    org = outline.min(axis=0)
    outline = outline - org

    def P(p):
        q = _rot(np.array([p], float), -90.0 * k)[0] if k else np.array(p, float)
        return q - org
    loops = []
    for lp in prims:
        out = []
        for q in lp:
            q2 = dict(q)
            for key in ("a", "b", "c"):
                if key in q2:
                    q2[key] = P(q2[key]).tolist()
            out.append(q2)
        loops.append(out)
    W, H = outline.max(axis=0)
    px_mm = r["mm_per_px"] if scaled else 1.0
    return {"photo": str(path), "file": Path(str(path)).name, "view": view, "scaled": scaled, "scale": r["scale"] if scaled else None,
            "px_mm": float(px_mm), "s_rel": float(r["scale"]["relative_uncertainty"]) if scaled else None,
            "size": [float(W), float(H)], "outline": outline, "loops": loops, "turned_quarter": int(k),
            "trace_tilt_deg": round(r["rotation_deg"] - 90.0 * k, 3), "image_px": r["image_px"]}


def _rescale(v: dict, f: float, s_rel: float, how: str) -> None:
    """A view traced in pixels, to millimetres by f (mm per unit), with the scale's relative uncertainty."""
    v["outline"] = v["outline"] * f
    for lp in v["loops"]:
        for q in lp:
            for key in ("a", "b", "c"):
                if key in q:
                    q[key] = (np.array(q[key]) * f).tolist()
            if "r" in q:
                q["r"] = q["r"] * f
    v["size"] = [x * f for x in v["size"]]
    v["px_mm"] = f
    v["s_rel"] = s_rel
    v["scaled"] = True
    v["scale"] = {"kind": "transferred", "mm_per_px": f, "relative_uncertainty": s_rel, "note": how}


def _sigma(v: dict, D: float) -> float:
    """One standard uncertainty of a length D between two edges in view v (mm)."""
    u_edge = PT.U_EDGE_PX * v["px_mm"]
    return math.hypot(math.sqrt(2) * u_edge, D * v["s_rel"])


# ── 2. the views' outlines, holes and corners in model axes ──────────────────────────────────────────────────────

def _features(v: dict) -> dict:
    """The outline polygon (sharp corners), rounded corners and through holes of one view, in the photo's u, v."""
    loops = v["loops"]
    notes = []
    outer = loops[0]
    W, H = v["size"]
    poly, fillets = None, []
    if outer[0]["k"] == "circle":
        notes.append("the outline is a circle: turned (a revolve) when another view shows the profile, else approximated as a box")
    else:
        n = len(outer)
        lines = [i for i, q in enumerate(outer) if q["k"] == "line"]
        if len(lines) >= 3:
            pts = []
            for a_i, i in enumerate(lines):
                j = lines[(a_i + 1) % len(lines)]
                A, B = outer[i], outer[j]
                pa, da = np.array(A["a"]), np.array(A["b"]) - np.array(A["a"])
                pb, db = np.array(B["a"]), np.array(B["b"]) - np.array(B["a"])
                den = da[0] * db[1] - da[1] * db[0]
                between = [outer[(i + s) % n] for s in range(1, (j - i) % n)]
                if abs(den) > 1e-9 * np.linalg.norm(da) * np.linalg.norm(db) * 1e3:
                    t = ((pb - pa)[0] * db[1] - (pb - pa)[1] * db[0]) / den
                    corner = pa + t * da
                    pts.append(corner)
                    arcs = [q for q in between if q["k"] == "arc"]
                    if len(arcs) == 1 and FILLET_SWEEP[0] <= arcs[0]["sweep_deg"] <= FILLET_SWEEP[1]:
                        fillets.append({"at": corner.tolist(), "r": float(arcs[0]["r"]), "sweep_deg": arcs[0]["sweep_deg"]})
                    elif arcs:
                        notes.append(f"{len(arcs)} arc(s) between two sides taken as a sharp corner (not a quarter round)")
                else:
                    pts += [np.array(A["b"]), np.array(B["a"])]
            poly = [p.tolist() for p in pts]
        else:
            notes.append("the outline has fewer than three straight sides: taken as its bounding rectangle")
    holes = []
    for li, lp in enumerate(loops[1:], 1):
        if len(lp) == 1 and lp[0]["k"] == "circle":
            holes.append({"c": list(lp[0]["c"]), "d": 2 * float(lp[0]["r"]), "loop": li})
        else:
            notes.append(f"opening {li} is not a circle: not cut (only round through holes are built from photos)")
    if poly is None:
        poly = [[0.0, 0.0], [W, 0.0], [W, H], [0.0, H]]
    return {"poly": poly, "fillets": fillets, "holes": holes, "notes": notes}


def _combine(est: list) -> dict:
    """Inverse-variance mean of independent estimates [(value, sigma, source)]."""
    w = np.array([1.0 / max(s, 1e-9) ** 2 for _v, s, _src in est])
    vals = np.array([v for v, _s, _src in est])
    m = float((w * vals).sum() / w.sum())
    s = float(1.0 / math.sqrt(w.sum()))
    out = {"value_mm": m, "sigma_mm": s, "from": [src for *_x, src in est]}
    worst = max((abs(v - m) / (2 * math.hypot(si, s)) for v, si, _src in est), default=0.0) if len(est) > 1 else 0.0
    if len(est) > 1 and worst > 1.0:
        out["conflict"] = ("the views disagree: " + ", ".join(f"{src} {v:.2f} ± {2 * si:.2f}" for v, si, src in est)
                           + " mm (U95); the weighted mean is used")
    return out


def _cluster(vals: list, tol: float) -> list:
    """Sorted groups of values closer than tol, each as its mean."""
    out = []
    for x in sorted(vals):
        if out and x - out[-1][-1] <= tol:
            out[-1].append(x)
        else:
            out.append([x])
    return [float(np.mean(g)) for g in out]


DIMENSION_KEYS = ("axis", "mm", "tolerance_mm")        # dimension={...}: a length the person measured


def read(photos: list, views: list | None = None, reference=None, dimension: dict | None = None,
         part_at: list | None = None) -> dict:
    """The photos as one object: per-view traces, combined sizes with sigma, and a tocad model. Never builds."""
    if not photos:
        raise MultiPhotoError("No photos given.", "Give two or three photos of the object: front, side and top.")
    photos = [str(Path(str(p)).expanduser()) for p in photos]
    assumed = []
    if views:
        if len(views) != len(photos):
            raise MultiPhotoError(f"{len(photos)} photos but {len(views)} view hints.", "Give one view per photo, or none.")
        names = [_vname(v) for v in views]
    else:
        if len(photos) > 3:
            raise MultiPhotoError("More than three photos without view hints.", "Say which view each photo is.")
        names = list(DEFAULT_ORDER[:len(photos)])
        assumed.append("no view hints: the photos are taken as " + ", ".join(f"{Path(p).name} = {n}" for p, n in zip(photos, names)))
    if len(set(names)) != len(names):
        raise MultiPhotoError("Two photos are given the same view.", "One photo per view.")
    refs = reference if isinstance(reference, list) else [reference if reference is not None else {"kind": "card"}] * len(photos)
    if len(refs) != len(photos):
        raise MultiPhotoError("reference as a list needs one entry per photo.", 'Use {"kind": "none"} for a photo without one.')
    if dimension is not None:
        from .strict import strict_keys
        strict_keys(dimension, DIMENSION_KEYS, "photos_to_cad dimension")
        try:
            dim = {"axis": str(dimension["axis"]).lower(), "mm": float(dimension["mm"]),
                   "sigma_mm": float(dimension.get("tolerance_mm", 0.1))}
        except (KeyError, TypeError, ValueError):
            raise MultiPhotoError('dimension is {"axis": "x" | "y" | "z", "mm": L, "tolerance_mm": t}.',
                                  "The length the person measured, along a model axis (x across the front, y the depth, "
                                  "z the height).") from None
        if dim["axis"] not in "xyz" or dim["mm"] <= 0:
            raise MultiPhotoError("dimension.axis must be x, y or z and mm positive.")
    else:
        dim = None

    unusable, vs = [], []
    for k, (p, n, rf) in enumerate(zip(photos, names, refs)):
        pa = part_at[k] if part_at and k < len(part_at) else None
        try:
            vs.append(_trace_view(p, n, rf, pa))
        except PT.PhotoError as e:
            msg = str(e).lower()
            if rf not in (None, "none") and any(w in msg for w in ("reference", "card", "coin", "no part")):
                # the reference is not in this photo: read it without, its scale comes from another view
                try:
                    vs.append(_trace_view(p, n, None, pa))
                    assumed.append(f"{Path(p).name}: no reference found ({e}); its scale is taken from another view")
                    continue
                except PT.PhotoError as e2:
                    e = e2
            unusable.append({"photo": Path(p).name, "view": n, "reason": str(e), "hint": getattr(e, "hint", "")})
    if not vs:
        raise MultiPhotoError("No photo could be used: " + "; ".join(u["reason"] for u in unusable),
                              unusable[0]["hint"] if unusable else "")
    for v in vs:
        v["axes"] = VIEW_AXES[v["view"]]

    # 1b. scale for views without a reference: a given length, else a size shared with a scaled view
    def axis_len(v, ax):
        for i, (a, _s) in enumerate(v["axes"]):
            if a == ax:
                return v["size"][i]
        return None
    pending = [v for v in vs if not v["scaled"]]
    for _round in range(3):
        for v in list(pending):
            L_px = axis_len(v, dim["axis"]) if dim else None
            if L_px:
                f = dim["mm"] / L_px
                s_rel = math.hypot(dim["sigma_mm"] / dim["mm"], math.sqrt(2) * PT.U_EDGE_PX / L_px)
                _rescale(v, f, s_rel, f"from the given {dim['axis'].upper()} size {dim['mm']:g} mm over {L_px:.1f} px")
                v["dependent_axis"] = dim["axis"]
                pending.remove(v)
                continue
            for w in vs:
                if not w["scaled"] or w is v:
                    continue
                shared = [a for a, _s in v["axes"] if axis_len(w, a)]
                if shared:
                    ax = shared[0]
                    Lw, Lv = axis_len(w, ax), axis_len(v, ax)
                    sw = _sigma(w, Lw)
                    f = Lw / Lv
                    s_rel = math.hypot(sw / Lw, math.sqrt(2) * PT.U_EDGE_PX / Lv)
                    _rescale(v, f, s_rel, f"from the {w['view']} view's {ax.upper()} size {Lw:.2f} mm over {Lv:.1f} px")
                    v["dependent_axis"] = ax
                    pending.remove(v)
                    break
    for v in pending:
        unusable.append({"photo": v["file"], "view": v["view"], "reason": "no reference in this photo and no size it "
                         "shares with a photo that has one", "hint": "Put the card in this photo too, or give dimension=."})
    vs = [v for v in vs if v["scaled"]]
    if not vs:
        raise MultiPhotoError("No photo has a scale: no reference object was found and no dimension was given.",
                              "Lay a bank card (85.60 x 53.98 mm) beside the object, or give dimension={axis, mm}.")

    # 3. sizes per axis
    est: dict = {a: [] for a in "xyz"}
    for v in vs:
        for i, (a, _s) in enumerate(v["axes"]):
            if v.get("dependent_axis") == a:
                continue
            est[a].append((v["size"][i], _sigma(v, v["size"][i]), f"{v['view']} ({v['file']})"))
    if dim:
        est[dim["axis"]].append((dim["mm"], dim["sigma_mm"], "the given dimension"))
    missing = [a for a in "xyz" if not est[a]]
    sizes = {a: _combine(est[a]) for a in "xyz" if est[a]}
    for v in vs:
        v["feat"] = _features(v)
    out = {"version": VERSION, "evidence": EVIDENCE, "views": [], "unusable": unusable, "assumed": assumed,
           "sizes": {a: {k: (round(x, 4) if isinstance(x, float) else x) for k, x in s.items()} for a, s in sizes.items()}}
    for v in vs:
        out["views"].append({"photo": v["file"], "view": v["view"], "axes": [f"{'+' if s > 0 else '-'}{a}" for a, s in v["axes"]],
                             "scale": _plain(v["scale"]), "mm_per_px": round(v["px_mm"], 5),
                             "scale_relative_uncertainty": round(v["s_rel"], 6),
                             "size_mm": [round(x, 3) for x in v["size"]], "holes": len(v["feat"]["holes"]),
                             "rounded_corners": len(v["feat"]["fillets"]), "notes": v["feat"]["notes"],
                             "quarter_turn_undone": v["turned_quarter"], "tilt_corrected_deg": v["trace_tilt_deg"]})
    if missing:
        out["status"] = "ask"
        out["questions"] = [{"question": f"No photo shows the object's {a.upper()} size ("
                             + {"x": "width across the front", "y": "depth", "z": "height"}[a]
                             + "). Can you send a photo that shows it (with the card), or measure it for me?",
                             "why": "A size no view shows would be a guess."} for a in missing]
        return out
    out["status"] = "ready"
    out["not_applied"] = []
    rv = _revolve_model(vs, sizes, out["not_applied"])
    if rv:
        out["model"], out["_sig"] = rv
        out["route"] = "revolve"
    else:
        out["model"], out["_sig"] = _model(vs, sizes)
        out["route"] = "prismatic"
        boss = round_boss(vs, out["model"], lambda a, L: next((_sigma(v, L) for v in vs
                                                                 if a in (v["axes"][0][0], v["axes"][1][0])), 0.1))
        if boss:
            out["model"]["boss"] = boss
            out["model"]["inferred"].append(
                f"round boss Ø{boss['d']:.2f}: the {boss['views'][0]} and {boss['views'][1]} views show a block of one "
                "width, shaded like a cylinder (" + ", ".join(f"{n}: contrast {r.get('contrast', 0):.2f}"
                                                              for n, r in boss["shading"].items()) + ")")
        for v in vs:
            if v["loops"][0][0]["k"] == "circle":
                out["not_applied"].append({"feature": "outline", "view": v["view"], "what": "round outline",
                                           "reason": "round outline approximated as box: no other view shows a profile "
                                                     "along this circle's axis, so no revolve could be built"})
    out["_vs"] = vs
    out["dimensions"] = _dimension_table(out, vs, sizes)
    return out


def _model(vs: list, sizes: dict):
    """The views as tocad's prismatic model (model axes from 0 at the low side), and sigma per level and hole."""
    S = {a: sizes[a]["value_mm"] for a in "xyz"}
    sig = {"level": {}, "hole": [], "fillet": []}
    profs, corners, holes = [], [], []
    coords = {a: [] for a in "xyz"}
    per_view = []
    for v in vs:
        (ua, us), (va, vsn) = v["axes"]
        Wu, Wv = v["size"]
        fu, fv = S[ua] / Wu, S[va] / Wv

        def M(p, ua=ua, us=us, va=va, vsn=vsn, Wu=Wu, Wv=Wv, fu=fu, fv=fv):
            u = p[0] if us > 0 else Wu - p[0]
            w = p[1] if vsn > 0 else Wv - p[1]
            return (u * fu, w * fv)
        f = v["feat"]
        poly = [M(p) for p in f["poly"]]
        for p in poly:
            coords[ua].append(p[0])
            coords[va].append(p[1])
        fil = [(M(c["at"]), c) for c in f["fillets"]]
        for (pt, _c) in fil:
            coords[ua].append(pt[0])
            coords[va].append(pt[1])
        per_view.append((v, ua, va, poly, fil, M))
    # one level per face: the views' coordinates along each axis grouped within 3 sigma of an edge
    snap = {}
    for a in "xyz":
        u_edge = max(math.sqrt(2) * PT.U_EDGE_PX * v["px_mm"] for v in vs)
        tol = max(3 * u_edge, 0.05)
        lv = [x for x in _cluster([min(max(c, 0.0), S[a]) for c in coords[a]] + [0.0, S[a]], tol)]
        lv[0], lv[-1] = 0.0, S[a]
        lv = [lv[0]] + [x for x in lv[1:-1] if tol < x < S[a] - tol] + [lv[-1]]
        snap[a] = lv

    def sn(a, x):
        return min(snap[a], key=lambda L: abs(L - x))
    for v, ua, va, poly, fil, M in per_view:
        pts = []
        for p in poly:
            q = (sn(ua, p[0]), sn(va, p[1]))
            if not pts or q != pts[-1]:
                pts.append(q)
        while len(pts) > 1 and pts[0] == pts[-1]:
            pts.pop()
        full = len(pts) == 4 and abs(abs(_area(pts)) - S[ua] * S[va]) < 1e-6 * S[ua] * S[va]
        normal = next(a for a in "xyz" if a not in (ua, va))
        if not full and len(pts) >= 3:
            profs.append({"view": v["view"], "axes": (ua, va), "normal": normal, "poly": pts})
        for pt, c in fil:
            r = c["r"] * (S[ua] / v["size"][0])
            corners.append({"view": v["view"], "axes": (ua, va), "normal": normal, "kind": "fillet", "r": r,
                            "at": (sn(ua, pt[0]), sn(va, pt[1]))})
            sig["fillet"].append(_sigma(v, r) * 1.5)      # a short arc fixes its radius less well than two edges
        for h in v["feat"]["holes"]:
            cu, cv = M(h["c"])
            holes.append({"view": v["view"], "axis": normal, "at": {ua: cu, va: cv},
                          "segs": [{"r": h["d"] / 2 * (S[ua] / v["size"][0]), "ranges": [], "evidence": []}],
                          "material": [(0.0, S[normal])], "through": True})
            sig["hole"].append({"d": _sigma(v, h["d"]), "pos": math.hypot(PT.U_EDGE_PX * v["px_mm"], max(cu, cv) * v["s_rel"]),
                                "view": v["view"]})
    for a in "xyz":
        for x in snap[a]:
            sig["level"][(a, round(x, 4))] = math.hypot(sizes[a]["sigma_mm"] * x / max(S[a], 1e-9),
                                                       math.sqrt(2) * PT.U_EDGE_PX * min(v["px_mm"] for v in vs))
    model = {"route": "prismatic", "size": S, "profiles": profs, "corners": corners, "holes": holes, "slots": [],
             "inferred": [f"hole Ø{2 * h['segs'][0]['r']:.2f} ({h['view']} view): seen through, so through the part"
                          for h in holes]}
    return model, sig


def shading(path: str) -> dict:
    """Whether the top block of a side view (a boss standing on a wider base) is a curved face or a flat one, read off
    the photo's shading: across a cylinder seen side-on the light falls off smoothly from one side to the other
    (Lambert's cosine), across a flat face square to the camera it is even. The foreground mask (phototrace) gives
    each row's extent; the rows narrower than 85 % of the widest, at the top, are the block; their middle 60 % are
    averaged column by column inside its edges. Round when the brightness spans over 6 % of full scale and a quartic
    in the position explains it (a smooth fall-off, not a printed pattern or a seam). Returns {"block": bool,
    "round": bool, "contrast", "smooth", "rows", "cols"} (pixels of the photo as loaded)."""
    img, _shrink = PT.load(path)
    d, t = PT.foreground(img)
    m = d > t
    rows = np.flatnonzero(m.any(axis=1))
    if len(rows) < 10:
        return {"block": False, "round": False}
    left = np.array([np.flatnonzero(m[r])[0] for r in rows])
    right = np.array([np.flatnonzero(m[r])[-1] for r in rows])
    w = right - left + 1
    narrow = (w < 0.85 * w.max()) & (w > 0.05 * w.max())
    if not narrow[0] and not narrow[:3].any():
        return {"block": False, "round": False}
    k = 0
    while k < len(rows) and narrow[k]:
        k += 1
    if k < 8:
        return {"block": False, "round": False}
    sel = slice(int(0.2 * k), max(int(0.8 * k), int(0.2 * k) + 1))
    lo, hi = int(np.median(left[sel])), int(np.median(right[sel]))
    pad = max(2, (hi - lo) // 25)
    if hi - lo - 2 * pad < 12:
        return {"block": True, "round": False}
    g = img[rows[sel]][:, lo + pad:hi - pad + 1].mean(axis=2).mean(axis=0)
    x = np.linspace(-1, 1, len(g))
    contrast = float(g.max() - g.min())
    fit = np.polyval(np.polyfit(x, g, 4), x)
    smooth = float(1 - np.sqrt(np.mean((g - fit) ** 2)) / max(contrast, 1e-9))
    return {"block": True, "round": bool(contrast > 0.06 and smooth > 0.8), "contrast": round(contrast, 4),
            "smooth": round(smooth, 3), "rows": [int(rows[0]), int(rows[k - 1])], "cols": [lo, hi]}


def _top_band(poly, ua: int, height: float):
    """The top band of a side view's outline (axes u, z): (z where it starts, u low, u high), or None when the top
    is as wide as the bottom."""
    zs = sorted({p[1] for p in poly})
    if len(zs) < 3:
        return None
    z0 = zs[-2]
    if height - z0 < 1e-6:
        return None
    c = _cuts(poly, 1, (z0 + height) / 2)
    b = _cuts(poly, 1, z0 / 2)
    if len(c) != 2 or len(b) < 2 or (c[1] - c[0]) > 0.9 * (b[-1] - b[0]):
        return None
    return z0, c[0], c[1]


def round_boss(vs: list, model: dict, sigma_of) -> dict | None:
    """A boss that is round, not square: the front (or back) and right (or left) views both show a top block of one
    width over one level (the prismatic intersection of the two would be a square column), and at least one of them
    is shaded like a cylinder (shading), neither like a flat face. Returns {"d", "x", "y", "z0", "views", "shading"}
    in model millimetres, or None."""
    prof = {p["view"]: p for p in model["profiles"]}
    S = model["size"]
    fr = next((prof[n] for n in ("front", "back") if n in prof), None)
    rt = next((prof[n] for n in ("right", "left") if n in prof), None)
    if not fr or not rt or fr["axes"][1] != "z" or rt["axes"][1] != "z":
        return None
    a = _top_band(fr["poly"], 0, S["z"])
    b = _top_band(rt["poly"], 0, S["z"])
    if not a or not b or abs(a[0] - b[0]) > 1e-6:
        return None
    wx, wy = a[2] - a[1], b[2] - b[1]
    tol = 3 * math.hypot(sigma_of("x", wx), sigma_of("y", wy)) + 0.3
    if abs(wx - wy) > tol:
        return None
    shade = {}
    for v in vs:
        if v["view"] in (fr["view"], rt["view"]):
            try:
                shade[v["view"]] = shading(v["photo"])
            except Exception:                           # noqa: BLE001 - no shading read: no claim either way
                shade[v["view"]] = {"block": False, "round": False}
    rounds = [n for n, r in shade.items() if r.get("round")]
    flats = [n for n, r in shade.items() if r.get("block") and not r.get("round") and r.get("contrast", 1) < 0.02]
    if not rounds or flats:
        return None
    return {"d": (wx + wy) / 2, "x": (a[1] + a[2]) / 2, "y": (b[1] + b[2]) / 2, "z0": a[0],
            "views": [fr["view"], rt["view"]], "shading": shade, "sigma": tol / 3}


def _cuts(poly, axis_i: int, at: float) -> list:
    """Where the line (coordinate axis_i = at) crosses the polygon's edges: the other coordinate, sorted."""
    out = []
    for p, q in zip(poly, poly[1:] + poly[:1]):
        a, b = p[axis_i], q[axis_i]
        if (a - at) * (b - at) < 0:
            t = (at - a) / (b - a)
            out.append(p[1 - axis_i] + t * (q[1 - axis_i] - p[1 - axis_i]))
    return sorted(out)


def _revolve_model(vs: list, sizes: dict, not_applied: list):
    """A solid of revolution: one view's outline is a circle and another view looks across that circle's axis.
    Returns (tocad revolve model, sigma) or None when the views do not say so."""
    ends = [v for v in vs if v["loops"][0][0]["k"] == "circle"]
    if not ends:
        return None
    e = ends[0]
    (ea, _s1), (eb, _s2) = e["axes"]
    N = next(a for a in "xyz" if a not in (ea, eb))
    profs = [v for v in vs if v is not e and N in (v["axes"][0][0], v["axes"][1][0]) and v["loops"][0][0]["k"] != "circle"]
    if not profs:
        return None
    pv = profs[0]
    S = {a: sizes[a]["value_mm"] for a in "xyz"}
    (ua, us), (va, vsn) = pv["axes"]
    Wu, Wv = pv["size"]
    ia = 0 if ua == N else 1
    b = va if ia == 0 else ua
    poly = []
    for p in pv["feat"]["poly"]:
        u = (p[0] if us > 0 else Wu - p[0]) * S[ua] / Wu
        w = (p[1] if vsn > 0 else Wv - p[1]) * S[va] / Wv
        poly.append((u, w))
    u_edge = math.sqrt(2) * PT.U_EDGE_PX * pv["px_mm"]
    tol = max(3 * u_edge, 0.05)
    lv = _cluster([min(max(p[ia], 0.0), S[N]) for p in poly] + [0.0, S[N]], tol)
    lv[0], lv[-1] = 0.0, S[N]
    lv = [lv[0]] + [x for x in lv[1:-1] if tol < x < S[N] - tol] + [lv[-1]]
    steps = []
    for lo, hi in zip(lv, lv[1:]):
        c = _cuts(poly, ia, (lo + hi) / 2)
        if len(c) < 2:
            continue
        R = (c[-1] - c[0]) / 2
        off = (c[-1] + c[0]) / 2 - S[b] / 2
        if abs(off) > 3 * u_edge + 0.05:
            not_applied.append({"feature": "profile", "view": pv["view"], "what": f"step {lo:.2f} to {hi:.2f} mm",
                                "reason": f"not centred on the axis ({off:+.2f} mm): taken as centred"})
        if steps and abs(steps[-1][2] - R) <= tol / 2:
            steps[-1][1] = hi
        else:
            steps.append([lo, hi, R])
    if not steps:
        return None
    # diameters seen more than once are one parameter; the largest is the overall size the end view also shows
    Rs = _cluster([s[2] for s in steps], tol / 2)
    big = max(Rs)
    Dbig = (S[ea] + S[eb]) / 2
    for s_ in steps:
        r0 = min(Rs, key=lambda r: abs(r - s_[2]))
        s_[2] = Dbig / 2 if r0 == big else r0
    sig = {"level": {}, "hole": [], "fillet": [], "diam": {}, "bore": []}
    for x in lv:
        sig["level"][("a", round(x, 4))] = math.hypot(sizes[N]["sigma_mm"] * x / max(S[N], 1e-9), u_edge)
    s_big = 1.0 / math.sqrt(1 / sizes[ea]["sigma_mm"] ** 2 + 1 / sizes[eb]["sigma_mm"] ** 2)
    for s_ in steps:
        d = round(2 * s_[2], 4)
        sig["diam"][d] = s_big if abs(s_[2] - Dbig / 2) < 1e-9 else _sigma(pv, d)
    bores = []
    ce = np.array(e["loops"][0][0]["c"])
    fe = Dbig / max(e["size"])
    for h in e["feat"]["holes"]:
        if np.linalg.norm(np.array(h["c"]) - ce) <= 3 * PT.U_EDGE_PX * e["px_mm"] + 0.1:
            bores.append({"r": h["d"] / 2 * fe, "lo": 0.0, "hi": S[N]})
            sig["bore"].append(_sigma(e, h["d"]))
        else:
            not_applied.append({"feature": "hole", "view": e["view"], "what": f"hole Ø{h['d'] * fe:.2f} off the axis",
                                "reason": "the revolve route builds bores on the axis only: not cut"})
    for v in vs:
        if v is e:
            continue
        for h in v["feat"]["holes"]:
            not_applied.append({"feature": "hole", "view": v["view"], "what": f"cross hole Ø{h['d']:.2f}",
                                "reason": "a hole across the axis is not built on the revolve route: not cut"})
        for c in v["feat"]["fillets"]:
            not_applied.append({"feature": "fillet", "view": v["view"], "what": f"fillet r={c['r']:.2f}",
                                "reason": "rounded corners of a turned profile are not built on the revolve route"})
    model = {"route": "revolve", "axis": N, "size": S, "steps": steps, "corners": [], "bores": bores, "holes": [],
             "inferred": [f"turned about {N.upper()}: the {e['view']} view is a circle, the {pv['view']} view is the profile"]
             + [f"bore Ø{2 * b_['r']:.2f}: seen through on the {e['view']} view, so through (assumed)" for b_ in bores],
             "end_view": e["view"], "profile_view": pv["view"]}
    return model, sig


def _area(L) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(L, L[1:] + L[:1]))


def _dimension_table(out: dict, vs: list, sizes: dict) -> list:
    rows = []
    for a, name in (("x", "width (X)"), ("y", "depth (Y)"), ("z", "height (Z)")):
        s = sizes[a]
        rows.append({"id": f"size_{a}", "what": f"overall {name}", "value_mm": round(s["value_mm"], 3),
                     "sigma_mm": round(s["sigma_mm"], 3), "u95_mm": round(2 * s["sigma_mm"], 3), "from": s["from"],
                     "how_known": "assumed", "evidence": EVIDENCE, **({"conflict": s["conflict"]} if "conflict" in s else {})})
    if out["model"]["route"] == "revolve":
        m, sg = out["model"], out["_sig"]
        for k, d in enumerate(sorted(sg["diam"]), 1):
            rows.append({"id": f"diameter_{k}", "what": f"turned diameter {k}", "value_mm": round(d, 3),
                         "sigma_mm": round(sg["diam"][d], 3), "u95_mm": round(2 * sg["diam"][d], 3),
                         "how_known": "assumed", "evidence": EVIDENCE})
        for k, st_ in enumerate(m["steps"], 1):
            L = st_[1] - st_[0]
            s_ = math.hypot(sg["level"][("a", round(st_[0], 4))], sg["level"][("a", round(st_[1], 4))])
            rows.append({"id": f"step_{k}_length", "what": f"step {k} length along {m['axis'].upper()} (Ø{2 * st_[2]:.2f})",
                         "value_mm": round(L, 3), "sigma_mm": round(s_, 3), "u95_mm": round(2 * s_, 3),
                         "how_known": "assumed", "evidence": EVIDENCE})
        for k, (b_, s_) in enumerate(zip(m["bores"], sg["bore"]), 1):
            rows.append({"id": f"bore_{k}_d", "what": f"bore {k} diameter", "value_mm": round(2 * b_["r"], 3),
                         "sigma_mm": round(s_, 3), "u95_mm": round(2 * s_, 3), "how_known": "assumed",
                         "evidence": EVIDENCE, "depth": "through (seen through in the photo; assumed)"})
        return rows
    for k, (h, sg) in enumerate(zip(out["model"]["holes"], out["_sig"]["hole"]), 1):
        d = 2 * h["segs"][0]["r"]
        rows.append({"id": f"hole_{k}_d", "what": f"hole {k} diameter, along {h['axis'].upper()} ({h['view']} view)",
                     "value_mm": round(d, 3), "sigma_mm": round(sg["d"], 3), "u95_mm": round(2 * sg["d"], 3),
                     "at_mm": {k2: round(x, 3) for k2, x in h["at"].items()}, "position_sigma_mm": round(sg["pos"], 3),
                     "how_known": "assumed", "evidence": EVIDENCE, "depth": "through (seen through in the photo; assumed)"})
    for k, (c, sg) in enumerate(zip(out["model"]["corners"], out["_sig"]["fillet"]), 1):
        rows.append({"id": f"round_{k}_r", "what": f"corner radius {k} ({c['view']} view)", "value_mm": round(c["r"], 3),
                     "sigma_mm": round(sg, 3), "u95_mm": round(2 * sg, 3), "how_known": "assumed", "evidence": EVIDENCE})
    return rows


def _plain(x):
    return PT._plain(x)


# ── 5. the design source (tocad's writer, every parameter assumed with its sigma) ────────────────────────────────

def source(conv: dict, title: str, names: str):
    import re

    from .drawing import tocad

    sig = conv["_sig"]

    class PhotoBook(tocad.Book):
        def add(self, key, label, value, feature, kinds=("linear",), group="form", step=None, force_assumed=False,
                why_assumed=""):
            s = None
            m = None
            if (m := re.fullmatch(r"([xyz])(\d+)", key)):
                ax = m.group(1)
                near = [(abs(x - value) if a == ax else 1e9, v) for (a, x), v in sig["level"].items()]
                s = min(near)[1] if near else None
            elif (m := re.fullmatch(r"h(\d+)_d", key)):
                s = sig["hole"][int(m.group(1)) - 1]["d"]
            elif (m := re.fullmatch(r"h(\d+)_[xyz]", key)):
                s = sig["hole"][int(m.group(1)) - 1]["pos"]
            elif (m := re.fullmatch(r"r(\d+)", key)):
                s = sig["fillet"][int(m.group(1)) - 1]
            elif (m := re.fullmatch(r"a(\d+)", key)):
                near = [(abs(x - value) if a == "a" else 1e9, v) for (a, x), v in sig["level"].items()]
                s = min(near)[1] if near else None
            elif (m := re.fullmatch(r"d(\d+)", key)):
                s = min(sig["diam"].items(), key=lambda kv: abs(kv[0] - value))[1] if sig.get("diam") else None
            elif (m := re.fullmatch(r"bore(\d+)_d", key)):
                s = sig["bore"][int(m.group(1)) - 1]
            v, snapped = snap(float(value), s)
            doc = (f"estimated from the photos {names}: sigma {s:.2f} mm (k = 1), U95 {2 * s:.2f} mm; measure it before "
                   "a fit depends on it" if s is not None else f"estimated from the photos {names}")
            if snapped:
                doc += f"; read {float(value):.2f}, taken as {v:g} (the nearest 0.5 mm, within its uncertainty)"
            self.params.append({"key": key, "label": label, "value": v, "min": 0.0, "max": round(max(4 * abs(v) + 10, 10), 1),
                                "step": step or 0.1, "unit": "mm", "group": group, "feature": feature, "doc": doc,
                                "provenance": "assumed", "sigma_mm": None if s is None else round(s, 4)})
            return v
    book = PhotoBook([])
    src, values = tocad.source(conv["model"], book, title, names)
    boss = conv["model"].get("boss")
    if boss:
        src, values = _with_boss(src, values, book.params, boss, names)
    head = (f'"""{title}: rebuilt from the photos {names} by Form Studio (photos_to_cad).\n\n'
            "Every size is a parameter, and every one is assumed: estimated from the photos at the scale their "
            "reference gave,\nwith the sigma in its note. Measure what a fit depends on.\n\"\"\"")
    end = src.index('"""', 3) + 3
    src = head + src[end:]
    src = src.replace(repr("Rebuilt from the drawing " + names), repr("Rebuilt from the photos " + names))
    # a rounding the kernel cannot make leaves the body as it was; prepare() finds every such feature on the built
    # solid and names it in the result and in its parameters' notes, so nothing is skipped without a word
    src = re.sub(r"        return (fillet|chamfer)\((.*)\) if edges else body\n",
                 lambda m: ("        if not edges:\n            return body\n        try:\n"
                            f"            return {m.group(1)}({m.group(2)})\n"
                            "        except Exception:      # noqa: BLE001 - reported by photos_to_cad as not applied\n"
                            "            return body\n"), src)
    return src, values, book.params


def snap(value: float, sigma: float | None, step: float = 0.5) -> tuple[float, bool]:
    """A size read off a photo, as a designer would write it: the nearest `step` (0.5 mm) when that lies within
    twice its uncertainty (at least 0.15 mm), else to 0.01 mm. Returns (value, snapped)."""
    q = round(value / step) * step
    if abs(q - value) <= max(2 * (sigma or 0.0), 0.15):
        return float(q), abs(q - value) > 0.005
    return round(value, 2), False


BOSS_METHOD = """
    @feature('Round boss')
    def round_boss(self, v, body):
        # the views show a block of one width shaded like a cylinder: the boss is round, not the square column the
        # front and right outlines intersect to; everything below its foot level stays as it was
        c = self.ctx
        z0 = c['z'][{zi}]
        keep = _prism([(0.0, 0.0), (c['x'][-1], 0.0), (c['x'][-1], c['y'][-1]), (0.0, c['y'][-1])], ('x', 'y'), 'z',
                      c['z'][0] - EXT, z0)
        keep = keep + _cyl('z', {{'x': v["boss_x"], 'y': v["boss_y"]}}, v["boss_d"] / 2, z0 - EXT, c['z'][-1] + EXT)
        return body & keep
"""


def _with_boss(src: str, values: dict, params: list, boss: dict, names: str):
    """The design source with a round boss: parameters boss_d, boss_x, boss_y and a feature after the outlines that
    keeps the body below the boss's foot and, above it, only what lies inside the cylinder."""
    import re
    zlv = re.search(r"z = \[([^\]]*)\]", src)
    nz = len(zlv.group(1).split(",")) if zlv else 3
    zs = sorted({round(x, 4) for x in [0.0] + [values.get(f"z{i}", 0.0) for i in range(1, nz)]})
    zi = min(range(len(zs)), key=lambda i: abs(zs[i] - snap(boss["z0"], boss.get("sigma"))[0]))
    rows = []
    for key, label, val in (("boss_d", "Boss diameter", boss["d"]), ("boss_x", "Boss centre X", boss["x"]),
                            ("boss_y", "Boss centre Y", boss["y"])):
        v, sn = snap(float(val), boss.get("sigma"))
        doc = (f"estimated from the photos {names}: a round boss (the front and side views show one width, shaded like "
               f"a cylinder); sigma {boss.get('sigma', 0.1):.2f} mm (k = 1)"
               + (f"; read {float(val):.2f}, taken as {v:g} (the nearest 0.5 mm, within its uncertainty)" if sn else ""))
        params.append({"key": key, "label": label, "value": v, "min": 0.0, "max": round(max(4 * abs(v) + 10, 10), 1),
                       "step": 0.1, "unit": "mm", "group": "form", "feature": "round_boss", "doc": doc,
                       "provenance": "assumed", "sigma_mm": boss.get("sigma")})
        values[key] = v
        rows.append(f"        Param({key!r}, {label!r}, {v!r}, 0.0, {round(max(4 * abs(v) + 10, 10), 1)!r}, 0.1, 'mm', "
                    f"'form', 'round_boss', {doc!r}, 'assumed'),")
    i = src.index("    ]\n", src.index("    params = ["))
    src = src[:i] + "\n".join(rows) + "\n" + src[i:]
    m = re.search(r"\n    @feature\('(Round \d|Hole \d|Chamfer)", src)
    meth = BOSS_METHOD.format(zi=zi)
    src = (src[:m.start()] + "\n" + meth.rstrip("\n") + src[m.start():]) if m else src.rstrip("\n") + "\n" + meth
    return src, values


def _cylinders(shape) -> list:
    """(radius, axis direction, a point on the axis) of every cylindrical face."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    out = []
    for f in shape.faces():
        ad = BRepAdaptor_Surface(f.wrapped)
        if ad.GetType() == GeomAbs_Cylinder:
            c = ad.Cylinder()
            d, p = c.Axis().Direction(), c.Axis().Location()
            out.append((c.Radius(), np.array([d.X(), d.Y(), d.Z()]), np.array([p.X(), p.Y(), p.Z()])))
    return out


def check_features(conv: dict, shape) -> list:
    """Every rounding and cut of the model looked for on the built solid: the ones not there, with the reason."""
    m = conv["model"]
    cyl = _cylinders(shape)
    lo = np.array([shape.bounding_box().min.X, shape.bounding_box().min.Y, shape.bounding_box().min.Z])
    out = []

    def has(r, axis, near=None, dist=None, tol_r=0.26):     # sizes are snapped to 0.5 mm within their uncertainty
        ax = np.eye(3)["xyz".index(axis)]
        for R, d, p in cyl:
            if abs(R - r) > max(tol_r, 1e-3 * r) or abs(abs(d @ ax) - 1) > 1e-4:
                continue
            if near is None:
                return True
            q = (p - lo) - ((p - lo) @ ax) * ax
            if abs(np.linalg.norm(q - near) - (dist or 0.0)) <= max(0.5 * (dist or 0.0), 0.4):
                return True
        return False
    if m["route"] == "prismatic":
        for k, c in enumerate(m["corners"], 1):
            a, b = c["axes"]
            pt = np.zeros(3)
            pt["xyz".index(a)], pt["xyz".index(b)] = c["at"]
            if has(c["r"], c["normal"], pt, c["r"] * math.sqrt(2)):
                continue
            ax = "xyz".index(c["normal"])
            edge = False
            for e in shape.edges():
                t = e.tangent_at(0.5)
                if abs(abs((t.X, t.Y, t.Z)[ax]) - 1) > 1e-6:
                    continue
                q = np.array([e.center().X, e.center().Y, e.center().Z]) - lo
                if all(abs(q[i] - pt[i]) < 1e-3 for i in range(3) if i != ax):
                    edge = True
                    break
            out.append({"feature": f"round_{k}", "view": c["view"],
                        "what": f"fillet r={c['r']:.2f} on the {c['normal'].upper()} edge at "
                                f"{a}={c['at'][0]:.2f}, {b}={c['at'][1]:.2f}",
                        "reason": "fillet failed in the kernel: the edge is there but could not be rounded" if edge
                                  else "edge missing after intersection"})
        for k, h in enumerate(m["holes"], 1):
            pt = np.zeros(3)
            for a_, x in h["at"].items():
                pt["xyz".index(a_)] = x
            if not has(h["segs"][0]["r"], h["axis"], pt, 0.0):
                out.append({"feature": f"hole_{k}", "view": h["view"], "what": f"hole Ø{2 * h['segs'][0]['r']:.2f}",
                            "reason": "no cylinder of that diameter on the built solid: the hole misses the material"})
    else:
        for k, b_ in enumerate(m["bores"], 1):
            if not has(b_["r"], m["axis"]):
                out.append({"feature": f"bore_{k}", "view": m["end_view"], "what": f"bore Ø{2 * b_['r']:.2f}",
                            "reason": "no cylinder of that diameter on the built solid"})
    return out


def _mark(src: str, params: list, missed: list) -> str:
    """Name each feature not applied in its parameters' notes and at the top of the source."""
    for na in missed:
        for p in params:
            if p["feature"] != na["feature"]:
                continue
            new = p["doc"] + f"; NOT APPLIED: {na['what']}: {na['reason']}"
            src = src.replace(repr(p["doc"]), repr(new), 1)
            p["doc"] = new
            p["not_applied"] = na["reason"]
    if missed:
        lines = "\n".join(f"#   {na['feature']}: {na['what']}: {na['reason']}" for na in missed)
        cut = src.index('"""', 3) + 3
        src = src[:cut] + "\n# Not applied on the built solid (photos_to_cad):\n" + lines + src[cut:]
    return src


def prepare(conv: dict, title: str, names: str):
    """Source, values and parameters, built here once to find every feature that is not on the solid."""
    from .drawing import tocad
    src, values, params = source(conv, title, names)
    shape = tocad.build_in_process(src, values)
    missed = check_features(conv, shape)
    src = _mark(src, params, missed)
    return src, values, params, shape, list(conv.get("not_applied", [])) + missed


# ── 6. residual: the built design drawn in each photo's view, against the photo's silhouette ─────────────────────

def _uv(tris: np.ndarray, view: str):
    (ua, us), (va, vsn) = VIEW_AXES[view]
    i, j = "xyz".index(ua), "xyz".index(va)
    return tris[..., i] * us, tris[..., j] * vsn


def mesh_mask(tris: np.ndarray, view: str, g: float, shape: tuple | None = None, pad: int = 4):
    """The silhouette of triangles (n, 3, 3) in a view as a boolean image, g mm per pixel, its lower-left corner at
    the silhouette's lower-left (the photo's outline starts there too). Uses the bench renderer's rasteriser."""
    from .render import _raster
    U, V = _uv(tris, view)
    u0, v0 = U.min(), V.min()
    Wu, Wv = U.max() - u0, V.max() - v0
    w, h = shape or (int(math.ceil(Wu / g)) + 2 * pad + 1, int(math.ceil(Wv / g)) + 2 * pad + 1)
    X = (U - u0) / g + pad
    Y = (h - pad) - (V - v0) / g
    Z = np.zeros_like(X)
    _z, ib = _raster(X, Y, Z, w, h)
    return ib >= 0, (Wu, Wv)


def photo_mask(v: dict, g: float, shape: tuple, pad: int = 4):
    """The photo's silhouette (outline minus its round holes, as traced) on the same grid."""
    from PIL import Image, ImageDraw
    w, h = shape
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    (_ua, us), (_va, vsn) = v["axes"]
    Wu, Wv = v["size"]

    def px(p):
        u = p[0] if us > 0 else Wu - p[0]
        y = p[1] if vsn > 0 else Wv - p[1]
        return (u / g + pad, (h - pad) - y / g)
    d.polygon([px(p) for p in v["outline"]], fill=255)
    for lp in v["loops"][1:]:
        if len(lp) == 1 and lp[0]["k"] == "circle":
            c, r = lp[0]["c"], lp[0]["r"]
            cx, cy = px(c)
            d.ellipse([cx - r / g, cy - r / g, cx + r / g, cy + r / g], fill=0)
        else:
            d.polygon([px(q["a"]) for q in lp], fill=0)
    return np.asarray(im) > 127


def _edge_points(mask: np.ndarray, g: float) -> np.ndarray:
    loops = PT.contours(mask.astype(float), 0.5)
    return np.concatenate(loops) * g if loops else np.zeros((0, 2))


def _nearest(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    out = np.empty(len(A))
    for k in range(0, len(A), 2000):
        a = A[k:k + 2000]
        out[k:k + 2000] = np.sqrt(((a[:, None, :] - B[None, :, :]) ** 2).sum(-1)).min(axis=1)
    return out


def residual(tris: np.ndarray, vs: list) -> list:
    """Per view: IoU and contour distances (mm) between the built solid's silhouette and the photo's."""
    rows = []
    for v in vs:
        g = max(0.05, min(v["px_mm"], 0.25))
        U, V = _uv(tris, v["view"])
        Wu, Wv = max(U.max() - U.min(), v["size"][0]), max(V.max() - V.min(), v["size"][1])
        shape = (int(math.ceil(Wu / g)) + 9, int(math.ceil(Wv / g)) + 9)
        m, _ = mesh_mask(tris, v["view"], g, shape)
        p = photo_mask(v, g, shape)
        inter, union = float((m & p).sum()), float((m | p).sum())
        A, B = _edge_points(m, g), _edge_points(p, g)
        if len(A) and len(B):
            dd = np.concatenate([_nearest(A[::2], B), _nearest(B[::2], A)])
            dist = {"mean_mm": round(float(dd.mean()), 3), "p95_mm": round(float(np.percentile(dd, 95)), 3),
                    "max_mm": round(float(dd.max()), 3)}
        else:
            dist = {}
        rows.append({"photo": v["file"], "view": v["view"], "iou": round(inter / union, 4) if union else 0.0,
                     "contour_distance": dist, "grid_mm": g,
                     "photo_pixel_mm": round(v["px_mm"], 4),
                     "how": "the built solid's tessellation drawn in this view and laid on the photo's silhouette, both "
                            "from their lower-left corner (measured; between the model and the photo)"})
    return rows


def tris_of(view_data: dict) -> np.ndarray:
    from .render import _arr
    out = []
    for m in view_data["mesh"]:
        P = _arr(m["positions"], np.float32, 3).astype(np.float64)
        T = _arr(m["indices"], np.uint32, 3)
        out.append(P[T])
    return np.concatenate(out)


# ── in a Studio ──────────────────────────────────────────────────────────────────────────────────────────────────

def _public(conv: dict) -> dict:
    return {k: v for k, v in conv.items() if not k.startswith("_") and k != "model"} | (
        {"model": ({"route": "prismatic",
                    "profiles": [{"view": p["view"], "corners": len(p["poly"])} for p in conv["model"]["profiles"]],
                    "holes": len(conv["model"]["holes"]), "rounded_corners": len(conv["model"]["corners"])}
                   if conv["model"]["route"] == "prismatic" else
                   {"route": "revolve", "axis": conv["model"]["axis"], "steps": len(conv["model"]["steps"]),
                    "bores": len(conv["model"]["bores"])})}
        if "model" in conv else {})


def run(st, photos: list, views: list | None = None, reference=None, dimension: dict | None = None,
        name: str = "", create: bool = True, part_at: list | None = None) -> dict:
    """read(), then design_brief and create_design (purpose "model"), then the residual against each photo."""
    from . import staged
    from .studio import StudioError
    try:
        conv = read(photos, views, reference, dimension, part_at)
    except (MultiPhotoError, PT.PhotoError) as e:
        raise StudioError(str(e), getattr(e, "hint", ""), status=422) from None
    if conv["status"] != "ready":
        return _public(conv)
    names = ", ".join(v["file"] for v in conv["_vs"])
    title = name or "Part from photos"
    src, values, params, _shape, missed = prepare(conv, title, names)
    out = _public(conv)
    out["not_applied"] = missed
    out["parameters"] = [{"key": p["key"], "label": p["label"], "value": p["value"], "provenance": p["provenance"],
                          "sigma_mm": p["sigma_mm"], **({"not_applied": p["not_applied"]} if "not_applied" in p else {})}
                         for p in params]
    out["caveats"] = ["Every size is estimated from the photos (assumed, never measured): measure what a fit depends on "
                      "(ask_measurement).",
                      "Not in the sigma: parallax (a deep object is not in the reference's plane), lens distortion, a camera "
                      "not square on to the face; hidden features (blind holes, pockets, undercuts) are not seen."]
    if not create:
        out["source"] = src
        return out
    S = conv["model"]["size"]
    tol = max(2 * conv["sizes"][a]["sigma_mm"] for a in "xyz")
    # the sizes as the design writes them (snap: the nearest 0.5 mm within their uncertainty), so the brief's
    # contract checks the model against what it was built to, not against the photo's reading error
    S = {a: snap(S[a], conv["sizes"][a]["sigma_mm"])[0] for a in "xyz"}
    dims = {f"size_{r['id'][-1]}" if r["id"].startswith("size_") else r["id"]:
            {"value": r["value_mm"], "unit": "mm", "source": "assumed",
             "note": f"estimated from photos, sigma {r['sigma_mm']} mm"} for r in conv["dimensions"]}
    b = staged.save_brief(st, title, f"Rebuild {title.lower()} from {len(conv['_vs'])} photo(s) ({names}) as an editable "
                          + ("turned part: the profile view's steps revolved about the end view's axis, bores cut."
                             if conv["route"] == "revolve" else
                             "prismatic part: the views' outlines extruded and intersected, round through holes cut."),
                          requirements=[f"overall size {S['x']:g} x {S['y']:g} x {S['z']:g} mm (estimated from photos)"],
                          dimensions=dims, constraints=["every size assumed: estimated from photos"],
                          unknowns=[u["photo"] + ": " + u["reason"] for u in conv["unusable"]]
                          + ["hidden features (blind holes, pockets) a silhouette cannot show"],
                          purpose="model", references=[str(p) for p in photos],
                          assertions=[{"kind": "bbox", "size": [round(S["x"], 3), round(S["y"], 3), round(S["z"], 3)],
                                       "tol": round(max(tol, 0.1), 3)}])
    p = st.create_design(title, src, brief=f"Rebuilt from the photos {names}", purpose="model")
    staged.attach_pending(st, p["id"], b["id"])
    p = st.load(p["id"])
    tris = tris_of(st.view(p))
    out.update(project=p["id"], revision=p["head"], brief=b["id"], residual=residual(tris, conv["_vs"]))
    from . import outputs                           # its STEP, STL and 3MF without being asked
    ens = outputs.ensure(st, p["id"])
    if ens:
        out["files"] = ens["note"]
    lo, hi = tris.reshape(-1, 3).min(0), tris.reshape(-1, 3).max(0)
    out["built_bbox_mm"] = [round(float(x), 3) for x in hi - lo]
    return out


def register_tools(mcp, studio, run_async, RO, RW, origin) -> None:
    @mcp.tool(annotations=RW)
    async def photos_to_cad(photos: list[str], views: list[str] | None = None, reference: dict | list | None = None,
                            dimension: dict | None = None, name: str = "", create: bool = True,
                            part_at: list | None = None) -> dict:
        """Several photos of one object (front, side, top) to an editable parametric design. photos: absolute paths
        of pictures the person gave, each square on to one face, the object on a plain background. views: one per
        photo, front | side (= right) | top | back | left | bottom (default: front, right, top in order, said to be
        assumed). reference: the scale object, for every photo or a list per photo: {"kind": "card"} (default, a
        bank card 85.60 x 53.98 mm), {"kind": "coin", "coin": "eur_1" | "diameter_mm": d}, {"kind": "scale",
        "points": [[x, y], [x, y]], "length_mm": L} (ruler marks), or {"kind": "none"}: that photo's scale comes
        from a view that has one, over the size both show. dimension: a length the person measured, {"axis": "x" |
        "y" | "z", "mm": L, "tolerance_mm": t} (x across the front, y the depth, z the height): scales photos
        without a reference, or gives a size no photo shows. Each photo is traced (photo_profile's silhouette,
        holes, lines and arcs), the views are combined (sizes seen twice: weighted mean, conflicts reported) and
        written as the drawing-to-CAD FeatureDesign: outlines extruded and intersected, quarter-round corners as
        fillets, round openings as through holes; when one view is a circle and another shows the profile along
        its axis, a turned part (steps revolved, bores on the axis). A round outline with no profile view is
        approximated as a box and says so. not_applied lists every feature that is not on the built solid
        (a fillet whose edge is missing after the intersection, an off-axis or cross hole on a turned part) with
        the reason; the same words are in those parameters' notes. Then design_brief (every dimension "assumed") and create_design
        (purpose "model"). Returns dimensions (value, sigma at k = 1 and U95, the views it came from; every one
        assumed, never measured), the parameters with their sigma, unusable photos and why, and residual: per
        photo the built design's silhouette against the photo's (IoU, mean / p95 / max contour distance in mm,
        measured). status "ask": a size no photo shows; put the question to the person. create=False returns the
        source without making a design."""
        st = studio()
        return await run_async(run, st, photos, views, reference, dimension, name, create, part_at)
