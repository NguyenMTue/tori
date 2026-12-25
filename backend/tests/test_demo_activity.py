from datetime import datetime, timedelta

import demo_helpers
import pytest
from demo_helpers import activity_counts, run
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from tori.account_mail import MailMessage, deliver_mail, is_demo_activity
from tori.db import database_engine
from tori.demo_activity import (
    Activity,
    seed_activity,
)
from tori.main import app
from tori.models import (
    Assessment,
    DeliveryTrip,
    DeskStockMovement,
    Inventory,
    Order,
    OrderHistory,
    OutboxJob,
    Payment,
    Shipment,
    WorkshopDay,
)
from tori.rates import database_time, local_time

# A module name, so pytest finds the fixture.
empty_database = demo_helpers.empty_database


class NoMail:
    def __init__(self) -> None:
        self.sent: list[MailMessage] = []

    def send(self, message: MailMessage) -> None:
        self.sent.append(message)


def stock() -> dict[tuple[int, int, str], int]:
    with Session(database_engine()) as db:
        return {
            (row.store_id, row.variant_id, row.lot): row.on_hand - row.held
            for row in db.scalars(select(Inventory))
        }


def test_demo_activity_is_opt_in_quiet_and_added_once(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The shop keeps cash off for customers; the seed turns it on for itself only.
    monkeypatch.setenv("TORI_CASH_ENABLED", "0")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    assert activity_counts()["orders"] == 0
    before = stock()

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    first = activity_counts()
    assert 80 <= first["orders"] <= 120
    assert first["assessments"] == 30
    assert first["desk_stock_movements"] == 40
    assert first["refunds"] == 5
    assert first["reviews"] == first["review_changes"] == 0
    after = stock()
    assert after.keys() == before.keys()
    assert all(after[row] >= before[row] for row in before)

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    assert "Added 0 orders, 0 workshop bookings, 0 stock receipts." in output
    assert activity_counts() == first

    engine = database_engine()
    mail = NoMail()
    while deliver_mail(engine, mail):
        pass
    assert mail.sent == []
    with Session(engine) as db:
        statuses = set(db.scalars(select(OutboxJob.status)))
        assert statuses == {"done"}
        now = database_time(db)
        orders = list(db.scalars(select(Order)))
        assert all(
            is_demo_activity(order.snapshot["contact"]["email"]) for order in orders
        )
        placed = {
            order.id: datetime.fromisoformat(order.snapshot["reserved_at"])
            for order in orders
        }
        assert all(now - timedelta(days=60) < at <= now for at in placed.values())
        assert len({at.date() for at in placed.values()}) >= 30
        for row in db.scalars(select(OrderHistory)):
            assert placed[row.order_id] - timedelta(minutes=1) <= row.recorded_at <= now
        for shipment in db.scalars(
            select(Shipment).where(Shipment.shipped_at.is_not(None))
        ):
            assert shipment.shipped_at is not None
            assert placed[shipment.order_id] <= shipment.shipped_at
            assert (
                shipment.delivered_at is None
                or shipment.shipped_at <= shipment.delivered_at
            )
            # Nobody carries these parcels: a simulated ride, and no made-up number.
            assert shipment.tracking is None
            trip = db.scalars(
                select(DeliveryTrip).where(DeliveryTrip.shipment_id == shipment.id)
            ).one()
            for at in (trip.started_at, trip.moved_at):
                assert timedelta() <= at - shipment.shipped_at < timedelta(minutes=1)
        received = list(db.scalars(select(DeskStockMovement.recorded_at)))
        assert all(
            now - timedelta(days=60) < at < min(placed.values()) for at in received
        )
        still_due = select(Order.deadline).join(Payment, Payment.order_id == Order.id)
        assert all(
            at > now for at in db.scalars(still_due.where(Payment.state == "cash_due"))
        )


def test_demo_activity_skips_a_booking_whose_workshop_day_is_closed(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "1")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    engine = database_engine()
    activity = Activity(engine, app)
    # Bookings 1 and 15 both fall on the Hanoi workshop three days ahead.
    with Session(engine) as db, db.begin():
        today = database_time(db).astimezone(local_time).date()
        closed = db.execute(
            update(WorkshopDay)
            .where(
                WorkshopDay.store_id == activity.stores["hanoi"],
                WorkshopDay.day == today + timedelta(days=3),
            )
            .values(intervals=[])
            .returning(WorkshopDay.day)
        ).all()
        assert len(closed) == 1

    assert activity.run_booking(1) == "full"
    assert activity.run_booking(2) == "added"
    assert activity.run_booking(15) == "full"
    assert activity.run_booking(16) == "added"
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Assessment)) == 2
    # Booking 29 falls there too; a full day is not reported as a taken key.
    _, stuck, taken, full = seed_activity(engine)
    assert stuck == [] and taken == []
    assert full == [f"demo-activity-booking-{number:02}" for number in (1, 15, 29)]
