from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path

from .text_utils import (
    iso_now,
    normalize_title,
    normalize_venue_name,
    parse_local_time,
    parse_schedule_date,
    parse_target_date,
)


def parse_theatre_list(path: Path) -> list[dict[str, str | None]]:
    venues: list[dict[str, str | None]] = []
    district: str | None = None
    pending: dict[str, str | None] | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("### "):
            district = line.removeprefix("### ").strip()
            continue
        match = re.match(r"\*\s+\*\*(.+?)\*\*", line)
        if match:
            if pending:
                venues.append(pending)
            pending = {"name": match.group(1).strip(), "district": district, "address": None}
            continue
        if pending and line:
            pending["address"] = line
            venues.append(pending)
            pending = None
    if pending:
        venues.append(pending)
    return venues


def import_venues(conn, path: Path) -> int:
    count = 0
    for venue in parse_theatre_list(path):
        conn.execute(
            """
            INSERT INTO venues(name, normalized_name, district, address)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(name) DO UPDATE SET
                district=excluded.district,
                address=excluded.address
            """,
            (
                venue["name"],
                normalize_venue_name(str(venue["name"])),
                venue["district"],
                venue["address"],
            ),
        )
        count += 1
    conn.commit()
    return count


def _upsert_venue(conn, name: str) -> int:
    normalized = normalize_venue_name(name)
    conn.execute(
        """
        INSERT INTO venues(name, normalized_name)
        VALUES (?, ?)
        ON CONFLICT(normalized_name) DO NOTHING
        """,
        (name, normalized),
    )
    return conn.execute("SELECT id FROM venues WHERE normalized_name = ?", (normalized,)).fetchone()["id"]


def _parse_duration(value: str) -> int | None:
    match = re.search(r"(\d+)", value or "")
    return int(match.group(1)) if match else None


def _upsert_film(conn, row: dict[str, str]) -> int:
    title = row["中文名"].strip()
    normalized = normalize_title(title)
    conn.execute(
        """
        INSERT INTO films(title, normalized_title, original_title, duration_min, director, country)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(normalized_title) DO UPDATE SET
            original_title=COALESCE(films.original_title, excluded.original_title),
            duration_min=COALESCE(films.duration_min, excluded.duration_min),
            director=COALESCE(films.director, excluded.director),
            country=COALESCE(films.country, excluded.country)
        """,
        (
            title,
            normalized,
            row.get("英文名") or None,
            _parse_duration(row.get("片长", "")),
            row.get("导演") or None,
            row.get("制片国家/地区") or None,
        ),
    )
    return conn.execute("SELECT id FROM films WHERE normalized_title = ?", (normalized,)).fetchone()["id"]


def import_screenings(conn, path: Path, year: int) -> dict[str, int]:
    rows = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            rows += 1
            screening_date = parse_schedule_date(year, row["日期"])
            starts_at = parse_local_time(screening_date, row["开始时间"])
            ends_at = parse_local_time(screening_date, row["结束时间"])
            if ends_at <= starts_at:
                ends_at += dt.timedelta(days=1)
            film_id = _upsert_film(conn, row)
            venue_id = _upsert_venue(conn, row["影院"].strip())
            source_ref = "|".join(
                [
                    row.get("影片id", "").strip(),
                    screening_date.isoformat(),
                    row.get("开始时间", "").strip(),
                    row.get("影院", "").strip(),
                    row.get("影厅", "").strip(),
                ]
            )
            conn.execute(
                """
                INSERT INTO screenings(
                    film_id, venue_id, source_ref, unit, starts_at, ends_at,
                    screening_date, hall, screening_type, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source_ref) DO UPDATE SET
                    film_id=excluded.film_id,
                    venue_id=excluded.venue_id,
                    starts_at=excluded.starts_at,
                    ends_at=excluded.ends_at,
                    screening_date=excluded.screening_date,
                    hall=excluded.hall,
                    screening_type=excluded.screening_type,
                    notes=excluded.notes
                """,
                (
                    film_id,
                    venue_id,
                    source_ref,
                    row.get("单元") or None,
                    starts_at.isoformat(),
                    ends_at.isoformat(),
                    screening_date.isoformat(),
                    row.get("影厅") or None,
                    row.get("场次类型") or None,
                    row.get("备注") if row.get("备注") != "N/A" else None,
                ),
            )
    conn.commit()
    return {"screenings": rows}


def parse_target_file(path: Path) -> tuple[list[str], list[str]]:
    dates: list[str] = []
    titles: list[str] = []
    section = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("###"):
            section = line
            continue
        match = re.match(r"\*\s+(.+)", line)
        if not match:
            continue
        value = match.group(1).strip()
        if "日期" in (section or ""):
            dates.append(parse_target_date(value))
        elif "目标" in (section or ""):
            titles.append(value)
    return dates, titles


def create_plan(conn, path: Path, name: str, max_per_day: int) -> dict[str, int]:
    dates, titles = parse_target_file(path)
    conn.execute(
        """
        INSERT INTO planning_runs(name, selected_dates_json, max_movies_per_day, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
            selected_dates_json=excluded.selected_dates_json,
            max_movies_per_day=excluded.max_movies_per_day
        """,
        (name, json.dumps(dates, ensure_ascii=False), max_per_day, iso_now()),
    )
    plan_id = conn.execute("SELECT id FROM planning_runs WHERE name = ?", (name,)).fetchone()["id"]
    conn.execute("DELETE FROM wishlist_items WHERE planning_run_id = ?", (plan_id,))
    matched = 0
    for title in titles:
        normalized = normalize_title(title)
        film = conn.execute("SELECT id FROM films WHERE normalized_title = ?", (normalized,)).fetchone()
        if film:
            matched += 1
        conn.execute(
            """
            INSERT INTO wishlist_items(planning_run_id, film_title, normalized_title, film_id)
            VALUES (?, ?, ?, ?)
            """,
            (plan_id, title, normalized, film["id"] if film else None),
        )
    conn.commit()
    return {"plan_id": plan_id, "dates": len(dates), "wishlist": len(titles), "matched": matched}
