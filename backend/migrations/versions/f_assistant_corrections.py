"""Record why sentences of an assistant answer were replaced, without their text."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f_assistant_corrections"
down_revision = "f_assistant_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "assistant_turns",
        sa.Column("corrections", JSONB(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("assistant_turns", "corrections")
