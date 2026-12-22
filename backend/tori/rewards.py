from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.admin import Operator
from tori.admin_audit import audit_change
from tori.auth import current_user, require_origin
from tori.db import Database
from tori.models import (
    Appointment,
    Booking,
    ExchangeRate,
    Order,
    OrderLine,
    OrderUnit,
    Payment,
    ReturnClaim,
    RewardAccount,
    RewardEntry,
    RewardRule,
    Shipment,
    User,
)
from tori.rates import database_time

router = APIRouter()
max_integer = 2_147_483_647


class RuleTerms(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    revision: int = Field(ge=0, lt=max_integer)
    earn_vnd: int | None = Field(default=None, gt=0, le=max_integer)
    redeem_vnd: int | None = Field(default=None, gt=0, le=max_integer)
    min_points: int | None = Field(default=None, gt=0, le=max_integer)
    max_percent: int | None = Field(default=None, gt=0, le=50)
    max_vnd: int | None = Field(default=None, gt=0, le=max_integer)
    expires_days: int | None = Field(default=None, gt=0, le=3650)

    @model_validator(mode="after")
    def all_terms(self) -> "RuleTerms":
        given = self.model_dump(exclude={"revision"}, exclude_none=True)
        if given and len(given) != 6:
            raise ValueError("Provide all terms to enable rewards, or none to disable")
        if self.earn_vnd and self.redeem_vnd and self.redeem_vnd * 10 > self.earn_vnd:
            raise ValueError("Points may give back at most 10 percent")
        return self


class WalletEntry(BaseModel):
    kind: str
    points: int
    order_id: UUID | None
    created_at: datetime
    expires_at: datetime | None


class ExpiringPoints(BaseModel):
    points: int
    expires_at: datetime


class Wallet(BaseModel):
    balance: int
    terms: RuleTerms | None
    next_expiry: ExpiringPoints | None = None
    entries: list[WalletEntry] = Field(default_factory=list)


def reward_conflict(code: str, **detail: int) -> HTTPException:
    return HTTPException(409, detail={"code": code, **detail})


def active_rule(db: Session) -> RewardRule | None:
    return db.scalar(select(RewardRule).order_by(RewardRule.version.desc()).limit(1))


def rule_view(rule: RewardRule | None) -> RuleTerms:
    if rule is None:
        return RuleTerms(revision=0)
    return RuleTerms(
        revision=rule.version,
        earn_vnd=rule.earn_vnd,
        redeem_vnd=rule.redeem_vnd,
        min_points=rule.min_points,
        max_percent=rule.max_percent,
        max_vnd=rule.max_vnd,
        expires_days=rule.expires_days,
    )


def reward_value(rule: RewardRule | None, points: int, goods_vnd: int) -> int:
    """The VND reduction for these points, or a conflict when the rule forbids it."""
    if rule is None or rule.redeem_vnd is None:
        raise reward_conflict("rewards_disabled")
    assert (
        rule.min_points is not None
        and rule.max_percent is not None
        and rule.max_vnd is not None
    )
    if points < rule.min_points:
        raise reward_conflict("reward_below_minimum", minimum=rule.min_points)
    cap_vnd = min(goods_vnd * rule.max_percent // 100, rule.max_vnd)
    if points * rule.redeem_vnd > cap_vnd:
        raise reward_conflict(
            "reward_above_maximum", maximum=cap_vnd // rule.redeem_vnd
        )
    return points * rule.redeem_vnd


def earned_points(earn_vnd: int, net_minor: int, rate: ExchangeRate | None) -> int:
    paid_vnd = net_minor if rate is None else int(net_minor * rate.vnd_per_usd / 100)
    return paid_vnd // earn_vnd


@router.get("/admin/reward-rules")
def get_rules(db: Database, user: Operator, response: Response) -> list[RuleTerms]:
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
def publish_rule(data: RuleTerms, db: Database, user: Operator) -> RuleTerms:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    db.execute(text("LOCK TABLE reward_rules IN SHARE ROW EXCLUSIVE MODE"))
    if rule_view(active_rule(db)).revision != data.revision:
        raise reward_conflict("reward_rule_changed")
    rule = RewardRule(
        version=data.revision + 1,
        actor_id=user.id,
        **data.model_dump(exclude={"revision"}),
    )
    db.add(rule)
    audit_change(db, user.id, "reward.rule", subject_id=rule.version)
    result = rule_view(rule)
    db.commit()
    return result


def entry(
    db: Session, source: RewardEntry, order_id: UUID, kind: str, points: int, total: int
) -> None:
    """`total` is the running sum of this kind, so a repeated event cannot add twice."""
    db.add(
        RewardEntry(
            key=f"{kind}:{order_id}:{source.key}:{total}",
            order_id=order_id,
            user_id=source.user_id,
            source=source.key,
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
    # Points taken back after they were spent leave a debt, which does not expire.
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
def wallet(
    db: Database, user: Annotated[User, Depends(current_user)], response: Response
) -> Wallet:
    response.headers["Cache-Control"] = "no-store"
    rule = active_rule(db)
    terms = rule_view(rule) if rule is not None and rule.earn_vnd is not None else None
    account = db.get(RewardAccount, user.id, with_for_update=True)
    if account is None:
        return Wallet(balance=0, terms=terms)
    now = database_time(db)
    expire(db, user.id, now)
    available = lots(db, user.id)
    result = Wallet(
        balance=sum(points for _, points in available),
        terms=terms,
        next_expiry=next(
            (
                ExpiringPoints(points=points, expires_at=earn.expires_at)
                for earn, points in available
                if points > 0 and earn.expires_at is not None
            ),
            None,
        ),
        entries=[
            WalletEntry.model_validate(row, from_attributes=True)
            for row in db.scalars(
                select(RewardEntry)
                .where(RewardEntry.user_id == user.id)
                .order_by(RewardEntry.created_at.desc(), RewardEntry.key)
                .limit(100)
            )
        ],
    )
    db.commit()
    return result


def reserve_rewards(db: Session, user_id: UUID, order: Order, points: int) -> None:
    db.execute(insert(RewardAccount).values(user_id=user_id).on_conflict_do_nothing())
    if not points:
        return
    db.get(RewardAccount, user_id, with_for_update=True)
    expire(db, user_id, database_time(db))
    available = lots(db, user_id)
    if points > sum(remaining for _, remaining in available):
        raise reward_conflict("reward_balance_changed")
    for earn, remaining in available:
        spent = min(points, max(0, remaining))
        if spent:
            entry(db, earn, order.id, "redeem", -spent, spent)
            points -= spent


def sync_rewards(db: Session, order: Order) -> None:
    """Match the order's points to what was paid, received and returned.

    Repeating it changes nothing. The caller holds the order lock.
    """
    quote = order.snapshot.get("quote", {})
    version = quote.get("reward_rule_version")
    if version is None or order.state not in ("kept", "closed"):
        return
    db.flush()
    claims = select(ReturnClaim.id).where(ReturnClaim.unit_id == OrderUnit.id)
    kept: list[OrderUnit] = []
    returned: list[OrderUnit] = []
    received = True
    appointment = db.get(Appointment, order.id)
    collected = appointment is not None and appointment.state == "collected"
    for unit, refunded, refused, shipment in db.execute(
        select(
            OrderUnit,
            claims.where(ReturnClaim.status == "completed").exists(),
            claims.where(ReturnClaim.status == "rejected").exists(),
            Shipment.status,
        )
        .join(OrderLine, OrderLine.id == OrderUnit.line_id)
        .outerjoin(Shipment, Shipment.id == OrderUnit.shipment_id)
        .where(OrderLine.order_id == order.id)
    ):
        # A refused return is quarantined too, but the buyer still paid for it.
        if (
            order.state == "closed"
            or refunded
            or (unit.disposition != "active" and not refused)
        ):
            returned.append(unit)
            continue
        kept.append(unit)
        received = received and (
            collected if unit.shipment_id is None else shipment == "delivered"
        )

    entries = list(
        db.scalars(select(RewardEntry).where(RewardEntry.order_id == order.id))
    )
    spends = [row for row in entries if row.kind == "redeem"]
    # Codes and points never combine, so a unit's whole discount came from points.
    discount = sum(unit.discount_minor for unit in (*kept, *returned))
    due = sum(-row.points for row in spends)
    if kept:
        due = due * sum(unit.discount_minor for unit in returned) // max(discount, 1)
    due -= sum(row.points for row in entries if row.kind == "restore")

    rule = db.get(RewardRule, version)
    assert rule is not None and rule.earn_vnd is not None
    assert rule.expires_days is not None
    rate_id = quote.get("rate_id")
    target = earned_points(
        rule.earn_vnd,
        sum(unit.net_minor for unit in kept),
        db.get(ExchangeRate, rate_id) if rate_id is not None else None,
    )
    earn = next((row for row in entries if row.kind == "earn"), None)
    taken = sum(-row.points for row in entries if row.kind == "reverse")
    excess = earn.points - taken - target if earn is not None else 0
    fresh = target if earn is None and received and finished(db, order) else 0
    if due <= 0 and excess <= 0 and fresh <= 0:
        return

    user_id = order.principal
    db.get(RewardAccount, user_id, with_for_update=True)
    now = database_time(db)
    expire(db, user_id, now)
    if fresh > 0:
        db.add(
            RewardEntry(
                key=f"earn:{order.id}",
                order_id=order.id,
                user_id=user_id,
                kind="earn",
                points=fresh,
                expires_at=now + timedelta(days=rule.expires_days),
            )
        )
    if excess > 0:
        assert earn is not None
        # Points that already expired cannot be taken a second time.
        excess += int(
            db.scalar(
                select(func.coalesce(func.sum(RewardEntry.points), 0)).where(
                    RewardEntry.source == earn.key, RewardEntry.kind == "expire"
                )
            )
            or 0
        )
        if excess > 0:
            entry(db, earn, order.id, "reverse", -excess, taken + excess)
    if due > 0:
        for source in db.scalars(
            select(RewardEntry)
            .where(RewardEntry.key.in_([row.source for row in spends]))
            .order_by(RewardEntry.expires_at.desc(), RewardEntry.key)
        ).all():
            spent = sum(-row.points for row in spends if row.source == source.key)
            back = sum(
                row.points
                for row in entries
                if row.kind == "restore" and row.source == source.key
            )
            restored = min(due, spent - back)
            if restored > 0:
                entry(db, source, order.id, "restore", restored, back + restored)
                due -= restored
        # Points restored to a lapsed lot do not become spendable again.
        expire(db, user_id, now)


def finished(db: Session, order: Order) -> bool:
    payment = db.get(Payment, order.id)
    return (
        order.state == "kept"
        and payment is not None
        and payment.state in ("captured", "cash_received")
        and db.scalar(
            select(Booking.id)
            .where(
                Booking.order_id == order.id,
                Booking.state.in_(("held", "booked", "checked_in")),
            )
            .limit(1)
        )
        is None
    )
