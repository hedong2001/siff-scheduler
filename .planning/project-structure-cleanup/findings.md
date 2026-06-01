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
- The current project directory `/Users/hedong/工具/siff-scheduler` contains existing SIFF source data files, including `data/source/2025/2025schedule.csv`, `data/source/2025/2025target.md`, `data/source/theatre-list.md`, and an xlsx file.
- The project directory has been initialized as a git repository on branch `main`.
- The important domain objects are films, venues, screenings, transfers, planning runs, wishlist items, generated itineraries, and itinerary screenings.
- The central feasibility check is:
  `previous.ends_at + previous_venue.exit_buffer_min + transfer.safe_min + next_venue.entry_buffer_min <= next.starts_at`.
- Current v1 implementation choices from user:
  - Use Homebrew Python and a project virtual environment.
  - Use `data/source/2025/2025schedule.csv` as the canonical schedule source because xlsx content is already in the CSV.
  - Use undirected venue transfer times.
  - Prefer metro; use taxi only when metro is unavailable or clearly unsuitable.
  - Use web search or Computer Use to research route times and sediment them into CSV.
  - Respect target file selected dates only.
- After the target file fix, all 14 target films match schedule titles under normalization; selected dates yield 46 target candidate screenings across 23 venues.
- Amap-generated transfer times in `data/generated/2025-target-transfers.csv` were generated without a fixed `date` or `time` parameter, so they are baseline route estimates rather than per-screening departure estimates. The CLI supports `--route-date` and `--route-time` for explicit departure-window reruns.
- After POI calibration and rerunning Amap at route date `2026-06-01`, route time `12:00`, pure public transit (`metro,mixed,walk`) has 0 complete 13/13 itineraries for `2025-target-no-0622-no-apollo`.
- The user's revised 13/13 plan becomes valid when exactly two venue pairs allow taxi: `沪北电影院 -> 上海影城SHO` and `黄浦剧场 -> 上海百丽宫影城（万象城店）`.
- Under the public-transit plus two taxi exceptions rule, exact enumeration finds 19 complete 13/13 itineraries; the user's screenshot plan is itinerary #6 in the exported markdown.

## Technical Decisions
| Decision | Rationale |
|----------|-----------|
| Store canonical data in SQLite | Supports relational joins, migrations, local editing, and later API use without adding server complexity. |
| Use OR-Tools CP-SAT | Handles binary selection, pairwise conflicts, must-watch constraints, per-day limits, locked tickets, and weighted objectives cleanly. |
| Keep transport data directed | Venue A to B can differ from B to A because of station exits, road direction, transfer friction, and taxi availability. |
| Default to `safe_min` for solver feasibility | The generated schedule should survive real SIFF conditions such as queues, crowds, and late exits. |
| Preserve `typical_min` for display and risk explanation | Users benefit from seeing both realistic planning time and normal-case travel time. |
| Return Top K itineraries | A single mathematical optimum is less useful than a small set of explainable alternatives. |
| Use undirected transfers for v1 | User explicitly wants venue A-B and B-A to share the same time. |
| Make CSV the canonical schedule source | The xlsx content has already been converted into the CSV. |
| Use Homebrew Python `.venv` | Keeps dependencies isolated and avoids system package management issues. |
| Keep Amap API keys out of files | The route filler reads `--amap-key` or `AMAP_KEY` and does not persist secrets. |
| Support pair-specific taxi exceptions | This preserves the user's public-transit preference while modeling the two transfers they actually planned by taxi. |

## Issues Encountered
| Issue | Resolution |
|-------|------------|
| No existing codebase or schema is available | Wrote a greenfield architecture and design document. |
| Existing source data files were discovered after git initialization | Leave them untracked unless the user explicitly wants them included in the repository history. |

## Resources
- Design document: `/Users/hedong/工具/siff-scheduler/docs/specs/2026-05-31-siff-scheduler-design.md`
- Planning files:
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/task_plan.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/findings.md`
  - `/Users/hedong/工具/siff-scheduler/.planning/project-structure-cleanup/progress.md`
- Existing source data files:
  - `/Users/hedong/工具/siff-scheduler/data/source/2025/2025schedule.csv`
  - `/Users/hedong/工具/siff-scheduler/data/source/2025/2025target.md`
  - `/Users/hedong/工具/siff-scheduler/data/source/theatre-list.md`

## Visual/Browser Findings
- No browser or image inspection was used for this task.
