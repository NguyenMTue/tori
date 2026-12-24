"""Trade-in credit at checkout: held by one order, given back if that order fails."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tori.models import Order, OrderLine, OrderUnit, ReturnClaim, TradeIn
from tori.rates import database_time


def usable_trade_in(
    db: Session,
    user_id: UUID | None,
    trade_in_id: UUID,
    revision: int,
    *,
    lock: bool = False,
) -> TradeIn:
    row = db.get(TradeIn, trade_in_id, with_for_update=lock)
    if (
        row is None
        or user_id is None
        or row.user_id != user_id
        or row.status != "quoted"
        or row.order_id is not None
    ):
        raise HTTPException(
            409, detail={"code": "trade_in_unavailable", "revision": revision}
        )
    return row


def sync_trade_in(db: Session, order: Order) -> None:
    """Give the credit back when the order never went through or all of it came back.

    Repeating it changes nothing. The caller holds the order lock.
    """
    row = db.scalar(
        select(TradeIn).where(TradeIn.order_id == order.id).with_for_update()
    )
    if row is None or order.state in ("pending", "checking"):
        return
    if order.state == "kept":
        db.flush()
        # Credit and other discounts never combine: a discounted unit holds credit.
        credited = (
            select(OrderUnit.id)
            .join(OrderLine)
            .where(OrderLine.order_id == order.id, OrderUnit.discount_minor > 0)
        )
        refunded = select(ReturnClaim.unit_id).where(
            ReturnClaim.order_id == order.id, ReturnClaim.status == "completed"
        )
        if db.scalar(
            select(func.count()).select_from(
                credited.where(OrderUnit.id.not_in(refunded)).subquery()
            )
        ):
            return
    row.order_id = None
    row.updated_at = database_time(db)
    row.revision += 1
