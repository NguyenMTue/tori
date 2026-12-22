"""Keep the last assistant turns with the session that asked them."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f_assistant_memory"
down_revision = "f_assistant_budget"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assistant_exchanges",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "session_hash",
            sa.LargeBinary(),
            sa.ForeignKey("sessions.token_hash", ondelete="CASCADE"),
        ),
        sa.Column(
            "guest_id",
            sa.Uuid(),
            sa.ForeignKey("guest_sessions.id", ondelete="CASCADE"),
        ),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("product_ids", JSONB(), nullable=False),
        sa.CheckConstraint(
            "(session_hash IS NULL) <> (guest_id IS NULL)", name="one_session"
        ),
    )
    op.create_index(
        "ix_assistant_exchanges_session_hash", "assistant_exchanges", ["session_hash"]
    )
    op.create_index(
        "ix_assistant_exchanges_guest_id", "assistant_exchanges", ["guest_id"]
    )


def downgrade() -> None:
    op.drop_table("assistant_exchanges")
