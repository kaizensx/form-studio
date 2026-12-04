"""The finite-element solver of the strength studies: linear elasticity on quadratic tetrahedra (FEA engine's Python).

Units: mm, N, MPa (N/mm2), tonne (so that N = tonne x mm/s2), seconds, Hz. Density is tonne/mm3 (kg/m3 x 1e-12).

    sp = Space(mesh)                               # 10-node (quadratic) tetrahedra, curved where the geometry is
    K = sp.stiffness(lam, mu)                      # per-element Lame constants
    f = sp.traction(tris, t) + sp.body(rho, g)
    con = Constraints(sp); con.fix(nodes); con.slide(nodes, normals)
    u = solve_static(sp, K, f, con)
    s = sp.stress(u, lam, mu)                      # smoothed nodal stress, element stress, error indicator

The model is linear elastic and small strain: stress is proportional to load, a part that yields, buckles, slips or
comes apart is not modelled here. Shape functions and the element mapping come from scikit-fem (ElementTetP2 on a
quadratic mesh: isoparametric elements whose mid-side nodes lie on the geometry; an element a curved side would turn
inside out makes the whole mesh fall back to straight sides, and the result says so). The element matrices are
assembled here from the shape-function gradients so stiffness, mass, geometric stiffness and the stress recovery share one code
path. Equations are solved with conjugate gradients preconditioned by smoothed-aggregation multigrid (PyAMG) with the
six rigid-body modes as its near-null space, to a relative residual of SOLVE_TOL; a small system is solved directly.
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp_
import scipy.sparse.linalg as spla

SOLVE_TOL = 1e-9
DIRECT_BELOW = 15000          # free unknowns below which one load case is solved by a sparse direct factorisation
DIRECT_EIG_BELOW = 160000     # ... and below which an eigenproblem is (it needs many solves with one matrix)
CHUNK = 20000                 # elements per assembly block

# reference mass matrix of a 6-node triangle (3 corners, then mid-sides 01, 12, 20), times area: integral of Ni Nj
_M6 = np.array([[6, -1, -1, 0, -4, 0], [-1, 6, -1, 0, 0, -4], [-1, -1, 6, -4, 0, 0],
                [0, 0, -4, 32, 16, 16], [-4, 0, 0, 16, 32, 16], [0, -4, 0, 16, 16, 32]], dtype=float) / 180.0


CURVED_ORDER = 5              # quadrature on elements with curved sides: 14 points, all weights positive


def _tri6(pts: np.ndarray):
    """Shape functions of the 6-node triangle (corners 0, 1, 2; mid-sides 01, 12, 20) and their derivatives at
    points (q, 2) of the reference triangle: (N (6, q), dN/da (6, q), dN/db (6, q))."""
    a, b = pts[:, 0], pts[:, 1]
    c = 1 - a - b
    N = np.array([c * (2 * c - 1), a * (2 * a - 1), b * (2 * b - 1), 4 * c * a, 4 * a * b, 4 * b * c])
    dA = np.array([-(4 * c - 1), 4 * a - 1, 0 * a, 4 * (c - a), 4 * b, -4 * b])
    dB = np.array([-(4 * c - 1), 0 * a, 4 * b - 1, -4 * a, 4 * a, 4 * (c - b)])
    return N, dA, dB


# a 7-point rule of degree 5 on the reference triangle (Radon 1948), weights sum to 1/2
_s = np.sqrt(15.0)
_a1, _a2 = (6 - _s) / 21, (6 + _s) / 21
_TRI_Q = np.array([[1 / 3, 1 / 3], [_a1, _a1], [1 - 2 * _a1, _a1], [_a1, 1 - 2 * _a1], [_a2, _a2], [1 - 2 * _a2, _a2],
                   [_a2, 1 - 2 * _a2]])
_TRI_W = np.array([9 / 80] + [(155 - _s) / 2400] * 3 + [(155 + _s) / 2400] * 3)
_TRI_NODES = np.array([[0, 0], [1, 0], [0, 1], [0.5, 0], [0.5, 0.5], [0, 0.5]], dtype=float)


class SolveError(RuntimeError):
    pass


def lame(E, nu):
    E, nu = np.asarray(E, float), np.asarray(nu, float)
    return E * nu / ((1 + nu) * (1 - 2 * nu)), E / (2 * (1 + nu))


def isotropic_tensor(lam: float, mu: float) -> np.ndarray:
    """The elasticity tensor C (3, 3, 3, 3) of an isotropic material: s_ij = C_ijkl e_kl."""
    d = np.eye(3)
    return (lam * np.einsum("ij,kl->ijkl", d, d) + mu * (np.einsum("ik,jl->ijkl", d, d) + np.einsum("il,jk->ijkl", d, d)))


def _mandel_to_tensor(M: np.ndarray) -> np.ndarray:
    """A 6 x 6 matrix in Mandel notation (11, 22, 33, sqrt2 23, sqrt2 13, sqrt2 12) as a (3, 3, 3, 3) tensor."""
    pairs = [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]
    w = [1.0, 1.0, 1.0, np.sqrt(2.0), np.sqrt(2.0), np.sqrt(2.0)]
    T = np.zeros((3, 3, 3, 3))
    for a, (i, j) in enumerate(pairs):
        for b, (k, l) in enumerate(pairs):
            v = M[a, b] / (w[a] * w[b])
            T[i, j, k, l] = T[j, i, k, l] = T[i, j, l, k] = T[j, i, l, k] = v
    return T


def transverse_isotropic(E_p: float, E_z: float, nu_p: float, nu_zp: float, G_zp: float, axis) -> tuple:
    """Elasticity and compliance tensors (each (3, 3, 3, 3), global frame) of a transversely isotropic material whose
    axis of symmetry is `axis` (a printed part: the build direction, across the layers).

    E_p, nu_p: Young's modulus and Poisson's ratio in the plane of isotropy (in the layers). E_z: Young's modulus
    along the axis. nu_zp: contraction in the plane per unit extension along the axis (so nu_pz / E_p = nu_zp / E_z).
    G_zp: shear modulus between the axis and the plane. The in-plane shear modulus is E_p / (2 (1 + nu_p)).
    Raises SolveError when the five constants are not those of a stable material (Lekhnitskii 1963; Jones, Mechanics
    of Composite Materials, section 2.4: the compliance must be positive definite)."""
    if not (E_p > 0 and E_z > 0 and G_zp > 0):
        raise SolveError("A layered material needs positive moduli (in-plane, across the layers, and in shear).")
    Sm = np.zeros((6, 6))
    Sm[0, 0] = Sm[1, 1] = 1.0 / E_p
    Sm[0, 1] = Sm[1, 0] = -nu_p / E_p
    Sm[0, 2] = Sm[2, 0] = Sm[1, 2] = Sm[2, 1] = -nu_zp / E_z
    Sm[2, 2] = 1.0 / E_z
    Sm[3, 3] = Sm[4, 4] = 1.0 / (2.0 * G_zp)                     # Mandel: e_23 sqrt2 = S44 s_23 sqrt2
    Sm[5, 5] = (1.0 + nu_p) / E_p
    if np.linalg.eigvalsh(Sm).min() <= 0:
        raise SolveError(f"The layered material's constants are not those of a stable material (E in-plane {E_p:g}, "
                         f"E across {E_z:g}, Poisson's ratios {nu_p:g} and {nu_zp:g}): the compliance is not positive "
                         "definite. Check the Poisson's ratios.")
    Cm = np.linalg.inv(Sm)
    b = np.asarray(axis, float)
    b = b / np.linalg.norm(b)
    a = np.eye(3)[int(np.argmin(np.abs(b)))]
    e1 = a - (a @ b) * b
    e1 /= np.linalg.norm(e1)
    Q = np.column_stack([e1, np.cross(b, e1), b])                # columns: the material's axes in the global frame

    def rot(T):
        return np.einsum("ia,jb,kc,ld,abcd->ijkl", Q, Q, Q, Q, T, optimize=True)
    return rot(_mandel_to_tensor(Cm)), rot(_mandel_to_tensor(Sm))


def young_along(E_p: float, E_z: float, nu_zp: float, G_zp: float, angle_deg: float) -> float:
    """Young's modulus of a transversely isotropic material along a direction at angle_deg from its axis
    (Lekhnitskii; Jones eq. 2.97 with 1 = the axis): 1/E = cos^4/E_z + sin^4/E_p + (1/G_zp - 2 nu_zp/E_z) sin^2 cos^2."""
    c, s = np.cos(np.radians(angle_deg)), np.sin(np.radians(angle_deg))
    return float(1.0 / (c ** 4 / E_z + s ** 4 / E_p + (1.0 / G_zp - 2.0 * nu_zp / E_z) * s * s * c * c))


def _mat3(s: np.ndarray) -> np.ndarray:
    m = np.empty(s.shape[:-1] + (3, 3))
    m[..., 0, 0], m[..., 1, 1], m[..., 2, 2] = s[..., 0], s[..., 1], s[..., 2]
    m[..., 0, 1] = m[..., 1, 0] = s[..., 3]
    m[..., 1, 2] = m[..., 2, 1] = s[..., 4]
    m[..., 0, 2] = m[..., 2, 0] = s[..., 5]
    return m


def von_mises(s: np.ndarray) -> np.ndarray:
    """s[..., 6] = xx, yy, zz, xy, yz, zx."""
    return np.sqrt(np.maximum(0.5 * ((s[..., 0] - s[..., 1]) ** 2 + (s[..., 1] - s[..., 2]) ** 2 + (s[..., 2] - s[..., 0]) ** 2)
                              + 3 * (s[..., 3] ** 2 + s[..., 4] ** 2 + s[..., 5] ** 2), 0.0))


def principal(s: np.ndarray) -> np.ndarray:
    """Principal stresses, descending, of s[..., 6]."""
    m = np.empty(s.shape[:-1] + (3, 3))
    m[..., 0, 0], m[..., 1, 1], m[..., 2, 2] = s[..., 0], s[..., 1], s[..., 2]
    m[..., 0, 1] = m[..., 1, 0] = s[..., 3]
    m[..., 1, 2] = m[..., 2, 1] = s[..., 4]
    m[..., 0, 2] = m[..., 2, 0] = s[..., 5]
    return np.linalg.eigvalsh(m)[..., ::-1]


class Space:
    """Quadratic displacement on a tetrahedral mesh. Node k has unknowns 3k, 3k+1, 3k+2 (x, y, z)."""

    def __init__(self, mesh):
        from skfem import Basis, ElementTetP2, MeshTet, MeshTet2
        self.mesh = mesh
        self.nv = mesh.P.shape[0]
        p, t = np.ascontiguousarray(mesh.P.T), np.ascontiguousarray(mesh.T.T)
        self.sk = MeshTet(p, t, validate=False)
        el = ElementTetP2()
        b = Basis(self.sk, el, intorder=2)
        self._index(b)
        self.curved, self.curved_note = False, ""
        if getattr(mesh, "edge_mid", None) is not None:
            X = np.asarray(b.doflocs).T.copy()
            X[self.mid(mesh.edges[:, 0], mesh.edges[:, 1])] = mesh.edge_mid
            try:
                sk2 = MeshTet2(np.ascontiguousarray(X.T), t, validate=False)
                b2 = Basis(sk2, el, intorder=CURVED_ORDER)
                ok = np.allclose(np.asarray(b2.doflocs), X.T, atol=1e-9 * max(np.abs(X).max(), 1.0)) and \
                    np.array_equal(np.asarray(b2.element_dofs), self.edofs)
                bn = Basis(sk2, el, quadrature=(np.asarray(el.doflocs).T.copy(), np.full(10, 1.0 / 60.0)))
                if ok and float(np.asarray(b2.dx).min()) > 0 and float(np.asarray(bn.dx).min()) > 0:
                    self.sk, b, self.curved = sk2, b2, True
                else:
                    self.curved_note = ("an element would be turned inside out by its curved sides" if ok else
                                        "the curved mesh's numbering did not match")
            except Exception as e:               # noqa: BLE001 - straight sides are a valid, coarser model
                self.curved_note = f"{type(e).__name__}: {e}"
        self.b2 = b
        self.X = np.asarray(b.doflocs).T.copy()                  # (N, 3)
        self.dx = np.asarray(b.dx)                               # (nel, nq)
        self.dN = np.stack([np.asarray(b.basis[a][0].grad) for a in range(10)])     # (10, 3, nel, nq)
        self.Nq = np.stack([np.asarray(b.basis[a][0].value) for a in range(10)])    # (10, nel, nq)
        self.vol = self.dx.sum(axis=1)
        w = np.full(10, 1.0 / 60.0)
        self.bn = Basis(self.sk, el, quadrature=(np.asarray(el.doflocs).T.copy(), w))     # gradients at the 10 nodes
        self.dNn = np.stack([np.asarray(self.bn.basis[a][0].grad) for a in range(10)])    # (10, 3, nel, 10)

    def _index(self, b) -> None:
        """Node numbering (the same for straight and curved sides): corners first, then one node per edge."""
        self.edofs = np.asarray(b.element_dofs)                  # (10, nel)
        self.N = int(np.asarray(b.doflocs).shape[1])
        self.nel = self.edofs.shape[1]
        self.ndof = 3 * self.N
        ed = np.sort(np.asarray(self.sk.edges), axis=0)
        code = ed[0].astype(np.int64) * self.nv + ed[1]
        order = np.argsort(code)
        self._ecode, self._edof = code[order], np.asarray(b.edge_dofs)[0][order]
        self._vdof = np.asarray(b.nodal_dofs)[0]

    # ---- nodes of boundary triangles -----------------------------------------------------------------------------
    def mid(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        lo, hi = np.minimum(a, b).astype(np.int64), np.maximum(a, b).astype(np.int64)
        k = np.searchsorted(self._ecode, lo * self.nv + hi)
        return self._edof[k]

    def tri_nodes(self, tris: np.ndarray) -> np.ndarray:
        """(n, 6) nodes of boundary triangles: corners 0, 1, 2 and mid-sides 01, 12, 20."""
        S = self.mesh.S[tris]
        v = self._vdof[S]
        return np.column_stack([v, self.mid(S[:, 0], S[:, 1]), self.mid(S[:, 1], S[:, 2]), self.mid(S[:, 2], S[:, 0])])

    # ---- matrices --------------------------------------------------------------------------------------------------
    def _rows(self, s: slice):
        d = self.edofs[:, s].T                                    # (n, 10)
        return (3 * d[:, :, None] + np.arange(3)[None, None, :]).reshape(len(d), 30)

    def stiffness(self, lam: np.ndarray, mu: np.ndarray) -> sp_.csr_matrix:
        I, J, V = [], [], []
        eye = np.eye(3)
        for a in range(0, self.nel, CHUNK):
            s = slice(a, min(a + CHUNK, self.nel))
            G = np.einsum("aieq,bjeq,eq->eaibj", self.dN[:, :, s], self.dN[:, :, s], self.dx[s], optimize=True)
            la, m = lam[s, None, None, None, None], mu[s, None, None, None, None]
            tr = np.einsum("eakbk->eab", G)
            Ke = la * G + m * np.swapaxes(G, 2, 4) + m * tr[:, :, None, :, None] * eye[None, None, :, None, :]
            n = Ke.shape[0]
            r = self._rows(s)
            I.append(np.repeat(r, 30, axis=1).ravel())
            J.append(np.tile(r, (1, 30)).ravel())
            V.append(Ke.reshape(n, 900).ravel())
        K = sp_.coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), shape=(self.ndof, self.ndof)).tocsr()
        K.sum_duplicates()
        return ((K + K.T) * 0.5).tocsr()

    def stiffness_c(self, C: list, mat: np.ndarray) -> sp_.csr_matrix:
        """Stiffness for a general elasticity tensor per material: C[k] is (3, 3, 3, 3), mat[e] the material of
        element e. K[a i, b j] = integral of C_ikjl dNa/dx_k dNb/dx_l."""
        I, J, V = [], [], []
        for a in range(0, self.nel, CHUNK):
            s = slice(a, min(a + CHUNK, self.nel))
            G = np.einsum("akeq,bleq,eq->eakbl", self.dN[:, :, s], self.dN[:, :, s], self.dx[s], optimize=True)
            Ke = np.empty((G.shape[0], 10, 3, 10, 3))
            ms = mat[s]
            for k in np.unique(ms):
                sel = ms == k
                Ke[sel] = np.einsum("eakbl,ikjl->eaibj", G[sel], C[int(k)], optimize=True)
            n = Ke.shape[0]
            r = self._rows(s)
            I.append(np.repeat(r, 30, axis=1).ravel())
            J.append(np.tile(r, (1, 30)).ravel())
            V.append(Ke.reshape(n, 900).ravel())
        K = sp_.coo_matrix((np.concatenate(V), (np.concatenate(I), np.concatenate(J))), shape=(self.ndof, self.ndof)).tocsr()
        K.sum_duplicates()
        return ((K + K.T) * 0.5).tocsr()

    def _scalar(self, Ae: np.ndarray) -> sp_.csr_matrix:
        d = self.edofs.T
        I = np.repeat(d, 10, axis=1).ravel()
        J = np.tile(d, (1, 10)).ravel()
        A = sp_.coo_matrix((Ae.reshape(-1), (I, J)), shape=(self.N, self.N)).tocsr()
        A.sum_duplicates()
        return A

    def mass(self, rho: np.ndarray) -> sp_.csr_matrix:
        """Consistent mass matrix (tonne), density per element in tonne/mm3."""
        from skfem import Basis, ElementTetP2
        b4 = Basis(self.sk, ElementTetP2(), intorder=6 if self.curved else 4)
        Nq = np.stack([np.asarray(b4.basis[a][0].value) for a in range(10)])     # (10, nel, nq)
        Me = np.einsum("aeq,beq,eq->eab", Nq, Nq, np.asarray(b4.dx) * rho[:, None], optimize=True)
        return sp_.kron(self._scalar(Me), sp_.identity(3), format="csr")

    def conduction(self, k: np.ndarray) -> sp_.csr_matrix:
        """Heat conduction matrix (N x N): integral of k grad Na . grad Nb, conductivity per element."""
        Ke = np.einsum("aieq,bieq,eq->eab", self.dN, self.dN, self.dx * k[:, None], optimize=True)
        A = self._scalar(Ke)
        return ((A + A.T) * 0.5).tocsr()

    def surface_load(self, tris: np.ndarray, value: float) -> np.ndarray:
        """Scalar nodal loads of a density `value` on boundary triangles: integral of value Na over the surface."""
        f = np.zeros(self.N)
        if len(tris):
            nodes, N, w, nJ = self.surface_quad(tris)
            np.add.at(f, nodes, float(value) * np.einsum("aq,q,nq->na", N, w, np.linalg.norm(nJ, axis=2)))
        return f

    def surface_mass(self, tris: np.ndarray, coef: float) -> sp_.csr_matrix:
        """Scalar surface matrix: integral of coef Na Nb over boundary triangles (convection)."""
        nodes, N, w, nJ = self.surface_quad(tris)
        Me = float(coef) * np.einsum("aq,bq,q,nq->nab", N, N, w, np.linalg.norm(nJ, axis=2))
        I = np.repeat(nodes, 6, axis=1).ravel()
        J = np.tile(nodes, (1, 6)).ravel()
        A = sp_.coo_matrix((Me.reshape(-1), (I, J)), shape=(self.N, self.N)).tocsr()
        A.sum_duplicates()
        return A

    def thermal_load(self, beta: np.ndarray, dT: np.ndarray) -> np.ndarray:
        """Nodal forces of a temperature change dT (N,) held back by the material: beta = (3 lam + 2 mu) alpha per
        element. Integral of beta dT div(v)."""
        dTq = np.einsum("beq,eb->eq", self.Nq, dT[self.edofs.T])
        fe = np.einsum("aieq,eq->eai", self.dN, self.dx * dTq * beta[:, None], optimize=True)
        f = np.zeros(self.ndof)
        np.add.at(f, (3 * self.edofs.T[:, :, None] + np.arange(3)).reshape(-1), fe.reshape(-1))
        return f

    def element_stress_q(self, u: np.ndarray, lam, mu) -> np.ndarray:
        """Stress at the stiffness quadrature points, (nel, nq, 3, 3)."""
        ue = u.reshape(-1, 3)[self.edofs.T]                       # (nel, 10, 3)
        H = np.einsum("ajeq,eai->eqij", self.dN, ue, optimize=True)            # du_i/dx_j
        e = 0.5 * (H + np.swapaxes(H, 2, 3))
        tr = np.einsum("eqii->eq", e)
        return lam[:, None, None, None] * tr[..., None, None] * np.eye(3) + 2 * mu[:, None, None, None] * e

    def geometric(self, sq: np.ndarray) -> sp_.csr_matrix:
        """Geometric (initial stress) stiffness from the stress sq of a solved load case."""
        Se = np.einsum("akeq,bleq,eqkl,eq->eab", self.dN, self.dN, sq, self.dx, optimize=True)
        return sp_.kron(self._scalar(Se), sp_.identity(3), format="csr")

    # ---- loads -----------------------------------------------------------------------------------------------------
    def surface_quad(self, tris: np.ndarray, at_nodes: bool = False):
        """Integration over boundary triangles as 6-node (curved) surfaces. Returns (nodes (n, 6), N (6, q),
        w (q,), nJ (n, q, 3)): the nodes, the shape functions at the points, the weights, and the outward normal times
        the area element at each point. at_nodes: the points are the six nodes themselves (weights are then None)."""
        nodes = self.tri_nodes(tris)
        Xn = self.X[nodes]                                        # (n, 6, 3)
        pts, w = (_TRI_NODES, None) if at_nodes else (_TRI_Q, _TRI_W)
        N, dNa, dNb = _tri6(pts)
        ta = np.einsum("aq,naj->nqj", dNa, Xn)
        tb = np.einsum("aq,naj->nqj", dNb, Xn)
        nJ = np.cross(ta, tb)
        flat = self._flat_normal(tris)
        nJ *= np.sign(np.einsum("nqj,nj->n", nJ, flat))[:, None, None]
        return nodes, N, w, nJ

    def _flat_normal(self, tris):
        """Outward normal of the flat triangle through the corners (away from the owning tetrahedron)."""
        if getattr(self, "_surf", None) is None:
            from . import mesh as mesh_mod
            self._surf = mesh_mod.surface(self.mesh)
        return self._surf["normal"][tris]

    def tri_area(self, tris: np.ndarray) -> np.ndarray:
        if len(tris) == 0:
            return np.zeros(0)
        _, _, w, nJ = self.surface_quad(tris)
        return np.einsum("q,nq->n", w, np.linalg.norm(nJ, axis=2))

    def traction(self, tris: np.ndarray, t=None, pressure: float | None = None) -> np.ndarray:
        """Nodal forces on boundary triangles of a traction t (N/mm2, (3,)), or of a pressure (MPa, pushing on the
        face along its own normal at every point of the curved surface)."""
        f = np.zeros(self.ndof)
        if len(tris) == 0:
            return f
        nodes, N, w, nJ = self.surface_quad(tris)
        if pressure is not None:
            fa = -float(pressure) * np.einsum("aq,q,nqj->naj", N, w, nJ)
        else:
            fa = np.einsum("aq,q,nq->na", N, w, np.linalg.norm(nJ, axis=2))[:, :, None] * np.asarray(t, float)[None, None, :]
        np.add.at(f, (3 * nodes[:, :, None] + np.arange(3)).reshape(-1), fa.reshape(-1))
        return f

    def traction_field(self, tris: np.ndarray, fn) -> np.ndarray:
        """Nodal forces of a traction that varies over the face: fn(X (n, q, 3) points, normal (n, q, 3) outward unit
        normals) -> t (n, q, 3) in N/mm2, integrated with the curved surface's own quadrature."""
        f = np.zeros(self.ndof)
        if len(tris) == 0:
            return f
        nodes, N, w, nJ = self.surface_quad(tris)
        dA = np.linalg.norm(nJ, axis=2)
        Xq = np.einsum("aq,naj->nqj", N, self.X[nodes])
        t = np.asarray(fn(Xq, nJ / np.maximum(dA, 1e-300)[:, :, None]), float)
        fa = np.einsum("aq,q,nq,nqj->naj", N, w, dA, t)
        np.add.at(f, (3 * nodes[:, :, None] + np.arange(3)).reshape(-1), fa.reshape(-1))
        return f

    def surface_points(self, tris: np.ndarray):
        """(X (n, q, 3), outward unit normal (n, q, 3), area weight (n, q)) at the quadrature points of the faces."""
        nodes, N, w, nJ = self.surface_quad(tris)
        dA = np.linalg.norm(nJ, axis=2)
        return np.einsum("aq,naj->nqj", N, self.X[nodes]), nJ / np.maximum(dA, 1e-300)[:, :, None], dA * w[None, :]

    def surface_spring(self, tris: np.ndarray, k_normal: float, k_tangent: float) -> sp_.csr_matrix:
        """An elastic foundation on boundary triangles: integral of Na Nb (k_t I + (k_n - k_t) n n') dA, with k in
        N/mm3 (force per area per millimetre of movement)."""
        nodes, N, w, nJ = self.surface_quad(tris)
        dA = np.linalg.norm(nJ, axis=2)
        n = nJ / np.maximum(dA, 1e-300)[:, :, None]
        D = float(k_tangent) * np.eye(3)[None, None] + (float(k_normal) - float(k_tangent)) * np.einsum("nqi,nqj->nqij", n, n)
        Ke = np.einsum("aq,bq,q,nq,nqij->naibj", N, N, w, dA, D)              # (n, 6, 3, 6, 3)
        dof = (3 * nodes[:, :, None] + np.arange(3)).reshape(len(nodes), 18)
        I = np.repeat(dof, 18, axis=1).ravel()
        J = np.tile(dof, (1, 18)).ravel()
        A = sp_.coo_matrix((Ke.reshape(-1), (I, J)), shape=(self.ndof, self.ndof)).tocsr()
        A.sum_duplicates()
        return A

    def node_normals(self, tris: np.ndarray):
        """Nodes of the triangles and the outward unit normal of the surface at each (mean over the triangles)."""
        nodes, _, _, nJ = self.surface_quad(tris, at_nodes=True)
        uniq, inv = np.unique(nodes.ravel(), return_inverse=True)
        acc = np.zeros((len(uniq), 3))
        np.add.at(acc, inv, nJ.reshape(-1, 3))
        acc /= np.maximum(np.linalg.norm(acc, axis=1), 1e-300)[:, None]
        return uniq, acc

    def body(self, rho: np.ndarray, g) -> np.ndarray:
        """Nodal forces of an acceleration field g (mm/s2) on the mass (density per element, tonne/mm3)."""
        from skfem import Basis, ElementTetP2
        b = Basis(self.sk, ElementTetP2(), intorder=5 if self.curved else 2)
        Nq = np.stack([np.asarray(b.basis[a][0].value) for a in range(10)])
        fe = np.einsum("aeq,eq->ea", Nq, np.asarray(b.dx) * rho[:, None])
        fs = np.zeros(self.N)
        np.add.at(fs, self.edofs.T, fe)
        return (fs[:, None] * np.asarray(g, float)[None, :]).ravel()

    def rigid_modes(self) -> np.ndarray:
        B = np.zeros((self.ndof, 6))
        x = self.X - self.X.mean(axis=0)
        for i in range(3):
            B[i::3, i] = 1.0
        B[0::3, 3], B[1::3, 3] = -x[:, 1], x[:, 0]
        B[1::3, 4], B[2::3, 4] = -x[:, 2], x[:, 1]
        B[0::3, 5], B[2::3, 5] = x[:, 2], -x[:, 0]
        return B

    # ---- stress ----------------------------------------------------------------------------------------------------
    def stress(self, u: np.ndarray, lam: np.ndarray, mu: np.ndarray, dom: np.ndarray | None = None,
               thermal: np.ndarray | None = None, aniso: tuple | None = None) -> dict:
        """Stress from a displacement field.

        "element": (nel, 10, 6) the stress of each element at its own 10 nodes (linear inside an element);
        "nodal": (N, 6) the smoothed stress: the volume-weighted mean over the elements at each node, taken within one
        solid when several are glued (stress jumps where the material changes), then the solid with the highest von
        Mises stress at a shared node; "eta": (nel,) each element's error indicator in the energy norm (the difference
        between its own stress and the smoothed one; Zienkiewicz and Zhu 1987).
        thermal: (nel, 10) the stress a held-back temperature change takes off each normal component, (3 lam + 2 mu)
        alpha dT at each element's nodes (stress = D (strain - thermal strain)).
        aniso: (C, S, mat) for a general material: elasticity and compliance tensors per material and each element's
        material; lam and mu are then not used."""
        ue = u.reshape(-1, 3)[self.edofs.T]
        H = np.einsum("ajen,eai->enij", self.dNn, ue, optimize=True)           # (nel, 10 nodes, 3, 3)
        e = 0.5 * (H + np.swapaxes(H, 2, 3))
        tr = np.einsum("enii->en", e)
        if aniso is None:
            s = lam[:, None, None, None] * tr[..., None, None] * np.eye(3) + 2 * mu[:, None, None, None] * e
        else:
            s = np.empty_like(e)
            for k in np.unique(aniso[2]):
                sel = aniso[2] == k
                s[sel] = np.einsum("ijkl,enkl->enij", aniso[0][int(k)], e[sel], optimize=True)
        se = np.stack([s[..., 0, 0], s[..., 1, 1], s[..., 2, 2], s[..., 0, 1], s[..., 1, 2], s[..., 0, 2]], axis=-1)
        if thermal is not None:
            se[..., :3] -= thermal[..., None]
        d = self.edofs.T
        doms = [None] if dom is None or dom.max() == dom.min() else list(np.unique(dom))
        nodal = np.zeros((self.N, 6))
        best = np.full(self.N, -1.0)
        sm_e = np.zeros_like(se)                                  # the smoothed stress back at each element's nodes
        for k in doms:
            sel = slice(None) if k is None else (dom == k)
            w = np.zeros(self.N)
            acc = np.zeros((self.N, 6))
            vw = self.vol[sel]
            np.add.at(w, d[sel], vw[:, None])
            np.add.at(acc, d[sel], se[sel] * vw[:, None, None])
            has = w > 0
            acc[has] /= w[has, None]
            sm_e[sel] = acc[d[sel]]
            vm = von_mises(acc)
            take = has & (vm > best)
            nodal[take], best[take] = acc[take], vm[take]
        ds = sm_e - se
        if aniso is not None:                                     # complementary energy with the compliance tensor
            dm = _mat3(ds)
            dens = np.empty(ds.shape[:2])
            for k in np.unique(aniso[2]):
                sel = aniso[2] == k
                dens[sel] = np.einsum("enij,ijkl,enkl->en", dm[sel], aniso[1][int(k)], dm[sel], optimize=True)
            eta2 = self.vol * np.maximum(dens, 0).mean(axis=1)
            return {"element": se, "nodal": nodal, "eta": np.sqrt(eta2)}
        E = mu * (3 * lam + 2 * mu) / (lam + mu)
        nu = lam / (2 * (lam + mu))
        trd = ds[..., 0] + ds[..., 1] + ds[..., 2]
        # complementary energy density of the stress difference: (1+nu)/E s:s - nu/E tr(s)^2
        ss = (ds[..., :3] ** 2).sum(-1) + 2 * (ds[..., 3:] ** 2).sum(-1)
        dens = ((1 + nu) / E)[:, None] * ss - (nu / E)[:, None] * trd ** 2
        eta2 = self.vol * np.maximum(dens, 0).mean(axis=1)
        return {"element": se, "nodal": nodal, "eta": np.sqrt(eta2)}


class Constraints:
    """Supports as directions that may not move at a node. A node with three independent directions is fixed; with
    one it slides in the plane across that direction (a roller, a symmetry plane); with two it moves along a line."""

    def __init__(self, space: Space):
        self.sp = space
        self.dirs: dict[int, list] = {}
        self.vals: dict[int, list] = {}          # the displacement along each direction (0: held)
        self.g = np.zeros(0)                     # after build(): the value of every held local unknown

    def fix(self, nodes) -> None:
        for n in np.unique(nodes):
            self.dirs[int(n)] = [np.array([1.0, 0, 0]), np.array([0, 1.0, 0]), np.array([0, 0, 1.0])]
            self.vals[int(n)] = [0.0, 0.0, 0.0]

    def hold(self, nodes, directions, values=None) -> None:
        """No displacement along directions[i] (unit vector, or one for all) at nodes[i]; with values, a displacement
        of values[i] millimetres along it (a prescribed displacement)."""
        directions = np.broadcast_to(np.asarray(directions, float), (len(nodes), 3))
        values = np.broadcast_to(np.asarray(0.0 if values is None else values, float), (len(nodes),))
        for n, v, g in zip(nodes, directions, values):
            self.dirs.setdefault(int(n), []).append(np.asarray(v, float))
            self.vals.setdefault(int(n), [0.0] * (len(self.dirs[int(n)]) - 1)).append(float(g))

    @property
    def prescribed(self) -> bool:
        return any(abs(g) > 0 for vs in self.vals.values() for g in vs)

    def build(self):
        """(Q, fixed): u = Q u_local, and the local unknowns that are held. self.g: their values (zero unless a
        displacement is prescribed), in the order of `fixed`."""
        idx, blocks, fixed, gval = [], [], [], {}
        for n, vs in self.dirs.items():
            basis, gb = [], []
            gs = self.vals.get(n) or [0.0] * len(vs)
            for v, g in zip(vs, gs):
                v = v / np.linalg.norm(v)
                w = v - sum((v @ b) * b for b in basis) if basis else v.copy()
                nw = np.linalg.norm(w)
                if nw > 0.17 and len(basis) < 3:                    # more than 10 degrees from the directions so far
                    # u.v = g and u.b = g_b for the earlier ones: u.w = g - sum (v.b) g_b
                    gb.append((g - sum((v @ b) * x for b, x in zip(basis, gb))) / nw)
                    basis.append(w / nw)
            r = len(basis)
            if r == 0:
                continue
            if r == 3:
                M = np.array(basis)                                 # u = M^-1 [g_b]: the node's whole displacement
                u = np.linalg.solve(M, np.array(gb))
                for k in range(3):
                    gval[3 * n + k] = float(u[k])
                fixed.extend((3 * n, 3 * n + 1, 3 * n + 2))
                continue
            for k in range(r):
                gval[3 * n + k] = float(gb[k])
            if r == 1:
                t = np.eye(3)[int(np.argmin(np.abs(basis[0])))]
                t = t - (t @ basis[0]) * basis[0]
                basis.append(t / np.linalg.norm(t))
            basis.append(np.cross(basis[0], basis[1]))
            idx.append(n)
            blocks.append(np.column_stack(basis))                   # columns: local axes; the first r are held
            fixed.extend(3 * n + k for k in range(r))
        ndof = self.sp.ndof
        plain = np.ones(ndof, bool)
        nodes = np.array(idx, dtype=np.int64)
        rot = (3 * nodes[:, None] + np.arange(3)).ravel() if len(nodes) else np.zeros(0, np.int64)
        plain[rot] = False
        keep = np.where(plain)[0]
        rows = np.concatenate([keep, np.repeat(rot, 3)])
        cols = np.concatenate([keep, np.tile((3 * nodes[:, None] + np.arange(3)), (1, 3)).ravel() if len(nodes) else rot])
        vals = np.concatenate([np.ones(len(keep)), np.array(blocks, dtype=float).reshape(-1) if blocks else np.zeros(0)])
        Q = sp_.coo_matrix((vals, (rows, cols)), shape=(ndof, ndof)).tocsr()
        fixed = np.array(sorted(set(fixed)), dtype=np.int64)
        self.g = np.array([gval.get(int(k), 0.0) for k in fixed], float)
        return Q, fixed


def _amg(A, B):
    import pyamg
    return pyamg.smoothed_aggregation_solver(A.tocsr(), B=B, strength=("symmetric", {"theta": 0.0}),
                                             smooth=("jacobi", {"omega": 4.0 / 3.0}), max_coarse=400,
                                             improve_candidates=[("block_gauss_seidel", {"sweep": "symmetric", "iterations": 4}), None])


class System:
    """K reduced to the free unknowns of a set of constraints, with a solver kept for repeated right-hand sides."""

    def __init__(self, space: Space, K, con: Constraints, cancelled=None):
        self.sp, self.K = space, K
        self.Q, self.fixed = con.build()
        self.g = con.g if len(con.g) == len(self.fixed) else np.zeros(len(self.fixed))
        free = np.ones(space.ndof, bool)
        free[self.fixed] = False
        self.free = np.where(free)[0]
        self.Kl = (self.Q.T @ K @ self.Q).tocsr()
        self.A = self.Kl[self.free][:, self.free].tocsr()
        self.A = ((self.A + self.A.T) * 0.5).tocsr()
        self.cancelled = cancelled
        self.iterations = 0
        self.method = ""
        self._lu = self._ml = None

    @property
    def n(self) -> int:
        return len(self.free)

    def reduce(self, M):
        return ((self.Q.T @ M @ self.Q).tocsr()[self.free][:, self.free]).tocsr()

    def expand(self, x: np.ndarray) -> np.ndarray:
        ul = np.zeros(self.sp.ndof)
        ul[self.free] = x
        return self.Q @ ul

    def restrict(self, v: np.ndarray) -> np.ndarray:
        return (self.Q.T @ v)[self.free]

    def prepare(self, shift=None, direct: bool | None = None):
        """Factor (direct) or build the multigrid hierarchy for A, or for A + shift."""
        A = self.A if shift is None else (self.A + shift).tocsr()
        if direct is None:
            direct = self.n <= DIRECT_BELOW
        self._lu = self._ml = None
        if direct:
            # symmetric positive definite: minimum degree on A + A', no pivoting
            self._lu = spla.splu(A.tocsc(), permc_spec="MMD_AT_PLUS_A", diag_pivot_thresh=0.0,
                                 options={"SymmetricMode": True})
            self.method = "sparse direct (SuperLU)"
        else:
            B = (self.Q.T @ self.sp.rigid_modes())[self.free]
            np.random.seed(0)                            # PyAMG estimates spectral radii from random vectors
            self._ml, self._A = _amg(A, B), A
            self.method = "conjugate gradients, smoothed-aggregation multigrid (PyAMG)"
        return self

    def solve(self, b: np.ndarray, tol: float = SOLVE_TOL) -> np.ndarray:
        if self._lu is None and self._ml is None:
            self.prepare()
        if self._lu is not None:
            return self._lu.solve(b)
        nb = np.linalg.norm(b)
        if nb == 0:
            return np.zeros_like(b)
        its = [0]

        def cb(_x):
            its[0] += 1
            if self.cancelled is not None and its[0] % 20 == 0 and self.cancelled():
                raise SolveError("cancelled")
        x, info = spla.cg(self._A, b, rtol=tol, atol=0.0, maxiter=4000, M=self._ml.aspreconditioner(cycle="V"), callback=cb)
        self.iterations += its[0]
        res = np.linalg.norm(self._A @ x - b) / nb
        if info != 0 or not np.isfinite(res) or res > 100 * tol:
            raise SolveError(f"The equation solver did not converge (relative residual {res:.2e} after {its[0]} "
                             "iterations). The part may not be held: check that the supports stop it from moving "
                             "and turning in every direction.")
        return x


def solve_static(system: System, f: np.ndarray, K_solid=None) -> dict:
    """Displacement for the load vector f, with the reactions at the supports and the balance of forces. A prescribed
    displacement (system.g) is applied by lifting: u = u0 + Q x with u0 carrying the held values. K_solid: the
    stiffness of the part alone when system.K also holds elastic supports (springs), so that the springs' forces count
    as reactions in the balance."""
    if system.n == 0:
        raise SolveError("Every node is fixed: nothing can move.")
    u0 = None
    if np.any(system.g):
        ul = np.zeros(system.sp.ndof)
        ul[system.fixed] = system.g
        u0 = system.Q @ ul
    b = system.restrict(f if u0 is None else f - system.K @ u0)
    x = system.solve(b)
    u = system.expand(x) + (0.0 if u0 is None else u0)
    r = (system.K if K_solid is None else K_solid) @ u - f       # reaction forces: zero at free unknowns
    R = r.reshape(-1, 3).sum(axis=0)
    F = f.reshape(-1, 3).sum(axis=0)
    X = system.sp.X
    Mr = np.cross(X, r.reshape(-1, 3)).sum(axis=0)
    Mf = np.cross(X, f.reshape(-1, 3)).sum(axis=0)
    scale = max(np.abs(f).sum() if np.any(f) else 0.5 * np.abs(r).sum(), 1e-300)   # loads, or (a displacement only) reactions
    L = max(np.ptp(X, axis=0).max(), 1e-300)
    return {"u": u, "reaction": R, "applied": F, "energy": 0.5 * float(u @ (system.K @ u)),
            "force_residual": float(np.linalg.norm(R + F) / scale),
            "moment_residual": float(np.linalg.norm(Mr + Mf) / (scale * L)),
            "free_residual": float(np.linalg.norm((system.Q.T @ r)[system.free]) / scale)}


def solve_modal(system: System, M, k: int, free_body: bool, w_ref: float) -> dict:
    """The lowest k natural frequencies (Hz) and mode shapes. free_body: nothing holds the part, so its six rigid-body
    modes (0 Hz) are computed and left out. w_ref: a circular frequency of the order of the first mode (the shift)."""
    Mr = system.reduce(M)
    Mr = ((Mr + Mr.T) * 0.5).tocsr()
    n = system.n
    want = k + (6 if free_body else 0)
    if n <= want + 2:
        raise SolveError("The mesh has too few unknowns for the modes asked for.")
    A = system.A
    sigma = -w_ref ** 2                                  # K - sigma M is positive definite, also for a free body
    direct = n <= DIRECT_EIG_BELOW
    system.prepare(shift=-sigma * Mr, direct=direct)
    op = spla.LinearOperator((n, n), matvec=lambda b: system.solve(np.asarray(b).ravel(), tol=1e-11), dtype=float)
    # a wide Krylov space: the six rigid-body modes of a free body are one eigenvalue six times over
    w, V = spla.eigsh(A, k=want, M=Mr, sigma=sigma, which="LM", OPinv=op, tol=1e-10 if direct else 1e-8,
                      ncv=min(n - 1, max(4 * want, 48)), v0=np.ones(n))
    method = "shift-invert Lanczos (ARPACK), " + system.method
    order = np.argsort(w)
    w, V = w[order], V[:, order]
    if free_body:
        if not abs(w[5]) < 1e-2 * abs(w[6]):               # six zeros (to rounding), then the first elastic mode
            raise SolveError("A free body has six rigid-body modes at 0 Hz; the solver did not separate them from "
                             "the elastic modes.")
        w, V = w[6:], V[:, 6:]
    w, V = w[:k], V[:, :k]
    f = np.sqrt(np.maximum(w, 0)) / (2 * np.pi)
    return {"hz": f, "modes": np.stack([system.expand(V[:, i]) for i in range(V.shape[1])], axis=0), "method": method}


def solve_buckling(system: System, Kg, k: int = 3) -> dict:
    """Load factors at which the part buckles under the solved load case: K x = factor (-Kg) x, lowest positive."""
    G = -system.reduce(Kg)
    G = ((G + G.T) * 0.5).tocsr()
    n = system.n
    if system._lu is None:
        system.prepare(direct=n <= DIRECT_EIG_BELOW)
    op = spla.LinearOperator((n, n), matvec=lambda b: system.solve(np.asarray(b).ravel(), tol=1e-11), dtype=float)
    kk = min(max(k + 2, 4), n - 2)
    mu, V = spla.eigsh(G, k=kk, M=system.A, Minv=op, which="LA", tol=1e-8)       # G x = mu K x, mu = 1/factor
    order = np.argsort(-mu)
    mu, V = mu[order], V[:, order]
    pos = mu > 1e-12 * max(abs(mu).max(), 1e-300)
    if not pos.any():
        return {"factors": np.array([]), "modes": np.zeros((0, system.sp.ndof)), "note": "no compressive mode"}
    mu, V = mu[pos][:k], V[:, pos][:, :k]
    return {"factors": 1.0 / mu, "modes": np.stack([system.expand(V[:, i]) for i in range(V.shape[1])], axis=0)}
