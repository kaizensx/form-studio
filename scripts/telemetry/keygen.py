"""Make the Ed25519 key the community tuning pack is signed with (the owner runs this once, on their own computer).

    python scripts/telemetry/keygen.py --out ~/form-tuning-signing.key

Writes the private seed (hex) to --out, readable only by you, and prints only the public key. Then:
  1. add the file's content as the repository secret TELEMETRY_TUNING_KEY (the deploy workflow copies it to the
     Worker secret TUNING_SIGNING_KEY), or run `wrangler secret put TUNING_SIGNING_KEY` in services/telemetry;
  2. put the printed public key in form/tuning.py PUBKEY, so the app uses packs signed with it;
  3. keep the file somewhere safe, or delete it once the secret is set.
The private key is never printed.
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from form.modules import ed25519  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out).expanduser()
    if out.exists():
        print(f"{out} exists; not overwritten.")
        return 1
    seed = secrets.token_bytes(32)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(seed.hex() + "\n")
    print(f"private seed written to {out} (mode 600; not shown)")
    print("public key (form/tuning.py PUBKEY): " + ed25519.public_key(seed).hex())
    return 0


if __name__ == "__main__":
    sys.exit(main())
