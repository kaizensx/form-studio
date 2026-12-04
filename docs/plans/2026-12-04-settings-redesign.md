# Settings redesign proposal for Form Studio

I changed nothing in the repository. I ran the three journeys (all pass) plus a scratch journey, kept outside the repo, that scrolls every page.

Screenshots:
- Tour set, 16 files: `/private/tmp/claude-501/-Users-santos-Library-Application-Support-Claude-scratch-workspaces-3d53003f-f9c9-4674-91d8-a43ff5f0fa44-f2efd8bc-a335-477d-a397-303d5e469c33-scratch-2026-11-15-3a6ab9/713b2458-e89e-47d7-bf56-cb0316a4adec/scratchpad/settings-shots-dark/`
- Scrolled set, 38 dark files named `scroll-<page>-NN-dark.png`: `/private/tmp/claude-501/-Users-santos-Library-Application-Support-Claude-scratch-workspaces-3d53003f-f9c9-4674-91d8-a43ff5f0fa44-f2efd8bc-a335-477d-a397-303d5e469c33-scratch-2026-11-15-3a6ab9/713b2458-e89e-47d7-bf56-cb0316a4adec/scratchpad/shots-scroll/`
- Light set, 11 files: `/private/tmp/claude-501/-Users-santos-Library-Application-Support-Claude-scratch-workspaces-3d53003f-f9c9-4674-91d8-a43ff5f0fa44-f2efd8bc-a335-477d-a397-303d5e469c33-scratch-2026-11-15-3a6ab9/713b2458-e89e-47d7-bf56-cb0316a4adec/scratchpad/shots-light/`

QML paths below are relative to `form/app/qml/Form/` in the repo.

## Built for 1.1.0 (2026-12-04)

Direction A with B's status strip, as recommended below, is in the tree. Each step of §5:

| Step | State | Where |
|---|---|---|
| 1. Remove duplicates | done | no Engines on General, no agent rows on Modules; agent Install in place; every Use switch labelled; printing rows only with printing on |
| 2. Components | done | `Plate.qml`, `Line.qml`, `SettingsGroup.qml`, `StateRow.qml` (the one row grammar), `ModuleRow.qml`; one file per page (`Settings<Page>.qml`), `SettingsSheet.qml` the frame |
| 3. Modules page | done | sections, filter (All, Installed, Updates, Needs attention) and name filter, row detail, plan banner, health line, `StatusStrip.qml`, Remove everything at the foot; `state`, `reason`, `installed_by` from `form/installer.py` |
| 4. Agents page | done | one list with the chat switch first, Connected apps, What agents may do; `chat.cli` and `chat.ask_timeout_s` on Agents |
| 5. Updates & network; Advanced dissolved | done | plan and health on Modules, this computer on About, Advanced rows on Printing, Privacy and About; old page ids open the new page (`Store.openSettings`) |
| 6. Search | done | `SettingsPages.js` is the one table of pages, groups and actions; a result opens its row, lit |
| 7. Docs, copy and isolation | done | `docs/APP.md` Settings and its pictures, `IA.md`, every "Settings › …" string, `settings_tour.py`, journeys on `FORM_APPS_HOME` |

## 1. Audit

The owner is right, and the cause is structural. The same installable things appear in four places with four row layouts and about a dozen state words. Page heights below are at 1440x900, where one view is 778 px.

**Cross-cutting problems**

- **Four install surfaces.** General › Engines (`SettingsSheet.qml:396-475`), the Modules rows (`ModulesPanel.qml:98-144`), the cards under Modules (`SetupList.qml`), and Setup & Updates › What you need / Optional (`SetupPage.qml:148-206`).
- **Agents in three places.** The agent list on Agents & models (`SettingsSheet.qml:575-586`), the "Claude Code" and "Other agent apps" groups under Modules (`SettingsSheet.qml:646-647`, `scroll-software-02/03-dark.png`), and the Agents chip on Setup. "Form Studio tools in X" appears twice with different verbs: Add / Repair on the Agents page (`AppsCard.qml:41`), Install / Check / Not added under Modules.
- **Install and sign-in are split.** Install… on an agent row leaves the page for Modules (`SettingsSheet.qml:585`), while Sign in exists only on the Agents page (`AgentRow.qml:68-72`). Modules shows "Gemini sign-in" as its own row with an Install button, and several "Not needed" rows (`scroll-software-03-dark.png`).
- **One switch, three looks.** "In use / Off" plus a toggle on General (`SettingsSheet.qml:433-436`), an unlabelled toggle on Modules (`ModulesPanel.qml:124`, `settings-use-on-dark.png`), and a "Use in Form Studio · On" panel in the cards (`SetupList.qml:167-189`).
- **Remove has four meanings.**
  - Inline Remove on a module row, shown only when `removable` (`ModulesPanel.qml:120`).
  - "Remove…" hidden behind a chevron (`SetupList.qml:262`).
  - Remove on an API row deletes the key (`AgentRow.qml:67`).
  - A bare trash icon on an agent copies an uninstall command (`AgentRow.qml:76-81`); a bare trash icon on an app deletes its MCP entry (`AppsCard.qml:43`).
- **Turning a tile off removes nothing and offers no route to remove.** The tile says "Off hides it and uninstalls nothing" (`SettingsSheet.qml:389`).
- **State words are not one vocabulary.** Installed, In the app, Ready, ready, always on, Your own copy, your copy, In use, Off, Needs set-up, Not yet, Not found, Details, Check, Signed in, Not added, Not needed.
- **Nouns overlap.** Engines, Modules, Programs, Software (the internal id), Other apps, CAD and 3D apps, Agents and other apps. "Other apps" means CAD programs on its own page and MCP hosts on the Agents page ("Other apps: how to add by hand", `AppsCard.qml:49`).
- **The attention count has no target.** The top bar says "Setup: 2 to check" and the nav shows a 2 on Modules. The page never says which two; they are amber "Check" rows two screens down.
- **Search covers only `studio.toml` rows** (`SettingsSheet.qml:78-80`). It cannot find a module, an agent, Sign in, Remove or Licences.
- **Two save models on one page.** The Save bar and "Applies at once" coexist; `docs/APP.md:226` says changes apply at once.

**Page by page**

| Page (height) | What is on it | Problems |
|---|---|---|
| General (2093 px). `settings-general-top-dark.png`, `settings-general-engines-dark.png` | Set up for: 6 tiles. Engines: 14 rows plus 4 mesh generators. Designing: 2 refine rows, Reset, Forget. Your designs: project folder, supplier catalogue, Open folder. | Engines duplicates Modules; its own caption says "Modules has them all", and a row click jumps there (`:427`). Tile suffixes "ready" and "4.7 GB" are unexplained. "Parametric CAD" looks switchable but is always on. TRELLIS turned on reads "Needs set-up" with no action. Hunyuan "Not yet" is a dead toggle (`:468-470`). Generators need keys that live on another page. |
| Agents & models (1971 px). `settings-chat-dark.png`, `scroll-chat-01/02-dark.png` | Two-ways explainer; Connect card when no agent; Defaults (4 rows); agent apps; Use from your app; Model provider APIs; Your providers; Local models; What agents may do (4 rows). | The master switch "Chat with an agent in Form Studio" is the second-to-last row of the page. The explainer hardcodes product names (`:566`, `:568`, `AppsCard.qml:16`). "Use Form Studio from your app" is a heading twice. Provider APIs and Local models show a heading with nothing under it when empty. "Claude Code command" and "Wait for your answers" are on Advanced. |
| Modules (3951 px, 5 screens). `settings-software-dark.png`, `scroll-software-00..05-dark.png` | Check again; Modules (16 rows); Slicing (8); Your own copies; then "Agents and other apps": Project folder, Claude Code, sign-in rows, 8 agents, 5 tools rows, OpenSCAD/Blender/FreeCAD, MCP command. | Slicing shows while printing is off. Slicer rows show an amber dot, an unlabelled toggle and "Install tested" together. "Study-only sets · Ready" has no control at all in the picture. The lower half has checkboxes plus per-row Install. Every row repeats the word "module". |
| Printing | Not seen; printing is off in the test data. From code (`:666-702`): default printer, slicer rows, plate margins, "Slicers under Modules". | Its fallbacks (printer name, bed size, slice time limit) are on Advanced. |
| Costs (5958 px, 7.7 screens). `scroll-costs-00-dark.png` | Shop, currency, exchange rates, new shop, filter, every rate. | Coherent but very long: it is data, not settings. |
| Other apps (796 px). `settings-apps-dark.png` | Paths for Blender, OpenSCAD, FreeCAD, KiCad; "Open in CAD/viewer". | Each path is separated from its app's row and switch; the caption sends you to Modules (`:714`). KiCad is "Board module" elsewhere. "Open in slicer" is on Printing. |
| Appearance (912 px) | Appearance, Theme, Motion, Instruments, Sound. | Fine. |
| Backups (994 px) | Now, Schedule and folder, Git, Backups in the folder, Recently deleted. | Fine. "Now" is a vague title. |
| Setup & Updates (2084 px). `settings-updates-dark.png`, `scroll-updates-01/02-dark.png` | This computer; What you need; Health; Updates (app, modules, advisories, daily-check switch); Offline; Network. | Six topics on one page. "Update checks are off" sits three cards above the switch that turns them on. The page uses Check now twice, plus Check, Look again and Look up. "Modules…" and "Licence…" buttons bounce to Modules (`SetupPage.qml:169-171`, `:203`). A raw id "openscad" shows in module updates. |
| Privacy (975 px) | Daily count, usage statistics, Recent problems, community tuning, local log. | Captions run to five lines. The statistics service address is on Advanced. |
| Advanced (810 px). `settings-advanced-dark.png` | Statistics address, slice time limit, printer name, bed size, Claude Code command, wait for answers, the file path. | A drawer with no topic. The printer rows show with printing off: only `tab === "printer"` is filtered (`:79`). |
| About (2540 px) | Version, sponsor, licences. | "Projects folder" here, "Project folder" on General. |

**Stale documentation**
- The `docs/APP.md:236-247` table describes General as only "Set up for" and the project folder.
- It describes Setup & Updates as only updates, and omits KiCad from Other apps.
- The `Store.qml:2388` comment omits `about`.

**A test isolation leak**
The journey's Agents page showed real MCP registrations from this Mac ("Registered to another Form Studio installation: /Applications/Form Studio.app…", `scroll-chat-01-dark.png`). The journeys read the real home folder for app configs.

## 2. Recommended information architecture

Twelve pages become ten (nine with printing off). Each concept has one home.

| # | Page | Holds |
|---|---|---|
| 1 | General | Set up for (tiles only), Designing, Your designs |
| 2 | Agents | Chat on/off and defaults; every agent in one list; Connected apps (MCP); what agents may do |
| 3 | Modules | Everything installable that is not an agent: modules, mesh generators, apps on this computer, slicers. Also the setup plan and the health check |
| 4 | Printing (when on) | Printer, slicer, plates, and its fallbacks |
| 5 | Costs | Unchanged, with groups collapsed by default |
| 6 | Appearance | Unchanged |
| 7 | Backups | Unchanged; "Now" becomes "Last backup" |
| 8 | Updates & network | App update, module updates, advisories, offline bundles, proxy |
| 9 | Privacy | As now, plus the statistics address and Recent problems |
| 10 | About | Version, this computer, the settings file, sponsor, licences |

- **Nav order:** General, Agents, Modules, then Printing, Costs, then Appearance, Backups, Updates & network, Privacy, About.
- **Names:** "Engines", "Other apps", "Setup &" and "Advanced" leave the interface. "App" means a program on this computer; an MCP host is a "Connected app".
- **Search:** index modules, agents, group titles and actions as well as rows. A result opens its page and scrolls to the row; `st.reveal` already does this.
- **Old links:** keep the `Store.openSettings` ids as aliases: `chat`, `software`, `engines`, `apps` → Modules, `updates`, `advanced` → About.

**Old row → new place**

| Old | New |
|---|---|
| General › Set up for | General (unchanged; an off tile gains a "Manage" link) |
| General › Engines, 14 rows | Removed; Modules is the only list |
| General › Engines, mesh generators | Modules › Mesh generators; key entry stays on Agents |
| General › Designing, Your designs | General |
| Agents › two-ways card | Removed; one caption per section |
| Agents › Chat with an agent (switch) | Agents, first row |
| Agents › Defaults, agent apps, provider APIs, Your providers, Local models | Agents › one list with four sub-headings |
| Agents › Use Form Studio from your app | Agents › Connected apps |
| Advanced › Claude Code command | Agents › Claude Code row detail |
| Advanced › Wait for your answers | Agents › What agents may do |
| Modules › Modules, Your own copies | Modules ("own copy" becomes a choice in the row detail) |
| Modules › Slicing | Modules › Slicers, only when printing is on |
| Modules › agent, sign-in and "tools in X" rows | Removed; Agents owns them |
| Modules › OpenSCAD, Blender, FreeCAD | Modules › Apps on this computer |
| Modules › Project folder row, MCP command | General › Your designs; Agents › Connected apps |
| Other apps › paths | Modules › that app's row detail |
| Other apps › Open in CAD / viewer | General › Your designs |
| Setup › This computer | About |
| Setup › What you need, Optional | Modules › banner at the top |
| Setup › Health, Repair | Modules › header line |
| Setup › Updates, Offline, Network | Updates & network (the daily-check switch goes first) |
| Advanced › statistics address | Privacy |
| Advanced › slice limit, printer name, bed size | Printing |
| Advanced › The file | About |

## 3. Page design

Use what exists: `Btn`, `Pick`, `Field`, `Tag`, `Toggle`, `Seg`, `Note`, `SettingsRows`, and the `Plate` and `Line` components now private to `SetupPage.qml:76-95`.

**One row grammar for Modules and Agents**

Each row reads: status dot, name, one line of purpose, size in mono, a state `Tag`, one action, and a chevron for detail.

| State | Tag | The one action | In the detail |
|---|---|---|---|
| In the app | In the app | none | Licence |
| Not installed | Not installed | Install | What it adds, size |
| Installing | Installing 40% | Cancel | Log under the row |
| Failed | Did not install (`Theme.signal`) | Retry | Reason in one line, Show the log, How to do it by hand |
| Installed | Installed | none | Use in Form Studio switch with its effect line, location, version, Remove… |
| Update available | Update available (`Theme.amber`) | Update | Versions |
| Your copy found | Your copy | none | `Pick`: Form Studio's tested copy / My own copy; path |

Agent rows use the same grammar with four states:

| State | The one action |
|---|---|
| Not installed | Install, in place, with the log under the row |
| Sign in needed | Sign in (primary) |
| Ready | Test (quiet); Make default in the detail |
| Test failed | Test again, with the real error under the row |

API providers show "Add key" and, once set, "Remove key" in the detail.

**Verbs, one meaning each**
- **Install / Remove…** — files Form Studio put on disk. Remove confirms inline: "Removes 246 MB that Form Studio downloaded. Your designs are not affected."
- **Add / Disconnect** — Form Studio's entry in another app.
- **Add key / Remove key** — a provider key.
- **Sign in** — the agent's own sign-in.
- **Use in Form Studio** — the on/off switch, always labelled.
- For a program the person installed: "Installed by you. Form Studio does not remove it." with a "How to remove" button.
- An off tile on General reads "Hidden. Its modules stay installed (4.7 GB)." with a "Manage" link to Modules.

**Page furniture**
- **Modules header:** a `Seg` filter (All / Installed / Updates / Needs attention) and a `Field` filter.
- **Attention:** when the count is above zero, a `Note` names the rows and jumps to them. It uses the same number as the nav badge.
- **Empty states:** one quiet line under the heading, never a bare heading. Example: "No model server found on this computer. Start one, then Look again."
- **Saving:** unchanged. The Save bar stays for `studio.toml` rows, and switches in a row detail apply at once and say so.

## 4. Two directions

**A. Fewer pages with sections (the design above).**
- Keeps the rail, deep links, the journeys' structure and the "Settings › Modules" wording used about 48 times in the app's copy.
- Ships in steps.
- Cost: Modules stays the longest page, so it needs the filter.

**B. Task hubs.** Six entries: Set up, Agents, Making, Look & feel, Data & privacy, About. "Set up" is a status board (agent, capabilities, modules, updates) that opens sub-pages.
- Fewer entries and friendlier on day one.
- Cost: two-level navigation, rows one click deeper, a near-total rewrite, most breadcrumbs and journeys change, and it repeats the first-run screen.

**My pick: A**, borrowing B's status strip at the top of Modules and Agents. It removes every duplicate the users reported without changing how people already navigate.

## 5. Implementation plan

Each step ships on its own.

1. **Remove duplicates, no page changes.**
   - Delete the Engines group from General.
   - Hide the agent, sign-in and tools groups from the Modules cards (`SoftwarePanel.qml`).
   - Make agent Install work in place (`SettingsSheet.qml:585`, `AgentRow.qml:59`).
   - Label every Use switch.
   - Hide printing rows and Slicing when printing is off (`SettingsSheet.qml:79`, `ModulesPanel.qml:23`).
   - Journeys: `settings_tour.py` (engine and generator assertions), `settings_install.py`, `software_engines.py`, `agents.py`.
2. **Components.**
   - Extract `Plate.qml`, `Line.qml` and `SettingsGroup.qml`.
   - Add `ModuleRow.qml` to replace the three row layouts.
   - Split the 965-line `SettingsSheet.qml` into one file per page.
3. **Modules page.**
   - Add sections, the filter, the row detail (Use, path, tested/own, Remove), the plan banner and the health line.
   - Python: add a normalised `state`, `reason` and `installed_by` to the install rows (`form/installer.py:1008`).
   - Move the `apps` rows to tab `software` in `form/config_edit.py:172-206`.
4. **Agents page.**
   - One list, with the chat switch first.
   - Move `chat.cli` and `chat.ask_timeout_s` to tab `chat` (`config_edit.py:163-165`).
   - Rename the MCP section to Connected apps.
   - Journeys: `agents.py`, `providers.py`.
5. **Updates & network; dissolve Advanced.**
   - Split `SetupPage.qml` so the plan and health go to Modules and the machine goes to About.
   - Move the remaining Advanced rows to Printing, Privacy and About.
   - Add the `openSettings` aliases (`Store.qml:2390`).
   - Journeys: `setup_plan.py`, `privacy.py`, `no_printer.py`, `settings_live.py`.
6. **Search.**
   - Build a `Store` index over rows, modules, agents and groups.
   - `Palette.qml:274` already opens by tab.
7. **Docs, copy and isolation.**
   - Rewrite the `docs/APP.md` Settings section and its three images, and `docs/design/directions/i/IA.md:103` and `:349`.
   - Replace the "Settings › General › Engines" and "Settings › Setup & Updates › Network" strings in QML and Python.
   - Update `settings_tour.py` `PAGES`.
   - Keep the usage event names `settings_<tab>` add-only (`SettingsSheet.qml:71`).
   - Point the journeys' app-config lookups at the temp folder to close the leak.

## What I could not see

- The Printing page (printing is off in the test data).
- A real failed install and a real sign-in-needed agent; the journeys use a fake agent, so those states are from code only.
- Whether the "Install selected / Set up automatically" row renders on Modules. The code says yes (`SoftwarePanel.qml:44-54`); I did not open that picture.
- `settings-search-dark.png`, and the later screens of Costs, About, Privacy, Backups and Appearance.
- The light appearance beyond the top of General and Modules.
- Windows and Linux.
- The insides of `CapCards.qml`, `CostRates`, `LicencesView`, `ThemeLook`, `FeelSettings` and `ProviderEditor`.
- Whether "What timing taught it · Forget" on General and "Local log · Clear" on Privacy act on the same data; they look like one concept on two pages.