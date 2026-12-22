"""Bind each shopping proposal to one session, cart and variant snapshot."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f_assistant"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cart_proposals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "checkout_id",
            sa.Uuid(),
            sa.ForeignKey("carts.checkout_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("principal", sa.Uuid(), nullable=False),
        sa.Column("session_hash", sa.LargeBinary(), nullable=False),
        sa.Column("cart_revision", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        sa.Column("options", JSONB(), nullable=False),
        sa.Column("variant_revision", sa.Integer(), nullable=False),
        sa.Column("unit_vnd", sa.BigInteger(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("previous_quantity", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE cart_proposals IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM cart_proposals
                WHERE NOT consumed AND expires_at > clock_timestamp()
            ) THEN
                RAISE EXCEPTION 'Cannot discard cart proposals';
            END IF;
        END $$
    """)
    op.drop_table("cart_proposals")
