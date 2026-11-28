"""`form texture ...`, `form mesh quality ...` and `form scan ...` from the terminal. Prints JSON.

    form texture list                                                     the kinds, projections and masks
    form texture mesh IN.stl KIND depth=0.4 scale=3 [out=OUT.stl|.3mf] [pick=x,y,z;x,y,z] [skip_up_deg=20]
    form texture design <project> KIND depth=0.4 scale=3 [features=a,b] [out=OUT.3mf]   a feature, a revision
    form texture design <project> --remove
    form mesh quality (<project> | --step PART.step) [target=1.0] [chord=0.02] [out=OUT.stl] [--uniform]
    form scan check <project> [SCAN] [tol=0.1] [accuracy=0.05]         align, deviation map, regions, thickness
    form scan fit SCAN plane|sphere|cylinder at=x,y,z [radius=R] [accuracy=0.05]
    form scan measure SCAN KIND at=x,y,z KIND at=x,y,z [what=distance|angle]   two fits and the measurement between
    form scan thickness SCAN
    form scan flatbed IMAGE [dpi=1200] [card] [scale=x0,y0,x1,y1,L]
    form scan clean SCAN [out=OUT.stl] [max_error=0.02] [--cap]
    form scan step SCAN [tolerance=0.05]                                cleaned, then a design (reconstruction)
Exit 0 with a result, 2 on an error.
"""
from __future__ import annotations

import json
import sys

FLOATS = ("depth", "scale", "tol", "accuracy", "radius", "target", "chord", "max_error", "dpi", "tolerance",
          "skip_up_deg", "skip_down_deg", "edge_falloff", "max_edge")


def _out(d) -> None:
    print(json.dumps(d, indent=1, ensure_ascii=False, default=str))


def _kv(args: list) -> tuple[dict, list]:
    d, flags = {}, []
    for a in args:
        if a.startswith("--"):
            flags.append(a)
            continue
        k, eq, v = a.partition("=")
        if not eq:
            d.setdefault("_pos", []).append(a)
        elif k in FLOATS:
            d[k] = float(v)
        elif k in ("at", "axis", "center"):
            d[k] = [float(x) for x in v.split(",")]
        elif k == "pick":
            d[k] = [[float(x) for x in p.split(",")] for p in v.split(";")]
        elif k == "features":
            d[k] = [x for x in v.split(",") if x]
        else:
            d[k] = v
    return d, flags


def _studio():
    from .. import config
    from ..studio import Studio
    return Studio(config.load())


def _run(fn):
    from ..studio import StudioError
    from . import ScanError
    from ..procmesh import MeshError
    from ..texturing import TextureError
    from ..phototrace import PhotoError
    try:
        _out(fn())
        return 0
    except (StudioError, ScanError, MeshError, TextureError, PhotoError, ValueError) as e:
        _out({"error": str(e), "hint": getattr(e, "hint", "")})
        return 2


def texture_main(argv: list) -> int:
    from .. import texturing as T
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__, file=sys.stderr)
        return 0 if argv else 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "list":
        return _run(T.catalogue)
    kv, flags = _kv(rest)
    pos = kv.pop("_pos", [])
    opts = {k: kv[k] for k in ("skip_up_deg", "skip_down_deg", "edge_falloff", "max_edge", "axis", "center",
                               "projection", "image") if k in kv}
    if cmd == "mesh" and len(pos) >= 2:
        return _run(lambda: T.on_mesh(pos[0], pos[1], kv.get("depth", 0.4), kv.get("scale", 3.0), out=kv.get("out"),
                                      pick_points=kv.get("pick"), **opts))
    if cmd == "design" and pos:
        st = _studio()
        try:
            if "--remove" in flags:
                return _run(lambda: T.on_design(st, pos[0], remove=True, origin="you"))
            def go():
                r = T.on_design(st, pos[0], pos[1] if len(pos) > 1 else "", kv.get("depth", 0.4), kv.get("scale", 3.0),
                                features=kv.get("features"), origin="you", **opts)
                if kv.get("out") and len(pos) > 1:          # the textured export mesh as STL or 3MF, audited
                    r["export"] = T.export_audit(st, st.load(pos[0]), out=kv["out"])
                return r
            return _run(go)
        finally:
            st.kernel.stop()
    print(__doc__, file=sys.stderr)
    return 2


def mesh_main(argv: list) -> int:
    from .. import procmesh as M
    if not argv or argv[0] != "quality":
        print(__doc__, file=sys.stderr)
        return 2
    kv, flags = _kv(argv[1:])
    pos = kv.pop("_pos", [])
    st = _studio()
    try:
        tgt, ch, ad, out = kv.get("target", 0.0), kv.get("chord", 0.02), "--uniform" not in flags, kv.get("out")
        if "--step" in flags and pos:
            return _run(lambda: M.mesh_step(st, pos[0], tgt, ch, ad, out))
        if pos:
            return _run(lambda: M.mesh_design(st, pos[0], tgt, ch, ad, out))
        print(__doc__, file=sys.stderr)
        return 2
    finally:
        st.kernel.stop()


def scan_main(argv: list) -> int:
    from .. import scan as S
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__, file=sys.stderr)
        return 0 if argv else 2
    cmd = argv[0]
    kv, flags = _kv(argv[1:])
    pos = kv.pop("_pos", [])
    acc = kv.get("accuracy")
    if cmd == "fit" and len(pos) >= 2:
        return _run(lambda: S.strip(S.fit(pos[0], pos[1], at=kv.get("at"), radius=kv.get("radius"), accuracy_mm=acc)))
    if cmd == "measure" and len(pos) >= 3:
        # form scan measure SCAN KIND at=... KIND at=...: the two `at` values in order
        ats = [a.split("=", 1)[1] for a in argv[1:] if a.startswith("at=")]
        if len(ats) != 2:
            print(__doc__, file=sys.stderr)
            return 2

        def go():
            fa = S.fit(pos[0], pos[1], at=[float(x) for x in ats[0].split(",")], accuracy_mm=acc)
            fb = S.fit(pos[0], pos[2], at=[float(x) for x in ats[1].split(",")], accuracy_mm=acc)
            return {"a": S.strip(fa), "b": S.strip(fb), "measure": S.measure(fa, fb, kv.get("what", "distance"), acc)}
        return _run(go)
    if cmd == "thickness" and pos:
        def go():
            from .deviation import thickness
            V, F, _ = S.load(pos[0])
            r = thickness(V, F)
            r.pop("values")
            return r
        return _run(go)
    if cmd == "flatbed" and pos:
        from .flatbed import measure
        ref = None
        if "card" in pos[1:]:
            ref = {"kind": "card"}
        if "scale" in kv:
            x0, y0, x1, y1, L = [float(x) for x in kv["scale"].split(",")]
            ref = {"kind": "scale", "points": [[x0, y0], [x1, y1]], "length_mm": L}
        return _run(lambda: measure(pos[0], reference=ref, dpi=kv.get("dpi")))
    if cmd == "clean" and pos:
        return _run(lambda: S.clean_file(pos[0], kv.get("out"), kv.get("max_error"), "--cap" in flags))
    if cmd in ("check", "step") and pos:
        st = _studio()
        try:
            if cmd == "check":
                return _run(lambda: S.check(st, pos[0], pos[1] if len(pos) > 1 else None, kv.get("tol", 0.1), acc))
            return _run(lambda: S.to_step(st, pos[0], kv.get("tolerance", 0.05)))
        finally:
            st.kernel.stop()
    print(__doc__, file=sys.stderr)
    return 2
