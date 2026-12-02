"""The upstream radar (.github/workflows/upstream-radar.yml): for every pinned library and program, what upstream has
published since, what changed, what is broken or fixed, the security advisories, and a recommendation.

    python scripts/compat/radar.py scan --out radar.json [--compat compat.json] [--only NAME,NAME]
    python scripts/compat/radar.py report --scan radar.json --out-dir reports/     one Markdown report per item
    python scripts/compat/radar.py bump-lib --package numpy --version 2.6.0        edit the module pins (envs.py)

Libraries are the module environments' pins (form/modules/envs.py SPECS), checked on PyPI, their advisories on OSV.
Programs are the lock's, checked as the compatibility watch does, their advisories on GitHub. The compatibility
watch's verdict for each program version comes from compat.json. Reports go to the private operations repository as
issues (the workflow posts them), so the names of the projects stay out of public view.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import upstream  # noqa: E402

ENVS = ROOT / "form" / "modules" / "envs.py"
BREAKING = re.compile(r"(?im)^.*\b(breaking|backwards?[- ]incompatible|removed|drop(?:ped|s)? support|deprecat\w*|"
                      r"no longer|renamed|migration)\b.*$")
SECURITY = re.compile(r"(?im)^.*\b(security|CVE-\d{4}-\d+|GHSA-[\w-]+|vulnerab\w*|exploit)\b.*$")
# where a project's notes touch what Form Studio does with it: words in the notes -> the feature that uses them
FEATURES = {
    "slicer": [("arachne|wall generator", "wall paths in the slice"), ("support", "supports in the print checks"),
               ("cli|command line|--export", "the slicer adapters (command line)"),
               ("3mf|plate", "plate projects (3MF)"), ("profile|preset|printer", "printer and filament presets"),
               ("g-?code|time estimate|filament", "the G-code read back (time, filament, layers)")],
    "kicad": [("kicad-cli|cli", "board checks and fab files (kicad-cli)"), ("drc|design rule", "board checks (DRC)"),
              ("gerber|drill|pos|step export", "fab files"), ("erc|schematic", "schematic checks (ERC)")],
    "freerouting": [("dsn|ses|specctra", "the routing files Form Studio writes and reads"),
                    ("cli|headless|-de|-do", "running it without a window")],
    "blender": [("cycles|eevee|render", "renders"), ("python api|bpy", "the scene script"),
                ("stl|import", "loading a part")],
    "freecad": [("step|import", "the STEP re-import check"), ("python|freecadcmd", "the headless script"),
                ("partdesign|sketcher", "the FreeCAD feature-tree export")],
    "openscad": [("customizer|-d ", "parameters (-D)"), ("manifold|cgal|render", "rendering a design"),
                 ("export|stl", "STL export")],
    "library": [("python 3\\.1[2-9]|wheel|abi", "the module's environment (Python 3.12 wheels)"),
                ("api|signature|argument", "the calls Form Studio makes")],
}


def _family(aid: str) -> str:
    if aid.startswith("slicer."):
        return "slicer"
    return aid if aid in FEATURES else ("freerouting" if aid == "runtime.java" else "library")


def lines(rx: re.Pattern, text: str, n: int = 12) -> list[str]:
    seen, out = set(), []
    for m in rx.finditer(text or ""):
        s = m.group(0).strip().lstrip("-*• ").strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out.append(s[:240])
        if len(out) >= n:
            break
    return out


def integrate(aid: str, text: str) -> list[str]:
    """Where the notes touch a Form Studio feature (word matches; a reader confirms)."""
    out = []
    for words, feature in FEATURES[_family(aid)]:
        if re.search(words, text or "", re.I):
            out.append(feature)
    return out


def recommend(item: dict) -> tuple[str, str]:
    """(update now | wait | ignore, why)."""
    adv = item.get("advisories_current") or []
    watch = item.get("watch") or {}
    if not item.get("newer"):
        return "ignore", "nothing newer upstream"
    if adv:
        fixed = [v for a in adv for v in a.get("fixed", [])]
        return "update now", (f"{len(adv)} advisor{'y' if len(adv) == 1 else 'ies'} affect the pinned version"
                              + (f"; fixed in {min(fixed, key=upstream.vtuple)}" if fixed else ""))
    if watch.get("not_working"):
        return "wait", "the compatibility watch found it not working: " + "; ".join(watch["not_working"][:3])
    if item["kind"] == "program" and watch.get("works"):
        need = set(item.get("platforms") or [])
        have = set(watch.get("works_dev") or [])
        if need and need <= have:
            return "update now", "the compatibility watch passed it with dev on every platform the lock pins"
        return "wait", (f"the compatibility watch passed it with dev on {len(have & need)} of {len(need)} platforms "
                        "so far" + (f" ({', '.join(sorted(have & need))})" if have & need else ""))
    if item.get("breaking"):
        return "wait", "its notes mention breaking changes; test before moving"
    if item["kind"] == "program":
        return "wait", "not tested by the compatibility watch yet"
    return "update now" if item.get("tests_passed") else "wait", ("our tests passed with it" if item.get("tests_passed")
                                                                    else "no test run of ours with it yet")


def _watch_of(doc: dict | None, aid: str, version: str) -> dict:
    out = {"works": [], "not_working": [], "untested": [], "works_dev": []}
    for e in (doc or {}).get("entries", []):
        if e.get("program") == aid and upstream.vtuple(e.get("version", "")) == upstream.vtuple(version):
            key = e.get("verdict") if e.get("verdict") in ("works", "not_working") else "untested"
            if key == "works" and e.get("app") == "dev":
                out["works_dev"].append(e.get("platform"))
            s = f"{e.get('platform')} with Form Studio {e.get('app')}"
            out[key].append(s + (f" ({e.get('step')}: {e.get('message')})"[:200] if key == "not_working" else ""))
    return out


def scan_library(name: str, pin: dict, limit: int = 3) -> dict:
    item = {"kind": "library", "id": name, "name": pin["name"], "pinned": pin["version"], "modules": pin["modules"],
            "newer": [], "notes": {}, "breaking": [], "security": [], "advisories_current": [], "advisories_newer": {}}
    try:
        newer = upstream.pypi_newer(pin["name"], pin["version"])
        info = upstream.pypi(pin["name"]).get("info") or {}
    except upstream.UpstreamError as e:
        item["error"] = str(e)
        return item
    item["newer"] = newer[:limit]
    item["latest"] = newer[0] if newer else pin["version"]
    item["repo"] = upstream.repo_of(info)
    item["notes"] = upstream.release_notes(item["repo"], item["newer"])
    text = "\n".join(item["notes"].values())
    item["breaking"] = lines(BREAKING, text)
    item["security"] = lines(SECURITY, text)
    item["integrate"] = integrate("library", text)
    try:
        item["advisories_current"] = upstream.osv_advisories(pin["name"], pin["version"])
        if item["newer"]:
            item["advisories_newer"] = {item["newer"][0]: upstream.osv_advisories(pin["name"], item["newer"][0])}
    except upstream.UpstreamError as e:
        item["advisory_error"] = str(e)
    item["recommendation"], item["why"] = recommend(item)
    return item


def scan_program(p: dict, doc: dict | None, limit: int = 2) -> dict:
    item = {"kind": "program", "id": p["id"], "name": p["name"], "pinned": p["version"], "newer": [], "notes": {},
            "platforms": sorted(upstream.platforms(p)),
            "breaking": [], "security": [], "advisories_current": [], "watch": {}}
    try:
        cands = upstream.candidates(p, limit)
    except upstream.UpstreamError as e:
        item["error"] = str(e)
        cands = []
    item["newer"] = [c["version"] for c in cands]
    item["latest"] = cands[0]["version"] if cands else p["version"]
    item["notes"] = {c["version"]: c.get("notes", "")[:6000] for c in cands if c.get("notes")}
    text = "\n".join(item["notes"].values())
    item["breaking"] = lines(BREAKING, text)
    item["security"] = lines(SECURITY, text)
    item["integrate"] = integrate(p["id"], text)
    src = upstream.source_of(p)
    if src.get("kind") == "github":
        adv = upstream.github_advisories(src["repo"])
        item["advisories_current"] = adv                 # a program's ranges are free text: listed, a reader decides
    if item["newer"]:
        item["watch"] = _watch_of(doc, p["id"], item["newer"][0])
    item["recommendation"], item["why"] = recommend(item)
    return item


def cmd_scan(a) -> int:
    doc = json.loads(Path(a.compat).read_text(encoding="utf-8")) if a.compat and Path(a.compat).is_file() else None
    only = set(a.only.split(",")) if a.only else None
    items = []
    for name, pin in upstream.pins().items():
        if not only or name in only:
            items.append(scan_library(name, pin))
    for p in upstream.tools()["programs"]:
        if not only or p["id"] in only:
            items.append(scan_program(p, doc))
    Path(a.out).write_text(json.dumps({"items": items}, indent=1), encoding="utf-8")
    for i in items:
        print(f"{i['id']}: {i['pinned']} -> {i.get('latest', '?')}  {i.get('recommendation', '')}")
    return 0


def quiet(text: str) -> str:
    """Upstream text made safe to post: no @mention notifies anyone, no #123 links to the wrong repository."""
    text = re.sub(r"(?<![\w`])@(?=[A-Za-z0-9])", "@\u200b", text or "")
    return re.sub(r"(?<![\w&])#(?=\d)", "#\u200b", text)


def report(item: dict) -> str:
    """One item's Markdown report (upstream text quieted: see quiet())."""
    return quiet(_report(item))


def _report(item: dict) -> str:
    v = item.get("latest") or item["pinned"]
    out = [f"# {item['name']} {item['pinned']} → {v}", "",
           f"**Recommendation: {item.get('recommendation', 'wait')}** — {item.get('why', '')}", ""]
    if item["kind"] == "library":
        out.append(f"Pinned in the modules: {', '.join(sorted(set(item.get('modules', []))))}")
    out += ["", "## Newer versions", ""]
    out += [f"- {x}" for x in item.get("newer", [])] or ["- none"]
    out += ["", "## What changed", ""]
    for ver, notes in (item.get("notes") or {}).items():
        out += [f"<details><summary>{ver}</summary>", "", notes.strip()[:3000], "", "</details>", ""]
    if not item.get("notes"):
        out.append("No release notes were found on the project's releases.")
    out += ["", "## Breaking changes (lines from the notes)", ""]
    out += [f"- {x}" for x in item.get("breaking", [])] or ["- none mentioned"]
    out += ["", "## Security", ""]
    adv = item.get("advisories_current") or []
    if adv:
        out += [f"- {a['id']} ({a.get('severity') or 'severity not given'}): {a.get('summary', '')}"
                + (f"; fixed in {', '.join(a['fixed'])}" if a.get("fixed") else "") for a in adv]
    else:
        out.append("- no advisory affects the pinned version" if item["kind"] == "library" else "- no advisory published")
    out += [f"- from the notes: {x}" for x in item.get("security", [])]
    out += ["", "## What we could integrate", ""]
    out += [f"- {x}" for x in item.get("integrate", [])] or ["- nothing the notes tie to a Form Studio feature"]
    if item["kind"] == "program":
        w = item.get("watch") or {}
        out += ["", "## Compatibility watch", ""]
        if not any(w.get(k) for k in ("works", "not_working", "untested")):
            out.append("- not run yet for this version")
        for k, label in (("works", "works"), ("not_working", "not working"), ("untested", "not tested")):
            if k == "untested" and not w.get(k):
                continue
            out += [f"- {label}: {x}" for x in w.get(k, [])]
    if item.get("error"):
        out += ["", f"Upstream could not be read: {item['error']}"]
    return "\n".join(out) + "\n"


def cmd_report(a) -> int:
    scan = json.loads(Path(a.scan).read_text(encoding="utf-8"))
    d = Path(a.out_dir)
    d.mkdir(parents=True, exist_ok=True)
    index = []
    for i in scan["items"]:
        if not i.get("newer") and not i.get("advisories_current"):
            continue
        name = re.sub(r"[^A-Za-z0-9._-]", "_", i["id"]) + ".md"
        (d / name).write_text(report(i), encoding="utf-8")
        index.append({"file": name, "title": f"radar: {i['name']} {i['pinned']} -> {i.get('latest', '')}",
                      "recommendation": i.get("recommendation", ""), "kind": i["kind"], "id": i["id"],
                      "to": i.get("latest", "")})
    (d / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"{len(index)} reports in {d}")
    return 0


def bump_pin(text: str, package: str, version: str) -> tuple[str, int]:
    """envs.py with every `package==x` pin set to `version` (all modules that pin it, so they stay in step)."""
    rx = re.compile(r'(["\'])(' + re.escape(package) + r')==([^"\']+)\1', re.I)
    n = 0

    def sub(m):
        nonlocal n
        n += 1
        return f"{m.group(1)}{m.group(2)}=={version}{m.group(1)}"
    return rx.sub(sub, text), n


def cmd_bump_lib(a) -> int:
    text, n = bump_pin(ENVS.read_text(encoding="utf-8"), a.package, a.version)
    if not n:
        print(f"{a.package} is not pinned in envs.py")
        return 1
    ENVS.write_text(text, encoding="utf-8")
    print(f"{a.package}=={a.version} in {n} pin(s)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--out", required=True)
    s.add_argument("--compat", default="")
    s.add_argument("--only", default="")
    s = sub.add_parser("report")
    s.add_argument("--scan", required=True)
    s.add_argument("--out-dir", required=True)
    s = sub.add_parser("bump-lib")
    s.add_argument("--package", required=True)
    s.add_argument("--version", required=True)
    a = ap.parse_args(argv)
    return {"scan": cmd_scan, "report": cmd_report, "bump-lib": cmd_bump_lib}[a.cmd](a)


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
