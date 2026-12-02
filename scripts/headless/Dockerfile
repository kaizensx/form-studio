# Form Studio's interface journeys without a screen: Linux, a virtual X display (Xvfb) and Mesa's software OpenGL,
# the same setup as the CI "ui" job. This is the base (system packages and uv); scripts/ui_headless.sh adds the Python
# dependencies on top (scripts/headless/deps.sh, with a uv download cache) and commits that as the image it runs.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -q && apt-get install -y -q --no-install-recommends ca-certificates curl git \
      libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libdbus-1-3 libnss3 libxcomposite1 libxdamage1 libxrandr2 libxtst6 libasound2t64 libfontconfig1 \
      libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
      libxcb-shape0 libxcb-xinerama0 libxcb-xfixes0 libgl1-mesa-dri libglu1-mesa libxrender1 libxi6 libsm6 \
      xvfb xauth prusa-slicer fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.5@sha256:f459f6f73a8c4ef5d69f4e6fbbdb8af751d6fa40ec34b39a1ab469acd6e289b7 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_CACHE_DIR=/root/.cache/uv
WORKDIR /src
