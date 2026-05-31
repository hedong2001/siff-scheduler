from __future__ import annotations

import csv
import heapq
import math
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "data" / "2025-target-transfer-pairs.csv"
OUTPUT = ROOT / "data" / "2025-target-transfers.csv"

EDGE_MIN = 2.4
TRANSFER_MIN = 6.0
WAIT_AND_STATION_MIN = 8.0
LAST_VERIFIED_AT = "2026-05-31"


@dataclass(frozen=True)
class StationOption:
    station: str
    walk_min: int
    note: str = ""


VENUE_STATIONS: dict[str, list[StationOption]] = {
    "CMG融媒影城": [StationOption("龙耀路", 9)],
    "MOViE MOViE影城（前滩太古里店）": [StationOption("东方体育中心", 8)],
    "SFC上影影城（港汇永华IMAX激光店）": [StationOption("徐家汇", 4)],
    "UME影城（上海新天地店）": [StationOption("一大会址·黄陂南路", 7), StationOption("一大会址·新天地", 7)],
    "万达影城（五角场万达广场店）": [StationOption("五角场", 6)],
    "上影BOE-α超级影城（美罗城店）": [StationOption("徐家汇", 5)],
    "上海大光明电影院": [StationOption("人民广场", 5), StationOption("南京西路", 6)],
    "上海影城SHO": [StationOption("交通大学", 10)],
    "上海百丽宫影城（万象城店）": [StationOption("吴中路", 8)],
    "上海百美汇影城（静安嘉里中心店）": [StationOption("静安寺", 6)],
    "兰心大戏院": [StationOption("陕西南路", 5)],
    "和平影都": [StationOption("人民广场", 5)],
    "嘉定影剧院": [StationOption("嘉定北", 15)],
    "国泰电影院": [StationOption("陕西南路", 4)],
    "天山电影院-宛平剧院影城": [StationOption("上海体育场", 7), StationOption("上海游泳馆", 9)],
    "天山电影院-虹桥艺术中心旗舰店": [StationOption("娄山关路", 8)],
    "寰映影城（久光中心店）": [StationOption("静安寺", 3)],
    "寰映影城（大融城店）": [StationOption("大场镇", 10)],
    "曹杨影城": [StationOption("枫桥路", 10), StationOption("曹杨路", 14)],
    "朵云轩杜比全景声影城": [StationOption("上海游泳馆", 6), StationOption("上海体育场", 12)],
    "沪北电影院": [StationOption("中山北路", 7)],
    "艺海剧院": [StationOption("昌平路", 8), StationOption("江宁路", 9)],
    "黄浦剧场": [StationOption("曲阜路", 5)],
}


LINES: dict[str, list[str]] = {
    "1": [
        "上海体育馆",
        "徐家汇",
        "衡山路",
        "常熟路",
        "陕西南路",
        "一大会址·黄陂南路",
        "人民广场",
        "新闸路",
        "汉中路",
        "上海火车站",
        "中山北路",
    ],
    "2": ["娄山关路", "中山公园", "江苏路", "静安寺", "南京西路", "人民广场", "南京东路"],
    "4": ["上海体育场", "东安路", "大木桥路", "鲁班路", "西藏南路", "南浦大桥"],
    "7": [
        "大场镇",
        "行知路",
        "大华三路",
        "新村路",
        "岚皋路",
        "镇坪路",
        "长寿路",
        "昌平路",
        "静安寺",
        "常熟路",
        "肇嘉浜路",
        "东安路",
        "龙华中路",
        "后滩",
        "长清路",
        "耀华路",
    ],
    "8": [
        "曲阜路",
        "人民广场",
        "大世界",
        "老西门",
        "陆家浜路",
        "西藏南路",
        "中华艺术宫",
        "耀华路",
        "成山路",
        "杨思",
        "东方体育中心",
    ],
    "9": ["徐家汇", "肇嘉浜路", "嘉善路", "打浦桥", "马当路", "陆家浜路"],
    "10": [
        "五角场",
        "国权路",
        "同济大学",
        "四平路",
        "邮电新村",
        "海伦路",
        "四川北路",
        "天潼路",
        "南京东路",
        "豫园",
        "老西门",
        "一大会址·新天地",
        "陕西南路",
        "上海图书馆",
        "交通大学",
        "虹桥路",
        "宋园路",
        "伊犁路",
        "水城路",
        "龙溪路",
    ],
    "11": [
        "嘉定北",
        "嘉定西",
        "白银路",
        "嘉定新城",
        "马陆",
        "南翔",
        "桃浦新村",
        "武威路",
        "祁连山路",
        "李子园",
        "上海西站",
        "真如",
        "枫桥路",
        "曹杨路",
        "隆德路",
        "江苏路",
        "交通大学",
        "徐家汇",
        "上海游泳馆",
        "龙华",
        "云锦路",
        "龙耀路",
        "东方体育中心",
    ],
    "12": [
        "曲阜路",
        "汉中路",
        "南京西路",
        "陕西南路",
        "嘉善路",
        "大木桥路",
        "龙华中路",
        "龙华",
        "龙漕路",
        "漕宝路",
        "桂林公园",
        "虹漕路",
        "虹梅路",
        "东兰路",
        "顾戴路",
    ],
    "13": ["江宁路", "自然博物馆", "南京西路", "淮海中路", "一大会址·新天地", "马当路", "世博会博物馆", "世博大道"],
    "14": ["曹杨路", "武宁路", "武定路", "静安寺", "一大会址·黄陂南路", "大世界", "豫园", "陆家嘴"],
    "15": [
        "桂林公园",
        "桂林路",
        "吴中路",
        "姚虹路",
        "红宝石路",
        "娄山关路",
        "长风公园",
        "大渡河路",
        "梅岭北路",
        "铜川路",
        "上海西站",
    ],
}


def build_graph() -> dict[tuple[str, str], list[tuple[tuple[str, str], float]]]:
    graph: dict[tuple[str, str], list[tuple[tuple[str, str], float]]] = {}
    by_station: dict[str, list[str]] = {}
    for line, stations in LINES.items():
        for station in stations:
            by_station.setdefault(station, []).append(line)
            graph.setdefault((station, line), [])
        for left, right in zip(stations, stations[1:]):
            graph[(left, line)].append(((right, line), EDGE_MIN))
            graph[(right, line)].append(((left, line), EDGE_MIN))
    for station, lines in by_station.items():
        for line in lines:
            for other in lines:
                if line != other:
                    graph[(station, line)].append(((station, other), TRANSFER_MIN))
    return graph


GRAPH = build_graph()
STATION_LINES = {
    station: sorted({line for node_station, line in GRAPH if node_station == station})
    for station, _line in GRAPH
}


def shortest_station_time(start: str, end: str) -> tuple[float, list[str], int]:
    if start == end:
        return 0.0, [start], 0
    queue: list[tuple[float, tuple[str, str], list[tuple[str, str]]]] = []
    for line in STATION_LINES[start]:
        node = (start, line)
        heapq.heappush(queue, (0.0, node, [node]))
    seen: dict[tuple[str, str], float] = {}
    while queue:
        cost, node, path = heapq.heappop(queue)
        if cost >= seen.get(node, math.inf):
            continue
        seen[node] = cost
        if node[0] == end:
            stations: list[str] = []
            transfers = 0
            last_line = path[0][1]
            for station, line in path:
                if not stations or stations[-1] != station:
                    stations.append(station)
                if line != last_line:
                    transfers += 1
                    last_line = line
            return cost, stations, transfers
        for next_node, edge_cost in GRAPH[node]:
            if cost + edge_cost < seen.get(next_node, math.inf):
                heapq.heappush(queue, (cost + edge_cost, next_node, path + [next_node]))
    raise ValueError(f"No metro path from {start} to {end}")


def estimate_pair(venue_a: str, venue_b: str) -> dict[str, str | int]:
    best = None
    for option_a in VENUE_STATIONS[venue_a]:
        for option_b in VENUE_STATIONS[venue_b]:
            rail_min, stations, transfers = shortest_station_time(option_a.station, option_b.station)
            total = option_a.walk_min + option_b.walk_min + WAIT_AND_STATION_MIN + rail_min
            candidate = (total, option_a, option_b, stations, transfers)
            if best is None or candidate[0] < best[0]:
                best = candidate
    assert best is not None
    total, option_a, option_b, stations, transfers = best
    typical = int(math.ceil(total / 2.0) * 2)
    safe_buffer = 12 if typical >= 55 or "嘉定" in venue_a + venue_b else 10
    safe = typical + safe_buffer
    reliability = "high" if transfers <= 1 and typical < 60 else "medium"
    if typical >= 75:
        reliability = "low"
    route_summary = (
        f"地铁优先：{option_a.station} -> {option_b.station}"
        f"（约{len(stations) - 1}站，换乘{transfers}次，两端步行约{option_a.walk_min + option_b.walk_min}分钟）"
    )
    notes = (
        "按工作日12:00公共交通基准估算；优先地铁，未使用打车；"
        f"首尾站路径：{' / '.join(stations)}。"
    )
    return {
        "mode": "metro",
        "typical_min": typical,
        "safe_min": safe,
        "reliability": reliability,
        "route_summary": route_summary,
        "source": "Apple Maps 12:00 spot-check + Shanghai metro network estimate",
        "notes": notes,
        "last_verified_at": LAST_VERIFIED_AT,
    }


def main() -> None:
    with INPUT.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    fieldnames = list(rows[0].keys())
    missing = sorted(
        {venue for row in rows for venue in (row["venue_a"], row["venue_b"]) if venue not in VENUE_STATIONS}
    )
    if missing:
        raise SystemExit(f"Missing station mapping: {missing}")
    with OUTPUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            row.update(estimate_pair(row["venue_a"], row["venue_b"]))
            writer.writerow(row)
    print(f"Wrote {len(rows)} transfers to {OUTPUT}")


if __name__ == "__main__":
    main()
