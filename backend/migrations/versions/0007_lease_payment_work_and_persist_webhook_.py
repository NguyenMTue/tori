"""Lease payment work and persist webhook inbox."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_inbox",
        sa.Column("event_id", sa.Text(), nullable=False),
        sa.Column("object_id", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column("lease_generation", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "next_run_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("event_id", name=op.f("pk_event_inbox")),
    )
    op.create_index(
        "ix_event_inbox_ready", "event_inbox", ["status", "next_run_at"], unique=False
    )
    op.add_column(
        "outbox_jobs",
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
    )
    op.add_column(
        "outbox_jobs",
        sa.Column("lease_generation", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "outbox_jobs",
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "outbox_jobs",
        sa.Column(
            "next_run_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
    )
    op.add_column(
        "payments", sa.Column("provider_session_id", sa.Text(), nullable=True)
    )
    op.add_column("payments", sa.Column("provider_intent_id", sa.Text(), nullable=True))
    op.add_column(
        "payments",
        sa.Column("first_sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "payments",
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_unique_constraint(
        op.f("uq_payments_provider_intent_id"), "payments", ["provider_intent_id"]
    )
    op.create_unique_constraint(
        op.f("uq_payments_provider_session_id"), "payments", ["provider_session_id"]
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("uq_payments_provider_session_id"), "payments", type_="unique"
    )
    op.drop_constraint(
        op.f("uq_payments_provider_intent_id"), "payments", type_="unique"
    )
    op.drop_column("payments", "last_checked_at")
    op.drop_column("payments", "first_sent_at")
    op.drop_column("payments", "provider_intent_id")
    op.drop_column("payments", "provider_session_id")
    op.drop_column("outbox_jobs", "next_run_at")
    op.drop_column("outbox_jobs", "lease_until")
    op.drop_column("outbox_jobs", "lease_generation")
    op.drop_column("outbox_jobs", "status")
    op.drop_index("ix_event_inbox_ready", table_name="event_inbox")
    op.drop_table("event_inbox")
