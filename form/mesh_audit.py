#!/usr/bin/env python3
"""Limited, non-repairing STL screen. Assumes mm. See docs/VALIDATION.md."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

LIMITS = [
    'STL units assumed to be mm; external scale verification required.',
    'No general self-intersection, vertex-manifold, wall-thickness or strength proof.',
    'No shell nesting interpretation; cavity shells may require a kernel-aware review.',
    'Envelope check allows translation, not rotation, packing, supports or brim geometry.',
]

PARTS_SUFFIX = '.parts.json'   # form/meshclose.py: triangles per solid of an STL that holds several solids

# The failures that say a mesh is not one closed, consistently oriented surface: what the pipeline's "Export mesh is
# closed" check fails on (form/checks.py) and what the texture audit calls closed and oriented (form/texturing.py,
# through topology() below). The size against the bed and the size against the CAD solid are other checks
# ("Fits the build volume", "STL matches the CAD solid"): a texture makes the STL larger than the smooth solid on
# purpose, and that is no hole in it.
CLOSED_FAILURES = ('empty_mesh', 'nonfinite_coordinates', 'degenerate_faces', 'duplicate_faces', 'open_boundary',
                   'nonmanifold_edges', 'inconsistent_winding', 'unexpected_component_count',
                   'nonpositive_component_volume')


class Triangles(list):
    """The triangles of an STL; `parts` (triangle counts per solid, from the STL's sidecar) when it has one."""
    parts = None


def _parts(path, count):
    """Triangle counts per solid from <stl>.parts.json, when they add up to the file's triangles; else None."""
    try:
        parts = json.loads(Path(str(path) + PARTS_SUFFIX).read_text(encoding='utf-8'))['parts']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if (isinstance(parts, list) and parts and all(isinstance(n, int) and n >= 0 for n in parts)
            and sum(parts) == count):
        return parts
    return None


def read_stl(path):
    triangles, encoding, digest = _read_stl(path)
    out = Triangles(triangles)
    out.parts = _parts(path, len(out))
    return out, encoding, digest


def _read_stl(path):
    data = Path(path).read_bytes()
    if len(data) >= 84:
        count = struct.unpack_from('<I', data, 80)[0]
        if len(data) == 84 + 50 * count:
            triangles = []
            for i in range(count):
                values = struct.unpack_from('<12fH', data, 84 + i * 50)
                triangles.append(tuple(tuple(values[j:j+3]) for j in (3, 6, 9)))
            return triangles, 'binary', hashlib.sha256(data).hexdigest()
    try:
        lines = data.decode('ascii').splitlines()
    except UnicodeDecodeError as exc:
        raise ValueError('Not a recognized binary or ASCII STL; possible truncation.') from exc
    if not lines or not lines[0].strip().lower().startswith('solid'):
        raise ValueError('ASCII STL must begin with solid; binary size may be invalid.')
    vertices = []
    facets = 0
    ends = 0
    for line in lines:
        fields = line.strip().split()
        if not fields:
            continue
        if fields[0].lower() == 'vertex':
            if len(fields) != 4:
                raise ValueError('Malformed vertex record.')
            vertices.append(tuple(float(v) for v in fields[1:]))
        elif fields[0].lower() == 'facet':
            facets += 1
        elif fields[0].lower() == 'endfacet':
            ends += 1
    if len(vertices) % 3 or facets != len(vertices) // 3 or facets != ends:
        raise ValueError('Inconsistent ASCII facet/vertex counts.')
    if not any(line.strip().lower().startswith('endsolid') for line in lines):
        raise ValueError('Missing ASCII endsolid.')
    triangles = [tuple(vertices[i:i+3]) for i in range(0, len(vertices), 3)]
    return triangles, 'ascii', hashlib.sha256(data).hexdigest()

def sub(a, b):
    return tuple(x-y for x, y in zip(a, b))

def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])

def dot(a, b):
    return sum(x*y for x, y in zip(a, b))

def audit(triangles, bed=(180, 180, 180), margin=5.0, expected_components=1,
          expected_size=None, dimension_tolerance=0.05, weld_grid=1e-6, parts=None):
    """parts: triangle counts per solid (default: the `parts` read_stl found beside the STL). Each solid is welded
    and screened as its own mesh: solids of an assembly that touch share faces, which is not a defect."""
    values = list(bed) + [margin, dimension_tolerance, weld_grid]
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Settings must be finite.')
    if min(bed) <= 0 or margin < 0 or 2*margin >= min(bed[:2]):
        raise ValueError('Invalid build envelope or XY margin.')
    if weld_grid <= 0 or dimension_tolerance < 0 or expected_components < 1:
        raise ValueError('Invalid tolerance, grid or component count.')
    if expected_size is not None and (len(expected_size) != 3 or
            not all(math.isfinite(v) and v > 0 for v in expected_size)):
        raise ValueError('Expected dimensions must be three finite positive values.')
    failures = []
    result = {'units': 'mm (assumed)', 'triangles': len(triangles),
              'weld_grid_mm': weld_grid, 'limitations': LIMITS,
              'failures': failures, 'status': 'FAIL'}
    if not triangles:
        failures.append('empty_mesh')
        return result
    if any(len(t) != 3 or any(len(v) != 3 for v in t) for t in triangles):
        raise ValueError('Each triangle must have three XYZ vertices.')
    vertices = [v for t in triangles for v in t]
    if not all(math.isfinite(c) for v in vertices for c in v):
        failures.append('nonfinite_coordinates')
        return result
    lo = [min(v[i] for v in vertices) for i in range(3)]
    hi = [max(v[i] for v in vertices) for i in range(3)]
    size = [b-a for a, b in zip(lo, hi)]
    origin = [(a+b)/2 for a, b in zip(lo, hi)]
    available = [bed[0]-2*margin, bed[1]-2*margin, bed[2]]
    fits = all(s <= a + 1e-6 for s, a in zip(size, available))
    result.update(bounds_mm=[lo, hi], size_mm=size, usable_envelope_mm=available,
                  fits_centered_axis_aligned=fits)
    if not fits:
        failures.append('exceeds_axis_aligned_envelope')
    if expected_size is not None:
        errors = [abs(a-b) for a, b in zip(size, expected_size)]
        result['dimension_errors_mm'] = errors
        if any(e > dimension_tolerance for e in errors):
            failures.append('unexpected_dimensions')
    edges = defaultdict(list)
    seen_faces = set()
    degenerate = duplicate = 0
    parent = list(range(len(triangles)))
    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def union(a, b):
        a, b = root(a), root(b)
        if a != b:
            parent[b] = a
    parts = parts if parts is not None else getattr(triangles, 'parts', None)
    owner = []
    if parts and sum(parts) == len(triangles):
        for k, n in enumerate(parts):
            owner += [k] * n
        result['solids_audited_separately'] = len(parts)
    else:
        owner = [0] * len(triangles)
    for i, t in enumerate(triangles):
        keys = [(owner[i],) + tuple(round(c / weld_grid) for c in v) for v in t]
        norm2 = dot(cross(sub(t[1], t[0]), sub(t[2], t[0])),
                    cross(sub(t[1], t[0]), sub(t[2], t[0])))
        if len(set(keys)) != 3 or norm2 <= weld_grid**4:
            degenerate += 1
        face = tuple(sorted(keys))
        duplicate += int(face in seen_faces)
        seen_faces.add(face)
        for a, b in zip(keys, keys[1:] + keys[:1]):
            edge = tuple(sorted((a, b)))
            edges[edge].append((i, 1 if a < b else -1))
    boundary = nonmanifold = winding = 0
    for entries in edges.values():
        boundary += int(len(entries) == 1)
        nonmanifold += int(len(entries) > 2)
        winding += int(len(entries) == 2 and entries[0][1] == entries[1][1])
        for item in entries[1:]:
            union(entries[0][0], item[0])
    volumes = defaultdict(float)
    for i, t in enumerate(triangles):
        a, b, c = (sub(v, origin) for v in t)
        volumes[root(i)] += dot(a, cross(b, c)) / 6.0
    result.update(degenerate_faces=degenerate, duplicate_faces=duplicate,
                  boundary_edges=boundary, edges_with_more_than_two_faces=nonmanifold,
                  inconsistent_winding_edges=winding, components=len(volumes),
                  signed_component_volumes_mm3=list(volumes.values()))
    for count, name in [(degenerate, 'degenerate_faces'), (duplicate, 'duplicate_faces'),
                        (boundary, 'open_boundary'), (nonmanifold, 'nonmanifold_edges'),
                        (winding, 'inconsistent_winding')]:
        if count:
            failures.append(name)
    if len(volumes) != expected_components:
        failures.append('unexpected_component_count')
    if any(v <= 1e-9 for v in volumes.values()):
        failures.append('nonpositive_component_volume')
    result['status'] = 'FAIL' if failures else 'PASS_LIMITED_SCREEN'
    return result

def closed_failures(result):
    """The failures of an audit() result that are about the surface itself (CLOSED_FAILURES), in its order."""
    return [f for f in result.get('failures', []) if f in CLOSED_FAILURES]


def topology(V, F, expected_components=None, weld_grid=1e-6):
    """The closed-surface part of audit() on an indexed mesh (numpy): the same counts and the same failure names,
    for a mesh that is in memory and already welded (form/texturing.audit). V (n, 3), F (m, 3)."""
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    V = np.asarray(V, float)
    F = np.asarray(F, np.int64)
    failures = []
    out = {'failures': failures}
    if not len(F):
        failures.append('empty_mesh')
        return out
    if not np.all(np.isfinite(V)):
        failures.append('nonfinite_coordinates')
        return out
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cr = np.cross(B - A, C - A)
    norm2 = np.einsum('ij,ij->i', cr, cr)
    rep = (F[:, 0] == F[:, 1]) | (F[:, 1] == F[:, 2]) | (F[:, 2] == F[:, 0])
    degenerate = int((rep | (norm2 <= weld_grid ** 4)).sum())
    _u, cnt_f = np.unique(np.sort(F, axis=1), axis=0, return_counts=True)
    duplicate = int((cnt_f - 1).sum())
    E = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    key = np.minimum(E[:, 0], E[:, 1]) * (int(F.max()) + 1) + np.maximum(E[:, 0], E[:, 1])
    uk, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    fwd = np.bincount(inv, weights=(E[:, 0] < E[:, 1]).astype(float), minlength=len(uk))
    boundary = int((cnt == 1).sum())
    nonmanifold = int((cnt > 2).sum())
    winding = int(((cnt == 2) & (fwd != 1)).sum())
    n = len(F)
    tri = np.tile(np.arange(n), 3)
    order = np.argsort(inv, kind='stable')
    g, t = inv[order], tri[order]
    j = np.nonzero(g[1:] == g[:-1])[0]
    graph = coo_matrix((np.ones(len(j)), (t[j], t[j + 1])), shape=(n, n))
    ncomp, lab = connected_components(graph, directed=False)
    origin = (V[F.reshape(-1)].min(0) + V[F.reshape(-1)].max(0)) / 2
    a, b, c = A - origin, B - origin, C - origin
    vols = np.bincount(lab, weights=np.einsum('ij,ij->i', a, np.cross(b, c)) / 6.0, minlength=ncomp)
    out.update(degenerate_faces=degenerate, duplicate_faces=duplicate, boundary_edges=boundary,
               edges_with_more_than_two_faces=nonmanifold, inconsistent_winding_edges=winding,
               components=int(ncomp), signed_component_volumes_mm3=[float(v) for v in vols])
    for count, name in [(degenerate, 'degenerate_faces'), (duplicate, 'duplicate_faces'), (boundary, 'open_boundary'),
                        (nonmanifold, 'nonmanifold_edges'), (winding, 'inconsistent_winding')]:
        if count:
            failures.append(name)
    if expected_components is not None and ncomp != expected_components:
        failures.append('unexpected_component_count')
    if np.any(vols <= 1e-9):
        failures.append('nonpositive_component_volume')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stl', type=Path)
    parser.add_argument('--bed', nargs=3, type=float, default=[180, 180, 180])
    parser.add_argument('--margin', type=float, default=5.0)
    parser.add_argument('--expected-components', type=int, default=1)
    parser.add_argument('--expect-size', nargs=3, type=float)
    parser.add_argument('--dimension-tolerance', type=float, default=0.05)
    parser.add_argument('--weld-grid', type=float, default=1e-6)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    try:
        triangles, encoding, digest = read_stl(args.stl)
        result = audit(triangles, args.bed, args.margin, args.expected_components,
                       args.expect_size, args.dimension_tolerance, args.weld_grid)
        result.update(file=str(args.stl), encoding=encoding, sha256=digest)
        code = 0 if result['status'] == 'PASS_LIMITED_SCREEN' else 1
    except (ValueError, OSError, OverflowError, struct.error) as exc:
        result = {'status': 'ERROR', 'error': str(exc), 'limitations': LIMITS}
        code = 2
    rendered = json.dumps(result, indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered + '\n', encoding="utf-8")
    print(rendered)
    return code

if __name__ == '__main__':
    sys.exit(main())

# >>> fast-anything: form.mesh_audit.audit >>>
# Uses the verified Rust port. FAST_ANYTHING_DISABLE=1 runs the Python above instead.
# Undo with:  fast-anything disable form.mesh_audit.audit
def _fast_anything_load():
    import os, sys
    if os.environ.get("FAST_ANYTHING_DISABLE"):
        return None
    lib = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.fast/lib"))
    if lib not in sys.path:
        sys.path.append(lib)
    try:
        from fa_form_mesh_audit_audit import audit
    except ImportError:
        return None
    return audit
audit = _fast_anything_load() or audit
del _fast_anything_load
# <<< fast-anything: form.mesh_audit.audit <<<
