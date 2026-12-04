"""Synthetic photos of known parts: a build123d part lying flat on a table, a bank card beside it, seen by a pinhole
camera tilted off square, so sizes read off the picture can be checked against the truth.

The scene: the table is z = 0, the part's bottom face on it; the card (ISO/IEC 7810 ID-1, 85.60 x 53.98 x 0.76 mm)
lies on the table at card_at. The camera looks at the part's centre from tilt_deg off the vertical (0 = straight
down), turned yaw_deg about the vertical, with a focal length of f_px pixels (default: a phone's main camera, about
0.8 of the image's long side). Triangles are filled far to near with Lambert shading at 2x and scaled down, so edges
are anti-aliased as in a real photo."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

CARD = (85.60, 53.98, 0.76)
BG = (52, 58, 61)
PART = (225, 80, 45)
CARD_RGB = (238, 236, 230)


def handle(length=200.0, head_d=56.0, shaft_w=24.0, tail_d=30.0, t=12.0, hole_d=8.0, bore_d=20.0):
    """A ratchet-handle-like flat part along +x: a round head with a through bore, a straight shaft, a round tail
    with a hanging hole. Returns (part, truth)."""
    from build123d import Circle, Pos, Rectangle, Sketch, extrude
    hx, tx = head_d / 2, length - tail_d / 2
    sk = Sketch() + [Pos(hx, 0) * Circle(head_d / 2), Pos(tx, 0) * Circle(tail_d / 2),
                     Pos((hx + tx) / 2, 0) * Rectangle(tx - hx, shaft_w)]
    sk -= Pos(hx, 0) * Circle(bore_d / 2)
    sk -= Pos(tx, 0) * Circle(hole_d / 2)
    p = extrude(sk, t)
    return p, {"length": length, "width": head_d, "shaft_w": shaft_w, "t": t, "holes": sorted([bore_d, hole_d]),
               "area": _face_area(sk)}


def bracket(w=120.0, h=60.0, t=8.0, hole_d=10.0, r=10.0):
    """A flat rounded plate with two holes."""
    from build123d import Circle, Pos, RectangleRounded, extrude
    sk = RectangleRounded(w, h, r)
    sk -= Pos(-w / 2 + 20, 0) * Circle(hole_d / 2)
    sk -= Pos(w / 2 - 20, 0) * Circle(hole_d / 2)
    sk = Pos(w / 2, 0) * sk
    return extrude(sk, t), {"length": w, "width": h, "t": t, "holes": [hole_d, hole_d], "area": _face_area(sk)}


def wrench(length=150.0, head_d=36.0, jaw=13.0, shaft_w=16.0, t=6.0):
    """An open-end spanner: a round head with a slot cut in from one side, a straight shaft, a round other end."""
    from build123d import Circle, Pos, Rectangle, Sketch, extrude
    hx = head_d / 2
    sk = Sketch() + [Pos(hx, 0) * Circle(head_d / 2), Pos(length - 10, 0) * Circle(10),
                     Pos((hx + length - 10) / 2, 0) * Rectangle(length - 10 - hx, shaft_w)]
    sk -= Pos(hx - head_d / 2, 0) * Rectangle(head_d * 0.9, jaw)
    return extrude(sk, t), {"length": length, "width": head_d, "t": t, "holes": [], "area": _face_area(sk)}


def _face_area(sk) -> float:
    return float(sum(f.area for f in sk.faces()))


def _tris(shape, tol=0.05, ang=0.25):
    vs, ts = shape.tessellate(tol, ang)
    V = np.array([[v.X, v.Y, v.Z] for v in vs])
    return V, np.array(ts, int)


def _box(x0, y0, z0, sx, sy, sz, rot_deg=0.0):
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    P = np.array([[x, y, z] for z in (0, sz) for y in (0, sy) for x in (0, sx)], float)
    P[:, :2] -= [sx / 2, sy / 2]
    P[:, :2] = P[:, :2] @ np.array([[c, s], [-s, c]])
    P += [x0, y0, z0]
    F = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    T = [(a, b, c_) for a, b, c_, d in F] + [(a, c_, d) for a, b, c_, d in F]
    return P, np.array(T, int)


def camera(target, tilt_deg, yaw_deg, dist):
    t, a = math.radians(tilt_deg), math.radians(yaw_deg)
    C = np.asarray(target, float) + dist * np.array([-math.sin(t) * math.cos(a), -math.sin(t) * math.sin(a), math.cos(t)])
    fwd = (np.asarray(target, float) - C) / dist
    hint = np.array([0.0, 0.0, 1.0]) if abs(fwd[2]) < 0.999 else np.array([math.cos(a), math.sin(a), 0.0])
    right = np.cross(fwd, hint)
    right /= np.linalg.norm(right)
    down = np.cross(fwd, right)
    return C, fwd, right, down


def render(part, path, tilt_deg=45.0, yaw_deg=0.0, card_at=None, card_rot=8.0, size=(1200, 900), f_px=None,
           fill=0.62, ss=2):
    """Write a photo of `part` (and a card at card_at, mm on the table, when given). Returns the camera record."""
    from PIL import Image, ImageDraw
    W, H = size
    f = (f_px or 0.8 * max(W, H)) * ss
    V, T = _tris(part)
    bb = part.bounding_box()
    target = np.array([(bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2, 0.0])
    if card_at is not None:
        target = (target + np.array([card_at[0], card_at[1], 0.0])) / 2
    span = max(bb.size.X, bb.size.Y, 1.0) + (90.0 if card_at is not None else 0.0)
    dist = 0.8 * max(W, H) * span / (fill * min(W, H))
    parts = [(V, T, PART)]
    if card_at is not None:
        cv, ct = _box(card_at[0], card_at[1], 0.0, *CARD, rot_deg=card_rot)
        parts.append((cv, ct, CARD_RGB))
    allp = np.vstack([p_[0] for p_ in parts])
    for _ in range(3):                                   # the distance at which everything spans `fill` of the frame
        C, fwd, right, down = camera(target, tilt_deg, yaw_deg, dist)
        Q = allp - C
        z = Q @ fwd
        ext = max(np.ptp(f * (Q @ right) / z) / (W * ss), np.ptp(f * (Q @ down) / z) / (H * ss))
        dist *= ext / fill
    C, fwd, right, down = camera(target, tilt_deg, yaw_deg, dist)
    light = -fwd * 0.6 + np.array([0.3, -0.2, 0.75])
    light /= np.linalg.norm(light)
    polys = []
    for V_, T_, rgb in parts:
        Q = V_ - C
        z = Q @ fwd
        x = W * ss / 2 + f * (Q @ right) / z
        y = H * ss / 2 + f * (Q @ down) / z
        for a, b, c in T_:
            n = np.cross(V_[b] - V_[a], V_[c] - V_[a])
            ln = np.linalg.norm(n)
            if ln < 1e-12:
                continue
            n /= ln
            cen = V_[[a, b, c]].mean(axis=0)
            if n @ (C - V_[a]) < 0:                    # faces away: hidden behind the solid (a closed prism)
                if abs(n[2]) > 0.99:
                    continue
                n = -n
            k = 0.35 + 0.65 * max(0.0, float(n @ light))
            col = tuple(int(min(255, ch * k)) for ch in rgb)
            top = n[2] > 0.99 and cen[2] > 1e-6
            polys.append((top, float(z[[a, b, c]].mean()), [(x[a], y[a]), (x[b], y[b]), (x[c], y[c])], col))
    polys.sort(key=lambda p: (p[0], -p[1]))            # walls far to near, then the top faces over them
    im = Image.new("RGB", (W * ss, H * ss), BG)
    d = ImageDraw.Draw(im)
    for _top, _z, pts, col in polys:
        d.polygon(pts, fill=col, outline=col)
    im = im.resize((W, H), Image.Resampling.LANCZOS)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return {"C": C, "fwd": fwd, "right": right, "down": down, "f": f / ss, "size": size, "dist": dist}


def project(cam, P):
    """Pixel positions of 3D points (n, 3) in a photo render() wrote."""
    Q = np.asarray(P, float) - cam["C"]
    z = Q @ cam["fwd"]
    W, H = cam["size"]
    return np.c_[W / 2 + cam["f"] * (Q @ cam["right"]) / z, H / 2 + cam["f"] * (Q @ cam["down"]) / z]
