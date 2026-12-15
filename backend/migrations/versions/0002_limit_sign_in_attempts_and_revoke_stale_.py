"""Limit sign-in attempts and revoke stale sessions."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "login_limits",
        sa.Column("client", sa.Text(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("client", name=op.f("pk_login_limits")),
    )
    op.create_index(
        op.f("ix_login_limits_window_start"),
        "login_limits",
        ["window_start"],
        unique=False,
    )

    op.execute("""
        CREATE FUNCTION revoke_account_sessions() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          DELETE FROM sessions WHERE user_id = NEW.id;
          RETURN NEW;
        END
        $$
    """)
    op.execute("""
        CREATE TRIGGER revoke_account_sessions
        AFTER UPDATE OF role, active, store_id ON users
        FOR EACH ROW WHEN (
            OLD.role IS DISTINCT FROM NEW.role OR OLD.active IS DISTINCT FROM NEW.active
            OR OLD.store_id IS DISTINCT FROM NEW.store_id
        )
        EXECUTE FUNCTION revoke_account_sessions()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER revoke_account_sessions ON users")
    op.execute("DROP FUNCTION revoke_account_sessions()")
    op.drop_index(op.f("ix_login_limits_window_start"), table_name="login_limits")
    op.drop_table("login_limits")
