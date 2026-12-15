import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.db import database_engine
from tori.demo import seed_demo
from tori.main import app
from tori.models import Bike, Inventory, Store, Variant, unverified_lot

pytestmark = pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Set TORI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database",
)


def test_catalogue_demo_translations_and_filters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    with Session(database_engine()) as db:
        seed_demo(db)
        assert seed_demo(db) == 0
        db.commit()

    client = TestClient(app)
    assert len(client.get("/api/bikes").json()) >= 6
    matches = client.get(
        "/api/bikes",
        params={
            "locale": "en",
            "category": "city",
            "size": "M",
            "in_stock": True,
            "max_price_vnd": 6_500_000,
        },
    ).json()
    demo = next(bike for bike in matches if bike["slug"] == "demo-city")
    assert demo["name"] == "Cloud Lane"
    assert demo["demo"] and demo["available"] == 4
    assert client.get("/api/bikes", params={"size": "XXL"}).json() == []
    assert (
        client.get(
            "/api/bikes", params={"min_price_vnd": 2, "max_price_vnd": 1}
        ).status_code
        == 422
    )
    detail = client.get("/api/bikes/demo-city").json()
    assert detail["name"] == "Phố Mây"
    assert detail["variants"][0]["price_vnd"] == 6_500_000
    assert detail["media"] is None
    assert client.get("/api/bikes/missing").status_code == 404

    with Session(database_engine()) as db:
        variant = db.scalar(select(Variant).where(Variant.sku == "DEMO-CITY-M"))
        bike = db.scalar(select(Bike).where(Bike.slug == "demo-city"))
        store = db.scalar(select(Store).where(Store.code == "hcmc"))
        assert variant is not None and bike is not None and store is not None
        inventory = db.get(Inventory, (store.id, variant.id, unverified_lot))
        assert inventory is not None
        inventory.held = 1
        db.commit()
        try:
            assert (
                client.get("/api/bikes/demo-city").json()["variants"][0]["available"]
                == 3
            )
        finally:
            inventory.held = 0
            db.commit()
