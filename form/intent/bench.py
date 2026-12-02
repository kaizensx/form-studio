"""The design-intelligence benchmark, built from Form Studio's own exemplars (scripts/intent_bench.py runs it).

Three parts, every number measured by a real kernel build in this process (form/intent/local.py):

  critique   each exemplar built, scored (form/intent/score.py), its safe fixes applied, built and scored again:
             the score before and after, how many designs had a safe fix, and whether every fixed design still builds
  repair     each FeatureDesign exemplar given one deliberately failing feature (a fillet wider than the part, a fuse
             across a 0.02 mm gap, a wall offset thicker than the part): does it build as given (it must not), and
             does repair.run find a rewrite that builds, within its three-build cap
  preflight  sources with a mistake preflight can see without a kernel (a zero-size Box, a fillet larger than the
             primitive it rounds, a default outside its range): caught by the rules that existed before this work
             ("before") and by all of them ("after"); then the 86 good designs, for false alarms

There is no external benchmark that runs here: form bench (form/bench) needs a model to write the designs. This is
the local one, and it says what it measures.
"""
from __future__ import annotations

import re
import time

HEAVY = {"helmet", "hero_helmet", "open_face_helmet", "scifi_helmet", "mouse", "character_mask", "prop_mask",
         "game_controller", "creature_horn", "robot_head"}           # minutes each; left out of the nightly table
NEW_PREFLIGHT = ("param_ranges", "degenerate", "fillet_size")
PROCESS_BY_CATEGORY = {"enclosure": "injection", "consumer": "injection"}


def exemplar_names(include_heavy: bool = False) -> list[str]:
    from .. import exemplars
    return [e["name"] for e in exemplars.catalogue() if include_heavy or e["name"] not in HEAVY]


def _ctx(category: str):
    from . import rules
    proc = PROCESS_BY_CATEGORY.get(category, "fdm")
    return rules.context(purpose="print" if proc == "fdm" else "model", process=proc)


def critique(names: list[str], log=print) -> list[dict]:
    from .. import exemplars
    from . import local, score
    out = []
    for name in names:
        e = exemplars.get(name)
        src = e["source"]
        ctx = _ctx(e.get("category", ""))
        t0 = time.time()
        b = local.build(src, metrics=True, section=True)
        row = {"name": name, "process": ctx.process, "built": bool(b.get("ok")), "s": b.get("s")}
        if not b.get("ok"):
            row["error"] = (b.get("error") or str(b.get("skipped"))[:200])
            out.append(row)
            log(f"  {name}: did not build ({row['error'][:80]})")
            continue
        s = score.of(src, b["values"], ctx, metrics=b["metrics"], section=b.get("section"))
        score.validate_fixes(src, b["values"], s["fixes"])
        safe = score.combine_safe(s["fixes"])
        row.update(before=s["overall"], axes_before={a: x["score"] for a, x in s["axes"].items()},
                   fixes=len(s["fixes"]), safe_fixes=len(safe), changes=safe,
                   section_before=(b.get("section") or {}).get("S_min_mm3"))
        if safe:
            b2 = local.build(src, {**b["values"], **safe}, metrics=True, section=True)
            row["fixed_built"] = bool(b2.get("ok"))
            if b2.get("ok"):
                s2 = score.of(src, b2["values"], ctx, metrics=b2["metrics"], section=b2.get("section"))
                row.update(after=s2["overall"], axes_after={a: x["score"] for a, x in s2["axes"].items()},
                           section_after=(b2.get("section") or {}).get("S_min_mm3"))
            else:
                row["fixed_error"] = (b2.get("error") or str(b2.get("skipped")))[:200]
        else:
            row["after"] = s["overall"]
        row["s"] = round(time.time() - t0, 1)
        out.append(row)
        log(f"  {name}: {row.get('before')} -> {row.get('after')} ({row['safe_fixes']} safe fix(es), {row['s']} s)")
    return out


# ---- repair ------------------------------------------------------------------------------------------------

MUTATIONS = {
    "fillet_too_big": ('    @feature("Mutation: fillet")\n    def mutation(self, v, body):\n'
                       '        return _bd.fillet(body.edges().group_by(_bd.Axis.Z)[-1], {big})\n'),
    "fuse_gap": ('    @feature("Mutation: boss")\n    def mutation(self, v, body):\n'
                 '        bb = body.bounding_box()\n'
                 '        return body + _bd.Pos(bb.center().X, bb.center().Y, bb.max.Z + 0.02 + {h} / 2) * '
                 '_bd.Box({w}, {w}, {h})\n'),
    "shell_too_thick": ('    @feature("Mutation: shell")\n    def mutation(self, v, body):\n'
                        '        return _bd.offset(body, amount=-{big}, openings=body.faces().sort_by(_bd.Axis.Z)[-1])\n'),
}
IMPORT = "import build123d as _bd\n"


def mutate(source: str, kind: str, bbox: list) -> str:
    """The source with one failing feature appended to its design class (FeatureDesign only)."""
    small = min(x for x in bbox if x > 0)
    return mutate_code(source, MUTATIONS[kind].format(big=round(0.75 * small, 2), w=round(0.2 * small, 2),
                                                      h=round(0.3 * small, 2)))


def _last_class_is_design(source: str) -> bool:
    import ast
    tree = ast.parse(source)
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    if not classes or tree.body[-1] is not classes[-1]:
        return False
    return any(getattr(b, "id", getattr(b, "attr", "")) == "FeatureDesign" for b in classes[-1].bases)


BUILD_TIMEOUT = 90          # seconds per mutation build: an OCCT offset can run for an hour and never return


def _serve(conn) -> None:
    """The build worker: one local.build per source received, until None."""
    from . import local
    while True:
        source = conn.recv()
        if source is None:
            return
        try:
            conn.send(local.build(source))
        except BaseException as e:                     # the parent must get an answer, whatever happened
            conn.send({"ok": False, "error": f"{type(e).__name__}: {e}"[:400], "skipped": []})


class _Worker:
    """A spawned process that builds for the repair suite and is killed and replaced when a build runs past the
    limit (a call inside OCCT cannot be interrupted in-process, and a fork of a process that loaded OCCT can
    deadlock, so the worker is spawned)."""

    def __init__(self):
        self.p = None
        self.conn = None

    def _start(self):
        import multiprocessing as mp
        ctx = mp.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.p = ctx.Process(target=_serve, args=(child,), daemon=True)
        self.p.start()

    def build(self, source: str, timeout: float) -> dict:
        if self.p is None or not self.p.is_alive():
            self._start()
        self.conn.send(source)
        if self.conn.poll(timeout + 30 * (not getattr(self, "_warm", False))):   # the first build imports the kernel
            self._warm = True
            return self.conn.recv()
        self.close(kill=True)
        return {"ok": False, "timeout": True, "error": f"timed out after {timeout:g} s", "skipped": [], "log": [],
                "s": timeout}

    def close(self, kill: bool = False):
        if self.p is None:
            return
        if kill:
            self.p.kill()
        else:
            try:
                self.conn.send(None)
            except OSError:
                pass
        self.p.join(10)
        self.p = None
        self._warm = False


_WORKER = _Worker()


def _timed_build(source: str, timeout: float = BUILD_TIMEOUT) -> dict:
    """local.build in the worker process, killed after `timeout` s. A build that times out is a build that failed:
    {"ok": False, "timeout": True, ...}."""
    return _WORKER.build(source, timeout)


def repair_suite(names: list[str], log=print, kinds=tuple(MUTATIONS), timeout: float = BUILD_TIMEOUT) -> list[dict]:
    from .. import exemplars
    from . import local, repair
    from .repair import run
    out = []
    for name in names:
        src = exemplars.get(name)["source"]
        if not _last_class_is_design(src):
            continue
        base = local.build(src, metrics=True)
        if not base.get("ok"):
            continue
        bbox = (base["metrics"].get("proportions") or {}).get("bbox_mm") or [10, 10, 10]
        for kind in kinds:
            if kind == "fuse_gap" and (base["metrics"].get("solids") or 1) > 1:
                continue                  # several parts laid apart: the box centre can land between them (a real miss)
            m = mutate(src, kind, bbox)
            t0 = time.time()
            b = _timed_build(m, timeout)
            sk = [x for x in b.get("skipped") or [] if x["feature"] == "mutation"]
            row = {"name": name, "kind": kind, "fails_as_given": bool(sk) or not b.get("ok")}
            if b.get("timeout"):
                row.update(timeout=True, note=f"the mutation as given ran past {timeout:g} s: not counted")
                out.append(row)
                log(f"  {name}/{kind}: {row['note']}")
                continue
            if not sk:
                row["note"] = "the mutation built as given: not a failing feature" if b.get("ok") else (b.get("error") or "")[:160]
                out.append(row)
                log(f"  {name}/{kind}: {row['note'][:80]}")
                continue

            seen: dict = {}

            def build(s):
                r = _timed_build(s, timeout)
                if r.get("timeout"):
                    seen[s] = None
                    return False, {"message": r["error"]}
                k = [x for x in r.get("skipped") or [] if x["feature"] == "mutation"]
                e = next((x for x in r.get("log") or [] if x["feature"] == "mutation"), {})
                ok = (r.get("ok") or (not k and not r.get("error"))) and not e.get("unchanged")
                seen[s] = e.get("dvol")
                return ok, (k[0] if k else ({"message": "the feature built but changed nothing"} if e.get("unchanged") else None))

            r = run(m, "mutation", sk[0], build)
            row.update(operation=(sk[0].get("diagnosis") or {}).get("operation") or repair.operation_of(
                sk[0].get("diagnosis") or {}, MUTATIONS[kind]), repaired=r["fixed"], strategy=r.get("strategy"),
                tried=[t["strategy"] for t in r["tried"]], s=round(time.time() - t0, 1),
                dvol_mm3=seen.get(r.get("source")) if r["fixed"] else None)
            out.append(row)
            log(f"  {name}/{kind}: {row['operation']} -> {'repaired by ' + str(row['strategy']) if row['repaired'] else 'not repaired'}")
    _WORKER.close()
    return out


# ---- preflight -------------------------------------------------------------------------------------------------

PF_MUTATIONS = {
    "zero_box": ('    @feature("Mutation: tab")\n    def mutation(self, v, body):\n'
                 '        return body + _bd.Box(10, 0, 4)\n'),
    "fillet_on_primitive": ('    @feature("Mutation: rounded tab")\n    def mutation(self, v, body):\n'
                            '        tab = _bd.Box(12, 6, 3)\n'
                            '        return body + _bd.fillet(tab.edges(), 2)\n'),
    "default_out_of_range": None,
}


def preflight_suite(names: list[str]) -> dict:
    from .. import exemplars, preflight
    rows = []
    for name in names:
        src = exemplars.get(name)["source"]
        if not _last_class_is_design(src):
            continue
        for kind, code in PF_MUTATIONS.items():
            if code is None:
                m = re.sub(r'(Param\("[a-z_0-9]+", "[^"]*", )(\d+(?:\.\d+)?)(, )(\d+(?:\.\d+)?)',
                           lambda mm: f"{mm.group(1)}{float(mm.group(4)) - 1:g}{mm.group(3)}{mm.group(4)}", src, count=1)
                if m == src:
                    continue
            else:
                m = mutate_code(src, code)
            f = preflight.check(m)["findings"]
            base = {preflight.key(x) for x in preflight.check(src)["findings"]}
            new = [x for x in f if preflight.key(x) not in base and x["severity"] in ("error", "warn")]
            rows.append({"name": name, "kind": kind,
                         "before": any(x["rule"] not in NEW_PREFLIGHT for x in new),
                         "after": bool(new), "rules": sorted({x["rule"] for x in new})})
    clean = []
    for name in exemplar_names(include_heavy=True):
        f = preflight.check(exemplars.get(name)["source"])["findings"]
        clean.append(sum(1 for x in f if x["rule"] in NEW_PREFLIGHT))
    return {"rows": rows, "false_alarms_on_exemplars": sum(clean), "exemplars_checked": len(clean)}


def mutate_code(source: str, code: str) -> str:
    lines = source.rstrip("\n").splitlines(keepends=False)
    out = "\n".join(lines) + "\n\n" + code
    out_lines = out.splitlines(keepends=True)
    first = next(i for i, ln in enumerate(out_lines) if ln.startswith(("from ", "import ")))
    out_lines.insert(first, IMPORT)
    return "".join(out_lines)
