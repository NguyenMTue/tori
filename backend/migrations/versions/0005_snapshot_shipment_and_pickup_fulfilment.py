"""Snapshot shipment and pickup fulfilment."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "pickup_slots",
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "delivery_coverage",
        sa.Column(
            "service_days",
            postgresql.JSONB(),
            server_default=sa.text("'[0,1,2,3,4,5,6]'"),
            nullable=False,
        ),
    )
    op.create_table(
        "order_history",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_order_history_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_history")),
        sa.UniqueConstraint(
            "order_id", "operation", name=op.f("uq_order_history_order_id_operation")
        ),
    )
    op.create_table(
        "order_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("size", sa.Text(), nullable=False),
        sa.Column("finish", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "quantity > 0 AND unit_minor >= 0", name=op.f("ck_order_lines_amounts")
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_order_lines_order_id_orders")
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["variants.id"],
            name=op.f("fk_order_lines_variant_id_variants"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_lines")),
        sa.UniqueConstraint(
            "order_id", "variant_id", name=op.f("uq_order_lines_order_id_variant_id")
        ),
    )
    op.create_table(
        "shipments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("promised_on", sa.Date(), nullable=False),
        sa.Column("coverage_revision", sa.Integer(), nullable=False),
        sa.Column("fee_vnd", sa.BigInteger(), nullable=False),
        sa.Column("tracking", sa.Text(), nullable=True),
        sa.Column("shipped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('reserved', 'preparing', 'shipped', 'delivered', 'cancelled')",
            name=op.f("ck_shipments_status"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_shipments_order_id_orders")
        ),
        sa.ForeignKeyConstraint(
            ["store_id"], ["stores.id"], name=op.f("fk_shipments_store_id_stores")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shipments")),
        sa.UniqueConstraint(
            "order_id", "store_id", name=op.f("uq_shipments_order_id_store_id")
        ),
    )
    op.create_table(
        "transfers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("source_store_id", sa.Integer(), nullable=False),
        sa.Column("destination_store_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status IN ('reserved', 'allocated', 'in_transit', 'arrived', 'cancelled')",
            name=op.f("ck_transfers_status"),
        ),
        sa.CheckConstraint(
            "source_store_id <> destination_store_id",
            name=op.f("ck_transfers_distinct_stores"),
        ),
        sa.ForeignKeyConstraint(
            ["destination_store_id"],
            ["stores.id"],
            name=op.f("fk_transfers_destination_store_id_stores"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_transfers_order_id_orders")
        ),
        sa.ForeignKeyConstraint(
            ["received_by"], ["users.id"], name=op.f("fk_transfers_received_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["source_store_id"],
            ["stores.id"],
            name=op.f("fk_transfers_source_store_id_stores"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transfers")),
        sa.UniqueConstraint(
            "order_id",
            "source_store_id",
            name=op.f("uq_transfers_order_id_source_store_id"),
        ),
    )
    op.create_table(
        "order_units",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("line_id", sa.Uuid(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("source_store_id", sa.Integer(), nullable=False),
        sa.Column("shipment_id", sa.Uuid(), nullable=True),
        sa.Column("pickup_store_id", sa.Integer(), nullable=True),
        sa.Column("transfer_id", sa.Uuid(), nullable=True),
        sa.Column("gross_minor", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "(shipment_id IS NULL) <> (pickup_store_id IS NULL) AND (transfer_id IS NULL OR pickup_store_id IS NOT NULL)",
            name=op.f("ck_order_units_fulfilment_path"),
        ),
        sa.CheckConstraint(
            "ordinal > 0 AND gross_minor >= 0", name=op.f("ck_order_units_amounts")
        ),
        sa.ForeignKeyConstraint(
            ["line_id"],
            ["order_lines.id"],
            name=op.f("fk_order_units_line_id_order_lines"),
        ),
        sa.ForeignKeyConstraint(
            ["pickup_store_id"],
            ["stores.id"],
            name=op.f("fk_order_units_pickup_store_id_stores"),
        ),
        sa.ForeignKeyConstraint(
            ["shipment_id"],
            ["shipments.id"],
            name=op.f("fk_order_units_shipment_id_shipments"),
        ),
        sa.ForeignKeyConstraint(
            ["source_store_id"],
            ["stores.id"],
            name=op.f("fk_order_units_source_store_id_stores"),
        ),
        sa.ForeignKeyConstraint(
            ["transfer_id"],
            ["transfers.id"],
            name=op.f("fk_order_units_transfer_id_transfers"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_units")),
        sa.UniqueConstraint(
            "line_id", "ordinal", name=op.f("uq_order_units_line_id_ordinal")
        ),
    )
    op.create_index(
        op.f("ix_order_units_shipment_id"), "order_units", ["shipment_id"], unique=False
    )
    op.create_index(
        op.f("ix_order_units_transfer_id"), "order_units", ["transfer_id"], unique=False
    )
    op.add_column(
        "orders",
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
    )

    op.execute("""
        INSERT INTO shipments (
            id, order_id, store_id, status, promised_on, coverage_revision, fee_vnd
        )
        SELECT gen_random_uuid(), o.id, (route->>'store_id')::integer,
            CASE WHEN o.state = 'kept' THEN 'preparing' ELSE 'reserved' END,
            (route->>'promised_on')::date, (route->>'coverage_revision')::integer,
            (route->>'fee_vnd')::bigint
        FROM orders o
        CROSS JOIN LATERAL jsonb_array_elements(
            o.snapshot->'quote'->'delivery_routes'
        ) AS route
    """)
    op.execute("""
        INSERT INTO transfers (
            id, order_id, source_store_id, destination_store_id, status
        )
        SELECT gen_random_uuid(), source.order_id, source.origin, source.destination,
            source.status
        FROM (
            SELECT DISTINCT o.id AS order_id, (a->>'store_id')::integer AS origin,
                (o.snapshot->'quote'->>'pickup_store_id')::integer AS destination,
                CASE WHEN o.state = 'kept' THEN 'allocated' ELSE 'reserved' END AS status
            FROM orders o
            CROSS JOIN LATERAL jsonb_array_elements(o.snapshot->'quote'->'allocations') AS a
            WHERE (a->>'store_id')::integer <>
                (o.snapshot->'quote'->>'pickup_store_id')::integer
        ) AS source
    """)
    op.execute("""
        INSERT INTO order_lines (
            id, order_id, variant_id, sku, name, size, finish, quantity, unit_minor
        )
        SELECT gen_random_uuid(), o.id, v.id, item->>'sku',
            coalesce(label.name, item->>'sku'), item->>'size', item->>'finish',
            (item->>'quantity')::integer, (price.a->>'unit_minor')::bigint
        FROM orders o
        CROSS JOIN LATERAL jsonb_array_elements(o.snapshot->'cart'->'lines') AS item
        JOIN variants v ON v.id = (item->>'variant_id')::integer
        LEFT JOIN bike_translations label
            ON label.bike_id = v.bike_id
            AND label.locale = o.snapshot->'request'->>'locale'
        CROSS JOIN LATERAL (
            SELECT a FROM jsonb_array_elements(o.snapshot->'quote'->'allocations') AS a
            WHERE (a->>'variant_id')::integer = v.id
            LIMIT 1
        ) AS price
    """)
    op.execute("""
        INSERT INTO order_units (
            id, line_id, ordinal, source_store_id, shipment_id, pickup_store_id,
            transfer_id, gross_minor
        )
        SELECT gen_random_uuid(), l.id,
            row_number() OVER (PARTITION BY l.id ORDER BY a.position, unit.number),
            (a.value->>'store_id')::integer, s.id,
            (o.snapshot->'quote'->>'pickup_store_id')::integer, t.id, l.unit_minor
        FROM orders o
        CROSS JOIN LATERAL jsonb_array_elements(o.snapshot->'quote'->'allocations')
            WITH ORDINALITY AS a(value, position)
        CROSS JOIN LATERAL generate_series(1, (a.value->>'quantity')::integer) AS unit(number)
        JOIN order_lines l ON l.order_id = o.id
            AND l.variant_id = (a.value->>'variant_id')::integer
        LEFT JOIN shipments s ON s.order_id = o.id
            AND s.store_id = (a.value->>'store_id')::integer
        LEFT JOIN transfers t ON t.order_id = o.id
            AND t.source_store_id = (a.value->>'store_id')::integer
    """)


def downgrade() -> None:
    op.drop_column("delivery_coverage", "service_days")
    op.drop_column("pickup_slots", "revision")
    op.drop_column("orders", "revision")
    op.drop_index(op.f("ix_order_units_transfer_id"), table_name="order_units")
    op.drop_index(op.f("ix_order_units_shipment_id"), table_name="order_units")
    op.drop_table("order_units")
    op.drop_table("transfers")
    op.drop_table("shipments")
    op.drop_table("order_lines")
    op.drop_table("order_history")
