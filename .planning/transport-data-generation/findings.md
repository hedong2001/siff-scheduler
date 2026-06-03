# Findings: Transport Data Generation

## Initial Findings
- `data/generated/2025-target-transfer-pairs.csv` exists and contains transfer-pair rows with blank route fields, suggesting it is the input/audit seed rather than fully filled traffic data.
- The project README documents `fill-transfer-routes` as the intended Amap-based generation flow.

## Coverage Findings
- `AMAP_KEY` is not present in the current shell environment, so fresh Amap route generation cannot be run from scratch without credentials.
- Seed CSV coverage:
  - `data/generated/2025-target-transfer-pairs.csv` has 69 rows.
  - All 69 rows currently have blank `typical_min`.
  - All seed rows are mode `metro`.
- SQLite coverage:
  - `data/local/siff.sqlite` exists and has 220 transfer rows.
  - Transfer mode counts are `bike: 74`, `metro: 64`, `taxi: 74`, `walk: 8`.
  - No SQLite transfer rows have blank `typical_min`.
  - All 69 seed pairs have at least one DB transfer option.
  - For the 69 seed pairs, mode coverage is:
    - 55 pairs: bike, metro, taxi
    - 6 pairs: bike, taxi
    - 4 pairs: bike, metro, taxi, walk
    - 4 pairs: bike, taxi, walk

## Generated Files
- `data/generated/2025-target-transfers.csv`
  - 205 rows plus header.
  - 69 unique seed pairs.
  - No blank `typical_min` values.
  - Mode counts: `metro: 59`, `walk: 8`, `bike: 69`, `taxi: 69`.
  - This file is ignored by git via `data/generated/*-transfers.csv`.
- `data/generated/2025-target-selected-venues-missing-transfer-pairs.csv`
  - 61 missing pairs among 14 current selected-date target venues.
- `data/generated/2025-target-seed-venues-missing-transfer-pairs.csv`
  - 179 missing pairs among the 23 venues present in the existing seed CSV.
- `data/generated/2025-target-transfer-coverage.csv`
  - Coverage report for current-selected-venue and seed-venue all-pair scopes.

## Verification Findings
- Importing `data/generated/2025-target-transfers.csv` succeeded: 205 rows imported.
- CSV verification: 205 rows, 69 unique pairs, 0 blank `typical_min`.
- DB verification after import: mode counts remain `bike: 74`, `metro: 64`, `taxi: 74`, `walk: 8`; 0 blank `typical_min`.
- Full test suite passed: `22 passed in 0.92s`.
- Solving `2025-target` generated 5 itineraries; rank 1 covers 11 films.

## Full Venue-Pair Scope
- Total venues in `data/local/siff.sqlite`: 56.
- All unordered venue pairs: 1540.
- Pairs with at least one existing transfer row: 74.
- Pairs missing all transfer rows: 1466.
- Existing transfer mode counts:
  - bike: 74
  - metro: 64
  - taxi: 74
  - walk: 8
- A missing-only public-first run requires about 1466 public transit requests before retries/skips.
- Conditional walk/bike enrichment then costs `2 * short_public_pair_count`, where `short_public_pair_count` means public route `<= 30` minutes.
- Worst-case conditional public+walk+bike request volume is still about 4398 requests, but the expected count should be much lower because long public trips skip walk/bike.
- All 56 venues already have `amap_location`, so fresh route generation should not need venue geocoding unless overwritten.

## Implementation Findings
- Current `fill-transfer-routes` always requests transit first and can optionally request driving and bicycling for every input row.
- Current CLI does not support conditional bicycling based on transit duration.
- Current CLI does not expose explicit walking generation; walking rows currently appear when the transit endpoint has no transit route and `transit_route()` falls back to `walking_route()`.
- To follow the new rate-limit strategy exactly, add a staged script/CLI flow that:
  - writes public transit rows first;
  - writes an intermediate candidate CSV for pairs with public `<= 30`;
  - requests walk/bike only for that candidate CSV;
  - resumes from existing output rows after interruption.

## Full Generation Results
- Input files:
  - `data/generated/all-venue-transfer-pairs.csv`: 1540 all-venue pairs.
  - `data/generated/all-venue-missing-transfer-pairs.csv`: 1466 pairs missing all existing transfer rows.
- Public stage output:
  - `data/generated/all-venue-transfers.csv`: 1466 missing pairs covered by public/audit rows.
  - Public short pairs `<= 30`: 172.
  - Public long pairs `> 30`: 1294.
- Walk/bike stage:
  - Walk and bike were generated only for the 172 short public pairs.
  - Validation found 0 short pairs missing walk and 0 short pairs missing bike.
  - Validation found 0 walk/bike pairs outside the short-public set.
- Final generated missing-pair audit:
  - `data/generated/all-venue-transfers.csv`: 1797 rows, 1466 pairs, 0 blank `typical_min`.
  - Mode counts: metro 1247, unsupported 206, walk 172, bike 172.
- Complete all-pair audit:
  - `data/generated/all-venue-complete-transfers.csv`: 2017 rows, 1540 pairs, 0 blank `typical_min`.
  - Mode counts: metro 1311, unsupported 206, walk 180, bike 246, taxi 74.
- SQLite after import:
  - Imported 1591 supported rows from `data/generated/all-venue-transfers.csv`.
  - Supported mode counts: bike 246, metro 1311, taxi 74, walk 180.
  - Supported transfer coverage: 1385 of 1540 venue pairs.
  - Remaining 155 pairs are unsupported public routes over 30 minutes; they are represented in the complete audit CSV but skipped by SQLite import policy.
- Verification:
  - Full test suite passed: `23 passed in 0.97s`.
  - Solving `2025-target` generated 5 itineraries.
  - Rank 1 itinerary covers 11 films and reports medium risk.
