#!/bin/sh
# The guard the merge step runs (docs/WORKFLOW.md). Run it in the merge result, before pushing dev:
#
#   git switch dev && git merge --ff-only origin/dev && git merge --no-ff origin/<branch>
#   scripts/premerge.sh <branch> [journey ...]          # e.g. scripts/premerge.sh di-results results bench
#   git push origin dev
#
# It can also run on the branch itself before the merge (HEAD is the branch). It refuses (exit 1) when:
#   - <branch> is not contained in HEAD (merge it first),
#   - a tracked file still holds conflict markers, or the index has unmerged paths,
#   - a commit HEAD adds to BASE has a bot as its author or committer (scripts/ci/bot_commits.py),
#   - ruff check fails (the rules in pyproject.toml, the version CI uses),
#   - tests/test_neutral_names.py fails,
#   - a test module the branch adds or changes imports a sibling without putting its folder on sys.path,
#   - the unit-test smoke set fails,
#   - a named journey fails (tests.test_ui_journeys.Journeys.test_<journey>: on a Mac natively in the invisible
#     window, screenshots in .dev/uitest/<test>/; with UI_CONTAINER=1 or elsewhere in the Linux container by
#     scripts/ui_headless.sh, UI_JOBS containers at once, default 2).
#
# PY picks the interpreter (default: this checkout's .venv, else the main checkout's). BASE is what the branch is
# compared with for "files it changes" (default origin/dev). RUFF_VERSION defaults to CI's.
set -eu
cd "$(dirname "$0")/.."
ROOT=$PWD

if [ $# -lt 1 ]; then
  echo "usage: scripts/premerge.sh <branch> [journey ...]" >&2
  exit 2
fi
BRANCH=$1
shift
BASE=${BASE:-origin/dev}
RUFF_VERSION=${RUFF_VERSION:-0.17.6}

fail() { echo "premerge: REFUSED: $*" >&2; exit 1; }
step() { echo "premerge: $*"; }

if [ -z "${PY:-}" ]; then
  if [ -x .venv/bin/python ]; then
    PY=$ROOT/.venv/bin/python
  else
    MAIN=$(cd "$(git rev-parse --git-common-dir)/.." && pwd)
    PY=$MAIN/.venv/bin/python
  fi
fi
[ -x "$PY" ] || fail "no Python at $PY (set PY=...)"
# The main checkout's .venv has Form Studio installed in development mode from the main checkout: without this, a
# worktree's tests would import the main checkout's `form` and test the wrong code.
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"

REF=$BRANCH
git rev-parse --verify -q "$REF^{commit}" >/dev/null || REF=origin/$BRANCH
git rev-parse --verify -q "$REF^{commit}" >/dev/null || fail "no branch $BRANCH (locally or on origin)"
git merge-base --is-ancestor "$REF" HEAD || fail "$REF is not in HEAD: merge it first (git merge --no-ff $REF)"
step "checking $REF in HEAD $(git rev-parse --short HEAD)"

step "conflict markers"
if [ -n "$(git ls-files -u)" ]; then
  git ls-files -u | cut -f2 | sort -u >&2
  fail "unmerged paths in the index"
fi
MARKS=$(git grep -I -n -E '^(<{7}|>{7})( |$)|^={7}$' -- . 2>/dev/null || true)
if [ -n "$MARKS" ]; then
  echo "$MARKS" | head -40 >&2
  fail "conflict markers remain in tracked files"
fi

step "only kaizensx commits"
python3 scripts/ci/bot_commits.py git "$BASE..HEAD" || fail "a bot authored or committed a commit (scripts/ci/bot_commits.py)"

step "ruff check"
if command -v ruff >/dev/null 2>&1 && ruff --version | grep -q "$RUFF_VERSION"; then
  ruff check . || fail "ruff check"
elif command -v uvx >/dev/null 2>&1; then
  uvx --quiet "ruff@$RUFF_VERSION" check . || fail "ruff check"
elif "$PY" -m ruff --version >/dev/null 2>&1; then
  "$PY" -m ruff check . || fail "ruff check"
else
  fail "ruff not found (install it, or uv for uvx)"
fi

step "neutral names"
FORM_SKIP_UI=1 "$PY" -m unittest -q tests.test_neutral_names || fail "test_neutral_names"

step "sys.path rule for test modules the branch changes"
MB=$(git merge-base "$BASE" "$REF" 2>/dev/null || echo "")
CHANGED=""
[ -n "$MB" ] && CHANGED=$(git diff --name-only --diff-filter=AM "$MB" -- 'tests/test_*.py' || true)
if [ -n "$CHANGED" ]; then
  # shellcheck disable=SC2086
  "$PY" - $CHANGED <<'EOF' || fail "a test module imports a sibling without sys.path (docs/WORKFLOW.md)"
import re
import sys
from pathlib import Path

tests = Path("tests")
siblings = {p.stem for p in tests.glob("*.py")} | {p.name for p in tests.iterdir() if (p / "__init__.py").exists()}
bad = []
for name in sys.argv[1:]:
    f = Path(name)
    if not f.exists():
        continue
    s = f.read_text()
    used = set(re.findall(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", s, re.M)) & (siblings - {f.stem})
    own = re.search(r"sys\.path\.insert\(0,\s*(str\((Path\(__file__\)\.resolve\(\)\.parent|HERE|ROOT / \"tests\")\)"
                    r"|os\.path\.dirname\(os\.path\.abspath\(__file__\)\))\)", s)
    if used and not own:
        bad.append(f"{name}: imports {', '.join(sorted(used))}")
for b in bad:
    print("  " + b, file=sys.stderr)
sys.exit(1 if bad else 0)
EOF
fi

step "ledger"
# the ledger follows git: new agent branches appear on the remote all the time, so the merge writes it fresh
# (commit docs/STATUS.md after the merge, as docs/WORKFLOW.md says)
"$PY" scripts/status.py >/dev/null || fail "ledger"

step "unit-test smoke set"
(cd tests && FORM_SKIP_UI=1 "$PY" -m unittest -q test_studio test_mcp test_brepstore test_packaging_data test_status) \
  || fail "unit-test smoke set"

if [ $# -gt 0 ]; then
  # Never a window anyone sees. On a Mac the journeys run natively, on the real GPU, in the invisible window
  # (form/app/macghost.py; scripts/check_invisible.py proves it); UI_CONTAINER=1, or any other system, runs them in
  # the Linux container instead (scripts/ui_headless.sh; UI_JOBS containers at once).
  if [ "$(uname -s)" = Darwin ] && [ "${UI_CONTAINER:-0}" != 1 ]; then
    step "journeys, natively in the invisible window: $*"
    TESTS=""
    for J in "$@"; do TESTS="$TESTS tests.test_ui_journeys.Journeys.test_${J#test_}"; done
    # shellcheck disable=SC2086
    env -u FORM_WINDOW_SHOW FORM_UI_TESTS=1 FORM_UI_SHOTS="$ROOT/.dev/uitest" FORM_UI_SHOTS_PER_TEST=1 \
      "$PY" -m unittest -q $TESTS || fail "journeys"
  else
    step "journeys in the headless container: $*"
    SRC=$ROOT scripts/ui_headless.sh -j "${UI_JOBS:-2}" "$@" || fail "journeys (.dev/ui-headless/runs/<test>.log)"
  fi
fi

step "passed: $REF may be pushed with HEAD $(git rev-parse --short HEAD)"
