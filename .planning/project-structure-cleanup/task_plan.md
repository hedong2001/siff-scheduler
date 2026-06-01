# Task Plan: SIFF Scheduler v1 Implementation

## Goal
Implement a Python CLI SIFF scheduler that imports 2025 CSV data, stores it in SQLite, exports target transfer pairs, and solves multi-day itineraries with OR-Tools CP-SAT.

## Current Phase
Phase 9

## Phases

### Phase 1: Requirements & Discovery
- [x] Capture user goal: multi-day planning for fixed dates and fixed wishlist.
- [x] Identify selected approach: SQLite plus OR-Tools CP-SAT.
- [x] Note repository context: project directory now contains existing SIFF data files and has been initialized as a git repository.
- **Status:** complete

### Phase 2: Planning File Setup
- [x] Create task_plan.md.
- [x] Create findings.md.
- [x] Create progress.md.
- **Status:** complete

### Phase 3: Design Document
- [x] Create docs/specs/2026-05-31-siff-scheduler-design.md.
- [x] Cover data schema, optimization model, import flow, output model, and first-version scope.
- **Status:** complete

### Phase 4: Review & Verification
- [x] Review files for placeholders and internal consistency.
- [x] Verify created files exist.
- [x] Initialize git repository on branch `main`.
- **Status:** complete

### Phase 5: Delivery
- [x] Summarize created files and notable decisions to the user.
- [x] Mention that existing source data files were left untracked.
- [x] Create initial git commit for planning and design files.
- **Status:** complete

### Phase 6: CLI & Data Layer
- [x] Create Homebrew Python virtual environment.
- [x] Add package structure, requirements, schema, and CLI commands.
- [x] Implement venue, screening, and target import.
- **Status:** complete

### Phase 7: Solver & Output
- [x] Implement transfer-pair export.
- [x] Implement CP-SAT itinerary solver.
- [x] Implement itinerary display and explanations.
- **Status:** complete

### Phase 8: Tests & Verification
- [x] Add unit and integration tests.
- [x] Run tests in `.venv`.
- [x] Run 2025 end-to-end import and solve flow.
- [x] Research and fill real route times in `data/generated/2025-target-transfers.csv`.
- **Status:** complete

### Phase 9: Route Calibration & User Plan Validation
- [x] Calibrate Amap venue locations with POI search and fixed hints for sensitive venues such as 上海影城SHO.
- [x] Regenerate route data with POI-calibrated locations and 2026-06-01 12:00 departure timing.
- [x] Add solver support for public-transit mode restrictions with specific taxi-allowed venue pairs.
- [x] Validate the user's 13/13 plan under public transit plus two confirmed taxi exceptions.
- [x] Export all 13/13 itineraries under that rule.
- **Status:** complete

## Key Questions
1. What is the planning objective?
   - Maximize coverage of a fixed wishlist across fixed SIFF dates.
2. What optimization approach is selected?
   - Scheme B: CP-SAT constraint optimization with SQLite-backed data.
3. What should first-version output include?
   - Top K feasible itineraries, daily schedules, transfer risk, covered films, and uncovered reasons.

## Decisions Made
| Decision | Rationale |
|----------|-----------|
| Use SQLite as the primary local data store | Lightweight, inspectable, easy to migrate, and enough for film festival scale. |
| Use OR-Tools CP-SAT as the optimizer | The problem is naturally a binary selection problem with conflict constraints and weighted objectives. |
| Model each screening as a binary variable | This maps directly to choosing or not choosing each candidate screening. |
| Treat transfers as directed venue-to-venue edges | Travel time and reliability can differ by direction. |
| Use safe transfer minutes for feasibility | Festival scheduling should optimize for real-world viability, not theoretical fastest routes. |
| Generate conflict constraints before solving | Time and travel conflicts become explicit pairwise constraints in CP-SAT. |
| Use Homebrew Python with a project `.venv` | Avoid global/system pip changes and keep dependencies local. |
| Treat first-version transfers as undirected | User prefers A-B and B-A to share the same travel time for simpler maintenance. |
| Prefer metro transfers over taxi | Traffic data should prioritize metro and only fall back to taxi when metro is unavailable or unsuitable. |
| Allow taxi on explicitly confirmed venue pairs | The user's 13/13 plan uses taxi for 沪北电影院 -> 上海影城SHO and 黄浦剧场 -> 上海百丽宫影城（万象城店） while keeping other transfers public-transit only. |

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|
| Initial `git log` failed because project directory was not a git repository | 1 | Initialized a git repository and renamed the default branch to `main`. |
| Amap geocoding misread several schedule-only venue names without addresses | 1 | Added venue geocode hints for五角场万达、沪北电影院、艺海剧院、寰映久光中心 and regenerated transfers. |
| Amap transit API hit QPS limit during batch fill | 1 | Added retry/backoff handling for `10021` responses. |

## Notes
- The design intentionally excludes UI implementation details.
- The first implementation should prioritize correctness and explainability over advanced preference tuning.
- `data/source/2025/2025schedule.csv` is the canonical schedule source; xlsx content is already represented there.
