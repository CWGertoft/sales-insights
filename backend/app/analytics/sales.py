"""Read-only, session-scoped aggregates used by Gemini's analytical tools."""

from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import allowed_brands
from app.db.models import Brand, OrderLine, Product, Store
from app.schemas.ai import (
    AnomaliesResult,
    AnomalyArguments,
    AnomalyFlag,
    ComparisonArguments,
    ComparisonResult,
    MetricRow,
    MetricsArguments,
    MetricsResult,
    PerformanceRow,
    SalesDataArguments,
    SalesDataResult,
    SalesRow,
    VisualizationArguments,
)
from app.schemas.charts import VisualizationPoint, VisualizationResult
from app.schemas.dashboard import BrandOption, DashboardFilters, DashboardOptions
from app.services.dashboard import (
    authorized_orders,
    money,
    validate_filters,
)


def _filters(arguments: SalesDataArguments) -> DashboardFilters:
    return DashboardFilters(
        start_date=arguments.start_date,
        end_date=arguments.end_date,
        brand_id=arguments.brand_id,
        product_id=arguments.product_id,
        store_id=arguments.store_id,
        region=arguments.region,
    )


def _scope(brands: list[Brand] | list[BrandOption], brand_id: str | None) -> list[str]:
    return [
        brand.brand_name
        for brand in brands
        if brand_id is None or brand.brand_id == brand_id
    ]


def _group_columns(group_by: str) -> tuple[object, object]:
    columns = {
        "product": (Product.product_id, Product.product_name),
        "brand": (Brand.brand_id, Brand.brand_name),
        "store": (Store.store_id, Store.store_name),
    }
    return columns[group_by]


def get_sales_data(
    db: Session,
    user_id: str,
    arguments: SalesDataArguments,
    options: DashboardOptions | None = None,
) -> SalesDataResult:
    """Return one authorized aggregate, optionally broken down by a dimension."""
    filters = _filters(arguments)
    if options is None and any(
        (arguments.product_id, arguments.store_id, arguments.region)
    ):
        options = validate_filters(db, user_id, filters)
    brands = options.brands if options is not None else allowed_brands(db, user_id)
    if arguments.brand_id and arguments.brand_id not in {
        brand.brand_id for brand in brands
    }:
        raise HTTPException(status_code=404, detail="Brand not found")
    count, revenue, units = db.execute(
        authorized_orders(
            user_id,
            filters,
            func.count(OrderLine.order_line_id),
            func.coalesce(func.sum(OrderLine.line_total_sek), 0),
            func.coalesce(func.sum(OrderLine.quantity), 0),
            start_date=arguments.start_date,
            end_date=arguments.end_date,
        )
    ).one()
    rows: list[SalesRow] = []
    if arguments.group_by in ("product", "brand", "store"):
        key, label = _group_columns(arguments.group_by)
        grouped = db.execute(
            authorized_orders(
                user_id,
                filters,
                key,
                label,
                func.sum(OrderLine.line_total_sek),
                func.sum(OrderLine.quantity),
                func.count(OrderLine.order_line_id),
                start_date=arguments.start_date,
                end_date=arguments.end_date,
            )
            .group_by(key, label)
            .order_by(func.sum(OrderLine.line_total_sek).desc(), label, key)
        )
        rows = [
            SalesRow(
                key=str(row_key),
                label=str(row_label),
                revenue_sek=money(amount),
                units_sold=int(row_units),
                transaction_count=int(row_count),
            )
            for row_key, row_label, amount, row_units, row_count in grouped
        ]
    elif arguments.group_by in ("day", "month"):
        grouped = db.execute(
            authorized_orders(
                user_id,
                filters,
                OrderLine.order_date,
                func.sum(OrderLine.line_total_sek),
                func.sum(OrderLine.quantity),
                func.count(OrderLine.order_line_id),
                start_date=arguments.start_date,
                end_date=arguments.end_date,
            ).group_by(OrderLine.order_date)
        )
        periods: dict[date, tuple[Decimal, int, int]] = {}
        for day, amount, row_units, row_count in grouped:
            period = (
                day if arguments.group_by == "day" else date(day.year, day.month, 1)
            )
            old_amount, old_units, old_count = periods.get(period, (Decimal(0), 0, 0))
            periods[period] = (
                old_amount + Decimal(amount),
                old_units + int(row_units),
                old_count + int(row_count),
            )
        rows = [
            SalesRow(
                key=period.isoformat(),
                label=period.isoformat(),
                revenue_sek=money(amount),
                units_sold=row_units,
                transaction_count=row_count,
            )
            for period, (amount, row_units, row_count) in sorted(periods.items())
        ]
    active_filters = {
        field: str(value)
        for field in ("brand_id", "product_id", "store_id", "region")
        if (value := getattr(arguments, field)) is not None
    }
    return SalesDataResult(
        start_date=arguments.start_date,
        end_date=arguments.end_date,
        brands=_scope(brands, arguments.brand_id),
        filters=active_filters,
        group_by=arguments.group_by,
        revenue_sek=money(revenue),
        units_sold=int(units),
        transaction_count=int(count),
        rows=rows,
    )


def _previous_dates(start: date, end: date) -> tuple[date, date]:
    days = (end - start).days + 1
    try:
        return start - timedelta(days=days), start - timedelta(days=1)
    except OverflowError as error:
        raise HTTPException(
            status_code=422, detail="No preceding calendar period"
        ) from error


def _previous_arguments(arguments: SalesDataArguments) -> SalesDataArguments:
    start, end = _previous_dates(arguments.start_date, arguments.end_date)
    try:
        return SalesDataArguments.model_validate(
            {**arguments.model_dump(), "start_date": start, "end_date": end}
        )
    except ValidationError as error:
        raise HTTPException(
            status_code=422, detail="No comparable preceding period"
        ) from error


def _percent(numerator: Decimal, denominator: Decimal) -> str | None:
    return f"{numerator / denominator * 100:.1f}" if denominator else None


def calculate_metrics(
    db: Session, user_id: str, arguments: MetricsArguments
) -> MetricsResult:
    options = validate_filters(db, user_id, _filters(arguments))
    current = get_sales_data(db, user_id, arguments, options)
    previous = get_sales_data(db, user_id, _previous_arguments(arguments), options)
    amount = Decimal(current.revenue_sek)
    prior = Decimal(previous.revenue_sek)
    change = amount - prior
    return MetricsResult(
        current=current,
        previous=previous,
        revenue_change_sek=money(change),
        revenue_change_percent=_percent(change, prior),
        revenue_growth_percent=_percent(change, prior),
        average_selling_price_sek=money(amount / current.units_sold)
        if current.units_sold
        else None,
        groups=[
            MetricRow(
                **row.model_dump(),
                contribution_percent=_percent(Decimal(row.revenue_sek), amount),
            )
            for row in current.rows
        ],
    )


def compare_performance(
    db: Session, user_id: str, arguments: ComparisonArguments
) -> ComparisonResult:
    options = validate_filters(db, user_id, _filters(arguments))
    start, end = _previous_dates(arguments.start_date, arguments.end_date)
    dimension = arguments.dimension
    grouping = "none" if dimension == "period" else dimension
    grouped_args = SalesDataArguments.model_validate(
        {
            **arguments.model_dump(exclude={"dimension", "entity_ids", "rank_by"}),
            "group_by": grouping,
        }
    )
    current = get_sales_data(db, user_id, grouped_args, options)
    previous = get_sales_data(db, user_id, _previous_arguments(grouped_args), options)
    if dimension == "period":
        current_rows = [
            SalesRow(
                key="current",
                label=f"{arguments.start_date} to {arguments.end_date}",
                revenue_sek=current.revenue_sek,
                units_sold=current.units_sold,
                transaction_count=current.transaction_count,
            ),
            SalesRow(
                key="previous",
                label=f"{start} to {end}",
                revenue_sek=previous.revenue_sek,
                units_sold=previous.units_sold,
                transaction_count=previous.transaction_count,
            ),
        ]
        prior_rows = {"current": previous, "previous": previous}
    else:
        current_rows = current.rows
        prior_rows = {row.key: row for row in previous.rows}
        present = {row.key for row in current_rows}
        for row in previous.rows:
            if row.key not in present:
                current_rows.append(
                    row.model_copy(
                        update={
                            "revenue_sek": "0.00",
                            "units_sold": 0,
                            "transaction_count": 0,
                        }
                    )
                )
                present.add(row.key)
        if arguments.entity_ids:
            catalog = {
                "product": {
                    item.product_id: item.product_name for item in options.products
                },
                "brand": {item.brand_id: item.brand_name for item in options.brands},
                "store": {item.store_id: item.store_name for item in options.stores},
            }[dimension]
            if any(identifier not in catalog for identifier in arguments.entity_ids):
                raise HTTPException(
                    status_code=404, detail="Comparison entity not found"
                )
            present = {row.key for row in current_rows}
            current_rows.extend(
                SalesRow(
                    key=identifier,
                    label=catalog[identifier],
                    revenue_sek="0.00",
                    units_sold=0,
                    transaction_count=0,
                )
                for identifier in arguments.entity_ids
                if identifier not in present
            )
            current_rows = [
                row for row in current_rows if row.key in arguments.entity_ids
            ]
        current_rows.sort(
            key=lambda row: (-Decimal(row.revenue_sek), row.label, row.key)
        )
    leader = max((Decimal(row.revenue_sek) for row in current_rows), default=Decimal(0))
    total_change = Decimal(current.revenue_sek) - Decimal(previous.revenue_sek)
    results = []
    for rank, row in enumerate(current_rows, 1):
        prior = prior_rows.get(row.key)
        prior_amount = Decimal(prior.revenue_sek) if prior else Decimal(0)
        amount = Decimal(row.revenue_sek)
        change = amount - prior_amount
        results.append(
            PerformanceRow(
                **row.model_dump(),
                previous_revenue_sek=money(prior_amount),
                previous_transaction_count=prior.transaction_count if prior else 0,
                revenue_change_sek=money(change),
                revenue_change_percent=_percent(change, prior_amount),
                difference_from_leader_sek=money(amount - leader),
                difference_from_leader_percent=_percent(amount - leader, leader),
                change_contribution_percent=_percent(change, total_change),
                rank=rank,
            )
        )
    if arguments.rank_by == "decline":
        results = [row for row in results if Decimal(row.revenue_change_sek) < 0]
        results.sort(key=lambda row: (Decimal(row.revenue_change_sek), row.label))
    elif arguments.rank_by == "growth":
        results = [row for row in results if Decimal(row.revenue_change_sek) > 0]
        results.sort(key=lambda row: (-Decimal(row.revenue_change_sek), row.label))
    for rank, row in enumerate(results, 1):
        row.rank = rank
    return ComparisonResult(
        dimension=dimension,
        rank_by=arguments.rank_by,
        start_date=arguments.start_date,
        end_date=arguments.end_date,
        previous_start_date=start,
        previous_end_date=end,
        brands=current.brands,
        filters=current.filters,
        rows=results,
    )


ANOMALY_RULE = (
    "A period change is flagged at 20% or more only with at least 5 order lines "
    "in each period and prior revenue of at least SEK 1000. A product falling "
    "to zero can be flagged when its prior period had 5 lines and the current "
    "scope has at least 10 lines. Product declines are underperforming. "
    "Store gaps require at least 3 "
    "stores with 5 order lines each and a store revenue below half their median."
)


def detect_anomalies(
    db: Session, user_id: str, arguments: AnomalyArguments
) -> AnomaliesResult:
    comparison = compare_performance(
        db,
        user_id,
        ComparisonArguments.model_validate(
            {
                **arguments.model_dump(exclude={"dimension"}),
                "dimension": arguments.dimension,
            }
        ),
    )
    flags = []
    current_lines = sum(row.transaction_count for row in comparison.rows)
    for row in comparison.rows:
        previous = Decimal(row.previous_revenue_sek)
        change = Decimal(row.revenue_change_sek)
        enough_current = row.transaction_count >= 5 or (
            arguments.dimension == "product"
            and row.transaction_count == 0
            and current_lines >= 10
        )
        if (
            previous >= 1000
            and enough_current
            and row.previous_transaction_count >= 5
            and abs(change / previous) >= Decimal("0.20")
        ):
            kind = "increase" if change > 0 else "decline"
            if kind == "decline" and arguments.dimension == "product":
                kind = "underperforming"
            flags.append(
                AnomalyFlag(
                    key=row.key,
                    label=row.label,
                    kind=kind,
                    current_revenue_sek=row.revenue_sek,
                    previous_revenue_sek=row.previous_revenue_sek,
                    change_percent=row.revenue_change_percent,
                    evidence=(
                        f"{row.transaction_count} current and "
                        f"{row.previous_transaction_count} previous order lines; "
                        f"{row.revenue_change_percent}% change against the "
                        "preceding equal-length period."
                    ),
                )
            )
    if arguments.dimension == "store":
        eligible = [row for row in comparison.rows if row.transaction_count >= 5]
        if len(eligible) >= 3:
            typical = Decimal(median(Decimal(row.revenue_sek) for row in eligible))
            if typical > 0:
                for row in eligible:
                    if Decimal(row.revenue_sek) < typical / 2:
                        flags.append(
                            AnomalyFlag(
                                key=row.key,
                                label=row.label,
                                kind="store_gap",
                                current_revenue_sek=row.revenue_sek,
                                previous_revenue_sek=None,
                                change_percent=_percent(
                                    Decimal(row.revenue_sek) - typical, typical
                                ),
                                evidence=(
                                    f"Below half the SEK {money(typical)} median "
                                    f"across {len(eligible)} eligible stores."
                                ),
                            )
                        )
    flags.sort(
        key=lambda flag: (
            flag.kind == "store_gap",
            Decimal(flag.current_revenue_sek)
            if flag.kind == "store_gap"
            else -abs(
                Decimal(flag.current_revenue_sek)
                - Decimal(flag.previous_revenue_sek or "0")
            ),
            flag.label,
        )
    )
    counted_rows = (
        [row for row in comparison.rows if row.key == "current"]
        if arguments.dimension == "period"
        else comparison.rows
    )
    return AnomaliesResult(
        start_date=comparison.start_date,
        end_date=comparison.end_date,
        previous_start_date=comparison.previous_start_date,
        previous_end_date=comparison.previous_end_date,
        brands=comparison.brands,
        current_transaction_count=sum(row.transaction_count for row in counted_rows),
        previous_transaction_count=sum(
            row.previous_transaction_count for row in counted_rows
        ),
        rule=ANOMALY_RULE,
        flags=flags,
    )


def prepare_visualization(
    db: Session, user_id: str, arguments: VisualizationArguments
) -> VisualizationResult:
    data = get_sales_data(db, user_id, arguments)
    rows = data.rows
    if arguments.chart_type == "line":
        if (
            arguments.group_by == "day"
            and (arguments.end_date - arguments.start_date).days > 365
        ):
            raise HTTPException(
                status_code=422, detail="Use month grouping for a longer line chart"
            )
        known = {row.key: row for row in rows}
        filled = []
        cursor = (
            arguments.start_date
            if arguments.group_by == "day"
            else date(arguments.start_date.year, arguments.start_date.month, 1)
        )
        while cursor <= arguments.end_date:
            key = cursor.isoformat()
            filled.append(
                known.get(key)
                or SalesRow(
                    key=key,
                    label=key,
                    revenue_sek="0.00",
                    units_sold=0,
                    transaction_count=0,
                )
            )
            if arguments.group_by == "day":
                cursor += timedelta(days=1)
            else:
                month_index = cursor.year * 12 + cursor.month
                cursor = date(month_index // 12, month_index % 12 + 1, 1)
        rows = filled
    if arguments.chart_type != "line" and arguments.metric == "units_sold":
        rows = sorted(rows, key=lambda row: (-row.units_sold, row.label, row.key))
    limit = 8 if arguments.chart_type == "pie" else 20
    truncated = arguments.chart_type != "line" and len(rows) > limit
    if truncated:
        if arguments.chart_type == "pie":
            kept = rows[: limit - 1]
            other = rows[limit - 1 :]
            rows = [
                *kept,
                SalesRow(
                    key="other",
                    label="Other",
                    revenue_sek=money(sum(Decimal(row.revenue_sek) for row in other)),
                    units_sold=sum(row.units_sold for row in other),
                    transaction_count=sum(row.transaction_count for row in other),
                ),
            ]
        else:
            rows = rows[:limit]
    metric = arguments.metric
    total = Decimal(str(getattr(data, metric)))
    return VisualizationResult(
        chart_type=arguments.chart_type,
        metric=metric,
        group_by=arguments.group_by,
        start_date=data.start_date,
        end_date=data.end_date,
        brands=data.brands,
        filters=data.filters,
        points=[
            VisualizationPoint(
                key=row.key,
                label=row.label,
                value=getattr(row, metric),
                unit="SEK" if metric == "revenue_sek" else "units",
                percentage=(
                    _percent(Decimal(str(getattr(row, metric))), total)
                    if arguments.chart_type == "pie"
                    else None
                ),
            )
            for row in rows
        ],
        total=getattr(data, metric),
        truncated=truncated,
    )
