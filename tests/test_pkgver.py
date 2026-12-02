"""form/pkgver.py: a package's version is read from its metadata once a minute, not on every catalogue row."""
import unittest
from importlib import metadata
from unittest import mock

from form import catalog, pkgver


class PkgVer(unittest.TestCase):
    def setUp(self):
        pkgver.forget()

    def test_read_once_then_remembered(self):
        with mock.patch.object(metadata, "version", return_value="9.9.9") as v:
            self.assertEqual([pkgver.version("bd_warehouse") for _ in range(50)], ["9.9.9"] * 50)
            self.assertEqual(v.call_count, 1)
            pkgver.forget()
            pkgver.version("bd_warehouse")
            self.assertEqual(v.call_count, 2, "forget() asks again")

    def test_not_installed_is_the_default(self):
        with mock.patch.object(metadata, "version", side_effect=metadata.PackageNotFoundError("x")):
            self.assertEqual(pkgver.version("not-a-package", "?"), "?")
            self.assertIsNone(pkgver.version("not-a-package"))

    def test_stale_after_the_ttl(self):
        with mock.patch.object(metadata, "version", return_value="1.0") as v, \
                mock.patch.object(pkgver.time, "monotonic", side_effect=[0.0, 10.0, pkgver.TTL_S + 1]):
            for _ in range(3):
                pkgver.version("build123d")
            self.assertEqual(v.call_count, 2)

    def test_the_catalogue_source_names_the_real_version(self):
        try:
            want = metadata.version("bd_warehouse")
        except metadata.PackageNotFoundError:
            want = "?"
        self.assertEqual(catalog._bd_version(), want)


if __name__ == "__main__":
    unittest.main()
