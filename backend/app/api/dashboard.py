"""Authenticated dashboard API. Query parameters never supply user identity."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.security import AuthContext, get_auth_context
from app.db.database import get_db
from app.schemas.dashboard import DashboardFilters, DashboardOptions, DashboardOverview
from app.services.dashboard import get_options, get_overview

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/options", response_model=DashboardOptions)
def options(
    response: Response,
    brand_id: str | None = Query(default=None, max_length=16),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> DashboardOptions:
    response.headers["Cache-Control"] = "no-store"
    return get_options(db, auth.user.user_id, brand_id)


@router.get("/overview", response_model=DashboardOverview)
def overview(
    response: Response,
    start_date: date,
    end_date: date,
    brand_id: str | None = Query(default=None, max_length=16),
    product_id: str | None = Query(default=None, max_length=16),
    store_id: str | None = Query(default=None, max_length=16),
    region: str | None = Query(default=None, max_length=255),
    comparison_product_id: str | None = Query(default=None, max_length=16),
    comparison_store_id: list[str] | None = Query(default=None),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> DashboardOverview:
    response.headers["Cache-Control"] = "no-store"
    try:
        filters = DashboardFilters(
            start_date=start_date,
            end_date=end_date,
            brand_id=brand_id,
            product_id=product_id,
            store_id=store_id,
            region=region,
        )
    except ValidationError as error:
        raise HTTPException(
            status_code=422, detail="Invalid dashboard filters"
        ) from error
    return get_overview(
        db,
        auth.user.user_id,
        filters,
        comparison_product_id=comparison_product_id,
        comparison_store_ids=comparison_store_id,
    )
