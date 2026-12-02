-- The anonymous daily count's first-run flag (form/ping.py `first_day`): of the pings counted in a row, how many came
-- from a copy on its first day of counting. Still only a counter: no id, nothing about a request is kept.
ALTER TABLE pings ADD COLUMN first INTEGER NOT NULL DEFAULT 0;
