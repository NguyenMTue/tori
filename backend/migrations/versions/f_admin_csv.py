"""Index the stable order used by the streamed CSV export."""

import sqlalchemy as sa
from alembic import op

revision = "f_admin_csv"
down_revision = "f_real_catalogue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_orders_export_order", "orders", [sa.text("deadline DESC"), "id"]
    )


def downgrade() -> None:
    op.drop_index("ix_orders_export_order", table_name="orders")
