from __future__ import annotations

import argparse
import os
from pathlib import Path

from .amap import fill_staged_transfer_csv, fill_transfer_csv, fill_venue_locations
from .db import DEFAULT_DB, connect, init_db
from .importers import create_plan, import_screenings, import_venues
from .solver import render_itinerary_markdown, solve_plan
from .text_utils import normalize_venue_name
from .transfers import canonical_pair, export_transfer_pairs, import_transfers


def _db_path(args) -> Path:
    return Path(getattr(args, "db", DEFAULT_DB))


def cmd_init_db(args) -> None:
    init_db(_db_path(args))
    print(f"initialized {_db_path(args)}")


def cmd_import_venues(args) -> None:
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        count = import_venues(conn, Path(args.path))
    print(f"imported {count} venues")


def cmd_import_screenings(args) -> None:
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = import_screenings(conn, Path(args.path), args.year)
    print(f"imported {stats['screenings']} screenings")


def cmd_create_plan(args) -> None:
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = create_plan(conn, Path(args.path), args.name, args.max_per_day)
    print(
        f"created plan {args.name}: {stats['dates']} dates, "
        f"{stats['matched']}/{stats['wishlist']} wishlist films matched"
    )


def cmd_export_transfer_pairs(args) -> None:
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = export_transfer_pairs(conn, args.plan, args.gap_min, Path(args.out))
    print(f"exported {stats['pairs']} transfer pairs to {args.out}")


def cmd_import_transfers(args) -> None:
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = import_transfers(conn, Path(args.path))
    print(f"imported {stats['transfers']} transfers")


def cmd_fill_transfer_routes(args) -> None:
    key = args.amap_key or os.environ.get("AMAP_KEY")
    if not key:
        raise SystemExit("Missing Amap key. Pass --amap-key or set AMAP_KEY.")
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = fill_transfer_csv(
            conn,
            Path(args.input),
            Path(args.out),
            key,
            city=args.city,
            route_date=args.route_date,
            route_time=args.route_time,
            include_driving=args.include_driving,
            include_bicycling=args.include_bicycling,
            overwrite=args.overwrite,
        )
        import_stats = None
        if args.import_db:
            import_stats = import_transfers(conn, Path(args.out))
    print(
        f"filled {stats['filled']} transfer routes to {args.out} "
        f"({stats['skipped']} skipped, {stats['geocoded']} venues geocoded)"
    )
    if import_stats is not None:
        print(f"imported {import_stats['transfers']} transfers into {_db_path(args)}")


def cmd_fill_staged_transfer_routes(args) -> None:
    key = args.amap_key or os.environ.get("AMAP_KEY")
    if not key:
        raise SystemExit("Missing Amap key. Pass --amap-key or set AMAP_KEY.")
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = fill_staged_transfer_csv(
            conn,
            Path(args.input),
            Path(args.out),
            key,
            city=args.city,
            route_date=args.route_date,
            route_time=args.route_time,
            public_threshold_min=args.public_threshold_min,
            include_walking=not args.no_walking,
            include_bicycling=not args.no_bicycling,
            overwrite=args.overwrite,
            limit=args.limit,
            request_delay_sec=args.request_delay_sec,
        )
    print(
        f"staged routes processed {stats['rows']} pairs to {args.out} "
        f"(public filled {stats['public_filled']}, public reused {stats['public_skipped']}, "
        f"short public {stats['short_public']}, long public {stats['long_public']}, "
        f"walk {stats['walk_filled']}, bike {stats['bike_filled']}, "
        f"{stats['geocoded']} venues geocoded)"
    )


def cmd_fill_venue_locations(args) -> None:
    key = args.amap_key or os.environ.get("AMAP_KEY")
    if not key:
        raise SystemExit("Missing Amap key. Pass --amap-key or set AMAP_KEY.")
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = fill_venue_locations(conn, key, city=args.city, overwrite=args.overwrite)
    print(
        f"filled {stats['filled']} venue locations in {_db_path(args)} "
        f"({stats['skipped']} skipped, {stats['venues']} venues total)"
    )


def cmd_solve(args) -> None:
    init_db(_db_path(args))
    allowed_modes = None
    if args.modes:
        allowed_modes = {mode.strip() for mode in args.modes.split(",") if mode.strip()}
    with connect(_db_path(args)) as conn:
        mode_overrides = _parse_taxi_pairs(conn, args.taxi_pairs, allowed_modes)
        stats = solve_plan(
            conn,
            args.plan,
            args.top_k,
            min_buffer_min=args.min_buffer_min,
            allowed_modes=allowed_modes,
            mode_overrides=mode_overrides,
        )
    print(f"generated {stats['itineraries']} itineraries")


def _parse_taxi_pairs(
    conn,
    value: str | None,
    allowed_modes: set[str] | None,
) -> dict[tuple[int, int], set[str]]:
    if not value:
        return {}
    override_modes = set(allowed_modes) if allowed_modes is not None else {"metro", "walk"}
    override_modes.add("taxi")
    overrides: dict[tuple[int, int], set[str]] = {}
    for raw_pair in value.split(";"):
        raw_pair = raw_pair.strip()
        if not raw_pair:
            continue
        if "->" in raw_pair:
            left, right = raw_pair.split("->", 1)
        elif ":" in raw_pair:
            left, right = raw_pair.split(":", 1)
        else:
            raise SystemExit(f"Invalid taxi pair: {raw_pair}. Use A:B or A->B.")
        first_id = _venue_id(conn, left.strip())
        second_id = _venue_id(conn, right.strip())
        overrides[canonical_pair(first_id, second_id)] = set(override_modes)
    return overrides


def _venue_id(conn, name: str) -> int:
    row = conn.execute("SELECT id FROM venues WHERE name = ?", (name,)).fetchone()
    if row:
        return int(row["id"])
    row = conn.execute(
        "SELECT id FROM venues WHERE normalized_name = ?",
        (normalize_venue_name(name),),
    ).fetchone()
    if row:
        return int(row["id"])
    raise SystemExit(f"Unknown venue in taxi pair: {name}")


def cmd_show_itinerary(args) -> None:
    with connect(_db_path(args)) as conn:
        print(render_itinerary_markdown(conn, args.plan, args.rank))


def cmd_web(args) -> None:
    from .web import create_app

    app = create_app(_db_path(args))
    app.run(host=args.host, port=args.port, debug=args.debug)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="siff_scheduler")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_db(p):
        p.add_argument("--db", default=str(DEFAULT_DB), help="SQLite database path")

    p = sub.add_parser("init-db")
    add_db(p)
    p.set_defaults(func=cmd_init_db)

    p = sub.add_parser("import-venues")
    p.add_argument("path")
    add_db(p)
    p.set_defaults(func=cmd_import_venues)

    p = sub.add_parser("import-screenings")
    p.add_argument("path")
    p.add_argument("--year", type=int, required=True)
    add_db(p)
    p.set_defaults(func=cmd_import_screenings)

    p = sub.add_parser("create-plan")
    p.add_argument("path")
    p.add_argument("--name", required=True)
    p.add_argument("--max-per-day", type=int, default=4)
    add_db(p)
    p.set_defaults(func=cmd_create_plan)

    p = sub.add_parser("export-transfer-pairs")
    p.add_argument("--plan", required=True)
    p.add_argument("--gap-min", type=int, default=90)
    p.add_argument("--out", required=True)
    add_db(p)
    p.set_defaults(func=cmd_export_transfer_pairs)

    p = sub.add_parser("import-transfers")
    p.add_argument("path")
    add_db(p)
    p.set_defaults(func=cmd_import_transfers)

    p = sub.add_parser("fill-transfer-routes")
    p.add_argument("input")
    p.add_argument("--out", required=True)
    p.add_argument("--amap-key", help="Amap Web Service API key; defaults to AMAP_KEY")
    p.add_argument("--city", default="上海")
    p.add_argument("--route-date", help="Optional transit departure date, e.g. 2026-06-14")
    p.add_argument("--route-time", help="Optional transit departure time, e.g. 17:30")
    p.add_argument("--include-driving", action="store_true", help="Also write taxi/driving routes")
    p.add_argument("--include-bicycling", action="store_true", help="Also write bicycling routes")
    p.add_argument("--import-db", action="store_true", help="Import the filled routes into the SQLite database")
    p.add_argument("--overwrite", action="store_true")
    add_db(p)
    p.set_defaults(func=cmd_fill_transfer_routes)

    p = sub.add_parser("fill-staged-transfer-routes")
    p.add_argument("input")
    p.add_argument("--out", required=True)
    p.add_argument("--amap-key", help="Amap Web Service API key; defaults to AMAP_KEY")
    p.add_argument("--city", default="上海")
    p.add_argument("--route-date", help="Optional transit departure date, e.g. 2026-06-14")
    p.add_argument("--route-time", help="Optional transit departure time, e.g. 17:30")
    p.add_argument("--public-threshold-min", type=int, default=30)
    p.add_argument("--no-walking", action="store_true", help="Do not generate walking rows for short public pairs")
    p.add_argument("--no-bicycling", action="store_true", help="Do not generate bicycling rows for short public pairs")
    p.add_argument("--limit", type=int, help="Maximum input pairs to process in this run")
    p.add_argument("--request-delay-sec", type=float, default=0.0, help="Sleep after each Amap route request")
    p.add_argument("--overwrite", action="store_true")
    add_db(p)
    p.set_defaults(func=cmd_fill_staged_transfer_routes)

    p = sub.add_parser("fill-venue-locations")
    p.add_argument("--amap-key", help="Amap Web Service API key; defaults to AMAP_KEY")
    p.add_argument("--city", default="上海")
    p.add_argument("--overwrite", action="store_true")
    add_db(p)
    p.set_defaults(func=cmd_fill_venue_locations)

    p = sub.add_parser("solve")
    p.add_argument("--plan", required=True)
    p.add_argument("--top-k", type=int, default=5)
    p.add_argument("--min-buffer-min", type=int, default=10, help="Minimum remaining minutes after travel; may be negative")
    p.add_argument("--modes", help="Comma-separated allowed transfer modes, e.g. metro,walk,bike,taxi")
    p.add_argument(
        "--taxi-pairs",
        help="Semicolon-separated venue pairs where taxi is also allowed, e.g. A:B;C->D",
    )
    add_db(p)
    p.set_defaults(func=cmd_solve)

    p = sub.add_parser("show-itinerary")
    p.add_argument("--plan", required=True)
    p.add_argument("--rank", type=int, default=1)
    p.add_argument("--format", choices=["markdown"], default="markdown")
    add_db(p)
    p.set_defaults(func=cmd_show_itinerary)

    p = sub.add_parser("web")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5050)
    p.add_argument("--debug", action="store_true")
    add_db(p)
    p.set_defaults(func=cmd_web)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
