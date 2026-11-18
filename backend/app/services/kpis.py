"""Small registry and persistence boundary for dashboard KPI preferences."""

from collections.abc import Sequence

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.db.models import UserDashboardPreference
from app.schemas.dashboard import (
    KpiCard,
    KpiDefinition,
    KpiPreferencesResponse,
    Metrics,
    ProductResult,
    StoreResult,
)

KPI_REGISTRY: tuple[KpiDefinition, ...] = (
    KpiDefinition(
        kpi_id="total_revenue",
        label="Total revenue",
        description="Recorded revenue in the selected period.",
        format="currency",
    ),
    KpiDefinition(
        kpi_id="revenue_growth",
        label="Revenue change",
        description="Change from the preceding equal-length period.",
        format="percent",
    ),
    KpiDefinition(
        kpi_id="units_sold",
        label="Units sold",
        description="Recorded units in the selected period.",
        format="number",
    ),
    KpiDefinition(
        kpi_id="active_stores",
        label="Active stores",
        description="Stores with recorded sales in the selected period.",
        format="number",
    ),
    KpiDefinition(
        kpi_id="order_lines",
        label="Order lines",
        description="Recorded sales rows in the selected period.",
        format="number",
    ),
    KpiDefinition(
        kpi_id="top_product",
        label="Top product",
        description="Highest-revenue product in the selected scope.",
        format="text",
    ),
    KpiDefinition(
        kpi_id="top_store",
        label="Top store",
        description="Highest-revenue store in the selected scope.",
        format="text",
    ),
)

DEFAULT_KPI_IDS: tuple[str, ...] = (
    "total_revenue",
    "revenue_growth",
    "units_sold",
    "active_stores",
)


def _registry_by_id() -> dict[str, KpiDefinition]:
    if len(KPI_REGISTRY) < 4:
        raise HTTPException(
            status_code=500,
            detail="At least four supported dashboard KPIs must be configured.",
        )
    return {item.kpi_id: item for item in KPI_REGISTRY}


def validate_kpi_ids(kpi_ids: Sequence[str]) -> list[str]:
    registry = _registry_by_id()
    if len(kpi_ids) > 4:
        raise HTTPException(status_code=422, detail="Select at most four KPIs.")
    if len(kpi_ids) != len(set(kpi_ids)):
        raise HTTPException(status_code=422, detail="KPI identifiers must be unique.")
    if any(kpi_id not in registry for kpi_id in kpi_ids):
        raise HTTPException(status_code=422, detail="Unsupported KPI identifier.")
    return list(kpi_ids)


def resolve_kpi_ids(selected: Sequence[str]) -> list[str]:
    resolved = validate_kpi_ids(selected)
    for kpi_id in (*DEFAULT_KPI_IDS, *_registry_by_id().keys()):
        if kpi_id not in resolved:
            resolved.append(kpi_id)
        if len(resolved) == 4:
            return resolved
    raise HTTPException(
        status_code=500, detail="Could not resolve four supported dashboard KPIs."
    )


def get_preferences(db: Session, user_id: str) -> KpiPreferencesResponse:
    preference = db.get(UserDashboardPreference, user_id)
    selected = validate_kpi_ids(preference.kpi_ids if preference else [])
    return KpiPreferencesResponse(
        available=list(KPI_REGISTRY),
        selected=selected,
        resolved=resolve_kpi_ids(selected),
    )


def save_preferences(
    db: Session, user_id: str, kpi_ids: Sequence[str]
) -> KpiPreferencesResponse:
    selected = validate_kpi_ids(kpi_ids)
    preference = db.get(UserDashboardPreference, user_id)
    if preference is None:
        preference = UserDashboardPreference(user_id=user_id, kpi_ids=selected)
        db.add(preference)
    else:
        preference.kpi_ids = selected
    db.commit()
    return get_preferences(db, user_id)


def reset_preferences(db: Session, user_id: str) -> KpiPreferencesResponse:
    preference = db.get(UserDashboardPreference, user_id)
    if preference is not None:
        db.delete(preference)
        db.commit()
    return get_preferences(db, user_id)


def build_kpi_cards(
    selected: Sequence[str],
    metrics: Metrics,
    top_products: Sequence[ProductResult],
    stores: Sequence[StoreResult],
) -> list[KpiCard]:
    registry = _registry_by_id()
    top_product = top_products[0] if top_products else None
    top_store = stores[0] if stores else None
    values: dict[str, tuple[str | int | None, str]] = {
        "total_revenue": (metrics.revenue_sek, "Selected period"),
        "revenue_growth": (
            metrics.revenue_change_percent,
            f"SEK {metrics.revenue_change_sek} vs preceding period",
        ),
        "units_sold": (metrics.units_sold, "Selected period"),
        "active_stores": (metrics.active_stores, "Stores with recorded sales"),
        "order_lines": (metrics.transaction_count, "Recorded sales rows"),
        "top_product": (
            top_product.product_name if top_product else None,
            (
                f"SEK {top_product.revenue_sek} · {top_product.units_sold} units"
                if top_product
                else "No recorded sales"
            ),
        ),
        "top_store": (
            top_store.store_name if top_store else None,
            (
                f"SEK {top_store.revenue_sek} · {top_store.units_sold} units"
                if top_store
                else "No recorded sales"
            ),
        ),
    }
    return [
        KpiCard(
            kpi_id=kpi_id,
            label=registry[kpi_id].label,
            format=registry[kpi_id].format,
            value=values[kpi_id][0],
            detail=values[kpi_id][1],
        )
        for kpi_id in resolve_kpi_ids(selected)
    ]
