# Findings & Decisions: Wishlist UI

## Requirements
- Add a UI to the existing SIFF Scheduler project.
- The frontend should edit only:
  - planning run wishlist / film list
  - selected planning dates
  - wishlist priority
- All other data should be display-only:
  - imported films and screenings
  - venues
  - transfers
  - solver output / itineraries
- UI edits should write directly to SQLite tables, primarily `planning_runs` and `wishlist_items`.
- The existing CLI and solver behavior should remain usable.

## Research Findings
- The current project is a compact Python package with SQLite persistence, OR-Tools solving, and pytest coverage.
- Existing key modules:
  - `siff_scheduler/db.py`: schema and SQLite connection helpers.
  - `siff_scheduler/importers.py`: target file and source schedule import logic.
  - `siff_scheduler/solver.py`: plan solving and itinerary markdown rendering.
  - `siff_scheduler/transfers.py`: transfer import/export and route selection.
  - `siff_scheduler/__main__.py`: CLI command wiring.
- Existing tests pass: `9 passed in 0.72s`.
- `wishlist_items.priority` and `wishlist_items.must_watch` already exist in the schema, but current target import defaults them.
- `planning_runs.selected_dates_json` already stores selected dates as JSON, so the UI can update it directly.
- There is no current web framework dependency or frontend build system.

## Technical Decisions
| Decision | Rationale |
|----------|-----------|
| Use direct SQLite writes for UI save actions | Matches user preference and avoids target markdown synchronization complexity. |
| Keep imported schedule/venue/transfer data read-only | Keeps the UI focused and avoids accidental corruption of source data. |
| Prefer Flask + Jinja + minimal JavaScript | Fits a local Python app and avoids introducing a full frontend toolchain for a small operational UI. |
| Add UI code as a separate module | Keeps CLI behavior stable and reduces risk to existing commands. |
| Expose the UI through `siff_scheduler web` | This reuses the current package entry point and avoids adding a second executable. |
| Use server-side validation for names, dates, wishlist rows, duplicates, and priority range | Form data writes directly to SQLite, so validation must not rely on JavaScript. |
| Show empty/missing data states in templates rather than failing routes | Local setup often starts with an empty or partially imported database. |
| Keep solver errors visible on the plan page via flash messages | Infeasible or missing-transfer cases should be recoverable without leaving the editor. |

## Phase 2 Architecture Notes
- Stack: Flask, Jinja, static CSS, and a small vanilla JavaScript file.
- Pages:
  - `/plans`: plan list plus read-only database coverage counts.
  - `/plans/new`: create a planning run from available screening dates and film titles.
  - `/plans/<id>`: edit dates, max movies per day, wishlist titles, and priorities; view read-only screenings and itineraries.
  - `/plans/<id>/solve`: POST-only solve trigger.
  - `/films/search`: JSON endpoint for film title suggestions.
- Write boundary:
  - Allowed writes: `planning_runs`, `wishlist_items`, and solver-generated `itineraries` / `itinerary_screenings`.
  - Read-only: `films`, `screenings`, `venues`, and `transfers`.
- UI states:
  - Empty DB: show import guidance and disable date-driven planning affordances.
  - Missing screenings: show a no-screenings message for wishlist films with no candidate dates.
  - Invalid wishlist selections: reject duplicate normalized titles and out-of-range priorities.
  - Solver errors: flash the solver exception and keep the current editable plan visible.

## Issues Encountered
| Issue | Resolution |
|-------|------------|

## Resources
- `/Users/hedong/工具/siff-scheduler/siff_scheduler/db.py`
- `/Users/hedong/工具/siff-scheduler/siff_scheduler/solver.py`
- `/Users/hedong/工具/siff-scheduler/siff_scheduler/importers.py`
- `/Users/hedong/工具/siff-scheduler/tests`
- `/Users/hedong/工具/siff-scheduler/README.md`

## Visual/Browser Findings
- Browser companion was offered for UI design discussion; user declined.
