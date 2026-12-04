"""The fixed list of things a remedy's one button may do. docs/plans/2026-12-04-live-channel.md §7.

A remedy names one action by type; the app decides what that type does (RemedyBtn.qml maps it to a Store call). Live
content can never add a type, run a command, change a setting, send data or install anything without the person's own
click: the worst a published action can do is open a page from the allow-list, or open Settings.

    settings        page      Store.openSettings(page, anchor?)          page on SETTINGS_PAGES; anchor: a row on it
    install         id        Store.openSettings("software", "sw:" + id): opens its row on Modules; the person
                              presses Install there (the remedy's button never starts an install)
    signin          adapter   the agent's own Sign in flow (Store.connectSignIn)
    retry           -         the surface's own Retry (only where the surface has one)
    check_updates   -         Settings › Updates & network
    switch_agent    -         the chat's "Try another model…" menu (chat only)
    open_url        url       Bridge.openLink(url); https, a host on the allow-list (allowed_url)
    copy            text      Bridge.copy(text): at most 200 characters, shown first, never executed

The button's label is the fixed one in LABELS: a pack may word its own only for settings and retry, whose effect
does not depend on the words (a pack-chosen "Fix it" on an install or a link would promise what the button does not do).

An action of a type this version does not know, or with a parameter that does not check out, is dropped: the remedy
still shows its text, with no button (every button acts or is not shown).
"""
from __future__ import annotations

import re
import threading
from urllib.parse import urlsplit

TYPES = ("settings", "install", "signin", "retry", "check_updates", "switch_agent", "open_url", "copy")
# Settings pages Store.openSettings knows (Store.qml); "agents" is read as "chat" there
SETTINGS_PAGES = ("general", "printer", "chat", "agents", "costs", "apps", "appearance", "backups", "updates",
                  "advanced", "privacy", "software", "about", "engines", "modules", "network", "setup")
# a row on that page (Store.openSettings(page, anchor) scrolls to it): a studio.toml key, "sw:<id>", "group:<id>"…
_ANCHOR = re.compile(r"^[a-z][a-z0-9_.:-]{0,79}\Z")
# the surfaces that have a Retry of their own, and those with the agent menu
RETRY_SURFACES = ("chat", "setup", "connect", "study")
SWITCH_SURFACES = ("chat",)
LABELS = {"settings": "Open Settings", "install": "Install…", "signin": "Sign in", "retry": "Retry",
          "check_updates": "Check for updates", "switch_agent": "Use another agent…", "open_url": "Open the page",
          "copy": "Copy"}
# the only types whose label a pack may word itself; every other type shows its fixed label
CUSTOM_LABEL = ("settings", "retry")
MAX_LABEL = 40
MAX_COPY = 200
MAX_URL = 500
# hosts the channel may always point at: Form Studio's own pages
BASE_HOSTS = (("github.com", "/kaizensx/"), ("kaizensx.github.io", "/"))
# hosts shared by many owners: allowed only under an owner (the first path segment) the app already links to
SHARED_HOSTS = ("github.com", "huggingface.co", "raw.githubusercontent.com", "gitlab.com")
# on huggingface.co a kind comes before the owner (/datasets/<owner>/…): the owner is the second segment there
HF_KINDS = ("datasets", "spaces", "models")
_IDENT = re.compile(r"^[a-z][a-z0-9_.-]{0,47}\Z")
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f  ‪-‮⁦-⁩]")
_hosts: list = []
_hosts_lock = threading.Lock()


def plain(v, cap: int, newlines: bool = False) -> str | None:
    """v as plain display text: a string, at most cap characters, no control or direction-override characters
    (a newline only when newlines). None when it is not."""
    if not isinstance(v, str) or len(v) > cap:
        return None
    s = v.replace("\r\n", "\n").replace("\t", " ")
    if not newlines:
        s = s.replace("\n", " ")
    if _CTRL.search(s):                                  # every control character but the newline
        return None
    return s.strip()


def allow_list() -> list[tuple[str, str]]:
    """(host, path prefix) pairs: Form Studio's own pages, plus every page the installer already links to (a method's
    download page or a program's homepage), so a remedy points only where the app itself would."""
    with _hosts_lock:
        if _hosts:
            return list(_hosts)
        got = set(BASE_HOSTS)
        try:
            from .. import installer
            urls = set()
            for sw in installer.REGISTRY:
                urls.add(sw.homepage or "")
                for plat in ("darwin", "windows", "linux"):
                    try:
                        urls.update(m.url or "" for m in sw.methods(plat, {}))
                    except Exception:                    # noqa: BLE001 - a registry entry that cannot list here
                        pass
            for u in urls:
                p = urlsplit(u)
                if p.scheme != "https" or not p.hostname:
                    continue
                host = p.hostname.lower()
                if host in SHARED_HOSTS:
                    seg = [s for s in p.path.split("/") if s]
                    if host == "huggingface.co" and seg and seg[0] in HF_KINDS:
                        if len(seg) >= 2:
                            got.add((host, f"/{seg[0]}/{seg[1]}/"))
                    elif seg:
                        got.add((host, f"/{seg[0]}/"))
                else:
                    got.add((host, "/"))
        except Exception:                                # noqa: BLE001 - the base list still holds
            pass
        _hosts[:] = sorted(got)
        return list(_hosts)


def https_url(url) -> bool:
    """A plain https address (a source a value was read from: shown as a citation, never opened by an action)."""
    if not isinstance(url, str) or len(url) > MAX_URL or _CTRL.search(url) or " " in url:
        return False
    try:
        p = urlsplit(url)
        return p.scheme == "https" and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False


def allowed_url(url) -> bool:
    """https, no credentials or port, a host (and for a shared host, an owner) on the allow-list. The path is taken
    as written: an escape (%) or a backslash, which a browser may decode or normalise into another owner's path, is
    refused, and so is a "." or ".." segment."""
    if not isinstance(url, str) or len(url) > MAX_URL or _CTRL.search(url) or " " in url:
        return False
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError:
        return False
    if p.scheme != "https" or not p.hostname or p.username or p.password or port not in (None, 443):
        return False
    host = p.hostname.lower()
    if "%" in p.path or "\\" in url or any(seg in (".", "..") for seg in p.path.split("/")):
        return False
    path = p.path.rstrip("/") + "/"                     # /kaizensx and /kaizensx/x both sit under /kaizensx/
    return any(host == h and (prefix == "/" or path.startswith(prefix)) for h, prefix in allow_list())


def _install_ids() -> set:
    try:
        from .. import installer
        return {sw.id for sw in installer.REGISTRY}
    except Exception:                                    # noqa: BLE001
        return set()


def _adapter_ids() -> set:
    try:
        from ..agents import ADAPTERS
        return set(ADAPTERS)
    except Exception:                                    # noqa: BLE001
        return set()


def validate(action) -> dict | None:
    """The action as the app will run it ({type, label, ...its one parameter}), or None when it is not one this
    version can run safely."""
    if not isinstance(action, dict):
        return None
    t = action.get("type")
    if t not in TYPES:
        return None
    if t in CUSTOM_LABEL and action.get("label") is not None:
        label = plain(action.get("label"), MAX_LABEL)
        if not label:
            return None
    else:
        label = LABELS[t]                                # fixed: the words cannot promise another effect
    out = {"type": t, "label": label}
    if t == "settings":
        page = action.get("page")
        if page not in SETTINGS_PAGES:
            return None
        out["page"] = "chat" if page == "agents" else page
        anchor = action.get("anchor")
        if isinstance(anchor, str) and _ANCHOR.match(anchor):
            out["anchor"] = anchor
    elif t == "install":
        sid = action.get("id")
        if not isinstance(sid, str) or not _IDENT.match(sid) or sid not in _install_ids():
            return None
        out["id"] = sid
    elif t == "signin":
        aid = action.get("adapter")
        if not isinstance(aid, str) or aid not in _adapter_ids():
            return None
        out["adapter"] = aid
    elif t == "open_url":
        if not allowed_url(action.get("url")):
            return None
        out["url"] = action["url"]
    elif t == "copy":
        text = plain(action.get("text"), MAX_COPY)
        if not text:
            return None
        out["text"] = text
    return out


def fits(action: dict | None, surface: str) -> bool:
    """Can this surface carry out the action? Retry only where the surface has its own, the agent menu only in chat."""
    if not action:
        return False
    if action["type"] == "retry":
        return surface in RETRY_SURFACES
    if action["type"] == "switch_agent":
        return surface in SWITCH_SURFACES
    return True
