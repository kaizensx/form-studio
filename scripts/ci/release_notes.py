"""Release notes.

    python scripts/ci/release_notes.py changelog --tag v1.1.0 [--changelog CHANGELOG.md] [--out notes.md]
    python scripts/ci/release_notes.py draft [--base dev] [--dry-run]

`changelog` writes the notes for a version tag vX.Y.Z from its CHANGELOG.md section ("## 1.0.0"); releases are X.Y.Z
only, from main (docs/RELEASING.md). An older tag with a suffix uses the section of its X.Y.Z. A section with a
"### Details" heading contributes only what is above it (the short summary) and links to the full changelog; the
notes stay under NOTES_MAX characters (GitHub refuses a release body over 125,000). They end with how to verify the
download (SHA256SUMS and the build attestations).

`draft` keeps one draft release named "Unreleased" up to date with the pull requests merged into dev since the latest
published release, grouped by their type: label, and the branches merged into dev (merge commits, as docs/WORKFLOW.md
merges them). It opens with the version scripts/ci/next_version.py proposes for the next release and whether it is
ready to cut. It never publishes anything; maintainers turn it into the CHANGELOG, tag, and the release gate decides.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import REPO, SERVER, GitHub, log  # noqa: E402

GROUPS = [("type:feature", "New"), ("enhancement", "New"), ("type:bug", "Fixed"), ("bug", "Fixed"),
          ("type:performance", "Faster"), ("type:docs", "Documentation"), ("documentation", "Documentation")]
DRAFT_NAME = "Unreleased"
NOTES_MAX = 20_000                       # characters of changelog text in a release body (GitHub's limit: 125,000)
DRAFT_TAG = "unreleased"


def section(text: str, version: str) -> str | None:
    """The body under '## <version>' up to the next '## ' heading."""
    m = re.search(rf"^##\s+v?{re.escape(version)}\s*(?:\(.*\))?\s*$", text, re.M)
    if not m:
        return None
    rest = text[m.end():]
    n = re.search(r"^##\s", rest, re.M)
    return rest[: n.start() if n else len(rest)].strip()


def summary(body: str, limit: int = NOTES_MAX) -> str:
    """A section's summary: the text above its "### Details" heading (all of it when it has none), cut at a bullet
    boundary to at most `limit` characters, with a link to the full changelog when anything was left out."""
    m = re.search(r"^###\s+Details\s*$", body, re.M)
    short = body[: m.start()].rstrip() if m else body
    more = f"Every change in detail: [CHANGELOG.md]({SERVER}/{REPO}/blob/dev/CHANGELOG.md)."
    cut = len(short) > limit
    if cut:
        room = limit - len(more) - 2
        at = short.rfind("\n- ", 0, room)
        short = short[: at if at > 0 else room].rstrip()
    return short + ("\n\n" + more if m or cut else "")


def unwrap(md: str) -> str:
    """The changelog is wrapped at 120 columns; GitHub shows every newline of a release or discussion as a line
    break, so a paragraph or a bullet becomes one line again. Headings, tables and code stay as written."""
    out, fenced = [], False
    for ln in md.split("\n"):
        s = ln.strip()
        if s.startswith("```"):
            fenced = not fenced
            out.append(ln)
            continue
        new = fenced or not s or s.startswith(("#", "|", ">")) or re.match(r"([-*+]|\d+\.)\s", s)
        prev = out[-1].strip() if out else ""
        if not new and prev and not prev.startswith(("#", "|", "```")):
            out[-1] = out[-1].rstrip() + " " + s
        else:
            out.append(ln)
    return "\n".join(out)


# Which signing secrets the release workflow has: app.yml sets these to "true" or "false" from the secrets (never the
# secrets themselves). All unset: not known here (a local run).
SIGNING_ENV = {"macos": "FORM_SIGN_MACOS", "notarized": "FORM_SIGN_NOTARY", "windows": "FORM_SIGN_WINDOWS"}


def signing_state(environ) -> dict | None:
    """{"macos", "notarized", "windows": bool} from SIGNING_ENV, or None when none of them is set."""
    vals = {k: str(environ.get(v, "") or "").strip().lower() for k, v in SIGNING_ENV.items()}
    if not any(vals.values()):
        return None
    return {k: v == "true" for k, v in vals.items()}


def signing_note(state: dict | None) -> str:
    """What the notes say about signing: nothing when everything is signed or it is not known, else which download
    is unsigned and how to open it."""
    if state is None or all(state.values()):
        return ""
    parts = []
    if not state.get("macos"):
        parts.append("The macOS downloads are not signed with an Apple Developer ID (an ad-hoc signature only) and "
                     "not notarized: the first time, open the app with right-click › Open, or allow it in System "
                     "Settings › Privacy & Security › Open Anyway.")
    elif not state.get("notarized"):
        parts.append("The macOS downloads are signed with a Developer ID but not notarized: the first time, allow "
                     "the app in System Settings › Privacy & Security › Open Anyway.")
    if not state.get("windows"):
        parts.append("The Windows download is not code-signed: SmartScreen may ask you to confirm (More info › Run "
                     "anyway).")
    parts.append("Check what you downloaded against `SHA256SUMS` and its attestation (below).")
    return "\n\n### Signing\n\n" + " ".join(parts)


def notes_for(tag: str, changelog: str, signing: dict | None = None) -> str:
    version = tag[1:] if tag.startswith("v") else tag
    base = version.split("-", 1)[0]
    body = section(changelog, version) or section(changelog, base)
    if body is None:
        body = f"See the [changelog]({SERVER}/{REPO}/blob/main/CHANGELOG.md)."
    else:
        body = unwrap(summary(body))
    verify = (
        "\n\n### Verify the download\n\n"
        "`SHA256SUMS` lists the SHA-256 of every file attached here. Each app bundle also carries a signed build "
        "provenance attestation from the GitHub Actions run that built it:\n\n"
        "```bash\n"
        f"gh attestation verify FORM-macos-arm64.zip --repo {REPO}\n"
        "```\n\n"
        "`form-studio-sbom.spdx.json` is the software bill of materials (SPDX) of this release's source tree, and "
        "`form-studio-<version>.cdx.json` the CycloneDX one of the app as built, with every package in each download "
        "and every file of the module lock it pins; both are attested for each download."
    )
    return body + signing_note(signing) + verify


def pr_line(pr: dict) -> str:
    title = re.sub(r"\s+", " ", pr.get("title") or "").strip()
    user = (pr.get("user") or {}).get("login", "")
    by = f" by @{user}" if user and not user.endswith("[bot]") else ""
    return f"- {title} (#{pr['number']}){by}"


def draft_body(prs: list[dict], since: str | None) -> str:
    groups: dict[str, list[str]] = {}
    for pr in prs:
        names = {lb.get("name") for lb in pr.get("labels") or []}
        group = next((g for lab, g in GROUPS if lab in names), "Other changes")
        groups.setdefault(group, []).append(pr_line(pr))
    order = ["New", "Fixed", "Faster", "Documentation", "Other changes"]
    out = [f"Pull requests merged into `dev` since {since or 'the start'}. Kept up to date by Form Studio's "
           "automation; the CHANGELOG is written from it at release time.", ""]
    for g in order:
        if groups.get(g):
            out += [f"### {g}", ""] + groups[g] + [""]
    if not prs:
        out.append("Nothing merged yet.")
    return "\n".join(out).strip() + "\n"


def proposal_lines(releases: list[dict], subjects: list[str], root: Path | None = None) -> list[str]:
    """The next version, as next_version.py proposes it from the releases, the CHANGELOG and the commit subjects."""
    import next_version
    root = root or Path(__file__).resolve().parents[2]
    try:
        p = next_version.propose("auto", next_version.dev_version((root / "form" / "__init__.py").read_text(encoding="utf-8")),
                                 [r.get("tag_name", "") for r in releases if r.get("tag_name")], releases,
                                 (root / "CHANGELOG.md").read_text(encoding="utf-8"), subjects)
    except (OSError, ValueError) as e:
        return [f"Next version: not proposed ({e}).", ""]
    out = [f"**Next: `{p['tag']}`** ({p['kind']}, {'ready to cut' if p['ready'] else 'not ready yet'}; "
           "proposed by `scripts/ci/next_version.py`, checked by `scripts/ci/release_gate.py` when tagged)."]
    out += [f"- Not ready: {r}" for r in p["reasons"]] + [f"- Note: {n}" for n in p["notes"]]
    return out + [""]


def merge_lines(commits: list[dict]) -> list[str]:
    """The branches merged into dev: each merge commit's first line."""
    rows = []
    for c in commits:
        if len(c.get("parents") or []) < 2:
            continue
        first = ((c.get("commit") or {}).get("message") or "").splitlines()[0].strip()
        head = first.split(":", 1)[0]
        if " into " in head or head.startswith("Merge remote-tracking"):
            continue                       # dev merged into a branch to bring it up to date: not a change of its own
        if first:
            rows.append(f"- {re.sub(r'[<>@]', '', first)[:200]} ({str(c.get('sha', ''))[:7]})")
    return (["### Merged into dev", ""] + rows + [""]) if rows else []


def cmd_draft(a) -> int:
    gh = GitHub(dry_run=a.dry_run)
    releases = gh.paginate(gh.r("/releases"), 200)
    # releases are X.Y.Z only: an old pre-release or a tag with a suffix (-dev.N, -preview.N) never moves the
    # draft's starting point
    published = [r for r in releases if not r.get("draft") and r.get("published_at") and not r.get("prerelease")
                 and re.fullmatch(r"v\d+\.\d+\.\d+", r.get("tag_name") or "")]
    since_tag = published[0]["tag_name"] if published else None
    since_date = published[0]["published_at"] if published else "1970-01-01T00:00:00Z"
    q = f"repo:{gh.repo} is:pr is:merged base:{a.base} merged:>{since_date}"
    import urllib.parse
    prs = []
    for page in range(1, 6):
        res = gh.request("GET", f"/search/issues?q={urllib.parse.quote(q)}&per_page=100&page={page}&sort=created&order=asc")
        items = (res or {}).get("items") or []
        prs += items
        if len(items) < 100:
            break
    commits = []
    if since_tag:
        cmp = gh.request("GET", gh.r(f"/compare/{since_tag}...{a.base}?per_page=250")) or {}
        commits = cmp.get("commits") or []
    subjects = [((c.get("commit") or {}).get("message") or "").splitlines()[0] for c in commits
                if (c.get("commit") or {}).get("message")]
    body = "\n".join(proposal_lines(releases, subjects)) + draft_body(prs, since_tag) + "\n" + \
        "\n".join(merge_lines(commits[::-1][:120]))
    existing = next((r for r in releases if r.get("draft") and r.get("name") == DRAFT_NAME), None)
    if a.dry_run:
        print(body)
        return 0
    write_draft(gh, existing, body, a.base)
    log(f"draft release updated: {len(prs)} pull requests since {since_tag}")
    return 0


def write_draft(gh: GitHub, existing: dict | None, body: str, base: str) -> None:
    """Create or update the draft. The owner's token (FORM_OWNER_TOKEN, the FORM_OPS_TOKEN secret) writes it when it is
    set and can, so the owner's account is its author; a draft the bot made earlier is then made again by the owner.
    Without that token, or when it cannot write here, the workflow's own token does it as before."""
    new = {"tag_name": DRAFT_TAG, "target_commitish": base, "name": DRAFT_NAME, "body": body, "draft": True}
    owner_token = os.environ.get("FORM_OWNER_TOKEN", "")
    if owner_token:
        owner = GitHub(token=owner_token, repo=gh.repo)
        bot_draft = bool(existing) and str((existing.get("author") or {}).get("login", "")).endswith("[bot]")
        try:
            if existing and not bot_draft:
                owner.request("PATCH", gh.r(f"/releases/{existing['id']}"), {"body": body})
            else:
                owner.request("POST", gh.r("/releases"), new)
        except RuntimeError as e:
            log(f"FORM_OPS_TOKEN could not write the draft here ({str(e).split(':', 1)[-1].strip()[:80]}); "
                "the workflow's own token does it")
        else:
            if bot_draft:                    # the bot's draft, replaced by the owner's: removed once that exists
                try:
                    gh.request("DELETE", gh.r(f"/releases/{existing['id']}"))
                except RuntimeError as e:
                    log(f"the earlier draft {existing['id']} was not removed: {str(e)[:120]}")
            return
    if existing:
        gh.request("PATCH", gh.r(f"/releases/{existing['id']}"), {"body": body})
    else:
        gh.request("POST", gh.r("/releases"), new)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("changelog")
    c.add_argument("--tag", required=True)
    c.add_argument("--changelog", default="CHANGELOG.md")
    c.add_argument("--out")
    d = sub.add_parser("draft")
    d.add_argument("--base", default="dev")
    d.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "changelog":
        import os
        text = notes_for(a.tag, Path(a.changelog).read_text(encoding="utf-8"), signing_state(os.environ))
        if a.out:
            Path(a.out).write_text(text + "\n", encoding="utf-8")
        else:
            print(text)
        return 0
    return cmd_draft(a)


if __name__ == "__main__":
    import pathlib as _pl                # a Mac's system python3 (3.9) runs this again with 3.12
    _root = _pl.Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(_root / "scripts" / "ci"))
    import pyver                         # noqa: E402 (scripts/ci/pyver.py)
    pyver.ensure(__file__, _root)
    sys.exit(main())
