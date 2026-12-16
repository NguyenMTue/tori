"""Audit inventory operations and role changes outside order workflows."""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "desk_stock_movements",
        sa.Column("store_id", sa.Integer(), primary_key=True),
        sa.Column("variant_id", sa.Integer(), primary_key=True),
        sa.Column("lot", sa.Text(), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["store_id", "variant_id", "lot"],
            ["inventory.store_id", "inventory.variant_id", "inventory.lot"],
        ),
        sa.CheckConstraint("delta <> 0", name="nonzero_delta"),
    )
    op.create_table(
        "desk_role_changes",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("previous_role", sa.Text(), nullable=False),
        sa.Column("previous_store_id", sa.Integer(), sa.ForeignKey("stores.id")),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("store_id", sa.Integer(), sa.ForeignKey("stores.id")),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM desk_role_changes)
                OR EXISTS (SELECT 1 FROM desk_stock_movements) THEN
                RAISE EXCEPTION 'Cannot discard staff desk audit records';
            END IF;
        END $$
    """)
    op.drop_table("desk_role_changes")
    op.drop_table("desk_stock_movements")
