"""Let an audit event say what changed, for actions with more than one kind."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f_audit_details"
down_revision = "f_delivery_trips"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "admin_audit_events", sa.Column("details", postgresql.JSONB(), nullable=True)
    )


def downgrade() -> None:
    # The log is append-only: dropping the column would rewrite what it holds.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM admin_audit_events WHERE details IS NOT NULL) THEN
                RAISE EXCEPTION 'Cannot downgrade while audit events carry details';
            END IF;
        END $$;
    """)
    op.drop_column("admin_audit_events", "details")
