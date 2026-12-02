-- Problem and crash reports (form/crash.py, E11): one record per signature, sent once by the app in a batch's
-- crash_samples. No install id, no IP, no message, no path: the kind, where it happened (app, ui, engine, mcp, kernel,
-- cli), the error class, Form Studio's own frames as module:function:line, and how many other frames were dropped.
-- The counts per signature, version and OS live in each day row's `crashes` field (deleted with its install id).
-- Kept 12 months after it was last reported, like the rest.
CREATE TABLE IF NOT EXISTS crash_samples (
  sig TEXT PRIMARY KEY,              -- 16 hex: sha256 of kind, error class and the own frames' module:function
  kind TEXT NOT NULL,                -- exception | kernel_crash | kernel_timeout | native | qt_fatal | qt_critical | hang
  "where" TEXT NOT NULL,             -- app | ui | engine | mcp | kernel | cli
  error TEXT NOT NULL,               -- an exception class name (Python's, OCCT's or Form Studio's) or a fixed name
  frames TEXT NOT NULL,              -- JSON list of "module:function:line", innermost first, Form Studio's code only
  dropped INTEGER NOT NULL,          -- how many other frames there were
  app TEXT NOT NULL,                 -- the newest Form Studio version that reported it
  first_day TEXT NOT NULL,           -- YYYY-MM-DD it first arrived
  last_day TEXT NOT NULL             -- YYYY-MM-DD it last arrived
);
