#!/bin/bash
# Authenticode-sign the Windows app's executables (app-build.yml, docs/RELEASING.md *Signing*).
#
#   scripts/ci/sign_windows.sh dist/FORM
#
# Reads from the environment (repository secrets; none is ever printed):
#   CERT_PFX        the code-signing certificate and its key, exported as .pfx, base64
#   CERT_PASSWORD   the .pfx's password
#   TIMESTAMP_URL   an RFC 3161 timestamp server (repository variable WINDOWS_TIMESTAMP_URL; default DigiCert's)
#
# Every .exe in the folder is signed (SHA-256, timestamped) and then verified. Without CERT_PFX nothing is signed, as
# every build was before, and the step says so. A certificate that is there and fails to sign fails the build.
set -euo pipefail
DIR=${1:?usage: sign_windows.sh <app folder>}
[ -d "$DIR" ] || { echo "no app folder at $DIR"; exit 1; }
if [ -z "${CERT_PFX:-}" ]; then
  echo "No Windows signing certificate (WINDOWS_CERTIFICATE_PFX): the executables stay unsigned."
  exit 0
fi
[ -n "${CERT_PASSWORD:-}" ] || { echo "WINDOWS_CERTIFICATE_PFX is set but WINDOWS_CERTIFICATE_PASSWORD is not"; exit 1; }
TS=${TIMESTAMP_URL:-http://timestamp.digicert.com}

# the newest signtool of the installed Windows SDKs
SIGNTOOL=$(find "/c/Program Files (x86)/Windows Kits/10/bin" -path '*x64/signtool.exe' 2>/dev/null | sort -V | tail -1)
[ -n "$SIGNTOOL" ] || { echo "signtool.exe not found (Windows SDK)"; exit 1; }

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
printf '%s' "$CERT_PFX" | base64 --decode > "$WORK/cert.pfx"
mapfile -t EXES < <(find "$DIR" -type f -iname '*.exe' | sort)
[ "${#EXES[@]}" -gt 0 ] || { echo "no executables in $DIR"; exit 1; }
echo "Signing ${#EXES[@]} executables (SHA-256, timestamp $TS)."
"$SIGNTOOL" sign /f "$(cygpath -w "$WORK/cert.pfx")" /p "$CERT_PASSWORD" /fd SHA256 /tr "$TS" /td SHA256 "${EXES[@]}"
"$SIGNTOOL" verify /pa "${EXES[@]}"
echo "Signed and verified."
