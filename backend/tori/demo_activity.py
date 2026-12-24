"""Demo activity: cash orders, free workshop assessments and stock receipts.

Everything goes through the shop's own API in this process, so stock, payments,
history and audit rows follow the same rules as real use. Demo customers live at
`demo_activity_domain`, whose mail the mail worker closes unsent. Each item has a
fixed key, so a second run adds nothing.
"""

import os
import secrets
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from tori.account_mail import demo_activity_domain
from tori.auth import passwords
from tori.models import (
    Assessment,
    DeskStockMovement,
    Inventory,
    Order,
    PickupSlot,
    Product,
    Service,
    Store,
    User,
    Variant,
)
from tori.rates import database_time, local_time
from tori.refunds import ChargeSnapshot, ProviderRefund, submit_refund

customer_count = 20
# Per (store, sku): units received before any order, and at most that many orders.
receipt = 3
store_codes = ("hcmc", "hanoi")
provinces = {"hcmc": "ho-chi-minh", "hanoi": "ha-noi"}
# What happens to each order after it is placed, with how many of each.
pickup_mix = {"collect": 30, "refuse": 5, "wait": 10, "refund": 5}
bike_mix = {"wait": 8}
delivery_mix = {"deliver": 20, "cancel": 5, "shipped": 7, "returned": 4}
booking_count = 30


@dataclass
class Plan:
    key: str
    customer: int
    store: str
    sku: str
    method: str
    outcome: str


class NoProviderCalls:
    """Cash refunds never reach Stripe; fail loudly if one tries."""

    def check_charge(self, intent_id: str) -> ChargeSnapshot:
        raise AssertionError("demo activity must not check a Stripe charge")

    def submit(self, intent_id: str, amount_minor: int, key: str) -> ProviderRefund:
        raise AssertionError("demo activity must not submit a Stripe refund")


def customer_email(number: int) -> str:
    return f"khach-demo-{number:02}@{demo_activity_domain}"


staff_emails = {
    "admin": f"quan-tri-demo@{demo_activity_domain}",
    "hcmc": f"nhan-vien-demo-hcmc@{demo_activity_domain}",
    "hanoi": f"nhan-vien-demo-hanoi@{demo_activity_domain}",
}


class Activity:
    def __init__(self, engine: Engine, app: Any) -> None:
        self.engine = engine
        self.app = app
        self.origin = os.environ.get("APP_ORIGIN", "http://localhost:5173")
        self.headers = {"Origin": self.origin}
        self.clients: dict[str, TestClient] = {}
        with Session(engine) as db:
            self.stores = {
                store.code: store.id
                for store in db.scalars(
                    select(Store).where(Store.code.in_(store_codes))
                )
            }

    def client(self, email: str, role: str, store: str | None) -> TestClient:
        """A signed-in client; the password is new each run and never shown."""
        if email in self.clients:
            return self.clients[email]
        password = secrets.token_urlsafe(24)
        with Session(self.engine) as db, db.begin():
            db.execute(
                insert(User)
                .values(
                    email=email,
                    password_hash=passwords.hash(password),
                    email_verified_at=func.clock_timestamp(),
                    role=role,
                    store_id=self.stores[store] if store else None,
                )
                .on_conflict_do_update(
                    index_elements=[User.email],
                    set_={"password_hash": passwords.hash(password)},
                )
            )
        # Its own address, so the order and login limits count each demo person apart.
        client = TestClient(self.app, base_url=self.origin, client=(email, 50000))
        login = client.post(
            "/api/auth/login",
            headers=self.headers,
            json={"email": email, "password": password},
        )
        assert login.status_code == 200, login.text
        self.clients[email] = client
        return client

    def customer(self, number: int) -> TestClient:
        return self.client(customer_email(number), "customer", None)

    def staff(self, store: str | None) -> TestClient:
        return self.client(
            staff_emails[store or "admin"], "staff" if store else "admin", store
        )

    def post(self, client: TestClient, path: str, key: str, body: Any) -> Any:
        done = client.post(
            path, headers={**self.headers, "Idempotency-Key": key}, json=body
        )
        assert done.status_code in (200, 201), (path, done.text)
        return done.json()

    # Stock receipts -------------------------------------------------------

    def receive(self, number: int, store: str, sku: str) -> bool:
        reason = f"Dữ liệu demo: nhập hàng mẫu (demo-activity-{number:02})"
        store_id = self.stores[store]
        with Session(self.engine) as db:
            if db.scalar(
                select(DeskStockMovement.revision).where(
                    DeskStockMovement.reason == reason
                )
            ):
                return False
            row = db.scalar(
                select(Inventory)
                .join(Variant, Variant.id == Inventory.variant_id)
                .where(Inventory.store_id == store_id, Variant.sku == sku)
                .order_by(Inventory.lot)
            )
            assert row is not None, (store, sku)
            lot, revision = row.lot, row.revision
        staff = self.staff(store)
        done = staff.post(
            f"/api/admin/stock/{store_id}",
            headers=self.headers,
            json={
                "sku": sku,
                "lot": lot,
                "action": "receive",
                "delta": receipt,
                "revision": revision,
                "reason": reason,
            },
        )
        assert done.status_code == 200, done.text
        return True

    # Orders ---------------------------------------------------------------

    def slot(self, store: str, index: int) -> int:
        """A pickup time two or more days ahead: a bike needs a day of preparation."""
        with Session(self.engine) as db:
            soon = database_time(db) + timedelta(days=2)
            slots = list(
                db.scalars(
                    select(PickupSlot.id)
                    .where(
                        PickupSlot.store_id == self.stores[store],
                        PickupSlot.starts_at >= soon,
                    )
                    .order_by(PickupSlot.starts_at, PickupSlot.id)
                )
            )
        assert slots, f"no pickup times at {store}: run python -m tori.demo first"
        return slots[index % len(slots)]

    def place(self, plan: Plan, index: int) -> tuple[TestClient, UUID, dict[str, Any]]:
        buyer = self.customer(plan.customer)
        cart = buyer.get("/api/cart").json()
        cart = buyer.put(
            f"/api/cart/lines/{plan.sku}",
            headers=self.headers,
            json={
                "checkout_id": cart["checkout_id"],
                "revision": cart["revision"],
                "quantity": 1,
            },
        ).json()
        destination: dict[str, Any] = (
            {
                "pickup_store_id": self.stores[plan.store],
                "pickup_slot_id": self.slot(plan.store, index),
            }
            if plan.method == "cash_pickup"
            else {
                "delivery_locality": provinces[plan.store],
                "delivery_address": f"Địa chỉ demo số {plan.customer}, không có thật",
            }
        )
        quote = self.post(
            buyer,
            "/api/quotes",
            plan.key,
            {
                "checkout_id": cart["checkout_id"],
                "revision": cart["revision"],
                "locale": "vi",
                "payment_method": plan.method,
                **destination,
            },
        )
        placed = self.post(
            buyer,
            "/api/orders",
            plan.key,
            {
                "checkout_id": cart["checkout_id"],
                "revision": cart["revision"],
                "quote_id": quote["quote_id"],
                "payment_method": plan.method,
                "email": customer_email(plan.customer),
                "name": f"Khách demo {plan.customer:02}",
                "phone": f"09000000{plan.customer:02}",
            },
        )
        order_id = UUID(placed["order_id"])
        return buyer, order_id, placed

    def run_order(self, plan: Plan, index: int) -> bool:
        with Session(self.engine) as db:
            if db.scalar(select(Order.id).where(Order.request_key == plan.key)):
                return False
        buyer, order_id, placed = self.place(plan, index)
        amount = placed["cash"]["amount_minor"]
        desk = f"/api/admin/orders/{order_id}"
        staff = self.staff(plan.store)
        key = plan.key
        if plan.method == "cash_pickup":
            if plan.outcome in ("collect", "refund"):
                self.post(
                    staff,
                    f"{desk}/cash/pickup",
                    key,
                    {"action": "collect", "amount_minor": amount},
                )
            elif plan.outcome == "refuse":
                self.post(
                    staff,
                    f"{desk}/cash/pickup",
                    key,
                    {
                        "action": "refuse",
                        "reason": "Dữ liệu demo: khách không đến nhận",
                    },
                )
            if plan.outcome == "refund":
                self.refund(buyer, order_id, key)
            return True
        detail = buyer.get(f"/api/orders/{order_id}").json()
        shipment = detail["shipments"][0]["id"]
        path = f"{desk}/shipments/{shipment}"
        if plan.outcome == "cancel":
            self.post(
                buyer,
                f"/api/orders/{order_id}/shipments/{shipment}/cancel",
                key,
                {"revision": detail["revision"]},
            )
            return True
        self.post(staff, f"{path}/dispatch", key, {"tracking": f"DEMO-{key}"})
        if plan.outcome == "deliver":
            self.post(
                staff,
                f"{path}/cash",
                key,
                {"action": "collect", "amount_minor": amount},
            )
        elif plan.outcome == "returned":
            self.post(
                staff,
                f"{path}/cash",
                key,
                {"action": "refuse", "reason": "Dữ liệu demo: khách từ chối nhận"},
            )
            self.post(
                staff,
                f"{path}/cash",
                f"{key}-return",
                {
                    "action": "return",
                    "condition": "saleable",
                    "reason": "Dữ liệu demo: hàng về kho",
                },
            )
        return True

    def refund(self, buyer: TestClient, order_id: UUID, key: str) -> None:
        detail = buyer.get(f"/api/orders/{order_id}").json()
        claim = self.post(
            buyer,
            f"/api/orders/{order_id}/returns",
            key,
            {
                "unit_ids": [detail["units"][0]["id"]],
                "reason": "Dữ liệu demo: đổi ý, hàng chưa dùng",
                "revision": detail["revision"],
            },
        )["claim_ids"][0]
        admin = self.staff(None)
        desk = f"/api/admin/orders/{order_id}"
        for action in ("approve", "receive", "settle"):
            self.post(
                admin,
                f"{desk}/returns/{claim}",
                f"{key}-{action}",
                {
                    "action": action,
                    "condition": "saleable",
                    "verified_issue": "unused",
                    "reason": "Dữ liệu demo: hàng chưa dùng",
                },
            )
        refund = admin.get(desk).json()["cash_refunds"][0]
        # The payment worker may get there first; a second submit changes nothing.
        submit_refund(self.engine, NoProviderCalls(), UUID(refund["id"]))
        self.post(
            admin,
            f"{desk}/cash/refunds/{refund['id']}/pay",
            f"{key}-pay",
            {"amount_minor": refund["amount_minor"]},
        )

    # Workshop -------------------------------------------------------------

    def run_booking(self, number: int) -> bool:
        key = f"demo-activity-booking-{number:02}"
        with Session(self.engine) as db:
            if db.scalar(
                select(Assessment.booking_id).where(Assessment.request_key == key)
            ):
                return False
            service = db.get(Service, "repair-assessment")
            assert service is not None
            today = database_time(db).astimezone(local_time).date()
        # Two per customer at most: the shop allows two open assessments each.
        buyer = self.customer(number % customer_count + 1)
        store = store_codes[number % 2]
        day = today + timedelta(days=2 + number % 14)
        starts = datetime.combine(day, time(9 + number // 14 * 2), local_time)
        self.post(
            buyer,
            "/api/bookings/assessments",
            key,
            {
                "store_id": self.stores[store],
                "starts_at": starts.isoformat(),
                "service_revision": service.revision,
            },
        )
        return True


def plan_orders(
    engine: Engine, stores: dict[str, int]
) -> tuple[list[Plan], list[tuple[str, str]]]:
    """Orders and the (store, sku) pairs restocked for them, in a fixed order."""
    with Session(engine) as db:
        rows = db.execute(
            select(Variant.sku, Product.kind, Variant.price_vnd)
            .join(Product, Product.id == Variant.product_id)
            .where(
                Product.lifecycle == "active",
                ~Variant.archived,
                Variant.price_vnd.is_not(None),
            )
            .order_by(Variant.sku)
        ).all()
    # COD is only for one accessory under a million dong, fee included.
    cheap = [
        sku for sku, kind, price in rows if kind == "accessory" and price < 900_000
    ]
    other = [sku for sku, kind, _ in rows if kind not in ("bike", "accessory")]
    bikes = [sku for sku, kind, _ in rows if kind == "bike"]
    groups = (
        ("cash_delivery", delivery_mix, cheap[:7]),
        ("cash_pickup", pickup_mix, other[:9]),
        ("cash_pickup", bike_mix, bikes[:4]),
    )
    plans: list[Plan] = []
    pairs: list[tuple[str, str]] = []
    for method, mix, skus in groups:
        slots = [(store, sku) for sku in skus for store in store_codes]
        pairs += slots
        outcomes = [outcome for outcome, count in mix.items() for _ in range(count)]
        assert len(outcomes) <= len(slots) * receipt, (method, len(skus))
        for index, outcome in enumerate(outcomes):
            store, sku = slots[index % len(slots)]
            plans.append(Plan("", 0, store, sku, method, outcome))
    for number, plan in enumerate(plans, start=1):
        plan.key = f"demo-activity-order-{number:03}"
        plan.customer = (number - 1) % customer_count + 1
    return plans, pairs


def seed_activity(engine: Engine) -> dict[str, int]:
    from tori.main import app

    # Cash is the only payment that needs no provider; this process only.
    os.environ["TORI_CASH_ENABLED"] = "1"
    activity = Activity(engine, app)
    plans, pairs = plan_orders(engine, activity.stores)
    added = {"stock_moves": 0, "orders": 0, "bookings": 0}
    for number, (store, sku) in enumerate(pairs, start=1):
        added["stock_moves"] += activity.receive(number, store, sku)
    for index, plan in enumerate(plans):
        added["orders"] += activity.run_order(plan, index)
    for number in range(1, booking_count + 1):
        added["bookings"] += activity.run_booking(number)
    return added
