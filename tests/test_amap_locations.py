import csv
import sqlite3

from siff_scheduler import amap
from siff_scheduler.amap import TransitRoute, VenueLocation, _location_for, _route_mode, fill_staged_transfer_csv
from siff_scheduler.db import init_db


class FakeAmapClient:
    def __init__(self):
        self.calls = 0

    def geocode(self, name, district=None, address=None):
        self.calls += 1
        return VenueLocation(
            name=name,
            location="121.429669,31.202556",
            formatted_address="SFC上海影城(上海SHO杜比剧场) 新华路160号",
            source="amap_poi",
            poi_name="SFC上海影城(上海SHO杜比剧场)",
        )


def test_init_db_migrates_venue_amap_location_columns(tmp_path):
    db = tmp_path / "old.sqlite"
    conn = sqlite3.connect(db)
    conn.execute(
        """
        CREATE TABLE venues (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE,
            normalized_name TEXT NOT NULL UNIQUE,
            district TEXT,
            address TEXT,
            entry_buffer_min INTEGER NOT NULL DEFAULT 10,
            exit_buffer_min INTEGER NOT NULL DEFAULT 8,
            notes TEXT
        )
        """
    )
    conn.commit()
    conn.close()

    init_db(db)

    conn = sqlite3.connect(db)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(venues)").fetchall()}
    assert {
        "amap_location",
        "amap_poi_name",
        "amap_formatted_address",
        "amap_location_source",
        "amap_location_verified_at",
    } <= columns
    conn.close()


def test_location_for_persists_and_reuses_amap_location(tmp_path):
    db = tmp_path / "test.sqlite"
    init_db(db)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        INSERT INTO venues(name, normalized_name, district, address)
        VALUES ('上海影城SHO', '上海影城sho', '长宁区', '新华路160号')
        """
    )
    conn.commit()
    venue = dict(conn.execute("SELECT * FROM venues WHERE name = '上海影城SHO'").fetchone())
    client = FakeAmapClient()

    location = _location_for(conn, client, {}, venue)

    assert location.location == "121.429669,31.202556"
    assert client.calls == 1
    saved = conn.execute("SELECT * FROM venues WHERE name = '上海影城SHO'").fetchone()
    assert saved["amap_location"] == "121.429669,31.202556"
    assert saved["amap_poi_name"] == "SFC上海影城(上海SHO杜比剧场)"
    assert saved["amap_location_source"] == "amap_poi"

    reused = _location_for(conn, client, {}, dict(saved))

    assert reused.location == "121.429669,31.202556"
    assert reused.source == "amap_poi"
    assert client.calls == 1
    conn.close()


def test_route_mode_does_not_emit_mixed_for_bus_only_routes():
    assert _route_mode(["地铁1号线(人民广场-徐家汇)"]) == "metro"
    assert _route_mode(["930路(人民广场-上海火车站)"]) == "unsupported"
    assert _route_mode([]) == "walk"


def test_staged_transfer_generation_skips_walk_and_bike_for_long_public_routes(tmp_path, monkeypatch):
    db = tmp_path / "test.sqlite"
    init_db(db)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    conn.executemany(
        """
        INSERT INTO venues(name, normalized_name, amap_location)
        VALUES (?, ?, ?)
        """,
        [
            ("A", "a", "121.1,31.1"),
            ("B", "b", "121.2,31.2"),
            ("C", "c", "121.3,31.3"),
        ],
    )
    conn.commit()
    in_path = tmp_path / "pairs.csv"
    with in_path.open("w", encoding="utf-8", newline="") as handle:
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
        writer.writerow({"venue_a": "A", "venue_b": "B", "mode": "metro"})
        writer.writerow({"venue_a": "A", "venue_b": "C", "mode": "metro"})

    class FakeRouteClient:
        def __init__(self, key, city="上海"):
            self.calls = []

        def transit_route(self, origin, destination, route_date=None, route_time=None):
            self.calls.append(("transit", origin.name, destination.name))
            typical_min = 20 if destination.name == "B" else 45
            return TransitRoute("metro", typical_min, "medium", "地铁", "fake:transit")

        def walking_route(self, origin, destination):
            self.calls.append(("walk", origin.name, destination.name))
            return TransitRoute("walk", 12, "high", "步行", "fake:walking")

        def bicycling_route(self, origin, destination):
            self.calls.append(("bike", origin.name, destination.name))
            return TransitRoute("bike", 8, "high", "骑行", "fake:bicycling")

    clients = []

    def fake_client(*args, **kwargs):
        client = FakeRouteClient(*args, **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(amap, "AmapClient", fake_client)
    out_path = tmp_path / "routes.csv"

    stats = fill_staged_transfer_csv(conn, in_path, out_path, "key", public_threshold_min=30)

    rows = list(csv.DictReader(out_path.open(encoding="utf-8", newline="")))
    assert stats["public_filled"] == 2
    assert stats["short_public"] == 1
    assert stats["long_public"] == 1
    assert stats["walk_filled"] == 1
    assert stats["bike_filled"] == 1
    assert [(row["venue_a"], row["venue_b"], row["mode"]) for row in rows] == [
        ("A", "B", "metro"),
        ("A", "B", "walk"),
        ("A", "B", "bike"),
        ("A", "C", "metro"),
    ]
