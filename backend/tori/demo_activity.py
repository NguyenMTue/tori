"""Demo activity: cash orders, free workshop assessments and stock receipts.

Everything goes through the shop's own API in this process, so stock, payments,
history and audit rows follow the same rules as real use. Demo customers live at
`demo_activity_domain`, whose mail the mail worker closes unsent. Each item has a
fixed key, so a second run adds nothing; an order a crashed run left half done is
taken on to its planned outcome, each step replayed under its key. Finished orders and stock receipts are
then moved back over the past two months; open orders and bookings keep the seed
time, and so do the append-only ledgers (audit, handover, rewards).
"""

import os
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, Session

from tori.account_mail import demo_activity_domain
from tori.auth import passwords
from tori.models import (
    Assessment,
    DeliveryTrip,
    DeskStockMovement,
    Inventory,
    Order,
    OrderAction,
    OrderClaim,
    OrderHistory,
    OutboxJob,
    Payment,
    PickupSlot,
    Product,
    Quote,
    Refund,
    RefundAttempt,
    ReturnClaim,
    Service,
    Shipment,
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
# Still waiting on the shop or the customer: their deadlines must stay ahead.
open_outcomes = ("wait", "shipped")
# Where each outcome ends: the refund, else the shipment, else the payment state.
planned = {
    "collect": "cash_received",
    "refuse": "void",
    "wait": "cash_due",
    "refund": "succeeded",
    "deliver": "delivered",
    "cancel": "cancelled",
    "shipped": "shipped",
    "returned": "returned",
}
# Written in the backdating transaction, so a rerun knows not to move it twice.
backdated = "demo-activity:backdated"
# Demo people join first, stock arrives next, orders follow over the weeks after.
joined_ago = timedelta(days=60)
received_ago = timedelta(days=59)
iso_time = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\S*")
iso_day = re.compile(r"\d{4}-\d{2}-\d{2}")


def placed_ago(index: int) -> timedelta:
    """A fixed spread of 2 to 58 days back, at varied hours."""
    return timedelta(days=2 + index * 23 % 57, hours=index * 7 % 10)


def back(value: Any, delta: timedelta) -> Any:
    """The value moved back by delta, ISO strings inside JSON included."""
    if isinstance(value, datetime):
        return value - delta
    if isinstance(value, date):
        return value - timedelta(days=delta.days)
    if isinstance(value, dict):
        return {key: back(item, delta) for key, item in value.items()}
    if isinstance(value, list):
        return [back(item, delta) for item in value]
    if isinstance(value, str) and iso_time.fullmatch(value):
        moved = back(datetime.fromisoformat(value), delta).isoformat()
        return moved.replace("+00:00", "Z") if value.endswith("Z") else moved
    if isinstance(value, str) and iso_day.fullmatch(value):
        return back(date.fromisoformat(value), delta).isoformat()
    return value


def move_back(rows: Any, delta: timedelta, *names: str) -> None:
    for row in rows:
        for name in names:
            setattr(row, name, back(getattr(row, name), delta))


def reached(db: Session, order_id: UUID) -> str | None:
    return (
        db.scalar(select(Refund.status).where(Refund.order_id == order_id))
        or db.scalar(select(Shipment.status).where(Shipment.order_id == order_id))
        or db.scalar(select(Payment.state).where(Payment.order_id == order_id))
    )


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


def by(principal: Mapped[UUID], email: str) -> ColumnElement[bool]:
    """The row's principal is the demo person with this address."""
    return principal.in_(select(User.id).where(func.lower(User.email) == email))


def demo_order(key: str, email: str) -> Select[Order]:
    """The order under this key only if the seed's demo customer placed it."""
    return select(Order).where(
        Order.request_key == key,
        by(Order.principal, email),
        Order.snapshot["contact"]["email"].astext == email,
    )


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
                    created_at=func.clock_timestamp() - joined_ago,
                    email_verified_at=func.clock_timestamp() - joined_ago,
                    role=role,
                    store_id=self.stores[store] if store else None,
                )
                .on_conflict_do_update(
                    index_elements=[func.lower(User.email)],
                    set_={"password_hash": passwords.hash(password)},
                )
            )
        # Its own address, so the order and login limits count each demo person apart.
        # In-process https, so the browser-only Secure session cookie is kept.
        base = "https://" + self.origin.split("://", 1)[-1]
        client = TestClient(self.app, base_url=base, client=(email, 50000))
        login = client.post(
            "/api/auth/login",
            headers=self.headers,
            json={"email": email, "password": password},
        )
        if login.status_code != 200:
            raise SystemExit(
                f"Could not sign in as {email} (HTTP {login.status_code}). "
                "If the demo accounts were locked, unlock them, rerun, then lock them again."
            )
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

    def receive(self, store: str, sku: str) -> bool:
        """Whether a receipt was added; a seed receipt still at its real time is moved."""
        reason = f"Dữ liệu demo: nhập hàng mẫu (demo-activity-{store}-{sku})"
        store_id = self.stores[store]
        mine = (
            select(DeskStockMovement)
            .join(Variant, Variant.id == DeskStockMovement.variant_id)
            .where(
                DeskStockMovement.store_id == store_id,
                Variant.sku == sku,
                DeskStockMovement.action == "receive",
                DeskStockMovement.reason == reason,
                by(DeskStockMovement.actor_id, staff_emails[store]),
            )
        )
        with Session(self.engine) as db:
            found = db.scalar(mine.limit(1)) is not None
        if not found:
            self.add_receipt(store, sku, reason)
        with Session(self.engine) as db, db.begin():
            # Moved rows are at least received_ago old, so only a crash leaves one newer.
            # shortcut: a rerun over 58 days after a crash leaves that receipt at its
            # real time; add a marker column if reruns can come that late.
            fresh = received_ago - timedelta(days=1)
            move_back(
                db.scalars(
                    mine.where(
                        DeskStockMovement.recorded_at > database_time(db) - fresh
                    ).with_for_update(of=DeskStockMovement)
                ),
                received_ago,
                "recorded_at",
            )
        return not found

    def add_receipt(self, store: str, sku: str, reason: str) -> None:
        store_id = self.stores[store]
        with Session(self.engine) as db:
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

    def place(self, plan: Plan, index: int) -> tuple[TestClient, UUID, int]:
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
                # No Vietnamese number starts 00, so it can't reach a real person.
                "phone": f"00000000{plan.customer:02}",
            },
        )
        return buyer, UUID(placed["order_id"]), placed["cash"]["amount_minor"]

    def run_order(self, plan: Plan, index: int) -> str | None:
        """What this run did to the order: added, resumed, expired, stuck, taken or
        nothing."""
        email = customer_email(plan.customer)
        expired = False
        with Session(self.engine) as db:
            order = db.scalar(demo_order(plan.key, email))
            if order is None and db.scalar(
                select(Order.id).where(Order.request_key == plan.key).limit(1)
            ):
                return "taken"
            if order is not None:
                order_id = order.id
                payment = db.get(Payment, order_id)
                # A crash left it half done and the server then voided it at its
                # deadline, stock given back: it ends there, whatever was planned.
                # A waiting pickup is never half done, so its voiding is no news.
                expired = (
                    plan.outcome != "wait"
                    and db.scalar(
                        select(OrderHistory.order_id).where(
                            OrderHistory.order_id == order_id,
                            OrderHistory.operation == "cash:expired",
                        )
                    )
                    is not None
                )
                # A waiting pickup is done once placed, also after the server voided it.
                done = (
                    expired
                    or plan.outcome == "wait"
                    or reached(db, order_id) == planned[plan.outcome]
                )
                dated = db.get(OrderAction, (order_id, backdated)) is not None
        result: str | None = None
        if order is None:
            buyer, order_id, amount = self.place(plan, index)
            self.act(plan, buyer, order_id, amount)
            result, dated = "added", False
        elif not done:
            # Taken steps replay under their keys; a dispatch is skipped once made.
            try:
                assert payment is not None
                buyer = self.customer(plan.customer)
                self.act(plan, buyer, order_id, payment.expected_minor)
                with Session(self.engine) as db:
                    assert reached(db, order_id) == planned[plan.outcome]
            except AssertionError:
                return "stuck"
            result = "resumed"
        # A voided order is finished, also when its plan would have left it open.
        if (plan.outcome not in open_outcomes or expired) and not dated:
            if not self.backdate(order_id, plan.key, email, placed_ago(index)):
                return "taken"
            result = result or ("expired" if expired else "resumed")
        return result

    def act(self, plan: Plan, buyer: TestClient, order_id: UUID, amount: int) -> None:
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
            return
        detail = buyer.get(f"/api/orders/{order_id}").json()
        shipment = detail["shipments"][0]["id"]
        path = f"{desk}/shipments/{shipment}"
        preparing = detail["shipments"][0]["status"] == "preparing"
        if plan.outcome == "cancel":
            self.post(
                buyer,
                f"/api/orders/{order_id}/shipments/{shipment}/cancel",
                key,
                {"revision": detail["revision"]},
            )
            return
        if preparing:
            self.post(staff, f"{path}/trip", key, {"action": "start", "pace": "demo"})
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

    def backdate(self, order_id: UUID, key: str, email: str, delta: timedelta) -> bool:
        """Every timestamp of one finished demo order, moved back by delta.

        False, with nothing changed, if the seed's demo customer did not place it.
        """
        mine: dict[Any, tuple[str, ...]] = {
            OrderHistory: ("recorded_at", "details"),
            OrderClaim: ("claimed_at",),
            OutboxJob: ("next_run_at", "lease_until"),
            Payment: ("first_sent_at", "last_checked_at", "refund_lease_until"),
            Shipment: ("promised_on", "shipped_at", "delivered_at"),
            ReturnClaim: ("requested_at", "cutoff_at", "exchange_expires_at"),
            Refund: ("next_attempt_at",),
        }
        with Session(self.engine) as db, db.begin():
            order = db.scalar(
                demo_order(key, email).where(Order.id == order_id).with_for_update()
            )
            if order is None:
                return False
            move_back([order], delta, "deadline", "snapshot")
            move_back([db.get(Quote, order.quote_id)], delta, "expires_at", "snapshot")
            for model, names in mine.items():
                rows = db.scalars(select(model).where(model.order_id == order_id))
                move_back(rows, delta, *names)
            trips = select(DeliveryTrip).join(Shipment)
            move_back(
                db.scalars(trips.where(Shipment.order_id == order_id)),
                delta,
                "started_at",
                "moved_at",
            )
            attempts = select(RefundAttempt).join(
                Refund, Refund.id == RefundAttempt.refund_id
            )
            move_back(
                db.scalars(attempts.where(Refund.order_id == order_id)),
                delta,
                "first_sent_at",
            )
            db.add(
                OrderAction(order_id=order_id, key=backdated, digest="", response={})
            )
        return True

    def refund(self, buyer: TestClient, order_id: UUID, key: str) -> None:
        detail = buyer.get(f"/api/orders/{order_id}").json()
        # No revision: the request must stay the same for a rerun to replay it.
        claim = self.post(
            buyer,
            f"/api/orders/{order_id}/returns",
            key,
            {
                "unit_ids": [detail["units"][0]["id"]],
                "reason": "Dữ liệu demo: đổi ý, hàng chưa dùng",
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

    def run_booking(self, number: int) -> str | None:
        """What this run did to the booking: added, taken, full or nothing."""
        key = f"demo-activity-booking-{number:02}"
        # Two per customer at most: the shop allows two open assessments each.
        customer = number % customer_count + 1
        email = customer_email(customer)
        with Session(self.engine) as db:
            keyed = select(Assessment.booking_id).where(Assessment.request_key == key)
            if db.scalar(
                keyed.where(
                    by(Assessment.principal, email),
                    Assessment.request_data["contact"].astext == email,
                )
            ):
                return None
            if db.scalar(keyed.limit(1)):
                return "taken"
            service = db.get(Service, "repair-assessment")
            assert service is not None
            today = database_time(db).astimezone(local_time).date()
        buyer = self.customer(customer)
        store = store_codes[number % 2]
        day = today + timedelta(days=2 + number % 14)
        starts = datetime.combine(day, time(9 + number // 14 * 2), local_time)
        done = buyer.post(
            "/api/bookings/assessments",
            headers={**self.headers, "Idempotency-Key": key},
            json={
                "store_id": self.stores[store],
                "starts_at": starts.isoformat(),
                "service_revision": service.revision,
            },
        )
        if done.status_code == 409 and done.json()["detail"]["code"] == (
            "workshop_unavailable"
        ):
            return "full"
        assert done.status_code in (200, 201), done.text
        return "added"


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
        sku
        for sku, kind, price in rows
        if kind == "accessory" and (price or 0) < 900_000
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


def seed_activity(
    engine: Engine,
) -> tuple[dict[str, int], list[str], list[str], list[str]]:
    """Counts of what was added or finished, the orders left half done, the keys
    skipped because a row the seed did not make already uses them, and the
    bookings skipped because their workshop time is full or closed."""
    from tori.main import app

    # Cash is the only payment that needs no provider; this process only.
    os.environ["TORI_CASH_ENABLED"] = "1"
    activity = Activity(engine, app)
    plans, pairs = plan_orders(engine, activity.stores)
    added = {
        "stock_moves": 0,
        "orders": 0,
        "resumed": 0,
        "expired": 0,
        "bookings": 0,
    }
    stuck: list[str] = []
    taken: list[str] = []
    full: list[str] = []
    for store, sku in pairs:
        added["stock_moves"] += activity.receive(store, sku)
    for index, plan in enumerate(plans):
        result = activity.run_order(plan, index)
        if result == "added":
            added["orders"] += 1
        elif result in ("resumed", "expired"):
            added[result] += 1
        elif result == "stuck":
            stuck.append(plan.key)
        elif result == "taken":
            taken.append(plan.key)
    for number in range(1, booking_count + 1):
        booked = activity.run_booking(number)
        if booked == "added":
            added["bookings"] += 1
        elif booked == "taken":
            taken.append(f"demo-activity-booking-{number:02}")
        elif booked == "full":
            full.append(f"demo-activity-booking-{number:02}")
    return added, stuck, taken, full
