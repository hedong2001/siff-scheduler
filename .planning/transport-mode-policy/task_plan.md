# Task Plan: Transport Mode Policy

## Goal
Make SIFF Scheduler prefer non-taxi transfer options when coverage is equal, remove unsupported mixed/bus transfer mode support, clean local mixed transfer records, and simplify the UI transport selector to metro, bike, and taxi while always allowing walk.

## Current Phase
Phase 4

## Phases

### Phase 1: Inspect Current Solver And Transfer Data
- [x] Identify latest full-coverage itinerary and taxi transfer segments.
- [x] Compare taxi segments against metro, walk, and bike alternatives.
- [x] Confirm local transfer modes in SQLite.
- **Status:** complete

### Phase 2: Update Solver Transfer Preference
- [x] Change solver transfer lookup to prefer modes over fastest route when requested.
- [x] Add same-coverage path scoring penalties by mode and transfer duration.
- [x] Preserve coverage and wishlist priority as higher-order objectives.
- **Status:** complete

### Phase 3: Remove Mixed Mode Support
- [x] Remove mixed from supported mode priority and solver penalties.
- [x] Make import-transfers skip unsupported modes.
- [x] Make Amap transit import skip non-metro public transit instead of emitting mixed.
- [x] Update CLI, README, design notes, and web strategy mapping.
- [x] Delete local SQLite mixed transfer rows.
- **Status:** complete

### Phase 4: Simplify UI Transport Selection
- [x] Change UI selector to metro, bike, taxi.
- [x] Default UI selection to metro.
- [x] Always include walk in backend allowed modes regardless of selected UI modes.
- [x] Add/adjust regression tests.
- [x] Run full pytest suite.
- **Status:** complete

## Decisions Made
| Decision | Rationale |
|----------|-----------|
| Supported modes are `metro`, `walk`, `bike`, and `taxi` | User requested removing mixed/bus support and prioritizing metro, walk, bike, taxi. |
| Walk is implicit in the UI | User requested UI options be metro, bike, taxi, with walk always added regardless of selection. |
| Non-metro public transit from Amap is skipped | Prevents unsupported bus routes from re-entering the transfer table as mixed. |
| Importing CSV transfer rows skips unsupported modes | Prevents old audit CSVs from restoring mixed rows. |
| Solver path scoring uses mode penalties | This makes rank 1 prefer metro/walk/bike over taxi when coverage and priority are otherwise equal. |

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|
| Amap unsupported transit initially skipped the whole row, including requested taxi/bike variants | Reviewed fill_transfer_csv flow | Changed unsupported transit to skip only the transit row while still allowing driving/bicycling rows to be appended. |
| Initial mode preference placed mixed before walk, causing short walks to be replaced by longer mixed routes | Tested real plan in a temporary DB | Removed mixed support and kept final priority as metro, walk, bike, taxi. |

## Notes
- Local `data/local/siff.sqlite` was cleaned of mixed rows but is ignored by git, so the database cleanup is not part of the commit.
- A temporary DB verification showed the full-coverage rank 1 itinerary remains 11/11 with metro 4, walk 2, taxi 2.
