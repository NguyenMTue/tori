"""Track physical stock lots through holds and fulfilment."""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

stock_key = ("store_id", "variant_id")
tables = {
    "inventory": stock_key,
    "hold_lines": ("order_id", *stock_key),
    "stock_movements": ("order_id", "operation", *stock_key),
}
children = ("hold_lines", "stock_movements")


def replace_keys(old: tuple[str, ...], new: tuple[str, ...], *, lots: bool) -> None:
    for table in children:
        op.drop_constraint(
            op.f(f"fk_{table}_{'_'.join(old)}_inventory"), table, type_="foreignkey"
        )
    for table in reversed(tables):
        op.drop_constraint(op.f(f"pk_{table}"), table, type_="primary")
    for table, key in tables.items():
        op.create_primary_key(
            op.f(f"pk_{table}"), table, [*key, "lot"] if lots else list(key)
        )
    for table in children:
        op.create_foreign_key(
            op.f(f"fk_{table}_{'_'.join(new)}_inventory"),
            table,
            "inventory",
            list(new),
            list(new),
        )


def upgrade() -> None:
    for table in (*tables, "order_units"):
        op.add_column(
            table,
            sa.Column("lot", sa.Text(), server_default="unverified", nullable=False),
        )
    op.create_check_constraint(
        op.f("ck_inventory_lot"), "inventory", "length(btrim(lot)) > 0"
    )
    replace_keys(stock_key, (*stock_key, "lot"), lots=True)


def downgrade() -> None:
    for table in (*tables, "order_units"):
        if op.get_bind().scalar(
            sa.text(f"SELECT EXISTS (SELECT 1 FROM {table} WHERE lot <> 'unverified')")
        ):
            raise RuntimeError("Cannot downgrade while identified stock lots exist")
    replace_keys((*stock_key, "lot"), stock_key, lots=False)
    op.drop_constraint(op.f("ck_inventory_lot"), "inventory", type_="check")
    for table in (*tables, "order_units"):
        op.drop_column(table, "lot")
