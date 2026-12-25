"""A card order above the limit of one charge: a deposit online, the rest at the store."""

from collections.abc import Iterator
from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_cash import (
    cash_headers,
    history,
    on_hand,
    restock,
    sign_in,
    together,
)
from test_checkout import checkout_data as checkout_data  # noqa: PLC0414
from test_checkout import (
    headers,
    make_overdue,
    origin,
    pay_request,
    pickup_slot,
    staff_login,
)

from tori.account_mail import prepare_message
from tori.assistant_tools import own_orders
from tori.db import database_engine
from tori.discounts import deposit_for
from tori.main import app
from tori.models import (
    Appointment,
    CaptureDecision,
    Order,
    OutboxJob,
    Payment,
    PickupSlot,
    Refund,
    RefundUnit,
    Variant,
)
from tori.orders import close_without_capture, decide_capture, expire_due
from tori.rates import database_time
from tori.revenue import money

price = 120_158_574
deposit = 12_016_000
rest = price - deposit


@pytest.fixture
def shop(
    checkout_data: tuple[TestClient, str, list[int]], monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, str, int]]:
    client, sku, stores = checkout_data
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fixture")
    set_price(sku, price)
    yield client, sku, stores[0]


def set_price(sku: str, amount: int) -> None:
    with Session(database_engine()) as db, db.begin():
        db.execute(update(Variant).where(Variant.sku == sku).values(price_vnd=amount))


def order_bike(client: TestClient, sku: str, store: int, quantity: int = 1) -> UUID:
    body = pay_request(
        client,
        sku,
        quantity,
        pickup_store_id=store,
        pickup_slot_id=pickup_slot(store),
    )
    placed = client.post("/api/orders", headers=cash_headers("order"), json=body)
    assert placed.status_code == 201, placed.text
    return UUID(placed.json()["order_id"])


def capture(order_id: UUID, amount: int = deposit, intent: str = "") -> str:
    with Session(database_engine()) as db, db.begin():
        return decide_capture(db, order_id, intent or f"pi_{order_id}", amount, "VND")


def state(order_id: UUID) -> tuple[str, str]:
    with Session(database_engine()) as db:
        order, payment = db.get(Order, order_id), db.get(Payment, order_id)
        assert order is not None and payment is not None
        return order.state, payment.state


def refunds(order_id: UUID) -> list[tuple[str, int, str]]:
    with Session(database_engine()) as db:
        return [
            (source, amount, status)
            for source, amount, status in db.execute(
                select(CaptureDecision.source, Refund.amount_minor, Refund.status)
                .join(Refund, Refund.settlement_key == CaptureDecision.settlement_key)
                .where(Refund.order_id == order_id)
                .order_by(CaptureDecision.source.desc())
            )
        ]


@pytest.fixture
def desk(shop: tuple[TestClient, str, int]) -> Iterator[TestClient]:
    _, sku, store = shop
    with TestClient(app, base_url=origin, client=(f"desk-{sku}", 5000)) as staff:
        staff_login(staff, store)
        yield staff


def collect(desk: TestClient, order_id: UUID, amount: int = rest) -> int:
    return int(
        desk.post(
            f"/api/admin/orders/{order_id}/cash/pickup",
            headers=cash_headers(f"collect-{amount}"),
            json={"action": "collect", "amount_minor": amount, "reference": "slip 7"},
        ).status_code
    )


def test_deposit_is_a_tenth_rounded_up() -> None:
    assert deposit_for(100_000_000) == 10_000_000
    assert deposit_for(100_000_001) == 10_001_000
    assert deposit_for(price) == deposit


def test_quote_splits_only_above_the_limit_and_only_for_pickup(
    shop: tuple[TestClient, str, int],
) -> None:
    client, sku, store = shop
    body = pay_request(
        client, sku, 1, pickup_store_id=store, pickup_slot_id=pickup_slot(store)
    )

    def quote(**destination: object) -> tuple[int, dict[str, object]]:
        cart = client.get("/api/cart").json()
        answer = client.post(
            "/api/quotes/preview",
            headers=headers,
            json={
                "checkout_id": body["checkout_id"],
                "revision": cart["revision"],
                "locale": "vi",
                **destination,
            },
        )
        return answer.status_code, answer.json()

    status, offer = quote(pickup_store_id=store)
    assert (status, offer["total_minor"], offer["deposit_minor"]) == (
        200,
        price,
        deposit,
    )
    set_price(sku, 99_999_999)
    status, offer = quote(pickup_store_id=store)
    assert (status, offer["deposit_minor"]) == (200, 0)
    set_price(sku, 100_000_000)
    assert quote(pickup_store_id=store)[1]["deposit_minor"] == 10_000_000
    # A slot after the seven days would start when the bike is no longer held.
    with Session(database_engine()) as db, db.begin():
        starts = database_time(db) + timedelta(days=8)
        late = PickupSlot(
            store_id=store,
            starts_at=starts,
            ends_at=starts + timedelta(hours=1),
            capacity=1,
        )
        db.add(late)
        db.flush()
        late_id = late.id
    status, refused = quote(pickup_store_id=store, pickup_slot_id=late_id)
    assert status == 409
    assert refused["detail"]["code"] == "deposit_slot_too_late"  # type: ignore[index]


def test_deposit_then_rest_at_the_desk(
    shop: tuple[TestClient, str, int], desk: TestClient
) -> None:
    client, sku, store = shop
    sign_in(client)
    order_id = order_bike(client, sku, store)
    with Session(database_engine()) as db:
        job = db.scalars(
            select(OutboxJob).where(
                OutboxJob.order_id == order_id, OutboxJob.kind == "create_session"
            )
        ).one()
        [line] = job.payload["request"]["line_items"]
        assert line["price_data"]["unit_amount"] * line["quantity"] == deposit
        assert "Đặt cọc" in line["price_data"]["product_data"]["name"]
    with pytest.raises(ValueError):
        capture(order_id, price)
    assert capture(order_id) == "sale"
    assert capture(order_id) == "sale"  # the same event again
    assert state(order_id) == ("kept", "deposit_paid")
    with Session(database_engine()) as db:
        order = db.get(Order, order_id)
        assert order is not None
        held = order.deadline - database_time(db)
        assert timedelta(days=6, hours=23) < held <= timedelta(days=7)
        job = db.scalars(
            select(OutboxJob).where(
                OutboxJob.order_id == order_id, OutboxJob.kind == "confirm_order"
            )
        ).one()
        mail = prepare_message(db, job)
        assert mail is not None
        for amount in ("12.016.000", "108.142.574", "120.158.574"):
            assert amount in mail.body
        buyer = db.scalar(select(Order.principal).where(Order.id == order_id))
        assert "rest_due_on" in str(own_orders(db, buyer))
    cash = {
        "method": "cash_pickup",
        "state": "cash_due",
        "amount_minor": rest,
        "currency": "VND",
        "deposit_minor": deposit,
    }
    assert client.get(f"/api/orders/{order_id}").json()["cash"] == cash
    path = f"/api/admin/orders/{order_id}"
    assert desk.get(path).json()["cash"] == cash
    # The queue lists the pickups of today.
    with Session(database_engine()) as db, db.begin():
        appointment = db.get(Appointment, order_id)
        assert appointment is not None
        slot = db.get(PickupSlot, appointment.slot_id)
        assert slot is not None
        slot.starts_at = database_time(db) - timedelta(hours=1)
    queue = desk.get(f"/api/admin/pickup-queue/{store}").json()["items"]
    assert [row["unpaid_vnd"] for row in queue if row["order_id"] == str(order_id)] == [
        rest
    ]
    handed = desk.post(f"{path}/collect", headers=headers)
    assert handed.json()["detail"]["code"] == "cash_confirmation_required"
    assert collect(desk, order_id, price) == 409
    assert collect(desk, order_id) == 200
    assert collect(desk, order_id) == 200  # the same key again
    assert state(order_id) == ("kept", "cash_received")
    assert history(order_id, "collect")[0][1]["reference"] == "slip 7"
    # A second card payment goes back whole and changes nothing else.
    assert capture(order_id, intent=f"pi_second_{order_id}") == "reversal"
    assert state(order_id) == ("kept", "cash_received")


@pytest.mark.parametrize("ending", ["cancel", "refuse", "expire"])
def test_every_end_before_pickup_returns_the_whole_deposit_once(
    shop: tuple[TestClient, str, int], desk: TestClient, ending: str
) -> None:
    client, sku, store = shop
    before = on_hand(sku)
    order_id = order_bike(client, sku, store)
    capture(order_id)
    for _ in range(2):
        if ending == "cancel":
            revision = client.get(f"/api/orders/{order_id}").json()["revision"]
            client.post(
                f"/api/orders/{order_id}/cancel",
                headers=cash_headers("cancel"),
                json={"revision": revision, "shipment_ids": []},
            )
        elif ending == "refuse":
            refused = desk.post(
                f"/api/admin/orders/{order_id}/cash/pickup",
                headers=cash_headers("refuse"),
                json={"action": "refuse", "reason": "The bike is damaged"},
            )
            assert refused.status_code == 200, refused.text
        else:
            make_overdue(order_id)
            expire_due(database_engine(), cash_only=True)
    assert state(order_id) == ("closed", "void")
    assert refunds(order_id) == [("stripe", deposit, "due")]
    assert on_hand(sku) == before
    with Session(database_engine()) as db:
        appointment = db.get(Appointment, order_id)
        assert appointment is not None and appointment.state == "released"
    assert collect(desk, order_id) == 409
    # A charge that arrives after the close goes back too.
    assert capture(order_id, intent=f"pi_late_{order_id}") == "reversal"


def test_late_capture_after_an_unpaid_close_is_reversed(
    shop: tuple[TestClient, str, int],
) -> None:
    client, sku, store = shop
    order_id = order_bike(client, sku, store)
    with Session(database_engine()) as db, db.begin():
        close_without_capture(db, order_id)
    assert capture(order_id) == "reversal"
    assert state(order_id)[0] == "closed"
    assert refunds(order_id) == [("stripe", deposit, "due")]


def test_collection_and_cancel_together_have_one_outcome(
    shop: tuple[TestClient, str, int], desk: TestClient
) -> None:
    client, sku, store = shop
    order_id = order_bike(client, sku, store)
    capture(order_id)
    revision = client.get(f"/api/orders/{order_id}").json()["revision"]
    statuses = together(
        (
            client,
            f"/api/orders/{order_id}/cancel",
            "cancel",
            {"revision": revision, "shipment_ids": []},
        ),
        (
            desk,
            f"/api/admin/orders/{order_id}/cash/pickup",
            "collect",
            {"action": "collect", "amount_minor": rest},
        ),
    )
    assert statuses == [200, 409]
    assert (state(order_id), refunds(order_id)) in (
        (("kept", "cash_received"), []),
        (("closed", "void"), [("stripe", deposit, "due")]),
    )


def test_returns_use_the_card_first_and_the_reports_agree(
    shop: tuple[TestClient, str, int], desk: TestClient
) -> None:
    client, sku, store = shop
    restock(sku, 2)
    sign_in(client)
    order_id = order_bike(client, sku, store, 2)
    total = 2 * price
    paid = deposit_for(total)
    capture(order_id, paid)
    assert collect(desk, order_id, total - paid) == 200

    def sums() -> tuple[int, int, int]:
        with Session(database_engine()) as db:
            now = database_time(db)
            rows = money(True, now - timedelta(days=1), now + timedelta(days=9))
            found = db.execute(select(rows.c.kind, rows.c.order_id, rows.c.sale)).all()
            mine = [row for row in found if row.order_id == order_id]
            return (
                sum(row.sale for row in mine),
                sum(row.sale for row in mine if row.kind == "unexplained"),
                sum(row.sale < 0 for row in mine),
            )

    assert sums() == (total, 0, 0)
    with TestClient(app, base_url=origin, client=(f"admin-{sku}", 5000)) as admin:
        staff_login(admin, None)
        units = admin.get(f"/api/admin/orders/{order_id}").json()["units"]
        for unit in (row["id"] for row in units):
            detail = client.get(f"/api/orders/{order_id}").json()
            claimed = client.post(
                f"/api/orders/{order_id}/returns",
                headers=cash_headers(f"return-{unit}"),
                json={
                    "revision": detail["revision"],
                    "unit_ids": [unit],
                    "reason": "Too big",
                },
            )
            assert claimed.status_code in (200, 201), claimed.text
            [claim] = claimed.json()["claim_ids"]
            for body in (
                {"action": "approve"},
                {
                    "action": "receive",
                    "condition": "saleable",
                    "verified_issue": "unused",
                },
                {"action": "settle"},
            ):
                done = admin.post(
                    f"/api/admin/orders/{order_id}/returns/{claim}",
                    headers=cash_headers(f"{claim}-{body['action']}"),
                    json={"reason": "Checked", **body},
                )
                assert done.status_code == 200, done.text
            assert done.json()["refund_minor"] == price
    # First item: the card part, then cash. Second item: cash alone.
    assert sorted(refunds(order_id)) == sorted(
        [
            ("stripe", paid, "due"),
            ("cash", price - paid, "cash_due"),
            ("cash", price, "cash_due"),
        ]
    )
    with Session(database_engine()) as db:
        parts = db.scalars(
            select(RefundUnit.amount_minor)
            .join(Refund, Refund.id == RefundUnit.refund_id)
            .where(Refund.order_id == order_id)
        ).all()
        assert sorted(part or price for part in parts) == sorted(
            [paid, price - paid, price]
        )
