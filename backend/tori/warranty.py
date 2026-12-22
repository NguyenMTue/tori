from calendar import monthrange
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.db import Database
from tori.fulfilment import owner_order
from tori.handover import received
from tori.models import Order, OrderLine, OrderUnit, Product
from tori.rates import local_time
from tori.warranty_terms import Term, product_terms, variant_terms

router = APIRouter()


class DatedTerm(Term):
    ends_on: date | None


class UnitWarranty(BaseModel):
    unit_id: UUID
    line_id: UUID
    ordinal: int
    name: str
    size: str | None
    received_at: datetime | None
    # False for orders placed before the shop kept terms: these are today's, not the order's.
    saved_with_order: bool
    terms: list[DatedTerm]


def ends_on(start: datetime | None, term: int | Literal["lifetime"]) -> date | None:
    if start is None or term == "lifetime":
        return None
    first = start.astimezone(local_time).date()
    years, month = divmod(first.month - 1 + term, 12)
    year = first.year + years
    return date(year, month + 1, min(first.day, monthrange(year, month + 1)[1]))


@router.get("/products/{slug}/warranty")
def product_warranty(slug: str, db: Database) -> list[Term]:
    product = db.scalar(
        select(Product).where(Product.slug == slug, Product.lifecycle == "active")
    )
    if product is None:
        raise HTTPException(404, "Product not found")
    return product_terms(product)


def unit_warranty(
    db: Session, order: Order, unit: OrderUnit, line: OrderLine
) -> UnitWarranty:
    frozen = order.snapshot.get("warranties", {}).get(line.sku)
    terms = (
        [Term.model_validate(term) for term in frozen]
        if frozen is not None
        else variant_terms(db, {line.variant_id}).get(line.sku, [])
    )
    start = received(db, order, unit)
    return UnitWarranty(
        unit_id=unit.id,
        line_id=line.id,
        ordinal=unit.ordinal,
        name=line.name,
        size=line.size,
        received_at=start,
        saved_with_order=frozen is not None,
        terms=[
            DatedTerm(
                **term.model_dump(),
                ends_on=ends_on(start, term.term)
                if frozen is not None and term.vietnam
                else None,
            )
            for term in terms
        ],
    )


@router.get("/orders/{order_id}/warranty")
def order_warranty(
    order_id: UUID, request: Request, db: Database
) -> list[UnitWarranty]:
    with db.begin():
        order = owner_order(db, order_id, request, allow_grant=True)
        return [
            unit_warranty(db, order, unit, line)
            for unit, line in db.execute(
                select(OrderUnit, OrderLine)
                .join(OrderLine, OrderLine.id == OrderUnit.line_id)
                .where(OrderLine.order_id == order.id)
                .order_by(OrderLine.id, OrderUnit.ordinal)
            )
        ]
