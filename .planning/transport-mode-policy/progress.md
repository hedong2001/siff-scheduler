# Progress Log: Transport Mode Policy

## Session: 2026-06-02

### Phase 1: Inspect Current Solver And Transfer Data
- **Status:** complete
- Actions taken:
  - Located solver outputs in `data/local/siff.sqlite`.
  - Confirmed latest itinerary generation time and rank 1 full coverage.
  - Expanded rank 1 transfers and compared taxi segments to metro/walk/bike alternatives.
  - Checked local transfer mode counts.
- Files inspected:
  - `README.md`
  - `siff_scheduler/solver.py`
  - `siff_scheduler/transfers.py`
  - `siff_scheduler/web.py`
  - `data/local/siff.sqlite`

### Phase 2: Update Solver Transfer Preference
- **Status:** complete
- Actions taken:
  - Updated transfer preference ordering to prefer metro, walk, bike, taxi when solver asks for mode priority.
  - Added transfer penalties to daily path scoring.
  - Added regression tests for preferring metro over faster taxi when feasible and for preferring public transfer paths for equal coverage.
- Files modified:
  - `siff_scheduler/transfers.py`
  - `siff_scheduler/solver.py`
  - `tests/test_transfers_solver.py`

### Phase 3: Remove Mixed Mode Support
- **Status:** complete
- Actions taken:
  - Removed mixed from supported mode priority and solver scoring.
  - Changed `import_transfers()` to skip unsupported modes.
  - Changed Amap transit route handling to skip bus-only transit routes instead of returning mixed.
  - Updated CLI help, README command examples, web mapping, and historical design note.
  - Deleted 10 mixed rows from local SQLite.
  - Verified no dangling transfer references after local database cleanup.
- Files modified:
  - `README.md`
  - `docs/superpowers/specs/2026-05-31-siff-scheduler-design.md`
  - `siff_scheduler/__main__.py`
  - `siff_scheduler/amap.py`
  - `siff_scheduler/transfers.py`
  - `siff_scheduler/solver.py`
  - `siff_scheduler/web.py`
  - `tests/test_amap_locations.py`
  - `tests/test_transfers_solver.py`

### Phase 4: Simplify UI Transport Selection
- **Status:** complete
- Actions taken:
  - Updated UI transport selector from public/bike/driving to metro/bike/taxi.
  - Changed default selection to metro.
  - Changed backend transport parsing to always include walk.
  - Kept compatibility with old public/driving request values in backend mapping.
  - Updated web tests to cover new UI labels and implicit walk behavior.
- Files modified:
  - `siff_scheduler/templates/plan_detail.html`
  - `siff_scheduler/web.py`
  - `siff_scheduler/static/app.js`
  - `tests/test_web.py`

## Test Results
| Test | Expected | Actual | Status |
|------|----------|--------|--------|
| `pytest tests/test_web.py tests/test_transfers_solver.py` | Relevant regression tests pass | 15 passed in 0.80s | Pass |
| `.venv/bin/python -m pytest` | Full suite passes | 22 passed in 0.82s | Pass |
| Temporary DB solve for `2025-target` | Full coverage preserved, no mixed | 11/11, metro 4 / walk 2 / taxi 2 | Pass |
| SQLite mixed cleanup check | No mixed rows remain | modes are bike, metro, taxi, walk | Pass |

## Current State
- Planning work is complete.
- Code changes are ready for git commit.
- Local SQLite cleanup is complete but not tracked by git because `data/local/` is ignored.

## Recent Commit Planning Audit
- Checked recent commits with `git log --oneline -n 8`.
- Checked planning-related commit history with `git log -n 8 --name-only --pretty=format:'%h %s' -- .planning`.
- Result: the most recent code commits did not each include `.planning` updates.
- Last planning-related commit found: `a32f960 docs(planning): update UI wishlist phase tracking to Phase 5`.
- Earlier planning commit found: `c56d160 新增ui设计，优化plan`.
- This current change set adds `.planning/transport-mode-policy` so the transport-mode work is recorded before commit.
