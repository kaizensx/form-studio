"""Write the data files the Pages workflow writes at deploy (.github/workflows/pages.yml), so a local preview of the
site shows what the published one shows. Standard library and git only.

    python site/tools/ci_data.py            # needs `git fetch origin ci-assets`; GITHUB_TOKEN or gh for the releases

- status/status.json: scripts/ci/status_data.py refresh (the released versions, the nightly run, compat, the mirror)
- compat/data.json, compat/history.json, compat/badge.json, bench/data.json: from the ci-assets branch
- compat/programs.json: the compatibility watch's compat.json, when ci-assets has one

Every file is gitignored; a missing source leaves the page in its empty state, as on the published site.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = SITE.parent
PAIRS = [("compat/latest.json", "compat/data.json"), ("compat/history.json", "compat/history.json"),
         ("compat/badge.json", "compat/badge.json"), ("bench/history.json", "bench/data.json"),
         ("compat/compat.json", "compat/programs.json")]


def show(ref: str, path: str) -> bytes | None:
    r = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=ROOT, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def main() -> int:
    subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", "ci-assets"], cwd=ROOT, capture_output=True)
    for src, dest in PAIRS:
        data = show("FETCH_HEAD", src) or show("origin/ci-assets", src)
        out = SITE / dest
        if data:
            out.write_bytes(data)
            print(f"{dest}: {len(data):,} bytes from ci-assets:{src}")
        else:
            out.unlink(missing_ok=True)
            print(f"{dest}: none on ci-assets ({src}); the page shows its empty state")
    import samples                       # a new sample id gets the next number, so the pages never show its name
    print("samples:", len(samples.update(SITE)))
    r = subprocess.run([sys.executable, "scripts/ci/status_data.py", "refresh", "--out", str(SITE / "status/status.json")],
                       cwd=ROOT, capture_output=True, text=True)
    print("status/status.json:", (r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr) else r.returncode)
    return 0


if __name__ == "__main__":
    sys.exit(main())
