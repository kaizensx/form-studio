"""Write this version's surface manifest for Form Studio Live: what Live content may refer to in it.

    python scripts/live/surface.py [--version X.Y.Z] [--out live/surfaces/X.Y.Z.json] [--check]

MCP tool names, design_guide topics, skills and files (SHA-256), adapter ids, software ids with method ids and hosts
per platform, Settings pages, action types and the pack schema. Run at each release (app.yml commits it beside the
release); scripts/live/build.py checks every pack against the manifests of the versions in its range. --check exits 1
when the file on disk differs from this checkout (for the release checklist).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from form import shown_version  # noqa: E402
from form.live import publish  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--version", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--no-tools", action="store_true", help="leave out the MCP tool list (no MCP SDK here)")
    a = ap.parse_args(argv)
    v = a.version or shown_version()
    m = publish.surface_manifest(v, tools=not a.no_tools)
    text = json.dumps(m, indent=1, sort_keys=True) + "\n"
    out = Path(a.out) if a.out else ROOT / "live" / "surfaces" / f"{v}.json"
    if a.check:
        same = out.is_file() and out.read_text(encoding="utf-8") == text
        print(f"{out}: {'current' if same else 'differs from this checkout'}")
        return 0 if same else 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}: {len(m['tools'])} tools, {len(m['topics'])} topics, {len(m['skills'])} skills, "
          f"{len(m['software'])} programs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
