import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0019"


def upgrade() -> None:
    op.create_table(
        "stock_pair_revisions",
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("variant_id", sa.Integer(), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["variants.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("store_id", "variant_id"),
    )
    op.create_index(
        op.f("ix_stock_pair_revisions_variant_id"),
        "stock_pair_revisions",
        ["variant_id"],
    )
    op.execute("""
        INSERT INTO stock_pair_revisions (store_id, variant_id, revision)
        SELECT stores.id, variants.id, 1 FROM stores CROSS JOIN variants
    """)
    op.execute("""
        CREATE FUNCTION tori_bump_stock_pair(shop integer, item integer)
        RETURNS void LANGUAGE plpgsql AS $$
        BEGIN
            INSERT INTO stock_pair_revisions (store_id, variant_id, revision)
            VALUES (shop, item, 2)
            ON CONFLICT (store_id, variant_id) DO UPDATE
            SET revision = stock_pair_revisions.revision + 1;
            PERFORM pg_notify('tori_stock_' || shop::text, '');
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION tori_inventory_stock_changed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND
                (OLD.store_id, OLD.variant_id) IS DISTINCT FROM (NEW.store_id, NEW.variant_id)) THEN
                PERFORM tori_bump_stock_pair(OLD.store_id, OLD.variant_id);
            END IF;
            IF TG_OP <> 'DELETE' THEN
                PERFORM tori_bump_stock_pair(NEW.store_id, NEW.variant_id);
            END IF;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER tori_inventory_stock_changed
        AFTER INSERT OR UPDATE OR DELETE ON inventory FOR EACH ROW
        EXECUTE FUNCTION tori_inventory_stock_changed()
    """)
    op.execute("""
        CREATE FUNCTION tori_visibility_stock_changed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME = 'variants' THEN
                PERFORM tori_bump_stock_pair(stores.id, NEW.id) FROM stores ORDER BY stores.id;
            ELSE
                PERFORM tori_bump_stock_pair(stores.id, variants.id)
                FROM stores CROSS JOIN variants WHERE variants.product_id = NEW.id
                ORDER BY stores.id, variants.id;
            END IF;
            RETURN NULL;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER tori_variant_stock_visibility AFTER INSERT OR UPDATE OF archived, sku
        ON variants FOR EACH ROW EXECUTE FUNCTION tori_visibility_stock_changed()
    """)
    op.execute("""
        CREATE TRIGGER tori_product_stock_visibility AFTER UPDATE OF lifecycle
        ON products FOR EACH ROW WHEN (OLD.lifecycle IS DISTINCT FROM NEW.lifecycle)
        EXECUTE FUNCTION tori_visibility_stock_changed()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER tori_product_stock_visibility ON products")
    op.execute("DROP TRIGGER tori_variant_stock_visibility ON variants")
    op.execute("DROP TRIGGER tori_inventory_stock_changed ON inventory")
    op.execute("DROP FUNCTION tori_visibility_stock_changed()")
    op.execute("DROP FUNCTION tori_inventory_stock_changed()")
    op.execute("DROP FUNCTION tori_bump_stock_pair(integer, integer)")
    op.drop_table("stock_pair_revisions")
