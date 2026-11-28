"""Form Studio's modules: the optional parts a person installs from Settings > Modules, in one package.

    registry.py   the module table: id, neutral label, one-line purpose, kind, size (every user-facing string)
    lock.py       the lock manifest (lock.json): every pinned file per platform with its size and SHA-256
    mirror.py     the mirror client: fetch a pinned file from Form Studio's own mirror and check it
    envs.py       module environments: uv, Python and the wheels from the lock, installed offline and moved into
                  place only when everything worked (form/engines.py is this module under its old name)
    apps.py       programs (slicers, Blender, FreeCAD, OpenSCAD, KiCad, Freerouting) at their tested version from the
                  mirror, into Form Studio's own folder; "use my own copy"
    data.py       data modules from the mirror (the example library, the learned-reconstruction weights)
    items.py      the installer registry rows of the modules: detect, install methods, remove
    status.py     the Modules page and the Licences view: each module's label, purpose, size and state
    compat.py     the compatibility watch's list: which program version works with which Form Studio version, read at
                  most once a day; the decision between the person's own copy and the pinned one
    ed25519.py    the signature check of that list (plain Python)

Nothing here imports the CAD kernel, and nothing runs or downloads at import.
"""
