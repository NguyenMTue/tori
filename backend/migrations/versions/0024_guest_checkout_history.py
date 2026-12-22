import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"


def upgrade() -> None:
    op.drop_constraint(op.f("uq_checkouts_guest_id"), "checkouts", type_="unique")
    op.create_index(
        "uq_checkouts_current_guest",
        "checkouts",
        ["guest_id"],
        unique=True,
        postgresql_where=sa.text("is_current"),
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM checkouts WHERE guest_id IS NOT NULL "
            "GROUP BY guest_id HAVING count(*) > 1)"
        )
    ):
        raise RuntimeError(
            "Cannot downgrade to 0023 without losing guest checkout history"
        )
    op.create_unique_constraint(
        op.f("uq_checkouts_guest_id"), "checkouts", ["guest_id"]
    )
    op.drop_index("uq_checkouts_current_guest", table_name="checkouts")
