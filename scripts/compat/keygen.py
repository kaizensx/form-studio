"""Make the Ed25519 key the compatibility list is signed with (the owner runs this once, on their own computer).

    python scripts/compat/keygen.py --out ~/form-compat-signing.key

Writes the private seed (hex) to --out, readable only by you, and prints only the public key. Then:
  1. add the file's content as the repository secret COMPAT_SIGNING_KEY (Settings › Secrets and variables › Actions);
  2. put the printed public key in form/modules/compat.py PUBKEY, so the app requires the signature from then on;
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
    print("public key: " + ed25519.public_key(seed).hex())
    return 0


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
