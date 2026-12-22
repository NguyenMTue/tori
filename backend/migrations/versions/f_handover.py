"""Keep the workshop's actual handover separate from shopping intent."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f_handover"
down_revision = "f_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cart_lines",
        sa.Column("bike_unit_id", sa.Uuid(), sa.ForeignKey("order_units.id")),
    )
    op.create_table(
        "part_hotspots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "variant_id",
            sa.Integer(),
            sa.ForeignKey("variants.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column(
            "media_id", sa.Integer(), sa.ForeignKey("product_media.id"), nullable=False
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("details", JSONB(), nullable=False),
    )
    op.create_table(
        "handover_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "bike_unit_id",
            sa.Uuid(),
            sa.ForeignKey("order_units.id"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "unit_id", sa.Uuid(), sa.ForeignKey("order_units.id"), nullable=False
        ),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("store_id", sa.Integer(), sa.ForeignKey("stores.id"), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
        sa.Column("facts", JSONB(), nullable=False),
    )
    op.execute("""CREATE FUNCTION protect_handover() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN RAISE EXCEPTION 'Handover history is append-only'; END $$""")
    op.execute("""CREATE TRIGGER immutable_handover BEFORE UPDATE OR DELETE ON handover_events
    FOR EACH ROW EXECUTE FUNCTION protect_handover()""")


def downgrade() -> None:
    op.execute(
        "LOCK TABLE cart_lines, handover_events, part_hotspots IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM handover_events)
               OR EXISTS (SELECT 1 FROM part_hotspots)
               OR EXISTS (SELECT 1 FROM cart_lines WHERE bike_unit_id IS NOT NULL)
            THEN
                RAISE EXCEPTION 'Handover data exists; keep the schema and fix forward';
            END IF;
        END $$
    """)
    op.drop_table("part_hotspots")
    op.drop_column("cart_lines", "bike_unit_id")
    op.drop_table("handover_events")
    op.execute("DROP FUNCTION protect_handover()")
