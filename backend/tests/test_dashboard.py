"""Dashboard calculations and authorization against the original case dataset."""

import csv
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.database import get_db
from app.db.models import Base
from app.main import app
from scripts.import_data import import_dataset
from scripts.seed_demo_credentials import DEMO_PASSWORDS, seed_demo_credentials

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "dataset"
Q2 = {"start_date": "2026-04-01", "end_date": "2026-06-30"}


@pytest.fixture(scope="module")
def database():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: object, _: object) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    with Session(engine) as db:
        import_dataset(db, DATA_DIR)
        seed_demo_credentials(db)

    def override_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    yield engine
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(database):
    with TestClient(app) as test_client:
        yield test_client


def login(client: TestClient, user_id: str) -> dict[str, object]:
    with (DATA_DIR / "users.csv").open(encoding="utf-8-sig", newline="") as source:
        email = next(
            row["email"] for row in csv.DictReader(source) if row["user_id"] == user_id
        )
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": DEMO_PASSWORDS[user_id]},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 200
    return response.json()


def source_rows(brand_ids: set[str], start: date, end: date):
    with (DATA_DIR / "products.csv").open(encoding="utf-8-sig", newline="") as source:
        product_brands = {
            row["product_id"]: row["brand_id"] for row in csv.DictReader(source)
        }
    with (DATA_DIR / "orders.csv").open(encoding="utf-8-sig", newline="") as source:
        return [
            row
            for row in csv.DictReader(source)
            if product_brands[row["product_id"]] in brand_ids
            and start <= date.fromisoformat(row["order_date"]) <= end
        ]


def revenue(rows) -> Decimal:
    return sum((Decimal(row["line_total_sek"]) for row in rows), Decimal(0))


@pytest.mark.parametrize(
    ("user_id", "brands"),
    [
        ("U01", {"B01"}),
        ("U02", {"B01", "B02", "B03"}),
        ("U03", {"B05", "B06"}),
        ("U04", {"B05", "B06", "B07"}),
        ("U05", {"B02"}),
    ],
)
def test_all_accounts_get_only_authorized_options_and_accurate_metrics(
    client: TestClient, user_id: str, brands: set[str]
) -> None:
    login(client, user_id)
    options = client.get("/api/dashboard/options")
    assert options.status_code == 200
    assert {brand["brand_id"] for brand in options.json()["brands"]} == brands
    assert {product["brand_id"] for product in options.json()["products"]} == brands
    assert options.headers["cache-control"] == "no-store"

    result = client.get("/api/dashboard/overview", params=Q2)
    assert result.status_code == 200
    body = result.json()
    rows = source_rows(brands, date(2026, 4, 1), date(2026, 6, 30))
    previous = source_rows(brands, date(2025, 12, 31), date(2026, 3, 31))
    assert Decimal(body["metrics"]["revenue_sek"]) == revenue(rows)
    assert Decimal(body["metrics"]["previous_revenue_sek"]) == revenue(previous)
    assert Decimal(body["metrics"]["revenue_change_sek"]) == (
        revenue(rows) - revenue(previous)
    )
    assert (
        body["metrics"]["revenue_change_percent"]
        == f"{((revenue(rows) - revenue(previous)) / revenue(previous) * 100):.1f}"
    )
    assert body["metrics"]["units_sold"] == sum(int(row["quantity"]) for row in rows)
    assert body["metrics"]["active_stores"] == len({row["store_id"] for row in rows})
    assert body["metrics"]["transaction_count"] == len(rows)
    assert sum(Decimal(point["revenue_sek"]) for point in body["trend"]) == revenue(
        rows
    )
    assert body["previous_start_date"] == "2025-12-31"
    assert body["previous_end_date"] == "2026-03-31"


def test_top_five_store_totals_and_comparison_match_source(client: TestClient) -> None:
    login(client, "U02")
    options = client.get("/api/dashboard/options", params={"brand_id": "B01"}).json()
    product = options["products"][0]
    stores = options["stores"][:3]
    params = {
        **Q2,
        "brand_id": "B01",
        "comparison_product_id": product["product_id"],
        "comparison_store_id": [store["store_id"] for store in stores],
    }
    result = client.get("/api/dashboard/overview", params=params)
    assert result.status_code == 200
    body = result.json()
    rows = source_rows({"B01"}, date(2026, 4, 1), date(2026, 6, 30))
    by_product = defaultdict(list)
    by_store = defaultdict(list)
    for row in rows:
        by_product[row["product_id"]].append(row)
        by_store[row["store_id"]].append(row)
    expected_top = sorted(by_product, key=lambda key: (-revenue(by_product[key]), key))[
        :5
    ]
    assert {entry["product_id"] for entry in body["top_products"]} == set(expected_top)
    assert [Decimal(entry["revenue_sek"]) for entry in body["top_products"]] == sorted(
        [revenue(by_product[key]) for key in expected_top], reverse=True
    )
    for entry in body["stores"]:
        expected = by_store[entry["store_id"]]
        assert Decimal(entry["revenue_sek"]) == revenue(expected)
        assert entry["units_sold"] == sum(int(row["quantity"]) for row in expected)
    assert sum(Decimal(entry["revenue_sek"]) for entry in body["stores"]) == revenue(
        rows
    )
    for entry in body["comparison"]:
        expected = [
            row
            for row in rows
            if row["product_id"] == product["product_id"]
            and row["store_id"] == entry["store_id"]
        ]
        assert Decimal(entry["revenue_sek"]) == revenue(expected)
        assert entry["units_sold"] == sum(int(row["quantity"]) for row in expected)


def test_date_boundaries_granularity_and_zero_previous_period(
    client: TestClient,
) -> None:
    login(client, "U01")
    one_day = client.get(
        "/api/dashboard/overview",
        params={"start_date": "2026-04-01", "end_date": "2026-04-01"},
    ).json()
    expected = source_rows({"B01"}, date(2026, 4, 1), date(2026, 4, 1))
    assert Decimal(one_day["metrics"]["revenue_sek"]) == revenue(expected)
    assert len(one_day["trend"]) == 1
    month = client.get(
        "/api/dashboard/overview",
        params={"start_date": "2026-06-01", "end_date": "2026-06-30"},
    ).json()
    assert Decimal(month["metrics"]["revenue_sek"]) == revenue(
        source_rows({"B01"}, date(2026, 6, 1), date(2026, 6, 30))
    )
    year = client.get(
        "/api/dashboard/overview",
        params={"start_date": "2025-01-01", "end_date": "2025-12-31"},
    ).json()
    assert year["trend_granularity"] == "month"
    assert len(year["trend"]) == 12
    early = client.get(
        "/api/dashboard/overview",
        params={"start_date": "2025-01-01", "end_date": "2025-01-31"},
    ).json()
    assert early["metrics"]["previous_revenue_sek"] == "0.00"
    assert early["metrics"]["revenue_change_percent"] is None
    assert early["previous_end_date"] == "2024-12-31"


def test_filters_and_comparison_are_authorized_server_side(client: TestClient) -> None:
    login(client, "U01")
    unauthorized = client.get("/api/dashboard/options", params={"brand_id": "B05"})
    assert unauthorized.status_code == 404
    options = client.get("/api/dashboard/options").json()
    product = options["products"][0]["product_id"]
    with (DATA_DIR / "products.csv").open(encoding="utf-8-sig", newline="") as source:
        restricted_product = next(
            row["product_id"]
            for row in csv.DictReader(source)
            if row["brand_id"] == "B05"
        )
    store_ids = [store["store_id"] for store in options["stores"][:2]]
    for extra in (
        {"brand_id": "B05"},
        {"product_id": restricted_product},
        {"brand_id": "B05", "product_id": product},
        {"comparison_product_id": restricted_product, "comparison_store_id": store_ids},
        {"comparison_product_id": product, "comparison_store_id": [store_ids[0]]},
        {"store_id": "unknown"},
        {"region": "unknown"},
        {"start_date": "2026-06-30", "end_date": "2026-04-01"},
        {"start_date": "9999-12-31", "end_date": "9999-12-31"},
    ):
        result = client.get("/api/dashboard/overview", params={**Q2, **extra})
        assert result.status_code in (404, 422)
        assert "revenue_sek" not in result.text


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    assert client.get("/api/dashboard/options").status_code == 401
    assert client.get("/api/dashboard/overview", params=Q2).status_code == 401


def test_shared_brand_has_same_figures_for_both_authorized_users(
    client: TestClient,
) -> None:
    totals = []
    for user_id in ("U01", "U02"):
        login(client, user_id)
        result = client.get("/api/dashboard/overview", params={**Q2, "brand_id": "B01"})
        assert result.status_code == 200
        totals.append(result.json()["metrics"])
    assert totals[0] == totals[1]


@pytest.mark.parametrize(
    "user_id,brands",
    [
        ("U01", {"B01"}),
        ("U02", {"B01", "B02", "B03"}),
        ("U03", {"B05", "B06"}),
        ("U04", {"B05", "B06", "B07"}),
        ("U05", {"B02"}),
    ],
)
def test_comparison_store_choices_match_product_period_and_authorized_sales(
    client, user_id, brands
):
    login(client, user_id)
    options = client.get("/api/dashboard/options").json()
    product = options["products"][0]
    for period in (Q2, {"start_date": "2026-06-30", "end_date": "2026-06-30"}):
        params = {
            **period,
            "product_id": product["product_id"],
            "brand_id": product["brand_id"],
        }
        response = client.get("/api/dashboard/comparison-stores", params=params)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        rows = source_rows(
            brands,
            date.fromisoformat(period["start_date"]),
            date.fromisoformat(period["end_date"]),
        )
        expected = {
            row["store_id"]
            for row in rows
            if row["product_id"] == product["product_id"]
        }
        assert {store["store_id"] for store in response.json()} == expected
        assert len(response.json()) == len(expected)
        assert response.json() == sorted(
            response.json(), key=lambda store: (store["store_name"], store["store_id"])
        )
        region = options["regions"][0]
        regional = client.get(
            "/api/dashboard/comparison-stores", params={**params, "region": region}
        )
        assert regional.status_code == 200
        assert {store["store_id"] for store in regional.json()} == {
            store["store_id"] for store in response.json() if store["region"] == region
        }


def test_comparison_store_choices_require_session_and_validate_scope(client):
    assert (
        client.get(
            "/api/dashboard/comparison-stores", params={**Q2, "product_id": "P001"}
        ).status_code
        == 401
    )
    login(client, "U01")
    for invalid in (
        {"product_id": "P098"},
        {"product_id": "missing"},
        {"brand_id": "B05"},
        {"region": "missing"},
        {"brand_id": "B02"},
        {"product_id": ""},
        {"start_date": "2026-07-01"},
        {"start_date": "not-a-date"},
    ):
        response = client.get(
            "/api/dashboard/comparison-stores",
            params={**Q2, "product_id": "P001", **invalid},
        )
        assert response.status_code in (404, 422)
        assert "store_name" not in response.text
    assert client.get("/api/dashboard/comparison-stores", params=Q2).status_code == 422


def test_comparison_store_choices_can_be_empty_without_changing_global_options(client):
    login(client, "U02")
    original = client.get("/api/dashboard/options").json()
    empty = client.get(
        "/api/dashboard/comparison-stores",
        params={
            "start_date": "2024-01-01",
            "end_date": "2024-01-01",
            "product_id": "P001",
        },
    )
    assert empty.status_code == 200
    assert empty.json() == []
    assert client.get("/api/dashboard/options").json() == original


def test_comparison_stores_are_independent_of_global_store_and_keep_zero_sales(client):
    login(client, "U02")
    options = client.get("/api/dashboard/options").json()
    product = options["products"][0]["product_id"]
    global_store, *compared_stores = [
        store["store_id"] for store in options["stores"][:3]
    ]
    period = {"start_date": "2026-06-30", "end_date": "2026-06-30"}
    result = client.get(
        "/api/dashboard/overview",
        params={
            **period,
            "store_id": global_store,
            "comparison_product_id": product,
            "comparison_store_id": compared_stores,
        },
    )
    assert result.status_code == 200
    assert {row["store_id"] for row in result.json()["comparison"]} == set(
        compared_stores
    )
    rows = source_rows({"B01", "B02", "B03"}, date(2026, 6, 30), date(2026, 6, 30))
    assert Decimal(result.json()["metrics"]["revenue_sek"]) == revenue(
        [row for row in rows if row["store_id"] == global_store]
    )
    for compared in result.json()["comparison"]:
        assert Decimal(compared["revenue_sek"]) == revenue(
            [
                row
                for row in rows
                if row["store_id"] == compared["store_id"]
                and row["product_id"] == product
            ]
        )


def test_selected_filters_keep_all_aggregates_consistent(client: TestClient) -> None:
    login(client, "U02")
    options = client.get("/api/dashboard/options", params={"brand_id": "B01"}).json()
    product = options["products"][0]
    store = options["stores"][0]
    response = client.get(
        "/api/dashboard/overview",
        params={
            **Q2,
            "brand_id": "B01",
            "product_id": product["product_id"],
            "store_id": store["store_id"],
            "region": store["region"],
            "comparison_product_id": product["product_id"],
            "comparison_store_id": [
                store["store_id"],
                options["stores"][1]["store_id"],
            ],
        },
    )
    if options["stores"][1]["region"] != store["region"]:
        assert response.status_code == 422
        return
    assert response.status_code == 200
    body = response.json()
    expected = [
        row
        for row in source_rows({"B01"}, date(2026, 4, 1), date(2026, 6, 30))
        if row["product_id"] == product["product_id"]
        and row["store_id"] == store["store_id"]
    ]
    assert Decimal(body["metrics"]["revenue_sek"]) == revenue(expected)
    assert sum(Decimal(point["revenue_sek"]) for point in body["trend"]) == revenue(
        expected
    )
    assert sum(Decimal(entry["revenue_sek"]) for entry in body["stores"]) == revenue(
        expected
    )


def test_kpi_preferences_default_fill_persistence_and_user_isolation(
    client: TestClient,
) -> None:
    account = login(client, "U01")
    preferences = client.get("/api/dashboard/kpi-preferences")
    assert preferences.status_code == 200
    assert len(preferences.json()["available"]) >= 4
    assert preferences.json()["selected"] == []
    assert preferences.json()["resolved"] == [
        "total_revenue",
        "revenue_growth",
        "units_sold",
        "active_stores",
    ]

    saved = client.put(
        "/api/dashboard/kpi-preferences",
        json={"kpi_ids": ["top_product", "order_lines"]},
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Token": account["csrf_token"],
        },
    )
    assert saved.status_code == 200
    assert saved.json()["selected"] == ["top_product", "order_lines"]
    assert saved.json()["resolved"] == [
        "top_product",
        "order_lines",
        "total_revenue",
        "revenue_growth",
    ]
    overview = client.get("/api/dashboard/overview", params=Q2)
    assert [card["kpi_id"] for card in overview.json()["kpis"]] == saved.json()[
        "resolved"
    ]
    assert (
        overview.json()["kpis"][0]["value"]
        == overview.json()["top_products"][0]["product_name"]
    )

    # A fresh session for the same user restores persisted selections.
    login(client, "U01")
    assert client.get("/api/dashboard/kpi-preferences").json()["selected"] == [
        "top_product",
        "order_lines",
    ]

    # Another authenticated user gets independent defaults and cannot name a
    # target user.
    other = login(client, "U02")
    assert client.get("/api/dashboard/kpi-preferences").json()["selected"] == []
    rejected = client.put(
        "/api/dashboard/kpi-preferences",
        json={"kpi_ids": ["total_revenue"], "user_id": "U01"},
        headers={
            "Origin": "http://localhost:5173",
            "X-CSRF-Token": other["csrf_token"],
        },
    )
    assert rejected.status_code == 422
    login(client, "U01")
    assert client.get("/api/dashboard/kpi-preferences").json()["selected"] == [
        "top_product",
        "order_lines",
    ]


def test_kpi_preferences_reject_invalid_input_and_reset_defaults(
    client: TestClient,
) -> None:
    account = login(client, "U01")
    headers = {
        "Origin": "http://localhost:5173",
        "X-CSRF-Token": account["csrf_token"],
    }
    for kpi_ids in (
        ["total_revenue", "total_revenue"],
        ["not_supported"],
        [
            "total_revenue",
            "revenue_growth",
            "units_sold",
            "active_stores",
            "order_lines",
        ],
    ):
        response = client.put(
            "/api/dashboard/kpi-preferences",
            json={"kpi_ids": kpi_ids},
            headers=headers,
        )
        assert response.status_code == 422

    no_csrf = client.delete(
        "/api/dashboard/kpi-preferences",
        headers={"Origin": "http://localhost:5173"},
    )
    assert no_csrf.status_code == 403
    reset = client.delete("/api/dashboard/kpi-preferences", headers=headers)
    assert reset.status_code == 200
    assert reset.json()["selected"] == []
    assert len(reset.json()["resolved"]) == 4
    assert len(client.get("/api/dashboard/overview", params=Q2).json()["kpis"]) == 4


def test_source_coverage_is_not_shortened_by_a_brands_last_transaction(
    client: TestClient,
) -> None:
    login(client, "U05")
    options = client.get("/api/dashboard/options").json()
    assert options["min_date"] == "2025-01-01"
    assert options["max_date"] == "2026-06-30"
