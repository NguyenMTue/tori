"""Whose question it was, so that it is deleted with their account or their chat."""

import sqlalchemy as sa
from alembic import op

revision = "f_gap_owner"
down_revision = "f_knowledge_vectors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("knowledge_gaps", sa.Column("user_id", sa.Uuid()))
    op.add_column("knowledge_gaps", sa.Column("guest_id", sa.Uuid()))
    op.create_foreign_key(
        op.f("fk_knowledge_gaps_user_id_users"),
        "knowledge_gaps",
        "users",
        ["user_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_knowledge_gaps_guest_id_guest_sessions"),
        "knowledge_gaps",
        "guest_sessions",
        ["guest_id"],
        ["id"],
        ondelete="SET NULL",
    )
    for name in ("user_id", "guest_id"):
        op.create_index(op.f(f"ix_knowledge_gaps_{name}"), "knowledge_gaps", [name])


def downgrade() -> None:
    op.drop_column("knowledge_gaps", "guest_id")
    op.drop_column("knowledge_gaps", "user_id")
