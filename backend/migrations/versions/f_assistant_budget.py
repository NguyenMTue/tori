"""Add the assistant switch and daily model usage counters."""

import sqlalchemy as sa
from alembic import op

revision = "f_assistant_budget"
down_revision = "f_real_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    settings = op.create_table(
        "assistant_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("id = 1", name="singleton"),
    )
    op.bulk_insert(settings, [{"id": 1, "enabled": True}])
    op.create_table(
        "assistant_daily_spend",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("nanodollars", sa.BigInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint("nanodollars >= 0", name="nonnegative"),
    )
    op.create_table(
        "assistant_daily_turns",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("principal", sa.Uuid(), primary_key=True),
        sa.Column("turns", sa.Integer(), nullable=False),
        sa.CheckConstraint("turns > 0", name="positive"),
    )


def downgrade() -> None:
    op.drop_table("assistant_daily_turns")
    op.drop_table("assistant_daily_spend")
    op.drop_table("assistant_settings")
