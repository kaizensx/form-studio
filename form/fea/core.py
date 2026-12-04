"""One strength study from geometry to a result with its stated error (runs in the FEA engine's Python).

    result, field = run(geometry, spec, progress=None, cancelled=None)

`spec` (millimetres, newtons, MPa; every face is {"samples": [[x, y, z], ...], "area": mm2}, points on the face):

    {"kind": "static" | "modal" | "buckling" | "thermal",
     "materials": [{"name", "E": MPa, "nu", "density": kg/m3, "yield": MPa | None, "k": W/(m K), "cte": 1/K,
                    "centre": [x, y, z]}],   # one per solid
     "thermal": {"reference": C, "conditions": [...]},   # form/fea/thermal.py; with kind "static": thermal stress
     "fixtures": [{"type": "fixed" | "roller" | "pin", "faces": [...], "axis": [x, y, z] (pin)},
                  {"type": "hold", "faces": [...], "directions": [[x, y, z], ...]},   # no movement along these;
                                                # with "faces_b": only on the edge the two face sets share
                  {"type": "displacement", "faces": [...], "vector": [ux, uy, uz]},  # mm; None: that one is free
                  {"type": "spring", "faces": [...], "k_normal": N/mm3, "k_tangent": N/mm3}],   # an elastic support;
                                                # "total": true when k is the face's whole stiffness in N/mm
     "loads": [{"type": "force", "faces": [...], "vector": [Fx, Fy, Fz]},          # N, spread evenly over the faces
               {"type": "pressure", "faces": [...], "value": MPa},                 # pushes on the face
               {"type": "preload", "faces": [...], "faces_b": [...], "force": N},  # a clamping pair, see below
               {"type": "gravity", "vector": [gx, gy, gz]},                        # mm/s2 (9806.65 for 1 g)
               {"type": "moment", "faces": [...], "vector": [Mx, My, Mz]},         # N mm, a couple on the faces
               {"type": "remote_force", "faces": [...], "vector": [F], "point": [x, y, z]},   # F acting at a point
               {"type": "bearing", "faces": [...], "vector": [F], "axis": [x, y, z]}],        # a pin on a bore
     "load_cases": [{"name": ..., "loads": [...]}],    # each solved alone (with "loads" in every one); the lowest
                                                       # safety factor governs
     each material may carry "criterion": "von_mises" | "max_principal" (brittle: the largest principal stress
     against "uts", the smallest against "ucs"; Rankine), "uts" and "ucs" in MPa
     "modes": 6, "mesh": {"h0", "levels_max", "dof_max", "budget_s", "tol_disp", "tol_stress", "tol_freq",
                          "singular_radius"}}

What makes the result honest:

* **Refinement until it stops changing.** The solid is meshed again, finer, at least three times. For a static study
  the next mesh is finer where the error indicator of the last one is large (Zienkiewicz-Zhu stress recovery), so
  fillets, holes and load paths get the elements. Every level is kept: unknowns, strain energy, largest displacement,
  peak von Mises stress and the indicator. The stated error of a quantity is twice its last change (or the
  remaining change by Aitken's extrapolation, when larger) where the levels shrink steadily, and twice the larger
  of the last two changes where they go up and down (twice their sum where they move one way without shrinking).
  It is an estimate with a margin, not a bound. A study that does not reach its tolerance says so (`converged: false`) and gives no safety factor.
* **Singularities are named.** At a sharp inside corner the elastic stress is unbounded: the number there grows with
  every refinement and means nothing. Such edges are found on the mesh (two faces meeting at more than 180 degrees
  inside the solid), refinement is held back there, and stress within `singular_radius` of them is left out of the
  peak and the safety factor, and reported as left out. The edge of a fixed face and the edge of a loaded face are
  treated the same way when the peak is there and the stress there rises at each of the last two refinements, by
  more than 8 % in all. A zone that is left out stays out.
* **Equilibrium is checked.** The reactions at the supports balance the applied loads to a stated residual; a study
  that fails the balance fails.
* **A hand estimate beside it.** Where the part reads as a prismatic bar fixed at one end, the beam-theory stress
  and deflection are given next to the simulated ones (form/fea/hand.py; evidence: computed, closed form).
* **Supports must hold the part.** A static or buckling study whose supports leave a rigid motion free is refused,
  with the number of free motions.

A moment is a couple: a traction that varies linearly over the faces, t = w x r with r from the faces' centroid and
w = J^-1 M (J the faces' area inertia tensor), so it sums to no force and to the moment M. On a circular end face it is
the shear of Saint-Venant torsion (tau = T r / J), on a flat face in bending the linear stress of M c / I. A remote
force is that force at the faces' centroid plus the couple (p - c) x F. A bearing load is the pressure of a pin on a
bore: p0 cos(theta) on the half that faces the load, none on the other, scaled so that it sums to F (the cosine
distribution of a pin bearing). A spring is an elastic foundation: force per area = k times the movement. A
prescribed displacement holds the faces at that movement.

Bolt preload is a modelled connector: two equal and opposite forces pressing the two face sets towards each other
along the line between their centres. The bolt itself (its stiffness, the loss of preload when the joint opens) is not
in the model. Several solids are bonded where their faces touch (a shared mesh); sliding or opening contact is not
modelled.
"""
from __future__ import annotations

import base64
import time

import numpy as np

from . import mesh as mesh_mod
from . import solve as S

ENGINE_VERSION = 1
G0 = 9806.65                                   # standard gravity, mm/s2
DEFAULTS = {"levels_min": 3, "levels_max": 7, "dof_max": 600_000, "budget_s": 90.0, "tol_disp": 0.01,
            "tol_stress": 0.05, "tol_freq": 0.01, "tol_buckling": 0.02, "tol_temp": 0.01, "growth": 2.4, "balance": 1e-6}
EIG_DOF_MAX = 160_000                          # modal and buckling: many solves with one matrix, factored once
GLOBAL_SHRINK = 0.85                           # the largest element allowed shrinks by this at every refinement
MIN_GROWTH = 1.5                               # a refinement has at least this many times the elements of the last
GROWTH = 0.08                                  # stress at a fixture or load edge that rises this much over two
                                               # refinements, and at each, is growing without bound, not converging
MARGIN = 2.0                                   # the stated error is this times the change the refinements show
REENTRANT_DEG = 15.0                           # faces meeting at an inside corner sharper than this are singular
ASSUMPTIONS = ["linear elastic material (stress proportional to strain; no yielding, creep or fatigue)",
               "small strain and small displacement (the load does not change the shape it acts on)",
               "isotropic, homogeneous material in each solid (a printed part: solid, no layers or infill)",
               "curved faces are followed by quadratic element sides, not exactly",
               "supports are rigid and loads are spread evenly over the picked faces",
               "several solids are bonded where they touch; sliding or opening contact is not modelled"]


THERMAL_ASSUMPTIONS = ["steady state: temperatures no longer change with time",
                       "conductivity and expansion do not change with temperature and are the same in every direction",
                       "no radiation; a face with no thermal condition is insulated"]


class StudyError(RuntimeError):
    def __init__(self, message: str, hint: str = "", kind: str = "study"):
        super().__init__(message)
        self.hint, self.kind = hint, kind


def _b64(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


# ---- the model on one mesh ---------------------------------------------------------------------------------------

class Model:
    """Faces, materials, supports and loads of a spec, resolved on one mesh."""

    def __init__(self, geo, m, spec, faces):
        self.geo, self.m, self.spec, self.faces = geo, m, spec, faces
        self.sp = S.Space(m)
        self.surf = mesh_mod.surface(m)
        mats = spec["materials"]
        dom = self._domains(mats)
        self.dom_mat = dom
        md = dom[m.dom]
        self.E = np.array([mats[k]["E"] for k in range(len(mats))], float)[md]
        self.nu = np.array([mats[k]["nu"] for k in range(len(mats))], float)[md]
        self.rho = np.array([(mats[k].get("density") or 0.0) * 1e-12 for k in range(len(mats))], float)[md]
        ys = [mats[k].get("yield") for k in range(len(mats))]
        self.has_yield = all(y for y in ys)
        self.yld = np.array([float(y) if y else np.nan for y in ys])[md]
        # the failure criterion of each material: von Mises against yield (ductile), or the largest principal stress
        # against the ultimate tensile strength and the smallest against the compressive one (brittle, Rankine)
        self.crit = [mats[k].get("criterion") or "von_mises" for k in range(len(mats))]
        st_ = [mats[k].get("uts") or mats[k].get("yield") for k in range(len(mats))]
        self.has_tensile = all(x for x in st_)
        self.St = np.array([float(x) if x else np.nan for x in st_])[md]
        self.Sc = np.array([float(mats[k].get("ucs") or x) if x else np.nan for k, x in enumerate(st_)])[md]
        self.lam, self.mu = S.lame(self.E, self.nu)
        self.dom = m.dom if len(np.unique(m.dom)) > 1 else None
        # thermal: conductivity W/(mm K) and expansion 1/K per element (0 where the material has none sourced)
        self.k = np.array([(mats[i].get("k") or 0.0) * 1e-3 for i in range(len(mats))], float)[md]
        self.alpha = np.array([(mats[i].get("cte") or 0.0) for i in range(len(mats))], float)[md]
        self.has_cte = all(mats[i].get("cte") for i in range(len(mats)))
        # a printed part as a layered (transversely isotropic) solid: the elasticity tensor of every material
        self.md = md
        self.layers = [mats[i].get("layers") for i in range(len(mats))]
        self.layered = any(self.layers)
        self.aniso = None
        self.axes = [None] * len(mats)
        if self.layered:
            self.set_axes([ly["axis"] if ly else None for ly in self.layers])

    def set_axes(self, axes) -> None:
        """(Re)build the elasticity tensors with these build directions (one per material; None: isotropic)."""
        mats = self.spec["materials"]
        C, Sc = [], []
        for i, mt in enumerate(mats):
            ly = self.layers[i]
            if ly and axes[i] is not None:
                c, sc = S.transverse_isotropic(ly["E_p"], ly["E_z"], ly["nu_p"], ly["nu_zp"], ly["G_zp"], axes[i])
            else:
                lam, mu = S.lame(mt["E"], mt["nu"])
                c = S.isotropic_tensor(float(lam), float(mu))
                sc = S.transverse_isotropic(mt["E"], mt["E"], mt["nu"], mt["nu"], mt["E"] / (2 * (1 + mt["nu"])), [0, 0, 1])[1]
            C.append(c)
            Sc.append(sc)
        self.aniso = (C, Sc, self.md)
        self.axes = [None if a is None else (np.asarray(a, float) / np.linalg.norm(a)) for a in axes]

    def stiffness(self):
        return self.sp.stiffness_c(self.aniso[0], self.md) if self.aniso else self.sp.stiffness(self.lam, self.mu)

    def stress_of(self, u, thermal=None) -> dict:
        return self.sp.stress(u, self.lam, self.mu, self.dom, thermal=thermal, aniso=self.aniso)

    def _domains(self, mats) -> np.ndarray:
        """Material number of each mesh solid: the material whose solid centre is nearest."""
        cs = mesh_mod.solid_centres(self.geo)
        if len(mats) == 1:
            return np.zeros(len(cs), dtype=int)
        if any(not mt.get("centre") for mt in mats):
            raise StudyError("A study of several solids needs each material's solid (its centre).")
        pts = np.array([mt["centre"] for mt in mats], float)
        return np.array([int(np.argmin(np.linalg.norm(pts - np.array(c["centre"]), axis=1))) for c in cs])

    def tris(self, face_ids) -> np.ndarray:
        return np.where(np.isin(self.m.face, list(face_ids)) & self.surf["outside"])[0]

    def node_normals(self, tris):
        """Nodes of the triangles and the outward normal of the (curved) surface at each."""
        return self.sp.node_normals(tris)

    def constraints(self) -> S.Constraints:
        con = S.Constraints(self.sp)
        for fx, ids in zip(self.spec.get("fixtures") or [], self.faces["fixtures"]):
            ids_b = None
            if isinstance(ids, tuple):
                ids, ids_b = ids
            tr = self.tris(ids)
            if len(tr) == 0:
                raise StudyError("A support's face has no triangles on the outside of the mesh.")
            if fx["type"] == "fixed":
                con.fix(self.sp.tri_nodes(tr).ravel())
            elif fx["type"] == "roller":
                nodes, nrm = self.node_normals(tr)
                con.hold(nodes, nrm)
            elif fx["type"] == "pin":
                ax = np.asarray(fx["axis"], float)
                ax /= np.linalg.norm(ax)
                nodes, nrm = self.node_normals(tr)
                nrm = nrm - (nrm @ ax)[:, None] * ax[None, :]
                nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-300)[:, None]
                con.hold(nodes, nrm)
                con.hold(nodes, ax)
            elif fx["type"] == "displacement":
                nodes = np.unique(self.sp.tri_nodes(tr))
                for i, g in enumerate(fx["vector"]):
                    if g is not None:
                        con.hold(nodes, np.eye(3)[i], float(g))
            elif fx["type"] == "spring":
                continue                                  # not a constraint: its stiffness is added to K (springs())
            elif fx["type"] == "hold":
                nodes = np.unique(self.sp.tri_nodes(tr))
                if ids_b is not None:                     # only the edge the two face sets share
                    nodes = np.intersect1d(nodes, np.unique(self.sp.tri_nodes(self.tris(ids_b))))
                    if len(nodes) == 0:
                        raise StudyError("The two face sets of a support share no edge.")
                for d in fx["directions"]:
                    d = np.asarray(d, float)
                    con.hold(nodes, d / np.linalg.norm(d))
            else:
                raise StudyError(f"Unknown support type “{fx['type']}” (fixed, roller, pin, hold, displacement, spring).")
        return con

    def springs(self):
        """The elastic supports' stiffness (an elastic foundation on each spring's faces), or None."""
        Ks = None
        for fx, ids in zip(self.spec.get("fixtures") or [], self.faces["fixtures"]):
            if fx["type"] != "spring":
                continue
            tr = self.tris(ids)
            if len(tr) == 0:
                raise StudyError("A spring's face has no triangles on the outside of the mesh.")
            kn, kt = float(fx.get("k_normal") or 0.0), float(fx.get("k_tangent") or 0.0)
            if fx.get("total"):                           # the face's whole stiffness (N/mm): spread over its area
                a = float(self.sp.tri_area(tr).sum())
                kn, kt = kn / a, kt / a
            k = self.sp.surface_spring(tr, kn, kt)
            Ks = k if Ks is None else Ks + k
        return Ks

    def face_centre(self, tris):
        a, b, c = (self.m.P[self.m.S[tris][:, i]] for i in range(3))
        w = self.surf["area"][tris]
        return ((a + b + c) / 3 * w[:, None]).sum(axis=0) / w.sum()

    def load_vector(self) -> tuple[np.ndarray, list]:
        f = np.zeros(self.sp.ndof)
        info = []
        for ld, ids in zip(self.spec.get("loads") or [], self.faces["loads"]):
            t = ld["type"]
            if t == "gravity":
                if not np.any(self.rho > 0):
                    raise StudyError("Gravity needs the material's density.")
                fi = self.sp.body(self.rho, ld["vector"])
            elif t == "force":
                tr = self.tris(ids)
                area = self.sp.tri_area(tr).sum()
                fi = self.sp.traction(tr, np.asarray(ld["vector"], float) / area)
            elif t == "pressure":
                tr = self.tris(ids)
                fi = self.sp.traction(tr, pressure=float(ld["value"]))
            elif t in ("moment", "remote_force"):
                tr = self.tris(ids)
                X, _n, wa = self.sp.surface_points(tr)
                A = float(wa.sum())
                c = np.einsum("nq,nqj->j", wa, X) / A
                r = X - c
                J = np.einsum("nq,nqk,nqk->", wa, r, r) * np.eye(3) - np.einsum("nq,nqi,nqj->ij", wa, r, r)
                F = np.asarray(ld.get("vector") if t == "remote_force" else [0.0, 0.0, 0.0], float)
                M = np.asarray(ld["vector"], float) if t == "moment" else np.cross(np.asarray(ld["point"], float) - c, F)
                if np.any(M):
                    w, *_ = np.linalg.lstsq(J, M, rcond=1e-9)
                    if np.linalg.norm(J @ w - M) > 1e-6 * np.linalg.norm(M):
                        raise StudyError("A moment cannot act about an axis on which its faces have no lever (a face "
                                         "that is a line along that axis).", "Pick a face with some area around the axis.")
                else:
                    w = np.zeros(3)
                fi = self.sp.traction_field(tr, lambda Xq, nq: F[None, None, :] / A + np.cross(w[None, None, :], Xq - c))
            elif t == "bearing":
                tr = self.tris(ids)
                F = np.asarray(ld["vector"], float)
                ax = np.asarray(ld["axis"], float) if ld.get("axis") else None
                if ax is not None:
                    ax = ax / np.linalg.norm(ax)
                    F = F - (F @ ax) * ax
                if not np.linalg.norm(F) > 0:
                    raise StudyError("A bearing load must act across the bore, not along its axis.")
                d = F / np.linalg.norm(F)

                def cosine(Xq, nq):                       # pressure p0 cos(theta) where the face looks against d
                    if ax is not None:
                        nq = nq - np.einsum("nqj,j->nq", nq, ax)[:, :, None] * ax
                        nq = nq / np.maximum(np.linalg.norm(nq, axis=2), 1e-300)[:, :, None]
                    cth = np.maximum(-np.einsum("nqj,j->nq", nq, d), 0.0)
                    return -cth[:, :, None] * nq
                _x, nq, wa = self.sp.surface_points(tr)
                unit = np.einsum("nqj,nq->j", cosine(_x, nq), wa)
                if not unit @ d > 0:
                    raise StudyError("No part of the bearing's face looks against the load: the pin would lift off.",
                                     "Pick the bore's wall (a cylindrical face) and a load across it.")
                p0 = float(np.linalg.norm(F) / (unit @ d))
                fi = self.sp.traction_field(tr, lambda Xq, nq: p0 * cosine(Xq, nq))
            elif t == "preload":
                ta, tb = self.tris(ids[0]), self.tris(ids[1])
                d = self.face_centre(tb) - self.face_centre(ta)
                if ld.get("axis"):
                    ax = np.asarray(ld["axis"], float)
                    d = ax * np.sign(ax @ d or 1.0)
                d = d / np.linalg.norm(d)
                N = float(ld["force"])
                fi = self.sp.traction(ta, N * d / self.sp.tri_area(ta).sum()) + \
                    self.sp.traction(tb, -N * d / self.sp.tri_area(tb).sum())
            else:
                raise StudyError(f"Unknown load type “{t}” (force, pressure, preload, gravity, moment, remote_force, "
                                 "bearing).")
            f += fi
            row = {"type": t, "resultant_N": [float(x) for x in fi.reshape(-1, 3).sum(axis=0)]}
            if t in ("moment", "remote_force", "bearing"):
                fr = fi.reshape(-1, 3)
                cc = self.face_centre(self.tris(ids))
                row["moment_about_centroid_Nmm"] = [float(x) for x in np.cross(self.sp.X - cc, fr).sum(axis=0)]
                row["centroid"] = [round(float(x), 4) for x in cc]
                if t == "bearing":
                    row["peak_pressure_MPa"] = round(p0, 6)
            info.append(row)
        return f, info

    def zones(self, fixed_ids, load_ids, line_pairs=()) -> dict:
        """Distance of every node to: sharp inside corners, edges of fixed faces, edges of loaded faces."""
        e = mesh_mod.face_edges(self.m, self.surf)
        P, X = self.m.P, self.sp.X
        sharp = e["reentrant"] & (e["angle_deg"] > REENTRANT_DEG)
        in_fix = np.isin(e["f1"], fixed_ids) ^ np.isin(e["f2"], fixed_ids)
        for a, b in line_pairs:                                  # a support along a line
            in_fix |= (np.isin(e["f1"], a) & np.isin(e["f2"], b)) | (np.isin(e["f1"], b) & np.isin(e["f2"], a))
        in_load = np.isin(e["f1"], load_ids) ^ np.isin(e["f2"], load_ids)

        def dist(mask):
            v = e["v"][mask]
            return mesh_mod.distance_to_segments(X, P[v[:, 0]], P[v[:, 1]]).astype(np.float32)
        out = {"corner": dist(sharp), "fixture": dist(in_fix & ~sharp), "load": dist(in_load & ~sharp & ~in_fix)}
        self.sharp_segments = (P[e["v"][sharp][:, 0]], P[e["v"][sharp][:, 1]])
        return out


def _resolve_faces(geo, m, spec) -> dict:
    def many(refs):
        out = []
        for r in refs or []:
            out.extend(mesh_mod.faces_at(m, r, geo.diag))
        return sorted(set(out))
    fx = [(many(f.get("faces")), many(f["faces_b"])) if f.get("faces_b") else many(f.get("faces"))
          for f in spec.get("fixtures") or []]
    ld = []
    for ld_ in spec.get("loads") or []:
        if ld_["type"] == "preload":
            ld.append((many(ld_.get("faces")), many(ld_.get("faces_b"))))
        elif ld_["type"] == "gravity":
            ld.append([])
        else:
            ld.append(many(ld_.get("faces")))
    th = [many(c.get("faces")) for c in (spec.get("thermal") or {}).get("conditions") or []]
    return {"fixtures": fx, "loads": ld, "thermal": th}


def _free_rigid_motions(model: Model, con: S.Constraints, Ks=None) -> int:
    """How many of the six rigid motions the supports leave free: held neither by a constraint nor by a spring."""
    Q, fixed = con.build()
    B = model.sp.rigid_modes()
    B = B / np.linalg.norm(B, axis=0)
    if len(fixed):
        C = (Q.T @ B)[fixed]
        _u, s, vt = np.linalg.svd(C)
        rank = int((s > 1e-6 * max(s.max(), 1e-300)).sum())
        V = vt[rank:].T                                  # the rigid motions no constraint stops
    else:
        V = np.eye(6)
    if V.shape[1] == 0 or Ks is None:
        return int(V.shape[1])
    BV = B @ V
    M = BV.T @ (Ks @ BV)
    ev = np.linalg.eigvalsh(0.5 * (M + M.T))
    scale = max(float(np.abs(np.diag((B.T @ (Ks @ B)))).max()), 1e-300)
    return int((ev <= 1e-9 * scale).sum())


# ---- convergence -------------------------------------------------------------------------------------------------

def series(values: list) -> dict:
    """How a quantity converged over the refinements: its last value, the change over the last refinement, and the
    stated error.

    * The last three levels shrink steadily (same direction, ratio r < 0.9): MARGIN x the last change, or the
      remaining change by Aitken's extrapolation (last change x r / (1 - r)) when that is larger. The extrapolated
      value is given.
    * They go up and down (a peak read off a mesh does not converge smoothly): MARGIN x the larger of the last two
      changes, so one small step between two meshes does not read as convergence.
    * They move the same way without shrinking (r >= 0.9): nothing to extrapolate from; MARGIN x the sum of the
      last two changes, marked "not_shrinking". Growth without bound (a singularity) shows as changes far above any
      tolerance, so it reads as not converged."""
    v = [float(x) for x in values]
    out = {"values": v, "value": v[-1], "change": None, "error": None, "extrapolated": None, "ratio": None}
    if len(v) < 2 or v[-1] == 0:
        return out
    d1 = v[-1] - v[-2]
    out["change"] = abs(d1) / abs(v[-1])
    err = MARGIN * out["change"]
    if len(v) >= 3:
        d0 = v[-2] - v[-3]
        r = d1 / d0 if d0 != 0 else 0.0
        out["ratio"] = r
        if 0 < r < 0.9:
            rest = d1 * r / (1 - r)
            out["extrapolated"] = v[-1] + rest
            err = max(err, abs(rest) / abs(v[-1]))
        elif r >= 0.9 and out["change"] > 1e-9:
            err = MARGIN * (abs(d1) + abs(d0)) / abs(v[-1])
            out["not_shrinking"] = True
        else:
            err = MARGIN * max(abs(d1), abs(d0)) / abs(v[-1])
    out["error"] = err
    return out


def _next_field(model: Model, eta: np.ndarray, growth: float, hold: np.ndarray | None, hold_h: float):
    """The size field for the next mesh: smaller where the error indicator is large, about `growth` x the elements."""
    m = model.m
    h = mesh_mod.element_sizes(m)
    cen = m.P[m.T].mean(axis=1)
    tau = np.sqrt((eta ** 2).sum() / len(eta))
    base = (tau / np.maximum(eta, 1e-300)) ** (2.0 / 7.0)           # eta_e ~ h^(p + d/2), p = 2, d = 3
    lo, hi = 0.05, 20.0
    for _ in range(40):                                              # the factor that gives the wanted growth
        c = np.sqrt(lo * hi)
        ratio = np.clip(c * base, 0.4, 1.0)
        if (ratio ** -3).sum() > growth * len(eta):
            lo = c
        else:
            hi = c
    ratio = np.clip(np.sqrt(lo * hi) * base, 0.4, 1.0)
    hn = h * ratio
    if hold is not None:                                             # no chasing of a singular corner
        hn = np.where(hold, np.maximum(hn, np.minimum(h, hold_h)), hn)
    # Netgen restricts the size at points: give it every node of the mesh (the smallest target of the elements
    # that share it) and every centroid, so the field is dense enough to be followed
    d = model.sp.edofs
    node_h = np.full(model.sp.N, np.inf)
    np.minimum.at(node_h, d, hn[None, :])
    sizes = np.concatenate([hn, node_h])
    # three significant figures: the next mesh does not depend on the last digits of an iterative solve
    mag = 10.0 ** (np.floor(np.log10(np.maximum(sizes, 1e-12))) - 2)
    return np.concatenate([cen, model.sp.X]), np.round(sizes / mag) * mag


def _element(model: Model) -> str:
    sp = model.sp
    if sp.curved:
        return "10-node tetrahedron (quadratic displacement; isoparametric, mid-side nodes on the geometry)"
    return "10-node tetrahedron (quadratic displacement, straight sides" + \
        (f": {sp.curved_note}" if sp.curved_note else "") + ")"


def _where(model: Model, node: int) -> dict:
    x = model.sp.X[node]
    return {"at": [round(float(t), 4) for t in x]}


# ---- the static study --------------------------------------------------------------------------------------------

def _static_level(model: Model, cancelled, direct: bool | None = None) -> dict:
    t0 = time.perf_counter()
    sp = model.sp
    K_solid = model.stiffness()
    Ks = model.springs()
    K = K_solid if Ks is None else (K_solid + Ks).tocsr()
    f, loads = model.load_vector()
    thermal_info = T = th_el = None
    if model.spec.get("thermal") and model.layered:
        raise StudyError("Thermal stress in a layered (printed) material is not supported: the expansion across the "
                         "layers differs from the expansion in them, and no source here gives both.",
                         "Run the thermal stress study without layers (an isotropic solid).")
    if model.spec.get("thermal"):                        # the temperature field first, then its expansion as a load
        from . import thermal as thermal_mod
        if not model.has_cte:
            raise StudyError("Thermal stress needs the thermal expansion coefficient of every solid's material.")
        T, thermal_info = thermal_mod.solve(model, model.faces)
        dT = T - float(model.spec["thermal"].get("reference", 20.0))
        beta = (3 * model.lam + 2 * model.mu) * model.alpha
        f = f + sp.thermal_load(beta, dT)
        th_el = beta[:, None] * dT[sp.edofs.T]
    con = model.constraints()
    free = _free_rigid_motions(model, con, Ks)
    if free:
        raise StudyError(f"The supports leave {free} rigid motion{'s' if free > 1 else ''} free: the part can still move "
                         "or turn as a whole, so a static result does not exist.",
                         "Add a fixed face, or rollers and pins that together stop it sliding and turning in every "
                         "direction.", kind="unconstrained")
    if not np.any(f) and not con.prescribed:
        raise StudyError("No load: every load is zero.", "Give a force, a pressure, a moment, a preload, gravity or a "
                         "prescribed displacement." if T is None
                         else "The temperature equals the reference temperature everywhere, so nothing expands.")
    t1 = time.perf_counter()
    system = S.System(sp, K, con, cancelled)
    if direct is not None:
        system.prepare(direct=direct)
    r = S.solve_static(system, f, K_solid if Ks is not None else None)
    t2 = time.perf_counter()
    st = model.stress_of(r["u"], th_el)
    vm = S.von_mises(st["nodal"])
    unorm = np.linalg.norm(r["u"].reshape(-1, 3), axis=1)
    eta_rel = float(np.sqrt((st["eta"] ** 2).sum() / max(2 * r["energy"] + (st["eta"] ** 2).sum(), 1e-300)))
    reactions = []                                       # what each support carries (a spring: k times its movement)
    rr = (K_solid @ r["u"] - f).reshape(-1, 3)
    for i, (fx, ids) in enumerate(zip(model.spec.get("fixtures") or [], model.faces["fixtures"])):
        if isinstance(ids, tuple):
            ids = list(ids[0]) + list(ids[1])
        nodes = np.unique(sp.tri_nodes(model.tris(ids)))
        reactions.append({"support": i + 1, "type": fx["type"], "force_N": [float(x) for x in rr[nodes].sum(axis=0)]})
    return {"system": system, "K": K, "f": f, "loads": loads, "sol": r, "stress": st, "vm": vm, "unorm": unorm,
            "springs": Ks is not None, "prescribed": bool(con.prescribed), "reactions": reactions,
            "eta_rel": eta_rel, "T": T, "thermal": thermal_info, "seconds": {"assemble": t1 - t0, "solve": t2 - t1, "stress": time.perf_counter() - t2}}


def _principal_util(s: np.ndarray, St, Sc) -> np.ndarray:
    """Rankine: the largest principal stress over the tensile strength, or the smallest (compressive) over the
    compressive strength, whichever is larger."""
    p = S.principal(s)
    return np.maximum(np.maximum(p[..., 0] / St, -p[..., 2] / Sc), 0.0)


def _utilisation(model: Model, st: dict, criterion: str | None = None) -> np.ndarray | None:
    """Stress over strength at every node (the largest over the solids that share it), by each material's own
    criterion, or by `criterion` for all: "von_mises" (over yield) or "max_principal" (Rankine, over the ultimate
    tensile and compressive strengths)."""
    crit = [criterion or c for c in model.crit]
    if all(c == "von_mises" for c in crit):
        return _utilisation_vm(model, st)
    if not model.has_tensile:
        return None
    if model.dom is None:
        return _principal_util(st["nodal"], model.St[0], model.Sc[0]) if crit[0] == "max_principal" else \
            (S.von_mises(st["nodal"]) / model.yld[0] if model.has_yield else None)
    if any(c == "von_mises" for c in crit) and not model.has_yield:
        return None
    is_p = np.array([crit[k] == "max_principal" for k in range(len(crit))])[model.md][:, None]
    with np.errstate(invalid="ignore"):
        ue = np.where(is_p, _principal_util(st["element"], model.St[:, None], model.Sc[:, None]),
                      S.von_mises(st["element"]) / model.yld[:, None])
    return _node_max(model, ue)


def _node_max(model: Model, ue: np.ndarray) -> np.ndarray:
    """Per-element nodal values to nodes: volume-weighted within each solid, the largest over the solids."""
    sp = model.sp
    util = np.zeros(sp.N)
    d = sp.edofs.T
    for k in np.unique(model.dom):
        sel = model.dom == k
        acc, w = np.zeros(sp.N), np.zeros(sp.N)
        np.add.at(w, d[sel], sp.vol[sel][:, None])
        np.add.at(acc, d[sel], ue[sel] * sp.vol[sel][:, None])
        has = w > 0
        acc[has] /= w[has]
        util = np.maximum(util, acc)
    return util


def _utilisation_vm(model: Model, st: dict) -> np.ndarray | None:
    """Von Mises stress over yield at every node (the largest over the solids that share it)."""
    if not model.has_yield:
        return None
    sp = model.sp
    vme = S.von_mises(st["element"]) / model.yld[:, None]            # per element at its own nodes
    util = np.zeros(sp.N)
    if model.dom is None:
        return S.von_mises(st["nodal"]) / model.yld[0]
    w = np.zeros(sp.N)
    d = sp.edofs.T
    for k in np.unique(model.dom):
        sel = model.dom == k
        acc, w = np.zeros(sp.N), np.zeros(sp.N)
        np.add.at(w, d[sel], sp.vol[sel][:, None])
        np.add.at(acc, d[sel], vme[sel] * sp.vol[sel][:, None])
        has = w > 0
        acc[has] /= w[has]
        util = np.maximum(util, acc)
    return util


def _assess(levels: list, rz: float, tol: dict, already: list | None = None) -> dict:
    """Peak stress outside the singular zones over the levels, adding the fixture and load edges when the stress
    there is what keeps growing. already: zones left out at an earlier refinement. A zone stays out once it is out:
    refinement is held back there afterwards, so its stress no longer grows, and that must not read as converged."""
    excluded = ["corner"] if np.isfinite(levels[-1]["zones"]["corner"]).any() else []
    excluded += [z for z in (already or []) if z not in excluded]
    candidates = [z for z in ("fixture", "load") if z not in excluded]
    while True:
        peaks, nodes, all_out = [], [], False
        for lv in levels:
            ok = np.ones(len(lv["vm"]), bool)
            for z in excluded:
                ok &= lv["zones"][z] > rz
            if not ok.any():                             # every node is in a singular zone: said, never undone quietly
                all_out = True
                ok[:] = True
            k = int(np.argmax(np.where(ok, lv["vm"], -1)))
            peaks.append(float(lv["vm"][k]))
            nodes.append(k)
        s = series(peaks)
        done = len(levels) >= 3 and s["error"] is not None and s["error"] <= tol["tol_stress"] and not all_out
        if all_out or done or len(levels) < 3 or not candidates:
            return {"series": s, "excluded": excluded, "node": nodes[-1], "ok": done, "all_out": all_out}
        last = levels[-1]

        def grows(z):                                    # rising at each of the last two refinements, by GROWTH in all
            v = [float(np.where(x["zones"][z] <= rz, x["vm"], 0).max()) for x in levels[-3:]]
            return v[0] < v[1] < v[2] and v[2] - v[0] > GROWTH * v[2]
        near = [z for z in candidates if last["zones"][z][nodes[-1]] <= rz and grows(z)]
        if not near:
            return {"series": s, "excluded": excluded, "node": nodes[-1], "ok": False, "all_out": False}
        excluded.append(near[0])
        candidates.remove(near[0])


_ZONE_TEXT = {
    "corner": ("sharp inside corner",
               "Two faces meet at a sharp inside corner. The elastic stress there has no finite value: it grows with "
               "every refinement. Add a fillet to get a real number, or read the stress outside the radius given."),
    "fixture": ("edge of a held face, or a support along a line",
                "The stress at the edge of a rigidly held face (or along a line support) keeps growing with "
                "refinement: a perfectly rigid support is a model, and its edge is a singular line. The real support "
                "gives a little."),
    "load": ("edge of a loaded face",
             "The stress at the edge of a loaded face keeps growing with refinement: the load ends abruptly there, or "
             "the face is so small that it acts as a point load."),
}


def run_static(geo, spec, progress, cancelled) -> tuple[dict, dict]:
    opt = {**DEFAULTS, **(spec.get("mesh") or {})}
    rz = float(opt.get("singular_radius") or max(0.02 * geo.diag, 0.5))
    h0 = float(opt.get("h0") or geo.diag / 12.0)
    t_start = time.perf_counter()
    levels, field, faces, last_dt = [], None, None, 0.0
    stop, left_out = "", []
    while True:
        if cancelled():
            raise StudyError("Cancelled.", kind="cancelled")
        n = len(levels)
        progress(f"Meshing, refinement {n + 1}", min(0.95, n / 6))
        tl = time.perf_counter()
        hn = h0 * GLOBAL_SHRINK ** n
        m = mesh_mod.generate(geo, hn, field=field)
        for _ in range(4):                                       # a refinement that did not refine is not one
            if not levels or len(m.T) >= MIN_GROWTH * levels[-1]["record"]["tets"]:
                break
            field = (field[0], field[1] * 0.8)
            hn *= 0.9
            m = mesh_mod.generate(geo, hn, field=field)
        if levels and len(m.T) < MIN_GROWTH * levels[-1]["record"]["tets"]:
            stop = "Netgen did not make a finer mesh"
            break
        if faces is None:
            faces = _resolve_faces(geo, m, spec)
        model = Model(geo, m, spec, faces)
        progress(f"Solving refinement {n + 1}: {model.sp.ndof:,} unknowns", min(0.95, (n + 0.4) / 6))
        lv = _static_level(model, cancelled)
        fixed_ids, line_pairs = set(), []
        for fx, ids in zip(spec.get("fixtures") or [], faces["fixtures"]):
            if isinstance(ids, tuple):                           # held only on the edge two face sets share: a line
                line_pairs.append(ids)
            elif fx["type"] in ("fixed", "hold", "displacement"):
                fixed_ids |= set(ids)
        fixed_ids = sorted(fixed_ids)
        load_ids = sorted({i for ld, ids in zip(spec.get("loads") or [], faces["loads"])
                           if ld["type"] in ("force", "pressure", "moment", "remote_force", "bearing")
                           for i in ids} | {i for ld, ids in zip(spec.get("loads") or [], faces["loads"]) if ld["type"] == "preload"
                                            for i in list(ids[0]) + list(ids[1])})
        lv["zones"] = model.zones(fixed_ids, load_ids, line_pairs)
        lv["rz"] = rz
        lv["model"] = model
        lv["util"] = _utilisation(model, lv["stress"])
        lv["p1"] = S.principal(lv["stress"]["nodal"])[:, 0]
        if model.layered:
            lv["layer"] = _across_layers(lv["stress"]["nodal"], model.axes[0])
        sol = lv["sol"]
        lv["record"] = {"level": n + 1, "h_mean_mm": round(m.info["h_mean"], 4), "h_min_mm": round(m.info["h_min"], 4),
                        "tets": m.info["tets"], "nodes": int(model.sp.N), "unknowns": int(model.sp.ndof),
                        "strain_energy_mJ": float(sol["energy"]), "max_displacement_mm": float(lv["unorm"].max()),
                        "max_von_mises_MPa_anywhere": float(lv["vm"].max()),
                        "max_principal_MPa_anywhere": float(lv["p1"].max()),
                        "error_indicator": lv["eta_rel"], "force_balance": sol["force_residual"],
                        "moment_balance": sol["moment_residual"], "solver": lv["system"].method,
                        "iterations": int(lv["system"].iterations),
                        "seconds": round(time.perf_counter() - tl, 3), "mesh_seconds": round(m.seconds, 3),
                        "mesh_quality_min": round(m.info["quality_min"], 4), "curved_elements": bool(model.sp.curved)}
        if lv.get("T") is not None:
            lv["record"].update({"t_max_C": lv["thermal"]["t_max_C"], "t_min_C": lv["thermal"]["t_min_C"]})
        for old in levels:                                       # only the finest level keeps its matrices
            for k in ("system", "K", "f", "model", "stress", "sol"):
                old.pop(k, None)
        levels.append(lv)
        last_dt = time.perf_counter() - tl
        peak = _assess(levels, rz, opt, left_out)
        left_out = list(peak["excluded"])
        disp = series([x["record"]["max_displacement_mm"] for x in levels])
        lv["record"]["peak_von_mises_MPa"] = peak["series"]["value"]
        util_ok = True
        if lv["util"] is not None and any(c == "max_principal" for c in model.crit):     # its own peak settles too
            ue = series([float(np.where(_ok_at(x, peak["excluded"]), x["util"], 0).max()) for x in levels])["error"]
            util_ok = ue is not None and ue <= opt["tol_stress"]
        if len(levels) >= opt["levels_min"] and peak["ok"] and disp["error"] <= opt["tol_disp"] and util_ok:
            break
        if len(levels) >= opt["levels_max"]:
            stop = f"the limit of {opt['levels_max']} refinements was reached"
            break
        if model.sp.ndof * opt["growth"] > opt["dof_max"]:
            stop = f"the next mesh would pass the limit of {opt['dof_max']:,} unknowns"
            break
        if time.perf_counter() - t_start + 3.0 * last_dt > opt["budget_s"]:
            stop = f"the time budget of {opt['budget_s']:.0f} s would be passed by the next refinement"
            break
        # no chasing of a singular line: sharp inside corners from the start, a fixture's or a load's edge once the
        # stress there has been seen to grow without settling
        hold = np.zeros(model.sp.nel, bool)
        for z in set(peak["excluded"]) | {"corner"}:
            hold |= lv["zones"][z][model.sp.edofs[:4]].min(axis=0) <= rz
        field = _next_field(model, lv["stress"]["eta"], opt["growth"], hold if hold.any() else None, rz / 4.0)
    return _static_result(geo, spec, opt, rz, levels, stop, time.perf_counter() - t_start, left_out)


def _static_result(geo, spec, opt, rz, levels, stop, seconds, left_out) -> tuple[dict, dict]:
    lv = levels[-1]
    model: Model = lv["model"]
    sol = lv["sol"]
    if _KEEP is not None:
        _KEEP.update(model=model, u=sol["u"].reshape(-1, 3), stress=lv["stress"]["nodal"], vm=lv["vm"])
    peak = _assess(levels, rz, opt, left_out)
    for x, v in zip(levels, peak["series"]["values"]):           # with the zones that were left out in the end
        x["record"]["peak_von_mises_MPa"] = v
    disp = series([x["record"]["max_displacement_mm"] for x in levels])
    energy = series([x["record"]["strain_energy_mJ"] for x in levels])
    balanced = max(sol["force_residual"], sol["moment_residual"]) <= opt["balance"] * 1e3
    conv_disp = disp["error"] is not None and disp["error"] <= opt["tol_disp"] and len(levels) >= 3
    converged = bool(peak["ok"] and conv_disp and balanced)
    ok_nodes = np.ones(model.sp.N, bool)
    singular = []
    for z in peak["excluded"]:
        inside = lv["zones"][z] <= rz
        if not inside.any():
            continue
        ok_nodes &= ~inside
        k = int(np.argmax(np.where(inside, lv["vm"], -1)))
        grow = [float(np.where(x["zones"][z] <= rz, x["vm"], 0).max()) for x in levels]
        singular.append({"kind": z, "label": _ZONE_TEXT[z][0], "why": _ZONE_TEXT[z][1], **_where(model, k),
                         "stress_there_MPa_by_refinement": [round(g, 3) for g in grow],
                         "left_out_within_mm": round(rz, 3),
                         "nodes_left_out": int(inside.sum())})
    node = peak["node"]
    out = {
        "kind": "static", "engine_version": ENGINE_VERSION, "converged": converged, "seconds": round(seconds, 2),
        "stopped_because": stop or "every tolerance was met",
        "convergence": {"levels": [x["record"] for x in levels],
                        "max_displacement": disp, "peak_von_mises": peak["series"], "strain_energy": energy,
                        "tolerance": {"displacement": opt["tol_disp"], "stress": opt["tol_stress"]},
                        "error_indicator_last": lv["eta_rel"],
                        "method": "h-refinement: the solid is meshed again, finer where the Zienkiewicz-Zhu stress-"
                                  "recovery indicator is large; the stated error is twice the last change (or "
                                  "Aitken's remaining change, when larger) where the levels shrink steadily, and "
                                  "twice the larger of the last two changes where they go up and down. An estimate "
                                  "with a margin, not a bound."},
        "max_displacement_mm": disp["value"], "max_displacement_at": _where(model, int(np.argmax(lv["unorm"])))["at"],
        "peak_von_mises_MPa": peak["series"]["value"], "peak_at": _where(model, node)["at"],
        "discretisation_error": {"stress": peak["series"]["error"], "displacement": disp["error"],
                                 "energy_norm_indicator": lv["eta_rel"]},
        "singularities": singular, "singular_everywhere": bool(peak.get("all_out")),
        "equilibrium": {"force_residual": sol["force_residual"], "moment_residual": sol["moment_residual"],
                        "balanced": bool(balanced), "applied_N": [float(x) for x in sol["applied"]],
                        "reaction_N": [float(x) for x in sol["reaction"]], "tolerance": opt["balance"] * 1e3},
        "loads": lv["loads"], "reactions": lv["reactions"],
        "mesh": {"element": _element(model), "mesher": "Netgen",
                 "tets": lv["record"]["tets"], "nodes": lv["record"]["nodes"], "unknowns": lv["record"]["unknowns"],
                 "h_mean_mm": lv["record"]["h_mean_mm"], "h_min_mm": lv["record"]["h_min_mm"],
                 "solids": geo.solids, "bonded": bool(geo.glued)},
        "model": "linear static", "assumptions": ASSUMPTIONS,
    }
    sf_field = None
    principal_used = any(c == "max_principal" for c in model.crit)
    p1 = float(np.where(ok_nodes, lv["p1"], -np.inf).max())
    out["peak_max_principal_MPa"] = p1
    out["peak_max_principal_at"] = _where(model, int(np.argmax(np.where(ok_nodes, lv["p1"], -np.inf))))["at"]
    util_err, util_why = None, ""
    if principal_used and lv["util"] is not None:        # the criterion's own peak must settle too
        useries = series([float(np.where(_ok_at(x, peak["excluded"]), x["util"], 0).max()) for x in levels])
        util_err = useries["error"]
        out["convergence"]["peak_utilisation"] = useries
        out["discretisation_error"]["criterion"] = util_err
        if util_err is None or util_err > opt["tol_stress"]:
            converged = False
            out["converged"] = False
            util_why = ("the peak of the largest principal stress over strength still changes by "
                        + (f"{100 * util_err:.1f} %" if util_err is not None else "an unknown amount")
                        + f" per refinement (tolerance {100 * opt['tol_stress']:.0f} %)")
    against = ("ultimate strength by the largest principal stress (Rankine: the largest principal stress over the "
               "ultimate tensile strength, the smallest over the compressive strength; a brittle material)"
               if principal_used and all(c == "max_principal" for c in model.crit) else
               "yield" if not principal_used else "each material's own criterion (von Mises against yield, or the "
               "largest principal stress against the ultimate strength)")
    if lv["util"] is not None:
        util = lv["util"]
        with np.errstate(divide="ignore"):
            sf_field = np.where(util > 0, 1.0 / np.maximum(util, 1e-300), np.inf)
        umax = float(np.where(ok_nodes, util, 0).max())
        if converged and umax > 0:
            err = (util_err if util_err is not None else peak["series"]["error"]) or 0.0
            out["safety_factor"] = {"value": 1.0 / umax, "low": 1.0 / (umax * (1 + err)), "against": against,
                                    "at": _where(model, int(np.argmax(np.where(ok_nodes, util, 0))))["at"],
                                    "note": ("yield strength over the peak von Mises stress outside the singular zones; "
                                             if not principal_used else
                                             "strength over the governing principal stress outside the singular zones; ")
                                            + "`low` applies the stated discretisation error"}
        else:
            out["safety_factor"] = None
            out["safety_factor_withheld"] = "The study did not converge, so no safety factor is given."
    else:
        out["safety_factor"] = None
        out["safety_factor_withheld"] = ("No ultimate tensile strength is sourced or given for the brittle material, so no "
                                         "safety factor is given." if principal_used else
                                         "No yield strength is sourced for the material, so no safety factor is given.")
    out["criterion"] = {"used": sorted(set(model.crit)), "against": against}
    crit_rows = []                                      # every criterion that can be judged, side by side
    for c in ("von_mises", "max_principal"):
        u = _utilisation(model, lv["stress"], c)
        if u is None:
            continue
        um = float(np.where(ok_nodes, u, 0).max())
        crit_rows.append({"criterion": c, "governs": c in model.crit, "safety_factor": (1.0 / um) if (um > 0 and converged) else None,
                          "at": _where(model, int(np.argmax(np.where(ok_nodes, u, 0))))["at"],
                          "against": "yield (von Mises)" if c == "von_mises" else
                                     "ultimate tensile / compressive strength (largest / smallest principal stress)"})
    if len(crit_rows) > 1 or principal_used:
        out["criterion"]["side_by_side"] = crit_rows
        out["criterion"]["note"] = ("A brittle material (cast iron, glass, ceramics, resin prints) breaks where the "
                                    "largest principal stress reaches its tensile strength, without yielding: the "
                                    "max-principal factor governs it. Von Mises is for ductile metals and plastics.")
    if not converged:
        why = []
        if peak.get("all_out"):
            why.append(f"every node lies within {rz:.3g} mm (singular_radius) of a singular zone ("
                       + ", ".join(_ZONE_TEXT[z][0] for z in peak["excluded"]) + "), so no stress outside them "
                       "exists to judge: give a smaller mesh.singular_radius or a finer mesh.h0")
        elif not peak["ok"]:
            e = peak["series"]["error"]
            why.append("the peak stress still changes by " + (f"{100 * e:.1f} %" if e is not None else "an unknown amount")
                       + f" per refinement at {out['peak_at']} (tolerance {100 * opt['tol_stress']:.0f} %)")
        if not conv_disp:
            why.append("the displacement has not settled" if len(levels) >= 3 else "fewer than three refinements were solved")
        if not balanced:
            why.append("the reactions do not balance the loads")
        if util_why:
            why.append(util_why)
        out["not_converged_because"] = "; ".join(why) + (f". Stopped because {stop}." if stop else ".")
    out["evidence"] = evidence(out)
    try:                                                 # a second opinion that does not share the solver
        from . import hand
        out["hand_estimate"] = hand.estimate(model, spec, model.faces, sol["u"].reshape(-1, 3), out["peak_von_mises_MPa"])
    except Exception as e:                               # noqa: BLE001 - the estimate is an extra, never a failure
        out["hand_estimate"] = {"applies": False, "why": f"the estimate could not be made ({type(e).__name__}: {e})"}
    xc = spec.get("cross_check")
    if xc is not None and (lv.get("springs") or lv.get("prescribed")):
        out["cross_check"] = {"ran": False, "by": "independent solver",
                              "why": "Springs and prescribed displacements are not written to the second solver's deck."}
    elif xc is not None and lv.get("T") is None:          # a second solver on the same mesh, when one is installed
        from . import ccx
        out["cross_check"] = ccx.cross_check(model, sol["u"].reshape(-1, 3), lv["vm"], ok_nodes, lv["f"], xc.get("ccx"),
                                             timeout=float(xc.get("timeout_s") or ccx.TIMEOUT_S))
    elif xc is not None:
        out["cross_check"] = {"ran": False, "by": "independent solver",
                              "why": "Thermal stress is not compared: the temperature field is Form Studio's own."}
    if model.layered and out["hand_estimate"].get("applies"):
        out["hand_estimate"]["note"] = ("The estimate is isotropic beam theory with the in-plane modulus; the layered "
                                        "material's stiffness along the bar may differ.")
    data = {"displacement": sol["u"].reshape(-1, 3), "von_mises": lv["vm"], "safety_factor": sf_field, "singular": ~ok_nodes,
            "stress": lv["stress"]["nodal"]}
    if model.layered:
        _layered_result(out, model, levels, peak, ok_nodes, converged, spec)
        data["across_layers"] = lv["layer"]["tension"]
        data["interlayer_shear"] = lv["layer"]["shear"]
        out["evidence"] = evidence(out)
    if lv.get("T") is not None:
        out["thermal"] = {**lv["thermal"], "reference_C": float(spec["thermal"].get("reference", 20.0)),
                          "temperature_by_refinement": [x["record"].get("t_max_C") for x in levels]}
        out["model"] = "linear static with thermal strain from a steady temperature field"
        out["assumptions"] = out["assumptions"] + THERMAL_ASSUMPTIONS
        out["equilibrium"]["note"] = ("Thermal expansion is a self-balanced load: the applied resultant counts the "
                                      "mechanical loads only.")
        data["temperature"] = lv["T"]
        out["evidence"] = evidence(out)
    fld = _surface_field(model, data)
    return out, fld


def _ok_at(level: dict, excluded) -> np.ndarray:
    ok = np.ones(len(level["vm"]), bool)
    for z in excluded:
        ok &= level["zones"][z] > level["rz"]
    if not ok.any():
        ok[:] = True
    return ok


def evidence(r: dict) -> str:
    kind = {"static": "thermal stress" if r.get("thermal") else "linear static", "modal": "modal",
            "buckling": "linear buckling", "thermal": "steady heat"}[r["kind"]]
    if not r.get("converged"):
        return f"simulated (FEA, {kind}, not converged)"
    de = r.get("discretisation_error") or {}
    e = {"static": max(de.get("stress") or 0.0, de.get("criterion") or 0.0),
         "modal": (r.get("discretisation_error") or {}).get("frequency"),
         "buckling": (r.get("discretisation_error") or {}).get("load_factor"),
         "thermal": (r.get("discretisation_error") or {}).get("temperature")}[r["kind"]]
    return f"simulated (FEA, {kind}, converged to {max(100 * (e or 0), 0.1):.1f} %)"


# ---- what the viewport colours -----------------------------------------------------------------------------------

def _surface_field(model: Model, data: dict) -> dict:
    """The outside surface of the finest mesh with per-vertex results (see FIELD_FORMAT)."""
    m = model.m
    tr = np.where(model.surf["outside"])[0]
    S3 = m.S[tr].copy()
    n = model.surf["normal"][tr]
    a, b, c = m.P[S3[:, 0]], m.P[S3[:, 1]], m.P[S3[:, 2]]
    flip = np.einsum("ij,ij->i", np.cross(b - a, c - a), n) < 0      # outward winding
    S3[flip] = S3[flip][:, [0, 2, 1]]
    used, inv = np.unique(S3.ravel(), return_inverse=True)
    nodes = model.sp._vdof[used]
    out = {"format": FIELD_FORMAT, "version": 1, "units": {"length": "mm", "stress": "MPa", "frequency": "Hz"},
           "vertices": int(len(used)), "triangles": int(len(S3)),
           "positions": _b64(m.P[used].astype("<f4")), "indices": _b64(inv.reshape(-1, 3).astype("<u4")),
           "face": _b64(m.face[tr].astype("<u4")), "fields": {}, "ranges": {}}
    for name, arr in data.items():
        if arr is None:
            continue
        a_ = np.asarray(arr)[nodes] if np.asarray(arr).shape[0] == model.sp.N else np.asarray(arr)[:, nodes]
        if a_.dtype == bool:
            out["fields"][name] = {"type": "u1", "components": 1, "data": _b64(a_.astype("u1"))}
            continue
        comps = 1 if a_.ndim == 1 else a_.shape[-1]
        finite = a_[np.isfinite(a_)]
        out["fields"][name] = {"type": "f4", "components": comps, "data": _b64(a_.astype("<f4"))}
        if a_.ndim > 1 and a_.shape[0] != len(used):
            out["fields"][name]["count"] = int(a_.shape[0])
        if len(finite):
            out["ranges"][name] = [float(finite.min()), float(finite.max())]
    return out


FIELD_FORMAT = "form.fea.field/1"
_KEEP: dict | None = None
_CANCELLED = None
_PROGRESS = None


# ---- a printed part: layers --------------------------------------------------------------------------------------

LAYER_ASSUMPTIONS = [
    "the printed part is a homogeneous, transversely isotropic solid: one stiffness in the layers, another across "
    "them (the build direction); infill, walls, raster direction and voids are not modelled",
    "strength by a maximum-stress criterion: tension across the layers against the Z strength, von Mises stress "
    "against the in-plane strength; compression across the layers is not taken as a failure",
]


def _across_layers(nodal: np.ndarray, axis) -> dict:
    """Per node: tension across the layers (the normal stress on the layer plane, 0 where it is compressive) and the
    shear stress in the layer plane, for the build direction `axis`."""
    b = np.asarray(axis, float)
    b = b / np.linalg.norm(b)
    s = nodal
    t = np.stack([s[:, 0] * b[0] + s[:, 3] * b[1] + s[:, 5] * b[2],
                  s[:, 3] * b[0] + s[:, 1] * b[1] + s[:, 4] * b[2],
                  s[:, 5] * b[0] + s[:, 4] * b[1] + s[:, 2] * b[2]], axis=1)
    sn = t @ b
    return {"tension": np.maximum(sn, 0.0), "normal": sn,
            "shear": np.sqrt(np.maximum((t * t).sum(axis=1) - sn * sn, 0.0))}


def _layer_factors(ly: dict, tension: float, shear: float, vm: float) -> dict:
    """Safety factors of a layered material for peak values (MPa): across the layers, in the layers, between them."""
    out = {"across_layers": (ly["S_z"] / tension) if ly.get("S_z") and tension > 0 else None,
           "in_plane": (ly["S_xy"] / vm) if ly.get("S_xy") and vm > 0 else None,
           "interlayer_shear": (ly["S_shear"] / shear) if ly.get("S_shear") and shear > 0 else None}
    have = {k: v for k, v in out.items() if v is not None}
    out["governing"] = min(have, key=have.get) if have else None
    out["value"] = have[out["governing"]] if have else None
    return out


def _layered_result(out, model, levels, peak, ok_nodes, converged, spec) -> None:
    """Adds out["layers"]: the safety factor across the layers (the weak direction) with its own stated error, the
    in-plane one, and how both change with the build direction (each direction solved on the finest mesh)."""
    cancelled_fn, progress = _CANCELLED, _PROGRESS
    lv = levels[-1]
    ly = model.layers[0]
    rz_ok = []
    for x in levels:                                             # the same zones left out at every level
        ok = np.ones(len(x["vm"]), bool)
        for z in peak["excluded"]:
            ok &= x["zones"][z] > x["rz"]
        if not ok.any():
            ok[:] = True
        rz_ok.append(ok)
    tens = series([float(np.where(ok, x["layer"]["tension"], 0).max()) for x, ok in zip(levels, rz_ok)])
    shear = series([float(np.where(ok, x["layer"]["shear"], 0).max()) for x, ok in zip(levels, rz_ok)])
    k_t = int(np.argmax(np.where(ok_nodes, lv["layer"]["tension"], -1)))
    k_s = int(np.argmax(np.where(ok_nodes, lv["layer"]["shear"], -1)))
    vm_peak = out["peak_von_mises_MPa"]
    f = _layer_factors(ly, tens["value"], shear["value"], vm_peak)
    err_t = tens["error"]
    err_v = out["discretisation_error"]["stress"] or 0.0
    tol_s = out["convergence"]["tolerance"]["stress"]
    # the tension across the layers matters to the verdict only when it governs; then it must have settled too
    governs_t = f["governing"] == "across_layers"
    conv_t = bool(not governs_t or (err_t is not None and err_t <= 2 * tol_s))
    layers = {
        "axis": [float(x) for x in model.axes[0]],
        "criterion": "maximum stress: tension across the layers against the Z strength; von Mises stress against the "
                     "in-plane strength" + ("; shear between the layers against the shear strength given"
                                            if ly.get("S_shear") else ""),
        "across_layers": {"peak_tension_MPa": tens["value"], "at": _where(model, k_t)["at"], "strength_MPa": ly.get("S_z"),
                          "error": err_t, "by_refinement": tens["values"]},
        "in_plane": {"peak_von_mises_MPa": vm_peak, "strength_MPa": ly.get("S_xy"), "error": err_v},
        "interlayer_shear": {"peak_MPa": shear["value"], "at": _where(model, k_s)["at"], "strength_MPa": ly.get("S_shear"),
                             "error": shear["error"]},
        "elastic": {k: ly[k] for k in ("E_p", "E_z", "nu_p", "nu_zp", "G_zp")},
    }
    if not ly.get("S_shear"):
        layers["interlayer_shear"]["note"] = ("No shear strength between the layers is sourced or given, so the peak is "
                                              "reported without a safety factor.")
    if not ly.get("S_z"):
        layers["across_layers"]["note"] = ("No strength across the layers is sourced or given, so there is no safety "
                                           "factor in the weak direction.")
    if converged and conv_t:
        if f["across_layers"] is not None:
            layers["across_layers"]["safety_factor"] = {"value": f["across_layers"],
                                                        "low": f["across_layers"] / (1 + (err_t or 0.0))}
        elif ly.get("S_z"):
            layers["across_layers"]["safety_factor"] = None
            layers["across_layers"]["note"] = "Nothing pulls the layers apart under these loads (no tension across them)."
        if f["in_plane"] is not None:
            layers["in_plane"]["safety_factor"] = {"value": f["in_plane"], "low": f["in_plane"] / (1 + err_v)}
        if f["interlayer_shear"] is not None:
            layers["interlayer_shear"]["safety_factor"] = {"value": f["interlayer_shear"],
                                                           "low": f["interlayer_shear"] / (1 + (shear["error"] or 0.0))}
        if f["governing"]:
            g = layers[f["governing"]]["safety_factor"]
            layers["governing"] = f["governing"]
            out["safety_factor"] = {"value": g["value"], "low": g["low"], "against": f["governing"],
                                    "at": layers[f["governing"]].get("at") or out["peak_at"],
                                    "note": "the lowest of the layered material's factors (across the layers, in the "
                                            "layers, between them where a shear strength is given); `low` applies the "
                                            "stated discretisation error"}
            out.pop("safety_factor_withheld", None)
        else:
            out["safety_factor"] = None
            out["safety_factor_withheld"] = "No strength is sourced or given for the layered material."
    else:
        out["safety_factor"] = None
        if converged and not conv_t:
            out["converged"] = False
            out["not_converged_because"] = ("the peak tension across the layers still changes by "
                                            f"{100 * (err_t or 0):.1f} % per refinement at {layers['across_layers']['at']} "
                                            f"(tolerance {100 * 2 * tol_s:.0f} %).")
        out["safety_factor_withheld"] = "The study did not converge, so no safety factor is given."
    # how it changes with the build direction: the same mesh, loads and supports, the material turned
    sweep = (spec.get("layers") or {}).get("sweep") or []

    def row(rid, chosen, t_, s_, v_, disp, fi):
        return {"id": rid, "axis": [float(x) for x in model.axes[0]], "chosen": chosen, "peak_tension_across_MPa": t_,
                "peak_von_mises_MPa": v_, "peak_interlayer_shear_MPa": s_, "max_displacement_mm": disp,
                "sf_across_layers": fi["across_layers"], "sf_in_plane": fi["in_plane"],
                "sf_interlayer_shear": fi["interlayer_shear"], "governing": fi["governing"], "safety_factor": fi["value"]}
    rows = [row((spec.get("layers") or {}).get("id") or "chosen", True, tens["value"], shear["value"], vm_peak,
                out["max_displacement_mm"], f)]
    if sweep and out["converged"]:
        axes0 = list(model.axes)
        for i, sw in enumerate(sweep):
            if cancelled_fn is not None and cancelled_fn():
                raise StudyError("Cancelled.", kind="cancelled")
            if progress is not None:
                progress(f"Build direction {i + 1} of {len(sweep)}: {sw.get('id', '')}", 0.96)
            model.set_axes([sw["axis"]])
            system = S.System(model.sp, model.stiffness(), model.constraints(), cancelled_fn)
            r = S.solve_static(system, lv["f"])
            st = model.stress_of(r["u"])
            la = _across_layers(st["nodal"], model.axes[0])
            vm = S.von_mises(st["nodal"])
            t_, s_, v_ = (float(np.where(ok_nodes, a, 0).max()) for a in (la["tension"], la["shear"], vm))
            rows.append(row(sw.get("id") or f"direction {i + 1}", False, t_, s_, v_,
                            float(np.linalg.norm(r["u"].reshape(-1, 3), axis=1).max()), _layer_factors(ly, t_, s_, v_)))
        model.set_axes(axes0)
    layers["by_orientation"] = rows
    layers["by_orientation_note"] = ("Each build direction is solved on the finest mesh of the chosen one, with the "
                                     "same supports, loads and left-out zones. Only the chosen direction was refined "
                                     "until it stopped changing, so the others carry no stated error of their own.")
    out["layers"] = layers
    out["model"] = "linear static, transversely isotropic (layered) material"
    out["assumptions"] = [a for a in out["assumptions"] if not a.startswith("isotropic")] + LAYER_ASSUMPTIONS


# ---- modal and buckling ------------------------------------------------------------------------------------------

def _uniform_levels(geo, spec, opt, progress, cancelled, solve_level, tol, label):
    """Refinement by a smaller size everywhere (x 0.72 per level), for studies driven by a global quantity."""
    h0 = float(opt.get("h0") or geo.diag / 10.0)
    t_start = time.perf_counter()
    levels, faces, stop = [], None, ""
    while True:
        if cancelled():
            raise StudyError("Cancelled.", kind="cancelled")
        n = len(levels)
        h = h0 * 0.72 ** n if not levels else levels[-1]["h"] * 0.72
        progress(f"Meshing, refinement {n + 1}", min(0.95, n / 5))
        tl = time.perf_counter()
        m = mesh_mod.generate(geo, h)
        for _ in range(8):                                       # a refinement that did not refine is not one
            if not levels or len(m.T) >= 1.8 * levels[-1]["record"]["tets"]:
                break
            h *= 0.8
            m = mesh_mod.generate(geo, h)
        if faces is None:
            faces = _resolve_faces(geo, m, spec)
        model = Model(geo, m, spec, faces)
        if levels and model.sp.ndof > opt["dof_max"]:
            stop = f"the next mesh would pass the limit of {opt['dof_max']:,} unknowns"
            break
        progress(f"Solving refinement {n + 1}: {model.sp.ndof:,} unknowns", min(0.95, (n + 0.4) / 5))
        lv = solve_level(model)
        lv["model"], lv["h"] = model, h
        lv["record"].update({"level": n + 1, "h_mean_mm": round(m.info["h_mean"], 4), "tets": m.info["tets"],
                             "curved_elements": bool(model.sp.curved),
                             "nodes": int(model.sp.N), "unknowns": int(model.sp.ndof),
                             "seconds": round(time.perf_counter() - tl, 3), "mesh_seconds": round(m.seconds, 3)})
        for old in levels:
            old.pop("model", None)
            old.pop("modes", None)
        levels.append(lv)
        dt = time.perf_counter() - tl
        vals = np.array([x["values"] for x in levels], float)        # (levels, k)
        ss = [series(vals[:, i]) for i in range(vals.shape[1])]
        if len(levels) >= opt["levels_min"] and all(s["error"] is not None and s["error"] <= tol for s in ss[:label]):
            break
        if len(levels) >= opt["levels_max"]:
            stop = f"the limit of {opt['levels_max']} refinements was reached"
            break
        if model.sp.ndof * 2.0 > opt["dof_max"]:
            stop = f"the next mesh would pass the limit of {opt['dof_max']:,} unknowns"
            break
        if time.perf_counter() - t_start + 4.0 * dt > opt["budget_s"]:
            stop = f"the time budget of {opt['budget_s']:.0f} s would be passed by the next refinement"
            break
    return levels, stop, time.perf_counter() - t_start


def run_modal(geo, spec, progress, cancelled) -> tuple[dict, dict]:
    opt = {**DEFAULTS, "dof_max": EIG_DOF_MAX, **(spec.get("mesh") or {})}
    k = int(spec.get("modes") or 6)

    def level(model: Model):
        if not np.all(model.rho > 0):
            raise StudyError("A modal study needs the density of every solid's material.")
        sp = model.sp
        K = sp.stiffness(model.lam, model.mu)
        M = sp.mass(model.rho)
        con = model.constraints()
        free = _free_rigid_motions(model, con)
        if free not in (0, 6):
            raise StudyError(f"The supports leave {free} rigid motion{'s' if free > 1 else ''} free. A modal study is "
                             "either of a held part (no rigid motion) or of a free one (no supports at all).",
                             "Remove every support for free-free modes, or hold the part fully.", kind="unconstrained")
        system = S.System(sp, K, con, cancelled)
        mats = spec["materials"]
        c = min(np.sqrt(mt["E"] / (mt["density"] * 1e-12)) for mt in mats)      # slowest bar wave speed, mm/s
        r = S.solve_modal(system, M, k, free_body=(free == 6), w_ref=0.1 * c / geo.diag)
        return {"values": [float(x) for x in r["hz"]], "modes": r["modes"], "free_body": free == 6,
                "record": {"frequencies_Hz": [float(x) for x in r["hz"]], "solver": r["method"],
                           "mass_g": float(M.sum() / 3 * 1e6)}}
    levels, stop, seconds = _uniform_levels(geo, spec, opt, progress, cancelled, level, opt["tol_freq"], k)
    lv = levels[-1]
    model = lv["model"]
    vals = np.array([x["values"] for x in levels], float)
    ss = [series(vals[:, i]) for i in range(vals.shape[1])]
    worst = max((s["error"] if s["error"] is not None else np.inf) for s in ss)
    converged = len(levels) >= 3 and worst <= opt["tol_freq"]
    out = {"kind": "modal", "engine_version": ENGINE_VERSION, "converged": bool(converged), "seconds": round(seconds, 2),
           "stopped_because": stop or "every tolerance was met", "free_body": lv["free_body"],
           "frequencies_Hz": [s["value"] for s in ss],
           "modes": [{"mode": i + 1, "frequency_Hz": s["value"], "extrapolated_Hz": s["extrapolated"], "error": s["error"]}
                     for i, s in enumerate(ss)],
           "mass_g": lv["record"]["mass_g"],
           "convergence": {"levels": [x["record"] for x in levels], "frequencies": ss, "tolerance": {"frequency": opt["tol_freq"]},
                           "method": "h-refinement: the solid is meshed again at 0.72 x the size, everywhere; the stated "
                                     "error is twice the last change (or Aitken's remaining change, when larger) "
                                     "where the levels shrink steadily, and twice the larger of the last two changes "
                                     "where they go up and down. An estimate with a margin, not a bound."},
           "discretisation_error": {"frequency": None if not np.isfinite(worst) else worst},
           "mesh": {"element": _element(model), "mesher": "Netgen",
                    "tets": lv["record"]["tets"], "nodes": lv["record"]["nodes"], "unknowns": lv["record"]["unknowns"],
                    "h_mean_mm": lv["record"]["h_mean_mm"], "solids": geo.solids, "bonded": bool(geo.glued)},
           "model": "modal (undamped natural frequencies, consistent mass)",
           "assumptions": ASSUMPTIONS + ["no damping; no prestress from loads (loads are ignored in a modal study)"]}
    if not converged:
        out["not_converged_because"] = (f"a frequency still changes by {100 * worst:.2f} % per refinement" if np.isfinite(worst)
                                        else "fewer than three refinements were solved") + \
            (f". Stopped because {stop}." if stop else ".")
    out["evidence"] = evidence(out)
    modes = lv["modes"].reshape(lv["modes"].shape[0], -1, 3)
    modes = modes / np.maximum(np.abs(modes).max(axis=(1, 2), keepdims=True), 1e-300)       # shapes, largest = 1
    fld = _surface_field(model, {"modes": modes})
    fld["mode_frequencies_Hz"] = out["frequencies_Hz"]
    return out, fld


def run_buckling(geo, spec, progress, cancelled) -> tuple[dict, dict]:
    opt = {**DEFAULTS, "dof_max": EIG_DOF_MAX, **(spec.get("mesh") or {})}
    k = int(spec.get("modes") or 3)

    def level(model: Model):
        lv = _static_level(model, cancelled, direct=model.sp.ndof <= S.DIRECT_EIG_BELOW)   # factored once, used twice
        sp = model.sp
        sq = sp.element_stress_q(lv["sol"]["u"], model.lam, model.mu)
        r = S.solve_buckling(lv["system"], sp.geometric(sq), k)
        if len(r["factors"]) == 0:
            raise StudyError("Nothing in the part is in compression under these loads, so it does not buckle.",
                             "Buckling needs a compressive load path (a column pushed along its length, a thin wall "
                             "in compression).", kind="no_buckling")
        vals = [float(x) for x in r["factors"]] + [float("nan")] * (k - len(r["factors"]))
        return {"values": vals, "modes": r["modes"],
                "record": {"load_factors": [float(x) for x in r["factors"]], "solver": lv["system"].method,
                           "force_balance": lv["sol"]["force_residual"], "moment_balance": lv["sol"]["moment_residual"]}}
    levels, stop, seconds = _uniform_levels(geo, spec, opt, progress, cancelled, level, opt["tol_buckling"], 1)
    lv = levels[-1]
    vals = np.array([x["values"] for x in levels], float)
    ss = [series(vals[:, i]) for i in range(vals.shape[1]) if np.all(np.isfinite(vals[:, i]))]
    first = ss[0]
    converged = len(levels) >= 3 and first["error"] is not None and first["error"] <= opt["tol_buckling"]
    out = {"kind": "buckling", "engine_version": ENGINE_VERSION, "converged": bool(converged), "seconds": round(seconds, 2),
           "stopped_because": stop or "every tolerance was met",
           "load_factor": first["value"], "load_factor_extrapolated": first["extrapolated"],
           "load_factors": [s["value"] for s in ss],
           "meaning": "The loads as given, multiplied by the load factor, are the lowest at which the perfect elastic "
                      "part buckles. A real part buckles earlier: it is never perfectly straight, and its material "
                      "may yield first. A factor below 1 means it buckles under the loads as given.",
           "convergence": {"levels": [x["record"] for x in levels], "load_factors": ss,
                           "tolerance": {"load_factor": opt["tol_buckling"]},
                           "method": "h-refinement: the solid is meshed again at 0.72 x the size, everywhere; the stated "
                                     "error is twice the last change (or Aitken's remaining change, when larger) "
                                     "where the levels shrink steadily, and twice the larger of the last two changes "
                                     "where they go up and down. An estimate with a margin, not a bound."},
           "discretisation_error": {"load_factor": first["error"]},
           "mesh": {"element": _element(lv["model"]), "mesher": "Netgen",
                    "tets": lv["record"]["tets"], "nodes": lv["record"]["nodes"], "unknowns": lv["record"]["unknowns"],
                    "h_mean_mm": lv["record"]["h_mean_mm"], "solids": geo.solids, "bonded": bool(geo.glued)},
           "model": "linear (eigenvalue) buckling on the stress of the linear static solution",
           "assumptions": ASSUMPTIONS + ["a perfect shape with no imperfection; the load keeps its direction"]}
    if not converged:
        e = first["error"]
        out["not_converged_because"] = (f"the load factor still changes by {100 * e:.2f} % per refinement" if e is not None
                                        else "fewer than three refinements were solved") + \
            (f". Stopped because {stop}." if stop else ".")
    out["evidence"] = evidence(out)
    modes = lv["modes"].reshape(lv["modes"].shape[0], -1, 3)
    modes = modes / np.maximum(np.abs(modes).max(axis=(1, 2), keepdims=True), 1e-300)
    fld = _surface_field(lv["model"], {"modes": modes})
    fld["mode_load_factors"] = out["load_factors"]
    return out, fld


def run_thermal(geo, spec, progress, cancelled) -> tuple[dict, dict]:
    """Steady heat conduction: the temperature field, the heat through each condition and the heat balance."""
    from . import thermal as thermal_mod
    opt = {**DEFAULTS, "dof_max": 900_000, **(spec.get("mesh") or {})}

    def level(model: Model):
        T, info = thermal_mod.solve(model, model.faces)
        span = info["t_max_C"] - info["t_min_C"]
        return {"values": [span, info["heat_through_W"]], "T": T, "info": info,
                "record": {"t_max_C": info["t_max_C"], "t_min_C": info["t_min_C"], "heat_through_W": info["heat_through_W"],
                           "balance_residual": info["balance_residual"], "unknowns_scalar": int(model.sp.N)}}
    levels, stop, seconds = _uniform_levels(geo, spec, opt, progress, cancelled, level, opt["tol_temp"], 2)
    lv = levels[-1]
    model = lv["model"]
    vals = np.array([x["values"] for x in levels], float)
    ss = [series(vals[:, i]) for i in range(2)]
    errs = [s["error"] for s, v in zip(ss, vals[-1]) if abs(v) > 1e-12]
    worst = max(errs) if errs and all(e is not None for e in errs) else (0.0 if not errs else np.inf)
    balanced = lv["info"]["balance_residual"] <= 1e-6
    converged = len(levels) >= 3 and worst <= opt["tol_temp"] and balanced
    info = lv["info"]
    out = {"kind": "thermal", "engine_version": ENGINE_VERSION, "converged": bool(converged), "seconds": round(seconds, 2),
           "stopped_because": stop or "every tolerance was met",
           "t_max_C": info["t_max_C"], "t_min_C": info["t_min_C"],
           "t_max_at": _where(model, int(np.argmax(lv["T"])))["at"], "t_min_at": _where(model, int(np.argmin(lv["T"])))["at"],
           "heat_through_W": info["heat_through_W"], "conditions": info["conditions"],
           "heat_balance": {"residual": info["balance_residual"], "balanced": bool(balanced),
                            "note": "heat in through the conditions against heat out, as a share of the heat through"},
           "convergence": {"levels": [x["record"] for x in levels], "temperature_span": ss[0], "heat_through": ss[1],
                           "tolerance": {"temperature": opt["tol_temp"]},
                           "method": "h-refinement: the solid is meshed again at 0.72 x the size, everywhere; the stated "
                                     "error is twice the last change (or Aitken's remaining change, when larger) "
                                     "where the levels shrink steadily, and twice the larger of the last two changes "
                                     "where they go up and down. An estimate with a margin, not a bound."},
           "discretisation_error": {"temperature": None if not np.isfinite(worst) else float(worst)},
           "mesh": {"element": _element(model), "mesher": "Netgen", "tets": lv["record"]["tets"], "nodes": lv["record"]["nodes"],
                    "unknowns": int(model.sp.N), "h_mean_mm": lv["record"]["h_mean_mm"], "solids": geo.solids,
                    "bonded": bool(geo.glued)},
           "model": "steady heat conduction", "assumptions": THERMAL_ASSUMPTIONS +
           ["several solids are in perfect thermal contact where they touch"]}
    if not converged:
        out["not_converged_because"] = (("the heat balance does not close" if not balanced else
                                         f"the temperature span or the heat flow still changes by {100 * worst:.2f} % per refinement"
                                         if np.isfinite(worst) else "fewer than three refinements were solved")
                                        + (f". Stopped because {stop}." if stop else "."))
    out["evidence"] = evidence(out)
    if _KEEP is not None:
        _KEEP.update(model=model, T=lv["T"])
    fld = _surface_field(model, {"temperature": lv["T"], "heat_flux": thermal_mod.flux(model, lv["T"]) * 1e6})
    fld["units"]["temperature"], fld["units"]["heat_flux"] = "degC", "W/m2"
    return out, fld


CASE_KEYS = ("name", "converged", "safety_factor", "safety_factor_withheld", "peak_von_mises_MPa", "peak_at",
             "peak_max_principal_MPa", "max_displacement_mm", "max_displacement_at", "evidence", "not_converged_because",
             "loads", "singularities", "discretisation_error", "seconds")


def run_load_cases(geo, spec, progress, cancelled) -> tuple[dict, dict]:
    """A static study with several load cases: each case solved alone (the study's "loads" in every case, then the
    case's own), each refined to its own tolerance. The case with the lowest safety factor governs (the highest
    peak stress when no strength is known); the result is that case's, with every case's numbers beside it. It is
    converged only when every case is: one case that did not settle withholds the safety factor."""
    cases = spec["load_cases"]
    done = []
    for i, case in enumerate(cases):
        name = case.get("name") or f"case {i + 1}"

        def prog(text, fraction=None, i=i, name=name):
            progress(f"Load case {i + 1} of {len(cases)} ({name}): {text}",
                     None if fraction is None else (i + fraction) / len(cases))
        one = {k: v for k, v in spec.items() if k != "load_cases"}
        one["loads"] = list(spec.get("loads") or []) + list(case.get("loads") or [])
        res, fld = run_static(geo, one, prog, cancelled)
        done.append((name, res, fld))
    rows = [{"name": n, **{k: r[k] for k in CASE_KEYS if k in r and k != "name"}} for n, r, _ in done]
    conv = all(r["converged"] for _, r, _ in done)
    with_sf = [(i, r["safety_factor"]["low"]) for i, (_, r, _) in enumerate(done) if r.get("safety_factor")]
    if conv and len(with_sf) == len(done):
        g = min(with_sf, key=lambda x: x[1])[0]
        why = "the lowest safety factor (its lower value)"
    else:
        g = int(np.argmax([r.get("peak_von_mises_MPa") or 0.0 for _, r, _ in done]))
        why = "the highest peak von Mises stress" + ("" if conv else " (not every case converged)")
    gname, out, fld = done[g]
    out = dict(out)
    out["load_cases"] = rows
    out["governing_case"] = {"name": gname, "index": g, "why": why}
    out["peak_von_mises_MPa"] = max(r.get("peak_von_mises_MPa") or 0.0 for _, r, _ in done)
    out["max_displacement_mm"] = max(r.get("max_displacement_mm") or 0.0 for _, r, _ in done)
    out["max_displacement_case"] = done[int(np.argmax([r.get("max_displacement_mm") or 0.0 for _, r, _ in done]))][0]
    out["seconds"] = round(sum(r["seconds"] for _, r, _ in done), 2)
    errs = [r.get("discretisation_error") or {} for _, r, _ in done]
    out["discretisation_error"] = {k: (max(e[k] for e in errs if e.get(k) is not None)
                                       if any(e.get(k) is not None for e in errs) else None)
                                   for k in ("stress", "displacement", "energy_norm_indicator", "criterion")}
    out["converged"] = conv
    if not conv:
        bad = [(n, r) for n, r, _ in done if not r["converged"]]
        out["safety_factor"] = None
        out["safety_factor_withheld"] = ("Load case " + ", ".join(f"“{n}”" for n, _ in bad) + " did not converge, so no "
                                         "safety factor is given for the study.")
        out["not_converged_because"] = "; ".join(f"{n}: {r.get('not_converged_because') or 'not converged'}" for n, r in bad)
    elif out.get("safety_factor"):
        out["safety_factor"] = {**out["safety_factor"], "case": gname,
                                "note": out["safety_factor"]["note"] + f"; the lowest of {len(done)} load cases ({gname})"}
    out["evidence"] = evidence(out)
    return out, fld


def run(geo, spec: dict, progress=None, cancelled=None, keep: dict | None = None) -> tuple[dict, dict]:
    """Solve a study on a mesh_mod.Geometry. Returns (result, field). Raises StudyError when the study cannot be set
    up (no such face, a part that is not held) and mesh_mod.MeshError when the solid cannot be meshed.
    keep: a dict that receives the finest level's model, displacement and stress (for probes in the verification)."""
    global _KEEP, _CANCELLED, _PROGRESS
    _KEEP = keep
    progress = progress or (lambda text, fraction=None: None)
    cancelled = cancelled or (lambda: False)
    _CANCELLED, _PROGRESS = cancelled, progress
    if any(mt.get("layers") for mt in spec.get("materials") or []):
        if spec.get("kind", "static") != "static":
            raise StudyError("A layered (printed) material is supported in a static study only.")
        if len(spec["materials"]) != 1:
            raise StudyError("A layered (printed) material is supported for a design of one solid only.")
    kind = spec.get("kind", "static")
    if not spec.get("materials"):
        raise StudyError("A study needs a material (E and Poisson's ratio at least).")
    for mt in spec["materials"]:
        if kind == "thermal":
            if not (mt.get("k") and mt["k"] > 0):
                raise StudyError(f"Material “{mt.get('name', '?')}” needs a thermal conductivity k > 0.")
            mt.setdefault("E", 1.0)                      # not used by a heat study; the model carries the fields
            mt.setdefault("nu", 0.0)
        elif not (mt.get("E") and mt["E"] > 0) or mt.get("nu") is None or not (-1 < mt["nu"] < 0.5):
            raise StudyError(f"Material “{mt.get('name', '?')}” needs Young's modulus E > 0 and Poisson's ratio below 0.5.")
    if spec.get("load_cases"):
        if kind != "static":
            raise StudyError("Load cases are for a static study.")
        fn = run_load_cases
        try:
            return fn(geo, spec, progress, cancelled)
        except S.SolveError as e:
            if str(e) == "cancelled":
                raise StudyError("Cancelled.", kind="cancelled") from None
            raise StudyError(str(e), kind="solver") from None
    try:
        fn = {"static": run_static, "modal": run_modal, "buckling": run_buckling, "thermal": run_thermal}[kind]
    except KeyError:
        raise StudyError(f"Unknown study kind “{kind}” (static, modal, buckling, thermal).") from None
    try:
        return fn(geo, spec, progress, cancelled)
    except S.SolveError as e:
        if str(e) == "cancelled":
            raise StudyError("Cancelled.", kind="cancelled") from None
        raise StudyError(str(e), kind="solver") from None
