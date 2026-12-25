"""What staff may write into the history of a bike a customer received."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
import test_checkout
import test_rewards
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_abuse_limits import code, visitor
from test_checkout import staff_login
from test_returns import Shop, bought

from tori.db import database_engine
from tori.models import (
    Booking,
    BookingUnit,
    HandoverEvent,
    OrderLine,
    OrderUnit,
    WorkshopDay,
)
from tori.rates import database_time, local_time

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
shop = test_rewards.shop


@dataclass
class Desk:
    """The store that handed over two bikes of one order."""

    clerk: TestClient
    order_id: UUID
    bikes: list[UUID]
    stores: list[int]

    def write(self, bike: UUID, **facts: Any) -> tuple[int, str]:
        written = self.clerk.post(
            f"/api/admin/orders/{self.order_id}/handover",
            json={"bike_unit_id": str(bike), "unit_id": str(bike), "previous": 0}
            | facts,
        )
        return written.status_code, "" if written.is_success else code(written)

    def visit(
        self, unit: UUID, store: int, *, order: bool = True, done: bool = True
    ) -> str:
        """A workshop visit with this bike."""
        with Session(database_engine()) as db, db.begin():
            now = database_time(db)
            today = now.astimezone(local_time).date()
            if db.get(WorkshopDay, (store, today)) is None:
                db.add(WorkshopDay(store_id=store, day=today, intervals=[]))
                db.flush()
            row = Booking(
                id=uuid4(),
                order_id=self.order_id if order else None,
                service_code="quick-check",
                service_revision=1,
                name="Quick check",
                store_id=store,
                day=today,
                starts_at=now - timedelta(hours=2),
                ends_at=now - timedelta(hours=1),
                state="completed" if done else "booked",
                completed_at=now if done else None,
                gross_minor=0,
                discount_minor=0,
                net_minor=0,
                policy={},
            )
            db.add(row)
            db.flush()
            db.add(BookingUnit(booking_id=row.id, unit_id=unit))
            return str(row.id)


@pytest.fixture
def desk(shop: Shop) -> Iterator[Desk]:
    _, _, _, stores = shop
    order_id = bought(shop, 2)
    with Session(database_engine()) as db:
        units = select(OrderUnit.id).join(OrderLine)
        bikes = db.scalars(
            units.where(OrderLine.order_id == order_id).order_by(OrderUnit.ordinal)
        ).all()
    with visitor(uuid4().hex) as clerk:
        staff_login(clerk, stores[0])
        yield Desk(clerk, order_id, list(bikes), stores)


def test_a_service_is_recorded_only_with_its_own_finished_visit(desk: Desk) -> None:
    bike, other = desk.bikes
    own, far = desk.stores
    for wrong in (
        desk.visit(other, own),
        desk.visit(bike, far),
        desk.visit(bike, own, done=False),
        desk.visit(bike, own, order=False),
    ):
        refused = desk.write(bike, kind="service", booking_id=wrong)
        assert refused == (404, "bike_not_found")
    assert desk.write(bike, kind="service") == (409, "invalid_evidence")
    visit = desk.visit(bike, own)
    assert desk.write(bike, kind="inspection", booking_id=visit) == (
        409,
        "invalid_evidence",
    )
    # The desk offers exactly the visit that it then takes.
    offered = desk.clerk.get(f"/api/admin/units/{bike}/completed-visits").json()
    assert visit in [row["id"] for row in offered]
    assert desk.write(bike, kind="service", booking_id=visit) == (201, "")
    with Session(database_engine()) as db:
        [event] = db.scalars(
            select(HandoverEvent).where(HandoverEvent.bike_unit_id == bike)
        )
        assert event.facts["booking_id"] == visit
        assert (event.facts["service"], event.facts["service_revision"]) == (
            "Quick check",
            1,
        )
