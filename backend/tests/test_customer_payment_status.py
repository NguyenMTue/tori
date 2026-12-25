from types import SimpleNamespace
from typing import cast
from uuid import uuid4

import pytest

from tori.fulfilment import customer_payment_status
from tori.models import Payment, Refund


def payment(
    *, state: str, method: str = "card", review_reason: str | None = None
) -> Payment:
    return Payment(
        order_id=uuid4(),
        currency="VND",
        expected_minor=100,
        state=state,
        method=method,
        review_reason=review_reason,
    )


@pytest.mark.parametrize(
    ("order_state", "payment_row", "expected"),
    [
        ("pending", payment(state="pending"), "unpaid"),
        ("checking", payment(state="pending"), "checking"),
        ("kept", payment(state="captured"), "paid"),
        ("kept", payment(state="no_charge", method="no_charge"), "no_charge"),
        ("kept", payment(state="cash_due", method="cash_pickup"), "unpaid"),
        (
            "kept",
            payment(state="cash_received", method="cash_pickup"),
            "paid",
        ),
    ],
)
def test_customer_payment_statuses(
    order_state: str, payment_row: Payment, expected: str
) -> None:
    assert customer_payment_status(order_state, payment_row, []) == expected


def test_customer_payment_status_checks_when_payment_is_missing() -> None:
    assert customer_payment_status("pending", None, []) == "checking"


def test_customer_payment_status_checks_payment_marked_for_review() -> None:
    assert (
        customer_payment_status(
            "kept", payment(state="pending", review_reason="manual_review"), []
        )
        == "checking"
    )


def test_customer_payment_status_keeps_paid_until_refund_is_confirmed() -> None:
    refund = SimpleNamespace(
        status="checking", amount_minor=100, operation="refund:original"
    )
    assert (
        customer_payment_status(
            "kept", payment(state="captured"), cast(list[Refund], [refund])
        )
        == "paid"
    )


def test_customer_payment_status_reports_confirmed_full_refund() -> None:
    refund = SimpleNamespace(
        status="succeeded", amount_minor=100, operation="refund:original"
    )
    assert (
        customer_payment_status(
            "kept", payment(state="captured"), cast(list[Refund], [refund])
        )
        == "refunded"
    )


def test_customer_payment_status_ignores_reversal_refund_for_captured_payment() -> None:
    refund = SimpleNamespace(
        status="succeeded", amount_minor=100, operation="reversal:duplicate-capture"
    )
    assert (
        customer_payment_status(
            "kept", payment(state="captured"), cast(list[Refund], [refund])
        )
        == "paid"
    )


def test_customer_payment_status_reports_reversal_refund_when_reversal_is_due() -> None:
    refund = SimpleNamespace(
        status="succeeded", amount_minor=100, operation="reversal:duplicate-capture"
    )
    assert (
        customer_payment_status(
            "checking", payment(state="reversal_due"), cast(list[Refund], [refund])
        )
        == "refunded"
    )


def test_customer_payment_status_reports_reversal_refund_after_payment_closed() -> None:
    refund = SimpleNamespace(
        status="succeeded", amount_minor=100, operation="reversal:duplicate-capture"
    )
    assert (
        customer_payment_status(
            "closed", payment(state="closed"), cast(list[Refund], [refund])
        )
        == "refunded"
    )


@pytest.mark.parametrize("payment_state", ["closed", "void"])
def test_customer_payment_status_keeps_closed_or_void_payment_unpaid(
    payment_state: str,
) -> None:
    assert (
        customer_payment_status("closed", payment(state=payment_state), []) == "unpaid"
    )
