"""Updating the packaged app itself: download in the background, check, apply on restart, roll back in one click.

    start_download(cfg, info)   a background job: the release asset for this machine, resumable, its SHA-256 checked
                                against the release's SHA256SUMS (no SHA256SUMS: refused), unpacked into a staging
                                folder, its signature checked when it carries one
    status(cfg)                 the job, a pending update, the previous version kept for rollback
    apply(cfg, busy)            on the person's click and never mid-job: writes a small helper that waits for this
                                process to end, keeps the running copy as the previous version, puts the new one in
                                its place and starts it. Returns the helper; the app then quits.
    rollback(cfg, busy)         the same helper, the other way round: the previous version goes back in place

    <data>/.updates/<version>/download/<asset>(.part)      the download (kept while it is resumable)
    <data>/.updates/<version>/staged/                       the unpacked new version
    <data>/.updates/previous/<version>/                     the version before the last update, for rollback
    <data>/.updates/pending.json, previous.json             what is waiting, what can be rolled back to

Signatures: on macOS `codesign --verify --deep --strict` (and, for a Developer ID signature, `spctl --assess`); on
Windows the Authenticode status of the executable (PowerShell Get-AuthenticodeSignature). A signature that is there and
does not verify refuses the update. An artifact that carries none is accepted on its SHA-256 alone and the status says
"not signed": signing needs the owner's certificates (the release workflow's codesign and notarize steps and a Windows
Authenticode step), which are not set up. Linux tarballs carry no signature; the SHA-256 is the check. A running copy
that is itself signed (Developer ID or Authenticode, and valid) never takes an unsigned update: once releases are
signed, an unsigned download is refused rather than trusted on its checksum.

Where downloads come from: only https URLs under https://github.com/kaizensx/form-studio/releases/ and GitHub's asset
hosts it redirects to (objects.githubusercontent.com, release-assets.githubusercontent.com), checked before the request
and again on the address the request ended at (allowed_url). A file:// URL is accepted only when FORM_UPDATE_TEST_FILES=1
(the tests). SHA256SUMS comes from the same release, so the checksum proves the download is whole and is the file the
release lists, not who made the release: that is what signing is for, and the real fix.

Stale state: pending.json and previous.json name the version they were made by or for. When the running version is not
that one (the app was replaced by hand, say), they are cleared with the staged copy (reconcile), so an update or a
rollback is never offered from another installation's state.

Only the packaged app updates itself this way. A source checkout or a pip/uv install keeps its upgrade command
(form/updates.py upgrade_command) and rolls back with git or the package manager.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from . import updates

CHUNK = 1 << 20
_jobs: dict[str, "DownloadJob"] = {}
_lock = threading.Lock()


class UpdateError(RuntimeError):
    pass


def root(cfg: dict) -> Path:
    return Path(cfg["data"]["dir"]).expanduser() / ".updates"


def current_location() -> Path | None:
    """What an update replaces: the .app bundle (macOS) or the folder that holds the program (Windows, Linux)."""
    if not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    for p in exe.parents:
        if p.suffix == ".app":
            return p
    return exe.parent


def _read(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


RELEASE_PATH = "/kaizensx/form-studio/releases/"
ASSET_HOSTS = ("objects.githubusercontent.com", "release-assets.githubusercontent.com")
TEST_FILES_ENV = "FORM_UPDATE_TEST_FILES"


def allowed_url(url: str) -> bool:
    """An update's download or SHA256SUMS may come only from this repository's releases on GitHub (or the asset hosts
    GitHub redirects a release download to); file:// only under FORM_UPDATE_TEST_FILES=1."""
    import urllib.parse
    u = urllib.parse.urlsplit(url or "")
    if u.scheme == "file":
        return os.environ.get(TEST_FILES_ENV, "").strip() == "1"
    if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
        return False
    host = (u.hostname or "").lower()
    if host == "github.com":
        return u.path.startswith(RELEASE_PATH)
    return host in ASSET_HOSTS


def _open(url: str, offset: int = 0):
    if not allowed_url(url):
        raise UpdateError(f"Updates come only from Form Studio's releases on GitHub; refused {url[:120]}")
    if url.startswith("file://"):
        p = Path(urllib.request.url2pathname(url[7:]))
        f = open(p, "rb")
        if offset:
            f.seek(offset)
        return f, offset > 0
    from . import net
    h = {"User-Agent": "form-studio"}
    if offset:
        h["Range"] = f"bytes={offset}-"
    r = net.urlopen(urllib.request.Request(url, headers=h), timeout=60)
    end = r.geturl() if hasattr(r, "geturl") else url
    if end and not allowed_url(end):                  # redirected somewhere else: read nothing from it
        r.close()
        raise UpdateError(f"The download was redirected outside GitHub's release hosts; refused {end[:120]}")
    return r, offset > 0 and getattr(r, "status", 200) == 206


def sums(text: str) -> dict:
    """SHA256SUMS ("<hex>  <name>" per line) as {name: hex}."""
    out = {}
    for line in (text or "").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and len(parts[0]) == 64:
            out[parts[-1].lstrip("*")] = parts[0].lower()
    return out


def download(url: str, dest: Path, sha256: str, io=None) -> Path:
    """The file at url as dest, resumable, kept only when its SHA-256 is `sha256`."""
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and _sha(dest) == sha256:
        return dest
    have = part.stat().st_size if part.is_file() else 0
    h = hashlib.sha256()
    stream, resumed = _open(url, have)
    mode = "wb"
    if resumed:
        with open(part, "rb") as f:
            for b in iter(lambda: f.read(CHUNK), b""):
                h.update(b)
        mode = "ab"
    got = have if resumed else 0
    with stream as r, open(part, mode) as f:
        while True:
            if io is not None and io.cancelled():
                raise UpdateError("cancelled")
            b = r.read(CHUNK)
            if not b:
                break
            f.write(b)
            h.update(b)
            got += len(b)
            if io is not None:
                io.progress(got)
    if h.hexdigest() != sha256:
        part.unlink(missing_ok=True)
        raise UpdateError(f"{dest.name} does not match its SHA-256 in the release's SHA256SUMS; it was deleted.")
    part.replace(dest)
    return dest


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def unpack(archive: Path, dest: Path) -> Path:
    """Into dest; returns what replaces the current copy (the .app, or the folder with the program)."""
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    n = archive.name.lower()
    if n.endswith(".zip"):
        if sys.platform == "darwin" and shutil.which("ditto"):       # keeps the bundle's links and signature
            subprocess.run(["ditto", "-x", "-k", str(archive), str(dest)], check=True, capture_output=True, timeout=900)
        else:
            with zipfile.ZipFile(archive) as z:
                for m in z.infolist():
                    if m.filename.startswith(("/", "\\")) or ".." in Path(m.filename).parts:
                        raise UpdateError(f"{archive.name} names {m.filename}, outside its folder; refused.")
                z.extractall(dest)
    elif n.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive, "r:gz") as t:
            t.extractall(dest, filter="data")
    else:
        raise UpdateError(f"Form Studio cannot unpack {archive.name}.")
    apps = [p for p in dest.iterdir() if p.suffix == ".app"]
    if apps:
        return apps[0]
    kids = [p for p in dest.iterdir() if not p.name.startswith(".")]
    return kids[0] if len(kids) == 1 and kids[0].is_dir() else dest


def signature(target: Path) -> dict:
    """{"signed", "valid", "kind", "text"} for the unpacked update."""
    if sys.platform == "darwin" and target.suffix == ".app":
        r = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(target)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
        if "not signed" in (r.stderr or ""):
            return {"signed": False, "valid": False, "kind": "", "text": "Not signed."}
        d = subprocess.run(["codesign", "-dv", str(target)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        info = d.stderr or ""
        kind = "adhoc" if "Signature=adhoc" in info else "developer-id" if "Authority=Developer ID" in info else "other"
        ok = r.returncode == 0
        if ok and kind == "developer-id":
            s = subprocess.run(["spctl", "--assess", "--type", "execute", str(target)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=120)
            ok = s.returncode == 0
        return {"signed": kind != "adhoc", "valid": ok, "kind": kind,
                "text": {"adhoc": "Not signed with a developer certificate (an ad-hoc signature only).",
                         "developer-id": "Signed and notarized." if ok else "Its signature does not verify."}.get(
                             kind, "Signed." if ok else "Its signature does not verify.")}
    if sys.platform.startswith("win"):
        exes = sorted(target.glob("*.exe"))
        if not exes:
            return {"signed": False, "valid": False, "kind": "", "text": "No program found to check."}
        r = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"(Get-AuthenticodeSignature -FilePath '{exes[0]}').Status"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        st = (r.stdout or "").strip()
        if st == "NotSigned" or not st:
            return {"signed": False, "valid": False, "kind": "", "text": "Not signed."}
        return {"signed": True, "valid": st == "Valid", "kind": "authenticode",
                "text": "Signed." if st == "Valid" else f"Its signature is {st}."}
    return {"signed": False, "valid": False, "kind": "", "text": "Linux builds carry no signature; the SHA-256 is checked."}


def running_signature() -> dict | None:
    """The running packaged copy's own signature (signature() of current_location()), None for a source or tool
    install."""
    loc = current_location()
    if loc is None:
        return None
    try:
        return signature(loc)
    except (OSError, subprocess.SubprocessError):
        return None


def acceptable(sig: dict, running: dict | None = None) -> bool:
    """A signature that is there must verify. None at all is accepted on the SHA-256 alone, unless the running copy
    is itself validly signed: a signed copy never takes an unsigned update."""
    if sig.get("signed"):
        return bool(sig.get("valid"))
    return not (running and running.get("signed") and running.get("valid"))


class DownloadJob:
    def __init__(self, cfg: dict, info: dict):
        self.id = secrets.token_hex(5)
        self.cfg, self.info = cfg, info
        self.state, self.message, self.got, self.total = "running", "", 0, int((info.get("download") or {}).get("size") or 0)
        self._cancel = threading.Event()

    def cancelled(self):
        return self._cancel.is_set()

    def cancel(self):
        self._cancel.set()

    def progress(self, got):
        self.got = got

    def public(self) -> dict:
        return {"id": self.id, "state": self.state, "message": self.message, "got": self.got, "total": self.total,
                "version": self.info.get("latest", "")}

    def run(self):
        try:
            self.message = prepare(self.cfg, self.info, self)["text"]
            self.state = "done"
        except Exception as e:                           # noqa: BLE001
            self.state = "cancelled" if self._cancel.is_set() else "failed"
            self.message = str(e) if not isinstance(e, OSError) else f"{type(e).__name__}: {e}"


def prepare(cfg: dict, info: dict, io=None) -> dict:
    """Download, check, unpack and record the update in `info` (updates.check's answer)."""
    v = info.get("latest") or ""
    dl = info.get("download") or {}
    if not info.get("available") or not dl.get("name") or not dl.get("url"):
        raise UpdateError("There is no download of a newer version for this computer.")
    if not info.get("sums_url"):
        raise UpdateError("This release has no SHA256SUMS, so its download cannot be checked. Nothing was kept.")
    raw = _open(info["sums_url"])[0]
    with raw as r:
        want = sums(r.read().decode("utf-8", "replace")).get(dl["name"])
    if not want:
        raise UpdateError(f"The release's SHA256SUMS has no line for {dl['name']}. Nothing was kept.")
    base = root(cfg) / updates_safe(v)
    got = download(dl["url"], base / "download" / dl["name"], want, io)
    target = unpack(got, base / "staged")
    sig = signature(target)
    if not acceptable(sig, running_signature()):
        shutil.rmtree(base / "staged", ignore_errors=True)
        if not sig.get("signed"):
            raise UpdateError(f"This copy of Form Studio is signed and the update is not ({sig['text']}). It was "
                              "not kept.")
        raise UpdateError(f"The update's signature does not verify ({sig['text']}). It was not kept.")
    rec = {"version": v, "staged": str(target), "sha256": want, "asset": dl["name"], "signature": sig,
           "ts": time.time(), "from": updates.__version__, "notes": (info.get("release") or {}).get("notes", "")}
    (root(cfg) / "pending.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    try:
        (got).unlink()                                   # unpacked and checked: the archive is not needed
    except OSError:
        pass
    return {**rec, "text": f"Form Studio {v} is ready. It is put in place when you restart."}


def updates_safe(v: str) -> str:
    return "".join(c if c.isalnum() or c in "._-" else "_" for c in v) or "next"


def start_download(cfg: dict, info: dict | None = None) -> DownloadJob:
    with _lock:
        for j in _jobs.values():
            if j.state == "running":
                return j
        info = info or updates.check(cfg)
        job = DownloadJob(cfg, info)
        _jobs[job.id] = job
    threading.Thread(target=job.run, daemon=True, name="form-update-download").start()
    return job


def reconcile(cfg: dict) -> list[str]:
    """Clear update state that another version left behind: a pending update made by a different running version (or
    for the version already running), and a rollback record whose replacement is not the running version (the app
    was replaced by hand since): neither the version it kept nor the one that replaced it is running. Returns what was
    cleared."""
    here, out = updates.__version__, []
    pend_p, prev_p = root(cfg) / "pending.json", root(cfg) / "previous.json"
    pend = _read(pend_p)
    if pend is not None and (pend.get("from") != here or pend.get("version") == here):
        staged = Path(pend.get("staged") or "")
        v = updates_safe(str(pend.get("version") or ""))
        if staged.parts and (root(cfg) / v) in staged.parents:
            shutil.rmtree(root(cfg) / v, ignore_errors=True)
        pend_p.unlink(missing_ok=True)
        out.append("pending")
    prev = _read(prev_p)
    # written by apply/rollback with this version as "version" until the restart, then read with it as "replaced_by"
    if prev is not None and here not in (prev.get("replaced_by"), prev.get("version")):
        prev_p.unlink(missing_ok=True)                   # the kept folder stays on disk; it is only no longer offered
        out.append("previous")
    return out


def status(cfg: dict) -> dict:
    reconcile(cfg)
    job = next((j for j in reversed(list(_jobs.values()))), None)
    pend = _read(root(cfg) / "pending.json")
    if pend and not Path(pend.get("staged", "")).exists():
        pend = None
    prev = _read(root(cfg) / "previous.json")
    if prev and not Path(prev.get("folder", "")).exists():
        prev = None
    loc = current_location()
    return {"job": job.public() if job else None, "pending": pend, "previous": prev, "packaged": loc is not None,
            "location": str(loc) if loc else "", "kind": updates.install_kind()}


# ---- putting it in place --------------------------------------------------------------------------------------

def _posix_script(pid: int, current: Path, new: Path, keep: Path, launch: str) -> str:
    q = lambda p: "'" + str(p).replace("'", "'\\''") + "'"   # noqa: E731
    return "\n".join([
        "#!/bin/sh",
        "# Form Studio's update helper: waits for the app to close, swaps the copies, starts the app again.",
        f"while kill -0 {pid} 2>/dev/null; do sleep 0.5; done",
        f"mkdir -p {q(keep.parent)}",
        f"rm -rf {q(keep)}",
        f"mv {q(current)} {q(keep)} || exit 1",
        f"if ! mv {q(new)} {q(current)}; then mv {q(keep)} {q(current)}; exit 1; fi",
        launch,
        ""])


def _win_script(pid: int, current: Path, new: Path, keep: Path, launch: str) -> str:
    return "\r\n".join([
        "@echo off",
        "rem Form Studio's update helper: waits for the app to close, swaps the copies, starts the app again.",
        ":wait",
        f'tasklist /FI "PID eq {pid}" 2>NUL | find "{pid}" >NUL && (timeout /t 1 /nobreak >NUL & goto wait)',
        f'if exist "{keep}" rmdir /S /Q "{keep}"',
        f'if not exist "{keep.parent}" mkdir "{keep.parent}"',
        f'move "{current}" "{keep}" || exit /b 1',
        f'move "{new}" "{current}" || (move "{keep}" "{current}" & exit /b 1)',
        launch,
        ""])


def helper(cfg: dict, current: Path, new: Path, keep: Path, pid: int | None = None) -> Path:
    """Write the swap helper for this platform and return its path (not started)."""
    pid = pid or os.getpid()
    d = root(cfg)
    d.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        exe = current / Path(sys.executable).name
        p = d / "apply-update.cmd"
        p.write_text(_win_script(pid, current, new, keep, f'start "" "{exe}"'), encoding="utf-8")
    else:
        if current.suffix == ".app":
            launch = f"open '{current}'"
        else:
            launch = f"'{current / Path(sys.executable).name}' >/dev/null 2>&1 &"
        p = d / "apply-update.sh"
        p.write_text(_posix_script(pid, current, new, keep, launch), encoding="utf-8")
        p.chmod(0o755)
    return p


def _spawn(script: Path) -> None:
    if sys.platform.startswith("win"):
        subprocess.Popen(["cmd", "/c", str(script)], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) |
                         getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0),
                         close_fds=True)
    else:
        subprocess.Popen(["/bin/sh", str(script)], start_new_session=True, close_fds=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def apply(cfg: dict, busy: str = "", start: bool = True) -> dict:
    if busy:
        raise UpdateError(f"Not now: {busy}. The update is put in place when that has finished and you restart.")
    reconcile(cfg)
    pend = _read(root(cfg) / "pending.json")
    loc = current_location()
    if not pend or not Path(pend.get("staged", "")).exists():
        raise UpdateError("No update is waiting.")
    if loc is None:
        raise UpdateError("Only the packaged app updates itself; this copy uses its upgrade command.")
    keep = root(cfg) / "previous" / updates_safe(updates.__version__)
    script = helper(cfg, loc, Path(pend["staged"]), keep)
    (root(cfg) / "previous.json").write_text(json.dumps({"version": updates.__version__, "folder": str(keep),
                                                         "replaced_by": pend["version"], "ts": time.time()}),
                                             encoding="utf-8")
    (root(cfg) / "pending.json").unlink(missing_ok=True)
    if start:
        _spawn(script)
    return {"restart": True, "script": str(script), "version": pend["version"]}


def rollback(cfg: dict, busy: str = "", start: bool = True) -> dict:
    if busy:
        raise UpdateError(f"Not now: {busy}.")
    reconcile(cfg)
    prev = _read(root(cfg) / "previous.json")
    loc = current_location()
    if not prev or not Path(prev.get("folder", "")).exists():
        raise UpdateError("There is no earlier version kept to go back to.")
    if loc is None:
        raise UpdateError("Only the packaged app rolls back this way; a source checkout uses git.")
    old = Path(prev["folder"])
    keep = root(cfg) / "previous" / updates_safe(updates.__version__)
    if keep == old:
        keep = keep.with_name(keep.name + "-rolled-back")
    script = helper(cfg, loc, old, keep)
    (root(cfg) / "previous.json").write_text(json.dumps({"version": updates.__version__, "folder": str(keep),
                                                         "replaced_by": prev["version"], "ts": time.time(),
                                                         "rollback": True}), encoding="utf-8")
    if start:
        _spawn(script)
    return {"restart": True, "script": str(script), "version": prev["version"]}


def busy_reason(st) -> str:
    """Why an update must wait: a build or study running, an install running. "" when nothing is."""
    try:
        if any(j.get("state") in ("running", "queued") for j in list(st.jobs.values())):
            return "a design is building"
    except Exception:                                    # noqa: BLE001
        pass
    try:
        if any(j.state == "running" for j in st.setup_app.installer.jobs.values()):
            return "an install is running"
    except Exception:                                    # noqa: BLE001
        pass
    return ""
