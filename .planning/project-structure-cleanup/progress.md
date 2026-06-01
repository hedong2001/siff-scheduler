# Progress Log

## Session: 2026-05-31

### Phase 1: Requirements & Discovery
- **Status:** complete
- **Started:** 2026-05-31
- Actions taken:
  - Confirmed user goal: build a SIFF scheduling platform.
  - Confirmed specific planning mode: fixed dates plus fixed wishlist, maximize wishlist coverage.
  - Discussed and selected Scheme B: SQLite plus OR-Tools CP-SAT.
  - Checked project context and found an empty non-git directory.
- Files created/modified:
  - None during discovery.

### Phase 2: Planning File Setup
- **Status:** complete
- Actions taken:
  - Initialized persistent planning files using the planning-with-files pattern.
  - Captured requirements, decisions, and known constraints.
- Files created/modified:
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/task_plan.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/findings.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/progress.md`

### Phase 3: Design Document
- **Status:** complete
- Actions taken:
  - Created the SIFF scheduler design document.
  - Documented the product goal, data model, CP-SAT variables, constraints, objective function, import flow, output model, and first-version boundaries.
- Files created/modified:
  - `/Users/hedong/工具/siff-scheduler/docs/specs/2026-05-31-siff-scheduler-design.md`

### Phase 4: Review & Verification
- **Status:** complete
- Actions taken:
  - Reviewed generated files for placeholders, contradictions, and missing sections.
  - Initialized a git repository.
  - Renamed the default branch to `main`.
  - Discovered existing SIFF source data files and decided not to include them in the initial docs commit.
- Files created/modified:
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/task_plan.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/findings.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/progress.md`

### Phase 5: Delivery
- **Status:** complete
- Actions taken:
  - Created initial git commit for planning files and design document.
  - Left existing SIFF source data files untracked.
- Files created/modified:
  - Git commit includes:
    - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/task_plan.md`
    - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/findings.md`
    - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/progress.md`
    - `/Users/hedong/工具/siff-scheduler/docs/specs/2026-05-31-siff-scheduler-design.md`

## Test Results
| Test | Input | Expected | Actual | Status |
|------|-------|----------|--------|--------|
| File creation check | List expected planning and design files | All files exist | All expected files exist | Pass |
| Placeholder scan | Search for TBD/TODO/placeholders | No unresolved placeholders | No unresolved placeholders in active planning/design text | Pass |
| Unit/integration tests | `.venv/bin/python -m pytest` | All tests pass | 6 passed in 0.61s | Pass |
| 2025 CLI smoke test | Import venues/screenings, create plan, export pairs, solve | Commands complete | 69 transfer pairs exported; 5 conservative itineraries generated | Pass |
| Pair-specific taxi override tests | `.venv/bin/python -m pytest` | All tests pass | 7 passed in 0.39s | Pass |
| 13/13 itinerary enumeration | Public transit plus two taxi exceptions | Count all complete plans | 19 exact 13/13 combinations | Pass |

## Error Log
| Timestamp | Error | Attempt | Resolution |
|-----------|-------|---------|------------|
| 2026-05-31 | `git log` failed because project directory was not a git repository | 1 | Initialized git repository and renamed branch to `main`. |

## 5-Question Reboot Check
| Question | Answer |
|----------|--------|
| Where am I? | Phase 5: Delivery complete |
| Where am I going? | Hand off the design document and git status summary to the user. |
| What's the goal? | Create a durable design document for the SIFF scheduler using SQLite and OR-Tools CP-SAT. |
| What have I learned? | The user wants fixed-date multi-day planning to maximize coverage of a fixed film wishlist. |
| What have I done? | Created planning files, the design document, initialized git, and made the initial docs commit. |

## Session: 2026-06-01

### Phase 6: CLI & Data Layer
- **Status:** complete
- **Started:** 2026-06-01
- Actions taken:
  - Switched from planning to execution.
  - Re-read planning files and confirmed git worktree is clean.
  - Updated plan for v1 CLI implementation.
  - Created `.venv` with Homebrew Python.
  - Installed OR-Tools and pytest into `.venv`.
  - Added Python package, CLI, SQLite schema, importers, transfer utilities, solver, and tests.
- Files created/modified:
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/task_plan.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/findings.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/progress.md`
  - `/Users/hedong/工具/siff-scheduler/.gitignore`
  - `/Users/hedong/工具/siff-scheduler/requirements.txt`
  - `/Users/hedong/工具/siff-scheduler/siff_scheduler/`
  - `/Users/hedong/工具/siff-scheduler/tests/`

### Phase 7: Solver & Output
- **Status:** complete
- Actions taken:
  - Implemented CP-SAT itinerary generation.
  - Implemented transfer pair export.
  - Implemented markdown itinerary display.
  - Ran 2025 import/create-plan/export-pairs/solve flow.
  - Generated `/Users/hedong/工具/siff-scheduler/data/generated/2025-target-transfer-pairs.csv` with 69 undirected venue pairs needing route research.
- Files created/modified:
  - `/Users/hedong/工具/siff-scheduler/data/generated/2025-target-transfer-pairs.csv`

### Phase 8: Tests & Verification
- **Status:** complete
- Actions taken:
  - Ran pytest successfully once.
  - Ran CLI end-to-end with no cross-venue transfers imported; solver generated 5 conservative itineraries.
  - Re-ran pytest after cleanup; all tests passed in 0.61s.
  - Added README with setup and smoke-flow commands.
  - Added Amap Web Service route filling for transfer CSVs.
  - Generated `/Users/hedong/工具/siff-scheduler/data/generated/2025-target-transfers.csv` with 69 filled transfer routes.
  - Imported the filled transfer CSV into SQLite and re-ran solve; 5 itineraries generated.
- Files created/modified:
  - Runtime SQLite database at `/Users/hedong/工具/siff-scheduler/data/local/siff.sqlite` ignored by git.
  - `/Users/hedong/工具/siff-scheduler/README.md`
  - `/Users/hedong/工具/siff-scheduler/siff_scheduler/amap.py`
  - `/Users/hedong/工具/siff-scheduler/siff_scheduler/__main__.py`
  - `/Users/hedong/工具/siff-scheduler/data/generated/2025-target-transfers.csv`

### Phase 9: Route Calibration & User Plan Validation
- **Status:** complete
- Actions taken:
  - Calibrated venue routing with Amap POI locations, including a fixed 上海影城SHO coordinate.
  - Regenerated transfer routes with POI-calibrated locations for route date `2026-06-01` and route time `12:00`.
  - Added solver support for mode restrictions plus specific taxi-allowed venue pairs.
  - Confirmed pure public transit (`metro,mixed,walk`) produces 0 complete 13/13 itineraries for `2025-target-no-0622-no-apollo`.
  - Confirmed public transit plus two taxi exceptions (`沪北电影院 -> 上海影城SHO`, `黄浦剧场 -> 上海百丽宫影城（万象城店）`) produces exactly 19 complete 13/13 itineraries.
  - Verified the user's screenshot plan appears as itinerary #6 under those rules.
- Files created/modified:
  - `/Users/hedong/工具/siff-scheduler/siff_scheduler/solver.py`
  - `/Users/hedong/工具/siff-scheduler/siff_scheduler/transfers.py`
  - `/Users/hedong/工具/siff-scheduler/siff_scheduler/__main__.py`
  - `/Users/hedong/工具/siff-scheduler/tests/test_transfers_solver.py`
  - `/Users/hedong/工具/siff-scheduler/data/generated/2025-target-no-0622-no-apollo-public-transit-2taxi-13of13.md`
  - `/Users/hedong/工具/siff-scheduler/data/user-plan-public-transit-with-2-taxi-edges.md`
