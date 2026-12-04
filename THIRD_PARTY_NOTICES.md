# Third-party notices

Form Studio is licensed under AGPL-3.0-or-later with the Form Studio Design Exception (see `LICENSE` and
`LICENSE-EXCEPTION.md`). This file credits outside projects whose ideas Form Studio's code builds on, and records
any outside material it contains.

Each entry says what was taken and whether any code or material was copied. Most entries are ideas
**reimplemented** in Form Studio's own code, with no code copied ("Ideas reimplemented, no code copied"). Two entries
contain outside material, under their own licences: kulibinai/CADEvolve (exemplars hand-ported from its seed examples,
Apache License 2.0) and CADFit (its code included and modified, CC BY-NC 4.0, with its author's permission). Each entry
names the exact commit that was read. The last two sections list the libraries the app ships and the optional engines
(modules) that Settings › Modules installs only when you ask. In the app these notices appear under Settings ›
About › Licences; the app's other pages use the neutral module names given below.

## nickpagz/stl2step

- Source: https://github.com/nickpagz/stl2step, commit `ae32fab1f8d081b125d6ad8727c11bf5a0947fd4`
- Licence: Apache License 2.0
- Ideas taken from `src/stlstep/featurecheck.py`: the slice-occupancy IoU on three axes, the per-opening shape match,
  the internal-void gap and a tolerance relative to the part's size.
- Where: `form/recon/gates.py` (new code on numpy and scipy, with winding-number voxels and Form Studio's own plane
  sections, `form/remodel/sections.py`).
- Ideas reimplemented, no code copied.

## kulibinai/cadena (CADENA)

- Source: https://github.com/kulibinai/cadena, commit `b636649d1c59e4a4b52f5b683af18d6b136b082b`
- Licence: MIT
- Idea taken from `utils/gms.py`: the GMS metric. Surfaces are matched within a distance and an angle tolerance, the
  precision and recall of the matches are combined, and the score is the area over the curve across angle tolerances
  from 0 to 25 degrees.
- Where: `form/recon/gms.py`. It is new code on scipy's `cKDTree`, labelled "GMS-compatible". It has not been
  cross-checked number for number against the upstream code. `tests/test_recon_gates.py` runs that check when
  pykdtree is installed and `FORM_GMS_UPSTREAM` points at your own copy of upstream `utils/gms.py`.
- Benchmark data: `scripts/cadena_bench.py` can score Form Studio on CADENA-Bench
  (https://huggingface.co/datasets/kulibinai/cadena-bench, tagged MIT). It downloads the data only when you pass
  `--download`, writes nothing into this repository and publishes aggregates only. The dataset card says its meshes
  come from the MCB, TMCAD and CADNet corpora. Form Studio has not checked those licences, so no mesh from the dataset
  is in this repository.
- Ideas reimplemented, no code copied.

## pberlizov/ViminCADConverter

- Source: https://github.com/pberlizov/ViminCADConverter, commit `dd27fa2da6e5a5dade590244f6a3b2edea7f8dc4`
- Licence: MIT
- Idea taken from `benchmarks/cases.json`: testing a mesh converter against scan artifacts (vertex noise and other
  imperfections of real scans).
- Where: the "scan artifacts" class of `scripts/recon_bench.py`, with `tests/recon_fixtures.py` `scan_artifact`
  (Gaussian noise, quantised coordinates, missing faces). This is new code.
- Ideas reimplemented, no code copied.

## kulibinai/CADEvolve

- Source: https://github.com/kulibinai/CADEvolve @ e30e6358648df661247815c67414cd42079f8b41; dataset
  huggingface.co/datasets/kulibinai/cadevolve @ 7543a3c1103b72c71f40ec71d6cacd1a50a77a16
- Licence: Apache License 2.0, Copyright 2025 Lomonosov Moscow State University. Copy: form/exemplars/LICENSE-CADEvolve
- Use: twelve exemplars in form/exemplars (their META "origin" names the seed) are modified works, hand-ported from
  its seed examples to build123d / Form Studio. The opt-in corpus (`form install exemplars.cadevolve`) fetches only
  CADEvolve-G/parametric_generators.json, unmodified, from Form Studio's module mirror and reads it as text; nothing
  from the ABC-* or ShapeNet-* folders is mirrored or kept.
- Many of CADEvolve's seed examples come from the CadQuery documentation examples (CadQuery, Apache License 2.0,
  https://github.com/CadQuery/cadquery), credited here as well.

## kulibinai/cadmageddon

- Source: https://github.com/kulibinai/cadmageddon @ 368fb87
- Licence: MIT
- Ideas taken: the residual as a work list of missing and extra bodies with angles about an axis
  (`contrib/instruments/residual.py`), pick-best by residual (`scripts/pick_best.py`) and the stall rule
  (`agent_run.py`).
- Where: `form/remodel/residual.py` and the `reference_parts` topic of `form/design_guide.py`. This is new code.
- Ideas reimplemented, no code copied.

## ghadinehme/CADFit

- Source: https://github.com/ghadinehme/CADFit, commit `227a7acdc6972c646859d7e12da279e6e4ae2789`. Work: "CADFit:
  Precise Mesh-to-CAD Program Generation with Hybrid Optimization" (ICML 2026), by Ghadi Nehme, Eamon Whalen and Faez
  Ahmed.
- Licence: Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0). Copy:
  `form/recon/cadfit/LICENSE`.
- **Code copied and modified.** CADFit's algorithm files are included in `form/recon/cadfit/vendor/` and modified for
  Form Studio, with the author's permission, as stated by the Form Studio project owner on 2026-11-21. Every vendored
  file keeps its attribution and names its changes; `form/recon/cadfit/PERMISSION.md` lists the files, the functions
  taken and every change.
- **Form Studio's own licence (AGPL-3.0-or-later) does not cover `form/recon/cadfit/`.** The whole folder (the vendored code and the files
  written to run it) is under CADFit's terms, so it can be removed or licensed as one unit.
- Use: an optional mesh-to-CAD candidate, off unless `[recon] cadfit = true`, needing `pip install
  form-studio[cadfit]`. The packaged app does not include the vendored search code; it ships the hook and this
  folder's `LICENSE` and `PERMISSION.md`, and reports that CADFit needs form-studio[cadfit].

## Libraries the app is built on

Used as libraries, installed from PyPI and bundled unmodified in the packaged app by `packaging/form.spec`. Until
2026-11-28 the README and the About sheet credited these; this section keeps every one of those credits.

- **build123d** 0.13.0 (https://github.com/gumyr/build123d). Licence: Apache License 2.0. The modelling library every
  design is written with (in the app: the CAD kernel).
- **Open CASCADE Technology**, through the OCP bindings (cadquery-ocp, https://github.com/CadQuery/OCP, Apache License
  2.0). OCCT itself (https://dev.opencascade.org) is GNU LGPL 2.1 with the Open CASCADE exception
  (https://dev.opencascade.org/resources/licensing): the geometry kernel, as unmodified shared libraries.
- **Qt** and **PySide6** (https://doc.qt.io/qtforpython-6/licenses.html). Licence: GNU LGPL 3.0. The interface
  toolkit, as unmodified shared libraries.
- **NumPy** (BSD-3-Clause), **Pillow** (MIT-CMU), **pypdfium2** (Apache License 2.0 or BSD-3-Clause; PDFium is
  BSD-3-Clause and Apache License 2.0) and the **MCP Python SDK** (MIT): numerics, images, PDF pages and the agent
  protocol. The full list of the app's dependencies is in `pyproject.toml` and `requirements.lock`.
- **truststore** 0.10 (https://github.com/sethmlarson/truststore). Licence: MIT. Lets downloads trust the operating
  system's own certificate store (the macOS keychain, the Windows certificate store), so a company CA that IT
  installed is trusted (`form/net.py`).
- **three.js** (https://threejs.org). Licence: MIT. Draws the website (`site/vendor/`).

## Optional extras from PyPI

Not bundled and not installed by the app: a person who wants them installs the extra with pip
(`pip install "form-studio[ocr]"`). Licences are from each package's published metadata.

- **`[ocr]`: text on drawings read as pictures** (`form/drawing/raster.py`).
  - **RapidOCR** (`rapidocr_onnxruntime` 1.4, https://github.com/RapidAI/RapidOCR). Licence: Apache License 2.0. It
    carries the PaddleOCR detection and recognition models, also Apache License 2.0.
  - What it installs with it:
    - **ONNX Runtime** (`onnxruntime`, https://github.com/microsoft/onnxruntime): MIT.
    - **OpenCV** (`opencv-python`, https://github.com/opencv/opencv-python): Apache License 2.0.
    - **pyclipper**: MIT. **Shapely**: BSD-3-Clause. **six**: MIT. **PyYAML**: MIT. **tqdm**: MPL-2.0 and MIT.
    - NumPy and Pillow, as listed above.

## Native speed-ups

A few pure-Python hot spots have Rust versions in `.fast/ports/` (the renderer's z-buffer, the STL screen, the
primitive fits' Jacobian, closest points on triangles, the assembly checks' proximity queries).
`scripts/build_native.py` builds them into `.fast/lib`, the packaged app carries the built libraries, and each module
keeps its Python and uses it whenever the library is not there (or `FAST_ANYTHING_DISABLE=1` is set).

- **fast-anything** 0.9.2 (https://github.com/EL4CTEO/fast-anything). Licence: MIT, Copyright (c) 2026 EL4CTEO.
  The tool that profiled the workloads, recorded real calls, generated each port's crate skeleton and the short block
  at the end of each ported module, and replayed the recorded calls against the Rust. The Rust in each `src/lib.rs`
  is Form Studio's own. Generated files keep their "generated by fast-anything" line.
- Compiled into the libraries: **PyO3** and its macros (MIT or Apache License 2.0), **rust-numpy** (BSD-2-Clause, Copyright (c) 2017, Toshiki Teramura; redistributed in binary form under that
  licence's conditions and disclaimer, https://github.com/PyO3/rust-numpy/blob/main/LICENSE),
  **ndarray**, **num-complex**, **num-integer**, **num-traits**, **matrixmultiply**, **rawpointer** (MIT or Apache
  License 2.0), **portable-atomic** (Apache License 2.0 or MIT), **once_cell**, **libc** and **rustc-hash** (MIT or
  Apache License 2.0). Exact versions are in each port's `Cargo.lock`.

## Fonts that ship with the app

- **Geist** and **Geist Mono** (The Geist Project Authors, https://github.com/vercel/geist-font): SIL Open Font
  License 1.1. `form/app/assets/fonts/Geist.ttf`, `GeistMono.ttf` (Latin subsets, unmodified outlines), licence texts
  beside them (`Geist-LICENSE.txt`, `GeistMono-LICENSE.txt`). The interface typeface and its numbers.
- **Instrument Sans** (The Instrument Sans Project Authors): SIL Open Font License 1.1.
  `form/app/assets/fonts/InstrumentSans.ttf`, licence beside it. Lettering on share cards and renders.
- **Lucide** icons as a font: ISC License. `form/app/assets/fonts/lucide.ttf`, licence beside it.

## Standard-parts libraries that ship with the app

These are used as libraries (installed from PyPI, bundled in the packaged app by `packaging/form.spec`), not copied
into Form Studio's source. Form Studio's own tables in `form/parts.py` repeat a few of their published dimension
values (screw heads, nuts, washers, tap drills, bearings) so the common sizes work without them; a test checks the
tables against the library.

- **gumyr/bd_warehouse** 0.4.0 (https://github.com/gumyr/bd_warehouse, tag `v0.4.0`, commit
  `8e9be0645b53db3d7414f74828c2d67b0da21138`). Licence: Apache License 2.0. Used by `form/parts.py` for ISO screws,
  nuts, washers and heat-set inserts, ISO, trapezoidal, ACME and plastic-bottle threads, deep-groove bearings,
  roller-chain sprockets, ASME B16.5 flanges and the pipe-size table. Form Studio works around two 0.4.0 issues
  without changing the library: the ISO 1580 length list reads 6 and 8 mm as 68 (fixed upstream after 0.4.0), and
  `Pipe` does not resolve the materials "pvc", "steel" and "iron", so `parts.pipe` builds the tube from the size table.
- **bd_materials** 0.2.6 (https://github.com/bernhard-42/bd_materials, tag `v0.2.6`, commit
  `c3299932006f87ac44f063eed983fe46b67f1abb`; gumyr/bd_materials is a fork of it). Licence: Apache License 2.0.
  Used by `form/material_library.py` for densities and typical property ranges. bd_warehouse depends on it.
- **threejs-materials** 1.2.5 (https://github.com/bernhard-42/threejs-materials). Licence: Apache License 2.0.
  bd_materials reads its PBR values from it; the metal colours come from physicallybased.info (CC0 1.0). The packaged
  app leaves out its texture maps (`pbr_properties/_assets`, about 87 MB); Form Studio reads values only.
- **py_gearworks** 0.0.24 (https://github.com/GarryBGoode/py_gearworks). Licence: Apache License 2.0. Involute gear
  profiles, meshing and contact ratio in `form/parts.py` and `form/craft/mechanisms.py`.
- **gumyr/cq_warehouse** (https://github.com/gumyr/cq_warehouse, commit `a57bb7a24762d367d66369f280a24c38a64e73dd`).
  Licence: Apache License 2.0. Read for comparison only: it is the CadQuery predecessor of bd_warehouse, and CadQuery
  cannot share an environment with build123d here. bd_warehouse covers its fasteners, threads, bearings and
  sprockets; its `Chain` (a chain wrapped over sprockets at any positions) has no build123d port, and Form Studio's
  two-sprocket `chain_drive` uses the standard chain-length formula instead. Nothing copied.

- **ezdxf** 1.4.5 (https://github.com/mozman/ezdxf). Licence: MIT. Installed with build123d (one of its
  dependencies). Used as a library by `form/sheet/dxf.py` to write flat patterns and cut profiles and to read DXF
  files for the cut-file check, and by `form/triage.py`. Nothing copied.

## Optional engines (modules), installed only when you ask

None of these is bundled. Settings › Modules (or `form install`) installs each one into an environment of its own
under the data folder (`form/modules/envs.py`), only from Form Studio's module mirror (see below) and only after
every file's size and SHA-256 match the lock. The top-level versions are the pins in `form/modules/envs.py`; the
whole resolved closure per platform is in `form/modules/lock.json`. Licences are from each package's published
metadata or the project's own licence file. The name each one has in the app is given in brackets.

- **CAD-Recode** (the Learned reconstruction module, `recon.learned`). Weights: https://huggingface.co/filapro/cad-recode at
  revision `1e070ab9a4ccd56a768444ffb01732230548be45`, by Danila Rukhovich, Elona Dupont, Dimitrios Mallis, Kseniya
  Cherenkova, Anis Kacem and Djamila Aouada (arXiv:2412.14042), licence Creative Commons Attribution-NonCommercial 4.0
  International (CC BY-NC 4.0), **non-commercial use only**; the install refuses to start until that licence is
  accepted. Form Studio's module mirror redistributes the weights unmodified, for non-commercial use, with that
  attribution, the licence text (`LICENCE-CAD-Recode-CC-BY-NC-4.0.txt`) and the model card
  (`ATTRIBUTION-CAD-Recode-1e070ab.md`); the app does not bundle them. Its code (https://github.com/filaPro/cad-recode)
  is CC BY-NC 4.0 too (`LICENSE.md`) and is not shipped. The model is built on Qwen2-1.5B
  (https://huggingface.co/Qwen/Qwen2-1.5B at revision `8a16abf2848eda07cc5253dec660bf1ce007ad7a`, Apache License 2.0),
  whose tokenizer files the mirror carries unmodified beside the weights, with Qwen's `LICENSE`. Libraries in its environment: PyTorch 2.11.0 (BSD-3-Clause; the CPU-only build on Linux), transformers 4.57.6, safetensors
  0.8.0, tokenizers 0.22.2 and huggingface-hub 0.36.2 (Apache License 2.0), NumPy 2.5.5 (BSD-3-Clause, with parts
  under 0BSD, MIT, Zlib and CC0-1.0).
- **CADFit** (the Mesh-to-CAD module, `recon.cadfit`): its code is in this repository (see ghadinehme/CADFit above). Libraries in its
  environment: build123d 0.13.0 (Apache License 2.0), NumPy 2.5.4, SciPy 1.18.1 and scikit-learn 1.9.1
  (BSD-3-Clause), trimesh 5.2.1 (MIT), manifold3d 3.5.5 (Apache License 2.0).
- **usd-core** (Pixar's OpenUSD, optional extra `usd`, used by `form/usdz.py` for USDZ export when installed; https://openusd.org).
  Licence: Tomorrow Open Source Technology License 1.0 (TOST-1.0, a modified Apache License 2.0). Not bundled; installed from PyPI.
- **LibreDWG** `dxf2dwg` (https://www.gnu.org/software/libredwg/; GPL-3.0-or-later). Not bundled, linked or vendored: when the
  person has installed it, `form/dwg.py` runs it as a separate program to convert a drawing's DXF to DWG.
- **CoACD** 1.0.14 (the Collision module, `game.coacd`; https://github.com/SarahWeiii/CoACD). Licence: MIT. With NumPy 2.5.4.
- **Strength studies (FEA)** (the Strength module, `fea`, `form/fea/`). Libraries in its environment, each used as the unmodified wheel
  from PyPI and loaded only by that environment's own Python, never linked into Form Studio:
  **Netgen** (netgen-mesher 6.2.2608, https://github.com/NGSolve/netgen), the tetrahedral mesher, GNU Lesser General
  Public License 2.1 (`LGPL-2.1-only` in its metadata); **netgen-occt** 7.8.1, the Open CASCADE Technology build Netgen
  reads STEP with, GNU LGPL 2.1 with the Open CASCADE exception (https://dev.opencascade.org/resources/licensing);
  **scikit-fem** 12.0.2 (https://github.com/kinnala/scikit-fem), the quadratic tetrahedron's shape functions,
  BSD-3-Clause; **SciPy** 1.18.1, sparse matrices, SuperLU and ARPACK, BSD-3-Clause (its wheel bundles OpenBLAS,
  BSD-3-Clause, and the GCC runtime libraries under GPL-3.0-or-later with the GCC Runtime Library Exception);
  **PyAMG** 5.4.1 (https://github.com/pyamg/pyamg), algebraic multigrid, MIT; **NumPy** 2.5.5, BSD-3-Clause.
  Because the LGPL libraries are separate, replaceable files in an environment the person can change, Form Studio's
  own code keeps its own licence (AGPL-3.0-or-later). Gmsh (GPL-2.0-or-later) and CalculiX (GPL-2.0-or-later) were considered and are not used,
  shipped or downloaded.
- **MuJoCo** 4.0.1 (the Robot simulation module, `robot.mujoco`; https://github.com/google-deepmind/mujoco).
  Licence: Apache License 2.0. With **yourdfpy** 0.0.60 (https://github.com/clemense/yourdfpy, MIT), its dependencies
  trimesh (MIT) and lxml (BSD-3-Clause), and NumPy 2.5.5. Licences read from the installed packages' metadata.
- **uv** 0.13.7 (https://github.com/astral-sh/uv), downloaded from Form Studio's module mirror and checked against a
  pinned SHA-256 before use, makes these environments offline. Licence: MIT OR Apache-2.0. The Python 3.12 they run
  on is CPython (Python Software Foundation License) as built by python-build-standalone
  (https://github.com/astral-sh/python-build-standalone, MPL-2.0 for its build scripts), with the licences of the
  libraries it is built with; the mirror carries that build and its licence files.
- Every other package in these environments (the dependencies of the pins above) is listed by name, version and
  SHA-256 in `form/modules/lock.json`, and its licence files travel with it on the mirror as
  `LICENCE-<name>-<version>.txt`.

## The module mirror

Form Studio installs modules only from its own mirror: the release assets of one tag on
https://github.com/kaizensx/form-studio-modules, one per lock (`form/modules/lock.json`). The mirror redistributes
the files unmodified, as published on PyPI, by the uv project, by python-build-standalone and by each program's and
data module's own project (below), and keeps beside them:

- the licence files of every package, uv and Python build it carries (`LICENCE-<name>-<version>.txt`), taken from
  the files themselves;
- for every component under the GPL, LGPL or AGPL, and every LGPL library a wheel bundles, the source of the same
  version (each one is listed in the lock as a `source` file):
  - Netgen 6.2.2608 (LGPL-2.1): `SOURCE-netgen-mesher-6.2.2608.tar.gz`, the upstream tag `v6.2.2608`.
  - Open CASCADE Technology 7.8.1 in netgen-occt (LGPL-2.1 with the Open CASCADE exception):
    `SOURCE-netgen-occt-7.8.1.tar.gz`, the upstream tag `V7_8_1`.
  - Open CASCADE Technology 8.0.1 in cadquery-ocp-novtk 8.0.1.1.0 (the Mesh-to-CAD module). Its build recipe is
    CadQuery/ocp-build-system at tag `v8.0.1.1.0`: `.github/workflows/build-ocp.yml` sets OCCT 8.0.1, and
    `.github/actions/build-occt-sdk` checks out OCCT's tag `V8_0_1` and applies one patch. The mirror carries
    `SOURCE-occt-8.0.1.tar.gz` (the tag), `SOURCE-occt-8.0.1-switch-vtk-freetype-cmake-order.patch` (the patch) and
    `SOURCE-ocp-build-system-8.0.1.1.0.tar.gz` (the recipe).
  - LibRaw in the same wheel (LGPL-2.1 or CDDL-1.0): 0.22.2 in the macOS and Windows wheels
    (`SOURCE-libraw-0.22.2.tar.gz`); 0.19.5 as built by AlmaLinux 8 in the Linux wheel (`SOURCE-libraw-0.19.5.tar.gz`
    and AlmaLinux 8.10's source package with its patches, `SOURCE-libraw-0.19.5-6.el8_10.src.rpm`; the wheel does not
    record the distro release, and this is the newest at its build date). The other libraries it bundles are used
    under non-copyleft licences: FreeImage under the FreeImage Public License 1.0 and FreeType under the FreeType
    Licence (each is offered under these or the GPL), and the image, compression and runtime libraries under their
    own permissive licences, listed in its `LICENCE-` file.
  - GEOS 3.14.1 in shapely 2.2.0 (LGPL-2.1-or-later): `SOURCE-geos-3.14.1.tar.gz`, the upstream tag `3.14.1`.
  - libquadmath (part of GCC, LGPL-2.1-or-later) in numpy's Linux wheels and SciPy's Linux and macOS wheels, with the
    GCC runtime (GPL-3.0-or-later with the GCC Runtime Library Exception, which asks no source). Linux: the
    manylinux_2_28 system library from GCC 8.5.0 (its newest symbol version is `GFORTRAN_8`), with AlmaLinux 8.10's
    gcc source package, `SOURCE-gcc-8.5.0-31.el8_10.alma.1.src.rpm` (the newest; the wheels do not record the distro
    release). macOS: SciPy 1.18.1's `tools/wheels/gfortran_macos.sh` installs GCC 15.2.0 from isuruf/gcc on Intel
    (`SOURCE-gcc-15.2.0-isuruf.tar.gz`, tag `gcc-15.2.0`) and fxcoudert's GCC 12.1, built from iains/gcc-12-branch, on
    Apple silicon (`SOURCE-gcc-12.1-darwin-r0.tar.gz`, that branch's 12.1 tag).

On Linux, PyTorch is the CPU-only build from PyTorch's own index (https://download.pytorch.org/whl/cpu,
`torch-2.11.0+cpu`, BSD-3-Clause), so the mirror carries none of NVIDIA's CUDA wheels.

Where a package's metadata states no licence, the licence is read from the package itself and recorded with where it
was read (in the lock and its `LICENCE-` file): colorama 0.4.6 (BSD-3-Clause, its classifier and `LICENSE.txt`),
ptyprocess 0.7.0 (ISC, its classifier and `LICENSE`), ocpsvg 0.7.0 (Apache-2.0, its licence file), vhacdx 0.1.1
(MIT, its licence file) and embreex 4.4.0.post1 (BSD-2-Clause, the licence text in its metadata). None was found that
forbids redistribution, so every package stays on the mirror.

The data modules are on the mirror too, each unmodified, pinned by size and SHA-256, with its licence and its
attribution beside it:

- The Example library: CADEvolve-G's `parametric_generators.json` from the dataset kulibinai/cadevolve at revision
  `7543a3c1103b72c71f40ec71d6cacd1a50a77a16` (Apache License 2.0; see kulibinai/CADEvolve above), as
  `cadevolve-G-parametric_generators-7543a3c.json`, with `LICENCE-CADEvolve-7543a3c.txt` (form/exemplars/LICENSE-CADEvolve)
  and the dataset card as `ATTRIBUTION-CADEvolve-7543a3c.md`. Only that one file is carried: it was taken from the
  dataset's tar after checking the tar's SHA-256, and nothing from its ABC-* or ShapeNet-* folders is mirrored.
- CAD-Recode's weights and Qwen2-1.5B's tokenizer files (see the Learned reconstruction module above). The weights
  file (3.09 GB) is carried as two parts, each with its own SHA-256; Form Studio joins them and checks the whole file.

## Programs Form Studio installs from its mirror

Each program below is the project's own official release file of the version Form Studio's adapters were run with
(`scripts/modules/tools.json` says where each was tested), redistributed unmodified on the module mirror with its
licence text and, for every copyleft program, the source archive of the same version (`SOURCE-<name>-<version>.*`,
the project's own release or tag archive). GitHub's archive of a tag or commit leaves git submodules out, so for a
program whose source has them the mirror also carries a complete archive, `SOURCE-<name>-<version>-complete.tar.gz`,
with every submodule at the commit it pins (`scripts/modules/complete_source.py`). Settings › Modules installs a program into Form Studio's own folder
(`<data folder>/.modules/apps/<id>/<version>`), never into /Applications, Program Files or a system folder, and
leaves a copy you installed yourself as it is; you can run that copy instead ("Use my own copy"). Form Studio runs
each one as a separate program through its command line; none of their code is in Form Studio.

- **Slicers** (the Slicing modules), each GNU AGPL-3.0: Bambu Studio 02.09.02.62 (https://github.com/bambulab/BambuStudio),
  OrcaSlicer 2.5.3 (https://github.com/OrcaSlicer/OrcaSlicer), PrusaSlicer 2.9.7 (https://github.com/prusa3d/PrusaSlicer),
  SuperSlicer 2.5.59.13 (https://github.com/supermerill/SuperSlicer), QIDISlicer 1.2.5 (https://github.com/QIDITECH/QIDISlicer),
  ElegooSlicer 1.5.3.5 (https://github.com/elegooofficial/ElegooSlicer) and Snapmaker Orca 2.4.1
  (https://github.com/Snapmaker/OrcaSlicer). The source carried is each project's tag archive; SuperSlicer's has two
  submodules (ArcWelderLib and its profiles), so `modules-1.1.2` also carries
  `SOURCE-SuperSlicer-2.5.59.13-complete.tar.gz` with them in it. The libraries their
  builds bundle are fetched by each project's own dependency scripts from their upstreams and are not mirrored
  separately.
- **KiCad** 10.0.8 (the Board module; https://www.kicad.org, GPL-3.0-or-later): the macOS and Windows files kicad.org's
  download pages link to on KiCad's own release (https://github.com/KiCad/kicad-source-mirror/releases), with the tag's
  source. Only official KiCad releases are used: never a nightly or a third-party build. Linux has no file on that
  release (KiCad ships Linux as distribution packages and Flathub), so there Form Studio installs it as before. Its
  `kicad-cli` runs for board checks (DRC, ERC) and board fab files; its reports and files are kept as KiCad wrote them.
  Form Studio reads `.kicad_pcb` files with its own parser (`form/board/sexpr.py`); no KiCad code and no third-party
  KiCad parser is in Form Studio.
- **Freerouting** 2.6.0 (the Routing module; https://github.com/freerouting/freerouting, GPL-3.0): its release `.jar`
  and the tag's source. It runs on **Eclipse Temurin** 25.0.5.1+2 (https://adoptium.net, the JRE builds of
  https://github.com/adoptium/temurin25-binaries; OpenJDK, GPL-2.0 with the Classpath Exception), carried for each
  platform with Adoptium's JDK source archive of the same build. Freerouting reads a Specctra .dsn Form Studio writes,
  and Form Studio reads its .ses back.
- **Blender** 5.3.0 (https://www.blender.org, GPL-3.0-or-later; download.blender.org, with its source tarball). There is
  no Intel Mac build of Blender 5, so on an Intel Mac Form Studio installs it as before.
- **FreeCAD** 1.1.4 (https://www.freecad.org, LGPL-2.1-or-later; its GitHub release, with the release's source
  archive).
- **OpenSCAD** (https://openscad.org, GPL-2.0-or-later): the official development snapshot 2026.11.30 from
  files.openscad.org on macOS, Windows and Linux, all three built from git `edbc49b3` (what `openscad --info` reports).
  OpenSCAD tags no snapshot, so the source is GitHub's archive of that commit
  (`SOURCE-OpenSCAD-2026.11.30-edbc49b3.tar.gz`, with its SHA-256 in the lock), the commit each program reports being
  checked before a new snapshot moves the lock. That archive leaves out OpenSCAD's git submodules (manifold,
  Clipper2, OpenCSG, mimalloc, sanitizers-cmake), so `modules-1.1.2` also carries
  `SOURCE-OpenSCAD-2026.11.30-edbc49b3-complete.tar.gz` (SHA-256 `426755b6…98a7e`), the same commit with every
  submodule in it: that is the complete corresponding source. The `modules-1.1.1` set first carried an older commit's
  source under the 2026.11.30 name; the matching `SOURCE-OpenSCAD-2026.11.30-edbc49b3.tar.gz` has since been added to
  it, and `modules-1.1.2` carries both for every Form Studio version.
- **7-Zip** 26.06 (https://www.7-zip.org, GNU LGPL-2.1-or-later with BSD-3-Clause parts and the unRAR restriction;
  https://github.com/ip7z/7zip): on Windows only, to unpack FreeCAD's `.7z` and the files of KiCad's installer into
  Form Studio's folder (the installer itself is never run). With its source archive.

## Fonts

The typefaces in the app, on the website and in the README's drawings. Each licence text sits beside its font file.

- **Geist** and **Geist Mono** (https://github.com/vercel/geist-font). Copyright 2024 The Geist Project Authors.
  Licence: SIL Open Font License 1.1. Geist is the website's text face (`site/fonts/Geist.woff2`, licence in
  `site/fonts/Geist-LICENSE.txt`) and is subset into the README's drawings and set on the social card; Geist Mono is
  the face for numbers and small labels (`site/fonts/GeistMono.woff2`, `form/app/assets/fonts/GeistMono.ttf`, licence
  in `GeistMono-LICENSE.txt` beside each). The statistics service's private dashboard serves the same two files
  (`services/telemetry/dashboard/geist.woff2`, `geist-mono.woff2`, licences beside them).
- **Instrument Sans** (https://github.com/Instrument/instrument-sans). Copyright 2022 The Instrument Sans Project
  Authors. Licence: SIL Open Font License 1.1. The wordmark "Form Studio" is drawn from its outlines, and the app
  ships it (`form/app/assets/fonts/InstrumentSans.ttf`, licence in `InstrumentSans-LICENSE.txt` beside it).
- **Lucide** icons (https://lucide.dev), as a subset icon font (`site/fonts/lucide-form.woff2`,
  `form/app/assets/fonts/lucide.ttf`). Copyright Lucide Icons and Contributors; parts derived from Feather, copyright
  Cole Bemis. Licence: ISC, with the Feather-derived icons under MIT (`lucide-LICENSE.txt` beside each).
