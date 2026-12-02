"""The desktop app: things that can be checked without opening a window."""
import base64
import re
import unittest
from pathlib import Path

import numpy as np

QML = Path(__file__).resolve().parents[1] / "form" / "app" / "qml"

try:
    import PySide6  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


class AppFiles(unittest.TestCase):
    def test_every_registered_component_exists(self):
        for line in (QML / "Form" / "qmldir").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[-1].endswith(".qml"):
                self.assertTrue((QML / "Form" / parts[-1]).is_file(), parts[-1])

    def test_every_sheet_and_stage_file_exists(self):
        for host in ("SheetHost.qml", "Workspace.qml"):
            for name in re.findall(r'"(\w+\.qml)"', (QML / "Form" / host).read_text(encoding="utf-8")):
                self.assertTrue((QML / "Form" / name).is_file(), f"{host} loads {name}")

    def test_font_sizes_are_whole_pixels(self):
        for f in (QML / "Form").glob("*.qml"):
            for m in re.finditer(r"pixelSize:[^;\n}]*", f.read_text(encoding="utf-8")):
                self.assertNotRegex(m.group(0), r"\d\.\d", f"{f.name}: {m.group(0)}")

    def test_fonts_and_icon_ship(self):
        assets = QML.parent / "assets"
        for name in ("fonts/Geist.ttf", "fonts/InstrumentSans.ttf", "fonts/GeistMono.ttf", "fonts/lucide.ttf", "icon.png", "icon.ico", "icon.icns"):
            self.assertTrue((assets / name).is_file(), name)

    def test_icon_names_used_are_defined(self):
        defined = set(re.findall(r'"(\w+)": "\\u', (QML / "Form" / "Icons.qml").read_text(encoding="utf-8")))
        for f in (QML / "Form").glob("*.qml"):
            for name in re.findall(r'\b(?:icon|name): "([a-z0-9_]+)"', f.read_text(encoding="utf-8")):
                if f.name != "Icons.qml":
                    self.assertIn(name, defined, f"{f.name} uses icon {name}")


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class Geometry(unittest.TestCase):
    def test_smooth_normals_point_out_of_a_flat_triangle(self):
        from form.app.geometry import smooth_normals
        pos = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
        n = smooth_normals(pos, np.array([[0, 1, 2]], dtype=np.uint32))
        np.testing.assert_allclose(n, [[0, 0, 1]] * 3, atol=1e-6)

    def test_degenerate_input_does_not_divide_by_zero(self):
        from form.app.geometry import smooth_normals
        pos = np.zeros((3, 3), dtype=np.float32)
        n = smooth_normals(pos, np.array([[0, 1, 2]], dtype=np.uint32))
        self.assertTrue(np.isfinite(n).all())

    def test_b64_roundtrip(self):
        from form.app.geometry import _b64
        a = np.arange(6, dtype=np.float32)
        np.testing.assert_array_equal(_b64(base64.b64encode(a.tobytes()).decode(), np.float32), a)


class Rendering(unittest.TestCase):
    """Windows: wall-clock animations only where Qt draws in software (form/app/main.py); a GPU keeps vsync."""

    def test_software_only_when_every_adapter_is_windows_own(self):
        from form.app.gpu import software_rendering_windows as sw
        self.assertTrue(sw({}, ["Microsoft Basic Display Adapter"]))
        self.assertTrue(sw({}, ["Microsoft Basic Render Driver", "Microsoft Remote Display Adapter"]))
        self.assertTrue(sw({}, ["Microsoft Hyper-V Video"]), "a Hyper-V VM, as a Windows CI runner")
        self.assertFalse(sw({}, ["Microsoft Hyper-V Video", "NVIDIA GeForce RTX 4070"]), "a GPU passed through")
        self.assertFalse(sw({}, ["NVIDIA GeForce RTX 4070"]))
        self.assertFalse(sw({}, ["Microsoft Basic Display Adapter", "Intel(R) Iris(R) Xe Graphics"]), "a GPU is there")
        self.assertFalse(sw({}, []), "unknown is a GPU")

    def test_asked_for_software(self):
        from form.app.gpu import software_rendering_windows as sw
        for env in ({"QT_QUICK_BACKEND": "software"}, {"QSG_RHI_PREFER_SOFTWARE_RENDERER": "1"}, {"QT_OPENGL": "software"}):
            self.assertTrue(sw(env, ["NVIDIA GeForce RTX 4070"]), env)

    def test_linux_software_without_a_dri_device_or_when_asked(self):
        from form.app.gpu import software_rendering, software_rendering_linux as sw
        self.assertTrue(sw({}, []), "a container: no /dev/dri")
        self.assertFalse(sw({}, ["/dev/dri/card0", "/dev/dri/renderD128"]))
        self.assertTrue(sw({"LIBGL_ALWAYS_SOFTWARE": "1"}, ["/dev/dri/card0"]))
        self.assertTrue(sw({"GALLIUM_DRIVER": "llvmpipe"}, ["/dev/dri/card0"]))
        self.assertFalse(software_rendering({}, "darwin"), "a Mac has its GPU")
        self.assertTrue(software_rendering({"QT_QUICK_BACKEND": "software"}, "darwin"))

    def test_set_only_on_windows_and_only_when_unset(self):
        src = (QML.parent / "main.py").read_text(encoding="utf-8")
        self.assertIn('if sys.platform == "win32" and software_rendering_windows(os.environ, adapters):', src)
        self.assertIn('os.environ.setdefault("QSG_USE_SIMPLE_ANIMATION_DRIVER", "1")', src)
        self.assertEqual(src.count("QSG_USE_SIMPLE_ANIMATION_DRIVER"), 1, "set in one place only, never for a GPU")
        # the remembered fallback is read before the driver is chosen; the window's device is noted once it has drawn
        self.assertLess(src.index("remembered_fallback(QSettings(), adapters)"), src.index('"QSG_USE_SIMPLE_ANIMATION_DRIVER"'))
        self.assertIn("note_device(cpu, QSettings(), adapters)", src)

    def test_qt_falling_back_to_the_cpu_is_remembered_for_these_adapters(self):
        """A GPU is installed but Qt's renderer got WARP: the next start runs animations on the clock; a GPU that
        draws again (a new driver) forgets it; other adapters are asked again."""
        from form.app import gpu

        class Store(dict):
            def value(self, k, d=None):
                return self.get(k, d)

            def setValue(self, k, v):
                self[k] = v

            def contains(self, k):
                return k in self

            def remove(self, k):
                self.pop(k, None)
        st, rtx = Store(), ["NVIDIA GeForce RTX 4070"]
        self.assertFalse(gpu.software_rendering_windows({}, rtx), "a GPU: vsync")
        self.assertFalse(gpu.remembered_fallback(st, rtx))
        gpu.note_device(True, st, rtx)                       # the window drew on a CPU device
        self.assertTrue(gpu.remembered_fallback(st, rtx))
        env = {"FORM_CPU_DRAWN": "1"}                         # what main.py sets from it, before the window exists
        self.assertTrue(gpu.software_rendering_windows(env, rtx))
        self.assertTrue(gpu.software_rendering(env, "win32"))
        self.assertFalse(gpu.remembered_fallback(st, ["NVIDIA GeForce RTX 5080"]), "other adapters: asked again")
        gpu.note_device(False, st, rtx)                      # the GPU draws again
        self.assertFalse(gpu.remembered_fallback(st, rtx))
        self.assertFalse(gpu.remembered_fallback(st, []), "no adapters read: unknown is a GPU")

    def test_incubation_slices_follow_the_display(self):
        if not HAVE_QT:
            self.skipTest("PySide6 not installed")
        from form.app.incubate import slice_ms
        self.assertEqual(slice_ms(60), 12)
        self.assertEqual(slice_ms(120), 8)
        self.assertEqual(slice_ms(240), 6)
        self.assertEqual(slice_ms(0), 12, "an unknown rate is 60 Hz")
        from form.app.incubate import frame_ms
        self.assertEqual((frame_ms(60), frame_ms(120), frame_ms(0)), (17, 8, 17))


if __name__ == "__main__":
    unittest.main()
