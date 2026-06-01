# Task Plan: Wishlist UI

## Goal
Add a local web UI for SIFF Scheduler that lets the user edit planning runs, selected dates, wishlist films, and priorities in SQLite, while keeping screenings, venues, transfers, solver results, and itinerary details read-only.

## Current Phase
Phase 1

## Phases

### Phase 1: Requirements & Scope Lock
- [x] Confirm UI scope: edit only wishlist-related planning data.
- [x] Confirm persistence target: write directly to SQLite.
- [x] Confirm non-goals: no venue, screening, transfer, traffic, migration, or taxi-route improvements in this UI pass.
- [x] Capture design direction and constraints in findings.md.
- **Status:** complete

### Phase 2: Architecture & UX Plan
- [ ] Choose the lightest web stack that fits the existing Python CLI.
- [ ] Define route/page map.
- [ ] Define database read/write boundaries.
- [ ] Define UI states for empty DB, missing screenings, invalid wishlist selections, and solver errors.
- **Status:** pending

### Phase 3: Backend Implementation
- [ ] Add a web app module without disrupting the existing CLI.
- [ ] Add routes for plan list, plan detail, plan create, plan update, and solve trigger.
- [ ] Add small query/helper functions for plan summaries, film lookup, available dates, and itinerary display.
- [ ] Add validation for plan name, selected dates, duplicate films, and priority values.
- **Status:** pending

### Phase 4: Frontend Implementation
- [ ] Build a focused local-app layout for repeated planning work.
- [ ] Implement plan list, plan editor, read-only data views, and itinerary display.
- [ ] Add lightweight client-side behavior for adding/removing wishlist rows and priority selection.
- [ ] Keep the UI dense, readable, and operational rather than marketing-like.
- **Status:** pending

### Phase 5: Tests & Verification
- [ ] Add route-level tests for creating/updating plans and triggering solve.
- [ ] Run the full pytest suite.
- [ ] Start the local dev server and verify the UI in browser if implementation proceeds.
- [ ] Document how to run the UI in README.
- **Status:** pending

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

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|

## Notes
- Keep the UI as a local operations tool, not a landing page.
- Reuse existing solver/import/database modules where possible.
- Avoid broad refactors outside the UI path.
