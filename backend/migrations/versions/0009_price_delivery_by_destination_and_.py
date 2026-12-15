"""Price delivery by destination and basket weight."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("delivery_coverage", "fee_vnd", server_default="0")
    op.create_table(
        "shipping_weight_bands",
        sa.Column("locality", sa.Text(), nullable=False),
        sa.Column("max_weight_grams", sa.BigInteger(), nullable=False),
        sa.Column("fee_vnd", sa.BigInteger(), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "max_weight_grams > 0 AND fee_vnd >= 0 AND revision > 0",
            name=op.f("ck_shipping_weight_bands_terms"),
        ),
        sa.ForeignKeyConstraint(
            ["locality"],
            ["delivery_localities.code"],
            name=op.f("fk_shipping_weight_bands_locality_delivery_localities"),
        ),
        sa.PrimaryKeyConstraint(
            "locality", "max_weight_grams", name=op.f("pk_shipping_weight_bands")
        ),
    )
    op.add_column("variants", sa.Column("weight_grams", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_variants_weight_grams"), "variants", "weight_grams > 0"
    )


def downgrade() -> None:
    op.alter_column("delivery_coverage", "fee_vnd", server_default=None)
    op.drop_constraint(op.f("ck_variants_weight_grams"), "variants", type_="check")
    op.drop_column("variants", "weight_grams")
    op.drop_table("shipping_weight_bands")
