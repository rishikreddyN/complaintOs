"""Supabase query helpers for complaint ingestion and Part 2 tables."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any
import uuid

from supabase import Client

from app.database.supabase import get_supabase_client


@dataclass(frozen=True)
class ComplaintInsertResult:
    record: dict[str, Any]
    created: bool


@dataclass(frozen=True)
class WorkflowInsertResult:
    record: dict[str, Any]
    created: bool


WORKFLOW_NAMESPACE = uuid.UUID("0f3c7b1c-1a65-4c7f-bf4d-4e3c3ca50c72")
logger = logging.getLogger(__name__)


def _require_client(client: Client | Any | None) -> Any:
    resolved = client or get_supabase_client()
    if resolved is None:
        raise RuntimeError("Supabase is not configured")
    return resolved


def _first(response: Any) -> dict[str, Any] | None:
    data = getattr(response, "data", None)
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def next_complaint_id(*, client: Any | None = None) -> str:
    response = _require_client(client).rpc("next_complaint_id").execute()
    value = getattr(response, "data", None)
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value and isinstance(value[0], dict):
        return str(next(iter(value[0].values())))
    raise RuntimeError("Supabase did not return a complaint ID")


def get_complaint_by_id(complaint_id: str, *, client: Any | None = None) -> dict[str, Any] | None:
    response = _require_client(client).table("complaints").select("*").eq("complaint_id", complaint_id).limit(1).execute()
    return _first(response)


def get_complaint_by_uuid(complaint_uuid: str, *, client: Any | None = None) -> dict[str, Any] | None:
    response = _require_client(client).table("complaints").select("*").eq("id", complaint_uuid).limit(1).execute()
    return _first(response)


def get_complaint_by_idempotency_key(key: str, *, client: Any | None = None) -> dict[str, Any] | None:
    response = _require_client(client).table("complaints").select("*").eq("idempotency_key", key).limit(1).execute()
    return _first(response)


def insert_complaint(
    complaint: dict[str, Any],
    *,
    client: Any | None = None,
    idempotency_key: str | None = None,
) -> ComplaintInsertResult:
    resolved_client = _require_client(client)
    if idempotency_key:
        existing = get_complaint_by_idempotency_key(idempotency_key, client=resolved_client)
        if existing:
            return ComplaintInsertResult(existing, False)
    row = dict(complaint)
    row["complaint_id"] = next_complaint_id(client=resolved_client)
    if idempotency_key:
        row["idempotency_key"] = idempotency_key
    try:
        response = resolved_client.table("complaints").insert(row).execute()
        inserted = _first(response)
        if inserted is None:
            raise RuntimeError("Supabase returned no inserted complaint")
        return ComplaintInsertResult(inserted, True)
    except Exception:
        logger.exception("workflow_stage=supabase_insert query=complaints input_type=%s", type(row).__name__)
        if idempotency_key:
            existing = get_complaint_by_idempotency_key(idempotency_key, client=resolved_client)
            if existing:
                return ComplaintInsertResult(existing, False)
        raise


def get_complaints(
    *,
    category: str | None = None,
    status: str | None = None,
    payment_method: str | None = None,
    limit: int = 50,
    offset: int = 0,
    client: Any | None = None,
) -> list[dict[str, Any]]:
    query = _require_client(client).table("complaints").select("*")
    if category:
        query = query.eq("category", category)
    if status:
        query = query.eq("status", status)
    if payment_method:
        query = query.eq("payment_method", payment_method)
    try:
        response = query.order("created_at", desc=True).range(offset, offset + limit - 1).execute()
        return getattr(response, "data", None) or []
    except Exception:
        logger.exception("workflow_stage=supabase_list query=complaints input_type=%s", type(query).__name__)
        raise


def fetch_complaints(*, client: Any | None = None, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
    return get_complaints(client=client, limit=limit, offset=offset)


def fetch_complaints_by_category(category: str, *, client: Any | None = None) -> list[dict[str, Any]]:
    return get_complaints(category=category, client=client)


def fetch_complaints_by_status(status: str, *, client: Any | None = None) -> list[dict[str, Any]]:
    return get_complaints(status=status, client=client)


def fetch_investigations_for_complaint(complaint_uuid: str, *, client: Any | None = None) -> list[dict[str, Any]]:
    response = _require_client(client).table("investigations").select("*").eq("complaint_id", complaint_uuid).execute()
    return getattr(response, "data", None) or []


def fetch_resolutions_for_complaint(complaint_uuid: str, *, client: Any | None = None) -> list[dict[str, Any]]:
    response = _require_client(client).table("resolutions").select("*").eq("complaint_id", complaint_uuid).execute()
    return getattr(response, "data", None) or []


def count_complaints_by_category(*, client: Any | None = None) -> dict[str, int]:
    rows = fetch_complaints(client=client, limit=10000)
    counts: dict[str, int] = {}
    for row in rows:
        category = row.get("category")
        if category:
            counts[category] = counts.get(category, 0) + 1
    return counts


def _workflow_uuid(kind: str, idempotency_key: str | None) -> str:
    if idempotency_key:
        return str(uuid.uuid5(WORKFLOW_NAMESPACE, f"{kind}:{idempotency_key}"))
    return str(uuid.uuid4())


def _complaint_uuid(complaint_id: str, *, client: Any | None = None) -> str:
    complaint = get_complaint_by_id(complaint_id, client=client)
    if complaint is None:
        raise LookupError("Complaint not found")
    return str(complaint["id"])


def get_investigation_by_id(investigation_id: str, *, client: Any | None = None) -> dict[str, Any] | None:
    response = _require_client(client).table("investigations").select("*").eq("id", investigation_id).limit(1).execute()
    return _first(response)


def insert_investigation(
    investigation: dict[str, Any],
    *,
    client: Any | None = None,
    idempotency_key: str | None = None,
) -> WorkflowInsertResult:
    resolved_client = _require_client(client)
    row = dict(investigation)
    row["complaint_id"] = _complaint_uuid(str(row.pop("complaint_id")), client=resolved_client)
    row["id"] = _workflow_uuid("investigation", idempotency_key)
    existing = get_investigation_by_id(row["id"], client=resolved_client) if idempotency_key else None
    if existing:
        return WorkflowInsertResult(existing, False)
    response = resolved_client.table("investigations").upsert(row, on_conflict="id").execute()
    inserted = _first(response)
    if inserted is None:
        raise RuntimeError("Supabase returned no inserted investigation")
    return WorkflowInsertResult(inserted, True)


def update_investigation(investigation_id: str, fields: dict[str, Any], *, client: Any | None = None) -> dict[str, Any]:
    response = _require_client(client).table("investigations").update(fields).eq("id", investigation_id).execute()
    updated = _first(response)
    if updated is None:
        raise LookupError("Investigation not found")
    return updated


def get_investigations_for_complaint_id(complaint_id: str, *, client: Any | None = None) -> list[dict[str, Any]]:
    complaint_uuid = _complaint_uuid(complaint_id, client=client)
    return fetch_investigations_for_complaint(complaint_uuid, client=client)


def get_resolution_by_id(resolution_id: str, *, client: Any | None = None) -> dict[str, Any] | None:
    response = _require_client(client).table("resolutions").select("*").eq("id", resolution_id).limit(1).execute()
    return _first(response)


def insert_resolution(
    resolution: dict[str, Any],
    *,
    client: Any | None = None,
    idempotency_key: str | None = None,
) -> WorkflowInsertResult:
    resolved_client = _require_client(client)
    row = dict(resolution)
    row["complaint_id"] = _complaint_uuid(str(row.pop("complaint_id")), client=resolved_client)
    row["id"] = _workflow_uuid("resolution", idempotency_key)
    existing = get_resolution_by_id(row["id"], client=resolved_client) if idempotency_key else None
    if existing:
        return WorkflowInsertResult(existing, False)
    response = resolved_client.table("resolutions").upsert(row, on_conflict="id").execute()
    inserted = _first(response)
    if inserted is None:
        raise RuntimeError("Supabase returned no inserted resolution")
    return WorkflowInsertResult(inserted, True)


def get_resolutions_for_complaint_id(complaint_id: str, *, client: Any | None = None) -> list[dict[str, Any]]:
    complaint_uuid = _complaint_uuid(complaint_id, client=client)
    return fetch_resolutions_for_complaint(complaint_uuid, client=client)
