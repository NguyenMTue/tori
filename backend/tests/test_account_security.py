import os
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from tori.account_mail import FakeMailtrap, MailMessage, deliver_mail
from tori.auth import account_attempts, passwords
from tori.db import database_engine
from tori.main import app
from tori.models import MailProof, User

pytestmark = test_checkout.pytestmark
origin = test_checkout.origin
headers = test_checkout.headers
old_password = "the old password"
new_password = "a brand new password"
password_url = "/api/me/password"


@pytest.fixture(autouse=True)
def environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ORIGIN", origin)
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])


def register(password: str | None = old_password) -> str:
    email = f"{uuid4().hex}@example.test"
    with Session(database_engine()) as db, db.begin():
        db.add(
            User(
                email=email,
                password_hash=password and passwords.hash(password),
                email_verified_at=func.now(),
            )
        )
    return email


def browser(agent: str = "") -> TestClient:
    return TestClient(
        app,
        base_url=origin,
        client=(uuid4().hex, 5000),
        headers={**headers, "User-Agent": agent},
    )


def sign_in(
    email: str, password: str = old_password, agent: str = "", expected: int = 200
) -> TestClient:
    client = browser(agent)
    data = {"email": email, "password": password}
    assert client.post("/api/auth/login", json=data).status_code == expected
    return client


def social_session(email: str) -> TestClient:
    """A session as Google or Facebook sign-in leaves it: no password is known."""
    with Session(database_engine()) as db, db.begin():
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None and user.password_hash is None
        user.password_hash = passwords.hash(old_password)
    client = sign_in(email)
    with Session(database_engine()) as db, db.begin():
        db.execute(update(User).where(User.email == email).values(password_hash=None))
    return client


def mails(email: str) -> list[MailMessage]:
    mail = FakeMailtrap()
    while deliver_mail(database_engine(), mail):
        pass
    return [message for message in mail.messages if message.recipient == email]


def change(
    client: TestClient, current: str, new: str = new_password
) -> tuple[int, object]:
    result = client.post(
        password_url, json={"current_password": current, "password": new}
    )
    return result.status_code, result.json()["detail"] if result.content else None


def test_password_change_keeps_this_session_and_ends_the_others() -> None:
    email = register()
    here, elsewhere = sign_in(email), sign_in(email)
    stranger = sign_in(register())
    assert here.get(password_url).json() == {"set": True}
    here.post("/api/auth/email/forgot", json={"email": email})
    [reset] = mails(email)

    assert change(here, "not the password") == (400, {"code": "wrong_password"})
    assert change(here, old_password, "too short")[0] == 422
    assert elsewhere.get("/api/me").status_code == 200
    assert mails(email) == []

    assert change(here, old_password) == (204, None)
    assert here.get("/api/me").status_code == 200
    assert elsewhere.get("/api/me").status_code == 401
    assert stranger.get("/api/me").status_code == 200
    sign_in(email, old_password, expected=401)
    sign_in(email, new_password)

    [notice] = mails(email)
    assert notice.purpose == "password_changed"
    assert notice.link == f"{origin}/account/forgot"
    # A reset link from before the change no longer works.
    token = parse_qs(urlsplit(reset.link).fragment)["token"][0]
    spent = browser().post(
        "/api/auth/email/reset", json={"token": token, "password": old_password}
    )
    assert spent.status_code == 400


def test_password_change_needs_a_session_the_site_and_few_tries() -> None:
    email = register()
    assert change(browser(), old_password)[0] == 401
    client = sign_in(email)
    foreign = client.post(
        password_url,
        json={"current_password": old_password, "password": new_password},
        headers={"Origin": "https://elsewhere.test"},
    )
    assert foreign.status_code == 403
    # The sign-in above was the first attempt of this minute.
    codes = [change(client, "guess")[0] for _ in range(account_attempts + 1)]
    assert set(codes) == {400, 429} and codes[-1] == 429
    assert change(client, old_password)[0] == 429


def test_password_notice_outlives_a_slow_mail_queue() -> None:
    email = register()
    assert change(sign_in(email), old_password)[0] == 204
    with Session(database_engine()) as db:
        kept = db.scalar(
            select(MailProof.id).where(
                MailProof.email == email,
                MailProof.expires_at > func.now() + timedelta(hours=23),
            )
        )
    assert kept is not None


def test_first_password_is_set_only_through_a_mailed_link() -> None:
    email = register(None)
    client = social_session(email)
    assert client.get(password_url).json() == {"set": False}
    for guess in (old_password, new_password):
        assert change(client, guess) == (409, {"code": "password_not_set"})
    # The public form stays silent about accounts that have no password.
    browser().post("/api/auth/email/forgot", json={"email": email})
    assert mails(email) == []

    assert browser().post(f"{password_url}/link").status_code == 401
    assert client.post(f"{password_url}/link").status_code == 204
    with Session(database_engine()) as db:
        query = select(User.password_hash).where(User.email == email)
        assert db.scalar(query) is None
    [message] = mails(email)
    link = urlsplit(message.link)
    assert link.path == "/account/reset"
    token = parse_qs(link.fragment)["token"][0]
    saved = browser().post(
        "/api/auth/email/reset", json={"token": token, "password": new_password}
    )
    assert saved.status_code == 204
    assert client.get("/api/me").status_code == 401
    signed_in = sign_in(email, new_password)
    assert signed_in.get(password_url).json() == {"set": True}
    # With a password set, only the current password or the public form helps.
    assert signed_in.post(f"{password_url}/link").json() == {
        "detail": {"code": "password_already_set"}
    }
