from calendar import monthrange
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from tori.admin_audit import audit_change
from tori.checkout import conflict
from tori.db import Database
from tori.fulfilment import (
    mutation,
    owner_order,
    require_accepted,
    require_store,
    staff_order,
    staff_user,
)
from tori.handover import handover_store, last_serial, missing, received
from tori.models import (
    FrameSerial,
    Order,
    OrderLine,
    OrderUnit,
    Product,
    Shipment,
    Variant,
)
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
    serial: str | None
    # False for orders placed before the shop kept terms: these are today's, not the order's.
    saved_with_order: bool
    terms: list[DatedTerm]


class StaffUnitWarranty(UnitWarranty):
    can_record_serial: bool


def tidy_serial(value: str) -> str:
    serial = "".join(value.split()).upper()
    if (
        not 3 <= len(serial) <= 40
        or not serial.isascii()
        or not serial[0].isalnum()
        or any(not (char.isalnum() or char in "-./_") for char in serial)
    ):
        raise ValueError("invalid serial")
    return serial


Serial = Annotated[str, AfterValidator(tidy_serial)]


class SerialEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    serial: Serial
    previous: str | None
    reason: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
        ]
        | None
    ) = None


class SerialView(BaseModel):
    serial: str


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
    serial = last_serial(db, unit.id)
    return UnitWarranty(
        unit_id=unit.id,
        line_id=line.id,
        ordinal=unit.ordinal,
        name=line.name,
        size=line.size,
        received_at=start,
        serial=serial.serial if serial else None,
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


def order_pairs(db: Session, order: Order) -> list[tuple[OrderUnit, OrderLine]]:
    return [
        (unit, line)
        for unit, line in db.execute(
            select(OrderUnit, OrderLine)
            .join(OrderLine, OrderLine.id == OrderUnit.line_id)
            .where(OrderLine.order_id == order.id)
            .order_by(OrderLine.id, OrderUnit.ordinal)
        )
    ]


@router.get("/orders/{order_id}/warranty")
def order_warranty(
    order_id: UUID, request: Request, db: Database
) -> list[UnitWarranty]:
    with db.begin():
        order = owner_order(db, order_id, request, allow_grant=True)
        return [
            unit_warranty(db, order, unit, line)
            for unit, line in order_pairs(db, order)
        ]


def handed_over(db: Session, order: Order, unit: OrderUnit, line: OrderLine) -> bool:
    """The store can read the frame: the bike left by courier or the customer took it."""
    if line.size is None or order.state != "kept" or unit.disposition != "active":
        return False
    if received(db, order, unit):
        return True
    shipment = db.get(Shipment, unit.shipment_id) if unit.shipment_id else None
    return shipment is not None and shipment.status == "shipped"


@router.get("/admin/orders/{order_id}/warranty")
def staff_warranty(
    order_id: UUID, request: Request, response: Response, db: Database
) -> list[StaffUnitWarranty]:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        return [
            StaffUnitWarranty(
                **dict(unit_warranty(db, order, unit, line)),
                can_record_serial=handed_over(db, order, unit, line),
            )
            for unit, line in order_pairs(db, order)
            if actor.role == "admin" or actor.store_id == handover_store(unit)
        ]


@router.put("/admin/orders/{order_id}/units/{unit_id}/serial", dependencies=mutation)
def record_serial(
    order_id: UUID,
    unit_id: UUID,
    data: SerialEntry,
    request: Request,
    response: Response,
    db: Database,
) -> SerialView:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        unit, line = next(
            (pair for pair in order_pairs(db, order) if pair[0].id == unit_id),
            (None, None),
        )
        if unit is None or line is None:
            raise missing()
        store = handover_store(unit)
        require_store(actor, store)
        require_accepted(order)
        if line.size is None:
            raise missing()
        if not handed_over(db, order, unit, line):
            raise conflict("bike_not_handed_over")
        current = last_serial(db, unit.id)
        if current and current.holds and current.serial == data.serial:
            return SerialView(serial=current.serial)
        if data.previous != (current.serial if current else None):
            raise conflict("serial_changed")
        if current and data.reason is None:
            raise conflict("reason_required")
        # Products without a brand share one empty brand.
        brand = str(
            db.scalar(
                select(Product.provenance["brand"].astext)
                .join(Variant, Variant.product_id == Product.id)
                .where(Variant.id == line.variant_id)
            )
            or ""
        )
        holder = db.execute(
            select(FrameSerial, OrderUnit.disposition)
            .join(OrderUnit, OrderUnit.id == FrameSerial.unit_id)
            .where(
                func.lower(FrameSerial.brand) == brand.lower(),
                FrameSerial.serial == data.serial,
                FrameSerial.holds,
            )
        ).one_or_none()
        if holder:
            if holder.disposition == "active":
                raise conflict("serial_taken")
            # The returned bike was sold again; its old order keeps showing the serial.
            holder.FrameSerial.holds = False
        if current:
            current.holds = False
        db.flush()
        db.add(
            FrameSerial(
                unit_id=unit.id,
                brand=brand,
                serial=data.serial,
                reason=data.reason,
                actor_id=actor.id,
                store_id=store,
            )
        )
        try:
            db.flush()
        except IntegrityError:
            raise conflict("serial_taken") from None
        audit_change(db, actor.id, "order.serial", subject_id=unit.id, store_id=store)
        return SerialView(serial=data.serial)
