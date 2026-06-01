# Task Plan: Wishlist UI

## Goal
Add a local web UI for SIFF Scheduler that lets the user edit planning runs, selected dates, wishlist films, and priorities in SQLite, while keeping screenings, venues, transfers, solver results, and itinerary details read-only.

## Current Phase
Phase 5

## Phases

### Phase 1: Requirements & Scope Lock
- [x] Confirm UI scope: edit only wishlist-related planning data.
- [x] Confirm persistence target: write directly to SQLite.
- [x] Confirm non-goals: no venue, screening, transfer, traffic, migration, or taxi-route improvements in this UI pass.
- [x] Capture design direction and constraints in findings.md.
- **Status:** complete

### Phase 2: Architecture & UX Plan
- [x] Choose the lightest web stack that fits the existing Python CLI.
- [x] Define route/page map.
- [x] Define database read/write boundaries.
- [x] Define UI states for empty DB, missing screenings, invalid wishlist selections, and solver errors.
- **Status:** complete

### Phase 3: Backend Implementation
- [x] Add a web app module without disrupting the existing CLI.
- [x] Add routes for plan list, plan detail, plan create, plan update, and solve trigger.
- [x] Add small query/helper functions for plan summaries, film lookup, available dates, and itinerary display.
- [x] Add validation for plan name, selected dates, duplicate films, and priority values.
- **Status:** complete

### Phase 4: Frontend Implementation
- [x] Build a focused local-app layout for repeated planning work.
- [x] Implement plan list, plan editor, read-only data views, and itinerary display.
- [x] Add lightweight client-side behavior for adding/removing wishlist rows and priority selection.
- [x] Keep the UI dense, readable, and operational rather than marketing-like.
- **Status:** complete

### Phase 5: Tests & Verification
- [x] Add route-level tests for creating/updating plans and triggering solve.
- [x] Run the full pytest suite.
- [x] Start the local dev server and verify the UI in browser if implementation proceeds.
- [x] Document how to run the UI in README.
- **Status:** complete

## Key Questions
1. Which web stack should be used? Current recommendation: Flask with server-rendered templates and minimal JavaScript.
2. Should the UI expose `must_watch`? Current scope says priority only, so leave `must_watch` hidden for first pass unless requested.
3. Should plan creation require at least one date and one wishlist film? Current recommendation: yes, with clear validation.

## Decisions Made
| Decision | Rationale |
|----------|-----------|
| UI edits direct SQLite planning data | User selected option A; this avoids editing target markdown files and keeps UI changes immediately usable by the solver. |
| Editing scope is limited to plan dates, wishlist films, and priorities | User explicitly wants other domains to be display-only. |
| Do not prioritize transfer-direction, Amap retry, taxi-time, or schema migration work in this pass | User marked those as unnecessary for now. |
| Prefer a local web UI over a full SPA | Existing project is Python CLI + SQLite; server-rendered pages minimize new moving parts. |
| Use Flask with Jinja templates and a tiny static JS file | This keeps the UI local, testable with Flask's test client, and aligned with the existing Python CLI package. |
| Route map is `/plans`, `/plans/new`, `/plans/<id>`, `/plans/<id>/solve`, and `/films/search` | The UI centers on planning runs while leaving imported data read-only. |
| Updating a plan invalidates previous itineraries | Solver output depends on dates, wishlist, and priorities, so stale itineraries should be removed after direct SQLite edits. |
| Unmatched wishlist titles are allowed but highlighted | Existing imports support unmatched titles; the UI should preserve intent while showing users what the solver cannot cover. |

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|

## Notes
- Keep the UI as a local operations tool, not a landing page.
- Reuse existing solver/import/database modules where possible.
- Avoid broad refactors outside the UI path.
