"""The list of showcase designs the home page draws: site/assets/showcase/index.json. Standard library only.

    python site/tools/showcase_index.py [--role SLUG=hero,gallery,demo ...] [--order SLUG,SLUG,...] [--remove SLUG]

Every design exported by site/tools/export_showcase.py (a <slug>.json beside its <slug>.glb) is listed once, with
what the gallery shows of it, read from its own export. Roles say where the page uses a design: `hero` (exactly one),
`gallery` (a card that turns and comes apart on hover or as it scrolls into view), `demo` (an interactive panel
reads it) and `showcase` (a specimen on the Showcase page, site/showcase/). A design added without --role joins the
gallery and the Showcase page. Roles and order are kept between runs; export_showcase.py
runs this after every export, so adding a design is: export it, and it is on the page.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "assets" / "showcase"
INDEX = DIR / "index.json"
REPO = "https://github.com/kaizensx/form-studio"
NEW = ["gallery", "showcase"]


def published(branch: str = "showcase") -> set[str]:
    """The files on GitHub's showcase branch (git ls-tree of origin/<branch>): a design's source and STEP are linked
    only when they are there. Empty when git or the branch is not at hand."""
    try:
        r = subprocess.run(["git", "ls-tree", "-r", "--full-tree", "--name-only", f"origin/{branch}"], cwd=DIR, capture_output=True,
                           text=True, timeout=20)
        return set(r.stdout.split()) if r.returncode == 0 else set()
    except (OSError, subprocess.SubprocessError):
        return set()


def designs() -> dict:
    out = {}
    for f in sorted(DIR.glob("*.json")):
        if f.name == "index.json" or f.stem.endswith(("-drawing", "-variants")):
            continue
        m = json.loads(f.read_text(encoding="utf-8"))
        if "glb" not in m or "parts" not in m:
            continue
        out[m.get("slug") or f.stem] = {
            "slug": m.get("slug") or f.stem, "name": m.get("name"), "summary": m.get("summary") or "", "rev": m.get("rev"),
            "json": f.name, "glb": m["glb"], "glb_bytes": (DIR / m["glb"]).stat().st_size if (DIR / m["glb"]).exists() else 0,
            "parts": len(m["parts"]), "features": len(m.get("features") or []), "joints": len(m.get("joints") or []),
            "build_s": m.get("build_s"), "checks_pass": sum(c.get("status") == "PASS" for c in m.get("checks") or []),
            "checks": len(m.get("checks") or []), "provisional": bool(m.get("provisional")),
            "source": m.get("source") or "",
        }
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", action="append", default=[], help="SLUG=role,role")
    ap.add_argument("--order", default="")
    ap.add_argument("--remove", action="append", default=[])
    a = ap.parse_args(argv)
    old = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {"schema": 1, "designs": []}
    roles = {d["slug"]: d.get("roles", NEW) for d in old["designs"]}
    order = [d["slug"] for d in old["designs"]]
    for r in a.role:
        slug, _, rs = r.partition("=")
        roles[slug] = [x for x in rs.split(",") if x]
    found = designs()
    for slug in a.remove:
        found.pop(slug, None)
    if a.order:
        order = [s for s in a.order.split(",") if s]
    seq = [s for s in order if s in found] + [s for s in found if s not in order]
    out = [{**found[s], "roles": roles.get(s, NEW)} for s in seq]
    pub = published()
    for d in out:
        src = d.pop("source")
        step = str(Path(src).parent / f"{d['slug']}.step") if src else ""
        d["source_url"] = f"{REPO}/blob/showcase/{src}" if src in pub else ""
        d["step_url"] = f"{REPO}/raw/showcase/{step}" if step in pub else ""
    heroes = [d["slug"] for d in out if "hero" in d["roles"]]
    if len(heroes) != 1:
        print(f"warning: {len(heroes)} designs have the hero role ({', '.join(heroes) or 'none'}); the page needs one",
              file=sys.stderr)
    INDEX.write_text(json.dumps({"schema": 1, "designs": out}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(INDEX, len(out), "designs:", ", ".join(f"{d['slug']} ({'/'.join(d['roles'])})" for d in out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
