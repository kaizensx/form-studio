---
name: release
description: Hand a finished Form Studio revision to the person for approval and check existing releases. Use when the person wants the final files, asks to release or ship a design, or asks whether a release still matches the design.
---

# Release

FORM tools: `get_project()`, `run_pipeline()`, `critique()`, `request_release()`, `verify_release()`, `open_bench()`,
`open_in()`.

1. Verify first: the self-verification skill for any design, verify-print as well for a print. Every output must be
   current for the head revision; regenerate anything stale.
2. Read `release_gate` in `get_project()`. It blocks, with the reason, while a requirement of the brief fails on the
   head, while the head is a partial build, while a briefed design has no critique recorded for the head
   (`critique()` records one), and while a CAM program asked into the release has an assumed tool, speed or feed.
   Clear each one; never work round it.
3. `request_release()` checks the gate and returns a link. **You cannot approve.** The person approves in the app's
   Make stage (the last tab) after reviewing the checks and acknowledging each warning. The request is recorded:
   the release shows as waiting on the person until they decide or the head moves. Ask once; say it is waiting;
   a change to the design after the request means asking again for the new head.
4. Tell the person, plainly: the revision, what is measured versus assumed, the evidence stage (for a print:
   "sliced and inspected, simulated; no physical test yet"; for a model: "geometry computed"), open warnings, and
   for multi-part designs the parts list and assembly order.
5. A release is a frozen copy with a hash manifest. `verify_release(release=...)` re-hashes it and says whether it still
   matches the head. Current hashes prove the files are the ones released, not that the design is correct.

Never mark anything current by hand, never edit released files, never upload or send files anywhere, never start a
print. `open_in()` opens a file in the person's own software on this machine.
