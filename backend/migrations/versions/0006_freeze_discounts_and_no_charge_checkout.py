"""Freeze discounts and no-charge checkout."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "discount_codes",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("value", sa.BigInteger(), nullable=False),
        sa.Column("stackable", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "(kind = 'percent' AND value BETWEEN 1 AND 10000) OR (kind = 'fixed' AND value > 0)",
            name=op.f("ck_discount_codes_value"),
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR starts_at < ends_at",
            name=op.f("ck_discount_codes_window"),
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_discount_codes")),
    )
    op.create_table(
        "discount_policy",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cap_bps", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "id = 1 AND cap_bps BETWEEN 0 AND 10000 AND revision > 0",
            name=op.f("ck_discount_policy_singleton"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_discount_policy")),
    )
    op.create_table(
        "payments",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.Text(), nullable=False),
        sa.Column("expected_minor", sa.BigInteger(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "(expected_minor = 0) = (state = 'no_charge')",
            name=op.f("ck_payments_no_charge_amount"),
        ),
        sa.CheckConstraint(
            "expected_minor >= 0", name=op.f("ck_payments_nonnegative_amount")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_payments_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("order_id", name=op.f("pk_payments")),
    )
    op.execute("INSERT INTO discount_policy (id, cap_bps) VALUES (1, 3000)")
    op.execute(
        "INSERT INTO payments (order_id, currency, expected_minor, state) "
        "SELECT id, currency, total_minor, CASE "
        "WHEN total_minor = 0 THEN 'no_charge' "
        "WHEN state = 'kept' THEN 'captured' "
        "WHEN EXISTS (SELECT 1 FROM capture_decisions c "
        "WHERE c.order_id = orders.id AND c.outcome = 'reversal') THEN 'reversal_due' "
        "WHEN state = 'closed' THEN 'closed' ELSE 'pending' END FROM orders"
    )
    op.add_column(
        "order_units", sa.Column("discount_minor", sa.BigInteger(), nullable=True)
    )
    op.add_column("order_units", sa.Column("net_minor", sa.BigInteger(), nullable=True))
    op.execute("UPDATE order_units SET discount_minor = 0, net_minor = gross_minor")
    op.alter_column("order_units", "discount_minor", nullable=False)
    op.alter_column("order_units", "net_minor", nullable=False)
    op.create_check_constraint(
        op.f("ck_order_units_net_amount"),
        "order_units",
        "discount_minor >= 0 AND net_minor >= 0 AND discount_minor + net_minor = gross_minor",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_order_units_net_amount"), "order_units", type_="check")
    op.drop_column("order_units", "net_minor")
    op.drop_column("order_units", "discount_minor")
    op.drop_table("payments")
    op.drop_table("discount_policy")
    op.drop_table("discount_codes")
