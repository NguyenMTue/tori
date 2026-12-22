"""Verified product reviews."""

import sqlalchemy as sa
from alembic import op

revision = "f_reviews"
down_revision = "f_support"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.UniqueConstraint("line_id", "author_id"),
        sa.Column(
            "line_id", sa.Uuid(), sa.ForeignKey("order_lines.id"), nullable=False
        ),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        sa.CheckConstraint("char_length(body) BETWEEN 1 AND 2000", name="body"),
    )

    op.create_table(
        "review_changes",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("review_id", sa.Uuid(), sa.ForeignKey("reviews.id"), nullable=False),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("hidden", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE reviews, review_changes IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (SELECT 1 FROM reviews) THEN
                RAISE EXCEPTION 'Cannot discard buyer reviews';
            END IF;
        END $$
    """)
    op.drop_table("review_changes")
    op.drop_table("reviews")
