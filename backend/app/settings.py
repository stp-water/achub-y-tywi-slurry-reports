"""All settings come from environment variables (see .env.example).

Nothing secret is ever written in the code. Each setting has a plain-English
comment so a non-technical maintainer can see what it does.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


@dataclass
class Settings:
    # "development" or "production". In development, email is only sent to a
    # local test mail catcher, never to a real inbox.
    app_env: str = field(default_factory=lambda: _str("APP_ENV", "development"))

    # Storage
    database_url: str = field(default_factory=lambda: _str("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'data' / 'reports.db'}"))
    photo_dir: Path = field(default_factory=lambda: Path(_str("PHOTO_DIR", str(BACKEND_DIR / "data" / "photos"))))
    reference_data_dir: Path = field(default_factory=lambda: Path(_str("REFERENCE_DATA_DIR", str(BACKEND_DIR / "data" / "reference"))))

    # Web addresses
    frontend_origin: str = field(default_factory=lambda: _str("FRONTEND_ORIGIN", "http://localhost:8080"))
    admin_base_url: str = field(default_factory=lambda: _str("ADMIN_BASE_URL", "http://localhost:8080/admin/"))
    cookie_secure: bool = field(default_factory=lambda: _bool("COOKIE_SECURE", True))

    # Email (SMTP)
    smtp_host: str = field(default_factory=lambda: _str("SMTP_HOST"))
    smtp_port: int = field(default_factory=lambda: _int("SMTP_PORT", 1025))
    smtp_user: str = field(default_factory=lambda: _str("SMTP_USER"))
    smtp_password: str = field(default_factory=lambda: _str("SMTP_PASSWORD"))
    smtp_starttls: bool = field(default_factory=lambda: _bool("SMTP_STARTTLS", False))
    smtp_from: str = field(default_factory=lambda: _str("SMTP_FROM", "reports@example.org"))
    report_email_to: str = field(default_factory=lambda: _str("REPORT_EMAIL_TO", "test-inbox@example.org"))

    # NRW River level, Rainfall and Sea Data API
    nrw_api_base: str = field(default_factory=lambda: _str("NRW_API_BASE", "https://api.naturalresources.wales/rivers-and-seas/v1"))
    nrw_api_key: str = field(default_factory=lambda: _str("NRW_API_KEY"))
    weather_enabled: bool = field(default_factory=lambda: _bool("WEATHER_ENABLED", False))
    weather_window_hours: int = field(default_factory=lambda: _int("WEATHER_WINDOW_HOURS", 24))
    weather_max_gauge_km: float = field(default_factory=lambda: _float("WEATHER_MAX_GAUGE_KM", 15))
    river_level_enabled: bool = field(default_factory=lambda: _bool("RIVER_LEVEL_ENABLED", False))
    river_max_gauge_km: float = field(default_factory=lambda: _float("RIVER_MAX_GAUGE_KM", 15))

    # Merging repeated reports (OPEN DECISION: off until the rule is approved)
    merge_enabled: bool = field(default_factory=lambda: _bool("MERGE_ENABLED", False))
    merge_distance_m: float = field(default_factory=lambda: _float("MERGE_DISTANCE_M", 1000))
    merge_window_hours: float = field(default_factory=lambda: _float("MERGE_WINDOW_HOURS", 24))

    # Retention (OPEN DECISION: off until the data controller approves)
    retention_enabled: bool = field(default_factory=lambda: _bool("RETENTION_ENABLED", False))
    retention_personal_days: int = field(default_factory=lambda: _int("RETENTION_PERSONAL_DAYS", 730))
    retention_weather_days: int = field(default_factory=lambda: _int("RETENTION_WEATHER_DAYS", 365))
    # Backups (scripts/backup.py). How long to keep them must match the retention decision (Section 9 item 2).
    backup_dir: Path = field(default_factory=lambda: Path(_str("BACKUP_DIR", str(BACKEND_DIR / "data" / "backups"))))
    backup_keep_days: int = field(default_factory=lambda: _int("BACKUP_KEEP_DAYS", 14))

    # Limits
    max_photos: int = field(default_factory=lambda: _int("MAX_PHOTOS", 3))
    max_photo_mb: float = field(default_factory=lambda: _float("MAX_PHOTO_MB", 8))
    max_request_mb: float = field(default_factory=lambda: _float("MAX_REQUEST_MB", 30))
    photo_max_edge_px: int = field(default_factory=lambda: _int("PHOTO_MAX_EDGE_PX", 1600))
    comments_max_chars: int = field(default_factory=lambda: _int("COMMENTS_MAX_CHARS", 2000))
    report_rate_limit: str = field(default_factory=lambda: _str("REPORT_RATE_LIMIT", "5/600"))   # 5 per 600 seconds
    login_rate_limit: str = field(default_factory=lambda: _str("LOGIN_RATE_LIMIT", "5/900"))     # 5 per 900 seconds
    session_hours: int = field(default_factory=lambda: _int("SESSION_HOURS", 8))
    min_password_length: int = field(default_factory=lambda: _int("MIN_PASSWORD_LENGTH", 12))

    # Public page
    privacy_url: str = field(default_factory=lambda: _str("PRIVACY_URL"))  # empty = "coming soon"

    def rate(self, value: str) -> tuple[int, int]:
        count, seconds = value.split("/")
        return int(count), int(seconds)
