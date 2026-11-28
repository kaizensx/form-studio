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
