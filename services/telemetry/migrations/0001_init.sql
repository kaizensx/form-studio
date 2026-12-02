-- Form Studio usage statistics (services/telemetry). Created with:
--   wrangler d1 create form-telemetry --jurisdiction eu --location weur
-- The EU jurisdiction keeps the database running and storing data only in the EU (the location hint weur is then
-- ignored by Cloudflare; it is given for clarity). Rows are deleted after 12 months by the daily cron, and by install id
-- on request. No IP address, name or contact is ever stored.

-- one row per install, day and app version: the day's summary as form/telemetry.py sent it (checked against FIELDS)
CREATE TABLE IF NOT EXISTS days (
  install_id TEXT NOT NULL,          -- 32 hex, random, made by the app and renewed by "Delete my data"
  day TEXT NOT NULL,                 -- YYYY-MM-DD (UTC) the summary covers
  app TEXT NOT NULL,                 -- Form Studio version
  os TEXT NOT NULL,                  -- macos | windows | linux | other
  arch TEXT NOT NULL,                -- arm64 | x64 | other
  renderer TEXT NOT NULL,            -- gpu | software | unknown
  data TEXT NOT NULL,                -- the day entry as JSON
  received TEXT NOT NULL,            -- YYYY-MM-DD it arrived (a date, no time)
  PRIMARY KEY (install_id, day, app)
);
CREATE INDEX IF NOT EXISTS days_by_day ON days (day);

-- requests per install id per day, for rate limiting; kept two days
CREATE TABLE IF NOT EXISTS rate (
  install_id TEXT NOT NULL,
  kind TEXT NOT NULL,                -- ingest | delete
  day TEXT NOT NULL,
  n INTEGER NOT NULL,
  PRIMARY KEY (install_id, kind, day)
);

-- the signed community tuning pack (one row), rebuilt by the daily cron
CREATE TABLE IF NOT EXISTS tuning (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  body TEXT NOT NULL,
  sig TEXT NOT NULL,
  generated TEXT NOT NULL
);
