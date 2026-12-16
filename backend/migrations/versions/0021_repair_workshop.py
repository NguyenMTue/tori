"""Support free assessment bookings and store-settled repairs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0021"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("bookings", "order_id", nullable=True)
    op.alter_column("bookings", "cart_service_id", nullable=True)
    op.create_table(
        "assessments",
        sa.Column(
            "booking_id", sa.Uuid(), sa.ForeignKey("bookings.id"), primary_key=True
        ),
        sa.Column("principal", sa.Uuid(), nullable=False),
        sa.Column("request_key", sa.Text(), nullable=False),
        sa.Column("request_data", JSONB(), nullable=False),
        sa.Column("response_data", JSONB(), nullable=False),
        sa.Column("events", JSONB(), nullable=False, server_default=sa.text("'[]'")),
        sa.UniqueConstraint("principal", "request_key"),
    )
    op.create_table(
        "repair_quotes",
        sa.Column(
            "assessment_id",
            sa.Uuid(),
            sa.ForeignKey("assessments.booking_id"),
            primary_key=True,
        ),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True)),
        sa.Column("decision", sa.Text()),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decided_by", sa.Uuid()),
        sa.Column(
            "work_booking_id", sa.Uuid(), sa.ForeignKey("bookings.id"), unique=True
        ),
    )
    op.create_table(
        "repair_lines",
        sa.Column("assessment_id", sa.Uuid(), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("ordinal", sa.Integer(), primary_key=True),
        sa.Column("scope", JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id", "version"],
            ["repair_quotes.assessment_id", "repair_quotes.version"],
        ),
    )
    op.create_table(
        "repair_stock_movements",
        sa.Column("assessment_id", sa.Uuid(), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("operation", sa.Text(), primary_key=True),
        sa.Column("store_id", sa.Integer(), primary_key=True),
        sa.Column("variant_id", sa.Integer(), primary_key=True),
        sa.Column("lot", sa.Text(), primary_key=True),
        sa.Column("physical_delta", sa.Integer(), nullable=False),
        sa.Column("held_delta", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assessment_id", "version"],
            ["repair_quotes.assessment_id", "repair_quotes.version"],
        ),
        sa.ForeignKeyConstraint(
            ["store_id", "variant_id", "lot"],
            ["inventory.store_id", "inventory.variant_id", "inventory.lot"],
        ),
        sa.CheckConstraint(
            "physical_delta <> 0 OR held_delta <> 0",
            name=op.f("ck_repair_stock_movements_nonzero_delta"),
        ),
    )


def downgrade() -> None:
    op.drop_table("repair_stock_movements")
    op.drop_table("repair_lines")
    op.drop_table("repair_quotes")
    op.drop_table("assessments")
    op.alter_column("bookings", "cart_service_id", nullable=False)
    op.alter_column("bookings", "order_id", nullable=False)
