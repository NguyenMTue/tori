import csv
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, make_url, select, text, update
from sqlalchemy.orm import Session
from test_checkout import headers, origin, pay_request

from tori.account_mail import MailMessage, deliver_mail, is_demo_activity
from tori.db import database_engine
from tori.demo import (
    accounts,
    catalogue_path,
    provinces_path,
    weight_bands,
    weights_path,
)
from tori.demo_activity import (
    Activity,
    backdated,
    open_outcomes,
    plan_orders,
    planned,
    reached,
    seed_activity,
)
from tori.main import app, expire_cash_orders
from tori.models import (
    Assessment,
    DeskStockMovement,
    Inventory,
    Order,
    OrderAction,
    OrderHistory,
    OutboxJob,
    Payment,
    Product,
    Refund,
    ReturnClaim,
    Shipment,
    WorkshopDay,
)
from tori.orders import decide_capture
from tori.rates import database_time, local_time
from tori.real_catalogue import (
    VariantWeightSource,
    read_variant_weights,
    seed_real_catalogue,
)

backend = Path(__file__).resolve().parents[1]
secrets = {variable: f"{variable.lower()}-{uuid4().hex}" for *_, variable in accounts}


@pytest.fixture
def empty_database(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if "TORI_TEST_DATABASE_URL" not in os.environ:
        pytest.skip("Set TORI_TEST_DATABASE_URL to a disposable PostgreSQL server")
    url = make_url(os.environ["TORI_TEST_DATABASE_URL"])
    name = f"tori_demo_{uuid4().hex}"
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    try:
        monkeypatch.setenv(
            "DATABASE_URL", url.set(database=name).render_as_string(hide_password=False)
        )
        monkeypatch.setenv("APP_ORIGIN", origin)
        monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fixture")
        monkeypatch.delenv("STRIPE_LOG", raising=False)
        for variable in secrets:
            monkeypatch.delenv(variable, raising=False)
        yield
        database_engine().dispose()
    finally:
        with server.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
        server.dispose()


def run(*command: str, **environment: str) -> tuple[int, str]:
    done = subprocess.run(
        [sys.executable, "-m", *command],
        cwd=backend,
        env={**os.environ, **environment},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    output = done.stdout + done.stderr
    assert not any(secret in output for secret in environment.values())
    return done.returncode, output


def counts() -> dict[str, int]:
    tables = (
        "products",
        "inventory",
        "delivery_localities",
        "delivery_coverage",
        "shipping_weight_bands",
        "pickup_slots",
        "workshop_days",
        "users",
    )
    with database_engine().connect() as db:
        return {
            table: db.scalar(text(f"SELECT count(*) FROM {table}")) or 0
            for table in tables
        }


def buy(sku: str, **destination: int | str | list[str]) -> dict[str, object]:
    with TestClient(app, base_url=origin) as client:
        body = pay_request(client, sku, 1, **destination)
        placed = client.post(
            "/api/orders", headers={**headers, "Idempotency-Key": sku}, json=body
        )
        assert placed.status_code == 201, placed.text
        order_id = placed.json()["order_id"]
        total = client.get(f"/api/orders/{order_id}").json()["total_minor"]
        with Session(database_engine()) as db, db.begin():
            decide_capture(db, UUID(order_id), f"intent-{sku}", total, "VND")
        order: dict[str, object] = client.get(f"/api/orders/{order_id}").json()
        assert order["state"] == "kept"
        return order


def test_one_command_makes_an_empty_database_sellable(empty_database: None) -> None:
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output

    status, output = run("tori.demo", TORI_DEMO_ADMIN_PASSWORD="too-short")
    assert status == 1 and "TORI_DEMO_ADMIN_PASSWORD" in output
    assert counts()["products"] == counts()["users"] == 0

    status, output = run("tori.demo")
    assert status == 0, output
    assert counts()["users"] == 0
    status, output = run("tori.demo", **secrets)
    assert status == 0, output
    seeded = counts()
    assert seeded == {
        **seeded,
        "products": 84,
        "delivery_localities": 34,
        "delivery_coverage": 68,
        "shipping_weight_bands": 102,
        "pickup_slots": 168,
        "workshop_days": 56,
        "users": 4,
    }

    with TestClient(app, base_url=origin) as client:
        for email, role, _, variable in accounts:
            signed_in = client.post(
                "/api/auth/login",
                headers=headers,
                json={"email": email, "password": secrets[variable]},
            )
            assert signed_in.json() == {"email": email, "role": role}
    with TestClient(app, base_url=origin) as client:
        store = next(
            row["id"]
            for row in client.get("/api/stores").json()
            if row["code"] == "hcmc"
        )
        slots = client.get("/api/pickup-slots", params={"store_id": store}).json()
        # A bike needs 24 hours of preparation.
        slot = slots[6]["id"]

    bike = buy("TORI-GIANT-ESCAPE-DISC-2-3", pickup_store_id=store, pickup_slot_id=slot)
    assert bike["appointment"] and not bike["shipments"]
    accessory = buy(
        "TORI-CAMELBAK-PODIUM-620-1",
        delivery_locality="can-tho",
        delivery_address="1 Demo Street, Phường Ninh Kiều",
    )
    assert accessory["fee_minor"] == 35_000 and accessory["shipments"]

    before = counts()
    status, output = run("tori.demo", **secrets)
    assert status == 1 and "--allow-orders" in output
    status, output = run("tori.demo", "--allow-orders", **secrets)
    assert status == 0, output
    assert counts() == before == seeded


def test_a_shop_seeded_from_an_older_snapshot_gets_the_new_products(
    empty_database: None, tmp_path: Path
) -> None:
    assert run("alembic", "upgrade", "head")[0] == 0
    records = json.loads(catalogue_path.read_bytes())
    tyre = "maxxis-pursuer-700x28c"
    # The older snapshot gave the tyre a bike's spec table and lacked half the items.
    old = [
        {**record, "specs": {"Lốp xe/Tires": "Giant S-R4, 700×25"}}
        if record["id"] == tyre
        else record
        for index, record in enumerate(records)
        if index % 2 or record["id"] == tyre
    ]
    prefixes = {f"TORI-{record['id'].upper()}-" for record in old}
    with weights_path.open(newline="") as source:
        rows = list(csv.DictReader(source))
    old_weights = tmp_path / "weights.csv"
    with old_weights.open("w", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(
            row for row in rows if row["sku"][: row["sku"].rindex("-") + 1] in prefixes
        )
    old_snapshot = tmp_path / "catalogue.json"
    old_snapshot.write_text(json.dumps(old))
    with Session(database_engine()) as db, db.begin():
        assert seed_real_catalogue(db, old_snapshot, old_weights) == len(old)

    status, output = run("tori.demo")
    assert status == 0, output
    assert counts()["products"] == len(records)
    with Session(database_engine()) as db:
        product = db.scalar(select(Product).where(Product.slug == tyre))
        assert product is not None
        assert product.specs == {} and product.provenance["specs"] is None


def test_every_weighed_bike_fits_the_seeded_delivery_bands() -> None:
    weights = read_variant_weights(weights_path)
    slugs = {
        f"TORI-{row['id'].upper()}-"
        for row in json.loads(catalogue_path.read_text())
        if row["department"] == "bikes"
    }
    bikes = {
        sku: source
        for sku, source in weights.items()
        if sku[: sku.rindex("-") + 1] in slugs
    }
    assert len(bikes) == 138
    assert max(source.source_grams for source in bikes.values()) == 24_303
    assert weight_bands[-1][0] >= 24_303


def test_a_chain_sold_longer_than_the_weighed_one_has_no_weight() -> None:
    # SRAM gives 240 g for 114 links; the shop sells 126.
    chain = "TORI-SRAM-XX-SL-EAGLE-TRANSMISSION-CHAIN-1"
    assert chain not in read_variant_weights(weights_path)


def test_only_a_plain_maker_figure_counts_for_the_whole_model(tmp_path: Path) -> None:
    row = {
        "sku": "BIKE-1",
        "status": "model_figure",
        "variant_size": "S",
        "finish": "",
        "source_grams": "13600",
        "applicable_size": "M",
        "url": "https://www.example.com/bike",
        "access_date": "2026-12-22",
        "quoted_figure": "13.6 kg (M)",
        "source_level": "maker",
        "weight_basis": "bare",
    }
    path = tmp_path / "weights.csv"

    def read(**changes: str) -> dict[str, VariantWeightSource]:
        with path.open("w", newline="") as target:
            writer = csv.DictWriter(target, fieldnames=list(row))
            writer.writeheader()
            writer.writerow({**row, **changes})
        return read_variant_weights(path)

    assert read()["BIKE-1"].status == "model_figure"
    assert read(status="other_size") == {}
    changes: dict[str, str]
    for changes in (
        {"quoted_figure": "From 13.6 kg"},
        {"quoted_figure": "ab 13,6 kg"},
        {"source_level": "dealer"},
        {"status": "exact"},
    ):
        with pytest.raises(ValueError, match="BIKE-1"):
            read(**changes)


def test_checkout_provinces_match_the_delivery_areas() -> None:
    fields = ("code", "name_vi", "name_en")
    areas = json.loads(provinces_path.read_text())
    picker = json.loads(
        (backend.parent / "frontend" / "src" / "provinces.json").read_text()
    )
    assert len(areas) == 34
    assert [[row[field] for field in fields] for row in picker] == [
        [row[field] for field in fields] for row in areas
    ]
    assert sum(len(row["wards"]) for row in picker) == 3321


def test_journal_is_added_once_and_keeps_edits(empty_database: None) -> None:
    assert run("alembic", "upgrade", "head")[0] == 0
    code, output = run("tori.demo")
    assert code == 0 and "Added 4 journal articles." in output, output
    with database_engine().begin() as db:
        db.execute(
            text(
                "UPDATE journal_posts SET title_vi = 'Edited' WHERE slug = 'chon-co-xe'"
            )
        )
        covers = db.scalar(text("SELECT count(cover_url) FROM journal_posts"))
    assert covers == 4
    code, output = run("tori.demo", "--journal-only")
    assert code == 0 and "Added 0 journal articles." in output, output
    with TestClient(app, base_url=origin) as client:
        for locale in ("vi", "en"):
            listed = client.get(f"/api/journal?locale={locale}").json()
            assert len(listed) == 4
            for post in listed:
                article = client.get(f"/api/journal/{post['slug']}?locale={locale}")
                assert article.json()["body"]
                words = len(re.sub(r"\]\([^)]*\)", "]", article.json()["body"]).split())
                assert 400 <= words <= 700, (post["slug"], locale, words)
        edited = client.get("/api/journal/chon-co-xe?locale=vi").json()
        assert edited["title"] == "Edited"


class NoMail:
    def __init__(self) -> None:
        self.sent: list[MailMessage] = []

    def send(self, message: MailMessage) -> None:
        self.sent.append(message)


def stock() -> dict[tuple[int, int, str], int]:
    with Session(database_engine()) as db:
        return {
            (row.store_id, row.variant_id, row.lot): row.on_hand - row.held
            for row in db.scalars(select(Inventory))
        }


def activity_counts() -> dict[str, int]:
    tables = (
        "orders",
        "order_history",
        "assessments",
        "desk_stock_movements",
        "refunds",
        "users",
        "sessions",
        "outbox_jobs",
        "reviews",
        "review_changes",
    )
    with database_engine().connect() as db:
        return {
            table: db.scalar(text(f"SELECT count(*) FROM {table}")) or 0
            for table in tables
        }


def test_demo_activity_is_opt_in_quiet_and_added_once(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The shop keeps cash off for customers; the seed turns it on for itself only.
    monkeypatch.setenv("TORI_CASH_ENABLED", "0")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    assert activity_counts()["orders"] == 0
    before = stock()

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    first = activity_counts()
    assert 80 <= first["orders"] <= 120
    assert first["assessments"] == 30
    assert first["desk_stock_movements"] == 40
    assert first["refunds"] == 5
    assert first["reviews"] == first["review_changes"] == 0
    after = stock()
    assert after.keys() == before.keys()
    assert all(after[row] >= before[row] for row in before)

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    assert "Added 0 orders, 0 workshop bookings, 0 stock receipts." in output
    assert activity_counts() == first

    engine = database_engine()
    mail = NoMail()
    while deliver_mail(engine, mail):
        pass
    assert mail.sent == []
    with Session(engine) as db:
        statuses = set(db.scalars(select(OutboxJob.status)))
        assert statuses == {"done"}
        now = database_time(db)
        orders = list(db.scalars(select(Order)))
        assert all(
            is_demo_activity(order.snapshot["contact"]["email"]) for order in orders
        )
        placed = {
            order.id: datetime.fromisoformat(order.snapshot["reserved_at"])
            for order in orders
        }
        assert all(now - timedelta(days=60) < at <= now for at in placed.values())
        assert len({at.date() for at in placed.values()}) >= 30
        for row in db.scalars(select(OrderHistory)):
            assert placed[row.order_id] - timedelta(minutes=1) <= row.recorded_at <= now
        for shipment in db.scalars(
            select(Shipment).where(Shipment.shipped_at.is_not(None))
        ):
            assert shipment.shipped_at is not None
            assert placed[shipment.order_id] <= shipment.shipped_at
            assert (
                shipment.delivered_at is None
                or shipment.shipped_at <= shipment.delivered_at
            )
        received = list(db.scalars(select(DeskStockMovement.recorded_at)))
        assert all(
            now - timedelta(days=60) < at < min(placed.values()) for at in received
        )
        still_due = select(Order.deadline).join(Payment, Payment.order_id == Order.id)
        assert all(
            at > now for at in db.scalars(still_due.where(Payment.state == "cash_due"))
        )


def test_demo_activity_rerun_finishes_an_order_a_crash_left_half_done(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "0")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    post = Activity.post

    def crash(
        self: Activity, client: TestClient, path: str, key: str, body: object
    ) -> object:
        done = post(self, client, path, key, body)
        if key.endswith("-approve"):
            raise RuntimeError("stopped after the first refund approval")
        return done

    engine = database_engine()
    monkeypatch.setattr(Activity, "post", crash)
    with pytest.raises(RuntimeError):
        seed_activity(engine)
    monkeypatch.setattr(Activity, "post", post)

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    assert "Finished 1 half-done orders." in output
    plans, _ = plan_orders(engine, Activity(engine, app).stores)
    with Session(engine) as db:
        assert list(db.scalars(select(Refund.status))) == ["succeeded"] * 5
        assert set(db.scalars(select(ReturnClaim.status))) == {"completed"}
        for plan in plans:
            order_id = db.scalar(select(Order.id).where(Order.request_key == plan.key))
            assert order_id is not None, plan.key
            assert reached(db, order_id) == planned[plan.outcome], plan.key
            marker = db.get(OrderAction, (order_id, backdated))
            assert (marker is None) == (plan.outcome in open_outcomes), plan.key


def test_demo_activity_rerun_counts_a_voided_waiting_pickup_as_done(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "0")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    engine = database_engine()
    # The server voids open pickups once their deadline passes.
    pickups = select(Payment.order_id).where(
        Payment.method == "cash_pickup", Payment.state == "cash_due"
    )
    with Session(engine) as db, db.begin():
        waiting = list(db.scalars(pickups))
        assert len(waiting) == 18
        db.execute(
            update(Order)
            .where(Order.id.in_(waiting))
            .values(deadline=database_time(db) - timedelta(minutes=1))
        )
    expire_cash_orders(engine)
    with Session(engine) as db:
        assert {reached(db, order_id) for order_id in waiting} == {"void"}
    before = activity_counts()

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    assert "did not reach their planned state" not in output
    assert "Finished" not in output
    assert activity_counts() == before


def test_demo_activity_skips_a_booking_whose_workshop_day_is_closed(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "1")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    engine = database_engine()
    activity = Activity(engine, app)
    # Bookings 1 and 15 both fall on the Hanoi workshop three days ahead.
    with Session(engine) as db, db.begin():
        today = database_time(db).astimezone(local_time).date()
        closed = db.execute(
            update(WorkshopDay)
            .where(
                WorkshopDay.store_id == activity.stores["hanoi"],
                WorkshopDay.day == today + timedelta(days=3),
            )
            .values(intervals=[])
            .returning(WorkshopDay.day)
        ).all()
        assert len(closed) == 1

    assert activity.run_booking(1) == "full"
    assert activity.run_booking(2) == "added"
    assert activity.run_booking(15) == "full"
    assert activity.run_booking(16) == "added"
    with Session(engine) as db:
        assert db.scalar(select(func.count()).select_from(Assessment)) == 2


def test_demo_activity_leaves_a_real_order_under_a_demo_key_alone(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "1")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    engine = database_engine()
    activity = Activity(engine, app)
    plans, _ = plan_orders(engine, activity.stores)
    index, plan = 36, plans[36]
    assert plan.key == "demo-activity-order-037"
    assert plan.outcome not in open_outcomes
    # A real customer happens to send the same key from their own account.
    real = "real-customer@example.test"
    with monkeypatch.context() as patch:
        patch.setattr("tori.demo_activity.customer_email", lambda number: real)
        _, real_id, _ = activity.place(plan, index)
    with Session(engine) as db:
        before = db.get_one(Order, real_id)
        snapshot, deadline = before.snapshot, before.deadline

    status, output = run("tori.demo", "--activity")
    assert status == 1, output
    assert "so they were skipped: demo-activity-order-037" in output
    with Session(engine) as db:
        order = db.get_one(Order, real_id)
        assert order.snapshot == snapshot
        assert order.deadline == deadline
        assert db.get(OrderAction, (real_id, backdated)) is None
        assert reached(db, real_id) == "cash_due"
        keyed = select(Order.id).where(Order.request_key == plan.key)
        assert list(db.scalars(keyed)) == [real_id]
        demo = select(Order.snapshot["contact"]["email"].astext)
        emails = list(db.scalars(demo.where(Order.id != real_id)))
        assert len(emails) == len(plans) - 1
        assert all(is_demo_activity(email) for email in emails)


def test_demo_activity_rerun_moves_a_receipt_a_crash_left_at_seed_time(
    empty_database: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TORI_CASH_ENABLED", "0")
    status, output = run("alembic", "upgrade", "head")
    assert status == 0, output
    status, output = run("tori.demo")
    assert status == 0, output
    add_receipt = Activity.add_receipt

    def crash(self: Activity, store: str, sku: str, reason: str) -> None:
        add_receipt(self, store, sku, reason)
        raise RuntimeError("stopped before the receipt was moved back")

    engine = database_engine()
    monkeypatch.setattr(Activity, "add_receipt", crash)
    with pytest.raises(RuntimeError):
        seed_activity(engine)
    monkeypatch.setattr(Activity, "add_receipt", add_receipt)

    status, output = run("tori.demo", "--activity")
    assert status == 0, output
    with Session(engine) as db:
        now = database_time(db)
        received = list(db.scalars(select(DeskStockMovement.recorded_at)))
        assert len(received) == 40
        assert all(
            now - timedelta(days=60) < at < now - timedelta(days=58) for at in received
        )
