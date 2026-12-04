"""The local CAD study library: an opt-in third tier of exemplar search, below Form's exemplars and the CADEvolve corpus.

The library is a folder on this computer (default ~/FORM-library, or $FORM_LIBRARY, or `[exemplars] library = "..."`
in studio.toml) built by its own scripts, outside Form Studio. It holds:

    index.sqlite      table m (one row per model: id, source, licence, status, format, kind, name, path, cat, family,
                      prior, feats, extra, code) and an FTS5 table fts over the same rowids
    emb.f16.npy       one unit text embedding per row (fp16, memory-mapped)
    sig.f32.npy       one feature signature per row (columns in sig_cols.json)
    models/potion-base-8M   the static embedding model (tokenizer.json + model.safetensors)
    curated/curated.json    hand-annotated models (notes), ranked a little higher

What this module does with it: reads it, as data. The library's own query.py is never imported, and none of its
model files are run: the WordPiece tokenizer and the safetensors reader below are a few lines of plain Python and numpy.
Everything is loaded lazily, on the first query, and kept for the life of the process (a warm query is well under a
second on 573k rows). Without the folder every function returns empty or False at once; search is unchanged.

Licence gate: every hit carries its licence and status (ship, copyleft or study_only). Only a "ship" hit carries code
("may_copy": true, with its attribution line); any other hit is a pattern (the operations it uses) and notes, never
code. ship_only defaults to True: a caller asks for study hits on purpose. Nothing that mentions text-to-cad is ever
returned.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import struct
import threading
import time
import unicodedata
from pathlib import Path

from ..isolation import host_home

from . import library_pack

LABEL = "study reference, not the Form API"
NEEDS = ("index.sqlite", "emb.f16.npy", "sig.f32.npy", "sig_cols.json")
MODEL = Path("models") / "potion-base-8M"
EXCLUDE = ("text-to-cad", "texttocad", "text_to_cad", "earthtojake")     # never returned, wherever it appears
SNIPPET_LINES = 28
MECHANISM_WORDS = {"gear", "gearbox", "gearset", "planetary", "hinge", "linkage", "mechanism", "joint", "slider",
                   "ratchet", "cam", "pulley", "bearing", "assembly", "worm", "crank", "clutch", "pivot"}
WANT = {  # words in the request -> signature columns that should be non-zero (as the library's own ranking)
    "hole": ["hole"], "bolt": ["hole", "thread"], "screw": ["thread"], "thread": ["thread"], "threaded": ["thread"],
    "nut": ["thread"], "gear": ["gear"], "gearbox": ["gear"], "sprocket": ["gear"], "rack": ["gear"],
    "worm": ["gear", "helix"], "hinge": ["joint"], "joint": ["joint"], "assembly": ["assembly"],
    "mechanism": ["joint"], "linkage": ["joint"], "slider": ["joint"], "fillet": ["fillet"], "rounded": ["fillet"],
    "chamfer": ["chamfer"], "shell": ["shell"], "hollow": ["shell"], "enclosure": ["shell"], "loft": ["loft"],
    "sweep": ["sweep"], "spring": ["helix", "sweep"], "helix": ["helix"], "revolve": ["revolve"], "knob": ["revolve"],
    "pattern": ["pattern"], "array": ["pattern"], "mirror": ["mirror"], "text": ["text"], "engrave": ["text"],
}
OPS = ("revolve", "loft", "sweep", "fillet", "chamfer", "shell", "hole", "pattern", "mirror", "spline", "helix",
       "thread", "gear", "joint")
_OP_CALL = re.compile(r"\b(extrude|revolve|loft|sweep|fillet|chamfer|shell|offset|hole|cboreHole|cskHole|polarArray|"
                      r"rarray|mirror|spline|helix|union|cut|intersect|split|twistExtrude|text|PolarLocations|"
                      r"GridLocations|Hole|CounterBoreHole|extrude_until|make_face|Joint|RigidJoint|RevoluteJoint|"
                      r"LinearJoint|BallJoint)\s*\(")
_STATE: dict = {}
_LOCK = threading.Lock()


def library_dir() -> Path:
    """$FORM_LIBRARY, else studio.toml [exemplars] library, else ~/FORM-library."""
    env = os.environ.get("FORM_LIBRARY")
    if env:
        return Path(env).expanduser()
    try:
        from .. import config
        p = (config.load().get("exemplars") or {}).get("library")
        if p and str(p).strip().lower() != "off":
            return Path(str(p)).expanduser()
    except Exception:                                   # noqa: BLE001
        pass
    return host_home() / "FORM-library"


def installed(folder: Path | None = None) -> bool:
    """True when the folder holds the index, both arrays and the signature columns. Never raises, never loads."""
    try:
        f = Path(folder) if folder else library_dir()
        return all((f / n).is_file() for n in NEEDS)
    except Exception:                                   # noqa: BLE001
        return False


def enabled() -> bool:
    """Installed, and switched on: the "Use in Form Studio" switch of Settings › Modules › Study library
    (form/use.py, `[use] library`, off until the library is installed from there; FORM_USE_EXEMPLARS_LIBRARY decides
    it for one run), and not `[exemplars] library = "off"` in studio.toml. A folder named by $FORM_LIBRARY is used
    unless the switch is explicitly off."""
    from .. import use
    ov = use.env_override("exemplars.library")
    if ov is not None and not ov[1]:
        return False
    if ov is None and not os.environ.get("FORM_LIBRARY") and not use.on("exemplars.library"):
        return False
    if not os.environ.get("FORM_LIBRARY"):
        try:
            from .. import config
            if str((config.load().get("exemplars") or {}).get("library", "")).strip().lower() == "off":
                return False
        except Exception:                               # noqa: BLE001
            pass
    return installed()


# ---- the query embedding: WordPiece (BERT uncased) + mean of static vectors, plain numpy ------------------------------

def _safetensors(path: Path):
    """The first tensor of a .safetensors file as a numpy array (memory-mapped). Reads bytes; runs nothing."""
    import numpy as np
    with open(path, "rb") as fh:
        n = struct.unpack("<Q", fh.read(8))[0]
        head = json.loads(fh.read(n))
    meta = next(v for k, v in head.items() if k != "__metadata__")
    dt = {"F32": np.float32, "F16": np.float16, "BF16": None, "F64": np.float64}[meta["dtype"]]
    a, b = meta["data_offsets"]
    return np.memmap(path, dtype=dt, mode="r", offset=8 + n + a, shape=tuple(meta["shape"]))


class _Embedder:
    def __init__(self, folder: Path):
        tok = json.loads((folder / "tokenizer.json").read_text(encoding="utf-8"))
        self.vocab = tok["model"]["vocab"]
        self.unk = self.vocab.get(tok["model"].get("unk_token", "[UNK]"))
        self.prefix = tok["model"].get("continuing_subword_prefix", "##")
        self.max_chars = int(tok["model"].get("max_input_chars_per_word", 100))
        cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        self.normalize = bool(cfg.get("normalize", True))
        self.table = _safetensors(folder / "model.safetensors")

    def _words(self, text: str) -> list[str]:
        text = unicodedata.normalize("NFD", text.lower())
        text = "".join(c for c in text if unicodedata.category(c) != "Mn")
        out, cur = [], []
        for c in text:
            if c.isspace() or unicodedata.category(c).startswith("C"):
                if cur:
                    out.append("".join(cur))
                    cur = []
            elif unicodedata.category(c).startswith("P") or (33 <= ord(c) <= 47 or 58 <= ord(c) <= 64
                                                             or 91 <= ord(c) <= 96 or 123 <= ord(c) <= 126):
                if cur:
                    out.append("".join(cur))
                    cur = []
                out.append(c)
            else:
                cur.append(c)
        if cur:
            out.append("".join(cur))
        return out

    def ids(self, text: str) -> list[int]:
        out = []
        for w in self._words(text):
            if len(w) > self.max_chars:
                out.append(self.unk)
                continue
            pieces, start, bad = [], 0, False
            while start < len(w):
                end, hit = len(w), None
                while start < end:
                    s = w[start:end] if start == 0 else self.prefix + w[start:end]
                    if s in self.vocab:
                        hit = self.vocab[s]
                        break
                    end -= 1
                if hit is None:
                    bad = True
                    break
                pieces.append(hit)
                start = end
            out += [self.unk] if bad else pieces
        return [i for i in out if i != self.unk]

    def encode(self, text: str):
        import numpy as np
        ids = self.ids(text)
        if not ids:
            return None
        v = np.asarray(self.table[ids], dtype=np.float32).mean(0)
        if self.normalize:
            v /= np.linalg.norm(v) + 1e-9
        return v


# ---- loading (once, lazily) ------------------------------------------------------------------------------------------

def _state(folder: Path) -> dict:
    key = str(folder.resolve())
    with _LOCK:
        st = _STATE.get(key)
        if st is not None:
            return st
        import numpy as np
        con = sqlite3.connect(f"file:{folder / 'index.sqlite'}?mode=ro", uri=True, check_same_thread=False)
        con.row_factory = sqlite3.Row
        st = {"con": con, "root": folder.resolve(), "lock": threading.Lock(),
              "E": np.load(folder / "emb.f16.npy", mmap_mode="r"),
              "S": np.load(folder / "sig.f32.npy", mmap_mode="r"),
              "cols": json.loads((folder / "sig_cols.json").read_text(encoding="utf-8")),
              "curated": {}, "embedder": None}
        cp = folder / "curated" / "curated.json"
        if cp.is_file():
            try:
                st["curated"] = {c["id"]: c.get("notes", "") for c in json.loads(cp.read_text(encoding="utf-8"))
                                 if isinstance(c, dict) and "id" in c}
            except (OSError, ValueError):
                pass
        if (folder / MODEL / "model.safetensors").is_file():
            try:
                st["embedder"] = _Embedder(folder / MODEL)
            except Exception:                           # noqa: BLE001  (no model: text and signature ranking only)
                st["embedder"] = None
        _STATE[key] = st
        return st


def reset() -> None:
    """Forget loaded libraries (tests, or after the folder changed)."""
    with _LOCK:
        for st in _STATE.values():
            try:
                st["con"].close()
            except Exception:                           # noqa: BLE001
                pass
        _STATE.clear()


# ---- hits ------------------------------------------------------------------------------------------------------------

def _excluded(*texts) -> bool:
    s = " ".join(str(t or "") for t in texts).lower()
    return any(x in s for x in EXCLUDE)


def _code(row, root: Path) -> str:
    """The model's source as text: the indexed code, else a plain text file inside the library. Never run, never an
    archive member, never a file outside the library folder."""
    if row["code"]:
        return row["code"]
    path = str(row["path"] or "")
    if not path or "#" in path or row["format"] == "step":
        return ""
    try:
        # the pack stores paths relative, with its own names; on Windows the file on disk has the safe name
        # (library_pack.local: "Wheel-RC-1:8-17mm-hex" is unpacked as "Wheel-RC-1-8-17mm-hex")
        p = (Path(path) if Path(path).is_absolute() else root / library_pack.local(path)).resolve()
        if root not in p.parents or p.suffix.lower() not in (".py", ".scad", ".txt", ".json", ".fcmacro"):
            return ""
        with open(p, encoding="utf-8", errors="replace") as fh:
            return "".join(fh.readline() for _ in range(SNIPPET_LINES * 4))
    except OSError:
        return ""


def _pattern(feats: dict, code: str) -> list[str]:
    """The construction as a list of operations (a pattern to study), from the signature and the code's calls."""
    ops = [f"{k} x{feats[k]}" for k in OPS if feats.get(k)]
    seen = []
    for m in _OP_CALL.finditer(code or ""):
        if m.group(1) not in seen:
            seen.append(m.group(1))
    return ops + ([f"calls: {', '.join(seen[:14])}"] if seen else [])


def _notes(row, feats: dict, curated: dict) -> str:
    if row["id"] in curated and curated[row["id"]]:
        return str(curated[row["id"]])
    ex = json.loads(row["extra"] or "{}")
    used = [f"{k}x{feats[k]}" for k in OPS if feats.get(k)]
    s = "ops: " + (", ".join(used) or "sketch+extrude only")
    if isinstance(ex.get("mates"), dict) and ex["mates"]:
        s += "; mates " + ", ".join(f"{k}:{v}" for k, v in ex["mates"].items())
    return s


def _hit(row, score: float, st: dict) -> dict:
    feats = json.loads(row["feats"] or "{}")
    code = _code(row, st["root"])
    ship = row["status"] == "ship"
    h = {"tier": "library", "label": LABEL, "name": row["name"], "id": row["id"], "source": row["source"],
         "licence": row["licence"], "status": row["status"], "may_copy": ship, "format": row["format"],
         "kind": row["kind"], "category": row["cat"], "score": round(float(score), 3),
         "curated": row["id"] in st["curated"], "notes": _notes(row, feats, st["curated"]),
         "pattern": _pattern(feats, code), "path": row["path"]}
    if ship:
        h["attribution"] = f"From {row['source']} ({row['name']}), licence {row['licence']}."
        if code:
            h["snippet"] = "\n".join(code.splitlines()[:SNIPPET_LINES])
    else:
        h["study_only"] = ("Licence does not allow copying: learn the construction from the pattern and notes, then "
                           "write it with the Form API. No code from it goes into a project.")
    return h


def hits(query: str, limit: int = 3, ship_only: bool = True, kind: str | None = None,
         folder: Path | None = None) -> list[dict]:
    """Library models ranked for the query: text embedding + FTS5 bm25 + feature signature + source prior + curated
    bonus, one hit per structural family. [] when the library is absent or switched off, the query is empty, or
    anything goes wrong. Never raises."""
    try:
        if not query or not query.strip() or limit <= 0:
            return []
        f = Path(folder) if folder else None
        if f is None:
            if not enabled():
                return []
            f = library_dir()
        elif not installed(f):
            return []
        return _search(_state(f), query, limit, ship_only, kind)
    except Exception:                                   # noqa: BLE001  (the library must never break search)
        return []


def _search(st: dict, q: str, k: int, ship_only: bool, kind: str | None) -> list[dict]:
    import numpy as np
    E, S, cols, con = st["E"], st["S"], st["cols"], st["con"]
    n = E.shape[0]
    cos = None
    ids_parts = []
    emb = st["embedder"].encode(q) if st["embedder"] else None
    if emb is not None and emb.shape[0] == E.shape[1]:
        cos = (E @ emb.astype(np.float16)).astype(np.float32)
        top = min(3000, n - 1)
        ids_parts.append(np.argpartition(-cos, top)[:top] if top > 0 else np.arange(n))
    terms = re.sub(r"[^a-z0-9 ]", " ", q.lower()).split()
    bm: dict = {}
    with st["lock"]:
        if terms:
            try:
                for r in con.execute("select rowid, bm25(fts) b from fts where fts match ? order by b limit 3000",
                                     (" OR ".join(f'"{t}"' for t in terms),)):
                    bm[int(r[0])] = -float(r[1])
            except sqlite3.OperationalError:
                pass
        if bm:
            ids_parts.append(np.fromiter(bm.keys(), dtype=np.int64, count=len(bm)))
        if not ids_parts:
            return []
        ids = np.unique(np.concatenate(ids_parts)).astype(np.int64)
        ids = ids[(ids >= 0) & (ids < n)]
        rows = {int(r["i"]): r for r in con.execute(f"select * from m where i in ({','.join(map(str, ids.tolist()))})")}
    ids = np.array([i for i in ids.tolist() if i in rows], dtype=np.int64)
    if not len(ids):
        return []
    sc = cos[ids].copy() if cos is not None else np.zeros(len(ids), np.float32)
    bmax = max(bm.values()) if bm else 1.0
    sc += 0.25 * np.array([bm.get(int(i), 0.0) / (bmax or 1.0) for i in ids], np.float32)
    sig = np.asarray(S[ids], dtype=np.float32)
    words = re.findall(r"[a-z0-9]+", q.lower())
    want = sorted({c for w in words for c in WANT.get(w.rstrip("s"), WANT.get(w, [])) if c in cols})
    if want:
        sc += 0.12 * (sig[:, [cols.index(c) for c in want]] > 0).mean(1)
    if "complexity" in cols:
        sc += 0.06 * sig[:, cols.index("complexity")]
    sc += 0.18 * np.array([float(rows[int(i)]["prior"] or 0.0) for i in ids], np.float32)
    sc += 0.1 * np.array([int(rows[int(i)]["id"] in st["curated"]) for i in ids], np.float32)
    out, fam = [], set()
    for j in np.argsort(-sc):
        r = rows[int(ids[j])]
        if ship_only and r["status"] != "ship":
            continue
        if kind and r["kind"] != kind:
            continue
        key = r["family"] or r["id"]
        if key in fam:
            continue
        if _excluded(r["id"], r["name"], r["source"], r["path"], r["licence"], r["code"]):
            continue
        h = _hit(r, sc[j], st)
        if _excluded(h.get("notes"), h.get("snippet")):
            continue
        fam.add(key)
        out.append(h)
        if len(out) >= k:
            break
    return out


def is_mechanism(query: str) -> bool:
    return bool(set(re.findall(r"[a-z]+", (query or "").lower())) & MECHANISM_WORDS)


def timed(query: str, **kw) -> tuple[list[dict], float]:
    t0 = time.perf_counter()
    out = hits(query, **kw)
    return out, time.perf_counter() - t0


SEEN = {  # design_guide topic -> library queries for its "Seen in the library" block
    "mechanisms": [("planetary gearset", "assembly"), ("hinge with pin and clearance", "assembly"),
                   ("cam follower linkage", None)],
    "dfm": [("snap fit clip enclosure", None), ("threaded insert boss", None)],
    "surfacing": [("lofted shell handle", None)],
    "texture": [("knurled knob", None)],
}


def seen_in_library(topic: str, ship_only: bool = True) -> list[dict]:
    """Up to three short entries for a design_guide topic: name, licence, notes, pattern. No code: a guide page teaches
    constructions, it does not paste them. [] without the library."""
    if topic not in SEEN or not enabled():
        return []
    out, names = [], set()
    for q, kind in SEEN[topic]:
        for h in hits(q, 2, ship_only=ship_only, kind=kind):
            if h["name"] in names:
                continue
            names.add(h["name"])
            out.append({k: h[k] for k in ("name", "source", "licence", "status", "notes", "pattern")} | {"query": q})
            break
        if len(out) >= 3:
            break
    return out
