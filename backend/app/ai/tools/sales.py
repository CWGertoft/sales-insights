"""Declared, validated Gemini function calls and backend-owned dispatch."""

import re
from dataclasses import dataclass

from fastapi import HTTPException
from google.genai import types
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.analytics.sales import (
    calculate_metrics,
    compare_performance,
    detect_anomalies,
    get_sales_data,
    prepare_visualization,
)
from app.schemas.ai import (
    AnalysisResult,
    AnomalyArguments,
    ComparisonArguments,
    MetricsArguments,
    SalesDataArguments,
    SalesSummary,
    SalesSummaryArguments,
    VisualizationArguments,
)
from app.services.sales import get_sales_summary

type ToolArguments = (
    SalesSummaryArguments
    | SalesDataArguments
    | MetricsArguments
    | ComparisonArguments
    | AnomalyArguments
    | VisualizationArguments
)


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: ToolArguments


_DATE_PROPERTIES = {
    "start_date": {
        "type": "string",
        "format": "date",
        "description": "Inclusive first calendar date, YYYY-MM-DD.",
    },
    "end_date": {
        "type": "string",
        "format": "date",
        "description": "Inclusive last calendar date, YYYY-MM-DD.",
    },
    "brand_id": {"type": "string", "description": "One authorized brand ID."},
}
_FILTER_PROPERTIES = {
    **_DATE_PROPERTIES,
    "product_id": {"type": "string", "description": "One authorized product ID."},
    "store_id": {"type": "string", "description": "One authorized store ID."},
    "region": {"type": "string", "description": "A known store region."},
}
_GROUP_PROPERTY = {
    "type": "string",
    "enum": ["none", "product", "brand", "store", "day", "month"],
    "description": "Break down the result by this dimension; none returns totals only.",
}


def _declaration(name: str, description: str, properties: dict, required: list[str]):
    return types.FunctionDeclaration(
        name=name,
        description=description,
        parameters_json_schema={
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    )


SALES_TOOL = types.Tool(
    function_declarations=[
        _declaration(
            "get_sales_summary",
            "Total revenue in SEK and units over inclusive dates, optionally "
            "for one authorized brand. Use for a plain sales total question.",
            _DATE_PROPERTIES,
            ["start_date", "end_date"],
        ),
        _declaration(
            "get_sales_data",
            "Retrieve revenue, units and order-line count with authorized "
            "brand, product, store or region filters. Optionally group by "
            "product, brand, store, day or month for rankings and trends.",
            {**_FILTER_PROPERTIES, "group_by": _GROUP_PROPERTY},
            ["start_date", "end_date"],
        ),
        _declaration(
            "calculate_metrics",
            "Calculate current and preceding equal-length period revenue, "
            "units, percentage change, average selling price and optional "
            "contribution percentages by product, brand or store. "
            "Percent change is unavailable when prior revenue is zero.",
            {
                **_FILTER_PROPERTIES,
                "group_by": {
                    **_GROUP_PROPERTY,
                    "enum": ["none", "product", "brand", "store"],
                },
            },
            ["start_date", "end_date"],
        ),
        _declaration(
            "compare_performance",
            "Rank authorized products, brands or stores with differences "
            "from the leader and changes against the preceding equal-length "
            "period. For a whole-period comparison choose dimension period. "
            "For decline contributors choose product or store and rank_by decline.",
            {
                **_FILTER_PROPERTIES,
                "dimension": {
                    "type": "string",
                    "enum": ["product", "brand", "store", "period"],
                },
                "rank_by": {
                    "type": "string",
                    "enum": ["revenue", "decline", "growth"],
                    "description": (
                        "Revenue ranks current sales; decline ranks largest "
                        "negative changes; growth ranks largest increases."
                    ),
                },
                "entity_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 10,
                    "description": (
                        "Optional authorized IDs to compare; omit for all entities."
                    ),
                },
            },
            ["start_date", "end_date", "dimension"],
        ),
        _declaration(
            "detect_anomalies",
            "Apply deterministic rules to period, product, brand or store revenue "
            "changes between equal-length periods. Require minimum order "
            "lines and prior revenue. Store analysis checks gaps against "
            "the median. No flags means no rule was met.",
            {
                **_FILTER_PROPERTIES,
                "dimension": {
                    "type": "string",
                    "enum": ["period", "product", "brand", "store"],
                },
            },
            ["start_date", "end_date"],
        ),
        _declaration(
            "prepare_visualization",
            "Prepare verified data for a bar, line, pie chart or data table. "
            "Use for show, chart, plot or visualize requests. "
            "The chat renders the verified data. For a chart and table together, "
            "make one visualization call; the backend renders both views.",
            {
                **_FILTER_PROPERTIES,
                "group_by": _GROUP_PROPERTY,
                "chart_type": {
                    "type": "string",
                    "enum": ["bar", "line", "pie", "table"],
                },
                "metric": {"type": "string", "enum": ["revenue_sek", "units_sold"]},
            },
            ["start_date", "end_date", "group_by", "chart_type"],
        ),
    ]
)

_ARGUMENT_MODELS = {
    "get_sales_summary": SalesSummaryArguments,
    "get_sales_data": SalesDataArguments,
    "calculate_metrics": MetricsArguments,
    "compare_performance": ComparisonArguments,
    "detect_anomalies": AnomalyArguments,
    "prepare_visualization": VisualizationArguments,
}


def parse_calls(calls: list[types.FunctionCall]) -> list[ToolCall]:
    if len(calls) > 2:
        raise HTTPException(
            status_code=502, detail="Gemini returned too many tool calls."
        )
    parsed = []
    seen = set()
    for call in calls:
        model = _ARGUMENT_MODELS.get(call.name)
        if model is None:
            raise HTTPException(
                status_code=502, detail="Gemini returned an invalid tool call."
            )
        try:
            raw_arguments = dict(call.args or {})
            # Gemini sometimes appends sentence punctuation to an ISO date.
            # Remove only one trailing comma after an otherwise exact date.
            for field in ("start_date", "end_date"):
                value = raw_arguments.get(field)
                if isinstance(value, str) and re.fullmatch(
                    r"\d{4}-\d{2}-\d{2},", value
                ):
                    raw_arguments[field] = value[:-1]
            arguments = model.model_validate(raw_arguments)
        except ValidationError as exc:
            raise HTTPException(
                status_code=502, detail="Gemini returned invalid sales parameters."
            ) from exc
        identity = (call.name, arguments.model_dump_json())
        if identity in seen:
            continue
        seen.add(identity)
        parsed.append(ToolCall(name=call.name, arguments=arguments))
    return parsed


def execute_tool(
    db: Session, user_id: str, call: ToolCall
) -> AnalysisResult | SalesSummary:
    """Run one validated operation under the authenticated user's database scope."""
    arguments = call.arguments
    if call.name == "get_sales_summary":
        return get_sales_summary(db, user_id, arguments)[0]
    if call.name == "get_sales_data":
        return get_sales_data(db, user_id, arguments)
    if call.name == "calculate_metrics":
        return calculate_metrics(db, user_id, arguments)
    if call.name == "compare_performance":
        return compare_performance(db, user_id, arguments)
    if call.name == "detect_anomalies":
        return detect_anomalies(db, user_id, arguments)
    if call.name == "prepare_visualization":
        return prepare_visualization(db, user_id, arguments)
    raise HTTPException(status_code=502, detail="Gemini returned an invalid tool call.")
