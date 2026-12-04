# Changelog

## Unreleased

- **Commands no longer wait behind repeated checks.** Opening Settings page after page asked for the same slow checks (modules, the setup plan, what Form Studio is set up for) again while the last ones still ran; they filled every worker, and a command pressed next, such as Report a problem or What’s new, did nothing for seconds. A check already on its way is now shared, and asked anew after anything is saved. Report a problem and What’s new are also answered by the app itself, so they open at once even when the engine is busy or stuck.
- **Settings: each thing in one place.** Ten pages instead of twelve: General, Agents, Modules, Printing (with printing on), Costs, Appearance, Backups, Updates & network, Privacy and About. The engine list on General, the agents under Modules, Other apps, Setup & Updates and Advanced are gone; every row moved to the page that holds its kind of thing (an app's path to its row on Modules, the printing fallbacks to Printing, the Claude Code command and how long an agent waits to Agents, the statistics address to Privacy, this computer and the settings file to About). Links and scripts that open an older page id still open the right page.
- **One row for anything with a state.** Modules, apps on this computer, slicers, mesh generators, agents, providers and connected apps all read the same way: where it stands as a tag (Installed, Not installed, Installing 40%, Did not install, Update available, Your copy, Switched off, Sign in needed, Needs a key, Ready), the one thing to do now, and the rest behind a chevron: Use in Form Studio, its path, which copy runs, Remove… (which says how much it frees), How to remove for a program you installed yourself.
- **What needs you, at the top.** Agents and Modules open with a status strip naming what needs attention, each with its button (Install, Sign in, Repair, Add to all); the number beside the page on the rail is the number of lines there, and the top bar's "Setup: N to check" counts the same.
- **Install an agent app where it is listed.** Install on an agent's row in Settings › Agents installs it there, with its log under the row; Sign in and Test sit on the same row.
- **Mesh generators take their key on their own row.** Meshy and Tripo ask for your key on their row in Settings › Modules › Mesh generators; TRELLIS.2 has Choose folder… for the copy you installed.
- **Remove everything Form Studio installed.** At the foot of Settings › Modules: it names each module, data set and program copy Form Studio downloaded with its size, and the apps it takes Form Studio's tools out of; your designs, settings and your own programs stay. Its progress shows in the log.
- **Search finds anything in Settings and goes to it.** Settings, modules, agents, groups and actions ("back up now", "proxy", "board"); a result names its page and group, and opening it scrolls to that row and lights it. Every hint that names a place in Settings opens it: a toast that says "… in Settings › Agents › Spending cap per message" has Open, and the palette's settings rows open the row itself.
- **Filters on Modules.** All, Installed, Updates and Needs attention, and a name filter.
- **Tests no longer read your apps' settings.** The interface journeys listed the MCP entries of the apps on the computer that ran them; they now use a folder of their own (FORM_APPS_HOME).

- **Form Studio Live: fixes for known errors without waiting for a release.** Once a day Form Studio downloads a small signed file from GitHub (no id, nothing about you). When an error you hit has a published explanation, it is shown where the error is, tagged *updated guidance*, with one button that opens the right place (Settings, Modules, Sign in, a page). Every file is checked against keys built into the app; anything that does not verify is ignored and the built-in guidance stays. Settings › Updates & network shows what is in use; `form live off` or `FORM_NO_LIVE=1` turns it off.
- **Live can correct guidance and data too.** Design guides for agents, short additions to their instructions (appended, never replacing), material properties with their source, and the minimum design-library version can be updated the same way. Install recipe changes need a second key kept offline and can never add a command or a site.
- **A texture on a large mesh answers in a minute, not never.** Texturing a 183,000-triangle phone stand sent nothing for 30 minutes and the agent's call was aborted: the self-intersection test compared hundreds of millions of triangle pairs. A new test (a grid over the triangles, then the exact check) does the same stand in about a minute and a keycap in under a second, and a texture too fine for the triangle limit is refused at once with the scale that fits.
- **No tool call is silent for long.** Every Form Studio tool now tells the agent what it is doing while it works (a progress note every 10 seconds when it has nothing else to say), so a long texture, export or check is never taken for a hung one. A texture on a mesh file can also run as a background task.
- **Textures no longer fold into themselves.** A hex texture on a keycap's dished top left one place where the surface crossed itself, so the audit said it could not be printed. Where a texture would cross itself it is now eased off just there until it does not, and the result says how many places.
- **A grip band textures only the band.** A texture limited to a region or with areas left smooth took or skipped whole faces of a cylinder, because the region was judged on the long triangles before they were split. It is now judged on the fine ones.
- **"Export mesh is closed" agrees with the texture audit.** Every textured export failed this check while the texture audit found the mesh closed: the check also counted the texture making the mesh slightly larger than the smooth CAD body. "Closed" now means the surface only, by the same definition in both places; a mesh of the wrong size is reported by "STL matches the CAD solid", which allows for the texture's depth.
- **Background refinement waits for the agent.** A refined revision could land between two of an agent's calls, so its next edit was refused with "The design moved on". Refinement now lands after the agent has finished with the design, and if the design does move on, the message says it was refinement, what it changed, and which revision to continue from.
- **Where a textured 3MF comes from, said correctly.** The texture tool said the 3MF carries the texture, but a design's exports have no 3MF. It now says the STL, OBJ and GLB carry it, a release adds a textured 3MF, and `out=` writes one at once.

- **Agent apps are never pre-ticked in setup.** Claude Code was ticked by default in the launcher's agent step, so a user who chose Gemini got Claude Code installed (and a failed sign-in). An agent app is now installed only when you tick it.
- **No "Try again" that installs everything.** After setup ran, the launcher's main button reran every item still missing, agents nobody chose included. It now opens Form Studio; what did not install has its own Retry and Skip, for those items only.
- **A failed sign-in shows Sign in again.** An agent whose last reply said it is not signed in read as "signed in" when its files held a key or an old sign-in, so Settings hid Sign in and the chat showed no Connect card. Until it answers again, it shows Sign in and Test, and the chat offers Connect an agent. Antigravity CLI has Sign in too.
- **Gemini's quota and AI Pro, said plainly.** A Gemini API key from AI Studio has its own small quota that a Google AI Pro plan does not add to; the error now says so and points to Antigravity CLI for a Google account.
- **How to remove an agent app.** Each installed agent in Settings › Agents has How to remove: it copies the command for the package manager it came from (npm, Homebrew, winget) or the steps for its own installer, or opens the publisher's guide. Form Studio never uninstalls another installer's program itself.

- **Setup installs only what you chose.** With the default cards, the launcher's last step offered about 4.9 GB of optional modules nobody picked, two of them under a non-commercial licence, under "This installs only what you chose". A card now installs only what it needs (Blender for renders, FreeCAD and OpenSCAD for exchange, one slicer for printing), its download size counts only that, and optional or non-commercial modules are added in Settings › Modules, where their licence is shown first.
- **`form setup --yes` and `form install recommended` install no agent app.** Claude Code was still taken as recommended outside the app. Which agent you use is now your choice everywhere, in the app and in a terminal.
- **Sign in on Windows opens a working terminal.** The sign-in window's input and output went nowhere, so it showed nothing and closed at once. It now runs the agent's sign-in in its own console, where you can read and answer it.
- **Cancel setup, then start it again.** After Cancel in the launcher, the only button left was "Open Form Studio" and the step read "Everything is ready". The launcher now offers Install again for what is still missing, and counts what was not installed.
- **A program left running by an installer no longer holds setup.** An install step waited for any background program its command started, and Cancel did nothing meanwhile. The step now ends when the command ends, and Cancel and the time limit also stop what it started.
- **Antigravity CLI in the launcher.** The agent step offered Gemini CLI but not Antigravity CLI, which personal Google accounts and Google AI Pro plans need. Both are offered, and the Gemini CLI row says which accounts it serves.
- **Uninstalling on Windows cleans up after itself.** Agent apps kept a Form Studio tool server pointing at the deleted program. The uninstaller now takes Form Studio's tools out of every agent app that starts it, asks whether to delete the downloaded modules, and says where your data folder is (`form setup --remove-all` does the same from a terminal).
- **Remove gives the real steps for agents installed by their own script.** For Claude Code and Antigravity CLI installed with the publisher's installer, Remove opened the install guide; it now copies the commands that delete the program (for PowerShell on Windows). Homebrew is suggested only on macOS for a program Homebrew installed.
- **An update check that failed is tried again soon.** When the first check after install could not reach GitHub (offline, a captive portal, a rate limit), the app took it as "no newer version" for a day. It now tries again after 15 minutes.
- **A software check cannot hang on a silent agent CLI.** On Windows, an npm agent CLI that did not answer `--version` could hold the launcher on "Checking…" despite the timeout. The check now stops it and goes on.
- **A dropped download says so and resumes.** A connection cut off in the middle of a module download showed the raw system error and Retry started from zero. It now says the download stopped part way, and Retry goes on from where it stopped. App updates read the same.
- **The update's signature check on Windows reads FORM.exe.** The check broke on a data folder path with an apostrophe and read the first program in the folder by name; it now checks FORM.exe, with the path passed safely.
- **Test connection reaches the agent.** Test sent no message to the agent CLI, so it failed for Claude Code, Codex and Gemini CLI even when they were signed in, and the one-button Connect never finished. The test message now reaches the agent the same way a chat message does.
- **Gemini CLI runs in Form Studio's folders.** Gemini CLI refused every run in a folder it had not been told to trust, with a message about a terminal flag. Form Studio now trusts the conversation's folder for each run.
- **A Gemini conversation recovers after a failed first message.** A first message that failed (a bad key, no network) left a session that Gemini CLI never saved, and every later message in that conversation failed with "Error resuming session". The conversation now goes on without it.
- **Not signed in, said plainly, with Sign in on the card.** Claude Code's "Not logged in · Please run /login" and Codex's raw 401 with an API address are now "not signed in" in plain words, and the error card has a Sign in button. The same holds when the agent reports it at the end of its run (Antigravity CLI), so Settings shows Sign in until it answers again.
- **Codex with only OPENAI_API_KEY is not signed in.** Codex was shown as signed in when OPENAI_API_KEY was set, but `codex exec` does not read it, so every message failed with a 401. Only CODEX_API_KEY or a Codex sign-in count now.
- **An invalid Gemini API key is named as such.** The error was a raw nested JSON block; it now says the key is not valid and where to replace it.
- **A failed model is not remembered as the last used.** With an API provider, a model that failed (wrong name, no access) became that provider's default for new conversations. Only a model that answered is remembered now.
- **A stand-in agent starts with its own model.** When the configured agent was not available and another one stood in, it was sent the configured agent's model and effort, so the first message failed. The stand-in now uses its own unless it offers the same.
- **Stop ends the whole agent run.** Stop, a stalled run and a test that timed out ended only the first process: on Windows the agent CLI under its npm shim kept running and spending. Form Studio now ends the run's whole process tree.
- **Remove from Codex and Claude Code works on Windows.** Settings › Apps › Remove ran `codex` or `claude` by bare name, which Windows does not resolve for npm's .cmd shims; it now runs the full path.
- **MCP config files as editors save them.** A config file with a byte order mark, in UTF-16, empty, or with comments (VS Code's mcp.json) read as "not valid JSON", and an entry reached by URL read as a missing file. They are read correctly now; a file with comments is never rewritten (Form Studio says to edit it by hand), and Remove stays available when an entry needs repair.
- **OLLAMA_HOST read the way Ollama reads it.** OLLAMA_HOST=0.0.0.0 or :11434 made a running Ollama look stopped; the default host and port are now filled in as Ollama does.
- **Sign-in hints point to Sign in.** Antigravity CLI's hints said to run `agy` in a terminal, and Gemini's named a Connect card that was not on screen; both now point to Sign in, on the error card or in Settings › Agents.
- **A mistyped parameter no longer saves a broken design.** create_project with a key the recipe does not have saved the design anyway, and it then failed to open or run; each retry left another one. The key is now refused before anything is written, the refusal lists the design's parameters, and designs saved that way open again.
- **Project files carry the design's code.** Release › Project file saved a .formproj without the code a design written as code is built from, and that file could not be imported anywhere. It now saves a .formstudio (project, conversations and code), which imports on any computer; older .formproj files still import, and an incomplete one says what is missing. No copy of the file is left in the projects folder.
- **Writing a new number into a feature is accepted.** A number lifted into a parameter kept the range the lift gave its first value, so writing a much larger number later was refused with a range the agent never set. The range now follows the new number.
- **"Unknown parameter" points to the right place.** The hint sent agents to describe_recipe, which refused every design written as code. The refusal now lists the design's own parameters and points to get_project, and describe_recipe also takes a project id or a src: id.
- **Designs written as features can become recipes.** design_as_recipe refused every FeatureDesign, the form the design guide teaches; it now derives a recipe from it.
- **Reference parts with non-Latin names are kept apart.** Cyrillic, CJK or accented file names were reduced to the same name, so a second import replaced the first. Names now keep their letters, and two different files that still come out the same get -2, -3.
- **Sizes written as "80 x 60 x 20 mm" count as a specification.** triage read such a sentence as an idea without sizes and proposed concepts; it now counts these sizes as design_brief does, and goes to the build.
- **A mistyped mesh path says the file is missing.** reconstruct with a path that does not exist answered "Unknown project."; it now says there is no file at that path.
- **A changed value is no longer marked measured.** A new value kept the "measured" provenance of the old one, and an unknown provenance source was ignored without a word. A new value without its provenance is now assumed, and an unknown source is refused with the valid ones.
- **A settings file with a mistake no longer stops Form Studio.** One syntax error, a byte order mark (saved by Notepad or PowerShell) or a folder in place of studio.toml stopped the app and every agent at start. Form Studio now starts on its defaults, leaves the file as it is, and says which line could not be read (at start, in setup_status and in form_overview).
- **Refusals name a call that works.** Hints that sent agents to terminal commands or to steps that cannot help now name the MCP call: estimate_cost on a model points to cost_compare, an unknown project names the id and points to search_projects, "same refusal" is said only for the same call with the same input, and optimize checks its objective before it starts.
- **Smaller input fixes.** triage reads quoted paths, file:// links and folders; a reference that does not exist says so; parts in a zip made on macOS keep their accented names; a STEP cut short is reported as cut short; an empty design name gets a name; remove_feature takes feature as well as feature_id; texts no longer promise a 3MF in a model's exports (a release has one).
- **A strength study that cannot run is changed, not added to.** "Set the material" opened an empty setup whose Save added a second study, and the row kept saying "Set the material". It now opens the setup on that study, with its faces, loads and material, and Save replaces it; each study in the row has Edit and Remove.
- **The strength setup asks for Young's modulus too.** The woods, PTFE and alloy steel 4140 have no sourced modulus (4140 no Poisson's ratio either, though it was reported as sourced), so their studies could never run. The setup now asks for each missing value with where it is from.
- **No Run that fails without the Strength module.** A defined study offered Run, which failed and left the row as "not run". It now says "cannot run yet" and its button installs the module; a material reason shows the material step first, with the install after it.
- **A strength run is shown as running, once, and can be stopped.** A run from the Bench still read "not run" with an active Run, and a second click started a second solver on the same study. The row now shows the run with Stop, and a second Run returns the run already going.
- **The results report is current after it runs.** It counted its own log in its key, so every run made it stale at once.
- **Bend order on a part with no bends says so.** It failed with an internal error; it now reads "No bends: nothing to order."
- **No Run button on rows with nothing to work on.** Tolerance stack-up, Lattice infill, Scan check, Texture, Inverse design and Topology offered Run with nothing defined, and the run changed nothing. They now say what they need in place; Inverse design and Topology open the strength setup.
- **A thermal stress result is not scaled with the loads.** The verdict offered the load-scale slider and "linear: exact" numbers for stress that comes from the temperature field.
- **Warp risk without a usable material says so.** With no material, or TPU and the carbon-filled filaments, it failed with tool arguments. It now says what is missing and its button opens the material.
- **The launcher installs what you add after a setup run.** After one run, going back and ticking another capability or agent app listed it on the last step, but the only button closed the launcher without installing it. The last step now offers Install again for anything the run did not cover.
- **The launcher never waits forever on "Checking…".** Opened because a required item was missing (or from the palette), it never read what is installed, so its button stayed on "Checking…". It now reads that when it opens, and offers Try again if the read fails.
- **Settings asks before dropping a change.** Esc, the X or a click beside Settings closed it and threw away changes that wait for Save, without a word. The save bar now asks Save and close or Discard and close; closing again discards and says so.
- **Hints name Settings pages that exist.** Several hints pointed to pages that are not there ("Settings › Chat", "Settings › Printer and slicer", "Settings › Set up", "Settings, Software"). They now name the real page and row, and one table of pages is shared by Settings and the palette.
- **Every Settings page can be found in the palette.** Searching for privacy, modules, backups, appearance, costs, other apps or advanced found nothing. Each page now has its "Settings: …" command.
- **Skip says where the tour comes back.** Skipping the first run pointed to "Help › Show Me Around", which was in the Window menu on macOS and nowhere on Windows and Linux. It is now in the Help menu on macOS and in the window menu elsewhere, and the hint says which.
- **The update sheet describes what its button does.** For the packaged app it said to download in the browser and replace the app, while the button downloads in the app. It now says that Restart to update in Settings › Updates & network puts the download in place.
- **No print tools on a 3D model.** The palette offered "Find a print orientation", "Simulate the print" and "Show the sliced layers" with printing off, where they showed nothing or advice that could not work. They now appear only for a design made for printing, as in the menu bar.
- **Keys wait while the first-run launcher is open.** Ctrl+K, Ctrl+N and the other shortcuts, and the window menu, changed the screen hidden under the launcher. Only Esc and Settings answer now.
- **Update now says why it waits.** While a module install ran, Update now did nothing and said nothing. It is held with a line saying an install is running, and runs once it ends.
- **Turning on a capability during an install says so.** From the palette or the first run, turning on 3D printing (or another capability) while an install ran saved it on and installed nothing. It now says an install is running and leaves it off; when it does start an install, it says where the log is.
- **Dictation on Linux.** The microphone button told Linux users to press Windows+H. It is shown only on macOS and Windows, where the system's dictation exists.
- **"Update checks are off" says where to turn them on.** The hint was a config key and an environment variable. It now points to Settings › Updates & network and opens it.
- **Commands that work in the downloaded app.** Troubleshooting, Support and the bug form told everyone to run `form setup --check`, and the MCP guides used `form-mcp`, which only a terminal install has. They now give the downloaded app's own commands (`FORM cli setup --check`, `FORM -m form.mcp_server`) with the full path on each system, and `FORM.exe cli ...` typed in a Windows terminal now prints there instead of nowhere.
- **Hints point to Settings pages that exist.** The spending-cap message said Settings › Chat, slicing hints said Settings › Printer, Settings › Printer and slicer or Settings, Software, and others said Settings › Agents. They now name the real page and row (for example Settings › Agents › Spending cap per message), built from the settings list so a renamed page cannot leave them behind.
- **Guides use the current mode names.** Getting started, Printing, Mesh to CAD and some messages still named Describe, Review, Prove, the Fit stage and a tool rail. They now say Design, Check, Make and Document, the Overview and the tool ribbon.
- **Antigravity CLI in the MCP reference.** It said a Google AI Pro plan works with Gemini CLI and that Antigravity CLI was not yet a chat agent. It now lists Antigravity CLI with its sign-in and says Gemini CLI needs a Google Cloud or Workspace account or an API key.
- **Gemini hints name a place that is always there.** They pointed to "Connect an agent", which Settings shows only while no agent works; they now point to Chat here: agent apps on this computer › Antigravity CLI.
- **FORM_CONFIG may name a folder.** A folder ended in a raw IsADirectoryError; it now means the `studio.toml` inside it.
- **Small corrections.** `form update --help` no longer says it never installs (`--install` does); the README no longer promises rollback for a copy installed with the Windows setup; "new in version 1.1", the "Latest preview" support row, the old Engines & software page name and a dated modules-index example are gone; two skills no longer write the design's `appearance` method as if it were a tool; the plugin manifest carries Form Studio's version and name.
- **Stop ends everything the agent started, on Windows.** Stopping a message, or quitting Form Studio, ended the agent but left its Form Studio tool server and CAD worker running in the conversation's folder, so the conversation could not be deleted until they finished. The agent now goes with everything it started.
- **A render that runs too long stops on time.** When Blender hit the render's time limit, only Blender itself was stopped; a launcher script or a program Blender started kept running, and the render waited for it well past the limit. Now everything Blender started is stopped at the limit.

## 1.0.3 (2026-12-03)

Setup never stops on a failure, the study library never leaves you stuck, and every agent gets the whole of Form Studio.

- **Strength studies run on printed plastics.** No filament had a Poisson's ratio in the materials library, so a strength study on a PLA, ABS or nylon part stopped with "No source gives Poisson's ratio". PLA, ABS, PC, nylon, PMMA, PEEK and copper now have one, each read from a named datasheet or reference with its link and the exact line. PETG and ASA have no such document yet: for them the study's setup asks for the value from your datasheet, and keeps it as given by you.
- **The strength card no longer offers a module you have.** With the Strength module installed, a study that could not run for another reason still showed "Install the Strength module". It now offers the install only when the module is missing; a missing material value opens the setup with "Set the material".
- **Codex works in every new conversation.** When Codex's own config names a model your account cannot use, Form Studio switched that one conversation to a model that works, and the next new conversation failed again. Now new conversations start on the model that works, until your Codex config names another one.
- **Agents without a system prompt get each message's instructions.** Codex, Antigravity CLI, Gemini CLI, Qwen Code, OpenCode and Copilot receive Form Studio's instructions with the first message of a conversation. What a later message adds (the design-language loop for "make it premium") reached only Claude Code and Cursor; it now reaches every agent.
- **Agents know which modules are installed.** `form_overview` lists the optional modules that are ready and the ones that are not (strength, Blender, FreeCAD, OpenSCAD, mesh-to-CAD, boards, study library and more), so an agent plans with what is there instead of finding out when a tool refuses. Hints that named old settings pages now say Settings › Modules and Settings › Agents & models.
- **A failed install never pauses setup.** When an item could not be installed, setup used to wait on "Waiting for you: install it, or Skip" until you acted. Now the item ends as not installed, everything else carries on, and setup finishes. Waiting is only for what needs you by design: a sign-in, or an app Form Studio cannot install on your computer.
- **Every failure says why, with Retry and Skip.** A card under the setup lists each item that did not install, with the reason, **Retry** (that item again, in the same place), **Skip** (go on without it; Settings › Modules can install it later), its download page or the command to run by hand, and **Retry all** when several failed. It replaces the toast that covered the launcher's own button. In a terminal, `form setup` prints the same.
- **Study-only sets finish when a source is gone.** One GitHub repository on the list was deleted by its author, and on Windows its failed download stopped the whole fetch. The fetch now skips a source that is gone or down, names it, and fetches and indexes the rest (study library 1.0.3). Form Studio takes the newest library release's fetch script, checked against its manifest, so the fix arrives without downloading the 1.2 GB library again.
- **No dead-end download page.** When the study library or the study-only sets could not be installed, setup asked you to download them from a page and install them by hand, which cannot be done. It now says what went wrong, with Retry; Form Studio works fully without them.
- **The Study-only sets row says what was skipped.** When a publisher could not be reached, Settings › Modules names that set, and fetching again tries it.

## 1.0.2 (2026-12-03)

Fixes for agents and updates on Windows, plus an easier way to connect agents.

**Windows, from 1.0.0 or 1.0.1: install this version with the installer, once.** The updater in 1.0.0 and 1.0.1 cannot put an update in place on Windows (Restart to update closes the app and nothing changes). Download `FormStudio-windows-x64-setup.exe` from this release and run it; your projects and settings stay where they are (`%USERPROFILE%\FORM`). From 1.0.2 on, updates install from inside the app. macOS and Linux update from inside the app as before.

- **The start window shows the logo, not a black box.** On Windows the small window that appears while Form Studio starts stayed black: its drawing code failed on its first line. It now draws the logo and "Starting Form Studio…" before the rest of the start begins.
- **The chat finds every agent you have installed.** Started from the Dock, Finder or the Start menu, Form Studio got a minimal PATH, so agents installed with Homebrew, npm, nvm, Volta, Bun or an install script showed as not installed although they worked in a terminal. Form Studio now looks where a new terminal looks (the login shell's PATH on macOS and Linux, the user and system PATH on Windows) and in the usual install folders, and the agents it starts get the same PATH.
- **Agents answer long messages on Windows.** Gemini CLI said "input too long" to a two-word message because Form Studio's instructions went on the command line, which Windows caps at 8191 characters for npm-installed agents; every agent CLI now gets the instructions and the message on stdin or in a file, and a command line that is still too long fails with a plain message.
- **Antigravity CLI in the chat.** Google's agent for your Google account (Google AI Pro and Ultra plans) is a chat agent: pick "Antigravity CLI (Google)" for a conversation, with the models `agy models` lists and their efforts. It gets Form Studio's tools for that conversation only (your Antigravity settings are not changed), shell commands and file writes are denied, an account or sign-in problem is said plainly with what to do, and a run that goes silent after its reply is stopped with a message instead of waiting forever.
- **Codex no longer loops on a model your account cannot use.** When Codex's own setting names such a model, the conversation now moves to another model Codex lists, instead of going back to the same setting and failing again.
- **Connect an agent where you are.** When no agent works, the chat shows a Connect card: it lists what is on this computer, recommends one, and one button installs it, opens its sign-in in a terminal window, checks again and sends a test message, every step in sight. Settings › Agents & models now explains the two ways to connect in plain words: chat here, or use Form Studio from your app.
- **Sign in and Test for every agent.** Gemini CLI, Codex, Claude Code, Qwen Code, OpenCode, Copilot and Cursor CLI get a Sign in button that opens a terminal window with the agent's own sign-in, and the row says honestly whether it is signed in. Test sends one short message and shows the reply or the real error.
- **Form Studio's tools in Google Antigravity, VS Code and Windsurf**, next to Cursor and Claude Desktop: each app found gets Add (or Add to all), which merges one entry into its config with a backup, keeps its other servers, repairs an entry pointing at a Form Studio that is gone, and says when to restart the app. Cursor and VS Code also get their install links.
- **The update notice updates in the app.** The update chip at the top, the command palette and About opened the release page in a browser. Their button now downloads the update in the app and opens Settings › Setup & Updates, where Restart to update installs it.
- **Updates on Windows are put in place.** In 1.0.0 and 1.0.1, Restart to update closed the app and nothing happened. The helper ran inside the app folder, so Windows refused to move that folder, and the helper gave up without a word. The helper now runs outside the app folder, waits for Form Studio and its helpers to close, and retries a busy folder. A copy from the installer is updated by running the new installer silently. Every step goes to a log. If an update cannot be put in place, the old version starts again and says why, with Retry and a link to the installer. To get 1.0.2 on Windows, download `FormStudio-windows-x64-setup.exe` once: the updater in 1.0.0 and 1.0.1 cannot put an update in place.

## 1.0.1 (2026-12-03)

Fixes for Windows: first start, setup and the study library, plus design and statistics fixes.

- **A Windows installer.** `FormStudio-windows-x64-setup.exe` installs Form Studio for your user, without admin rights, with a Start menu entry, an optional desktop shortcut and an uninstaller in Apps & features. Updating keeps your projects and settings. The zip stays for a portable copy: extract all first, because `FORM.exe` needs the `_internal` folder next to it.
- **Claude Code finds Form Studio on Windows.** Setup registered Form Studio's tools with the path in single quotes, which Windows keeps as part of the path, so Claude Code could not start them and setup reported it could not find them. Setup now quotes the path the Windows way and repairs a registration that has the quotes. The same applies to Codex.
- **No more console windows.** On Windows, every program Form Studio starts in the background (installers, checks, engines) now runs without opening a console window.
- **The study library installs on Windows.** Two files in the library pack had a ":" in their folder name, which Windows does not allow. The pack is fixed on GitHub (form-library 1.0.1), so this works in 1.0.0 too.
- **`claude` works in your own terminal.** The Claude Code installer for Windows does not add its folder to PATH. Setup now adds it to your user PATH once Claude Code is installed or found, and says to reopen a terminal that was already open. On macOS and Linux, and for Codex and Gemini CLI installed with npm, the setup row gives the one line to run when the folder is missing from your PATH.
- **No dead end when an agent cannot be set up.** When adding Form Studio's tools to Claude Code, Codex or another agent does not work, the row shows the exact command for this installation, ready to copy, and the guide that explains it.
- **The setup clock stops while it waits for you.** A step that needs you (a download page, a sign-in, a command) reads "Waiting for you", lets every other step finish first, and the elapsed time pauses until you act or press Skip.
- **Study library names are made safe on Windows.** Any file or folder name Windows does not accept is renamed when the library is unpacked, so a future pack cannot fail the same way.
- **A start you can see.** A window with the logo appears at once while Form Studio loads, and a second click brings the running app to the front instead of starting another copy. Windows shows Form Studio's own taskbar entry and icon.
- **A failed start says why.** Every start writes a short startup log (Windows: `%LOCALAPPDATA%\Form Studio\logs`), and a start that fails shows a system dialog with what failed and where the log is. `FORM.exe --diagnose` prints the versions, the graphics backends and the log's place in the terminal.
- **Safe graphics.** A window that does not draw on the GPU (an old driver, a virtual machine, Remote Desktop) is started again once with software drawing, and that is kept for the next start. `--safe-graphics` asks for it; `--gpu-graphics` tries the GPU again. The Windows download always carries the Microsoft C++ runtime it needs.
- **Fresher statistics, at the pace the maintainer sets.** How often each kind of statistics is sent (the anonymous count; design use, app use and problems for those who share) now follows a small signed schedule from the statistics service: hourly, daily or off per kind. By default the shared summaries go hourly (today so far, replaced each hour) instead of once a day. It only sets the pace of what you allowed: it never turns anything on and never adds a field, and off, in your settings or in the schedule, always wins. A schedule that cannot be read or does not verify leaves the defaults. See docs/PRIVACY.md, "How often".
- **Carbon looks like carbon.** A carbon or weave texture now shows as carbon twill under a clear coat in the view, the GLB, photos and game assets, and a wood texture as oak, unless the design gives those faces a look of its own. Exported GLB files carry the design's colours and finishes.
- **Concepts keep the material you asked for.** When a request names a material or texture ("a handle in carbon"), every concept shows that look; the full texture is added to the one you pick.
- **Picking a concept finishes the request.** A pick on the concept board now runs the agent again ("Picked B. Continue with the rest of the request"), so the texture, holes or sizes the concepts left out get done. It runs once per board and never opens a second board.
- **New conversations use Opus.** With no model chosen, Form Studio now asks Claude Code for the newest Opus your account offers instead of Claude Code's own default, which is Sonnet on some plans. A model you picked, Default included, is kept.
- **Words over the part stay readable.** The build cue, the step line and the plan beside the part now stand on a veiled pane, so they read over a light or a dark part in either theme.
- **No stray Dock icons on macOS.** FreeCAD checks use its command-line program, and Freerouting runs without its window or Dock icon.

## 1.0.0 (2026-12-02)

Form Studio is an open-source AI CAD studio for macOS, Windows and Linux. Describe a part or a product in words, a
sketch, a photo or a mesh; your agent writes it as parametric CAD, a real CAD kernel builds it, and Form Studio checks
every revision on the solid and keeps a record of how each number is known. Printing is there when you want it.

If you installed an earlier test build of Form Studio, download this release once by hand; it does not update from those builds.

### Design

- **Start from anything.** Words, a sketch with real dimensions, a photo with a card, coin or ruler for scale, a PDF drawing, a link, or a STEP, STL or 3MF part. A triage step says what it is and takes the right route.
- **Bring files from any program.** STL, OBJ, 3MF, PLY, OFF, AMF, glTF, Collada, X3D, VRML and VTK meshes; XYZ, PTS, LAS and E57 point clouds; STEP, IGES and BREP as exact CAD; DXF and SVG profiles; zip archives of any of them.
- **Concepts first.** A new idea comes back as several genuinely different concepts, each real CAD; the one you pick becomes the design and the others stay behind it as alternatives.
- **Parametric, editable CAD.** The design grows feature by feature while you watch. One feature makes one operation, every value is a named parameter, and a change rebuilds only what depends on it. Drag a face, type a dimension on the model, pick a fillet's edges again or edit the code beside the tree.
- **Design intelligence.** Sourced design rules, a critique with ranked fixes you can undo, intent edits ("taller", "lighter") that keep fits alone, and repairs for a failing fillet, boolean, loft or shell.

### Proof

- **The proof sheet.** A brief becomes a contract: each requirement with its tolerance and source, measured by the kernel on the solid and marked PASS, FAIL or UNPROVEN.
- **Every number says how it is known.** Computed, heuristic, modelled, simulated, measured or assumed. Only a person approves a release, and its files are frozen with SHA-256 hashes and a report of every check.

### Assemblies and mechanisms

- **Assemblies that move.** Joints form chains, mates are fits rather than collisions, and every joint is swept through its range for collisions. Drag a part along its joint; Assembled, Exploded and Print layout views, and assembly instructions as a PDF.
- **Gears, hinges, snaps and threads.** Built from a helper library and checked as fits, with parts from the makers' own drawings (steppers, rails, T-slot, boards, servos, fans) placed on a picked hole.

### Mesh to CAD

- **Meshes become editable designs.** A mesh, scan or sculpt is repaired, every repair listed, and rebuilt as clean CAD checked against it. Compare routes side by side, each with its deviation map; a moved mesh is aligned first.

### Engineering and making

- **Drawings.** Engineering drawings with ISO 286 fits, GD&T and STEP with PMI. A drawing sent as a picture or a PDF
  is read view by view, and a model laid over its drawing shows where lines and dimensions agree.
- **Native FreeCAD.** A design exports as native PartDesign, strict by default: a step with no native form is refused
  with the native construction to use. `inspect_fcstd` checks any `.FCStd` and names each fix.
- **CAM.** 3-axis CNC toolpaths run on a stock model, sheet metal with flat patterns, and cost per process.
- **Studies.** Strength with a stated error and a second solver, tolerance stack-ups through the mates, topology optimisation, lattices, textures, scan checks and mass properties.
- **Printing, when you want it.** Off until you turn it on. Your own slicer slices every revision with your printer's presets, the print plays back from the G-code, and every printer you have is compared side by side.

### Agents

- **Any agent, any model.** Agent apps, model APIs and local models, chosen on Home and per conversation.
- **MCP and the CLI.** 185 MCP tools and 28 design skills for any agent, and every action as a `form` command that prints JSON.
- **Live progress.** The live line names the tool that runs, the feature being built and the plan's step, with the steps that finished last and their times. A large design's exports and proofs run in the background.
- **Refusals that name the input.** A refused call says which field to change and the form it takes, and a full
  specification is built with staged advice instead of being refused.
- **Resume after network drops.** A dropped network is waited for and the request goes on from its last finished step on the same session. Retry continues from where it stopped instead of starting again.

### Privacy and licence

- **Private by default.** One anonymous daily count with an off switch. Usage statistics are opt-in, sent as a daily summary of counts and ranges, never designs, text, paths or names, kept 12 months in the EU and deleted on request.
- **You choose, on Home.** A calm card asks once whether to share statistics; "Yes, help improve Form Studio" and "No thanks" weigh the same, and it links to exactly what is sent.
- **Problem and crash reports (opt-in).** Where in Form Studio's own code a problem happened, never the message, your files or values; Settings › Privacy shows each record as it would be sent.
- **Report a problem** opens a GitHub issue with your version, system and latest problem signature filled in.
- **Community tuning.** A small signed pack of what shared statistics teach (time limits, routes, guide topics), used beside what your own computer learned. Fetching it sends nothing about you.
- **The privacy page.** Every field that can be sent is listed on the [privacy page](https://github.com/kaizensx/form-studio/blob/main/docs/PRIVACY.md).
- **AGPL-3.0-or-later with a design exception.** What you design and export is yours. Contributions are accepted under a one-time Contributor Licence Agreement.

### Details

#### Added

- **A check for any FreeCAD PartDesign file.** `inspect_fcstd` (and `form fcstd lint FILE`) opens a `.FCStd` in FreeCAD and says, in plain words with the native fix for each: how many Bodies carry geometry, whether the part is one valid solid backed by its Tip, every baked or non-PartDesign shape (Part::Feature, Part primitives, binders, a base feature, a Boolean of Bodies), features after the Tip, and any feature that changed nothing, such as a Pocket that cuts air. It reports face, edge and vertex counts, volume, area and the boxes, and with a list of dimensions it says where each one is held (a sketch, a feature, only the solid, only a spreadsheet cell) or the nearest values when the model lacks it.
- **Read drawings sent as pictures.** `read_document` looks closer: a region of the page enlarged up to six times (a
  PDF rendered again at that resolution). `drawing_views` finds the views, the title block and the notes on a sheet,
  names the views from their layout and returns a readable tile of each, with text and its confidence when the
  optional OCR module is installed. `drawing_to_cad` answers a picture with its views to read instead of refusing it.
- **Compare a model with its drawing.** `compare_drawing` lays a design or an .FCStd, STEP or BREP file over the
  drawing's views at one shared scale, shows where lines agree and where they do not, and judges the dimensions you
  typed against the model.

#### Changed

- **Newer programs.** The programs Form Studio installs are the newest versions that passed the compatibility
  watch on every system: Bambu Studio 02.09.02.62, OrcaSlicer 2.5.3, OpenSCAD 2026.11.30, Blender 5.3.0 and
  Freerouting 2.6.0 (module set `modules-1.1.2`; earlier sets stay on the mirror for the versions that pin them).
- **OpenSCAD's source matches its program.** The module set moves to `modules-1.1.2`: the same files as `modules-1.1.1`,
  with the OpenSCAD 2026.11.30 source archive of the commit its builds report (git `edbc49b3`) in place of an older
  commit's archive under the new name, and a correct Windows note. `modules-1.1.1` stays on the mirror; 1.1.2 replaces
  it for every Form Studio version.
- **FreeCAD export is strict by default.** `freecad_partdesign` and `form export fcstd` now write a file only when it is native PartDesign through and through. A step with no native form is refused with the feature, the reason and the native construction to use, and nothing is written or replaced. To get the earlier behaviour, where such steps go in as frozen solids, pass `strict=False` (MCP) or `--not-strict` (CLI). A design of several solids is refused before FreeCAD runs: make it one solid, export each part as its own design, or use `strict=False` for one Body per part. Reports list two more statuses, `refused` and `superseded`.

#### For agents

- **Refusals that name the input.** A tool no longer fails with a bare "Error executing tool": a sketch, a revolve's axis, an import or a missing parameter is refused with the field to change and the form it takes.
- **Sketches an agent can find.** `design_guide(topic="sketch")` gives the exact sketch schema with worked examples (a revolve's half section, a cut, holes); common spellings (`type`, `a`/`b`, `from`/`to`, `center`, `radius`) are read as the canonical form.
- **A full specification is built.** A request whose dimensions are given is built with staged advice instead of being refused for a brief and plan; the staged route stays for vague, styled and many-part designs.
- **Quieter results.** `create_design`, `update_design`, `add_feature` and `edit_design` answer with a short status (`verbose=True` for the whole project), and the core design guide is split into topics (sketch, hardware, assemblies, marks, robust, openscad).
- **What the short status leaves out.** In the short status of `create_design`, `update_design`, `add_feature` and `edit_design`, `parameters` is a count, and `release_gate` is condensed to the top-level `verdict` and `blocking`. Failed checks, the proof sheet, the STEP path and the next action stay. Pass `verbose=True`, or call `get_project`, for the full project with every parameter, the release gate, files and revisions.
- **Internal failures say so.** A tool that fails on a full or read-only disk, a timeout, memory or a worker that went away says it failed inside Form Studio and that the same input may work when called again, instead of asking for different input.
- **Clearer input errors.** A sketch on a picked face with an empty or malformed `sketch.plane.picks` gets the expected form, not `KeyError: 'at'`. The preflight accepts `from form import cam` (any subpackage). Words such as "3 in a row" or "M1" no longer count as dimensions that let a complex request skip the staged route; an inch value, a thread size with its pitch or a fastener word, and the usual mm, Ø, ° and "80 x 60" still do.

#### Fixed

- **A refused FreeCAD export no longer locks its file name.** A strict refusal keeps its script in `<name>_pending`; FreeCAD's run of it left a Python cache (`__pycache__`) there, which the next export to the same name took for a file of yours and refused for good. Form Studio now runs the script without writing a cache, and a cache that is there anyway is cleared with the rest.
- **A FreeCAD export script that fails says so.** The script Form Studio writes with a PartDesign export (`freecadcmd answer.py`) now exits with status 1 and lists the reasons on stderr when a step fails, the file or a state file is not written, or a written file does not open again with a valid solid that matches the design. FreeCAD's command line exits 0 after an error, so a failed rebuild used to look like a success. In FreeCAD's window the script raises an error instead of closing FreeCAD.
- **FreeCAD export checks every step at its own size.** A step's deviation is measured against the volume it changes, with a small floor, instead of the whole part's. A 2.4 mm pocket in a 200 mm plate used to pass when FreeCAD left it out or turned it into a boss; now it fails, and the right pocket passes.
- **A step that changes nothing is empty.** A feature that returns an equal solid goes in as an empty step, so strict no longer refuses it as frozen.
- **A refused export keeps the previous one.** The export is written in a `<name>_pending` folder and moved next to the file only when FreeCAD saved it and it matches the design. A refused or failed export leaves the previous file, its script and its steps folder as they were, and keeps the failing script in the pending folder.
  - The pending folder carries a marker; a `<name>_pending` folder of your own, without it, is never cleared or used.
  - Moving the new export in is all or nothing: a file that cannot be replaced (on Windows, one open in FreeCAD) puts everything back and says which file to close.
  - Two exports to the same file name never run at once; the second is refused until the first ends.
  - The kept script's own verdict counts: when it fails its check (a state file without a solid, an edit not applied), the export is an error and nothing is replaced.
  - Run as a macro in FreeCAD's window, the script checks a copy of the file it saved and never closes or changes a document someone else has open.
- **No false success.** An export where FreeCAD saved nothing, or saved a Body with no solid or another solid, is an error, with or without strict. A `states[].file` must be a plain `.FCStd` name next to the export. A project name with a line break no longer breaks the export script.
- **FreeCAD lint.** A dimension counts as an angle only when its name has the word (no longer "rectangle_width"). A whole number is compared with circle and pattern counts only when its kind or name says count, and a size word in the name wins ("holes_diameter" is a diameter). On large files the candidate limit is shared fairly between objects, keeping constraint and feature values first. `--dims @missing.json` is a clean JSON error.
- **Drawings.**
  - A 16-bit greyscale PNG or TIFF scan is read with its lines.
  - Photos are turned upright by their EXIF orientation, in the drawing reader and `read_document`.
  - Pages over 8000 px on a side or 40 megapixels are reduced before they are read, and the result says by what factor.
  - In `compare_drawing`, isometric views no longer pull the shared scale, and a view at another sheet scale is placed at its own and marked so.
  - Two pages of one PDF no longer share cached tiles.
- **Workspace memory without a race.** The window lets go of its 3D caches after a design closes only while Home is in front and no design is on its way, never under a design that is being opened.
- **A design on its way always arrives or gives up.** The window's note that a design is being opened now ends when the design lands without a change of screen (the design or the conversation already in front, opened again), when it fails to open, and after 20 seconds at the latest. It once stayed on, and the window then kept its 3D caches for the rest of the session.
- **Complete sources on the module mirror.** GitHub's archive of a commit or tag leaves git submodules out, so OpenSCAD's source (manifold, Clipper2, OpenCSG, mimalloc) and SuperSlicer's (ArcWelderLib, its profiles) were incomplete. The mirror now also carries `SOURCE-OpenSCAD-2026.11.30-edbc49b3-complete.tar.gz` and `SOURCE-SuperSlicer-2.5.59.13-complete.tar.gz` with every submodule, and the `modules-1.1.1` set gained the OpenSCAD source of the commit its programs were built from. A new module build makes the complete archive for any source with submodules, and a version bump names it.

#### Security

- **`inspect_fcstd` checks a file for code before FreeCAD opens it.** Opening a `.FCStd` in FreeCAD runs the Python that its scripted objects carry. A file with FeaturePython objects, Python proxies or a type from a module that is not FreeCAD's own is now refused before FreeCAD starts, and the refusal names the objects and modules. A file the check cannot read plainly (an XML namespace, more than one `Document.xml`) is refused too, and FreeCAD opens a copy made of exactly the bytes that were checked. The check reads what FreeCAD is known to run on open; it is not a sandbox, so pass `allow_python=True` (CLI `--allow-python`) only for a file you trust, and open files from unknown sources with care.
- **Size limits on FreeCAD files read for drawings.** Each zip member is read with a size cap. Only real shape files (`.brp`, `.brep`, `.bin`) are taken, so a `.list` name can no longer point the kernel at other files.
- **The benchmark keeps its key out of artifacts.**
  - Every file a run keeps is scrubbed of the API key's value and of anything shaped like an Anthropic key, in the harness and again in CI before upload.
  - A read-only file is made writable or replaced; one that can be neither rewritten nor deleted fails the scrub, and CI uploads a run's files only after a scrub that succeeded. A run that stops with an error still writes its `results.json`, the unfinished tasks listed to run again.
  - Credentials reach containers through the environment, never the docker command line. The docker client keeps its own `HOME` and proxy settings; a container proxy with a password in it is refused.
  - The egress proxy and its network are removed after every run.
  - The spending stop reads its inputs from the environment.
  - The uv image is pinned by digest, and Claude Code by version.
  - A spend-capped key used only for the bench is recommended (docs/BENCHMARKS.md).
- **The Discord server's tools fail safe.**
  - The redesign refuses to apply when its message count is not complete: a channel or post read only in part, or a thread listing that failed. Media channels and their posts are counted too.
  - Only kaizensx can apply a redesign. Its confirmation code lasts 24 hours, and a refusal never shows the code it expected.
  - #welcome, #rules and #mod-log are recognised by id (the invite's channel, the rules channel, the updates channel), so a renamed one is never deleted or made again.
  - A redesign that fails half way stops, writes what it did, and is resumed by planning again. The bot's Discord client retries lost connections and timeouts, and never sends a timed-out post twice.
  - Server snapshots kept as artifacts hold structure only: no message text, names, member ids, invites, AutoMod keywords or integration accounts, and nothing from channels hidden from @everyone.
  - The token scrub fails closed: a file it cannot rewrite is deleted, and nothing is uploaded unless the scrub succeeded.
  - `/issue open` opens at most five issues a run and three per member a day. An issue pings nobody and links no other repository's issues. It is marked before it is opened, so it is never opened twice, and one failed request no longer holds up the rest.
  - Text from GitHub that the bot relays carries no bare links or invites in excerpts. Masked links in discussions show where they go, issue titles cannot add links, and "CI failed on dev" is posted only for this repository's own branch.
  - Event posts are no longer dropped when several arrive at once. Setup and the redesign never run at the same time.
  - The bot rejects an empty token, gets its token before its new code, deploys with a pinned wrangler, and hands tokens only to the steps that use them.
  - The bot no longer pauses the server owner for spam. "Mark as solved" rewards a post once. New members past the first 1000 get their welcome note. A failed cron step no longer loses the XP and challenge state, and a member who left is not retried every run.
