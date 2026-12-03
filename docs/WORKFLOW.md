# How work flows on Form Studio

Many agents build in parallel, each in its own worktree, and their branches meet on `dev`. This page is how that
stays organised so nothing is lost. The ledger of what is where is [STATUS.md](STATUS.md); releases follow
[RELEASING.md](RELEASING.md).

## The flow

1. **Branch from `origin/dev`.** `git fetch origin --prune`, then `git switch -c <name> origin/dev` in a worktree of
   its own (`.claude/worktrees/agent-*` or `git worktree add`). Never start from a local `dev` that may be behind.
2. **Commit often, push the branch.** `git push -u origin <name>` after the first commit and after every piece of
   work. A branch that exists only in a worktree is lost when the worktree is cleaned up. Stopping halfway: commit
   `WIP: <what is in progress>` and push it.
3. **Review.** Crops of every screen the change touches, at 200 %, both lights, in `.dev/craft/<branch>/`; the unit
   tests and the journeys that drive what changed (below). Fix the defect class everywhere it occurs, not one place.
4. **Merge into `dev` with `--no-ff`**, from a checkout of an up-to-date `dev`:

   ```
   git fetch origin --prune && git switch dev && git merge --ff-only origin/dev
   git merge --no-ff origin/<name>
   python scripts/status.py --base dev       # the ledger: the branch is now merged; edit the wave table by hand
   git commit -m "Status: <name> merged" docs/STATUS.md
   scripts/premerge.sh <name> <journey> [<journey> ...]
   git push origin dev
   ```

   `premerge.sh` refuses the merge result if anything is wrong; fix it on the merge (or on the branch and merge
   again) before pushing. One merge per branch; when several are ready, merge them one after another and push once.
   The ledger is its own commit after the merge, so the merge commit it cites keeps its hash.
   **Then delete the branch on GitHub** (`git push origin --delete <name>`): its commits live on in `dev`, so
   nothing is lost, and the branch list stays at `main`, `dev` and `ci-assets`. A branch that is superseded rather
   than merged is kept as a tag first: `git tag archive/<name> origin/<name> && git push origin archive/<name>`.
5. **Deploy to the Mac:** `scripts/deploy_mac.sh` from the merged `dev`. It builds, smoke-tests and installs
   `/Applications/Form Studio.app`, keeping a zip of the one before. Do not wait for CI to deploy.
6. **Releases** only as [RELEASING.md](RELEASING.md) says: previews at most weekly, stable every 2 to 4 weeks, patches
   for fixes. `main` is never touched by a feature branch.

Before any commit, tag, release or deploy, check what other sessions are doing: `git fetch`, `git log
origin/dev -5`, `git worktree list`. Sessions share one checkout of `dev`; a second person may have pushed.

## Naming

| Kind | Branch | Example |
|---|---|---|
| A wave of the plan | `wave-<letter>-<word>` | `wave-j-cam`, `wave-ae-af` |
| Several waves in one branch | `waves-<l>-<l>` | `waves-m-n` |
| A design direction or a pass on it | `<direction>-<word>[-N]` | `di-results`, `di-polish-3` |
| A merge of several branches tested together | `integrate-<word>` | `integrate-abc` |
| A fix | `fix-<word>` | `fix-multiplate` |
| A second attempt or continuation | the same name with `-2`, `-3` | `stage-room-3` |

Lower case, hyphens, no names of people or tools. The branch name is what the crops folder, the CHANGELOG and
STATUS.md cite, so pick it once.

## Tests required before a merge

`scripts/premerge.sh <branch> [journeys...]` runs them and refuses on the first failure:

- no conflict markers in any tracked file, and no unmerged paths;
- `ruff check` with the project's rules (`pyproject.toml`, ruff 0.17.6 as CI);
- `tests/test_neutral_names.py` (the neutral-names rule, below);
- the sys.path rule for test modules the branch adds or changes (below);
- the unit-test smoke set: `test_studio test_mcp test_brepstore test_packaging_data test_status`, run from `tests/`;
- the journeys you name: on a Mac natively, in the invisible window; elsewhere (or with `UI_CONTAINER=1`) in the
  Linux container (`scripts/ui_headless.sh`, `UI_JOBS` containers at once).

**No test window is ever seen on the owner's desktop.** The owner works at this Mac while agents test. On a Mac every
journey, `--shot`, `--check` and `--tree` draws its window invisibly by default (`form/app/macghost.py`): the real
app on the real GPU, but a background-only process (no Dock icon, not in Cmd-Tab, never the front app), a window at
alpha 0 that ignores the mouse and stays out of Mission Control, never raised or activated. Journey screenshots
(`ui.shot`) are the real app. `scripts/check_invisible.py <journey> ...` proves it from outside (front app, window
list, screen captures); run it after touching `macghost.py`, `_ghost` in `form/app/main.py` or the focus code in
`form/app/uitest.py`. `FORM_WINDOW_SHOW=1` is the only way to see the window, for a person who asks for it. On
Windows the app refuses these modes unless `FORM_UI_HOST=1` (CI runners). The Linux container
(`scripts/ui_headless.sh [-j N] [--shots] <journey> ...`, screenshots in `.dev/ui-headless/shots/<test>/`) runs the
same journeys with Mesa's software OpenGL: an optional fallback for Linux and CI, not used on the Mac unless asked. Details:
`form/app/qml/CONTRIBUTING-UI.md`.

`test_status` fails when a remote branch is missing from STATUS.md: run `python scripts/status.py` (after `git
fetch origin --prune`). A worktree has no `.venv` of its own; `premerge.sh` uses the main checkout's and puts the
worktree first on `PYTHONPATH`, because that venv has Form Studio installed from the main checkout and would
otherwise test the main checkout's code. Do the same when running tests in a worktree by hand.

Name every journey that drives what the branch changed (`tests/journeys/<name>.py`; the list is
`tests/test_ui_journeys.py`). Before a release: the whole unit suite (`FORM_SKIP_UI=1 python -m unittest discover
-s tests`) and all journeys; the nightly run does both on three systems every night, and the release gate
(`scripts/ci/release_gate.py`) refuses a tag whose commit lacks a passing night.

## Commits

Every commit is authored and committed as the owner, with no AI attribution anywhere: no `Co-Authored-By`, no
"Generated with", no mention of an agent in the message, the PR, the CHANGELOG or the docs.

```
export GIT_AUTHOR_NAME=kaizensx GIT_AUTHOR_EMAIL=186626266+kaizensx@users.noreply.github.com
export GIT_COMMITTER_NAME=kaizensx GIT_COMMITTER_EMAIL=186626266+kaizensx@users.noreply.github.com
```

Messages say what the person gets, in plain words (see `git log origin/dev`). A merge says what it brings and how
conflicts were resolved ("the Bench providers and the counts keep both sides").

## Crops

Review pictures go to `.dev/craft/<branch>/` (ignored by git), named `<screen>-<light>-<width>.png`, for example
`.dev/craft/di-results/bench-dark-1440.png`. Crop at 200 % around what changed; a whole-window shot hides small
defects. Keep the folder until the branch is merged; the merge review reads it. Never claim a screen is fixed without
a crop of it.

## Resolving CHANGELOG and IA conflicts

`CHANGELOG.md` and `docs/design/directions/i/IA.md` conflict on almost every merge, because every branch adds to the
same section. **Keep both sides, always.** Never take "ours" or "theirs" for these files.

- `CHANGELOG.md`: both sides' bullets go under `## Unreleased`, in their sections (Added, Changed, Fixed). Where two
  bullets describe the same feature, keep both and join them only if one simply repeats the other. Counts that
  both sides changed (MCP tool counts) take the number on the merged result: `form tool | wc -l` or the MCP test.
- `IA.md` *Built so far*: every row from both sides. A row the other side rewrote keeps the newer wording and every
  fact from the older one; "Not built" items that one side built leave the list.
- Then search the file for the markers (`premerge.sh` does) and read the merged section once from the top.

## The sys.path rule for test modules

A test module that imports a sibling (`printing_cfg`, `test_studio`, `recon_fixtures`, `modules_fixture`, ...) puts
its own folder first on `sys.path` before that import:

```python
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_studio import ...  # noqa: E402
```

Without it the module passes under `unittest discover -s tests` and fails when run alone
(`python -m unittest tests.test_x`), beside other modules in a shard, or from another working directory.
`premerge.sh` checks the test files a branch adds or changes. Older files that lack it are listed in STATUS.md.

## The neutral-names rule

The app, the README, the docs and the site name **modules, not the projects they are built on** ("Strength", "Board",
"the slicer for Prusa printers", not the solver, the EDA suite or the slicer's product name). The projects are named
in `THIRD_PARTY_NOTICES.md` and Settings › About › Licences only. Code a developer types (code spans, blocks, config
keys, CLI flags) and code comments may keep the names. `tests/test_neutral_names.py` holds the list and the files it
skips (developer records, `docs/plans`, `docs/design`); a merge that fails it is refused.

## The modules mirror

Optional modules (Strength, Board, Mesh-to-CAD, slicers...) install only pinned files from Form Studio's own mirror,
never from a package index at install time.

- **The lock** `form/modules/lock.json` lists every file each module uses per platform, with size and SHA-256. It
  ships with the app; a module changes only when a new lock ships.
- **`scripts/modules/build_mirror.py`** resolves the pins (`form/modules/envs.py`), downloads into a staging folder,
  collects licences and copyleft sources (with a `-complete` archive holding the git submodules for any GitHub
  source whose ref has them: `scripts/modules/complete_source.py`), writes the lock. `--check` verifies staging against the lock offline;
  `--download all` fetches every platform (what publishing needs); `--tools` adds `scripts/modules/tools.json`.
- **`scripts/modules/publish_mirror.py`** uploads a checked staging folder as the release assets of one tag on
  **`kaizensx/form-studio-modules`** (`form/modules/mirror.py` `MIRROR_REPO`). Without `--yes` it only shows what it
  would send. **Only the owner runs it.** A published file never changes under the same tag; a new version is a new
  tag and a new lock.
- **The modules index** (`index.json` on the mirror's `index` branch) says which tag serves which app versions;
  `publish_mirror.py --yes` adds the new tag to it (`--app '>=X.Y.Z'`, else `>=` this checkout's version), through
  `scripts/modules/publish_index.py` (a dry run unless `--yes`). It is add-only: a published entry never changes.
- A branch that changes `envs.py` must rebuild the lock in the same branch, and say in its report that the mirror
  needs a publish before release.
- **The mirror is append-only.** Never delete, replace or edit a release or an asset on it: every tag stays at its
  URLs for as long as anyone may run the Form Studio that ships its lock ([RELEASING.md](RELEASING.md), *Supported
  versions*). `publish_mirror.py` refuses `release delete`, `delete-asset`, `edit`, `--clobber` and `repo delete`;
  `scripts/compat/watch.py mirror-tags` (the watch's daily `mirror` job) fails when any asset of any released lock
  stops resolving. No repository's releases are ever pruned.

## The newest version that passes

**Always move to the newest version of a program or library that passes our real tests, store every version we work
with on the mirror, and check upstream before module work.** Before changing a module, an adapter or the lock, read
the latest compatibility list and the radar's open reports (below), and start from the newest version that works.

- **The compatibility watch** (`.github/workflows/compat-watch.yml`, daily and on demand; `scripts/compat/watch.py`,
  `smoke.py`, `upstream.py`). For every program in the lock it asks upstream (GitHub releases, or the vendor's own
  download page) for versions newer than the pinned one. Each one, on macOS arm64, macOS x86_64, Windows and Linux
  where upstream publishes a build, is downloaded (its published SHA-256 checked when there is one), installed with
  `form/modules/apps.py` into a temporary folder, and run through our adapters: three reference parts sliced with
  G-code invariants (layers, filament, temperatures, time within a band around `scripts/compat/baselines.json`, the
  slicer's own version in the G-code); the board DRC and Gerber and drill export; a routed test board (with the
  Routing module's “Use in Form Studio” switched on in its `studio.toml`, as a person does: it is off on a new
  install); a render, then the GPU path again with its CPU fallback (a runner without a GPU renders with Cycles on
  the CPU, and the crashed run's log is kept in the result); the STEP re-import script; a rendered test file. A jar
  is the program whatever upstream names it. A failed check keeps the end of the program's own log in its message. It runs against dev and against the latest and previous stable
  releases, each with its own adapters checked out from its tag, so every verdict belongs to one Form Studio version.
  Results go to `compat.json` on the `compat` branch of the mirror repository (with `.sha256`, and `.sig` when signed).
  A version that passes on every platform the lock pins is staged and published under a new modules tag and a
  lock-bump pull request is opened here; a failure becomes an issue on the operations repository. Nothing that did
  not run is ever a pass: no build, a failed download, or a release without that adapter stay "untested".
  A source pinned by commit (OpenSCAD's snapshots have no tags) moves to the commit the new build reports
  (`openscad --info`, kept as `build_commit`) or, without one, to upstream's tag for the version; the bump fetches
  that archive and pins its SHA-256, and refuses the program when the commit cannot be found, never the old source
  under the new version's name (`modules-1.1.1` shipped that way; `modules-1.1.2` carries the matching source).
- **`compat.json` only grows.** It carries a `schema` number; fields are added, never renamed or removed, and every
  reader ignores fields and verdicts it does not know (`form/modules/compat.py`; the 1.2.0 reader is frozen in
  `tests/fixtures/compat/reader_v1.py` and tested against today's writer). A change that cannot be additive is
  published as `compat-v2.json` beside the old file, which keeps being updated.
- **The app** reads the list at most once a day (cached, verified; offline it keeps working) and decides per program:
  the person's own copy known to work runs as it is; an unknown version runs a 5-second local test first; a version
  known not to work is flagged with the tested copy one click away; with nothing installed, the pinned copy is
  installed. Settings › Modules shows the verdict on each row.
- **The upstream radar** (`.github/workflows/upstream-radar.yml`, weekly, and daily for new advisories;
  `scripts/compat/radar.py`): for every pinned library (the module environments' pins) and every program, the newer
  versions, their notes (what changed, breaking changes, security), what we could integrate, the advisories (OSV for
  PyPI packages, GitHub for the programs), the watch's verdict and a recommendation (update now, wait, ignore), as
  one issue per item on the private repository `kaizensx/form-studio-ops`. A library whose new version installs,
  imports and passes the module tests gets a lock-bump pull request here.

**Secrets the owner adds** (Settings › Secrets and variables › Actions on `kaizensx/form-studio`):

| Secret | What it is | Scope |
|---|---|---|
| `FORM_OPS_TOKEN` | A fine-grained personal access token, resource owner `kaizensx`, repositories `kaizensx/form-studio`, `kaizensx/form-studio-modules` and `kaizensx/form-studio-ops` | Contents: read and write (releases and the automation's branches here, the `compat` branch and new modules tags on the mirror); Pull requests: read and write (the lock-bump pull requests); Issues: read and write (the reports); Metadata: read |
| `COMPAT_SIGNING_KEY` (optional) | The Ed25519 seed the list is signed with, from `python scripts/compat/keygen.py --out <file>` on the owner's computer; put the printed public key in `form/modules/compat.py` `PUBKEY` in the same change | — |

Without `FORM_OPS_TOKEN` both workflows still run and keep their results as artifacts; nothing is published or
posted. The release (`app.yml`) and the *Unreleased* draft (`release-draft.yml`) are made with `FORM_OPS_TOKEN`, so
`kaizensx` is their author (`scripts/ci/as_owner.sh`, `as_owner`: without the token they fall back to the workflow's
own token and say so in a warning). The signing secrets are listed in [RELEASING.md](RELEASING.md), *Signing*. No
workflow ever prints a secret.

### Automated reports stay private

Failures the automation finds in its own runs are internal: they never become issues on this public repository. Each
one is an issue on the private repository `kaizensx/form-studio-ops`, written with `FORM_OPS_TOKEN`, deduplicated by
title (a failure that keeps failing comments on its open issue; the next pass closes it), and the same text is in the
run's job summary. `scripts/ci/ops_report.py` does this for every reporting workflow:

| Workflow | Issue title on `kaizensx/form-studio-ops` |
|---|---|
| `nightly.yml` | Nightly: dev fails its full tests |
| `release-smoke.yml` | The released app failed its nightly smoke test |
| `links.yml` (weekly) | Broken links in the docs and website |
| `mirror-integrity.yml` | Mirror integrity: the modules mirror fails its weekly check |
| `compat-watch.yml` | compat: *program version* does not work (one per program and version) |
| `upstream-radar.yml` | one per library or program with something newer (once each) |

When the token is missing, cannot read the operations repository, is refused, or that repository is not private, the
report stays in the job summary only and the step prints a `::warning::`. It never falls back to an issue here, and
the step never decides the run's result. Issues people open here (bug reports, show and tell, the Discord `/issue`
requests members agreed to) are handled as before (`triage.yml`, `show-and-tell.yml`, `discord.yml`).

### Only kaizensx commits

The repository's contributors are people: no commit authored or committed by a bot lands on `dev` or `main`.

- **Dependabot** keeps its alerts and opens its weekly pull requests against `dev`, but none is merged as it is.
  `dependabot-land.yml` (every three hours from `main`, or by hand with a pull request number) takes each green one
  (`scripts/ci/dependabot_land.py`: every check passed; an Actions update without a major version lands by itself,
  Python, npm and major updates when a person runs the workflow with their number), applies its diff to the current
  `dev` as a new commit authored and committed by `kaizensx <186626266+kaizensx@users.noreply.github.com>`, and pushes
  it with `FORM_OPS_TOKEN`. When that push is refused, it opens a pull request from the owner's token and squash-merges
  it, so the commit's author is `kaizensx` (GitHub's web-flow commits it). It then closes the Dependabot pull request
  with a short comment and deletes its branch. Without the token nothing lands.
- **The automation's branches** (the compatibility watch's and the radar's lock-bump pull requests) are committed as
  `kaizensx` (`owner_git_identity`) and pushed and opened only with the owner's token (`owner_only` in
  `scripts/ci/as_owner.sh`; no fallback to `github-actions[bot]`). Without the token they are not opened.
- **The guard**: `ci.yml`'s required *Workflows and automation scripts* job fails a pull request into `dev` or `main`,
  and a push to either, when a new commit's author or committer is a bot (dependabot, github-actions, any `*[bot]`;
  `scripts/ci/bot_commits.py`). The exception is GitHub's web-flow committer on a merge or squash made on github.com
  whose author is `kaizensx`. A Dependabot pull request itself is not held to it, since it is never merged as it is.
  `scripts/premerge.sh` runs the same check on the commits a merge brings in.
- Commits that landed before this rule (Dependabot's `1165f939e` on `main`) stay as they are; rewriting history is the
  owner's call.

## Handing off when context runs out

Before the context is gone, leave the next session everything it needs in git, not in the conversation:

1. Commit what is done; commit the rest as `WIP: <what is in progress>`; push the branch.
2. Add a short block at the head of the branch's last commit message, or in STATUS.md's open items on the branch:
   what is done, what is next, what was tried and failed, the journeys and crops still to run, the commands.
3. Say where the crops are (`.dev/craft/<branch>/`) and which are stale.
4. The next session starts from the pushed branch (`git switch -c <name>-2 origin/<name>` or continues `<name>`), reads
   that block and STATUS.md, and never from a worktree it did not create.

A WIP branch that a later branch replaced shows as *superseded* in STATUS.md once its work is in `dev`; it is kept, not
deleted, so its history stays readable.
