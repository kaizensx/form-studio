"""Which interface journeys one shard runs: every n-th test of tests/test_ui_journeys.py, by name.

    python scripts/ci/ui_shards.py --shards 3 --index 1        # the unittest names of shard 1 (1-based), one line
    python scripts/ci/ui_shards.py --long                      # the long journeys, which run in a job of their own
    python scripts/ci/ui_shards.py --essential                 # the essential journeys: the ones a release needs

Read from the source, so nothing is imported and none is left out; a journey and its variants (x, x_light, x_small)
are next to each other by name and so land in different shards.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

FILE = Path(__file__).resolve().parents[2] / "tests" / "test_ui_journeys.py"
# journeys longer than a shard's hour: each in a job of its own (.github/workflows/ui.yml, journeys-long). every_action
# presses every control of the window on three designs (its own budget is three hours)
LONG = ("test_every_action",)
# The essential journeys (docs/RELEASING.md, The release gate): the app opens (first run), a design is created,
# Settings, and a design's checks and exports. With the unit suite on macOS, Windows and Linux they are what blocks a
# release; nightly.yml runs them on each system in a job of their own ("essentials (<system>)"). Every other journey,
# the speed and timing ones above all (nav_speed, results' frame rate, opening-time bounds, the designing stage's
# timing), runs every night and reports, and never holds a release. Never put a speed or timing journey here.
ESSENTIAL = ("test_first_run", "test_design", "test_settings_tour", "test_design_only")


def names() -> list[str]:
    out = []
    for node in ast.parse(FILE.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.ClassDef):
            out += [f"tests.test_ui_journeys.{node.name}.{f.name}" for f in node.body
                    if isinstance(f, ast.FunctionDef) and f.name.startswith("test_")]
    return sorted(out)


def long_ones() -> list[str]:
    return [n for n in names() if n.rsplit(".", 1)[1] in LONG]


def essential() -> list[str]:
    """The essential journeys, in ESSENTIAL's order. A name that is not a journey raises: never a silent pass."""
    have = {n.rsplit(".", 1)[1]: n for n in names()}
    missing = [e for e in ESSENTIAL if e not in have]
    if missing:
        raise SystemExit(f"ui_shards.py: essential journeys not in {FILE.name}: {', '.join(missing)}")
    return [have[e] for e in ESSENTIAL]


def shard(index: int, shards: int) -> list[str]:
    return [n for n in names() if n.rsplit(".", 1)[1] not in LONG][index - 1::shards]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--shards", type=int)
    ap.add_argument("--index", type=int, help="1-based")
    ap.add_argument("--long", action="store_true", help="the long journeys instead of a shard")
    ap.add_argument("--essential", action="store_true", help="the essential journeys instead of a shard")
    a = ap.parse_args(argv)
    if a.long:
        print(" ".join(long_ones()))
        return 0
    if a.essential:
        print(" ".join(essential()))
        return 0
    if a.shards is None or a.index is None:
        ap.error("--shards and --index, --long or --essential")
    if not 1 <= a.index <= a.shards:
        ap.error("--index is 1 to --shards")
    print(" ".join(shard(a.index, a.shards)))
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    raise SystemExit(main())
