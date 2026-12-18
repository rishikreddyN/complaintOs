"""Mocked Groq extraction tests; no API credentials are used."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.schemas.complaint import ComplaintExtraction
from app.services import groq_service
from app.services.groq_service import GroqExtractionError, extract_complaint


class FakeGroq:
    class Models:
        def list(self):
            return SimpleNamespace(data=[SimpleNamespace(id="openai/gpt-oss-20b")])

    def __init__(self, content: str) -> None:
        self.models = self.Models()
        self.content = content
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **_kwargs):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


def test_valid_structured_extraction(monkeypatch) -> None:
    monkeypatch.setattr(
        groq_service,
        "_client",
        FakeGroq('{"category":"refund_delay","symptom":"Refund not received","payment_method":"UPI","product":null,"location":null,"delay_days":10,"customer_issue":"Customer has not received refund","support_experience":null,"keywords":["UPI","refund","delay"]}'),
    )
    result = extract_complaint("My UPI refund has not arrived even after 10 days.")
    assert isinstance(result, ComplaintExtraction)
    assert result.category == "refund_delay"
    assert result.delay_days == 10
    assert result.product is None
    assert result.location is None


def test_malformed_extraction_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(groq_service, "_client", FakeGroq('{"category":"unsupported"}'))
    with pytest.raises(GroqExtractionError):
        extract_complaint("The order is a problem.")


def test_empty_groq_response_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(groq_service, "_client", FakeGroq(""))
    with pytest.raises(GroqExtractionError):
        extract_complaint("The refund is missing.")


def test_double_encoded_json_is_decoded_before_model_validation(monkeypatch) -> None:
    payload = '{"category":"refund_delay","symptom":"Refund not received","delay_days":10,"keywords":["UPI","refund"]}'
    monkeypatch.setattr(groq_service, "_client", FakeGroq(json.dumps(payload)))

    result = extract_complaint("My UPI refund is delayed by 10 days.")

    assert result.category == "refund_delay"
    assert result.delay_days == 10


def test_unexpected_groq_response_type_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(groq_service, "_client", FakeGroq(["not", "an", "object"]))

    with pytest.raises(GroqExtractionError, match="unexpected extraction response type"):
        extract_complaint("The refund is missing.")
