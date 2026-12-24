from datetime import timedelta

import demo_helpers
import pytest
from demo_helpers import run
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.account_mail import is_demo_activity
from tori.db import database_engine
from tori.demo_activity import (
    Activity,
    backdated,
    open_outcomes,
    plan_orders,
    reached,
    seed_activity,
)
from tori.main import app
from tori.models import (
    DeskStockMovement,
    Order,
    OrderAction,
)
from tori.rates import database_time

# A module name, so pytest finds the fixture.
empty_database = demo_helpers.empty_database


def test_demo_activity_leaves_a_real_order_under_a_demo_key_alone(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "1")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    engine = database_engine()
    activity = Activity(engine, app)
    plans, _ = plan_orders(engine, activity.stores)
    index, plan = 36, plans[36]
    assert plan.key == "demo-activity-order-037"
    assert plan.outcome not in open_outcomes
    # A real customer happens to send the same key from their own account.
    real = "real-customer@example.test"
    with monkeypatch.context() as patch:
        patch.setattr("tori.demo_activity.customer_email", lambda number: real)
        _, real_id, _ = activity.place(plan, index)
    with Session(engine) as db:
        before = db.get_one(Order, real_id)
        snapshot, deadline = before.snapshot, before.deadline

    status, output = run("tori.demo", "--activity")
    assert status == 1, output
    assert "so they were skipped: demo-activity-order-037" in output
    with Session(engine) as db:
        order = db.get_one(Order, real_id)
        assert order.snapshot == snapshot
        assert order.deadline == deadline
        assert db.get(OrderAction, (real_id, backdated)) is None
        assert reached(db, real_id) == "cash_due"
        keyed = select(Order.id).where(Order.request_key == plan.key)
        assert list(db.scalars(keyed)) == [real_id]
        demo = select(Order.snapshot["contact"]["email"].astext)
        emails = list(db.scalars(demo.where(Order.id != real_id)))
        assert len(emails) == len(plans) - 1
        assert all(is_demo_activity(email) for email in emails)


def test_demo_activity_rerun_moves_a_receipt_a_crash_left_at_seed_time(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "0")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    add_receipt = Activity.add_receipt

    def crash(self: Activity, store: str, sku: str, reason: str) -> None:
        add_receipt(self, store, sku, reason)
        raise RuntimeError("stopped before the receipt was moved back")

    engine = database_engine()
    monkeypatch.setattr(Activity, "add_receipt", crash)
    with pytest.raises(RuntimeError):
        seed_activity(engine)
    monkeypatch.setattr(Activity, "add_receipt", add_receipt)

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    with Session(engine) as db:
        now = database_time(db)
        received = list(db.scalars(select(DeskStockMovement.recorded_at)))
        assert len(received) == 40
        assert all(
            now - timedelta(days=60) < at < now - timedelta(days=58) for at in received
        )
