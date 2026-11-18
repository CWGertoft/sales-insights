"""Validated display blocks backed by server-calculated analytical results."""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.insights import InsightBlock

Grouping = Literal["none", "product", "brand", "store", "day", "month"]


class VisualizationPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    value: str | int
    unit: Literal["SEK", "units"]
    percentage: str | None = None

    @model_validator(mode="after")
    def validate_values(self) -> "VisualizationPoint":
        try:
            value = Decimal(str(self.value))
            if not value.is_finite() or value < 0:
                raise ValueError("point value must be nonnegative and finite")
            if self.percentage is not None:
                percent = Decimal(self.percentage)
                if not percent.is_finite() or not 0 <= percent <= 100:
                    raise ValueError("percentage must be between 0 and 100")
        except InvalidOperation as exc:
            raise ValueError("point value must be numeric") from exc
        return self


class VisualizationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["visualization"] = "visualization"
    chart_type: Literal["bar", "line", "pie", "table"]
    metric: Literal["revenue_sek", "units_sold"]
    group_by: Grouping
    start_date: date
    end_date: date
    brands: list[str]
    filters: dict[str, str] = Field(default_factory=dict)
    points: list[VisualizationPoint]
    total: str | int
    truncated: bool

    @model_validator(mode="after")
    def validate_data(self) -> "VisualizationResult":
        if self.end_date < self.start_date:
            raise ValueError("invalid reporting period")
        expected_unit = "SEK" if self.metric == "revenue_sek" else "units"
        if any(point.unit != expected_unit for point in self.points):
            raise ValueError("point unit does not match metric")
        if len({point.key for point in self.points}) != len(self.points):
            raise ValueError("visualization keys must be unique")
        try:
            total = Decimal(str(self.total))
        except InvalidOperation as exc:
            raise ValueError("total must be numeric") from exc
        if not total.is_finite() or total < 0:
            raise ValueError("total must be nonnegative and finite")
        if self.chart_type == "line" and self.group_by not in ("day", "month"):
            raise ValueError("line charts require time grouping")
        if self.chart_type in ("bar", "pie") and self.group_by not in (
            "product",
            "brand",
            "store",
        ):
            raise ValueError("category charts require entity grouping")
        if self.chart_type == "pie":
            if len(self.points) > 8:
                raise ValueError("pie charts support at most eight segments")
            if sum(Decimal(str(point.value)) for point in self.points) != total:
                raise ValueError("pie segments must sum to the total")
            if any(point.percentage is None for point in self.points):
                raise ValueError("pie segments require percentages")
        return self


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date
    end_date: date


class TextBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["text"] = "text"
    content: str = Field(min_length=1)


class ChartConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x_label: str
    y_label: str
    unit: Literal["SEK", "units"]


class ChartBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["chart"] = "chart"
    chart_type: Literal["bar", "line", "pie"]
    title: str
    data: VisualizationResult
    config: ChartConfig

    @model_validator(mode="after")
    def validate_chart(self) -> "ChartBlock":
        if self.data.chart_type != self.chart_type:
            raise ValueError("chart type does not match its data")
        expected_unit = "SEK" if self.data.metric == "revenue_sek" else "units"
        if self.config.unit != expected_unit:
            raise ValueError("chart unit does not match its metric")
        if any(point.unit != expected_unit for point in self.data.points):
            raise ValueError("point unit does not match its metric")
        return self


class TableColumn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    label: str
    format: Literal["text", "currency", "number", "percent"]


class TableRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    cells: list[str | int | None]


class TableBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["table"] = "table"
    title: str
    columns: list[TableColumn] = Field(min_length=1)
    rows: list[TableRow]
    period: Period
    brands: list[str]
    filters: dict[str, str]
    truncated: bool = False

    @model_validator(mode="after")
    def validate_rows(self) -> "TableBlock":
        if any(len(row.cells) != len(self.columns) for row in self.rows):
            raise ValueError("table rows must match column count")
        for row in self.rows:
            for cell, column in zip(row.cells, self.columns, strict=True):
                if cell is None or column.format == "text":
                    continue
                try:
                    amount = Decimal(str(cell))
                except InvalidOperation as exc:
                    raise ValueError("numeric table cell is invalid") from exc
                if not amount.is_finite():
                    raise ValueError("numeric table cell is not finite")
        return self


ContentBlock = Annotated[
    TextBlock | ChartBlock | TableBlock | InsightBlock, Field(discriminator="type")
]
