"""The Discord redesign's pure parts, with no network: the message counts (audit.py), the plan of what happens to each
channel and its confirmation code (redesign.py), what a wipe deletes, and the token scrub (scrub.py)."""
from __future__ import annotations

import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1] / "scripts" / "discord"
sys.path.insert(0, str(HERE))
import audit as A  # noqa: E402
import export_config  # noqa: E402
import feed as F  # noqa: E402
import redesign as R  # noqa: E402
import scrub  # noqa: E402
import server as S  # noqa: E402

BOT, OWNER = "900", "800"
NOW = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)


def snowflake(when: datetime) -> str:
    return str((int(when.timestamp() * 1000) - 1420070400000) << 22)


def msg(author, kind=0, bot=False, when=NOW, webhook=None):
    return {"id": snowflake(when), "type": kind, "timestamp": when.isoformat(), "webhook_id": webhook,
            "author": {"id": author, "bot": bot}}


def live_server():
    """The server as it was before the redesign: the old names, #roles, an archive."""
    n = iter(range(1, 1000))
    out = []

    def add(name, type_, parent=None):
        c = {"id": str(next(n)), "name": name, "type": type_, "parent_id": parent}
        out.append(c)
        return c["id"]
    start = add("START HERE", S.CATEGORY)
    for name, t in (("welcome", S.TEXT), ("rules", S.TEXT), ("guides", S.FORUM), ("roles", S.TEXT)):
        add(name, t, start)
    com = add("COMMUNITY", S.CATEGORY)
    for name, t in (("general", S.TEXT), ("show-and-tell", S.FORUM), ("help", S.FORUM), ("ideas", S.FORUM),
                    ("weekly-challenge", S.FORUM), ("Lounge", S.VOICE)):
        add(name, t, com)
    build = add("BUILD", S.CATEGORY)
    for name in ("agents-and-models", "mesh-to-cad", "game-assets", "printing"):
        add(name, S.TEXT, build)
    proj = add("PROJECT", S.CATEGORY)
    for name, t in (("announcements", S.NEWS), ("releases", S.TEXT), ("github", S.TEXT), ("contributing", S.TEXT)):
        add(name, t, proj)
    staff = add("STAFF", S.CATEGORY)
    add("mod-log", S.TEXT, staff)
    arch = add("ARCHIVE", S.CATEGORY)
    add("archive-ci", S.TEXT, arch)
    return out


def by_name(rows):
    return {r["name"]: r for r in rows}


class AuditTest(unittest.TestCase):
    def test_messages_are_counted_by_who_wrote_them(self):
        msgs = [msg(BOT, bot=True), msg(BOT, bot=True), msg(OWNER), msg("u1"), msg("u1", kind=19), msg("u2"),
                msg("u3", kind=7), msg("other-bot", bot=True), msg("hook", webhook="w")]
        t = A.tally(msgs, BOT, OWNER)
        self.assertEqual((t["bot"], t["owner"], t["members"], t["system"], t["apps"], t["total"]), (2, 1, 3, 1, 2, 9))
        self.assertEqual(t["authors"], 2)
        self.assertEqual(t["newest"], "2026-12-02")

    def test_the_table_folds_forum_posts_into_their_forum(self):
        audit = {"rows": [{"id": "1", "name": "help", "category": "SUPPORT", "thread": False, **A.tally([], BOT, OWNER)},
                          {"id": "2", "name": "Install | fails", "thread": True, "parent_id": "1",
                           **A.tally([msg("u1"), msg(BOT, bot=True)], BOT, OWNER)}]}
        audit["totals"] = A.totals(audit["rows"])
        md = A.table(audit)
        self.assertIn("**SUPPORT › #help (1 posts)** | 1 | 0 | 1 | 1 (1)", md)
        self.assertIn("| **All** | **1** | **0** | **1** | **1** |", md)


class PlanTest(unittest.TestCase):
    def test_the_old_server_maps_onto_the_new_layout(self):
        rows = by_name(R.plan(live_server()))
        self.assertEqual(rows["welcome"]["action"], "keep")                  # the invite points at it
        self.assertEqual((rows["ideas"]["action"], rows["ideas"]["to"]), ("rename", "feature-requests"))
        self.assertEqual((rows["contributing"]["action"], rows["contributing"]["to"]), ("rename", "development"))
        self.assertEqual((rows["PROJECT"]["action"], rows["PROJECT"]["to"]), ("rename", "DEVELOPMENT"))
        self.assertEqual(rows["releases"]["action"], "move")                 # PROJECT › releases -> NEWS › releases
        for gone in ("roles", "ARCHIVE", "archive-ci"):
            self.assertEqual(rows[gone]["action"], "delete", gone)
        created = {r["to"] for r in R.plan(live_server()) if r["action"] == "create"}
        self.assertEqual(created, {"NEWS", "SUPPORT", "stats", "off-topic", "bug-reports", "cad-bench"})

    def test_recreate_keeps_only_the_three_channels_that_must_stay(self):
        rows = R.plan(live_server(), recreate=True)
        kept = {r["name"] for r in rows if r["action"] in ("keep", "rename", "move") and r["type"] != S.CATEGORY}
        self.assertEqual(kept, {"welcome", "rules", "mod-log"})
        self.assertEqual(by_name(rows)["general"]["action"], "recreate")

    def test_a_plan_never_deletes_welcome(self):
        live = live_server()
        next(c for c in live if c["name"] == "welcome")["type"] = S.FORUM     # wrong type would mean "replace"
        with self.assertRaises(ValueError):
            R.plan(live)

    def counts(self, members_in_general=0):
        live = live_server()
        gen = next(c for c in live if c["name"] == "general")
        msgs = [msg(BOT, bot=True)] * 3 + [msg(OWNER)] * 2 + [msg("u1")] * members_in_general
        return live, {"rows": [{"id": gen["id"], "name": "general", "thread": False, **A.tally(msgs, BOT, OWNER)}]}

    def test_counts_and_the_confirmation_code(self):
        live, audit = self.counts()
        rows = by_name(R.with_counts(R.plan(live), audit, "bot-owner"))
        self.assertEqual((rows["general"]["lose"], rows["general"]["lose_members"]), (5, 0))
        rows_all = R.with_counts(R.plan(live, recreate=True), audit, "all")
        self.assertEqual(by_name(rows_all)["general"]["lose"], 5)
        code = R.digest(rows_all, "all")
        self.assertEqual(code, R.digest(R.with_counts(R.plan(live, recreate=True), audit, "all"), "all"))
        live2, audit2 = self.counts(members_in_general=1)                    # someone wrote since the plan
        self.assertNotEqual(code, R.digest(R.with_counts(R.plan(live2, recreate=True), audit2, "all"), "all"))
        self.assertNotEqual(code, R.digest(rows_all, "bot-owner"))
        report = R.report(rows_all, "all", "100", True)
        self.assertIn(f"confirm `REDESIGN-100-{code}`", report)
        self.assertIn("of which 0 by other members", report)

    def test_apply_stops_when_members_wrote_and_without_the_code(self):
        live, audit = self.counts(members_in_general=2)
        audit.update(bot_id=BOT, owner_id=OWNER, totals=A.totals(audit["rows"]))
        calls = []

        def fake(method, path, body=None, **kw):
            calls.append((method, path))
            return live if path.endswith("/channels") else {}
        with mock.patch.object(R.d, "call", side_effect=fake), mock.patch("builtins.print"):
            with self.assertRaisesRegex(SystemExit, "2 messages by other members"):
                R.apply("100", audit, "all", "anything", recreate=True, no_members=True)
            live, audit = self.counts()
            audit.update(bot_id=BOT, owner_id=OWNER, totals=A.totals(audit["rows"]))
            with self.assertRaisesRegex(SystemExit, "does not match"):
                R.apply("100", audit, "all", "REDESIGN-100-wrong", recreate=True, no_members=True)
        self.assertEqual([c for c in calls if c[0] != "GET"], [], "nothing was changed")


class WipeTest(unittest.TestCase):
    def test_what_a_wipe_deletes(self):
        msgs = [msg(BOT, bot=True), msg(OWNER), msg("u1"), msg("u2", kind=7)]
        self.assertEqual(len(R.doomed(msgs, "bot-owner", BOT, OWNER)), 2)
        self.assertEqual(len(R.doomed(msgs, "all", BOT, OWNER)), 4)
        self.assertEqual(R.thread_fate({"members": 0, "bot": 3}, "bot-owner"), "delete")
        self.assertEqual(R.thread_fate({"members": 2, "bot": 1}, "bot-owner"), "prune")
        self.assertEqual(R.thread_fate({"members": 2, "bot": 0, "owner": 0}, "bot-owner"), "keep")
        self.assertEqual(R.thread_fate({"members": 2}, "all"), "delete")

    def test_young_messages_are_bulk_deleted_and_old_ones_one_by_one(self):
        young = [str(int(snowflake(NOW - timedelta(hours=1))) + i) for i in range(101)]
        old = [snowflake(NOW - timedelta(days=30))]
        groups, single = R.batches(young + old, NOW)
        self.assertEqual([len(g) for g in groups], [100])
        self.assertEqual(sorted(single), sorted(young[100:] + old))           # a group of one goes one by one


class FeedTest(unittest.TestCase):
    def feed(self):
        rel = lambda tag, pre=False, n=5: {"tag_name": tag, "name": f"Form Studio {tag[1:]}", "prerelease": pre,  # noqa: E731
                                            "published_at": "2026-12-02T09:00:00Z", "html_url": f"https://x/{tag}",
                                            "body": "<!-- x -->## What is new\n![p](a.png)\n- STEP export", "assets": [{"download_count": n}]}
        runs = {"Tests": {"main": {"conclusion": "success", "html_url": "u", "updated_at": "2026-12-02T10:11:12Z",
                                   "head_sha": "abcdef123"}, "dev": None}}
        issues = [{"number": 4, "title": "Crash", "state": "open", "labels": [{"name": "bug"}]},
                  {"number": 5, "title": "A pull request", "state": "open", "labels": [], "pull_request": {}}]
        return F.build_feed({"stargazers_count": 42, "forks_count": 3}, [rel("v1.1.0-rc1", True, 7), rel("v1.0.0")],
                            runs, issues, "2026-12-02T10:30:00+00:00")

    def test_the_feed_keeps_the_stable_release_and_public_numbers_only(self):
        f = self.feed()
        self.assertEqual(f["release"]["tag"], "v1.0.0")                     # never a pre-release
        self.assertEqual(f["downloads"], 12)
        self.assertNotIn("<!--", f["release"]["notes"])
        self.assertNotIn("![", f["release"]["notes"])
        self.assertEqual(f["issues"], [[4, "Crash", "open", ["bug"]]])       # pull requests left out
        self.assertEqual(f["runs"]["Tests"], {"main": {"conclusion": "success", "url": "u", "at": "2026-12-02 10:11",
                                                       "sha": "abcdef1"}})

    def test_stats_and_the_issue_a_member_asked_for(self):
        text = F.stats_text(self.feed(), 17)
        self.assertIn("**GitHub stars:** 42", text)
        self.assertIn("17 members", text)
        self.assertIn("github.com/sponsors/kaizensx", text)
        self.assertLessEqual(len(text), 2000)
        self.assertNotRegex(text, r"(?m)^>")
        pay = F.issue_payload({"title": "Export fails", "body": "Hi <@123> it fails", "link": "https://discord.com/channels/1/2"})
        self.assertEqual(pay["title"], "Export fails")
        self.assertNotIn("<@123>", pay["body"])
        self.assertIn("with the author's consent: https://discord.com/channels/1/2", pay["body"])
        self.assertEqual(pay["labels"], [F.ISSUE_LABEL])


class DataTest(unittest.TestCase):
    def test_the_worker_data_comes_from_the_repository(self):
        data = export_config.data()
        self.assertGreater(len(data["tools"]), 100)
        self.assertIn("create_design", {t[0] for t in data["tools"]})
        ids = {r["id"] for r in data["recipes"]}
        self.assertIn("device_stand", ids)
        stand = next(r for r in data["recipes"] if r["id"] == "device_stand")
        self.assertEqual(stand["params"][0][:5], ["device_thickness", "Device thickness", 9.5, 5, 25])
        self.assertTrue(all(len(row) == 4 and row[2].startswith("https://github.com/") for row in data["docs"]))
        self.assertEqual(export_config.slug("Agents and MCP: Claude Code"), "agents-and-mcp-claude-code")
        self.assertLess(len(json.dumps(data)), 900_000)                     # well inside a worker's size


class ScrubTest(unittest.TestCase):
    def test_tokens_never_reach_an_artifact(self):
        fake = "M" + "a" * 25 + ".abcdef." + "b" * 30
        data = {"webhooks": [{"id": "1", "token": "secret-webhook-token", "url":
                              "https://discord.com/api/webhooks/123/abcDEF_-x"}], "note": f"Bot {fake}", "n": 3}
        with mock.patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "plain-token-value"}):
            out = json.dumps(scrub.scrub(data, scrub.secrets_from_env() + ["plain-token-value"]))
        for secret in ("secret-webhook-token", "abcDEF_-x", fake):
            self.assertNotIn(secret, out)
        self.assertIn('"n": 3', out)
        self.assertEqual(scrub.scrub_text("x plain-token-value y", ["plain-token-value"]), "x [redacted] y")


if __name__ == "__main__":
    unittest.main()
