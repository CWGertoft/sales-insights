"""Validate and import the original CSV dataset in one database transaction."""

import argparse
import csv
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.database import database_url
from app.db.models import Base, Brand, OrderLine, Product, Store, User, UserBrandAccess

FieldParser = Callable[[str], Any]


def text_value(value: str) -> str:
    if not value or not value.strip():
        raise ValueError("must not be empty")
    return value


def positive_integer(value: str) -> int:
    if not re.fullmatch(r"[0-9]+", value or "") or int(value) <= 0:
        raise ValueError("must be a positive integer")
    return int(value)


def nonnegative_decimal(value: str) -> Decimal:
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError):
        raise ValueError("must be a nonnegative decimal number") from None
    if not number.is_finite() or number < 0:
        raise ValueError("must be a nonnegative decimal number")
    return number


def iso_date(value: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("must be a valid YYYY-MM-DD date") from None
    if parsed.isoformat() != value:
        raise ValueError("must be a valid YYYY-MM-DD date")
    return parsed


@dataclass(frozen=True)
class TableSpec:
    filename: str
    model: type[Base]
    key: tuple[str, ...]
    fields: dict[str, FieldParser]


# This order also satisfies every foreign-key dependency during insertion.
TABLES = (
    TableSpec(
        "brands.csv",
        Brand,
        ("brand_id",),
        {"brand_id": text_value, "brand_name": text_value, "supplier": text_value},
    ),
    TableSpec(
        "stores.csv",
        Store,
        ("store_id",),
        {
            "store_id": text_value,
            "store_name": text_value,
            "city": text_value,
            "region": text_value,
        },
    ),
    TableSpec(
        "users.csv",
        User,
        ("user_id",),
        {
            "user_id": text_value,
            "full_name": text_value,
            "email": text_value,
            "company": text_value,
            "role": text_value,
        },
    ),
    TableSpec(
        "products.csv",
        Product,
        ("product_id",),
        {
            "product_id": text_value,
            "product_name": text_value,
            "brand_id": text_value,
            "category": text_value,
            "unit_price_sek": nonnegative_decimal,
        },
    ),
    TableSpec(
        "user_brand_access.csv",
        UserBrandAccess,
        ("user_id", "brand_id"),
        {"user_id": text_value, "brand_id": text_value},
    ),
    TableSpec(
        "orders.csv",
        OrderLine,
        ("order_line_id",),
        {
            "order_line_id": text_value,
            "order_id": text_value,
            "order_date": iso_date,
            "store_id": text_value,
            "product_id": text_value,
            "quantity": positive_integer,
            "unit_price_sek": nonnegative_decimal,
            "line_total_sek": nonnegative_decimal,
        },
    ),
)


def read_table(data_dir: Path, spec: TableSpec) -> list[dict[str, Any]]:
    path = data_dir / spec.filename
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        headers = next(reader, None)
        if headers != list(spec.fields):
            raise ValueError(
                f"{spec.filename}: expected columns {list(spec.fields)}, "
                f"found {headers}"
            )

        rows: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, ...]] = set()
        for source_values in reader:
            line_number = reader.line_num
            if len(source_values) != len(spec.fields):
                raise ValueError(f"{spec.filename}:{line_number}: malformed row")
            source_row = dict(zip(spec.fields, source_values, strict=True))
            row: dict[str, Any] = {}
            for field, parser in spec.fields.items():
                try:
                    row[field] = parser(source_row[field])
                except ValueError as error:
                    raise ValueError(
                        f"{spec.filename}:{line_number}: {field} {error}"
                    ) from error
            key = tuple(row[field] for field in spec.key)
            if key in seen_keys:
                raise ValueError(f"{spec.filename}:{line_number}: duplicate key {key}")
            seen_keys.add(key)
            rows.append(row)
    return rows


def validate_references(tables: dict[str, list[dict[str, Any]]]) -> None:
    brands = {row["brand_id"] for row in tables["brands.csv"]}
    stores = {row["store_id"] for row in tables["stores.csv"]}
    users = {row["user_id"] for row in tables["users.csv"]}
    products = {row["product_id"] for row in tables["products.csv"]}

    def require(value: str, parents: set[str], source: str, field: str) -> None:
        if value not in parents:
            raise ValueError(
                f"{source}: {field} {value!r} has no matching source record"
            )

    for row in tables["products.csv"]:
        require(
            row["brand_id"], brands, f"products.csv {row['product_id']}", "brand_id"
        )
    for row in tables["user_brand_access.csv"]:
        source = f"user_brand_access.csv ({row['user_id']}, {row['brand_id']})"
        require(row["user_id"], users, source, "user_id")
        require(row["brand_id"], brands, source, "brand_id")

    order_headers: dict[str, tuple[date, str]] = {}
    for row in tables["orders.csv"]:
        source = f"orders.csv {row['order_line_id']}"
        require(row["store_id"], stores, source, "store_id")
        require(row["product_id"], products, source, "product_id")
        if row["line_total_sek"] != row["quantity"] * row["unit_price_sek"]:
            raise ValueError(
                f"{source}: line_total_sek differs from quantity * unit_price_sek"
            )
        header = (row["order_date"], row["store_id"])
        previous = order_headers.setdefault(row["order_id"], header)
        if previous != header:
            raise ValueError(f"{source}: order_id has inconsistent date or store")


def load_dataset(data_dir: Path) -> dict[str, list[dict[str, Any]]]:
    tables = {spec.filename: read_table(data_dir, spec) for spec in TABLES}
    validate_references(tables)
    return tables


def import_dataset(session: Session, data_dir: Path) -> dict[str, int]:
    """Insert missing records and reject conflicting IDs."""
    tables = load_dataset(data_dir)
    counts: dict[str, int] = {}
    with session.begin():
        for spec in TABLES:
            existing = {
                tuple(getattr(record, field) for field in spec.key): record
                for record in session.scalars(select(spec.model))
            }
            new_records = []
            for row in tables[spec.filename]:
                key = tuple(row[field] for field in spec.key)
                record = existing.get(key)
                if record is None:
                    new_records.append(spec.model(**row))
                elif any(
                    getattr(record, field) != value for field, value in row.items()
                ):
                    raise ValueError(
                        f"{spec.filename}: existing record {key} differs from source"
                    )
            session.add_all(new_records)
            session.flush()
            counts[spec.filename] = len(tables[spec.filename])
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Import the six sales CSV files")
    parser.add_argument("--data-dir", type=Path, default=Path("/data/dataset"))
    args = parser.parse_args()
    engine = create_engine(database_url())
    try:
        with Session(engine) as session:
            counts = import_dataset(session, args.data_dir)
    except (OSError, UnicodeError, csv.Error, ValueError, SQLAlchemyError) as error:
        parser.exit(1, f"Import failed: {error}\n")
    finally:
        engine.dispose()
    for filename, count in counts.items():
        print(f"{filename}: {count} records validated and present")


if __name__ == "__main__":
    main()
