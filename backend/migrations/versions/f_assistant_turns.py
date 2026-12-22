"""Record assistant turns without their text and make both spend caps settings."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f_assistant_turns"
down_revision = "f_assistant_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "assistant_settings",
        sa.Column(
            "daily_nanodollars",
            sa.BigInteger(),
            nullable=False,
            server_default="500000000",
        ),
    )
    op.add_column(
        "assistant_settings",
        sa.Column(
            "monthly_nanodollars",
            sa.BigInteger(),
            nullable=False,
            server_default="5000000000",
        ),
    )
    op.create_check_constraint(
        "caps",
        "assistant_settings",
        "daily_nanodollars >= 0 AND monthly_nanodollars >= 0",
    )
    op.create_table(
        "assistant_turns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
        sa.Column("mode", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("tools", JSONB(), nullable=False),
        sa.Column("stops", JSONB(), nullable=False),
        sa.Column("milliseconds", sa.Integer(), nullable=False),
        sa.Column("nanodollars", sa.BigInteger(), nullable=False),
        sa.Column("helpful", sa.Boolean()),
        sa.CheckConstraint(
            "mode IN ('model', 'handover', 'fallback', 'stopped')", name="mode"
        ),
    )
    op.create_index("ix_assistant_turns_at", "assistant_turns", ["at"])


def downgrade() -> None:
    op.drop_table("assistant_turns")
    op.drop_constraint("caps", "assistant_settings")
    op.drop_column("assistant_settings", "monthly_nanodollars")
    op.drop_column("assistant_settings", "daily_nanodollars")
