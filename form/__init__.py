"""FORM — a local studio for designing reliably printable objects.

One geometry authority (build123d / OCCT), one project state, and a
content-hashed artifact graph. Nothing here calls a model or a printer
unless the user asks for it.
"""
__version__ = "1.0.1"

try:                                 # no console windows for child programs on Windows
    from . import _quiet as _q        # noqa: E402
    _q.install()
except ImportError:                   # a partial copy of the package (an engine environment's engine_src) runs without it
    pass


def shown_version(version: str | None = None) -> str:
    """The version as people see it: plain X.Y.Z. There is one release line (docs/RELEASING.md), so a suffix such as
    -dev, -preview.N or .dev0 is never shown, should a build carry one."""
    import re
    v = str(version if version is not None else __version__).strip().lstrip("vV")
    m = re.match(r"\d+(?:\.\d+)*", v)
    return m.group(0) if m else v


def test_run() -> bool:
    """True in a test or CI process: `python -m unittest`, pytest, a test file run directly, the CI shard runner
    (scripts/ci/test_shards.py), FORM_TESTING=1, or any GitHub Actions job (GITHUB_ACTIONS=true). Such a process never
    reaches the statistics service (form/telemetry.py, docs/PRIVACY.md)."""
    import os
    import sys
    if os.environ.get("FORM_TESTING", "").strip() == "1" or os.environ.get("GITHUB_ACTIONS", "").strip() == "true":
        return True
    spec = getattr(sys.modules.get("__main__"), "__spec__", None)
    if str(getattr(spec, "name", "") or "").split(".")[0] in ("unittest", "pytest", "_pytest"):
        return True
    argv0 = os.path.basename(str(sys.argv[0] if sys.argv else ""))
    return argv0 in ("pytest", "py.test", "test_shards.py") or (argv0.startswith("test_") and argv0.endswith(".py"))


# A test run is safe by default: no daily statistics thread and no statistics endpoint, for this process and every
# process it starts (they inherit the environment). A test that checks sending sets its own endpoint (a local
# listener, or a mocked request); form/telemetry.py also refuses any address but this computer's in a test run.
if test_run():
    import os as _os
    _os.environ.setdefault("FORM_NO_STATS_THREAD", "1")
    _os.environ.setdefault("FORM_STATS_ENDPOINT", "off")
    _os.environ.setdefault("FORM_TESTING", "1")          # the processes it starts are test processes too
    del _os
