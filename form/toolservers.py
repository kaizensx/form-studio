"""Form Studio's tool servers that agents started from the app folder, told apart from the app (Windows).

The packaged app is one program: FORM.exe is the window the person opens, and also the MCP server every agent app
starts for Form Studio's tools (`FORM.exe -m form.mcp_server`, form/setup.py mcp_args). Antigravity, Claude Code,
Gemini CLI, Cursor or VS Code may keep such servers running while Form Studio itself is closed. On Windows a running
program holds the files of its folder, so an installer or an update then found "Form Studio is open" although no
window was.

The marker is the command line: a tool server always carries `form.mcp_server`; the app never does. find() lists the
tool servers that run from one app folder and which program started each; stop() ends them. That is safe: a tool
server holds nothing of its own (designs are saved as each tool call ends), and the agent starts a new one the next
time it needs Form Studio (some agents only when their session is restarted, which their own tool list says).

The installer (packaging/windows/form-studio.iss, PrepareToInstall) does the same in Pascal before it checks for files
in use; the update helper (form/appupdate.py) does it before it replaces the folder.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

MARK = "form.mcp_server"
EXE = "form.exe"

# the programs that start Form Studio's tool server, by their process name, in the words the person knows them by
PROGRAMS = {
    "agy.exe": "Antigravity CLI", "antigravity.exe": "Antigravity", "language_server_windows_x64.exe": "Antigravity",
    "claude.exe": "Claude", "gemini.exe": "Gemini CLI", "codex.exe": "Codex", "cursor.exe": "Cursor",
    "cursor-agent.exe": "Cursor's CLI", "code.exe": "VS Code", "code - insiders.exe": "VS Code Insiders",
    "windsurf.exe": "Windsurf", "zed.exe": "Zed", "opencode.exe": "OpenCode", "qwen.exe": "Qwen Code",
    "copilot.exe": "GitHub Copilot CLI", "lms.exe": "LM Studio", "lm studio.exe": "LM Studio",
    "node.exe": "an agent that runs on Node.js (Gemini CLI, Codex, Qwen Code or another)",
    "cmd.exe": "a command window", "powershell.exe": "PowerShell", "pwsh.exe": "PowerShell",
    "form.exe": "Form Studio",
}


def program(name: str) -> str:
    n = (name or "").strip()
    return PROGRAMS.get(n.lower(), n or "a program that has ended")


def _under(path: str, folder: Path) -> bool:
    """path is inside folder; Windows paths compare without case and with either slash."""
    if not path:
        return False
    def norm(s) -> str:
        return str(s).replace("/", "\\").lower().rstrip("\\")
    return norm(path).startswith(norm(folder) + "\\")


def parse_rows(text: str) -> list[dict]:
    """PowerShell's `Get-CimInstance Win32_Process | Select ... | ConvertTo-Json` (one object or a list)."""
    try:
        d = json.loads(text or "[]")
    except ValueError:
        return []
    rows = d if isinstance(d, list) else [d] if isinstance(d, dict) else []
    return [r for r in rows if isinstance(r, dict)]


def rows_win() -> list[dict]:
    """Every process with its id, parent, name, program path and command line (Windows; [] elsewhere)."""
    if not sys.platform.startswith("win"):
        return []
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,"
                            "ExecutablePath,CommandLine | ConvertTo-Json -Compress"],
                           capture_output=True, text=True, timeout=30, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parse_rows(r.stdout)
    except (OSError, subprocess.SubprocessError):
        return []


def find(app_dir: Path, rows: list[dict] | None = None, exclude=()) -> list[dict]:
    """The tool servers running from app_dir: [{"pid", "parent_pid", "parent", "program", "command"}]; parent is the
    starting program's process name, program its name in words (PROGRAMS)."""
    rows = rows_win() if rows is None else rows
    by_pid = {r.get("ProcessId"): r for r in rows}
    skip = {int(x) for x in exclude}
    out = []
    for r in rows:
        cmd = str(r.get("CommandLine") or "")
        if str(r.get("Name") or "").lower() != EXE or MARK not in cmd.lower():
            continue
        if not _under(str(r.get("ExecutablePath") or ""), app_dir) or r.get("ProcessId") in skip:
            continue
        par = by_pid.get(r.get("ParentProcessId")) or {}
        name = str(par.get("Name") or "")
        out.append({"pid": r.get("ProcessId"), "parent_pid": r.get("ParentProcessId") if par else None,
                    "parent": name, "program": program(name), "command": cmd})
    return out


def describe(s: dict) -> str:
    """"process 5120, started by Antigravity CLI (agy.exe, process 4312)"."""
    if s.get("parent_pid"):
        return f"process {s['pid']}, started by {s['program']} ({s['parent']}, process {s['parent_pid']})"
    return f"process {s['pid']}, started by a program that has ended"


def stop(app_dir: Path, rows: list[dict] | None = None, exclude=(), kill=None) -> list[dict]:
    """End the tool servers running from app_dir (and what each started). Returns the ones it ended. kill(pid):
    taskkill by default (the tests pass their own)."""
    ended = []
    for s in find(app_dir, rows, exclude):
        try:
            if kill is not None:
                kill(s["pid"])
            else:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(s["pid"])], capture_output=True, timeout=15,
                               stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ended.append(s)
        except (OSError, subprocess.SubprocessError):
            pass
    return ended


def said(ended: list[dict]) -> str:
    """The ended servers in one sentence for a log or a message ("" for none)."""
    if not ended:
        return ""
    who = sorted({s["program"] for s in ended})
    return (f"Ended {len(ended)} Form Studio tool server(s) that {', '.join(who)} had started from the app folder "
            "(" + "; ".join(describe(s) for s in ended) + "). The agent starts its tool server again the next time "
            "it uses Form Studio.")
