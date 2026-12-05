"""Plain Python tool functions exposed to Gemini automatic function calling."""

from __future__ import annotations

from typing import Any

from .data_loader import (
    compute_metro_route,
    estimate_auto_fare_inr,
    get_all_stations,
    get_exits_data,
    get_feeders_data,
    resolve_station_id,
)


def get_feeder_options(station_id: str, destination_area: str = "") -> list[dict[str, Any]]:
    """Return PMPML feeder bus and Rapido auto feeder options from a Pune Metro station."""
    sid = resolve_station_id(station_id) or station_id
    feeders = get_feeders_data().get("feeders", {}).get(sid, [])
    if not destination_area:
        return feeders
    q = destination_area.strip().lower()
    matched = [
        f
        for f in feeders
        if any(tok in f["destination_area"].lower() for tok in q.split() if len(tok) > 2)
    ]
    return matched or feeders


def estimate_auto_fare(distance_km: float) -> dict[str, Any]:
    """Estimate solo and 3-way pooled auto-rickshaw fare in INR for a given km distance."""
    solo = estimate_auto_fare_inr(max(0.5, float(distance_km)))
    return {
        "distance_km": distance_km,
        "solo_fare_inr": solo,
        "pooled_3_way_fare_inr": max(15, round(solo / 3)),
    }


def walk_time(station_id: str, destination_area: str) -> dict[str, Any]:
    """Return estimated walking minutes from a station exit to a nearby area if walkable."""
    sid = resolve_station_id(station_id) or station_id
    walk_map = get_feeders_data().get("walk_estimates", {}).get(sid, {})
    q = destination_area.strip().lower()
    for area, mins in walk_map.items():
        if q in area.lower() or area.lower() in q:
            return {"walkable": True, "area": area, "minutes": mins}
    return {"walkable": False, "minutes": None}


def get_station_exits(station_id: str) -> dict[str, Any]:
    """Return gate landmarks, lift/escalator accessibility, and recommended coach for a station."""
    sid = resolve_station_id(station_id) or station_id
    station = get_all_stations().get(sid)
    exits = get_exits_data().get("exits", {}).get(sid, {})
    return {
        "station_id": sid,
        "station_name": station["name"]["en"] if station else sid,
        "recommended_coach": exits.get("recommended_coach", 2),
        "gates": exits.get("gates", []),
    }


def plan_metro_leg(source_station: str, destination_station: str) -> dict[str, Any]:
    """Plan the Pune Metro rail leg between two stations across Pink, Purple, and Aqua lines."""
    route = compute_metro_route(source_station, destination_station)
    if not route:
        return {"found": False, "error": "Could not resolve station names."}
    return {"found": True, **route}
