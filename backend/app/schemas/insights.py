"""Validated business-insight cards backed by verified analytical evidence."""

from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

InsightType = Literal[
    "growth_opportunity",
    "performance_risk",
    "sales_trend",
    "store_performance_gap",
    "product_opportunity",
]


class SupportingMetric(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=100)
    value: str | int
    unit: Literal["SEK", "units", "percent", "order lines"]
    context: str | None = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def validate_value(self) -> "SupportingMetric":
        try:
            if not Decimal(str(self.value)).is_finite():
                raise ValueError("supporting metric must be finite")
        except InvalidOperation as exc:
            raise ValueError("supporting metric must be numeric") from exc
        return self


class BusinessInsight(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=120)
    insight_type: InsightType
    supporting_metrics: list[SupportingMetric] = Field(min_length=1, max_length=5)
    observation: str = Field(min_length=10, max_length=800)
    business_impact: str = Field(min_length=10, max_length=800)
    possible_explanation: str = Field(min_length=10, max_length=800)
    recommended_action: str = Field(min_length=10, max_length=800)


class InsightBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["insights"] = "insights"
    insights: list[BusinessInsight] = Field(min_length=1, max_length=3)
