# Community guides

The guides of the Form Studio Discord server, kept here so they are reviewed like the rest of the documentation. Each file is posted as plain message text in the server's guides forum by `scripts/discord/setup_server.py`, and edited in place when the file changes.

| Guide | For |
|---|---|
| [Getting started](getting-started.md) | Installing on macOS, Windows and Linux, the first start and a first design |
| [Agents and MCP](agents-and-mcp.md) | Claude Code, Codex and any other MCP agent, model APIs and local models |
| [Mesh to editable CAD](mesh-to-cad.md) | Turning STL, OBJ and 3MF files into CAD you can change |
| [Game assets](game-assets.md) | LODs, UVs, baked maps and collision for Unreal, Unity, Godot and glTF |
| [Optional modules and programs](optional-engines.md) | Mesh-to-CAD, learned reconstruction, collision and example library modules, Blender, FreeCAD, OpenSCAD and slicers |
| [3D printing (optional)](printing.md) | Slicers, printers, fit and print simulation |
| [Troubleshooting and reporting bugs](troubleshooting.md) | Fixing common problems, asking for help and writing a bug report |
| [Contributing](contributing.md) | Where contributions go, the development setup and pull requests |

Writing rules, so a guide reads the same on GitHub and in Discord: headings (`#`, `##`, `###`), lists, bold, code blocks and links with full addresses. No tables, pictures or HTML inside a guide. A channel is written as `#help`; the server setup turns it into a link to the channel.

## The server and its bot

The server is code: `scripts/discord/server.py` holds the categories, channels, forums and their tags, roles, onboarding, the welcome screen, AutoMod and every post; **Actions › Discord › setup** makes the server match it.

| Category | Channels |
|---|---|
| START HERE | #welcome, #rules, #guides (these guides) |
| NEWS | #announcements, #releases, #stats (stars, downloads and members, kept current) |
| COMMUNITY | #general, #show-and-tell (forum), #weekly-challenge (forum), #off-topic, Lounge (voice) |
| SUPPORT | #help (forum with tags and a solved state), #bug-reports (forum, linked to GitHub issues), #feature-requests (forum) |
| BUILD | #agents-and-models, #mesh-to-cad, #game-assets, #printing |
| DEVELOPMENT | #development, #cad-bench (benchmark runs), #github (issues, merged pull requests, discussions, failed runs) |

The bot is a Cloudflare Worker (`scripts/discord/worker/`). Its commands:

| Command | What it does |
|---|---|
| `/docs <words>` | Searches the headings of the documentation and these guides |
| `/faq`, `/guide` | The questions people ask first; a guide's post |
| `/tool <name>`, `/recipe <name>` | One agent tool from docs/MCP.md; a building block and its parameters |
| `/release`, `/status`, `/download` | The latest release and its notes; the builds and tests on GitHub; the downloads |
| `/issue search`, `/issue open` | Finds a GitHub issue; copies a help or bug post to a GitHub issue after its author agrees (three a day per member; the issue pings nobody) |
| `/solved`, `/bug` | Marks a help post solved; how to report a bug |
| `/showcase post`, `/showcase spotlight` | Posts a design; the most liked posts of the week (maintainers can announce one) |
| `/challenge`, `/rank`, `/leaderboard`, `/thanks`, `/poll`, `/roles`, `/sponsor` | The weekly challenge, levels, thanks, polls, roles and GitHub Sponsors |

Every ten minutes the bot answers new #help posts with the guides and pages that match, pauses anyone who posts the same message in three channels at once (and tells the moderators; it deletes nothing), and sends a new member one short welcome note. GitHub's side (`scripts/discord/feed.py`, job *feed*) refreshes the release, the builds, the issues and #stats every half hour with the workflow's own token, and opens the issues members agreed to, at most five a run. Releases go to #releases and #announcements, benchmark runs to #cad-bench, the rest of GitHub to #github.

Ideas came from the communities of open-source tools (Blender, Godot, FreeCAD, Python's help forum) and well-known community bots; the code is our own.

Join the server: https://discord.gg/b6ZgyndkmS
