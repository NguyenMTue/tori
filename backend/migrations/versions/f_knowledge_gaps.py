"""Questions that the assistant could not answer, for staff to teach it."""

import sqlalchemy as sa
from alembic import op

revision = "f_knowledge_gaps"
down_revision = "f_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_gaps",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("turn_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("before", sa.Text()),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "resolved", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.CheckConstraint(
            "reason IN ('unknown', 'handover', 'fallback', 'unhelpful')", name="reason"
        ),
        # The turns go after 90 days, and the text of their questions with them.
        sa.ForeignKeyConstraint(
            ["turn_id"], ["assistant_turns.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("turn_id"),
    )
    op.add_column("assistant_exchanges", sa.Column("turn_id", sa.Uuid()))


def downgrade() -> None:
    op.drop_column("assistant_exchanges", "turn_id")
    op.drop_table("knowledge_gaps")
