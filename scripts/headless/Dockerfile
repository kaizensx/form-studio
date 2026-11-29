# Form Studio's interface journeys without a screen: Linux, a virtual X display (Xvfb) and Mesa's software OpenGL,
# the same setup as the CI "ui" job. Used by scripts/ui_headless.sh so journeys never take the developer's desktop.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -q && apt-get install -y -q --no-install-recommends ca-certificates curl git \
      libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 libnss3 libxcomposite1 libxdamage1 libxrandr2 libxtst6 libasound2t64 libfontconfig1 \
      libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
      libxcb-shape0 libxcb-xinerama0 libxcb-xfixes0 libgl1-mesa-dri libglu1-mesa libxrender1 libxi6 libsm6 \
      xvfb xauth prusa-slicer fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_CACHE_DIR=/root/.cache/uv
WORKDIR /deps
# Dependencies only, so the image is rebuilt only when pyproject.toml or requirements.lock change.
COPY pyproject.toml requirements.lock ./
# lib3mf (a build123d dependency for 3MF files) has no Linux arm64 wheel; the journeys never read 3MF through it.
RUN uv venv --python 3.12 /venv && grep -v '^lib3mf==' requirements.lock > lock.txt \
    && uv pip install --python /venv/bin/python --no-deps -r lock.txt \
    && uv pip install --python /venv/bin/python "PySide6==6.12.0" \
    && SP=$(/venv/bin/python -c "import sysconfig; print(sysconfig.get_paths()['purelib'])") \
    && mkdir -p "$SP/lib3mf" \
    && printf '%s\n' '"""Stand-in for lib3mf in the headless image (no Linux arm64 wheel). build123d reads names from it at load' \
         'time (enums such as Lib3MF.ModelUnit); the journeys never write 3MF through it. Any name resolves to a' \
         'placeholder, so import succeeds; calling one says lib3mf is missing."""' \
         'class _Missing:' \
         '    def __getattr__(self, name):' \
         '        if name.startswith("__"):' \
         '            raise AttributeError(name)' \
         '        return _Missing()' \
         '    def __call__(self, *a, **k):' \
         '        raise RuntimeError("lib3mf is not installed in the headless test image")' \
         'Lib3MF = _Missing()' \
         'def __getattr__(name):' \
         '    if name.startswith("__"):' \
         '        raise AttributeError(name)' \
         '    return _Missing()' > "$SP/lib3mf/__init__.py"
WORKDIR /src
