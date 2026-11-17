import csv
import shutil
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.db.models import Base, Brand, OrderLine, Product, Store, User, UserBrandAccess
from scripts.import_data import import_dataset, load_dataset

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "dataset"


def source_rows(filename: str) -> list[dict[str, str]]:
    with (DATA_DIR / filename).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def test_import_matches_source_and_is_idempotent() -> None:
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection: object, _: object) -> None:
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    expected = {
        Brand: len(source_rows("brands.csv")),
        Store: len(source_rows("stores.csv")),
        User: len(source_rows("users.csv")),
        Product: len(source_rows("products.csv")),
        UserBrandAccess: len(source_rows("user_brand_access.csv")),
        OrderLine: len(source_rows("orders.csv")),
    }

    with Session(engine) as session:
        first = import_dataset(session, DATA_DIR)
        second = import_dataset(session, DATA_DIR)
        assert first == second
        for model, count in expected.items():
            assert session.scalar(select(func.count()).select_from(model)) == count

        # Every order line resolves to both dimensions; every access row resolves.
        assert (
            session.scalar(
                select(func.count())
                .select_from(OrderLine)
                .join(Product)
                .join(Brand)
                .join(Store)
            )
            == expected[OrderLine]
        )
        assert (
            session.scalar(
                select(func.count()).select_from(UserBrandAccess).join(User).join(Brand)
            )
            == expected[UserBrandAccess]
        )

        source_total = sum(
            Decimal(row["line_total_sek"]) for row in source_rows("orders.csv")
        )
        source_units = sum(int(row["quantity"]) for row in source_rows("orders.csv"))
        assert (
            session.scalar(select(func.sum(OrderLine.line_total_sek))) == source_total
        )
        assert session.scalar(select(func.sum(OrderLine.quantity))) == source_units

    engine.dispose()


@pytest.mark.parametrize(
    ("filename", "field", "replacement", "message"),
    [
        ("orders.csv", "product_id", "P999", "no matching source record"),
        ("orders.csv", "order_date", "2025-02-30", "valid YYYY-MM-DD date"),
        ("orders.csv", "quantity", "0", "positive integer"),
        ("orders.csv", "line_total_sek", "1", "differs from quantity"),
        ("products.csv", "brand_id", "B99", "no matching source record"),
    ],
)
def test_invalid_source_fails_clearly(
    tmp_path: Path, filename: str, field: str, replacement: str, message: str
) -> None:
    for path in DATA_DIR.glob("*.csv"):
        shutil.copyfile(path, tmp_path / path.name)
    rows = source_rows(filename)
    rows[0][field] = replacement
    with (tmp_path / filename).open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(ValueError, match=message):
        load_dataset(tmp_path)


def test_blank_csv_row_is_not_silently_skipped(tmp_path: Path) -> None:
    for path in DATA_DIR.glob("*.csv"):
        shutil.copyfile(path, tmp_path / path.name)
    with (tmp_path / "brands.csv").open("a", encoding="utf-8") as output:
        output.write("\n")

    with pytest.raises(ValueError, match="brands.csv:9: malformed row"):
        load_dataset(tmp_path)
