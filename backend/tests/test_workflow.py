"""Mocked investigation and resolution workflow tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.database.queries import WorkflowInsertResult
from app.schemas.workflow import InvestigationCreate, InvestigationUpdate, ResolutionCreate
from app.services import workflow_service
from app.services.workflow_service import WorkflowError, create_investigation, create_resolution, update_investigation_record


def investigation_payload(status: str = "investigating") -> InvestigationCreate:
    return InvestigationCreate(
        complaint_id="C101",
        suspected_cause="Payment gateway delay",
        supporting_evidence=["Gateway status log", "Customer payment reference"],
        investigation_status=status,
        notes="Review in progress.",
    )


def test_confirmed_investigation_requires_verified_cause_and_evidence() -> None:
    with pytest.raises(ValidationError):
        InvestigationCreate(complaint_id="C101", suspected_cause="Unknown", investigation_status="confirmed")
    with pytest.raises(ValidationError):
        InvestigationCreate(
            complaint_id="C101", suspected_cause="Unknown", confirmed_cause="Gateway issue", investigation_status="investigating"
        )


def test_investigation_saved_before_hindsight_retention(monkeypatch) -> None:
    captured: list[dict] = []
    monkeypatch.setattr(workflow_service, "insert_investigation", lambda *args, **kwargs: WorkflowInsertResult({"id": "inv-1", "complaint_id": "uuid-1", "investigation_status": "investigating", "evidence_count": 2, "suspected_cause": "Payment gateway delay", "confirmed_cause": None, "notes": "Supporting evidence"}, True))
    monkeypatch.setattr(workflow_service, "retain_investigation_experience", lambda payload: captured.append(payload) or {"status": "retained"})
    result = create_investigation(investigation_payload())
    assert result["storage"] == {"supabase": "saved", "hindsight": "retained"}
    assert captured[0]["supporting_evidence"] == ["Gateway status log", "Customer payment reference"]


def test_investigation_hindsight_failure_keeps_supabase_record(monkeypatch) -> None:
    monkeypatch.setattr(workflow_service, "insert_investigation", lambda *args, **kwargs: WorkflowInsertResult({"id": "inv-2", "complaint_id": "uuid-1", "investigation_status": "investigating", "evidence_count": 2, "suspected_cause": "Payment gateway delay", "confirmed_cause": None, "notes": ""}, True))
    monkeypatch.setattr(workflow_service, "retain_investigation_experience", lambda payload: {"status": "failed"})
    result = create_investigation(investigation_payload())
    assert result["storage"] == {"supabase": "saved", "hindsight": "failed"}


def test_investigation_update_does_not_auto_confirm(monkeypatch) -> None:
    existing = {"id": "inv-3", "complaint_id": "uuid-1", "investigation_status": "investigating", "confirmed_cause": None, "evidence_count": 1, "notes": ""}
    monkeypatch.setattr(workflow_service, "get_investigation_by_id", lambda *_args, **_kwargs: existing)
    with pytest.raises(WorkflowError):
        update_investigation_record("inv-3", InvestigationUpdate(confirmed_cause="Gateway issue"))


def test_investigation_update_retains_new_state(monkeypatch) -> None:
    existing = {"id": "inv-4", "complaint_id": "uuid-1", "investigation_status": "investigating", "confirmed_cause": None, "evidence_count": 1, "notes": ""}
    updated = {**existing, "investigation_status": "confirmed", "confirmed_cause": "Gateway issue", "evidence_count": 2, "notes": "Supporting evidence"}
    monkeypatch.setattr(workflow_service, "get_investigation_by_id", lambda *_args, **_kwargs: existing)
    monkeypatch.setattr(workflow_service, "update_investigation", lambda *args, **kwargs: updated)
    monkeypatch.setattr(workflow_service, "get_complaint_by_uuid", lambda *_args, **_kwargs: {"complaint_id": "C101"})
    monkeypatch.setattr(workflow_service, "retain_investigation_experience", lambda payload: {"status": "retained"})
    result = update_investigation_record("inv-4", InvestigationUpdate(investigation_status="confirmed", confirmed_cause="Gateway issue", supporting_evidence=["Verified log"]))
    assert result["investigation"]["investigation_status"] == "confirmed"
    assert result["storage"]["hindsight"] == "retained"


@pytest.mark.parametrize("outcome", ["successful", "failed", "temporary", "pending"])
def test_resolution_outcomes_and_recurrence_are_retained(monkeypatch, outcome: str) -> None:
    captured: list[dict] = []
    monkeypatch.setattr(workflow_service, "insert_resolution", lambda *args, **kwargs: WorkflowInsertResult({"id": f"res-{outcome}", "complaint_id": "uuid-1", "action_taken": "Gateway escalation", "outcome": outcome, "outcome_verified": outcome == "successful", "recurrence_observed": outcome == "temporary", "notes": ""}, True))
    monkeypatch.setattr(workflow_service, "retain_resolution_experience", lambda payload: captured.append(payload) or {"status": "retained"})
    payload = ResolutionCreate(
        complaint_id="C101", action_taken="Gateway escalation", outcome=outcome,
        outcome_verified=outcome == "successful", recurrence_observed=outcome == "temporary",
        resolution_date=datetime.now(timezone.utc),
    )
    result = create_resolution(payload)
    assert result["resolution"]["outcome"] == outcome
    assert result["storage"]["hindsight"] == "retained"
    assert captured[0]["outcome"] == outcome


def test_resolution_retry_does_not_retain_duplicate(monkeypatch) -> None:
    retained = 0

    def retain(_payload):
        nonlocal retained
        retained += 1
        return {"status": "retained"}

    monkeypatch.setattr(workflow_service, "insert_resolution", lambda *args, **kwargs: WorkflowInsertResult({"id": "res-existing", "complaint_id": "uuid-1", "action_taken": "Retry", "outcome": "temporary", "outcome_verified": False, "recurrence_observed": True, "notes": ""}, False))
    monkeypatch.setattr(workflow_service, "retain_resolution_experience", retain)
    result = create_resolution(ResolutionCreate(complaint_id="C101", action_taken="Retry", outcome="temporary"), idempotency_key="same-request")
    assert result["storage"] == {"supabase": "already_saved", "hindsight": "not_repeated"}
    assert retained == 0
