"""docs/BENCHMARKS.md and site/benchmarks.html, written from docs/benchmarks/*.json and nothing else.

Every row is printed, failures included, with the commit, branch, machine and date it was measured on.
"""
from __future__ import annotations

import html
import re
import importlib.util
import math
from pathlib import Path

from . import CADBENCH_JSON, ROOT, SUITES, SUITES_JSON, load
from .cadbench import DIGEST, SOURCES

DOC = ROOT / "docs" / "BENCHMARKS.md"
PAGE = ROOT / "site" / "benchmarks.html"
REPO = "https://github.com/kaizensx/form-studio"
OWNER_CMD = ("form bench cadbench --download ~/cadbench-v3\n"
             "form bench cadbench --check --tasks ~/cadbench-v3 --model <model id>\n"
             "form bench cadbench --tasks ~/cadbench-v3 --agent claude-code --model <model id> --effort <effort> --yes")
MODES = (("create", "Create", 30), ("create_edit", "Create and edit", 30), ("image_to_cad", "Image to CAD", 40))
# A bench run's key: its own, spend-capped (written on the page beside the command).
KEY_NOTE = ("Use an API key made for the benchmark alone, with a spending limit set on the account: the key "
            "reaches the agent inside the container, and although the harness replaces its value (and anything "
            "shaped like an Anthropic key) in every file it keeps, a key that can spend little and is revoked after "
            "the run is the safe choice.")


def num(x) -> str:
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        if math.isnan(x):
            return "NaN"
        if x == 0:
            return "0"
        return f"{x:.6g}"
    if isinstance(x, (list, tuple)):
        return "(" + ", ".join(num(v) for v in x) + ")"
    return "" if x is None else str(x)


def pct(x) -> str:
    return "" if x is None else f"{100 * x:.2f} %"


def _tol(r: dict) -> str:
    t = r.get("tolerance")
    if t in (None, "") or isinstance(t, str):
        return "" if t is None else str(t)
    return f"{100 * t:g} %" if r.get("relative") else num(t)


def _err(r: dict) -> str:
    e = r.get("error")
    if e is None or isinstance(e, str):
        return ""
    return f"{100 * e:.3g} %" if r.get("relative") else num(e)


def _src(entry: dict) -> str:
    c = (entry.get("commit") or "")[:10]
    b = entry.get("branch") or ""
    return f"{c}" + (f" ({b})" if b and b not in ("HEAD",) else "") + (" with local changes" if entry.get("dirty") else "")


def _suites() -> list[tuple[dict, dict | None]]:
    saved = load(SUITES_JSON, {"suites": {}})["suites"]
    return [(s, saved.get(s["id"])) for s in SUITES]


def _cad() -> dict:
    return load(CADBENCH_JSON, {"runs": []})


# ---- Markdown ---------------------------------------------------------------------------------------------------

def markdown() -> str:
    cad = _cad()
    out = ["# Benchmarks", "",
           "Every number here comes from a run you can repeat, with the commit, the machine and the date it ran on. "
           "Failures are printed with the rest. This page is written by `form bench publish` from "
           "`docs/benchmarks/suites.json` and `docs/benchmarks/cadbench.json`; never edit it by hand.", ""]
    out += ["## Parametric CAD Bench v3", "",
            f"[Parametric CAD Bench v3]({SOURCES['paper']}) (Chen, Xia and Mao, 2026) gives an agent 100 FreeCAD tasks: "
            "30 text to CAD, 30 create then edit, 40 engineering drawing to CAD. A separate verifier scores the saved "
            "model's geometry and its consistency with a held-back specification, between 0 and 1. The tasks "
            f"([`gnucleus-ai/cad-bench@v3`]({SOURCES['tasks']}), content digest `{DIGEST}`), their reference models and "
            f"the [submission tools]({SOURCES['submission']}) are Apache-2.0; the [scorer]({SOURCES['validator']}) is "
            "Apache-2.0 too. FreeCAD and its geometry kernel are LGPL-2.1.", ""]
    real = [r for r in cad.get("runs", []) if not r.get("standin")]
    stand = [r for r in cad.get("runs", []) if r.get("standin")]
    if not real:
        out += ["**Score: pending a run with a real model.** The harness, the scoring and the plumbing are proven "
                "below; the score itself needs an agent and model run with their owner's account. To run it:", "",
                "```", OWNER_CMD, "```", "",
                "That writes the results into `docs/benchmarks/cadbench.json` and this page. A full run is 100 tasks "
                "with up to 9000 s each; the spending stop per task is `--budget-usd` (default 20). `--check` runs nothing: it "
                "lists what is ready (the tasks, Docker for the task's images, the model) and what "
                "blocks a score, with the most the run may spend; a run with a model starts only with `--yes`.", "",
                KEY_NOTE, ""]
    for r in real + stand:
        out += _cad_run_md(r)
    p = cad.get("parity")
    if p:
        out += ["### Scorer parity", "",
                f"{p['what']}. Every row must be 1.0. Measured {p['date']} on {p['machine']}, commit "
                f"`{(p.get('commit') or '')[:10]}`.", "", "| Task | Mode | Reward |", "|---|---|---|"]
        out += [f"| `{x['task']}` | {x['mode']} | {num(x['reward'])} |" for x in p["rows"]]
        out.append("")
    out += ["### How Form Studio runs it", "",
            "- **Where:** each trial runs inside the task's own environment image (`environment/Dockerfile`: FreeCAD "
            "1.1.0 from conda-forge), with Form Studio's MCP server installed beside it in `/opt/form` "
            "(`form/bench/container.py`). `/app` is the agent's folder, as the task says; nothing of `tests/` or "
            "`solution/` is in the image or the container (a search of the whole container for reference models, "
            "`spec.json` and the grader runs before every trial and must find nothing), and no host folder is mounted. "
            "Network: none without a model; with one, an internal network whose only way out is a proxy that allows "
            "the model provider's host alone (`form/bench/egress.py`).",
            "- **Agent:** the agent's own CLI with its own tools, an unrestricted shell inside the container, file "
            "edits accepted in `/app`, and Form Studio's MCP tools. Effort max, the task's own 9000 s, a per-task stop "
            "of $20. A tool call refused inside `/app` fails the trial: it is listed to run again, never scored zero.",
            "- **Prompt:** each task's `instruction.md` as published, after a frozen neutral preamble (the folder, "
            "that Form Studio's tools are there, that nobody answers questions, that the task text is the whole "
            "contract); its text and SHA-256 are in every result. No chat system prompt, no route, no hints.",
            "- **Scoring:** after the agent ends, `answer.py` runs again alone in a fresh container and what it writes "
            "is scored, by the task's own `tests/test.sh` and `run_scorer.py` in the image its `tests/Dockerfile` "
            "builds (FreeCAD 1.1.0, gnucleus-freecad-validator 0.6.0), with no network. The files the agent left are "
            "scored too and kept beside it. Failures and missing files count zero; mode means are over 30, 30 and 40 "
            "tasks, as on the leaderboard. A merge with fewer tried tasks than the set refuses to publish.",
            "- **Kept per trial:** the prompt, the trajectory, the agent's log, every file in `/app`, the clean "
            "rerun, both verifier outputs, per-tool timings, the MCP server's and the container's peak memory.",
            "- **Credentials:** the model key goes to the container through the environment, never on a command "
            "line; every file the run keeps has the key's value, and anything shaped like an Anthropic key, replaced "
            "with `[redacted]` before it is kept or uploaded. " + KEY_NOTE,
            "- **Not a leaderboard entry:** the conditions are the leaderboard's, but the run is not a Harbor job.", ""]
    out += ["## Form Studio's own suites", "",
            "Each suite compares a value Form Studio computes with a published one. `form bench run --save` runs them; "
            "each runs on the source tree that has its code, and says which.", "",
            "| Suite | Rows | Pass | Fail | Source | Machine | Date | Time |", "|---|---|---|---|---|---|---|---|"]
    for s, e in _suites():
        if not e:
            out.append(f"| {s['title']} | | | | not run yet | | | |")
        elif not e.get("available"):
            out.append(f"| {s['title']} | 0 | | | not in this build: {e.get('reason', '')} | {e['machine']} | {e['date']} | |")
        else:
            out.append(f"| [{s['title']}](#{s['id']}) | {len(e['rows'])} | {e['passed']} | {e['failed']} | `{_src(e)}` | "
                       f"{e['machine']} | {e['date']} | {e['seconds']} s |")
    out.append("")
    for s, e in _suites():
        if not e or not e.get("available"):
            continue
        out += [f"<a id=\"{s['id']}\"></a>", f"### {s['title']}", "",
                f"Wave {s['wave']}. {len(e['rows'])} rows, {e['passed']} pass, {e['failed']} fail. Commit `{_src(e)}`, "
                f"{e['machine']}, Python {e.get('python', '')}, {e['date']}."
                + (f" Versions: {', '.join(f'{k} {v}' for k, v in e['versions'].items())}." if e.get("versions") else "")
                + (f" Not in the tree of {e['absent_on']['commit'][:10]} ({e['absent_on']['date']}): "
                   f"{e['absent_on']['reason']}." if e.get("absent_on") else ""), "",
                "| Group | Quantity | Expected | Computed | Unit | Error | Accepted | Result | Source |",
                "|---|---|---|---|---|---|---|---|---|"]
        for r in e["rows"]:
            cells = [r["group"], r["item"], num(r["expected"]), num(r["got"]), r.get("unit", ""), _err(r), _tol(r),
                     "pass" if r["pass"] else "**FAIL**", (r.get("source") or "") + (f"; {r['note']}" if r.get("note") else "")]
            out.append("| " + " | ".join(str(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _shown_version(v) -> str:
    """A run's Form Studio version as the page shows it: a plain X.Y.Z, or "—" for a number from before the 1.0.0
    launch (those builds carried a suffix such as -dev; the release line never does), which no release matches."""
    import re
    return str(v) if re.fullmatch(r"\d+\.\d+\.\d+", str(v or "")) else "— (a build from before the 1.0.0 launch)"


def _cad_run_md(r: dict) -> list[str]:
    s = r["summary"]
    who = "Stand-in agent (deterministic, no model): proves the plumbing, is not a score" if r.get("standin") else \
        f"{r['agent']}, model {r['model']}, effort {r.get('effort', 'default')}"
    out = [f"### {who}", "",
           f"{s['tasks']} of 100 tasks" + ("" if s.get("complete") else " (a subset: not comparable with the leaderboard)")
           + f". Mean reward **{num(s['mean_reward'])}**; scored {s['scored']}, errors {s['errors']}, perfect "
           f"{s['perfect']}. Form Studio {_shown_version(r.get('form_version'))}, commit `{r['commit'][:10]}`"
           + (" with local changes" if r.get("dirty") else "") + f", {r['machine']}, FreeCAD on the host: "
           f"{r['freecad_on_host']}, {r['date']}.", "",
           "| Mode | Tasks | Mean reward |", "|---|---|---|"]
    for m, label, _n in MODES:
        x = s["modes"].get(m)
        if x:
            out.append(f"| {label} | {x['tasks']} | {num(x['mean_reward'])} |")
    out += ["", "| Task | Mode | Reward | Geometry | Spec | Files | Form Studio tools | Seconds | Why |",
            "|---|---|---|---|---|---|---|---|---|"]
    for t in r["trials"]:
        d = t.get("details") or {}
        geo = d.get("geometry_similarity", (d.get("target") or {}).get("geometry_similarity"))
        spec = d.get("cad_spec_consistency", (d.get("target") or {}).get("cad_spec_consistency"))
        why = t.get("error") or d.get("reason") or d.get("geometry_similarity_reason") or \
            (d.get("target") or {}).get("geometry_similarity_reason") or ""
        ag = t.get("agent") or {}
        out.append(f"| `{t['id']}` | {t['mode']} | {num(t.get('reward'))} | {num(geo)} | {num(spec)} | "
                   f"{', '.join(t.get('answers') or []) or 'none'} | {', '.join(ag.get('form_tools') or []) or 'none'} | "
                   f"{num(ag.get('seconds'))} | {str(why)[:160].replace('|', '/')} |")
    out.append("")
    return out


# ---- HTML -------------------------------------------------------------------------------------------------------

def _chrome():
    spec = importlib.util.spec_from_file_location("site_chrome", ROOT / "site" / "tools" / "chrome.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _md_inline(s: str) -> str:
    """Escape, then `code`, **bold** and [text](url) of the Markdown cells above."""
    import re
    s = html.escape(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)]+|#[^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def _layout(body: list[str], md: list[str]) -> list[str]:
    """The page as a reader takes it in: the heading and lede, an index of the suites, one summary card per suite
    (its headline numbers and its pass state), then each suite's detail in a section closed by default
    (site/js/page.js opens the one a link points at, and shows a long table ten rows at a time)."""
    rows = {}
    for line in md:                                   # the own suites' summary table: | [title](#id) | rows | pass | fail | ...
        m = re.match(r"\| \[(.+?)\]\(#([\w-]+)\) \| (\d+) \| (\d+) \| (\d+) \| (.*?) \| (.*?) \| (.*?) \| (.*?) \|", line)
        if m:
            rows[m.group(2)] = {"title": m.group(1), "rows": int(m.group(3)), "pass": int(m.group(4)), "fail": int(m.group(5)),
                                "date": m.group(8)}
    score = next((re.sub(r"<[^>]+>", "", b) for b in body if b.startswith("<p><strong>Score")), "")
    head, suites, cur, intro_own = [], [], None, []
    for b in body:
        if b.startswith("<h2>"):
            title = re.sub(r"<[^>]+>", "", b)
            if "CAD Bench" in title:
                cur = {"id": "cadbench", "title": title, "level": 2, "parts": []}
                suites.append(cur)
            else:                                         # "Form Studio's own suites": its words lead the own suites
                cur = None
                intro_own.append(b)
            continue
        m = re.match(r'<a id="([\w-]+)"></a>', b)
        if m and m.group(1) in rows:
            cur = {"id": m.group(1), "title": rows[m.group(1)]["title"], "level": 3, "parts": []}
            suites.append(cur)
            continue
        if cur is None:
            (intro_own if intro_own else head).append(b)
        elif b.startswith("<h3>") and cur["level"] == 3 and not cur["parts"]:
            continue                                      # the suite's own heading: its section's summary says it
        else:
            cur["parts"].append(b)
    intro_own = [b for b in intro_own if not b.startswith('<div class="tablewrap">')]   # the cards say what it said

    def state(sid: str) -> tuple[str, str, str]:
        if sid == "cadbench":
            return "pending", "Score pending", score.split(".")[0] if score else ""
        r = rows[sid]
        ok = r["fail"] == 0
        return ("pass" if ok else "fail"), (f"{r['pass']} of {r['rows']} pass" if ok else f"{r['fail']} of {r['rows']} fail"), \
            f"Run {r['date']}"
    cards, index, sections = [], [], []
    for su in suites:
        cls, chip, sub = state(su["id"])
        index.append(f'<a href="#{su["id"]}">{html.escape(su["title"].split(":")[0])}</a>')
        cards.append(f'<a class="bm-card" href="#{su["id"]}"><span class="bm-chip {cls}">{html.escape(chip)}</span>'
                     f'<b>{html.escape(su["title"])}</b><span>{html.escape(sub)}</span></a>')
        sections.append(f'<section class="bm-suite" id="{su["id"]}"><details><summary><span class="bm-t">{html.escape(su["title"])}</span>'
                        f'<span class="bm-chip {cls}">{html.escape(chip)}</span></summary>\n' + "\n".join(su["parts"]) + "\n</details></section>")
    return (head + [f'<nav class="bm-index" aria-label="Suites">{"".join(index)}</nav>',
                    '<h2 id="summary">Summary</h2>', f'<div class="bm-cards">{"".join(cards)}</div>',
                    '<h2 id="detail">Each suite</h2>'] + intro_own[1:] + sections)


def page() -> str:
    """The Markdown above as the site's page, in the style of the hand-written pages."""
    md = markdown().splitlines()
    body, i = [], 0
    while i < len(md):
        line = md[i]
        if line.startswith("```"):
            j = i + 1
            code = []
            while j < len(md) and not md[j].startswith("```"):
                code.append(md[j])
                j += 1
            body.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            i = j + 1
            continue
        if line.startswith("|") and i + 1 < len(md) and md[i + 1].startswith("|---"):
            head = [c.strip() for c in line.strip("|").split(" | ")]
            rows = []
            j = i + 2
            while j < len(md) and md[j].startswith("|"):
                rows.append([c.strip().replace("\\|", "|") for c in md[j].strip().strip("|").split(" | ")])
                j += 1
            # a last column that explains a row ("Why") reads as a line under that row, across the whole table, so the
            # other columns keep their width and a long reason never squeezes into a narrow column
            note = head[-1] == "Why"
            cols = head[:-1] if note else head
            th = "".join(f"<th>{_md_inline(h)}</th>" for h in cols)
            trs = []
            for r in rows:
                tds = []
                for c in (r[:-1] if note else r):
                    cls = ' class="r-pass"' if c == "pass" else ' class="r-fail"' if c == "**FAIL**" else ""
                    tds.append(f"<td{cls}>{_md_inline(c)}</td>")
                trs.append(("<tr class=\"has-note\">" if note and r[-1] else "<tr>") + "".join(tds) + "</tr>")
                if note and r[-1]:
                    trs.append(f'<tr class="note"><td colspan="{len(cols)}" data-label="Why">{_md_inline(r[-1])}</td></tr>')
            body.append(f'<div class="tablewrap"><table>\n<thead><tr>{th}</tr></thead>\n<tbody>\n' + "\n".join(trs)
                        + "\n</tbody></table></div>")
            i = j
            continue
        if line.startswith("<a id="):
            body.append(line)
        elif line.startswith("# "):
            body.append(f"<h1>{_md_inline(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{_md_inline(line[3:])}</h2>")
        elif line.startswith("### "):
            body.append(f"<h3>{_md_inline(line[4:])}</h3>")
        elif line.startswith("- "):
            items = []
            while i < len(md) and md[i].startswith("- "):
                items.append(f"<li>{_md_inline(md[i][2:])}</li>")
                i += 1
            body.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif line.strip():
            body.append(f"<p>{_md_inline(line)}</p>")
        i += 1
    if body and body[1].startswith("<p>"):
        body[1] = body[1].replace("<p>", '<p class="lede">', 1)
    body = _layout(body, md)
    ch = _chrome()
    desc = ("Form Studio's benchmarks: Parametric CAD Bench v3 through Form Studio's tools, and its own verification "
            "suites, every row with its commit, machine and date.")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Benchmarks · Form Studio</title>
<meta name="description" content="{html.escape(desc)}">
<meta name="theme-color" content="#1c1d20" media="(prefers-color-scheme: dark)">
<meta name="theme-color" content="#eeece8" media="(prefers-color-scheme: light)">
<link rel="canonical" href="https://kaizensx.github.io/form-studio/benchmarks.html">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Form Studio">
<meta property="og:title" content="Benchmarks · Form Studio">
<meta property="og:description" content="Every score with its commit, machine and date, failures included.">
<meta property="og:image" content="https://kaizensx.github.io/form-studio/assets/og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="favicon.ico" sizes="48x48">
<link rel="icon" type="image/svg+xml" href="assets/favicon.svg">
<link rel="apple-touch-icon" href="assets/apple-touch-icon.png">
<link rel="manifest" href="manifest.webmanifest">
<link rel="preload" href="fonts/Geist.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="css/site.css">
<script>document.documentElement.classList.add("js");try{{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<script type="module" src="js/nav.js"></script>
</head>
<body>
{ch.nav("", "")}

<div class="wrap measure">
<main id="main" class="prose">
{chr(10).join(body)}
</main>
</div>

{ch.foot("")}
</body>
</html>
"""


def publish() -> dict:
    DOC.write_text(markdown(), encoding="utf-8")
    PAGE.write_text(page(), encoding="utf-8")
    return {"markdown": str(DOC), "page": str(PAGE)}
