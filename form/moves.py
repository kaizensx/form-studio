"""Solids a feature only moved: found by shape, so a layout feature does not claim the faces it carried.

A face of the finished solid belongs to the last feature that made the surface under it (form/kernel.py _attribute).
A feature that only puts parts in another place (a print layout, an arrangement, a mirror copy moved aside) makes no
surface, but every face of a part it moved lies somewhere new, so the plain rule gave it all of them: selecting
"Print layout" lit every part. Here each solid a stage holds is compared with the solids of the stage before it; a
solid with the same faces (type and area, one for one), the same volume and the same area, whose face centres one
rigid motion (a rotation and a translation, fitted and then checked on every face) carries onto the earlier solid's,
was moved, not made. Attribution then follows the face back through the motion to the feature that made it.

Runs in the kernel worker (OCCT). Measured, never guessed: a solid that does not match within the tolerances below is
treated as made by its feature, as before."""
from __future__ import annotations

import numpy as np

AREA_REL = 1e-6          # faces and solids compare by area within this share (and VOL_REL for volume)
VOL_REL = 1e-6
POS_TOL = 1e-3           # mm: every face centre must land within this of its partner after the fitted motion
MAX_FACES = 1500         # a solid with more faces than this (a texture) is not compared


class Motion:
    """One solid of a stage that is a rigidly moved copy of a solid of the stage before it: p_before = R.T @ (p - t)."""

    __slots__ = ("lo", "hi", "R", "t", "solid", "index")

    def __init__(self, solid, index: int, R: np.ndarray, t: np.ndarray):
        bb = solid.bounding_box()
        self.lo = np.array([bb.min.X, bb.min.Y, bb.min.Z])
        self.hi = np.array([bb.max.X, bb.max.Y, bb.max.Z])
        self.R, self.t, self.solid, self.index = R, t, solid, index

    def back(self, p) -> np.ndarray:
        return self.R.T @ (np.asarray(p, dtype=np.float64) - self.t)

    def holds(self, p, d: float) -> bool:
        p = np.asarray(p, dtype=np.float64)
        if np.any(p < self.lo - d) or np.any(p > self.hi + d):
            return False
        from build123d import Vertex
        try:
            return self.solid.distance_to(Vertex(*map(float, p))) <= d
        except Exception:
            return False


def _faces_key(solid):
    """(volume, area, [(surface type, area, centre)]) of a solid, or None when it is too large to compare."""
    faces = solid.faces()
    if len(faces) > MAX_FACES:
        return None
    rows = []
    for f in faces:
        c = f.center()
        rows.append((f.geom_type.name, float(f.area), np.array([c.X, c.Y, c.Z], dtype=np.float64)))
    return float(solid.volume), float(solid.area), rows


def _close(a: float, b: float, rel: float) -> bool:
    return abs(a - b) <= rel * max(1.0, abs(a), abs(b))


def _pairs(ra: list, rb: list):
    """Faces of two solids paired one for one by (type, area) in a stable order, or None when the sets differ."""
    if len(ra) != len(rb):
        return None
    ka = sorted(range(len(ra)), key=lambda i: (ra[i][0], round(ra[i][1], 4)))
    kb = sorted(range(len(rb)), key=lambda i: (rb[i][0], round(rb[i][1], 4)))
    for i, j in zip(ka, kb):
        if ra[i][0] != rb[j][0] or not _close(ra[i][1], rb[j][1], max(AREA_REL, 1e-5)):
            return None
    return list(zip(ka, kb))


def _quarter_turns() -> list:
    import itertools
    out = []
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1.0, -1.0), repeat=3):
            R = np.zeros((3, 3))
            for i, j in enumerate(perm):
                R[i, j] = signs[i]
            if np.linalg.det(R) > 0 and not np.allclose(R, np.eye(3)):
                out.append(R)
    return out


_QUARTER = _quarter_turns()


def _kabsch(P: np.ndarray, Q: np.ndarray):
    """R, t with R @ P_i + t ~= Q_i (least squares)."""
    cp, cq = P.mean(axis=0), Q.mean(axis=0)
    H = (P - cp).T @ (Q - cq)
    U, _s, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
    D = np.diag([1.0, 1.0, d])
    R = Vt.T @ D @ U.T
    return R, cq - R @ cp


def _fits(R, t, ca: list, cb: list) -> bool:
    """Every face centre of the earlier solid (cb), moved by R, t, lands on a face centre of the later one (ca)."""
    A = np.array(ca)
    for q in cb:
        m = R @ q + t
        if np.min(np.linalg.norm(A - m, axis=1)) > POS_TOL:
            return False
    return True


def rigid(a_key, b_key):
    """R, t carrying solid b onto solid a, or None. Keys from _faces_key."""
    if a_key is None or b_key is None:
        return None
    va, aa, ra = a_key
    vb, ab, rb = b_key
    if not (_close(va, vb, VOL_REL) and _close(aa, ab, AREA_REL * 10)):
        return None
    pairs = _pairs(ra, rb)
    if pairs is None:
        return None
    ca = [r[2] for r in ra]
    cb = [r[2] for r in rb]
    # a translation first: the cheap, common case (a layout that slides parts apart)
    t = np.mean(ca, axis=0) - np.mean(cb, axis=0)
    eye = np.eye(3)
    if _fits(eye, t, ca, cb):
        return eye, t
    # a quarter-turn rotation (laid on its back, flipped, turned to the side): the 23 others of the cube's group,
    # each tried about the centres' middle; a symmetric part, whose faces cannot be paired by area, is found here
    ma, mb = np.mean(ca, axis=0), np.mean(cb, axis=0)
    for R in _QUARTER:
        t = ma - R @ mb
        if _fits(R, t, ca, cb):
            return R, t
    # any other rotation: fitted on the faces whose (type, area) is unique to them, where the pairing cannot be wrong
    keys = [(r[0], round(r[1], 4)) for r in ra]
    uniq = [(i, j) for i, j in pairs if keys.count(keys[i]) == 1]
    if len(uniq) < 3:
        return None
    P = np.array([cb[j] for _i, j in uniq])
    Q = np.array([ca[i] for i, _j in uniq])
    if np.linalg.matrix_rank(P - P.mean(axis=0), tol=1e-6) < 2:
        return None
    R, t = _kabsch(P, Q)
    if not _fits(R, t, ca, cb):
        return None
    return R, t


def stage_motions(before, after) -> list:
    """[Motion] for each solid of `after` that is a rigidly moved copy of a solid of `before` it was not already
    (a solid left where it was is the earlier feature's by the ordinary rule, and is not listed)."""
    if before is None or after is None or not hasattr(before, "solids") or not hasattr(after, "solids"):
        return []
    try:
        sb, sa = list(before.solids()), list(after.solids())
    except Exception:
        return []
    if not sb or not sa or len(sa) > 64 or len(sb) > 64:
        return []
    kept = {hash(f) for s in sb for f in s.faces()}
    now = {hash(f) for s in sa for f in s.faces()}
    out = []
    keys_b = None
    # an earlier solid still there, unchanged, is not where a moved one came from: a copy placed beside it (a
    # pattern, a mirror) is made by its feature
    used: set = {j for j, s in enumerate(sb) if all(hash(f) in now for f in s.faces())}
    for i, s in enumerate(sa):
        try:
            faces = s.faces()
            if faces and all(hash(f) in kept for f in faces):
                continue                                 # carried over unchanged: not a motion
            ka = _faces_key(s)
            if ka is None:
                continue
            if keys_b is None:
                keys_b = [_faces_key(x) for x in sb]
            for j, kb in enumerate(keys_b):
                if j in used:
                    continue
                m = rigid(ka, kb)
                if m is None:
                    continue
                R, t = m
                if np.allclose(R, np.eye(3)) and np.linalg.norm(t) <= POS_TOL:
                    continue                             # in place (a rebuilt copy): the ordinary rule decides
                used.add(j)
                out.append(Motion(s, i, R, t))
                break
        except Exception:                                # a solid OCCT cannot measure is simply not a motion
            continue
    return out
