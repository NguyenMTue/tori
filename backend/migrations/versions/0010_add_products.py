"""Add generic products while preserving sellable variant identity."""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def rekey_content(upgrading: bool) -> None:
    old_key, new_key = (
        ("bike_id", "product_id") if upgrading else ("product_id", "bike_id")
    )
    old_parent, new_parent = (
        ("bikes", "products") if upgrading else ("products", "bikes")
    )
    source, target = ("bike_id", "id") if upgrading else ("id", "bike_id")
    for legacy, generic, secondary, constraint in (
        ("bike_translations", "product_translations", ", locale", "ck_{}_locale"),
        ("bike_media", "product_media", "", "uq_{}_glb_path"),
        ("size_rules", "size_rules", ", size", ""),
    ):
        old, new = (legacy, generic) if upgrading else (generic, legacy)
        op.execute(
            f"ALTER TABLE {old} DROP CONSTRAINT fk_{old}_{old_key}_{old_parent}, DROP CONSTRAINT pk_{old}"
        )
        op.execute(f"ALTER TABLE {old} RENAME COLUMN {old_key} TO {new_key}")
        op.execute(
            f"UPDATE {old} SET {new_key} = products.{target} FROM products "
            f"WHERE {old}.{new_key} = products.{source}"
        )
        if old != new:
            op.rename_table(old, new)
            op.execute(
                f"ALTER TABLE {new} RENAME CONSTRAINT {constraint.format(old)} TO {constraint.format(new)}"
            )
        op.execute(
            f"ALTER TABLE {new} ADD CONSTRAINT pk_{new} PRIMARY KEY ({new_key}{secondary}), "
            f"ADD CONSTRAINT fk_{new}_{new_key}_{new_parent} FOREIGN KEY ({new_key}) "
            f"REFERENCES {new_parent}(id) ON DELETE CASCADE"
        )


def upgrade() -> None:
    op.execute("""
        CREATE TABLE products (
            id serial CONSTRAINT pk_products PRIMARY KEY,
            slug text NOT NULL CONSTRAINT uq_products_slug UNIQUE,
            kind text NOT NULL,
            category text NOT NULL,
            bike_id integer CONSTRAINT uq_products_bike_id UNIQUE
                CONSTRAINT fk_products_bike_id_bikes REFERENCES bikes(id) ON DELETE CASCADE,
            bike_key bigint GENERATED ALWAYS AS (coalesce(bike_id::bigint, -2147483649)) STORED NOT NULL,
            specs jsonb NOT NULL DEFAULT '{}',
            lifecycle text NOT NULL DEFAULT 'draft',
            revision integer NOT NULL DEFAULT '1',
            CONSTRAINT uq_products_id_bike_key UNIQUE (id, bike_key),
            CONSTRAINT ck_products_kind CHECK (
                kind IN ('bike', 'accessory', 'helmet', 'part', 'tool', 'wear', 'electronics')
            ),
            CONSTRAINT ck_products_bike_identity CHECK ((kind = 'bike') = (bike_id IS NOT NULL)),
            CONSTRAINT ck_products_lifecycle CHECK (lifecycle IN ('draft', 'active', 'archived')),
            CONSTRAINT ck_products_specs_object CHECK (jsonb_typeof(specs) = 'object'),
            CONSTRAINT ck_products_revision CHECK (revision > 0)
        )
    """)
    op.execute("""
        INSERT INTO products (slug, kind, category, bike_id, specs, lifecycle, revision)
        SELECT slug, 'bike', category, id, specs,
               CASE WHEN published THEN 'active' ELSE 'draft' END, revision
        FROM bikes ORDER BY id
    """)
    op.execute("""
        CREATE TABLE product_finishes (
            product_id integer NOT NULL CONSTRAINT fk_product_finishes_product_id_products
                REFERENCES products(id) ON DELETE CASCADE,
            name text NOT NULL,
            paint_hex text,
            CONSTRAINT pk_product_finishes PRIMARY KEY (product_id, name),
            CONSTRAINT ck_product_finishes_paint_hex CHECK (paint_hex IS NULL OR paint_hex ~ '^#[0-9A-Fa-f]{6}$')
        )
    """)
    op.execute("""
        INSERT INTO product_finishes (product_id, name)
        SELECT DISTINCT products.id, variants.finish
        FROM variants JOIN products ON products.bike_id = variants.bike_id
    """)
    rekey_content(upgrading=True)
    op.execute("""
        ALTER TABLE product_media ALTER COLUMN glb_path DROP NOT NULL,
            DROP CONSTRAINT uq_product_media_glb_path,
            ALTER COLUMN reference_size DROP NOT NULL,
            DROP CONSTRAINT pk_product_media, ADD COLUMN id serial,
            ADD COLUMN finish_name text, ADD COLUMN photo_reviewed_at timestamptz,
            ADD CONSTRAINT fk_product_media_product_id_finish_name_product_finishes
                FOREIGN KEY (product_id, finish_name) REFERENCES product_finishes(product_id, name),
            ADD CONSTRAINT pk_product_media PRIMARY KEY (id),
            ADD CONSTRAINT uq_product_media_product_id_finish_name_version
                UNIQUE NULLS NOT DISTINCT (product_id, finish_name, version),
            ADD CONSTRAINT ck_product_media_still_required CHECK (btrim(poster_path) <> '')
    """)
    op.execute("UPDATE product_media SET photo_reviewed_at = reviewed_at")
    op.execute("""
        ALTER TABLE product_media ADD CONSTRAINT ck_product_media_reviewed_model
            CHECK (reviewed_at IS NULL OR (glb_path IS NOT NULL AND photo_reviewed_at IS NOT NULL))
    """)
    op.execute("""
        ALTER TABLE variants ADD COLUMN product_id integer, ADD COLUMN options jsonb,
            ADD COLUMN finish_name text GENERATED ALWAYS AS (options ->> 'finish') STORED,
            ADD COLUMN bike_key bigint GENERATED ALWAYS AS (coalesce(bike_id::bigint, -2147483649)) STORED NOT NULL
    """)
    op.execute("""
        UPDATE variants SET product_id = products.id,
            options = jsonb_build_object('size', size, 'finish', finish)
        FROM products WHERE products.bike_id = variants.bike_id
    """)
    op.execute("""
        ALTER TABLE variants ALTER COLUMN product_id SET NOT NULL, ALTER COLUMN options SET NOT NULL,
            ALTER COLUMN bike_id DROP NOT NULL, ALTER COLUMN size DROP NOT NULL,
            ALTER COLUMN finish DROP NOT NULL,
            ADD CONSTRAINT fk_variants_product_id_bike_key_products
                FOREIGN KEY (product_id, bike_key) REFERENCES products(id, bike_key),
            ADD CONSTRAINT uq_variants_product_id_options UNIQUE (product_id, options),
            ADD CONSTRAINT ck_variants_bike_options CHECK (
                (bike_id IS NULL AND size IS NULL AND finish IS NULL) OR
                (bike_id IS NOT NULL AND size IS NOT NULL AND finish IS NOT NULL AND
                    options = jsonb_build_object('size', size, 'finish', finish))
            ),
            ADD CONSTRAINT fk_variants_product_id_finish_name_product_finishes
                FOREIGN KEY (product_id, finish_name) REFERENCES product_finishes(product_id, name),
            ADD CONSTRAINT ck_variants_option_map CHECK (
                jsonb_typeof(options) = 'object' AND
                NOT jsonb_path_exists(options, '$.* ? (@.type() != "string")')
            )
    """)
    op.create_index(op.f("ix_variants_product_id"), "variants", ["product_id"])
    op.execute("""
        ALTER TABLE order_lines ADD COLUMN options jsonb, ADD COLUMN media_id integer
            CONSTRAINT fk_order_lines_media_id_product_media REFERENCES product_media(id)
    """)
    op.execute(
        "UPDATE order_lines SET options = jsonb_build_object('size', size, 'finish', finish)"
    )
    op.execute("""
        ALTER TABLE order_lines ALTER COLUMN options SET NOT NULL,
            ALTER COLUMN size DROP NOT NULL, ALTER COLUMN finish DROP NOT NULL
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM products WHERE kind <> 'bike' OR lifecycle = 'archived')
            OR EXISTS (SELECT 1 FROM product_media WHERE glb_path IS NULL OR reference_size IS NULL)
            OR EXISTS (SELECT 1 FROM product_media GROUP BY product_id HAVING count(*) > 1)
            OR EXISTS (SELECT 1 FROM product_media GROUP BY glb_path HAVING count(*) > 1)
            OR EXISTS (SELECT 1 FROM product_finishes WHERE paint_hex IS NOT NULL)
            OR EXISTS (SELECT 1 FROM product_media WHERE finish_name IS NOT NULL
                OR photo_reviewed_at IS DISTINCT FROM reviewed_at)
            OR EXISTS (SELECT 1 FROM order_lines
                WHERE media_id IS NOT NULL OR options IS DISTINCT FROM jsonb_build_object('size', size, 'finish', finish))
            THEN RAISE EXCEPTION 'The bicycle-only schema cannot preserve this catalogue';
            END IF;
        END $$
    """)
    op.execute("""
        UPDATE bikes SET slug = products.slug, category = products.category,
            specs = products.specs, published = (products.lifecycle = 'active'),
            revision = products.revision FROM products WHERE bikes.id = products.bike_id
    """)
    op.execute("""
        ALTER TABLE order_lines ALTER COLUMN size SET NOT NULL,
            ALTER COLUMN finish SET NOT NULL, DROP COLUMN options, DROP COLUMN media_id
    """)
    op.execute("""
        ALTER TABLE variants DROP CONSTRAINT ck_variants_option_map,
            DROP CONSTRAINT ck_variants_bike_options,
            DROP CONSTRAINT fk_variants_product_id_finish_name_product_finishes,
            DROP CONSTRAINT uq_variants_product_id_options,
            DROP CONSTRAINT fk_variants_product_id_bike_key_products,
            DROP COLUMN finish_name, DROP COLUMN options, DROP COLUMN product_id, DROP COLUMN bike_key,
            ALTER COLUMN bike_id SET NOT NULL, ALTER COLUMN size SET NOT NULL,
            ALTER COLUMN finish SET NOT NULL
    """)
    op.execute("""
        ALTER TABLE product_media ALTER COLUMN glb_path SET NOT NULL,
            ALTER COLUMN reference_size SET NOT NULL,
            DROP CONSTRAINT ck_product_media_still_required,
            DROP CONSTRAINT uq_product_media_product_id_finish_name_version,
            DROP CONSTRAINT fk_product_media_product_id_finish_name_product_finishes,
            DROP CONSTRAINT ck_product_media_reviewed_model, DROP COLUMN finish_name,
            DROP COLUMN photo_reviewed_at,
            DROP CONSTRAINT pk_product_media, DROP COLUMN id,
            ADD CONSTRAINT pk_product_media PRIMARY KEY (product_id),
            ADD CONSTRAINT uq_product_media_glb_path UNIQUE (glb_path)
    """)
    rekey_content(upgrading=False)
    op.drop_table("product_finishes")
    op.drop_table("products")
