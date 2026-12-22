import json
import os
from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from tori.admin_audit import audit_change
from tori.auth import passwords
from tori.db import database_engine
from tori.demo import catalogue_path
from tori.main import app
from tori.models import Bike, Inventory, Product, ProductFinish, Store, User, Variant

pytestmark = pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Set TORI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database",
)
origin = "https://tori.test"


@pytest.fixture
def workspace(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[str, str, str]]:
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    monkeypatch.setenv("APP_ORIGIN", origin)
    unique = uuid4().hex
    slug = f"trek-precaliber-20-7-speed-{unique}"
    with Session(database_engine()) as db:
        stores = {store.code: store.id for store in db.scalars(select(Store))}
        bike = Bike(slug=slug, category="kids", published=False)
        db.add(bike)
        db.flush()
        # The legacy catalogue can already hold a product with no fit or media data.
        product = Product(bike_id=bike.id, slug=slug, kind="bike", category="kids")
        db.add(product)
        db.flush()
        db.add(ProductFinish(product_id=product.id, name=""))
        db.flush()
        variant = Variant(
            bike_id=bike.id,
            product_id=product.id,
            sku=slug,
            size="",
            finish="",
            options={"size": "", "finish": ""},
            price_vnd=7_900_000,
        )
        db.add(variant)
        db.flush()
        db.add_all(
            Inventory(store_id=stores[code], variant_id=variant.id, on_hand=stock)
            for code, stock in (("hcmc", 3), ("hanoi", 17))
        )
        db.add_all(
            User(
                email=f"{unique}-{role}@example.test",
                password_hash=passwords.hash("test-password"),
                role=role,
                store_id=stores["hanoi"] if role == "staff" else None,
            )
            for role in ("admin", "staff", "customer")
        )
        db.commit()
        bike_id, variant_id = bike.id, variant.id
    try:
        yield unique, f"/api/admin/products/{slug}", slug
    finally:
        with Session(database_engine()) as db:
            db.execute(delete(Inventory).where(Inventory.variant_id == variant_id))
            db.execute(delete(Variant).where(Variant.id == variant_id))
            db.execute(delete(Bike).where(Bike.id == bike_id))
            db.execute(delete(User).where(User.email.startswith(unique)))
            db.commit()


def sign_in(client: TestClient, unique: str, role: str) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": f"{unique}-{role}@example.test", "password": "test-password"},
        headers={"Origin": origin},
    )
    assert response.status_code == 200


def test_audit_filters_paging_and_atomic_append(
    workspace: tuple[str, str, str],
) -> None:
    unique, path, _ = workspace
    client = TestClient(app, base_url=origin, client=(unique, 5000))
    audit = "/api/admin/audit"
    headers = {"Origin": origin}
    sign_in(client, unique, "staff")
    assert client.get(audit).status_code == 403
    sign_in(client, unique, "admin")
    with Session(database_engine()) as db:
        actor = db.scalar(
            select(User.id).where(User.email == f"{unique}-admin@example.test")
        )
        assert actor is not None
        audit_change(db, actor, "discount.code")
        db.flush()
        db.rollback()
    params = {"actor_id": str(actor), "action": "product.edit", "limit": "1"}
    copy = {"name": "Private name", "description": "Private message"}
    for revision in (1, 2):
        body = {"revision": revision, "vi": copy, "en": copy}
        assert client.patch(path, json=body, headers=headers).status_code == 200
        assert client.patch(path, json=body, headers=headers).status_code == 409
    first = client.get(audit, params=params).json()
    assert len(first["entries"]) == 1 and first["next_before"] is not None
    second = client.get(audit, params={**params, "before": first["next_before"]}).json()
    assert len(second["entries"]) == 1 and second["next_before"] is None
    assert second["entries"][0]["id"] < first["entries"][0]["id"]
    assert first["entries"][0]["actor_id"] == str(actor)
    assert "Private" not in json.dumps(first)
    assert not client.get(audit, params={**params, "action": "discount.code"}).json()[
        "entries"
    ]
    assert not client.get(
        audit, params={**params, "until": "2000-01-01T00:00:00Z"}
    ).json()["entries"]
    assert client.get(audit, params={**params, "since": "2000-01-01T00:00:00Z"}).json()[
        "entries"
    ]
    with (
        Session(database_engine()) as db,
        pytest.raises(DBAPIError, match="append-only"),
    ):
        db.execute(
            text("DELETE FROM admin_audit_events WHERE actor_id = :actor"),
            {"actor": actor},
        )


def test_staff_stock_is_store_scoped_and_catalogue_edits_are_admin_only(
    workspace: tuple[str, str, str],
) -> None:
    unique, path, slug = workspace
    bike = next(
        row
        for row in json.loads(catalogue_path.read_bytes())
        if row["id"] == "trek-precaliber-20-7-speed"
    )
    body = {
        "revision": 1,
        "vi": {"name": bike["name"], "description": bike["description"]["vi"]},
        "en": {
            "name": f"Trek {bike['name']}",
            "description": bike["description"]["en"],
        },
    }
    client = TestClient(app, base_url=origin, client=(unique, 5000))
    assert client.get(path).status_code == 401
    sign_in(client, unique, "customer")
    assert client.get("/api/admin/products").status_code == 403
    assert client.get(path).status_code == 403

    sign_in(client, unique, "staff")
    assert client.get("/api/admin/products").status_code == 200
    response = client.get(path, params={"locale": "en", "store": "hcmc"})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    staff = response.json()
    assert staff["translations"] == {}
    assert staff["stock"] == [{"sku": slug, "store": "Hanoi", "available": 17}]
    assert client.patch(path, json=body, headers={"Origin": origin}).status_code == 403

    sign_in(client, unique, "admin")
    data = client.get(path, params={"locale": "en"}).json()
    assert sorted(stock["available"] for stock in data["stock"]) == [3, 17]
    assert client.patch(path, json=body).status_code == 403
    modified = client.patch(path, json=body, headers={"Origin": origin})
    assert modified.status_code == 200
    assert modified.json()["revision"] == 2
    assert modified.json()["translations"] == {"vi": body["vi"], "en": body["en"]}
    assert client.patch(path, json=body, headers={"Origin": origin}).status_code == 409
    assert (
        next(
            item
            for item in client.get("/api/admin/products?locale=en").json()
            if item["slug"] == slug
        )["name"]
        == 'Trek Precaliber 20" 7-Speed'
    )
