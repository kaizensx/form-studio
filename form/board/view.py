"""The board as it is drawn with its enclosure: a coloured, shaded part in the enclosure's frame.

    art(board, pcb)                      tracks, pads and vias of a KiCad board, in the board frame (no OCCT)
    op_board_view(board, z0, out, ...)   kernel op: the board's display meshes, one per material, written to out
    companion(st, p)                     the viewport companion for a design with a board ({"kind": "board", ...})

The board is not one of the enclosure's printed solids: it is what the enclosure holds. It is drawn in the box's frame
(the part that holds it, board_layout()["board_part"], with the board centred over the origin and its underside at
board_layout()["board_z"]), and it follows that part when the app shows the design assembled or pulled apart. It is
drawn again when the design moves it. The meshes come from the board STEP when
there is one (KiCad's own export, the real component bodies) and otherwise from the board model: the slab with its
holes and cut-outs, and a block over each part's courtyard as tall as the height the file or the person gave. A part
whose height is unknown is drawn as a thin outline block, and the label says how many those are. Colours are for
reading the picture (solder mask, component bodies, connector shells, copper), not a statement about the board.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

VERSION = 1
FILE = "board-view.json"

COLORS = {
    "pcb": "#1f5c3f",           # solder mask
    "copper": "#2f7d52",        # tracks under the mask
    "pads": "#c9b071",          # exposed copper (HASL / ENIG)
    "parts": "#2b2d31",         # component bodies
    "connectors": "#b9bdc4",    # connector shells
    "unknown": "#8c9096",       # a part whose height is not known: a thin block
}
LABELS = {"pcb": "Board", "copper": "Tracks", "pads": "Pads", "parts": "Components", "connectors": "Connectors",
          "unknown": "Parts of unknown height"}
UNKNOWN_H = 0.6                 # mm: how tall a part of unknown height is drawn (display only, never checked)
COPPER_T = 0.035                # mm: copper over the board's face (display)


def art(board: dict, pcb_path: str | Path | None) -> dict | None:
    """Tracks, pads and vias of a KiCad board in the board frame (x right, y back, origin at the board model's
    origin). None for a board that is not a KiCad file or that cannot be read."""
    if not pcb_path or board.get("format") != "kicad_pcb":
        return None
    try:
        from .pcb import Pcb
        doc = Pcb.load(pcb_path)
        o = board.get("origin")

        def fr(p):
            x, y = doc.to_frame(p, o)
            return [round(x, 4), round(y, 4)]
        tracks = [{"a": fr(t["a"]), "b": fr(t["b"]), "w": t["w"], "side": "bottom" if t["layer"].startswith("B.") else "top"}
                  for t in doc.tracks() if t["layer"].endswith(".Cu")]
        pads = []
        for p in doc.pads():
            sides = [("top" if lay.startswith("F.") else "bottom") for lay in p["layers"] if lay in ("F.Cu", "B.Cu")]
            for s in sorted(set(sides)):
                pads.append({"at": fr((p["x"], p["y"])), "w": p["w"], "h": p["h"], "shape": p["shape"],
                             "angle": -(p["angle"] or 0.0), "side": s, "drill": p.get("drill")})
        vias = [{"at": fr(v["at"]), "d": v["size"], "drill": v["drill"]} for v in doc.vias()]
        return {"tracks": tracks, "pads": pads, "vias": vias}
    except Exception:                                    # noqa: BLE001 - the drawing is a convenience, never a failure
        return None


def _np():
    import numpy as np
    return np


def _quad_mesh(polys, z, up: bool):
    """Flat polygons (convex, counter-clockwise in the plane) at height z as one triangle fan each."""
    np = _np()
    P, T, off = [], [], 0
    for poly in polys:
        n = len(poly)
        if n < 3:
            continue
        P += [(x, y, z) for x, y in poly]
        for i in range(1, n - 1):
            T.append((off, off + i, off + i + 1) if up else (off, off + i + 1, off + i))
        off += n
    return np.array(P, dtype=np.float64).reshape(-1, 3), np.array(T, dtype=np.int64).reshape(-1, 3)


def _rect(cx, cy, w, h, ang_deg):
    a = math.radians(ang_deg or 0.0)
    c, s = math.cos(a), math.sin(a)
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]


def _disc(cx, cy, d, n=12):
    return [(cx + d / 2 * math.cos(2 * math.pi * i / n), cy + d / 2 * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _track(a, b, w):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return _disc(a[0], a[1], w, 8)
    return _rect((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, L + w, w, math.degrees(math.atan2(dy, dx)))


def _art_meshes(art_: dict, z_bot: float, z_top: float) -> dict:
    """{"copper": (P, T), "pads": (P, T)} for the tracks, pads and vias, on both faces of the board."""
    np = _np()
    out = {}
    for role, items in (("copper", "tracks"), ("pads", "pads")):
        Ps, Ts, off = [], [], 0
        for side, z, up in (("top", z_top + COPPER_T, True), ("bottom", z_bot - COPPER_T, False)):
            polys = []
            for it in art_.get(items) or []:
                if it.get("side") != side:
                    continue
                if role == "copper":
                    polys.append(_track(it["a"], it["b"], it["w"]))
                elif it["shape"] == "circle":
                    polys.append(_disc(it["at"][0], it["at"][1], it["w"]))
                else:
                    polys.append(_rect(it["at"][0], it["at"][1], it["w"], it["h"], it["angle"]))
            if role == "pads":
                polys += [_disc(v["at"][0], v["at"][1], v["d"], 8) for v in art_.get("vias") or []]
            P, T = _quad_mesh(polys, z, up)
            if len(T):
                Ps.append(P)
                Ts.append(T + off)
                off += len(P)
        if Ts:
            out[role] = (np.concatenate(Ps), np.concatenate(Ts))
    return out


def op_board_view(board, z0, out, step=None, art=None):
    """The board's display meshes in the enclosure's frame (its underside at z0), one per material, written to out as
    {"meshes": [{"role", "label", "color", "positions", "indices"}], "edges", "bbox", ...}. step: the board STEP
    already moved into this frame (op_board_step's out), whose solids are the real component bodies."""
    import numpy as np
    from build123d import Align, Compound, import_step

    from .. import kernel as K
    from .fit import board_solid, part_solid
    from .model import is_connector
    t = board["thickness"]["value"]
    zt = z0 + t
    groups = {k: [] for k in COLORS}
    unknown = 0
    conn_boxes = [c["bbox"] for c in board["components"] if is_connector(c)]

    def in_conn(cx, cy):
        return any(b[0][0] - 0.5 <= cx <= b[1][0] + 0.5 and b[0][1] - 0.5 <= cy <= b[1][1] + 0.5 for b in conn_boxes)
    source = "model"
    if step and Path(step).is_file():
        try:
            sol = list(import_step(str(step)).solids())
            w, d = board["size"]

            def score(s):
                bb = s.bounding_box()
                return abs(bb.size.X - w) + abs(bb.size.Y - d) + 4 * abs(bb.size.Z - t)
            slab = min(sol, key=score)
            groups["pcb"].append(slab)
            centres = []
            for s in sol:
                if s is slab:
                    continue
                bb = s.bounding_box()
                cx, cy = (bb.min.X + bb.max.X) / 2, (bb.min.Y + bb.max.Y) / 2
                centres.append((cx, cy))
                groups["connectors" if in_conn(cx, cy) else "parts"].append(s)
            for c in board["components"]:                # a part the STEP has no body for: the board model's block
                (x0, y0), (x1, y1) = c["bbox"]
                if any(x0 <= cx <= x1 and y0 <= cy <= y1 for cx, cy in centres):
                    continue
                s = part_solid(c, z0, zt)
                if s is not None:
                    groups["connectors" if is_connector(c) else "parts"].append(s)
            source = "step"
        except Exception:                                # noqa: BLE001 - fall back to the board model
            groups = {k: [] for k in COLORS}
    from .model import ENCODER_BODY, face_kind
    if source == "model":
        groups["pcb"].append(board_solid(board, z0))
        for c in board["components"]:
            h = (c.get("height") or {}).get("value")
            if h and h > ENCODER_BODY and c["side"] == "top" and face_kind(c) == "encoder":
                from build123d import Cylinder, Pos
                body = part_solid({**c, "height": {"value": ENCODER_BODY}}, z0, zt)     # a knob: its body and its shaft
                groups["parts"].append(body)
                groups["connectors"].append(Pos(c["x"], c["y"], zt + ENCODER_BODY) * Cylinder(3.0, h - ENCODER_BODY,
                                            align=(Align.CENTER, Align.CENTER, Align.MIN)))
                continue
            s = part_solid(c, z0, zt)
            if s is None:
                from build123d import Pos, extrude
                from .fit import _poly_face
                z = zt if c["side"] == "top" else z0 - UNKNOWN_H
                s = Pos(0, 0, z) * extrude(_poly_face(c["outline"]), amount=UNKNOWN_H)
                groups["unknown"].append(s)
                unknown += 1
                continue
            groups["connectors" if is_connector(c) else "parts"].append(s)
    meshes, edges, lo, hi = [], [], None, None
    for role, solids in groups.items():
        if not solids:
            continue
        shape = Compound(solids) if len(solids) > 1 else solids[0]
        P, T = K._tessellate(shape, 0.05)
        if not len(T):
            continue
        E = K._mesh_edges(P, T, 30.0)
        if len(E):
            edges.append(np.asarray(E, dtype=np.float32).reshape(-1, 6))
        meshes.append({"role": role, "label": LABELS[role], "color": COLORS[role],
                       "positions": K._b64(P.astype(np.float32)), "indices": K._b64(T.astype(np.uint32))})
        lo = P.min(0) if lo is None else np.minimum(lo, P.min(0))
        hi = P.max(0) if hi is None else np.maximum(hi, P.max(0))
    for role, (P, T) in _art_meshes(art or {}, z0, zt).items():
        meshes.append({"role": role, "label": LABELS[role], "color": COLORS[role],
                       "positions": K._b64(P.astype(np.float32)), "indices": K._b64(T.astype(np.uint32))})
    E = np.concatenate(edges) if edges else np.zeros((0, 6), dtype=np.float32)
    res = {"version": VERSION, "source": source, "z0": z0, "meshes": meshes, "edges": K._b64(E.astype(np.float32)),
           "bbox": [lo.tolist(), hi.tolist()] if lo is not None else None, "unknown_heights": unknown,
           "tracks": len((art or {}).get("tracks") or []), "parts": sum(len(groups[k]) for k in ("parts", "connectors", "unknown"))}
    Path(out).write_text(json.dumps(res), encoding="utf-8")
    return {k: v for k, v in res.items() if k not in ("meshes", "edges")}


def make(st, p: dict, board: dict, z0: float, step: Path | None = None) -> dict:
    """Write the project's board drawing (<project>/board/board-view.json) for the board as it is now."""
    from .api import board_dir
    d = board_dir(st, p["id"])
    pcb = d / board["file"] if board.get("format") == "kicad_pcb" else None
    return st._k("board_view", timeout=300, board=board, z0=z0, out=str(d / FILE), step=str(step) if step else None,
                 art=art(board, pcb if pcb and pcb.is_file() else None))


def companion(st, p: dict) -> dict | None:
    """The board drawn with the design: {"kind": "board", "label", "attach", "meshes", "edges", ...} or None."""
    if not p.get("board"):
        return None
    from .api import board_dir, refresh_drawing
    refresh_drawing(st, p)                       # the design may have moved the board since it was drawn
    p = st.load(p["id"])
    f = board_dir(st, p["id"]) / FILE
    try:
        v = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not v.get("meshes") or not v.get("bbox"):
        return None
    (x0, y0, z0), (x1, y1, z1) = v["bbox"]
    b = p["board"]
    note = f"Board {b.get('file', '')} · {x1 - x0:.0f} × {y1 - y0:.0f} mm · {v.get('parts', 0)} parts"
    if v.get("tracks"):
        note += f" · {v['tracks']} tracks"
    if v.get("unknown_heights"):
        note += f" · {v['unknown_heights']} without a height (drawn flat)"
    note += " · not printed"
    return {"kind": "board", "label": "Board", "file": b.get("file", ""), "note": note,
            "attach": (b.get("drawn") or {}).get("attach", "box"),
            "source": v.get("source"), "size": [x1 - x0, y1 - y0, z1 - z0], "origin": [(x0 + x1) / 2, (y0 + y1) / 2, z0],
            "rot_x_deg": 0, "meshes": v["meshes"], "edges": v.get("edges", "")}


# how each part of the board looks in a photo (form/adapters/blender.py FINISHES) and in a GLB (metallic, roughness)
FINISH = {"pcb": "gloss", "copper": "gloss", "pads": "metal", "parts": "matte", "connectors": "metal", "unknown": "matte"}
PBR = {"pcb": (0.0, 0.35), "copper": (0.0, 0.35), "pads": (1.0, 0.3), "parts": (0.0, 0.6), "connectors": (1.0, 0.35),
       "unknown": (0.0, 0.7)}
_SHA: dict = {}


def fingerprint(st, p: dict) -> str | None:
    """The SHA-256 of the board drawing a design's exports carry (None: no board, or none drawn yet). Part of the
    exports' key, so a board placed or routed again is exported again with it."""
    if not p.get("board"):
        return None
    from .api import board_dir
    f = board_dir(st, p["id"]) / FILE
    try:
        stt = f.stat()
    except OSError:
        return None
    k = (str(f), stt.st_mtime_ns, stt.st_size)
    if k not in _SHA:
        import hashlib
        if len(_SHA) > 64:
            _SHA.clear()
        _SHA[k] = hashlib.sha256(f.read_bytes()).hexdigest()
    return _SHA[k]


def export_meshes(st, p: dict, frame) -> list:
    """The board's meshes moved as the exported part is (frame: 3x4, the design frame -> the export's, from the
    kernel's export): [{"role", "label", "color", "finish", "metallic", "roughness", "P" (n, 3) mm, "T" (t, 3)}].
    [] when the design has no board drawing."""
    import base64

    import numpy as np
    if not p.get("board") or frame is None:
        return []
    from .api import board_dir
    try:
        v = json.loads((board_dir(st, p["id"]) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    M = np.asarray(frame, dtype=np.float64)
    out = []
    for m in v.get("meshes") or []:
        P = np.frombuffer(base64.b64decode(m["positions"]), dtype=np.float32).reshape(-1, 3).astype(np.float64)
        T = np.frombuffer(base64.b64decode(m["indices"]), dtype=np.uint32).reshape(-1, 3).astype(np.int64)
        if not len(T):
            continue
        role = m.get("role") or "parts"
        met, rough = PBR.get(role, (0.0, 0.6))
        out.append({"role": role, "label": m.get("label") or LABELS.get(role, role), "color": m.get("color") or COLORS["parts"],
                    "finish": FINISH.get(role, "matte"), "metallic": met, "roughness": rough,
                    "P": P @ M[:, :3].T + M[:, 3], "T": T})
    return out


KERNEL_OPS = {"board_view": op_board_view}
