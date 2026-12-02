"""Count the messages on the Discord server, per channel and per forum post. Reads only; nothing changes.

    DISCORD_BOT_TOKEN=... DISCORD_GUILD_ID=... python scripts/discord/audit.py discord-audit.json

For every text, announcement and voice channel and every thread (forum and media posts, active and archived) it counts:
  bot      the Form Studio bot's messages
  owner    the server owner's messages
  members  everyone else's ordinary messages (what a wipe of "all" would also delete)
  system   Discord's own notices (someone joined, a message was pinned, a thread started)
  apps     other bots and webhooks
It writes the counts as JSON and a table to the job summary. The redesign's dry run (redesign.py plan) reads this
file to say what each step would delete. The message text is never written anywhere: only counts and dates.

A count that is not complete is never silent: a channel or post that could not be read to the end carries `error`,
and an archived-thread listing that failed is listed in `errors`. `redesign.py apply` refuses such an audit
(`incomplete()`), because what it cannot count it cannot promise to keep.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discord_api as d  # noqa: E402

TEXTLIKE = (0, 2, 5, 13, 15, 16)               # text, voice (its text chat), announcement, stage, forum, media
POSTS_ONLY = (15, 16)                          # a forum or media channel has no messages of its own, only posts
THREAD_PARENTS = (0, 5, 15, 16)                # channels that hold threads or posts
ORDINARY = {0, 19, 20, 21, 23}                 # default, reply, slash command, thread starter, context menu
GROUPS = ("bot", "owner", "members", "system", "apps")


def classify(m: dict, bot_id: str, owner_id: str) -> str:
    a = m.get("author") or {}
    if a.get("id") == bot_id:
        return "bot"
    if m.get("webhook_id") or (a.get("bot") and a.get("id") != bot_id):
        return "apps"
    if m.get("type", 0) not in ORDINARY:
        return "system"
    if a.get("id") == owner_id:
        return "owner"
    return "members"


def tally(messages: list[dict], bot_id: str, owner_id: str) -> dict:
    """The counts for one channel or thread. `authors` is how many different members wrote there."""
    out = {g: 0 for g in GROUPS}
    authors = set()
    for m in messages:
        g = classify(m, bot_id, owner_id)
        out[g] += 1
        if g == "members":
            authors.add((m.get("author") or {}).get("id"))
    out["total"] = len(messages)
    out["authors"] = len(authors)
    ts = sorted(m.get("timestamp", "") for m in messages if m.get("timestamp"))
    out["oldest"], out["newest"] = (ts[0][:10], ts[-1][:10]) if ts else ("", "")
    return out


def all_messages(channel_id: str) -> list[dict]:
    """Every message in a channel, newest first, 100 at a time. Only the fields the counts need are kept. A page that
    fails raises DiscordError, even after earlier pages: a count that stopped early is never passed off as whole."""
    out, before = [], None
    while True:
        q = f"/channels/{channel_id}/messages?limit=100" + (f"&before={before}" if before else "")
        try:
            page = d.call("GET", q)
        except d.DiscordError as e:
            if not out:
                raise
            raise d.DiscordError(f"stopped early after {len(out)} messages: {str(e)[:120]}") from None
        if not page:
            break
        out += [{"id": m["id"], "type": m.get("type", 0), "timestamp": m.get("timestamp", ""),
                 "webhook_id": m.get("webhook_id"),
                 "author": {"id": (m.get("author") or {}).get("id"), "bot": (m.get("author") or {}).get("bot", False)}}
                for m in page]
        if len(page) < 100:
            break
        before = page[-1]["id"]
    return out


def threads_of(guild: str, channels: list[dict], errors: list | None = None) -> list[dict]:
    """Active threads, and the archived public and private threads of each channel. A listing that fails is added to
    `errors` (channel, kind, reason): the threads it would have listed are not counted."""
    found = {t["id"]: t for t in d.call("GET", f"/guilds/{guild}/threads/active").get("threads", [])}
    for c in channels:
        if c["type"] not in THREAD_PARENTS:
            continue
        for kind in ("public", "private"):
            before = None
            while True:
                q = f"/channels/{c['id']}/threads/archived/{kind}?limit=100" + (f"&before={before}" if before else "")
                try:
                    page = d.call("GET", q)
                except d.DiscordError as e:
                    if errors is not None:
                        errors.append({"channel": c["id"], "name": c.get("name", ""), "kind": f"archived {kind} threads",
                                       "error": str(e)[:160]})
                    break
                for t in page.get("threads", []):
                    found.setdefault(t["id"], t)
                if not page.get("has_more") or not page.get("threads"):
                    break
                before = page["threads"][-1].get("thread_metadata", {}).get("archive_timestamp")
    return list(found.values())


def collect(guild: str) -> dict:
    me = d.call("GET", "/users/@me")
    g = d.call("GET", f"/guilds/{guild}?with_counts=true")
    channels = d.call("GET", f"/guilds/{guild}/channels")
    names = {c["id"]: c["name"] for c in channels}
    cats = {c["id"]: c["name"] for c in channels if c["type"] == 4}
    rows = []
    for c in sorted(channels, key=lambda c: (c.get("position", 0), c["id"])):
        if c["type"] not in TEXTLIKE:
            continue
        row = {"id": c["id"], "name": c["name"], "type": c["type"], "category": cats.get(c.get("parent_id"), ""),
               "thread": False}
        if c["type"] in POSTS_ONLY:              # a forum or media channel has no messages of its own, only posts
            row.update(tally([], me["id"], g["owner_id"]))
        else:
            try:
                row.update(tally(all_messages(c["id"]), me["id"], g["owner_id"]))
            except d.DiscordError as e:
                row.update(tally([], me["id"], g["owner_id"]), error=str(e)[:160])
        rows.append(row)
    errors: list = []
    for t in threads_of(guild, channels, errors):
        row = {"id": t["id"], "name": t["name"], "type": t["type"], "thread": True,
               "parent": names.get(t.get("parent_id"), t.get("parent_id")), "parent_id": t.get("parent_id"),
               "owner_is": "bot" if t.get("owner_id") == me["id"] else "owner" if t.get("owner_id") == g["owner_id"]
               else "member"}
        try:
            row.update(tally(all_messages(t["id"]), me["id"], g["owner_id"]))
        except d.DiscordError as e:
            row.update(tally([], me["id"], g["owner_id"]), error=str(e)[:160])
        rows.append(row)
    return {"guild": {"id": g["id"], "name": g["name"], "members": g.get("approximate_member_count")},
            "bot_id": me["id"], "owner_id": g["owner_id"], "rows": rows, "totals": totals(rows), "errors": errors}


def incomplete(audit: dict) -> list[str]:
    """Why an audit cannot be trusted to say what a wipe would lose: rows that could not be read to the end and
    thread listings that failed. Empty when the audit is complete."""
    out = [f"#{r.get('name', r.get('id'))}: {r['error']}" for r in audit.get("rows", []) if r.get("error")]
    out += [f"#{e.get('name') or e.get('channel')} ({e.get('kind', 'threads')}): {e.get('error', '')}"
            for e in audit.get("errors", [])]
    if "errors" not in audit:
        out.append("the audit has no record of its thread listings: run the audit again")
    return out


def totals(rows: list[dict]) -> dict:
    return {k: sum(r.get(k, 0) for r in rows) for k in (*GROUPS, "total")}


def table(audit: dict) -> str:
    """The counts as a Markdown table, channels first and each channel's posts under it."""
    rows = audit["rows"]
    out = ["| Channel | Bot | Owner | Bot + owner | Members (people) | System | Apps | Total | Dates |",
           "|---|---:|---:|---:|---:|---:|---:|---:|---|"]

    def line(r, label):
        label = label.replace("|", "/")
        return (f"| {label} | {r['bot']} | {r['owner']} | {r['bot'] + r['owner']} | {r['members']} ({r['authors']}) | "
                f"{r['system']} | {r['apps']} | {r['total']} | {r['oldest']} to {r['newest']} |")
    by_parent: dict = {}
    for r in rows:
        if r.get("thread"):
            by_parent.setdefault(r.get("parent_id"), []).append(r)
    for r in (r for r in rows if not r.get("thread")):
        kids = by_parent.pop(r["id"], [])
        agg = {**r, **{k: r[k] + sum(x[k] for x in kids) for k in (*GROUPS, "total")},
               "authors": r["authors"] + sum(x["authors"] for x in kids)}
        label = f"{r['category'] + ' › ' if r['category'] else ''}#{r['name']}" + (f" ({len(kids)} posts)" if kids else "")
        out.append(line(agg, f"**{label}**" if kids else label))
    for parent, kids in by_parent.items():          # threads whose channel is gone or unreadable
        for x in kids:
            out.append(line(x, f"thread {x['name']} (in {x.get('parent')})"))
    t = audit["totals"]
    out.append(f"| **All** | **{t['bot']}** | **{t['owner']}** | **{t['bot'] + t['owner']}** | **{t['members']}** | "
               f"**{t['system']}** | **{t['apps']}** | **{t['total']}** | |")
    return "\n".join(out)


def main():
    guild = os.environ.get("DISCORD_GUILD_ID", "").strip()
    if not guild:
        raise SystemExit("DISCORD_GUILD_ID is not set")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "discord-audit.json")
    audit = collect(guild)
    out.write_text(json.dumps(audit, indent=1, ensure_ascii=False), encoding="utf-8")
    md = f"### Discord messages, counted (nothing was changed)\n\n{table(audit)}\n"
    gaps = incomplete(audit)
    if gaps:
        md += "\n**Not complete:** the redesign refuses this audit.\n" + "".join(f"- {g}\n" for g in gaps)
    print(md)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(md)


if __name__ == "__main__":
    main()
