from pathlib import Path

from siff_scheduler.db import connect, init_db
from siff_scheduler.importers import create_plan, import_screenings, import_venues


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source"


def test_2025_target_matches_all_titles(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    with connect(db) as conn:
        import_venues(conn, SOURCE / "theatre-list.md")
        import_screenings(conn, SOURCE / "2025/2025schedule.csv", 2025)
        stats = create_plan(conn, SOURCE / "2025/2025target.md", "target", 4)
        assert stats["wishlist"] == 14
        assert stats["matched"] == 14
        count = conn.execute(
            """
            SELECT COUNT(*)
            FROM screenings s
            JOIN wishlist_items w ON w.film_id = s.film_id
            JOIN planning_runs p ON p.id = w.planning_run_id
            WHERE p.name = 'target'
              AND s.screening_date IN ('2025-06-13', '2025-06-14', '2025-06-15', '2025-06-21', '2025-06-22')
            """
        ).fetchone()[0]
        assert count == 46
