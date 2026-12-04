"""Search by meaning, on this computer only: a query finds a design whose words differ from it but mean the same
("something to hold my phone" finds the desk stand made for a device).

Two methods, said in every answer (`by`):

* a local embedding model, when one is already on this computer: a sentence-transformers model in the local cache
  (all-MiniLM-L6-v2, bge-small-en-v1.5 or the folder `[search].model` names). It is loaded with local files only:
  nothing is ever downloaded or sent anywhere;
* otherwise a built-in vocabulary of related words (VOCAB): each word stands for itself and for the groups of words
  that mean the same thing to a maker (a holder, a stand, a dock and a cradle hold something; a phone and a tablet
  are devices). The score is how much of the query the text explains: each word of the query counts 1 when the text
  has it, GROUP_W when the text only has a word of the same meaning, 0 otherwise, averaged over the query's words. It
  knows only the words in VOCAB: a sound, small method, not a language model.

Word match (form/knowledge.py) runs first and always; meaning adds what the words miss.

    similar(query, texts) -> [score 0..1]       method() -> {"by", "name"}
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from .isolation import host_home

# groups of words that mean the same thing for the things people make; a word may be in more than one group
VOCAB = {
    "hold": "hold holder holding stand dock cradle mount mounting rest support carrier station",
    "device": "phone smartphone iphone android tablet ipad device mobile ereader kindle switch controller",
    "container": "box case enclosure housing container bin tray organiser organizer storage caddy crate basket",
    "cover": "lid cover cap top closure hatch door",
    "hinge": "hinge hinged pivot joint swivel rotate rotating folding fold",
    "fasten": "screw bolt fastener nut insert thread threaded washer rivet",
    "hang": "hook hanger hang hanging peg pegboard rail",
    "cable": "cable cord wire charger charging usb lead plug cable_clip",
    "plant": "plant pot planter flower garden succulent seed",
    "vessel": "vase jar bottle cup mug glass canister",
    "fluid": "water hose pipe tube adapter fitting coupling nozzle tap valve",
    "gear": "gear cog sprocket teeth tooth pinion rack",
    "grip": "knob handle grip dial pull lever",
    "wall": "wall shelf bracket brace mount ledge",
    "desk": "desk table workbench bench desktop",
    "lamp": "lamp lighting led bulb lampshade shade",
    "board": "electronics board pcb arduino raspberry pi circuit microcontroller sensor",
    "power": "battery batteries cell aa aaa 18650 power",
    "kitchen": "kitchen cooking spice utensil spoon cutlery",
    "divide": "drawer divider compartment partition insert slot",
    "tag": "tag label name keychain keyring sign plate badge",
    "spring": "spring clip snap latch catch clamp",
    "roll": "wheel roller bearing caster pulley axle shaft",
    "foot": "foot feet leg legs base pedestal",
    "round": "round circular cylinder cylindrical ring disc disk tube",
    "flat": "flat plate panel sheet tile",
    "grid": "gridfinity grid modular module",
    "print": "print printed printing 3d fdm filament",
    "toy": "toy game puzzle figure figurine",
    "tool": "tool tools wrench spanner screwdriver bit",
    "camera": "camera gopro webcam tripod lens",
    "audio": "speaker headphone headphones earbuds microphone mic",
    "computer": "laptop computer monitor keyboard mouse screen",
    "pet": "pet dog cat bird feeder bowl",
    "bike": "bike bicycle cycling handlebar",
    "car": "car vehicle dashboard",
    "art": "relief lithophane picture photo frame",
    "strong": "strong sturdy rigid stiff robust heavy",
    "small": "small tiny mini little compact",
    "big": "big large huge tall wide",
}
_STOP = {"for", "the", "of", "with", "to", "in", "on", "my", "an", "and", "or", "that", "this", "it", "is", "at", "by",
         "from", "a", "some", "something", "thing", "things", "i", "me", "want", "need", "make", "made", "can", "which",
         "what", "one", "be", "will", "would", "like", "into", "out", "up", "its", "as", "design", "mm", "about"}
GROUP_W = 0.85           # a group counts nearly as much as the word itself
MODELS = ("sentence-transformers/all-MiniLM-L6-v2", "BAAI/bge-small-en-v1.5")
THRESHOLD = {"vocabulary": 0.6, "model": 0.42}


def _stem(w: str) -> str:
    for suf in ("ings", "ing", "ies", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf == "ies" else "")
    return w


@lru_cache(maxsize=1)
def _groups() -> dict:
    out: dict = {}
    for g, words in VOCAB.items():
        for w in words.split():
            out.setdefault(_stem(w), set()).add(g)
    return out


def _words(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", str(text or "").lower()) if len(w) > 1 and w not in _STOP]


def coverage(query: str, text: str) -> float:
    """How much of the query the text explains (0..1), by words and their groups of meaning."""
    g = _groups()
    q = _words(query)
    if not q:
        return 0.0
    have = set(_words(text))
    groups = set().union(*(g.get(w, set()) for w in have)) if have else set()
    total = 0.0
    for w in q:
        if w in have:
            total += 1.0
        elif g.get(w, set()) & groups:
            total += GROUP_W
    return total / len(q)


# ---- an optional local model --------------------------------------------------------------------------------------

def _hf_cache() -> Path:
    return Path(os.environ.get("HF_HUB_CACHE") or Path(os.environ.get("HF_HOME") or host_home() / ".cache" / "huggingface") / "hub")


def _local_model_path(cfg: dict | None) -> str | None:
    given = ((cfg or {}).get("search") or {}).get("model") or os.environ.get("FORM_SEARCH_MODEL")
    if given:
        if str(given).lower() in ("none", "off", "vocabulary"):
            return None
        return given if Path(given).expanduser().exists() else None
    for m in MODELS:
        if (_hf_cache() / ("models--" + m.replace("/", "--"))).is_dir():
            return m
    return None


_MODEL: dict = {}


def _model(cfg: dict | None):
    """The loaded model, or None. Never downloads: local files only, and HF_HUB_OFFLINE for the load."""
    name = _local_model_path(cfg)
    if not name:
        return None
    if name in _MODEL:
        return _MODEL[name]
    try:
        import importlib.util
        if importlib.util.find_spec("sentence_transformers") is None:
            _MODEL[name] = None
            return None
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer
        _MODEL[name] = (name, SentenceTransformer(name, local_files_only=True, device="cpu"))
    except Exception:                                   # noqa: BLE001 - the vocabulary is always there
        _MODEL[name] = None
    return _MODEL[name]


def method(cfg: dict | None = None) -> dict:
    m = _model(cfg)
    if m:
        return {"by": "model", "name": Path(m[0]).name, "where": "on this computer"}
    return {"by": "vocabulary", "name": "related words (built in)", "where": "on this computer"}


def similar(query: str, texts: list[str], cfg: dict | None = None) -> list[float]:
    """Similarity of the query to each text, 0..1, by the method `method()` names."""
    m = _model(cfg)
    if m:
        try:
            vecs = m[1].encode([query] + list(texts), normalize_embeddings=True)
            q = vecs[0]
            return [max(0.0, float(q @ v)) for v in vecs[1:]]
        except Exception:                               # noqa: BLE001
            pass
    return [coverage(query, t) for t in texts]


def threshold(cfg: dict | None = None) -> float:
    return THRESHOLD[method(cfg)["by"]]
