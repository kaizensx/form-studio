"""The mirror client: fetch a file the lock lists from Form Studio's own mirror, and use it only when its size and
SHA-256 are the pinned ones.

The mirror is the release assets of one tag on a separate repository (MIRROR_REPO), one flat folder of files named as
the lock names them. FORM_MODULES_MIRROR replaces the base URL (a file:// folder for tests, a staging copy); it must
end with "/". There is no fallback: when the mirror cannot be reached the install stops with a message that says so,
and nothing is fetched from anywhere else.

Requests go through form/net.py: the system's trust store (a company CA that IT installed is trusted), a CA file the
person named, and the proxy settings. A certificate that cannot be checked is reported as what it usually is: a
network that replaces HTTPS certificates.

A file already in a seed folder (seeds(): an imported offline bundle, or what a setup run fetched ahead) is read from
there instead of the network, and checked against the lock exactly like a download. With resume=True a download that
stops keeps what it got and the next attempt asks only for the rest (an HTTP Range request).
"""
from __future__ import annotations

import hashlib
import http.client
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MIRROR_REPO = "kaizensx/form-studio-modules"
MIRROR_BASE = "https://github.com/" + MIRROR_REPO + "/releases/download/{tag}/"
CHUNK = 1 << 20
TIMEOUT_S = 60


class MirrorError(RuntimeError):
    pass


def base_url(tag: str) -> str:
    b = os.environ.get("FORM_MODULES_MIRROR", "").strip()
    if b:
        return b if b.endswith("/") else b + "/"
    return MIRROR_BASE.format(tag=tag)


def url_of(entry: dict, tag: str) -> str:
    # a file taken from a newer modules tag (an accepted module update, form/modules/lockindex.py) lives under its tag
    return base_url(entry.get("tag") or tag) + urllib.parse.quote(entry["name"])


def sha256_of(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(CHUNK), b""):
            h.update(b)
    return h.hexdigest()


def verified(p: Path, entry: dict) -> bool:
    """Is the file at p the pinned one (size first, then the hash)?"""
    try:
        return p.is_file() and p.stat().st_size == entry["size"] and sha256_of(p) == entry["sha256"]
    except OSError:
        return False


def seeds() -> list[Path]:
    """Folders a pinned file may already be in: FORM_MODULES_SEED (folders separated by the path separator), an
    imported offline bundle (<modules>/offline/<tag>/) and what a setup run fetched ahead (<modules>/.downloads/<tag>/)."""
    out: list[Path] = [Path(s.strip()).expanduser() for s in os.environ.get("FORM_MODULES_SEED", "").split(os.pathsep)
                       if s.strip()]
    try:
        from . import apps
        r = apps.root()
        for sub in ("offline", ".downloads"):
            d = r / sub
            if d.is_dir():
                out += sorted(x for x in d.iterdir() if x.is_dir())
    except Exception:                                    # noqa: BLE001 (no data folder yet)
        pass
    return out


def seeded(name: str) -> Path | None:
    for d in seeds():
        p = d / name
        if p.is_file():
            return p
    return None


def _open(url: str, offset: int = 0):
    """(a readable stream, its length or 0, whether it starts at `offset`). A file in a seed folder is read from there;
    file:// from disk; anything else is fetched over https with form/net.py's proxy and certificates."""
    u = urllib.parse.urlsplit(url)
    name = urllib.parse.unquote(Path(u.path).name)
    seed = seeded(name) if name else None
    if seed is not None or u.scheme == "file":
        p = seed if seed is not None else Path(urllib.request.url2pathname(u.path))
        if not p.is_file():
            raise MirrorError(f"The module mirror has no {p.name} ({url}).")
        f = open(p, "rb")
        size = p.stat().st_size
        if 0 < offset < size:
            f.seek(offset)
            return f, size - offset, True
        return f, size, False
    if u.scheme != "https":
        raise MirrorError(f"The module mirror must be an https:// or file:// address, not {url}.")
    headers = {"User-Agent": "form-studio"}
    if offset > 0:
        headers["Range"] = f"bytes={offset}-"
    req = urllib.request.Request(url, headers=headers)
    from .. import net
    try:
        r = net.urlopen(req, timeout=TIMEOUT_S)                   # https, a pinned file checked below
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise MirrorError(f"The module mirror has no {Path(u.path).name} (404). This version of Form Studio expects "
                              "it there; nothing was installed.") from None
        if e.code == 416 and offset:                     # what is there already is not a beginning of it: start again
            return _open(url, 0)
        raise MirrorError(f"The module mirror answered {e.code} for {Path(u.path).name}. Nothing was installed; "
                          "try again later.") from None
    except (urllib.error.URLError, OSError) as e:
        if net.is_tls_failure(e):
            raise MirrorError(net.tls_message(u.netloc) + " Nothing was installed.") from None
        reason = getattr(e, "reason", e)
        raise MirrorError(f"Form Studio's module mirror could not be reached ({reason}). Nothing was installed. "
                          "Modules come only from that mirror, so check the connection and try again.") from None
    resumed = offset > 0 and getattr(r, "status", 200) == 206
    return r, int(r.headers.get("Content-Length") or 0), resumed


def join(entry: dict, parts: list[Path], dest: Path) -> Path:
    """Put a split file back together from its checked parts, and keep it only when the whole file's size and SHA-256
    are the pinned ones too."""
    part = dest.with_name(dest.name + ".part")
    h = hashlib.sha256()
    got = 0
    try:
        with open(part, "wb") as out:
            for p in parts:
                with open(p, "rb") as f:
                    for b in iter(lambda: f.read(CHUNK), b""):
                        out.write(b)
                        h.update(b)
                        got += len(b)
        if got != entry["size"] or h.hexdigest() != entry["sha256"]:
            raise MirrorError(f"{entry['name']} put together from its {len(parts)} parts is not the pinned file "
                              f"({got} bytes, SHA-256 {h.hexdigest()}); it was deleted and not used.")
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)
    return dest


def fetch(entry: dict, folder: Path, tag: str, io=None, lk: dict | None = None, resume: bool = False) -> Path:
    """The pinned file in `folder`, downloaded when it is not there yet and checked either way. A file that is not
    the pinned one is deleted and never used. A split file (entry["parts"]) is fetched part by part, each part
    checked, then joined and checked as a whole; the parts are deleted afterwards. resume=True keeps an unfinished
    download (<name>.part) for the next call, which asks only for the rest."""
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / entry.get("file", entry["name"])      # a wheel keeps its own name (a "+" in a local version)
    if dest.exists():
        if verified(dest, entry):
            return dest
        dest.unlink()
    if entry.get("parts"):
        from . import lock as _lock
        pes = _lock.parts_of(entry, lk)
        got = [fetch(pe, folder, tag, io, lk, resume) for pe in pes]
        try:
            return join(entry, got, dest)
        finally:
            for p in got:
                p.unlink(missing_ok=True)
    part = dest.with_name(dest.name + ".part")
    url = url_of(entry, tag)
    h = hashlib.sha256()
    got = 0
    # what an earlier attempt left: kept after a dropped connection (below), or on purpose (resume=True); every byte is
    # still checked against the pinned size and SHA-256, so resuming from it is safe
    have = part.stat().st_size if part.is_file() else 0
    if have >= entry["size"]:                           # a whole (or longer) part that was never checked: start again
        part.unlink(missing_ok=True)
        have = 0
    ok = False
    broke = False
    try:
        stream, total, resumed = _open(url, have)
        mode = "wb"
        if resumed:
            with open(part, "rb") as f:                  # the hash covers the whole file: what is there first
                for b in iter(lambda: f.read(CHUNK), b""):
                    h.update(b)
            got, mode = have, "ab"
            if io is not None:
                io.say(f"{entry['name']}: resuming at {have / 1e6:.1f} MB")
        with stream as r, open(part, mode) as f:
            shown = -1
            while True:
                if io is not None and io.cancelled():
                    raise MirrorError("cancelled")
                try:
                    b = r.read(CHUNK)
                except (OSError, http.client.HTTPException) as e:   # reset, timeout, IncompleteRead: the transfer broke
                    broke = True
                    from .. import net
                    host = urllib.parse.urlsplit(url).hostname or "the module mirror"
                    raise MirrorError(f"The download of {entry['name']} stopped part way at {got / 1e6:.1f} MB "
                                      f"({net.plain_error(e, host)}). Check the connection and press Retry: it goes "
                                      "on from where it stopped.") from None
                if not b:
                    break
                f.write(b)
                h.update(b)
                got += len(b)
                if got > entry["size"]:
                    raise MirrorError(f"{entry['name']} is larger than the pinned {entry['size']} bytes; it was not used.")
                pct = int(100 * got / entry["size"]) if entry["size"] else -1
                if io is not None and pct != shown and pct % 10 == 0:
                    shown = pct
                    io.say(f"{entry['name']}: {got / 1e6:.1f} MB ({pct}%)")
                    if hasattr(io, "progress"):
                        io.progress(got, entry["size"])
        if got != entry["size"]:
            raise MirrorError(f"{entry['name']} is {got} bytes, not the pinned {entry['size']}; it was not used.")
        sha = h.hexdigest()
        if sha != entry["sha256"]:
            raise MirrorError(f"{entry['name']} has SHA-256 {sha}, not the pinned {entry['sha256']}; it was deleted "
                              "and not used.")
        part.replace(dest)
        ok = True
    except MirrorError:
        if got > entry["size"] or (got == entry["size"]):
            part.unlink(missing_ok=True)                 # whole but wrong, or too long: never resumed from
        raise
    finally:
        if not ok and not resume and not broke:      # a dropped connection keeps what came, for Retry
            part.unlink(missing_ok=True)
    return dest


def fetch_all(entries: list[dict], folder: Path, tag: str, io=None, lk: dict | None = None) -> list[Path]:
    """Every file, each checked; the total is reported as one progress across them."""
    total = sum(e["size"] for e in entries) or 1
    done = 0
    out = []

    class _Sub:                                  # one file's progress folded into the whole
        def __init__(self, base):
            self.base = base

        def say(self, t):
            if io is not None:
                io.say(t)

        def cancelled(self):
            return bool(io is not None and io.cancelled())

        def progress(self, got, _size):
            if io is not None and hasattr(io, "progress"):
                io.progress(self.base + got, total)

    for e in entries:
        out.append(fetch(e, folder, tag, _Sub(done), lk))
        done += e["size"]
        if io is not None and hasattr(io, "progress"):
            io.progress(done, total)
    if io is not None:
        io.say(f"{len(entries)} files from the module mirror: sizes and SHA-256 match the lock")
    return out
