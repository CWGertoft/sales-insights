"""Compatibility adapter for the original Gemini sales summary tool."""

from sqlalchemy.orm import Session

from app.schemas.ai import SalesDataArguments, SalesSummary, SalesSummaryArguments
from app.services.analytics import get_sales_data


def get_sales_summary(
    db: Session, user_id: str, arguments: SalesSummaryArguments
) -> tuple[SalesSummary, bool]:
    data = get_sales_data(db, user_id, SalesDataArguments(**arguments.model_dump()))
    return (
        SalesSummary(
            start_date=data.start_date,
            end_date=data.end_date,
            brands=data.brands,
            revenue_sek=data.revenue_sek,
            units_sold=data.units_sold,
        ),
        data.transaction_count == 0,
    )
