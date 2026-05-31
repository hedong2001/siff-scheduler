# Task Plan: SIFF Scheduler Design

## Goal
Create a durable design document for a SIFF multi-day film festival scheduler that uses SQLite for data storage and OR-Tools CP-SAT for itinerary optimization.

## Current Phase
Phase 5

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
- [x] Create docs/superpowers/specs/2026-05-31-siff-scheduler-design.md.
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

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|
| Initial `git log` failed because project directory was not a git repository | 1 | Initialized a git repository and renamed the default branch to `main`. |

## Notes
- The design intentionally excludes UI implementation details.
- The first implementation should prioritize correctness and explainability over advanced preference tuning.
- Initial commit should include only newly created planning/design files unless the user asks to track existing SIFF source data.
