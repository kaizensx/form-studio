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
import snapshot  # noqa: E402

import re  # noqa: E402
import socket  # noqa: E402
import stat  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
import urllib.error  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# The apply tests run as the owner whoever triggered CI (a Dependabot or a contributor's pull request): only
# test_only_the_owner_applies_a_redesign looks at the actor, and it sets its own environment.
_OWNER_RUN = mock.patch.dict(os.environ, {"GITHUB_ACTOR": "kaizensx", "GITHUB_TRIGGERING_ACTOR": "kaizensx"})


def setUpModule():
    _OWNER_RUN.start()


def tearDownModule():
    _OWNER_RUN.stop()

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
        self.assertNotEqual(code, R.digest(rows_all, "all", 1234))           # a code is bound to its plan's time
        live2, audit2 = self.counts(members_in_general=1)                    # someone wrote since the plan
        self.assertNotEqual(code, R.digest(R.with_counts(R.plan(live2, recreate=True), audit2, "all"), "all"))
        self.assertNotEqual(code, R.digest(rows_all, "bot-owner"))
        report = R.report(rows_all, "all", "100", True, R.code_for(rows_all, "all", "100", 1234))
        self.assertIn(f"confirm `REDESIGN-100-1234-{R.digest(rows_all, 'all', 1234)}`", report)
        self.assertNotIn("REDESIGN-", R.report(rows_all, "all", "100", True))     # no code unless asked
        self.assertIn("of which 0 by other members", report)

    def test_apply_stops_when_members_wrote_and_without_the_code(self):
        live, audit = self.counts(members_in_general=2)
        audit.update(bot_id=BOT, owner_id=OWNER, totals=A.totals(audit["rows"]), errors=[])
        calls = []

        def fake(method, path, body=None, **kw):
            calls.append((method, path))
            return live if path.endswith("/channels") else {}
        with mock.patch.object(R.d, "call", side_effect=fake), mock.patch("builtins.print"):
            with self.assertRaisesRegex(SystemExit, "2 messages by other members"):
                R.apply("100", audit, "all", "anything", recreate=True, no_members=True)
            live, audit = self.counts()
            audit.update(bot_id=BOT, owner_id=OWNER, totals=A.totals(audit["rows"]), errors=[])
            with self.assertRaisesRegex(SystemExit, "not a code"):
                R.apply("100", audit, "all", "REDESIGN-100-wrong", recreate=True, no_members=True)
        self.assertEqual([c for c in calls if c[0] != "GET"], [], "nothing was changed")


def audit_of(live, rows=None, errors=None):
    audit = {"rows": rows or [], "bot_id": BOT, "owner_id": OWNER, "errors": [] if errors is None else errors}
    audit["totals"] = A.totals(audit["rows"])
    return audit


class FailClosedTest(unittest.TestCase):
    """redesign-apply never deletes on a count it cannot trust, a stale or wrong code, or for anyone but the owner."""

    def fake(self, live, calls, guild=None, invite=None):
        def call(method, path, body=None, **kw):
            calls.append((method, path))
            if path.endswith("/channels"):
                return live
            if path == "/guilds/100":
                return guild or {}
            if path.startswith("/invites/"):
                return invite or {}
            return {}
        return call

    def test_a_count_that_stopped_early_is_an_error_not_a_smaller_number(self):
        pages = [[{"id": str(1000 - i), "author": {"id": "u1"}} for i in range(100)]]

        def call(method, path, body=None, **kw):
            if "before=" in path:
                raise R.d.DiscordError("GET: HTTP 500: down")
            return pages[0]
        with mock.patch.object(A.d, "call", side_effect=call):
            with self.assertRaisesRegex(A.d.DiscordError, "stopped early after 100"):
                A.all_messages("5")

    def test_a_failed_thread_listing_and_media_channels_are_seen(self):
        chans = [{"id": "1", "name": "gallery", "type": 16}, {"id": "2", "name": "general", "type": 0}]

        def call(method, path, body=None, **kw):
            if path.endswith("/threads/active"):
                return {"threads": []}
            if path.startswith("/channels/1/threads/archived/public"):
                return {"threads": [{"id": "t1", "name": "a post", "parent_id": "1", "type": 11}], "has_more": False}
            if "archived/private" in path:
                raise A.d.DiscordError("GET: HTTP 403: Missing Access")
            return {"threads": []}
        errors = []
        with mock.patch.object(A.d, "call", side_effect=call):
            found = A.threads_of("100", chans, errors)
        self.assertEqual([t["id"] for t in found], ["t1"])                   # a media channel's posts are counted
        self.assertEqual({e["channel"] for e in errors}, {"1", "2"})
        self.assertIn(16, A.TEXTLIKE)
        self.assertTrue(A.incomplete({"rows": [], "errors": errors}))

    def test_apply_refuses_an_audit_that_is_not_complete(self):
        live = live_server()
        gen = next(c for c in live if c["name"] == "general")
        for audit in (audit_of(live, [{"id": gen["id"], "name": "general", "thread": False, **A.tally([], BOT, OWNER),
                                       "error": "stopped early after 300 messages"}]),
                      audit_of(live, errors=[{"channel": gen["id"], "kind": "archived private threads", "error": "403"}]),
                      {k: v for k, v in audit_of(live).items() if k != "errors"}):
            calls = []
            with mock.patch.object(R.d, "call", side_effect=self.fake(live, calls)), mock.patch("builtins.print"):
                with self.assertRaisesRegex(SystemExit, "not complete"):
                    R.apply("100", audit, "all", "x", recreate=True)
            self.assertEqual(calls, [], "nothing was even read")

    def test_a_wrong_or_stale_code_is_refused_without_showing_the_right_one(self):
        live = live_server()
        audit = audit_of(live)
        rows = R.with_counts(R.plan(live, recreate=True), audit, "all")
        now = 1_800_000_000
        good = R.code_for(rows, "all", "100", now - 60)
        self.assertIsNone(R.check_code(good, rows, "all", "100", now))
        self.assertRegex(R.check_code(R.code_for(rows, "all", "100", now - 25 * 3600), rows, "all", "100", now), "expired")
        self.assertRegex(R.check_code(R.code_for(rows, "all", "100", now + 3600), rows, "all", "100", now), "future")
        self.assertRegex(R.check_code(good[:-1] + "0", rows, "all", "100", now), "does not match")
        self.assertRegex(R.check_code(good.replace("-100-", "-101-"), rows, "all", "100", now), "not a code")
        calls, printed = [], []
        with mock.patch.object(R.d, "call", side_effect=self.fake(live, calls)), \
                mock.patch("builtins.print", side_effect=lambda *a, **k: printed.append(" ".join(map(str, a)))):
            with self.assertRaises(SystemExit) as cm:
                R.apply("100", audit, "all", good[:-1] + "0", recreate=True, now=now)
        shown = str(cm.exception) + "\n".join(printed)
        self.assertNotIn(good, shown)
        self.assertNotIn(good.rsplit("-", 1)[1], shown)
        self.assertNotIn("REDESIGN-100-", shown)
        self.assertEqual([c for c in calls if c[0] != "GET"], [])

    def test_only_the_owner_applies_a_redesign(self):
        self.assertIsNone(R.check_actor({}))                                  # by hand, outside Actions
        actions = {"GITHUB_ACTIONS": "true"}
        self.assertIsNone(R.check_actor({**actions, "GITHUB_ACTOR": "kaizensx", "GITHUB_TRIGGERING_ACTOR": "kaizensx"}))
        for who in ({"GITHUB_ACTOR": "someone"}, {"GITHUB_ACTOR": "kaizensx", "GITHUB_TRIGGERING_ACTOR": "someone"},
                    {"GITHUB_ACTOR": "kaizensx"}):
            self.assertRegex(R.check_actor({**actions, **who}), "only kaizensx")
        calls = []
        with mock.patch.dict(os.environ, {**actions, "GITHUB_ACTOR": "someone", "GITHUB_TRIGGERING_ACTOR": "someone"}), \
                mock.patch.object(R.d, "call", side_effect=self.fake(live_server(), calls)):
            with self.assertRaisesRegex(SystemExit, "only kaizensx"):
                R.apply("100", audit_of([]), "all", "x")
        self.assertEqual(calls, [])

    def test_welcome_rules_and_mod_log_are_protected_by_id(self):
        live = live_server()
        welcome = next(c for c in live if c["name"] == "welcome")
        welcome["name"] = "hello-old"                                         # renamed by hand: still the invite's channel
        rules = next(c for c in live if c["name"] == "rules")
        protect = {"welcome": welcome["id"], "rules": rules["id"]}
        rows = by_name(R.plan(live, recreate=True, protect=protect))
        self.assertEqual((rows["hello-old"]["action"], rows["hello-old"]["to"]), ("rename", "welcome"))
        self.assertEqual(rows["rules"]["action"], "keep")
        guides = next(c for c in live if c["name"] == "guides")              # the rules channel is now a forum
        with self.assertRaisesRegex(ValueError, "must stay"):                  # it would be made again: refused
            R.plan(live, recreate=True, protect={"welcome": welcome["id"], "rules": guides["id"]})
        calls = []
        with mock.patch.object(R.d, "call", side_effect=self.fake(
                live, calls, guild={"rules_channel_id": rules["id"], "public_updates_channel_id": "x"},
                invite={"channel": {"id": welcome["id"]}})):
            self.assertEqual(R.protected("100"), {"rules": rules["id"], "mod-log": "x", "welcome": welcome["id"]})

    def test_a_failure_half_way_stops_safely_and_says_what_was_done(self):
        live = live_server()
        audit = audit_of(live)
        rows = R.with_counts(R.plan(live), audit, "bot-owner")
        now = time.time()
        code = R.code_for(rows, "bot-owner", "100", int(now))
        calls = []

        def call(method, path, body=None, **kw):
            calls.append((method, path))
            if method == "DELETE" and len([c for c in calls if c[0] == "DELETE"]) == 2:
                raise R.d.DiscordError("DELETE: no answer from Discord (TimeoutError)")
            if method == "GET" and "/messages" in path:
                raise R.d.DiscordError("GET: no answer from Discord (URLError)")
            return self.fake(live, [])(method, path, body)
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state.json"
            with mock.patch.object(R.d, "call", side_effect=call), mock.patch("builtins.print"):
                with self.assertRaisesRegex(SystemExit, r"stopped safely after (\d+) steps") as cm:
                    R.apply("100", audit, "bot-owner", code, now=now, state_file=str(state))
            done = json.loads(state.read_text())
            n = int(re.search(r"after (\d+) steps", str(cm.exception)).group(1))
            self.assertEqual(len(done["done"]), n)
            self.assertTrue(all(x.startswith("deleted #") for x in done["done"]))
            self.assertIn("URLError", done["stopped"])
            self.assertNotIn("ran the server setup", done["done"])


class NetworkTest(unittest.TestCase):
    def test_lost_connections_are_retried_and_end_as_a_discord_error(self):
        attempts = []

        def urlopen(req, timeout=None):
            attempts.append(req.get_method())
            raise urllib.error.URLError(ConnectionResetError("reset"))
        with mock.patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "x" * 30}), \
                mock.patch.object(R.d.urllib.request, "urlopen", side_effect=urlopen), mock.patch.object(R.d.time, "sleep"):
            with self.assertRaisesRegex(R.d.DiscordError, "no answer from Discord"):
                R.d.call("GET", "/x")
            self.assertEqual(len(attempts), R.d.NET_TRIES)
            attempts.clear()

            def timeout(req, timeout=None):
                attempts.append(req.get_method())
                raise socket.timeout("timed out")
            with mock.patch.object(R.d.urllib.request, "urlopen", side_effect=timeout):
                with self.assertRaises(R.d.DiscordError):
                    R.d.call("POST", "/channels/1/messages", {"content": "x"})
            self.assertEqual(attempts, ["POST"], "a POST that timed out is not sent twice")

    def test_a_retry_that_then_answers_succeeds(self):
        n = []

        class Ok:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"ok": true}'

        def urlopen(req, timeout=None):
            n.append(1)
            if len(n) == 1:
                raise TimeoutError("slow")
            return Ok()
        with mock.patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "x" * 30}), \
                mock.patch.object(R.d.urllib.request, "urlopen", side_effect=urlopen), mock.patch.object(R.d.time, "sleep"):
            self.assertEqual(R.d.call("GET", "/x"), {"ok": True})


class SnapshotTest(unittest.TestCase):
    def raw(self):
        everyone_hidden = [{"id": "100", "type": 0, "deny": "1024", "allow": "0"}]
        member_ow = {"id": "555000111", "type": 1, "allow": "1024", "deny": "0"}
        msg_ = {"id": "1", "author": {"id": "u7", "username": "alice", "global_name": "Alice"}, "content": "my secret plan",
                "timestamp": "2026-12-01T00:00:00Z", "attachments": [{"filename": "passport.png"}], "embeds": [],
                "mentions": [{"id": "u8", "username": "bob"}]}
        return {
            "taken": "t", "bot": {"id": BOT, "username": "Form Studio"},
            "guild": {"id": "100", "name": "Form Studio", "owner_id": "u-owner", "vanity_url_code": "abc"},
            "bot_member": {"user": {"id": BOT, "username": "Form Studio"}, "roles": ["r1"], "nick": None},
            "roles": [{"id": "r1", "name": "Maintainer", "permissions": "8"}],
            "channels": [{"id": "c1", "name": "general", "type": 0, "topic": "hi", "permission_overwrites": [member_ow]},
                         {"id": "c2", "name": "mod-log", "type": 0, "topic": "reports about @carol",
                          "permission_overwrites": everyone_hidden},
                         {"id": "c3", "name": "STAFF", "type": 4, "permission_overwrites": everyone_hidden},
                         {"id": "c4", "name": "staff-chat", "type": 0, "parent_id": "c3", "permission_overwrites": []}],
            "active_threads": {"threads": [{"id": "t1", "name": "My private trouble", "parent_id": "c1", "owner_id": "u7"},
                                           {"id": "t2", "name": "Ban list", "parent_id": "c2", "owner_id": BOT}]},
            "onboarding": {"prompts": []}, "rules_screening": {"form_fields": []},
            "automod": [{"id": "a1", "name": "Slurs", "trigger_type": 1, "creator_id": "u-owner", "enabled": True,
                         "trigger_metadata": {"keyword_filter": ["badword"], "regex_patterns": ["sec(ret)?"]},
                         "actions": [{"type": 1, "metadata": {}}]}],
            "events": [{"id": "e1", "name": "Challenge", "creator": {"username": "alice"}, "creator_id": "u7"}],
            "invites": [{"code": "zzz111", "inviter": {"id": "u7", "username": "alice"}}],
            "emojis": [{"id": "em", "name": "logo", "user": {"username": "alice"}}], "stickers": [],
            "webhooks": [{"id": "w1", "type": 1, "channel_id": "c1", "token": "tok", "user": {"username": "alice"},
                          "url": "https://discord.com/api/webhooks/1/tok"}],
            "integrations": [{"type": "twitch", "enabled": True, "account": {"name": "alice-stream"},
                              "user": {"username": "alice"}}],
            "posts": {"c1": [msg_], "c2": [msg_]},
            "forum_posts": {"t1": [msg_]},
        }

    def test_a_snapshot_keeps_structure_and_nothing_about_people(self):
        snap = snapshot.strip(self.raw(), "100")
        out = json.dumps(snap)
        for private in ("my secret plan", "alice", "Alice", "passport", "bob", "u7", "u8", "555000111", "zzz111",
                        "badword", "sec(ret)", "alice-stream", "u-owner", "My private trouble", "reports about",
                        "staff-chat", "Ban list", "\"abc\"", "tok"):
            self.assertNotIn(private, out, private)
        self.assertEqual(snap["invites"], 1)
        self.assertEqual(snap["posts"]["c1"][0]["chars"], len("my secret plan"))
        self.assertNotIn("c2", snap["posts"])                                  # hidden from @everyone: not read
        hidden = {c["id"]: c for c in snap["channels"] if c.get("hidden")}
        self.assertEqual(set(hidden), {"c2", "c3", "c4"})
        self.assertEqual(snap["channels"][0]["member_overwrites"], 1)
        self.assertEqual(snap["automod"][0]["name"], "Slurs")
        self.assertEqual([t["id"] for t in snap["active_threads"]], ["t1"])

    def test_the_workflow_uploads_only_what_was_scrubbed(self):
        wf = (ROOT / ".github/workflows/discord.yml").read_text(encoding="utf-8")
        self.assertIn("id: scrub", wf)
        upload = wf.split("actions/upload-artifact")[1].split("\n\n")[0]
        self.assertIn("steps.scrub.outcome == 'success'", upload)


class ScrubFailClosedTest(unittest.TestCase):
    def test_a_read_only_file_is_still_scrubbed(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "discord-x.json"
            f.write_text(json.dumps({"webhook": {"token": "secret-token-value"}}))
            f.chmod(stat.S_IRUSR)
            self.assertEqual(scrub.main([str(f)]), 0)
            self.assertNotIn("secret-token-value", f.read_text())

    def test_a_file_that_cannot_be_rewritten_is_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "discord-x.json"
            f.write_text(json.dumps({"token": "secret-token-value"}))
            with mock.patch.object(scrub, "_rewrite", side_effect=PermissionError("read-only")), \
                    mock.patch("builtins.print"):
                self.assertEqual(scrub.main([str(f)]), 0)
            self.assertFalse(f.exists())
            f.write_text(json.dumps({"token": "secret-token-value"}))
            with mock.patch.object(scrub, "_rewrite", side_effect=PermissionError("read-only")), \
                    mock.patch.object(Path, "unlink", side_effect=PermissionError("no")), mock.patch("builtins.print"):
                self.assertEqual(scrub.main([str(f)]), 1)                   # neither scrubbed nor deleted: fails


class WorkflowTest(unittest.TestCase):
    def test_event_posts_are_never_dropped_and_server_changes_share_one_group(self):
        wf = (ROOT / ".github/workflows/discord.yml").read_text(encoding="utf-8")
        group = wf.split("concurrency:", 1)[1].split("jobs:", 1)[0]
        self.assertIn("github.run_id", group)
        self.assertIn("'discord-server-change'", group)
        self.assertIn("startsWith(github.event.inputs.task, 'redesign-')", group)
        feed = wf.split("\n  feed:", 1)[1]
        self.assertIn("cancel-in-progress: false", feed.split("steps:")[0])
        self.assertNotIn("cancel-in-progress: true", wf)
        self.assertIn("github.triggering_actor != 'kaizensx'", wf)

    def test_the_bot_deploy_pins_wrangler_and_gives_tokens_only_to_steps(self):
        wf = (ROOT / ".github/workflows/discord-bot.yml").read_text(encoding="utf-8")
        self.assertNotRegex(wf, r"wrangler@4(?!\.\d+\.\d+)")
        self.assertIn("WRANGLER: wrangler@4.166.0", wf)
        job_env = wf.split("    env:", 1)[1].split("    steps:", 1)[0]
        self.assertNotIn("secrets.", job_env)
        deploy = wf.split("- name: Deploy", 1)[1].split("- name:", 1)[0]
        self.assertLess(deploy.index("secret put"), deploy.index("deploy\n"))


class IssueRequestTest(unittest.TestCase):
    class KV:
        def __init__(self, data):
            self.data = dict(data)

        def keys(self, prefix):
            return sorted(k for k in self.data if k.startswith(prefix))

        def get(self, k):
            return self.data.get(k)

        def put(self, k, v, ttl=None):
            self.data[k] = v

        def delete(self, k):
            self.data.pop(k, None)

    def test_nobody_is_pinged_and_no_other_issue_is_linked(self):
        pay = F.issue_payload({"title": "@octocat broke kaizensx/form-studio#1", "link": "l",
                               "body": "cc @someone @my-org/team see other/repo#12 and GH-3, mail a@b.c <@123>"})
        for bad in ("@octocat", "@someone", "@my-org/team", "other/repo#12", "form-studio#1", "GH-3", "<@123>"):
            self.assertNotIn(bad, pay["title"] + pay["body"], bad)
        self.assertIn("octocat", pay["title"])

    def test_caps_a_marker_before_the_post_and_one_failure_does_not_block(self):
        reqs = {f"issue-req:{t}": json.dumps({"thread": t, "user": "u1" if t < "t4" else f"u{t}", "title": t, "body": "b",
                                              "link": "l"}) for t in ("t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9")}
        kv = self.KV(reqs)
        posted = []

        def gh(method, path, body=None):
            self.assertEqual(kv.get(f"issue-pending:{body['title']}"), "2026-12-02", "the marker is written first")
            if body["title"] == "t5":
                raise urllib.error.HTTPError("u", 502, "bad gateway", {}, None)
            posted.append(body["title"])
            return {"number": len(posted), "title": body["title"], "html_url": "h"}
        fake_d = mock.MagicMock()
        fake_d.DiscordError = RuntimeError
        with mock.patch.object(F, "gh", side_effect=gh), mock.patch.dict(sys.modules, {"discord_api": fake_d}), \
                mock.patch("builtins.print"):
            out = F.process_issue_requests(kv, False, today="2026-12-02")
        self.assertEqual(out["failed"], 1)                                     # t5 failed, the queue went on
        self.assertEqual(posted, ["t1", "t2", "t3", "t4", "t6"])               # five a run: three for u1, then others
        self.assertEqual(out["opened"], 5)
        self.assertEqual(kv.get("issue-user:u1:2026-12-02"), "3")
        self.assertIn("issue-req:t7", kv.data)                                  # waits for the next run
        self.assertNotIn("issue-pending:t5", kv.data)                           # GitHub said no: tried again next run
        kv.data["issue-pending:t7"] = "2026-12-01"                              # a run that stopped after posting
        with mock.patch.object(F, "gh", side_effect=AssertionError("never posted twice")), \
                mock.patch.dict(sys.modules, {"discord_api": fake_d}), mock.patch("builtins.print"):
            out = F.process_issue_requests(kv, False, today="2026-12-02")
        self.assertEqual(out["skipped"], 1)
        self.assertNotIn("issue-req:t7", kv.data)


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
