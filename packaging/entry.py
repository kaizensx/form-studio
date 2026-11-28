"""Entry point of the packaged desktop app.

The same executable also serves as FORM's MCP server and CLI, so the app can hand itself to Claude Code
(`FORM -m form.mcp_server`) and to the CAD kernel worker without a separate Python on the machine.
"""
import multiprocessing
import sys


def main() -> int:
    multiprocessing.freeze_support()          # the CAD kernel runs in a spawned worker process
    import os
    # A windowed build on Windows starts with no console: sys.stdout, sys.stderr and sys.stdin are None, and the
    # first print, .write or .isatty() raises. Give each missing stream the null device. A child started with pipes
    # (the MCP server, the mesher, the painter) has real streams and is not touched.
    for name, mode in (("stdin", "r"), ("stdout", "w"), ("stderr", "w")):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, mode, encoding="utf-8"))
    try:                                      # https from inside the bundle, and for programs started from it
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    except Exception:
        pass
    argv = sys.argv[1:]
    if argv[:2] == ["-m", "form.mcp_server"]:
        from form.mcp_server import main as mcp
        return mcp(argv[2:]) or 0
    if argv[:2] == ["-m", "form.meshguard"]:   # the export's mesher in a child process (form/meshguard.py)
        from form.meshguard import main as meshguard
        return meshguard(argv[2:]) or 0
    if argv[:2] == ["-m", "form.drawing.qtpaint"]:   # drawings painted and PDFs read by Qt in a child process
        from form.drawing.qtpaint import main as qtpaint
        sys.argv = [sys.argv[0], *argv[2:]]
        return qtpaint() or 0
    if argv[:1] == ["cli"]:
        from form.__main__ import main as cli
        return cli(argv[1:]) or 0
    from form.app.main import main as app
    return app(argv)


if __name__ == "__main__":
    raise SystemExit(main())
