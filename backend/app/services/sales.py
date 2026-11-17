"""Deterministic, session-scoped sales calculations."""

from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.security import allowed_brands
from app.db.models import OrderLine, Product, UserBrandAccess
from app.schemas.ai import SalesSummary, SalesSummaryArguments


def get_sales_summary(
    db: Session, user_id: str, arguments: SalesSummaryArguments
) -> tuple[SalesSummary, bool]:
    brands = allowed_brands(db, user_id)
    if arguments.brand_id is not None:
        brands = [brand for brand in brands if brand.brand_id == arguments.brand_id]
        if not brands:
            raise HTTPException(status_code=403, detail="Brand is not authorized")

    brand_ids = [brand.brand_id for brand in brands]
    if not brand_ids:
        return (
            SalesSummary(
                start_date=arguments.start_date,
                end_date=arguments.end_date,
                brands=[],
                revenue_sek="0.00",
                units_sold=0,
            ),
            True,
        )

    # Membership is checked in SQL as well as above so no query path can aggregate
    # an order outside this authenticated user's current database permissions.
    statement = (
        select(
            func.count(OrderLine.order_line_id),
            func.coalesce(func.sum(OrderLine.line_total_sek), 0),
            func.coalesce(func.sum(OrderLine.quantity), 0),
        )
        .select_from(OrderLine)
        .join(Product, OrderLine.product_id == Product.product_id)
        .join(
            UserBrandAccess,
            and_(
                UserBrandAccess.brand_id == Product.brand_id,
                UserBrandAccess.user_id == user_id,
            ),
        )
        .where(OrderLine.order_date.between(arguments.start_date, arguments.end_date))
    )
    if arguments.brand_id is not None:
        statement = statement.where(Product.brand_id == arguments.brand_id)

    count, revenue, units = db.execute(statement).one()
    summary = SalesSummary(
        start_date=arguments.start_date,
        end_date=arguments.end_date,
        brands=[brand.brand_name for brand in brands],
        revenue_sek=f"{Decimal(revenue):.2f}",
        units_sold=int(units),
    )
    return summary, count == 0
