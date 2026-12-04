"""Build one Form Studio Live line's pack from live/lines/<line>/ (docs/plans/2026-12-04-live-channel.md §8).

    python scripts/live/build.py --line 1.1 [--serial N] [--root live]

Runs every check the app runs on a pack (form/live/verify.py), each remedy's own samples (tests.match must match,
tests.no_match must not), and the surface check against every released version in the line's range
(live/surfaces/<version>.json): adapter, software, Settings page and design_guide topic names must exist there.
Writes live/packs/pack-<sha12>.json.gz (packs are never replaced) and live/lines/<line>/built.json. Nothing is signed
here: scripts/live/sign.py signs the index. Exit 1 with every problem listed when something fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from form.live import publish  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--line", required=True)
    ap.add_argument("--serial", type=int, default=0, help="the pack's serial (default: the published index's + 1)")
    ap.add_argument("--root", default=str(ROOT / "live"))
    a = ap.parse_args(argv)
    root = Path(a.root)
    serial = a.serial or publish.current_serial(root) + 1
    try:
        rep = publish.build(root, a.line, serial)
    except publish.BuildError as e:
        print("\n".join(f"error: {p}" for p in e.problems))
        return 1
    for w in rep["warnings"]:
        print(f"warning: {w}")
    print(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
