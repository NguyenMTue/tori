"""Bind cash tender, settlement and failed-delivery state to checkout orders."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f_cash"
down_revision = "f_delivery_admin"
branch_labels = None
depends_on = None

shipment_status = (
    "status IN ('reserved', 'preparing', 'shipped', 'delivered', 'cancelled'"
)


def upgrade() -> None:
    op.add_column(
        "payments",
        sa.Column("method", sa.Text(), server_default="card", nullable=False),
    )
    op.execute("UPDATE payments SET method = 'no_charge' WHERE state = 'no_charge'")
    op.create_check_constraint(
        op.f("ck_payments_method"),
        "payments",
        """
        (method = 'card' AND expected_minor > 0 AND state NOT IN ('cash_due', 'cash_received', 'void'))
        OR (method = 'no_charge' AND state = 'no_charge')
        OR (method IN ('cash_pickup', 'cash_delivery') AND currency = 'VND'
            AND expected_minor > 0 AND state IN ('cash_due', 'cash_received', 'void')
            AND provider_session_id IS NULL AND provider_intent_id IS NULL)
        """,
    )
    op.create_index(
        "ix_payments_cash_due",
        "payments",
        ["order_id"],
        postgresql_where=sa.text("state = 'cash_due'"),
    )
    op.alter_column("capture_decisions", "intent_id", new_column_name="settlement_key")
    op.alter_column("refunds", "intent_id", new_column_name="settlement_key")
    op.execute("ALTER INDEX ix_refunds_intent_id RENAME TO ix_refunds_settlement_key")
    op.execute(
        "ALTER TABLE refunds RENAME CONSTRAINT fk_refunds_intent_id_capture_decisions "
        "TO fk_refunds_settlement_key_capture_decisions"
    )
    op.add_column(
        "capture_decisions",
        sa.Column("source", sa.Text(), server_default="stripe", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_capture_decisions_source"),
        "capture_decisions",
        "(source = 'stripe' AND settlement_key NOT LIKE 'cash:%') OR "
        "(source = 'cash' AND outcome = 'sale' AND settlement_key LIKE 'cash:%')",
    )
    op.add_column(
        "shipments",
        sa.Column(
            "cash_delivery_attempts", sa.Integer(), server_default="0", nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_shipments_cash_attempts"),
        "shipments",
        "cash_delivery_attempts BETWEEN 0 AND 2",
    )
    op.drop_constraint(op.f("ck_shipments_status"), "shipments", type_="check")
    op.create_check_constraint(
        op.f("ck_shipments_status"),
        "shipments",
        shipment_status + ", 'returning', 'returned')",
    )
    op.add_column("order_history", sa.Column("details", JSONB(), nullable=True))


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM payments WHERE method IN ('cash_pickup', 'cash_delivery'))"
        )
    ):
        raise RuntimeError("Downgrade would lose cash order records")
    op.drop_column("order_history", "details")
    op.drop_constraint(op.f("ck_shipments_status"), "shipments", type_="check")
    op.create_check_constraint(
        op.f("ck_shipments_status"), "shipments", shipment_status + ")"
    )
    op.drop_constraint(op.f("ck_shipments_cash_attempts"), "shipments", type_="check")
    op.drop_column("shipments", "cash_delivery_attempts")
    op.drop_constraint(
        op.f("ck_capture_decisions_source"), "capture_decisions", type_="check"
    )
    op.drop_column("capture_decisions", "source")
    op.execute("ALTER INDEX ix_refunds_settlement_key RENAME TO ix_refunds_intent_id")
    op.execute(
        "ALTER TABLE refunds RENAME CONSTRAINT fk_refunds_settlement_key_capture_decisions "
        "TO fk_refunds_intent_id_capture_decisions"
    )
    op.alter_column("refunds", "settlement_key", new_column_name="intent_id")
    op.alter_column("capture_decisions", "settlement_key", new_column_name="intent_id")
    op.drop_index("ix_payments_cash_due", table_name="payments")
    op.drop_constraint(op.f("ck_payments_method"), "payments", type_="check")
    op.drop_column("payments", "method")
