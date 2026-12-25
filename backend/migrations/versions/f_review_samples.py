"""Sample reviews, chosen names and reviews taken back by their author."""

import sqlalchemy as sa
from alembic import op

revision = "f_review_samples"
down_revision = "f_after_sale"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Defaults, because the release before this one keeps writing reviews.
    op.add_column(
        "reviews",
        sa.Column("sample", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("reviews", sa.Column("display_name", sa.Text()))
    op.add_column("reviews", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        "display_name", "reviews", "char_length(display_name) BETWEEN 1 AND 40"
    )
    op.create_check_constraint("deleted", "reviews", "deleted_at IS NULL OR hidden")


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE reviews IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (
                SELECT 1 FROM reviews
                WHERE sample OR display_name IS NOT NULL OR deleted_at IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Cannot tell sample reviews from real ones without '
                    'the sample column, or keep names and deletions';
            END IF;
        END $$
    """)
    op.drop_constraint("deleted", "reviews", type_="check")
    op.drop_constraint("display_name", "reviews", type_="check")
    op.drop_column("reviews", "deleted_at")
    op.drop_column("reviews", "display_name")
    op.drop_column("reviews", "sample")
