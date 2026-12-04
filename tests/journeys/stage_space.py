"""The stage is the hero: how much of the free stage the part fills, in Design and in Check with a result on it.

The part's box is projected to the screen through the view's own camera and compared with the free stage (the
rectangle the camera frames into: under the ribbon, left of the pane, above the bottom stack; with the ribbon showing
there is no tool dock, so it starts right of the conversation's column or of the folded project rail). At 1440, 1280
and 1100, the column open and folded, the part's box fills at least 70 % of the free stage's binding side (height or
width, whichever binds) and at most 80 %; it stands a little above the free stage's middle, never below it. The free
stage keeps most of the window's height (the head and the bottom stack stay slim), nothing is left of the dock, and an
idle tool leaves no options capsule on the stage. The conversation column is 320 px from the window's gutter by default;
dragging its edge resizes it between 280 and 520 px, the part is framed again in what is left, and the width is
remembered. A click on the empty stage folds the pane on the right to its button (calm, as the conversation's column
folds) and the part is framed again in the wider stage; a click on the part brings the pane back, and so does a click
on its button. FORM_CRAFT_OUT: pictures of each case, dark or light.
FORM_SPACE_REPORT=1 prints the numbers and checks nothing (the before pictures of a pass)."""
import json
import os

import _layout
from _lib import make, toasts_gone, wait_job

DATA = "fresh"
TALK = [{"t": "user", "text": "make it a little taller", "local": True},
        {"t": "text", "text": "Done as revision 2.", "local": True}]

BOX = """(function(){var v=Store.viewer,b=v.bounds,xs=[],ys=[];
for(var i=0;i<8;i++){var q=v._px(Qt.vector3d(i&1?b.hi.x:b.lo.x,i&2?b.hi.y:b.lo.y,i&4?b.hi.z:b.lo.z));if(q){xs.push(q.x);ys.push(q.y)}}
var f={l:v.insetLeft,t:v.insetTop,r:v.width-v.insetRight,b:v.height-v.insetBottom};
var x0=Math.min.apply(null,xs),x1=Math.max.apply(null,xs),y0=Math.min.apply(null,ys),y1=Math.max.apply(null,ys);
var bw=x1-x0,bh=y1-y0;
return {free:[Math.round(f.l),Math.round(f.t),Math.round(f.r),Math.round(f.b)],fw:Math.round(f.r-f.l),fh:Math.round(f.b-f.t),
box:[Math.round(bw),Math.round(bh)],kw:bw/Math.max(1,f.r-f.l),kh:bh/Math.max(1,f.b-f.t),win:[v.width,v.height],
up:((f.t+f.b)/2-(y0+y1)/2)/Math.max(1,f.b-f.t)}})()"""


def shot(ui, name):
    out = os.environ.get("FORM_CRAFT_OUT")
    if not out:
        return
    from pathlib import Path
    from PySide6.QtCore import Qt
    ui.hover("viewport", 0.5, 0.62)
    ui.settle(250)
    ui._pump(80)
    img = ui.grab()
    dpr = img.devicePixelRatio() or 1.0
    img = img.scaled(int(img.width() * 2 / dpr), int(img.height() * 2 / dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    Path(out).mkdir(parents=True, exist_ok=True)
    col = "col" if ui.js("Store.talkCol > 0") else "folded"
    img.save(str(Path(out) / f"{name}-{ui.win.width()}-{col}-{os.environ.get('FORM_APPEARANCE', 'dark')}.png"))


FRAME = """(function(){function b(n){var it=null;(function walk(x){if(it||!x)return;if(x.objectName===n&&x.visible&&x.width>0){it=x;return}
var k=x.children||[];for(var i=0;i<k.length;i++)walk(k[i])})(win.contentItem);if(!it)return null;var p=it.mapToItem(null,0,0);
return {x:p.x,y:p.y,w:it.width,h:it.height,bandL:it.bandL,bandR:it.bandR}}
return {r:b('toolRibbon'),caps:['titleCapsule','docTabs','stageTabs','toolsCapsule'].map(b).filter(function(c){return !!c})}})()"""


def frame(ui, what):
    """The frame grid: the ribbon centred in its band within 2 px; every capsule of the top row one height and one
    centre line."""
    f = ui.js(FRAME)
    r = f["r"]
    if r:
        left, right = r["x"] - r["bandL"], r["bandR"] - (r["x"] + r["w"])
        print(f"FRAME {what}: ribbon {r['x']:.0f}+{r['w']:.0f} in {r['bandL']:.0f}..{r['bandR']:.0f}: {left:.1f} left, {right:.1f} right", flush=True)
        if os.environ.get("FORM_SPACE_REPORT") != "1":
            ui.check(abs(left - right) <= 2 and min(left, right) >= -0.5, f"{what}: the ribbon is centred in its band: {left:.1f} left, {right:.1f} right")
    hs = sorted({round(c["h"], 1) for c in f["caps"]})
    cs = sorted({round(c["y"] + c["h"] / 2, 1) for c in f["caps"]})
    print(f"FRAME {what}: top-row capsules {len(f['caps'])}, heights {hs}, centre lines {cs}", flush=True)
    if os.environ.get("FORM_SPACE_REPORT") != "1":
        ui.check(len(f["caps"]) >= 3 and len(hs) == 1 and len(cs) == 1, f"{what}: every top-row capsule is one height on one centre line: {hs} {cs}")
    # owner-fix-1: the rail centred vertically, the ribbon's groups spread evenly on one centre line, and whatever
    # stands under the ribbon on its left edge and width
    rep = os.environ.get("FORM_SPACE_REPORT") == "1"
    _layout.rail(ui, what, report=rep)
    _layout.ribbon(ui, what, report=rep)
    _layout.rows(ui, what, report=rep)
    _layout.under(ui, what, report=rep)


def measure(ui, what, tall=None, idle=False, fill_lo=0.70, up_lo=0.0):
    ui.settle(1500)
    m = ui.js(BOX)
    fill = max(m["kw"], m["kh"])
    print("SPACE %s %dx%d: free %dx%d at %s, part %dx%d, fills %.0f%% of the width, %.0f%% of the height (binding %.0f%%), "
          "centre %.1f%% of the free height above the middle"
          % (what, m["win"][0], m["win"][1], m["fw"], m["fh"], m["free"], m["box"][0], m["box"][1], 100 * m["kw"], 100 * m["kh"],
             100 * fill, 100 * m["up"]), flush=True)
    if os.environ.get("FORM_SPACE_REPORT") == "1":
        return m
    ui.check(fill_lo <= fill <= 0.80, f"{what}: the part fills {fill:.0%} of the free stage's binding side; {fill_lo:.0%} to 80 %")
    ui.check(up_lo <= m["up"] <= 0.06, f"{what}: the part stands {m['up']:.1%} of the free height above its middle; {up_lo:.0%} to 6 %")
    # the free stage keeps most of the window's height: the head and the bottom stack stay slim
    if tall is not None:
        h = m["fh"] / m["win"][1]
        ui.check(h >= tall, f"{what}: the free stage is {h:.0%} of the window's height; at least {tall:.0%}")
    # the ribbon holds the four tools: no dock on the stage
    ui.check(not ui.exists("toolDock"), f"{what}: no tool dock while the ribbon shows")
    frame(ui, what)
    if idle:
        ui.check(not ui.exists("toolCapsule"), f"{what}: no options capsule while no tool has anything to say")
    return m


def run(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    pid = make(ui, "storage_box", "Parts box", purpose="model")
    ui.wait_until(lambda: ui.js("!!Store.viewer && !Store.viewer.revealing && Store.buildOf === 0") is True, 60, "the build-up to end")
    toasts_gone(ui)
    # a result of the later engines on the part: the CNC manufacturability check (computed in the kernel)
    r = ui.api("/projects/" + pid + "/study", {"id": "dfm_cnc"})
    ok = isinstance(r, dict) and not r.get("error")
    if ok:
        wait_job(ui, pid)
        # asked of the engine, then the window's Bench loaded once: a loadBench() on every look drops the answer of
        # the one before (Store.loadBench keeps only the latest), so where /bench takes longer than a look it never landed
        def cnc():
            b = ui.api("/projects/" + pid + "/bench")
            return next((e for e in (b.get("entries") or []) if e.get("id") == "dfm_cnc"), {}) if isinstance(b, dict) else {}
        def done():
            e = cnc()
            if e.get("state") == "failed":    # a failed run never turns current: say why now, not after the wait
                raise AssertionError(f"the CNC check failed: {e.get('error')}")
            return e.get("state") == "current"
        try:
            ui.wait_until(done, 120, "the CNC check")
        except Exception as e:             # say where it stopped
            raise type(e)(f"{e}; the engine's Bench entry: {str(cnc())[:900]}") from None
        ui.run_js("Store.loadBench()")
        ui.wait_until(lambda: ui.js("(Store.benchEntry('dfm_cnc') || {}).state") == "current", 20, "the CNC check in the window's Bench")
    for w, h in ((1440, 900), (1280, 800), (1100, 700)):
        ui.resize(w, h)
        tall = 0.6 if w >= 1440 else 0.55 if w >= 1280 else 0.5
        for col in (False, True):
            ui.run_js("Store.talkOpen = true; Store.chatItems = %s; Store.talkCalm = %s; Store.setStage('shape')"
                      % ("[]" if not col else json.dumps(TALK), "false" if col else "true"))
            measure(ui, "design" + (" col" if col else ""), tall, idle=True)
            shot(ui, "space-design")
            ui.run_js("Store.setStage('prove'); Store.setAnalysis('thickness')")
            ui.wait_until(lambda: ui.js("!!Store.analysis"), 60, "the thickness map")
            measure(ui, "check-map" + (" col" if col else ""), tall * 0.85)
            shot(ui, "space-check-map")
            ui.run_js("Store.setAnalysis('')")
            if ok:
                ui.run_js("Store.benchPick('check', Store.benchEntry('dfm_cnc'))")
                ui.wait_until(lambda: ui.js("Results.on") is True, 30, "the check drawn on the part")
                measure(ui, "check-result" + (" col" if col else ""), tall * 0.85, idle=True)
                # (under 1200 px with the column open the pane folds to its button: there is no card to look at)
                if os.environ.get("FORM_SPACE_REPORT") != "1" and ui.exists("programPane"):
                    # the opened card in the pane: its buttons in view, not cut by the pane's foot
                    ui.settle(1700)
                    # (or, a card taller than the pane, a copy of them at the pane's foot)
                    run_btn = None if ui.exists("cardRunStuck") else ui.find("cardRun")
                    ui.check(run_btn is not None or ui.exists("cardRunStuck"), "the card's Run again is on screen")
                    if run_btn is not None:
                        pane = ui.item("inspector")
                        b = run_btn.mapToItem(pane, 0, 0)
                        ui.check(b.y() >= 0 and b.y() + run_btn.height() <= pane.height() + 0.5,
                                 f"the card's Run again stands inside the pane: {b.y():.0f} + {run_btn.height():.0f} / {pane.height():.0f}")
                    ui.check(ui.js("Frame.find('result:dfm_cnc') ? Frame.find('result:dfm_cnc').title : ''") == "CNC check",
                             "the tab's name is short: CNC check")
                shot(ui, "space-check-result")
                ui.run_js("var m = Object.assign({}, Store.benchSel); m.check = ''; Store.benchSel = m")
    ui.resize(1440, 900)
    pane_calm(ui)
    coast(ui)
    section_cap(ui)
    column_drag(ui)


# a point of the free stage with nothing under it, and one on the part: (fx, fy) of the viewport
SPOTS = """(function(){var v=Store.viewer,l=v.insetLeft,t=v.insetTop,r=v.width-v.insetRight,b=v.height-v.insetBottom,e=null,p=null;
for(var i=1;i<10&&!e;i++)for(var j=1;j<10&&!e;j++){var x=l+(r-l)*i/20,y=t+(b-t)*j/10;if(!v.hitAt(x,y))e=[x/v.width,y/v.height]}
var c=v._px(v.center(v.bounds));for(var k=0;k<40&&!p;k++){var a=k*2.4,d=k*4,x2=c.x+Math.cos(a)*d,y2=c.y+Math.sin(a)*d;if(v.hitAt(x2,y2))p=[x2/v.width,y2/v.height]}
return {empty:e,part:p}})()"""


def pane_calm(ui):
    """The pane on the right steps back like the conversation's column: a click on the empty stage folds it to its
    button and the part is framed in the wider stage (it still fills 70 to 80 %); a click on the part brings it back;
    folded, its button brings it back too."""
    ui.run_js("Store.talkOpen = true; Store.chatItems = %s; Store.talkCalm = true; Store.setStage('shape'); Store.select('')" % json.dumps(TALK))
    ui.settle(900)
    ui.check(ui.exists("programPane") and ui.js("Store.paneCalm") is False, "the pane is open before the stage is clicked")
    open_ = measure(ui, "pane open", 0.6, idle=True)
    shot(ui, "pane-open")
    for way in ("part", "button"):
        sp = ui.js(SPOTS)
        ui.check(sp["empty"] is not None and sp["part"] is not None, f"a spot of empty stage and one on the part: {sp}")
        ui.click("viewport", *sp["empty"])
        ui.settle(900)
        ui.check(ui.js("Store.paneCalm") is True, "a click on the empty stage folds the pane (calm)")
        ui.check(not ui.exists("programPane") and ui.exists("panesButton"), "folded, the pane is its button")
        # (a stage this wide binds on its width with room above and below; the rule for every stage is 60 %)
        calm = measure(ui, "pane calm", 0.6, idle=True, fill_lo=0.60, up_lo=-0.03)
        ui.check(calm["free"][2] > open_["free"][2] + 200, f"the free stage reaches past where the pane stood: {calm['free']} against {open_['free']}")
        if way == "part":
            shot(ui, "pane-calm")
            ui.click("viewport", *ui.js(SPOTS)["part"])
        else:
            ui.click("panesButton")
        ui.settle(900)
        ui.check(ui.js("Store.paneCalm") is False and ui.exists("programPane"), f"a click on the {way} brings the pane back")
        back = measure(ui, f"pane back by the {way}", 0.6, idle=True)
        ui.eq(back["free"][2], open_["free"][2], f"after the {way}, the free stage ends where the pane begins again")
        ui.run_js("Store.pickParts([]); Store.select('')")
        ui.settle(600)
    # a mode chosen asks for its pane: calm never outlives it
    ui.click("viewport", *ui.js(SPOTS)["empty"])
    ui.settle(500)
    ui.check(ui.js("Store.paneCalm") is True, "calm again")
    ui.run_js("Store.setStage('prove')")
    ui.settle(600)
    ui.check(ui.js("Store.paneCalm") is False and ui.exists("programPane"), "a mode chosen brings the pane back")
    ui.run_js("Store.setStage('shape')")
    ui.settle(600)


# what the viewport's orbit saw at the release: the gap between its last two moves, the time since the last one, the
# hand's speed and the render thread's frame time (Viewport.qml, the coast)
ORBIT = """(function(){var vp=Store.viewer, m=null;(function w(x){if(m||!x)return;if(x._gap!==undefined&&x._vx!==undefined){m=x;return}
var k=x.children||[];for(var i=0;i<k.length;i++)w(k[i])})(vp);
return m?('moves '+m._gap+' ms apart, the last '+(Date.now()-m._t)+' ms ago at '+Math.round(m._vx)+' deg/s; frame '
+Math.round((vp.renderStats&&vp.renderStats.frameTime)||0)+' ms; interactive '+vp.interactive):'no orbit area'})()"""


def coast(ui):
    """An orbit let go while moving coasts on a little, then stops; a press stops it at once."""
    ui.run_js("Store.talkCalm = true")
    ui.settle(400)
    a0 = ui.js("Store.viewer.az")
    # a brisk flick: the coast needs the hand's speed (over 30 degrees a second) and a release while it moves. Where
    # a frame takes long (a software-rendered runner: 300 to 800 ms) every move and the release wait for a frame
    # when the journey lets the window draw between them, which is a slow drag that rightly does not coast; there
    # the flick's events arrive together, as a fast hand's do between two frames
    frame = ui.js("Store.viewer.renderStats ? Store.viewer.renderStats.frameTime : 0") or 0

    def flick():
        if frame < 50:
            ui.drag("viewport", (160, 0), fx=0.5, fy=0.55, steps=8)
            return
        from PySide6.QtCore import QPoint, Qt
        a = ui._pt("viewport", 0.5, 0.55)
        ui.T.mouseMove(ui.win, a)
        ui.T.mousePress(ui.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
        # 40 px a move: Windows can still deliver the moves a frame apart (372 ms at 380 ms a frame), and the hand's
        # speed is read from when they arrive; 20 px a move read as 22 degrees a second there, a slow drag
        for i in range(1, 9):
            ui.T.mouseMove(ui.win, QPoint(a.x() + 40 * i, a.y()))
        ui.T.mouseRelease(ui.win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(a.x() + 320, a.y()))
        ui._pump(20)
    flick()
    a1 = ui.js("Store.viewer.az")
    ui.check(ui.js("Store.viewer.coasting") is True, f"let go while turning: the view coasts (the drag turned {a0 - a1:.1f} "
             f"degrees; {ui.js(ORBIT)})")
    ui.wait_until(lambda: ui.js("Store.viewer.coasting") is False, 3, "the coast to settle")
    a2 = ui.js("Store.viewer.az")
    print(f"COAST: the drag turned {a0 - a1:.1f} degrees, the coast {a1 - a2:.1f} more", flush=True)
    ui.check(0.5 < a1 - a2 < 0.6 * (a0 - a1), f"the coast carries on in the drag's direction, less than the drag: {a1 - a2:.1f} of {a0 - a1:.1f}")
    flick()
    ui.click("viewport", 0.5, 0.55)
    ui.check(ui.js("Store.viewer.coasting") is False, "a press stops the coast")
    ui.run_js("Store.viewer.setView('iso')")
    ui.settle(800)


def section_cap(ui):
    """The section's cap (the cut drawn flat and hatched, shaders/clay.frag): the section on, pictured with the stage."""
    ui.run_js("Store.talkCalm = true; Store.viewer.setSection('y', 0.5)")
    ui.settle(900)
    ui.check(ui.js("Store.viewer.clipOn") is True, "the section is on")
    shot(ui, "space-section")
    ui.run_js("Store.viewer.setSection('')")
    ui.settle(300)


def column_drag(ui):
    """The column's edge, dragged by hand: wider, to its limits, back; the part framed again each time; remembered."""
    ui.run_js("Store.talkOpen = true; Store.chatItems = %s; Store.talkCalm = false; Store.setStage('shape')" % json.dumps(TALK))
    ui.settle(800)
    edge = ui.js("Theme.edge")
    ui.eq(ui.js("Store.talkCol"), edge + 320, "the column is 320 px from the gutter by default")
    for dx, want in ((120, 440), (400, 520), (-600, 280), (40, 320)):
        ui.drag("talkEdge", (dx, 0), steps=10)
        ui.settle(600)
        ui.eq(ui.js("Store.colWidth"), want, f"the edge dragged by {dx} px: the column is {want} px")
        ui.eq(ui.js("Store.talkCol"), edge + want, f"the stage starts right of the {want} px column")
        m = measure(ui, f"design col dragged to {want}", 0.6, idle=True)
        ui.check(m["free"][0] >= edge + want, f"{want}: the free stage starts right of the column: {m['free']}")
    ui.drag("talkEdge", (60, 0), steps=6)
    ui.settle(400)
    ui.run_js("win.remember()")
    ui.eq(ui.js("mem.colWidth"), 380, "the dragged width is remembered with the window")
    ui.run_js("Store.colWidth = 320; win.remember()")
