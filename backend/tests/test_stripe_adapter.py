import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import pytest
import stripe
from fastapi import HTTPException

from tori.payments import CreationRejected, ProviderEvent, payment_adapter
from tori.stripe_adapter import StripeAdapter


@pytest.fixture
def adapter() -> StripeAdapter:
    return StripeAdapter("sk_test_fixture", "whsec_fixture")


def test_signed_event_only_accepts_recent_test_snapshots(
    adapter: StripeAdapter,
) -> None:
    now = datetime.now(UTC)
    event: dict[str, Any] = {
        "object": "event",
        "id": "evt_fixture",
        "type": "checkout.session.completed",
        "livemode": False,
        "data": {"object": {"id": "cs_test_fixture", "livemode": False}},
    }

    def signed(at: datetime) -> tuple[bytes, str]:
        payload = json.dumps(event)
        header = stripe.WebhookSignature.generate_signature_header(
            payload, "whsec_fixture", int(at.timestamp())
        )
        return payload.encode(), header

    body, header = signed(now)
    assert adapter.verify(body, header, now) == ProviderEvent(
        id="evt_fixture", kind="checkout.session.completed", object_id="cs_test_fixture"
    )
    with pytest.raises(ValueError):
        adapter.verify(body + b" ", header, now)
    for difference in (-301, 301):
        with pytest.raises(ValueError):
            adapter.verify(*signed(now + timedelta(seconds=difference)), now)
    event["data"]["object"]["livemode"] = True
    with pytest.raises(ValueError):
        adapter.verify(*signed(now), now)
    event["data"]["object"]["livemode"] = False
    event["livemode"] = True
    with pytest.raises(ValueError):
        adapter.verify(*signed(now), now)


@pytest.mark.parametrize(
    "key", ["", "sk_live_fixture", "rk_live_fixture", "pk_test_fixture"]
)
def test_rejects_non_test_secret_key(key: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STRIPE_SECRET_KEY", key)
    with pytest.raises(HTTPException) as failure:
        payment_adapter()
    assert failure.value.status_code == 503
    detail: object = failure.value.detail
    assert detail == {"code": "payment_adapter_unavailable"}


def test_stripe_session_state_and_frozen_vnd_request(
    adapter: StripeAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    refs = {name: str(uuid4()) for name in ("order_id", "checkout_id", "attempt_id")}
    request = {
        "mode": "payment",
        "ui_mode": "elements",
        "currency": "vnd",
        "allowed_payment_method_types": ["card"],
        "metadata": refs,
        "line_items": [{"quantity": 1, "price_data": {"unit_amount": 100_000}}],
    }
    session: dict[str, Any] = {
        "id": "cs_test_fixture",
        "object": "checkout.session",
        "livemode": False,
        "mode": "payment",
        "ui_mode": "elements",
        "metadata": refs,
        "client_reference_id": refs["order_id"],
        "client_secret": "fixture_secret",
        "currency": "vnd",
        "amount_total": 100_000,
        "status": "open",
        "payment_status": "unpaid",
        "payment_intent": None,
    }
    intent: dict[str, Any] = {
        "id": "pi_fixture",
        "object": "payment_intent",
        "livemode": False,
        "amount": 100_000,
        "amount_received": 0,
        "currency": "vnd",
        "status": "requires_payment_method",
    }

    def create(
        params: dict[str, Any], *, options: dict[str, str]
    ) -> stripe.checkout.Session:
        assert options == {"idempotency_key": "frozen-key"}
        assert params == {
            **request,
            "expand": ["payment_intent"],
            "adaptive_pricing": {"enabled": False},
        }
        return stripe.checkout.Session.construct_from(session, "sk_test_fixture")

    def retrieve(session_id: str, params: dict[str, Any]) -> stripe.checkout.Session:
        assert session_id == session["id"] and params == {"expand": ["payment_intent"]}
        return stripe.checkout.Session.construct_from(session, "sk_test_fixture")

    monkeypatch.setattr(adapter.client.v1.checkout.sessions, "create", create)
    monkeypatch.setattr(adapter.client.v1.checkout.sessions, "retrieve", retrieve)
    opened = adapter.create(request, "frozen-key")
    assert opened.amount_minor == 100_000 and opened.currency == "VND"
    assert opened.status == "open" and opened.client_secret == "fixture_secret"
    session["payment_intent"] = intent
    for status in ("requires_payment_method", "requires_action"):
        intent["status"] = status
        assert adapter.retrieve(opened.session_id).status == "open"
    session["status"] = "expired"
    expired = adapter.retrieve(opened.session_id)
    assert expired.status == "expired" and not expired.client_secret
    assert not expired.definitive_no_capture
    intent["status"] = "canceled"
    assert adapter.retrieve(opened.session_id).definitive_no_capture

    session.update(status="complete", payment_status="paid")
    intent.update(status="succeeded", amount_received=100_000)
    late_open_event = ProviderEvent(
        id="evt_late", kind="checkout.session.expired", object_id=opened.session_id
    )
    assert adapter.observe_event(late_open_event).status == "paid"
    intent["livemode"] = True
    with pytest.raises(ValueError):
        adapter.observe_event(late_open_event)
    intent["livemode"] = False
    session["livemode"] = True
    with pytest.raises(ValueError):
        adapter.retrieve(opened.session_id)


def test_below_minimum_is_a_definitive_rejection(
    adapter: StripeAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        invalid_request = cast(
            Callable[..., stripe.InvalidRequestError], stripe.InvalidRequestError
        )
        raise invalid_request(
            "Fixture: no eligible method",
            "allowed_payment_method_types",
            http_status=400,
        )

    monkeypatch.setattr(adapter.client.v1.checkout.sessions, "create", reject)
    with pytest.raises(CreationRejected):
        adapter.create({"currency": "vnd"}, "frozen-key")


def test_partial_refund_replays_the_same_idempotency_key(
    adapter: StripeAdapter, monkeypatch: pytest.MonkeyPatch
) -> None:
    refunds = adapter.client.v1.refunds
    sent: list[str] = []

    def create(params: dict[str, Any], *, options: dict[str, str]) -> stripe.Refund:
        assert params == {
            "payment_intent": "pi_fixture",
            "amount": 17_500,
            "metadata": {"tori_refund_key": "refund-1"},
        }
        sent.append(options["idempotency_key"])
        return stripe.Refund.construct_from(
            {
                "id": "re_fixture",
                "object": "refund",
                "payment_intent": "pi_fixture",
                "amount": 17_500,
                "status": "succeeded",
                "metadata": params["metadata"],
            },
            "sk_test_fixture",
        )

    monkeypatch.setattr(refunds, "create", create)
    first = adapter.submit("pi_fixture", 17_500, "refund-1")
    repeated = adapter.submit("pi_fixture", 17_500, "refund-1")
    assert first == repeated and first.key == "refund-1"
    assert first.status == "succeeded" and first.amount_minor == 17_500
    assert sent == ["refund-1", "refund-1"]
