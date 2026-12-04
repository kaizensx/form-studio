.pragma library
// The pages of Settings, in their order on the rail: one table for the sheet (SettingsSheet.qml), the command palette
// (a command per page, and the page a setting is on), Store.openSettings and every text that names a page.
// tests/test_settings_names.py reads it and checks that each "Settings › <page>" in Form Studio names one of these;
// tests/test_docs_promises.py that config_edit.TAB_NAMES names them the same way.
//   value: the page's id (Store.openSettings(value), config_edit's "tab")   text: its name on the rail
//   hint: what the page holds, for the palette                              print: shown only with 3D printing on
// Each thing has one home (docs/plans/2026-12-04-settings-redesign.md): every installable thing that is not an agent
// is on Modules, every agent and connected app on Agents.
var pages = [
    { value: "general", text: "General", icon: "sliders_horizontal", group: "Studio", hint: "What Form Studio is set up for, refinement, the project folder" },
    { value: "chat", text: "Agents", icon: "sparkles", group: "Studio", hint: "Chat, agent apps, API keys, local models, connected apps, limits" },
    { value: "software", text: "Modules", icon: "package", group: "Studio", hint: "Modules, mesh generators, apps on this computer and slicers: install, update, remove" },
    { value: "printer", text: "Printing", icon: "printer", group: "Making", hint: "Default printer, slicer, plates, bed size", print: true },
    { value: "costs", text: "Costs", icon: "coins", group: "Making", hint: "Rates for the cost models" },
    { value: "appearance", text: "Appearance", icon: "palette", group: "System", hint: "Dark, light or the system's; theme, motion, sound" },
    { value: "backups", text: "Backups", icon: "archive", group: "System", hint: "Schedule, destinations, restore, Recently deleted" },
    { value: "updates", text: "Updates & network", icon: "refresh_cw", group: "System", hint: "App and module updates, advisories, offline bundles, proxy" },
    { value: "privacy", text: "Privacy", icon: "shield_check", group: "System", hint: "Usage statistics, problem reports, the local log" },
    { value: "about", text: "About", icon: "info", group: "System", hint: "Version, this computer, the settings file, licences" }
]
var names = (function () { var m = {}; for (var i = 0; i < pages.length; i++) m[pages[i].value] = pages[i].text; return m })()
// page ids and names of earlier versions: links an older Form Studio, a skill or a script wrote still open the page
// that now holds what they meant (config_edit.TAB_ALIASES is the same table)
var aliases = { agents: "chat", engines: "software", modules: "software", apps: "software", advanced: "about",
                setup: "software", network: "updates" }
var oldNames = { "agents & models": "chat", "setup & updates": "updates", "other apps": "software", "advanced": "about",
                 "engines": "software", "software": "software" }
// the pages shown now: Printing only with 3D printing on
function shown(printOn) { return pages.filter(function (p) { return !p.print || printOn }) }
// a page id for an id, an older id or a page's name; "general" when it names nothing (or Printing while it is off)
function resolve(id, printOn) {
    var t = String(id || "general"), low = t.toLowerCase()
    t = aliases[t] || t
    if (!names[t]) {
        t = oldNames[low] || ""
        for (var i = 0; !t && i < pages.length; i++) if (pages[i].text.toLowerCase() === low) t = pages[i].value
    }
    if (!t || (t === "printer" && !printOn)) t = "general"
    return t
}
// the groups of each page, for the search and for links that name one ("Settings › Modules › Mesh generators")
var groups = [
    { tab: "general", anchor: "group:setup-for", text: "Set up for", words: "capabilities printing mesh render" },
    { tab: "general", anchor: "group:designing", text: "Designing", words: "refine refinement timing" },
    { tab: "general", anchor: "group:designs", text: "Your designs", words: "project folder open in cad viewer catalogue" },
    { tab: "chat", anchor: "group:chat", text: "Chat in Form Studio", words: "default agent model effort conversation" },
    { tab: "chat", anchor: "group:agents", text: "Agents", words: "agent apps cli claude codex gemini" },
    { tab: "chat", anchor: "group:apis", text: "Provider APIs", words: "api key anthropic openai openrouter" },
    { tab: "chat", anchor: "group:providers", text: "Your providers", words: "gateway server address custom" },
    { tab: "chat", anchor: "group:local", text: "Local models", words: "ollama lm studio llama local server" },
    { tab: "chat", anchor: "group:apps", text: "Connected apps", words: "mcp cursor claude desktop vs code windsurf antigravity use from your app" },
    { tab: "chat", anchor: "group:limits", text: "What agents may do", words: "web spending cap budget wait answers" },
    { tab: "software", anchor: "group:plan", text: "What you need", words: "setup plan set up everything install" },
    { tab: "software", anchor: "group:modules", text: "Modules", words: "engines install remove update" },
    { tab: "software", anchor: "group:generators", text: "Mesh generators", words: "trellis meshy tripo hunyuan text to 3d image" },
    { tab: "software", anchor: "group:apps", text: "Apps on this computer", words: "blender openscad freecad other apps path" },
    { tab: "software", anchor: "group:slicers", text: "Slicers", words: "slicing bambu orca prusa", print: true },
    { tab: "printer", anchor: "group:printer", text: "Default printer", words: "printer bed", print: true },
    { tab: "printer", anchor: "group:slicing", text: "Slicing and plates", words: "slicer plate margin", print: true },
    { tab: "printer", anchor: "group:fallbacks", text: "When no printer is chosen", words: "bed size printer name slice time limit", print: true },
    { tab: "costs", anchor: "group:rates", text: "Rates", words: "shop currency exchange cost" },
    { tab: "appearance", anchor: "group:appearance", text: "Appearance", words: "dark light system" },
    { tab: "appearance", anchor: "group:motion", text: "Motion", words: "reduce motion animation" },
    { tab: "backups", anchor: "group:last-backup", text: "Last backup", words: "back up now" },
    { tab: "backups", anchor: "group:schedule", text: "Schedule and folder", words: "backup folder how often keep" },
    { tab: "backups", anchor: "group:git", text: "Git repository", words: "git push remote branch" },
    { tab: "backups", anchor: "group:deleted", text: "Recently deleted", words: "trash put back undelete" },
    { tab: "updates", anchor: "group:updates", text: "Updates", words: "check for updates newer version restart roll back" },
    { tab: "updates", anchor: "group:module-updates", text: "Module updates", words: "modules newer versions compatibility" },
    { tab: "updates", anchor: "group:advisories", text: "Security advisories", words: "vulnerabilities osv" },
    { tab: "updates", anchor: "group:offline", text: "Offline", words: "bundle usb import" },
    { tab: "updates", anchor: "group:network", text: "Network", words: "proxy certificate ca company" },
    { tab: "privacy", anchor: "group:count", text: "Anonymous daily count", words: "telemetry" },
    { tab: "privacy", anchor: "group:stats", text: "Usage statistics and problem reports", words: "telemetry statistics share" },
    { tab: "privacy", anchor: "group:problems", text: "Recent problems", words: "crash error report" },
    { tab: "privacy", anchor: "group:tuning", text: "Community tuning", words: "tuning pack" },
    { tab: "privacy", anchor: "group:local-log", text: "On this computer", words: "local log metrics" },
    { tab: "about", anchor: "group:version", text: "Form Studio", words: "version qt python" },
    { tab: "about", anchor: "group:machine", text: "This computer", words: "machine memory gpu disk" },
    { tab: "about", anchor: "group:file", text: "The settings file", words: "studio.toml path" },
    { tab: "about", anchor: "group:sponsor", text: "Sponsor", words: "github sponsors donate" },
    { tab: "about", anchor: "group:licences", text: "Licences", words: "licence license notices open source" }
]
// things to do, found by what they are called: a result opens the page and lights the button
var actions = [
    { tab: "general", anchor: "act:open-folder", text: "Open the project folder", words: "finder explorer designs" },
    { tab: "general", anchor: "act:forget-timings", text: "Forget what timing taught it", words: "reset metrics time limits" },
    { tab: "general", anchor: "act:reset-refine", text: "Reset what refinement learned", words: "refine ledger" },
    { tab: "chat", anchor: "group:agents", text: "Sign in to an agent", words: "login account" },
    { tab: "chat", anchor: "group:agents", text: "Install an agent app", words: "claude code codex gemini cli" },
    { tab: "chat", anchor: "group:apis", text: "Add an API key", words: "key secret provider" },
    { tab: "chat", anchor: "act:add-provider", text: "Add a provider", words: "gateway custom address" },
    { tab: "chat", anchor: "act:mcp-command", text: "Copy the MCP command", words: "server command any app" },
    { tab: "software", anchor: "act:check-modules", text: "Check what is installed again", words: "rescan refresh look again" },
    { tab: "software", anchor: "act:health", text: "Run the health check", words: "doctor repair broken verify" },
    { tab: "software", anchor: "group:plan", text: "Set up everything I need", words: "install all setup" },
    { tab: "software", anchor: "group:modules", text: "Remove a module", words: "uninstall delete free space" },
    { tab: "software", anchor: "act:remove-all", text: "Remove everything Form Studio installed", words: "uninstall delete free space clean all" },
    { tab: "printer", anchor: "act:choose-printer", text: "Choose printer", words: "default printer filament process", print: true },
    { tab: "appearance", anchor: "group:appearance", text: "Dark or light", words: "theme night day appearance" },
    { tab: "backups", anchor: "act:backup-now", text: "Back up now", words: "backup" },
    { tab: "backups", anchor: "group:deleted", text: "Put back a deleted design", words: "restore undelete trash" },
    { tab: "updates", anchor: "act:check-updates", text: "Check for updates", words: "new version upgrade" },
    { tab: "updates", anchor: "act:network-test", text: "Test the network", words: "proxy connection" },
    { tab: "updates", anchor: "act:live", text: "Form Studio Live", words: "guidance remedies fixes signed" },
    { tab: "updates", anchor: "group:offline", text: "Import an offline bundle", words: "usb folder" },
    { tab: "privacy", anchor: "act:see-sent", text: "See what is sent", words: "statistics json" },
    { tab: "privacy", anchor: "act:delete-data", text: "Delete my data", words: "statistics erase" },
    { tab: "privacy", anchor: "act:report", text: "Report a problem", words: "bug issue github" },
    { tab: "privacy", anchor: "act:clear-log", text: "Clear the local log", words: "metrics forget" },
    { tab: "about", anchor: "act:copy-path", text: "Copy the settings file path", words: "studio.toml" },
    { tab: "about", anchor: "group:licences", text: "Licences", words: "notices open source" },
    { tab: "about", anchor: "group:sponsor", text: "Sponsor Form Studio", words: "github sponsors" }
]
