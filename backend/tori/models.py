from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from tori.db import Base


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(Text, unique=True)
    name_vi: Mapped[str] = mapped_column(Text)
    name_en: Mapped[str] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('customer', 'staff', 'admin')", name="role"),
        CheckConstraint(
            "(role = 'staff') = (store_id IS NOT NULL)", name="staff_store"
        ),
        Index("uq_users_email_lower", text("lower(email)"), unique=True),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[str] = mapped_column(Text, server_default="customer")
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Identity(Base):
    __tablename__ = "identities"

    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    subject: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class Session(Base):
    __tablename__ = "sessions"

    token_hash: Mapped[bytes] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Bike(Base):
    __tablename__ = "bikes"
    __table_args__ = (CheckConstraint("revision > 0", name="revision"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(Text, unique=True)
    category: Mapped[str] = mapped_column(Text, index=True)
    specs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    published: Mapped[bool] = mapped_column(server_default=text("false"))
    demo: Mapped[bool] = mapped_column(server_default=text("false"))
    revision: Mapped[int] = mapped_column(server_default="1")


class BikeTranslation(Base):
    __tablename__ = "bike_translations"
    __table_args__ = (CheckConstraint("locale IN ('vi', 'en')", name="locale"),)

    bike_id: Mapped[int] = mapped_column(
        ForeignKey("bikes.id", ondelete="CASCADE"), primary_key=True
    )
    locale: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)


class SizeRule(Base):
    __tablename__ = "size_rules"

    bike_id: Mapped[int] = mapped_column(
        ForeignKey("bikes.id", ondelete="CASCADE"), primary_key=True
    )
    size: Mapped[str] = mapped_column(Text, primary_key=True)
    source_url: Mapped[str] = mapped_column(Text)
    chart_version: Mapped[str] = mapped_column(Text)
    region: Mapped[str] = mapped_column(Text)
    model_year: Mapped[int]
    verified_on: Mapped[date]
    bounds: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Variant(Base):
    __tablename__ = "variants"
    __table_args__ = (
        UniqueConstraint("bike_id", "size", "finish"),
        CheckConstraint("price_vnd > 0", name="price_vnd"),
        CheckConstraint("revision > 0", name="revision"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bike_id: Mapped[int] = mapped_column(ForeignKey("bikes.id"))
    sku: Mapped[str] = mapped_column(Text, unique=True)
    size: Mapped[str] = mapped_column(Text)
    finish: Mapped[str] = mapped_column(Text)
    price_vnd: Mapped[int] = mapped_column(BigInteger)
    archived: Mapped[bool] = mapped_column(server_default=text("false"))
    revision: Mapped[int] = mapped_column(server_default="1")


class BikeMedia(Base):
    __tablename__ = "bike_media"

    bike_id: Mapped[int] = mapped_column(
        ForeignKey("bikes.id", ondelete="CASCADE"), primary_key=True
    )
    glb_path: Mapped[str] = mapped_column(Text, unique=True)
    poster_path: Mapped[str] = mapped_column(Text)
    angle_paths: Mapped[list[str]] = mapped_column(JSONB)
    usdz_path: Mapped[str | None] = mapped_column(Text)
    reference_size: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    rights_record: Mapped[str] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Inventory(Base):
    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint("held >= 0 AND held <= on_hand", name="held_within_stock"),
        CheckConstraint("revision > 0", name="revision"),
    )

    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), primary_key=True)
    variant_id: Mapped[int] = mapped_column(
        ForeignKey("variants.id"), primary_key=True, index=True
    )
    on_hand: Mapped[int] = mapped_column(server_default="0")
    held: Mapped[int] = mapped_column(server_default="0")
    revision: Mapped[int] = mapped_column(server_default="1")


class LoginLimit(Base):
    __tablename__ = "login_limits"

    client: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int]


class GuestSession(Base):
    __tablename__ = "guest_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Checkout(Base):
    __tablename__ = "checkouts"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NULL) <> (guest_id IS NULL)", name="one_principal"
        ),
        Index(
            "uq_checkouts_current_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    guest_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("guest_sessions.id"), unique=True
    )
    is_current: Mapped[bool] = mapped_column(server_default=text("true"))


class Cart(Base):
    __tablename__ = "carts"
    __table_args__ = (CheckConstraint("revision > 0", name="revision"),)

    checkout_id: Mapped[UUID] = mapped_column(
        ForeignKey("checkouts.id"), primary_key=True
    )
    revision: Mapped[int] = mapped_column(server_default="1")


class CartLine(Base):
    __tablename__ = "cart_lines"
    __table_args__ = (CheckConstraint("quantity > 0", name="quantity"),)

    checkout_id: Mapped[UUID] = mapped_column(
        ForeignKey("carts.checkout_id", ondelete="CASCADE"), primary_key=True
    )
    variant_id: Mapped[int] = mapped_column(ForeignKey("variants.id"), primary_key=True)
    quantity: Mapped[int]


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (
        UniqueConstraint("source", "effective_on"),
        CheckConstraint(
            "vnd_per_usd > 0 AND vnd_per_usd < 'Infinity'::numeric",
            name="positive_rate",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    effective_on: Mapped[date]
    vnd_per_usd: Mapped[Decimal] = mapped_column(Numeric)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Quote(Base):
    __tablename__ = "quotes"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    checkout_id: Mapped[UUID] = mapped_column(ForeignKey("checkouts.id"), index=True)
    rate_id: Mapped[int | None] = mapped_column(ForeignKey("exchange_rates.id"))
    cart_revision: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
