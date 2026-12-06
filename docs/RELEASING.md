# Releasing Form Studio

Form Studio has **one release line**: the releases on `main`, numbered `X.Y.Z`. Every copy of the app updates from
them; there are no Dev or Preview channels, no previews and no dev builds. A fix is a patch release, `X.Y.Z+1`. How
the app takes an update, the gradual rollout field and what signing still needs are in
[SETUP_AND_UPDATES.md](SETUP_AND_UPDATES.md). Releases are few and deliberate, so people who watch the repository or
the Discord server are told about something worth their time.

## Branches

| Branch | What it holds | Releases from it |
|---|---|---|
| `dev` | Every finished change, as soon as it passes its tests | Nothing: dev is never released or published |
| `main` | Exactly what was last released, plus patches | Releases and patches |

`main` moves only when a release or a patch is cut. Day-to-day work never lands on `main` directly. One exception: changes to the README, the website or the docs that describe what the latest release already does may go to `main` directly, since they change no code and need no release.

## Two kinds of release

| Kind | Tag | When | Who is told |
|---|---|---|---|
| **Release** | `v1.1.0` | Every 2 to 4 weeks, when every workflow is green on the commit, real slicers included | Everyone: the app's update notice, GitHub latest release, Discord #releases and #announcements |
| **Patch** | `v1.0.1` | Only for a bug in a release that hurts people (a crash, lost or damaged data, a wrong slice or check) | Everyone, like a release |

A patch carries fixes only, never features. The fix lands on `main` and is merged back into `dev` the same day. No
other tag is ever made: `app.yml` builds only tags `vX.Y.Z`, and the Discord bot, the release draft and the app all
ignore a pre-release or a tag with a suffix.

## Supported versions

Form Studio supports **dev, the latest release and the release before it**. A version stays supported
until the second release after it is published (so for 4 to 8 weeks at the cadence above); a patch release
replaces its own minor version (1.0.1 is supported in place of 1.0.0). Supported means:

- the compatibility watch (`.github/workflows/compat-watch.yml`) tests every new program version against that
  version's own adapters, checked out from its tag, and writes the verdicts under its version in `compat.json`;
- the module mirror keeps every file its lock names. **The mirror is never pruned**: a tag on
  `kaizensx/form-studio-modules` (`modules-1.0.0`, `modules-1.1.0`, ...) is never deleted, and no asset under it is
  replaced, edited or removed, also after the version that ships it leaves support, because people may not have
  updated. A new program or library version is a new tag and a new lock. `scripts/modules/publish_mirror.py` refuses
  anything that deletes or replaces, and the watch's `mirror` job checks every day that every asset of every released
  lock still resolves.

A release older than that keeps working with what it pinned; it is not tested against newer programs any more.

## The version on dev

`dev` carries the number of the release it is building towards, plain: after 1.0.0, the first change that adds a
feature sets it to `1.1.0` (`form/__init__.py` and `pyproject.toml`). It never carries a suffix such as `-dev`. The app
shows its version as plain `X.Y.Z` (`form.shown_version()`), in About, Settings and What's New, which shows the
`## Unreleased` notes until the release's own section is written. A copy built from `dev` is never offered as an
update to anyone: nothing from `dev` is published.

## Version numbers

`MAJOR.MINOR.PATCH`:

- **MAJOR** (1 → 2): something stops working the old way: the project or archive format, MCP tool names or
  arguments, CLI commands or their JSON output.
- **MINOR** (1.0 → 1.1): new features.
- **PATCH** (1.0.0 → 1.0.1): fixes only.

## The changelog

`CHANGELOG.md` always starts with a `## Unreleased` section that collects what is on `dev`. When a release is cut, `## Unreleased` is renamed to the version
(`## 1.1.0`) in the release commit, and a new empty `## Unreleased` is not added until the next change lands. If the
release's section already exists (a patch, or a release prepared earlier), whatever `## Unreleased` holds is folded
into it before tagging: the gate refuses a release or patch tag while `## Unreleased` has entries (an empty heading,
or one with only `###` sub-headings, is fine).

## Cutting a release

1. Check what is there: `git fetch --tags`, `git tag -l`, `git log origin/main..origin/dev`. When several people or
   sessions work on the repository, agree who tags: only one does. `python scripts/ci/next_version.py` proposes the
   version by the rules below and says whether it is ready (the release draft shows the same proposal).
2. Run the unit tests (`FORM_SKIP_UI=1 python -m unittest discover -s tests`) and the interface journeys that touch
   what changed.
3. **Release:** rename `## Unreleased` to `## X.Y.0`, check that `form/__init__.py` and `pyproject.toml` carry
   `X.Y.0` (after a version change, `python scripts/gen_skills.py` writes it into the plugin manifest), commit on `dev`, fast-forward `main` to `dev`, push `main`, then tag `vX.Y.0` and push the tag (the gate
   refuses a tag whose commit is not on `origin/main`). `app.yml` builds a draft release; publish it once all four downloads and
   `SHA256SUMS` are attached. Before tagging, run the release build's smoke set locally (`cd tests && python -m
   unittest test_studio test_mcp test_brepstore test_packaging_data`) so a tag rarely fails. If the build fails and
   no release appears, fix the cause, move the same tag to the fixed commit and let it build again: a number is spent
   only when its release is published.
4. **Patch:** fix on `main`, set the version to `X.Y.Z+1`, tag `vX.Y.Z+1`, publish, then merge `main` into `dev`.

Before pushing a tag, run the gate on its commit: `GH_TOKEN=$(gh auth token) python3 scripts/ci/release_gate.py
--tag vX.Y.Z --sha <commit>` (a branch, `HEAD` or a short hash is resolved to its commit). It runs again on the tag
itself, and a refusal there publishes nothing. Every script under `scripts/ci/` (and `scripts/status.py`,
`scripts/compat/`) runs on Python 3.12: started with a Mac's system `python3` (3.9), it runs itself again with the
checkout's `.venv`, the main checkout's `.venv`, `python3.12` or `uv` (`scripts/ci/pyver.py`).

The website deploys from `main`, so it shows what the latest release can do.

## The release system

Everything here runs in GitHub Actions; nothing is published on its own. **A release is only ever a draft**, which
the owner publishes.

**The nightly run** (`.github/workflows/nightly.yml`, every night at 01:17 UTC, or by hand with any ref). One commit
of `dev` is tested in full on macOS, Windows and Linux: the whole unit suite (Linux and macOS by calling `ci.yml`
with the commit, so CI's own shards and timings are used; a Linux shard has 35 minutes; Windows in five shards of the same planner), the
essential journeys in a job of their own per system (`essentials (<system>)`: `scripts/ci/ui_shards.py --essential`,
the app opens, a design is created, Settings, a design's checks and exports) and every interface journey, six shards
per system: Linux in a container with a virtual screen (`scripts/ui_headless.sh`),
Windows in the runner's desktop session, macOS as a ghost window (`FORM_WINDOW_GHOST=1`). Its record goes to
`status/nightly.json` on the `ci-assets` branch, one entry per night with the commit and, per system, the unit suite,
the essentials and the journeys; `release` is the part a release needs (the unit suites and the essentials on all
three systems) and `result` the whole night. A failure is posted once in Discord #github (`discord.yml`, failures only) and opens or updates an
issue on `kaizensx/form-studio-ops`, which the next passing night closes. The repository variable
`NIGHTLY_MACOS_JOURNEYS=advisory` keeps the macOS journeys in the record without counting them, should a runner image
stop them; unset, they count. CI no longer has a schedule of its own: the nightly run is the one nightly test.

**A partial nightly run** re-tests only the journey shards or essentials that failed, never the whole night again:
dispatch `nightly.yml` with the commit and `shards`, e.g. `-f shards="journeys:Windows x64:6,essentials:Linux x64"`
(`unit:<system>` entries are accepted and change nothing: the unit suites, which are fast, always run in full). When
nothing in the code changed, `gh run rerun <run> --failed` re-runs the failed jobs and the record on the same commit.
Every record keeps each shard's result (`shards`). A partial run's record is a pass only when every shard it ran
passed on its commit B, every unit suite passed on B, and every journey shard it skipped passed on B or on an
ancestor A of B whose diff to B is release bookkeeping only (below), and no record of that shard failed on a commit
after A up to B (whenever that record was written), nor on A after that pass: a newer failure is never skipped over to
reach an older pass (`status_data.carry_from`; a record written before `shards` existed is read back from its run's
jobs). It names, per skipped shard, the commit and run it was carried from (`carried`). The release gate works every
carry out again from the records written before it and refuses the record unless each one is a carry the rule makes;
its detail names the shards and the commits they were carried from.

**The release gate** (`scripts/ci/release_gate.py`; the *Release gate* job of `app.yml`, which the release job
needs). Of the tests, only two things block a release, both on the very commit that is tagged: **the unit suite on
macOS, Windows and Linux**, and **the essential journeys on each of them** (`scripts/ci/ui_shards.py` `ESSENTIAL`: `first_run`, the app opens; `design`, a
design is created; `settings_tour`, Settings; `design_only`, a design's checks and exports). Everything else the
nightly run does, every other journey and the speed and timing ones above all (`nav_speed`, the results' frame rate,
opening-time bounds, the designing stage's timing), runs every night and **reports**: a failure opens or updates the
issue on `kaizensx/form-studio-ops`, is posted in Discord and is named in the gate's nightly row, and never holds a
release. Never add a speed or timing journey to `ESSENTIAL`. A release or patch tag is published only when, on the
commit it points at:

| Condition | What is checked |
|---|---|
| on main | the commit is on `origin/main` (push `main` first, then the tag) |
| version | the tag is the version `form/__init__.py` carries |
| changelog | `## X.Y.Z` exists and `## Unreleased` has no entries |
| neutral names | `tests/test_neutral_names.py` passes |
| full suite | CI passed on the commit (it runs the whole suite on every push to `dev` and `main`; the job waits for it) |
| release check | the unit suites and the essential journeys on macOS, Windows and Linux passed **on this commit**: the release verdict (`release`) of a run of *Nightly* on it. A partial run is enough and is the usual way: `gh workflow run nightly.yml -f ref=<sha> -f shards="essentials:Linux x64,essentials:Windows x64,essentials:macOS arm64"` runs the unit suites in full and the essentials beside them, nothing else. It also passes on an ancestor's verdict when the diff to this commit (`git diff --no-renames`) is release bookkeeping only: `CHANGELOG.md`, `docs/STATUS.md`, the version line of `form/__init__.py`, `pyproject.toml` and `plugins/form/.claude-plugin/plugin.json` (nothing else in those files), and the release tooling by exact name (`status_data.RELEASE_TOOLING`: the gate's own scripts, `scripts/compat/watch.py`, the release tests, this page and `.github/workflows/ci.yml`, whose shard timeouts change with the suite; not in the app, tested by CI on the commit). A new file under `scripts/ci/` is not tooling. And no newer run of an ancestor failed it. A record from before `release` existed is read by its whole night (`result`) |
| nightly | **reported, never refuses**: the newest full nightly (every journey, the speed, timing and memory ones too) on this commit or an ancestor, with its date, run and what failed. The full night need not be on this commit |
| compat | `compat.json` (its SHA-256 checked, at most 3 days old) has no ❌ new with this release for any program the lock pins, at its pinned version, for this version and for dev. A ❌ the last published release has too (same program, version and platform) is noted in the row for a patch, not refused: holding the release would keep nobody from it. "The last published release" is read from the releases on GitHub now, so the verdicts of a deleted release never count. No verdict at all for this version and dev at the pinned versions is *not available* and refuses, except for the first release of a new line (no release of the same major version is published on GitHub, such as the 1.0.0 launch), where it is noted |
| mirror | every asset of every released lock, and of this commit's lock, resolves (`watch.py mirror-tags`) |
| signing | which signing secrets the workflow has (`FORM_SIGN_MACOS`, `FORM_SIGN_NOTARY`, `FORM_SIGN_WINDOWS`, set by `app.yml` as `true` or `false`, never the secrets). It never refuses: without them the row says *noted: unsigned*, and the release notes get a *Signing* section saying which download is unsigned and how to open it. A local run cannot see the secrets and notes that |

There is no override. Before tagging, run the release check on the commit (the partial *Nightly* run in the table), so it has
its own record; a patch cut from `main` needs one the same way. The full night is not waited for. `--bootstrap` is kept for one situation only, a repository whose `main` has no `nightly.yml` yet
(scheduled workflows run only from `main`, so there is no nightly record and no `compat.json`): given by hand to a
local run, the Interface tests workflow (`ui.yml`) passing on the commit stands in for the nightly run and a missing
`compat.json` is noted. Once `main` has `nightly.yml`, as it does now, `--bootstrap` is refused. The release workflow
never passes it.

**A release that already exists.** The release job updates a release of the same tag only while it is a draft (a run
of the same tag before); a published release of that tag fails the job and nothing is uploaded. To re-release a
number, delete its release by hand first.

**The 1.0.0 launch.** History restarts at one launch commit on `main` and `dev`; the old releases and tags (`v1.0.0`,
`v1.1.0`, `v1.1.0-preview.1`, `v1.2.0`) are deleted before the new `v1.0.0` is tagged, so no published release of the
1.x line exists and the compat row notes the missing verdicts instead of refusing. The verdicts `compat.json` held
for the deleted releases were re-keyed to `retired-1.1.0` and `retired-1.2.0` (`scripts/compat/watch.py retire`, plan
D6b; the list held none under `1.0.0` any more), so no later release of those numbers inherits them: nothing is
deleted, a top-level `retired` record says which version went when and why, and no Form Studio, gate or watch run
looks up a `retired-` key. Deleting a release again means retiring its verdicts the same way before the number is
used again.
Earlier installs keep their own update state: the app clears a cached update answer, a pending update or a rollback
record made by another version (`form/updates.py`, `form/appupdate.py` `reconcile`), and the release notes say an
earlier install is replaced by hand once.

**Versions and notes.** `scripts/ci/next_version.py` proposes the next version from the version `dev` carries, the
published releases, the `## Unreleased` notes and the commits since the last release: the release of the version dev
carries (`X.Y.0`), a patch (refused while the notes add features), and a major version when the notes have a
`### Breaking` section or a commit says `BREAKING`. The release draft (`release-draft.yml`, on every push to `dev`)
opens with that proposal and lists the pull requests and the branches merged since the last release; the release
notes come from the CHANGELOG (`release_notes.py changelog`).

**SBOM and provenance.** Every release carries a CycloneDX 1.6 SBOM,
`form-studio-<version>.cdx.json` (`scripts/ci/sbom.py`): every Python package in each download (from the build
environment of each platform), and the module lock as one component with every file it pins, each with its SHA-256,
size, licence and mirror URL. Both carry signed build-provenance and SBOM attestations for the four downloads, kept by
this repository (`gh attestation verify <file> -R kaizensx/form-studio`, and `--predicate-type
https://cyclonedx.org/bom` for the SBOM). Releases also keep the SPDX SBOM of the source tree.

**The mirror's weekly check** (`.github/workflows/mirror-integrity.yml`, Sundays 05:29 UTC, or by hand). Beside the
compatibility watch's daily `mirror` job (every asset of every released lock resolves), once a week: a random sample
of every tag's files (three per tag, at most 300 MB each; the seed is the date) downloaded and checked against the
lock's SHA-256 and size; each tag's `lock.json` against the index's SHA-256; the index's own rules; and `compat.json`
against its `.sha256`. The result goes to `status/mirror.json` on `ci-assets`; a failure is posted in Discord #github and
as an issue on `kaizensx/form-studio-ops`.

**Form Studio Live at a release.** The release job writes the tagged code's surface manifest
(`scripts/live/surface.py`) to `live/surfaces/<version>.json` on `main`, so a pack is checked against what that
version has. A new minor version needs its own line, `live/lines/<X.Y>/line.json` with `{"app": {"min": "X.Y.0",
"below": "X.Y+1.0"}}`, before its first pack. Live content is published only by the `live-publish` workflow, after
the owner approves its run; a release never publishes it ([live/README.md](../live/README.md)).

**The Status page** (`/status/` on the website). The current release and the next version (the one dev carries), the last nightly
result per system, the compatibility summary per Form Studio version and the mirror's health, from
`status/status.json` (`scripts/ci/status_data.py refresh`). The site is rebuilt when the nightly run or the mirror
check finishes; the page is drawn at build time and again in the browser from the same file (no other host is asked),
and each part's age is judged when the page is read: a part older than its limit says when it last ran, never that it
is current. The records only grow: `schema` stays 1, fields are added, never renamed or removed.

**What activates when.** Workflow triggers on `schedule` and `workflow_dispatch` use the copy of the file on `main`, so
the nightly run, the weekly mirror check, the Status page's data and the release gate on a release tag start with the
release that brings them to `main`. The release draft runs on pushes to `dev`, so it starts once this reaches `dev`.

## Signing

The macOS and Windows downloads are signed when the certificates are there, and built as before when they are not:
macOS signed ad hoc (it runs after *Open Anyway*), Windows unsigned. Nothing fails for a missing secret; a certificate
that is there and fails to import, sign or verify fails the build, so a release is never quietly unsigned. The steps
are `scripts/ci/sign_macos.sh` (hardened runtime, `packaging/entitlements.plist`, notarized and stapled when the
notary key is there) and `scripts/ci/sign_windows.sh` (every `.exe`, SHA-256, timestamped, then verified), called by
`app-build.yml` for releases. The app's updater already checks a signature that is there
([SETUP_AND_UPDATES.md](SETUP_AND_UPDATES.md)), and a copy that is itself validly signed never takes an unsigned
update. The updater downloads only from `https://github.com/kaizensx/form-studio/releases/` and GitHub's release asset
hosts (`objects.githubusercontent.com`, `release-assets.githubusercontent.com`), checked again after redirects;
`file://` only under `FORM_UPDATE_TEST_FILES=1`. `SHA256SUMS` comes from the same release as the download, so it
proves the file is whole and is the one the release lists, not who published it: signing is the real fix. Until the
owner has an Apple Developer ID and a Windows certificate, releases ship unsigned, and the gate's *signing* row and the
release notes say so.

Secrets to add (Settings › Secrets and variables › Actions on `kaizensx/form-studio`):

| Secret | What it is |
|---|---|
| `MACOS_CERTIFICATE_P12` | The *Developer ID Application* certificate with its private key, exported from Keychain Access as `.p12`, then `base64 -i cert.p12` |
| `MACOS_CERTIFICATE_PASSWORD` | The password set on that `.p12` |
| `MACOS_SIGNING_IDENTITY` | The identity's full name, `Developer ID Application: <name> (<team id>)` (`security find-identity -v -p codesigning`) |
| `APPLE_NOTARY_KEY_P8` | An App Store Connect API key (Users and Access › Integrations › Keys, role Developer), the downloaded `.p8` as `base64 -i AuthKey_X.p8` |
| `APPLE_NOTARY_KEY_ID` | That key's ID |
| `APPLE_NOTARY_ISSUER_ID` | The issuer ID shown above the keys |
| `WINDOWS_CERTIFICATE_PFX` | The code-signing certificate with its private key as `.pfx`, then base64 (`certutil -encode` or `base64`). A certificate kept only on a hardware token or a cloud signing service cannot be used this way; that needs its own step |
| `WINDOWS_CERTIFICATE_PASSWORD` | The `.pfx` password |

Optional repository variable `WINDOWS_TIMESTAMP_URL` (an RFC 3161 server; DigiCert's by default). Without the three
notary secrets a Developer ID signature is made but not notarized.
