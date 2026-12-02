"""A CycloneDX software bill of materials of the desktop app and the module lock it pins.

    python scripts/ci/sbom.py --out dist/form-studio-1.2.0.cdx.json [--version 1.2.0] [--freeze DIR_OR_FILE ...]
    python scripts/ci/sbom.py --check dist/form-studio-1.2.0.cdx.json          # the structure checks, nothing else

What it lists (CycloneDX 1.6 JSON, standard library only):

- the app itself (`metadata.component`), with its version and licence expression from pyproject.toml;
- every Python package in the app bundle: from the `--freeze` files the build writes per platform (`uv pip freeze` of
  the environment PyInstaller bundled; each package says on which platforms it is in), else from requirements.lock
  (then the app extra's packages are missing, and the SBOM says so in `metadata.properties`);
- the pinned module lock (form/modules/lock.json) as one component, with the SHA-256 of the lock file and its mirror
  tag, and every file it names as a sub-component: the wheels as `pkg:pypi` packages, the programs, runtimes and data
  with their SHA-256, size, licence and the mirror URL they are installed from.

The serial number is derived from the content, so the same inputs give the same document (SOURCE_DATE_EPOCH sets the
timestamp, as reproducible builds expect). Nothing is fetched: the lock already holds every hash.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sys
import tomllib
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = "kaizensx/form-studio"
SPEC = "1.6"
SCHEMA_URL = "http://cyclonedx.org/schema/bom-1.6.schema.json"
TOOL = "form-studio-sbom"
PLATFORM_OF = {"macos-arm64": "macos-arm64", "macos-x64": "macos-x86_64", "windows-x64": "windows-x86_64",
               "linux-x64": "linux-x86_64"}


def _norm(name: str) -> str:
    """A Python package name as PyPI's purl wants it (PEP 503)."""
    return re.sub(r"[-_.]+", "-", name).lower()


def app_version(root: Path = ROOT) -> str:
    m = re.search(r'__version__ = "([^"]+)"', (root / "form" / "__init__.py").read_text(encoding="utf-8"))
    return m.group(1) if m else "0"


def read_pins(text: str) -> dict[str, str]:
    """{normalised name: version} from requirements.lock or `pip freeze` output; editable and URL lines are left out."""
    out = {}
    for ln in text.splitlines():
        ln = ln.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?==([^\s;]+)", ln)
        if m:
            out[_norm(m.group(1))] = m.group(2)
    return out


def platform_of_freeze(path: Path) -> str:
    """freeze-FORM-macos-arm64.zip.txt (or any name holding a bundle's platform) -> macos-arm64; else the stem."""
    for key, plat in PLATFORM_OF.items():
        if key in path.name:
            return plat
    return path.stem


def freezes(paths: list[str]) -> dict[str, dict[str, str]]:
    """{platform: {name: version}} from freeze files (a folder means every *.txt in it)."""
    out: dict[str, dict[str, str]] = {}
    for p in map(Path, paths):
        for f in sorted(p.glob("**/*.txt")) if p.is_dir() else [p]:
            out[platform_of_freeze(f)] = read_pins(f.read_text(encoding="utf-8"))
    return out


def _wheel(name: str) -> tuple[str, str] | None:
    """(package, version) of a wheel file name, PEP 427."""
    m = re.match(r"^([A-Za-z0-9_.]+)-([^-]+)-.+\.whl$", name)
    return (_norm(m.group(1)), m.group(2)) if m else None


def _hashes(sha: str) -> list[dict]:
    return [{"alg": "SHA-256", "content": sha}] if re.fullmatch(r"[0-9a-f]{64}", sha or "") else []


def _licence(text: str) -> list[dict]:
    t = (text or "").strip()
    if not t:
        return []
    if re.fullmatch(r"[A-Za-z0-9.+-]+(?:\s+(?:AND|OR|WITH)\s+[A-Za-z0-9.+-]+)*", t):
        return [{"expression": t}]
    return [{"license": {"name": t[:200]}}]


def lock_component(lock: dict, raw: bytes, mirror_repo: str = "kaizensx/form-studio-modules") -> dict:
    """The module lock and every file it pins, as one component with sub-components."""
    tag = str(lock.get("tag") or "")
    base = f"https://github.com/{mirror_repo}/releases/download/{tag}/"
    apps = lock.get("apps") or {}
    by_file: dict[str, tuple[str, dict]] = {}
    for aid, a in apps.items():
        for plat, p in (a.get("platforms") or {}).items():
            if isinstance(p, dict) and p.get("file"):
                by_file.setdefault(p["file"], (aid, a))
    subs, seen = [], set()
    for f in lock.get("files") or []:
        name = str(f.get("name") or "")
        if not name or name in seen or f.get("part_of"):
            continue                       # a split file is listed once, whole, with the hash of the whole
        seen.add(name)
        props = [{"name": "form-studio:kind", "value": str(f.get("kind") or "")}]
        props += [{"name": "form-studio:platform", "value": p} for p in f.get("platforms") or []]
        props += [{"name": "form-studio:module", "value": m} for m in f.get("modules") or []]
        if f.get("package"):
            props.append({"name": "form-studio:package", "value": str(f["package"])})
        if isinstance(f.get("size"), int):
            props.append({"name": "form-studio:size", "value": str(f["size"])})
        if f.get("parts"):                 # served in parts, joined and checked against this hash on install
            refs = [{"type": "distribution", "url": base + p} for p in f["parts"]]
        else:
            refs = [{"type": "distribution", "url": f.get("url") or base + name}]
        if f.get("upstream"):
            refs.append({"type": "website", "url": str(f["upstream"])})
        c = {"type": "file", "bom-ref": f"modules:{tag}:{name}", "name": name, "hashes": _hashes(f.get("sha256", "")),
             "externalReferences": refs}
        whl = _wheel(name)
        if whl:
            c.update(type="library", name=whl[0], version=whl[1], purl=f"pkg:pypi/{whl[0]}@{whl[1]}")
            props.append({"name": "form-studio:file", "value": name})
        elif name in by_file:
            aid, a = by_file[name]
            c.update(type="application", name=str(a.get("name") or aid), version=str(a.get("version") or ""))
            props += [{"name": "form-studio:program", "value": aid}, {"name": "form-studio:file", "value": name}]
            c["licenses"] = _licence(a.get("licence", ""))
        elif f.get("kind") == "data":
            c.update(type="data", version=str(f.get("version") or ""))
        elif f.get("version"):
            c["version"] = str(f["version"])
        if "licenses" not in c and f.get("licence"):
            c["licenses"] = _licence(str(f["licence"]))
        c["properties"] = props
        subs.append({k: v for k, v in c.items() if v not in ("", [], None)})
    return {"type": "library", "bom-ref": f"modules:{tag}", "name": "form-studio-modules", "version": tag,
            "description": "The module lock this app pins: every file its optional modules install, from the mirror",
            "hashes": _hashes(hashlib.sha256(raw).hexdigest()),
            "externalReferences": [{"type": "distribution", "url": base + "lock.json"}],
            "properties": [{"name": "form-studio:lock-schema", "value": str(lock.get("schema", ""))},
                           {"name": "form-studio:lock-built", "value": str(lock.get("built", ""))}],
            "components": subs}


def build(version: str, pyproject: dict, lock: dict, lock_raw: bytes, pins: dict[str, dict[str, str]],
          source: str, timestamp: str) -> dict:
    proj = pyproject.get("project") or {}
    app_ref = f"form-studio@{version}"
    app = {"type": "application", "bom-ref": app_ref, "name": "form-studio", "version": version,
           "description": proj.get("description", ""), "licenses": _licence(str(proj.get("license") or "")),
           "purl": f"pkg:github/{REPO}@v{version}",
           "externalReferences": [{"type": "vcs", "url": f"https://github.com/{REPO}"}]}
    names: dict[str, dict[str, list[str]]] = {}           # name -> version -> platforms
    for plat, table in pins.items():
        for n, v in table.items():
            if n == "form-studio":
                continue
            names.setdefault(n, {}).setdefault(v, []).append(plat)
    comps = []
    for n in sorted(names):
        for v, plats in sorted(names[n].items()):
            c = {"type": "library", "bom-ref": f"pypi:{n}@{v}", "name": n, "version": v, "purl": f"pkg:pypi/{n}@{v}"}
            if plats != ["*"]:
                c["properties"] = [{"name": "form-studio:platform", "value": p} for p in sorted(plats)]
            comps.append(c)
    mods = lock_component(lock, lock_raw)
    comps.append(mods)
    body = {"bomFormat": "CycloneDX", "specVersion": SPEC, "version": 1,
            "metadata": {"timestamp": timestamp,
                         "tools": {"components": [{"type": "application", "name": TOOL, "version": version}]},
                         "component": app,
                         "properties": [{"name": "form-studio:python-packages-from", "value": source}]},
            "components": comps,
            "dependencies": [{"ref": app_ref, "dependsOn": [c["bom-ref"] for c in comps]}]}
    digest = hashlib.sha256(json.dumps({k: v for k, v in body.items() if k != "metadata"} | {"v": version},
                                       sort_keys=True).encode()).hexdigest()
    body["serialNumber"] = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"{REPO}/sbom/{digest}"))
    return {"$schema": SCHEMA_URL, **body}


def problems(doc: dict) -> list[str]:
    """What would make this document fail a CycloneDX 1.6 reader: required fields, unique bom-refs, valid purls and
    hashes, dependencies that point at components that exist."""
    out = []
    if doc.get("bomFormat") != "CycloneDX":
        out.append("bomFormat is not CycloneDX")
    if doc.get("specVersion") != SPEC:
        out.append(f"specVersion is not {SPEC}")
    if not re.fullmatch(r"urn:uuid:[0-9a-f-]{36}", str(doc.get("serialNumber", ""))):
        out.append("serialNumber is not a urn:uuid")
    refs: list[str] = []

    def walk(cs, where):
        for c in cs or []:
            if c.get("type") not in ("application", "framework", "library", "container", "platform",
                                     "operating-system", "device", "device-driver", "firmware", "file",
                                     "machine-learning-model", "data", "cryptographic-asset"):
                out.append(f"{where}: {c.get('name')}: type {c.get('type')!r}")
            if not c.get("name"):
                out.append(f"{where}: a component without a name")
            if c.get("bom-ref"):
                refs.append(c["bom-ref"])
            if c.get("purl") and not re.fullmatch(r"pkg:[a-z]+/[^@\s]+@[^\s]+", c["purl"]):
                out.append(f"{where}: {c.get('name')}: purl {c['purl']!r}")
            for h in c.get("hashes") or []:
                if h.get("alg") != "SHA-256" or not re.fullmatch(r"[0-9a-f]{64}", h.get("content", "")):
                    out.append(f"{where}: {c.get('name')}: hash {h}")
            walk(c.get("components"), f"{where}/{c.get('name')}")

    meta = doc.get("metadata") or {}
    if not (meta.get("component") or {}).get("version"):
        out.append("metadata.component has no version")
    walk([meta.get("component")] if meta.get("component") else [], "metadata")
    walk(doc.get("components"), "components")
    dup = sorted({r for r in refs if refs.count(r) > 1})
    if dup:
        out.append(f"bom-refs used twice: {dup[:5]}")
    known = set(refs)
    for d in doc.get("dependencies") or []:
        for r in [d.get("ref")] + list(d.get("dependsOn") or []):
            if r not in known:
                out.append(f"dependency on an unknown bom-ref {r!r}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--version", default="", help="the version to state (default: form/__init__.py's)")
    ap.add_argument("--freeze", nargs="*", default=[], help="freeze files (or folders of them), one per platform")
    ap.add_argument("--lock", default=str(ROOT / "form" / "modules" / "lock.json"))
    ap.add_argument("--requirements", default=str(ROOT / "requirements.lock"))
    ap.add_argument("--check", metavar="SBOM", help="only check a document's structure")
    a = ap.parse_args(argv)
    if a.check:
        bad = problems(json.loads(Path(a.check).read_text(encoding="utf-8")))
        for b in bad:
            print("  " + b, file=sys.stderr)
        print(f"{a.check}: {'not valid' if bad else 'valid'} CycloneDX {SPEC}")
        return 1 if bad else 0
    if not a.out:
        ap.error("--out is required")
    version = a.version or app_version()
    if a.freeze:
        pins, source = freezes(a.freeze), "the build environment of each platform (uv pip freeze)"
        if not pins:
            raise SystemExit("no freeze files found in " + " ".join(a.freeze))
    else:
        pins = {"*": read_pins(Path(a.requirements).read_text(encoding="utf-8"))}
        source = "requirements.lock (the app extra's packages are not listed)"
    raw = Path(a.lock).read_bytes()
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    when = dt.datetime.fromtimestamp(int(epoch), dt.timezone.utc) if epoch else dt.datetime.now(dt.timezone.utc)
    doc = build(version, tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8")), json.loads(raw), raw,
                pins, source, when.strftime("%Y-%m-%dT%H:%M:%SZ"))
    bad = problems(doc)
    if bad:
        raise SystemExit("the SBOM is not valid: " + "; ".join(bad[:10]))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    n = sum(1 for _ in doc["components"]) - 1
    print(f"{a.out}: CycloneDX {SPEC}, {n} Python packages, the module lock {doc['components'][-1]['version']} with "
          f"{len(doc['components'][-1]['components'])} files")
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
