from __future__ import annotations

import sqlite3
from pathlib import Path


DEFAULT_DB = Path("data/local/siff.sqlite")


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS films (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    normalized_title TEXT NOT NULL UNIQUE,
    original_title TEXT,
    duration_min INTEGER,
    director TEXT,
    country TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS venues (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    normalized_name TEXT NOT NULL UNIQUE,
    district TEXT,
    address TEXT,
    amap_location TEXT,
    amap_poi_name TEXT,
    amap_formatted_address TEXT,
    amap_location_source TEXT,
    amap_location_verified_at TEXT,
    entry_buffer_min INTEGER NOT NULL DEFAULT 10,
    exit_buffer_min INTEGER NOT NULL DEFAULT 8,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS screenings (
    id INTEGER PRIMARY KEY,
    film_id INTEGER NOT NULL REFERENCES films(id),
    venue_id INTEGER NOT NULL REFERENCES venues(id),
    source_ref TEXT NOT NULL UNIQUE,
    unit TEXT,
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL,
    screening_date TEXT NOT NULL,
    hall TEXT,
    screening_type TEXT,
    notes TEXT,
    FOREIGN KEY (film_id) REFERENCES films(id),
    FOREIGN KEY (venue_id) REFERENCES venues(id)
);

CREATE INDEX IF NOT EXISTS idx_screenings_film ON screenings(film_id);
CREATE INDEX IF NOT EXISTS idx_screenings_venue ON screenings(venue_id);
CREATE INDEX IF NOT EXISTS idx_screenings_date ON screenings(screening_date);
CREATE INDEX IF NOT EXISTS idx_screenings_start ON screenings(starts_at);

CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY,
    venue_a_id INTEGER NOT NULL REFERENCES venues(id),
    venue_b_id INTEGER NOT NULL REFERENCES venues(id),
    mode TEXT NOT NULL,
    typical_min INTEGER NOT NULL,
    reliability TEXT NOT NULL DEFAULT 'medium',
    route_summary TEXT,
    source TEXT,
    notes TEXT,
    last_verified_at TEXT,
    CHECK (venue_a_id < venue_b_id),
    UNIQUE (venue_a_id, venue_b_id, mode)
);

CREATE TABLE IF NOT EXISTS planning_runs (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    selected_dates_json TEXT NOT NULL,
    max_movies_per_day INTEGER NOT NULL DEFAULT 4,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS wishlist_items (
    id INTEGER PRIMARY KEY,
    planning_run_id INTEGER NOT NULL REFERENCES planning_runs(id) ON DELETE CASCADE,
    film_title TEXT NOT NULL,
    normalized_title TEXT NOT NULL,
    film_id INTEGER REFERENCES films(id),
    priority INTEGER NOT NULL DEFAULT 3,
    must_watch INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    UNIQUE (planning_run_id, normalized_title)
);

CREATE TABLE IF NOT EXISTS itineraries (
    id INTEGER PRIMARY KEY,
    planning_run_id INTEGER NOT NULL REFERENCES planning_runs(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL,
    score INTEGER NOT NULL,
    covered_count INTEGER NOT NULL,
    priority_score INTEGER NOT NULL,
    risk_level TEXT NOT NULL,
    summary_json TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (planning_run_id, rank)
);

CREATE TABLE IF NOT EXISTS itinerary_screenings (
    id INTEGER PRIMARY KEY,
    itinerary_id INTEGER NOT NULL REFERENCES itineraries(id) ON DELETE CASCADE,
    screening_id INTEGER NOT NULL REFERENCES screenings(id),
    day_order INTEGER NOT NULL,
    sequence_order INTEGER NOT NULL,
    incoming_transfer_id INTEGER REFERENCES transfers(id),
    incoming_slack_min INTEGER,
    incoming_risk TEXT
);
"""


def connect(db_path: Path | str = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(Path(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | str = DEFAULT_DB) -> None:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        _drop_transfer_safe_min(conn)
        _ensure_columns(
            conn,
            "venues",
            {
                "amap_location": "TEXT",
                "amap_poi_name": "TEXT",
                "amap_formatted_address": "TEXT",
                "amap_location_source": "TEXT",
                "amap_location_verified_at": "TEXT",
            },
        )


def _drop_transfer_safe_min(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(transfers)").fetchall()}
    if "safe_min" not in columns:
        return

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute(
            """
            CREATE TABLE transfers_new (
                id INTEGER PRIMARY KEY,
                venue_a_id INTEGER NOT NULL REFERENCES venues(id),
                venue_b_id INTEGER NOT NULL REFERENCES venues(id),
                mode TEXT NOT NULL,
                typical_min INTEGER NOT NULL,
                reliability TEXT NOT NULL DEFAULT 'medium',
                route_summary TEXT,
                source TEXT,
                notes TEXT,
                last_verified_at TEXT,
                CHECK (venue_a_id < venue_b_id),
                UNIQUE (venue_a_id, venue_b_id, mode)
            )
            """
        )
        conn.execute(
            """
            INSERT INTO transfers_new(
                id, venue_a_id, venue_b_id, mode, typical_min, reliability,
                route_summary, source, notes, last_verified_at
            )
            SELECT
                id, venue_a_id, venue_b_id, mode, typical_min, reliability,
                route_summary, source, notes, last_verified_at
            FROM transfers
            """
        )
        conn.execute("DROP TABLE transfers")
        conn.execute("ALTER TABLE transfers_new RENAME TO transfers")
        conn.commit()
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _ensure_columns(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    for name, definition in columns.items():
        if name not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
