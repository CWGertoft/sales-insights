"""Turn verified aggregates into safe, typed presentation blocks."""

import re
from datetime import date, timedelta
from decimal import Decimal

from app.schemas.ai import (
    AnalysisResult,
    ComparisonResult,
    MetricsResult,
    SalesDataResult,
)
from app.schemas.charts import (
    ChartBlock,
    ChartConfig,
    ContentBlock,
    Period,
    TableBlock,
    TableColumn,
    TableRow,
    TextBlock,
    VisualizationPoint,
    VisualizationResult,
)


def requested_chart(question: str) -> str | None:
    match = re.search(r"\b(bar|line|pie)\s+(?:chart|graph)\b", question, re.I)
    if match:
        return match.group(1).lower()
    if re.search(r"\b(over time|trend)\b", question, re.I) and re.search(
        r"\b(show|chart|plot|visualiz|graph)\w*\b", question, re.I
    ):
        return "line"
    if re.search(r"\b(mix|distribution|share)\b", question, re.I) and re.search(
        r"\b(show|chart|plot|visualiz|graph)\w*\b", question, re.I
    ):
        return "pie"
    if re.search(r"\b(chart|plot|visualiz\w*|graph)\b", question, re.I):
        return "bar"
    return None


def wants_table(question: str) -> bool:
    return bool(re.search(r"\b(table|tabular|rows)\b", question, re.I))


def row_limit(question: str) -> int:
    match = re.search(r"\btop\s+(\d{1,2})\b", question, re.I)
    return max(1, min(int(match.group(1)), 20)) if match else 20


def compatible(result: VisualizationResult, chart_type: str) -> bool:
    if chart_type == "line":
        return result.group_by in ("day", "month")
    if chart_type in ("bar", "pie"):
        return result.group_by in ("product", "brand", "store")
    return chart_type == "table" and result.group_by != "none"


def as_chart_type(
    result: VisualizationResult, chart_type: str
) -> VisualizationResult | None:
    """Reuse signed points only when the new view preserves their full total."""
    if not compatible(result, chart_type):
        return None
    if chart_type == "pie" and result.truncated and result.chart_type != "pie":
        return None
    total = Decimal(str(result.total))
    source_points = result.points
    truncated = result.truncated
    if chart_type == "pie" and len(source_points) > 8:
        source_points = sorted(
            source_points, key=lambda point: -Decimal(str(point.value))
        )
        other_total = sum(Decimal(str(point.value)) for point in source_points[7:])
        source_points = [
            *source_points[:7],
            VisualizationPoint(
                key="other",
                label="Other",
                value=str(other_total),
                unit=source_points[0].unit,
            ),
        ]
        truncated = True
    points = [
        VisualizationPoint(
            key=point.key,
            label=point.label,
            value=point.value,
            unit=point.unit,
            percentage=(
                f"{Decimal(str(point.value)) / total * 100:.1f}" if total else None
            )
            if chart_type == "pie"
            else None,
        )
        for point in source_points
    ]
    return result.model_copy(
        update={"chart_type": chart_type, "points": points, "truncated": truncated}
    )


def from_sales_data(
    result: SalesDataResult, chart_type: str
) -> VisualizationResult | None:
    if result.group_by == "none":
        return None
    if (
        chart_type == "line"
        and result.group_by == "day"
        and (result.end_date - result.start_date).days > 365
    ):
        return None
    rows = result.rows
    if chart_type == "line" and result.group_by in ("day", "month"):
        known = {row.key: row for row in rows}
        cursor = (
            result.start_date
            if result.group_by == "day"
            else date(result.start_date.year, result.start_date.month, 1)
        )
        points = []
        while cursor <= result.end_date:
            key = cursor.isoformat()
            row = known.get(key)
            points.append(
                VisualizationPoint(
                    key=key,
                    label=key,
                    value=row.revenue_sek if row else "0.00",
                    unit="SEK",
                )
            )
            if result.group_by == "day":
                cursor += timedelta(days=1)
            else:
                month_index = cursor.year * 12 + cursor.month
                cursor = date(month_index // 12, month_index % 12 + 1, 1)
    else:
        points = [
            VisualizationPoint(
                key=row.key, label=row.label, value=row.revenue_sek, unit="SEK"
            )
            for row in (rows if chart_type == "pie" else rows[:20])
        ]
    data = VisualizationResult(
        chart_type="table",
        metric="revenue_sek",
        group_by=result.group_by,
        start_date=result.start_date,
        end_date=result.end_date,
        brands=result.brands,
        filters=result.filters,
        points=points,
        total=result.revenue_sek,
        truncated=len(rows) > 20 and chart_type not in ("line", "pie"),
    )
    return as_chart_type(data, chart_type)


def chart_block(result: VisualizationResult) -> ChartBlock:
    unit = "SEK" if result.metric == "revenue_sek" else "units"
    metric_label = "Revenue" if unit == "SEK" else "Units sold"
    dimension = result.group_by.capitalize()
    title = f"{metric_label} by {dimension.lower()}"
    return ChartBlock(
        chart_type=result.chart_type,
        title=title,
        data=result,
        config=ChartConfig(
            x_label=dimension if result.chart_type != "pie" else "Category",
            y_label=metric_label,
            unit=unit,
        ),
    )


def visualization_table(result: VisualizationResult, limit: int) -> TableBlock:
    unit = "SEK" if result.metric == "revenue_sek" else "units"
    metric_label = "Revenue" if unit == "SEK" else "Units sold"
    columns = [
        TableColumn(key="label", label=result.group_by.capitalize(), format="text"),
        TableColumn(
            key="value",
            label=f"{metric_label} ({unit})",
            format="currency" if unit == "SEK" else "number",
        ),
    ]
    if result.chart_type == "pie":
        columns.append(TableColumn(key="share", label="Share", format="percent"))
    return TableBlock(
        title=f"{metric_label} by {result.group_by}",
        columns=columns,
        rows=[
            TableRow(
                key=point.key,
                cells=[point.label, point.value]
                + ([point.percentage] if result.chart_type == "pie" else []),
            )
            for point in result.points[:limit]
        ],
        period=Period(start_date=result.start_date, end_date=result.end_date),
        brands=result.brands,
        filters=result.filters,
        truncated=result.truncated or len(result.points) > limit,
    )


def sales_table(result: SalesDataResult, limit: int) -> TableBlock:
    return TableBlock(
        title=f"Sales by {result.group_by}",
        columns=[
            TableColumn(key="label", label=result.group_by.capitalize(), format="text"),
            TableColumn(key="revenue", label="Revenue (SEK)", format="currency"),
            TableColumn(key="units", label="Units sold", format="number"),
            TableColumn(key="lines", label="Order lines", format="number"),
        ],
        rows=[
            TableRow(
                key=row.key,
                cells=[
                    row.label,
                    row.revenue_sek,
                    row.units_sold,
                    row.transaction_count,
                ],
            )
            for row in result.rows[:limit]
        ],
        period=Period(start_date=result.start_date, end_date=result.end_date),
        brands=result.brands,
        filters=result.filters,
        truncated=len(result.rows) > limit,
    )


def comparison_table(result: ComparisonResult, limit: int) -> TableBlock:
    return TableBlock(
        title=f"{result.dimension.capitalize()} performance",
        columns=[
            TableColumn(key="rank", label="Rank", format="number"),
            TableColumn(
                key="label", label=result.dimension.capitalize(), format="text"
            ),
            TableColumn(key="revenue", label="Revenue (SEK)", format="currency"),
            TableColumn(key="units", label="Units sold", format="number"),
            TableColumn(key="change", label="Change (SEK)", format="currency"),
            TableColumn(key="change_percent", label="Change (%)", format="percent"),
        ],
        rows=[
            TableRow(
                key=row.key,
                cells=[
                    row.rank,
                    row.label,
                    row.revenue_sek,
                    row.units_sold,
                    row.revenue_change_sek,
                    row.revenue_change_percent,
                ],
            )
            for row in result.rows[:limit]
        ],
        period=Period(start_date=result.start_date, end_date=result.end_date),
        brands=result.brands,
        filters=result.filters,
        truncated=len(result.rows) > limit,
    )


def _observation(result: VisualizationResult) -> str | None:
    points = [point for point in result.points if point.key != "other"]
    total = Decimal(str(result.total))
    if not points or not total or result.group_by in ("day", "month"):
        return None
    leader = max(points, key=lambda point: Decimal(str(point.value)))
    share = Decimal(str(leader.value)) / total * 100
    return (
        f"Largest {result.group_by}: {leader.label}, with "
        f"{leader.value} {leader.unit} ({share:.1f}% of the total)."
    )


def blocks_for_result(
    result: AnalysisResult | None, answer: str, question: str
) -> tuple[list[ContentBlock], VisualizationResult | None]:
    blocks: list[ContentBlock] = [TextBlock(content=answer)]
    if result is None:
        return blocks, None
    chart_type = requested_chart(question)
    table_requested = wants_table(question)
    limit = row_limit(question)
    visual: VisualizationResult | None = None
    if isinstance(result, VisualizationResult):
        visual = result
        if chart_type and chart_type != result.chart_type:
            visual = as_chart_type(result, chart_type) or result
        if (
            visual.chart_type != "table"
            and visual.points
            and Decimal(str(visual.total)) > 0
        ):
            blocks.append(chart_block(visual))
        if table_requested or visual.chart_type == "table":
            blocks.append(visualization_table(visual, limit))
    elif isinstance(result, SalesDataResult) and result.group_by != "none":
        if chart_type:
            visual = from_sales_data(result, chart_type)
            if visual and visual.points and Decimal(str(visual.total)) > 0:
                blocks.append(chart_block(visual))
        if table_requested or not chart_type:
            blocks.append(sales_table(result, limit))
        visual = visual or from_sales_data(result, "table")
    elif isinstance(result, ComparisonResult):
        if result.dimension != "period":
            sales = SalesDataResult(
                start_date=result.start_date,
                end_date=result.end_date,
                brands=result.brands,
                filters=result.filters,
                group_by=result.dimension,
                revenue_sek=str(sum(Decimal(row.revenue_sek) for row in result.rows)),
                units_sold=sum(row.units_sold for row in result.rows),
                transaction_count=sum(row.transaction_count for row in result.rows),
                rows=result.rows,
            )
            visual = from_sales_data(sales, chart_type or "table")
            if chart_type and visual and visual.points:
                blocks.append(chart_block(visual))
        blocks.append(comparison_table(result, limit))
    elif isinstance(result, MetricsResult) and result.current.group_by != "none":
        visual = from_sales_data(result.current, chart_type or "table")
        if chart_type and visual and visual.points:
            blocks.append(chart_block(visual))
        if table_requested:
            blocks.append(sales_table(result.current, limit))
    if chart_type and table_requested and visual:
        observation = _observation(visual)
        if observation:
            blocks.append(TextBlock(content=observation))
    if visual and not any(isinstance(block, ChartBlock) for block in blocks):
        table = next((block for block in blocks if isinstance(block, TableBlock)), None)
        if table:
            # "Those products" in a table follow-up means the displayed rows,
            # including a requested top-N limit, not hidden ranking entries.
            shown = {row.key for row in table.rows}
            points = [point for point in visual.points if point.key in shown]
            visual = visual.model_copy(
                update={
                    "points": points,
                    "total": str(sum(Decimal(str(point.value)) for point in points)),
                    "truncated": visual.truncated or len(points) < len(visual.points),
                }
            )
    return blocks, visual
