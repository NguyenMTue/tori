"""Add the shared workshop calendar and checkout bookings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    services = op.create_table(
        "services",
        sa.Column("code", sa.Text(), primary_key=True),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_vi", sa.Text(), nullable=False),
        sa.Column("minutes", sa.Integer(), nullable=False),
        sa.Column("price_vnd", sa.BigInteger(), nullable=False),
        sa.Column("assessment", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
    )
    op.bulk_insert(
        services,
        [
            {
                "code": "quick-check",
                "name_en": "Quick Check",
                "name_vi": "Kiểm tra nhanh",
                "minutes": 30,
                "price_vnd": 190000,
                "assessment": False,
            },
            {
                "code": "ride-ready",
                "name_en": "Ride Ready",
                "name_vi": "Sẵn sàng đạp xe",
                "minutes": 75,
                "price_vnd": 490000,
                "assessment": False,
            },
            {
                "code": "repair-assessment",
                "name_en": "Repair Assessment",
                "name_vi": "Đánh giá sửa chữa",
                "minutes": 30,
                "price_vnd": 0,
                "assessment": True,
            },
            {
                "code": "fit-basics",
                "name_en": "Fit Basics",
                "name_vi": "Chỉnh tư thế cơ bản",
                "minutes": 45,
                "price_vnd": 350000,
                "assessment": False,
            },
            {
                "code": "build-check",
                "name_en": "Build & Check",
                "name_vi": "Lắp ráp và kiểm tra",
                "minutes": 90,
                "price_vnd": 690000,
                "assessment": False,
            },
        ],
    )
    op.create_table(
        "workshop_days",
        sa.Column(
            "store_id", sa.Integer(), sa.ForeignKey("stores.id"), primary_key=True
        ),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("intervals", JSONB, nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "cart_services",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "checkout_id", sa.Uuid(), sa.ForeignKey("carts.checkout_id"), nullable=False
        ),
        sa.Column(
            "service_code", sa.Text(), sa.ForeignKey("services.code"), nullable=False
        ),
        sa.Column("store_id", sa.Integer(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("goods_skus", JSONB, nullable=False, server_default=sa.text("'[]'")),
        sa.Column("fit_pin", sa.Text(), nullable=True),
    )
    op.create_index(
        op.f("ix_cart_services_checkout_id"), "cart_services", ["checkout_id"]
    )
    op.create_table(
        "bookings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("cart_service_id", sa.Uuid(), nullable=False),
        sa.Column(
            "service_code", sa.Text(), sa.ForeignKey("services.code"), nullable=False
        ),
        sa.Column("service_revision", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("gross_minor", sa.BigInteger(), nullable=False),
        sa.Column("discount_minor", sa.BigInteger(), nullable=False),
        sa.Column("net_minor", sa.BigInteger(), nullable=False),
        sa.Column("fit_pin", sa.Text(), nullable=True),
        sa.Column("policy", JSONB, nullable=False),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["store_id", "day"], ["workshop_days.store_id", "workshop_days.day"]
        ),
        sa.CheckConstraint("starts_at < ends_at", name=op.f("ck_bookings_interval")),
        sa.CheckConstraint(
            "gross_minor >= discount_minor AND discount_minor >= 0 AND net_minor = gross_minor - discount_minor",
            name=op.f("ck_bookings_price"),
        ),
    )
    op.create_index(op.f("ix_bookings_order_id"), "bookings", ["order_id"])
    op.create_index(op.f("ix_bookings_store_id_day"), "bookings", ["store_id", "day"])
    op.create_table(
        "booking_units",
        sa.Column(
            "booking_id", sa.Uuid(), sa.ForeignKey("bookings.id"), primary_key=True
        ),
        sa.Column(
            "unit_id", sa.Uuid(), sa.ForeignKey("order_units.id"), primary_key=True
        ),
        sa.Column(
            "fitted", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.create_index(op.f("ix_booking_units_unit_id"), "booking_units", ["unit_id"])


def downgrade() -> None:
    op.drop_table("booking_units")
    op.drop_table("bookings")
    op.drop_table("cart_services")
    op.drop_table("workshop_days")
    op.drop_table("services")
