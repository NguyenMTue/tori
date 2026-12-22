"""Retire the six fictional shop products without deleting their history."""

from alembic import op

revision = "f_real_catalogue"
down_revision = "f_handover"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        UPDATE products AS product
        SET lifecycle = 'archived', revision = product.revision + 1
        FROM bikes AS bike
        WHERE product.bike_id = bike.id AND bike.demo
          AND product.slug IN ('demo-city', 'demo-road', 'demo-mountain',
                               'demo-gravel', 'demo-hybrid', 'demo-folding')
          AND product.lifecycle <> 'archived'
    """)
    op.execute("""
        WITH corrected AS (
            SELECT id, provenance,
                jsonb_path_query_array(provenance->'photos',
                    '$[*] ? (!exists (@.url) || @.url != "https://giant.vn/wp-content/uploads/2019/07/liv-race-day-ss-jersey-white-purple.gif")') AS photos
            FROM products
            WHERE slug = 'giant-race-day-short-sleeve-jersey'
              AND provenance->'photos' @> '[{"url":"https://giant.vn/wp-content/uploads/2019/07/liv-race-day-ss-jersey-white-purple.gif"}]'
        )
        UPDATE products
        SET provenance = jsonb_set(corrected.provenance, '{photos}', corrected.photos)
            || CASE WHEN corrected.photos = '[]'::jsonb
                    AND NOT COALESCE(corrected.provenance->'missing' ? 'photos', false)
                THEN jsonb_build_object('missing', COALESCE(corrected.provenance->'missing', '[]') || '["photos"]')
                ELSE '{}'::jsonb END,
            revision = products.revision + 1
        FROM corrected WHERE products.id = corrected.id
    """)


def downgrade() -> None:
    pass
