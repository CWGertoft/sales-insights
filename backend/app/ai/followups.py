"""Small deterministic next questions from signed, verified analytical evidence."""

import re
from decimal import Decimal

from app.ai.context import ConversationContext
from app.ai.insights.roles import role_profile
from app.schemas.ai import (
    ComparisonResult,
    MetricsResult,
    SalesDataResult,
    SalesSummary,
)
from app.schemas.charts import VisualizationResult


def suggested_followups(
    context: ConversationContext, question: str, source_role: str
) -> list[str]:
    if context.ambiguous_scope or not context.results:
        return []
    dimensions: set[str] = set()
    usable = False
    declining = False
    for result in context.results:
        if isinstance(result, MetricsResult):
            usable |= bool(
                result.current.transaction_count or result.previous.transaction_count
            )
            declining |= Decimal(result.revenue_change_sek) < 0
            dimensions.add(result.current.group_by)
        elif isinstance(result, ComparisonResult):
            usable |= any(
                row.transaction_count or row.previous_transaction_count
                for row in result.rows
            )
            dimensions.add(result.dimension)
            declining |= result.rank_by == "decline" and bool(result.rows)
        elif isinstance(result, SalesDataResult):
            usable |= result.transaction_count > 0
            dimensions.add(result.group_by)
        elif isinstance(result, SalesSummary):
            usable |= result.units_sold > 0
        elif isinstance(result, VisualizationResult):
            usable |= bool(result.points) and Decimal(str(result.total)) > 0
            dimensions.add(result.group_by)
        else:
            usable |= bool(result.flags)
            declining |= any(flag.kind == "decline" for flag in result.flags)
    if not usable:
        return []

    candidates: list[str] = []
    visual = context.visual
    if visual and visual.points and Decimal(str(visual.total)) > 0:
        if (
            visual.group_by in ("product", "store", "brand")
            and visual.chart_type != "bar"
        ):
            candidates.append(f"Show those {visual.group_by}s in a bar chart.")
        elif visual.chart_type != "table":
            candidates.append("Show those results as a table.")

    # Topic and available evidence take priority. Role only orders unexplored
    # dimensions; it never changes scope, figures, or the available operations.
    role = role_profile(source_role).role
    preferred = {
        "product_manager": ["product", "store"],
        "brand_manager": ["brand", "product", "store"],
    }.get(role, ["store", "product"])
    if declining and "product" not in dimensions:
        preferred = ["product", *preferred]
    for dimension in dict.fromkeys(preferred):
        if context.entity_ids:
            continue  # Cross-dimension list filters are not supported by these tools.
        if dimension in dimensions or context.filters.get(f"{dimension}_id"):
            continue
        if dimension == "brand" and len(context.brands) < 2:
            continue
        if dimension == "product" and declining:
            candidates.append(
                "Which products contributed most to the revenue decline "
                "over this same interval?"
            )
        else:
            candidates.append(
                f"Compare {dimension} performance over this same interval."
            )
    if not re.search(
        r"\b(investigate|recommend\w*|what should|next steps?)\b", question, re.I
    ):
        candidates.append(
            "What should management investigate next based on these findings?"
        )
    normalized_question = re.sub(r"\W+", " ", question.lower()).strip()
    return [
        candidate
        for candidate in dict.fromkeys(candidates)
        if re.sub(r"\W+", " ", candidate.lower()).strip() != normalized_question
    ][:3]
