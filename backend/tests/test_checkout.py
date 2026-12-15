import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.auth import passwords, session_cookie
from tori.db import database_engine
from tori.main import app
from tori.models import Bike, Inventory, Quote, Store, User, Variant
from tori.rates import RateObservation, database_time, local_time, refresh_rate

pytestmark = pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Set TORI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database",
)
origin = "https://tori.test"
headers = {"Origin": origin}


@pytest.fixture
def checkout_data(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, str, list[int]]]:
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    monkeypatch.setenv("APP_ORIGIN", origin)
    sku = uuid4().hex
    with Session(database_engine()) as db:
        bike = Bike(slug=sku, category="city", published=True)
        db.add(bike)
        db.flush()
        variant = Variant(
            sku=sku, bike_id=bike.id, size="M", finish="black", price_vnd=6_500_125
        )
        db.add(variant)
        db.flush()
        stores = list(db.scalars(select(Store.id).order_by(Store.id)))
        assert len(stores) == 2
        db.add_all(
            Inventory(store_id=store, variant_id=variant.id, on_hand=1)
            for store in stores
        )
        db.commit()
    with TestClient(app, base_url=origin) as client:
        yield client, sku, stores


def test_guest_cart_revision_stock_csrf_and_isolation(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    client, sku, stores = checkout_data
    response = client.get("/api/cart")
    cart = response.json()
    assert response.headers["cache-control"] == "no-store"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    path = f"/api/cart/lines/{sku}"
    data = {"revision": cart["revision"], "quantity": 2}
    assert client.put(path, json=data).status_code == 403
    assert (
        client.put(path, headers=headers, json={**data, "quantity": 3}).json()[
            "detail"
        ]["code"]
        == "stock_unavailable"
    )
    updated = client.put(path, headers=headers, json=data).json()
    assert updated["lines"][0]["size"] == "M"
    assert [
        (stock["store_id"], stock["available"])
        for stock in updated["lines"][0]["stock"]
    ] == [(store, 1) for store in stores]
    assert updated["revision"] == cart["revision"] + 1
    assert (
        client.put(path, headers=headers, json=data).json()["detail"]["code"]
        == "cart_changed"
    )
    with TestClient(app, base_url=origin) as other:
        assert other.get("/api/cart").json()["lines"] == []
        assert (
            other.post(
                "/api/quotes",
                headers=headers,
                json={
                    "checkout_id": updated["checkout_id"],
                    "revision": updated["revision"],
                    "locale": "vi",
                    "pickup_store_id": stores[0],
                },
            ).status_code
            == 404
        )
    assert (
        client.delete(
            path, headers=headers, params={"revision": updated["revision"]}
        ).json()["lines"]
        == []
    )


def test_member_adopts_browsers_guest_checkout(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    client, sku, _ = checkout_data
    engine = database_engine()
    email = f"{sku}@example.test"
    with Session(engine) as db:
        db.add(User(email=email, password_hash=passwords.hash("local-test")))
        db.commit()
    assert (
        client.post(
            "/api/auth/login",
            headers=headers,
            json={"email": email, "password": "local-test"},
        ).status_code
        == 200
    )
    token = client.cookies.get(session_cookie)
    assert token is not None
    both_tabs = Barrier(2)

    def checkout_in_tab() -> str:
        with TestClient(app, base_url=origin) as tab:
            both_tabs.wait(timeout=5)
            response = tab.get(
                "/api/cart", headers={"Cookie": f"{session_cookie}={token}"}
            )
            assert response.status_code == 200
            return str(response.json()["checkout_id"])

    with ThreadPoolExecutor(max_workers=2) as tabs:
        first = tabs.submit(checkout_in_tab)
        second = tabs.submit(checkout_in_tab)
        assert first.result() == second.result()
    original = client.get("/api/cart").json()
    assert original["checkout_id"] == first.result()
    assert client.post("/api/logout", headers=headers).status_code == 204
    guest = client.get("/api/cart").json()
    assert guest["checkout_id"] != original["checkout_id"]
    assert (
        client.put(
            f"/api/cart/lines/{sku}",
            headers=headers,
            json={"revision": guest["revision"], "quantity": 1},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/auth/login",
            headers=headers,
            json={"email": email, "password": "local-test"},
        ).status_code
        == 200
    )
    member = client.get("/api/cart").json()
    assert member["checkout_id"] == guest["checkout_id"]
    assert member["lines"][0]["sku"] == sku
    assert client.get("/api/cart").json()["checkout_id"] == member["checkout_id"]
    assert client.post("/api/logout", headers=headers).status_code == 204
    assert client.get("/api/cart").json()["lines"] == []


def test_pickup_quote_rate_outage_and_immutable_rounding(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    client, sku, stores = checkout_data
    engine = database_engine()
    cart = client.get("/api/cart").json()
    cart = client.put(
        f"/api/cart/lines/{sku}",
        headers=headers,
        json={"revision": cart["revision"], "quantity": 2},
    ).json()
    request = {
        "checkout_id": cart["checkout_id"],
        "revision": cart["revision"],
        "locale": "en",
        "pickup_store_id": stores[1],
    }
    with Session(engine) as db:
        today = database_time(db).astimezone(local_time).date()
    source = f"fake-{sku}"

    class FakeRate:
        current: RateObservation | None = None

        def fetch(self) -> RateObservation:
            if self.current is None:
                raise OSError("offline")
            return self.current

    adapter = FakeRate()
    assert not refresh_rate(engine, adapter)
    response = client.post("/api/quotes", headers=headers, json=request)
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "60"
    adapter.current = RateObservation(source, today - timedelta(days=1), Decimal(25000))
    assert refresh_rate(engine, adapter)
    adapter.current = None
    assert not refresh_rate(engine, adapter)
    response = client.post("/api/quotes", headers=headers, json=request)
    assert response.status_code == 201
    frozen = response.json()
    assert frozen["rate_stale"]
    assert frozen["transfer_days"] == [3, 5]
    assert [line["store_id"] for line in frozen["allocations"]] == list(
        reversed(stores)
    )
    assert frozen["total_minor"] == 52_002

    adapter.current = RateObservation(source, today, Decimal(26000))
    assert refresh_rate(engine, adapter)
    newer = client.post("/api/quotes", headers=headers, json=request).json()
    assert newer["rate_id"] != frozen["rate_id"]
    assert not newer["rate_stale"]
    assert newer["total_minor"] == 50_000
    local = client.post(
        "/api/quotes", headers=headers, json={**request, "locale": "vi"}
    ).json()
    assert local["rate_id"] is None
    assert local["total_minor"] == 13_000_250
    with Session(engine) as db:
        saved = db.scalar(select(Quote).where(Quote.id == frozen["quote_id"]))
        assert saved is not None
        assert saved.snapshot["quote"] == frozen
        variant_id = db.scalar(select(Variant.id).where(Variant.sku == sku))
        assert list(
            db.scalars(select(Inventory.held).where(Inventory.variant_id == variant_id))
        ) == [0, 0]
