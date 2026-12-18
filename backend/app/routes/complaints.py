"""Complaint ingestion and retrieval endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Header, HTTPException, Query, status

from app.database.queries import get_complaint_by_id, get_complaints
from app.schemas.complaint import ComplaintCategory, ComplaintRequest, ComplaintResponse, ComplaintStatus, PaymentMethod
from app.services.complaint_service import ComplaintProcessingError, process_complaint

router = APIRouter(prefix="/complaints", tags=["complaints"])
logger = logging.getLogger(__name__)


@router.post("", response_model=ComplaintResponse, status_code=status.HTTP_201_CREATED)
def create_complaint(payload: ComplaintRequest, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")) -> dict:
    try:
        return process_complaint(payload, idempotency_key=idempotency_key)
    except ComplaintProcessingError as exc:
        logger.exception("workflow_stage=complaint_processing path=/complaints")
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("")
def list_complaints(
    category: ComplaintCategory | None = Query(default=None),
    status: ComplaintStatus | None = Query(default=None),
    payment_method: PaymentMethod | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict:
    try:
        items = get_complaints(category=category, status=status, payment_method=payment_method, limit=limit, offset=offset)
        return {"items": items, "limit": limit, "offset": offset}
    except Exception as exc:
        logger.exception("workflow_stage=supabase_list_complaints input_type=none")
        raise HTTPException(status_code=503, detail="Complaint storage is unavailable") from exc


@router.get("/{complaint_id}")
def retrieve_complaint(complaint_id: str) -> dict:
    try:
        complaint = get_complaint_by_id(complaint_id)
    except Exception as exc:
        logger.exception("workflow_stage=supabase_get_complaint input_type=%s", type(complaint_id).__name__)
        raise HTTPException(status_code=503, detail="Complaint storage is unavailable") from exc
    if complaint is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return complaint
