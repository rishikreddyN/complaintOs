"""Complaint ingestion orchestration for Part 3."""

from __future__ import annotations

import logging
from typing import Any, Callable

from app.database.queries import ComplaintInsertResult, insert_complaint
from app.schemas.complaint import ComplaintExtraction, ComplaintRequest
from app.services.groq_service import extract_complaint
from app.services.hindsight_service import retain_complaint_experience


class ComplaintProcessingError(RuntimeError):
    """Raised when extraction or canonical storage fails."""


logger = logging.getLogger(__name__)


def process_complaint(
    request: ComplaintRequest,
    *,
    idempotency_key: str | None = None,
    extractor: Callable[..., ComplaintExtraction] = extract_complaint,
    inserter: Callable[..., ComplaintInsertResult] = insert_complaint,
    retainer: Callable[[dict[str, Any]], dict[str, str]] = retain_complaint_experience,
    database_client: Any | None = None,
) -> dict[str, Any]:
    """Extract, persist, then retain a complaint, preserving partial success."""
    try:
        logger.info("workflow_stage=groq_extraction input_type=%s model=ComplaintExtraction", type(request).__name__)
        extracted = extractor(
            request.description,
            product=request.product,
            payment_method=request.payment_method,
            location=request.location,
        )
    except Exception as exc:
        logger.exception("workflow_stage=groq_extraction validation_model=ComplaintExtraction")
        raise ComplaintProcessingError("Complaint extraction failed") from exc

    row = {
        "category": extracted.category,
        "description": request.description,
        "product": extracted.product or request.product,
        "payment_method": extracted.payment_method or request.payment_method,
        "location": extracted.location or request.location,
        "order_date": request.order_date.isoformat() if request.order_date else None,
        "delay_days": extracted.delay_days,
        "status": "open",
    }
    try:
        logger.info("workflow_stage=supabase_insert input_type=%s model=complaints_row", type(row).__name__)
        result = inserter(row, client=database_client, idempotency_key=idempotency_key)
    except Exception as exc:
        logger.exception("workflow_stage=supabase_insert input_type=%s model=complaints_row", type(row).__name__)
        raise ComplaintProcessingError("Complaint could not be saved in Supabase") from exc

    if not result.created:
        return {
            "complaint_id": result.record["complaint_id"],
            "status": result.record.get("status", "open"),
            "extracted_data": extracted,
            "storage": {"supabase": "already_saved", "hindsight": "not_repeated"},
        }

    memory_payload = {
        **row,
        "complaint_id": result.record["complaint_id"],
        "customer_issue": extracted.customer_issue,
        "support_experience": extracted.support_experience,
    }
    try:
        logger.info("workflow_stage=hindsight_retention input_type=%s model=memory_payload", type(memory_payload).__name__)
        hindsight_result = retainer(memory_payload)
    except Exception:
        logger.exception("workflow_stage=hindsight_retention input_type=%s model=memory_payload", type(memory_payload).__name__)
        hindsight_result = {"status": "failed"}
    return {
        "complaint_id": result.record["complaint_id"],
        "status": result.record.get("status", "open"),
        "extracted_data": extracted,
        "storage": {"supabase": "saved", "hindsight": hindsight_result.get("status", "failed")},
    }
