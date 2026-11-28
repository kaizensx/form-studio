Recorded inputs for tests/test_compat_watch.py (no network in the tests).

- `compat-run-2026-11-28.json`: the list `scripts/compat/watch.py merge` wrote from a real run of the watch's smoke
  step on macOS arm64 on 2026-11-28 (OrcaSlicer 2.5.3 and KiCad 10.0.8 against dev, 1.1.0 and 1.0.0). It was not
  published.
- `compat-future.json`: written by hand: a list from a later writer (a higher schema number, fields and a verdict this
  reader does not know), for the backward-compatibility tests.
- `reader_v1.py`: the schema-1 reader as Form Studio 1.2.0 ships it (frozen; never edit it). Released 1.1.0 and 1.0.0
  have no reader at all; they keep their own pinned lock.
- `github_releases_*.json`, `pypi_numpy.json`, `osv_transformers_4.57.6.json`: answers of the GitHub, PyPI and OSV APIs
  recorded on 2026-11-28 and trimmed to the fields the scripts read.
