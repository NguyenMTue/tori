"""What the staff desk offers to pick from, per store."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import test_checkout
import test_rewards
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_abuse_limits import visitor
from test_checkout import staff_login
from test_returns import Shop, ask_with_photos, bought

from tori.db import database_engine
from tori.models import (
    Booking,
    BookingUnit,
    HardwareFitEvidence,
    Order,
    OrderUnit,
    ReturnClaim,
    Service,
    WorkshopDay,
)
from tori.rates import database_time, local_time

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
shop = test_rewards.shop


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_parts_to_pick_are_those_on_the_shelf_of_the_own_store(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, (store, other) = checkout_data
    pin, _ = test_checkout.measured_fit(sku, store)
    path = f"/api/admin/repair-parts/{store}"
    with visitor(uuid4().hex) as clerk, visitor(uuid4().hex) as stranger:
        staff_login(clerk, store)
        staff_login(stranger, other)
        assert stranger.get(path).status_code == 404

        def lots(term: str) -> dict[str, int | None]:
            rows = clerk.get(path, params={"q": term}).json()
            assert {row["sku"] for row in rows} <= {sku}
            return {row["lot"]: row["fit_evidence_id"] for row in rows}

        assert lots(sku.lower())["tested-attachment"] == int(pin)
        assert lots(sku)["replacement"] is None
        assert lots("no such part") == {}
        # What the server would refuse for the quote is not offered as evidence.
        with Session(database_engine()) as db, db.begin():
            evidence = db.get_one(HardwareFitEvidence, int(pin))
            evidence.withdrawn_at = database_time(db)
        assert lots(sku)["tested-attachment"] is None
        assert visitor(uuid4().hex).get(path).status_code in (401, 403)


def test_completed_visits_of_a_unit_are_for_the_store_that_handed_it_over(
    shop: Shop,
) -> None:
    buyer, _, _, stores = shop
    order_id = bought(shop)
    unit = UUID(buyer.get(f"/api/orders/{order_id}").json()["units"][0]["id"])
    done, open_visit = uuid4(), uuid4()
    with Session(database_engine()) as db, db.begin():
        now = database_time(db)
        today = now.astimezone(local_time).date()
        row = db.get_one(OrderUnit, unit)
        store = row.pickup_store_id or row.source_store_id
        name = db.get_one(Order, order_id).snapshot["contact"]["name"]
        if db.get(WorkshopDay, (store, today)) is None:
            db.add(WorkshopDay(store_id=store, day=today, intervals=[]))
            db.flush()
        service = db.get_one(Service, "repair-assessment").name_vi
        for visit in (done, open_visit):
            db.add(
                Booking(
                    id=visit,
                    order_id=order_id,
                    service_code="repair-assessment",
                    service_revision=1,
                    name="Assessment",
                    store_id=store,
                    day=today,
                    starts_at=now - timedelta(hours=2),
                    ends_at=now - timedelta(hours=1),
                    state="completed" if visit == done else "booked",
                    completed_at=now if visit == done else None,
                    gross_minor=0,
                    discount_minor=0,
                    net_minor=0,
                    policy={},
                )
            )
            db.flush()
            db.add(BookingUnit(booking_id=visit, unit_id=unit))
    path = f"/api/admin/units/{unit}/completed-visits"
    other = next(item for item in stores if item != store)
    with visitor(uuid4().hex) as clerk, visitor(uuid4().hex) as stranger:
        staff_login(clerk, store)
        staff_login(stranger, other)
        assert stranger.get(path).status_code == 404
        assert buyer.get(path).status_code in (401, 403)
        assert clerk.get(path.replace(str(unit), str(uuid4()))).status_code == 404

        def found(term: str) -> list[str]:
            rows = clerk.get(path, params={"q": term}).json()
            return [row["id"] for row in rows]

        for term in ("", str(done)[:8], name.upper(), service.upper()):
            assert found(term) == [str(done)], term
        assert found("someone else") == []


def test_open_returns_are_listed_for_the_store_that_takes_them(shop: Shop) -> None:
    buyer, admin, sku, stores = shop
    order_id = bought(shop)
    asked = ask_with_photos(buyer, order_id, [], issue="change_of_mind")
    assert asked.status_code == 201, asked.text
    with Session(database_engine()) as db:
        claim = db.scalars(
            select(ReturnClaim).where(ReturnClaim.order_id == order_id)
        ).one()
        name = db.get_one(Order, order_id).snapshot["contact"]["name"]

    def listed(client: TestClient) -> list[dict[str, object]]:
        # Other tests leave claims behind, so walk every page.
        seen: list[dict[str, object]] = []
        url = "/api/admin/returns"
        while page := client.get(f"{url}?offset={len(seen)}").json():
            assert isinstance(page, list), page
            seen += page
        return [row for row in seen if row["id"] == str(claim.id)]

    with visitor(uuid4().hex) as clerk, visitor(uuid4().hex) as stranger:
        staff_login(clerk, stores[0])
        staff_login(stranger, stores[1])
        (row,) = listed(clerk)
        assert (row["order_id"], row["customer_name"], row["sku"], row["status"]) == (
            str(order_id),
            name,
            sku,
            "requested",
        )
        assert listed(stranger) == []
        assert listed(admin) == [row]
        assert buyer.get("/api/admin/returns").status_code in (401, 403)
        with Session(database_engine()) as db, db.begin():
            db.get_one(ReturnClaim, claim.id).status = "withdrawn"
        assert listed(clerk) == []
