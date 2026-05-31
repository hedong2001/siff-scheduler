# SIFF Scheduler Design

## 1. Goal

Build a SIFF-style multi-day scheduling platform. The user imports a film list and screening schedule, selects fixed festival dates and a fixed wishlist, and the system generates feasible itineraries that maximize coverage of the wishlist while respecting screening times, venue transfer time, per-day limits, and user preferences.

The selected architecture is:

- SQLite for durable local storage.
- OR-Tools CP-SAT for itinerary optimization.
- Application code for import, normalization, conflict generation, solver execution, and result explanation.

## 2. First-Version Scope

The first version should support:

- Importing films, venues, screenings, and venue-to-venue transfers.
- Creating a planning run with selected dates and wishlist films.
- Assigning priorities and must-watch flags to wishlist films.
- Solving for Top K feasible itineraries.
- Explaining covered films, uncovered films, transfer risk, and schedule density.

The first version should not require:

- Real-time ticket inventory.
- User accounts.
- Collaborative planning.
- Live map routing.
- Full web UI polish.

Those features can be added after the solver and data model are reliable.

## 3. Domain Model

### 3.1 Films

`films` stores canonical film metadata.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| title | text not null | Display title. |
| original_title | text | Optional original-language title. |
| year | integer | Optional. |
| director | text | Optional. |
| duration_min | integer | Used to validate imported screening end times if needed. |
| country | text | Optional. |
| notes | text | User or import notes. |

### 3.2 Venues

`venues` stores theater and location data.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| name | text not null unique | Theater name. |
| address | text | Optional. |
| district | text | Optional. |
| lat | real | Optional location coordinate. |
| lng | real | Optional location coordinate. |
| nearest_metro | text | Optional. |
| entry_buffer_min | integer not null default 10 | Time to arrive before showtime. |
| exit_buffer_min | integer not null default 8 | Time to leave after credits, crowd, restroom, or ticket checks. |
| notes | text | Practical venue notes. |

### 3.3 Screenings

`screenings` stores each scheduled screening.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| film_id | integer not null | References `films.id`. |
| venue_id | integer not null | References `venues.id`. |
| starts_at | text not null | ISO timestamp with timezone or local festival time. |
| ends_at | text not null | ISO timestamp. |
| screening_date | text not null | Local date, denormalized for filtering. |
| hall | text | Optional auditorium. |
| language | text | Optional. |
| subtitles | text | Optional. |
| source_ref | text | Import source ID or URL. |
| ticket_status | text | `unknown`, `available`, `sold_out`, `owned`, `blocked`. |
| notes | text | Optional. |

Important indexes:

- `screenings(film_id)`
- `screenings(venue_id)`
- `screenings(screening_date)`
- `screenings(starts_at)`

### 3.4 Transfers

`transfers` stores directed venue-to-venue travel estimates.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| from_venue_id | integer not null | References `venues.id`. |
| to_venue_id | integer not null | References `venues.id`. |
| mode | text not null | `metro`, `taxi`, `walk`, `bike`, `mixed`. |
| typical_min | integer not null | Normal-case duration. |
| safe_min | integer not null | Conservative duration used by the solver. |
| walk_min | integer | Optional total walking time. |
| transfers_count | integer | Transit transfer count. |
| reliability | text not null default 'medium' | `high`, `medium`, `low`. |
| route_summary | text | Human-readable route. |
| notes | text | Practical warnings. |
| last_verified_at | text | Optional timestamp. |

Uniqueness rule:

- `(from_venue_id, to_venue_id, mode)` should be unique.

The solver should use the best eligible transfer for feasibility. The first version can define "best" as the minimum `safe_min`, optionally filtered by allowed modes.

### 3.5 Planning Runs

`planning_runs` stores one optimization request.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| name | text not null | User-facing run name. |
| selected_dates_json | text not null | JSON array of local dates. |
| max_movies_per_day | integer not null default 4 | Daily cap. |
| min_meal_break_min | integer not null default 0 | Optional first-version soft constraint. |
| allowed_modes_json | text | JSON array of transfer modes. |
| use_safe_transfer | integer not null default 1 | First version should use safe transfer. |
| created_at | text not null | Timestamp. |

### 3.6 Wishlist Items

`wishlist_items` stores the films the user wants to cover in a specific planning run.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| planning_run_id | integer not null | References `planning_runs.id`. |
| film_id | integer not null | References `films.id`. |
| priority | integer not null default 3 | Suggested range 1 to 5. |
| must_watch | integer not null default 0 | 1 means required if feasible, or heavily rewarded depending on solve mode. |
| notes | text | Optional. |

Uniqueness rule:

- `(planning_run_id, film_id)` should be unique.

### 3.7 Itineraries

`itineraries` stores generated solver outputs.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| planning_run_id | integer not null | References `planning_runs.id`. |
| rank | integer not null | 1 is best. |
| score | integer not null | Solver objective value. |
| covered_count | integer not null | Number of wishlist films covered. |
| priority_score | integer not null | Sum of covered priorities. |
| risk_level | text not null | `low`, `medium`, `high`. |
| summary_json | text | Cached explanation payload. |
| created_at | text not null | Timestamp. |

### 3.8 Itinerary Screenings

`itinerary_screenings` stores selected screenings in display order.

| Column | Type | Notes |
|--------|------|-------|
| id | integer primary key | Internal ID. |
| itinerary_id | integer not null | References `itineraries.id`. |
| screening_id | integer not null | References `screenings.id`. |
| day_order | integer not null | Order of selected date. |
| sequence_order | integer not null | Order within day. |
| incoming_transfer_id | integer | Transfer used from previous screening, if any. |
| incoming_slack_min | integer | Time buffer after travel and venue buffers. |
| incoming_risk | text | `none`, `low`, `medium`, `high`. |

## 4. CP-SAT Optimization Model

### 4.1 Candidate Generation

Before calling the solver, application code filters screenings:

1. Screening date is in `planning_runs.selected_dates_json`.
2. Film is in `wishlist_items` for the planning run.
3. Ticket status is not `sold_out` or `blocked`, unless the user explicitly allows it.
4. Screening has valid `starts_at`, `ends_at`, `film_id`, and `venue_id`.

The result is the candidate screening set `S`.

### 4.2 Decision Variables

Create one Boolean variable per candidate screening:

```text
x_s = 1 if screening s is selected, else 0
```

Create one Boolean coverage variable per wishlist film:

```text
y_f = 1 if any selected screening covers film f, else 0
```

Link coverage to screenings:

```text
y_f <= sum(x_s for screenings of film f)
sum(x_s for screenings of film f) <= y_f * M
```

Because each film is watched at most once, this can be simplified:

```text
sum(x_s for screenings of film f) == y_f
```

for films that have at least one candidate screening.

### 4.3 Film Uniqueness Constraint

For every wishlist film:

```text
sum(x_s for candidate screenings of film f) <= 1
```

If a film has no candidate screenings, it is reported as uncovered because no date-matching screening exists.

### 4.4 Must-Watch Constraint

Two modes should be supported:

Hard must-watch mode:

```text
sum(x_s for candidate screenings of film f) >= 1
```

Soft must-watch mode:

- Do not force coverage.
- Add a large reward for covering the film.
- If uncovered, explain which conflicts prevented coverage.

First version recommendation: use soft must-watch by default, with an option to run hard mode. Soft mode avoids making the entire model infeasible when a must-watch film cannot fit.

### 4.5 Daily Capacity Constraint

For each selected date:

```text
sum(x_s for screenings on date d) <= max_movies_per_day
```

The first version should avoid a minimum per-day count. Empty or light days can be valid if they improve overall coverage.

### 4.6 Pairwise Conflict Constraints

For every pair of candidate screenings `a` and `b` on the same local date, generate a conflict if they cannot both be watched.

If `a` starts before `b`, compute:

```text
available_arrival_time =
  a.ends_at
  + venue(a).exit_buffer_min
  + best_transfer_safe_min(venue(a), venue(b))
  + venue(b).entry_buffer_min
```

If:

```text
available_arrival_time > b.starts_at
```

then add:

```text
x_a + x_b <= 1
```

Also check the reverse order if `b` starts before `a`.

If two screenings overlap in time, they are automatically conflicting, even if they are at the same venue.

Same-venue transition should still include exit and entry buffers. A special self-transfer can be represented as:

```text
from_venue_id = to_venue_id
safe_min = 0
typical_min = 0
mode = same_venue
```

### 4.7 Missing Transfer Handling

If no transfer exists between two different venues, first version behavior should be conservative:

- Treat the pair as conflicting.
- Record the missing transfer so the user can fill it later.

This avoids silently generating impossible itineraries.

### 4.8 Locked and Excluded Screenings

Future-ready constraints:

Already bought ticket:

```text
x_s == 1
```

Excluded screening:

```text
x_s == 0
```

The first version can include these fields in the model even if the UI for them comes later.

## 5. Objective Function

The objective should express priorities in a stable order:

1. Cover the most distinct wishlist films.
2. Prefer higher-priority films.
3. Prefer must-watch films.
4. Avoid risky transfers and tight buffers.
5. Avoid uncomfortable schedules such as very early starts, very late finishes, or over-dense days.

Suggested integer score:

```text
maximize
  covered_count * 100000
+ priority_score * 1000
+ must_watch_score * 5000
- risky_transfer_penalty
- tight_slack_penalty
- discomfort_penalty
```

The large `covered_count` weight ensures the solver does not sacrifice a covered film for comfort unless the user chooses a different optimization profile.

### 5.1 Transfer Risk Penalty

For each selected adjacent pair in an itinerary, compute slack:

```text
slack_min =
  next.starts_at
- previous.ends_at
- previous_venue.exit_buffer_min
- transfer.safe_min
- next_venue.entry_buffer_min
```

Because CP-SAT pairwise selection does not inherently know adjacency, the first version can calculate risk after solving and use pairwise penalties only for obviously tight compatible pairs.

Optional modeling improvement:

- Create adjacency variables `z_a_b` for feasible ordered pairs.
- Penalize selected transitions with low slack or low reliability.

First version recommendation:

- Keep the CP-SAT model simple.
- Use hard feasibility constraints inside the solver.
- Compute detailed transfer risk in the explanation layer after a solution is found.

### 5.2 Optimization Profiles

The platform should eventually expose profiles:

- Max Coverage: strongest weight on covered count.
- Priority First: stronger priority and must-watch weights.
- Comfortable: stronger penalties for tight transfers and late finishes.
- Aggressive: uses lower buffers or allows lower reliability transfers.

First version should implement Max Coverage.

## 6. Top K Itinerary Generation

Users need alternatives, not just one answer. After finding a solution:

1. Store selected screening IDs.
2. Add a no-good constraint to exclude that exact same set:

```text
sum(x_s for s in selected) <= selected_count - 1
```

3. Solve again until K solutions are found or the model becomes infeasible.

Recommended first-version default:

```text
K = 5
```

The UI or API can label these as:

- Best overall.
- Similar but safer.
- Higher priority coverage.
- Fewer venue changes.
- Later-starting option.

Labels can be generated after solving by comparing metrics.

## 7. Result Explanation

Every generated itinerary should include:

- Covered films.
- Uncovered films.
- Per-day schedule.
- Venue transfer steps.
- Slack minutes between screenings.
- Risk level per transfer.
- Overall risk level.
- Reason categories for uncovered films.

Uncovered reason categories:

- `no_screening_on_selected_dates`
- `ticket_status_excluded`
- `time_conflict`
- `transfer_conflict`
- `daily_capacity_conflict`
- `lower_priority_tradeoff`
- `hard_constraint_infeasible`

The first implementation can infer reasons by checking each uncovered film's candidate screenings against the selected itinerary and constraints.

## 8. Import Flow

### 8.1 Film and Screening Import

Input formats can start with CSV.

Recommended columns:

```text
film_title,original_title,duration_min,venue_name,starts_at,ends_at,hall,language,subtitles,ticket_status,source_ref
```

Import steps:

1. Normalize film title and venue name.
2. Upsert film.
3. Upsert venue.
4. Create or update screening by `source_ref` when available.
5. Validate `starts_at < ends_at`.
6. Derive `screening_date` from local festival time.
7. Report rows with missing required fields.

### 8.2 Transfer Import

Recommended CSV columns:

```text
from_venue,to_venue,mode,typical_min,safe_min,walk_min,transfers_count,reliability,route_summary,notes,last_verified_at
```

Import steps:

1. Match venue names to existing venues.
2. Validate positive `typical_min` and `safe_min`.
3. Require `safe_min >= typical_min` unless manually overridden.
4. Upsert by `(from_venue_id, to_venue_id, mode)`.
5. Create same-venue transfers automatically.

## 9. API and Module Boundary

Suggested modules:

```text
src/db/
  schema.sql
  migrations/
  repository.*

src/importer/
  screenings_importer.*
  transfers_importer.*

src/solver/
  candidate_builder.*
  conflict_builder.*
  cp_sat_solver.*
  explanation_builder.*

src/domain/
  models.*
  time_utils.*

src/app/
  planning_service.*
```

Core service boundary:

```text
PlanningService.generate_itineraries(planning_run_id, top_k)
```

Responsibilities:

1. Load planning run.
2. Load wishlist, candidates, venues, and transfers.
3. Build solver model.
4. Solve for Top K.
5. Persist itineraries and itinerary screenings.
6. Return explanation payload.

## 10. Verification Strategy

Use small deterministic fixtures before importing real SIFF data.

Minimum test cases:

1. Same film has multiple screenings; solver selects at most one.
2. Two screenings overlap; solver selects at most one.
3. Two screenings do not overlap but transfer is impossible; solver selects at most one.
4. Same venue transition is allowed when buffers fit.
5. Daily max of 4 is enforced.
6. Must-watch soft mode rewards coverage but does not make infeasible models fail.
7. Missing transfer is treated as a conflict.
8. Top K generation returns distinct solutions.
9. Uncovered reason is reported for no-screening films.
10. Uncovered reason is reported for transfer-conflict films.

## 11. First Milestone

The first implementation milestone should be a command-line planner:

```text
siff import-screenings screenings.csv
siff import-transfers transfers.csv
siff create-plan --dates 2026-06-13,2026-06-14 --wishlist wishlist.csv
siff solve --plan PLAN_ID --top-k 5
siff show-itinerary ITINERARY_ID
```

This keeps the core engine testable before a web UI exists.

## 12. Open Product Choices

These are intentionally deferred until after the core solver works:

- Whether must-watch defaults to hard or soft.
- Whether the user can choose allowed transport modes per run.
- Whether meal breaks are hard constraints or comfort penalties.
- Whether late-night screenings are penalized globally or per user setting.
- Whether imported SIFF data comes from CSV, manual paste, or a scraper.

## 13. Design Summary

The system should treat scheduling as a constrained selection problem:

- Screenings are selectable binary variables.
- Film uniqueness, date limits, daily capacity, time conflicts, and transfer feasibility are constraints.
- Coverage, priority, must-watch preferences, and comfort are objective terms.
- SQLite stores the source data and generated outputs.
- OR-Tools CP-SAT produces feasible optimized itineraries.
- The application layer explains the result in human terms.

This structure gives a clean first version and a strong path toward advanced festival planning features such as locked tickets, ticket-status filtering, friend constraints, route profiles, and UI-based itinerary adjustment.
