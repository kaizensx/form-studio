#!/bin/sh
# Run Form Studio's interface journeys on a virtual screen in a Linux container, so nothing opens on this desktop
# and nothing takes the keyboard or the mouse. This is the only way journeys run on a developer's Mac or PC
# (tests/test_ui_journeys.py refuses a desktop window there unless FORM_UI_HOST=1, which only CI runners set).
#
#   scripts/ui_headless.sh                         # every journey, one container
#   scripts/ui_headless.sh -j 3                    # every journey, three containers at once
#   scripts/ui_headless.sh home stage_space        # by name (test_home, or tests.test_ui_journeys.Journeys.test_home)
#   scripts/ui_headless.sh --shots bracket_by_hand # one journey, then list its screenshots to look at
#   scripts/ui_headless.sh -e FORM_SPACE_REPORT=1 stage_space    # an environment variable for the journeys
#   SRC=/path/to/worktree scripts/ui_headless.sh   # run another checkout (an agent's worktree)
#
# Screenshots land in .dev/ui-headless/shots/<test>/ (a failure's picture and item tree too), the log in
# .dev/ui-headless/last.log, one log per test with -j in .dev/ui-headless/runs/<test>.log.
# Needs Docker (Colima on a Mac: `colima start`). The image is built once per Dockerfile and requirements.lock and
# reused; uv's downloads are kept in the Docker volume form-studio-uv-cache.
set -eu
cd "$(dirname "$0")/.."
HERE=$PWD
SRC=${SRC:-$PWD}
SRC=$(cd "$SRC" && pwd)
OUT="$HERE/.dev/ui-headless"
JOBS=1
SHOTS=0
mkdir -p "$OUT/shots" "$OUT/runs"
ENVF="$OUT/env.$$"
: > "$ENVF"
trap 'rm -f "$ENVF"' EXIT
# a CI runner's own settings reach the journeys in the container as they reach them on Windows and macOS: CI (the
# allowances written for shared runners) and FORM_UI_RETRY (one more run for runner noise, said as "flaky retry")
for v in CI FORM_UI_RETRY; do
  eval "val=\${$v:-}"
  if [ -n "$val" ]; then echo "$v=$val" >> "$ENVF"; fi
done

# ---- one test in its own container (the -j workers call this script back) ----
if [ "${1:-}" = "__one" ]; then
  T=$2
  N=${T##*.}
  rm -rf "$OUT/shots/$N"
  START=$(date +%s)
  set +e
  # shellcheck disable=SC2086
  docker run --rm --init --name "form-ui-$N-$$" -v "$SRC":/mnt/src:ro -v "$OUT":/out -v form-studio-uv-cache:/root/.cache/uv \
    -v "$HERE/scripts/headless":/runner:ro --env-file "$UI_ENVF" "$UI_IMG" sh /runner/run.sh "$T" > "$OUT/runs/$N.log" 2>&1
  RC=$?
  set -e
  S=$(( $(date +%s) - START ))
  if [ "$RC" = 0 ]; then echo "ok    ${S}s  $N"; else echo "FAIL  ${S}s  $N   (.dev/ui-headless/runs/$N.log)"; fi
  echo "$RC $S $N" >> "$OUT/runs/summary"
  exit 0
fi

while [ $# -gt 0 ]; do
  case $1 in
    -j|--jobs) JOBS=$2; shift 2 ;;
    -j*) JOBS=${1#-j}; shift ;;
    --shots) SHOTS=1; shift ;;
    -e|--env) echo "$2" >> "$ENVF"; shift 2 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    --) shift; break ;;
    *) break ;;
  esac
done

# ---- the image: the base (Dockerfile) and the Python dependencies on top, each built once and reused ----
h() { cat "$@" | shasum | cut -c1-12; }
BASE=form-studio-ui-base:$(h scripts/headless/Dockerfile)
IMG=form-studio-ui:$(h scripts/headless/Dockerfile requirements.lock scripts/headless/deps.sh scripts/headless/lib3mf_standin.py)
if ! docker image inspect "$IMG" >/dev/null 2>&1; then
  LOCK=${TMPDIR:-/tmp}/form-studio-ui-build.lock          # two checkouts building at once wait for each other
  i=0
  until mkdir "$LOCK" 2>/dev/null; do
    i=$((i + 1)); [ $i -gt 900 ] && { echo "ui_headless: $LOCK is held for 15 minutes; remove it if no build runs" >&2; exit 1; }
    sleep 1
  done
  trap 'rm -f "$ENVF"; rmdir "$LOCK" 2>/dev/null || true' EXIT
  if ! docker image inspect "$IMG" >/dev/null 2>&1; then
    CTX="$OUT/image.$$"            # only what the image needs, not the whole checkout (inside the home folder,
    mkdir -p "$CTX"                # which Colima shares with its VM; a temporary folder is not shared)
    cp requirements.lock scripts/headless/Dockerfile scripts/headless/deps.sh scripts/headless/lib3mf_standin.py "$CTX"/
    if ! docker image inspect "$BASE" >/dev/null 2>&1; then
      echo "Building the headless test image's base (system packages; once per Dockerfile)"
      docker build -q -t "$BASE" -f "$CTX/Dockerfile" "$CTX" >/dev/null
    fi
    echo "Adding the Python dependencies (once per requirements.lock; downloads are cached)"
    B="form-ui-deps-$$"
    docker rm -f "$B" >/dev/null 2>&1 || true
    docker run --name "$B" -v form-studio-uv-cache:/root/.cache/uv -v "$CTX":/ctx:ro "$BASE" sh /ctx/deps.sh
    docker commit --change 'WORKDIR /src' "$B" "$IMG" >/dev/null
    docker rm "$B" >/dev/null
    rm -rf "$CTX"
    # keep the three newest images; older ones are for requirements nobody runs any more
    docker images form-studio-ui --format '{{.CreatedAt}}\t{{.Repository}}:{{.Tag}}' | sort -r | tail -n +4 | cut -f2 \
      | xargs -r docker rmi >/dev/null 2>&1 || true
  fi
  rmdir "$LOCK" 2>/dev/null || true
fi

# ---- which tests ----
TESTS=""
for a in "$@"; do
  case $a in
    tests.*) TESTS="$TESTS $a" ;;
    test_*) TESTS="$TESTS tests.test_ui_journeys.Journeys.$a" ;;
    *) TESTS="$TESTS tests.test_ui_journeys.Journeys.test_$a" ;;
  esac
done
if [ -z "$TESTS" ] || { [ "$JOBS" -gt 1 ] && [ "$TESTS" = " tests.test_ui_journeys" ]; }; then
  if [ "$JOBS" -gt 1 ]; then TESTS=$(python3 scripts/ci/ui_shards.py --shards 1 --index 1); else TESTS=tests.test_ui_journeys; fi
fi
# shellcheck disable=SC2086
TESTS=$(printf '%s\n' $TESTS | awk '!seen[$0]++' | tr '\n' ' ')       # each once (they share a log and a folder)
# shellcheck disable=SC2086
COUNT=$(echo $TESTS | wc -w | tr -d ' ')
# a journey's app takes up to about 2.5 GB at its peak: more containers than the Docker VM's memory holds at 3 GB
# each are killed by its out-of-memory killer (exit -9), so -j is capped there
MAXJ=$(( $(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0) / 3221225472 ))
[ "$MAXJ" -lt 1 ] && MAXJ=1
if [ "$JOBS" -gt "$MAXJ" ]; then
  echo "ui_headless: -j $JOBS needs about $((JOBS * 3)) GB; the Docker VM has room for $MAXJ (colima start --memory N raises it)"
  JOBS=$MAXJ
fi
START=$(date +%s)

if [ "$JOBS" -le 1 ]; then
  # one container runs them in turn. The journeys' exit code is kept through the log's pipe (sh has no pipefail):
  # a failing journey fails this script.
  for t in $TESTS; do case $t in *.test_*) rm -rf "$OUT/shots/${t##*.}" ;; esac; done
  rm -f "$OUT/rc"
  # shellcheck disable=SC2086
  { docker run --rm --init --name "form-ui-$$" -v "$SRC":/mnt/src:ro -v "$OUT":/out -v form-studio-uv-cache:/root/.cache/uv \
      -v "$HERE/scripts/headless":/runner:ro --env-file "$ENVF" "$IMG" sh /runner/run.sh $TESTS 2>&1; echo $? > "$OUT/rc"; } \
    | tee "$OUT/last.log"
  RC=$(cat "$OUT/rc" 2>/dev/null || echo 1)
else
  # one container per test, JOBS at a time; each test's log in runs/<test>.log
  rm -f "$OUT/runs/summary"
  echo "ui_headless: $COUNT tests, $JOBS containers at once"
  export UI_IMG="$IMG" UI_ENVF="$ENVF" SRC
  # shellcheck disable=SC2086
  printf '%s\n' $TESTS | xargs -P "$JOBS" -I{} sh "$0" __one {} | tee "$OUT/last.log"
  FAILED=$(awk '$1 != 0' "$OUT/runs/summary" | wc -l | tr -d ' ')
  echo "ui_headless: $((COUNT - FAILED)) of $COUNT passed" | tee -a "$OUT/last.log"
  [ "$FAILED" = 0 ] && echo 0 > "$OUT/rc" || echo 1 > "$OUT/rc"
  RC=$(cat "$OUT/rc")
fi
echo "ui_headless: wall time $(( $(date +%s) - START )) s for $COUNT test(s)" | tee -a "$OUT/last.log"
if [ "$SHOTS" = 1 ]; then
  echo "ui_headless: screenshots"
  for t in $TESTS; do find "$OUT/shots/${t##*.}" -name '*.png' 2>/dev/null | sort; done
fi
exit "$(cat "$OUT/rc" 2>/dev/null || echo 1)"
