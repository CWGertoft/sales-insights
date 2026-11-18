"""Typed contracts for the authenticated dashboard."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DashboardFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date
    brand_id: str | None = Field(default=None, max_length=16)
    product_id: str | None = Field(default=None, max_length=16)
    store_id: str | None = Field(default=None, max_length=16)
    region: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_dates(self) -> "DashboardFilters":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if self.start_date.year < 1900 or self.end_date.year >= 9999:
            raise ValueError("date range is outside supported calendar years")
        if (self.end_date - self.start_date).days > 1826:
            raise ValueError("date range must be five years or less")
        return self


class BrandOption(BaseModel):
    brand_id: str
    brand_name: str


class ProductOption(BaseModel):
    product_id: str
    product_name: str
    brand_id: str
    brand_name: str


class StoreOption(BaseModel):
    store_id: str
    store_name: str
    city: str
    region: str


class DashboardOptions(BaseModel):
    brands: list[BrandOption]
    products: list[ProductOption]
    stores: list[StoreOption]
    regions: list[str]
    min_date: date | None
    max_date: date | None


class Metrics(BaseModel):
    revenue_sek: str
    previous_revenue_sek: str
    revenue_change_sek: str
    revenue_change_percent: str | None
    units_sold: int
    active_stores: int
    transaction_count: int


KpiFormat = Literal["currency", "percent", "number", "text"]


class KpiDefinition(BaseModel):
    kpi_id: str
    label: str
    description: str
    format: KpiFormat
    explanation_prompt: str | None = None


class KpiCard(BaseModel):
    kpi_id: str
    label: str
    format: KpiFormat
    value: str | int | None
    detail: str
    explanation_prompt: str | None = None


class KpiPreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kpi_ids: list[str] = Field(max_length=4)

    @model_validator(mode="after")
    def check_unique(self) -> "KpiPreferencesUpdate":
        if len(self.kpi_ids) != len(set(self.kpi_ids)):
            raise ValueError("KPI identifiers must be unique")
        return self


class KpiPreferencesResponse(BaseModel):
    available: list[KpiDefinition]
    selected: list[str]
    resolved: list[str]


class TrendPoint(BaseModel):
    period_start: date
    revenue_sek: str


class ProductResult(ProductOption):
    revenue_sek: str
    units_sold: int


class StoreResult(StoreOption):
    revenue_sek: str
    units_sold: int


class ComparisonResult(StoreOption):
    revenue_sek: str
    units_sold: int


class DashboardOverview(BaseModel):
    start_date: date
    end_date: date
    previous_start_date: date
    previous_end_date: date
    trend_granularity: str
    metrics: Metrics
    kpis: list[KpiCard] = Field(min_length=4, max_length=4)
    trend: list[TrendPoint]
    top_products: list[ProductResult]
    stores: list[StoreResult]
    comparison_product: ProductOption | None
    comparison: list[ComparisonResult]
