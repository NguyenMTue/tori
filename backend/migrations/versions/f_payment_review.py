"""Schedule refund checks fairly and record why a payment needs staff review."""

import sqlalchemy as sa
from alembic import op

revision = "f_payment_review"
down_revision = "f_real_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payments", sa.Column("review_reason", sa.Text()))
    op.add_column("refunds", sa.Column("review_reason", sa.Text()))
    op.add_column(
        "refunds",
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("refunds", "next_attempt_at")
    op.drop_column("refunds", "review_reason")
    op.drop_column("payments", "review_reason")
