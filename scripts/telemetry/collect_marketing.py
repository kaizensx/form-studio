"""Gather the day's marketing numbers for the owner's dashboard and post them to the statistics Worker.

    TELEMETRY_STATS_TOKEN=... python scripts/telemetry/collect_marketing.py [--dry-run]

Run hourly by .github/workflows/marketing-collect.yml. Every run is idempotent: it posts today's snapshot (and, in the
first hours of a UTC day, yesterday's final one), and the Worker keeps one row per day and source, so a run replaces
the day's numbers instead of adding a row. Every source is optional except the Worker's token: a source whose
credentials are missing, or refused, is left out with a notice, and the rest still go. Nothing here is about a
person: public repository counts, our own repository's traffic totals, the Discord server's counts, the site's
cookieless Web Analytics totals, and the sponsor count.

    TELEMETRY_STATS_TOKEN   the Worker's STATS_TOKEN (POST /v1/marketing is behind it)          required
    TELEMETRY_ENDPOINT      the Worker (default: the live one)
    GITHUB_TOKEN            repository numbers, releases and the star history (the workflow's own token)
    TRAFFIC_TOKEN           views, clones, referrers and pages: GitHub only shows traffic to a token with push or
                            Administration: read on the repository (FORM_OPS_TOKEN)                optional
    DISCORD_BOT_TOKEN, DISCORD_GUILD_ID   members, joins and messages per day, from our bot       optional
    CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID   the site's Web Analytics, read through the GraphQL Analytics API;
                            the token needs Account › Account Analytics › Read                      optional
    WEB_ANALYTICS_TOKEN     the site's public beacon token (default: the one in site/tools/chrome.py)
    SPONSORS_TOKEN          a classic token of the owner with read:user, for the sponsor count     optional
    MARKETING_CLOSE_DAY     1: also post yesterday's final site and Discord numbers (default: only in the first
                            CLOSE_HOURS hours of the UTC day, so a missed run is caught by the next)

Today's site and Discord numbers are the day so far; yesterday's are re-read whole while the day is being closed.
GitHub's own traffic numbers (views, clones, referrers, pages) only change about once a day on GitHub's side.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPO = os.environ.get("GITHUB_REPOSITORY", "kaizensx/form-studio")
OWNER = REPO.split("/")[0]
ENDPOINT = os.environ.get("TELEMETRY_ENDPOINT", "").strip() or "https://form-telemetry.form-studio-bot.workers.dev"
UA = "FormStudio-marketing-collector"
MAX_STAR_PAGES = 200            # 20,000 stars
CLOSE_HOURS = 6                 # UTC hours after midnight in which yesterday's site and Discord numbers are re-read


def notice(msg: str) -> None:
    print(f"::notice title=Marketing numbers::{msg}" if os.environ.get("GITHUB_ACTIONS") else f"note: {msg}", flush=True)


class Refused(RuntimeError):
    """A source answered 401 or 403: its credentials lack the permission. The source is skipped."""


def http(method: str, url: str, *, headers: dict | None = None, body=None, tries: int = 3):
    data = None if body is None else json.dumps(body).encode()
    h = {"User-Agent": UA, **(headers or {})}
    if data is not None:
        h["Content-Type"] = "application/json"
    for attempt in range(tries):
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else None, dict(r.headers)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Refused(f"{e.code} from {url.split('?')[0]}") from None
            if e.code == 429 or e.code >= 500:
                time.sleep(float(e.headers.get("Retry-After") or 2 ** attempt))
                continue
            raise
        except urllib.error.URLError:
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt)
    raise RuntimeError(f"no answer from {url}")


# ---- GitHub ----

def gh(path: str, token: str, accept: str = "application/vnd.github+json"):
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return http("GET", f"https://api.github.com{path}", headers=headers)[0]


def github(token: str, traffic_token: str) -> dict:
    repo = gh(f"/repos/{REPO}", token)
    out = {"stars": repo["stargazers_count"], "forks": repo["forks_count"], "watchers": repo.get("subscribers_count", 0),
           "open_issues": repo["open_issues_count"]}
    releases = []
    for page in range(1, 11):
        batch = gh(f"/repos/{REPO}/releases?per_page=100&page={page}", token)
        releases += batch
        if len(batch) < 100:
            break
    out["releases"] = [{"tag": r["tag_name"], "published": (r.get("published_at") or "")[:10],
                        "assets": [{"name": a["name"], "downloads": a["download_count"]} for a in r.get("assets", [])][:50]}
                       for r in releases if not r.get("draft")][:200]
    # the star history: when each star was given (public), as a running total per day
    per_day: dict[str, int] = {}
    try:
        for page in range(1, MAX_STAR_PAGES + 1):
            batch = gh(f"/repos/{REPO}/stargazers?per_page=100&page={page}", token, "application/vnd.github.star+json")
            for s in batch:
                day = (s.get("starred_at") or "")[:10]
                if day:
                    per_day[day] = per_day.get(day, 0) + 1
            if len(batch) < 100:
                break
        running, cum = 0, {}
        for day in sorted(per_day):
            running += per_day[day]
            cum[day] = running
        out["stars_by_day"] = cum
    except Refused as e:
        notice(f"Star history skipped ({e}): GitHub gives star dates only to a signed-in request.")
    if traffic_token:
        try:
            views = gh(f"/repos/{REPO}/traffic/views", traffic_token)
            clones = gh(f"/repos/{REPO}/traffic/clones", traffic_token)
            out["views"] = {"count": views["count"], "uniques": views["uniques"],
                            "days": [{"day": v["timestamp"][:10], "count": v["count"], "uniques": v["uniques"]} for v in views["views"]]}
            out["clones"] = {"count": clones["count"], "uniques": clones["uniques"],
                             "days": [{"day": v["timestamp"][:10], "count": v["count"], "uniques": v["uniques"]} for v in clones["clones"]]}
            out["referrers"] = [{"referrer": r["referrer"], "count": r["count"], "uniques": r["uniques"]}
                                for r in gh(f"/repos/{REPO}/traffic/popular/referrers", traffic_token)]
            out["paths"] = [{"path": p["path"], "title": p["title"], "count": p["count"], "uniques": p["uniques"]}
                            for p in gh(f"/repos/{REPO}/traffic/popular/paths", traffic_token)]
        except Refused as e:
            notice(f"Repository traffic skipped: the token cannot read it ({e}). Give TRAFFIC_TOKEN push or Administration: read.")
    else:
        notice("Repository traffic skipped: no TRAFFIC_TOKEN (GitHub shows traffic only to a token with push access).")
    return out


def sponsors(token: str) -> dict:
    q = {"query": "query($login: String!) { user(login: $login) { sponsors { totalCount } } }", "variables": {"login": OWNER}}
    data = http("POST", "https://api.github.com/graphql", headers={"Authorization": f"Bearer {token}"}, body=q)[0]
    if data.get("errors"):
        raise Refused(data["errors"][0].get("message", "GraphQL error"))
    return {"count": data["data"]["user"]["sponsors"]["totalCount"]}


# ---- Discord (the bot's REST client, scripts/discord/discord_api.py) ----

def discord(guild: str, day: str) -> dict:
    sys.path.insert(0, str(ROOT / "scripts" / "discord"))
    import discord_api as d  # noqa: PLC0415  reads DISCORD_BOT_TOKEN from the environment

    g = d.call("GET", f"/guilds/{guild}?with_counts=true")
    out = {"members": g.get("approximate_member_count"), "online": g.get("approximate_presence_count")}
    start = dt.datetime.fromisoformat(f"{day}T00:00:00+00:00")
    end = start + dt.timedelta(days=1)
    # joins: members whose joined_at is that day (needs the Server Members intent; skipped without it)
    try:
        joins, after = 0, "0"
        for _ in range(50):
            batch = d.call("GET", f"/guilds/{guild}/members?limit=1000&after={after}")
            if not batch:
                break
            joins += sum(1 for m in batch if (m.get("joined_at") or "")[:10] == day)
            after = batch[-1]["user"]["id"]
            if len(batch) < 1000:
                break
        out["joins"] = joins
    except Exception as e:  # noqa: BLE001  one count left out, the rest still go
        notice(f"Discord joins skipped ({str(e)[:120]}). Turn on the Server Members intent for the bot to count them.")
    # messages that day, over the text channels and open threads the bot can read
    try:
        chans = [c for c in d.call("GET", f"/guilds/{guild}/channels") if c.get("type") in (0, 5)]
        try:
            chans += d.call("GET", f"/guilds/{guild}/threads/active").get("threads", [])
        except Exception:  # noqa: BLE001
            pass
        snow = lambda t: str(((int(t.timestamp() * 1000) - 1420070400000) << 22))  # noqa: E731  a time as a message id
        n = 0
        for c in chans[:80]:
            before = snow(end)
            for _ in range(20):
                try:
                    batch = d.call("GET", f"/channels/{c['id']}/messages?limit=100&before={before}")
                except Exception:  # noqa: BLE001  a channel the bot cannot read
                    break
                if not batch:
                    break
                inside = [m for m in batch if m["timestamp"][:10] == day]
                n += len(inside)
                if batch[-1]["timestamp"][:10] < day:
                    break
                before = batch[-1]["id"]
        out["messages"] = n
    except Exception as e:  # noqa: BLE001
        notice(f"Discord messages skipped ({str(e)[:120]}).")
    return {k: v for k, v in out.items() if v is not None}


# ---- the site's Web Analytics (Cloudflare GraphQL Analytics API) ----

def site_token() -> str:
    t = os.environ.get("WEB_ANALYTICS_TOKEN", "").strip()
    if t:
        return t
    sys.path.insert(0, str(ROOT / "site" / "tools"))
    import chrome  # noqa: PLC0415

    return chrome.WEB_ANALYTICS_TOKEN


def site(cf_token: str, account: str, day: str) -> dict:
    auth = {"Authorization": f"Bearer {cf_token}"}
    sites = http("GET", f"https://api.cloudflare.com/client/v4/accounts/{account}/rum/site_info/list?per_page=100", headers=auth)[0]
    tag = next((s["site_tag"] for s in sites.get("result", []) if s.get("site_token") == site_token()), None)
    if not tag:
        raise Refused("no Web Analytics site with the site's beacon token in this account")
    q = """query($a: String!, $f: AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject!) { viewer { accounts(filter: {accountTag: $a}) {
      total: rumPageloadEventsAdaptiveGroups(limit: 1, filter: $f) { count sum { visits } }
      paths: rumPageloadEventsAdaptiveGroups(limit: 15, filter: $f, orderBy: [count_DESC]) { count dimensions { requestPath } }
      refs: rumPageloadEventsAdaptiveGroups(limit: 15, filter: $f, orderBy: [count_DESC]) { count dimensions { refererHost } }
      countries: rumPageloadEventsAdaptiveGroups(limit: 15, filter: $f, orderBy: [count_DESC]) { count dimensions { countryName } }
      devices: rumPageloadEventsAdaptiveGroups(limit: 6, filter: $f, orderBy: [count_DESC]) { count dimensions { deviceType } } } } }"""
    f = {"siteTag": tag, "datetime_geq": f"{day}T00:00:00Z", "datetime_lt": f"{(dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()}T00:00:00Z"}
    data = http("POST", "https://api.cloudflare.com/client/v4/graphql", headers=auth, body={"query": q, "variables": {"a": account, "f": f}})[0]
    if data.get("errors"):
        msg = data["errors"][0].get("message", "GraphQL error")
        raise Refused(msg) if "auth" in msg.lower() or "permission" in msg.lower() else RuntimeError(msg)
    acc = data["data"]["viewer"]["accounts"][0]
    tot = (acc["total"] or [{"count": 0, "sum": {"visits": 0}}])[0]
    dim = lambda rows, k, name: [{name: r["dimensions"][k] or "(none)", "n": r["count"]} for r in rows]  # noqa: E731
    return {"visits": tot["sum"]["visits"], "pageviews": tot["count"],
            "paths": dim(acc["paths"], "requestPath", "path"), "referrers": dim(acc["refs"], "refererHost", "host"),
            "countries": dim(acc["countries"], "countryName", "code"), "devices": dim(acc["devices"], "deviceType", "type")}


def plan(now: dt.datetime, force_close: bool = False) -> tuple[str, str | None]:
    """The days one run posts: today's snapshot always, and yesterday's final one while the day is being closed (the
    first CLOSE_HOURS hours of a UTC day, or when forced). Both are upserts on the Worker: running twice is harmless."""
    today = now.astimezone(dt.timezone.utc).date()
    close = force_close or now.astimezone(dt.timezone.utc).hour < CLOSE_HOURS
    return today.isoformat(), ((today - dt.timedelta(days=1)).isoformat() if close else None)


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv
    stats_token = os.environ.get("TELEMETRY_STATS_TOKEN", "").strip()
    if not stats_token and not dry:
        notice("No TELEMETRY_STATS_TOKEN: nothing collected.")
        return 0
    today, yesterday = plan(dt.datetime.now(dt.timezone.utc), os.environ.get("MARKETING_CLOSE_DAY", "").strip() == "1")
    now_snap: dict = {"day": today}
    day_snap: dict = {"day": yesterday} if yesterday else {}

    def attempt(name: str, fn, into: dict, key: str) -> None:
        try:
            into[key] = fn()
            print(f"{name}: ok", flush=True)
        except Refused as e:
            notice(f"{name} skipped: the credentials lack the permission ({e}).")
        except Exception as e:  # noqa: BLE001  one source down never stops the others
            notice(f"{name} skipped: {type(e).__name__}: {str(e)[:160]}")

    attempt("GitHub", lambda: github(os.environ.get("GITHUB_TOKEN", ""), os.environ.get("TRAFFIC_TOKEN", "").strip()), now_snap, "github")
    if os.environ.get("SPONSORS_TOKEN", "").strip():
        attempt("Sponsors", lambda: sponsors(os.environ["SPONSORS_TOKEN"].strip()), now_snap, "sponsors")
    else:
        notice("Sponsors skipped: no SPONSORS_TOKEN (owner step in services/telemetry/README.md).")
    days = [(today, now_snap)] + ([(yesterday, day_snap)] if yesterday else [])
    if os.environ.get("DISCORD_BOT_TOKEN", "").strip() and os.environ.get("DISCORD_GUILD_ID", "").strip():
        for day, snap in days:
            attempt(f"Discord {day}", lambda day=day: discord(os.environ["DISCORD_GUILD_ID"].strip(), day), snap, "discord")
    else:
        notice("Discord skipped: no DISCORD_BOT_TOKEN or DISCORD_GUILD_ID.")
    cf, account = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip(), os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
    if cf and account and site_token():
        for day, snap in days:
            attempt(f"Site {day}", lambda day=day: site(cf, account, day), snap, "site")
    else:
        notice("Site skipped: needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID and the beacon token.")

    for snap in (now_snap, day_snap):
        if len(snap) <= 1:
            continue
        if dry:
            print(json.dumps(snap, indent=1)[:4000])
            continue
        res = http("POST", f"{ENDPOINT}/v1/marketing", headers={"Authorization": f"Bearer {stats_token}"}, body=snap)[0]
        print("posted", snap["day"], res.get("sources"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
