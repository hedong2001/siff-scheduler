import csv
from pathlib import Path

from siff_scheduler.db import connect, init_db
from siff_scheduler.importers import create_plan, import_screenings, import_venues
from siff_scheduler.solver import solve_plan
from siff_scheduler.transfers import choose_transfer, import_transfers


ROOT = Path(__file__).resolve().parents[1]


def test_undirected_transfer_lookup_prefers_metro(tmp_path):
    db = tmp_path / "test.sqlite"
    transfer_csv = tmp_path / "transfers.csv"
    init_db(db)
    with connect(db) as conn:
        conn.execute("INSERT INTO venues(name, normalized_name) VALUES ('A', 'A'), ('B', 'B')")
        transfer_csv.write_text(
            "venue_a,venue_b,mode,typical_min,safe_min,reliability,route_summary,source,notes,last_verified_at\n"
            "A,B,taxi,15,25,medium,打车,fixture,,2026-06-01\n"
            "A,B,metro,20,30,high,地铁,fixture,,2026-06-01\n",
            encoding="utf-8",
        )
        import_transfers(conn, transfer_csv)
        a = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        b = conn.execute("SELECT id FROM venues WHERE name = 'B'").fetchone()["id"]
        assert choose_transfer(conn, a, b, 30)["mode"] == "metro"
        assert choose_transfer(conn, b, a, 30)["mode"] == "metro"
        assert choose_transfer(conn, a, b, 26)["mode"] == "taxi"


def test_solver_with_same_venue_transitions(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    with connect(db) as conn:
        import_venues(conn, ROOT / "theatre-list.md")
        import_screenings(conn, ROOT / "2025/2025schedule.csv", 2025)
        create_plan(conn, ROOT / "2025/2025target.md", "target", 4)
        stats = solve_plan(conn, "target", 1)
        assert stats["itineraries"] == 1
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] >= 1

