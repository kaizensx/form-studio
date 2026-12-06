"""Updating the packaged app itself: download in the background, check, apply on restart, roll back in one click.

    start_download(cfg, info)   a background job: the release asset for this machine, resumable, its SHA-256 checked
                                against the release's SHA256SUMS (no SHA256SUMS: refused), unpacked into a staging
                                folder, its signature checked when it carries one
    status(cfg)                 the job, a pending update, the previous version kept for rollback
    apply(cfg, busy)            on the person's click and never mid-job: writes a small helper that waits for this
                                process to end, keeps the running copy as the previous version, puts the new one in
                                its place and starts it (a copy from the Windows installer: runs the new installer
                                silently). Returns the helper and the words to show; the app then quits.
    rollback(cfg, busy)         the same helper, the other way round: the previous version goes back in place
    reconcile(cfg)              at the next start: what the helper did, from its log (success, or failure and why),
                                counted once in the usage statistics (outcome_kind; form/usage_app.py "update")
    exit_guard(), finish_exit() the app's side: as it closes for an update, it ends its child processes and itself

    <data>/.updates/<version>/download/<asset>(.part)      the download (kept while it is resumable)
    <data>/.updates/<version>/staged/                       the unpacked new version
    <data>/.updates/previous/<version>/                     the version before the last update, for rollback
    <data>/.updates/pending.json, previous.json             what is waiting, what can be rolled back to
    <data>/.updates/applying.json                           handed to the helper; settled by the next start
    <data>/.updates/apply-update.log, last-apply.json       every step of the helper; what the last one did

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
import re
import http.client
import json
import os
import secrets
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import urllib.parse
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
            try:
                b = r.read(CHUNK)
            except (OSError, http.client.HTTPException) as e:   # reset, timeout, IncompleteRead: what came is kept
                from . import net
                host = urllib.parse.urlsplit(url).hostname or "the download"
                raise UpdateError(f"The download of {dest.name} stopped part way ({net.plain_error(e, host)}). Check "
                                  "the connection and try again: it goes on from where it stopped.") from None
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
        # the program itself (FORM.exe), not whichever .exe sorts first; the path goes in through the environment,
        # never into the script's text, so an apostrophe in it (C:\Users\O'Brien) cannot end the quoted string
        exes = [target] if target.is_file() else ([target / "FORM.exe"] if (target / "FORM.exe").is_file()
                                                  else sorted(target.glob("*.exe")))
        if not exes:
            return {"signed": False, "valid": False, "kind": "", "text": "No program found to check."}
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "(Get-AuthenticodeSignature -LiteralPath $env:FU_SIGNED_FILE).Status"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           env={**os.environ, "FU_SIGNED_FILE": str(exes[0])},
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
    installer = dl["name"].lower().endswith(".exe")
    if installer:                                        # the Windows installer runs as it is: nothing to unpack
        shutil.rmtree(base / "staged", ignore_errors=True)
        (base / "staged").mkdir(parents=True)
        target = got.replace(base / "staged" / dl["name"])
    else:
        target = unpack(got, base / "staged")
    sig = signature(target)
    if not acceptable(sig, running_signature()):
        shutil.rmtree(base / "staged", ignore_errors=True)
        if not sig.get("signed"):
            raise UpdateError(f"This copy of Form Studio is signed and the update is not ({sig['text']}). It was "
                              "not kept.")
        raise UpdateError(f"The update's signature does not verify ({sig['text']}). It was not kept.")
    rec = {"version": v, "staged": str(target), "sha256": want, "asset": dl["name"], "signature": sig,
           "ts": time.time(), "from": updates.__version__, "notes": (info.get("release") or {}).get("notes", ""),
           "mode": "installer" if installer else "swap"}
    (root(cfg) / "pending.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    try:
        from . import usage_app
        usage_app.update_step("downloaded", v, rec["mode"], frm=updates.__version__, data_dir=cfg["data"]["dir"])
    except Exception:                                    # noqa: BLE001
        pass
    if not installer:
        try:
            got.unlink()                                 # unpacked and checked: the archive is not needed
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


APPLYING = "applying.json"           # an update or a rollback handed to the helper, until the next start reads its log
OUTCOME = "last-apply.json"          # what the last one did: ok, or failed and why (shown until dismissed or retried)
LOG = "apply-update.log"
CLOSING = "closing.flag"             # the app has started to close for the update (the helper may end it if it hangs)
STALE_S = 600                        # a helper that wrote no result this long after it started is taken as stopped


def _write(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    tmp.replace(p)


_CODE_RE = re.compile(r"\bcode (-?\d{1,10})\b")
_TOOLS_ENDED_RE = re.compile(r"\bended tool server process \d+")


def read_log(p: Path) -> dict:
    """What the helper wrote: {"result": "ok" | "failed" | None, "reason", "kept", "in_use": [...], "last", "code",
    "tools_ended"}.

    The helper writes "RESULT ok" or "RESULT failed <why>" once, "KEPT <folder>" when it kept the version it replaced,
    and "  in use by <program> (process <id>) <path>" for each program that still held the app folder. The installer
    helper logs "the installer ended with code <n>" (code: that integer, else None), and each agent's tool server the
    helper ended is a line "ended tool server process <id> ..." (tools_ended: how many)."""
    out = {"result": None, "reason": "", "kept": "", "in_use": [], "last": "", "code": None, "tools_ended": 0}
    try:
        raw = p.read_bytes()
    except OSError:
        return out
    text = raw.decode("utf-8", "replace") if not raw.startswith(b"\xff\xfe") else raw.decode("utf-16", "replace")
    for line in text.splitlines():
        t = line.strip()
        if not t:
            continue
        out["last"] = t
        if t.startswith("RESULT "):
            parts = t.split(" ", 2)
            out["result"] = parts[1] if len(parts) > 1 else None
            out["reason"] = parts[2].strip() if len(parts) > 2 else ""
        elif t.startswith("KEPT "):
            out["kept"] = t[5:].strip().strip('"')
        elif t.startswith("in use by "):
            out["in_use"].append(t[len("in use by "):])
        if "installer ended with code" in t or "installer stopped with code" in t:
            m = _CODE_RE.search(t)
            if m:
                out["code"] = int(m.group(1))
        if _TOOLS_ENDED_RE.search(t):
            out["tools_ended"] += 1
    return out


def outcome_kind(log: dict, ok: bool, replaced: bool = False) -> str:
    """How an update or a rollback ended, as the statistics count it (form/usage_app.py UPDATE_OUTCOMES): from the
    helper's log and which version runs now. ok: the new version runs; replaced: neither version runs."""
    if ok:
        return "ok"
    if replaced:
        return "replaced"
    if log.get("result") is None:
        return "stale"
    if log.get("result") == "ok":
        return "not_switched"
    reason = str(log.get("reason") or "")
    if "could not be moved back" in reason or "the old one is at" in reason:
        return "restore_failed"
    if "could not be put in place" in reason:
        return "restored"
    return "failed"


def _count(cfg: dict, m: dict, log: dict, kind: str) -> None:
    """The update's outcome, once, into the local usage log (sent only with the person's yes, by a release build)."""
    try:
        from . import usage_app
        servers = len(m.get("tool_servers") or []) + int(log.get("tools_ended") or 0)
        usage_app.update_outcome(kind, m.get("mode") if m.get("mode") in usage_app.UPDATE_MODES else "swap",
                                 str(m.get("from") or ""), str(m.get("version") or ""),
                                 action=m.get("action") or "apply", code=log.get("code"), tool_servers=servers,
                                 data_dir=cfg["data"]["dir"])
    except Exception:                                    # noqa: BLE001 - statistics never get in the update's way
        pass


INNO_CODES = {1: "the installer could not start", 2: "the installer was cancelled",
              3: "the installer could not prepare", 4: "the installer stopped part way",
              5: "files of Form Studio were still in use", 6: "the installer was ended",
              7: "files of Form Studio were still in use", 8: "Windows must restart first"}


def _failure_text(action: str, version: str, reason: str, in_use: list) -> str:
    why = (reason or "the helper stopped before it finished").rstrip(".")
    for code, words in INNO_CODES.items():
        if f"code {code} " in why + " ":
            why = f"{why} ({words})"
            break
    if in_use:
        why += ". Still running from the app folder: " + "; ".join(in_use[:3])
    if action == "rollback":
        return f"Going back to Form Studio {version} did not work: {why}. This version is unchanged."
    return f"The update to {version} could not be put in place: {why}. Your version is unchanged."


def _alive(pid) -> bool:
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if sys.platform.startswith("win"):
        try:
            r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                               timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return str(pid) in (r.stdout or "")
        except (OSError, subprocess.SubprocessError):
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def _settle(cfg: dict) -> str:
    """Read what the helper of an earlier run did. Returns "" (nothing), "ok", "failed", "running" or "cleared".

    Nothing is recorded as done before the helper says so: pending.json stays until the new version runs (so a failed
    swap can be retried), previous.json is written only by the version that replaced it, and a failure keeps
    everything as it was, with the reason from the log."""
    r = root(cfg)
    m = _read(r / APPLYING)
    if not m:
        return ""
    if m.get("pid") == os.getpid():                     # this process handed it over and is closing: not yet
        return "running"
    here, to, frm = updates.__version__, str(m.get("version") or ""), str(m.get("from") or "")
    action = m.get("action") or "apply"
    log = read_log(Path(m.get("log") or r / LOG))
    (r / CLOSING).unlink(missing_ok=True)
    if here == to and log["result"] != "failed":
        kept = next((k for k in (log["kept"], m.get("keep"), m.get("old")) if k and Path(k).exists()), "")
        if m.get("mode") == "installer":
            (r / "previous.json").unlink(missing_ok=True)   # the installer keeps no earlier copy
        elif kept:
            prev = {"version": frm, "folder": kept, "replaced_by": to, "ts": time.time()}
            if action == "rollback":
                prev["rollback"] = True
            _write(r / "previous.json", prev)
        else:
            (r / "previous.json").unlink(missing_ok=True)
        pend = _read(r / "pending.json")
        if pend and (action == "apply" or pend.get("version") == to):
            (r / "pending.json").unlink(missing_ok=True)
        if action == "apply":
            shutil.rmtree(r / updates_safe(to), ignore_errors=True)
        _write(r / OUTCOME, {"state": "ok", "action": action, "version": to, "from": frm, "ts": time.time(),
                             "log": str(r / LOG),
                             "text": (f"Back on Form Studio {to}." if action == "rollback"
                                      else f"Form Studio {to} is in place.")})
        (r / APPLYING).unlink(missing_ok=True)
        _count(cfg, m, log, "ok")
        return "ok"
    if here != frm:                                     # neither: the app was replaced by hand since
        (r / APPLYING).unlink(missing_ok=True)
        _count(cfg, m, log, "replaced")
        return "cleared"
    if log["result"] is None:
        age = time.time() - float(m.get("ts") or 0)
        if age < STALE_S and (_alive(m.get("helper_pid")) or age < 30):
            return "running"
        reason = "the helper stopped before it finished" + (f" (last step: {log['last'][:160]})" if log["last"] else "")
    elif log["result"] == "ok":
        reason = f"Form Studio {frm} is still the version running"
    else:
        reason = log["reason"]
    _write(r / OUTCOME, {"state": "failed", "action": action, "version": to, "from": frm, "ts": time.time(),
                         "reason": reason, "in_use": log["in_use"], "log": str(Path(m.get("log") or r / LOG)),
                         "text": _failure_text(action, to, reason, log["in_use"])})
    (r / APPLYING).unlink(missing_ok=True)
    _count(cfg, m, log, outcome_kind(log, ok=False))
    return "failed"


def _collect(cfg: dict) -> None:
    """Delete update folders nothing points at any more: staged versions not newer than this one (left by an update
    that did not finish, or by the 1.0.0 updater), and kept copies that previous.json no longer names."""
    r = root(cfg)
    if not r.is_dir() or (r / APPLYING).exists() or any(j.state == "running" for j in _jobs.values()):
        return
    pend = _read(r / "pending.json") or {}
    prev = _read(r / "previous.json") or {}
    keep_name = updates_safe(str(pend.get("version") or "")) if pend else None
    for d in r.iterdir():
        if not d.is_dir() or d.name in ("previous", keep_name):
            continue
        if updates.parse(d.name) and not updates.newer(d.name, updates.__version__):
            shutil.rmtree(d, ignore_errors=True)
    kept = Path(prev["folder"]).resolve() if prev.get("folder") else None
    if (r / "previous").is_dir():
        for d in (r / "previous").iterdir():
            if d.is_dir() and (kept is None or d.resolve() != kept):
                shutil.rmtree(d, ignore_errors=True)


def reconcile(cfg: dict) -> list[str]:
    """Bring the update state in line with what is running. First what the helper of an earlier run did (_settle:
    success, failure, or still at work). Then clear what another version left behind: a pending update made by a
    different running version (or for the version already running), and a rollback record whose replacement is not
    the running version (the app was replaced by hand since). Last, delete update folders nothing points at.
    Returns what was cleared or settled."""
    out = []
    settled = _settle(cfg)
    if settled in ("ok", "failed"):
        out.append(settled)
    here = updates.__version__
    pend_p, prev_p = root(cfg) / "pending.json", root(cfg) / "previous.json"
    if settled != "running":
        pend = _read(pend_p)
        if pend is not None and (pend.get("from") != here or pend.get("version") == here):
            staged = Path(pend.get("staged") or "")
            v = updates_safe(str(pend.get("version") or ""))
            if staged.parts and (root(cfg) / v) in staged.parents:
                shutil.rmtree(root(cfg) / v, ignore_errors=True)
            pend_p.unlink(missing_ok=True)
            out.append("pending")
        prev = _read(prev_p)
        if prev is not None and here not in (prev.get("replaced_by"), prev.get("version")):
            prev_p.unlink(missing_ok=True)               # the kept folder stays on disk; it is only no longer offered
            out.append("previous")
        try:
            _collect(cfg)
        except OSError:
            pass
    return out


def outcome(cfg: dict) -> dict | None:
    return _read(root(cfg) / OUTCOME)


def announce(cfg: dict) -> dict | None:
    """The outcome of the last update, once: the first call after it was settled returns it, later calls None (the
    app says it at start; Settings › Updates & network keeps showing a failure until it is dismissed or retried)."""
    reconcile(cfg)
    p = root(cfg) / OUTCOME
    o = _read(p)
    if not o or o.get("announced"):
        return None
    o["announced"] = True
    try:
        _write(p, o)
    except OSError:
        pass
    return o


def dismiss(cfg: dict) -> dict:
    (root(cfg) / OUTCOME).unlink(missing_ok=True)
    return status(cfg)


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
    out = {"job": job.public() if job else None, "pending": pend, "previous": prev, "packaged": loc is not None,
           "location": str(loc) if loc else "", "kind": updates.install_kind(), "outcome": outcome(cfg),
           "applying": _read(root(cfg) / APPLYING), "log": str(root(cfg) / LOG),
           "install": "installer" if loc is not None and updates.setup_installed(loc) else "folder",
           "releases": updates.RELEASES}
    if sys.platform.startswith("win"):
        out["installer_url"] = updates.INSTALLER_URL
    return out


# ---- putting it in place --------------------------------------------------------------------------------------
#
# A small helper script does the swap after the app has quit. What it must survive, and how:
#   - its working folder: it runs in the updates folder (or the temp folder), never in the app folder. Started from
#     Explorer or the installer's shortcut (WorkingDir {app}), the app's own working folder IS the app folder, and
#     Windows refuses to move a folder that a running process has as its working folder: the 1.0.0 and 1.0.1 helper
#     inherited it, its first `move` failed, it exited, and nothing started again ("nothing happened").
#   - processes that hold the app folder a little longer (CAD kernel workers, an agent's tool server, which is
#     FORM.exe itself, Defender or OneDrive reading new files): the app ends its own child processes as it closes
#     (exit_guard), and every move is retried for a while.
#   - an app that does not end: the app ends itself hard once it has closed for an update (exit_guard, finish_exit);
#     the helper waits for it, ends it if it is still closing after a minute, and gives up without changing anything
#     if it never started to close.
#   - a failed step: every step goes to <data>/.updates/apply-update.log; on failure the old folder goes back, the old
#     app starts again, and its next start reads the log and says why (_settle), with Retry and the installer.
# On Windows the paths reach the script in the environment (FU_*), never in its text: cmd reads a .cmd file in the
# console code page, so a folder name with letters outside it (a user name in Cyrillic or with accents) would reach
# `move` mangled. A copy put there by the Windows installer is updated by running the next installer silently.


def _q(p) -> str:
    return "'" + str(p).replace("'", "'\\''") + "'"


def posix_script(v: dict) -> str:
    """The macOS / Linux helper. v: pid, app, new, keep, check (the program inside the new copy), log, closing, cwd,
    launch (a shell command), action, version; optional tries (moves of the running copy, 2 s apart), kill_after and
    give_up (half-seconds of waiting for the app: ended once it said it is closing, or nothing changed). The order is the one that has always worked on macOS: the running
    copy goes to the kept folder, the new one takes its place, the app starts."""
    return "\n".join([
        "#!/bin/sh",
        "# Form Studio's update helper (form/appupdate.py): waits for the app to close, swaps the copies, starts the",
        "# app again. Every step goes to the log; on any failure the old copy goes back and starts again.",
        f"LOG={_q(v['log'])}", f"APP={_q(v['app'])}", f"NEW={_q(v['new'])}", f"KEEP={_q(v['keep'])}",
        f"CHECK={_q(v['check'])}", f"CLOSING={_q(v['closing'])}", f"PID={int(v['pid'])}",
        'log() { printf \'%s %s\\n\' "$(date \'+%Y-%m-%d %H:%M:%S\')" "$*" >>"$LOG"; }',
        f"launch() {{ {v['launch']}; }}",
        'relaunch() { if [ -e "$CHECK" ]; then launch; log "started the version that was there before"; fi; }',
        f"cd {_q(v['cwd'])} 2>/dev/null || cd /",
        f"log \"helper started: {v.get('action', 'apply')} to {v.get('version', '')}\"",
        'log "app: $APP"', 'log "new copy: $NEW"', 'log "kept as: $KEEP"', 'log "working folder: $(pwd)"',
        "waited=0",
        'while kill -0 "$PID" 2>/dev/null; do',
        "  waited=$((waited+1))",
        f'  if [ -e "$CLOSING" ] && [ "$waited" -ge {int(v.get("kill_after", 120))} ]; then',
        '    log "Form Studio is still closing after a minute; ending process $PID"; kill -9 "$PID" 2>/dev/null; sleep 1; break',
        "  fi",
        f'  if [ "$waited" -ge {int(v.get("give_up", 360))} ]; then',
        '    log "Form Studio did not close; nothing was changed"',
        '    echo "RESULT failed Form Studio did not close, so nothing was changed." >>"$LOG"; exit 1',
        "  fi",
        "  sleep 0.5",
        "done",
        'log "Form Studio has closed"',
        'rm -rf "$KEEP"; mkdir -p "$(dirname "$KEEP")"',
        "tries=0",
        'until mv "$APP" "$KEEP" 2>>"$LOG"; do',
        "  tries=$((tries+1))",
        f'  if [ "$tries" -ge {int(v.get("tries", 30))} ]; then',
        '    [ -e "$APP" ] && rm -rf "$KEEP"',
        '    log "could not move the app aside"',
        '    echo "RESULT failed The app could not be moved aside (see the log), so nothing was changed." >>"$LOG"',
        "    relaunch; exit 1",
        "  fi",
        "  sleep 2",
        "done",
        'log "moved the app aside"',
        'if ! mv "$NEW" "$APP" 2>>"$LOG" || [ ! -e "$CHECK" ]; then',
        '  log "the new copy could not be put in place; putting the old one back"',
        '  rm -rf "$APP"',
        '  if mv "$KEEP" "$APP" 2>>"$LOG"; then',
        '    echo "RESULT failed The new version could not be put in place (see the log)." >>"$LOG"; relaunch',
        "  else",
        '    echo "RESULT failed The new version could not be put in place and the old one is at $KEEP." >>"$LOG"',
        "  fi",
        "  exit 1",
        "fi",
        'echo "KEPT $KEEP" >>"$LOG"',
        'echo "RESULT ok" >>"$LOG"',
        f"log \"starting Form Studio {v.get('version', '')}\"",
        "launch",
        ""])


def _win_head() -> list[str]:
    return [
        "@echo off",
        "setlocal EnableExtensions DisableDelayedExpansion",
        "rem Form Studio's update helper (form/appupdate.py). Its paths come from the environment (FU_*), so a folder",
        "rem name in any language reaches it intact. Every step goes to FU_LOG; on any failure the old copy goes back",
        "rem and starts again, and the next start of the app says why.",
        'cd /d "%FU_CWD%" 2>NUL || cd /d "%TEMP%"',
        "call :log helper started: %FU_ACTION% to %FU_VERSION%, %FU_MODE%",
        '>>"%FU_LOG%" echo   app folder     "%FU_APP%"',
        '>>"%FU_LOG%" echo   new copy       "%FU_NEW%"',
        '>>"%FU_LOG%" echo   kept as        "%FU_KEEP%"',
        '>>"%FU_LOG%" echo   working folder "%CD%"',
        "set /a waited=0",
        ":wait_app",
        'tasklist /FI "PID eq %FU_PID%" /NH 2>NUL | find "%FU_PID%" >NUL || goto app_closed',
        "set /a waited+=1",
        "if %waited% EQU 1 call :log waiting for Form Studio, process %FU_PID%, to close",
        'if exist "%FU_CLOSING%" if %waited% GEQ 60 goto app_stuck',
        "if %waited% GEQ 180 goto app_never_closed",
        "ping -n 2 127.0.0.1 >NUL",
        "goto wait_app",
        ":app_stuck",
        "call :log Form Studio is still closing after a minute; ending process %FU_PID%",
        'taskkill /F /T /PID %FU_PID% >>"%FU_LOG%" 2>&1',
        "ping -n 3 127.0.0.1 >NUL",
        "goto app_closed",
        ":app_never_closed",
        "call :log Form Studio did not close; nothing was changed",
        '>>"%FU_LOG%" echo RESULT failed Form Studio did not close, so nothing was changed.',
        "exit /b 1",
    ]


def _win_tail() -> list[str]:
    return [
        ":relaunch",
        'if exist "%FU_APP%\\%FU_EXE%" start "" /D "%FU_APP%" "%FU_APP%\\%FU_EXE%"',
        "call :log started the version that was there before",
        "exit /b 1",
        ":who",
        "rem which programs still run from the app folder, for the log and the message",
        'powershell -NoProfile -NonInteractive -Command "Get-Process | Where-Object { $_.Path -and '
        "$_.Path.StartsWith($env:FU_APP + '\\', [StringComparison]::OrdinalIgnoreCase) } | ForEach-Object { 'in use by ' + "
        "$_.ProcessName + ' (process ' + $_.Id + ') ' + $_.Path }\" >>\"%FU_LOG%\" 2>NUL",
        "exit /b 0",
        ":tools",
        "rem agents' tool servers from the app folder (FORM.exe -m form.mcp_server; form/toolservers.py) hold it like",
        "rem the app: ended, each named with the program that started it; the agent starts it again when it needs it",
        'powershell -NoProfile -NonInteractive -Command "$all = @(Get-CimInstance Win32_Process); $all | Where-Object { '
        "$_.Name -eq 'FORM.exe' -and $_.ExecutablePath -and $_.CommandLine -and "
        "$_.ExecutablePath.StartsWith($env:FU_APP + '\\', [StringComparison]::OrdinalIgnoreCase) -and "
        "$_.CommandLine.ToLower().Contains('form.mcp_server') } | ForEach-Object { $s = $_; "
        "$p = $all | Where-Object { $_.ProcessId -eq $s.ParentProcessId } | Select-Object -First 1; "
        "$by = if ($p) { $p.Name + ', process ' + $p.ProcessId } else { 'a program that has ended' }; "
        "Stop-Process -Id $s.ProcessId -Force -ErrorAction SilentlyContinue; "
        "'ended tool server process ' + $s.ProcessId + ' (started by ' + $by + '); it starts again on the agent''s next "
        "call' }\" >>\"%FU_LOG%\" 2>NUL",
        "exit /b 0",
        ":log",
        '>>"%FU_LOG%" echo %date% %time% %*',
        "exit /b 0",
        ""]


def win_swap_script() -> str:
    """The Windows helper for a copy that is a folder (the zip): the folder is renamed aside within its own parent (a
    rename, never a copy across drives), the new copy takes its place (moved, or copied with robocopy when it is on
    another drive or a move keeps failing), the old one goes to the kept folder, the app starts."""
    return "\r\n".join(_win_head() + [
        ":app_closed",
        "call :log Form Studio has closed",
        "call :tools",
        'if exist "%FU_OLD%" rmdir /S /Q "%FU_OLD%" >>"%FU_LOG%" 2>&1',
        'if exist "%FU_OLD%" set "FU_OLD=%FU_OLD%-%RANDOM%"',
        "set /a tries=0",
        ":aside",
        'move "%FU_APP%" "%FU_OLD%" >>"%FU_LOG%" 2>&1 && goto aside_ok',
        "set /a tries+=1",
        "if %tries% EQU 1 call :who",
        "if %tries% EQU 1 call :log the app folder is in use; trying again for up to 90 s",
        "if %tries% GEQ 45 goto aside_failed",
        "ping -n 3 127.0.0.1 >NUL",
        "goto aside",
        ":aside_failed",
        "call :log could not move the app folder aside",
        "call :who",
        '>>"%FU_LOG%" echo RESULT failed The app folder is still in use by another program, so nothing was changed.',
        "goto relaunch",
        ":aside_ok",
        "call :log moved the app folder aside",
        "set /a tries=0",
        ":place",
        'move "%FU_NEW%" "%FU_APP%" >>"%FU_LOG%" 2>&1 && goto placed',
        "set /a tries+=1",
        "if %tries% GEQ 10 goto place_copy",
        "ping -n 3 127.0.0.1 >NUL",
        "goto place",
        ":place_copy",
        "call :log moving the new copy did not work; copying it instead",
        'if exist "%FU_APP%" rmdir /S /Q "%FU_APP%" >>"%FU_LOG%" 2>&1',
        'robocopy "%FU_NEW%" "%FU_APP%" /E /R:3 /W:2 /NFL /NDL /NP /NJH >>"%FU_LOG%" 2>&1',
        "if errorlevel 8 goto place_failed",
        ":placed",
        'if not exist "%FU_APP%\\%FU_EXE%" goto place_failed',
        "call :log the new copy is in place",
        'if exist "%FU_KEEP%" rmdir /S /Q "%FU_KEEP%" >>"%FU_LOG%" 2>&1',
        'if exist "%FU_KEEP%" goto kept_beside',
        'if not exist "%FU_KEEPDIR%" mkdir "%FU_KEEPDIR%"',
        'move "%FU_OLD%" "%FU_KEEP%" >>"%FU_LOG%" 2>&1 || goto kept_beside',
        '>>"%FU_LOG%" echo KEPT "%FU_KEEP%"',
        "goto launch_new",
        ":kept_beside",
        '>>"%FU_LOG%" echo KEPT "%FU_OLD%"',
        ":launch_new",
        '>>"%FU_LOG%" echo RESULT ok',
        "call :log starting Form Studio %FU_VERSION%",
        'start "" /D "%FU_APP%" "%FU_APP%\\%FU_EXE%"',
        'if exist "%FU_NEW%" rmdir /S /Q "%FU_NEW%" >NUL 2>&1',
        "exit /b 0",
        ":place_failed",
        "call :log the new copy could not be put in place; putting the old one back",
        "set /a tries=0",
        ":restore",
        'if exist "%FU_APP%" rmdir /S /Q "%FU_APP%" >>"%FU_LOG%" 2>&1',
        'if exist "%FU_APP%" goto restore_retry',
        'move "%FU_OLD%" "%FU_APP%" >>"%FU_LOG%" 2>&1 && goto restored',
        ":restore_retry",
        "set /a tries+=1",
        "if %tries% GEQ 20 goto restore_failed",
        "ping -n 3 127.0.0.1 >NUL",
        "goto restore",
        ":restored",
        "call :log the old copy is back",
        '>>"%FU_LOG%" echo RESULT failed The new version could not be put in place, see the log.',
        "goto relaunch",
        ":restore_failed",
        '>>"%FU_LOG%" echo RESULT failed The new version could not be put in place and the old one could not be moved back; it is at "%FU_OLD%".',
        'if exist "%FU_OLD%\\%FU_EXE%" start "" /D "%FU_OLD%" "%FU_OLD%\\%FU_EXE%"',
        "exit /b 2",
    ] + _win_tail())


# /SILENT, not /VERYSILENT: no wizard page and no question, but Inno Setup's progress window shows while the files are
# copied (1-3 minutes), so nobody stares at an empty screen. /SP- skips the startup prompt, /SUPPRESSMSGBOXES answers
# every suppressible box with its default, /NOCANCEL keeps the "Exit Setup?" box (not suppressible) from coming up.
INNO_ARGS = ("/SILENT", "/SP-", "/SUPPRESSMSGBOXES", "/NOCANCEL", "/NORESTART", "/CLOSEAPPLICATIONS",
             "/FORCECLOSEAPPLICATIONS", "/NORESTARTAPPLICATIONS")


def closing_notice(mode: str, action: str = "apply", platform_name: str | None = None) -> str:
    """What the app says in the moment before it closes for an update or a rollback (Settings › Updates & network)."""
    if mode == "installer" and (platform_name or sys.platform).startswith("win"):
        return ("Form Studio closes, installs the update and opens again by itself. This takes about 1 to 3 minutes; "
                "a progress window shows it.")
    what = "puts the earlier version back" if action == "rollback" else "puts the new version in place"
    return f"Form Studio closes, {what} and opens again by itself in a few seconds."


def win_installer_script() -> str:
    """The Windows helper for a copy the installer put there: it runs the new installer into the same folder with its
    progress window and no questions (Inno Setup closes what still holds its files, keeps Apps & features and the
    shortcuts right), then starts the app. The installer's own log goes to FU_SETUPLOG."""
    return "\r\n".join(_win_head() + [
        ":app_closed",
        "call :tools",
        "call :log Form Studio has closed; running the installer",
        'start "" /wait "%FU_NEW%" ' + " ".join(INNO_ARGS) + ' /DIR="%FU_APP%" /LOG="%FU_SETUPLOG%"',
        'set "rc=%errorlevel%"',
        "call :log the installer ended with code %rc%",
        'if not "%rc%"=="0" goto setup_failed',
        'if not exist "%FU_APP%\\%FU_EXE%" goto setup_failed',
        '>>"%FU_LOG%" echo RESULT ok',
        "call :log starting Form Studio %FU_VERSION%",
        'start "" /D "%FU_APP%" "%FU_APP%\\%FU_EXE%"',
        "exit /b 0",
        ":setup_failed",
        "call :who",
        '>>"%FU_LOG%" echo RESULT failed The installer stopped with code %rc% (its log: "%FU_SETUPLOG%").',
        "goto relaunch",
    ] + _win_tail())


def _cwd_for(cfg: dict, current: Path) -> Path:
    """Where the helper runs: the updates folder, or the temp folder when that is inside the app folder."""
    r = root(cfg)
    try:
        inside = r.resolve() == current.resolve() or current.resolve() in r.resolve().parents
    except OSError:
        inside = True
    if inside:
        import tempfile
        return Path(tempfile.gettempdir())
    return r


def helper_env(base: dict | None = None) -> dict:
    """The helper's environment: this one without what PyInstaller set for its own process (its library paths and
    _PYI_ markers), so the helper's tools and the app it starts run as if started from the desktop."""
    env = dict(os.environ if base is None else base)
    for k in list(env):
        if k.startswith(("_PYI_", "_MEIPASS")):
            env.pop(k, None)
    for k in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH", "LIBPATH"):
        orig = env.pop(k + "_ORIG", None)
        if orig is not None:
            env[k] = orig
        else:
            env.pop(k, None)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def helper(cfg: dict, current: Path, new: Path, keep: Path, pid: int | None = None, *, action: str = "apply",
           version: str = "", mode: str = "swap", platform_name: str | None = None, exe_name: str | None = None,
           launch: str | None = None) -> dict:
    """Write the helper for this platform (not started). Returns {"script", "env", "cwd", "old", "log"}: the script's
    path, the environment it needs (Windows: the paths, as FU_*), where it runs, and the folder the running copy is
    renamed to first (Windows)."""
    plat = platform_name or sys.platform
    pid = pid or os.getpid()
    d = root(cfg)
    d.mkdir(parents=True, exist_ok=True)
    log, closing, cwd = d / LOG, d / CLOSING, _cwd_for(cfg, current)
    exe = exe_name or Path(sys.executable).name
    env = helper_env()
    old = current.with_name(current.name + ".form-old")
    if plat.startswith("win"):
        if old == new:
            old = current.with_name(current.name + ".form-old2")
        p = d / "apply-update.cmd"
        # exactly CRLF (cmd needs it; text mode on Windows would turn each \r\n into \r\r\n); ASCII: no path is in it
        p.write_bytes((win_installer_script() if mode == "installer" else win_swap_script()).encode("ascii"))
        env.update({"FU_ACTION": action, "FU_VERSION": version, "FU_MODE": mode, "FU_PID": str(pid),
                    "FU_APP": str(current), "FU_NEW": str(new), "FU_OLD": str(old), "FU_KEEP": str(keep),
                    "FU_KEEPDIR": str(keep.parent), "FU_EXE": exe, "FU_LOG": str(log), "FU_CLOSING": str(closing),
                    "FU_SETUPLOG": str(d / f"setup-{updates_safe(version)}.log"), "FU_CWD": str(cwd)})
    else:
        if current.suffix == ".app":
            check = current / "Contents" / "MacOS" / exe
            launch = launch or 'open "$APP"'
        else:
            check = current / exe
            launch = launch or '(cd "$APP" && nohup "$CHECK" >/dev/null 2>&1 &)'
        p = d / "apply-update.sh"
        p.write_text(posix_script({"pid": pid, "app": current, "new": new, "keep": keep, "check": check, "log": log,
                                   "closing": closing, "cwd": cwd, "launch": launch, "action": action,
                                   "version": version}), encoding="utf-8")
        p.chmod(0o755)
        old = keep
    return {"script": p, "env": env, "cwd": cwd, "old": old, "log": log}


def _spawn(h: dict) -> int:
    """Start the helper detached from the app, in its own folder, so it outlives the app."""
    script, env, cwd = h["script"], h["env"], str(h["cwd"])
    if sys.platform.startswith("win"):
        # no DETACHED_PROCESS: with it cmd has no console and every tasklist, ping and move it starts would open a
        # console window of its own; CREATE_NO_WINDOW gives it a hidden one they share. Out of the app's job, when
        # the app runs in one that allows it, so closing the app does not end the helper.
        base = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        for flags in (base | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), base):
            try:
                pr = subprocess.Popen(["cmd", "/d", "/c", str(script)], creationflags=flags, cwd=cwd, env=env,
                                      close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
                return pr.pid
            except OSError:
                if flags == base:
                    raise
    pr = subprocess.Popen(["/bin/sh", str(script)], start_new_session=True, close_fds=True, cwd=cwd, env=env,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    return pr.pid


_exit = {"restarting": False, "helper_pid": 0, "closing": None}


def _begin(cfg: dict, action: str, current: Path, new: Path, keep: Path, to: str, mode: str, start: bool,
           pid: int | None) -> dict:
    r = root(cfg)
    r.mkdir(parents=True, exist_ok=True)
    log = r / LOG
    if log.exists():                                     # the run before stays readable next to it
        try:
            log.replace(r / (LOG + ".1"))
        except OSError:
            pass
    (r / OUTCOME).unlink(missing_ok=True)
    (r / CLOSING).unlink(missing_ok=True)
    h = helper(cfg, current, new, keep, pid, action=action, version=to, mode=mode)
    pid = pid or os.getpid()
    marker = {"action": action, "version": to, "from": updates.__version__, "mode": mode, "app": str(current),
              "staged": str(new), "keep": str(keep), "old": str(h["old"]), "log": str(log), "pid": pid,
              "ts": time.time(), "helper_pid": 0, "script": str(h["script"])}
    _write(r / APPLYING, marker)
    if start and sys.platform.startswith("win"):
        # agents' tool servers (FORM.exe -m form.mcp_server, started by Antigravity, Claude, an IDE...) hold the app
        # folder like the app does: ended now, named in the log; the agent starts them again when it next needs them
        # (form/toolservers.py). The helper ends any started meanwhile once the app has closed (:tools).
        try:
            from . import toolservers
            ended = toolservers.stop(current, exclude={os.getpid()})
            if ended:
                with open(log, "a", encoding="utf-8") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + toolservers.said(ended) + "\n")
                marker["tool_servers"] = [toolservers.describe(s) for s in ended]
        except Exception:                                # noqa: BLE001 - the helper ends them too
            pass
    if start:
        try:
            marker["helper_pid"] = _spawn(h)
        except OSError as e:
            (r / APPLYING).unlink(missing_ok=True)
            raise UpdateError(f"The update helper could not start ({e}). Nothing was changed.")
        _write(r / APPLYING, marker)
        _exit.update(restarting=True, helper_pid=marker["helper_pid"], closing=r / CLOSING)
        try:
            from . import usage_app
            usage_app.update_step("started", to, mode, frm=updates.__version__, action=action,
                                  data_dir=cfg["data"]["dir"])
        except Exception:                                # noqa: BLE001
            pass
    verb = "go back to" if action == "rollback" else "put"
    return {"restart": True, "script": str(h["script"]), "version": to, "log": str(log), "mode": mode,
            "text": f"Closing Form Studio to {verb} {to}" + (" in place…" if action != "rollback" else "…")}


def apply(cfg: dict, busy: str = "", start: bool = True, pid: int | None = None) -> dict:
    if busy:
        raise UpdateError(f"Not now: {busy}. The update is put in place when that has finished and you restart.")
    reconcile(cfg)
    if (root(cfg) / APPLYING).exists():
        raise UpdateError("An update is already being put in place; Form Studio restarts when it is done.")
    pend = _read(root(cfg) / "pending.json")
    loc = current_location()
    if not pend or not Path(pend.get("staged", "")).exists():
        raise UpdateError("No update is waiting.")
    if loc is None:
        raise UpdateError("Only the packaged app updates itself; this copy uses its upgrade command.")
    mode = pend.get("mode") or "swap"
    if mode == "installer" and not sys.platform.startswith("win"):
        raise UpdateError("This update is a Windows installer; it cannot be put in place here.")
    keep = root(cfg) / "previous" / updates_safe(updates.__version__)
    return _begin(cfg, "apply", loc, Path(pend["staged"]), keep, pend["version"], mode, start, pid)


def rollback(cfg: dict, busy: str = "", start: bool = True, pid: int | None = None) -> dict:
    if busy:
        raise UpdateError(f"Not now: {busy}.")
    reconcile(cfg)
    if (root(cfg) / APPLYING).exists():
        raise UpdateError("An update is already being put in place; Form Studio restarts when it is done.")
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
    return _begin(cfg, "rollback", loc, old, keep, prev["version"], "swap", start, pid)


# ---- the app's side of closing for an update ------------------------------------------------------------------

def restarting() -> bool:
    """True once the helper was started: this process is closing so an update can be put in place."""
    return bool(_exit["restarting"])


def _children_win(pid: int) -> list[int]:
    try:
        import psutil                                   # optional
        return [c.pid for c in psutil.Process(pid).children(recursive=False)]
    except Exception:                                    # noqa: BLE001
        pass
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={int(pid)}').ProcessId"],
                           capture_output=True, text=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return [int(x) for x in (r.stdout or "").split() if x.strip().isdigit()]
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def end_children() -> list[int]:
    """Windows: end this process's child process trees (CAD kernel workers, agents and the tool servers they started,
    which are FORM.exe from the app folder) except the helper, so none of them holds the app folder. On macOS and
    Linux a running program does not stop its folder from being renamed, so nothing is ended there."""
    if not sys.platform.startswith("win"):
        return []
    ended = []
    for c in _children_win(os.getpid()):
        if c in (_exit["helper_pid"], os.getpid()):
            continue
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(c)], capture_output=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ended.append(c)
        except (OSError, subprocess.SubprocessError):
            pass
    return ended


def _hard_exit(rc: int) -> None:
    try:
        end_children()
    except Exception:                                    # noqa: BLE001
        pass
    for f in (sys.stdout, sys.stderr):
        try:
            f.flush()
        except Exception:                                # noqa: BLE001
            pass
    os._exit(rc)


def exit_guard(seconds: float = 25.0) -> None:
    """Called as the app's window has closed. When an update is being put in place: tell the helper the app is
    closing (it may then end a process that hangs), end the app's own child processes, and end this process for
    certain after `seconds` even if a thread or a worker keeps it alive."""
    if not restarting():
        return
    try:
        if _exit["closing"] is not None:
            Path(_exit["closing"]).write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass
    try:
        end_children()
    except Exception:                                    # noqa: BLE001
        pass
    t = threading.Timer(seconds, _hard_exit, args=(0,))
    t.daemon = True
    t.start()


def finish_exit(rc: int = 0) -> None:
    """Called after the app's own shutdown: when an update is being put in place, end now (no waiting on threads or
    interpreter clean-up that could keep the folder busy)."""
    if restarting():
        _hard_exit(rc)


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
