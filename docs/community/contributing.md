# Contributing

Form Studio is open source under AGPL-3.0-or-later: the app, the engine, the docs and the website. What you design with it, and the files you export, are yours (the design exception in LICENSE-EXCEPTION.md). This guide shows where each kind of contribution goes, how to set up a development copy, and what a pull request needs.

## Ways to contribute

- **Measured results.** Printer, nozzle, filament, slicer preset and the measured numbers, in an issue or in #show-and-tell. Attach a `.formstudio` file (renamed to `.zip`).
- **Slicer and printer support.** `form/adapters/`. `form/adapters/__init__.py` defines the adapter interface. Forks of the slicer for most printers that kept its command line need only an entry in `form/adapters/orca_forks.py`.
- **Agent and provider support.** `form/agents/`. `form/agents/base.py` defines the agent interface; model APIs are entries in `form/agents/providers.py`.
- **The desktop app.** `form/app/qml/`, written in Qt Quick. Read `form/app/qml/CONTRIBUTING-UI.md` first.
- **Docs and the website.** `docs/` and `site/`.

Issues labelled [good first issue](https://github.com/kaizensx/form-studio/labels/good%20first%20issue) are small and self-contained. [help wanted](https://github.com/kaizensx/form-studio/labels/help%20wanted) marks larger pieces the maintainers would like a hand with.

## Branches

- `main`: the releases. Every commit on `main` is a released or releasable version; the website deploys from it.
- `dev`: integration and testing. Features and fixes land here first.
- `feat/*`, `fix/*`: your work. Branch from `dev`.

**Pull requests target `dev`.**

## Development setup

```bash
git clone https://github.com/kaizensx/form-studio && cd form-studio
git switch dev
uv venv --python 3.12 .venv
uv pip install --python .venv -e ".[all]"
.venv/bin/python -m form.app                          # the desktop app, from source
.venv/bin/python -m unittest discover -s tests        # the test suite
```

The tests run on the real CAD kernel. Slicing tests run when a supported slicer is installed and are skipped otherwise. The interface journeys (`tests/test_ui_journeys.py`) drive the real window with mouse and key events.

## Useful commands

```bash
.venv/bin/python -m form.app --shot out.png --project hallway-phone-dock --stage prove   # screenshot the app
.venv/bin/python -m form.app --uitest tests/journeys/start.py    # drive the real window with one journey
.venv/bin/python scripts/gen_mcp_docs.py     # regenerate docs/MCP.md after changing MCP tools
.venv/bin/python scripts/acceptance.py       # the end-to-end acceptance run
python site/build.py                         # the website's docs pages, from docs/*.md
```

## Engineering principles

- **One geometry authority.** Everything derives from the design's code. Outputs are never edited by hand.
- **Staleness is derived.** An artifact is current when a file exists under the hash of its inputs. If an input matters, it belongs in the key.
- **Evidence classes are not interchangeable.** A rule of thumb is `heuristic`. A formula with assumptions is `model` and states them. A slicer result is `simulated`. Only a measured print is `physical`.
- **Headless parity.** Every capability in the app is also a `form` command and an MCP tool.
- **No network calls** beyond the ones the user starts.
- **A person releases.** No code path lets an agent approve a release, start a print or upload a design.
- **Cross-platform.** macOS, Windows and Linux; UTF-8 everywhere; no POSIX-only code without a Windows path.

## Pull requests

1. Open or find an issue for anything larger than a small fix, so the approach can be agreed first.
2. Keep each pull request to one change. Include tests, and screenshots for interface changes.
3. Add a line to `CHANGELOG.md` under the next version.
4. CI runs the test suite on Linux and macOS, checks that `docs/MCP.md` is current and builds the website. A pull request that touches the engine's building blocks or the interface gets before and after pictures in a comment.

Contributions are released under AGPL-3.0-or-later and need the [Contributor Licence Agreement](https://github.com/kaizensx/form-studio/blob/main/CLA.md), signed once: on your first pull request a bot comment asks you to reply with the sign phrase. You keep the copyright in your work. By contributing you also agree to follow the [Code of Conduct](https://github.com/kaizensx/form-studio/blob/main/CODE_OF_CONDUCT.md).

## Working with a coding agent

[AGENTS.md](https://github.com/kaizensx/form-studio/blob/main/AGENTS.md) is the guide for any coding agent (Claude Code, Codex, Gemini CLI, Cursor) working on Form Studio's code or using it to design.

## How releases happen

There is one release line, from `main`, numbered `X.Y.Z`. There are no previews and no dev builds.

- **Release** (`v1.1.0`): every 2 to 4 weeks, when every workflow is green on the commit.
- **Patch** (`v1.0.1`): fixes only, for a bug in a release that hurts people.

Every release is posted in #releases and announced in #announcements. The details are in [RELEASING.md](https://github.com/kaizensx/form-studio/blob/main/docs/RELEASING.md).

## On this server

- Talk about the code, the docs or the website in #development, and about benchmark runs in #cad-bench.
- Issues, pull requests, discussions and failed runs on `main` and `dev` are posted in #github.
- **The Contributor role.** Add your GitHub login and your Discord user id to `CONTRIBUTORS` in `scripts/discord/server.py` in your pull request. The role is given when it merges.
- **Security issues** are reported privately, never in a channel: [open a security advisory](https://github.com/kaizensx/form-studio/security/advisories/new).
