-- The sending schedule (GET /v1/schedule, GET and POST /v1/stats/schedule; form/stats_schedule.py): how often the app
-- sends each kind of statistics (hourly, daily or off), as the owner set it in the dashboard, signed with the tuning key.
-- One row. Nothing about a person: the schedule's text, its signature and when it was set.
CREATE TABLE IF NOT EXISTS schedule (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  body TEXT NOT NULL,                -- the signed JSON text: {schema, kind: "form-schedule", issued, categories}
  sig TEXT NOT NULL,                 -- Ed25519 signature of body's UTF-8 bytes, hex
  updated TEXT NOT NULL              -- ISO time (UTC) the owner set it
);
