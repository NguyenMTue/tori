"""Record immutable admin change metadata."""

import sqlalchemy as sa
from alembic import op

revision = "admin_audit"
down_revision = "f_delivery_admin"


def upgrade() -> None:
    op.create_table(
        "admin_audit_events",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Text()),
        sa.Column("store_id", sa.Integer()),
    )
    op.create_index("ix_admin_audit_time", "admin_audit_events", ["occurred_at", "id"])
    op.create_index(
        "ix_admin_audit_actor_time",
        "admin_audit_events",
        ["actor_id", "occurred_at", "id"],
    )
    op.create_index(
        "ix_admin_audit_action_time",
        "admin_audit_events",
        ["action", "occurred_at", "id"],
    )
    op.execute("""
        CREATE FUNCTION reject_admin_audit_rewrite() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Admin audit events are append-only';
        END;
        $$;
        CREATE TRIGGER immutable_admin_audit BEFORE UPDATE OR DELETE OR TRUNCATE
            ON admin_audit_events FOR EACH STATEMENT EXECUTE FUNCTION reject_admin_audit_rewrite();
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM admin_audit_events) THEN
                RAISE EXCEPTION 'Cannot downgrade a nonempty admin audit log';
            END IF;
        END $$;
    """)
    op.drop_table("admin_audit_events")
    op.execute("DROP FUNCTION reject_admin_audit_rewrite()")
