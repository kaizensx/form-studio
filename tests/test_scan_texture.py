"""Displacement textures, process-grade meshes and scan checks (form/texturing.py, form/procmesh.py, form/scan).

Every assertion is against a known answer: a texture's mesh must stay closed and unfolded, a remesh must be sliver-free
and close to its reference, ICP must recover a transform it was given, a fit must find the primitive the points were
drawn from, a deviation map must find the bump that was put in, a flatbed image drawn at a known dpi must measure back.
Tests use their own FORM_DATA, never the owner's data."""
import shutil
import atexit
import importlib.util
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))      # tests/machine.py: how fast this machine is, for the timed tests
TMP = tempfile.mkdtemp(prefix="form-scan-texture-")
atexit.register(shutil.rmtree, TMP, True)
os.environ["FORM_DATA"] = TMP

from form import texturing  # noqa: E402
from form.craft import meshtex  # noqa: E402
from form.scan import align as A, deviation as D, fits as FT  # noqa: E402

HAS_OCP = importlib.util.find_spec("OCP") is not None
HAS_M3 = importlib.util.find_spec("manifold3d") is not None


def box(sx=20.0, sy=14.0, sz=10.0, n=12):
    """A closed box mesh, its faces split into n x n squares (two triangles each), outward."""
    V, F, idx = [], [], {}

    def vid(p):
        k = tuple(np.round(p, 9))
        if k not in idx:
            idx[k] = len(V)
            V.append(p)
        return idx[k]
    half = np.array([sx, sy, sz]) / 2
    for ax in range(3):
        for s in (-1, 1):
            u, w = [a for a in range(3) if a != ax]
            for i in range(n):
                for j in range(n):
                    q = []
                    for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                        p = np.zeros(3)
                        p[ax] = s * half[ax]
                        p[u] = -half[u] + 2 * half[u] * (i + di) / n
                        p[w] = -half[w] + 2 * half[w] * (j + dj) / n
                        q.append(vid(p))
                    a, b, c, d = q
                    tri = [(a, b, c), (a, c, d)]
                    # outward: (u x w) . axis must have the sign s
                    e = np.zeros(3); e[u] = 1
                    f = np.zeros(3); f[w] = 1
                    flip = (np.cross(e, f)[ax] * s) < 0
                    F += [(t[0], t[2], t[1]) if flip else t for t in tri]
    return np.array(V, float), np.array(F, np.int64)


def write(path, V, F):
    meshtex.write_stl(path, V, F)
    return path


class Texture(unittest.TestCase):
    def test_every_kind_stays_closed_and_unfolded(self):
        V, F = box()
        p = write(os.path.join(TMP, "box.stl"), V, F)
        for kind in ("knurl", "hex", "leather", "wood", "carbon", "brick", "voronoi"):
            r = texturing.on_mesh(p, kind, 0.3, 2.0, self_check=True)
            a = r["audit"]
            self.assertTrue(a["closed"] and a["oriented"], f"{kind}: {a['why_not']}")
            self.assertEqual(a["self_intersections"]["pairs"], 0, kind)
            self.assertTrue(a["printable"], kind)
            self.assertGreater(r["triangles_out"], len(F) * 10, f"{kind}: subdivided to the texture's resolution")

    def test_angle_mask_leaves_top_and_bottom_smooth(self):
        V, F = box()
        p = write(os.path.join(TMP, "box2.stl"), V, F)
        out = os.path.join(TMP, "box2-tex.stl")
        texturing.on_mesh(p, "hex", 0.4, 2.0, out=out, skip_up_deg=10, skip_down_deg=10, edge_falloff=1.0)
        from form.meshio import read_stl
        W, G = read_stl(Path(out))
        top = W[np.abs(W[:, 2] - 5.0) < 1e-3]
        mid = (np.abs(top[:, 0]) < 7) & (np.abs(top[:, 1]) < 4)          # away from the falloff at the rim
        self.assertGreater(mid.sum(), 20)
        self.assertTrue(np.allclose(top[mid, 2], 5.0, atol=1e-5), "the top skin is not displaced")
        side = W[(np.abs(W[:, 0] - 10.0) < 0.5) & (np.abs(W[:, 2]) < 2)]
        self.assertGreater(float(np.ptp(side[:, 0])), 0.1, "the sides are")

    def test_pick_textures_only_the_picked_face(self):
        V, F = box()
        p = write(os.path.join(TMP, "box3.stl"), V, F)
        reg = texturing.regions(V, F)
        self.assertEqual(int(reg.max() + 1), 6, "a box is six regions")
        r = texturing.on_mesh(p, "voronoi", 0.3, 2.0, pick_points=[[10, 0, 0]], self_check=False)
        self.assertEqual(len(r["picked_regions"]), 1)
        self.assertTrue(r["audit"]["closed"])

    def test_knurl_closes_round_the_axis(self):
        s = meshtex.MeshTexture("knurl", 0.3, 2.3).validate()
        r = 10.0
        th = np.array([math.pi - 1e-6, -math.pi + 1e-6, 0.0, 1.0])
        P = np.stack([r * np.cos(th), r * np.sin(th), np.full(4, 3.1)], 1)
        N = P / np.linalg.norm(P, axis=1, keepdims=True)
        h = meshtex.pattern(s, P, N)
        self.assertAlmostEqual(float(h[0]), float(h[1]), places=4)

    def test_self_intersection_is_found_and_neighbours_are_not(self):
        V = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 0], [0.5, 0.5, -1], [0.5, 0.5, 1], [1.5, 1.5, 0.0]], float)
        F = np.array([[0, 1, 2], [3, 4, 5]])
        self.assertEqual(texturing.self_intersections(V, F)["pairs"], 1)
        V2, F2 = box(n=4)
        self.assertEqual(texturing.self_intersections(V2, F2)["pairs"], 0)

    def test_a_texture_that_folds_is_not_printable(self):
        V, F = box(2.5, 2.5, 2.5, n=8)                   # a 2.5 mm box pressed in up to 1.9 mm: opposite faces cross
        s = texturing.spec("noise", -1.9, 1.2, edge_falloff=0.0)
        W, G, _t, _i = meshtex.apply(V, F, ["box"] * len(F), [s], unfold=False)
        self.assertFalse(texturing.audit(W, G)["printable"])

    def test_a_folding_texture_is_unfolded_where_it_crosses(self):
        # the same texture through on_mesh: the displacement is damped where the surface crosses itself, until it
        # does not, and the result says where (t11f: a hex on a keycap's dished top left one crossing pair)
        V, F = box(2.5, 2.5, 2.5, n=8)
        p = write(os.path.join(TMP, "small2.stl"), V, F)
        r = texturing.on_mesh(p, "noise", -1.9, 1.2, edge_falloff=0.0)
        a = r["audit"]
        self.assertTrue(a["printable"], a["why_not"])
        self.assertEqual(a["self_intersections"]["pairs"], 0)
        self.assertTrue(a["self_intersections"]["complete"])
        self.assertGreater(r["unfolded"][0]["places"], 0)

    def test_crossing_test_matches_brute_force(self):
        from form import meshcross
        rng = np.random.default_rng(3)
        n = 300
        c = rng.random((n, 3)) * 10
        size = rng.choice([0.2, 0.6, 3.0], size=n)[:, None, None]       # mixed sizes: several grid levels
        V = (c[:, None, :] + rng.normal(0, 1, (n, 3, 3)) * size).reshape(-1, 3)
        F = np.arange(n * 3).reshape(-1, 3)
        got = {tuple(map(int, p)) for p in meshcross.crossing(V, F)["pairs"]}
        A_, B_, C_ = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        want = set()
        for a in range(n):
            o = np.arange(a + 1, n)
            h = np.zeros(len(o), bool)
            for u, w in ((0, 1), (1, 2), (2, 0)):
                h |= meshcross._seg_tri(np.repeat(V[F[[a], u]], len(o), 0), np.repeat(V[F[[a], w]], len(o), 0),
                                        A_[o], B_[o], C_[o])
                h |= meshcross._seg_tri(V[F[o, u]], V[F[o, w]], np.repeat(A_[[a]], len(o), 0),
                                        np.repeat(B_[[a]], len(o), 0), np.repeat(C_[[a]], len(o), 0))
            want |= {(a, int(b)) for b in o[h]}
        self.assertGreater(len(want), 50)
        self.assertEqual(got, want)

    def test_long_sliver_mesh_audits_quickly(self):
        # a CAD-like tessellation: fans of long slivers (the phone stand of t11g: the old centroid-sphere broad
        # phase made hundreds of millions of pairs of them and never answered)
        import time
        k = 400
        th = np.linspace(0, 2 * np.pi, k, endpoint=False)
        ring = np.stack([60 * np.cos(th), 60 * np.sin(th)], 1)
        V = np.vstack([[0, 0, 0], [0, 0, 8], np.c_[ring, np.zeros(k)], np.c_[ring, np.full(k, 8.0)]])
        F = []
        for i in range(k):
            j = (i + 1) % k
            F += [(0, 2 + j, 2 + i), (1, 2 + k + i, 2 + k + j), (2 + i, 2 + j, 2 + k + j), (2 + i, 2 + k + j, 2 + k + i)]
        F = np.array(F)
        t = time.monotonic()
        a = texturing.audit(V.astype(float), F)
        self.assertTrue(a["closed"] and a["oriented"], a["why_not"])
        self.assertEqual(a["self_intersections"]["pairs"], 0)
        self.assertLess(time.monotonic() - t, 20)
        p = write(os.path.join(TMP, "disc.stl"), V.astype(float), F)
        t = time.monotonic()
        r = texturing.on_mesh(p, "hex", 0.3, 3.0, pick_points=[[10, 10, 8]])
        self.assertTrue(r["audit"]["printable"], r["audit"]["why_not"])
        # about 27 s on the reference machine (1.17 million triangles checked twice for crossings); the limit is
        # per machine (tests/machine.py), as a CI runner is two to four times slower at the same code
        import machine
        took, k = time.monotonic() - t, machine.speed()
        self.assertLess(took, 60 * k, f"{took:.0f} s at machine speed {k:.2f}")

    def test_too_fine_a_texture_is_refused_with_the_scale_that_fits(self):
        V, F = box(200, 200, 200, n=2)
        p = write(os.path.join(TMP, "huge.stl"), V, F)
        with self.assertRaises(texturing.TextureError) as e:
            texturing.on_mesh(p, "hex", 0.3, 0.5)
        self.assertIn("scale=", e.exception.hint)
        self.assertIn("limit", str(e.exception))

    def test_progress_is_reported(self):
        V, F = box(n=4)
        p = write(os.path.join(TMP, "prog.stl"), V, F)
        seen = []
        texturing.on_mesh(p, "hex", 0.3, 2.0, progress=lambda f, t: seen.append((f, t)))
        self.assertGreater(len(seen), 3)
        self.assertTrue(all(0 <= f <= 1 for f, _t in seen))
        self.assertTrue(any("self-intersection" in t for _f, t in seen))

    def test_region_cuts_long_triangles(self):
        # a box whose faces are two triangles each: a band in the middle of a side must be textured, the rest of
        # that side must not (t11b: the region and exclude masks were tested on the long CAD triangles' centres
        # before subdividing, so a grip band took the whole face or nothing)
        V, F = box(n=1)
        s = texturing.spec("ribs", 0.4, 1.0, region=[[-4, -8, -6], [4, 8, 6]], edge_falloff=0.3)
        W, G, _t, _i = meshtex.apply(V, F, ["box"] * len(F), [s])
        side = (np.abs(np.abs(W[:, 1]) - 7.0) < 0.5) & (np.abs(W[:, 2]) < 4.0)   # the y = +-7 faces, off the rims
        band = side & (np.abs(W[:, 0]) < 3.5)
        out = side & (np.abs(W[:, 0]) > 4.5)
        self.assertGreater(float(np.ptp(W[band, 1])), 0.2, "the band is textured")
        self.assertLess(float(np.abs(np.abs(W[out, 1]) - 7.0).max()), 1e-9, "outside the band stays smooth")

    def test_export_check_and_texture_audit_agree(self):
        # t11c: the texture audit said a 647,874-triangle textured STL was closed and the pipeline's "Export mesh is
        # closed" failed it (on "unexpected_dimensions": the texture makes the STL larger than the CAD solid). One
        # definition now: form/mesh_audit.CLOSED_FAILURES, read by the check and computed by the audit.
        from form import checks as checks_mod, mesh_audit
        V, F = box(n=6)
        s = texturing.spec("knurl", 0.4, 1.5, edge_falloff=0.5)
        W, G, _t, _i = meshtex.apply(V, F, ["box"] * len(F), [s])
        p = write(os.path.join(TMP, "agree.stl"), W, G)
        tris, _fmt, _sha = mesh_audit.read_stl(Path(p))
        a = mesh_audit.audit(tris, bed=(300, 300, 300), margin=2.0, expected_size=[20, 14, 10],
                             dimension_tolerance=0.05)
        self.assertIn("unexpected_dimensions", a["failures"], "the texture makes it larger, on purpose")
        mine = texturing.audit(*texturing.read_mesh(p)[:2], self_check=False)
        self.assertTrue(mine["closed"] and mine["oriented"])
        self.assertEqual(mesh_audit.closed_failures(a), mine["export_check"]["failures"])
        a["volume_mm3"], a["textured"] = 2900.0, True
        an = {"brep": {"valid": True, "solids": 1, "volume_mm3": 2800.0}, "interface_audit": [], "mesh": a,
              "thin": {"t": 2.0}, "thickness_samples": 100,
              "orientation_table": [{"id": "as_modelled", "footprint_mm": [20, 14], "height_mm": 10, "steep_mm2": 0,
                                     "ceiling_mm2": 0, "contact_mm2": 280}]}
        rec = type("R", (), {"fit": None, "features": [], "mesh": False})()
        items = checks_mod.build(rec, {"bbox": [[0, 0, 0], [20, 14, 10]], "derived": []}, an,
                                 {"orientation": "as_modelled", "purpose": "model", "process": ""}, None)
        self.assertEqual(next(c for c in items if c["id"] == "mesh")["status"], "PASS")
        # an STL the wrong size is still caught, by the conversion check, where it belongs
        self.assertEqual(next(c for c in items if c["id"] == "conversion")["status"], "FAIL")
        # an open mesh fails "closed" in both
        tris2, _f, _s = mesh_audit.read_stl(Path(write(os.path.join(TMP, "open.stl"), W, G[:-3])))
        a2 = mesh_audit.audit(tris2, bed=(300, 300, 300), margin=2.0)
        mine2 = texturing.audit(*texturing.read_mesh(os.path.join(TMP, "open.stl"))[:2], self_check=False)
        self.assertIn("open_boundary", mesh_audit.closed_failures(a2))
        self.assertEqual(mesh_audit.closed_failures(a2), mine2["export_check"]["failures"])
        self.assertFalse(mine2["closed"])

    def test_3mf_is_written(self):
        V, F = box(n=3)
        out = os.path.join(TMP, "b.3mf")
        texturing.write_3mf(out, V, F)
        from form.recon import mesh as M
        T, _ = M.read_triangles(Path(out))
        self.assertEqual(len(T), len(F))


@unittest.skipUnless(HAS_OCP, "needs the kernel")
class ProcessMesh(unittest.TestCase):
    def test_fillet_block_with_a_hole(self):
        from build123d import Axis, Box, Cylinder, Pos, fillet
        from form import procmesh
        b = fillet((Box(40, 30, 20) - Pos(5, 0, 0) * Cylinder(6, 40)).edges().filter_by(Axis.Z), 3)
        V, F, face, info = procmesh.brep_triangles(b, 0.005, 0.15)
        W, G, fc, rep = procmesh.remesh(V, F, face, 2.0, 0.02)
        q = rep["quality"]
        self.assertTrue(rep["watertight"] and rep["oriented"])
        self.assertEqual(rep["shells"], 1)
        # The kernel triangulates this block differently on each system and CPU (same vertices, other triangles:
        # OCCT's BRepMesh), and the remesh starts from that. Its worst triangle sits on a fillet's tangent line.
        # Measured worst angle / aspect (before the change below): macOS arm64 11.4 / 7.8 every run; Linux arm64
        # 9.2 / 9.0 every run; Linux x86_64 runners 9.3 and 7.7 (two runs, two CPUs). The remesh sizes each point by
        # the reference triangle it is closest to; on an edge two triangles share, form/recon/distance.py now gives
        # the lower-numbered one (before, rounding chose, and differently in its Rust and numpy searches): macOS arm64
        # 7.6 / 8.7 every run, the same with and without the Rust search (the remesh is that sensitive: the
        # higher-numbered one gives 1.2 degrees). The Mac keeps bounds just past that; elsewhere the worst triangle
        # stays over 6 degrees (under the lowest measured, over the 5 degrees that make a sliver) and aspect
        # under 12. No slivers and the 1 % worst over 18 degrees (measured 19 to 21) hold everywhere.
        mac = sys.platform == "darwin"
        said = f"{q['min_angle_deg']} deg, aspect {q['aspect_max']}, 1 % worst {q['min_angle_p1_deg']} deg"
        self.assertGreater(q["min_angle_deg"], 7.0 if mac else 6.0, said)
        self.assertGreater(q["min_angle_p1_deg"], 17.0, said)  # Linux 17.4 since closest-triangle ties are deterministic (1.3)
        self.assertEqual(q["slivers"], 0, said)
        self.assertLess(q["aspect_max"], 9.5 if mac else 12.0, said)
        self.assertGreater(rep["base_quality"]["sliver_share"], 0.5, "the kernel's own tessellation is the sliver one")
        self.assertLess(rep["deviation"]["max_mm"], 2 * 0.02)
        self.assertGreater(rep["edge_vs_target"]["within_0.5_to_1.5"], 0.9)
        self.assertTrue(np.allclose(W.min(0), V.min(0), atol=1e-6) and np.allclose(W.max(0), V.max(0), atol=1e-6),
                        "corners kept: the box is the same box")
        self.assertEqual(len(np.unique(fc)), info["faces"], "every B-rep face still has its triangles")


class Fits(unittest.TestCase):
    rng = np.random.default_rng(7)

    def test_plane(self):
        n = np.array([0.2, -0.3, 1.0]); n /= np.linalg.norm(n)
        e1, e2 = FT._frame(n)
        uv = self.rng.uniform(-20, 20, (2000, 2))
        P = np.array([1, 2, 3]) + uv[:, :1] * e1 + uv[:, 1:] * e2 + self.rng.normal(0, 0.02, (2000, 1)) * n
        f = FT.fit("plane", P)
        self.assertLess(math.degrees(math.acos(abs(float(f["normal"] @ n)))), 0.01)
        self.assertAlmostEqual(f["stats"]["rms_mm"], 0.02, delta=0.003)

    def test_sphere_and_cylinder(self):
        P = self.rng.normal(size=(3000, 3))
        P = P / np.linalg.norm(P, axis=1, keepdims=True) * 12.5 + [1, 2, 3] + self.rng.normal(0, 0.01, (3000, 3))
        f = FT.fit("sphere", P)
        self.assertTrue(np.allclose(f["center"], [1, 2, 3], atol=2e-3))
        self.assertAlmostEqual(f["radius"], 12.5, delta=2e-3)
        th = self.rng.uniform(0, 2 * np.pi, 4000)
        z = self.rng.uniform(-10, 10, 4000)
        ax = np.array([1, 1, 0.2]) / np.linalg.norm([1, 1, 0.2])
        e1, e2 = FT._frame(ax)
        C = np.array([4, -3, 2]) + np.outer(z, ax) + 6 * (np.outer(np.cos(th), e1) + np.outer(np.sin(th), e2))
        f = FT.fit("cylinder", C + self.rng.normal(0, 0.01, C.shape))
        self.assertAlmostEqual(f["radius"], 6.0, delta=2e-3)
        self.assertLess(math.degrees(math.acos(min(1.0, abs(float(f["axis"] @ ax))))), 0.05)

    def test_outliers_are_dropped(self):
        P = self.rng.normal(size=(2000, 3))
        P = P / np.linalg.norm(P, axis=1, keepdims=True) * 5
        P[:40] *= 1.3                                    # overspray
        f = FT.fit("sphere", P)
        self.assertGreaterEqual(f["stats"]["outliers_dropped"], 35)
        self.assertAlmostEqual(f["radius"], 5.0, delta=1e-3)

    def test_ball_bar_distance_and_its_uncertainty(self):
        acc = {"mm": 0.0, "given": True}
        def ball(c):
            P = self.rng.normal(size=(1500, 3))
            return FT.fit("sphere", P / np.linalg.norm(P, axis=1, keepdims=True) * 10 + c + self.rng.normal(0, 0.01, (1500, 3)))
        a, b = ball(np.zeros(3)), ball(np.array([148.64, 0, 0]))
        m = FT.measure(a, b, "distance", acc)
        self.assertAlmostEqual(m["value_mm"], 148.64, delta=3 * m["u_mm"] + 1e-4)
        # analytic: a sphere fit's centre has a standard error of about sigma sqrt(3 / n) per axis, so two of them
        # along the bar give sigma sqrt(6 / n)
        self.assertAlmostEqual(m["u_fit_mm"], 0.01 * math.sqrt(6 / 1500), delta=0.00025)
        acc2 = {"mm": 0.05, "given": False}
        self.assertGreater(FT.measure(a, b, "distance", acc2)["u_mm"], 0.049)


class Alignment(unittest.TestCase):
    def test_icp_recovers_a_known_transform(self):
        V, F = box(30, 20, 12, n=16)
        # break the box's symmetry: lift one corner region
        bump = (V[:, 0] > 8) & (V[:, 1] > 4) & (V[:, 2] > 5.9)
        V[bump, 2] += 3.0
        R = A._rot(np.array([0.4, -0.25, 1.1]))
        t = np.array([15.0, -4.0, 22.0])
        rng = np.random.default_rng(2)
        S = (V + rng.normal(0, 0.01, V.shape)) @ R.T + t
        al = A.align(S, F, V, F)
        Ri, ti = R.T, -R.T @ t
        err = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(al["R"] @ Ri.T) - 1) / 2))))
        self.assertLess(err, 0.02)
        self.assertLess(float(np.linalg.norm(al["t"] - ti)), 0.01)
        self.assertNotIn("ambiguous", al["icp"])

    def test_a_symmetric_part_is_said_to_be_ambiguous(self):
        V, F = box(30, 20, 12, n=10)
        al = A.align(V @ A._rot(np.array([0, 0, 0.3])).T, F, V, F)
        self.assertIn("ambiguous", al["icp"])


class Deviation(unittest.TestCase):
    def test_signs_and_a_bump(self):
        V, F = box(30, 20, 12, n=20)
        S = V.copy()
        near = np.linalg.norm(S - [0, 0, 6], axis=1) < 4
        S[near, 2] += 0.3
        d, _q, _t = D.signed(S, V, F)
        self.assertAlmostEqual(float(d[near].max()), 0.3, delta=1e-6)
        reg = D.regions(S, F, d, 0.1)
        self.assertEqual(reg[0]["kind"], "extra material")
        self.assertAlmostEqual(reg[0]["peak_mm"], 0.3, delta=1e-4)
        small = V * 0.99
        ds, _q, _t = D.signed(small, V, F)
        self.assertTrue((ds < 1e-9).all(), "a scan inside the design reads negative everywhere, corners included")

    def test_thickness_of_a_plate(self):
        V, F = box(40, 40, 3, n=16)
        th = D.thickness(V, F)
        self.assertAlmostEqual(th["median_mm"], 3.0, delta=0.01)


class Flatbed(unittest.TestCase):
    def test_a_drawn_scan_measures_back(self):
        from PIL import Image, ImageDraw
        from form.scan.flatbed import measure
        dpi = 600
        px = dpi / 25.4
        W, H = int(80 * px), int(50 * px)
        im = Image.new("RGB", (W, H), "white")
        g = ImageDraw.Draw(im)
        x0, y0 = 10 * px, 10 * px
        g.rectangle([x0, y0, x0 + 50 * px, y0 + 30 * px], fill="black")
        for cx in (20, 45):                              # two Ø8 holes 25 mm apart
            c = (x0 + cx * px, y0 + 15 * px)
            g.ellipse([c[0] - 4 * px, c[1] - 4 * px, c[0] + 4 * px, c[1] + 4 * px], fill="white")
        f = os.path.join(TMP, "flat.png")
        im.save(f, dpi=(dpi, dpi))
        r = measure(f)
        self.assertFalse(r["calibrated"])
        self.assertIn("UNCALIBRATED", r["status"])
        self.assertAlmostEqual(r["size_mm"][0], 50.0, delta=0.15)
        self.assertEqual(len(r["circles"]), 2)
        for c in r["circles"]:
            self.assertAlmostEqual(c["diameter_mm"], 8.0, delta=0.1)
        d = r["distances"][0]
        self.assertAlmostEqual(d["value_mm"], 25.0, delta=max(0.05, d["uncertainty_mm_k2"]))


@unittest.skipUnless(HAS_M3, "needs the simplifier")
class Reduce(unittest.TestCase):
    def test_reduction_holds_its_bound(self):
        from form.scan import clean as C
        V, F = box(30, 20, 10, n=30)
        W, G, rec = C.reduce(V, F, 0.01)
        self.assertTrue(rec["reduced"])
        self.assertLess(len(G), len(F) / 5)
        self.assertLessEqual(rec["deviation"]["max_mm"], 0.01)


@unittest.skipUnless(HAS_OCP, "needs the kernel")
class InADesign(unittest.TestCase):
    SRC = '''
from build123d import Box, Cylinder, Pos
from form.featureprog import FeatureDesign, feature
from form.recipes.base import Param


class Design(FeatureDesign):
    title = "Grip"
    params = [Param("d", "Diameter", 24, 10, 60, 1, "mm", "form", "body")]

    @feature("Body")
    def body(self, v, body):
        return Cylinder(v["d"] / 2, 30) - Pos(6, 0, 10) * Box(4, 4, 12)
'''

    @classmethod
    def setUpClass(cls):
        from form import config
        from form.studio import Studio
        cls.st = Studio(config.load())

    @classmethod
    def tearDownClass(cls):
        cls.st.kernel.stop()

    def test_texture_feature_scan_check_and_bench(self):
        from form import resultview, scan, studies
        st = self.st
        p = st.create_design("Grip", self.SRC, purpose="model")
        self.assertEqual(studies.show(st, p, "texture")["state"], "never")
        r = texturing.on_design(st, p["id"], "knurl", 0.4, 2.0, skip_up_deg=20, skip_down_deg=20, expect_head=p["head"])
        self.assertEqual(r["head"], p["head"] + 1)
        p = st.load(p["id"])
        self.assertIn("def mesh_texture", st.source_text(p))
        self.assertEqual(texturing.current(st, p)["kind"], "knurl")
        self.assertEqual(st.rev(p)["values"]["tex_depth"], 0.4)
        studies.start(st, p["id"], "texture", wait=True)
        e = studies.show(st, st.load(p["id"]), "texture")
        self.assertEqual(e["state"], "current", e.get("why"))
        self.assertIn("printable", e["headline"])
        self.assertEqual(e["chapter"], "design")
        # a scan: the design's surface as a dense process mesh (Mesh quality), turned and moved, with noise and a
        # 0.3 mm bump
        from form import procmesh
        dense = os.path.join(TMP, "grip-dense.stl")
        m = procmesh.mesh_design(st, p["id"], target_mm=0.8, chord_mm=0.02, out=dense)
        self.assertTrue(m["watertight"])
        self.assertEqual(m["quality"]["slivers"], 0)
        TV, TF, _ = scan.load(dense)
        SV = TV.copy()
        bump = np.linalg.norm(SV - [0, 12, 15], axis=1) < 4
        nrm = SV[bump] * [1, 1, 0]
        SV[bump] += 0.3 * nrm / np.linalg.norm(nrm, axis=1, keepdims=True)
        SV = (SV + np.random.default_rng(1).normal(0, 0.01, SV.shape)) @ A._rot(np.array([0.2, 0.4, -0.3])).T + 5
        f = write(os.path.join(TMP, "grip-scan.stl"), SV, TF)
        c = scan.check(st, p["id"], f, tol=0.1)
        self.assertGreater(c["deviation"]["within_tol_share"], 0.95, json.dumps({k: c[k] for k in ("deviation", "alignment", "regions")}, default=str)[:1500])
        self.assertTrue(any(x["kind"] == "extra material" and abs(x["peak_mm"] - 0.3) < 0.05 for x in c["regions"]))
        self.assertFalse(c["uncertainty"]["scan_accuracy"]["given"])
        self.assertIn("ASSUMED", c["evidence"])
        e = studies.show(st, st.load(p["id"]), "scan_check")
        self.assertEqual(e["state"], "current", e.get("why"))
        self.assertEqual(e["chapter"], "check")
        d = resultview.describe(st, st.load(p["id"]), "scan_check")
        self.assertEqual((d["kind"], d["state"]), ("scan", "current"))
        self.assertTrue(Path(d["file"]).is_file())
        # a new revision makes the check stale
        st.commit(st.load(p["id"]), {"d": 26}, "wider", "agent")
        self.assertEqual(studies.show(st, st.load(p["id"]), "scan_check")["state"], "stale")


if __name__ == "__main__":
    unittest.main()
