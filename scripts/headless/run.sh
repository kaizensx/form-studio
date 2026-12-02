#!/bin/sh
# Inside the headless container (scripts/ui_headless.sh): copy the checkout from its read-only mount, so its .venv
# and build files are never touched, install it, and run the named tests on a virtual screen.
#   sh /runner/run.sh tests.test_ui_journeys.Journeys.test_home ...
# /runner is this folder of the runner's checkout; the tested checkout (SRC) is at /mnt/src.
set -e
tar -C /mnt/src --exclude=./.venv --exclude=./.git --exclude=./dist --exclude=./build --exclude=./.claude --exclude=./.dev \
  -cf - . | tar -C /src -xf -
uv pip install -q --python /venv/bin/python --no-deps -e /src
export FORM_UI_TESTS=1 FORM_UI_SHOTS=/out/shots FORM_UI_SHOTS_PER_TEST=1 FORM_UI_STUDIO_TOML=/src/.github/ci-prusa.toml \
  FORM_DATA=/tmp/form-data HOME=/tmp/home
mkdir -p "$HOME"
exec xvfb-run -a -s '-screen 0 1920x1200x24' /venv/bin/python -m unittest -v "$@"
