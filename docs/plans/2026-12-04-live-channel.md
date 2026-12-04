# Form Studio Live: content channel and live remedies

Design only, nothing implemented. To be saved as `docs/plans/2026-12-04-live-channel.md`. All file:line references are to the tree at `6988867` (1.0.3). Unverified items are listed at the end.

> **Owner decision, 2026-12-04: Live lives in the form-studio repository, not a repository of its own.** The signed
> index is `live/v1/index.json` on `main`; packs are immutable files `live/packs/pack-<sha12>.json.gz` on `main` (not
> release assets, so the Releases page and the updater's "latest" stay clean); sources are `live/lines/` and
> `live/surfaces/`. Workflows that build the app ignore pushes that touch only `live/**`. URLs:
> `https://raw.githubusercontent.com/kaizensx/form-studio/main/live/v1/index.json` and
> `.../main/live/packs/<file>`. Wherever this document says `kaizensx/form-studio-live`, read the `live/` folder of
> form-studio.

## Built for 1.1.0 (2026-12-04)

Phases 1–3 and the safe parts of 4–5 are in the tree; the rest of this document is the design they follow.

| Phase | Built | Where |
|---|---|---|
| 1. Core | Signed index (Ed25519, `form/modules/ed25519.py`), pack SHA-256/size/gzip/app-range checks, serial (no rollback), 45-day expiry, revoked list, rollout buckets, daily fetch in the engine thread, cache in `<data>/.live/` re-verified on read, `GET /api/live`, `POST /api/live/refresh`, `POST /api/live/hit`, `form live status\|refresh\|off\|on`, off switches (`FORM_NO_LIVE`, `[updates] live`, update check off, `[live] <section>`, dev builds need `FORM_LIVE_DEV=1`). The owner's live and root public keys are in `form/live/keys.py`, so Live is on in 1.1.0; nothing published yet (a 404) reads quietly as bundled only. | `form/live/{__init__,keys,verify,routes,cli}.py`, `form/telemetry.py` |
| 2. Remedies | Matching (surface, adapter, step, software, os, app range, error class, any/all, safe regex; override before the built-in explanation, fallback after), the fixed action list with the URL allow-list, hooks in chat (CLI and API errors), the agent test, failed setup steps (`step["remedy"]` beside `step["help"]`), the slicer and studies, `RemedyBtn.qml` in Talk, InstallLog, SetupPage, BenchCard and ConnectCard, the *updated guidance* tag, local hit log. | `form/live/{remedy,actions}.py`, `form/chat.py`, `form/connect.py`, `form/installer.py`, `form/slicer.py`, `form/studies.py`, QML |
| 3. Publisher | `scripts/live/{keygen,build,sign,sign_root,try,surface}.py` over `form/live/publish.py`; `live/` with `lines/1.1/` (an empty pack line); `live-publish.yml` (PR check; publish in Environment `live-publish`, inert until `LIVE_SIGNING_KEY` is set; weekly re-sign); `app.yml` commits each release's surface manifest; app build workflows ignore `live/**`. | `form/live/publish.py`, `scripts/live/`, `live/`, `.github/workflows/` |
| 4. Guidance and agent text | Overlay in `guidance.read_bytes`, `files`, `skills` with `bundled=True` for `gen_skills`; `base_sha256` rule; append-only instructions and prompt (never formatted), caps. | `form/guidance/__init__.py`, `form/mcp_server.py`, `form/chat.py`, `form/live/overlay.py` |
| 5. Data and recipes | Material patch (sourced records only, marked `live`), `pointers.library_min_tag` in the library row; install recipes (T2, root-signed, bound to serial and line) with the operations `disable`, `order`, `note`, `open_url` (same host), applied in `methods_for` and `manual`. | `form/material_library.py`, `form/modules/items.py`, `form/installer.py` |

Tests: `tests/test_live_{verify,fetch,remedy,build,overlay}.py`, the journey `install_remedy.py`
(`test_install_remedy`), `scripts/ci/selftest.py` (`LivePublish`).

**Left, and why**
- TODO (T2): the recipe operations `param` and `script_path` are not implemented. Both change command text; `param`
  needs the installer's brew/winget/flatpak/npm command templates factored into one function the overlay can call
  (they are built inline today), and `script_path` a host-equality check against that rebuilt command. Until then a
  pack's `param` or `script_path` operation is ignored by this reader (unknown operation), and `build.py` refuses it.
- The provider probe (§6.4, `providers.py:352`) has no error emit at that line any more; the updater outcome's Python
  producer was still not located: neither carries remedies yet.
- `pointers.modules_bad_tags` is validated and readable (`overlay.pointers()`), but nothing acts on it yet.
- Phase 6 telemetry (`remedies` counts in the shared summary, Worker, dashboard) is not done: hits are logged locally
  only, kind `live`.
- `backport.py`, the per-tag test runs in `live-publish.yml` and a generic `StudioError.public()` hook are not done.
- The `every_action` journey was not extended for the remedy buttons; `install_remedy.py` covers the setup card.
- Content: `live/lines/1.1/remedies/` holds the first remedies (Gemini quota on a personal account, a module's
  download source down). Nothing is published until the owner approves the first `live-publish` run.

## 1. Goals and non-goals

**Goals**
- Fix what users hit (wrong guidance, a stale install command, an unexplained error) without an app release.
- One signed, versioned pack, fetched daily in the background and never blocking. Any failure falls back to the bundled copy.
- Per-app-version targeting: every released version that has a Live reader keeps receiving a pack it understands.
- Remedies: published `{signature, message, hint, one action}` entries, matched locally against errors and shown where the error is shown.

**Non-goals**
- No executable code: no Python, QML, JS, shell fragments or free-form commands.
- No new app behaviour: remedy actions come from a fixed in-app list.
- No per-user targeting and no identifiers in requests. The app picks its pack locally.
- Does not help 1.0.0–1.0.3, which have no reader. Live starts with the first release that ships `form/live/`.
- Does not replace `compat.json`, the modules mirror, the tuning pack or the study library. It points at them.

## 2. What exists and is reused

| Need | Existing code | Reuse |
|---|---|---|
| Ed25519 without a compiled dependency | `form/modules/ed25519.py:97-123` (`public_key`, `sign`, `verify`, pure Python) | Verify in the app, sign in the publisher. No new dependency. |
| Signed envelope `{body, sig}`, key pinned in source | `form/tuning.py:49` (`PUBKEY`), `:172-187` (`verify`), `:191-224` (`refresh`), `:237-259` (`pack`, re-verified on every read, `MAX_AGE_DAYS`) | Same envelope, cache and re-verify-on-read pattern. |
| Domain separation in signed text | `form/stats_schedule.py:38` (`KIND = "form-schedule"`), Worker `services/telemetry/src/index.js:489-492` | `"kind": "form-live-index"` in the signed body. |
| Daily background fetch, fixed URL, cache, never raises | `form/modules/compat.py:244-272` (`fetch`), `:285-304` (`current`), `:198-221` (`_get`: https/file only, 8 MB cap, `net.urlopen`) | Same fetch shape and `FORM_LIVE_URL` file:// override for tests. |
| Add-only schema rules | `form/modules/compat.py:11-24` | Same reader rules, stated in section 9. |
| App-version keying | `form/modules/compat.py:144-149` (`app_key`) | Pack selection by app version. |
| Immutable release assets with SHA-256 | `form/exemplars/library_pack.py:295-345`, `form/modules/mirror.py:26-27` | Packs are content-addressed release assets. Only the index moves. |
| Rollout buckets, never sent | `form/updates.py:268-302` (`install_id`, `bucket`, `in_rollout`) | Optional `rollout` percentage per pack. |
| Daily engine thread | `form/telemetry.py:861-908` (`start`, `_loop`) | One more `try:` block calling `live.refresh(cfg)`. |
| Off switches | `form/updates.py:197-200`, `form/modules/compat.py:187-195` | `[updates] live = false`, `FORM_NO_LIVE=1`, and off whenever update checks are off. |
| Known-error pattern | `Adapter.explain` at `form/agents/base.py:230`, `gemini.py:124`, `antigravity.py:379`, `api.py:648`, `form/compat.py:96`, `form/slicer.py:114`, `form/agents/compat.py:82` | Remedies return the same `{"kind", "message", "hint", "link"}` dict. |
| Key generation script | `scripts/telemetry/keygen.py`, `scripts/compat/keygen.py` | `scripts/live/keygen.py`, same shape. |
| Skills as one source, three readers | `form/guidance/__init__.py:1-9`, `scripts/gen_skills.py:25-27` | Overlay inside `guidance.read_bytes`, so all readers agree. |

**Findings that shape the design**
- `form/modules/compat.py:62` has `PUBKEY = ""`. The compat list is checked only against a SHA-256 from the same origin, so it has integrity but no authenticity. Live must not copy this: an empty Live key means Live is off.
- The tuning and schedule key lives online in the Worker (`TUNING_SIGNING_KEY`, `index.js:904-911`). That is fine for numbers. It is not acceptable for text that agents obey or for install recipes.
- Install methods are shell strings, some `curl … | bash` (`form/installer.py:431-444`, `:661-687`). "Install recipes" cannot be free data, or the channel becomes remote code execution.
- Guidance and prompt text is read by agents that hold tools. It is data to the app but instructions to the agent, so it gets a stricter trust tier than display text.
- The study sources live in `fetch_study.py` inside the form-library release, which the app runs with `python3 -I` (`form/modules/items.py:289`, `library_pack.py:404`). Live must not carry that. It carries only a minimum library tag and remedies; the fix is a republished form-library release.

## 3. Hosting, signing, trust tiers

**Hosting: GitHub, a new public repo `kaizensx/form-studio-live`.**
- Index (the only mutable file): `https://raw.githubusercontent.com/kaizensx/form-studio-live/main/v1/index.json`, the same pattern as `compat.py:59`.
- Packs: immutable release assets, `https://github.com/kaizensx/form-studio-live/releases/download/live-<serial>/pack-<sha12>.json.gz`.
- Why not the Worker: its key is online, it has a D1 dependency, and a GitHub repo gives history and review for free. The signature is host-independent, so a Worker mirror (`GET /v1/live/*`) can be added later as a second source with no trust change.
- A separate repo keeps the main repo at `main` + `dev` only.

**Signing: Ed25519 with `form/modules/ed25519.py`. Two keys, three tiers.**

| Tier | Content | Signed by |
|---|---|---|
| T0 display | remedies, explanation texts, notes, compat pointers, material data | `live` key |
| T1 agent text | guidance files, MCP instruction additions, prompt additions | `live` key, released only through a GitHub Environment with the owner as required reviewer |
| T2 exec-affecting | install recipe changes | `root` key, offline on the owner's Mac, never in CI |

- `form/live/keys.py`: `LIVE_PUBKEYS = ("<hex>", "<next hex>")` and `ROOT_PUBKEYS = (...)`. Two slots each allow rotation: publish with the new key once every supported version lists it. Empty tuple means the tier is off. `FORM_LIVE_PUBKEY` and `FORM_LIVE_ROOT_PUBKEY` override only when `form.test_run()` is true or the URL is `file://`.
- The index envelope is `{"body": "<json text>", "sigs": [{"key": "<pub hex 8>", "sig": "<hex>"}]}`. The signed text is the exact `body` bytes.
- Packs are not signed. The signed index carries each pack's SHA-256 and size.
- T2 sections inside a pack carry their own root envelope `{"body", "sig"}`. Their body repeats `serial` and the pack's `app` range, so a root-signed block cannot be replayed into another pack line.

**Anti-rollback and freshness**
- `serial` is an integer that only grows. The app refuses an index whose serial is below the cached one.
- `expires` is set by the publisher to `issued` + 45 days. A weekly cron re-signs the unchanged index. After expiry the app uses bundled data, which bounds a freeze attack.
- `revoked: [sha256…]` lists packs never to use, even from cache.

## 4. Pack format

`v1/index.json` body (under 16 KB):

```json
{"schema": 1, "kind": "form-live-index", "serial": 42,
 "issued": "2026-12-04T10:00:00Z", "expires": "2027-01-18T10:00:00Z",
 "packs": [
   {"app": {"min": "1.0.4", "below": "1.1.0"}, "pack_schema": 1,
    "sha256": "…", "size": 143220, "url": "live-42/pack-ab12cd34ef56.json.gz",
    "rollout": 100}
 ],
 "revoked": [], "notice": ""}
```

- The app takes the first entry where `min <= version < below` and `pack_schema <=` its own. No match means bundled only.
- `url` is relative to the fixed release base. An absolute URL is refused.
- Dev builds (`-dev`) match on their base version and are off unless `FORM_LIVE_DEV=1`.

Pack body (gzip JSON, cap 2 MB unpacked; the whole of `form/guidance` is 133 KB gzipped today):

```json
{"schema": 1, "kind": "form-live-pack", "serial": 42, "app": {"min": "1.0.4", "below": "1.1.0"},
 "guidance": {"files": {"failure-recovery/references/recovery.md": {"text": "…", "base_sha256": "…"}}},
 "agent_text": {"instructions_append": "…", "prompt_append": "…",
                "adapter_append": {"gemini": "…"}},
 "remedies": [ … section 7 … ],
 "recipes": {"body": "<json text>", "sig": "<root sig hex>"},
 "materials": {"patch": {"PLA": {"properties": {"poisson": {…}}}}},
 "pointers": {"library_min_tag": "v1.0.1", "modules_bad_tags": ["modules-1.1.1"]}}
```

- Every section is optional. An unknown section or field is ignored. A section that fails validation is dropped alone; the other sections still apply.
- Source layout in the live repo: `lines/<line>/guidance/**`, `lines/<line>/agent_text.json`, `lines/<line>/remedies/*.json`, `lines/<line>/recipes.json`, `lines/<line>/materials.json`, and `surfaces/<version>.json` (section 8).

## 5. Fetch, cache, fallback

New package `form/live/` (stdlib only, importable by the MCP server and the CLI):

| Module | Role |
|---|---|
| `__init__.py` | `enabled(cfg)`, `refresh(cfg, force=False)`, `pack(cfg)`, `status(cfg)`, `section(name)` |
| `keys.py` | public keys |
| `verify.py` | envelope, serial, expiry, pack hash, per-section validators |
| `overlay.py` | typed accessors: `guidance_bytes`, `instructions_append`, `prompt_append`, `recipes`, `material_patch`, `pointers` |
| `remedy.py` | matching (section 7) |
| `actions.py` | the fixed action list |

- **Trigger:** `form/telemetry.py:904-908`, one more block after the tuning refresh. This already runs 120 s after engine start and then hourly; `refresh` returns at once if the last try was under 24 h ago. "Check now" is `POST /api/live/refresh`, the pattern at `form/stats_routes.py:107`.
- **Request:** plain GET, `User-Agent: FormStudio/<version>` as at `tuning.py:230`, no id, no query string, `If-None-Match` with the cached ETag. Transport is `net.urlopen` with the `_get` rules of `compat.py:198-221`: https or file only, timeout 5 s, 16 KB index cap, 2 MB pack cap. `telemetry.guard(url)` keeps test runs local.
- **Cache:** `<data>/.live/index.json` (envelope + `fetched` + `tried` + etag), `<data>/.live/pack-<sha>.json`, `<data>/.live/state.json` (highest serial seen). Writes go through tmp + `os.replace` (`tuning.py:209-211`). The previous pack is kept for one cycle.
- **Read path:** `live.pack(cfg)` re-verifies the index signature, expiry, serial and pack SHA on load, memoised by `(path, mtime, day)` as at `tuning.py:246-259`. Pure-Python verify is slow, so the memo matters. The MCP server process reads the cache only and never fetches.
- **Fallback:** missing key, off switch, offline, bad signature, lower serial, expired, revoked, no matching entry, hash mismatch or a parse error all yield `pack() is None`, and every hook returns bundled data. Hooks wrap the overlay call in `try/except Exception`.
- **Status:** `GET /api/live` returns `{enabled, serial, issued, expires, source: "live"|"bundled", sections, why}`, shown as one line in Settings › Updates & network.
- **Local kill:** `FORM_NO_LIVE=1`, `[updates] live = false`, and per section `[live] guidance = false`, and so on. `form live status|refresh|off` in the CLI.

## 6. How each content kind overrides bundled data

**6.1 Guidance (T1)**
- Hook `form/guidance/__init__.py:106-110` (`read_bytes`): if the overlay has `<skill>/<rel>`, return it. `files()` at `:97-103` and `skills()` at `:91-94` union with overlay names.
- The three readers stay consistent: `form/design_guide.py:53-54` (TOPICS text, loaded at import), `form/mcp_skills.py:64-70` (digests from the same bytes), `guidance.body` at `:137`.
- `scripts/gen_skills.py:25-27` must read bundled bytes: add `read_bytes(..., bundled=True)` and use it there and in `tests/test_guidance_index.py`.
- Validation: skill name matches `_NAME` (`:79`); `rel` matches `^(SKILL\.md|references/[a-z0-9-]+\.md)$`; UTF-8; at most 128 KB per file; SKILL.md frontmatter passes `frontmatter()` with `name == skill`. If `base_sha256` is present it must equal the bundled file's hash, so a patch written against another build is skipped.
- `TOPICS` (`:19-45`) is code. Live can replace a topic's file and add reference files or skills, but cannot add a design_guide topic name in schema 1.
- Takes effect at the next MCP server start, that is, the next agent run. The Claude Code plugin copy (`plugins/form/skills`) is not affected; it updates through the repo.

**6.2 MCP instructions and prompt additions (T1, append-only)**
- `form/mcp_server.py:597`: `instructions=INSTRUCTIONS + live.overlay.instructions_append()`.
- `form/chat.py:211`: after `PROMPT.format(...)`, append `live.overlay.prompt_append(adapter_id)`. Appended text is never passed through `.format`.
- Caps: 1,500 characters for instructions, 4,000 for the prompt, 1,500 per adapter. Printable text only, no control characters.
- Append-only is deliberate. A bad publish cannot delete the sandbox and safety lines of `PROMPT` (`chat.py:43`) or the rules of `INSTRUCTIONS` (`mcp_server.py:41`), and old versions keep their own base text.
- Tool descriptions are not overridable in schema 1.

**6.3 Install recipes (T2, root-signed, constrained operations)**

Hook `form/installer.py:950-965` (`methods_for`): after `sw.methods(platform, ctx)`, call `live.overlay.recipes().apply(sw.id, platform, methods)`. This is one choke point; `plan` (`:968`), `manual` (`:976`) and `by_hand` (`:467`) go through the same list, which needs a small refactor so `manual` and `by_hand` call a shared helper.

Allowed operations, each keyed by `(software id, platform, method id)`:

| Operation | Rule |
|---|---|
| `disable` | sets `available=False` and `reason` (text, at most 200 characters) |
| `order` | a permutation of existing method ids |
| `note` | replaces `Method.note` (text) |
| `open_url` | replaces the URL of a `kind == "open"` method; https; host on the allow-list of section 7 |
| `param` | for template methods only (brew, winget, flatpak, npm): replaces the package identifier; must match `^[A-Za-z0-9@/._-]{1,80}$`; the command is rebuilt by the app's own template (`installer.py:386-404`, `:609-628`) |
| `script_path` | for `curl … \| bash` methods: replaces the URL path only; the host must equal the bundled method's host |

- No operation adds a method, sets `commands` or changes `kind`.
- Checksums and wheels stay in `form/modules/lock.json` and the mirror. Live carries `pointers.modules_bad_tags` and remedies. A bad pin is fixed by republishing the mirror or lock, per the owner rule "fix the data".
- The existing consent holds: commands are shown before they run and nothing installs unless asked (`installer.py:3-8`).

**6.4 Known-error explanations (T0)**

Delivered as remedies. `form/live/remedy.py` exposes `find(ctx) -> dict | None`. Call sites:

| Surface | Hook |
|---|---|
| Chat, CLI run failed | `form/chat.py:1246`: after the built-in chain, `live.remedy.find(surface="chat", adapter=adapter.id, text=job.error + err_text)`; an `override` remedy is checked before the chain |
| Chat, API error | `form/chat.py:1589` |
| Agent test | `form/connect.py:402` |
| Provider probe | `form/agents/providers.py:352` |
| Setup step failed | `form/installer.py:1297-1303` and `:2018` (AutoJob): add `step["remedy"]` next to `step["help"]` |
| Slicer | `form/slicer.py:80`, `:124`, `:149` |
| Study failed | `form/studies.py:299`, `:375`, `:585`: add `error["remedy"]` |
| Updater | the outcome read by `SetupPage.qml:38` and `UpdateSheet.qml:55`; Python producer not located |
| Any `StudioError` | `form/studio.py:184` (`public()`): optional generic hook, phase 4 |

**6.5 Material data (T0)**
- Hook `form/material_library.py:195-197` (`_data()`): deep-merge `materials.patch` over `DATA`, add-or-replace per property.
- Each patched property must carry `value`, `unit` (equal to `PROPERTY_UNITS` at `:185`), `source`, `url` (https) and `quote`. No rule-of-thumb values, in line with `material_data.py:11-12`.
- A patched record gets `"live": serial`, so evidence output can say where the value came from.

**6.6 Study sources and compat (pointers only)**
- `pointers.library_min_tag`: `form/exemplars/library_pack.py:147` (`latest`) treats an installed pack below it as "update available", plus a remedy text. The fix itself is a new form-library release.
- Compat stays in `form/modules/compat.py`. Recommended alongside this work: set `compat.PUBKEY` (`:62`) and the `COMPAT_SIGNING_KEY` secret (`compat-watch.yml:159`).

## 7. Remedies

**Schema** (array in the pack, at most 300 entries):

```json
{"id": "gemini-quota-2026-12", "mode": "fallback",
 "match": {"surface": ["chat", "connect"], "adapter": ["gemini"], "step": [], "software": [],
           "os": ["windows", "darwin", "linux"], "app": {"min": "1.0.4", "below": "1.1.0"},
           "error_class": [], "any": ["resource_exhausted", "quota exceeded"],
           "all": [], "regex": "429.{0,40}quota"},
 "message": "Gemini's quota for this key is used up.",
 "hint": "Add billing to the key's project, or use Antigravity CLI.",
 "kind": "account",
 "action": {"type": "settings", "page": "chat", "label": "Open Agents & models"},
 "until": "2027-03-01"}
```

**Matching**
- All given fields must match; an empty list means any.
- `any` and `all` are lower-case substrings. `regex` is optional: at most 200 characters, compiled with `re.IGNORECASE`. The publisher lints it for nested quantifiers and backreferences, and the app refuses those as well.
- Input text is truncated to the last 4,000 characters, as at `form/compat.py:118`; a `regex` is tried on the last 1,000 only. The guard also refuses atomic groups, possessive repeats, and more than two wide repeats (`+`, `*`, `{n,}` or a bound above 100) in one pattern.
- The first match in pack order wins. `mode: "override"` runs before the built-in `explain`; `"fallback"` (the default) runs only when the built-in returns nothing.
- `message` and `hint` are plain text, at most 300 and 600 characters, shown with `Text.PlainText`. `{label}` is the only substitution (the adapter or software label) and is filled by the app.
- The result is `{"message", "hint", "kind", "remedy": id, "action": {...}}`, the same shape the QML already reads.

**Actions: one per remedy, from `form/live/actions.py`**

| `type` | Parameter | Runs |
|---|---|---|
| `settings` | `page` in the list at `Store.qml:2393` | `Store.openSettings(page)` |
| `install` | `id` in `installer.REGISTRY` | `Store.openSettings("software", "sw:" + id)`: opens the module's row on Modules, the person presses Install there (the button itself never starts an install) |
| `signin` | `adapter` id | the existing Sign in flow (`connect.open_signin`) |
| `retry` | none | the surface's own Retry (`Store.retryChat`, `lg.retry`) |
| `check_updates` | none | `openSettings("updates")` |
| `switch_agent` | none | `talk.tryAnother()` (`Talk.qml:711`) |
| `open_url` | `url` | `Bridge.openLink(url)` (`bridge.py:542`) |
| `copy` | `text`, at most 200 characters, shown first | `Bridge.copy(text)`; never executed |

- An unknown `type` means the remedy shows its text with no button, so old apps degrade cleanly.
- The button's label is the app's fixed one for the type (`actions.LABELS`); a pack's own `label` is used only for `settings` and `retry`, whose effect the words cannot misstate.
- On a shared host (github.com, huggingface.co, …) only the owners the app already links to are allowed (on huggingface.co the owner after `/datasets/`, `/spaces/` or `/models/`). A path with `%`, a backslash, or a `.` or `..` segment is refused.
- URL allow-list (https only, exact host or listed suffix, in `actions.py`): `github.com/kaizensx/`, `kaizensx.github.io`, plus every host already present in `installer.py` method URLs and homepages, collected at import from `REGISTRY`. This list also governs `recipes.open_url`.
- No action changes a setting, runs a command, sends data or installs without the person's own click.

**Where it shows (QML)**
- `Talk.qml:267`: carry `remedy` and `action` into the error item. `Talk.qml:714`: the `Note` keeps the text; add one `Btn` (`objectName: "errorRemedy"`) in the row at `:727-729`.
- `InstallLog.qml:80-96`: `fr.modelData.remedy` gives one line under `message` and one `Btn` (`installRemedy`) before Retry.
- `SetupPage.qml:146` (step message) and `:279-282` (update failed plate): the same line and button.
- `UpdateSheet.qml:55`: the `Note` text plus a button.
- `BenchCard.qml:57-58`: append `error.remedy.hint`, one button.
- `ConnectCard.qml:99`: the test-failed line already shows `hint`; add the button.
- New shared component `RemedyBtn.qml` (maps `action` to a `Store` call and logs the hit) so the six places stay identical. Every button acts or is not shown.
- Remedy text carries a small "updated guidance" tag (`Tag.qml`) so support can tell Live text from bundled text.

## 8. Publishing workflow

**Surface manifest (old-version safety).** `scripts/live/surface.py` runs at release (`release-draft.yml`) and emits `surfaces/<version>.json`: MCP tool names, design_guide topics, skills and files with SHA-256, adapter ids, software ids with method ids and hosts per platform, settings pages, action types, and the `pack_schema` supported. It is committed to the live repo.

**Scripts (main repo, `scripts/live/`)**
- `keygen.py`: makes the `live` or `root` key and prints only the public half (a copy of `scripts/telemetry/keygen.py`).
- `build.py --line 1.0`: assembles the pack from `lines/1.0/**`, runs all client validators (importing `form.live.verify`), and checks every surface in the line's range. It checks that tool names and topics referenced in guidance exist, that adapter and software ids exist, that URLs are on the allow-list, and that regexes are safe. Every remedy must ship a `tests` list of sample error texts that match and that must not match.
- `backport.py --from dev --paths form/guidance/<skill>`: copies files from a ref into a line and records `base_sha256`.
- `sign.py`: signs the index with the key from the environment and verifies with the public key before writing.
- `sign_root.py`: owner only, local, signs `recipes.json` into `recipes.signed.json`, which is committed.
- `try.py`: serves a built pack from `file://` and prints what each hook would return, for a given app version.

**Workflow (`.github/workflows/live-publish.yml` in the live repo; the main repo holds the scripts)**
1. PR to `lines/**`: build, validate, run `tests/test_live_*.py` against each tagged app version in range (checkout by tag, `FORM_LIVE_URL=file://…`), and post a diff summary.
2. Merge to `main`: job in Environment `live-publish` (owner approval required). It bumps the serial, uploads `pack-<sha>.json.gz` to release `live-<serial>` (never replaced), signs the index and commits `v1/index.json`.
3. Canary: `rollout: 10` for a T1 change, raised by a follow-up commit. T0 changes go to 100 directly.
4. Weekly cron: re-sign with a new `expires`.
5. Rollback: publish serial+1 pointing at the previous pack SHA and add the bad SHA to `revoked`. Releases are never deleted.

Publication appears under the owner's account only (`scripts/ci/as_owner.sh` pattern), with no bot issues.

**Test before publish (owner, local):** `scripts/live/try.py` plus the installed app run with `FORM_LIVE_URL=file:///…/index.json FORM_LIVE_PUBKEY=<test key>`. The override is honoured only for `file://`.

## 9. Versioning and old-app compatibility

- Reader rules, the same as `compat.py:21-24`: unknown fields are ignored; an unknown action type shows text only; an unknown section is ignored; a higher `schema` is read the same way; fields are only added. A non-additive change goes to `v2/index.json`, and `v1` stays published for as long as any v1 reader is supported.
- One pack line per app minor (`1.0`, `1.1`, …). A line is closed by freezing its last pack and continuing to re-sign the index, never by deleting it.
- Packs are append-only release assets. Only the index is rewritten, and it is fully recoverable from git history.
- Key rotation: a new key is added to `LIVE_PUBKEYS` one release before use. The index carries signatures from both keys while versions that know only the old key are supported.
- `base_sha256` keeps a guidance patch from landing on a build whose bundled file differs.

## 10. Telemetry hooks (opt-in)

- Local, always: `usage_log` line `{"k": "live", "name": "remedy_shown" | "remedy_action", "id": <remedy id>}`. A remedy id must match `telemetry.IDENT` (`telemetry.py:106`), so the published id uses underscores, not the hyphens of the example above.
- Shared only under existing consent for kind `problems`: a new optional field `remedies: {"<id>": {"shown": n, "acted": n, "retry_ok": n}}`, with at most `MAX_KEYS` ids.
- This needs `FIELDS` (`telemetry.py:85-91`), Worker validation (`services/telemetry/src/index.js`, add-only, optional as at `:46`), the dashboard, `docs/PRIVACY.md`, and the consent re-ask logic at `telemetry.py:168` to be checked.
- The fetch itself sends nothing and needs no consent, the same argument as `tuning.py:4-6`. It is covered by the anonymous count's notice text in `docs/PRIVACY.md`.

## 11. Phased plan

| Phase | Scope | Tests |
|---|---|---|
| 1. Core | `form/live/{__init__,keys,verify}.py`, cache, status route, CLI, daily hook, keygen. No content hooks. | `tests/test_live_verify.py`: good and bad signature, wrong `kind`, lower serial, expired, revoked, pack hash mismatch, oversize, absolute `url` refused, no key means off, offline keeps cache, test-key override refused for https. `tests/test_live_fetch.py` with a `file://` fixture. |
| 2. Remedies | `remedy.py`, `actions.py`, hooks at `chat.py:1246`, `:1589`, `connect.py:402`, `installer.py:1300`, `:2018`, `RemedyBtn.qml`, `Talk.qml`, `InstallLog.qml`, `SetupPage.qml`. | Matching table tests; override versus fallback order; unknown action gives no button; URL allow-list; regex guard and timing; headless UI journey with `FORM_INSTALL_FAKE_FAIL` and a fixture pack; the `every_action` journey covers the new button. |
| 3. Publisher | `scripts/live/*`, surface manifest in release, live repo, workflow, Environment, first real key. Publish an empty pack. | `tests/test_live_build.py`: build to verify round trip; validators reject each bad case; surface check fails on an unknown tool or topic; `scripts/ci/selftest.py` entry. |
| 4. Guidance and agent text (T1) | Overlay in `guidance.read_bytes`, `files`, `skills`; `bundled=True` for `gen_skills`; appends at `mcp_server.py:597` and `chat.py:211`; canary rollout. | `test_guidance_index.py` on bundled data; overlay consistency (design_guide text equals mcp_skills bytes and digest); `base_sha256` mismatch skipped; caps; `gen_skills --check` unaffected with a pack present; append never formatted (text with `{}` is safe). |
| 5. Recipes (T2) and data | `recipes.apply` in `methods_for`, root key, `sign_root.py`; material patch; pointers; studies, slicer and updater remedies. | Each operation accepted and each forbidden change refused (new method, `commands`, host change, bad identifier); root signature bound to serial and line; a recipes section without a root signature is ignored while the rest of the pack applies; material patch without a source is refused. |
| 6. Telemetry and docs | `remedies` field, Worker, dashboard, `docs/PRIVACY.md`, `docs/SETUP_AND_UPDATES.md`, `SECURITY.md` (key handling), site and README line. | `test_telemetry.py` field list; Worker tests; the privacy doc matches `FIELDS`. |

Phases 1–3 give the owner the stated win (remedies) with the smallest attack surface. Phase 4 should not ship before the Environment approval and canary are in place.

## 12. Risks

| Risk | Mitigation |
|---|---|
| `live` key stolen: an attacker can steer agents through guidance and prompt text | Environment approval for the key; append-only prompt and instructions; caps; expiry and serial; a revoke list; the per-section off switch; the root key protects everything that reaches a shell. Residual risk is real and is the reason T1 ships after T0. |
| Root key stolen | Recipes still cannot add commands or hosts; the worst case is a different package name from the same registry, shown to the person before it runs. Rotate through the second key slot. |
| GitHub account compromise | The `live` key is a secret of the `live-publish` Environment, and that Environment's approver is the owner's own account: whoever holds the account can approve a run (or change the workflow or the Environment) and so sign and publish any T0/T1 content, the same reach as a stolen `live` key (row above). They cannot sign T2 recipes: the root key is never on GitHub. What limits it: two-factor sign-in on the account (a hardware key recommended), the Environment's deployment rule limited to `main`, the workflow run log as a record, and the revoke list and serial for recovery. Without the account, someone who can only push to the repository can withhold or replay old signed content, bounded by serial and `expires`. |
| A bad publish breaks agents for everyone | Surface validation, per-version CI runs, 10% canary, a one-commit rollback, and re-verify on read so a revoke takes effect at the next fetch. |
| A remedy matches the wrong error | Required positive and negative samples per remedy; `fallback` by default; the "updated guidance" tag; hit counts. |
| Regex denial of service | Length cap, lint, structural refusal (no nested repeats, atomic groups or possessive repeats; at most two wide repeats), the regex tried on the last 1,000 characters. |
| Pure-Python Ed25519 cost | One verify per process per day, memoised; never at import (`compat.py:39` rule). |
| Privacy perception of a daily fetch | No id and no query; documented; off with the update check; goes to GitHub, not the stats Worker. |
| Drift between Live text and the next release | `backport.py` copies from `dev`; `base_sha256`; a release checklist item to fold the line's overrides into the bundled files and empty the line. |
| Long-lived engine keeps old text | Documented: guidance applies at the next agent run, remedies at the next error. |

## 13. Not verified

- The Python producer of the updater outcome read by `SetupPage.qml:38` and `UpdateSheet.qml:14` was not located.
- Whether `raw.githubusercontent.com` returns a usable ETag through `form/net.py` was not tested.
- `form/chat.py` has 14 `"t": "error"` emit sites; only `:1246` and `:1589` were read. The network and usage-limit sites should not take remedies, but each needs a look.
- `form/agents/api.py:648` and `custom.py:422` call sites inside the API adapter were not traced.
- Tests asserting the exact length or content of `INSTRUCTIONS` or `PROMPT` may exist and were not checked.
- `form/modules/lock.py` and `mirror.py` internals were read by signature only; the "pointers only" decision for checksums rests on the lock schema (`schema: 2`, `tag`, per-file `sha256`).
- The Worker's ingest validator for a new optional `remedies` field was not read line by line.
- No existing "watch/radar" folder exists at the repo root; those are `scripts/compat/{watch,radar,upstream}.py` and the `compat-watch.yml` and `upstream-radar.yml` workflows.