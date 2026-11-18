"""Validated AI request and sales summary contracts."""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.charts import (
    ContentBlock,
    Grouping,
    VisualizationResult,
)


class SalesSummaryArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    brand_id: str | None = Field(default=None, min_length=1, max_length=16)

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def require_iso_date(cls, value: object) -> object:
        if isinstance(value, date):
            return value
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("date must be YYYY-MM-DD")
        return value

    @model_validator(mode="after")
    def validate_range(self) -> "SalesSummaryArguments":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if self.start_date.year < 1900 or self.end_date.year >= 9999:
            raise ValueError("date range is outside supported calendar years")
        if (self.end_date - self.start_date).days > 1826:
            raise ValueError("date range must be five years or less")
        return self


class AnalyticalFilters(SalesSummaryArguments):
    product_id: str | None = Field(default=None, min_length=1, max_length=16)
    store_id: str | None = Field(default=None, min_length=1, max_length=16)
    region: str | None = Field(default=None, min_length=1, max_length=255)


class KpiExplanationContext(AnalyticalFilters):
    kpi_id: str = Field(min_length=1, max_length=40)
    session_binding: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$"
    )
    date_inclusivity: Literal["inclusive"] = "inclusive"
    comparison: Literal["preceding_equal_length"] | None = None


class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=1000)
    context_token: str | None = Field(default=None, max_length=100_000)
    kpi_context: KpiExplanationContext | None = None

    @model_validator(mode="after")
    def one_context_source(self) -> "QuestionRequest":
        if self.context_token and self.kpi_context:
            raise ValueError("Use either KPI scope or conversation context")
        return self


class AppliedScope(BaseModel):
    start_date: date
    end_date: date
    date_inclusivity: Literal["inclusive"] = "inclusive"
    filters: dict[str, str]
    brands: list[str]
    previous_start_date: date | None = None
    previous_end_date: date | None = None


class SalesDataArguments(AnalyticalFilters):
    group_by: Grouping = "none"


class MetricsArguments(SalesDataArguments):
    group_by: Literal["none", "product", "brand", "store"] = "none"


class ComparisonArguments(SalesDataArguments):
    group_by: Literal["none"] = "none"
    dimension: Literal["product", "brand", "store", "period"]
    rank_by: Literal["revenue", "decline", "growth"] = "revenue"
    entity_ids: list[str] | None = Field(default=None, min_length=1, max_length=10)

    @field_validator("entity_ids")
    @classmethod
    def check_entity_ids(cls, identifiers: list[str] | None) -> list[str] | None:
        if identifiers and any(
            not identifier or len(identifier) > 16 for identifier in identifiers
        ):
            raise ValueError("entity IDs must be 1 to 16 characters")
        return identifiers

    @model_validator(mode="after")
    def check_comparison(self) -> "ComparisonArguments":
        if self.entity_ids and len(self.entity_ids) != len(set(self.entity_ids)):
            raise ValueError("entity_ids must be distinct")
        if self.dimension == "period" and self.entity_ids:
            raise ValueError("period comparison does not take entity_ids")
        return self


class AnomalyArguments(SalesDataArguments):
    group_by: Literal["none"] = "none"
    dimension: Literal["product", "brand", "store", "period"] = "period"


class VisualizationArguments(SalesDataArguments):
    chart_type: Literal["bar", "line", "pie", "table"]
    metric: Literal["revenue_sek", "units_sold"] = "revenue_sek"

    @model_validator(mode="after")
    def check_chart(self) -> "VisualizationArguments":
        if self.chart_type == "line" and self.group_by not in ("day", "month"):
            raise ValueError("line charts require day or month grouping")
        if self.chart_type in ("bar", "pie") and self.group_by not in (
            "product",
            "brand",
            "store",
        ):
            raise ValueError("bar and pie charts require an entity grouping")
        if self.chart_type == "table" and self.group_by == "none":
            raise ValueError("tables require a grouping")
        return self


class SalesRow(BaseModel):
    key: str
    label: str
    revenue_sek: str
    units_sold: int
    transaction_count: int


class SalesDataResult(BaseModel):
    type: Literal["sales_data"] = "sales_data"
    start_date: date
    end_date: date
    brands: list[str]
    filters: dict[str, str]
    group_by: Grouping
    revenue_sek: str
    units_sold: int
    transaction_count: int
    rows: list[SalesRow]


class MetricRow(SalesRow):
    contribution_percent: str | None


class MetricsResult(BaseModel):
    type: Literal["metrics"] = "metrics"
    current: SalesDataResult
    previous: SalesDataResult
    revenue_change_sek: str
    revenue_change_percent: str | None
    revenue_growth_percent: str | None
    average_selling_price_sek: str | None
    groups: list[MetricRow]


class PerformanceRow(SalesRow):
    previous_revenue_sek: str
    previous_transaction_count: int
    revenue_change_sek: str
    revenue_change_percent: str | None
    difference_from_leader_sek: str
    difference_from_leader_percent: str | None
    change_contribution_percent: str | None
    rank: int


class ComparisonResult(BaseModel):
    type: Literal["comparison"] = "comparison"
    dimension: Literal["product", "brand", "store", "period"]
    rank_by: Literal["revenue", "decline", "growth"]
    start_date: date
    end_date: date
    previous_start_date: date
    previous_end_date: date
    brands: list[str]
    filters: dict[str, str] = Field(default_factory=dict)
    rows: list[PerformanceRow]


class AnomalyFlag(BaseModel):
    key: str
    label: str
    kind: Literal["increase", "decline", "underperforming", "store_gap"]
    current_revenue_sek: str
    previous_revenue_sek: str | None
    change_percent: str | None
    evidence: str


class AnomaliesResult(BaseModel):
    type: Literal["anomalies"] = "anomalies"
    start_date: date
    end_date: date
    previous_start_date: date
    previous_end_date: date
    brands: list[str]
    current_transaction_count: int
    previous_transaction_count: int
    rule: str
    flags: list[AnomalyFlag]


AnalysisResult = (
    SalesDataResult
    | MetricsResult
    | ComparisonResult
    | AnomaliesResult
    | VisualizationResult
)


class SalesSummary(BaseModel):
    start_date: date
    end_date: date
    brands: list[str]
    revenue_sek: str
    units_sold: int


class QuestionResponse(BaseModel):
    status: Literal["answered", "empty", "unsupported"]
    answer: str
    summary: SalesSummary | None = None
    analysis: AnalysisResult | None = Field(default=None, discriminator="type")
    analyses: list[AnalysisResult] = Field(default_factory=list)
    blocks: list["ContentBlock"] = Field(default_factory=list)
    context_token: str | None = None
    applied_scope: AppliedScope | None = None
    suggested_followups: list[str] = Field(default_factory=list, max_length=3)
