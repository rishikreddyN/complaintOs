"""Hindsight integration using the current official ``hindsight-client`` SDK."""

from __future__ import annotations

import logging
import asyncio
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)
TEST_MEMORY = "ComplaintOS integration test: A customer reported a delayed UPI refund."

try:
    from hindsight_client import Hindsight
except ImportError:  # Keep the API importable before optional installation.
    Hindsight = None  # type: ignore[assignment,misc]


_client: Any | None = None


def get_hindsight_client() -> Any | None:
    """Return a configured official Hindsight HTTP client, if available."""
    global _client
    if _client is not None:
        return _client
    if Hindsight is None or settings.missing("hindsight_base_url", "hindsight_api_key"):
        return None
    try:
        _client = Hindsight(
            base_url=settings.hindsight_base_url,
            api_key=settings.hindsight_api_key,
            timeout=5.0,
        )
        return _client
    except Exception as exc:
        logger.warning("Hindsight client initialization failed: %s", type(exc).__name__)
        return None


def test_hindsight_connection() -> dict[str, Any]:
    """Create/access a bank, retain a test memory, and verify recall retrieves it."""
    client = get_hindsight_client()
    if client is None:
        return {"status": "not_configured"}
    try:
        try:
            client.create_bank(bank_id=settings.hindsight_bank_id, name="ComplaintOS Shop A")
        except Exception:
            # The bank may already exist; retain/recall below are the actual check.
            pass
        client.retain(bank_id=settings.hindsight_bank_id, content=TEST_MEMORY, retain_async=False)
        result = client.recall(bank_id=settings.hindsight_bank_id, query="What happened with the UPI refund?")
        found = any(TEST_MEMORY in getattr(memory, "text", "") for memory in result.results)
        return {"status": "connected" if found else "error"}
    except Exception as exc:
        logger.warning("Hindsight connectivity check failed: %s", type(exc).__name__)
        return {"status": "error"}


async def async_test_hindsight_connection() -> dict[str, Any]:
    """Async health check for FastAPI's event loop using the SDK async methods."""
    # The SDK's network methods are blocking in some released versions. Keep
    # them off FastAPI's event loop so the health route can enforce a timeout.
    return await asyncio.to_thread(test_hindsight_connection)


def retain_complaint_experience(complaint: dict[str, Any]) -> dict[str, str]:
    """Retain a customer-reported complaint without claiming a verified root cause."""
    client = get_hindsight_client()
    if client is None:
        return {"status": "not_configured"}
    content = (
        f"Complaint {complaint['complaint_id']} was submitted.\n"
        f"Category: {complaint['category']}.\n"
        f"Payment method: {complaint.get('payment_method') or 'not provided'}.\n"
        f"Delay: {complaint.get('delay_days') if complaint.get('delay_days') is not None else 'not provided'} days.\n"
        f"Customer issue: {complaint.get('customer_issue') or complaint['description']}.\n"
        f"Support experience: {complaint.get('support_experience') or 'not provided'}.\n"
        "Status: Open.\n"
        "This is a customer-reported complaint. No root cause has been verified."
    )
    try:
        client.retain(bank_id=settings.hindsight_bank_id, content=content, retain_async=False)
        return {"status": "retained"}
    except Exception as exc:
        logger.warning("Hindsight complaint retention failed: %s", type(exc).__name__)
        return {"status": "failed"}


def recall_complaint_experiences(query: str) -> dict[str, Any]:
    """Recall historical complaint experiences from the configured bank."""
    client = get_hindsight_client()
    if client is None:
        return {"status": "not_configured", "results": []}
    try:
        response = client.recall(
            bank_id=settings.hindsight_bank_id,
            query=query,
            max_tokens=4096,
            budget="mid",
            include_source_facts=True,
        )
        return {"status": "recalled", "results": list(getattr(response, "results", []) or [])}
    except Exception as exc:
        logger.warning("Hindsight recall failed: %s", type(exc).__name__)
        return {"status": "error", "results": []}


def reflect_organizational_insight(query: str) -> dict[str, Any]:
    """Use Hindsight Reflect for an explicitly requested higher-level synthesis."""
    client = get_hindsight_client()
    if client is None:
        return {"status": "not_configured", "text": None}
    try:
        response = client.reflect(bank_id=settings.hindsight_bank_id, query=query, budget="low", max_tokens=1200)
        return {"status": "reflected", "text": getattr(response, "text", None)}
    except Exception as exc:
        logger.warning("Hindsight reflect failed: %s", type(exc).__name__)
        return {"status": "error", "text": None}


def _retain_learning_experience(document_id: str, content: str) -> dict[str, str]:
    client = get_hindsight_client()
    if client is None:
        return {"status": "not_configured"}
    try:
        client.retain(
            bank_id=settings.hindsight_bank_id,
            content=content,
            document_id=document_id,
            update_mode="replace",
            retain_async=False,
        )
        return {"status": "retained"}
    except Exception as exc:
        logger.warning("Hindsight learning retention failed: %s", type(exc).__name__)
        return {"status": "failed"}


def retain_investigation_experience(investigation: dict[str, Any]) -> dict[str, str]:
    """Retain an investigation as an experience while preserving verification state."""
    evidence = investigation.get("supporting_evidence") or []
    evidence_text = "; ".join(evidence) if evidence else "No supporting evidence recorded."
    content = (
        f"Complaint {investigation['complaint_id']} investigation {investigation['id']}.\n"
        f"Suspected cause: {investigation['suspected_cause']}.\n"
        f"Confirmed cause: {investigation.get('confirmed_cause') or 'None; not verified'}.\n"
        f"Investigation status: {investigation['investigation_status']}.\n"
        f"Supporting evidence: {evidence_text}\n"
        f"Notes: {investigation.get('notes') or 'None'}.\n"
        "This is an investigation record; a suspected cause is not a verified finding unless explicitly confirmed."
    )
    return _retain_learning_experience(f"investigation:{investigation['id']}", content)


def retain_resolution_experience(resolution: dict[str, Any]) -> dict[str, str]:
    """Retain both successful and unsuccessful resolution outcomes for future recall."""
    content = (
        f"Complaint {resolution['complaint_id']} resolution {resolution['id']}.\n"
        f"Action taken: {resolution['action_taken']}.\n"
        f"Outcome: {resolution['outcome']}.\n"
        f"Outcome verified: {resolution['outcome_verified']}.\n"
        f"Recurrence observed: {resolution.get('recurrence_observed') if resolution.get('recurrence_observed') is not None else 'unknown'}.\n"
        f"Notes: {resolution.get('notes') or 'None'}.\n"
        "This is an observed intervention outcome; it does not independently verify the root cause."
    )
    return _retain_learning_experience(f"resolution:{resolution['id']}", content)
