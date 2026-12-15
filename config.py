"""Application settings, read once from the environment.

Importing this module loads the `.env` file (if it exists). Every other
module must take its settings from here instead of calling `os.getenv`
itself, so the `.env` file is always loaded before a value is read.
"""
import os

from dotenv import load_dotenv

load_dotenv()

MIN_SECRET_KEY_LENGTH = 32
PLACEHOLDER_PREFIX = "replace-with"


def _read_secret_key() -> str:
    value = os.getenv("SECRET_KEY", "").strip()
    if not value:
        raise RuntimeError(
            "SECRET_KEY is not set. Copy ..env.example to .env and set "
            "SECRET_KEY to a long random value."
        )
    if value.startswith(PLACEHOLDER_PREFIX):
        raise RuntimeError(
            "SECRET_KEY still has the placeholder value from ..env.example. "
            "Generate a real one: "
            "python -c \"import secrets; print(secrets.token_urlsafe(32))\""
        )
    if len(value) < MIN_SECRET_KEY_LENGTH:
        raise RuntimeError(
            f"SECRET_KEY must be at least {MIN_SECRET_KEY_LENGTH} "
            "characters long."
        )
    return value


SECRET_KEY = _read_secret_key()

DATABASE_URL = os.getenv(
    "DATABASE_URL", "sqlite+aiosqlite:///./online_cinema.db"
)
APP_URL = os.getenv("APP_URL", "http://127.0.0.1:8000")

EMAIL_FROM = os.getenv("EMAIL_FROM", "noreply@example.com")
SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
