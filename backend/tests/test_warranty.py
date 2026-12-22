import json
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_checkout import create_paid_split_delivery, origin

from tori.catalogue import BikeDetail
from tori.db import database_engine
from tori.main import app
from tori.models import Order, OrderLine, OrderUnit, Product, Shipment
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
