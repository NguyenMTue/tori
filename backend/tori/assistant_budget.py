from dataclasses import dataclass
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import StrictBool
from sqlalchemy import text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.assistant import Input
from tori.auth import current_user, require_origin
from tori.db import Database, database_engine
from tori.models import AssistantDailySpend, AssistantDailyTurn, AssistantSetting
from tori.rates import database_time, local_time

router = APIRouter(prefix="/admin/assistant")
DAILY_SPEND = 500_000_000
DAILY_TURNS = 30


@dataclass(frozen=True)
class Reservation:
    day: date
    maximum: int


def reserve(principal: UUID, maximum: int) -> Reservation | str:
    with Session(database_engine()) as db, db.begin():
        db.execute(text("SET LOCAL statement_timeout = '2s'"))
        settings = db.get(AssistantSetting, 1, with_for_update={"read": True})
        if settings is None or not settings.enabled:
            return "disabled"
        day = database_time(db).astimezone(local_time).date()
        db.execute(insert(AssistantDailySpend).values(day=day).on_conflict_do_nothing())
        spend = db.get(AssistantDailySpend, day, with_for_update=True)
        assert spend is not None
        if spend.nanodollars + maximum > DAILY_SPEND:
            return "budget"
        usage = db.get(AssistantDailyTurn, (day, principal))
        if usage is None:
            db.add(AssistantDailyTurn(day=day, principal=principal, turns=1))
        elif usage.turns >= DAILY_TURNS:
            return "turn_limit"
        else:
            usage.turns += 1
        spend.nanodollars += maximum
    return Reservation(day, maximum)


def settle(reservation: Reservation, charged: int) -> None:
    with Session(database_engine()) as db, db.begin():
        db.execute(text("SET LOCAL statement_timeout = '2s'"))
        db.execute(
            update(AssistantDailySpend)
            .where(AssistantDailySpend.day == reservation.day)
            .values(
                nanodollars=AssistantDailySpend.nanodollars
                - reservation.maximum
                + charged
            )
        )


class Setting(Input):
    enabled: StrictBool


def admin_setting(
    request: Request, response: Response, db: Database, *, write: bool = False
) -> AssistantSetting:
    if current_user(request, response, db).role != "admin":
        raise HTTPException(403, "Admin access required")
    settings = db.get(AssistantSetting, 1, with_for_update=write)
    if settings is None:
        raise HTTPException(503, "Assistant setting unavailable")
    return settings


@router.get("")
def read_setting(request: Request, response: Response, db: Database) -> Setting:
    return Setting(enabled=admin_setting(request, response, db).enabled)


@router.patch("", dependencies=[Depends(require_origin)])
def set_setting(
    data: Setting, request: Request, response: Response, db: Database
) -> Setting:
    admin_setting(request, response, db, write=True).enabled = data.enabled
    db.commit()
    return data
