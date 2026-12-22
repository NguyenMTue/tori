from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.admin_audit import audit_change
from tori.assistant import Input
from tori.auth import current_user, require_origin
from tori.db import Database, database_engine
from tori.models import (
    AssistantDailySpend,
    AssistantDailyTurn,
    AssistantSetting,
    AssistantTurn,
)
from tori.rates import database_time, local_time

router = APIRouter(prefix="/admin/assistant")
DAILY_TURNS = 30


@dataclass(frozen=True)
class Reservation:
    day: date
    maximum: int


def month_spend(db: Session, day: date) -> int:
    """Everything reserved or charged from the first of this shop month to today."""
    return int(
        db.scalar(
            select(func.coalesce(func.sum(AssistantDailySpend.nanodollars), 0)).where(
                AssistantDailySpend.day.between(day.replace(day=1), day)
            )
        )
        or 0
    )


def reserve(principal: UUID, maximum: int) -> Reservation | str:
    with Session(database_engine()) as db, db.begin():
        db.execute(text("SET LOCAL statement_timeout = '2s'"))
        # One admission at a time, before the clock is read: two admissions on both
        # sides of midnight lock different days and would not see each other's money.
        settings = db.get(AssistantSetting, 1, with_for_update=True)
        if settings is None or not settings.enabled:
            return "disabled"
        day = database_time(db).astimezone(local_time).date()
        db.execute(insert(AssistantDailySpend).values(day=day).on_conflict_do_nothing())
        spend = db.get(AssistantDailySpend, day, with_for_update=True)
        assert spend is not None
        daily, monthly = settings.daily_nanodollars, settings.monthly_nanodollars
        if (daily is not None and spend.nanodollars + maximum > daily) or (
            monthly is not None and month_spend(db, day) + maximum > monthly
        ):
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


def record(turn: AssistantTurn) -> None:
    with Session(database_engine()) as db, db.begin():
        db.execute(text("SET LOCAL statement_timeout = '2s'"))
        db.add(turn)


Cap = Annotated[int, Field(strict=True, ge=0, le=100_000_000_000)]


class Setting(Input):
    enabled: StrictBool
    daily_nanodollars: Cap | None
    monthly_nanodollars: Cap | None


class SettingChange(Input):
    """Only the fields that are sent change; null removes a cap."""

    enabled: StrictBool = True
    daily_nanodollars: Cap | None = None
    monthly_nanodollars: Cap | None = None


class TurnView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    at: datetime
    mode: str
    reason: str | None
    tools: list[str]
    stops: list[str]
    milliseconds: int
    nanodollars: int
    helpful: bool | None


class Report(BaseModel):
    today_nanodollars: int
    month_nanodollars: int
    helpful: int
    unhelpful: int
    turns: list[TurnView]


def admin_setting(
    request: Request, response: Response, db: Database, *, write: bool = False
) -> AssistantSetting:
    if current_user(request, response, db).role != "admin":
        raise HTTPException(403, "Admin access required")
    settings = db.get(AssistantSetting, 1, with_for_update=write)
    if settings is None:
        raise HTTPException(503, "Assistant setting unavailable")
    return settings


def setting_view(settings: AssistantSetting) -> Setting:
    return Setting(
        enabled=settings.enabled,
        daily_nanodollars=settings.daily_nanodollars,
        monthly_nanodollars=settings.monthly_nanodollars,
    )


@router.get("")
def read_setting(request: Request, response: Response, db: Database) -> Setting:
    return setting_view(admin_setting(request, response, db))


@router.patch("", dependencies=[Depends(require_origin)])
def set_setting(
    data: SettingChange, request: Request, response: Response, db: Database
) -> Setting:
    settings = admin_setting(request, response, db, write=True)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(settings, name, value)
    view = setting_view(settings)
    audit_change(db, current_user(request, response, db).id, "assistant.setting")
    db.commit()
    return view


@router.get("/turns")
def read_turns(request: Request, response: Response, db: Database) -> Report:
    """This month's spend and ratings, and the newest 50 turns."""
    admin_setting(request, response, db)
    day = database_time(db).astimezone(local_time).date()
    today = db.get(AssistantDailySpend, day)
    first = datetime.combine(day.replace(day=1), time(), local_time)
    helpful, unhelpful = (
        db.execute(
            select(
                func.count().filter(AssistantTurn.helpful.is_(True)),
                func.count().filter(AssistantTurn.helpful.is_(False)),
            ).where(AssistantTurn.at >= first)
        )
        .one()
        ._tuple()
    )
    turns = db.scalars(
        select(AssistantTurn).order_by(AssistantTurn.at.desc()).limit(50)
    )
    return Report(
        today_nanodollars=today.nanodollars if today else 0,
        month_nanodollars=month_spend(db, day),
        helpful=helpful,
        unhelpful=unhelpful,
        turns=[TurnView.model_validate(turn) for turn in turns],
    )
