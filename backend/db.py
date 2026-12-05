"""SQLite persistence layer for verified rides, Green Miles wallets, Metro Pool, and k-anonymized insights."""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from .config import settings


def hash_ticket_id(ticket_id: str) -> str:
    """One-way SHA-256 hash so raw ticket IDs are never stored."""
    normalized = ticket_id.strip().upper().encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(settings.db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if needed and optionally seed realistic Pune Metro demo trips."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS wallets (
                rider_id TEXT PRIMARY KEY,
                baseline_mode TEXT NOT NULL DEFAULT 'cng_auto',
                total_miles INTEGER NOT NULL DEFAULT 0,
                total_co2_kg REAL NOT NULL DEFAULT 0.0,
                streak_days INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS rides (
                ride_id TEXT PRIMARY KEY,
                rider_id TEXT NOT NULL,
                ticket_hash TEXT UNIQUE,
                source_station TEXT NOT NULL,
                destination_station TEXT NOT NULL,
                exit_destination TEXT DEFAULT '',
                distance_km REAL NOT NULL,
                expected_stops INTEGER NOT NULL,
                observed_stops INTEGER NOT NULL,
                expected_duration_s INTEGER NOT NULL,
                observed_duration_s INTEGER NOT NULL,
                status TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.0,
                co2_saved_kg REAL NOT NULL DEFAULT 0.0,
                miles_earned INTEGER NOT NULL DEFAULT 0,
                off_peak INTEGER NOT NULL DEFAULT 0,
                pooled_last_mile INTEGER NOT NULL DEFAULT 0,
                employer_tag TEXT DEFAULT 'Hinjawadi IT Park',
                ride_hour INTEGER NOT NULL DEFAULT 9,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pool_requests (
                request_id TEXT PRIMARY KEY,
                rider_id TEXT NOT NULL,
                rider_name TEXT NOT NULL,
                station_id TEXT NOT NULL,
                cluster_id TEXT NOT NULL,
                cluster_label TEXT NOT NULL,
                raw_destination TEXT NOT NULL,
                women_only INTEGER NOT NULL DEFAULT 0,
                match_id TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                phone TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL DEFAULT 'Metro Commuter',
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS otp_challenges (
                challenge_id TEXT PRIMARY KEY,
                phone TEXT NOT NULL,
                otp_hash TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 5,
                used INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS auth_sessions (
                token_hash TEXT PRIMARY KEY,
                subject_id TEXT NOT NULL,
                role TEXT NOT NULL,
                display_name TEXT NOT NULL,
                phone TEXT,
                rider_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS safety_sessions (
                session_id TEXT PRIMARY KEY,
                public_token TEXT UNIQUE,
                rider_id TEXT NOT NULL,
                rider_name TEXT NOT NULL,
                mode TEXT NOT NULL DEFAULT 'student',
                guardian_name TEXT DEFAULT '',
                guardian_phone TEXT DEFAULT '',
                source_station TEXT DEFAULT '',
                destination_station TEXT DEFAULT '',
                current_station TEXT DEFAULT '',
                stops_completed INTEGER NOT NULL DEFAULT 0,
                total_stops INTEGER NOT NULL DEFAULT 0,
                lat REAL,
                lng REAL,
                sos_active INTEGER NOT NULL DEFAULT 0,
                status_note TEXT DEFAULT '',
                updated_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS auth_rate_limits (
                rate_key TEXT PRIMARY KEY,
                failures INTEGER NOT NULL DEFAULT 0,
                window_start TEXT NOT NULL,
                locked_until TEXT
            );

            CREATE TABLE IF NOT EXISTS redemptions (
                redemption_id TEXT PRIMARY KEY,
                rider_id TEXT NOT NULL,
                reward_id TEXT NOT NULL,
                reward_title TEXT NOT NULL,
                miles_cost INTEGER NOT NULL,
                voucher_code TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        # Migrate pre-existing safety_sessions tables lacking public_token
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(safety_sessions)").fetchall()
        }
        if "public_token" not in cols:
            conn.execute("ALTER TABLE safety_sessions ADD COLUMN public_token TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_safety_public_token ON safety_sessions(public_token)"
        )

        if settings.enable_demo_seed:
            count = conn.execute("SELECT COUNT(*) FROM rides").fetchone()[0]
            if count == 0:
                _seed_demo_data(conn)


def _seed_demo_data(conn: sqlite3.Connection) -> None:
    """Seed aggregated Pink, Aqua, and Purple Line demo rides so dashboards work immediately."""
    now = datetime.now(timezone.utc)
    conn.execute(
        """
        INSERT OR IGNORE INTO wallets (rider_id, baseline_mode, total_miles, total_co2_kg, streak_days, updated_at)
        VALUES ('aaji_demo', 'cng_auto', 42, 4.2, 5, ?)
        """,
        (now.isoformat(),),
    )

    sample_trips = [
        # Pink Line morning peak unmet feeder cluster: Wakad Chowk -> Pimple Nilakh / Vishal Nagar
        ("PINK_SHIVAJI_NAGAR", "PINK_WAKAD_CHOWK", "Vishal Nagar / Pimple Nilakh", 14.5, 13, 0.94, 1.20, 18, 0, 1, "Hinjawadi IT Park", 9),
        ("PINK_HINJAWADI_P1", "PINK_BALEWADI_HIGH_ST", "Pancard Club Road", 6.2, 6, 0.92, 0.51, 8, 0, 0, "Balewadi Tech Hub", 9),
        ("PINK_SPPU", "PINK_HINJAWADI_P2_C1", "Infosys Phase 2 Circle", 15.1, 14, 0.96, 1.66, 25, 0, 1, "Hinjawadi IT Park", 9),
        ("CIVIL_COURT", "AQUA_VANAZ", "Kothrud Depot", 6.9, 8, 0.95, 0.57, 11, 1, 0, "MIT / Kothrud Hub", 11),
        ("PINK_SHIVAJI_NAGAR", "PINK_BANER_GAON", "Sus Road / Pashan", 9.8, 7, 0.91, 0.81, 12, 0, 1, "Baner Business Bay", 9),
    ]
    # Insert >=5 records per key station cluster to satisfy k-anonymity (k >= 5)
    idx = 1
    for src, dst, exit_dest, dist, stops, conf, co2, miles, off_peak, pooled, emp, hr in sample_trips:
        for rep in range(5):
            ride_id = f"seed_ride_{idx:03d}"
            ticket_hash = hash_ticket_id(f"SEED-TKT-{idx:04d}")
            ts = (now - timedelta(hours=rep + 1)).isoformat()
            conn.execute(
                """
                INSERT INTO rides (
                    ride_id, rider_id, ticket_hash, source_station, destination_station,
                    exit_destination, distance_km, expected_stops, observed_stops,
                    expected_duration_s, observed_duration_s, status, confidence,
                    co2_saved_kg, miles_earned, off_peak, pooled_last_mile,
                    employer_tag, ride_hour, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'verified', ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ride_id,
                    f"seed_rider_{rep}",
                    ticket_hash,
                    src,
                    dst,
                    exit_dest,
                    dist,
                    stops,
                    stops,
                    stops * 105,
                    stops * 108,
                    conf,
                    co2,
                    miles,
                    off_peak,
                    pooled,
                    emp,
                    hr,
                    ts,
                ),
            )
            idx += 1


def ticket_already_used(ticket_id: str) -> bool:
    th = hash_ticket_id(ticket_id)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT ride_id FROM rides WHERE ticket_hash = ?", (th,)
        ).fetchone()
        return row is not None


def rides_today_count(rider_id: str) -> int:
    today_prefix = datetime.now(timezone.utc).date().isoformat()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) FROM rides WHERE rider_id = ? AND status = 'verified' AND created_at LIKE ?",
            (rider_id, f"{today_prefix}%"),
        ).fetchone()
        return int(row[0])


def save_ride(record: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO rides (
                ride_id, rider_id, ticket_hash, source_station, destination_station,
                exit_destination, distance_km, expected_stops, observed_stops,
                expected_duration_s, observed_duration_s, status, confidence,
                co2_saved_kg, miles_earned, off_peak, pooled_last_mile,
                employer_tag, ride_hour, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["ride_id"],
                record["rider_id"],
                record.get("ticket_hash"),
                record["source_station"],
                record["destination_station"],
                record.get("exit_destination", ""),
                record["distance_km"],
                record["expected_stops"],
                record["observed_stops"],
                record["expected_duration_s"],
                record["observed_duration_s"],
                record["status"],
                record["confidence"],
                record.get("co2_saved_kg", 0.0),
                record.get("miles_earned", 0),
                int(bool(record.get("off_peak", False))),
                int(bool(record.get("pooled_last_mile", False))),
                record.get("employer_tag", "Hinjawadi IT Park"),
                record.get("ride_hour", datetime.now(timezone.utc).hour),
                record["created_at"],
            ),
        )


def get_ride(ride_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM rides WHERE ride_id = ?", (ride_id,)).fetchone()
        return dict(row) if row else None


def get_or_create_wallet(rider_id: str, baseline_mode: str = "cng_auto") -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM wallets WHERE rider_id = ?", (rider_id,)).fetchone()
        if row:
            return dict(row)
        conn.execute(
            """
            INSERT INTO wallets (rider_id, baseline_mode, total_miles, total_co2_kg, streak_days, updated_at)
            VALUES (?, ?, 0, 0.0, 1, ?)
            """,
            (rider_id, baseline_mode, now),
        )
        return {
            "rider_id": rider_id,
            "baseline_mode": baseline_mode,
            "total_miles": 0,
            "total_co2_kg": 0.0,
            "streak_days": 1,
            "updated_at": now,
        }


def credit_ride_miles(
    ride_id: str,
    rider_id: str,
    co2_saved_kg: float,
    miles_earned: int,
    off_peak: bool,
    pooled: bool,
) -> dict[str, Any]:
    """Credit miles once per verified ride and update wallet balance."""
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        ride = conn.execute("SELECT * FROM rides WHERE ride_id = ?", (ride_id,)).fetchone()
        if not ride:
            raise ValueError("Ride not found")
        if ride["miles_earned"] > 0:
            wallet = conn.execute(
                "SELECT * FROM wallets WHERE rider_id = ?", (rider_id,)
            ).fetchone()
            return dict(wallet)

        conn.execute(
            """
            UPDATE rides
            SET co2_saved_kg = ?, miles_earned = ?, off_peak = ?, pooled_last_mile = ?
            WHERE ride_id = ?
            """,
            (co2_saved_kg, miles_earned, int(off_peak), int(pooled), ride_id),
        )

        wallet = conn.execute(
            "SELECT * FROM wallets WHERE rider_id = ?", (rider_id,)
        ).fetchone()
        if not wallet:
            conn.execute(
                """
                INSERT INTO wallets (rider_id, baseline_mode, total_miles, total_co2_kg, streak_days, updated_at)
                VALUES (?, 'cng_auto', ?, ?, 1, ?)
                """,
                (rider_id, miles_earned, co2_saved_kg, now),
            )
        else:
            conn.execute(
                """
                UPDATE wallets
                SET total_miles = total_miles + ?,
                    total_co2_kg = ROUND(total_co2_kg + ?, 2),
                    updated_at = ?
                WHERE rider_id = ?
                """,
                (miles_earned, co2_saved_kg, now, rider_id),
            )
        updated = conn.execute(
            "SELECT * FROM wallets WHERE rider_id = ?", (rider_id,)
        ).fetchone()
        return dict(updated)


def get_wallet_history(rider_id: str) -> dict[str, Any]:
    wallet = get_or_create_wallet(rider_id)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ride_id, source_station, destination_station, distance_km,
                   status, co2_saved_kg, miles_earned, created_at
            FROM rides
            WHERE rider_id = ?
            ORDER BY created_at DESC
            LIMIT 15
            """,
            (rider_id,),
        ).fetchall()
        redemptions = conn.execute(
            """
            SELECT redemption_id, reward_id, reward_title, miles_cost,
                   voucher_code, created_at
            FROM redemptions
            WHERE rider_id = ?
            ORDER BY created_at DESC
            LIMIT 10
            """,
            (rider_id,),
        ).fetchall()
    return {
        "wallet": wallet,
        "rides": [dict(r) for r in rows],
        "redemptions": [dict(v) for v in redemptions],
    }


def redeem_reward(
    rider_id: str,
    reward_id: str,
    reward_title: str,
    miles_cost: int,
) -> dict[str, Any]:
    """Atomically deduct Green Miles and issue a unique commuter reward voucher."""
    now = datetime.now(timezone.utc).isoformat()
    redemption_id = f"rdm_{uuid.uuid4().hex[:10]}"
    voucher_code = f"SAATHI-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"

    get_or_create_wallet(rider_id)
    with get_conn() as conn:
        cur = conn.execute(
            """
            UPDATE wallets
            SET total_miles = total_miles - ?, updated_at = ?
            WHERE rider_id = ? AND total_miles >= ?
            """,
            (miles_cost, now, rider_id, miles_cost),
        )
        if cur.rowcount == 0:
            raise ValueError("Insufficient Green Miles balance for this reward.")

        conn.execute(
            """
            INSERT INTO redemptions (
                redemption_id, rider_id, reward_id, reward_title,
                miles_cost, voucher_code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                redemption_id,
                rider_id,
                reward_id,
                reward_title,
                miles_cost,
                voucher_code,
                now,
            ),
        )
        wallet = conn.execute(
            "SELECT total_miles FROM wallets WHERE rider_id = ?", (rider_id,)
        ).fetchone()

    return {
        "redemption_id": redemption_id,
        "rider_id": rider_id,
        "reward_id": reward_id,
        "reward_title": reward_title,
        "miles_cost": miles_cost,
        "voucher_code": voucher_code,
        "remaining_miles": int(wallet["total_miles"]),
        "created_at": now,
    }


def get_pending_rides(limit: int = 50) -> list[dict[str, Any]]:
    """Return pending Proof-of-Ride items for Admin moderation without exposing rider PII."""
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT ride_id, source_station, destination_station, distance_km,
                   expected_stops, observed_stops, expected_duration_s,
                   observed_duration_s, confidence, off_peak, pooled_last_mile,
                   created_at
            FROM rides
            WHERE status = 'pending'
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            **dict(r),
            "off_peak": bool(r["off_peak"]),
            "pooled_last_mile": bool(r["pooled_last_mile"]),
        }
        for r in rows
    ]


def update_ride_status(ride_id: str, new_status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE rides SET status = ? WHERE ride_id = ?",
            (new_status, ride_id),
        )


def get_aggregated_insights_data(min_group_size: int = 5) -> dict[str, Any]:
    """Return k-anonymized exit->destination and employer aggregations."""
    with get_conn() as conn:
        totals = conn.execute(
            """
            SELECT COUNT(*) AS cnt, COALESCE(SUM(co2_saved_kg), 0.0) AS co2
            FROM rides
            WHERE status = 'verified'
            """
        ).fetchone()

        station_rows = conn.execute(
            """
            SELECT destination_station,
                   COALESCE(NULLIF(exit_destination, ''), 'Station Vicinity') AS area,
                   ride_hour,
                   COUNT(*) AS ride_count,
                   ROUND(SUM(co2_saved_kg), 2) AS co2_kg
            FROM rides
            WHERE status = 'verified'
            GROUP BY destination_station, area, ride_hour
            HAVING COUNT(*) >= ?
            ORDER BY ride_count DESC
            """,
            (min_group_size,),
        ).fetchall()

        employer_rows = conn.execute(
            """
            SELECT employer_tag,
                   source_station,
                   destination_station,
                   COUNT(*) AS ride_count,
                   ROUND(SUM(co2_saved_kg), 2) AS co2_kg
            FROM rides
            WHERE status = 'verified'
            GROUP BY employer_tag, source_station, destination_station
            HAVING COUNT(*) >= ?
            ORDER BY ride_count DESC
            """,
            (min_group_size,),
        ).fetchall()

    return {
        "total_verified_rides": int(totals["cnt"]),
        "total_co2_saved_kg": round(float(totals["co2"]), 2),
        "station_groups": [dict(r) for r in station_rows],
        "employer_groups": [dict(r) for r in employer_rows],
    }


def get_anonymous_dashboard_analytics(min_group_size: int = 5) -> dict[str, Any]:
    """Return strictly aggregated, non-identifying analytics (zero PII)."""
    today_prefix = datetime.now(timezone.utc).date().isoformat()
    with get_conn() as conn:
        total_users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        active_today = int(
            conn.execute(
                "SELECT COUNT(DISTINCT rider_id) FROM rides WHERE created_at LIKE ?",
                (f"{today_prefix}%",),
            ).fetchone()[0]
        )
        totals = conn.execute(
            """
            SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(co2_saved_kg), 0.0) AS co2,
                   COALESCE(AVG(distance_km), 0.0) AS avg_dist
            FROM rides
            WHERE status = 'verified'
            """
        ).fetchone()
        popular = conn.execute(
            """
            SELECT destination_station, COUNT(*) AS ride_count
            FROM rides
            WHERE status = 'verified'
            GROUP BY destination_station
            HAVING COUNT(*) >= ?
            ORDER BY ride_count DESC
            LIMIT 10
            """,
            (min_group_size,),
        ).fetchall()
        daily = conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS day,
                   COUNT(*) AS ride_count,
                   ROUND(SUM(co2_saved_kg), 2) AS co2_kg
            FROM rides
            WHERE status = 'verified'
            GROUP BY day
            HAVING COUNT(*) >= ?
            ORDER BY day DESC
            LIMIT 14
            """,
            (min_group_size,),
        ).fetchall()
        total_redemptions = int(
            conn.execute("SELECT COUNT(*) FROM redemptions").fetchone()[0]
        )

    return {
        "total_users": total_users,
        "active_users_today": active_today,
        "total_rides": int(totals["cnt"]),
        "total_co2_saved_kg": round(float(totals["co2"]), 2),
        "average_journey_distance_km": round(float(totals["avg_dist"]), 2),
        "popular_stations": [dict(r) for r in popular],
        "daily_ride_statistics": [dict(r) for r in daily],
        "total_redemptions": total_redemptions,
    }


def upsert_safety_session(data: dict[str, Any]) -> dict[str, Any]:
    """Create or update a live student/ladies safety tracking session with an unguessable public token."""
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT * FROM safety_sessions WHERE session_id = ?", (data["session_id"],)
        ).fetchone()
        if existing:
            pub_tok = existing["public_token"] or secrets.token_urlsafe(24)
            conn.execute(
                """
                UPDATE safety_sessions
                SET public_token = ?, rider_id = ?, rider_name = ?, mode = ?,
                    guardian_name = ?, guardian_phone = ?,
                    source_station = ?, destination_station = ?, current_station = ?,
                    stops_completed = ?, total_stops = ?,
                    lat = COALESCE(?, lat), lng = COALESCE(?, lng),
                    sos_active = ?, status_note = ?, updated_at = ?
                WHERE session_id = ?
                """,
                (
                    pub_tok,
                    data["rider_id"],
                    data["rider_name"],
                    data["mode"],
                    data.get("guardian_name", ""),
                    data.get("guardian_phone", ""),
                    data.get("source_station", ""),
                    data.get("destination_station", ""),
                    data.get("current_station", ""),
                    int(data.get("stops_completed", 0)),
                    int(data.get("total_stops", 0)),
                    data.get("lat"),
                    data.get("lng"),
                    1 if data.get("sos_active") else 0,
                    data.get("status_note", ""),
                    now,
                    data["session_id"],
                ),
            )
        else:
            pub_tok = secrets.token_urlsafe(24)
            conn.execute(
                """
                INSERT INTO safety_sessions (
                    session_id, public_token, rider_id, rider_name, mode,
                    guardian_name, guardian_phone,
                    source_station, destination_station, current_station,
                    stops_completed, total_stops, lat, lng,
                    sos_active, status_note, updated_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data["session_id"],
                    pub_tok,
                    data["rider_id"],
                    data["rider_name"],
                    data["mode"],
                    data.get("guardian_name", ""),
                    data.get("guardian_phone", ""),
                    data.get("source_station", ""),
                    data.get("destination_station", ""),
                    data.get("current_station", ""),
                    int(data.get("stops_completed", 0)),
                    int(data.get("total_stops", 0)),
                    data.get("lat"),
                    data.get("lng"),
                    1 if data.get("sos_active") else 0,
                    data.get("status_note", ""),
                    now,
                    now,
                ),
            )
        row = conn.execute(
            "SELECT * FROM safety_sessions WHERE session_id = ?", (data["session_id"],)
        ).fetchone()
    return dict(row)


def get_safety_session(session_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM safety_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
    return dict(row) if row else None


def get_safety_session_public(token: str) -> dict[str, Any] | None:
    """Lookup a live tracking session by public capability token, stripping all PII."""
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT mode, source_station, destination_station, current_station,
                   stops_completed, total_stops, lat, lng, sos_active,
                   status_note, updated_at
            FROM safety_sessions
            WHERE public_token = ?
            """,
            (token,),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["sos_active"] = bool(d["sos_active"])
    return d


def resolve_safety_sos(session_id: str) -> dict[str, Any] | None:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            "UPDATE safety_sessions SET sos_active = 0, status_note = 'Marked safe', updated_at = ? WHERE session_id = ?",
            (now, session_id),
        )
        row = conn.execute(
            "SELECT * FROM safety_sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
    return dict(row) if row else None


def save_otp(phone: str, otp: str, ttl_minutes: int = 10) -> None:
    expires = (datetime.now(timezone.utc) + timedelta(minutes=ttl_minutes)).isoformat()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO otp_codes (phone, otp, expires_at) VALUES (?, ?, ?)
            ON CONFLICT(phone) DO UPDATE SET otp = excluded.otp, expires_at = excluded.expires_at
            """,
            (phone, otp, expires),
        )


def verify_otp_code(phone: str, otp: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT otp, expires_at FROM otp_codes WHERE phone = ?", (phone,)
        ).fetchone()
        if not row:
            return False
        if row["otp"] != otp.strip():
            return False
        if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
            return False
        conn.execute("DELETE FROM otp_codes WHERE phone = ?", (phone,))
    return True


def create_auth_session(token: str, role: str, user_id: str, phone: str = "") -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO auth_sessions (token, role, user_id, phone, created_at) VALUES (?, ?, ?, ?, ?)",
            (token, role, user_id, phone, now),
        )
    return {"token": token, "role": role, "user_id": user_id, "phone": phone, "created_at": now}


def get_auth_session(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM auth_sessions WHERE token = ?", (token,)
        ).fetchone()
    return dict(row) if row else None


def delete_auth_session(token: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM auth_sessions WHERE token = ?", (token,))
