"""A snapshot of the statistics for the bug pass, filed in the private operations repository.

Run by .github/workflows/stats-snapshot.yml (on demand). Reads the Worker's owner routes with the stats token
(GET /v1/stats, /v1/stats/growth, /v1/stats/live, /v1/stats/algorithm), writes a short Markdown summary (crashes and
error classes by version and system, failed starts, module installs by result, agents and their runs, slow tools,
systems and graphics, version adoption) and adds it, with the raw answers as compact JSON, as a comment on the issue
"stats: snapshots" in kaizensx/form-studio-ops (opened the first time). Every number is an aggregate the dashboard
already shows; nothing here has an install id.

Nothing is printed but "written" or a short reason: the main repository is public, and so are its job logs.

    TELEMETRY_STATS_TOKEN   the dashboard's token (required)
    OPS_TOKEN               Issues: write on the operations repository (required)
    OPS_REPO                default kaizensx/form-studio-ops
    TELEMETRY_ENDPOINT      the Worker (default: the live one)
    SNAPSHOT_DAYS           the range, default 30
    SNAPSHOT_OUT            also write summary.md and snapshot.json into this folder (a local run)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENDPOINT = os.environ.get("TELEMETRY_ENDPOINT", "").strip() or "https://form-telemetry.form-studio-bot.workers.dev"
OPS_REPO = os.environ.get("OPS_REPO", "").strip() or "kaizensx/form-studio-ops"
TITLE = "stats: snapshots"
UA = "FormStudio-stats-snapshot"
MAX_COMMENT = 65_000            # GitHub's limit is 65,536 characters


def get(url: str, headers: dict, body=None, method: str | None = None):
    data = None if body is None else json.dumps(body).encode()
    h = {"User-Agent": UA, "Accept": "application/json", **headers}
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"), headers=h)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"null")


def fetch(token: str, days: int) -> dict:
    auth = {"Authorization": f"Bearer {token}"}
    out = {}
    for key, path in (("stats", f"/v1/stats?days={days}"), ("growth", f"/v1/stats/growth?days={max(days, 61)}"),
                      ("live", "/v1/stats/live"), ("algorithm", f"/v1/stats/algorithm?days={max(days, 90)}")):
        try:
            out[key] = get(ENDPOINT + path, auth)
        except (urllib.error.URLError, ValueError) as e:      # one route down still files the rest
            out[key] = {"unavailable": type(e).__name__}
    return out


def _top(m: dict, n: int = 12, key=lambda v: v) -> list:
    return sorted((m or {}).items(), key=lambda kv: -key(kv[1]))[:n]


def _table(head: list, rows: list) -> list[str]:
    if not rows:
        return ["_none_", ""]
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + \
        ["| " + " | ".join(str(c).replace("|", " · ") for c in r) + " |" for r in rows] + [""]


def summary(snap: dict, days: int, today: str) -> str:
    st, g, lv = snap.get("stats") or {}, snap.get("growth") or {}, snap.get("live") or {}
    L = [f"## Snapshot {today} (last {days} days)", ""]
    pv = (g.get("ping") or {}).get("versions") or {}
    L += ["### Starts by version (anonymous count)"] + _table(
        ["version", "first seen", "starts", "failed"],
        [[v, x.get("first", ""), x.get("total", 0), x.get("failed", 0)] for v, x in sorted(pv.items(), reverse=True)])
    sess = st.get("sessions") or {}
    L += ["### Sessions by version (sharing)"] + _table(
        ["version", "sessions", "crashed"], [[v, x.get("n", 0), x.get("crashed", 0)] for v, x in sorted(sess.items(), reverse=True)])
    cr = st.get("crashes") or {}
    L += ["### Top problems"] + _table(
        ["error", "kind", "where", "count", "installs", "versions", "systems", "top frame"],
        [[c.get("error") or "", c.get("kind") or "", c.get("where") or "", c.get("n", 0), c.get("installs", ""),
          f"{c.get('first_version') or '?'} to {c.get('last_version') or '?'}",
          ", ".join(f"{o} {n}" for o, n in (c.get("by_os") or {}).items()), ((c.get("frames") or [""])[0])]
         for _, c in _top(cr, 20, lambda c: c.get("n", 0))])
    ebv = st.get("errors_by_version") or {}
    L += ["### Error classes by version"] + _table(
        ["version", "classes"], [[v, ", ".join(f"{e} {n}" for e, n in _top(m, 15))] for v, m in sorted(ebv.items(), reverse=True)])
    tools = st.get("tools") or {}
    L += ["### Slowest tools (p90)"] + _table(
        ["tool", "calls", "failed", "p50 ms", "p90 ms"],
        [[k, t.get("n", 0), t.get("fail", 0), round(t.get("p50") or 0), round(t.get("p90") or 0)] for k, t in _top(tools, 15, lambda t: t.get("p90") or 0)])
    failing = {k: t for k, t in tools.items() if t.get("fail")}
    L += ["### Tools that failed"] + _table(
        ["tool", "calls", "failed"], [[k, t.get("n", 0), t.get("fail", 0)] for k, t in _top(failing, 15, lambda t: t.get("fail", 0))])
    mods = (st.get("app_use") or {}).get("modules") or {}
    L += ["### Module installs by result"] + _table(
        ["module", "done", "failed", "cancelled"],
        [[k, r.get("done", 0), r.get("failed", 0), r.get("cancelled", 0)] for k, r in _top(mods, 25, lambda r: r.get("failed", 0) * 1000 + sum(r.values()))])
    agents = (st.get("signal") or {}).get("agents") or {}
    L += ["### Agents, models and effort"] + _table(
        ["agent · model · effort", "runs", "passed", "accepted"],
        [[k, v.get("runs", 0), v.get("passed", 0), v.get("accepted", 0)] for k, v in _top(agents, 20, lambda v: v.get("runs", 0))])
    u = st.get("usage") or {}
    L += ["### First run, step by step"] + _table(["step", "installs"], list((u.get("first_run") or {}).items()))
    hw = st.get("hardware") or {}
    L += ["### Hardware (install-days)"] + _table(
        ["dimension", "split"], [[k, ", ".join(f"{a} {n}" for a, n in (hw.get(k) or {}).items())] for k in ("gpu", "ram", "cores")])
    by_os = {}
    for d in (st.get("active") or {}).values():
        for o, n in (d.get("by_os") or {}).items():
            by_os[o] = by_os.get(o, 0) + n
    L += ["### Systems (start-days, anonymous count)"] + _table(["system", "start-days"], _top(by_os, 10))
    t = lv.get("today") or {}
    L += ["### Today so far", f"installs {t.get('installs', '?')}, failed starts {t.get('failed', '?')}, "
          f"by version {json.dumps(t.get('by_version') or {})}, by system {json.dumps(t.get('by_os') or {})}", ""]
    missing = [k for k, v in snap.items() if isinstance(v, dict) and "unavailable" in v]
    if missing:
        L += [f"Unavailable this run: {', '.join(missing)}.", ""]
    return "\n".join(L)


def compact(snap: dict) -> dict:
    """The raw answers without the per-day series of the longest routes, to fit one comment."""
    st = dict(snap.get("stats") or {})
    keep = {k: st.get(k) for k in ("installs", "rows", "versions", "errors_by_version", "tools", "features", "crashes",
                                   "sessions", "app_use", "hardware", "usage", "signal") if k in st}
    g = snap.get("growth") or {}
    return {"stats": keep, "growth": {"versions": (g.get("ping") or {}).get("versions"), "funnel": g.get("funnel"),
                                      "quality_by_version": g.get("quality_by_version")}, "live": snap.get("live")}


def file_comment(token: str, body: str) -> None:
    api, h = "https://api.github.com", {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    found = get(f"{api}/repos/{OPS_REPO}/issues?state=all&per_page=100&creator=kaizensx", h)
    issue = next((i["number"] for i in found if i.get("title") == TITLE and "pull_request" not in i), None)
    if issue is None:
        issue = get(f"{api}/repos/{OPS_REPO}/issues", h, {"title": TITLE, "body": "Statistics snapshots for the bug passes "
                    "(scripts/telemetry/stats_snapshot.py), one comment per run. Aggregates only."})["number"]
    get(f"{api}/repos/{OPS_REPO}/issues/{issue}/comments", h, {"body": body})


def main() -> int:
    token, ops = os.environ.get("TELEMETRY_STATS_TOKEN", ""), os.environ.get("OPS_TOKEN", "")
    out = os.environ.get("SNAPSHOT_OUT", "")
    if not token or not (ops or out):
        print("skipped: TELEMETRY_STATS_TOKEN and OPS_TOKEN are needed")
        return 0
    days = int(os.environ.get("SNAPSHOT_DAYS") or 30)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    snap = fetch(token, days)
    md = summary(snap, days, today)
    raw = json.dumps(compact(snap), separators=(",", ":"))
    room = MAX_COMMENT - len(md) - 200
    body = md + "\n<details><summary>Raw (compact JSON)</summary>\n\n```json\n" + \
        (raw if len(raw) <= room else raw[:max(0, room)] + "\n... cut to fit one comment") + "\n```\n</details>\n"
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        Path(out, "summary.md").write_text(md)
        Path(out, "snapshot.json").write_text(json.dumps(snap, indent=1))
    if ops:
        try:
            file_comment(ops, body)
        except urllib.error.HTTPError as e:
            print(f"not written: the operations repository answered {e.code}")
            return 1
    print("written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
