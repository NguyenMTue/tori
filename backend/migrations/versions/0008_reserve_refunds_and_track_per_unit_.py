"""Reserve refunds and track per-unit returns."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_actions",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("digest", sa.Text(), nullable=False),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_order_actions_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("order_id", "key", name=op.f("pk_order_actions")),
    )
    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("intent_id", sa.Text(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column(
            "includes_delivery_fee",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default="due", nullable=False),
        sa.CheckConstraint("amount_minor > 0", name=op.f("ck_refunds_positive_amount")),
        sa.ForeignKeyConstraint(
            ["intent_id"],
            ["capture_decisions.intent_id"],
            name=op.f("fk_refunds_intent_id_capture_decisions"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_refunds_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refunds")),
        sa.UniqueConstraint("operation", name=op.f("uq_refunds_operation")),
    )
    op.create_index(
        op.f("ix_refunds_intent_id"), "refunds", ["intent_id"], unique=False
    )
    op.create_index(op.f("ix_refunds_order_id"), "refunds", ["order_id"], unique=False)
    op.create_index(
        "uq_refunds_delivery_fee",
        "refunds",
        ["intent_id"],
        unique=True,
        postgresql_where=sa.text("includes_delivery_fee"),
    )
    op.create_table(
        "refund_attempts",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("refund_id", sa.Uuid(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("first_sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider_refund_id", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["refund_id"],
            ["refunds.id"],
            name=op.f("fk_refund_attempts_refund_id_refunds"),
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_refund_attempts")),
        sa.UniqueConstraint(
            "provider_refund_id", name=op.f("uq_refund_attempts_provider_refund_id")
        ),
        sa.UniqueConstraint(
            "refund_id",
            "generation",
            name=op.f("uq_refund_attempts_refund_id_generation"),
        ),
    )
    op.create_table(
        "refund_units",
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("refund_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["refund_id"],
            ["refunds.id"],
            name=op.f("fk_refund_units_refund_id_refunds"),
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["order_units.id"],
            name=op.f("fk_refund_units_unit_id_order_units"),
        ),
        sa.PrimaryKeyConstraint("unit_id", name=op.f("pk_refund_units")),
    )
    op.create_index(
        op.f("ix_refund_units_refund_id"), "refund_units", ["refund_id"], unique=False
    )
    op.create_table(
        "return_claims",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cutoff_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("condition", sa.Text(), nullable=True),
        sa.Column("verified_issue", sa.Text(), nullable=True),
        sa.Column("inspection_reason", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_return_claims_order_id_orders")
        ),
        sa.ForeignKeyConstraint(
            ["unit_id"],
            ["order_units.id"],
            name=op.f("fk_return_claims_unit_id_order_units"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_return_claims")),
    )
    op.create_index(
        op.f("ix_return_claims_order_id"), "return_claims", ["order_id"], unique=False
    )
    op.create_index(
        "uq_return_claims_active_unit",
        "return_claims",
        ["unit_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('requested', 'approved', 'received', 'completed')"
        ),
    )
    op.add_column(
        "order_units",
        sa.Column("disposition", sa.Text(), server_default="active", nullable=False),
    )
    op.add_column(
        "payments",
        sa.Column(
            "refund_generation", sa.Integer(), server_default="0", nullable=False
        ),
    )
    op.add_column(
        "payments",
        sa.Column("refund_lease_until", sa.DateTime(timezone=True), nullable=True),
    )

    op.execute("""
        INSERT INTO refunds (id, order_id, intent_id, operation, amount_minor, includes_delivery_fee)
        SELECT gen_random_uuid(), c.order_id, c.intent_id, 'reversal:' || c.intent_id,
            c.amount_minor, coalesce((o.snapshot->'quote'->>'fee_minor')::bigint, 0) > 0
        FROM capture_decisions c JOIN orders o ON o.id = c.order_id
        WHERE c.outcome = 'reversal'
    """)


def downgrade() -> None:
    op.drop_column("payments", "refund_lease_until")
    op.drop_column("payments", "refund_generation")
    op.drop_column("order_units", "disposition")
    op.drop_index(
        "uq_return_claims_active_unit",
        table_name="return_claims",
        postgresql_where=sa.text(
            "status IN ('requested', 'approved', 'received', 'completed')"
        ),
    )
    op.drop_index(op.f("ix_return_claims_order_id"), table_name="return_claims")
    op.drop_table("return_claims")
    op.drop_index(op.f("ix_refund_units_refund_id"), table_name="refund_units")
    op.drop_table("refund_units")
    op.drop_table("refund_attempts")
    op.drop_index(
        "uq_refunds_delivery_fee",
        table_name="refunds",
        postgresql_where=sa.text("includes_delivery_fee"),
    )
    op.drop_index(op.f("ix_refunds_order_id"), table_name="refunds")
    op.drop_index(op.f("ix_refunds_intent_id"), table_name="refunds")
    op.drop_table("refunds")
    op.drop_table("order_actions")
