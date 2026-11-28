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
- the journeys you name, each `FORM_UI_TESTS=1 python -m unittest tests.test_ui_journeys.Journeys.test_<name>`.

`test_status` fails when a remote branch is missing from STATUS.md: run `python scripts/status.py` (after `git
fetch origin --prune`). A worktree has no `.venv` of its own; `premerge.sh` uses the main checkout's and puts the
worktree first on `PYTHONPATH`, because that venv has Form Studio installed from the main checkout and would
otherwise test the main checkout's code. Do the same when running tests in a worktree by hand.

Name every journey that drives what the branch changed (`tests/journeys/<name>.py`; the list is
`tests/test_ui_journeys.py`). Before a release: the whole unit suite (`FORM_SKIP_UI=1 python -m unittest discover
-s tests`) and all journeys.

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
skips (developer records, `docs/plans`, `docs/research`, `docs/design`); a merge that fails it is refused.

## The modules mirror

Optional modules (Strength, Board, Mesh-to-CAD, slicers...) install only pinned files from Form Studio's own mirror,
never from a package index at install time.

- **The lock** `form/modules/lock.json` lists every file each module uses per platform, with size and SHA-256. It
  ships with the app; a module changes only when a new lock ships.
- **`scripts/modules/build_mirror.py`** resolves the pins (`form/modules/envs.py`), downloads into a staging folder,
  collects licences and copyleft sources, writes the lock. `--check` verifies staging against the lock offline;
  `--download all` fetches every platform (what publishing needs); `--tools` adds `scripts/modules/tools.json`.
- **`scripts/modules/publish_mirror.py`** uploads a checked staging folder as the release assets of one tag on
  **`kaizensx/form-studio-modules`** (`form/modules/mirror.py` `MIRROR_REPO`). Without `--yes` it only shows what it
  would send. **Only the owner runs it.** A published file never changes under the same tag; a new version is a new
  tag and a new lock.
- A branch that changes `envs.py` must rebuild the lock in the same branch, and say in its report that the mirror
  needs a publish before release.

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
