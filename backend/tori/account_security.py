from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import ColumnElement, and_, delete, func, select

from tori.account import NewPassword, set_password
from tori.account_mail import queue_proof
from tori.auth import (
    current_user,
    passwords,
    rate_limit,
    require_origin,
    session_cookie,
    token_hash,
)
from tori.checkout import conflict, lock_login_user
from tori.db import Database
from tori.models import Session as LoginSession
from tori.models import User

router = APIRouter(prefix="/me")
mutation = [Depends(require_origin)]
SignedIn = Annotated[User, Depends(current_user)]


class PasswordState(BaseModel):
    set: bool


class SignedInDevice(BaseModel):
    id: UUID
    browser: str | None
    system: str | None
    created_at: datetime
    last_used_at: datetime
    current: bool


class PasswordChange(NewPassword):
    current_password: Annotated[SecretStr, Field(min_length=1, max_length=256)]


def lock_account(request: Request, db: Database) -> User:
    user = lock_login_user(request, db)
    if user is None:
        raise HTTPException(401, detail={"code": "session_required"})
    return user


def current_hash(request: Request) -> bytes:
    return token_hash(request.cookies[session_cookie])


def other_sessions(request: Request, user: User) -> ColumnElement[bool]:
    return and_(
        LoginSession.user_id == user.id,
        LoginSession.token_hash != current_hash(request),
    )


@router.get("/password")
def password_state(user: SignedIn) -> PasswordState:
    return PasswordState(set=user.password_hash is not None)


@router.post("/password", status_code=204, dependencies=mutation)
def change_password(
    data: PasswordChange, request: Request, user: SignedIn, db: Database
) -> Response:
    # The same count as signing in: a borrowed session is no way around it.
    rate_limit(db, request, account=user.email)
    with db.begin():
        user = lock_account(request, db)
        if user.password_hash is None:
            raise conflict("password_not_set")
        current = data.current_password.get_secret_value()
        if not passwords.verify(current, user.password_hash):
            raise HTTPException(400, detail={"code": "wrong_password"})
        set_password(db, user, data)
        db.execute(delete(LoginSession).where(other_sessions(request, user)))
        queue_proof(db, "password_changed", user.email.lower(), user_id=user.id)
    return Response(status_code=204)


@router.post("/password/link", status_code=204, dependencies=mutation)
def mail_password_link(request: Request, user: SignedIn, db: Database) -> Response:
    """A first password needs the mailbox: an open session alone proves too little."""
    rate_limit(db, request, account=user.email)
    with db.begin():
        user = lock_account(request, db)
        if user.password_hash is not None:
            raise conflict("password_already_set")
        queue_proof(db, "reset", user.email.lower(), user_id=user.id)
    return Response(status_code=204)


@router.get("/sessions")
def list_sessions(request: Request, db: Database) -> list[SignedInDevice]:
    with db.begin():
        user = lock_account(request, db)
        here = LoginSession.token_hash == current_hash(request)
        rows = db.execute(
            select(
                LoginSession.id,
                LoginSession.browser,
                LoginSession.system,
                LoginSession.created_at,
                LoginSession.last_used_at,
                here.label("current"),
            )
            .where(
                LoginSession.user_id == user.id,
                LoginSession.role == user.role,
                LoginSession.expires_at > func.clock_timestamp(),
            )
            .order_by(here.desc(), LoginSession.last_used_at.desc(), LoginSession.id)
        )
        return [SignedInDevice.model_validate(dict(row._mapping)) for row in rows]


@router.delete("/sessions", status_code=204, dependencies=mutation)
def end_other_sessions(request: Request, db: Database) -> Response:
    with db.begin():
        user = lock_account(request, db)
        db.execute(delete(LoginSession).where(other_sessions(request, user)))
    return Response(status_code=204)


@router.delete("/sessions/{session_id}", status_code=204, dependencies=mutation)
def end_session(session_id: UUID, request: Request, db: Database) -> Response:
    with db.begin():
        user = lock_account(request, db)
        ended = db.scalar(
            delete(LoginSession)
            .where(other_sessions(request, user), LoginSession.id == session_id)
            .returning(LoginSession.id)
        )
        if ended is None:
            raise HTTPException(404, detail={"code": "session_not_found"})
    return Response(status_code=204)
