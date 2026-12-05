"""Authentication & role-based access control for Saathi (User Mobile+OTP & Admin)."""

from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import Depends, HTTPException, Request, Response, WebSocket

from .config import settings
from .db import get_conn, get_or_create_wallet
from .models import AuthUserInfo, OtpRequestResponse

logger = logging.getLogger(__name__)

SESSION_COOKIE_NAME = "saathi_session"
_TWILIO_VERIFY_MARKER = "__TWILIO_VERIFY__"


def _hash_value(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _hash_otp(challenge_id: str, otp: str) -> str:
    return _hash_value(f"{challenge_id}:{otp.strip()}")


def normalize_phone(raw_phone: str) -> str:
    """Normalize Indian or E.164 mobile numbers to +91XXXXXXXXXX (or +<digits>)."""
    cleaned = re.sub(r"[\s\-()]+", "", (raw_phone or "").strip())
    if not cleaned:
        raise HTTPException(status_code=400, detail="Mobile number is required.")

    if cleaned.startswith("0") and len(cleaned) == 11 and cleaned[1:].isdigit():
        cleaned = cleaned[1:]

    if len(cleaned) == 10 and cleaned.isdigit():
        if cleaned[0] not in "6789":
            raise HTTPException(
                status_code=400,
                detail="Enter a valid 10-digit Indian mobile number (starting with 6-9).",
            )
        return f"+91{cleaned}"

    if cleaned.startswith("91") and len(cleaned) == 12 and cleaned[2:].isdigit():
        if cleaned[2] not in "6789":
            raise HTTPException(
                status_code=400,
                detail="Enter a valid 10-digit Indian mobile number.",
            )
        return f"+{cleaned}"

    if cleaned.startswith("+") and cleaned[1:].isdigit() and 10 <= len(cleaned[1:]) <= 15:
        if cleaned.startswith("+91") and (len(cleaned) != 13 or cleaned[3] not in "6789"):
            raise HTTPException(
                status_code=400,
                detail="Enter a valid 10-digit Indian mobile number after +91.",
            )
        return cleaned

    raise HTTPException(
        status_code=400,
        detail="Enter a valid mobile number (e.g. 9876543210 or +919876543210).",
    )


def mask_phone(phone: str) -> str:
    if len(phone) <= 6:
        return phone
    return f"{phone[:3]}••••••{phone[-4:]}"


def rider_id_from_phone(phone: str) -> str:
    if phone.startswith("+91") and len(phone) == 13:
        return f"rider_{phone[3:]}"
    return f"rider_{_hash_value(phone)[:10]}"


def _twilio_error_detail(res: httpx.Response) -> tuple[int, str]:
    try:
        payload = res.json()
    except Exception:
        payload = {}
    code = payload.get("code")
    msg = payload.get("message") or f"Twilio request failed ({res.status_code})."
    if code == 21608:
        return (
            400,
            "Twilio Free Trial can only send SMS to phone numbers verified in your Twilio Console.",
        )
    if code == 21211:
        return 400, "Invalid mobile number for SMS delivery."
    if code == 20003:
        return 502, "Twilio authentication failed. Check TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN."
    return (400 if 400 <= res.status_code < 500 else 502), msg


def _start_twilio_verify(phone: str) -> None:
    url = (
        f"https://verify.twilio.com/v2/Services/"
        f"{settings.twilio_verify_service_sid}/Verifications"
    )
    try:
        res = httpx.post(
            url,
            data={"To": phone, "Channel": "sms"},
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        logger.warning("Twilio Verify send error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Could not reach Twilio Verify service. Please try again.",
        ) from exc
    if res.status_code >= 400:
        status_code, detail = _twilio_error_detail(res)
        raise HTTPException(status_code=status_code, detail=detail)


def _check_twilio_verify(phone: str, otp: str) -> bool:
    url = (
        f"https://verify.twilio.com/v2/Services/"
        f"{settings.twilio_verify_service_sid}/VerificationCheck"
    )
    try:
        res = httpx.post(
            url,
            data={"To": phone, "Code": otp},
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        logger.warning("Twilio Verify check error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Could not reach Twilio Verify service. Please try again.",
        ) from exc
    if res.status_code == 404:
        return False
    if res.status_code >= 400:
        status_code, detail = _twilio_error_detail(res)
        raise HTTPException(status_code=status_code, detail=detail)
    return res.json().get("status") == "approved"


def _send_twilio_sms(phone: str, otp: str) -> None:
    url = (
        f"https://api.twilio.com/2010-04-01/Accounts/"
        f"{settings.twilio_account_sid}/Messages.json"
    )
    ttl_mins = max(1, round(settings.otp_ttl_seconds / 60))
    body = f"Your Saathi Pune Metro OTP is {otp}. Valid for {ttl_mins} min."
    try:
        res = httpx.post(
            url,
            data={
                "To": phone,
                "From": settings.twilio_from_number,
                "Body": body,
            },
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=10.0,
        )
    except httpx.HTTPError as exc:
        logger.warning("Twilio SMS send error: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="Could not reach Twilio SMS service. Please try again.",
        ) from exc
    if res.status_code >= 400:
        status_code, detail = _twilio_error_detail(res)
        raise HTTPException(status_code=status_code, detail=detail)


def request_mobile_otp(raw_phone: str, name: str = "") -> OtpRequestResponse:
    """Create a short-lived 6-digit OTP challenge and deliver via Twilio (if configured) or Demo mode."""
    phone = normalize_phone(raw_phone)
    challenge_id = f"otp_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    ttl = max(60, settings.otp_ttl_seconds)
    expires_at = (now + timedelta(seconds=ttl)).isoformat()

    using_twilio = settings.twilio_enabled
    demo_otp: str | None = None

    if using_twilio:
        if settings.twilio_verify_service_sid:
            _start_twilio_verify(phone)
            stored_hash = _TWILIO_VERIFY_MARKER
        else:
            otp = f"{secrets.randbelow(1000000):06d}"
            _send_twilio_sms(phone, otp)
            stored_hash = _hash_otp(challenge_id, otp)
    else:
        if not settings.otp_demo_mode:
            raise HTTPException(
                status_code=503,
                detail="SMS OTP service is not configured. Set Twilio credentials or enable OTP_DEMO_MODE.",
            )
        otp = f"{secrets.randbelow(1000000):06d}"
        stored_hash = _hash_otp(challenge_id, otp)
        demo_otp = otp

    with get_conn() as conn:
        # Invalidate previous unused OTP challenges for this number
        conn.execute(
            "UPDATE otp_challenges SET used = 1 WHERE phone = ? AND used = 0",
            (phone,),
        )
        conn.execute(
            """
            INSERT INTO otp_challenges (
                challenge_id, phone, otp_hash, attempts, max_attempts, used, expires_at, created_at
            ) VALUES (?, ?, ?, 0, 5, 0, ?, ?)
            """,
            (challenge_id, phone, stored_hash, expires_at, now.isoformat()),
        )

    masked = mask_phone(phone)
    msg = (
        f"OTP sent via SMS to {masked}."
        if using_twilio
        else f"Demo OTP generated for {masked}."
    )
    return OtpRequestResponse(
        challenge_id=challenge_id,
        phone_masked=masked,
        expires_in_seconds=ttl,
        demo_otp=demo_otp,
        message=msg,
    )


def _create_session(
    *,
    subject_id: str,
    role: str,
    display_name: str,
    phone: str | None,
    rider_id: str,
) -> tuple[str, str, AuthUserInfo]:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(hours=max(1, settings.session_ttl_hours))).isoformat()

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO auth_sessions (
                token_hash, subject_id, role, display_name, phone, rider_id, expires_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _hash_value(token),
                subject_id,
                role,
                display_name,
                phone,
                rider_id,
                expires_at,
                now.isoformat(),
            ),
        )

    user = AuthUserInfo(
        id=subject_id,
        role=role,  # type: ignore[arg-type]
        name=display_name,
        phone=phone,
        rider_id=rider_id,
    )
    return token, expires_at, user


def verify_mobile_otp(
    raw_phone: str,
    otp_raw: str,
    challenge_id: str | None = None,
    name: str = "",
) -> tuple[str, str, AuthUserInfo]:
    """Verify OTP, upsert commuter user + wallet, and issue a 'user' session."""
    phone = normalize_phone(raw_phone)
    otp = (otp_raw or "").strip()
    if not (len(otp) == 6 and otp.isdigit()):
        raise HTTPException(status_code=400, detail="Enter the 6-digit OTP.")

    now = datetime.now(timezone.utc)
    error_to_raise: HTTPException | None = None
    with get_conn() as conn:
        if challenge_id:
            row = conn.execute(
                """
                SELECT * FROM otp_challenges
                WHERE challenge_id = ? AND phone = ? AND used = 0
                """,
                (challenge_id, phone),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM otp_challenges
                WHERE phone = ? AND used = 0
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (phone,),
            ).fetchone()

        if not row:
            raise HTTPException(
                status_code=401,
                detail="No active OTP found. Please request a new OTP.",
            )

        expires_at = datetime.fromisoformat(row["expires_at"])
        if expires_at <= now:
            conn.execute(
                "UPDATE otp_challenges SET used = 1 WHERE challenge_id = ?",
                (row["challenge_id"],),
            )
            error_to_raise = HTTPException(
                status_code=401,
                detail="OTP expired. Please request a new OTP.",
            )
        elif int(row["attempts"]) >= int(row["max_attempts"]):
            conn.execute(
                "UPDATE otp_challenges SET used = 1 WHERE challenge_id = ?",
                (row["challenge_id"],),
            )
            error_to_raise = HTTPException(
                status_code=429,
                detail="Too many incorrect OTP attempts. Request a new OTP.",
            )
        else:
            expected_hash = row["otp_hash"]
            if expected_hash == _TWILIO_VERIFY_MARKER and settings.twilio_verify_service_sid:
                otp_valid = _check_twilio_verify(phone, otp)
            else:
                actual_hash = _hash_otp(row["challenge_id"], otp)
                otp_valid = hmac.compare_digest(expected_hash, actual_hash)

            if not otp_valid:
                new_attempts = int(row["attempts"]) + 1
                exhausted = new_attempts >= int(row["max_attempts"])
                conn.execute(
                    "UPDATE otp_challenges SET attempts = ? WHERE challenge_id = ?",
                    (new_attempts, row["challenge_id"]),
                )
                remaining = max(0, int(row["max_attempts"]) - new_attempts)
                error_to_raise = HTTPException(
                    status_code=401,
                    detail=(
                        "Too many incorrect OTP attempts. Request a new OTP."
                        if exhausted
                        else f"Invalid OTP. {remaining} attempt(s) remaining."
                    ),
                )
            else:
                conn.execute(
                    "UPDATE otp_challenges SET used = 1 WHERE challenge_id = ?",
                    (row["challenge_id"],),
                )

                user_id = rider_id_from_phone(phone)
                existing = conn.execute(
                    "SELECT * FROM users WHERE phone = ?", (phone,)
                ).fetchone()
                clean_name = name.strip()
                if existing:
                    display_name = clean_name or existing["name"]
                    conn.execute(
                        "UPDATE users SET name = ?, last_login_at = ? WHERE user_id = ?",
                        (display_name, now.isoformat(), existing["user_id"]),
                    )
                    user_id = existing["user_id"]
                else:
                    display_name = clean_name or f"Commuter {phone[-4:]}"
                    conn.execute(
                        """
                        INSERT INTO users (user_id, phone, name, created_at, last_login_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (user_id, phone, display_name, now.isoformat(), now.isoformat()),
                    )

    if error_to_raise is not None:
        raise error_to_raise

    get_or_create_wallet(user_id)
    return _create_session(
        subject_id=user_id,
        role="user",
        display_name=display_name,
        phone=phone,
        rider_id=user_id,
    )


def login_admin(
    username: str, password: str, client_key: str = "global"
) -> tuple[str, str, AuthUserInfo]:
    """Authenticate an admin using configured username and password with brute-force lockout."""
    now = datetime.now(timezone.utc)
    rate_key = f"admin:{client_key or 'global'}"

    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM auth_rate_limits WHERE rate_key = ?", (rate_key,)
        ).fetchone()
        if row and row["locked_until"]:
            locked_until = datetime.fromisoformat(row["locked_until"])
            if locked_until > now:
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed admin login attempts. Try again in a few minutes.",
                )

    user_ok = bool(settings.admin_username) and hmac.compare_digest(
        username.strip(), settings.admin_username
    )
    pass_ok = bool(settings.admin_password) and hmac.compare_digest(
        password, settings.admin_password
    )

    if not (user_ok and pass_ok):
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM auth_rate_limits WHERE rate_key = ?", (rate_key,)
            ).fetchone()
            window_expired = True
            if row:
                window_start = datetime.fromisoformat(row["window_start"])
                window_expired = (now - window_start) > timedelta(minutes=5)
            failures = 1 if window_expired or not row else int(row["failures"]) + 1
            win_start = now.isoformat() if window_expired or not row else row["window_start"]
            locked_until = (
                (now + timedelta(minutes=5)).isoformat() if failures >= 5 else None
            )
            conn.execute(
                """
                INSERT INTO auth_rate_limits (rate_key, failures, window_start, locked_until)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(rate_key) DO UPDATE SET
                    failures = excluded.failures,
                    window_start = excluded.window_start,
                    locked_until = excluded.locked_until
                """,
                (rate_key, failures, win_start, locked_until),
            )
        if failures >= 5:
            raise HTTPException(
                status_code=429,
                detail="Too many failed admin login attempts. Try again in a few minutes.",
            )
        raise HTTPException(
            status_code=401, detail="Invalid admin username or password."
        )

    with get_conn() as conn:
        conn.execute("DELETE FROM auth_rate_limits WHERE rate_key = ?", (rate_key,))

    return _create_session(
        subject_id=f"admin:{settings.admin_username}",
        role="admin",
        display_name="Metro Admin",
        phone=None,
        rider_id="admin_demo",
    )


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=max(1, settings.session_ttl_hours) * 3600,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


def extract_token_from_request(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME, "").strip()
    return cookie_token or None


def lookup_session(token: str | None) -> AuthUserInfo | None:
    if not token:
        return None
    now = datetime.now(timezone.utc)
    token_hash = _hash_value(token)
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM auth_sessions WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        if datetime.fromisoformat(row["expires_at"]) <= now:
            conn.execute(
                "DELETE FROM auth_sessions WHERE token_hash = ?", (token_hash,)
            )
            return None

    return AuthUserInfo(
        id=row["subject_id"],
        role=row["role"],  # type: ignore[arg-type]
        name=row["display_name"],
        phone=row["phone"],
        rider_id=row["rider_id"],
    )


def revoke_session(token: str | None) -> None:
    if not token:
        return
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM auth_sessions WHERE token_hash = ?",
            (_hash_value(token),),
        )


def get_current_user(request: Request) -> AuthUserInfo:
    token = extract_token_from_request(request)
    user = lookup_session(token)
    if not user:
        raise HTTPException(
            status_code=401, detail="Authentication required. Please log in."
        )
    return user


def require_admin(user: AuthUserInfo = Depends(get_current_user)) -> AuthUserInfo:
    if user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required to view insights.",
        )
    return user


def get_ws_user(websocket: WebSocket) -> AuthUserInfo | None:
    token = websocket.query_params.get("token", "").strip()
    if not token:
        token = websocket.cookies.get(SESSION_COOKIE_NAME, "").strip()
    return lookup_session(token or None)
