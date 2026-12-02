-- Every tuning pack the daily job builds, for the owner's Algorithm page (GET /v1/stats/algorithm): the pack's exact
-- text as served, its signature, and its inputs (samples and installs behind every candidate value: counts only, never
-- an install id). One row per UTC day; the daily job deletes rows older than PACK_HISTORY days.
CREATE TABLE IF NOT EXISTS tuning_history (
  generated TEXT PRIMARY KEY,        -- YYYY-MM-DD (UTC) the pack was built
  body TEXT NOT NULL,                -- the pack's JSON text, as signed
  sig TEXT NOT NULL,                 -- Ed25519 signature of body, hex
  inputs TEXT NOT NULL               -- tuningInputs(): {rows, installs, min_samples, min_installs, groups}
);
