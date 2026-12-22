from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import delete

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


class PasswordChange(NewPassword):
    current_password: Annotated[SecretStr, Field(min_length=1, max_length=256)]


def lock_account(request: Request, db: Database) -> User:
    user = lock_login_user(request, db)
    if user is None:
        raise HTTPException(401, detail={"code": "session_required"})
    return user


def end_other_sessions(request: Request, db: Database, user: User) -> None:
    here = token_hash(request.cookies[session_cookie])
    db.execute(
        delete(LoginSession).where(
            LoginSession.user_id == user.id, LoginSession.token_hash != here
        )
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
        end_other_sessions(request, db, user)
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
