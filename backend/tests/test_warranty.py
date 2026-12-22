import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import pytest
import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_checkout import (
    audit_mark,
    create_paid_split_delivery,
    headers,
    origin,
    staff_login,
)

from tori.auth import passwords
from tori.catalogue import BikeDetail
from tori.db import database_engine
from tori.main import app
from tori.models import (
    AdminAuditEvent,
    FrameSerial,
    Order,
    OrderClaim,
    OrderHistory,
    OrderLine,
    OrderUnit,
    Product,
    ReturnClaim,
    Shipment,
    User,
)
from tori.real_catalogue import KINDS
from tori.warranty import ends_on
from tori.warranty_terms import find_terms, records

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
official_hosts = {
    "Giant": {"giant.vn", "www.giant-bicycles.com"},
    "Liv": {"www.liv-cycling.com"},
    "Trek": {"www.trekbikes.com"},
    "Bontrager": {"www.trekbikes.com"},
    "Specialized": {"www.specialized.com"},
    "Canyon": {"www.canyon.com"},
    "Brompton": {"global.brompton.com"},
    "Bell": {"www.bellhelmets.com"},
    "CamelBak": {"www.camelbak.com"},
    "Fizik": {"www.fizik.com"},
    "Maxxis": {"www.maxxis.com"},
    "Shimano": {"bike.shimano.com"},
    "SRAM": {"www.sram.com"},
    "Wahoo": {"www.wahoofitness.com"},
}


def set_brand(sku: str, brand: str) -> None:
    with Session(database_engine()) as db, db.begin():
        product = db.scalar(select(Product).where(Product.slug == sku))
        assert product
        product.provenance = {"brand": brand}


def order_units(order_id: UUID) -> list[OrderUnit]:
    with Session(database_engine()) as db:
        return list(
            db.scalars(
                select(OrderUnit)
                .join(OrderLine)
                .where(OrderLine.order_id == order_id)
                .order_by(OrderUnit.source_store_id)
            )
        )


def deliver(shipment_id: UUID | None, when: datetime) -> None:
    with Session(database_engine()) as db, db.begin():
        shipment = db.get(Shipment, shipment_id)
        assert shipment
        shipment.status = "delivered"
        shipment.shipped_at = shipment.delivered_at = when


def test_every_term_names_an_official_page_and_only_known_gaps_remain() -> None:
    for row in records():
        assert urlsplit(row.source_url).hostname in official_hosts[row.brand]
        assert urlsplit(row.source_url).scheme == "https"
        assert row.read_on >= date(2026, 12, 23)
    catalogue = json.loads(
        (Path(__file__).parents[1] / "data" / "catalogue-real.json").read_text()
    )
    slugs = {item["id"] for item in catalogue}
    kinds = {KINDS[item["department"]] for item in catalogue}
    pairs = {f"{KINDS[item['department']]}/{item['category']}" for item in catalogue}
    for row in records():
        assert set(row.covers) <= slugs | kinds | pairs
    assert {
        item["id"]
        for item in catalogue
        if not find_terms(
            item["brand"], KINDS[item["department"]], item["category"], item["id"]
        )
    } == {"sahoo-12-in-1-multi-tool", "sahoo-le-saddle-bag", "topeak-cagemount"}


def test_warranty_end_follows_the_calendar_and_is_never_guessed() -> None:
    late = datetime.fromisoformat("2026-08-30T18:30:00+00:00")  # 31 August in Vietnam
    assert ends_on(late, 6) == date(2027, 2, 28)
    assert ends_on(late, 60) == date(2031, 8, 31)
    assert ends_on(late, "lifetime") is None
    assert ends_on(None, 24) is None


def test_product_shows_brand_terms_or_says_none(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    client, sku, _ = checkout_data
    path = f"/api/products/{sku}/warranty"
    assert client.get(path).json() == []
    set_brand(sku, "Sahoo")
    assert client.get(path).json() == []
    set_brand(sku, "Giant")
    terms = client.get(path).json()
    assert {term["part"]["en"]: term["term"] for term in terms}["Frame"] == 60
    assert all(
        term["condition"]["vi"] and term["source_url"] and term["read_on"]
        for term in terms
    )
    assert client.get(f"/api/products/{uuid4().hex}/warranty").status_code == 404
    # The assistant and the Android app read BikeDetail, so the terms stay out of it.
    assert not {"warranty", "warranties"} & BikeDetail.model_fields.keys()


def test_order_keeps_the_terms_it_was_placed_with(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    client = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    set_brand(sku, "Trek")
    order_id = create_paid_split_delivery(client, sku, stores)
    set_brand(sku, "Giant")
    path = f"/api/orders/{order_id}/warranty"
    first, second = order_units(order_id)
    received = datetime.fromisoformat("2026-12-20T03:00:00+00:00")
    deliver(first.shipment_id, received)
    response = client.get(path)
    assert response.headers["cache-control"] == "no-store"
    units = {UUID(unit["unit_id"]): unit for unit in response.json()}
    assert units.keys() == {first.id, second.id}
    terms = {term["part"]["en"]: term for term in units[first.id]["terms"]}
    assert units[first.id]["saved_with_order"]
    assert terms["Frame and rigid fork"]["term"] == "lifetime"
    assert terms["Frame and rigid fork"]["ends_on"] is None
    parts = "Trek and Bontrager parts, paint and decals"
    assert terms[parts]["ends_on"] == "2028-12-20"
    assert units[second.id]["received_at"] is None
    assert all(term["ends_on"] is None for term in units[second.id]["terms"])

    with Session(database_engine()) as db, db.begin():
        order = db.get(Order, order_id)
        assert order
        order.snapshot = {k: v for k, v in order.snapshot.items() if k != "warranties"}
    older = {UUID(unit["unit_id"]): unit for unit in client.get(path).json()}[first.id]
    assert not older["saved_with_order"]
    assert "Frame" in {term["part"]["en"] for term in older["terms"]}
    assert all(term["ends_on"] is None for term in older["terms"])

    set_brand(sku, "Trek")
    with TestClient(app, base_url=origin, client=(uuid4().hex, 50000)) as other:
        assert other.get(path).status_code == 401
        other.get("/api/cart")
        assert other.get(path).status_code in (401, 404)


def test_no_end_date_when_the_page_does_not_cover_vietnam(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    client = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    set_brand(sku, "Canyon")
    order_id = create_paid_split_delivery(client, sku, stores)
    first, _ = order_units(order_id)
    deliver(first.shipment_id, datetime.fromisoformat("2026-12-20T03:00:00+00:00"))
    unit = next(
        unit
        for unit in client.get(f"/api/orders/{order_id}/warranty").json()
        if unit["unit_id"] == str(first.id)
    )
    assert unit["received_at"] and unit["terms"][0]["term"] == 72
    assert [term["ends_on"] for term in unit["terms"]] == [None, None]


def customer(order_id: UUID | None = None) -> TestClient:
    """A signed-in customer, who owns the order when one is given."""
    client = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    email = f"{uuid4().hex}@example.test"
    with Session(database_engine()) as db, db.begin():
        user = User(email=email, password_hash=passwords.hash("local-test"))
        db.add(user)
        db.flush()
        if order_id:
            db.add(OrderClaim(order_id=order_id, user_id=user.id))
    assert client.post(
        "/api/auth/login",
        headers=headers,
        json={"email": email, "password": "local-test"},
    ).is_success
    return client


def staff(store: int | None) -> TestClient:
    client = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    staff_login(client, store)
    return client


now = datetime.fromisoformat("2026-12-20T03:00:00+00:00")


def test_frame_serial_scope_correction_and_privacy(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    public, sku, stores = checkout_data
    set_brand(sku, "Giant")
    guest = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    order_id = create_paid_split_delivery(guest, sku, stores)
    first, second = order_units(order_id)
    path = f"/api/admin/orders/{order_id}/units/{first.id}/serial"
    serial = uuid4().hex[:12].upper()
    body = {"serial": f" {serial[:6].lower()} {serial[6:]} ", "previous": None}
    desk, wrong_desk, owner = staff(stores[0]), staff(stores[1]), customer(order_id)
    assert owner.put(path, headers=headers, json=body).status_code == 403
    assert wrong_desk.put(path, headers=headers, json=body).status_code == 404
    early = desk.put(path, headers=headers, json=body)
    assert early.status_code == 409
    assert early.json()["detail"]["code"] == "bike_not_handed_over"

    deliver(first.shipment_id, now)
    deliver(second.shipment_id, now)
    assert owner.get("/api/me/bikes").json()[0]["serial"] is None
    mark = audit_mark()
    for bad in ("", "ab", "x" * 41, "số khung"):
        refused = desk.put(path, headers=headers, json={**body, "serial": bad})
        assert refused.status_code == 422
    for _ in range(2):  # a retry changes nothing
        saved = desk.put(path, headers=headers, json=body)
        assert saved.status_code == 200, saved.text
        assert saved.json() == {"serial": serial}

    fixed = uuid4().hex[:12].upper()
    stale = desk.put(path, headers=headers, json={"serial": fixed, "previous": None})
    assert stale.json()["detail"]["code"] == "serial_changed"
    change = {"serial": fixed, "previous": serial}
    silent = desk.put(path, headers=headers, json=change)
    assert silent.json()["detail"]["code"] == "reason_required"
    change["reason"] = "Misread one digit"
    assert desk.put(path, headers=headers, json=change).is_success
    with Session(database_engine()) as db:
        rows = db.scalars(
            select(FrameSerial)
            .where(FrameSerial.unit_id == first.id)
            .order_by(FrameSerial.id)
        ).all()
        assert [(row.serial, row.reason, row.holds) for row in rows] == [
            (serial, None, False),
            (fixed, "Misread one digit", True),
        ]
        audit = db.scalars(
            select(AdminAuditEvent)
            .where(AdminAuditEvent.id > mark, AdminAuditEvent.action == "order.serial")
            .order_by(AdminAuditEvent.id)
        ).all()
        assert [(row.subject_id, row.store_id) for row in audit] == [
            (str(first.id), stores[0])
        ] * 2
    for change_history in (
        "UPDATE frame_serials SET serial = 'OTHER' WHERE unit_id = :unit",
        "DELETE FROM frame_serials WHERE unit_id = :unit",
    ):
        with (
            pytest.raises(DBAPIError),
            Session(database_engine()) as db,
            db.begin(),
        ):
            db.execute(text(change_history), {"unit": first.id})

    card = next(
        card
        for card in owner.get("/api/me/bikes").json()
        if card["bike_unit_id"] == str(first.id)
    )
    assert card["serial"] == fixed
    order_path = f"/api/orders/{order_id}"
    assert fixed in owner.get(f"{order_path}/handover").text
    mine = {row["unit_id"]: row for row in owner.get(f"{order_path}/warranty").json()}
    assert mine[str(first.id)]["serial"] == fixed
    assert mine[str(second.id)]["serial"] is None
    stranger = customer()
    for page in ("handover", "warranty"):
        assert stranger.get(f"{order_path}/{page}").status_code == 404
    assert stranger.get("/api/me/bikes").json() == []
    desk_path = f"/api/admin/orders/{order_id}"
    assert fixed in desk.get(f"{desk_path}/warranty").text
    assert "no-store" in desk.get(f"{desk_path}/warranty").headers["cache-control"]
    assert fixed in staff(None).get(f"{desk_path}/warranty").text
    other = wrong_desk.get(f"{desk_path}/warranty")
    assert [row["unit_id"] for row in other.json()] == [str(second.id)]
    assert fixed not in other.text and fixed not in wrong_desk.get(desk_path).text
    assert owner.get(f"{desk_path}/warranty").status_code == 403
    for page in ("", "/warranty"):
        assert fixed not in public.get(f"/api/products/{sku}{page}").text


def test_one_serial_is_one_bike_per_brand_until_it_is_sold_again(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    set_brand(sku, "Giant")
    guest = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    order_id = create_paid_split_delivery(guest, sku, stores)
    units = order_units(order_id)
    for unit in units:
        deliver(unit.shipment_id, now)
    admins = [staff(None), staff(None)]
    serial = uuid4().hex[:12].upper()

    def save(index: int) -> int:
        return (
            admins[index]
            .put(
                f"/api/admin/orders/{order_id}/units/{units[index].id}/serial",
                headers=headers,
                json={"serial": serial, "previous": None},
            )
            .status_code
        )

    with ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(save, range(2)))
    assert sorted(codes) == [200, 409]
    kept, blocked = codes.index(200), codes.index(409)
    assert save(blocked) == 409

    # The first bike came back to stock, and the same bike is now the other sale.
    with Session(database_engine()) as db, db.begin():
        returned = db.get(OrderUnit, units[kept].id)
        assert returned
        returned.disposition = "restored"
    assert save(blocked) == 200
    assert save(kept) == 409
    shown = guest.get(f"/api/orders/{order_id}/warranty").json()
    assert [row["serial"] for row in shown] == [serial, serial]

    # Another brand may use the same number.
    with Session(database_engine()) as db, db.begin():
        db.add(
            FrameSerial(
                unit_id=units[kept].id,
                brand="Trek",
                serial=serial,
                actor_id=db.scalars(select(User.id)).first(),
                store_id=stores[0],
            )
        )


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_only_bikes_take_a_frame_serial(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    guest = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    order_id = create_paid_split_delivery(guest, sku, stores)
    unit = order_units(order_id)[0]
    deliver(unit.shipment_id, now)
    refused = staff(None).put(
        f"/api/admin/orders/{order_id}/units/{unit.id}/serial",
        headers=headers,
        json={"serial": "ABC123", "previous": None},
    )
    assert refused.status_code == 404


def test_warranty_request_runs_from_fault_to_closed(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    set_brand(sku, "Giant")
    guest = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    order_id = create_paid_split_delivery(guest, sku, stores)
    first, second = order_units(order_id)
    owner = customer(order_id)
    path = f"/api/orders/{order_id}/warranty-requests"
    body = {"unit_id": str(first.id), "fault": "The headset creaks"}

    def ask(
        client: TestClient, data: dict[str, str], key: str | None = None
    ) -> tuple[int, dict[str, Any]]:
        response = client.post(
            path, headers={**headers, "Idempotency-Key": key or uuid4().hex}, json=data
        )
        return response.status_code, response.json()

    early = ask(owner, body)
    assert early == (409, {"detail": {"code": "warranty_unavailable"}})
    deliver(first.shipment_id, now)
    deliver(second.shipment_id, now)
    assert ask(customer(), body)[0] == 404
    assert ask(owner, {**body, "unit_id": str(uuid4())})[0] == 409
    assert ask(owner, {**body, "fault": "  "})[0] == 422
    created = ask(owner, body, "one")
    assert created[0] == 201
    assert ask(owner, body, "one") == created
    assert ask(owner, {**body, "fault": "Other"}, "one")[0] == 409
    again = ask(owner, body)
    assert again == (409, {"detail": {"code": "warranty_already_requested"}})

    def seen(client: TestClient, page: str) -> dict[str, Any]:
        rows = client.get(page).json()
        found: dict[str, Any] = next(
            row for row in rows if row["unit_id"] == str(first.id)
        )
        return found

    mine = f"/api/orders/{order_id}/warranty"
    unit = seen(owner, mine)
    assert not unit["can_request"]
    assert [(row["status"], row["fault"]) for row in unit["requests"]] == [
        ("requested", "The headset creaks")
    ]
    frame = next(term for term in unit["terms"] if term["part"]["en"] == "Frame")
    assert (unit["received_at"][:10], frame["ends_on"]) == ("2026-12-20", "2031-12-20")

    request_id = created[1]["request_id"]
    desk, wrong_desk = staff(stores[0]), staff(stores[1])
    queue = "/api/admin/warranty-requests"
    assert request_id in {row["id"] for row in desk.get(queue).json()}
    assert request_id not in {row["id"] for row in wrong_desk.get(queue).json()}
    assert owner.get(queue).status_code == 403
    decide = f"/api/admin/orders/{order_id}/warranty-requests/{request_id}"

    def move(
        client: TestClient, previous: str, status: str, note: str | None = None
    ) -> tuple[int, str | None]:
        response = client.post(
            decide,
            headers=headers,
            json={"previous": previous, "status": status, "note": note},
        )
        detail = response.json().get("detail")
        return response.status_code, detail["code"] if detail else None

    assert move(owner, "requested", "accepted")[0] == 403
    assert move(wrong_desk, "requested", "accepted")[0] == 404
    assert move(desk, "requested", "refused") == (409, "reason_required")
    assert move(desk, "requested", "repaired") == (409, "warranty_step_unavailable")
    mark = audit_mark()
    assert move(desk, "requested", "accepted") == (200, None)
    assert move(desk, "requested", "refused", "Late") == (409, "warranty_changed")
    assert move(desk, "accepted", "sent_to_brand", "Sent on Monday") == (200, None)
    row = seen(owner, mine)["requests"][0]
    assert (row["status"], row["note"]) == ("sent_to_brand", "Sent on Monday")
    assert move(desk, "sent_to_brand", "repaired") == (200, None)
    assert move(desk, "repaired", "closed") == (200, None)
    assert move(desk, "closed", "accepted") == (409, "warranty_step_unavailable")
    assert request_id not in {row["id"] for row in desk.get(queue).json()}
    with Session(database_engine()) as db:
        steps = db.execute(
            select(OrderHistory.operation, OrderHistory.details)
            .where(
                OrderHistory.order_id == order_id,
                OrderHistory.operation.startswith("warranty:"),
            )
            .order_by(OrderHistory.id)
        ).all()
        assert [step.operation.split(":")[2] for step in steps] == [
            "requested",
            "accepted",
            "sent_to_brand",
            "repaired",
            "closed",
        ]
        assert steps[2].details == {"note": "Sent on Monday"}
        audited = db.scalars(
            select(AdminAuditEvent.subject_id).where(
                AdminAuditEvent.id > mark,
                AdminAuditEvent.action == "warranty.update",
            )
        ).all()
        assert audited == [request_id] * 4

    # A closed request leaves room for the next fault; a refusal tells the reason.
    assert seen(owner, mine)["can_request"]
    status, second_request = ask(owner, {**body, "fault": "The paint peels"})
    assert status == 201
    decide = f"{decide.rsplit('/', 1)[0]}/{second_request['request_id']}"
    assert move(desk, "requested", "refused", "Scratched in a fall") == (200, None)
    refused = seen(owner, mine)["requests"][1]
    assert (refused["status"], refused["note"]) == ("refused", "Scratched in a fall")


@pytest.mark.parametrize("checkout_data", ["part"], indirect=True)
def test_a_part_without_terms_can_be_claimed_but_a_returned_one_cannot(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    guest = TestClient(app, base_url=origin, client=(uuid4().hex, 50000))
    order_id = create_paid_split_delivery(guest, sku, stores)
    first, second = order_units(order_id)
    for unit in (first, second):
        deliver(unit.shipment_id, now)
    with Session(database_engine()) as db, db.begin():
        db.add(
            ReturnClaim(
                unit_id=second.id,
                order_id=order_id,
                status="requested",
                reason="Wrong part",
                requested_at=now,
                cutoff_at=now,
            )
        )
    path = f"/api/orders/{order_id}/warranty"

    def ask(unit: OrderUnit) -> int:
        return guest.post(
            f"{path}-requests",
            headers={**headers, "Idempotency-Key": uuid4().hex},
            json={"unit_id": str(unit.id), "fault": "It broke"},
        ).status_code

    can = {row["unit_id"]: row["can_request"] for row in guest.get(path).json()}
    assert can == {str(first.id): True, str(second.id): False}
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(ask, [first, first])) == [201, 409]
    assert ask(second) == 409
    desk = staff(None).get(f"/api/admin/orders/{order_id}/warranty").json()
    claimed = next(row for row in desk if row["unit_id"] == str(first.id))
    assert claimed["terms"] == [] and claimed["requests"][0]["fault"] == "It broke"
