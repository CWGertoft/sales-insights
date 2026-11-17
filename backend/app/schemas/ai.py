"""Validated AI request and sales summary contracts."""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class QuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=1000)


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
        return self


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
