"""Authenticated dashboard API. Query parameters never supply user identity."""

import secrets
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.security import AuthContext, get_auth_context, require_local_origin
from app.db.database import get_db
from app.schemas.dashboard import (
    DashboardFilters,
    DashboardOptions,
    DashboardOverview,
    KpiPreferencesResponse,
    KpiPreferencesUpdate,
    StoreOption,
)
from app.services.dashboard import get_comparison_stores, get_options, get_overview
from app.services.kpis import get_preferences, reset_preferences, save_preferences

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


def _require_csrf(request: Request, auth: AuthContext) -> None:
    require_local_origin(request)
    supplied_token = request.headers.get("x-csrf-token", "")
    if not secrets.compare_digest(supplied_token, auth.session.csrf_token):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


@router.get("/kpi-preferences", response_model=KpiPreferencesResponse)
def kpi_preferences(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> KpiPreferencesResponse:
    response.headers["Cache-Control"] = "no-store"
    return get_preferences(db, auth.user.user_id)


@router.put("/kpi-preferences", response_model=KpiPreferencesResponse)
def update_kpi_preferences(
    body: KpiPreferencesUpdate,
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> KpiPreferencesResponse:
    _require_csrf(request, auth)
    response.headers["Cache-Control"] = "no-store"
    return save_preferences(db, auth.user.user_id, body.kpi_ids)


@router.delete("/kpi-preferences", response_model=KpiPreferencesResponse)
def delete_kpi_preferences(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> KpiPreferencesResponse:
    _require_csrf(request, auth)
    response.headers["Cache-Control"] = "no-store"
    return reset_preferences(db, auth.user.user_id)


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


@router.get("/comparison-stores", response_model=list[StoreOption])
def comparison_stores(
    response: Response,
    start_date: date,
    end_date: date,
    product_id: str = Query(min_length=1, max_length=16),
    brand_id: str | None = Query(default=None, max_length=16),
    region: str | None = Query(default=None, max_length=255),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[StoreOption]:
    response.headers["Cache-Control"] = "no-store"
    try:
        filters = DashboardFilters(
            start_date=start_date,
            end_date=end_date,
            product_id=product_id,
            brand_id=brand_id,
            region=region,
        )
    except ValidationError as error:
        raise HTTPException(
            status_code=422, detail="Invalid comparison filters"
        ) from error
    return get_comparison_stores(db, auth.user.user_id, filters)
