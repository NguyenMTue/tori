"""Store the provider identity and browser for pending social signups."""

import sqlalchemy as sa
from alembic import op

revision = "f_social_signup"
down_revision = "f_real_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "social_signup_proofs",
        sa.Column(
            "proof_id",
            sa.Uuid(),
            sa.ForeignKey("mail_proofs.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("browser_token_hash", sa.LargeBinary(), nullable=False),
    )
    op.create_index(
        "ix_social_signup_proofs_provider_subject",
        "social_signup_proofs",
        ["provider", "subject"],
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT FROM mail_proofs WHERE purpose IN ('social_signup', 'social_existing'))"
        )
    ):
        raise RuntimeError("Cannot downgrade while social signup proofs exist")
    op.drop_table("social_signup_proofs")
