"""Add cart and frozen quotes."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "INSERT INTO inventory (store_id, variant_id) "
        "SELECT stores.id, variants.id FROM stores CROSS JOIN variants "
        "ON CONFLICT (store_id, variant_id) DO NOTHING"
    )
    op.create_table(
        "exchange_rates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("vnd_per_usd", sa.Numeric(), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "vnd_per_usd > 0 AND vnd_per_usd < 'Infinity'::numeric",
            name=op.f("ck_exchange_rates_positive_rate"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exchange_rates")),
        sa.UniqueConstraint(
            "source", "effective_on", name=op.f("uq_exchange_rates_source_effective_on")
        ),
    )
    op.create_table(
        "guest_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_guest_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_guest_sessions_token_hash")),
    )
    op.create_table(
        "checkouts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("guest_id", sa.Uuid(), nullable=True),
        sa.Column(
            "is_current", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.CheckConstraint(
            "(user_id IS NULL) <> (guest_id IS NULL)",
            name=op.f("ck_checkouts_one_principal"),
        ),
        sa.ForeignKeyConstraint(
            ["guest_id"],
            ["guest_sessions.id"],
            name=op.f("fk_checkouts_guest_id_guest_sessions"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_checkouts_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_checkouts")),
        sa.UniqueConstraint("guest_id", name=op.f("uq_checkouts_guest_id")),
    )
    op.create_index(
        op.f("ix_checkouts_user_id"), "checkouts", ["user_id"], unique=False
    )
    op.create_index(
        "uq_checkouts_current_user",
        "checkouts",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )
    op.create_table(
        "carts",
        sa.Column("checkout_id", sa.Uuid(), nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("revision > 0", name=op.f("ck_carts_revision")),
        sa.ForeignKeyConstraint(
            ["checkout_id"],
            ["checkouts.id"],
            name=op.f("fk_carts_checkout_id_checkouts"),
        ),
        sa.PrimaryKeyConstraint("checkout_id", name=op.f("pk_carts")),
    )
    op.create_table(
        "quotes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("checkout_id", sa.Uuid(), nullable=False),
        sa.Column("rate_id", sa.Integer(), nullable=True),
        sa.Column("cart_revision", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["checkout_id"],
            ["checkouts.id"],
            name=op.f("fk_quotes_checkout_id_checkouts"),
        ),
        sa.ForeignKeyConstraint(
            ["rate_id"],
            ["exchange_rates.id"],
            name=op.f("fk_quotes_rate_id_exchange_rates"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotes")),
    )
    op.create_index(
        op.f("ix_quotes_checkout_id"), "quotes", ["checkout_id"], unique=False
    )
    op.create_table(
        "cart_lines",
        sa.Column("checkout_id", sa.Uuid(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_cart_lines_quantity")),
        sa.ForeignKeyConstraint(
            ["checkout_id"],
            ["carts.checkout_id"],
            name=op.f("fk_cart_lines_checkout_id_carts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["variants.id"],
            name=op.f("fk_cart_lines_variant_id_variants"),
        ),
        sa.PrimaryKeyConstraint(
            "checkout_id", "variant_id", name=op.f("pk_cart_lines")
        ),
    )


def downgrade() -> None:
    op.drop_table("cart_lines")
    op.drop_index(op.f("ix_quotes_checkout_id"), table_name="quotes")
    op.drop_table("quotes")
    op.drop_table("carts")
    op.drop_index(
        "uq_checkouts_current_user",
        table_name="checkouts",
        postgresql_where=sa.text("is_current"),
    )
    op.drop_index(op.f("ix_checkouts_user_id"), table_name="checkouts")
    op.drop_table("checkouts")
    op.drop_table("guest_sessions")
    op.drop_table("exchange_rates")
