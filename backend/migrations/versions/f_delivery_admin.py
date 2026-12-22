"""Manage delivery localities and archive shipping weight bands."""

import sqlalchemy as sa
from alembic import op

revision = "f_delivery_admin"
down_revision = "f_real_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("delivery_localities", sa.Column("name_vi", sa.Text()))
    op.add_column("delivery_localities", sa.Column("name_en", sa.Text()))
    op.add_column(
        "delivery_localities",
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "delivery_localities",
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "shipping_weight_bands",
        sa.Column("active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE delivery_localities IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM delivery_localities
                WHERE name_vi IS NOT NULL OR name_en IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Cannot discard delivery area names';
            END IF;
        END $$
    """)
    op.execute("DELETE FROM shipping_weight_bands WHERE NOT active")
    op.execute(
        "UPDATE delivery_coverage SET active = false WHERE locality IN "
        "(SELECT code FROM delivery_localities WHERE NOT active)"
    )
    op.drop_column("shipping_weight_bands", "active")
    op.drop_column("delivery_localities", "revision")
    op.drop_column("delivery_localities", "active")
    op.drop_column("delivery_localities", "name_en")
    op.drop_column("delivery_localities", "name_vi")
