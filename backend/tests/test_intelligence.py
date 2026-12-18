"""Mocked Part 4 intelligence tests; no Hindsight or Supabase credentials are used."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.services import intelligence_service
from app.services.intelligence_service import analyze_complaint, get_insights, get_patterns


CURRENT = {
    "id": "uuid-current",
    "complaint_id": "C101",
    "category": "refund_delay",
    "description": "UPI refund is delayed",
    "product": "Wireless headphones",
    "payment_method": "UPI",
    "location": "Hyderabad",
}


def historical_context(complaint_id: str, category: str = "refund_delay", outcome: str = "successful") -> dict:
    return {
        "complaint": {
            "id": f"uuid-{complaint_id}", "complaint_id": complaint_id, "category": category,
            "product": "Wireless headphones", "payment_method": "UPI", "location": "Hyderabad",
        },
        "investigations": [{
            "suspected_cause": "Gateway delay", "confirmed_cause": "Gateway processing issue" if complaint_id == "C001" else None,
        }],
        "resolutions": [{"outcome": outcome, "action_taken": "Escalate to payment gateway"}],
    }


def test_recall_patterns_evidence_and_recommendation(monkeypatch) -> None:
    memories = [
        SimpleNamespace(id="m1", text="Complaint C001 was submitted. Category: refund_delay. Payment method: UPI.", type="experience"),
        SimpleNamespace(id="m2", text="Complaint C002 was submitted. Category: refund_delay. Payment method: UPI.", type="experience"),
    ]
    monkeypatch.setattr(intelligence_service, "get_complaint_by_id", lambda complaint_id, client=None: CURRENT if complaint_id == "C101" else {"id": f"uuid-{complaint_id}", "complaint_id": complaint_id, "category": "refund_delay", "product": "Wireless headphones", "payment_method": "UPI", "location": "Hyderabad"})
    monkeypatch.setattr(intelligence_service, "fetch_investigations_for_complaint", lambda complaint_uuid, client=None: historical_context(complaint_uuid.replace("uuid-", ""))["investigations"])
    monkeypatch.setattr(intelligence_service, "fetch_resolutions_for_complaint", lambda complaint_uuid, client=None: historical_context(complaint_uuid.replace("uuid-", ""))["resolutions"])
    monkeypatch.setattr(intelligence_service, "recall_complaint_experiences", lambda query: {"status": "recalled", "results": memories})
    monkeypatch.setattr(intelligence_service, "reflect_organizational_insight", lambda query: {"status": "reflected", "text": "Two prior UPI refund complaints used gateway escalation."})
    intelligence_service._reflection_cache.clear()

    result = analyze_complaint("C101", database_client=object())
    assert result.status == "analyzed"
    assert {"C001", "C002"}.issubset(set(result.evidence[0].complaint_ids + result.evidence[1].complaint_ids))
    assert any(pattern.dimension == "category" and pattern.label == "refund_delay" for pattern in result.patterns)
    assert result.recommendations[0].supporting_complaint_ids == ["C001", "C002"]
    assert result.recommendations[0].cause_verification == "verified"


def test_empty_recall_is_explicitly_insufficient(monkeypatch) -> None:
    monkeypatch.setattr(intelligence_service, "get_complaint_by_id", lambda complaint_id, client=None: CURRENT)
    monkeypatch.setattr(intelligence_service, "recall_complaint_experiences", lambda query: {"status": "recalled", "results": []})
    result = analyze_complaint("C101", database_client=object())
    assert result.status == "insufficient_evidence"
    assert result.evidence == []
    assert result.recommendations[0].supporting_complaint_ids == []
    assert result.recommendations[0].cause_verification == "insufficient_evidence"


def test_recall_failure_does_not_fabricate_evidence(monkeypatch) -> None:
    monkeypatch.setattr(intelligence_service, "get_complaint_by_id", lambda complaint_id, client=None: CURRENT)
    monkeypatch.setattr(intelligence_service, "recall_complaint_experiences", lambda query: {"status": "error", "results": []})
    result = analyze_complaint("C101", database_client=object())
    assert result.status == "unavailable"
    assert result.evidence == []
    assert all(not recommendation.supporting_complaint_ids for recommendation in result.recommendations)


def test_unknown_complaint_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(intelligence_service, "get_complaint_by_id", lambda complaint_id, client=None: None)
    with pytest.raises(LookupError):
        analyze_complaint("C999", database_client=object())


def test_insights_and_patterns_use_mocked_hindsight(monkeypatch) -> None:
    memory = SimpleNamespace(id="m3", text="Complaint C001 recurring refund_delay pattern", type="experience")
    monkeypatch.setattr(intelligence_service, "recall_complaint_experiences", lambda query: {"status": "recalled", "results": [memory]})
    monkeypatch.setattr(intelligence_service, "reflect_organizational_insight", lambda query: {"status": "reflected", "text": "Refund delays recur."})
    monkeypatch.setattr(intelligence_service, "get_complaint_by_id", lambda complaint_id, client=None: historical_context("C001")["complaint"])
    monkeypatch.setattr(intelligence_service, "fetch_investigations_for_complaint", lambda complaint_uuid, client=None: [])
    monkeypatch.setattr(intelligence_service, "fetch_resolutions_for_complaint", lambda complaint_uuid, client=None: [])
    intelligence_service._reflection_cache.clear()
    assert get_insights().status == "available"
    assert get_insights().insights
    assert get_patterns().status == "available"


def test_recommendation_considers_failed_temporary_and_recurrence() -> None:
    contexts = [
        {
            "complaint": {"complaint_id": "C001"},
            "investigations": [{"confirmed_cause": None}],
            "resolutions": [{"action_taken": "Gateway escalation", "outcome": "successful", "outcome_verified": True, "recurrence_observed": False}],
        },
        {
            "complaint": {"complaint_id": "C002"},
            "investigations": [{"confirmed_cause": None}],
            "resolutions": [{"action_taken": "Gateway escalation", "outcome": "temporary", "outcome_verified": False, "recurrence_observed": True}],
        },
        {
            "complaint": {"complaint_id": "C003"},
            "investigations": [{"confirmed_cause": None}],
            "resolutions": [{"action_taken": "Gateway escalation", "outcome": "failed", "outcome_verified": True, "recurrence_observed": True}],
        },
    ]
    recommendation = intelligence_service._recommendations([], contexts)[0]
    assert recommendation.supporting_complaint_ids == ["C001", "C002", "C003"]
    assert any("temporary" in outcome for outcome in recommendation.historical_outcomes)
    assert any("failed" in outcome for outcome in recommendation.historical_outcomes)
    assert recommendation.confidence == "medium"
