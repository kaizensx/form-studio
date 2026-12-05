"""An isolated run never reads the host user's state (form/isolation.py). Tests, interface journeys, CI and benchmark
harnesses point FORM_DATA/FORM_CONFIG at their own folders (or set FORM_ISOLATED=1 / FORM_HOST_HOME); then slicer
presets, other apps' MCP settings, agent CLI settings, Form Studio's own ~/.config/form-studio, the library in
~/FORM-library and model caches are looked for in a stand-in home, never in the real one.

The home folder here is a stand-in filled with everything a real one could hold. Every file opened, folder listed and
path stat'ed is recorded; an isolated run must touch nothing inside it, and the same calls in normal use must (so the
recorder is known to see the reads it guards against)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import isolation

_SEEN: list[str] = []
_WATCH: dict = {"on": False}


def _hook(event, args):
    if _WATCH["on"] and event in ("open", "os.listdir", "os.scandir", "glob.glob", "os.chdir") and args:
        a = args[0]
        if isinstance(a, (str, bytes, os.PathLike)):
            _SEEN.append(os.fsdecode(a) if not isinstance(a, str) else a)


sys.addaudithook(_hook)

SLICER_DIRS = {
    "darwin": ["Library/Application Support/BambuStudio", "Library/Application Support/OrcaSlicer",
               "Library/Application Support/PrusaSlicer"],
    "linux": [".config/BambuStudio", ".config/OrcaSlicer", ".config/PrusaSlicer"],
    "win32": ["AppData/Roaming/BambuStudio", "AppData/Roaming/OrcaSlicer", "AppData/Roaming/PrusaSlicer"],
}


def fill_home(home: Path) -> None:
    """Everything a person's home folder could hold that Form Studio reads."""
    plat = "darwin" if sys.platform == "darwin" else "win32" if sys.platform.startswith("win") else "linux"
    for d in SLICER_DIRS[plat]:
        root = home / d
        for sub in ("user/default/machine", "user/default/process", "user/default/filament", "system", "printer"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        (root / "user/default/machine/My Printer.json").write_text(json.dumps(
            {"name": "My Printer", "inherits": "", "from": "User", "printable_area": ["0x0", "200x0", "200x200", "0x200"],
             "printable_height": "200"}), encoding="utf-8")
        for conf in ("BambuStudio.conf", "OrcaSlicer.conf", "PrusaSlicer.ini"):
            (root / conf).write_text('{"presets": {"machine": "My Printer"}}\n', encoding="utf-8")
        (root / "printer/My Printer.ini").write_text("bed_shape = 0x0,200x0,200x200,0x200\n", encoding="utf-8")
    files = {
        ".claude.json": {"mcpServers": {"form": {"command": "/owner/form"}}},
        ".claude/settings.json": {"model": "owner-model"},
        ".gemini/settings.json": {"model": {"name": "owner"}, "security": {"auth": {"selectedType": "oauth"}}},
        ".gemini/oauth_creds.json": {"token": "x"},
        ".codex/config.toml": None,
        ".qwen/settings.json": {"model": {"name": "owner"}},
        ".copilot/config.json": {"model": "owner"},
        ".cursor/mcp.json": {"mcpServers": {"form": {"command": "/owner/form"}}},
        ".config/form-studio/studio.toml": None,
        ".config/form-studio/secrets.json": {"anthropic_api_key": "owner-secret"},
        ".config/opencode/opencode.json": {"model": "owner/model"},
        "Library/Application Support/Claude/claude_desktop_config.json": {"mcpServers": {}},
        ".config/Claude/claude_desktop_config.json": {"mcpServers": {}},
        "FORM-library/index.json": {},
        ".cache/huggingface/hub/models--x/refs/main": None,
    }
    for rel, data in files.items():
        p = home / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if rel.endswith(".toml"):
            p.write_text('[mcp_servers.form]\ncommand = "/owner/form"\n' if "codex" in rel else
                         '[data]\ndir = "/owner/FORM"\n[slicer]\nkind = "orca"\n', encoding="utf-8")
        else:
            p.write_text(json.dumps(data) if data is not None else "x", encoding="utf-8")
    (home / "Applications/KiCad/KiCad.app").mkdir(parents=True, exist_ok=True)
    (home / "Applications/Blender.app/Contents/MacOS").mkdir(parents=True, exist_ok=True)


def read_everything() -> None:
    """Every place Form Studio reads host state from."""
    from form import cad_bridges, config, installer, meaning, printers, secrets, setup
    from form.agents import codex
    from form.board import pcb
    from form.exemplars import library
    from form.fusion import fusion_installed
    cfg = config.load()
    printers.clear_cache()
    with mock.patch.object(printers, "_app", lambda a, c: "/nonexistent/slicer"), \
         mock.patch.object(printers.slicer_mod, "used", lambda kind, c: True):
        printers.inventory(cfg)
    secrets.path().exists() and secrets.path().read_text(encoding="utf-8")
    setup.registered_here("/this/form")
    [c.paths for c in setup.json_clients()]
    setup._codex_command()
    installer.gemini_signed_in(cfg)
    library.library_dir().exists()
    meaning._hf_cache().exists()
    fusion_installed()
    pcb.library_dirs(cfg, "symbols")
    cad_bridges._candidates_freecad()                 # a per-user FreeCAD (%LOCALAPPDATA% on Windows)
    codex._home().joinpath("config.toml").exists()


class IsolationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="form-iso-"))
        self.home = self.tmp / "host-home"
        self.home.mkdir()
        fill_home(self.home)
        self.data = self.tmp / "run" / "data"
        self.data.mkdir(parents=True)
        self.saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "FORM_DATA", "FORM_CONFIG", "FORM_ISOLATED",
                                                       "FORM_HOST_HOME", "FORM_APPS_HOME", "FORM_SECRETS", "FORM_LIBRARY",
                                                       "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                                                       "CLAUDE_CONFIG_DIR", "CODEX_HOME", "QWEN_HOME", "COPILOT_HOME",
                                                       "GEMINI_CLI_HOME", "HF_HOME", "HF_HUB_CACHE")}
        for k in self.saved:
            os.environ.pop(k, None)
        os.environ["HOME"] = os.environ["USERPROFILE"] = str(self.home)
        if sys.platform.startswith("win"):
            os.environ["APPDATA"] = str(self.home / "AppData" / "Roaming")
            os.environ["LOCALAPPDATA"] = str(self.home / "AppData" / "Local")
        self.home_patch = mock.patch.object(Path, "home", classmethod(lambda cls: self.home))
        self.home_patch.start()
        real_stat = os.stat

        def stat(p, *a, **k):
            if _WATCH["on"]:
                _SEEN.append(os.fsdecode(p) if isinstance(p, (bytes, os.PathLike)) else str(p))
            return real_stat(p, *a, **k)
        self.stat_patch = mock.patch.object(os, "stat", stat)
        self.stat_patch.start()

    def tearDown(self):
        _WATCH["on"] = False
        self.stat_patch.stop()
        self.home_patch.stop()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def touched(self) -> list[str]:
        _SEEN.clear()
        _WATCH["on"] = True
        try:
            read_everything()
        finally:
            _WATCH["on"] = False
        home = os.path.realpath(self.home)
        stand_in = os.path.realpath(isolation.host_home()) if isolation.isolated() else "\0"
        out = []
        for p in _SEEN:
            if not isinstance(p, str) or not p:
                continue
            r = os.path.realpath(os.path.abspath(p))
            if (r == home or r.startswith(home + os.sep)) and not (r == stand_in or r.startswith(stand_in + os.sep)):
                out.append(r[len(home):] or "/")
        return sorted(set(out))

    def test_normal_use_reads_the_home_folder(self):
        os.environ["FORM_ISOLATED"] = "0"
        self.assertFalse(isolation.isolated())
        self.assertEqual(isolation.host_home(), self.home)
        seen = self.touched()
        self.assertTrue(any("Slicer" in p or "BambuStudio" in p for p in seen), seen)
        self.assertTrue(any(".claude.json" in p for p in seen), seen)
        self.assertTrue(any("form-studio" in p for p in seen), seen)

    def _assert_untouched(self):
        self.assertTrue(isolation.isolated())
        self.assertNotEqual(isolation.host_home(), self.home)
        seen = self.touched()
        self.assertEqual(seen, [], "an isolated run read the host home: " + ", ".join(seen))

    def test_form_data_outside_home_is_isolated(self):
        os.environ["FORM_DATA"] = str(self.data)
        self._assert_untouched()

    def test_form_config_elsewhere_is_isolated(self):
        os.environ["FORM_CONFIG"] = str(self.tmp / "run" / "studio.toml")
        self._assert_untouched()

    def test_form_isolated_flag(self):
        os.environ["FORM_ISOLATED"] = "1"
        self._assert_untouched()

    def test_form_host_home_is_the_stand_in(self):
        other = self.tmp / "fixture-home"
        other.mkdir()
        os.environ["FORM_HOST_HOME"] = str(other)
        self.assertEqual(isolation.host_home(), other)
        self._assert_untouched()

    def test_list_printers_reads_the_stand_in_home_only(self):
        """The bug that started this: list_printers listed the owner's slicer presets under an isolated FORM_DATA."""
        from form import config, printers
        os.environ["FORM_DATA"] = str(self.data)
        printers.clear_cache()
        with mock.patch.object(printers, "_app", lambda a, c: "/nonexistent/slicer"), \
             mock.patch.object(printers.slicer_mod, "used", lambda kind, c: True):
            inv = printers.inventory(config.load())
        self.assertNotIn("My Printer", [p.get("name") for p in inv["printers"]])
        for s in inv["slicers"]:
            self.assertNotIn(str(self.home), str(s.get("config_dir", "")).replace(str(isolation.host_home()), ""))

    def test_rules(self):
        self.home_patch.stop()                           # a home outside the temporary folder, like a real one
        fake = Path("/Users/someone-else") if sys.platform != "win32" else Path(r"C:\Users\someone-else")
        self.home_patch = mock.patch.object(Path, "home", classmethod(lambda cls: fake))
        self.home_patch.start()
        h = str(fake)
        self.assertFalse(isolation.isolated({}))
        self.assertFalse(isolation.isolated({"FORM_DATA": h + "/FORM"}))
        self.assertFalse(isolation.isolated({"FORM_CONFIG": h + "/.config/form-studio/studio.toml"}))
        self.assertTrue(isolation.isolated({"FORM_DATA": str(self.data)}))
        self.assertTrue(isolation.isolated({"FORM_DATA": tempfile.gettempdir() + "/x"}))
        self.assertFalse(isolation.isolated({"FORM_CONFIG": "/nonexistent"}))      # a person's own studio.toml
        # a Project folder on another disk or a NAS is a person's choice, not a run's
        self.assertFalse(isolation.isolated({"FORM_DATA": "/Volumes/Work/FORM"}))
        self.assertFalse(isolation.isolated({"FORM_DATA": r"D:\FORM"}))
        self.assertTrue(isolation.isolated({"FORM_CONFIG": tempfile.gettempdir() + "/run/studio.toml"}))
        self.assertTrue(isolation.isolated({"FORM_ISOLATED": "1"}))
        self.assertTrue(isolation.isolated({"FORM_HOST_HOME": "/x"}))
        self.assertFalse(isolation.isolated({"FORM_ISOLATED": "0", "FORM_DATA": str(self.data)}))
        env = {"FORM_DATA": str(self.data)}
        stand_in = isolation.host_home(env)
        self.assertTrue(str(stand_in).startswith(tempfile.gettempdir()), stand_in)
        self.assertNotIn(str(self.data), str(stand_in))          # never inside the run's designs
        self.assertNotEqual(stand_in, isolation.host_home({"FORM_DATA": str(self.data) + "-other"}))
        self.assertEqual(isolation.expand("~/Library/x", env), str(stand_in / "Library/x"))
        self.assertEqual(isolation.expand(r"%APPDATA%\OrcaSlicer", env),
                         str(stand_in / "AppData" / "Roaming") + r"\OrcaSlicer")
        self.assertEqual(isolation.expand("~/x", {"HOME": h}), os.path.expanduser("~/x"))
        self.assertEqual(isolation.child_env(env)["HOME"], str(stand_in))
        self.assertIsNone(isolation.child_env({}))


    def test_windows_paths(self):
        """On Windows a stand-in path is written with backslashes (simulated with ntpath), and the temporary folder is
        recognised however it is written (an 8.3 short name such as RUNNER~1, a link: simulated with a link)."""
        import ntpath
        self.assertEqual(isolation._native(r"C:\T\form-isolated-home-0-ab/Library/x", ntpath),
                         r"C:\T\form-isolated-home-0-ab\Library\x")
        self.assertEqual(isolation._native(r"C:\T\h\AppData\Roaming\OrcaSlicer", ntpath), r"C:\T\h\AppData\Roaming\OrcaSlicer")
        self.assertEqual(isolation._native("/tmp/h/Library/x"), "/tmp/h/Library/x" if os.sep == "/" else r"\tmp\h\Library\x")
        real = self.tmp / "long-name"
        (real / "run").mkdir(parents=True)
        alias = self.tmp / "LONG-N~1"
        try:
            alias.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("no links here")
        self.assertTrue(isolation._under(alias / "run" / "studio.toml", real))
        self.assertTrue(isolation._under(real / "run", alias))
        self.assertFalse(isolation._under(self.tmp / "other", real))
        self.assertFalse(isolation._under(Path(r"D:\FORM") if os.name == "nt" else Path("/Volumes/Work/FORM"), real))

if __name__ == "__main__":
    unittest.main()
