# Releasing Form Studio

Form Studio ships on three update channels, chosen in Settings › Setup & Updates (`[updates] channel` in
`studio.toml`): **Stable** sees stable releases only, **Preview** also sees pre-releases, **Dev** also sees the dev
builds `vX.Y.Z-dev.N` on `kaizensx/form-studio-dev` (below). How the app takes an update,
the gradual rollout field and what signing still needs are in [SETUP_AND_UPDATES.md](SETUP_AND_UPDATES.md). Releases are few and deliberate, so people
who watch the repository or the Discord server are told about something worth their time.

## Branches

| Branch | What it holds | Releases from it |
|---|---|---|
| `dev` | Every finished change, as soon as it passes its tests | Previews only |
| `main` | Exactly what was last released as stable, plus patches | Stable releases and patches |

`main` moves only when a stable release or a patch is cut. Day-to-day work never lands on `main` directly. One exception: changes to the README, the website or the docs that describe what the latest stable release already does may go to `main` directly, since they change no code and need no release.

## Three kinds of release

| Kind | Tag | When | Who is told |
|---|---|---|---|
| **Preview** | `v1.1.0-preview.1`, `-preview.2`, ... | At most once a week, from `dev`, when a set of features is ready to try | Preview channel in the app; GitHub pre-release; Discord #releases only |
| **Stable** | `v1.1.0` | Every 2 to 4 weeks, after a preview has run for at least 3 days with no serious bug, and every workflow is green on the commit, real slicers included | Everyone: Stable channel, GitHub latest release, Discord #releases and #announcements |
| **Patch** | `v1.1.1` | Only for a bug in a stable release that hurts people (a crash, lost or damaged data, a wrong slice or check) | Everyone, like a stable release |

A patch carries fixes only, never features. The fix lands on `main` and is merged back into `dev` the same day.

## Dev builds

Not a release, and nobody is told about them. Every push to `dev` whose CI passed is built for all four platforms by
`.github/workflows/dev-builds.yml` (the same jobs as a release, `app-build.yml`), stamped `X.Y.Z-dev.N` (N: that
workflow's run number) and published with `SHA256SUMS` as the pre-release `vX.Y.Z-dev.N` on the separate public
repository **`kaizensx/form-studio-dev`**, which only the Dev channel reads. The main repository's release list, the
release draft and the Discord bot never see them; the bot, its workflow and the draft also skip any `-dev.` tag.

**The one exception to append-only.** Dev builds are disposable: `kaizensx/form-studio-dev` keeps only the newest 10
(`scripts/ci/devbuild.py prune`, run after each publish). This applies to that repository alone: the prune refuses
every other repository, and the modules mirror and the main repository's releases are never pruned.

The workflow uses a push trigger, because `workflow_run`, `schedule` and `workflow_dispatch` run the workflow file
from `main`, while a push to `dev` runs `dev`'s own copy. It waits for CI on the same commit; when CI does not pass,
nothing is built. It publishes with `FORM_OPS_TOKEN`, which needs Contents read and write on
`kaizensx/form-studio-dev`.

## Supported versions

Form Studio supports **dev, the latest stable release and the stable release before it**. A version stays supported
until the second stable release after it is published (so for 4 to 8 weeks at the cadence above); a patch release
replaces its own minor version (1.1.1 is supported in place of 1.1.0). Supported means:

- the compatibility watch (`.github/workflows/compat-watch.yml`) tests every new program version against that
  version's own adapters, checked out from its tag, and writes the verdicts under its version in `compat.json`;
- the module mirror keeps every file its lock names. **The mirror is never pruned**: a tag on
  `kaizensx/form-studio-modules` (`modules-1.0.0`, `modules-1.1.0`, ...) is never deleted, and no asset under it is
  replaced, edited or removed, also after the version that ships it leaves support, because people may not have
  updated. A new program or library version is a new tag and a new lock. `scripts/modules/publish_mirror.py` refuses
  anything that deletes or replaces, and the watch's `mirror` job checks every day that every asset of every released
  lock still resolves.

A release older than that keeps working with what it pinned; it is not tested against newer programs any more.
Releases before the module lock (1.0.0 and 1.1.0) have no compatibility reader: they install programs their own way
and are unaffected by the list.

## The version on dev

`dev` always carries the number of the release it is building towards, with `-dev`: after 1.0.0 it says `1.1.0-dev`
(`form/__init__.py`; `1.1.0.dev0` in `pyproject.toml`). A copy built from `dev` shows that number in About and in
What's New (which then shows the `## Unreleased` notes), so it is always clear which version is being worked on. It
is never offered as an update to anyone: `1.1.0-dev` sorts before `1.1.0-preview.1` and `1.1.0`. A dev build
carries `1.1.0-dev.N`, which sorts after `1.1.0-dev` and before the preview.

## Version numbers

`MAJOR.MINOR.PATCH`:

- **MAJOR** (1 → 2): something stops working the old way: the project or archive format, MCP tool names or
  arguments, CLI commands or their JSON output.
- **MINOR** (1.0 → 1.1): new features. Every minor version is a preview first.
- **PATCH** (1.1.0 → 1.1.1): fixes only.

## The changelog

`CHANGELOG.md` always starts with a `## Unreleased` section that collects what is on `dev`. Previews use it for their
notes (`scripts/ci/release_notes.py`). When a stable release is cut, `## Unreleased` is renamed to the version
(`## 1.1.0`) in the release commit, and a new empty `## Unreleased` is not added until the next change lands.

## Cutting a release

1. Check what is there: `git fetch --tags`, `git tag -l`, `git log origin/main..origin/dev`. When several people or
   sessions work on the repository, agree who tags: only one does.
2. Run the unit tests (`FORM_SKIP_UI=1 python -m unittest discover -s tests`) and the interface journeys that touch
   what changed.
3. **Preview:** set the version to `X.Y.0-preview.N` in one commit on `dev`, tag it `vX.Y.0-preview.N` and push the tag,
   then set it back to `X.Y.0-dev` in the next commit. `app.yml` builds the four downloads and publishes a
   pre-release.
   **A number is spent only when its release is published.** If the build fails and no release appears, fix the
   cause on `dev`, move the same tag to the fixed commit (delete it locally and on `origin`, tag again, push) and
   let it build again. Never skip to the next number for a release nobody could download. Before tagging, run the
   release build's smoke set locally (`cd tests && python -m unittest test_studio test_mcp test_brepstore
   test_packaging_data`) so a tag rarely fails.
4. **Stable:** rename `## Unreleased` to `## X.Y.0`, set the version in `form/__init__.py` and `pyproject.toml`
   to `X.Y.0` (dropping `-dev`), commit on `dev`, fast-forward `main` to `dev`, tag `vX.Y.0` and push. Then set `dev`
   to the next one, `X.(Y+1).0-dev`, with a new empty `## Unreleased`. `app.yml` builds a draft release; publish it
   once all four downloads and `SHA256SUMS` are attached.
5. **Patch:** fix on `main`, set the version, tag `vX.Y.Z`, publish, then merge `main` into `dev`.

The website deploys from `main`, so it shows what the stable release can do.
