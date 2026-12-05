"""Where the board flow finds KiCad: its kicad-cli and its standard symbol and footprint libraries, for Form Studio's
own copy in the modules folder and for a person's own install, in the macOS, Windows and Linux layouts.

A real session (t07, an ESP32 board) had KiCad 10.0.8 installed by `form install kicad` in <data>/.modules/apps/kicad,
and board_schematic still failed with "Symbol library “Device” is not among the libraries found (0)": the CLI was
found there, the libraries beside it were not. The libraries are now read from the KiCad the flow runs. Every layout
here is a folder tree made in a temporary folder; nothing needs KiCad installed."""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from form.board import kicad_cli, pcb, schematic  # noqa: E402
from form.modules import apps, lock  # noqa: E402

SYM = """(kicad_symbol_lib (version 20231120) (generator "test")
  (symbol "R" (pin_names (offset 0)) (in_bom yes) (on_board yes)
    (property "Reference" "R" (at 0 0 0))
    (property "Value" "R" (at 0 0 0))
    (symbol "R_1_1"
      (pin passive line (at 0 3.81 270) (length 1.27) (name "~" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
      (pin passive line (at 0 -3.81 90) (length 1.27) (name "~" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27)))))
    )
  )
)
"""


def touch_exe(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return p


def libs(share: Path, sym_lib: str = "Device") -> tuple[Path, Path]:
    (share / "symbols").mkdir(parents=True, exist_ok=True)
    (share / "symbols" / f"{sym_lib}.kicad_sym").write_text(SYM, encoding="utf-8")
    fp = share / "footprints" / "Resistor_SMD.pretty"
    fp.mkdir(parents=True, exist_ok=True)
    (fp / "R_0603_1608Metric.kicad_mod").write_text('(footprint "R_0603_1608Metric")\n', encoding="utf-8")
    return share / "symbols", share / "footprints"


# the layouts of the pinned copy, relative to <modules>/apps/kicad/<version>: (the marker's exe, where the libraries are)
LAYOUTS = {
    "macos": ("KiCad/KiCad.app/Contents/MacOS/kicad-cli", "KiCad/KiCad.app/Contents/SharedSupport"),
    "windows": ("bin/kicad-cli.exe", "share/kicad"),
    "windows-nested": ("KiCad/10.0/bin/kicad-cli.exe", "KiCad/10.0/share/kicad"),
    "linux": ("usr/bin/kicad-cli", "usr/share/kicad"),
}


class ShareDirs(unittest.TestCase):
    """share_dirs: the libraries of a KiCad, from the path of its kicad-cli."""

    def test_macos_app_bundle(self):
        exe = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
        self.assertEqual(pcb.share_dirs(exe, "symbols")[0], Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"))

    def test_windows_install(self):
        exe = Path("C:/Program Files/KiCad/10.0/bin/kicad-cli.exe")
        self.assertIn(Path("C:/Program Files/KiCad/10.0/share/kicad/footprints"), pcb.share_dirs(exe, "footprints"))

    def test_linux_prefixes(self):
        self.assertIn(Path("/usr/share/kicad/symbols"), pcb.share_dirs("/usr/bin/kicad-cli", "symbols"))
        self.assertIn(Path("/usr/local/share/kicad/footprints"), pcb.share_dirs("/usr/local/bin/kicad-cli", "footprints"))
        flat = "/var/lib/flatpak/app/org.kicad.KiCad/current/active/files/bin/kicad-cli"
        self.assertIn(Path("/var/lib/flatpak/app/org.kicad.KiCad/current/active/files/share/kicad/symbols"),
                      pcb.share_dirs(flat, "symbols"))

    def test_nothing_for_no_cli(self):
        self.assertEqual(pcb.share_dirs(None, "symbols"), [])
        self.assertEqual(pcb.share_dirs("", "symbols"), [])

    @unittest.skipIf(sys.platform.startswith("win"), "symbolic links need privileges on Windows")
    def test_a_link_is_followed_to_the_app(self):
        # Homebrew's cask puts /opt/homebrew/bin/kicad-cli as a link into KiCad.app
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()
            app = d / "Applications/KiCad/KiCad.app"
            real = touch_exe(app / "Contents/MacOS/kicad-cli")
            sym, _ = libs(app / "Contents/SharedSupport")
            link = d / "opt/homebrew/bin/kicad-cli"
            link.parent.mkdir(parents=True)
            link.symlink_to(real)
            self.assertIn(sym, pcb.share_dirs(link, "symbols"))


class PinnedCopy(unittest.TestCase):
    """library_dirs and the symbol libraries with Form Studio's own copy in the modules folder, per layout."""

    def setUp(self):
        # the lock pins KiCad only where KiCad publishes a file (macOS, Windows; Linux installs it from Flathub or the
        # distribution: the lock's "missing"), so the pinned copy is read as on a platform that has one, on any runner
        real = lock.platform_key
        here = real()
        pinned_on = list((lock.app("kicad") or {}).get("platforms") or {})
        if not pinned_on:
            self.skipTest("this lock pins no KiCad")
        plat = here if here in pinned_on else pinned_on[0]
        self.plat = mock.patch.object(lock, "platform_key",
                                      lambda os_name=None, machine=None: real(os_name, machine)
                                      if (os_name or machine) else plat)
        self.plat.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.mods = Path(self.tmp.name).resolve() / ".modules"
        self.env = mock.patch.dict(os.environ, {"FORM_MODULES_DIR": str(self.mods), "FORM_KICAD_CLI": "",
                                                "FORM_KICAD_SYMBOLS": "", "FORM_KICAD_FOOTPRINTS": ""})
        self.env.start()
        for n in (10, 9, 8, 7, 6):
            os.environ.pop(f"KICAD{n}_SYMBOL_DIR", None)
            os.environ.pop(f"KICAD{n}_FOOTPRINT_DIR", None)
        self.cfg = {"data": {"dir": self.tmp.name}}

    def tearDown(self):
        self.plat.stop()
        self.env.stop()
        self.tmp.cleanup()

    def install(self, layout: str) -> tuple[Path, Path, Path]:
        exe_rel, share_rel = LAYOUTS[layout]
        v = lock.app_version("kicad")
        d = apps.version_dir("kicad", v, self.cfg)
        exe = touch_exe(d / exe_rel)
        (d / apps.MARKER).write_text('{"id": "kicad", "version": "%s", "exe": "%s"}' % (v, exe_rel), encoding="utf-8")
        sym, fp = libs(d / share_rel)
        return exe, sym, fp

    def test_each_layout_finds_its_cli_and_libraries(self):
        for layout in LAYOUTS:
            with self.subTest(layout=layout):
                exe, sym, fp = self.install(layout)
                self.assertEqual(Path(kicad_cli.find(self.cfg)), exe)
                self.assertEqual(pcb.library_dirs(self.cfg, "symbols")[0], sym)
                self.assertEqual(pcb.library_dirs(self.cfg, "footprints")[0], fp)
                self.assertEqual(pcb.find_footprint("Resistor_SMD:R_0603_1608Metric", pcb.library_dirs(self.cfg, "footprints")),
                                 fp / "Resistor_SMD.pretty" / "R_0603_1608Metric.kicad_mod")
                lib = schematic.Libraries(cfg=self.cfg)
                self.assertIn("Device", lib.files)
                self.assertEqual(lib.symbol("Device:R")[0], "symbol")       # the t07 failure: "Device" not found (0)
                for f in apps.version_dir("kicad", lock.app_version("kicad"), self.cfg).iterdir():   # next layout
                    if f.is_dir():
                        import shutil
                        shutil.rmtree(f)

    def test_the_persons_own_kicad_comes_after_the_pinned_copy(self):
        _exe, sym, _fp = self.install("macos")
        own = Path(self.tmp.name).resolve() / "own"
        touch_exe(own / "bin" / "kicad-cli")
        own_sym, _ = libs(own / "share" / "kicad", "Connector")
        os.environ["FORM_KICAD_CLI"] = str(own / "bin" / "kicad-cli")
        dirs = pcb.library_dirs(self.cfg, "symbols")
        self.assertEqual(dirs[:2], [sym, own_sym])
        lib = schematic.Libraries(cfg=self.cfg)
        self.assertTrue({"Device", "Connector"} <= set(lib.files))

    def test_the_persons_own_kicad_alone(self):
        own = Path(self.tmp.name).resolve() / "own"
        touch_exe(own / "bin" / "kicad-cli")
        own_sym, own_fp = libs(own / "share" / "kicad")
        os.environ["FORM_KICAD_CLI"] = str(own / "bin" / "kicad-cli")
        self.assertEqual(pcb.library_dirs(self.cfg, "symbols")[0], own_sym)
        self.assertEqual(pcb.library_dirs(self.cfg, "footprints")[0], own_fp)

    def test_the_persons_own_choice_wins_over_the_pinned_copy(self):
        _exe, sym, _fp = self.install("macos")
        own = Path(self.tmp.name).resolve() / "own"
        touch_exe(own / "bin" / "kicad-cli")
        own_sym, _ = libs(own / "share" / "kicad")
        os.environ["FORM_KICAD_CLI"] = str(own / "bin" / "kicad-cli")
        cfg = {**self.cfg, "own": {"kicad": True}}                            # [own] kicad = true: their copy runs
        self.assertEqual(Path(kicad_cli.find(cfg)), own / "bin" / "kicad-cli")
        self.assertEqual(pcb.library_dirs(cfg, "symbols")[0], own_sym)

    def test_a_folder_named_in_the_settings_comes_first(self):
        self.install("windows")
        mine = Path(self.tmp.name).resolve() / "mine"
        mine.mkdir()
        cfg = {**self.cfg, "cad": {"kicad_symbols": str(mine)}}
        self.assertEqual(pcb.library_dirs(cfg, "symbols")[0], mine)

    def test_no_kicad_says_how_to_get_one(self):
        with mock.patch.object(pcb, "_install_places", return_value=[]), \
                mock.patch.object(kicad_cli, "find", return_value=None):
            lib = schematic.Libraries(cfg=self.cfg)
            self.assertEqual(lib.files, {})
            with self.assertRaises(KeyError) as e:
                lib.symbol("Device:R")
            self.assertIn("form install kicad", str(e.exception))


class InstallPlaces(unittest.TestCase):
    """The folders a person's own KiCad is looked for in, per platform."""

    def test_macos(self):
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertIn("/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols", pcb._install_places("symbols"))
            self.assertIn("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli", kicad_cli._candidates())

    def test_windows(self):
        with tempfile.TemporaryDirectory() as d:
            pf, local = Path(d) / "Program Files", Path(d) / "Local"
            (pf / "KiCad" / "10.0").mkdir(parents=True)
            (local / "Programs" / "KiCad" / "9.0").mkdir(parents=True)
            with mock.patch.object(sys, "platform", "win32"), \
                    mock.patch.dict(os.environ, {"ProgramFiles": str(pf), "ProgramW6432": "", "LOCALAPPDATA": str(local),
                                                 "FORM_ISOLATED": "0", "FORM_HOST_HOME": "", "FORM_APPS_HOME": ""}):
                places = pcb._install_places("footprints")         # a person's computer: their per-user KiCad too
                self.assertIn(str(pf / "KiCad" / "10.0" / "share" / "kicad" / "footprints"), places)
                self.assertIn(str(local / "Programs" / "KiCad" / "9.0" / "share" / "kicad" / "footprints"), places)
                self.assertIn(str(local / "Programs" / "KiCad" / "9.0" / "bin" / "kicad-cli.exe"), kicad_cli._candidates())
                # an isolated run (tests, CI) never looks in the real %LOCALAPPDATA%: the stand-in home's instead
                os.environ["FORM_HOST_HOME"] = str(Path(d) / "stand-in")
                places = pcb._install_places("footprints") + kicad_cli._candidates()
                self.assertIn(str(pf / "KiCad" / "10.0" / "share" / "kicad" / "footprints"), places)
                self.assertFalse([x for x in places if x.startswith(str(local))], places)

    def test_linux(self):
        with mock.patch.object(sys, "platform", "linux"):
            places = pcb._install_places("symbols")
            self.assertEqual(places[0], "/usr/share/kicad/symbols")
            self.assertTrue(any("flatpak/app/org.kicad.KiCad" in p for p in places))
            self.assertIn("/usr/bin/kicad-cli", kicad_cli._candidates())


@unittest.skipIf(sys.platform.startswith("win"), "the stand-in kicad-cli is a shell script")
class ExportAgain(unittest.TestCase):
    def test_a_second_export_of_the_same_board_lists_its_files(self):
        # board_fab twice on an unchanged board read "3 of 5 made": the Gerbers and drill files were there already,
        # so none were new. The folder is emptied first and the second export lists what it wrote.
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            cli = d / "kicad-cli"
            cli.write_text('#!/bin/sh\nfor a; do [ "$prev" = "--output" ] && o="$a"; prev="$a"; done\n'
                           'touch "${o}board-F_Cu.gtl" "${o}board-Edge_Cuts.gm1"\n', encoding="utf-8")
            cli.chmod(0o755)
            board = d / "board.kicad_pcb"
            board.write_text("(kicad_pcb)\n", encoding="utf-8")
            for _ in range(2):
                r = kicad_cli.export(str(cli), board, "gerbers", d / "fab")
                self.assertTrue(r["ok"], r)
                self.assertEqual(len(r["files"]), 2)
            stale = d / "fab" / "gerbers" / "old-B_Cu.gbl"
            stale.write_text("", encoding="utf-8")
            r = kicad_cli.export(str(cli), board, "gerbers", d / "fab")
            self.assertFalse(stale.exists())                                  # what an earlier export left is gone


if __name__ == "__main__":
    unittest.main()
