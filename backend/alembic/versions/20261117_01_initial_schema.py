"""Create the sales dataset tables.

Revision ID: 20261117_01
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261117_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "brands",
        sa.Column("brand_id", sa.String(length=16), primary_key=True),
        sa.Column("brand_name", sa.String(length=255), nullable=False),
        sa.Column("supplier", sa.String(length=255), nullable=False),
    )
    op.create_table(
        "stores",
        sa.Column("store_id", sa.String(length=16), primary_key=True),
        sa.Column("store_name", sa.String(length=255), nullable=False),
        sa.Column("city", sa.String(length=255), nullable=False),
        sa.Column("region", sa.String(length=255), nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("user_id", sa.String(length=16), primary_key=True),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("company", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=255), nullable=False),
    )
    op.create_table(
        "products",
        sa.Column("product_id", sa.String(length=16), primary_key=True),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column(
            "brand_id",
            sa.String(length=16),
            sa.ForeignKey("brands.brand_id"),
            nullable=False,
        ),
        sa.Column("category", sa.String(length=255), nullable=False),
        sa.Column("unit_price_sek", sa.Numeric(), nullable=False),
        sa.CheckConstraint("unit_price_sek >= 0", name="product_price_nonnegative"),
    )
    op.create_table(
        "user_brand_access",
        sa.Column(
            "user_id",
            sa.String(length=16),
            sa.ForeignKey("users.user_id"),
            primary_key=True,
        ),
        sa.Column(
            "brand_id",
            sa.String(length=16),
            sa.ForeignKey("brands.brand_id"),
            primary_key=True,
        ),
    )
    op.create_table(
        "orders",
        sa.Column("order_line_id", sa.String(length=16), primary_key=True),
        sa.Column("order_id", sa.String(length=16), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=False),
        sa.Column(
            "store_id",
            sa.String(length=16),
            sa.ForeignKey("stores.store_id"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.String(length=16),
            sa.ForeignKey("products.product_id"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_sek", sa.Numeric(), nullable=False),
        sa.Column("line_total_sek", sa.Numeric(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="order_quantity_positive"),
        sa.CheckConstraint("unit_price_sek >= 0", name="order_price_nonnegative"),
        sa.CheckConstraint(
            "line_total_sek = quantity * unit_price_sek", name="order_total_matches"
        ),
    )
    op.create_index("ix_orders_order_id", "orders", ["order_id"])
    op.create_index("ix_orders_order_date", "orders", ["order_date"])


def downgrade() -> None:
    op.drop_index("ix_orders_order_date", table_name="orders")
    op.drop_index("ix_orders_order_id", table_name="orders")
    op.drop_table("orders")
    op.drop_table("user_brand_access")
    op.drop_table("products")
    op.drop_table("users")
    op.drop_table("stores")
    op.drop_table("brands")
