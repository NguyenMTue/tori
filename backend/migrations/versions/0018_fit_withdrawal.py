"""Record remedies and fulfilment stops for withdrawn fits."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from tori.fit_withdrawal import reconcile_withdrawal
from tori.models import HardwareFitEvidence

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fit_notices",
        sa.Column(
            "booking_id", sa.Uuid(), sa.ForeignKey("bookings.id"), primary_key=True
        ),
        sa.Column(
            "evidence_id",
            sa.Integer(),
            sa.ForeignKey("hardware_fit_evidence.id"),
            nullable=False,
        ),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_by", sa.Uuid()),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("resolution", postgresql.JSONB(none_as_null=True)),
        sa.Column("staff_attestation", postgresql.JSONB(none_as_null=True)),
    )
    if op.get_context().as_sql:
        op.execute("""
            DO $$ BEGIN
                IF EXISTS (
                    SELECT 1 FROM hardware_fit_evidence WHERE withdrawn_at IS NOT NULL
                ) THEN
                    RAISE EXCEPTION 'Run 0018 online to reconcile withdrawn fit evidence';
                END IF;
            END $$
        """)
        return
    with Session(bind=op.get_bind()) as db, db.begin():
        withdrawn = list(
            db.scalars(
                sa.select(HardwareFitEvidence.id)
                .where(HardwareFitEvidence.withdrawn_at.is_not(None))
                .order_by(HardwareFitEvidence.id)
            )
        )
        for evidence_id in withdrawn:
            if reconcile_withdrawal(db, evidence_id) is None:
                raise RuntimeError(
                    "Retry fit withdrawal migration with checkout paused"
                )


def downgrade() -> None:
    op.drop_table("fit_notices")
