from __future__ import annotations

import argparse
from pathlib import Path

from .db import DEFAULT_DB, connect, init_db
from .importers import create_plan, import_screenings, import_venues
from .solver import render_itinerary_markdown, solve_plan
from .transfers import export_transfer_pairs, import_transfers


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


def cmd_solve(args) -> None:
    init_db(_db_path(args))
    with connect(_db_path(args)) as conn:
        stats = solve_plan(conn, args.plan, args.top_k)
    print(f"generated {stats['itineraries']} itineraries")


def cmd_show_itinerary(args) -> None:
    with connect(_db_path(args)) as conn:
        print(render_itinerary_markdown(conn, args.plan, args.rank))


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

    p = sub.add_parser("solve")
    p.add_argument("--plan", required=True)
    p.add_argument("--top-k", type=int, default=5)
    add_db(p)
    p.set_defaults(func=cmd_solve)

    p = sub.add_parser("show-itinerary")
    p.add_argument("--plan", required=True)
    p.add_argument("--rank", type=int, default=1)
    p.add_argument("--format", choices=["markdown"], default="markdown")
    add_db(p)
    p.set_defaults(func=cmd_show_itinerary)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
