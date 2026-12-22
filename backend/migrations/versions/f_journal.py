import sqlalchemy as sa
from alembic import op

revision = "f_journal"
down_revision = "f_assistant_identity"


def upgrade() -> None:
    op.create_table(
        "journal_posts",
        sa.Column("slug", sa.Text(), primary_key=True),
        sa.Column("state", sa.Text(), nullable=False, server_default="draft"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title_vi", sa.Text(), nullable=False),
        sa.Column("description_vi", sa.Text(), nullable=False),
        sa.Column("body_vi", sa.Text(), nullable=False),
        sa.Column("title_en", sa.Text(), nullable=False),
        sa.Column("description_en", sa.Text(), nullable=False),
        sa.Column("body_en", sa.Text(), nullable=False),
        sa.Column("cover_product_id", sa.Integer()),
        sa.Column("cover_url", sa.Text()),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["cover_product_id"], ["products.id"], ondelete="SET NULL"
        ),
        sa.CheckConstraint("state IN ('draft', 'published', 'archived')", name="state"),
        sa.CheckConstraint("revision > 0", name="revision"),
        sa.CheckConstraint(
            "(state = 'published') = (published_at IS NOT NULL)", name="publication"
        ),
        sa.CheckConstraint(
            "state <> 'published' OR (btrim(title_vi) <> '' AND btrim(title_en) <> '' "
            "AND btrim(description_vi) <> '' AND btrim(description_en) <> '' "
            "AND btrim(body_vi) <> '' AND btrim(body_en) <> '')",
            name="published_copy",
        ),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM journal_posts)")):
        raise RuntimeError("Cannot downgrade without losing journal posts")
    op.drop_table("journal_posts")
