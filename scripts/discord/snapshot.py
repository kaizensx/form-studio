"""Write the Discord server's structure to a JSON file, so a change can be compared or rolled back.

    DISCORD_BOT_TOKEN=... DISCORD_GUILD_ID=... python scripts/discord/snapshot.py OUT.json

It records the guild settings, roles (with permissions), categories and channels (with role overwrites, topics and
forum tags), onboarding, rules screening, the AutoMod rules' names and actions, scheduled events, emoji and
stickers, how many invites, webhooks and integrations there are, and the shape of the recent messages in each channel
and forum post (whether the bot wrote it, when, how long, pinned, how many embeds, files and buttons). It reads only;
nothing on the server changes.

The snapshot is kept as an Actions artifact of a public repository, so it holds structure only (strip()): no message
text, no file names, no user names or member ids (member overwrites, thread owners, inviters, creators), no invite
codes, no AutoMod keywords or patterns, no integration accounts, and nothing from a channel hidden from @everyone
(its id, type and position stay, so a rollback knows it was there).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discord_api as d  # noqa: E402

VIEW = 1 << 10
# fields that name or identify a person, or carry what someone wrote: never kept, at any depth
PERSONAL = {"user", "users", "member", "members", "author", "inviter", "target_user", "creator", "creator_id", "owner",
            "owner_id", "username", "global_name", "avatar", "content", "trigger_metadata", "account", "application",
            "subscriber_count", "user_count", "email", "token", "url", "code", "vanity_url_code", "recipients"}


def safe(path):
    try:
        return d.call("GET", path)
    except d.DiscordError as e:
        return {"error": str(e)[:300]}


def hidden(c: dict, guild: str) -> bool:
    """A channel @everyone cannot see (its role overwrite denies View Channel)."""
    return any(o.get("id") == guild and int(o.get("deny", 0)) & VIEW for o in c.get("permission_overwrites") or [])


def drop_personal(value):
    if isinstance(value, dict):
        return {k: drop_personal(v) for k, v in value.items() if k not in PERSONAL}
    if isinstance(value, list):
        return [drop_personal(v) for v in value]
    return value


def channel_shape(c: dict, guild: str, hidden_parents: set) -> dict:
    if hidden(c, guild) or c.get("parent_id") in hidden_parents:
        return {"id": c["id"], "type": c["type"], "parent_id": c.get("parent_id"), "position": c.get("position"),
                "hidden": True}
    out = drop_personal({k: v for k, v in c.items() if k not in ("last_message_id", "last_pin_timestamp")})
    out["permission_overwrites"] = [o for o in c.get("permission_overwrites") or [] if o.get("type") == 0]
    out["member_overwrites"] = sum(1 for o in c.get("permission_overwrites") or [] if o.get("type") == 1)
    return out


def message_shape(m: dict, bot_id: str) -> dict:
    return {"id": m["id"], "bot": (m.get("author") or {}).get("id") == bot_id, "pinned": m.get("pinned"),
            "at": m.get("timestamp"), "type": m.get("type", 0), "chars": len(m.get("content") or ""),
            "embeds": len(m.get("embeds") or []), "attachments": len(m.get("attachments") or []),
            "components": sum(len(r.get("components", [])) for r in m.get("components") or [])}


def thread_shape(t: dict, bot_id: str) -> dict:
    meta = t.get("thread_metadata") or {}
    mine = t.get("owner_id") == bot_id
    return {"id": t["id"], "parent_id": t.get("parent_id"), "type": t.get("type"), "bot_owned": mine,
            **({"name": t.get("name")} if mine else {}), "applied_tags": t.get("applied_tags", []),
            "archived": meta.get("archived"), "locked": meta.get("locked"), "message_count": t.get("message_count")}


def count(x) -> int | dict:
    return len(x) if isinstance(x, list) else x


def strip(raw: dict, guild: str) -> dict:
    """The snapshot as it is kept: structure, never people or what they wrote (see the module's notes)."""
    bot_id = raw["bot"]["id"]
    channels = raw["channels"] if isinstance(raw["channels"], list) else []
    hidden_ids = {c["id"] for c in channels if hidden(c, guild)}
    visible = {c["id"] for c in channels if c["id"] not in hidden_ids and c.get("parent_id") not in hidden_ids}
    threads = raw["active_threads"].get("threads", []) if isinstance(raw["active_threads"], dict) else []
    automod = raw["automod"] if isinstance(raw["automod"], list) else []
    member = raw["bot_member"] if isinstance(raw["bot_member"], dict) else {}
    return {
        "taken": raw["taken"],
        "bot": {"id": bot_id},
        "guild": drop_personal(raw["guild"]),
        "bot_member": {"roles": member.get("roles", [])},
        "roles": drop_personal(raw["roles"]),
        "channels": [channel_shape(c, guild, hidden_ids) for c in channels],
        "active_threads": [thread_shape(t, bot_id) for t in threads if t.get("parent_id") in visible],
        "onboarding": drop_personal(raw["onboarding"]),
        "rules_screening": drop_personal(raw["rules_screening"]),
        "automod": [{"id": r.get("id"), "name": r.get("name"), "event_type": r.get("event_type"),
                     "trigger_type": r.get("trigger_type"), "enabled": r.get("enabled"),
                     "actions": [a.get("type") for a in r.get("actions", [])],
                     "exempt_roles": r.get("exempt_roles", []), "exempt_channels": r.get("exempt_channels", [])}
                    for r in automod],
        "events": [{"id": e.get("id"), "name": e.get("name"), "status": e.get("status"),
                    "scheduled_start_time": e.get("scheduled_start_time"),
                    "scheduled_end_time": e.get("scheduled_end_time")}
                   for e in (raw["events"] if isinstance(raw["events"], list) else [])],
        "invites": count(raw["invites"]),
        "emojis": drop_personal(raw["emojis"]),
        "stickers": drop_personal(raw["stickers"]),
        "webhooks": [{"id": w.get("id"), "type": w.get("type"), "channel_id": w.get("channel_id")}
                     for w in (raw["webhooks"] if isinstance(raw["webhooks"], list) else [])
                     if w.get("channel_id") in visible],
        "integrations": [{"type": i.get("type"), "enabled": i.get("enabled")}
                         for i in (raw["integrations"] if isinstance(raw["integrations"], list) else [])],
        "posts": {cid: ([message_shape(m, bot_id) for m in msgs] if isinstance(msgs, list) else msgs)
                  for cid, msgs in raw["posts"].items() if cid in visible},
        "forum_posts": {tid: ([message_shape(m, bot_id) for m in msgs] if isinstance(msgs, list) else msgs)
                        for tid, msgs in raw["forum_posts"].items()},
    }


def main():
    g = os.environ.get("DISCORD_GUILD_ID", "").strip()
    if not g:
        raise SystemExit("DISCORD_GUILD_ID is not set")
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "discord-snapshot.json")
    me = d.call("GET", "/users/@me")
    channels = d.call("GET", f"/guilds/{g}/channels")
    hidden_ids = {c["id"] for c in channels if hidden(c, g)}
    visible = [c for c in channels if c["id"] not in hidden_ids and c.get("parent_id") not in hidden_ids]
    posts = {c["id"]: safe(f"/channels/{c['id']}/messages?limit=50") for c in visible if c["type"] in (0, 5)}
    threads = safe(f"/guilds/{g}/threads/active")
    vis_ids = {c["id"] for c in visible}
    forum_posts = {t["id"]: safe(f"/channels/{t['id']}/messages?limit=50")
                   for t in (threads.get("threads", []) if isinstance(threads, dict) else [])
                   if t.get("parent_id") in vis_ids}
    raw = {
        "taken": datetime.now(timezone.utc).isoformat(),
        "bot": {"id": me["id"]},
        "guild": safe(f"/guilds/{g}?with_counts=true"),
        "bot_member": safe(f"/guilds/{g}/members/{me['id']}"),
        "roles": safe(f"/guilds/{g}/roles"),
        "channels": channels,
        "active_threads": threads,
        "onboarding": safe(f"/guilds/{g}/onboarding"),
        "rules_screening": safe(f"/guilds/{g}/member-verification"),
        "automod": safe(f"/guilds/{g}/auto-moderation/rules"),
        "events": safe(f"/guilds/{g}/scheduled-events"),
        "invites": safe(f"/guilds/{g}/invites"),
        "emojis": safe(f"/guilds/{g}/emojis"),
        "stickers": safe(f"/guilds/{g}/stickers"),
        "webhooks": safe(f"/guilds/{g}/webhooks"),
        "integrations": safe(f"/guilds/{g}/integrations"),
        "posts": posts,
        "forum_posts": forum_posts,
    }
    snap = strip(raw, g)
    out.write_text(json.dumps(snap, indent=1, ensure_ascii=False), encoding="utf-8")
    roles = snap["roles"] if isinstance(snap["roles"], list) else []
    print(f"{out}: {len(roles)} roles, {len(channels)} channels ({len(hidden_ids)} hidden, kept as ids only), "
          f"{sum(len(v) for v in snap['posts'].values() if isinstance(v, list))} recent messages (shape only)")


if __name__ == "__main__":
    main()
