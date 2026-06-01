from __future__ import annotations

import datetime as dt
import json

from .text_utils import iso_now
from .transfers import canonical_pair, choose_transfer


SOLVER_PROFILES = {
    "conservative": {
        "time_field": "safe_min",
        "use_venue_buffers": True,
        "grace_min": 0,
        "prefer_mode_priority": True,
        "allowed_modes": None,
        "mode_overrides": {},
    },
    "aggressive": {
        "time_field": "typical_min",
        "use_venue_buffers": False,
        "grace_min": 3,
        "prefer_mode_priority": False,
        "allowed_modes": None,
        "mode_overrides": {},
    },
}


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


def _transition(
    conn,
    first: dict,
    second: dict,
    profile: dict | None = None,
) -> tuple[bool, dict | None, int | None]:
    profile = profile or SOLVER_PROFILES["conservative"]
    if second["start_dt"] < first["end_dt"]:
        return False, None, None
    available = int((second["start_dt"] - first["end_dt"]).total_seconds() // 60)
    if profile["use_venue_buffers"]:
        available -= first["exit_buffer_min"] + second["entry_buffer_min"]
    max_transfer_min = available + profile["grace_min"]
    if max_transfer_min < 0:
        return False, None, None
    allowed_modes = _allowed_modes_for(profile, first["venue_id"], second["venue_id"])
    option = choose_transfer(
        conn,
        first["venue_id"],
        second["venue_id"],
        max_transfer_min,
        time_field=profile["time_field"],
        prefer_mode_priority=profile["prefer_mode_priority"],
        allowed_modes=allowed_modes,
    )
    if not option:
        return False, None, None
    slack = max_transfer_min - option[profile["time_field"]]
    return True, option, slack


def _allowed_modes_for(profile: dict, from_venue_id: int, to_venue_id: int) -> set[str] | None:
    if from_venue_id == to_venue_id:
        return profile.get("allowed_modes")
    pair = canonical_pair(from_venue_id, to_venue_id)
    return profile.get("mode_overrides", {}).get(pair, profile.get("allowed_modes"))


def _risk_for(option: dict | None, slack: int | None) -> str:
    if option is None:
        return "none"
    if slack is None or slack < 10 or option.get("reliability") == "low":
        return "high"
    if slack < 20 or option.get("mode") == "taxi" or option.get("reliability") == "medium":
        return "medium"
    return "low"


def _selected_summary(conn, selected: list[dict], wishlist: list[dict], profile: dict | None = None) -> dict:
    profile = profile or SOLVER_PROFILES["conservative"]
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
                ok, option, slack = _transition(conn, previous, item, profile)
                risk = _risk_for(option, slack) if ok else "high"
                incoming = {
                    "transfer": option,
                    "slack_min": slack,
                    "risk": risk,
                    "time_field": profile["time_field"],
                    "time_min": option[profile["time_field"]] if option else None,
                }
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


def solve_plan(
    conn,
    plan_name: str,
    top_k: int,
    profile: str = "conservative",
    allowed_modes: set[str] | None = None,
    mode_overrides: dict[tuple[int, int], set[str]] | None = None,
) -> dict[str, int]:
    cp_model = _require_ortools()
    if profile not in SOLVER_PROFILES:
        raise ValueError(f"Unknown solver profile: {profile}")
    solver_profile = dict(SOLVER_PROFILES[profile])
    solver_profile["allowed_modes"] = allowed_modes
    solver_profile["mode_overrides"] = mode_overrides or {}
    plan, selected_dates = _load_plan(conn, plan_name)
    candidates = _load_candidates(conn, plan["id"], selected_dates)
    if not candidates:
        raise ValueError(f"No candidate screenings for plan: {plan_name}")

    daily_paths = _build_daily_paths(conn, candidates, plan["max_movies_per_day"], solver_profile)
    model = cp_model.CpModel()
    path_variables = []
    by_date: dict[str, list[int]] = {}
    by_film: dict[str, list[int]] = {}
    objective_terms = []
    for index, path in enumerate(daily_paths):
        variable = model.NewBoolVar(f"path_{index}")
        path_variables.append(variable)
        by_date.setdefault(path["date"], []).append(index)
        for film in path["film_set"]:
            by_film.setdefault(film, []).append(index)
        objective_terms.append(path["score"] * variable)

    for indexes in by_date.values():
        model.Add(sum(path_variables[i] for i in indexes) == 1)
    for indexes in by_film.values():
        model.Add(sum(path_variables[i] for i in indexes) <= 1)
    model.Add(sum(len(path["film_set"]) * path_variables[i] for i, path in enumerate(daily_paths)) >= 1)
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
        selected_path_indexes = [i for i, variable in enumerate(path_variables) if solver.Value(variable)]
        if not selected_path_indexes:
            break
        selected = [
            screening
            for path_index in selected_path_indexes
            for screening in daily_paths[path_index]["screenings"]
        ]
        if not selected:
            break
        summary = _selected_summary(conn, selected, [dict(row) for row in wishlist], solver_profile)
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
        model.Add(sum(path_variables[i] for i in selected_path_indexes) <= len(selected_path_indexes) - 1)

    conn.commit()
    return {"itineraries": found}


def _build_daily_paths(conn, candidates: list[dict], max_per_day: int, profile: dict) -> list[dict]:
    by_date: dict[str, list[dict]] = {}
    for item in candidates:
        by_date.setdefault(item["screening_date"], []).append(item)

    paths = []
    for date, items in sorted(by_date.items()):
        day_items = sorted(items, key=lambda item: (item["start_dt"], item["end_dt"], item["film_title"]))
        date_paths = [{"date": date, "screenings": [], "film_set": set(), "score": 0}]

        def dfs(start_index: int, current: list[dict], film_set: set[str]) -> None:
            if current:
                date_paths.append(
                    {
                        "date": date,
                        "screenings": list(current),
                        "film_set": set(film_set),
                        "score": sum(_screening_score(item) for item in current),
                    }
                )
            if len(current) >= max_per_day:
                return
            previous = current[-1] if current else None
            for index in range(start_index, len(day_items)):
                item = day_items[index]
                if item["normalized_title"] in film_set:
                    continue
                if previous is not None:
                    feasible, _, _ = _transition(conn, previous, item, profile)
                    if not feasible:
                        continue
                current.append(item)
                film_set.add(item["normalized_title"])
                dfs(index + 1, current, film_set)
                film_set.remove(item["normalized_title"])
                current.pop()

        dfs(0, [], set())
        paths.extend(date_paths)
    return paths


def _screening_score(item: dict) -> int:
    return 100_000 + int(item["priority"]) * 1_000 + int(item["must_watch"]) * 5_000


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
                label = "safe" if incoming.get("time_field", "safe_min") == "safe_min" else "typical"
                transfer_min = incoming.get("time_min") or transfer[label + "_min"]
                lines.append(
                    f"  - transfer: {transfer['mode']} {transfer_min} min {label}, "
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
