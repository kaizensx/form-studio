"""A module mirror in a temp folder for tests: a lock that names stand-in files, the files themselves in a file://
mirror, and a Python build whose interpreter is this test's own. Nothing here touches the network."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

from form.modules import envs, lock, mirror


def _entry(name: str, data: bytes, kind: str, plat: str, **kw) -> dict:
    return {"name": name, "kind": kind, "url": mirror.MIRROR_BASE.format(tag="modules-test") + name, "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(), "platforms": [plat], "modules": [], **kw}


def python_tar() -> bytes:
    """A Python build shaped like python-build-standalone's: python/bin/python3 runs this interpreter."""
    body = f"#!/bin/sh\nexec '{sys.executable}' \"$@\"\n".encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data, mode in (("python/bin/python3", body, 0o755), ("python/LICENSE.txt", b"PSF", 0o644)):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), mode
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def zip_of(files: dict[str, bytes], modes: dict[str, int] | None = None) -> bytes:
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = ((modes or {}).get(name, 0o644) & 0xFFFF) << 16
            z.writestr(info, data)
    return buf.getvalue()


def tar_of(files: dict[str, bytes], modes: dict[str, int] | None = None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(data), (modes or {}).get(name, 0o644)
            t.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def add_app(root: Path, lk: dict, aid: str, payload: bytes, fmt: str, exe: list[str], version: str = "1.0",
            plat: str | None = None, part_size: int = 0, needs: tuple = (), kind: str = "app",
            missing: dict | None = None, name: str | None = None) -> dict:
    """Put one program into a fixture mirror and its lock (split into parts of part_size bytes when given)."""
    plat = plat or lock.platform_key()
    mdir = root / "mirror"
    name = name or f"{aid.replace('.', '-')}-{version}.{ {'zip': 'zip', 'tar': 'tar.gz', 'jar': 'jar'}.get(fmt, 'bin') }"
    base = mirror.MIRROR_BASE.format(tag=lk["tag"])
    whole = {"name": name, "kind": "program", "url": base + name, "size": len(payload),
             "sha256": hashlib.sha256(payload).hexdigest(), "platforms": [plat], "modules": [], "package": aid,
             "version": version}
    if part_size:
        whole["url"], whole["parts"] = "", []
        for i in range(0, len(payload), part_size):
            chunk = payload[i:i + part_size]
            pn = f"{name}.part{i // part_size + 1}"
            (mdir / pn).write_bytes(chunk)
            lk["files"].append({"name": pn, "kind": "part", "url": base + pn, "size": len(chunk),
                                "sha256": hashlib.sha256(chunk).hexdigest(), "platforms": [plat], "modules": [],
                                "package": aid, "version": version, "part_of": name})
            whole["parts"].append(pn)
    else:
        (mdir / name).write_bytes(payload)
    lk["files"].append(whole)
    src = f"SOURCE-{aid}-{version}.tar.gz"
    (mdir / src).write_bytes(b"source")
    lk["files"].append({"name": src, "kind": "source", "url": base + src, "size": 6,
                        "sha256": hashlib.sha256(b"source").hexdigest(), "platforms": [], "modules": [],
                        "package": aid, "version": version})
    lk.setdefault("apps", {})[aid] = {"name": aid, "version": version, "licence": "GPL-3.0-only", "kind": kind,
                                     "needs": list(needs), "platforms": {plat: {"file": name, "format": fmt, "exe": exe}},
                                     "sources": [src], "licences": [], "copyleft": True}
    if missing:
        lk.setdefault("missing", {})[aid] = missing
    assert not lock.validate(lk), lock.validate(lk)
    (root / "lock.json").write_text(json.dumps(lk), encoding="utf-8")
    return whole


def add_data(root: Path, lk: dict, mid: str, files: dict[str, bytes], part_size: int = 0) -> None:
    mdir = root / "mirror"
    base = mirror.MIRROR_BASE.format(tag=lk["tag"])
    entry = {"name": mid, "version": "test", "licence": "Apache-2.0", "files": [], "licences": []}
    for i, (rel, data) in enumerate(files.items()):
        name = f"{mid.replace('.', '-')}-{i}-{Path(rel).name}"
        whole = {"name": name, "kind": "data", "url": base + name, "size": len(data),
                 "sha256": hashlib.sha256(data).hexdigest(), "platforms": [], "modules": [], "package": mid,
                 "version": "test"}
        if part_size and len(data) > part_size:
            whole["url"], whole["parts"] = "", []
            for j in range(0, len(data), part_size):
                chunk = data[j:j + part_size]
                pn = f"{name}.part{j // part_size + 1}"
                (mdir / pn).write_bytes(chunk)
                lk["files"].append({"name": pn, "kind": "part", "url": base + pn, "size": len(chunk),
                                    "sha256": hashlib.sha256(chunk).hexdigest(), "platforms": [], "modules": [],
                                    "package": mid, "version": "test", "part_of": name})
                whole["parts"].append(pn)
        else:
            (mdir / name).write_bytes(data)
        lk["files"].append(whole)
        entry["files"].append({"file": name, "path": rel})
    lic = f"LICENCE-{mid}.txt"
    (mdir / lic).write_bytes(b"Apache")
    lk["files"].append({"name": lic, "kind": "licence", "url": base + lic, "size": 6,
                        "sha256": hashlib.sha256(b"Apache").hexdigest(), "platforms": [], "modules": [],
                        "package": mid, "version": "test"})
    entry["licences"].append(lic)
    lk.setdefault("data", {})[mid] = entry
    assert not lock.validate(lk), lock.validate(lk)
    (root / "lock.json").write_text(json.dumps(lk), encoding="utf-8")


def make(root: Path, modules=("recon.cadfit",), plat: str | None = None, wheels: int = 2) -> dict:
    """Write <root>/mirror/* and <root>/lock.json; returns {"lock": path, "mirror": url, "lk": dict, "dir": path}."""
    plat = plat or lock.platform_key()
    mdir = root / "mirror"
    mdir.mkdir(parents=True, exist_ok=True)
    files: list[dict] = []

    def put(name, data, kind, **kw):
        (mdir / name).write_bytes(data)
        e = _entry(name, data, kind, plat, **kw)
        files.append(e)
        return e

    asset, _sha = envs.UV_ASSETS.get((envs.os_key(), envs.machine_key()), ("uv-test.tar.gz", ""))
    uv = put(asset, b"uv stand-in", "uv", package="uv", version=envs.UV_VERSION)
    py = put("cpython-3.12.99-test-install_only_stripped.tar.gz", python_tar(), "python", package="cpython",
             version="3.12.99")
    mods = {}
    for mid in modules:
        names = []
        for i in range(wheels):
            pkg = f"stand-in-{mid.replace('.', '-')}-{i}"
            e = put(f"{pkg.replace('-', '_')}-1.0-py3-none-any.whl", f"wheel {mid} {i}".encode(), "wheel",
                    package=pkg, version="1.0")
            e["modules"].append(mid)
            names.append(e["name"])
        mods[mid] = {plat: names}
    put("LICENCE-stand-in-1.0.txt", b"MIT", "licence", package="stand-in", version="1.0")
    lk = {"schema": lock.SCHEMA, "tag": "modules-test", "python": "3.12.99", "uv": envs.UV_VERSION, "platforms": [plat],
          "files": files, "modules": mods, "runtime": {plat: {"uv": uv["name"], "python": py["name"]}}, "missing": {},
          "sources_pending": {}, "licence_review": []}
    assert not lock.validate(lk), lock.validate(lk)
    p = root / "lock.json"
    p.write_text(json.dumps(lk), encoding="utf-8")
    return {"lock": str(p), "mirror": mdir.as_uri() + "/", "lk": lk, "dir": mdir}
