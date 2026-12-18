"""Investigation and resolution persistence plus Hindsight learning."""

from __future__ import annotations

from typing import Any

from app.database.queries import (
    get_complaint_by_uuid,
    get_investigation_by_id,
    get_resolutions_for_complaint_id,
    insert_investigation,
    insert_resolution,
    update_investigation,
    get_investigations_for_complaint_id,
)
from app.schemas.workflow import InvestigationCreate, InvestigationUpdate, ResolutionCreate
from app.services.hindsight_service import retain_investigation_experience, retain_resolution_experience


class WorkflowError(RuntimeError):
    """Raised when workflow validation or canonical persistence fails."""


def _notes_with_evidence(notes: str, evidence: list[str]) -> str:
    if not evidence:
        return notes
    evidence_block = "\n".join(f"- {item}" for item in evidence)
    return f"Supporting evidence:\n{evidence_block}\n\n{notes}".strip()


def _investigation_for_memory(record: dict[str, Any], complaint_id: str, evidence: list[str] | None = None) -> dict[str, Any]:
    return {
        **record,
        "id": record["id"],
        "complaint_id": complaint_id,
        "supporting_evidence": evidence or [],
    }


def create_investigation(
    payload: InvestigationCreate,
    *,
    idempotency_key: str | None = None,
    database_client: Any | None = None,
) -> dict[str, Any]:
    row = {
        "complaint_id": payload.complaint_id,
        "suspected_cause": payload.suspected_cause,
        "confirmed_cause": payload.confirmed_cause,
        "evidence_count": len(payload.supporting_evidence),
        "confidence": payload.confidence,
        "investigation_status": payload.investigation_status,
        "notes": _notes_with_evidence(payload.notes, payload.supporting_evidence),
    }
    try:
        result = insert_investigation(row, client=database_client, idempotency_key=idempotency_key)
    except LookupError as exc:
        raise WorkflowError("Complaint not found") from exc
    except Exception as exc:
        raise WorkflowError("Investigation could not be saved") from exc
    memory = _investigation_for_memory(result.record, payload.complaint_id, payload.supporting_evidence)
    storage = {"supabase": "already_saved" if not result.created else "saved", "hindsight": "not_repeated"}
    if result.created:
        try:
            storage["hindsight"] = retain_investigation_experience(memory).get("status", "failed")
        except Exception:
            storage["hindsight"] = "failed"
    return {"investigation": {**result.record, "supporting_evidence": payload.supporting_evidence}, "storage": storage}


def update_investigation_record(
    investigation_id: str,
    payload: InvestigationUpdate,
    *,
    database_client: Any | None = None,
) -> dict[str, Any]:
    existing = get_investigation_by_id(investigation_id, client=database_client)
    if existing is None:
        raise WorkflowError("Investigation not found")
    fields = payload.model_dump(exclude_unset=True)
    evidence = fields.pop("supporting_evidence", None)
    if evidence is not None:
        fields["evidence_count"] = len(evidence)
        fields["notes"] = _notes_with_evidence(fields.get("notes", existing.get("notes", "")), evidence)
    final_status = fields.get("investigation_status", existing.get("investigation_status"))
    final_cause = fields.get("confirmed_cause", existing.get("confirmed_cause"))
    final_evidence_count = fields.get("evidence_count", existing.get("evidence_count", 0))
    if final_status == "confirmed" and (not final_cause or final_evidence_count < 1):
        raise WorkflowError("Confirmed investigations require a confirmed cause and supporting evidence")
    if "confirmed_cause" in fields and fields["confirmed_cause"] is not None and final_status != "confirmed":
        raise WorkflowError("A confirmed cause requires investigation_status=confirmed")
    try:
        record = update_investigation(investigation_id, fields, client=database_client)
    except Exception as exc:
        raise WorkflowError("Investigation could not be updated") from exc
    complaint = get_complaint_by_uuid(str(record["complaint_id"]), client=database_client)
    complaint_id = complaint["complaint_id"] if complaint else str(record["complaint_id"])
    memory = _investigation_for_memory(record, complaint_id, evidence or [])
    try:
        hindsight_status = retain_investigation_experience(memory).get("status", "failed")
    except Exception:
        hindsight_status = "failed"
    return {"investigation": {**record, "supporting_evidence": evidence or []}, "storage": {"supabase": "saved", "hindsight": hindsight_status}}


def create_resolution(
    payload: ResolutionCreate,
    *,
    idempotency_key: str | None = None,
    database_client: Any | None = None,
) -> dict[str, Any]:
    row = {
        "complaint_id": payload.complaint_id,
        "action_taken": payload.action_taken,
        "outcome": payload.outcome,
        "outcome_verified": payload.outcome_verified,
        "resolution_date": payload.resolution_date.isoformat() if payload.resolution_date else None,
        "recurrence_observed": payload.recurrence_observed,
        "notes": payload.notes,
    }
    try:
        result = insert_resolution(row, client=database_client, idempotency_key=idempotency_key)
    except LookupError as exc:
        raise WorkflowError("Complaint not found") from exc
    except Exception as exc:
        raise WorkflowError("Resolution could not be saved") from exc
    memory = {**result.record, "complaint_id": payload.complaint_id}
    storage = {"supabase": "already_saved" if not result.created else "saved", "hindsight": "not_repeated"}
    if result.created:
        try:
            storage["hindsight"] = retain_resolution_experience(memory).get("status", "failed")
        except Exception:
            storage["hindsight"] = "failed"
    return {"resolution": result.record, "storage": storage}


def list_investigations(complaint_id: str, *, database_client: Any | None = None) -> list[dict[str, Any]]:
    try:
        return get_investigations_for_complaint_id(complaint_id, client=database_client)
    except LookupError as exc:
        raise WorkflowError("Complaint not found") from exc


def list_resolutions(complaint_id: str, *, database_client: Any | None = None) -> list[dict[str, Any]]:
    try:
        return get_resolutions_for_complaint_id(complaint_id, client=database_client)
    except LookupError as exc:
        raise WorkflowError("Complaint not found") from exc
