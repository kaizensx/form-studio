"""The build on the social card and the README banner, drawn in the app's CAD look (brand/cad-part.png).

    .venv/bin/python brand/cad_part.py features.glb explode.json [--explode 0.55] [--out brand/cad-part.png]

The model is the engine's own export of the two-stage planetary gearbox (branch `showcase`,
showcase/planetary-gearbox/features.glb and explode.json: one mesh per feature and part, placed as assembled, and each
part's resolved explode offset). It is drawn the way the workspace draws a part: flat shading in light grey from one
key light, and crisp edges where faces meet at a crease or turn away from the eye, orthographic, on a transparent
ground (build.py lays it on the room). No photoreal rendering, no materials, no shadows.

Drawn with Qt alone (no window): faces sorted back to front, each crease or outline edge drawn right after the
nearer of its two faces, at 3x and scaled down, so edges stay crisp and nothing is hidden wrongly.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np  # noqa: E402
import trimesh  # noqa: E402
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPolygonF  # noqa: E402

HERE = Path(__file__).resolve().parent
BASE = np.array([0xd6, 0xd9, 0xdd], float) / 255     # light grey, the workspace's part colour
EDGE = QColor(32, 36, 42, 235)                        # crisp dark edges
CREASE_DEG = 28.0


def load(glb: Path, explode: Path | None, k: float):
    scene = trimesh.load(str(glb))
    off = {}
    if explode:
        for p in json.loads(explode.read_text())["parts"]:
            off[p["part"]] = np.array(p["explode_resolved_mm"], float) / 1000 * k
    meshes = []
    for node in scene.graph.nodes_geometry:
        T, name = scene.graph[node]
        g = scene.geometry[name].copy()
        g.apply_transform(T)
        g.apply_translation(off.get(name.split(":")[-1], np.zeros(3)))
        meshes.append(g)
    return trimesh.util.concatenate(meshes)


def view_basis(az: float, el: float):
    a, e = np.radians(az), np.radians(el)
    d = -np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])   # looking direction
    right = np.cross(d, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, d)
    return d, right, up


def render(mesh: trimesh.Trimesh, W: int, H: int, az=-58, el=24, margin=0.04, ss=3) -> QImage:
    mesh.merge_vertices()
    d, right, up = view_basis(az, el)
    V = mesh.vertices
    x, y, z = V @ right, V @ up, V @ d                   # z grows away from the eye
    span = max((x.max() - x.min()) / (W * (1 - 2 * margin)), (y.max() - y.min()) / (H * (1 - 2 * margin)))
    s = ss / span
    px = (x - (x.max() + x.min()) / 2) * s + W * ss / 2
    py = -(y - (y.max() + y.min()) / 2) * s + H * ss / 2
    F = mesh.faces
    N = mesh.face_normals
    front = N @ d < 0
    # shading: one key light from the upper left, in front, plus a soft fill
    L = -d * 0.55 + up * 0.6 - right * 0.45
    L /= np.linalg.norm(L)
    lam = np.clip(N @ L, 0, 1)
    shade = 0.62 + 0.38 * lam
    depth = z[F].mean(axis=1)
    # edges: creases between front faces, and outlines between a front and a back face
    adj = mesh.face_adjacency
    ang = np.degrees(mesh.face_adjacency_angles)
    fa, fb = front[adj[:, 0]], front[adj[:, 1]]
    keep = ((ang > CREASE_DEG) & (fa | fb)) | (fa ^ fb)
    edges = mesh.face_adjacency_edges[keep]
    owner = np.where(depth[adj[keep, 0]] < depth[adj[keep, 1]], adj[keep, 0], adj[keep, 1])
    owner = np.where(front[adj[keep, 0]] & ~front[adj[keep, 1]], adj[keep, 0],
                     np.where(front[adj[keep, 1]] & ~front[adj[keep, 0]], adj[keep, 1], owner))
    # open boundaries (a feature's patch ends) are edges too
    from collections import defaultdict
    by_face = defaultdict(list)
    for e, f in zip(edges, owner):
        by_face[int(f)].append(e)

    im = QImage(W * ss, H * ss, QImage.Format.Format_ARGB32_Premultiplied)
    im.fill(Qt.GlobalColor.transparent)
    p = QPainter(im)
    pen = QPen(EDGE, 1.15 * ss)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    order = np.argsort(-depth)
    for f in order:
        if not front[f]:
            continue
        c = np.clip(BASE * shade[f], 0, 1)
        col = QColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255))
        p.setPen(QPen(col, 0.9))                      # a hairline of its own colour closes the seams between faces
        p.setBrush(col)
        i, j, k = F[f]
        p.drawPolygon(QPolygonF([QPointF(px[i], py[i]), QPointF(px[j], py[j]), QPointF(px[k], py[k])]))
        if f in by_face:
            p.setPen(pen)
            for a, b in by_face[f]:
                p.drawLine(QPointF(px[a], py[a]), QPointF(px[b], py[b]))
    p.end()
    return im.scaled(W, H, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("glb", type=Path)
    ap.add_argument("explode", type=Path, nargs="?")
    ap.add_argument("--explode-k", type=float, default=0.55)
    ap.add_argument("--az", type=float, default=-58)
    ap.add_argument("--el", type=float, default=24)
    ap.add_argument("--size", default="1400x900")
    ap.add_argument("--out", type=Path, default=HERE / "cad-part.png")
    a = ap.parse_args()
    QGuiApplication(sys.argv[:1])
    W, H = (int(v) for v in a.size.split("x"))
    im = render(load(a.glb, a.explode, a.explode_k), W, H, a.az, a.el)
    assert im.save(str(a.out))
    print(a.out, im.width(), "x", im.height())


if __name__ == "__main__":
    main()
