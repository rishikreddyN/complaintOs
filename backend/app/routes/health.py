"""Health endpoints for the API and its external dependencies."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from app.database.supabase import test_supabase_connection
from app.services.groq_service import test_groq_connection
from app.services.hindsight_service import async_test_hindsight_connection, test_hindsight_connection

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, object]:
    """Return safe, best-effort service statuses."""
    supabase = test_supabase_connection()
    groq = test_groq_connection()
    try:
        hindsight = await asyncio.wait_for(async_test_hindsight_connection(), timeout=7.0)
    except asyncio.TimeoutError:
        hindsight = {"status": "disconnected"}
    return {
        "app": {"status": "connected"},
        "supabase": supabase,
        "groq": groq,
        "hindsight": hindsight,
    }
