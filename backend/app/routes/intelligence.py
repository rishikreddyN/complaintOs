"""Hindsight-backed complaint intelligence endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas.intelligence import ComplaintIntelligenceResponse, OrganizationalInsightsResponse, PatternResponse
from app.services.intelligence_service import analyze_complaint, get_insights, get_patterns

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


@router.post("/analyze/{complaint_id}", response_model=ComplaintIntelligenceResponse)
def analyze(complaint_id: str) -> ComplaintIntelligenceResponse:
    try:
        return analyze_complaint(complaint_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Complaint not found") from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Intelligence service is unavailable") from exc


@router.get("/insights", response_model=OrganizationalInsightsResponse)
def insights() -> OrganizationalInsightsResponse:
    return get_insights()


@router.get("/patterns", response_model=PatternResponse)
def patterns() -> PatternResponse:
    return get_patterns()
