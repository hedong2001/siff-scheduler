# Progress: Transport Data Generation

## 2026-06-02

### Session Start
- Created a new scoped plan for traffic data generation.
- Inspected repo structure, existing planning files, README, CLI entrypoints, and existing generated transfer-pair CSV references.

### Phase 1 Inspection
- Checked `AMAP_KEY`; it is missing in the shell environment.
- Counted `data/generated/2025-target-transfer-pairs.csv`: 69 rows, all missing `typical_min`.
- Checked `data/local/siff.sqlite`: 220 transfer rows, no blank `typical_min`.
- Confirmed all 69 seed pairs have DB transfer coverage, but the audit CSV is still blank.

### Phase 2 Generation
- Generated `data/generated/2025-target-transfers.csv` from existing SQLite transfer rows for the 69 seed pairs.
- Wrote 205 rows:
  - metro: 59
  - walk: 8
  - bike: 69
  - taxi: 69

### Phase 3 Verification
- Imported `data/generated/2025-target-transfers.csv` into `data/local/siff.sqlite`; importer accepted 205 rows.
- Verified generated CSV has 205 rows, 69 unique pairs, and no blank `typical_min`.
- Ran full test suite: 22 passed in 0.92s.
- Ran solver for `2025-target`; generated 5 itineraries, with rank 1 covering 11 films.

### Phase 4 Broader Coverage
- Found broader all-pair coverage is still partial:
  - Current selected-date target venues: 14 venues, 91 possible pairs, 61 missing route coverage.
  - Existing seed CSV venues: 23 venues, 253 possible pairs, 179 missing route coverage.
- Wrote missing-pair input CSVs and a coverage report:
  - `data/generated/2025-target-selected-venues-missing-transfer-pairs.csv`
  - `data/generated/2025-target-seed-venues-missing-transfer-pairs.csv`
  - `data/generated/2025-target-transfer-coverage.csv`
- Fresh route generation for these missing pairs is blocked because no `AMAP_KEY` is available in the current shell or local config.

### Phase 5 Full Venue-Pair Plan
- Counted full venue-pair scope:
  - 56 venues.
  - 1540 unordered venue pairs.
  - 74 pairs currently have at least one transfer row.
  - 1466 pairs are missing all transfer rows.
- Planned missing-first generation to avoid re-querying existing usable transfer data.
- Estimated route request volume:
  - Missing-only metro/bike/taxi run: about 4398 requests before retries/skips.
  - Full overwrite metro/bike/taxi run: about 4620 requests before retries/skips.

### Phase 5 Rate-Limit Strategy Update
- Updated the plan based on user direction:
  - Generate metro/public transit first.
  - If the public route is greater than 30 minutes, skip walk and bike generation for that pair.
  - Generate walk and bike only for pairs whose public route is 30 minutes or less.
- Noted an implementation gap:
  - Current CLI cannot conditionally generate bike/walk after seeing public duration.
  - Current CLI has no explicit walking generation flag.
- Planned a staged generation helper/CLI update before running Amap.

### Phase 6 Initialization Files
- Generated full all-venue pair inputs:
  - `data/generated/all-venue-transfer-pairs.csv`: 1540 pairs.
  - `data/generated/all-venue-missing-transfer-pairs.csv`: 1466 pairs missing all transfer rows.
  - `data/generated/all-venue-transfer-coverage.csv`: 1540 coverage rows.

### Phase 7A Staged CLI
- Added `fill-staged-transfer-routes` CLI.
- Added resume-safe CSV output handling.
- Added explicit walk and bike enrichment behind the public route threshold.
- Added a regression test confirming public routes over 30 minutes skip walk/bike.
- Verified `tests/test_amap_locations.py`: 4 passed.

### Phase 7 Public Stage
- Completed public-first generation for all 1466 missing pairs.
- Public output stats:
  - rows: 1466
  - unique pairs: 1466
  - blank `typical_min`: 0
  - short public `<= 30`: 172
  - long public `> 30`: 1294
  - mode counts: metro 1247, unsupported 206, walk 13
- Generated `data/generated/all-venue-short-public-transfer-pairs.csv` with 172 short public pairs for walk/bike enrichment.

### Phase 7 Walk/Bike Stage
- First walk/bike enrichment attempt hit Amap QPS limit `10021`.
- Partial rows were preserved in `data/generated/all-venue-transfers.csv` by append/resume behavior.
- Added `--request-delay-sec` to the staged CLI to avoid repeating the same rate-limit failure pattern.
- Completed walk/bike enrichment with `--request-delay-sec 1.2`.
- Fixed resume threshold logic after validation found one missing bike row caused by appended walk rows being considered public rows.
- Re-ran the one missing bike pair and completed short-pair enrichment.

### Phase 8 Import And Verification
- Imported 1591 supported generated rows into `data/local/siff.sqlite`.
- Generated `data/generated/all-venue-complete-transfers.csv` combining supported SQLite rows and unsupported audit rows.
- Final audit coverage:
  - `data/generated/all-venue-transfers.csv`: 1797 rows, 1466 generated missing pairs, no blank `typical_min`.
  - `data/generated/all-venue-complete-transfers.csv`: 2017 rows, 1540 all-venue pairs, no blank `typical_min`.
- SQLite supported coverage:
  - 1385 of 1540 venue pairs have supported solver-usable transfer rows.
  - 155 pairs remain unsupported public routes over 30 minutes and are represented only in audit CSV.
- Verified walk/bike gating:
  - 172 short public pairs.
  - 0 short pairs missing walk.
  - 0 short pairs missing bike.
  - 0 walk/bike pairs outside the short-public set.
- Verification commands:
  - `.venv/bin/python -m pytest`: 23 passed in 0.97s.
  - `solve --plan 2025-target`: generated 5 itineraries; rank 1 covers 11 films with medium risk.
