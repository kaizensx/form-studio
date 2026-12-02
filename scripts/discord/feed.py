"""The bot's view of GitHub, kept fresh from GitHub Actions: the latest release, the builds, the issues and the
public numbers. The worker reads it from its KV store for /release, /status and /issue; #stats shows the numbers.

    GITHUB_TOKEN=... CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=... DISCORD_BOT_TOKEN=... DISCORD_GUILD_ID=... \\
        python scripts/discord/feed.py [--issues] [--dry-run]

It reads GitHub with the workflow's own GITHUB_TOKEN (public data: the repository, releases, workflow runs, issues)
and writes one JSON value, "feed", to the worker's KV namespace (form-studio-bot-state) through Cloudflare's API.
The numbers are the same public ones the marketing collection uses (stars, forks, release downloads); nothing from
the app's statistics. --issues also turns the requests members made with `/issue open` (KV keys issue-req:*) into
GitHub issues, posts each link in its Discord post and tags it "On GitHub"; that needs `issues: write`. At most
ISSUES_PER_RUN issues are opened per run and ISSUES_PER_USER_DAY per member per day; the rest wait for the next run.
An issue's text never mentions anyone or links another repository's issues (no @user, @org/team or owner/repo#N), a
marker is written before each issue is opened so a run that stops half way never opens it twice, and one request that
fails does not hold up the others.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import server as S  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY", "kaizensx/form-studio")
KV_TITLE = "form-studio-bot-state"
RELEASE_TAG = re.compile(r"^v\d+\.\d+\.\d+$")
# the workflows /status shows: (name on GitHub, label)
STATUS_WORKFLOWS = [("CI", "Tests"), ("Interface tests", "Interface"), ("Desktop app", "Desktop app"),
                    ("Nightly", "Nightly"), ("Website", "Website"), ("Parametric CAD Bench", "CAD Bench")]
ISSUE_LABEL = "from-discord"
ISSUES_PER_RUN = 5
ISSUES_PER_USER_DAY = 3
ZWSP = "\u200b"


# ---- HTTP ----------------------------------------------------------------------------------------------------------
def http(method: str, url: str, headers: dict, body=None, raw: bytes | None = None):
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    h = {"User-Agent": "form-studio-discord-feed", **headers}
    if body is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    with urllib.request.urlopen(req, timeout=30) as r:
        text = r.read()
    try:
        return json.loads(text) if text else None
    except ValueError:
        return text.decode("utf-8", "replace")


def gh(method: str, path: str, body=None):
    tok = os.environ.get("GITHUB_TOKEN", "")
    return http(method, "https://api.github.com" + path,
                {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {tok}"} if tok else {})}, body)


class KV:
    """The worker's KV namespace, through Cloudflare's REST API."""

    def __init__(self):
        self.acc = os.environ["CLOUDFLARE_ACCOUNT_ID"].strip()
        self.h = {"Authorization": f"Bearer {os.environ['CLOUDFLARE_API_TOKEN'].strip()}"}
        base = f"https://api.cloudflare.com/client/v4/accounts/{self.acc}/storage/kv/namespaces"
        found = http("GET", base + "?per_page=100", self.h).get("result") or []
        ns = next((n["id"] for n in found if n.get("title") == KV_TITLE), None)
        if not ns:
            raise SystemExit(f"no KV namespace {KV_TITLE}: deploy the bot first (Actions › Discord bot)")
        self.base = f"{base}/{ns}"

    def put(self, key: str, value: str, ttl: int | None = None):
        q = f"?expiration_ttl={int(ttl)}" if ttl else ""
        http("PUT", f"{self.base}/values/{urllib.parse.quote(key, safe='')}{q}", self.h, raw=value.encode())

    def get(self, key: str):
        try:
            return http("GET", f"{self.base}/values/{urllib.parse.quote(key, safe='')}", self.h)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def keys(self, prefix: str) -> list[str]:
        r = http("GET", f"{self.base}/keys?prefix={urllib.parse.quote(prefix)}&limit=1000", self.h)
        return [k["name"] for k in r.get("result") or []]

    def delete(self, key: str):
        http("DELETE", f"{self.base}/values/{urllib.parse.quote(key, safe='')}", self.h)


# ---- the feed (pure) ------------------------------------------------------------------------------------------------
def notes_excerpt(body: str, n: int = 900) -> str:
    text = re.sub(r"<!--.*?-->", "", body or "", flags=re.S).strip()
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text if len(text) <= n else text[: n - 1].rsplit("\n", 1)[0] + "\n…"


def build_feed(repo: dict, releases: list[dict], runs: dict, issues: list[dict], now: str) -> dict:
    """The JSON the worker reads. runs: {label: {branch: run}}; issues: GitHub's issue objects (pull requests are
    left out)."""
    stable = [r for r in releases if not r.get("draft") and not r.get("prerelease")
              and RELEASE_TAG.match(r.get("tag_name") or "")]
    latest = stable[0] if stable else None
    downloads = sum(a.get("download_count", 0) for r in releases if not r.get("draft") for a in r.get("assets", []))
    return {
        "at": now,
        "repo": {"stars": repo.get("stargazers_count", 0), "forks": repo.get("forks_count", 0),
                 "watchers": repo.get("subscribers_count", 0), "open_issues": repo.get("open_issues_count", 0)},
        "downloads": downloads,
        "release": {"tag": latest["tag_name"], "name": latest.get("name") or latest["tag_name"],
                    "date": (latest.get("published_at") or "")[:10], "url": latest["html_url"],
                    "notes": notes_excerpt(latest.get("body", "")),
                    "downloads": sum(a.get("download_count", 0) for a in latest.get("assets", []))} if latest else None,
        "runs": {label: {b: {"conclusion": r.get("conclusion") or r.get("status"), "url": r.get("html_url"),
                             "at": (r.get("updated_at") or "")[:16].replace("T", " "), "sha": (r.get("head_sha") or "")[:7]}
                         for b, r in by_branch.items() if r}
                 for label, by_branch in runs.items()},
        "issues": [[i["number"], i["title"][:150], i["state"], [lb["name"] for lb in i.get("labels", [])][:4]]
                   for i in issues if "pull_request" not in i][:400],
    }


def stats_text(feed: dict, members: int | None) -> str:
    """The one message in #stats, edited in place."""
    r, rel = feed["repo"], feed.get("release")
    lines = ["# Form Studio in numbers", "",
             f"- **GitHub stars:** {r['stars']:,}",
             f"- **Downloads** (every release asset, all releases): {feed['downloads']:,}",
             f"- **Forks:** {r['forks']:,} · **watching:** {r['watchers']:,}"]
    if members is not None:
        lines.append(f"- **On this server:** {members:,} members")
    if rel:
        lines.append(f"- **Latest release:** [{rel['name']}]({rel['url']}), {rel['date']}, "
                     f"{rel['downloads']:,} downloads so far")
    ok = [label for label, b in feed.get("runs", {}).items() if (b.get("dev") or b.get("main") or {}).get("conclusion") == "success"]
    if feed.get("runs"):
        lines.append(f"- **Builds passing:** {len(ok)} of {len(feed['runs'])} (`/status` for each)")
    lines += ["", f"-# Public GitHub numbers, updated by the bot every half hour. Last: {feed['at'][:16].replace('T', ' ')} UTC. "
                  f"Support the project: <{S.SPONSORS}>"]
    return "\n".join(lines)


def _brackets(text: str) -> str:
    return str(text).replace("[", "(").replace("]", ")")


def neutral(text: str) -> str:
    """Text that pings nobody and links no other issue on GitHub: @user and @org/team, owner/repo#N and GH-N."""
    text = re.sub(r"@(?=[A-Za-z0-9])", "@" + ZWSP, text)
    text = re.sub(r"(?<=[A-Za-z0-9_.-])/([A-Za-z0-9_.-]+)#(?=\d)", lambda m: f"/{m.group(1)}#{ZWSP}", text)
    return re.sub(r"(?i)\bGH-(?=\d)", "GH-" + ZWSP, text)


def issue_payload(req: dict) -> dict:
    """The GitHub issue a member asked for with /issue open: their post's title and first message, a link back."""
    body = (req.get("body") or "").strip() or "(no text in the post)"
    body = neutral(re.sub(r"<@!?&?\d+>", "someone", body))[:6000]
    return {"title": neutral(req.get("title") or "Report from Discord")[:200],
            "body": f"{body}\n\n---\nCopied from the Form Studio Discord, with the author's consent: {req['link']}\n",
            "labels": [ISSUE_LABEL]}


# ---- what runs in Actions ---------------------------------------------------------------------------------------------
def collect() -> dict:
    repo = gh("GET", f"/repos/{REPO}")
    releases = gh("GET", f"/repos/{REPO}/releases?per_page=100") or []
    try:
        wfs = {w["name"]: w["id"] for w in (gh("GET", f"/repos/{REPO}/actions/workflows?per_page=100") or {}).get("workflows", [])}
    except urllib.error.HTTPError as e:
        print(f"::notice::the workflow runs are not readable here ({e.code}); /status waits for the next run")
        wfs = {}
    runs = {}
    for name, label in STATUS_WORKFLOWS:
        if name not in wfs:
            continue
        runs[label] = {}
        for branch in ("main", "dev"):
            got = (gh("GET", f"/repos/{REPO}/actions/workflows/{wfs[name]}/runs?branch={branch}&per_page=1&exclude_pull_requests=true")
                   or {}).get("workflow_runs", [])
            runs[label][branch] = got[0] if got else None
    issues = []
    for state in ("open", "closed"):
        for page in (1, 2):
            batch = gh("GET", f"/repos/{REPO}/issues?state={state}&per_page=100&page={page}&sort=updated") or []
            issues += batch
            if len(batch) < 100 or state == "closed":
                break
    return build_feed(repo, releases, runs, issues, datetime.now(timezone.utc).isoformat())


def discord_members() -> int | None:
    import discord_api as d  # noqa: PLC0415
    try:
        return d.call("GET", f"/guilds/{os.environ['DISCORD_GUILD_ID']}?with_counts=true").get("approximate_member_count")
    except d.DiscordError:
        return None


def update_stats(feed: dict, dry: bool):
    import discord_api as d  # noqa: PLC0415
    g = os.environ["DISCORD_GUILD_ID"]
    ch = next((c for c in d.call("GET", f"/guilds/{g}/channels") if c["name"] == S.N("stats")), None)
    if not ch:
        print("no #stats yet: run the server setup")
        return
    text = stats_text(feed, discord_members())
    me = d.call("GET", "/users/@me")["id"]
    mine = [m for m in d.call("GET", f"/channels/{ch['id']}/messages?limit=20") if m["author"]["id"] == me]
    body = {"content": text, "flags": d.NO_LINK_PREVIEWS, "allowed_mentions": {"parse": []}}
    if dry:
        print(text)
    elif mine and mine[-1].get("content") == text:
        print("#stats is current")
    elif mine:
        d.call("PATCH", f"/channels/{ch['id']}/messages/{mine[-1]['id']}", body)
    else:
        d.call("POST", f"/channels/{ch['id']}/messages", body)


def process_issue_requests(kv: KV, dry: bool, today: str | None = None) -> dict:
    """Open the issues members asked for, within the caps. Returns {opened, waiting, failed, skipped}."""
    today = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = {"opened": 0, "waiting": 0, "failed": 0, "skipped": 0}
    for key in kv.keys("issue-req:"):
        try:
            _one_request(kv, key, dry, today, out)
        except Exception as e:  # noqa: BLE001  one request that fails never holds up the others
            out["failed"] += 1
            print(f"::warning::the issue request {key}: {type(e).__name__}: {str(e)[:160]}")
    print(f"issue requests: {out}")
    return out


def _one_request(kv: KV, key: str, dry: bool, today: str, out: dict):
    import discord_api as d  # noqa: PLC0415
    req = kv.get(key)
    if isinstance(req, str):
        req = json.loads(req)
    if not req:
        return
    thread = req["thread"]
    if kv.get(f"issue-done:{thread}"):
        kv.delete(key)
        return
    if kv.get(f"issue-pending:{thread}"):         # an earlier run stopped between opening it and saying so
        print(f"::warning::the post {thread} may already be on GitHub (an earlier run stopped half way); "
              "it is not opened again: check the issues labelled from-discord")
        kv.delete(key)
        out["skipped"] += 1
        return
    if out["opened"] >= ISSUES_PER_RUN:
        out["waiting"] += 1
        return
    user_key = f"issue-user:{req.get('user') or 'unknown'}:{today}"
    used = int(kv.get(user_key) or 0)
    if used >= ISSUES_PER_USER_DAY:
        out["waiting"] += 1
        return
    pay = issue_payload(req)
    print(("would open" if dry else "open") + f" an issue for the post {thread}: {pay['title']}")
    if dry:
        return
    kv.put(f"issue-pending:{thread}", today, ttl=30 * 86400)
    kv.put(user_key, str(used + 1), ttl=2 * 86400)
    try:
        made = gh("POST", f"/repos/{REPO}/issues", pay)
    except urllib.error.HTTPError as e:
        if e.code != 422:
            kv.delete(f"issue-pending:{thread}")       # GitHub refused it: nothing was opened, try again next run
            raise
        made = gh("POST", f"/repos/{REPO}/issues", {k: v for k, v in pay.items() if k != "labels"})
    out["opened"] += 1
    kv.put(f"issue-done:{thread}", str(made["number"]))
    kv.delete(f"issue-pending:{thread}")
    kv.delete(key)
    try:
        d.call("POST", f"/channels/{thread}/messages", {
            "content": f"**On GitHub:** [#{made['number']} {_brackets(made['title'])}]({made['html_url']}). Follow it there; "
                       "this post is updated when it is fixed.", "flags": d.NO_LINK_PREVIEWS,
            "allowed_mentions": {"parse": []}})
        t = d.call("GET", f"/channels/{thread}")
        forum = d.call("GET", f"/channels/{t['parent_id']}")
        tag = next((x["id"] for x in forum.get("available_tags", []) if x["name"] == "On GitHub"), None)
        if tag and tag not in (t.get("applied_tags") or []):
            d.call("PATCH", f"/channels/{thread}", {"applied_tags": [*(t.get("applied_tags") or []), tag][:5]})
    except d.DiscordError as e:
        print(f"  the Discord post: {str(e)[:160]}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", action="store_true", help="turn /issue open requests into GitHub issues")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    feed = collect()
    print(f"feed: {feed['repo']['stars']} stars, {feed['downloads']} downloads, release "
          f"{(feed['release'] or {}).get('tag')}, {len(feed['issues'])} issues, {len(feed['runs'])} workflows")
    kv = None
    if os.environ.get("CLOUDFLARE_API_TOKEN") and os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
        kv = KV()
        if not a.dry_run:
            kv.put("feed", json.dumps(feed, ensure_ascii=False))
    else:
        print("::notice::CLOUDFLARE_API_TOKEN or CLOUDFLARE_ACCOUNT_ID missing: the feed is not stored")
    if os.environ.get("DISCORD_BOT_TOKEN") and os.environ.get("DISCORD_GUILD_ID"):
        update_stats(feed, a.dry_run)
        if a.issues and kv:
            process_issue_requests(kv, a.dry_run)


if __name__ == "__main__":
    main()
