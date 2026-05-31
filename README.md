# SIFF Scheduler

Python CLI for building SIFF-style multi-day film itineraries from schedule CSV data.

## Setup

```bash
/opt/homebrew/bin/python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 2025 Smoke Flow

```bash
.venv/bin/python -m siff_scheduler init-db --db data/siff.sqlite
.venv/bin/python -m siff_scheduler import-venues theatre-list.md --db data/siff.sqlite
.venv/bin/python -m siff_scheduler import-screenings 2025/2025schedule.csv --year 2025 --db data/siff.sqlite
.venv/bin/python -m siff_scheduler create-plan 2025/2025target.md --name 2025-target --max-per-day 4 --db data/siff.sqlite
.venv/bin/python -m siff_scheduler export-transfer-pairs --plan 2025-target --gap-min 90 --out data/2025-target-transfer-pairs.csv --db data/siff.sqlite
```

Generate or fill a transfer CSV with:

```text
venue_a,venue_b,mode,typical_min,safe_min,reliability,route_summary,source,notes,last_verified_at
```

For the 2025 target set, a reproducible 12:00 metro-first estimate is included:

```bash
.venv/bin/python scripts/generate_estimated_transfers.py
```

Then import and solve:

```bash
.venv/bin/python -m siff_scheduler import-transfers data/2025-target-transfers.csv --db data/siff.sqlite
.venv/bin/python -m siff_scheduler solve --plan 2025-target --top-k 5 --db data/siff.sqlite
.venv/bin/python -m siff_scheduler show-itinerary --plan 2025-target --rank 1 --format markdown --db data/siff.sqlite
```

Without imported cross-venue transfers, the solver intentionally stays conservative and only uses same-venue transitions.

## Tests

```bash
.venv/bin/python -m pytest
```
