"""Create stores, accounts and catalogue."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "bikes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column(
            "specs",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "published", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "demo", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("revision > 0", name=op.f("ck_bikes_revision")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bikes")),
        sa.UniqueConstraint("slug", name=op.f("uq_bikes_slug")),
    )
    op.create_index(op.f("ix_bikes_category"), "bikes", ["category"], unique=False)
    op.create_table(
        "stores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name_vi", sa.Text(), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stores")),
        sa.UniqueConstraint("code", name=op.f("uq_stores_code")),
    )
    op.bulk_insert(
        sa.table(
            "stores",
            sa.column("code", sa.Text()),
            sa.column("name_vi", sa.Text()),
            sa.column("name_en", sa.Text()),
        ),
        [
            {
                "code": "hcmc",
                "name_vi": "Thành phố Hồ Chí Minh",
                "name_en": "Ho Chi Minh City",
            },
            {"code": "hanoi", "name_vi": "Hà Nội", "name_en": "Hanoi"},
        ],
    )
    op.create_table(
        "bike_media",
        sa.Column("bike_id", sa.Integer(), nullable=False),
        sa.Column("glb_path", sa.Text(), nullable=False),
        sa.Column("poster_path", sa.Text(), nullable=False),
        sa.Column(
            "angle_paths", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("usdz_path", sa.Text(), nullable=True),
        sa.Column("reference_size", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column("rights_record", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["bike_id"],
            ["bikes.id"],
            name=op.f("fk_bike_media_bike_id_bikes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("bike_id", name=op.f("pk_bike_media")),
        sa.UniqueConstraint("glb_path", name=op.f("uq_bike_media_glb_path")),
    )
    op.create_table(
        "bike_translations",
        sa.Column("bike_id", sa.Integer(), nullable=False),
        sa.Column("locale", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "locale IN ('vi', 'en')", name=op.f("ck_bike_translations_locale")
        ),
        sa.ForeignKeyConstraint(
            ["bike_id"],
            ["bikes.id"],
            name=op.f("fk_bike_translations_bike_id_bikes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("bike_id", "locale", name=op.f("pk_bike_translations")),
    )
    op.create_table(
        "size_rules",
        sa.Column("bike_id", sa.Integer(), nullable=False),
        sa.Column("size", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("chart_version", sa.Text(), nullable=False),
        sa.Column("region", sa.Text(), nullable=False),
        sa.Column("model_year", sa.Integer(), nullable=False),
        sa.Column("verified_on", sa.Date(), nullable=False),
        sa.Column("bounds", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["bike_id"],
            ["bikes.id"],
            name=op.f("fk_size_rules_bike_id_bikes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("bike_id", "size", name=op.f("pk_size_rules")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("role", sa.Text(), server_default="customer", nullable=False),
        sa.Column(
            "active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("store_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(role = 'staff') = (store_id IS NOT NULL)",
            name=op.f("ck_users_staff_store"),
        ),
        sa.CheckConstraint(
            "role IN ('customer', 'staff', 'admin')", name=op.f("ck_users_role")
        ),
        sa.ForeignKeyConstraint(
            ["store_id"], ["stores.id"], name=op.f("fk_users_store_id_stores")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower",
        "users",
        [sa.literal_column("lower(email)")],
        unique=True,
    )
    op.create_table(
        "variants",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bike_id", sa.Integer(), nullable=False),
        sa.Column("sku", sa.Text(), nullable=False),
        sa.Column("size", sa.Text(), nullable=False),
        sa.Column("finish", sa.Text(), nullable=False),
        sa.Column("price_vnd", sa.BigInteger(), nullable=False),
        sa.Column(
            "archived", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint("price_vnd > 0", name=op.f("ck_variants_price_vnd")),
        sa.CheckConstraint("revision > 0", name=op.f("ck_variants_revision")),
        sa.ForeignKeyConstraint(
            ["bike_id"], ["bikes.id"], name=op.f("fk_variants_bike_id_bikes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variants")),
        sa.UniqueConstraint(
            "bike_id", "size", "finish", name=op.f("uq_variants_bike_id_size_finish")
        ),
        sa.UniqueConstraint("sku", name=op.f("uq_variants_sku")),
    )
    op.create_table(
        "identities",
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_identities_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("provider", "subject", name=op.f("pk_identities")),
    )
    op.create_index(
        op.f("ix_identities_user_id"), "identities", ["user_id"], unique=False
    )
    op.create_table(
        "inventory",
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("on_hand", sa.Integer(), server_default="0", nullable=False),
        sa.Column("held", sa.Integer(), server_default="0", nullable=False),
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
        sa.CheckConstraint(
            "held >= 0 AND held <= on_hand", name=op.f("ck_inventory_held_within_stock")
        ),
        sa.CheckConstraint("revision > 0", name=op.f("ck_inventory_revision")),
        sa.ForeignKeyConstraint(
            ["store_id"], ["stores.id"], name=op.f("fk_inventory_store_id_stores")
        ),
        sa.ForeignKeyConstraint(
            ["variant_id"],
            ["variants.id"],
            name=op.f("fk_inventory_variant_id_variants"),
        ),
        sa.PrimaryKeyConstraint("store_id", "variant_id", name=op.f("pk_inventory")),
    )
    op.create_index(
        op.f("ix_inventory_variant_id"), "inventory", ["variant_id"], unique=False
    )
    op.create_table(
        "sessions",
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("token_hash", name=op.f("pk_sessions")),
    )
    op.create_index(
        op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], unique=False
    )
    op.create_index(op.f("ix_sessions_user_id"), "sessions", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_sessions_user_id"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_expires_at"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_index(op.f("ix_inventory_variant_id"), table_name="inventory")
    op.drop_table("inventory")
    op.drop_index(op.f("ix_identities_user_id"), table_name="identities")
    op.drop_table("identities")
    op.drop_table("variants")
    op.drop_index("uq_users_email_lower", table_name="users")
    op.drop_table("users")
    op.drop_table("size_rules")
    op.drop_table("bike_translations")
    op.drop_table("bike_media")
    op.drop_table("stores")
    op.drop_index(op.f("ix_bikes_category"), table_name="bikes")
    op.drop_table("bikes")
