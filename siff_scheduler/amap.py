from __future__ import annotations

import csv
import json
import math
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path


AMAP_GEOCODE_URL = "https://restapi.amap.com/v3/geocode/geo"
AMAP_PLACE_TEXT_URL = "https://restapi.amap.com/v3/place/text"
AMAP_TRANSIT_URL = "https://restapi.amap.com/v3/direction/transit/integrated"
AMAP_WALKING_URL = "https://restapi.amap.com/v3/direction/walking"
AMAP_DRIVING_URL = "https://restapi.amap.com/v3/direction/driving"
AMAP_BICYCLING_URL = "https://restapi.amap.com/v4/direction/bicycling"

TRANSFER_FIELDNAMES = [
    "venue_a",
    "venue_b",
    "mode",
    "typical_min",
    "reliability",
    "route_summary",
    "source",
    "notes",
    "last_verified_at",
]


VENUE_GEOCODE_HINTS = {
    "上海影城SHO": {
        "district": "长宁区",
        "address": "新华路160号",
        "location": "121.429669,31.202556",
        "poi_name": "SFC上海影城(上海SHO杜比剧场)",
        "formatted_address": "上海市长宁区SFC上海影城(上海SHO杜比剧场)新华路160号",
    },
    "万达影城（五角场万达广场店）": {
        "district": "杨浦区",
        "address": "国宾路58号万达广场3楼",
    },
    "沪北电影院": {
        "district": "静安区",
        "address": "洛川东路500号",
    },
    "艺海剧院": {
        "district": "静安区",
        "address": "江宁路466号艺海大厦",
    },
    "寰映影城（久光中心店）": {
        "district": "静安区",
        "address": "共和新路2188号上海久光中心L5",
    },
}


class AmapError(RuntimeError):
    pass


@dataclass(frozen=True)
class VenueLocation:
    name: str
    location: str
    formatted_address: str
    source: str
    poi_name: str | None = None


@dataclass(frozen=True)
class TransitRoute:
    mode: str
    typical_min: int
    reliability: str
    route_summary: str
    source: str


class AmapClient:
    def __init__(self, key: str, city: str = "上海", timeout: int = 20):
        self.key = key
        self.city = city
        self.timeout = timeout

    def _get_json(self, url: str, params: dict[str, object]) -> dict:
        query = urllib.parse.urlencode({**params, "key": self.key, "output": "JSON"})
        for attempt in range(6):
            with urllib.request.urlopen(f"{url}?{query}", timeout=self.timeout) as response:
                data = json.load(response)
            if data.get("status") == "1" or str(data.get("errcode")) == "0":
                return data
            info = data.get("info") or data.get("errmsg") or "unknown error"
            infocode = data.get("infocode") or data.get("errcode") or "unknown code"
            if infocode == "10021" and attempt < 5:
                time.sleep(0.8 * (attempt + 1))
                continue
            raise AmapError(f"Amap request failed: {info} ({infocode})")
        raise AmapError("Amap request failed after retries")

    def geocode(self, name: str, district: str | None = None, address: str | None = None) -> VenueLocation:
        hint = VENUE_GEOCODE_HINTS.get(name, {})
        if hint.get("location"):
            return VenueLocation(
                name=name,
                location=hint["location"],
                formatted_address=hint.get("formatted_address") or name,
                source="hint",
                poi_name=hint.get("poi_name") or name,
            )
        district = hint.get("district") or district
        address = hint.get("address") or address
        district_parts = (district or "").split()
        district_cn = district_parts[0] if district_parts else ""

        poi = self._search_place(name, district_cn, address)
        if poi:
            return VenueLocation(
                name=name,
                location=poi["location"],
                formatted_address=_poi_address(poi),
                source="amap_poi",
                poi_name=poi.get("name") or name,
            )

        queries = []
        if address and district_cn:
            queries.append(f"{self.city}{district_cn}{name} {address}")
        if address:
            queries.append(f"{self.city}{name} {address}")
            queries.append(f"{self.city}{address}")
        queries.append(f"{self.city}{name}")
        queries.append(name)

        last_count = "0"
        for query in dict.fromkeys(queries):
            data = self._get_json(AMAP_GEOCODE_URL, {"address": query, "city": self.city})
            last_count = data.get("count", "0")
            geocodes = data.get("geocodes") or []
            if geocodes:
                best = self._best_geocode(geocodes, name, district_cn)
                return VenueLocation(
                    name=name,
                    location=best["location"],
                    formatted_address=best.get("formatted_address") or query,
                    source="amap_geocode",
                    poi_name=best.get("formatted_address") or name,
                )
        raise AmapError(f"No geocode found for {name} (count={last_count})")

    def _search_place(self, name: str, district_cn: str, address: str | None) -> dict | None:
        queries = [name]
        if address:
            queries.append(f"{name} {address}")
        best: dict | None = None
        for query in dict.fromkeys(queries):
            data = self._get_json(
                AMAP_PLACE_TEXT_URL,
                {
                    "keywords": query,
                    "city": self.city,
                    "citylimit": "true",
                    "offset": 10,
                    "page": 1,
                    "extensions": "base",
                },
            )
            pois = data.get("pois") or []
            if not pois:
                continue
            candidate = max(pois, key=lambda item: _poi_score(item, name, district_cn, address))
            if best is None or _poi_score(candidate, name, district_cn, address) > _poi_score(
                best, name, district_cn, address
            ):
                best = candidate
        if best and _poi_score(best, name, district_cn, address) >= 10:
            return best
        return None

    @staticmethod
    def _best_geocode(geocodes: list[dict], name: str, district_cn: str) -> dict:
        def score(item: dict) -> tuple[int, str]:
            formatted = item.get("formatted_address") or ""
            points = 0
            if district_cn and item.get("district") == district_cn:
                points += 8
            if name in formatted:
                points += 6
            if item.get("level") == "兴趣点":
                points += 2
            if any(value in formatted for value in ("公交站", "公交站点", "快速公交站")):
                points -= 8
            if formatted == "上海市":
                points -= 8
            return points, formatted

        return max(geocodes, key=score)

    def transit_route(
        self,
        origin: VenueLocation,
        destination: VenueLocation,
        route_date: str | None = None,
        route_time: str | None = None,
    ) -> TransitRoute:
        params = {
            "origin": origin.location,
            "destination": destination.location,
            "city": self.city,
            "cityd": self.city,
            "strategy": 0,
            "nightflag": 0,
        }
        if route_date:
            params["date"] = route_date
        if route_time:
            params["time"] = route_time
        data = self._get_json(
            AMAP_TRANSIT_URL,
            params,
        )
        transits = data.get("route", {}).get("transits") or []
        if not transits:
            return self.walking_route(origin, destination)
        route = min(transits, key=lambda item: int(item.get("duration") or 10**9))
        typical_min = math.ceil(int(route["duration"]) / 60)
        lines = _extract_lines(route)
        mode = _route_mode(lines)
        if mode == "unsupported":
            return TransitRoute(
                mode=mode,
                typical_min=typical_min,
                reliability="low",
                route_summary="unsupported non-metro transit route",
                source=_source_label("transit", route_date, route_time),
            )
        walking_m = _int_value(route.get("walking_distance"))
        transfers_count = max(0, len(lines) - 1)
        reliability = _reliability(mode, walking_m, transfers_count)
        line_text = " -> ".join(lines) if lines else "步行"
        summary = (
            f"{line_text}; 步行{walking_m}m; 换乘{transfers_count}次; "
            f"约{typical_min}min"
        )
        return TransitRoute(
            mode=mode,
            typical_min=typical_min,
            reliability=reliability,
            route_summary=summary,
            source=_source_label("transit", route_date, route_time),
        )

    def walking_route(
        self,
        origin: VenueLocation,
        destination: VenueLocation,
    ) -> TransitRoute:
        data = self._get_json(
            AMAP_WALKING_URL,
            {
                "origin": origin.location,
                "destination": destination.location,
            },
        )
        paths = data.get("route", {}).get("paths") or []
        if not paths:
            raise AmapError(f"No walking route found: {origin.name} -> {destination.name}")
        path = min(paths, key=lambda item: int(item.get("duration") or 10**9))
        typical_min = math.ceil(int(path["duration"]) / 60)
        distance_m = _int_value(path.get("distance"))
        reliability = "high" if distance_m <= 1200 else "medium"
        return TransitRoute(
            mode="walk",
            typical_min=typical_min,
            reliability=reliability,
            route_summary=f"步行; 距离{distance_m}m; 约{typical_min}min",
            source="amap:webservice:walking",
        )

    def driving_route(
        self,
        origin: VenueLocation,
        destination: VenueLocation,
        route_date: str | None = None,
        route_time: str | None = None,
    ) -> TransitRoute:
        data = self._get_json(
            AMAP_DRIVING_URL,
            {
                "origin": origin.location,
                "destination": destination.location,
                "strategy": 0,
                "extensions": "base",
            },
        )
        paths = data.get("route", {}).get("paths") or []
        if not paths:
            raise AmapError(f"No driving route found: {origin.name} -> {destination.name}")
        path = min(paths, key=lambda item: int(item.get("duration") or 10**9))
        typical_min = math.ceil(int(path["duration"]) / 60)
        distance_m = _int_value(path.get("distance"))
        reliability = "medium" if typical_min <= 35 else "low"
        return TransitRoute(
            mode="taxi",
            typical_min=typical_min,
            reliability=reliability,
            route_summary=f"打车/驾车; 距离{distance_m}m; 约{typical_min}min",
            source=_source_label("driving", route_date, route_time),
        )

    def bicycling_route(
        self,
        origin: VenueLocation,
        destination: VenueLocation,
    ) -> TransitRoute:
        data = self._get_json(
            AMAP_BICYCLING_URL,
            {
                "origin": origin.location,
                "destination": destination.location,
            },
        )
        paths = data.get("data", {}).get("paths") or data.get("route", {}).get("paths") or []
        if not paths:
            raise AmapError(f"No bicycling route found: {origin.name} -> {destination.name}")
        path = min(paths, key=lambda item: int(item.get("duration") or 10**9))
        typical_min = math.ceil(int(path["duration"]) / 60)
        distance_m = _int_value(path.get("distance"))
        reliability = "high" if distance_m <= 3500 else "medium" if distance_m <= 7000 else "low"
        return TransitRoute(
            mode="bike",
            typical_min=typical_min,
            reliability=reliability,
            route_summary=f"骑行; 距离{distance_m}m; 约{typical_min}min",
            source="amap:webservice:bicycling",
        )


def fill_transfer_csv(
    conn,
    in_path: Path,
    out_path: Path,
    amap_key: str,
    city: str = "上海",
    route_date: str | None = None,
    route_time: str | None = None,
    include_driving: bool = False,
    include_bicycling: bool = False,
    overwrite: bool = False,
) -> dict[str, int]:
    client = AmapClient(amap_key, city=city)
    locations: dict[str, VenueLocation] = {}
    stats = {"rows": 0, "filled": 0, "skipped": 0, "geocoded": 0}

    with in_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        fieldnames = [name for name in reader.fieldnames or [] if name != "safe_min"]
        rows = list(reader)

    output_rows: list[dict[str, str]] = []
    for row in rows:
        stats["rows"] += 1
        row.pop("safe_min", None)
        if row.get("typical_min") and not overwrite:
            output_rows.append(row)
            stats["skipped"] += 1
            continue
        venue_a = _venue_record(conn, row["venue_a"])
        venue_b = _venue_record(conn, row["venue_b"])
        origin = _location_for(conn, client, locations, venue_a)
        destination = _location_for(conn, client, locations, venue_b)
        stats["geocoded"] = len(locations)
        route = client.transit_route(
            origin,
            destination,
            route_date=route_date,
            route_time=route_time,
        )
        if route.mode == "unsupported":
            stats["skipped"] += 1
        else:
            row.update(
                {
                    "mode": route.mode,
                    "typical_min": str(route.typical_min),
                    "reliability": route.reliability,
                    "route_summary": route.route_summary,
                    "source": route.source,
                    "last_verified_at": _today_iso(),
                }
            )
            output_rows.append(row)
            stats["filled"] += 1
        if include_driving:
            driving = client.driving_route(
                origin,
                destination,
                route_date=route_date,
                route_time=route_time,
            )
            driving_row = dict(row)
            driving_row.update(
                {
                    "mode": driving.mode,
                    "typical_min": str(driving.typical_min),
                    "reliability": driving.reliability,
                    "route_summary": driving.route_summary,
                    "source": driving.source,
                    "last_verified_at": _today_iso(),
                }
            )
            output_rows.append(driving_row)
            stats["filled"] += 1
        if include_bicycling:
            bicycling = client.bicycling_route(origin, destination)
            bicycling_row = dict(row)
            bicycling_row.update(
                {
                    "mode": bicycling.mode,
                    "typical_min": str(bicycling.typical_min),
                    "reliability": bicycling.reliability,
                    "route_summary": bicycling.route_summary,
                    "source": bicycling.source,
                    "last_verified_at": _today_iso(),
                }
            )
            output_rows.append(bicycling_row)
            stats["filled"] += 1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(output_rows)
    conn.commit()
    return stats


def fill_staged_transfer_csv(
    conn,
    in_path: Path,
    out_path: Path,
    amap_key: str,
    city: str = "上海",
    route_date: str | None = None,
    route_time: str | None = None,
    public_threshold_min: int = 30,
    include_walking: bool = True,
    include_bicycling: bool = True,
    overwrite: bool = False,
    limit: int | None = None,
    request_delay_sec: float = 0.0,
) -> dict[str, int]:
    client = AmapClient(amap_key, city=city)
    locations: dict[str, VenueLocation] = {}
    stats = {
        "rows": 0,
        "public_filled": 0,
        "public_skipped": 0,
        "short_public": 0,
        "long_public": 0,
        "walk_filled": 0,
        "bike_filled": 0,
        "geocoded": 0,
    }

    with in_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        input_rows = list(reader)

    if overwrite and out_path.exists():
        out_path.unlink()

    existing_rows = _read_transfer_rows(out_path)
    completed_modes = {_row_mode_key(row) for row in existing_rows if row.get("typical_min")}
    public_rows: dict[tuple[str, str], dict[str, str]] = {}
    for row in existing_rows:
        if row.get("typical_min") and row.get("mode") in {"metro", "walk", "unsupported"}:
            public_rows.setdefault(_row_pair_key(row), row)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not out_path.exists() or out_path.stat().st_size == 0
    with out_path.open("a", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=TRANSFER_FIELDNAMES)
        if write_header:
            writer.writeheader()
        for input_row in input_rows:
            if limit is not None and stats["rows"] >= limit:
                break
            stats["rows"] += 1
            pair_key = _row_pair_key(input_row)
            venue_a = _venue_record(conn, input_row["venue_a"])
            venue_b = _venue_record(conn, input_row["venue_b"])
            origin = _location_for(conn, client, locations, venue_a)
            destination = _location_for(conn, client, locations, venue_b)
            stats["geocoded"] = len(locations)

            public_row = public_rows.get(pair_key)
            if public_row is None:
                public_route = client.transit_route(
                    origin,
                    destination,
                    route_date=route_date,
                    route_time=route_time,
                )
                _sleep_if_needed(request_delay_sec)
                public_row = _route_row(input_row, public_route)
                writer.writerow(public_row)
                target.flush()
                public_rows[pair_key] = public_row
                completed_modes.add(_row_mode_key(public_row))
                stats["public_filled"] += 1
            else:
                stats["public_skipped"] += 1

            public_min = int(public_row["typical_min"])
            if public_min > public_threshold_min:
                stats["long_public"] += 1
                continue
            stats["short_public"] += 1

            if include_walking and (*pair_key, "walk") not in completed_modes:
                walking = client.walking_route(origin, destination)
                _sleep_if_needed(request_delay_sec)
                walking_row = _route_row(input_row, walking)
                writer.writerow(walking_row)
                target.flush()
                completed_modes.add(_row_mode_key(walking_row))
                stats["walk_filled"] += 1

            if include_bicycling and (*pair_key, "bike") not in completed_modes:
                bicycling = client.bicycling_route(origin, destination)
                _sleep_if_needed(request_delay_sec)
                bicycling_row = _route_row(input_row, bicycling)
                writer.writerow(bicycling_row)
                target.flush()
                completed_modes.add(_row_mode_key(bicycling_row))
                stats["bike_filled"] += 1

    conn.commit()
    return stats


def fill_venue_locations(
    conn,
    amap_key: str,
    city: str = "上海",
    overwrite: bool = False,
) -> dict[str, int]:
    client = AmapClient(amap_key, city=city)
    rows = conn.execute("SELECT * FROM venues ORDER BY name").fetchall()
    stats = {"venues": len(rows), "filled": 0, "skipped": 0}
    for row in rows:
        venue = dict(row)
        if venue.get("amap_location") and not overwrite:
            stats["skipped"] += 1
            continue
        location = client.geocode(venue["name"], venue.get("district"), venue.get("address"))
        _save_location(conn, venue["id"], location)
        stats["filled"] += 1
    conn.commit()
    return stats


def _read_transfer_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _sleep_if_needed(delay_sec: float) -> None:
    if delay_sec > 0:
        time.sleep(delay_sec)


def _row_pair_key(row: dict) -> tuple[str, str]:
    return tuple(sorted((row["venue_a"].strip(), row["venue_b"].strip())))


def _row_mode_key(row: dict) -> tuple[str, str, str]:
    return (*_row_pair_key(row), row["mode"].strip())


def _route_row(base_row: dict, route: TransitRoute) -> dict[str, str]:
    return {
        "venue_a": base_row["venue_a"],
        "venue_b": base_row["venue_b"],
        "mode": route.mode,
        "typical_min": str(route.typical_min),
        "reliability": route.reliability,
        "route_summary": route.route_summary,
        "source": route.source,
        "notes": base_row.get("notes") or "",
        "last_verified_at": _today_iso(),
    }


def _venue_record(conn, name: str) -> dict:
    row = conn.execute("SELECT * FROM venues WHERE name = ?", (name,)).fetchone()
    if not row:
        raise ValueError(f"Unknown venue in transfer CSV: {name}")
    return dict(row)


def _location_for(conn, client: AmapClient, cache: dict[str, VenueLocation], venue: dict) -> VenueLocation:
    name = venue["name"]
    if name not in cache:
        if venue.get("amap_location"):
            cache[name] = VenueLocation(
                name=name,
                location=venue["amap_location"],
                formatted_address=venue.get("amap_formatted_address") or venue.get("address") or name,
                source=venue.get("amap_location_source") or "database",
                poi_name=venue.get("amap_poi_name") or name,
            )
        else:
            location = client.geocode(name, venue.get("district"), venue.get("address"))
            _save_location(conn=conn, venue_id=venue["id"], location=location)
            cache[name] = location
    return cache[name]


def _save_location(conn, venue_id: int, location: VenueLocation) -> None:
    conn.execute(
        """
        UPDATE venues
        SET
            amap_location = ?,
            amap_poi_name = ?,
            amap_formatted_address = ?,
            amap_location_source = ?,
            amap_location_verified_at = ?
        WHERE id = ?
        """,
        (
            location.location,
            location.poi_name or location.name,
            location.formatted_address,
            location.source,
            _today_iso(),
            venue_id,
        ),
    )


def _extract_lines(route: dict) -> list[str]:
    lines: list[str] = []
    for segment in route.get("segments") or []:
        bus = segment.get("bus") or {}
        buslines = bus.get("buslines") or []
        if not buslines:
            continue
        line = buslines[0]
        name = line.get("name") or "公交/地铁"
        departure = (line.get("departure_stop") or {}).get("name")
        arrival = (line.get("arrival_stop") or {}).get("name")
        if departure and arrival:
            lines.append(f"{name}({departure}-{arrival})")
        else:
            lines.append(name)
    return lines


def _route_mode(lines: list[str]) -> str:
    if not lines:
        return "walk"
    has_metro = any("地铁" in line for line in lines)
    return "metro" if has_metro else "unsupported"


def _reliability(mode: str, walking_m: int, transfers_count: int) -> str:
    if mode == "metro" and walking_m <= 1200 and transfers_count <= 1:
        return "high"
    if mode == "walk" and walking_m <= 1200:
        return "high"
    if walking_m >= 2000 or transfers_count >= 3:
        return "low"
    return "medium"


def _int_value(value: object) -> int:
    if value in (None, "", []):
        return 0
    return int(float(str(value)))


def _poi_score(poi: dict, target_name: str, district_cn: str, address: str | None) -> int:
    name = poi.get("name") or ""
    poi_address = poi.get("address") or ""
    poi_type = poi.get("type") or ""
    poi_name_text = _normalize_location_text(name)
    text = _normalize_location_text(f"{name}{poi_address}")
    target = _normalize_location_text(target_name)
    points = 0

    if target and (target in text or text in target):
        points += 30
    for token in _location_tokens(target_name):
        normalized_token = _normalize_location_text(token)
        if normalized_token in poi_name_text:
            points += 14
        elif normalized_token in text:
            points += 8

    if address:
        normalized_address = _normalize_location_text(address)
        if normalized_address and normalized_address in text:
            points += 10
        address_numbers = re.findall(r"\d+", address)
        matched_number = False
        for number in address_numbers:
            if number and number in poi_address:
                matched_number = True
                points += 4
        if address_numbers and not matched_number:
            points -= 12

    if district_cn and poi.get("adname") == district_cn:
        points += 6
    elif district_cn and poi.get("adname") and poi.get("adname") != district_cn:
        points -= 10
    if any(value in poi_type for value in ("电影院", "剧场", "影剧院")):
        points += 14
    if any(value in name for value in ("停车场", "售票", "出入口", "游戏厅", "咖啡", "Coffee", "好运椰")):
        points -= 35
    if any(value in poi_type for value in ("餐饮服务", "购物服务", "停车场", "娱乐场所", "游戏厅")):
        points -= 25
    return points


def _location_tokens(value: str) -> list[str]:
    pieces = re.split(r"[（）()\\-—·\\s]+", value)
    generic = {"上海", "影城", "电影院", "剧院", "大戏院", "旗舰店", "店", "激光", "IMAX", "LUXE"}
    return [piece for piece in pieces if len(piece) >= 2 and piece.upper() not in generic]


def _normalize_location_text(value: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff]+", "", value).lower()


def _poi_address(poi: dict) -> str:
    name = poi.get("name") or ""
    address = poi.get("address") or ""
    if address:
        return f"{name} {address}".strip()
    return name


def _today_iso() -> str:
    import datetime as dt

    return dt.date.today().isoformat()


def _source_label(route_type: str, route_date: str | None, route_time: str | None) -> str:
    label = f"amap:webservice:{route_type}"
    if route_date or route_time:
        label += f"@{route_date or 'any-date'}T{route_time or 'any-time'}"
    else:
        label += "@unspecified-departure"
    return label
