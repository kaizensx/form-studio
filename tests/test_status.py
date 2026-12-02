"""docs/STATUS.md is the ledger of every branch (scripts/status.py writes its branch table from git). It must list
every remote branch this checkout knows, so a branch never goes unaccounted for; run scripts/status.py when it fails."""

import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import status  # noqa: E402


def _remote_branches() -> list[str]:
    try:
        return [b.split("/", 1)[1] for b in status.remote_branches()]
    except (OSError, subprocess.CalledProcessError):
        return []


class StatusLedger(unittest.TestCase):
    def setUp(self):
        self.text = status.STATUS.read_text(encoding="utf-8")

    def test_git_output_of_a_binary_file_is_read(self):
        """A branch that adds pictures: `git show base:icon.png` prints raw bytes, which must not stop the ledger."""
        try:
            r = status.git("show", "HEAD:form/app/assets/icon-16.png", check=False)
        except OSError:
            self.skipTest("no git")
        if r.returncode:
            self.skipTest("not a checkout with history")
        self.assertIsInstance(r.stdout, str)
        self.assertTrue(r.stdout.startswith("\ufffdPNG"))

    def test_markers(self):
        self.assertIn(status.START, self.text)
        self.assertIn(status.END, self.text)
        self.assertLess(self.text.index(status.START), self.text.index(status.END))

    def test_every_remote_branch_is_listed(self):
        if os.environ.get("CI"):
            self.skipTest("a CI checkout fetches only its own ref, not the remote's branches")
        branches = _remote_branches()
        if not branches:
            self.skipTest("no git, or no remote branches in this checkout")
        try:  # the branch under test itself joins the ledger when it is merged
            here = {status.out("rev-parse", "HEAD")}
            up = status.git("rev-parse", "--abbrev-ref", "@{upstream}", check=False).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            here, up = set(), ""
        branches = [b for b in branches if f"origin/{b}" != up and status.out("rev-parse", f"origin/{b}") not in here]
        block = self.text.split(status.START, 1)[1].split(status.END, 1)[0]
        listed = set(re.findall(r"^\| `([^`]+)` \|", block, re.M))
        missing = sorted(set(branches) - listed)
        self.assertFalse(missing, f"docs/STATUS.md does not list {missing}: run python scripts/status.py")

    def test_replace_keeps_the_hand_written_parts(self):
        text = f"head\n{status.START}\nold\n{status.END}\ntail\n"
        self.assertEqual(status.replace(text, "new"), f"head\n{status.START}\nnew\n{status.END}\ntail\n")

    def test_table_states(self):
        rows = [
            {"branch": "origin/a", "tip": "1", "date": "d", "subject": "s", "state": "merged", "at": "2", "on": "d"},
            {
                "branch": "origin/b",
                "tip": "1",
                "date": "d",
                "subject": "s|t",
                "state": "ahead",
                "ahead": "3",
                "unique": 2,
                "files": ["x.py"],
                "kept": (1, 4),
            },
        ]
        # table() names the base's head; feed it one this checkout has
        base = "HEAD"
        try:
            out = status.table(rows, base)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("no git")
        self.assertIn("| `a` | merged |", out)
        self.assertIn("would change `x.py`; 1 of 4 added lines stand in the base", out)
        self.assertNotIn("s|t", out)


if __name__ == "__main__":
    unittest.main()
