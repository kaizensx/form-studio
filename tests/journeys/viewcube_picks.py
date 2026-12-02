"""The view cube's 26 views (ViewCube.qml) and clarify selection (Viewport.qml pickList).

The cube is drawn from where the camera stands. A click on a face's middle, an edge's band or a corner's square looks
from there, and the camera glides (it is between the two views part of the way). All 26 are checked: looking from each,
its own region is drawn on the cube and lit as the current view, and the camera's direction is the region's.
Clarify selection: Alt-click on the part lists everything under the pointer, nearest first; picking a row selects
that feature. Pictures for the crops: cube-*.png, picklist.png."""
import json
import math
import time

from _lib import make

DATA = "fresh"
S = {}


def cube(ui):
    return ui.item("viewCube")


def back(a, e):
    ra, re = math.radians(a), math.radians(e)
    return (math.sin(ra) * math.cos(re), -math.cos(ra) * math.cos(re), math.sin(re))


def journey_setup(ui):
    ui.wait_until(lambda: ui.store.get("screen") == "home", 30, "Home")
    S["box"] = make(ui, "storage_box", "Cube box")
    ui.settle(1200)


def cjs(ui, fn, arg):
    """Call the cube's function (ViewCube.qml) with a JSON argument."""
    r = ui.js("JSON.stringify(Store.viewCube.%s(%s))" % (fn, json.dumps(arg)))
    return json.loads(r) if r and r != "null" else None


def journey_edges_and_corners_glide(ui):
    c = cube(ui)
    ui.check(c is not None, "the view cube")
    for name in ("top-front", "top-front-side", "front-side"):
        pt = cjs(ui, "pointOf", name)
        ui.check(pt is not None, f"{name} is on the cube from here")
        x, y = pt["x"], pt["y"]
        a0, e0 = ui.js("Store.viewer.az"), ui.js("Store.viewer.el")
        ui.wait(450)                                   # not a double click
        # every camera the viewport takes on the way, from its own signals, with when it took it. The glide is judged
        # by that path, not by where the camera is at a moment after the click: a busy machine (journeys in
        # parallel, a CI runner) can deliver that moment after the 420 ms glide is over, and a camera that glided in
        # 16 steps was failed as a cut (launch B7)
        vp, way = ui.item("viewport"), []

        def took():
            way.append((vp.property("az"), vp.property("el"), time.perf_counter()))
        vp.azChanged.connect(took)
        vp.elChanged.connect(took)
        ui.click(c, x / c.width(), y / c.height())
        ui.wait_until(lambda: ui.store.get("viewName") == name, 3, f"the cube's {name}")
        ui.wait_until(lambda: c.property("current") == name, 4, f"the camera arrives at {name}")
        ui.wait_until(lambda: way and time.perf_counter() - way[-1][2] > 0.25, 5, "the camera at rest")
        vp.azChanged.disconnect(took)
        vp.elChanged.disconnect(took)
        a1, e1 = ui.js("Store.viewer.az"), ui.js("Store.viewer.el")

        def between(p):                                # a camera neither at the start nor at the end: on the way
            return (abs(p[0] - a1) > 0.2 or abs(p[1] - e1) > 0.2) and (abs(p[0] - a0) > 0.2 or abs(p[1] - e0) > 0.2)
        on_way = [p for p in way if between(p)]
        cams = list(dict.fromkeys((round(p[0], 2), round(p[1], 2)) for p in on_way))
        steps = len(cams) // 2                         # cameras on the way (az and el each signal)
        far = [math.hypot(((a - a1) + 180) % 360 - 180, e - e1) for a, e in cams]
        if steps >= ui.FRAMES_SEEN:
            # drawn in many frames: a glide that only comes nearer (never back, never a jump to the end and back),
            # spread over time (a cut writes the end only, at once)
            span = (on_way[-1][2] - on_way[0][2]) * 1000
            nearer = all(b <= a + 0.05 for a, b in zip(far, far[1:]))
            glided = nearer and span >= 0.25 * 420
            why = f"{steps} cameras on the way over {span:.0f} ms, nearer each step: {nearer}"
        else:
            # drawn in few frames (each took long: software rendering, where one frame can outlast most of the glide):
            # a camera drawn on the way shows it glided
            glided = bool(cams)
            why = f"{steps} cameras on the way (few frames)"
        ui.check(glided, f"it glides: {a0:.1f},{e0:.1f} → {a1:.1f},{e1:.1f}: {why} ({[(round(a, 1), round(e, 1)) for a, e in cams[:8]]})")
        ui.settle(500)
        ui.shot("cube-" + name)


def journey_all_26_views(ui):
    c = cube(ui)
    names = []
    for x in (-1, 0, 1):
        for y in (-1, 0, 1):
            for z in (-1, 0, 1):
                if not (x or y or z):
                    continue
                d = [x, y, z]
                name = cjs(ui, "nameOf", d)
                ae = cjs(ui, "azEl", d)
                ui.run_js("Store.setViewAt(%r, %f, %f)" % (name, ae[0], ae[1]) if name not in ("iso", "front", "side", "top")
                          else "Store.setView(%r)" % name)
                ui.wait_until(lambda: c.property("current") == name, 5, f"looking from {name}")
                ui.wait_until(lambda: abs(((ui.js("Store.viewer.az") - ae[0]) + 180) % 360 - 180) < 0.05
                              and abs(ui.js("Store.viewer.el") - max(-89, min(89, ae[1]))) < 0.05, 5, f"arrived at {name}")
                b = back(ui.js("Store.viewer.az"), ui.js("Store.viewer.el"))
                l = math.sqrt(x * x + y * y + z * z)
                cos = (b[0] * x + b[1] * y + b[2] * z) / l
                if name not in ("iso", "front", "side", "top"):
                    ui.check(cos > math.cos(math.radians(1.2)), f"{name}: the camera looks along it (cos {cos:.4f})")
                pt = cjs(ui, "pointOf", name)
                ui.check(pt is not None, f"{name}: its own region is on the cube")
                names.append(name)
    ui.eq(len(set(names)), 26, f"26 distinct views: {sorted(names)}")
    ui.run_js("Store.setView('iso')")
    ui.settle(900)
    ui.shot("cube-iso")


def journey_the_view_you_are_on(ui):
    """Picking the view already on screen moves nothing and says its name for a moment, by key and on the cube."""
    c = cube(ui)
    ui.run_js("Store.setView('front')")
    ui.wait_until(lambda: c.property("current") == "front", 5, "looking from the front")
    ui.settle(900)                                            # arrived: the glide is over
    cam = (ui.js("Store.viewer.az"), ui.js("Store.viewer.el"), ui.js("Store.viewer.dist"))
    vp, moved = ui.item("viewport"), []

    def took():
        moved.append(1)
    for sig in (vp.azChanged, vp.elChanged, vp.distChanged):
        sig.connect(took)
    try:
        ui.key("2")                                           # the front view's key, again
        ui.wait_until(lambda: c.property("flashOn") is True, 2, "the cube says it")
        ui.eq(c.property("flashText"), "Front view")
        ui.shot("cube-same-view")
        ui.wait_until(lambda: c.property("flashOn") is False, 3, "and the note goes")
        pt = cjs(ui, "pointOf", "front")                      # the cube's own front face
        ui.click(c, pt["x"] / c.width(), pt["y"] / c.height())
        ui.wait_until(lambda: c.property("flashOn") is True, 2, "a click on the face you look from says it too")
        ui.settle(400)
    finally:
        for sig in (vp.azChanged, vp.elChanged, vp.distChanged):
            sig.disconnect(took)
    ui.eq(len(moved), 0, "the camera did not move")
    ui.eq((ui.js("Store.viewer.az"), ui.js("Store.viewer.el"), ui.js("Store.viewer.dist")), cam)
    # a view that was zoomed is framed again as before: a pick still moves the camera then
    ui.wheel("viewport", -240)
    ui.settle(400)
    ui.key("2")
    ui.wait_until(lambda: abs(ui.js("Store.viewer.dist") - cam[2]) < 0.5, 4, "framed again")
    ui.check(c.property("flashOn") is False, "no note for a view that moved")


def journey_clarify_selection(ui):
    vp = ui.item("viewport")
    l, t = float(vp.property("insetLeft")), float(vp.property("insetTop"))
    w, h = vp.width() - l - float(vp.property("insetRight")), vp.height() - t - float(vp.property("insetBottom"))
    spot = None
    for j in range(24):
        for i in range(24):
            x, y = float(int(l + w * (i + 0.5) / 24)), float(int(t + h * (j + 0.5) / 24))
            n = ui.js("Store.viewer.overlapsAt(%f, %f, true).length" % (x, y))
            if n >= 2:
                spot = (x, y)
                break
        if spot:
            break
    ui.check(spot, "a pixel with more than one feature under it")
    ui.click("viewport", spot[0] / vp.width(), spot[1] / vp.height(), mods="alt")
    ui.wait_until(lambda: ui.exists("pickList"), 3, "Alt-click lists what is under the pointer")
    rows = ui.find_all("pickRow")
    ui.check(len(rows) >= 5, f"the rows: {len(rows)}")
    t = " ".join(ui.texts(within=ui.item("pickList")))
    ui.check("body" in t or "part" in t, f"the pick under the pointer as its body or part: {t}")
    for w in ("face", "edge", "feature"):
        ui.check(w in t, f"the pick under the pointer as {w}: {t}")
    ui.settle(200)
    ui.shot("picklist")
    want = json.loads(ui.js("JSON.stringify(Store.viewer.overlapsAt(%f, %f, true))" % spot))[1]["feature"]
    ui.click(rows[4])                                  # the first row after the nearest's four: the next surface's feature
    ui.wait_until(lambda: ui.store.get("feature") == want, 3, f"the second row picks {want}")
    ui.check(not ui.exists("pickList"), "the list closes")
    ui.no_warnings()
