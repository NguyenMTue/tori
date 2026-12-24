"""Staff tell the customer that the goods of a pickup order wait at the store."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from test_cash import history, pickup_order, sign_in, together
from test_checkout import (
    audit_actions,
    audit_mark,
    headers,
    order_mails,
    origin,
    pay_mixed_workshop,
    pay_request,
    pickup_slot,
    purposes,
    staff_login,
)

from tori.db import database_engine
from tori.main import app
from tori.models import Order, Refund
from tori.orders import decide_capture
from tori.rates import database_time

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
type Data = tuple[TestClient, str, list[int]]


def new_client() -> TestClient:
    return TestClient(app, base_url=origin, client=(uuid4().hex, 5000))


def paid_pickup(data: Data) -> UUID:
    order_id = unpaid_pickup(data)
    with Session(database_engine()) as db, db.begin():
        assert (
            decide_capture(db, order_id, f"ready-{data[1]}", 6_500_125, "VND") == "sale"
        )
    return order_id


def unpaid_pickup(data: Data) -> UUID:
    client, sku, stores = data
    body = pay_request(
        client, sku, 1, pickup_store_id=stores[0], pickup_slot_id=pickup_slot(stores[0])
    )
    placed = client.post(
        "/api/orders", headers={**headers, "Idempotency-Key": "ready"}, json=body
    )
    assert placed.status_code == 201, placed.text
    return UUID(placed.json()["order_id"])


def ready_path(order_id: UUID) -> str:
    return f"/api/admin/orders/{order_id}/ready"


def desk_flags(staff: TestClient, order_id: UUID) -> tuple[bool, bool]:
    detail = staff.get(f"/api/admin/orders/{order_id}")
    assert detail.status_code == 200, detail.text
    pickup = detail.json()["pickup"]
    return pickup["ready"], pickup["can_mark_ready"]


def assert_refused(order_id: UUID, store: int, code: str) -> None:
    with new_client() as staff:
        staff_login(staff, store)
        answer = staff.post(ready_path(order_id), headers=headers)
        assert (answer.status_code, answer.json()["detail"]["code"]) == (409, code)
        detail = staff.get(f"/api/admin/orders/{order_id}").json()
        assert not (detail["pickup"] and detail["pickup"]["can_mark_ready"])
    assert history(order_id, "ready") == []
    assert "invite_pickup" not in purposes(order_id)


def test_ready_mails_once_and_shows_to_staff_and_customer(checkout_data: Data) -> None:
    client, _, stores = checkout_data
    order_id = paid_pickup(checkout_data)
    assert purposes(order_id) == ["confirm_order"]
    path = f"/api/orders/{order_id}"
    assert client.get(path).json()["appointment"]["ready"] is False
    mark = audit_mark()
    with new_client() as staff:
        actor = staff_login(staff, stores[0])
        assert desk_flags(staff, order_id) == (False, True)
        for _ in range(2):
            answer = staff.post(ready_path(order_id), headers=headers)
            assert answer.status_code == 200, answer.text
            assert answer.json()["state"] == "booked"
        assert desk_flags(staff, order_id) == (True, False)
        assert "order.ready" in audit_actions(mark)
        assert history(order_id, "ready") == [(actor, {})]
        assert client.get(path).json()["appointment"]["ready"] is True
        [mail] = order_mails(order_id)
        assert mail.purpose == "invite_pickup"
        assert mail.body is not None and "đã sẵn sàng tại cửa hàng" in mail.body
        # Another press after the mail left sends no second one.
        assert staff.post(ready_path(order_id), headers=headers).status_code == 200
        assert purposes(order_id) == []

        collected = staff.post(f"/api/admin/orders/{order_id}/collect", headers=headers)
        assert collected.status_code == 200, collected.text
        late = staff.post(ready_path(order_id), headers=headers)
        assert late.json()["detail"]["code"] == "pickup_not_ready"
        assert desk_flags(staff, order_id) == (False, False)
    assert client.get(path).json()["appointment"]["ready"] is False


def test_only_staff_of_the_pickup_store_can_announce(checkout_data: Data) -> None:
    client, _, stores = checkout_data
    order_id = paid_pickup(checkout_data)
    assert client.post(ready_path(order_id), headers=headers).status_code == 403
    with new_client() as other, new_client() as customer, new_client() as admin:
        staff_login(other, stores[1])
        sign_in(customer)
        staff_login(admin, None)
        assert other.post(ready_path(order_id), headers=headers).status_code == 404
        assert customer.post(ready_path(order_id), headers=headers).status_code == 403
        assert admin.post(ready_path(order_id)).status_code == 403
        assert history(order_id, "ready") == []
        assert purposes(order_id) == ["confirm_order"]
        assert admin.post(ready_path(order_id), headers=headers).status_code == 200


def test_two_staff_at_once_send_one_mail(checkout_data: Data) -> None:
    _, _, stores = checkout_data
    order_id = paid_pickup(checkout_data)
    with new_client() as one, new_client() as two:
        staff_login(one, stores[0])
        staff_login(two, stores[0])
        path = ready_path(order_id)
        assert together((one, path, "a", {}), (two, path, "b", {})) == [200, 200]
    assert len(history(order_id, "ready")) == 1
    assert purposes(order_id).count("invite_pickup") == 1


def test_unpaid_order_is_refused(checkout_data: Data) -> None:
    order_id = unpaid_pickup(checkout_data)
    assert_refused(order_id, checkout_data[2][0], "order_not_accepted")


def test_cancelled_order_is_refused(checkout_data: Data) -> None:
    client, _, stores = checkout_data
    order_id = paid_pickup(checkout_data)
    path = f"/api/orders/{order_id}"
    cancelled = client.post(
        f"{path}/cancel",
        headers={**headers, "Idempotency-Key": "cancel"},
        json={"revision": client.get(path).json()["revision"]},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert_refused(order_id, stores[0], "pickup_not_ready")


def test_refunded_order_is_refused(checkout_data: Data) -> None:
    order_id = paid_pickup(checkout_data)
    with Session(database_engine()) as db, db.begin():
        db.add(
            Refund(
                order_id=order_id,
                settlement_key=f"ready-{checkout_data[1]}",
                operation=f"ready-test:{order_id}",
                amount_minor=1000,
                status="needs_review",
            )
        )
    assert_refused(order_id, checkout_data[2][0], "order_refunded")


def test_transfer_order_is_refused(checkout_data: Data) -> None:
    client, sku, stores = checkout_data
    body = pay_request(client, sku, 2, pickup_store_id=stores[0])
    placed = client.post(
        "/api/orders", headers={**headers, "Idempotency-Key": "ready"}, json=body
    )
    order_id = UUID(placed.json()["order_id"])
    with Session(database_engine()) as db, db.begin():
        assert decide_capture(db, order_id, f"ready-{sku}", 13_000_250, "VND") == "sale"
    assert_refused(order_id, stores[0], "pickup_not_ready")


def test_goods_waiting_for_the_workshop_are_refused_until_it_is_cancelled(
    checkout_data: Data,
) -> None:
    client, _, stores = checkout_data
    order_id, _, amount = pay_mixed_workshop(checkout_data)
    with Session(database_engine()) as db, db.begin():
        assert decide_capture(db, order_id, uuid4().hex, amount, "VND") == "sale"
    assert_refused(order_id, stores[0], "goods_needed_by_booking")
    booking = client.get(f"/api/orders/{order_id}").json()["workshop"][0]
    path = f"/api/bookings/{booking['id']}"
    cancelled = client.post(
        f"{path}/cancel",
        headers=headers,
        json={"revision": client.get(path).json()["revision"]},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["refund_minor"] > 0
    with new_client() as staff:
        staff_login(staff, stores[0])
        assert staff.post(ready_path(order_id), headers=headers).status_code == 200


def test_cash_order_is_announced_only_before_its_deadline(
    checkout_data: Data, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "1")
    _, sku, stores = checkout_data
    with new_client() as buyer, new_client() as staff:
        sign_in(buyer)
        order_id, _ = pickup_order(buyer, sku, stores[0])
        staff_login(staff, stores[0])
        with Session(database_engine()) as db, db.begin():
            order = db.get_one(Order, order_id)
            deadline = order.deadline
            order.deadline = database_time(db) - timedelta(seconds=1)
        assert_refused(order_id, stores[0], "cash_deadline_passed")
        with Session(database_engine()) as db, db.begin():
            db.get_one(Order, order_id).deadline = deadline
        assert staff.post(ready_path(order_id), headers=headers).status_code == 200
    assert purposes(order_id) == ["invite_pickup"]


def test_order_without_an_address_is_ready_but_sends_no_mail(
    checkout_data: Data,
) -> None:
    order_id = paid_pickup(checkout_data)
    assert purposes(order_id) == ["confirm_order"]
    with Session(database_engine()) as db, db.begin():
        order = db.get_one(Order, order_id)
        order.snapshot["contact"] = {"name": "Buyer"}
        flag_modified(order, "snapshot")
    with new_client() as staff:
        staff_login(staff, checkout_data[2][0])
        assert staff.post(ready_path(order_id), headers=headers).status_code == 200
        assert desk_flags(staff, order_id) == (True, False)
    assert purposes(order_id) == []
