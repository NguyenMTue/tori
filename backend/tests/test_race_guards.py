"""Two people change one row at once: the second one sees what the first one did.

The test itself is the first one. It holds the row, waits until the other request
stands in the queue, and only then changes it.
"""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

import test_checkout
import test_rewards
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from test_abuse_limits import code, open_days, visitor
from test_account_deletion import wait_until_blocking
from test_after_sale import quoted_credit
from test_cash import sign_in
from test_checkout import add_code, headers, pickup_slot, staff_login
from test_launch import add as launch_item
from test_returns import Shop, bought
from test_rewards import capture, card_order

from tori.db import database_engine
from tori.models import (
    Appointment,
    DiscountCode,
    DiscountPolicy,
    Inventory,
    LaunchItem,
    LaunchVote,
    PickupSlot,
    Review,
    TradeIn,
    Transfer,
    User,
    Variant,
    WorkshopDay,
)

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
shop = test_rewards.shop
Data = tuple[TestClient, str, list[int]]


def behind(
    request: Callable[[], Response], model: Any, key: Any, change: Callable[[Any], None]
) -> tuple[int, str]:
    """The answer to a request that arrives while someone else changes this row."""
    with ThreadPoolExecutor(1) as pool:
        with Session(database_engine()) as db, db.begin():
            row = db.get_one(model, key, with_for_update=True)
            answer = pool.submit(request)
            wait_until_blocking(db)
            change(row)
        response = answer.result(timeout=20)
    return response.status_code, "" if response.is_success else code(response)


def test_a_stock_count_never_overwrites_one_that_came_first(
    checkout_data: Data,
) -> None:
    _, sku, (store, _) = checkout_data
    with Session(database_engine()) as db:
        lot = db.scalars(
            select(Inventory)
            .join(Variant)
            .where(Variant.sku == sku, Inventory.store_id == store)
        ).one()
        key = lot.store_id, lot.variant_id, lot.lot
        edit = {
            "sku": sku,
            "lot": lot.lot,
            "action": "adjust",
            "delta": 5,
            "revision": lot.revision,
            "reason": "Recounted",
        }

    def sell(row: Inventory) -> None:
        row.on_hand -= 1
        row.revision += 1

    with visitor(uuid4().hex) as clerk:
        staff_login(clerk, store)
        path = f"/api/admin/stock/{store}"
        late = behind(lambda: clerk.post(path, json=edit), Inventory, key, sell)
    assert late == (409, "stock_changed")
    with Session(database_engine()) as db:
        assert db.get_one(Inventory, key).on_hand == 0


def test_a_quote_never_overwrites_one_that_came_first(shop: Shop) -> None:
    _, admin, sku, stores = shop
    credit = quoted_credit(sku, stores[0], 1_000_000)

    def quote(row: TradeIn) -> None:
        row.credit_vnd = 3_000_000
        row.revision += 1

    late = behind(
        lambda: admin.post(
            f"/api/admin/trade-ins/{credit}/quote",
            headers=headers,
            json={"revision": 1, "credit_vnd": 2_000_000},
        ),
        TradeIn,
        credit,
        quote,
    )
    assert late == (409, "trade_in_changed")
    with Session(database_engine()) as db:
        assert db.get_one(TradeIn, credit).credit_vnd == 3_000_000


def test_workshop_hours_and_codes_keep_the_change_that_came_first(
    checkout_data: Data,
) -> None:
    _, sku, (store, _) = checkout_data
    (day,) = open_days(store, 1)
    promo = add_code(sku)
    with Session(database_engine()) as db:
        hours = db.get_one(WorkshopDay, (store, day)).revision
        saved = db.get_one(DiscountCode, promo).revision

    def shorten(row: WorkshopDay) -> None:
        row.intervals = [[480, 600]]
        row.revision += 1

    with visitor(uuid4().hex) as admin:
        staff_login(admin, None)
        body: dict[str, Any] = {"revision": hours, "intervals": [[480, 720]]}
        path = f"/api/admin/workshop/days/{store}/{day}"
        late = behind(
            lambda: admin.put(path, json=body), WorkshopDay, (store, day), shorten
        )
        assert late == (409, "workshop_day_changed")

        [row] = [
            row
            for row in admin.get("/api/admin/discount-codes").json()
            if row["code"] == promo
        ]
        change = {key: value for key, value in row.items() if key != "code"}
        change["revision"] = saved

        def stop(_: DiscountPolicy) -> None:
            with Session(database_engine()) as db, db.begin():
                code_row = db.get_one(DiscountCode, promo)
                code_row.active, code_row.revision = False, saved + 1

        late = behind(
            lambda: admin.put(f"/api/admin/discount-codes/{promo}", json=change),
            DiscountPolicy,
            1,
            stop,
        )
        assert late == (409, "discount_code_changed")
    with Session(database_engine()) as db:
        assert db.get_one(WorkshopDay, (store, day)).intervals == [[480, 600]]
        assert db.get_one(DiscountCode, promo).active is False


def test_a_pickup_waits_for_the_slot_that_is_being_closed(shop: Shop) -> None:
    buyer, _, sku, stores = shop
    order_id = card_order(buyer, sku, stores[0])
    capture(order_id)
    with Session(database_engine()) as db, db.begin():
        db.delete(db.get_one(Appointment, order_id))
        # The bike came from the other store, so the hour is chosen after the payment.
        db.add(
            Transfer(
                order_id=order_id,
                source_store_id=stores[1],
                destination_store_id=stores[0],
                status="arrived",
            )
        )
    slot = pickup_slot(stores[0])
    path = f"/api/orders/{order_id}"
    body = {"slot_id": slot, "revision": buyer.get(path).json()["revision"]}

    def close(row: PickupSlot) -> None:
        row.closed = True

    late = behind(
        lambda: buyer.post(f"{path}/appointments", headers=headers, json=body),
        PickupSlot,
        slot,
        close,
    )
    assert late == (409, "slot_unavailable")


def test_a_review_cannot_be_rewritten_while_it_is_taken_down(shop: Shop) -> None:
    buyer, _, sku, _ = shop
    bought(shop)
    line = buyer.get(f"/api/me/products/{sku}/review-lines").json()[0]["line_id"]
    made = buyer.post(
        f"/api/products/{sku}/reviews",
        headers=headers,
        json={"line_id": line, "rating": 4, "body": "Fits well"},
    )
    assert made.status_code == 201, made.text
    review = made.json()["id"]

    def hide(row: Review) -> None:
        row.hidden = True

    late = behind(
        lambda: buyer.patch(
            f"/api/me/reviews/{review}",
            headers=headers,
            json={"rating": 1, "body": "Words nobody checked"},
        ),
        Review,
        review,
        hide,
    )
    assert late == (409, "review_hidden")
    with Session(database_engine()) as db:
        assert db.get_one(Review, review).body == "Fits well"


def test_a_vote_waits_for_the_end_of_the_round(shop: Shop) -> None:
    _, admin, _, _ = shop
    item = UUID(launch_item(admin))
    with visitor(uuid4().hex) as voter:
        sign_in(voter)

        def end(row: LaunchItem) -> None:
            row.outcome = "declined"
            row.reason_vi, row.reason_en = "Hết hàng", "Sold out"

        path = f"/api/launch/items/{item}/vote"
        assert behind(lambda: voter.put(path), LaunchItem, item, end) == (
            409,
            "voting_closed",
        )
    with Session(database_engine()) as db:
        votes = select(LaunchVote.user_id).where(LaunchVote.item_id == item)
        assert db.scalars(votes).all() == []


def test_two_administrators_cannot_remove_each_other(checkout_data: Data) -> None:
    """Else the shop can be left without one, or both requests end in a deadlock."""
    with visitor(uuid4().hex) as one, visitor(uuid4().hex) as two:
        ids = [staff_login(client, None) for client in (one, two)]
        body = {
            "role": "customer",
            "store_id": None,
            "previous_role": "admin",
            "previous_store_id": None,
            "reason": "Left the shop",
        }

        def remove(client: TestClient, user_id: UUID) -> Response:
            return client.put(f"/api/admin/users/{user_id}/role", json=body)

        with ThreadPoolExecutor(2) as pool:
            with Session(database_engine()) as db, db.begin():
                db.execute(select(func.pg_advisory_xact_lock(15021, 20)))
                answers = [
                    pool.submit(remove, one, ids[1]),
                    pool.submit(remove, two, ids[0]),
                ]
                wait_until_blocking(db, 2)
            codes = sorted(answer.result(timeout=20).status_code for answer in answers)
    # The one who was removed first has no session left.
    assert codes == [200, 401]
    with Session(database_engine()) as db:
        roles = {db.get_one(User, user_id).role for user_id in ids}
    assert roles == {"admin", "customer"}
