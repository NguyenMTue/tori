"""Bind hardware fit evidence to stock lots."""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("hardware_fit_evidence", sa.Column("host_lot", sa.Text()))
    op.add_column("hardware_fit_evidence", sa.Column("attachment_lot", sa.Text()))
    op.create_check_constraint(
        op.f("ck_hardware_fit_evidence_lots"),
        "hardware_fit_evidence",
        "(host_lot IS NULL AND attachment_lot IS NULL) OR "
        "(host_lot IS NOT NULL AND attachment_lot IS NOT NULL AND "
        "btrim(host_lot) NOT IN ('', 'unverified') AND "
        "btrim(attachment_lot) NOT IN ('', 'unverified'))",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_hardware_fit_evidence_lots"), "hardware_fit_evidence")
    op.drop_column("hardware_fit_evidence", "attachment_lot")
    op.drop_column("hardware_fit_evidence", "host_lot")
