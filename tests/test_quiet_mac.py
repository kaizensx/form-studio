"""Child programs show no window and no Dock icon on macOS: Freerouting runs without its window and as an agent
application, FreeCAD is always its command-line program, Blender's version check is headless."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from form import cad_bridges
from form.board import specctra
from form.modules import doctor


class Freerouting(unittest.TestCase):
    def test_no_window_anywhere(self):
        env = specctra.quiet_env({"PATH": "/usr/bin"})
        self.assertEqual(env["FREEROUTING__GUI__ENABLED"], "false")
        self.assertEqual(env["PATH"], "/usr/bin")

    def test_no_dock_icon_on_macos(self):
        with mock.patch.object(specctra.sys, "platform", "darwin"):
            env = specctra.quiet_env({"JDK_JAVA_OPTIONS": "-Xmx2g"})
            self.assertEqual(env["JDK_JAVA_OPTIONS"], "-Xmx2g -Dapple.awt.UIElement=true")      # the person's own kept
            self.assertEqual(specctra.quiet_env(env)["JDK_JAVA_OPTIONS"], env["JDK_JAVA_OPTIONS"])   # said once
        with mock.patch.object(specctra.sys, "platform", "linux"):
            self.assertNotIn("JDK_JAVA_OPTIONS", specctra.quiet_env({}))

    def test_the_route_runs_with_it(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen.update(kw)
            raise OSError("not started")
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(specctra, "status", return_value={"available": True, "path": "/x/freerouting"}), \
                mock.patch.object(specctra, "write_dsn", return_value={}), \
                mock.patch.object(specctra.subprocess, "run", fake_run):
            doc = mock.Mock(path=None)
            r = specctra.run(doc, Path(d))
        self.assertFalse(r["ran"])
        self.assertEqual(seen["env"]["FREEROUTING__GUI__ENABLED"], "false")


class FreeCAD(unittest.TestCase):
    def _app(self, d):
        app = Path(d) / "FreeCAD.app"
        (app / "Contents/MacOS").mkdir(parents=True)
        (app / "Contents/Resources/bin").mkdir(parents=True)
        (app / "Contents/MacOS/FreeCAD").write_text("")
        (app / "Contents/Resources/bin/freecadcmd").write_text("")
        return app

    def test_the_window_program_becomes_the_command_line_one(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cad_bridges.sys, "platform", "darwin"):
            app = self._app(d)
            cmd = str(app / "Contents/Resources/bin/freecadcmd")
            self.assertEqual(cad_bridges.headless_freecad(str(app / "Contents/MacOS/FreeCAD")), cmd)
            self.assertEqual(cad_bridges.headless_freecad(str(app)), cmd)
            self.assertEqual(cad_bridges.headless_freecad(cmd), cmd)
            self.assertEqual(cad_bridges.headless_freecad("/usr/bin/freecadcmd"), "/usr/bin/freecadcmd")

    def test_elsewhere_nothing_changes(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cad_bridges.sys, "platform", "linux"):
            gui = str(self._app(d) / "Contents/MacOS/FreeCAD")
            self.assertEqual(cad_bridges.headless_freecad(gui), gui)

    def test_the_doctor_checks_the_command_line_one(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cad_bridges.sys, "platform", "darwin"):
            app = self._app(d)
            argv = doctor._smoke_argv("freecad", str(app / "Contents/MacOS/FreeCAD"))
            self.assertEqual(argv, [str(app / "Contents/Resources/bin/freecadcmd"), "--version"])


class Blender(unittest.TestCase):
    def test_version_check_is_headless(self):
        self.assertEqual(doctor._smoke_argv("blender", "/b/Blender")[:2], ["/b/Blender", "-b"])


if __name__ == "__main__":
    unittest.main()
