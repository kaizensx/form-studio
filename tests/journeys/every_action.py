"""Every action does something (owner-fix-1): every ribbon tool of every mode, every Bench row's button (Run, Start,
Open, a setup, an install), the strength setup on the part, every command of the palette and every item of the
viewport's context menu, driven in the window on three designs:

    a single part            a shelf bracket made for 3D printing
    a multi-part print       the double badge holder (two frames, a lid and four pins, a print layout)
    an assembly with joints  the chained arm (a base, an arm and a cup hinged in a chain, a pin)

For each control the journey records what the window looked like (the state a person sees: the sheet open, the tool
in hand, the mode, the toasts, a job on the activity bar, a draft, a setup open, what a row says in place, the camera,
what was handed to the desktop) and presses it. It must change something visible within a few seconds: a sheet
opens, a job starts, a result shows, a draft is made, a setup opens, or an explanation is shown. A control that
changes nothing fails the journey. Each control and its outcome is printed (ACTION lines); FORM_ACTION_OUT writes them
as JSON. Install buttons are checked by what they say (they would download a module) and are not pressed; controls
that leave the design (New, Home, another design) are pressed and the design opened again."""
import json
import os

from form.app.uitest import UIError
from _lib import open_project, printing_on, tool, toasts_gone, wait_job
from frame_fit import picture
from assembly_chain import SOURCE as CHAIN
from pick_independent import BADGE

DATA = "fresh"
OUT = []
FAIL = []

# the state a person sees, as one object; a control did something when this changes
SIG = r"""(function(){
var w=null;(function f(x){if(w||!x)return;if(x.objectName==='workspace'){w=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);
var v=Store.viewer, b=Store.bench, run=0, ent={}, cmp=null;
(function g(x){if(cmp||!x)return;if(x.objectName==='composer'&&x.text!==undefined){cmp=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)g(k[i])})(win.contentItem);
var sse=null;(function h(x){if(sse||!x)return;if(x.objectName==='strengthSetupError'){sse=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)h(k[i])})(win.contentItem);
if(b&&b.entries)b.entries.forEach(function(e){if(e.state==='running')run++;ent[e.id]=e.state});
return JSON.stringify({screen:Store.screen,pid:Store.pid,stage:Store.stage,sheet:Store.sheet?Store.sheet.kind+(Store.sheet.tab?':'+Store.sheet.tab:''):'',
bench:Store.benchOpen,overview:Store.overview,palette:Store.paletteOpen,tool:Ws.tool,want:Ws.want,mass:Store.massOn,dims:Store.dims,
section:Store.section?JSON.stringify(Store.section):'',map:Store.analysisMap,timeline:Store.timelineOpen,asm:Store.asmMode,layers:!!Store.layers,
sel:JSON.stringify(Store.benchSel),results:Results.on+':'+Results.id,setup:Store.strengthSetup?Store.strengthSetup.entry:'',setupSaid:sse?sse.text:'',toast:Store._toastId,toastText:Store.toasts.length?Store.toasts[Store.toasts.length-1].msg:'',
job:Store.job||'',running:run,states:JSON.stringify(ent),said:JSON.stringify(Store.benchSaid),focus:Store.focusView,talk:Store.talkOpen,
draft:Store.hasDraft,selecting:Store.selecting,measuring:Store.measuring,feature:Store.feature||'',hidden:Store.hidden.length,
companions:!!Store.companions,view:Store.viewName,cam:v?[Math.round(v.az),Math.round(v.el),Math.round(v.dist)].join(','):'',
seed:Store.startSeed,welcome:Store.welcome,firstRun:Store.firstRunOn,rail:Frame.railOpen,ctx:!!Store.ctxMenu,
compose:(Store.chatRecall||'').length+':'+(cmp?cmp.text.length:0),scrub:!!Store.scrub,slicing:Store.slicerOpenBusy,asked:(Store.chatItems||[]).filter(function(t){return t.t==='user'}).length,ribbon:w?w.ribbonOn:null,gizmo:Store.viewer?!!Store.viewer.gizmoOn:false,
acts:JSON.stringify((Store.activity||[]).filter(function(a){return !a.done}).map(function(a){return a.label}))})})()"""

# what stands between the Bench sheet and the window when its foot does not show (for the failure)
FOOT_STATE = r"""(function(){var wl=null,ws=null,bs=null;(function f(x){if(!x)return;if(x.objectName==='workLoader')wl=x;if(x.objectName==='workspace'&&!ws)ws=x;
if(x.objectName==='benchSheet')bs=x;var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);
return JSON.stringify({screen:Store.screen,pid:Store.pid,opening:Store.opening,workHeld:Store.workHeld,alive:Store.workspacesAlive,bench:Store.benchOpen,
data:!!Store.data,viewer:!!Store.viewer,loader:wl?{active:wl.active,status:wl.status,visible:wl.visible,item:!!wl.item,kids:wl.children.length}:null,
workspace:ws?{visible:ws.visible,opacity:ws.opacity,isItem:wl?ws===wl.item:null}:null,sheet:bs?{on:bs.on,visible:bs.visible,opacity:bs.opacity}:null})})()"""

# two points on the part, on two different faces, as fractions of the viewport (for a click). Two faces are different
# when they face different ways or belong to different parts: a print layout lays every part flat, so its tops all face
# up and the walls between are a few pixels wide; a grid of 15 x 15 looks found a wall on a Mac and none on Linux (the
# same plate framed a little differently), every run since 12-03. A finer grid (39 x 39) is looked through when the
# coarse one finds fewer than two.
SPOTS = """(function(){var v=Store.viewer,out=[],seen=[];
function look(n){for(var j=3;j<n-2&&out.length<2;j++)for(var i=3;i<n-2&&out.length<2;i++){
var x=v.width*i/n,y=v.height*j/n,h=v.hitAt(x,y);if(!h)continue;
var nm=h.normal,dup=false;
for(var k=0;k<seen.length;k++)if(seen[k].part===h.part&&Math.abs(seen[k].n[0]*nm[0]+seen[k].n[1]*nm[1]+seen[k].n[2]*nm[2])>0.9)dup=true;
if(!dup){seen.push({part:h.part,n:nm});out.push([i/n,j/n])}}}
look(20);if(out.length<2){out=[];seen=[];look(39)}return out})()"""

# what the viewport finds under the grid when two faces are not found: hits, parts and directions (for the failure)
SPOTS_SEEN = """(function(){var v=Store.viewer,hits=0,parts={},dirs={};for(var j=1;j<39;j++)for(var i=1;i<39;i++){
var h=v.hitAt(v.width*i/39,v.height*j/39);if(!h)continue;hits++;parts[h.part||'body']=1;
dirs[h.normal.map(function(c){return Math.round(c)}).join(',')]=1}
return hits+' hits, parts '+Object.keys(parts).join(' ')+', directions '+Object.keys(dirs).join(' ')+'; view '+Math.round(v.width)+'x'+Math.round(v.height)})()"""

WS = "(function(){var w=null;(function f(x){if(w||!x)return;if(x.objectName==='workspace'){w=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return w})()"


# what the strength setup says when Save did not save (strengthSetupError), "" when nothing
SIG_SAID = "(function(){var t=null;(function h(x){if(t||!x)return;if(x.objectName==='strengthSetupError'){t=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)h(k[i])})(win.contentItem);return t?t.text:''})()"


def sig(ui):
    return json.loads(ui.js(SIG)), len(getattr(ui.bridge, "outside", []) or [])


# what changes by itself while a journey waits (a study that was started earlier ends): never counted as an effect
NOISE = ("running", "states", "ctx")      # (ctx: the menu closing is the menu, not what its item did)


def diff(a, b):
    (sa, oa), (sb, ob) = a, b
    out = []
    # a row that starts running is its button's doing (the row shows it): a study that ends by itself is noise
    try:
        was, now = json.loads(sa.get("states") or "{}"), json.loads(sb.get("states") or "{}")
        out += [f"{i} started" for i, st in now.items() if st == "running" and was.get(i) != "running"]
    except ValueError:
        pass
    for k in sb:
        if k in NOISE or sa.get(k) == sb.get(k):
            continue
        if k in ("job", "slicing") and not sb.get(k):    # a job (or a slice for the slicer) that ended is not this press
            continue
        if k == "toast":
            out.append(f"toast “{sb.get('toastText', '')}”")
            continue
        if k == "toastText":
            continue
        if k == "acts":                  # the activity bar: work this press started and the engine has not answered yet
            try:                         # (work from an earlier press that ends meanwhile is not this press)
                was = json.loads(sa.get(k) or "[]")
                out += [f"activity “{label}”" for label in json.loads(sb.get(k) or "[]") if label not in was]
            except ValueError:
                pass
            continue
        out.append(f"{k}: {sa.get(k)!r} -> {sb.get(k)!r}")
    if ob > oa:
        out.append(f"handed to the desktop: {ui_outside_last[0]}")
    return out


ui_outside_last = [""]


def setup_state(ui) -> dict:
    """The strength setup's state, said when a study is not saved (what kept Save from working)."""
    try:
        setup = ui.item("strengthSetup")

        def plain(v):
            return v.toVariant() if hasattr(v, "toVariant") else v
        st = {k: plain(setup.property(k)) for k in ("ready", "saving", "needMaterial", "material", "needPoisson",
                                                       "poissonOk", "modulusOk", "needHeld", "needLoads", "said", "kind")}
        st["held_n"] = len(plain(setup.property("held")) or [])
        st["loads_n"] = len(plain(setup.property("loads")) or [])
        st["save_enabled"] = plain(ui.item("strengthSave").property("enabled"))
        return st
    except Exception as e:                       # noqa: BLE001 - a diagnosis never fails the journey itself
        return {"unread": f"{type(e).__name__}: {e}"[:200]}


def press(ui, where, what, do, timeout=5.0, expect=None):
    """Do one action and wait for something visible to change. Returns the changes (empty: it did nothing)."""
    before = sig(ui)
    try:
        do()
    except Exception as e:                       # noqa: BLE001 - a control that cannot be pressed is a failure, said
        rec(where, what, [], f"could not press: {e}")
        return []
    ch = []

    def changed():
        nonlocal ch
        now = sig(ui)
        o = getattr(ui.bridge, "outside", None) or []
        if o:
            ui_outside_last[0] = str(o[-1])[:80]
        ch = diff(before, now)
        return bool(ch)
    try:
        ui.wait_until(changed, timeout, f"{what} to do something")
    except Exception:                            # noqa: BLE001 - nothing changed: recorded as a failure below
        pass
    rec(where, what, ch, None if ch else "did nothing visible")
    return ch


def rec(where, what, ch, err):
    line = {"where": where, "control": what, "outcome": "; ".join(ch[:4]) if ch else "", "ok": err is None}
    if err:
        line["error"] = err
        FAIL.append(f"{where} · {what}: {err}")
    OUT.append(line)
    print("ACTION " + json.dumps(line), flush=True)
    if os.environ.get("FORM_ACTION_OUT"):
        with open(os.environ["FORM_ACTION_OUT"] + ".log", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(line) + "\n")


def calm(ui, pid):
    """Back to the design at rest: no sheet, no palette, Select in hand, the setup closed."""
    ui.run_js("Store.paletteOpen = false; Store.ctxMenu = null; Store.benchOpen = false; Store.overview = false; Store.openSheet(null); "
              "Store.strengthSetup = null; Store.endPick(); if (Store.layers) Store.showLayers(false); Store.welcome = false; "
              "if (Store.firstRunOn) Store.finishFirstRun('skipped')")
    if ui.store.get("screen") != "work" or ui.store.get("pid") != pid:
        open_project(ui, pid)
    ui.js(WS + ".setTool('select') || 1")
    ui.settle(250)


def ribbon_tools(ui):
    return ui.js("""(function(){var r=null;(function f(x){if(r||!x)return;if(x.objectName==='toolRibbon'){r=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);
        if(!r)return [];var out=[];r.plan.shown.forEach(function(g){g.forEach(function(t){out.push(t.id)})});r.plan.more.forEach(function(m){out.push(m.tool.id)});return out})()""") or []


def do_ribbon(ui, name, pid):
    ui.resize(1440, 900)
    for mode in ("shape", "prove", "release", "document"):
        calm(ui, pid)
        ui.run_js("Store.setStage(%r)" % mode)
        ui.settle(500)
        for tid in ribbon_tools(ui):
            calm(ui, pid)
            if ui.js("Store.mode") != mode:
                ui.run_js("Store.setStage(%r)" % mode)
                ui.settle(400)
            # a tool already in hand (Select at rest): another one first, so pressing it has something to do
            if ui.js(WS + ".toolState(%r).active" % tid) is True:
                ui.js(WS + ".setTool('measure') || 1")
                ui.settle(200)
            if tid == "frame":
                # Frame on a part already framed moves nothing: the camera is moved away first, as for the palette's
                # Frame (PREP). Whether it was framed already depended on what the tools pressed before it left
                # (chained arm, Document: framed, "did nothing visible" once the conversation stood beside the part)
                ui.wait_until(lambda: not ui.js("Store.viewer && Store.viewer.revealing"), 20, "the reveal to end")
                ui.run_js(PREP["frame"])
                _camera_still(ui)
            press(ui, f"{name} · ribbon {mode}", tid, lambda: tool(ui, tid))
            ui.key("Escape")
            ui.settle(150)


def do_bench(ui, name, pid):
    """Every entry of the Bench sheet: selected, then its foot's button pressed (Run, Start, a setup, Settings)."""
    calm(ui, pid)
    ui.run_js("Store.loadBench()")
    ui.wait_until(lambda: ui.js("!!Store.bench && Store.bench.project === Store.pid"), 20, "the Bench")
    ids = ui.js("Store.bench.entries.map(function(e){return e.id})")
    for eid in ids:
        calm(ui, pid)
        e = ui.js("Store.benchEntry(%r)" % eid)
        if e is None:
            continue
        nxt = e.get("next") or {"kind": "run"}
        if e["state"] == "running":
            rec(f"{name} · Bench", e["label"], ["still running from an earlier press"], None)
            continue
        ui.run_js("Store.benchOpen = true; Store.benchSheetSel = %r" % eid)
        try:
            ui.wait_until(lambda: ui.exists("benchFoot"), 5, "the sheet's foot")
        except UIError as err:
            raise UIError(f"{err}; the window: {ui.js(FOOT_STATE)}") from None
        ui.settle(250)
        where = f"{name} · Bench {e['state']}"
        if nxt["kind"] == "install":
            btn = ui.find(name="benchFootRun")
            ok = btn is not None and "Install the" in (btn.property("text") or "")
            rec(where, e["label"], [f"offers “{btn.property('text') if btn else ''}”: {nxt.get('why', '')[:80]}"] if ok else [],
                None if ok else "an install step with no button")
            continue
        if nxt["kind"] == "none":
            foot = ui.find(name="benchFoot")
            words = " ".join(ui.texts(foot)) if foot is not None else ""
            ok = bool(nxt.get("why")) and nxt["why"][:24] in words
            rec(where, e["label"], [f"explains: {nxt.get('why', '')[:90]}"] if ok else [], None if ok else "no button and no reason shown")
            continue
        btn = "benchFootStart" if nxt["kind"] == "start" else "benchFootRun"
        if not ui.exists(btn):
            rec(where, e["label"], [], f"no {btn} for next={nxt}")
            continue
        press(ui, where, e["label"] + " · " + (ui.item(btn).property("text") or ""), lambda: ui.click(btn), timeout=8)
        ui.settle(200)


def _spots(ui):
    """Two faces of the part on screen (SPOTS), looked for until found, as a person waits to see the part drawn."""
    try:
        return ui.wait_until(lambda: (lambda s: s if len(s) >= 2 else None)(ui.js(SPOTS) or []), 10,
                             "two faces of the part on screen")
    except UIError:
        return ui.js(SPOTS) or []


def _pane(ui):
    """The height of the stage's pane (the inspector the setup scrolls in), px."""
    return ui.js("(function(){var f=null;(function g(x){if(f||!x)return;if(x.objectName==='inspector'){f=x;return}var k=x.children||[];"
                 "for(var i=0;i<k.length;i++)g(k[i])})(win.contentItem);return f?Math.round(f.height):-1})()")


def _take_click(ui, name, what):
    """The setup takes the next click on the part (Store.facePick, Annotate in hand, the setup open in Check); said
    as a failure, with the state, when it does not, rather than a click that goes elsewhere."""
    state = "[!!Store.facePick, Store.selecting, Store.stage, Store.strengthSetup ? Store.strengthSetup.entry : '']"
    try:
        ui.wait_until(lambda: (lambda st: st[0] and st[1] and st[3])(ui.js(state) or [False] * 4), 8,
                      f"the setup to take a click for the {what} face")
        return True
    except UIError:
        # what the setup and the window had, and where the last presses went: a press that landed beside the button
        # reads differently from a pick that was ended by something else
        more = ui.js("(function(){var s=null;(function g(x){if(s||!x)return;if(x.objectName==='strengthSetup'){s=x;return}var k=x.children||[];"
                     "for(var i=0;i<k.length;i++)g(k[i])})(win.contentItem);return JSON.stringify({picking:s?s.picking:null,held:s?s.held.length:null,"
                     "loads:s?s.loads.length:null,tool:Ws.tool,selItems:Store.selItems.length})})()")
        FAIL.append(f"{name}: the setup does not take a click for the {what} face: facePick, selecting, stage, setup = {ui.js(state)}; "
                    f"{more}; pane {_pane(ui)} px; last presses {ui.log[-3:]}")
        return False


def do_strength_setup(ui, name, pid):
    """Strength, and Strength as printed, with no study defined: the row's button opens the setup on the part; a held
    face and a loaded face are picked on the part, a force set, and Save writes the study into the design."""
    for eid in ("print.strength", "strength"):
        calm(ui, pid)
        # the rows are this design's own once its Bench has come: the design opened before it (the badge holder, made
        # for printing) had a "Strength as printed" row, and a setup opened on it went away when this one's arrived
        ui.wait_until(lambda: ui.js("!!Store.bench && Store.bench.project === Store.pid"), 30, "this design's Bench")
        e = ui.js("Store.benchEntry(%r)" % eid)
        if not e or e["state"] == "n/a":
            continue
        nxt = e.get("next") or {}
        if nxt.get("kind") != "setup":
            rec(f"{name} · setup", e["label"], [f"next is {nxt.get('kind')}: a study is defined"], None)
            continue
        ui.run_js("Store.setStage('prove')")
        ui.settle(300)
        ui.run_js("Store.benchPick(Store.benchChapter(Store.benchEntry(%r)), Store.benchEntry(%r))" % (eid, eid))
        ui.wait_until(lambda: ui.exists("cardRun"), 8, "the row's card")
        ui.scroll_to(ui.item("cardRun"), 0.5)          # a long list keeps the opened card below the fold: it is scrolled to, as a hand does
        ui.settle(300)
        ch = press(ui, f"{name} · card", e["label"] + " · " + ui.item("cardRun").property("text"), lambda: ui.click("cardRun"))
        if not ch or not ui.exists("strengthSetup"):
            FAIL.append(f"{name}: the strength setup did not open for {eid}")
            continue
        # the part answers picks once it is drawn and settled in the view: a design opened again by calm() finishes
        # its reveal (framing the part) a moment later on a slow runner, and a point found before that is somewhere
        # else by the time it is clicked
        ui.wait_until(lambda: not ui.js("Store.viewer && Store.viewer.revealing"), 20, "the reveal to end")
        _camera_still(ui)
        pane = _pane(ui)
        # Esc ends a pick: the setup's button says so at once, and the next press starts the pick again (it said
        # "Click a face on the part…" with nothing waiting, and a press only put it back)
        ui.click("strengthPickHeld")
        ui.wait_until(lambda: ui.js("!!Store.facePick"), 5, "the pick to start")
        ui.key("Escape")
        ui.wait_until(lambda: not ui.js("!!Store.facePick"), 5, "Esc to end the pick")
        ui.settle(100)
        label = ui.item("strengthPickHeld").property("text")
        rec(f"{name} · setup", "Esc while a face is picked", [f"the button says “{label}”"] if label == "Pick a held face" else [],
            None if label == "Pick a held face" else f"the button still says “{label}” after Esc")
        press(ui, f"{name} · setup", "Pick a held face", lambda: ui.click("strengthPickHeld"))
        n0 = len(ui.find_all(name="strengthHeld"))
        spots = _spots(ui)
        if len(spots) < 2:
            FAIL.append(f"{name}: no two faces of the part found on screen ({ui.js(SPOTS_SEEN)})")
            continue
        if not _take_click(ui, name, "held"):
            continue
        # a pick for the setup leaves the pane as it was: the selection's panel took its room before, and the setup's
        # own buttons went under the pane's edge for as long as the pick lasted
        ui.settle(300)
        now = _pane(ui)
        rec(f"{name} · setup", "the pane while a face is picked", [f"{now} px (was {pane})"] if now >= pane - 2 else [],
            None if now >= pane - 2 else f"the pane went from {pane} to {now} px while the setup waits for a face")
        ui.click("viewport", spots[0][0], spots[0][1])
        ui.wait_until(lambda: len(ui.find_all(name="strengthHeld")) > n0, 10, "the held face to be listed")
        rec(f"{name} · setup", "click on the part (held)", ["a held face listed"], None)
        press(ui, f"{name} · setup", "Pick a loaded face", lambda: ui.click("strengthPickLoad"))
        # the held face's row makes the card taller and its pin is drawn on the part: the view is looked at again, as a
        # person looks where they click, and the click goes in only once the setup takes it (Windows 12-04: the click
        # went to the part instead, and the setup closed)
        _camera_still(ui)
        spots = _spots(ui) or spots
        if not _take_click(ui, name, "load"):
            continue
        ui.click("viewport", spots[-1][0], spots[-1][1])
        ui.wait_until(lambda: ui.exists("strengthLoad"), 10, "the load to be listed")
        rec(f"{name} · setup", "click on the part (load)", ["a load listed"], None)
        ui.fill("strengthForce", "250")
        ui.settle(150)
        # a design with no material of its own: the setup asks for one before Save (PETG, from the library)
        if ui.item("strengthSetup").property("needMaterial"):
            # the list is the materials library, which the setup asks for when it opens: a hand opens it once it is there
            ui.wait_until(lambda: ui.js("!!Store.materialCat"), 15, "the materials library")
            ui.click("strengthMaterial")
            ui.wait_until(lambda: ui.exists(text="PETG", exact=False), 4, "the materials")
            ui.click_text("PETG", exact=False)
            # what the material lacks is read from the library, which is here (waited for above)
            setup = ui.item("strengthSetup")
            ui.wait_until(lambda: setup.property("material") != "", 5, "the material to be set")
            # no source in the library gives PETG's Poisson's ratio: the setup asks for it, with where it is from
            if setup.property("needPoisson"):
                ui.fill("strengthPoissonValue", "0.38")
                ui.fill("strengthPoissonFrom", "journey test value")
                ui.settle(150)
        picture(ui, f"strength-setup-{eid}-{name.replace(' ', '-')}")         # the setup in its card, and the part
        # Save takes the study once the setup has all it needs (its faces, a material, what the material lacks): a hand
        # presses it when it is lit, and a Save that never lights is said with what the setup still lacks
        try:
            ui.wait_until(lambda: ui.item("strengthSave").property("enabled") is True, 10, "Save to take the study")
        except UIError:
            FAIL.append(f"{name}: Save never took the study for {eid}: {setup_state(ui)}")
            continue
        state = setup_state(ui)
        ch = press(ui, f"{name} · setup", "Save the study", lambda: ui.click("strengthSave"), timeout=10)
        # the save is done when the setup has closed (saved) or says why not: what the design holds is read then
        try:
            ui.wait_until(lambda: not ui.exists("strengthSetup") or ui.js(SIG_SAID), 20, "the save to end")
        except UIError:
            pass
        said = ui.js(SIG_SAID) or ""
        defs = ui.api("/projects/" + pid)["project"].get("strength") or {}
        ok = any((d.get("layers") is not None) == (eid == "print.strength") for d in defs.values())
        rec(f"{name} · setup", f"{eid} saved in the design", [f"{len(defs)} studies defined"] if ok else [],
            None if ok else f"not saved; the setup before Save: {state}; it says “{said}”; changes after: {ch}")
        ui.run_js("Store.loadBench()")
        ui.wait_until(lambda: (ui.js("Store.benchEntry(%r)" % eid) or {}).get("next", {}).get("kind") != "setup", 15, "the row to move on")
        e2 = ui.js("Store.benchEntry(%r)" % eid)
        rec(f"{name} · setup", f"{eid} after saving", [f"state {e2['state']}, next {e2.get('next', {}).get('kind')}: {e2.get('next', {}).get('label', '')}"], None)


# palette commands that leave the design or the app's first run; pressed once on the first design only
LEAVES = ("home", "new", "sketch", "replace", "blank", "block", "onboard", "tour")
SKIP = ("export.", "import", "importpart", "folder", "updates", "p.", "c.", "chat.", "agent.", "model.", "settings.use", "purpose",
        "prompt.", "concepts", "morph", "freecad")
PREP = {"view.": "Store.setView('front')", "frame": "Store.setView('front'); Store.viewer.dist *= 1.6", "resetview": "Store.setView('front')",
        "stage.shape": "Store.setStage('prove')", "stage.": "Store.setStage('shape')", "hand.tree": "Store.setStage('prove')"}


def palette_ids(ui):
    ui.run_js("Store.paletteOpen = true")
    ui.wait_until(lambda: ui.exists("palette"), 5, "the palette")
    ui.settle(200)
    ids = ui.js("(function(){var p=null;(function f(x){if(p||!x)return;if(x.objectName==='palette'){p=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);return p.all.map(function(c){return c.id})})()")
    ui.run_js("Store.paletteOpen = false")
    return ids


def run_cmd(ui, cid):
    ui.run_js("Store.paletteOpen = true")
    ui.wait_until(lambda: ui.exists("palette"), 5, "the palette")
    ui.js("(function(){var p=null;(function f(x){if(p||!x)return;if(x.objectName==='palette'){p=x;return}var k=x.children||[];for(var i=0;i<k.length;i++)f(k[i])})(win.contentItem);"
          "var c=p.all.filter(function(c){return c.id===%r})[0];Store.paletteOpen=false;if(c){Store.notePaletteRun(c.id);c.run()};return !!c})()" % cid)


def _camera_still(ui, limit=5):
    """Wait until the camera stands still (two looks 150 ms apart agree). On a runner drawing in software the glide
    to the view a command is prepared with was still on its way after a fixed settle, and the command's own change
    of view was then read as nothing (view.iso on Windows)."""
    seen = {"v": None}

    def still():
        was = seen["v"]
        seen["v"] = ui.js("Store.viewer ? [Math.round(Store.viewer.az * 10), Math.round(Store.viewer.el * 10), Math.round(Store.viewer.dist)] : null")
        ui.wait(150)
        return was is not None and was == seen["v"]
    try:
        ui.wait_until(still, limit, "the camera at rest")
    except Exception:                    # noqa: BLE001 - the press below says what it did
        pass


def do_palette(ui, name, pid, first):
    for cid in palette_ids(ui):
        if any(cid.startswith(s) if s.endswith(".") else cid == s for s in SKIP):
            continue
        if cid in LEAVES and not first:
            continue
        if cid.startswith("bench."):                     # an install step would download a module: said, not pressed
            e = ui.js("Store.benchEntry(%r)" % cid[6:]) or {}
            n = e.get("next") or {}
            if n.get("kind") == "install":
                rec(f"{name} · palette", cid, [f"offers “{n.get('label')}” (an install: not pressed)"], None)
                continue
        calm(ui, pid)
        for k, v in PREP.items():
            if cid.startswith(k):
                ui.run_js(v)
                ui.settle(500)
                break
        if cid in ("view.front",):
            ui.run_js("Store.setView('top')")
            ui.settle(500)
        if cid.startswith(("view.", "frame", "resetview")):
            # the view set up above has arrived, and stays: a design opened again by calm() (after a command that left
            # it) finishes its reveal by framing the part from iso, which on a slow runner came after the set-up view
            # and left the camera at iso for view.iso to press (Windows: "did nothing visible")
            want = "top" if cid == "view.front" else "front" if cid.startswith(("view.", "resetview")) else None
            ui.wait_until(lambda: not ui.js("Store.viewer && Store.viewer.revealing"), 20, "the reveal to end")
            for _ in range(3):
                _camera_still(ui)
                if want is None or ui.store.get("viewName") == want:
                    break
                ui.run_js("Store.setView(%r)" % want)
        press(ui, f"{name} · palette", cid, lambda: run_cmd(ui, cid), timeout=6)
        ui.key("Escape")


def do_context(ui, name, pid):
    feats = ui.js("Store.recipe.features.map(function(f){return f.id})")
    for f in (feats[0] if feats else "", ""):
        calm(ui, pid)
        ui.run_js("Store.setStage('shape')")
        ui.settle(300)
        ui.run_js("Store.ctxMenu = { feature: %r, x: 420, y: 320 }" % f)
        ui.settle(250)
        n = len([it for it in ui.find_all() if (it.objectName() or "").startswith("ctxItem-")])
        for i in range(n):
            calm(ui, pid)
            ui.run_js("Store.setView('front'); Store.viewer.dist *= 1.6; Store.ctxMenu = { feature: %r, x: 420, y: 320 }" % f)
            ui.wait_until(lambda: ui.exists("ctxItem-%d" % i), 4, "the menu")
            ui.settle(400)
            label = " ".join(ui.texts(ui.item("ctxItem-%d" % i)))
            press(ui, f"{name} · context menu{' on ' + f if f else ''}", label, lambda: ui.click("ctxItem-%d" % i))


def design(ui, name, pid, first=False):
    open_project(ui, pid)
    toasts_gone(ui)
    # FORM_ACTION_PARTS picks the places to drive (a developer's shortcut; the journey drives them all)
    parts = os.environ.get("FORM_ACTION_PARTS", "setup,ribbon,bench,context,palette").split(",")
    for part, fn in (("setup", do_strength_setup), ("ribbon", do_ribbon), ("bench", do_bench), ("context", do_context)):
        if part in parts:
            fn(ui, name, pid)
    if "palette" in parts:
        do_palette(ui, name, pid, first)


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    printing_on(ui)
    r = ui.api("/projects", {"name": "Shelf bracket", "recipe": "shelf_bracket", "brief": "", "values": None, "purpose": "print"})
    single = r["id"]
    wait_job(ui, single)
    badge = ui.studio.create_design("Double badge holder", BADGE, purpose="print")["id"]
    ui.api("/projects/" + badge + "/run", {"nodes": [], "force": False})
    wait_job(ui, badge)
    arm = ui.studio.create_design("Chained arm", CHAIN, purpose="model")["id"]
    ui.api("/projects/" + arm + "/run", {"nodes": [], "force": False})
    wait_job(ui, arm)
    only = os.environ.get("FORM_ACTION_ONLY", "")
    for name, pid, first in (("single part", single, True), ("badge holder", badge, False), ("chained arm", arm, False)):
        if only and only not in name:
            continue
        design(ui, name, pid, first)
    out = os.environ.get("FORM_ACTION_OUT")
    if out:
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(OUT, fh, indent=1)
    print(f"EVERY-ACTION: {len(OUT)} controls, {len(FAIL)} did nothing", flush=True)
    ui.check(not FAIL, "every control does something visible:\n  " + "\n  ".join(FAIL[:40]))
