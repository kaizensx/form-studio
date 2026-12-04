.pragma library
// The pages of Settings, in their order on the rail: one table for the sheet (SettingsSheet.qml), the command palette
// (a command per page, and the page a setting is on) and every text that names a page. tests/test_settings_names.py
// reads it and checks that each "Settings › <page>" in Form Studio names one of these.
//   value: the page's id (Store.openSettings(value), config_edit's "tab")   text: its name on the rail
//   hint: what the page holds, for the palette                              print: shown only with 3D printing on
var pages = [
    { value: "general", text: "General", icon: "sliders_horizontal", group: "Studio", hint: "What Form Studio is set up for, engines, refinement, the project folder" },
    { value: "chat", text: "Agents & models", icon: "sparkles", group: "Studio", hint: "Agent apps, API keys, local models, the spending cap" },
    { value: "software", text: "Modules", icon: "package", group: "Studio", hint: "Every module: install, update or remove" },
    { value: "printer", text: "Printing", icon: "printer", group: "Making", hint: "Default printer, slicer, bed", print: true },
    { value: "costs", text: "Costs", icon: "coins", group: "Making", hint: "Rates for the cost models" },
    { value: "apps", text: "Other apps", icon: "layout_grid", group: "Making", hint: "Blender, OpenSCAD, FreeCAD and Open in…" },
    { value: "appearance", text: "Appearance", icon: "palette", group: "System", hint: "Dark, light or the system's; Reduce motion" },
    { value: "backups", text: "Backups", icon: "archive", group: "System", hint: "Schedule, destinations, restore, Recently deleted" },
    { value: "updates", text: "Setup & Updates", icon: "refresh_cw", group: "System", hint: "This computer, the health check, app and module updates" },
    { value: "privacy", text: "Privacy", icon: "shield_check", group: "System", hint: "Usage statistics, the local log" },
    { value: "advanced", text: "Advanced", icon: "wrench", group: "System", hint: "Limits and fallbacks" },
    { value: "about", text: "About", icon: "info", group: "System", hint: "Version and licences" }
]
var names = (function () { var m = {}; for (var i = 0; i < pages.length; i++) m[pages[i].value] = pages[i].text; return m })()
// the pages shown now: Printing only with 3D printing on
function shown(printOn) { return pages.filter(function (p) { return !p.print || printOn }) }
