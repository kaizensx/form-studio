"""Form Studio's design guidance, written once as Agent Skills: form/guidance/<skill>/SKILL.md plus references/*.md.

Three readers share these files byte for byte:
  * form/design_guide.py: the design_guide MCP tool returns each topic's text from the reference file named in TOPICS;
  * form/mcp_skills.py: the MCP skills extension (io.modelcontextprotocol/skills) serves every file at
    skill://<skill>/<path>, with digests computed from these bytes;
  * scripts/gen_skills.py: writes plugins/form/skills/** (the Claude Code plugin) as an exact copy.

Standard library only: the MCP server, the CLI and the kernel worker import this without the SDK or OCCT.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# design_guide topic -> (skill, file inside the skill). The topic's text is that file's content, unchanged.
TOPICS = {
    "core": ("cad-core", "references/quickstart.md"),
    "contract": ("cad-core", "references/contract.md"),
    "freecad": ("cad-core", "references/freecad.md"),
    "sketch": ("cad-core", "references/sketch.md"),
    "hardware": ("cad-core", "references/hardware.md"),
    "assemblies": ("cad-core", "references/assemblies.md"),
    "large": ("cad-core", "references/large.md"),
    "marks": ("cad-core", "references/marks.md"),
    "robust": ("cad-core", "references/robust.md"),
    "openscad": ("cad-core", "references/openscad.md"),
    "surfacing": ("surfacing-organic", "references/surfacing.md"),
    "mechanisms": ("assemblies-and-mechanisms", "references/mechanisms.md"),
    "organic": ("surfacing-organic", "references/organic.md"),
    "texture": ("texture", "references/texture.md"),
    "aesthetics": ("industrial-design", "references/aesthetics.md"),
    "dfm": ("fdm-engineering", "references/dfm.md"),
    "reference_parts": ("remodel-from-mesh", "references/reference-parts.md"),
    "hybrid": ("remodel-from-mesh", "references/hybrid.md"),
    "game": ("game-asset", "references/game.md"),
    "strength": ("strength-studies", "references/strength.md"),
    "concepts": ("concept-generation", "references/concepts.md"),
    "brief": ("brief-to-contract", "references/brief.md"),
    "recovery": ("failure-recovery", "references/recovery.md"),
    "verify": ("self-verification", "references/verify.md"),
    "tolerances": ("dimensioning-and-tolerances", "references/tolerances.md"),
    "snaps": ("snap-fits-and-living-hinges", "references/snaps.md"),
    "grips": ("grips-and-ergonomics", "references/grips.md"),
    "processes": ("sheet-metal-and-cnc", "references/processes.md"),
}

# The index (design_guide(topic="index")): every skill once, grouped by the moment it is needed. A skill missing
# here, or listed twice, fails tests/test_guidance_index.py.
GROUPS = (
    ("Start", ("intake", "concept-generation", "brief-to-contract", "staged-design")),
    ("Write and change", ("cad-core", "parametric-design", "failure-recovery", "explore-variants")),
    ("Kinds of design", ("industrial-design", "surfacing-organic", "grips-and-ergonomics", "texture",
                         "assemblies-and-mechanisms", "snap-fits-and-living-hinges", "hardware-integration",
                         "dimensioning-and-tolerances", "modular-storage", "remodel-from-mesh", "game-asset")),
    ("Check", ("self-verification", "design-review", "strength-studies")),
    ("Make", ("sheet-metal-and-cnc", "fdm-engineering", "fit-calibration", "verify-print", "print-feedback",
              "release")),
)

# words of a brief -> a topic to read as well (staged.topics_for): whole words, lower case, as staged._words gives
# them (a hyphenated word also by its parts, a plural also without its s)
TOPIC_WORDS = {
    "snaps": ("snap", "snap-fit", "snapfit", "clip", "latch", "detent", "click", "living"),
    "grips": ("handle", "grip", "knob", "ergonomic", "ergonomics", "thumbwheel"),
    "tolerances": ("tolerance", "press-fit", "interference", "clearance", "bearing", "shaft", "reamed", "sliding"),
    "processes": ("cnc", "milled", "machined", "machining", "laser", "waterjet", "bent", "moulded", "molded",
                  "moulding", "molding", "injection"),
    "large": ("engine", "v6", "v8", "v10", "v12", "v16", "w12", "transmission", "drivetrain", "gearbox", "conveyor",
              "machine", "excavator", "locomotive"),
}
LARGE_PARTS = 20         # a brief that counts this many parts (or bolts, pistons...) reads the large-assemblies guide

# cad-core's worked examples: Python sources in a fenced block, so they read as Markdown
EXAMPLES = {"recipe": ("cad-core", "references/example-recipe.md"),
            "features": ("cad-core", "references/example-features.md")}

# skills listed only when the part of Form Studio they describe is in this build
REQUIRES = {"game-asset": "game"}

_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_FENCE = re.compile(r"\A```python\n(.*)```\n\Z", re.S)


def game_available() -> bool:
    """Is the game-asset pipeline (form/game) in this build?"""
    return (ROOT.parent / "game" / "__init__.py").is_file()


def available(skill: str) -> bool:
    need = REQUIRES.get(skill)
    return need != "game" or game_available()


def _overlay(bundled: bool) -> dict:
    """{"<skill>/<rel>": text} from Form Studio Live (form/live, checked there), or {} for the bundled files only."""
    if bundled:
        return {}
    try:
        from ..live import overlay
        return overlay.guidance_files()
    except Exception:                                    # noqa: BLE001 - Live never stops the bundled guidance
        return {}


def skills(all_: bool = False, bundled: bool = False) -> list[str]:
    """Skill names, sorted: every folder here with a SKILL.md (all_=False leaves out skills this build lacks), and the
    skills a Live pack adds (bundled=True: this build's own only)."""
    out = {p.parent.name for p in ROOT.glob("*/SKILL.md") if _NAME.match(p.parent.name)}
    out |= {k.split("/", 1)[0] for k in _overlay(bundled) if k.endswith("/SKILL.md")}
    out = sorted(out)
    return out if all_ else [s for s in out if available(s)]


def files(skill: str, bundled: bool = False) -> list[str]:
    """Every file of a skill, as paths relative to its folder ("SKILL.md" first, then sorted). A Live pack may add
    reference files (bundled=True: this build's own only)."""
    base = ROOT / skill
    out = {p.relative_to(base).as_posix() for p in base.rglob("*")
           if p.is_file() and not any(part.startswith((".", "__")) for part in p.relative_to(base).parts)} \
        if _NAME.match(skill) and base.is_dir() else set()
    out |= {k.split("/", 1)[1] for k in _overlay(bundled) if k.split("/", 1)[0] == skill}
    if "SKILL.md" not in out:
        return []
    out.discard("SKILL.md")
    return ["SKILL.md", *sorted(out)]


def read_bytes(skill: str, rel: str = "SKILL.md", bundled: bool = False) -> bytes:
    """The exact bytes of one file: a Live pack's version when one is in use (form/live checked it, including that it
    was written against this build's file), else the bundled file. bundled=True: always the bundled file
    (scripts/gen_skills.py, which writes the plugin copy). Refuses names outside the skill folders."""
    if not _NAME.match(skill) or rel not in files(skill, bundled=bundled):
        raise KeyError(f"{skill}/{rel}")
    live = _overlay(bundled).get(f"{skill}/{rel}")
    if live is not None:
        return live.encode("utf-8")
    return (ROOT / skill / rel).read_bytes()


def read(skill: str, rel: str = "SKILL.md") -> str:
    """The file as text, with \n line ends whatever the checkout wrote: a Windows checkout with autocrlf has \r\n in
    every file, and the worked example's fenced block was not found in it (design_guide could not be loaded)."""
    return read_bytes(skill, rel).decode("utf-8").replace("\r\n", "\n")


def frontmatter(text: str) -> dict[str, str]:
    """The YAML frontmatter of a SKILL.md: one `key: value` per line (plain or quoted scalars only)."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n")      # a Windows checkout may give CRLF line ends
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise ValueError("SKILL.md must begin with YAML frontmatter")
    out: dict[str, str] = {}
    for line in m.group(1).splitlines():
        k, sep, v = line.partition(":")
        if not sep or not k.strip():
            raise ValueError(f"frontmatter line is not `key: value`: {line!r}")
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        out[k.strip()] = v
    return out


def body(skill: str) -> str:
    """A skill's SKILL.md without its frontmatter: what design_guide(topic=<skill name>) returns."""
    text = read(skill)
    m = re.match(r"---\n.*?\n---\n+", text, re.S)
    return text[m.end():] if m else text


def when(skill: str) -> str:
    """When to use a skill: its description from "Use when" on (every description has one)."""
    d = frontmatter(read(skill))["description"]
    i = d.find("Use when")
    return d[i:] if i >= 0 else d


def topics_of(skill: str) -> list[str]:
    """The design_guide topics whose text lives in this skill."""
    return [t for t, (s, _rel) in TOPICS.items() if s == skill]


def index() -> list[dict]:
    """Every skill of this build with when to use it and its topics, in GROUPS order (a skill no group names comes
    last, under "More")."""
    have = skills()
    out, seen = [], set()
    for group, names in (*GROUPS, ("More", tuple(have))):
        for s in names:
            if s in have and s not in seen:
                seen.add(s)
                out.append({"skill": s, "group": group, "when": when(s), "topics": topics_of(s)})
    return out


def index_text() -> str:
    """The index as the text design_guide(topic="index") returns."""
    lines = ['GUIDES: which one to read, and when. design_guide(topic="<name>") returns a guide; the topics in',
             "brackets are its longer references, with tables and worked examples that build. Read the one for the",
             "kind of work in front of you, not all of them."]
    group = None
    for row in index():
        if row["group"] != group:
            group = row["group"]
            lines += ["", group.upper()]
        tops = f" [{', '.join(row['topics'])}]" if row["topics"] else ""
        lines.append(f"  {row['skill']}{tops}: {row['when']}")
    return "\n".join(lines) + "\n"


def topics_for_words(words) -> list[str]:
    """Topics a brief's words call for (TOPIC_WORDS), in TOPICS order."""
    ws = set(words)
    hit = {t for t, keys in TOPIC_WORDS.items() if ws & set(keys)}
    if {"sheet", "metal"} <= ws:
        hit.add("processes")
    return [t for t in TOPICS if t in hit]


def topic_text(name: str) -> str:
    skill, rel = TOPICS[name]
    return read(skill, rel)


def topic_skill(name: str) -> tuple[str, str]:
    """(skill, file) that holds a design_guide topic."""
    return TOPICS[name]


def example(kind: str) -> str:
    """A worked example's Python source (the fenced block of its reference file)."""
    skill, rel = EXAMPLES[kind]
    m = _FENCE.match(read(skill, rel))
    if not m:
        raise ValueError(f"{skill}/{rel} must hold exactly one ```python block")
    return m.group(1)
