"""The one-time redesign of the Discord server: start the structure from zero, as server.py describes it.

    python scripts/discord/redesign.py plan  --audit discord-audit.json [--scope bot-owner|all]   # dry run
    python scripts/discord/redesign.py apply --audit discord-audit.json --scope bot-owner --confirm CODE

`plan` reads the live channels and the message counts (audit.py) and writes what would happen to every channel:
kept, renamed or moved (its id, its history and every invite to it stay), created, or deleted with everything in
it. It changes nothing. At the end it prints the confirmation code for exactly that plan.

`apply` does it, and only with the code the plan printed: it builds the plan again from the live server and refuses
when anything that would be lost differs from what the plan said (a channel more to delete, another member's
messages). Then, in this order:
  1. deletes the channels the new layout does not have (and the ones whose type changes),
  2. wipes the kept channels: --scope bot-owner removes the bot's and the owner's messages (and forum posts that hold
     nothing else); --scope all removes every message and every forum post,
  3. runs the server setup (setup_server.py) with --refresh-art: roles, the new channels, onboarding, the welcome
     screen, AutoMod, the posts and the guides, the icon, banner and emoji.
#welcome is always kept (the invite in the README and on the site points at it), and so are #rules and #mod-log
(Discord needs a rules and an updates channel on a community server). Runs from .github/workflows/discord.yml
(task redesign-plan, redesign-apply), between a before and an after snapshot.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit as A  # noqa: E402
import discord_api as d  # noqa: E402
import server as S  # noqa: E402

KEEP_ALWAYS = ("welcome", "rules", "mod-log")
SCOPES = ("bot-owner", "all")
BULK_MAX_AGE = timedelta(days=13, hours=12)       # Discord bulk-deletes messages younger than 14 days


def _compatible(have: int, want: int) -> bool:
    return have == want or {have, want} <= {S.TEXT, S.NEWS}


def _olds(name: str) -> list[str]:
    return [old for old, new in S.CHANNEL_RENAMES.items() if new == name]


def plan(live: list[dict], layout=None, recreate: bool = False) -> list[dict]:
    """What happens to every channel, as rows {action, id, name, to, type, category, key}. Pure: `live` is the guild's
    channel list. Actions: keep, rename, move (to another category), create, replace (wrong type: delete and create),
    delete (not in the new layout). recreate: every channel except #welcome, #rules and #mod-log is deleted and made
    again from nothing (action recreate)."""
    layout = layout or S.LAYOUT
    used: set[str] = set()
    rows: list[dict] = []
    cat_of: dict[str, str] = {}                                       # category name -> its live id
    for cat_name, _ in layout:
        c = next((x for x in live if x["type"] == S.CATEGORY and x["id"] not in used
                  and x["name"] in [cat_name, *_olds(cat_name)]), None)
        if c is None:
            rows.append({"action": "create", "id": None, "name": cat_name, "to": cat_name, "type": S.CATEGORY,
                         "category": "", "key": None})
            continue
        used.add(c["id"])
        cat_of[cat_name] = c["id"]
        rows.append({"action": "keep" if c["name"] == cat_name else "rename", "id": c["id"], "name": c["name"],
                     "to": cat_name, "type": S.CATEGORY, "category": "", "key": None})
    for cat_name, chans in layout:
        for key, name, type_, _topic, _opts in chans:
            cands = [x for x in live if x["type"] != S.CATEGORY and x["id"] not in used
                     and x["name"] in [name, *_olds(name)]]
            c = next((x for x in cands if _compatible(x["type"], type_)), None)
            if c is None and cands:                                   # same name, another type: made again
                c = cands[0]
                used.add(c["id"])
                rows.append({"action": "replace", "id": c["id"], "name": c["name"], "to": name, "type": type_,
                             "category": cat_name, "key": key})
                continue
            if c is None:
                rows.append({"action": "create", "id": None, "name": name, "to": name, "type": type_,
                             "category": cat_name, "key": key})
                continue
            used.add(c["id"])
            action = "keep"
            if recreate and key not in KEEP_ALWAYS:
                action = "recreate"
            elif c["name"] != name:
                action = "rename"
            elif c.get("parent_id") != cat_of.get(cat_name):
                action = "move"
            rows.append({"action": action, "id": c["id"], "name": c["name"], "to": name, "type": type_,
                         "category": cat_name, "key": key})
    names = {x["id"]: x["name"] for x in live}
    for x in live:
        if x["id"] not in used:
            rows.append({"action": "delete", "id": x["id"], "name": x["name"], "to": None, "type": x["type"],
                         "category": names.get(x.get("parent_id"), ""), "key": None})
    # never delete what must stay (a broken layout must not take #welcome and its invite with it)
    for r in rows:
        if r["action"] in ("delete", "replace", "recreate") and r.get("key") in KEEP_ALWAYS:
            raise ValueError(f"the plan would delete #{r['name']}, which must stay")
    return rows


def with_counts(rows: list[dict], audit: dict, scope: str) -> list[dict]:
    """Each row with what it would lose: `lose` (messages deleted) and `lose_members` (of those, other members')."""
    if scope not in SCOPES:
        raise ValueError(f"scope is one of {SCOPES}")
    by_id: dict = {}
    for r in audit.get("rows", []):
        key = r.get("parent_id") if r.get("thread") else r["id"]
        agg = by_id.setdefault(key, {g: 0 for g in (*A.GROUPS, "total")} | {"posts": 0, "member_posts": 0})
        for g in (*A.GROUPS, "total"):
            agg[g] += r.get(g, 0)
        if r.get("thread"):
            agg["posts"] += 1
            agg["member_posts"] += 1 if r.get("members", 0) else 0
    out = []
    for r in rows:
        c = by_id.get(r["id"]) if r["id"] else None
        c = c or {g: 0 for g in (*A.GROUPS, "total")} | {"posts": 0, "member_posts": 0}
        if r["action"] in ("delete", "replace", "recreate"):
            lose, lose_m = c["total"], c["members"]
        elif r["action"] == "create" or r["type"] == S.CATEGORY:
            lose, lose_m = 0, 0
        elif scope == "all":
            lose, lose_m = c["total"], c["members"]
        else:
            lose, lose_m = c["bot"] + c["owner"], 0
        out.append({**r, "messages": c["total"], "members": c["members"], "posts": c["posts"], "lose": lose,
                    "lose_members": lose_m})
    return out


def digest(rows: list[dict], scope: str) -> str:
    """The confirmation code of a plan: what is deleted (channels, and how many of other members' messages)."""
    gone = ("delete", "replace", "recreate")
    sig = [(r["action"], r["id"], r.get("lose_members", 0)) for r in rows if r["action"] in gone]
    sig += [("wipe", r["id"], r.get("lose_members", 0)) for r in rows
            if r["action"] not in (*gone, "create") and r.get("lose_members")]
    return hashlib.sha256(json.dumps([scope, sorted(sig, key=str)]).encode()).hexdigest()[:10]


KIND = {S.TEXT: "text", S.VOICE: "voice", S.CATEGORY: "category", S.NEWS: "announcements", S.STAGE: "stage",
        S.FORUM: "forum"}


def members_lost(rows: list[dict]) -> int:
    return sum(r.get("lose_members", 0) for r in rows)


def report(rows: list[dict], scope: str, guild: str, recreate: bool = False) -> str:
    code = f"REDESIGN-{guild}-{digest(rows, scope)}"
    lines = [f"### Discord redesign: the plan (dry run, nothing changed), scope `{scope}`", "",
             "| What | Channel | Becomes | Type | Messages | Deleted | Of which other members' |",
             "|---|---|---|---|---:|---:|---:|"]
    order = {"delete": 0, "replace": 1, "recreate": 2, "rename": 3, "move": 4, "keep": 5, "create": 6}
    for r in sorted(rows, key=lambda r: (order[r["action"]], r["category"] or "", r["name"])):
        where = f"{r['category']} › " if r["category"] else ""
        becomes = "" if r["action"] in ("delete", "keep") else f"{r['category'] + ' › ' if r['category'] else ''}{r['to']}"
        posts = f" in {r['posts']} posts" if r.get("posts") else ""
        lines.append(f"| {r['action']} | {where}{r['name']} | {becomes} | {KIND.get(r['type'], r['type'])} | "
                     f"{r.get('messages', 0)}{posts} | {r.get('lose', 0)} | {r.get('lose_members', 0)} |")
    lose = sum(r.get("lose", 0) for r in rows)
    lose_m = sum(r.get("lose_members", 0) for r in rows)
    n = {a: sum(1 for r in rows if r["action"] == a) for a in order}
    lines += ["", f"**Channels:** {n['keep']} kept, {n['rename']} renamed, {n['move']} moved, {n['create']} created, "
                  f"{n['replace'] + n['recreate']} deleted and made again, {n['delete']} deleted.",
              f"**Messages deleted:** {lose}, of which {lose_m} by other members.", "",
              f"To apply exactly this plan: Actions › Discord › Run workflow › task `redesign-apply`, scope `{scope}`, "
              f"recreate `{str(recreate).lower()}`, confirm `{code}`."]
    return "\n".join(lines)


# ---- apply ------------------------------------------------------------------------------------------------------------
def _snow_time(sid: str) -> datetime:
    return datetime.fromtimestamp(((int(sid) >> 22) + 1420070400000) / 1000, tz=timezone.utc)


def doomed(messages: list[dict], scope: str, bot_id: str, owner_id: str) -> list[str]:
    """The ids of the messages a wipe removes from a kept channel."""
    if scope == "all":
        return [m["id"] for m in messages]
    return [m["id"] for m in messages if A.classify(m, bot_id, owner_id) in ("bot", "owner")]


def batches(ids: list[str], now: datetime) -> tuple[list[list[str]], list[str]]:
    """Ids young enough for bulk delete, in groups of 2 to 100; the rest one by one."""
    young = [i for i in ids if now - _snow_time(i) < BULK_MAX_AGE]
    old = [i for i in ids if i not in set(young)]
    groups = [young[k:k + 100] for k in range(0, len(young), 100)]
    if groups and len(groups[-1]) == 1:
        old.append(groups.pop()[0])
    return groups, old


def thread_fate(row: dict, scope: str) -> str:
    """A forum post or thread in a kept channel: delete it whole, prune the bot's and owner's messages, or keep it."""
    if scope == "all" or row.get("members", 0) == 0:
        return "delete"
    return "prune" if row.get("bot", 0) + row.get("owner", 0) else "keep"


def wipe(cid: str, scope: str, bot_id: str, owner_id: str, now: datetime) -> int:
    ids = doomed(A.all_messages(cid), scope, bot_id, owner_id)
    groups, old = batches(ids, now)
    for g in groups:
        d.call("POST", f"/channels/{cid}/messages/bulk-delete", {"messages": g}, reason="Form Studio redesign")
    for i in old:
        try:
            d.call("DELETE", f"/channels/{cid}/messages/{i}", reason="Form Studio redesign")
        except d.DiscordError as e:
            if "404" not in str(e):
                raise
        time.sleep(0.25)
    return len(ids)


def apply(guild: str, audit: dict, scope: str, confirm: str, recreate: bool = False, no_members: bool = False):
    live = d.call("GET", f"/guilds/{guild}/channels")
    rows = with_counts(plan(live, recreate=recreate), audit, scope)
    if no_members and (audit["totals"]["members"] or members_lost(rows)):
        print(report(rows, scope, guild, recreate))
        raise SystemExit(f"stopped: {audit['totals']['members']} messages by other members are on the server; nothing "
                         "was deleted")
    want = f"REDESIGN-{guild}-{digest(rows, scope)}"
    if confirm.strip() != want:
        print(report(rows, scope, guild, recreate))
        raise SystemExit(f"the confirmation does not match this plan (expected {want}): run redesign-plan again and "
                         "use the code it prints")
    bot_id, owner_id = audit["bot_id"], audit["owner_id"]
    now = datetime.now(timezone.utc)
    deleted = 0
    try:                                              # onboarding holds on to its default channels: off while we work
        ob = d.call("GET", f"/guilds/{guild}/onboarding")
        d.call("PUT", f"/guilds/{guild}/onboarding", {"prompts": ob.get("prompts", []), "enabled": False,
                                                      "default_channel_ids": ob.get("default_channel_ids", []),
                                                      "mode": ob.get("mode", 0)}, reason="Form Studio redesign")
    except d.DiscordError as e:
        print(f"onboarding off: {str(e)[:160]}")
    failed = []
    for r in rows:                                    # 1. channels the new layout does not have, or makes again
        if r["action"] in ("delete", "replace", "recreate"):
            print(f"delete #{r['name']} ({r['lose']} messages)")
            try:
                d.call("DELETE", f"/channels/{r['id']}", reason="Form Studio redesign")
                deleted += r["lose"]
            except d.DiscordError as e:
                print(f"  kept: {str(e)[:160]}")
                failed.append(r)
    for r in failed:                                  # a channel Discord would not delete is wiped instead
        if r["type"] in (S.TEXT, S.NEWS, S.VOICE):
            deleted += wipe(r["id"], "all" if r["action"] == "recreate" else scope, bot_id, owner_id, now)
    kept = {r["id"] for r in rows if r["action"] in ("keep", "rename", "move") and r["type"] != S.CATEGORY}
    for t in (x for x in audit.get("rows", []) if x.get("thread") and x.get("parent_id") in kept):
        fate = thread_fate(t, scope)                  # 2. forum posts and threads in the kept channels
        if fate == "delete":
            print(f"delete the post {t['name']} ({t['total']} messages)")
            try:
                d.call("DELETE", f"/channels/{t['id']}", reason="Form Studio redesign")
                deleted += t["total"]
            except d.DiscordError as e:
                print(f"  {str(e)[:160]}")
        elif fate == "prune":
            deleted += wipe(t["id"], "bot-owner", bot_id, owner_id, now)
    for r in rows:                                    # 3. the kept channels' own messages
        if r["id"] in kept and r["type"] in (S.TEXT, S.NEWS, S.VOICE):
            n = wipe(r["id"], scope, bot_id, owner_id, now)
            print(f"wipe #{r['name']}: {n} messages")
            deleted += n
    print(f"deleted {deleted} messages; now the setup")
    import setup_server  # noqa: PLC0415
    setup_server.Setup(guild, False, refresh_art=True).run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("plan", "apply"))
    ap.add_argument("--audit", required=True, help="the file audit.py wrote")
    ap.add_argument("--scope", choices=SCOPES, default="bot-owner")
    ap.add_argument("--confirm", default="")
    ap.add_argument("--out", default="discord-plan.json")
    ap.add_argument("--recreate", action="store_true", help="delete and make again every channel but the three kept")
    ap.add_argument("--no-members", action="store_true", help="refuse when any other member's message would be lost")
    a = ap.parse_args()
    guild = os.environ.get("DISCORD_GUILD_ID", "").strip()
    if not guild:
        raise SystemExit("DISCORD_GUILD_ID is not set")
    audit = json.loads(Path(a.audit).read_text(encoding="utf-8"))
    if a.mode == "apply":
        apply(guild, audit, a.scope, a.confirm, a.recreate, a.no_members)
        return
    rows = with_counts(plan(d.call("GET", f"/guilds/{guild}/channels"), recreate=a.recreate), audit, a.scope)
    md = report(rows, a.scope, guild, a.recreate)
    Path(a.out).write_text(json.dumps({"scope": a.scope, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(md)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(md + "\n")


if __name__ == "__main__":
    main()
