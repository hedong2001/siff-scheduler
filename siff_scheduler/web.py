from __future__ import annotations

import datetime as dt
import json
from itertools import zip_longest
from pathlib import Path

from flask import (
    Flask,
    abort,
    current_app,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from .db import DEFAULT_DB, connect, init_db
from .solver import solve_plan
from .text_utils import iso_now, normalize_title
from .transfers import MODE_PRIORITY

WEEKDAY_LABELS = "一二三四五六日"


def create_app(db_path: str | Path = DEFAULT_DB) -> Flask:
    app = Flask(__name__)
    app.config["SIFF_DB_PATH"] = str(db_path)
    app.config["SECRET_KEY"] = "siff-scheduler-local-dev"
    app.jinja_env.filters["date_label"] = format_date_label
    init_db(Path(db_path))

    @app.teardown_appcontext
    def close_db(_error=None) -> None:
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.get("/")
    def index():
        return redirect(url_for("plans"))

    @app.get("/plans")
    def plans():
        conn = get_db()
        return render_template(
            "plans.html",
            plans=plan_summaries(conn),
            counts=database_counts(conn),
        )

    @app.get("/plans/new")
    def new_plan():
        conn = get_db()
        return render_template(
            "plan_form.html",
            mode="create",
            plan=None,
            wishlist=[],
            dates=[],
            available_dates=available_dates(conn),
            film_options=film_options(conn),
            errors=[],
            form={},
        )

    @app.post("/plans/new")
    def create_plan_route():
        conn = get_db()
        parsed, errors = parse_plan_form(conn)
        if errors:
            return render_template(
                "plan_form.html",
                mode="create",
                plan=None,
                wishlist=[],
                dates=parsed.get("selected_dates", []),
                available_dates=available_dates(conn),
                film_options=film_options(conn),
                errors=errors,
                form=parsed,
            ), 400
        cur = conn.execute(
            """
            INSERT INTO planning_runs(name, selected_dates_json, max_movies_per_day, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (
                parsed["name"],
                json.dumps(parsed["selected_dates"], ensure_ascii=False),
                parsed["max_movies_per_day"],
                iso_now(),
            ),
        )
        plan_id = int(cur.lastrowid)
        replace_wishlist(conn, plan_id, parsed["wishlist"])
        conn.commit()
        flash("Plan created.", "success")
        return redirect(url_for("plan_detail", plan_id=plan_id))

    @app.get("/plans/<int:plan_id>")
    def plan_detail(plan_id: int):
        conn = get_db()
        plan = load_plan(conn, plan_id)
        if plan is None:
            abort(404)
        selected_dates = json.loads(plan["selected_dates_json"])
        wishlist = wishlist_rows(conn, plan_id, selected_dates)
        return render_template(
            "plan_detail.html",
            plan=plan,
            dates=selected_dates,
            wishlist=wishlist,
            available_dates=available_dates(conn),
            film_options=film_options(conn),
            screenings=wishlist_screenings(conn, plan_id, selected_dates),
            itineraries=itineraries(conn, plan_id),
            transfer_modes=transfer_modes(conn),
            counts=database_counts(conn),
            errors=[],
            form={},
        )

    @app.post("/plans/<int:plan_id>")
    def update_plan_route(plan_id: int):
        conn = get_db()
        plan = load_plan(conn, plan_id)
        if plan is None:
            abort(404)
        parsed, errors = parse_plan_form(conn, plan_id=plan_id)
        if errors:
            selected_dates = parsed.get("selected_dates", [])
            return render_template(
                "plan_detail.html",
                plan=plan,
                dates=selected_dates,
                wishlist=parsed.get("wishlist", []),
                available_dates=available_dates(conn),
                film_options=film_options(conn),
                screenings=wishlist_screenings(conn, plan_id, selected_dates),
                itineraries=itineraries(conn, plan_id),
                transfer_modes=transfer_modes(conn),
                counts=database_counts(conn),
                errors=errors,
                form=parsed,
            ), 400
        conn.execute(
            """
            UPDATE planning_runs
            SET name = ?, selected_dates_json = ?, max_movies_per_day = ?
            WHERE id = ?
            """,
            (
                parsed["name"],
                json.dumps(parsed["selected_dates"], ensure_ascii=False),
                parsed["max_movies_per_day"],
                plan_id,
            ),
        )
        replace_wishlist(conn, plan_id, parsed["wishlist"])
        conn.execute("DELETE FROM itineraries WHERE planning_run_id = ?", (plan_id,))
        conn.commit()
        flash("Plan saved. Previous itineraries were cleared because planning inputs changed.", "success")
        return redirect(url_for("plan_detail", plan_id=plan_id))

    @app.post("/plans/<int:plan_id>/delete")
    def delete_plan_route(plan_id: int):
        conn = get_db()
        plan = load_plan(conn, plan_id)
        if plan is None:
            abort(404)
        confirm_name = request.form.get("confirm_name", "").strip()
        if confirm_name != plan["name"]:
            flash("Type the exact plan name before deleting.", "error")
            return redirect(url_for("plan_detail", plan_id=plan_id))
        conn.execute("DELETE FROM planning_runs WHERE id = ?", (plan_id,))
        conn.commit()
        flash(f"Deleted plan {plan['name']}.", "success")
        return redirect(url_for("plans"))

    @app.post("/plans/<int:plan_id>/solve")
    def solve_plan_route(plan_id: int):
        conn = get_db()
        plan = load_plan(conn, plan_id)
        if plan is None:
            abort(404)
        try:
            top_k = max(1, min(10, int(request.form.get("top_k", "5"))))
        except ValueError:
            top_k = 5
        try:
            min_buffer_min = int(request.form.get("min_buffer_min", "10"))
        except ValueError:
            min_buffer_min = 10
        allowed_modes = transport_modes_for_request(conn, request.form.getlist("transport_strategy"))
        if allowed_modes == set():
            flash("No transfer rows match that transport strategy.", "error")
            return redirect(url_for("plan_detail", plan_id=plan_id))
        try:
            stats = solve_plan(
                conn,
                plan["name"],
                top_k,
                min_buffer_min=min_buffer_min,
                allowed_modes=allowed_modes,
            )
        except Exception as exc:  # noqa: BLE001 - surface local solver failures in the UI.
            flash(str(exc), "error")
        else:
            flash(f"Generated {stats['itineraries']} itineraries.", "success")
        return redirect(url_for("plan_detail", plan_id=plan_id))

    @app.get("/films/search")
    def film_search():
        conn = get_db()
        query = request.args.get("q", "").strip()
        rows = search_films(conn, query)
        return jsonify([dict(row) for row in rows])

    return app


def get_db():
    if "db" not in g:
        g.db = connect(Path(current_app.config["SIFF_DB_PATH"]))
    return g.db


def database_counts(conn) -> dict[str, int]:
    names = ["films", "screenings", "venues", "transfers", "planning_runs", "itineraries"]
    return {name: int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]) for name in names}


def format_date_label(value: str) -> str:
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        return value
    return f"{parsed.isoformat()} 周{WEEKDAY_LABELS[parsed.weekday()]}"


def available_dates(conn) -> list[dict]:
    return [
        dict(row)
        for row in conn.execute(
            """
            SELECT screening_date AS date, COUNT(*) AS screening_count
            FROM screenings
            GROUP BY screening_date
            ORDER BY screening_date
            """
        ).fetchall()
    ]


def film_options(conn) -> list[dict]:
    return [
        dict(row)
        for row in conn.execute(
            """
            SELECT title, original_title
            FROM films
            ORDER BY title
            """
        ).fetchall()
    ]


def transfer_modes(conn) -> list[dict]:
    rows = conn.execute(
        """
        SELECT mode, COUNT(*) AS transfer_count
        FROM transfers
        GROUP BY mode
        """
    ).fetchall()
    modes = [dict(row) for row in rows]
    return sorted(modes, key=lambda item: (MODE_PRIORITY.get(item["mode"], 99), item["mode"]))


def transport_modes_for_request(conn, strategies: list[str]) -> set[str] | None:
    available_modes = {row["mode"] for row in transfer_modes(conn)}
    if not available_modes:
        return None
    if not strategies:
        strategies = ["metro"]
    requested = set(strategies)
    allowed_modes = available_modes & {"walk"}
    if "metro" in requested or "public" in requested:
        allowed_modes |= available_modes & {"metro"}
    if "bike" in strategies:
        allowed_modes |= available_modes & {"bike"}
    if "taxi" in requested or "driving" in requested:
        allowed_modes |= available_modes & {"taxi"}
    return allowed_modes


def search_films(conn, query: str) -> list:
    if not query:
        return conn.execute(
            "SELECT id, title, original_title FROM films ORDER BY title LIMIT 20"
        ).fetchall()
    like = f"%{query}%"
    return conn.execute(
        """
        SELECT id, title, original_title
        FROM films
        WHERE title LIKE ? OR original_title LIKE ?
        ORDER BY title
        LIMIT 20
        """,
        (like, like),
    ).fetchall()


def plan_summaries(conn) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            p.*,
            COUNT(DISTINCT w.id) AS wishlist_count,
            COUNT(DISTINCT CASE WHEN w.film_id IS NULL THEN w.id END) AS unmatched_count,
            COUNT(DISTINCT i.id) AS itinerary_count,
            MAX(i.covered_count) AS best_covered_count,
            MAX(i.priority_score) AS best_priority_score
        FROM planning_runs p
        LEFT JOIN wishlist_items w ON w.planning_run_id = p.id
        LEFT JOIN itineraries i ON i.planning_run_id = p.id
        GROUP BY p.id
        ORDER BY p.created_at DESC, p.id DESC
        """
    ).fetchall()
    summaries = []
    for row in rows:
        item = dict(row)
        item["dates"] = json.loads(item["selected_dates_json"])
        item["unmatched_count"] = int(item["unmatched_count"] or 0)
        item["best_covered_count"] = int(item["best_covered_count"] or 0)
        item["best_priority_score"] = int(item["best_priority_score"] or 0)
        summaries.append(item)
    return summaries


def load_plan(conn, plan_id: int):
    return conn.execute("SELECT * FROM planning_runs WHERE id = ?", (plan_id,)).fetchone()


def wishlist_rows(conn, plan_id: int, selected_dates: list[str]) -> list[dict]:
    placeholders, params = date_filter(selected_dates)
    rows = conn.execute(
        f"""
        SELECT
            w.*,
            f.title AS matched_title,
            COUNT(s.id) AS selected_screening_count
        FROM wishlist_items w
        LEFT JOIN films f ON f.id = w.film_id
        LEFT JOIN screenings s
            ON s.film_id = w.film_id
           AND ({placeholders})
        WHERE w.planning_run_id = ?
        GROUP BY w.id
        ORDER BY w.priority DESC, w.id
        """,
        (*params, plan_id),
    ).fetchall()
    return [dict(row) for row in rows]


def wishlist_screenings(conn, plan_id: int, selected_dates: list[str]) -> list[dict]:
    if not selected_dates:
        return []
    placeholders = ",".join("?" for _ in selected_dates)
    return [
        dict(row)
        for row in conn.execute(
            f"""
            SELECT
                s.id,
                s.screening_date,
                s.starts_at,
                s.ends_at,
                s.hall,
                s.screening_type,
                f.title AS film_title,
                v.name AS venue_name
            FROM wishlist_items w
            JOIN screenings s ON s.film_id = w.film_id
            JOIN films f ON f.id = s.film_id
            JOIN venues v ON v.id = s.venue_id
            WHERE w.planning_run_id = ?
              AND s.screening_date IN ({placeholders})
            ORDER BY s.screening_date, s.starts_at, f.title
            """,
            (plan_id, *selected_dates),
        ).fetchall()
    ]


def itineraries(conn, plan_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT *
        FROM itineraries
        WHERE planning_run_id = ?
        ORDER BY rank
        """,
        (plan_id,),
    ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["summary"] = json.loads(item["summary_json"] or "{}")
        items.append(item)
    return items


def date_filter(selected_dates: list[str]) -> tuple[str, list[str]]:
    if not selected_dates:
        return "0", []
    return f"s.screening_date IN ({','.join('?' for _ in selected_dates)})", selected_dates


def parse_plan_form(conn, plan_id: int | None = None) -> tuple[dict, list[str]]:
    errors: list[str] = []
    name = request.form.get("name", "").strip()
    if not name:
        errors.append("Plan name is required.")
    elif plan_name_exists(conn, name, plan_id):
        errors.append("Plan name already exists.")

    selected_dates = [value for value in request.form.getlist("selected_dates") if value]
    valid_dates = {row["date"] for row in available_dates(conn)}
    invalid_dates = sorted(set(selected_dates) - valid_dates)
    if not selected_dates:
        errors.append("Select at least one festival date.")
    if invalid_dates:
        errors.append(f"Unknown selected date: {', '.join(invalid_dates)}.")

    try:
        max_movies_per_day = int(request.form.get("max_movies_per_day", "4"))
    except ValueError:
        max_movies_per_day = 0
    if max_movies_per_day < 1 or max_movies_per_day > 8:
        errors.append("Max movies per day must be between 1 and 8.")

    wishlist = parse_wishlist(conn, errors)
    if not wishlist:
        errors.append("Add at least one wishlist film.")

    return (
        {
            "name": name,
            "selected_dates": selected_dates,
            "max_movies_per_day": max_movies_per_day or 4,
            "wishlist": wishlist,
        },
        errors,
    )


def plan_name_exists(conn, name: str, plan_id: int | None) -> bool:
    if plan_id is None:
        row = conn.execute("SELECT id FROM planning_runs WHERE name = ?", (name,)).fetchone()
    else:
        row = conn.execute(
            "SELECT id FROM planning_runs WHERE name = ? AND id != ?",
            (name, plan_id),
        ).fetchone()
    return row is not None


def parse_wishlist(conn, errors: list[str]) -> list[dict]:
    titles = request.form.getlist("film_title")
    priorities = request.form.getlist("priority")
    rows: list[dict] = []
    seen: set[str] = set()
    for title, priority_value in zip_longest(titles, priorities, fillvalue=""):
        title = title.strip()
        if not title:
            continue
        normalized = normalize_title(title)
        if not normalized:
            errors.append(f"Wishlist title is invalid: {title}.")
            continue
        if normalized in seen:
            errors.append(f"Duplicate wishlist film: {title}.")
            continue
        seen.add(normalized)
        try:
            priority = int(priority_value)
        except ValueError:
            priority = 0
        if priority < 1 or priority > 5:
            errors.append(f"Priority for {title} must be between 1 and 5.")
            priority = min(5, max(1, priority or 3))
        film = conn.execute(
            "SELECT id, title FROM films WHERE normalized_title = ?",
            (normalized,),
        ).fetchone()
        rows.append(
            {
                "film_title": title,
                "normalized_title": normalized,
                "film_id": film["id"] if film else None,
                "priority": priority,
                "matched_title": film["title"] if film else None,
                "selected_screening_count": 0,
            }
        )
    return rows


def replace_wishlist(conn, plan_id: int, rows: list[dict]) -> None:
    conn.execute("DELETE FROM wishlist_items WHERE planning_run_id = ?", (plan_id,))
    conn.executemany(
        """
        INSERT INTO wishlist_items(
            planning_run_id, film_title, normalized_title, film_id, priority, must_watch
        )
        VALUES (?, ?, ?, ?, ?, 0)
        """,
        [
            (
                plan_id,
                row["film_title"],
                row["normalized_title"],
                row["film_id"],
                row["priority"],
            )
            for row in rows
        ],
    )
