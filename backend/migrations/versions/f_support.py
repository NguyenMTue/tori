"""support."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f_support"
down_revision = "f_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "support_hours",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("schedule", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_support_hours")),
    )
    op.create_table(
        "support_threads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("customer_id", sa.Uuid(), nullable=True),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("first_id", sa.Uuid(), nullable=False),
        sa.Column("claimant_id", sa.Uuid(), nullable=True),
        sa.Column(
            "closed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(customer_id IS NULL) <> (order_id IS NULL)",
            name=op.f("ck_support_threads_owner"),
        ),
        sa.ForeignKeyConstraint(
            ["claimant_id"],
            ["users.id"],
            name=op.f("fk_support_threads_claimant_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["users.id"],
            name=op.f("fk_support_threads_customer_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_support_threads_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_support_threads")),
        sa.UniqueConstraint(
            "customer_id",
            "first_id",
            name=op.f("uq_support_threads_customer_id_first_id"),
        ),
        sa.UniqueConstraint(
            "order_id", "first_id", name=op.f("uq_support_threads_order_id_first_id")
        ),
    )
    op.create_table(
        "support_messages",
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("sender_id", sa.Uuid(), nullable=False),
        sa.Column("staff", sa.Boolean(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["support_threads.id"],
            name=op.f("fk_support_messages_thread_id_support_threads"),
        ),
        sa.PrimaryKeyConstraint("thread_id", "seq", name=op.f("pk_support_messages")),
        sa.UniqueConstraint(
            "thread_id",
            "sender_id",
            "client_id",
            name=op.f("uq_support_messages_thread_id_sender_id_client_id"),
        ),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE support_threads, support_messages, support_hours
                IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (SELECT 1 FROM support_threads)
                OR EXISTS (SELECT 1 FROM support_messages)
                OR EXISTS (SELECT 1 FROM support_hours) THEN
                RAISE EXCEPTION 'Cannot discard support data';
            END IF;
        END $$
    """)
    op.drop_table("support_messages")
    op.drop_table("support_threads")
    op.drop_table("support_hours")
