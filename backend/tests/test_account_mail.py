import json
import os
from collections import deque
from collections.abc import Iterator
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session

from tori.account_mail import (
    MailtrapSandbox,
    deliver_mail,
    max_mail_attempts,
    queue_proof,
    run_mail_worker,
)
from tori.db import engine_for
from tori.models import MailProof, OutboxJob


@pytest.fixture
def sandbox() -> Iterator[
    tuple[MailtrapSandbox, deque[int | None], list[tuple[str, str | None, Any]]]
]:
    statuses: deque[int | None] = deque()
    requests: list[tuple[str, str | None, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, self.headers.get("Authorization"), data))
            status = statuses.popleft() if statuses else 200
            if status is not None:
                self.send_response(status)
                self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield (
                MailtrapSandbox(
                    "test-token", "123", f"http://127.0.0.1:{server.server_port}"
                ),
                statuses,
                requests,
            )
        finally:
            server.shutdown()
            thread.join()


@pytest.fixture
def queued_mail() -> Iterator[tuple[Engine, str, str]]:
    if "TORI_TEST_DATABASE_URL" not in os.environ:
        pytest.skip("Set TORI_TEST_DATABASE_URL to a migrated disposable database")
    engine = engine_for(os.environ["TORI_TEST_DATABASE_URL"])
    recipient = f"{uuid4().hex}@example.test"
    with Session(engine) as db, db.begin():
        queue_proof(db, "verify", recipient)
        proof_id = db.scalar(select(MailProof.id).where(MailProof.email == recipient))
        key = f"send_mail_proof:{proof_id}"
        db.execute(
            update(OutboxJob)
            .where(OutboxJob.operation_key == key)
            .values(next_run_at=func.clock_timestamp() - timedelta(days=1))
        )
    try:
        yield engine, key, recipient
    finally:
        with Session(engine) as db, db.begin():
            db.execute(delete(OutboxJob).where(OutboxJob.operation_key == key))
            db.execute(delete(MailProof).where(MailProof.id == proof_id))


def job_state(engine: Engine, key: str) -> tuple[str, int]:
    with Session(engine) as db:
        job = db.get(OutboxJob, key)
        assert job is not None
        assert job.lease_until is None
        return job.status, job.lease_generation


def make_due(engine: Engine, key: str) -> None:
    with Session(engine) as db, db.begin():
        db.execute(
            update(OutboxJob)
            .where(OutboxJob.operation_key == key)
            .values(next_run_at=func.clock_timestamp() - timedelta(days=1))
        )


def test_mailtrap_sends_once(
    queued_mail: tuple[Engine, str, str],
    sandbox: tuple[
        MailtrapSandbox, deque[int | None], list[tuple[str, str | None, Any]]
    ],
) -> None:
    engine, key, recipient = queued_mail
    adapter, _, requests = sandbox
    assert deliver_mail(engine, adapter)
    assert not deliver_mail(engine, adapter)
    assert job_state(engine, key) == ("done", 1)
    [(path, authorization, data)] = requests
    assert path == "/api/send/123"
    assert authorization == "Bearer test-token"
    assert data["to"] == [{"email": recipient}]
    assert "/account/verify#token=" in data["text"]


@pytest.mark.parametrize("temporary_status", [None, 429, 503])
def test_mailtrap_transient_retry(
    queued_mail: tuple[Engine, str, str],
    sandbox: tuple[
        MailtrapSandbox, deque[int | None], list[tuple[str, str | None, Any]]
    ],
    temporary_status: int | None,
) -> None:
    engine, key, _ = queued_mail
    adapter, statuses, requests = sandbox
    statuses.append(temporary_status)
    assert deliver_mail(engine, adapter)
    assert job_state(engine, key) == ("pending", 1)
    assert not deliver_mail(engine, adapter)
    make_due(engine, key)
    assert deliver_mail(engine, adapter)
    assert job_state(engine, key) == ("done", 2)
    assert len(requests) == 2


@pytest.mark.parametrize("status, attempts", [(422, 1), (503, max_mail_attempts)])
def test_mailtrap_failure_is_terminal(
    queued_mail: tuple[Engine, str, str],
    sandbox: tuple[
        MailtrapSandbox, deque[int | None], list[tuple[str, str | None, Any]]
    ],
    status: int,
    attempts: int,
) -> None:
    engine, key, _ = queued_mail
    adapter, statuses, requests = sandbox
    statuses.extend([status] * attempts)
    for _ in range(attempts):
        make_due(engine, key)
        assert deliver_mail(engine, adapter)
    assert job_state(engine, key) == ("failed", attempts)
    make_due(engine, key)
    assert not deliver_mail(engine, adapter)
    assert len(requests) == attempts


@pytest.mark.parametrize("generation", [1, max_mail_attempts])
def test_mailtrap_reclaims_expired_lease(
    queued_mail: tuple[Engine, str, str],
    sandbox: tuple[
        MailtrapSandbox, deque[int | None], list[tuple[str, str | None, Any]]
    ],
    generation: int,
) -> None:
    engine, key, _ = queued_mail
    adapter, _, requests = sandbox
    with Session(engine) as db, db.begin():
        job = db.get(OutboxJob, key)
        assert job is not None
        job.status = "leased"
        job.lease_generation = generation
        db.execute(
            update(OutboxJob)
            .where(OutboxJob.operation_key == key)
            .values(lease_until=func.clock_timestamp() + timedelta(minutes=1))
        )
    assert not deliver_mail(engine, adapter)
    with Session(engine) as db, db.begin():
        db.execute(
            update(OutboxJob)
            .where(OutboxJob.operation_key == key)
            .values(lease_until=func.clock_timestamp() - timedelta(seconds=1))
        )
    assert deliver_mail(engine, adapter)
    if generation == max_mail_attempts:
        assert job_state(engine, key) == ("failed", generation)
        assert not requests
    else:
        assert job_state(engine, key) == ("done", generation + 1)
        assert len(requests) == 1


def test_mailtrap_missing_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MAILTRAP_API_TOKEN", raising=False)
    monkeypatch.delenv("MAILTRAP_SANDBOX_ID", raising=False)
    with pytest.raises(ValueError, match="MAILTRAP_API_TOKEN and MAILTRAP_SANDBOX_ID"):
        MailtrapSandbox.from_env()


def test_mail_worker_stops_when_requested(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = engine_for("postgresql+psycopg://unused/unused")
    adapter = MailtrapSandbox("test-token", "123")
    stop = Event()

    def deliver(passed_engine: Engine, passed_adapter: MailtrapSandbox) -> bool:
        assert (passed_engine, passed_adapter) == (engine, adapter)
        assert not stop.is_set()
        stop.set()
        return False

    monkeypatch.setattr("tori.account_mail.deliver_mail", deliver)
    run_mail_worker(engine, adapter, stop)
    assert stop.is_set()
