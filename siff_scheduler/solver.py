from __future__ import annotations

import datetime as dt
import json

from .text_utils import iso_now
from .transfers import choose_transfer


def _require_ortools():
    try:
        from ortools.sat.python import cp_model
    except ModuleNotFoundError as exc:
        raise RuntimeError("OR-Tools is not installed. Run `.venv/bin/python -m pip install -r requirements.txt`.") from exc
    return cp_model


def _load_plan(conn, plan_name: str):
    plan = conn.execute("SELECT * FROM planning_runs WHERE name = ?", (plan_name,)).fetchone()
    if not plan:
        raise ValueError(f"Unknown plan: {plan_name}")
    return plan, set(json.loads(plan["selected_dates_json"]))


def _load_candidates(conn, plan_id: int, selected_dates: set[str]) -> list[dict]:
    rows = conn.execute(
        """
        SELECT
            s.id AS screening_id,
            s.starts_at,
            s.ends_at,
            s.screening_date,
            s.hall,
            s.screening_type,
            f.title AS film_title,
            f.normalized_title,
            v.id AS venue_id,
            v.name AS venue_name,
            v.entry_buffer_min,
            v.exit_buffer_min,
            w.priority,
            w.must_watch
        FROM screenings s
        JOIN films f ON f.id = s.film_id
        JOIN venues v ON v.id = s.venue_id
        JOIN wishlist_items w ON w.film_id = f.id
        WHERE w.planning_run_id = ?
        ORDER BY s.starts_at, f.title
        """,
        (plan_id,),
    ).fetchall()
    candidates = []
    for row in rows:
        if row["screening_date"] not in selected_dates:
            continue
        item = dict(row)
        item["start_dt"] = dt.datetime.fromisoformat(row["starts_at"])
        item["end_dt"] = dt.datetime.fromisoformat(row["ends_at"])
        candidates.append(item)
    return candidates


def _transition(conn, first: dict, second: dict) -> tuple[bool, dict | None, int | None]:
    if second["start_dt"] < first["end_dt"]:
        return False, None, None
    available = int((second["start_dt"] - first["end_dt"]).total_seconds() // 60)
    max_safe = available - first["exit_buffer_min"] - second["entry_buffer_min"]
    if max_safe < 0:
        return False, None, None
    option = choose_transfer(conn, first["venue_id"], second["venue_id"], max_safe)
    if not option:
        return False, None, None
    slack = max_safe - option["safe_min"]
    return True, option, slack


def _risk_for(option: dict | None, slack: int | None) -> str:
    if option is None:
        return "none"
    if slack is None or slack < 10 or option.get("reliability") == "low":
        return "high"
    if slack < 20 or option.get("mode") == "taxi" or option.get("reliability") == "medium":
        return "medium"
    return "low"


def _selected_summary(conn, selected: list[dict], wishlist: list[dict]) -> dict:
    selected_sorted = sorted(selected, key=lambda item: (item["screening_date"], item["start_dt"]))
    days: dict[str, list[dict]] = {}
    for item in selected_sorted:
        days.setdefault(item["screening_date"], []).append(item)

    day_summaries = []
    risk_order = {"none": 0, "low": 1, "medium": 2, "high": 3}
    overall_risk = "none"
    incoming_by_screening: dict[int, dict] = {}
    for day_index, (date, items) in enumerate(sorted(days.items()), start=1):
        screenings = []
        previous = None
        for seq, item in enumerate(items, start=1):
            incoming = {"transfer": None, "slack_min": None, "risk": "none"}
            if previous is not None:
                ok, option, slack = _transition(conn, previous, item)
                risk = _risk_for(option, slack) if ok else "high"
                incoming = {"transfer": option, "slack_min": slack, "risk": risk}
                if risk_order[risk] > risk_order[overall_risk]:
                    overall_risk = risk
            incoming_by_screening[item["screening_id"]] = incoming
            screenings.append(
                {
                    "screening_id": item["screening_id"],
                    "film": item["film_title"],
                    "venue": item["venue_name"],
                    "hall": item["hall"],
                    "starts_at": item["starts_at"],
                    "ends_at": item["ends_at"],
                    "incoming": incoming,
                }
            )
            previous = item
        day_summaries.append({"date": date, "day_order": day_index, "screenings": screenings})

    covered = {item["normalized_title"] for item in selected_sorted}
    uncovered = []
    for row in wishlist:
        if row["normalized_title"] in covered:
            continue
        if row["film_id"] is None:
            reason = "unmatched_title"
        else:
            reason = "conflict_or_lower_priority_tradeoff"
        uncovered.append({"title": row["film_title"], "reason": reason})

    return {
        "days": day_summaries,
        "covered": sorted({item["film_title"] for item in selected_sorted}),
        "uncovered": uncovered,
        "risk_level": overall_risk if overall_risk != "none" else "low",
        "incoming_by_screening": incoming_by_screening,
    }


def solve_plan(conn, plan_name: str, top_k: int) -> dict[str, int]:
    cp_model = _require_ortools()
    plan, selected_dates = _load_plan(conn, plan_name)
    candidates = _load_candidates(conn, plan["id"], selected_dates)
    if not candidates:
        raise ValueError(f"No candidate screenings for plan: {plan_name}")

    model = cp_model.CpModel()
    variables = [model.NewBoolVar(f"x_{item['screening_id']}") for item in candidates]

    by_film: dict[str, list[int]] = {}
    by_date: dict[str, list[int]] = {}
    for index, item in enumerate(candidates):
        by_film.setdefault(item["normalized_title"], []).append(index)
        by_date.setdefault(item["screening_date"], []).append(index)

    for indexes in by_film.values():
        model.Add(sum(variables[i] for i in indexes) <= 1)
    for indexes in by_date.values():
        model.Add(sum(variables[i] for i in indexes) <= plan["max_movies_per_day"])
    model.Add(sum(variables) >= 1)

    for i, first in enumerate(candidates):
        for j in range(i + 1, len(candidates)):
            second = candidates[j]
            if first["screening_date"] != second["screening_date"]:
                continue
            if first["start_dt"] <= second["start_dt"]:
                feasible, _, _ = _transition(conn, first, second)
            else:
                feasible, _, _ = _transition(conn, second, first)
            if not feasible:
                model.Add(variables[i] + variables[j] <= 1)

    objective_terms = []
    for index, item in enumerate(candidates):
        score = 100_000 + int(item["priority"]) * 1_000 + int(item["must_watch"]) * 5_000
        objective_terms.append(score * variables[index])
    model.Maximize(sum(objective_terms))

    conn.execute("DELETE FROM itineraries WHERE planning_run_id = ?", (plan["id"],))
    wishlist = conn.execute(
        "SELECT film_title, normalized_title, film_id FROM wishlist_items WHERE planning_run_id = ?",
        (plan["id"],),
    ).fetchall()

    found = 0
    for rank in range(1, top_k + 1):
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 10
        status = solver.Solve(model)
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            break
        selected_indexes = [i for i, variable in enumerate(variables) if solver.Value(variable)]
        if not selected_indexes:
            break
        selected = [candidates[i] for i in selected_indexes]
        summary = _selected_summary(conn, selected, [dict(row) for row in wishlist])
        covered_count = len({item["normalized_title"] for item in selected})
        priority_score = sum(int(item["priority"]) for item in selected)
        cur = conn.execute(
            """
            INSERT INTO itineraries(
                planning_run_id, rank, score, covered_count, priority_score,
                risk_level, summary_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan["id"],
                rank,
                int(solver.ObjectiveValue()),
                covered_count,
                priority_score,
                summary["risk_level"],
                json.dumps({k: v for k, v in summary.items() if k != "incoming_by_screening"}, ensure_ascii=False),
                iso_now(),
            ),
        )
        itinerary_id = cur.lastrowid
        day_order_by_date = {
            item["date"]: item["day_order"] for item in summary["days"]
        }
        sequence_counter: dict[str, int] = {}
        for item in sorted(selected, key=lambda row: (row["screening_date"], row["start_dt"])):
            date = item["screening_date"]
            sequence_counter[date] = sequence_counter.get(date, 0) + 1
            incoming = summary["incoming_by_screening"][item["screening_id"]]
            transfer = incoming["transfer"]
            conn.execute(
                """
                INSERT INTO itinerary_screenings(
                    itinerary_id, screening_id, day_order, sequence_order,
                    incoming_transfer_id, incoming_slack_min, incoming_risk
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    itinerary_id,
                    item["screening_id"],
                    day_order_by_date[date],
                    sequence_counter[date],
                    transfer.get("id") if transfer else None,
                    incoming["slack_min"],
                    incoming["risk"],
                ),
            )
        found += 1
        model.Add(sum(variables[i] for i in selected_indexes) <= len(selected_indexes) - 1)

    conn.commit()
    return {"itineraries": found}


def render_itinerary_markdown(conn, plan_name: str, rank: int) -> str:
    plan = conn.execute("SELECT id FROM planning_runs WHERE name = ?", (plan_name,)).fetchone()
    if not plan:
        raise ValueError(f"Unknown plan: {plan_name}")
    itinerary = conn.execute(
        "SELECT * FROM itineraries WHERE planning_run_id = ? AND rank = ?",
        (plan["id"], rank),
    ).fetchone()
    if not itinerary:
        raise ValueError(f"No itinerary rank {rank} for plan {plan_name}")
    summary = json.loads(itinerary["summary_json"])
    lines = [
        f"# {plan_name} itinerary #{rank}",
        "",
        f"- Covered: {itinerary['covered_count']}",
        f"- Priority score: {itinerary['priority_score']}",
        f"- Risk: {itinerary['risk_level']}",
        "",
    ]
    for day in summary["days"]:
        lines.append(f"## {day['date']}")
        for screening in day["screenings"]:
            start = dt.datetime.fromisoformat(screening["starts_at"]).strftime("%H:%M")
            end = dt.datetime.fromisoformat(screening["ends_at"]).strftime("%H:%M")
            incoming = screening["incoming"]
            if incoming["transfer"]:
                transfer = incoming["transfer"]
                lines.append(
                    f"  - transfer: {transfer['mode']} {transfer['safe_min']} min safe, "
                    f"slack {incoming['slack_min']} min, risk {incoming['risk']}"
                )
            lines.append(
                f"- {start}-{end} {screening['film']} @ {screening['venue']} {screening['hall'] or ''}".rstrip()
            )
        lines.append("")
    if summary["uncovered"]:
        lines.append("## Uncovered")
        for item in summary["uncovered"]:
            lines.append(f"- {item['title']}: {item['reason']}")
    return "\n".join(lines)

