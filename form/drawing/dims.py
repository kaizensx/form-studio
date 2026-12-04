"""What to dimension, and which parameter each dimension is.

Sizes come from the B-rep (views.measure): plane levels along each axis, cylinders (full: holes and bosses; partial:
fillets and rounds), the axes of holes. A design parameter
is bound to a size by geometry provenance, never by an equal number alone:

- *proved*: the design was built again with the parameter nudged and that size, and only that size, moved with it;
- *matched*: the size equals the parameter and is made by the parameter's own feature (the faces it is measured
  between carry that feature);
- on a model with no feature record at all (an imported solid), by value only when the value names one kind of size
  (a length along one axis, or a diameter): an equal diameter and an equal length are ambiguous, and the parameter is
  left unbound rather than put on the wrong size.

A nudge that moved no equal size, or an equal size made by another feature, leaves the parameter unbound and the
report says why.

    cands = candidates(measure)
    b = bind(params, values, cands, perturbed)       # one row per parameter: bound, proved, or why not
    plan = choose(cands, b, ...)                    # the dimensions the sheet will carry, each once

Every displayed value is the model's (measured on the solid); the parameter only names it.
"""
from __future__ import annotations

from collections import defaultdict

EPS = 1e-3


def _levels(planes, axis):
    out = []
    for p in sorted((p for p in planes if p["axis"] == axis), key=lambda p: p["at"]):
        if out and abs(out[-1]["at"] - p["at"]) < 1e-4:
            out[-1]["faces"].append(p["face"])
            out[-1]["features"].add(p["feature"])
            out[-1]["planes"].append(p)
        else:
            out.append({"at": p["at"], "faces": [p["face"]], "features": {p["feature"]}, "planes": [p]})
    return out


def candidates(m: dict) -> list[dict]:
    """Every size a dimension could show: id, kind (linear, diameter, radius, pitch, location), axis, value,
    the faces and features it is measured between, and where it sits (for placing it)."""
    out = []
    bb = m["bbox"]
    for k, ax in enumerate("xyz"):
        lv = _levels(m["planes"], ax)
        ext = bb[k + 3] - bb[k]
        out.append({"id": f"ext_{ax}", "kind": "linear", "axis": ax, "value": round(ext, 4), "from": bb[k],
                    "to": bb[k + 3], "faces": [], "features": [], "overall": True})
        for i in range(len(lv)):
            for j in range(i + 1, len(lv)):
                a, b = lv[i], lv[j]
                v = round(b["at"] - a["at"], 4)
                if v < EPS:
                    continue
                out.append({"id": f"lin_{ax}_{i}_{j}", "kind": "linear", "axis": ax, "value": v, "from": a["at"],
                            "to": b["at"], "faces": a["faces"] + b["faces"],
                            "features": sorted(f for f in a["features"] | b["features"] if f),
                            "overall": abs(a["at"] - bb[k]) < 1e-4 and abs(b["at"] - bb[k + 3]) < 1e-4,
                            "planes": [a["planes"][0], b["planes"][0]]})
    groups = defaultdict(list)
    for c in m["cylinders"]:
        if c["axis"] is None:
            continue
        key = (c["axis"], round(c["r"], 4), c["full"], c["inner"])
        groups[key].append(c)
    for (ax, r, full, inner), cs in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        uniq = []
        for c in cs:                                     # one per axis position (a hole split into faces is one)
            if not any(_same_axis(c, u) for u in uniq):
                uniq.append(c)
        gid = f"{'d' if full else 'r'}_{ax}_{r:g}_{'in' if inner else 'out'}"
        kind = "diameter" if full else "radius"
        out.append({"id": gid, "kind": kind, "axis": ax, "value": round(2 * r if full else r, 4), "count": len(uniq),
                    "inner": inner, "faces": [c["face"] for c in cs],
                    "features": sorted({c["feature"] for c in cs if c["feature"]}), "cyls": uniq})
        if full and len(uniq) > 1:                        # pitch between equal holes along the other two axes
            for k2 in "xyz":
                if k2 == ax:
                    continue
                i2 = "xyz".index(k2)
                xs = sorted({round(u["at"][i2], 4) for u in uniq})
                for a, b in zip(xs, xs[1:]):
                    out.append({"id": f"pitch_{gid}_{k2}_{a:g}", "kind": "pitch", "axis": k2, "value": round(b - a, 4),
                                "from": a, "to": b, "of": gid, "view_axis": ax, "faces": [c["face"] for c in cs],
                                "features": sorted({c["feature"] for c in cs if c["feature"]})})
    return out


def _same_axis(a, b) -> bool:
    return a["axis"] == b["axis"] and all(abs(x - y) < 1e-4 for x, y in zip(a["at"], b["at"]))


def _index(cands):
    by = defaultdict(list)
    for c in cands:
        by[(c["kind"], c["axis"])].append(c["value"])
    return by


def _factor(kind: str) -> tuple:
    return (1.0,) if kind != "diameter" else (1.0, 2.0)


LIFTED = "Lifted from the code:"     # form.lift.MARK: a parameter the lifter made from a literal


def lifted(p: dict) -> bool:
    """A parameter the lifter made from a number written in the code (not one the design declared on purpose)."""
    return str(p.get("doc") or "").startswith(LIFTED)


def _kind_class(c: dict) -> tuple:
    """What kind of size a candidate is, for telling an ambiguous value apart: a length along one axis (an overall
    extent and the plane pair it is measured between are the same length), or a diameter, radius, bolt circle."""
    k = c["kind"]
    return ("linear" if k in ("linear", "pitch", "location") else k, c.get("axis"))


def _fmt_hit(h) -> str:
    c = h[0]
    sym = {"diameter": "Ø", "pcd": "Ø", "radius": "R"}.get(c["kind"], "")
    return f"{sym}{c['value']:g} {c['kind']}" + (f" along {c['axis']}" if c["kind"] in ("linear", "pitch") else "")


def bind(params: list, values: dict, cands: list, perturbed: dict | None = None) -> list[dict]:
    """Bind each size parameter to the candidate size it is, by geometry provenance (see the module docstring).
    Returns one row per parameter."""
    perturbed = perturbed or {}
    rows = []
    taken = set()
    known = any(c.get("features") for c in cands)          # does this model record which feature made each face?
    for p in params:
        key, v = p["key"], values.get(p["key"])
        row = {"param": key, "label": p.get("label", key), "feature": p.get("feature", ""), "value": v,
               "unit": p.get("unit", "mm"), "status": "not a size"}
        if lifted(p):
            row["lifted"] = True
        if p.get("unit") != "mm" or v is None or not isinstance(v, (int, float)) or isinstance(v, bool):
            rows.append(row)
            continue
        hits = []
        for c in cands:
            for f in _factor(c["kind"]):
                if abs(c["value"] - f * v) < EPS:
                    hits.append((c, f))
        pert = perturbed.get(key) or {}
        proof = None
        if hits and pert.get("error"):
            row["why"] = "the nudged build failed, so the binding is by provenance only: " + pert["error"][:160]
        if hits and pert.get("measure"):
            after = _index(candidates(pert["measure"]))
            before = _index(cands)
            good = []
            for c, f in hits:
                k = (c["kind"], c["axis"])
                moved = any(abs(x - (c["value"] + f * pert["delta"])) < EPS for x in after[k])
                fewer = sum(abs(x - c["value"]) < EPS for x in after[k]) < sum(abs(x - c["value"]) < EPS for x in before[k])
                if moved and fewer:
                    good.append((c, f))
            if good:
                hits, proof = good, True
            else:
                proof = False
        feat = p.get("feature") or ""
        why_not = ""
        if hits and proof is False:
            # the design was built with this parameter nudged and no size equal to it moved: it is none of them
            why_not = "nudging it moved none of the sizes equal to it"
            hits = []
        elif hits and proof is None:
            if known and feat:
                own = [h for h in hits if feat in (h[0].get("features") or [])]
                if not own:
                    why_not = (f"the sizes equal to it ({', '.join(sorted({_fmt_hit(h) for h in hits}))}) are made by "
                               f"other features, not by {feat}")
                hits = own
            else:
                classes = {_kind_class(h[0]) for h in hits}
                if len(classes) > 1:
                    why_not = (f"{len(classes)} different kinds of size equal it "
                               f"({', '.join(sorted({_fmt_hit(h) for h in hits}))}) and the model records no feature "
                               "that says which one it is")
                    row["status"] = "ambiguous"
                    hits = []
        if not hits:
            if row["status"] != "ambiguous":
                row["status"] = "no size of its own"
            if why_not:
                row["why"] = why_not
            if pert.get("measure"):
                row["drives"] = _drives(cands, candidates(pert["measure"]))
            elif pert.get("error"):
                row["why"] = "nudging it does not build: " + pert["error"]
            rows.append(row)
            continue
        rank = {"diameter": 0, "radius": 0, "pcd": 0, "pitch": 1, "linear": 2}
        hits.sort(key=lambda h: (h[0]["id"] in taken, feat not in h[0]["features"], h[0].get("overall", False) is False
                                 and h[0]["kind"] == "linear" and not h[0]["features"], rank.get(h[0]["kind"], 3),
                                 len(h[0]["features"]) != 1))
        c, f = hits[0]
        if c["id"] in taken:                          # its only sizes carry another parameter's dimension already
            owner = next((r["param"] for r in rows if r.get("candidate") == c["id"]), "")
            row.update(status="dimensioned by another", why=f"its size is the one {owner} is dimensioned on")
            rows.append(row)
            continue
        taken.add(c["id"])
        row.update(status="proved" if proof else "matched", candidate=c["id"], kind=c["kind"], factor=f,
                   measured=c["value"], alternatives=len(hits) - 1,
                   provenance="nudged build" if proof else ("feature" if known and feat else "value (no feature record)"))
        rows.append(row)
    return rows


def _drives(before: list, after: list) -> list:
    """Sizes that changed when the parameter was nudged (for a parameter that is no size itself)."""
    bi, ai = _index(before), _index(after)
    out = []
    for c in before:
        if c["kind"] == "linear" and not c.get("overall") and not c["features"]:
            continue
        k = (c["kind"], c["axis"])
        if sum(abs(x - c["value"]) < EPS for x in ai[k]) < sum(abs(x - c["value"]) < EPS for x in bi[k]):
            out.append({"candidate": c["id"], "kind": c["kind"], "value": c["value"]})
    return out[:4]


def completeness(rows: list) -> dict:
    sizes = [r for r in rows if r["status"] != "not a size"]
    shown = [r for r in sizes if r["status"] in ("proved", "matched")]
    twice = len(shown) - len({r["candidate"] for r in shown})
    return {"size_params": len(sizes), "dimensioned": len(shown), "proved": sum(r["status"] == "proved" for r in shown),
            "twice": twice, "not_shown": [{"param": r["param"], "why": r.get("why") or r["status"],
                                            "drives": r.get("drives", [])} for r in sizes if r not in shown],
            "text": f"{len(shown)} of {len(sizes)} size parameters dimensioned, {twice} twice"}


def choose(cands: list, rows: list, holes_mode: str = "baseline") -> list[dict]:
    """The dimensions the sheet carries: every bound parameter once, the overall sizes, every hole and boss
    diameter and radius group once, and the locations of hole patterns (baseline or chain, ISO 129-1)."""
    by = {c["id"]: c for c in cands}
    out, used = [], set()
    for r in rows:
        if r.get("candidate") and r["candidate"] not in used:
            c = by[r["candidate"]]
            out.append({**c, "param": r["param"], "binding": r["status"], "label": r["label"]})
            used.add(c["id"])
    for ax in "xyz":
        c = by[f"ext_{ax}"]
        if any(o["kind"] == "diameter" and not o.get("inner") and o["axis"] != ax and abs(o["value"] - c["value"]) < EPS
               for o in cands):
            continue                                       # the overall size across a round part is its diameter
        if not any(abs(d["value"] - c["value"]) < EPS and d["axis"] == ax and d["kind"] == "linear" for d in out):
            out.append({**c, "param": None, "binding": "model"})
    for c in cands:
        if c["kind"] in ("diameter", "radius") and c["id"] not in used:
            out.append({**c, "param": None, "binding": "model"})
            used.add(c["id"])
    # hole pattern locations: a bound pitch locates a pattern on its axis, and on the other axis too when the
    # spacing there is the same; a pattern centred on the part needs only its pitch (the symmetry places it);
    # otherwise from the part's lower edge (baseline) or hole to hole (chain), ISO 129-1. Coaxial groups (a
    # counterbore over its hole) are located once.
    located = []
    for c in cands:
        if c["kind"] != "diameter" or not c.get("inner") or c["count"] < 1:
            continue
        if any(all(any(_same_axis(u, w) for w in o["cyls"]) for u in c["cyls"]) for o in located):
            continue
        located.append(c)
        for k2 in "xyz":
            if k2 == c["axis"]:
                continue
            i2 = "xyz".index(k2)
            xs = sorted({round(u["at"][i2], 4) for u in c["cyls"]})
            ext = by[f"ext_{k2}"]
            mid = (ext["from"] + ext["to"]) / 2
            pitch = [d for d in out if d["kind"] == "pitch" and d.get("of") == c["id"]]
            if any(d["axis"] == k2 for d in pitch):
                continue
            same = [d for d in pitch if len(xs) == 2 and abs(d["value"] - (xs[1] - xs[0])) < EPS]
            if same:
                pc = next((q for q in cands if q["kind"] == "pitch" and q.get("of") == c["id"] and q["axis"] == k2), None)
                if pc is not None:
                    out.append({**pc, "param": None, "binding": "model"})
                    continue
            if abs(sum(xs) / len(xs) - mid) < 1e-4 and (len(xs) == 1 or pitch):
                continue                                   # centred: the symmetry and the pitch say where
            prev = ext["from"]
            for x in xs:
                a = ext["from"] if holes_mode == "baseline" else prev
                if x - a > EPS:
                    out.append({"id": f"loc_{c['id']}_{k2}_{x:g}", "kind": "location", "axis": k2, "value": round(x - a, 4),
                                "from": a, "to": x, "of": c["id"], "view_axis": c["axis"], "faces": c["faces"],
                                "features": c["features"], "param": None, "binding": "model", "mode": holes_mode})
                prev = x
    return out


POSITIONAL = ("position", "concentricity", "coaxiality", "symmetry")


def basic_locations(plan: list, cands: list, gdt: list, datums: list, planes: list) -> list[dict]:
    """Theoretically exact (basic, boxed) dimensions for every feature a position tolerance controls (ISO 1101,
    ASME Y14.5): each axis of the feature located from each planar datum of its frame that is not square to it, in
    place of the toleranced location and pitch dimensions of that feature, which would conflict with the frame.
    Changes `plan` in place; returns one row per frame: what was located from which datum, and what could not be."""
    level = {p["face"]: p for p in planes}
    dat = {d["letter"]: d for d in datums}
    report = []
    for g in gdt:
        if g.get("type") not in POSITIONAL:
            continue
        faces = set(g.get("faces") or [])
        c = next((c for c in cands if c["kind"] == "diameter" and faces & set(c.get("faces") or [])), None)
        row = {"frame": g.get("id"), "type": g["type"], "feature": c["id"] if c else None, "located": [], "missing": []}
        report.append(row)
        if c is None:
            row["missing"].append("no diameter on the drawing for the frame's faces")
            continue
        axes_done = set()
        for letter in g.get("datums") or []:
            d = dat.get(letter)
            pl = next((level[f] for f in (d or {}).get("faces") or [] if f in level), None)
            if pl is None or pl["axis"] == c["axis"] or pl["axis"] in axes_done:
                continue                                   # a datum square to the axis orients, it does not locate
            k2 = pl["axis"]
            i2 = "xyz".index(k2)
            axes_done.add(k2)
            xs = sorted({round(u["at"][i2], 4) for u in c["cyls"]})
            plan[:] = [q for q in plan if not (q.get("of") == c["id"] and q.get("axis") == k2
                                               and q["kind"] in ("location", "pitch") and not q.get("basic"))]
            at = float(pl["at"])
            for x in xs:
                v = round(abs(x - at), 4)
                if v < EPS:
                    row["located"].append({"axis": k2, "datum": letter, "value": 0.0, "on_datum": True})
                    continue
                bid = f"bas_{c['id']}_{k2}_{x:g}"
                same = next((q for q in plan if q.get("basic") and q["axis"] == k2 and q.get("datum") == letter
                             and abs(q["from"] - min(at, x)) < EPS and abs(q["to"] - max(at, x)) < EPS), None)
                if same is not None:                       # another frame's feature on the same line: one dimension
                    row["located"].append({"axis": k2, "datum": letter, "value": v, "id": same["id"]})
                    continue
                plan.append({"id": bid, "kind": "location", "axis": k2, "value": v, "from": min(at, x), "to": max(at, x),
                             "of": c["id"], "view_axis": c["axis"], "faces": c["faces"], "features": c["features"],
                             "param": None, "binding": "model", "basic": True, "datum": letter})
                row["located"].append({"axis": k2, "datum": letter, "value": v, "id": bid})
        for k2 in "xyz":
            if k2 != c["axis"] and k2 not in axes_done:
                row["missing"].append(f"no planar datum of the frame locates it along {k2}")
    return report
