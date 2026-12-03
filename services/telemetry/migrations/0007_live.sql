-- Close to live (GET /v1/stats/live, GET /v1/stats/github): when each marketing snapshot was last written, so the
-- dashboard can say how fresh it is (the collector now runs hourly and upserts the day's row), and a one-row cache of
-- the public GitHub numbers so the dashboard never asks GitHub more than about once every 5 minutes (a forced refresh
-- at most once a minute). Nothing about a person: a time, and public repository counts.
ALTER TABLE marketing ADD COLUMN updated TEXT;    -- ISO time (UTC) the Worker last wrote this day and source
CREATE TABLE IF NOT EXISTS live_cache (
  key TEXT PRIMARY KEY,              -- github
  fetched INTEGER NOT NULL,          -- ms since the epoch when the Worker last asked the upstream
  tried INTEGER NOT NULL,            -- ms since the epoch of the last attempt (a failed one too): the rate limit
  data TEXT NOT NULL                 -- the answer as JSON (empty object before the first success)
);
