"""Deterministic dashboard calculations over session-authorized order rows."""

from datetime import date, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import Select, and_, func, select
from sqlalchemy.orm import Session

from app.core.security import allowed_brands
from app.db.models import Brand, OrderLine, Product, Store, UserBrandAccess
from app.schemas.dashboard import (
    BrandOption,
    ComparisonResult,
    DashboardFilters,
    DashboardOptions,
    DashboardOverview,
    Metrics,
    ProductOption,
    ProductResult,
    StoreOption,
    StoreResult,
    TrendPoint,
)
from app.services.kpis import build_kpi_cards, get_preferences

# Reporting coverage of the supplied, fixed case dataset (data/dataset/DATA.md).
# A brand without a transaction on the final day still has a complete Q2.
DATASET_START_DATE = date(2025, 1, 1)
DATASET_END_DATE = date(2026, 6, 30)


def money(value: Decimal | int | None) -> str:
    return f"{Decimal(value or 0):.2f}"


def authorized_orders(
    user_id: str,
    filters: DashboardFilters,
    *columns: object,
    start_date: date | None = None,
    end_date: date | None = None,
) -> Select:
    """Every aggregate joins current user-brand membership in SQL."""
    statement = (
        select(*columns)
        .select_from(OrderLine)
        .join(Product, Product.product_id == OrderLine.product_id)
        .join(Brand, Brand.brand_id == Product.brand_id)
        .join(Store, Store.store_id == OrderLine.store_id)
        .join(
            UserBrandAccess,
            and_(
                UserBrandAccess.brand_id == Product.brand_id,
                UserBrandAccess.user_id == user_id,
            ),
        )
    )
    if start_date is not None:
        statement = statement.where(OrderLine.order_date >= start_date)
    if end_date is not None:
        # Public end_date is inclusive; all SQL uses a half-open interval.
        statement = statement.where(OrderLine.order_date < end_date + timedelta(days=1))
    if filters.brand_id:
        statement = statement.where(Product.brand_id == filters.brand_id)
    if filters.product_id:
        statement = statement.where(Product.product_id == filters.product_id)
    if filters.store_id:
        statement = statement.where(Store.store_id == filters.store_id)
    if filters.region:
        statement = statement.where(Store.region == filters.region)
    return statement


def get_options(
    db: Session, user_id: str, brand_id: str | None = None
) -> DashboardOptions:
    brands = allowed_brands(db, user_id)
    if brand_id is not None and brand_id not in {brand.brand_id for brand in brands}:
        raise HTTPException(status_code=404, detail="Brand not found")

    products_query = (
        select(Product, Brand.brand_name)
        .join(Brand, Brand.brand_id == Product.brand_id)
        .join(
            UserBrandAccess,
            and_(
                UserBrandAccess.brand_id == Product.brand_id,
                UserBrandAccess.user_id == user_id,
            ),
        )
        .order_by(Product.product_name, Product.product_id)
    )
    if brand_id:
        products_query = products_query.where(Product.brand_id == brand_id)
    products = [
        ProductOption(
            product_id=product.product_id,
            product_name=product.product_name,
            brand_id=product.brand_id,
            brand_name=brand_name,
        )
        for product, brand_name in db.execute(products_query)
    ]

    # Store options have recorded sales in the authorized brand scope. They are
    # independent of product/date so zero-sale comparison bars remain selectable.
    store_query = (
        select(Store)
        .join(OrderLine, OrderLine.store_id == Store.store_id)
        .join(Product, Product.product_id == OrderLine.product_id)
        .join(
            UserBrandAccess,
            and_(
                UserBrandAccess.brand_id == Product.brand_id,
                UserBrandAccess.user_id == user_id,
            ),
        )
        .distinct()
        .order_by(Store.store_name, Store.store_id)
    )
    if brand_id:
        store_query = store_query.where(Product.brand_id == brand_id)
    stores = [
        StoreOption.model_validate(store, from_attributes=True)
        for store in db.scalars(store_query)
    ]

    bounds_query = (
        select(func.min(OrderLine.order_date), func.max(OrderLine.order_date))
        .select_from(OrderLine)
        .join(Product, Product.product_id == OrderLine.product_id)
        .join(
            UserBrandAccess,
            and_(
                UserBrandAccess.brand_id == Product.brand_id,
                UserBrandAccess.user_id == user_id,
            ),
        )
    )
    if brand_id:
        bounds_query = bounds_query.where(Product.brand_id == brand_id)
    min_date, max_date = db.execute(bounds_query).one()
    return DashboardOptions(
        brands=[
            BrandOption.model_validate(brand, from_attributes=True) for brand in brands
        ],
        products=products,
        stores=stores,
        regions=sorted({store.region for store in stores}),
        min_date=min(min_date, DATASET_START_DATE) if min_date else None,
        max_date=max(max_date, DATASET_END_DATE) if max_date else None,
    )


def validate_filters(
    db: Session, user_id: str, filters: DashboardFilters
) -> DashboardOptions:
    options = get_options(db, user_id, filters.brand_id)
    products = {product.product_id for product in options.products}
    stores = {store.store_id: store for store in options.stores}
    if filters.product_id and filters.product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")
    if filters.store_id and filters.store_id not in stores:
        raise HTTPException(status_code=404, detail="Store not found")
    if filters.region and filters.region not in options.regions:
        raise HTTPException(status_code=422, detail="Invalid region")
    if (
        filters.store_id
        and filters.region
        and stores[filters.store_id].region != filters.region
    ):
        raise HTTPException(
            status_code=422, detail="Store is outside the selected region"
        )
    return options


def get_comparison_stores(
    db: Session, user_id: str, filters: DashboardFilters
) -> list[StoreOption]:
    """Stores with recorded product sales in this authorized, inclusive period."""
    if not filters.product_id:
        raise HTTPException(status_code=422, detail="Select a comparison product")
    validate_filters(db, user_id, filters)
    statement = (
        authorized_orders(
            user_id,
            filters,
            Store,
            start_date=filters.start_date,
            end_date=filters.end_date,
        )
        .distinct()
        .order_by(Store.store_name, Store.store_id)
    )
    return [
        StoreOption.model_validate(store, from_attributes=True)
        for store in db.scalars(statement)
    ]


def _totals(
    db: Session, user_id: str, filters: DashboardFilters, start: date, end: date
):
    return db.execute(
        authorized_orders(
            user_id,
            filters,
            func.count(OrderLine.order_line_id),
            func.coalesce(func.sum(OrderLine.line_total_sek), 0),
            func.coalesce(func.sum(OrderLine.quantity), 0),
            func.count(func.distinct(OrderLine.store_id)),
            start_date=start,
            end_date=end,
        )
    ).one()


def _period_start(day: date, granularity: str) -> date:
    if granularity == "day":
        return day
    if granularity == "month":
        return date(day.year, day.month, 1)
    return date(day.year, ((day.month - 1) // 3) * 3 + 1, 1)


def _next_period(day: date, granularity: str) -> date:
    if granularity == "day":
        return day + timedelta(days=1)
    months = 1 if granularity == "month" else 3
    month_index = day.year * 12 + day.month - 1 + months
    return date(month_index // 12, month_index % 12 + 1, 1)


def get_overview(
    db: Session,
    user_id: str,
    filters: DashboardFilters,
    comparison_product_id: str | None = None,
    comparison_store_ids: list[str] | None = None,
) -> DashboardOverview:
    options = validate_filters(db, user_id, filters)
    products = {product.product_id: product for product in options.products}
    stores = {store.store_id: store for store in options.stores}
    selected_store_ids = comparison_store_ids or []
    if comparison_product_id is not None:
        if comparison_product_id not in products:
            raise HTTPException(status_code=404, detail="Product not found")
        if filters.product_id and comparison_product_id != filters.product_id:
            raise HTTPException(
                status_code=422, detail="Comparison product conflicts with filter"
            )
        if len(selected_store_ids) < 2 or len(selected_store_ids) != len(
            set(selected_store_ids)
        ):
            raise HTTPException(
                status_code=422, detail="Select two or more distinct stores"
            )
        if any(store_id not in stores for store_id in selected_store_ids):
            raise HTTPException(status_code=404, detail="Store not found")
        if filters.region and any(
            stores[store_id].region != filters.region for store_id in selected_store_ids
        ):
            raise HTTPException(
                status_code=422,
                detail="Comparison store is outside the selected region",
            )
    elif selected_store_ids:
        raise HTTPException(status_code=422, detail="Select a comparison product")

    days = (filters.end_date - filters.start_date).days + 1
    previous_start = filters.start_date - timedelta(days=days)
    previous_end = filters.start_date - timedelta(days=1)
    count, revenue, units, active_stores = _totals(
        db, user_id, filters, filters.start_date, filters.end_date
    )
    _, previous_revenue, _, _ = _totals(
        db, user_id, filters, previous_start, previous_end
    )
    revenue = Decimal(revenue)
    previous_revenue = Decimal(previous_revenue)
    change = revenue - previous_revenue
    change_percent = (
        f"{(change / previous_revenue * 100):.1f}" if previous_revenue != 0 else None
    )

    span = (filters.end_date - filters.start_date).days
    granularity = "day" if span <= 62 else "month" if span <= 540 else "quarter"
    daily_rows = db.execute(
        authorized_orders(
            user_id,
            filters,
            OrderLine.order_date,
            func.sum(OrderLine.line_total_sek),
            start_date=filters.start_date,
            end_date=filters.end_date,
        ).group_by(OrderLine.order_date)
    )
    grouped: dict[date, Decimal] = {}
    for order_date, amount in daily_rows:
        key = _period_start(order_date, granularity)
        grouped[key] = grouped.get(key, Decimal(0)) + Decimal(amount)
    trend: list[TrendPoint] = []
    cursor = _period_start(filters.start_date, granularity)
    while cursor <= filters.end_date:
        trend.append(
            TrendPoint(period_start=cursor, revenue_sek=money(grouped.get(cursor)))
        )
        cursor = _next_period(cursor, granularity)

    top_rows = db.execute(
        authorized_orders(
            user_id,
            filters,
            Product.product_id,
            Product.product_name,
            Product.brand_id,
            Brand.brand_name,
            func.sum(OrderLine.line_total_sek).label("revenue"),
            func.sum(OrderLine.quantity),
            start_date=filters.start_date,
            end_date=filters.end_date,
        )
        .group_by(
            Product.product_id, Product.product_name, Product.brand_id, Brand.brand_name
        )
        .order_by(
            func.sum(OrderLine.line_total_sek).desc(),
            Product.product_name,
            Product.product_id,
        )
        .limit(5)
    )
    top_products = [
        ProductResult(
            product_id=product_id,
            product_name=product_name,
            brand_id=brand_id,
            brand_name=brand_name,
            revenue_sek=money(amount),
            units_sold=int(product_units),
        )
        for (
            product_id,
            product_name,
            brand_id,
            brand_name,
            amount,
            product_units,
        ) in top_rows
    ]

    store_rows = db.execute(
        authorized_orders(
            user_id,
            filters,
            Store.store_id,
            Store.store_name,
            Store.city,
            Store.region,
            func.sum(OrderLine.line_total_sek),
            func.sum(OrderLine.quantity),
            start_date=filters.start_date,
            end_date=filters.end_date,
        )
        .group_by(Store.store_id, Store.store_name, Store.city, Store.region)
        .order_by(func.sum(OrderLine.line_total_sek).desc(), Store.store_name)
    )
    store_results = [
        StoreResult(
            store_id=store_id,
            store_name=store_name,
            city=city,
            region=region,
            revenue_sek=money(amount),
            units_sold=int(store_units),
        )
        for store_id, store_name, city, region, amount, store_units in store_rows
    ]

    comparison: list[ComparisonResult] = []
    if comparison_product_id:
        # The explicit comparison store selection replaces the global store filter.
        # Region, brand, product and period still constrain every compared row.
        comparison_filters = filters.model_copy(
            update={"product_id": comparison_product_id, "store_id": None}
        )
        comparison_rows = db.execute(
            authorized_orders(
                user_id,
                comparison_filters,
                Store.store_id,
                func.sum(OrderLine.line_total_sek),
                func.sum(OrderLine.quantity),
                start_date=filters.start_date,
                end_date=filters.end_date,
            )
            .where(Store.store_id.in_(selected_store_ids))
            .group_by(Store.store_id)
        )
        amounts = {
            store_id: (amount, product_units)
            for store_id, amount, product_units in comparison_rows
        }
        comparison = [
            ComparisonResult(
                **stores[store_id].model_dump(),
                revenue_sek=money(amounts.get(store_id, (0, 0))[0]),
                units_sold=int(amounts.get(store_id, (0, 0))[1]),
            )
            for store_id in selected_store_ids
        ]

    metrics = Metrics(
        revenue_sek=money(revenue),
        previous_revenue_sek=money(previous_revenue),
        revenue_change_sek=money(change),
        revenue_change_percent=change_percent,
        units_sold=int(units),
        active_stores=int(active_stores),
        transaction_count=int(count),
    )
    selected_kpis = get_preferences(db, user_id).selected
    return DashboardOverview(
        start_date=filters.start_date,
        end_date=filters.end_date,
        previous_start_date=previous_start,
        previous_end_date=previous_end,
        trend_granularity=granularity,
        metrics=metrics,
        kpis=build_kpi_cards(selected_kpis, metrics, top_products, store_results),
        trend=trend,
        top_products=top_products,
        stores=store_results,
        comparison_product=products.get(comparison_product_id),
        comparison=comparison,
    )
