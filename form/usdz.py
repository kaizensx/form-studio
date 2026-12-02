"""USDZ from the exported STL, for Apple AR Quick Look and other USD viewers.

Written with Pixar's usd-core (pip "usd-core", optional extra "usd"; licence TOST-1.0, a modified Apache-2.0).
Without it no USDZ is written and the exports say why (`reason()`); a USDZ is never faked.

The stage keeps millimetres (metersPerUnit = 0.001) and is Y-up like the GLB (CAD Z-up turned to Y-up), so a viewer
shows the part at its real size and the right way up. One mesh with normals and one UsdPreviewSurface material,
the same single neutral look as the GLB (form/meshio.py). UsdUtils writes the package: an uncompressed zip whose
files start on 64-byte boundaries, with the USD layer first, as the USDZ specification asks.

    available()                  True when pxr imports
    usdz_bytes(stl_path, name)   the .usdz file's bytes
    check(path)                  Apple's usdchecker (--arkit) on the file, when the tool is on this machine
"""
from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

COLOR = (0.72, 0.74, 0.78)          # the GLB's neutral grey


def available() -> bool:
    try:
        import pxr  # noqa: F401
        return True
    except ImportError:
        return False


def reason() -> str:
    return "USDZ needs Pixar's usd-core library: pip install 'form-studio[usd]' (or pip install usd-core)."


def _ident(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9_]", "_", name or "part")
    return s if s and not s[0].isdigit() else "_" + s


def usdz_bytes(stl_path: Path, name: str = "part") -> bytes:
    from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, UsdUtils, Vt

    from .meshio import _normals, read_stl
    v, f = read_stl(Path(stl_path))
    vy = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]])     # Z-up (CAD) to Y-up, millimetres kept
    n = _normals(vy, f)
    with tempfile.TemporaryDirectory() as td:
        layer = Path(td) / f"{_ident(name)}.usdc"
        stage = Usd.Stage.CreateNew(str(layer))
        UsdGeom.SetStageMetersPerUnit(stage, 0.001)
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
        root = UsdGeom.Xform.Define(stage, "/" + _ident(name))
        stage.SetDefaultPrim(root.GetPrim())
        Usd.ModelAPI(root.GetPrim()).SetKind("component")
        mesh = UsdGeom.Mesh.Define(stage, root.GetPath().AppendChild("mesh"))
        mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(vy.astype(np.float32)))
        mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(np.full(len(f), 3, dtype=np.int32)))
        mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(f.reshape(-1).astype(np.int32)))
        mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(n.astype(np.float32)))
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
        mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
        mesh.CreateExtentAttr(UsdGeom.Mesh.ComputeExtent(mesh.GetPointsAttr().Get()))
        mat = UsdShade.Material.Define(stage, root.GetPath().AppendChild("material"))
        sh = UsdShade.Shader.Define(stage, mat.GetPath().AppendChild("surface"))
        sh.CreateIdAttr("UsdPreviewSurface")
        sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(*COLOR))
        sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.5)
        sh.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
        mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
        UsdShade.MaterialBindingAPI.Apply(mesh.GetPrim()).Bind(mat)
        stage.GetRootLayer().Save()
        out = Path(td) / "out.usdz"
        if not UsdUtils.CreateNewUsdzPackage(Sdf.AssetPath(str(layer)), str(out)):
            raise RuntimeError("usd-core could not write the USDZ package.")
        return out.read_bytes()


def check(path: Path, timeout: float = 120) -> dict:
    """Apple's usdchecker on the file: {"ran": False, "why": ...} when the tool is not here, never a pretend pass."""
    exe = shutil.which("usdchecker")
    if not exe:
        return {"ran": False, "why": "usdchecker is not installed on this machine; the USDZ was not validated."}
    r = subprocess.run([exe, "--arkit", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return {"ran": True, "ok": r.returncode == 0, "tool": exe, "output": (r.stdout + r.stderr).strip()[-4000:]}
