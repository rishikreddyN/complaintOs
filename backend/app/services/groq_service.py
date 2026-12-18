"""Groq SDK integration used by the foundation health check."""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from typing import Any

from groq import Groq
from pydantic import ValidationError

from app.config import settings
from app.schemas.complaint import ComplaintExtraction

logger = logging.getLogger(__name__)
_client: Groq | None = None


class GroqExtractionError(RuntimeError):
    """Raised when Groq cannot return validated complaint extraction data."""


def _parse_extraction_content(content: Any) -> dict[str, Any]:
    """Normalize Groq content into a mapping before Pydantic validation.

    Groq normally returns an object-shaped JSON string. Some compatible
    response paths return a JSON string containing another JSON string, so a
    second decode is supported deliberately. Other response types are rejected
    rather than passed into ``model_validate`` and producing an opaque error.
    """
    if isinstance(content, Mapping):
        return dict(content)
    if not isinstance(content, str):
        raise GroqExtractionError("Groq returned an unexpected extraction response type")

    decoded: Any = content.strip()
    if not decoded:
        raise GroqExtractionError("Groq returned an empty extraction response")
    for _ in range(2):
        if not isinstance(decoded, str):
            break
        try:
            decoded = json.loads(decoded)
        except json.JSONDecodeError as exc:
            raise GroqExtractionError("Groq returned invalid extraction JSON") from exc
    if not isinstance(decoded, Mapping):
        raise GroqExtractionError("Groq extraction JSON must be an object")
    return dict(decoded)


def get_groq_client() -> Groq | None:
    """Return a reusable Groq client when an API key is configured."""
    global _client
    if _client is not None:
        return _client
    if not settings.groq_api_key:
        return None
    try:
        _client = Groq(api_key=settings.groq_api_key, timeout=5.0, max_retries=0)
        return _client
    except Exception as exc:
        logger.warning("Groq client initialization failed: %s", type(exc).__name__)
        return None


def test_groq_connection() -> dict[str, Any]:
    """List models and issue a minimal request, returning only safe status data."""
    client = get_groq_client()
    if client is None:
        return {"status": "not_configured"}
    try:
        models = client.models.list()
        available = {model.id for model in models.data}
        model = settings.groq_model if settings.groq_model in available else next(
            (candidate for candidate in ("openai/gpt-oss-20b", "openai/gpt-oss-120b", "llama-3.1-8b-instant") if candidate in available),
            None,
        )
        if model is None:
            return {"status": "error"}
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Reply with OK."}],
            max_tokens=2,
        )
        return {"status": "connected", "model": model}
    except Exception as exc:
        logger.warning("Groq connectivity check failed: %s", type(exc).__name__)
        return {"status": "error"}


def _select_model(client: Groq) -> str:
    available = {model.id for model in client.models.list().data}
    selected = settings.groq_model if settings.groq_model in available else next(
        (candidate for candidate in ("openai/gpt-oss-20b", "openai/gpt-oss-120b") if candidate in available),
        None,
    )
    if selected is None:
        raise GroqExtractionError("No supported Groq extraction model is available")
    return selected


def extract_complaint(
    description: str,
    *,
    product: str | None = None,
    payment_method: str | None = None,
    location: str | None = None,
) -> ComplaintExtraction:
    """Extract complaint fields with Groq and validate the response with Pydantic."""
    client = get_groq_client()
    if client is None:
        raise GroqExtractionError("Groq is not configured")
    try:
        response = client.chat.completions.create(
            model=_select_model(client),
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract structured information from a customer complaint. "
                        "Use null when information is not explicitly present; do not infer missing facts. "
                        "The category must be one of refund_delay, delivery_delay, wrong_product, "
                        "product_quality, or order_cancellation. Return only JSON matching the schema."
                    ),
                },
                {"role": "user", "content": json.dumps({"description": description, "product": product, "payment_method": payment_method, "location": location})},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "complaint_extraction", "strict": False, "schema": ComplaintExtraction.model_json_schema()},
            },
            reasoning_effort="low",
            temperature=0,
            max_completion_tokens=1200,
        )
        content = response.choices[0].message.content
        payload = _parse_extraction_content(content)
        return ComplaintExtraction.model_validate(payload)
    except GroqExtractionError:
        raise
    except ValidationError as exc:
        logger.warning("Groq returned invalid complaint extraction fields: %s", type(exc).__name__)
        raise GroqExtractionError("Groq returned invalid complaint extraction fields") from exc
    except Exception as exc:
        logger.warning("Groq complaint extraction failed: %s", type(exc).__name__)
        raise GroqExtractionError("Groq complaint extraction failed") from exc
