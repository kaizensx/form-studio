"""Remove secrets from files before they are kept as Actions artifacts or printed.

    python scripts/discord/scrub.py discord-*.json

Drops every "token" field (a webhook's token, an interaction's token), and replaces the bot token's value (from
DISCORD_BOT_TOKEN), anything shaped like a Discord bot token and every webhook address with [redacted]. A file that
is not JSON is scrubbed as text. Exits non-zero only when a file cannot be written.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

SECRET_KEYS = {"token", "access_token", "refresh_token", "client_secret", "password"}
PATTERNS = [
    re.compile(r"[MNO][A-Za-z0-9_-]{23,27}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,40}"),       # a bot token's shape
    re.compile(r"https://(?:\w+\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[A-Za-z0-9_-]+"),
]
REDACTED = "[redacted]"


def scrub_text(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, REDACTED)
    for p in PATTERNS:
        text = p.sub(REDACTED, text)
    return text


def scrub(value, secrets: list[str]):
    if isinstance(value, dict):
        return {k: (REDACTED if k in SECRET_KEYS and v else scrub(v, secrets)) for k, v in value.items()}
    if isinstance(value, list):
        return [scrub(v, secrets) for v in value]
    if isinstance(value, str):
        return scrub_text(value, secrets)
    return value


def secrets_from_env() -> list[str]:
    return [os.environ.get(k, "").strip() for k in ("DISCORD_BOT_TOKEN", "CLOUDFLARE_API_TOKEN", "GITHUB_TOKEN")
            if len(os.environ.get(k, "").strip()) >= 8]


def main(paths: list[str]) -> int:
    secrets = secrets_from_env()
    for p in map(Path, paths):
        if not p.is_file():
            continue
        raw = p.read_text(encoding="utf-8", errors="replace")
        try:
            out = json.dumps(scrub(json.loads(raw), secrets), indent=1, ensure_ascii=False)
        except ValueError:
            out = scrub_text(raw, secrets)
        if out != raw:
            p.write_text(out, encoding="utf-8")
        print(f"scrubbed {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
