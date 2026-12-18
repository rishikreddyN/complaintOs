"""Schemas for complaint ingestion and Groq extraction."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ComplaintCategory = Literal[
    "refund_delay", "delivery_delay", "wrong_product", "product_quality", "order_cancellation"
]
PaymentMethod = Literal["UPI", "Credit Card", "Debit Card", "COD", "Net Banking", "Wallet", "Other"]
ComplaintStatus = Literal["open", "investigating", "resolved", "closed"]


class ComplaintRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=10_000)
    product: str | None = Field(default=None, max_length=300)
    payment_method: PaymentMethod | None = None
    location: str | None = Field(default=None, max_length=200)
    order_date: date | None = None

    @field_validator("description", "product", "location")
    @classmethod
    def reject_blank_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("must not be blank")
        return value.strip() if value is not None else None


class ComplaintExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: ComplaintCategory
    symptom: str | None = Field(default=None, max_length=500)
    payment_method: PaymentMethod | None = None
    product: str | None = Field(default=None, max_length=300)
    location: str | None = Field(default=None, max_length=200)
    delay_days: int | None = Field(default=None, ge=0, le=3650)
    customer_issue: str | None = Field(default=None, max_length=2_000)
    support_experience: str | None = Field(default=None, max_length=2_000)
    keywords: list[str] = Field(default_factory=list, max_length=20)


class ComplaintResponse(BaseModel):
    complaint_id: str
    status: ComplaintStatus
    extracted_data: ComplaintExtraction
    storage: dict[str, str]
