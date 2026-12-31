"""Pydantic v2 validation schemas for NEXCHAIN AI REST API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ShippingModeLiteral = Literal["Standard Class", "Second Class", "First Class", "Same Day"]
SegmentLiteral = Literal["Consumer", "Corporate", "Home Office"]
PaymentLiteral = Literal["DEBIT", "TRANSFER", "CASH", "PAYMENT"]


class PredictionRequest(BaseModel):
    shipping_mode: ShippingModeLiteral = Field(
        ..., description="Shipping service tier selected at order placement."
    )
    market: str = Field(..., min_length=2, max_length=64)
    order_region: str = Field(..., min_length=2, max_length=64)
    customer_segment: SegmentLiteral = Field(...)
    payment_type: PaymentLiteral = Field(...)
    department_name: str = Field(..., min_length=2, max_length=80)
    category_name: str = Field(..., min_length=2, max_length=80)
    customer_country: str = Field(default="United States", min_length=2, max_length=64)
    customer_state_clean: str = Field(default="CA", min_length=1, max_length=32)
    unit_price: float = Field(..., gt=0, le=50000)
    quantity: int = Field(..., ge=1, le=100)
    discount_rate: float = Field(default=0.0, ge=0.0, le=0.75)
    order_date: str = Field(
        default="2017-10-15 14:00:00",
        description="ISO order placement timestamp (used for calendar features only).",
    )


class FactorContribution(BaseModel):
    feature: str
    value: Any
    shap_contribution: float
    effect: str


class PredictionResponse(BaseModel):
    late_delivery_probability: float
    late_delivery_probability_pct: float
    risk_classification: str
    risk_tier: str
    model_used: str
    decision_threshold: float
    major_contributing_factors: list[FactorContribution]
    suggested_actions: list[str]
    disclaimer: str


class CopilotRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


class CopilotResponse(BaseModel):
    question: str
    answer: str
    source: str
    views_queried: list[str] = Field(default_factory=list)
    data_backed: bool
    metrics_used: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)


class ModeCompareItem(BaseModel):
    shipping_mode: ShippingModeLiteral
    scheduled_days: int
    late_delivery_probability_pct: float
    risk_classification: str
    risk_tier: str


class ModeCompareResponse(BaseModel):
    recommended_mode: str
    max_risk_reduction_pct: float
    model_used: str
    comparisons: list[ModeCompareItem]
    disclaimer: str
