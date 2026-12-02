-- The anonymous daily count (form/ping.py, POST /v1/ping): only counters, one row per day, version, system and
-- outcome. A ping adds one to its row; nothing about the request itself (no id, no IP, no time) is stored.
CREATE TABLE IF NOT EXISTS pings (
  day TEXT NOT NULL,                 -- YYYY-MM-DD (UTC)
  app TEXT NOT NULL,                 -- Form Studio version
  os TEXT NOT NULL,                  -- macos | windows | linux | other
  arch TEXT NOT NULL,                -- arm64 | x64 | other
  started_ok INTEGER NOT NULL,       -- 1: the start went well, 0: it did not
  n INTEGER NOT NULL,                -- how many copies said so that day
  PRIMARY KEY (day, app, os, arch, started_ok)
);
