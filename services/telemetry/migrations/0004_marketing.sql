-- Daily marketing snapshots for the owner's dashboard (POST /v1/marketing from .github/workflows/marketing-collect.yml):
-- the repository's public GitHub numbers and its traffic, the Discord server's counts from our bot, the site's
-- cookieless Web Analytics totals and the sponsor count. Aggregates only: nothing about a person. Kept 12 months.
CREATE TABLE IF NOT EXISTS marketing (
  day TEXT NOT NULL,                 -- YYYY-MM-DD (UTC) the snapshot was taken
  source TEXT NOT NULL,              -- github | discord | site | sponsors
  data TEXT NOT NULL,                -- the source's numbers as JSON (validateMarketing)
  PRIMARY KEY (day, source)
);
