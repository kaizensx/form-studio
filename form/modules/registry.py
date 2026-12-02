"""The module table: every optional part of Form Studio by the neutral name a person sees.

One row per module: its stable id (the installer registry id, the engine environment's folder name and the key in
stored settings; never renamed), the label shown in the app and the docs, one line on what it adds, and how it
arrives:

    env       a Python environment of its own, installed only from the pinned lock (form/modules/lock.json)
    download  data Form Studio downloads itself (model weights, an example corpus)
    builtin   ships inside the app
    app       a program Form Studio drives: installed from the mirror at its tested version into Form Studio's own
              folder (form/modules/apps.py), or the person's own copy when they choose it or the platform has no
              pinned build

Every user-facing string about a module comes from here (the app's Modules page, the installer registry's labels, the
CLI). The projects a module is built on are named only in THIRD_PARTY_NOTICES.md and Settings › About › Licences.
A slicer is the one exception a person needs: the label says which printers it is for ("for Bambu printers").
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    id: str
    label: str
    purpose: str            # one line: what it adds
    kind: str               # env | download | builtin | app
    size: str = ""          # a rough size for when the lock has no number for this platform (apps, downloads)
    group: str = "modules"  # modules | slicing
    noncommercial: bool = False
    about: str = ""         # the longer text on its row: what it does for the person and when they would want it


MODULES: tuple[Module, ...] = (
    Module("kernel", "CAD kernel", "Builds every part as exact, editable solids, and exports STEP, STL and 3MF.",
           "builtin", "in the app",
           about="The geometry engine every design is built with: exact solids, the same kind STEP files carry. Form Studio cannot build anything without it."),
    Module("parts", "Standard parts module", "Real screws, threads, bearings and gears at their catalogue sizes.",
           "builtin", "about 5 MB",
           about="Libraries of standard hardware, so a design can use real screws, threads, bearings and gears at their true sizes instead of drawn stand-ins."),
    Module("recon.cadfit", "Mesh-to-CAD module",
           "Searches extrudes and revolves that fit a mesh, as one more editable mesh-to-CAD candidate.",
           "env", "about 0.7 GB", noncommercial=True,
           about="Tries extrusions and revolves against a mesh and keeps the ones that fit it best, as an editable program. Slower than the built-in route; worth it when a part made of extruded and turned shapes does not come out right. Runs on this computer, out of the app. Non-commercial use only."),
    Module("recon.learned", "Learned reconstruction module",
           "A learned model proposes sketch-and-extrude programs for simple, boxy meshes.",
           "env", "about 4 GB", noncommercial=True,
           about="A learned model reads a mesh as a point cloud and writes a sketch-and-extrude CAD program for it. Worth it if you often turn STL or 3MF files of simple, boxy parts into editable CAD. Runs on this computer, offline once downloaded. Non-commercial use only."),
    Module("game.coacd", "Collision module",
           "Splits a concave part into convex pieces for tighter game collision.", "env", "about 60 MB",
           about="Splits a concave part into several convex pieces for a game engine's physics. Worth it for game assets with hollows, arches or handles, where one convex hull per part would close the openings. Runs out of the app."),
    Module("fea", "Strength module",
           "Stress, displacement, natural frequencies and buckling, with the error stated.", "env", "about 190 MB",
           about="Answers “will it hold?”: pick the faces that are held and the faces that are loaded, and get stress, displacement and a safety factor against the material's yield, with the discretisation error stated. Also natural frequencies and the load at which a slender part buckles. The mesh is refined until the answer stops changing; a study that does not converge says so. Linear elastic, small strain. Runs on this computer, out of the app."),
    Module("robot.mujoco", "Robot simulation module",
           "Loads the robot files Form Studio writes and steps them under gravity.", "env", "about 120 MB",
           about="Opens the robot files Form Studio writes from an assembly in a URDF reader and a physics engine, so they are proved to load, not only written. Worth it when the robot files go to ROS, MoveIt or a simulator."),
    Module("exemplars.cadevolve", "Example library module",
           "About 8,000 parametric example programs the agent can read for construction ideas.",
           "download", "about 56 MB, one file",
           about="A library of about 8,000 parametric example programs the agent can look at for construction ideas, after Form Studio's own examples. Reference text only: never run."),
    Module("exemplars.library", "Study library",
           "Real CAD models the agent studies for constructions: parametric code, STEP parts and assembly mates.",
           "download", "about 1.2 GB",
           about="A searchable library of about 164,000 real CAD models from openly licensed sources: parametric programs, catalogue STEP parts and assembly mate graphs. The agent looks at the closest ones for how a mechanism or feature is built, after Form Studio's own examples. Every file keeps its licence and attribution. Read as data, never run. Off until you install it."),
    Module("exemplars.library.study", "Study-only sets",
           "Adds non-commercial and copyleft sets, fetched from their publishers, for study only.", "download",
           "about 4 GB", noncommercial=True,
           about="Fetches research datasets and copyleft libraries from their original publishers onto this computer and adds them to the Study library's index. Their licences are non-commercial, share-alike, copyleft or not stated, so the agent sees them as patterns and notes only, never as code to copy."),
    Module("kicad", "Board module",
           "Design-rule and electrical-rule checks and fab files for designs made around a circuit board.", "app",
           about="Board checks run the Board module's design-rule and electrical-rule checks and report its findings as its own; Board fab files makes Gerbers, drill files, pick-and-place, the BOM and the board STEP. Boards are read and enclosures checked without it."),
    Module("freerouting", "Routing module", "A second autorouter for circuit boards, run when you ask for it.", "app",
           about="A second autorouter. Form Studio routes boards with its own router; with this installed and its switch on, board routing can hand it the board and read its result back. It runs as a separate program, with the Java runtime it was tested with, both installed into Form Studio's own folder."),
    Module("slicer.bambu", "Slicing module for Bambu printers", "Slices designs made for printing on Bambu printers.",
           "app", "about 200 MB", group="slicing"),
    Module("slicer.orca", "Slicing module for most printers",
           "Slices for most printers: Bambu, Prusa, Creality, Voron and more.", "app", "about 150 MB", group="slicing"),
    Module("slicer.prusa", "Slicing module for Prusa printers", "Slices for Prusa printers and many others.",
           "app", "about 100 MB", group="slicing"),
    Module("slicer.superslicer", "Slicing module with extra settings",
           "Slices for Prusa-style printers, with more settings to tune.", "app", "about 120 MB", group="slicing"),
    Module("slicer.qidi", "Slicing module for QIDI printers", "Slices for QIDI printers (Q1 Pro, Q2, X-Plus 4).",
           "app", "about 170 MB", group="slicing"),
    Module("slicer.elegoo", "Slicing module for Elegoo printers", "Slices for Elegoo printers (Centauri Carbon, Neptune).",
           "app", "about 200 MB", group="slicing"),
    Module("slicer.snapmaker", "Slicing module for Snapmaker printers",
           "Slices for Snapmaker printers (U1, J1, Artisan, A-series).", "app", "about 260 MB", group="slicing"),
)

def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


BY_ID = {m.id: m for m in MODULES}
ENV_IDS = tuple(m.id for m in MODULES if m.kind == "env")
# the slicer kinds by the printers they are for: the one place a person picks a slicer by brand
SLICER_CHOICE = {"auto": "Automatic", **{m.id.split(".", 1)[1]: _cap(m.label.replace("Slicing module ", ""))
                                          for m in MODULES if m.group == "slicing"}}


def get(mid: str) -> Module | None:
    return BY_ID.get(mid)


def label(mid: str, default: str = "") -> str:
    m = BY_ID.get(mid)
    return m.label if m else (default or mid)


def public() -> list[dict]:
    return [{"id": m.id, "label": m.label, "purpose": m.purpose, "kind": m.kind, "size": m.size, "group": m.group,
             "noncommercial": m.noncommercial, "about": m.about or m.purpose} for m in MODULES]
