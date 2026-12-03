"""The compatibility list: which version of each program Form Studio drives works with which Form Studio version, on
which platform, as the compatibility watch (.github/workflows/compat-watch.yml) found by running it for real.

    https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json          the list
    https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json.sha256   its SHA-256
    https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json.sig      Ed25519, when signed

The list lives on the `compat` branch of the mirror repository, so its URL never changes and the mirror's releases
stay append-only (a tag's files are never replaced). FORM_COMPAT_URL replaces the list's URL (a file:// path in tests).

Schema (the `schema` field; only ever grows):

    {"schema": 1, "generated", "run_url", "form_studio": {"stable", "previous_stable", "dev"},
     "apps":     [{"version": "1.1.0" | "dev", "ref", "commit", "channel": "stable" | "dev"}],
     "programs": {id: {"label", "pinned": {app version: program version}, "latest"}},
     "entries":  [{"program", "version", "platform", "app", "verdict": works | not_working | untested,
                   "date", "step", "message", "last_good", "adapters"}],
     "history":  [{"date", "program", "version", "platform", "app", "verdict"}]}

Rules every reader keeps, old and new: a field it does not know is ignored; a verdict it does not know reads as
untested; a schema number above its own is read the same way (fields are only ever added, never renamed or removed).
A change that cannot be additive is published as compat-v2.json beside this file, which stays updated.

A verdict belongs to one Form Studio version ("app"): a program version can work with one and fail with another,
because the adapters differ. This copy of Form Studio reads the verdicts for its own version (app_key()).

    current(cfg)                  the cached list (fetched at most once a day, in the background), or None
    fetch(cfg, force)             fetch, verify (SHA-256, and the signature when a key is configured) and cache
    verdict(doc, id, version)     {"verdict", "date", "step", "message", "last_good"} for this Form Studio here
    decide(...)                   what to do about a program (the decision table below)
    quick_smoke(id, exe)          a short local test of a copy the list does not know (5 s by default)

The decision table (decide):
    the person's own copy, its version known to work         use it; nothing is downloaded
    the person's own copy, version not on the list           run quick_smoke; use it when that passes
    the person's own copy, known not to work                 warn, and offer the pinned copy in one click
    no copy at all                                           install the pinned copy

Nothing here runs at import, and when the list is missing, unreadable or offline, Form Studio works as before.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import ed25519
from . import lock as _lock

SCHEMA = 1
URL = "https://raw.githubusercontent.com/kaizensx/form-studio-modules/compat/compat.json"
# The Ed25519 public key the list is signed with (hex). Empty until the owner sets one (scripts/compat/keygen.py);
# while it is empty the SHA-256 is checked and a signature, if present, is not required. FORM_COMPAT_PUBKEY overrides.
PUBKEY = ""
VERDICTS = ("works", "not_working", "untested")
DAY = 24 * 3600
TIMEOUT_S = 5.0
SMOKE_S = 5.0
_lockobj = threading.Lock()
_busy: set = set()


class CompatError(RuntimeError):
    pass


# ---- reading ------------------------------------------------------------------------------------------------------

def _s(v) -> str:
    return v if isinstance(v, str) else ("" if v is None else str(v))


def parse(data) -> dict:
    """The list in a shape this reader relies on. Unknown fields are ignored and unknown verdicts read as untested;
    anything that is not a list of entries raises CompatError."""
    if isinstance(data, (bytes, bytearray)):
        data = data.decode("utf-8")
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError as e:
            raise CompatError(f"The compatibility list is not JSON: {e}") from None
    if not isinstance(data, dict):
        raise CompatError("The compatibility list is not an object.")
    try:
        schema = int(data.get("schema", 0))
    except (TypeError, ValueError):
        schema = 0
    if schema < 1:
        raise CompatError("The compatibility list has no schema number.")
    entries = []
    for e in data.get("entries") or []:
        if not isinstance(e, dict) or not e.get("program") or not e.get("version"):
            continue
        v = _s(e.get("verdict"))
        entries.append({"program": _s(e["program"]), "version": _s(e["version"]), "platform": _s(e.get("platform")),
                        "app": _s(e.get("app")), "verdict": v if v in VERDICTS else "untested",
                        "date": _s(e.get("date")), "step": _s(e.get("step")), "message": _s(e.get("message")),
                        "last_good": _s(e.get("last_good"))})
    programs = {}
    for k, p in (data.get("programs") or {}).items():
        if isinstance(p, dict):
            programs[_s(k)] = {"label": _s(p.get("label")),
                               "pinned": {_s(a): _s(v) for a, v in (p.get("pinned") or {}).items()},
                               "latest": _s(p.get("latest"))}
    fs = data.get("form_studio") if isinstance(data.get("form_studio"), dict) else {}
    return {"schema": schema, "generated": _s(data.get("generated")), "run_url": _s(data.get("run_url")),
            "form_studio": {k: _s(fs.get(k)) for k in ("stable", "previous_stable", "dev")},
            "apps": [a for a in (data.get("apps") or []) if isinstance(a, dict)],
            "programs": programs, "entries": entries,
            "history": [h for h in (data.get("history") or []) if isinstance(h, dict)]}


def verify(body: bytes, sha_text: str, sig: bytes | None = None, pubkey: str | None = None) -> None:
    """Raise CompatError unless body has the published SHA-256 and, when a public key is configured, a valid
    Ed25519 signature."""
    want = (sha_text or "").strip().split()[0].lower() if (sha_text or "").strip() else ""
    got = hashlib.sha256(body).hexdigest()
    if not want:
        raise CompatError("The compatibility list came without its SHA-256.")
    if want != got:
        raise CompatError(f"The compatibility list does not match its SHA-256 ({got} is not {want}).")
    key = (pubkey if pubkey is not None else (os.environ.get("FORM_COMPAT_PUBKEY") or PUBKEY)).strip()
    if key:
        if not sig:
            raise CompatError("The compatibility list is not signed, and this Form Studio expects a signature.")
        try:
            raw_sig = bytes.fromhex(sig.decode("ascii").strip()) if len(sig) != 64 else sig
            ok = ed25519.verify(bytes.fromhex(key), body, raw_sig)
        except (ValueError, UnicodeDecodeError):
            ok = False
        if not ok:
            raise CompatError("The compatibility list's signature does not verify.")


def app_key(version: str | None = None) -> str:
    """The key this Form Studio's verdicts are filed under: its version, or "dev" for a development build."""
    if version is None:
        from .. import __version__ as version
    v = (version or "").strip()
    return "dev" if ("dev" in v or not v) else v


def verdict(doc: dict | None, aid: str, version: str, plat: str | None = None, app: str | None = None) -> dict:
    """The watch's verdict on `version` of program `aid` for this Form Studio on this platform. A version the list
    does not have, or a list that is missing, is untested: never a pass that did not run."""
    plat = plat or _lock.platform_key()
    app = app or app_key()
    out = {"verdict": "untested", "version": version, "date": "", "step": "", "message": "", "last_good": "",
           "app": app, "known": False}
    if not doc or not version:
        return out
    for e in doc.get("entries", []):
        if e["program"] == aid and e["platform"] == plat and e["app"] == app and _same(e["version"], version):
            return {**out, **{k: e[k] for k in ("verdict", "date", "step", "message", "last_good")}, "known": True}
    goods = [e for e in doc.get("entries", []) if e["program"] == aid and e["platform"] == plat and e["app"] == app
             and e.get("last_good")]
    if goods:
        out["last_good"] = goods[-1]["last_good"]
    return out


def _vt(v: str) -> tuple:
    import re
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def _same(a: str, b: str) -> bool:
    """1.2.3 and "OrcaSlicer 1.2.3" and 01.02.03 are one version: compare the numbers."""
    return bool(_vt(a)) and _vt(a) == _vt(b)


# ---- fetching -----------------------------------------------------------------------------------------------------

def url() -> str:
    return os.environ.get("FORM_COMPAT_URL", "").strip() or URL


def enabled(cfg: dict | None) -> bool:
    """Off with the update check's switches ([updates] check = false, FORM_NO_UPDATE_CHECK=1) or FORM_NO_COMPAT_CHECK."""
    if os.environ.get("FORM_NO_COMPAT_CHECK", "").strip() not in ("", "0", "false", "no"):
        return False
    try:
        from .. import updates
        return updates.enabled(cfg)
    except Exception:                                   # noqa: BLE001
        return True


def _get(u: str, optional: bool = False) -> bytes | None:
    p = urllib.parse.urlsplit(u)
    if p.scheme == "file":
        f = Path(urllib.request.url2pathname(p.path))
        if not f.is_file():
            if optional:
                return None
            raise CompatError(f"{f.name} is not there.")
        return f.read_bytes()
    if p.scheme != "https":
        raise CompatError(f"The compatibility list must come over https:// or file://, not {u}.")
    req = urllib.request.Request(u, headers={"User-Agent": "form-studio"})
    from .. import net                                  # the system's certificates, a company CA, the proxy
    try:
        with net.urlopen(req, timeout=TIMEOUT_S) as r:                  # https, checked below
            return r.read(8 << 20)
    except urllib.error.HTTPError as e:
        if optional and e.code == 404:
            return None
        raise CompatError(f"The compatibility list answered {e.code}.") from None
    except (urllib.error.URLError, OSError) as e:
        if net.is_tls_failure(e):
            raise CompatError(net.tls_message(p.netloc)) from None
        raise CompatError(f"The compatibility list could not be reached ({getattr(e, 'reason', e)}).") from None


def cache_dir(cfg: dict | None = None) -> Path:
    from . import apps
    return apps.root(cfg) / ".compat"


def cached(cfg: dict | None = None) -> dict | None:
    """The list as last fetched and verified, with "fetched" (seconds since the epoch), or None."""
    d = cache_dir(cfg)
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        body = (d / "compat.json").read_bytes()
        if hashlib.sha256(body).hexdigest() != meta.get("sha256"):
            return None
        doc = parse(body)
    except (OSError, ValueError, CompatError):
        return None
    doc["fetched"] = float(meta.get("fetched") or 0)
    return doc


def fetch(cfg: dict | None = None, force: bool = False, now: float | None = None) -> dict | None:
    """The list, fetched when the cached one is a day old (or force), verified and cached. Offline or broken: the
    cached one (or None); never raises."""
    now = time.time() if now is None else now
    have = cached(cfg)
    if have and not force and now - have.get("fetched", 0) < DAY:
        return have
    if not enabled(cfg):
        return have
    try:
        u = url()
        body = _get(u)
        sha = _get(u + ".sha256").decode("ascii", "replace")
        sig = _get(u + ".sig", optional=True)
        verify(body, sha, sig)
        doc = parse(body)
    except CompatError:
        if have:                                        # tried today: do not ask again until tomorrow
            _write_meta(cfg, have, now)
        return have
    d = cache_dir(cfg)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / "compat.json.part"
    tmp.write_bytes(body)
    tmp.replace(d / "compat.json")
    (d / "meta.json").write_text(json.dumps({"fetched": now, "sha256": hashlib.sha256(body).hexdigest(),
                                             "url": u, "signed": bool(sig)}), encoding="utf-8")
    doc["fetched"] = now
    return doc


def _write_meta(cfg, have: dict, now: float) -> None:
    d = cache_dir(cfg)
    try:
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        meta["fetched"] = now
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    except (OSError, ValueError):
        pass


def current(cfg: dict | None = None, background: bool = True) -> dict | None:
    """The cached list now; when it is a day old, a fetch starts in the background (once per process at a time)."""
    have = cached(cfg)
    if have and time.time() - have.get("fetched", 0) < DAY:
        return have
    if not background:
        return fetch(cfg)
    if enabled(cfg):
        with _lockobj:
            if "fetch" not in _busy:
                _busy.add("fetch")

                def run():
                    try:
                        fetch(cfg)
                    finally:
                        with _lockobj:
                            _busy.discard("fetch")
                threading.Thread(target=run, name="compat-fetch", daemon=True).start()
    return have


# ---- deciding -----------------------------------------------------------------------------------------------------

def decide(aid: str, doc: dict | None, own_version: str = "", own_path: str = "", pinned_installed: bool = False,
           smoke=None, plat: str | None = None, app: str | None = None) -> dict:
    """What to do about program `aid`. smoke(aid, path) -> (ok, message) runs for an own copy the list does not know;
    without it the answer is "check_own". Returns {"action", "verdict", "text"}:
        use_own          the person's copy runs; nothing is downloaded
        check_own        the person's copy is not on the list and has not been tried yet
        offer_pinned     the person's copy is known not to work (or failed the local test): warn, offer the pinned one
        use_pinned       Form Studio's own tested copy is installed and runs
        install_pinned   nothing is installed: install the pinned copy"""
    if own_path:
        v = verdict(doc, aid, own_version, plat, app)
        if v["verdict"] == "works":
            return {"action": "use_own", "verdict": v,
                    "text": f"Your copy ({own_version}) is known to work with this Form Studio"
                            + (f" (checked {v['date'][:10]})." if v["date"] else ".")}
        if v["verdict"] == "not_working":
            why = f"{v['step']}: {v['message']}" if v["step"] else v["message"]
            return {"action": "offer_pinned", "verdict": v,
                    "text": f"Your copy ({own_version}) does not work with this Form Studio"
                            + (f" ({why})" if why else "") + ". Use the tested copy instead."
                            + (f" Last version known to work: {v['last_good']}." if v["last_good"] else "")}
        if smoke is None:
            return {"action": "check_own", "verdict": v,
                    "text": f"Your copy ({own_version or 'version not reported'}) has not been tested with this "
                            "Form Studio yet; a short local test runs before it is used."}
        ok, msg = smoke(aid, own_path)
        if ok:
            return {"action": "use_own", "verdict": {**v, "local": "passed"},
                    "text": f"Your copy ({own_version or 'version not reported'}) passed a local test here."}
        return {"action": "offer_pinned", "verdict": {**v, "local": "failed", "message": msg},
                "text": f"Your copy ({own_version or 'version not reported'}) failed a local test ({msg}). "
                        "Use the tested copy instead."}
    if pinned_installed:
        return {"action": "use_pinned", "verdict": verdict(doc, aid, _lock.app_version(aid), plat, app),
                "text": "Form Studio's tested copy runs."}
    return {"action": "install_pinned", "verdict": verdict(doc, aid, _lock.app_version(aid), plat, app),
            "text": "Install the version Form Studio was tested with."}


def summary(v: dict) -> str:
    """One line for Settings › Modules."""
    if v["verdict"] == "works":
        return f"Works with this Form Studio · checked {v['date'][:10]}" if v["date"] else "Works with this Form Studio"
    if v["verdict"] == "not_working":
        return "Not working with this Form Studio" + (f" · {v['step']}" if v["step"] else "") + \
            (f" · last good {v['last_good']}" if v["last_good"] else "")
    return "Not tested yet with this Form Studio"


# ---- the short local test -----------------------------------------------------------------------------------------

CUBE = """solid c
facet normal 0 0 -1
outer loop
vertex 0 0 0
vertex 10 10 0
vertex 10 0 0
endloop
endfacet
facet normal 0 0 -1
outer loop
vertex 0 0 0
vertex 0 10 0
vertex 10 10 0
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 0 0 5
vertex 10 0 5
vertex 10 10 5
endloop
endfacet
facet normal 0 0 1
outer loop
vertex 0 0 5
vertex 10 10 5
vertex 0 10 5
endloop
endfacet
facet normal 0 -1 0
outer loop
vertex 0 0 0
vertex 10 0 0
vertex 10 0 5
endloop
endfacet
facet normal 0 -1 0
outer loop
vertex 0 0 0
vertex 10 0 5
vertex 0 0 5
endloop
endfacet
facet normal 1 0 0
outer loop
vertex 10 0 0
vertex 10 10 0
vertex 10 10 5
endloop
endfacet
facet normal 1 0 0
outer loop
vertex 10 0 0
vertex 10 10 5
vertex 10 0 5
endloop
endfacet
facet normal 0 1 0
outer loop
vertex 10 10 0
vertex 0 10 0
vertex 0 10 5
endloop
endfacet
facet normal 0 1 0
outer loop
vertex 10 10 0
vertex 0 10 5
vertex 10 10 5
endloop
endfacet
facet normal -1 0 0
outer loop
vertex 0 10 0
vertex 0 0 0
vertex 0 0 5
endloop
endfacet
facet normal -1 0 0
outer loop
vertex 0 10 0
vertex 0 0 5
vertex 0 10 5
endloop
endfacet
endsolid c
"""


def _run(cmd: list, timeout: float, cwd: str | None = None, env: dict | None = None) -> tuple[int, str]:
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=timeout, cwd=cwd,
                       stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", env=env)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def quick_smoke(aid: str, exe: str, cfg: dict | None = None, budget: float = SMOKE_S) -> tuple[bool, str]:
    """A short test of a copy the list does not know, within `budget` seconds: a tiny slice; kicad-cli's version and a
    tiny DRC; a tiny render or script. (ok, message). Running out of time is not a pass."""
    t0 = time.time()
    left = lambda: max(0.5, budget - (time.time() - t0))           # noqa: E731
    try:
        with tempfile.TemporaryDirectory(prefix="form-smoke-") as d:
            w = Path(d)
            if aid.startswith("slicer."):
                from .. import config, slicer
                kind = aid.split(".", 1)[1]
                if not slicer.adapter(kind).version(exe):
                    return False, "it did not report a version"
                c = json.loads(json.dumps(cfg or config.load()))
                c.setdefault("slicer", {})["kind"] = kind
                c["slicer"].setdefault(kind, {})
                if isinstance(c["slicer"][kind], dict):
                    c["slicer"][kind]["app"] = exe
                if kind == "bambu":
                    c["slicer"]["app"] = exe
                from . import apps
                with apps.without_pinned():
                    res = slicer.resolve(c)
                if not res.get("available"):
                    return False, res.get("reason", "it could not be set up")[:200]
                (w / "cube.stl").write_text(CUBE, encoding="ascii")
                info = slicer.slice_stl(res, w / "cube.stl", w / "out", timeout=left())
                ok = bool(info.get("layers")) or bool(info.get("gcode"))
                return ok, "a tiny slice worked" if ok else "the slice made no layers"
            if aid == "kicad":
                from ..board import kicad, kicad_cli
                code, out = _run([exe, "--version"], left())
                if code:
                    return False, "kicad-cli --version failed"
                pcb = kicad.write_fixture(w / "t.kicad_pcb")
                r = kicad_cli.drc(exe, pcb, w / "drc")
                return bool(r.get("ran")), "version and a tiny DRC worked" if r.get("ran") else r.get("error", "DRC failed")
            if aid == "openscad":
                (w / "t.scad").write_text("cube([2, 2, 2]);\n", encoding="ascii")
                code, out = _run([exe, "-o", str(w / "t.stl"), str(w / "t.scad")], left(), cwd=d)
                ok = code == 0 and (w / "t.stl").is_file()
                return ok, "a tiny render worked" if ok else out.strip()[-200:]
            if aid == "blender":
                code, out = _run([exe, "-b", "--factory-startup", "-noaudio", "--python-expr",
                                  "import bpy; print('FORM_OK', bpy.app.version_string)"], left())
                return "FORM_OK" in out, "it started and ran a script" if "FORM_OK" in out else out.strip()[-200:]
            if aid == "freecad":
                (w / "t.py").write_text("import FreeCAD, Part\nprint('FORM_OK', Part.makeBox(1, 1, 1).Volume)\n", encoding="utf-8")
                from ..cad_bridges import headless_freecad
                code, out = _run([headless_freecad(exe), str(w / "t.py")], left(), cwd=d)
                return "FORM_OK" in out, "it ran a script" if "FORM_OK" in out else out.strip()[-200:]
            if aid == "freerouting":
                from ..board import specctra
                java = specctra._java(exe, cfg) if exe.lower().endswith(".jar") else None
                cmd = ([java or "java", "-jar", exe] if exe.lower().endswith(".jar") else [exe]) + ["-help"]
                code, out = _run(cmd, left(), env=specctra.quiet_env())     # no window, no Dock icon
                return bool(out.strip()), "it started" if out.strip() else "it printed nothing"
    except subprocess.TimeoutExpired:
        return False, f"it did not finish within {budget:g} s"
    except Exception as e:                              # noqa: BLE001 (a broken copy must not break the page)
        return False, f"{type(e).__name__}: {e}"[:200]
    return False, "no local test for this program"


def smoke_cached(aid: str, path: str, version: str, cfg: dict | None = None, run: bool = True) -> tuple[bool, str] | None:
    """The local test's result for this copy, from the cache; with run, a test starts in the background when there is
    none (the next look at the page has the answer). None while it runs or was never run."""
    key = f"{aid}|{path}|{version}"
    f = cache_dir(cfg) / "smoke.json"
    try:
        seen = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seen = {}
    if key in seen:
        return bool(seen[key]["ok"]), seen[key]["message"]
    if not run:
        return None
    with _lockobj:
        if key in _busy:
            return None
        _busy.add(key)

    def go():
        try:
            ok, msg = quick_smoke(aid, path, cfg)
            try:
                cur = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                cur = {}
            cur[key] = {"ok": ok, "message": msg, "date": time.strftime("%Y-%m-%d")}
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(cur, indent=1), encoding="utf-8")
        finally:
            with _lockobj:
                _busy.discard(key)
    threading.Thread(target=go, name=f"compat-smoke-{aid}", daemon=True).start()
    return None


def row(aid: str, cfg: dict | None, own: dict | None, pinned_installed: bool, run_smoke: bool = True) -> dict:
    """What Settings › Modules shows about a program: the verdict for the copy that runs, and the decision."""
    doc = current(cfg)
    pv = _lock.app_version(aid)
    own_path = (own or {}).get("path_full") or ""
    own_version = (own or {}).get("version") or ""

    tried = None
    if own_path and verdict(doc, aid, own_version)["verdict"] == "untested":
        tried = smoke_cached(aid, own_path, own_version, cfg, run=run_smoke)
    d = decide(aid, doc, own_version, own_path, pinned_installed,
               smoke=(lambda a, p: tried) if tried is not None else None)
    pinned = verdict(doc, aid, pv) if pv else None
    return {"action": d["action"], "text": d["text"], "own": d["verdict"] if own_path else None,
            "pinned": pinned, "pinned_text": summary(pinned) if pinned else "",
            "listed": bool(doc), "generated": (doc or {}).get("generated", "")}
