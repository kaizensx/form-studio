#!/bin/sh
# The Python half of the headless journey image: run by scripts/ui_headless.sh inside the base image (Dockerfile),
# with the uv download cache mounted at /root/.cache/uv, then committed as the image the journeys run in. A change to
# requirements.lock downloads only the wheels that changed.
#
# /ctx holds requirements.lock, this file and lib3mf_standin.py.
set -eu
uv venv -q --python 3.12 /venv
# lib3mf (a build123d dependency for 3MF files) has no Linux arm64 wheel; the journeys never read 3MF through it, so
# a stand-in takes its place (lib3mf_standin.py)
grep -v '^lib3mf==' /ctx/requirements.lock > /tmp/lock.txt
uv pip install -q --python /venv/bin/python --no-deps -r /tmp/lock.txt
uv pip install -q --python /venv/bin/python "PySide6==6.12.0"
SP=$(/venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
if ! /venv/bin/python -c "import lib3mf" 2>/dev/null; then
  mkdir -p "$SP/lib3mf"
  cp /ctx/lib3mf_standin.py "$SP/lib3mf/__init__.py"
fi
/venv/bin/python -c "import PySide6.QtQuick, build123d" >/dev/null
