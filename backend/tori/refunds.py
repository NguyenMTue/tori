from dataclasses import dataclass
from datetime import timedelta
from typing import Literal, Protocol
from uuid import UUID

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from tori.models import CaptureDecision, Payment, Refund, RefundAttempt
from tori.orders import locked_order
from tori.rates import database_time

RefundStatus = Literal[
    "pending", "requires_action", "succeeded", "failed", "canceled", "unknown"
]


@dataclass(frozen=True)
class ProviderRefund:
    id: str
    key: str | None
    amount_minor: int
    status: RefundStatus


@dataclass(frozen=True)
class ChargeSnapshot:
    intent_id: str
    currency: str
    captured_minor: int
    dispute_open: bool
    refunds: tuple[ProviderRefund, ...]
    complete: bool = True


class RefundAdapter(Protocol):
    def check_charge(self, intent_id: str) -> ChargeSnapshot: ...
    def submit(self, intent_id: str, amount_minor: int, key: str) -> ProviderRefund: ...


class RefundEventAdapter(RefundAdapter, Protocol):
    def refund_event_intent(self, kind: str, object_id: str) -> str: ...


def observe_charge(db: Session, snapshot: ChargeSnapshot) -> None:
    capture = db.get(CaptureDecision, snapshot.intent_id)
    if capture is None or capture.source != "stripe":
        raise ValueError("Unknown refund capture")
    payment = lock_payment(db, capture.order_id)
    if (
        payment is None
        or not snapshot.complete
        or snapshot.currency != payment.currency
        or snapshot.captured_minor != capture.amount_minor
    ):
        raise ValueError("Refund event capture mismatch")
    refunds = {
        row.id: row
        for row in db.scalars(
            select(Refund)
            .where(Refund.intent_id == capture.intent_id)
            .order_by(Refund.id)
            .with_for_update()
        )
    }
    attempts = list(
        db.scalars(
            select(RefundAttempt)
            .where(RefundAttempt.refund_id.in_(refunds))
            .order_by(RefundAttempt.refund_id, RefundAttempt.generation)
            .with_for_update()
        )
    )
    by_key = {row.key: row for row in attempts}
    by_id = {row.provider_refund_id: row for row in attempts if row.provider_refund_id}
    blocked = snapshot.dispute_open
    for remote in snapshot.refunds:
        attempt = by_id.get(remote.id) or by_key.get(remote.key or "")
        if attempt is not None:
            apply_remote(attempt, refunds[attempt.refund_id], remote)
        elif remote.status not in negative:
            blocked = True
    if blocked:
        for refund in refunds.values():
            if refund.status != "succeeded":
                refund.status = "blocked"


@dataclass(frozen=True)
class RefundLease:
    order_id: UUID
    refund_id: UUID
    generation: int
    intent_id: str
    amount_minor: int
    captured_minor: int
    currency: str


negative = {"failed", "canceled"}


def lock_payment(db: Session, order_id: UUID) -> Payment | None:
    if locked_order(db, order_id) is None:
        return None
    return db.get(Payment, order_id, with_for_update=True)


def lease_refund(engine: Engine, refund_id: UUID) -> RefundLease | None:
    with Session(engine) as db, db.begin():
        order_id = db.scalar(select(Refund.order_id).where(Refund.id == refund_id))
        if order_id is None:
            return None
        payment = lock_payment(db, order_id)
        if payment is None:
            return None
        refund = db.get(Refund, refund_id, with_for_update=True)
        if refund is None or refund.status == "succeeded":
            return None
        capture = db.get(CaptureDecision, refund.intent_id)
        if capture is None or capture.source != "stripe":
            return None
        now = database_time(db)
        if payment.refund_lease_until is not None and payment.refund_lease_until > now:
            return None
        payment.refund_generation += 1
        payment.refund_lease_until = now + timedelta(minutes=2)
        return RefundLease(
            order_id,
            refund_id,
            payment.refund_generation,
            refund.intent_id,
            refund.amount_minor,
            capture.amount_minor,
            payment.currency,
        )


def current_lease(db: Session, lease: RefundLease) -> Payment | None:
    payment = lock_payment(db, lease.order_id)
    if (
        payment is None
        or payment.refund_generation != lease.generation
        or payment.refund_lease_until is None
        or payment.refund_lease_until <= database_time(db)
    ):
        return None
    return payment


def apply_remote(
    attempt: RefundAttempt, refund: Refund, remote: ProviderRefund
) -> None:
    if remote.amount_minor != refund.amount_minor or attempt.provider_refund_id not in (
        None,
        remote.id,
    ):
        raise ValueError("Refund identity or amount mismatch")
    attempt.provider_refund_id = remote.id
    if (
        attempt.status == "succeeded"
        or attempt.status in negative
        and remote.status not in negative
    ):
        return
    attempt.status = remote.status
    if remote.status == "succeeded":
        refund.status = "succeeded"
    elif refund.status != "succeeded":
        refund.status = "due" if remote.status in negative else "checking"


def prepare_submission(
    engine: Engine, lease: RefundLease, observed: ChargeSnapshot
) -> str | None:
    with Session(engine) as db, db.begin():
        payment = current_lease(db, lease)
        if payment is None:
            return None
        refunds = {
            refund.id: refund
            for refund in db.scalars(
                select(Refund)
                .where(Refund.intent_id == lease.intent_id)
                .order_by(Refund.id)
                .with_for_update()
            )
        }
        refund = refunds[lease.refund_id]
        if (
            not observed.complete
            or observed.intent_id != lease.intent_id
            or observed.currency != lease.currency
            or observed.captured_minor != lease.captured_minor
            or sum(row.amount_minor for row in refunds.values()) > lease.captured_minor
        ):
            refund.status = "blocked"
            return None
        attempts = list(
            db.scalars(
                select(RefundAttempt)
                .where(RefundAttempt.refund_id.in_(refunds))
                .order_by(RefundAttempt.refund_id, RefundAttempt.generation)
                .with_for_update()
            )
        )
        by_remote_id = {
            attempt.provider_refund_id: attempt
            for attempt in attempts
            if attempt.provider_refund_id
        }
        by_key = {attempt.key: attempt for attempt in attempts}
        seen: set[str] = set()
        blocked = observed.dispute_open
        external = 0
        for remote in observed.refunds:
            if remote.id in seen:
                blocked = True
                continue
            seen.add(remote.id)
            attempt = by_remote_id.get(remote.id) or by_key.get(remote.key or "")
            if attempt is None:
                blocked = blocked or remote.status not in negative
            else:
                apply_remote(attempt, refunds[attempt.refund_id], remote)
            if remote.status not in negative:
                external += remote.amount_minor

        if refund.status == "succeeded":
            return None
        if blocked or external + refund.amount_minor > observed.captured_minor:
            refund.status = "blocked"
            return None
        # Do not overlap an unresolved send against the same captured funds.
        if any(
            attempt.refund_id != refund.id
            and attempt.status not in (*negative, "succeeded")
            for attempt in attempts
        ):
            return None
        latest = next(
            (
                attempt
                for attempt in reversed(attempts)
                if attempt.refund_id == refund.id
            ),
            None,
        )
        now = database_time(db)
        if latest is not None and latest.status not in negative:
            if latest.provider_refund_id is not None or latest.status == "succeeded":
                return None
            if now - latest.first_sent_at >= timedelta(hours=23):
                refund.status = "needs_review"
                return None
            return latest.key
        if latest is not None and latest.provider_refund_id not in seen:
            refund.status = "needs_review"
            return None
        generation = latest.generation + 1 if latest else 1
        key = f"tori-refund:{refund.id}:{generation}"
        db.add(
            RefundAttempt(
                key=key,
                refund_id=refund.id,
                generation=generation,
                first_sent_at=now,
                status="sending",
            )
        )
        refund.status = "checking"
        return key


def submit_refund(engine: Engine, adapter: RefundAdapter, refund_id: UUID) -> None:
    lease = lease_refund(engine, refund_id)
    if lease is None:
        return
    try:
        # An authoritative charge, refund and dispute check is required for every send.
        observed = adapter.check_charge(lease.intent_id)
        key = prepare_submission(engine, lease, observed)
        if key is None:
            return
        result = adapter.submit(lease.intent_id, lease.amount_minor, key)
        with Session(engine) as db, db.begin():
            if current_lease(db, lease) is not None:
                refund = db.get(Refund, refund_id, with_for_update=True)
                attempt = db.get(RefundAttempt, key, with_for_update=True)
                assert refund is not None and attempt is not None
                apply_remote(attempt, refund, result)
    except ValueError:
        with Session(engine) as db, db.begin():
            if current_lease(db, lease) is not None:
                refund = db.get(Refund, refund_id, with_for_update=True)
                if refund is not None and refund.status != "succeeded":
                    refund.status = "blocked"
    except (OSError, LookupError):
        # A subsequent attempt must reconcile before deciding whether to resend.
        pass
    finally:
        with Session(engine) as db, db.begin():
            payment = lock_payment(db, lease.order_id)
            if payment is not None and payment.refund_generation == lease.generation:
                payment.refund_lease_until = None


def refund_tick(engine: Engine, adapter: RefundAdapter, *, limit: int = 100) -> None:
    with Session(engine) as db:
        refunds = list(
            db.scalars(
                select(Refund.id)
                .join(
                    CaptureDecision,
                    CaptureDecision.settlement_key == Refund.settlement_key,
                )
                .where(Refund.status != "succeeded")
                .where(CaptureDecision.source == "stripe")
                .order_by(Refund.id)
                .limit(limit)
            )
        )
    for refund_id in refunds:
        submit_refund(engine, adapter, refund_id)
