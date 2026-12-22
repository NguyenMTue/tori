from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest
import test_checkout
import test_rewards
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_cash import cash_headers, history, on_hand, sign_in, together
from test_checkout import origin
from test_rewards import (
    ask_return,
    capture,
    card_order,
    collect,
    days_pass,
    decide_return,
    ledger,
    points,
    refunds,
    waiting,
)

from tori.db import database_engine
from tori.main import app
from tori.models import ReturnClaim

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data
shop = test_rewards.shop
Shop = tuple[TestClient, TestClient, str, list[int]]


def bought(shop: Shop, quantity: int = 1) -> UUID:
    buyer, admin, sku, stores = shop
    order_id = card_order(buyer, sku, stores[0], quantity)
    capture(order_id)
    collect(admin, order_id)
    return order_id


def withdraw_path(order_id: UUID, claim: str) -> str:
    return f"/api/orders/{order_id}/returns/{claim}/withdraw"


def claim_status(claim: str) -> str:
    with Session(database_engine()) as db:
        return db.get_one(ReturnClaim, UUID(claim)).status


@pytest.mark.parametrize("last", ["requested", "approved"])
def test_withdrawing_leaves_no_trace_on_points_stock_or_refund(
    shop: Shop, last: str
) -> None:
    buyer, admin, sku, _ = shop
    order_id = bought(shop, 2)
    path = f"/api/orders/{order_id}"
    before = buyer.get(path).json()["aftercare"]
    wallet = buyer.get("/api/me/rewards").json()
    stock, entries = on_hand(sku), ledger(order_id)
    claim = ask_return(buyer, order_id, 0)
    if last == "approved":
        decide_return(admin, order_id, claim, "approve")
    assert waiting(buyer) == [(13_000, None)]
    done = buyer.post(withdraw_path(order_id, claim), headers=cash_headers("back"))
    assert done.status_code == 200 and done.json() == {"status": "withdrawn"}
    after = buyer.get(path).json()["aftercare"]
    # The same units with the same deadline, and the same wallet.
    assert after["return_units"] == before["return_units"]
    assert [row["status"] for row in after["return_claims"]] == ["withdrawn"]
    assert buyer.get("/api/me/rewards").json() == wallet
    assert (on_hand(sku), ledger(order_id)) == (stock, entries)
    assert refunds(order_id) == []
    assert len(history(order_id, f"return:withdraw:{claim}")) == 1
    # A repeat of the same request answers the same and changes nothing.
    again = buyer.post(withdraw_path(order_id, claim), headers=cash_headers("back"))
    assert again.json() == done.json()
    other = buyer.post(withdraw_path(order_id, claim), headers=cash_headers("new"))
    assert other.json()["detail"]["code"] == "return_transition_unavailable"
    assert len(history(order_id, "return:withdraw")) == 1
    # Staff cannot go on with it, and the unit can be returned for its whole price.
    refused = admin.post(
        f"/api/admin/orders/{order_id}/returns/{claim}",
        headers=cash_headers("late"),
        json={"action": "approve", "reason": "Late"},
    )
    assert refused.status_code == 409
    second = buyer.post(
        f"{path}/returns",
        headers=cash_headers("second"),
        json={
            "unit_ids": [after["return_units"][0]["unit_id"]],
            "reason": "Again",
            "issue": "change_of_mind",
        },
    )
    assert second.status_code == 201, second.text
    claim = second.json()["claim_ids"][0]
    amount = decide_return(admin, order_id, claim, "approve", "receive", "settle")
    assert refunds(order_id) == [amount] == [6_500_125]


def test_a_withdrawn_claim_moves_neither_the_deadline_nor_the_life_of_points(
    shop: Shop,
) -> None:
    buyer, _, _, _ = shop
    order_id = bought(shop)
    claim = ask_return(buyer, order_id, 0)
    days_pass(order_id)
    assert points(buyer) == 0
    done = buyer.post(withdraw_path(order_id, claim), headers=cash_headers("back"))
    assert done.status_code == 200
    wallet = buyer.get("/api/me/rewards").json()
    assert wallet["balance"] == 6_500 and wallet["waiting"] == []
    # Unlike a refusal, which restarts the lifetime at the decision.
    expiry = datetime.fromisoformat(wallet["next_expiry"]["expires_at"])
    now = datetime.now(expiry.tzinfo)
    assert expiry < now + timedelta(days=364)
    unit = buyer.get(f"/api/orders/{order_id}").json()["aftercare"]["return_units"][0]
    assert not unit["change_of_mind"]
    late = buyer.post(
        f"/api/orders/{order_id}/returns",
        headers=cash_headers("late"),
        json={
            "unit_ids": [unit["unit_id"]],
            "reason": "Late",
            "issue": "change_of_mind",
        },
    )
    assert late.json()["detail"]["code"] == "return_window_unavailable"


def test_only_the_owner_withdraws_and_only_before_the_goods_arrive(shop: Shop) -> None:
    buyer, admin, _, _ = shop
    order_id = bought(shop)
    claim = ask_return(buyer, order_id, 0)
    path = withdraw_path(order_id, claim)
    assert buyer.post(path, headers={"Idempotency-Key": "x"}).status_code == 403
    with TestClient(app, base_url=origin, client=(uuid4().hex, 5000)) as stranger:
        assert stranger.post(path, headers=cash_headers("x")).status_code == 401
        sign_in(stranger)
        assert stranger.post(path, headers=cash_headers("x")).status_code == 404
    assert admin.post(path, headers=cash_headers("x")).status_code == 401
    missing = buyer.post(
        withdraw_path(order_id, str(uuid4())), headers=cash_headers("x")
    )
    assert missing.status_code == 404
    decide_return(admin, order_id, claim, "approve", "receive")
    late = buyer.post(path, headers=cash_headers("late"))
    assert late.json()["detail"]["code"] == "return_transition_unavailable"
    assert claim_status(claim) == "received"


def test_withdrawal_racing_receipt_has_one_outcome(shop: Shop) -> None:
    buyer, admin, _, _ = shop
    order_id = bought(shop)
    claim = ask_return(buyer, order_id, 0)
    decide_return(admin, order_id, claim, "approve")
    receive: dict[str, object] = {
        "action": "receive",
        "condition": "saleable",
        "verified_issue": "unused",
        "reason": "Unused",
    }
    assert together(
        (buyer, withdraw_path(order_id, claim), "withdraw", {}),
        (admin, f"/api/admin/orders/{order_id}/returns/{claim}", "receive", receive),
    ) == [200, 409]
    assert claim_status(claim) in ("withdrawn", "received")
    assert (
        len(history(order_id, "return:withdraw"))
        + len(history(order_id, "return:receive"))
        == 1
    )
