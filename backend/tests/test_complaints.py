"""Complaint ingestion tests using mocked Groq, Supabase and Hindsight boundaries."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import ValidationError
import pytest

from app.routes.complaints import create_complaint, list_complaints, retrieve_complaint
from app.main import app
from app.schemas.complaint import ComplaintExtraction, ComplaintRequest
from app.services.complaint_service import ComplaintProcessingError, process_complaint
from app.database.queries import ComplaintInsertResult
from app.database.queries import insert_complaint


EXTRACTION = ComplaintExtraction(
    category="refund_delay",
    symptom="Refund not received",
    payment_method="UPI",
    product="Wireless headphones",
    location="Hyderabad",
    delay_days=10,
    customer_issue="Customer has not received refund",
    support_experience="Asked repeatedly to wait",
    keywords=["UPI", "refund", "delay"],
)


def request() -> ComplaintRequest:
    return ComplaintRequest(
        description="My UPI refund has not arrived even after 10 days.",
        product="Wireless headphones",
        payment_method="UPI",
        location="Hyderabad",
        order_date="2026-12-10",
    )


def test_empty_description_rejected() -> None:
    with pytest.raises(ValidationError):
        ComplaintRequest(description="   ")


def test_json_string_body_reproduces_and_is_rejected_at_fastapi_boundary() -> None:
    """A double-encoded request must fail before Groq or persistence is reached."""
    async def _request() -> tuple[int, dict]:
        messages: list[dict] = []
        body = json.dumps(json.dumps({"description": "Refund is delayed."})).encode()

        async def receive() -> dict:
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: dict) -> None:
            messages.append(message)

        await app(
            {"type": "http", "method": "POST", "path": "/complaints", "query_string": b"",
             "headers": [(b"content-type", b"application/json")], "scheme": "http",
             "server": ("test", 80), "client": ("test", 1234), "root_path": "", "http_version": "1.1"},
            receive,
            send,
        )
        response = next(message for message in messages if message["type"] == "http.response.start")
        response_body = next(message["body"] for message in messages if message["type"] == "http.response.body")
        return response["status"], json.loads(response_body)

    status_code, payload = asyncio.run(asyncio.wait_for(_request(), timeout=5))
    assert status_code == 422
    assert payload["detail"][0]["type"] == "model_attributes_type"
    assert payload["detail"][0]["loc"] == ["body"]


def test_optional_fields_are_allowed() -> None:
    payload = ComplaintRequest(description="The package arrived damaged.")
    assert payload.product is None
    assert payload.payment_method is None
    assert payload.location is None


def test_successful_workflow_and_hindsight_retention() -> None:
    inserted = ComplaintInsertResult({"complaint_id": "C101", "status": "open"}, True)
    retained: list[dict] = []

    result = process_complaint(
        request(),
        idempotency_key="request-101",
        extractor=lambda *args, **kwargs: EXTRACTION,
        inserter=lambda *args, **kwargs: inserted,
        retainer=lambda payload: retained.append(payload) or {"status": "retained"},
    )
    assert result["complaint_id"] == "C101"
    assert result["storage"] == {"supabase": "saved", "hindsight": "retained"}
    assert retained[0]["complaint_id"] == "C101"
    assert retained[0]["customer_issue"] == EXTRACTION.customer_issue


def test_hindsight_failure_preserves_supabase_success() -> None:
    result = process_complaint(
        request(),
        extractor=lambda *args, **kwargs: EXTRACTION,
        inserter=lambda *args, **kwargs: ComplaintInsertResult({"complaint_id": "C102", "status": "open"}, True),
        retainer=lambda payload: {"status": "failed"},
    )
    assert result["storage"] == {"supabase": "saved", "hindsight": "failed"}


def test_groq_failure_does_not_insert() -> None:
    inserted = False

    def fail_insert(*args, **kwargs):
        nonlocal inserted
        inserted = True
        return ComplaintInsertResult({}, True)

    with pytest.raises(ComplaintProcessingError):
        process_complaint(request(), extractor=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError()), inserter=fail_insert)
    assert inserted is False


def test_idempotent_retry_does_not_retain_again() -> None:
    retained = 0

    def retain(_payload):
        nonlocal retained
        retained += 1
        return {"status": "retained"}

    result = process_complaint(
        request(),
        idempotency_key="request-103",
        extractor=lambda *args, **kwargs: EXTRACTION,
        inserter=lambda *args, **kwargs: ComplaintInsertResult({"complaint_id": "C103", "status": "open"}, False),
        retainer=retain,
    )
    assert result["storage"] == {"supabase": "already_saved", "hindsight": "not_repeated"}
    assert retained == 0


class InsertClient:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.counter = 100

    def rpc(self, _name: str):
        client = self

        class Rpc:
            def execute(self):
                client.counter += 1
                return SimpleNamespace(data=f"C{client.counter}")

        return Rpc()

    def table(self, _name: str):
        client = self

        class Table:
            def insert(self, row):
                client.rows.append(dict(row))
                return self

            def execute(self):
                return SimpleNamespace(data=[client.rows[-1]], error=None)

        return Table()


def test_database_insert_uses_allocator_for_unique_human_ids() -> None:
    client = InsertClient()
    first = insert_complaint({"category": "refund_delay", "description": "A", "status": "open"}, client=client)
    second = insert_complaint({"category": "delivery_delay", "description": "B", "status": "open"}, client=client)
    assert first.record["complaint_id"] == "C101"
    assert second.record["complaint_id"] == "C102"


def test_route_success_and_retrieval_boundaries(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.routes.complaints.process_complaint",
        lambda payload, idempotency_key=None: {"complaint_id": "C104", "status": "open", "extracted_data": EXTRACTION, "storage": {"supabase": "saved", "hindsight": "retained"}},
    )
    response = create_complaint(request(), "key-104")
    assert response["complaint_id"] == "C104"

    monkeypatch.setattr("app.routes.complaints.get_complaints", lambda **kwargs: [{"complaint_id": "C104"}])
    assert list_complaints(category="refund_delay", status=None, payment_method=None, limit=10, offset=0)["items"]

    monkeypatch.setattr("app.routes.complaints.get_complaint_by_id", lambda complaint_id: None)
    with pytest.raises(HTTPException) as error:
        retrieve_complaint("C999")
    assert error.value.status_code == 404
