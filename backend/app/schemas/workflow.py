"""Validation schemas for investigation and resolution workflows."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

InvestigationStatus = Literal["pending", "investigating", "confirmed", "inconclusive", "rejected"]
ResolutionOutcome = Literal["successful", "failed", "temporary", "pending"]


class InvestigationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    complaint_id: str = Field(min_length=1, max_length=32)
    suspected_cause: str = Field(min_length=1, max_length=2_000)
    confirmed_cause: str | None = Field(default=None, max_length=2_000)
    supporting_evidence: list[str] = Field(default_factory=list, max_length=50)
    confidence: float | None = Field(default=None, ge=0, le=1)
    investigation_status: InvestigationStatus = "pending"
    notes: str = Field(default="", max_length=5_000)

    @field_validator("complaint_id", "suspected_cause", "confirmed_cause", "notes")
    @classmethod
    def reject_blank_strings(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must not be blank")
        return value.strip() if value is not None else None

    @field_validator("supporting_evidence")
    @classmethod
    def clean_evidence(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if len(cleaned) != len(values):
            raise ValueError("supporting_evidence entries must not be blank")
        return cleaned

    @model_validator(mode="after")
    def validate_confirmation(self) -> "InvestigationCreate":
        if self.investigation_status == "confirmed":
            if not self.confirmed_cause:
                raise ValueError("confirmed investigations require confirmed_cause")
            if not self.supporting_evidence:
                raise ValueError("confirmed investigations require supporting_evidence")
        elif self.confirmed_cause is not None:
            raise ValueError("confirmed_cause is only allowed when status is confirmed")
        return self


class InvestigationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    suspected_cause: str | None = Field(default=None, min_length=1, max_length=2_000)
    confirmed_cause: str | None = Field(default=None, max_length=2_000)
    supporting_evidence: list[str] | None = Field(default=None, max_length=50)
    confidence: float | None = Field(default=None, ge=0, le=1)
    investigation_status: InvestigationStatus | None = None
    notes: str | None = Field(default=None, max_length=5_000)

    @field_validator("suspected_cause", "confirmed_cause", "notes")
    @classmethod
    def reject_blank_strings(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must not be blank")
        return value.strip() if value is not None else None

    @field_validator("supporting_evidence")
    @classmethod
    def clean_evidence(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = [value.strip() for value in values if value.strip()]
        if len(cleaned) != len(values):
            raise ValueError("supporting_evidence entries must not be blank")
        return cleaned


class ResolutionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    complaint_id: str = Field(min_length=1, max_length=32)
    action_taken: str = Field(min_length=1, max_length=2_000)
    outcome: ResolutionOutcome
    outcome_verified: bool = False
    resolution_date: datetime | None = None
    recurrence_observed: bool | None = None
    notes: str = Field(default="", max_length=5_000)

    @field_validator("complaint_id", "action_taken", "notes")
    @classmethod
    def reject_blank_strings(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()
