"""A simulated trip: who may see it, who may steer it, and what it never decides."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_cash import history, sign_in, together
from test_checkout import headers, origin, pay_request, staff_login

from tori.auth import token_hash
from tori.db import database_engine
from tori.main import app
from tori.models import (
    DeliveryCoverage,
    DeliveryLocality,
    DeliveryTrip,
    OrderAccessGrant,
    Shipment,
    ShippingWeightBand,
    Store,
)
from tori.order_access import grant_cookie
from tori.orders import decide_capture
from tori.rates import database_time

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
address = "12 Hàng Bài, Phường Cầu Giấy, Thành phố Hà Nội"


def client(name: str) -> TestClient:
    return TestClient(app, base_url=origin, client=(f"{name}-{uuid4().hex}", 5000))


def hanoi_order(
    buyer: TestClient, sku: str, stores: list[int]
) -> tuple[UUID, str, int, int]:
    """A paid order that the Hanoi store delivers inside the city."""
    with Session(database_engine()) as db, db.begin():
        store = db.scalars(select(Store.id).where(Store.code == "hanoi")).one()
        db.merge(DeliveryLocality(code="ha-noi", active=True))
        db.flush()
        db.merge(DeliveryCoverage(locality="ha-noi", store_id=store, lead_days=0))
        db.merge(
            ShippingWeightBand(
                locality="ha-noi", max_weight_grams=50_000, fee_vnd=0, active=True
            )
        )
    body = pay_request(
        buyer, sku, 1, delivery_locality="ha-noi", delivery_address=address
    )
    placed = buyer.post(
        "/api/orders", headers={**headers, "Idempotency-Key": "order"}, json=body
    )
    assert placed.status_code == 201, placed.text
    order_id = UUID(placed.json()["order_id"])
    total = buyer.get(f"/api/orders/{order_id}").json()["total_minor"]
    with Session(database_engine()) as db, db.begin():
        decide_capture(db, order_id, f"intent-{sku}", total, "VND")
    shipment = buyer.get(f"/api/orders/{order_id}").json()["shipments"][0]
    assert shipment["store_id"] == store and shipment["status"] == "preparing"
    path = f"/api/admin/orders/{order_id}/shipments/{shipment['id']}"
    return order_id, path, store, next(other for other in stores if other != store)


def rewind(seconds: float) -> None:
    """Let this much time pass for every trip on the road."""
    with Session(database_engine()) as db, db.begin():
        gone = timedelta(seconds=seconds)
        db.execute(
            update(DeliveryTrip).values(
                started_at=DeliveryTrip.started_at - gone,
                moved_at=DeliveryTrip.moved_at - gone,
            )
        )


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_the_customer_follows_a_trip_that_never_delivers_by_itself(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    order_id, path, store, _ = hanoi_order(buyer, sku, stores)
    seen = f"/api/orders/{order_id}/trips"
    with client("staff") as staff:
        staff_login(staff, store)
        waiting = buyer.get(seen).json()["deliveries"]
        assert [row["trip"] for row in waiting] == [None]
        assert waiting[0]["status"] == "preparing"

        begun = staff.post(
            f"{path}/trip", headers=headers, json={"action": "start", "pace": "demo"}
        )
        assert begun.status_code == 200, begun.text
        # The parcel left through the ordinary dispatch.
        assert len(history(order_id, "dispatch:")) == 1
        rewind(60)
        answer = buyer.get(seen)
        assert answer.headers["Cache-Control"] == "no-store"
        row = answer.json()["deliveries"][0]
        assert row["status"] == "shipped"
        assert row["place"] == "Phường Cầu Giấy"
        moving = row["trip"]
        assert moving["state"] == "moving" and moving["step"] == "on_way"
        assert 0.49 < moving["fraction"] < 0.6
        assert 50 < moving["remaining_seconds"] <= 60
        # The house number and street never appear, only the ward.
        assert "Hàng Bài" not in answer.text and "12" not in row["place"]
        road = buyer.get(f"{seen}/{moving['id']}/road").json()
        assert len(road["line"]) > 10 and road["bounds"][0] < road["line"][0][0]
        west, east = sorted((road["line"][0][0], road["line"][-1][0]))
        assert west - 0.05 < moving["position"][0] < east + 0.05

        rewind(5000)
        door = buyer.get(seen).json()["deliveries"][0]
        assert door["trip"]["state"] == "arrived" and door["trip"]["fraction"] == 1
        assert door["status"] == "shipped" and door["delivered_at"] is None

        assert staff.post(f"{path}/deliver", headers=headers).status_code == 200
        done = buyer.get(seen).json()["deliveries"][0]
        assert done["status"] == "delivered" and done["trip"]["state"] == "delivered"
        assert done["delivered_at"] is not None
        late = staff.post(
            f"{path}/trip", headers=headers, json={"action": "start", "pace": "demo"}
        )
        assert late.status_code == 409


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_only_the_buyer_and_the_store_in_charge_see_and_steer_a_trip(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    order_id, path, store, elsewhere = hanoi_order(buyer, sku, stores)
    start = {"action": "start", "pace": "demo"}
    with (
        client("here") as here,
        client("there") as there,
        client("admin") as admin,
        client("other") as other,
        client("guest") as guest,
    ):
        staff_login(here, store)
        staff_login(there, elsewhere)
        staff_login(admin, None)
        sign_in(other)
        assert (
            there.post(f"{path}/trip", headers=headers, json=start).status_code == 404
        )
        for stranger in (buyer, other, guest):
            refused = stranger.post(f"{path}/trip", headers=headers, json=start)
            assert refused.status_code == 403
        assert here.post(f"{path}/trip", headers=headers, json=start).status_code == 200
        # A page of another site cannot press the button for the staff member.
        assert here.post(f"{path}/trip", json=start).status_code == 403

        seen = f"/api/orders/{order_id}/trips"
        trip = buyer.get(seen).json()["deliveries"][0]["trip"]["id"]
        for page in (seen, f"{seen}/{trip}/road"):
            assert buyer.get(page).status_code == 200
            assert other.get(page).status_code == 404
            assert guest.get(page).status_code == 401
            # Staff read it through their own address, with their own rights.
            assert here.get(page).status_code in (401, 404)
        # The link in a guest's mail opens this order for a while.
        token = uuid4().hex
        guest.cookies.set(grant_cookie, token)
        with Session(database_engine()) as db, db.begin():
            db.add(
                OrderAccessGrant(
                    token_hash=token_hash(token),
                    order_id=order_id,
                    expires_at=database_time(db) + timedelta(hours=1),
                )
            )
        for page in (seen, f"{seen}/{trip}/road"):
            assert guest.get(page).status_code == 200
        with Session(database_engine()) as db, db.begin():
            db.get_one(OrderAccessGrant, token_hash(token)).expires_at = database_time(
                db
            )
        assert guest.get(seen).status_code == 404
        desk = f"/api/admin/orders/{order_id}/trips"
        for page in (desk, f"{desk}/{trip}/road"):
            assert here.get(page).status_code == 200
            assert admin.get(page).status_code == 200
            assert buyer.get(page).status_code == 403
        assert there.get(f"{desk}/{trip}/road").status_code == 404
        assert there.get(desk).json()["deliveries"] == []
        assert buyer.get(f"{seen}/{uuid4()}/road").status_code == 404


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_two_people_start_one_trip(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    order_id, path, store, _ = hanoi_order(buyer, sku, stores)
    with client("one") as one, client("two") as two:
        staff_login(one, store)
        staff_login(two, store)
        start: dict[str, object] = {"action": "start", "pace": "demo"}
        assert together(
            (one, f"{path}/trip", "a", start), (two, f"{path}/trip", "b", start)
        ) == [200, 200]
        other_pace = one.post(
            f"{path}/trip", headers=headers, json={"action": "start", "pace": "real"}
        )
        assert other_pace.status_code == 409
        assert other_pace.json()["detail"]["code"] == "trip_running"
    assert len(history(order_id, "dispatch:")) == 1
    with Session(database_engine()) as db:
        rows = db.scalars(
            select(DeliveryTrip).join(Shipment).where(Shipment.order_id == order_id)
        ).all()
        assert [row.attempt for row in rows] == [1]
