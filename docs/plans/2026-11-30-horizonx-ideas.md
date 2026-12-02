# Interaction ideas, pass 1.3 (2026-11-30)

Forty-one ideas for how Form Studio answers a person: where to look, how a choice is made, what a click did. They
began as a read of an external component library (named here only as their source); every idea was rewritten as a
Form Studio feature and built fresh in our own QML, tokens and Matriz brand. Nothing from the library (code, shaders,
markup, sounds, assets or parameter sets) is in the repository. Rejected outright: invented logo walls, testimonials,
decorative orbs and decorative cursors.

Rules every idea follows (`docs/DESIGN.md`): one focal point; motion explains a change and leaves, ease-out on
arrival, no bounce, the exit faster than the entry; one accent per view; colour is evidence. Each has a software
rendering path (no shaders, no loop at rest) and a reduced-motion form (movement goes, opacity and colour stay).

New tokens in `Theme.qml`: `mark` 420 (a pick mark's travel), `waitTurn` 6000 (one turn of the waiting ring),
`breathe` 2400 (one breath of the busy wave). New singleton `Feel.qml`: the instrument and sound switches, the one
control the work waits on, the drag position for edge lamps.

## Status

Owner column: **ideas** is this pass's ideas branch (`pass13-ideas`); **chat**, **designing** and **site** are the
pass's other agents. Nothing is claimed beyond what was built and looked at.

The spinner (`Spinner.qml`) is now the Matriz machining itself; the old mark is drawn nowhere in the app.

| # | Idea | What it does in Form Studio | Status | Owner |
|---|---|---|---|---|
| 1 | Pick mark | A ring of ticks and the hit in mm (with the snap word once the engine snaps) where a measuring, annotating or selecting click lands. `PickMark.qml`, `InstrumentLayer.qml` | Built in pass 1.3 | ideas |
| 2 | Toasts with time, stacking and announcements | A hairline shows the time left and pauses on hover or focus; older toasts stack behind the newest and fan out; each is an alert for screen readers (assertive on failure); F6 reaches them, Esc dismisses. `Toasts.qml` | Built in pass 1.3 (app-wide). Announcing toasts inside the conversation: chat | ideas, chat |
| 3 | Detent slider | Named stops, a recommended stop, the trade at each end, a jaw drawn into the nearest stop. Turntable frames, photo render quality (a real `samples` option), agent effort, STL export quality and layer height (named engine presets: `EXPORT_PRESETS`, `LAYER_PRESETS` in `form/studio.py`). `Detent.qml` | Built in pass 1.3 | ideas |
| 4 | Instrument cursor | In Measure, Section and a sketch: hairlines across the free stage, a ruler in mm whose scale is measured at the depth under the pointer (two rays meet the plane through the hit), the point under the pointer and the snap word; the system cursor hidden only there. `InstrumentCursor.qml`, `InstrumentLayer.qml` | Built in pass 1.3 (viewport). Designing screen: designing | ideas, designing |
| 5 | The agent's tag | A presence marker for the agent, in its own colour | Owned by chat (agent tag and its token) | chat |
| 6 | Waiting-on-you ring | A faint arc travelling round the one control the work waits on; one owner at a time (`Feel.claimWait`): the agent's question, a requested measurement, Approve on a release an agent asked for (`request_release` now records it; `approval_state.requested`), and a concept group waiting for a pick on Home. `Waiting.qml` | Built in pass 1.3 | ideas |
| 7 | Card to sheet | A sheet grows out of the card or row it was opened from, its lines arrive one after another, and it closes back into it with focus returned. `SheetHost.qml` (`props.origin`): Overview revisions, Home concept cards and notice, the printer chip | Built in pass 1.3 | ideas |
| 8 | Hover preview in lists | A design's picture beside the pointer: Home's history, saved conversations, the Overview's revisions (each revision's own still), Bench rows whose result is a map. `RowPreview.qml`, stills from `/api/projects/<id>/thumb.png` | Built in pass 1.3 | ideas |
| 9 | Busy wave on the filled button | The busy label breathes letter by letter: Design it ("Designing"), Continue with a concept. `WaveLabel.qml`, `Btn.wave` | Built in pass 1.3. Send in the conversation: chat | ideas |
| 10 | Drop-target edge lamp | While a file is dragged over the window, the nearest rim of the composer or the conversation column lights toward it. `EdgeLamp.qml`, `DragWatch.qml` | Built in pass 1.3 | ideas |
| 11 | Local sketch grid | The snap grid only around the pen in a sketch on a part and in the hand-sketch editor; a placed point sends one ring out; a setting for "everywhere". `SketchGrid.qml` | Built in pass 1.3 | ideas |
| 12 | Two-beat mode capsule | A beacon under a mode that has something new since it was last open (red for a new failure), and under a document tab whose study is still building or has a new result, each arriving a beat after the change. `StageTabs.qml`, `DocTabStrip.qml` | Built in pass 1.3 | ideas |
| 13 | Appearance as one cross-fade | The window is photographed, the appearance switches under it, the photograph fades. `AppearanceFade.qml` | Built in pass 1.3. Instant in software rendering and when the system itself switches | ideas |
| 14 | Develop sweep | A band of light with a cell-broken edge sweeps once across a Home picture whose design gained a revision. `DevelopSweep.qml` | Built in pass 1.3 (Home pedestals and design cards) | ideas |
| 15 | Live plan | The plan card ticks as the agent works | Owned by designing and chat | designing, chat |
| 16 | Failed step card | A failed call opens into a card with Retry | Owned by chat | chat |
| 17 | Selection path | Design › Part › Feature › Face at the foot of the stage and at the head of the Annotate panel; a click selects a level; Alt+Up and Alt+Down climb. `PickPath.qml` | Built in pass 1.3 | ideas |
| 18 | Requirement chips | Quantities from the brief shown as chips | Owned by chat and designing | chat, designing |
| 19 | Chart probe | One inspector that snaps to computed samples, with keyboard steps: section profile, fit model, print-simulation layers, and the legend's time scale (a mechanism's gap per frame, topology's compliance per iteration, CNC operations). `ChartProbe.qml` | Built in pass 1.3. The Pareto chart keeps its own inspector | ideas |
| 20 | Mechanism strobe | Ghost poses of the moving parts along the solved cycle, amber within the clearance limit and red at contact, from the engine's clearance series. "Show path" in the legend. `MechanismStrobe.qml` | Built in pass 1.3; not yet looked at on a real mechanism result | ideas |
| 21 | Jump to latest, honest Stopped | | Owned by chat | chat |
| 22 | Designed empty states | One sentence and one action, arriving a beat after a list empties: Home with no designs, Home's conversation history, saved conversations, an empty selection, an empty Bench chapter. `EmptyState.qml` | Built in pass 1.3. The conversation itself: chat | ideas, chat |
| 23 | What the agent may use | Kernel, Web and Your files under the prompt, from each adapter's own report (`reach` in `form/agents`); an off chip says why; the Web chip leaves the web out of the next messages (`web` on `/send`, recorded with the message in the transcript) | Built in pass 1.3 (the Home composer; the conversation's own bar is the chat agent's) | ideas |
| 24 | A state mark that changes | A Bench row whose verdict changed morphs its mark (tick, cross, review) and then gives the dot back. `StateMark.qml` | Built in pass 1.3 for Bench rows | ideas |
| 25 | Size drum | Standard sizes on a drum with what each means beside it: the hole panel (clearance or tap drill) and the feature sheet's screw boss (tap drill, insert hole or clearance). `SizeDrum.qml` | Built in pass 1.3 | ideas |
| 26 | A familiar object for scale | A bank card, a coin, an AA cell or an adult hand (our own primitives: a palm, four fingers and a thumb, about 19 cm long) at true size beside the part, from the shading chip's menu. `ScaleObject.qml` | Built in pass 1.3 | ideas |
| 27 | The agent's phase | The agent's glyph reads, builds, checks, writes or waits (`Spinner.phase`, `Store.chatPhase`) in the conversation's live line | Built in pass 1.3 | ideas |
| 28 | Rows that glide when re-sorted | Bench rows are keyed and glide when starring re-orders them | Built in pass 1.3 for the Bench | ideas |
| 29 | Reading a reference | While a mesh is rebuilt, the engine's own progress (`form/recon/pipeline.py` stages and fractions, read back from `/recon_progress`) moves a band down through it and names the stage; it only moves when the engine reports. `ReferenceScan.qml` | Built in pass 1.3 (single meshes; a multi-part rebuild shows no band) | ideas |
| 30 | Keys that light | In the shortcuts sheet a pressed combination lights its caps and is announced. `Kbd.pressed` | Built in pass 1.3 | ideas |
| 31 | Steps that move your way | First-run and setup steps arrive from the right going forward and from the left going back, and announce "Step n of m" | Built in pass 1.3 for Welcome and the first-run card | ideas |
| 32 | Sound palette | Six self-synthesised sounds (tick, done, look, review, fail, released; `scripts/make_sounds.py`), off by default, Subtle or Full, done and look only in the background, played by the system's own player; first run offers it once | Built in pass 1.3 | ideas |
| 33 | Hatched illustration | Ink-on-paper hatching that follows the light: `form render --style hatched`, a "Hatched" picture on the share card, a hatched illustration from the render sheet, and hatched assembly instructions (app and `form instructions --style hatched`) | Built in pass 1.3 | ideas |
| 34–37 | Website ideas | Result cards, the drawn app growing out of its frame, the exploded history, the bento | Owned by site. The drawn app was built and then taken off the site again in pass 1.3 | site |
| 38 | The machined mark | The Matriz cut from stock beside the downloads | Removed by owner | site |
| 39–41 | Website ideas | The key light, contour lines, the gallery | Owned by site | site |

The pass-1 "already covered" refinements (Compare's wipe line on arrow keys, labels on its ends) were not taken up.

## Verification

Journeys: `tests/journeys/instruments.py`, `signals.py`, `lists.py`, `stage_signals.py`, `ideas_more.py`
(screenshots with `FORM_UI_SHOTS`). Unit tests: `tests/test_hatched_render.py`, `tests/test_named_presets.py`,
`tests/test_conversations.py` (per-message web), `tests/test_preview_routes.py` (stills and map previews from what is
kept; a hover never computes a map), `tests/test_release_request.py`. Journey `gaps.py` takes the shots of the
previews, the editor grid, the tab beacons, Home without designs and the hand.
