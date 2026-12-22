"""Add mailbox proof and allow account mail in the outbox."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("outbox_jobs", "order_id", nullable=True)
    op.create_table(
        "mail_proofs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_mail_proofs_user_id", "mail_proofs", ["user_id"])
    op.create_table(
        "mail_proof_tokens",
        sa.Column("token_hash", sa.LargeBinary(), primary_key=True),
        sa.Column(
            "proof_id",
            sa.Uuid(),
            sa.ForeignKey("mail_proofs.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index("ix_mail_proof_tokens_proof_id", "mail_proof_tokens", ["proof_id"])
    op.create_table(
        "order_access_grants",
        sa.Column("token_hash", sa.LargeBinary(), primary_key=True),
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_order_access_grants_order_id", "order_access_grants", ["order_id"]
    )
    op.create_table(
        "order_claims",
        sa.Column("order_id", sa.Uuid(), sa.ForeignKey("orders.id"), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "claimed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.clock_timestamp(),
        ),
    )
    op.create_index("ix_order_claims_user_id", "order_claims", ["user_id"])


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT FROM mail_proofs UNION ALL SELECT FROM order_claims UNION ALL SELECT FROM order_access_grants UNION ALL SELECT FROM outbox_jobs WHERE order_id IS NULL)"
        )
    ):
        raise RuntimeError(
            "Cannot downgrade while account mail or mailbox proofs exist"
        )
    op.drop_table("mail_proof_tokens")
    op.drop_table("mail_proofs")
    op.drop_table("order_access_grants")
    op.drop_table("order_claims")
    op.alter_column("outbox_jobs", "order_id", nullable=False)
