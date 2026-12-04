# Form Studio Live

Signed content the app fetches once a day: published explanations for known errors (remedies), guidance fixes, and
a few data corrections, without an app release. The design is `docs/plans/2026-12-04-live-channel.md`; what a person
sees and how to turn it off is in `docs/SETUP_AND_UPDATES.md`.

| Path | What |
|---|---|
| `v1/index.json` | The signed index. The only file that changes in place. Signed by `scripts/live/sign.py` in the `live-publish` workflow. |
| `packs/pack-<sha12>.json.gz` | Immutable packs, named by their SHA-256. Never replaced or deleted. |
| `lines/<line>/` | The sources of one app minor's pack (`line.json`, `remedies/*.json`, `guidance/`, `agent_text.json`, `materials.json`, `pointers.json`, `recipes.signed.json`). |
| `lines/<line>/built.json` | The index entry of the line's newest pack, written by `scripts/live/build.py`. |
| `surfaces/<version>.json` | What each released version has, written at release by `scripts/live/surface.py`. |
| `revoked.json` | SHA-256s of packs never to use again. |

Change a line on a branch, check it with `python scripts/live/try.py --line 1.1`, then merge to `main`: the
`live-publish` workflow builds the pack and, once the owner approves the run, signs and commits the index. Pushes that
touch only `live/**` do not build the app.

A remedy, in `lines/<line>/remedies/<name>.json`:

```json
{"id": "gemini_quota", "mode": "fallback",
 "match": {"surface": ["chat", "connect"], "adapter": ["gemini"], "any": ["resource_exhausted", "quota exceeded"]},
 "message": "Gemini's quota for this key is used up.",
 "hint": "Add billing to the key's project, or use another agent.",
 "action": {"type": "settings", "page": "chat", "label": "Open Agents & models"},
 "tests": {"match": ["429 RESOURCE_EXHAUSTED: quota exceeded"], "no_match": ["401 invalid api key"]}}
```
