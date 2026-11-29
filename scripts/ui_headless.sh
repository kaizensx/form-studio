#!/bin/sh
# Run Form Studio's interface journeys on a virtual screen in a Linux container, so nothing opens on this desktop
# and nothing takes the keyboard or the mouse.
#
#   scripts/ui_headless.sh                         # every journey
#   scripts/ui_headless.sh tests.test_ui_journeys.Journeys.test_home
#   SRC=/path/to/worktree scripts/ui_headless.sh   # run another checkout (an agent's worktree)
#
# Screenshots land in .dev/ui-headless/shots. Needs Docker (Colima: `colima start`).
set -eu
cd "$(dirname "$0")/.."
SRC=${SRC:-$PWD}
OUT="$PWD/.dev/ui-headless"
mkdir -p "$OUT/shots"
IMG=form-studio-ui:$(cat pyproject.toml requirements.lock scripts/headless/Dockerfile | shasum | cut -c1-12)
if ! docker image inspect "$IMG" >/dev/null 2>&1; then
  CTX=$(mktemp -d)                 # only what the image needs, not the whole checkout
  cp pyproject.toml requirements.lock scripts/headless/Dockerfile "$CTX"/
  echo "Building the headless test image (first run only, a few minutes)"
  docker build -q -t "$IMG" "$CTX" >/dev/null
  rm -rf "$CTX"
fi
TESTS=${*:-tests.test_ui_journeys}
# The checkout is copied inside the container (read-only mount), so its .venv and build files are never touched.
# The journeys' exit code is kept through the log's pipe (sh has no pipefail): a failing journey fails this script.
rm -f "$OUT/rc"
{ docker run --rm -v "$SRC":/mnt/src:ro -v "$OUT":/out "$IMG" sh -c "
  set -e
  tar -C /mnt/src --exclude=./.venv --exclude=./.git --exclude=./dist --exclude=./build --exclude=./.claude -cf - . | tar -C /src -xf -
  uv pip install -q --python /venv/bin/python --no-deps -e /src
  export FORM_UI_TESTS=1 FORM_UI_SHOTS=/out/shots FORM_UI_STUDIO_TOML=/src/.github/ci-prusa.toml FORM_DATA=/tmp/form-data HOME=/tmp/home
  mkdir -p \$HOME
  xvfb-run -a -s '-screen 0 1920x1200x24' /venv/bin/python -m unittest -v $TESTS" 2>&1; echo $? > "$OUT/rc"; } \
  | tee "$OUT/last.log"
exit "$(cat "$OUT/rc" 2>/dev/null || echo 1)"
