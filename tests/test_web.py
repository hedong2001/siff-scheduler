from pathlib import Path

from siff_scheduler.db import connect, init_db
from siff_scheduler.importers import import_screenings, import_venues
from siff_scheduler.transfers import canonical_pair
from siff_scheduler.web import create_app, format_date_label, plan_summaries


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source"


def _seed_db(db):
    init_db(db)
    with connect(db) as conn:
        import_venues(conn, SOURCE / "theatre-list.md")
        import_screenings(conn, SOURCE / "2025/2025schedule.csv", 2025)
        row = conn.execute(
            """
            SELECT f.title, s.screening_date
            FROM screenings s
            JOIN films f ON f.id = s.film_id
            ORDER BY s.starts_at
            LIMIT 1
            """
        ).fetchone()
    return row["title"], row["screening_date"]


def test_plan_list_loads_with_database_counts(tmp_path):
    db = tmp_path / "web.sqlite"
    _seed_db(db)
    app = create_app(db)

    response = app.test_client().get("/plans")

    assert response.status_code == 200
    assert b"SIFF Scheduler" in response.data
    assert b"screenings" in response.data


def test_date_label_includes_year_and_weekday():
    assert format_date_label("2026-06-12") == "2026-06-12 周五"


def test_new_plan_shows_full_date_labels(tmp_path):
    db = tmp_path / "web.sqlite"
    _seed_db(db)
    app = create_app(db)

    response = app.test_client().get("/plans/new")

    assert response.status_code == 200
    assert "2025-06-13 周五" in response.get_data(as_text=True)


def test_create_plan_writes_wishlist_to_sqlite(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)

    response = app.test_client().post(
        "/plans/new",
        data={
            "name": "web-plan",
            "selected_dates": [date],
            "max_movies_per_day": "3",
            "film_title": [title],
            "priority": ["5"],
        },
    )

    assert response.status_code == 302
    with connect(db) as conn:
        plan = conn.execute("SELECT * FROM planning_runs WHERE name = 'web-plan'").fetchone()
        assert plan["max_movies_per_day"] == 3
        wishlist = conn.execute(
            "SELECT * FROM wishlist_items WHERE planning_run_id = ?",
            (plan["id"],),
        ).fetchall()
        assert len(wishlist) == 1
        assert wishlist[0]["priority"] == 5
        assert wishlist[0]["film_id"] is not None


def test_update_plan_rejects_duplicate_wishlist_titles(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)
    client = app.test_client()
    client.post(
        "/plans/new",
        data={
            "name": "web-plan",
            "selected_dates": [date],
            "max_movies_per_day": "3",
            "film_title": [title],
            "priority": ["5"],
        },
    )
    with connect(db) as conn:
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'web-plan'").fetchone()["id"]

    response = client.post(
        f"/plans/{plan_id}",
        data={
            "name": "web-plan",
            "selected_dates": [date],
            "max_movies_per_day": "3",
            "film_title": [title, title],
            "priority": ["5", "4"],
        },
    )

    assert response.status_code == 400
    assert b"Duplicate wishlist film" in response.data


def test_solve_route_generates_itinerary(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)
    client = app.test_client()
    client.post(
        "/plans/new",
        data={
            "name": "web-plan",
            "selected_dates": [date],
            "max_movies_per_day": "1",
            "film_title": [title],
            "priority": ["5"],
        },
    )
    with connect(db) as conn:
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'web-plan'").fetchone()["id"]

    response = client.post(f"/plans/{plan_id}/solve", data={"top_k": "1", "min_buffer_min": "10"})

    assert response.status_code == 302
    with connect(db) as conn:
        count = conn.execute("SELECT COUNT(*) FROM itineraries WHERE planning_run_id = ?", (plan_id,)).fetchone()[0]
        assert count == 1


def test_solve_transport_defaults_to_metro_only_in_ui(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)
    client = app.test_client()
    client.post(
        "/plans/new",
        data={
            "name": "web-plan",
            "selected_dates": [date],
            "max_movies_per_day": "1",
            "film_title": [title],
            "priority": ["5"],
        },
    )
    with connect(db) as conn:
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'web-plan'").fetchone()["id"]

    response = client.get(f"/plans/{plan_id}")

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    transport = html.split('<fieldset class="mode-picker">', 1)[1].split("</fieldset>", 1)[0]
    assert 'value="metro" checked' in transport
    assert 'value="bike" checked' not in transport
    assert 'value="taxi" checked' not in transport
    assert 'value="public"' not in transport
    assert 'value="driving"' not in transport
    assert 'data-default-transport="metro"' in html


def test_plan_summaries_do_not_multiply_wishlist_by_itineraries(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)
    client = app.test_client()
    client.post(
        "/plans/new",
        data={
            "name": "web-plan",
            "selected_dates": [date],
            "max_movies_per_day": "1",
            "film_title": [title],
            "priority": ["5"],
        },
    )
    with connect(db) as conn:
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'web-plan'").fetchone()["id"]
    client.post(f"/plans/{plan_id}/solve", data={"top_k": "3", "min_buffer_min": "10"})

    with connect(db) as conn:
        summary = plan_summaries(conn)[0]

    assert summary["wishlist_count"] == 1


def test_solve_route_applies_transport_strategy(tmp_path):
    db = tmp_path / "web.sqlite"
    init_db(db)
    with connect(db) as conn:
        conn.execute("INSERT INTO venues(name, normalized_name) VALUES ('A', 'a'), ('B', 'b')")
        conn.execute("INSERT INTO films(title, normalized_title) VALUES ('F1', 'f1'), ('F2', 'f2')")
        a_id = conn.execute("SELECT id FROM venues WHERE name = 'A'").fetchone()["id"]
        b_id = conn.execute("SELECT id FROM venues WHERE name = 'B'").fetchone()["id"]
        f1_id = conn.execute("SELECT id FROM films WHERE title = 'F1'").fetchone()["id"]
        f2_id = conn.execute("SELECT id FROM films WHERE title = 'F2'").fetchone()["id"]
        conn.execute(
            """
            INSERT INTO planning_runs(name, selected_dates_json, max_movies_per_day, created_at)
            VALUES ('mode-plan', '["2025-06-21"]', 2, '2026-06-01T00:00:00')
            """
        )
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'mode-plan'").fetchone()["id"]
        conn.executemany(
            """
            INSERT INTO wishlist_items(planning_run_id, film_title, normalized_title, film_id)
            VALUES (?, ?, ?, ?)
            """,
            [(plan_id, "F1", "f1", f1_id), (plan_id, "F2", "f2", f2_id)],
        )
        conn.executemany(
            """
            INSERT INTO screenings(
                film_id, venue_id, source_ref, starts_at, ends_at, screening_date
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (f1_id, a_id, "f1", "2025-06-21T13:00:00", "2025-06-21T14:50:00", "2025-06-21"),
                (f2_id, b_id, "f2", "2025-06-21T15:30:00", "2025-06-21T17:00:00", "2025-06-21"),
            ],
        )
        pair = canonical_pair(a_id, b_id)
        conn.executemany(
            """
            INSERT INTO transfers(
                venue_a_id, venue_b_id, mode, typical_min, reliability
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (*pair, "metro", 50, "high"),
                (*pair, "walk", 25, "high"),
                (*pair, "bike", 25, "medium"),
                (*pair, "taxi", 20, "medium"),
            ],
        )
        conn.commit()

    app = create_app(db)
    client = app.test_client()

    response = client.post(
        f"/plans/{plan_id}/solve",
        data={"top_k": "1", "min_buffer_min": "10", "transport_strategy": ["metro"]},
    )

    assert response.status_code == 302
    with connect(db) as conn:
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2
        transfer = conn.execute(
            """
            SELECT t.mode
            FROM itinerary_screenings its
            JOIN transfers t ON t.id = its.incoming_transfer_id
            JOIN itineraries i ON i.id = its.itinerary_id
            WHERE i.rank = 1
            """
        ).fetchone()
        assert transfer["mode"] == "walk"

    response = client.post(
        f"/plans/{plan_id}/solve",
        data={"top_k": "1", "min_buffer_min": "10", "transport_strategy": ["taxi"]},
    )

    assert response.status_code == 302
    with connect(db) as conn:
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2

    response = client.post(
        f"/plans/{plan_id}/solve",
        data={"top_k": "1", "min_buffer_min": "10", "transport_strategy": ["metro", "bike", "taxi"]},
    )

    assert response.status_code == 302
    with connect(db) as conn:
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2

    response = client.post(
        f"/plans/{plan_id}/solve",
        data={"top_k": "1", "min_buffer_min": "10", "transport_strategy": ["bike"]},
    )

    assert response.status_code == 302
    with connect(db) as conn:
        itinerary = conn.execute("SELECT covered_count FROM itineraries WHERE rank = 1").fetchone()
        assert itinerary["covered_count"] == 2


def test_delete_plan_requires_exact_confirmation_name(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)
    client = app.test_client()
    client.post(
        "/plans/new",
        data={
            "name": "delete-me",
            "selected_dates": [date],
            "max_movies_per_day": "1",
            "film_title": [title],
            "priority": ["5"],
        },
    )
    with connect(db) as conn:
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'delete-me'").fetchone()["id"]

    response = client.post(f"/plans/{plan_id}/delete", data={"confirm_name": "wrong"})

    assert response.status_code == 302
    with connect(db) as conn:
        count = conn.execute("SELECT COUNT(*) FROM planning_runs WHERE id = ?", (plan_id,)).fetchone()[0]
        assert count == 1


def test_delete_plan_removes_plan_and_wishlist(tmp_path):
    db = tmp_path / "web.sqlite"
    title, date = _seed_db(db)
    app = create_app(db)
    client = app.test_client()
    client.post(
        "/plans/new",
        data={
            "name": "delete-me",
            "selected_dates": [date],
            "max_movies_per_day": "1",
            "film_title": [title],
            "priority": ["5"],
        },
    )
    with connect(db) as conn:
        plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = 'delete-me'").fetchone()["id"]

    response = client.post(f"/plans/{plan_id}/delete", data={"confirm_name": "delete-me"})

    assert response.status_code == 302
    with connect(db) as conn:
        plan_count = conn.execute("SELECT COUNT(*) FROM planning_runs WHERE id = ?", (plan_id,)).fetchone()[0]
        wishlist_count = conn.execute(
            "SELECT COUNT(*) FROM wishlist_items WHERE planning_run_id = ?",
            (plan_id,),
        ).fetchone()[0]
        assert plan_count == 0
        assert wishlist_count == 0
