"""Write the worker's data from the repository, so the worker and the server setup share one source.

    python scripts/discord/export_config.py          # worker/config.json and worker/data.json

config.json comes from server.py and is checked in (tests/test_discord_bot.py fails when it is stale).
data.json is what /docs, /tool and /recipe search: the headings of the documentation, every agent tool in
docs/MCP.md and the built-in building blocks' parameters (read from form/recipes without importing them). It changes
whenever the docs do, so it is not checked in: the deploy (.github/workflows/discord-bot.yml) and the tests write it.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import server as S  # noqa: E402

OUT = HERE / "worker" / "config.json"
DATA = HERE / "worker" / "data.json"
BLOB_MAIN = S.REPO + "/blob/main/"


def config() -> dict:
    return {
        "site": S.SITE, "docs": S.DOCS, "repo": S.REPO, "icon": S.ICON, "invite": S.INVITE,
        "names": S.NAMES,
        "aliases": S.aliases(),
        "roles": S.R,
        "role_emoji": S.ROLE_EMOJI,
        "staff": ["Maintainer", "Moderator"],
        "levels": [[lv, name] for lv, name in S.LEVELS],
        "picker": [[k, p, names] for k, p, names in S.ROLE_PICKER],
        "guides": [[title, tag, summary, S.GUIDE_URL + slug + ".md"] for slug, title, tag, _, summary in S.GUIDES],
        "help_guides": S.HELP_GUIDES,
        "docs_pages": [[name, url] for name, url in S.DOC_PAGES],
        "xp": S.XP,
        "challenges": S.CHALLENGES,
        "faq": [list(f) for f in S.FAQ],
        "sponsors": S.SPONSORS,
        "sponsor_text": S.SPONSOR_TEXT,
        "antispam": S.ANTISPAM,
        "welcome_dm": S.WELCOME_DM,
        "welcome_dm_text": S.WELCOME_DM_TEXT,
    }


def render() -> str:
    return json.dumps(config(), indent=1, ensure_ascii=False) + "\n"


# ---- data.json -------------------------------------------------------------------------------------------------------
def slug(heading: str) -> str:
    """GitHub's anchor for a heading."""
    h = re.sub(r"[^\w\- ]", "", heading.strip().lower().replace("`", ""))
    return h.replace(" ", "-")


def plain(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(^|\s)[-+] ", " ", text)
    text = re.sub(r"[*_`>#|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def headings(md: str, *, skip_tools: bool = False) -> list[tuple[str, str]]:
    """(heading, the first sentence or two under it) for every ## and ### heading outside code blocks."""
    out, fenced, cur, para = [], False, None, []
    lines = md.splitlines() + ["## "]
    for ln in lines:
        if ln.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = re.match(r"^(#{2,3}) (.*)$", ln)
        if m:
            if cur is not None:
                out.append((cur, plain(" ".join(para))[:180]))
            cur, para = m.group(2).strip(), []
            if skip_tools and re.match(r"^`[a-z_]+`$", cur):
                cur = None
            continue
        if cur is not None and len(" ".join(para)) < 200 and ln.strip() and not ln.startswith(("|", "*Read-only")):
            para.append(ln.strip())
    return [(h, s) for h, s in out if h]


def docs_index() -> list[list[str]]:
    """[page, heading, url, snippet] for every heading of the pages /docs searches, and the community guides."""
    out = []
    for page, rel in S.DOC_SOURCES:
        p = ROOT / rel
        if not p.exists():
            continue
        out.append([page, page, BLOB_MAIN + rel, ""])
        for h, snip in headings(p.read_text(encoding="utf-8"), skip_tools=rel.endswith("MCP.md")):
            out.append([page, plain(h), f"{BLOB_MAIN}{rel}#{slug(h)}", snip])
    for g_slug, title, *_ in S.GUIDES:
        p = S.GUIDE_DIR / f"{g_slug}.md"
        if p.exists():
            url = f"{S.GUIDE_URL}{g_slug}.md"
            out.append([title, title, url, ""])
            for h, snip in headings(p.read_text(encoding="utf-8")):
                out.append([title, plain(h), f"{url}#{slug(h)}", snip])
    return out


def tools() -> list[list]:
    """[name, summary, read_only] for every tool in docs/MCP.md."""
    md = (ROOT / "docs" / "MCP.md").read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"^### `([a-z_0-9]+)`\n(.*?)(?=^### |^## |\Z)", md, re.M | re.S):
        body = m.group(2)
        ro = "*Read-only.*" in body
        paras = [p for p in re.split(r"\n\s*\n", body) if p.strip() and not p.strip().startswith(("*Read-only", "|"))]
        out.append([m.group(1), plain(paras[0])[:400] if paras else "", ro])
    return out


def _const(node):
    try:
        return ast.literal_eval(node)
    except ValueError:
        return None


def recipes() -> list[dict]:
    """The built-in building blocks (form/recipes LIBRARY): id, title, summary, category and parameters, read from
    the source with ast (no CAD kernel needed)."""
    init = ast.parse((ROOT / "form" / "recipes" / "__init__.py").read_text(encoding="utf-8"))
    library = next(_const(n.value) for n in init.body if isinstance(n, ast.Assign)
                   and any(getattr(t, "id", "") == "LIBRARY" for t in n.targets))
    out = []
    for rid in library:
        tree = ast.parse((ROOT / "form" / "recipes" / f"{rid}.py").read_text(encoding="utf-8"))
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            attrs = {t.id: n.value for n in cls.body if isinstance(n, ast.Assign) for t in n.targets
                     if isinstance(t, ast.Name)}
            if _const(attrs.get("id")) != rid:
                continue
            params = []
            for call in getattr(attrs.get("params"), "elts", []):
                if not isinstance(call, ast.Call):
                    continue
                args = [_const(a) for a in call.args]
                kw = {k.arg: _const(k.value) for k in call.keywords}
                names = ("key", "label", "default", "min", "max", "step", "unit", "group", "feature", "doc")
                p = dict(zip(names, args)) | {k: v for k, v in kw.items() if k in names}
                if p.get("key"):
                    params.append([p["key"], p.get("label", ""), p.get("default"), p.get("min"), p.get("max"),
                                   p.get("unit", "mm"), (p.get("doc") or "")[:160]])
            out.append({"id": rid, "title": _const(attrs.get("title")) or rid,
                        "summary": _const(attrs.get("summary")) or "", "category": _const(attrs.get("category")) or "",
                        "params": params})
    return out


def data() -> dict:
    return {"docs": docs_index(), "tools": tools(), "recipes": recipes()}


def write_data() -> Path:
    DATA.write_text(json.dumps(data(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return DATA


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(render(), encoding="utf-8")
    write_data()
    print(OUT.relative_to(ROOT), DATA.relative_to(ROOT))
