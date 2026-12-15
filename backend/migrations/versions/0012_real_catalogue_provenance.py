"""Preserve catalogue provenance and support unverified prices."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "products",
        sa.Column("provenance", JSONB(), nullable=False, server_default="{}"),
    )
    op.alter_column(
        "variants", "price_vnd", existing_type=sa.BigInteger(), nullable=True
    )


def downgrade() -> None:
    # PostgreSQL refuses the downgrade if unpriced records exist.
    op.alter_column(
        "variants", "price_vnd", existing_type=sa.BigInteger(), nullable=False
    )
    op.drop_column("products", "provenance")
