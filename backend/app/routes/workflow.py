"""Investigation and resolution workflow endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException, status

from app.schemas.workflow import InvestigationCreate, InvestigationUpdate, ResolutionCreate
from app.services.workflow_service import (
    WorkflowError,
    create_investigation,
    create_resolution,
    list_investigations,
    list_resolutions,
    update_investigation_record,
)

router = APIRouter(tags=["workflow"])


@router.post("/investigations", status_code=status.HTTP_201_CREATED)
def create_investigation_endpoint(
    payload: InvestigationCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    try:
        return create_investigation(payload, idempotency_key=idempotency_key)
    except WorkflowError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 503, detail=str(exc)) from exc


@router.patch("/investigations/{investigation_id}")
def update_investigation_endpoint(investigation_id: str, payload: InvestigationUpdate) -> dict:
    try:
        return update_investigation_record(investigation_id, payload)
    except WorkflowError as exc:
        code = 404 if "not found" in str(exc).lower() else 422 if "require" in str(exc).lower() or "requires" in str(exc).lower() else 503
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@router.post("/resolutions", status_code=status.HTTP_201_CREATED)
def create_resolution_endpoint(
    payload: ResolutionCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    try:
        return create_resolution(payload, idempotency_key=idempotency_key)
    except WorkflowError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 503, detail=str(exc)) from exc


@router.get("/complaints/{complaint_id}/investigations")
def get_investigations_endpoint(complaint_id: str) -> dict:
    try:
        return {"items": list_investigations(complaint_id)}
    except WorkflowError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 503, detail=str(exc)) from exc


@router.get("/complaints/{complaint_id}/resolutions")
def get_resolutions_endpoint(complaint_id: str) -> dict:
    try:
        return {"items": list_resolutions(complaint_id)}
    except WorkflowError as exc:
        raise HTTPException(status_code=404 if "not found" in str(exc).lower() else 503, detail=str(exc)) from exc
