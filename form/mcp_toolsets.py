"""Toolsets: which of Form Studio's MCP tools an agent is offered up front.

Every tool definition costs context on every request. An agent with its own tool search (Claude Code) gets every
tool, most of them deferred (form/mcp_server.py ALWAYS_LOAD). An agent without one (the API adapter, Codex, Gemini
CLI, Cursor, OpenCode, ...) would get all of them on every request: too many for some APIs' function limits and for
small local models. So the server can start with a core of the tools a design needs, and the agent loads a pack when
the work needs it: load_tools("strength"), load_tools("all").

FORM_TOOLSET chooses, per server process: "all" (the default for a server added by hand), "core", or "core,<pack>,..."
. Form Studio's chat sets it per agent (form/agents/base.py Adapter.toolset; [agents.<id>] toolset in studio.toml
overrides). A tool that is not listed can still be called by name; calling it loads its pack."""
from __future__ import annotations

import os

#: what every design needs, offered up front
CORE = ("form_overview", "triage", "design_brief", "design_guide", "create_design", "edit_design", "update_design",
        "render", "measure", "get_project", "get_job", "get_result", "ask_user", "suggest_replies", "design_examples",
        "plan_design", "critique", "add_feature", "get_design_source", "run_pipeline", "load_tools")

#: the packs, each with a one-line purpose and its tools
PACKS: dict[str, tuple[str, tuple[str, ...]]] = {
    "design": ("more design editing: parameters, recipes, sketches, features by hand, repairs, revisions, analysis",
               ("preview_change", "commit_change", "describe_recipe", "create_project", "design_rules", "intent_edit",
                "explain_design", "repair_feature", "build_candidates", "refine_design", "add_text", "remove_text",
                "get_sketch", "edit_sketch", "constrain_sketch", "repair_sketch", "redefine_feature", "remove_feature",
                "checkout_revision", "compare_revisions", "geometry_diff", "analyze", "analyze_selection",
                "mass_properties", "ask_measurement", "calculate", "list_annotations", "annotate")),
    "concepts": ("concepts, variants and searching the design space",
                 ("propose_concepts", "pick_concept", "dismiss_concepts", "list_concepts", "list_starters",
                  "design_table", "explore_alternatives", "optimize", "save_variant", "list_variants")),
    "mesh": ("meshes, scans, photos, documents and links to CAD",
             ("reconstruct", "compare_reconstructions", "import_reference", "analyze_reference", "analyze_assembly",
              "compare_to_reference", "reference_residual", "fit_params", "mesh_preflight", "mesh_quality",
              "scan_check", "generate_mesh", "mesh_generators", "photo_profile", "photos_to_cad",
              "replace_part_guide", "read_document", "fetch_link", "resolve_model_page")),
    "strength": ("strength (FEA), studies, lighter parts, topology, lattices, inverse design",
                 ("strength_study", "get_strength_study", "list_studies", "run_study", "get_study", "inverse_design",
                  "get_inverse_design", "topology_optimise", "get_topology", "apply_topology", "lattice_properties",
                  "lattice_fill", "make_lighter", "apply_lighter", "test_plan", "results_report")),
    "board": ("circuit boards and their enclosures (KiCad)",
              ("board_import", "board_check", "board_fab", "board_schematic", "board_place", "board_route")),
    "cam": ("manufacturing: CNC, sheet metal, cut services, cost",
            ("manufacturability", "apply_fix", "flat_pattern", "cut_file_check", "bend_order", "service_preflight",
             "service_specs", "cam_plan", "cam_post", "cam_simulate", "estimate_cost", "cost_compare", "cost_rates")),
    "drawing": ("engineering drawings, tolerances, PMI, parts lists and bought parts",
                ("drawing", "check_drawing", "compare_drawing", "drawing_views", "drawing_to_cad", "export_pmi",
                 "tolerance_stack", "get_tolerance_stack", "bom", "standard_part", "catalogue_parts")),
    "print": ("3D printing: printers, orientation, slicing, plates, print physics, physical results",
              ("set_print_setup", "slice_test_piece", "compare_printers", "suggest_orientation", "print_simulation",
               "plate_plan", "set_part_print", "pack_plate", "list_printers", "choose_printer", "open_in_slicer",
               "print_orient", "print_strength", "print_warp", "record_physical_result")),
    "game": ("game assets and Blender subdivision modelling", ("game_asset", "model_mesh")),
    "texture": ("textures, photo renders, turntables, animations, appearance",
                ("texture", "render_photo", "turntable", "animate", "share_card", "set_appearance")),
    "assembly": ("assemblies and mechanisms: placing parts, motion, linkages, sequence, robot files",
                 ("place_part", "motion_study", "linkage_synthesis", "assembly_sequence", "assembly_instructions",
                  "robot_files")),
    "makers": ("ready-made generators: name tags, lithophanes, Gridfinity, knobs, clips, hooks, stands, boxes, jars, "
               "gears",
               ("make_name_tag", "make_lithophane", "make_gridfinity", "make_knob", "make_cable_clip", "make_hook",
                "make_stand", "make_drawer_divider", "make_hinge_box", "make_threaded_jar", "make_spur_gears")),
    "export": ("files for other software, projects and recipes in and out",
               ("open_in", "freecad_macro", "freecad_partdesign", "inspect_fcstd", "fusion_script", "export_project",
                "import_project", "export_conversation", "export_recipe", "design_as_recipe", "recipe_library",
                "open_bench")),
    "project": ("projects, knowledge, releases, setup and backups",
                ("project_knowledge", "search_projects", "rename_project", "duplicate_project", "delete_project",
                 "backup", "brief_presets", "request_release", "verify_release", "setup_status", "install_software")),
}

#: other names an agent may use for a pack
ALIASES = {"fea": "strength", "reconstruct": "mesh", "scan": "mesh", "sheet": "cam", "cnc": "cam",
           "tolerances": "drawing", "organic": "texture", "motion": "assembly", "mechanisms": "assembly",
           "interop": "export", "printing": "print", "concept": "concepts", "edit": "design"}

#: the pack a triage or brief route names (form/triage.py routes, form/staged.py routes)
ROUTE_PACKS = {"parametric": "mesh", "surface_body": "mesh", "mesh_body": "mesh", "assembly": "mesh",
               "reference_only": "mesh", "cad_reference": "mesh", "drawing": "drawing", "profile": "mesh",
               "archive": "mesh", "photo_reference": "mesh", "sketch": "mesh", "document": "mesh", "link": "mesh",
               "concepts": "concepts", "mechanism": "assembly"}


def pack_of(tool: str) -> str | None:
    for p, (_why, tools) in PACKS.items():
        if tool in tools:
            return p
    return None


def resolve(name: str) -> str | None:
    n = (name or "").strip().lower()
    n = ALIASES.get(n, n)
    return n if n in PACKS or n in ("all", "core") else None


def from_env(value: str | None = None) -> set | None:
    """The tools a server offers up front: None for all of them."""
    v = (value if value is not None else os.environ.get("FORM_TOOLSET", "")).strip().lower()
    if not v or v == "all":
        return None
    names = {x.strip() for x in v.split(",") if x.strip()}
    if "all" in names:
        return None
    out = set(CORE)
    for n in names:
        p = resolve(n)
        if p and p in PACKS:
            out |= set(PACKS[p][1])
    return out


def for_agent(cfg: dict, adapter) -> str:
    """FORM_TOOLSET for an agent's run: [chat] <id>_toolset, else [chat] toolset, else the adapter's own ("core" for
    agents without tool search, "all" for Claude Code)."""
    c = (cfg or {}).get("chat", {})
    aid = getattr(adapter, "id", "") or ""
    v = c.get(f"{aid}_toolset") if aid else None
    return str(v or c.get("toolset") or getattr(adapter, "toolset", "core") or "core")


def packs_text() -> str:
    """One line per pack for load_tools' description: what it is for and the tools in it."""
    return "\n".join(f"{p}: {why} ({', '.join(tools)})" for p, (why, tools) in PACKS.items())
