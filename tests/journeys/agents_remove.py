"""Settings › Agents, removing and installing agent apps, the way a Windows user met it (2026-12-05): "How to remo…"
was cut off, said what it did only in a tooltip, and its press copied nothing; the install log could not be selected
or copied.

Rows here are given to the page (Store.studio.chat) the way GET /chat gives them on a Windows computer: Claude Code
installed by Anthropic's installer (two PowerShell lines to remove it), Gemini CLI from npm, and a Qwen Code launcher an
uninstall left behind (Not installed, with the command that deletes the file). Nothing is installed or removed; the
person's clipboard is put back as it was when the journey ends.

Checks: every button on the Agents page shows its whole label (none cut); How to remove folds out under the row with
the exact command, the text can be selected with the mouse, Copy puts exactly that text on the clipboard and says
"Copied" on its own face; the leftover row reads Not installed and offers its delete command; the install log is one
selectable text, and Copy log puts every line on the clipboard."""

import json

DATA = "fresh"

CLAUDE = ['Remove-Item -Force "C:\\Users\\ada\\.local\\bin\\claude.exe"',
          'Remove-Item -Recurse -Force "C:\\Users\\ada\\.local\\share\\claude"']
LEFT = "C:\\Users\\ada\\AppData\\Local\\qwen-code\\bin\\qwen.cmd"


def _of(ui, name, sid):
    for it in ui.find_all(name=name, shown=False):
        if it.property("sid") == sid:
            return it
    return None


def _shown(ui, name, sid):
    it = _of(ui, name, sid)
    return it if it is not None and it.isVisible() and it.width() > 0 else None


def _labels_whole(ui, root, where):
    """Every button under `root` shows its whole label: the words fit inside the button (Btn.labelFits), and the
    button itself is not cut by the edge of what holds it."""
    cut = []
    for it in ui._walk(root):
        if not ui._shown(it) or it.property("labelFits") is None or not it.property("text"):
            continue
        if not it.property("labelFits"):
            cut.append(it.property("text"))
    ui.check(not cut, f"{where}: no button label is cut: {cut}")


def _agents(ui):
    why = "it starts cli.js, which is no longer there"
    win = [
        {"id": "claude", "label": "Claude Code", "kind": "cli", "available": True, "cli": "C:\\Users\\ada\\.local\\bin\\claude.exe",
         "signin": {"signed_in": True, "how": "Signed in"}, "models": [{"id": "default", "label": "Default"}], "verified": "tested",
         "uninstall": {"commands": CLAUDE, "shell": "PowerShell", "url": "https://code.claude.com/docs/en/setup"}},
        {"id": "gemini", "label": "Gemini CLI", "kind": "cli", "available": True,
         "cli": "C:\\Users\\ada\\AppData\\Roaming\\npm\\gemini.cmd",
         "signin": {"signed_in": True, "how": "Signed in with Google"}, "models": [{"id": "default", "label": "Default"}],
         "verified": "tested", "uninstall": {"commands": ["npm uninstall -g @google/gemini-cli"], "shell": "PowerShell"}},
        {"id": "qwen", "label": "Qwen Code", "kind": "cli", "available": False, "cli": None, "models": [], "verified": "",
         "why": f"Not installed: {LEFT} is left over from an uninstall ({why}). Delete it, or install again.",
         "leftover": {"path": LEFT, "why": why},
         "uninstall": {"commands": [f'Remove-Item -Force "{LEFT}"'], "shell": "PowerShell"}}]
    ui.run_js("""(function(){
      var keep = ((Store.studio && Store.studio.chat && Store.studio.chat.agents) || []).filter(function (a) { return a.kind === 'api' });
      Store.studio = Object.assign({}, Store.studio, { chat: Object.assign({}, Store.studio.chat, { agents: %s.concat(keep) }) }) })()"""
              % json.dumps(win))


def run(ui):
    before = ui.js("Bridge.clipboardText()")
    try:
        _run(ui)
    finally:
        ui.js("Bridge.copy(%s)" % json.dumps(before or ""))


def _run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    ui.run_js("Store.openSettings('chat')")
    ui.wait_until(lambda: ui.find(name="agentRow") is not None, 20, "Settings › Agents")
    # opening the page looks again at what is installed (GET /chat?refresh=1): wait for that look to land first
    ui.wait_until(lambda: not ui.js("Store.agentsChecking"), 60, "the page's own look at the agents")
    _agents(ui)
    ui.settle(300)
    row = ui.wait_until(lambda: next((r for r in ui.find_all(name="agentRow") if (r.property("a") or {}).get("id") == "claude"), None),
                        10, "Claude Code's row")

    # ── How to remove: folds out under the row, never only a tooltip ──
    ui.scroll_to(_of(ui, "agentMore", "claude"))
    ui.click(_of(ui, "agentMore", "claude"))
    btn = ui.wait_until(lambda: _shown(ui, "agentRemove", "claude"), 5, "How to remove on Claude Code's row")
    ui.eq(btn.property("text"), "How to remove", "the button says what it is")
    _labels_whole(ui, row, "Claude Code's row, open")
    ui.check(_of(ui, "agentRemoveHow", "claude") is None or not _of(ui, "agentRemoveHow", "claude").isVisible(),
             "the removal box is folded until it is asked for")
    ui.click(btn)
    box = ui.wait_until(lambda: _shown(ui, "agentRemoveHow", "claude"), 5, "the removal box under the row")
    ui.check(ui.sees("run these lines in PowerShell", box), "it says where to run the commands")
    text = next(t for t in ui.find_all(name="commandText", within=box) if t.isVisible())
    ui.eq(text.property("text"), "\n".join(CLAUDE), "the exact commands, a line each")
    ui.scroll_to(text)
    ui.settle(200)
    # the command is text: a drag across it selects it
    ui.drag(text, (max(40, text.width() * 0.6), 0), fx=0.02, fy=0.3)
    sel = text.property("selectedText") or ""
    ui.check(len(sel) > 5 and sel in "\n".join(CLAUDE), f"the command can be selected with the mouse ({sel!r})")
    copy = next(b for b in ui.find_all(name="commandCopy", within=box) if b.isVisible())
    ui.click(copy)
    ui.wait_until(lambda: ui.js("Bridge.clipboardText()") == "\n".join(CLAUDE), 5, "the commands on the clipboard")
    ui.eq(copy.property("text"), "Copied", "Copy says so on its own face")
    _labels_whole(ui, box, "the removal box")
    ui.shot("agents-remove-claude")
    ui.click(next(b for b in ui.find_all(name="removeHowClose", within=box) if b.isVisible()))
    ui.wait_until(lambda: not _shown(ui, "agentRemoveHow", "claude"), 5, "the box to fold away")

    # ── npm's Gemini CLI: one line ──
    ui.click(_of(ui, "agentMore", "gemini"))
    ui.click(ui.wait_until(lambda: _shown(ui, "agentRemove", "gemini"), 5, "How to remove on Gemini CLI's row"))
    gbox = ui.wait_until(lambda: _shown(ui, "agentRemoveHow", "gemini"), 5, "Gemini CLI's removal box")
    ui.click(next(b for b in ui.find_all(name="commandCopy", within=gbox) if b.isVisible()))
    ui.wait_until(lambda: ui.js("Bridge.clipboardText()") == "npm uninstall -g @google/gemini-cli", 5, "npm's command copied")

    # ── a launcher an uninstall left behind: Not installed, and the file named with its delete command ──
    st = _of(ui, "rowState", "qwen")
    ui.eq(st.property("text"), "Not installed", "a leftover launcher is not an install")
    ui.check(ui.sees("left over from an uninstall"), "the row says what was found")
    ui.click(_of(ui, "agentMore", "qwen"))
    lb = ui.wait_until(lambda: _shown(ui, "agentRemove", "qwen"), 5, "the leftover's delete button")
    ui.eq(lb.property("text"), "How to delete what is left", "it says what it is for")
    ui.click(lb)
    qbox = ui.wait_until(lambda: _shown(ui, "agentRemoveHow", "qwen"), 5, "the leftover's box")
    ui.check(ui.sees("was left behind", qbox), "the box says the file was left behind")
    ui.click(next(b for b in ui.find_all(name="commandCopy", within=qbox) if b.isVisible()))
    ui.wait_until(lambda: ui.js("Bridge.clipboardText()") == f'Remove-Item -Force "{LEFT}"', 5, "the delete command copied")
    _labels_whole(ui, ui.item("settingsScroll"), "the whole Agents page")

    # ── the install log: one selectable text, Copy log takes every line ──
    lines = [{"kind": "cmd", "text": 'powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://antigravity.google/cli/install.ps1 | iex"'},
             {"kind": "out", "text": "Downloading agy 1.5.23 for windows_amd64"},
             {"kind": "err", "text": "Fatal: Failed to download release manifest. Network or DNS issue?"}]
    ui.run_js("Store.installLog = %s; Store.installFrom = 'gemini'; Store.installLogOpen = true; "
              "Store.installJob = { id: 'j1', kind: 'install', state: 'failed', seconds: 3, "
              "steps: [{ id: 'gemini', state: 'failed', message: 'exited with 1' }] }" % json.dumps(lines))
    log = ui.wait_until(lambda: next((t for t in ui.find_all(name="installLogText") if t.isVisible()), None), 5, "the log's text")
    ui.scroll_to(log)
    ui.settle(200)
    ui.drag(log, (log.width() * 0.5, 30), fx=0.02, fy=0.05)
    sel = log.property("selectedText") or ""
    ui.check(len(sel) > 5, f"the log can be selected with the mouse ({sel!r})")
    cl = next(b for b in ui.find_all(name="installLogCopy") if b.isVisible())
    ui.click(cl)
    want = "\n".join(("$ " if ln["kind"] == "cmd" else "") + ln["text"] for ln in lines)
    ui.wait_until(lambda: ui.js("Bridge.clipboardText()") == want, 5, "every line of the log on the clipboard")
    ui.eq(cl.property("text"), "Copied", "Copy log says so on its own face")
    ui.shot("agents-install-log")
    ui.run_js("Store.installJob = null; Store.installFrom = ''; Store.installLog = []")
    ui.no_warnings()
