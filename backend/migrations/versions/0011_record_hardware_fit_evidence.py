"""record hardware fit evidence."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hardware_fit_evidence",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("host_variant_id", sa.Integer(), nullable=False),
        sa.Column("attachment_variant_id", sa.Integer(), nullable=False),
        sa.Column("host_revision", sa.Integer(), nullable=False),
        sa.Column("attachment_revision", sa.Integer(), nullable=False),
        sa.Column("interface", sa.Text(), nullable=False),
        sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["attachment_variant_id"],
            ["variants.id"],
            name=op.f("fk_hardware_fit_evidence_attachment_variant_id_variants"),
        ),
        sa.ForeignKeyConstraint(
            ["host_variant_id"],
            ["variants.id"],
            name=op.f("fk_hardware_fit_evidence_host_variant_id_variants"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_hardware_fit_evidence")),
    )
    op.create_index(
        op.f("ix_hardware_fit_evidence_host_variant_id"),
        "hardware_fit_evidence",
        ["host_variant_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_hardware_fit_evidence_host_variant_id"),
        table_name="hardware_fit_evidence",
    )
    op.drop_table("hardware_fit_evidence")
