"""A second opinion on a linear static study from an independent solver: the same mesh, supports and loads solved
again by `ccx` (an optional program the person installs, often with FreeCAD), and the two answers compared.

What is shared and what is not. Both solve the finest mesh of the study (10-node tetrahedra, the same nodes and the
same curved sides), with the same nodal forces and the same supports. What is independent: the element formulation
and its integration, the assembly, the equation solver and the stress recovery (ccx extrapolates its integration
point stresses to the nodes and averages them; Form Studio's solver uses its own smoothed recovery). A mistake in
either assembly or solver shows as a difference in displacement; the stresses are compared outside the singular zones
the study left out, where both recoveries are meaningful.

    find(cfg)                         the ccx path, or None ($FORM_CCX, [fea].ccx, PATH, FreeCAD's own copy)
    deck(model, f, con)               the input deck (Abaqus syntax) for one load case
    parse_frd(path)                   nodal displacements and stresses from ccx's result file
    cross_check(...)                  run it and compare; never raises: a failure is reported as one

Only `find` is importable without NumPy: the rest runs in the strength engine's Python, beside the solver.
"""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TIMEOUT_S = 300.0
# what "agrees" means: the largest displacement and the displacement field within DISP_TOL, the peak von Mises stress
# outside the singular zones within STRESS_TOL (two different stress recoveries on one mesh differ by a few per cent)
DISP_TOL = 0.02
STRESS_TOL = 0.10
LABEL = "independent solver"


def _candidates() -> list[str]:
    names = ["ccx"] + [Path(p).name for p in sorted(glob.glob("/usr/bin/ccx_*"))]
    out = [p for p in (shutil.which(n) for n in names) if p]
    if sys.platform == "darwin":
        apps = ["/Applications/FreeCAD.app"] + sorted(glob.glob("/Applications/FreeCAD*.app"))
        out += [str(Path(a) / "Contents/Resources/bin/ccx") for a in apps]
    elif sys.platform.startswith("win"):
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        out += [str(Path(d) / "bin" / "ccx.exe") for d in sorted(glob.glob(str(Path(pf) / "FreeCAD*")), reverse=True)]
    else:
        out += ["/usr/bin/ccx", "/usr/local/bin/ccx", "/snap/freecad/current/usr/bin/ccx"]
    return out


def find(cfg: dict | None = None) -> str | None:
    """The ccx executable: $FORM_CCX ("none" turns the cross-check off), [fea].ccx, PATH, FreeCAD's own copy."""
    env = os.environ.get("FORM_CCX")
    if env is not None:
        if env.strip().lower() in ("", "none", "off", "0"):
            return None
        return env if Path(env).is_file() else None
    given = ((cfg or {}).get("fea") or {}).get("ccx")
    if given and Path(given).expanduser().is_file():
        return str(Path(given).expanduser())
    for c in _candidates():
        if Path(c).is_file() and os.access(c, os.X_OK):
            return c
    return None


def version(exe: str) -> str:
    try:
        r = subprocess.run([exe, "-v"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    for line in (r.stdout + r.stderr).splitlines():
        if "Version" in line:
            return line.split("Version", 1)[1].strip().rstrip(".")
    return ""


def not_available(why: str) -> dict:
    return {"ran": False, "by": LABEL, "why": why}


# ---- the deck -------------------------------------------------------------------------------------------------------

def _elements(sp):
    """Element connectivity in ccx's C3D10 order (corners 1-4, then mid-sides 12, 23, 31, 14, 24, 34), one-based.
    scikit-fem's ElementTetP2 numbers its edge nodes 01, 12, 02, 03, 13, 23: the same order. An element whose corners
    turn the wrong way has two corners swapped, and with them its edge nodes."""
    import numpy as np
    E = np.asarray(sp.edofs).T.copy()                  # (nel, 10)
    X = sp.X
    a, b, c, d = (X[E[:, i]] for i in range(4))
    neg = np.einsum("ij,ij->i", np.cross(b - a, c - a), d - a) < 0
    if neg.any():                                      # swap corners 1 and 2: edges 01<->02 and 13<->23
        E[neg] = E[neg][:, [0, 2, 1, 3, 6, 5, 4, 7, 9, 8]]
    return E + 1


def _rref(rows):
    """Row-reduced form of a few 3-vectors: (rows, pivot column of each). Equivalent constraints whose first terms are
    different degrees of freedom, as ccx's *EQUATION needs (its first term is the one eliminated)."""
    import numpy as np
    A = np.array(rows, float)
    piv, r = [], 0
    for col in range(3):
        if r >= len(A):
            break
        k = r + int(np.argmax(np.abs(A[r:, col])))
        if abs(A[k, col]) < 1e-9:
            continue
        A[[r, k]] = A[[k, r]]
        A[r] /= A[r, col]
        for i in range(len(A)):
            if i != r:
                A[i] -= A[i, col] * A[r]
        piv.append(col)
        r += 1
    return A[:r], piv


def _supports(con) -> tuple[list, list]:
    """(fixed nodes, equations) from Form Studio's Constraints: a node held in three independent directions is fixed;
    one or two directions become equations n . u = 0."""
    import numpy as np
    fixed, eqs = [], []
    for n, vs in con.dirs.items():
        basis = []
        for v in vs:
            w = v - sum((v @ b) * b for b in basis) if basis else np.asarray(v, float).copy()
            nw = np.linalg.norm(w)
            if nw > 0.17 and len(basis) < 3:               # as Constraints.build: more than 10 degrees apart
                basis.append(w / nw)
        if len(basis) == 3:
            fixed.append(n)
        elif basis:
            A, piv = _rref(basis)
            for row, p in zip(A, piv):
                terms = [(p, row[p])] + [(j, row[j]) for j in range(3) if j != p and abs(row[j]) > 1e-12]
                eqs.append((n, terms))
    return sorted(fixed), eqs


def deck(model, f, con, title: str = "Form Studio strength study") -> str:
    """The input deck of one linear static load case on the study's finest mesh."""
    import numpy as np
    sp = model.sp
    X = sp.X
    E = _elements(sp)
    out = ["*HEADING", title, "*NODE, NSET=NALL"]
    out += [f"{i + 1}, {x[0]:.12g}, {x[1]:.12g}, {x[2]:.12g}" for i, x in enumerate(X)]
    groups: dict = {}
    for i, (e_, nu) in enumerate(zip(np.round(model.E, 9), np.round(model.nu, 9))):
        groups.setdefault((float(e_), float(nu)), []).append(i)
    for g, ((e_, nu), els) in enumerate(sorted(groups.items())):
        out.append(f"*ELEMENT, TYPE=C3D10, ELSET=M{g}")
        out += [f"{i + 1}, " + ", ".join(str(int(n)) for n in E[i]) for i in els]
    for g, ((e_, nu), _els) in enumerate(sorted(groups.items())):
        out += [f"*MATERIAL, NAME=MAT{g}", "*ELASTIC", f"{e_:.10g}, {nu:.10g}",
                f"*SOLID SECTION, ELSET=M{g}, MATERIAL=MAT{g}"]
    fixed, eqs = _supports(con)
    if eqs:
        out.append("*EQUATION")
        for n, terms in eqs:
            out.append(str(len(terms)))
            out.append(", ".join(f"{n + 1}, {d + 1}, {c:.15g}" for d, c in terms))
    out += ["*STEP", "*STATIC"]
    if fixed:
        out.append("*BOUNDARY")
        out += [f"{n + 1}, 1, 3" for n in fixed]
    F = np.asarray(f, float).reshape(-1, 3)
    scale = float(np.abs(F).max()) if F.size else 0.0
    rows = [(i, d, F[i, d]) for i in range(len(F)) for d in range(3) if abs(F[i, d]) > 1e-14 * max(scale, 1e-300)]
    if rows:
        out.append("*CLOAD")
        out += [f"{i + 1}, {d + 1}, {v:.15g}" for i, d, v in rows]
    out += ["*NODE FILE", "U", "*EL FILE", "S", "*END STEP", ""]
    return "\n".join(out)


# ---- the result file ------------------------------------------------------------------------------------------------

def parse_frd(path) -> dict:
    """{"U": {node: [ux, uy, uz]}, "S": {node: [sxx, syy, szz, sxy, syz, szx]}} from an ASCII .frd (nodes one-based).
    Data lines are fixed width: ' -1', the node in 10 columns, then 12 columns per value."""
    out: dict = {}
    block = None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith(" -4"):
                name = line[3:].split()[0].upper()
                block = {"DISP": "U", "STRESS": "S"}.get(name)
                if block:
                    out[block] = {}
                continue
            if line.startswith(" -3"):
                block = None
                continue
            if block and line.startswith(" -1"):
                node = int(line[3:13])
                body = line[13:].rstrip("\n")
                vals = [float(body[i:i + 12]) for i in range(0, len(body) - 11, 12)]
                out[block][node] = vals
    return out


def _von_mises(s):
    import numpy as np
    s = np.asarray(s, float)
    xx, yy, zz, xy, yz, zx = (s[:, i] for i in range(6))
    return np.sqrt(0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (xy ** 2 + yz ** 2 + zx ** 2))


# ---- run and compare ------------------------------------------------------------------------------------------------

def cross_check(model, u, vm, ok_nodes, f, exe: str | None, work: Path | None = None,
                timeout: float = TIMEOUT_S, cancelled=None) -> dict:
    """Solve the study's finest mesh again with ccx and compare. u (N, 3) and vm (N,) are Form Studio's nodal answer;
    ok_nodes marks the nodes outside the singular zones. Returns a record that always says whether it ran."""
    import tempfile

    import numpy as np
    if not exe:
        return not_available("No independent solver is installed (ccx, which comes with FreeCAD); nothing was compared.")
    if getattr(model, "layered", False):
        return not_available("A layered (printed) material is not compared: the second solver is given isotropic "
                             "materials only.")
    t0 = time.perf_counter()
    own = work is None
    work = Path(work or tempfile.mkdtemp(prefix="form-ccx-"))
    work.mkdir(parents=True, exist_ok=True)
    try:
        con = model.constraints()
        (work / "study.inp").write_text(deck(model, f, con), encoding="utf-8")
        env = dict(os.environ, OMP_NUM_THREADS=str(max(1, min(8, os.cpu_count() or 1))),
                   CCX_NPROC_EQUATION_SOLVER=str(max(1, min(8, os.cpu_count() or 1))))
        try:
            proc = subprocess.Popen([exe, "-i", "study"], cwd=str(work), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, encoding="utf-8", errors="replace", env=env)
        except OSError as e:
            return not_available(f"The independent solver could not be started ({e}).")
        log = ""
        while True:
            try:
                log, _ = proc.communicate(timeout=1.0)
                break
            except subprocess.TimeoutExpired:
                if (cancelled and cancelled()) or time.perf_counter() - t0 > timeout:
                    proc.kill()
                    proc.communicate()
                    return {**not_available(f"The independent solver did not finish within {timeout:.0f} s; nothing was "
                                            "compared." if not (cancelled and cancelled()) else "Cancelled."),
                            "seconds": round(time.perf_counter() - t0, 1)}
        frd = work / "study.frd"
        if proc.returncode != 0 or not frd.is_file():
            tail = "\n".join((log or "").strip().splitlines()[-6:])
            return {**not_available("The independent solver stopped with an error; nothing was compared."),
                    "log": tail[-1200:], "seconds": round(time.perf_counter() - t0, 1)}
        res = parse_frd(frd)
        N = len(u)
        U = np.zeros((N, 3))
        S = np.zeros((N, 6))
        got_u = res.get("U") or {}
        got_s = res.get("S") or {}
        if len(got_u) < N:
            return {**not_available(f"The independent solver returned displacements for {len(got_u)} of {N} nodes."),
                    "seconds": round(time.perf_counter() - t0, 1)}
        for n, v in got_u.items():
            if 1 <= n <= N:
                U[n - 1] = v[:3]
        for n, v in got_s.items():
            if 1 <= n <= N and len(v) >= 6:
                S[n - 1] = v[:6]
        u = np.asarray(u, float).reshape(-1, 3)
        mine_max = float(np.linalg.norm(u, axis=1).max())
        theirs_max = float(np.linalg.norm(U, axis=1).max())
        field = float(np.linalg.norm(u - U) / max(np.linalg.norm(U), 1e-300))
        d_max = abs(mine_max - theirs_max) / max(theirs_max, 1e-300)
        ok = np.asarray(ok_nodes, bool) if ok_nodes is not None else np.ones(N, bool)
        vm_t = _von_mises(S)
        vm = np.asarray(vm, float)
        mine_pk = float(np.where(ok, vm, -1).max())
        theirs_pk = float(np.where(ok, vm_t, -1).max())
        d_pk = abs(mine_pk - theirs_pk) / max(theirs_pk, 1e-300) if got_s else None
        agrees = d_max <= DISP_TOL and field <= DISP_TOL and (d_pk is None or d_pk <= STRESS_TOL)
        fixed, eqs = _supports(con)
        return {
            "ran": True, "by": LABEL, "program": "ccx", "version": version(exe),
            "agrees": bool(agrees),
            "max_displacement_mm": {"form": mine_max, "second": theirs_max, "difference": d_max},
            "displacement_field_difference": field,
            "peak_von_mises_MPa": ({"form": mine_pk, "second": theirs_pk, "difference": d_pk,
                                    "where": "outside the singular zones the study left out"} if got_s else None),
            "tolerance": {"displacement": DISP_TOL, "stress": STRESS_TOL},
            "mesh": {"nodes": int(N), "elements": int(model.sp.nel), "element": "C3D10 (10-node tetrahedra, the study's mesh)",
                     "fixed_nodes": len(fixed), "equations": len(eqs)},
            "seconds": round(time.perf_counter() - t0, 1),
            "method": ("The study's finest mesh, nodal forces and supports solved again by an independent finite-element "
                       "program; the largest displacement, the displacement field (relative L2 difference) and the peak "
                       "von Mises stress outside the singular zones are compared."),
        }
    except Exception as e:                             # noqa: BLE001 - a second opinion never fails the study
        return {**not_available(f"The cross-check could not be made ({type(e).__name__}: {e})."),
                "seconds": round(time.perf_counter() - t0, 1)}
    finally:
        if own:
            shutil.rmtree(work, ignore_errors=True)


def summary(cc: dict | None) -> str:
    """One line for a person: what the second solver said."""
    if not cc:
        return ""
    if not cc.get("ran"):
        return cc.get("why") or "not run"
    d = cc["max_displacement_mm"]
    s = cc.get("peak_von_mises_MPa")
    text = f"largest displacement {d['second']:.4g} mm ({100 * d['difference']:.1f} % apart)"
    if s:
        text += f", peak stress {s['second']:.4g} MPa ({100 * s['difference']:.1f} % apart)"
    return ("agrees: " if cc.get("agrees") else "differs: ") + text
