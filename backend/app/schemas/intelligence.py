"""Response schemas for Hindsight-backed ComplaintOS intelligence."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class EvidenceReference(BaseModel):
    memory_id: str | None = None
    complaint_ids: list[str] = Field(default_factory=list)
    text: str
    memory_type: str | None = None


class HistoricalPattern(BaseModel):
    dimension: Literal["category", "symptom", "product", "payment_method", "location", "cause", "outcome"]
    label: str
    count: int = Field(ge=1)
    complaint_ids: list[str] = Field(default_factory=list)
    evidence_memory_ids: list[str | None] = Field(default_factory=list)
    observation: str
    verification: Literal["verified", "suspected", "unverified"]


class IntelligenceRecommendation(BaseModel):
    action: str
    reason: str
    supporting_complaint_ids: list[str] = Field(default_factory=list)
    historical_outcomes: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"]
    cause_verification: Literal["verified", "suspected", "unverified", "insufficient_evidence"]


class ComplaintIntelligenceResponse(BaseModel):
    complaint_id: str
    status: Literal["analyzed", "insufficient_evidence", "unavailable"]
    recall_status: Literal["recalled", "empty", "not_configured", "error"]
    evidence: list[EvidenceReference]
    patterns: list[HistoricalPattern]
    recommendations: list[IntelligenceRecommendation]
    reflection: str | None = None
    reflection_status: Literal["not_requested", "reflected", "not_configured", "error"]


class OrganizationalInsightsResponse(BaseModel):
    status: Literal["available", "empty", "not_configured", "error"]
    insights: list[dict]


class PatternResponse(BaseModel):
    status: Literal["available", "empty", "not_configured", "error"]
    patterns: list[HistoricalPattern]
    evidence: list[EvidenceReference]
