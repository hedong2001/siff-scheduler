# Task Plan: Transport Data Generation

## Goal
Generate traffic transfer data for every venue pair in the SIFF venue table, persist complete CSV audit files, import generated rows into SQLite, and verify transfer coverage plus solver behavior.

## Current Phase
Complete

## Phases

### Phase 1: Inspect Existing Transfer Coverage
- [x] Check generated transfer pair CSV coverage and missing fields.
- [x] Check SQLite transfer table coverage and available modes.
- [x] Confirm whether Amap credentials are available.
- **Status:** complete

### Phase 2: Generate Missing Traffic Routes
- [x] Reconstruct the filled transfer CSV from existing SQLite route data.
- [x] Handle unsupported/missing metro rows by preserving available walk/bike/taxi rows.
- **Status:** complete

### Phase 3: Import And Verify
- [x] Import completed transfer data into SQLite.
- [x] Confirm transfer counts and no blank `typical_min` rows in the generated output.
- [x] Run relevant tests and solve the target plan.
- **Status:** complete

### Phase 4: Fresh Amap Generation For Broader Missing Pairs
- [x] Identify missing all-pair route coverage for current selected target venues.
- [x] Identify missing all-pair route coverage for venues present in the existing seed CSV.
- [x] Run Amap generation for the missing-pair CSVs.
- **Status:** complete via full all-venue generation

### Phase 5: Plan Full Venue-Pair Generation
- [x] Count total venue-pair scope.
- [x] Count already covered pairs and missing pairs.
- [x] Define generation approach, files, verification, and resume strategy.
- [x] Update strategy for Amap rate limits: public first, then only short public pairs get walk/bike.
- **Status:** complete

### Phase 6: Build Full Pair Inputs
- [x] Generate `data/generated/all-venue-transfer-pairs.csv` with all 1540 unordered venue pairs.
- [x] Generate `data/generated/all-venue-missing-transfer-pairs.csv` with only pairs that currently have no transfer rows.
- [x] Generate a coverage report showing existing modes per pair.
- **Status:** complete

### Phase 7: Generate Routes With Amap
- [x] Require `AMAP_KEY` before starting fresh route generation.
- [x] Stage 1: generate only metro/public transit for missing pairs.
- [x] Classify Stage 1 results by `typical_min`.
- [x] Stage 2: generate walk and bike only for pairs whose public route is `<= 30` minutes.
- [x] Skip walk and bike for pairs whose public route is `> 30` minutes.
- [x] Save route output to an ignored audit file such as `data/generated/all-venue-transfers.csv`.
- [x] Use chunked runs if quota/rate limits are hit, then merge chunks deterministically.
- **Status:** complete

### Phase 7A: Add Staged Generation Support
- [x] Add or script a staged route generation flow because the current CLI cannot conditionally generate walk/bike after seeing public duration.
- [x] Add explicit walking generation support if walk rows are required beyond the current transit fallback behavior.
- [x] Add resume-safe output handling so already completed public rows are not requested again after a limit/error.
- [x] Add tests for threshold behavior: public `> 30` skips walk/bike; public `<= 30` requests walk/bike.
- **Status:** complete

### Phase 8: Import And Validate Full Coverage
- [x] Import generated rows into `data/local/siff.sqlite`.
- [x] Verify every one of 1540 venue pairs has at least one transfer/audit option.
- [x] Verify every pair has a public/metro result or an explicit unsupported/no-route note.
- [x] Verify walk/bike rows exist only for qualifying pairs with public `<= 30` minutes.
- [x] Verify no generated route rows have blank `typical_min` values.
- [x] Run full tests and solve `2025-target`.
- **Status:** complete

## Decisions Made
| Decision | Rationale |
|----------|-----------|
| Use the existing CLI/data pipeline first | It already knows how to geocode venues, call Amap, write audit CSV, and import transfers. |
| Reconstruct the filled audit CSV from SQLite when no `AMAP_KEY` is available | The DB already contains complete transfer timings for all 69 seed pairs, while the seed CSV is blank. |
| Write missing-pair CSVs instead of fabricating route times | Without an Amap key, new route durations cannot be generated accurately. |
| Generate missing pairs first | Avoids re-querying the 74 venue pairs that already have usable transfer rows. |
| Use staged generation to reduce Amap requests | High rate-limit risk means public transit should be fetched first, then short pairs can be enriched. |
| Skip walk and bike when public transit is greater than 30 minutes | User requested this threshold to avoid wasting requests on obviously long cross-city pairs. |
| Treat taxi/driving as a separate later pass | The current rate-limit strategy only mentions public first and conditional walk/bike; taxi can be generated after public coverage if still needed. |

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|
| `AMAP_KEY` missing | Checked environment, repo `.env` files, and common shell profiles without printing secret values | Reconstructed existing transfer data from SQLite and produced missing-pair input CSVs for a future Amap run. |
| Amap QPS limit `10021` during walk/bike enrichment | Immediate resume attempt would repeat the same QPS pattern | Added `--request-delay-sec`, resumed from existing CSV rows, and completed enrichment at a slower request pace. |
| Resume threshold logic could treat appended walk rows as public rows | Validation found one short pair missing bike | Changed resume logic to keep the first public row per pair, then resumed and filled the missing bike row. |

## Notes
- Existing active plan `transport-mode-policy` was complete; this plan tracks the new data generation task.
