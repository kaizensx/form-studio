"""The compatibility watch's real smoke test of one installed program, through Form Studio's own adapters.

    python scripts/compat/smoke.py --program slicer.orca --exe PATH --out result.json [--java PATH]

Run it with PYTHONPATH set to the Form Studio tree whose adapters are being tested (the dev checkout, or a released
tag checked out beside it): this script imports `form` from there and never from its own folder. It uses only adapter
calls that every supported release has; a call a release does not have makes the result "untested" (that release
cannot drive the program), never a failure of the program.

    slicers      3 reference parts sliced; G-code invariants: layers, filament, temperatures, time (a band around
                 scripts/compat/baselines.json when it has the slicer, else a sanity band, said so in the result)
    kicad        DRC of a test board read back, then Gerbers and drill files of it
    freerouting  a test board routed (the Java runtime beside it)
    blender      a render of a part through Form Studio's scene script
    freecad      Form Studio's STEP re-import script on a box
    openscad     a test file rendered to STL; the commit it reports (--info) goes to "build_commit"
    runtime.java Freerouting's route of the test board on this Java

Writes {"verdict": works | not_working | untested, "step", "message", "checks": [{"name", "ok", "value", "band"}],
"seconds"}. A check that did not run is not a pass.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASELINES = HERE / "baselines.json"
LAYER_TOL = 2               # layers either side of the baseline
TIME_BAND = 0.35            # print time within 35 % of the baseline
FIL_BAND = 0.25             # filament within 25 %
SANE = {"time_s": (20, 6 * 3600), "filament_g": (0.2, 200), "nozzle_c": (170, 320), "bed_c": (0, 130)}


def nums(v) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(v or "")))


def same_version(got, want: str) -> bool:
    """The program said it is `want` (2.9.2.62 is 02.09.02.62; a trailing build number may be missing)."""
    g, w = nums(got), nums(want)
    return bool(g) and bool(w) and (g == w or g[:len(w)] == w or w[:len(g)] == g and len(g) >= 3)


class Untested(Exception):
    """This Form Studio tree has no adapter call the test needs."""


# ---- reference parts ----------------------------------------------------------------------------------------------

def prism(poly: list[tuple[float, float]], h: float) -> list[tuple]:
    """Triangles of a vertical prism over a convex-or-simple polygon given counter-clockwise (fan from its centre)."""
    cx = sum(p[0] for p in poly) / len(poly)
    cy = sum(p[1] for p in poly) / len(poly)
    tris = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        tris.append(((cx, cy, 0), (b[0], b[1], 0), (a[0], a[1], 0)))
        tris.append(((cx, cy, h), (a[0], a[1], h), (b[0], b[1], h)))
        tris.append(((a[0], a[1], 0), (b[0], b[1], 0), (b[0], b[1], h)))
        tris.append(((a[0], a[1], 0), (b[0], b[1], h), (a[0], a[1], h)))
    return tris


def write_stl(path: Path, tris: list[tuple]) -> Path:
    lines = ["solid part"]
    for t in tris:
        (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = t
        ux, uy, uz = x2 - x1, y2 - y1, z2 - z1
        vx, vy, vz = x3 - x1, y3 - y1, z3 - z1
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        lines += [f"facet normal {nx / ln:.6f} {ny / ln:.6f} {nz / ln:.6f}", "outer loop",
                  *(f"vertex {x:.4f} {y:.4f} {z:.4f}" for x, y, z in t), "endloop", "endfacet"]
    lines.append("endsolid part")
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return path


def parts(d: Path) -> list[tuple[str, Path, float]]:
    """(name, STL, height mm): a 20 mm cube, a 20 mm cylinder 10 mm tall, a 32-sided star prism 15 mm tall."""
    cube = [(0, 0), (20, 0), (20, 20), (0, 20)]
    cyl = [(10 + 10 * math.cos(2 * math.pi * i / 64), 10 + 10 * math.sin(2 * math.pi * i / 64)) for i in range(64)]
    star = [(12 + (11 if i % 2 == 0 else 7) * math.cos(2 * math.pi * i / 32),
             12 + (11 if i % 2 == 0 else 7) * math.sin(2 * math.pi * i / 32)) for i in range(32)]
    return [("cube20", write_stl(d / "cube20.stl", prism(cube, 20)), 20.0),
            ("cyl20x10", write_stl(d / "cyl20x10.stl", prism(cyl, 10)), 10.0),
            ("star24x15", write_stl(d / "star24x15.stl", prism(star, 15)), 15.0)]


# ---- G-code invariants --------------------------------------------------------------------------------------------

def temps(gcode: Path) -> dict:
    noz, bed = [], []
    with open(gcode, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"^\s*M10[49]\b.*?\bS(\d+(?:\.\d+)?)", line)
            if m and float(m.group(1)) > 0:
                noz.append(float(m.group(1)))
            m = re.match(r"^\s*M1[49]0\b.*?\bS(\d+(?:\.\d+)?)", line)
            if m:
                bed.append(float(m.group(1)))
    return {"nozzle_c": max(noz) if noz else None, "bed_c": max(bed) if bed else None}


def _check(name: str, ok: bool, value, band) -> dict:
    return {"name": name, "ok": bool(ok), "value": value, "band": band}


def slicer_checks(kind: str, name: str, info: dict, out_dir: Path, height: float, base: dict | None) -> list[dict]:
    cs = []
    g = out_dir / info["gcode"] if info.get("gcode") else None
    layers = info.get("layers")
    if isinstance(layers, list):
        layers = len(layers)
    t = info.get("time_s")
    fil = info.get("filament_g")
    if base:
        cs.append(_check(f"{name}: layers", layers is not None and abs(layers - base["layers"]) <= LAYER_TOL, layers,
                         [base["layers"] - LAYER_TOL, base["layers"] + LAYER_TOL]))
        lo, hi = base["time_s"] * (1 - TIME_BAND), base["time_s"] * (1 + TIME_BAND)
        cs.append(_check(f"{name}: print time", t is not None and lo <= t <= hi, t, [round(lo), round(hi)]))
        lo, hi = base["filament_g"] * (1 - FIL_BAND), base["filament_g"] * (1 + FIL_BAND)
        cs.append(_check(f"{name}: filament", fil is not None and lo <= fil <= hi, fil, [round(lo, 2), round(hi, 2)]))
    else:                                           # no baseline for this slicer yet: sanity bands, said so
        lo, hi = height / 0.35, height / 0.07
        cs.append(_check(f"{name}: layers (sanity band)", layers is not None and lo <= layers <= hi, layers,
                         [math.floor(lo), math.ceil(hi)]))
        cs.append(_check(f"{name}: print time (sanity band)", t is not None and SANE["time_s"][0] <= t <= SANE["time_s"][1],
                         t, list(SANE["time_s"])))
        cs.append(_check(f"{name}: filament (sanity band)", fil is not None and SANE["filament_g"][0] <= fil <= SANE["filament_g"][1],
                         fil, list(SANE["filament_g"])))
    if g is not None and g.is_file():
        tp = temps(g)
        for k in ("nozzle_c", "bed_c"):
            want = (base or {}).get(k)
            band = [want, want] if want is not None else list(SANE[k])
            v = tp[k]
            cs.append(_check(f"{name}: {k.replace('_c', '')} temperature", v is not None and band[0] <= v <= band[1], v, band))
    else:
        cs.append(_check(f"{name}: G-code written", False, None, None))
    return cs


# ---- per program --------------------------------------------------------------------------------------------------

def _config(kind: str, exe: str, work: Path) -> dict:
    """Form Studio's config with the CI presets of this slicer (.github/ci-<kind>.toml) and the program to test."""
    root = Path(os.environ.get("FORM_TREE") or Path.cwd())
    preset = root / ".github" / f"ci-{kind}.toml"
    if not preset.is_file():
        preset = HERE.parents[1] / ".github" / f"ci-{kind}.toml"
    text = preset.read_text(encoding="utf-8") if preset.is_file() else f'[slicer]\nkind = "{kind}"\n'
    exe_s = exe.replace("\\", "/")
    if kind == "bambu":
        text = re.sub(r"(?m)^\[slicer\]\s*$", f'[slicer]\napp = "{exe_s}"', text, count=1)
    elif re.search(rf"(?m)^\[slicer\.{re.escape(kind)}\]\s*$", text):   # the presets' own table (ci-elegoo.toml):
        text = re.sub(rf"(?m)^\[slicer\.{re.escape(kind)}\]\s*$",        # a second one is invalid TOML
                      f'[slicer.{kind}]\napp = "{exe_s}"', text, count=1)
    else:
        text += f'\n[slicer.{kind}]\napp = "{exe_s}"\n'
    toml = work / "studio.toml"
    toml.write_text(text, encoding="utf-8")
    os.environ["FORM_CONFIG"] = str(toml)
    os.environ.setdefault("FORM_DATA", str(work / "data"))
    os.environ["FORM_NO_UPDATE_CHECK"] = "1"
    from form import config
    return config.load()


def smoke_slicer(kind: str, exe: str, work: Path, want: str = "") -> list[dict]:
    try:
        from form import slicer
        resolve, slice_stl = slicer.resolve, slicer.slice_stl
    except (ImportError, AttributeError) as e:
        raise Untested(f"this Form Studio has no slicer adapter call ({e})") from None
    if kind not in getattr(__import__("form.adapters", fromlist=["SLICERS"]), "SLICERS", {}):
        raise Untested(f"this Form Studio has no adapter for the {kind} slicer")
    cfg = _config(kind, exe, work)
    res = resolve(cfg)
    if not res.get("available"):
        return [_check("set up the slicer with the CI presets", False, res.get("reason", "")[:300], None)]
    base_all = json.loads(BASELINES.read_text(encoding="utf-8")) if BASELINES.is_file() else {}
    base = (base_all.get("slicers") or {}).get(kind) or {}
    out = [_check("set up the slicer with the CI presets", True, res.get("version") or "", None)]
    for name, stl, h in parts(work):
        od = work / f"out-{name}"
        od.mkdir(exist_ok=True)
        try:
            info = slice_stl(res, stl, od, timeout=900)
        except Exception as e:                      # noqa: BLE001 (the slicer refused: that is the finding)
            out.append(_check(f"{name}: slice", False, f"{type(e).__name__}: {e}"[:400], None))
            continue
        out.append(_check(f"{name}: slice", True, info.get("seconds"), None))
        if want:                                    # the G-code was made by the version under test, not another copy
            out.append(_check(f"{name}: made by {want}", same_version(info.get("slicer_version"), want),
                              info.get("slicer_version"), [want, want]))
        out += slicer_checks(kind, name, info, od, h, base.get(name))
    return out


def smoke_kicad(exe: str, work: Path, want: str = "") -> list[dict]:
    try:
        from form.board import kicad, kicad_cli
        write_fixture, drc, export = kicad.write_fixture, kicad_cli.drc, kicad_cli.export
    except (ImportError, AttributeError) as e:
        raise Untested(f"this Form Studio has no board adapter call ({e})") from None
    pcb = write_fixture(work / "watch.kicad_pcb")
    r = drc(exe, pcb, work / "drc")
    out = [_check("DRC of the test board", bool(r.get("ran")), r.get("total") if r.get("ran") else r.get("error"), None)]
    if r.get("ran"):
        out.append(_check("DRC report read back (its version)",
                          same_version(r.get("kicad_version"), want) if want else bool(r.get("kicad_version")),
                          r.get("kicad_version"), [want, want] if want else None))
    for kind in ("gerbers", "drill"):
        e = export(exe, pcb, kind, work / "fab")
        ok = bool(e.get("ok")) and not e.get("warning")
        out.append(_check(f"fab export: {kind}", ok, len(e.get("files") or []) if e.get("ok") else (e.get("log") or "")[-300:], None))
    return out


def routing_on(jar: str, work: Path) -> dict:
    """Form Studio's config with the Routing module switched on, the way a person does it: Settings › Modules, “Use in
    Form Studio”, which writes use.freerouting = true to studio.toml (form/config_edit.py). The Routing module is off
    on a new install (form/use.py), so a smoke test that skipped this would only test the switch. A release whose
    Settings has no such switch gets the same keys in its config, and ignores the one it does not know."""
    toml = work / "studio.toml"
    toml.write_text("# compat watch: the Routing module switched on\n", encoding="utf-8")
    os.environ["FORM_CONFIG"] = str(toml)
    os.environ.setdefault("FORM_DATA", str(work / "data"))
    os.environ["FORM_NO_UPDATE_CHECK"] = "1"
    values = {"use.freerouting": True, "cad.freerouting": jar.replace("\\", "/")}
    try:
        from form import config
        cfg = config.load()
    except Exception:                                  # noqa: BLE001 (an older tree: a plain dict will do)
        cfg = {}
    try:
        from form import config_edit
        config_edit.set_values(cfg, {k: v for k, v in values.items() if k in config_edit.SCHEMA}, toml)
    except Exception:                                  # noqa: BLE001 (no Settings writer for these keys in this tree)
        pass
    for k, v in values.items():                        # what Settings would have applied to the running config
        sec, name = k.split(".", 1)
        cfg.setdefault(sec, {})[name] = v
    return cfg


def smoke_freerouting(jar: str, work: Path, java: str | None) -> list[dict]:
    try:
        from form.board import specctra, synth
        doc = synth.header_to_ic()
        run = specctra.run
    except (ImportError, AttributeError) as e:
        raise Untested(f"this Form Studio has no routing adapter call ({e})") from None
    os.environ["FORM_FREEROUTING"] = jar
    if java:
        os.environ["PATH"] = str(Path(java).parent) + os.pathsep + os.environ.get("PATH", "")
    cfg = routing_on(jar, work)
    r = run(doc, work / "route", cfg, passes=5, timeout=600)
    out = [_check("route the test board", bool(r.get("ran")), r.get("why") or r.get("exit_code"), None)]
    if r.get("ran"):
        out.append(_check("the session's copper read back", (r.get("segments") or 0) > 0, r.get("segments"), [1, None]))
    return out


def smoke_blender(exe: str, work: Path) -> list[dict]:
    try:
        from form.adapters import blender
        job = blender.build_job(write_stl(work / "part.stl", prism([(0, 0), (20, 0), (20, 20), (0, 20)], 10)),
                                work / "part.png", fast=True, samples=4, size=(320, 240))
    except (ImportError, AttributeError, TypeError) as e:
        raise Untested(f"this Form Studio has no render adapter call ({e})") from None
    try:
        rep = blender.run_job(exe, job, work / "job.json", timeout=600)
    except Exception as e:                          # noqa: BLE001
        return [_check("render a part through the scene script", False, _failed(e), None)]
    png = work / "part.png"
    out = [_check("render a part through the scene script", True, _rendered(rep), None),
           _check("the picture is written", png.is_file() and png.stat().st_size > 1000,
                  png.stat().st_size if png.is_file() else 0, [1000, None])]
    if getattr(blender, "no_gpu", None) is not None:  # a tree with the CPU fallback: the GPU path, and its fallback
        png.unlink(missing_ok=True)
        os.environ["FORM_BLENDER_DEVICE"] = "gpu"    # as on a computer that has a GPU, even where this one has none
        try:
            rep = blender.run_job(exe, job, work / "job-gpu.json", timeout=600)
            out.append(_check("render on the GPU path (a crash there falls back to the CPU)",
                              png.is_file() and png.stat().st_size > 1000, _rendered(rep), None))
        except Exception as e:                      # noqa: BLE001
            out.append(_check("render on the GPU path (a crash there falls back to the CPU)", False, _failed(e), None))
        finally:
            os.environ.pop("FORM_BLENDER_DEVICE", None)
    return out


def _rendered(rep: dict) -> str:
    """How the render went, for the result: seconds, engine and device, and a fallback with the crashed run's log."""
    s = f"{rep.get('seconds')} s, {rep.get('engine')} on {rep.get('device')}"
    fb = rep.get("fallback")
    if fb:
        s += f"; {fb.get('why')}" + (f"\n{fb['log'][-1500:]}" if fb.get("log") else "")
    return s


def _failed(e: Exception) -> str:
    """The error and the end of the program's own log (kept in the result, so a crash can be read from it)."""
    log = getattr(e, "log", "") or ""
    return (f"{type(e).__name__}: {e}"[:400] + (f"\n{log[-1500:]}" if log else ""))


def _step_box(path: Path) -> Path | None:
    try:
        from build123d import Box, export_step
    except ImportError:
        return None
    export_step(Box(20, 10, 5), str(path))
    return path


def smoke_freecad(exe: str, work: Path) -> list[dict]:
    try:
        from form import cad_bridges
        recheck = cad_bridges.freecad_recheck
    except (ImportError, AttributeError) as e:
        raise Untested(f"this Form Studio has no FreeCAD adapter call ({e})") from None
    step = _step_box(work / "box.step")
    if step is None:
        return [_check("make the test STEP (the CAD kernel)", False, "build123d is not importable here", None)]
    r = recheck(exe, step, timeout=300)
    out = [_check("Form Studio's re-import script ran", bool(r.get("ok")), r.get("error") or r.get("version"), None)]
    if r.get("ok"):
        out.append(_check("volume of the 20 x 10 x 5 box", abs(r["volume_mm3"] - 1000) < 0.5, r["volume_mm3"], [999.5, 1000.5]))
        out.append(_check("the solid is valid", bool(r.get("valid")), r.get("valid"), None))
    return out


def smoke_openscad(exe: str, work: Path) -> list[dict]:
    try:
        from form import cad_bridges
        run = cad_bridges.run_openscad
    except (ImportError, AttributeError) as e:
        raise Untested(f"this Form Studio has no OpenSCAD adapter call ({e})") from None
    scad = work / "t.scad"
    scad.write_text("w = 10;\ndifference() { cube([w, w, 5]); translate([w/2, w/2, -1]) cylinder(d=4, h=7, $fn=32); }\n", encoding="utf-8")
    out_stl = work / "t.stl"
    try:
        run(exe, scad, {"w": 20}, out_stl, timeout=300)
    except Exception as e:                          # noqa: BLE001
        return [_check("render the test file with a parameter", False, str(e)[:400], None)]
    n = (out_stl.stat().st_size - 84) // 50 if out_stl.is_file() else 0
    return [_check("render the test file with a parameter", True, None, None),
            _check("the STL has triangles", n > 12, n, [13, None])]


def build_commit(exe: str) -> str:
    """The commit the program says it was built from ("OpenSCAD Version: 2026.11.30 (git edbc49b3)"), or "". The
    watch carries it to the lock bump, which pins the program's source to that commit (GPL: the matching source)."""
    try:
        r = subprocess.run([exe, "--info"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    m = re.search(r"\(git ([0-9a-f]{7,40})\)", (r.stdout or "") + (r.stderr or ""))
    return m.group(1) if m else ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--program", required=True)
    ap.add_argument("--exe", required=True)
    ap.add_argument("--java", default="")
    ap.add_argument("--jar", default="", help="runtime.java: the Freerouting jar to run on it")
    ap.add_argument("--version", default="", help="the version under test (checked where the program reports it)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if str(HERE) in sys.path:                        # import form from PYTHONPATH (the tree under test), not here
        sys.path.remove(str(HERE))
    t0 = time.time()
    work = Path(tempfile.mkdtemp(prefix="form-watch-"))
    res = {"program": a.program, "exe": a.exe, "checks": []}
    try:
        import form
        res["form_studio"] = getattr(form, "__version__", "")
        res["tree"] = str(Path(form.__file__).resolve().parents[1])
        p = a.program
        if p.startswith("slicer."):
            res["checks"] = smoke_slicer(p.split(".", 1)[1], a.exe, work, a.version)
        elif p == "kicad":
            res["checks"] = smoke_kicad(a.exe, work, a.version)
        elif p == "freerouting":
            res["checks"] = smoke_freerouting(a.exe, work, a.java or None)
        elif p == "runtime.java":
            if not a.jar:
                raise Untested("no Freerouting jar to run on this Java")
            res["checks"] = smoke_freerouting(a.jar, work, a.exe)
        elif p == "blender":
            res["checks"] = smoke_blender(a.exe, work)
        elif p == "freecad":
            res["checks"] = smoke_freecad(a.exe, work)
        elif p == "openscad":
            res["checks"] = smoke_openscad(a.exe, work)
            res["build_commit"] = build_commit(a.exe)
        else:
            raise Untested(f"no smoke test for {p}")
        bad = next((c for c in res["checks"] if not c["ok"]), None)
        res["verdict"] = "not_working" if bad else ("works" if res["checks"] else "untested")
        res["step"] = bad["name"] if bad else ""
        res["message"] = "" if not bad else f"{bad['value']}" + (f" (expected {bad['band']})" if bad["band"] else "")
    except Untested as e:
        res.update(verdict="untested", step="adapter", message=str(e))
    except Exception as e:                          # noqa: BLE001 (the harness itself broke: not a verdict on the program)
        res.update(verdict="untested", step="harness", message=f"{type(e).__name__}: {e}"[:400])
    res["seconds"] = round(time.time() - t0, 1)
    Path(a.out).write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: res.get(k) for k in ("program", "verdict", "step", "message", "seconds")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
