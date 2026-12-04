# Setup and updates

What you need and the health of what is installed are at the top of Settings › Modules; updates of the app and of its
modules, offline installs and company networks are on Settings › Updates & network; what this computer has is on
Settings › About. The same is on the command line:
`form modules …` and `form doctor` (docs/CLI.md).

## What this computer has

`form modules inventory` (`form/modules/inventory.py`) measures, without the network:

- the system and its version, the processor and its architecture, the memory, the GPU as the system reports it (Metal
  on a Mac, CUDA where `nvidia-smi` answers; nothing is guessed), and the free space at the data folder;
- every program Form Studio can use: found or not, its version, and whether Form Studio's tested copy or your own runs,
  with the compatibility list's verdict for that version (`form/modules/compat.py`, the same words as Settings ›
  Modules);
- the agents found here and their versions, as their own command lines report them;
- every module and where it stands: ready, needs update, broken (the health check), not installed; non-commercial
  licences accepted when they were installed;
- the printers set up in your slicers and the default printer, and what new designs are for.

It takes a couple of seconds, so it is kept for a few hours and measured again after every install or on Look again.

## What you need

`form modules plan` (`form/modules/plan.py`) lists **You have**, **You need** and **Optional**, each with its size on
this computer (the module lock's exact bytes), a time (the size over the speed your last downloads ran at, or an assumed
8 MB/s until one is measured, plus a fixed time to unpack) and why:

| Comes from | Needs |
|---|---|
| Set up for: photoreal renders | the rendering app |
| Set up for: CAD exchange | the CAD apps |
| Set up for: 3D printing | the slicing module for your printer's brand (from your printers, your designs, or the brand you pick); the module for most printers when no brand is known |
| Designs with a circuit board | the Board module (the Routing module is optional) |
| A strength study you ran | the Strength module |
| Designs that are assemblies | the Robot simulation module, optional |
| Game assets | the Collision module, optional |

**Set up everything I need** checks the free space first (the downloads, what they unpack to and a margin), then runs
one hands-free install: every file the chosen modules need is downloaded first, four at once, each row showing its own
progress, into `<data>/.modules/.downloads/<tag>/`. A download that stops keeps what it got and the next run asks the
mirror only for the rest (HTTP Range). Each module is then built in a temporary folder and moved into place only when
it worked, as before. A non-commercial module is never in the one-click run: it asks for its licence on its row first.
The first run (the launcher's last step) installs from the same plan.

## Health check

`form doctor` (`form/modules/doctor.py`) checks, once a day while the app is open and whenever you ask:

- **files**: every installed module folder against the SHA-256 of each file, written when it was installed
  (`form-manifest.json`); a data module against the lock's hashes in its own marker. A module installed before
  manifests existed gets one on its first check, and that check says it is a baseline.
- **programs**: each program Form Studio installed (and, on Check now or `form doctor`, your own copies it uses), started once with `--version` or
  `--help`, five seconds at most. No answer in time is a warning; an error is a break.
- **module Pythons**: each runs its own import check.
- **the data folder**: it can be written to, and has 2 GB free.

**Repair** (`form doctor --repair`) reinstalls Form Studio's own copy of each broken module with its usual install and
says why it was broken. Your own copies are never touched.

## Company computers

- **No administrator rights.** Everything installs into the data folder, for you alone.
- **Proxies**: `[network] proxy` and `[network] no_proxy` when set, else `HTTPS_PROXY`, `HTTP_PROXY` and `NO_PROXY`,
  else the system's proxy settings. Loopback addresses always go direct.
- **Certificates**: the operating system's trust store through truststore (MIT): the macOS keychain, the Windows
  certificate store, the Linux system bundle. A company CA that IT installed is trusted, so a network that inspects
  HTTPS works with nothing to set. `[network] ca_file` (or `FORM_CA_FILE`, `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`) adds
  a CA file. Without truststore (a source install that lacks it) the fallback is OpenSSL's paths and Form Studio's CA
  bundle; a CA installed only in the Windows certificate store is then not seen, and the page says to name its file.
- **When a certificate cannot be checked** the message says what it usually is: "Your network replaces HTTPS
  certificates (common on company networks). Add your company's CA certificate in Settings › Updates & network, then try again."
- **Offline**: `form modules bundle --for plan --out modules.zip` (or `--for all`, or a platform such as
  `windows-x86_64`) on a computer that can reach the mirror writes a zip with every file those modules need and the
  lock subset they come from. On the offline computer, Import… (a folder or a USB drive) or `form modules import`
  checks every file against **this** version's lock (never the bundle's own list): one wrong or unknown file refuses the
  whole bundle and nothing is kept. Accepted files go to `<data>/.modules/offline/<tag>/`, which every install reads
  before the network.
- The Windows build runs windowed, with no console; every program the setup starts is started without a window.

## Updates

- **One release line.** The app updates from the releases on `main` of `kaizensx/form-studio`, numbered `X.Y.Z`
  (a fix is a patch release, `X.Y.Z+1`). There are no other channels: no previews and no dev builds. The check reads
  public release information from GitHub (the latest release) at most once a day and says nothing when it is offline.
  A pre-release or a tag with a suffix is never offered. An older `studio.toml` with `[updates] channel = "preview"`
  or `"dev"` is read as the one release line, with no error. The version is shown plain, `X.Y.Z`.
- **The app and its modules update separately.**
- **The app** (packaged copies): Download fetches the release asset for this computer in the background, resumable,
  and keeps it only when its SHA-256 matches the release's `SHA256SUMS` (a release without one is refused). It is
  unpacked into `<data>/.updates/<version>/staged/` and its signature is checked when it carries one: on macOS
  `codesign --verify --deep --strict` (and `spctl` for a Developer ID signature), on Windows the executable's
  Authenticode status. A signature that is there and does not verify refuses the update; an unsigned artifact is
  accepted on its SHA-256 and the page says it is not signed. **Restart to update** is refused while a design builds or
  an install runs. The page says "Closing Form Studio to put X in place…", the app closes, and a small helper waits
  for it to end, keeps the running copy as the previous version, puts the new one in its place and starts it.
  **Roll back** does the same the other way. A source checkout or a pip/uv install keeps its upgrade command.
- **How the helper puts it in place** (`form/appupdate.py`):
  - It runs in `<data>/.updates/` (or the temp folder), never in the app folder. Windows does not move a folder that a
    running process uses as its working folder, and an app started from Explorer or a shortcut has its own folder as
    its working folder.
  - As it closes for an update, the app ends its own child processes (CAD kernel workers, agents and the tool servers
    they started) and then ends for certain, even if a thread is still running. The helper waits for it. It ends an
    app that is still closing after a minute. If the app never starts to close, the helper changes nothing.
  - Windows, a copy from the zip: the app folder is renamed aside within its own parent, then the new copy takes its
    place. A move is retried for up to 90 seconds while something still holds the folder: a tool server, Defender, or
    OneDrive. The new copy is copied with `robocopy` when a move keeps failing (for example, across drives).
  - Windows, a copy from the installer (`unins000.exe` next to `FORM.exe`, or the installer's entry in the registry
    names the folder): the update downloads the new `FormStudio-<version>-windows-x64-setup.exe` and runs it silently
    (`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS`) into the same folder. Apps &
    features and the shortcuts stay right. No earlier copy is kept to roll back to.
  - On Windows the helper gets its paths from the environment, not from its text, so a folder name in any language
    reaches it intact.
  - Every step goes to `<data>/.updates/apply-update.log` (the run before is kept as `apply-update.log.1`). When a step
    fails, the old copy goes back and starts again. On that start the app says why: "The update to X could not be put
    in place: … Your version is unchanged." Settings › Updates & network shows the same, with **Retry** and **Download
    the installer** (Windows) or the release page.
  - Nothing is recorded as done before the helper says so. `pending.json` stays until the new version runs, so a
    failed update can be retried without downloading it again. `previous.json` is written by the new version on its
    first start. While the helper works, `applying.json` says what it does. Staged folders that are not newer than the
    running version are deleted.
- **Modules**: a newer modules tag is taken only when the mirror's index names it for your app version
  (`"app": ">=X.Y.Z"`), so an older app keeps being served its own lock, and only for programs the
  compatibility list says work with your version. The lock then in use is the shipped lock with just those programs
  replaced, accepted for exactly this app version (an app update goes back to the new app's own lock). A program
  installs beside the version your app shipped with, which is never deleted. Module Pythons and data modules change
  only with an app update. `form modules updates --check` says `"state": "up to date"` when the index's newest tag
  for this version is the lock it ships, `"newer"` with the changes when there is one, and `"unknown"` without the
  index (offline).
- **The modules index** is `index.json` on the `index` branch of `kaizensx/form-studio-modules`
  (`https://raw.githubusercontent.com/kaizensx/form-studio-modules/index/index.json`), beside `compat.json` on
  `compat`: one commit per change, so the URL never changes and every earlier index stays in the history. For each
  modules tag it gives the app versions it serves (`app`), the SHA-256 and size of that tag's `lock.json` and its
  date. It is add-only: `schema` stays 1, a published entry keeps its tag, range and SHA-256, and new tags and new
  fields are only added (readers ignore fields they do not know; `tests/lockindex_v1_reader.py` is the first reader,
  frozen, and reads every index the tests build). A range is never empty, because the first reader takes an empty
  range as every version; a tag that serves no version says `"<0"`. The tags from before the
  relaunch at 1.0.0 stay listed as they were published (`modules-1.0.0` serves `<0`, `modules-1.1.0` serves `>=1.2.0`);
  the tags made since serve `>=1.0.0`, and each app release ships the lock of one of them (`form/modules/lock.json`,
  its `tag`). `scripts/modules/publish_index.py` builds it (a dry run
  unless `--yes`), and `publish_mirror.py --yes [--app '>=X.Y.Z']` runs it after each new tag.
- **What's new** shows the CHANGELOG section of the version that runs; the update notice shows the release's notes.
- **Security advisories**: for the libraries of the module Pythons installed here, looked up on osv.dev only when you
  ask (package names and versions are sent, nothing about the computer), with what fixes each one.
- **Gradual rollout**: a release may carry `<!-- form-release: {"rollout": 25} -->` in its notes. A copy takes it only
  when its bucket (0–99) is below 25. The bucket comes from a random id made once on the computer
  (`<data>/.form-install-id`) and the version; the id is never sent anywhere.
- **Timings learned here.** How long builds, exports, checks and proofs take on this computer is kept in
  `<data>/.metrics/timings.jsonl`: per operation, its seconds, whether it finished, the design's size (solids, faces,
  triangles) and kind (assembly, organic, mesh, prismatic); no names, paths or designs. Form Studio sizes kernel time
  limits and decides whether to wait for exports from it (`form/metrics.py`). Each timing is also a line of the local
  usage log (`form/usage_log.py`), so it is part of the daily summary only when you chose Share. Settings › General ›
  *What timing taught it* › Forget clears the timings; `FORM_NO_METRICS=1` records none.
- **An anonymous daily count** (the day, the version, the OS, the processor family and whether it started cleanly;
  no id of any kind) is sent once a day unless it is turned off in Settings › Privacy or by `FORM_NO_TELEMETRY=1`.
- **Usage statistics are opt-in.** Form Studio sends no usage data and no crash reports unless you choose Share
  (asked once; Settings › Privacy). Then it sends a daily summary of timings, failures and size buckets, never
  designs, text, paths or names, with its own random id (not the rollout id above). The daily tuning pack it fetches
  sends nothing about you. Everything, with each field and the switches, is in [PRIVACY.md](PRIVACY.md).

## Form Studio Live

Form Studio Live fixes guidance and explains known errors without waiting for an app release. Once a day the engine
downloads one small signed file from this repository on GitHub
(`https://raw.githubusercontent.com/kaizensx/form-studio/main/live/v1/index.json`) and, when it names a pack for this
version, that pack (`live/packs/pack-<sha>.json.gz`). The request is a plain download: no id, no query string,
nothing about you or this computer.

What a pack can carry, and nothing else:

- **Remedies**: a plain-language explanation for a known error, shown where the error is shown (the chat's error
  card, the setup failure card, the setup plan on Modules, a Bench card, the Connect card), tagged *updated guidance*, with at
  most one button. The button comes from a fixed list in the app: open a Settings page, open Modules (you press
  Install), sign in, retry, check for updates, use another agent, open a page on Form Studio's own site or a page the
  app already links to, or copy a short text. It never runs a command, changes a setting or sends anything.
- **Guidance**: corrected or added design guides for agents (read at the next agent run), and short additions to the
  agents' instructions, appended after the built-in ones, never replacing them.
- **Data**: a corrected material property, always with its source, link and the quote it was read from; a minimum
  design-library version.
- **Install recipe changes**, signed by a second key that never leaves the maintainer's computer: a method marked as
  not working with its reason, a different order, a note, or a download page on the same site. Never a new command,
  program or site.

Every file is checked before it is used: the signature against the public keys built into the app, the serial
(never older than one already seen), the expiry (45 days), the pack's SHA-256, and each section on its own. If
anything fails, or nothing is published for your version, Form Studio uses what it shipped with, silently. Settings ›
Updates & network shows one line: what is in use and **Check now**.

**Turn it off**: `form live off` (or `[updates] live = false` in `studio.toml`), the environment variable
`FORM_NO_LIVE=1`, or by turning off the update check (it follows `[updates] check` and `FORM_NO_UPDATE_CHECK=1`).
One part alone: `[live] remedies = false` (likewise `guidance`, `agent_text`, `materials`, `pointers`, `recipes`).
`form live status` shows what is in use, `form live refresh` checks now.

## What needs the owner

- **Signing**: a Developer ID certificate and notarization for macOS (the release workflow signs ad hoc today) and an
  Authenticode certificate for Windows. The build steps are in place and read the certificates from secrets when
  they are added ([RELEASING.md](RELEASING.md), *Signing*, lists each one); without them the builds stay as they are.
  The update verifier already accepts signed artifacts and refuses a signature that does not verify.
