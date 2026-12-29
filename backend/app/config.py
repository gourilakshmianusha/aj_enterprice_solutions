"""Application settings, read from environment variables or a .env file."""
from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]  # project root (ajes-website/)
ON_VERCEL = os.environ.get("VERCEL") == "1"
RUNTIME_DATA_DIR = Path("/tmp") if ON_VERCEL else BASE_DIR


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), extra="ignore")

    app_name: str = "AJ Enterprise Solutions"
    environment: str = "development"  # development | production
    site_url: str = "http://localhost:8000"

    # Default: SQLite file in the project folder (no install needed).
    # PostgreSQL: postgresql+psycopg://user:password@localhost:5432/ajes
    # Vercel's source bundle is read-only. SQLite in /tmp lets the function
    # start when no external database is configured, though it is ephemeral.
    database_url: str = f"sqlite:///{(RUNTIME_DATA_DIR / 'ajes.db').as_posix()}"

    # Security
    secret_key: str = "CHANGE-ME-dev-only-secret-key-at-least-32-chars"
    session_hours: int = 8
    cookie_secure: bool = False  # set True in production (HTTPS)
    max_login_failures: int = 5
    lockout_minutes: int = 15

    # First admin (created only when the users table is empty)
    admin_username: str = "admin"
    admin_email: str = "admin@example.com"
    admin_password: str = ""  # empty -> a random one is generated and printed once

    # Uploads
    # Uploaded files on Vercel are also ephemeral. Set UPLOAD_DIR and use a
    # persistent object store for production uploads.
    upload_dir: Path = RUNTIME_DATA_DIR / "uploads"
    max_resume_mb: int = 5
    max_image_mb: int = 8

    # Email (optional). Leave smtp_host empty to disable sending.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "AJ Enterprise Solutions <no-reply@example.com>"
    smtp_starttls: bool = True
    notify_email: str = ""  # where new enquiries/applications are sent
    send_acknowledgements: bool = True

    # CORS: only needed if the frontend is served from a different origin
    cors_origins: str = ""

    # Serve the frontend folder from FastAPI (handy in dev; nginx does it in prod)
    serve_frontend: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    if s.is_production and (s.secret_key.startswith("CHANGE-ME") or len(s.secret_key) < 32):
        raise RuntimeError("SECRET_KEY must be set to a random value of 32+ characters in production")
    if s.is_production and not s.cookie_secure:
        import logging
        logging.getLogger("ajes").warning("COOKIE_SECURE is false in production – session cookies will be sent "
                                          "over plain HTTP. Set COOKIE_SECURE=true once HTTPS is enabled.")
    return s
