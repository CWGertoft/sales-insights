"""Authenticated conversation orchestration and server-owned answer formatting."""

import re
from calendar import monthrange
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.context import is_presentation_followup, read_context, sign_context
from app.ai.gemini import interpret_question
from app.ai.insights import generate_business_insights
from app.ai.responses import (
    as_chart_type,
    blocks_for_result,
    requested_chart,
    wants_table,
)
from app.ai.tools.sales import ToolCall, execute_tool
from app.core.security import AuthContext, allowed_brands
from app.db.models import Brand, Product, Store
from app.schemas.ai import (
    AnalysisResult,
    AnomaliesResult,
    ComparisonResult,
    MetricsResult,
    QuestionRequest,
    QuestionResponse,
    SalesDataResult,
    SalesSummary,
    SalesSummaryArguments,
)
from app.schemas.insights import InsightBlock
from app.services.dashboard import get_options


def mentioned_brands(question: str, db: Session) -> set[str]:
    """Recognize explicit catalog names/IDs before involving the model."""
    mentions = set()
    for brand in db.scalars(select(Brand)):
        for label in (brand.brand_name, brand.brand_id):
            if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", question, re.IGNORECASE):
                mentions.add(brand.brand_id)
    return mentions


def _mentioned_catalog(question: str, entries: list[tuple[str, str]]) -> set[str]:
    return {
        identifier
        for identifier, name in entries
        if any(
            re.search(rf"(?<!\w){re.escape(label)}(?!\w)", question, re.IGNORECASE)
            for label in (identifier, name)
        )
    }


def _check_entity_scope(
    call: ToolCall, dimension: str, mentioned: set[str]
) -> ToolCall:
    if not mentioned:
        return call
    if call.name == "get_sales_summary":
        raise HTTPException(
            status_code=502, detail="Gemini chose a tool without entity filters."
        )
    arguments = call.arguments
    field = f"{dimension}_id"
    if len(mentioned) > 1:
        if call.name != "compare_performance" or arguments.dimension != dimension:
            raise HTTPException(
                status_code=502, detail="Gemini returned mismatched entities."
            )
        if arguments.entity_ids is not None and set(arguments.entity_ids) != mentioned:
            raise HTTPException(
                status_code=502, detail="Gemini returned mismatched entities."
            )
        arguments = arguments.model_copy(update={"entity_ids": sorted(mentioned)})
    else:
        identifier = next(iter(mentioned))
        selected = getattr(arguments, field)
        if selected not in (None, identifier):
            raise HTTPException(
                status_code=502, detail="Gemini returned mismatched entities."
            )
        if call.name == "compare_performance" and arguments.dimension == dimension:
            if arguments.entity_ids and identifier not in arguments.entity_ids:
                raise HTTPException(
                    status_code=502, detail="Gemini returned mismatched entities."
                )
            if not arguments.entity_ids:
                arguments = arguments.model_copy(update={"entity_ids": [identifier]})
        else:
            arguments = arguments.model_copy(update={field: identifier})
    return ToolCall(call.name, arguments)


def validate_explicit_quarter(question: str, arguments: SalesSummaryArguments) -> None:
    quarters = re.findall(r"\bQ([1-4])\s+(20\d{2})\b", question, re.IGNORECASE)
    if len(quarters) != 1:
        return
    quarter, year = map(int, quarters[0])
    first_month = (quarter - 1) * 3 + 1
    last_month = first_month + 2
    expected_start = date(year, first_month, 1)
    expected_end = date(year, last_month, monthrange(year, last_month)[1])
    if arguments.start_date != expected_start or arguments.end_date != expected_end:
        raise HTTPException(
            status_code=502,
            detail="Gemini returned a mismatched date range. Please retry.",
        )


def _latest_complete_quarter(max_date: date | None) -> tuple[date, date] | None:
    if max_date is None:
        return None
    first_month = ((max_date.month - 1) // 3) * 3 + 1
    quarter_start = date(max_date.year, first_month, 1)
    last_month = first_month + 2
    quarter_end = date(
        max_date.year, last_month, monthrange(max_date.year, last_month)[1]
    )
    if max_date < quarter_end:
        quarter_end = quarter_start - timedelta(days=1)
        first_month = ((quarter_end.month - 1) // 3) * 3 + 1
        quarter_start = date(quarter_end.year, first_month, 1)
    return quarter_start, quarter_end


def _check_brand_scope(
    call: ToolCall, mentioned_ids: set[str], authorized_ids: set[str], brand_count: int
) -> ToolCall | None:
    arguments = call.arguments
    if arguments.brand_id is not None and arguments.brand_id not in authorized_ids:
        raise HTTPException(status_code=403, detail="Brand is not authorized")
    is_brand_comparison = (
        call.name == "compare_performance" and arguments.dimension == "brand"
    )
    if len(mentioned_ids) > 1:
        if not is_brand_comparison or arguments.brand_id is not None:
            raise HTTPException(
                status_code=502, detail="Gemini returned a mismatched brand scope."
            )
        if arguments.entity_ids is None:
            arguments = arguments.model_copy(
                update={"entity_ids": sorted(mentioned_ids)}
            )
        elif set(arguments.entity_ids) != mentioned_ids:
            raise HTTPException(
                status_code=502, detail="Gemini returned a mismatched brand scope."
            )
    elif mentioned_ids:
        mentioned_id = next(iter(mentioned_ids))
        if arguments.brand_id not in (None, mentioned_id):
            raise HTTPException(
                status_code=502,
                detail="Gemini returned a mismatched brand. Please retry.",
            )
        if not is_brand_comparison:
            arguments = arguments.model_copy(update={"brand_id": mentioned_id})
        elif (
            arguments.entity_ids is not None
            and mentioned_id not in arguments.entity_ids
        ):
            raise HTTPException(
                status_code=502,
                detail="Gemini returned a mismatched brand. Please retry.",
            )
    elif arguments.brand_id is not None and brand_count > 1:
        return None
    return ToolCall(call.name, arguments)


def _empty(result: AnalysisResult) -> bool:
    if isinstance(result, SalesDataResult):
        return result.transaction_count == 0
    if isinstance(result, MetricsResult):
        return (
            result.current.transaction_count == 0
            and result.previous.transaction_count == 0
        )
    if isinstance(result, ComparisonResult):
        if result.rank_by != "revenue" and not result.rows:
            return False
        return not any(
            row.transaction_count or row.previous_transaction_count
            for row in result.rows
        )
    if isinstance(result, AnomaliesResult):
        return (
            result.current_transaction_count == 0
            and result.previous_transaction_count == 0
        )
    return len(result.points) == 0


def _answer(result: AnalysisResult) -> str:
    if isinstance(result, SalesDataResult):
        scope = ", ".join(result.brands) or "your assigned brands"
        period = f"{result.start_date} to {result.end_date} (inclusive)"
        if result.transaction_count == 0:
            return f"No recorded sales for {scope} from {period}."
        detail = "; ".join(
            f"{row.label}: SEK {row.revenue_sek}, {row.units_sold} units"
            for row in result.rows[:5]
        )
        return (
            f"{scope}: SEK {result.revenue_sek} revenue and "
            f"{result.units_sold} units from {period}."
            + (f" Top {result.group_by}: {detail}." if detail else "")
        )
    if isinstance(result, MetricsResult):
        current = result.current
        previous = result.previous
        if current.transaction_count == 0 and previous.transaction_count == 0:
            return f"No recorded sales from {current.start_date} to {current.end_date}."
        change = (
            f"{result.revenue_change_percent}%"
            if result.revenue_change_percent is not None
            else "percentage unavailable because preceding revenue is zero"
        )
        details = "; ".join(
            f"{row.label}: SEK {row.revenue_sek} "
            f"({row.contribution_percent}% of revenue)"
            for row in result.groups[:5]
            if row.contribution_percent is not None
        )
        average_price = (
            f"SEK {result.average_selling_price_sek}"
            if result.average_selling_price_sek
            else "unavailable"
        )
        return (
            f"From {current.start_date} to {current.end_date}, "
            f"{', '.join(current.brands)} "
            f"recorded SEK {current.revenue_sek} and {current.units_sold} units. "
            f"The preceding equal-length period ({previous.start_date} to "
            f"{previous.end_date}) recorded SEK {previous.revenue_sek}; "
            f"revenue change was SEK {result.revenue_change_sek} ({change}). "
            f"Average selling price: {average_price}."
            + (f" Largest contributions: {details}." if details else "")
        )
    if isinstance(result, ComparisonResult):
        if result.rank_by != "revenue" and not result.rows:
            change_label = "declines" if result.rank_by == "decline" else "increases"
            return (
                f"No recorded {result.dimension} revenue {change_label} "
                f"met this comparison from {result.start_date} to {result.end_date}."
            )
        if not result.rows or not any(
            row.transaction_count or row.previous_transaction_count
            for row in result.rows
        ):
            return (
                f"No recorded sales to compare from {result.start_date} "
                f"to {result.end_date}."
            )
        details = "; ".join(
            f"{row.label}: SEK {row.revenue_sek}, change SEK "
            f"{row.revenue_change_sek} "
            f"({row.revenue_change_percent}%)"
            if row.revenue_change_percent is not None
            else f"{row.label}: SEK {row.revenue_sek}, change SEK "
            f"{row.revenue_change_sek} (percentage unavailable)"
            for row in result.rows[:5]
        )
        change_label = "declines" if result.rank_by == "decline" else "increases"
        heading = (
            f"Largest {result.dimension} revenue {change_label}"
            if result.rank_by != "revenue"
            else f"{result.dimension.capitalize()} comparison"
        )
        return f"{heading} for {result.start_date} to {result.end_date}: {details}."
    if isinstance(result, AnomaliesResult):
        if not (result.current_transaction_count or result.previous_transaction_count):
            return (
                f"No recorded sales to assess from {result.start_date} "
                f"to {result.end_date} or the preceding equal-length period."
            )
        if not result.flags:
            return (
                f"No changes met the anomaly rules for {', '.join(result.brands)} "
                f"from {result.start_date} to {result.end_date}. "
                "This does not prove that sales were stable."
            )
        detail = "; ".join(
            f"{flag.label}: {flag.kind}, {flag.change_percent}% change, "
            f"SEK {flag.current_revenue_sek}"
            for flag in result.flags[:5]
        )
        return (
            f"Rule-based sales flags for {result.start_date} to "
            f"{result.end_date}: {detail}. These changes do not establish a cause."
        )
    if not result.points:
        return (
            f"No recorded sales to prepare a {result.chart_type} chart "
            f"for {result.start_date} to {result.end_date}."
        )
    return (
        f"{('Revenue' if result.metric == 'revenue_sek' else 'Units sold')} "
        f"by {result.group_by} for {', '.join(result.brands)} from "
        f"{result.start_date} to {result.end_date} (inclusive). "
        f"Total: {result.total} {'SEK' if result.metric == 'revenue_sek' else 'units'}."
    )


def answer_question(
    body: QuestionRequest, auth: AuthContext, db: Session
) -> QuestionResponse:
    if re.search(
        r"\b(profits?|margins?|inventory|stocks?|costs?|cogs)\b",
        body.question,
        re.IGNORECASE,
    ):
        return QuestionResponse(
            status="unsupported",
            answer=(
                "Profit, margin, cost, and inventory metrics are unavailable "
                "because the sales dataset has no cost or stock records."
            ),
        )

    authorized_brands = allowed_brands(db, auth.user.user_id)
    authorized_ids = {brand.brand_id for brand in authorized_brands}
    mentioned_ids = mentioned_brands(body.question, db)
    if mentioned_ids - authorized_ids:
        raise HTTPException(status_code=403, detail="Brand is not authorized")

    options = get_options(db, auth.user.user_id)
    products = list(db.scalars(select(Product)))
    stores = list(db.scalars(select(Store)))
    mentioned_products = _mentioned_catalog(
        body.question, [(item.product_id, item.product_name) for item in products]
    )
    mentioned_stores = _mentioned_catalog(
        body.question, [(item.store_id, item.store_name) for item in stores]
    )
    allowed_products = {item.product_id for item in options.products}
    allowed_stores = {item.store_id for item in options.stores}
    if mentioned_products - allowed_products:
        raise HTTPException(status_code=403, detail="Product is not authorized")
    if mentioned_stores - allowed_stores:
        raise HTTPException(status_code=404, detail="Store not found")
    catalog_matches = [
        f"product {item.product_id}: {item.product_name}"
        for item in options.products
        if item.product_id in mentioned_products
    ]
    catalog_matches.extend(
        f"store {item.store_id}: {item.store_name}"
        for item in options.stores
        if item.store_id in mentioned_stores
    )
    catalog_hints = ", ".join(catalog_matches)

    context = (
        read_context(body.context_token, auth.session.token_hash, authorized_ids)
        if body.context_token
        else None
    )
    if context and (
        set(context.brands) - {brand.brand_name for brand in authorized_brands}
        or (
            context.filters.get("brand_id") is not None
            and context.filters["brand_id"] not in authorized_ids
        )
    ):
        raise HTTPException(status_code=403, detail="Brand is not authorized")
    if context and is_presentation_followup(body.question):
        target = requested_chart(body.question) or (
            "table" if wants_table(body.question) else None
        )
        if (
            target == "bar"
            and context.group_by in ("day", "month")
            and not re.search(r"\bbar\b", body.question, re.I)
        ):
            target = "line"
        reused = as_chart_type(context, target) if target else None
        if reused:
            answer = (
                f"{('Revenue' if reused.metric == 'revenue_sek' else 'Units sold')} "
                f"by {reused.group_by} from {reused.start_date} to {reused.end_date} "
                "(inclusive), using the previous result."
            )
            blocks, _ = blocks_for_result(reused, answer, body.question)
            return QuestionResponse(
                status="empty" if not reused.points else "answered",
                answer=answer,
                analysis=reused,
                analyses=[reused],
                blocks=blocks,
                context_token=sign_context(
                    reused, auth.session.token_hash, authorized_ids
                ),
            )

    calls = interpret_question(
        body.question,
        authorized_brands,
        catalog_hints,
        _latest_complete_quarter(options.max_date),
        (context.start_date, context.end_date) if context else None,
    )
    if not calls:
        return QuestionResponse(
            status="unsupported",
            answer=(
                "Please ask about recorded sales for a date range using a "
                "supported metric or comparison."
            ),
        )
    answers = []
    analyses = []
    summary = None
    empty_results = []
    blocks = []
    latest_visual = None
    insight_results: list[AnalysisResult | SalesSummary] = []
    for original_call in calls:
        validate_explicit_quarter(body.question, original_call.arguments)
        call = _check_brand_scope(
            original_call, mentioned_ids, authorized_ids, len(authorized_brands)
        )
        if call is None:
            return QuestionResponse(
                status="unsupported",
                answer="Please name the brand, or ask about all your assigned brands.",
            )
        call = _check_entity_scope(call, "product", mentioned_products)
        call = _check_entity_scope(call, "store", mentioned_stores)
        if call.name == "compare_performance":
            rank_by = None
            if re.search(
                r"\b(declin\w*|decreas\w*|drop\w*|fall\w*|falling)\b",
                body.question,
                re.IGNORECASE,
            ):
                rank_by = "decline"
            elif re.search(
                r"\b(grow\w*|increas\w*|ris\w*)\b", body.question, re.IGNORECASE
            ):
                rank_by = "growth"
            if rank_by and call.arguments.dimension != "period":
                call = ToolCall(
                    call.name, call.arguments.model_copy(update={"rank_by": rank_by})
                )
        result = execute_tool(db, auth.user.user_id, call)
        insight_results.append(result)
        if isinstance(result, SalesSummary):
            summary = result
            scope = ", ".join(result.brands) or "your assigned brands"
            period = f"{result.start_date} to {result.end_date} (inclusive)"
            empty = result.units_sold == 0
            answer = (
                f"No recorded sales for {scope} from {period}."
                if empty
                else f"{scope} sold SEK {result.revenue_sek} in revenue and "
                f"{result.units_sold} units from {period}."
            )
            analysis = None
        else:
            analysis = result
            answer = _answer(result)
            empty = _empty(result)
        answers.append(answer)
        empty_results.append(empty)
        if analysis is not None:
            analyses.append(analysis)
        result_blocks, visual = blocks_for_result(analysis, answer, body.question)
        blocks.extend(result_blocks)
        if visual is not None:
            latest_visual = visual
    insights = generate_business_insights(body.question, auth.user, insight_results)
    if insights:
        blocks.append(InsightBlock(insights=insights))
    return QuestionResponse(
        status="empty" if all(empty_results) else "answered",
        answer="\n\n".join(answers),
        summary=summary,
        analysis=analyses[0] if analyses else None,
        analyses=analyses,
        blocks=blocks,
        context_token=sign_context(
            latest_visual, auth.session.token_hash, authorized_ids
        )
        if latest_visual
        else None,
    )
