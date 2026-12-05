"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
FRONTEND_DIR = REPO_ROOT / "frontend"

# Load .env if present (local dev only; Cloud Run uses Secret Manager / env vars)
load_dotenv(REPO_ROOT / ".env")


class Settings:
    """Runtime settings with environment-configurable Gemini model IDs."""

    @property
    def gemini_api_key(self) -> str:
        return os.environ.get("GEMINI_API_KEY", "").strip()

    @property
    def gemini_model(self) -> str:
        return os.environ.get("GEMINI_MODEL", "gemini-3.5-flash").strip()

    @property
    def gemini_live_model(self) -> str:
        return os.environ.get(
            "GEMINI_LIVE_MODEL", "gemini-2.5-flash-native-audio-preview-12-2025"
        ).strip()

    @property
    def enable_maps_grounding(self) -> bool:
        return os.environ.get("ENABLE_MAPS_GROUNDING", "false").lower() in {
            "1",
            "true",
            "yes",
        }

    @property
    def db_path(self) -> Path:
        raw = os.environ.get("DB_PATH", str(REPO_ROOT / "saathi.db"))
        return Path(raw)

    @property
    def enable_demo_seed(self) -> bool:
        return os.environ.get("ENABLE_DEMO_SEED", "true").lower() in {
            "1",
            "true",
            "yes",
        }

    @property
    def max_upload_bytes(self) -> int:
        return int(os.environ.get("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))

    @property
    def daily_ride_cap(self) -> int:
        return int(os.environ.get("DAILY_RIDE_CAP", "4"))

    @property
    def admin_passcode(self) -> str:
        return os.environ.get("ADMIN_PASSCODE", "METRO2026").strip()

    @property
    def admin_username(self) -> str:
        return os.environ.get("ADMIN_USERNAME", "root").strip()

    @property
    def admin_password(self) -> str:
        return os.environ.get("ADMIN_PASSWORD", "a").strip()

    @property
    def otp_demo_mode(self) -> bool:
        return os.environ.get("OTP_DEMO_MODE", "true").lower() in {
            "1",
            "true",
            "yes",
        }

    @property
    def otp_ttl_seconds(self) -> int:
        return int(os.environ.get("OTP_TTL_SECONDS", "300"))

    @property
    def session_ttl_hours(self) -> int:
        return int(os.environ.get("SESSION_TTL_HOURS", "24"))

    @property
    def twilio_account_sid(self) -> str:
        return os.environ.get("TWILIO_ACCOUNT_SID", "").strip()

    @property
    def twilio_auth_token(self) -> str:
        return os.environ.get("TWILIO_AUTH_TOKEN", "").strip()

    @property
    def twilio_from_number(self) -> str:
        return os.environ.get("TWILIO_FROM_NUMBER", "").strip()

    @property
    def twilio_verify_service_sid(self) -> str:
        return os.environ.get("TWILIO_VERIFY_SERVICE_SID", "").strip()

    @property
    def twilio_enabled(self) -> bool:
        return bool(
            self.twilio_account_sid
            and self.twilio_auth_token
            and (self.twilio_verify_service_sid or self.twilio_from_number)
        )


settings = Settings()
