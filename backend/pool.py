"""Metro Pool matcher: groups exiting riders heading to the same destination cluster."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from .data_loader import get_all_stations, get_exits_data, resolve_station_id
from .db import get_conn
from .gemini_client import cluster_destination
from .models import PoolCoRider, PoolJoinRequest, PoolJoinResponse


def join_metro_pool(req: PoolJoinRequest) -> PoolJoinResponse:
    """Cluster destination via Gemini, store request, and match up to 3 co-riders within ±5 min."""
    sid = resolve_station_id(req.station_id) or req.station_id
    station = get_all_stations().get(sid)
    station_name = station["name"]["en"] if station else sid

    cluster, used_gemini = cluster_destination(station_name, req.destination)
    now = datetime.now(timezone.utc)
    cutoff = (now - timedelta(minutes=max(1, req.window_minutes))).isoformat()

    exits = get_exits_data().get("exits", {}).get(sid, {})
    gates = exits.get("gates", [])
    gate_label = (
        f"Exit {gates[0]['id']} ({gates[0]['landmark']})"
        if gates
        else "Main Concourse Exit Pillar 2"
    )

    solo_fare = 90
    with get_conn() as conn:
        # Optional simulated co-riders so a solo presenter can demo 3-way pooling instantly
        if req.simulate_demo_match:
            existing_sim = conn.execute(
                """
                SELECT COUNT(*) FROM pool_requests
                WHERE station_id = ? AND cluster_id = ? AND created_at >= ?
                  AND women_only = ?
                """,
                (sid, cluster.cluster_id, cutoff, int(req.women_only)),
            ).fetchone()[0]
            if existing_sim == 0:
                demo_peers = [
                    ("peer_priya", "Priya", f"Near {cluster.cluster_label}", int(req.women_only)),
                    ("peer_rohan", "Rohan", f"{cluster.cluster_label} Main Gate", 0),
                ]
                for pid, pname, pdest, pwomen in demo_peers:
                    if req.women_only and pwomen == 0:
                        continue
                    conn.execute(
                        """
                        INSERT INTO pool_requests (
                            request_id, rider_id, rider_name, station_id,
                            cluster_id, cluster_label, raw_destination, women_only, match_id, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?)
                        """,
                        (
                            f"pool_{uuid.uuid4().hex[:8]}",
                            pid,
                            pname,
                            sid,
                            cluster.cluster_id,
                            cluster.cluster_label,
                            pdest,
                            pwomen,
                            now.isoformat(),
                        ),
                    )

        # Find active compatible co-riders at same station & cluster (strict pool isolation)
        women_clause = "AND women_only = 1" if req.women_only else "AND women_only = 0"
        peers = conn.execute(
            f"""
            SELECT * FROM pool_requests
            WHERE station_id = ? AND cluster_id = ? AND created_at >= ?
              AND rider_id != ? {women_clause}
            ORDER BY created_at DESC
            LIMIT 2
            """,
            (sid, cluster.cluster_id, cutoff, req.rider_id),
        ).fetchall()

        match_id = None
        if peers:
            existing_match = next((p["match_id"] for p in peers if p["match_id"]), None)
            match_id = existing_match or f"POOL-{uuid.uuid4().hex[:6].upper()}"
            for p in peers:
                if not p["match_id"]:
                    conn.execute(
                        "UPDATE pool_requests SET match_id = ? WHERE request_id = ?",
                        (match_id, p["request_id"]),
                    )

        req_id = f"pool_{uuid.uuid4().hex[:8]}"
        conn.execute(
            """
            INSERT INTO pool_requests (
                request_id, rider_id, rider_name, station_id,
                cluster_id, cluster_label, raw_destination, women_only, match_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req_id,
                req.rider_id,
                req.rider_name,
                sid,
                cluster.cluster_id,
                cluster.cluster_label,
                req.destination,
                int(req.women_only),
                match_id,
                now.isoformat(),
            ),
        )

    co_riders = [
        PoolCoRider(
            rider_id=p["rider_id"],
            rider_name=p["rider_name"],
            destination=p["raw_destination"],
            women_only=bool(p["women_only"]),
        )
        for p in peers
    ]
    party_size = 1 + len(co_riders)
    pooled_fare = round(solo_fare / party_size) if party_size > 1 else solo_fare
    expires_ist = (now + timedelta(hours=5, minutes=30 + max(1, req.window_minutes))).strftime("%I:%M %p IST")
    pickup_window = f"±{max(1, req.window_minutes)} min window (active until {expires_ist})"
    if match_id:
        pool_id_details = (
            f"Shared Auto Group Code ({match_id}) for {station_name}. "
            f"Show this code to your co-riders and the auto driver at {gate_label} to confirm your pooled ride."
        )
    else:
        pool_id_details = (
            f"Waiting in Metro Pool queue at {station_name} ({cluster.cluster_label}). "
            f"A Pool ID is assigned as soon as 1–2 co-riders match within {max(1, req.window_minutes)} min."
        )

    return PoolJoinResponse(
        matched=len(co_riders) > 0,
        match_id=match_id,
        station_id=sid,
        station_name=station_name,
        cluster_id=cluster.cluster_id,
        cluster_label=cluster.cluster_label,
        meeting_point=gate_label,
        pickup_window=pickup_window,
        pool_id_details=pool_id_details,
        seats_filled=party_size,
        max_seats=3,
        savings_inr=max(0, solo_fare - pooled_fare),
        estimated_solo_fare_inr=solo_fare,
        estimated_pooled_fare_inr=pooled_fare,
        co_riders=co_riders,
        used_gemini=used_gemini,
    )


def get_active_pool_status(station_id: str) -> list[dict]:
    sid = resolve_station_id(station_id) or station_id
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT cluster_id, cluster_label, COUNT(*) AS waiting_riders,
                   MAX(match_id) AS match_id
            FROM pool_requests
            WHERE station_id = ? AND created_at >= ?
            GROUP BY cluster_id, cluster_label
            ORDER BY waiting_riders DESC
            """,
            (sid, cutoff),
        ).fetchall()
    return [dict(r) for r in rows]
