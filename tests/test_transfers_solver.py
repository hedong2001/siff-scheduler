import csv
import json
from pathlib import Path

from siff_scheduler.db import connect, init_db
from siff_scheduler.importers import create_plan, import_screenings, import_venues
from siff_scheduler.solver import _effective_priority, _screening_score, solve_plan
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
            "A,B,metro,20,high,地铁,fixture,,2026-06-01\n"
            "A,B,mixed,18,medium,公交,fixture,,2026-06-01\n",
            encoding="utf-8",
        )
        stats = import_transfers(conn, transfer_csv)
        a = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        b = conn.execute("SELECT id FROM venues WHERE name = 'B'").fetchone()["id"]
        assert stats["transfers"] == 2
        assert {row["mode"] for row in conn.execute("SELECT mode FROM transfers").fetchall()} == {"metro", "taxi"}
        assert choose_transfer(conn, a, b, 30)["mode"] == "taxi"
        assert choose_transfer(conn, b, a, 30)["mode"] == "taxi"
        assert choose_transfer(conn, a, b, 16)["mode"] == "taxi"
        assert choose_transfer(conn, a, b, 30, prefer_mode_priority=True)["mode"] == "metro"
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

        solve_plan(conn, "target", 1, min_buffer_min=10, allowed_modes={"metro", "walk"})
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 1

        solve_plan(
            conn,
            "target",
            1,
            min_buffer_min=10,
            allowed_modes={"metro", "walk"},
            mode_overrides={pair: {"metro", "walk", "taxi"}},
        )
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2
        summary = conn.execute("SELECT summary_json FROM itineraries WHERE rank = 1").fetchone()
        incoming = json.loads(summary["summary_json"])["days"][0]["screenings"][1]["incoming"]
        assert incoming["time_min"] == 20
        assert incoming["clock_remaining_min"] == 20


def test_solver_prefers_metro_when_taxi_is_faster_but_both_are_feasible(tmp_path):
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
                (f2, b, "f2", "2025-06-21T15:50:00", "2025-06-21T17:00:00", "2025-06-21"),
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
                (*pair, "metro", 40, "high"),
                (*pair, "taxi", 20, "medium"),
            ],
        )
        conn.commit()

        solve_plan(conn, "target", 1, min_buffer_min=10)

        summary = conn.execute("SELECT summary_json FROM itineraries WHERE rank = 1").fetchone()
        incoming = json.loads(summary["summary_json"])["days"][0]["screenings"][1]["incoming"]
        assert incoming["transfer"]["mode"] == "metro"


def test_solver_excludes_walk_over_thirty_minutes(tmp_path):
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
                (f1, a, "f1", "2025-06-21T13:00:00", "2025-06-21T14:00:00", "2025-06-21"),
                (f2, b, "f2", "2025-06-21T15:10:00", "2025-06-21T17:00:00", "2025-06-21"),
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
                (*pair, "walk", 35, "medium"),
                (*pair, "taxi", 20, "medium"),
            ],
        )
        conn.commit()

        solve_plan(conn, "target", 1, min_buffer_min=10, allowed_modes={"walk"})
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 1

        solve_plan(conn, "target", 1, min_buffer_min=10, allowed_modes={"walk", "taxi"})
        summary = conn.execute("SELECT summary_json FROM itineraries WHERE rank = 1").fetchone()
        incoming = json.loads(summary["summary_json"])["days"][0]["screenings"][1]["incoming"]
        assert incoming["transfer"]["mode"] == "taxi"


def test_solver_prefers_public_transfer_path_for_same_coverage(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    with connect(db) as conn:
        conn.execute(
            "INSERT INTO venues(name, normalized_name) VALUES ('A', 'A'), ('B', 'B'), ('C', 'C')"
        )
        conn.execute("INSERT INTO films(title, normalized_title) VALUES ('F1', 'f1'), ('F2', 'f2')")
        a = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        b = conn.execute("SELECT id FROM venues WHERE name = 'B'").fetchone()["id"]
        c = conn.execute("SELECT id FROM venues WHERE name = 'C'").fetchone()["id"]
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
                (f1, a, "f1-a", "2025-06-21T13:00:00", "2025-06-21T14:00:00", "2025-06-21"),
                (f1, c, "f1-c", "2025-06-21T13:00:00", "2025-06-21T14:00:00", "2025-06-21"),
                (f2, b, "f2", "2025-06-21T15:30:00", "2025-06-21T17:00:00", "2025-06-21"),
            ],
        )
        taxi_pair = canonical_pair(a, b)
        metro_pair = canonical_pair(c, b)
        conn.executemany(
            """
            INSERT INTO transfers(
                venue_a_id, venue_b_id, mode, typical_min, reliability
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (*taxi_pair, "taxi", 20, "medium"),
                (*metro_pair, "metro", 50, "high"),
            ],
        )
        conn.commit()

        solve_plan(conn, "target", 1, min_buffer_min=10)

        rows = conn.execute(
            """
            SELECT v.name
            FROM itinerary_screenings its
            JOIN itineraries i ON i.id = its.itinerary_id
            JOIN screenings s ON s.id = its.screening_id
            JOIN venues v ON v.id = s.venue_id
            WHERE i.rank = 1
            ORDER BY its.sequence_order
            """
        ).fetchall()
        assert [row["name"] for row in rows] == ["C", "B"]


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


def test_priority_weights_use_internal_overrides():
    assert _effective_priority(5) == 150
    assert _effective_priority(1) == -30
    assert _effective_priority(4) == 4
    assert _screening_score({"priority": 5, "must_watch": 0}) > _screening_score({"priority": 4, "must_watch": 0})
    assert _screening_score({"priority": 1, "must_watch": 0}) < _screening_score({"priority": 2, "must_watch": 0})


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
