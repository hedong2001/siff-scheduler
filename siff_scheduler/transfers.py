from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path


MODE_PRIORITY = {"metro": 0, "walk": 1, "bike": 2, "taxi": 3}
SUPPORTED_TRANSFER_MODES = set(MODE_PRIORITY)


def canonical_pair(a_id: int, b_id: int) -> tuple[int, int]:
    if a_id == b_id:
        raise ValueError("same-venue transfers are implicit")
    return (a_id, b_id) if a_id < b_id else (b_id, a_id)


def get_transfer_options(conn, venue_a_id: int, venue_b_id: int) -> list[dict]:
    if venue_a_id == venue_b_id:
        return [
            {
                "id": None,
                "mode": "same_venue",
                "typical_min": 0,
                "reliability": "high",
                "route_summary": "同影院",
            }
        ]
    a_id, b_id = canonical_pair(venue_a_id, venue_b_id)
    rows = conn.execute(
        """
        SELECT * FROM transfers
        WHERE venue_a_id = ? AND venue_b_id = ?
        ORDER BY
            CASE mode WHEN 'metro' THEN 0 WHEN 'walk' THEN 1 WHEN 'bike' THEN 2 WHEN 'taxi' THEN 3 ELSE 9 END,
            typical_min ASC
        """,
        (a_id, b_id),
    ).fetchall()
    return [dict(row) for row in rows]


def choose_transfer(
    conn,
    from_venue_id: int,
    to_venue_id: int,
    max_min: int | None = None,
    prefer_mode_priority: bool = False,
    allowed_modes: set[str] | None = None,
    max_mode_minutes: dict[str, int] | None = None,
) -> dict | None:
    options = get_transfer_options(conn, from_venue_id, to_venue_id)
    if allowed_modes is not None:
        options = [option for option in options if option["mode"] == "same_venue" or option["mode"] in allowed_modes]
    if max_mode_minutes is not None:
        options = [
            option
            for option in options
            if option["mode"] == "same_venue"
            or option["mode"] not in max_mode_minutes
            or option["typical_min"] <= max_mode_minutes[option["mode"]]
        ]
    if prefer_mode_priority:
        options = sorted(
            options,
            key=lambda option: (MODE_PRIORITY.get(option["mode"], 9), option["typical_min"]),
        )
    else:
        options = sorted(
            options,
            key=lambda option: (option["typical_min"], MODE_PRIORITY.get(option["mode"], 9)),
        )

    for option in options:
        if max_min is None or option["typical_min"] <= max_min:
            return option
    return None


def import_transfers(conn, path: Path) -> dict[str, int]:
    imported = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            venue_a = conn.execute("SELECT id FROM venues WHERE name = ?", (row["venue_a"].strip(),)).fetchone()
            venue_b = conn.execute("SELECT id FROM venues WHERE name = ?", (row["venue_b"].strip(),)).fetchone()
            if not venue_a or not venue_b:
                raise ValueError(f"Unknown venue in transfer row: {row}")
            if venue_a["id"] == venue_b["id"]:
                continue
            mode = (row.get("mode") or "metro").strip()
            if mode not in SUPPORTED_TRANSFER_MODES:
                continue
            a_id, b_id = canonical_pair(venue_a["id"], venue_b["id"])
            conn.execute(
                """
                INSERT INTO transfers(
                    venue_a_id, venue_b_id, mode, typical_min, reliability,
                    route_summary, source, notes, last_verified_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(venue_a_id, venue_b_id, mode) DO UPDATE SET
                    typical_min=excluded.typical_min,
                    reliability=excluded.reliability,
                    route_summary=excluded.route_summary,
                    source=excluded.source,
                    notes=excluded.notes,
                    last_verified_at=excluded.last_verified_at
                """,
                (
                    a_id,
                    b_id,
                    mode,
                    int(row["typical_min"]),
                    (row.get("reliability") or "medium").strip(),
                    row.get("route_summary") or None,
                    row.get("source") or None,
                    row.get("notes") or None,
                    row.get("last_verified_at") or None,
                ),
            )
            imported += 1
    conn.commit()
    return {"transfers": imported}


def _load_plan(conn, name: str):
    plan = conn.execute("SELECT * FROM planning_runs WHERE name = ?", (name,)).fetchone()
    if not plan:
        raise ValueError(f"Unknown plan: {name}")
    return plan, set(json.loads(plan["selected_dates_json"]))


def export_transfer_pairs(conn, plan_name: str, gap_min: int, out_path: Path) -> dict[str, int]:
    plan, selected_dates = _load_plan(conn, plan_name)
    candidates = conn.execute(
        """
        SELECT s.id, s.starts_at, s.ends_at, s.screening_date, v.id AS venue_id, v.name AS venue_name
        FROM screenings s
        JOIN venues v ON v.id = s.venue_id
        JOIN wishlist_items w ON w.film_id = s.film_id
        WHERE w.planning_run_id = ?
        ORDER BY s.starts_at
        """,
        (plan["id"],),
    ).fetchall()
    rows = [row for row in candidates if row["screening_date"] in selected_dates]
    pairs: set[tuple[int, int]] = set()
    venue_names: dict[int, str] = {}
    for row in rows:
        venue_names[row["venue_id"]] = row["venue_name"]
    for i, first in enumerate(rows):
        first_end = dt.datetime.fromisoformat(first["ends_at"])
        for second in rows[i + 1 :]:
            if first["screening_date"] != second["screening_date"]:
                continue
            if first["venue_id"] == second["venue_id"]:
                continue
            second_start = dt.datetime.fromisoformat(second["starts_at"])
            gap = int((second_start - first_end).total_seconds() // 60)
            if 0 <= gap <= gap_min:
                pairs.add(canonical_pair(first["venue_id"], second["venue_id"]))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "venue_a",
                "venue_b",
                "mode",
                "typical_min",
                "reliability",
                "route_summary",
                "source",
                "notes",
                "last_verified_at",
            ],
        )
        writer.writeheader()
        for a_id, b_id in sorted(pairs, key=lambda pair: (venue_names[pair[0]], venue_names[pair[1]])):
            writer.writerow(
                {
                    "venue_a": venue_names[a_id],
                    "venue_b": venue_names[b_id],
                    "mode": "metro",
                    "typical_min": "",
                    "reliability": "medium",
                    "route_summary": "",
                    "source": "",
                    "notes": "",
                    "last_verified_at": "",
                }
            )
    return {"pairs": len(pairs)}
