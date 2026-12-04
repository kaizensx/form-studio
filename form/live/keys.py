"""The public keys Form Studio Live content is signed with (Ed25519, hex). docs/plans/2026-12-04-live-channel.md §3.

    LIVE_PUBKEYS   the `live` key: the index (and through its hashes every pack). Display text (T0) and agent text (T1).
    ROOT_PUBKEYS   the `root` key: install recipe changes (T2) only. Kept offline on the owner's computer, never in CI.

Two slots per tier allow a rotation: a new key is added here one release before it is used, and the index carries
signatures from both keys while versions that know only the old one are supported.

An empty tuple means that tier is off (with LIVE_PUBKEYS empty, Live is off altogether: nothing is fetched). The owner
made the keys with scripts/live/keygen.py and pasted the printed public halves here; the private halves stay on the
owner's computer (the live one also as the secret LIVE_SIGNING_KEY of the GitHub Environment live-publish). A private
key never enters this repository. Tests never use these keys: they make their own and name them with the override
below.

FORM_LIVE_PUBKEY and FORM_LIVE_ROOT_PUBKEY (comma-separated hex) replace these only when the index is local: a file://
URL (tests, and the owner trying a pack with scripts/live/try.py) or an http(s) address on this computer (localhost,
127.0.0.1, ::1). An index from any other address, the published one included, is checked against the keys in this file
whatever the environment says; a test run is no exception.
"""
from __future__ import annotations

import os
import re

# the second slot of each tier is kept free for a rotation (add the next key here one release before it signs)
LIVE_PUBKEYS: tuple[str, ...] = ("dbd2f71eb1757c9927c2f21f6eba38ba9cf80d83ccb57b64ae7fd72ec238a75e",)
ROOT_PUBKEYS: tuple[str, ...] = ("2dcb16330eea0e39f728b6d0619fe4722427aa0340e6bf31c520971e59a6fb80",)

_HEX = re.compile(r"^[0-9a-f]{64}\Z")


def _clean(keys) -> tuple[str, ...]:
    return tuple(k for k in (str(x).strip().lower() for x in keys) if _HEX.match(k))


_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def override_allowed(url: str) -> bool:
    """The environment may name test keys only for a local index: file://, or http(s) on this computer."""
    u = str(url or "")
    if u.startswith("file:"):
        return True
    try:
        from urllib.parse import urlsplit
        p = urlsplit(u)
        return p.scheme in ("http", "https") and (p.hostname or "").lower() in _LOCAL_HOSTS
    except ValueError:
        return False


def _env(name: str, url: str) -> tuple[str, ...] | None:
    raw = os.environ.get(name, "").strip()
    if not raw or not override_allowed(url):
        return None
    return _clean(raw.split(","))


def live_keys(url: str = "") -> tuple[str, ...]:
    got = _env("FORM_LIVE_PUBKEY", url)
    return got if got is not None else _clean(LIVE_PUBKEYS)


def root_keys(url: str = "") -> tuple[str, ...]:
    got = _env("FORM_LIVE_ROOT_PUBKEY", url)
    return got if got is not None else _clean(ROOT_PUBKEYS)


def key_id(pub_hex: str) -> str:
    """The short name an index signature carries for its key: the first 8 hex digits of the public key."""
    return str(pub_hex or "")[:8].lower()
