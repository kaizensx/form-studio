"""Publishing Form Studio Live: what scripts/live/*.py run. Standard library only (signing uses the `cryptography`
package when it is installed, else form/modules/ed25519.py). docs/plans/2026-12-04-live-channel.md §8.

The sources live in this repository under live/:

    live/lines/<line>/line.json            {"app": {"min": "1.1.0", "below": "1.2.0"}, "rollout": 100}
    live/lines/<line>/remedies/*.json      one remedy or a list; each with "tests": {"match": [...], "no_match": [...]}
    live/lines/<line>/guidance/<skill>/<file>   replaced or added guidance files
    live/lines/<line>/guidance.json        {"<skill>/<file>": {"base_sha256": "<the bundled file it replaces>"}}
    live/lines/<line>/agent_text.json      {"instructions_append", "prompt_append", "adapter_append": {id: text}}
    live/lines/<line>/materials.json       {"patch": {material: {"properties": {prop: {value, unit, source, url, quote}}}}}
    live/lines/<line>/pointers.json        {"library_min_tag", "modules_bad_tags"}
    live/lines/<line>/recipes.signed.json  root-signed install recipe changes (scripts/live/sign_root.py, owner only)
    live/surfaces/<version>.json           what each released version has (surface_manifest; written at release)

and the published files:

    live/packs/pack-<sha12>.json.gz        immutable packs (never replaced or deleted)
    live/lines/<line>/built.json           the index entry of the line's newest pack (build)
    live/revoked.json                      SHA-256s of packs never to use again
    live/v1/index.json                     the signed index (sign): the only file that changes in place
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
from pathlib import Path

from . import actions
from . import verify as V
from .keys import key_id

EXPIRES_DAYS = 45


class BuildError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


# ---- keys and signatures --------------------------------------------------------------------------------------------

def public_key(seed: bytes) -> str:
    from ..modules import ed25519
    return ed25519.public_key(seed).hex()


def sign(seed: bytes, message: bytes) -> bytes:
    """Ed25519. The `cryptography` package (constant time) when it is installed, else the reference code."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        return Ed25519PrivateKey.from_private_bytes(seed).sign(message)
    except ImportError:
        from ..modules import ed25519
        return ed25519.sign(seed, message)


def seeds_from(value: str) -> list[bytes]:
    """Private seeds from a secret's text: 64 hex digits each, comma or whitespace separated (two during a rotation)."""
    out = []
    for part in re.split(r"[\s,]+", (value or "").strip()):
        if part:
            if not re.fullmatch(r"[0-9a-fA-F]{64}", part):
                raise ValueError("A signing key is 64 hex digits (the file scripts/live/keygen.py wrote).")
            out.append(bytes.fromhex(part))
    return out


def keygen(out: Path) -> str:
    """Write a new private seed (hex, mode 600, never overwritten) and return its public key."""
    import secrets
    out = Path(out).expanduser()
    if out.exists():
        raise FileExistsError(f"{out} exists; not overwritten.")
    seed = secrets.token_bytes(32)
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(seed.hex() + "\n")
    return public_key(seed)


# ---- the surface manifest -------------------------------------------------------------------------------------------

def surface_manifest(version: str | None = None, tools: bool = True) -> dict:
    """What this checkout of Form Studio has that Live content may refer to: MCP tool names, design_guide topics,
    skills and their files with SHA-256, adapter ids, software ids with their method ids and hosts per platform,
    Settings pages, action types and the pack schema it reads."""
    from urllib.parse import urlsplit

    from .. import __version__, guidance, installer
    from ..agents import ADAPTERS
    out = {"version": version or __version__, "pack_schema": V.PACK_SCHEMA, "action_types": list(actions.TYPES),
           "settings_pages": list(actions.SETTINGS_PAGES), "surfaces": list(V.SURFACES),
           "topics": sorted(guidance.TOPICS), "adapters": sorted(ADAPTERS), "skills": {}, "software": {},
           "sections": list(V.SECTIONS), "tools": []}
    for s in guidance.skills(all_=True, bundled=True):
        out["skills"][s] = {rel: hashlib.sha256(guidance.read_bytes(s, rel, bundled=True)).hexdigest()
                            for rel in guidance.files(s, bundled=True)}
    for sw in installer.REGISTRY:
        row = {}
        for plat in V.PLATFORMS:
            try:
                ms = sw.methods(plat, {})
            except Exception:                              # noqa: BLE001
                ms = []
            row[plat] = {m.id: {"kind": m.kind, "host": (urlsplit(m.url).hostname or "") if m.url else ""} for m in ms}
        out["software"][sw.id] = row
    if tools:
        try:
            import asyncio

            from .. import mcp_server
            out["tools"] = sorted(t.name for t in asyncio.run(mcp_server.build().list_tools()))
        except Exception:                                  # noqa: BLE001 - without the MCP SDK: no tool list
            out["tools"] = []
    return out


def surfaces_for(root: Path, app: dict) -> list[dict]:
    """The surface manifests of released versions inside the app range."""
    out = []
    d = Path(root) / "surfaces"
    for f in sorted(d.glob("*.json")) if d.is_dir() else []:
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if V.in_range(str(m.get("version", "")), app):
            out.append(m)
    return out


# ---- building a pack ------------------------------------------------------------------------------------------------

def _json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError as e:
        raise BuildError([f"{p}: not JSON ({e})"]) from None


def read_line(line_dir: Path) -> tuple[dict, list[dict]]:
    """(the pack's sections from a line's source files, the remedies with their tests)."""
    line_dir = Path(line_dir)
    meta = _json(line_dir / "line.json") or {}
    if V.app_range(meta.get("app")) is None:
        raise BuildError([f"{line_dir}/line.json needs \"app\": {{\"min\": X.Y.Z, \"below\": X.Y.Z}}"])
    secs: dict = {}
    raw_remedies: list = []
    for f in sorted((line_dir / "remedies").glob("*.json")) if (line_dir / "remedies").is_dir() else []:
        got = _json(f)
        raw_remedies += got if isinstance(got, list) else [got]
    if raw_remedies:
        secs["remedies"] = [{k: v for k, v in r.items() if k != "tests"} if isinstance(r, dict) else r
                            for r in raw_remedies]
    gdir = line_dir / "guidance"
    if gdir.is_dir():
        bases = _json(line_dir / "guidance.json") or {}
        files = {}
        for f in sorted(gdir.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                key = f.relative_to(gdir).as_posix()
                files[key] = {"text": f.read_text(encoding="utf-8").replace("\r\n", "\n")}
                if isinstance(bases.get(key), dict) and bases[key].get("base_sha256"):
                    files[key]["base_sha256"] = bases[key]["base_sha256"]
        if files:
            secs["guidance"] = {"files": files}
    for name, fname in (("agent_text", "agent_text.json"), ("materials", "materials.json"),
                        ("pointers", "pointers.json"), ("recipes", "recipes.signed.json")):
        got = _json(line_dir / fname)
        if got is not None:
            secs[name] = got
    return {"app": V.app_range(meta["app"]), "rollout": int(meta.get("rollout", 100)), **secs}, raw_remedies


def check_remedies(raw: list[dict], app: dict) -> list[str]:
    """Every remedy must survive the app's own check, keep its action, and ship tests: sample errors that must match
    and samples that must not."""
    from . import remedy as R
    probs = []
    version = app["min"]
    for r in raw:
        rid = r.get("id") if isinstance(r, dict) else None
        c = V.remedy(r)
        if c is None:
            probs.append(f"remedy {rid!r}: refused by the app's check (id, match, regex, text lengths)")
            continue
        if r.get("action") is not None and c["action"] is None:
            probs.append(f"remedy {rid}: its action is not one the app can run (type, page, id, adapter or URL host)")
        if r.get("match", {}).get("regex") and V.safe_regex(r["match"]["regex"]) is None:
            probs.append(f"remedy {rid}: unsafe regex")
        tests = r.get("tests") or {}
        yes, no = tests.get("match") or [], tests.get("no_match") or []
        if not yes or not no:
            probs.append(f"remedy {rid}: needs tests.match and tests.no_match samples")
        surf = (c["match"]["surface"] or ["chat"])[0]
        for want, samples in ((True, yes), (False, no)):
            for s in samples:
                ctx = {"text": s} if isinstance(s, str) else dict(s)
                got = R.matches(c, ctx.get("surface", surf), ctx.get("text", ""), ctx.get("adapter", ""),
                                ctx.get("step", ""), ctx.get("software", ""), ctx.get("error_class", ""),
                                ctx.get("version", version), ctx.get("os", "") or (c["match"]["os"] or ["linux"])[0])
                if got != want:
                    probs.append(f"remedy {rid}: sample {'should' if want else 'should not'} match: {ctx.get('text', '')[:80]!r}")
    ids = [r.get("id") for r in raw if isinstance(r, dict)]
    probs += [f"remedy {i}: id used twice" for i in {i for i in ids if ids.count(i) > 1}]
    return probs


_TOPIC_REF = re.compile(r"""design_guide\(\s*topic\s*=\s*["']([a-z_]+)["']""")


def check_surfaces(body: dict, cleaned: dict, surfaces: list[dict]) -> tuple[list[str], list[str]]:
    """(problems, warnings) for every released version in the line's range: ids the content names must exist there."""
    probs, warns = [], []
    for m in surfaces:
        v = m.get("version", "?")
        adapters, software = set(m.get("adapters") or []), set((m.get("software") or {}).keys())
        pages, types = set(m.get("settings_pages") or []), set(m.get("action_types") or [])
        for r in cleaned.get("remedies") or []:
            mt = r["match"]
            for a in mt["adapter"]:
                if a not in adapters:
                    probs.append(f"{v}: remedy {r['id']} names adapter {a}, which {v} does not have")
            for s in mt["software"] + mt["step"]:
                if s not in software:
                    probs.append(f"{v}: remedy {r['id']} names software {s}, which {v} does not have")
            act = r.get("action")
            if act:
                if act["type"] not in types:
                    warns.append(f"{v}: remedy {r['id']}: action {act['type']} is unknown there (text only)")
                if act["type"] == "settings" and act["page"] not in pages:
                    probs.append(f"{v}: remedy {r['id']}: Settings page {act['page']} does not exist there")
                if act["type"] == "install" and act["id"] not in software:
                    probs.append(f"{v}: remedy {r['id']}: {act['id']} cannot be installed there")
                if act["type"] == "signin" and act["adapter"] not in adapters:
                    probs.append(f"{v}: remedy {r['id']}: no adapter {act['adapter']} there")
        topics, skills = set(m.get("topics") or []), m.get("skills") or {}
        for key, f in ((body.get("guidance") or {}).get("files") or {}).items():
            skill, _, rel = key.partition("/")
            if f.get("base_sha256") and (skills.get(skill) or {}).get(rel) != f["base_sha256"]:
                warns.append(f"{v}: guidance {key} was written against another file; {v} keeps its own")
            for t in _TOPIC_REF.findall(f.get("text", "")):
                if t not in topics and t not in skills:
                    probs.append(f"{v}: guidance {key} refers to design_guide topic {t}, which {v} does not have")
        for o in cleaned.get("recipes") or []:
            meths = ((m.get("software") or {}).get(o["software"]) or {}).get(o["platform"])
            if meths is None:
                probs.append(f"{v}: recipe for {o['software']} on {o['platform']}: no such program there")
                continue
            for mid in ([o["method"]] if "method" in o else o.get("order", [])):
                if mid not in meths:
                    probs.append(f"{v}: recipe for {o['software']}: no method {mid} on {o['platform']}")
            if o["op"] == "open_url":
                from urllib.parse import urlsplit
                was = (meths.get(o["method"]) or {})
                if was.get("kind") != "open" or (urlsplit(o["url"]).hostname or "") != was.get("host"):
                    probs.append(f"{v}: recipe open_url for {o['software']}/{o['method']} changes the host or kind")
    return probs, warns


def build(root: Path, line: str, serial: int, root_keys: tuple[str, ...] | None = None, out: Path | None = None,
          surfaces: list[dict] | None = None) -> dict:
    """Build one line's pack: every client check, the remedy samples and the surface check must pass. Writes
    live/packs/pack-<sha12>.json.gz (never replacing one) and live/lines/<line>/built.json. Returns a report."""
    from .keys import root_keys as _root_keys
    root = Path(root)
    body, raw_remedies = read_line(root / "lines" / line)
    app, rollout = body.pop("app"), body.pop("rollout")
    same = _unchanged(root, line, app, rollout, body)
    if same is not None:                                   # the sources did not change: the pack stays as it is
        return same
    pack_body = {"schema": 1, "kind": V.PACK_KIND, "serial": int(serial), "app": app, **body}
    probs = check_remedies(raw_remedies, app)
    rk = root_keys if root_keys is not None else _root_keys()
    cleaned, dropped = V.sections(pack_body, rk)
    for name, why in dropped.items():
        probs.append(f"section {name} refused: {why}")
    if "guidance" in body and len(cleaned.get("guidance") or {}) != len(body["guidance"]["files"]):
        left = sorted(set(body["guidance"]["files"]) - set(cleaned.get("guidance") or {}))
        probs.append(f"guidance files refused (name, size, frontmatter or base_sha256): {', '.join(left)}")
    if "recipes" in cleaned:
        try:
            n = len(json.loads(body["recipes"]["body"]).get("ops") or [])
        except (ValueError, KeyError, TypeError):
            n = -1
        if n != len(cleaned["recipes"]):
            probs.append("recipes: an operation was refused (only disable, order, note, open_url on the same host)")
    if surfaces is None:
        surfaces = surfaces_for(root, app)
    warns: list[str] = []
    if not surfaces:
        warns.append("no released version's surface manifest in this range: checked against this checkout")
        surfaces = [surface_manifest(tools=False)]
    p2, w2 = check_surfaces(pack_body, cleaned, surfaces)
    probs += p2
    warns += w2
    if probs:
        raise BuildError(probs)
    data = V.pack_bytes(pack_body)
    if len(data) > V.PACK_MAX:
        raise BuildError([f"the pack is {len(data)} bytes; at most {V.PACK_MAX}"])
    sha = hashlib.sha256(data).hexdigest()
    name = f"pack-{sha[:12]}.json.gz"
    packs = Path(out) if out else root / "packs"
    packs.mkdir(parents=True, exist_ok=True)
    f = packs / name
    if f.exists() and f.read_bytes() != data:
        raise BuildError([f"{f} exists with other content; packs are never replaced"])
    if not f.exists():
        f.write_bytes(data)
    entry = {"app": app, "pack_schema": V.PACK_SCHEMA, "sha256": sha, "size": len(data), "url": name,
             "rollout": max(0, min(100, rollout))}
    V.open_pack(data, entry)                               # the app's own read, once more
    (root / "lines" / line / "built.json").write_text(json.dumps(entry, indent=1) + "\n", encoding="utf-8")
    return {"entry": entry, "warnings": warns, "sections": sorted(cleaned), "serial": int(serial),
            "remedies": len(cleaned.get("remedies") or [])}


def _unchanged(root: Path, line: str, app: dict, rollout: int, body: dict) -> dict | None:
    """The report for the line's current pack when its sources still give the same pack (only the serial would
    differ), so publishing again makes no new pack file; None when it must be built."""
    try:
        e = json.loads((root / "lines" / line / "built.json").read_text(encoding="utf-8"))
        old = V.open_pack((root / "packs" / e["url"]).read_bytes(), V._entry(e) or {})
    except (OSError, ValueError, KeyError, TypeError, V.LiveError):
        return None
    want = json.loads(json.dumps({"schema": 1, "kind": V.PACK_KIND, "app": app, **body}))
    if {k: v for k, v in old.items() if k != "serial"} != want:
        return None
    if e.get("rollout") != max(0, min(100, rollout)):      # a canary raised or lowered: the index entry only
        e["rollout"] = max(0, min(100, rollout))
        (root / "lines" / line / "built.json").write_text(json.dumps(e, indent=1) + "\n", encoding="utf-8")
    return {"entry": e, "warnings": [], "sections": sorted(k for k in body), "serial": old.get("serial"),
            "remedies": len(body.get("remedies") or []), "unchanged": True}


# ---- the index ------------------------------------------------------------------------------------------------------

def current_serial(root: Path) -> int:
    """The serial of the index now published (read, not verified: the signer only needs the number to go up)."""
    try:
        env = json.loads((Path(root) / "v1" / "index.json").read_text(encoding="utf-8"))
        return int(json.loads(env["body"]).get("serial", 0))
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def index_body(root: Path, serial: int, now: float | None = None, notice: str = "") -> str:
    """The index body from every line's built.json, newest app range first; each pack file must be there."""
    root = Path(root)
    now = _dt.datetime.now(_dt.timezone.utc) if now is None else _dt.datetime.fromtimestamp(now, _dt.timezone.utc)
    entries = []
    for b in sorted((root / "lines").glob("*/built.json")):
        e = json.loads(b.read_text(encoding="utf-8"))
        f = root / "packs" / e["url"]
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != e["sha256"]:
            raise BuildError([f"{b}: its pack {e['url']} is missing or changed"])
        entries.append(e)
    entries.sort(key=lambda e: V.vt(e["app"]["min"]), reverse=True)
    revoked = _json(root / "revoked.json") or []
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    body = {"schema": 1, "kind": V.INDEX_KIND, "serial": int(serial), "issued": now.strftime(fmt),
            "expires": (now + _dt.timedelta(days=EXPIRES_DAYS)).strftime(fmt), "packs": entries,
            "revoked": [r for r in revoked if isinstance(r, str) and V.SHA.match(r)], "notice": notice}
    text = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(text.encode("utf-8")) > V.INDEX_MAX - 1024:
        raise BuildError([f"the index is {len(text)} bytes; keep it under {V.INDEX_MAX - 1024}"])
    return text


def sign_index(body: str, seeds: list[bytes], check_keys: tuple[str, ...]) -> dict:
    """The signed envelope; refused unless it verifies with check_keys (the keys the app carries) before it is
    written."""
    if not seeds:
        raise BuildError(["no signing key (LIVE_SIGNING_KEY)"])
    env = {"body": body, "sigs": [{"key": key_id(public_key(s)), "sig": sign(s, body.encode("utf-8")).hex()} for s in seeds]}
    try:
        V.verify_index(env, tuple(check_keys), now=_dt.datetime.now(_dt.timezone.utc).timestamp())
    except V.LiveError as e:
        raise BuildError([f"the signed index does not verify with the app's keys ({e.why}): wrong key?"]) from None
    return env


def write_index(root: Path, env: dict) -> Path:
    p = Path(root) / "v1" / "index.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(env, indent=1) + "\n", encoding="utf-8")
    return p


def sign_recipes(ops: list, serial: int, app: dict, seed: bytes, check_keys: tuple[str, ...]) -> dict:
    """The root-signed recipes envelope for one pack (bound to its serial and app range)."""
    body = json.dumps({"kind": V.RECIPES_KIND, "serial": int(serial), "app": app, "ops": ops},
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    env = {"body": body, "sig": sign(seed, body.encode("utf-8")).hex()}
    got = V.recipes(env, {"serial": int(serial), "app": app}, tuple(check_keys))
    if len(got) != len(ops):
        raise BuildError(["an operation was refused (only disable, order, note, open_url on the same host)"])
    return env
