"""Loader and graph helpers for Pune Metro offline JSON datasets."""

from __future__ import annotations

import json
import math
from collections import deque
from functools import lru_cache
from typing import Any

from .config import DATA_DIR


def _load_json(filename: str) -> dict[str, Any]:
    path = DATA_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def get_stations_data() -> dict[str, Any]:
    return _load_json("stations.json")


@lru_cache(maxsize=1)
def get_exits_data() -> dict[str, Any]:
    return _load_json("exits.json")


@lru_cache(maxsize=1)
def get_feeders_data() -> dict[str, Any]:
    return _load_json("feeders.json")


@lru_cache(maxsize=1)
def get_tourism_data() -> dict[str, Any]:
    return _load_json("tourism.json")


@lru_cache(maxsize=1)
def get_fares_data() -> dict[str, Any]:
    return _load_json("fares.json")


@lru_cache(maxsize=1)
def get_emission_factors() -> dict[str, Any]:
    return _load_json("emission_factors.json")


def get_all_stations() -> dict[str, dict[str, Any]]:
    return get_stations_data()["stations"]


def get_lines() -> list[dict[str, Any]]:
    return get_stations_data()["lines"]


def get_station_names_en() -> list[str]:
    return [s["name"]["en"] for s in get_all_stations().values()]


def resolve_station_id(query: str | None) -> str | None:
    """Resolve a station ID or English/Marathi/Hindi name (substring-tolerant) to canonical ID."""
    if not query:
        return None
    q = query.strip().lower()
    stations = get_all_stations()
    if query.strip().upper() in stations:
        return query.strip().upper()

    # Exact match on localized names first
    for sid, st in stations.items():
        for lang_name in st["name"].values():
            if lang_name.lower() == q:
                return sid

    # Substring match
    for sid, st in stations.items():
        for lang_name in st["name"].values():
            if q in lang_name.lower() or lang_name.lower() in q:
                return sid
    return None


def _build_adjacency() -> dict[str, list[tuple[str, str, float, int]]]:
    """Build undirected station graph: sid -> [(neighbor_sid, line_id, dist_km, run_s)]."""
    stations = get_all_stations()
    adj: dict[str, list[tuple[str, str, float, int]]] = {sid: [] for sid in stations}
    for line in get_lines():
        line_id = line["id"]
        ids = line["station_ids"]
        for i in range(len(ids) - 1):
            a, b = ids[i], ids[i + 1]
            sa = stations[a]
            dist = float(sa.get("distance_to_next_km") or 1.0)
            run_s = int(sa.get("run_time_to_next_s") or 110)
            adj[a].append((b, line_id, dist, run_s))
            adj[b].append((a, line_id, dist, run_s))
    return adj


def compute_metro_route(source_query: str, dest_query: str) -> dict[str, Any] | None:
    """Find shortest-hop path between two stations including Civil Court interchange."""
    src = resolve_station_id(source_query)
    dst = resolve_station_id(dest_query)
    if not src or not dst:
        return None
    if src == dst:
        return {
            "station_ids": [src],
            "station_names": [get_all_stations()[src]["name"]["en"]],
            "stops": 0,
            "distance_km": 0.0,
            "expected_duration_s": 0,
            "fare_token_inr": 10,
            "fare_card_inr": 9,
            "interchange_at": None,
            "lines_used": get_all_stations()[src]["lines"],
        }

    adj = _build_adjacency()
    queue = deque([(src, [src], [], 0.0, 0)])
    visited = {src}

    while queue:
        curr, path, lines_used, dist_sum, time_sum = queue.popleft()
        for nxt, line_id, seg_dist, seg_s in adj.get(curr, []):
            if nxt in visited:
                continue
            new_path = path + [nxt]
            new_lines = lines_used + [line_id]
            new_dist = round(dist_sum + seg_dist, 2)
            new_time = time_sum + seg_s
            if nxt == dst:
                interchange = None
                unique_lines = list(dict.fromkeys(new_lines))
                if len(unique_lines) > 1 and "CIVIL_COURT" in new_path:
                    interchange = "Civil Court (District Court Interchange)"
                    new_time += 180  # 3 min interchange walk
                token_fare, card_fare = lookup_metro_fare(new_dist, unique_lines)
                stations = get_all_stations()
                return {
                    "station_ids": new_path,
                    "station_names": [stations[s]["name"]["en"] for s in new_path],
                    "stops": len(new_path) - 1,
                    "distance_km": new_dist,
                    "expected_duration_s": new_time,
                    "fare_token_inr": token_fare,
                    "fare_card_inr": card_fare,
                    "interchange_at": interchange,
                    "lines_used": unique_lines,
                }
            visited.add(nxt)
            queue.append((nxt, new_path, new_lines, new_dist, new_time))
    return None


def lookup_metro_fare(distance_km: float, lines_used: list[str]) -> tuple[int, int]:
    """Return (token_inr, smart_card_inr) based on distance and line operator."""
    slabs_map = get_fares_data()["metro_slabs"]
    key = "PINK" if lines_used == ["PINK"] else "MAHA_METRO"
    for slab in slabs_map[key]:
        if distance_km <= slab["max_km"]:
            return int(slab["token_inr"]), int(slab["smart_card_inr"])
    last = slabs_map[key][-1]
    return int(last["token_inr"]), int(last["smart_card_inr"])


def estimate_auto_fare_inr(distance_km: float) -> int:
    """Calculate auto-rickshaw fare using Pune meter slabs from fares.json."""
    cfg = get_fares_data()["auto_rickshaw"]
    base = float(cfg["base_fare_inr"])
    base_km = float(cfg["base_distance_km"])
    per_km = float(cfg["per_km_inr"])
    if distance_km <= base_km:
        return round(base)
    return round(base + (distance_km - base_km) * per_km)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Approximate straight-line distance in km."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def find_nearest_station(lat: float, lng: float) -> dict[str, Any] | None:
    """Return the nearest Pune Metro station to (lat, lng) using Haversine distance."""
    best: dict[str, Any] | None = None
    best_km = float("inf")
    for sid, st in get_all_stations().items():
        s_lat, s_lng = st.get("lat"), st.get("lng")
        if s_lat is None or s_lng is None:
            continue
        d_km = haversine_km(lat, lng, float(s_lat), float(s_lng))
        if d_km < best_km:
            best_km = d_km
            best = {"station_id": sid, "name": st["name"]["en"], "distance_km": round(d_km, 2)}
    return best


def get_bootstrap_payload() -> dict[str, Any]:
    """Bundle offline datasets for Service Worker / IndexedDB pre-caching."""
    return {
        "stations": get_stations_data(),
        "exits": get_exits_data(),
        "feeders": get_feeders_data(),
        "fares": get_fares_data(),
        "emission_factors": get_emission_factors(),
        "tourism": get_tourism_data(),
    }
