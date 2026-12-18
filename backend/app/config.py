"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


_BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(_BACKEND_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    """Non-secret application settings and optional external credentials."""

    supabase_url: str | None = os.getenv("SUPABASE_URL") or None
    supabase_key: str | None = os.getenv("SUPABASE_KEY") or None
    groq_api_key: str | None = os.getenv("GROQ_API_KEY") or None
    hindsight_api_key: str | None = os.getenv("HINDSIGHT_API_KEY") or None
    hindsight_base_url: str | None = os.getenv("HINDSIGHT_BASE_URL") or None
    hindsight_bank_id: str = os.getenv("HINDSIGHT_BANK_ID", "shop_a_complaints")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    app_env: str = os.getenv("APP_ENV", "development")
    app_name: str = os.getenv("APP_NAME", "ComplaintOS")
    app_version: str = os.getenv("APP_VERSION", "1.0.0")

    def missing(self, *names: str) -> list[str]:
        """Return configured field names that are empty or absent."""
        return [name for name in names if not getattr(self, name)]


settings = Settings()
