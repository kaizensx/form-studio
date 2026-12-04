"""A Form Studio Live channel on disk for tests: a test key made here (never the real ones), packs and a signed index
in a temp folder, read by the app over file:// (form/live). Used by tests/test_live_*.py and the remedy journey."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import secrets
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from form import live
from form.live import publish
from form.live import verify as V

APP = {"min": "1.0.0", "below": "99.0.0"}
FMT = "%Y-%m-%dT%H:%M:%SZ"


def stamp(days: float = 0) -> str:
    return (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=days)).strftime(FMT)


class Kit:
    """A live/ folder with its own key. pack(...) writes a pack; index(...) signs an index pointing at packs."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.root = self.tmp / "live"
        self.data = self.tmp / "data"
        (self.root / "packs").mkdir(parents=True, exist_ok=True)
        (self.root / "v1").mkdir(parents=True, exist_ok=True)
        self.data.mkdir(parents=True, exist_ok=True)
        self.seed = secrets.token_bytes(32)
        self.pub = publish.public_key(self.seed)
        self.root_seed = secrets.token_bytes(32)
        self.root_pub = publish.public_key(self.root_seed)

    @property
    def url(self) -> str:
        return (self.root / "v1" / "index.json").as_uri()

    def cfg(self, **updates) -> dict:
        return {"data": {"dir": str(self.data)}, "updates": {"check": True, "live": True, **updates}}

    def pack(self, app: dict | None = None, serial: int = 1, rollout: int = 100, **sections) -> dict:
        body = {"schema": 1, "kind": V.PACK_KIND, "serial": serial, "app": app or APP, **sections}
        data = V.pack_bytes(body)
        sha = hashlib.sha256(data).hexdigest()
        name = f"pack-{sha[:12]}.json.gz"
        (self.root / "packs" / name).write_bytes(data)
        return {"app": app or APP, "pack_schema": 1, "sha256": sha, "size": len(data), "url": name, "rollout": rollout}

    def index_env(self, entries: list, serial: int = 1, issued: str | None = None, expires: str | None = None,
                  revoked=(), seeds=None, kind: str = V.INDEX_KIND, extra: dict | None = None) -> dict:
        body = {"schema": 1, "kind": kind, "serial": serial, "issued": issued or stamp(-1),
                "expires": expires or stamp(44), "packs": entries, "revoked": list(revoked), "notice": "",
                **(extra or {})}
        text = json.dumps(body, sort_keys=True, separators=(",", ":"))
        return {"body": text, "sigs": [{"key": publish.public_key(s)[:8], "sig": publish.sign(s, text.encode()).hex()}
                                       for s in (seeds or [self.seed])]}

    def index(self, entries: list, **kw) -> dict:
        env = self.index_env(entries, **kw)
        (self.root / "v1" / "index.json").write_text(json.dumps(env), encoding="utf-8")
        return env

    def recipes(self, ops: list, serial: int = 1, app: dict | None = None, seed: bytes | None = None) -> dict:
        body = json.dumps({"kind": V.RECIPES_KIND, "serial": serial, "app": app or APP, "ops": ops}, sort_keys=True)
        return {"body": body, "sig": publish.sign(seed or self.root_seed, body.encode()).hex()}

    def env(self, **extra) -> dict:
        return {"FORM_LIVE_URL": self.url, "FORM_LIVE_PUBKEY": self.pub, "FORM_LIVE_ROOT_PUBKEY": self.root_pub,
                "FORM_LIVE_DEV": "1", "FORM_NO_LIVE": "", "FORM_NO_UPDATE_CHECK": "", "FORM_DATA": str(self.data),
                **extra}

    @contextmanager
    def active(self, version: str = "1.1.0", **extra):
        """The app reads this channel: environment set, the version pinned, memos cleared before and after."""
        live._memo.clear()
        live._cfg_cache.clear()
        with mock.patch.dict(os.environ, self.env(**extra)), mock.patch.object(live, "version", lambda: version):
            live._cfg_cache.update(cfg=self.cfg(), at=9e18, sig=live._config_sig())
            try:
                yield self
            finally:
                live._memo.clear()
                live._cfg_cache.clear()

    def publish(self, version: str = "1.1.0", **sections) -> dict:
        """A pack with these sections, a signed index, fetched into the cache: the app now uses it."""
        e = self.pack(**sections)
        self.index([e])
        return live.refresh(self.cfg(), force=True)


REMEDY = {"id": "gemini_quota", "mode": "fallback",
          "match": {"surface": ["chat", "connect"], "adapter": ["gemini"], "any": ["resource_exhausted", "quota exceeded"]},
          "message": "{label}'s quota for this key is used up.", "hint": "Add billing to the key's project.",
          "action": {"type": "settings", "page": "chat", "label": "Open Agents & models"}}

SETUP_REMEDY = {"id": "parts_fake_fail", "mode": "fallback",
                "match": {"surface": ["setup"], "software": ["parts"], "any": ["simulated failure"]},
                "message": "This failure is a known one: the download server was busy.",
                "hint": "Open Settings › Modules and press Install again in a minute.",
                "action": {"type": "settings", "page": "software", "label": "Open Modules"}}
# the same remedy with an install action and a pack-chosen label: the button shows the app's own label and opens the
# module's row; it never starts the install (tests/journeys/install_remedy.py)
SETUP_INSTALL_REMEDY = {**SETUP_REMEDY, "action": {"type": "install", "id": "parts", "label": "Fixed, nothing to do"}}
