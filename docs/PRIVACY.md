# Privacy

Form Studio runs on your computer. Your designs, conversations, files and settings stay there. This page explains
the two things Form Studio can send about how it is used: an anonymous daily count, which is on unless you turn it
off, and the usage statistics with problem and crash reports, which are off unless you choose to share them.

## In short

- **An anonymous daily count, on by default.** Once a day: the day, Form Studio's version, the operating system, the
  processor family and whether it started cleanly. No id of any kind. The statistics card on Home says so in its own
  line, with its own switch, and the first count waits until that card or **Settings › Privacy** has been shown. Turn
  it off there at any time.
- **Usage statistics and problem reports: off unless you say yes.** Form Studio asks once, on Home, after the first
  run. "Yes, help improve Form Studio" and "No thanks" are equal choices of the same size, nothing is chosen for you,
  and nothing is sent until you say yes. It asks again only when a new major version adds a kind of data, and then
  it says what is new. You can change your answer at any time in **Settings › Privacy**.
- **A summary, hourly or daily.** No events, no recordings. Form Studio sends counts and timings for the finished
  days and, when the schedule says hourly, for today so far, starting from the moment you said yes: nothing from before
  it, not even the earlier hours of that day.
- **Never your work.** It never sends geometry, designs, chat text, prompts, file paths, project or file names,
  email addresses, account details, keys or tokens.
- **Kept for 12 months**, in the EU, then deleted automatically. **Delete my data** removes it at any time.
- **Seen only by the maintainer**, as aggregates on a private dashboard. The website counts visits without cookies
  (Cloudflare Web Analytics).

## The anonymous daily count

Once a day, after Form Studio has started, it sends exactly this, and nothing else:

```json
{"day": "2026-12-01", "app_version": "1.0.0", "os": "macos", "arch": "arm64", "started_ok": true, "first_day": false}
```

| Field | What it is |
|---|---|
| `day` | The date (UTC), no time |
| `app_version` | Form Studio's version, as `X.Y.Z` only (the service refuses anything else) |
| `os` | `macos`, `windows`, `linux` or `other` |
| `arch` | `arm64`, `x64` or `other` |
| `started_ok` | Whether the CAD kernel answered when Form Studio started |
| `first_day` | `true` only on the first day this copy sends the count, so first launches can be counted. It is a flag kept on your computer (`.metrics/ping-state.json`), never an id: the service only adds it to the day's counter |

**Why it is anonymous.** It carries no install id, no random id and nothing else that could tell one computer from
another, so two counts can never be linked to each other or to you. The service does not keep the requests: it only
adds one to a counter for that day, version, system and outcome, such as "1.0.0 on macOS arm64 started well: 412". It
never stores or logs your IP address. The counters are kept for 12 months, in the EU, like everything else here.

**Why we count.** To know how many copies run each version on each system every day, and whether starts fail after a
release, so a broken update is noticed and fixed quickly.

**Not before you are told.** The statistics card on Home has one plain line, "An anonymous daily count (version,
system, whether it started) is on; turn it off here or in Settings", with its own switch. The first count is sent
only after that card has been shown once, or after you opened Settings › Privacy. If you answered the card before
that line existed, it is shown once on its own. A copy that only ever runs without its window (from an MCP client
or the command line) never sends the count.

**How to turn it off.** The switch on the card, Settings › Privacy › **Send an anonymous daily count**, or
`[stats] count = false` in `studio.toml`, or the environment variable `FORM_NO_TELEMETRY=1`. What is kept on your
computer (`.metrics/ping-state.json`): the day of the last count, so it is sent at most once a day, the day of the
first, and the day the card was shown.

## Usage statistics: what is collected, and why

When you share statistics, Form Studio sends a summary of the previous day. Only what happened after your yes is
ever summarised: on the day you said yes, the lines logged before that moment stay on your computer. It helps us find what is slow or fails
most often, on which systems and for which design sizes, so we can fix it first. It also feeds the community tuning
described below.

| Field | Example | Why |
|---|---|---|
| A random install id | `6784dffc…` (32 hex characters) | To keep one computer's days together and to delete them on request. It is made at random, is not derived from anything about you or your computer, and is replaced when you choose Delete my data. |
| The day | `2026-12-01` | The day the summary covers (no time of day). |
| Form Studio's version | `1.0.0` | Errors and speed by version. |
| Operating system and processor family | `macos`, `arm64` | Problems specific to a platform. |
| Renderer kind | `gpu` or `software` | Drawing problems on computers without a graphics card. |
| Per tool: calls, failures, median, 90th and 99th percentile duration | `create_design: 12 calls, 1 failed, 8.4 s` | What is slow and what fails. Tool names come from Form Studio's own code. |
| Error classes | `KernelTimeout: 1` | What kind of failure happened. The class name only, never the message. |
| Size buckets | faces `100-999`, solids `2-5` | How speed depends on design size. Ranges, never exact counts or shapes. |
| Durations by size bucket | `faces 1k-9k: p50 6.1 s` | Time limits that fit the design's size. |
| Features used | `refine: 3` | Which features are used, by name from Form Studio's code. |
| Construction route per kind of brief | `prismatic / kernel: 4 of 4 succeeded` | Which way of building works best for which kind of design. |
| Refinements kept and undone | `parting_line: kept 3, undone 1` | Which automatic refinements people undo, so they can be turned off. |

**How designs get to good.** These count what happened to designs, never what the designs are. A design is
grouped on your computer by a key made from its id with a random salt that stays on your computer; neither the key
nor the id is sent.

| Field | Example | Why |
|---|---|---|
| Kind of part | `bracket: 3` (one of: bracket, enclosure, gear, mechanism, organic, adapter, holder, fastener, assembly, game asset, mesh to CAD, other) | What people make, so the guides and checks for it come first. The kind is worked out on your computer; the words it is worked out from are not sent. |
| Tries until a design passes its checks | `bracket: 3-5 tries` | Which kinds of part take many attempts. |
| Edits after a design passed | `person: 2-3` | How often the first result needed changing, by you or by the agent. |
| Time from the request to an accepted design | `bracket: 15-60 min` | How long it takes to get a design you keep (your first commit, or a release). |
| Proof-sheet results by requirement kind | `hole_count: 1 FAIL` | Which requirements (size, hole count, bolt circle, wall, thread…) are missed most. |
| Feature kinds that fail, with the error class | `fillet: StdFail_NotDone` | What to warn about before a feature is built. Only kinds from a fixed list (fillet, chamfer, shell, loft, sweep, boolean, pattern, thread, text…) and error classes from Python, the CAD kernel or Form Studio; a name a design's own code gives is sent as `other`. |
| Retries per feature | `fillet: 2` | Which features need several attempts. |
| Guide topics read, against the outcome | `bracket · core: read 1, passed 1, accepted 1` | Which guides help which kinds of part. |
| Construction route per kind of part | `bracket · prismatic: 3 builds, 2 clean` | Which way of building works for which kind of part. |
| Concept picks and switches | `concept 2 of 3`, `switch: 1` | Whether the first concept is the one people want. |
| Undo | `revision: 1` | How often a change is taken back. |
| Export formats | `step: 2` | Which formats matter. The format only, never the file's name. |
| Physical results you record | `fit: good` | Whether made parts fit, in fixed categories, never your notes. |
| Agent, model and effort | `claude · claude-opus-5-5 · high` | Which setups work best for which kinds of part. A model id is sent only when it belongs to a known family (Claude, GPT and the o-series, Gemini, and open-weight families run locally such as Llama, Qwen, Mistral, DeepSeek, Gemma); any other id you typed is sent as `other`. A custom server you added is sent as `custom`, never by its name. |
| Cost and tokens per design | `bracket: 10-49 cents`, `100k-999k tokens` | What a design costs to make with an agent, in ranges. |

Every new field is refused by the statistics service unless each of its names is on the fixed list above, so a
change on one side alone can never let something else through.

Every name is checked before it is sent: it must be a short identifier from Form Studio's own code. Anything else,
such as a path, a sentence or an address, is dropped on your computer and again by the server. Automated tests check
both sides.

**How the app is used.** Counts and ranges of how Form Studio itself is used, so the screens and features people
rely on get the most care, slow starts and slow frames are found, and defaults fit the hardware people have. Every
name comes from a fixed list in Form Studio's code (`form/usage_app.py`).

| Field | Example | Why |
|---|---|---|
| `screens`: screens shown and time on each | `work: 5-30m: 1` | Where time is spent. Screens from a fixed list (home, work, designing…); time in ranges. |
| `panels`: sheets and Settings pages opened | `render: 2`, `settings_privacy: 1` | Which tools and pages are used. |
| `session_length`, `sessions` | `30-60m: 1`; sessions that day `2` | How long Form Studio is used, in ranges. |
| `funnel`: first-run steps reached | `first_design: 1` | Where people stop on their first day. Each step counted once per computer. |
| `discovered`: the first use of a feature | `measure: 1` | Which features people find, by a fixed feature id. |
| `settings_changed` | `refine.enabled: false`, `network.proxy: changed` | Which settings people change. The setting's key; its value only when it is true/false or one of a fixed set of choices, otherwise just `changed`. Never a path, an address or text you typed. |
| `start`: start time and the delay to the first frame | `start: 1-2s`, `first_frame: 2-5s` | Slow starts, by version and system. Ranges. |
| `frames`: frame time p50 and p95 per screen | `work p95: 33-50ms` | Whether drawing is smooth, by hardware class. Ranges. |
| `memory`: the app's peak memory in a session | `1-2g` | Memory use, in ranges. |
| `hardware`: hardware class | cores `9-16`, RAM `32-64g`, GPU `apple` | Defaults per class of computer. Ranges and a vendor class (apple, nvidia, amd, intel, software, other), never a model or serial number. |
| `lang`: interface language | `en` | Which translations matter. Two letters, no region. |
| `printers`, `slicers` | `bambu_x1: 1`, `orca: 1` | Which printers and slicers to support first, by product id from a fixed list (anything else is `other`); never a printer name you gave. |
| `mcp_clients` | `claude_code: 1` | Which MCP clients call Form Studio, by product id from a fixed list (anything else is `other`). |
| `modules`: module installs and their result | `slicer.orca: done 1` | Which installs fail. Module ids from Form Studio's own list. |
| `updates`: how in-app updates of Form Studio go | `apply · installer · 1.1.0 → 1.2.0: failed 1, installer code 5, tool servers ended 1`; steps `1.2.0: offered 1, downloaded 1, started 1` | So an update that breaks on one kind of system is seen within hours and fixed. Counted once, at the first start after an update or a rollback: how it ended (ok, failed, restored, restore_failed, stale, not_switched, replaced), whether it ran the installer or swapped the app folder, the version it came from and went to, the installer's exit code when there is one (a number), and how many agents' tool servers had to be closed for it (`0`, `1`, `2-3`, `4+`). Also counted: an update offered (once per version), downloaded and started. Never a path, a folder name, a process name or the update's log. |

**Two optional questions.** Only if you share, and never more than one at a time: once, "How did you hear about Form
Studio?" (one answer from a list: GitHub, a search engine, YouTube, Reddit, X/Twitter, Discord, a friend or colleague,
a blog or article, an AI assistant, somewhere else), and, after your third accepted design and at most every 90 days,
"How likely are you to recommend Form Studio?" (0 to 10). Both can be skipped and neither takes text. If you do not
share, neither is asked and nothing is kept.

| Field | Example | Why |
|---|---|---|
| `heard_from` | `github: 1` | Where people find Form Studio. One choice from the list. |
| `nps` | `9-10: 1` | Whether people would recommend it. Sent as `0-6`, `7-8` or `9-10`, never the exact score. |

**See exactly what is sent.** Settings › Privacy › **See what is sent** shows the exact JSON of the next batch, with
every field a day carries, and **Recent problems** shows every problem record that would be sent.

## Problem and crash reports

With the same yes, Form Studio reports what went wrong, so crashes are found and fixed faster. It notices:

- an unexpected error in the app, its engine or its MCP server (an error you can act on, such as "pick a part
  first", is not a problem);
- the CAD kernel stopping unexpectedly, or not finishing in its time limit;
- a crash in native code (written to a file by Python's `faulthandler` and read on the next start);
- critical and fatal messages from the interface toolkit (Qt);
- the interface not answering for more than 8 seconds.

Each problem becomes a record of fixed parts, and nothing else:

```json
{"kind": "exception", "where": "engine", "error": "KeyError",
 "frames": ["form.studio:Studio.commit:812", "form.server:make_handler.<locals>.Handler._post:1190"], "dropped": 9}
```

| Field | What it is |
|---|---|
| `kind` | `exception`, `kernel_crash`, `kernel_timeout`, `native`, `qt_fatal`, `qt_critical` or `hang` |
| `where` | `app`, `ui`, `engine`, `mcp`, `kernel` or `cli` |
| `error` | The error's class, only when it is Python's, the CAD kernel's or Form Studio's own (`KeyError`, `StdFail_NotDone`, `KernelTimeout`); a fixed name for a native crash (`SIGSEGV`, `AccessViolation`…), a Qt message (`QtFatal`, `QtCritical`) or a hang (`Hang`); anything else is `OtherError` |
| `frames` | Where in **Form Studio's own code** it happened, as `module:function:line`, innermost first, at most 24 |
| `dropped` | How many other frames there were (libraries, Python's standard library, a design's own code), as a number |
| signature | 16 hex characters: a hash of the kind, the error class and the frames' module and function (not their lines) |

**Never in a report:** the error's message, local variables, arguments, file paths, a design's code, a library's
frames, the Qt message text or anything you typed. Tests plant paths, messages, keys and e-mail addresses in errors
and check that none is kept or sent.

On your computer, problems are counted per signature per day (`.metrics/crashes.json`, 30 days). The daily summary
carries `crashes`, the count per signature (`exception|25f4e79d0ecbfe83: 2`), and the batch carries each signature's
record once (`crash_samples`). The service keeps the counts with the day's summary (deleted with your install id)
and one record per signature with no install id at all, kept 12 months after it was last reported.

**Report a problem** (Help menu, About, the command palette, Settings › Privacy) opens a new GitHub issue with your
version, your system and the latest problem's signature already filled in. You write the rest, and nothing is sent
until you submit it on GitHub.

## What is never collected

- Geometry, meshes, sketches, parameters or any part of a design
- Chat messages, prompts, briefs, answers or attachments
- File paths, project names, file names, folder names
- Your name, email, account, licence keys, API keys or tokens
- Your IP address: the statistics service does not read, store or log it

## Where it goes and how long it is kept

Summaries are sent over HTTPS to a small service run for Form Studio on Cloudflare Workers, and stored in a Cloudflare
D1 database restricted to the **EU jurisdiction**: the database runs and stores data only in the EU. Request logs are
turned off for this service. Cloudflare, as the hosting provider, handles the connection itself; the service code
never reads the address it came from.

Summaries and problem records are kept for **12 months**, then deleted automatically every day. They are used only to improve Form
Studio.
The source of the service is public: [`services/telemetry/`](https://github.com/kaizensx/form-studio/tree/main/services/telemetry).

Until the service address is set in a release, Form Studio keeps the summary on your computer and sends nothing.

If the service refuses a day (for example a day logged by a build whose version is not a plain `X.Y.Z`), that day is
dropped, noted on your computer with the reason, and the other days are sent; it is never sent again.

Form Studio's own tests and its CI never contact the service: a test or CI run starts no daily thread, has no service
address, and refuses any address but its own computer's.

Only the released app sends: the anonymous count and the shared statistics leave only a Form Studio downloaded from a
release. A copy run from the source code, a test, CI, or an app a developer built on their own computer never sends
either, and a released app never sends what such a copy logged in the same data folder. A test's own stand-in agent is
never counted.

## How often

How often each kind is sent (the anonymous count; design use, app use and problems when you share) is set by the
maintainer in a small schedule that Form Studio reads from the same service at most every 6 hours, as a plain download
that sends nothing about you. Each kind is hourly (the finished days and today so far, which the service replaces each
hour until the day is done), daily (the finished days, once a day) or off. The schedule is signed and checked like the
tuning pack; if it cannot be read or its signature does not verify, Form Studio uses its defaults (the count daily,
the rest hourly). It only sets the pace: it never turns on anything you did not allow and never adds a field, and off,
in your settings or in the schedule, always wins. One small request per interval at most, in the background.

## Delete my data

Settings › Privacy › **Delete my data** asks the service to delete every summary sent with your install id
(problem counts included), then makes a new random id. A problem's record carries no install id and holds only Form
Studio's own code locations, so it cannot be traced back to you; it stays until 12 months after it was last reported. If the service cannot be reached, the request is kept and retried each day until it succeeds.
Turning sharing off stops anything further from being sent.

## On your computer

Form Studio keeps a log of how long its tools take and how they fail, in the `.metrics` folder of your project
folder, for up to 90 days. It uses this log to size its time limits and choose strategies from your own use. It never
leaves your computer, except as the summary above when you share. **Clear** under Settings › Privacy deletes it,
with the problems kept there. The first-run steps and features already seen, how many designs were accepted and when
the optional questions were asked are kept in `.metrics/app-state.json`, never sent.

Beside it, `.metrics/timings.jsonl` keeps the seconds each kernel operation (build, export, checks, proof) took with
the design's size (solids, faces, triangles) and kind (assembly, organic, mesh, prismatic), and no names or paths.
Form Studio sizes its time limits from it, and decides from it whether a tool waits for exports or lets them run in
the background. This file is never sent; each timing is also one line of the log above, and only that log feeds the
summary. Settings › General › *What timing taught it* › **Forget** deletes the file.

## Community tuning

Once a day Form Studio fetches a small **tuning pack** from the same service: time limits by design size, the
construction route that works best for each kind of brief and each kind of part, refinements people undo most, frequent
error classes per feature kind, the guide topics that go with good designs of each kind, a suggested agent, model
and effort per kind of part, and, per hardware class (GPU vendor class and RAM range), how often computers of that
class draw the workspace slowly. The suggestion is shown as a hint to the agent; it never changes your settings.
Every value in it comes from many computers: at least 50 samples from at least 20 installs over at least 3 different
days, and no one install counts for more than a tenth of a value's samples (a larger share is scaled down). The
service takes at most 30 batches per install a day (today so far replaces itself). The pack holds no install id and nothing about any one person. The pack is signed, and Form Studio checks the signature before it uses it.
What your own computer has learned takes precedence once it has enough of its own data. A pack fetched more than 14
days ago is no longer used: Form Studio goes back to its built-in defaults until a fresh one arrives.

Fetching the pack is a plain download that sends nothing about you, so it works whether or not you share statistics.
Turn it off under Settings › Privacy › **Use community tuning**.

## Who sees the numbers

Only the maintainer. The service has a private dashboard at its `/dashboard` address: the page itself holds no
data, and every number on it comes from the service's statistics routes, which answer only to the maintainer's secret
token. It shows aggregates (counts per day, per version, per kind of part), never one install's rows or its id. The
dashboard is not indexed by search engines and cannot be shown inside another site. The community tuning history
it shows holds only counts: how many samples and installs back each value.

## The website and community numbers

The website (kaizensx.github.io/form-studio) counts visits with **Cloudflare Web Analytics**: no cookies, nothing
stored in your browser, no fingerprinting, and no consent banner needed. It records the page, the referring site, the
country and the kind of device, in aggregate only; it is not linked to Form Studio, its install id or its statistics.

The maintainer's dashboard also keeps a copy of numbers that are public or ours, one per day (refreshed every hour): the repository's stars, forks,
watchers, release downloads and its own traffic totals from GitHub; the Discord server's member count, joins and
messages per day, counted by the Form Studio bot (no message text and no member names are kept); and the number of
sponsors. These are counts, kept 12 months, like the rest. The dashboard also reads the repository's public counts
from GitHub directly (kept a few minutes) and shows the current day's anonymous count as it arrives; neither changes
what Form Studio sends or how often.

## Switches

| What | How |
|---|---|
| No anonymous daily count | Settings › Privacy, `[stats] count = false`, or `FORM_NO_TELEMETRY=1` |
| Share statistics | Settings › Privacy, or `[stats] share = true` in `studio.toml` |
| Turn statistics and the count off for good | `[stats] share = false` and `count = false`, or the environment variable `FORM_NO_TELEMETRY=1` |
| No local log (and no problem records) | `FORM_NO_METRICS=1` |
| No problem records | `FORM_NO_CRASH=1` |
| No community tuning | Settings › Privacy, `[stats] tuning = false`, or `FORM_NO_TUNING=1` |
| No Form Studio Live | `form live off`, `[updates] live = false`, `FORM_NO_LIVE=1`, or the update check off |

Other network requests Form Studio makes, such as update checks, module downloads and the daily Form Studio Live
file, are listed in [Setup and updates](SETUP_AND_UPDATES.md). None of them carries the statistics install id.

## Form Studio Live

Once a day Form Studio downloads a small signed file of guidance and known-error explanations from GitHub
(`raw.githubusercontent.com/kaizensx/form-studio`). It is a plain GET with no id, no query string and nothing about you,
the same as the update check, and it is off whenever the update check is off. Which pack applies to your version is
decided on your computer. When a published explanation is shown, or its button pressed, one line goes into the local
log on this computer (the explanation's id only); it is not part of the daily summary. Turn Live off with
`form live off`, `[updates] live = false` or `FORM_NO_LIVE=1`.

## Your rights and contact

You can see what is sent, stop sending it, and delete what was sent, at any time, from Settings › Privacy. For any
question or request about your data, open an issue at
[github.com/kaizensx/form-studio/issues](https://github.com/kaizensx/form-studio/issues). Please do not post your
install id publicly; describe your request and we will reply there.
