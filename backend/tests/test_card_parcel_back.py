"""A parcel paid by card that nobody takes: back to the store, then one refund."""

from typing import Any
from uuid import UUID

import pytest
import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_cash import cash_headers, history, on_hand, together
from test_checkout import headers, order_mails, staff_login
from test_delivery_trips import client, hanoi_order, rewind, shown_trip, steer

from tori.account_deletion import blockers
from tori.db import database_engine
from tori.models import DeliveryTrip, Order, OrderUnit, Refund, Shipment, User

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
absent: dict[str, object] = {"action": "absent", "failed_attempts": 0, "reason": "Vắng"}
refuse: dict[str, object] = {"action": "refuse", "reason": "Đổi ý"}
back: dict[str, object] = {
    "action": "return",
    "condition": "saleable",
    "reason": "Còn nguyên",
}


def send(staff: TestClient, path: str, key: str, body: Any, code: int = 200) -> Any:
    answer = staff.post(f"{path}/attempt", headers=cash_headers(key), json=body)
    assert answer.status_code == code, answer.text
    return answer.json()


def dispatch(staff: TestClient, path: str) -> None:
    sent = staff.post(f"{path}/dispatch", headers=headers, json={"tracking": "T-1"})
    assert sent.status_code == 200, sent.text


def refunds(order_id: UUID) -> list[tuple[int, bool, str]]:
    with Session(database_engine()) as db:
        return [
            (row.amount_minor, row.includes_delivery_fee, row.status)
            for row in db.scalars(select(Refund).where(Refund.order_id == order_id))
        ]


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_two_missed_visits_bring_the_parcel_back_and_refund_the_goods_once(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    before = on_hand(sku)
    order_id, path, store, other = hanoi_order(buyer, sku, stores)
    with client("staff") as staff, client("two") as two, client("far") as far:
        staff_login(staff, store)
        staff_login(two, store)
        staff_login(far, other)
        dispatch(staff, path)
        send(far, path, "far", absent, 404)
        early = send(staff, path, "early", back, 409)
        assert early["detail"]["code"] == "parcel_return_unavailable"
        # Two people report one visit: it counts once, and a repeated key too.
        reports = [(staff, f"{path}/attempt", "a", absent)]
        reports.append((two, f"{path}/attempt", "b", absent))
        assert together(*reports) == [200, 409]
        last = send(staff, path, "c", {**absent, "failed_attempts": 1})
        assert last["shipment_status"] == "returning" and last["failed_attempts"] == 2
        assert refunds(order_id) == []
        late = staff.post(f"{path}/deliver", headers=headers)
        assert late.json()["detail"]["code"] == "shipment_not_deliverable"
        with Session(database_engine()) as db, db.begin():
            order = db.get_one(Order, order_id)
            owner = db.get(User, order.principal)
            if owner is not None:
                assert "open_order" in blockers(db, owner)
        returns = [(staff, f"{path}/attempt", "d", back)]
        returns.append((two, f"{path}/attempt", "e", back))
        assert together(*returns) == [200, 409]
    detail = buyer.get(f"/api/orders/{order_id}").json()
    assert detail["cancelled"] and detail["shipments"][0]["status"] == "returned"
    goods = sum(unit["net_minor"] for unit in detail["units"])
    assert refunds(order_id) == [(goods, False, "due")]
    assert on_hand(sku) == before
    assert len(history(order_id, "cash:return:")) == 1
    mails = [m for m in order_mails(order_id) if m.purpose == "notify_returned"]
    assert len(mails) == 1 and "hoàn lại vào thẻ" in mails[0].body
    assert "Phí giao hàng" in mails[0].body and "{" not in mails[0].body


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_a_refused_parcel_keeps_the_delivery_fee_and_damaged_goods_off_sale(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    order_id, path, store, _ = hanoi_order(buyer, sku, stores)
    sent = on_hand(sku)
    with client("staff") as staff:
        staff_login(staff, store)
        steer(staff, path, action="start", pace="demo")
        assert send(staff, path, "a", refuse)["shipment_status"] == "returning"
        assert send(staff, path, "a", refuse)["shipment_status"] == "returning"
        send(staff, path, "b", {**back, "condition": "quarantine"})
    assert on_hand(sku) == sent
    with Session(database_engine()) as db:
        units = db.scalars(
            select(OrderUnit).where(OrderUnit.shipment_id == UUID(path[-36:]))
        ).all()
    assert {unit.disposition for unit in units} == {"quarantined"}
    assert refunds(order_id) == [(sum(u.net_minor for u in units), False, "due")]
    mail = [m for m in order_mails(order_id) if m.purpose == "notify_returned"]
    assert len(mail) == 1 and mail[0].body.startswith("Giao hàng mô phỏng: ")


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_delivered_against_refused_has_one_outcome(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    order_id, path, store, _ = hanoi_order(buyer, sku, stores)
    with client("staff") as staff, client("two") as two:
        staff_login(staff, store)
        staff_login(two, store)
        dispatch(staff, path)
        race = together(
            (staff, f"{path}/deliver", "a", {}), (two, f"{path}/attempt", "b", refuse)
        )
    assert race == [200, 409]
    with Session(database_engine()) as db:
        status = db.get_one(Shipment, UUID(path[-36:])).status
    refused = history(order_id, "cash:refuse:")
    assert (status, len(refused)) in (("delivered", 0), ("returning", 1))


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_rides_count_as_visits_also_those_the_older_release_did_not_count(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    _, path, store, _ = hanoi_order(buyer, sku, stores)
    with client("staff") as staff:
        staff_login(staff, store)
        steer(staff, path, action="start", pace="demo")
        steer(staff, path, action="fail", revision=1, reason="Vắng")
        again = send(staff, path, "x", {**absent, "failed_attempts": 1}, 409)
        assert again["detail"]["code"] == "new_trip_required"
        steer(staff, path, action="start", pace="demo")
        rewind(5000)
        with Session(database_engine()) as db, db.begin():
            db.execute(
                update(Shipment)
                .where(Shipment.id == UUID(path[-36:]))
                .values(cash_delivery_attempts=0)
            )
            trip = db.get_one(DeliveryTrip, UUID(shown_trip(path)))
            trip.failed_at, trip.failed_reason = trip.started_at, "Vắng"
        # Two rides failed there: no third one, and the missed visit ends it.
        steer(staff, path, 409, action="start", pace="demo")
        assert send(staff, path, "y", absent)["shipment_status"] == "returning"
