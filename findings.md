# Findings & Decisions

## Requirements
- The platform should support SIFF-style multi-day planning.
- The user provides fixed available dates.
- The user provides a fixed wishlist of films.
- The platform imports a film list and screening schedule.
- The platform uses venue-to-venue transport data to decide whether back-to-back screenings are feasible.
- The optimization goal is to maximize coverage of the wishlist across the selected dates.
- The selected architecture is Scheme B: SQLite storage plus OR-Tools CP-SAT optimization.

## Research Findings
- The current project directory `/Users/hedong/工具/siff-scheduler` contains existing SIFF source data files, including `2025/2025schedule.csv`, `2025/2025target.md`, `theatre-list.md`, and an xlsx file.
- The project directory has been initialized as a git repository on branch `main`.
- The important domain objects are films, venues, screenings, transfers, planning runs, wishlist items, generated itineraries, and itinerary screenings.
- The central feasibility check is:
  `previous.ends_at + previous_venue.exit_buffer_min + transfer.safe_min + next_venue.entry_buffer_min <= next.starts_at`.
- Current v1 implementation choices from user:
  - Use Homebrew Python and a project virtual environment.
  - Use `2025/2025schedule.csv` as the canonical schedule source because xlsx content is already in the CSV.
  - Use undirected venue transfer times.
  - Prefer metro; use taxi only when metro is unavailable or clearly unsuitable.
  - Use web search or Computer Use to research route times and sediment them into CSV.
  - Respect target file selected dates only.
- After the target file fix, all 14 target films match schedule titles under normalization; selected dates yield 46 target candidate screenings across 23 venues.
- Transport sedimentation now uses a 12:00 public-transit baseline rather than the current time or per-screening departure time.
- Apple Maps was used to validate the 12:00 workflow and spot-check `CMG融媒影城 -> 曹杨影城`: Apple Maps showed 48 minutes at Monday 12:00; the reproducible metro-network estimate gives 50 minutes.

## Technical Decisions
| Decision | Rationale |
|----------|-----------|
| Store canonical data in SQLite | Supports relational joins, migrations, local editing, and later API use without adding server complexity. |
| Use OR-Tools CP-SAT | Handles binary selection, pairwise conflicts, must-watch constraints, per-day limits, locked tickets, and weighted objectives cleanly. |
| Keep the transfer table capable of directed data | The schema can support direction-specific rows later if needed. |
| Default to `safe_min` for solver feasibility | The generated schedule should survive real SIFF conditions such as queues, crowds, and late exits. |
| Preserve `typical_min` for display and risk explanation | Users benefit from seeing both realistic planning time and normal-case travel time. |
| Return Top K itineraries | A single mathematical optimum is less useful than a small set of explainable alternatives. |
| Use undirected transfers for v1 | User explicitly wants venue A-B and B-A to share the same time. |
| Make CSV the canonical schedule source | The xlsx content has already been converted into the CSV. |
| Use Homebrew Python `.venv` | Keeps dependencies isolated and avoids system package management issues. |
| Use a reproducible metro-network estimate for v1 route data | The Apple Maps UI can be used for spot checks, but scripted accessibility extraction is blocked; a station graph makes the 69-row CSV auditable and repeatable. |

## Issues Encountered
| Issue | Resolution |
|-------|------------|
| No existing codebase or schema is available | Wrote a greenfield architecture and design document. |
| Existing source data files were discovered after git initialization | Leave them untracked unless the user explicitly wants them included in the repository history. |
| Apple Maps time setting should not use "now" | User clarified to use a neutral 12:00 baseline; route data is generated on that basis. |
| Apple Maps accessibility extraction was unavailable to shell automation | Used Computer Use for UI confirmation and a reproducible station graph for batch CSV generation. |

## Resources
- Design document: `/Users/hedong/工具/siff-scheduler/docs/superpowers/specs/2026-05-31-siff-scheduler-design.md`
- Planning files:
  - `/Users/hedong/工具/siff-scheduler/task_plan.md`
  - `/Users/hedong/工具/siff-scheduler/findings.md`
  - `/Users/hedong/工具/siff-scheduler/progress.md`
- Existing source data files:
  - `/Users/hedong/工具/siff-scheduler/2025/2025schedule.csv`
  - `/Users/hedong/工具/siff-scheduler/2025/2025target.md`
  - `/Users/hedong/工具/siff-scheduler/theatre-list.md`

## Visual/Browser Findings
- Computer Use confirmed Apple Maps can open public transit routes and that the route timing control can be set to Monday 12:00.
- Web search was used for current Apple Maps URL behavior references; final transport CSV does not call a routing API.
