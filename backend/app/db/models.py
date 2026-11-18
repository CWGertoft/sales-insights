"""Relational representation of the six source CSV files."""

from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, Date, ForeignKey, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Brand(Base):
    __tablename__ = "brands"

    brand_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(255), nullable=False)
    supplier: Mapped[str] = mapped_column(String(255), nullable=False)

    products: Mapped[list["Product"]] = relationship(back_populates="brand")
    user_access: Mapped[list["UserBrandAccess"]] = relationship(back_populates="brand")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("unit_price_sek >= 0", name="product_price_nonnegative"),
    )

    product_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.brand_id"), nullable=False)
    category: Mapped[str] = mapped_column(String(255), nullable=False)
    unit_price_sek: Mapped[Decimal] = mapped_column(Numeric, nullable=False)

    brand: Mapped[Brand] = relationship(back_populates="products")
    order_lines: Mapped[list["OrderLine"]] = relationship(back_populates="product")


class Store(Base):
    __tablename__ = "stores"

    store_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    store_name: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(255), nullable=False)
    region: Mapped[str] = mapped_column(String(255), nullable=False)

    order_lines: Mapped[list["OrderLine"]] = relationship(back_populates="store")


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    company: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(255), nullable=False)

    brand_access: Mapped[list["UserBrandAccess"]] = relationship(back_populates="user")


class UserDashboardPreference(Base):
    __tablename__ = "user_dashboard_preferences"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    kpi_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class UserCredential(Base):
    __tablename__ = "user_credentials"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)


class LoginSession(Base):
    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    csrf_token: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at_unix: Mapped[int] = mapped_column(nullable=False)


class OrderLine(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="order_quantity_positive"),
        CheckConstraint("unit_price_sek >= 0", name="order_price_nonnegative"),
        CheckConstraint(
            "line_total_sek = quantity * unit_price_sek", name="order_total_matches"
        ),
    )

    order_line_id: Mapped[str] = mapped_column(String(16), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    order_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.store_id"), nullable=False)
    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.product_id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price_sek: Mapped[Decimal] = mapped_column(Numeric, nullable=False)
    line_total_sek: Mapped[Decimal] = mapped_column(Numeric, nullable=False)

    store: Mapped[Store] = relationship(back_populates="order_lines")
    product: Mapped[Product] = relationship(back_populates="order_lines")


class UserBrandAccess(Base):
    __tablename__ = "user_brand_access"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.user_id"), primary_key=True)
    brand_id: Mapped[str] = mapped_column(
        ForeignKey("brands.brand_id"), primary_key=True
    )

    user: Mapped[User] = relationship(back_populates="brand_access")
    brand: Mapped[Brand] = relationship(back_populates="user_access")
