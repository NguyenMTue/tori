"""Give a guest conversation its own identity and a turn a proof of who got it."""

import sqlalchemy as sa
from alembic import op

revision = "f_assistant_identity"
down_revision = "f_assistant_turns"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "guest_sessions",
        sa.Column(
            "conversation",
            sa.Uuid(),
            nullable=False,
            server_default=sa.func.gen_random_uuid(),
        ),
    )
    op.add_column("assistant_turns", sa.Column("owner_proof", sa.LargeBinary()))


def downgrade() -> None:
    op.drop_column("assistant_turns", "owner_proof")
    op.drop_column("guest_sessions", "conversation")
