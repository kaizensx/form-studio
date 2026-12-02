#!/bin/bash
# Sign the macOS app bundle, and notarize it when the notary key is there (app-build.yml, docs/RELEASING.md *Signing*).
#
#   scripts/ci/sign_macos.sh "dist/Form Studio.app"
#
# Reads from the environment (each one a repository secret; none is ever printed):
#   CERT_P12          the Developer ID Application certificate and its key, exported as .p12, base64
#   CERT_PASSWORD     the .p12's password
#   IDENTITY          the signing identity, "Developer ID Application: <name> (<team id>)"
#   NOTARY_KEY_P8     an App Store Connect API key (.p8 file), base64       } all three for notarization;
#   NOTARY_KEY_ID     its key id                                            } without them the app is signed
#   NOTARY_ISSUER_ID  its issuer id                                         } with Developer ID, not notarized
#
# Without CERT_P12 the bundle is signed ad hoc, as every build was before (it runs after "Open Anyway"), and the step
# says so. A certificate that is there and fails to import or sign fails the build: a release is never quietly
# unsigned when the owner meant it to be signed.
set -euo pipefail
APP=${1:?usage: sign_macos.sh <app bundle>}
[ -d "$APP" ] || { echo "no app bundle at $APP"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
ENTITLEMENTS="$HERE/../../packaging/entitlements.plist"

if [ -z "${CERT_P12:-}" ]; then
  echo "No macOS signing certificate (MACOS_CERTIFICATE_P12): signing ad hoc, not notarized."
  codesign --force --deep --sign - "$APP"
  exit 0
fi
[ -n "${CERT_PASSWORD:-}" ] && [ -n "${IDENTITY:-}" ] || {
  echo "MACOS_CERTIFICATE_P12 is set but MACOS_CERTIFICATE_PASSWORD or MACOS_SIGNING_IDENTITY is not"; exit 1; }

WORK=$(mktemp -d)
KEYCHAIN="$WORK/signing.keychain-db"
KCPASS=$(openssl rand -hex 24)
cleanup() {
  security delete-keychain "$KEYCHAIN" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

printf '%s' "$CERT_P12" | base64 --decode > "$WORK/cert.p12"
security create-keychain -p "$KCPASS" "$KEYCHAIN"
security set-keychain-settings -lut 3600 "$KEYCHAIN"
security unlock-keychain -p "$KCPASS" "$KEYCHAIN"
security import "$WORK/cert.p12" -k "$KEYCHAIN" -P "$CERT_PASSWORD" -T /usr/bin/codesign >/dev/null
security set-key-partition-list -S apple-tool:,apple: -s -k "$KCPASS" "$KEYCHAIN" >/dev/null
# shellcheck disable=SC2046
security list-keychains -d user -s "$KEYCHAIN" $(security list-keychains -d user | tr -d '"')

echo "Signing with the Developer ID certificate (hardened runtime, secure timestamp)."
codesign --force --deep --options runtime --timestamp --entitlements "$ENTITLEMENTS" \
  --keychain "$KEYCHAIN" --sign "$IDENTITY" "$APP"
codesign --verify --deep --strict --verbose=2 "$APP"

if [ -z "${NOTARY_KEY_P8:-}" ] || [ -z "${NOTARY_KEY_ID:-}" ] || [ -z "${NOTARY_ISSUER_ID:-}" ]; then
  echo "No notary key (APPLE_NOTARY_KEY_P8, APPLE_NOTARY_KEY_ID, APPLE_NOTARY_ISSUER_ID): signed, not notarized."
  exit 0
fi
printf '%s' "$NOTARY_KEY_P8" | base64 --decode > "$WORK/notary.p8"
ditto -c -k --keepParent "$APP" "$WORK/notarize.zip"
echo "Notarizing (waits for Apple's answer)."
xcrun notarytool submit "$WORK/notarize.zip" --key "$WORK/notary.p8" --key-id "$NOTARY_KEY_ID" \
  --issuer "$NOTARY_ISSUER_ID" --wait --timeout 45m
xcrun stapler staple "$APP"
xcrun stapler validate "$APP"
spctl --assess --type execute --verbose=2 "$APP"
echo "Signed, notarized and stapled."
