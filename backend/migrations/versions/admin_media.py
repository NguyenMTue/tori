"""Manage product categories and keep uploaded photo snapshots on orders."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "admin_media"
down_revision = "f_assistant_identity"


def upgrade() -> None:
    op.create_table(
        "product_categories",
        sa.Column("code", sa.Text(), primary_key=True),
        sa.Column("name_vi", sa.Text(), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("""
        INSERT INTO product_categories (code, name_vi, name_en) VALUES
            ('road', 'Đường trường', 'Road'), ('city', 'Thành phố', 'City'),
            ('mtb', 'Địa hình', 'Trail'), ('gravel', 'Đường sỏi', 'Gravel'),
            ('e-bike', 'Xe điện', 'E-bike'), ('kids', 'Trẻ em', 'Kids'), ('folding', 'Xe gấp', 'Folding');
        INSERT INTO product_categories (code, name_vi, name_en)
            SELECT DISTINCT category, category, category FROM products ON CONFLICT DO NOTHING;
    """)
    op.create_index("ix_products_category", "products", ["category"])
    op.create_foreign_key(
        "fk_products_category_product_categories",
        "products",
        "product_categories",
        ["category"],
        ["code"],
    )
    op.create_table(
        "product_photos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("alt_vi", sa.Text(), nullable=False),
        sa.Column("alt_en", sa.Text(), nullable=False),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index(
        "ix_product_photos_gallery", "product_photos", ["product_id", "position", "id"]
    )
    op.add_column(
        "order_lines",
        sa.Column("photos", JSONB(), nullable=False, server_default=sa.text("'[]'")),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM product_photos) THEN
                RAISE EXCEPTION 'Cannot downgrade a catalogue with uploaded photos';
            END IF;
        END $$;
    """)
    op.drop_column("order_lines", "photos")
    op.drop_table("product_photos")
    op.drop_constraint(
        "fk_products_category_product_categories", "products", type_="foreignkey"
    )
    op.drop_index("ix_products_category", table_name="products")
    op.drop_table("product_categories")
