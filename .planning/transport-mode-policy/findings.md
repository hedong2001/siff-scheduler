# Findings: Transport Mode Policy

## Latest Full-Coverage Itinerary
- Plan: `2025-target`
- Rank: 1
- Coverage: 11/11
- Original taxi-heavy route included six taxi transfers.

## Transfer Replacement Findings
| Segment | Current Issue | Replacement Result |
|---------|---------------|--------------------|
| 兰心大戏院 -> 上海大光明电影院 | Taxi was faster but metro was feasible | Metro works with remaining time. |
| 和平影都 -> UME影城（上海新天地店） | Taxi was faster but metro was feasible | Metro works with remaining time. |
| 和平影都 -> 天山电影院-虹桥艺术中心旗舰店 | Taxi was faster but metro was feasible | Metro works with large remaining time. |
| 上海影城SHO -> 黄浦剧场 | Taxi was faster but metro was feasible | Metro works with remaining time. |
| 沪北电影院 -> 上海影城SHO | Metro exceeds the available window | Taxi remains necessary for 11/11 coverage. |
| 黄浦剧场 -> 上海百丽宫影城（万象城店） | Metro exceeds the available window | Taxi remains necessary for 11/11 coverage. |

## Code Findings
- `choose_transfer()` previously defaulted to fastest route, so taxi could win even when metro was feasible.
- Solver path scores previously considered screening coverage and priority but not transfer mode preference.
- The web UI previously exposed strategy labels `public`, `bike`, and `driving`.
- The backend web strategy mapping previously treated public as metro/walk and later needed walk to become implicit.
- Amap transit mode detection previously returned `mixed` for bus-only public transit.
- `import_transfers()` accepted any mode string and would import mixed from older CSVs.

## Data Findings
- Before cleanup, local `transfers` had 10 mixed rows.
- After cleanup, local transfer counts were:
  - bike: 74
  - metro: 64
  - taxi: 74
  - walk: 8
- No dangling itinerary transfer references remained after deleting mixed rows.

## Verification Findings
- Full pytest suite passed: `22 passed in 0.82s`.
- Temporary DB solve after mixed removal still generated 5 itineraries.
- Temporary DB rank 1 remained full coverage: 11/11.
- Temporary DB rank 1 transfer mode counts: metro 4, walk 2, taxi 2.
