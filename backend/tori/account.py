from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr, field_validator
from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.account_mail import queue_proof
from tori.auth import passwords, rate_limit, require_origin, token_hash
from tori.db import Database
from tori.models import MailProof, MailProofToken, User
from tori.models import Session as LoginSession

router = APIRouter(dependencies=[Depends(require_origin)])


class Mailbox(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        email = value.strip().lower()
        local, separator, domain = email.partition("@")
        if (
            not local
            or not separator
            or "@" in domain
            or "." not in domain
            or any(
                character.isspace() or not character.isprintable()
                for character in email
            )
        ):
            raise ValueError("Enter a valid email address")
        return email


class TokenBody(BaseModel):
    token: Annotated[SecretStr, Field(min_length=43, max_length=43)]


class PasswordProof(TokenBody):
    password: Annotated[SecretStr, Field(min_length=12, max_length=256)]


def invalid_proof() -> HTTPException:
    return HTTPException(400, detail={"code": "invalid_mail_proof"})


def proof_query(data: TokenBody, purpose: str) -> Select[tuple[MailProof]]:
    return (
        select(MailProof)
        .join(MailProofToken)
        .where(
            MailProofToken.token_hash == token_hash(data.token.get_secret_value()),
            MailProof.purpose == purpose,
            MailProof.used_at.is_(None),
            MailProof.expires_at > func.clock_timestamp(),
        )
    )


def lock_proof(db: Session, data: TokenBody, purpose: str) -> MailProof:
    proof = db.scalar(proof_query(data, purpose).with_for_update(of=MailProof))
    if proof is None:
        raise invalid_proof()
    return proof


@router.post("/auth/email/signup", status_code=202)
def signup(
    data: Mailbox, request: Request, response: Response, db: Database
) -> dict[str, bool]:
    rate_limit(db, request)
    with db.begin():
        if (
            db.scalar(select(User.id).where(func.lower(User.email) == data.email))
            is None
        ):
            queue_proof(db, "verify", data.email)
    response.headers["Cache-Control"] = "no-store"
    return {"accepted": True}


@router.post("/auth/email/verify", status_code=204)
def verify(data: PasswordProof, request: Request, db: Database) -> Response:
    rate_limit(db, request)
    with db.begin():
        proof = lock_proof(db, data, "verify")
        user_id = db.scalar(
            insert(User)
            .values(
                email=proof.email,
                email_verified_at=func.clock_timestamp(),
                password_hash=passwords.hash(data.password.get_secret_value()),
            )
            .on_conflict_do_nothing()
            .returning(User.id)
        )
        if user_id is None:
            raise invalid_proof()
        proof.used_at = func.clock_timestamp()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post("/auth/email/forgot", status_code=202)
def forgot(data: Mailbox, request: Request, db: Database) -> Response:
    rate_limit(db, request)
    with db.begin():
        user_id = db.scalar(
            select(User.id).where(
                func.lower(User.email) == data.email,
                User.active,
                User.password_hash.is_not(None),
            )
        )
        if user_id is not None:
            queue_proof(db, "reset", data.email, user_id=user_id)
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


@router.post("/auth/email/reset", status_code=204)
def reset(data: PasswordProof, request: Request, db: Database) -> Response:
    rate_limit(db, request)
    with db.begin():
        candidate = db.scalar(proof_query(data, "reset"))
        if candidate is None or candidate.user_id is None:
            raise invalid_proof()
        user = db.get(User, candidate.user_id, with_for_update=True)
        proof = lock_proof(db, data, "reset")
        if (
            user is None
            or not user.active
            or not user.password_hash
            or user.email.lower() != proof.email
        ):
            raise invalid_proof()
        user.password_hash = passwords.hash(data.password.get_secret_value())
        user.email_verified_at = user.email_verified_at or func.clock_timestamp()
        db.execute(
            update(MailProof)
            .where(
                MailProof.purpose == "reset",
                MailProof.user_id == user.id,
                MailProof.used_at.is_(None),
            )
            .values(used_at=func.clock_timestamp())
        )
        db.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
