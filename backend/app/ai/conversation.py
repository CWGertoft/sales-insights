"""Authenticated conversation orchestration and server-owned answer formatting."""

import re
import secrets
from calendar import monthrange
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.context import (
    ConversationContext,
    compact_result,
    is_presentation_followup,
    read_context,
    sign_context,
)
from app.ai.followups import suggested_followups
from app.ai.gemini import interpret_question
from app.ai.insights.engine import generate_business_insights_with_status
from app.ai.responses import (
    as_chart_type,
    blocks_for_result,
    requested_chart,
    wants_table,
)
from app.ai.tools.sales import ToolCall, execute_tool
from app.core.security import AuthContext, allowed_brands
from app.db.models import Brand, Product, Store, User
from app.schemas.ai import (
    AnalysisResult,
    AnomaliesResult,
    AppliedScope,
    ComparisonResult,
    MetricsResult,
    QuestionRequest,
    QuestionResponse,
    SalesDataResult,
    SalesSummary,
    SalesSummaryArguments,
)
from app.schemas.charts import TextBlock, VisualizationResult
from app.schemas.dashboard import DashboardFilters
from app.schemas.insights import InsightBlock
from app.services.dashboard import get_options, validate_filters
from app.services.kpis import validate_kpi_ids

_FILTER_FIELDS = ("brand_id", "product_id", "store_id", "region")
_INTERPRETATION_FALLBACK = (
    "Gemini interpretation is unavailable. These recommendations use verified "
    "sales results. Ask again to retry the interpretation."
)
_DATE_REFERENCE = re.compile(
    r"\b(?:Q[1-4]|20\d{2}|january|february|march|april|may|june|july|"
    r"august|september|october|november|december|today|yesterday|last month|"
    r"last quarter|this month|this quarter)\b",
    re.I,
)
_ALL_ENTITIES = re.compile(
    r"\ball (?:my |our |your |the |authorized |assigned )?"
    r"(brands|products|stores|regions)\b",
    re.I,
)


def _is_contextual_followup(question: str) -> bool:
    return bool(
        re.search(r"\bwhat about\b", question, re.I)
        or re.search(
            r"\b(it|that|those|this|these|same|previous|earlier|above)\b",
            question,
            re.I,
        )
        or re.search(
            r"\bthe (decline|drop|increase|change|analysis|results?|findings?)\b",
            question,
            re.I,
        )
        or _is_recommendation_followup(question)
    )


def _is_recommendation_followup(question: str) -> bool:
    return bool(
        re.search(
            r"\b(what should|what do we do|recommend\w*|next steps?|focus on next)\b",
            question,
            re.I,
        )
    ) and not bool(re.search(r"\b(which|compare|how much|show)\b", question, re.I))


def _inherit_scope(
    call: ToolCall,
    context: ConversationContext,
    question: str,
    mentioned_brand_ids: set[str],
    mentioned_product_ids: set[str],
    mentioned_store_ids: set[str],
    mentioned_regions: set[str],
    product_changes_brand: bool,
) -> ToolCall | None:
    if context.ambiguous_scope:
        return None
    updates: dict[str, object] = {}
    if not _DATE_REFERENCE.search(question):
        updates.update(start_date=context.start_date, end_date=context.end_date)
    explicit = {
        "brand_id": mentioned_brand_ids,
        "product_id": mentioned_product_ids,
        "store_id": mentioned_store_ids,
        "region": mentioned_regions,
    }
    brand_changed = bool(
        mentioned_brand_ids and mentioned_brand_ids != {context.filters.get("brand_id")}
    )
    reset_dimensions = {match.lower() for match in _ALL_ENTITIES.findall(question)}
    for field in _FILTER_FIELDS:
        value = context.filters.get(field)
        # A new explicit entity must not be intersected with an incompatible
        # inherited parent. Authorization is still checked on the fresh query.
        if (
            (field == "product_id" and brand_changed)
            or (
                field == "brand_id"
                and product_changes_brand
                and not mentioned_brand_ids
            )
            or (field == "store_id" and mentioned_regions)
            or (field == "region" and mentioned_store_ids and not mentioned_regions)
        ):
            value = None
        if (
            field.removesuffix("_id") + "s" in reset_dimensions
            or (field == "product_id" and "brands" in reset_dimensions)
            or (field == "store_id" and "regions" in reset_dimensions)
        ):
            value = None
        if field not in type(call.arguments).model_fields:
            if value is not None:
                return None  # This tool cannot preserve the previous filter.
            continue
        if not explicit.get(field):
            updates[field] = value
        else:
            # Explicit question scope is enforced below, after stale model or
            # inherited scalar filters have been removed.
            updates[field] = None
    if call.name == "compare_performance":
        updates["entity_ids"] = None
    if context.entity_ids:
        dimension = context.entity_dimension
        explicit_replacement = (
            explicit.get(f"{dimension}_id")
            or f"{dimension}s" in reset_dimensions
            or (
                dimension == "product"
                and (mentioned_brand_ids or "brands" in reset_dimensions)
            )
        )
        if not explicit_replacement:
            if (
                call.name != "compare_performance"
                or call.arguments.dimension != dimension
            ):
                return None  # Existing tools cannot filter another dimension by a list.
            updates["entity_ids"] = context.entity_ids
    if call.name == "compare_performance" and re.search(
        rf"\bthose {call.arguments.dimension}s\b", question, re.I
    ):
        visual = context.visual
        if not visual or visual.group_by != call.arguments.dimension:
            return None
        identifiers = [point.key for point in visual.points if point.key != "other"]
        if not identifiers or len(identifiers) > 10:
            return None
        updates["entity_ids"] = identifiers
    return ToolCall(call.name, call.arguments.model_copy(update=updates))


def _context_from_results(
    calls: list[ToolCall],
    results: list[AnalysisResult | SalesSummary],
    visual: VisualizationResult | None,
) -> ConversationContext:
    first = calls[0].arguments
    scopes = [
        (
            call.arguments.start_date,
            call.arguments.end_date,
            tuple(
                (field, getattr(call.arguments, field, None))
                for field in _FILTER_FIELDS
            ),
            tuple(getattr(call.arguments, "entity_ids", None) or []),
        )
        for call in calls
    ]
    return ConversationContext(
        start_date=first.start_date,
        end_date=first.end_date,
        filters={
            field: value
            for field in _FILTER_FIELDS
            if (value := getattr(first, field, None)) is not None
        },
        brands=sorted(
            {
                brand
                for result in results
                for brand in (
                    result.current.brands
                    if isinstance(result, MetricsResult)
                    else result.brands
                )
            }
        ),
        results=[compact_result(result) for result in results[:2]],
        visual=visual if visual and len(visual.points) <= 100 else None,
        ambiguous_scope=len(set(scopes)) > 1,
        entity_dimension=(
            first.dimension
            if calls[0].name == "compare_performance" and first.entity_ids
            else None
        ),
        entity_ids=(
            first.entity_ids or [] if calls[0].name == "compare_performance" else []
        ),
    )


def _check_region_scope(call: ToolCall, mentioned_regions: set[str]) -> ToolCall:
    if not mentioned_regions:
        return call
    if len(mentioned_regions) != 1 or "region" not in type(call.arguments).model_fields:
        raise HTTPException(
            status_code=502, detail="Gemini chose a tool without the requested region."
        )
    region = next(iter(mentioned_regions))
    if call.arguments.region not in (None, region):
        raise HTTPException(
            status_code=502, detail="Gemini returned a mismatched region."
        )
    return ToolCall(call.name, call.arguments.model_copy(update={"region": region}))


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


def validate_explicit_period(question: str, arguments: SalesSummaryArguments) -> None:
    quarters = re.findall(r"\bQ([1-4])\s+(20\d{2})\b", question, re.IGNORECASE)
    explicit: tuple[date, date] | None = None
    if len(quarters) == 1:
        quarter, year = map(int, quarters[0])
        first_month = (quarter - 1) * 3 + 1
        last_month = first_month + 2
        explicit = (
            date(year, first_month, 1),
            date(year, last_month, monthrange(year, last_month)[1]),
        )
    elif not quarters:
        iso_dates = re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", question)
        if len(iso_dates) == 2:
            try:
                explicit = (
                    date.fromisoformat(iso_dates[0]),
                    date.fromisoformat(iso_dates[1]),
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=422, detail="Invalid date in question"
                ) from exc
        elif not iso_dates:
            months = re.findall(
                r"\b(january|february|march|april|may|june|july|august|"
                r"september|october|november|december)\b",
                question,
                re.I,
            )
            month_year = re.findall(
                r"\b(january|february|march|april|may|june|july|august|"
                r"september|october|november|december)\s+(20\d{2})\b",
                question,
                re.I,
            )
            if len(months) == len(month_year) == 1:
                month = (
                    "january",
                    "february",
                    "march",
                    "april",
                    "may",
                    "june",
                    "july",
                    "august",
                    "september",
                    "october",
                    "november",
                    "december",
                ).index(month_year[0][0].lower()) + 1
                year = int(month_year[0][1])
                explicit = (
                    date(year, month, 1),
                    date(year, month, monthrange(year, month)[1]),
                )
    if explicit and (arguments.start_date, arguments.end_date) != explicit:
        raise HTTPException(
            status_code=502,
            detail="Gemini returned a mismatched date range. Please retry.",
        )


def validate_requested_dimensions(question: str, calls: list[ToolCall]) -> None:
    if not re.search(r"\b(which|by)\b", question, re.I):
        return
    dimensions = {
        dimension
        for dimension in ("product", "store", "brand")
        if re.search(rf"\b{dimension}s?\b", question, re.I)
    }
    if len(dimensions) != 1:
        return
    requested = next(iter(dimensions))
    actual = [
        (
            call.arguments.dimension
            if call.name in ("compare_performance", "detect_anomalies")
            else getattr(call.arguments, "group_by", "none")
        )
        for call in calls
    ]
    if requested not in actual or any(
        dimension not in (requested, "none", "period") for dimension in actual
    ):
        raise HTTPException(
            status_code=502,
            detail="Gemini selected the wrong analytical breakdown. Please retry.",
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
    call: ToolCall,
    mentioned_ids: set[str],
    authorized_ids: set[str],
    brand_count: int,
    inherited_brand_id: str | None = None,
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
    elif (
        arguments.brand_id is not None
        and brand_count > 1
        and arguments.brand_id != inherited_brand_id
    ):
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
            f"{result.units_sold} units from {period}. "
            f"Recorded order lines: {result.transaction_count}."
            + (
                f" Stores with recorded sales: {len(result.rows)}."
                if result.group_by == "store"
                else ""
            )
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


def _answer_question(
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
    for company in db.scalars(select(User.company).distinct()):
        short_name = re.sub(r"\s+(?:AB|Ltd|Inc|LLC)$", "", company, flags=re.I)
        if company != auth.user.company and re.search(
            rf"(?<!\w){re.escape(short_name)}(?:\s+AB)?(?!\w)",
            body.question,
            re.I,
        ):
            raise HTTPException(status_code=403, detail="Company is not authorized")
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
    mentioned_regions = _mentioned_catalog(
        body.question, [(region, region) for region in options.regions]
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
    catalog_matches.extend(f"region: {region}" for region in sorted(mentioned_regions))
    catalog_hints = ", ".join(catalog_matches)

    context = (
        read_context(body.context_token, auth.session.token_hash, authorized_ids)
        if body.context_token
        else None
    )
    if body.kpi_context:
        scope = body.kpi_context
        if not secrets.compare_digest(scope.session_binding, auth.session.csrf_token):
            raise HTTPException(
                status_code=422,
                detail="KPI context expired. Open Explain with AI again.",
            )
        validate_kpi_ids([scope.kpi_id])
        expected_comparison = (
            "preceding_equal_length" if scope.kpi_id == "revenue_growth" else None
        )
        if scope.comparison != expected_comparison:
            raise HTTPException(
                status_code=422, detail="Invalid KPI comparison definition"
            )
        filters = scope.model_dump(include={"start_date", "end_date", *_FILTER_FIELDS})
        validate_filters(db, auth.user.user_id, DashboardFilters(**filters))
        context = ConversationContext(
            start_date=scope.start_date,
            end_date=scope.end_date,
            filters={
                field: filters[field] for field in _FILTER_FIELDS if filters[field]
            },
            brands=[
                brand.brand_name
                for brand in authorized_brands
                if scope.brand_id is None or scope.brand_id == brand.brand_id
            ],
            results=[],
        )
    if (
        not context
        and not _DATE_REFERENCE.search(body.question)
        and re.search(
            r"\b(it|that|those|same|previous|earlier|above|what about)\b|"
            r"\bthe (decline|results?|analysis|findings?)\b",
            body.question,
            re.I,
        )
    ):
        return QuestionResponse(
            status="unsupported",
            answer=(
                "I do not have a previous analysis for that reference. "
                "Please name the period and sales scope."
            ),
        )
    if context and (
        set(context.brands) - {brand.brand_name for brand in authorized_brands}
        or (
            context.filters.get("brand_id") is not None
            and context.filters["brand_id"] not in authorized_ids
        )
        or (
            context.filters.get("product_id") is not None
            and context.filters["product_id"] not in allowed_products
        )
        or (
            context.filters.get("store_id") is not None
            and context.filters["store_id"] not in allowed_stores
        )
        or (
            context.filters.get("region") is not None
            and context.filters["region"] not in options.regions
        )
    ):
        raise HTTPException(status_code=403, detail="Brand is not authorized")
    # Reuse evidence only when the question keeps its reporting scope. An
    # explicit new entity or period needs a fresh authorized calculation.
    scope_changed = bool(
        context
        and (
            _DATE_REFERENCE.search(body.question)
            or _ALL_ENTITIES.search(body.question)
            or any(
                mentioned and mentioned != {context.filters.get(field)}
                for field, mentioned in (
                    ("brand_id", mentioned_ids),
                    ("product_id", mentioned_products),
                    ("store_id", mentioned_stores),
                    ("region", mentioned_regions),
                )
            )
        )
    )
    if (
        context
        and not scope_changed
        and is_presentation_followup(body.question)
        and context.visual
    ):
        target = requested_chart(body.question) or (
            "table" if wants_table(body.question) else None
        )
        if (
            target == "bar"
            and context.visual.group_by in ("day", "month")
            and not re.search(r"\bbar\b", body.question, re.I)
        ):
            target = "line"
        reused = as_chart_type(context.visual, target) if target else None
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
                    context.model_copy(update={"visual": reused}),
                    auth.session.token_hash,
                    authorized_ids,
                ),
            )

    contextual = bool(
        context and (body.kpi_context or _is_contextual_followup(body.question))
    )
    if contextual and context.ambiguous_scope:
        return QuestionResponse(
            status="unsupported",
            answer=(
                "Which previous period and filters do you mean? Please specify them."
            ),
            context_token=body.context_token,
        )
    if (
        contextual
        and not body.kpi_context
        and not scope_changed
        and _is_recommendation_followup(body.question)
    ):
        if not context.results:
            return QuestionResponse(
                status="unsupported",
                answer=(
                    "Please run a sales analysis first so recommendations "
                    "have evidence."
                ),
            )
        insights, degraded = generate_business_insights_with_status(
            body.question, auth.user, context.results
        )
        if not insights:
            return QuestionResponse(
                status="empty",
                answer=(
                    "The previous analysis has insufficient recorded sales "
                    "for a supported recommendation."
                ),
                context_token=body.context_token,
            )
        return QuestionResponse(
            status="answered",
            answer="Based on the previous verified sales analysis:",
            blocks=[
                TextBlock(content="Based on the previous verified sales analysis:"),
                *([TextBlock(content=_INTERPRETATION_FALLBACK)] if degraded else []),
                InsightBlock(insights=insights),
            ],
            context_token=body.context_token,
        )

    calls = interpret_question(
        body.question,
        authorized_brands,
        catalog_hints,
        _latest_complete_quarter(options.max_date),
        (context.start_date, context.end_date) if contextual else None,
        context if contextual else None,
    )
    if not calls:
        return QuestionResponse(
            status="unsupported",
            answer=(
                "Please ask about recorded sales for a date range using a "
                "supported metric or comparison."
            ),
        )
    validate_requested_dimensions(body.question, calls)
    answers = []
    analyses = []
    summary = None
    empty_results = []
    blocks = []
    latest_visual = None
    insight_results: list[AnalysisResult | SalesSummary] = []
    executed_calls: list[ToolCall] = []
    seen_calls: set[tuple[str, str]] = set()
    for original_call in calls:
        if contextual:
            inherited = _inherit_scope(
                original_call,
                context,
                body.question,
                mentioned_ids,
                mentioned_products,
                mentioned_stores,
                mentioned_regions,
                any(
                    product.product_id in mentioned_products
                    and product.brand_id != context.filters.get("brand_id")
                    for product in products
                ),
            )
            if inherited is None:
                return QuestionResponse(
                    status="unsupported",
                    answer=(
                        "I cannot safely apply the previous filters to this analysis. "
                        "Please restate the period and filters."
                    ),
                    context_token=body.context_token,
                )
            original_call = inherited
        validate_explicit_period(body.question, original_call.arguments)
        call = _check_brand_scope(
            original_call,
            mentioned_ids,
            authorized_ids,
            len(authorized_brands),
            context.filters.get("brand_id") if contextual else None,
        )
        if call is None:
            return QuestionResponse(
                status="unsupported",
                answer="Please name the brand, or ask about all your assigned brands.",
            )
        call = _check_entity_scope(call, "product", mentioned_products)
        call = _check_entity_scope(call, "store", mentioned_stores)
        call = _check_region_scope(call, mentioned_regions)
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
        identity = (call.name, call.arguments.model_dump_json())
        if identity in seen_calls:
            continue
        seen_calls.add(identity)
        result = execute_tool(db, auth.user.user_id, call)
        executed_calls.append(call)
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
    insights, degraded = generate_business_insights_with_status(
        body.question, auth.user, insight_results
    )
    if insights:
        if degraded:
            blocks.append(TextBlock(content=_INTERPRETATION_FALLBACK))
        blocks.append(InsightBlock(insights=insights))
    return QuestionResponse(
        status="empty" if all(empty_results) else "answered",
        answer="\n\n".join(answers),
        summary=summary,
        analysis=analyses[0] if analyses else None,
        analyses=analyses,
        blocks=blocks,
        context_token=sign_context(
            _context_from_results(executed_calls, insight_results, latest_visual),
            auth.session.token_hash,
            authorized_ids,
        ),
    )


def answer_question(
    body: QuestionRequest, auth: AuthContext, db: Session
) -> QuestionResponse:
    response = _answer_question(body, auth, db)
    if response.status != "answered" or not response.context_token:
        return response
    authorized_ids = {brand.brand_id for brand in allowed_brands(db, auth.user.user_id)}
    context = read_context(
        response.context_token, auth.session.token_hash, authorized_ids
    )
    if context.ambiguous_scope:
        return response
    previous = None
    for result in context.results:
        if isinstance(result, MetricsResult):
            previous = (result.previous.start_date, result.previous.end_date)
        elif isinstance(result, (ComparisonResult, AnomaliesResult)):
            previous = (result.previous_start_date, result.previous_end_date)
    response.applied_scope = AppliedScope(
        start_date=context.start_date,
        end_date=context.end_date,
        filters=context.filters,
        brands=context.brands,
        previous_start_date=previous[0] if previous else None,
        previous_end_date=previous[1] if previous else None,
    )
    response.suggested_followups = suggested_followups(
        context, body.question, auth.user.role
    )
    return response
