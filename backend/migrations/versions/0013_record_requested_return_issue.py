"""Record the customer's stated return issue separately from inspection."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("return_claims", sa.Column("issue", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("return_claims", "issue")
