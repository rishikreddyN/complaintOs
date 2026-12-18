"""Supabase client initialization and connectivity checks."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from supabase import Client, create_client
from supabase.client import ClientOptions

from app.config import settings

logger = logging.getLogger(__name__)

_client: Client | None = None
_initialization_error: str | None = None


def get_supabase_client() -> Client | None:
    """Return a reusable client, or ``None`` when configuration is incomplete."""
    global _client, _initialization_error
    if _client is not None:
        return _client
    if settings.missing("supabase_url", "supabase_key"):
        return None
    try:
        _client = create_client(
            settings.supabase_url,
            settings.supabase_key,
            options=ClientOptions(postgrest_client_timeout=5, postgrest_client_retry=False),
        )
        return _client
    except Exception as exc:  # SDK exceptions vary by version.
        _initialization_error = type(exc).__name__
        logger.warning("Supabase client initialization failed: %s", type(exc).__name__)
        return None


def test_supabase_connection() -> dict[str, Any]:
    """Check Supabase reachability without assuming any application table exists."""
    if settings.missing("supabase_url", "supabase_key"):
        return {"status": "not_configured"}
    if get_supabase_client() is None:
        return {"status": "error"}
    try:
        response = httpx.get(
            f"{settings.supabase_url.rstrip('/')}/rest/v1/",
            headers={
                "apikey": settings.supabase_key,
                "Authorization": f"Bearer {settings.supabase_key}",
            },
            timeout=5.0,
        )
        return {"status": "connected" if response.status_code < 400 else "error"}
    except httpx.HTTPError:
        return {"status": "disconnected"}
    except Exception as exc:
        logger.warning("Supabase connectivity check failed: %s", type(exc).__name__)
        return {"status": "error"}
