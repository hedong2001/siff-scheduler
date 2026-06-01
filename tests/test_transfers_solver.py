import csv
import json
from pathlib import Path

from siff_scheduler.db import connect, init_db
from siff_scheduler.importers import create_plan, import_screenings, import_venues
from siff_scheduler.solver import solve_plan
from siff_scheduler.transfers import canonical_pair, choose_transfer, import_transfers


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source"


def test_undirected_transfer_lookup_prefers_fastest_allowed_route(tmp_path):
    db = tmp_path / "test.sqlite"
    transfer_csv = tmp_path / "transfers.csv"
    init_db(db)
    with connect(db) as conn:
        conn.execute("INSERT INTO venues(name, normalized_name) VALUES ('A', 'A'), ('B', 'B')")
        transfer_csv.write_text(
            "venue_a,venue_b,mode,typical_min,reliability,route_summary,source,notes,last_verified_at\n"
            "A,B,taxi,15,medium,打车,fixture,,2026-06-01\n"
            "A,B,metro,20,high,地铁,fixture,,2026-06-01\n",
            encoding="utf-8",
        )
        import_transfers(conn, transfer_csv)
        a = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        b = conn.execute("SELECT id FROM venues WHERE name = 'B'").fetchone()["id"]
        assert choose_transfer(conn, a, b, 30)["mode"] == "taxi"
        assert choose_transfer(conn, b, a, 30)["mode"] == "taxi"
        assert choose_transfer(conn, a, b, 16)["mode"] == "taxi"
        assert choose_transfer(conn, a, b, 30, allowed_modes={"metro"})["mode"] == "metro"
        assert choose_transfer(conn, a, a, 0, allowed_modes={"metro"})["mode"] == "same_venue"


def test_solver_supports_pair_mode_overrides(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    with connect(db) as conn:
        conn.execute("INSERT INTO venues(name, normalized_name) VALUES ('A', 'A'), ('B', 'B')")
        conn.execute("INSERT INTO films(title, normalized_title) VALUES ('F1', 'f1'), ('F2', 'f2')")
        a = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        b = conn.execute("SELECT id FROM venues WHERE name = 'B'").fetchone()["id"]
        f1 = conn.execute("SELECT id FROM films WHERE normalized_title = 'f1'").fetchone()["id"]
        f2 = conn.execute("SELECT id FROM films WHERE normalized_title = 'f2'").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO planning_runs(name, selected_dates_json, max_movies_per_day, created_at)
            VALUES ('target', '["2025-06-21"]', 2, '2026-06-01T00:00:00')
            """
        )
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'target'").fetchone()["id"]
        conn.executemany(
            """
            INSERT INTO wishlist_items(planning_run_id, film_title, normalized_title, film_id)
            VALUES (?, ?, ?, ?)
            """,
            [(plan_id, "F1", "f1", f1), (plan_id, "F2", "f2", f2)],
        )
        conn.executemany(
            """
            INSERT INTO screenings(
                film_id, venue_id, source_ref, starts_at, ends_at, screening_date
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (f1, a, "f1", "2025-06-21T13:00:00", "2025-06-21T14:50:00", "2025-06-21"),
                (f2, b, "f2", "2025-06-21T15:30:00", "2025-06-21T17:00:00", "2025-06-21"),
            ],
        )
        pair = canonical_pair(a, b)
        conn.executemany(
            """
            INSERT INTO transfers(
                venue_a_id, venue_b_id, mode, typical_min, reliability
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (*pair, "metro", 50, "high"),
                (*pair, "taxi", 20, "medium"),
            ],
        )
        conn.commit()

        solve_plan(conn, "target", 1, min_buffer_min=10, allowed_modes={"metro", "mixed", "walk"})
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 1

        solve_plan(
            conn,
            "target",
            1,
            min_buffer_min=10,
            allowed_modes={"metro", "mixed", "walk"},
            mode_overrides={pair: {"metro", "mixed", "walk", "taxi"}},
        )
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2
        summary = conn.execute("SELECT summary_json FROM itineraries WHERE rank = 1").fetchone()
        incoming = json.loads(summary["summary_json"])["days"][0]["screenings"][1]["incoming"]
        assert incoming["time_min"] == 20
        assert incoming["clock_remaining_min"] == 20


def test_solver_min_buffer_can_allow_late_arrivals(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    with connect(db) as conn:
        conn.execute("INSERT INTO venues(name, normalized_name) VALUES ('A', 'A')")
        conn.execute("INSERT INTO films(title, normalized_title) VALUES ('F1', 'f1'), ('F2', 'f2')")
        venue_id = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        f1 = conn.execute("SELECT id FROM films WHERE normalized_title = 'f1'").fetchone()["id"]
        f2 = conn.execute("SELECT id FROM films WHERE normalized_title = 'f2'").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO planning_runs(name, selected_dates_json, max_movies_per_day, created_at)
            VALUES ('target', '["2025-06-21"]', 2, '2026-06-01T00:00:00')
            """
        )
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'target'").fetchone()["id"]
        conn.executemany(
            """
            INSERT INTO wishlist_items(planning_run_id, film_title, normalized_title, film_id)
            VALUES (?, ?, ?, ?)
            """,
            [(plan_id, "F1", "f1", f1), (plan_id, "F2", "f2", f2)],
        )
        conn.executemany(
            """
            INSERT INTO screenings(
                film_id, venue_id, source_ref, starts_at, ends_at, screening_date
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (f1, venue_id, "f1", "2025-06-21T13:00:00", "2025-06-21T15:00:00", "2025-06-21"),
                (f2, venue_id, "f2", "2025-06-21T14:55:00", "2025-06-21T16:00:00", "2025-06-21"),
            ],
        )
        conn.commit()

        solve_plan(conn, "target", 1, min_buffer_min=0)
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 1

        solve_plan(conn, "target", 1, min_buffer_min=-10)
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2


def test_solver_with_same_venue_transitions(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    with connect(db) as conn:
        import_venues(conn, SOURCE / "theatre-list.md")
        import_screenings(conn, SOURCE / "2025/2025schedule.csv", 2025)
        create_plan(conn, SOURCE / "2025/2025target.md", "target", 4)
        stats = solve_plan(conn, "target", 1)
        assert stats["itineraries"] == 1
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] >= 1
