"""The texts of the search without accents, for people who type without them."""

import sqlalchemy as sa
from alembic import op

revision = "f_knowledge_plain"
down_revision = "f_builds"
branch_labels = None
depends_on = None

accents = "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ"
unaccented = "a" * 17 + "e" * 11 + "i" * 5 + "o" * 17 + "u" * 11 + "y" * 5 + "d"


def upgrade() -> None:
    plain = sa.Computed(
        f"translate(lower(normalize(text)), '{accents}', '{unaccented}')",
        persisted=True,
    )
    op.add_column(
        "knowledge_texts", sa.Column("plain", sa.Text(), plain, nullable=False)
    )
    op.create_index(
        op.f("ix_knowledge_texts_plain"),
        "knowledge_texts",
        ["plain"],
        postgresql_using="gist",
        postgresql_ops={"plain": "gist_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_column("knowledge_texts", "plain")
