from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from uuid import UUID, uuid4

import pytest
import test_checkout
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_cash import (
    cash_headers,
    delivery_order,
    delivery_zone,
    pickup_order,
    sign_in,
    together,
)
from test_checkout import (
    add_code,
    audit_actions,
    audit_mark,
    headers,
    make_overdue,
    origin,
    pay_request,
    pickup_slot,
    set_price,
    staff_login,
)

from tori.db import database_engine
from tori.main import app
from tori.models import (
    Checkout,
    ExchangeRate,
    Inventory,
    Order,
    Quote,
    RewardAccount,
    RewardEntry,
    RewardRule,
    User,
    Variant,
)
from tori.orders import close_without_capture, decide_capture, expire_due, locked_order
from tori.rates import database_time
from tori.rewards import (
    RuleTerms,
    balance,
    earned_points,
    reserve_rewards,
    reward_value,
    sync_rewards,
)

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
rules = "/api/admin/reward-rules"
# The owner's launch terms: 1 percent back.
terms = {
    "earn_vnd": 1_000,
    "redeem_vnd": 10,
    "min_points": 500,
    "max_percent": 10,
    "max_vnd": 500_000,
    "expires_days": 365,
}


def publish(admin: TestClient, values: dict[str, int]) -> int:
    history = admin.get(rules).json()
    revision = history[0]["revision"] if history else 0
    saved = admin.post(rules, headers=headers, json={"revision": revision, **values})
    assert saved.status_code == 201, saved.text
    return int(saved.json()["revision"])


@pytest.fixture
def shop(
    checkout_data: tuple[TestClient, str, list[int]], monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, TestClient, str, list[int]]]:
    """A signed-in buyer, an administrator, plenty of stock and the launch terms."""
    buyer, sku, stores = checkout_data
    monkeypatch.setenv("TORI_CASH_ENABLED", "1")
    with Session(database_engine()) as db, db.begin():
        for stock in db.scalars(
            select(Inventory).join(Variant).where(Variant.sku == sku)
        ):
            stock.on_hand = 5
    with TestClient(app, base_url=origin, client=(f"admin-{sku}", 5000)) as admin:
        staff_login(admin, None)
        sign_in(buyer, email=f"{sku}@example.test")
        publish(admin, terms)
        yield buyer, admin, sku, stores
        # The rule is shop-wide: leave it off for the other tests.
        publish(admin, {})


def buyer_id(sku: str) -> UUID:
    with Session(database_engine()) as db:
        found = db.scalar(select(User.id).where(User.email == f"{sku}@example.test"))
        assert found is not None
        return found


def past_order(user_id: UUID) -> UUID:
    with Session(database_engine()) as db, db.begin():
        checkout = Checkout(user_id=user_id, is_current=False)
        db.add(checkout)
        db.flush()
        now = database_time(db)
        quote = Quote(
            checkout_id=checkout.id, cart_revision=1, expires_at=now, snapshot={}
        )
        db.add(quote)
        db.flush()
        order = Order(
            checkout_id=checkout.id,
            quote_id=quote.id,
            principal=user_id,
            request_key=uuid4().hex,
            request_digest="test",
            currency="VND",
            state="closed",
            deadline=now,
            total_minor=0,
            snapshot={},
        )
        db.add(order)
        db.flush()
        return order.id


def grant(sku: str, points: int, days: int = 365) -> None:
    user_id = buyer_id(sku)
    order_id = past_order(user_id)
    with Session(database_engine()) as db, db.begin():
        if db.get(RewardAccount, user_id) is None:
            db.add(RewardAccount(user_id=user_id))
            db.flush()
        db.add(
            RewardEntry(
                key=f"earn:{order_id}",
                order_id=order_id,
                user_id=user_id,
                kind="earn",
                points=points,
                expires_at=database_time(db) + timedelta(days=days),
            )
        )


def points(buyer: TestClient) -> int:
    return int(buyer.get("/api/me/rewards").json()["balance"])


def ledger(order_id: UUID) -> list[tuple[str, int]]:
    with Session(database_engine()) as db:
        return sorted(
            (row.kind, row.points)
            for row in db.scalars(
                select(RewardEntry).where(RewardEntry.order_id == order_id)
            )
        )


def quote(buyer: TestClient, sku: str, **data: object) -> tuple[int, dict[str, object]]:
    cart = buyer.get("/api/cart").json()
    cart = buyer.put(
        f"/api/cart/lines/{sku}",
        headers=headers,
        json={
            "checkout_id": cart["checkout_id"],
            "revision": cart["revision"],
            "quantity": 1,
        },
    ).json()
    result = buyer.post(
        "/api/quotes",
        headers=headers,
        json={
            "checkout_id": cart["checkout_id"],
            "revision": cart["revision"],
            "locale": "vi",
            **data,
        },
    )
    body = result.json()
    return result.status_code, body if result.is_success else body["detail"]


def card_order(
    buyer: TestClient, sku: str, store: int, quantity: int = 1, **data: int
) -> UUID:
    body = pay_request(
        buyer,
        sku,
        quantity,
        pickup_store_id=store,
        pickup_slot_id=pickup_slot(store),
        **data,
    )
    placed = buyer.post("/api/orders", headers=cash_headers(uuid4().hex), json=body)
    assert placed.status_code == 201, placed.text
    return UUID(placed.json()["order_id"])


def capture(order_id: UUID) -> None:
    with Session(database_engine()) as db, db.begin():
        order = locked_order(db, order_id)
        assert order is not None
        outcome = decide_capture(
            db, order_id, f"intent-{order_id}", order.total_minor, "VND"
        )
        assert outcome == "sale"


def collect(admin: TestClient, order_id: UUID) -> None:
    done = admin.post(f"/api/admin/orders/{order_id}/collect", headers=headers)
    assert done.status_code == 200, done.text


def settle_again(order_id: UUID) -> None:
    with Session(database_engine()) as db, db.begin():
        order = locked_order(db, order_id)
        assert order is not None
        sync_rewards(db, order)


def return_unit(
    buyer: TestClient,
    admin: TestClient,
    order_id: UUID,
    unit: int,
    issue: str = "unused",
) -> int:
    path = f"/api/orders/{order_id}"
    detail = buyer.get(path).json()
    asked = buyer.post(
        f"{path}/returns",
        headers=cash_headers(f"return-{unit}"),
        json={
            "unit_ids": [detail["units"][unit]["id"]],
            "reason": "Unused",
            "revision": detail["revision"],
        },
    )
    assert asked.status_code == 201, asked.text
    claim = asked.json()["claim_ids"][0]
    for action in ("approve", "receive", "settle"):
        result = admin.post(
            f"/api/admin/orders/{order_id}/returns/{claim}",
            headers=cash_headers(f"{action}-{unit}"),
            json={
                "action": action,
                "condition": "saleable",
                "verified_issue": issue,
                "reason": "Unused",
            },
        )
        assert result.status_code == 200, result.text
    return int(result.json()["refund_minor"])


def test_only_an_administrator_publishes_complete_versioned_terms(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    buyer, sku, stores = checkout_data
    assert buyer.get("/api/me/rewards").status_code == 401
    sign_in(buyer)
    assert buyer.get("/api/me/rewards").json() == {
        "balance": 0,
        "terms": None,
        "next_expiry": None,
        "entries": [],
    }
    with (
        TestClient(app, base_url=origin, client=(f"admin-{sku}", 5000)) as admin,
        TestClient(app, base_url=origin, client=(f"staff-{sku}", 5000)) as staff,
    ):
        staff_login(admin, None)
        staff_login(staff, stores[0])
        revision = publish(admin, {})
        mark = audit_mark()
        full = {"revision": revision, **terms}
        for other in (buyer, staff):
            assert other.get(rules).status_code == 403
            assert other.post(rules, headers=headers, json=full).status_code == 403
        assert admin.post(rules, json=full).status_code == 403
        for wrong in (
            {"revision": revision, "earn_vnd": 1_000},
            {**full, "max_percent": 51},
            {**full, "earn_vnd": 10},
            {**full, "redeem_vnd": 101},
            {**full, "min_points": 0},
            {**full, "redeem_vnd": 0.5},
        ):
            assert admin.post(rules, headers=headers, json=wrong).status_code == 422
        assert audit_actions(mark) == set()
        RuleTerms(revision=0, **{**terms, "redeem_vnd": 100, "max_percent": 50})
        # Two administrators save at once: one version wins.
        assert together(
            (admin, rules, "first", dict(full)), (admin, rules, "second", dict(full))
        ) == [201, 409]
        assert audit_actions(mark) == {"reward.rule"}
        assert buyer.get("/api/me/rewards").json()["terms"] == {
            **terms,
            "revision": revision + 1,
        }
        publish(admin, {})
        assert buyer.get("/api/me/rewards").json()["terms"] is None
    with Session(database_engine()) as db:
        rule = db.get(RewardRule, revision + 1)
        assert rule is not None
        rule.earn_vnd = 1
        with pytest.raises(DBAPIError, match="immutable"):
            db.flush()


def test_redemption_limits_are_checked_by_the_server(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    store = {"pickup_store_id": stores[0], "pickup_slot_id": pickup_slot(stores[0])}
    grant(sku, 60_000)

    def refusal(spend: int, **data: object) -> tuple[object, object, object]:
        status, detail = quote(buyer, sku, reward_points=spend, **store, **data)
        assert status == 409, detail
        return detail["code"], detail.get("minimum"), detail.get("maximum")

    set_price(sku, 1_000_000)
    assert refusal(499) == ("reward_below_minimum", 500, None)
    # 10 percent of 1,000,000 VND is 100,000 VND, which is 10,000 points.
    assert refusal(10_001) == ("reward_above_maximum", None, 10_000)
    assert refusal(60_001) == ("reward_balance_changed", None, None)
    assert (
        refusal(500, discount_codes=[add_code(sku, value=500)])[0]
        == "reward_with_discount_code"
    )
    status, offer = quote(buyer, sku, **store, reward_points=10_000)
    assert status == 201
    assert (offer["reward_minor"], offer["total_minor"], offer["discount_minor"]) == (
        100_000,
        900_000,
        0,
    )
    # Points earn nothing on the part that points paid.
    assert offer["reward_earn_points"] == 900
    # 500,000 VND at most, however large the order.
    set_price(sku, 24_900_999)
    assert refusal(50_001) == ("reward_above_maximum", None, 50_000)
    status, offer = quote(buyer, sku, **store, reward_points=50_000)
    assert (status, offer["total_minor"], offer["reward_earn_points"]) == (
        201,
        24_400_999,
        24_400,
    )
    # A code alone still earns, on the reduced price.
    status, offer = quote(
        buyer, sku, **store, discount_codes=[add_code(sku, kind="fixed", value=999)]
    )
    assert (status, offer["reward_earn_points"]) == (201, 24_900)
    # Freight is not merchandise.
    delivery_zone(sku, stores[0])
    status, offer = quote(
        buyer, sku, delivery_locality=sku, delivery_address="Test address"
    )
    assert (status, offer["fee_minor"], offer["reward_earn_points"]) == (
        201,
        100_000,
        24_900,
    )
    publish(admin, {})
    assert refusal(500)[0] == "rewards_disabled"
    with TestClient(app, base_url=origin, client=(f"guest-{sku}", 5000)) as guest:
        status, detail = quote(guest, sku, **store, reward_points=500)
        assert (status, detail["code"]) == (409, "reward_balance_changed")


def test_dollar_orders_use_the_quoted_rate() -> None:
    rate = ExchangeRate(vnd_per_usd=Decimal("26123.5"))
    assert earned_points(1_000, 3_828, rate) == 1_000
    assert earned_points(1_000, 3_827, rate) == 999
    assert earned_points(1_000, 999, None) == 0
    rule = RewardRule(version=1, **terms)
    assert reward_value(rule, 500, 50_009) == 5_000
    with pytest.raises(HTTPException):
        reward_value(rule, 500, 49_999)


def test_card_order_earns_once_when_collected_under_its_own_terms(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    order_id = card_order(buyer, sku, stores[0])
    publish(admin, {**terms, "earn_vnd": 100, "expires_days": 1})
    capture(order_id)
    capture(order_id)
    settle_again(order_id)
    assert ledger(order_id) == [] and points(buyer) == 0
    path = f"/api/admin/orders/{order_id}/collect"
    assert together((admin, path, "a", {}), (admin, path, "b", {})) == [200, 200]
    assert ledger(order_id) == [("earn", 6_500)]
    wallet = buyer.get("/api/me/rewards").json()
    assert wallet["balance"] == wallet["next_expiry"]["points"] == 6_500
    with Session(database_engine()) as db:
        earn = db.get(RewardEntry, f"earn:{order_id}")
        assert earn is not None and earn.expires_at is not None
        assert abs(earn.expires_at - earn.created_at - timedelta(days=365)) < timedelta(
            seconds=5
        )
        earn.points = 9_999_999
        with pytest.raises(DBAPIError, match="immutable"):
            db.flush()


def test_cash_order_earns_only_when_the_money_is_received(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    order_id, amount = pickup_order(buyer, sku, stores[0])
    # The order is accepted at once, but nobody has paid yet.
    settle_again(order_id)
    assert ledger(order_id) == [] and points(buyer) == 0
    path = f"/api/admin/orders/{order_id}/cash/pickup"
    receipt: dict[str, object] = {"action": "collect", "amount_minor": amount}
    assert together((admin, path, "a", receipt), (admin, path, "b", receipt)) == [
        200,
        409,
    ]
    assert ledger(order_id) == [("earn", 6_500)] and points(buyer) == 6_500


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_cash_delivery_earns_on_goods_when_paid_at_the_door(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    set_price(sku, 800_000)
    delivery_zone(sku, stores[0])
    order_id, path, amount = delivery_order(buyer, sku, admin)
    assert amount == 900_000 and points(buyer) == 0
    paid = admin.post(
        f"{path}/cash",
        headers=cash_headers("paid"),
        json={"action": "collect", "amount_minor": amount},
    )
    assert paid.status_code == 200, paid.text
    assert ledger(order_id) == [("earn", 800)]


@pytest.mark.parametrize("ending", ["refused", "expired", "cancelled"])
def test_unpaid_cash_order_gives_the_points_back_once(
    shop: tuple[TestClient, TestClient, str, list[int]], ending: str
) -> None:
    buyer, admin, sku, stores = shop
    grant(sku, 2_000)
    body = pay_request(
        buyer,
        sku,
        1,
        pickup_store_id=stores[0],
        pickup_slot_id=pickup_slot(stores[0]),
        payment_method="cash_pickup",
        reward_points=1_500,
    )
    placed = buyer.post(
        "/api/orders",
        headers=cash_headers("spend"),
        json={**body, "payment_method": "cash_pickup"},
    )
    assert placed.status_code == 201, placed.text
    assert placed.json()["cash"]["amount_minor"] == 6_500_125 - 15_000
    order_id = UUID(placed.json()["order_id"])
    detail = buyer.get(f"/api/orders/{order_id}").json()
    assert (detail["reward_points"], detail["reward_minor"]) == (1_500, 15_000)
    assert points(buyer) == 500
    if ending == "refused":
        done = admin.post(
            f"/api/admin/orders/{order_id}/cash/pickup",
            headers=cash_headers("refuse"),
            json={"action": "refuse", "reason": "Changed mind"},
        )
        assert done.status_code == 200, done.text
    elif ending == "expired":
        make_overdue(order_id)
        expire_due(database_engine(), limit=None)
    else:
        done = buyer.post(
            f"/api/orders/{order_id}/cancel",
            headers=cash_headers("cancel"),
            json={"revision": detail["revision"]},
        )
        assert done.status_code == 200, done.text
    with Session(database_engine()) as db, db.begin():
        order = locked_order(db, order_id)
        assert order is not None and order.state == "closed"
        sync_rewards(db, order)
    assert points(buyer) == 2_000
    assert ledger(order_id) == [("redeem", -1_500), ("restore", 1_500)]


def test_failed_card_payment_gives_the_points_back(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, _, sku, stores = shop
    grant(sku, 600)
    order_id = card_order(buyer, sku, stores[0], reward_points=600)
    assert points(buyer) == 0
    for _ in range(2):
        with Session(database_engine()) as db, db.begin():
            close_without_capture(db, order_id)
    assert points(buyer) == 600


def test_returns_refund_money_paid_and_settle_points_by_unit(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    set_price(sku, 1_000_000)
    grant(sku, 5_000, days=30)
    grant(sku, 9_000, days=60)
    order_id = card_order(buyer, sku, stores[0], 2, reward_points=10_000)
    # The points that lapse first are spent first.
    assert ledger(order_id) == [("redeem", -5_000), ("redeem", -5_000)]
    assert points(buyer) == 4_000
    capture(order_id)
    collect(admin, order_id)
    assert points(buyer) == 4_000 + 1_900
    # Half of 1,900,000 VND paid: never the 1,000,000 VND list price.
    assert return_unit(buyer, admin, order_id, 0) == 950_000
    assert points(buyer) == 4_000 + 5_000 + 950
    assert return_unit(buyer, admin, order_id, 1) == 950_000
    assert points(buyer) == 14_000
    before = ledger(order_id)
    settle_again(order_id)
    assert ledger(order_id) == before
    assert sum(change for _, change in before) == 0


def test_a_refused_return_keeps_the_points(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    grant(sku, 1_000)
    order_id = card_order(buyer, sku, stores[0], 2, reward_points=1_000)
    capture(order_id)
    collect(admin, order_id)
    before = ledger(order_id)
    assert before == [("earn", 12_990), ("redeem", -1_000)]
    assert return_unit(buyer, admin, order_id, 0, "ineligible") == 0
    assert ledger(order_id) == before
    # A later accepted return settles only its own unit.
    assert return_unit(buyer, admin, order_id, 1) == 6_495_125
    assert ledger(order_id) == [
        ("earn", 12_990),
        ("redeem", -1_000),
        ("restore", 500),
        ("reverse", -6_495),
    ]


def test_points_spent_before_a_return_become_a_debt_not_a_smaller_refund(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, admin, sku, stores = shop
    first = card_order(buyer, sku, stores[0])
    capture(first)
    collect(admin, first)
    second = card_order(buyer, sku, stores[0], reward_points=6_500)
    capture(second)
    assert points(buyer) == 0
    assert return_unit(buyer, admin, first, 0) == 6_500_125
    assert points(buyer) == -6_500
    # New points pay the debt before anything can be spent.
    grant(sku, 7_000)
    status, detail = quote(
        buyer,
        sku,
        pickup_store_id=stores[0],
        pickup_slot_id=pickup_slot(stores[0]),
        reward_points=501,
    )
    assert (status, detail["code"]) == (409, "reward_balance_changed")


def test_two_checkouts_cannot_spend_the_same_points(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, _, sku, stores = shop
    user_id = buyer_id(sku)
    grant(sku, 800)
    other = past_order(user_id)
    body = pay_request(
        buyer,
        sku,
        1,
        pickup_store_id=stores[0],
        pickup_slot_id=pickup_slot(stores[0]),
        reward_points=600,
    )
    both = Barrier(2)

    def reserve() -> int:
        try:
            with Session(database_engine()) as db, db.begin():
                order = locked_order(db, other)
                assert order is not None
                both.wait(timeout=10)
                reserve_rewards(db, user_id, order, 600)
            return 201
        except HTTPException as error:
            return error.status_code

    def place() -> int:
        both.wait(timeout=10)
        placed = buyer.post("/api/orders", headers=cash_headers("race"), json=body)
        return int(placed.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(reserve), pool.submit(place)]
        assert sorted(result.result(timeout=30) for result in results) == [201, 409]
    assert points(buyer) == 200


def test_parallel_reservations_never_overdraw(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, _, sku, _ = shop
    user_id = buyer_id(sku)
    grant(sku, 700)
    grant(sku, 700)
    orders = [past_order(user_id) for _ in range(6)]
    start = Barrier(len(orders))

    def reserve(order_id: UUID) -> int:
        try:
            with Session(database_engine()) as db, db.begin():
                order = db.get(Order, order_id)
                assert order is not None
                start.wait(timeout=10)
                reserve_rewards(db, user_id, order, 600)
            return 1
        except HTTPException:
            return 0

    with ThreadPoolExecutor(max_workers=len(orders)) as pool:
        assert sum(pool.map(reserve, orders)) == 2
    assert points(buyer) == 200


def test_lapsed_points_are_not_spendable_and_stay_lapsed_when_restored(
    shop: tuple[TestClient, TestClient, str, list[int]],
) -> None:
    buyer, _, sku, stores = shop
    user_id = buyer_id(sku)
    grant(sku, 900, days=-1)
    with Session(database_engine()) as db:
        assert balance(db, user_id, database_time(db)) == 0
    status, detail = quote(buyer, sku, pickup_store_id=stores[0], reward_points=600)
    assert (status, detail["code"]) == (409, "reward_balance_changed")
    wallet = buyer.get("/api/me/rewards").json()
    assert wallet["balance"] == 0 and wallet["next_expiry"] is None
    assert sorted(row["kind"] for row in wallet["entries"]) == ["earn", "expire"]
    # Spent while valid, given back after the expiry date.
    grant(sku, 600)
    order_id = card_order(buyer, sku, stores[0], reward_points=600)
    with Session(database_engine()) as db, db.begin():
        db.connection().exec_driver_sql(
            "ALTER TABLE reward_entries DISABLE TRIGGER reject_reward_rewrite"
        )
        for earn in db.scalars(
            select(RewardEntry).where(
                RewardEntry.user_id == user_id, RewardEntry.kind == "earn"
            )
        ):
            earn.expires_at = database_time(db)
        db.flush()
        db.connection().exec_driver_sql(
            "ALTER TABLE reward_entries ENABLE TRIGGER reject_reward_rewrite"
        )
    with Session(database_engine()) as db, db.begin():
        close_without_capture(db, order_id)
    assert ledger(order_id) == [("redeem", -600), ("restore", 600)]
    assert points(buyer) == 0
