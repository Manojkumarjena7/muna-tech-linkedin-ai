"""
config.py — Centralised configuration loader
Reads from .env and exposes typed constants to the rest of the project.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# ── Load .env file ──────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")


def _require(key: str) -> str:
    """Return env-var value or raise a clear error."""
    value = os.getenv(key)
    if not value:
        raise EnvironmentError(
            f"Required environment variable '{key}' is missing. "
            f"Copy .env.example → .env and fill it in."
        )
    return value


def _optional(key: str, default: str = "") -> str:
    return os.getenv(key, default)


# ── AI ──────────────────────────────────────────────────────────────────────
GEMINI_API_KEY: str = _require("GEMINI_API_KEY")

# ── LinkedIn ────────────────────────────────────────────────────────────────
LINKEDIN_EMAIL: str = _require("LINKEDIN_EMAIL")
LINKEDIN_PASSWORD: str = _require("LINKEDIN_PASSWORD")

# ── Telegram ────────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN: str = _optional("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID: str = _optional("TELEGRAM_CHAT_ID")

# ── Mode ────────────────────────────────────────────────────────────────────
POSTING_MODE: str = _optional("POSTING_MODE", "manual")  # "manual" | "auto"
AUTO_POST: bool = POSTING_MODE.strip().lower() == "auto"

# ── Scheduler ───────────────────────────────────────────────────────────────
SCHEDULE_MIN_HOURS: float = float(_optional("SCHEDULE_MIN_HOURS", "2"))
SCHEDULE_MAX_HOURS: float = float(_optional("SCHEDULE_MAX_HOURS", "4"))

# ── Image Generation ────────────────────────────────────────────────────────
IMAGE_PROBABILITY: float = float(_optional("IMAGE_PROBABILITY", "0.3"))

# ── Paths ───────────────────────────────────────────────────────────────────
DATABASE_PATH: Path = BASE_DIR / _optional("DATABASE_PATH", "database/linkedin_publisher.db")
IMAGES_DIR: Path = BASE_DIR / _optional("IMAGES_DIR", "images")
LOGS_DIR: Path = BASE_DIR / _optional("LOGS_DIR", "logs")

# Ensure directories exist
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
IMAGES_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# ── Playwright ──────────────────────────────────────────────────────────────
HEADLESS: bool = _optional("HEADLESS", "true").strip().lower() == "true"

# ── Retry ───────────────────────────────────────────────────────────────────
MAX_RETRIES: int = int(_optional("MAX_RETRIES", "3"))
RETRY_DELAY_SECONDS: int = int(_optional("RETRY_DELAY_SECONDS", "5"))

# ── Post Constraints ────────────────────────────────────────────────────────
POST_MIN_WORDS: int = 100
POST_MAX_WORDS: int = 250

# ── LinkedIn URLs ───────────────────────────────────────────────────────────
LINKEDIN_LOGIN_URL = "https://www.linkedin.com/login"
LINKEDIN_FEED_URL = "https://www.linkedin.com/feed/"
