import csv
import io
from datetime import date, datetime, timedelta
from typing import cast
from uuid import UUID, uuid4

import test_checkout
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_checkout import headers, origin, pay_request, staff_login

from tori.admin_csv import fingerprint, limit_bytes
from tori.db import database_engine
from tori.main import app
from tori.models import (
    DeskStockMovement,
    Inventory,
    PickupSlot,
    Store,
    Variant,
    WorkshopDay,
)
from tori.rates import local_time

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
csv_headers = {**headers, "Content-Type": "text/csv"}
export = "/api/admin/csv/export"
write = "/api/admin/csv/import"


def rows(content: bytes) -> list[dict[str, str]]:
    assert content.startswith(b"\xef\xbb\xbf")
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline="")))


def encode(values: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(values[0]))
    writer.writeheader()
    writer.writerows(values)
    return buffer.getvalue().encode("utf-8-sig")


def post_file(
    client: TestClient, path: str, content: bytes, token: str | None = None
) -> Response:
    request_headers = {**csv_headers, **({"X-Tori-Preview": token} if token else {})}
    return cast(
        Response,
        client.post(f"{write}/{path}", content=content, headers=request_headers),
    )


def test_admin_csv_round_trip_stale_batches_and_row_errors(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, stores = checkout_data
    first, second = stores
    with Session(database_engine()) as db, db.begin():
        variant_id = db.scalar(select(Variant.id).where(Variant.sku == sku))
        assert variant_id is not None
        db.add(
            Inventory(
                store_id=first, variant_id=variant_id, lot="=lot", on_hand=3, held=2
            )
        )
    with TestClient(app, base_url=origin, client=(uuid4().hex, 5000)) as admin:
        staff_login(admin, None)
        exported = admin.get(f"{export}/stock")
        assert (
            exported.status_code == 200
            and exported.headers["cache-control"] == "no-store"
        )
        selected = [
            row
            for row in rows(exported.content)
            if row["sku"] == sku and row["lot"] != "unverified"
        ]
        assert len(selected) == 1 and selected[0]["lot"] == "'=lot"
        original_stock = encode(selected)
        clean = post_file(admin, "stock/preview", original_stock).json()
        assert not clean["errors"] and not clean["changes"]

        valid = encode([{**selected[0], "on_hand": "6"}])
        invalid = encode(
            [{**selected[0], "on_hand": "6"}, {**selected[0], "sku": "missing"}]
        )
        bad = post_file(admin, "stock/preview", invalid).json()
        assert (
            bad["errors"] == [{"row": 3, "code": "unknown_sku"}]
            and bad["fingerprint"] is None
        )
        refused = post_file(
            admin, "stock/apply", invalid, fingerprint(invalid, "stock")
        ).json()
        assert refused["errors"] == bad["errors"]
        below = encode([{**selected[0], "on_hand": "1"}])
        assert post_file(admin, "stock/preview", below).json()["errors"] == [
            {"row": 2, "code": "stock_below_held"}
        ]
        duplicate = encode([selected[0], selected[0]])
        assert post_file(admin, "stock/preview", duplicate).json()["errors"] == [
            {"row": 3, "code": "duplicate_row"}
        ]
        assert (
            post_file(admin, "stock/preview", b"x" * (limit_bytes + 1)).status_code
            == 413
        )
        assert post_file(admin, "weights/preview", b"\xff").json()["errors"] == [
            {"row": 1, "code": "invalid_csv"}
        ]
        preview = post_file(admin, "stock/preview", valid).json()
        assert (
            preview["changes"][0]["before"] == "3"
            and preview["changes"][0]["after"] == "6"
        )
        with Session(database_engine()) as db:
            stock = db.get(Inventory, (first, variant_id, "=lot"))
            assert stock is not None and stock.on_hand == 3
        assert (
            post_file(
                admin, "stock/apply", valid + b"\r\n", preview["fingerprint"]
            ).status_code
            == 409
        )
        assert not post_file(
            admin, "stock/apply", valid, preview["fingerprint"]
        ).json()["errors"]
        stale = post_file(admin, "stock/apply", valid, preview["fingerprint"]).json()
        assert stale["errors"] == [{"row": 2, "code": "row_changed"}]
        with Session(database_engine()) as db:
            stock = db.get(Inventory, (first, variant_id, "=lot"))
            assert stock is not None and (
                stock.on_hand,
                stock.held,
                stock.revision,
            ) == (6, 2, 2)
            movement = db.get(DeskStockMovement, (first, variant_id, "=lot", 2))
            assert movement is not None and movement.delta == 3

        exported = admin.get(f"{export}/products", params={"store_id": second})
        product = next(row for row in rows(exported.content) if row["sku"] == sku)
        weights = encode([{**product, "weight_grams": "6250"}])
        preview = post_file(admin, "weights/preview", weights).json()
        assert preview["changes"][0]["before"] == "5000"
        with Session(database_engine()) as db, db.begin():
            variant = db.get(Variant, variant_id)
            assert variant is not None and variant.weight_grams == 5000
        assert not post_file(
            admin, "weights/apply", weights, preview["fingerprint"]
        ).json()["errors"]
        with Session(database_engine()) as db:
            variant = db.get(Variant, variant_id)
            assert variant is not None and (
                variant.weight_grams,
                variant.price_vnd,
                variant.revision,
            ) == (6250, 6_500_125, 2)


def test_csv_exports_are_store_scoped_and_orders_have_no_contact_details(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    first, second = stores
    day = date(2099, 1, 4)
    start = datetime.combine(day, datetime.min.time(), local_time) + timedelta(hours=9)
    with Session(database_engine()) as db, db.begin():
        codes = dict(db.execute(select(Store.id, Store.code)).tuples().all())
        variant = db.scalar(select(Variant).where(Variant.sku == sku))
        assert variant is not None
        first_stock = db.get(Inventory, (first, variant.id, "unverified"))
        assert first_stock is not None
        db.delete(first_stock)
        slot = PickupSlot(
            store_id=second,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            capacity=1,
        )
        db.add_all(
            [
                slot,
                PickupSlot(
                    store_id=first,
                    starts_at=start,
                    ends_at=start + timedelta(hours=1),
                    capacity=0,
                    closed=True,
                ),
            ]
        )
        db.add_all(
            [
                WorkshopDay(store_id=first, day=day, intervals=[]),
                WorkshopDay(store_id=second, day=day, intervals=[[480, 600]]),
            ]
        )
        db.flush()
        slot_id = slot.id
    order = pay_request(buyer, sku, 1, pickup_store_id=second, pickup_slot_id=slot_id)
    placed = buyer.post(
        "/api/orders", headers={**headers, "Idempotency-Key": "csv"}, json=order
    )
    assert placed.status_code == 201, placed.text
    order_id = str(UUID(placed.json()["order_id"]))
    with (
        TestClient(app, base_url=origin, client=(sku, 5001)) as staff,
        TestClient(app, base_url=origin, client=(sku, 5002)) as admin,
    ):
        assert staff.get(f"{export}/orders").status_code == 401
        staff_login(staff, first)
        staff_login(admin, None)
        assert all(
            row["store"] == codes[first]
            for row in rows(staff.get(f"{export}/stock").content)
        )
        assert all(
            row["sku"] != sku for row in rows(staff.get(f"{export}/products").content)
        )
        assert order_id not in staff.get(f"{export}/orders").text
        a = admin.get(f"{export}/orders")
        assert {"order_id": order_id, "state": "pending"} in rows(a.content)
        assert "buyer@example.test" not in a.text and "000123" not in a.text
        assert "address" not in a.text.splitlines()[0]
        assert (
            staff.get(f"{export}/stock", params={"store_id": second}).status_code == 404
        )
        for kind in ("workshop-days", "pickup-slots"):
            result = staff.get(
                f"{export}/{kind}",
                params={"start": day.isoformat(), "end": day.isoformat()},
            )
            filtered = rows(result.content)
            assert len(filtered) == 1 and filtered[0]["store"] == codes[first]
            assert not rows(
                staff.get(
                    f"{export}/{kind}",
                    params={"start": "2099-01-03", "end": "2099-01-03"},
                ).content
            )
        assert post_file(staff, "stock/preview", b"x").status_code == 403
        assert post_file(staff, "stock/apply", b"x", "a" * 64).status_code == 403
