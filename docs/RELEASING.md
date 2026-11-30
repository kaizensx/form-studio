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
   sessions work on the repository, agree who tags: only one does. `python scripts/ci/next_version.py` proposes the
   version by the rules below and says whether it is ready (the release draft shows the same proposal).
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
   to `X.Y.0` (dropping `-dev`), commit on `dev`, fast-forward `main` to `dev`, tag `vX.Y.0` and push (in the
   bootstrap case, push the tag before `main`: see *The release system*). Then set `dev`
   to the next one, `X.(Y+1).0-dev`, with a new empty `## Unreleased`. `app.yml` builds a draft release; publish it
   once all four downloads and `SHA256SUMS` are attached.
5. **Patch:** fix on `main`, set the version, tag `vX.Y.Z`, publish, then merge `main` into `dev`.

Before pushing a tag, run the gate on its commit: `GH_TOKEN=$(gh auth token) python scripts/ci/release_gate.py
--tag vX.Y.Z[-preview.N] --sha <commit>`. It runs again on the tag itself, and a refusal there publishes nothing.

The website deploys from `main`, so it shows what the stable release can do.

## The release system

Everything here runs in GitHub Actions; nothing is published on its own except what this page already says
(previews as pre-releases, dev builds on their own repository). **A stable release is only ever a draft**, which the
owner publishes.

**The nightly run** (`.github/workflows/nightly.yml`, every night at 01:17 UTC, or by hand with any ref). One commit
of `dev` is tested in full on macOS, Windows and Linux: the whole unit suite (Linux and macOS by calling `ci.yml`
with the commit, so CI's own shards and timings are used; Windows in five shards of the same planner) and every
interface journey, four shards per system: Linux in a container with a virtual screen (`scripts/ui_headless.sh`),
Windows in the runner's desktop session, macOS as a ghost window (`FORM_WINDOW_GHOST=1`). Its record goes to
`status/nightly.json` on the `ci-assets` branch, one entry per night with the commit and, per system, the unit suite
and the journeys. A failure is posted once in Discord #github (`discord.yml`, failures only) and opens or updates an
issue on `kaizensx/form-studio-ops`, which the next passing night closes. The repository variable
`NIGHTLY_MACOS_JOURNEYS=advisory` keeps the macOS journeys in the record without counting them, should a runner image
stop them; unset, they count. CI no longer has a schedule of its own: the nightly run is the one nightly test.

**The release gate** (`scripts/ci/release_gate.py`; the *Release gate* job of `app.yml`, which the release job
needs). A preview, stable or patch tag is published only when, on the commit it points at:

| Condition | What is checked |
|---|---|
| version | the tag is the version `form/__init__.py` carries |
| changelog | `## X.Y.Z` exists (a preview may use `## Unreleased` with notes) |
| neutral names | `tests/test_neutral_names.py` passes |
| full suite | CI passed on the commit (it runs the whole suite on every push to `dev` and `main`; the job waits for it) |
| nightly | the nightly run passed on the commit, or on an ancestor that differs from it only in release bookkeeping (the version, the changelog, the ledger), and no newer nightly of an ancestor failed |
| compat | `compat.json` (its SHA-256 checked, at most 3 days old) has no ❌ for any program the lock pins, at its pinned version, for this version and for dev |
| mirror | every asset of every released lock, and of this commit's lock, resolves (`watch.py mirror-tags`) |

There is no override. For a patch cut from `main`, run *Nightly* by hand with `ref: main` first, so the patch commit has
its own record. One exception is built in and ends by itself: scheduled workflows run only from `main`, so before the
release that brings `nightly.yml` to `main` there is no nightly record and no `compat.json`. While `main` has no
`nightly.yml`, the gate takes `--bootstrap` (the workflow passes it): the Interface tests workflow (`ui.yml`, the
journeys on Windows and Linux) passing on the commit stands in for the nightly run, and a missing `compat.json` is
noted instead of refused. Once `main` has `nightly.yml`, `--bootstrap` is refused. The gate asks whether `main` has
`nightly.yml` when it starts, so in the bootstrap release the order is: push `dev` and wait for its CI and Interface
tests runs (only runs started by a push count), run the gate locally with `--bootstrap`, push the tag, wait until its
*Release gate* job has passed, and only then push `main`. Pushed first, `main` would end the bootstrap before the tag's
gate ran, and the gate would refuse for want of a nightly record.

**Versions and notes.** `scripts/ci/next_version.py` proposes the next version from the version `dev` carries, the
published releases, the `## Unreleased` notes and the commits since the last stable tag: a preview `X.Y.0-preview.N`
(N one more than the last *published* preview; at most one a week), a stable `X.Y.0` (only after a preview has run 3
days), a patch (refused while the notes add features), and a major version when the notes have a `### Breaking`
section or a commit says `BREAKING`. The release draft (`release-draft.yml`, on every push to `dev`) opens with that
proposal and lists the pull requests and the branches merged since the last release; the release notes come from the
CHANGELOG (`release_notes.py changelog`).

**SBOM and provenance.** Every release and every dev build carries a CycloneDX 1.6 SBOM,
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

**The Status page** (`/status/` on the website). The current stable, preview and dev versions, the last nightly
result per system, the compatibility summary per Form Studio version and the mirror's health, from
`status/status.json` (`scripts/ci/status_data.py refresh`). The site is rebuilt when the nightly run or the mirror
check finishes; the page is drawn at build time and again in the browser from the same file (no other host is asked),
and each part's age is judged when the page is read: a part older than its limit says when it last ran, never that it
is current. The records only grow: `schema` stays 1, fields are added, never renamed or removed.

**What activates when.** Workflow triggers on `schedule` and `workflow_dispatch` use the copy of the file on `main`, so
the nightly run, the weekly mirror check, the Status page's data and the release gate on a stable tag start with the
release that brings them to `main`. Dev builds (SBOM and attestations) and the release draft run on pushes to `dev`, so
they start once this reaches `dev`. A preview tag cut from `dev` runs the gate from its own commit.

## Signing

The macOS and Windows downloads are signed when the certificates are there, and built as before when they are not:
macOS signed ad hoc (it runs after *Open Anyway*), Windows unsigned. Nothing fails for a missing secret; a certificate
that is there and fails to import, sign or verify fails the build, so a release is never quietly unsigned. The steps
are `scripts/ci/sign_macos.sh` (hardened runtime, `packaging/entitlements.plist`, notarized and stapled when the
notary key is there) and `scripts/ci/sign_windows.sh` (every `.exe`, SHA-256, timestamped, then verified), called by
`app-build.yml` for releases and dev builds. The app's updater already checks a signature that is there
([SETUP_AND_UPDATES.md](SETUP_AND_UPDATES.md)).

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
