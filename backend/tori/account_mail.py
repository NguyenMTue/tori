import os
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Protocol
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.orm import Session

from tori.auth import token_hash
from tori.models import MailProof, MailProofToken, Order, OutboxJob, User

proof_lifetime = timedelta(minutes=30)
mail_kind = "send_mail_proof"
paths = {
    "verify": "/account/verify",
    "reset": "/account/reset",
    "access": "/account/order-access",
    "claim": "/account/claim",
    "social_signup": "/account/social-confirm",
}


@dataclass(frozen=True)
class MailMessage:
    recipient: str
    purpose: str
    link: str


class MailAdapter(Protocol):
    def send(self, message: MailMessage) -> None: ...


@dataclass
class FakeMailtrap:
    messages: list[MailMessage] = field(default_factory=list)

    def send(self, message: MailMessage) -> None:
        self.messages.append(message)


def queue_proof(
    db: Session,
    purpose: str,
    email: str,
    *,
    user_id: UUID | None = None,
    order_id: UUID | None = None,
) -> UUID:
    proof_id = uuid4()
    db.add(
        MailProof(
            id=proof_id,
            purpose=purpose,
            email=email,
            user_id=user_id,
            order_id=order_id,
            expires_at=func.clock_timestamp() + proof_lifetime,
        )
    )
    db.add(
        OutboxJob(
            operation_key=f"{mail_kind}:{proof_id}",
            kind=mail_kind,
            order_id=order_id,
            payload={"proof_id": str(proof_id)},
        )
    )
    return proof_id


def deliver_mail(engine: Engine, adapter: MailAdapter) -> bool:
    with Session(engine) as db, db.begin():
        now = func.clock_timestamp()
        job = db.scalar(
            select(OutboxJob)
            .where(
                OutboxJob.kind.in_((mail_kind, "confirm_order")),
                OutboxJob.next_run_at <= now,
                or_(
                    OutboxJob.status == "pending",
                    (OutboxJob.status == "leased") & (OutboxJob.lease_until <= now),
                ),
            )
            .order_by(OutboxJob.next_run_at, OutboxJob.operation_key)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return False
        message = prepare_message(db, job)
        if message is None:
            job.status = "done"
            job.lease_until = None
            return True
        job.status = "leased"
        job.lease_until = now + timedelta(minutes=1)
        job.lease_generation += 1
        key, generation = job.operation_key, job.lease_generation

    try:
        adapter.send(message)
        status = "done"
    except OSError:
        status = "pending"
    with Session(engine) as db, db.begin():
        db.execute(
            update(OutboxJob)
            .where(
                OutboxJob.operation_key == key,
                OutboxJob.lease_generation == generation,
                OutboxJob.status == "leased",
            )
            .values(
                status=status,
                lease_until=None,
                next_run_at=func.clock_timestamp() + timedelta(seconds=15),
            )
        )
    return True


def prepare_message(db: Session, job: OutboxJob) -> MailMessage | None:
    origin = os.environ.get("APP_ORIGIN", "http://localhost:5173").rstrip("/")
    if job.kind == "confirm_order":
        assert job.order_id is not None
        order = db.get(Order, job.order_id)
        assert order is not None
        contact = order.snapshot.get("contact")
        email = contact.get("email") if isinstance(contact, dict) else None
        if not isinstance(email, str) or not email:
            return None
        return MailMessage(email, "confirm_order", f"{origin}/orders/{order.id}")
    proof = db.scalar(
        select(MailProof).where(
            MailProof.id == UUID(job.payload["proof_id"]),
            MailProof.used_at.is_(None),
            MailProof.expires_at > func.clock_timestamp(),
        )
    )
    if proof is None:
        return None
    if proof.purpose == "social_existing" or (
        proof.purpose == "social_signup"
        and db.scalar(select(User.id).where(func.lower(User.email) == proof.email))
        is not None
    ):
        return MailMessage(proof.email, "social_existing", f"{origin}/account/login")
    token = secrets.token_urlsafe(32)
    db.add(MailProofToken(token_hash=token_hash(token), proof_id=proof.id))
    return MailMessage(
        proof.email, proof.purpose, f"{origin}{paths[proof.purpose]}#token={token}"
    )
