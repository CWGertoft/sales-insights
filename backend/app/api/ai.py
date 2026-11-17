"""Authenticated natural-language sales endpoint."""

import re
import secrets
from calendar import monthrange
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.gemini import interpret_question
from app.core.security import (
    AuthContext,
    allowed_brands,
    get_auth_context,
    require_local_origin,
)
from app.db.database import get_db
from app.db.models import Brand
from app.schemas.ai import QuestionRequest, QuestionResponse, SalesSummaryArguments
from app.services.sales import get_sales_summary

router = APIRouter()


def mentioned_brands(question: str, db: Session) -> set[str]:
    """Recognize explicit catalog names/IDs before involving the model."""
    mentions = set()
    for brand in db.scalars(select(Brand)):
        for label in (brand.brand_name, brand.brand_id):
            if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", question, re.IGNORECASE):
                mentions.add(brand.brand_id)
    return mentions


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


@router.post("/api/ai/ask", response_model=QuestionResponse)
def ask_question(
    body: QuestionRequest,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    require_local_origin(request)
    if not secrets.compare_digest(
        request.headers.get("x-csrf-token", ""), auth.session.csrf_token
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")
    response.headers["Cache-Control"] = "no-store"

    authorized_brands = allowed_brands(db, auth.user.user_id)
    authorized_ids = {brand.brand_id for brand in authorized_brands}
    mentioned_ids = mentioned_brands(body.question, db)
    if mentioned_ids - authorized_ids:
        raise HTTPException(status_code=403, detail="Brand is not authorized")
    if len(mentioned_ids) > 1:
        return QuestionResponse(
            status="unsupported",
            answer=(
                "I can summarize one brand or all your brands for a date "
                "range, but cannot compare brands yet."
            ),
        )

    arguments = interpret_question(body.question, authorized_brands)
    if arguments is None:
        return QuestionResponse(
            status="unsupported",
            answer=(
                "I can answer revenue and units sold for a date range. "
                "Please ask a sales summary question."
            ),
        )
    validate_explicit_quarter(body.question, arguments)
    if arguments.brand_id is not None and arguments.brand_id not in authorized_ids:
        raise HTTPException(status_code=403, detail="Brand is not authorized")
    if mentioned_ids:
        mentioned_id = next(iter(mentioned_ids))
        if arguments.brand_id not in (None, mentioned_id):
            raise HTTPException(
                status_code=502,
                detail="Gemini returned a mismatched brand. Please retry.",
            )
        arguments = SalesSummaryArguments(
            start_date=arguments.start_date,
            end_date=arguments.end_date,
            brand_id=mentioned_id,
        )
    elif arguments.brand_id is not None and len(authorized_brands) > 1:
        return QuestionResponse(
            status="unsupported",
            answer="Please name the brand, or ask about all your assigned brands.",
        )

    summary, empty = get_sales_summary(db, auth.user.user_id, arguments)
    scope = ", ".join(summary.brands) or "your assigned brands"
    period = f"{summary.start_date} to {summary.end_date} (inclusive)"
    if empty:
        answer = f"No recorded sales for {scope} from {period}."
    else:
        answer = (
            f"{scope} sold SEK {summary.revenue_sek} in revenue and "
            f"{summary.units_sold} units from {period}."
        )
    return QuestionResponse(
        status="empty" if empty else "answered", answer=answer, summary=summary
    )
