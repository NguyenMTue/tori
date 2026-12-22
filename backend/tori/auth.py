import hashlib
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Protocol
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pwdlib import PasswordHash
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.db import Database
from tori.models import (
    AssistantExchange,
    CartProposal,
    GuestSession,
    Identity,
    LoginLimit,
    User,
)
from tori.models import Session as LoginSession

router = APIRouter()
passwords = PasswordHash.recommended()
dummy_hash = passwords.hash(secrets.token_urlsafe())
session_cookie = "__Host-tori"
session_lifetime = timedelta(days=7)
ProviderName = Literal["google", "facebook"]


@dataclass(frozen=True)
class VerifiedIdentity:
    subject: str
    email: str | None
    email_verified: bool


class LoginProvider(Protocol):
    def authorization_url(self, state: str, verifier: str) -> str: ...

    def exchange(self, code: str, verifier: str) -> VerifiedIdentity: ...


def login_provider(provider: ProviderName) -> LoginProvider:
    raise HTTPException(503, f"{provider} login is unavailable")


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class Profile(BaseModel):
    email: str
    role: str


def require_origin(request: Request) -> None:
    origin = os.environ.get("APP_ORIGIN", "http://localhost:5173")
    if request.headers.get("origin") != origin:
        raise HTTPException(403, "Origin rejected")


def rate_limit(
    db: Session, request: Request, *, assessment: bool = False, chat: bool = False
) -> None:
    client = request.client.host if request.client else "unknown"
    if assessment:
        client = f"assessment:{client}"
    elif chat:
        client = f"chat:{client}"
    window = datetime.now(UTC).replace(second=0, microsecond=0)
    db.execute(delete(LoginLimit).where(LoginLimit.window_start < window))
    query = insert(LoginLimit).values(client=client, window_start=window, attempts=1)
    attempts = db.scalar(
        query.on_conflict_do_update(
            index_elements=[LoginLimit.client],
            set_={
                "window_start": func.greatest(LoginLimit.window_start, window),
                "attempts": case(
                    (LoginLimit.window_start < window, 1), else_=LoginLimit.attempts + 1
                ),
            },
        ).returning(LoginLimit.attempts)
    )
    db.commit()
    if attempts is None or attempts > 12:
        message = (
            "Too many assessment requests"
            if assessment
            else "Too many questions"
            if chat
            else "Too many sign-in attempts"
        )
        raise HTTPException(429, message, {"Retry-After": "60"})


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def end_guest_conversation(db: Session, request: Request) -> UUID | None:
    """The guest cookie outlives a sign-in and a sign-out; its conversation does not."""
    guest = request.cookies.get("__Host-tori-guest")
    if not guest:
        return None
    guest_id = db.scalar(
        update(GuestSession)
        .where(GuestSession.token_hash == token_hash(guest))
        .values(conversation=uuid4())
        .returning(GuestSession.id)
    )
    if guest_id is not None:
        db.execute(
            delete(AssistantExchange).where(AssistantExchange.guest_id == guest_id)
        )
    return guest_id


def issue_session(db: Session, req: Request, res: Response, user: User) -> Profile:
    guest_id = end_guest_conversation(db, req)
    if guest_id is not None:
        db.execute(delete(CartProposal).where(CartProposal.principal == guest_id))
    old_token = req.cookies.get(session_cookie)
    if old_token:
        db.execute(
            delete(LoginSession).where(LoginSession.token_hash == token_hash(old_token))
        )
    token = secrets.token_urlsafe(32)
    db.add(
        LoginSession(
            token_hash=token_hash(token),
            user_id=user.id,
            role=user.role,
            expires_at=datetime.now(UTC) + session_lifetime,
        )
    )
    profile = Profile(email=user.email, role=user.role)
    db.commit()
    res.headers["Cache-Control"] = "no-store"
    res.set_cookie(
        session_cookie,
        token,
        max_age=int(session_lifetime.total_seconds()),
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return profile


@router.post("/auth/login", dependencies=[Depends(require_origin)])
def login(data: Credentials, req: Request, res: Response, db: Database) -> Profile:
    rate_limit(db, req)
    email = data.email.strip().lower()
    user = db.scalar(
        select(User).where(func.lower(User.email) == email).with_for_update()
    )
    stored_hash = user.password_hash if user else None
    valid, updated = passwords.verify_and_update(
        data.password, stored_hash or dummy_hash
    )
    if not valid or user is None or not user.active or not stored_hash:
        raise HTTPException(401, "Invalid credentials")
    if updated:
        user.password_hash = updated
    return issue_session(db, req, res, user)


def current_user(request: Request, response: Response, db: Database) -> User:
    response.headers["Cache-Control"] = "no-store"
    token = request.cookies.get(session_cookie)
    if token is None:
        raise HTTPException(401, "Sign-in required")
    user = db.scalar(
        select(User)
        .join(LoginSession, User.id == LoginSession.user_id)
        .where(
            LoginSession.token_hash == token_hash(token),
            LoginSession.expires_at > func.now(),
            LoginSession.role == User.role,
            User.active,
        )
    )
    if user is None:
        raise HTTPException(401, "Sign-in required")
    return user


@router.get("/me")
def me(user: Annotated[User, Depends(current_user)]) -> Profile:
    return Profile(email=user.email, role=user.role)


@router.post("/logout", status_code=204, dependencies=[Depends(require_origin)])
def logout(request: Request, db: Database) -> Response:
    end_guest_conversation(db, request)
    token = request.cookies.get(session_cookie)
    if token:
        db.execute(
            delete(LoginSession).where(LoginSession.token_hash == token_hash(token))
        )
    db.commit()
    response = Response(status_code=204)
    response.delete_cookie(session_cookie, secure=True, httponly=True, samesite="lax")
    return response


@router.get("/auth/{provider}/start")
def oauth_start(
    provider: ProviderName, adapter: Annotated[LoginProvider, Depends(login_provider)]
) -> RedirectResponse:
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    response = RedirectResponse(
        adapter.authorization_url(state, verifier), status_code=303
    )
    response.set_cookie(
        f"__Host-tori-{provider}",
        f"{state}.{verifier}",
        max_age=600,
        secure=True,
        httponly=True,
        samesite="lax",
    )
    return response


@router.get("/auth/{provider}/callback")
def oauth_callback(
    provider: ProviderName,
    request: Request,
    db: Database,
    adapter: Annotated[LoginProvider, Depends(login_provider)],
    state: Annotated[str | None, Query(max_length=128)] = None,
    code: Annotated[str | None, Query(max_length=4096)] = None,
) -> RedirectResponse:
    cookie_name = f"__Host-tori-{provider}"
    expected, _, verifier = request.cookies.get(cookie_name, "").partition(".")
    if (
        not verifier
        or not state
        or not secrets.compare_digest(expected.encode(), state.encode())
    ):
        raise HTTPException(400, "Invalid provider state")
    if not code:
        raise HTTPException(400, "Provider authorization was declined")
    rate_limit(db, request)
    identity = adapter.exchange(code, verifier)
    user = db.scalar(
        select(User)
        .join(Identity)
        .where(Identity.provider == provider, Identity.subject == identity.subject)
        .with_for_update(of=User)
    )
    if user is None:
        email = (identity.email or "").strip().lower()
        if not identity.email_verified or not email:
            raise HTTPException(400, "Verified provider email required")
        user_id = db.scalar(
            insert(User)
            .values(email=email, email_verified_at=func.now())
            .on_conflict_do_nothing()
            .returning(User.id)
        )
        if user_id is None:
            raise HTTPException(409, "Sign in to your existing account first")
        user = db.get(User, user_id)
        assert user is not None
        linked = db.scalar(
            insert(Identity)
            .values(provider=provider, subject=identity.subject, user_id=user.id)
            .on_conflict_do_nothing()
            .returning(Identity.user_id)
        )
        if linked is None:
            raise HTTPException(409, "Provider identity already registered")
    if not user.active:
        raise HTTPException(401, "Sign-in required")
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(cookie_name, secure=True, httponly=True, samesite="lax")
    issue_session(db, request, response, user)
    return response
