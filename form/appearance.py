"""Material zones for photos: a design says which features are which material, and render_photo gives each its own.

    class Design(Recipe):
        def appearance(self, v):
            return [{"features": ["visor"], "finish": "smoke", "color": "#1b2026"},
                    {"features": ["trim"], "finish": "rubber", "color": "#151617"},
                    {"features": ["shell", "spoiler"], "finish": "carbon", "color": "#2a2c30"}]

A zone may name an engineering material instead of a finish and colour: {"features": ["body"], "material":
"aluminium 6061"} takes the material's finish and colour from form/material_library.py (bd_materials' typical look:
aluminium 6061/7075, steel, stainless, brass, copper, titanium, oak, walnut, POM, PTFE, ...); a finish or colour
given beside it wins. The zone keeps the material id and its density (g/cm³), so a part's mass can be computed.

Features no zone names take the material and colour asked for in render_photo. Finishes are the Blender adapter's
(form/adapters/blender.py FINISHES): matte, petg, silk, gloss, carbon, smoke, rubber, metal. A zone is an
illustration choice, like the photo itself: it is not evidence of any material property.

A mesh texture whose kind is a material's own surface implies that material's look (TEXTURE_LOOKS): a "carbon" or
"weave" texture is carbon twill under a clear coat (#2a2c30), a "wood" texture is oak. declared() adds that zone for the
textured features no zone of the design names, so a carbon texture never shows as grey clay in the viewport, the GLB,
a photo or a game asset. The design overrides it by naming those features in its own appearance() zone. Against the
person's colours (form/materials.py LOOK_RULE, everywhere a look is drawn): a colour set on a part wins over the zones
in it, and the zones win over a colour set on the whole design, which lies under them.

op_photo_zones runs in the kernel worker: it textures the mesh (the design's mesh textures, as the exported STL has
them) and writes one STL per zone, in the design's own frame.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

HEX = re.compile(r"#[0-9a-fA-F]{6}")


def validate(zones, features: set, finishes) -> list[dict]:
    """Clean a design's appearance() list. Raises ValueError naming the zone that is wrong."""
    out = []
    for i, z in enumerate(zones or []):
        if not isinstance(z, dict):
            raise ValueError(f"appearance()[{i}] is not a dict")
        fs = [str(f) for f in (z.get("features") or [])]
        if not fs:
            raise ValueError(f"appearance()[{i}] names no features")
        unknown = [f for f in fs if f not in features]
        if unknown:
            raise ValueError(f"appearance()[{i}] names unknown features: {', '.join(unknown)}")
        mat = None
        if z.get("material"):
            from . import material_library
            try:
                mat = material_library.get(str(z["material"]))
            except KeyError as e:
                raise ValueError(f"appearance()[{i}]: {e.args[0] if e.args else e}")
        fin = str(z.get("finish") or (mat["finish"] if mat else "matte"))
        if fin not in finishes:
            raise ValueError(f"appearance()[{i}]: unknown finish {fin!r} (finishes: {', '.join(finishes)})")
        col = str(z.get("color") or (mat["color"] if mat else "#eeece6"))
        if not HEX.fullmatch(col):
            raise ValueError(f"appearance()[{i}]: colour {col!r} is not #rrggbb")
        row = {"features": fs, "finish": fin, "color": col.lower(),
               "label": str(z.get("label") or (mat["name"] if mat else fin))}
        if mat:
            row.update(material=mat["id"], density_g_cm3=round(mat["density_kg_m3"] / 1000.0, 3))
        out.append(row)
    return out


# mesh texture kind -> the look of the material it is the surface of (a zone without "features"); kinds missing here
# (noise, cells, hex, knurl, ribs, leather, ...) are patterns any material can carry, so they imply nothing
_CARBON = {"finish": "carbon", "color": "#2a2c30", "label": "Carbon fibre"}
TEXTURE_LOOKS = {"carbon": _CARBON, "weave": _CARBON, "wood": {"material": "oak"}}


# words a request uses for a look a texture implies, in the languages people write to Form Studio in
LOOK_WORDS = {
    "carbon": re.compile(r"\b(carbon|carbono|carbone|carbonio|kohlefaser\w*|karbon|carbon-?fib(re|er)s?)\b", re.I),
    "wood": re.compile(r"\b(wood|wooden|madeira|madera|bois|holz|legno|oak|carvalho|roble|walnut|nogueira|nogal)\b", re.I),
}


def asked_look(text: str) -> tuple[str, dict] | None:
    """(texture kind, its look as a zone without features) when a request names a material whose look a texture
    implies ("faz-me um handle com textura em carbono" -> carbon), else None."""
    for kind, rx in LOOK_WORDS.items():
        if rx.search(text or ""):
            return kind, TEXTURE_LOOKS[kind]
    return None


def look_color(look: dict) -> str | None:
    """The colour of a TEXTURE_LOOKS entry (its own, or its material's)."""
    if look.get("color"):
        return look["color"]
    if look.get("material"):
        from . import material_library
        try:
            return material_library.get(look["material"])["color"]
        except KeyError:
            return None
    return None


def implied(recipe, values, zones: list[dict]) -> list[dict]:
    """The zones a design's mesh textures imply (TEXTURE_LOOKS) for the features its own zones do not name, validated
    like declared ones and marked {"implied": "<kind> texture"}. [] when it declares no such texture."""
    from .adapters.blender import FINISHES
    from .craft import meshtex
    try:
        specs = meshtex.declared(recipe, values)
    except Exception:                            # a broken mesh_texture() is reported by the build, not here
        return []
    ids = [f.id for f in getattr(recipe, "features", None) or []]
    taken = {f for z in zones for f in z.get("features", [])}
    out = []
    for s in specs:
        look = TEXTURE_LOOKS.get(s.kind)
        if not look:
            continue
        fs = [f for f in (list(s.features) or ids) if f in ids and f not in taken]
        if not fs:
            continue
        taken.update(fs)
        row = validate([{**look, "features": fs}], set(ids), FINISHES)[0]
        row["implied"] = f"{s.kind} texture"
        out.append(row)
    return out


def declared(recipe, values) -> list[dict]:
    """The design's appearance() zones, then the zones its mesh textures imply for the features left (implied())."""
    from .adapters.blender import FINISHES
    fn = getattr(recipe, "appearance", None)
    zones = []
    if fn is not None:
        try:
            raw = fn(values) or []
        except Exception as e:                   # a broken appearance() must not hide the photo
            raise ValueError(f"appearance() raised {type(e).__name__}: {e}")
        zones = validate(raw, {f.id for f in recipe.features}, FINISHES)
    return zones + implied(recipe, values, zones)


def looks(zones: list[dict]) -> dict:
    """{feature: {color, finish, label, implied?}} for the viewport: the first zone naming a feature gives its look."""
    out = {}
    for z in zones:
        for f in z["features"]:
            if f not in out:
                out[f] = {k: z[k] for k in ("color", "finish", "label", "implied") if z.get(k)}
    return out


def _linear(hex_: str) -> list:
    c = [int(hex_[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return [round(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4, 5) for x in c] + [1.0]


def glb_material(zone: dict | None) -> dict:
    """A glTF PBR material (form/meshio.glb_scene) for a zone: its colour (linear) and its finish's roughness and
    metalness (form/adapters/blender.py FINISHES). None: the neutral clay the plain GLB uses."""
    from .adapters.blender import FINISHES
    if not zone or not zone.get("color"):
        return {"name": "Default", "base_color": [0.85, 0.83, 0.78, 1], "metallic": 0.0, "roughness": 0.6}
    f = FINISHES.get(zone.get("finish") or "matte") or FINISHES["matte"]
    rough = float(f.get("roughness", 0.5))
    if f.get("coat"):                            # a clear coat reads glossier than its base layer in a plain PBR viewer
        rough = min(rough, 0.25)
    return {"name": str(zone.get("label") or zone.get("finish") or "zone"), "base_color": _linear(zone["color"]),
            "metallic": float(f.get("metallic", 0.0)), "roughness": round(rough, 3)}


def glb_zones(V, F, tags, zones: list[dict], name: str = "part") -> bytes:
    """A binary glTF of the mesh (V in mm, Z up; F; the feature of each triangle) with one node and material per zone
    and one for the features no zone names: what the plain GLB is, with the design's looks."""
    from . import meshio
    tags = np.asarray(tags).astype(str)
    V = np.asarray(V, dtype=np.float64)
    F = np.asarray(F, dtype=np.int64)
    P = np.stack([V[:, 0], V[:, 2], -V[:, 1]], axis=1) * 0.001          # Z-up mm -> Y-up m, as meshio.glb_bytes
    assigned = np.zeros(len(F), bool)
    nodes, mats = [], []
    for z in list(zones) + [None]:
        sel = ~assigned if z is None else (np.isin(tags, z["features"]) & ~assigned)
        assigned |= sel
        if not sel.any():
            continue
        used, inv = np.unique(F[sel], return_inverse=True)
        p = P[used]
        idx = inv.reshape(-1, 3)
        nodes.append({"name": f"{name} {z['label'] if z else 'rest'}", "P": p, "idx": idx,
                      "N": meshio._normals(p, idx), "material": len(mats)})
        mats.append(glb_material(z))
    return meshio.glb_scene(nodes, mats)


def op_photo_zones(key, recipe_id, values, out_dir, tol=0.05):
    """One binary STL per material zone (and "rest" for features no zone names). Returns {"zones": [{stl, finish,
    color, features, triangles}], "bbox": [lo, hi]} or {"zones": []} when the design declares none."""
    from . import kernel
    from .craft import meshtex
    model = kernel._get(key, recipe_id, values, tol)
    zones = declared(model["recipe"], model["values"])
    if not zones:
        return {"zones": []}
    tex = kernel._textured(model, meshtex.EXPORT_BUDGET)
    if tex is not None:
        V, F, tags, _info = tex
    else:
        P, T = kernel._mesh_arrays(model)
        V, F = P, T
        tags = np.concatenate([np.full(len(f["T"]), f["feature"], dtype=object) for f in model["faces"]])
    tags = np.asarray(tags).astype(str)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    assigned = np.zeros(len(F), bool)
    res = []
    for i, z in enumerate(zones):
        sel = np.isin(tags, z["features"]) & ~assigned
        assigned |= sel
        if not sel.any():
            continue
        f = out / f"zone{i}.stl"
        meshtex.write_stl(f, V, F[sel], name=f"Form Studio zone {i}")
        res.append({**z, "stl": str(f), "triangles": int(sel.sum())})
    if (~assigned).any():
        f = out / "rest.stl"
        meshtex.write_stl(f, V, F[~assigned], name="Form Studio zone rest")
        res.append({"features": sorted(set(tags[~assigned].tolist())), "finish": None, "color": None, "label": "rest",
                    "stl": str(f), "triangles": int((~assigned).sum())})
    lo, hi = V[np.unique(F)].min(0), V[np.unique(F)].max(0)
    return {"zones": res, "bbox": [lo.tolist(), hi.tolist()]}


KERNEL_OPS = {"photo_zones": op_photo_zones}
