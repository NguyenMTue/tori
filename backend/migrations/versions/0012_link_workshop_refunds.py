"""Link service refund obligations to bookings."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("refunds", sa.Column("booking_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_refunds_booking_id_bookings"),
        "refunds",
        "bookings",
        ["booking_id"],
        ["id"],
    )
    op.create_index(op.f("ix_refunds_booking_id"), "refunds", ["booking_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_refunds_booking_id"), table_name="refunds")
    op.drop_constraint(
        op.f("fk_refunds_booking_id_bookings"), "refunds", type_="foreignkey"
    )
    op.drop_column("refunds", "booking_id")
