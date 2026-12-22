import asyncio
import os
import secrets
import signal
from dataclasses import dataclass, field
from datetime import timedelta
from threading import Event
from typing import Protocol
from uuid import UUID, uuid4

import httpx
from sqlalchemy import Engine, func, or_, select, update
from sqlalchemy.orm import Session

from tori.auth import token_hash
from tori.models import MailProof, MailProofToken, Order, OutboxJob

mail_kind = "send_mail_proof"
max_mail_attempts = 5
mail_send_deadline = 15.0
paths = {
    "verify": "/account/verify",
    "reset": "/account/reset",
    "access": "/account/order-access",
    "claim": "/account/claim",
}
mail_placeholders = {
    "verify": "Email verification",
    "reset": "Password reset",
    "access": "Order access",
    "claim": "Order claim",
    "confirm_order": "Order confirmation",
    "social_signup": "Confirm your email to create your account",
    "social_existing": "Use your usual sign-in",
}


@dataclass(frozen=True)
class MailMessage:
    recipient: str
    purpose: str
    link: str = field(repr=False)


class MailAdapter(Protocol):
    def send(self, message: MailMessage) -> None: ...


class MailRejected(Exception):
    pass


@dataclass(frozen=True)
class MailtrapSandbox:
    api_token: str = field(repr=False)
    sandbox_id: str
    base_url: str = "https://sandbox.api.mailtrap.io"

    @classmethod
    def from_env(cls) -> "MailtrapSandbox":
        api_token = os.environ.get("MAILTRAP_API_TOKEN", "").strip()
        sandbox_id = os.environ.get("MAILTRAP_SANDBOX_ID", "").strip()
        if not api_token or not sandbox_id:
            raise ValueError("Set MAILTRAP_API_TOKEN and MAILTRAP_SANDBOX_ID")
        if not sandbox_id.isascii() or not sandbox_id.isdecimal():
            raise ValueError("MAILTRAP_SANDBOX_ID must be numeric")
        return cls(api_token, sandbox_id)

    def send(self, message: MailMessage) -> None:
        loop = asyncio.new_event_loop()
        try:
            status = loop.run_until_complete(self._send_status(message))
        except (httpx.RequestError, TimeoutError):
            raise OSError("Mailtrap request failed") from None
        finally:
            loop.close()
        if status == 429 or status >= 500:
            raise OSError("Mailtrap is temporarily unavailable")
        if not 200 <= status < 300:
            raise MailRejected("Mailtrap rejected the email")

    async def _send_status(self, message: MailMessage) -> int:
        title = mail_placeholders[message.purpose]
        async with (
            asyncio.timeout(mail_send_deadline),
            httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client,
            client.stream(
                "POST",
                f"{self.base_url}/api/send/{self.sandbox_id}",
                headers={"Authorization": f"Bearer {self.api_token}"},
                json={
                    "from": {"email": "tori@example.com"},
                    "to": [{"email": message.recipient}],
                    "subject": title,
                    "text": f"{title}: {message.link}",
                },
            ) as response,
        ):
            return response.status_code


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
) -> None:
    proof_id = uuid4()
    db.add(
        MailProof(
            id=proof_id,
            purpose=purpose,
            email=email,
            user_id=user_id,
            order_id=order_id,
            expires_at=func.clock_timestamp() + timedelta(minutes=30),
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
        if job.lease_generation >= max_mail_attempts:
            job.status = "failed"
            job.lease_until = None
            return True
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
    except MailRejected:
        status = "failed"
    except OSError:
        status = "pending" if generation < max_mail_attempts else "failed"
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


def run_mail_worker(engine: Engine, adapter: MailAdapter, stop: Event) -> None:
    while not stop.is_set():
        if not deliver_mail(engine, adapter):
            stop.wait(1)


def main() -> None:
    from tori.db import database_engine

    try:
        adapter = MailtrapSandbox.from_env()
    except ValueError as error:
        raise SystemExit(str(error)) from None
    stop = Event()

    def request_stop(_signal: int, _frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    engine = database_engine()
    try:
        run_mail_worker(engine, adapter, stop)
    finally:
        engine.dispose()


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
    token = secrets.token_urlsafe(32)
    db.add(MailProofToken(token_hash=token_hash(token), proof_id=proof.id))
    return MailMessage(
        proof.email, proof.purpose, f"{origin}{paths[proof.purpose]}#token={token}"
    )


if __name__ == "__main__":
    main()
