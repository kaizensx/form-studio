# Form Studio statistics service

A Cloudflare Worker with a D1 database in the EU jurisdiction. It receives the opt-in daily summaries the app sends
(`form/telemetry.py`) and the anonymous daily count (`form/ping.py`), deletes an install's rows on request, serves the
signed community tuning pack (`form/tuning.py`), keeps the daily marketing numbers, and serves the owner's private
dashboard. What is collected, and why, is in [docs/PRIVACY.md](../../docs/PRIVACY.md).

| Route | What |
|---|---|
| `POST /v1/ping` | The anonymous daily count: exactly `day, app_version, os, arch, started_ok` and, from 1.0.0, `first_day` (true only on a copy's first day of counting, a local flag); adds one to the counter for that day, version, system and outcome, and `first_day` to its `first` column (table `pings`); no row per request, no id, no IP |
| `POST /v1/ingest` | A batch of daily summaries. Only the fields in `FIELDS` are accepted; every name must be an identifier from Form Studio's code; at most 64 KB; 4 batches per install id per day |
| `POST /v1/ingest`, design outcomes | The optional E9 fields (`SIGNAL_FIELDS`): every key on its fixed list (`PART_KINDS`, `FEATURE_KINDS`, `EXPORT_FORMATS`, `EFFORTS`, `REQ_KINDS`, `PHYSICAL`, the bucket lists), every value a count; anything else is refused |
| `POST /v1/ingest`, app use, answers and problems | The optional E11, E12 and E16 fields (`APP_FIELDS`, `FEEDBACK_FIELDS`, `CRASH_FIELDS`): every key and bucket on its list in `src/lists.json`, which is written from `form/usage_app.py` `lists()` (tests/test_app_use.py checks they agree); a batch may carry `crash_samples`, one record per problem signature (`kind`, `where`, `error`, `frames` as `module:function:line` of Form Studio's own code, `dropped`), stored with no install id in table `crash_samples` |
| `DELETE /v1/install/:id` | Deletes every row of that install id ("Delete my data") |
| `GET /v1/tuning` | The signed tuning pack: `{"body": "<JSON text>", "sig": "<Ed25519, hex>"}` |
| `GET /v1/schedule` | The signed sending schedule (`form/stats_schedule.py`), same envelope and key as the tuning pack: body `{"schema": 1, "kind": "form-schedule", "issued", "categories": {"count", "design_use", "app_use", "problems"}}`, each `hourly`, `daily` or `off` (`count`: `daily` or `off`). The owner's, or the defaults (`DEFAULT_SCHEDULE`: count daily, the rest hourly) signed on the fly; 404 without `TUNING_SIGNING_KEY` |
| `GET`/`POST /v1/stats/schedule` | The Sending page: the current schedule, the allowed values, whether the Worker can sign; `POST {"categories": {...}}` checks, signs and keeps it (table `schedule`). Same token |
| `GET /v1/stats?days=30` | The dashboard's main data; `Authorization: Bearer <STATS_TOKEN>` |
| `GET /v1/stats/growth?days=90` | Per day: active installs (anonymous count), weekly, monthly and new sharing installs, designs made, accepted and exported; retention (day 1, 7, 30) and weekly cohorts; the opt-in funnel; starts and failed starts per version; design outcomes per version. Same token; never an install id |
| `GET /v1/stats/marketing?days=90` | The marketing snapshots, one per day and source (GitHub, site, Discord, sponsors), and `updated`: per source, when the Worker last wrote it. Same token |
| `GET /v1/stats/live` | Today so far (UTC), read at request time from the anonymous count's counters: `today` and `yesterday` as `{installs, failed, new, by_version, by_os}`, and `summaries`: `{batches_today, latest_day}` (sharing installs whose batch arrived today, counted from the `rate` table, and the newest day any summary covers). Same token; never an install id |
| `GET /v1/stats/github[?refresh=1]` | Stars, forks, watchers, open issues and open pull requests, and the latest 5 releases' downloads per asset, from GitHub's public REST API (no token unless the Worker secret `GITHUB_TOKEN` exists). Cached in D1 (`live_cache`) for 5 minutes; `refresh=1` skips the cache, but GitHub is asked at most once a minute whatever the clicks (`throttled`, `retry_after_s`); a failed ask serves the last good answer with `stale`. Same token |
| `GET /v1/stats/algorithm?packs=120&days=90` | Every tuning pack built (table `tuning_history`), its inputs (samples and installs behind every candidate value), what moved from the pack before, whether the current pack's signature verifies (and the public key, to compare with `form/tuning.py` `PUBKEY`), and the design outcomes per day for the before and after. Same token |
| `POST /v1/marketing` | One day's marketing snapshot from `.github/workflows/marketing-collect.yml`: `{day, github?, discord?, site?, sponsors?}`, shape and size checked (256 KB). An upsert: one row per day and source, so the hourly collector replaces the day's numbers (and `updated`) instead of adding rows. Same token |
| `GET /dashboard`, `/dashboard/<page>` | The owner's dashboard (static files in `dashboard/`, through the `ASSETS` binding). Pages: overview, growth, marketing, health, usage, quality, algorithm, report |
| cron, 03:17 UTC daily | Deletes rows older than 12 months, then builds and signs the tuning pack and adds it to the history |

The Worker never reads the client's IP address and never writes to the console; Workers observability and Logpush
are off in `wrangler.toml`. Every tuning value needs 50 samples from 20 installs over 3 days before it ships, no install
counts for more than a tenth of its samples, and ingest takes at most `INGESTS_PER_DAY` (30) batches per install id a
day (409 beyond; a refused batch names the part it refused in `at`). A day may be today (from 1.0.1, the kinds the
schedule sends hourly): the row for that install, day and version is replaced each hour until the finished day
replaces it once more. Versions are plain `X.Y.Z`. The anonymous count has no id
to rate-limit by: its payload is checked and capped at 1 KB, and a Cloudflare rate-limiting rule on `/v1/ping` (in
the dashboard, by IP at the edge, never stored) is the way to blunt abuse if it is ever needed.

## The dashboard

Open **https://form-telemetry.form-studio-bot.workers.dev/dashboard/**, paste the stats token once (the value of
`TELEMETRY_STATS_TOKEN`), and it stays in that browser's localStorage until **Sign out**. The token is sent only as a
bearer header to the `/v1/stats*` routes, which stay the only gate; it is never put in an address or a cookie. The
page itself is a shell with no data: the Worker serves it with a strict Content-Security-Policy (no inline script or
style, `frame-ancestors 'none'`), `X-Robots-Tag: noindex`, `Referrer-Policy: no-referrer` and `nosniff`, and passes
none of the request's headers to the asset store.

| Page | What it shows |
|---|---|
| Overview | Fourteen tiles, each with its 7- and 30-day trend and a sparkline: daily, weekly and monthly active installs, new installs, share rate, crash-free starts, designs accepted, GitHub stars, site visitors, downloads, Discord members, problem reports, sponsors; and NPS (score and the 0–6, 7–8, 9–10 split; answers carry no day, so no trend) |
| Growth | The funnel (site visitors, downloads, first launches from the anonymous count's first-day flag, new sharing installs, made, accepted, exported) with the conversion at each step; active installs by version and system; version adoption (days to half the active installs); rolling retention and weekly cohorts as a heatmap |
| Marketing | GitHub (stars, forks, watchers, traffic, clones, referrers, pages, downloads by version, system and asset), the site (visitors, pages, referrers, countries, devices), Discord (members, joins and leaves, messages), sponsors, "how did you hear about us" (`heard_from`), and NPS (`nps`) |
| Health | Crash-free starts and sessions (`sessions`) per version, failed starts per day, top problems (`crashes`: error, where, kind, count, installs, first and last version, trend; open a row for its own frames, dropped frames, first and last day and systems), the slowest tools (p90), error classes, and side by side for the newest four versions (`errors_by_version`), frame time and memory per hardware class |
| Usage | Panels opened (Settings pages by their 1.1 names, `SETTINGS_PAGES` in `dashboard/pages.js`; the ids of earlier versions, such as `settings_apps` and `settings_advanced`, count with the page that holds them now, as `SettingsPages.js` aliases them), module installs by result, start and first-frame time, frame times per screen (p95, with the usual p50), sessions per day, the hardware mix (cores, memory, graphics), the first run step by step, languages (`app_use`, `hardware`, `usage`); screens, time per screen, session length, feature discovery, settings changed, features used, kinds of part, routes and their success, exports, concept picks, slicers, printers, MCP clients, models and effort, cost and tokens |
| Quality | Tries until a design passes, edits after the agent, time to accept, proof-sheet results, feature failures by error class, retries, and all of it per release |
| Algorithm | The current pack (date, number, installs and samples behind it, signature), what it learned per kind of part, routes, refine rules and deadlines, the pack-by-pack timeline of what moved (with the samples behind each value), the before and after of each pack (estimated: a correlation, not proof), and the values still short of their samples |
| Sending | How often copies send each kind (hourly, daily, off), saved and signed with the tuning key; and the versions in use today, with the share on 1.0.1 or later (the first to read the schedule). It only sets the pace of what each person allowed; off always wins in the app |
| Weekly report | The last 7 finished days against the 7 before (NPS from the 14-day counts less the last 7), laid out to print or save as PDF |

**Close to live.** The Overview opens with **Today so far** (installs counted today, new installs, failed starts,
sharing batches in, today by version and by system) and **GitHub now** (also on the Marketing page). The page
refreshes every 60 seconds while its tab is visible and pauses while it is hidden; the **Refresh** button (a real
button, next to print) reloads everything now and asks the Worker to skip its GitHub cache, which it allows at most
once a minute; the 60-second wait starts again after it. Under the header, each source says how fresh it is:

| Source | Freshness |
|---|---|
| Today so far | Live: each copy is counted on its first start of the UTC day (`form/ping.py`), as it starts |
| GitHub | Up to 5 minutes old (the Worker's cache) |
| Marketing | Hourly (the collector); GitHub's repository traffic itself only updates about once a day on GitHub's side |
| Usage summaries | As the Sending page sets it, per kind: hourly (the finished days and today so far, each hour) or daily (the finished days, once a day; copies before 1.0.1 always do this) (`form/telemetry.py`, `form/stats_schedule.py`); "through" names the newest day covered |

Every panel has **CSV** to download its numbers, and the print button prints the page. A range picker sets 7, 30 or
90 days; trends always read the last 61 days. Wherever nothing has arrived yet, a panel says **No data yet** and why;
a missing day is a gap, never a zero, and no number is ever made up.

**Crash, session and usage fields.** The crash and usage panels read these parts of the `GET /v1/stats` answer
(plan rows E11, E12, E16; `appUse` and `crashTable` in `src/index.js`):

```
crashes:    { "<signature>": { kind, n, installs, first_version, last_version, days: { "YYYY-MM-DD": n },
                               where, error, frames: ["module:function:line"], dropped, by_version, by_os,
                               first_day, last_day } }                      top 100 by count
sessions:   { "<version>": { n, crashed } }       crashed: native crashes and Qt fatal errors, which end a session
usage:      { screens: {name: n}, screen_time: {name: {bucket: n}}, session_length: {bucket: n}, discovery: {feature: n},
              settings: {key: n}, first_run: {step: n}, slicers: {name: n}, printers: {name: n}, mcp_clients: {name: n},
              languages: {code: n}, hardware: {class: n}, frame_ms: {class: {bucket: n}}, memory_mb: {class: {bucket: n}},
              heard_about: {answer: n} }           class: "<gpu vendor class>|<RAM bucket>"; frame_ms: workspace p95
heard_from: { "<answer>": n }
nps:        { "0-6": n, "7-8": n, "9-10": n, answered, score }        score: % promoters minus % detractors
app_use:    every APP_FIELDS field summed as sent (panels, modules, start and first-frame time, frames per screen…)
hardware:   { cores: {bucket: n}, ram: {bucket: n}, gpu: {class: n}, classes: {class: n} }     install-days
updates:    { by_platform: {"<os> <arch>": {<outcome>: n, total}}, by_path: {"<from>|<to>": {<outcome>: n, total,
              modes, platforms: {"<os> <arch>": {ok, total}}}}, by_day: {day: {"<os> <arch>": {ok, total}}},
              codes: {"<os> <arch>": {"<exit code>": n}}, codes_by_path, tool_servers: {bucket: n},
              funnel: {"<to>": {offered, downloaded, started, ok, not_ok}}, rollbacks: {<outcome>: n, total} }
```

**Updates.** A day's `updates` (form/usage_app.py, event `update`) counts how in-app updates ended, keyed
`<action>|<mode>|<from>|<to>` (apply or rollback, installer or swap, both X.Y.Z): `results` per outcome (lists.json
`update_outcomes`), `codes` (installer exit codes of the outcomes that were not ok, integers within a process exit
code's range), `tool_servers` (agents' tool servers ended for it, in buckets) and `steps` per target version (offered,
downloaded, started). The Health page's Updates section shows the success rate per system and per from-to path, the
exit codes and the funnel, and marks a system below 90 %. The outcome is counted by the start after the update, so a
copy on the hourly schedule shows it within the hour after that start; on the daily schedule, the next day.

`GET /v1/stats/growth` gives `funnel.first_launches`: the anonymous count's `first_day` total in the range.

To look at it on this computer, with the Worker's own code on the local D1 stand-in:

```
cd services/telemetry
npm ci
npm run dashboard            # empty, as the live service is today
npm run dashboard:sample     # made-up numbers from test/sample.js, written only to the local stand-in
```

Then open http://localhost:8787/dashboard/ with the token `local`. Sample data never goes to the live Worker.

Form Studio Live sends nothing to this service: a remedy shown or pressed is one line in the local log only
(docs/PRIVACY.md, *Form Studio Live*), so the dashboard has no Live panel. Adding one needs the optional `remedies`
field of the Live plan (docs/plans/2026-12-04-live-channel.md, section 10) first.

**A snapshot for a bug pass.** `.github/workflows/stats-snapshot.yml` (Actions › Statistics snapshot › Run workflow,
7, 30 or 90 days) runs `scripts/telemetry/stats_snapshot.py`: it reads `/v1/stats`, `/growth`, `/live` and
`/algorithm` with `TELEMETRY_STATS_TOKEN` and adds a Markdown summary (starts and sessions by version, top problems,
error classes by version, slow and failing tools, module installs by result, agents, first run, hardware and systems)
with the aggregates as compact JSON, as a comment on the issue "stats: snapshots" in the private
kaizensx/form-studio-ops (`FORM_OPS_TOKEN`, Issues: write). The repository is public and so are its logs: the job
prints only "written" or a short reason and keeps no artifact. Read it with
`gh issue view --comments -R kaizensx/form-studio-ops "<number>"`.

## Marketing numbers

`.github/workflows/marketing-collect.yml` runs `scripts/telemetry/collect_marketing.py` every hour at :40 (and on
demand) and posts to `POST /v1/marketing`. Every run is idempotent: it posts today's snapshot (GitHub, sponsors, and
the site and Discord so far today), and in the first six hours of a UTC day (or with **close_day** on a manual run)
re-reads yesterday's final site and Discord numbers; the Worker keeps one row per day and source, so a run replaces
the day's numbers rather than adding one. GitHub's traffic numbers (views, clones, referrers, pages) only change about
once a day on GitHub's side, however often they are read. Scheduled runs come from the default branch. Each source is
optional; one that is missing or refused is skipped with a notice and the others still go:

| Source | Needs |
|---|---|
| Repository counts, releases and their downloads, the star history | the workflow's own token |
| Repository traffic (views, clones, referrers, pages) | `FORM_OPS_TOKEN` with push or Administration: read on the repository |
| Discord members, joins and messages per day | `DISCORD_BOT_TOKEN` and the variable `DISCORD_GUILD_ID` (joins need the bot's Server Members intent; messages need Read Message History) |
| The site's Web Analytics | `CLOUDFLARE_API_TOKEN` with **Account › Account Analytics › Read**, and `CLOUDFLARE_ACCOUNT_ID` |
| Sponsors | `SPONSORS_TOKEN` |

The site's beacon token is public and lives in `site/tools/chrome.py` (`WEB_ANALYTICS_TOKEN`); every page carries the
beacon in its footer block, and an empty token removes it.

## Tests

```
cd services/telemetry
npm ci
npm test
```

The tests run the Worker's own SQL on Node's built-in SQLite (`test/d1.js`), so they need no Cloudflare account. The
fixtures in `test/fixtures/` are written by the app's code: `day-from-app.json` is what `form/telemetry.py` makes, and
`signed-pack.json` is signed by `form/modules/ed25519.py`; both sides' tests read them. `test/dashboard.test.js` checks
the dashboard's headers, that every data route needs the token, the pack history and diff, growth and the marketing
snapshots; `test/render.test.js` draws every page in a DOM (happy-dom), empty and with the sample, and clicks Refresh;
`test/live.test.js` checks today so far, the GitHub cache and its once-a-minute limit (GitHub is a stand-in,
`fakeGitHub` in `test/sample.js`: the tests never reach the network), the hourly marketing upsert and the refresh
timer.

## Deploying

`.github/workflows/telemetry-deploy.yml` tests on every change, and on a push to `dev` or `main` deploys when the
repository has the secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`. It creates the D1 database once
(`wrangler d1 create form-telemetry --jurisdiction eu --location weur`), applies `migrations/`, deploys (the Worker and
the dashboard's files in `dashboard/`), and copies `TELEMETRY_STATS_TOKEN` and `TELEMETRY_TUNING_KEY` to the Worker's
secrets `STATS_TOKEN` and `TUNING_SIGNING_KEY` when they exist. Without the Cloudflare secrets it says so in a notice
and deploys nothing.

To start the statistics from zero (before a launch, say), run the workflow by hand (Actions › Telemetry service › Run
workflow) with **reset** ticked and **confirm** set to the exact words `empty the statistics`. Only when the run is
started by `kaizensx`, it deletes every row of every data table
(`days`, `rate`, `tuning`, `pings`, `tuning_history`, `marketing`, `crash_samples`, `live_cache`, `schedule`; the
sending schedule goes back to the defaults) with `wrangler d1 execute
form-telemetry --remote`, before the deploy, and prints the row counts before and after. The schema and
`d1_migrations` stay. It cannot be undone: D1 Time Travel (`wrangler d1 time-travel restore`) is the only way back.
Anyone else ticking it gets a warning and nothing is deleted; with any other confirmation the run fails before it deletes
or deploys anything; reset is off by default and pushes never reset.

Owner steps, once:

1. Create a Cloudflare API token (Workers Scripts: Edit, D1: Edit) and add the repository secrets
   `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`.
2. Make a long random dashboard token (`python -c "import secrets; print(secrets.token_urlsafe(32))"`) and add it as
   `TELEMETRY_STATS_TOKEN`. It opens the dashboard and lets the marketing workflow post.
3. Run `python scripts/telemetry/keygen.py --out ~/form-tuning-signing.key`, add the file's content as
   `TELEMETRY_TUNING_KEY`, and put the printed public key in `form/tuning.py` `PUBKEY`. The Algorithm page shows the
   key the Worker signs with, to compare.
4. Run the workflow (or push a change here). Then set the Worker's address as `[stats] endpoint` default in
   `form/config.py` (`https://form-telemetry.<your subdomain>.workers.dev`), so a release starts sending.
5. For the site's numbers: edit the Cloudflare API token and add **Account › Account Analytics › Read**. (The Web
   Analytics site for kaizensx.github.io exists; its beacon token is already in `site/tools/chrome.py`.)
6. For repository traffic: give `FORM_OPS_TOKEN` push access, or Administration: read, on kaizensx/form-studio.
7. For the sponsor count: create a classic personal access token with `read:user` (Settings › Developer settings ›
   Personal access tokens) and add it as `SPONSORS_TOKEN`.
8. For Discord joins: Developer Portal › the application › Bot › turn on **Server Members Intent**.
