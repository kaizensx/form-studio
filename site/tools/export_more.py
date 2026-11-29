"""Export what the tour's 1.2 chapters draw, from Form Studio's own engine: the same motor mount, edited and reviewed.

    FORM_DATA=.dev/web/more FORM_CONFIG=/nonexistent PYTHONPATH=. .venv/bin/python site/tools/export_more.py

Needs no optional module. The design's source is site/tools/mount_design.py (the one export_mount.py studies); the
script creates it in the scratch data folder when it is not there yet and asks the engine, saving nothing to it:

    params     every parameter of the design: key, label, value, range, unit and the feature that reads it
    dim        double-click the overall height and type 70: which parameter the engine found and the size it measured
               (stagetools.dim_edit: a rebuild per candidate, nothing saved)
    rules      design_rules for CNC in 6061-T6: the score, each rule's row with its source, the ranked fixes
    intent     intent_edit "10 mm taller": the parameter changes it proposes, keeping ratios (nothing applied)
    part       the catalogue's NEMA 17 stepper: its numbers, each with its provenance and its document, and the
               mating cut it would make
    modules    the module lock's pinned programs (name, version, platforms) and the compatibility list's dev verdicts,
               as site/compat/programs.json already holds them

Writes site/assets/data/more.json. A number the engine did not return is not in the file, and the page leaves it out.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "site" / "assets" / "data" / "more.json"
NAME = "Motor mount"
BRIEF = "A NEMA 17 motor mount for a 2020 rail, machined from 6061-T6."
# the site names modules, not the projects behind them (tests/test_neutral_names.py)
NEUTRAL = [(re.compile(r"build123d [\d.]+ / OCP [\d.]+"), "CAD kernel"),         # a kernel id: as site.json says it
           (re.compile(r"\bOCCT validity"), "CAD kernel validity"),
           (re.compile(r"both use the (OpenCascade|Open CASCADE) kernel family"), "come from the same kernel family"),
           (re.compile(r"\s*\(bd_warehouse[^)]*\)"), ""), (re.compile(r"build123d|OCCT|OpenCascade|Open CASCADE"), "the CAD kernel")]


def neutral(s: str) -> str:
    for rx, to in NEUTRAL:
        s = rx.sub(to, s)
    return s


def doc(s: str) -> str:
    """A source's document in a few words: the text before its first URL or semicolon."""
    s = neutral(str(s or ""))
    s = re.split(r",? https?://|; ", s)[0].strip().rstrip(",:")
    return s


def main() -> int:
    from form import config, catalogue, materials, stagetools
    from form.intent import api as intent
    from form.studio import Studio

    s = Studio(config.load())
    found = [x["id"] for x in s.list() if x.get("name") == NAME]
    if found:
        pid = found[0]
    else:
        src = (ROOT / "site" / "tools" / "mount_design.py").read_text(encoding="utf-8")
        pid = s.create_design(NAME, src, BRIEF, None, "python", None, "model", "cnc", False, None)["id"]
    materials.set_appearance(s, pid, "", "keep", "AL-6061", by="person")
    s.run_sync(pid)
    p = s.load(pid)
    rev = s.rev(p)
    recipe = s.recipe(p)
    vals = rev["values"]
    params = [{"key": q.key, "label": q.label, "value": vals.get(q.key, q.default), "min": q.min, "max": q.max,
               "unit": q.unit, "feature": getattr(q, "feature", "") or ""} for q in recipe.params]

    t0 = time.time()
    dim = stagetools.dim_edit(s, p, 2, 70.0)
    dim = {"axis": "Z", "target_mm": 70.0, "text": dim.get("text"), "param": (dim.get("best") or {}).get("key"),
           "label": (dim.get("best") or {}).get("label"), "value": dim.get("value"), "size_mm": dim.get("size_mm"),
           "exact": dim.get("exact"), "seconds": round(time.time() - t0, 1),
           "evidence": "computed (each candidate rebuilt in the kernel; nothing saved)"}

    r = intent.rules(s, pid, process="cnc", material="AL-6061")
    rules = {"score": r["score"], "rows": r["rows"], "fixes": r["fixes"], "measured": r.get("measured"),
             "context": r.get("context")}

    e = intent.edit(s, pid, "10 mm taller")
    intent_out = {"text": "10 mm taller", "understood": e.get("understood"), "changes": e.get("changes"),
                  "kept": e.get("kept") or e.get("keep"), "notes": e.get("notes") or e.get("why"),
                  "constraints": e.get("constraints")}

    hit = catalogue.search("nema 17")[0]
    it = catalogue.item(hit["spec"])
    def nums(block):
        return [{"key": k, "value": v.get("value"), "unit": v.get("unit"), "provenance": v.get("provenance"),
                 "source": doc(v.get("source"))} for k, v in (block or {}).items() if isinstance(v, dict)]
    part = {"designation": hit["designation"], "label": hit["label"], "standard": hit.get("standard"),
            "category": hit.get("category_label"), "dims": nums(it.get("dims") or it.get("values")),
            "mating": nums(it.get("mating")), "documents": [doc(x) for x in (hit["sources"][0]["title"].split("; ")
                                                                               if hit.get("sources") else [])]}

    sys.path.insert(0, str(ROOT / "site" / "tools"))
    import compat_programs
    lock = json.loads((ROOT / "form" / "modules" / "lock.json").read_text(encoding="utf-8"))
    names = compat_programs.labels()
    comp = {"tag": lock.get("tag") or lock.get("mirror_tag"), "files": len(lock.get("files") or []),
            "modules": sorted(lock.get("modules") or {}),
            "programs": [{"id": aid, "name": names.get(aid, aid), **pin}
                         for aid, pin in sorted(compat_programs._pinned_from_lock(lock).items())]}

    data = {"generated": time.strftime("%Y-%m-%d"), "design": {"name": NAME, "rev": p["head"]},
            "params": params, "dim": dim, "rules": rules, "intent": intent_out, "part": part,
            "modules": comp}
    text = json.dumps(data, ensure_ascii=False, indent=1, default=str)
    OUT.write_text(neutral(text), encoding="utf-8")
    print("wrote", OUT, len(text), "bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
