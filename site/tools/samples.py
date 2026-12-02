"""The timing and slicing samples' public numbers: site/assets/data/samples.json lists every sample id the build
timings (bench/data.json) and the slicer matrix (compat/data.json) have used, in a fixed order, and the pages show
"Sample N" for the id at position N. The list only grows (a new id goes at the end), so a number never changes
meaning. The ids stay in the data files for tools; the rendered pages never show them. Standard library only.

    python site/tools/samples.py          # site/build.py and site/tools/ci_data.py run it
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
FILE = SITE / "assets" / "data" / "samples.json"


def ids_in_data(site: Path) -> list[str]:
    found: list[str] = []
    try:
        for run in json.loads((site / "bench" / "data.json").read_text(encoding="utf-8")):
            found += sorted((run or {}).get("recipes") or {})
    except (OSError, ValueError):
        pass
    try:
        found += sorted(r.get("id") for r in json.loads((site / "compat" / "data.json").read_text(encoding="utf-8")).get("recipes", [])
                        if r.get("id"))
    except (OSError, ValueError, AttributeError):
        pass
    return found


def update(site: Path = SITE) -> list[str]:
    known = json.loads(FILE.read_text(encoding="utf-8"))["ids"] if FILE.exists() else []
    new = sorted({i for i in ids_in_data(site) if i not in known})
    if new or not FILE.exists():
        known += new
        FILE.write_text(json.dumps({"schema": 1, "note": "Sample N on the site is ids[N-1]; append only.", "ids": known},
                                   indent=1) + "\n", encoding="utf-8")
    return known


if __name__ == "__main__":
    ids = update()
    print(FILE, len(ids), "samples")
    sys.exit(0)
