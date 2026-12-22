from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.admin import Operator
from tori.auth import current_user, require_origin
from tori.db import Database
from tori.models import (
    Appointment,
    Booking,
    Order,
    OrderLine,
    OrderUnit,
    Refund,
    ReturnClaim,
    RewardAccount,
    RewardEntry,
    RewardRule,
    Shipment,
    User,
)
from tori.rates import database_time

router = APIRouter()


class RuleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    revision: int = Field(ge=0, lt=2_147_483_647)
    earn_vnd: int | None = Field(default=None, gt=0, le=2_147_483_647)
    redeem_vnd: int | None = Field(default=None, gt=0, le=2_147_483_647)
    expires_days: int | None = Field(default=None, gt=0, le=3650)

    @model_validator(mode="after")
    def all_terms(self) -> "RuleInput":
        terms = (self.earn_vnd, self.redeem_vnd, self.expires_days)
        if any(term is None for term in terms) and any(
            term is not None for term in terms
        ):
            raise ValueError("Provide all terms to enable rewards, or none to disable")
        return self


class Wallet(BaseModel):
    balance: int
    enabled: bool


def active_rule(db: Session) -> RewardRule | None:
    return db.scalar(select(RewardRule).order_by(RewardRule.version.desc()).limit(1))


def rule_view(rule: RewardRule | None) -> RuleInput:
    if rule is None:
        return RuleInput(revision=0)
    return RuleInput(
        revision=rule.version,
        earn_vnd=rule.earn_vnd,
        redeem_vnd=rule.redeem_vnd,
        expires_days=rule.expires_days,
    )


@router.get("/admin/reward-rules")
def get_rules(db: Database, user: Operator, response: Response) -> list[RuleInput]:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    response.headers["Cache-Control"] = "no-store"
    return [
        rule_view(rule)
        for rule in db.scalars(select(RewardRule).order_by(RewardRule.version.desc()))
    ]


@router.post(
    "/admin/reward-rules", dependencies=[Depends(require_origin)], status_code=201
)
def publish_rule(data: RuleInput, db: Database, user: Operator) -> RuleInput:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    db.execute(text("LOCK TABLE reward_rules IN SHARE ROW EXCLUSIVE MODE"))
    if rule_view(active_rule(db)).revision != data.revision:
        raise HTTPException(409, detail={"code": "reward_rule_changed"})
    rule = RewardRule(
        version=data.revision + 1,
        earn_vnd=data.earn_vnd,
        redeem_vnd=data.redeem_vnd,
        expires_days=data.expires_days,
        actor_id=user.id,
    )
    db.add(rule)
    result = rule_view(rule)
    db.commit()
    return result


def entry(
    db: Session,
    earn: RewardEntry,
    order_id: UUID,
    kind: str,
    points: int,
) -> None:
    db.add(
        RewardEntry(
            key=f"{kind}:{order_id}:{earn.key}",
            order_id=order_id,
            user_id=earn.user_id,
            source=earn.key,
            kind=kind,
            points=points,
        )
    )


def lots(db: Session, user_id: UUID) -> list[tuple[RewardEntry, int]]:
    changes = (
        select(RewardEntry.source, func.sum(RewardEntry.points).label("delta"))
        .where(RewardEntry.user_id == user_id, RewardEntry.source.is_not(None))
        .group_by(RewardEntry.source)
        .subquery()
    )
    return [
        (earn, int(remaining))
        for earn, remaining in db.execute(
            select(RewardEntry, RewardEntry.points + func.coalesce(changes.c.delta, 0))
            .outerjoin(changes, RewardEntry.key == changes.c.source)
            .where(RewardEntry.user_id == user_id, RewardEntry.kind == "earn")
            .order_by(RewardEntry.expires_at, RewardEntry.key)
        )
    ]


def balance(db: Session, user_id: UUID, now: datetime) -> int:
    return sum(
        points
        for earn, points in lots(db, user_id)
        if points <= 0 or (earn.expires_at is not None and earn.expires_at > now)
    )


def expire(db: Session, user_id: UUID, now: datetime) -> None:
    for earn, points in lots(db, user_id):
        if points > 0 and earn.expires_at is not None and earn.expires_at <= now:
            expired = db.scalar(
                select(func.count())
                .select_from(RewardEntry)
                .where(RewardEntry.source == earn.key, RewardEntry.kind == "expire")
            )
            db.add(
                RewardEntry(
                    key=f"expire:{earn.key}:{expired}",
                    user_id=earn.user_id,
                    source=earn.key,
                    kind="expire",
                    points=-points,
                )
            )


@router.get("/me/rewards")
def wallet(db: Database, user: Annotated[User, Depends(current_user)]) -> Wallet:
    rule = active_rule(db)
    account = db.get(RewardAccount, user.id, with_for_update=True)
    if account is None:
        return Wallet(balance=0, enabled=bool(rule and rule.redeem_vnd))
    now = database_time(db)
    expire(db, user.id, now)
    result = balance(db, user.id, now)
    enabled = bool(rule and rule.redeem_vnd)
    db.commit()
    return Wallet(
        balance=result,
        enabled=enabled,
    )


def reserve_rewards(db: Session, user_id: UUID, order: Order, points: int) -> None:
    db.execute(insert(RewardAccount).values(user_id=user_id).on_conflict_do_nothing())
    db.get(RewardAccount, user_id, with_for_update=True)
    now = database_time(db)
    expire(db, user_id, now)
    available = lots(db, user_id)
    if points > 0 and points > sum(remaining for _, remaining in available):
        raise HTTPException(409, detail={"code": "reward_balance_changed"})
    for earn, remaining in available:
        if points == 0:
            break
        spent = min(points, max(0, remaining))
        if spent:
            entry(db, earn, order.id, "redeem", -spent)
            points -= spent


def sync_rewards(db: Session, order: Order) -> None:
    quote = order.snapshot.get("quote", {})
    version = quote.get("reward_rule_version")
    if version is None or order.state not in ("kept", "closed"):
        return
    user_id = order.principal
    account = db.get(RewardAccount, user_id, with_for_update=True)
    assert account is not None
    db.flush()
    now = database_time(db)
    expire(db, user_id, now)
    earn = db.get(RewardEntry, f"earn:{order.id}")
    units = list(
        db.execute(
            select(OrderUnit, ReturnClaim.status)
            .join(OrderLine, OrderLine.id == OrderUnit.line_id)
            .outerjoin(
                ReturnClaim,
                (ReturnClaim.unit_id == OrderUnit.id)
                & (ReturnClaim.status == "completed"),
            )
            .where(OrderLine.order_id == order.id)
        )
    )
    returned = [
        unit
        for unit, status in units
        if status == "completed" or unit.disposition != "active"
    ]
    refunded = db.scalar(
        select(func.coalesce(func.sum(Refund.amount_minor), 0)).where(
            Refund.order_id == order.id, Refund.status == "succeeded"
        )
    )
    if (
        order.state == "closed"
        or (bool(units) and len(returned) == len(units))
        or (refunded and refunded >= order.total_minor)
    ):
        spends = db.scalars(
            select(RewardEntry).where(
                RewardEntry.order_id == order.id, RewardEntry.kind == "redeem"
            )
        )
        for spend in spends:
            assert spend.source is not None
            if db.get(RewardEntry, f"restore:{order.id}:{spend.source}") is None:
                source = db.get(RewardEntry, spend.source)
                assert source is not None
                entry(db, source, order.id, "restore", -spend.points)
        expire(db, user_id, now)
    if returned or refunded:
        if (
            earn is not None
            and db.get(RewardEntry, f"reverse:{order.id}:{earn.key}") is None
        ):
            expired = db.scalar(
                select(func.coalesce(func.sum(RewardEntry.points), 0)).where(
                    RewardEntry.source == earn.key, RewardEntry.kind == "expire"
                )
            )
            remaining = earn.points + int(expired or 0)
            if remaining > 0:
                entry(db, earn, order.id, "reverse", -remaining)
        return
    points = int(quote.get("reward_earn_points", 0))
    if order.state != "kept" or earn is not None or not points or not units:
        return
    if any(unit.pickup_store_id is not None for unit, _ in units):
        appointment = db.get(Appointment, order.id)
        if appointment is None or appointment.state != "collected":
            return
    if db.scalar(
        select(Shipment.id)
        .where(Shipment.order_id == order.id, Shipment.status != "delivered")
        .limit(1)
    ):
        return
    if db.scalar(
        select(Booking.id)
        .where(Booking.order_id == order.id, Booking.state != "completed")
        .limit(1)
    ):
        return
    rule = db.get(RewardRule, version)
    assert rule is not None and rule.expires_days is not None
    db.add(
        RewardEntry(
            key=f"earn:{order.id}",
            order_id=order.id,
            user_id=user_id,
            kind="earn",
            points=points,
            expires_at=now + timedelta(days=rule.expires_days),
        )
    )
