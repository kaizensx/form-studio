"""The modules index (index.json on the mirror's `index` branch): built by scripts/modules/publish_index.py from each
tag's published lock, add-only, and read the same way by this app and by the first reader that shipped
(tests/lockindex_v1_reader.py). No network: the release list and the locks are given to the builder."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts" / "modules"))

import lockindex_v1_reader as v1  # noqa: E402
import publish_index  # noqa: E402

from form.modules import lockindex  # noqa: E402

REPO = "kaizensx/form-studio-modules"
LOCKS = {t: json.dumps({"schema": 2, "tag": t, "files": []}).encode() for t in ("modules-1.0.0", "modules-1.1.0")}
RELEASES = [{"tag_name": "modules-1.1.0", "published_at": "2026-11-28T19:26:07Z"},
            {"tag_name": "modules-1.0.0", "published_at": "2026-11-28T17:00:50Z"}]


def build(old=None, ranges=None, releases=RELEASES, locks=LOCKS):
    return publish_index.build(REPO, old, ranges or {}, releases, lambda t: locks[t])


class Build(unittest.TestCase):
    def test_every_tag_with_its_range_hash_size_and_date(self):
        idx, bad = build()
        self.assertEqual(bad, [])
        self.assertEqual(idx["schema"], 1)
        by = {e["tag"]: e for e in idx["locks"]}
        self.assertEqual([e["tag"] for e in idx["locks"]], ["modules-1.0.0", "modules-1.1.0"])
        self.assertEqual(by["modules-1.1.0"]["app"], ">=1.2.0")
        self.assertEqual(by["modules-1.0.0"]["app"], "<0")                 # no release ships it
        self.assertEqual(by["modules-1.1.0"]["sha256"], hashlib.sha256(LOCKS["modules-1.1.0"]).hexdigest())
        self.assertEqual(by["modules-1.1.0"]["size"], len(LOCKS["modules-1.1.0"]))
        self.assertEqual(by["modules-1.1.0"]["date"], "2026-11-28T19:26:07Z")
        self.assertEqual(by["modules-1.1.0"]["url"],
                         f"https://github.com/{REPO}/releases/download/modules-1.1.0/lock.json")

    def test_a_new_tag_needs_its_range(self):
        rel = [{"tag_name": "modules-1.2.0", "published_at": "x"}, *RELEASES]
        locks = {**LOCKS, "modules-1.2.0": json.dumps({"tag": "modules-1.2.0"}).encode()}
        with mock.patch.object(publish_index, "default_range", side_effect=lambda t: publish_index.KNOWN.get(t, [None])[0]):
            _, bad = build(releases=rel, locks=locks)
            self.assertTrue(any("modules-1.2.0: which app versions" in b for b in bad))
            idx, bad = build(ranges={"modules-1.2.0": ">=1.3.0"}, releases=rel, locks=locks)
        self.assertEqual(bad, [])
        self.assertEqual(idx["locks"][-1]["app"], ">=1.3.0")

    def test_the_shipped_lock_defaults_to_this_version(self):
        with mock.patch.object(publish_index, "__version__", "1.3.0-dev"), \
                mock.patch.object(publish_index.Path, "read_text", return_value='{"tag": "modules-1.2.0"}'):
            self.assertEqual(publish_index.default_range("modules-1.2.0"), ">=1.3.0")
            self.assertIsNone(publish_index.default_range("modules-9.9.9"))

    def test_a_lock_that_names_another_tag_is_refused(self):
        _, bad = build(locks={**LOCKS, "modules-1.1.0": b'{"tag": "modules-1.0.0"}'})
        self.assertTrue(any("names 'modules-1.0.0'" in b for b in bad))

    def test_add_only(self):
        old, _ = build()
        again, bad = build(old=old)
        self.assertEqual(bad, [])
        self.assertEqual(again["locks"], old["locks"])                       # nothing new: nothing changes
        # a published entry keeps its range and hash, even when the defaults change later
        with mock.patch.dict(publish_index.KNOWN, {"modules-1.1.0": (">=1.1.0", "")}):
            kept, _ = build(old=old)
        self.assertEqual(kept["locks"][1]["app"], ">=1.2.0")
        changed = json.loads(json.dumps(old))
        changed["locks"][1]["sha256"] = "0" * 64
        self.assertTrue(lockindex.add_only(old, changed))
        dropped = {**old, "locks": old["locks"][:1]}
        self.assertEqual(lockindex.add_only(old, dropped), ["modules-1.1.0: would be removed"])
        extra = json.loads(json.dumps(old))
        extra["locks"][1]["notes_url"] = "x"                                # a new field is fine
        self.assertEqual(lockindex.add_only(old, extra), [])

    def test_unsafe_indexes_are_refused(self):
        self.assertIn("modules-1.1.0: no app range (an empty range would hold every app version)",
                      lockindex.problems({"schema": 1, "locks": [{"tag": "modules-1.1.0", "app": "", "sha256": "a" * 64}]}))
        self.assertTrue(lockindex.problems({"schema": 2, "locks": []}))
        self.assertTrue(lockindex.problems({"schema": 1, "locks": [{"tag": "modules-1.1.0", "app": "1.2", "sha256": "a" * 64}]}))
        self.assertTrue(v1.matches("1.2.0", ""))          # why: the first reader takes an empty range as every version

    def test_the_url_is_the_index_branch(self):
        self.assertEqual(lockindex.index_url(), f"https://raw.githubusercontent.com/{REPO}/index/index.json")


class Readers(unittest.TestCase):
    """The index this builds, read by today's reader and the first one."""

    def setUp(self):
        idx, _ = build()
        self.idx = json.loads(json.dumps({**idx, "locks": [{**e, "future_field": {"x": 1}} for e in idx["locks"]],
                                          "future_top": [1]}))                 # fields neither reader knows

    def test_both_readers_agree(self):
        for app, want in [("1.2.0-dev", "modules-1.1.0"), ("1.2.0", "modules-1.1.0"), ("1.2.0-preview.1", "modules-1.1.0"),
                          ("1.3.0", "modules-1.1.0"), ("1.1.0", None), ("1.0.0", None), ("12.3.0", "modules-1.1.0")]:
            for reader in (v1, lockindex):
                got = reader.choose(self.idx, app)
                self.assertEqual(got and got["tag"], want, (reader.__name__, app))

    def test_modules_1_0_0_is_never_chosen(self):
        self.assertFalse(any(v1.matches(v, "<0") for v in ("0.0.1", "1.0.0", "1.1.0", "1.2.0-dev", "99.0.0")))

    def test_this_version_is_up_to_date_against_the_index(self):
        from form.modules import lock
        with mock.patch.object(lockindex, "read_index", return_value=self.idx), \
                mock.patch.object(lock, "read_bundled", return_value={"tag": "modules-1.1.0"}), \
                mock.patch.object(lock, "load", return_value={"tag": "modules-1.1.0"}), \
                mock.patch.object(lockindex, "accepted", return_value=None):
            c = lockindex.check({}, app_version="1.2.0-dev")
        self.assertEqual((c["state"], c["serves"], c["offered"], c["changes"]), ("up to date", "modules-1.1.0", None, []))
        with mock.patch.object(lockindex, "read_index", return_value=None), \
                mock.patch.object(lock, "read_bundled", return_value={"tag": "modules-1.1.0"}), \
                mock.patch.object(lock, "load", return_value={"tag": "modules-1.1.0"}), \
                mock.patch.object(lockindex, "accepted", return_value=None):
            self.assertEqual(lockindex.check({}, app_version="1.2.0-dev")["state"], "unknown")   # offline: unknown


if __name__ == "__main__":
    unittest.main()
